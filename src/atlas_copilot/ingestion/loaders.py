"""Loaders for Markdown documents, CSV tickets, and paginated REST records."""

from __future__ import annotations

import csv
import time
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

from pydantic import ValidationError

from atlas_copilot.ingestion.config import IngestionConfig
from atlas_copilot.ingestion.schema import CorpusRecord
from atlas_copilot.models import FatalError, RecoverableError


class TransientSourceError(RecoverableError):
    """Raised on timeouts, rate limits (429), or temporary 5xx responses."""


class MalformedSourceError(FatalError):
    """Raised when a source payload or page structure is fundamentally invalid."""


class RestPageFetcher(Protocol):
    """Callable contract for fetching a single page from a REST endpoint."""

    def __call__(
        self,
        *,
        page: int,
        timeout_seconds: float,
        api_token: str | None,
    ) -> dict[str, Any]: ...


@dataclass
class LoadResult:
    """Output of a single source loader run."""

    records: list[CorpusRecord] = field(default_factory=list)
    skipped_count: int = 0
    errors: list[str] = field(default_factory=list)


def _extract_markdown_title(raw_text: str, fallback: str) -> str:
    for line in raw_text.splitlines():
        stripped = line.strip()
        if stripped.startswith("# "):
            title = stripped.removeprefix("# ").strip()
            if title:
                return title
    return fallback


def load_markdown_directory(md_dir: Path) -> LoadResult:
    """Load Markdown files from a directory into normalized CorpusRecords."""
    result = LoadResult()
    if not md_dir.exists() or not md_dir.is_dir():
        result.errors.append(f"Markdown directory not found: {md_dir}")
        result.skipped_count += 1
        return result

    for index, path in enumerate(sorted(md_dir.glob("*.md")), start=1):
        try:
            raw_content = path.read_text(encoding="utf-8")
            title = _extract_markdown_title(raw_content, fallback=path.stem)
            record = CorpusRecord(
                record_id=f"MD-{index:03d}-{path.stem}",
                source_type="markdown",
                title=title,
                body=raw_content,
                source_uri=str(path),
                metadata={"filename": path.name},
            )
            result.records.append(record)
        except (OSError, UnicodeDecodeError, ValidationError) as exc:
            result.skipped_count += 1
            result.errors.append(f"Markdown skip ({path.name}): {exc}")

    return result


def load_tickets_csv(csv_path: Path) -> LoadResult:
    """Load support tickets from CSV, skipping malformed or incomplete rows."""
    result = LoadResult()
    if not csv_path.exists() or not csv_path.is_file():
        result.errors.append(f"CSV file not found: {csv_path}")
        result.skipped_count += 1
        return result

    try:
        with csv_path.open(mode="r", encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle)
            if not reader.fieldnames:
                result.errors.append("CSV file has no header row.")
                result.skipped_count += 1
                return result

            for row_num, row in enumerate(reader, start=2):
                try:
                    if not isinstance(row, dict) or any(k is None for k in row):
                        raise ValueError("Malformed CSV columns.")
                    ticket_id = (row.get("ticket_id") or "").strip()
                    title = (row.get("title") or "").strip()
                    description = (row.get("description") or "").strip()
                    status = (row.get("status") or "open").strip()

                    record = CorpusRecord(
                        record_id=ticket_id,
                        source_type="csv_ticket",
                        title=title,
                        body=description,
                        source_uri=f"{csv_path}#row={row_num}",
                        status=status,
                        metadata={"csv_row": row_num},
                    )
                    result.records.append(record)
                except (ValueError, ValidationError) as exc:
                    result.skipped_count += 1
                    result.errors.append(f"CSV row {row_num} skipped: {exc}")
    except (OSError, UnicodeDecodeError, csv.Error) as exc:
        result.skipped_count += 1
        result.errors.append(f"CSV read failure ({csv_path.name}): {exc}")

    return result


def _fetch_page_with_retry(
    fetcher: RestPageFetcher,
    *,
    page: int,
    config: IngestionConfig,
    sleep_fn: Callable[[float], None],
) -> dict[str, Any]:
    attempts = config.max_retries + 1
    last_error: Exception | None = None

    for attempt in range(attempts):
        try:
            payload = fetcher(
                page=page,
                timeout_seconds=config.request_timeout_seconds,
                api_token=config.api_token,
            )
            if not isinstance(payload, dict):
                raise MalformedSourceError("REST page response must be a dictionary.")
            status_code = payload.get("status_code", 200)
            if status_code == 429 or (isinstance(status_code, int) and status_code >= 500):
                raise TransientSourceError(f"Transient REST status {status_code} on page {page}.")
            return payload
        except TransientSourceError as exc:
            last_error = exc
            if attempt < config.max_retries:
                delay = config.backoff_base_seconds * (2**attempt)
                sleep_fn(delay)
                continue
            raise

    raise TransientSourceError(f"Failed page {page}: {last_error}")


def load_paginated_rest(
    fetcher: RestPageFetcher,
    config: IngestionConfig,
    *,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> LoadResult:
    """Load records across pages with retry/backoff and partial-page tolerance."""
    result = LoadResult()
    page = 1

    while page <= config.max_pages:
        try:
            payload = _fetch_page_with_retry(
                fetcher,
                page=page,
                config=config,
                sleep_fn=sleep_fn,
            )
        except TransientSourceError as exc:
            result.errors.append(f"REST page {page} failed after retries: {exc}")
            break
        except MalformedSourceError as exc:
            result.errors.append(f"REST page {page} malformed: {exc}")
            break

        items: Iterable[Any] = payload.get("items", [])
        if not isinstance(items, list):
            result.errors.append(f"REST page {page} 'items' is not a list.")
            break

        for idx, item in enumerate(items):
            if not isinstance(item, dict):
                result.skipped_count += 1
                result.errors.append(f"REST page {page} item {idx} skipped: not an object.")
                continue
            try:
                record = CorpusRecord(
                    record_id=str(item.get("id", "")),
                    source_type="rest_api",
                    title=str(item.get("title", "")),
                    body=str(item.get("body", "")),
                    source_uri=config.api_base_url or f"rest://page/{page}",
                    status=str(item.get("status", "open")),
                    metadata={"page": page, "index": idx},
                )
                result.records.append(record)
            except ValidationError as exc:
                result.skipped_count += 1
                result.errors.append(f"REST page {page} item {idx} invalid: {exc}")

        has_more = bool(payload.get("has_more", False))
        if not has_more or not items:
            break
        page += 1

    return result


def iter_all_records(results: Iterable[LoadResult]) -> Iterator[CorpusRecord]:
    """Yield normalized records across multiple LoadResult batches."""
    for res in results:
        yield from res.records

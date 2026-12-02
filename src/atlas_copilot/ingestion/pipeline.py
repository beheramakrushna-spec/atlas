"""End-to-end ingestion pipeline and data-quality checks for Atlas Copilot."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from atlas_copilot.ingestion.config import IngestionConfig
from atlas_copilot.ingestion.loaders import (
    RestPageFetcher,
    iter_all_records,
    load_markdown_directory,
    load_paginated_rest,
    load_tickets_csv,
)
from atlas_copilot.ingestion.schema import CorpusRecord
from atlas_copilot.models import DomainValidationError


@dataclass(frozen=True)
class QualityReport:
    """Data-quality summary of the normalized corpus."""

    total_loaded: int
    unique_records: int
    duplicate_records_removed: int
    skipped_records: int
    error_count: int
    passed: bool
    reasons: tuple[str, ...] = ()


@dataclass(frozen=True)
class IngestionResult:
    """Final output produced by running the ingestion pipeline."""

    corpus: tuple[CorpusRecord, ...] = field(default_factory=tuple)
    quality: QualityReport = field(
        default_factory=lambda: QualityReport(
            total_loaded=0,
            unique_records=0,
            duplicate_records_removed=0,
            skipped_records=0,
            error_count=0,
            passed=False,
        )
    )


def evaluate_corpus_quality(
    records: list[CorpusRecord],
    *,
    skipped_count: int,
    errors: list[str],
    min_records: int,
) -> QualityReport:
    """Run data-quality checks before downstream retrieval/agents use the corpus."""
    seen_ids: set[str] = set()
    unique: list[CorpusRecord] = []
    duplicates = 0

    for rec in records:
        key = f"{rec.source_type}:{rec.record_id}"
        if key in seen_ids:
            duplicates += 1
            continue
        seen_ids.add(key)
        unique.append(rec)

    reasons: list[str] = []
    if len(unique) < min_records:
        reasons.append(f"Corpus has {len(unique)} records, below minimum {min_records}.")
    if any(not r.title.strip() or not r.body.strip() for r in unique):
        reasons.append("One or more normalized records have empty title or body.")

    return QualityReport(
        total_loaded=len(records),
        unique_records=len(unique),
        duplicate_records_removed=duplicates,
        skipped_records=skipped_count,
        error_count=len(errors),
        passed=len(reasons) == 0,
        reasons=tuple(reasons),
    )


def run_ingestion_pipeline(
    config: IngestionConfig,
    *,
    markdown_dir: Path | None = None,
    tickets_csv: Path | None = None,
    rest_fetcher: RestPageFetcher | None = None,
    strict_quality: bool = False,
) -> IngestionResult:
    """Load Markdown, CSV, and REST sources, normalize, and run quality checks."""
    batches = []
    if markdown_dir is not None:
        batches.append(load_markdown_directory(markdown_dir))
    if tickets_csv is not None:
        batches.append(load_tickets_csv(tickets_csv))
    if rest_fetcher is not None:
        batches.append(load_paginated_rest(rest_fetcher, config))

    combined = list(iter_all_records(batches))
    skipped = sum(b.skipped_count for b in batches)
    all_errors = [err for b in batches for err in b.errors]

    seen_keys: set[str] = set()
    normalized: list[CorpusRecord] = []
    for rec in combined:
        key = f"{rec.source_type}:{rec.record_id}"
        if key not in seen_keys:
            seen_keys.add(key)
            normalized.append(rec)

    quality = evaluate_corpus_quality(
        combined,
        skipped_count=skipped,
        errors=all_errors,
        min_records=config.min_corpus_records,
    )

    if strict_quality and not quality.passed:
        raise DomainValidationError(
            f"Corpus quality gate failed: {'; '.join(quality.reasons)}",
            field="corpus",
        )

    return IngestionResult(corpus=tuple(normalized), quality=quality)

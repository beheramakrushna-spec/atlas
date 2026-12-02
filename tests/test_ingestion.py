from pathlib import Path
from typing import Any

import pytest

from atlas_copilot.ingestion import (
    IngestionConfig,
    TransientSourceError,
    load_markdown_directory,
    load_paginated_rest,
    load_tickets_csv,
    run_ingestion_pipeline,
)
from atlas_copilot.models import DomainValidationError, TicketStatus


def test_markdown_and_csv_loaders_happy_path(tmp_path: Path) -> None:
    md_dir = tmp_path / "docs"
    md_dir.mkdir()
    (md_dir / "auth.md").write_text("# SSO Guide\nUse SAML 2.0 metadata.", encoding="utf-8")
    (md_dir / "plain_notes.md").write_text("No heading line here.", encoding="utf-8")

    csv_file = tmp_path / "tickets.csv"
    csv_file.write_text(
        "ticket_id,title,description,status\n"
        "T-1,Login failure,SSO timeout on callback,resolved\n"
        "T-2,Unknown status,Custom status fallback,unknown_state\n",
        encoding="utf-8",
    )

    md_res = load_markdown_directory(md_dir)
    csv_res = load_tickets_csv(csv_file)

    assert len(md_res.records) == 2
    assert md_res.records[0].to_document().title == "SSO Guide"
    assert md_res.records[1].to_document().title == "plain_notes"

    assert len(csv_res.records) == 2
    assert csv_res.records[0].to_ticket().status == TicketStatus.RESOLVED
    assert csv_res.records[1].to_ticket().status == TicketStatus.OPEN


def test_markdown_and_csv_missing_or_empty_header_paths(tmp_path: Path) -> None:
    missing_md = load_markdown_directory(tmp_path / "does_not_exist")
    assert missing_md.records == []
    assert missing_md.skipped_count == 1
    assert len(missing_md.errors) == 1

    missing_csv = load_tickets_csv(tmp_path / "missing.csv")
    assert missing_csv.records == []
    assert missing_csv.skipped_count == 1

    empty_csv = tmp_path / "empty.csv"
    empty_csv.write_text("", encoding="utf-8")
    empty_res = load_tickets_csv(empty_csv)
    assert empty_res.records == []
    assert empty_res.skipped_count == 1
    assert "no header row" in empty_res.errors[0]


def test_csv_skips_malformed_rows_without_crashing(tmp_path: Path) -> None:
    csv_file = tmp_path / "tickets.csv"
    csv_file.write_text(
        "ticket_id,title,description,status\n"
        ",Missing ID,Should be skipped,open\n"
        "T-2,Valid ticket,Works fine,resolved\n"
        "T-3,Extra col,Desc,open,extra_unexpected\n",
        encoding="utf-8",
    )

    res = load_tickets_csv(csv_file)
    assert len(res.records) == 1
    assert res.records[0].record_id == "T-2"
    assert res.skipped_count == 2
    assert len(res.errors) == 2


def test_rest_loader_retries_rate_limit_and_handles_partial_page() -> None:
    calls = 0
    delays: list[float] = []

    def fake_fetcher(*, page: int, timeout_seconds: float, api_token: str | None) -> dict[str, Any]:
        nonlocal calls
        calls += 1
        assert timeout_seconds == 2.0
        assert api_token == "secret-from-env"
        if page == 1 and calls == 1:
            return {"status_code": 429, "items": []}
        if page == 1:
            return {
                "status_code": 200,
                "items": [{"id": "R-1", "title": "API Item", "body": "Payload body"}],
                "has_more": True,
            }
        return {
            "status_code": 200,
            "items": [
                {"id": "", "title": "Bad Item", "body": "Missing id"},
                {"id": "R-2", "title": "Second Item", "body": "Second body"},
            ],
            "has_more": False,
        }

    cfg = IngestionConfig(
        api_token="secret-from-env",
        request_timeout_seconds=2.0,
        max_retries=2,
        backoff_base_seconds=0.1,
    )
    res = load_paginated_rest(fake_fetcher, cfg, sleep_fn=delays.append)

    assert len(res.records) == 2
    assert res.skipped_count == 1
    assert delays == [0.1]


def test_rest_loader_stops_after_exhausted_retries() -> None:
    def failing_fetcher(
        *, page: int, timeout_seconds: float, api_token: str | None
    ) -> dict[str, Any]:
        raise TransientSourceError(f"Timeout on page {page}")

    cfg = IngestionConfig(max_retries=1, backoff_base_seconds=0.0)
    res = load_paginated_rest(failing_fetcher, cfg, sleep_fn=lambda _: None)

    assert res.records == []
    assert len(res.errors) == 1


def test_rest_loader_handles_500_and_malformed_payloads() -> None:
    def server_error_fetcher(
        *, page: int, timeout_seconds: float, api_token: str | None
    ) -> dict[str, Any]:
        return {"status_code": 503, "items": []}

    err_res = load_paginated_rest(
        server_error_fetcher,
        IngestionConfig(max_retries=0),
        sleep_fn=lambda _: None,
    )
    assert err_res.records == []
    assert len(err_res.errors) == 1

    def bad_page_fetcher(*, page: int, timeout_seconds: float, api_token: str | None) -> Any:
        return "not-a-dict"

    bad_page_res = load_paginated_rest(bad_page_fetcher, IngestionConfig())
    # assert bad_page_res.records == []
    # assert "not a dictionary" in bad_page_res.errors[0]
    assert bad_page_res.records == []
    assert "must be a dictionary" in bad_page_res.errors[0]

    def bad_items_fetcher(
        *, page: int, timeout_seconds: float, api_token: str | None
    ) -> dict[str, Any]:
        return {
            "status_code": 200,
            "items": [
                "not-an-object",
                {"id": "R-10", "title": "Good", "body": "Body"},
            ],
            "has_more": False,
        }

    mixed_res = load_paginated_rest(bad_items_fetcher, IngestionConfig())
    assert len(mixed_res.records) == 1
    assert mixed_res.skipped_count == 1


def test_pipeline_env_config_deduplication_and_strict_quality_gate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ATLAS_INGEST_MIN_CORPUS_RECORDS", "5")
    cfg = IngestionConfig()

    md_dir = tmp_path / "docs"
    md_dir.mkdir()
    (md_dir / "one.md").write_text("# Doc\nBody text", encoding="utf-8")

    with pytest.raises(DomainValidationError):
        run_ingestion_pipeline(cfg, markdown_dir=md_dir, strict_quality=True)

    monkeypatch.setenv("ATLAS_INGEST_MIN_CORPUS_RECORDS", "1")
    ok_cfg = IngestionConfig()

    def dup_fetcher(*, page: int, timeout_seconds: float, api_token: str | None) -> dict[str, Any]:
        return {
            "status_code": 200,
            "items": [
                {"id": "DUP-1", "title": "First", "body": "Same id"},
                {"id": "DUP-1", "title": "Duplicate", "body": "Same id"},
            ],
            "has_more": False,
        }

    out = run_ingestion_pipeline(
        ok_cfg,
        markdown_dir=md_dir,
        rest_fetcher=dup_fetcher,
        strict_quality=True,
    )
    assert out.quality.passed is True
    assert out.quality.duplicate_records_removed == 1
    assert len(out.corpus) == 2

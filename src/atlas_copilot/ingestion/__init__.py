"""Ingestion pipeline package for Atlas Copilot."""

from atlas_copilot.ingestion.config import IngestionConfig
from atlas_copilot.ingestion.loaders import (
    LoadResult,
    MalformedSourceError,
    TransientSourceError,
    load_markdown_directory,
    load_paginated_rest,
    load_tickets_csv,
)
from atlas_copilot.ingestion.pipeline import (
    IngestionResult,
    QualityReport,
    evaluate_corpus_quality,
    run_ingestion_pipeline,
)
from atlas_copilot.ingestion.schema import CorpusRecord

__all__ = [
    "CorpusRecord",
    "IngestionConfig",
    "IngestionResult",
    "LoadResult",
    "MalformedSourceError",
    "QualityReport",
    "TransientSourceError",
    "evaluate_corpus_quality",
    "load_markdown_directory",
    "load_paginated_rest",
    "load_tickets_csv",
    "run_ingestion_pipeline",
]

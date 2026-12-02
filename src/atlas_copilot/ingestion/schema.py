"""Pydantic validation and normalization schema for ingested corpus records."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from atlas_copilot.models import Document, Ticket, TicketStatus


class CorpusRecord(BaseModel):
    """Normalized record across Markdown, CSV, and REST sources."""

    model_config = ConfigDict(str_strip_whitespace=True, frozen=True)

    record_id: str = Field(min_length=1)
    source_type: Literal["markdown", "csv_ticket", "rest_api"]
    title: str = Field(min_length=1)
    body: str = Field(min_length=1)
    source_uri: str | None = None
    status: str = Field(default="open")
    metadata: dict[str, Any] = Field(default_factory=dict)
    ingested_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

    @field_validator("record_id", "title", "body")
    @classmethod
    def _reject_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Field must not be blank.")
        return value.strip()

    def to_document(self) -> Document:
        """Convert normalized record into a Day 2 Document model."""
        return Document(
            doc_id=self.record_id,
            title=self.title,
            content=self.body,
            source_uri=self.source_uri,
            created_at=self.ingested_at,
        )

    def to_ticket(self) -> Ticket:
        """Convert normalized record into a Day 2 Ticket model."""
        normalized_status = self.status.strip().lower()
        try:
            ticket_status = TicketStatus(normalized_status)
        except ValueError:
            ticket_status = TicketStatus.OPEN
        return Ticket(
            ticket_id=self.record_id,
            title=self.title,
            description=self.body,
            status=ticket_status,
            created_at=self.ingested_at,
        )

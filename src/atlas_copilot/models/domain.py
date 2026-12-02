"""Typed domain models for Atlas Copilot."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum

from atlas_copilot.models.errors import DomainValidationError


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _require_non_empty(value: str, field_name: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise DomainValidationError(
            f"{field_name} must not be empty.",
            field=field_name,
        )
    return cleaned


class TicketStatus(StrEnum):
    OPEN = "open"
    IN_PROGRESS = "in_progress"
    RESOLVED = "resolved"
    CLOSED = "closed"


class AgentRunStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


@dataclass(frozen=True)
class Ticket:
    """Support ticket entity."""

    ticket_id: str
    title: str
    description: str
    status: TicketStatus = TicketStatus.OPEN
    created_at: datetime = field(default_factory=_utc_now)

    def __post_init__(self) -> None:
        _require_non_empty(self.ticket_id, "ticket_id")
        _require_non_empty(self.title, "title")
        _require_non_empty(self.description, "description")


@dataclass(frozen=True)
class Document:
    """Knowledge base document entity."""

    doc_id: str
    title: str
    content: str
    source_uri: str | None = None
    created_at: datetime = field(default_factory=_utc_now)

    def __post_init__(self) -> None:
        _require_non_empty(self.doc_id, "doc_id")
        _require_non_empty(self.title, "title")
        _require_non_empty(self.content, "content")


@dataclass(frozen=True)
class Answer:
    """Generated response with source citations."""

    answer_id: str
    query: str
    text: str
    citations: tuple[str, ...] = ()
    confidence: float = 0.0
    created_at: datetime = field(default_factory=_utc_now)

    def __post_init__(self) -> None:
        _require_non_empty(self.answer_id, "answer_id")
        _require_non_empty(self.query, "query")
        _require_non_empty(self.text, "text")
        if not 0.0 <= self.confidence <= 1.0:
            raise DomainValidationError(
                "confidence must be between 0.0 and 1.0.",
                field="confidence",
            )


@dataclass(frozen=True)
class AgentRun:
    """Record of an agent execution over a ticket or query."""

    run_id: str
    agent_name: str
    status: AgentRunStatus = AgentRunStatus.PENDING
    ticket_id: str | None = None
    error_message: str | None = None
    started_at: datetime = field(default_factory=_utc_now)

    def __post_init__(self) -> None:
        _require_non_empty(self.run_id, "run_id")
        _require_non_empty(self.agent_name, "agent_name")
        if self.status == AgentRunStatus.FAILED and not (
            self.error_message and self.error_message.strip()
        ):
            raise DomainValidationError(
                "error_message is required when AgentRun status is failed.",
                field="error_message",
            )

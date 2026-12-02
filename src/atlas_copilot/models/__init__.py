"""Domain models and custom error types for Atlas Copilot."""

from atlas_copilot.models.domain import (
    AgentRun,
    AgentRunStatus,
    Answer,
    Document,
    Ticket,
    TicketStatus,
)
from atlas_copilot.models.errors import (
    AtlasError,
    DomainValidationError,
    FatalError,
    RecoverableError,
)

__all__ = [
    "AgentRun",
    "AgentRunStatus",
    "Answer",
    "AtlasError",
    "Document",
    "DomainValidationError",
    "FatalError",
    "RecoverableError",
    "Ticket",
    "TicketStatus",
]

"""Custom error hierarchy for Atlas Copilot domain models."""

from __future__ import annotations


class AtlasError(Exception):
    """Base error for all Atlas Copilot domain and runtime errors."""

    recoverable: bool = False

    def __init__(self, message: str, *, code: str = "ATLAS_ERROR") -> None:
        super().__init__(message)
        self.message = message
        self.code = code


class RecoverableError(AtlasError):
    """Error where retrying or falling back may succeed (e.g., transient or input issue)."""

    recoverable: bool = True

    def __init__(self, message: str, *, code: str = "RECOVERABLE_ERROR") -> None:
        super().__init__(message, code=code)


class FatalError(AtlasError):
    """Error indicating an unrecoverable state or invariant violation."""

    recoverable: bool = False

    def __init__(self, message: str, *, code: str = "FATAL_ERROR") -> None:
        super().__init__(message, code=code)


class DomainValidationError(RecoverableError):
    """Raised when domain model invariants or field constraints are violated."""

    def __init__(
        self,
        message: str,
        *,
        field: str | None = None,
        code: str = "VALIDATION_ERROR",
    ) -> None:
        super().__init__(message, code=code)
        self.field = field

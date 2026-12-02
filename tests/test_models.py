import pytest

from atlas_copilot.models import (
    AgentRun,
    AgentRunStatus,
    Answer,
    AtlasError,
    Document,
    DomainValidationError,
    FatalError,
    RecoverableError,
    Ticket,
    TicketStatus,
)


def test_valid_ticket_defaults() -> None:
    ticket = Ticket(
        ticket_id="TCK-101",
        title="Cannot sign in",
        description="SSO login returns 500 error.",
    )
    assert ticket.ticket_id == "TCK-101"
    assert ticket.status == TicketStatus.OPEN


@pytest.mark.parametrize(
    ("ticket_id", "title", "description"),
    [
        ("", "Valid title", "Valid description"),
        ("TCK-102", "   ", "Valid description"),
        ("TCK-103", "Valid title", ""),
    ],
)
def test_invalid_ticket_empty_fields(ticket_id: str, title: str, description: str) -> None:
    with pytest.raises(DomainValidationError) as exc_info:
        Ticket(ticket_id=ticket_id, title=title, description=description)
    assert exc_info.value.recoverable is True


def test_valid_document_with_citations_ready_fields() -> None:
    doc = Document(
        doc_id="DOC-1",
        title="SSO Runbook",
        content="Check SAML assertion clock skew.",
        source_uri="kb://runbooks/sso",
    )
    assert doc.doc_id == "DOC-1"
    assert doc.source_uri == "kb://runbooks/sso"


@pytest.mark.parametrize(
    ("doc_id", "title", "content"),
    [
        ("", "Title", "Content"),
        ("DOC-2", "", "Content"),
        ("DOC-3", "Title", "  "),
    ],
)
def test_invalid_document_empty_fields(doc_id: str, title: str, content: str) -> None:
    with pytest.raises(DomainValidationError):
        Document(doc_id=doc_id, title=title, content=content)


def test_valid_answer_and_confidence() -> None:
    ans = Answer(
        answer_id="ANS-1",
        query="How to fix SSO?",
        text="Verify identity provider metadata.",
        citations=("DOC-1",),
        confidence=0.92,
    )
    assert ans.citations == ("DOC-1",)
    assert ans.confidence == 0.92


@pytest.mark.parametrize("bad_confidence", [-0.1, 1.01, 2.5])
def test_invalid_answer_confidence_out_of_range(bad_confidence: float) -> None:
    with pytest.raises(DomainValidationError) as exc_info:
        Answer(
            answer_id="ANS-2",
            query="Query",
            text="Response",
            confidence=bad_confidence,
        )
    assert exc_info.value.field == "confidence"


def test_valid_agent_run_and_failed_run_with_error() -> None:
    ok_run = AgentRun(run_id="RUN-1", agent_name="triage-agent", ticket_id="TCK-101")
    assert ok_run.status == AgentRunStatus.PENDING

    failed_run = AgentRun(
        run_id="RUN-2",
        agent_name="triage-agent",
        status=AgentRunStatus.FAILED,
        error_message="Model timeout",
    )
    assert failed_run.status == AgentRunStatus.FAILED


def test_invalid_failed_agent_run_without_error_message() -> None:
    with pytest.raises(DomainValidationError) as exc_info:
        AgentRun(
            run_id="RUN-3",
            agent_name="triage-agent",
            status=AgentRunStatus.FAILED,
            error_message=None,
        )
    assert exc_info.value.field == "error_message"


def test_error_hierarchy_recoverable_vs_fatal() -> None:
    recoverable = RecoverableError("Temporary glitch")
    fatal = FatalError("Corrupt index")

    assert isinstance(recoverable, AtlasError)
    assert recoverable.recoverable is True
    assert isinstance(fatal, AtlasError)
    assert fatal.recoverable is False

from typing import Any, Literal

from pydantic import BaseModel


class Evidence(BaseModel):
    """Supporting evidence attached to a validation finding."""

    extracted_value: Any = None
    expected_value: Any = None
    source_file: str | None = None
    page: int | None = None
    ocr_method: str | None = None
    ocr_confidence: float | None = None
    verification: dict | None = None


class Finding(BaseModel):
    """Advisory validation finding requiring officer review when flagged."""

    rule_id: str
    severity: Literal["info", "warning", "critical"]
    status: Literal["ok", "flagged", "manual_review_required"]
    document_id: str | None = None
    field: str | None = None
    message: str
    evidence: Evidence
    rule_reference: str
    handbook_reference: str | None = None


class RagAskRequest(BaseModel):
    """Request payload for POST /rag/ask."""

    question: str
    mode: Literal["extractive", "llm"] = "extractive"
    retriever: Literal["bm25", "vector", "hybrid"] = "hybrid"


class ReviewRequest(BaseModel):
    """Request payload for POST /reviews (reviewer identity comes from authenticated token)."""

    institution_id: str
    finding_id: str | None = None
    rule_id: str | None = None
    document_id: str | None = None
    decision: str
    comment: str = ""
    reviewer: str = ""


class LoginRequest(BaseModel):
    """Credentials payload for POST /auth/login."""

    username: str
    password: str


class UserPublic(BaseModel):
    """Sanitized user view without password hash."""

    username: str
    role: Literal["admin", "officer", "institution"]
    institution_id: str | None = None
    active: bool = True


class AgentCitation(BaseModel):
    """Handbook citation returned by the read-only Officer Agent."""

    page: int
    source: str
    snippet: str


class AgentChatRequest(BaseModel):
    """Request payload for POST /agent/chat (officer_id and role come strictly from JWT)."""

    institution_id: str
    question: str
    dataset: str = "clean"
    reference_date: str | None = None


class AgentChatResponse(BaseModel):
    """Structured response payload for POST /agent/chat."""

    institution_id: str
    thread_id: str
    route: str
    route_source: str = "keyword_fallback"
    route_fallback_reason: str | None = None
    answer: str
    needs_human_review: bool
    tools_used: list[str]
    citations: list[AgentCitation] = []
    answer_source: str
    llm_model: str | None = None
    fallback_reason: str | None = None
    officer_id: str
    role: str

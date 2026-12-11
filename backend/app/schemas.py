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
    """Request payload for POST /reviews (officer review action on a finding)."""

    institution_id: str
    finding_id: str | None = None
    rule_id: str | None = None
    document_id: str | None = None
    decision: str
    comment: str = ""
    reviewer: str

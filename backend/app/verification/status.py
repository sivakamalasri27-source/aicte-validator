from typing import Any, Literal

from pydantic import BaseModel

VerificationStatus = Literal[
    "verified",
    "mismatch_detected",
    "expired",
    "verification_pending",
    "source_unavailable",
    "manual_review_required",
]


class ComparedField(BaseModel):
    """Comparison between extracted document value and mock authority record value."""

    extracted: Any = None
    authority: Any = None
    match: bool


class VerificationResult(BaseModel):
    """Structured result of verifying a single document against the mock authority."""

    source: str
    timestamp: str
    document_id: str
    reference_number: str | None = None
    compared_fields: dict[str, ComparedField] = {}
    status: VerificationStatus
    authority_status: str | None = None
    attempts: int = 0
    message: str

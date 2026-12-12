import copy
from datetime import date, datetime, timezone
from pathlib import Path
import re

from backend.app.alerts.alerts import generate_alerts_from_verification
from backend.app.config import (
    MOCK_AUTHORITY_REGISTRY_PATH,
    OCR_CONFIDENCE_THRESHOLD,
    resolve_dataset_name,
)
from backend.app.core.pipeline import app_files_signature, extract_application
from backend.app.verification.mock_authority import (
    MOCK_SOURCE_LABEL,
    AuthorityNotFoundError,
    AuthorityUnavailableError,
    MockAuthorityService,
)
from backend.app.verification.status import ComparedField, VerificationResult


def _normalize_name(name: str | None) -> str:
    """Lowercase, strip punctuation, and collapse extra spaces for name comparison."""
    if not name:
        return ""
    cleaned = re.sub(r"[^a-z0-9\s]", "", name.lower())
    return re.sub(r"\s+", " ", cleaned).strip()


def verify_document(
    doc: dict,
    authority_service: MockAuthorityService | None = None,
    reference_date: date | None = None,
    ocr_confidence_threshold: float = OCR_CONFIDENCE_THRESHOLD,
    max_retries: int = 2,
) -> dict:
    """
    Verify one extracted document dict against the mock issuing-authority service.
    Retries up to `max_retries` times on simulated outages.
    """
    ref_date = reference_date or date.today()
    now_iso = datetime.now(timezone.utc).isoformat()
    doc_id = doc.get("document_id", "unknown")

    # Missing PDFs remain pending until uploaded
    if doc.get("status") == "missing":
        return VerificationResult(
            source=MOCK_SOURCE_LABEL,
            timestamp=now_iso,
            document_id=doc_id,
            reference_number=None,
            compared_fields={},
            status="verification_pending",
            attempts=0,
            message=(
                "Document is missing; verification pending until submitted "
                "(potential mismatch, needs human verification)."
            ),
        ).model_dump()

    fields = doc.get("fields", {})
    ref_no = fields.get("reference_number")
    ocr_method = doc.get("ocr_method")
    ocr_conf = doc.get("ocr_confidence")

    # Missing reference number or low OCR confidence -> manual_review_required
    if not ref_no:
        return VerificationResult(
            source=MOCK_SOURCE_LABEL,
            timestamp=now_iso,
            document_id=doc_id,
            reference_number=None,
            compared_fields={},
            status="manual_review_required",
            attempts=0,
            message=(
                "Reference number missing or unreadable; cannot query mock authority "
                "(potential mismatch, needs human verification)."
            ),
        ).model_dump()

    if ocr_method in ("ocr", "mixed") and ocr_conf is not None and ocr_conf < ocr_confidence_threshold:
        return VerificationResult(
            source=MOCK_SOURCE_LABEL,
            timestamp=now_iso,
            document_id=doc_id,
            reference_number=ref_no,
            compared_fields={},
            status="manual_review_required",
            attempts=0,
            message=(
                f"OCR confidence ({ocr_conf}% < {ocr_confidence_threshold}%) is too low for "
                "automated authority verification (potential mismatch, needs human verification)."
            ),
        ).model_dump()

    service = authority_service if authority_service is not None else MockAuthorityService()
    record: dict | None = None
    attempts = 0

    for attempt in range(1, max_retries + 2):
        attempts = attempt
        try:
            record = service.lookup(ref_no)
            break
        except AuthorityUnavailableError:
            if attempt > max_retries:
                return VerificationResult(
                    source=MOCK_SOURCE_LABEL,
                    timestamp=now_iso,
                    document_id=doc_id,
                    reference_number=ref_no,
                    compared_fields={},
                    status="source_unavailable",
                    attempts=attempts,
                    message=(
                        f"Mock authority service unavailable after {attempts} attempts "
                        "(potential mismatch, needs human verification)."
                    ),
                ).model_dump()
        except AuthorityNotFoundError:
            return VerificationResult(
                source=MOCK_SOURCE_LABEL,
                timestamp=now_iso,
                document_id=doc_id,
                reference_number=ref_no,
                compared_fields={},
                status="manual_review_required",
                attempts=attempts,
                message=(
                    f"Reference number '{ref_no}' was not found in the mock authority registry "
                    "(potential mismatch, needs human verification)."
                ),
            ).model_dump()

    # Compare extracted fields with authority record
    ext_name = fields.get("institution_name")
    auth_name = record.get("issued_to_name")
    name_match = bool(ext_name and auth_name and _normalize_name(ext_name) == _normalize_name(auth_name))

    ext_id = fields.get("institution_id")
    auth_id = record.get("institution_id")
    id_match = bool(
        ext_id and auth_id and ext_id.strip().upper() == auth_id.strip().upper()
    )

    compared: dict[str, ComparedField] = {
        "institution_name": ComparedField(
            extracted=ext_name, authority=auth_name, match=name_match
        ),
        "institution_id": ComparedField(
            extracted=ext_id, authority=auth_id, match=id_match
        ),
    }

    ext_valid = fields.get("valid_until")
    auth_valid = record.get("valid_until")
    if ext_valid is not None or auth_valid is not None:
        compared["valid_until"] = ComparedField(
            extracted=ext_valid,
            authority=auth_valid,
            match=(ext_valid == auth_valid),
        )

    authority_status = record.get("status", "active")

    # Revoked authority record
    if authority_status == "revoked":
        return VerificationResult(
            source=record.get("source", MOCK_SOURCE_LABEL),
            timestamp=now_iso,
            document_id=doc_id,
            reference_number=ref_no,
            compared_fields=compared,
            status="mismatch_detected",
            authority_status="revoked",
            attempts=attempts,
            message=(
                f"Authority record for '{ref_no}' is marked REVOKED "
                "(potential mismatch, needs human verification)."
            ),
        ).model_dump()

    # Differing fields
    mismatched_details = [
        f"{fname} (extracted='{comp.extracted}', authority='{comp.authority}')"
        for fname, comp in compared.items()
        if not comp.match
    ]
    if mismatched_details:
        return VerificationResult(
            source=record.get("source", MOCK_SOURCE_LABEL),
            timestamp=now_iso,
            document_id=doc_id,
            reference_number=ref_no,
            compared_fields=compared,
            status="mismatch_detected",
            authority_status=authority_status,
            attempts=attempts,
            message=(
                "Authority record fields differ: "
                + "; ".join(mismatched_details)
                + " (potential mismatch, needs human verification)."
            ),
        ).model_dump()

    # Expired validity in authority record relative to reference_date
    if auth_valid:
        try:
            auth_valid_date = date.fromisoformat(auth_valid)
        except ValueError:
            auth_valid_date = None
        if auth_valid_date is not None and auth_valid_date < ref_date:
            return VerificationResult(
                source=record.get("source", MOCK_SOURCE_LABEL),
                timestamp=now_iso,
                document_id=doc_id,
                reference_number=ref_no,
                compared_fields=compared,
                status="expired",
                authority_status=authority_status,
                attempts=attempts,
                message=(
                    f"Authority record valid_until ({auth_valid}) is before reference date "
                    f"({ref_date.isoformat()}) (potential mismatch, needs human verification)."
                ),
            ).model_dump()

    return VerificationResult(
        source=record.get("source", MOCK_SOURCE_LABEL),
        timestamp=now_iso,
        document_id=doc_id,
        reference_number=ref_no,
        compared_fields=compared,
        status="verified",
        authority_status=authority_status,
        attempts=attempts,
        message="All compared fields match the mock issuing-authority record.",
    ).model_dump()


VERIFICATION_STATUS_ORDER = (
    "mismatch_detected",
    "expired",
    "manual_review_required",
    "source_unavailable",
    "verification_pending",
    "verified",
)

REVIEW_STATUS_RANK = {
    "clear": 0,
    "manual_review_required": 1,
    "flagged": 2,
}


def compute_verification_status(ver_docs: dict[str, dict]) -> str:
    """Return the worst verification status across an application's documents."""
    if not ver_docs:
        return "verification_pending"
    statuses = [doc.get("status") for doc in ver_docs.values()]
    for candidate in VERIFICATION_STATUS_ORDER:
        if candidate in statuses:
            return candidate
    return "verification_pending"


def verification_to_review_status(ver_docs: dict[str, dict]) -> str:
    """Map document verification outcomes to a combined-review equivalent status."""
    if not ver_docs:
        return "manual_review_required"
    for doc in ver_docs.values():
        if doc.get("authority_status") == "revoked" or doc.get("status") in (
            "mismatch_detected",
            "expired",
        ):
            return "flagged"
    for doc in ver_docs.values():
        if doc.get("status") in (
            "manual_review_required",
            "source_unavailable",
            "verification_pending",
        ):
            return "manual_review_required"
    return "clear"


def compute_review_status(validation_status: str, ver_docs: dict[str, dict]) -> str:
    """Combine document-validation status and authority verification into overall review status."""
    ver_derived = verification_to_review_status(ver_docs)
    val_rank = REVIEW_STATUS_RANK.get(validation_status, 1)
    ver_rank = REVIEW_STATUS_RANK.get(ver_derived, 1)
    return validation_status if val_rank >= ver_rank else ver_derived


_VERIFICATION_CACHE: dict[tuple, dict] = {}


def clear_verification_cache() -> None:
    """Clear in-memory application verification cache."""
    _VERIFICATION_CACHE.clear()


def verify_application(
    institution_id: str,
    dataset_dir: str | Path,
    reference_date: date | None = None,
    authority_service: MockAuthorityService | None = None,
    ocr_confidence_threshold: float = OCR_CONFIDENCE_THRESHOLD,
    extracted_app: dict | None = None,
    persist_alerts: bool = True,
) -> dict:
    """Extract and verify all documents in an institution's application folder."""
    ref_date = reference_date or date.today()
    dataset_name = resolve_dataset_name(dataset_dir)
    app_folder = Path(dataset_dir) / institution_id

    can_cache = (
        extracted_app is None
        and authority_service is not None
        and authority_service.outage_rate == 0.0
        and authority_service.delay_seconds == 0.0
        and not getattr(authority_service, "_custom_records", False)
    )
    cache_key: tuple | None = None
    if can_cache and app_folder.is_dir():
        reg_path = getattr(authority_service, "registry_path", MOCK_AUTHORITY_REGISTRY_PATH)
        reg_mtime = reg_path.stat().st_mtime_ns if Path(reg_path).is_file() else 0
        cache_key = (
            dataset_name,
            ref_date.isoformat(),
            str(app_folder.resolve()),
            app_files_signature(app_folder),
            reg_mtime,
            ocr_confidence_threshold,
        )
        cached = _VERIFICATION_CACHE.get(cache_key)
        if cached is not None:
            result = copy.deepcopy(cached)
            if persist_alerts:
                generate_alerts_from_verification(
                    result,
                    dataset=dataset_name,
                    reference_date=ref_date.isoformat(),
                )
            return result

    if extracted_app is None:
        extracted_app = extract_application(app_folder)
    service = authority_service if authority_service is not None else MockAuthorityService()

    results: dict[str, dict] = {}
    for doc_id, doc_data in extracted_app.get("documents", {}).items():
        results[doc_id] = verify_document(
            doc=doc_data,
            authority_service=service,
            reference_date=ref_date,
            ocr_confidence_threshold=ocr_confidence_threshold,
        )

    result = {
        "institution_id": institution_id,
        "dataset": dataset_name,
        "source": MOCK_SOURCE_LABEL,
        "reference_date": ref_date.isoformat(),
        "documents": results,
    }
    if cache_key is not None:
        _VERIFICATION_CACHE[cache_key] = copy.deepcopy(result)
    if persist_alerts:
        generate_alerts_from_verification(
            result,
            dataset=dataset_name,
            reference_date=ref_date.isoformat(),
        )
    return result

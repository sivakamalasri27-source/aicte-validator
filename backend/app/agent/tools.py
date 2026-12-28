"""Read-only tools wrapping existing backend logic for the Officer Agent."""

from datetime import date
import re

from backend.app import config
from backend.app.alerts.alerts import list_alerts
from backend.app.audit.logger import read_audit_entries
from backend.app.core.pipeline import extract_application
from backend.app.rag.explain import explain
from backend.app.validation.engine import validate_application
from backend.app.verification.mock_authority import MockAuthorityService
from backend.app.verification.service import (
    compute_review_status,
    compute_verification_status,
    verify_application,
)

INSTITUTION_ID_PATTERN = re.compile(r"^SYN-\d{4}$")


def _validate_scope_inputs(institution_id: str, dataset: str) -> tuple[str, str]:
    """Validate synthetic institution_id and dataset allow-list to block traversal."""
    if not INSTITUTION_ID_PATTERN.fullmatch(institution_id or ""):
        raise ValueError(
            f"Invalid institution_id '{institution_id}'. Expected SYN-XXXX."
        )
    if dataset not in config.DATASET_DIRS:
        allowed = ", ".join(sorted(config.DATASET_DIRS))
        raise ValueError(f"Invalid dataset '{dataset}'. Allowed values: {allowed}.")
    return institution_id, dataset


def get_application_detail(
    institution_id: str,
    dataset: str = "clean",
    reference_date: str | date | None = None,
) -> dict:
    """
    Read-only tool returning extracted PDF fields, checklist validation findings,
    and mock authority verification statuses for one institution. Never writes alerts
    or modifies status.
    """
    _validate_scope_inputs(institution_id, dataset)
    dataset_dir = config.DATASET_DIRS[dataset]
    app_folder = (dataset_dir / institution_id).resolve()
    if app_folder.parent != dataset_dir.resolve() or not app_folder.is_dir():
        raise FileNotFoundError(
            f"Application folder not found for '{institution_id}' in dataset '{dataset}'."
        )

    if isinstance(reference_date, date):
        parsed_ref = reference_date
    elif isinstance(reference_date, str) and reference_date.strip():
        parsed_ref = date.fromisoformat(reference_date.strip())
    else:
        parsed_ref = date.today()

    extracted = extract_application(app_folder)
    val_res = validate_application(
        institution_id=institution_id,
        dataset_dir=dataset_dir,
        reference_date=parsed_ref,
        verify=False,
        extracted_app=extracted,
        persist_alerts=False,
    )
    ver_res = verify_application(
        institution_id=institution_id,
        dataset_dir=dataset_dir,
        reference_date=parsed_ref,
        authority_service=MockAuthorityService(outage_rate=0.0),
        extracted_app=extracted,
        persist_alerts=False,
    )
    ver_docs = ver_res.get("documents", {})
    verification_status = compute_verification_status(ver_docs)
    review_status = compute_review_status(val_res["overall_status"], ver_docs)

    return {
        "institution_id": institution_id,
        "dataset": dataset,
        "reference_date": parsed_ref.isoformat(),
        "overall_status": val_res["overall_status"],
        "verification_status": verification_status,
        "review_status": review_status,
        "severity_summary": val_res.get("severity_summary", {}),
        "findings": val_res.get("findings", []),
        "documents": extracted.get("documents", {}),
        "verification_source": ver_res.get("source"),
        "verification_documents": ver_docs,
    }


def get_application_alerts(
    institution_id: str,
    dataset: str = "clean",
    reference_date: str | None = None,
) -> list[dict]:
    """
    Read-only tool returning stored alerts for the selected institution,
    filtered by dataset and reference_date. Does not resolve or create alerts.
    """
    _validate_scope_inputs(institution_id, dataset)
    ref_iso = None
    if reference_date and str(reference_date).strip():
        ref_iso = date.fromisoformat(str(reference_date).strip()).isoformat()
    return list_alerts(
        institution_id=institution_id,
        dataset=dataset,
        reference_date=ref_iso,
    )


def search_handbook(question: str, k: int = 4) -> dict:
    """
    Read-only tool querying the AICTE Approval Process Handbook using the existing
    hybrid RAG retriever and dual-signal relevance gate.
    """
    cleaned = (question or "").strip()
    if not cleaned:
        return {
            "answer": "Not found in the handbook.",
            "citations": [],
            "mode": "extractive",
            "handbook_loaded": True,
        }
    return explain(question=cleaned[:500], k=k, mode="extractive", retriever="hybrid")


def get_audit_history(institution_id: str, limit: int = 20) -> list[dict]:
    """
    Read-only tool returning recent audit log entries for an institution (newest first).
    Should only be invoked for officer or admin roles.
    """
    if not INSTITUTION_ID_PATTERN.fullmatch(institution_id or ""):
        raise ValueError(
            f"Invalid institution_id '{institution_id}'. Expected SYN-XXXX."
        )
    return read_audit_entries(institution_id=institution_id, limit=limit)

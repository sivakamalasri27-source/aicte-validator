import copy
from datetime import date
from functools import lru_cache
import json
from pathlib import Path

from backend.app.alerts.alerts import generate_alerts_from_validation
from backend.app.config import (
    CHECKLIST_PATH,
    MOCK_RECORDS_PATH,
    OCR_CONFIDENCE_THRESHOLD,
    RAG_CHUNKS_PATH,
    RULE_HANDBOOK_QUERIES,
    resolve_dataset_name,
)
from backend.app.core.pipeline import app_files_signature, extract_application
from backend.app.rag.explain import explain
from backend.app.schemas import Finding
from backend.app.validation.rules import (
    check_expired_document,
    check_expiring_soon,
    check_id_inconsistent,
    check_land_area_mismatch,
    check_land_below_minimum,
    check_low_confidence_extraction,
    check_missing_document,
    check_name_inconsistent,
    check_suspicious_land_value,
    check_verification_status,
)
from backend.app.verification.mock_authority import MockAuthorityService
from backend.app.verification.service import verify_document

ALL_RULES_APPLIED = [
    "MISSING_DOCUMENT",
    "EXPIRED_DOCUMENT",
    "EXPIRING_SOON",
    "SUSPICIOUS_VALUE",
    "LAND_AREA_MISMATCH",
    "LAND_BELOW_MINIMUM",
    "NAME_INCONSISTENT",
    "ID_INCONSISTENT",
    "LOW_CONFIDENCE_EXTRACTION",
]


def load_checklist(checklist_path: Path = CHECKLIST_PATH) -> dict:
    """Load the EoA regulatory checklist JSON."""
    return json.loads(Path(checklist_path).read_text(encoding="utf-8"))


def load_mock_records(records_path: Path = MOCK_RECORDS_PATH) -> dict[str, dict]:
    """Load mock AICTE institution records keyed by institution_id."""
    records = json.loads(Path(records_path).read_text(encoding="utf-8"))
    return {rec["institution_id"]: rec for rec in records}


@lru_cache(maxsize=64)
def _cached_handbook_lookup(rule_id: str, chunks_mtime: float) -> str | None:
    """Cached lookup returning an advisory handbook citation string for a rule_id."""
    query = RULE_HANDBOOK_QUERIES.get(rule_id)
    if not query or chunks_mtime <= 0.0:
        return None
    try:
        res = explain(query, k=1, mode="extractive", retriever="hybrid")
    except Exception:
        return None
    citations = res.get("citations") or []
    if not citations:
        return None
    top = citations[0]
    return (
        f"Suggested reference, verify against the handbook — "
        f"Page {top['page']} ({top['source']}): {top['snippet']}"
    )


def clear_handbook_cache() -> None:
    """Clear cached rule-to-handbook lookups after re-indexing."""
    _cached_handbook_lookup.cache_clear()


def _attach_handbook_references(findings: list[Finding]) -> None:
    """Populate handbook_reference on findings when a handbook index is available."""
    chunks_mtime = (
        RAG_CHUNKS_PATH.stat().st_mtime if RAG_CHUNKS_PATH.is_file() else 0.0
    )
    if chunks_mtime <= 0.0:
        return
    for finding in findings:
        finding.handbook_reference = _cached_handbook_lookup(
            finding.rule_id, chunks_mtime
        )


def determine_overall_status(findings: list[Finding]) -> str:
    """Compute overall_status: manual_review_required > flagged > clear."""
    if any(f.status == "manual_review_required" for f in findings):
        return "manual_review_required"
    if any(f.severity in ("warning", "critical") or f.status == "flagged" for f in findings):
        return "flagged"
    return "clear"


def run_validation_rules(
    extracted_app: dict,
    checklist: dict,
    mock_record: dict | None,
    reference_date: date | None = None,
    ocr_confidence_threshold: float = OCR_CONFIDENCE_THRESHOLD,
    verification_results: dict[str, dict] | None = None,
) -> dict:
    """Evaluate all checklist-driven validation rules on an extracted application dict."""
    ref_date = reference_date or date.today()
    documents = extracted_app.get("documents", {})
    findings: list[Finding] = []

    for doc_cfg in checklist.get("required_documents", []):
        doc_id = doc_cfg["id"]
        doc_data = documents.get(doc_id)

        missing_finding = check_missing_document(doc_cfg, doc_data)
        if missing_finding:
            findings.append(missing_finding)
            if verification_results and doc_id in verification_results:
                ver_finding = check_verification_status(
                    doc_cfg, doc_data, verification_results[doc_id]
                )
                if ver_finding:
                    findings.append(ver_finding)
            continue

        for finding in (
            check_expired_document(doc_cfg, doc_data, ref_date),
            check_expiring_soon(doc_cfg, doc_data, ref_date),
            check_suspicious_land_value(doc_cfg, doc_data, mock_record),
            check_land_area_mismatch(doc_cfg, doc_data, mock_record),
            check_land_below_minimum(doc_cfg, doc_data),
        ):
            if finding:
                findings.append(finding)

        findings.extend(
            check_low_confidence_extraction(doc_cfg, doc_data, ocr_confidence_threshold)
        )

        if verification_results and doc_id in verification_results:
            ver_finding = check_verification_status(
                doc_cfg, doc_data, verification_results[doc_id]
            )
            if ver_finding:
                findings.append(ver_finding)

    findings.extend(check_name_inconsistent(extracted_app, mock_record, checklist))
    findings.extend(check_id_inconsistent(extracted_app, checklist))

    if verification_results:
        for f in findings:
            if f.document_id and f.document_id in verification_results:
                f.evidence.verification = verification_results[f.document_id]

    _attach_handbook_references(findings)

    severity_summary = {"info": 0, "warning": 0, "critical": 0}
    for f in findings:
        severity_summary[f.severity] += 1

    result = {
        "institution_id": extracted_app.get("institution_id"),
        "overall_status": determine_overall_status(findings),
        "findings": [f.model_dump() for f in findings],
        "severity_summary": severity_summary,
        "reference_date": ref_date.isoformat(),
    }
    if verification_results is not None:
        result["verification_results"] = verification_results
    return result


_VALIDATION_CACHE: dict[tuple, dict] = {}


def clear_validation_cache() -> None:
    """Clear in-memory application validation cache."""
    _VALIDATION_CACHE.clear()


def _file_mtime_ns(path: Path) -> int:
    return path.stat().st_mtime_ns if path.is_file() else 0


def validate_application(
    institution_id: str,
    dataset_dir: str | Path,
    reference_date: date | None = None,
    ocr_confidence_threshold: float = OCR_CONFIDENCE_THRESHOLD,
    verify: bool = False,
    authority_service: MockAuthorityService | None = None,
    extracted_app: dict | None = None,
    persist_alerts: bool = True,
) -> dict:
    """Extract and validate an institution's application folder against checklist & mock records."""
    ref_date = reference_date or date.today()
    dataset_name = resolve_dataset_name(dataset_dir)
    app_folder = Path(dataset_dir) / institution_id

    can_cache = extracted_app is None and (
        not verify
        or (
            authority_service is not None
            and authority_service.outage_rate == 0.0
            and authority_service.delay_seconds == 0.0
            and not getattr(authority_service, "_custom_records", False)
        )
    )
    cache_key: tuple | None = None
    if can_cache and app_folder.is_dir():
        cache_key = (
            dataset_name,
            ref_date.isoformat(),
            str(app_folder.resolve()),
            app_files_signature(app_folder),
            _file_mtime_ns(CHECKLIST_PATH),
            _file_mtime_ns(MOCK_RECORDS_PATH),
            ocr_confidence_threshold,
            verify,
            _file_mtime_ns(RAG_CHUNKS_PATH),
        )
        cached = _VALIDATION_CACHE.get(cache_key)
        if cached is not None:
            result = copy.deepcopy(cached)
            if persist_alerts:
                generate_alerts_from_validation(
                    result,
                    dataset=dataset_name,
                    reference_date=ref_date.isoformat(),
                )
            return result

    if extracted_app is None:
        extracted_app = extract_application(app_folder)
    checklist = load_checklist()
    mock_records = load_mock_records()
    mock_record = mock_records.get(institution_id)

    verification_results: dict[str, dict] | None = None
    if verify:
        service = authority_service if authority_service is not None else MockAuthorityService()
        verification_results = {}
        for doc_id, doc_data in extracted_app.get("documents", {}).items():
            verification_results[doc_id] = verify_document(
                doc=doc_data,
                authority_service=service,
                reference_date=ref_date,
                ocr_confidence_threshold=ocr_confidence_threshold,
            )

    result = run_validation_rules(
        extracted_app=extracted_app,
        checklist=checklist,
        mock_record=mock_record,
        reference_date=ref_date,
        ocr_confidence_threshold=ocr_confidence_threshold,
        verification_results=verification_results,
    )
    result["dataset"] = dataset_name
    if cache_key is not None:
        _VALIDATION_CACHE[cache_key] = copy.deepcopy(result)
    if persist_alerts:
        generate_alerts_from_validation(
            result,
            dataset=dataset_name,
            reference_date=ref_date.isoformat(),
        )
    return result

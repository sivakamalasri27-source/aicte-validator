from collections import Counter
from datetime import date
from pathlib import Path
import re
import uuid

from fastapi import FastAPI, File, HTTPException, Query, UploadFile

from backend.app.alerts.alerts import (
    generate_alerts_from_validation,
    generate_alerts_from_verification,
    list_alerts,
    resolve_alert,
)
from backend.app.audit.logger import log_validation_run, read_audit_entries
from backend.app.audit.reviews import (
    ALLOWED_REVIEW_DECISIONS,
    list_reviews,
    save_review,
)
from backend.app.config import DATASET_DIRS, SYNTHETIC_APPS_DIR, UPLOAD_DIR
from backend.app.core.ocr import extract_text
from backend.app.core.pipeline import extract_application
from backend.app.rag.explain import explain
from backend.app.rag.ingest import ingest_handbook
from backend.app.schemas import RagAskRequest, ReviewRequest
from backend.app.validation.engine import (
    ALL_RULES_APPLIED,
    clear_handbook_cache,
    load_checklist,
    load_mock_records,
    run_validation_rules,
    validate_application,
)
from backend.app.verification.mock_authority import MockAuthorityService
from backend.app.verification.service import verify_application, verify_document

# In-memory cache for GET /applications keyed by (dataset, reference_date_iso)
_APPLICATIONS_CACHE: dict[tuple[str, str], list[dict]] = {}

# Pattern used to validate synthetic institution IDs and prevent path traversal
INSTITUTION_ID_PATTERN = re.compile(r"^SYN-\d{4}$")

# Initialize the FastAPI application
app = FastAPI(
    title="AICTE Application Validator",
    description="Decision-support API for AICTE application validation and compliance verification.",
)

# Ensure the uploads directory exists
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)


async def _save_uploaded_pdf(file: UploadFile) -> tuple[str, Path, int]:
    """Validate that an uploaded file is a PDF, save it with a unique name, and return metadata."""
    # Reject files without a .pdf extension
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(
            status_code=400,
            detail="Only PDF files are allowed. Please upload a file with a .pdf extension.",
        )

    # Reject files whose MIME type explicitly indicates a non-PDF format
    if file.content_type and file.content_type not in (
        "application/pdf",
        "application/octet-stream",
    ):
        raise HTTPException(
            status_code=400,
            detail="Invalid content type. Only PDF files (application/pdf) are accepted.",
        )

    # Read file bytes and generate a unique filename to avoid collisions
    contents = await file.read()
    original_name = Path(file.filename).name
    unique_filename = f"{uuid.uuid4().hex}_{original_name}"
    destination = UPLOAD_DIR / unique_filename

    # Save the uploaded PDF to UPLOAD_DIR
    destination.write_bytes(contents)

    return unique_filename, destination, len(contents)


# Health check endpoint to verify the API server is running
@app.get("/health")
def health_check():
    return {"status": "ok"}


# PDF upload endpoint that validates the file type and stores it with a unique filename
@app.post("/upload")
async def upload_pdf(file: UploadFile = File(...)):
    unique_filename, _, file_size = await _save_uploaded_pdf(file)
    return {
        "filename": unique_filename,
        "file_size": file_size,
    }


# PDF text extraction endpoint that saves the PDF and extracts text per page
@app.post("/extract")
async def extract_pdf_text(file: UploadFile = File(...)):
    unique_filename, destination, _ = await _save_uploaded_pdf(file)

    try:
        pages = extract_text(destination)
    except (ValueError, FileNotFoundError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    return {
        "filename": unique_filename,
        "pages": pages,
        "total_pages": len(pages),
    }


# Extract structured fields for all documents in a synthetic application folder
@app.get("/applications/{institution_id}/extract")
def extract_application_fields(
    institution_id: str,
    dataset: str = Query("clean"),
):
    if not INSTITUTION_ID_PATTERN.fullmatch(institution_id):
        raise HTTPException(
            status_code=400,
            detail="Invalid institution_id format. Expected pattern: SYN-XXXX (e.g., SYN-0001).",
        )

    if dataset not in DATASET_DIRS:
        allowed = ", ".join(sorted(DATASET_DIRS))
        raise HTTPException(
            status_code=400,
            detail=f"Invalid dataset '{dataset}'. Allowed values: {allowed}.",
        )

    dataset_dir = DATASET_DIRS[dataset]
    app_folder = (dataset_dir / institution_id).resolve()
    if app_folder.parent != dataset_dir.resolve() or not app_folder.is_dir():
        raise HTTPException(
            status_code=404,
            detail=f"Application folder not found for institution '{institution_id}'.",
        )

    try:
        return extract_application(app_folder)
    except (ValueError, FileNotFoundError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


# Validate an institution's application folder against checklist rules and log audit entry
@app.get("/applications/{institution_id}/validate")
def validate_institution_application(
    institution_id: str,
    dataset: str = Query("clean"),
    reference_date: str | None = Query(None),
    verify: bool = Query(False),
):
    if not INSTITUTION_ID_PATTERN.fullmatch(institution_id):
        raise HTTPException(
            status_code=400,
            detail="Invalid institution_id format. Expected pattern: SYN-XXXX (e.g., SYN-0001).",
        )

    if dataset not in DATASET_DIRS:
        allowed = ", ".join(sorted(DATASET_DIRS))
        raise HTTPException(
            status_code=400,
            detail=f"Invalid dataset '{dataset}'. Allowed values: {allowed}.",
        )

    parsed_ref_date: date | None = None
    if reference_date is not None:
        try:
            parsed_ref_date = date.fromisoformat(reference_date)
        except ValueError as exc:
            raise HTTPException(
                status_code=400,
                detail="Invalid reference_date format. Expected YYYY-MM-DD.",
            ) from exc

    dataset_dir = DATASET_DIRS[dataset]
    app_folder = (dataset_dir / institution_id).resolve()
    if app_folder.parent != dataset_dir.resolve() or not app_folder.is_dir():
        raise HTTPException(
            status_code=404,
            detail=f"Application folder not found for institution '{institution_id}' in dataset '{dataset}'.",
        )

    try:
        result = validate_application(
            institution_id=institution_id,
            dataset_dir=dataset_dir,
            reference_date=parsed_ref_date,
            verify=verify,
        )
    except (ValueError, FileNotFoundError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    rules_applied = list(ALL_RULES_APPLIED)
    if verify:
        rules_applied.extend(["VERIFICATION_FAILED", "VERIFICATION_PENDING"])

    records_checked = sorted(p.name for p in app_folder.glob("*.pdf")) + [
        "eoa_checklist.json",
        "mock_aicte_records.json",
    ]
    log_validation_run(
        institution_id=institution_id,
        dataset=dataset,
        rules_applied=rules_applied,
        records_checked=records_checked,
        findings=result["findings"],
        overall_status=result["overall_status"],
    )
    generate_alerts_from_validation(result)

    return result


# Verify all documents in an institution's application folder against the mock authority
@app.get("/applications/{institution_id}/verify")
def verify_institution_application(
    institution_id: str,
    dataset: str = Query("clean"),
    reference_date: str | None = Query(None),
):
    if not INSTITUTION_ID_PATTERN.fullmatch(institution_id):
        raise HTTPException(
            status_code=400,
            detail="Invalid institution_id format. Expected pattern: SYN-XXXX (e.g., SYN-0001).",
        )

    if dataset not in DATASET_DIRS:
        allowed = ", ".join(sorted(DATASET_DIRS))
        raise HTTPException(
            status_code=400,
            detail=f"Invalid dataset '{dataset}'. Allowed values: {allowed}.",
        )

    parsed_ref_date: date | None = None
    if reference_date is not None:
        try:
            parsed_ref_date = date.fromisoformat(reference_date)
        except ValueError as exc:
            raise HTTPException(
                status_code=400,
                detail="Invalid reference_date format. Expected YYYY-MM-DD.",
            ) from exc

    dataset_dir = DATASET_DIRS[dataset]
    app_folder = (dataset_dir / institution_id).resolve()
    if app_folder.parent != dataset_dir.resolve() or not app_folder.is_dir():
        raise HTTPException(
            status_code=404,
            detail=f"Application folder not found for institution '{institution_id}' in dataset '{dataset}'.",
        )

    try:
        result = verify_application(
            institution_id=institution_id,
            dataset_dir=dataset_dir,
            reference_date=parsed_ref_date,
        )
    except (ValueError, FileNotFoundError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    records_checked = sorted(p.name for p in app_folder.glob("*.pdf")) + [
        "mock_authority_registry.json",
    ]
    doc_statuses = [d.get("status") for d in result["documents"].values()]
    if "mismatch_detected" in doc_statuses or "expired" in doc_statuses:
        audit_status = "flagged"
    elif "manual_review_required" in doc_statuses or "source_unavailable" in doc_statuses:
        audit_status = "manual_review_required"
    else:
        audit_status = "clear"

    log_validation_run(
        institution_id=institution_id,
        dataset=dataset,
        rules_applied=["MOCK_AUTHORITY_VERIFICATION"],
        records_checked=records_checked,
        findings=list(result["documents"].values()),
        overall_status=audit_status,
    )

    return result


# List stored alerts with optional filters
@app.get("/alerts")
def get_alerts(
    institution_id: str | None = Query(None),
    status: str | None = Query(None),
    severity: str | None = Query(None),
):
    return {"alerts": list_alerts(institution_id=institution_id, status=status, severity=severity)}


# Mark an alert as resolved
@app.post("/alerts/{alert_id}/resolve")
def resolve_alert_endpoint(alert_id: str):
    updated = resolve_alert(alert_id)
    if updated is None:
        raise HTTPException(status_code=404, detail=f"Alert '{alert_id}' not found.")
    return updated


# Generate deduplicated alerts for all applications in a dataset
@app.post("/alerts/generate")
def generate_alerts_for_dataset(
    dataset: str = Query("clean"),
    reference_date: str | None = Query(None),
):
    if dataset not in DATASET_DIRS:
        allowed = ", ".join(sorted(DATASET_DIRS))
        raise HTTPException(
            status_code=400,
            detail=f"Invalid dataset '{dataset}'. Allowed values: {allowed}.",
        )

    parsed_ref_date = date.today()
    if reference_date is not None:
        try:
            parsed_ref_date = date.fromisoformat(reference_date)
        except ValueError as exc:
            raise HTTPException(
                status_code=400,
                detail="Invalid reference_date format. Expected YYYY-MM-DD.",
            ) from exc

    dataset_dir = DATASET_DIRS[dataset]
    authority_svc = MockAuthorityService(outage_rate=0.0)
    before_ids = {a["id"] for a in list_alerts()}

    folders = sorted(
        p for p in dataset_dir.glob("SYN-*")
        if p.is_dir() and INSTITUTION_ID_PATTERN.fullmatch(p.name)
    )
    for folder in folders:
        inst_id = folder.name
        validate_application(
            institution_id=inst_id,
            dataset_dir=dataset_dir,
            reference_date=parsed_ref_date,
        )
        verify_application(
            institution_id=inst_id,
            dataset_dir=dataset_dir,
            reference_date=parsed_ref_date,
            authority_service=authority_svc,
        )

    after_alerts = list_alerts()
    created_count = sum(1 for a in after_alerts if a["id"] not in before_ids)
    open_count = sum(1 for a in after_alerts if a.get("status") == "open")

    return {
        "dataset": dataset,
        "reference_date": parsed_ref_date.isoformat(),
        "created_count": created_count,
        "total_open_alerts": open_count,
    }


# Ask a regulatory question against the indexed AICTE handbook
@app.post("/rag/ask")
def ask_handbook(payload: RagAskRequest):
    question = payload.question.strip()
    if not question:
        raise HTTPException(
            status_code=400,
            detail="Question must not be empty.",
        )
    if len(question) > 500:
        raise HTTPException(
            status_code=400,
            detail="Question exceeds maximum length of 500 characters.",
        )

    try:
        return explain(
            question=question,
            mode=payload.mode,
            retriever=payload.retriever,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


# Re-ingest handbook PDFs from data/handbook/ and rebuild search indexes
@app.post("/rag/reindex")
def reindex_handbook():
    try:
        summary = ingest_handbook()
        clear_handbook_cache()
        return summary
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


# List summary rows for all applications in a dataset (cached per dataset & reference_date)
@app.get("/applications")
def list_applications(
    dataset: str = Query("clean"),
    reference_date: str | None = Query(None),
    refresh: bool = Query(False),
):
    if dataset not in DATASET_DIRS:
        allowed = ", ".join(sorted(DATASET_DIRS))
        raise HTTPException(
            status_code=400,
            detail=f"Invalid dataset '{dataset}'. Allowed values: {allowed}.",
        )

    parsed_ref_date = date.today()
    if reference_date is not None:
        try:
            parsed_ref_date = date.fromisoformat(reference_date)
        except ValueError as exc:
            raise HTTPException(
                status_code=400,
                detail="Invalid reference_date format. Expected YYYY-MM-DD.",
            ) from exc

    cache_key = (dataset, parsed_ref_date.isoformat())
    if refresh or cache_key not in _APPLICATIONS_CACHE:
        dataset_dir = DATASET_DIRS[dataset]
        checklist = load_checklist()
        mock_records = load_mock_records()
        authority_svc = MockAuthorityService(outage_rate=0.0)

        rows: list[dict] = []
        folders = sorted(
            p for p in dataset_dir.glob("SYN-*")
            if p.is_dir() and INSTITUTION_ID_PATTERN.fullmatch(p.name)
        )
        for folder in folders:
            inst_id = folder.name
            extracted_app = extract_application(folder)
            mock_rec = mock_records.get(inst_id)
            val_res = run_validation_rules(
                extracted_app=extracted_app,
                checklist=checklist,
                mock_record=mock_rec,
                reference_date=parsed_ref_date,
            )

            ver_counts: Counter = Counter()
            ver_docs: dict[str, dict] = {}
            for doc_id, doc_data in extracted_app.get("documents", {}).items():
                ver_res = verify_document(
                    doc=doc_data,
                    authority_service=authority_svc,
                    reference_date=parsed_ref_date,
                )
                ver_docs[doc_id] = ver_res
                ver_counts[ver_res["status"]] += 1

            # Ensure alerts are automatically generated and deduplicated
            generate_alerts_from_validation(val_res)
            generate_alerts_from_verification(
                {"institution_id": inst_id, "documents": ver_docs}
            )

            rule_counts: Counter = Counter()
            for finding in val_res["findings"]:
                rule_counts[finding["rule_id"]] += 1

            inst_name = mock_rec.get("name") if mock_rec else inst_id
            rows.append(
                {
                    "institution_id": inst_id,
                    "name": inst_name,
                    "overall_status": val_res["overall_status"],
                    "severity_counts": val_res["severity_summary"],
                    "rule_counts": dict(rule_counts),
                    "verification_summary": dict(ver_counts),
                }
            )
        _APPLICATIONS_CACHE[cache_key] = rows
        was_cached = False
    else:
        was_cached = True

    open_alerts = list_alerts(status="open")
    open_alert_counts: Counter = Counter(a.get("institution_id") for a in open_alerts)

    enriched = [
        {**row, "open_alert_count": open_alert_counts.get(row["institution_id"], 0)}
        for row in _APPLICATIONS_CACHE[cache_key]
    ]

    return {
        "dataset": dataset,
        "reference_date": parsed_ref_date.isoformat(),
        "cached": was_cached,
        "applications": enriched,
    }


# Read recent audit log entries (newest first, capped at 200)
@app.get("/audit")
def get_audit_entries(
    institution_id: str | None = Query(None),
    limit: int = Query(50),
):
    if institution_id is not None and not INSTITUTION_ID_PATTERN.fullmatch(institution_id):
        raise HTTPException(
            status_code=400,
            detail="Invalid institution_id format. Expected pattern: SYN-XXXX (e.g., SYN-0001).",
        )
    entries = read_audit_entries(institution_id=institution_id, limit=limit)
    return {"entries": entries, "count": len(entries)}


# Record an officer review decision on a finding and log it in the audit trail
@app.post("/reviews")
def create_review(payload: ReviewRequest):
    if not INSTITUTION_ID_PATTERN.fullmatch(payload.institution_id):
        raise HTTPException(
            status_code=400,
            detail="Invalid institution_id format. Expected pattern: SYN-XXXX (e.g., SYN-0001).",
        )

    if payload.decision not in ALLOWED_REVIEW_DECISIONS:
        allowed = ", ".join(ALLOWED_REVIEW_DECISIONS)
        raise HTTPException(
            status_code=400,
            detail=f"Invalid decision '{payload.decision}'. Allowed values: {allowed}.",
        )

    reviewer = payload.reviewer.strip()
    if not reviewer:
        raise HTTPException(status_code=400, detail="Reviewer name must not be empty.")

    comment = payload.comment.strip()
    if len(comment) > 500:
        raise HTTPException(
            status_code=400,
            detail="Comment exceeds maximum length of 500 characters.",
        )

    if not payload.finding_id and not payload.rule_id:
        raise HTTPException(
            status_code=400,
            detail="Either finding_id or rule_id must be provided.",
        )

    review = save_review(
        institution_id=payload.institution_id,
        decision=payload.decision,
        reviewer=reviewer,
        comment=comment,
        finding_id=payload.finding_id,
        rule_id=payload.rule_id,
        document_id=payload.document_id,
    )

    log_validation_run(
        institution_id=payload.institution_id,
        dataset="review",
        rules_applied=["OFFICER_REVIEW"],
        records_checked=["reviews.jsonl"],
        findings=[review],
        overall_status=payload.decision,
    )

    return review


# List officer reviews for an institution (or all reviews if institution_id is omitted)
@app.get("/reviews")
def get_reviews(institution_id: str | None = Query(None)):
    if institution_id is not None and not INSTITUTION_ID_PATTERN.fullmatch(institution_id):
        raise HTTPException(
            status_code=400,
            detail="Invalid institution_id format. Expected pattern: SYN-XXXX (e.g., SYN-0001).",
        )
    return {"reviews": list_reviews(institution_id=institution_id)}

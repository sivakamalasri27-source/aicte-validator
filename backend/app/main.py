from collections import Counter
from contextlib import asynccontextmanager
from datetime import date
import hashlib
from pathlib import Path
import re
import uuid

from fastapi import Depends, FastAPI, File, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
import pymupdf

from backend.app import config

# Ensure project .env is loaded (with override=False) before any settings/lifespan checks
config.load_project_env()
from backend.app.agent.graph import run_agent_chat
from backend.app.alerts.alerts import (
    generate_alerts_from_validation,
    generate_alerts_from_verification,
    list_alerts,
    resolve_alert,
    summarize_alerts,
)
from backend.app.audit.logger import (
    log_security_event,
    log_validation_run,
    read_audit_entries,
)
from backend.app.audit.reviews import (
    ALLOWED_REVIEW_DECISIONS,
    list_reviews,
    save_review,
)
from backend.app.auth.dependencies import (
    client_ip_from_request,
    enforce_institution_scope,
    require_roles,
)
from backend.app.auth.security import (
    check_rate_limit,
    clear_failed_logins,
    create_access_token,
    get_jwt_secret,
    is_user_locked,
    record_failed_login,
)
from backend.app.auth.users import (
    get_user,
    list_public_users,
    sanitize_user,
    verify_password,
)
from backend.app.config import UPLOAD_DIR
from backend.app.core.ocr import extract_text
from backend.app.core.pipeline import extract_application
from backend.app.rag.explain import explain, is_handbook_loaded
from backend.app.rag.ingest import ingest_handbook
from backend.app.schemas import (
    AgentChatRequest,
    AgentChatResponse,
    LoginRequest,
    RagAskRequest,
    ReviewRequest,
)
from backend.app.validation.engine import (
    ALL_RULES_APPLIED,
    clear_handbook_cache,
    load_mock_records,
    validate_application,
)
from backend.app.verification.mock_authority import MockAuthorityService
from backend.app.verification.service import (
    compute_review_status,
    compute_verification_status,
    verification_to_review_status,
    verify_application,
)

# In-memory cache keyed by (dataset, reference_date_iso)
_APPLICATIONS_CACHE: dict[tuple[str, str], list[dict]] = {}

# Pattern used to validate synthetic institution IDs and prevent path traversal
INSTITUTION_ID_PATTERN = re.compile(r"^SYN-\d{4}$")

_DOCS_PATHS = {"/docs", "/docs/oauth2-redirect", "/redoc", "/openapi.json"}


@asynccontextmanager
async def _lifespan(app_instance: FastAPI):
    # Re-ensure .env is loaded cleanly (override=False) and enforce JWT_SECRET outside DEBUG
    config.load_project_env()
    get_jwt_secret()
    yield


# Initialize the FastAPI application (prototype-level security controls)
app = FastAPI(
    title="AICTE Application Validator",
    description="Decision-support API for AICTE application validation and compliance verification.",
    lifespan=_lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=config.get_cors_origins(),
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.middleware("http")
async def security_headers_and_docs_gate(request: Request, call_next):
    # Expose OpenAPI / Swagger docs only in DEBUG mode
    if request.url.path in _DOCS_PATHS and not config.is_debug_mode():
        return JSONResponse({"detail": "Not found."}, status_code=404)

    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    if getattr(request.state, "authenticated", False):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(Exception)
async def generic_exception_handler(request: Request, exc: Exception):
    detail = f"{type(exc).__name__}: {exc}" if config.is_debug_mode() else "Internal server error."
    resp = JSONResponse(status_code=500, content={"detail": detail})
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["X-Frame-Options"] = "DENY"
    resp.headers["Referrer-Policy"] = "no-referrer"
    return resp


def _safe_error_detail(exc: Exception, fallback: str) -> str:
    """Prevent exposing server filesystem paths in non-debug API errors."""
    if config.is_debug_mode():
        return str(exc)
    msg = str(exc)
    base_str = str(config.BASE_DIR)
    if base_str in msg or "\\" in msg or ":/" in msg or "/" in msg:
        return fallback
    return msg or fallback


def _enforce_rate_limit(route_path: str, request: Request) -> None:
    if not check_rate_limit(route_path, client_ip_from_request(request)):
        raise HTTPException(
            status_code=429,
            detail="Rate limit exceeded. Please try again later.",
        )


# Ensure the uploads directory exists
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)


async def _save_uploaded_pdf(
    file: UploadFile,
    current_user: dict,
    request: Request,
) -> tuple[str, Path, int, str, str]:
    """Validate uploaded PDF signature/limits, save under a random UUID filename, and audit-log."""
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

    contents = await file.read()
    if len(contents) > config.MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=400,
            detail="File exceeds the 10 MB maximum size limit.",
        )

    # Verify PDF magic bytes (%PDF-) rather than trusting extension or MIME type
    if not contents.startswith(b"%PDF-"):
        raise HTTPException(
            status_code=400,
            detail="Invalid file signature. Uploaded file must be a valid PDF (%PDF-).",
        )

    try:
        doc = pymupdf.open(stream=contents, filetype="pdf")
    except Exception as exc:
        raise HTTPException(
            status_code=400,
            detail="Unable to open uploaded PDF. The file may be corrupted or invalid.",
        ) from exc

    try:
        if doc.needs_pass or doc.is_encrypted:
            raise HTTPException(
                status_code=400,
                detail="Encrypted or password-protected PDFs are not allowed.",
            )
        page_count = doc.page_count
    finally:
        doc.close()

    max_pages = config.MAX_PDF_PAGES
    if page_count > max_pages:
        raise HTTPException(
            status_code=400,
            detail=(
                f"PDF has {page_count} pages, which exceeds the maximum limit of "
                f"{max_pages} pages."
            ),
        )

    # Store under a random UUID filename; keep the client's filename only as metadata
    original_name = Path(file.filename).name
    stored_filename = f"{uuid.uuid4().hex}.pdf"
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    destination = UPLOAD_DIR / stored_filename
    destination.write_bytes(contents)

    sha256_hex = hashlib.sha256(contents).hexdigest()
    log_security_event(
        "FILE_UPLOAD",
        outcome="uploaded",
        username=current_user["username"],
        role=current_user["role"],
        ip=client_ip_from_request(request),
        institution_id=current_user.get("institution_id") or "-",
        details={
            "stored_filename": stored_filename,
            "original_filename": original_name,
            "file_size": len(contents),
            "sha256": sha256_hex,
        },
    )

    return stored_filename, destination, len(contents), original_name, sha256_hex


# Health check endpoint stays public
@app.get("/health")
def health_check():
    return {"status": "ok"}


# Authenticate username/password and issue a short-lived Bearer JWT
@app.post("/auth/login")
def login_for_access_token(payload: LoginRequest, request: Request):
    _enforce_rate_limit("/auth/login", request)
    ip = client_ip_from_request(request)
    username = payload.username.strip()

    if not username or is_user_locked(username):
        log_security_event(
            "ACCOUNT_LOCKED" if username else "LOGIN_FAILURE",
            outcome="locked" if username else "failed",
            username=username or None,
            ip=ip,
        )
        raise HTTPException(status_code=401, detail="Invalid username or password")

    user = get_user(username)
    if (
        user is None
        or not user.get("active", True)
        or not verify_password(payload.password, user.get("password_hash", ""))
    ):
        locked_now = record_failed_login(username)
        log_security_event(
            "LOGIN_FAILURE",
            outcome="failed",
            username=username,
            role=user.get("role") if user else None,
            ip=ip,
        )
        if locked_now:
            log_security_event(
                "ACCOUNT_LOCKED",
                outcome="locked",
                username=username,
                role=user.get("role") if user else None,
                ip=ip,
            )
        raise HTTPException(status_code=401, detail="Invalid username or password")

    clear_failed_logins(username)
    token = create_access_token(user)
    safe_user = sanitize_user(user)
    request.state.authenticated = True
    log_security_event(
        "LOGIN_SUCCESS",
        outcome="success",
        username=safe_user["username"],
        role=safe_user["role"],
        ip=ip,
        institution_id=safe_user.get("institution_id") or "-",
    )
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": safe_user,
    }


# Return the currently authenticated user profile without password hash
@app.get("/auth/me")
def get_authenticated_me(
    current_user: dict = Depends(require_roles("admin", "officer", "institution")),
):
    return current_user


# Admin-only read-only listing of users (without password hashes)
@app.get("/admin/users")
def list_admin_users(
    current_user: dict = Depends(require_roles("admin")),
):
    return {"users": list_public_users()}


# PDF upload endpoint that validates magic bytes/limits and stores under UUID filename
@app.post("/upload")
async def upload_pdf(
    request: Request,
    file: UploadFile = File(...),
    current_user: dict = Depends(require_roles("admin", "officer", "institution")),
):
    _enforce_rate_limit("/upload", request)
    stored_filename, _, file_size, original_name, sha256_hex = await _save_uploaded_pdf(
        file, current_user, request
    )
    return {
        "filename": stored_filename,
        "original_filename": original_name,
        "file_size": file_size,
        "sha256": sha256_hex,
    }


# PDF text extraction endpoint that saves the PDF and extracts text per page
@app.post("/extract")
async def extract_pdf_text(
    request: Request,
    file: UploadFile = File(...),
    current_user: dict = Depends(require_roles("admin", "officer", "institution")),
):
    _enforce_rate_limit("/extract", request)
    stored_filename, destination, file_size, original_name, sha256_hex = await _save_uploaded_pdf(
        file, current_user, request
    )

    try:
        pages = extract_text(
            destination,
            max_pages=config.MAX_PDF_PAGES,
            time_budget_seconds=config.EXTRACT_TIME_BUDGET_SECONDS,
        )
    except TimeoutError as exc:
        raise HTTPException(
            status_code=408,
            detail=_safe_error_detail(exc, "PDF extraction timed out."),
        ) from exc
    except (ValueError, FileNotFoundError) as exc:
        raise HTTPException(
            status_code=400,
            detail=_safe_error_detail(exc, "Unable to extract text from the uploaded PDF."),
        ) from exc
    except RuntimeError as exc:
        raise HTTPException(
            status_code=500,
            detail=_safe_error_detail(exc, "OCR service failed while processing the PDF."),
        ) from exc

    return {
        "filename": stored_filename,
        "original_filename": original_name,
        "file_size": file_size,
        "sha256": sha256_hex,
        "pages": pages,
        "total_pages": len(pages),
    }


# Extract structured fields for all documents in a synthetic application folder
@app.get("/applications/{institution_id}/extract")
def extract_application_fields(
    institution_id: str,
    request: Request,
    dataset: str = Query("clean"),
    current_user: dict = Depends(require_roles("admin", "officer", "institution")),
):
    if not INSTITUTION_ID_PATTERN.fullmatch(institution_id):
        raise HTTPException(
            status_code=400,
            detail="Invalid institution_id format. Expected pattern: SYN-XXXX (e.g., SYN-0001).",
        )

    enforce_institution_scope(current_user, institution_id, request)

    if dataset not in config.DATASET_DIRS:
        allowed = ", ".join(sorted(config.DATASET_DIRS))
        raise HTTPException(
            status_code=400,
            detail=f"Invalid dataset '{dataset}'. Allowed values: {allowed}.",
        )

    dataset_dir = config.DATASET_DIRS[dataset]
    app_folder = (dataset_dir / institution_id).resolve()
    if app_folder.parent != dataset_dir.resolve() or not app_folder.is_dir():
        raise HTTPException(
            status_code=404,
            detail=f"Application folder not found for institution '{institution_id}'.",
        )

    try:
        return extract_application(app_folder)
    except (ValueError, FileNotFoundError) as exc:
        raise HTTPException(
            status_code=400,
            detail=_safe_error_detail(exc, "Unable to extract application documents."),
        ) from exc
    except RuntimeError as exc:
        raise HTTPException(
            status_code=500,
            detail=_safe_error_detail(exc, "OCR service error while extracting application."),
        ) from exc


# Validate an institution's application folder against checklist rules and log audit entry
@app.get("/applications/{institution_id}/validate")
def validate_institution_application(
    institution_id: str,
    request: Request,
    dataset: str = Query("clean"),
    reference_date: str | None = Query(None),
    verify: bool = Query(False),
    current_user: dict = Depends(require_roles("admin", "officer", "institution")),
):
    if not INSTITUTION_ID_PATTERN.fullmatch(institution_id):
        raise HTTPException(
            status_code=400,
            detail="Invalid institution_id format. Expected pattern: SYN-XXXX (e.g., SYN-0001).",
        )

    enforce_institution_scope(current_user, institution_id, request)

    if dataset not in config.DATASET_DIRS:
        allowed = ", ".join(sorted(config.DATASET_DIRS))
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

    dataset_dir = config.DATASET_DIRS[dataset]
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
        ver_docs = result.get("verification_results")
        if ver_docs is None:
            ver_result = verify_application(
                institution_id=institution_id,
                dataset_dir=dataset_dir,
                reference_date=parsed_ref_date,
                authority_service=MockAuthorityService(outage_rate=0.0),
            )
            ver_docs = ver_result["documents"]
    except (ValueError, FileNotFoundError) as exc:
        raise HTTPException(
            status_code=400,
            detail=_safe_error_detail(exc, "Unable to validate application."),
        ) from exc
    except RuntimeError as exc:
        raise HTTPException(
            status_code=500,
            detail=_safe_error_detail(exc, "Internal validation error."),
        ) from exc

    result["verification_status"] = compute_verification_status(ver_docs)
    result["review_status"] = compute_review_status(result["overall_status"], ver_docs)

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
        username=current_user["username"],
        role=current_user["role"],
        ip=client_ip_from_request(request),
    )
    result["dataset"] = dataset
    generate_alerts_from_validation(
        result,
        dataset=dataset,
        reference_date=result.get("reference_date"),
    )

    return result


# Verify all documents in an institution's application folder against the mock authority
@app.get("/applications/{institution_id}/verify")
def verify_institution_application(
    institution_id: str,
    request: Request,
    dataset: str = Query("clean"),
    reference_date: str | None = Query(None),
    current_user: dict = Depends(require_roles("admin", "officer", "institution")),
):
    if not INSTITUTION_ID_PATTERN.fullmatch(institution_id):
        raise HTTPException(
            status_code=400,
            detail="Invalid institution_id format. Expected pattern: SYN-XXXX (e.g., SYN-0001).",
        )

    enforce_institution_scope(current_user, institution_id, request)

    if dataset not in config.DATASET_DIRS:
        allowed = ", ".join(sorted(config.DATASET_DIRS))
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

    dataset_dir = config.DATASET_DIRS[dataset]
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
        val_res = validate_application(
            institution_id=institution_id,
            dataset_dir=dataset_dir,
            reference_date=parsed_ref_date,
            persist_alerts=False,
        )
    except (ValueError, FileNotFoundError) as exc:
        raise HTTPException(
            status_code=400,
            detail=_safe_error_detail(exc, "Unable to verify application."),
        ) from exc
    except RuntimeError as exc:
        raise HTTPException(
            status_code=500,
            detail=_safe_error_detail(exc, "Mock authority verification failed."),
        ) from exc

    ver_docs = result["documents"]
    result["overall_status"] = val_res["overall_status"]
    result["verification_status"] = compute_verification_status(ver_docs)
    result["review_status"] = compute_review_status(val_res["overall_status"], ver_docs)

    records_checked = sorted(p.name for p in app_folder.glob("*.pdf")) + [
        "mock_authority_registry.json",
    ]
    audit_status = verification_to_review_status(ver_docs)

    log_validation_run(
        institution_id=institution_id,
        dataset=dataset,
        rules_applied=["MOCK_AUTHORITY_VERIFICATION"],
        records_checked=records_checked,
        findings=list(result["documents"].values()),
        overall_status=audit_status,
        username=current_user["username"],
        role=current_user["role"],
        ip=client_ip_from_request(request),
    )

    return result


def _validate_optional_dataset_and_ref_date(
    dataset: str | None,
    reference_date: str | None,
) -> str | None:
    """Validate optional dataset allow-list and ISO reference_date query params."""
    if dataset is not None and dataset not in config.DATASET_DIRS:
        allowed = ", ".join(sorted(config.DATASET_DIRS))
        raise HTTPException(
            status_code=400,
            detail=f"Invalid dataset '{dataset}'. Allowed values: {allowed}.",
        )
    if reference_date is None:
        return None
    try:
        return date.fromisoformat(reference_date).isoformat()
    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail="Invalid reference_date format. Expected YYYY-MM-DD.",
        ) from exc


# List stored alerts with optional filters (institution users scoped to own ID)
@app.get("/alerts")
def get_alerts(
    request: Request,
    institution_id: str | None = Query(None),
    status: str | None = Query(None),
    severity: str | None = Query(None),
    dataset: str | None = Query(None),
    reference_date: str | None = Query(None),
    current_user: dict = Depends(require_roles("admin", "officer", "institution")),
):
    if current_user["role"] == "institution":
        if institution_id is not None:
            enforce_institution_scope(current_user, institution_id, request)
        institution_id = current_user.get("institution_id")

    ref_iso = _validate_optional_dataset_and_ref_date(dataset, reference_date)
    return {
        "alerts": list_alerts(
            institution_id=institution_id,
            status=status,
            severity=severity,
            dataset=dataset,
            reference_date=ref_iso,
        )
    }


def _compute_dataset_summary(
    dataset: str,
    parsed_ref_date: date,
    persist_alerts: bool = True,
) -> list[dict]:
    """Evaluate all institutions in a dataset, returning summary rows."""
    dataset_dir = config.DATASET_DIRS[dataset]
    mock_records = load_mock_records()
    authority_svc = MockAuthorityService(outage_rate=0.0)

    rows: list[dict] = []
    folders = sorted(
        p for p in dataset_dir.glob("SYN-*")
        if p.is_dir() and INSTITUTION_ID_PATTERN.fullmatch(p.name)
    )
    for folder in folders:
        inst_id = folder.name
        mock_rec = mock_records.get(inst_id)
        val_res = validate_application(
            institution_id=inst_id,
            dataset_dir=dataset_dir,
            reference_date=parsed_ref_date,
            persist_alerts=persist_alerts,
        )
        ver_result = verify_application(
            institution_id=inst_id,
            dataset_dir=dataset_dir,
            reference_date=parsed_ref_date,
            authority_service=authority_svc,
            persist_alerts=persist_alerts,
        )
        ver_docs = ver_result["documents"]
        ver_counts = Counter(doc["status"] for doc in ver_docs.values())

        rule_counts: Counter = Counter()
        for finding in val_res["findings"]:
            rule_counts[finding["rule_id"]] += 1

        inst_name = mock_rec.get("name") if mock_rec else inst_id
        verification_status = compute_verification_status(ver_docs)
        review_status = compute_review_status(val_res["overall_status"], ver_docs)
        rows.append(
            {
                "institution_id": inst_id,
                "name": inst_name,
                "overall_status": val_res["overall_status"],
                "verification_status": verification_status,
                "review_status": review_status,
                "severity_counts": val_res["severity_summary"],
                "rule_counts": dict(rule_counts),
                "verification_summary": dict(ver_counts),
            }
        )
    return rows


# Summarize stored alerts by type and severity, with optional dataset & reference_date filters
@app.get("/alerts/summary")
def get_alerts_summary(
    dataset: str | None = Query(None),
    reference_date: str | None = Query(None),
    status: str | None = Query(None),
    current_user: dict = Depends(require_roles("admin", "officer")),
):
    ref_iso = _validate_optional_dataset_and_ref_date(dataset, reference_date)
    summary = summarize_alerts(
        dataset=dataset,
        reference_date=ref_iso,
        status=status,
    )
    return {
        "dataset": dataset,
        "reference_date": ref_iso,
        **summary,
    }


# Mark an alert as resolved
@app.post("/alerts/{alert_id}/resolve")
def resolve_alert_endpoint(
    alert_id: str,
    current_user: dict = Depends(require_roles("admin", "officer")),
):
    updated = resolve_alert(alert_id)
    if updated is None:
        raise HTTPException(status_code=404, detail=f"Alert '{alert_id}' not found.")
    return updated


# Generate deduplicated alerts for all applications in a dataset
@app.post("/alerts/generate")
def generate_alerts_for_dataset(
    dataset: str = Query("clean"),
    reference_date: str | None = Query(None),
    current_user: dict = Depends(require_roles("admin", "officer")),
):
    if dataset not in config.DATASET_DIRS:
        allowed = ", ".join(sorted(config.DATASET_DIRS))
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

    dataset_dir = config.DATASET_DIRS[dataset]
    authority_svc = MockAuthorityService(outage_rate=0.0)
    ref_iso = parsed_ref_date.isoformat()
    before_ids = {
        a["id"] for a in list_alerts(dataset=dataset, reference_date=ref_iso)
    }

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

    dataset_alerts = list_alerts(dataset=dataset, reference_date=ref_iso)
    created_count = sum(1 for a in dataset_alerts if a["id"] not in before_ids)
    open_count = sum(1 for a in dataset_alerts if a.get("status") == "open")

    return {
        "dataset": dataset,
        "reference_date": ref_iso,
        "created_count": created_count,
        "total_open_alerts": open_count,
    }


# Report whether a handbook PDF index has been loaded for RAG
@app.get("/rag/status")
def rag_status(
    current_user: dict = Depends(require_roles("admin", "officer", "institution")),
):
    return {"handbook_loaded": is_handbook_loaded()}


# Ask a regulatory question against the indexed AICTE handbook
@app.post("/rag/ask")
def ask_handbook(
    payload: RagAskRequest,
    request: Request,
    current_user: dict = Depends(require_roles("admin", "officer", "institution")),
):
    _enforce_rate_limit("/rag/ask", request)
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
        raise HTTPException(
            status_code=400,
            detail=_safe_error_detail(exc, "Invalid RAG request."),
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=_safe_error_detail(exc, "Unable to answer handbook query."),
        ) from exc


# Re-ingest handbook PDFs from data/handbook/ and rebuild search indexes (admin only)
@app.post("/rag/reindex")
def reindex_handbook(
    current_user: dict = Depends(require_roles("admin")),
):
    try:
        summary = ingest_handbook()
        clear_handbook_cache()
        return summary
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=_safe_error_detail(exc, "Handbook reindexing failed."),
        ) from exc


# List summary rows for all applications in a dataset (admin and officer only)
@app.get("/applications")
def list_applications(
    dataset: str = Query("clean"),
    reference_date: str | None = Query(None),
    refresh: bool = Query(False),
    current_user: dict = Depends(require_roles("admin", "officer")),
):
    if dataset not in config.DATASET_DIRS:
        allowed = ", ".join(sorted(config.DATASET_DIRS))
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

    ref_iso = parsed_ref_date.isoformat()
    cache_key = (dataset, ref_iso)
    if refresh or cache_key not in _APPLICATIONS_CACHE:
        rows = _compute_dataset_summary(
            dataset=dataset,
            parsed_ref_date=parsed_ref_date,
            persist_alerts=True,
        )
        _APPLICATIONS_CACHE[cache_key] = rows
        was_cached = False
    else:
        was_cached = True

    open_alerts = list_alerts(
        status="open",
        dataset=dataset,
        reference_date=ref_iso,
    )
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
    current_user: dict = Depends(require_roles("admin", "officer")),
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
def create_review(
    payload: ReviewRequest,
    request: Request,
    current_user: dict = Depends(require_roles("admin", "officer")),
):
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

    # Always derive reviewer identity from authenticated JWT, ignoring request body reviewer
    reviewer = current_user["username"]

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
        username=current_user["username"],
        role=current_user["role"],
        ip=client_ip_from_request(request),
        event_type="OFFICER_REVIEW",
    )

    return review


# List officer reviews for an institution (institution users scoped to their own ID)
@app.get("/reviews")
def get_reviews(
    request: Request,
    institution_id: str | None = Query(None),
    current_user: dict = Depends(require_roles("admin", "officer", "institution")),
):
    if current_user["role"] == "institution":
        if institution_id is not None:
            enforce_institution_scope(current_user, institution_id, request)
        institution_id = current_user.get("institution_id")
    elif institution_id is not None and not INSTITUTION_ID_PATTERN.fullmatch(institution_id):
        raise HTTPException(
            status_code=400,
            detail="Invalid institution_id format. Expected pattern: SYN-XXXX (e.g., SYN-0001).",
        )
    return {"reviews": list_reviews(institution_id=institution_id)}


# Read-only Officer Agent chat endpoint (officer and admin roles only; identity from JWT)
@app.post("/agent/chat", response_model=AgentChatResponse)
def officer_agent_chat(
    payload: AgentChatRequest,
    request: Request,
    current_user: dict = Depends(require_roles("admin", "officer")),
):
    _enforce_rate_limit("/agent/chat", request)
    ip = client_ip_from_request(request)
    officer_id = current_user["username"]
    user_role = current_user["role"]

    if not INSTITUTION_ID_PATTERN.fullmatch(payload.institution_id):
        raise HTTPException(
            status_code=400,
            detail="Invalid institution_id format. Expected pattern: SYN-XXXX (e.g., SYN-0001).",
        )

    if payload.dataset not in config.DATASET_DIRS:
        allowed = ", ".join(sorted(config.DATASET_DIRS))
        raise HTTPException(
            status_code=400,
            detail=f"Invalid dataset '{payload.dataset}'. Allowed values: {allowed}.",
        )

    question = payload.question.strip()
    if not question:
        raise HTTPException(status_code=400, detail="Question must not be empty.")
    if len(question) > 500:
        raise HTTPException(
            status_code=400,
            detail="Question exceeds maximum length of 500 characters.",
        )

    parsed_ref_iso: str | None = None
    if payload.reference_date is not None:
        try:
            parsed_ref_iso = date.fromisoformat(payload.reference_date).isoformat()
        except ValueError as exc:
            raise HTTPException(
                status_code=400,
                detail="Invalid reference_date format. Expected YYYY-MM-DD.",
            ) from exc

    dataset_dir = config.DATASET_DIRS[payload.dataset]
    app_folder = (dataset_dir / payload.institution_id).resolve()
    if app_folder.parent != dataset_dir.resolve() or not app_folder.is_dir():
        log_validation_run(
            institution_id=payload.institution_id,
            dataset=payload.dataset,
            rules_applied=["AGENT_CHAT"],
            records_checked=[],
            findings=[{"event": "agent_chat_not_found"}],
            overall_status="not_found",
            username=officer_id,
            role=user_role,
            ip=ip,
            event_type="AGENT_CHAT",
        )
        raise HTTPException(
            status_code=404,
            detail=f"Application folder not found for institution '{payload.institution_id}' in dataset '{payload.dataset}'.",
        )

    try:
        res = run_agent_chat(
            institution_id=payload.institution_id,
            user_question=question,
            officer_id=officer_id,
            user_role=user_role,
            dataset=payload.dataset,
            reference_date=parsed_ref_iso,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail=_safe_error_detail(exc, "Invalid agent chat request."),
        ) from exc
    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=404,
            detail=_safe_error_detail(exc, "Application folder not found."),
        ) from exc
    except Exception as exc:
        log_validation_run(
            institution_id=payload.institution_id,
            dataset=payload.dataset,
            rules_applied=["AGENT_CHAT"],
            records_checked=[],
            findings=[{"event": "agent_chat_error", "error_type": type(exc).__name__}],
            overall_status="error",
            username=officer_id,
            role=user_role,
            ip=ip,
            event_type="AGENT_CHAT",
        )
        raise HTTPException(
            status_code=500,
            detail=_safe_error_detail(exc, "Officer agent failed to process request."),
        ) from exc

    # Audit every chat with safe operational metadata only (never secrets or PDF/OCR text)
    log_validation_run(
        institution_id=payload.institution_id,
        dataset=payload.dataset,
        rules_applied=["AGENT_CHAT", f"ROUTE:{res['route']}"],
        records_checked=list(res.get("tools_used") or []),
        findings=[
            {
                "event": "agent_chat",
                "route": res["route"],
                "route_source": res.get("route_source"),
                "route_fallback_reason": res.get("route_fallback_reason"),
                "answer_source": res["answer_source"],
                "llm_model": res.get("llm_model"),
                "fallback_reason": res.get("fallback_reason"),
                "needs_human_review": res["needs_human_review"],
                "citation_count": len(res.get("citations") or []),
                "question_length": len(question),
            }
        ],
        overall_status="manual_review_required" if res["needs_human_review"] else "clear",
        username=officer_id,
        role=user_role,
        ip=ip,
        event_type="AGENT_CHAT",
    )

    return AgentChatResponse(
        institution_id=res["institution_id"],
        thread_id=res["thread_id"],
        route=res["route"],
        route_source=res.get("route_source", "keyword_fallback"),
        route_fallback_reason=res.get("route_fallback_reason"),
        answer=res["final_answer"],
        needs_human_review=res["needs_human_review"],
        tools_used=res["tools_used"],
        citations=res["citations"],
        answer_source=res["answer_source"],
        llm_model=res.get("llm_model"),
        fallback_reason=res.get("fallback_reason"),
        officer_id=officer_id,
        role=user_role,
    )

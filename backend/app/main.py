from datetime import date
from pathlib import Path
import re
import uuid

from fastapi import FastAPI, File, HTTPException, Query, UploadFile

from backend.app.audit.logger import log_validation_run
from backend.app.config import DATASET_DIRS, SYNTHETIC_APPS_DIR, UPLOAD_DIR
from backend.app.core.ocr import extract_text
from backend.app.core.pipeline import extract_application
from backend.app.rag.explain import explain
from backend.app.rag.ingest import ingest_handbook
from backend.app.schemas import RagAskRequest
from backend.app.validation.engine import (
    ALL_RULES_APPLIED,
    clear_handbook_cache,
    validate_application,
)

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
def extract_application_fields(institution_id: str):
    if not INSTITUTION_ID_PATTERN.fullmatch(institution_id):
        raise HTTPException(
            status_code=400,
            detail="Invalid institution_id format. Expected pattern: SYN-XXXX (e.g., SYN-0001).",
        )

    app_folder = (SYNTHETIC_APPS_DIR / institution_id).resolve()
    if app_folder.parent != SYNTHETIC_APPS_DIR.resolve() or not app_folder.is_dir():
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
        )
    except (ValueError, FileNotFoundError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    records_checked = sorted(p.name for p in app_folder.glob("*.pdf")) + [
        "eoa_checklist.json",
        "mock_aicte_records.json",
    ]
    log_validation_run(
        institution_id=institution_id,
        dataset=dataset,
        rules_applied=ALL_RULES_APPLIED,
        records_checked=records_checked,
        findings=result["findings"],
        overall_status=result["overall_status"],
    )

    return result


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

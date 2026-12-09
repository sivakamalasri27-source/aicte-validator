from pathlib import Path
import uuid

from fastapi import FastAPI, File, HTTPException, UploadFile

from backend.app.config import UPLOAD_DIR
from backend.app.core.ocr import extract_text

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

from pathlib import Path
import uuid

from fastapi import FastAPI, File, HTTPException, UploadFile

# Initialize the FastAPI application
app = FastAPI(
    title="AICTE Application Validator",
    description="Decision-support API for AICTE application validation and compliance verification.",
)

# Resolve the uploads directory relative to the project root
UPLOAD_DIR = Path(__file__).resolve().parents[2] / "data" / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)


# Health check endpoint to verify the API server is running
@app.get("/health")
def health_check():
    return {"status": "ok"}


# PDF upload endpoint that validates the file type and stores it with a unique filename
@app.post("/upload")
async def upload_pdf(file: UploadFile = File(...)):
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

    # Save the uploaded PDF to data/uploads/
    destination.write_bytes(contents)

    return {
        "filename": unique_filename,
        "file_size": len(contents),
    }

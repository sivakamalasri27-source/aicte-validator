import os
from pathlib import Path

# Base project directory (aicte-validator/)
BASE_DIR = Path(__file__).resolve().parents[2]

# Directory where uploaded PDF files are stored
UPLOAD_DIR = BASE_DIR / "data" / "uploads"

# Directory containing synthetic institution applications
SYNTHETIC_APPS_DIR = BASE_DIR / "data" / "synthetic_apps"

# Allowed datasets for validation API
DATASET_DIRS: dict[str, Path] = {
    "clean": BASE_DIR / "data" / "synthetic_apps",
    "noisy": BASE_DIR / "data" / "synthetic_apps_noisy",
    "holdout": BASE_DIR / "data" / "synthetic_apps_noisy_holdout",
}

# Checklist, mock AICTE records, and audit log paths
CHECKLIST_PATH = BASE_DIR / "data" / "checklists" / "eoa_checklist.json"
MOCK_RECORDS_PATH = BASE_DIR / "data" / "mock_aicte_records.json"
AUDIT_LOG_PATH = BASE_DIR / "data" / "audit" / "audit_log.jsonl"

# Default OCR confidence threshold (0-100) below which manual review is flagged
OCR_CONFIDENCE_THRESHOLD = 70.0

# Path to the Tesseract OCR executable (can be overridden via TESSERACT_CMD env var)
TESSERACT_CMD = os.getenv(
    "TESSERACT_CMD",
    r"C:\Program Files\Tesseract-OCR\tesseract.exe",
)

# Config dictionary of supported label variants per extracted field
LABEL_VARIANTS: dict[str, list[str]] = {
    "institution_name": [
        "Institution Name",
        "Name of Institution",
        "Name of the Institute",
        "Name of Institute",
        "Applicant Institution",
    ],
    "institution_id": [
        "Institution ID",
        "AICTE Ref. ID",
        "AICTE Ref ID",
        "AICTE App ID",
        "Application ID",
        "Reference ID",
    ],
    "document_date": [
        "Document Date",
        "Date of Issue",
        "Issue Date",
        "Dated",
    ],
    "land_area_acres": [
        "Land Area",
        "Area of Land (in acres)",
        "Area of Land",
        "Land Area (in acres)",
        "Land Area (acres)",
    ],
    "valid_until": [
        "Valid Until",
        "Validity",
        "Valid Up To",
        "Validity Up To",
        "Expiry Date",
    ],
}

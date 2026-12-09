import os
from pathlib import Path

# Base project directory (aicte-validator/)
BASE_DIR = Path(__file__).resolve().parents[2]

# Directory where uploaded PDF files are stored
UPLOAD_DIR = BASE_DIR / "data" / "uploads"

# Path to the Tesseract OCR executable (can be overridden via TESSERACT_CMD env var)
TESSERACT_CMD = os.getenv(
    "TESSERACT_CMD",
    r"C:\Program Files\Tesseract-OCR\tesseract.exe",
)

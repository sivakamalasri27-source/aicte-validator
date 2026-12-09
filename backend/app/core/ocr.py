from pathlib import Path

import pymupdf
from PIL import Image
import pytesseract

from backend.app.config import TESSERACT_CMD

# Minimum number of non-whitespace characters needed to treat a page as digital text
MIN_TEXT_CHARS = 20
# Resolution used when rendering scanned PDF pages for OCR
OCR_DPI = 200


def extract_text(pdf_path: str | Path) -> list[dict]:
    """Extract text from each page of a PDF, falling back to Tesseract OCR for scanned pages."""
    path = Path(pdf_path)

    # Check that the PDF file exists before attempting to open it
    if not path.is_file():
        raise FileNotFoundError(f"PDF file not found: {path}")

    # Point pytesseract to the configured Tesseract executable
    pytesseract.pytesseract.tesseract_cmd = TESSERACT_CMD

    # Open the PDF and raise a clear error if it is corrupted or unreadable
    try:
        doc = pymupdf.open(path)
    except Exception as exc:
        raise ValueError(
            f"Unable to open PDF '{path}'. The file may be corrupted or invalid: {exc}"
        ) from exc

    pages_output: list[dict] = []

    try:
        for page_num, page in enumerate(doc, start=1):
            # Try extracting embedded digital text first
            try:
                text = page.get_text("text") or ""
            except Exception as exc:
                raise ValueError(
                    f"Unable to read page {page_num} of PDF '{path}': {exc}"
                ) from exc

            if len(text.strip()) >= MIN_TEXT_CHARS:
                pages_output.append(
                    {
                        "page": page_num,
                        "text": text.strip(),
                        "method": "text",
                    }
                )
                continue

            # Fewer than 20 characters found: render page at 200 DPI and run OCR
            try:
                pix = page.get_pixmap(dpi=OCR_DPI, alpha=False)
            except Exception as exc:
                raise ValueError(
                    f"Unable to render page {page_num} of PDF '{path}': {exc}"
                ) from exc

            image = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)

            try:
                ocr_text = pytesseract.image_to_string(image)
            except (pytesseract.TesseractNotFoundError, FileNotFoundError) as exc:
                raise RuntimeError(
                    f"Tesseract OCR is not installed or not found at '{TESSERACT_CMD}'. "
                    "Install Tesseract OCR or set the TESSERACT_CMD environment variable."
                ) from exc

            pages_output.append(
                {
                    "page": page_num,
                    "text": ocr_text.strip(),
                    "method": "ocr",
                }
            )
    finally:
        doc.close()

    return pages_output

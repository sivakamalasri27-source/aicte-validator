import pymupdf
import pytest

from backend.app import config
from backend.app.core.ocr import extract_text


def test_resolve_tesseract_cmd_order(monkeypatch):
    # 1. Explicit TESSERACT_CMD env var wins
    monkeypatch.setenv("TESSERACT_CMD", "/custom/bin/tesseract")
    assert config.resolve_tesseract_cmd() == "/custom/bin/tesseract"

    # 2. Without env var, shutil.which("tesseract") wins (Linux/Docker PATH)
    monkeypatch.delenv("TESSERACT_CMD", raising=False)
    monkeypatch.setattr(config.shutil, "which", lambda name: "/usr/bin/tesseract" if name == "tesseract" else None)
    assert config.resolve_tesseract_cmd() == "/usr/bin/tesseract"

    # 3. Without env var or PATH entry, falls back to Windows default path
    monkeypatch.setattr(config.shutil, "which", lambda name: None)
    assert config.resolve_tesseract_cmd().lower().endswith("tesseract.exe")


def test_extract_text_from_generated_pdf(tmp_path):
    # Create a small PDF with known digital text (> 20 characters)
    pdf_path = tmp_path / "sample.pdf"
    expected_text = "AICTE Compliance Check 2026: Faculty and Infrastructure Report"

    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), expected_text)
    doc.save(pdf_path)
    doc.close()

    # Run extract_text and verify the extracted page content
    pages = extract_text(pdf_path)

    assert len(pages) == 1
    assert pages[0]["page"] == 1
    assert pages[0]["method"] == "text"
    assert expected_text in pages[0]["text"]


def test_extract_text_nonexistent_file(tmp_path):
    missing_pdf = tmp_path / "does_not_exist.pdf"

    with pytest.raises(FileNotFoundError, match="PDF file not found"):
        extract_text(missing_pdf)

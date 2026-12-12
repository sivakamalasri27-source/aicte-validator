from pathlib import Path

from backend.app.core.extractor import extract_fields
from backend.app.core.ocr import extract_text

# Mapping from checklist document IDs to expected PDF filenames in an application folder
EXPECTED_DOCUMENTS = {
    "affidavit": "affidavit.pdf",
    "land_document": "land_document.pdf",
    "building_completion_certificate": "building_cert.pdf",
    "fire_safety_noc": "fire_noc.pdf",
}


def app_files_signature(folder_path: str | Path) -> tuple[tuple[str, int, int], ...]:
    """Return sorted (filename, size, mtime_ns) tuples for all expected PDFs in an application folder."""
    folder = Path(folder_path)
    sig: list[tuple[str, int, int]] = []
    for _, filename in sorted(EXPECTED_DOCUMENTS.items()):
        pdf_path = folder / filename
        if pdf_path.is_file():
            st = pdf_path.stat()
            sig.append((filename, st.st_size, st.st_mtime_ns))
        else:
            sig.append((filename, -1, -1))
    return tuple(sig)


def extract_application(folder_path: str | Path) -> dict:
    """Run OCR/text extraction and field parsing across all expected documents in a folder."""
    folder = Path(folder_path)
    if not folder.is_dir():
        raise FileNotFoundError(f"Application folder not found: {folder}")

    documents: dict[str, dict] = {}

    for doc_id, filename in EXPECTED_DOCUMENTS.items():
        pdf_path = folder / filename

        if not pdf_path.is_file():
            documents[doc_id] = {
                "document_id": doc_id,
                "status": "missing",
            }
            continue

        pages = extract_text(pdf_path)
        full_text = "\n".join(page["text"] for page in pages)
        fields = extract_fields(full_text, doc_id)

        # Record which extraction method was used across the document's pages
        methods = {page["method"] for page in pages}
        if not methods:
            ocr_method = "none"
        elif len(methods) == 1:
            ocr_method = next(iter(methods))
        else:
            ocr_method = "mixed"

        # Compute minimum OCR confidence across OCR pages (None for purely digital PDFs)
        confidences = [
            page["confidence"]
            for page in pages
            if page.get("confidence") is not None
        ]
        ocr_confidence = min(confidences) if confidences else None

        documents[doc_id] = {
            "document_id": doc_id,
            "status": "extracted",
            "filename": filename,
            "ocr_method": ocr_method,
            "ocr_confidence": ocr_confidence,
            "page_count": len(pages),
            "fields": fields,
        }

    return {
        "institution_id": folder.name,
        "documents": documents,
    }

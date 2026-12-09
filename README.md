# AICTE Application Validator

An AI-powered decision-support tool built for AICTE officers to streamline institutional application validation.
It assists with document authentication, regulatory compliance verification against AICTE guidelines, and anomaly detection.
Designed as a modular FastAPI backend and Streamlit frontend for Smart India Hackathon.

## Run Command

```bash
uvicorn backend.app.main:app --reload
```

## Task 2: PDF Text Extraction & OCR

### Installing Tesseract OCR (Windows)
1. Download the Windows installer from the official UB-Mannheim Tesseract releases page and install it to the default path: `C:\Program Files\Tesseract-OCR\tesseract.exe`.
2. If installed in a different location, set the `TESSERACT_CMD` environment variable before starting the server:
   ```powershell
   $env:TESSERACT_CMD = "D:\Tools\Tesseract-OCR\tesseract.exe"
   ```

### Calling `POST /extract`
Upload a PDF to extract page-by-page text (automatically falling back to OCR for scanned pages):
```powershell
curl.exe -X POST "http://127.0.0.1:8000/extract" -F "file=@sample.pdf"
```
You can also test it interactively via Swagger UI at `http://127.0.0.1:8000/docs`.

## Task 3: Synthetic Data, Checklist & Mock AICTE Records

Generate 20 synthetic institution applications (with seeded clean, flagged, and scanned cases) and the ground-truth `answers.csv`:

```powershell
python scripts/generate_synthetic_data.py
```

This reads `data/mock_aicte_records.json` and creates:
- `data/synthetic_apps/SYN-0001/` through `SYN-0020/` containing up to 4 PDFs per institution (`affidavit.pdf`, `land_document.pdf`, `building_cert.pdf`, `fire_noc.pdf`)
- `data/synthetic_apps/answers.csv` with ground-truth flags (`has_expired_doc`, `missing_doc_id`, `land_mismatch`, `name_mismatch`, `expected_status`, `scanned`)

Regulatory placeholders for EoA validation are stored in `data/checklists/eoa_checklist.json`.

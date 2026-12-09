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

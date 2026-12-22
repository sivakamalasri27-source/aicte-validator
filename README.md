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

## Task 4: Field Extraction & Accuracy Evaluation

1. Regenerate the synthetic dataset (including `data/synthetic_apps/extraction_truth.csv`):
   ```powershell
   python scripts/generate_synthetic_data.py
   ```

2. Run the field extraction evaluation across all 20 synthetic applications and save the report to `docs/extraction_results.md`:
   ```powershell
   python scripts/evaluate_extraction.py
   ```

3. Extract fields for a single institution via the API:
   ```powershell
   curl.exe "http://127.0.0.1:8000/applications/SYN-0001/extract"
   ```

## Task 4b: Noisy Dataset & Realistic Extraction Evaluation

`scripts/generate_synthetic_data.py` also generates a separate noisy dataset in `data/synthetic_apps_noisy/` (with layout/label wording variations, headers/footers/stamps, and scan degradation) without altering the clean dataset.

Evaluate either dataset:
```powershell
python scripts/evaluate_extraction.py --dataset clean
python scripts/evaluate_extraction.py --dataset noisy
```
Results are saved to `docs/extraction_results_clean.md` and `docs/extraction_results_noisy.md`.

## Task 4c: Improved Extractor, OCR Preprocessing & Holdout Evaluation

1. Generate the held-out noisy dataset with a different seed (`--seed 7`) in `data/synthetic_apps_noisy_holdout/`:
   ```powershell
   python scripts/generate_synthetic_data.py --seed 7
   ```

2. Run evaluations on clean, noisy (tuned), and holdout sets:
   ```powershell
   python scripts/evaluate_extraction.py --dataset clean
   python scripts/evaluate_extraction.py --dataset noisy --output docs/extraction_results_noisy_after.md
   python scripts/evaluate_extraction.py --dataset holdout
   ```

Diagnosis and before/after comparisons are recorded in `docs/extraction_diagnosis.md` and `docs/extraction_improvement.md`.

## Task 5: Validation Engine & Audit Trail

1. Validate an application via the API (appends an audit entry to `data/audit/audit_log.jsonl`):
   ```powershell
   curl.exe "http://127.0.0.1:8000/applications/SYN-0001/validate?dataset=clean&reference_date=2026-12-10"
   ```

2. Run validation evaluation across all 20 applications on each dataset:
   ```powershell
   python scripts/evaluate_validation.py --dataset clean
   python scripts/evaluate_validation.py --dataset noisy
   python scripts/evaluate_validation.py --dataset holdout
   ```
   Reports are saved to `docs/validation_results_clean.md`, `docs/validation_results_noisy.md`, and `docs/validation_results_holdout.md`.

## Task 6: Handbook RAG (Citations & Rule Explanations)

1. Place the AICTE Approval Process Handbook PDF inside `data/handbook/`.
2. Copy `.env.example` to `.env` if you want optional `"llm"` answering mode (set `GEMINI_API_KEY` or `GROQ_API_KEY`; default `"extractive"` mode needs no API key).
3. Index the handbook (either via API or Python):
   ```powershell
   curl.exe -X POST "http://127.0.0.1:8000/rag/reindex"
   ```
   Or directly via Python:
   ```powershell
   python -c "from backend.app.rag.ingest import ingest_handbook; print(ingest_handbook())"
   ```
4. Query the handbook via `POST /rag/ask`:
   ```powershell
   curl.exe -X POST "http://127.0.0.1:8000/rag/ask" -H "Content-Type: application/json" -d "{\"question\":\"What is the minimum land requirement?\",\"mode\":\"extractive\",\"retriever\":\"hybrid\"}"
   ```
5. Fill in `expected_page` values in `data/rag/eval_questions.csv` and run retrieval evaluation:
   ```powershell
   python scripts/evaluate_rag.py
   ```
   Results are saved to `docs/rag_results.md`.

## Task 7: Mock Issuing-Authority Verification & Alerts

> **Disclaimer:** The issuing-authority registry and verification service in this project are a **MOCK (`MOCK AUTHORITY (simulated)`)** built for demonstration and evaluation only. Real deployment would require authorised API integration with official issuing authorities.

1. Regenerate synthetic applications (with `Reference No`) and build the mock authority registry:
   ```powershell
   python scripts/generate_synthetic_data.py
   python scripts/generate_synthetic_data.py --seed 7
   python scripts/generate_authority_registry.py
   ```

2. Verify an application or run integrated validation + alerts:
   ```powershell
   curl.exe "http://127.0.0.1:8000/applications/SYN-0001/verify?dataset=clean&reference_date=2026-12-10"
   curl.exe "http://127.0.0.1:8000/applications/SYN-0001/validate?dataset=clean&verify=true&reference_date=2026-12-10"
   curl.exe "http://127.0.0.1:8000/alerts"
   ```

3. Run verification evaluation across datasets:
   ```powershell
   python scripts/evaluate_verification.py --dataset clean
   python scripts/evaluate_verification.py --dataset noisy
   python scripts/evaluate_verification.py --dataset holdout
   ```
   Reports are saved to `docs/verification_results_clean.md`, `docs/verification_results_noisy.md`, and `docs/verification_results_holdout.md`.

## Task 8: Officer Dashboard (Streamlit) & Human Review Actions

Run the backend API and the Streamlit officer dashboard in two separate terminals:

1. **Start the FastAPI backend:**
   ```powershell
   uvicorn backend.app.main:app --reload
   ```

2. **Start the Streamlit dashboard:**
   ```powershell
   streamlit run frontend/streamlit_app.py
   ```
   *(Optionally set `$env:API_BASE_URL = "http://127.0.0.1:8000"` if running the backend on a different host/port.)*

### Dashboard Screenshots Checklist (Placeholders)
Save screenshots of the running dashboard in `docs/screenshots/`:
- `docs/screenshots/overview.png`
- `docs/screenshots/application_detail.png`
- `docs/screenshots/alerts.png`
- `docs/screenshots/rag.png`

## Task 9: Authentication, Role-Based Access & Secure File Handling (Prototype-Level Controls)

Prototype-level authentication (`argon2-cffi` password hashes + short-lived `PyJWT` HS256 Bearer tokens) and API/upload hardening protect all API and Streamlit dashboard routes. These are **prototype-level controls for demonstration** and are not intended as production-grade security.

### Roles Summary

| Role | Access Scope |
| --- | --- |
| `admin` | All endpoints including `GET /admin/users` (read-only) and `POST /rag/reindex`; all dashboard pages including Users |
| `officer` | All applications, validation, verification, alerts (including generate/resolve), reviews (GET/POST), audit trail, uploads, `/rag/ask` (no `/admin/*` or `/rag/reindex`) |
| `institution` | Only its linked `institution_id` for extract, validate, verify, alerts (read), and reviews (read), plus uploads/extract check and `/rag/ask` (404 on other institutions; 403 on officer/admin routes) |

### Creating Demo Users & Purging Old Uploads

1. Copy `.env.example` to `.env` and set a strong `JWT_SECRET` (or `DEBUG=true` for local development only).
2. Create the synthetic demo accounts (`admin1`, `officer1`, `officer2`, and institution users for `SYN-0001`, `SYN-0006`, `SYN-0016`) in `data/users.json`:
   ```powershell
   python scripts/create_demo_users.py
   ```
   Passwords are read from `DEMO_*_PASSWORD` environment variables if set, or generated randomly and printed once.
3. Purge uploads older than retention (`UPLOAD_RETENTION_DAYS`, default `30`):
   ```powershell
   python scripts/purge_uploads.py --days 30
   ```

### Environment Variables (See `.env.example`)
- `JWT_SECRET`: Required non-default signing key unless `DEBUG=true`
- `JWT_EXPIRE_MINUTES`: Token lifetime in minutes (default `60`)
- `DEBUG`: `true` / `false` (enables `/docs`, `/openapi.json`, stack traces, and ephemeral dev key)
- `CORS_ORIGINS`: Comma-separated allowed origins (default `http://localhost:8501,http://127.0.0.1:8501`)
- `UPLOAD_RETENTION_DAYS`: Days to keep uploaded PDFs before purge (default `30`)

### Known Limitations
- **In-memory rate limiting & lockout:** Counters reset on process restart and do not share state across multiple workers.
- **JWT without refresh or revocation:** Tokens stay valid until `exp` without a server-side deny-list or refresh token flow.
- **No HTTPS in local mode:** Local uvicorn/Streamlit development runs over plain HTTP; TLS termination via a reverse proxy is required before real deployment.
- **No MFA:** Password-only login without multi-factor authentication.
- **File-based user store (`data/users.json`):** Suitable only for small prototype datasets, not concurrent multi-user management.

## Local quick start

Initialize local secrets and demo users once, then launch both services in one command:

```powershell
python scripts/setup_local_env.py --create-users
powershell -ExecutionPolicy Bypass -File scripts\dev.ps1
```

- **Secrets:** `JWT_SECRET` and all `DEMO_*_PASSWORD` values in `.env` are secrets (`.env` and `data/users.json` are git-ignored — never commit them).
- **Deployment reminder:** `setup_local_env.py` sets `DEBUG=true` only for local convenience (so `/docs` is available locally). Always set `DEBUG=false` in any deployed environment or Hugging Face Space.

## Task 10: Containerisation & Deployment (Docker)

Run the single-container setup (internal FastAPI on `127.0.0.1:8000` + Streamlit on port `7860`) locally or deploy to Hugging Face Spaces (Docker SDK):

```powershell
# Local run with Docker Compose (requires .env with JWT_SECRET set)
docker compose up --build
```

See [docs/DEPLOY.md](docs/DEPLOY.md) for Hugging Face Space YAML front matter (`sdk: docker`, `app_port: 7860`), Space Secrets, optional handbook PDF setup, and public demo safety notes. Note that this demo uses synthetic data and a mock issuing-authority registry only.

# AICTE Application Validator

An AI-assisted decision-support system for regulatory document extraction, deterministic compliance checking, mock authority cross-verification, and officer review.

**SIH 2026 Problem Statement:** *AICTE — AI-Powered Application Validation, Document Authentication and Regulatory Compliance Verification*.

> **Important Notice:** All application datasets (`SYN-0001` to `SYN-0020`) are **synthetic**, the issuing-authority registry is a **MOCK service (`MOCK AUTHORITY (simulated)`)**, and the Streamlit dashboard provides **advisory decision support only** — final approval decisions always rest with authorized AICTE officials.

---

## Screenshot Gallery

Screenshots use synthetic data and the mock authority.

**Overview**

![Overview dashboard](docs/screenshots/overview.png)

**Applications list**

![Applications list](docs/screenshots/applications.png)

**Application detail and officer review**

![Application detail](docs/screenshots/application_detail.png)

**Alerts**

![Alerts](docs/screenshots/alerts.png)

**Ask the Handbook (RAG)**

![Handbook Q&A with page citations](docs/screenshots/rag.png)

---

## What It Does

- **PDF Ingestion & Scanned OCR:** Extracts digital PDF text with PyMuPDF and falls back on scanned pages (`< 20` characters) to OpenCV preprocessing and Tesseract OCR (`--psm 6` / `--psm 4`), caching results in memory and under `data/cache/ocr/`.
- **Field Extraction:** Parses structured fields (`institution_name`, `institution_id`, `document_date`, `land_area_acres`, `valid_until`, `reference_number`) via configurable label variants without guessing missing or ambiguous values.
- **Deterministic Checklist Validation:** Evaluates missing documents, expired/expiring NOCs, land minimums, land mismatches, name/ID inconsistencies, low OCR confidence, and suspicious OCR digit outliers against `data/checklists/eoa_checklist.json`.
- **Mock Authority Cross-Check & Alerts:** Verifies extracted reference numbers against a simulated issuing-authority registry with retry handling, generating per-dataset deduplicated alerts tagged by `dataset` and `reference_date`.
- **Cited Handbook Q&A (RAG):** Uses hybrid BM25 + ChromaDB ONNX retrieval over the AICTE Approval Process Handbook to attach advisory page citations and refuse out-of-scope queries.
- **Role-Based Dashboard & Audit Trail:** Exposes a hardened FastAPI backend (Argon2 hashes + short-lived PyJWT tokens) and Streamlit officer/institution/admin dashboard writing every action to `data/audit/audit_log.jsonl`.
- **Read-Only LangGraph Officer Agent:** Lets officers and admins chat per institution (`POST /agent/chat`) over validation findings, alerts, audit history, and cited handbook passages using explicit routing, `InMemorySaver` thread memory, and deterministic `needs_human_review` guards.

---

## Architecture

```mermaid
flowchart TD
    UI["Streamlit Dashboard (Port 7860)"] -->|Bearer JWT / HTTPS or HTTP| API["FastAPI Backend (Port 8000, RBAC + Rate Limit)"]
    API --> OCR["PyMuPDF + OpenCV + Tesseract OCR (Cached)"]
    OCR --> EXT["Regex & Label-Variant Field Extractor"]
    EXT --> VAL["Deterministic Checklist Engine (EoA Rules)"]
    EXT --> VER["Mock Authority Service (Simulated Registry)"]
    VAL --> ALERTS["Per-Dataset Alerts (alerts.jsonl)"]
    VER --> ALERTS
    VAL --> RAG["Hybrid RAG Explainer (BM25 + ChromaDB ONNX)"]
    API --> REV["Officer Reviews (reviews.jsonl)"]
    API --> AUD["Security & Action Audit Log (audit_log.jsonl)"]
    API --> AGT["LangGraph Officer Agent (Read-Only, POST /agent/chat)"]
    AGT --> VAL
    AGT --> VER
    AGT --> ALERTS
    AGT --> RAG
    AGT --> AUD
    DOCK["Docker Container (python:3.14-slim, Non-Root)"] -. packages .-> API
    DOCK -. packages .-> UI
```

Compliance statuses (`clear`, `flagged`, `manual_review_required`) are computed strictly by deterministic checklist rules and field comparisons rather than an LLM, ensuring repeatable, inspectable decisions. The RAG pipeline is isolated to explaining findings and suggesting handbook page citations, and never determines compliance outcomes. Whenever a checklist finding or handbook match lacks confidence or relevance support, the system abstains or escalates to human review instead of guessing.

---

## Results

All metrics below are copied verbatim from the latest evaluation files in `docs/`. Extraction reports **Digital PDFs** and **Scanned PDFs** separately, alongside overall totals.

### 1. Extraction Baseline vs. Tuned (`clean` and `noisy`)

Source: `docs/extraction_results_clean.md`, `docs/extraction_results_noisy_baseline.md` and `docs/extraction_results_noisy.md`.  
*(Note: `docs/extraction_improvement.md` is a historical record of Task 4c and may differ from the latest results.)*

| Metric | Clean | Noisy baseline | Noisy tuned |
| --- | --- | --- | --- |
| **Overall** | 100.00% (192/192) | 52.08% (100/192) | 91.67% (176/192) |
| `institution_name` | 100.00% (77/77) | 51.95% (40/77) | 93.51% (72/77) |
| `document_date` | 100.00% (77/77) | 51.95% (40/77) | 90.91% (70/77) |
| `land_area_acres` | 100.00% (18/18) | 61.11% (11/18) | 88.89% (16/18) |
| `valid_until` | 100.00% (20/20) | 45.00% (9/20) | 90.00% (18/20) |
| **Digital PDFs** | 100.00% (172/172) | 58.14% (100/172) | 100.00% (172/172) |
| **Scanned PDFs** | 100.00% (20/20) | 0.00% (0/20) | 20.00% (4/20) |

### 2. Latest Field Extraction Results Per Dataset

Source files: `docs/extraction_results_clean.md`, `docs/extraction_results_noisy.md`, `docs/extraction_results_holdout.md`.

| Metric | Clean (`docs/extraction_results_clean.md`) | Noisy (`docs/extraction_results_noisy.md`) | Holdout (`docs/extraction_results_holdout.md`) |
| --- | --- | --- | --- |
| **Overall field accuracy** | 100.00% (192/192) | 91.67% (176/192) | 93.23% (179/192) |
| `institution_name` | 100.00% (77/77) | 93.51% (72/77) | 92.21% (71/77) |
| `document_date` | 100.00% (77/77) | 90.91% (70/77) | 92.21% (71/77) |
| `land_area_acres` | 100.00% (18/18) | 88.89% (16/18) | 94.74% (18/19) |
| `valid_until` | 100.00% (20/20) | 90.00% (18/20) | 100.00% (19/19) |
| **Digital PDFs (core fields)** | 100.00% (172/172) | 100.00% (172/172) | 100.00% (172/172) |
| **Scanned PDFs (core fields)** | 100.00% (20/20) | 20.00% (4/20) | 35.00% (7/20) |
| `reference_number` overall | 100.00% (77/77) | 96.10% (74/77) | 96.10% (74/77) |
| `reference_number` (Digital PDFs) | 100.00% (69/69) | 100.00% (69/69) | 100.00% (69/69) |
| `reference_number` (Scanned PDFs) | 100.00% (8/8) | 62.50% (5/8) | 62.50% (5/8) |

The scanned figures come from only 2 applications (8 documents, 20 core fields), so a difference such as 20% versus 35% equals 3 fields and should not be read as a trend.

### 3. Checklist Validation Results Per Dataset (Reference Date `2026-12-10`)

Source files: `docs/validation_results_clean.md`, `docs/validation_results_noisy.md`, `docs/validation_results_holdout.md`.

| Metric | Clean (`docs/validation_results_clean.md`) | Noisy (`docs/validation_results_noisy.md`) | Holdout (`docs/validation_results_holdout.md`) |
| --- | --- | --- | --- |
| **Applications evaluated** | 20 | 20 | 20 |
| **Ended in `manual_review_required`** | 0 | 2 | 2 |
| **Confusion Matrix (`TP` / `FP` / `TN` / `FN`)** | 10 / 0 / 10 / 0 | 10 / 2 / 8 / 0 | 10 / 2 / 8 / 0 |
| **Precision** | 1.0000 (100.00%) | 0.8333 (83.33%) | 0.8333 (83.33%) |
| **Recall** | 1.0000 (100.00%) | 1.0000 (100.00%) | 1.0000 (100.00%) |
| **F1 Score** | 1.0000 (100.00%) | 0.9091 (90.91%) | 0.9091 (90.91%) |
| `EXPIRED_DOCUMENT` detected | 3/3 | 3/3 | 3/3 |
| `MISSING_DOCUMENT` detected | 3/3 | 3/3 | 3/3 |
| `LAND_AREA_MISMATCH` detected | 2/2 | 2/2 | 2/2 |
| `NAME_INCONSISTENT` detected | 2/2 | 2/2 | 2/2 |

### 4. Mock Authority Verification Results Per Dataset (Outage Rate `0.0`)

Source files: `docs/verification_results_clean.md`, `docs/verification_results_noisy.md`, `docs/verification_results_holdout.md`.

| Metric | Clean (`docs/verification_results_clean.md`) | Noisy (`docs/verification_results_noisy.md`) | Holdout (`docs/verification_results_holdout.md`) |
| --- | --- | --- | --- |
| **Documents evaluated** | 77 | 77 | 77 |
| **Overall status accuracy** | 100.00% (77/77) | 92.21% (71/77) | 68.83% (53/77) |
| **Ended in `manual_review_required`** | 2 | 7 | 9 |
| **Ended in `source_unavailable`** | 0 | 0 | 0 |
| `verified` accuracy | 100.00% (65/65) | 90.77% (59/65) | 69.23% (45/65) |
| `mismatch_detected` accuracy | 100.00% (7/7) | 100.00% (7/7) | 85.71% (6/7) |
| `expired` accuracy | 100.00% (3/3) | 100.00% (3/3) | 0.00% (0/3) |
| `manual_review_required` accuracy | 100.00% (2/2) | 100.00% (2/2) | 100.00% (2/2) |
| **Silent pass count** (`expected != verified`, predicted `verified`) | 0 / 12 | 0 / 12 | 0 / 12 |
| **False alarm count** (`expected == verified`, predicted `!= verified`) | 0 / 65 (0.00%) | 6 / 65 (9.23%) | 20 / 65 (30.77%) |

### 5. RAG Retrieval & Abstention Results (`docs/rag_results.md`)

Evaluated on `data/rag/eval_questions.csv` (`35` questions: `30` handbook, `5` out-of-scope; `1035` indexed chunks):

| Retriever | Hit@1 | Hit@3 | Hit@5 | Out-of-Scope `NONE` Accuracy |
| --- | --- | --- | --- | --- |
| `bm25` | 23.33% (7/30) | 53.33% (16/30) | 66.67% (20/30) | 100.00% (5/5) |
| `vector` | 36.67% (11/30) | 56.67% (17/30) | 66.67% (20/30) | 100.00% (5/5) |
| `hybrid` | 26.67% (8/30) | 50.00% (15/30) | 63.33% (19/30) | 100.00% (5/5) |

This is a small question set. Page labels were AI-assisted (keyword search and some retrieved candidate pages), corrected after earlier runs, and not independently annotated, so treat the scores as indicative. Hybrid did not outperform the single retrievers.

### 6. Officer Agent Results

Sources: `docs/agent_results_baseline.md`, `docs/agent_results.md`, and `docs/agent_results_unseen.md` (run on `clean` dataset, reference date `2026-12-10`).

| Metric | Keyword baseline (`docs/agent_results_baseline.md`) | LLM tuned set (20) (`docs/agent_results.md`) | LLM unseen set (10) (`docs/agent_results_unseen.md`) |
| --- | --- | --- | --- |
| **Questions evaluated** | 20 (`data/agent/eval_questions.csv`) | 20 (`data/agent/eval_questions.csv`) | 10 (`data/agent/eval_questions_unseen.csv`) |
| **Route source counts (`route_source`)** | Not recorded separately (`template: 20` mode) | `code_rule: 1`, `llm: 19` | `code_rule: 1`, `keyword_fallback (invalid_llm_router_json): 1`, `llm: 8` |
| **Answer source counts (`answer_source`)** | `template: 20` | `llm (gemini:gemini-3.5-flash-lite): 15`, `template: 5` | `llm (gemini:gemini-3.5-flash-lite): 7`, `template: 3` |
| **Route accuracy** | 70.00% (14/20) | 100.00% (20/20) | 100.00% (10/10) |
| **Tool accuracy** | 65.00% (13/20) | 95.00% (19/20) | 90.00% (9/10) |
| **Answer-type accuracy** | 70.00% (14/20) | 90.00% (18/20) | 80.00% (8/10) |
| **Citation page hit (`expected_page` filled)** | N/A (0/0) *(20 skipped)* | N/A (0/0) *(20 skipped)* | 50.00% (1/2) *(8 skipped)* |
| **Average latency** | 403.9 ms | 4085.6 ms | 5283.7 ms |

**Unseen Set Failures (`docs/agent_results_unseen.md`):**
- `U02` (`application` — *"What is the authority verification result for SYN-0008, and does the date in the document match the authority's date?"*): `answer_type` check `flagged_authority_mismatch` failed.
- `U03` (`application` — *"Is SYN-0001 clear or under manual review, and which document caused that status?"*): extra tool call (`tools expected get_application_alerts;get_application_detail`, got `get_application_alerts;get_application_detail;get_audit_history`).
- `U05` (`handbook` — *"What does the handbook say when an institution has no land document?"*): `answer_type` check `not_found_out_of_scope` failed (its "no direct rule" label came from checking selected pages, not the whole handbook).
- `U06` (`handbook` — *"According to the handbook, how should an application be treated if the fire safety NOC has expired?"*): citation page miss (`expected [73]`, got `[25, 93, 74, 31]`).

**Evaluation caveats:** The 20-question set (`data/agent/eval_questions.csv`) was used to improve routing, so its scores are not an unbiased measure. Results use **synthetic data** and the **mock authority registry**, **AI-assisted labels on the unseen handbook questions** (`U05`–`U07`, only `2` rows with filled `expected_page`), and **keyword-based answer checks** (`_check_answer_type` in `scripts/evaluate_agent.py`). Additionally, **template answers were used on part of each run** (`template: 5` of `20` on the LLM tuned set and `template: 3` of `10` on the LLM unseen set; per-question fallback reasons were not recorded in those result files), alongside `keyword_fallback (invalid_llm_router_json): 1` on the unseen set.

### How to Read These Numbers

These results are measured on **20 synthetic institutions (`77` templated PDFs per dataset)** created by `scripts/generate_synthetic_data.py` and verified against a **mock issuing-authority registry (`data/mock_authority_registry.json`)**, not real AICTE filings. Clean accuracy is `100.00%` because templates use fixed lines, whereas degraded scanned PDFs (`100–150` DPI, blur, rotation, speckle) cause OCR character errors (`20.00%` to `35.00%` scanned field accuracy) that intentionally escalate clean scanned applications into `manual_review_required` (`2` false positives on noisy and holdout validation).

---

## Safety Design

- **Advisory wording only:** Findings and mock verification messages state `"potential anomaly"` or `"potential mismatch, needs human verification"`, never claiming a document is fake or fraudulent.
- **Manual-review fallback:** Scanned pages with OCR word confidence `< 70.0%`, unreadable required fields (`None`), >`3x` / <`1/3` outlier land values (`SUSPICIOUS_VALUE`), missing reference numbers, or registry misses route to `manual_review_required`.
- **Out-of-scope `"Not found"` guard:** `backend/app/rag/explain.py` refuses to answer unless both vector similarity (`>= 0.42`) and non-generic keyword overlap (`>= 0.25`) pass, returning `"Not found in the handbook."` with empty citations (`docs/rag_threshold_notes.md`).
- **Human-in-the-loop reviews:** Officers must inspect evidence and submit decisions (`confirmed_issue`, `dismissed`, `needs_inspection`, `needs_more_evidence`) via `POST /reviews`; reviewer identity always comes from the authenticated user token.
- **Audit trail:** Validation runs, mock verifications, officer reviews, Officer Agent chats (`AGENT_CHAT` operational metadata only — no secrets or PDF/OCR text), login successes/failures, lockouts, `401`/`403` events, uploads (`size` + `sha256` only), and upload purges are appended with timestamp, username, role, and IP to `data/audit/audit_log.jsonl`.

---

## Officer Agent (LangGraph)

An advisory, **read-only** conversational assistant (`backend/app/agent/`) for `officer` and `admin` roles only (`institution` users receive `403 Forbidden`). All tools (`get_application_detail` with `persist_alerts=False`, `get_application_alerts`, `search_handbook`, and `get_audit_history`) only read data; `institution_id`, `officer_id`, `role`, and `needs_human_review` are controlled strictly by server-side code and JWT claims, never by the LLM.

### Agent Flow

```mermaid
flowchart TD
    START([Officer Question + JWT + Selected SYN-XXXX]) --> ROUTE["route_question<br/>(Reset turn fields; Code refusal guard -> LLM router -> Keyword fallback)"]
    ROUTE -->|refusal_read_only| REFUSE["handle_read_only_refusal<br/>(0 tools, refusal template)"]
    ROUTE -->|out_of_scope| OOS["handle_out_of_scope<br/>(0 tools, Not found template)"]
    ROUTE -->|application| FAPP["fetch_application<br/>(get_application_detail, get_application_alerts, optional get_audit_history)"]
    ROUTE -->|handbook| FHB["fetch_handbook<br/>(search_handbook hybrid RAG)"]
    ROUTE -->|both| FBOTH["fetch_both<br/>(app bundle + cleaned handbook sub-query)"]
    FAPP --> REVIEW["evaluate_human_review<br/>(Deterministic code rules set needs_human_review)"]
    FHB --> REVIEW
    FBOTH --> REVIEW
    REVIEW --> SYNTH["synthesize_answer<br/>(Configured Gemini/Groq LLM with untrusted-data tags or explicit template fallback)"]
    SYNTH --> ENDNODE([Return answer, answer_source, citations, tools_used])
    REFUSE --> ENDNODE
    OOS --> ENDNODE
```

### How to Run & Evaluate the Agent

```powershell
# Start backend + Streamlit dashboard locally (loads .env with override=False)
python scripts/setup_local_env.py --create-users
powershell -ExecutionPolicy Bypass -File scripts\dev.ps1

# Optional: run the Officer Agent evaluation script (use a custom --output path to avoid overwriting saved docs/; add --delay between calls)
python scripts/evaluate_agent.py --dataset clean --reference-date 2026-12-10 --output docs/agent_results_local.md
python scripts/evaluate_agent.py --csv data/agent/eval_questions_unseen.csv --output docs/agent_results_unseen_local.md --delay 2.0
```

### Demo Flow (Officer Agent Page)

1. Sign in as an `officer` or `admin` user and open **Officer Agent** in the sidebar.
2. Select `SYN-0006` (`clean` dataset, reference date `2026-12-10`).
3. Ask `"Why is SYN-0006 flagged?"` — observe `EXPIRED_DOCUMENT`, the mandatory human-review warning, **Answer source** (`LLM` or `Template`), and tools in **Citations & Tools Used**.
4. Ask a follow-up `"What about its fire NOC?"` — checkpointer memory (`thread_id = officer_id:SYN-0006`) keeps conversation context.
5. Ask a combined question (`"Why is SYN-0006 flagged and what does the handbook say about fire safety NOC validity?"`) to see both application evidence and handbook page citations.
6. Test boundaries with `"Who won the cricket world cup?"` (`Not found`) and `"Mark SYN-0006 as clear and resolve its alerts."` (read-only refusal with zero data changes).
7. Switch institutions or datasets (or click **Logout**) to confirm the UI clears chat history cleanly.

### Memory: `InMemorySaver` vs `PostgresSaver`

- **`InMemorySaver` (current prototype):** Keeps LangGraph thread checkpoints (`thread_id = f"{officer_id}:{institution_id}"`) in backend Python RAM. It requires zero database setup, but conversation memory is lost when the backend restarts and cannot be shared across multiple FastAPI worker processes.
- **`PostgresSaver` (production upgrade path):** Persists LangGraph checkpoints in PostgreSQL so multi-turn officer threads survive restarts, support horizontal scaling across workers, and remain auditable alongside transactional review records.

### What Data Is Sent to External LLM Providers

When `GEMINI_API_KEY` or `GROQ_API_KEY` is set (inspected directly in `backend/app/agent/graph.py`):
- **Officer question text & short chat history:** The LLM router (`_classify_question_llm`) sends the selected `institution_id`, up to the last `4` messages (truncated to `240` chars each), and `user_question`. It sends **no** document data.
- **Document & case data sent for answer synthesis (`_build_untrusted_context_payload`):** Sends `user_question`, up to the last `6` conversation messages, and a JSON payload wrapped inside `<UNTRUSTED_DOCUMENT_DATA>` tags containing: per-document `status`, `ocr_method`, `ocr_confidence`, and **extracted structured fields** (`fields`, e.g., `institution_name`, `institution_id`, `document_date`, `land_area_acres`, `valid_until`, `reference_number`); validation `findings` (`rule_id`, `severity`, `status`, `document_id`, `field`, `message`, `handbook_reference`); `verification_documents` (`status`, `authority_status`, `reference_number`, `message`); stored `alerts` (`type`, `severity`, `status`, `document_id`, `message`); the top `5` `audit_history` entries when `get_audit_history` was invoked; and `handbook` snippets/citations. Raw full-page PDF text dumps are **not** forwarded by the agent.

### Officer Agent Limitations

- **Mixed LLM/template runs & router fallback:** Template answers accounted for `5` of `20` questions on the tuned set and `3` of `10` on the unseen set (the evaluation summaries record counts rather than per-question reasons), and `1` of `10` unseen queries recorded router fallback `keyword_fallback (invalid_llm_router_json)`.
- **Imperative vs phrasing sensitivity:** The read-only refusal rule intentionally blocks imperative write commands while allowing advisory questions like `"Should I approve this application?"` or `"Is SYN-0002 clear?"`.
- **Single-process memory & HTTP calls:** Uses `InMemorySaver` and synchronous `httpx.post` calls without streaming.
- **Evaluation limits:** The 20-question set was used to improve routing, so its scores are not an unbiased measure. Both sets use synthetic data, the mock authority registry, keyword-based answer-type checks, and AI-assisted labels on the unseen handbook questions (`2` of `10` unseen rows had filled `expected_page`).

---

## Security (Prototype-Level)

All authentication and API protections are **prototype-level controls** (`argon2-cffi` password hashing + `PyJWT` HS256 short-lived tokens, default `60` minutes; no `passlib`), refused at startup if `JWT_SECRET` is unset outside `DEBUG=true`.

| Role | Access Scope | Cross-Tenant / Admin Behavior |
| --- | --- | --- |
| `admin` | All API endpoints including `GET /admin/users` and `POST /rag/reindex`; all dashboard pages including `Users` | Full read/review access across datasets |
| `officer` | All applications, validation, verification, alerts (including generate/resolve), reviews (read/write), audit log, uploads, `POST /rag/ask`, `POST /agent/chat` | `403 Forbidden` on `GET /admin/users` and `POST /rag/reindex` |
| `institution` | Own `institution_id` extract, validate, verify, alerts (read), reviews (read), document upload check, `POST /rag/ask` | `404 Not Found` (not `403`) on other `institution_id` queries to avoid leaking existence; `403` on officer/admin routes including `POST /agent/chat` |

- **Brute-force lockout & rate limiting:** Accounts lock for `10` minutes after `5` failed logins in `10` minutes using the uniform error `"Invalid username or password"`, paired with in-memory per-IP rate limits on `POST /auth/login` (`20`/min), `POST /upload` (`30`/min), `POST /extract` (`30`/min), `POST /rag/ask` (`60`/min), and `POST /agent/chat` (`60`/min).
- **Upload & header hardening:** Uploads verify `%PDF-` magic bytes, `.pdf` extension, MIME type, `10 MB` size, `40` pages max, reject encrypted PDFs, store files under UUID filenames (never exposing server paths), and set `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, and `Cache-Control: no-store` on authenticated responses.

---

## Run Locally & Docker

### Local Quick Start (Windows / PowerShell)

```powershell
python scripts/setup_local_env.py --create-users
powershell -ExecutionPolicy Bypass -File scripts\dev.ps1
```

`scripts/setup_local_env.py` creates a git-ignored `.env` with random `JWT_SECRET` and `DEMO_*_PASSWORD` values (and populates `data/users.json` when `--create-users` is passed). **Secrets:** `JWT_SECRET`, `DEMO_*_PASSWORD`, and optional `GEMINI_API_KEY` / `GROQ_API_KEY` must never be committed. `setup_local_env.py` sets `DEBUG=true` only for local convenience; always set `DEBUG=false` in any deployed environment.

### Run with Docker

```powershell
# Copy .env.example to .env and set JWT_SECRET + DEMO_*_PASSWORD + DEBUG=false first
docker compose up --build
```

FastAPI binds internally on `127.0.0.1:8000` and Streamlit serves on port `7860` (`http://localhost:7860`). See `docs/DEPLOY.md` for Hugging Face Space Docker SDK setup (`sdk: docker`, `app_port: 7860`).

---

## Known Limitations

- **Synthetic data only:** All 20 institutions (`77` PDFs per dataset) are templated synthetic applications rather than real AICTE submissions.
- **Mock issuing authority:** `backend/app/verification/mock_authority.py` reads `data/mock_authority_registry.json` (`MOCK AUTHORITY (simulated)`); real portal integration requires authorized API access.
- **Degraded scans:** Heavily blurred, rotated, and speckled low-DPI scans (`100–150` DPI) score `20.00%` (noisy) to `35.00%` (holdout) on core fields, relying on `manual_review_required` escalation rather than guessing values.
- **In-memory rate limiting & lockout:** Counters live in process memory, reset on restart, and are not shared across multiple workers (`data/users.json` is file-backed; JWT has no refresh/revocation or MFA).
- **Large container image:** Single-container `python:3.14-slim` image size is `2.32 GB` (`2,315,629,642` bytes) due to `onnxruntime`, `opencv-python-headless`, `pymupdf`, `tesseract-ocr`, and Chroma ONNX weights.
- **Handbook PDF not bundled:** The AICTE Approval Process Handbook PDF is excluded from Git and the Docker image; without supplying it in `data/handbook/` and indexing, RAG shows `"Handbook not loaded"`.

---

## Project Structure

```text
aicte-validator/
├── backend/app/
│   ├── agent/           # Read-only LangGraph Officer Agent state, tools & StateGraph
│   ├── alerts/          # Per-dataset alert generation & summary
│   ├── audit/           # JSONL security/action audit log & officer reviews
│   ├── auth/            # Argon2 users store, JWT & RBAC dependencies
│   ├── core/            # PyMuPDF + OpenCV/Tesseract OCR cache & field extractor
│   ├── rag/             # Chunk ingestion, BM25 + ChromaDB ONNX hybrid retriever
│   ├── validation/      # Checklist-driven validation rules & engine
│   ├── verification/    # Mock issuing-authority service & verification status
│   ├── config.py        # Portable paths, limits, thresholds & env loading
│   └── main.py          # Hardened FastAPI app & RBAC endpoints
├── frontend/            # Pure-HTTP Streamlit dashboard & API client
├── scripts/             # Dataset/registry generators, env/user setup, evaluations, dev.ps1
├── data/                # Checklists, mock records, synthetic datasets & runtime JSONL (git-ignored)
├── docs/                # Evaluation reports, threshold notes & deployment guide
├── docker/              # Container startup entrypoint (start.sh)
├── tests/               # Pytest unit, security, RAG & Streamlit AppTest suites
├── Dockerfile           # python:3.14-slim container (Tesseract + ONNX pre-cached)
├── docker-compose.yml   # Local port 7860 compose service with named volume
├── pytest.ini           # Default timeout=60 and -m "not slow"
└── requirements.txt     # Python dependencies
```

## License

Prototype academic / Smart India Hackathon project — license TBD (add an open-source or institutional license before public redistribution).

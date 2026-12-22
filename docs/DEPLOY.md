# Deployment Guide (Docker & Hugging Face Spaces)

> **Important Prototype & Demo Notice:**  
> This application uses **synthetic datasets only** (`SYN-0001` through `SYN-0020`). All issuing-authority verification checks come from a **MOCK authority registry (simulated)** for demonstration — there is no live government API integration.

---

## 1. Local Docker Run (`docker compose`)

1. Copy `.env.example` to `.env` and set required secrets (`JWT_SECRET` and demo account passwords):
   ```dotenv
   JWT_SECRET=<your-long-random-secret>
   DEBUG=false
   DEMO_ADMIN_PASSWORD=<admin-demo-password>
   DEMO_OFFICER1_PASSWORD=<officer1-demo-password>
   DEMO_OFFICER2_PASSWORD=<officer2-demo-password>
   DEMO_INST_0001_PASSWORD=<inst-0001-demo-password>
   DEMO_INST_0006_PASSWORD=<inst-0006-demo-password>
   DEMO_INST_0016_PASSWORD=<inst-0016-demo-password>
   ```
   *(Outside `DEBUG=true`, the container refuses to start if `JWT_SECRET` is empty or set to a default placeholder.)*

2. Build and start the container:
   ```powershell
   docker compose up --build
   ```

3. Access the Streamlit dashboard at `http://localhost:7860`. FastAPI runs internally inside the container on `127.0.0.1:8000` (not exposed publicly by `docker-compose.yml`). Data persists in the named Docker volume `aicte_data` mounted at `/app/data`.

---

## 2. Deploying on Hugging Face Spaces (Docker SDK)

1. Create a new Space on Hugging Face choosing **Space SDK = Docker**.
2. Add the Space YAML front matter at the top of the Space's `README.md`:
   ```yaml
   ---
   title: AICTE Application Validator
   emoji: 📋
   colorFrom: blue
   colorTo: indigo
   sdk: docker
   app_port: 7860
   ---
   ```
3. Push the repository contents (Dockerfile, `backend/`, `frontend/`, `scripts/`, `docker/`, `requirements.txt`, static `data/checklists/`, `data/mock_aicte_records.json`, `data/rag/eval_questions.csv`) without `.env`, `data/users.json`, caches, or generated PDFs.
4. Configure **Space Secrets** (Settings -> Variables and secrets) — NEVER commit these to Git:
   - **Secrets:**
     - `JWT_SECRET`
     - `DEMO_ADMIN_PASSWORD`
     - `DEMO_OFFICER1_PASSWORD`
     - `DEMO_OFFICER2_PASSWORD`
     - `DEMO_INST_0001_PASSWORD`
     - `DEMO_INST_0006_PASSWORD`
     - `DEMO_INST_0016_PASSWORD`
     - *(Optional)* `GEMINI_API_KEY` / `GROQ_API_KEY` if enabling LLM-assisted RAG mode
   - **Variables:**
     - `DEBUG=false`
     - `DATA_DIR=/app/data` (or `/data` if persistent storage is attached on the Space)
     - `UPLOAD_RETENTION_DAYS=30`

### Providing the Public Handbook PDF (Optional)
The official AICTE Approval Process Handbook PDF is **not committed** to this repository.
- On startup, `docker/start.sh` checks `$DATA_DIR/handbook/` for `*.pdf`.
- If absent, the app starts cleanly without RAG, and **Ask the Handbook** displays a *"Handbook not loaded"* notice.
- To enable RAG citations, download the public AICTE Approval Process Handbook PDF inside the container or mounted volume as `$DATA_DIR/handbook/aph.pdf` (separate download step), then run:
  ```bash
  python -c "from backend.app.rag.ingest import ingest_handbook; print(ingest_handbook())"
  ```
  or trigger `POST /rag/reindex` as an `admin` user.

---

## 3. Free-Tier & Public Demo Considerations

- **Free-tier limits:** Hugging Face Spaces free CPU tier sleeps when idle (~few minutes of inactivity), causing a cold-start delay on the next visit, and has limited RAM/CPU (~16 GB RAM, 2 vCPU shared). Without persistent Space storage, generated runtime state resets when the Space restarts.
- **Public Demo Safety Checklist:**
  - `DEBUG=false` in production/public Spaces (hides `/docs`, `/openapi.json`, and stack traces).
  - Rate limiting enabled on `/auth/login`, `/upload`, `/extract`, `/rag/ask`.
  - Use prototype demo accounts only (`DEMO_*_PASSWORD` via Space Secrets, never hardcoded).
  - Synthetic applications only — never upload real institution or personal documents to the public demo.

#!/usr/bin/env bash
set -euo pipefail

export DATA_DIR="${DATA_DIR:-/app/data}"
export DEBUG="${DEBUG:-false}"
export PORT="${PORT:-7860}"
export API_BASE_URL="${API_BASE_URL:-http://127.0.0.1:8000}"

# 1. Fail fast if JWT_SECRET is missing or weak default outside DEBUG mode
debug_lower="$(printf '%s' "$DEBUG" | tr '[:upper:]' '[:lower:]')"
jwt_lower="$(printf '%s' "${JWT_SECRET:-}" | tr '[:upper:]' '[:lower:]')"
if [ "$debug_lower" != "true" ] && [ "$debug_lower" != "1" ] && [ "$debug_lower" != "yes" ]; then
    case "$jwt_lower" in
        ""|"changeme"|"secret"|"default"|"jwt-secret"|"your-secret-key"|"replace-me")
            echo "ERROR: JWT_SECRET must be set to a strong non-default secret unless DEBUG=true." >&2
            exit 1
            ;;
    esac
fi

# 2. Ensure DATA_DIR and required seed files exist (handles freshly mounted empty volumes)
mkdir -p "$DATA_DIR/checklists" "$DATA_DIR/handbook" "$DATA_DIR/rag" "$DATA_DIR/uploads" "$DATA_DIR/alerts" "$DATA_DIR/audit" "$DATA_DIR/reviews" "$DATA_DIR/cache/ocr"
if [ ! -f "$DATA_DIR/checklists/eoa_checklist.json" ] && [ -f /app/seed_data/checklists/eoa_checklist.json ]; then
    cp /app/seed_data/checklists/eoa_checklist.json "$DATA_DIR/checklists/eoa_checklist.json"
fi
if [ ! -f "$DATA_DIR/mock_aicte_records.json" ] && [ -f /app/seed_data/mock_aicte_records.json ]; then
    cp /app/seed_data/mock_aicte_records.json "$DATA_DIR/mock_aicte_records.json"
fi
if [ ! -f "$DATA_DIR/rag/eval_questions.csv" ] && [ -f /app/seed_data/rag/eval_questions.csv ]; then
    cp /app/seed_data/rag/eval_questions.csv "$DATA_DIR/rag/eval_questions.csv"
fi

# 3. On first start, generate synthetic datasets and mock authority registry
if [ ! -f "$DATA_DIR/synthetic_apps/answers.csv" ] || [ ! -f "$DATA_DIR/synthetic_apps_noisy/answers.csv" ]; then
    echo "Generating synthetic datasets (seed=42)..."
    python scripts/generate_synthetic_data.py
fi
if [ ! -f "$DATA_DIR/synthetic_apps_noisy_holdout/answers.csv" ]; then
    echo "Generating holdout synthetic dataset (seed=7)..."
    python scripts/generate_synthetic_data.py --seed 7
fi
if [ ! -f "$DATA_DIR/mock_authority_registry.json" ]; then
    echo "Generating mock issuing-authority registry..."
    python scripts/generate_authority_registry.py
fi

# 4. Build RAG index if handbook PDFs are present; otherwise continue cleanly without RAG
if [ ! -f "$DATA_DIR/rag/chunks.jsonl" ]; then
    if ls "$DATA_DIR/handbook/"*.pdf >/dev/null 2>&1; then
        echo "Building RAG index from handbook PDF(s)..."
        python -c "from backend.app.rag.ingest import ingest_handbook; print(ingest_handbook())"
    else
        echo "No handbook PDF found in $DATA_DIR/handbook; starting without RAG index."
    fi
fi

# 5. Create demo users from environment variables without printing passwords to logs
if [ ! -f "$DATA_DIR/users.json" ]; then
    echo "Creating prototype demo users..."
    python scripts/create_demo_users.py --quiet
fi

# 6. Launch internal FastAPI backend and Streamlit dashboard; exit if either terminates
uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 &
API_PID=$!

streamlit run frontend/streamlit_app.py \
    --server.address 0.0.0.0 \
    --server.port "$PORT" \
    --server.headless true &
UI_PID=$!

cleanup() {
    kill "$API_PID" "$UI_PID" 2>/dev/null || true
}
trap cleanup SIGTERM SIGINT

wait -n "$API_PID" "$UI_PID"
EXIT_CODE=$?
cleanup
wait || true
exit "$EXIT_CODE"

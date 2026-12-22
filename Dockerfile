# Single-container image running internal FastAPI (port 8000) + public Streamlit (port 7860)
FROM python:3.14-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DATA_DIR=/app/data \
    DEBUG=false \
    API_BASE_URL=http://127.0.0.1:8000 \
    PORT=7860

WORKDIR /app

# Install Tesseract OCR (English) cleanly without extra docs/recommends
RUN apt-get update && apt-get install -y --no-install-recommends \
    tesseract-ocr \
    tesseract-ocr-eng \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code and minimal static seed data (no secrets, users, uploads, or PDFs)
COPY backend ./backend
COPY frontend ./frontend
COPY scripts ./scripts
COPY docker ./docker
COPY data/checklists ./seed_data/checklists
COPY data/mock_aicte_records.json ./seed_data/mock_aicte_records.json
COPY data/rag/eval_questions.csv ./seed_data/rag/eval_questions.csv

# Normalize CRLF line endings on startup script and prepare non-root user
RUN sed -i 's/\r$//' /app/docker/start.sh && chmod +x /app/docker/start.sh \
    && useradd -m -u 1000 appuser \
    && mkdir -p /app/data /app/data/handbook /app/data/uploads \
    && chown -R appuser:appuser /app

USER appuser

# Pre-download Chroma default ONNX embedding model at build time as non-root user
RUN python -c "from chromadb.utils.embedding_functions import DefaultEmbeddingFunction; ef = DefaultEmbeddingFunction(); ef(['warmup'])"

EXPOSE 7860

HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3)" || exit 1

CMD ["/app/docker/start.sh"]

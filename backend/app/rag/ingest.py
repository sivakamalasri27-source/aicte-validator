import json
from pathlib import Path
import re

import chromadb
from chromadb.utils.embedding_functions import DefaultEmbeddingFunction

from backend.app.config import (
    HANDBOOK_DIR,
    RAG_CHROMA_DIR,
    RAG_CHUNKS_PATH,
    RAG_COLLECTION_NAME,
)
from backend.app.core.ocr import extract_text

# Chunking defaults (~500-800 characters with 100-char overlap)
DEFAULT_MIN_CHUNK = 500
DEFAULT_CHUNK_SIZE = 700
DEFAULT_MAX_CHUNK = 800
DEFAULT_OVERLAP = 100

HEADING_PATTERN = re.compile(
    r"^(?:CHAPTER\b.*|APPENDIX\b.*|\d+(?:\.\d+){0,3}\s+[A-Z][^\n]{2,80}|[A-Z][A-Z0-9\s,&/\-]{4,75})$"
)


def _find_headings_with_offsets(page_text: str) -> list[tuple[int, str]]:
    """Find candidate section headings and their character start offsets on a page."""
    headings: list[tuple[int, str]] = []
    offset = 0
    for raw_line in page_text.split("\n"):
        line = raw_line.strip()
        if line and not line.endswith(".") and HEADING_PATTERN.match(line):
            headings.append((offset, line))
        offset += len(raw_line) + 1
    return headings


def _nearest_heading_at(
    headings: list[tuple[int, str]],
    offset: int,
    fallback: str | None,
) -> str | None:
    """Return the latest heading appearing at or before `offset` on the page."""
    current = fallback
    for h_offset, h_text in headings:
        if h_offset <= offset:
            current = h_text
        else:
            break
    return current


def chunk_pages(
    pages: list[dict],
    source: str,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    overlap: int = DEFAULT_OVERLAP,
) -> list[dict]:
    """
    Split extracted PDF pages into ~500-800 char overlapping chunks.
    Chunks never cross page boundaries.
    """
    chunks: list[dict] = []
    carry_heading: str | None = None

    for page_info in pages:
        page_num = int(page_info["page"])
        text = (page_info.get("text") or "").strip()
        if not text:
            continue

        headings = _find_headings_with_offsets(text)
        text_len = len(text)
        start = 0
        chunk_idx = 0

        while start < text_len:
            target_end = min(start + chunk_size, text_len)
            end = target_end

            # Prefer breaking cleanly on whitespace/newline inside [500, 800] chars
            if end < text_len:
                search_start = min(start + DEFAULT_MIN_CHUNK, end)
                search_end = min(start + DEFAULT_MAX_CHUNK, text_len)
                window = text[search_start:search_end]
                split_pos = max(window.rfind("\n"), window.rfind(" "))
                if split_pos != -1:
                    end = search_start + split_pos

            chunk_text = text[start:end].strip()
            if chunk_text:
                heading = _nearest_heading_at(headings, start, carry_heading)
                chunks.append(
                    {
                        "chunk_id": f"{source}::p{page_num}::c{chunk_idx}",
                        "text": chunk_text,
                        "page": page_num,
                        "source": source,
                        "heading": heading,
                    }
                )
                chunk_idx += 1

            if end >= text_len:
                break

            start = max(start + 1, end - overlap)

        if headings:
            carry_heading = headings[-1][1]

    return chunks


def _build_chroma_index(chunks: list[dict], chroma_dir: Path) -> None:
    """Build or rebuild the persistent ChromaDB vector index using ONNX embeddings."""
    chroma_dir.mkdir(parents=True, exist_ok=True)
    client = chromadb.PersistentClient(path=str(chroma_dir))
    embedding_fn = DefaultEmbeddingFunction()

    # Recreate collection cleanly so stale chunks from old handbooks are removed
    existing = [c.name for c in client.list_collections()]
    if RAG_COLLECTION_NAME in existing:
        client.delete_collection(name=RAG_COLLECTION_NAME)

    collection = client.create_collection(
        name=RAG_COLLECTION_NAME,
        embedding_function=embedding_fn,
        metadata={"hnsw:space": "cosine"},
    )

    batch_size = 100
    for i in range(0, len(chunks), batch_size):
        batch = chunks[i : i + batch_size]
        collection.add(
            ids=[c["chunk_id"] for c in batch],
            documents=[c["text"] for c in batch],
            metadatas=[
                {
                    "page": c["page"],
                    "source": c["source"],
                    "heading": c["heading"] or "",
                }
                for c in batch
            ],
        )


def ingest_handbook(
    handbook_dir: Path = HANDBOOK_DIR,
    chunks_path: Path = RAG_CHUNKS_PATH,
    chroma_dir: Path = RAG_CHROMA_DIR,
) -> dict:
    """Ingest all handbook PDFs, save chunks.jsonl, and build the Chroma vector index."""
    pdf_files = sorted(Path(handbook_dir).glob("*.pdf"))
    if not pdf_files:
        return {
            "files_indexed": 0,
            "pages_indexed": 0,
            "chunks_indexed": 0,
            "ocr_pages": [],
            "message": f"No PDF files found in {handbook_dir}.",
        }

    all_chunks: list[dict] = []
    total_pages = 0
    ocr_pages: list[dict] = []

    for pdf_path in pdf_files:
        pages = extract_text(pdf_path)
        total_pages += len(pages)
        for p in pages:
            if p.get("method") == "ocr":
                ocr_pages.append({"source": pdf_path.name, "page": p["page"]})

        all_chunks.extend(chunk_pages(pages, source=pdf_path.name))

    chunks_path.parent.mkdir(parents=True, exist_ok=True)
    with chunks_path.open("w", encoding="utf-8") as f:
        for chunk in all_chunks:
            f.write(json.dumps(chunk, ensure_ascii=False) + "\n")

    if all_chunks:
        _build_chroma_index(all_chunks, chroma_dir)

    return {
        "files_indexed": len(pdf_files),
        "pages_indexed": total_pages,
        "chunks_indexed": len(all_chunks),
        "ocr_pages": ocr_pages,
        "message": "Handbook ingestion and indexing complete.",
    }

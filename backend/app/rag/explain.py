import os
import re

from dotenv import load_dotenv
import httpx

from backend.app import config
from backend.app.config import (
    RAG_GENERIC_WORDS,
    RAG_MIN_KEYWORD_OVERLAP,
    RAG_MIN_VECTOR_SIMILARITY,
    RAG_SCORE_THRESHOLDS,
    RAG_STOPWORDS,
)
from backend.app.rag.retriever import HandbookRetriever

load_dotenv()

NOT_FOUND_MESSAGE = "Not found in the handbook."
HANDBOOK_NOT_LOADED_MESSAGE = (
    "Handbook not loaded. Place the AICTE Approval Process Handbook PDF in data/handbook/ and reindex."
)


def is_handbook_loaded() -> bool:
    """Return True if the indexed handbook chunks file exists and is non-empty."""
    path = config.RAG_CHUNKS_PATH
    return path.is_file() and path.stat().st_size > 0


def _keyword_overlap_fraction(question: str, chunk_text: str) -> float:
    """
    Compute the fraction of meaningful query terms present in `chunk_text`,
    ignoring stopwords and configurable generic handbook words.
    """
    tokens = re.findall(r"[a-z0-9]+", question.lower())
    content_terms = [
        t
        for t in tokens
        if t not in RAG_STOPWORDS and t not in RAG_GENERIC_WORDS and len(t) > 1
    ]
    if not content_terms:
        return 0.0

    doc_tokens = set(re.findall(r"[a-z0-9]+", chunk_text.lower()))
    matched = sum(1 for t in content_terms if t in doc_tokens)
    return matched / len(content_terms)


def _passes_relevance_gate(
    question: str,
    hits: list[dict],
    retriever: str,
    engine: HandbookRetriever,
    score_threshold: float | None,
) -> bool:
    """
    Decide whether retrieved passages are genuinely relevant.
    For hybrid/vector, never gate on RRF score; gate on vector similarity + keyword support.
    """
    if not hits:
        return False

    if score_threshold is not None:
        return hits[0]["score"] >= score_threshold

    top_chunk = hits[0]

    # Signal (a): Vector similarity must exceed calibrated minimum when vector index is used
    if retriever in ("vector", "hybrid"):
        if retriever == "vector":
            top_vector_sim = top_chunk["score"]
        else:
            vec_top = engine.search_vector(question, k=1)
            top_vector_sim = vec_top[0]["score"] if vec_top else 0.0

        if top_vector_sim < RAG_MIN_VECTOR_SIMILARITY:
            return False
    elif retriever == "bm25":
        if top_chunk["score"] < RAG_SCORE_THRESHOLDS.get("bm25", 0.0):
            return False

    # Signal (b): Meaningful query keyword support in the top retrieved chunk
    overlap = _keyword_overlap_fraction(question, top_chunk["text"])
    if overlap < RAG_MIN_KEYWORD_OVERLAP:
        return False

    return True


def _build_snippet(text: str, max_len: int = 240) -> str:
    """Create a single-line snippet for citations."""
    collapsed = " ".join(text.split())
    if len(collapsed) <= max_len:
        return collapsed
    return collapsed[: max_len - 3].rstrip() + "..."


def _call_llm(question: str, passages: list[dict]) -> str:
    """Ask Gemini or Groq using ONLY the retrieved handbook passages."""
    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    groq_key = os.getenv("GROQ_API_KEY", "").strip()

    if not gemini_key and not groq_key:
        raise ValueError(
            "LLM mode requires GEMINI_API_KEY or GROQ_API_KEY in your .env file."
        )

    context_blocks = [
        f"[Page {p['page']}, Source: {p['source']}]\n{p['text']}"
        for p in passages
    ]
    prompt = (
        "Answer using only these passages. If the answer is not in them, "
        "say you cannot find it in the handbook.\n\n"
        f"Passages:\n{chr(10).join(context_blocks)}\n\n"
        f"Question: {question}"
    )

    if gemini_key:
        url = (
            "https://generativelanguage.googleapis.com/v1beta/models/"
            f"gemini-2.0-flash:generateContent?key={gemini_key}"
        )
        resp = httpx.post(
            url,
            json={"contents": [{"parts": [{"text": prompt}]}]},
            timeout=20.0,
        )
        resp.raise_for_status()
        data = resp.json()
        return data["candidates"][0]["content"]["parts"][0]["text"].strip()

    resp = httpx.post(
        "https://api.groq.com/openai/v1/chat/completions",
        headers={"Authorization": f"Bearer {groq_key}"},
        json={
            "model": "llama-3.1-8b-instant",
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.0,
        },
        timeout=20.0,
    )
    resp.raise_for_status()
    data = resp.json()
    return data["choices"][0]["message"]["content"].strip()


def explain(
    question: str,
    k: int = 4,
    mode: str = "extractive",
    retriever: str = "hybrid",
    score_threshold: float | None = None,
    retriever_instance: HandbookRetriever | None = None,
) -> dict:
    """Retrieve matching handbook passages and produce an extractive or LLM-assisted answer."""
    if retriever_instance is None and not is_handbook_loaded():
        return {
            "answer": HANDBOOK_NOT_LOADED_MESSAGE,
            "citations": [],
            "mode": mode,
            "handbook_loaded": False,
        }

    engine = retriever_instance if retriever_instance is not None else HandbookRetriever()
    hits = engine.retrieve(question, k=k, retriever=retriever)

    if not _passes_relevance_gate(question, hits, retriever, engine, score_threshold):
        return {
            "answer": NOT_FOUND_MESSAGE,
            "citations": [],
            "mode": mode,
            "handbook_loaded": True,
        }

    citations = [
        {
            "page": hit["page"],
            "source": hit["source"],
            "snippet": _build_snippet(hit["text"]),
        }
        for hit in hits
    ]

    if mode == "llm":
        answer = _call_llm(question, hits)
    elif mode == "extractive":
        top = citations[0]
        answer = (
            f"According to the AICTE Approval Process Handbook "
            f"({top['source']}, page {top['page']}): {top['snippet']}"
        )
    else:
        raise ValueError(f"Unsupported mode '{mode}'. Use 'extractive' or 'llm'.")

    return {
        "answer": answer,
        "citations": citations,
        "mode": mode,
        "handbook_loaded": True,
    }

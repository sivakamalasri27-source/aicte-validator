import os

from dotenv import load_dotenv
import httpx

from backend.app.config import RAG_SCORE_THRESHOLDS
from backend.app.rag.retriever import HandbookRetriever

load_dotenv()

NOT_FOUND_MESSAGE = "Not found in the handbook."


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
    engine = retriever_instance if retriever_instance is not None else HandbookRetriever()
    hits = engine.retrieve(question, k=k, retriever=retriever)

    threshold = (
        score_threshold
        if score_threshold is not None
        else RAG_SCORE_THRESHOLDS.get(retriever, 0.0)
    )

    if not hits or hits[0]["score"] < threshold:
        return {
            "answer": NOT_FOUND_MESSAGE,
            "citations": [],
            "mode": mode,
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
    }

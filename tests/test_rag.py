from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.rag.explain import NOT_FOUND_MESSAGE, explain
from backend.app.rag.ingest import chunk_pages
from backend.app.rag.retriever import HandbookRetriever

client = TestClient(app)


def test_chunking_never_crosses_page_boundaries():
    pages = [
        {"page": 1, "text": "SECTION 1 LAND NORMS\n" + ("Page one content word. " * 45)},
        {"page": 2, "text": "SECTION 2 FACULTY NORMS\n" + ("Page two content word. " * 45)},
    ]
    chunks = chunk_pages(pages, source="handbook.pdf", chunk_size=650, overlap=100)

    assert len(chunks) >= 4
    page1_chunks = [c for c in chunks if c["page"] == 1]
    page2_chunks = [c for c in chunks if c["page"] == 2]

    assert all("Page two" not in c["text"] for c in page1_chunks)
    assert all("Page one" not in c["text"] for c in page2_chunks)
    assert all(c["heading"] == "SECTION 1 LAND NORMS" for c in page1_chunks)
    assert all(c["heading"] == "SECTION 2 FACULTY NORMS" for c in page2_chunks)


def test_bm25_returns_right_chunk_on_tiny_corpus():
    tiny_corpus = [
        {
            "chunk_id": "doc::p1::c0",
            "text": "Minimum land requirement for an engineering college in rural area is 2.5 acres.",
            "page": 12,
            "source": "handbook.pdf",
            "heading": "Land Norms",
        },
        {
            "chunk_id": "doc::p2::c0",
            "text": "Fire safety NOC must be renewed before expiration by the local fire department.",
            "page": 34,
            "source": "handbook.pdf",
            "heading": "Fire Safety",
        },
        {
            "chunk_id": "doc::p3::c0",
            "text": "Faculty to student ratio for undergraduate engineering courses is 1:20.",
            "page": 56,
            "source": "handbook.pdf",
            "heading": "Faculty Ratio",
        },
    ]
    retriever = HandbookRetriever(chunks=tiny_corpus)
    hits = retriever.search_bm25("minimum land requirement engineering", k=2)

    assert len(hits) >= 1
    assert hits[0]["chunk_id"] == "doc::p1::c0"
    assert hits[0]["page"] == 12


def test_explain_threshold_returns_not_found():
    tiny_corpus = [
        {
            "chunk_id": "doc::p1::c0",
            "text": "AICTE Approval Process Handbook rules for building completion certificate.",
            "page": 10,
            "source": "handbook.pdf",
            "heading": "Building Rules",
        },
        {
            "chunk_id": "doc::p2::c0",
            "text": "Technical Education Regulatory fee schedule and deadlines.",
            "page": 15,
            "source": "handbook.pdf",
            "heading": "Fees",
        },
    ]
    retriever = HandbookRetriever(chunks=tiny_corpus)

    # High threshold forces abstention even if a single weak term matches
    res_high_thresh = explain(
        "building",
        k=2,
        mode="extractive",
        retriever="bm25",
        score_threshold=100.0,
        retriever_instance=retriever,
    )
    assert res_high_thresh["answer"] == NOT_FOUND_MESSAGE
    assert res_high_thresh["citations"] == []

    # Completely unrelated query yields zero BM25 matches -> Not found
    res_unrelated = explain(
        "Neapolitan pizza oven temperature",
        k=2,
        mode="extractive",
        retriever="bm25",
        retriever_instance=retriever,
    )
    assert res_unrelated["answer"] == NOT_FOUND_MESSAGE
    assert res_unrelated["citations"] == []


def test_rag_ask_rejects_empty_and_overlong_questions():
    resp_empty = client.post("/rag/ask", json={"question": "   "})
    assert resp_empty.status_code == 400

    resp_too_long = client.post("/rag/ask", json={"question": "a" * 501})
    assert resp_too_long.status_code == 400

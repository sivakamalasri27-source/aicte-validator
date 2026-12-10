import json
from pathlib import Path
import re

import chromadb
from chromadb.utils.embedding_functions import DefaultEmbeddingFunction
from rank_bm25 import BM25Okapi

from backend.app.config import (
    RAG_CHROMA_DIR,
    RAG_CHUNKS_PATH,
    RAG_COLLECTION_NAME,
    RAG_SCORE_THRESHOLDS,
)


def _tokenize(text: str) -> list[str]:
    """Simple alphanumeric lowercase tokenizer for BM25 keyword search."""
    return re.findall(r"[a-z0-9]+", text.lower())


def load_chunks(chunks_path: Path = RAG_CHUNKS_PATH) -> list[dict]:
    """Load saved chunks from chunks.jsonl, returning [] if the file does not exist."""
    path = Path(chunks_path)
    if not path.is_file():
        return []
    chunks: list[dict] = []
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                chunks.append(json.loads(line))
    return chunks


class HandbookRetriever:
    """Supports BM25, ChromaDB vector, and RRF hybrid retrieval over handbook chunks."""

    def __init__(
        self,
        chunks: list[dict] | None = None,
        chunks_path: Path = RAG_CHUNKS_PATH,
        chroma_dir: Path = RAG_CHROMA_DIR,
    ) -> None:
        self.chunks = chunks if chunks is not None else load_chunks(chunks_path)
        self.chroma_dir = Path(chroma_dir)
        self._chunk_by_id = {c["chunk_id"]: c for c in self.chunks}

        self._bm25 = None
        if self.chunks:
            tokenized_corpus = [_tokenize(c["text"]) for c in self.chunks]
            self._bm25 = BM25Okapi(tokenized_corpus)

    def search_bm25(self, query: str, k: int = 4) -> list[dict]:
        """Keyword retrieval using BM25Okapi."""
        if not self.chunks or self._bm25 is None:
            return []

        tokens = _tokenize(query)
        if not tokens:
            return []

        scores = self._bm25.get_scores(tokens)
        ranked = sorted(
            enumerate(scores),
            key=lambda item: float(item[1]),
            reverse=True,
        )

        results: list[dict] = []
        for idx, score in ranked:
            score_val = float(score)
            if score_val <= 0.0:
                continue
            chunk = self.chunks[idx]
            results.append(
                {
                    "chunk_id": chunk["chunk_id"],
                    "text": chunk["text"],
                    "page": chunk["page"],
                    "source": chunk["source"],
                    "heading": chunk.get("heading"),
                    "score": round(score_val, 4),
                }
            )
            if len(results) >= k:
                break
        return results

    def search_vector(self, query: str, k: int = 4) -> list[dict]:
        """Dense vector retrieval using ChromaDB with ONNX default embeddings."""
        if not self.chroma_dir.exists() or not self.chunks:
            return []

        client = chromadb.PersistentClient(path=str(self.chroma_dir))
        try:
            collection = client.get_collection(
                name=RAG_COLLECTION_NAME,
                embedding_function=DefaultEmbeddingFunction(),
            )
        except Exception:
            return []

        count = collection.count()
        if count == 0:
            return []

        n_results = min(k, count)
        response = collection.query(
            query_texts=[query],
            n_results=n_results,
            include=["documents", "metadatas", "distances"],
        )

        ids = response.get("ids", [[]])[0]
        docs = response.get("documents", [[]])[0]
        metas = response.get("metadatas", [[]])[0]
        dists = response.get("distances", [[]])[0]

        results: list[dict] = []
        for cid, doc_text, meta, dist in zip(ids, docs, metas, dists):
            # Cosine distance in [0, 2] -> similarity in [0, 1]
            similarity = max(0.0, 1.0 - float(dist))
            results.append(
                {
                    "chunk_id": cid,
                    "text": doc_text,
                    "page": int(meta.get("page", 0)),
                    "source": meta.get("source", ""),
                    "heading": meta.get("heading") or None,
                    "score": round(similarity, 4),
                }
            )
        return results

    def search_hybrid(self, query: str, k: int = 4, rrf_k: int = 60) -> list[dict]:
        """Combine BM25 and dense vector rankings via Reciprocal Rank Fusion (RRF)."""
        pool_k = max(k * 3, 20)
        bm25_hits = self.search_bm25(query, k=pool_k)
        vector_hits = self.search_vector(query, k=pool_k)

        # Guard against out-of-scope queries where neither keyword nor semantic score is relevant
        vector_floor = RAG_SCORE_THRESHOLDS["vector"]
        top_vec_score = vector_hits[0]["score"] if vector_hits else 0.0
        if not bm25_hits and top_vec_score < vector_floor:
            return []

        rrf_scores: dict[str, float] = {}
        hit_lookup: dict[str, dict] = {}

        for rank, item in enumerate(bm25_hits, start=1):
            cid = item["chunk_id"]
            rrf_scores[cid] = rrf_scores.get(cid, 0.0) + (1.0 / (rrf_k + rank))
            hit_lookup[cid] = item

        for rank, item in enumerate(vector_hits, start=1):
            if item["score"] < 0.15:
                continue
            cid = item["chunk_id"]
            rrf_scores[cid] = rrf_scores.get(cid, 0.0) + (1.0 / (rrf_k + rank))
            if cid not in hit_lookup:
                hit_lookup[cid] = item

        sorted_ids = sorted(
            rrf_scores.keys(),
            key=lambda cid: rrf_scores[cid],
            reverse=True,
        )[:k]

        results: list[dict] = []
        for cid in sorted_ids:
            base = dict(hit_lookup[cid])
            base["score"] = round(rrf_scores[cid], 4)
            results.append(base)
        return results

    def retrieve(self, query: str, k: int = 4, retriever: str = "hybrid") -> list[dict]:
        """Dispatch retrieval to bm25, vector, or hybrid."""
        if retriever == "bm25":
            return self.search_bm25(query, k=k)
        if retriever == "vector":
            return self.search_vector(query, k=k)
        if retriever == "hybrid":
            return self.search_hybrid(query, k=k)
        raise ValueError(f"Unsupported retriever '{retriever}'. Use bm25, vector, or hybrid.")


def retrieve(
    query: str,
    k: int = 4,
    retriever: str = "hybrid",
    chunks_path: Path = RAG_CHUNKS_PATH,
    chroma_dir: Path = RAG_CHROMA_DIR,
) -> list[dict]:
    """Convenience function to retrieve top-k chunks from disk index."""
    engine = HandbookRetriever(chunks_path=chunks_path, chroma_dir=chroma_dir)
    return engine.retrieve(query, k=k, retriever=retriever)

# RAG Retrieval & Abstention Evaluation Results

- **Questions file:** `data/rag/eval_questions.csv` (35 total rows)
- **Indexed chunks available:** 0
- **Skipped rows (empty `expected_page`):** 30
- **Page-grounded questions evaluated:** 0
- **Out-of-scope (`NONE`) questions evaluated:** 5

> **Note:** No indexed handbook chunks found (`data/rag/chunks.jsonl` is missing or empty). Place the AICTE handbook PDF in `data/handbook/` and run `POST /rag/reindex` (or `ingest_handbook()`) first.

## Retriever Comparison

| Retriever | Hit@1 | Hit@3 | Hit@5 | Out-of-Scope `NONE` Accuracy ("Not found") |
| --- | --- | --- | --- | --- |
| `bm25` | N/A (0/0) | N/A (0/0) | N/A (0/0) | 100.00% (5/5) |
| `vector` | N/A (0/0) | N/A (0/0) | N/A (0/0) | 100.00% (5/5) |
| `hybrid` | N/A (0/0) | N/A (0/0) | N/A (0/0) | 100.00% (5/5) |

# RAG Retrieval & Abstention Evaluation Results

- **Questions file:** `data/rag/eval_questions.csv` (35 total rows)
- **Indexed chunks available:** 1035
- **Skipped rows (empty `expected_page`):** 30
- **Page-grounded questions evaluated:** 0
- **Out-of-scope (`NONE`) questions evaluated:** 5

## Retriever Comparison

| Retriever | Hit@1 | Hit@3 | Hit@5 | Out-of-Scope `NONE` Accuracy ("Not found") |
| --- | --- | --- | --- | --- |
| `bm25` | N/A (0/0) | N/A (0/0) | N/A (0/0) | 100.00% (5/5) |
| `vector` | N/A (0/0) | N/A (0/0) | N/A (0/0) | 100.00% (5/5) |
| `hybrid` | N/A (0/0) | N/A (0/0) | N/A (0/0) | 100.00% (5/5) |

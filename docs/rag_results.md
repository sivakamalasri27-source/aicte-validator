# RAG Retrieval & Abstention Evaluation Results

- **Questions file:** `data/rag/eval_questions.csv` (35 total rows)
- **Indexed chunks available:** 1035
- **Skipped rows (empty `expected_page`):** 0
- **Page-grounded questions evaluated:** 30
- **Out-of-scope (`NONE`) questions evaluated:** 5

## Retriever Comparison

| Retriever | Hit@1 | Hit@3 | Hit@5 | Out-of-Scope `NONE` Accuracy ("Not found") |
| --- | --- | --- | --- | --- |
| `bm25` | 23.33% (7/30) | 53.33% (16/30) | 66.67% (20/30) | 100.00% (5/5) |
| `vector` | 36.67% (11/30) | 56.67% (17/30) | 66.67% (20/30) | 100.00% (5/5) |
| `hybrid` | 26.67% (8/30) | 50.00% (15/30) | 63.33% (19/30) | 100.00% (5/5) |

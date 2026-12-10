# RAG Abstention Threshold Calibration Notes

## Why the Previous Threshold Failed
Previously, `explain()` gated `retriever="hybrid"` against `RAG_SCORE_THRESHOLDS["hybrid"] = 0.015` using the **fused Reciprocal Rank Fusion (RRF) score** (`sum(1 / (60 + rank))`).
- Because RRF scores depend only on rank (`1/61 = 0.0164` for a single rank-1 hit, `0.0328` when ranked #1 in both BM25 and vector), **every** out-of-scope query that matched even a single generic word (`"world"`, `"capital"`, `"prime"`, `"minister"`, `"how"`, `"what"`) exceeded `0.015` and returned confident citations.

## Observed Signal Ranges (Step 1 Diagnosis on `APH_2024-27.pdf`, 1035 chunks)

| Group | Top Vector Similarity Range | Top Hybrid Chunk Keyword Overlap Range |
| --- | --- | --- |
| **5 Out-of-Scope Questions** | `0.1853 – 0.3480` | `0.00 – 0.50` (`0.00` on 4/5; `0.50` on `"What is the capital of France?"` where `vec=0.1853`) |
| **5 In-Scope Questions** | `0.5128 – 0.6838` | `0.80 – 1.00` |
| **`"What is the minimum land required for an engineering institution?"`** | `0.6011` | `0.67` |

## Chosen Thresholds (`backend/app/config.py`)
We replaced RRF-score gating with a **two-signal gate** in `backend/app/rag/explain.py`:
1. **`RAG_MIN_VECTOR_SIMILARITY = 0.42`**:
   - Sits cleanly in the margin between the highest out-of-scope vector similarity (`0.3480` for *"What is the price of petrol today?"*) and the lowest in-scope vector similarity (`0.5128` for *"What is the structure of the Anti Ragging Committee?"*).
2. **`RAG_MIN_KEYWORD_OVERLAP = 0.25`** (after removing `RAG_STOPWORDS` and `RAG_GENERIC_WORDS` such as `world`, `required`, `institution`, `aicte`, `handbook`, `today`):
   - Requires at least `25%` of the meaningful query terms to appear in the top retrieved chunk (e.g. at least 1 of 4 content words).
   - Rejects out-of-scope queries that accidentally score near `0.34` on vector search (`0.00` keyword overlap), while keeping long multi-clause handbook questions (`0.25–1.00` overlap) from being falsely rejected.

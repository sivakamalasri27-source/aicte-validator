import csv
from pathlib import Path
import sys

# Ensure project root is importable when running as `python scripts/evaluate_rag.py`
BASE_DIR = Path(__file__).resolve().parents[1]
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from backend.app.config import load_project_env  # noqa: E402

load_project_env()

from backend.app.rag.explain import NOT_FOUND_MESSAGE, explain  # noqa: E402
from backend.app.rag.retriever import HandbookRetriever  # noqa: E402

EVAL_CSV_PATH = BASE_DIR / "data" / "rag" / "eval_questions.csv"
RESULTS_MD_PATH = BASE_DIR / "docs" / "rag_results.md"
RETRIEVERS = ["bm25", "vector", "hybrid"]


def format_pct(hits: int, total: int) -> str:
    if total == 0:
        return "N/A (0/0)"
    return f"{(hits / total) * 100:.2f}% ({hits}/{total})"


def main() -> None:
    if not EVAL_CSV_PATH.is_file():
        raise FileNotFoundError(f"Evaluation questions CSV not found: {EVAL_CSV_PATH}")

    with EVAL_CSV_PATH.open("r", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))

    skipped_count = 0
    page_rows: list[tuple[str, int]] = []
    none_rows: list[str] = []

    for row in rows:
        q = (row.get("question") or "").strip()
        exp = (row.get("expected_page") or "").strip()
        if not exp:
            skipped_count += 1
            continue
        if exp.upper() == "NONE":
            none_rows.append(q)
        else:
            page_rows.append((q, int(exp)))

    retriever_engine = HandbookRetriever()
    index_available = len(retriever_engine.chunks) > 0

    lines = [
        "# RAG Retrieval & Abstention Evaluation Results",
        "",
        f"- **Questions file:** `data/rag/eval_questions.csv` ({len(rows)} total rows)",
        f"- **Indexed chunks available:** {len(retriever_engine.chunks)}",
        f"- **Skipped rows (empty `expected_page`):** {skipped_count}",
        f"- **Page-grounded questions evaluated:** {len(page_rows)}",
        f"- **Out-of-scope (`NONE`) questions evaluated:** {len(none_rows)}",
        "",
    ]

    if not index_available:
        lines.append(
            "> **Note:** No indexed handbook chunks found (`data/rag/chunks.jsonl` is missing or empty). "
            "Place the AICTE handbook PDF in `data/handbook/` and run `POST /rag/reindex` (or `ingest_handbook()`) first."
        )
        lines.append("")

    lines.extend(
        [
            "## Retriever Comparison",
            "",
            "| Retriever | Hit@1 | Hit@3 | Hit@5 | Out-of-Scope `NONE` Accuracy (\"Not found\") |",
            "| --- | --- | --- | --- | --- |",
        ]
    )

    for ret_name in RETRIEVERS:
        h1 = h3 = h5 = 0
        for q, expected_page in page_rows:
            results = retriever_engine.retrieve(q, k=5, retriever=ret_name)
            top_pages = [r["page"] for r in results]
            if expected_page in top_pages[:1]:
                h1 += 1
            if expected_page in top_pages[:3]:
                h3 += 1
            if expected_page in top_pages[:5]:
                h5 += 1

        none_correct = 0
        for q in none_rows:
            ans = explain(
                q,
                k=4,
                mode="extractive",
                retriever=ret_name,
                retriever_instance=retriever_engine,
            )
            if ans["answer"] == NOT_FOUND_MESSAGE:
                none_correct += 1

        total_pages = len(page_rows)
        lines.append(
            f"| `{ret_name}` | {format_pct(h1, total_pages)} | "
            f"{format_pct(h3, total_pages)} | {format_pct(h5, total_pages)} | "
            f"{format_pct(none_correct, len(none_rows))} |"
        )

    report = "\n".join(lines) + "\n"
    RESULTS_MD_PATH.parent.mkdir(parents=True, exist_ok=True)
    RESULTS_MD_PATH.write_text(report, encoding="utf-8")

    print(report)
    print(f"Skipped {skipped_count} row(s) with empty expected_page.")
    print(f"Saved RAG evaluation summary to {RESULTS_MD_PATH}")


if __name__ == "__main__":
    main()

import argparse
from collections import Counter
import csv
from datetime import date
from pathlib import Path
import sys

BASE_DIR = Path(__file__).resolve().parents[1]
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from backend.app.config import DATASET_DIRS, MOCK_AUTHORITY_TRUTH_PATH, load_project_env  # noqa: E402

load_project_env()

from backend.app.verification.mock_authority import MockAuthorityService  # noqa: E402
from backend.app.verification.service import verify_application  # noqa: E402

EVAL_REFERENCE_DATE = date(2026, 12, 10)
STATUS_ORDER = [
    "verified",
    "mismatch_detected",
    "expired",
    "manual_review_required",
    "verification_pending",
    "source_unavailable",
]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Evaluate mock authority verification against mock_authority_registry_truth.csv."
    )
    parser.add_argument(
        "--dataset",
        choices=["clean", "noisy", "holdout"],
        default="clean",
        help="Which dataset to evaluate (clean, noisy, or holdout; default: clean).",
    )
    parser.add_argument(
        "--save-alerts",
        action="store_true",
        help="Persist generated alerts during evaluation (disabled by default).",
    )
    return parser.parse_args()


def format_pct(correct: int, total: int) -> str:
    if total == 0:
        return "N/A (0/0)"
    return f"{(correct / total) * 100:.2f}% ({correct}/{total})"


def main() -> None:
    args = parse_args()
    data_dir = DATASET_DIRS[args.dataset]
    results_md_path = BASE_DIR / "docs" / f"verification_results_{args.dataset}.md"

    if not MOCK_AUTHORITY_TRUTH_PATH.is_file():
        raise FileNotFoundError(
            f"Authority truth CSV not found at {MOCK_AUTHORITY_TRUTH_PATH}. "
            "Run `python scripts/generate_authority_registry.py` first."
        )

    with MOCK_AUTHORITY_TRUTH_PATH.open("r", encoding="utf-8", newline="") as f:
        truth_rows = list(csv.DictReader(f))

    # Disable random outages during accuracy evaluation (outage retry is tested separately)
    service = MockAuthorityService(outage_rate=0.0)

    inst_ids = sorted({row["institution_id"] for row in truth_rows})
    verified_by_inst = {
        inst_id: verify_application(
            institution_id=inst_id,
            dataset_dir=data_dir,
            reference_date=EVAL_REFERENCE_DATE,
            authority_service=service,
            persist_alerts=args.save_alerts,
        )
        for inst_id in inst_ids
    }

    per_status = {s: {"correct": 0, "total": 0} for s in STATUS_ORDER}
    confusion: dict[tuple[str, str], int] = Counter()
    predicted_counts: Counter = Counter()
    mismatches: list[dict] = []

    total_correct = 0
    for row in truth_rows:
        inst_id = row["institution_id"]
        doc_id = row["document_id"]
        expected = row["expected_status"]
        actual = verified_by_inst[inst_id]["documents"][doc_id]["status"]

        per_status.setdefault(expected, {"correct": 0, "total": 0})
        per_status[expected]["total"] += 1
        predicted_counts[actual] += 1
        confusion[(expected, actual)] += 1

        if actual == expected:
            per_status[expected]["correct"] += 1
            total_correct += 1
        else:
            mismatches.append(
                {
                    "institution_id": inst_id,
                    "document_id": doc_id,
                    "expected": expected,
                    "actual": actual,
                    "reason": row.get("reason", ""),
                }
            )

    total_docs = len(truth_rows)
    manual_review_count = predicted_counts["manual_review_required"]
    source_unavailable_count = predicted_counts["source_unavailable"]

    lines = [
        f"# Mock Authority Verification Results ({args.dataset})",
        "",
        f"- **Dataset:** `{args.dataset}` (`{data_dir.name}`)",
        f"- **Reference date:** `{EVAL_REFERENCE_DATE.isoformat()}`",
        "- **Outage rate:** `0.0` (simulated outage retries tested separately)",
        f"- **Documents evaluated:** {total_docs}",
        f"- **Overall status accuracy:** {format_pct(total_correct, total_docs)}",
        f"- **Ended in `manual_review_required`:** {manual_review_count}",
        f"- **Ended in `source_unavailable`:** {source_unavailable_count}",
        "",
        "## Accuracy per Status Type",
        "",
        "| Expected Status | Accuracy |",
        "| --- | --- |",
    ]

    for status in STATUS_ORDER:
        stats = per_status.get(status, {"correct": 0, "total": 0})
        if stats["total"] > 0:
            lines.append(f"| `{status}` | {format_pct(stats['correct'], stats['total'])} |")

    active_statuses = [
        s for s in STATUS_ORDER
        if per_status.get(s, {"total": 0})["total"] > 0 or predicted_counts[s] > 0
    ]

    lines.extend(
        [
            "",
            "## Confusion Matrix (Expected vs Predicted)",
            "",
            "| Expected \\ Predicted | " + " | ".join(f"`{s}`" for s in active_statuses) + " |",
            "| --- | " + " | ".join("---" for _ in active_statuses) + " |",
        ]
    )
    for exp_s in active_statuses:
        row_cells = [str(confusion[(exp_s, pred_s)]) for pred_s in active_statuses]
        lines.append(f"| **`{exp_s}`** | " + " | ".join(row_cells) + " |")

    lines.extend(["", "## Mismatches", ""])
    if not mismatches:
        lines.append("No mismatches found.")
    else:
        lines.append("| Institution ID | Document ID | Expected | Actual | Truth Reason |")
        lines.append("| --- | --- | --- | --- | --- |")
        for m in mismatches:
            lines.append(
                f"| {m['institution_id']} | {m['document_id']} | `{m['expected']}` | "
                f"`{m['actual']}` | {m['reason']} |"
            )

    report = "\n".join(lines) + "\n"
    results_md_path.parent.mkdir(parents=True, exist_ok=True)
    results_md_path.write_text(report, encoding="utf-8")

    print(report)
    print(f"Saved verification results to {results_md_path}")


if __name__ == "__main__":
    main()

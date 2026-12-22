import argparse
import csv
from datetime import date
from pathlib import Path
import sys

# Ensure project root is importable when running as `python scripts/evaluate_validation.py`
BASE_DIR = Path(__file__).resolve().parents[1]
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from backend.app.config import DATASET_DIRS, load_project_env  # noqa: E402

load_project_env()

from backend.app.validation.engine import validate_application  # noqa: E402

EVAL_REFERENCE_DATE = date(2026, 12, 10)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Evaluate validation engine against synthetic ground-truth answers.csv."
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


def safe_div(num: int, den: int) -> float:
    return (num / den) if den else 0.0


def main() -> None:
    args = parse_args()
    data_dir = DATASET_DIRS[args.dataset]
    answers_path = data_dir / "answers.csv"
    results_md_path = BASE_DIR / "docs" / f"validation_results_{args.dataset}.md"

    if not answers_path.is_file():
        raise FileNotFoundError(
            f"Ground truth answers.csv not found at {answers_path}. "
            "Run `python scripts/generate_synthetic_data.py` (and `--seed 7` for holdout) first."
        )

    with answers_path.open("r", encoding="utf-8", newline="") as f:
        truth_rows = list(csv.DictReader(f))

    tp = fp = tn = fn = 0
    manual_review_count = 0
    false_positives: list[dict] = []
    false_negatives: list[dict] = []

    issue_stats = {
        "expired": {"detected": 0, "total": 0},
        "missing": {"detected": 0, "total": 0},
        "land_mismatch": {"detected": 0, "total": 0},
        "name_mismatch": {"detected": 0, "total": 0},
    }

    for row in truth_rows:
        inst_id = row["institution_id"]
        result = validate_application(
            institution_id=inst_id,
            dataset_dir=data_dir,
            reference_date=EVAL_REFERENCE_DATE,
            persist_alerts=args.save_alerts,
        )

        overall_status = result["overall_status"]
        if overall_status == "manual_review_required":
            manual_review_count += 1

        predicted_flagged = overall_status in ("flagged", "manual_review_required")
        expected_flagged = row["expected_status"].strip().lower() == "flagged"

        findings = result["findings"]
        fired_rules = {f["rule_id"] for f in findings}

        if expected_flagged and predicted_flagged:
            tp += 1
        elif not expected_flagged and predicted_flagged:
            fp += 1
            false_positives.append(
                {
                    "institution_id": inst_id,
                    "overall_status": overall_status,
                    "scanned": row.get("scanned", "false"),
                    "findings": findings,
                }
            )
        elif expected_flagged and not predicted_flagged:
            fn += 1
            false_negatives.append(
                {
                    "institution_id": inst_id,
                    "overall_status": overall_status,
                    "expected_row": row,
                    "findings": findings,
                }
            )
        else:
            tn += 1

        # Per-issue-type rule detection
        if row["has_expired_doc"].strip().lower() == "true":
            issue_stats["expired"]["total"] += 1
            if "EXPIRED_DOCUMENT" in fired_rules:
                issue_stats["expired"]["detected"] += 1

        if row["missing_doc_id"].strip() != "":
            issue_stats["missing"]["total"] += 1
            if "MISSING_DOCUMENT" in fired_rules:
                issue_stats["missing"]["detected"] += 1

        if row["land_mismatch"].strip().lower() == "true":
            issue_stats["land_mismatch"]["total"] += 1
            if "LAND_AREA_MISMATCH" in fired_rules:
                issue_stats["land_mismatch"]["detected"] += 1

        if row["name_mismatch"].strip().lower() == "true":
            issue_stats["name_mismatch"]["total"] += 1
            if "NAME_INCONSISTENT" in fired_rules:
                issue_stats["name_mismatch"]["detected"] += 1

    precision = safe_div(tp, tp + fp)
    recall = safe_div(tp, tp + fn)
    f1 = safe_div(2 * precision * recall, precision + recall) if (precision + recall) else 0.0

    lines = [
        f"# Validation Engine Evaluation Results ({args.dataset})",
        "",
        f"- **Dataset:** `{args.dataset}` (`{data_dir.name}`)",
        f"- **Reference date:** `{EVAL_REFERENCE_DATE.isoformat()}`",
        f"- **Applications evaluated:** {len(truth_rows)}",
        f"- **Applications ending in `manual_review_required`:** {manual_review_count}",
        "",
        "## Confusion Matrix (`flagged` vs `clean`)",
        "",
        "| Actual \\ Predicted | Predicted Flagged (`flagged` / `manual_review_required`) | Predicted Clean (`clear`) |",
        "| --- | --- | --- |",
        f"| **Actual Flagged** | TP = {tp} | FN = {fn} |",
        f"| **Actual Clean** | FP = {fp} | TN = {tn} |",
        "",
        "## Metrics",
        "",
        f"- **Precision:** {precision:.4f} ({precision * 100:.2f}%)",
        f"- **Recall:** {recall:.4f} ({recall * 100:.2f}%)",
        f"- **F1 Score:** {f1:.4f} ({f1 * 100:.2f}%)",
        "",
        "## Per-Issue-Type Rule Detection",
        "",
        "| Issue Type | Expected Rule | Detected |",
        "| --- | --- | --- |",
        f"| Expired Fire NOC | `EXPIRED_DOCUMENT` | {issue_stats['expired']['detected']}/{issue_stats['expired']['total']} |",
        f"| Missing Document | `MISSING_DOCUMENT` | {issue_stats['missing']['detected']}/{issue_stats['missing']['total']} |",
        f"| Land Area Mismatch | `LAND_AREA_MISMATCH` | {issue_stats['land_mismatch']['detected']}/{issue_stats['land_mismatch']['total']} |",
        f"| Institution Name Mismatch | `NAME_INCONSISTENT` | {issue_stats['name_mismatch']['detected']}/{issue_stats['name_mismatch']['total']} |",
        "",
        "## False Positives",
        "",
    ]

    if not false_positives:
        lines.append("None.")
    else:
        for item in false_positives:
            lines.append(
                f"- **{item['institution_id']}** (`overall_status={item['overall_status']}`, `scanned={item['scanned']}`):"
            )
            for f in item["findings"]:
                lines.append(
                    f"  - `{f['rule_id']}` ({f['document_id']}.{f['field']}): {f['message']}"
                )

    lines.extend(["", "## False Negatives", ""])
    if not false_negatives:
        lines.append("None.")
    else:
        for item in false_negatives:
            row = item["expected_row"]
            lines.append(
                f"- **{item['institution_id']}** (`overall_status={item['overall_status']}`, "
                f"expected: expired={row['has_expired_doc']}, missing={row['missing_doc_id']}, "
                f"land={row['land_mismatch']}, name={row['name_mismatch']}):"
            )
            if not item["findings"]:
                lines.append("  - No findings produced.")
            else:
                for f in item["findings"]:
                    lines.append(f"  - `{f['rule_id']}`: {f['message']}")

    report = "\n".join(lines) + "\n"
    results_md_path.parent.mkdir(parents=True, exist_ok=True)
    results_md_path.write_text(report, encoding="utf-8")

    print(report)
    print(f"Saved validation results to {results_md_path}")


if __name__ == "__main__":
    main()

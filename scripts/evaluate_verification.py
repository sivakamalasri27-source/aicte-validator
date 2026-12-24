import argparse
from collections import Counter
import csv
from datetime import date
from pathlib import Path
import sys

BASE_DIR = Path(__file__).resolve().parents[1]
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from backend.app.config import (  # noqa: E402
    DATASET_DIRS,
    MOCK_AUTHORITY_TRUTH_PATH,
    OCR_CONFIDENCE_THRESHOLD,
    load_project_env,
)

load_project_env()

from backend.app.core.pipeline import extract_application  # noqa: E402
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


def _format_compared_fields(compared_fields: dict) -> str:
    """Format compared_fields dict into a compact human-readable summary."""
    if not compared_fields:
        return "none"
    parts = []
    for field_name, vals in compared_fields.items():
        ext = vals.get("extracted")
        auth = vals.get("authority")
        parts.append(f"{field_name}: extracted={ext!r}, authority={auth!r}")
    return "; ".join(parts)


def compute_safety_metrics(
    truth_rows: list[dict],
    verified_by_inst: dict[str, dict],
    extracted_by_inst: dict[str, dict],
    ocr_confidence_threshold: float = OCR_CONFIDENCE_THRESHOLD,
) -> dict:
    """Compute silent passes and false alarms with OCR vs digital breakdown."""
    problem_total = 0
    good_total = 0
    silent_passes: list[dict] = []
    false_alarm_by_status: Counter = Counter()
    false_alarms_ocr_low_conf = 0
    false_alarms_ocr_ok_conf = 0
    false_alarms_digital = 0

    for row in truth_rows:
        inst_id = row["institution_id"]
        doc_id = row["document_id"]
        expected = row["expected_status"]
        doc_ver = verified_by_inst[inst_id]["documents"][doc_id]
        actual = doc_ver["status"]

        if expected != "verified":
            problem_total += 1
            if actual == "verified":
                silent_passes.append(
                    {
                        "institution_id": inst_id,
                        "document_id": doc_id,
                        "expected": expected,
                        "compared_fields": doc_ver.get("compared_fields") or {},
                    }
                )
        else:
            good_total += 1
            if actual != "verified":
                false_alarm_by_status[actual] += 1
                doc_ext = (extracted_by_inst.get(inst_id, {}).get("documents", {}) or {}).get(doc_id, {})
                ocr_method = doc_ext.get("ocr_method")
                ocr_conf = doc_ext.get("ocr_confidence")
                if ocr_method in ("ocr", "mixed"):
                    if ocr_conf is not None and ocr_conf < ocr_confidence_threshold:
                        false_alarms_ocr_low_conf += 1
                    else:
                        false_alarms_ocr_ok_conf += 1
                else:
                    false_alarms_digital += 1

    false_alarm_total = sum(false_alarm_by_status.values())
    return {
        "problem_total": problem_total,
        "silent_passes": silent_passes,
        "good_total": good_total,
        "false_alarm_total": false_alarm_total,
        "false_alarm_by_status": dict(false_alarm_by_status),
        "false_alarms_ocr_low_conf": false_alarms_ocr_low_conf,
        "false_alarms_ocr_ok_conf": false_alarms_ocr_ok_conf,
        "false_alarms_digital": false_alarms_digital,
        "ocr_confidence_threshold": ocr_confidence_threshold,
    }


def format_safety_view_lines(safety: dict) -> list[str]:
    """Render the Safety view markdown section lines."""
    silent_passes = safety["silent_passes"]
    problem_total = safety["problem_total"]
    false_alarm_total = safety["false_alarm_total"]
    good_total = safety["good_total"]
    pct = (false_alarm_total / good_total * 100.0) if good_total else 0.0

    lines = [
        "",
        "## Safety view",
        "",
        f"- **Silent pass count:** {len(silent_passes)} / {problem_total} problem documents",
    ]
    if not silent_passes:
        lines.append("- **Silent passes:** none")
    else:
        lines.append("- **Silent passes:**")
        for sp in silent_passes:
            compared_str = _format_compared_fields(sp["compared_fields"])
            lines.append(
                f"  - `{sp['institution_id']}` / `{sp['document_id']}` "
                f"(expected `{sp['expected']}`): {compared_str}"
            )

    lines.append(
        f"- **False alarm count:** {false_alarm_total} / {good_total} good documents ({pct:.2f}%)"
    )

    by_status = safety["false_alarm_by_status"]
    if by_status:
        status_parts = [
            f"`{s}`: {by_status[s]}"
            for s in STATUS_ORDER
            if by_status.get(s, 0) > 0
        ]
        for s in sorted(k for k in by_status if k not in STATUS_ORDER and by_status[k] > 0):
            status_parts.append(f"`{s}`: {by_status[s]}")
        lines.append("- **False alarms by predicted status:** " + ", ".join(status_parts))
    else:
        lines.append("- **False alarms by predicted status:** none")

    thresh = safety["ocr_confidence_threshold"]
    lines.append(
        f"- **False alarms from OCR below threshold (< {thresh:.0f}):** {safety['false_alarms_ocr_low_conf']}"
    )
    lines.append(f"- **False alarms from digital PDFs:** {safety['false_alarms_digital']}")
    if safety["false_alarms_ocr_ok_conf"] > 0:
        lines.append(
            f"- **False alarms from OCR at/above threshold (>= {thresh:.0f}):** {safety['false_alarms_ocr_ok_conf']}"
        )
    return lines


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
    extracted_by_inst = {
        inst_id: extract_application(data_dir / inst_id)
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

    safety = compute_safety_metrics(
        truth_rows=truth_rows,
        verified_by_inst=verified_by_inst,
        extracted_by_inst=extracted_by_inst,
        ocr_confidence_threshold=OCR_CONFIDENCE_THRESHOLD,
    )
    lines.extend(format_safety_view_lines(safety))

    report = "\n".join(lines) + "\n"
    results_md_path.parent.mkdir(parents=True, exist_ok=True)
    results_md_path.write_text(report, encoding="utf-8")

    print(report)
    print(f"Saved verification results to {results_md_path}")


if __name__ == "__main__":
    main()

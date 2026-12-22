import argparse
import csv
from pathlib import Path
import sys

# Ensure project root is importable when running as `python scripts/evaluate_extraction.py`
BASE_DIR = Path(__file__).resolve().parents[1]
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from backend.app.config import load_project_env  # noqa: E402

load_project_env()

from backend.app.core.pipeline import extract_application  # noqa: E402

DATASETS = {
    "clean": {
        "data_dir": BASE_DIR / "data" / "synthetic_apps",
        "results_md": BASE_DIR / "docs" / "extraction_results_clean.md",
    },
    "noisy": {
        "data_dir": BASE_DIR / "data" / "synthetic_apps_noisy",
        "results_md": BASE_DIR / "docs" / "extraction_results_noisy.md",
    },
    "holdout": {
        "data_dir": BASE_DIR / "data" / "synthetic_apps_noisy_holdout",
        "results_md": BASE_DIR / "docs" / "extraction_results_holdout.md",
    },
}

EVALUATED_FIELDS = [
    "institution_name",
    "document_date",
    "land_area_acres",
    "valid_until",
]


def values_match(field: str, expected_raw: str, got_val) -> bool:
    """Compare an expected CSV value against an extracted field value."""
    if field == "land_area_acres":
        if got_val is None:
            return False
        return abs(float(got_val) - float(expected_raw)) < 1e-6
    return str(got_val or "") == expected_raw


def format_pct(correct: int, total: int) -> str:
    """Format accuracy percentage cleanly."""
    if total == 0:
        return "N/A (0/0)"
    return f"{(correct / total) * 100:.2f}% ({correct}/{total})"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Evaluate field extraction accuracy on synthetic datasets."
    )
    parser.add_argument(
        "--dataset",
        choices=["clean", "noisy", "holdout"],
        default="clean",
        help="Which dataset to evaluate (clean, noisy, or holdout; default: clean).",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Optional output markdown path override.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    cfg = DATASETS[args.dataset]
    data_dir: Path = cfg["data_dir"]
    truth_csv_path = data_dir / "extraction_truth.csv"
    results_md_path: Path = args.output if args.output else cfg["results_md"]

    if not truth_csv_path.is_file():
        raise FileNotFoundError(
            f"Ground truth file not found at {truth_csv_path}. "
            "Run `python scripts/generate_synthetic_data.py` first."
        )

    with truth_csv_path.open("r", encoding="utf-8", newline="") as f:
        truth_rows = list(csv.DictReader(f))

    # Group ground-truth rows by institution_id
    institution_ids = sorted({row["institution_id"] for row in truth_rows})
    extracted_by_inst = {}
    for inst_id in institution_ids:
        extracted_by_inst[inst_id] = extract_application(data_dir / inst_id)

    field_stats = {field: {"correct": 0, "total": 0} for field in EVALUATED_FIELDS}
    mode_stats = {
        "digital": {"correct": 0, "total": 0},
        "scanned": {"correct": 0, "total": 0},
    }
    ref_stats = {
        "overall": {"correct": 0, "total": 0},
        "digital": {"correct": 0, "total": 0},
        "scanned": {"correct": 0, "total": 0},
    }
    mismatches: list[dict] = []
    ref_mismatches: list[dict] = []

    for row in truth_rows:
        inst_id = row["institution_id"]
        doc_id = row["document_id"]
        mode = "scanned" if row["scanned"].lower() == "true" else "digital"

        doc_result = extracted_by_inst[inst_id]["documents"].get(doc_id, {})
        fields = doc_result.get("fields", {})

        # Evaluate reference_number separately so existing field totals stay directly comparable
        expected_ref = row.get("reference_number", "")
        if expected_ref != "":
            got_ref = fields.get("reference_number")
            ref_stats["overall"]["total"] += 1
            ref_stats[mode]["total"] += 1
            if str(got_ref or "") == expected_ref:
                ref_stats["overall"]["correct"] += 1
                ref_stats[mode]["correct"] += 1
            else:
                ref_mismatches.append(
                    {
                        "institution_id": inst_id,
                        "document_id": doc_id,
                        "field": "reference_number",
                        "expected": expected_ref,
                        "got": got_ref,
                    }
                )

        for field in EVALUATED_FIELDS:
            expected_raw = row[field]
            # Only evaluate land_area_acres / valid_until on documents where they apply
            if expected_raw == "":
                continue

            got_val = fields.get(field)
            is_match = values_match(field, expected_raw, got_val)

            field_stats[field]["total"] += 1
            mode_stats[mode]["total"] += 1

            if is_match:
                field_stats[field]["correct"] += 1
                mode_stats[mode]["correct"] += 1
            else:
                mismatches.append(
                    {
                        "institution_id": inst_id,
                        "document_id": doc_id,
                        "field": field,
                        "expected": expected_raw,
                        "got": got_val,
                    }
                )

    total_correct = sum(s["correct"] for s in field_stats.values())
    total_checks = sum(s["total"] for s in field_stats.values())

    # Build report lines for both stdout and docs/extraction_results_<dataset>.md
    lines = [
        f"# Field Extraction Evaluation Results ({args.dataset})",
        "",
        f"- **Dataset:** `{args.dataset}` (`{data_dir.name}`)",
        f"- **Institutions evaluated:** {len(institution_ids)}",
        f"- **Documents evaluated:** {len(truth_rows)}",
        f"- **Overall field accuracy:** {format_pct(total_correct, total_checks)}",
        "",
        "## Per-Field Accuracy",
        "",
        "| Field | Accuracy |",
        "| --- | --- |",
    ]
    for field in EVALUATED_FIELDS:
        s = field_stats[field]
        lines.append(f"| `{field}` | {format_pct(s['correct'], s['total'])} |")

    lines.extend(
        [
            "",
            "## Digital vs Scanned PDFs",
            "",
            "| PDF Type | Accuracy |",
            "| --- | --- |",
            f"| Digital PDFs | {format_pct(mode_stats['digital']['correct'], mode_stats['digital']['total'])} |",
            f"| Scanned PDFs | {format_pct(mode_stats['scanned']['correct'], mode_stats['scanned']['total'])} |",
            "",
            "## Mismatches",
            "",
        ]
    )

    if not mismatches:
        lines.append("No mismatches found.")
    else:
        lines.append("| Institution ID | Document ID | Field | Expected | Got |")
        lines.append("| --- | --- | --- | --- | --- |")
        for m in mismatches:
            lines.append(
                f"| {m['institution_id']} | {m['document_id']} | {m['field']} | "
                f"{m['expected']} | {m['got']} |"
            )

    if ref_stats["overall"]["total"] > 0:
        lines.extend(
            [
                "",
                "## Reference Number Accuracy (Reported Separately)",
                "",
                f"- **Overall `reference_number`:** {format_pct(ref_stats['overall']['correct'], ref_stats['overall']['total'])}",
                f"- **Digital PDFs:** {format_pct(ref_stats['digital']['correct'], ref_stats['digital']['total'])}",
                f"- **Scanned PDFs:** {format_pct(ref_stats['scanned']['correct'], ref_stats['scanned']['total'])}",
            ]
        )
        if ref_mismatches:
            lines.extend(
                [
                    "",
                    "| Institution ID | Document ID | Expected | Got |",
                    "| --- | --- | --- | --- |",
                ]
            )
            for m in ref_mismatches:
                lines.append(
                    f"| {m['institution_id']} | {m['document_id']} | {m['expected']} | {m['got']} |"
                )

    report = "\n".join(lines) + "\n"
    results_md_path.parent.mkdir(parents=True, exist_ok=True)
    results_md_path.write_text(report, encoding="utf-8")

    print(report)
    print(f"Saved evaluation summary to {results_md_path}")


if __name__ == "__main__":
    main()

import csv
from datetime import date, timedelta
import json
from pathlib import Path
import random
import sys

BASE_DIR = Path(__file__).resolve().parents[1]
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from backend.app.config import (  # noqa: E402
    MOCK_AUTHORITY_REGISTRY_PATH,
    MOCK_AUTHORITY_TRUTH_PATH,
    MOCK_RECORDS_PATH,
)

ANSWERS_CSV_PATH = BASE_DIR / "data" / "synthetic_apps" / "answers.csv"
EXTRACTION_TRUTH_PATH = BASE_DIR / "data" / "synthetic_apps" / "extraction_truth.csv"
RANDOM_SEED = 42


def main() -> None:
    if not EXTRACTION_TRUTH_PATH.is_file() or not ANSWERS_CSV_PATH.is_file():
        raise FileNotFoundError(
            "Clean synthetic dataset truth files not found. Run `python scripts/generate_synthetic_data.py` first."
        )

    rng = random.Random(RANDOM_SEED)
    mock_records = {
        rec["institution_id"]: rec
        for rec in json.loads(MOCK_RECORDS_PATH.read_text(encoding="utf-8"))
    }
    answers = {
        row["institution_id"]: row
        for row in csv.DictReader(ANSWERS_CSV_PATH.open("r", encoding="utf-8", newline=""))
    }
    extraction_rows = list(
        csv.DictReader(EXTRACTION_TRUTH_PATH.open("r", encoding="utf-8", newline=""))
    )

    # Pick digital clean institutions so verification problems don't overlap with Task 5 issues
    clean_digital_ids = sorted(
        inst_id
        for inst_id, row in answers.items()
        if row["expected_status"] == "clean" and row["scanned"].lower() == "false"
    )
    rng.shuffle(clean_digital_ids)

    # 3 valid_until mismatches (fire_safety_noc), 2 revoked, 2 absent from registry
    valid_until_mismatch_targets = {(inst_id, "fire_safety_noc") for inst_id in clean_digital_ids[0:3]}
    revoked_targets = {
        (clean_digital_ids[3], "land_document"),
        (clean_digital_ids[4], "affidavit"),
    }
    absent_targets = {
        (clean_digital_ids[5], "building_completion_certificate"),
        (clean_digital_ids[6], "fire_safety_noc"),
    }

    registry_entries: list[dict] = []
    truth_rows: list[list[str]] = []

    for row in extraction_rows:
        inst_id = row["institution_id"]
        doc_id = row["document_id"]
        ref_no = row["reference_number"]
        mock_rec = mock_records[inst_id]
        key = (inst_id, doc_id)

        # Case 1: Omitted from mock authority registry
        if key in absent_targets:
            truth_rows.append(
                [inst_id, doc_id, "manual_review_required", "reference_not_in_registry"]
            )
            continue

        valid_until = row["valid_until"] or None
        status = "active"

        # Case 2: Valid-until date in registry differs from PDF
        if key in valid_until_mismatch_targets and valid_until:
            orig_date = date.fromisoformat(valid_until)
            valid_until = (orig_date + timedelta(days=180)).isoformat()
            expected_status = "mismatch_detected"
            reason = "registry_valid_until_mismatch"
        # Case 3: Revoked entry in registry
        elif key in revoked_targets:
            status = "revoked"
            expected_status = "mismatch_detected"
            reason = "registry_status_revoked"
        # Task 5 expired fire NOC (registry matches PDF, date is before 2026-12-10)
        elif answers[inst_id]["has_expired_doc"].lower() == "true" and doc_id == "fire_safety_noc":
            expected_status = "expired"
            reason = "expired_valid_until"
        # Task 5 misspelled institution name in PDF vs clean mock record
        elif row["institution_name"] != mock_rec["name"]:
            expected_status = "mismatch_detected"
            reason = "pdf_name_mismatch"
        else:
            expected_status = "verified"
            reason = "all_fields_match"

        registry_entries.append(
            {
                "reference_number": ref_no,
                "document_type": doc_id,
                "institution_id": inst_id,
                "issued_to_name": mock_rec["name"],
                "issue_date": row["document_date"],
                "valid_until": valid_until,
                "status": status,
            }
        )
        truth_rows.append([inst_id, doc_id, expected_status, reason])

    MOCK_AUTHORITY_REGISTRY_PATH.write_text(
        json.dumps(registry_entries, indent=2),
        encoding="utf-8",
    )

    with MOCK_AUTHORITY_TRUTH_PATH.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["institution_id", "document_id", "expected_status", "reason"])
        writer.writerows(truth_rows)

    print(
        f"Wrote {len(registry_entries)} registry records to {MOCK_AUTHORITY_REGISTRY_PATH} "
        f"and {len(truth_rows)} ground-truth rows to {MOCK_AUTHORITY_TRUTH_PATH}."
    )


if __name__ == "__main__":
    main()

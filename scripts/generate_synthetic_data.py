import csv
from datetime import date, timedelta
import json
from pathlib import Path
import random
import shutil

import pymupdf

# Project paths
BASE_DIR = Path(__file__).resolve().parents[1]
RECORDS_PATH = BASE_DIR / "data" / "mock_aicte_records.json"
OUTPUT_DIR = BASE_DIR / "data" / "synthetic_apps"
ANSWERS_CSV_PATH = OUTPUT_DIR / "answers.csv"

# Fixed seed and reference date for reproducible synthetic data
RANDOM_SEED = 42
REFERENCE_DATE = date(2026, 12, 9)

# Mapping from checklist document IDs to PDF filenames
DOC_FILENAMES = {
    "affidavit": "affidavit.pdf",
    "land_document": "land_document.pdf",
    "building_completion_certificate": "building_cert.pdf",
    "fire_safety_noc": "fire_noc.pdf",
}


def format_date(d: date) -> str:
    """Format a date as DD/MM/YYYY."""
    return d.strftime("%d/%m/%Y")


def introduce_name_typo(name: str) -> str:
    """Create a slight, realistic spelling difference in an institution name."""
    replacements = [
        ("Institute", "Institue"),
        ("Technology", "Technolgy"),
        ("Engineering", "Enginering"),
        ("College", "Colege"),
        ("Academy", "Acadamy"),
    ]
    for old, new in replacements:
        if old in name:
            return name.replace(old, new, 1)
    # Fallback: swap two adjacent letters in the middle of the string
    if len(name) > 5:
        return name[:3] + name[4] + name[3] + name[5:]
    return name + "s"


def create_pdf(lines: list[str], output_path: Path, scanned: bool = False) -> None:
    """Write labelled text lines to a PDF, optionally converting it to an image-only PDF."""
    doc = pymupdf.open()
    page = doc.new_page()

    # Draw clean, well-spaced text lines so both digital extraction and OCR read accurately
    y = 72
    for idx, line in enumerate(lines):
        fontsize = 14 if idx == 0 else 11
        page.insert_text((60, y), line, fontsize=fontsize, fontname="helv")
        y += 28 if idx == 0 else 22

    if not scanned:
        doc.save(output_path)
        doc.close()
        return

    # Render the text page to a 200 DPI image and rebuild a new PDF with no text layer
    pix = page.get_pixmap(dpi=200, alpha=False)
    rect = page.rect
    doc.close()

    img_doc = pymupdf.open()
    img_page = img_doc.new_page(width=rect.width, height=rect.height)
    img_page.insert_image(img_page.rect, pixmap=pix)
    img_doc.save(output_path)
    img_doc.close()


def assign_problems(records: list[dict], rng: random.Random) -> dict[str, dict]:
    """Deterministically assign non-overlapping problem types and scanned status."""
    ids = [rec["institution_id"] for rec in records]
    rng.shuffle(ids)

    # Split into exact counts: 3 expired, 3 missing, 2 land mismatch, 2 name mismatch, 10 clean
    expired_ids = set(ids[0:3])
    missing_ids = set(ids[3:6])
    land_mismatch_ids = set(ids[6:8])
    name_mismatch_ids = set(ids[8:10])
    clean_ids = ids[10:20]
    scanned_ids = set(clean_ids[0:2])

    doc_ids = list(DOC_FILENAMES.keys())
    assignments: dict[str, dict] = {}

    for rec in records:
        inst_id = rec["institution_id"]
        if inst_id in expired_ids:
            assignments[inst_id] = {
                "has_expired_doc": True,
                "missing_doc_id": "",
                "land_mismatch": False,
                "name_mismatch": False,
                "name_mismatch_doc": "",
                "scanned": False,
                "expected_status": "flagged",
            }
        elif inst_id in missing_ids:
            # Pick one of the 4 required documents to omit
            omitted_doc = rng.choice(doc_ids)
            assignments[inst_id] = {
                "has_expired_doc": False,
                "missing_doc_id": omitted_doc,
                "land_mismatch": False,
                "name_mismatch": False,
                "name_mismatch_doc": "",
                "scanned": False,
                "expected_status": "flagged",
            }
        elif inst_id in land_mismatch_ids:
            assignments[inst_id] = {
                "has_expired_doc": False,
                "missing_doc_id": "",
                "land_mismatch": True,
                "name_mismatch": False,
                "name_mismatch_doc": "",
                "scanned": False,
                "expected_status": "flagged",
            }
        elif inst_id in name_mismatch_ids:
            # Pick one document in which to misspell the institution name
            target_doc = rng.choice(doc_ids)
            assignments[inst_id] = {
                "has_expired_doc": False,
                "missing_doc_id": "",
                "land_mismatch": False,
                "name_mismatch": True,
                "name_mismatch_doc": target_doc,
                "scanned": False,
                "expected_status": "flagged",
            }
        else:
            assignments[inst_id] = {
                "has_expired_doc": False,
                "missing_doc_id": "",
                "land_mismatch": False,
                "name_mismatch": False,
                "name_mismatch_doc": "",
                "scanned": inst_id in scanned_ids,
                "expected_status": "clean",
            }

    return assignments


def build_document_lines(
    doc_id: str,
    record: dict,
    plan: dict,
    rng: random.Random,
) -> list[str]:
    """Generate realistic labelled text lines for a specific document."""
    inst_id = record["institution_id"]
    inst_name = record["name"]
    if plan["name_mismatch"] and plan["name_mismatch_doc"] == doc_id:
        inst_name = introduce_name_typo(inst_name)

    # Pick a recent document date prior to REFERENCE_DATE
    doc_date = REFERENCE_DATE - timedelta(days=rng.randint(15, 240))

    if doc_id == "affidavit":
        return [
            "AFFIDAVIT FOR EXTENSION OF APPROVAL (EoA)",
            f"Institution Name: {inst_name}",
            f"Institution ID: {inst_id}",
            f"Document Date: {format_date(doc_date)}",
            f"Approved Intake: {record['approved_intake']}",
            f"Previous EoA Year: {record['previous_eoa_year']}",
            "Signatory: Authorized Signatory (Synthetic Record)",
            "Declaration: Submitted for synthetic AICTE validation testing only.",
        ]

    if doc_id == "land_document":
        land_area = record["land_area_acres"]
        if plan["land_mismatch"]:
            # Alter land area so it clearly differs from mock_aicte_records.json
            delta = rng.choice([-1.4, -1.1, 1.5, 1.8])
            land_area = round(max(0.8, land_area + delta), 1)
            if land_area == record["land_area_acres"]:
                land_area = round(land_area + 1.2, 1)

        return [
            "LAND OWNERSHIP AND AREA CERTIFICATE",
            f"Institution Name: {inst_name}",
            f"Institution ID: {inst_id}",
            f"Document Date: {format_date(doc_date)}",
            f"Land Area: {land_area} acres",
            "Land Classification: Educational Campus Use (Synthetic Record)",
        ]

    if doc_id == "building_completion_certificate":
        built_up_sqm = record["approved_intake"] * rng.randint(14, 20)
        return [
            "BUILDING COMPLETION CERTIFICATE",
            f"Institution Name: {inst_name}",
            f"Institution ID: {inst_id}",
            f"Document Date: {format_date(doc_date)}",
            f"Built-up Area: {built_up_sqm} sqm",
            "Issuing Authority: District Town Planning Office (Synthetic)",
        ]

    # fire_safety_noc
    if plan["has_expired_doc"]:
        # Valid-until date strictly in the past relative to 09/12/2026
        valid_until = REFERENCE_DATE - timedelta(days=rng.randint(30, 300))
    else:
        # Valid-until date strictly in the future relative to 09/12/2026
        valid_until = REFERENCE_DATE + timedelta(days=rng.randint(90, 540))

    return [
        "FIRE SAFETY NO OBJECTION CERTIFICATE (NOC)",
        f"Institution Name: {inst_name}",
        f"Institution ID: {inst_id}",
        f"Document Date: {format_date(doc_date)}",
        f"Valid Until: {format_date(valid_until)}",
        "Issuing Authority: State Fire & Emergency Services (Synthetic)",
    ]


def main() -> None:
    rng = random.Random(RANDOM_SEED)
    records = json.loads(RECORDS_PATH.read_text(encoding="utf-8"))
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    # Remove previously generated SYN-* directories for clean reproducibility
    for existing in OUTPUT_DIR.glob("SYN-*"):
        if existing.is_dir():
            shutil.rmtree(existing)

    assignments = assign_problems(records, rng)
    csv_rows: list[list[str]] = []
    pdf_count = 0

    for rec in records:
        inst_id = rec["institution_id"]
        plan = assignments[inst_id]
        app_dir = OUTPUT_DIR / inst_id
        app_dir.mkdir(parents=True, exist_ok=True)

        for doc_id, filename in DOC_FILENAMES.items():
            # Skip creating the omitted document for missing-doc applications
            if plan["missing_doc_id"] == doc_id:
                continue

            lines = build_document_lines(doc_id, rec, plan, rng)
            create_pdf(lines, app_dir / filename, scanned=plan["scanned"])
            pdf_count += 1

        csv_rows.append(
            [
                inst_id,
                str(plan["has_expired_doc"]).lower(),
                plan["missing_doc_id"],
                str(plan["land_mismatch"]).lower(),
                str(plan["name_mismatch"]).lower(),
                plan["expected_status"],
                str(plan["scanned"]).lower(),
            ]
        )

    with ANSWERS_CSV_PATH.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(
            [
                "institution_id",
                "has_expired_doc",
                "missing_doc_id",
                "land_mismatch",
                "name_mismatch",
                "expected_status",
                "scanned",
            ]
        )
        writer.writerows(csv_rows)

    print(
        f"Generated {pdf_count} PDFs across {len(records)} institutions "
        f"and wrote ground truth to {ANSWERS_CSV_PATH}"
    )


if __name__ == "__main__":
    main()

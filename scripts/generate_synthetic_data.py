import argparse
import csv
from datetime import date, timedelta
import io
import json
import os
from pathlib import Path
import random

from PIL import Image, ImageFilter
import pymupdf

# Project paths (respect optional DATA_DIR env var for Docker volume persistence)
BASE_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = Path(os.environ.get("DATA_DIR", BASE_DIR / "data")).resolve()
RECORDS_PATH = DATA_DIR / "mock_aicte_records.json"
OUTPUT_DIR = DATA_DIR / "synthetic_apps"
NOISY_OUTPUT_DIR = DATA_DIR / "synthetic_apps_noisy"
HOLDOUT_OUTPUT_DIR = DATA_DIR / "synthetic_apps_noisy_holdout"
ANSWERS_CSV_PATH = OUTPUT_DIR / "answers.csv"
EXTRACTION_TRUTH_CSV_PATH = OUTPUT_DIR / "extraction_truth.csv"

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

# Deterministic 3-letter prefix per document type for synthetic reference numbers
DOC_REF_PREFIX = {
    "affidavit": "AFF",
    "land_document": "LND",
    "building_completion_certificate": "BLD",
    "fire_safety_noc": "FIR",
}

EXTRACTION_TRUTH_HEADER = [
    "institution_id",
    "document_id",
    "institution_name",
    "document_date",
    "land_area_acres",
    "valid_until",
    "reference_number",
    "scanned",
]


def format_date(d: date) -> str:
    """Format a date as DD/MM/YYYY."""
    return d.strftime("%d/%m/%Y")


def format_long_date(d: date) -> str:
    """Format a date with written month name (e.g., 15 March 2027)."""
    return f"{d.day} {d.strftime('%B %Y')}"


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


def _apply_scan_degradation(
    pix: pymupdf.Pixmap,
    rng: random.Random,
) -> bytes:
    """Apply slight rotation, Gaussian blur, and speckle noise to a rendered page."""
    img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)

    # Slight rotation up to +/- 2 degrees
    angle = rng.uniform(-2.0, 2.0)
    img = img.rotate(
        angle,
        resample=Image.BICUBIC,
        expand=False,
        fillcolor=(255, 255, 255),
    )

    # Light Gaussian blur to simulate optics/compression softness
    img = img.filter(ImageFilter.GaussianBlur(radius=rng.uniform(0.5, 0.9)))

    # Random salt-and-pepper speckle noise across ~0.8% of pixels
    pixels = img.load()
    width, height = img.size
    num_speckles = int(width * height * 0.008)
    for _ in range(num_speckles):
        x = rng.randrange(width)
        y = rng.randrange(height)
        shade = 0 if rng.random() < 0.7 else 255
        pixels[x, y] = (shade, shade, shade)

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def create_noisy_pdf(
    doc_id: str,
    title: str,
    field_pairs: list[tuple[str, str]],
    extra_lines: list[str],
    output_path: Path,
    scanned: bool,
    use_variant_layout: bool,
    rng: random.Random,
) -> None:
    """Create a noisy PDF with optional layout variation, clutter, and scan degradation."""
    doc = pymupdf.open()
    page = doc.new_page()
    rect = page.rect

    # Add header clutter
    page.insert_text(
        (50, 32),
        "AICTE EVALUATION COPY - SYNTHETIC TEST DOCUMENT (INTERNAL)",
        fontsize=8,
        fontname="helv",
    )
    page.draw_line((50, 40), (rect.width - 50, 40), width=0.5)

    # Add a fake stamp box in the upper right
    stamp_rect = pymupdf.Rect(rect.width - 185, 48, rect.width - 50, 82)
    page.draw_rect(stamp_rect, width=1.0)
    page.insert_text((rect.width - 178, 69), "CERTIFIED TRUE COPY", fontsize=9, fontname="helv")

    # Document title
    page.insert_text((55, 95), title, fontsize=13, fontname="helv")

    y = 130
    if use_variant_layout:
        # Two-column table layout without colons between field label and value
        col_x1 = 55
        col_x2 = 250
        row_height = 24
        table_top = y - 16
        for label, value in field_pairs:
            page.draw_rect(
                pymupdf.Rect(col_x1 - 5, y - 15, rect.width - 55, y + row_height - 15),
                width=0.5,
            )
            page.draw_line((col_x2 - 8, y - 15), (col_x2 - 8, y + row_height - 15), width=0.5)
            page.insert_text((col_x1, y), label, fontsize=10, fontname="helv")
            page.insert_text((col_x2, y), value, fontsize=10, fontname="helv")
            y += row_height
        y += 14
    else:
        for label, value in field_pairs:
            page.insert_text((60, y), f"{label}: {value}", fontsize=11, fontname="helv")
            y += 22
        y += 8

    for line in extra_lines:
        page.insert_text((60, y), line, fontsize=10, fontname="helv")
        y += 18

    # Add footer clutter and page number
    page.draw_line((50, rect.height - 52), (rect.width - 50, rect.height - 52), width=0.5)
    page.insert_text(
        (50, rect.height - 36),
        f"Generated Synthetic Record ({doc_id}) | Do Not Distribute",
        fontsize=8,
        fontname="helv",
    )
    page.insert_text(
        (rect.width - 105, rect.height - 36),
        "Page 1 of 1",
        fontsize=8,
        fontname="helv",
    )

    if not scanned:
        doc.save(output_path)
        doc.close()
        return

    # Render at lower DPI (100-150) and apply rotation, blur, and speckle noise
    dpi = rng.randint(100, 150)
    pix = page.get_pixmap(dpi=dpi, alpha=False)
    doc.close()

    degraded_png = _apply_scan_degradation(pix, rng)
    img_doc = pymupdf.open()
    img_page = img_doc.new_page(width=rect.width, height=rect.height)
    img_page.insert_image(img_page.rect, stream=degraded_png)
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
) -> tuple[list[str], dict]:
    """Generate realistic labelled text lines and exact ground-truth values for a document."""
    inst_id = record["institution_id"]
    inst_name = record["name"]
    if plan["name_mismatch"] and plan["name_mismatch_doc"] == doc_id:
        inst_name = introduce_name_typo(inst_name)

    # Pick a recent document date prior to REFERENCE_DATE
    doc_date = REFERENCE_DATE - timedelta(days=rng.randint(15, 240))
    ref_no = f"{DOC_REF_PREFIX[doc_id]}-{doc_date.year}-{inst_id.split('-')[1]}"
    truth = {
        "institution_id": inst_id,
        "document_id": doc_id,
        "institution_name": inst_name,
        "document_date": doc_date.isoformat(),
        "land_area_acres": "",
        "valid_until": "",
        "reference_number": ref_no,
        "scanned": str(plan["scanned"]).lower(),
        "approved_intake": record["approved_intake"],
        "previous_eoa_year": record["previous_eoa_year"],
        "built_up_sqm": None,
    }

    if doc_id == "affidavit":
        lines = [
            "AFFIDAVIT FOR EXTENSION OF APPROVAL (EoA)",
            f"Institution Name: {inst_name}",
            f"Institution ID: {inst_id}",
            f"Document Date: {format_date(doc_date)}",
            f"Reference No: {ref_no}",
            f"Approved Intake: {record['approved_intake']}",
            f"Previous EoA Year: {record['previous_eoa_year']}",
            "Signatory: Authorized Signatory (Synthetic Record)",
            "Declaration: Submitted for synthetic AICTE validation testing only.",
        ]
        return lines, truth

    if doc_id == "land_document":
        land_area = record["land_area_acres"]
        if plan["land_mismatch"]:
            # Alter land area so it clearly differs from mock_aicte_records.json
            delta = rng.choice([-1.4, -1.1, 1.5, 1.8])
            land_area = round(max(0.8, land_area + delta), 1)
            if land_area == record["land_area_acres"]:
                land_area = round(land_area + 1.2, 1)

        truth["land_area_acres"] = str(land_area)
        lines = [
            "LAND OWNERSHIP AND AREA CERTIFICATE",
            f"Institution Name: {inst_name}",
            f"Institution ID: {inst_id}",
            f"Document Date: {format_date(doc_date)}",
            f"Reference No: {ref_no}",
            f"Land Area: {land_area} acres",
            "Land Classification: Educational Campus Use (Synthetic Record)",
        ]
        return lines, truth

    if doc_id == "building_completion_certificate":
        built_up_sqm = record["approved_intake"] * rng.randint(14, 20)
        truth["built_up_sqm"] = built_up_sqm
        lines = [
            "BUILDING COMPLETION CERTIFICATE",
            f"Institution Name: {inst_name}",
            f"Institution ID: {inst_id}",
            f"Document Date: {format_date(doc_date)}",
            f"Reference No: {ref_no}",
            f"Built-up Area: {built_up_sqm} sqm",
            "Issuing Authority: District Town Planning Office (Synthetic)",
        ]
        return lines, truth

    # fire_safety_noc
    if plan["has_expired_doc"]:
        # Valid-until date strictly in the past relative to 09/12/2026
        valid_until = REFERENCE_DATE - timedelta(days=rng.randint(30, 300))
    else:
        # Valid-until date strictly in the future relative to 09/12/2026
        valid_until = REFERENCE_DATE + timedelta(days=rng.randint(90, 540))

    truth["valid_until"] = valid_until.isoformat()
    lines = [
        "FIRE SAFETY NO OBJECTION CERTIFICATE (NOC)",
        f"Institution Name: {inst_name}",
        f"Institution ID: {inst_id}",
        f"Document Date: {format_date(doc_date)}",
        f"Reference No: {ref_no}",
        f"Valid Until: {format_date(valid_until)}",
        "Issuing Authority: State Fire & Emergency Services (Synthetic)",
    ]
    return lines, truth


def build_noisy_spec(
    truth: dict,
    use_variant_layout: bool,
) -> tuple[str, list[tuple[str, str]], list[str]]:
    """Convert a truth dict into title, field pairs, and extra lines for a noisy PDF."""
    doc_id = truth["document_id"]
    inst_name = truth["institution_name"]
    inst_id = truth["institution_id"]
    doc_date = date.fromisoformat(truth["document_date"])

    doc_date_str = format_long_date(doc_date) if use_variant_layout else format_date(doc_date)
    name_label = "Name of Institution" if use_variant_layout else "Institution Name"
    id_label = "AICTE Ref. ID" if use_variant_layout else "Institution ID"
    date_label = "Date of Issue" if use_variant_layout else "Document Date"
    if use_variant_layout and doc_id in ("building_completion_certificate", "fire_safety_noc"):
        ref_label = "Certificate No."
    elif use_variant_layout:
        ref_label = "Ref. No."
    else:
        ref_label = "Reference No"

    if doc_id == "affidavit":
        pairs = [
            (name_label, inst_name),
            (id_label, inst_id),
            (date_label, doc_date_str),
            (ref_label, truth["reference_number"]),
            ("Approved Intake", str(truth["approved_intake"])),
            ("Previous EoA Year", str(truth["previous_eoa_year"])),
        ]
        extra = [
            "Signatory: Authorized Signatory (Synthetic Record)",
            "Declaration: Submitted for synthetic AICTE validation testing only.",
        ]
        return "AFFIDAVIT FOR EXTENSION OF APPROVAL (EoA)", pairs, extra

    if doc_id == "land_document":
        land_label = "Area of Land (in acres)" if use_variant_layout else "Land Area"
        land_val = (
            truth["land_area_acres"]
            if use_variant_layout
            else f"{truth['land_area_acres']} acres"
        )
        pairs = [
            (name_label, inst_name),
            (id_label, inst_id),
            (date_label, doc_date_str),
            (ref_label, truth["reference_number"]),
            (land_label, land_val),
        ]
        extra = ["Land Classification: Educational Campus Use (Synthetic Record)"]
        return "LAND OWNERSHIP AND AREA CERTIFICATE", pairs, extra

    if doc_id == "building_completion_certificate":
        pairs = [
            (name_label, inst_name),
            (id_label, inst_id),
            (date_label, doc_date_str),
            (ref_label, truth["reference_number"]),
            ("Built-up Area", f"{truth['built_up_sqm']} sqm"),
        ]
        extra = ["Issuing Authority: District Town Planning Office (Synthetic)"]
        return "BUILDING COMPLETION CERTIFICATE", pairs, extra

    # fire_safety_noc
    valid_until = date.fromisoformat(truth["valid_until"])
    valid_label = "Validity" if use_variant_layout else "Valid Until"
    valid_val = (
        f"up to {format_long_date(valid_until)}"
        if use_variant_layout
        else format_date(valid_until)
    )
    pairs = [
        (name_label, inst_name),
        (id_label, inst_id),
        (date_label, doc_date_str),
        (ref_label, truth["reference_number"]),
        (valid_label, valid_val),
    ]
    extra = ["Issuing Authority: State Fire & Emergency Services (Synthetic)"]
    return "FIRE SAFETY NO OBJECTION CERTIFICATE (NOC)", pairs, extra


def _clear_existing_pdfs(base_dir: Path) -> None:
    """Remove previously generated PDFs inside SYN-* directories without deleting folders."""
    for existing in base_dir.glob("SYN-*"):
        if existing.is_dir():
            for pdf_file in existing.glob("*.pdf"):
                pdf_file.unlink()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate clean, noisy, and held-out synthetic AICTE application datasets."
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=RANDOM_SEED,
        help="Random seed (default: 42 generates clean + noisy; any other seed generates holdout only).",
    )
    return parser.parse_args()


def _generate_truth_records(
    records: list[dict],
    rng: random.Random,
    write_clean_pdfs: bool,
) -> tuple[list[dict], list[list[str]], list[list[str]], int]:
    """Build assignments and truth records, optionally writing clean PDFs."""
    assignments = assign_problems(records, rng)
    csv_rows: list[list[str]] = []
    extraction_truth_rows: list[list[str]] = []
    generated_docs: list[dict] = []
    pdf_count = 0

    if write_clean_pdfs:
        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        _clear_existing_pdfs(OUTPUT_DIR)

    for rec in records:
        inst_id = rec["institution_id"]
        plan = assignments[inst_id]
        app_dir = OUTPUT_DIR / inst_id
        if write_clean_pdfs:
            app_dir.mkdir(parents=True, exist_ok=True)

        for doc_id, filename in DOC_FILENAMES.items():
            # Skip creating the omitted document for missing-doc applications
            if plan["missing_doc_id"] == doc_id:
                continue

            lines, truth = build_document_lines(doc_id, rec, plan, rng)
            if write_clean_pdfs:
                create_pdf(lines, app_dir / filename, scanned=plan["scanned"])
            pdf_count += 1
            generated_docs.append(
                {"truth": truth, "filename": filename, "scanned": plan["scanned"]}
            )
            extraction_truth_rows.append(
                [truth[col] for col in EXTRACTION_TRUTH_HEADER]
            )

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

    return generated_docs, csv_rows, extraction_truth_rows, pdf_count


def _write_noisy_dataset(
    generated_docs: list[dict],
    csv_rows: list[list[str]],
    extraction_truth_rows: list[list[str]],
    target_dir: Path,
    seed: int,
) -> int:
    """Write a noisy dataset, answers.csv, and extraction_truth.csv into target_dir."""
    noisy_rng = random.Random(seed)
    target_dir.mkdir(parents=True, exist_ok=True)
    _clear_existing_pdfs(target_dir)

    noisy_pdf_count = 0
    for item in generated_docs:
        truth = item["truth"]
        inst_id = truth["institution_id"]
        noisy_app_dir = target_dir / inst_id
        noisy_app_dir.mkdir(parents=True, exist_ok=True)

        # Perturb layout for roughly half of the documents
        use_variant_layout = noisy_rng.random() < 0.5
        title, pairs, extra = build_noisy_spec(truth, use_variant_layout)
        create_noisy_pdf(
            doc_id=truth["document_id"],
            title=title,
            field_pairs=pairs,
            extra_lines=extra,
            output_path=noisy_app_dir / item["filename"],
            scanned=item["scanned"],
            use_variant_layout=use_variant_layout,
            rng=noisy_rng,
        )
        noisy_pdf_count += 1

    answers_csv_path = target_dir / "answers.csv"
    with answers_csv_path.open("w", newline="", encoding="utf-8") as f:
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

    truth_csv_path = target_dir / "extraction_truth.csv"
    with truth_csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(EXTRACTION_TRUTH_HEADER)
        writer.writerows(extraction_truth_rows)

    return noisy_pdf_count


def main() -> None:
    args = parse_args()
    records = json.loads(RECORDS_PATH.read_text(encoding="utf-8"))
    rng = random.Random(args.seed)

    if args.seed == RANDOM_SEED:
        # Default seed 42: generate clean dataset + seed-42 noisy dataset
        generated_docs, csv_rows, extraction_truth_rows, pdf_count = (
            _generate_truth_records(records, rng, write_clean_pdfs=True)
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

        with EXTRACTION_TRUTH_CSV_PATH.open("w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(EXTRACTION_TRUTH_HEADER)
            writer.writerows(extraction_truth_rows)

        noisy_pdf_count = _write_noisy_dataset(
            generated_docs, csv_rows, extraction_truth_rows, NOISY_OUTPUT_DIR, seed=args.seed
        )
        print(
            f"Generated {pdf_count} clean PDFs in {OUTPUT_DIR} and "
            f"{noisy_pdf_count} noisy PDFs in {NOISY_OUTPUT_DIR}."
        )
    else:
        # Non-default seed (e.g., --seed 7): generate held-out noisy dataset only
        generated_docs, csv_rows, extraction_truth_rows, _ = _generate_truth_records(
            records, rng, write_clean_pdfs=False
        )
        holdout_count = _write_noisy_dataset(
            generated_docs, csv_rows, extraction_truth_rows, HOLDOUT_OUTPUT_DIR, seed=args.seed
        )
        print(
            f"Generated {holdout_count} holdout noisy PDFs (seed={args.seed}) "
            f"in {HOLDOUT_OUTPUT_DIR}."
        )


if __name__ == "__main__":
    main()

from fastapi.testclient import TestClient

from backend.app.core.extractor import extract_fields
from backend.app.main import app
from tests.conftest import auth_headers

client = TestClient(app)


def test_extract_fields_normal_case():
    text = (
        "LAND OWNERSHIP AND AREA CERTIFICATE\n"
        "Institution Name: Aurora Valley Institute of Technology\n"
        "Institution ID: SYN-0001\n"
        "Document Date: 15/06/2026\n"
        "Land Area: 4.2 acres\n"
        "Valid Until: 31/03/2028\n"
    )
    fields = extract_fields(text, "land_document")

    assert fields["institution_name"] == "Aurora Valley Institute of Technology"
    assert fields["institution_id"] == "SYN-0001"
    assert fields["document_date"] == "2026-06-15"
    assert fields["land_area_acres"] == 4.2
    assert fields["valid_until"] == "2028-03-31"


def test_extract_fields_extra_whitespace_case_and_optional_colon():
    text = (
        "   institution   name    Bluebell Ridge College   \n"
        "  INSTITUTION ID  :   SYN-0002  \n"
        "  document   date   05/08/2026 \n"
        "  LAND   AREA :   3.50   ACRES  \n"
    )
    fields = extract_fields(text, "land_document")

    assert fields["institution_name"] == "Bluebell Ridge College"
    assert fields["institution_id"] == "SYN-0002"
    assert fields["document_date"] == "2026-08-05"
    assert fields["land_area_acres"] == 3.5
    assert fields["valid_until"] is None


def test_extract_fields_missing_field_returns_none():
    text = (
        "AFFIDAVIT\n"
        "Institution Name: Dawnstar Technical Academy\n"
        "Institution ID: SYN-0004\n"
        "Document Date:\n"
    )
    fields = extract_fields(text, "affidavit")

    assert fields["institution_name"] == "Dawnstar Technical Academy"
    assert fields["institution_id"] == "SYN-0004"
    assert fields["document_date"] is None
    assert fields["land_area_acres"] is None
    assert fields["valid_until"] is None


def test_extract_fields_bad_date_returns_none():
    text = (
        "FIRE SAFETY NOC\n"
        "Institution Name: Falcon Crest Institute\n"
        "Institution ID: SYN-0006\n"
        "Document Date: 31/02/2026\n"
        "Valid Until: not-a-date\n"
    )
    fields = extract_fields(text, "fire_safety_noc")

    assert fields["document_date"] is None
    assert fields["valid_until"] is None


def test_application_extract_rejects_invalid_institution_id():
    headers = auth_headers("officer")
    # Windows backslash traversal and invalid IDs reach the endpoint and must return 400
    response_backslash = client.get("/applications/..%5Cetc/extract", headers=headers)
    assert response_backslash.status_code == 400

    response_bad_format = client.get("/applications/INVALID-1/extract", headers=headers)
    assert response_bad_format.status_code == 400

    # Forward-slash traversal "../etc" is blocked by the router (404) or validator (400)
    response_slash = client.get("/applications/..%2Fetc/extract", headers=headers)
    assert response_slash.status_code in (400, 404)

    # Valid format for a non-existent folder returns 404
    response_missing = client.get("/applications/SYN-9999/extract", headers=headers)
    assert response_missing.status_code == 404


def test_extract_fields_label_variants_and_table_layout():
    text = (
        "Name of Institution\n"
        "Maplebrook Institute of Technology\n"
        "AICTE Ref. ID\n"
        "SYN-0013\n"
        "Date of Issue\n"
        "15 March 2026\n"
        "Area of Land (in acres)\n"
        "5.2\n"
        "Validity\n"
        "up to 15 March 2027\n"
    )
    fields = extract_fields(text, "land_document")

    assert fields["institution_name"] == "Maplebrook Institute of Technology"
    assert fields["institution_id"] == "SYN-0013"
    assert fields["document_date"] == "2026-03-15"
    assert fields["land_area_acres"] == 5.2
    assert fields["valid_until"] == "2027-03-15"


def test_extract_fields_additional_date_formats_and_fuzzy_label():
    text = (
        "Name of the Institute: Oakridge Summit Engineering College\n"
        "Institntion ID: SYN-0015\n"
        "Issue Date: 09-12-2026\n"
        "Expiry Date: March 15, 2027\n"
    )
    fields = extract_fields(text, "fire_safety_noc")

    assert fields["institution_name"] == "Oakridge Summit Engineering College"
    assert fields["institution_id"] == "SYN-0015"
    assert fields["document_date"] == "2026-12-09"
    assert fields["valid_until"] == "2027-03-15"


def test_extract_fields_never_guesses_invalid_or_ambiguous_dates():
    text = (
        "Institution Name: Quartzite Hill College\n"
        "Document Date: 02/1 0/2026\n"
        "Valid Until: 15/13/2027\n"
    )
    fields = extract_fields(text, "fire_safety_noc")

    assert fields["document_date"] is None
    assert fields["valid_until"] is None

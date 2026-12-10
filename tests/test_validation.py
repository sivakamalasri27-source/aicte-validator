from datetime import date

from backend.app.validation.engine import run_validation_rules
from backend.app.validation.rules import (
    check_expired_document,
    check_expiring_soon,
    check_id_inconsistent,
    check_land_area_mismatch,
    check_land_below_minimum,
    check_low_confidence_extraction,
    check_missing_document,
    check_name_inconsistent,
    check_suspicious_land_value,
)

SAMPLE_CHECKLIST = {
    "category": "EoA_existing_institution",
    "required_documents": [
        {
            "id": "affidavit",
            "display_name": "Notarized Affidavit",
            "required_fields": ["institution_name", "institution_id", "document_date", "signatory"],
            "rules": {"must_be_signed": True},
        },
        {
            "id": "land_document",
            "display_name": "Land Ownership / Lease Document",
            "required_fields": ["institution_name", "institution_id", "document_date", "land_area_acres"],
            "rules": {"min_land_acres": 2.5, "must_match_aicte_record": True},
        },
        {
            "id": "building_completion_certificate",
            "display_name": "Building Completion Certificate",
            "required_fields": ["institution_name", "institution_id", "document_date", "built_up_area_sqm"],
            "rules": {},
        },
        {
            "id": "fire_safety_noc",
            "display_name": "Fire Safety NOC",
            "required_fields": ["institution_name", "institution_id", "document_date", "valid_until"],
            "rules": {"check_expiry": True},
        },
    ],
}


def _clean_extracted_app(
    inst_id: str = "SYN-0001",
    name: str = "Aurora Valley Institute",
    land_area: float = 4.2,
    valid_until: str = "2027-06-30",
) -> dict:
    return {
        "institution_id": inst_id,
        "documents": {
            "affidavit": {
                "document_id": "affidavit",
                "status": "extracted",
                "filename": "affidavit.pdf",
                "ocr_method": "text",
                "ocr_confidence": None,
                "fields": {
                    "institution_name": name,
                    "institution_id": inst_id,
                    "document_date": "2026-06-01",
                    "land_area_acres": None,
                    "valid_until": None,
                },
            },
            "land_document": {
                "document_id": "land_document",
                "status": "extracted",
                "filename": "land_document.pdf",
                "ocr_method": "text",
                "ocr_confidence": None,
                "fields": {
                    "institution_name": name,
                    "institution_id": inst_id,
                    "document_date": "2026-06-01",
                    "land_area_acres": land_area,
                    "valid_until": None,
                },
            },
            "building_completion_certificate": {
                "document_id": "building_completion_certificate",
                "status": "extracted",
                "filename": "building_cert.pdf",
                "ocr_method": "text",
                "ocr_confidence": None,
                "fields": {
                    "institution_name": name,
                    "institution_id": inst_id,
                    "document_date": "2026-06-01",
                    "land_area_acres": None,
                    "valid_until": None,
                },
            },
            "fire_safety_noc": {
                "document_id": "fire_safety_noc",
                "status": "extracted",
                "filename": "fire_noc.pdf",
                "ocr_method": "text",
                "ocr_confidence": None,
                "fields": {
                    "institution_name": name,
                    "institution_id": inst_id,
                    "document_date": "2026-06-01",
                    "land_area_acres": None,
                    "valid_until": valid_until,
                },
            },
        },
    }


def _assert_advisory_wording(finding):
    msg_lower = finding.message.lower()
    assert "potential" in msg_lower or "possible" in msg_lower
    assert "fake" not in msg_lower and "fraud" not in msg_lower


def test_missing_document_rule():
    doc_cfg = SAMPLE_CHECKLIST["required_documents"][1]
    finding = check_missing_document(doc_cfg, {"document_id": "land_document", "status": "missing"})
    assert finding is not None
    assert finding.rule_id == "MISSING_DOCUMENT"
    assert finding.severity == "critical"
    assert finding.status == "flagged"
    _assert_advisory_wording(finding)


def test_expired_document_rule():
    doc_cfg = SAMPLE_CHECKLIST["required_documents"][3]
    doc_data = {"status": "extracted", "filename": "fire_noc.pdf", "fields": {"valid_until": "2026-11-30"}}
    finding = check_expired_document(doc_cfg, doc_data, date(2026, 12, 10))
    assert finding is not None
    assert finding.rule_id == "EXPIRED_DOCUMENT"
    assert finding.severity == "critical"
    assert finding.status == "flagged"
    _assert_advisory_wording(finding)


def test_expiring_soon_rule():
    doc_cfg = SAMPLE_CHECKLIST["required_documents"][3]
    doc_data = {"status": "extracted", "filename": "fire_noc.pdf", "fields": {"valid_until": "2027-01-15"}}
    finding = check_expiring_soon(doc_cfg, doc_data, date(2026, 12, 10))
    assert finding is not None
    assert finding.rule_id == "EXPIRING_SOON"
    assert finding.severity == "warning"
    assert finding.status == "flagged"
    _assert_advisory_wording(finding)


def test_land_area_mismatch_rule():
    doc_cfg = SAMPLE_CHECKLIST["required_documents"][1]
    doc_data = {"status": "extracted", "filename": "land_document.pdf", "fields": {"land_area_acres": 5.4}}
    mock_record = {"land_area_acres": 3.9}
    finding = check_land_area_mismatch(doc_cfg, doc_data, mock_record)
    assert finding is not None
    assert finding.rule_id == "LAND_AREA_MISMATCH"
    assert finding.status == "flagged"
    _assert_advisory_wording(finding)


def test_land_below_minimum_rule():
    doc_cfg = SAMPLE_CHECKLIST["required_documents"][1]
    doc_data = {"status": "extracted", "filename": "land_document.pdf", "fields": {"land_area_acres": 1.8}}
    finding = check_land_below_minimum(doc_cfg, doc_data)
    assert finding is not None
    assert finding.rule_id == "LAND_BELOW_MINIMUM"
    assert finding.severity == "critical"
    _assert_advisory_wording(finding)


def test_name_inconsistent_edit_distance_case():
    app = _clean_extracted_app(name="Aurora Valley Institute")
    app["documents"]["fire_safety_noc"]["fields"]["institution_name"] = "Aurora Valley Institue"
    mock_record = {"institution_id": "SYN-0001", "name": "Aurora Valley Institute", "land_area_acres": 4.2}

    findings = check_name_inconsistent(app, mock_record, SAMPLE_CHECKLIST)
    assert len(findings) == 1
    assert findings[0].rule_id == "NAME_INCONSISTENT"
    assert findings[0].status == "flagged"
    _assert_advisory_wording(findings[0])


def test_id_inconsistent_rule():
    app = _clean_extracted_app(inst_id="SYN-0001")
    app["documents"]["affidavit"]["fields"]["institution_id"] = "SYN-0099"
    findings = check_id_inconsistent(app, SAMPLE_CHECKLIST)
    assert len(findings) == 1
    assert findings[0].rule_id == "ID_INCONSISTENT"
    assert findings[0].severity == "critical"
    _assert_advisory_wording(findings[0])


def test_suspicious_value_rule_gives_manual_review_required():
    doc_cfg = SAMPLE_CHECKLIST["required_documents"][1]
    doc_data = {"status": "extracted", "filename": "land_document.pdf", "fields": {"land_area_acres": 34.0}}
    mock_record = {"land_area_acres": 3.1}
    finding = check_suspicious_land_value(doc_cfg, doc_data, mock_record)
    assert finding is not None
    assert finding.rule_id == "SUSPICIOUS_VALUE"
    assert finding.status == "manual_review_required"
    assert "extraction error" in finding.message.lower()
    _assert_advisory_wording(finding)


def test_low_ocr_confidence_gives_manual_review_required():
    doc_cfg = SAMPLE_CHECKLIST["required_documents"][0]
    doc_data = {
        "status": "extracted",
        "filename": "affidavit.pdf",
        "ocr_method": "ocr",
        "ocr_confidence": 55.0,
        "fields": {
            "institution_name": "Aurora Valley Institute",
            "institution_id": "SYN-0001",
            "document_date": "2026-06-01",
        },
    }
    findings = check_low_confidence_extraction(doc_cfg, doc_data, confidence_threshold=70.0)
    assert len(findings) == 1
    assert findings[0].rule_id == "LOW_CONFIDENCE_EXTRACTION"
    assert findings[0].status == "manual_review_required"
    _assert_advisory_wording(findings[0])


def test_overall_status_outcomes():
    mock_record = {"institution_id": "SYN-0001", "name": "Aurora Valley Institute", "land_area_acres": 4.2}

    # 1. clear
    clean_app = _clean_extracted_app()
    res_clear = run_validation_rules(clean_app, SAMPLE_CHECKLIST, mock_record, reference_date=date(2026, 12, 10))
    assert res_clear["overall_status"] == "clear"
    assert res_clear["findings"] == []

    # 2. flagged (expired NOC)
    expired_app = _clean_extracted_app(valid_until="2026-10-01")
    res_flagged = run_validation_rules(expired_app, SAMPLE_CHECKLIST, mock_record, reference_date=date(2026, 12, 10))
    assert res_flagged["overall_status"] == "flagged"

    # 3. manual_review_required (suspicious 3.1 vs 34.0 overrides flagged)
    suspicious_app = _clean_extracted_app(land_area=34.0)
    res_manual = run_validation_rules(
        suspicious_app,
        SAMPLE_CHECKLIST,
        {"institution_id": "SYN-0001", "name": "Aurora Valley Institute", "land_area_acres": 3.1},
        reference_date=date(2026, 12, 10),
    )
    assert res_manual["overall_status"] == "manual_review_required"

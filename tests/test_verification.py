from datetime import date

from fastapi.testclient import TestClient

from backend.app.alerts.alerts import (
    generate_alerts_from_validation,
    list_alerts,
    resolve_alert,
)
from backend.app.main import app
from tests.conftest import auth_headers
from backend.app.validation.rules import check_verification_status
from backend.app.verification.mock_authority import (
    MOCK_SOURCE_LABEL,
    AuthorityUnavailableError,
    MockAuthorityService,
)
from backend.app.verification.service import verify_document

client = TestClient(app)


def _sample_record(
    ref_no: str = "FIR-2026-0001",
    inst_id: str = "SYN-0001",
    name: str = "Aurora Valley Institute of Technology",
    valid_until: str | None = "2027-06-30",
    status: str = "active",
) -> dict:
    return {
        "reference_number": ref_no,
        "document_type": "fire_safety_noc",
        "institution_id": inst_id,
        "issued_to_name": name,
        "issue_date": "2026-05-02",
        "valid_until": valid_until,
        "status": status,
    }


def _sample_doc(
    doc_id: str = "fire_safety_noc",
    ref_no: str | None = "FIR-2026-0001",
    inst_id: str = "SYN-0001",
    name: str = "Aurora Valley Institute of Technology",
    valid_until: str | None = "2027-06-30",
    ocr_method: str = "text",
    ocr_confidence: float | None = None,
    status: str = "extracted",
) -> dict:
    return {
        "document_id": doc_id,
        "status": status,
        "filename": "fire_noc.pdf",
        "ocr_method": ocr_method,
        "ocr_confidence": ocr_confidence,
        "fields": {
            "institution_name": name,
            "institution_id": inst_id,
            "document_date": "2026-05-02",
            "land_area_acres": None,
            "valid_until": valid_until,
            "reference_number": ref_no,
        },
    }


def test_status_verified():
    svc = MockAuthorityService(outage_rate=0.0, records=[_sample_record()])
    res = verify_document(_sample_doc(), authority_service=svc, reference_date=date(2026, 12, 10))
    assert res["status"] == "verified"
    assert res["source"] == MOCK_SOURCE_LABEL
    assert res["attempts"] == 1


def test_status_mismatch_detected():
    svc = MockAuthorityService(outage_rate=0.0, records=[_sample_record(valid_until="2028-01-01")])
    res = verify_document(_sample_doc(), authority_service=svc, reference_date=date(2026, 12, 10))
    assert res["status"] == "mismatch_detected"
    assert res["compared_fields"]["valid_until"]["match"] is False
    assert "human verification" in res["message"].lower()


def test_status_expired():
    svc = MockAuthorityService(outage_rate=0.0, records=[_sample_record(valid_until="2026-05-08")])
    doc = _sample_doc(valid_until="2026-05-08")
    res = verify_document(doc, authority_service=svc, reference_date=date(2026, 12, 10))
    assert res["status"] == "expired"


def test_status_verification_pending():
    svc = MockAuthorityService(outage_rate=0.0, records=[])
    res = verify_document({"document_id": "land_document", "status": "missing"}, authority_service=svc)
    assert res["status"] == "verification_pending"
    assert res["attempts"] == 0


def test_missing_reference_number_gives_manual_review_required():
    svc = MockAuthorityService(outage_rate=0.0, records=[_sample_record()])
    res = verify_document(_sample_doc(ref_no=None), authority_service=svc)
    assert res["status"] == "manual_review_required"
    assert res["attempts"] == 0


def test_revoked_document_gives_mismatch_detected_and_critical_finding():
    svc = MockAuthorityService(outage_rate=0.0, records=[_sample_record(status="revoked")])
    res = verify_document(_sample_doc(), authority_service=svc, reference_date=date(2026, 12, 10))
    assert res["status"] == "mismatch_detected"
    assert res["authority_status"] == "revoked"

    finding = check_verification_status({"id": "fire_safety_noc"}, _sample_doc(), res)
    assert finding is not None
    assert finding.rule_id == "VERIFICATION_FAILED"
    assert finding.severity == "critical"


def test_outage_retry_succeeds_on_second_try():
    class FlakyAuthorityService(MockAuthorityService):
        def __init__(self):
            super().__init__(outage_rate=0.0, records=[_sample_record()])
            self.calls = 0

        def lookup(self, reference_number: str) -> dict:
            self.calls += 1
            if self.calls == 1:
                raise AuthorityUnavailableError("Simulated transient outage")
            return super().lookup(reference_number)

    svc = FlakyAuthorityService()
    res = verify_document(_sample_doc(), authority_service=svc, reference_date=date(2026, 12, 10))
    assert res["status"] == "verified"
    assert res["attempts"] == 2


def test_outage_fails_after_two_retries_gives_source_unavailable():
    svc = MockAuthorityService(outage_rate=1.0, records=[_sample_record()])
    res = verify_document(_sample_doc(), authority_service=svc, reference_date=date(2026, 12, 10))
    assert res["status"] == "source_unavailable"
    assert res["attempts"] == 3


def test_alert_generation_for_each_type_and_duplicate_suppression(tmp_path):
    alerts_file = tmp_path / "alerts.jsonl"
    validation_result = {
        "institution_id": "SYN-0001",
        "findings": [
            {"rule_id": "MISSING_DOCUMENT", "document_id": "affidavit", "severity": "critical", "message": "Missing affidavit"},
            {"rule_id": "EXPIRED_DOCUMENT", "document_id": "fire_safety_noc", "severity": "critical", "message": "Expired NOC"},
            {"rule_id": "EXPIRING_SOON", "document_id": "fire_safety_noc", "severity": "warning", "message": "Expiring soon"},
            {"rule_id": "VERIFICATION_PENDING", "document_id": "land_document", "severity": "info", "message": "Pending", "evidence": {"verification": {"status": "verification_pending"}}},
            {"rule_id": "VERIFICATION_PENDING", "document_id": "building_completion_certificate", "severity": "info", "message": "Unavailable", "evidence": {"verification": {"status": "source_unavailable"}}},
            {"rule_id": "LAND_AREA_MISMATCH", "document_id": "land_document", "severity": "critical", "message": "Land mismatch"},
            {"rule_id": "LOW_CONFIDENCE_EXTRACTION", "document_id": "affidavit", "severity": "warning", "message": "Low OCR confidence"},
        ],
    }

    created = generate_alerts_from_validation(validation_result, alerts_path=alerts_file)
    types = {a["type"] for a in created}
    assert types == {
        "missing_document",
        "expired_document",
        "expiring_soon",
        "verification_pending",
        "source_unavailable",
        "potential_anomaly",
        "low_confidence_extraction",
    }

    # Re-running must suppress duplicate open alerts
    created_again = generate_alerts_from_validation(validation_result, alerts_path=alerts_file)
    assert created_again == []
    assert len(list_alerts(alerts_path=alerts_file)) == len(created)

    # Resolving an alert changes its status to resolved
    resolved = resolve_alert(created[0]["id"], alerts_path=alerts_file)
    assert resolved is not None and resolved["status"] == "resolved"


def test_verify_endpoint_rejects_path_traversal_and_invalid_dataset():
    headers = auth_headers("officer")
    assert client.get("/applications/..%5Cetc/verify", headers=headers).status_code == 400
    assert client.get("/applications/INVALID-1/verify", headers=headers).status_code == 400
    assert client.get("/applications/..%2Fetc/verify", headers=headers).status_code in (400, 404)
    assert client.get("/applications/SYN-0001/verify?dataset=evil", headers=headers).status_code == 400
    assert client.get("/applications/SYN-0001/validate?dataset=evil", headers=headers).status_code == 400


def test_verification_safety_metrics_handmade():
    from scripts.evaluate_verification import compute_safety_metrics, format_safety_view_lines

    truth_rows = [
        {"institution_id": "SYN-0001", "document_id": "fire_noc", "expected_status": "expired"},
        {"institution_id": "SYN-0001", "document_id": "affidavit", "expected_status": "mismatch_detected"},
        {"institution_id": "SYN-0002", "document_id": "affidavit", "expected_status": "verified"},
        {"institution_id": "SYN-0002", "document_id": "land_document", "expected_status": "verified"},
        {"institution_id": "SYN-0002", "document_id": "building_cert", "expected_status": "verified"},
    ]
    verified_by_inst = {
        "SYN-0001": {
            "documents": {
                "fire_noc": {
                    "status": "verified",
                    "compared_fields": {
                        "valid_until": {"extracted": "2027-01-01", "authority": "2027-01-01", "match": True}
                    },
                },
                "affidavit": {"status": "mismatch_detected", "compared_fields": {}},
            }
        },
        "SYN-0002": {
            "documents": {
                "affidavit": {"status": "manual_review_required", "compared_fields": {}},
                "land_document": {"status": "mismatch_detected", "compared_fields": {}},
                "building_cert": {"status": "verified", "compared_fields": {}},
            }
        },
    }
    extracted_by_inst = {
        "SYN-0001": {
            "documents": {
                "fire_noc": {"ocr_method": "text", "ocr_confidence": None},
                "affidavit": {"ocr_method": "text", "ocr_confidence": None},
            }
        },
        "SYN-0002": {
            "documents": {
                "affidavit": {"ocr_method": "ocr", "ocr_confidence": 45.0},
                "land_document": {"ocr_method": "text", "ocr_confidence": None},
                "building_cert": {"ocr_method": "text", "ocr_confidence": None},
            }
        },
    }

    safety = compute_safety_metrics(
        truth_rows=truth_rows,
        verified_by_inst=verified_by_inst,
        extracted_by_inst=extracted_by_inst,
        ocr_confidence_threshold=70.0,
    )
    assert safety["problem_total"] == 2
    assert len(safety["silent_passes"]) == 1
    assert safety["silent_passes"][0]["institution_id"] == "SYN-0001"
    assert safety["silent_passes"][0]["document_id"] == "fire_noc"
    assert safety["good_total"] == 3
    assert safety["false_alarm_total"] == 2
    assert safety["false_alarm_by_status"] == {"manual_review_required": 1, "mismatch_detected": 1}
    assert safety["false_alarms_ocr_low_conf"] == 1
    assert safety["false_alarms_digital"] == 1
    assert safety["false_alarms_ocr_ok_conf"] == 0

    rendered = "\n".join(format_safety_view_lines(safety))
    assert "## Safety view" in rendered
    assert "1 / 2 problem documents" in rendered
    assert "`SYN-0001` / `fire_noc`" in rendered
    assert "2027-01-01" in rendered
    assert "2 / 3 good documents (66.67%)" in rendered
    assert "`manual_review_required`: 1" in rendered
    assert "`mismatch_detected`: 1" in rendered
    assert "False alarms from OCR below threshold (< 70):** 1" in rendered
    assert "False alarms from digital PDFs:** 1" in rendered

    # Also verify zero silent passes renders cleanly as "none"
    no_silent = compute_safety_metrics(
        truth_rows=truth_rows[1:],
        verified_by_inst=verified_by_inst,
        extracted_by_inst=extracted_by_inst,
    )
    assert no_silent["silent_passes"] == []
    assert "Silent passes:** none" in "\n".join(format_safety_view_lines(no_silent))

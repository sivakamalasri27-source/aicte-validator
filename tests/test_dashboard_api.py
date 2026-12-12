from fastapi.testclient import TestClient
import pymupdf

from backend.app import config as config_module
from backend.app.alerts import alerts as alerts_module
from backend.app.audit import logger as audit_logger
from backend.app.audit import reviews as audit_reviews
from backend.app import main as main_module

client = TestClient(main_module.app)


def test_applications_summary_shape_and_caching():
    main_module._APPLICATIONS_CACHE.clear()
    resp1 = client.get("/applications?dataset=clean&reference_date=2026-12-10")
    assert resp1.status_code == 200
    data1 = resp1.json()
    assert data1["dataset"] == "clean"
    assert data1["reference_date"] == "2026-12-10"
    assert data1["cached"] is False
    assert len(data1["applications"]) == 20

    row = data1["applications"][0]
    for key in (
        "institution_id",
        "name",
        "overall_status",
        "verification_status",
        "review_status",
        "severity_counts",
        "rule_counts",
        "open_alert_count",
        "verification_summary",
    ):
        assert key in row

    # Second call uses cache; refresh=true bypasses cache
    resp2 = client.get("/applications?dataset=clean&reference_date=2026-12-10")
    assert resp2.status_code == 200
    assert resp2.json()["cached"] is True

    resp3 = client.get("/applications?dataset=clean&reference_date=2026-12-10&refresh=true")
    assert resp3.status_code == 200
    assert resp3.json()["cached"] is False

    # Invalid dataset rejected
    assert client.get("/applications?dataset=evil").status_code == 400


def test_audit_endpoint_cap_and_ordering(tmp_path, monkeypatch):
    tmp_audit = tmp_path / "audit.jsonl"
    for i in range(215):
        audit_logger.log_validation_run(
            institution_id=f"SYN-{(i % 20) + 1:04d}",
            dataset="clean",
            rules_applied=["TEST"],
            records_checked=[],
            findings=[],
            overall_status=f"status_{i}",
            log_path=tmp_audit,
        )

    monkeypatch.setattr(
        main_module,
        "read_audit_entries",
        lambda institution_id=None, limit=50: audit_logger.read_audit_entries(
            institution_id=institution_id, limit=limit, log_path=tmp_audit
        ),
    )

    resp = client.get("/audit?limit=500")
    assert resp.status_code == 200
    entries = resp.json()["entries"]
    assert len(entries) == 200
    assert entries[0]["overall_status"] == "status_214"

    assert client.get("/audit?institution_id=BAD").status_code == 400


def test_reviews_validation_errors():
    # Bad institution_id
    resp_bad_id = client.post(
        "/reviews",
        json={
            "institution_id": "../etc",
            "rule_id": "EXPIRED_DOCUMENT",
            "decision": "confirmed_issue",
            "comment": "Looks expired",
            "reviewer": "Officer A",
        },
    )
    assert resp_bad_id.status_code == 400

    # Over-long comment (> 500 chars)
    resp_long_comment = client.post(
        "/reviews",
        json={
            "institution_id": "SYN-0001",
            "rule_id": "EXPIRED_DOCUMENT",
            "decision": "confirmed_issue",
            "comment": "x" * 501,
            "reviewer": "Officer A",
        },
    )
    assert resp_long_comment.status_code == 400

    # Bad decision value
    resp_bad_decision = client.post(
        "/reviews",
        json={
            "institution_id": "SYN-0001",
            "rule_id": "EXPIRED_DOCUMENT",
            "decision": "auto_reject_fake",
            "comment": "Invalid decision",
            "reviewer": "Officer A",
        },
    )
    assert resp_bad_decision.status_code == 400


def test_reviews_write_list_and_audit_entry(tmp_path, monkeypatch):
    tmp_reviews = tmp_path / "reviews.jsonl"
    tmp_audit = tmp_path / "audit.jsonl"

    monkeypatch.setattr(
        main_module,
        "save_review",
        lambda **kwargs: audit_reviews.save_review(**kwargs, reviews_path=tmp_reviews),
    )
    monkeypatch.setattr(
        main_module,
        "list_reviews",
        lambda institution_id=None: audit_reviews.list_reviews(
            institution_id=institution_id, reviews_path=tmp_reviews
        ),
    )
    monkeypatch.setattr(
        main_module,
        "log_validation_run",
        lambda **kwargs: audit_logger.log_validation_run(**kwargs, log_path=tmp_audit),
    )
    monkeypatch.setattr(
        main_module,
        "read_audit_entries",
        lambda institution_id=None, limit=50: audit_logger.read_audit_entries(
            institution_id=institution_id, limit=limit, log_path=tmp_audit
        ),
    )

    post_resp = client.post(
        "/reviews",
        json={
            "institution_id": "SYN-0006",
            "rule_id": "EXPIRED_DOCUMENT",
            "document_id": "fire_safety_noc",
            "decision": "confirmed_issue",
            "comment": "Verified renewal is overdue; notify institution.",
            "reviewer": "Officer Rao",
        },
    )
    assert post_resp.status_code == 200
    created = post_resp.json()
    assert created["institution_id"] == "SYN-0006"
    assert created["decision"] == "confirmed_issue"

    list_resp = client.get("/reviews?institution_id=SYN-0006")
    assert list_resp.status_code == 200
    reviews = list_resp.json()["reviews"]
    assert len(reviews) == 1
    assert reviews[0]["id"] == created["id"]

    audit_resp = client.get("/audit?institution_id=SYN-0006")
    assert audit_resp.status_code == 200
    audit_entries = audit_resp.json()["entries"]
    assert len(audit_entries) == 1
    assert audit_entries[0]["rules_applied"] == ["OFFICER_REVIEW"]
    assert audit_entries[0]["overall_status"] == "confirmed_issue"


def test_alerts_auto_generated_deduplicated_and_lowercase_filter(tmp_path, monkeypatch):
    tmp_alerts = tmp_path / "alerts.jsonl"
    monkeypatch.setattr(alerts_module, "ALERTS_LOG_PATH", tmp_alerts)

    # 1. Validating SYN-0006 on clean dataset creates an open expired_document alert
    val_resp = client.get("/applications/SYN-0006/validate?dataset=clean&reference_date=2026-12-10")
    assert val_resp.status_code == 200

    # 2. Lowercase/whitespace filter "  syn-0006 " finds the open expired_document alert
    get_resp = client.get("/alerts?institution_id=  syn-0006 &status=open")
    assert get_resp.status_code == 200
    alerts = get_resp.json()["alerts"]
    assert any(a["type"] == "expired_document" and a["status"] == "open" for a in alerts)

    # 3. Running POST /alerts/generate twice creates remaining alerts once, then 0 duplicates
    gen1 = client.post("/alerts/generate?dataset=clean&reference_date=2026-12-10")
    assert gen1.status_code == 200
    assert gen1.json()["created_count"] > 0

    gen2 = client.post("/alerts/generate?dataset=clean&reference_date=2026-12-10")
    assert gen2.status_code == 200
    assert gen2.json()["created_count"] == 0


def test_status_consistency_across_applications_validate_and_verify():
    main_module._APPLICATIONS_CACHE.clear()
    apps_resp = client.get("/applications?dataset=clean&reference_date=2026-12-10")
    assert apps_resp.status_code == 200
    by_id = {row["institution_id"]: row for row in apps_resp.json()["applications"]}

    # SYN-0003: validation clear, authority revoked -> flagged
    assert by_id["SYN-0003"]["overall_status"] == "clear"
    assert by_id["SYN-0003"]["verification_status"] == "mismatch_detected"
    assert by_id["SYN-0003"]["review_status"] == "flagged"

    # SYN-0001: validation clear, ref not in registry -> manual_review_required
    assert by_id["SYN-0001"]["overall_status"] == "clear"
    assert by_id["SYN-0001"]["verification_status"] == "manual_review_required"
    assert by_id["SYN-0001"]["review_status"] == "manual_review_required"

    # SYN-0005: missing document -> stays flagged despite verification_pending
    assert by_id["SYN-0005"]["overall_status"] == "flagged"
    assert by_id["SYN-0005"]["verification_status"] == "verification_pending"
    assert by_id["SYN-0005"]["review_status"] == "flagged"

    # SYN-0002: clean and fully verified -> clear
    assert by_id["SYN-0002"]["overall_status"] == "clear"
    assert by_id["SYN-0002"]["verification_status"] == "verified"
    assert by_id["SYN-0002"]["review_status"] == "clear"

    # Validate & verify endpoints also return all three statuses consistently
    for inst_id, expected_ver, expected_rev in (
        ("SYN-0003", "mismatch_detected", "flagged"),
        ("SYN-0001", "manual_review_required", "manual_review_required"),
    ):
        val_data = client.get(
            f"/applications/{inst_id}/validate?dataset=clean&reference_date=2026-12-10"
        ).json()
        ver_data = client.get(
            f"/applications/{inst_id}/verify?dataset=clean&reference_date=2026-12-10"
        ).json()
        for payload in (val_data, ver_data):
            assert payload["overall_status"] == "clear"
            assert payload["verification_status"] == expected_ver
            assert payload["review_status"] == expected_rev


def test_alerts_summary_endpoint_and_dataset_filter(tmp_path, monkeypatch):
    tmp_alerts = tmp_path / "alerts.jsonl"
    monkeypatch.setattr(alerts_module, "ALERTS_LOG_PATH", tmp_alerts)

    # Generate alerts for clean dataset only (20 alerts)
    gen = client.post("/alerts/generate?dataset=clean&reference_date=2026-12-10")
    assert gen.status_code == 200
    assert gen.json()["created_count"] == 20

    # Simulate an extra alert belonging only to holdout (SYN-0008 missing affidavit)
    alerts_module._append_deduped_alerts(
        [
            {
                "dataset": "holdout",
                "reference_date": "2026-12-10",
                "institution_id": "SYN-0008",
                "document_id": "affidavit",
                "type": "missing_document",
                "severity": "critical",
                "message": "Holdout simulated missing affidavit",
            },
            {
                "dataset": "clean",
                "reference_date": "2027-01-01",
                "institution_id": "SYN-0006",
                "document_id": "fire_safety_noc",
                "type": "expired_document",
                "severity": "critical",
                "message": "Clean alert under a different reference_date",
            },
        ],
        alerts_path=tmp_alerts,
    )

    all_sum = client.get("/alerts/summary").json()
    assert all_sum["total"] == 22
    assert all_sum["by_type"]["missing_document"] == 4

    clean_sum = client.get("/alerts/summary?dataset=clean&reference_date=2026-12-10").json()
    assert clean_sum["dataset"] == "clean"
    assert clean_sum["total"] == 20
    assert clean_sum["open_count"] == 20
    assert clean_sum["by_type"] == {
        "expired_document": 3,
        "missing_document": 3,
        "potential_anomaly": 11,
        "verification_pending": 3,
    }
    assert clean_sum["by_severity"] == {"critical": 10, "warning": 7, "info": 3}

    # GET /alerts for clean+2026-12-10 matches /alerts/summary and excludes holdout / other date
    clean_alerts = client.get("/alerts?dataset=clean&reference_date=2026-12-10&status=open").json()["alerts"]
    assert len(clean_alerts) == 20
    assert all(a["dataset"] == "clean" and a["reference_date"] == "2026-12-10" for a in clean_alerts)

    # GET /applications open_alert_count sums to the exact same 20 clean alerts
    main_module._APPLICATIONS_CACHE.clear()
    apps_rows = client.get("/applications?dataset=clean&reference_date=2026-12-10").json()["applications"]
    assert sum(row["open_alert_count"] for row in apps_rows) == clean_sum["open_count"] == len(clean_alerts)

    # Re-running generate does not duplicate
    gen_again = client.post("/alerts/generate?dataset=clean&reference_date=2026-12-10")
    assert gen_again.status_code == 200
    assert gen_again.json()["created_count"] == 0

    assert client.get("/alerts/summary?dataset=invalid_ds").status_code == 400
    assert client.get("/alerts?dataset=invalid_ds").status_code == 400


def test_purge_legacy_alerts_and_persist_alerts_false(tmp_path, monkeypatch):
    tmp_alerts = tmp_path / "alerts.jsonl"
    monkeypatch.setattr(alerts_module, "ALERTS_LOG_PATH", tmp_alerts)

    alerts_module._append_deduped_alerts(
        [
            {"institution_id": "SYN-0001", "document_id": "affidavit", "type": "missing_document", "severity": "critical", "message": "legacy"},
            {"dataset": "clean", "reference_date": "2026-12-10", "institution_id": "SYN-0001", "document_id": "affidavit", "type": "missing_document", "severity": "critical", "message": "tagged"},
        ],
        alerts_path=tmp_alerts,
    )
    purged = alerts_module.purge_legacy_alerts(alerts_path=tmp_alerts)
    assert purged == 1
    remaining = alerts_module.list_alerts(alerts_path=tmp_alerts)
    assert len(remaining) == 1
    assert remaining[0]["dataset"] == "clean"

    # Evaluation-mode calls with persist_alerts=False must not create alerts
    from datetime import date
    from backend.app.config import DATASET_DIRS
    from backend.app.validation.engine import validate_application
    from backend.app.verification.mock_authority import MockAuthorityService
    from backend.app.verification.service import verify_application

    before = len(alerts_module.list_alerts(alerts_path=tmp_alerts))
    validate_application("SYN-0006", DATASET_DIRS["clean"], reference_date=date(2026, 12, 10), persist_alerts=False)
    verify_application("SYN-0006", DATASET_DIRS["clean"], reference_date=date(2026, 12, 10), authority_service=MockAuthorityService(outage_rate=0.0), persist_alerts=False)
    assert len(alerts_module.list_alerts(alerts_path=tmp_alerts)) == before


def _make_pdf_bytes(num_pages: int, text_prefix: str = "AICTE Sample Page") -> bytes:
    doc = pymupdf.open()
    for i in range(num_pages):
        page = doc.new_page()
        page.insert_text((72, 72), f"{text_prefix} {i + 1} with sufficient digital text.")
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


def test_pdf_page_limit_rejected_before_ocr_in_upload_and_extract(tmp_path, monkeypatch):
    monkeypatch.setattr(main_module, "UPLOAD_DIR", tmp_path)
    monkeypatch.setattr(config_module, "MAX_PDF_PAGES", 40)

    over_limit_bytes = _make_pdf_bytes(41)

    upload_resp = client.post(
        "/upload",
        files={"file": ("too_many.pdf", over_limit_bytes, "application/pdf")},
    )
    assert upload_resp.status_code == 400
    assert "41 pages" in upload_resp.json()["detail"]
    assert "40" in upload_resp.json()["detail"]
    assert list(tmp_path.iterdir()) == []

    # Verify extract_text / OCR is never invoked when page limit fails
    def _fail_if_called(*args, **kwargs):
        raise AssertionError("extract_text should not run on over-limit PDFs")

    monkeypatch.setattr(main_module, "extract_text", _fail_if_called)
    extract_resp = client.post(
        "/extract",
        files={"file": ("too_many.pdf", over_limit_bytes, "application/pdf")},
    )
    assert extract_resp.status_code == 400
    assert "41 pages" in extract_resp.json()["detail"]


def test_extract_time_budget_enforced(tmp_path, monkeypatch):
    monkeypatch.setattr(main_module, "UPLOAD_DIR", tmp_path)
    monkeypatch.setattr(config_module, "MAX_PDF_PAGES", 40)
    monkeypatch.setattr(config_module, "EXTRACT_TIME_BUDGET_SECONDS", -1.0)

    ok_bytes = _make_pdf_bytes(2)
    resp = client.post(
        "/extract",
        files={"file": ("small.pdf", ok_bytes, "application/pdf")},
    )
    assert resp.status_code == 408
    assert "time budget" in resp.json()["detail"].lower()

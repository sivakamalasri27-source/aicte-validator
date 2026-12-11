from fastapi.testclient import TestClient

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

from pathlib import Path

from streamlit.testing.v1 import AppTest

from frontend import api_client

APP_PATH = Path(__file__).resolve().parents[1] / "frontend" / "streamlit_app.py"


def _mock_api(monkeypatch):
    sample_apps = [
        {
            "institution_id": "SYN-0001",
            "name": "Aurora Valley Institute of Technology",
            "overall_status": "clear",
            "severity_counts": {"info": 0, "warning": 0, "critical": 0},
            "rule_counts": {},
            "open_alert_count": 0,
            "verification_summary": {"verified": 3, "mismatch_detected": 1},
        },
        {
            "institution_id": "SYN-0006",
            "name": "Falcon Crest Institute of Management",
            "overall_status": "flagged",
            "severity_counts": {"info": 0, "warning": 0, "critical": 1},
            "rule_counts": {"EXPIRED_DOCUMENT": 1},
            "open_alert_count": 1,
            "verification_summary": {"verified": 3, "expired": 1},
        },
    ]

    monkeypatch.setattr(api_client, "get_health", lambda: ({"status": "ok"}, None))
    monkeypatch.setattr(
        api_client,
        "get_applications",
        lambda dataset, reference_date, refresh=False: (
            {"dataset": dataset, "reference_date": reference_date, "cached": True, "applications": sample_apps},
            None,
        ),
    )
    monkeypatch.setattr(
        api_client,
        "get_alerts",
        lambda institution_id=None, status=None, severity=None: ({"alerts": []}, None),
    )
    monkeypatch.setattr(
        api_client,
        "get_audit",
        lambda institution_id=None, limit=50: ({"entries": [], "count": 0}, None),
    )
    monkeypatch.setattr(
        api_client,
        "extract_application",
        lambda institution_id, dataset="clean": ({"institution_id": institution_id, "documents": {}}, None),
    )
    monkeypatch.setattr(
        api_client,
        "validate_application",
        lambda institution_id, dataset, reference_date, verify=False: (
            {
                "institution_id": institution_id,
                "overall_status": "clear",
                "findings": [],
                "severity_summary": {"info": 0, "warning": 0, "critical": 0},
                "reference_date": reference_date,
            },
            None,
        ),
    )
    monkeypatch.setattr(
        api_client,
        "verify_application",
        lambda institution_id, dataset, reference_date: (
            {"institution_id": institution_id, "source": "MOCK AUTHORITY (simulated)", "documents": {}},
            None,
        ),
    )
    monkeypatch.setattr(
        api_client,
        "get_reviews",
        lambda institution_id=None: ({"reviews": []}, None),
    )


def test_streamlit_app_smoke(monkeypatch):
    _mock_api(monkeypatch)

    at = AppTest.from_file(APP_PATH, default_timeout=10)
    at.run()
    assert not at.exception

    # Permanent advisory banner must be visible
    info_values = [el.value for el in at.info]
    assert any("AI-assisted decision support" in val for val in info_values)

    # Switch through other pages cleanly
    for target_page in ("Applications", "Application Detail", "Alerts", "Audit Trail", "Ask the Handbook"):
        at.sidebar.radio[0].set_value(target_page).run()
        assert not at.exception

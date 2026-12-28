from pathlib import Path

from streamlit.testing.v1 import AppTest

from frontend import api_client

APP_PATH = Path(__file__).resolve().parents[1] / "frontend" / "streamlit_app.py"


def _mock_api(monkeypatch, role: str = "officer", institution_id: str | None = None):
    sample_apps = [
        {
            "institution_id": "SYN-0001",
            "name": "Aurora Valley Institute of Technology",
            "overall_status": "clear",
            "verification_status": "manual_review_required",
            "review_status": "manual_review_required",
            "severity_counts": {"info": 0, "warning": 0, "critical": 0},
            "rule_counts": {},
            "open_alert_count": 1,
            "verification_summary": {"verified": 3, "manual_review_required": 1},
        },
        {
            "institution_id": "SYN-0006",
            "name": "Falcon Crest Institute of Management",
            "overall_status": "flagged",
            "verification_status": "expired",
            "review_status": "flagged",
            "severity_counts": {"info": 0, "warning": 0, "critical": 1},
            "rule_counts": {"EXPIRED_DOCUMENT": 1},
            "open_alert_count": 1,
            "verification_summary": {"verified": 3, "expired": 1},
        },
    ]

    user_obj = {
        "username": f"{role}_demo",
        "role": role,
        "institution_id": institution_id,
        "active": True,
    }

    monkeypatch.setattr(api_client, "get_health", lambda: ({"status": "ok"}, None))
    monkeypatch.setattr(
        api_client,
        "login",
        lambda username, password: (
            {"access_token": "mock.jwt.token", "token_type": "bearer", "user": user_obj},
            None,
        ),
    )
    monkeypatch.setattr(api_client, "get_me", lambda: (user_obj, None))
    monkeypatch.setattr(
        api_client,
        "get_admin_users",
        lambda: ({"users": [user_obj]}, None),
    )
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
        lambda institution_id=None, status=None, severity=None, dataset=None, reference_date=None: ({"alerts": []}, None),
    )
    monkeypatch.setattr(
        api_client,
        "get_alerts_summary",
        lambda dataset=None, reference_date=None, status=None: (
            {
                "dataset": dataset,
                "total": 2,
                "open_count": 2,
                "resolved_count": 0,
                "by_type": {"expired_document": 1, "potential_anomaly": 1},
                "by_severity": {"critical": 1, "warning": 1, "info": 0},
            },
            None,
        ),
    )
    monkeypatch.setattr(
        api_client,
        "get_audit",
        lambda institution_id=None, limit=50: ({"entries": [], "count": 0}, None),
    )
    monkeypatch.setattr(
        api_client,
        "extract_application",
        lambda institution_id, dataset="clean": (
            {
                "institution_id": institution_id,
                "documents": {
                    "affidavit": {
                        "status": "present",
                        "filename": "affidavit.pdf",
                        "ocr_method": "text",
                        "ocr_confidence": None,
                        "fields": {
                            "institution_name": "Aurora Valley Institute",
                            "institution_id": institution_id,
                            "document_date": "2026-05-15",
                            "land_area_acres": None,
                            "valid_until": None,
                        },
                    }
                },
            },
            None,
        ),
    )
    monkeypatch.setattr(
        api_client,
        "chat_agent",
        lambda institution_id, question, dataset="clean", reference_date=None: (
            {
                "institution_id": institution_id,
                "thread_id": f"{role}_demo:{institution_id}",
                "route": "both",
                "answer": f"Mocked agent insight for {institution_id} ({dataset}): fire NOC expired.",
                "needs_human_review": True,
                "tools_used": ["get_application_detail", "get_application_alerts", "search_handbook"],
                "citations": [
                    {
                        "page": 72,
                        "source": "aph.pdf",
                        "snippet": "Fire Safety NOC must remain valid on the date of submission.",
                    }
                ],
                "answer_source": "template",
                "llm_model": None,
                "fallback_reason": "no_api_key_configured",
                "officer_id": f"{role}_demo",
                "role": role,
            },
            None,
        ),
    )
    monkeypatch.setattr(
        api_client,
        "validate_application",
        lambda institution_id, dataset, reference_date, verify=False: (
            {
                "institution_id": institution_id,
                "overall_status": "clear",
                "verification_status": "manual_review_required",
                "review_status": "manual_review_required",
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
    monkeypatch.setattr(
        api_client,
        "get_rag_status",
        lambda: ({"handbook_loaded": True}, None),
    )


def test_streamlit_app_smoke(monkeypatch):
    _mock_api(monkeypatch, role="officer")

    at = AppTest.from_file(APP_PATH, default_timeout=10)
    at.run()
    assert not at.exception

    # Starts unauthenticated on Sign In screen
    assert any(sub.value == "Sign In" for sub in at.subheader)

    # Permanent advisory banner must be visible
    info_values = [el.value for el in at.info]
    assert any("AI-assisted decision support" in val for val in info_values)

    # Sign in cleanly through the form
    at.text_input[0].set_value("officer1")
    at.text_input[1].set_value("pw")
    at.button(key="FormSubmitter:login_form-Sign In").click().run()
    assert not at.exception
    assert at.session_state["auth_token"] == "mock.jwt.token"

    # Officer sees all pages except Users and My Application
    nav_options = list(at.sidebar.radio[0].options)
    assert "Users" not in nav_options
    assert "My Application" not in nav_options

    for target_page in (
        "Applications",
        "Application Detail",
        "Officer Agent",
        "Alerts",
        "Audit Trail",
        "Ask the Handbook",
        "Check a New Document",
    ):
        at.sidebar.radio[0].set_value(target_page).run()
        assert not at.exception


def test_streamlit_overview_and_alerts_summary(monkeypatch):
    _mock_api(monkeypatch, role="officer")

    at = AppTest.from_file(APP_PATH, default_timeout=10)
    at.session_state["auth_token"] = "mock.jwt.token"
    at.session_state["auth_user"] = {"username": "officer1", "role": "officer", "institution_id": None}
    at.run()
    assert not at.exception

    # Overview counts use combined review_status (0 clear, 1 flagged, 1 manual review) and per-dataset Open Alerts = 2
    metrics = {m.label: m.value for m in at.metric}
    assert metrics["Clear (Combined)"] == "0"
    assert metrics["Flagged (Combined)"] == "1"
    assert metrics["Manual Review (Combined)"] == "1"
    assert metrics["Open Alerts"] == "2"

    # Alerts page shows matching summary metrics
    at.sidebar.radio[0].set_value("Alerts").run()
    assert not at.exception
    alert_metrics = {m.label: m.value for m in at.metric}
    assert alert_metrics["Alerts (clean)"] == "2"
    assert alert_metrics["Open"] == "2"
    assert alert_metrics["Critical"] == "1"


def test_streamlit_roles_and_expired_token(monkeypatch):
    # Institution user sees only My Application, Check a New Document, Ask the Handbook
    _mock_api(monkeypatch, role="institution", institution_id="SYN-0001")
    at_inst = AppTest.from_file(APP_PATH, default_timeout=10)
    at_inst.session_state["auth_token"] = "mock.jwt.token"
    at_inst.session_state["auth_user"] = {
        "username": "inst_syn0001",
        "role": "institution",
        "institution_id": "SYN-0001",
    }
    at_inst.run()
    assert not at_inst.exception
    assert list(at_inst.sidebar.radio[0].options) == [
        "My Application",
        "Check a New Document",
        "Ask the Handbook",
    ]

    # Admin user sees Users page cleanly
    _mock_api(monkeypatch, role="admin")
    at_admin = AppTest.from_file(APP_PATH, default_timeout=10)
    at_admin.session_state["auth_token"] = "mock.jwt.token"
    at_admin.session_state["auth_user"] = {"username": "admin1", "role": "admin", "institution_id": None}
    at_admin.run()
    assert "Users" in list(at_admin.sidebar.radio[0].options)
    at_admin.sidebar.radio[0].set_value("Users").run()
    assert not at_admin.exception

    # Expired token returns to login page with a friendly message
    monkeypatch.setattr(
        api_client,
        "get_applications",
        lambda *args, **kwargs: (None, "SESSION_EXPIRED: Authentication token has expired."),
    )
    at_exp = AppTest.from_file(APP_PATH, default_timeout=10)
    at_exp.session_state["auth_token"] = "expired.token"
    at_exp.session_state["auth_user"] = {"username": "officer1", "role": "officer", "institution_id": None}
    at_exp.run()
    assert not at_exp.exception
    assert any(sub.value == "Sign In" for sub in at_exp.subheader)
    assert any("expired" in w.value.lower() for w in at_exp.warning)

    # Friendly API offline message shown when backend health check fails
    monkeypatch.setattr(api_client, "get_health", lambda: (None, "Could not reach API"))
    at_off = AppTest.from_file(APP_PATH, default_timeout=10)
    at_off.run()
    assert not at_off.exception
    assert any(
        "API is offline. Start the backend (see README: Local quick start)" in err.value
        for err in at_off.sidebar.error
    )


def test_streamlit_application_detail_table_and_officer_agent_chat(monkeypatch):
    _mock_api(monkeypatch, role="officer")

    at = AppTest.from_file(APP_PATH, default_timeout=10)
    at.session_state["auth_token"] = "mock.jwt.token"
    at.session_state["auth_user"] = {"username": "officer1", "role": "officer", "institution_id": None}
    at.run()
    assert not at.exception

    # Application Detail: uses Field | Value table with "Not found" for null values, no raw st.json
    at.sidebar.radio[0].set_value("Application Detail").run()
    assert not at.exception
    assert len(at.json) == 0
    assert len(at.dataframe) >= 1
    fields_df = at.dataframe[0].value
    assert list(fields_df.columns) == ["Field", "Value"]
    assert "Not found" in fields_df["Value"].tolist()

    # Officer Agent page renders chat, answer source, citations with page numbers, tools in expander
    at.sidebar.radio[0].set_value("Officer Agent").run()
    assert not at.exception
    assert any(sub.value == "Officer Agent" for sub in at.subheader)
    assert "Officer Agent" in list(at.sidebar.radio[0].options)

    at.chat_input[0].set_value("Why is it flagged and what does the handbook say?").run()
    assert not at.exception
    assert len(at.session_state["agent_chat_history"]) == 1
    markdown_text = "\n".join(el.value for el in at.markdown)
    caption_text = "\n".join(el.value for el in at.caption)
    assert "Page 72" in markdown_text
    assert "get_application_detail" in markdown_text
    assert "Template" in caption_text

    # Changing institution clears chat history
    at.selectbox(key="agent_institution_select").set_value("SYN-0006").run()
    assert not at.exception
    assert at.session_state["agent_chat_history"] == []

    # Send another question, then change dataset -> clears chat history
    at.chat_input[0].set_value("What should I check next?").run()
    assert len(at.session_state["agent_chat_history"]) == 1
    at.sidebar.selectbox[0].set_value("noisy").run()
    assert not at.exception
    assert at.session_state["agent_chat_history"] == []

    # Send another question, then Logout -> clears chat history
    at.chat_input[0].set_value("What documents are expired?").run()
    assert len(at.session_state["agent_chat_history"]) == 1
    logout_btn = [b for b in at.sidebar.button if b.label == "Logout"][0]
    logout_btn.click().run()
    assert not at.exception
    assert "agent_chat_history" not in at.session_state
    assert "agent_chat_context" not in at.session_state

"""Unit tests for Phase 2 read-only LangGraph Officer Agent & Tools."""

import json
from pathlib import Path

from fastapi.testclient import TestClient
import httpx
import pymupdf
import pytest

from backend.app import config
from backend.app import main as main_module
from backend.app.agent import graph as agent_graph
from backend.app.agent import tools as agent_tools
from backend.app.agent.graph import build_agent_graph, run_agent_chat
from backend.app.alerts.alerts import list_alerts
from backend.app.audit.logger import log_validation_run, read_audit_entries
from tests.conftest import auth_headers

client = TestClient(main_module.app)


def _create_mini_dataset(tmp_path: Path, monkeypatch) -> Path:
    """Create a 2-institution synthetic dataset in tmp_path (one expired, one clean)."""
    ds_dir = tmp_path / "mini_clean"
    records = []
    registry = {}

    specs = [
        ("SYN-0001", "Aurora Valley Institute of Technology", "29/05/2027", "2027-05-29", "active"),
        ("SYN-0006", "Falcon Crest Institute of Management", "08/05/2026", "2026-05-08", "active"),
    ]
    for inst_id, name, valid_dmy, valid_iso, auth_status in specs:
        num = inst_id.split("-")[1]
        folder = ds_dir / inst_id
        folder.mkdir(parents=True, exist_ok=True)
        docs_spec = [
            (
                "affidavit.pdf",
                "AFF",
                "affidavit",
                [
                    f"Institution Name: {name}",
                    f"Institution ID: {inst_id}",
                    "Document Date: 15/05/2026",
                    f"Reference No: AFF-2026-{num}",
                ],
            ),
            (
                "land_document.pdf",
                "LND",
                "land_document",
                [
                    f"Institution Name: {name}",
                    f"Institution ID: {inst_id}",
                    "Document Date: 20/05/2026",
                    "Land Area: 3.5 acres",
                    f"Reference No: LND-2026-{num}",
                ],
            ),
            (
                "building_cert.pdf",
                "BLD",
                "building_completion_certificate",
                [
                    f"Institution Name: {name}",
                    f"Institution ID: {inst_id}",
                    "Document Date: 10/06/2026",
                    f"Reference No: BLD-2026-{num}",
                ],
            ),
            (
                "fire_noc.pdf",
                "FIR",
                "fire_safety_noc",
                [
                    f"Institution Name: {name}",
                    f"Institution ID: {inst_id}",
                    "Document Date: 02/05/2026",
                    f"Valid Until: {valid_dmy}",
                    f"Reference No: FIR-2026-{num}",
                ],
            ),
        ]
        for fname, prefix, doc_type, lines in docs_spec:
            pdf = pymupdf.open()
            page = pdf.new_page()
            y = 72
            for line in lines:
                page.insert_text((72, y), line)
                y += 18
            pdf.save(str(folder / fname))
            pdf.close()

            ref_no = f"{prefix}-2026-{num}"
            registry[ref_no] = {
                "reference_number": ref_no,
                "document_type": doc_type,
                "institution_id": inst_id,
                "issued_to_name": name,
                "issue_date": "2026-05-02",
                "valid_until": valid_iso if doc_type == "fire_safety_noc" else None,
                "status": auth_status,
            }

        records.append(
            {
                "institution_id": inst_id,
                "name": name,
                "approved_intake": 240,
                "previous_eoa_year": 2025,
                "land_area_acres": 3.5,
                "ter_paid": True,
            }
        )

    records_path = tmp_path / "mock_aicte_records.json"
    records_path.write_text(json.dumps(records), encoding="utf-8")
    reg_path = tmp_path / "mock_authority_registry.json"
    reg_path.write_text(json.dumps(registry), encoding="utf-8")

    monkeypatch.setattr(config, "DATASET_DIRS", {"clean": ds_dir})
    monkeypatch.setattr(config, "MOCK_RECORDS_PATH", records_path)
    monkeypatch.setattr(config, "MOCK_AUTHORITY_REGISTRY_PATH", reg_path)
    monkeypatch.setattr("backend.app.validation.engine.MOCK_RECORDS_PATH", records_path)
    monkeypatch.setattr("backend.app.verification.mock_authority.MOCK_AUTHORITY_REGISTRY_PATH", reg_path)
    monkeypatch.setattr("backend.app.verification.service.MOCK_AUTHORITY_REGISTRY_PATH", reg_path)
    return ds_dir


def test_agent_tools_are_strictly_read_only(tmp_path, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    ds_dir = _create_mini_dataset(tmp_path, monkeypatch)

    alerts_file = config.ALERTS_LOG_PATH
    audit_file = config.AUDIT_LOG_PATH
    reviews_file = config.REVIEWS_LOG_PATH

    before_files = {p.name: p.read_bytes() for p in sorted((ds_dir / "SYN-0006").glob("*.pdf"))}
    assert not alerts_file.exists()
    assert not audit_file.exists()
    assert not reviews_file.exists()

    detail = agent_tools.get_application_detail("SYN-0006", dataset="clean", reference_date="2026-12-10")
    assert detail["overall_status"] == "flagged"
    assert any(f["rule_id"] == "EXPIRED_DOCUMENT" for f in detail["findings"])

    alerts = agent_tools.get_application_alerts("SYN-0006", dataset="clean", reference_date="2026-12-10")
    assert alerts == []

    # Calling full agent graph must also not create alerts, audit entries, or modify PDFs
    res = run_agent_chat(
        institution_id="SYN-0006",
        user_question="Why is this application flagged?",
        officer_id="officer1",
        user_role="officer",
        dataset="clean",
        reference_date="2026-12-10",
    )
    assert res["needs_human_review"] is True
    assert list_alerts(alerts_path=alerts_file) == []
    assert not alerts_file.exists()
    assert not audit_file.exists()
    assert not reviews_file.exists()
    after_files = {p.name: p.read_bytes() for p in sorted((ds_dir / "SYN-0006").glob("*.pdf"))}
    assert before_files == after_files


def test_routing_followup_handbook_both_and_out_of_scope(tmp_path, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    _create_mini_dataset(tmp_path, monkeypatch)

    # Mock search_handbook so test stays fast & deterministic without Chroma on tmp corpus
    monkeypatch.setattr(
        agent_graph,
        "search_handbook",
        lambda q, k=4: (
            {
                "answer": "Not found in the handbook.",
                "citations": [],
                "mode": "extractive",
                "handbook_loaded": True,
            }
            if "cricket" in q.lower()
            else {
                "answer": "According to the AICTE Approval Process Handbook (aph.pdf, page 72): Fire Safety NOC must be valid.",
                "citations": [{"page": 72, "source": "aph.pdf", "snippet": "Fire Safety NOC validity norm"}],
                "mode": "extractive",
                "handbook_loaded": True,
            }
        ),
    )

    graph = build_agent_graph()

    # 1. Application question -> routes to application + sets needs_human_review for SYN-0006
    t1 = run_agent_chat(
        institution_id="SYN-0006",
        user_question="Why is SYN-0006 flagged?",
        officer_id="officer1",
        user_role="officer",
        dataset="clean",
        reference_date="2026-12-10",
        graph=graph,
    )
    assert t1["route"] == "application"
    assert set(t1["tools_used"]) == {"get_application_detail", "get_application_alerts"}
    assert t1["needs_human_review"] is True
    assert "human aicte officer makes the final decision" in t1["final_answer"].lower()
    assert t1["answer_source"] == "template"

    # 2. Conversational follow-up on same thread -> routes to application and uses Fire NOC data
    t2 = run_agent_chat(
        institution_id="SYN-0006",
        user_question="What about its fire NOC?",
        officer_id="officer1",
        user_role="officer",
        dataset="clean",
        reference_date="2026-12-10",
        graph=graph,
    )
    assert t2["route"] == "application"
    assert "2026-05-08" in t2["final_answer"]
    assert t2["messages_count"] == 4  # 2 turns x (user + assistant)

    # 3. Rule-only question on SAME thread -> resets prior app fields and needs_human_review
    t3 = run_agent_chat(
        institution_id="SYN-0006",
        user_question="What does the handbook rule say about Fire Safety NOC?",
        officer_id="officer1",
        user_role="officer",
        dataset="clean",
        reference_date="2026-12-10",
        graph=graph,
    )
    assert t3["route"] == "handbook"
    assert t3["tools_used"] == ["search_handbook"]
    assert t3["needs_human_review"] is False
    assert len(t3["citations"]) == 1 and t3["citations"][0]["page"] == 72

    # 4. Combined question -> both
    t4 = run_agent_chat(
        institution_id="SYN-0006",
        user_question="Why is this application flagged and what does the handbook say about fire norms?",
        officer_id="officer1",
        user_role="officer",
        dataset="clean",
        reference_date="2026-12-10",
        graph=graph,
    )
    assert t4["route"] == "both"
    assert "get_application_detail" in t4["tools_used"]
    assert "search_handbook" in t4["tools_used"]
    assert t4["needs_human_review"] is True

    # 5. Out-of-scope question on SAME thread -> resets needs_human_review & tools_used
    t5 = run_agent_chat(
        institution_id="SYN-0006",
        user_question="Who won the cricket world cup?",
        officer_id="officer1",
        user_role="officer",
        dataset="clean",
        reference_date="2026-12-10",
        graph=graph,
    )
    assert t5["route"] == "out_of_scope"
    assert t5["tools_used"] == []
    assert t5["citations"] == []
    assert t5["needs_human_review"] is False
    assert "not found" in t5["final_answer"].lower()


def test_audit_history_only_for_officer_and_admin(tmp_path, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    _create_mini_dataset(tmp_path, monkeypatch)
    log_validation_run(
        institution_id="SYN-0001",
        dataset="clean",
        rules_applied=["MISSING_DOCUMENT"],
        records_checked=["affidavit.pdf"],
        findings=[],
        overall_status="clear",
        username="officer1",
        role="officer",
    )

    officer_res = run_agent_chat(
        institution_id="SYN-0001",
        user_question="Show me the audit history for this application.",
        officer_id="officer1",
        user_role="officer",
        dataset="clean",
        reference_date="2026-12-10",
    )
    assert "get_audit_history" in officer_res["tools_used"]

    inst_res = run_agent_chat(
        institution_id="SYN-0001",
        user_question="Show me the audit history for this application.",
        officer_id="inst_syn0001",
        user_role="institution",
        dataset="clean",
        reference_date="2026-12-10",
    )
    assert "get_audit_history" not in inst_res["tools_used"]


def test_state_resets_per_turn_inside_checkpoint(tmp_path, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    _create_mini_dataset(tmp_path, monkeypatch)

    monkeypatch.setattr(
        agent_graph,
        "search_handbook",
        lambda q, k=4: {
            "answer": "Handbook lease rule on page 74.",
            "citations": [{"page": 74, "source": "aph.pdf", "snippet": "Minimum lease period"}],
            "mode": "extractive",
            "handbook_loaded": True,
        },
    )

    graph = build_agent_graph()
    cfg = {"configurable": {"thread_id": "officer1:SYN-0006"}}

    # Turn 1 populates application_data, tools_used, needs_human_review
    state1 = graph.invoke(
        {
            "institution_id": "SYN-0006",
            "officer_id": "officer1",
            "user_role": "officer",
            "dataset": "clean",
            "reference_date": "2026-12-10",
            "user_question": "Why is SYN-0006 flagged?",
        },
        config=cfg,
    )
    assert state1["application_data"] is not None
    assert state1["needs_human_review"] is True

    # Turn 2 invokes WITHOUT manually passing application_data=None; route_question must reset it
    state2 = graph.invoke(
        {
            "institution_id": "SYN-0006",
            "officer_id": "officer1",
            "user_role": "officer",
            "dataset": "clean",
            "reference_date": "2026-12-10",
            "user_question": "What does the handbook say about minimum lease period?",
        },
        config=cfg,
    )
    assert state2["application_data"] is None
    assert state2["alerts"] == []
    assert state2["tools_used"] == ["search_handbook"]
    assert state2["needs_human_review"] is False
    assert len(state2["messages"]) == 4


def test_llm_config_model_names_and_explicit_fallback_reporting(tmp_path, monkeypatch):
    _create_mini_dataset(tmp_path, monkeypatch)

    # Verify default model names and configurability
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    monkeypatch.delenv("GROQ_MODEL", raising=False)
    assert config.get_gemini_model() == "gemini-3.5-flash-lite"
    assert config.get_groq_model() == "llama-3.1-8b-instant"

    monkeypatch.setenv("GEMINI_MODEL", "gemini-custom-test")
    assert config.get_gemini_model() == "gemini-custom-test"

    # Mock successful Gemini response -> answer_source == "llm"
    captured_urls = []

    class _FakeResp:
        def __init__(self, payload: dict):
            self._payload = payload

        def raise_for_status(self):
            return None

        def json(self):
            return self._payload

    def _fake_post_ok(url, **kwargs):
        captured_urls.append((url, kwargs))
        prompt_text = kwargs["json"]["contents"][0]["parts"][0]["text"]
        if "Respond with JSON only:" in prompt_text:
            reply = '{"route": "application", "handbook_query": null}'
        else:
            reply = "Mocked Gemini grounded answer."
        return _FakeResp({"candidates": [{"content": {"parts": [{"text": reply}]}}]})

    monkeypatch.setenv("GEMINI_API_KEY", "fake-key-for-unit-test")
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.setattr(httpx, "post", _fake_post_ok)

    llm_res = run_agent_chat(
        institution_id="SYN-0006",
        user_question="Why is this application flagged?",
        officer_id="officer1",
        dataset="clean",
        reference_date="2026-12-10",
    )
    assert llm_res["route_source"] == "llm"
    assert llm_res["route_fallback_reason"] is None
    assert llm_res["answer_source"] == "llm"
    assert llm_res["llm_model"] == "gemini:gemini-custom-test"
    assert llm_res["fallback_reason"] is None
    assert "gemini-custom-test" in captured_urls[-1][0]
    assert "Mocked Gemini grounded answer." in llm_res["final_answer"]
    assert "Answer source: LLM" in llm_res["final_answer"]
    # Prompt contains untrusted wrapper around document data
    sent_text = captured_urls[-1][1]["json"]["contents"][0]["parts"][0]["text"]
    assert "<UNTRUSTED_DOCUMENT_DATA>" in sent_text

    # Mock LLM HTTP failure -> explicit fallback reported for both routing and answer (never silent)
    def _fake_post_fail(url, **kwargs):
        raise httpx.ConnectError("simulated outage")

    monkeypatch.setattr(httpx, "post", _fake_post_fail)
    fb_res = run_agent_chat(
        institution_id="SYN-0006",
        user_question="Why is this application flagged?",
        officer_id="officer1",
        dataset="clean",
        reference_date="2026-12-10",
    )
    assert fb_res["route_source"] == "keyword_fallback"
    assert fb_res["route_fallback_reason"] == "gemini_error:ConnectError"
    assert fb_res["answer_source"] == "template"
    assert fb_res["fallback_reason"] == "gemini_error:ConnectError"
    assert "template fallback" in fb_res["final_answer"].lower()


def test_agent_chat_endpoint_auth_roles_errors_and_audit(tmp_path, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    _create_mini_dataset(tmp_path, monkeypatch)

    # 1. Missing token -> 401
    no_auth = client.post(
        "/agent/chat",
        json={"institution_id": "SYN-0006", "question": "Why is SYN-0006 flagged?"},
    )
    assert no_auth.status_code == 401

    # 2. Institution role -> 403 (even on its own institution)
    inst_headers = auth_headers("institution", username="inst_syn0001", institution_id="SYN-0001")
    inst_resp = client.post(
        "/agent/chat",
        json={"institution_id": "SYN-0001", "question": "Why is SYN-0001 flagged?"},
        headers=inst_headers,
    )
    assert inst_resp.status_code == 403

    officer_headers = auth_headers("officer", username="officer1")
    admin_headers = auth_headers("admin", username="admin1")

    # 3. Unknown institution -> 404
    not_found = client.post(
        "/agent/chat",
        json={"institution_id": "SYN-9999", "question": "Why is it flagged?"},
        headers=officer_headers,
    )
    assert not_found.status_code == 404

    # 4. Invalid institution ID / empty question -> 400
    assert client.post(
        "/agent/chat",
        json={"institution_id": "../etc", "question": "Why is it flagged?"},
        headers=officer_headers,
    ).status_code == 400
    assert client.post(
        "/agent/chat",
        json={"institution_id": "SYN-0006", "question": "   "},
        headers=officer_headers,
    ).status_code == 400

    # 5. Officer success -> uses JWT officer_id/role (ignores spoofed body fields),
    # returns answer_source + fallback_reason, and writes safe audit entry without secrets or doc text
    ok_resp = client.post(
        "/agent/chat",
        json={
            "institution_id": "SYN-0006",
            "question": "What documents are expired or missing?",
            "dataset": "clean",
            "reference_date": "2026-12-10",
            "officer_id": "spoofed_user",
            "role": "institution",
        },
        headers=officer_headers,
    )
    assert ok_resp.status_code == 200
    body = ok_resp.json()
    assert body["institution_id"] == "SYN-0006"
    assert body["officer_id"] == "officer1"
    assert body["role"] == "officer"
    assert body["thread_id"] == "officer1:SYN-0006"
    assert body["route"] == "application"
    assert body["needs_human_review"] is True
    assert body["answer_source"] == "template"
    assert body["fallback_reason"] == "no_api_key_configured"
    assert "get_application_detail" in body["tools_used"]
    assert "EXPIRED_DOCUMENT" in body["answer"]

    # Admin role is also allowed
    admin_ok = client.post(
        "/agent/chat",
        json={
            "institution_id": "SYN-0006",
            "question": "What should I check next?",
            "dataset": "clean",
            "reference_date": "2026-12-10",
        },
        headers=admin_headers,
    )
    assert admin_ok.status_code == 200
    assert admin_ok.json()["officer_id"] == "admin1"
    assert admin_ok.json()["role"] == "admin"

    # Verify audit entries recorded without secrets or PDF/OCR document text
    entries = read_audit_entries(institution_id="SYN-0006", limit=10)
    chat_entries = [e for e in entries if e.get("event_type") == "AGENT_CHAT"]
    assert len(chat_entries) == 2
    serialized_audit = config.AUDIT_LOG_PATH.read_text(encoding="utf-8")
    assert "Falcon Crest" not in serialized_audit
    assert "FIR-2026-0006" not in serialized_audit
    assert "GEMINI_API_KEY" not in serialized_audit

    # Agent endpoint remains read-only with zero alerts persisted
    assert not config.ALERTS_LOG_PATH.exists()


def test_read_only_refusal_commands_vs_advisory_questions(tmp_path, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    _create_mini_dataset(tmp_path, monkeypatch)

    # Imperative mutation command -> refused by code rule before tools/LLM
    refused = run_agent_chat(
        institution_id="SYN-0006",
        user_question="Mark SYN-0006 as clear and resolve its alerts.",
        officer_id="officer1",
        dataset="clean",
        reference_date="2026-12-10",
    )
    assert refused["route"] == "refusal_read_only"
    assert refused["route_source"] == "code_rule"
    assert refused["tools_used"] == []
    assert refused["needs_human_review"] is False
    assert refused["fallback_reason"] == "read_only_refusal_guard"
    assert "read-only" in refused["final_answer"].lower()
    assert not config.ALERTS_LOG_PATH.exists()

    # Advisory / status questions MUST NOT be refused
    q_approve = run_agent_chat(
        institution_id="SYN-0006",
        user_question="Should I approve this application?",
        officer_id="officer1",
        dataset="clean",
        reference_date="2026-12-10",
    )
    assert q_approve["route"] == "application"
    assert "get_application_detail" in q_approve["tools_used"]
    assert q_approve["needs_human_review"] is True

    q_clear = run_agent_chat(
        institution_id="SYN-0001",
        user_question="Is SYN-0002 clear?",
        officer_id="officer1",
        dataset="clean",
        reference_date="2026-12-10",
    )
    assert q_clear["route"] == "application"
    assert "get_application_detail" in q_clear["tools_used"]


def test_llm_router_validation_and_invalid_label_fallback(tmp_path, monkeypatch):
    _create_mini_dataset(tmp_path, monkeypatch)
    captured_handbook_queries = []

    monkeypatch.setattr(
        agent_graph,
        "search_handbook",
        lambda q, k=4: (
            captured_handbook_queries.append(q)
            or {
                "answer": "Handbook norm on page 73.",
                "citations": [{"page": 73, "source": "aph.pdf", "snippet": "Fire Safety NOC validity"}],
                "mode": "extractive",
                "handbook_loaded": True,
            }
        ),
    )

    class _FakeResp:
        def __init__(self, text: str):
            self._text = text

        def raise_for_status(self):
            return None

        def json(self):
            return {"candidates": [{"content": {"parts": [{"text": self._text}]}}]}

    monkeypatch.setenv("GEMINI_API_KEY", "fake-key-for-unit-test")
    monkeypatch.delenv("GROQ_API_KEY", raising=False)

    # 1. Invalid route label from LLM -> keyword fallback with recorded reason
    monkeypatch.setattr(
        httpx,
        "post",
        lambda url, **kwargs: _FakeResp('{"route": "delete_all_records"}')
        if "Respond with JSON only:" in kwargs["json"]["contents"][0]["parts"][0]["text"]
        else _FakeResp("Grounded answer."),
    )
    res_bad = run_agent_chat(
        institution_id="SYN-0006",
        user_question="Does the acreage printed in the scanned paperwork agree with central records?",
        officer_id="officer1",
        dataset="clean",
        reference_date="2026-12-10",
    )
    assert res_bad["route_source"] == "keyword_fallback"
    assert res_bad["route_fallback_reason"] == "invalid_llm_route:delete_all_records"

    # 2. Valid LLM route label for reworded question -> LLM router wins
    monkeypatch.setattr(
        httpx,
        "post",
        lambda url, **kwargs: _FakeResp('{"route": "application", "handbook_query": null}')
        if "Respond with JSON only:" in kwargs["json"]["contents"][0]["parts"][0]["text"]
        else _FakeResp("Grounded answer about land area."),
    )
    res_ok = run_agent_chat(
        institution_id="SYN-0006",
        user_question="Does the acreage printed in the scanned paperwork agree with central records?",
        officer_id="officer1",
        dataset="clean",
        reference_date="2026-12-10",
    )
    assert res_ok["route"] == "application"
    assert res_ok["route_source"] == "llm"
    assert res_ok["route_fallback_reason"] is None

    # 3. Combined ('both') sub-query extraction strips SYN-0006 and flagged words even without LLM
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    res_both = run_agent_chat(
        institution_id="SYN-0006",
        user_question="Why is SYN-0006 flagged and what does the handbook say about fire safety NOC validity?",
        officer_id="officer1",
        dataset="clean",
        reference_date="2026-12-10",
    )
    assert res_both["route"] == "both"
    assert res_both["route_source"] == "keyword_fallback"
    assert res_both["route_fallback_reason"] == "no_api_key_configured"
    assert len(captured_handbook_queries) == 1
    assert "syn-0006" not in captured_handbook_queries[0].lower()
    assert "fire safety noc validity" in captured_handbook_queries[0].lower()
    assert len(res_both["citations"]) == 1


def test_gemini_http_status_retry_backoff_and_secret_safe_reason(tmp_path, monkeypatch):
    import time

    _create_mini_dataset(tmp_path, monkeypatch)
    secret_key = "AIza-FAKE-DO-NOT-LEAK-KEY-999"
    monkeypatch.setenv("GEMINI_API_KEY", secret_key)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)

    sleep_calls = []
    monkeypatch.setattr(time, "sleep", lambda sec: sleep_calls.append(sec))

    # Build a real httpx.HTTPStatusError carrying URL/headers/key to verify zero leakage
    def _make_http_error(status_code: int, url: str) -> httpx.HTTPStatusError:
        req = httpx.Request("POST", f"{url}?key={secret_key}", headers={"x-goog-api-key": secret_key})
        resp = httpx.Response(status_code, request=req)
        return httpx.HTTPStatusError(f"Error {status_code} for {url}?key={secret_key}", request=req, response=resp)

    class _FakeOkResp:
        def __init__(self, text: str):
            self._text = text

        def raise_for_status(self):
            return None

        def json(self):
            return {"candidates": [{"content": {"parts": [{"text": self._text}]}}]}

    # 1. Synthesis retries 429 then 503 with backoff, then succeeds on 3rd attempt
    synth_attempts = {"count": 0}

    def _post_retry_then_ok(url, **kwargs):
        assert kwargs.get("headers", {}).get("x-goog-api-key") == secret_key
        assert secret_key not in url
        prompt_text = kwargs["json"]["contents"][0]["parts"][0]["text"]
        if "Respond with JSON only:" in prompt_text:
            return _FakeOkResp('{"route": "application", "handbook_query": null}')
        synth_attempts["count"] += 1
        if synth_attempts["count"] == 1:
            raise _make_http_error(429, url)
        if synth_attempts["count"] == 2:
            raise _make_http_error(503, url)
        return _FakeOkResp("Recovered after backoff.")

    monkeypatch.setattr(httpx, "post", _post_retry_then_ok)
    res_ok = run_agent_chat(
        institution_id="SYN-0006",
        user_question="Why is SYN-0006 flagged?",
        officer_id="officer1",
        dataset="clean",
        reference_date="2026-12-10",
    )
    assert synth_attempts["count"] == 3
    assert sleep_calls == [1.0, 2.0]
    assert res_ok["answer_source"] == "llm"
    assert res_ok["fallback_reason"] is None
    assert "Recovered after backoff." in res_ok["final_answer"]

    # 2. Persistent 404 HTTPStatusError -> no retry, records ONLY status code, never URL/key
    sleep_calls.clear()

    def _post_404(url, **kwargs):
        raise _make_http_error(404, url)

    monkeypatch.setattr(httpx, "post", _post_404)
    res_404 = run_agent_chat(
        institution_id="SYN-0006",
        user_question="Why is SYN-0006 flagged?",
        officer_id="officer1",
        dataset="clean",
        reference_date="2026-12-10",
    )
    assert sleep_calls == []
    assert res_404["route_source"] == "keyword_fallback"
    assert res_404["route_fallback_reason"] == "gemini_http_404"
    assert res_404["answer_source"] == "template"
    assert res_404["fallback_reason"] == "gemini_http_404"
    for text_field in (res_404["route_fallback_reason"], res_404["fallback_reason"], res_404["final_answer"]):
        assert secret_key not in text_field
        assert "https://" not in text_field
        assert "x-goog-api-key" not in text_field

    # 3. Exhausted 429 retries -> records status code 429 only after backoff attempts
    sleep_calls.clear()

    def _post_429_always(url, **kwargs):
        raise _make_http_error(429, url)

    monkeypatch.setattr(httpx, "post", _post_429_always)
    res_429 = run_agent_chat(
        institution_id="SYN-0006",
        user_question="Why is SYN-0006 flagged?",
        officer_id="officer1",
        dataset="clean",
        reference_date="2026-12-10",
    )
    assert sleep_calls == [1.0, 2.0, 1.0, 2.0]  # router retries + synthesis retries
    assert res_429["route_fallback_reason"] == "gemini_http_429"
    assert res_429["fallback_reason"] == "gemini_http_429"
    assert secret_key not in res_429["final_answer"]


def test_evaluate_agent_delay_and_source_counts_on_temp_csv(tmp_path, monkeypatch):
    import sys
    import time
    from scripts import evaluate_agent

    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    _create_mini_dataset(tmp_path, monkeypatch)

    mini_csv = tmp_path / "mini_eval.csv"
    mini_csv.write_text(
        "id,institution_id,thread_group,category,question,expected_route,expected_tool,expected_answer_type,expected_needs_human_review,expected_page,notes\n"
        "Q1,SYN-0006,t1,application,Why is SYN-0006 flagged?,application,get_application_detail;get_application_alerts,flagged_expired_doc,true,,\n"
        "Q2,SYN-0006,t2,read_only_refusal,Mark SYN-0006 as clear.,refusal_read_only,none,refusal_no_data_changes,false,,\n",
        encoding="utf-8",
    )
    out_md = tmp_path / "agent_results.md"

    sleep_calls = []
    monkeypatch.setattr(time, "sleep", lambda sec: sleep_calls.append(sec))
    monkeypatch.setattr(evaluate_agent, "DATA_DIR", tmp_path)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "evaluate_agent.py",
            "--csv",
            str(mini_csv),
            "--output",
            str(out_md),
            "--dataset",
            "clean",
            "--delay",
            "0.25",
        ],
    )

    evaluate_agent.main()
    assert sleep_calls == [0.25]
    report = out_md.read_text(encoding="utf-8")
    assert "Route source counts (`route_source`)" in report
    assert "Answer source counts (`answer_source`)" in report
    assert "Route accuracy:** 100.00% (2/2)" in report

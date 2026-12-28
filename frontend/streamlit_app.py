from collections import Counter
from pathlib import Path
import sys

from dotenv import load_dotenv
import pandas as pd
import streamlit as st

# Ensure repo root is importable when launched via `streamlit run frontend/streamlit_app.py`
_REPO_ROOT = Path(__file__).resolve().parents[1]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

# Load .env with override=False so real environment variables always win
load_dotenv(_REPO_ROOT / ".env", override=False)

from frontend import api_client  # noqa: E402

MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB

ADVISORY_BANNER = (
    "AI-assisted decision support. Findings are potential issues that need human "
    "verification. Final decisions rest with AICTE officials."
)

STATUS_EXPLANATION_CAPTION = (
    "Status guide: Document Validation checks PDF completeness, dates, and mock AICTE records; "
    "Authority Verification shows the worst document status from MOCK AUTHORITY (simulated); "
    "Combined Review merges both (revoked, mismatch, or expired -> FLAGGED; "
    "not found, unavailable, or pending -> MANUAL REVIEW REQUIRED) and drives Overview counts."
)

OFFICER_PAGES = [
    "Overview",
    "Applications",
    "Application Detail",
    "Officer Agent",
    "Alerts",
    "Audit Trail",
    "Ask the Handbook",
    "Check a New Document",
]
ADMIN_PAGES = OFFICER_PAGES + ["Users"]
INSTITUTION_PAGES = [
    "My Application",
    "Check a New Document",
    "Ask the Handbook",
]


def _pages_for_role(role: str) -> list[str]:
    if role == "admin":
        return ADMIN_PAGES
    if role == "officer":
        return OFFICER_PAGES
    if role == "institution":
        return INSTITUTION_PAGES
    return []


def _clear_auth_session(notice: str | None = None) -> None:
    st.session_state.pop("auth_token", None)
    st.session_state.pop("auth_user", None)
    st.session_state.pop("nav_page", None)
    st.session_state.pop("agent_chat_history", None)
    st.session_state.pop("agent_chat_context", None)
    api_client.set_auth_token(None)
    if notice:
        st.session_state["auth_notice"] = notice


def _handle_api_error(err: str | None) -> bool:
    """Show friendly error or redirect back to Login when session token expires."""
    if not err:
        return False
    if err.startswith("SESSION_EXPIRED:"):
        _clear_auth_session("Your session has expired or is invalid. Please log in again.")
        st.rerun()
        return True
    st.error(err)
    return True

REVIEW_DECISIONS = [
    "confirmed_issue",
    "dismissed",
    "needs_inspection",
    "needs_more_evidence",
]


def status_label(status: str) -> str:
    """Return a colour + text label for application or verification statuses."""
    mapping = {
        "clear": "🟢 CLEAR",
        "verified": "🟢 VERIFIED",
        "flagged": "🔴 FLAGGED",
        "mismatch_detected": "🔴 MISMATCH DETECTED",
        "expired": "🔴 EXPIRED",
        "manual_review_required": "🟡 MANUAL REVIEW REQUIRED",
        "verification_pending": "🔵 VERIFICATION PENDING",
        "source_unavailable": "🟡 SOURCE UNAVAILABLE",
        "open": "🔴 OPEN",
        "resolved": "🟢 RESOLVED",
    }
    return mapping.get(status, f"⚪ {status.upper()}")


def severity_label(severity: str) -> str:
    """Return a colour + text label for finding/alert severity."""
    mapping = {
        "critical": "🔴 CRITICAL",
        "warning": "🟠 WARNING",
        "info": "🔵 INFO",
    }
    return mapping.get(severity, f"⚪ {severity.upper()}")


def _load_applications(dataset: str, ref_date: str) -> tuple[list[dict], str | None]:
    refresh = st.session_state.pop("force_refresh", False)
    data, err = api_client.get_applications(dataset, ref_date, refresh=refresh)
    if err or not data:
        return [], err
    return data.get("applications", []), None


def render_overview(dataset: str, ref_date: str) -> None:
    st.subheader("Overview")
    apps, err = _load_applications(dataset, ref_date)
    if _handle_api_error(err):
        return

    if not apps:
        st.info("No applications returned for the selected dataset.")
        return

    total_apps = len(apps)
    review_statuses = [a.get("review_status") or a["overall_status"] for a in apps]
    clear_count = sum(1 for s in review_statuses if s == "clear")
    flagged_count = sum(1 for s in review_statuses if s == "flagged")
    manual_count = sum(1 for s in review_statuses if s == "manual_review_required")
    open_alerts = sum(a.get("open_alert_count", 0) for a in apps)

    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Applications", total_apps)
    c2.metric("Clear (Combined)", clear_count)
    c3.metric("Flagged (Combined)", flagged_count)
    c4.metric("Manual Review (Combined)", manual_count)
    c5.metric("Open Alerts", open_alerts)
    st.caption(STATUS_EXPLANATION_CAPTION)

    col_left, col_right = st.columns(2)

    with col_left:
        st.markdown("**Combined Review Status Distribution**")
        status_counts = Counter(review_statuses)
        status_df = pd.DataFrame(
            [{"Status": k, "Count": status_counts.get(k, 0)} for k in ("clear", "flagged", "manual_review_required")]
        ).set_index("Status")
        st.bar_chart(status_df)

    with col_right:
        st.markdown("**Findings by Rule Type**")
        rule_totals: Counter = Counter()
        for app in apps:
            for rule_id, count in app.get("rule_counts", {}).items():
                rule_totals[rule_id] += count
        if rule_totals:
            rule_df = pd.DataFrame(
                [{"Rule": k, "Count": v} for k, v in rule_totals.most_common()]
            ).set_index("Rule")
            st.bar_chart(rule_df)
        else:
            st.info("No findings recorded for this dataset.")

    st.markdown("**Top 10 Applications Needing Attention**")
    st.caption(
        "Ranked by Combined Review status, severity counts, and open alerts. "
        "Verification results come from MOCK AUTHORITY (simulated)."
    )

    def _attention_score(app: dict) -> tuple[int, int, int]:
        sev = app.get("severity_counts", {})
        rev = app.get("review_status") or app["overall_status"]
        rev_rank = 2 if rev == "flagged" else (1 if rev == "manual_review_required" else 0)
        return (
            rev_rank,
            sev.get("critical", 0) * 10 + sev.get("warning", 0) * 3 + app.get("open_alert_count", 0),
            sev.get("info", 0),
        )

    top_apps = sorted(apps, key=_attention_score, reverse=True)[:10]
    table_rows = [
        {
            "Institution ID": a["institution_id"],
            "Name": a["name"],
            "Document Validation": status_label(a["overall_status"]),
            "Authority Verification": status_label(a.get("verification_status", "verification_pending")),
            "Combined Review": status_label(a.get("review_status") or a["overall_status"]),
            "Critical": a.get("severity_counts", {}).get("critical", 0),
            "Warning": a.get("severity_counts", {}).get("warning", 0),
            "Open Alerts": a.get("open_alert_count", 0),
            "Mock Verification (simulated)": ", ".join(
                f"{k}: {v}" for k, v in sorted(a.get("verification_summary", {}).items())
            ),
        }
        for a in top_apps
    ]
    st.dataframe(pd.DataFrame(table_rows), use_container_width=True, hide_index=True)


def render_applications(dataset: str, ref_date: str) -> None:
    st.subheader("Applications")
    apps, err = _load_applications(dataset, ref_date)
    if _handle_api_error(err):
        return

    st.caption(STATUS_EXPLANATION_CAPTION)
    f1, f2, f3 = st.columns(3)
    status_filter = f1.selectbox(
        "Filter by Combined Review Status",
        ["all", "clear", "flagged", "manual_review_required"],
    )
    sev_filter = f2.selectbox(
        "Has Severity",
        ["all", "critical", "warning", "info"],
    )
    search_text = f3.text_input("Search ID or Name", "")

    filtered = apps
    if status_filter != "all":
        filtered = [
            a for a in filtered if (a.get("review_status") or a["overall_status"]) == status_filter
        ]
    if sev_filter != "all":
        filtered = [
            a for a in filtered if a.get("severity_counts", {}).get(sev_filter, 0) > 0
        ]
    if search_text.strip():
        needle = search_text.strip().lower()
        filtered = [
            a
            for a in filtered
            if needle in a["institution_id"].lower() or needle in a["name"].lower()
        ]

    st.write(f"Showing {len(filtered)} of {len(apps)} applications")
    if not filtered:
        st.info("No matching applications.")
        return

    df = pd.DataFrame(
        [
            {
                "Institution ID": a["institution_id"],
                "Name": a["name"],
                "Document Validation": status_label(a["overall_status"]),
                "Authority Verification": status_label(a.get("verification_status", "verification_pending")),
                "Combined Review": status_label(a.get("review_status") or a["overall_status"]),
                "Critical": a.get("severity_counts", {}).get("critical", 0),
                "Warning": a.get("severity_counts", {}).get("warning", 0),
                "Info": a.get("severity_counts", {}).get("info", 0),
                "Open Alerts": a.get("open_alert_count", 0),
            }
            for a in filtered
        ]
    )
    st.dataframe(df, use_container_width=True, hide_index=True)

    selected_id = st.selectbox(
        "Select an institution to inspect",
        [a["institution_id"] for a in filtered],
    )
    if st.button("Open Application Detail"):
        st.session_state["selected_institution"] = selected_id
        st.session_state["nav_page"] = "Application Detail"
        st.rerun()


def _render_institution_detail_view(
    inst_id: str,
    dataset: str,
    ref_date: str,
    allow_review_write: bool,
) -> None:
    extract_data, ext_err = api_client.extract_application(inst_id, dataset=dataset)
    val_data, val_err = api_client.validate_application(inst_id, dataset, ref_date, verify=False)
    ver_data, ver_err = api_client.verify_application(inst_id, dataset, ref_date)
    rev_data, rev_err = api_client.get_reviews(inst_id)

    for err in (ext_err, val_err, ver_err, rev_err):
        _handle_api_error(err)

    if val_data:
        val_overall = val_data["overall_status"]
        ver_status = (
            val_data.get("verification_status")
            or (ver_data or {}).get("verification_status")
            or "verification_pending"
        )
        review_status = (
            val_data.get("review_status")
            or (ver_data or {}).get("review_status")
            or val_overall
        )
        st.markdown(f"### {inst_id}")
        s1, s2, s3 = st.columns(3)
        s1.markdown(f"**Document Validation**\n\n{status_label(val_overall)}")
        s2.markdown(f"**Authority Verification (MOCK)**\n\n{status_label(ver_status)}")
        s3.markdown(f"**Combined Review**\n\n{status_label(review_status)}")
        sev = val_data.get("severity_summary", {})
        st.caption(
            f"Reference Date: {val_data.get('reference_date')} | "
            f"Critical: {sev.get('critical', 0)} | "
            f"Warning: {sev.get('warning', 0)} | "
            f"Info: {sev.get('info', 0)} — {STATUS_EXPLANATION_CAPTION}"
        )

    st.markdown("### Documents & Mock Authority Verification")
    st.info("Badge: **MOCK AUTHORITY (simulated)** — demonstration only; not a real government API.")

    docs = (extract_data or {}).get("documents", {})
    ver_docs = (ver_data or {}).get("documents", {})
    doc_ids = list(docs.keys()) or list(ver_docs.keys())

    for doc_id in doc_ids:
        doc_info = docs.get(doc_id, {})
        ver_info = ver_docs.get(doc_id, {})
        ver_status = ver_info.get("status", "verification_pending")
        with st.expander(f"{doc_id} — {status_label(ver_status)}", expanded=True):
            c_left, c_right = st.columns(2)
            with c_left:
                st.markdown("**Extracted Fields**")
                if doc_info.get("status") == "missing":
                    st.warning("Potential missing document.")
                else:
                    st.write(
                        f"File: `{doc_info.get('filename')}` | "
                        f"OCR Method: `{doc_info.get('ocr_method')}` | "
                        f"OCR Confidence: `{doc_info.get('ocr_confidence')}`"
                    )
                    fields = doc_info.get("fields", {})
                    if not fields:
                        st.info("No extracted fields available.")
                    else:
                        field_rows = [
                            {
                                "Field": fname,
                                "Value": "Not found" if (fval is None or fval == "") else str(fval),
                            }
                            for fname, fval in fields.items()
                        ]
                        st.dataframe(pd.DataFrame(field_rows), use_container_width=True, hide_index=True)
            with c_right:
                st.markdown(f"**{ver_info.get('source', 'MOCK AUTHORITY (simulated)')}**")
                st.write(f"Status: {status_label(ver_status)} | Attempts: `{ver_info.get('attempts', 0)}`")
                if ver_info.get("message"):
                    st.caption(ver_info["message"])
                compared = ver_info.get("compared_fields", {})
                if compared:
                    comp_rows = [
                        {
                            "Field": fname,
                            "Extracted Value": comp.get("extracted"),
                            "Authority Value": comp.get("authority"),
                            "Match": "YES" if comp.get("match") else "NO (Needs Verification)",
                        }
                        for fname, comp in compared.items()
                    ]
                    st.dataframe(pd.DataFrame(comp_rows), use_container_width=True, hide_index=True)

    st.markdown("### Findings & Officer Review")
    findings = (val_data or {}).get("findings", [])
    prior_reviews = (rev_data or {}).get("reviews", [])

    if not findings:
        st.success("No potential anomalies flagged by the checklist rules.")
    else:
        for sev_group in ("critical", "warning", "info"):
            group_findings = [f for f in findings if f.get("severity") == sev_group]
            if not group_findings:
                continue
            st.markdown(f"#### {severity_label(sev_group)} ({len(group_findings)})")
            for idx, finding in enumerate(group_findings):
                rule_id = finding.get("rule_id", "")
                doc_id = finding.get("document_id")
                finding_key = f"{inst_id}_{rule_id}_{doc_id}_{sev_group}_{idx}"
                ev = finding.get("evidence", {})

                with st.container(border=True):
                    st.markdown(
                        f"**{rule_id}** | {severity_label(sev_group)} | "
                        f"{status_label(finding.get('status', ''))} | Document: `{doc_id}`"
                    )
                    st.write(finding.get("message", ""))
                    st.caption(
                        f"Evidence — Extracted: `{ev.get('extracted_value')}` | "
                        f"Expected: `{ev.get('expected_value')}` | "
                        f"Source File: `{ev.get('source_file')}` | Page: `{ev.get('page')}`"
                    )
                    if finding.get("handbook_reference"):
                        st.info(f"Handbook Reference: {finding['handbook_reference']}")

                    matching_reviews = [
                        r
                        for r in prior_reviews
                        if r.get("rule_id") == rule_id and r.get("document_id") == doc_id
                    ]
                    if matching_reviews:
                        st.markdown("**Prior Reviews:**")
                        for r in matching_reviews:
                            st.write(
                                f"- `{r['decision']}` by **{r['reviewer']}** ({r['timestamp']}): {r['comment']}"
                            )

                    if allow_review_write:
                        auth_user = st.session_state.get("auth_user") or {}
                        with st.form(key=f"review_form_{finding_key}"):
                            decision = st.selectbox("Decision", REVIEW_DECISIONS, key=f"dec_{finding_key}")
                            st.caption(f"Reviewer identity recorded as: `{auth_user.get('username', '')}`")
                            comment = st.text_area("Comment (max 500 chars)", max_chars=500, key=f"com_{finding_key}")
                            submitted = st.form_submit_button("Submit Review")
                            if submitted:
                                if len(comment.strip()) > 500:
                                    st.error("Comment must not exceed 500 characters.")
                                else:
                                    _, post_err = api_client.post_review(
                                        institution_id=inst_id,
                                        decision=decision,
                                        comment=comment.strip(),
                                        rule_id=rule_id,
                                        document_id=doc_id,
                                    )
                                    if not _handle_api_error(post_err):
                                        st.success("Review recorded.")
                                        st.rerun()


def render_application_detail(dataset: str, ref_date: str) -> None:
    st.subheader("Application Detail")
    inst_ids = [f"SYN-{i:04d}" for i in range(1, 21)]
    apps, apps_err = _load_applications(dataset, ref_date)
    if apps_err:
        _handle_api_error(apps_err)
    elif apps:
        inst_ids = [a["institution_id"] for a in apps]

    default_inst = st.session_state.get("selected_institution", inst_ids[0])
    default_idx = inst_ids.index(default_inst) if default_inst in inst_ids else 0
    inst_id = st.selectbox("Institution ID", inst_ids, index=default_idx)
    st.session_state["selected_institution"] = inst_id
    _render_institution_detail_view(inst_id, dataset, ref_date, allow_review_write=True)


def _format_answer_source(turn: dict) -> str:
    src = turn.get("answer_source", "template")
    label = "LLM" if src == "llm" else "Template"
    if turn.get("llm_model"):
        label += f" (`{turn['llm_model']}`)"
    if turn.get("fallback_reason"):
        label += f" — {turn['fallback_reason']}"
    return label


def render_officer_agent(dataset: str, ref_date: str) -> None:
    st.subheader("Officer Agent")
    auth_user = st.session_state.get("auth_user") or {}
    if auth_user.get("role") not in ("officer", "admin"):
        st.error("Officer Agent is available to officer and admin accounts only.")
        return

    st.caption(
        "Read-only AI decision support grounded in validation findings, alerts, audit history, "
        "and the AICTE handbook. Final decisions stay with AICTE officials."
    )

    inst_ids = [f"SYN-{i:04d}" for i in range(1, 21)]
    apps, apps_err = _load_applications(dataset, ref_date)
    if apps_err:
        if _handle_api_error(apps_err):
            return
    elif apps:
        inst_ids = [a["institution_id"] for a in apps]

    default_inst = st.session_state.get("selected_institution", inst_ids[0])
    default_idx = inst_ids.index(default_inst) if default_inst in inst_ids else 0
    inst_id = st.selectbox(
        "Institution ID",
        inst_ids,
        index=default_idx,
        key="agent_institution_select",
    )
    st.session_state["selected_institution"] = inst_id

    # Clear chat history automatically whenever institution or dataset changes
    current_context = (inst_id, dataset)
    if st.session_state.get("agent_chat_context") != current_context:
        st.session_state["agent_chat_context"] = current_context
        st.session_state["agent_chat_history"] = []

    history: list[dict] = st.session_state.setdefault("agent_chat_history", [])
    if not history:
        st.info(
            f"Ask a question about `{inst_id}` (`{dataset}` dataset) — e.g. why it is flagged, "
            "which documents are expired or missing, what to check next, or what the handbook says."
        )

    for turn in history:
        with st.chat_message("user"):
            st.write(turn.get("question", ""))
        with st.chat_message("assistant"):
            if turn.get("needs_human_review"):
                st.warning(
                    "Human Review Required — potential issues detected. "
                    "The human officer makes the final decision."
                )
            st.write(turn.get("answer", ""))
            source_text = _format_answer_source(turn)
            st.caption(f"Answer source: {source_text}")
            with st.expander("Citations & Tools Used", expanded=False):
                st.write(f"**Answer source:** {source_text}")
                tools = turn.get("tools_used") or []
                st.write("**Tools used:** " + (", ".join(f"`{t}`" for t in tools) if tools else "None"))
                citations = turn.get("citations") or []
                if citations:
                    st.markdown("**Handbook citations:**")
                    for cit in citations:
                        st.write(
                            f"- **Page {cit.get('page')}** (`{cit.get('source')}`): {cit.get('snippet')}"
                        )
                else:
                    st.write("**Handbook citations:** None")

    prompt = st.chat_input(
        "Ask about flags, expired/missing documents, next checks, or handbook rules (max 500 chars)..."
    )
    if prompt is not None:
        cleaned = prompt.strip()
        if not cleaned:
            st.warning("Please enter a question.")
            return
        if len(cleaned) > 500:
            st.error("Question exceeds maximum length of 500 characters.")
            return

        data, err = api_client.chat_agent(
            institution_id=inst_id,
            question=cleaned,
            dataset=dataset,
            reference_date=ref_date,
        )
        if _handle_api_error(err) or not data:
            return

        history.append(
            {
                "question": cleaned,
                "answer": data.get("answer", ""),
                "route": data.get("route", ""),
                "needs_human_review": bool(data.get("needs_human_review", False)),
                "tools_used": list(data.get("tools_used") or []),
                "citations": list(data.get("citations") or []),
                "answer_source": data.get("answer_source", "template"),
                "llm_model": data.get("llm_model"),
                "fallback_reason": data.get("fallback_reason"),
            }
        )
        st.rerun()


def render_my_application(dataset: str, ref_date: str, institution_id: str) -> None:
    st.subheader(f"My Application ({institution_id})")
    _render_institution_detail_view(institution_id, dataset, ref_date, allow_review_write=False)

    st.markdown("### Alerts for My Institution")
    alerts_data, alerts_err = api_client.get_alerts(
        institution_id=institution_id,
        dataset=dataset,
        reference_date=ref_date,
    )
    if _handle_api_error(alerts_err):
        return
    alerts = (alerts_data or {}).get("alerts", [])
    if not alerts:
        st.info("No alerts recorded for your institution.")
    else:
        for alert in alerts:
            st.write(
                f"- {severity_label(alert.get('severity', 'info'))} | `{alert.get('type')}` | "
                f"{status_label(alert.get('status', 'open'))}: {alert.get('message', '')}"
            )


def render_alerts(dataset: str, ref_date: str) -> None:
    st.subheader("Alerts")
    st.caption(f"Showing alerts for dataset `{dataset}` and reference date `{ref_date}`.")

    if st.button("Generate alerts"):
        gen_data, gen_err = api_client.generate_alerts(dataset, ref_date)
        if not _handle_api_error(gen_err):
            created = (gen_data or {}).get("created_count", 0)
            st.success(f"Generated {created} new alert(s) for `{dataset}` ({ref_date}).")

    summary_data, sum_err = api_client.get_alerts_summary(
        dataset=dataset,
        reference_date=ref_date,
    )
    if sum_err:
        if sum_err.startswith("SESSION_EXPIRED:"):
            _handle_api_error(sum_err)
            return
        st.warning(f"Alert summary unavailable: {sum_err}")
    elif summary_data:
        by_sev = summary_data.get("by_severity", {})
        s1, s2, s3, s4, s5, s6 = st.columns(6)
        s1.metric(f"Alerts ({dataset})", summary_data.get("total", 0))
        s2.metric("Open", summary_data.get("open_count", 0))
        s3.metric("Resolved", summary_data.get("resolved_count", 0))
        s4.metric("Critical", by_sev.get("critical", 0))
        s5.metric("Warning", by_sev.get("warning", 0))
        s6.metric("Info", by_sev.get("info", 0))

        by_type = summary_data.get("by_type", {})
        if by_type:
            type_df = pd.DataFrame(
                [{"Alert Type": k, "Count": v} for k, v in sorted(by_type.items())]
            )
            st.dataframe(type_df, use_container_width=True, hide_index=True)

    c1, c2, c3 = st.columns(3)
    inst_filter = c1.text_input("Institution ID (optional, e.g. SYN-0001)", "").strip().upper()
    status_filter = c2.selectbox("Status", ["all", "open", "resolved"])
    sev_filter = c3.selectbox("Severity", ["all", "critical", "warning", "info"])

    data, err = api_client.get_alerts(
        institution_id=inst_filter or None,
        status=status_filter,
        severity=sev_filter,
        dataset=dataset,
        reference_date=ref_date,
    )
    if _handle_api_error(err):
        return

    alerts = (data or {}).get("alerts", [])
    if not alerts:
        st.info("No alerts match the selected filters.")
        return

    for alert in alerts:
        with st.container(border=True):
            col_a, col_b = st.columns([4, 1])
            with col_a:
                st.markdown(
                    f"**{alert.get('institution_id')}** | `{alert.get('type')}` | "
                    f"{severity_label(alert.get('severity', 'info'))} | "
                    f"{status_label(alert.get('status', 'open'))}"
                )
                st.write(alert.get("message", ""))
                st.caption(
                    f"Dataset: `{alert.get('dataset')}` | Reference Date: `{alert.get('reference_date')}` | "
                    f"Alert ID: `{alert.get('id')}` | Created: {alert.get('created_at')}"
                )
            with col_b:
                if alert.get("status") == "open":
                    if st.button("Resolve", key=f"resolve_{alert['id']}"):
                        _, res_err = api_client.resolve_alert(alert["id"])
                        if not _handle_api_error(res_err):
                            st.success("Alert resolved.")
                            st.rerun()


def render_audit_trail() -> None:
    st.subheader("Audit Trail")
    c1, c2 = st.columns(2)
    inst_filter = c1.text_input("Filter by Institution ID (optional)", "").strip()
    limit = c2.number_input("Max Entries", min_value=1, max_value=200, value=50)

    data, err = api_client.get_audit(institution_id=inst_filter or None, limit=int(limit))
    if _handle_api_error(err):
        return

    entries = (data or {}).get("entries", [])
    if not entries:
        st.info("No audit entries found.")
        return

    rows = [
        {
            "Timestamp": e.get("timestamp"),
            "Username": e.get("username"),
            "Role": e.get("role"),
            "Institution ID": e.get("institution_id"),
            "Dataset": e.get("dataset"),
            "Status": e.get("overall_status"),
            "Rules Applied": ", ".join(e.get("rules_applied", [])),
            "Records Checked": ", ".join(e.get("records_checked", [])),
            "Findings Count": len(e.get("findings", [])),
        }
        for e in entries
    ]
    st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)


def render_ask_handbook() -> None:
    st.subheader("Ask the Handbook")
    rag_state, status_err = api_client.get_rag_status()
    if status_err and status_err.startswith("SESSION_EXPIRED:"):
        _handle_api_error(status_err)
        return
    if rag_state and not rag_state.get("handbook_loaded", True):
        st.warning(
            "Handbook not loaded. The RAG index has not been built because no handbook PDF was "
            "provided. Place an AICTE handbook PDF in `data/handbook/` and ask an admin to reindex."
        )

    question = st.text_input("Ask a question about the AICTE Approval Process Handbook (max 500 chars):")
    c1, c2 = st.columns(2)
    retriever = c1.selectbox("Retriever", ["hybrid", "bm25", "vector"])
    mode = c2.selectbox("Mode", ["extractive", "llm"])

    if st.button("Ask Handbook"):
        if not question.strip():
            st.warning("Please enter a question.")
            return
        if len(question.strip()) > 500:
            st.error("Question exceeds 500 characters.")
            return

        data, err = api_client.ask_rag(question.strip(), mode=mode, retriever=retriever)
        if _handle_api_error(err):
            return

        answer = (data or {}).get("answer", "")
        citations = (data or {}).get("citations", [])
        if data and not data.get("handbook_loaded", True):
            st.warning(answer or "Handbook not loaded.")
        elif "Not found in the handbook" in answer and not citations:
            st.warning("Not found in the handbook.")
        else:
            st.success(answer)
            st.markdown("**Citations:**")
            for cit in citations:
                st.write(f"- **Page {cit.get('page')}** (`{cit.get('source')}`): {cit.get('snippet')}")


def render_upload_check() -> None:
    st.subheader("Check a New Document")
    uploaded = st.file_uploader("Upload a PDF document (max 10 MB, 40 pages)", type=["pdf"])
    if uploaded is None:
        return

    if not uploaded.name.lower().endswith(".pdf"):
        st.error("Only PDF files (.pdf) are allowed.")
        return

    file_bytes = uploaded.getvalue()
    if len(file_bytes) > MAX_UPLOAD_BYTES:
        st.error("File exceeds the 10 MB maximum size limit.")
        return

    if st.button("Extract Text & Check OCR"):
        data, err = api_client.extract_uploaded_pdf(uploaded.name, file_bytes)
        if _handle_api_error(err):
            return

        st.success(f"Processed `{data.get('filename')}` ({data.get('total_pages')} page(s)).")
        for page in data.get("pages", []):
            with st.expander(
                f"Page {page.get('page')} | Method: {page.get('method')} | Confidence: {page.get('confidence')}",
                expanded=True,
            ):
                st.text(page.get("text", ""))


def render_users() -> None:
    st.subheader("Users (Read-Only)")
    data, err = api_client.get_admin_users()
    if _handle_api_error(err):
        return
    users = (data or {}).get("users", [])
    if not users:
        st.info("No users found.")
        return
    st.dataframe(pd.DataFrame(users), use_container_width=True, hide_index=True)


def render_login() -> None:
    st.subheader("Sign In")
    notice = st.session_state.pop("auth_notice", None)
    if notice:
        st.warning(notice)

    with st.form("login_form"):
        username = st.text_input("Username")
        password = st.text_input("Password", type="password")
        submitted = st.form_submit_button("Sign In")
        if submitted:
            if not username.strip() or not password:
                st.error("Please enter both username and password.")
                return
            data, err = api_client.login(username.strip(), password)
            if err or not data:
                st.error(err or "Invalid username or password")
                return
            st.session_state["auth_token"] = data["access_token"]
            st.session_state["auth_user"] = data["user"]
            api_client.set_auth_token(data["access_token"])
            st.rerun()


def main() -> None:
    st.set_page_config(page_title="AICTE Officer Decision-Support Dashboard", layout="wide")
    st.title("AICTE Application Validation Dashboard")
    st.info(ADVISORY_BANNER)

    token = st.session_state.get("auth_token")
    api_client.set_auth_token(token)
    auth_user = st.session_state.get("auth_user")

    with st.sidebar:
        st.header("Controls")
        health, health_err = api_client.get_health()
        if health_err or not health or health.get("status") != "ok":
            st.error("API is offline. Start the backend (see README: Local quick start)")
        else:
            st.success("🟢 API Online")

        if not token or not auth_user:
            st.info("Not signed in.")
        else:
            st.markdown(f"**User:** `{auth_user.get('username')}`")
            st.markdown(f"**Role:** `{auth_user.get('role')}`")
            if auth_user.get("institution_id"):
                st.markdown(f"**Institution:** `{auth_user.get('institution_id')}`")
            if st.button("Logout"):
                _clear_auth_session("Signed out.")
                st.rerun()

            dataset = st.selectbox("Dataset", ["clean", "noisy", "holdout"], index=0)
            ref_date = st.text_input("Reference Date (YYYY-MM-DD)", value="2026-12-10")
            if st.button("Refresh Data"):
                st.session_state["force_refresh"] = True
                st.rerun()

            allowed_pages = _pages_for_role(auth_user.get("role", ""))
            if allowed_pages and st.session_state.get("nav_page") not in allowed_pages:
                st.session_state["nav_page"] = allowed_pages[0]
            page = st.radio("Navigation", allowed_pages, key="nav_page")

    if not token or not auth_user:
        render_login()
        return

    if page == "Overview":
        render_overview(dataset, ref_date)
    elif page == "Applications":
        render_applications(dataset, ref_date)
    elif page == "Application Detail":
        render_application_detail(dataset, ref_date)
    elif page == "Officer Agent":
        render_officer_agent(dataset, ref_date)
    elif page == "My Application":
        render_my_application(dataset, ref_date, auth_user.get("institution_id", ""))
    elif page == "Alerts":
        render_alerts(dataset, ref_date)
    elif page == "Audit Trail":
        render_audit_trail()
    elif page == "Ask the Handbook":
        render_ask_handbook()
    elif page == "Check a New Document":
        render_upload_check()
    elif page == "Users":
        render_users()


if __name__ == "__main__":
    main()

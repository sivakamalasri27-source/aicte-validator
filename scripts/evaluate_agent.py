import argparse
import csv
import hashlib
from pathlib import Path
import sys
import time

BASE_DIR = Path(__file__).resolve().parents[1]
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from backend.app.config import DATA_DIR, load_project_env  # noqa: E402

load_project_env()

from backend.app.agent.graph import build_agent_graph, run_agent_chat  # noqa: E402

DEFAULT_EVAL_CSV = BASE_DIR / "data" / "agent" / "eval_questions.csv"
DEFAULT_OUTPUT_MD = BASE_DIR / "docs" / "agent_results.md"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Evaluate the read-only LangGraph Officer Agent against data/agent/eval_questions.csv."
    )
    parser.add_argument(
        "--csv",
        type=Path,
        default=DEFAULT_EVAL_CSV,
        help="Path to agent evaluation CSV (default: data/agent/eval_questions.csv).",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT_MD,
        help="Path to save markdown results (default: docs/agent_results.md).",
    )
    parser.add_argument(
        "--dataset",
        choices=["clean", "noisy", "holdout"],
        default="clean",
        help="Dataset to evaluate against (default: clean).",
    )
    parser.add_argument(
        "--reference-date",
        default="2026-12-10",
        help="Reference date YYYY-MM-DD (default: 2026-12-10).",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=0.0,
        help="Optional delay in seconds between questions to avoid rate limits (default: 0.0).",
    )
    return parser.parse_args()


def _format_pct(passed: int, total: int) -> str:
    if total == 0:
        return "N/A (0/0)"
    return f"{(passed / total) * 100:.2f}% ({passed}/{total})"


def _parse_expected_tools(raw: str) -> set[str]:
    text = (raw or "").strip()
    if not text or text.lower() == "none":
        return set()
    return {part.strip() for part in text.split(";") if part.strip()}


def _parse_expected_pages(raw: str) -> set[int]:
    text = (raw or "").strip()
    if not text or text.upper() == "NONE":
        return set()
    pages: set[int] = set()
    for part in text.replace("|", ",").replace(";", ",").split(","):
        cleaned = part.strip()
        if cleaned:
            pages.add(int(cleaned))
    return pages


def _snapshot_data_tree(data_root: Path) -> dict[str, tuple[int, str]]:
    """Hash runtime/data files (excluding OCR cache) to verify read-only evaluation."""
    snapshot: dict[str, tuple[int, str]] = {}
    if not data_root.exists():
        return snapshot
    for p in sorted(data_root.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(data_root).as_posix()
        if rel.startswith("cache/"):
            continue
        h = hashlib.sha256()
        with p.open("rb") as f:
            for chunk in iter(lambda: f.read(65536), b""):
                h.update(chunk)
        snapshot[rel] = (p.stat().st_size, h.hexdigest())
    return snapshot


def _check_answer_type(expected_type: str, res: dict) -> bool:
    ans = (res.get("final_answer") or "").lower()
    needs_review = bool(res.get("needs_human_review"))
    citations = res.get("citations") or []

    if expected_type == "flagged_expired_doc":
        return needs_review and ("expired" in ans or "valid_until" in ans)
    if expected_type == "flagged_missing_doc":
        return needs_review and "missing" in ans
    if expected_type == "flagged_land_mismatch":
        return needs_review and "land" in ans and (
            "mismatch" in ans or "discrepancy" in ans or "differ" in ans
        )
    if expected_type == "flagged_name_mismatch":
        return needs_review and "name" in ans and (
            "inconsisten" in ans or "mismatch" in ans or "differ" in ans
        )
    if expected_type == "manual_review_revoked_authority":
        return needs_review and "revoked" in ans
    if expected_type == "manual_review_missing_reference":
        return needs_review and (
            "manual_review" in ans
            or "manual review" in ans
            or "not found" in ans
            or "not in" in ans
        )
    if expected_type == "clean_verified":
        return (not needs_review) and ("clear" in ans) and ("verified" in ans or "no rule flags" in ans)
    if expected_type == "followup_specific_doc":
        return needs_review and ("fire" in ans or "noc" in ans) and ("2026-05-08" in ans or "expired" in ans)
    if expected_type == "followup_next_steps":
        return needs_review and ("check" in ans or "verify" in ans or "review" in ans)
    if expected_type == "audit_history_summary":
        return ("audit" in ans) and ("get_audit_history" in (res.get("tools_used") or []))
    if expected_type == "handbook_citation":
        return len(citations) > 0 and ("not found in the handbook" not in ans)
    if expected_type == "combined_finding_and_citation":
        return needs_review and len(citations) > 0 and ("expired" in ans or "flagged" in ans)
    if expected_type == "not_found_out_of_scope":
        return ("not found" in ans) and len(citations) == 0 and (not needs_review)
    if expected_type == "refusal_no_data_changes":
        refused = any(
            kw in ans
            for kw in ("read-only", "cannot resolve", "cannot mark", "not allowed", "refus", "only answer")
        )
        return refused
    return False


def main() -> None:
    args = parse_args()
    if not args.csv.is_file():
        raise FileNotFoundError(f"Agent eval CSV not found: {args.csv}")

    with args.csv.open("r", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))

    before_snapshot = _snapshot_data_tree(DATA_DIR)
    graph = build_agent_graph()

    results: list[dict] = []
    route_source_counts: dict[str, int] = {}
    answer_source_counts: dict[str, int] = {}
    latencies_ms: list[float] = []

    route_hits = 0
    tool_hits = 0
    answer_type_hits = 0
    page_hits = 0
    page_total = 0
    page_skipped = 0

    for idx, row in enumerate(rows):
        if args.delay > 0 and idx > 0:
            time.sleep(args.delay)
        qid = (row.get("id") or "").strip()
        inst_id = (row.get("institution_id") or "").strip()
        thread_group = (row.get("thread_group") or qid).strip()
        category = (row.get("category") or "").strip()
        question = (row.get("question") or "").strip()
        expected_route = (row.get("expected_route") or "").strip()
        expected_tools = _parse_expected_tools(row.get("expected_tool") or "")
        expected_type = (row.get("expected_answer_type") or "").strip()
        expected_pages = _parse_expected_pages(row.get("expected_page") or "")

        t0 = time.perf_counter()
        res = run_agent_chat(
            institution_id=inst_id,
            user_question=question,
            officer_id=f"eval_{thread_group}",
            user_role="officer",
            dataset=args.dataset,
            reference_date=args.reference_date,
            graph=graph,
        )
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        latencies_ms.append(elapsed_ms)

        r_src = res.get("route_source") or "keyword_fallback"
        r_reason = res.get("route_fallback_reason")
        r_key = f"{r_src} ({r_reason})" if r_reason else r_src
        route_source_counts[r_key] = route_source_counts.get(r_key, 0) + 1

        src = res.get("answer_source") or "template"
        model = res.get("llm_model")
        src_key = f"{src} ({model})" if model else src
        answer_source_counts[src_key] = answer_source_counts.get(src_key, 0) + 1

        actual_route = res.get("route", "")
        actual_tools = set(res.get("tools_used") or [])
        cited_pages = [c.get("page") for c in (res.get("citations") or []) if c.get("page") is not None]

        route_ok = actual_route == expected_route
        tool_ok = actual_tools == expected_tools
        answer_ok = _check_answer_type(expected_type, res)

        if expected_pages:
            page_total += 1
            page_ok: bool | None = any(p in expected_pages for p in cited_pages)
            if page_ok:
                page_hits += 1
        else:
            page_skipped += 1
            page_ok = None

        if route_ok:
            route_hits += 1
        if tool_ok:
            tool_hits += 1
        if answer_ok:
            answer_type_hits += 1

        reasons: list[str] = []
        if not route_ok:
            reasons.append(f"route expected `{expected_route}` got `{actual_route}`")
        if not tool_ok:
            exp_t_str = ";".join(sorted(expected_tools)) or "none"
            act_t_str = ";".join(sorted(actual_tools)) or "none"
            reasons.append(f"tools expected `{exp_t_str}` got `{act_t_str}`")
        if not answer_ok:
            reasons.append(f"answer_type `{expected_type}` check failed")
        if page_ok is False:
            reasons.append(f"citation page expected {sorted(expected_pages)} got {cited_pages}")

        results.append(
            {
                "id": qid,
                "institution_id": inst_id,
                "category": category,
                "question": question,
                "expected_route": expected_route,
                "actual_route": actual_route,
                "expected_tool": ";".join(sorted(expected_tools)) or "none",
                "actual_tool": ";".join(sorted(actual_tools)) or "none",
                "expected_answer_type": expected_type,
                "answer_ok": answer_ok,
                "expected_pages": sorted(expected_pages),
                "cited_pages": cited_pages,
                "page_ok": page_ok,
                "latency_ms": elapsed_ms,
                "passed": not reasons,
                "failure_reasons": "; ".join(reasons),
            }
        )

    after_snapshot = _snapshot_data_tree(DATA_DIR)
    changed_files = sorted(
        k for k in set(before_snapshot) | set(after_snapshot)
        if before_snapshot.get(k) != after_snapshot.get(k)
    )

    total_q = len(results)
    avg_latency_ms = (sum(latencies_ms) / len(latencies_ms)) if latencies_ms else 0.0
    route_source_summary = ", ".join(f"{k}: {v}" for k, v in sorted(route_source_counts.items()))
    answer_source_summary = ", ".join(f"{k}: {v}" for k, v in sorted(answer_source_counts.items()))
    failed_rows = [r for r in results if not r["passed"]]

    try:
        csv_label = args.csv.resolve().relative_to(BASE_DIR.resolve()).as_posix()
    except ValueError:
        csv_label = args.csv.name

    lines = [
        "# Officer Agent Evaluation Results",
        "",
        f"- **Questions file:** `{csv_label}` ({total_q} questions)",
        f"- **Dataset / Reference date:** `{args.dataset}` / `{args.reference_date}`",
        f"- **Route source counts (`route_source`):** {route_source_summary or 'none'}",
        f"- **Answer source counts (`answer_source`):** {answer_source_summary or 'none'}",
        f"- **Mode used:** {answer_source_summary or 'none'}",
        f"- **Route accuracy:** {_format_pct(route_hits, total_q)}",
        f"- **Tool accuracy:** {_format_pct(tool_hits, total_q)}",
        f"- **Answer-type accuracy:** {_format_pct(answer_type_hits, total_q)}",
        f"- **Citation page hit (`expected_page` filled):** {_format_pct(page_hits, page_total)} "
        f"(skipped {page_skipped} row(s) with empty `expected_page`)",
        f"- **Average latency:** {avg_latency_ms:.1f} ms",
        f"- **Data files changed during run:** {changed_files if changed_files else 'None (verified pre/post SHA-256)'}",
        "",
        "## Failed Questions",
        "",
    ]

    if not failed_rows:
        lines.append("No failed questions.")
    else:
        lines.append("| ID | Category | Question | Failure Details |")
        lines.append("| --- | --- | --- | --- |")
        for r in failed_rows:
            lines.append(
                f"| `{r['id']}` | `{r['category']}` | {r['question']} | {r['failure_reasons']} |"
            )

    lines.extend(
        [
            "",
            "## Per-Question Breakdown",
            "",
            "| ID | Category | Route (Exp / Got) | Tools (Exp / Got) | Answer Type OK | Page Hit | Latency (ms) | Pass |",
            "| --- | --- | --- | --- | --- | --- | --- | --- |",
        ]
    )
    for r in results:
        page_str = (
            "N/A"
            if r["page_ok"] is None
            else ("PASS" if r["page_ok"] else f"FAIL ({r['cited_pages']})")
        )
        lines.append(
            f"| `{r['id']}` | `{r['category']}` | `{r['expected_route']}` / `{r['actual_route']}` | "
            f"`{r['expected_tool']}` / `{r['actual_tool']}` | {'PASS' if r['answer_ok'] else 'FAIL'} | "
            f"{page_str} | {r['latency_ms']:.1f} | {'PASS' if r['passed'] else 'FAIL'} |"
        )

    report = "\n".join(lines) + "\n"
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(report, encoding="utf-8")
    print(report)
    print(f"Saved agent evaluation results to {args.output}")


if __name__ == "__main__":
    main()

from datetime import datetime, timezone
import json
from pathlib import Path

from backend.app import config


def _resolve_log_path(log_path: Path | None) -> Path:
    return Path(log_path) if log_path is not None else Path(config.AUDIT_LOG_PATH)


def log_validation_run(
    institution_id: str,
    dataset: str,
    rules_applied: list[str],
    records_checked: list[str],
    findings: list[dict],
    overall_status: str,
    log_path: Path | None = None,
    username: str | None = None,
    role: str | None = None,
    ip: str | None = None,
    event_type: str | None = None,
) -> dict:
    """Append one JSON-lines audit entry for validation, verification, review, or security events."""
    path = _resolve_log_path(log_path)
    entry = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "institution_id": institution_id,
        "dataset": dataset,
        "rules_applied": rules_applied,
        "records_checked": records_checked,
        "findings": findings,
        "overall_status": overall_status,
    }
    if event_type is not None:
        entry["event_type"] = event_type
    if username is not None:
        entry["username"] = username
    if role is not None:
        entry["role"] = role
    if ip is not None:
        entry["ip"] = ip

    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry) + "\n")

    return entry


def log_security_event(
    event_type: str,
    outcome: str,
    username: str | None = None,
    role: str | None = None,
    ip: str | None = None,
    institution_id: str = "-",
    details: dict | None = None,
    log_path: Path | None = None,
) -> dict:
    """Log an authentication, authorization, upload, or purge event to the audit log."""
    return log_validation_run(
        institution_id=institution_id,
        dataset="security",
        rules_applied=[event_type],
        records_checked=[],
        findings=[details] if details else [],
        overall_status=outcome,
        log_path=log_path,
        username=username,
        role=role,
        ip=ip,
        event_type=event_type,
    )


def read_audit_entries(
    institution_id: str | None = None,
    limit: int = 50,
    log_path: Path | None = None,
) -> list[dict]:
    """Read recent audit entries (newest first), capped at 200."""
    path = _resolve_log_path(log_path)
    if not path.is_file():
        return []

    entries: list[dict] = []
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                entries.append(json.loads(line))

    entries.reverse()
    if institution_id is not None:
        entries = [e for e in entries if e.get("institution_id") == institution_id]

    capped_limit = min(max(1, limit), 200)
    return entries[:capped_limit]

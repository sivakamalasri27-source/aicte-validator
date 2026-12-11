from datetime import datetime, timezone
import json
from pathlib import Path

from backend.app.config import AUDIT_LOG_PATH


def log_validation_run(
    institution_id: str,
    dataset: str,
    rules_applied: list[str],
    records_checked: list[str],
    findings: list[dict],
    overall_status: str,
    log_path: Path = AUDIT_LOG_PATH,
) -> dict:
    """Append one JSON-lines audit entry for a validation, verification, or review action."""
    entry = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "institution_id": institution_id,
        "dataset": dataset,
        "rules_applied": rules_applied,
        "records_checked": records_checked,
        "findings": findings,
        "overall_status": overall_status,
    }

    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry) + "\n")

    return entry


def read_audit_entries(
    institution_id: str | None = None,
    limit: int = 50,
    log_path: Path = AUDIT_LOG_PATH,
) -> list[dict]:
    """Read recent audit entries (newest first), capped at 200."""
    path = Path(log_path)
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

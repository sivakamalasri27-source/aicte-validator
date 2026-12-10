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
    """Append one JSON-lines audit entry for a validation run."""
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

from datetime import datetime, timezone
import json
from pathlib import Path
import uuid

from backend.app.config import ALERTS_LOG_PATH

# Map validation rule IDs to alert types
RULE_TO_ALERT_TYPE = {
    "MISSING_DOCUMENT": "missing_document",
    "EXPIRED_DOCUMENT": "expired_document",
    "EXPIRING_SOON": "expiring_soon",
    "VERIFICATION_PENDING": "verification_pending",
    "VERIFICATION_FAILED": "potential_anomaly",
    "LAND_AREA_MISMATCH": "potential_anomaly",
    "LAND_BELOW_MINIMUM": "potential_anomaly",
    "NAME_INCONSISTENT": "potential_anomaly",
    "ID_INCONSISTENT": "potential_anomaly",
    "SUSPICIOUS_VALUE": "potential_anomaly",
    "LOW_CONFIDENCE_EXTRACTION": "low_confidence_extraction",
}


def _load_alerts(alerts_path: Path = ALERTS_LOG_PATH) -> list[dict]:
    """Read all stored alerts from alerts.jsonl."""
    path = Path(alerts_path)
    if not path.is_file():
        return []
    alerts: list[dict] = []
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                alerts.append(json.loads(line))
    return alerts


def _save_alerts(alerts: list[dict], alerts_path: Path = ALERTS_LOG_PATH) -> None:
    """Rewrite alerts.jsonl cleanly."""
    path = Path(alerts_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for alert in alerts:
            f.write(json.dumps(alert) + "\n")


def _resolve_alert_type(finding: dict) -> str | None:
    """Map a validation finding dict to an alert type string."""
    rule_id = finding.get("rule_id")
    if rule_id == "VERIFICATION_PENDING":
        ver = (finding.get("evidence") or {}).get("verification") or {}
        if ver.get("status") == "source_unavailable":
            return "source_unavailable"
        return "verification_pending"
    return RULE_TO_ALERT_TYPE.get(rule_id)


def generate_alerts_from_validation(
    validation_result: dict,
    alerts_path: Path = ALERTS_LOG_PATH,
) -> list[dict]:
    """
    Generate and store open alerts from a validation result, suppressing
    duplicate open alerts for the same (institution_id, type, document_id).
    """
    institution_id = validation_result.get("institution_id", "")
    existing = _load_alerts(alerts_path)
    open_keys = {
        (a.get("institution_id"), a.get("type"), a.get("document_id"))
        for a in existing
        if a.get("status") == "open"
    }

    created: list[dict] = []
    for finding in validation_result.get("findings", []):
        alert_type = _resolve_alert_type(finding)
        if not alert_type:
            continue

        doc_id = finding.get("document_id")
        dedup_key = (institution_id, alert_type, doc_id)
        if dedup_key in open_keys:
            continue

        alert = {
            "id": uuid.uuid4().hex[:12],
            "institution_id": institution_id,
            "document_id": doc_id,
            "type": alert_type,
            "severity": finding.get("severity", "warning"),
            "message": finding.get("message", ""),
            "created_at": datetime.now(timezone.utc).isoformat(),
            "status": "open",
        }
        open_keys.add(dedup_key)
        created.append(alert)
        existing.append(alert)

    if created:
        _save_alerts(existing, alerts_path)

    return created


def list_alerts(
    institution_id: str | None = None,
    status: str | None = None,
    severity: str | None = None,
    alerts_path: Path = ALERTS_LOG_PATH,
) -> list[dict]:
    """Return alerts filtered optionally by institution_id, status, and severity."""
    alerts = _load_alerts(alerts_path)
    if institution_id is not None:
        alerts = [a for a in alerts if a.get("institution_id") == institution_id]
    if status is not None:
        alerts = [a for a in alerts if a.get("status") == status]
    if severity is not None:
        alerts = [a for a in alerts if a.get("severity") == severity]
    return alerts


def resolve_alert(
    alert_id: str,
    alerts_path: Path = ALERTS_LOG_PATH,
) -> dict | None:
    """Mark an alert as resolved and persist the update."""
    alerts = _load_alerts(alerts_path)
    updated: dict | None = None
    for alert in alerts:
        if alert.get("id") == alert_id:
            alert["status"] = "resolved"
            updated = alert
            break
    if updated is None:
        return None
    _save_alerts(alerts, alerts_path)
    return updated

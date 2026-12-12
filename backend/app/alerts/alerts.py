from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
import uuid

from backend.app import config

ALERTS_LOG_PATH = config.ALERTS_LOG_PATH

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


def _resolve_alerts_path(alerts_path: Path | None) -> Path:
    return Path(alerts_path) if alerts_path is not None else Path(ALERTS_LOG_PATH)


def _load_alerts(alerts_path: Path | None = None) -> list[dict]:
    """Read all stored alerts from alerts.jsonl."""
    path = _resolve_alerts_path(alerts_path)
    if not path.is_file():
        return []
    alerts: list[dict] = []
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                alerts.append(json.loads(line))
    return alerts


def _save_alerts(alerts: list[dict], alerts_path: Path | None = None) -> None:
    """Rewrite alerts.jsonl cleanly."""
    path = _resolve_alerts_path(alerts_path)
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


def _normalize_date_str(value: object) -> str | None:
    if value is None:
        return None
    if hasattr(value, "isoformat"):
        return value.isoformat()
    text = str(value).strip()
    return text or None


def _append_deduped_alerts(
    candidates: list[dict],
    alerts_path: Path | None = None,
) -> list[dict]:
    """Store candidate alerts, skipping duplicate open alerts for (dataset, reference_date, institution_id, type, document_id)."""
    if not candidates:
        return []

    existing = _load_alerts(alerts_path)
    open_keys = {
        (
            a.get("dataset"),
            a.get("reference_date"),
            a.get("institution_id"),
            a.get("type"),
            a.get("document_id"),
        )
        for a in existing
        if a.get("status") == "open"
    }

    created: list[dict] = []
    for cand in candidates:
        dataset_val = cand.get("dataset")
        ref_date_val = _normalize_date_str(cand.get("reference_date"))
        dedup_key = (
            dataset_val,
            ref_date_val,
            cand.get("institution_id"),
            cand.get("type"),
            cand.get("document_id"),
        )
        if dedup_key in open_keys:
            continue

        alert = {
            "id": uuid.uuid4().hex[:12],
            "dataset": dataset_val,
            "reference_date": ref_date_val,
            "institution_id": cand.get("institution_id", ""),
            "document_id": cand.get("document_id"),
            "type": cand.get("type"),
            "severity": cand.get("severity", "warning"),
            "message": cand.get("message", ""),
            "created_at": datetime.now(timezone.utc).isoformat(),
            "status": "open",
        }
        open_keys.add(dedup_key)
        created.append(alert)
        existing.append(alert)

    if created:
        _save_alerts(existing, alerts_path)

    return created


def build_validation_alert_candidates(
    validation_result: dict,
    dataset: str | None = None,
    reference_date: str | None = None,
) -> list[dict]:
    """Build candidate alert dicts from a validation result without persisting them."""
    institution_id = validation_result.get("institution_id", "")
    dataset_val = dataset or validation_result.get("dataset")
    ref_date_val = _normalize_date_str(
        reference_date or validation_result.get("reference_date")
    )
    candidates: list[dict] = []
    for finding in validation_result.get("findings", []):
        alert_type = _resolve_alert_type(finding)
        if not alert_type:
            continue
        candidates.append(
            {
                "dataset": dataset_val,
                "reference_date": ref_date_val,
                "institution_id": institution_id,
                "document_id": finding.get("document_id"),
                "type": alert_type,
                "severity": finding.get("severity", "warning"),
                "message": finding.get("message", ""),
            }
        )
    return candidates


def generate_alerts_from_validation(
    validation_result: dict,
    alerts_path: Path | None = None,
    dataset: str | None = None,
    reference_date: str | None = None,
) -> list[dict]:
    """Generate and store deduplicated open alerts from a validation result."""
    candidates = build_validation_alert_candidates(
        validation_result,
        dataset=dataset,
        reference_date=reference_date,
    )
    return _append_deduped_alerts(candidates, alerts_path=alerts_path)


def build_verification_alert_candidates(
    verification_result: dict,
    dataset: str | None = None,
    reference_date: str | None = None,
) -> list[dict]:
    """Build candidate alert dicts from a mock verification result without persisting them."""
    institution_id = verification_result.get("institution_id", "")
    dataset_val = dataset or verification_result.get("dataset")
    ref_date_val = _normalize_date_str(
        reference_date or verification_result.get("reference_date")
    )
    candidates: list[dict] = []

    for doc_id, doc_res in verification_result.get("documents", {}).items():
        status = doc_res.get("status")
        if status == "verified":
            continue
        if status == "mismatch_detected":
            is_revoked = doc_res.get("authority_status") == "revoked"
            alert_type = "potential_anomaly"
            severity = "critical" if is_revoked else "warning"
        elif status == "expired":
            alert_type = "expired_document"
            severity = "critical"
        elif status == "verification_pending":
            alert_type = "verification_pending"
            severity = "info"
        elif status == "source_unavailable":
            alert_type = "source_unavailable"
            severity = "info"
        elif status == "manual_review_required":
            msg_lower = doc_res.get("message", "").lower()
            if "ocr confidence" in msg_lower or "reference number missing" in msg_lower:
                alert_type = "low_confidence_extraction"
            else:
                alert_type = "potential_anomaly"
            severity = "warning"
        else:
            continue

        candidates.append(
            {
                "dataset": dataset_val,
                "reference_date": ref_date_val,
                "institution_id": institution_id,
                "document_id": doc_id,
                "type": alert_type,
                "severity": severity,
                "message": doc_res.get("message", ""),
            }
        )

    return candidates


def generate_alerts_from_verification(
    verification_result: dict,
    alerts_path: Path | None = None,
    dataset: str | None = None,
    reference_date: str | None = None,
) -> list[dict]:
    """Generate and store deduplicated open alerts from a mock verification result."""
    candidates = build_verification_alert_candidates(
        verification_result,
        dataset=dataset,
        reference_date=reference_date,
    )
    return _append_deduped_alerts(candidates, alerts_path=alerts_path)


def list_alerts(
    institution_id: str | None = None,
    status: str | None = None,
    severity: str | None = None,
    dataset: str | None = None,
    reference_date: str | None = None,
    alerts_path: Path | None = None,
) -> list[dict]:
    """Return alerts filtered optionally by dataset, reference_date, institution_id, status, and severity."""
    alerts = _load_alerts(alerts_path)
    if dataset is not None:
        alerts = [a for a in alerts if a.get("dataset") == dataset]
    if reference_date is not None:
        norm_ref = _normalize_date_str(reference_date)
        alerts = [a for a in alerts if a.get("reference_date") == norm_ref]
    if institution_id is not None:
        norm_id = institution_id.strip().upper()
        if norm_id:
            alerts = [
                a for a in alerts if str(a.get("institution_id", "")).upper() == norm_id
            ]
    if status is not None:
        alerts = [a for a in alerts if a.get("status") == status]
    if severity is not None:
        alerts = [a for a in alerts if a.get("severity") == severity]
    return alerts


def purge_legacy_alerts(alerts_path: Path | None = None) -> int:
    """Remove alerts missing dataset or reference_date metadata; return count purged."""
    alerts = _load_alerts(alerts_path)
    kept = [
        a
        for a in alerts
        if a.get("dataset") and a.get("reference_date")
    ]
    removed = len(alerts) - len(kept)
    if removed > 0:
        _save_alerts(kept, alerts_path)
    return removed


def resolve_alert(
    alert_id: str,
    alerts_path: Path | None = None,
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


def summarize_alerts(
    dataset: str | None = None,
    reference_date: str | None = None,
    status: str | None = None,
    alerts_path: Path | None = None,
) -> dict:
    """Return alert counts by type and severity, filtered optionally by dataset, reference_date, or status."""
    alerts = list_alerts(
        status=status,
        dataset=dataset,
        reference_date=reference_date,
        alerts_path=alerts_path,
    )

    by_type = Counter(a.get("type", "unknown") for a in alerts)
    raw_sev = Counter(a.get("severity", "info") for a in alerts)
    by_severity = {
        "critical": raw_sev.get("critical", 0),
        "warning": raw_sev.get("warning", 0),
        "info": raw_sev.get("info", 0),
    }
    for sev_key, sev_val in raw_sev.items():
        if sev_key not in by_severity:
            by_severity[sev_key] = sev_val

    return {
        "total": len(alerts),
        "open_count": sum(1 for a in alerts if a.get("status") == "open"),
        "resolved_count": sum(1 for a in alerts if a.get("status") == "resolved"),
        "by_type": dict(sorted(by_type.items())),
        "by_severity": by_severity,
    }

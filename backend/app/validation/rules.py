from datetime import date, timedelta
import re

from backend.app.schemas import Evidence, Finding

# Fields that extractor.py currently extracts from PDF text
EXTRACTABLE_FIELDS = {
    "institution_name",
    "institution_id",
    "document_date",
    "land_area_acres",
    "valid_until",
}

DEFAULT_EXPIRING_SOON_DAYS = 60
DEFAULT_LAND_TOLERANCE_ACRES = 0.05


def _normalize_name(name: str) -> str:
    """Lowercase, strip punctuation, and collapse extra spaces for name comparison."""
    cleaned = re.sub(r"[^a-z0-9\s]", "", name.lower())
    return re.sub(r"\s+", " ", cleaned).strip()


def _edit_distance(a: str, b: str) -> int:
    """Compute Levenshtein edit distance between two strings."""
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)

    prev = list(range(len(b) + 1))
    for i, ch_a in enumerate(a, start=1):
        curr = [i]
        for j, ch_b in enumerate(b, start=1):
            cost = 0 if ch_a == ch_b else 1
            curr.append(min(curr[-1] + 1, prev[j] + 1, prev[j - 1] + cost))
        prev = curr
    return prev[-1]


def _make_evidence(
    doc_data: dict | None,
    extracted_value=None,
    expected_value=None,
    page: int | None = 1,
) -> Evidence:
    """Build Evidence from a document extraction entry."""
    if not doc_data or doc_data.get("status") == "missing":
        return Evidence(
            extracted_value=extracted_value,
            expected_value=expected_value,
            source_file=None,
            page=None,
            ocr_method=None,
            ocr_confidence=None,
        )
    return Evidence(
        extracted_value=extracted_value,
        expected_value=expected_value,
        source_file=doc_data.get("filename"),
        page=page,
        ocr_method=doc_data.get("ocr_method"),
        ocr_confidence=doc_data.get("ocr_confidence"),
    )


def _parse_iso_date(value: str | None) -> date | None:
    """Parse an ISO YYYY-MM-DD date string safely."""
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def check_missing_document(doc_cfg: dict, doc_data: dict | None) -> Finding | None:
    """Flag when a checklist-required document is missing from the application."""
    doc_id = doc_cfg["id"]
    if doc_data and doc_data.get("status") != "missing":
        return None

    display_name = doc_cfg.get("display_name", doc_id)
    return Finding(
        rule_id="MISSING_DOCUMENT",
        severity="critical",
        status="flagged",
        document_id=doc_id,
        field=None,
        message=(
            f"Potential missing required document '{display_name}' ({doc_id}). "
            "Officer verification is required."
        ),
        evidence=_make_evidence(
            doc_data,
            extracted_value="missing",
            expected_value=display_name,
        ),
        rule_reference=doc_id,
        handbook_reference=None,
    )


def check_expired_document(
    doc_cfg: dict,
    doc_data: dict,
    reference_date: date,
) -> Finding | None:
    """Flag when valid_until is before reference_date for expiry-checked documents."""
    if not doc_cfg.get("rules", {}).get("check_expiry"):
        return None

    doc_id = doc_cfg["id"]
    raw_valid_until = doc_data.get("fields", {}).get("valid_until")
    valid_date = _parse_iso_date(raw_valid_until)
    if valid_date is None:
        return None

    if valid_date < reference_date:
        return Finding(
            rule_id="EXPIRED_DOCUMENT",
            severity="critical",
            status="flagged",
            document_id=doc_id,
            field="valid_until",
            message=(
                f"Potential expired document: valid_until ({valid_date.isoformat()}) is before "
                f"reference date ({reference_date.isoformat()}). Human verification is required."
            ),
            evidence=_make_evidence(
                doc_data,
                extracted_value=valid_date.isoformat(),
                expected_value=f">= {reference_date.isoformat()}",
            ),
            rule_reference=doc_id,
            handbook_reference=None,
        )
    return None


def check_expiring_soon(
    doc_cfg: dict,
    doc_data: dict,
    reference_date: date,
) -> Finding | None:
    """Warn when valid_until falls within 60 days after reference_date."""
    rules = doc_cfg.get("rules", {})
    if not rules.get("check_expiry"):
        return None

    doc_id = doc_cfg["id"]
    window_days = int(rules.get("expiring_soon_days", DEFAULT_EXPIRING_SOON_DAYS))
    raw_valid_until = doc_data.get("fields", {}).get("valid_until")
    valid_date = _parse_iso_date(raw_valid_until)
    if valid_date is None:
        return None

    cutoff = reference_date + timedelta(days=window_days)
    if reference_date <= valid_date <= cutoff:
        return Finding(
            rule_id="EXPIRING_SOON",
            severity="warning",
            status="flagged",
            document_id=doc_id,
            field="valid_until",
            message=(
                f"Possible upcoming document expiry: valid_until ({valid_date.isoformat()}) is "
                f"within {window_days} days of {reference_date.isoformat()}. Please verify renewal status."
            ),
            evidence=_make_evidence(
                doc_data,
                extracted_value=valid_date.isoformat(),
                expected_value=f"> {cutoff.isoformat()}",
            ),
            rule_reference=doc_id,
            handbook_reference=None,
        )
    return None


def check_suspicious_land_value(
    doc_cfg: dict,
    doc_data: dict,
    mock_record: dict | None,
) -> Finding | None:
    """Flag land_area_acres differing by >3x or <1/3 from mock record as a possible OCR error."""
    if not doc_cfg.get("rules", {}).get("must_match_aicte_record") or not mock_record:
        return None

    doc_id = doc_cfg["id"]
    extracted_land = doc_data.get("fields", {}).get("land_area_acres")
    expected_land = mock_record.get("land_area_acres")
    if extracted_land is None or not expected_land or expected_land <= 0:
        return None

    if extracted_land > 3.0 * expected_land or extracted_land < expected_land / 3.0:
        return Finding(
            rule_id="SUSPICIOUS_VALUE",
            severity="warning",
            status="manual_review_required",
            document_id=doc_id,
            field="land_area_acres",
            message=(
                f"Possible extraction error: extracted land area ({extracted_land} acres) differs "
                f"by more than 3x from AICTE record ({expected_land} acres) and may be an extraction error. "
                "Manual verification is required."
            ),
            evidence=_make_evidence(
                doc_data,
                extracted_value=extracted_land,
                expected_value=expected_land,
            ),
            rule_reference=doc_id,
            handbook_reference=None,
        )
    return None


def check_land_area_mismatch(
    doc_cfg: dict,
    doc_data: dict,
    mock_record: dict | None,
) -> Finding | None:
    """Flag when extracted land_area_acres differs from mock AICTE record by > 0.05 acres."""
    rules = doc_cfg.get("rules", {})
    if not rules.get("must_match_aicte_record") or not mock_record:
        return None

    doc_id = doc_cfg["id"]
    tolerance = float(rules.get("land_tolerance_acres", DEFAULT_LAND_TOLERANCE_ACRES))
    extracted_land = doc_data.get("fields", {}).get("land_area_acres")
    expected_land = mock_record.get("land_area_acres")
    if extracted_land is None or expected_land is None:
        return None

    if abs(float(extracted_land) - float(expected_land)) > tolerance:
        return Finding(
            rule_id="LAND_AREA_MISMATCH",
            severity="critical",
            status="flagged",
            document_id=doc_id,
            field="land_area_acres",
            message=(
                f"Potential land area discrepancy: document reports {extracted_land} acres vs "
                f"AICTE record {expected_land} acres (difference exceeds {tolerance} acres). "
                "Officer verification is required."
            ),
            evidence=_make_evidence(
                doc_data,
                extracted_value=extracted_land,
                expected_value=expected_land,
            ),
            rule_reference=doc_id,
            handbook_reference=None,
        )
    return None


def check_land_below_minimum(doc_cfg: dict, doc_data: dict) -> Finding | None:
    """Flag when land_area_acres is below min_land_acres defined in the checklist."""
    min_land = doc_cfg.get("rules", {}).get("min_land_acres")
    if min_land is None:
        return None

    doc_id = doc_cfg["id"]
    extracted_land = doc_data.get("fields", {}).get("land_area_acres")
    if extracted_land is None:
        return None

    if float(extracted_land) < float(min_land):
        return Finding(
            rule_id="LAND_BELOW_MINIMUM",
            severity="critical",
            status="flagged",
            document_id=doc_id,
            field="land_area_acres",
            message=(
                f"Potential land area shortfall: {extracted_land} acres is below the checklist "
                f"minimum of {min_land} acres. Please verify land records."
            ),
            evidence=_make_evidence(
                doc_data,
                extracted_value=extracted_land,
                expected_value=f">= {min_land}",
            ),
            rule_reference=doc_id,
            handbook_reference=None,
        )
    return None


def check_name_inconsistent(
    extracted_app: dict,
    mock_record: dict | None,
    checklist: dict,
) -> list[Finding]:
    """Check institution_name consistency across documents and against mock AICTE record."""
    documents = extracted_app.get("documents", {})
    req_ids = [d["id"] for d in checklist.get("required_documents", [])]

    # Collect non-missing documents that extracted a name
    doc_names: list[tuple[str, dict, str]] = []
    for doc_id in req_ids:
        doc_data = documents.get(doc_id)
        if not doc_data or doc_data.get("status") == "missing":
            continue
        name_val = doc_data.get("fields", {}).get("institution_name")
        if name_val:
            doc_names.append((doc_id, doc_data, name_val))

    if not doc_names:
        return []

    reference_name = mock_record.get("name") if mock_record else doc_names[0][2]
    norm_ref = _normalize_name(reference_name)
    findings: list[Finding] = []

    for doc_id, doc_data, extracted_name in doc_names:
        norm_ext = _normalize_name(extracted_name)
        if norm_ext != norm_ref:
            dist = _edit_distance(norm_ext, norm_ref)
            detail = (
                f"minor spelling difference ({dist} character(s))"
                if dist <= 2
                else "name mismatch"
            )
            findings.append(
                Finding(
                    rule_id="NAME_INCONSISTENT",
                    severity="warning",
                    status="flagged",
                    document_id=doc_id,
                    field="institution_name",
                    message=(
                        f"Potential institution name inconsistency ({detail}): extracted "
                        f"'{extracted_name}' vs reference '{reference_name}'. "
                        "Officer review is required."
                    ),
                    evidence=_make_evidence(
                        doc_data,
                        extracted_value=extracted_name,
                        expected_value=reference_name,
                    ),
                    rule_reference=doc_id,
                    handbook_reference=None,
                )
            )

    return findings


def check_id_inconsistent(
    extracted_app: dict,
    checklist: dict,
) -> list[Finding]:
    """Check that institution_id is consistent across all extracted documents."""
    expected_id = str(extracted_app.get("institution_id", "")).strip().upper()
    documents = extracted_app.get("documents", {})
    req_ids = [d["id"] for d in checklist.get("required_documents", [])]

    extracted_ids: list[tuple[str, dict, str]] = []
    for doc_id in req_ids:
        doc_data = documents.get(doc_id)
        if not doc_data or doc_data.get("status") == "missing":
            continue
        inst_id_val = doc_data.get("fields", {}).get("institution_id")
        if inst_id_val:
            extracted_ids.append((doc_id, doc_data, inst_id_val))

    if not expected_id and extracted_ids:
        expected_id = extracted_ids[0][2].strip().upper()

    findings: list[Finding] = []
    for doc_id, doc_data, raw_id in extracted_ids:
        if raw_id.strip().upper() != expected_id:
            findings.append(
                Finding(
                    rule_id="ID_INCONSISTENT",
                    severity="critical",
                    status="flagged",
                    document_id=doc_id,
                    field="institution_id",
                    message=(
                        f"Potential institution ID mismatch: extracted '{raw_id}' vs "
                        f"expected '{expected_id}'. Officer verification is required."
                    ),
                    evidence=_make_evidence(
                        doc_data,
                        extracted_value=raw_id,
                        expected_value=expected_id,
                    ),
                    rule_reference=doc_id,
                    handbook_reference=None,
                )
            )

    return findings


def check_low_confidence_extraction(
    doc_cfg: dict,
    doc_data: dict,
    confidence_threshold: float,
) -> list[Finding]:
    """Flag documents with OCR confidence below threshold or missing extractable required fields."""
    if not doc_data or doc_data.get("status") == "missing":
        return []

    doc_id = doc_cfg["id"]
    findings: list[Finding] = []

    ocr_method = doc_data.get("ocr_method")
    ocr_conf = doc_data.get("ocr_confidence")
    if ocr_method in ("ocr", "mixed") and ocr_conf is not None and ocr_conf < confidence_threshold:
        findings.append(
            Finding(
                rule_id="LOW_CONFIDENCE_EXTRACTION",
                severity="warning",
                status="manual_review_required",
                document_id=doc_id,
                field=None,
                message=(
                    f"Possible low-confidence OCR extraction ({ocr_conf}% < {confidence_threshold}%): "
                    "manual review is required to verify extracted values."
                ),
                evidence=_make_evidence(
                    doc_data,
                    extracted_value=ocr_conf,
                    expected_value=f">= {confidence_threshold}",
                ),
                rule_reference=doc_id,
                handbook_reference=None,
            )
        )

    fields = doc_data.get("fields", {})
    for req_field in doc_cfg.get("required_fields", []):
        if req_field not in EXTRACTABLE_FIELDS:
            continue
        if fields.get(req_field) is None:
            findings.append(
                Finding(
                    rule_id="LOW_CONFIDENCE_EXTRACTION",
                    severity="warning",
                    status="manual_review_required",
                    document_id=doc_id,
                    field=req_field,
                    message=(
                        f"Possible incomplete extraction: required field '{req_field}' could not be "
                        "read from the document. Manual review is required."
                    ),
                    evidence=_make_evidence(
                        doc_data,
                        extracted_value=None,
                        expected_value=f"non-empty {req_field}",
                    ),
                    rule_reference=doc_id,
                    handbook_reference=None,
                )
            )

    return findings


def check_verification_status(
    doc_cfg: dict,
    doc_data: dict | None,
    verification_result: dict,
) -> Finding | None:
    """Create VERIFICATION_FAILED or VERIFICATION_PENDING findings from a mock verification result."""
    doc_id = doc_cfg["id"]
    ver_status = verification_result.get("status")
    ev = _make_evidence(
        doc_data,
        extracted_value=verification_result.get("reference_number"),
        expected_value="verified",
    )
    ev.verification = verification_result

    if ver_status == "mismatch_detected":
        is_revoked = verification_result.get("authority_status") == "revoked"
        return Finding(
            rule_id="VERIFICATION_FAILED",
            severity="critical" if is_revoked else "warning",
            status="flagged",
            document_id=doc_id,
            field="reference_number",
            message=(
                f"Potential authority verification failure for '{doc_id}': "
                f"{verification_result.get('message', 'potential mismatch, needs human verification.')}"
            ),
            evidence=ev,
            rule_reference=doc_id,
            handbook_reference=None,
        )

    if ver_status in ("verification_pending", "source_unavailable"):
        return Finding(
            rule_id="VERIFICATION_PENDING",
            severity="info",
            status="ok",
            document_id=doc_id,
            field="reference_number",
            message=(
                f"Possible pending verification for '{doc_id}': "
                f"{verification_result.get('message', 'verification pending, needs human verification.')}"
            ),
            evidence=ev,
            rule_reference=doc_id,
            handbook_reference=None,
        )

    return None

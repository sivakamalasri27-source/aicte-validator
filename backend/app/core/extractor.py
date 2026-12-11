from datetime import datetime
import re

from backend.app.config import LABEL_VARIANTS


def _normalize_label(text: str) -> str:
    """Lowercase, strip leading OCR noise/punctuation, and collapse whitespace."""
    cleaned = re.sub(r"^[^A-Za-z0-9]+", "", text.strip())
    cleaned = re.sub(r"[^A-Za-z0-9]+$", "", cleaned)
    return re.sub(r"\s+", " ", cleaned).lower()


def _levenshtein(a: str, b: str) -> int:
    """Compute Levenshtein edit distance between two short strings."""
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


def _build_normalized_variants() -> dict[str, list[str]]:
    """Pre-normalize configured label variants per field."""
    return {
        field: [_normalize_label(v) for v in variants]
        for field, variants in LABEL_VARIANTS.items()
    }


def _matches_field_label(
    candidate: str,
    target_variants: list[str],
    all_variants: set[str],
    allow_fuzzy: bool,
) -> bool:
    """Check whether a normalized candidate label matches a field (exact or light fuzzy)."""
    norm = _normalize_label(candidate)
    if not norm:
        return False

    if norm in target_variants:
        return True

    if not allow_fuzzy:
        return False

    # Never fuzzy-match a string that is already an exact label for another field
    if norm in all_variants:
        return False

    for variant in target_variants:
        max_edits = 1 if len(variant) <= 12 else 2
        if abs(len(norm) - len(variant)) <= max_edits:
            if _levenshtein(norm, variant) <= max_edits:
                return True
    return False


def _is_any_known_label(line: str, all_variants: set[str]) -> bool:
    """Check if a line looks like a known field label (prevents stealing next-line labels)."""
    head = line.split(":", 1)[0]
    return _normalize_label(head) in all_variants


def _split_line_label_value(
    line: str,
    target_variants: list[str],
    all_variants: set[str],
    allow_fuzzy: bool,
) -> tuple[bool, str | None]:
    """
    Try matching a single line against target label variants.
    Returns (matched_label, inline_value_or_None).
    """
    stripped = line.strip(" \t|")
    if not stripped:
        return False, None

    # Case 1: Pipe-delimited two-column OCR line (e.g. "Name of Institution | Aurora Valley")
    if "|" in stripped:
        parts = [p.strip() for p in stripped.split("|") if p.strip()]
        if len(parts) >= 2 and _matches_field_label(
            parts[0], target_variants, all_variants, allow_fuzzy
        ):
            return True, " ".join(parts[1:]).strip()

    # Case 2: Explicit colon separator (e.g. "Institution Name: Aurora Valley")
    if ":" in stripped:
        left, right = stripped.split(":", 1)
        if _matches_field_label(left, target_variants, all_variants, allow_fuzzy):
            val = right.strip()
            return True, (val if val else "")

    # Case 3: Whole line is the label (e.g. two-column table label before next-line value)
    if _matches_field_label(stripped, target_variants, all_variants, allow_fuzzy):
        return True, None

    # Case 4: Colon-less single line "Label   Value" matched by variant word count
    words = stripped.split()
    for variant in target_variants:
        word_count = len(variant.split())
        if len(words) > word_count:
            candidate_prefix = " ".join(words[:word_count])
            if _matches_field_label(
                candidate_prefix, target_variants, all_variants, allow_fuzzy
            ):
                val = " ".join(words[word_count:]).strip()
                return True, val

    return False, None


def _extract_field(
    lines: list[str],
    field: str,
    norm_map: dict[str, list[str]],
    all_variants: set[str],
) -> str | None:
    """Extract raw string value for a field, preferring exact label matches over fuzzy ones."""
    target_variants = norm_map[field]

    for allow_fuzzy in (False, True):
        for idx, line in enumerate(lines):
            matched, inline_val = _split_line_label_value(
                line, target_variants, all_variants, allow_fuzzy
            )
            if not matched:
                continue

            # Explicit empty value after colon (e.g. "Document Date:") -> treat as missing
            if inline_val == "":
                return None
            if inline_val is not None:
                return inline_val

            # Label-only line (e.g. two-column table): look at the next non-empty line
            for next_line in lines[idx + 1 :]:
                candidate = next_line.strip(" \t|")
                if not candidate:
                    continue
                if _is_any_known_label(candidate, all_variants):
                    return None
                return candidate
            return None

    return None


def _parse_date(raw_value: str | None) -> str | None:
    """Parse DD/MM/YYYY, DD-MM-YYYY, '15 March 2027', or 'March 15, 2027' into YYYY-MM-DD."""
    if not raw_value:
        return None

    cleaned = re.sub(r"\s+", " ", raw_value.strip())
    # Strip optional phrasing such as "up to 15 March 2027"
    cleaned = re.sub(r"^(?:valid\s+)?up\s+to\s+", "", cleaned, flags=re.IGNORECASE)
    cleaned = cleaned.rstrip(".,;- ")

    for fmt in ("%d/%m/%Y", "%d-%m-%Y", "%d %B %Y", "%d %b %Y", "%B %d, %Y", "%b %d, %Y", "%B %d %Y", "%b %d %Y"):
        try:
            return datetime.strptime(cleaned, fmt).date().isoformat()
        except ValueError:
            continue

    return None


def _parse_land_area(raw_value: str | None) -> float | None:
    """Extract a numeric land area in acres, returning None if missing or invalid."""
    if not raw_value:
        return None
    cleaned = raw_value.strip().rstrip(".,;- ")
    match = re.fullmatch(
        r"(\d+(?:\.\d+)?)(?:\s*acres?)?",
        cleaned,
        re.IGNORECASE,
    )
    if not match:
        # Also allow "<num> acres" followed by trailing OCR speckle tokens
        match = re.match(
            r"^(\d+(?:\.\d+)?)\s*acres?\b",
            cleaned,
            re.IGNORECASE,
        )
    if not match:
        return None
    try:
        return float(match.group(1))
    except ValueError:
        return None


def extract_fields(text: str, document_id: str) -> dict:
    """Extract structured compliance fields from OCR or digital PDF text."""
    normalized = (text or "").replace("\r\n", "\n").replace("\r", "\n")
    lines = normalized.split("\n")

    norm_map = _build_normalized_variants()
    all_variants = {v for variants in norm_map.values() for v in variants}

    raw_name = _extract_field(lines, "institution_name", norm_map, all_variants)
    raw_id = _extract_field(lines, "institution_id", norm_map, all_variants)
    raw_doc_date = _extract_field(lines, "document_date", norm_map, all_variants)
    raw_land_area = _extract_field(lines, "land_area_acres", norm_map, all_variants)
    raw_valid_until = _extract_field(lines, "valid_until", norm_map, all_variants)
    raw_ref_no = _extract_field(lines, "reference_number", norm_map, all_variants)

    cleaned_ref = raw_ref_no.strip(" \t.,;-") if raw_ref_no else None
    if cleaned_ref:
        ref_match = re.search(r"\b([A-Za-z]{2,6}-\d{4}-\d{4})\b", cleaned_ref)
        if ref_match:
            cleaned_ref = ref_match.group(1)
        elif not re.search(r"[A-Za-z0-9]", cleaned_ref):
            cleaned_ref = None

    return {
        "institution_name": raw_name.strip(" \t.,;-") if raw_name else None,
        "institution_id": raw_id.strip(" \t.,;-") if raw_id else None,
        "document_date": _parse_date(raw_doc_date),
        "land_area_acres": _parse_land_area(raw_land_area),
        "valid_until": _parse_date(raw_valid_until),
        "reference_number": cleaned_ref or None,
    }

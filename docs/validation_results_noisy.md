# Validation Engine Evaluation Results (noisy)

- **Dataset:** `noisy` (`synthetic_apps_noisy`)
- **Reference date:** `2026-12-10`
- **Applications evaluated:** 20
- **Applications ending in `manual_review_required`:** 2

## Confusion Matrix (`flagged` vs `clean`)

| Actual \ Predicted | Predicted Flagged (`flagged` / `manual_review_required`) | Predicted Clean (`clear`) |
| --- | --- | --- |
| **Actual Flagged** | TP = 10 | FN = 0 |
| **Actual Clean** | FP = 2 | TN = 8 |

## Metrics

- **Precision:** 0.8333 (83.33%)
- **Recall:** 1.0000 (100.00%)
- **F1 Score:** 0.9091 (90.91%)

## Per-Issue-Type Rule Detection

| Issue Type | Expected Rule | Detected |
| --- | --- | --- |
| Expired Fire NOC | `EXPIRED_DOCUMENT` | 3/3 |
| Missing Document | `MISSING_DOCUMENT` | 3/3 |
| Land Area Mismatch | `LAND_AREA_MISMATCH` | 2/2 |
| Institution Name Mismatch | `NAME_INCONSISTENT` | 2/2 |

## False Positives

- **SYN-0011** (`overall_status=manual_review_required`, `scanned=true`):
  - `LOW_CONFIDENCE_EXTRACTION` (affidavit.None): Possible low-confidence OCR extraction (69.89% < 70.0%): manual review is required to verify extracted values.
  - `LOW_CONFIDENCE_EXTRACTION` (land_document.None): Possible low-confidence OCR extraction (62.86% < 70.0%): manual review is required to verify extracted values.
  - `LOW_CONFIDENCE_EXTRACTION` (land_document.document_date): Possible incomplete extraction: required field 'document_date' could not be read from the document. Manual review is required.
  - `LOW_CONFIDENCE_EXTRACTION` (land_document.land_area_acres): Possible incomplete extraction: required field 'land_area_acres' could not be read from the document. Manual review is required.
  - `LOW_CONFIDENCE_EXTRACTION` (building_completion_certificate.document_date): Possible incomplete extraction: required field 'document_date' could not be read from the document. Manual review is required.
  - `LOW_CONFIDENCE_EXTRACTION` (fire_safety_noc.None): Possible low-confidence OCR extraction (60.23% < 70.0%): manual review is required to verify extracted values.
  - `LOW_CONFIDENCE_EXTRACTION` (fire_safety_noc.document_date): Possible incomplete extraction: required field 'document_date' could not be read from the document. Manual review is required.
  - `LOW_CONFIDENCE_EXTRACTION` (fire_safety_noc.valid_until): Possible incomplete extraction: required field 'valid_until' could not be read from the document. Manual review is required.
  - `NAME_INCONSISTENT` (fire_safety_noc.institution_name): Potential institution name inconsistency (name mismatch): extracted 'Kestrel Heights Engircs-ing Institute _ '' vs reference 'Kestrel Heights Engineering Institute'. Officer review is required.
  - `ID_INCONSISTENT` (land_document.institution_id): Potential institution ID mismatch: extracted '—. SYN-0011 : a oe' vs expected 'SYN-0011'. Officer verification is required.
  - `ID_INCONSISTENT` (fire_safety_noc.institution_id): Potential institution ID mismatch: extracted '~ SYN-0011 so' vs expected 'SYN-0011'. Officer verification is required.
- **SYN-0018** (`overall_status=manual_review_required`, `scanned=true`):
  - `LOW_CONFIDENCE_EXTRACTION` (affidavit.document_date): Possible incomplete extraction: required field 'document_date' could not be read from the document. Manual review is required.
  - `LOW_CONFIDENCE_EXTRACTION` (land_document.None): Possible low-confidence OCR extraction (30.6% < 70.0%): manual review is required to verify extracted values.
  - `LOW_CONFIDENCE_EXTRACTION` (land_document.institution_name): Possible incomplete extraction: required field 'institution_name' could not be read from the document. Manual review is required.
  - `LOW_CONFIDENCE_EXTRACTION` (land_document.institution_id): Possible incomplete extraction: required field 'institution_id' could not be read from the document. Manual review is required.
  - `LOW_CONFIDENCE_EXTRACTION` (land_document.document_date): Possible incomplete extraction: required field 'document_date' could not be read from the document. Manual review is required.
  - `LOW_CONFIDENCE_EXTRACTION` (land_document.land_area_acres): Possible incomplete extraction: required field 'land_area_acres' could not be read from the document. Manual review is required.
  - `LOW_CONFIDENCE_EXTRACTION` (building_completion_certificate.None): Possible low-confidence OCR extraction (43.71% < 70.0%): manual review is required to verify extracted values.
  - `LOW_CONFIDENCE_EXTRACTION` (building_completion_certificate.document_date): Possible incomplete extraction: required field 'document_date' could not be read from the document. Manual review is required.
  - `LOW_CONFIDENCE_EXTRACTION` (fire_safety_noc.None): Possible low-confidence OCR extraction (29.41% < 70.0%): manual review is required to verify extracted values.
  - `LOW_CONFIDENCE_EXTRACTION` (fire_safety_noc.institution_name): Possible incomplete extraction: required field 'institution_name' could not be read from the document. Manual review is required.
  - `LOW_CONFIDENCE_EXTRACTION` (fire_safety_noc.institution_id): Possible incomplete extraction: required field 'institution_id' could not be read from the document. Manual review is required.
  - `LOW_CONFIDENCE_EXTRACTION` (fire_safety_noc.document_date): Possible incomplete extraction: required field 'document_date' could not be read from the document. Manual review is required.
  - `LOW_CONFIDENCE_EXTRACTION` (fire_safety_noc.valid_until): Possible incomplete extraction: required field 'valid_until' could not be read from the document. Manual review is required.
  - `NAME_INCONSISTENT` (affidavit.institution_name): Potential institution name inconsistency (minor spelling difference (2 character(s))): extracted 'a Riverbend Institute of Engineering' vs reference 'Riverbend Institute of Engineering'. Officer review is required.
  - `NAME_INCONSISTENT` (building_completion_certificate.institution_name): Potential institution name inconsistency (name mismatch): extracted 'Riverbend Insitute otEngnestng' vs reference 'Riverbend Institute of Engineering'. Officer review is required.
  - `ID_INCONSISTENT` (affidavit.institution_id): Potential institution ID mismatch: extracted 'SyYN-0018 oe' vs expected 'SYN-0018'. Officer verification is required.
  - `ID_INCONSISTENT` (building_completion_certificate.institution_id): Potential institution ID mismatch: extracted '— SYN-0018 oC a' vs expected 'SYN-0018'. Officer verification is required.

## False Negatives

None.

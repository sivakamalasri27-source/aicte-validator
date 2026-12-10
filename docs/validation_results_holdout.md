# Validation Engine Evaluation Results (holdout)

- **Dataset:** `holdout` (`synthetic_apps_noisy_holdout`)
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

- **SYN-0006** (`overall_status=manual_review_required`, `scanned=true`):
  - `LOW_CONFIDENCE_EXTRACTION` (affidavit.None): Possible low-confidence OCR extraction (37.0% < 70.0%): manual review is required to verify extracted values.
  - `LOW_CONFIDENCE_EXTRACTION` (affidavit.institution_id): Possible incomplete extraction: required field 'institution_id' could not be read from the document. Manual review is required.
  - `LOW_CONFIDENCE_EXTRACTION` (affidavit.document_date): Possible incomplete extraction: required field 'document_date' could not be read from the document. Manual review is required.
  - `SUSPICIOUS_VALUE` (land_document.land_area_acres): Possible extraction error: extracted land area (34.0 acres) differs by more than 3x from AICTE record (3.1 acres) and may be an extraction error. Manual verification is required.
  - `LAND_AREA_MISMATCH` (land_document.land_area_acres): Potential land area discrepancy: document reports 34.0 acres vs AICTE record 3.1 acres (difference exceeds 0.05 acres). Officer verification is required.
  - `LOW_CONFIDENCE_EXTRACTION` (land_document.None): Possible low-confidence OCR extraction (64.32% < 70.0%): manual review is required to verify extracted values.
  - `LOW_CONFIDENCE_EXTRACTION` (land_document.document_date): Possible incomplete extraction: required field 'document_date' could not be read from the document. Manual review is required.
  - `LOW_CONFIDENCE_EXTRACTION` (building_completion_certificate.None): Possible low-confidence OCR extraction (45.88% < 70.0%): manual review is required to verify extracted values.
  - `LOW_CONFIDENCE_EXTRACTION` (building_completion_certificate.institution_id): Possible incomplete extraction: required field 'institution_id' could not be read from the document. Manual review is required.
  - `LOW_CONFIDENCE_EXTRACTION` (building_completion_certificate.document_date): Possible incomplete extraction: required field 'document_date' could not be read from the document. Manual review is required.
  - `LOW_CONFIDENCE_EXTRACTION` (fire_safety_noc.None): Possible low-confidence OCR extraction (54.54% < 70.0%): manual review is required to verify extracted values.
  - `LOW_CONFIDENCE_EXTRACTION` (fire_safety_noc.institution_name): Possible incomplete extraction: required field 'institution_name' could not be read from the document. Manual review is required.
  - `LOW_CONFIDENCE_EXTRACTION` (fire_safety_noc.institution_id): Possible incomplete extraction: required field 'institution_id' could not be read from the document. Manual review is required.
  - `LOW_CONFIDENCE_EXTRACTION` (fire_safety_noc.document_date): Possible incomplete extraction: required field 'document_date' could not be read from the document. Manual review is required.
  - `LOW_CONFIDENCE_EXTRACTION` (fire_safety_noc.valid_until): Possible incomplete extraction: required field 'valid_until' could not be read from the document. Manual review is required.
  - `NAME_INCONSISTENT` (affidavit.institution_name): Potential institution name inconsistency (name mismatch): extracted 'Fatcon sian of 3 senagemert' vs reference 'Falcon Crest Institute of Management'. Officer review is required.
  - `NAME_INCONSISTENT` (land_document.institution_name): Potential institution name inconsistency (name mismatch): extracted 'a .. Fafcon Crest Institute of Management . 7' vs reference 'Falcon Crest Institute of Management'. Officer review is required.
  - `NAME_INCONSISTENT` (building_completion_certificate.institution_name): Potential institution name inconsistency (name mismatch): extracted '= «5 Falcon Crest Insitute of Management' vs reference 'Falcon Crest Institute of Management'. Officer review is required.
  - `ID_INCONSISTENT` (land_document.institution_id): Potential institution ID mismatch: extracted 'SYN-0006 | : :' vs expected 'SYN-0006'. Officer verification is required.
- **SYN-0010** (`overall_status=manual_review_required`, `scanned=true`):
  - `LOW_CONFIDENCE_EXTRACTION` (affidavit.None): Possible low-confidence OCR extraction (60.87% < 70.0%): manual review is required to verify extracted values.
  - `LOW_CONFIDENCE_EXTRACTION` (affidavit.document_date): Possible incomplete extraction: required field 'document_date' could not be read from the document. Manual review is required.
  - `LOW_CONFIDENCE_EXTRACTION` (building_completion_certificate.None): Possible low-confidence OCR extraction (45.3% < 70.0%): manual review is required to verify extracted values.
  - `LOW_CONFIDENCE_EXTRACTION` (building_completion_certificate.document_date): Possible incomplete extraction: required field 'document_date' could not be read from the document. Manual review is required.
  - `LOW_CONFIDENCE_EXTRACTION` (fire_safety_noc.institution_id): Possible incomplete extraction: required field 'institution_id' could not be read from the document. Manual review is required.
  - `LOW_CONFIDENCE_EXTRACTION` (fire_safety_noc.document_date): Possible incomplete extraction: required field 'document_date' could not be read from the document. Manual review is required.
  - `LOW_CONFIDENCE_EXTRACTION` (fire_safety_noc.valid_until): Possible incomplete extraction: required field 'valid_until' could not be read from the document. Manual review is required.
  - `NAME_INCONSISTENT` (building_completion_certificate.institution_name): Potential institution name inconsistency (name mismatch): extracted 'Jade Spiing Cofege of Pharmacy' vs reference 'Jade Spring College of Pharmacy'. Officer review is required.
  - `ID_INCONSISTENT` (affidavit.institution_id): Potential institution ID mismatch: extracted 'SYN-0010 7' vs expected 'SYN-0010'. Officer verification is required.

## False Negatives

None.

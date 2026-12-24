# Mock Authority Verification Results (holdout)

- **Dataset:** `holdout` (`synthetic_apps_noisy_holdout`)
- **Reference date:** `2026-12-10`
- **Outage rate:** `0.0` (simulated outage retries tested separately)
- **Documents evaluated:** 77
- **Overall status accuracy:** 68.83% (53/77)
- **Ended in `manual_review_required`:** 9
- **Ended in `source_unavailable`:** 0

## Accuracy per Status Type

| Expected Status | Accuracy |
| --- | --- |
| `verified` | 69.23% (45/65) |
| `mismatch_detected` | 85.71% (6/7) |
| `expired` | 0.00% (0/3) |
| `manual_review_required` | 100.00% (2/2) |

## Confusion Matrix (Expected vs Predicted)

| Expected \ Predicted | `verified` | `mismatch_detected` | `expired` | `manual_review_required` | `verification_pending` |
| --- | --- | --- | --- | --- | --- |
| **`verified`** | 45 | 12 | 0 | 6 | 2 |
| **`mismatch_detected`** | 0 | 6 | 0 | 0 | 1 |
| **`expired`** | 0 | 2 | 0 | 1 | 0 |
| **`manual_review_required`** | 0 | 0 | 0 | 2 | 0 |
| **`verification_pending`** | 0 | 0 | 0 | 0 | 0 |

## Mismatches

| Institution ID | Document ID | Expected | Actual | Truth Reason |
| --- | --- | --- | --- | --- |
| SYN-0001 | affidavit | `verified` | `mismatch_detected` | all_fields_match |
| SYN-0002 | fire_safety_noc | `verified` | `mismatch_detected` | all_fields_match |
| SYN-0003 | fire_safety_noc | `verified` | `mismatch_detected` | all_fields_match |
| SYN-0005 | fire_safety_noc | `verified` | `mismatch_detected` | all_fields_match |
| SYN-0006 | affidavit | `verified` | `manual_review_required` | all_fields_match |
| SYN-0006 | land_document | `verified` | `manual_review_required` | all_fields_match |
| SYN-0006 | building_completion_certificate | `verified` | `manual_review_required` | all_fields_match |
| SYN-0006 | fire_safety_noc | `expired` | `manual_review_required` | expired_valid_until |
| SYN-0007 | fire_safety_noc | `mismatch_detected` | `verification_pending` | pdf_name_mismatch |
| SYN-0008 | affidavit | `verified` | `verification_pending` | all_fields_match |
| SYN-0009 | fire_safety_noc | `verified` | `mismatch_detected` | all_fields_match |
| SYN-0010 | affidavit | `verified` | `manual_review_required` | all_fields_match |
| SYN-0010 | building_completion_certificate | `verified` | `manual_review_required` | all_fields_match |
| SYN-0010 | fire_safety_noc | `verified` | `manual_review_required` | all_fields_match |
| SYN-0011 | fire_safety_noc | `verified` | `mismatch_detected` | all_fields_match |
| SYN-0014 | fire_safety_noc | `verified` | `mismatch_detected` | all_fields_match |
| SYN-0015 | affidavit | `verified` | `mismatch_detected` | all_fields_match |
| SYN-0015 | fire_safety_noc | `expired` | `mismatch_detected` | expired_valid_until |
| SYN-0016 | fire_safety_noc | `verified` | `mismatch_detected` | all_fields_match |
| SYN-0017 | fire_safety_noc | `verified` | `mismatch_detected` | all_fields_match |
| SYN-0018 | fire_safety_noc | `verified` | `mismatch_detected` | all_fields_match |
| SYN-0019 | land_document | `verified` | `verification_pending` | all_fields_match |
| SYN-0019 | fire_safety_noc | `verified` | `mismatch_detected` | all_fields_match |
| SYN-0020 | fire_safety_noc | `expired` | `mismatch_detected` | expired_valid_until |

## Safety view

- **Silent pass count:** 0 / 12 problem documents
- **Silent passes:** none
- **False alarm count:** 20 / 65 good documents (30.77%)
- **False alarms by predicted status:** `mismatch_detected`: 12, `manual_review_required`: 6, `verification_pending`: 2
- **False alarms from OCR below threshold (< 70):** 6
- **False alarms from digital PDFs:** 14

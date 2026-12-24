# Mock Authority Verification Results (noisy)

- **Dataset:** `noisy` (`synthetic_apps_noisy`)
- **Reference date:** `2026-12-10`
- **Outage rate:** `0.0` (simulated outage retries tested separately)
- **Documents evaluated:** 77
- **Overall status accuracy:** 92.21% (71/77)
- **Ended in `manual_review_required`:** 7
- **Ended in `source_unavailable`:** 0

## Accuracy per Status Type

| Expected Status | Accuracy |
| --- | --- |
| `verified` | 90.77% (59/65) |
| `mismatch_detected` | 100.00% (7/7) |
| `expired` | 100.00% (3/3) |
| `manual_review_required` | 100.00% (2/2) |

## Confusion Matrix (Expected vs Predicted)

| Expected \ Predicted | `verified` | `mismatch_detected` | `expired` | `manual_review_required` |
| --- | --- | --- | --- | --- |
| **`verified`** | 59 | 1 | 0 | 5 |
| **`mismatch_detected`** | 0 | 7 | 0 | 0 |
| **`expired`** | 0 | 0 | 3 | 0 |
| **`manual_review_required`** | 0 | 0 | 0 | 2 |

## Mismatches

| Institution ID | Document ID | Expected | Actual | Truth Reason |
| --- | --- | --- | --- | --- |
| SYN-0011 | land_document | `verified` | `manual_review_required` | all_fields_match |
| SYN-0011 | fire_safety_noc | `verified` | `manual_review_required` | all_fields_match |
| SYN-0018 | affidavit | `verified` | `mismatch_detected` | all_fields_match |
| SYN-0018 | land_document | `verified` | `manual_review_required` | all_fields_match |
| SYN-0018 | building_completion_certificate | `verified` | `manual_review_required` | all_fields_match |
| SYN-0018 | fire_safety_noc | `verified` | `manual_review_required` | all_fields_match |

## Safety view

- **Silent pass count:** 0 / 12 problem documents
- **Silent passes:** none
- **False alarm count:** 6 / 65 good documents (9.23%)
- **False alarms by predicted status:** `mismatch_detected`: 1, `manual_review_required`: 5
- **False alarms from OCR below threshold (< 70):** 5
- **False alarms from digital PDFs:** 0
- **False alarms from OCR at/above threshold (>= 70):** 1

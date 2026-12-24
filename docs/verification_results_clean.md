# Mock Authority Verification Results (clean)

- **Dataset:** `clean` (`synthetic_apps`)
- **Reference date:** `2026-12-10`
- **Outage rate:** `0.0` (simulated outage retries tested separately)
- **Documents evaluated:** 77
- **Overall status accuracy:** 100.00% (77/77)
- **Ended in `manual_review_required`:** 2
- **Ended in `source_unavailable`:** 0

## Accuracy per Status Type

| Expected Status | Accuracy |
| --- | --- |
| `verified` | 100.00% (65/65) |
| `mismatch_detected` | 100.00% (7/7) |
| `expired` | 100.00% (3/3) |
| `manual_review_required` | 100.00% (2/2) |

## Confusion Matrix (Expected vs Predicted)

| Expected \ Predicted | `verified` | `mismatch_detected` | `expired` | `manual_review_required` |
| --- | --- | --- | --- | --- |
| **`verified`** | 65 | 0 | 0 | 0 |
| **`mismatch_detected`** | 0 | 7 | 0 | 0 |
| **`expired`** | 0 | 0 | 3 | 0 |
| **`manual_review_required`** | 0 | 0 | 0 | 2 |

## Mismatches

No mismatches found.

## Safety view

- **Silent pass count:** 0 / 12 problem documents
- **Silent passes:** none
- **False alarm count:** 0 / 65 good documents (0.00%)
- **False alarms by predicted status:** none
- **False alarms from OCR below threshold (< 70):** 0
- **False alarms from digital PDFs:** 0

# Validation Engine Evaluation Results (clean)

- **Dataset:** `clean` (`synthetic_apps`)
- **Reference date:** `2026-12-10`
- **Applications evaluated:** 20
- **Applications ending in `manual_review_required`:** 0

## Confusion Matrix (`flagged` vs `clean`)

| Actual \ Predicted | Predicted Flagged (`flagged` / `manual_review_required`) | Predicted Clean (`clear`) |
| --- | --- | --- |
| **Actual Flagged** | TP = 10 | FN = 0 |
| **Actual Clean** | FP = 0 | TN = 10 |

## Metrics

- **Precision:** 1.0000 (100.00%)
- **Recall:** 1.0000 (100.00%)
- **F1 Score:** 1.0000 (100.00%)

## Per-Issue-Type Rule Detection

| Issue Type | Expected Rule | Detected |
| --- | --- | --- |
| Expired Fire NOC | `EXPIRED_DOCUMENT` | 3/3 |
| Missing Document | `MISSING_DOCUMENT` | 3/3 |
| Land Area Mismatch | `LAND_AREA_MISMATCH` | 2/2 |
| Institution Name Mismatch | `NAME_INCONSISTENT` | 2/2 |

## False Positives

None.

## False Negatives

None.

# Field Extraction Evaluation Results (holdout)

- **Dataset:** `holdout` (`synthetic_apps_noisy_holdout`)
- **Institutions evaluated:** 20
- **Documents evaluated:** 77
- **Overall field accuracy:** 91.67% (176/192)

## Per-Field Accuracy

| Field | Accuracy |
| --- | --- |
| `institution_name` | 92.21% (71/77) |
| `document_date` | 90.91% (70/77) |
| `land_area_acres` | 94.74% (18/19) |
| `valid_until` | 89.47% (17/19) |

## Digital vs Scanned PDFs

| PDF Type | Accuracy |
| --- | --- |
| Digital PDFs | 100.00% (172/172) |
| Scanned PDFs | 20.00% (4/20) |

## Mismatches

| Institution ID | Document ID | Field | Expected | Got |
| --- | --- | --- | --- | --- |
| SYN-0006 | affidavit | institution_name | Falcon Crest Institute of Management | Fatcon sian of 3 senagemert |
| SYN-0006 | affidavit | document_date | 2026-07-03 | None |
| SYN-0006 | land_document | institution_name | Falcon Crest Institute of Management | a .. Fafcon Crest Institute of Management . 7 |
| SYN-0006 | land_document | document_date | 2026-11-09 | None |
| SYN-0006 | land_document | land_area_acres | 3.1 | 34.0 |
| SYN-0006 | building_completion_certificate | institution_name | Falcon Crest Institute of Management | = «5 Falcon Crest Insitute of Management |
| SYN-0006 | building_completion_certificate | document_date | 2026-06-19 | None |
| SYN-0006 | fire_safety_noc | institution_name | Falcon Crest Institute of Management | None |
| SYN-0006 | fire_safety_noc | document_date | 2026-07-20 | None |
| SYN-0006 | fire_safety_noc | valid_until | 2028-02-20 | None |
| SYN-0010 | affidavit | document_date | 2026-11-04 | None |
| SYN-0010 | building_completion_certificate | institution_name | Jade Spring College of Pharmacy | Jade Spiing Cofege of Pharmacy |
| SYN-0010 | building_completion_certificate | document_date | 2026-09-09 | None |
| SYN-0010 | fire_safety_noc | institution_name | Jade Spring College of Pharmacy | Jade Spring College of Pharmacy — |
| SYN-0010 | fire_safety_noc | document_date | 2026-07-21 | None |
| SYN-0010 | fire_safety_noc | valid_until | 2028-05-30 | None |

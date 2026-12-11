# Field Extraction Evaluation Results (holdout)

- **Dataset:** `holdout` (`synthetic_apps_noisy_holdout`)
- **Institutions evaluated:** 20
- **Documents evaluated:** 77
- **Overall field accuracy:** 93.23% (179/192)

## Per-Field Accuracy

| Field | Accuracy |
| --- | --- |
| `institution_name` | 92.21% (71/77) |
| `document_date` | 92.21% (71/77) |
| `land_area_acres` | 94.74% (18/19) |
| `valid_until` | 100.00% (19/19) |

## Digital vs Scanned PDFs

| PDF Type | Accuracy |
| --- | --- |
| Digital PDFs | 100.00% (172/172) |
| Scanned PDFs | 35.00% (7/20) |

## Mismatches

| Institution ID | Document ID | Field | Expected | Got |
| --- | --- | --- | --- | --- |
| SYN-0006 | affidavit | institution_name | Falcon Crest Institute of Management | Face Cena iit of serapement_ |
| SYN-0006 | affidavit | document_date | 2026-07-03 | None |
| SYN-0006 | land_document | institution_name | Falcon Crest Institute of Management | a .. Fatcon Crest Institute of Management . 7 |
| SYN-0006 | land_document | document_date | 2026-11-09 | None |
| SYN-0006 | land_document | land_area_acres | 3.1 | 63.0 |
| SYN-0006 | building_completion_certificate | institution_name | Falcon Crest Institute of Management | = «5 Falcon Crest Insitute of Management |
| SYN-0006 | building_completion_certificate | document_date | 2026-06-19 | None |
| SYN-0006 | fire_safety_noc | institution_name | Falcon Crest Institute of Management | Falcon Crest insite of Menagemein |
| SYN-0010 | affidavit | document_date | 2026-11-04 | None |
| SYN-0010 | building_completion_certificate | institution_name | Jade Spring College of Pharmacy | None |
| SYN-0010 | building_completion_certificate | document_date | 2026-09-09 | None |
| SYN-0010 | fire_safety_noc | institution_name | Jade Spring College of Pharmacy | Jade Spring College of Pharmacy — |
| SYN-0010 | fire_safety_noc | document_date | 2026-07-21 | None |

## Reference Number Accuracy (Reported Separately)

- **Overall `reference_number`:** 96.10% (74/77)
- **Digital PDFs:** 100.00% (69/69)
- **Scanned PDFs:** 62.50% (5/8)

| Institution ID | Document ID | Expected | Got |
| --- | --- | --- | --- |
| SYN-0006 | land_document | LND-2026-0006 | None |
| SYN-0006 | building_completion_certificate | BLD-2026-0006 | None |
| SYN-0006 | fire_safety_noc | FIR-2026-0006 | FIR- 2026-0006 |

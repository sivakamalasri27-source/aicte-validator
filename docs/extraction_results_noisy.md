# Field Extraction Evaluation Results (noisy)

- **Dataset:** `noisy` (`synthetic_apps_noisy`)
- **Institutions evaluated:** 20
- **Documents evaluated:** 77
- **Overall field accuracy:** 90.62% (174/192)

## Per-Field Accuracy

| Field | Accuracy |
| --- | --- |
| `institution_name` | 89.61% (69/77) |
| `document_date` | 90.91% (70/77) |
| `land_area_acres` | 94.44% (17/18) |
| `valid_until` | 90.00% (18/20) |

## Digital vs Scanned PDFs

| PDF Type | Accuracy |
| --- | --- |
| Digital PDFs | 100.00% (172/172) |
| Scanned PDFs | 10.00% (2/20) |

## Mismatches

| Institution ID | Document ID | Field | Expected | Got |
| --- | --- | --- | --- | --- |
| SYN-0011 | affidavit | institution_name | Kestrel Heights Engineering Institute | None |
| SYN-0011 | land_document | institution_name | Kestrel Heights Engineering Institute | None |
| SYN-0011 | land_document | document_date | 2026-06-06 | None |
| SYN-0011 | land_document | land_area_acres | 4.5 | None |
| SYN-0011 | building_completion_certificate | institution_name | Kestrel Heights Engineering Institute | None |
| SYN-0011 | building_completion_certificate | document_date | 2026-09-17 | None |
| SYN-0011 | fire_safety_noc | institution_name | Kestrel Heights Engineering Institute | None |
| SYN-0011 | fire_safety_noc | document_date | 2026-06-03 | None |
| SYN-0011 | fire_safety_noc | valid_until | 2028-02-03 | None |
| SYN-0018 | affidavit | institution_name | Riverbend Institute of Engineering | None |
| SYN-0018 | affidavit | document_date | 2026-07-20 | None |
| SYN-0018 | land_document | institution_name | Riverbend Institute of Engineering | None |
| SYN-0018 | land_document | document_date | 2026-08-15 | None |
| SYN-0018 | building_completion_certificate | institution_name | Riverbend Institute of Engineering | None |
| SYN-0018 | building_completion_certificate | document_date | 2026-06-13 | None |
| SYN-0018 | fire_safety_noc | institution_name | Riverbend Institute of Engineering | None |
| SYN-0018 | fire_safety_noc | document_date | 2026-10-19 | None |
| SYN-0018 | fire_safety_noc | valid_until | 2027-07-22 | None |

# Field Extraction Evaluation Results (noisy)

- **Dataset:** `noisy` (`synthetic_apps_noisy`)
- **Institutions evaluated:** 20
- **Documents evaluated:** 77
- **Overall field accuracy:** 91.67% (176/192)

## Per-Field Accuracy

| Field | Accuracy |
| --- | --- |
| `institution_name` | 93.51% (72/77) |
| `document_date` | 90.91% (70/77) |
| `land_area_acres` | 88.89% (16/18) |
| `valid_until` | 90.00% (18/20) |

## Digital vs Scanned PDFs

| PDF Type | Accuracy |
| --- | --- |
| Digital PDFs | 100.00% (172/172) |
| Scanned PDFs | 20.00% (4/20) |

## Mismatches

| Institution ID | Document ID | Field | Expected | Got |
| --- | --- | --- | --- | --- |
| SYN-0011 | land_document | document_date | 2026-06-06 | None |
| SYN-0011 | land_document | land_area_acres | 4.5 | None |
| SYN-0011 | building_completion_certificate | document_date | 2026-09-17 | None |
| SYN-0011 | fire_safety_noc | institution_name | Kestrel Heights Engineering Institute | Kestrel Heights Engircs-ing Institute _ ' |
| SYN-0011 | fire_safety_noc | document_date | 2026-06-03 | None |
| SYN-0011 | fire_safety_noc | valid_until | 2028-02-03 | None |
| SYN-0018 | affidavit | institution_name | Riverbend Institute of Engineering | a Riverbend Institute of Engineering |
| SYN-0018 | affidavit | document_date | 2026-07-20 | None |
| SYN-0018 | land_document | institution_name | Riverbend Institute of Engineering | None |
| SYN-0018 | land_document | document_date | 2026-08-15 | 2026-06-18 |
| SYN-0018 | land_document | land_area_acres | 7.3 | None |
| SYN-0018 | building_completion_certificate | institution_name | Riverbend Institute of Engineering | oe Riverbend Insikute of Enginesting |
| SYN-0018 | building_completion_certificate | document_date | 2026-06-13 | None |
| SYN-0018 | fire_safety_noc | institution_name | Riverbend Institute of Engineering | None |
| SYN-0018 | fire_safety_noc | document_date | 2026-10-19 | None |
| SYN-0018 | fire_safety_noc | valid_until | 2027-07-22 | None |

## Reference Number Accuracy (Reported Separately)

- **Overall `reference_number`:** 96.10% (74/77)
- **Digital PDFs:** 100.00% (69/69)
- **Scanned PDFs:** 62.50% (5/8)

| Institution ID | Document ID | Expected | Got |
| --- | --- | --- | --- |
| SYN-0011 | fire_safety_noc | FIR-2026-0011 | None |
| SYN-0018 | building_completion_certificate | BLD-2026-0018 | None |
| SYN-0018 | fire_safety_noc | FIR-2026-0018 | None |

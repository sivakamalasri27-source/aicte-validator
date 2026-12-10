# Field Extraction Evaluation Results (noisy)

- **Dataset:** `noisy` (`synthetic_apps_noisy`)
- **Institutions evaluated:** 20
- **Documents evaluated:** 77
- **Overall field accuracy:** 52.08% (100/192)

## Per-Field Accuracy

| Field | Accuracy |
| --- | --- |
| `institution_name` | 51.95% (40/77) |
| `document_date` | 51.95% (40/77) |
| `land_area_acres` | 61.11% (11/18) |
| `valid_until` | 45.00% (9/20) |

## Digital vs Scanned PDFs

| PDF Type | Accuracy |
| --- | --- |
| Digital PDFs | 58.14% (100/172) |
| Scanned PDFs | 0.00% (0/20) |

## Mismatches

| Institution ID | Document ID | Field | Expected | Got |
| --- | --- | --- | --- | --- |
| SYN-0001 | land_document | institution_name | Aurora Valley Institute of Technology | None |
| SYN-0001 | land_document | document_date | 2026-04-16 | None |
| SYN-0001 | land_document | land_area_acres | 4.2 | None |
| SYN-0001 | building_completion_certificate | institution_name | Aurora Valley Institute of Technology | None |
| SYN-0001 | building_completion_certificate | document_date | 2026-11-23 | None |
| SYN-0001 | fire_safety_noc | institution_name | Aurora Valley Institute of Technology | None |
| SYN-0001 | fire_safety_noc | document_date | 2026-05-02 | None |
| SYN-0001 | fire_safety_noc | valid_until | 2027-05-29 | None |
| SYN-0002 | fire_safety_noc | institution_name | Bluebell Ridge Engineering College | None |
| SYN-0002 | fire_safety_noc | document_date | 2026-10-16 | None |
| SYN-0002 | fire_safety_noc | valid_until | 2027-06-27 | None |
| SYN-0003 | affidavit | institution_name | Crescent Peak Polytechnic Institute | None |
| SYN-0003 | affidavit | document_date | 2026-05-13 | None |
| SYN-0003 | land_document | institution_name | Crescent Peak Polytechnic Institute | None |
| SYN-0003 | land_document | document_date | 2026-08-30 | None |
| SYN-0003 | land_document | land_area_acres | 2.8 | None |
| SYN-0003 | building_completion_certificate | institution_name | Crescent Peak Polytechnic Institute | None |
| SYN-0003 | building_completion_certificate | document_date | 2026-10-29 | None |
| SYN-0004 | affidavit | institution_name | Dawnstar Technical Academy | None |
| SYN-0004 | affidavit | document_date | 2026-08-25 | None |
| SYN-0004 | land_document | institution_name | Dawnstar Technical Academy | None |
| SYN-0004 | land_document | document_date | 2026-04-22 | None |
| SYN-0004 | land_document | land_area_acres | 5.6 | None |
| SYN-0005 | affidavit | institution_name | Emerald Meadow College of Engineering | None |
| SYN-0005 | affidavit | document_date | 2026-11-13 | None |
| SYN-0006 | affidavit | institution_name | Falcon Crest Institute of Management | None |
| SYN-0006 | affidavit | document_date | 2026-08-20 | None |
| SYN-0006 | fire_safety_noc | institution_name | Falcon Crest Institute of Management | None |
| SYN-0006 | fire_safety_noc | document_date | 2026-04-26 | None |
| SYN-0006 | fire_safety_noc | valid_until | 2026-05-08 | None |
| SYN-0007 | affidavit | institution_name | Goldleaf Horizon Engineering School | None |
| SYN-0007 | affidavit | document_date | 2026-06-30 | None |
| SYN-0007 | building_completion_certificate | institution_name | Goldleaf Horizon Engineering School | None |
| SYN-0007 | building_completion_certificate | document_date | 2026-05-28 | None |
| SYN-0007 | fire_safety_noc | institution_name | Goldleaf Horizon Enginering School | None |
| SYN-0007 | fire_safety_noc | document_date | 2026-11-13 | None |
| SYN-0007 | fire_safety_noc | valid_until | 2028-02-10 | None |
| SYN-0008 | affidavit | institution_name | Harborview Institute of Applied Sciences | None |
| SYN-0008 | affidavit | document_date | 2026-09-27 | None |
| SYN-0009 | fire_safety_noc | institution_name | Ironwood Technical University Campus | None |
| SYN-0009 | fire_safety_noc | document_date | 2026-07-31 | None |
| SYN-0009 | fire_safety_noc | valid_until | 2028-01-28 | None |
| SYN-0011 | affidavit | institution_name | Kestrel Heights Engineering Institute | None |
| SYN-0011 | affidavit | document_date | 2026-10-02 | None |
| SYN-0011 | land_document | institution_name | Kestrel Heights Engineering Institute | None |
| SYN-0011 | land_document | document_date | 2026-06-06 | None |
| SYN-0011 | land_document | land_area_acres | 4.5 | None |
| SYN-0011 | building_completion_certificate | institution_name | Kestrel Heights Engineering Institute | None |
| SYN-0011 | building_completion_certificate | document_date | 2026-09-17 | None |
| SYN-0011 | fire_safety_noc | institution_name | Kestrel Heights Engineering Institute | None |
| SYN-0011 | fire_safety_noc | document_date | 2026-06-03 | None |
| SYN-0011 | fire_safety_noc | valid_until | 2028-02-03 | None |
| SYN-0012 | land_document | institution_name | Larkspur Valley Polytechnic | None |
| SYN-0012 | land_document | document_date | 2026-06-22 | None |
| SYN-0012 | land_document | land_area_acres | 3.0 | None |
| SYN-0012 | building_completion_certificate | institution_name | Larkspur Valley Polytechnic | None |
| SYN-0012 | building_completion_certificate | document_date | 2026-06-15 | None |
| SYN-0013 | land_document | institution_name | Maplebrook Institute of Technology | None |
| SYN-0013 | land_document | document_date | 2026-10-14 | None |
| SYN-0013 | land_document | land_area_acres | 5.2 | None |
| SYN-0013 | building_completion_certificate | institution_name | Maplebrook Institute of Technology | None |
| SYN-0013 | building_completion_certificate | document_date | 2026-07-29 | None |
| SYN-0014 | affidavit | institution_name | Northwind College of Architecture | None |
| SYN-0014 | affidavit | document_date | 2026-06-01 | None |
| SYN-0014 | fire_safety_noc | institution_name | Northwind College of Architecture | None |
| SYN-0014 | fire_safety_noc | document_date | 2026-09-29 | None |
| SYN-0014 | fire_safety_noc | valid_until | 2028-02-22 | None |
| SYN-0015 | fire_safety_noc | institution_name | Oakridge Summit Engineering College | None |
| SYN-0015 | fire_safety_noc | document_date | 2026-11-10 | None |
| SYN-0015 | fire_safety_noc | valid_until | 2026-07-15 | None |
| SYN-0017 | building_completion_certificate | institution_name | Quartzite Hill College of Computing | None |
| SYN-0017 | building_completion_certificate | document_date | 2026-05-25 | None |
| SYN-0017 | fire_safety_noc | institution_name | Quartzite Hill College of Computing | None |
| SYN-0017 | fire_safety_noc | document_date | 2026-10-01 | None |
| SYN-0017 | fire_safety_noc | valid_until | 2028-02-07 | None |
| SYN-0018 | affidavit | institution_name | Riverbend Institute of Engineering | None |
| SYN-0018 | affidavit | document_date | 2026-07-20 | None |
| SYN-0018 | land_document | institution_name | Riverbend Institute of Engineering | None |
| SYN-0018 | land_document | document_date | 2026-08-15 | None |
| SYN-0018 | land_document | land_area_acres | 7.3 | None |
| SYN-0018 | building_completion_certificate | institution_name | Riverbend Institute of Engineering | None |
| SYN-0018 | building_completion_certificate | document_date | 2026-06-13 | None |
| SYN-0018 | fire_safety_noc | institution_name | Riverbend Institute of Engineering | None |
| SYN-0018 | fire_safety_noc | document_date | 2026-10-19 | None |
| SYN-0018 | fire_safety_noc | valid_until | 2027-07-22 | None |
| SYN-0019 | affidavit | institution_name | Silvercrest Technical College | None |
| SYN-0019 | affidavit | document_date | 2026-10-20 | None |
| SYN-0019 | fire_safety_noc | institution_name | Silvercrest Technical College | None |
| SYN-0019 | fire_safety_noc | document_date | 2026-08-07 | None |
| SYN-0019 | fire_safety_noc | valid_until | 2028-01-01 | None |
| SYN-0020 | affidavit | institution_name | Timberline Valley Institute of Design | None |
| SYN-0020 | affidavit | document_date | 2026-08-14 | None |

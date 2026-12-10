# Extraction Diagnosis on Noisy Dataset (`data/synthetic_apps_noisy/`)

Baseline results from [extraction_results_noisy_baseline.md](extraction_results_noisy_baseline.md):
- **Overall:** `52.08% (100/192)` — **92 mismatches** out of 192 evaluated fields
- **Digital PDFs:** `58.14% (100/172)` — **72 mismatches**
- **Scanned PDFs:** `0.00% (0/20)` — **20 mismatches**

## Root Cause Summary (All 92 Mismatches)

| Root Cause | Count | Example |
| --- | --- | --- |
| **(a) Label wording not recognised** (primary cause on digital variant-layout non-date fields; also affects digital date fields) | 34 *(+38 date fields also have variant labels)* | `SYN-0001/land_document`: `Name of Institution` and `Area of Land (in acres)` instead of `Institution Name` / `Land Area` |
| **(b) Date format not parsed** (written month / `"up to ..."` wording, combined with variant label `Date of Issue` / `Validity`) | 38 | `SYN-0001/land_document`: `Date of Issue` / `16 April 2026`; `SYN-0001/fire_safety_noc`: `Validity` / `up to 29 May 2027` |
| **(c) OCR text empty or garbled** (scanned PDFs degraded at 100–150 DPI with rotation, blur, and speckle noise) | 20 | `SYN-0011/affidavit`: `i “institution N Naive: Kesirel Hens Ervineoing Institute ;`, `+ Document Date: 02/1 0/2026` |
| **(d) Field present but regex too strict** (co-occurring in all 72 digital variant-layout fields because PyMuPDF splits two-column tables onto consecutive lines) | *(72 co-occurring)* | `SYN-0001/land_document`: `Name of Institution\nAurora Valley Institute of Technology` (label on line 1, value on line 2 with no colon) |
| **(e) Other** | 0 | — |

> **Count reconciliation:** `34 + 38 + 20 = 92` mismatches total. Every one of the 72 digital mismatches occurs in documents using the variant two-column table layout (`a` + `d`, plus `b` for the 38 date fields).

---

## Scanned PDF Investigation (`0.00%`, `0/20`)

The `0.00%` accuracy on scanned PDFs is **an OCR quality problem (plus variant labels/table borders on half of the scanned docs), NOT a pipeline or evaluation bug**:
- `extract_text` correctly detects `< 20` digital characters and switches to `method="ocr"`.
- `evaluate_extraction.py` correctly matches against `extraction_truth.csv`.
- However, the combination of `100–150` DPI rendering, `±2°` rotation, Gaussian blur, and salt-and-pepper speckle noise causes Tesseract to drop characters, misread letters/digits, and insert spurious punctuation/table-border `|` characters.

### Raw OCR Text Samples (3 Scanned Documents)

1. **`SYN-0011/affidavit.pdf` (`method=ocr`):**
   ```text
   | “AICTE EVALUATION COBY - SYNTHETIC:TEST DOCUMENT (INTERNAL)
   | CERTIFIED TRUE COPY
   _ AFFIDAVIT FOR EXT ENSION OF F APPROVAL (EA)
   i “institution N Naive: Kesirel Hens Ervineoing Institute ;
   Institution 1D: SYN-0011 | oe a .
   + Document Date: 02/1 0/2026
   ...
   ```
   *Why it failed:* `"Institution Name"` was OCR'd as `“institution N Naive:`, the institution name was garbled (`Kesirel Hens Ervineoing Institute ;`), and `"02/10/2026"` became `"02/1 0/2026"`.

2. **`SYN-0011/land_document.pdf` (`method=ocr`):**
   ```text
   |” -/ -AICTE EVALUATION-COPY - SYNTHETIC TEST DOCUMENT (INTERNAL)
   | CERTIFIED TAUE COPY.
   ~~ LAND OWNERSHIP.AND AREA CERTIFICATE
   “| Name of institution, | Kestrel Heights Engineering institute,
   _ | AICTE:Ref. iD. | syN-oott.
   “| 6 June 2026. -
   : ; Area of Land (in acres) . a 450%
   ```
   *Why it failed:* Table borders turned into `|`, `"Date of Issue"` disappeared completely, `"4.5"` turned into `"450%"`, and variant labels (`Name of institution`, `Area of Land (in acres)`) were unrecognised.

3. **`SYN-0018/fire_safety_noc.pdf` (`method=ocr`):**
   ```text
   os FIRE SAFETY NO OBJECTION CERTIFICATE (Noo)
   J Poe ie Een
   "AICTE Rei. Dn. |
   of uprte 22 July 2027, 9" >
   ```
   *Why it failed:* Low DPI + noise + table lines caused Tesseract to drop/garble the name and date rows and read `"up to 22 July 2027"` as `of uprte 22 July 2027, 9" >`.

# Field Extraction Improvement Report

This report compares baseline extraction against the improved extractor (`extractor.py` + `ocr.py` preprocessing) across:
- **Clean** (`data/synthetic_apps/`, seed 42)
- **Noisy (tuned)** (`data/synthetic_apps_noisy/`, seed 42)
- **Holdout (honest)** (`data/synthetic_apps_noisy_holdout/`, seed 7 — unseen random choices)

## Before / After Accuracy Comparison

| Metric | Clean (After) | Noisy Baseline (Before, seed 42) | Noisy Tuned (After, seed 42) | Holdout Noisy (Honest, seed 7) |
| --- | --- | --- | --- | --- |
| **Overall** | **100.00%** (192/192) | **52.08%** (100/192) | **91.67%** (176/192) | **91.67%** (176/192) |
| `institution_name` | 100.00% (77/77) | 51.95% (40/77) | 93.51% (72/77) | 92.21% (71/77) |
| `document_date` | 100.00% (77/77) | 51.95% (40/77) | 90.91% (70/77) | 90.91% (70/77) |
| `land_area_acres` | 100.00% (18/18) | 61.11% (11/18) | 88.89% (16/18) | 94.74% (18/19) |
| `valid_until` | 100.00% (20/20) | 45.00% (9/20) | 90.00% (18/20) | 89.47% (17/19) |
| **Digital PDFs** | 100.00% (172/172) | 58.14% (100/172) | 100.00% (172/172) | 100.00% (172/172) |
| **Scanned PDFs** | 100.00% (20/20) | 0.00% (0/20) | 20.00% (4/20) | 20.00% (4/20) |

## What Fixed the Digital Mismatches (58.14% -> 100.00%)
1. **Config-driven label variants** (`LABEL_VARIANTS` in `backend/app/config.py`): supports `"Name of Institution"`, `"Name of the Institute"`, `"Date of Issue"`, `"Area of Land (in acres)"`, `"Validity"`, etc.
2. **Multi-line two-column table support**: when a label appears alone on a line (no colon), `extractor.py` reads the value from the next non-empty line (guarded so it never steals another field's label).
3. **Additional date formats**: parses `DD/MM/YYYY`, `DD-MM-YYYY`, `15 March 2027`, `March 15, 2027`, and `"up to ..."` phrasing into ISO `YYYY-MM-DD`, returning `None` for invalid or ambiguous dates.

## What Improved Scanned PDFs (0.00% -> 20.00%) & Remaining Failure Types
- **OCR preprocessing** (`backend/app/core/ocr.py`): grayscale -> 3x3 median denoise -> cubic upscale -> projection-variance deskew -> Otsu binarization -> morphological table-border removal -> `--psm 6` vs `--psm 4` selection.
- **Remaining failure types (honestly left unguessed):**
  1. **Low-DPI character & digit corruption (`100–150` DPI + blur + speckle):** e.g., `"3.1"` OCR'd as `"34.0"` (`SYN-0006` holdout), `"Riverbend Institute of Engineering"` OCR'd as `"Riverbend Insitute otEngnestng"`, `"19 October 2026"` OCR'd as `"19 Grsaber 2028"`.
  2. **Leading/trailing OCR speckle fragments on text values:** e.g., `"a Riverbend Institute of Engineering"`, `"Jade Spring College of Pharmacy —"`.
  3. **Dropped/broken characters in date strings & labels on heavy scans:** e.g., `"02/1 0/2026"` or missing `"Date of Issue"` label, which return `None` rather than guessing.

Detailed per-mismatch tables are available in:
- [extraction_results_noisy_baseline.md](extraction_results_noisy_baseline.md)
- [extraction_results_noisy_after.md](extraction_results_noisy_after.md)
- [extraction_results_holdout.md](extraction_results_holdout.md)

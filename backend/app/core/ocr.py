import copy
import hashlib
import json
from pathlib import Path
import re
import time

import cv2
import numpy as np
from PIL import Image
import pymupdf
import pytesseract

from backend.app import config
from backend.app.config import LABEL_VARIANTS, TESSERACT_CMD

# Minimum number of non-whitespace characters needed to treat a page as digital text
MIN_TEXT_CHARS = 20
# Resolution used when rendering scanned PDF pages for OCR
OCR_DPI = 200
# Target minimum width (pixels) before upscaling low-DPI scans for OCR
MIN_OCR_WIDTH = 1800

# In-memory OCR cache keyed by (abs_path, file_size, mtime_ns, ocr_config_version)
_OCR_MEMORY_CACHE: dict[tuple[str, int, int, str], list[dict]] = {}


def _ocr_cache_key(path: Path) -> tuple[str, int, int, str]:
    stat = path.stat()
    tess_cmd = getattr(config, "TESSERACT_CMD", TESSERACT_CMD)
    cfg_ver = (
        f"{config.OCR_CONFIG_VERSION}|dpi={OCR_DPI}|"
        f"minchars={MIN_TEXT_CHARS}|minw={MIN_OCR_WIDTH}|tess={tess_cmd}"
    )
    return (str(path.resolve()), stat.st_size, stat.st_mtime_ns, cfg_ver)


def _ocr_disk_cache_path(key: tuple[str, int, int, str]) -> Path:
    digest = hashlib.sha256("|".join(map(str, key)).encode("utf-8")).hexdigest()
    return Path(config.OCR_CACHE_DIR) / f"{digest}.json"


def clear_ocr_cache(clear_disk: bool = False) -> None:
    """Clear in-memory OCR cache and optionally remove cached disk JSON files."""
    _OCR_MEMORY_CACHE.clear()
    if clear_disk:
        cache_dir = Path(config.OCR_CACHE_DIR)
        if cache_dir.is_dir():
            for p in cache_dir.glob("*.json"):
                p.unlink(missing_ok=True)


def _estimate_skew_angle(gray: np.ndarray) -> float:
    """Estimate small skew angle (-5 to +5 deg) by maximizing horizontal projection variance."""
    _, w = gray.shape
    scale = min(1.0, 600.0 / w)
    small = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)

    # Invert binary so text/ink pixels are white (1) on black (0)
    _, binary_inv = cv2.threshold(
        small, 0, 1, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU
    )
    sh, sw = binary_inv.shape
    center = (sw / 2.0, sh / 2.0)

    best_angle = 0.0
    best_score = -1.0

    for angle_tenth in range(-50, 51, 2):  # -5.0 to +5.0 degrees in 0.2 deg steps
        angle = angle_tenth / 10.0
        matrix = cv2.getRotationMatrix2D(center, angle, 1.0)
        rotated = cv2.warpAffine(
            binary_inv,
            matrix,
            (sw, sh),
            flags=cv2.INTER_NEAREST,
            borderMode=cv2.BORDER_CONSTANT,
            borderValue=0,
        )
        row_sums = rotated.sum(axis=1, dtype=np.float64)
        score = float(np.var(row_sums))
        if score > best_score:
            best_score = score
            best_angle = angle

    return best_angle


def _remove_table_lines(binary: np.ndarray) -> np.ndarray:
    """Remove long horizontal and vertical lines (e.g. table borders) from a binary page."""
    inv = cv2.bitwise_not(binary)

    horiz_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (80, 1))
    vert_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (1, 80))

    horiz_lines = cv2.morphologyEx(inv, cv2.MORPH_OPEN, horiz_kernel)
    vert_lines = cv2.morphologyEx(inv, cv2.MORPH_OPEN, vert_kernel)

    lines_mask = cv2.bitwise_or(horiz_lines, vert_lines)
    # Slightly dilate line mask so anti-aliased border edges are also cleared
    lines_mask = cv2.dilate(lines_mask, np.ones((3, 3), np.uint8), iterations=1)

    cleaned_inv = cv2.subtract(inv, lines_mask)
    return cv2.bitwise_not(cleaned_inv)


def _preprocess_for_ocr(image: Image.Image) -> Image.Image:
    """Apply grayscale, denoise, upscale, deskew, Otsu thresholding, and border cleanup."""
    gray = cv2.cvtColor(np.array(image), cv2.COLOR_RGB2GRAY)

    # 1. Remove single-pixel scan speckles before upscaling enlarges them
    denoised = cv2.medianBlur(gray, 3)

    # 2. Upscale small/low-DPI images so character strokes reach ~200-300 DPI equivalent
    _, width = denoised.shape
    if width < MIN_OCR_WIDTH:
        scale = max(2.0, MIN_OCR_WIDTH / width)
        denoised = cv2.resize(
            denoised,
            None,
            fx=scale,
            fy=scale,
            interpolation=cv2.INTER_CUBIC,
        )

    # 3. Estimate and correct skew angle
    angle = _estimate_skew_angle(denoised)
    if abs(angle) > 0.1:
        uh, uw = denoised.shape
        matrix = cv2.getRotationMatrix2D((uw / 2.0, uh / 2.0), angle, 1.0)
        denoised = cv2.warpAffine(
            denoised,
            matrix,
            (uw, uh),
            flags=cv2.INTER_CUBIC,
            borderMode=cv2.BORDER_CONSTANT,
            borderValue=255,
        )

    # 4. Lightly smooth post-warp artifacts, binarize with Otsu, and strip table borders
    denoised = cv2.medianBlur(denoised, 3)
    _, binary = cv2.threshold(
        denoised, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU
    )
    cleaned = _remove_table_lines(binary)
    return Image.fromarray(cleaned)


def _count_expected_labels(text: str) -> int:
    """Count how many expected field label variants appear in OCR text."""
    normalized = re.sub(r"\s+", " ", text.lower())
    score = 0
    for variants in LABEL_VARIANTS.values():
        if any(variant.lower() in normalized for variant in variants):
            score += 1
    return score


def _compute_mean_confidence(image: Image.Image, psm: int) -> float:
    """Compute mean Tesseract word confidence (0-100) for the given page image and PSM."""
    data = pytesseract.image_to_data(
        image,
        config=f"--psm {psm}",
        output_type=pytesseract.Output.DICT,
    )
    confs: list[float] = []
    texts = data.get("text", [])
    raw_confs = data.get("conf", [])
    for word, raw_conf in zip(texts, raw_confs):
        if not str(word).strip():
            continue
        try:
            val = float(raw_conf)
        except (TypeError, ValueError):
            continue
        if val >= 0:
            confs.append(val)
    if not confs:
        return 0.0
    return round(sum(confs) / len(confs), 2)


def _run_tesseract_with_psm_selection(image: Image.Image) -> tuple[str, float]:
    """Run Tesseract with psm 6 and psm 4, returning (best_text, mean_confidence)."""
    candidates: list[tuple[int, int, int, str]] = []
    for psm in (6, 4):
        try:
            text = pytesseract.image_to_string(image, config=f"--psm {psm}")
        except (pytesseract.TesseractNotFoundError, FileNotFoundError) as exc:
            tess_cmd = getattr(config, "TESSERACT_CMD", TESSERACT_CMD)
            raise RuntimeError(
                f"Tesseract OCR is not installed or not found at '{tess_cmd}'. "
                "Install Tesseract OCR or set the TESSERACT_CMD environment variable."
            ) from exc

        label_hits = _count_expected_labels(text)
        char_count = len(text.strip())
        candidates.append((label_hits, char_count, psm, text))

    # Pick the candidate with highest label count (tie-break by text length)
    candidates.sort(key=lambda item: (item[0], item[1]), reverse=True)
    _, _, best_psm, best_text = candidates[0]
    confidence = _compute_mean_confidence(image, best_psm)
    return best_text, confidence


def extract_text(
    pdf_path: str | Path,
    max_pages: int | None = None,
    time_budget_seconds: float | None = None,
) -> list[dict]:
    """Extract text from each page of a PDF, falling back to Tesseract OCR for scanned pages."""
    path = Path(pdf_path)

    # Check that the PDF file exists before attempting to open it
    if not path.is_file():
        raise FileNotFoundError(f"PDF file not found: {path}")

    start_time = time.monotonic()
    if time_budget_seconds is not None and time_budget_seconds <= 0:
        raise TimeoutError(
            f"Extraction exceeded time budget of {time_budget_seconds:.1f}s (stopped at page 1)."
        )

    cache_key = _ocr_cache_key(path)
    cached_pages = _OCR_MEMORY_CACHE.get(cache_key)
    if cached_pages is None:
        disk_path = _ocr_disk_cache_path(cache_key)
        if disk_path.is_file():
            try:
                payload = json.loads(disk_path.read_text(encoding="utf-8"))
                if isinstance(payload, dict) and isinstance(payload.get("pages"), list):
                    cached_pages = payload["pages"]
                    _OCR_MEMORY_CACHE[cache_key] = copy.deepcopy(cached_pages)
            except (OSError, ValueError):
                cached_pages = None

    if cached_pages is not None:
        if max_pages is not None and len(cached_pages) > max_pages:
            raise ValueError(
                f"PDF has {len(cached_pages)} pages, which exceeds the maximum limit of {max_pages} pages."
            )
        return copy.deepcopy(cached_pages)

    # Point pytesseract to the configured Tesseract executable
    pytesseract.pytesseract.tesseract_cmd = getattr(config, "TESSERACT_CMD", TESSERACT_CMD)

    # Open the PDF and raise a clear error if it is corrupted or unreadable
    try:
        doc = pymupdf.open(path)
    except Exception as exc:
        raise ValueError(
            f"Unable to open PDF '{path}'. The file may be corrupted or invalid: {exc}"
        ) from exc

    pages_output: list[dict] = []

    try:
        if max_pages is not None and doc.page_count > max_pages:
            raise ValueError(
                f"PDF has {doc.page_count} pages, which exceeds the maximum limit of {max_pages} pages."
            )

        for page_num, page in enumerate(doc, start=1):
            if (
                time_budget_seconds is not None
                and (time.monotonic() - start_time) > time_budget_seconds
            ):
                raise TimeoutError(
                    f"Extraction exceeded time budget of {time_budget_seconds:.1f}s "
                    f"(stopped at page {page_num} of {doc.page_count})."
                )
            # Try extracting embedded digital text first
            try:
                text = page.get_text("text") or ""
            except Exception as exc:
                raise ValueError(
                    f"Unable to read page {page_num} of PDF '{path}': {exc}"
                ) from exc

            if len(text.strip()) >= MIN_TEXT_CHARS:
                pages_output.append(
                    {
                        "page": page_num,
                        "text": text.strip(),
                        "method": "text",
                        "confidence": None,
                    }
                )
                continue

            # Fewer than 20 characters found: render page at 200 DPI, preprocess, and run OCR
            try:
                pix = page.get_pixmap(dpi=OCR_DPI, alpha=False)
            except Exception as exc:
                raise ValueError(
                    f"Unable to render page {page_num} of PDF '{path}': {exc}"
                ) from exc

            raw_image = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
            processed_image = _preprocess_for_ocr(raw_image)
            ocr_text, confidence = _run_tesseract_with_psm_selection(processed_image)

            pages_output.append(
                {
                    "page": page_num,
                    "text": ocr_text.strip(),
                    "method": "ocr",
                    "confidence": confidence,
                }
            )
    finally:
        doc.close()

    _OCR_MEMORY_CACHE[cache_key] = copy.deepcopy(pages_output)
    try:
        disk_path = _ocr_disk_cache_path(cache_key)
        disk_path.parent.mkdir(parents=True, exist_ok=True)
        disk_path.write_text(
            json.dumps({"key": list(cache_key), "pages": pages_output}),
            encoding="utf-8",
        )
    except OSError:
        pass

    return pages_output

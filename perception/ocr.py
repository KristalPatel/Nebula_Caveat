"""OCR engine wrapper (Tesseract, English + Hindi + Gujarati). Free and open source.

Set TESSERACT_CMD to the tesseract executable if it is not on PATH. On Windows the
UB Mannheim installer puts it in C:\\Program Files\\Tesseract-OCR. Language packs
eng, hin, guj must be installed (tesseract --list-langs).
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
from pathlib import Path

import cv2
import numpy as np
import pytesseract

from perception.layout import Page, Word

WANTED_LANGS = ("eng", "hin", "guj")
CACHE_DIR = Path(os.environ.get("CAVEAT_CACHE", ".cache/caveat_ocr"))
_WIN_DEFAULTS = [r"C:\Program Files\Tesseract-OCR\tesseract.exe", r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"]


class OcrUnavailable(RuntimeError):
    pass


def _configure() -> None:
    cmd = os.environ.get("TESSERACT_CMD")
    if not cmd and not shutil.which("tesseract"):
        cmd = next((p for p in _WIN_DEFAULTS if Path(p).exists()), None)
    if cmd:
        pytesseract.pytesseract.tesseract_cmd = cmd
    elif not shutil.which("tesseract"):
        raise OcrUnavailable("Tesseract is not installed. Install it and the eng, hin and guj language packs.")


def available_langs() -> list[str]:
    _configure()
    try:
        return pytesseract.get_languages(config="")
    except Exception as e:  # noqa: BLE001
        raise OcrUnavailable(f"Could not run Tesseract: {e}") from e


def pick_langs(requested: tuple[str, ...] = WANTED_LANGS) -> str:
    have = set(available_langs())
    use = [l for l in requested if l in have]
    if not use:
        raise OcrUnavailable("None of the OCR language packs (eng, hin, guj) are installed.")
    return "+".join(use)


def ocr_image(
    gray: np.ndarray,
    page_index: int,
    langs: str | None = None,
    use_cache: bool = True,
) -> Page:
    """Run Tesseract with an optional disk cache; return a Page of words."""
    langs = langs or pick_langs()
    encoded = cv2.imencode(".png", gray)[1].tobytes()
    key = hashlib.sha1(encoded + f"{langs}|6".encode()).hexdigest()
    cache_file = CACHE_DIR / f"{key}.json"

    if use_cache and cache_file.exists():
        records = json.loads(cache_file.read_text(encoding="utf-8"))
        words = [
            Word(text, *bbox, conf)
            for text, bbox, conf in records
        ]
        return Page(page_index, words, "tesseract").build_lines()

    h, w = gray.shape[:2]
    data = pytesseract.image_to_data(
        gray, lang=langs, config="--psm 6",
        output_type=pytesseract.Output.DICT
    )
    words: list[Word] = []
    for i, txt in enumerate(data["text"]):
        txt = (txt or "").strip()
        try:
            conf = float(data["conf"][i])
        except (TypeError, ValueError):
            conf = -1
        if not txt or conf < 0:
            continue
        x, y, bw, bh = data["left"][i], data["top"][i], data["width"][i], data["height"][i]
        words.append(
            Word(
                txt, x / w, y / h, (x + bw) / w, (y + bh) / h,
                max(0.0, min(conf / 100.0, 1.0))
            )
        )

    if use_cache:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        records = [[word.text, [word.x0, word.y0, word.x1, word.y1], word.conf] for word in words]
        cache_file.write_text(
            json.dumps(records, ensure_ascii=False), encoding="utf-8"
        )

    return Page(page_index, words, "tesseract").build_lines()


def mean_conf(page: Page) -> float:
    return sum(w.conf for w in page.words) / len(page.words) if page.words else 0.0


def script_counts(page: Page) -> tuple[int, int]:
    letters = [c for w in page.words for c in w.text if c.isalpha()]
    return (sum(1 for c in letters if 0x0900 <= ord(c) <= 0x097F), sum(1 for c in letters if 0x0A80 <= ord(c) <= 0x0AFF))


def indic_share(page: Page) -> float:
    """Share of Hindi/Gujarati letters among all letters on the page."""
    letters = [c for w in page.words for c in w.text if c.isalpha()]
    if not letters:
        return 0.0
    return sum(1 for c in letters if 0x0900 <= ord(c) <= 0x097F or 0x0A80 <= ord(c) <= 0x0AFF) / len(letters)


def ocr_image_auto(gray: np.ndarray, page_index: int, langs: str | None = None, use_cache: bool = True) -> Page:
    """English first (fast and most accurate on Latin text). If the page reads poorly it may
    be Hindi/Gujarati, so also try all installed packs and keep whichever reads more confidently."""
    if langs:
        return ocr_image(gray, page_index, langs, use_cache=use_cache)
    all_langs = pick_langs()
    first = ocr_image(gray, page_index, "eng" if "eng" in all_langs else all_langs, use_cache=use_cache)
    if all_langs == "eng" or mean_conf(first) >= 0.82:
        return first
    second = ocr_image(gray, page_index, all_langs, use_cache=use_cache)
    if not (mean_conf(second) > mean_conf(first) and indic_share(second) > 0.15):
        return first
    # Hindi and Gujarati glyphs get confused when both packs run together: if one script clearly
    # dominates, re-read with English plus only that pack.
    dev, guj = script_counts(second)
    for lang, n, other in (("hin", dev, guj), ("guj", guj, dev)):
        if lang in all_langs.split("+") and n > 0 and n >= 3 * other:
            third = ocr_image(gray, page_index, f"eng+{lang}", use_cache=use_cache)
            return third if mean_conf(third) >= mean_conf(second) - 0.03 else second
    return second

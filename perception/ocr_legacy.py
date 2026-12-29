"""Tesseract wrapper (engine choice recorded in docs). Words come back with fractional boxes
and 0-1 confidence. Results are cached on disk by image hash so re-runs are fast."""
from __future__ import annotations
import hashlib
import json
import os
import re
from pathlib import Path
import cv2
import numpy as np
from .common import Word

DEFAULT_LANGS = "eng+hin+guj"
CACHE_DIR = Path(os.environ.get("CAVEAT_CACHE", ".cache/caveat_ocr"))


def available_langs() -> set:
    import pytesseract
    try:
        return set(pytesseract.get_languages(config=""))
    except Exception:  # noqa: BLE001
        return set()


def pick_langs(wanted: str = DEFAULT_LANGS) -> str:
    have = available_langs()
    use = [l for l in wanted.split("+") if l in have] or ["eng"]
    return "+".join(use)


def ocr_image(img: np.ndarray, langs: str = DEFAULT_LANGS, psm: int = 6, use_cache: bool = True) -> list:
    import pytesseract
    langs = pick_langs(langs)
    key = hashlib.sha1(cv2.imencode(".png", img)[1].tobytes() + f"{langs}|{psm}".encode()).hexdigest()
    cf = CACHE_DIR / f"{key}.json"
    if use_cache and cf.exists():
        return [Word(t, tuple(b), c) for t, b, c in json.loads(cf.read_text(encoding="utf-8"))]
    H, W = img.shape[:2]
    d = pytesseract.image_to_data(img, lang=langs, config=f"--oem 1 --psm {psm}",
                                  output_type=pytesseract.Output.DICT)
    words = []
    for i, t in enumerate(d["text"]):
        t = (t or "").strip()
        try:
            c = float(d["conf"][i])
        except (TypeError, ValueError):
            c = -1
        if not t or c < 0:
            continue
        x, y, w, h = d["left"][i], d["top"][i], d["width"][i], d["height"][i]
        words.append(Word(t, (x / W, y / H, (x + w) / W, (y + h) / H), round(c / 100.0, 3)))
    if use_cache:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        cf.write_text(json.dumps([[w.text, list(w.bbox), w.conf] for w in words], ensure_ascii=False), encoding="utf-8")
    return words


def detect_script(text: str) -> tuple[str, str]:
    """(language, script) by counting letters per script. Digits and punctuation are ignored."""
    deva = len(re.findall(r"[\u0900-\u097F]", text))
    guj = len(re.findall(r"[\u0A80-\u0AFF]", text))
    lat = len(re.findall(r"[A-Za-z]", text))
    tot = deva + guj + lat
    if tot == 0:
        return "en", "Latin"
    if guj / tot > 0.25 and guj >= deva:
        return "gu", "Gujarati"
    if deva / tot > 0.25:
        return "hi", "Devanagari"
    return "en", "Latin"


def ocr_cell(img: np.ndarray, bbox_frac: tuple, whitelist: str, scale: float = 2.0):
    """Re-read one table cell with English only and a restricted alphabet. Returns (text, conf 0-1)."""
    import pytesseract
    H, W = img.shape[:2]
    x0, y0, x1, y1 = bbox_frac
    pad = 4
    crop = img[max(int(y0 * H) - pad, 0): int(y1 * H) + pad, max(int(x0 * W) - pad, 0): int(x1 * W) + pad]
    if crop.size == 0:
        return "", 0.0
    crop = cv2.resize(crop, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
    try:
        d = pytesseract.image_to_data(crop, lang="eng", config=f"--oem 1 --psm 7 -c tessedit_char_whitelist='{whitelist}'",
                                      output_type=pytesseract.Output.DICT)
    except Exception:  # noqa: BLE001  a failed cell re-read keeps the first reading
        return "", 0.0
    toks, cs = [], []
    for t, c in zip(d["text"], d["conf"]):
        try:
            c = float(c)
        except (TypeError, ValueError):
            continue
        if (t or "").strip() and c >= 0:
            toks.append(t.strip())
            cs.append(c / 100.0)
    return " ".join(toks), (sum(cs) / len(cs) if cs else 0.0)

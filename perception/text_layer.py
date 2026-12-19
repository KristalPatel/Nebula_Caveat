"""Native PDF text: words with boxes, and a test for whether the text layer is usable."""
from __future__ import annotations
import re
import unicodedata
from .common import Word

_OK_RANGES = [(0x0900, 0x097F), (0x0A80, 0x0AFF)]   # Devanagari, Gujarati


def _is_ok_char(ch: str) -> bool:
    cp = ord(ch)
    if any(a <= cp <= b for a, b in _OK_RANGES):
        return True
    cat = unicodedata.category(ch)
    return cat[0] in "LNPSZ" and cp < 0x2FFF


def page_words(page) -> list:
    """pdfplumber page -> list[Word] with fractional boxes."""
    W, H = float(page.width), float(page.height)
    out = []
    for w in page.extract_words(keep_blank_chars=False, use_text_flow=False, x_tolerance=2, y_tolerance=3):
        t = w["text"].strip()
        if t:
            out.append(Word(t, (w["x0"] / W, w["top"] / H, w["x1"] / W, w["bottom"] / H), None))
    return out


def text_quality(words: list) -> dict:
    text = " ".join(w.text for w in words)
    chars = [c for c in text if not c.isspace()]
    n = len(chars)
    if n == 0:
        return {"chars": 0, "ok_ratio": 0.0, "vowel_ratio": 0.0}
    ok = sum(1 for c in chars if _is_ok_char(c) and c != "\ufffd") / n
    latin = [t for t in re.findall(r"[A-Za-z]{3,}", text)]
    vr = (sum(1 for t in latin if re.search(r"[aeiouAEIOU]", t)) / len(latin)) if latin else 1.0
    return {"chars": n, "ok_ratio": ok, "vowel_ratio": vr, "cid": float("(cid:" in text)}


def is_usable(words: list) -> bool:
    q = text_quality(words)
    return q["chars"] >= 30 and q["ok_ratio"] >= 0.9 and q["vowel_ratio"] >= 0.7 and not q.get("cid")

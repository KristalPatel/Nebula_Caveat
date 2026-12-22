"""S1 (part): decide whether a PDF page has a usable text layer."""
from __future__ import annotations

import re

_WORD = re.compile(r"[^\W_]{2,}", re.UNICODE)
CID = re.compile(r"\(cid:\d+\)")


def strip_cid(text: str) -> str:
    """Remove pdfminer (cid:N) placeholders left by some Indic fonts."""
    return CID.sub("", text)


def has_usable_text(text: str, min_chars: int = 40, min_word_ratio: float = 0.5) -> bool:
    """True if the page has enough characters and most tokens look like real words.

    Garbage layers (scans with a junk OCR layer, broken font maps) fail the word-ratio test.
    """
    raw = (text or "").strip()
    t = strip_cid(raw)
    if len(raw) and (len(raw) - len(t)) / len(raw) > 0.25:
        return False  # layer is mostly unmapped glyphs: use OCR instead
    if len(t) < min_chars:
        return False
    tokens = t.split()
    if not tokens:
        return False
    good = sum(1 for tok in tokens if _WORD.search(tok))
    private_use = sum(1 for ch in t if 0xE000 <= ord(ch) <= 0xF8FF or ch == "\ufffd")
    if private_use / max(len(t), 1) > 0.05:
        return False
    return good / len(tokens) >= min_word_ratio

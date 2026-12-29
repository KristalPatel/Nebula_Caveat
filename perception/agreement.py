"""Lowers confidence after extraction, from two measured signals on scanned pages:
input quality, and whether a second OCR reading (the uncleaned image) shows the same value."""
from __future__ import annotations
import re
from rapidfuzz import fuzz
from contracts.schemas import ExtractionResult, Extracted
from . import normalize as N
from .aliases import nfc

# Limits from a test on drawn notices (26 Dec): values went wrong at blur variance 0.3 and noise 13,
# and were still right at 0.8 and 8.6. Low contrast alone caused no errors, so it is not penalised.
MIN_BLUR_VARIANCE, MAX_NOISE = 1.0, 11.0
POOR_QUALITY, DISAGREE = 0.8, 0.6


def quality_factor(q: dict) -> tuple[float, str]:
    """`q` is the measurement of the image as received, before cleaning."""
    bad = []
    if q.get("blur_laplacian_var", MIN_BLUR_VARIANCE) < MIN_BLUR_VARIANCE:
        bad.append("blurred")
    if q.get("noise", 0.0) > MAX_NOISE:
        bad.append("noisy")
    return (POOR_QUALITY, f"input is {' and '.join(bad)} x{POOR_QUALITY:g}") if bad else (1.0, "")


def _norm(text: str) -> str:
    return re.sub(r"[\s|:;,.\-_/()'\"]+", "", N.to_ascii_digits(nfc(text).lower()))


def second_reading(raw: str, snippet: str, second_text: str) -> tuple[bool, str]:
    """Find the same place in the second reading and look for the value there."""
    value, where, page = _norm(raw), _norm(snippet), _norm(second_text)
    if not value or not where:
        return True, ""
    hit = fuzz.partial_ratio_alignment(where, page) if page else None
    if hit is None or hit.score < 50:
        return False, "line not found"
    window = page[max(hit.dest_start - 8, 0):hit.dest_end + 8]
    return value in window, window


def _values(r: ExtractionResult):
    # academic_year is left out: "2026-27" is expanded to "2026-2027", so it never appears as written
    for name in ("ref_no", "issue_date", "issuer", "title"):
        yield name, getattr(r, name)
    for f in r.fields:
        yield f.name, f
    for e in r.events:
        for name in ("course_code", "course_name", "date", "weekday_printed", "start", "end", "venue"):
            yield name, getattr(e, name)


def adjust(result: ExtractionResult, pages: list) -> None:
    by_page = {p.page_no: p for p in pages if p.source != "native"}
    for name, x in _values(result):
        if x.value is None or x.evidence is None or x.evidence.page not in by_page:
            continue
        p = by_page[x.evidence.page]
        factor, note = quality_factor(p.quality)
        notes = [note] if note else []
        if p.second_text is not None:
            same, seen = second_reading(x.raw or x.value, x.evidence.snippet, p.second_text)
            if same:
                notes.append("second reading agrees")
            else:
                factor *= DISAGREE
                notes.append(f"two readings differ x{DISAGREE:g}")
                result.warnings.append(f"second reading differs for {name}: read '{x.raw}', other reading '{seen}'")
        if notes:
            x.confidence = round(x.confidence * factor, 3)
            x.confidence_reason = "; ".join([x.confidence_reason, *notes])

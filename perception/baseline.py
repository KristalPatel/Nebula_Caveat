"""B0 BASELINE: the simple thing a student would write first. Embedded text (or raw single-pass OCR) + regex per line.
No preprocessing, no table structure, no cell re-reads, no claims, no confidence. CAVEAT must beat this honestly."""
from __future__ import annotations
import re
import time
from pathlib import Path
from contracts.schemas import ExtractionResult, Event, Audience
from contracts.helpers import missing, present, unreadable
from .intake import intake
from .common import group_lines, Word
from . import normalize_legacy as N, text_layer as TL, ocr_legacy as OCR, baseline_compat as F


def _legacy_ocr_words(image, page_no: int) -> list:
    """Use the original Week 1 OCR engine and legacy Word representation."""
    return OCR.ocr_image(image, "eng+hin+guj", 6, True)


def _read_lines(path: str, kind: str) -> list:
    from .pipeline import _load_image, _native_words, _render_pdf_page

    lines = []
    if kind == "pdf":
        import pdfplumber

        with pdfplumber.open(path) as pdf:
            for page_no, pg in enumerate(pdf.pages, 1):
                text = pg.extract_text() or ""

                if TL.has_usable_text(text):
                    modern_words = _native_words(pg)
                    words = [
                        Word(w.text, (w.x0, w.y0, w.x1, w.y1), w.conf)
                        for w in modern_words
                    ]
                else:
                    image = _render_pdf_page(Path(path), page_no - 1, scale=250 / 72)
                    words = _legacy_ocr_words(image, page_no)

                lines.extend(group_lines(words))
    else:
        image = _load_image(Path(path))
        lines = group_lines(_legacy_ocr_words(image, 1))

    return lines


def _f(raw, value):
    return present(raw, value, 0.5, "baseline: fixed score, no calibration") if value else unreadable(raw, "not parsed", 0.0)


def baseline_extract(path) -> ExtractionResult:
    t0 = time.time()
    path = str(path)
    it = intake(path)
    m = missing("baseline did not find it")
    if not it.ok:
        return ExtractionResult(doc_id=it.sha256, source_name=Path(path).name, supported=False, unsupported_reason=it.reason,
                                ref_no=m, issue_date=m, issuer=m, title=m, academic_year=m, engine="baseline", seconds=0.0)
    try:
        lines = _read_lines(path, it.kind)
    except Exception as e:  # noqa: BLE001
        return ExtractionResult(doc_id=it.sha256, source_name=Path(path).name, supported=False,
                                unsupported_reason=f"baseline could not read the file ({type(e).__name__})",
                                ref_no=m, issue_date=m, issuer=m, title=m, academic_year=m, engine="baseline", seconds=0.0)
    text = "\n".join(l.text for l in lines)
    ref = next((t for t in F.find_ref_tokens(text)), None)
    d = N.parse_date(text)
    ay = N.parse_academic_year(text)
    title = next((l.text for l in lines if re.search(r"time\s*table|schedule|notice|corrigendum|समय|સમય", l.text, re.I)), None)
    issuer = next((l.text for l in reversed(lines) if F.ROLE.search(l.text) and len(l.text) < 70), None)
    events = []
    for l in lines:
        code, dt = N.parse_course_code(l.text), N.find_dates(l.text)
        if not (code and dt):
            continue
        ts = N.find_times(l.text)
        ven = re.findall(r"\b[A-Z]{1,4}\s?-\s?\d{1,3}[A-Za-z]?\b", l.text)
        wd = next((N.parse_weekday(w.text) for w in l.words if N.parse_weekday(w.text)), None)
        events.append(Event(event_id=f"{it.sha256[:8]}:B{len(events) + 1}", activity="OTHER", course_code=_f(code, code),
                            course_name=m, audience=Audience(), date=_f(l.text, dt[0].iso), weekday_printed=_f(wd, wd) if wd else m,
                            start=_f(l.text, ts[0].hhmm) if ts else m, end=_f(l.text, ts[1].hhmm) if len(ts) > 1 else m,
                            venue=_f(ven[-1], N.clean_venue(ven[-1])) if ven else m))
    return ExtractionResult(
        doc_id=it.sha256, source_name=Path(path).name, supported=True,
        ref_no=_f(ref, ref) if ref else m, issue_date=_f(text, d.iso) if d and d.iso else m, issuer=_f(issuer, issuer) if issuer else m,
        title=_f(title, title) if title else m, academic_year=_f(ay, ay) if ay else m, events=events,
        engine="baseline", seconds=round(time.time() - t0, 3))

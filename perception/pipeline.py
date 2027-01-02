"""File -> ExtractionResult. Never raises: every failure becomes a clear 'unsupported' result or a warning.
    result = process("notice.pdf", preprocess=True)
`preprocess=False` is the 'without preprocessing' arm of the comparison: same code, cleaning switched off."""
from __future__ import annotations
import os
import re
import time
import unicodedata
from pathlib import Path
import cv2
import numpy as np
from contracts.schemas import ExtractionResult
from contracts.helpers import missing
from . import quality as Q, preprocess as PP, ocr as OCR, text_layer as TL, tables as T, fields as F, claims as C, doctypes as D, agreement as A, textdocs as TD, rapid as R
from .common import PageData, Word, group_lines
from .intake import intake

RENDER_DPI = 250
NOTICE_CUES = ["notice", "circular", "corrigendum", "time table", "timetable", "schedule", "examination", "semester",
               "deadline", "last date", "registration", "ref", "dean", "registrar", "सूचना", "परीक्षा", "समय",
               "સૂચના", "પરીક્ષા", "સમય", "तिथि", "તારીખ"]


def _nfc_words(words: list) -> list:
    for w in words:
        w.text = unicodedata.normalize("NFC", w.text)
    return words


def looks_like_notice(text: str) -> bool:
    t = unicodedata.normalize("NFC", text.lower())
    hits = sum(1 for c in NOTICE_CUES if c in t)
    commerce = sum(1 for c in ["invoice", "gst", "total amount", "cash memo", "qty", "bill no", "receipt", "subtotal", "paid"] if c in t)
    return hits >= 3 and hits > commerce


def _render_pdf_page(path: str, i: int) -> np.ndarray:
    import pypdfium2 as pdfium
    doc = pdfium.PdfDocument(path)
    try:
        bmp = doc[i].render(scale=RENDER_DPI / 72.0)
        arr = np.array(bmp.to_pil().convert("RGB"))
    finally:
        doc.close()
    return cv2.cvtColor(arr, cv2.COLOR_RGB2BGR)


def _read_image(path: str) -> np.ndarray:
    from PIL import Image, ImageOps
    im = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
    return cv2.cvtColor(np.array(im), cv2.COLOR_RGB2BGR)


# RapidOCR reads natural photos; the denoise and contrast steps made for Tesseract damage them.
RAPID_STEPS = ("deskew",)       # best on real photos: extra cleaning, upscaling and cropping all scored lower


def _use_rapid() -> bool:
    """RapidOCR is the default. Set CAVEAT_OCR=tesseract to run the old reader for comparison."""
    return os.environ.get("CAVEAT_OCR", "rapid").lower() == "rapid" and R.available()


def _has_indic(img: np.ndarray, use_cache: bool) -> bool:
    """RapidOCR cannot read Devanagari or Gujarati, so look for those letters first with a quick Tesseract pass.
    Only confidently read words count, so blurred English is not mistaken for Hindi."""
    k = min(1.0, 1400 / max(img.shape[:2]))
    small = cv2.resize(img, None, fx=k, fy=k, interpolation=cv2.INTER_AREA) if k < 1 else img
    words = OCR.ocr_image(small, "eng+hin+guj", 3, use_cache)
    text = "".join(w.text for w in words if w.conf >= 0.6)
    indic = len(re.findall(r"[\u0900-\u097F\u0A80-\u0AFF]", text))
    latin = len(re.findall(r"[A-Za-z]", text))
    return indic >= 8 and indic / (indic + latin) > 0.08      # mixed Hindi + English counts too


def _read_words(img: np.ndarray, use_cache: bool, rapid: bool) -> list:
    if rapid:
        words = R.ocr_image(img)
        # A weak result may be a Hindi/Gujarati page or a hard image: fall back to Tesseract.
        if len(words) >= 5 and sum(w.conf for w in words) / len(words) >= 0.8:
            return words
    return _ocr_adaptive(img, use_cache)


def _ocr_adaptive(img: np.ndarray, use_cache: bool) -> list:
    """Pass 1 reads with all three languages to find the script; pass 2 re-reads with only the languages that matter,
    because Hindi/Gujarati models misread Latin letters and digits in English text (e.g. CS301 -> (5301)."""
    w1 = OCR.ocr_image(img, "eng+hin+guj", 6, use_cache)
    lang, _ = OCR.detect_script(" ".join(w.text for w in w1))
    langs = {"en": "eng", "hi": "eng+hin", "gu": "eng+guj"}[lang]
    return OCR.ocr_image(img, langs, 6, use_cache)


def _ocr_page(img: np.ndarray, page_no: int, do_pre: bool, use_cache: bool, steps_cfg=None) -> PageData:
    rapid = _use_rapid() and not _has_indic(img, use_cache)
    turned = 0.0
    if do_pre and rapid:
        img, turned = R.straighten(img)
    q = Q.measure(img)
    steps = []
    work = img
    if do_pre:
        work, steps, q2 = PP.preprocess(img, quality=q, steps=(steps_cfg or (RAPID_STEPS if rapid else PP.DEFAULT_STEPS)))
        q = {**q, **{f"after_{k}": v for k, v in q2.items() if k in ("skew_deg", "contrast", "noise")}}
    if turned:
        steps = [f"straighten({turned})"] + steps
    ocr_img = work
    if do_pre and not rapid:      # erasing table lines cuts letters apart for RapidOCR
        ocr_img, erased = PP.erase_lines(work) if (steps_cfg is None or 'erase_lines' in steps_cfg) else (work, False)
        if erased:
            steps = steps + ["erase_lines"]
    words = _nfc_words(_read_words(ocr_img, use_cache, rapid))
    gray = Q.to_gray(work)
    p = PageData(page_no, "paddle" if rapid else "tesseract", words, group_lines(words), [], q, steps, work)
    if steps:                                      # second attempt: the same page without cleaning
        p.second_text = " ".join(w.text for w in _nfc_words(_read_words(img, use_cache, rapid)))
    tbs = T.scan_tables(gray, words, page_no) or T.word_table(words, page_no)
    p.tables = tbs
    for tb in tbs:
        if tb.method == "scan-grid":
            _reread_latin_cells(tb, ocr_img)
    return p


_WL = {"course_code": "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789", "venue": "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-",
       "time": "0123456789:.APMapm -", "start": "0123456789:.APMapm -", "end": "0123456789:.APMapm -",
       "date": "0123456789.-/"}
_INDIC = re.compile(r"[\u0900-\u097F\u0A80-\u0AFF]")


def _reread_latin_cells(tb, img: np.ndarray) -> None:
    """Codes and venues are Latin even on Hindi/Gujarati pages, and the multi-language model garbles them.
    Re-read such a cell with English only when the first reading does not parse (or contains Indic letters)."""
    from . import normalize as N
    hi = T.find_header(tb)
    if hi is None:
        return
    hm = T.header_map([c.text for c in tb.rows[hi]])
    ok = {"course_code": lambda t: bool(N.parse_course_code(t)),
          "venue": lambda t: bool(re.fullmatch(r"[A-Za-z]{1,4}-?\d{1,3}[A-Za-z]?", N.clean_venue(t))) and not _INDIC.search(t),
          "time": lambda t: len(N.find_times(t)) >= 2 and not _INDIC.search(t) or bool(_INDIC.search(t)),
          "start": lambda t: bool(N.find_times(t)) or bool(_INDIC.search(t)),
          "end": lambda t: bool(N.find_times(t)) or bool(_INDIC.search(t)),
          "date": lambda t: bool(N.find_dates(t)) or bool(_INDIC.search(t))}
    for row in tb.rows[hi + 1:]:
        for key, wl in _WL.items():
            if key not in hm or hm[key] >= len(row):
                continue
            c = row[hm[key]]
            if c.inferred or c.bbox == (0, 0, 0, 0):
                continue
            force = key in ("course_code", "venue") and bool(_INDIC.search(c.text))
            if ok[key](c.text) and not force:
                continue
            txt, conf = OCR.ocr_cell(img, c.bbox, wl)
            if txt and (not ok[key](c.text) or force):
                if key == "venue" or key == "course_code" or ok[key](txt):
                    c.text = N.clean_space(txt)
                    c.conf = conf if conf else c.conf


def _native_page(plumb_page, page_no: int) -> PageData:
    words = _nfc_words(TL.page_words(plumb_page))
    p = PageData(page_no, "native", words, group_lines(words), [], {})
    p.tables = T.native_tables(plumb_page, page_no) or T.word_table(words, page_no)
    return p


def _empty(sha: str, name: str, reason: str, t0: float, quality=None) -> ExtractionResult:
    m = missing("document not read")
    return ExtractionResult(doc_id=sha, source_name=name, supported=False, unsupported_reason=reason,
                            ref_no=m, issue_date=m, issuer=m, title=m, academic_year=m, quality=quality or {},
                            engine="none", seconds=round(time.time() - t0, 3))


def page_images(path, preprocess: bool = True) -> dict:
    """page number -> BGR image that the evidence boxes refer to (used by the Document screen)."""
    path = str(path)
    if path.lower().endswith((".txt", ".docx")):
        return {p.page_no: TD.render(p) for p in TD.pages(path)}
    if not path.lower().endswith(".pdf"):
        return {1: _ocr_page(_read_image(path), 1, preprocess, True).image}
    import pdfplumber
    out = {}
    with pdfplumber.open(path) as pdf:
        for i, pg in enumerate(pdf.pages[:10]):
            img = _render_pdf_page(path, i)
            if not TL.is_usable(TL.page_words(pg)):           # scanned page: use the cleaned image
                img = _ocr_page(img, i + 1, preprocess, True).image
            out[i + 1] = img
    return out


def process(path, preprocess: bool = True, use_cache: bool = True, steps=None, sink=None) -> ExtractionResult:
    t0 = time.time()
    name = Path(str(path)).name
    try:
        return _drop_impossible_dates(_process(str(path), name, preprocess, use_cache, t0, steps, sink))
    except Exception as e:  # noqa: BLE001  never crash the caller
        sha = ""
        try:
            from .intake import sha256_of
            sha = sha256_of(path)
        except Exception:  # noqa: BLE001
            pass
        return _empty(sha, name, f"The file could not be processed ({type(e).__name__}). It was not guessed.", t0)


def _process(path: str, name: str, do_pre: bool, use_cache: bool, t0: float, steps_cfg=None, sink=None) -> ExtractionResult:
    it = intake(path)
    if not it.ok:
        return _empty(it.sha256, name, it.reason or "The file could not be read.", t0)
    warnings = [it.warning] if it.warning else []
    pages: list[PageData] = []
    if it.kind in ("text", "docx"):
        pages = TD.pages(path)
    elif it.kind == "pdf":
        import pdfplumber
        with pdfplumber.open(path) as pdf:
            for i, pg in enumerate(pdf.pages):
                wd = TL.page_words(pg)
                if TL.is_usable(wd):
                    pages.append(_native_page(pg, i + 1))
                else:
                    pages.append(_ocr_page(_render_pdf_page(path, i), i + 1, do_pre, use_cache, steps_cfg))
    else:
        pages.append(_ocr_page(_read_image(path), 1, do_pre, use_cache, steps_cfg))
    if sink is not None:                # template matching needs the words and their positions
        sink.extend(pages)
    full = "\n".join(l.text for p in pages for l in p.lines)
    if len(full.strip()) < 15 and it.kind in ("text", "docx"):
        return _empty(it.sha256, name, "This text is too short to be a notice or receipt, so it is not supported.", t0)
    if len(full.strip()) < 15:
        return _empty(it.sha256, name, "No readable text was found (blank or unreadable page).", t0,
                      {k: v for k, v in pages[0].quality.items() if isinstance(v, float)})
    doc_type = D.detect_type([l.text for p in pages for l in p.lines], looks_like_notice(full))
    if doc_type is None:
        return _empty(it.sha256, name, "This does not look like a notice or a receipt (for example a poster or a photo).", t0)
    lang, script = OCR.detect_script(full)
    p1 = pages[0]
    ref = F.extract_ref(p1)
    issue = F.extract_issue_date(p1)
    title = F.extract_title(p1)
    ay = F.extract_academic_year(pages, title)
    issuer = F.extract_issuer(pages)
    aud = F.extract_audience(pages)
    act = F.detect_activity(title.value)
    tabled, events = [], []
    if doc_type != "receipt":                  # a bill has no exams or deadlines
        tabled = F.events_from_tables(pages, aud, act)
        events = tabled + F.exams_from_sentences(pages, aud, act, tabled) + F.deadlines(pages, aud)
    values = D.extract_fields(doc_type, pages)
    for n, e in enumerate(events, 1):
        e.event_id = f"{it.sha256[:8]}:E{n}"
    claims = [] if doc_type == "receipt" else C.extract_claims(pages, ref.value, it.sha256, title.value or "")
    q = {}
    for k, v in pages[0].quality.items():
        if isinstance(v, (int, float)):
            q[k] = float(v)
    q["text_layer"] = 1.0 if pages[0].source == "native" else 0.0
    q["pages"] = float(len(pages))
    steps = sorted({s for p in pages for s in p.steps})
    if steps:
        warnings.append("preprocessing applied: " + ", ".join(steps))
    engine = ("native" if all(p.source == "native" for p in pages)
              else "paddle" if any(p.source == "paddle" for p in pages) else "tesseract")
    if not events and not claims and not values:
        warnings.append("no events, values or change claims were found")
    result = ExtractionResult(doc_id=it.sha256, source_name=name, supported=True, language=lang, script=script,
                            ref_no=ref, issue_date=issue, issuer=issuer, title=title, academic_year=ay,
                            doc_type=doc_type, fields=values, events=events, claims=claims, quality=q, engine=engine,
                            seconds=round(time.time() - t0, 3), warnings=warnings)
    A.adjust(result, pages)
    result.seconds = round(time.time() - t0, 3)
    return result


def _drop_impossible_dates(res: ExtractionResult) -> ExtractionResult:
    """A month of 99 or a year of 0303 is a misreading, not a date: make it null and say why.
    Dates such as 31 February are left alone, so rule R02 can still report them."""
    def bad(f):
        m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", str(f.value or ""))
        return bool(m) and not (1900 <= int(m[1]) <= 2100 and 1 <= int(m[2]) <= 12 and 1 <= int(m[3]) <= 31)
    for f in [res.issue_date] + [e.date for e in res.events]:
        if bad(f):
            res.warnings.append(f"impossible date read and removed: {f.value}")
            f.confidence_reason = f"impossible date: {f.value}"
            f.value, f.state, f.confidence = None, "unreadable", 0.0
    return res


def process_record(path, **kwargs) -> dict:
    """The whole pipeline for one file: extraction, template, rules and route."""
    from .record import build
    return build(path, **kwargs)


if __name__ == "__main__":
    import sys
    r = process(sys.argv[1], preprocess="--no-pre" not in sys.argv)
    print(r.model_dump_json(indent=2))

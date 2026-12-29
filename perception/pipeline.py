"""Perception pipeline: raw file -> ExtractionResult (the contract A hands to B).

    process(path, preprocess=True) never raises. Bad input returns supported=False with a
    plain-language reason. The original file is never modified (copies only).

Stages: INTAKE -> QUALITY -> CLEAN (optional) -> READ (native text or OCR) -> EXTRACT.
"""
from __future__ import annotations

import logging
import re
import time
from pathlib import Path
from typing import Optional

import numpy as np

from contracts.schemas import ExtractionResult
from perception import intake as I
from perception import ocr as O
from perception.claims import extract_claims
from perception.fields import missing, parse_document
from perception.layout import Page, Word
from perception.preprocess import DEFAULT_STEPS, choose_steps, preprocess as run_preprocess, to_gray
from perception.quality import is_blank, measure
from perception.text_layer import has_usable_text, strip_cid

log = logging.getLogger("caveat.perception")
NATIVE_CONF = 0.98
_OUT_OF_SCOPE = re.compile(r"\b(hostel|mess|scholarship|recruitment|placement|workshop|webinar|tender|quotation|competition)\b|council of wardens", re.I)
_RECEIPT = re.compile(r"\b(invoice|receipt|gst|subtotal|total amount|cashier)\b", re.I)


def _unsupported(name: str, doc_id: str, reason: str, t0: float, engine: str = "none",
                 quality: Optional[dict] = None, warnings: Optional[list[str]] = None) -> ExtractionResult:
    m = missing("unsupported input")
    return ExtractionResult(doc_id=doc_id, source_name=name, supported=False, unsupported_reason=reason,
                            ref_no=m, issue_date=m, issuer=m, title=m, academic_year=m,
                            quality=quality or {}, engine=engine, seconds=round(time.time() - t0, 2),
                            warnings=warnings or [])


def _load_image(path: Path) -> np.ndarray:
    import cv2
    from PIL import Image, ImageOps

    with Image.open(path) as im:
        im = ImageOps.exif_transpose(im).convert("RGB")
        return cv2.cvtColor(np.array(im), cv2.COLOR_RGB2BGR)


def _render_pdf_page(path: Path, index: int, scale: float = 3.0) -> np.ndarray:
    import cv2
    import pypdfium2 as pdfium

    pdf = pdfium.PdfDocument(str(path))
    try:
        pil = pdf[index].render(scale=scale).to_pil().convert("RGB")
    finally:
        pdf.close()
    return cv2.cvtColor(np.array(pil), cv2.COLOR_RGB2BGR)


def _native_words(plumber_page) -> list[Word]:
    W, H = float(plumber_page.width), float(plumber_page.height)
    words = []
    for w in plumber_page.extract_words(x_tolerance=2, y_tolerance=2):
        txt = strip_cid(w["text"] or "").strip()
        if txt:
            words.append(Word(txt, w["x0"] / W, w["top"] / H, w["x1"] / W, w["bottom"] / H, NATIVE_CONF))
    return words


def detect_language(text: str) -> tuple[str, str]:
    letters = [c for c in text if c.isalpha()]
    if not letters:
        return "en", "Latin"
    dev = sum(1 for c in letters if 0x0900 <= ord(c) <= 0x097F) / len(letters)
    guj = sum(1 for c in letters if 0x0A80 <= ord(c) <= 0x0AFF) / len(letters)
    if dev > 0.25:
        return "hi", "Devanagari"
    if guj > 0.25:
        return "gu", "Gujarati"
    return "en", "Latin"


def process(path: str | Path, preprocess: bool = True, use_cache: bool = True,
            steps: Optional[tuple[str, ...]] = None,
            langs: Optional[str] = None) -> ExtractionResult:
    t0 = time.time()
    p = Path(path)
    name = p.name
    warnings: list[str] = []
    try:
        info = I.inspect(p)
        if not info.ok:
            return _unsupported(name, info.sha256 or "0" * 64, info.reason or "Unsupported input.", t0)
        doc_id = info.sha256
        pages: list[Page] = []
        qualities: list[dict[str, float]] = []
        used_ocr = False
        applied_all: list[str] = []

        def read_image(img: np.ndarray, idx: int) -> Optional[Page]:
            nonlocal used_ocr
            if is_blank(img):
                warnings.append(f"Page {idx} looks blank.")
                return None
            q = measure(img)
            qualities.append(q)
            chosen = choose_steps(q, steps or DEFAULT_STEPS) if preprocess else ()
            gray, applied = run_preprocess(img, chosen) if chosen else (to_gray(img), [])
            applied_all.extend(a for a in applied if a not in applied_all)
            used_ocr = True
            return O.ocr_image_auto(gray, idx, langs, use_cache=use_cache)

        if info.kind == "image":
            pg = read_image(_load_image(p), 1)
            if pg:
                pages.append(pg)
        else:
            import pdfplumber

            with pdfplumber.open(str(p)) as pdf:
                for i, plumber_page in enumerate(pdf.pages):
                    text = plumber_page.extract_text() or ""  # has_usable_text strips (cid:N) itself
                    if has_usable_text(text):
                        pages.append(Page(i + 1, _native_words(plumber_page), "native").build_lines())
                    else:
                        pg = read_image(_render_pdf_page(p, i), i + 1)
                        if pg:
                            pages.append(pg)
        q_summary: dict[str, float] = {}
        if qualities:
            q_summary = {"blur": min(q["blur"] for q in qualities),
                         "skew_deg": max((q["skew_deg"] for q in qualities), key=abs),
                         "contrast": min(q["contrast"] for q in qualities),
                         "pages_ocr": float(len(qualities))}
        engine = "tesseract" if used_ocr else "native"
        if applied_all:
            warnings.append("preprocessing applied: " + ", ".join(applied_all))
        if not pages or not any(pg.words for pg in pages):
            return _unsupported(name, doc_id, "No readable text was found (blank or unreadable page).", t0, engine, q_summary, warnings)

        parsed = parse_document(pages)
        claims = extract_claims(parsed.body, parsed.audience, doc_id)
        all_text = " ".join(w.text for pg in pages for w in pg.words)
        language, script = detect_language(all_text)
        head_text = " ".join((parsed.title.value or "", *[l.text for _, l in parsed.body[:8]]))
        if _OUT_OF_SCOPE.search(head_text):
            return _unsupported(name, doc_id, "This looks like a hostel, mess or other non-academic notice. CAVEAT only handles exam "
                                "timetables, academic deadlines and their corrections.", t0, engine, q_summary, warnings)
        if not parsed.events and not claims and parsed.ref_no.value is None and parsed.title.value is None:
            reason = "This looks like a receipt or invoice, not a notice." if _RECEIPT.search(all_text) else \
                "No notice or timetable content was found in this file."
            return _unsupported(name, doc_id, reason, t0, engine, q_summary, warnings)
        return ExtractionResult(
            doc_id=doc_id, source_name=name, supported=True, language=language, script=script,
            ref_no=parsed.ref_no, issue_date=parsed.issue_date, issuer=parsed.issuer, title=parsed.title,
            academic_year=parsed.academic_year, events=parsed.events, claims=claims, quality=q_summary,
            engine=engine, seconds=round(time.time() - t0, 2), warnings=warnings + parsed.warnings)
    except O.OcrUnavailable as e:
        return _unsupported(name, locals().get("doc_id", "0" * 64), f"Text recognition is not available: {e}", t0)
    except Exception as e:  # noqa: BLE001 - never crash the caller
        log.exception("perception failed for %s", name)
        return _unsupported(name, locals().get("doc_id", "0" * 64), f"This file could not be read ({type(e).__name__}).", t0)

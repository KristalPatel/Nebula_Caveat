"""Change claims found in running text: what the notice says it corrects / replaces / cancels / extends.
v0 (regex + cue words in English, Hindi, Gujarati). The model is never asked to decide anything here."""
from __future__ import annotations
import re
from typing import Optional
from contracts.schemas import ChangeClaim
from .aliases import nfc
from . import normalize as N
from .fields import (paragraphs, sentences, find_ref_tokens, EXTEND_CUES, _target_date_index, ev)

CANCEL_CUES = ["cancel", "रद्द", "રદ"]
SUPERSEDE_CUES = ["reschedul", "postpon", "prepon", "supersed", "स्थगित", "पुनर्निर्धारित", "अब ", "હવે", "મુલતવી", "फिर से निर्धारित"]
CORRECT_CUES = ["corrigendum", "changed from", "stands changed", "read as", "instead of", "amended", "संशोधित", "में बदल",
                "બદલ", "સુધારો", "સુધારેલ"]
REF_CUES = ["with reference to", "in continuation", "refer", "संदर्भ", "સંદર્ભ"]
_VENUE_FT = re.compile(r"from\s+([A-Za-z]{1,4}\s?-?\s?\d{1,3}[A-Za-z]?)\s+(?:to|into)\s+([A-Za-z]{1,4}\s?-?\s?\d{1,3}[A-Za-z]?)", re.I)
_CODE_IN = re.compile(r"\b([A-Z]{2,4}\s?-?\s?\d{3}[A-Z]?)\b")


def _kind(sl: str, has_ref: bool) -> Optional[str]:
    if any(c in sl for c in EXTEND_CUES):
        return "EXTENDS"
    if any(c in sl for c in CANCEL_CUES):
        return "CANCELS"
    if any(c in sl for c in SUPERSEDE_CUES) and (has_ref or "postpon" in sl or "reschedul" in sl or "prepon" in sl or "स्थगित" in sl):
        return "SUPERSEDES"
    if any(c in sl for c in CORRECT_CUES):
        return "CORRECTS"
    if has_ref and any(c in sl for c in REF_CUES):
        return "REFERENCES"
    return None


def extract_claims(pages: list, own_ref: Optional[str], doc_id: str, title_text: str = "") -> list:
    claims = []
    corr_title = "corrigendum" in (title_text or "").lower()
    for p in pages:
        for text, bbox, conf in paragraphs(p):
            for s in sentences(text):
                sl = nfc(s.lower())
                refs = [r for r in find_ref_tokens(s) if r != own_ref]
                kind = _kind(sl, bool(refs))
                if kind is None and corr_title and refs:
                    kind = "CORRECTS"
                if kind is None:
                    continue
                ds = [d for d in N.find_dates(s) if d.year is not None]
                ti = _target_date_index(s, ds)
                target_date = ds[ti].iso if ti is not None else None
                rest = [d for i, d in enumerate(ds) if i != ti]
                field = old = new = None
                m = _VENUE_FT.search(s)
                if m:
                    field, old, new = "venue", N.clean_venue(m.group(1)), N.clean_venue(m.group(2))
                elif len(rest) >= 2 and kind in ("SUPERSEDES", "EXTENDS", "CORRECTS"):
                    field, old, new = "date", rest[0].iso, rest[-1].iso
                elif len(rest) == 1 and kind in ("EXTENDS", "SUPERSEDES"):
                    field, new = "date", rest[0].iso
                elif len(rest) == 1 and kind == "CANCELS":
                    field, old = "date", rest[0].iso
                if kind == "REFERENCES" and not refs:
                    continue
                if kind == "CORRECTS" and not refs and not field:
                    continue      # e.g. the heading 'Corrigendum: ...' alone says nothing about what changed
                codes = [N.parse_course_code(c) for c in _CODE_IN.findall(N.to_ascii_digits(s))]
                codes = [c for c in codes if c]
                tdate = None
                if target_date:
                    from datetime import date as _d
                    try:
                        tdate = _d.fromisoformat(target_date)
                    except ValueError:
                        tdate = None      # printed date is not a real calendar date; kept off the claim
                claims.append(ChangeClaim(
                    claim_id=f"{doc_id[:8]}:C{len(claims) + 1}", kind=kind,
                    target_ref=refs[0] if refs else None, target_date=tdate, field=field, old_value=old, new_value=new,
                    # CONTRACT GAP (see docs): ChangeClaim has no course_code field, so the course is carried as 'course:CODE'
                    event_id=f"course:{codes[0]}" if codes else None,
                    evidence=ev(p.page_no, bbox, s)))
    return claims

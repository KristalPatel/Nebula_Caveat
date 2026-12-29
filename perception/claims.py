"""S3 (part): change claims (corrects / cancels / extends / supersedes / references).

Rule-based, English plus Hindi and Gujarati cue phrases. A claim keeps the exact sentence
as evidence. Fields it cannot read stay None; nothing is guessed.
"""
from __future__ import annotations

import re
from typing import Optional

from contracts.schemas import Audience, ChangeClaim, Evidence
from perception import normalize as N
from perception.fields import make_event_id
from perception.layout import Line, union_bbox

_SPLIT = re.compile(r"(?<!No\.)(?<!Dr\.)(?<!Ref\.)(?<=[.।])\s+")
# (regex, new_comes_first)  -> "NEW instead of OLD" vs "OLD के स्थान पर NEW"
_INSTEAD = [
    (re.compile(r"\binstead of\b|\bin place of\b", re.I), True),
    (re.compile(r"के स्थान पर"), False),
    (re.compile(r"ને બદલે"), False),
]
_FROM_TO = re.compile(r"\bfrom\b\s*(?P<a>.+?)\s*\bto\b\s*(?P<b>.+)", re.I)
_CANCEL = re.compile(r"cancel+ed|रद्द|રદ", re.I)
_EXTEND = re.compile(r"extend(?:ed)?|बढ़ा|લંબાવ", re.I)
_SUPERSEDE = re.compile(r"supersed|in supersession|replaces", re.I)
_CHANGE = re.compile(r"modif|corrigend|reschedul|postpon|prepon|shall now|stands? changed|changed from|change from|संशोधन|पुनर्निर्धारित|સુધારો|ફરીથી નક્કી|મુલતવી|સ્થગિત|स्थगित", re.I)
_TARGET = re.compile(
    r"(?:notice|सूचना|નોટિસ)\s*(?:no\.?|संख्या|નં\.?)\s*[:\-]?\s*([A-Za-z0-9][A-Za-z0-9/\-._]*[A-Za-z0-9])",
    re.I)
_DATED = re.compile(r"(?:dated|दिनांक|તારીખ)\s*(\S+)", re.I)
_VENUE = re.compile(r"(?<![A-Za-z0-9])([A-Z]{1,4}[- ]?\d{1,3}[A-Z]?|(?:Main|Central|Seminar|Exam)\s+Hall|Auditorium)(?![A-Za-z0-9])")


def _paragraphs(body: list[tuple[int, Line]]) -> list[list[tuple[int, Line]]]:
    paras, cur = [], []
    prev = None
    for p, l in body:
        if prev is not None:
            pp, pl = prev
            h = max(pl.bbox[3] - pl.bbox[1], 0.005)
            if p != pp or (l.bbox[1] - pl.bbox[3]) > 1.8 * h:
                paras.append(cur)
                cur = []
        cur.append((p, l))
        prev = (p, l)
    if cur:
        paras.append(cur)
    return paras


def _norm_venue(v: str) -> str:
    return re.sub(r"[\s\-]", "", v).upper()


def _change_values(sent: str, code: Optional[str]):
    """Return (field, old, new) tuples for one sentence."""
    out = []
    old_part = new_part = None
    new_first = False
    for rx, nf in _INSTEAD:
        m = rx.search(sent)
        if m:
            a, b = sent[: m.start()], sent[m.end():]
            new_first = nf
            new_part, old_part = (a, b) if nf else (b, a)
            break
    if new_part is None:
        m = _FROM_TO.search(sent)
        if m:
            old_part, new_part = m.group("a"), m.group("b")
    if new_part is None:
        return out

    def dates(txt):
        return N.find_dates(_DATED.sub(" ", txt))  # drop "dated <date>" (the earlier notice)

    new_d, old_d = dates(new_part), dates(old_part)
    if new_d and old_d:
        nd = new_d[-1] if new_first else new_d[0]
        od = old_d[0] if new_first else old_d[-1]
        out.append(("date", od.iso or od.raw, nd.iso or nd.raw))
        return out
    nt, ot = N.parse_time_range(new_part), N.parse_time_range(old_part)
    if nt and ot:
        if ot[0] != nt[0]:
            out.append(("start", ot[0], nt[0]))
        if ot[1] != nt[1]:
            out.append(("end", ot[1], nt[1]))
        return out
    cn = _norm_venue(code) if code else ""
    nv = [v for v in _VENUE.findall(new_part) if _norm_venue(v) != cn]
    ov = [v for v in _VENUE.findall(old_part) if _norm_venue(v) != cn]
    if nv and ov:
        out.append(("venue", ov[0] if new_first else ov[-1], nv[-1] if new_first else nv[0]))
    return out


def extract_claims(body: list[tuple[int, Line]], aud: Audience, doc_id: str) -> list[ChangeClaim]:
    claims: list[ChangeClaim] = []
    n = 0
    def _is_audience(l: Line) -> bool:
        a = N.parse_audience(l.text)
        return sum(1 for k in ("programme", "year", "semester") if a[k]) + (1 if a["branches"] else 0) >= 3

    body = [(p, l) for p, l in body if not _is_audience(l)]
    for para in _paragraphs(body):
        text = " ".join(l.text for _, l in para)
        page = para[0][0]
        bbox = union_bbox([w for _, l in para for w in l.words])
        for sent in (s.strip() for s in _SPLIT.split(text)):
            if len(sent) < 12:
                continue
            kind = None
            if _SUPERSEDE.search(sent):
                kind = "SUPERSEDES"
            elif _CANCEL.search(sent):
                kind = "CANCELS"
            elif _EXTEND.search(sent):
                kind = "EXTENDS"
            elif _CHANGE.search(sent) or any(rx.search(sent) for rx, _ in _INSTEAD):
                kind = "CORRECTS"
            tgt = _TARGET.search(sent)
            if kind is None and not tgt:
                continue
            if kind is None:
                kind = "REFERENCES"
            target_ref = tgt.group(1).rstrip(".,") if tgt else None
            target_date = None
            md = _DATED.search(sent)
            if md:
                pd = N.parse_date(md.group(1))
                if pd and pd.valid:
                    from datetime import date as _d
                    target_date = _d(pd.year, pd.month, pd.day)
            code_m = N.COURSE_CODE_RE.search(_TARGET.sub(" ", sent).upper())
            code = f"{code_m.group(1)}{code_m.group(2)}" if code_m else None
            event_id = make_event_id(code, aud) if code else None
            ev = Evidence(page=page, bbox=bbox, snippet=sent[:200])
            changes = _change_values(sent, code) if kind in ("CORRECTS", "EXTENDS") else []
            if kind in ("CORRECTS", "EXTENDS", "CANCELS") and not (target_ref or event_id or changes):
                continue  # a title like "Corrigendum" alone is not a claim
            if not changes:
                changes = [(None, None, None)]
            for field, old, new in changes:
                n += 1
                claims.append(ChangeClaim(
                    claim_id=f"{doc_id[:8]}-c{n}", kind=kind, target_ref=target_ref,
                    target_date=target_date, field=field, old_value=old, new_value=new,
                    event_id=event_id, evidence=ev))
    return claims

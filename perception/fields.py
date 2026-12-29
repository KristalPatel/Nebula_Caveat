"""Header fields, table rows -> events, deadlines. Never invents: absent -> MISSING, unparseable -> UNREADABLE."""
from __future__ import annotations
import re
from typing import Optional
from contracts.schemas import Audience, Event, Evidence, Extracted, FieldState
from contracts.helpers import missing, unreadable, present
from .aliases import ACTIVITY_CUES, nfc
from .common import PageData, Table, union_bbox
from . import normalize as N
from . import sentences as S
from .confidence import score
from .tables import find_header, header_map

REF_TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9\-._]*(?:/[A-Za-z0-9\-._()]+){2,}")
REF_LABEL = re.compile(r"(ref(?:erence)?\.?\s*(?:no\.?)?|no\.|संदर्भ(?:\s*क्रमांक)?|સંદર્ભ(?:\s*ક્રમાંક)?|ક્રમાંક)\s*[:\-]?", re.I)
DATE_LABEL = re.compile(r"(?:^|\s)(date[d]?|दिनांक|तारीख|तिथि|તારીખ|દિનાંક|તા\.)\s*[:\-]", re.I)
NOTICE_WORDS = {"notice", "circular", "corrigendum", "सूचना", "परिपत्र", "સૂચના", "પરિપત્ર", "office order"}
ROLE = re.compile(r"\b(dean|registrar|controller|head|chairperson|chairman|coordinator|director|convener|incharge|in-charge|officer|warden)\b", re.I)
SUBJECT = re.compile(r"^\s*(sub(?:ject)?|विषय|વિષય)\s*[:\-]\s*(.+)$", re.I)


def ev(page: int, bbox, snippet: str) -> Evidence:
    return Evidence(page=page, bbox=tuple(round(float(x), 4) for x in bbox), snippet=snippet[:300])


def _native(p: PageData) -> bool:
    return p.source == "native"


def _line_conf(line) -> Optional[float]:
    return line.conf


def table_bbox(p: PageData):
    boxes = [c.bbox for t in p.tables for r in t.rows for c in r if c.bbox != (0, 0, 0, 0)]
    return union_bbox(boxes) if boxes else None


def in_table(p: PageData, line) -> bool:
    tb = table_bbox(p)
    if not tb:
        return False
    cy = (line.bbox[1] + line.bbox[3]) / 2
    return tb[1] - 0.005 <= cy <= tb[3] + 0.005


def _clean_for_ref(text: str) -> str:
    return re.sub(r"\s*/\s*", "/", text)


# ------------------------------------------------------------------------------ header
def find_ref_tokens(text: str) -> list:
    return [t.strip(".,;:()") for t in REF_TOKEN.findall(_clean_for_ref(text)) if re.search(r"[A-Za-z]", t)]


def extract_ref(p: PageData) -> Extracted:
    top = [l for l in p.lines if l.bbox[1] < 0.5]
    cands = []
    for l in top:
        toks = find_ref_tokens(l.text)
        if toks:
            cands.append((bool(REF_LABEL.search(l.text)), l, toks[0]))
    if not cands:
        return missing("no reference number found near the top of the first page")
    cands.sort(key=lambda c: (not c[0], c[1].bbox[1]))
    labelled, l, tok = cands[0]
    sc, why = score(_native(p), _line_conf(l), True, 1.0 if labelled else 0.7, 1.0,
                    "" if labelled else "no 'Ref' label")
    return present(tok, tok, sc, why, ev(p.page_no, l.bbox, l.text))


def extract_issue_date(p: PageData) -> Extracted:
    top = [l for l in p.lines if l.bbox[1] < 0.35 and not in_table(p, l)]
    for l in top:
        m = DATE_LABEL.search(l.text)
        if m:
            ds = N.find_dates(l.text[m.end():])
            if ds:
                return _date_field(ds[0], l.text[m.end():][ds[0].span[0]:ds[0].span[1]], p, l, 1.0, "")
    for l in top:
        ds = N.find_dates(l.text)
        if ds:
            return _date_field(ds[0], l.text[ds[0].span[0]:ds[0].span[1]], p, l, 0.7, "no 'Date' label")
    return missing("no issue date found near the top of the first page")


def _date_field(pd: N.ParsedDate, raw: str, p: PageData, line, structure: float, note: str, conf=None) -> Extracted:
    c = conf if conf is not None else _line_conf(line)
    if pd.year is None:
        return unreadable(raw, "year is not printed, so the date is incomplete", 0.0, ev(p.page_no, line.bbox, line.text))
    sc, why = score(_native(p), c, not pd.corrected, structure, 1.0, note)
    return present(raw, pd.iso, sc, why, ev(p.page_no, line.bbox, line.text))


def extract_title(p: PageData) -> Extracted:
    lines = [l for l in p.lines if l.bbox[1] < 0.5 and not in_table(p, l)
             and not find_ref_tokens(l.text) and not DATE_LABEL.search(l.text)]      # never a title
    for i, l in enumerate(lines):
        m = SUBJECT.match(l.text)
        if m:
            return _title(p, [l], m.group(2))
    for i, l in enumerate(lines):
        if nfc(re.sub(r"[^\w\s]", "", l.text).strip().lower()) in NOTICE_WORDS and i + 1 < len(lines):
            grp = [lines[i + 1]]
            h = grp[0].bbox[3] - grp[0].bbox[1]
            for nxt in lines[i + 2:i + 4]:
                if abs((nxt.bbox[3] - nxt.bbox[1]) - h) < 0.4 * h and nxt.bbox[1] - grp[-1].bbox[3] < 1.2 * h \
                        and not N.parse_programme(nxt.text) and ":" not in nxt.text and not N.find_dates(nxt.text):
                    grp.append(nxt)
                else:
                    break
            return _title(p, grp, " ".join(g.text for g in grp))
    for l in lines:
        if find_ref_tokens(l.text) or DATE_LABEL.search(l.text):
            continue
        if any(c in nfc(l.text.lower()) for _, cues in ACTIVITY_CUES for c in cues) or "time table" in l.text.lower():
            return _title(p, [l], l.text, 0.7, "no 'NOTICE' heading")
    for i, l in enumerate(lines):          # garbled heading: the line right above the audience line
        if i > 0 and N.parse_programme(l.text) and not find_ref_tokens(lines[i - 1].text) and not DATE_LABEL.search(lines[i - 1].text):
            return _title(p, [lines[i - 1]], lines[i - 1].text, 0.7, "heading unclear; read the line above the class line")
    return missing("no title found")


def _title(p, grp, text, structure=1.0, note="") -> Extracted:
    cs = [g.conf for g in grp if g.conf is not None]
    c = sum(cs) / len(cs) if cs else None
    sc, why = score(_native(p), c, True, structure, 1.0, note)
    t = N.clean_space(text)
    return present(t, t, sc, why, ev(p.page_no, union_bbox([g.bbox for g in grp]), t))


def extract_academic_year(pages: list, title: Extracted) -> Extracted:
    p = pages[0]
    for src_text, line in ([(title.value, None)] if title.value else []) + [(l.text, l) for l in p.lines if l.bbox[1] < 0.5]:
        ay = N.parse_academic_year(src_text)
        if ay:
            l = line
            if l is None:
                l = next((x for x in p.lines if title.value and title.value[:15] in x.text), p.lines[0])
            sc, why = score(_native(p), l.conf, True, 1.0 if line is None else 0.7, 1.0,
                            "" if line is None else "read from header text, not the title")
            return present(ay, ay, sc, why, ev(p.page_no, l.bbox, l.text))
    return missing("no academic year printed")


def extract_issuer(pages: list) -> Extracted:
    for p in reversed(pages):
        cands = [l for l in p.lines if l.bbox[1] > 0.2 and len(l.text) <= 70 and ROLE.search(l.text) and not in_table(p, l)]
        if cands:
            l = max(cands, key=lambda x: x.bbox[1])
            sc, why = score(_native(p), l.conf, True, 1.0, 1.0)
            t = N.clean_space(l.text)
            return present(t, t, sc, why, ev(p.page_no, l.bbox, t))
    return missing("no signing authority found near the bottom of the document")


def extract_audience(pages: list) -> Audience:
    p = pages[0]
    for l in p.lines:
        if l.bbox[1] > 0.6 or in_table(p, l):
            continue
        prog = N.parse_programme(l.text)
        if prog:
            y, s = N.parse_year_semester(l.text)
            br = []
            parts = re.split(r"\s[-–—]\s", l.text, maxsplit=1)
            if len(parts) == 2:
                br = N.parse_branches(parts[1])
            return Audience(programme=prog, year=y, semester=s, branches=br)
    return Audience()


def detect_activity(title: Optional[str]) -> str:
    t = nfc((title or "").lower())
    for act, cues in ACTIVITY_CUES:
        if any(c in t for c in cues):
            return act
    return "OTHER"


# ------------------------------------------------------------------------------ events from tables
def _cell_conf(c) -> Optional[float]:
    return c.conf


def _mk_ev(p: PageData, c, extra="") -> Optional[Evidence]:
    return ev(p.page_no, c.bbox, c.text) if c.bbox != (0, 0, 0, 0) else None


def _field(p: PageData, cell, kind: str) -> Extracted:
    """Turn one table cell into an Extracted for a given column kind."""
    txt = (cell.text or "").strip()
    if not txt:
        return missing("cell is empty")
    structure = 0.7 if cell.inferred else 1.0
    note = "value carried down from a merged cell" if cell.inferred else ""
    e = _mk_ev(p, cell)
    nat = _native(p)
    if kind == "date":
        d = N.parse_date(txt)
        if not d:
            return unreadable(txt, "could not read a date", 0.0, e)
        if d.year is None:
            return unreadable(txt, "year is not printed, so the date is incomplete", 0.0, e)
        sc, why = score(nat, _cell_conf(cell), not d.corrected, structure, 1.0, note)
        return present(txt, d.iso, sc, why, e)
    if kind == "code":
        c = N.parse_course_code(txt)
        if not c:
            return unreadable(txt, "does not look like a course code", 0.0, e)
        sc, why = score(nat, _cell_conf(cell), True, structure, 1.0, note)
        return present(txt, c, sc, why, e)
    if kind == "weekday":
        w = N.parse_weekday(txt)
        if not w:
            return unreadable(txt, "could not read a weekday", 0.0, e)
        sc, why = score(nat, _cell_conf(cell), True, structure, 1.0, note)
        return present(txt, w, sc, why, e)
    if kind in ("start", "end"):
        t = N.parse_time(txt)
        if not t:
            return unreadable(txt, "could not read a time", 0.0, e)
        sc, why = score(nat, _cell_conf(cell), not t.corrected, structure, 1.0, note)
        return present(txt, t.hhmm, sc, why, e)
    if kind == "venue":
        v = N.clean_venue(txt)
        sc, why = score(nat, _cell_conf(cell), True, structure, 1.0, note)
        return present(txt, v, sc, why, e)
    sc, why = score(nat, _cell_conf(cell), True, structure, 1.0, note)      # course name
    t = N.clean_space(txt)
    return present(t, t, sc, why, e)


def _time_fields(p, cell):
    txt = (cell.text or "").strip()
    if not txt:
        return missing("cell is empty"), missing("cell is empty")
    ts = N.find_times(txt)
    e = _mk_ev(p, cell)
    structure = 0.7 if cell.inferred else 1.0
    if not ts:
        u = unreadable(txt, "could not read a time", 0.0, e)
        return u, u
    out = []
    for t in ts[:2]:
        sc, why = score(_native(p), cell.conf, not t.corrected, structure, 1.0)
        out.append(present(txt, t.hhmm, sc, why, e))
    if len(out) == 1:
        out.append(missing("only one time printed"))
    return out[0], out[1]


def events_from_tables(pages: list, audience: Audience, activity: str) -> list:
    events = []
    for p in pages:
        for tb in p.tables:
            hi = find_header(tb)
            if hi is None:
                continue
            hm = header_map([c.text for c in tb.rows[hi]])
            for row in tb.rows[hi + 1:]:
                get = lambda k: row[hm[k]] if k in hm and hm[k] < len(row) else None  # noqa: E731
                code_c, date_c = get("course_code"), get("date")
                if not ((code_c and code_c.text.strip()) or (date_c and date_c.text.strip())):
                    continue
                f_missing = lambda why: missing(why)  # noqa: E731
                code = _field(p, code_c, "code") if code_c else f_missing("no course code column")
                name = _field(p, get("course_name"), "name") if get("course_name") else f_missing("no course name column")
                date = _field(p, date_c, "date") if date_c else f_missing("no date column")
                wd = _field(p, get("day"), "weekday") if get("day") else f_missing("no day column")
                if get("time"):
                    st, en = _time_fields(p, get("time"))
                else:
                    st = _field(p, get("start"), "start") if get("start") else f_missing("no start time column")
                    en = _field(p, get("end"), "end") if get("end") else f_missing("no end time column")
                venue = _field(p, get("venue"), "venue") if get("venue") else f_missing("no venue column")
                aud = audience.model_copy(deep=True)
                if get("branch") and get("branch").text.strip():
                    b = N.parse_branches(get("branch").text)
                    if b:
                        aud.branches = b
                events.append(Event(event_id="", activity=activity, course_code=code, course_name=name, audience=aud,
                                    date=date, weekday_printed=wd, start=st, end=en, venue=venue))
    return events


# ------------------------------------------------------------------------------ paragraphs / sentences
DEADLINE_CUES = ["last date", "deadline", "on or before", "not later than", "अंतिम तिथि", "अंतिम तारीख", "अंतिम दिनांक",
                 "છેલ્લી તારીખ", "છેલ્લી તા", "છેલ્લી તારીખ"]
EXTEND_CUES = ["extended", "extension", "लंबी", "बढ़ा", "बढाई", "લંબાવી", "લંબાવ", "વધારો"]


def paragraphs(p: PageData) -> list:
    """Lines outside tables, merged into paragraphs by vertical gap. -> list[(text, bbox, conf)]."""
    lines = [l for l in p.lines if not in_table(p, l) and l.bbox[1] > 0.12 and l.bbox[1] < 0.9]
    paras, cur = [], []
    for l in lines:
        if cur:
            h = cur[-1].bbox[3] - cur[-1].bbox[1]
            gap = l.bbox[1] - cur[-1].bbox[3]
            # widely spaced lines still join when the sentence visibly carries on
            carries_on = not cur[-1].text.rstrip().endswith((".", "!", "?", "।", ":")) and (l.text[:1].islower() or l.text[:1].isdigit())
            if gap > (2.0 if carries_on else 0.9) * h:
                paras.append(cur)
                cur = []
        cur.append(l)
    if cur:
        paras.append(cur)
    out = []
    for g in paras:
        cs = [x.conf for x in g if x.conf is not None]
        out.append((" ".join(x.text for x in g), union_bbox([x.bbox for x in g]), sum(cs) / len(cs) if cs else None))
    return out


_ABBR = ["No.", "no.", "Ref.", "ref.", "Dt.", "dt.", "Sr.", "Dr.", "Prof.", "M.Sc.", "B.Tech.", "M.Tech.", "Ph.D.", "i.e.", "e.g.", "a.m.", "p.m."]


def sentences(text: str) -> list:
    t = text
    for i, a in enumerate(_ABBR):
        t = t.replace(a, a.replace(".", f"\u0001{i}\u0002"))
    parts = re.split(r"(?<=[।!?])\s+|(?<=[A-Za-z0-9\)])\.\s+(?=[A-Z])", t)
    out = []
    for s in parts:
        s = re.sub(r"\u0001\d+\u0002", ".", s).strip()
        if s:
            out.append(s)
    return out


def deadlines(pages: list, audience: Audience) -> list:
    evs = []
    for p in pages:
        for text, bbox, conf in paragraphs(p):
            for s in sentences(text):
                sl = nfc(s.lower())
                if not (any(c in sl for c in DEADLINE_CUES) or S.has_deadline_wording(s)):
                    continue
                ds = N.find_dates(s)
                ds = [d for d in ds if d.year is not None]
                if not ds:
                    continue
                ext = any(c in sl for c in EXTEND_CUES)
                refd = _target_date_index(s, ds)
                cand = [d for i, d in enumerate(ds) if i != refd]
                if not cand:
                    continue
                d = cand[-1] if ext else cand[0]
                raw = s[d.span[0]:d.span[1]]
                sc, why = score(_native(p), conf, not d.corrected, 1.0, 1.0, "date found in a sentence about a deadline")
                date = present(raw, d.iso, sc, why, ev(p.page_no, bbox, s))
                evs.append(Event(event_id="", activity="DEADLINE", course_code=missing("not a course-specific event"),
                                 course_name=missing("not a course-specific event"), audience=audience.model_copy(deep=True),
                                 date=date, weekday_printed=missing("not printed"), start=missing("not printed"),
                                 end=missing("not printed"), venue=missing("not printed")))
    return evs


_DATED = re.compile(r"(dated?|dt\.?|दिनांक|દિનાંક|તારીખ)\s*[:\-]?\s*$", re.I)


def _target_date_index(s: str, ds: list) -> Optional[int]:
    """Index of the date that identifies the referenced notice (after 'dated' or right after a ref number)."""
    sn = N.to_ascii_digits(s)
    for i, d in enumerate(ds):
        before = s[:d.span[0]].rstrip()
        if _DATED.search(before + " ") or _DATED.search(before):
            return i
        if REF_TOKEN.search(_clean_for_ref(before[-45:])) and i == 0 and len(ds) >= 2:
            return i
    return None


def _one(found: list, raw_sentence: str, what: str, native: bool, conf, evidence) -> Extracted:
    """Exactly one candidate -> that value; none -> missing; several -> unreadable."""
    if not found:
        return missing(f"no {what} in the sentence")
    if len(found) > 1:
        return unreadable(raw_sentence, f"more than one {what} in the sentence", 0.0, evidence)
    sc, why = score(native, conf, True, 0.8, 1.0, "read from a sentence, not a table")
    return present(found[0], found[0], sc, why, evidence)


def exams_from_sentences(pages: list, audience: Audience, activity: str, known: list) -> list:
    """Exam events written as sentences. `known` are table events, which are not repeated."""
    seen = {(e.date.value, e.course_code.value) for e in known}
    evs = []
    for p in pages:
        for text, bbox, conf in paragraphs(p):
            for s in sentences(text):
                if not S.is_exam_sentence(s) or S.has_deadline_wording(s):
                    continue
                ds = N.find_dates(s)
                if not ds:
                    continue
                e = ev(p.page_no, bbox, s)
                nat = _native(p)
                if len(ds) > 1:
                    date = unreadable(s, "more than one date in the sentence", 0.0, e)
                else:
                    raw = s[ds[0].span[0]:ds[0].span[1]]
                    if ds[0].year is None:
                        date = unreadable(raw, "year is not printed, so the date is incomplete", 0.0, e)
                    else:
                        sc, why = score(nat, conf, not ds[0].corrected, 0.8, 1.0, "read from a sentence, not a table")
                        date = present(raw, ds[0].iso, sc, why, e)
                code = _one(S.course_codes(s), s, "course code", nat, conf, e)
                if (date.value, code.value) in seen and date.value:
                    continue
                times = S.times_in(s, ds)
                if len(times) == 2:
                    start, end = (_one([t.hhmm], s, "time", nat, conf, e) for t in times)
                else:
                    start = _one([t.hhmm for t in times], s, "start time", nat, conf, e)
                    end = missing("no end time in the sentence")
                act = detect_activity(s)
                evs.append(Event(event_id="", activity=act if act != "OTHER" else activity, course_code=code,
                                 course_name=missing("course name is not read from sentences"),
                                 audience=audience.model_copy(deep=True), date=date,
                                 weekday_printed=missing("not read from sentences"), start=start, end=end,
                                 venue=_one(S.venues_in(s), s, "venue", nat, conf, e)))
                seen.add((date.value, code.value))
    return evs

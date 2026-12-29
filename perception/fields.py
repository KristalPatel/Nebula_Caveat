"""S3 EXTRACT (rule-based): header fields, timetable rows and per-field confidence.

Works on Page/Line/Word objects, so native-PDF text and OCR text share one code path.
Nothing is guessed: an absent field is MISSING, an unparseable one is UNREADABLE.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional

from contracts.schemas import Audience, Event, Evidence, Extracted, FieldState
from perception.aliases import ACTIVITY_CUES, nfc
from perception.layout import Line, Page, Word, union_bbox
from perception import normalize as N

# ---- confidence -----------------------------------------------------------------


def score(words: list[Word], fmt_ok: bool = True, structure: float = 1.0) -> tuple[float, str]:
    """confidence = mean word confidence x structure factor x format factor (0.5 if bad)."""
    mean = sum(w.conf for w in words) / max(len(words), 1)
    c = mean * structure * (1.0 if fmt_ok else 0.5)
    parts = [f"read={mean:.2f}"]
    if structure < 1.0:
        parts.append(f"structure={structure:.1f}")
    if not fmt_ok:
        parts.append("format check failed (x0.5)")
    return round(max(0.0, min(c, 1.0)), 3), ", ".join(parts)


def _ev(page: int, words: list[Word], snippet: str) -> Optional[Evidence]:
    if not words:
        return None
    return Evidence(page=page, bbox=union_bbox(words), snippet=snippet[:200])


def missing(reason: str = "not found") -> Extracted:
    return Extracted(state=FieldState.MISSING, confidence=None, confidence_reason=reason)


def present(raw: str, value: str, page: int, words: list[Word], fmt_ok: bool = True,
            structure: float = 1.0, note: str = "") -> Extracted:
    c, why = score(words, fmt_ok, structure)
    if note:
        why += f"; {note}"
    return Extracted(raw=raw, value=value, state=FieldState.PRESENT, confidence=c,
                     confidence_reason=why, evidence=_ev(page, words, raw))


def unreadable(raw: str, page: int, words: list[Word], why_text: str) -> Extracted:
    c, why = score(words, fmt_ok=False)
    return Extracted(raw=raw, value=None, state=FieldState.UNREADABLE, confidence=min(c, 0.3),
                     confidence_reason=f"{why}; {why_text}", evidence=_ev(page, words, raw))


def clean_text(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


# ---- table header detection --------------------------------------------------------
_KEYS = {
    "date": {"date", "दिनांक", "તારીખ"},
    "day": {"day", "दिन", "વાર"},
    "time": {"time", "समय", "સમય"},
    "code": {"code", "कोड", "કોડ"},
    "name": {"name", "title", "नाम", "નામ"},
    "venue": {"venue", "room", "स्थान", "સ્થળ"},
}
_COURSEISH = ("course", "subject", "कोर्स", "विषय", "કોર્સ", "વિષય")


@dataclass
class Table:
    keys: list[str]  # column keys in left-to-right order
    bounds: list[float]  # len(keys)-1 boundaries (page fractions)

    def col_of(self, x0: float) -> str:
        i = sum(1 for b in self.bounds if x0 >= b)
        return self.keys[i]


def detect_header(line: Line, context: Optional[list[Line]] = None) -> Optional[Table]:
    found: dict[str, tuple[float, float]] = {}
    ws = line.words
    for i, w in enumerate(ws):
        tok = w.text.strip(":.").lower()

        if tok == "start" and "start" not in found:
            found["start"] = (w.x0, w.x1)
            continue
        if tok == "end" and "end" not in found:
            found["end"] = (w.x0, w.x1)
            continue

        for key, names in _KEYS.items():
            if tok in names and key not in found:
                start_i = i
                if key in ("code", "name"):
                    for back in (1, 2):
                        if i - back >= 0 and ws[i - back].text.lower().startswith(_COURSEISH):
                            start_i = i - back
                            break
                found[key] = (ws[start_i].x0, w.x1)
                break
    # Recover split headings such as Course / Code on adjacent lines.
    if "code" not in found and context:
        course_words = [
            w for ln in context for w in ln.words
            if w.text.strip(":.").lower().startswith(_COURSEISH)
        ]
        code_words = [
            w for ln in context for w in ln.words
            if w.text.strip(":.").lower() in _KEYS["code"]
        ]

        aligned = [
            (course, code)
            for course in course_words
            for code in code_words
            if abs(course.x0 - code.x0) <= 0.025
            and abs(
                (course.y0 + course.y1) / 2
                - (code.y0 + code.y1) / 2
            ) <= 0.04
        ]

        if aligned:
            course, code = min(
                aligned,
                key=lambda pair: abs(
                    (pair[0].y0 + pair[0].y1) / 2
                    - (pair[1].y0 + pair[1].y1) / 2
                ),
            )
            found["code"] = (course.x0, code.x1)

    # Distinguish compound headings "Start Time" and "End Time"
    # from the legacy single "Time" column.
    if "start" in found and "end" in found:
        found.pop("time", None)

    if len(found) < 3:
        return None
    ordered = sorted(found.items(), key=lambda kv: kv[1][0])
    keys = [k for k, _ in ordered]
    bounds = [ordered[i + 1][1][0] - 0.012 for i in range(len(ordered) - 1)]  # cells are left-aligned under their header
    return Table(keys, bounds)


# ---- document parsing ------------------------------------------------------------------
_TITLE_WORDS = re.compile(
    r"time\s*table|timetable|notice|corrigendum|schedule|notification|circular|"
    r"समय\s*सारणी|सूचना|शुद्धिपत्र|परिपत्र|સમય\s*પત્રક|સૂચના|સુધારા|પરિપત્ર", re.IGNORECASE)
_DESIGNATION = re.compile(
    r"dean|registrar|director|head of|head,|hod\b|controller|professor|coordinator|convener|"
    r"अधिष्ठाता|डीन|कुलसचिव|निदेशक|ડીન|રજિસ્ટ્રાર|નિયામક", re.IGNORECASE)
_REF = re.compile(
    r"(?:ref(?:erence)?\.?\s*no\.?|संदर्भ\s*संख्या|સંદર્ભ\s*નં\.?)\s*[:\-]?\s*"
    r"([A-Za-z0-9][A-Za-z0-9/\-._]*[A-Za-z0-9])", re.IGNORECASE)
_ISSUER_PICK = re.compile(r"(Head,?\s*\w+|HOD,?\s*\w+|Dean\s*\([^)]*\)|Dean|Registrar|Director|Controller of Examinations)")
_NOT_ISSUER = re.compile(r"for information|copy to|cc:|notice board|forwarded", re.I)
_DATE_LABEL = re.compile(r"(?:date|दिनांक|તારીખ)\s*[:\-]\s*", re.IGNORECASE)
_AY = re.compile(r"(20\d\d)\s*[-–/]\s*((?:20)?\d\d)(?!\d)")
_DEADLINE = re.compile(r"last\s+date|deadline|on\s+or\s+before|अंतिम\s+तिथि|છેલ્લી\s+તારીખ", re.IGNORECASE)


def activity_from_title(title: str) -> str:
    t = title.lower()
    if re.search(r"make[\s-]?up|re-?exam|पुनः|ફરી", t):
        return "MAKEUP"
    if re.search(r"supplementary|backlog|पूरक|પૂરક", t):
        return "SUPPLEMENTARY"
    if re.search(r"mid[\s-]?sem|मध्य|મધ્ય", t):
        return "MID_SEM"
    if re.search(r"end[\s-]?sem|अंतिम|અંતિમ", t):
        return "END_SEM"
    if re.search(r"exam|परीक्षा|પરીક્ષા", t):
        return "EXAM"
    return "OTHER"


def detect_activity(title: Optional[str]) -> str:
    """Backward-compatible activity classifier used by Week 1 benchmarks."""
    t = nfc((title or "").lower())
    for act, cues in ACTIVITY_CUES:
        if any(c in t for c in cues):
            return act
    return "OTHER"


def make_event_id(code: Optional[str], aud: Audience, title: str = "", row: Optional[int] = None) -> str:
    if row is not None and not code:
        return f"ROW{row}-{aud.programme or 'X'}{aud.year or ''}"
    if code:
        return f"{code}-{aud.programme or 'X'}{aud.year or ''}"
    slug = re.sub(r"[^A-Za-z0-9]+", "-", title).strip("-")[:24].upper() or "UNTITLED"
    return f"DEADLINE-{slug}"


@dataclass
class Parsed:
    ref_no: Extracted
    issue_date: Extracted
    issuer: Extracted
    title: Extracted
    academic_year: Extracted
    audience: Audience
    activity: str
    events: list[Event]
    body: list[tuple[int, Line]]  # non-table lines in reading order (page, line)
    missed_rows: int = 0
    warnings: list[str] = field(default_factory=list)


def _cell_words(line: Line, table: Table) -> dict[str, list[Word]]:
    cells: dict[str, list[Word]] = {k: [] for k in table.keys}
    for w in line.words:
        cells[table.col_of(w.x0)].append(w)
    return cells


def _ctext(ws: list[Word]) -> str:
    return clean_text(" ".join(w.text for w in ws))


def _attach_split_weekday_fragments(rows: list[dict], pages: list[Page],
                                      table: Optional[Table]) -> None:
    """Join vertically split weekday words before assigning them to course rows."""
    if table is None or "day" not in table.keys:
        return

    for pg in pages:
        page_rows = [r for r in rows if r["page"] == pg.index]
        if not page_rows:
            continue

        def row_center(row):
            words = row["cells"].get("code", []) or row["line"].words
            return sum(w.yc for w in words) / len(words)

        page_rows.sort(key=row_center)
        centres = [row_center(r) for r in page_rows]
        row_line_ids = {id(w) for r in page_rows for w in r["line"].words}

        detached = sorted(
            (w for w in pg.words
             if id(w) not in row_line_ids and table.col_of(w.x0) == "day"),
            key=lambda w: w.y0,
        )

        clusters: list[list[Word]] = []
        for word in detached:
            if clusters:
                previous = clusters[-1][-1]
                horizontal_overlap = min(previous.x1, word.x1) - max(previous.x0, word.x0)
                vertical_gap = word.y0 - previous.y1
                if horizontal_overlap > 0 and -0.005 <= vertical_gap <= 0.02:
                    clusters[-1].append(word)
                    continue
            clusters.append([word])

        for cluster in clusters:
            combined = "".join(w.text for w in cluster)
            if not N.find_weekday(combined):
                continue

            group_center = sum(w.yc for w in cluster) / len(cluster)
            idx = min(range(len(centres)), key=lambda i: abs(group_center - centres[i]))

            gaps = []
            if idx > 0:
                gaps.append(centres[idx] - centres[idx - 1])
            if idx + 1 < len(centres):
                gaps.append(centres[idx + 1] - centres[idx])

            word_heights = [w.y1 - w.y0 for w in cluster]
            tolerance = min(gaps) * 0.49 if gaps else (
                1.5 * (sum(word_heights) / len(word_heights)) if word_heights else 0.015
            )

            if abs(group_center - centres[idx]) <= tolerance:
                page_rows[idx]["cells"].setdefault("day", []).extend(cluster)

        for row in page_rows:
            row["cells"].get("day", []).sort(key=lambda w: (w.yc, w.x0))


def parse_document(pages: list[Page]) -> Parsed:
    from perception import matrix

    body: list[tuple[int, Line]] = []
    matrix_events: list[Event] = []
    matrix_warnings: list[str] = []
    table: Optional[Table] = None
    rows: list[dict] = []
    last_date: Optional[tuple[int, str, list[Word], N.ParsedDate]] = None
    in_table = False
    for pg in pages:
        mx = matrix.parse_page(pg)
        if mx:  # matrix timetable page: columns = programmes, rows = dates
            matrix_events.extend(mx.events)
            matrix_warnings.extend(mx.warnings)
            body.extend((pg.index, ln) for ln in pg.lines if ln.bbox[3] <= mx.y_top or ln.bbox[1] >= mx.y_bottom)
            continue
        for line_idx, ln in enumerate(pg.lines):
            nearby = pg.lines[max(0, line_idx - 2):line_idx + 3]
            hdr = detect_header(ln, nearby)
            if hdr:
                table, in_table = hdr, True
                continue
            if table and in_table:
                cells = _cell_words(ln, table)
                code_txt = _ctext(cells.get("code", []))
                anchored = bool(N.COURSE_CODE_RE.search(code_txt.upper())) if "code" in table.keys else bool(N.find_dates(_ctext(cells.get("date", []))))
                if anchored:
                    rows.append({"page": pg.index, "cells": cells, "line": ln})
                    continue
                other = [k for k, v in cells.items() if v and k != "name"]
                if rows and cells.get("name") and not other and rows[-1]["page"] == pg.index:
                    rows[-1]["cells"]["name"] = rows[-1]["cells"]["name"] + cells["name"]  # wrapped name
                    continue
                if _DESIGNATION.search(ln.text) or not any(cells.values()):
                    in_table = False
            body.append((pg.index, ln))
    _attach_split_weekday_fragments(rows, pages, table)
    head = [(p, l) for p, l in body]
    top = head[:14]

    # --- header fields ---
    ref = missing("no reference number found")
    for p, l in top:
        m = _REF.search(l.text)
        if m:
            ws = l.words
            ref = present(m.group(1).rstrip(".,"), m.group(1).rstrip(".,"), p, ws, note="matched Ref. No. label")
            break
    if ref.state == FieldState.MISSING:
        for p, l in top:
            mn = re.match(r"\s*(?:No|Ref)\b\.?\s*[:.\-]?\s*(.+?)\s*$", clean_text(l.text), re.I)
            if not mn:
                continue
            cand = mn.group(1)
            dts = N.find_dates(cand)
            if dts and dts[-1].span[1] >= len(N.to_ascii_digits(cand)) - 1:
                cand = cand[: dts[-1].span[0]].strip()  # the date printed at the end of the line is the issue date
            if "/" not in cand:
                continue
            if re.fullmatch(r"[A-Za-z][\w .]*(?:/[\w .\-]*){2,}", cand):
                ref = present(cand, cand.replace(" ", ""), p, l.words, note="matched 'No.' line")
            else:
                ref = unreadable(cand, p, l.words, "reference number part is unclear or handwritten")
            break
    issue = missing("no issue date found")
    for p, l in top:
        m = _DATE_LABEL.search(l.text)
        pd = N.parse_date(l.text[m.end():]) if m else None
        if pd:
            issue = _date_extracted(pd, p, l.words)
            break
    if issue.state == FieldState.MISSING:  # no "Date:" label: a date on the header lines above the title
        for i, (p, l) in enumerate(top):
            if _TITLE_WORDS.search(l.text) and not _REF.search(l.text) and i > 0:
                break
            ds = [d for d in N.find_dates(l.text) if d.year]
            if ds and not _AY.fullmatch(l.text.strip()):
                issue = _date_extracted(ds[-1], p, l.words, note="date found in the letterhead, no 'Date:' label")
                break
    title_ex = missing("no title found")
    title_text = ""
    title_line = None
    for p, l in head[:25]:
        if _TITLE_WORDS.search(l.text) and not _REF.search(l.text):
            title_line = (p, l)
            title_text = clean_text(l.text)
            title_ex = present(title_text, title_text, p, l.words)
            break
    issuer = missing("no designation found")
    for p, l in reversed(head):
        if _DESIGNATION.search(l.text) and len(l.text) < 90 and not _NOT_ISSUER.search(l.text):
            mi = _ISSUER_PICK.search(l.text)
            t = clean_text(mi.group(1)).rstrip(",") if mi else clean_text(l.text)
            issuer = present(t, t, p, l.words)
            break
    ay = missing("no academic year found")
    for p, l in ([title_line] if title_line else []) + top:
        m = _AY.search(clean_text(l.text))
        if m:
            val = f"{m.group(1)}-{m.group(2)[-2:]}"
            ay = present(m.group(0), val, p, l.words, note="from title or ref line")
            break

    # --- audience: the audience-like line with most fields ---
    best, best_n = {"programme": None, "year": None, "semester": None, "branches": []}, -1
    for _p, l in head[:25]:
        a = N.parse_audience(l.text)
        n = sum(1 for k in ("programme", "year", "semester") if a[k]) + (1 if a["branches"] else 0)
        if n > best_n:
            best, best_n = a, n
    aud = Audience(**best)
    activity = activity_from_title(title_text)

    # --- events ---
    events: list[Event] = []
    carried: Optional[tuple] = None
    for r in rows:
        events.append(_row_event(r, table, aud, activity, carried))
        d = events[-1].date
        if d.state != FieldState.MISSING and "carried" not in d.confidence_reason:
            carried = (d, events[-1].weekday_printed)
    events = [e.model_copy(update={"activity": activity}) for e in matrix_events] + events
    # no table header found (OCR lost it): parse rows by pattern, with lower confidence
    if table is None and not matrix_events:
        events.extend(_fallback_events(body, aud, activity))
    if not events:
        events.extend(_deadline_events(head, aud, title_text))
    # deadline-style notice (no table): a "last date" sentence with a date
    if not rows and not events:  # (deadline notice)
        for p, l in head:
            if _DEADLINE.search(l.text):
                ds = N.find_dates(l.text)
                if ds:
                    pd = ds[-1]  # "extended from A to B": the new deadline is the last date
                    ev_date = _date_extracted(pd, p, l.words)
                    events.append(Event(
                        event_id=make_event_id(None, aud, title_text), activity="DEADLINE",
                        course_code=missing("not applicable"), course_name=missing("not applicable"),
                        audience=aud, date=ev_date, weekday_printed=missing(), start=missing(),
                        end=missing(), venue=missing()))
                    break
    return Parsed(ref, issue, issuer, title_ex, ay, aud, activity, events, body, warnings=matrix_warnings)


def _date_extracted(pd: N.ParsedDate, page: int, words: list[Word], structure: float = 1.0, note: str = "") -> Extracted:
    if pd.year is None:
        return unreadable(pd.raw, page, words, "year not printed; not copied from elsewhere")
    return present(pd.raw, pd.iso, page, words, fmt_ok=pd.valid, structure=structure,
                   note=note or ("" if pd.valid else "not a real calendar date"))


def _single_time_value(text: str) -> Optional[tuple[str, bool]]:
    """Normalise one independently printed time such as 09:30 AM."""
    match = re.fullmatch(
        r"(\d{1,2})\s*[:.]\s*(\d{2})\s*(a\.?m\.?|p\.?m\.?|am|pm)?",
        N.to_ascii_digits(clean_text(text)),
        re.IGNORECASE,
    )
    if not match:
        return None

    hour, minute = int(match.group(1)), int(match.group(2))
    meridiem = match.group(3)
    valid = hour < 24 and minute < 60

    if meridiem:
        meridiem = "am" if meridiem.lower().startswith("a") else "pm"
        if meridiem == "pm" and hour < 12:
            hour += 12
        elif meridiem == "am" and hour == 12:
            hour = 0

    return f"{hour:02d}:{minute:02d}", valid


def _row_event(r: dict, table: Table, aud: Audience, activity: str, carried) -> Event:
    pg, cells, line = r["page"], r["cells"], r["line"]
    code_ws = cells.get("code", [])
    code_txt = _ctext(code_ws)
    code_val = N.normalize_course_code(code_txt)
    code = present(code_txt, code_val, pg, code_ws) if code_val else unreadable(code_txt, pg, code_ws, "not a course code")
    name_ws = cells.get("name", [])
    name = present(_ctext(name_ws), _ctext(name_ws), pg, name_ws) if name_ws else missing("empty cell")

    date = missing("empty cell")
    wd = missing("no weekday column")
    date_ws = cells.get("date", [])
    if date_ws:
        pd = N.parse_date(_ctext(date_ws))
        date = _date_extracted(pd, pg, date_ws) if pd else unreadable(_ctext(date_ws), pg, date_ws, "not a date")
    elif carried and "date" in table.keys:
        cd, cwd = carried
        date = cd.model_copy(update={"confidence": round((cd.confidence or 0) * 0.7, 3),
                                     "confidence_reason": cd.confidence_reason + "; carried down from merged date cell (x0.7)"})
        wd = cwd
    if "day" in table.keys and cells.get("day"):
        dws = cells["day"]
        w = N.find_weekday(_ctext(dws))
        wd = present(_ctext(dws), w[:3].upper(), pg, dws) if w else unreadable(
            _ctext(dws), pg, dws, "not a weekday"
        )

    start = end = missing("empty cell")

    if "start" in table.keys or "end" in table.keys:
        for key in ("start", "end"):
            time_words = cells.get(key, [])
            if not time_words:
                continue
            raw_time = _ctext(time_words)
            parsed_time = _single_time_value(raw_time)
            if parsed_time:
                value, valid = parsed_time
                extracted = present(raw_time, value, pg, time_words, fmt_ok=valid)
            else:
                extracted = unreadable(raw_time, pg, time_words, "not a single time")
            if key == "start":
                start = extracted
            else:
                end = extracted
    else:
        tws = cells.get("time", [])
        if tws:
            tr = N.parse_time_range(_ctext(tws))
            if tr:
                s, e, ok = tr
                start = present(_ctext(tws), s, pg, tws, fmt_ok=ok)
                end = present(_ctext(tws), e, pg, tws, fmt_ok=ok)
            else:
                start = unreadable(_ctext(tws), pg, tws, "not a time range")
                end = unreadable(_ctext(tws), pg, tws, "not a time range")
    vws = cells.get("venue", [])
    venue = present(_ctext(vws), _ctext(vws), pg, vws) if vws else missing("empty cell")
    return Event(event_id=make_event_id(code_val, aud), activity=activity, course_code=code,
                 course_name=name, audience=aud, date=date, weekday_printed=wd, start=start,
                 end=end, venue=venue)


_FB_VENUE = re.compile(r"((?:Main|Central|Seminar|Exam)\s+Hal[l1I]|[A-Z]{1,4}[- ]?\d{1,3}[A-Z]?)\s*$")


def _fallback_events(body: list[tuple[int, Line]], aud: Audience, activity: str) -> list[Event]:
    """Rows found by pattern (date + time range) when no table header was detected."""
    out: list[Event] = []
    for p, ln in body:
        text = clean_text(ln.text)
        ds = N.find_dates(text)
        tm = N._TIME_RANGE.search(N.to_ascii_digits(text))
        if not ds or not tm:
            continue
        ws, structure = ln.words, 0.8
        tr = N.parse_time_range(text)
        wd_txt = text[ds[0].span[1]: tm.start()]
        wd = N.find_weekday(wd_txt)
        rest = N.to_ascii_digits(text)[tm.end():].strip()
        toks = rest.split()
        vm = _FB_VENUE.search(rest)
        venue_raw = vm.group(1) if vm else None
        body_rest = rest[: vm.start()].strip() if vm else rest
        cm = N.COURSE_CODE_RE.search(body_rest.upper())
        code_val = f"{cm.group(1)}{cm.group(2)}" if cm else None
        name_txt = clean_text(body_rest[cm.end():]) if cm else clean_text(" ".join(body_rest.split()[1:]))
        code_raw = cm.group(0) if cm else (body_rest.split()[0] if body_rest.split() else "")
        n = len(out) + 1
        note = "no table header found; row read by pattern"
        out.append(Event(
            event_id=make_event_id(code_val, aud, row=n), activity=activity,
            course_code=present(code_raw, code_val, p, ws, structure=structure, note=note) if code_val
            else unreadable(code_raw, p, ws, "course code not readable"),
            course_name=present(name_txt, name_txt, p, ws, structure=structure, note=note) if name_txt else missing("not found"),
            audience=aud, date=_date_extracted(ds[0], p, ws, structure=structure, note=note),
            weekday_printed=present(wd_txt.strip(), wd, p, ws, structure=structure) if wd else missing("no weekday read"),
            start=present(text[tm.start():tm.end()], tr[0], p, ws, fmt_ok=tr[2], structure=structure, note=note) if tr else missing(),
            end=present(text[tm.start():tm.end()], tr[1], p, ws, fmt_ok=tr[2], structure=structure, note=note) if tr else missing(),
            venue=present(venue_raw, clean_text(venue_raw), p, ws, structure=structure, note=note) if venue_raw else missing("not found")))
    return out


_DL_CUE = re.compile(r"\b(on or before|no later than|before|by|last date|deadline|till|until|due on|scheduled on)\b", re.I)
_DL_SKIP = re.compile(r"extend|reschedul|postpon|instead of|in place of|supersed|cancel", re.I)
_DL_RANGE = re.compile(r"\d\s*(?:st|nd|rd|th)?\s*[\-–]\s*\d{1,2}\s*(?:st|nd|rd|th)?\s*[A-Za-z]|[A-Za-z]{3,9}[,.]?\s*\d{4}\s*\)?\s*[\-–]")


def _deadline_events(head: list[tuple[int, Line]], aud: Audience, title_text: str) -> list[Event]:
    """One DEADLINE/SCHEDULED event per sentence with a single dated cue ("before 11th December, 2026").
    Date ranges are skipped: the contract holds one date per event (reported, not guessed)."""
    from perception.claims import _SPLIT, _paragraphs

    out: list[Event] = []
    seen: set[tuple[str, str]] = set()
    slug = re.sub(r"[^A-Za-z0-9]+", "-", title_text).strip("-")[:20].upper() or "NOTICE"
    for para in _paragraphs(head):
        text = clean_text(" ".join(l.text for _, l in para))
        page, words = para[0][0], [w for _, l in para for w in l.words]
        for sent in (x.strip() for x in _SPLIT.split(text)):
            m = _DL_CUE.search(sent)
            if not m or _DL_SKIP.search(sent):
                continue
            ds = [d for d in N.find_dates(sent[m.end():]) if d.year]
            if not ds:
                continue
            d = ds[0]
            tail = sent[m.end(): m.end() + d.span[1] + 6]
            if _DL_RANGE.search(sent[m.end() + max(d.span[0] - 2, 0): m.end() + d.span[1] + 14]) and re.search(r"[\-–]", tail):
                continue  # a date range, not a single deadline
            act = "SCHEDULED" if m.group(1).lower() == "scheduled on" else "DEADLINE"
            if (act, d.iso) in seen:
                continue
            seen.add((act, d.iso))
            n = len(out) + 1
            out.append(Event(
                event_id=f"{act}-{slug}-{n}", activity=act, course_code=missing("not applicable"),
                course_name=present(sent[:140], sent[:140], page, words[:1] or words, structure=0.8, note="sentence the date came from"),
                audience=aud, date=_date_extracted(d, page, words, structure=0.8, note="date taken from a sentence, not a table"),
                weekday_printed=missing(), start=missing(), end=missing(), venue=missing()))
    return out

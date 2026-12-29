"""Matrix timetables: dates down the left, one column per programme/semester, the time range
printed once per column, and one or more courses (with codes in brackets) inside each cell.

This is the layout of the real SVNIT CSE end-semester timetable. Columns come from the row of
time ranges (one range per column); rows come from the dates in the left margin. Venue is not in
this table (it lives in a separate seating page), so it is reported as missing, never guessed.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from statistics import median
from typing import Optional

from contracts.schemas import Audience, Event, Extracted
from perception import normalize as N
from perception.fields import (_date_extracted, clean_text, make_event_id, missing, present, unreadable)
from perception.layout import Line, Page, Word, group_words_into_lines, union_bbox

_CODE_IN_BRACKETS = re.compile(r"\(\s*([A-Za-z0-9 ]{4,8})\s*\)")
_CODE_OK = re.compile(r"[A-Z]{2,5}\d{2,3}[A-Z]?")
_CONFUSABLE = {"8": "S", "5": "S", "0": "O", "1": "I", "6": "G", "2": "Z"}
_LABELS = re.compile(r"^\W*(?:institute\s+elective|minor)\W*", re.I)


@dataclass
class MatrixResult:
    events: list[Event]
    y_top: float
    y_bottom: float
    warnings: list[str]


def _line_time_groups(line: Line):
    """Time ranges in a line with the words each one covers: [(parsed, words)]."""
    joined, offs, pos = "", [], 0
    for w in line.words:
        offs.append((pos, pos + len(w.text)))
        joined += w.text + " "
        pos = len(joined)
    ascii_j = N.to_ascii_digits(joined)
    out = []
    for m in N._TIME_RANGE.finditer(ascii_j):
        ws = [w for w, (a, b) in zip(line.words, offs) if a < m.end() and b > m.start()]
        tr = N.parse_time_range(m.group(0))
        if tr and ws:
            out.append((tr, ws, m.group(0)))
    return out


def _repair_code(token: str) -> tuple[Optional[str], bool]:
    """Return (code, repaired). Repair swaps look-alike digits for letters in the first two places."""
    t = re.sub(r"\s+", "", token).upper()
    if _CODE_OK.fullmatch(t):
        return t, False
    if len(t) >= 4:
        fixed = "".join(_CONFUSABLE.get(c, c) if i < 2 else c for i, c in enumerate(t))
        if _CODE_OK.fullmatch(fixed):
            return fixed, True
    return None, False


def _mean_conf(ws: list[Word]) -> float:
    return sum(w.conf for w in ws) / max(len(ws), 1)


def _col_of(x: float, bounds: list[float]) -> int:
    return sum(1 for b in bounds if x >= b)


def parse_page(pg: Page) -> Optional[MatrixResult]:
    rows_of_time = [(i, l, g) for i, l in enumerate(pg.lines) if len(g := _line_time_groups(l)) >= 2]
    if not rows_of_time:
        return None
    _, tline, groups = rows_of_time[0]
    cols = []
    for tr, ws, raw in groups:
        cols.append({"tr": tr, "words": ws, "raw": raw, "cx": sum((w.x0 + w.x1) / 2 for w in ws) / len(ws)})
    cols.sort(key=lambda c: c["cx"])
    centres = [c["cx"] for c in cols]
    bounds = [(centres[i] + centres[i + 1]) / 2 for i in range(len(centres) - 1)]
    spacing = median([centres[i + 1] - centres[i] for i in range(len(centres) - 1)])
    date_bound = centres[0] - spacing / 2
    t_y0, t_y1 = min(w.y0 for w in tline.words), max(w.y1 for w in tline.words)
    heights = [w.y1 - w.y0 for w in pg.words if w.y1 > w.y0]
    mh = median(heights) if heights else 0.01

    warnings: list[str] = []
    # column headers: words just above the time row
    band = [w for w in pg.words if t_y0 - 5 * mh < w.yc < t_y0 and w.x0 >= date_bound - 0.02]
    for j, c in enumerate(cols):
        ws = [w for w in band if _col_of((w.x0 + w.x1) / 2, bounds) == j]
        txt = clean_text(" ".join(w.text for ln in group_words_into_lines(ws) for w in ln.words))
        a = N.parse_audience(txt)
        sem_year = (a["semester"] + 1) // 2 if a["semester"] else None
        if a["programme"] == "BTECH" and sem_year and a["year"] != sem_year:
            warnings.append(f"Column '{txt}': year read as {a['year']} but semester {a['semester']} means year {sem_year}; "
                            "used the semester (OCR often reads III as II).")
            a["year"] = sem_year
        c["aud"] = Audience(**a)
        c["header"] = txt

    # row anchors: dates in the left margin below the time row
    anchors = []
    for w in pg.words:
        if w.x1 <= date_bound + 0.02 and w.y0 > t_y1:
            d = N.parse_date(w.text)
            if d:
                anchors.append((w, d))
    anchors.sort(key=lambda a: a[0].yc)
    if not anchors:
        return None
    ys = [a[0].yc for a in anchors]
    gap = median([ys[i + 1] - ys[i] for i in range(len(ys) - 1)]) if len(ys) > 1 else 0.08
    y_limit = ys[-1] + 0.6 * gap

    body = [w for w in pg.words if t_y1 < w.yc <= y_limit and w.x0 >= date_bound and w.conf >= 0.3]
    cells: dict[tuple[int, int], list[Word]] = {}
    for w in body:
        r = min(range(len(ys)), key=lambda i: abs(ys[i] - w.yc))
        c = _col_of((w.x0 + w.x1) / 2, bounds)
        cells.setdefault((r, c), []).append(w)

    for r in range(len(ys)):
        for c in range(len(cols)):
            if not any(ch.isalpha() for w in cells.get((r, c), []) for ch in w.text):
                warnings.append(f"No text read in the cell for {anchors[r][1].raw.strip()} / {cols[c]['header'] or f'column {c + 1}'}: "
                                "either there is no exam (a dash) or the scan lost it. Check the page.")
    events: list[Event] = []
    for (r, c), ws in sorted(cells.items()):
        col, (aw, ad) = cols[c], anchors[r]
        ordered = [w for ln in group_words_into_lines(ws) for w in ln.words]
        text, offs, pos = "", [], 0
        for w in ordered:
            offs.append((pos, pos + len(w.text)))
            text += w.text + " "
            pos = len(text)
        date_ex = _date_extracted(ad, pg.index, [aw])
        start_ex = present(col["raw"], col["tr"][0], pg.index, col["words"], fmt_ok=col["tr"][2])
        end_ex = present(col["raw"], col["tr"][1], pg.index, col["words"], fmt_ok=col["tr"][2])
        prev, found = 0, 0
        for m in _CODE_IN_BRACKETS.finditer(text):
            code, repaired = _repair_code(m.group(1))
            if code is None:
                continue
            found += 1
            code_ws = [w for w, (a, b) in zip(ordered, offs) if a < m.end() and b > m.start()]
            name_ws = [w for w, (a, b) in zip(ordered, offs) if a >= prev and b <= m.start()]
            name = clean_text(" ".join(w.text for w in name_ws)).strip("/| ")
            name = clean_text(_LABELS.sub("", name)).strip("/| ")
            note = f"code repaired from '{m.group(1).strip()}' (look-alike characters)" if repaired else ""
            code_ex = present(m.group(0).strip("()"), code, pg.index, code_ws, structure=0.6 if repaired else 1.0, note=note)
            name_ex = present(name, name, pg.index, name_ws) if name else missing("name not read")
            events.append(Event(
                event_id=make_event_id(code, col["aud"]), activity="", course_code=code_ex, course_name=name_ex,
                audience=col["aud"], date=date_ex, weekday_printed=missing("no weekday column"),
                start=start_ex, end=end_ex, venue=missing("venue is not in this table (see seating page)")))
            prev = m.end()
        letters = sum(ch.isalpha() for ch in text)
        if found == 0 and letters >= 3:  # something is printed but no code could be read: never drop silently
            events.append(Event(
                event_id=make_event_id(None, col["aud"], row=len(events) + 1), activity="",
                course_code=unreadable(clean_text(text), pg.index, ordered, "course code not readable"),
                course_name=present(clean_text(text), clean_text(text), pg.index, ordered, structure=0.7),
                audience=col["aud"], date=date_ex, weekday_printed=missing("no weekday column"),
                start=start_ex, end=end_ex, venue=missing("venue is not in this table (see seating page)")))
    if not events:
        return None
    return MatrixResult(events, t_y0 - 5 * mh, y_limit, warnings)

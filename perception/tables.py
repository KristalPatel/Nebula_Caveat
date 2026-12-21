"""Tables: pdfplumber for native PDFs; OpenCV line grid for scans; header-position fallback for
borderless or warped pages. Merged cells are carried down and flagged `inferred`."""
from __future__ import annotations
import re
import cv2
import numpy as np
from rapidfuzz import fuzz
from .aliases import HEADER_WORDS, nfc
from .common import Cell, Table, Word, group_lines, union_bbox
from .normalize import clean_space, find_dates, parse_course_code

_ORDER = ["start", "end", "course_code", "course_name", "date", "day", "time", "venue", "branch"]


def _norm(s: str) -> str:
    return re.sub(r"[^\w\s]", " ", nfc(s.lower())).strip()


def match_header(text: str, fuzzy: bool = True):
    """Canonical column for a header cell text, or None."""
    t = re.sub(r"\s+", " ", _norm(text))
    if not t:
        return None
    best, best_len = None, 0
    for canon in _ORDER:
        for a in HEADER_WORDS[canon]:
            an = _norm(a)
            if t == an:
                return canon
            if len(an) >= 4 and an in t and len(an) > best_len:
                best, best_len = canon, len(an)
    if best:
        return best
    if not fuzzy:
        return None
    for canon in _ORDER:
        for a in HEADER_WORDS[canon]:
            if len(a) >= 4 and fuzz.ratio(t, _norm(a)) >= 85:
                return canon
    return None


def header_map(row_texts: list) -> dict:
    m = {}
    for i, t in enumerate(row_texts):
        c = match_header(t)
        if c and c not in m:
            m[c] = i
    return m


# ------------------------------------------------------------------------------ native
def native_tables(page, page_no: int) -> list:
    W, H = float(page.width), float(page.height)
    out = []
    for strategy in (None, {"vertical_strategy": "text", "horizontal_strategy": "text"}):
        tabs = page.find_tables(table_settings=strategy) if strategy else page.find_tables()
        for t in tabs:
            rows = []
            for r in t.rows:
                cells = []
                for ci, bb in enumerate(r.cells):
                    if bb is None:
                        above = rows[-1][ci] if rows and ci < len(rows[-1]) else None
                        cells.append(Cell(above.text if above else "", above.bbox if above else (0, 0, 0, 0), None, True))
                        continue
                    try:
                        txt = page.crop(bb).extract_text() or ""
                    except Exception:  # noqa: BLE001
                        txt = ""
                    cells.append(Cell(clean_space(txt), (bb[0] / W, bb[1] / H, bb[2] / W, bb[3] / H), None, False))
                rows.append(cells)
            tb = Table(page_no, rows, "native-lines" if not strategy else "native-text")
            if find_header(tb) is not None:
                out.append(tb)
        if out:
            break
    return out


# ------------------------------------------------------------------------------ scans
def _cluster(vals, tol):
    vals = sorted(vals)
    groups = [[vals[0]]]
    for v in vals[1:]:
        if v - groups[-1][-1] <= tol:
            groups[-1].append(v)
        else:
            groups.append([v])
    return [float(np.mean(g)) for g in groups]


def scan_tables(gray: np.ndarray, words: list, page_no: int) -> list:
    h, w = gray.shape[:2]
    bw = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, 25, 15)
    hk = cv2.getStructuringElement(cv2.MORPH_RECT, (max(w // 18, 30), 1))
    vk = cv2.getStructuringElement(cv2.MORPH_RECT, (1, max(h // 40, 25)))
    lines = cv2.bitwise_or(cv2.morphologyEx(bw, cv2.MORPH_OPEN, hk), cv2.morphologyEx(bw, cv2.MORPH_OPEN, vk))
    lines = cv2.dilate(lines, np.ones((3, 3), np.uint8))
    n, _, stats, _ = cv2.connectedComponentsWithStats(255 - lines, connectivity=4)
    rects = []
    for i in range(1, n):
        x, y, ww, hh, a = stats[i]
        if x <= 1 or y <= 1 or x + ww >= w - 1 or y + hh >= h - 1:
            continue
        if a < 0.0004 * w * h or ww * hh > 0.5 * w * h or ww < 25 or hh < 20:
            continue
        rects.append((x - 2, y - 2, x + ww + 2, y + hh + 2))
    if len(rects) < 6:
        return []
    # one table: keep cells in the vertical band of the biggest cluster
    ys = sorted(r[1] for r in rects)
    med_h = float(np.median([r[3] - r[1] for r in rects]))
    xs_e = _cluster([r[0] for r in rects] + [r[2] for r in rects], 10)
    ys_e = _cluster([r[1] for r in rects] + [r[3] for r in rects], 10)
    nr, nc = len(ys_e) - 1, len(xs_e) - 1
    grid = [[None] * nc for _ in range(nr)]
    owner = {}

    def idx(edges, v):
        return int(np.argmin([abs(e - v) for e in edges]))
    for rc in rects:
        c0, c1, r0, r1 = idx(xs_e, rc[0]), idx(xs_e, rc[2]), idx(ys_e, rc[1]), idx(ys_e, rc[3])
        if c1 <= c0 or r1 <= r0:
            continue
        for r in range(r0, min(r1, nr)):
            for c in range(c0, min(c1, nc)):
                owner[(r, c)] = (r0, c0, rc)
    rows = []
    for r in range(nr):
        row = []
        for c in range(nc):
            if (r, c) not in owner:
                row.append(Cell("", (0, 0, 0, 0), None, False))
                continue
            r0, c0, rc = owner[(r, c)]
            sel = [wd for wd in words
                   if rc[0] <= (wd.bbox[0] + wd.bbox[2]) / 2 * w <= rc[2] and rc[1] <= (wd.bbox[1] + wd.bbox[3]) / 2 * h <= rc[3]]
            txt = " ".join(x.text for x in sorted(sel, key=lambda q: (round(q.bbox[1] * h / 12), q.bbox[0])))
            cf = [x.conf for x in sel if x.conf is not None]
            row.append(Cell(clean_space(txt), (rc[0] / w, rc[1] / h, rc[2] / w, rc[3] / h),
                            float(np.mean(cf)) if cf else None, (r, c) != (r0, c0)))
        rows.append(row)
    tb = Table(page_no, rows, "scan-grid")
    return [tb] if find_header(tb) is not None else []


# ------------------------------------------------------------------------------ fallback
def word_table(words: list, page_no: int) -> list:
    """Borderless / warped pages: header words fix the columns, lines are the rows."""
    lines = group_lines(words)
    hdr_i = hmap = None
    for i, ln in enumerate(lines):
        # header phrases: try single words and adjacent word pairs
        found = {}
        toks = ln.words
        j = 0
        used = 0
        while j < len(toks):
            two = toks[j].text + " " + toks[j + 1].text if j + 1 < len(toks) else None
            c2 = match_header(two, fuzzy=False) if two else None
            c1 = match_header(toks[j].text, fuzzy=False)
            if c2 and c2 not in found:
                found[c2] = toks[j].bbox[0]
                used += 2
                j += 2
                continue
            if c1 and c1 not in found and c1 not in ("branch",):
                found[c1] = toks[j].bbox[0]
                used += 1
            j += 1
        if len(found) >= 3 and ("date" in found or "course_code" in found) and used >= 0.7 * len(toks):
            hdr_i, hmap = i, found
            break
    if hdr_i is None:
        return []
    cols = sorted(hmap.items(), key=lambda kv: kv[1])
    starts = [x for _, x in cols]
    rows = [[Cell(k, (x, lines[hdr_i].bbox[1], x + 0.05, lines[hdr_i].bbox[3])) for k, x in cols]]
    cur = None
    last_bottom = lines[hdr_i].bbox[3]
    for ln in lines[hdr_i + 1:]:
        txt = ln.text
        is_start = bool(find_dates(txt)) or bool(parse_course_code(txt))
        lh = ln.bbox[3] - ln.bbox[1]
        if not is_start and (cur is None or ln.bbox[1] - last_bottom > 2.5 * lh):
            if cur is not None:
                break
            continue
        parts = [[] for _ in cols]
        for wd in ln.words:
            ci = 0
            for k, s in enumerate(starts):
                if wd.bbox[0] >= s - 0.012:
                    ci = k
            parts[ci].append(wd)
        if is_start:
            cur = [[] for _ in cols]
            rows.append(cur)
        for k, ws in enumerate(parts):
            cur[k] += ws
        last_bottom = ln.bbox[3]
    out = [rows[0]]
    for r in rows[1:]:
        cells = []
        for ws in r:
            ws = sorted(ws, key=lambda q: (q.bbox[1], q.bbox[0]))
            cf = [x.conf for x in ws if x.conf is not None]
            cells.append(Cell(clean_space(" ".join(x.text for x in ws)),
                              union_bbox([x.bbox for x in ws]) if ws else (0, 0, 0, 0),
                              float(np.mean(cf)) if cf else None, False))
        out.append(cells)
    tb = Table(page_no, out, "header-columns")
    return [tb] if len(tb.rows) > 1 else []


def find_header(tb: Table):
    """Index of the header row (within the first 3 rows) or None."""
    for i, r in enumerate(tb.rows[:3]):
        m = header_map([c.text for c in r])
        if len(m) >= 3 and ("date" in m or "course_code" in m):
            return i
    return None

"""Fictional notice generator. Writes the document AND its expected-output label at the same time.
English digital PDFs have a real text layer (reportlab). Everything else is rendered as an image
with proper Hindi/Gujarati shaping (Pillow + raqm), then degraded to look scanned or photographed.
Every page carries a 'fictional' footer so nothing here can be mistaken for an official notice."""
from __future__ import annotations
import datetime as dt
import re
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from .fonts import find_font
from redteam import degrade_legacy as D

FOOTER = "Fictional notice generated for CAVEAT testing - not an official SVNIT document"
LBL = {"en": {"ref": "Ref. No.:", "date": "Date:", "notice": "NOTICE"},
       "hi": {"ref": "संदर्भ क्रमांक:", "date": "दिनांक:", "notice": "सूचना"},
       "gu": {"ref": "સંદર્ભ ક્રમાંક:", "date": "તારીખ:", "notice": "સૂચના"}}
HEAD = {"en": {"code": "Course Code", "name": "Course Name", "date": "Date", "day": "Day", "time": "Time",
               "start": "Start Time", "end": "End Time", "venue": "Venue"},
        "hi": {"code": "कोर्स कोड", "name": "विषय", "date": "दिनांक", "day": "वार", "time": "समय", "start": "प्रारंभ",
               "end": "समाप्ति", "venue": "स्थान"},
        "gu": {"code": "કોર્સ કોડ", "name": "વિષય", "date": "તારીખ", "day": "વાર", "time": "સમય", "start": "શરૂ",
               "end": "પૂર્ણ", "venue": "સ્થળ"}}
WD = {"en": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"],
      "hi": ["सोमवार", "मंगलवार", "बुधवार", "गुरुवार", "शुक्रवार", "शनिवार", "रविवार"],
      "gu": ["સોમવાર", "મંગળવાર", "બુધવાર", "ગુરુવાર", "શુક્રવાર", "શનિવાર", "રવિવાર"]}
WD3 = ["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"]
SCRIPT = {"en": "Latin", "hi": "Devanagari", "gu": "Gujarati"}
DEVA = str.maketrans("0123456789", "०१२३४५६७८९")
GUJ = str.maketrans("0123456789", "૦૧૨૩૪૫૬૭૮૯")
INSTITUTE = "SARDAR VALLABHBHAI NATIONAL INSTITUTE OF TECHNOLOGY, SURAT"
SUBTITLE = "(An Institute of National Importance) - Fictional sample"


def digits(s: str, lang: str, use_native: bool) -> str:
    if not use_native:
        return s
    return s.translate(DEVA if lang == "hi" else GUJ if lang == "gu" else {})


def fmt_date(iso: str, style: str = "dd.mm.yyyy") -> str:
    y, m, d = iso.split("-")
    mon = dt.date(int(y), int(m), int(d)).strftime("%b") if False else ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"][int(m) - 1]
    return {"dd.mm.yyyy": f"{d}.{m}.{y}", "dd-mm-yyyy": f"{d}-{m}-{y}", "dd/mm/yyyy": f"{d}/{m}/{y}",
            "dd Mon yyyy": f"{d} {mon} {y}"}[style]


def fmt_time(hhmm: str) -> str:
    h, m = map(int, hhmm.split(":"))
    return f"{(h % 12) or 12:02d}:{m:02d} {'AM' if h < 12 else 'PM'}"


def weekday_of(iso: str) -> int:
    return dt.date.fromisoformat(iso).weekday()


def cell_texts(spec: dict, row: dict) -> list:
    lang, nat, ds = spec["lang"], spec.get("native_digits", False), spec.get("date_style", "dd.mm.yyyy")
    out = []
    for col in spec["table"]["columns"]:
        if col == "code":
            v = row["code"]
        elif col == "name":
            v = row["name"]
        elif col == "date":
            v = digits(fmt_date(row["date"], ds), lang, nat)
        elif col == "day":
            wd = WD3.index(row["wd"]) if row.get("wd") else weekday_of(row["date"])
            v = WD[lang][wd]
        elif col == "time":
            v = digits(f"{fmt_time(row['start'])} - {fmt_time(row['end'])}", lang, nat)
        elif col == "start":
            v = digits(fmt_time(row["start"]), lang, nat)
        elif col == "end":
            v = digits(fmt_time(row["end"]), lang, nat)
        else:
            v = row["venue"]
        out.append(v)
    return out


def ref_date_texts(spec):
    lang, nat = spec["lang"], spec.get("native_digits", False)
    return digits(fmt_date(spec["issue_date"], spec.get("date_style", "dd.mm.yyyy")), lang, nat)


# =============================== PIL renderer (any language) ===============================
_W, _H = 1654, 2339


class _Fonts:
    def __init__(self, lang, size):
        sc = SCRIPT[lang]
        self.f = {False: {}, True: {}}
        for b in (False, True):
            self.f[b]["lat"] = ImageFont.truetype(find_font("Latin", b), size)
            self.f[b]["ind"] = ImageFont.truetype(find_font(sc, b), size) if sc != "Latin" else self.f[b]["lat"]

    @staticmethod
    def runs(text):
        out, cur, kind = [], "", "lat"
        for ch in text:
            cp = ord(ch)
            k = "ind" if (0x0900 <= cp <= 0x0DFF) else None
            if k is None:
                k = kind if (ch.isspace() or not ch.isalpha()) and not ch.isdigit() else "lat"
                if ch.isdigit():
                    k = "lat"
            if k != kind and cur:
                out.append((kind, cur))
                cur = ""
            kind = k
            cur += ch
        if cur:
            out.append((kind, cur))
        return out

    def width(self, text, bold=False):
        return sum(self.f[bold][k].getlength(t) for k, t in self.runs(text))

    def draw(self, d, xy, text, bold=False, fill=(15, 15, 15)):
        x, y = xy
        for k, t in self.runs(text):
            d.text((x, y), t, font=self.f[bold][k], fill=fill)
            x += self.f[bold][k].getlength(t)

    def wrap(self, text, maxw, bold=False):
        lines, cur = [], ""
        for tok in text.split(" "):
            t = (cur + " " + tok).strip()
            if self.width(t, bold) <= maxw or not cur:
                cur = t
            else:
                lines.append(cur)
                cur = tok
        lines.append(cur)
        return lines


def render_page_image(spec: dict) -> np.ndarray:
    lang = spec["lang"]
    body, big, small = _Fonts(lang, 34), _Fonts(lang, 46), _Fonts(lang, 26)
    cellf = _Fonts(lang, 30)
    img = Image.new("RGB", (_W, _H), (255, 255, 255))
    d = ImageDraw.Draw(img)
    M = 130
    y = 110
    t = INSTITUTE
    head = _Fonts('en', 38)
    head.draw(d, ((_W - head.width(t, True)) / 2, y), t, True)
    y += 62
    small.draw(d, ((_W - small.width(SUBTITLE)) / 2, y), SUBTITLE)
    y += 50
    d.line([(M, y), (_W - M, y)], fill=(20, 20, 20), width=4)
    y += 40
    L = LBL[lang]
    body.draw(d, (M, y), f"{L['ref']} {spec['ref_no']}")
    dtxt = f"{L['date']} {ref_date_texts(spec)}"
    body.draw(d, (_W - M - body.width(dtxt), y), dtxt)
    y += 85
    title = L["notice"]
    big.draw(d, ((_W - big.width(title, True)) / 2, y), title, True)
    y += 66
    for ln in big.wrap(spec["title"], _W - 2 * M, True):
        big.draw(d, ((_W - big.width(ln, True)) / 2, y), ln, True)
        y += 60
    if spec.get("audience_line"):
        al = spec["audience_line"]
        body.draw(d, ((_W - body.width(al, True)) / 2, y + 6), al, True)
        y += 70
    y += 20
    for para in spec.get("intro", []):
        for ln in body.wrap(para, _W - 2 * M):
            body.draw(d, (M, y), ln)
            y += 50
        y += 20
    tb = spec.get("table")
    if tb:
        y = _draw_table(d, cellf, spec, M, y + 10) + 40
    for para in spec.get("body", []):
        for ln in body.wrap(para, _W - 2 * M):
            body.draw(d, (M, y), ln)
            y += 50
        y += 24
    y = max(y + 90, _H - 520)
    sig = spec["issuer"]
    body.draw(d, (_W - M - max(body.width(sig, True), 300), y), sig, True)
    body.draw(d, (_W - M - max(body.width(sig, True), 300), y + 48), "SVNIT, Surat")
    small.draw(d, (M, _H - 120), FOOTER)
    return cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)


def _draw_table(d, f, spec, M, y0):
    tb, lang = spec["table"], spec["lang"]
    cols = tb["columns"]
    widths = {"code": 0.15, "name": 0.30, "date": 0.15, "day": 0.15, "time": 0.28, "start": 0.13, "end": 0.13, "venue": 0.13}
    tot = sum(widths[c] for c in cols)
    xs = [M]
    for c in cols:
        xs.append(xs[-1] + (_W - 2 * M) * widths[c] / tot)
    rows = [[HEAD[lang][c] for c in cols]] + [cell_texts(spec, r) for r in tb["rows"]]
    pad = 14
    heights = []
    for ri, r in enumerate(rows):
        h = 0
        for ci, t in enumerate(r):
            n = len(f.wrap(t, xs[ci + 1] - xs[ci] - 2 * pad, ri == 0))
            h = max(h, n)
        heights.append(h * 42 + 2 * pad)
    ys = [y0]
    for h in heights:
        ys.append(ys[-1] + h)
    merges = {}   # (row, col) -> end row (inclusive) for vertical merge
    skip = set()
    if tb.get("merge_dates"):
        for ci, c in enumerate(cols):
            if c in ("date", "day"):
                ri = 1
                while ri < len(rows):
                    rj = ri
                    while rj + 1 < len(rows) and rows[rj + 1][ci] == rows[ri][ci]:
                        rj += 1
                    if rj > ri:
                        merges[(ri, ci)] = rj
                        skip.update((k, ci) for k in range(ri + 1, rj + 1))
                    ri = rj + 1
    lw = 3
    for ri, r in enumerate(rows):
        for ci, t in enumerate(r):
            if (ri, ci) in skip:
                continue
            ye = ys[merges.get((ri, ci), ri) + 1]
            d.rectangle([xs[ci], ys[ri], xs[ci + 1], ye], outline=(20, 20, 20), width=lw,
                        fill=(235, 235, 235) if ri == 0 else None)
            lines = f.wrap(t, xs[ci + 1] - xs[ci] - 2 * pad, ri == 0)
            th = len(lines) * 42
            yy = ys[ri] + ((ye - ys[ri]) - th) / 2
            for ln in lines:
                f.draw(d, (xs[ci] + pad, yy), ln, ri == 0)
                yy += 42
    return ys[-1]


# =============================== reportlab renderer (English, text layer) ====================
def render_pdf(spec: dict, path: str):
    from reportlab.lib.pagesizes import A4
    from reportlab.lib import colors
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
    ss = getSampleStyleSheet()
    st = ParagraphStyle("b", parent=ss["Normal"], fontSize=11, leading=15)
    sc = ParagraphStyle("c", parent=st, alignment=1)
    sb = ParagraphStyle("t", parent=sc, fontName="Helvetica-Bold", fontSize=14, leading=18)
    cs = ParagraphStyle("cell", parent=st, fontSize=9.5, leading=12)
    hs = ParagraphStyle("hd", parent=cs, fontName="Helvetica-Bold")
    esc = lambda s: s.replace("&", "&amp;").replace("<", "&lt;")  # noqa: E731
    doc = SimpleDocTemplate(path, pagesize=A4, leftMargin=45, rightMargin=45, topMargin=40, bottomMargin=40,
                            title=spec["title"], author="CAVEAT datagen")
    s = [Paragraph(f"<b>{INSTITUTE}</b>", sb), Paragraph(SUBTITLE, sc), Spacer(1, 6)]
    rd = Table([[Paragraph(f"{LBL['en']['ref']} {esc(spec['ref_no'])}", st),
                 Paragraph(f"{LBL['en']['date']} {ref_date_texts(spec)}", ParagraphStyle("r", parent=st, alignment=2))]],
               colWidths=[330, 175])
    rd.setStyle(TableStyle([("LINEABOVE", (0, 0), (-1, 0), 1.2, colors.black), ("TOPPADDING", (0, 0), (-1, -1), 8)]))
    s += [rd, Spacer(1, 8), Paragraph("<b>NOTICE</b>", sb), Paragraph(f"<b>{esc(spec['title'])}</b>", sc)]
    if spec.get("audience_line"):
        s.append(Paragraph(f"<b>{esc(spec['audience_line'])}</b>", sc))
    s.append(Spacer(1, 10))
    for p in spec.get("intro", []):
        s += [Paragraph(esc(p), st), Spacer(1, 6)]
    tb = spec.get("table")
    if tb:
        cols = tb["columns"]
        data = [[Paragraph(HEAD["en"][c], hs) for c in cols]] + [[Paragraph(esc(t), cs) for t in cell_texts(spec, r)] for r in tb["rows"]]
        wmap = {"code": 70, "name": 150, "date": 70, "day": 65, "time": 120, "start": 65, "end": 65, "venue": 70}
        tot = sum(wmap[c] for c in cols)
        t = Table(data, colWidths=[505 * wmap[c] / tot for c in cols], repeatRows=1)
        style = [("GRID", (0, 0), (-1, -1), 0.8, colors.black), ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E8E8E8")),
                 ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]
        if tb.get("merge_dates"):
            for ci, c in enumerate(cols):
                if c in ("date", "day"):
                    ri = 1
                    texts = [cell_texts(spec, r)[ci] for r in tb["rows"]]
                    while ri <= len(texts):
                        rj = ri
                        while rj + 1 <= len(texts) and texts[rj] == texts[ri - 1]:
                            rj += 1
                        if rj > ri:
                            style.append(("SPAN", (ci, ri), (ci, rj)))
                        ri = rj + 1
        t.setStyle(TableStyle(style))
        s += [t, Spacer(1, 12)]
    for p in spec.get("body", []):
        s += [Paragraph(esc(p), st), Spacer(1, 8)]
    s += [Spacer(1, 60), Paragraph(f"<b>{esc(spec['issuer'])}</b><br/>SVNIT, Surat", ParagraphStyle("sg", parent=st, alignment=2)),
          Spacer(1, 40), Paragraph(f"<font size=8 color='#666666'>{FOOTER}</font>", st)]
    doc.build(s)


# =============================== variants and labels ===========================================
def apply_variant(img: np.ndarray, variant: str, seed: int = 0) -> np.ndarray:
    if variant == "clean":
        return img
    if variant == "scan":
        return D.jpeg(D.blur(D.noise(D.rotate(img, 1.8 + 0.3 * (seed % 3)), 9, seed), 3), 55)
    if variant == "rotated":
        return D.jpeg(D.noise(D.rotate(img, -4.5), 6, seed), 60)
    if variant == "lowcontrast":
        return D.jpeg(D.noise(D.low_contrast(D.rotate(img, 0.8)), 7, seed), 55)
    if variant == "photo":
        return D.jpeg(D.blur(D.shadow(D.photo_perspective(img, seed=seed)), 5), 40)
    raise ValueError(variant)


def event_key(spec, row):
    a = spec.get("audience", {})
    return f"{row['code']}-{a.get('programme', 'X')}{a.get('year') or ''}"


def build_label(spec: dict, files: list) -> dict:
    a = spec.get("audience", {})
    ev = []
    for r in spec.get("table", {}).get("rows", []) if spec.get("table") else []:
        wd = r.get("wd") or WD3[weekday_of(r["date"])]
        e = {"event": event_key(spec, r), "course_code": r["code"], "date": r.get("printed_date", r["date"]),
             "weekday_printed": wd, "start": r["start"], "end": r["end"], "venue": r["venue"]}
        ev.append(e)
    for dl in spec.get("deadlines", []):
        ev.append({"event": f"DEADLINE-{dl['date']}", "activity": "DEADLINE", "date": dl["date"]})
    return {"case_id": spec["case_id"], "group_id": spec.get("group_id", spec["id"]), "author": "A",
            "documents": files, "fields": {f: ev for f in files[:1]},
            "header": {"ref_no": spec["ref_no"], "issue_date": spec["issue_date"], "issuer": spec["issuer"],
                       "academic_year": spec["academic_year"], "title": spec["title"]},
            "audience": a, "claims": spec.get("claims", []),
            "relations": spec.get("relations", []),
            "tags": spec.get("tags", []) + [spec["lang"]], "verified_by_human": False,
            "note": "Generated by datagen from the spec; a human must verify by eye before use."}


def make(spec: dict, outdir) -> dict:
    """Write the document to outdir and return its label (also saved as <id>.json by the caller)."""
    from pathlib import Path
    out = Path(outdir)
    out.mkdir(parents=True, exist_ok=True)
    fmt = spec.get("format", "pdf")
    fname = f"{spec['id']}.{fmt}"
    path = out / fname
    if fmt == "pdf" and spec["lang"] == "en" and spec.get("variant", "clean") == "clean":
        render_pdf(spec, str(path))
    else:
        img = apply_variant(render_page_image(spec), spec.get("variant", "clean"), spec.get("seed", 0))
        if fmt == "pdf":
            Image.fromarray(cv2.cvtColor(img, cv2.COLOR_BGR2RGB)).save(str(path), "PDF", resolution=200)
        elif fmt == "png":
            cv2.imwrite(str(path), img)
        else:
            cv2.imwrite(str(path), img, [cv2.IMWRITE_JPEG_QUALITY, 80])
    return build_label(spec, [fname])

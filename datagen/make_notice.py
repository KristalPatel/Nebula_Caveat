"""Fictional notice generator (digital PDF + labels). All content is synthetic.

make_notice(spec, out_dir) writes <name>.pdf (real text layer) and <name>.label.json with the
expected fields, so accuracy can be measured. No real student or staff data is used.
Indic text is shaped with HarfBuzz (needs `pip install fpdf2 uharfbuzz`).
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from typing import Optional

from fpdf import FPDF

FONT_DIR = Path(__file__).parent / "fonts"
INSTITUTE = "SARDAR VALLABHBHAI NATIONAL INSTITUTE OF TECHNOLOGY, SURAT"
SAMPLE_LINE = "Fictional sample for software testing only"
WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
WD_HI = ["सोमवार", "मंगलवार", "बुधवार", "गुरुवार", "शुक्रवार", "शनिवार", "रविवार"]
WD_GU = ["સોમવાર", "મંગળવાર", "બુધવાર", "ગુરુવાર", "શુક્રવાર", "શનિવાર", "રવિવાર"]
DEV = str.maketrans("0123456789", "०१२३४५६७८९")
GUJ = str.maketrans("0123456789", "૦૧૨૩૪૫૬૭૮૯")

LABELS = {
    "en": dict(ref="Ref. No.", date="Date", prog="Programme", year="Year", sem="Semester", br="Branch",
               cols=["Date", "Day", "Time", "Course Code", "Course Name", "Venue"], dean="Dean (Academic)"),
    "hi": dict(ref="संदर्भ संख्या", date="दिनांक", prog="कार्यक्रम", year="वर्ष", sem="सेमेस्टर", br="शाखा",
               cols=["दिनांक", "दिन", "समय", "कोर्स कोड", "कोर्स का नाम", "स्थान"], dean="डीन (शैक्षणिक)"),
    "gu": dict(ref="સંદર્ભ નં.", date="તારીખ", prog="પ્રોગ્રામ", year="વર્ષ", sem="સેમેસ્ટર", br="શાખા",
               cols=["તારીખ", "વાર", "સમય", "કોર્સ કોડ", "કોર્સનું નામ", "સ્થળ"], dean="ડીન (શૈક્ષણિક)"),
}
TITLES = {
    "en": {"END_SEM": "End Semester Examination Time Table", "MAKEUP": "Make-up Examination Time Table",
           "CORR": "Corrigendum to Examination Time Table", "DEADLINE": "Notice: Extension of Last Date for Fee Payment"},
    "hi": {"END_SEM": "अंतिम सेमेस्टर परीक्षा समय सारणी", "CORR": "परीक्षा समय सारणी शुद्धिपत्र"},
    "gu": {"END_SEM": "અંતિમ સેમેસ્ટર પરીક્ષા સમય પત્રક", "CORR": "પરીક્ષા સમય પત્રક સુધારો"},
}


@dataclass
class Row:
    code: str
    name: str
    day: date
    start: str
    end: str
    venue: Optional[str]
    printed_year: Optional[int] = None  # print a different year than the real one (defect case)
    weekday_year_shift: int = 0  # weekday computed from this many years later
    merge_date: bool = False  # leave date cell empty (merged with the row above)


@dataclass
class Spec:
    name: str
    lang: str = "en"  # en | hi | gu
    kind: str = "END_SEM"  # END_SEM | MAKEUP | CORR | DEADLINE
    ref_no: str = "SVNIT/EXAM/ODD/101/2025-26"
    issue: date = date(2026, 1, 5)
    ay: str = "2025-26"
    sem_label: str = "Odd Semester"
    programme: str = "B.Tech."
    year: str = "II"
    semester: str = "III"
    branches: str = "CSE, ECE"
    rows: list[Row] = field(default_factory=list)
    date_fmt: str = "dmy-"  # dmy- | dmy/ | dMonY
    time_fmt: str = "24h"  # 24h | 12h
    native_digits: bool = False
    corr: Optional[dict] = None  # for CORR: {target_ref, target_date, code, name, field, old, new}
    deadline: Optional[dict] = None  # {old, new}
    noise: Optional[str] = None  # None | "scan" | "photo"
    angle: float = 0.0
    tags: list[str] = field(default_factory=list)


def _fmt_date(d: date, fmt: str, year: Optional[int] = None) -> str:
    y = year or d.year
    if fmt == "dmy/":
        return f"{d.day:02d}/{d.month:02d}/{y}"
    if fmt == "dMonY":
        return f"{d.day} {d.strftime('%b')} {y}"
    return f"{d.day:02d}-{d.month:02d}-{y}"


def _digits(s: str, spec: Spec) -> str:
    if not spec.native_digits:
        return s
    return s.translate(DEV if spec.lang == "hi" else GUJ if spec.lang == "gu" else {})


def _fmt_time(t: str, fmt: str) -> str:
    if fmt == "24h":
        return t
    h, m = int(t[:2]), t[3:]
    return f"{(h % 12) or 12:02d}:{m} {'AM' if h < 12 else 'PM'}"


def _weekday(d: date, lang: str) -> str:
    return {"en": WEEKDAYS, "hi": WD_HI, "gu": WD_GU}[lang][d.weekday()]


def _pdf(spec: Spec) -> FPDF:
    pdf = FPDF(format="A4", unit="mm")
    pdf.set_margins(10, 12, 10)
    pdf.add_page()
    pdf.add_font("latin", "", str(FONT_DIR / "NotoSans.ttf"))
    pdf.add_font("deva", "", str(FONT_DIR / "NotoSansDevanagari.ttf"))
    pdf.add_font("guj", "", str(FONT_DIR / "NotoSansGujarati.ttf"))
    pdf.set_text_shaping(True)
    return pdf


def _font(pdf: FPDF, lang: str, size: float):
    pdf.set_font({"en": "latin", "hi": "deva", "gu": "guj"}[lang], size=size)


def _body_text(spec: Spec) -> str:
    L, c = spec.lang, spec.corr
    if spec.kind == "DEADLINE":
        d = spec.deadline
        return (f"The last date for payment of fee for {spec.sem_label} {spec.ay} is extended from "
                f"{_fmt_date(d['old'], spec.date_fmt)} to {_fmt_date(d['new'], spec.date_fmt)}. "
                "No further extension will be given.")
    if spec.kind == "CORR":
        td = _fmt_date(c["target_date"], spec.date_fmt)
        new, old = c["new"], c["old"]
        if L == "en":
            what = {"date": "date", "venue": "venue", "time": "time"}[c["field"]]
            return (f"In partial modification of the Notice No. {c['target_ref']} dated {td}, the examination of "
                    f"{c['code']} ({c['name']}) shall now be held with revised {what} {new} instead of {old}.")
        if L == "hi":
            return (f"सूचना संख्या {c['target_ref']} दिनांक {td} में आंशिक संशोधन करते हुए, {c['code']} की परीक्षा "
                    f"{old} के स्थान पर {new} को आयोजित की जाएगी।")
        return (f"નોટિસ નં. {c['target_ref']} તારીખ {td} માં આંશિક સુધારો કરીને, {c['code']} ની પરીક્ષા "
                f"{old} ને બદલે {new} ના રોજ લેવામાં આવશે.")
    return {"en": "The End Semester Examinations will be held as per the schedule given below. Students must carry their ID cards.",
            "hi": "अंतिम सेमेस्टर परीक्षाएँ नीचे दी गई समय सारणी के अनुसार आयोजित की जाएँगी।",
            "gu": "અંતિમ સેમેસ્ટર પરીક્ષાઓ નીચે આપેલા સમયપત્રક મુજબ લેવામાં આવશે."}[L]


def render_pdf(spec: Spec, path: Path) -> None:
    L, lab = spec.lang, LABELS[spec.lang]
    pdf = _pdf(spec)
    _font(pdf, "en", 12)
    pdf.cell(0, 7, INSTITUTE, align="C", new_x="LMARGIN", new_y="NEXT")
    _font(pdf, "en", 8)
    pdf.cell(0, 5, SAMPLE_LINE, align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(2)
    _font(pdf, L, 10)
    ref_line = f"{lab['ref']}: {spec.ref_no}"
    date_line = f"{lab['date']}: {_digits(_fmt_date(spec.issue, spec.date_fmt), spec)}"
    pdf.cell(120, 6, ref_line)
    pdf.cell(0, 6, date_line, align="R", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(2)
    _font(pdf, L, 12)
    title = TITLES[L].get(spec.kind, TITLES["en"].get(spec.kind, "Notice"))
    if spec.kind in ("END_SEM", "MAKEUP"):
        title += f" ({spec.sem_label} {spec.ay})" if L == "en" else f" ({spec.ay})"
    pdf.cell(0, 8, title, align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(1)
    _font(pdf, L, 10)
    aud = (f"{lab['prog']}: {spec.programme} | {lab['year']}: {spec.year} | {lab['sem']}: {spec.semester} | "
           f"{lab['br']}: {spec.branches}")
    pdf.cell(0, 6, aud, new_x="LMARGIN", new_y="NEXT")
    pdf.ln(2)
    pdf.multi_cell(0, 6, _body_text(spec), new_x="LMARGIN", new_y="NEXT")
    pdf.ln(3)
    if spec.rows:
        widths = [26, 22, 40, 24, 50, 28]
        _font(pdf, L, 9)
        for w, h in zip(widths, lab["cols"]):
            pdf.cell(w, 7, h, border=1)
        pdf.ln()
        for r in spec.rows:
            shown_year = r.printed_year or r.day.year
            wd_day = r.day.replace(year=r.day.year + r.weekday_year_shift) if r.weekday_year_shift else r.day
            d_txt = "" if r.merge_date else _digits(_fmt_date(r.day, spec.date_fmt, shown_year), spec)
            wd_txt = "" if r.merge_date else _weekday(wd_day, L)
            t_txt = _digits(f"{_fmt_time(r.start, spec.time_fmt)} - {_fmt_time(r.end, spec.time_fmt)}", spec)
            cells = [d_txt, wd_txt, t_txt, r.code, r.name, r.venue or ""]
            for i, (w, t) in enumerate(zip(widths, cells)):
                _font(pdf, L if i in (0, 1, 2) else "en", 9)
                pdf.cell(w, 7, t, border=1)
            pdf.ln()
        pdf.ln(3)
    pdf.ln(12)
    _font(pdf, L, 10)
    pdf.cell(0, 6, lab["dean"], align="R", new_x="LMARGIN", new_y="NEXT")
    pdf.output(str(path))


def label_of(spec: Spec, filename: str) -> dict:
    aud_prog = {"B.Tech.": "BTECH", "M.Tech.": "MTECH", "M.Sc.": "MSC", "MBA": "MBA"}[spec.programme]
    roman = {"I": 1, "II": 2, "III": 3, "IV": 4}
    yr, sem = roman[spec.year], roman.get(spec.semester, None) or int(spec.semester)
    title = TITLES[spec.lang].get(spec.kind, "")
    if spec.kind in ("END_SEM", "MAKEUP"):
        title += f" ({spec.sem_label} {spec.ay})" if spec.lang == "en" else f" ({spec.ay})"
    activity = {"END_SEM": "END_SEM", "MAKEUP": "MAKEUP", "CORR": "OTHER", "DEADLINE": "DEADLINE"}[spec.kind]
    events = []
    for r in spec.rows:
        events.append({"event_id": f"{r.code}-{aud_prog}{yr}", "course_code": r.code, "course_name": r.name,
                       "date": f"{r.printed_year or r.day.year:04d}-{r.day.month:02d}-{r.day.day:02d}",
                       "start": r.start, "end": r.end, "venue": r.venue})
    if spec.kind == "DEADLINE":
        d = spec.deadline["new"]
        events.append({"event_id": None, "course_code": None, "course_name": None,
                       "date": d.isoformat(), "start": None, "end": None, "venue": None})
    claims = []
    if spec.kind == "CORR":
        c = spec.corr
        fld = c["field"]
        claims.append({"kind": "CORRECTS", "target_ref": c["target_ref"],
                       "target_date": c["target_date"].isoformat(),
                       "field": fld, "old_value": c["old_iso"], "new_value": c["new_iso"],
                       "event_id": f"{c['code']}-{aud_prog}{yr}"})
    if spec.kind == "DEADLINE":
        claims.append({"kind": "EXTENDS", "target_ref": None, "target_date": None, "field": "date",
                       "old_value": spec.deadline["old"].isoformat(), "new_value": spec.deadline["new"].isoformat(),
                       "event_id": None})
    return {"file": filename, "language": spec.lang, "tags": spec.tags,
            "header": {"ref_no": spec.ref_no, "issue_date": spec.issue.isoformat(), "academic_year": spec.ay,
                       "issuer": LABELS[spec.lang]["dean"], "title": title},
            "audience": {"programme": aud_prog, "year": yr, "semester": sem},
            "events": events, "claims": claims}


def make_notice(spec: Spec, out_dir: str | Path, seed: int = 0) -> Path:
    """Write the notice as PDF / scan PDF / JPG depending on spec.noise; return the file path."""
    import cv2
    import numpy as np
    import pypdfium2 as pdfium
    from PIL import Image

    from redteam import degrade

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    pdf_path = out / f"{spec.name}.pdf"
    render_pdf(spec, pdf_path)
    final = pdf_path
    if spec.noise:
        doc = pdfium.PdfDocument(str(pdf_path))
        pil = doc[0].render(scale=3).to_pil().convert("RGB")
        doc.close()
        img = cv2.cvtColor(np.array(pil), cv2.COLOR_RGB2BGR)
        if spec.noise == "scan":
            img = degrade.scan_effect(rotate_if(img, spec.angle), seed)
            final = out / f"{spec.name}.pdf"
            Image.fromarray(cv2.cvtColor(img, cv2.COLOR_BGR2RGB)).save(str(final), "PDF", resolution=216.0)
        else:
            img = degrade.phone_photo(img, seed, spec.angle or 4.0)
            final = out / f"{spec.name}.jpg"
            cv2.imwrite(str(final), img)
            pdf_path.unlink()
    (out / f"{spec.name}.label.json").write_text(json.dumps(label_of(spec, final.name), indent=2, ensure_ascii=False), encoding="utf-8")
    return final


def rotate_if(img, ang):
    from redteam import degrade
    return degrade.rotate(img, ang) if ang else img

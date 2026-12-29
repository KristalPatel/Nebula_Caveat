"""Five fictional samples for the wider input types:  python -m datagen.make_a6
Labels come from the text drawn here, never from what the system reads. They start unverified."""
import json
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from .fonts import find_font

OUT = Path("data/dev/a")
ABSENT = "<absent>"


def draw(name, lines, tilt=0.0, noise=0.0):
    im = Image.new("RGB", (1600, 2000), "white")
    d, font = ImageDraw.Draw(im), ImageFont.truetype(find_font("Latin"), 34)
    for i, text in enumerate(lines):
        d.text((120, 150 + 72 * i), text, font=font, fill="black")
    if tilt:
        im = im.rotate(tilt, fillcolor="white", resample=Image.BICUBIC)
    if noise:
        a = np.array(im, dtype=float) + np.random.default_rng(6).normal(0, noise, (2000, 1600, 1))
        im = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
    im.save(OUT / name)


def header(ref=ABSENT, date=ABSENT, issuer=ABSENT, title=None):
    return {"ref_no": ref, "issue_date": date, "issuer": issuer, "academic_year": ABSENT, "title": title}


def event(date, venue, start="10:00", end="13:00"):
    return {"event": "CS301-BTECH2", "course_code": "CS301", "date": date, "start": start, "end": end, "venue": venue}


def label(case, docs, tags):
    """docs: file -> (header, events, values)"""
    per = {f: {"header": h, "audience": {}, "claims": [], "tags": tags, "values": v} for f, (h, _, v) in docs.items()}
    first = next(iter(per.values()))
    data = {"case_id": case, "group_id": case.lower(), "author": "A", "documents": list(docs),
            "fields": {f: ev for f, (_, ev, _) in docs.items()}, "header": first["header"], "audience": {},
            "claims": [], "relations": [], "tags": tags, "verified_by_human": False,
            "note": "Fictional sample from datagen/make_a6.py; a human must verify by eye before use.", "per_doc": per}
    (OUT / f"{case}.json").write_text(json.dumps(data, indent=2), encoding="utf-8")


def build():
    draw("A13.png", ["NOTICE", "Hostel Fee Notice", "Ref: SVNIT/Hostel/Fee/18/2026-27", "Date: 05/11/2026", "",
                     "Room rent 12000", "Mess advance 18000", "Maintenance fee 1500", "Total 30500", "",
                     "Pay before 20 November 2026.", "", "Chief Warden"])
    h = header("SVNIT/Hostel/Fee/18/2026-27", "2026-11-05", "Chief Warden", "Hostel Fee Notice")
    h["academic_year"] = "2026-2027"
    label("DEV-A-21", {"A13.png": (h, [], {"room_rent": "12000", "mess_advance": "18000", "maintenance_fee": "1500",
                                           "total": "30500"})}, ["fee", "wrong_total", "en"])

    draw("A14.png", ["CAMPUS STORE", "Bill No 2291", "Date: 07/11/2026", "", "Notebook 3 150.00", "Pen set 1 90.00",
                     "Lab coat 1 420.00", "Subtotal 660.00", "GST 33.00", "Total 693.00", "Cash 700.00", "Change 7.00"],
         tilt=1.5, noise=6)
    h = header(date="2026-11-07", title=ABSENT)
    label("DEV-A-22", {"A14.png": (h, [], {"item_1_amount": "150.00", "item_2_amount": "90.00", "item_3_amount": "420.00",
                                           "subtotal": "660.00", "tax": "33.00", "total": "693.00", "cash": "700.00",
                                           "change": "7.00"})}, ["receipt", "scan", "en"])

    exam = lambda venue, date: ["NOTICE", "Mid Semester Examination", ref(venue), f"Date: {date}", "",  # noqa: E731
                                "For B.Tech III Semester CSE", "",
                                "The CS301 examination will be held on 14 December 2026",
                                f"from 10:00 AM to 1:00 PM in room {venue}.", "", "Registrar"]

    def ref(venue):
        return f"Ref: SVNIT/Acad/Mid/{'61' if venue == 'LH-101' else '67'}/2026-27"

    draw("A15.png", exam("LH-101", "10/11/2026"))
    draw("A16.png", exam("LH-305", "18/11/2026"))
    docs = {}
    for f, venue, issued in (("A15.png", "LH-101", "2026-11-10"), ("A16.png", "LH-305", "2026-11-18")):
        h = header(ref(venue)[5:], issued, "Registrar", "Mid Semester Examination")
        h["academic_year"] = "2026-2027"
        docs[f] = (h, [event("2026-12-14", venue)], {})
    label("DEV-A-23", docs, ["sentence", "conflict_venue", "en"])

    draw("A17.png", ["NOTICE", "Internship Opportunity", "Date: 12/11/2026", "", "Company: Northwind Labs",
                     "Stipend: Rs 25000 per month", "Apply by 28 November 2026 through the portal.", "",
                     "Training and Placement Officer"])
    h = header(date="2026-11-12", issuer="Training and Placement Officer", title="Internship Opportunity")
    label("DEV-A-24", {"A17.png": (h, [{"event": "DEADLINE", "date": "2026-11-28"}],
                                   {"company": "Northwind Labs", "stipend": "25000"})}, ["internship", "en"])


if __name__ == "__main__":
    build()
    print("wrote A13-A17 and DEV-A-21..24 to", OUT)

"""Build Person A's 12 fictional dev samples (+ labels) into data/dev/a/.

    python -m datagen.build_dev_set            # writes data/dev/a/
All people, dates and reference numbers are invented. Every label MUST still be checked by eye
against its file (see docs/perception.md, "Label check"): the generator knows the truth, but a
rendering bug could still make the file differ from its label.
"""
from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

from datagen.make_notice import Row, Spec, _fmt_date, make_notice

COURSES = [("CS201", "Data Structures", "LT-101"), ("CS203", "Database Management Systems", "LT-102"),
           ("MA201", "Probability and Statistics", "CR-204"), ("EC201", "Digital Electronics", "LT-103"),
           ("HS201", "Economics", "Main Hall"), ("CS205", "Operating Systems", "CR-210")]
DAYS = [date(2026, 2, 9), date(2026, 2, 11), date(2026, 2, 13), date(2026, 2, 16), date(2026, 2, 18), date(2026, 2, 20)]


def rows(n=6, **kw):
    return [Row(c, nm, DAYS[i], "10:00", "13:00" if i % 2 == 0 else "12:30", v) for i, (c, nm, v) in enumerate(COURSES[:n])]


def corr_date(ref, old_d, new_d, lang="en", fmt="dmy-", name="doc"):
    c = COURSES[1]
    return dict(target_ref=ref, target_date=date(2026, 1, 5), code=c[0], name=c[1], field="date",
                old=_fmt_date(old_d, fmt), new=_fmt_date(new_d, fmt), old_iso=old_d.isoformat(), new_iso=new_d.isoformat())


def build(out: Path) -> list[Path]:
    base_ref = "SVNIT/EXAM/ODD/101/2025-26"
    specs: list[Spec] = []
    specs.append(Spec("dev_a_01_clean_en_timetable", rows=rows(), tags=["clean", "digital", "en"]))
    specs.append(Spec("dev_a_02_corr_date_en", kind="CORR", ref_no="SVNIT/EXAM/ODD/109/2025-26", issue=date(2026, 1, 20),
                      corr=corr_date(base_ref, DAYS[1], date(2026, 2, 12)), tags=["clean", "digital", "en", "change"]))
    r3 = rows(5)
    r3[2].venue = None
    specs.append(Spec("dev_a_03_missing_venue_en", ref_no="SVNIT/EXAM/ODD/103/2025-26", rows=r3, time_fmt="12h",
                      date_fmt="dmy/", tags=["difficult", "missing-field", "digital", "en"]))
    specs.append(Spec("dev_a_04_scan_en", ref_no="SVNIT/EXAM/ODD/104/2025-26", rows=rows(5), noise="scan", angle=1.2,
                      tags=["noisy", "scan", "en"]))
    specs.append(Spec("dev_a_05_photo_en", ref_no="SVNIT/EXAM/ODD/105/2025-26", rows=rows(5), noise="photo", angle=4,
                      tags=["noisy", "photo", "en"]))
    specs.append(Spec("dev_a_06_hi_timetable", lang="hi", ref_no="SVNIT/EXAM/ODD/106/2025-26", rows=rows(5),
                      native_digits=True, tags=["digital", "hi", "native-digits"]))
    specs.append(Spec("dev_a_07_gu_timetable", lang="gu", ref_no="SVNIT/EXAM/ODD/107/2025-26", rows=rows(5),
                      date_fmt="dMonY", tags=["digital", "gu", "month-name-dates"]))
    hi_corr = corr_date("SVNIT/EXAM/ODD/106/2025-26", DAYS[2], date(2026, 2, 17), "hi")
    specs.append(Spec("dev_a_08_hi_corr_scan", lang="hi", kind="CORR", ref_no="SVNIT/EXAM/ODD/110/2025-26",
                      issue=date(2026, 1, 22), rows=[], corr=hi_corr, noise="scan", angle=1.0, tags=["scan", "hi", "change"]))
    r9 = rows(5)
    r9[1].day = r9[0].day
    r9[1].merge_date = True
    specs.append(Spec("dev_a_09_merged_dates_en", ref_no="SVNIT/EXAM/ODD/108/2025-26", rows=r9,
                      tags=["difficult", "merged-cells", "digital", "en"]))
    r10 = rows(4)
    for r in r10:
        r.day = date(2025, r.day.month, r.day.day)  # real 2025 date; printed year 2024; weekday from 2025
        r.printed_year = 2024
    specs.append(Spec("dev_a_10_year_defect_en", ref_no="SVNIT/EXAM/ODD/090/2024-25", ay="2024-25", issue=date(2025, 1, 6),
                      rows=r10, tags=["difficult", "year-weekday-mismatch", "digital", "en"]))
    specs.append(Spec("dev_a_11_deadline_en", kind="DEADLINE", ref_no="SVNIT/ACAD/ODD/111/2025-26", issue=date(2026, 1, 12),
                      deadline={"old": date(2026, 1, 20), "new": date(2026, 1, 31)}, rows=[], tags=["digital", "en", "deadline"]))
    gu_corr = corr_date("SVNIT/EXAM/ODD/107/2025-26", DAYS[2], date(2026, 2, 19), "gu")
    specs.append(Spec("dev_a_12_gu_corr_photo", lang="gu", kind="CORR", ref_no="SVNIT/EXAM/ODD/112/2025-26", issue=date(2026, 1, 24),
                      rows=[], corr=gu_corr, noise="photo", angle=6, tags=["noisy", "photo", "gu", "change"]))
    return [make_notice(s, out, seed=i) for i, s in enumerate(specs)]


if __name__ == "__main__":
    dest = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("data/dev/a")
    files = build(dest)
    print(f"wrote {len(files)} samples to {dest}")

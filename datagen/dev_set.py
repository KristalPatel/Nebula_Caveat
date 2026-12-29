"""The 12 fictional dev documents of A. Run:  python -m datagen.dev_set data/dev/a
Labels are written together with the files but must be verified by eye (verified_by_human=false)."""
from __future__ import annotations
import json
import sys
from pathlib import Path
from .make_notice_legacy import make

REF_A01 = "SVNIT/Acad/EndSem/214/2026-27"


def R(code, name, date, start, end, venue, **kw):
    return dict(code=code, name=name, date=date, start=start, end=end, venue=venue, **kw)


BT3 = {"programme": "BTECH", "year": 2, "semester": 3, "branches": ["ALL"]}
SPECS = [
    dict(id="A01", case_id="DEV-A-01", group_id="endsem-odd-26", lang="en", format="pdf", variant="clean",
         ref_no=REF_A01, issue_date="2026-10-26", issuer="Dean (Academic)", academic_year="2026-2027",
         title="End Semester Examination Time Table, Odd Semester 2026-27",
         audience_line="B.Tech. II Year (Semester III) - All Branches", audience=BT3,
         intro=["The End Semester Examinations for the above class will be held as per the schedule below. Students must report 15 minutes before the start of each examination."],
         table=dict(columns=["code", "name", "date", "day", "time", "venue"], rows=[
             R("MA201", "Engineering Mathematics III", "2026-11-23", "10:00", "13:00", "LH-101"),
             R("CS201", "Data Structures", "2026-11-25", "10:00", "13:00", "LH-101"),
             R("EC203", "Digital Electronics", "2026-11-27", "10:00", "13:00", "CA-30"),
             R("ME204", "Thermodynamics", "2026-11-30", "14:00", "17:00", "LH-204"),
             R("CE205", "Surveying", "2026-12-02", "10:00", "13:00", "CA-31"),
             R("HS201", "Technical Communication", "2026-12-04", "14:00", "17:00", "LH-101")]),
         body=["Any change in the schedule will be notified separately."], tags=["clean", "digital"]),
    dict(id="A02", case_id="DEV-A-01", group_id="endsem-odd-26", lang="en", format="pdf", variant="clean",
         ref_no="SVNIT/Acad/EndSem/231/2026-27", issue_date="2026-11-02", issuer="Dean (Academic)", academic_year="2026-2027",
         title="Corrigendum: End Semester Examination Time Table, Odd Semester 2026-27",
         audience_line="B.Tech. II Year (Semester III) - All Branches", audience=BT3,
         intro=[f"With reference to the notice No. {REF_A01} dated 26.10.2026, the venue of the examination of CS201 Data Structures to be held on 25.11.2026 stands changed from LH-101 to LH-204. All other details remain unchanged."],
         claims=[dict(kind="CORRECTS", target_ref=REF_A01, target_date="2026-10-26", field="venue",
                      old_value="LH-101", new_value="LH-204", event="CS201")],
         relations=[dict(new="A02.pdf", old="A01.pdf", kind="CORRECTS")], tags=["change_notice", "digital"]),
    dict(id="A03", case_id="DEV-A-03", lang="en", format="pdf", variant="clean",
         ref_no="SVNIT/Acad/Makeup/067/2026-27", issue_date="2026-12-10", issuer="Head, Examination Section", academic_year="2026-2027",
         title="Make-up Examination Schedule, Even Semester 2026-27",
         audience_line="M.Sc. I Year (Semester II) - Mathematics", audience=dict(programme="MSC", year=1, semester=2, branches=["MATH"]),
         intro=["Make-up examinations for eligible students will be conducted on the dates given below."],
         table=dict(columns=["code", "name", "date", "day", "start", "end", "venue"], rows=[
             R("MA502", "Real Analysis", "2026-12-14", "09:30", "12:30", "LH-301"),
             R("MA504", "Linear Algebra", "2026-12-16", "09:30", "12:30", "LH-301"),
             R("MA506", "Numerical Methods", "2026-12-18", "14:00", "17:00", "CA-12")]), tags=["clean", "digital", "separate_times"]),
    dict(id="A04", case_id="DEV-A-04", lang="en", format="pdf", variant="clean",
         ref_no="SVNIT/Acad/Fee/102/2026-27", issue_date="2026-10-28", issuer="Registrar", academic_year="2026-2027",
         title="Submission of Examination Forms, Odd Semester 2026-27",
         audience=dict(programme="BTECH", branches=["ALL"]),
         intro=["All B.Tech. students are informed that the last date for payment of the examination fee and submission of the online examination form is 05.11.2026."],
         deadlines=[dict(date="2026-11-05")], tags=["deadline", "digital"]),
    dict(id="A05", case_id="DEV-A-05", lang="en", format="png", variant="scan", seed=1,
         ref_no="SVNIT/Acad/EndSem/219/2026-27", issue_date="2026-10-27", issuer="Dean (Academic)", academic_year="2026-2027",
         title="End Semester Examination Time Table, Odd Semester 2026-27",
         audience_line="B.Tech. III Year (Semester V) - Computer Engineering",
         audience=dict(programme="BTECH", year=3, semester=5, branches=["CSE"]),
         intro=["The End Semester Examinations will be held as per the schedule below."],
         table=dict(columns=["code", "name", "date", "day", "time", "venue"], rows=[
             R("CS301", "Operating Systems", "2026-11-24", "10:00", "13:00", "LH-202"),
             R("CS303", "Computer Networks", "2026-11-26", "10:00", "13:00", "LH-202"),
             R("CS305", "Database Systems", "2026-11-28", "14:00", "17:00", "CA-30"),
             R("CS307", "Theory of Computation", "2026-12-01", "10:00", "13:00", "LH-203")]), tags=["scan"]),
    dict(id="A06", case_id="DEV-A-06", lang="en", format="jpg", variant="photo", seed=2,
         ref_no="SVNIT/MBA/Exam/041/2026-27", issue_date="2026-10-30", issuer="Chairperson, MBA Programme", academic_year="2026-2027",
         title="End Semester Examination Schedule",
         audience_line="MBA I Year (Semester I)", audience=dict(programme="MBA", year=1, semester=1, branches=["ALL"]),
         intro=["Examinations for MBA Semester I will be held as follows."],
         table=dict(columns=["code", "name", "date", "day", "time", "venue"], rows=[
             R("MS114", "Principles of Management", "2026-11-23", "11:15", "12:45", "CA-30"),
             R("MS116", "Managerial Economics", "2026-11-25", "11:15", "12:45", "CA-30"),
             R("MS118", "Financial Accounting", "2026-11-27", "11:15", "12:45", "CA-31")]), tags=["photo"]),
    dict(id="A07", case_id="DEV-A-07", lang="en", format="png", variant="lowcontrast", seed=3,
         ref_no="SVNIT/Acad/EndSem/224/2026-27", issue_date="2026-10-28", issuer="Dean (Academic)", academic_year="2026-2027",
         title="End Semester Examination Time Table, Odd Semester 2026-27",
         audience_line="B.Tech. IV Year (Semester VII)", audience=dict(programme="BTECH", year=4, semester=7, branches=["ALL"]),
         intro=["Two papers share a date and are held in different time slots."],
         table=dict(columns=["code", "name", "date", "day", "time", "venue"], merge_dates=True, rows=[
             R("EC401", "VLSI Design", "2026-11-24", "10:00", "13:00", "LH-301"),
             R("ME403", "Machine Design", "2026-11-24", "14:00", "17:00", "LH-302"),
             R("CE405", "Structural Analysis", "2026-11-26", "10:00", "13:00", "CA-12"),
             R("CH407", "Process Control", "2026-11-26", "14:00", "17:00", "CA-13")]), tags=["low_contrast", "merged_cells"]),
    dict(id="A08", case_id="DEV-A-08", lang="en", format="pdf", variant="clean",
         ref_no="SVNIT/Acad/EndSem/226/2026-27", issue_date="2026-10-29", issuer="Dean (Academic)", academic_year="2026-2027",
         title="End Semester Examination Time Table, Odd Semester 2026-27",
         audience_line="B.Tech. I Year (Semester I)", audience=dict(programme="BTECH", year=1, semester=1, branches=["ALL"]),
         intro=["The year printed for the second paper is a typing error in the notice itself and is kept as printed."],
         table=dict(columns=["code", "name", "date", "day", "time", "venue"], rows=[
             R("MA101", "Engineering Mathematics I", "2026-11-23", "10:00", "13:00", "LH-101"),
             R("PH102", "Engineering Physics", "2025-11-25", "10:00", "13:00", "LH-101", wd="WED"),
             R("CH103", "Engineering Chemistry", "2026-11-27", "10:00", "13:00", "LH-102")]), tags=["weekday_year_error", "digital"]),
    dict(id="A09", case_id="DEV-A-09", lang="hi", format="png", variant="scan", seed=4, native_digits=True,
         ref_no="SVNIT/Acad/EndSem/233/2026-27", issue_date="2026-11-03", issuer="Dean (Academic)", academic_year="2026-2027",
         title="सेमेस्टर परीक्षा समय-सारणी 2026-27", audience_line="B.Tech. II Year (Semester III)",
         audience=BT3,
         intro=["सभी छात्रों को सूचित किया जाता है कि सेमेस्टर परीक्षाएँ निम्नलिखित समय-सारणी के अनुसार आयोजित की जाएँगी।"],
         table=dict(columns=["code", "name", "date", "day", "time", "venue"], rows=[
             R("MA201", "गणित III", "2026-11-23", "10:00", "13:00", "LH-101"),
             R("CS201", "डेटा संरचना", "2026-11-25", "10:00", "13:00", "LH-101"),
             R("EC203", "डिजिटल इलेक्ट्रॉनिक्स", "2026-11-27", "10:00", "13:00", "CA-30")]), tags=["scan", "devanagari_digits"]),
    dict(id="A10", case_id="DEV-A-10", lang="hi", format="png", variant="scan", seed=5, native_digits=True,
         ref_no="SVNIT/Acad/EndSem/240/2026-27", issue_date="2026-11-09", issuer="Dean (Academic)", academic_year="2026-2027",
         title="परीक्षा स्थगन संबंधी सूचना", audience_line="B.Tech. II Year (Semester III)", audience=BT3,
         intro=[f"संदर्भ क्रमांक {REF_A01} दिनांक २६.१०.२०२६ के अनुसार CS201 की परीक्षा, जो २५.११.२०२६ को निर्धारित थी, अब २७.११.२०२६ को आयोजित की जाएगी।"],
         claims=[dict(kind="SUPERSEDES", target_ref=REF_A01, target_date="2026-10-26", field="date",
                      old_value="2026-11-25", new_value="2026-11-27", event="CS201")],
         relations=[dict(new="A10.png", old="A01.pdf", kind="SUPERSEDES")], tags=["change_notice", "scan"]),
    dict(id="A11", case_id="DEV-A-11", lang="gu", format="png", variant="scan", seed=6, native_digits=True,
         ref_no="SVNIT/Acad/EndSem/236/2026-27", issue_date="2026-11-04", issuer="Dean (Academic)", academic_year="2026-2027",
         title="સેમેસ્ટર પરીક્ષાનું સમયપત્રક 2026-27", audience_line="B.Tech. II Year (Semester III)", audience=BT3,
         intro=["બધા વિદ્યાર્થીઓને જાણ કરવામાં આવે છે કે સેમેસ્ટર પરીક્ષાઓ નીચે મુજબના સમયપત્રક પ્રમાણે લેવામાં આવશે."],
         table=dict(columns=["code", "name", "date", "day", "time", "venue"], rows=[
             R("MA201", "ગણિત III", "2026-11-23", "10:00", "13:00", "LH-101"),
             R("CS201", "ડેટા સ્ટ્રક્ચર", "2026-11-25", "10:00", "13:00", "LH-101"),
             R("EC203", "ડિજિટલ ઇલેક્ટ્રોનિક્સ", "2026-11-27", "10:00", "13:00", "CA-30")]), tags=["scan", "gujarati_digits"]),
    dict(id="A12", case_id="DEV-A-12", lang="gu", format="jpg", variant="photo", seed=7, native_digits=True,
         ref_no="SVNIT/Acad/Fee/118/2026-27", issue_date="2026-11-04", issuer="Registrar", academic_year="2026-2027",
         title="પરીક્ષા ફી ભરવાની તારીખમાં વધારો", audience=dict(programme="BTECH", branches=["ALL"]),
         intro=["સંદર્ભ ક્રમાંક SVNIT/Acad/Fee/102/2026-27 દિનાંક ૨૮.૧૦.૨૦૨૬ મુજબ પરીક્ષા ફી ભરવાની છેલ્લી તારીખ ૦૫.૧૧.૨૦૨૬ થી લંબાવીને ૧૨.૧૧.૨૦૨૬ કરવામાં આવી છે."],
         deadlines=[dict(date="2026-11-12")],
         claims=[dict(kind="EXTENDS", target_ref="SVNIT/Acad/Fee/102/2026-27", target_date="2026-10-28", field="date",
                      old_value="2026-11-05", new_value="2026-11-12", event=None)],
         relations=[dict(new="A12.jpg", old="A04.pdf", kind="EXTENDS")], tags=["change_notice", "photo"]),
]


def build(outdir="data/dev/a"):
    out = Path(outdir)
    labels = {}
    for s in SPECS:
        lab = make(s, out)
        labels.setdefault(s["case_id"], lab)
        if s["case_id"] in labels and labels[s["case_id"]] is not lab:   # second doc in the same case
            c = labels[s["case_id"]]
            c["documents"] += lab["documents"]
            c["fields"].update({lab["documents"][0]: lab["fields"][lab["documents"][0]]})
            c.setdefault("per_doc", {})
        labels[s["case_id"]].setdefault("per_doc", {})[lab["documents"][0]] = {
            "header": lab["header"], "audience": lab["audience"], "claims": lab["claims"], "tags": lab["tags"]}
    for cid, lab in labels.items():
        (out / f"{cid}.json").write_text(json.dumps(lab, ensure_ascii=False, indent=2), encoding="utf-8")
    return labels


if __name__ == "__main__":
    labs = build(sys.argv[1] if len(sys.argv) > 1 else "data/dev/a")
    print(f"wrote {sum(len(l['documents']) for l in labs.values())} documents, {len(labs)} label files")

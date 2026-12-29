"""Fresh random fictional notice for the Week 1 review ('run the pipeline on an unseen sample').
    python -m datagen.unseen 101 /tmp/unseen          # seed, output folder  -> file + label
The seed fixes everything, so the review can be reproduced."""
from __future__ import annotations
import datetime as dt
import json
import random
import sys
from pathlib import Path
from .make_notice_legacy import make

COURSES = [("MA", "Engineering Mathematics"), ("PH", "Engineering Physics"), ("CS", "Algorithms"), ("EC", "Signals and Systems"),
           ("ME", "Fluid Mechanics"), ("CE", "Structural Design"), ("CH", "Reaction Engineering"), ("HS", "Professional Ethics"),
           ("EE", "Power Systems"), ("MS", "Marketing Management")]
VENUES = ["LH-101", "LH-102", "LH-204", "LH-301", "CA-12", "CA-30", "CA-31", "SH-5"]
VARIANTS = [("pdf", "clean"), ("png", "scan"), ("png", "rotated"), ("png", "lowcontrast"), ("jpg", "photo")]


def make_unseen(seed: int, outdir: str, variant=None):
    rnd = random.Random(seed)
    fmt, var = variant or rnd.choice(VARIANTS)
    n = rnd.randint(3, 6)
    day = dt.date(2026, 11, rnd.randint(16, 24))
    rows = []
    for k, (pre, nm) in enumerate(rnd.sample(COURSES, n)):
        while day.weekday() == 6:
            day += dt.timedelta(days=1)
        s = rnd.choice(["09:30", "10:00", "14:00"])
        h, m = map(int, s.split(":"))
        rows.append(dict(code=f"{pre}{rnd.randint(1, 4)}{rnd.randint(0, 9)}{rnd.randint(1, 9)}", name=nm, date=day.isoformat(),
                         start=s, end=f"{h + 3:02d}:{m:02d}", venue=rnd.choice(VENUES)))
        day += dt.timedelta(days=rnd.choice([1, 2, 2, 3]))
    prog = rnd.choice([("BTECH", "B.Tech.", rnd.randint(1, 4)), ("MSC", "M.Sc.", rnd.randint(1, 2)), ("MBA", "MBA", rnd.randint(1, 2))])
    spec = dict(id=f"U{seed}", case_id=f"UNSEEN-{seed}", lang="en", format=fmt, variant=var, seed=seed,
                ref_no=f"SVNIT/Acad/EndSem/{rnd.randint(100, 399)}/2026-27", issue_date=f"2026-10-{rnd.randint(10, 30)}",
                issuer=rnd.choice(["Dean (Academic)", "Registrar", "Head, Examination Section"]), academic_year="2026-2027",
                title=rnd.choice(["End Semester Examination Time Table, Odd Semester 2026-27", "Examination Schedule, Odd Semester 2026-27"]),
                audience_line=f"{prog[1]} {'I' * prog[2] if prog[2] < 4 else 'IV'} Year", audience=dict(programme=prog[0], year=prog[2], branches=[]),
                intro=["The examinations will be held as per the schedule below."],
                table=dict(columns=["code", "name", "date", "day", "time", "venue"], rows=rows), tags=["unseen", var])
    lab = make(spec, outdir)
    lab["per_doc"] = {lab["documents"][0]: {"header": lab["header"], "audience": lab["audience"], "claims": [], "tags": lab["tags"]}}
    Path(outdir, f"{spec['case_id']}.json").write_text(json.dumps(lab, ensure_ascii=False, indent=2), encoding="utf-8")
    return lab


if __name__ == "__main__":
    lab = make_unseen(int(sys.argv[1]), sys.argv[2] if len(sys.argv) > 2 else "unseen")
    print("wrote", lab["documents"], "variant:", lab["tags"])

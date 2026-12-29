"""A-side quick check (NOT the official bench): field accuracy with and without preprocessing.

    python -m bench.quick_eval data/dev/a            # both runs, per-document table
    python -m bench.quick_eval data/dev/a --steps deskew,clahe   # try a different step set

Rules: same labelled files and same comparison rules for both runs. A missing or wrong
field counts as an error; failures are never skipped silently.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from perception.pipeline import process


def _val(x):
    return None if x is None else (x.value if hasattr(x, "value") else x)


def compare(label: dict, res) -> tuple[int, int, list[str]]:
    """Return (correct, total, error messages) for one document."""
    ok = tot = 0
    errs: list[str] = []

    def chk(name, expected, got):
        nonlocal ok, tot
        tot += 1
        if (expected or None) == (got or None):
            ok += 1
        else:
            errs.append(f"{name}: expected {expected!r}, got {got!r}")

    if label.get("expect_unsupported"):
        chk_ok = not res.supported
        return (1 if chk_ok else 0), 1, ([] if chk_ok else ["expected 'unsupported' but the document was accepted"])
    h = label["header"]
    if not res.supported:
        n = 3 + 5 * len(label["events"]) + 5 * len(label.get("claims", []))
        return 0, n, [f"unsupported: {res.unsupported_reason}"]
    chk("ref_no", h["ref_no"], res.ref_no.value)
    chk("issue_date", h["issue_date"], res.issue_date.value)
    chk("academic_year", h["academic_year"], res.academic_year.value)
    by_code = {e.course_code.value: e for e in res.events if e.course_code.value}
    plain = [e for e in res.events if not e.course_code.value]
    for i, le in enumerate(label["events"]):
        ev = by_code.get(le["course_code"]) if le["course_code"] else next((e for e in plain if e.date.value == le["date"]), None)
        tag = le["course_code"] or f"deadline-{le['date']}"
        for f in ("course_code", "date", "start", "end", "venue"):
            got = None
            if ev is not None:
                got = _val(getattr(ev, f))
            chk(f"{tag}.{f}", le[f], got)
        for f in (le.get("audience") or {}):
            chk(f"{tag}.aud.{f}", le["audience"][f], getattr(ev.audience, f) if ev else None)
    used = set()
    for lc in label.get("claims", []):
        cand = next((c for j, c in enumerate(res.claims) if j not in used and c.kind == lc["kind"] and c.field == lc["field"]), None)
        if cand is None:
            cand = next((c for j, c in enumerate(res.claims) if j not in used and c.kind == lc["kind"]), None)
        if cand is not None:
            used.add(res.claims.index(cand))
        for f in ("kind", "field", "old_value", "new_value", "target_ref"):
            chk(f"claim.{f}", lc[f], getattr(cand, f) if cand else None)
    return ok, tot, errs


def run(folder: Path, pre: bool, steps=None, verbose=False, files: Path | None = None):
    rows = []
    for lp in sorted(folder.glob("*.label.json")):
        label = json.loads(lp.read_text(encoding="utf-8"))
        res = process((files or folder) / label["file"], preprocess=pre, steps=steps)
        ok, tot, errs = compare(label, res)
        rows.append((label["file"], ok, tot, errs, res.engine, res.seconds))
        if verbose and errs:
            for e in errs:
                print("   ", label["file"], e)
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("--steps", default=None, help="comma list, e.g. deskew,denoise,clahe,upscale")
    ap.add_argument("-v", "--verbose", action="store_true")
    ap.add_argument("--files", default=None, help="folder holding the document files when it differs from the labels folder (e.g. data/raw)")
    a = ap.parse_args()
    steps = tuple(a.steps.split(",")) if a.steps else None
    folder = Path(a.folder)
    files = Path(a.files) if a.files else None
    off = run(folder, False, steps, a.verbose, files)
    on = run(folder, True, steps, a.verbose, files)
    print(f"{'file':38} {'engine':9} {'off':>9} {'on':>9}")
    for (f, o1, t1, _, eng, _), (_, o2, t2, *_r) in zip(off, on):
        print(f"{f:38} {eng:9} {o1:>4}/{t1:<4} {o2:>4}/{t2:<4}")
    s1, t1 = sum(r[1] for r in off), sum(r[2] for r in off)
    s2, t2 = sum(r[1] for r in on), sum(r[2] for r in on)
    print(f"\nOVERALL  preprocessing OFF: {s1}/{t1} = {100 * s1 / t1:.1f}%   ON: {s2}/{t2} = {100 * s2 / t2:.1f}%")


if __name__ == "__main__":
    main()

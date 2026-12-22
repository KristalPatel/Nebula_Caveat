"""A's stand-in evaluator for Week 1 (B owns the official bench/evaluate.py). Same labelled files, same comparison
rules for both arms. Missing or wrong fields count as errors; nothing is skipped silently.

    python -m bench.quick_eval_a data/dev/a            # both arms, writes bench/results/week1_a.{json,md}
"""
from __future__ import annotations
import json
import sys
import time
from pathlib import Path
from rapidfuzz import fuzz
from perception.pipeline import process
from perception.baseline import baseline_extract

EVENT_FIELDS = ["course_code", "date", "weekday_printed", "start", "end", "venue"]
HEADER_FIELDS = ["ref_no", "issue_date", "issuer", "academic_year", "title"]


def _val(x):
    return x.value if x is not None else None


def _same(field: str, exp, got) -> bool:
    if exp is None:
        return True
    if got is None:
        return False
    if field in ("issuer", "title"):
        return fuzz.ratio(str(exp).lower(), str(got).lower()) >= 85 or str(exp).lower() in str(got).lower()
    return str(exp).strip().lower() == str(got).strip().lower()


def score_doc(res, label: dict, fname: str) -> dict:
    rows = []          # (group, item, field, expected, got, ok)
    per = label.get("per_doc", {}).get(fname, {})
    hdr = per.get("header", {})
    for f in HEADER_FIELDS:
        got = _val(getattr(res, f))
        rows.append(("header", f, f, hdr.get(f), got, _same(f, hdr.get(f), got)))
    preds = list(res.events)
    for exp in label["fields"].get(fname, []):
        if exp.get("activity") == "DEADLINE":
            cand = [e for e in preds if e.activity == "DEADLINE"]
            key = exp["event"]
            for f in ("date",):
                e = next((c for c in cand if c.date.value == exp["date"]), cand[0] if cand else None)
                got = _val(e.date) if e else None
                rows.append(("event", key, f, exp[f], got, _same(f, exp[f], got)))
            if cand:
                preds = [p for p in preds if p is not (next((c for c in cand if c.date.value == exp["date"]), cand[0]))]
            continue
        e = next((p for p in preds if p.course_code.value == exp["course_code"]), None)
        if e is None:      # fall back to row position by date so one wrong code is not a cascade of 'missing'
            e = next((p for p in preds if p.date.value == exp.get("date") and p.course_code.value is None), None)
        for f in EVENT_FIELDS:
            got = _val(getattr(e, f)) if e else None
            if f == "weekday_printed":
                pass
            rows.append(("event", exp["event"], f, exp.get(f), got, _same(f, exp.get(f), got)))
        if e:
            preds = [p for p in preds if p is not e]
    for i, ec in enumerate(per.get("claims", [])):
        cand = next((c for c in res.claims if c.kind == ec["kind"]), None)
        for f, got_f in (("kind", lambda c: c.kind), ("target_ref", lambda c: c.target_ref),
                         ("field", lambda c: c.field), ("old_value", lambda c: c.old_value),
                         ("new_value", lambda c: c.new_value), ("event", lambda c: (c.event_id or "").replace("course:", "") or None)):
            exp = ec.get(f)
            got = got_f(cand) if cand else None
            rows.append(("claim", f"claim{i + 1}", f, exp, got, _same(f, exp, got)))
    extra_events = len([p for p in preds])
    extra_claims = max(0, len(res.claims) - len(per.get("claims", [])))
    return {"rows": rows, "extra_events": extra_events, "extra_claims": extra_claims}


def run(dev_dir: str, preprocess):
    out = {}
    for lf in sorted(Path(dev_dir).glob("DEV-*.json")):
        label = json.loads(lf.read_text(encoding="utf-8"))
        for fname in label["documents"]:
            t = time.time()
            res = baseline_extract(Path(dev_dir) / fname) if preprocess == "b0" else process(Path(dev_dir) / fname, preprocess=preprocess)
            s = score_doc(res, label, fname)
            s.update(seconds=round(time.time() - t, 1), supported=res.supported, engine=res.engine,
                     lang=res.language, tags=label.get("per_doc", {}).get(fname, {}).get("tags", []))
            out[fname] = s
    return out


def summarize(out: dict, groups=("header", "event", "claim")) -> dict:
    tot = {g: [0, 0] for g in groups}
    for s in out.values():
        for g, _, _, exp, _, ok in s["rows"]:
            if exp is None:
                continue
            tot[g][1] += 1
            tot[g][0] += int(ok)
    allc = sum(v[0] for v in tot.values())
    alln = sum(v[1] for v in tot.values())
    return {"by_group": tot, "correct": allc, "total": alln, "accuracy": round(allc / alln, 4) if alln else 0.0}


def main(dev_dir="data/dev/a"):
    res = {}
    for name, pre in (("baseline_b0", "b0"), ("without_preprocessing", False), ("with_preprocessing", True)):
        res[name] = run(dev_dir, pre)
    summ = {k: summarize(v) for k, v in res.items()}
    Path("bench/results").mkdir(parents=True, exist_ok=True)
    Path("bench/results/week1_a.json").write_text(json.dumps({"summary": summ, "docs": {
        k: {d: {"correct": sum(int(r[5]) for r in s["rows"] if r[3] is not None), "expected": sum(1 for r in s["rows"] if r[3] is not None),
                "extra_events": s["extra_events"], "extra_claims": s["extra_claims"], "seconds": s["seconds"],
                "supported": s["supported"], "tags": s["tags"],
                "wrong": [[r[0], r[1], r[2], r[3], r[4]] for r in s["rows"] if r[3] is not None and not r[5]]}
            for d, s in v.items()} for k, v in res.items()}}, ensure_ascii=False, indent=1), encoding="utf-8")
    lines = ["# Week 1 accuracy (A's dev set, field level)", "",
             f"Same {len(res['with_preprocessing'])} labelled documents and the same comparison rules for both arms. Missing or wrong values count as errors.", "",
             "| Arm | Header | Events | Claims | Overall |", "|---|---|---|---|---|"]
    for k, s in summ.items():
        g = s["by_group"]
        f = lambda t: f"{t[0]}/{t[1]}"  # noqa: E731
        lines.append(f"| {k.replace('_', ' ')} | {f(g['header'])} | {f(g['event'])} | {f(g['claim'])} | **{s['correct']}/{s['total']} = {s['accuracy']:.1%}** |")
    lines += ["", "## Per document (correct / expected)", "", "| Document | Tags | B0 baseline | without | with |", "|---|---|---|---|---|"]
    for d in res["with_preprocessing"]:
        a, b, z = res["without_preprocessing"][d], res["with_preprocessing"][d], res["baseline_b0"][d]
        cz = sum(int(r[5]) for r in z["rows"] if r[3] is not None)
        ca = sum(int(r[5]) for r in a["rows"] if r[3] is not None)
        cb = sum(int(r[5]) for r in b["rows"] if r[3] is not None)
        n = sum(1 for r in b["rows"] if r[3] is not None)
        lines.append(f"| {d} | {', '.join(b['tags'])} | {cz}/{n} | {ca}/{n} | {cb}/{n} |")
    lines += ["", "## Remaining errors with preprocessing (expected -> got)", ""]
    for d, s in res["with_preprocessing"].items():
        for g, item, f, exp, got, ok in s["rows"]:
            if exp is not None and not ok:
                lines.append(f"- {d} {g} {item} {f}: `{exp}` -> `{got}`")
    Path("bench/results/week1_a.md").write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "data/dev/a")

"""Official evaluator (B). Same labelled files and same comparison rules for every arm.

    python -m bench.evaluate data/dev/a data/dev/b                    # all three arms, writes bench/results/p2_b.{json,md}
    python -m bench.evaluate data/dev/a data/dev/b --require 24       # exit 3 unless 24 labelled documents were scored
    python -m bench.evaluate data/dev/a --arms with_preprocessing --out /tmp/r --cold

Arms: baseline_b0 (A's regex baseline + "latest issue date wins"), without_preprocessing, with_preprocessing
(the full CAVEAT pipeline with image cleaning off / on). bench/quick_eval_a.py is A's stand-in and is not touched.
Missing and wrong values both count as errors; label values of None are not scored (see bench/metrics.py)."""
from __future__ import annotations

import argparse
import hashlib
import json
import statistics
import sys
import time
from pathlib import Path

from bench import metrics as M
from perception.baseline import baseline_extract
from perception.fields import detect_activity
from perception.pipeline import process
from trust.assess import assess_with_context
from trust.baseline import baseline_decision, baseline_resolve
from trust.ledger import CANCELLED, CANCELLED_MARK, CONFIRMED, build_ledger
from trust.matcher import norm_code

ARMS = ("baseline_b0", "without_preprocessing", "with_preprocessing")
FIELDS = ("date", "start", "end", "venue")
VALUE_KINDS = {"CORRECTS", "SUPERSEDES", "EXTENDS"}
EXPECTED_SAMPLES = 24


# ---------------------------------------------------------------------------------------------- labels
def load_entries(dirs):
    """-> (entries [(label, dir, fname)], notes). Labels whose document file is absent are listed, not hidden."""
    entries, notes = [], {"missing_files": [], "unverified_labels": [], "no_provenance": [], "per_dir": {}, "label_files": []}
    seen = set()
    for d in dirs:
        count = 0
        for lf in sorted(Path(d).glob("DEV-*.json")):
            raw = lf.read_bytes()
            notes["label_files"].append({"file": str(lf), "sha256": hashlib.sha256(raw).hexdigest()[:16]})
            label = json.loads(raw.decode("utf-8"))
            if not label.get("verified_by_human"):
                notes["unverified_labels"].append(lf.name)
            if label.get("author") == "B" and not label.get("provenance", {}).get("labelled_by"):
                notes["no_provenance"].append(lf.name)
            for fname in label.get("documents", []):
                if not (Path(d) / fname).is_file():
                    notes["missing_files"].append(f"{d}/{fname}")
                elif fname in seen:
                    notes["missing_files"].append(f"{d}/{fname} (duplicate file name, skipped)")
                else:
                    seen.add(fname)
                    entries.append((label, d, fname))
                    count += 1
        notes["per_dir"][str(d)] = count
    return entries, notes


# ---------------------------------------------------------------------------------------------- running
def run_extraction(arm, entries, cold):
    out = {}
    for label, d, fname in entries:
        path = Path(d) / fname
        t = time.time()
        if arm == "baseline_b0":
            res = baseline_extract(path)
        else:
            res = process(path, preprocess=(arm == "with_preprocessing"), use_cache=not cold)
        out[fname] = (res, time.time() - t, label)
    return out


def _pct(values, q):
    if not values:
        return None
    v = sorted(values)
    return round(v[min(len(v) - 1, int(round(q * (len(v) - 1))))], 3)


def runtime(raw):
    per_doc = [s for _, s, _ in raw.values()]
    per_page = [s / max(1.0, float(r.quality.get("pages", 1.0))) for r, s, _ in raw.values()]
    return {"documents": len(per_doc), "seconds_per_document": {"median": _pct(per_doc, .5), "p95": _pct(per_doc, .95)},
            "seconds_per_page": {"median": _pct(per_page, .5), "p95": _pct(per_page, .95)},
            "total_seconds": round(sum(per_doc), 2)}


# ---------------------------------------------------------------------------------------------- truth over time
def gold_final(pool):
    """(course, field) -> [value, anchor (doc, event index), claim ids]. A course held in several labelled notices is
    scored only if those notices label identical values (for example one timetable in three languages); claims are
    applied only along a labelled (or reference-derived) relation, and anchor the field to the notice they change."""
    base = {}
    for d in pool.values():
        for i, (exp, _) in enumerate(d.event_pairs):
            code = norm_code(exp.get("course_code"))
            if code:
                base.setdefault(code, []).append((d.fname, i, exp))
    final = {}
    for code, where in base.items():
        for f in FIELDS:
            values = {str(e.get(f)).lower() for _, _, e in where if e.get(f) is not None}
            if len(values) == 1:
                fname, i, exp = where[0]
                final[(code, f)] = [exp[f], (fname, i), []]
    for d in pool.values():
        for cexp, cpred in d.claim_pairs:
            rel, code = M.find_relation(pool, d, cexp), norm_code(cexp.get("event"))
            if not rel or not code or code not in base:
                continue
            anchor = next(((fn, i) for fn, i, _ in base[code] if fn == rel["old"]), None)
            if anchor is None:
                continue
            for f in FIELDS:
                key = (code, f)
                if key not in final:
                    continue
                if cexp.get("kind") == "CANCELS":
                    final[key][0] = CANCELLED_MARK
                elif cexp.get("kind") in VALUE_KINDS and cexp.get("field") == f and cexp.get("new_value"):
                    final[key][0] = cexp["new_value"]
                else:
                    continue
                final[key][1] = anchor
                final[key][2].append(cpred.claim_id if cpred else None)
    return final


def final_state(pool):
    results = [d.result for d in pool.values()]
    gold = gold_final(pool)
    records = baseline_resolve(results)
    ledger = build_ledger(results, [])
    unresolved = set(ledger.ambiguous_claims) | set(ledger.orphan_claims)
    base, cav = {"correct": 0, "wrong": 0, "missing": 0}, {"correct": 0, "wrong_confirmed": 0, "abstained": 0, "missing": 0}
    rows = []
    for (code, f), (value, (fname, i), claim_ids) in sorted(gold.items()):
        pred = pool[fname].event_pairs[i][1]
        rec = next((r for r in records.values() if r.course_code == code), None)
        bval = None if rec is None else (CANCELLED_MARK if rec.cancelled else rec.values.get(f))
        bo = "missing" if bval is None else "correct" if M.values_equal(f, value, bval) else "wrong"
        base[bo] += 1
        sid = ledger.event_subject.get(pred.event_id) if pred else None
        if sid is None:
            co = "missing"
        else:
            subj, res = ledger.subjects[sid], ledger.subjects[sid].fields[f]
            if subj.identity_conflict or res.state not in (CONFIRMED, CANCELLED) or any(c in unresolved for c in claim_ids if c):
                co = "abstained"
            else:
                got = CANCELLED_MARK if res.state == CANCELLED else res.value
                co = "correct" if M.values_equal(f, value, got) else "wrong_confirmed"
        cav[co] += 1
        rows.append({"course": code, "field": f, "expected": value, "latest_wins": bo, "caveat": co})
    return {"fields": len(gold), "latest_wins": base, "caveat_ledger": cav, "rows": rows}


def decisions(pool, arm):
    results = {n: d.result for n, d in pool.items()}
    out = {"documents": len(pool), "auto_accept": 0, "review": 0, "reject": 0, "wrong_auto_accept": 0, "wrong_accept_docs": []}
    for n, d in pool.items():
        if arm == "baseline_b0":
            dec = baseline_decision(d.result)
        else:
            dec = assess_with_context(d.result, [r for k, r in results.items() if k != n], []).decision
        out[dec.lower()] += 1
        if dec == "AUTO_ACCEPT" and (d.score.wrong_critical() or d.score.supported_ok is False):
            out["wrong_auto_accept"] += 1
            out["wrong_accept_docs"].append(n)
    out["coverage"] = round(out["auto_accept"] / len(pool), 4) if pool else None
    out["wrong_auto_accept_rate"] = round(out["wrong_auto_accept"] / out["auto_accept"], 4) if out["auto_accept"] else None
    return out


# ---------------------------------------------------------------------------------------------- driver
def evaluate(dirs, arms=ARMS, cold=False):
    entries, notes = load_entries(dirs)
    report = {"meta": {"documents_scored": len(entries), "expected_samples": EXPECTED_SAMPLES, "cache": not cold,
                       "arms": list(arms), **notes}, "arms": {}, "docs": {}}
    for arm in arms:
        raw = run_extraction(arm, entries, cold)
        pool = {f: M.build_doc_eval(r, label, f, detect_activity) for f, (r, _, label) in raw.items()}
        scores = [d.score for d in pool.values()]
        em = M.event_matching(pool)
        report["arms"][arm] = {
            "fields": M.summarize_rows(scores), "per_field": M.per_field_accuracy(scores),
            "unsupported_handling": {"wrong": [f for f, d in pool.items() if d.score.supported_ok is False]},
            "event_matching": em, "claim_matching": M.claim_matching(pool),
            "decisions": decisions(pool, arm), "final_state": final_state(pool), "runtime": runtime(raw)}
        report["docs"][arm] = {f: {"correct": sum(r.outcome == "correct" for r in d.score.scored()),
                                   "expected": len(d.score.scored()), "seconds": round(raw[f][1], 2),
                                   "wrong": [[r.group, r.item, r.field, r.expected, r.got, r.outcome]
                                             for r in d.score.scored() if r.outcome != "correct"]}
                               for f, d in pool.items()}
    return report


def _f(t):
    return f"{t['correct']}/{t['total']}" if t["total"] else "n/a"


def _pct_s(x):
    return "n/a" if x is None else f"{x:.1%}"


def render(report) -> str:
    m, a = report["meta"], report["arms"]
    L = ["# P2 evaluation (B)", "",
         f"Documents scored: **{m['documents_scored']}** of {m['expected_samples']} expected. Per folder: "
         + ", ".join(f"`{k}` {v}" for k, v in m["per_dir"].items()) + f". OCR cache: {'on' if m['cache'] else 'off (cold)'}.", ""]
    if m["documents_scored"] < m["expected_samples"]:
        L += [f"> **Incomplete dev set:** {m['expected_samples'] - m['documents_scored']} labelled documents are missing. Numbers below are not the final P2 result.", ""]
    for key, title in (("missing_files", "Label entries whose document file is missing"),
                       ("unverified_labels", "Labels not yet marked verified_by_human"),
                       ("no_provenance", "B labels without provenance")):
        if m[key]:
            L.append(f"- {title}: " + ", ".join(m[key]))
    L += ["", "## Field-level exact match (missing and incorrect counted separately)", "",
          "| Arm | Header | Events | Claims | Overall | Missing | Incorrect | Extra events | Extra claims |", "|---|---|---|---|---|---|---|---|---|"]
    for k, v in a.items():
        f = v["fields"]
        L.append(f"| {k} | {_f(f['header'])} | {_f(f['event'])} | {_f(f['claim'])} | **{_f(f['all'])} = {_pct_s(f['all']['accuracy'])}** | "
                 f"{f['all']['missing']} | {f['all']['incorrect']} | {f['extra_events']} | {f['extra_claims']} |")
    L += ["", "## Matching (B's matcher on extracted data)", "", "| Arm | Event pairs: correct / abstained / wrong / not extracted | Claims anchored: correct / abstained / wrong / not extracted |", "|---|---|---|"]
    for k, v in a.items():
        e, c = v["event_matching"], v["claim_matching"]
        L.append(f"| {k} | {e['correct']} / {e['abstained']} / {e['wrong']} / {e['not_extracted']} of {e['pairs']} | {c['correct']} / {c['abstained']} / {c['wrong']} / {c['not_extracted']} of {c['claims']} |")
    L += ["", "## Baseline versus CAVEAT: final value of each labelled field", "",
          "Baseline = B0 extraction + latest issue date wins. CAVEAT = full extraction + ledger (no certificates yet: a change claim only contests).", "",
          "| Arm | Fields | Latest-wins: correct / wrong / missing | CAVEAT ledger: correct / **wrong confirmed** / abstained / missing |", "|---|---|---|---|"]
    for k, v in a.items():
        s, b, c = v["final_state"], v["final_state"]["latest_wins"], v["final_state"]["caveat_ledger"]
        cav = "n/a (baseline arm)" if k == "baseline_b0" else f"{c['correct']} / **{c['wrong_confirmed']}** / {c['abstained']} / {c['missing']}"
        L.append(f"| {k} | {s['fields']} | {b['correct']} / {b['wrong']} / {b['missing']} | {cav} |")
    L += ["", "## Decisions", "", "| Arm | Accept | Review | Reject | Coverage | Wrong auto-accepts |", "|---|---|---|---|---|---|"]
    for k, v in a.items():
        d = v["decisions"]
        L.append(f"| {k} | {d['auto_accept']} | {d['review']} | {d['reject']} | {_pct_s(d['coverage'])} | {d['wrong_auto_accept']} of {d['auto_accept']} |")
    L += ["", "Report small numbers as \"0 of n\", never \"100% accurate\".", "", "## Runtime", "",
          "| Arm | Docs | s/doc median | s/doc p95 | s/page median | s/page p95 |", "|---|---|---|---|---|---|"]
    for k, v in a.items():
        r = v["runtime"]
        L.append(f"| {k} | {r['documents']} | {r['seconds_per_document']['median']} | {r['seconds_per_document']['p95']} | "
                 f"{r['seconds_per_page']['median']} | {r['seconds_per_page']['p95']} |")
    L += ["", "## Remaining errors per arm (group, item, field: expected -> got)", ""]
    for k, docs in report["docs"].items():
        L.append(f"### {k}")
        for fname, d in docs.items():
            for g, item, f, exp, got, why in d["wrong"]:
                L.append(f"- {fname} {g} {item} {f} [{why}]: `{exp}` -> `{got}`")
    return "\n".join(L)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="bench.evaluate")
    p.add_argument("dirs", nargs="*", default=["data/dev/a", "data/dev/b"])
    p.add_argument("--arms", nargs="+", choices=ARMS, default=list(ARMS))
    p.add_argument("--out", default="bench/results")
    p.add_argument("--cold", action="store_true", help="ignore the OCR cache (honest timings)")
    p.add_argument("--require", type=int, help="exit 3 unless at least this many labelled documents were scored")
    args = p.parse_args(argv)
    report = evaluate(args.dirs, tuple(args.arms), args.cold)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "p2_b.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    text = render(report)
    (out / "p2_b.md").write_text(text, encoding="utf-8")
    print(text)
    if args.require and report["meta"]["documents_scored"] < args.require:
        print(f"\nOnly {report['meta']['documents_scored']} labelled documents scored; {args.require} required.", file=sys.stderr)
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())

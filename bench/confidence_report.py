"""Which wrong values got high confidence, and did anything still catch them?

    python -m bench.confidence_report data/dev/a data/dev/b
Writes out/confidence_report.md. "Caught" means the document's decision was not ACCEPT."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import yaml

from bench import metrics as M
from perception.pipeline import process
from trust.assess import assess


def compare_document(result, label: dict, fname: str, scores: list | None = None) -> list:
    """Rows (item, field, expected, got, confidence) for every wrong, missing or invented value."""
    per = label.get("per_doc", {}).get(fname, {})
    rows, checked = [], 0

    def check(item, name, expected, x):
        nonlocal checked
        if expected is None:
            return
        checked += 1
        got = None if x is None else x.value
        right = M.values_equal(name, expected, got)
        if scores is not None and got is not None:
            scores.append((x.confidence, right))
        if not right:
            rows.append((item, name, str(expected), got, None if got is None else x.confidence))

    for name, expected in per.get("header", label.get("header", {})).items():
        check("header", name, expected, getattr(result, name))
    named = {}
    for f in result.fields:
        named.setdefault(f.name, f)
    for name, expected in per.get("values", {}).items():
        check("value", name, expected, named.get(name))
    pairs, extra = M.associate_events(label.get("fields", {}).get(fname, []), result.events)
    for want, event in pairs:
        for name, expected in want.items():
            if name in M.EVENT_FIELDS:
                check(want.get("event", "event"), name, expected, None if event is None else getattr(event, name))
    for event in extra:                                 # an event the label does not have
        if event.date.value is not None:
            rows.append(("extra event", "date", M.ABSENT, event.date.value, event.date.confidence))
    return [checked, rows]


def build(folders: list, threshold: float) -> dict:
    report = {"documents": 0, "checked": 0, "rows": [], "scores": [], "unverified": [], "failed": []}
    for folder in map(Path, folders):
        for lf in sorted(folder.glob("DEV-*.json")):
            label = json.loads(lf.read_text(encoding="utf-8"))
            if not label.get("verified_by_human"):
                report["unverified"].append(lf.name)
            for fname in label.get("documents", []):
                if not (folder / fname).exists():
                    report["failed"].append(f"{fname}: file missing")
                    continue
                result = process(folder / fname)
                checked, rows = compare_document(result, label, fname, report["scores"])
                decision = assess(result).decision
                report["documents"] += 1
                report["checked"] += checked
                report["rows"] += [(fname, *r, decision) for r in rows]
    report["high"] = [r for r in report["rows"] if r[5] is not None and r[5] >= threshold]
    report["uncaught"] = [r for r in report["high"] if r[6] == "ACCEPT"]
    return report


def render(r: dict, threshold: float) -> str:
    present = [x for x in r["rows"] if x[4] is not None]
    out = ["# Confidence test results", "",
           f"- Documents: {r['documents']}; labelled values checked: {r['checked']}",
           f"- Wrong values: {len(present)}; missing values: {len(r['rows']) - len(present)}",
           f"- **Wrong values with confidence >= {threshold}: {len(r['high'])}**",
           f"- Of those, in an accepted document (not caught): {len(r['uncaught'])}",
           "- Change claims have no confidence score and are not included."]
    scores = r.get("scores", []) + [(x[5], False) for x in r["rows"] if x[1] == "extra event"]
    out += ["", "## Scores of correct and wrong values", "", "| Confidence | Correct | Wrong |", "|---|---|---|"]
    for name, low, high in ((f"{threshold} and above", threshold, 2), (f"0.50 to below {threshold}", 0.5, threshold),
                            ("below 0.50", -1, 0.5)):
        band = [ok for c, ok in scores if low <= c < high]
        out.append(f"| {name} | {sum(band)} | {len(band) - sum(band)} |")
    out.append("")
    if r["unverified"]:
        out.append(f"- Not yet verified by a person: {', '.join(r['unverified'])}")
    if r["failed"]:
        out.append(f"- Not scored: {'; '.join(r['failed'])}")
    out += ["", "| Document | Item | Field | Expected | Got | Confidence | Decision |", "|---|---|---|---|---|---|---|"]
    for row in sorted(r["rows"], key=lambda x: -(x[5] if x[5] is not None else -1)):
        cells = ["-" if c is None else str(c).replace("|", "/") for c in row]
        out.append("| " + " | ".join(cells) + " |")
    return "\n".join(out) + "\n"


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folders", nargs="+")
    p.add_argument("--out", default="out/confidence_report.md")
    args = p.parse_args()
    policy = yaml.safe_load(Path("policy.yaml").read_text(encoding="utf-8"))
    threshold = next((v for k, v in policy.items() if "conf" in k.lower() and isinstance(v, float)), 0.85)
    text = render(build(args.folders, threshold), threshold)
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()

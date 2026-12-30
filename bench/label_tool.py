"""Labelling helpers for the B development set (data/dev/b). Nothing here reads a document or runs the pipeline:
labels must be written by a person from the printed source BEFORE the system is run on it.

    python -m bench.label_tool template DEV-B-01 B01.pdf B02.pdf [--dir data/dev/b]   # blank label, every value TODO
    python -m bench.label_tool validate data/dev/b [--expect 12]                       # is the set complete and consistent?
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

KINDS = {"CORRECTS", "SUPERSEDES", "CANCELS", "EXTENDS", "REFERENCES"}
EVENT_KEYS = ("event", "course_code", "date", "weekday_printed", "start", "end", "venue")
HEADER_KEYS = ("ref_no", "issue_date", "issuer", "academic_year", "title")
TODO = "TODO"
PROVENANCE_KEYS = ("labelled_by", "labelled_on", "method", "source", "second_checker")


def template(case_id: str, documents: list[str]) -> dict:
    header = {k: TODO for k in HEADER_KEYS}
    audience = {"programme": TODO, "year": TODO, "semester": TODO, "branches": [TODO]}
    return {
        "case_id": case_id, "group_id": case_id, "author": "B", "documents": documents,
        "fields": {d: [{k: TODO for k in EVENT_KEYS}] for d in documents},
        "audience": audience, "header": header, "claims": [], "relations": [], "tags": [TODO],
        "verified_by_human": False,
        "provenance": {"labelled_by": TODO, "labelled_on": TODO,
                       "method": "read by eye from the source before running CAVEAT",
                       "source": TODO, "second_checker": TODO},
        "note": "Replace every TODO. Use null for a value you do not want scored and \"<absent>\" for a value the notice "
                "does not state. A document that is not a notice: add \"supported\": false to its per_doc entry and leave fields empty.",
        "per_doc": {d: {"header": dict(header), "audience": dict(audience), "claims": [], "tags": [TODO]} for d in documents},
    }


def _walk(o, path=""):
    if isinstance(o, dict):
        for k, v in o.items():
            yield from _walk(v, f"{path}/{k}")
    elif isinstance(o, list):
        for i, v in enumerate(o):
            yield from _walk(v, f"{path}[{i}]")
    else:
        yield path, o


def validate_label(label: dict, folder: Path) -> list[str]:
    errs = []
    for key in ("case_id", "documents", "fields", "per_doc"):
        if key not in label:
            errs.append(f"missing key '{key}'")
    if errs:
        return errs
    for path, v in _walk(label):
        if v == TODO:
            errs.append(f"{path} is still TODO")
    if label.get("author") == "B":
        if "provenance" not in label:
            errs.append("missing key 'provenance'")
        else:
            prov = label["provenance"]
            for k in PROVENANCE_KEYS:
                if not str(prov.get(k, "")).strip():
                    errs.append(f"provenance.{k} is empty")
    for d in label["documents"]:
        if not (folder / d).is_file():
            errs.append(f"document file {d} not found in {folder}")
        per = label["per_doc"].get(d)
        if per is None:
            errs.append(f"per_doc has no entry for {d}")
            continue
        supported = per.get("supported", True)
        if supported and not per.get("header"):
            errs.append(f"{d}: no header values")
        for e in label["fields"].get(d, []):
            for k in ("date",):
                v = e.get(k)
                if v not in (None, "<absent>") and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(v)):
                    errs.append(f"{d}: date '{v}' is not YYYY-MM-DD")
            for k in ("start", "end"):
                v = e.get(k)
                if v not in (None, "<absent>") and not re.fullmatch(r"\d{2}:\d{2}", str(v)):
                    errs.append(f"{d}: {k} '{v}' is not HH:MM")
        for c in per.get("claims", []):
            if c.get("kind") not in KINDS:
                errs.append(f"{d}: claim kind '{c.get('kind')}' is not one of {sorted(KINDS)}")
    for r in label.get("relations", []):
        if not {"new", "old", "kind"} <= set(r):
            errs.append(f"relation {r} needs new, old and kind")
    return errs


def validate_dir(folder: str, expect: int | None = None):
    folder_p = Path(folder)
    problems, docs = {}, 0
    for lf in sorted(folder_p.glob("DEV-*.json")):
        try:
            label = json.loads(lf.read_text(encoding="utf-8"))
        except ValueError as err:
            problems[lf.name] = [f"not valid JSON: {err}"]
            continue
        docs += len(label.get("documents", []))
        errs = validate_label(label, folder_p)
        if errs:
            problems[lf.name] = errs
    if expect is not None and docs != expect:
        problems["(set)"] = [f"{docs} labelled documents, expected {expect}"]
    return docs, problems


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="bench.label_tool")
    sub = p.add_subparsers(dest="cmd", required=True)
    t = sub.add_parser("template")
    t.add_argument("case_id")
    t.add_argument("documents", nargs="+")
    t.add_argument("--dir", default="data/dev/b")
    v = sub.add_parser("validate")
    v.add_argument("dir", nargs="?", default="data/dev/b")
    v.add_argument("--expect", type=int)
    args = p.parse_args(argv)
    if args.cmd == "template":
        out = Path(args.dir) / f"{args.case_id}.json"
        if out.exists():
            print(f"{out} already exists; not overwriting.", file=sys.stderr)
            return 2
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(template(args.case_id, args.documents), indent=1, ensure_ascii=False), encoding="utf-8")
        print(f"Wrote {out}. Replace every TODO by hand from the printed source.")
        return 0
    docs, problems = validate_dir(args.dir, args.expect)
    for name, errs in problems.items():
        print(name)
        for e in errs:
            print(f"  - {e}")
    print(f"{docs} labelled documents in {args.dir}; {len(problems)} file(s) with problems.")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())

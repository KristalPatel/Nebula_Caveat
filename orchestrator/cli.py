"""CAVEAT command line.

    python -m orchestrator.cli ingest notice.pdf [more files] [--db caveat.db] [--no-preprocess] [--json]
    python -m orchestrator.cli queue [--db caveat.db] [--json]
    python -m orchestrator.cli show <doc id or its first characters> [--db caveat.db] [--json]
    python -m orchestrator.cli check extraction.json          # run the rules on an ExtractionResult JSON file

Exit codes: 0 done, 1 `check` found a critical failure, 2 a problem the person must fix (message printed)."""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from orchestrator import run
from trust.policy import Policy, load_policy
from trust.rules import run_rules


def _policy(path):
    try:
        if path:
            return load_policy(path)
        return load_policy("policy.yaml") if Path("policy.yaml").exists() else Policy()
    except (OSError, ValueError) as err:
        raise run.UserError(f"The policy file could not be used: {err}") from err


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="caveat", description="Check what is true across official notices.")
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("ingest", "queue", "show"):
        s = sub.add_parser(name)
        s.add_argument("--db", default=os.environ.get("CAVEAT_DB", "caveat.db"), help="database file (default caveat.db)")
        s.add_argument("--json", action="store_true", help="print machine-readable JSON")
        s.add_argument("--policy", help="policy file (default policy.yaml if present)")
        if name == "ingest":
            s.add_argument("files", nargs="+")
            s.add_argument("--no-preprocess", action="store_true", help="skip image cleaning (for the ablation)")
            s.add_argument("--actor", default=os.environ.get("USER", "cli"))
        if name == "show":
            s.add_argument("doc")
    check = sub.add_parser("check", help="run rules on an ExtractionResult JSON file")
    check.add_argument("path")
    return parser


def _print_outcome(o: run.IngestOutcome) -> None:
    if o.status == "duplicate":
        print(f"{o.source_name}  {o.doc_id[:8]}  already held ({o.decision or 'no decision'}). {o.message}")
        return
    print(f"{o.source_name}  {o.doc_id[:8]}  {o.decision}  ({o.events} events, {o.claims} claims, {o.seconds:.1f}s)")
    for r in o.reasons:
        print(f"    - {r}")


def _cmd_ingest(args) -> int:
    policy, failed, outcomes = _policy(args.policy), False, []
    conn = run.open_store(args.db)
    try:
        for f in args.files:
            try:
                o = run.ingest(f, conn, policy, preprocess=not args.no_preprocess, actor=args.actor)
            except run.UserError as err:
                failed = True
                print(f"{Path(f).name}: {err}", file=sys.stderr)
                outcomes.append({"file": f, "error": str(err)})
                continue
            outcomes.append(o.as_dict())
            if not args.json:
                _print_outcome(o)
    finally:
        conn.close()
    if args.json:
        print(json.dumps(outcomes, indent=1))
    return 2 if failed else 0


def _cmd_queue(args) -> int:
    conn = run.open_store(args.db)
    try:
        rows = run.queue(conn)
    finally:
        conn.close()
    if args.json:
        print(json.dumps(rows, indent=1))
        return 0
    if not rows:
        print("Nothing is waiting for review.")
    for r in rows:
        print(f"{r['doc_id'][:8]}  {r['source_name']}  ({r['added_at']})")
        for reason in r["reasons"]:
            print(f"    - {reason}")
    return 0


def _cmd_show(args) -> int:
    policy = _policy(args.policy)
    conn = run.open_store(args.db)
    try:
        info = run.show(conn, args.doc, policy)
    finally:
        conn.close()
    if args.json:
        print(json.dumps(info, indent=1))
        return 0
    ex, cur = info["extraction"], info["current_assessment"]
    val = lambda f: (f or {}).get("value") or "-"  # noqa: E731
    print(f"{ex['source_name']}  {info['doc_id']}")
    print(f"  reference {val(ex['ref_no'])}   issued {val(ex['issue_date'])}   issuer {val(ex['issuer'])}")
    print(f"  title     {val(ex['title'])}   academic year {val(ex['academic_year'])}   engine {ex['engine']}")
    if not ex["supported"]:
        print(f"  unsupported: {ex.get('unsupported_reason')}")
    for e in ex["events"]:
        print(f"  event {e['event_id']}  {val(e['course_code'])}  {val(e['date'])} {val(e['start'])}-{val(e['end'])}  {val(e['venue'])}")
    if ex.get("doc_type"):
        print(f"  type      {ex['doc_type']}")
    for f in ex.get("fields", []):
        print(f"  field {f['name']}  {val(f)}  confidence {f.get('confidence') if f.get('value') else '-'}")
    for c in ex["claims"]:
        print(f"  claim {c['claim_id']}  {c['kind']}  {c.get('field') or '-'}: {c.get('old_value')} -> {c.get('new_value')}  (target {c.get('target_ref') or 'none cited'})")
    stored = info["stored_assessment"] or {}
    print(f"  decision at upload: {stored.get('decision', 'none')}   decision now: {cur['decision']}")
    for r in cur["reasons"]:
        print(f"    - {r}")
    if info["changed_since_upload"]:
        print("  (later uploads changed this notice's standing)")
    return 0


def _cmd_check(args) -> int:
    try:
        with open(args.path, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError) as err:
        print(f"Could not read {args.path}: {err}", file=sys.stderr)
        return 2
    results = run_rules(data)
    for r in results:
        print(f"{r.rule_id}  {r.status:8} {r.severity:8} {r.event_id or '-':10} {r.message}")
    return 1 if any(r.status == "fail" and r.severity == "critical" for r in results) else 0


def main(argv=None) -> int:
    args = _parser().parse_args(argv)
    try:
        return {"ingest": _cmd_ingest, "queue": _cmd_queue, "show": _cmd_show, "check": _cmd_check}[args.command](args)
    except run.UserError as err:
        print(str(err), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())

"""Usage: python -m orchestrator.cli check path/to/extraction.json"""
import argparse
import json
import sys

from trust.rules import run_rules


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="caveat")
    sub = parser.add_subparsers(dest="command", required=True)
    check = sub.add_parser("check", help="run rules on an ExtractionResult JSON file")
    check.add_argument("path")
    args = parser.parse_args(argv)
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


if __name__ == "__main__":
    sys.exit(main())

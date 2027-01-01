"""Look at a draft template, try it on 2-3 documents, then approve it.
    python approve.py                          list templates
    python approve.py tpl_1234abcd a.jpg b.jpg  try it, then answer y/n
To edit a draft, change templates/<id>.json and run this again."""
import sys
from getpass import getuser

from perception import pipeline, templates as TP


def main(argv):
    known = {t["template_id"]: t for t in TP.load_all()}
    if not argv or argv[0] not in known:
        for t in known.values():
            print(f"{t['template_id']}  {t['status']:7} from {t.get('created_from')}")
        print("No templates yet." if not known else "Usage: python approve.py <template_id> [sample files]")
        return
    t, samples = known[argv[0]], argv[1:]
    print(f"{t['template_id']} ({t['status']})\nmatch labels: {t['match_labels']}")
    for name, spec in t["fields"].items():
        print(f"  {name:14} <- {spec['label']!r} ({spec['type']})")
    for path in samples:
        pages = []
        pipeline.process(path, sink=pages)
        lines = [l for p in pages for l in p.lines]
        print(f"\n{path}  label match {TP.match_score(t, lines):.0%}")
        for name, got in TP.extract(t, lines).items():
            print(f"  {name:14} {got['value']}  (confidence {got['confidence']})")
    if len(samples) < 2:
        print("\nGive at least 2 sample files to approve.")
        return
    if input("\nApprove this template? [y/N] ").strip().lower() == "y":
        t.update(status="ACTIVE", approved_by=getuser())
        TP.save(t)
        print("ACTIVE. Now re-run the documents of this format with a new --db, or new files.")


if __name__ == "__main__":
    main(sys.argv[1:])

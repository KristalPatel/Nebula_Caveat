"""Check labels by eye: opens each document, prints its label, and marks it verified only if YOU say yes.

    python -m bench.verify_labels YourName            # data/dev/a, skips labels already verified
"""
from __future__ import annotations

import datetime as dt
import json
import os
import subprocess
import sys
from pathlib import Path


def open_file(p: Path) -> None:
    if os.name == "nt":
        os.startfile(p.resolve())
    else:
        subprocess.run(["open" if sys.platform == "darwin" else "xdg-open", str(p)], check=False)


def main(name: str, folder: str = "data/dev/a") -> None:
    for lf in sorted(Path(folder).glob("DEV-*.json")):
        label = json.loads(lf.read_text(encoding="utf-8"))
        if label.get("verified_by_human"):
            continue
        print(f"\n===== {lf.name} =====")
        for doc in label["documents"]:
            per = label.get("per_doc", {}).get(doc, {})
            print(f"\n--- {doc} ---")
            for k, v in per.get("header", {}).items():
                print(f"  {k}: {v}")
            print(f"  audience: {per.get('audience')}")
            for e in label["fields"].get(doc, []):
                print("  " + " | ".join(f"{k}={v}" for k, v in e.items()))
            for k, v in per.get("values", {}).items():
                print(f"  value {k}: {v}")
            for c in per.get("claims", []):
                print(f"  claim: {c}")
            open_file(Path(folder) / doc)
        ans = input("\nDoes EVERY value match the document? [y = yes / n = no / q = quit]: ").strip().lower()
        if ans == "q":
            break
        if ans == "y":
            label["verified_by_human"] = True
            label["verified_by"] = name
            label["verified_on"] = dt.date.today().isoformat()
            lf.write_text(json.dumps(label, ensure_ascii=False, indent=2), encoding="utf-8")
        else:
            print(f"Left unverified. Correct {lf} and run this again.")
    all_labels = [json.loads(f.read_text(encoding="utf-8")) for f in Path(folder).glob("DEV-*.json")]
    print(f"\n{sum(bool(x.get('verified_by_human')) for x in all_labels)} of {len(all_labels)} label files verified.")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("Usage: python -m bench.verify_labels YourName [folder]")
    main(*sys.argv[1:3])

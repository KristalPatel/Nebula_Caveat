"""Score receipt fields:  python -m tools.eval_receipts folder/ folder_labels.json [--out errors.csv]
Writes every wrong field to a CSV; the team fills in the category column."""
import argparse
import csv
import json
from pathlib import Path
from perception.pipeline import process_record


def same(a, b) -> bool:
    try:
        return abs(float(a) - float(b)) < 0.005
    except (TypeError, ValueError):
        return str(a).strip().lower() == str(b).strip().lower()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("labels")
    ap.add_argument("--out", default="errors.csv")
    a = ap.parse_args()
    total = correct = 0
    rows = []
    for name, expected in json.loads(Path(a.labels).read_text(encoding="utf-8")).items():
        r = process_record(Path(a.folder) / name)
        for field, want in expected.items():
            got = r["fields"].get(field)
            total += 1
            if same(got, want):
                correct += 1
            else:
                rows.append([name, field, want, got, r["confidence"].get(field),
                             "yes" if r["route"] == "HUMAN_REVIEW" else "NO", ""])
    with open(a.out, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["sample", "field", "expected", "actual", "confidence", "caught", "category"])
        w.writerows(rows)
    caught = sum(1 for r in rows if r[5] == "yes")
    print(f"{correct}/{total} fields correct; {len(rows)} wrong, {caught} of them sent to review. Details: {a.out}")

"""Run the perception pipeline on one file and print the JSON.

    python -m perception path/to/notice.pdf            # with preprocessing
    python -m perception path/to/notice.jpg --no-preprocess
"""
import argparse
import json
import sys

from perception.pipeline import process

ap = argparse.ArgumentParser(prog="python -m perception")
ap.add_argument("path")
ap.add_argument("--no-preprocess", action="store_true", help="baseline run: no image cleaning")
a = ap.parse_args()
res = process(a.path, preprocess=not a.no_preprocess)
sys.stdout.reconfigure(encoding="utf-8")
print(json.dumps(res.model_dump(mode="json"), indent=2, ensure_ascii=False))

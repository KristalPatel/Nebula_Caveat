"""Run the old and new OCR on the same files and print the results side by side.
    python -m tools.compare_ocr photo1.jpg photo2.jpg
"""
import os
import sys
from perception.pipeline import process

for path in sys.argv[1:]:
    print(f"\n=== {path}")
    for engine in ("tesseract", "rapid"):
        os.environ["CAVEAT_OCR"] = engine
        r = process(path, use_cache=False)
        print(f"  [{engine}] {r.seconds:.1f}s  {'read' if r.supported else 'REJECTED: ' + str(r.unsupported_reason)}")
        for f in r.fields:
            print(f"      {f.name:12} {str(f.value):20} confidence {f.confidence}")

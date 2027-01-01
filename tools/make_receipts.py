"""Fictional fee receipts with answers:  python -m tools.make_receipts out/ --count 500
Layouts a and b are for building; keep layout c hidden to test dynamic processing."""
import argparse
import json
import random
import shutil
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

FONT = Path(__file__).parent.parent / "datagen/assets/fonts/NotoSans-Regular.ttf"
LAYOUTS = {
    "a": ("Alpha College", "Fee Receipt", {"receipt_no": "Receipt No", "roll_number": "Roll Number",
          "tuition_fee": "Tuition Fee", "lab_fee": "Lab Fee", "library_fee": "Library Fee", "total": "Total"}),
    "b": ("Beta Institute", "Payment Acknowledgement", {"receipt_no": "Voucher", "roll_number": "Enrolment No",
          "tuition_fee": "Course Charges", "lab_fee": "Practical Charges", "library_fee": "Reading Room",
          "total": "Amount Due"}),
    "c": ("Gamma Academy", "Cash Memo", {"receipt_no": "Slip Ref", "roll_number": "Student ID",
          "tuition_fee": "Teaching Component", "lab_fee": "Workshop Component", "library_fee": "Book Component",
          "total": "Net Payable"}),
}


def make(layout: str, i: int):
    college, heading, labels = LAYOUTS[layout]
    v = {"receipt_no": f"R{i:05d}", "roll_number": f"U{random.randint(10000, 99999)}",
         "tuition_fee": random.randrange(5000, 20000, 500), "lab_fee": random.randrange(500, 3000, 100),
         "library_fee": random.randrange(500, 2000, 100)}
    v["total"] = v["tuition_fee"] + v["lab_fee"] + v["library_fee"]
    im = Image.new("RGB", (1000, 900), "white")
    d = ImageDraw.Draw(im)
    font = ImageFont.truetype(str(FONT), 34)
    d.text((80, 60), college, font=font, fill="black")
    d.text((80, 130), heading, font=font, fill="black")
    for n, (name, label) in enumerate(labels.items()):
        d.text((80, 240 + n * 80), label, font=font, fill="black")
        d.text((620, 240 + n * 80), str(v[name]), font=font, fill="black")
    return im, v


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--count", type=int, default=30)
    ap.add_argument("--layouts", default="ab")
    ap.add_argument("--problems", action="store_true", help="also add 1 broken file and 2 duplicates")
    a = ap.parse_args()
    random.seed(1)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    labels = {}
    for i in range(a.count):
        layout = a.layouts[i % len(a.layouts)]
        name = f"{layout}_{i:04d}.png"
        im, labels[name] = make(layout, i)
        im.save(out / name)
    (out.parent / f"{out.name}_labels.json").write_text(json.dumps(labels, indent=1))
    if a.problems:
        (out / "broken.png").write_bytes(b"\x89PNG\r\n\x1a\nnot really an image")
        for n, name in enumerate(list(labels)[:2]):
            shutil.copy(out / name, out / f"copy_{n}.png")
    print(f"{a.count} receipts in {out}; answers in {out}_labels.json")

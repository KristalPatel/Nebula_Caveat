"""Regenerate the six contract fixtures from real pipeline output on synthetic notices.

    python -m contracts.make_fixtures      (needs Tesseract for the photo fixture)
The fixtures are static JSON that B can code against before A's pipeline is final.
"""
from __future__ import annotations

import json
import tempfile
from pathlib import Path

from contracts.schemas import ExtractionResult
from datagen.build_dev_set import build
from perception.pipeline import process

OUT = Path(__file__).parent / "fixtures"
PICK = {
    "clean_timetable": "dev_a_01_clean_en_timetable",
    "corrigendum_date_change": "dev_a_02_corr_date_en",
    "year_weekday_mismatch": "dev_a_10_year_defect_en",
    "low_confidence_photo": "dev_a_05_photo_en",
    "hindi_timetable": "dev_a_06_hi_timetable",
}


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        files = {f.stem: f for f in build(Path(tmp))}
        for fixture, stem in PICK.items():
            res = process(files[stem])
            ExtractionResult.model_validate(res.model_dump())  # contract check
            (OUT / f"{fixture}.json").write_text(json.dumps(res.model_dump(mode="json"), indent=2, ensure_ascii=False), encoding="utf-8")
        empty = Path(tmp) / "empty.pdf"
        empty.write_bytes(b"")
        res = process(empty)
        (OUT / "unsupported_empty_file.json").write_text(json.dumps(res.model_dump(mode="json"), indent=2, ensure_ascii=False), encoding="utf-8")
    print("wrote", len(list(OUT.glob("*.json"))), "fixtures to", OUT)


if __name__ == "__main__":
    main()

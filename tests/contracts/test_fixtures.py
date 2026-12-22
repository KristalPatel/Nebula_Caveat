import json
from pathlib import Path

import pytest

from contracts.schemas import SCHEMA_VERSION, ExtractionResult

FIX = Path(__file__).resolve().parents[2] / "contracts" / "fixtures"
FILES = sorted(FIX.glob("*.json"))


def test_six_fixtures_exist():
    assert len(FILES) >= 6


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.stem)
def test_fixture_matches_contract(path):
    res = ExtractionResult.model_validate(json.loads(path.read_text(encoding="utf-8")))
    assert res.schema_version == SCHEMA_VERSION
    if not res.supported:
        assert res.unsupported_reason


def test_year_defect_fixture_keeps_printed_year():
    res = ExtractionResult.model_validate(json.loads((FIX / "year_weekday_mismatch.json").read_text(encoding="utf-8")))
    assert res.events[0].date.value.startswith("2024-")  # printed year, never copied from elsewhere
    assert res.events[0].weekday_printed.value == "Sunday"

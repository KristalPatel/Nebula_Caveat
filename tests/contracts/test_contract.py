import json
from pathlib import Path
import pytest
from contracts.schemas import ExtractionResult, SCHEMA_VERSION, FieldState

FIX = Path(__file__).resolve().parents[2] / "contracts" / "fixtures"
FILES = sorted(FIX.glob("*.json"))


def test_original_six_fixtures_exist():
    expected = {
        "f1_clean_timetable.json",
        "f2_explicit_corrigendum.json",
        "f3_no_reference_venue_change.json",
        "f4_weekday_mismatch.json",
        "f5_other_branch_similar_title.json",
        "f6_unsupported.json",
    }
    assert expected <= {f.name for f in FILES}


@pytest.mark.parametrize("f", FILES, ids=lambda p: p.stem)
def test_fixture_validates_and_round_trips(f):
    obj = ExtractionResult.model_validate_json(f.read_text(encoding="utf-8"))
    assert obj.schema_version == SCHEMA_VERSION
    again = ExtractionResult.model_validate_json(obj.model_dump_json())
    assert again == obj


def test_unsupported_fixture_has_reason_and_no_invented_fields():
    obj = ExtractionResult.model_validate_json((FIX / "f6_unsupported.json").read_text(encoding="utf-8"))
    assert not obj.supported and obj.unsupported_reason
    assert obj.ref_no.state == FieldState.MISSING and obj.ref_no.value is None


def test_fixture_confidences_in_range():
    for f in FILES:
        obj = ExtractionResult.model_validate_json(f.read_text(encoding="utf-8"))
        for e in obj.events:
            for fld in (e.date, e.start, e.end, e.venue, e.course_code):
                assert fld.confidence is None or 0 <= fld.confidence <= 1




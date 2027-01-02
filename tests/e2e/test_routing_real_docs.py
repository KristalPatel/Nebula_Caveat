"""B1 on real dev documents (digital PDFs, so quick to read). The local LLM is switched off."""
from pathlib import Path

import pytest

from perception import llm
from perception.pipeline import process_record

DATA = Path(__file__).resolve().parents[2] / "data" / "dev" / "a"


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("CAVEAT_TEMPLATES", str(tmp_path / "templates"))
    monkeypatch.setattr(llm, "URL", "http://127.0.0.1:1")


@pytest.mark.parametrize("name", ["A01.pdf", "A03.pdf"])
def test_clean_notices_are_accepted(name):
    record = process_record(DATA / name)
    assert (record["route"], record["route_reasons"]) == ("AUTO_ACCEPT", [])


@pytest.mark.parametrize("name, code", [("A02.pdf", "ORPHAN_CLAIM"), ("A04.pdf", "FIELD_MISSING")])
def test_notices_that_trust_holds_are_reviewed(name, code):
    record = process_record(DATA / name)
    assert record["route"] == "HUMAN_REVIEW"
    assert any(r.startswith(f"trust: {code}") for r in record["route_reasons"])

"""Week 3 (A): templates, batch, WebP. A fake LLM is used, so Ollama is not needed."""
import json
import shutil
from pathlib import Path

import pytest
from PIL import Image

import batch
from perception import llm, templates as TP
from perception.common import Word, group_lines
from perception.intake import intake


def lines(*rows):
    words = []
    for y, row in enumerate(rows):
        for x, t in enumerate(row.split()):
            words.append(Word(t, (x * 0.1, y * 0.1, x * 0.1 + 0.08, y * 0.1 + 0.05), 0.95))
    return group_lines(words)


DOC = lines("Beta Institute", "Payment Acknowledgement", "Enrolment No U12345", "Amount Due 9500")
PROPOSAL = {"match_labels": ["Payment Acknowledgement", "Enrolment No"], "fields": [
    {"name": "roll_number", "label": "Enrolment No", "type": "text"},
    {"name": "total", "label": "Amount Due", "type": "amount"}]}


@pytest.fixture(autouse=True)
def own_templates(tmp_path, monkeypatch):
    monkeypatch.setenv("CAVEAT_TEMPLATES", str(tmp_path / "templates"))


def test_draft_is_saved_and_reads_values():
    t, problems = TP.draft(DOC, "x.png", ask=lambda p, s: PROPOSAL)
    assert t["status"] == "DRAFT" and not problems
    assert TP.extract(t, DOC)["total"]["value"] == "9500"


def test_label_missing_from_document_is_rejected():
    bad = {"match_labels": [], "fields": [{"name": "total", "label": "Grand Payable", "type": "amount"}]}
    t, problems = TP.draft(DOC, "x.png", ask=lambda p, s: bad)
    assert t is None and any("not in document" in p for p in problems)


def test_two_similar_templates_are_not_guessed():
    a = {"template_id": "a", "status": "ACTIVE", "match_labels": ["Amount Due"]}
    b = {"template_id": "b", "status": "ACTIVE", "match_labels": ["Enrolment No"]}
    assert TP.match(DOC, [a, b], "ACTIVE") == (None, True)


def test_llm_not_running(monkeypatch):
    monkeypatch.setattr(llm, "URL", "http://127.0.0.1:1")
    with pytest.raises(llm.LLMUnavailable):
        llm.ask_json("x", {})


def test_batch_failures_duplicates_and_resume(tmp_path):
    folder, db = tmp_path / "in", str(tmp_path / "b.db")
    folder.mkdir()
    Image.new("RGB", (50, 50), "white").save(folder / "a.png")
    (folder / "b.png").write_bytes(b"\x89PNG\r\n\x1a\nbroken")
    shutil.copy(folder / "a.png", folder / "c.png")
    seen = []

    def fake(path):
        seen.append(path)
        name = Path(path).name           # storage needs an id and a name for each record
        return {"doc_id": f"test-{name}", "source_name": name, "route": "HUMAN_REVIEW"}

    s = batch.run(str(folder), db, process=fake)
    assert (s["review"], s["failed"], s["duplicates"], len(seen)) == (1, 1, 1, 1)
    again = batch.run(str(folder), db, process=fake)
    assert again["skipped"] == 3 and len(seen) == 1


def test_webp_is_accepted(tmp_path):
    p = tmp_path / "a.webp"
    Image.new("RGB", (50, 50), "white").save(p)
    assert intake(p).ok


def test_fee_sum_mismatch_is_reported():
    from perception.record import fee_sum_problem
    assert fee_sum_problem({"tuition_fee": 8000, "lab_fee": 1000, "total": 9500})
    assert fee_sum_problem({"tuition_fee": 8000, "lab_fee": 1000, "total": 9000}) is None


def test_impossible_date_becomes_null(tmp_path):
    from contracts.helpers import present
    from contracts.schemas import ExtractionResult
    from perception import pipeline
    res = pipeline._empty("x", "x.png", "test", 0.0)
    res.issue_date = present("99/08/2025", "2025-99-08", 0.9, "test")
    out = pipeline._drop_impossible_dates(res)
    assert out.issue_date.value is None and "impossible date" in out.issue_date.confidence_reason

import json
import shutil
from pathlib import Path

import pytest

from bench import evaluate as E
from datagen import dev_set

NATIVE = ["A01.pdf", "A02.pdf", "A03.pdf", "A04.pdf", "A08.pdf"]
LABELS = ["DEV-A-01.json", "DEV-A-03.json", "DEV-A-04.json", "DEV-A-08.json"]


@pytest.fixture(scope="module")
def dev(tmp_path_factory):
    built = tmp_path_factory.mktemp("built")
    dev_set.build(str(built))
    small = tmp_path_factory.mktemp("small")
    for n in NATIVE + LABELS:
        shutil.copy(built / n, small / n)
    return small


@pytest.fixture(scope="module")
def report(dev):
    return E.evaluate([str(dev), str(dev / "no_such_folder")], arms=("baseline_b0", "with_preprocessing"))


def test_counts_documents_and_records_incomplete_set(report):
    m = report["meta"]
    assert m["documents_scored"] == 5 and m["expected_samples"] == 24
    assert len(m["label_files"]) == 4 and m["unverified_labels"]


def test_report_has_every_required_measure_for_every_arm(report):
    for arm in ("baseline_b0", "with_preprocessing"):
        a = report["arms"][arm]
        assert {"fields", "per_field", "event_matching", "claim_matching", "decisions", "final_state", "runtime"} <= set(a)
        assert {"missing", "incorrect", "correct", "total"} <= set(a["fields"]["all"])
        assert a["runtime"]["seconds_per_page"]["median"] is not None


def test_caveat_beats_the_baseline_on_the_same_documents(report):
    b, c = report["arms"]["baseline_b0"]["fields"]["all"], report["arms"]["with_preprocessing"]["fields"]["all"]
    assert b["total"] == c["total"] > 0 and c["correct"] > b["correct"]


def test_native_pdfs_are_read_exactly_and_the_corrigendum_claim_is_anchored(report):
    arm = report["arms"]["with_preprocessing"]
    assert arm["fields"]["event"]["accuracy"] == 1.0
    assert arm["claim_matching"]["correct"] == 1 and arm["claim_matching"]["wrong"] == 0


def test_label_relation_is_derived_from_the_cited_reference(report):
    fs = report["arms"]["with_preprocessing"]["final_state"]
    assert fs["fields"] > 0 and fs["caveat_ledger"]["wrong_confirmed"] == 0
    assert fs["caveat_ledger"]["abstained"] >= 1                     # the corrigendum is unproven, so the venue is contested


def test_latest_wins_baseline_applies_the_unproven_change(report):
    rows = report["arms"]["with_preprocessing"]["final_state"]["rows"]
    venue = next(r for r in rows if r["course"] == "CS201" and r["field"] == "venue")
    assert venue["caveat"] == "abstained"


def test_decisions_add_up_and_baseline_never_abstains(report):
    for arm, v in report["arms"].items():
        d = v["decisions"]
        assert d["auto_accept"] + d["review"] + d["reject"] == d["documents"] == 5
    assert report["arms"]["baseline_b0"]["decisions"]["review"] == 0


def test_main_writes_both_files_and_require_fails_on_an_incomplete_set(dev, tmp_path, capsys):
    out = tmp_path / "out"
    assert E.main([str(dev), "--arms", "with_preprocessing", "--out", str(out), "--require", "24"]) == 3
    assert (out / "p2_b.json").exists() and (out / "p2_b.md").exists()
    assert "Incomplete dev set" in (out / "p2_b.md").read_text(encoding="utf-8")
    assert E.main([str(dev), "--arms", "with_preprocessing", "--out", str(out), "--require", "5"]) == 0
    capsys.readouterr()


def test_two_runs_give_identical_numbers(dev):
    def strip(r):
        r = json.loads(json.dumps(r))
        for a in r["arms"].values():
            a.pop("runtime")
        r.pop("docs")
        return r
    a = E.evaluate([str(dev)], arms=("with_preprocessing",))
    b = E.evaluate([str(dev)], arms=("with_preprocessing",))
    assert strip(a) == strip(b)


def test_missing_document_files_are_listed_not_hidden(tmp_path, dev):
    lab = tmp_path / "DEV-A-10.json"
    lab.write_text(Path("data/dev/a/DEV-A-10.json").read_text(encoding="utf-8"), encoding="utf-8")
    entries, notes = E.load_entries([str(tmp_path)])
    assert entries == [] and notes["missing_files"] == [f"{tmp_path}/A10.png"]


def test_b_labels_without_provenance_are_flagged(tmp_path):
    (tmp_path / "B01.pdf").write_bytes(b"%PDF-1.4")
    (tmp_path / "DEV-B-01.json").write_text(json.dumps({"case_id": "x", "author": "B", "documents": ["B01.pdf"],
                                                         "fields": {}, "per_doc": {}}), encoding="utf-8")
    assert E.load_entries([str(tmp_path)])[1]["no_provenance"] == ["DEV-B-01.json"]


def test_render_contains_the_required_sections(report):
    text = E.render(report)
    for heading in ("Field-level exact match", "Baseline versus CAVEAT", "Decisions", "Runtime", "Matching"):
        assert heading in text

import json

import pytest

from datagen import dev_set
from orchestrator.cli import main


@pytest.fixture(scope="module")
def dev(tmp_path_factory):
    d = tmp_path_factory.mktemp("dev")
    dev_set.build(str(d))
    return d


def test_ingest_queue_show_flow(dev, tmp_path, capsys):
    db = str(tmp_path / "c.db")
    assert main(["ingest", str(dev / "A01.pdf"), str(dev / "A02.pdf"), "--db", db]) == 0
    out = capsys.readouterr().out
    assert "A01.pdf" in out and "AUTO_ACCEPT" in out and "CONTESTED" in out
    assert main(["queue", "--db", db]) == 0
    queue_out = capsys.readouterr().out
    assert "A02.pdf" in queue_out
    doc8 = queue_out.split()[0]
    assert main(["show", doc8, "--db", db]) == 0
    shown = capsys.readouterr().out
    assert "decision at upload: REVIEW" in shown and "claim" in shown and "venue" in shown


def test_json_output_is_machine_readable(dev, tmp_path, capsys):
    db = str(tmp_path / "c.db")
    assert main(["ingest", str(dev / "A03.pdf"), "--db", db, "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data[0]["status"] == "ingested" and data[0]["decision"] in ("AUTO_ACCEPT", "REVIEW")
    main(["queue", "--db", db, "--json"])
    assert isinstance(json.loads(capsys.readouterr().out), list)


def test_one_bad_file_does_not_stop_the_rest_and_exit_code_is_2(dev, tmp_path, capsys):
    db = str(tmp_path / "c.db")
    code = main(["ingest", str(tmp_path / "missing.pdf"), str(dev / "A03.pdf"), "--db", db])
    cap = capsys.readouterr()
    assert code == 2 and "File not found" in cap.err and "A03.pdf" in cap.out and "Traceback" not in cap.err + cap.out


def test_rejected_files_print_their_reason(tmp_path, capsys):
    f = tmp_path / "empty.pdf"
    f.write_bytes(b"")
    assert main(["ingest", str(f), "--db", str(tmp_path / "c.db")]) == 0
    assert "REJECT" in capsys.readouterr().out


def test_empty_queue_message(tmp_path, capsys):
    assert main(["queue", "--db", str(tmp_path / "c.db")]) == 0
    assert "Nothing is waiting" in capsys.readouterr().out


def test_show_unknown_document_exits_2_with_message(tmp_path, capsys):
    assert main(["show", "abcdef", "--db", str(tmp_path / "c.db")]) == 2
    assert "No held notice" in capsys.readouterr().err


def test_bad_database_path_exits_2(tmp_path, capsys):
    assert main(["queue", "--db", str(tmp_path / "no" / "dir" / "c.db")]) == 2
    assert "database could not be used" in capsys.readouterr().err


def test_bad_policy_file_exits_2(dev, tmp_path, capsys):
    p = tmp_path / "p.yaml"
    p.write_text("confidence_threshold: 7\n", encoding="utf-8")
    assert main(["ingest", str(dev / "A03.pdf"), "--db", str(tmp_path / "c.db"), "--policy", str(p)]) == 2
    assert "policy" in capsys.readouterr().err


def test_policy_flag_changes_the_decision(dev, tmp_path, capsys):
    p = tmp_path / "p.yaml"
    p.write_text("confidence_threshold: 1.0\n", encoding="utf-8")
    main(["ingest", str(dev / "A03.pdf"), "--db", str(tmp_path / "c.db"), "--policy", str(p)])
    assert "LOW_CONFIDENCE" in capsys.readouterr().out


def test_check_command_still_works(dev, tmp_path, capsys):
    good = "contracts/fixtures/f1_clean_timetable.json"
    bad = "contracts/fixtures/f4_weekday_mismatch.json"
    assert main(["check", good]) == 0
    assert main(["check", bad]) == 1
    assert main(["check", str(tmp_path / "nope.json")]) == 2
    capsys.readouterr()


def test_database_env_variable_is_the_default(dev, tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("CAVEAT_DB", str(tmp_path / "env.db"))
    assert main(["ingest", str(dev / "A03.pdf")]) == 0
    assert (tmp_path / "env.db").exists()
    capsys.readouterr()


def test_no_preprocess_flag_is_accepted(dev, tmp_path, capsys):
    assert main(["ingest", str(dev / "A03.pdf"), "--db", str(tmp_path / "c.db"), "--no-preprocess"]) == 0
    capsys.readouterr()

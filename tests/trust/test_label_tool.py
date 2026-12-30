import json

from bench.label_tool import main, template, validate_dir, validate_label


def complete(folder, name="B01.pdf"):
    (folder / name).write_bytes(b"%PDF-1.4")
    t = template("DEV-B-01", [name])
    s = json.dumps(t).replace('"TODO"', '"x"')
    label = json.loads(s)
    label["fields"][name] = [{"event": "CS201", "course_code": "CS201", "date": "2026-11-25", "weekday_printed": "WED",
                              "start": "10:00", "end": "13:00", "venue": "LH-101"}]
    label["audience"].update(year=2, semester=3)
    label["per_doc"][name]["header"].update(ref_no="A/1", issue_date="2026-10-26")
    label["provenance"] = {"labelled_by": "Shreya", "labelled_on": "2026-12-21", "method": "by eye",
                           "source": "printed fictional notice", "second_checker": "Kristal"}
    label["tags"] = ["clean"]
    label["per_doc"][name]["tags"] = ["clean"]
    return label


def test_template_is_all_todo_and_fails_validation(tmp_path):
    (tmp_path / "B01.pdf").write_bytes(b"%PDF-1.4")
    t = template("DEV-B-01", ["B01.pdf"])
    errs = validate_label(t, tmp_path)
    assert any("TODO" in e for e in errs) and any("provenance" in e for e in errs)


def test_completed_label_validates(tmp_path):
    assert validate_label(complete(tmp_path), tmp_path) == []


def test_missing_document_file_is_reported(tmp_path):
    label = complete(tmp_path)
    (tmp_path / "B01.pdf").unlink()
    assert any("not found" in e for e in validate_label(label, tmp_path))


def test_bad_date_time_and_claim_kind_are_reported(tmp_path):
    label = complete(tmp_path)
    label["fields"]["B01.pdf"][0].update(date="25/11/2026", start="9am")
    label["per_doc"]["B01.pdf"]["claims"] = [{"kind": "MOVES"}]
    errs = " ".join(validate_label(label, tmp_path))
    assert "YYYY-MM-DD" in errs and "HH:MM" in errs and "MOVES" in errs


def test_empty_provenance_is_reported(tmp_path):
    label = complete(tmp_path)
    label["provenance"]["second_checker"] = " "
    assert any("second_checker" in e for e in validate_label(label, tmp_path))


def test_directory_validation_counts_documents_and_expected_total(tmp_path):
    (tmp_path / "DEV-B-01.json").write_text(json.dumps(complete(tmp_path)), encoding="utf-8")
    assert validate_dir(str(tmp_path)) == (1, {})
    docs, problems = validate_dir(str(tmp_path), expect=12)
    assert docs == 1 and "(set)" in problems


def test_invalid_json_is_reported(tmp_path):
    (tmp_path / "DEV-B-01.json").write_text("{nope", encoding="utf-8")
    assert "not valid JSON" in validate_dir(str(tmp_path))[1]["DEV-B-01.json"][0]


def test_cli_template_never_overwrites_and_validate_exit_codes(tmp_path, capsys):
    assert main(["template", "DEV-B-02", "B02.pdf", "--dir", str(tmp_path)]) == 0
    assert main(["template", "DEV-B-02", "B02.pdf", "--dir", str(tmp_path)]) == 2
    assert main(["validate", str(tmp_path)]) == 1
    capsys.readouterr()


def test_absent_marker_and_unsupported_documents_are_allowed(tmp_path):
    label = complete(tmp_path)
    label["fields"]["B01.pdf"][0]["weekday_printed"] = "<absent>"
    label["per_doc"]["B01.pdf"]["supported"] = False
    assert validate_label(label, tmp_path) == []


def test_author_a_label_does_not_require_b_provenance(tmp_path):
    label = complete(tmp_path)
    label["author"] = "A"
    label.pop("provenance")
    assert validate_label(label, tmp_path) == []

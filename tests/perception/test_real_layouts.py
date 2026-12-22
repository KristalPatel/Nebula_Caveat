"""Layouts learned from real SVNIT notices, rebuilt synthetically (no real files in the repo)."""
from perception import normalize as N
from perception.fields import parse_document
from perception.layout import Page, Word


def W(text, x, y, conf=0.95, w=0.06, h=0.01):
    return Word(text, x, y, x + w, y + h, conf)


def _matrix_page():
    words = [W("Title", .3, .08)]
    # header band, time row, two columns centred at x=.40 and x=.70
    words += [W("B.Tech", .33, .12), W("Il", .40, .12, w=.02), W("(CSE)", .43, .12), W("(3rd", .36, .14), W("Sem)", .41, .14)]
    words += [W("B.Tech", .63, .12), W("III", .70, .12, w=.03), W("(CSE)", .74, .12), W("(5th", .66, .14), W("Sem)", .71, .14)]
    words += [W("9:15", .30, .17), W("A.M.", .35, .17), W("to", .40, .17, w=.02), W("12.15", .43, .17), W("P.M.", .48, .17)]
    words += [W("2.30", .60, .17), W("P.M.", .65, .17), W("to", .70, .17, w=.02), W("5.30", .73, .17), W("P.M.", .78, .17)]
    words += [W("23-Nov-26", .05, .24, w=.1), W("25-Nov-26", .05, .34, w=.1)]
    words += [W("Database", .33, .235), W("(CS203)", .38, .25), W("Machine", .62, .235), W("(C8331)", .66, .25, conf=.5)]
    words += [W("Compilers", .33, .335), W("(CS401)", .38, .35), W("-", .70, .34, w=.01)]
    return Page(1, words, "tesseract").build_lines()


def test_matrix_timetable_page():
    parsed = parse_document([_matrix_page()])
    by = {e.course_code.value: e for e in parsed.events}
    assert set(by) == {"CS203", "CS331", "CS401"}
    assert by["CS203"].date.value == "2026-11-23" and (by["CS203"].start.value, by["CS203"].end.value) == ("09:15", "12:15")
    assert (by["CS331"].start.value, by["CS331"].end.value) == ("14:30", "17:30")
    assert by["CS331"].audience.year == 3 and by["CS331"].audience.semester == 5  # "Il" fixed from the semester
    assert by["CS331"].course_code.confidence < 0.7  # code repaired from "C8331": low confidence, with a reason
    assert "repaired" in by["CS331"].course_code.confidence_reason
    assert by["CS401"].date.value == "2026-11-25"
    assert by["CS203"].venue.state.value == "missing"


def test_two_digit_year_and_ordinals():
    assert N.parse_date("23-Nov-26").iso == "2026-11-23"
    assert N.parse_date("before 11th December, 2026.").iso == "2026-12-11"
    assert N.parse_date("students may be late") is None


def test_audience_from_column_header():
    a = N.parse_audience("B.TechIV(CSE) (7th Sem)")
    assert (a["programme"], a["year"], a["semester"], a["branches"]) == ("BTECH", 4, 7, ["CSE"])


def test_deadline_sentence_becomes_event_and_range_is_skipped():
    from perception.layout import Line
    lines = [Line([W("Submit", .1, .30), W("before", .2, .30), W("11th", .3, .30), W("December,", .4, .30), W("2026.", .5, .30)]),
             Line([W("Duration", .1, .34), W("(4th", .2, .34), W("January", .3, .34), W("-", .4, .34, w=.01), W("30th", .45, .34), W("April,", .5, .34), W("2027)", .6, .34)])]
    pg = Page(1, [w for l in lines for w in l.words], "native").build_lines()
    parsed = parse_document([pg])
    assert [(e.activity, e.date.value) for e in parsed.events] == [("DEADLINE", "2026-12-11")]

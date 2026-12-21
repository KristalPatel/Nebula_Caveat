import pytest
from perception import normalize as N


@pytest.mark.parametrize("text,iso", [
    ("11 Feb 2025", "2025-02-11"), ("11.02.2025", "2025-02-11"), ("11/02/25", "2025-02-11"),
    ("14th February, 2026", "2026-02-14"), ("February 14, 2026", "2026-02-14"),
    ("११/०२/२०२५", "2025-02-11"), ("૨૧-૦૨-૨૦૨૫", "2025-02-21"),
    ("११ फरवरी २०२५", "2025-02-11"), ("૧૪ ફેબ્રુઆરી ૨૦૨૫", "2025-02-14"),
    ("l1/O2/2O25", "2025-02-11"),
])
def test_dates_day_first_and_digits(text, iso):
    assert N.parse_date(text).iso == iso


def test_year_is_never_invented():
    d = N.parse_date("11 Feb")
    assert d is not None and d.year is None and d.iso is None


def test_impossible_date_is_kept_as_printed_for_the_rule_checker():
    assert N.parse_date("31.02.2026").iso == "2026-02-31"


@pytest.mark.parametrize("text,out", [
    ("10:00 AM - 01:00 PM", ["10:00", "13:00"]), ("10:00 - 1:00 PM", ["10:00", "13:00"]),
    ("2.00 - 5.00 pm", ["14:00", "17:00"]), ("14:00 to 17:00 hrs", ["14:00", "17:00"]),
    ("११:१५ AM", ["11:15"]), ("12:30 PM", ["12:30"]), ("12:15 AM", ["00:15"]),
])
def test_times(text, out):
    assert [t.hhmm for t in N.find_times(text)] == out


def test_bare_numbers_are_not_times():
    assert N.find_times("Room 101 on floor 3") == []


@pytest.mark.parametrize("text,wd", [("Tuesday", "TUE"), ("मंगलवार", "TUE"), ("શુક્રવાર", "FRI"), ("Wednesd", "WED")])
def test_weekdays(text, wd):
    assert N.parse_weekday(text) == wd


def test_codes_programmes_branches_year():
    assert N.parse_course_code("ma 101") == "MA101" and N.parse_course_code("CO-302") == "CO302"
    assert N.parse_programme("B.Tech. III Semester") == "BTECH" and N.parse_programme("M.Sc.") == "MSC"
    assert N.parse_programme("Ph.D. Scholars") == "PHD" and N.parse_programme("MBA I Year") == "MBA"
    assert N.parse_year_semester("B.Tech. II Year (Semester III)") == (2, 3)
    assert N.parse_branches("All Branches") == ["ALL"] and N.parse_branches("Computer Engineering") == ["CSE"]
    assert N.parse_academic_year("Academic Year 2025-26") == "2025-2026"
    assert N.clean_venue("CA - 30") == "CA-30"

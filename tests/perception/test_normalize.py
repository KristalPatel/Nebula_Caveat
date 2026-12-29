from perception import normalize as N


def test_devanagari_and_gujarati_digits():
    assert N.to_ascii_digits("०९-०२-२०२६") == "09-02-2026"
    assert N.parse_date("૧૪-૦૨-૨૦૨૫").iso == "2025-02-14"


def test_dates_formats():
    assert N.parse_date("11/02/2025").iso == "2025-02-11"
    assert N.parse_date("11 Feb 2025").iso == "2025-02-11"
    assert N.parse_date("11 Feb, Tuesday").iso is None  # no year printed: never invented


def test_invalid_calendar_date_kept_but_flagged():
    d = N.parse_date("31-02-2025")
    assert d.iso == "2025-02-31" and not d.valid


def test_time_ranges():
    assert N.parse_time_range("10:00 - 13:00") == ("10:00", "13:00", True)
    assert N.parse_time_range("10:00 AM - 01:00 PM") == ("10:00", "13:00", True)
    assert N.parse_time_range("१०:०० - १२:३०") == ("10:00", "12:30", True)
    assert N.parse_time_range("9.30 AM to 12.30 PM") == ("09:30", "12:30", True)
    assert N.parse_time_range("25:00 - 26:00")[2] is False


def test_weekdays_three_languages():
    assert N.find_weekday("मंगलवार") == "Tuesday"
    assert N.find_weekday("શુક્રવાર") == "Friday"
    assert N.find_weekday("Wed") == "Wednesday"


def test_course_code_and_audience():
    assert N.normalize_course_code("cs 201") == "CS201"
    a = N.parse_audience("Programme: B.Tech. | Year: II | Semester: III | Branch: CSE, ECE")
    assert a == {"programme": "BTECH", "year": 2, "semester": 3, "branches": ["CSE", "ECE"]}
    assert N.parse_audience("Odd Semester 2025-26")["semester"] is None

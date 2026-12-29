import pytest
from PIL import Image, ImageDraw, ImageFont

from datagen.fonts import find_font
from perception import sentences as S
from perception.pipeline import process

EXAM = "The CS301 examination will be held on 5 December 2026 at 10:00 AM in room LH-101."


def test_parts_of_an_exam_sentence():
    assert S.is_exam_sentence(EXAM)
    assert S.course_codes(EXAM) == ["CS301"]
    assert S.venues_in(EXAM) == ["LH-101"]


@pytest.mark.parametrize("text", [
    "Results of the examination held on 5 December 2026 are out.",
    "A meeting about the examination will be held on 5 December 2026.",
    "The CS301 examination scheduled on 5 December 2026 is postponed to 8 December 2026.",
    "Students must carry identity cards to every examination.",
])
def test_sentences_that_are_not_a_new_exam(text):
    assert not S.is_exam_sentence(text)


@pytest.mark.parametrize("text,expected", [
    ("Apply by 20 December 2026 through the portal.", True),
    ("Pay before 15 December 2026.", True),
    ("The form must be submitted before 3 January 2027.", True),
    ("Students who registered before 1 January 2026 are exempt.", False),
    ("This notice is issued by the Registrar on 10 November 2026.", False),
])
def test_deadline_wording(text, expected):
    assert S.has_deadline_wording(text) is expected


def _notice(tmp_path, body):
    im = Image.new("RGB", (1600, 2000), "white")
    draw, font = ImageDraw.Draw(im), ImageFont.truetype(find_font("Latin"), 34)
    lines = ["NOTICE", "Mid Semester Examination", "Ref: SVNIT/AC/2026/44", "Date: 10/11/2026", "", ""] + body
    for i, line in enumerate(lines):
        draw.text((100, 150 + 75 * i), line, font=font, fill="black")
    path = tmp_path / "n.png"
    im.save(path)
    return process(path, use_cache=False)


def test_exam_written_in_a_sentence_is_read(tmp_path):
    r = _notice(tmp_path, ["The CS301 examination will be held on 5 December 2026",
                           "at 10:00 AM in room LH-101."])
    (e,) = r.events
    assert (e.activity, e.course_code.value, e.date.value, e.start.value, e.venue.value) == \
        ("MID_SEM", "CS301", "2026-12-05", "10:00", "LH-101")
    assert e.end.value is None
    assert e.date.confidence < 0.85          # prose goes to review


def test_two_dates_give_null_not_a_guess(tmp_path):
    r = _notice(tmp_path, ["The CS301 examination will be held on 5 December 2026",
                           "or 7 December 2026 in room LH-101."])
    (e,) = r.events
    assert e.date.value is None and "more than one date" in e.date.confidence_reason


def test_hindi_room_is_a_venue_not_a_course_code():
    s = "CS301 की परीक्षा 05.12.2026 को कक्ष LH-101 में आयोजित होगी।"
    assert S.venues_in(s) == ["LH-101"] and S.course_codes(s) == ["CS301"]

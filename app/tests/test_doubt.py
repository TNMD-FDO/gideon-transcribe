"""Phase 1 chapter 7, Doubtful words (v1.279.0).

The rules checked here: a line keeps the mark the service put on it and no
other line has one; a Recording the catch did not act on shows nothing new
anywhere (no notice, no mark, no Details row, no word in an export); a
Recording it acted on has the notice over its Transcript, the mark on the
first line of each unclear piece and on each Repeat, one row in Details,
and the same in the text and Word exports; the words on the page's marks
are the ones the app's own module holds; the documents carry the words.
"""

from __future__ import annotations

import io
from pathlib import Path

import pytest
from core import doubt, exports, queue
from core.jobs import Job, Run, Segment
from core.models import LoginSession, User
from core.recordings import Batch, MediaState, Recording, Side
from django.urls import reverse

PASSWORD = "a-long-enough-password"
ROOT = Path(__file__).resolve().parent.parent.parent

CAUGHT = {
    "repeat_share": 0.5632,
    "repeats_caught": True,
    "repeats_shown_once": 1,
    "words_left_out": 1680,
    "pieces_unclear": 2,
}
LEFT_ALONE = {
    "repeat_share": 0.031,
    "repeats_caught": False,
    "repeats_shown_once": 0,
    "words_left_out": 0,
    "pieces_unclear": 0,
}


UNCLEAR_1 = {"unclear": True, "piece": 1}


@pytest.fixture
def person(db):
    return User.objects.create_local_admin("reader", PASSWORD)


def line(start: float, text: str, **more) -> dict:
    return {"start": start, "end": start + 2.0, "text": text, "language": "en", **more}


def a_transcript(person, counts: dict, lines: list[dict]):
    recording = Recording.objects.create(
        batch=Batch.objects.create(user=person),
        user=person,
        title="a patrol car",
        original_filename="a-patrol-car.mp4",
        media_state=MediaState.READY,
    )
    side = Side.objects.create(recording=recording, number=1)
    job = Job.objects.create(recording=recording, batch=recording.batch)
    run = Run.objects.create(job=job, side=side)
    result = {
        "language": {"detected": "en", "probability": 1.0},
        "word_timestamps": {"present": True, "reason": None},
        "segments": lines,
        "settings_used": {
            "recogniser": "qwen3-asr",
            "model": "qwen3-asr-1.7b",
            "task_run": "transcribe",
            "pieces": 4,
            "piece_seconds": 45.0,
            **counts,
        },
        "service": {"version": "0.10.0"},
    }
    return queue._store(job, {run.pk: result})


def badly_hit(person):
    return a_transcript(
        person,
        CAUGHT,
        [
            line(1.0, "Good evening."),
            line(46.0, "Something about the weather", doubt=UNCLEAR_1),
            line(50.0, "and the road ahead", doubt=UNCLEAR_1),
            line(
                60.0,
                "Coming up after the break.",
                doubt={"repeated": 9, "unclear": True, "piece": 1},
            ),
            line(91.0, "More of the same", doubt={"unclear": True, "piece": 2}),
            line(140.0, "Unit four, go ahead."),
        ],
    )


def ordinary(person):
    return a_transcript(
        person,
        LEFT_ALONE,
        [line(1.0, "Good evening."), line(4.0, "Unit four, go ahead.")],
    )


def sign_in(client, person) -> None:
    client.force_login(person)
    LoginSession.objects.create(user=person, session_key=client.session.session_key)


# What a line keeps ------------------------------------------------------------


def test_a_line_keeps_only_a_mark_the_service_could_have_made():
    assert doubt.of_result({"text": "a"}) is None
    assert doubt.of_result({"doubt": None}) is None
    assert doubt.of_result({"doubt": "yes"}) is None
    assert doubt.of_result({"doubt": {"piece": 3}}) is None
    assert doubt.of_result({"doubt": {"repeated": 1, "piece": 3}}) is None
    assert doubt.of_result({"doubt": {"unclear": "true", "piece": 3}}) is None
    assert doubt.of_result({"doubt": {"repeated": 9, "piece": 3}}) == {
        "repeated": 9,
        "piece": 3,
    }
    assert doubt.of_result({"doubt": {"unclear": True, "piece": 0, "x": 1}}) == {
        "unclear": True,
        "piece": 0,
    }


@pytest.mark.django_db
def test_the_marks_land_on_their_lines_and_on_no_other(person):
    transcript = badly_hit(person)
    kept = list(transcript.segments.order_by("start").values_list("text", "doubt"))
    assert kept == [
        ("Good evening.", None),
        ("Something about the weather", {"unclear": True, "piece": 1}),
        ("and the road ahead", {"unclear": True, "piece": 1}),
        (
            "Coming up after the break.",
            {"repeated": 9, "unclear": True, "piece": 1},
        ),
        ("More of the same", {"unclear": True, "piece": 2}),
        ("Unit four, go ahead.", None),
    ]
    assert not ordinary(person).segments.exclude(doubt=None).exists()


# A Recording the catch left alone ---------------------------------------------


@pytest.mark.django_db
def test_an_ordinary_recording_shows_nothing_new_anywhere(client, person):
    transcript = ordinary(person)
    recording = transcript.recording
    assert doubt.counts(transcript) is None
    assert doubt.notice(transcript) == "" and doubt.details(transcript) == ""

    sign_in(client, person)
    page = client.get(reverse("viewer", args=[recording.pk])).content.decode()
    assert "doubt-notice" not in page
    lines = client.get(reverse("segments", args=[recording.pk])).json()["segments"]
    assert [one["doubt"] for one in lines] == [None, None]
    rows = client.get(reverse("details", args=[recording.pk])).json()["rows"]
    assert "Doubtful words" not in [name for name, _ in rows]

    text = exports.plain_text(recording)
    assert "not clear" not in text and "shown once" not in text
    labels = [
        label for label, _ in exports._provenance(recording, transcript, [], 0, "x")
    ]
    assert "Doubtful words" not in labels


def test_a_run_that_never_heard_of_the_catch_is_an_ordinary_one():
    class Old:
        provenance = {"1": {"settings_used": {"recogniser": "qwen3-asr"}}, "n": 3}

    assert doubt.counts(Old()) is None and doubt.notice(Old()) == ""
    assert doubt.notice(None) == ""


# A Recording the catch acted on -----------------------------------------------


@pytest.mark.django_db
def test_a_badly_hit_recording_has_its_notice_its_marks_and_its_row(client, person):
    transcript = badly_hit(person)
    recording = transcript.recording
    assert doubt.counts(transcript) == {"repeats": 1, "left_out": 1680, "unclear": 2}
    notice = (
        "The audio was not clear for much of this recording, and the recogniser "
        "repeated itself. 1 repeat is shown once and 2 stretches are marked. "
        "Listen before relying on a marked line."
    )
    assert doubt.notice(transcript) == notice

    sign_in(client, person)
    page = " ".join(
        client.get(reverse("viewer", args=[recording.pk])).content.decode().split()
    )
    opening = '<p id="doubt-notice" class="notice warn small doubt-notice">'
    assert f"{opening}{notice}</p>" in page
    # Under the accuracy notice, over the first line.
    assert page.index('id="transcript-notice"') < page.index('id="doubt-notice"')
    assert page.index('id="doubt-notice"') < page.index('<ol id="transcript"')

    lines = client.get(reverse("segments", args=[recording.pk])).json()["segments"]
    assert [one["doubt"] for one in lines] == [
        None,
        # The first line of each unclear piece carries the words; the dotted
        # rule runs down the rest.
        {"repeated": 0, "unclear": True, "head": True},
        {"repeated": 0, "unclear": True, "head": False},
        {"repeated": 9, "unclear": True, "head": False},
        {"repeated": 0, "unclear": True, "head": True},
        None,
    ]

    rows = dict(client.get(reverse("details", args=[recording.pk])).json()["rows"])
    assert rows["Doubtful words"] == (
        "1 repeat shown once (1,680 words left out); 2 stretches marked audio not clear"
    )


def test_the_notice_and_the_row_count_in_plain_words():
    class Hit:
        def __init__(self, **used):
            self.provenance = {"1": {"settings_used": {"repeats_caught": True, **used}}}

    many = Hit(repeats_shown_once=37, words_left_out=1680, pieces_unclear=53)
    told = doubt.notice(many)
    assert "37 repeats are shown once and 53 stretches are marked." in told
    assert doubt.details(many) == (
        "37 repeats shown once (1,680 words left out); "
        "53 stretches marked audio not clear"
    )
    none_unclear = Hit(repeats_shown_once=2, words_left_out=1, pieces_unclear=0)
    assert doubt.notice(none_unclear) == (
        "The audio was not clear for much of this recording, and the recogniser "
        "repeated itself. 2 repeats are shown once. "
        "Listen before relying on a marked line."
    )
    assert doubt.details(none_unclear) == (
        "2 repeats shown once (1 word left out); 0 stretches marked audio not clear"
    )
    one = Hit(repeats_shown_once=1, words_left_out=5, pieces_unclear=1)
    assert "1 repeat is shown once and 1 stretch is marked." in doubt.notice(one)


def test_two_sides_are_summed_and_each_piece_has_its_own_first_line():
    class Line:
        def __init__(self, pk, side_id, doubt):
            self.pk, self.side_id, self.doubt = pk, side_id, doubt

    marks = doubt.marks(
        [
            Line(1, 10, {"unclear": True, "piece": 0}),
            Line(2, 20, {"unclear": True, "piece": 0}),
            Line(3, 10, {"unclear": True, "piece": 0}),
            Line(4, 10, None),
            Line(5, 10, {"repeated": 4, "piece": 1}),
        ]
    )
    assert marks == {
        1: {"repeated": 0, "unclear": True, "head": True},
        2: {"repeated": 0, "unclear": True, "head": True},
        3: {"repeated": 0, "unclear": True, "head": False},
        5: {"repeated": 4, "unclear": False, "head": False},
    }

    class Both:
        provenance = {
            "1": {"settings_used": {**CAUGHT}},
            "2": {"settings_used": {**CAUGHT, "repeats_shown_once": 4}},
            "3": {"settings_used": {**LEFT_ALONE, "repeats_shown_once": 99}},
        }

    assert doubt.counts(Both()) == {"repeats": 5, "left_out": 3360, "unclear": 4}


# The exports ------------------------------------------------------------------


@pytest.mark.django_db
def test_the_text_export_says_the_same_as_the_page(person):
    transcript = badly_hit(person)
    text = exports.plain_text(transcript.recording)
    head, _, body = text.partition("\r\n\r\n")
    assert doubt.notice(transcript) in head
    assert doubt.UNCLEAR_LEGEND in head and doubt.REPEAT_LEGEND in head
    assert body.split("\r\n")[:6] == [
        "[00:00:01] Good evening.",
        "[00:00:46] (audio not clear) Something about the weather",
        "[00:00:50] (audio not clear) and the road ahead",
        "[00:01:00] (audio not clear) Coming up after the break. "
        "(repeated 9 times, shown once)",
        "[00:01:31] (audio not clear) More of the same",
        "[00:02:20] Unit four, go ahead.",
    ]


@pytest.mark.django_db
def test_the_word_export_says_the_same_as_the_page(person):
    from docx import Document

    transcript = badly_hit(person)
    Segment.objects.filter(transcript=transcript).update(speaker="Speaker 1")
    document = Document(io.BytesIO(exports.word(transcript.recording, "reader")))
    said = [one.text for one in document.paragraphs]
    assert doubt.notice(transcript) in said
    assert doubt.UNCLEAR_LEGEND in said and doubt.REPEAT_LEGEND in said
    assert (
        "[00:00:46]  (audio not clear) SPEAKER 1: Something about the weather" in said
    )
    assert (
        "[00:01:00]  (audio not clear) SPEAKER 1: Coming up after the break. "
        "(repeated 9 times, shown once)"
    ) in said
    assert "[00:02:20]  SPEAKER 1: Unit four, go ahead." in said
    record = {
        row.cells[0].text: row.cells[1].text
        for table in document.tables
        for row in table.rows
        if len(row.cells) >= 2
    }
    assert record["Doubtful words"].startswith("1 repeat shown once (1,680 words")


@pytest.mark.django_db
def test_captions_carry_the_words_and_no_mark(person):
    transcript = badly_hit(person)
    captions = exports.srt(transcript.recording)
    assert "Coming up after the break." in captions
    assert "not clear" not in captions and "shown once" not in captions


# The words --------------------------------------------------------------------


def test_the_words_on_the_page_are_the_apps_own():
    script = (ROOT / "app" / "static" / "viewer.js").read_text(encoding="utf-8")
    assert f'"{doubt.UNCLEAR_WORDS}"' in script
    before, _, after = doubt.REPEAT_WORDS.partition("{times}")
    assert f'"{before}" + segment.doubt.repeated + "{after}"' in script
    styles = (ROOT / "app" / "static" / "app.css").read_text(encoding="utf-8")
    assert ".seg.unclear .t { color: var(--warn); }" in styles


def test_the_documents_carry_the_words():
    glossary = (ROOT / "CONTEXT.md").read_text(encoding="utf-8")
    assert "**Doubtful words**:" in glossary
    spec = (ROOT / "docs" / "spec" / "SPEC-PHASE-1.md").read_text(encoding="utf-8")
    assert "### Doubtful words" in spec
    assert "Over a quarter" in spec
    contract = (ROOT / "docs" / "whisperx-api.md").read_text(encoding="utf-8")
    for key in (
        "repeat_share",
        "repeats_caught",
        "repeats_shown_once",
        "words_left_out",
        "pieces_unclear",
    ):
        assert f"{key}`" in contract
    assert (ROOT / "docs" / "research" / "doubtful-words.md").exists()

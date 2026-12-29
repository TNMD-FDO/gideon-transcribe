"""Phase 1 chapter 7, Doubtful words (v1.279.0; the banner from v1.299.0).

The rules checked here: a line keeps the mark the service put on it and no
other line has one; a Recording whose audio is clear shows nothing new
anywhere (no banner, no mark, no Details row, no word in an export); a
Recording the catch acted on, and one where half or more of at least a
hundred words found no place in the sound, has one banner at the head of
its Transcript, above the Speakers, and one row in Details; no line is
marked for unclear audio, on the page or in an export; a Repeat keeps its
mark; the count does not move when a line is corrected; the words on the
page are the ones the app's own module holds; the documents carry the
words.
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

# The six lines of `badly_hit` hold 23 words between them.
CAUGHT = {
    "repeat_share": 0.5632,
    "repeats_caught": True,
    "repeats_shown_once": 1,
    "words_left_out": 1680,
    "pieces_unclear": 2,
    "words_unlengthed": 7,
}
LEFT_ALONE = {
    "repeat_share": 0.031,
    "repeats_caught": False,
    "repeats_shown_once": 0,
    "words_left_out": 0,
    "pieces_unclear": 0,
    "words_unlengthed": 1,
}

UNCLEAR_1 = {"unclear": True, "piece": 1}

BANNER = (
    "Audio not clear. Words in this transcript may be wrong or missing. "
    "Listen to the recording before relying on any line. If a clearer copy "
    "of the recording exists, upload that one."
)
BANNER_AFTER_REPEATS = (
    "Audio not clear. Words in this transcript may be wrong or missing. "
    "The recogniser also repeated itself in 1 place; it is shown once. "
    "Listen to the recording before relying on any line. If a clearer copy "
    "of the recording exists, upload that one."
)


@pytest.fixture
def person(db):
    return User.objects.create_local_admin("reader", PASSWORD)


def line(start: float, text: str, **more) -> dict:
    """One line as the service returns it, with a word for each word of its
    text, as Qwen3-ASR's lines have."""
    words = [
        {"word": word, "start": start + index * 0.1, "end": start + index * 0.1 + 0.1}
        for index, word in enumerate(text.split())
    ]
    return {
        "start": start,
        "end": start + 2.0,
        "text": text,
        "language": "en",
        "words": words,
        **more,
    }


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


def a_talk(person, words: int, unplaced: int):
    """A Recording that never repeats itself: so many words in lines of ten,
    of which the aligner gave so many no length."""
    lines = [
        line(index * 5.0, " ".join(["word"] * min(10, words - index * 10)))
        for index in range((words + 9) // 10)
    ]
    return a_transcript(person, {**LEFT_ALONE, "words_unlengthed": unplaced}, lines)


def sign_in(client, person) -> None:
    client.force_login(person)
    LoginSession.objects.create(user=person, session_key=client.session.session_key)


def page_of(client, recording) -> str:
    return " ".join(
        client.get(reverse("viewer", args=[recording.pk])).content.decode().split()
    )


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
    # The service's mark on an unclear piece is still kept on the line,
    # though nothing is drawn from it (v1.299.0).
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


# A Recording whose audio is clear -----------------------------------------------


@pytest.mark.django_db
def test_an_ordinary_recording_shows_nothing_new_anywhere(client, person):
    transcript = ordinary(person)
    recording = transcript.recording
    assert doubt.counts(transcript) is None and doubt.banner(transcript) is None
    assert doubt.notice(transcript) == "" and doubt.details(transcript) == ""

    sign_in(client, person)
    page = page_of(client, recording)
    assert "doubt-notice" not in page and "doubt-banner" not in page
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
    assert doubt.notice(None) == "" and doubt.banner(None) is None
    assert doubt.details(None) == ""


@pytest.mark.django_db
def test_rough_in_places_is_not_unclear(person):
    # Just under half of the words unplaced: nothing shows.
    assert doubt.counts(a_talk(person, 120, 59)) is None
    # Nearly every word unplaced, on a clip of under a hundred words:
    # nothing shows, as a short clip proves little.
    assert doubt.counts(a_talk(person, 99, 95)) is None
    # A Run of Whisper's records no such figure, however its lines read.
    whisper = a_talk(person, 120, 0)
    assert doubt.counts(whisper) is None


# A Recording that is hard to hear and does not repeat itself (v1.299.0) ---------


@pytest.mark.django_db
def test_half_the_words_unplaced_puts_the_banner_at_the_head(client, person):
    transcript = a_talk(person, 120, 60)
    recording = transcript.recording
    assert doubt.counts(transcript) == {
        "repeats": 0,
        "left_out": 0,
        "unplaced": 60,
        "words": 120,
    }
    assert doubt.banner(transcript) == {
        "head": "Audio not clear.",
        "rest": BANNER[len("Audio not clear. ") :],
    }
    assert doubt.notice(transcript) == BANNER

    sign_in(client, person)
    page = page_of(client, recording)
    assert (
        '<div id="doubt-notice" class="doubt-banner" role="note">'
        '<svg class="i" aria-hidden="true" focusable="false">'
        '<use href="#i-warning"></use></svg>'
        "<p><b>Audio not clear.</b> "
        + BANNER[len("Audio not clear. ") :]
        + "</p></div>"
    ) in page
    # The first thing in the transcript's window: above the speakers, which
    # are above the accuracy notice and the first line.
    assert page.index('data-panel="transcript"') < page.index('id="doubt-notice"')
    assert page.index('id="doubt-notice"') < page.index('id="cast"')
    assert page.index('id="cast"') < page.index('id="transcript-notice"')
    assert page.index('id="transcript-notice"') < page.index('<ol id="transcript"')

    # No line is marked.
    lines = client.get(reverse("segments", args=[recording.pk])).json()["segments"]
    assert {str(one["doubt"]) for one in lines} == {"None"}

    rows = dict(client.get(reverse("details", args=[recording.pk])).json()["rows"])
    assert rows["Doubtful words"] == (
        "Audio not clear: 60 of 120 words could not be matched to the sound"
    )

    text = exports.plain_text(recording)
    head, _, body = text.partition("\r\n\r\n")
    assert BANNER in head and doubt.REPEAT_LEGEND not in head
    assert "not clear" not in body and "shown once" not in body


@pytest.mark.django_db
def test_exactly_half_of_exactly_a_hundred_words_is_unclear(person):
    assert doubt.counts(a_talk(person, 100, 50)) is not None
    assert doubt.counts(a_talk(person, 100, 49)) is None


@pytest.mark.django_db
def test_correcting_a_line_does_not_move_the_count(person):
    # A Correction changes a line's text and leaves its word list, so a
    # Transcript somebody has worked through neither gains nor loses the
    # banner by it.
    transcript = a_talk(person, 120, 60)
    before = doubt.counts(transcript)
    for segment in transcript.segments.all()[:6]:
        segment.text = "Put right."
        segment.corrected = True
        segment.save(update_fields=["text", "corrected"])
    assert doubt.counts(transcript) == before

    clear = a_talk(person, 120, 20)
    for segment in clear.segments.all()[:11]:
        segment.text = "Put right."
        segment.corrected = True
        segment.save(update_fields=["text", "corrected"])
    assert doubt.counts(clear) is None


# A Recording the catch acted on -----------------------------------------------


@pytest.mark.django_db
def test_a_badly_hit_recording_has_its_banner_its_repeat_and_its_row(client, person):
    transcript = badly_hit(person)
    recording = transcript.recording
    assert doubt.counts(transcript) == {
        "repeats": 1,
        "left_out": 1680,
        "unplaced": 7,
        "words": 23,
    }
    assert doubt.notice(transcript) == BANNER_AFTER_REPEATS

    sign_in(client, person)
    page = page_of(client, recording)
    assert (
        "<p><b>Audio not clear.</b> "
        + BANNER_AFTER_REPEATS[len("Audio not clear. ") :]
        + "</p></div>"
    ) in page
    assert page.index('id="doubt-notice"') < page.index('id="cast"')

    # The Repeat keeps its mark; the lines of an unclear piece have none.
    lines = client.get(reverse("segments", args=[recording.pk])).json()["segments"]
    assert [one["doubt"] for one in lines] == [
        None,
        None,
        None,
        {"repeated": 9},
        None,
        None,
    ]

    rows = dict(client.get(reverse("details", args=[recording.pk])).json()["rows"])
    assert rows["Doubtful words"] == (
        "1 repeat shown once (1,680 words left out); "
        "audio not clear: 7 of 23 words could not be matched to the sound"
    )


def test_the_banner_and_the_row_count_in_plain_words():
    class Hit:
        def __init__(self, **used):
            self.provenance = {"1": {"settings_used": {"repeats_caught": True, **used}}}

    many = Hit(repeats_shown_once=37, words_left_out=1680, pieces_unclear=53)
    assert doubt.notice(many) == (
        "Audio not clear. Words in this transcript may be wrong or missing. "
        "The recogniser also repeated itself in 37 places; each is shown once. "
        "Listen to the recording before relying on any line. If a clearer copy "
        "of the recording exists, upload that one."
    )
    # Where the lines cannot be counted the row says less, never a wrong sum.
    assert doubt.details(many) == (
        "37 repeats shown once (1,680 words left out); audio not clear"
    )
    one = Hit(repeats_shown_once=1, words_left_out=1)
    assert "repeated itself in 1 place; it is shown once." in doubt.notice(one)
    assert (
        doubt.details(one) == "1 repeat shown once (1 word left out); audio not clear"
    )
    # The app never says what it cannot know.
    assert "music" not in doubt.notice(many).lower()


def test_two_sides_are_summed_and_only_a_repeat_marks_a_line():
    class Line:
        def __init__(self, pk, side_id, doubt):
            self.pk, self.side_id, self.doubt = pk, side_id, doubt

    marks = doubt.marks(
        [
            Line(1, 10, {"unclear": True, "piece": 0}),
            Line(2, 20, {"unclear": True, "piece": 0}),
            Line(3, 10, {"repeated": 6, "unclear": True, "piece": 0}),
            Line(4, 10, None),
            Line(5, 10, {"repeated": 4, "piece": 1}),
        ]
    )
    assert marks == {3: {"repeated": 6}, 5: {"repeated": 4}}

    class Both:
        provenance = {
            "1": {"settings_used": {**CAUGHT}},
            "2": {"settings_used": {**CAUGHT, "repeats_shown_once": 4}},
            "3": {"settings_used": {**LEFT_ALONE, "repeats_shown_once": 99}},
        }

    assert doubt.counts(Both()) == {
        "repeats": 5,
        "left_out": 3360,
        "unplaced": 0,
        "words": 0,
    }


# The exports ------------------------------------------------------------------


@pytest.mark.django_db
def test_the_text_export_says_it_once_and_marks_only_the_repeat(person):
    transcript = badly_hit(person)
    text = exports.plain_text(transcript.recording)
    head, _, body = text.partition("\r\n\r\n")
    assert BANNER_AFTER_REPEATS in head and doubt.REPEAT_LEGEND in head
    assert body.split("\r\n")[:6] == [
        "[00:00:01] Good evening.",
        "[00:00:46] Something about the weather",
        "[00:00:50] and the road ahead",
        "[00:01:00] Coming up after the break. (repeated 9 times, shown once)",
        "[00:01:31] More of the same",
        "[00:02:20] Unit four, go ahead.",
    ]
    assert "(audio not clear)" not in text


@pytest.mark.django_db
def test_the_word_export_says_it_once_and_marks_only_the_repeat(person):
    from docx import Document

    transcript = badly_hit(person)
    Segment.objects.filter(transcript=transcript).update(speaker="Speaker 1")
    document = Document(io.BytesIO(exports.word(transcript.recording, "reader")))
    said = [one.text for one in document.paragraphs]
    assert BANNER_AFTER_REPEATS in said and doubt.REPEAT_LEGEND in said
    assert "[00:00:46]  SPEAKER 1: Something about the weather" in said
    assert (
        "[00:01:00]  SPEAKER 1: Coming up after the break. "
        "(repeated 9 times, shown once)"
    ) in said
    assert "[00:02:20]  SPEAKER 1: Unit four, go ahead." in said
    assert not [one for one in said if "(audio not clear)" in one]
    record = {
        row.cells[0].text: row.cells[1].text
        for table in document.tables
        for row in table.rows
        if len(row.cells) >= 2
    }
    assert record["Doubtful words"].startswith("1 repeat shown once (1,680 words")
    assert record["Doubtful words"].endswith("could not be matched to the sound")


@pytest.mark.django_db
def test_captions_carry_the_words_and_no_mark(person):
    transcript = badly_hit(person)
    captions = exports.srt(transcript.recording)
    assert "Coming up after the break." in captions
    assert "not clear" not in captions and "shown once" not in captions


# The words --------------------------------------------------------------------


def test_the_words_on_the_page_are_the_apps_own():
    script = (ROOT / "app" / "static" / "viewer.js").read_text(encoding="utf-8")
    before, _, after = doubt.REPEAT_WORDS.partition("{times}")
    assert f'"{before}" + segment.doubt.repeated + "{after}"' in script
    # No line is marked for unclear audio (v1.299.0): neither the words nor
    # the dotted rule is left in the page's script or its stylesheet.
    assert "words uncertain" not in script and '"unclear"' not in script
    styles = (ROOT / "app" / "static" / "app.css").read_text(encoding="utf-8")
    assert ".seg.unclear" not in styles
    # The banner stays, and the speakers stay under it.
    assert ".read .doubt-banner { position: sticky; top: 0;" in styles
    assert ".read .doubt-banner ~ .cast { top: var(--doubt-banner, 0px); }" in styles
    assert '"--doubt-banner"' in script
    # It has no button: nothing in the page closes it.
    page = (ROOT / "app" / "templates" / "viewer.html").read_text(encoding="utf-8")
    banner = page[page.index('id="doubt-notice"') :]
    assert "<button" not in banner[: banner.index("</div>")]


def test_the_documents_carry_the_words():
    glossary = (ROOT / "CONTEXT.md").read_text(encoding="utf-8")
    assert "**Doubtful words**:" in glossary
    assert doubt.BANNER_HEAD in glossary and doubt.BANNER_LISTEN in glossary
    spec = (ROOT / "docs" / "spec" / "SPEC-PHASE-1.md").read_text(encoding="utf-8")
    assert "### Doubtful words" in spec
    assert "Over a quarter" in spec
    assert "half or more of the words the recogniser wrote" in spec
    assert doubt.BANNER_WORDS in spec and doubt.BANNER_LISTEN in spec
    guide = (ROOT / "docs" / "user-guide.md").read_text(encoding="utf-8")
    assert doubt.BANNER_WORDS in guide and doubt.BANNER_LISTEN in guide
    contract = (ROOT / "docs" / "whisperx-api.md").read_text(encoding="utf-8")
    for key in (
        "repeat_share",
        "repeats_caught",
        "repeats_shown_once",
        "words_left_out",
        "pieces_unclear",
        "words_unlengthed",
    ):
        assert f"{key}`" in contract
    note = (ROOT / "docs" / "research" / "doubtful-words.md").read_text(
        encoding="utf-8"
    )
    assert "## The second line" in note
    assert "NOT_CLEAR_SHARE" in note and doubt.NOT_CLEAR_SHARE == 0.5
    assert doubt.NOT_CLEAR_LEAST_WORDS == 100


# Repeats in one stretch (v1.319.0, service 0.12.0) ---------------------------

STRETCH = {
    "repeat_share": 0.1291,
    "repeats_caught": False,
    "repeats_shown_once": 2,
    "repeats_faster_than_speech": 2,
    "words_left_out": 345,
    "pieces_unclear": 0,
    "words_unlengthed": 3,
}


def test_a_repeat_in_one_stretch_puts_the_banner_and_its_sentence_there():
    class Long:
        provenance = {"1": {"settings_used": {**STRETCH}}}

    assert doubt.counts(Long()) == {
        "repeats": 2,
        "left_out": 345,
        "unplaced": 0,
        "words": 0,
    }
    assert doubt.notice(Long()) == (
        "Audio not clear. Words in this transcript may be wrong or missing. "
        "The recogniser also repeated itself in 2 places; each is shown once. "
        "Listen to the recording before relying on any line. If a clearer copy "
        "of the recording exists, upload that one."
    )
    assert doubt.details(Long()) == (
        "2 repeats shown once (345 words left out); audio not clear"
    )


def test_a_run_with_no_fast_repeat_still_shows_nothing():
    class Plain:
        provenance = {
            "1": {"settings_used": {**LEFT_ALONE, "repeats_faster_than_speech": 0}}
        }

    assert doubt.counts(Plain()) is None and doubt.banner(Plain()) is None


def test_a_stretch_on_one_side_is_summed_with_a_badly_hit_other():
    class Both:
        provenance = {
            "1": {"settings_used": {**CAUGHT}},
            "2": {"settings_used": {**STRETCH}},
        }

    found = doubt.counts(Both())
    assert found["repeats"] == 3 and found["left_out"] == 2025


def test_the_documents_carry_the_second_rule():
    spec = (ROOT / "docs" / "spec" / "SPEC-PHASE-1.md").read_text(encoding="utf-8")
    assert "**Repeats in one stretch (v1.319.0, service 0.12.0;" in spec
    assert "in a piece written at six words a second or faster" in spec
    contract = (ROOT / "docs" / "whisperx-api.md").read_text(encoding="utf-8")
    assert "repeats_faster_than_speech`" in contract
    assert "- 2026-12-29, **service 0.12.0** (v1.319.0" in contract
    assert "- 2026-12-29, **service 0.12.1** (v1.319.1)" in contract
    assert "repeats_ten_or_more`" in contract
    note = (ROOT / "docs" / "research" / "doubtful-words.md").read_text(
        encoding="utf-8"
    )
    assert "## The third line" in note
    assert "FASTER_LEAST_TIMES" in note and "FASTER_WORDS_A_SECOND" in note
    assert "## The third line measured anew" in note
    assert "FASTER_LEAST_SECONDS" in note

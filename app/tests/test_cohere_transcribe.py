"""Phase 1 chapter 7, Cohere Transcribe writes uploads (ADR 0035; v1.320.0).

The rules checked here: the Panel's row Recogniser for uploads, Cohere
Transcribe as shipped, with the drawing's words; an upload is sent to the
model the row holds and a recording made in the app to Whisper; a language
chosen outside the model's fourteen goes to Whisper; a Second reading is
asked for under Qwen3-ASR alone and its switch is greyed with its reason;
the levels are asked for on a call with two Sides; the box names whichever
model writes uploads; the Vocabulary says where its names are not used; a
Run Cohere Transcribe wrote is judged by the words it was unsure of and
never by the catch; a line heard on both Sides is shown on the louder one,
kept, and counted in a pill; the English of such a Transcript is the chat
engine's; the Details, the notices and the Status page name the model; the
clock re-read does not run; the documents carry it.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from core import (
    clock_check,
    doubt,
    engine,
    exports,
    louder_side,
    panel,
    queue,
    settings_store,
    status_summary,
    translation,
    uploads,
    whisperx,
)
from core.jobs import Job, Run
from core.models import LoginSession, User
from core.recordings import Batch, MediaState, Recording, Side
from django.urls import reverse

PASSWORD = "a-long-enough-password"
ROOT = Path(__file__).resolve().parent.parent.parent

COHERE = "cohere-transcribe"
QWEN = "qwen3-asr"


@pytest.fixture
def person(db):
    return User.objects.create_local_admin("asker", PASSWORD)


def sign_in(client, person) -> None:
    client.force_login(person)
    LoginSession.objects.create(user=person, session_key=client.session.session_key)


def a_recording(person, **fields) -> Recording:
    return Recording.objects.create(
        batch=Batch.objects.create(user=person),
        user=person,
        title="a stop",
        original_filename="a-stop.mp4",
        media_state=MediaState.READY,
        **fields,
    )


def a_run(person, **fields) -> Run:
    recording = a_recording(person, **fields)
    side = Side.objects.create(recording=recording, number=1)
    job = Job.objects.create(recording=recording, batch=recording.batch)
    return Run.objects.create(job=job, side=side)


def set_back() -> None:
    settings_store.set_to("upload_recogniser", "Qwen3-ASR")


def flat(page: str) -> str:
    return " ".join(page.split())


# The setting ----------------------------------------------------------------------


@pytest.mark.django_db
def test_the_row_is_cohere_transcribe_as_shipped_and_goes_back_to_qwen():
    known = settings_store.definition("upload_recogniser")
    assert known.name == "Recogniser for uploads"
    assert known.page == settings_store.TRANSCRIPTION
    assert known.group == "What can be changed: uploads only"
    assert known.kind == settings_store.CHOICE
    assert known.choices == ("Cohere Transcribe", "Qwen3-ASR")
    assert known.default == "Cohere Transcribe"
    # The words are the drawing's.
    assert known.what_it_does == (
        "The model that writes the words of an uploaded recording. Cohere "
        "Transcribe is the one to use. Qwen3-ASR is the model this app used "
        "before; choose it to go back if something is wrong. Whichever is "
        "chosen, Qwen3-ASR writes an upload sent with Translate to English "
        'and "Not sure". Recordings made in the app are not affected: '
        "Whisper writes those."
    )
    assert known.when_changed == (
        "Applies to recordings transcribed from now on. A recording already "
        "transcribed keeps its transcript; Process again uses the model "
        "chosen here."
    )
    # An office that upgrades and touches nothing: the upgrade is the switch.
    assert settings_store.recogniser() == COHERE
    assert settings_store.recogniser_name() == "Cohere Transcribe"
    set_back()
    assert settings_store.recogniser() == QWEN
    assert settings_store.recogniser_name() == "Qwen3-ASR"
    # The old key, retired in v1.270.0, is still no setting and is not read.
    with pytest.raises(KeyError):
        settings_store.definition("recogniser")
    # It stands above Second reading, in the same group.
    keys = [
        one.key for one in settings_store.page_settings(settings_store.TRANSCRIPTION)
    ]
    assert keys.index("upload_recogniser") + 1 == keys.index("second_reading")


def test_the_app_carries_the_fourteen_languages_the_service_does():
    service = (ROOT / "whisperx-service" / "service" / "recognising.py").read_text(
        encoding="utf-8"
    )
    listed = service.split("COHERE_LANGUAGES = ", 1)[1].split(")", 1)[0]
    assert len(settings_store.COHERE_LANGUAGES) == 14
    for code in settings_store.COHERE_LANGUAGES:
        assert f'"{code}"' in listed, code
    assert listed.count('"') == 28


# What the service is asked ----------------------------------------------------------


@pytest.mark.django_db
def test_an_upload_goes_to_the_model_the_row_holds(person):
    asked = queue.request_for(a_run(person, translate=True, spoken_language="es"))
    # Neither of an upload's two writes English: the recording is transcribed
    # in the language spoken, and the mixed rule is not sent.
    assert asked["recogniser"] == COHERE and asked["task"] == "transcribe"
    assert asked["language"] == "es" and "translate_if_mixed" not in asked
    # The Vocabulary is sent as before; the service says it used none.
    settings_store.set_to("office_vocabulary", "Whitfield")
    assert queue.request_for(a_run(person))["vocabulary"] == ["Whitfield"]

    set_back()
    asked = queue.request_for(a_run(person, translate=True))
    assert asked["recogniser"] == QWEN and asked["task"] == "transcribe"

    # A recording made in the app is Whisper's, whatever the row holds.
    for _ in range(2):
        live = a_run(person, live={"started": "2026-12-30T09:00:00"}, translate=True)
        asked = queue.request_for(live)
        assert asked["recogniser"] == "whisper"
        assert asked["task"] == "translate_if_needed"
        settings_store.set_to("upload_recogniser", "Cohere Transcribe")


@pytest.mark.django_db
def test_a_language_chosen_outside_the_fourteen_goes_to_whisper(person):
    for known in ("en", "es", "vi"):
        asked = queue.request_for(a_run(person, spoken_language=known))
        assert asked["recogniser"] == COHERE and asked["language"] == known
    # Transcribed, and translated where English was asked for, as a recording
    # made in the app is.
    asked = queue.request_for(a_run(person, spoken_language="ru", translate=True))
    assert asked["recogniser"] == "whisper"
    assert asked["task"] == "translate_if_needed" and asked["language"] == "ru"
    assert "side_levels" not in asked and "second_reading" not in asked
    # With no language named and no English asked, Cohere Transcribe
    # writes it, told nothing.
    assert queue.request_for(a_run(person))["recogniser"] == COHERE
    # Qwen3-ASR is sent whatever was chosen, as before.
    set_back()
    asked = queue.request_for(a_run(person, spoken_language="ru"))
    assert asked["recogniser"] == QWEN


@pytest.mark.django_db
def test_a_second_reading_is_asked_for_under_qwen_alone(person):
    settings_store.set_to("second_reading", True)
    asked = queue.request_for(a_run(person))
    assert asked["recogniser"] == COHERE and "second_reading" not in asked
    known = settings_store.definition("second_reading")
    # Open again from v1.320.1 (greyed in v1.320.0): Qwen3-ASR writes an
    # upload sent with Translate to English and no language chosen whatever
    # the row holds, and the reading is made for those.
    assert settings_store.greyed_because(known) == ""
    asked = queue.request_for(a_run(person, translate=True))
    assert asked["recogniser"] == QWEN and asked["second_reading"] is True
    set_back()
    assert settings_store.greyed_because(known) == ""
    assert queue.request_for(a_run(person))["second_reading"] is True


@pytest.mark.django_db
def test_the_levels_are_asked_for_on_a_call_with_two_sides(person):
    call = queue.request_for(a_run(person, is_two_channel_call=True))
    assert call["recogniser"] == COHERE and call["side_levels"] is True
    assert "side_levels" not in queue.request_for(a_run(person))
    set_back()
    assert "side_levels" not in queue.request_for(
        a_run(person, is_two_channel_call=True)
    )


# The pages ----------------------------------------------------------------------------


@pytest.mark.django_db
def test_the_panel_names_the_model_and_says_what_qwen_still_writes(client, person):
    sign_in(client, person)
    url = reverse("panel-settings", args=[settings_store.TRANSCRIPTION])
    page = flat(client.get(url).content.decode())
    assert (
        "<dt>Uploads</dt> <dd><b>Cohere Transcribe</b> "
        '<span class="muted small">writes the words of a recording '
        "uploaded, in the language spoken. Which model writes uploads is a "
        "setting below. Qwen3-ASR writes an upload sent with Translate to "
        "English and &quot;Not sure&quot;, because it can say which language "
        "it heard.</span></dd>" in page
    )
    assert (
        "Whichever is chosen, Qwen3-ASR writes an upload sent with Translate "
        "to English and &quot;Not sure&quot;." in page
    )
    assert 'id="row-upload_recogniser"' in page
    assert "<b>Recogniser for uploads</b>" in page
    assert (
        '<option value="Cohere Transcribe" selected>Cohere Transcribe</option>' in page
    )
    assert '<option value="Qwen3-ASR">Qwen3-ASR</option>' in page
    order = [
        page.index(marker)
        for marker in (
            'id="row-office_vocabulary"',
            "What can be changed: uploads only</h2>",
            'id="row-upload_recogniser"',
            'id="row-second_reading"',
            'id="row-model"',
        )
    ]
    assert order == sorted(order)
    # Second reading: open again (v1.320.1), and says whose uploads it is for.
    assert "Used only while Recogniser for uploads" not in page
    assert 'id="second_reading" name="second_reading" disabled' not in page
    assert "It applies to the uploads Qwen3-ASR writes." in page
    # The Office Vocabulary says where its names are not used.
    assert (
        "the office&#x27;s list gives way first. Cohere Transcribe does not "
        "use these names; they still help recordings made in the app and the "
        "uploads Qwen3-ASR writes." in page
    )

    set_back()
    page = flat(client.get(url).content.decode())
    assert (
        "<dt>Uploads</dt> <dd><b>Qwen3-ASR</b> "
        '<span class="muted small">writes the words of a recording '
        "uploaded, in the language spoken. Which model writes uploads is a "
        "setting below.</span></dd>" in page
    )
    assert '<option value="Qwen3-ASR" selected>Qwen3-ASR</option>' in page
    assert "Used only while Recogniser for uploads" not in page
    assert 'id="second_reading" name="second_reading" disabled' not in page
    assert "Cohere Transcribe does not use these names" not in page
    # The other three lines of the box never change.
    assert [what for what, _, _ in panel.how_transcribed()] == [
        "Uploads",
        "Recordings made in the app",
        "Speakers",
        "Translation to English",
    ]


@pytest.mark.django_db
def test_the_upload_pages_say_the_vocabulary_is_not_used(client, person, monkeypatch):
    monkeypatch.setattr(whisperx, "is_alive", lambda *a, **k: True)
    monkeypatch.setattr(uploads, "free_disk_bytes", lambda: 10**15)
    monkeypatch.setattr(engine, "configured", lambda: False)
    sign_in(client, person)
    unused = (
        "Not used for most uploads: the model that writes them does not take "
        "a list of names. What you type is kept with the recording."
    )
    for name in ("upload", "bulk"):
        page = flat(client.get(reverse(name)).content.decode())
        # The box stays, so what a person types is kept with the Batch.
        assert 'id="vocabulary"' in page, name
        assert unused in page, name
        assert "Office names are added automatically." not in page, name
        # Translate to English is the chat engine's under either of the two.
        assert 'id="translate" disabled' in page, name
        assert "Under the Cohere Transcribe recogniser the English" in page, name
    set_back()
    for name in ("upload", "bulk"):
        page = flat(client.get(reverse(name)).content.decode())
        assert unused not in page, name
        assert "Office names are added automatically." in page, name
        assert "Under the Qwen3-ASR recogniser the English" in page, name


# Audio not clear -------------------------------------------------------------------


def line(start: float, text: str, **more) -> dict:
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


def used_by_cohere(**counts) -> dict:
    return {
        "recogniser": COHERE,
        "model": "cohere-transcribe-2.0",
        "recogniser_version": "e7a14c47621a",
        "task_run": "transcribe",
        "pieces": 4,
        "piece_seconds": 45.0,
        "pieces_read_again": 0,
        "repeats_ten_or_more": 0,
        "repeat_share": 0.0,
        "repeats_caught": False,
        "words_unlengthed": 0,
        "words_written": 0,
        "words_unsure": 0,
        **counts,
    }


def a_transcript(person, used: dict, lines: list[dict] | None = None, **fields):
    recording = a_recording(person, **fields)
    side = Side.objects.create(recording=recording, number=1)
    job = Job.objects.create(recording=recording, batch=recording.batch)
    run = Run.objects.create(job=job, side=side)
    result = {
        "language": {"detected": "en", "probability": None},
        "word_timestamps": {"present": True, "reason": None},
        "segments": lines or [line(1.0, "Good evening."), line(4.0, "Go ahead.")],
        "settings_used": used,
        "service": {"version": "0.13.0"},
    }
    return queue._store(job, {run.pk: result})


@pytest.mark.django_db
def test_a_twentieth_of_the_words_unsure_on_a_hundred_words_is_not_clear(person):
    marked = a_transcript(person, used_by_cohere(words_written=8310, words_unsure=1204))
    assert doubt.counts(marked) == {
        "repeats": 0,
        "left_out": 0,
        "unplaced": 0,
        "words": 0,
        "unsure": 1204,
        "unsure_of": 8310,
    }
    # The banner's words do not change, and no sentence about Repeats.
    assert doubt.notice(marked) == (
        "Audio not clear. Words in this transcript may be wrong or missing. "
        "Listen to the recording before relying on any line. If a clearer copy "
        "of the recording exists, upload that one."
    )
    assert doubt.details(marked) == (
        "Audio not clear: the recogniser was unsure of 1,204 of 8,310 words"
    )
    assert not marked.segments.exclude(doubt=None).exists()

    # Exactly a twentieth, on exactly a hundred words, is the line.
    at_the_line = a_transcript(
        person, used_by_cohere(words_written=100, words_unsure=5)
    )
    assert doubt.banner(at_the_line) is not None
    under = a_transcript(person, used_by_cohere(words_written=100, words_unsure=4))
    assert doubt.counts(under) is None and doubt.details(under) == ""
    short = a_transcript(person, used_by_cohere(words_written=99, words_unsure=99))
    assert doubt.counts(short) is None and doubt.banner(short) is None


@pytest.mark.django_db
def test_neither_of_qwens_grounds_is_read_on_a_run_cohere_transcribe_wrote(person):
    # Figures no such Run reports, and a loop the setting did not end: none of
    # them marks anything, because the catch does not run on it.
    told = used_by_cohere(
        words_written=400,
        words_unsure=0,
        words_unlengthed=400,
        repeat_share=0.6,
        repeats_ten_or_more=3,
        repeats_shown_once=3,
        words_left_out=200,
    )
    lines = [line(index * 5.0, " ".join(["word"] * 10)) for index in range(40)]
    transcript = a_transcript(person, told, lines)
    assert doubt.counts(transcript) is None and doubt.notice(transcript) == ""
    # A Run Qwen3-ASR wrote is judged exactly as it was.
    by_qwen = a_transcript(
        person,
        {
            "recogniser": QWEN,
            "model": "qwen3-asr-1.7b",
            "repeats_caught": False,
            "words_unlengthed": 250,
        },
        lines,
    )
    assert doubt.details(by_qwen) == (
        "Audio not clear: 250 of 400 words could not be matched to the sound"
    )


@pytest.mark.django_db
def test_the_page_shows_the_banner_and_the_details_row(client, person):
    transcript = a_transcript(
        person, used_by_cohere(words_written=8310, words_unsure=1204)
    )
    sign_in(client, person)
    page = flat(
        client.get(reverse("viewer", args=[transcript.recording.pk])).content.decode()
    )
    assert "<b>Audio not clear.</b>" in page
    assert "repeated itself" not in page
    rows = dict(
        client.get(reverse("details", args=[transcript.recording.pk])).json()["rows"]
    )
    assert rows["Doubtful words"] == (
        "Audio not clear: the recogniser was unsure of 1,204 of 8,310 words"
    )
    assert rows["Recogniser"] == "Cohere Transcribe 2.0 (e7a14c47)"
    assert rows["Pieces"] == (
        "4 pieces of about 45 s, the lines built from the model's own word "
        "times; 0 pieces read again"
    )


# What names the model ----------------------------------------------------------------


def test_the_words_for_the_model():
    used = used_by_cohere(pieces=1, pieces_read_again=1)
    assert exports.recogniser_words(used) == "Cohere Transcribe 2.0 (e7a14c47)"
    assert exports.recogniser_words({**used, "recogniser_version": ""}) == (
        "Cohere Transcribe 2.0"
    )
    assert exports.pieces_words(used) == (
        "1 piece of about 45 s, the lines built from the model's own word "
        "times; 1 piece read again"
    )


@pytest.mark.django_db
def test_the_notices_name_the_model_and_the_clock_is_not_read_again(person):
    transcript = a_transcript(person, used_by_cohere(words_written=4))
    assert exports.recogniser_of(transcript) == COHERE
    assert exports.recogniser_name(transcript) == "Cohere Transcribe 2.0"
    assert exports.engine_of(transcript) == "Cohere Transcribe 2.0 (e7a14c47)"
    filled = exports._fill_models("Written by {model}.", transcript)
    assert filled == "Written by Cohere Transcribe 2.0."
    source = Path(clock_check.__file__).read_text(encoding="utf-8")
    assert 'by_whisper = which == "whisper"' in source
    assert '"why": f"the {which} recogniser timed every word"' in source


def test_the_status_summary_names_whichever_model_writes_uploads():
    # The summary reads nothing itself: the page tells it which model the
    # Panel's row holds (tests/test_status_one_line.py has the rule).
    source = Path(status_summary.__file__).read_text(encoding="utf-8")
    assert 'uploads = told.get("upload_recogniser") or UPLOADS_BEFORE' in source
    assert "settings_store" not in source
    script = (ROOT / "app" / "static" / "panel-status.js").read_text(encoding="utf-8")
    assert "model(uploads.name, service.recognisers[uploads.key]," in script
    assert (
        '"Uploads wait for it, and fail after half an hour.", uploads.container)'
        in (script)
    )
    compose = (ROOT / "whisperx-service" / "compose.yaml").read_text(encoding="utf-8")
    assert "\n  cohere:" in compose and "\n  recogniser:" in compose


@pytest.mark.django_db
def test_the_status_page_is_told_which_model_writes_uploads(
    client, person, monkeypatch
):
    monkeypatch.setenv("COMPOSE_PROFILES", "transcription")
    monkeypatch.setattr(whisperx, "is_alive", lambda lane="": True)
    monkeypatch.setattr(
        whisperx,
        "status",
        lambda lane="", timeout=None: {
            "recognisers": {"whisper": True, QWEN: True, COHERE: False},
            "diarizers": {"nemotron": True, "voices": True},
            "queue": {"length": 0, "audio_minutes": 0},
        },
    )
    person.is_local = True
    person.admin_flag = True
    person.save()
    sign_in(client, person)
    told = client.get(reverse("panel-status-lines")).json()
    assert told["upload_recogniser"] == {
        "key": COHERE,
        "name": "Cohere Transcribe",
        "container": "cohere",
    }
    # The model for an upload sent with Translate to English and no language
    # chosen (v1.320.1), where it is not the one above.
    assert told["translate_recogniser"] == {
        "key": QWEN,
        "name": "Qwen3-ASR",
        "container": "recogniser",
    }
    set_back()
    told = client.get(reverse("panel-status-lines")).json()
    assert told["upload_recogniser"] == {
        "key": QWEN,
        "name": "Qwen3-ASR",
        "container": "recogniser",
    }
    assert told["translate_recogniser"] is None


# Translation ------------------------------------------------------------------


@pytest.mark.django_db
def test_the_english_of_such_a_transcript_is_the_chat_engines(person):
    asked_for = a_transcript(person, used_by_cohere(), translate=True)
    assert translation.as_spoken(asked_for) and translation.by_engine(asked_for)
    not_asked = a_transcript(person, used_by_cohere())
    assert translation.as_spoken(not_asked) and not translation.by_engine(not_asked)
    # Asked of Cohere Transcribe and written by Whisper, for a language found
    # that the model does not know: transcribed and not translated, so the
    # English is the engine's there too.
    passed_on = a_transcript(
        person,
        {
            "recogniser": "whisper",
            "model": "large-v3-turbo",
            "task_run": "transcribe",
            "recogniser_asked": COHERE,
            "recogniser_reason": "language_not_known",
        },
        translate=True,
    )
    assert exports.recogniser_of(passed_on) == "whisper"
    assert translation.by_engine(passed_on)
    # A recording Whisper was asked for is as it was.
    whispers = a_transcript(
        person, {"recogniser": "whisper", "model": "large-v3-turbo"}, translate=True
    )
    assert not translation.as_spoken(whispers) and not translation.by_engine(whispers)
    assert not translation.as_spoken(None)


# A call with two Sides --------------------------------------------------------------


class Line:
    """Just enough of a Segment for the rule."""

    def __init__(self, side, start, text, seconds=3.0):
        self.side_id = side
        self.start = start
        self.end = start + seconds
        self.text = text
        gap = seconds / max(1, len(text.split()))
        self.words = [
            {"word": word, "start": start + at * gap, "end": start + (at + 1) * gap}
            for at, word in enumerate(text.split())
        ]
        self.speaker = f"Side {side}"
        self.same_as_other_side = False


class Call:
    is_two_channel_call = True


def levels(*spans, seconds=60, quiet=-50.0) -> dict:
    """A Side's levels as the service reports them: `quiet` throughout but
    for the spans given as (start, end, dB)."""
    figures = [quiet] * (seconds * 10)
    for start, end, db in spans:
        for at in range(int(start * 10), int(end * 10)):
            figures[at] = db
    return {"step_seconds": 0.1, "db": figures}


def result(side_levels: dict | None, recogniser: str = COHERE) -> dict:
    told = {"settings_used": {"recogniser": recogniser}}
    if side_levels is not None:
        told["levels"] = side_levels
    return told


SAID = "I told him to wait by the front door."


def test_the_level_of_a_span_is_read_from_the_runs_figures():
    told = levels((10, 13, -20.0))
    assert louder_side.level(told, 10.0, 13.0) == pytest.approx(-20.0, abs=0.01)
    assert louder_side.level(told, 20.0, 23.0) == pytest.approx(-50.0, abs=0.01)
    # Half loud and half quiet is three decibels under the loud half.
    assert louder_side.level(told, 7.0, 13.0) == pytest.approx(-23.0, abs=0.05)
    # Past the end, and with no figures, it is silence.
    assert louder_side.level(told, 70.0, 73.0) == -120.0
    assert louder_side.level({}, 1.0, 2.0) == -120.0
    assert louder_side.level({"step_seconds": 0.1, "db": []}, 1.0, 2.0) == -120.0


def test_a_line_heard_on_both_sides_is_shown_on_the_louder_one():
    spoken = Line(1, 10.0, SAID)
    leaked = Line(2, 10.2, SAID)
    own = Line(2, 20.0, "Okay, I will be there soon.")
    lines = [spoken, leaked, own]
    told = louder_side.mark(
        Call(),
        lines,
        {
            1: result(levels((10, 14, -20.0))),
            2: result(levels((10, 14, -32.0), (20, 23, -20.0))),
        },
    )
    assert told == {"lines": 1, "heard_on_both": 2, "louder_by_db": 3.0}
    assert leaked.same_as_other_side is True
    # The louder Side's line stays, under its own Speaker.
    assert spoken.same_as_other_side is False and spoken.speaker == "Side 1"
    assert own.same_as_other_side is False
    # Nothing is removed.
    assert len(lines) == 3


def test_within_three_decibels_both_lines_stay():
    first, second = Line(1, 10.0, SAID), Line(2, 10.2, SAID)
    told = louder_side.mark(
        Call(),
        [first, second],
        {1: result(levels((10, 14, -20.0))), 2: result(levels((10, 14, -22.5)))},
    )
    assert told["lines"] == 0 and told["heard_on_both"] == 2
    assert not first.same_as_other_side and not second.same_as_other_side
    # At three exactly, the line goes.
    first, second = Line(1, 10.0, SAID), Line(2, 10.0, SAID)
    told = louder_side.mark(
        Call(),
        [first, second],
        {1: result(levels((10, 14, -20.0))), 2: result(levels((10, 14, -23.0)))},
    )
    assert told["lines"] == 1 and second.same_as_other_side


def test_what_was_not_heard_on_both_sides_is_never_touched():
    loud = {1: result(levels((0, 60, -20.0))), 2: result(levels((0, 60, -45.0)))}
    # A short answer, however quiet its Side.
    short = [Line(1, 10.0, "Yeah, okay."), Line(2, 10.1, "Yeah, okay.")]
    assert louder_side.mark(Call(), short, loud)["heard_on_both"] == 0
    # The same words at another moment.
    apart = [Line(1, 10.0, SAID), Line(2, 30.0, SAID)]
    assert louder_side.mark(Call(), apart, loud)["heard_on_both"] == 0
    # Under four fifths of the line's words on the other Side.
    partly = [
        Line(1, 10.0, "I told him to wait by the front door then."),
        Line(2, 10.0, "I told him nothing about any of that at all."),
    ]
    assert louder_side.mark(Call(), partly, loud)["heard_on_both"] == 0
    assert not any(one.same_as_other_side for one in short + apart + partly)


def test_the_rule_runs_only_on_a_call_cohere_transcribe_wrote_with_levels():
    def a_pair():
        return [Line(1, 10.0, SAID), Line(2, 10.2, SAID)]

    both = {1: result(levels((10, 14, -20.0))), 2: result(levels((10, 14, -40.0)))}

    class NotACall:
        is_two_channel_call = False

    for recording, results in (
        (NotACall(), both),
        (Call(), {1: both[1]}),
        (Call(), {1: both[1], 2: result(levels((10, 14, -40.0)), QWEN)}),
        (Call(), {1: both[1], 2: result(None)}),
        (Call(), {1: both[1], 2: result({"step_seconds": 0.1, "db": []})}),
    ):
        lines = a_pair()
        assert louder_side.mark(recording, lines, results) is None
        assert not any(one.same_as_other_side for one in lines)


def test_the_apps_own_rule_looks_only_at_the_lines_still_shown():
    from tests.test_both_sides import PREAMBLE, Recording, Segment

    lines = []
    for at, words in enumerate(PREAMBLE):
        lines += [Segment(1, at * 6.0, words), Segment(2, at * 6.0 + 0.2, words)]
    # One of Side 2's copies was already shown on Side 1 alone.
    lines[1].same_as_other_side = True
    assert queue._the_stretch_on_both_sides(lines, Recording()) == len(PREAMBLE) - 1
    assert lines[0].speaker == "Side 1"
    assert lines[2].speaker == "Side 1 and Side 2"


@pytest.mark.django_db
def test_a_call_is_stored_with_its_quieter_copies_kept_and_out_of_the_reading(
    client, person
):
    recording = a_recording(person, is_two_channel_call=True)
    job = Job.objects.create(recording=recording, batch=recording.batch)
    runs = [
        Run.objects.create(
            job=job, side=Side.objects.create(recording=recording, number=number)
        )
        for number in (1, 2)
    ]

    def a_result(lines, side_levels):
        return {
            "language": {"detected": "en"},
            "word_timestamps": {"present": True, "reason": None},
            "segments": lines,
            "settings_used": used_by_cohere(words_written=20),
            "service": {"version": "0.13.0"},
            "levels": side_levels,
        }

    transcript = queue._store(
        job,
        {
            runs[0].pk: a_result(
                [line(10.0, SAID), line(30.0, "Okay, I will be there soon.")],
                levels((10, 12, -20.0), (30, 32, -34.0)),
            ),
            runs[1].pk: a_result(
                [line(10.1, SAID), line(30.1, "Okay, I will be there soon.")],
                levels((10, 12.5, -33.0), (30, 32.5, -20.0)),
            ),
        },
    )
    assert transcript.provenance["louder_side"] == {
        "lines": 2,
        "heard_on_both": 4,
        "louder_by_db": 3.0,
    }
    assert louder_side.shown(transcript) == 2
    # Both copies are kept; the quieter is marked as a second copy is.
    kept = list(
        transcript.segments.order_by("start").values_list(
            "side__number", "same_as_other_side"
        )
    )
    assert kept == [(1, False), (2, True), (1, True), (2, False)]
    # The Runs' own entries are read as before.
    assert len(exports.runs_of(transcript)) == 3
    assert exports.recogniser_of(transcript) == COHERE
    assert doubt.counts(transcript) is None

    sign_in(client, person)
    page = flat(client.get(reverse("viewer", args=[recording.pk])).content.decode())
    assert '<span class="pill" id="louder-side"' in page
    assert "2 lines shown on the louder side</span>" in page
    assert (
        "On a call each side's recording picks up some of the other "
        "party's voice, so the same words were written on both sides. "
        "Where one side was clearly louder, the line is shown on that side "
        "only. Both copies are kept and both are in the record." in page
    )
    shown = client.get(reverse("segments", args=[recording.pk])).json()["segments"]
    assert len(shown) == 2

    # An ordinary Transcript has no such pill and no such entry.
    plain = a_transcript(person, used_by_cohere(words_written=4))
    assert "louder_side" not in plain.provenance and louder_side.shown(plain) == 0
    page = flat(
        client.get(reverse("viewer", args=[plain.recording.pk])).content.decode()
    )
    assert 'id="louder-side"' not in page


# The documents ----------------------------------------------------------------


def read(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def test_the_documents_carry_it():
    catalogue = read("docs/spec/ADMIN-SETTINGS-CATALOGUE.md")
    row = "| Recogniser for uploads | Cohere Transcribe or Qwen3-ASR | "
    assert row + "Cohere Transcribe |" in catalogue
    assert "not yet built (ADR 0035" not in catalogue
    spec = read("docs/spec/SPEC-PHASE-1.md")
    assert (
        "### Cohere Transcribe writes uploads (ADR 0035, 2026-12-30; built in v1.320.0)"
        in (spec)
    )
    adr = read(
        "docs/adr/0035-uploads-are-written-by-cohere-transcribe-and-a-setting-"
        "goes-back-to-qwen3-asr.md"
    )
    assert "Built in v1.320.0" in adr
    contract = read("docs/whisperx-api.md")
    assert (
        "`cohere-transcribe`" in contract and "| `side_levels` | boolean |" in contract
    )
    assert "**service 0.13.0** (v1.320.0;" in contract
    compose = read("whisperx-service/compose.yaml")
    assert "gideon-transcribe-cohere:${RELEASE_TAG:-dev}" in compose
    assert 'COHERE_URL: "http://cohere:8300"' in compose
    assert 'COHERE_URL: ""' in compose
    assert "Five images are built here" in read("CLAUDE.md")
    assert Path(ROOT / "docs/research/cohere-transcribe-image.md").exists()
    changelog = read("CHANGELOG.md")
    section = changelog.split("## v1.320.0", 1)[1].split("\n## ", 1)[0]
    assert "Models: changed\nDatabase: unchanged" in section
    assert "Recogniser for uploads to Qwen3-ASR" in " ".join(section.split())


def test_the_upgrade_fetches_the_models_before_anything_is_replaced():
    script = read("transcribe")
    upgrade = script.split("finish_the_upgrade() {", 1)[1]
    fetch = upgrade.index("compose run --rm --no-deps whisperx pull")
    assert fetch < upgrade.index("compose up -d")
    assert "The models could not be fetched, so the upgrade stops here." in upgrade
    assert "The old containers are still running and nothing was replaced." in upgrade
    # The new container is built, pulled, stopped and removed with the others.
    assert script.count("whisperx diarizer recogniser cohere") == 7
    assert "ghcr.io/tnmd-fdo/gideon-transcribe-cohere" in script

"""Translation from the words as spoken (ADR 0026, Phase 1 chapter 7,
v1.162.0): the lines to write, the windows, the checks, the run and its
states, the hooks, the pages' words, the exports and the search."""

from __future__ import annotations

import datetime as dt
import json

import pytest
from core import (
    assistant,
    case_search,
    engine,
    exports,
    mail,
    prompts,
    settings_store,
    translation,
)
from core.assistant import Translation
from core.audit import Row
from core.cases import Case
from core.jobs import Segment, Transcript
from core.models import User
from django.utils import timezone
from tests.helpers import signed_in
from tests.test_prepare import a_recording

PASSWORD = "a-long-enough-password"

QWEN = {"settings_used": {"recogniser": "qwen3-asr", "model": "qwen3-asr-1.7b"}}

LINES = (
    (0.0, "Call system", "This call is from a correctional facility.", "en"),
    (6.0, "Marisol", "¿Hablaste con el abogado ayer?", "es"),
    (10.0, "Esteban", "Sí, dijo que la audiencia es el catorce.", "es"),
    (16.0, "Marisol", "Which papers?", "en"),
    (20.0, "Esteban", "La carpeta azul, sí, y el título del carro.", "es"),
)


@pytest.fixture
def admin(db):
    return User.objects.create_local_admin("adm", PASSWORD)


def a_spanish_call(person, tmp_path, settings, *, translate=True, lines=LINES):
    recording = a_recording(person, tmp_path, settings, title="Call", video=False)
    recording.translate = translate
    recording.save(update_fields=["translate"])
    transcript = recording.transcript
    transcript.language = "es"
    transcript.provenance = {"run-1": QWEN}
    transcript.save(update_fields=["language", "provenance"])
    transcript.segments.all().delete()
    for start, speaker, text, language in lines:
        Segment.objects.create(
            transcript=transcript,
            start=start,
            end=start + 3,
            text=text,
            speaker=speaker,
            speaker_label=speaker.upper(),
            language=language,
        )
    return recording


def engine_on(monkeypatch):
    settings_store.set_to("assistant_available", True)
    monkeypatch.setattr(engine, "configured", lambda: True)
    monkeypatch.setattr(engine, "is_reachable", lambda: True)


def english_for(window_text: str) -> list[dict]:
    """A fake answer: every asked line's number with an English made of it."""
    out = []
    for line in window_text.splitlines():
        if "(context, do not answer)" in line or not line.startswith("["):
            continue
        number = int(line[1 : line.index("]")])
        out.append({"n": number, "english": f"English of line {number}"})
    return out


def engine_translating(monkeypatch, answers=None):
    """The engine answering each window with an English per asked line, or
    with the given texts in turn."""
    asked: list[str] = []

    def complete(messages, **options):
        user = messages[-1]["content"]
        asked.append(user)
        if answers is not None and len(asked) <= len(answers):
            text = answers[len(asked) - 1]
        else:
            text = json.dumps({"lines": english_for(user)})
        return {
            "text": text,
            "finish_reason": "stop",
            "model": "qwen-chat",
            "input_tokens": 10,
            "output_tokens": 10,
        }

    monkeypatch.setattr(engine, "complete", complete)
    return asked


# What a line reads as ----------------------------------------------------------------


def test_a_line_awaits_its_english_unless_said_in_english_or_written():
    spoken = Segment(text="Hola", language="es")
    assert translation.awaits(spoken)
    assert translation.reading(spoken) == "Hola"
    spoken.english = "Hello"
    spoken.english_of = translation.signature("Hola")
    assert not translation.awaits(spoken)
    assert translation.reading(spoken) == "Hello"
    # A Correction on the words as spoken leaves the English stale.
    spoken.text = "Hola, ¿qué tal?"
    assert translation.awaits(spoken)
    english = Segment(text="Hello", language="en")
    assert not translation.awaits(english)
    assert translation.reading(english) == "Hello"
    assert not translation.awaits(Segment(text="  ", language="es"))


def test_the_windows_carry_context_lines_that_are_never_answered():
    lines = [
        prompts.Line(number=n, segment_id=f"s{n}", start=n * 5.0, speaker="A", text=t)
        for n, t in enumerate(["uno", "dos", "tres", "cuatro", "cinco", "seis"], 1)
    ]
    asked = {"s3", "s4"}
    windows = translation.windows(lines, asked, budget=10_000)
    assert len(windows) == 1
    assert [one.number for one in windows[0]["asked"]] == [3, 4]
    assert [one.number for one in windows[0]["context"]] == [1, 2, 5, 6]
    user = translation.window_input(windows[0], {"s3": "es", "s4": "es"})
    assert "[3] (es)" in user and "[1] (context, do not answer)" in user
    kept = translation.keep_lines(
        [
            {"n": 3, "english": "three"},
            {"n": 1, "english": "one"},  # a context line: never
            {"n": 4, "english": ""},  # empty: never
            {"n": 9, "english": "nine"},  # not in the window
            {"n": 4, "english": "x" * 400},  # absurdly long
            "not a dict",
        ],
        windows[0],
    )
    assert kept == {"s3": "three"}


# Whether the English is the engine's --------------------------------------------------


def test_by_engine_needs_qwen_and_the_ask(admin, tmp_path, settings, monkeypatch):
    engine_on(monkeypatch)
    recording = a_spanish_call(admin, tmp_path, settings)
    transcript = recording.transcript
    assert translation.by_engine(transcript)
    assert translation.wanted(transcript)
    assert [one.start for one in translation.to_do(transcript)] == [6.0, 10.0, 20.0]
    # Not asked: nothing is the engine's to write.
    recording.translate = False
    recording.save(update_fields=["translate"])
    transcript.recording.refresh_from_db()
    assert not translation.by_engine(transcript)
    # The mixed rule asks for it.
    transcript.language_mixed = True
    transcript.save(update_fields=["language_mixed"])
    settings_store.set_to("translate_mixed", True)
    assert translation.by_engine(transcript)
    # Under Whisper nothing moves.
    transcript.provenance = {"run-1": {"settings_used": {"model": "large-v3"}}}
    transcript.save(update_fields=["provenance"])
    assert not translation.by_engine(transcript)


# The run ------------------------------------------------------------------------------


def test_the_run_writes_the_english_line_by_line(
    admin, tmp_path, settings, monkeypatch
):
    engine_on(monkeypatch)
    asked = engine_translating(monkeypatch)
    recording = a_spanish_call(admin, tmp_path, settings)
    transcript = recording.transcript
    row = translation.queue_run(recording)
    assert row is not None and row.lines == 3 and row.how == "landed"
    assert translation.pending(transcript)
    # Queued twice: the database keeps one live run.
    assert translation.queue_run(recording) is None
    translation.run(row.pk)
    row.refresh_from_db()
    assert row.state == assistant.DONE and row.reason_class == ""
    assert row.lines_written == 3 and row.lines_missing == 0
    assert row.windows == 1 and row.windows_done == 1
    assert len(asked) == 1 and "(es)" in asked[0]
    # The English lines were never sent.
    assert "correctional facility" not in asked[0].split("[2]")[1]
    spanish = transcript.segments.filter(language="es").order_by("start")
    assert all(one.english.startswith("English of line") for one in spanish)
    assert all(one.english_of == translation.signature(one.text) for one in spanish)
    assert transcript.segments.get(start=0.0).english == ""
    assert not translation.awaits_any(transcript)
    # The reader takes the English; the run read the words as spoken.
    assert prompts.lines_of(transcript)[1].text == "English of line 2"
    assert prompts.lines_of(transcript, spoken=True)[1].text.startswith("¿Hablaste")
    # One audit row for the engine's call, counts only, feeding the pace.
    call = Row.objects.filter(event="AI assistant call").order_by("-at").first()
    assert call.details["feature"] == "translation" and call.details["written"] == 3
    assert "English of" not in json.dumps(call.details)
    assert Row.objects.filter(event="Translation queued").exists()
    said, tone = translation.words(transcript)
    assert said == "English ready" and tone == "ok"


def test_an_unreadable_window_is_lost_and_a_missing_line_is_counted(
    admin, tmp_path, settings, monkeypatch
):
    engine_on(monkeypatch)
    # Every pass unreadable (one window, one small window, then the three
    # lines alone): nothing written, the run done with its count and why.
    asked = engine_translating(monkeypatch, answers=["not json"] * 5)
    recording = a_spanish_call(admin, tmp_path, settings)
    transcript = recording.transcript
    row = translation.queue_run(recording)
    translation.run(row.pk)
    row.refresh_from_db()
    assert row.state == assistant.DONE and len(asked) == 5
    assert row.reason_class == translation.LINES_MISSING and row.lines_missing == 3
    assert row.left_why == {translation.UNREADABLE: 3}
    # The same words on the head and on a row (v1.256.0; the head's used to
    # end in "Translate again", which could not be pressed).
    assert translation.words(transcript) == (
        "English for 3 lines not written",
        "danger",
    )
    assert translation.words(transcript, brief=True) == translation.words(transcript)
    # Translate again queues once more.
    again = translation.again(recording, by=admin)
    assert again is not None and again.how == "again"


# A long Recording's lines are all written (v1.256.0) ----------------------------------


def many_lines(count: int) -> tuple:
    """A made-up call of short lines in Spanish, as an interview runs."""
    return tuple(
        (4.0 * index, "Marisol" if index % 2 else "Esteban", f"Sí, la {index}.", "es")
        for index in range(count)
    )


def numbers_asked(window_text: str) -> list[int]:
    return [one["n"] for one in english_for(window_text)]


def engine_answering(monkeypatch, how):
    """The engine answering as `how(numbers, call)` says: a list of the
    answer's lines, or a (text, finish reason) pair for a cut answer. Keeps
    each call's asked numbers and the room its answer was given."""
    calls: list[dict] = []

    def complete(messages, **options):
        numbers = numbers_asked(messages[-1]["content"])
        calls.append({"numbers": numbers, "room": options["max_completion_tokens"]})
        told = how(numbers, len(calls))
        text, finish = (
            told if isinstance(told, tuple) else (json.dumps({"lines": told}), "stop")
        )
        return {
            "text": text,
            "finish_reason": finish,
            "model": "qwen-chat",
            "input_tokens": 10,
            "output_tokens": 10,
        }

    monkeypatch.setattr(engine, "complete", complete)
    return calls


def english_of(numbers) -> list[dict]:
    return [{"n": one, "english": f"English of line {one}"} for one in numbers]


def test_the_answers_room_counts_the_wrapping_of_every_line():
    # Thirty lines of one word: the words are a few tokens, the answer's
    # wrapping of them many times that. Twice the words alone, as it was
    # sized before, sat on the floor and cut the answer off.
    short = [
        prompts.Line(number=index, segment_id=index, start=0.0, speaker="A", text="Sí.")
        for index in range(1, 31)
    ]
    words_alone = 2 * prompts.tokens("\n".join(one.text for one in short))
    room = translation.answer_room(short)
    assert words_alone < translation.ANSWER_FLOOR_TOKENS
    assert room >= 30 * translation.WRAP_TOKENS > translation.ANSWER_FLOOR_TOKENS
    # One long line: twice its words and its wrapping, over the floor.
    long = [prompts.Line(1, 1, 0.0, "A", "palabra " * 400)]
    assert translation.answer_room(long) == (
        2 * prompts.tokens(long[0].text) + translation.WRAP_TOKENS
    )


def test_a_window_holds_thirty_lines_at_most_in_even_parts():
    assert [len(one) for one in translation.in_parts(list(range(70)), 30)] == [
        24,
        23,
        23,
    ]
    assert translation.in_parts(list(range(30)), 30) == [list(range(30))]
    assert [len(one) for one in translation.in_parts(list(range(9)), 8)] == [5, 4]
    assert translation.in_parts([1, 2, 3], 0) == [[1, 2, 3]]
    lines = [
        prompts.Line(number=index, segment_id=index, start=0.0, speaker="A", text="Sí.")
        for index in range(1, 71)
    ]
    cut = translation.windows(lines, {one.segment_id for one in lines}, 4000, 30)
    assert [len(one["asked"]) for one in cut] == [24, 23, 23]
    # The context is the three lines either side, never an asked line.
    assert [one.number for one in cut[1]["context"]] == [22, 23, 24, 48, 49, 50]


def test_a_cut_answer_is_kept_as_far_as_it_went_and_the_rest_asked_again(
    admin, tmp_path, settings, monkeypatch
):
    engine_on(monkeypatch)
    seen: list[int] = []

    def how(numbers, call):
        seen.append(Translation.objects.get().lines_written)
        if call == 1:
            # Out of room after ten lines, in the middle of the eleventh.
            whole = json.dumps({"lines": english_of(numbers[:10])})
            return whole[:-2] + ', {"n": ' + str(numbers[10]) + ', "engl', "length"
        return english_of(numbers)

    calls = engine_answering(monkeypatch, how)
    recording = a_spanish_call(admin, tmp_path, settings, lines=many_lines(70))
    transcript = recording.transcript
    row = translation.queue_run(recording)
    translation.run(row.pk)
    row.refresh_from_db()
    assert row.state == assistant.DONE and row.reason_class == ""
    assert row.lines == 70 and row.lines_written == 70 and row.lines_missing == 0
    assert row.left_why == {} and not translation.awaits_any(transcript)
    # Three windows of the first pass, then the fourteen lines the cut
    # answer never reached, in two small windows.
    assert [len(one["numbers"]) for one in calls] == [24, 23, 23, 7, 7]
    assert all(
        one["room"] >= len(one["numbers"]) * translation.WRAP_TOKENS for one in calls
    )
    assert row.windows == 3 and row.windows_done == 3
    # The count the pages read moved as each window landed, in both passes.
    assert seen == [0, 10, 33, 56, 63]
    call = Row.objects.filter(event="AI assistant call").order_by("-at").first()
    assert call.details["cut"] == 1 and call.details["passes"] == 2
    assert call.details["missing"] == 0 and call.details["left_why"] == {}


def test_a_line_the_engine_skips_is_asked_for_alone(
    admin, tmp_path, settings, monkeypatch
):
    engine_on(monkeypatch)

    def how(numbers, call):
        # Two lines run together under the first one's number, as a model
        # does with a sentence across lines: the second is never answered
        # until it is asked for alone.
        if len(numbers) > 1:
            return english_of(numbers[:-1])
        return english_of(numbers)

    calls = engine_answering(monkeypatch, how)
    recording = a_spanish_call(admin, tmp_path, settings, lines=many_lines(20))
    row = translation.queue_run(recording)
    translation.run(row.pk)
    row.refresh_from_db()
    assert [len(one["numbers"]) for one in calls] == [20, 1]
    assert row.state == assistant.DONE and row.lines_missing == 0
    assert row.lines_written == 20 and row.left_why == {}
    call = Row.objects.filter(event="AI assistant call").order_by("-at").first()
    assert call.details["passes"] == 2 and call.details["cut"] == 0


def test_what_is_still_left_is_counted_by_why(admin, tmp_path, settings, monkeypatch):
    engine_on(monkeypatch)

    def how(numbers, call):
        # One line never answered, one given no English, one given far too
        # much to be a translation, whatever the window.
        out = []
        for one in numbers:
            if one == 3:
                continue
            english = "" if one == 5 else f"English of line {one}"
            if one == 7:
                english = "far too long " * 40
            out.append({"n": one, "english": english})
        return out

    calls = engine_answering(monkeypatch, how)
    recording = a_spanish_call(admin, tmp_path, settings, lines=many_lines(12))
    transcript = recording.transcript
    row = translation.queue_run(recording)
    translation.run(row.pk)
    row.refresh_from_db()
    # Every line, then the three left in one small window, then each alone.
    assert [len(one["numbers"]) for one in calls] == [12, 3, 1, 1, 1]
    assert row.state == assistant.DONE
    assert row.reason_class == translation.LINES_MISSING
    assert row.lines_written == 9 and row.lines_missing == 3
    assert row.left_why == {
        translation.SKIPPED: 1,
        translation.EMPTY: 1,
        translation.TOO_LONG: 1,
    }
    assert len(translation.to_do(transcript)) == 3
    call = Row.objects.filter(event="AI assistant call").order_by("-at").first()
    assert call.details["passes"] == 3 and call.details["left_why"] == row.left_why
    assert "English of" not in json.dumps(call.details)


def test_the_pass_a_line_at_a_time_is_for_a_few_lines_only(
    admin, tmp_path, settings, monkeypatch
):
    engine_on(monkeypatch)
    calls = engine_answering(monkeypatch, lambda numbers, call: ("not json", "stop"))
    count = translation.ALONE_AT_MOST + 5
    recording = a_spanish_call(admin, tmp_path, settings, lines=many_lines(count))
    row = translation.queue_run(recording)
    translation.run(row.pk)
    row.refresh_from_db()
    # Two windows, then six small ones, and no forty-five calls of one line.
    assert [len(one["numbers"]) for one in calls] == [23, 22, 8, 8, 8, 7, 7, 7]
    assert row.state == assistant.DONE and row.lines_missing == count
    assert row.left_why == {translation.UNREADABLE: count}


def test_a_window_too_much_for_the_engine_goes_as_two_halves(
    admin, tmp_path, settings, monkeypatch
):
    engine_on(monkeypatch)
    calls = engine_answering(monkeypatch, lambda numbers, call: english_of(numbers))
    real_fits = prompts.fits

    def fits(*texts, **options):
        # An engine with a small window: five lines and their answer fit.
        if len(numbers_asked(texts[-1])) > 5:
            return False
        return real_fits(*texts, **options)

    monkeypatch.setattr(prompts, "fits", fits)
    recording = a_spanish_call(admin, tmp_path, settings, lines=many_lines(12))
    row = translation.queue_run(recording)
    translation.run(row.pk)
    row.refresh_from_db()
    assert [len(one["numbers"]) for one in calls] == [3, 3, 3, 3]
    assert row.state == assistant.DONE and row.lines_missing == 0
    assert row.windows == 4 and row.windows_done == 4


def test_the_run_waits_for_the_engine_and_a_problem_fails_it(
    admin, tmp_path, settings, monkeypatch
):
    settings_store.set_to("assistant_available", True)
    monkeypatch.setattr(engine, "configured", lambda: True)
    monkeypatch.setattr(engine, "is_reachable", lambda: False)
    recording = a_spanish_call(admin, tmp_path, settings)
    transcript = recording.transcript
    row = translation.queue_run(recording)
    translation.run(row.pk)
    row.refresh_from_db()
    assert row.state == assistant.QUEUED and row.reason_class == translation.ENGINE_AWAY
    assert translation.words(transcript) == ("English to follow", "warn")
    # The sweep's eye: a queued run with no task behind it, old enough.
    Translation.objects.filter(pk=row.pk).update(
        created=timezone.now() - dt.timedelta(minutes=3)
    )
    monkeypatch.setattr(translation, "task_waiting_for", lambda one: False)
    assert [one.pk for one in translation.queued_without_a_task()] == [row.pk]
    # All night: the pages say so.
    Translation.objects.filter(pk=row.pk).update(
        created=timezone.now() - dt.timedelta(hours=9)
    )
    assert translation.words(transcript)[0].startswith(
        "English not written: the engine"
    )
    # The engine back, and failing the call: the run fails with its reason.
    monkeypatch.setattr(engine, "is_reachable", lambda: True)

    def failing(messages, **options):
        raise engine.Problem(engine.TIMEOUT, "too slow")

    monkeypatch.setattr(engine, "complete", failing)
    translation.run(row.pk)
    row.refresh_from_db()
    assert row.state == assistant.FAILED and row.reason_class == engine.TIMEOUT
    assert translation.words(transcript)[1] == "danger"


def test_a_correction_leaves_one_line_stale_and_queues_a_run(
    admin, tmp_path, settings, monkeypatch
):
    engine_on(monkeypatch)
    engine_translating(monkeypatch)
    recording = a_spanish_call(admin, tmp_path, settings)
    transcript = recording.transcript
    row = translation.queue_run(recording)
    translation.run(row.pk)
    line = transcript.segments.get(start=10.0)
    line.text = "Sí, dijo que la audiencia es el quince."
    line.save(update_fields=["text"])
    translation.on_correction(line, by=admin)
    line.refresh_from_db()
    assert line.english == "" and translation.awaits(line)
    assert [one.start for one in translation.to_do(transcript)] == [10.0]
    queued = translation.latest(transcript)
    assert queued.how == "corrected" and queued.state == assistant.QUEUED
    assert queued.lines == 1


# The hooks and the pages --------------------------------------------------------------


def test_the_mail_waits_and_the_row_says_english_to_follow(
    admin, tmp_path, settings, monkeypatch
):
    from core import pages

    engine_on(monkeypatch)
    recording = a_spanish_call(admin, tmp_path, settings)
    transcript = recording.transcript
    assert translation.words(transcript) == ("English to follow", "warn")
    translation.queue_run(recording)
    assert mail._still_preparing(recording)
    recording.being_replaced = False
    recording.in_the_queue = False
    assert pages.state_words(recording) == ("English to follow", "warn")
    assert "read in the language spoken" in translation.mail_line([recording])


def test_exports_read_the_english_and_offer_the_words_as_spoken(
    admin, tmp_path, settings, monkeypatch
):
    engine_on(monkeypatch)
    engine_translating(monkeypatch)
    recording = a_spanish_call(admin, tmp_path, settings)
    transcript = recording.transcript
    translation.run(translation.queue_run(recording).pk)
    plain = exports.plain_text(recording)
    assert "English of line 2" in plain and "¿Hablaste" not in plain
    both = exports.plain_text(recording, with_spoken=True)
    assert "(as spoken) ¿Hablaste con el abogado ayer?" in both
    assert exports.kind_line(transcript) == "Translated to English from Spanish"
    notice = exports.notice_for(transcript)
    assert "office's language model" in notice and "Qwen3-ASR" in notice
    assert "not a certified" in notice
    captions = exports.srt(recording)
    assert "English of line 2" in captions
    assert "machine translation" in prompts.nature_line(recording, transcript)
    assert "Qwen3-ASR" in exports.english_words(transcript)
    # The Word export with the words as spoken builds.
    assert exports.word(recording, "adm", with_spoken=True)[:2] == b"PK"


def test_search_finds_either_text_and_says_which(
    admin, tmp_path, settings, monkeypatch
):
    from core import cases as the_cases

    engine_on(monkeypatch)
    engine_translating(monkeypatch)
    case = the_cases.Case.objects.create(name="A matter", owner=admin)
    recording = a_spanish_call(admin, tmp_path, settings)
    recording.case = case
    recording.save(update_fields=["case"])
    translation.run(translation.queue_run(recording).pk)
    found = case_search.search(case, "abogado", "words")
    hits = [hit for group in found["groups"] for hit in group["hits"]]
    assert hits and hits[0]["under"] == "in the words as spoken"
    found = case_search.search(case, "English of line 2", "words")
    hits = [hit for group in found["groups"] for hit in group["hits"]]
    assert hits and not hits[0]["under"]


def test_the_landing_stores_each_lines_language(admin, tmp_path, settings):
    # The service's per-line language (0.8.0) is kept from this release.
    from core import queue

    with open(queue.__file__, encoding="utf-8") as source:
        assert "language=(segment.get" in source.read()
    assert Transcript._meta.get_field  # the columns exist
    for name in ("language", "english", "english_of"):
        assert Segment._meta.get_field(name)


# The percentage while a run works, and the strip when lines are left (v1.256.0) -------


def a_run_at(recording, written: int, of: int, **more) -> Translation:
    """A run as the worker leaves it part-way: working, so many lines in."""
    return Translation.objects.create(
        transcript=recording.transcript,
        state=more.pop("state", assistant.RUNNING),
        how="landed",
        lines=of,
        lines_written=written,
        started_at=timezone.now(),
        **more,
    )


def test_a_working_run_says_its_percentage_on_every_page(
    admin, tmp_path, settings, monkeypatch
):
    from core import pages

    engine_on(monkeypatch)
    recording = a_spanish_call(admin, tmp_path, settings)
    transcript = recording.transcript
    row = a_run_at(recording, 304, 708)
    # The row's words and the head's open the same way: the lines written of
    # the lines to write, a whole number.
    assert translation.words(transcript, brief=True) == ("English, 42%", "warn")
    said, tone = translation.words(transcript)
    assert said.startswith("English, 42% · ") and tone == "warn"
    recording.being_replaced = False
    recording.in_the_queue = False
    assert pages.state_words(recording) == ("English, 42%", "warn")
    assert translation.progress(transcript) == {
        "working": True,
        "percent": 42,
        "count": "304 of 708 lines",
    }
    state = translation.state_json(transcript)
    assert state["working"] and state["percent"] == 42
    assert state["written"] == 304 and state["lines"] == 708 and state["left"] is None
    # Never 100 while it works, and nothing to divide by is nothing done.
    row.lines_written = 708
    assert translation.percent(row) == 99
    row.lines = 0
    assert translation.percent(row) == 0 and translation.percent(None) == 0


def test_a_waiting_run_says_what_it_waits_for(admin, tmp_path, settings, monkeypatch):
    engine_on(monkeypatch)
    recording = a_spanish_call(admin, tmp_path, settings)
    transcript = recording.transcript
    assert translation.progress(transcript) == {}
    row = translation.queue_run(recording)
    assert translation.progress(transcript) == {
        "working": False,
        "percent": 0,
        "count": "waiting its turn",
    }
    row.reason_class = translation.ENGINE_AWAY
    row.save(update_fields=["reason_class"])
    assert translation.progress(transcript)["count"] == "waiting for the language model"
    assert not translation.state_json(transcript)["working"]


def test_the_strip_says_how_many_lines_are_left_and_why(
    admin, tmp_path, settings, monkeypatch
):
    engine_on(monkeypatch)
    recording = a_spanish_call(admin, tmp_path, settings)
    transcript = recording.transcript
    # Nothing while no run has ended with lines left.
    assert translation.left_out(transcript) == {}
    one = transcript.segments.get(start=6.0)
    one.english = "Did you talk to the lawyer yesterday?"
    one.english_of = translation.signature(one.text)
    one.save(update_fields=["english", "english_of"])
    row = a_run_at(
        recording,
        1,
        3,
        state=assistant.DONE,
        lines_missing=2,
        reason_class=translation.LINES_MISSING,
        left_why={translation.EMPTY: 1, translation.SKIPPED: 1},
    )
    strip = translation.left_out(transcript)
    assert strip["count"] == 2 and strip["head"] == "2 lines have no English."
    assert strip["why"] == (
        "The language model was asked for them three times: "
        "1 it left out of its answers, and for 1 it gave nothing."
    )
    assert strip["marked"] == "They read as spoken below and are marked"
    assert strip["others"] == "The other line is written." and strip["may_try"]
    assert translation.state_json(transcript)["left"] == strip
    # One line, one reason: said of it, not counted.
    Translation.objects.filter(pk=row.pk).update(
        lines_missing=1, left_why={translation.TOO_LONG: 1}
    )
    strip = translation.left_out(transcript)
    assert strip["head"] == "1 line has no English."
    assert strip["why"] == (
        "The language model was asked for it three times: "
        "it gave far too much for it to be a translation."
    )
    assert strip["marked"] == "It reads as spoken below and is marked"
    # Too many for the pass a line at a time: asked for twice.
    Translation.objects.filter(pk=row.pk).update(
        lines_missing=1200, left_why={translation.UNREADABLE: 1199, translation.CUT: 1}
    )
    strip = translation.left_out(transcript)
    assert strip["head"] == "1,200 lines have no English."
    assert strip["why"] == (
        "The language model was asked for them twice: 1 its answers stopped "
        "short of, and 1,199 were in answers that could not be read."
    )
    # A run from before the reasons were kept says what is known.
    Translation.objects.filter(pk=row.pk).update(lines_missing=86, left_why={})
    assert translation.left_out(transcript)["why"] == (
        "They were left out of the language model's answers."
    )
    # A run the engine stopped part-way says that, in the engine's own words.
    Translation.objects.filter(pk=row.pk).update(
        state=assistant.FAILED, reason_class=engine.TIMEOUT, lines_missing=2
    )
    assert translation.words(transcript) == (
        "English for 2 lines not written",
        "danger",
    )
    assert translation.left_out(transcript)["why"] == (
        "The run stopped before reaching them. " + assistant.what_to_say(engine.TIMEOUT)
    )
    # The engine off: the strip stays, and its button cannot be pressed.
    settings_store.set_to("assistant_available", False)
    assert translation.left_out(transcript)["may_try"] is False
    # A new run waiting or working: no strip, the pill has the word.
    settings_store.set_to("assistant_available", True)
    Translation.objects.filter(pk=row.pk).update(state=assistant.RUNNING)
    assert translation.left_out(transcript) == {}


def test_the_recordings_page_can_ask_where_the_english_stands(
    admin, tmp_path, settings, monkeypatch, client
):
    engine_on(monkeypatch)
    recording = a_spanish_call(admin, tmp_path, settings)
    a_run_at(recording, 2, 3)
    signed_in(client, admin)
    told = client.get(f"/recording/{recording.pk}/english").json()
    assert told["by_engine"] and told["working"] and told["pending"]
    assert told["percent"] == 66 and told["written"] == 2 and told["lines"] == 3
    assert told["words"].startswith("English, 66%")
    # Counts and fixed words: never a line of the Recording.
    assert "abogado" not in json.dumps(told)
    # Somebody whose Recording it is not is told there is none.
    other = User.objects.create_local_admin("other", PASSWORD)
    other.is_local = False
    other.save()
    signed_in(client, other)
    assert client.get(f"/recording/{recording.pk}/english").status_code == 404


def test_the_cases_rows_move_while_the_english_is_written(
    admin, tmp_path, settings, monkeypatch, client
):
    engine_on(monkeypatch)
    settings_store.set_to("folder_management", True)
    owner = User.objects.create_local_admin("owner", PASSWORD)
    owner.is_local = False
    owner.save()
    case = Case.objects.create(owner=owner, name="Marsh Lane interview")
    working = a_spanish_call(owner, tmp_path, settings)
    waiting = a_spanish_call(owner, tmp_path, settings)
    ready = a_spanish_call(owner, tmp_path, settings, translate=False)
    for one in (working, waiting, ready):
        one.case = case
        one.save(update_fields=["case"])
    a_run_at(working, 304, 708)
    translation.queue_run(waiting)
    signed_in(client, owner)
    # The page draws the bar and the count beside the working row's pill,
    # and the words of what a waiting row waits for.
    page = client.get(f"/case/{case.pk}").content.decode()
    assert f'data-english-url="/case/{case.pk}/english"' in page
    assert (
        'English, 42%</span> <span class="english-run"><span class="english-bar">'
        '<i style="width: 42%"></i></span><span class="muted small english-count">'
        "304 of 708 lines</span></span>" in page
    )
    assert (
        '<span class="english-run"><span class="muted small english-count">'
        "waiting its turn</span></span>" in page
    )
    assert page.count("english-count") == 2
    # What the page asks for every five seconds: the rows on their way only.
    told = client.get(f"/case/{case.pk}/english").json()["rows"]
    assert set(told) == {str(working.pk), str(waiting.pk)}
    assert told[str(working.pk)] == {
        "words": "English, 42%",
        "tone": "warn",
        "working": True,
        "percent": 42,
        "count": "304 of 708 lines",
    }
    assert told[str(waiting.pk)]["words"] == "English to follow"
    assert told[str(waiting.pk)]["count"] == "waiting its turn"
    # A run that has ended leaves the answer, which is how the page knows to
    # draw that row again.
    Translation.objects.filter(transcript=working.transcript).update(
        state=assistant.DONE, lines_written=708
    )
    assert set(client.get(f"/case/{case.pk}/english").json()["rows"]) == {
        str(waiting.pk)
    }
    # An Admin on somebody's Case: asking again and again writes no row
    # (opening the page is what is recorded), and a stranger is told nothing.
    signed_in(client, admin)
    before = Row.objects.count()
    assert client.get(f"/case/{case.pk}/english").status_code == 200
    assert Row.objects.count() == before
    stranger = User.objects.create_local_admin("stranger", PASSWORD)
    stranger.is_local = False
    stranger.save()
    signed_in(client, stranger)
    assert client.get(f"/case/{case.pk}/english").status_code == 404


def test_the_recordings_page_carries_the_bar_and_the_strip(
    admin, tmp_path, settings, monkeypatch, client
):
    engine_on(monkeypatch)
    recording = a_spanish_call(admin, tmp_path, settings)
    signed_in(client, admin)
    page = client.get(f"/recording/{recording.pk}").content.decode()
    assert '<span class="english-bar" id="english-bar" hidden><i></i></span>' in page
    assert 'id="english-left" class="english-left small" hidden' in page
    assert "Try these lines again" in page and "Show the first" in page

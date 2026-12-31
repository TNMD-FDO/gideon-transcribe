"""A line handed back as spoken is asked for again (v1.320.3; Phase 1
chapter 7, "Translation from the words as spoken").

On 31 December 2026, on the office's server, the language model handed a
whole window of 24 lines back in the language spoken, 23 of them unchanged.
The run only checked that an English was not empty and not far too long, so
it took them as English and said every line was written. Asked the same way
again the model did the same; asked for eight lines at a time it wrote them.

From this Release an English the same as the words as spoken, on a line of
three words or more, is not taken from a window: the line goes to the next,
smaller pass, and only what comes back the same when asked for alone is
taken as it comes. The upgrade queues one run for every Transcript that
holds such lines from before.
"""

from __future__ import annotations

import importlib
import json
from pathlib import Path

import pytest
from core import assistant, prompts, translation
from core.assistant import Translation
from core.audit import Row
from core.models import User
from django.apps import apps as real_apps
from tests.test_translation import (
    a_spanish_call,
    engine_answering,
    engine_on,
    english_of,
)

PASSWORD = "a-long-enough-password"
HERE = Path(__file__).resolve().parent.parent.parent
NAMES = "Rosa Delgado, Martín Peña, Lucía Ortega."


@pytest.fixture
def admin(db):
    return User.objects.create_local_admin("adm", PASSWORD)


def longer_lines(count: int) -> tuple:
    """A made-up call of lines of three words or more, in Spanish."""
    return tuple(
        (
            4.0 * index,
            "Marisol" if index % 2 else "Esteban",
            f"Dijo que la casa es la número {index}.",
            "es",
        )
        for index in range(count)
    )


def spoken_by_number(transcript) -> dict:
    return {one.number: one.text for one in prompts.lines_of(transcript, spoken=True)}


def handed(numbers, spoken) -> list[dict]:
    """The answer a model gives when it hands the lines back as spoken."""
    return [{"n": one, "english": spoken[one]} for one in numbers]


def last_call() -> Row:
    return Row.objects.filter(event="AI assistant call").order_by("-at").first()


# The check ----------------------------------------------------------------------------


def test_an_english_the_same_as_the_words_is_the_line_handed_back():
    spoken = "En la casa de mi hermana."
    assert translation.handed_back(spoken, spoken)
    # Capitals and the spaces around it do not make it a translation.
    assert translation.handed_back(spoken, "  en la casa de mi hermana.  ")
    assert not translation.handed_back(spoken, "At my sister's house.")
    # A line of one or two words often reads the same in both languages.
    assert not translation.handed_back("Sí, okay.", "Sí, okay.")
    assert not translation.handed_back("Rosa Delgado.", "Rosa Delgado.")
    # Figures are not words: a line of them is taken as it comes.
    assert not translation.handed_back("12, 14, 2026.", "12, 14, 2026.")
    assert translation.word_count("¿Y la licencia?") == 3


def test_a_window_does_not_take_a_line_handed_back_and_a_line_alone_does():
    lines = [
        prompts.Line(1, 1, 0.0, "A", "¿Dónde dejaste el carro anoche?"),
        prompts.Line(2, 2, 4.0, "B", "Sí, okay."),
        prompts.Line(3, 3, 8.0, "A", NAMES),
    ]
    window = {"asked": lines, "context": []}
    raw = [{"n": one.number, "english": one.text} for one in lines]
    kept, left = translation.sort_answer(raw, window)
    # The two-word line is taken; the two longer lines are asked for again.
    assert kept == {2: "Sí, okay."}
    assert left == {1: translation.SAME, 3: translation.SAME}
    alone = {"asked": [lines[2]], "context": lines[:2]}
    kept, left = translation.sort_answer(raw[2:], alone, alone=True)
    assert kept == {3: NAMES} and left == {}


# The run ------------------------------------------------------------------------------


def test_a_window_handed_back_whole_is_written_by_the_smaller_pass(
    admin, tmp_path, settings, monkeypatch
):
    engine_on(monkeypatch)
    recording = a_spanish_call(admin, tmp_path, settings, lines=longer_lines(12))
    transcript = recording.transcript
    spoken = spoken_by_number(transcript)
    seen: list[int] = []

    def how(numbers, call):
        seen.append(Translation.objects.get().lines_written)
        # The whole first window back as spoken; smaller windows in English.
        return handed(numbers, spoken) if len(numbers) > 8 else english_of(numbers)

    calls = engine_answering(monkeypatch, how)
    row = translation.queue_run(recording)
    translation.run(row.pk)
    row.refresh_from_db()
    assert [len(one["numbers"]) for one in calls] == [12, 6, 6]
    assert row.state == assistant.DONE and row.reason_class == ""
    assert row.lines == 12 and row.lines_written == 12 and row.lines_missing == 0
    assert row.left_why == {} and not translation.awaits_any(transcript)
    lines = transcript.segments.order_by("start")
    assert all(one.english.startswith("English of line") for one in lines)
    # A line handed back never counted as written, so the percentage the
    # pages read held at nothing through the first pass and moved in the second.
    assert seen == [0, 0, 6]
    details = last_call().details
    assert details["handed_back"] == 12 and details["taken_alone"] == 0
    assert details["passes"] == 2 and details["missing"] == 0
    # Counts only: no word of the Recording is in the row.
    assert "casa" not in json.dumps(details)
    assert translation.words(transcript) == ("English ready", "ok")


def test_a_line_the_same_when_asked_for_alone_is_taken_as_it_comes(
    admin, tmp_path, settings, monkeypatch
):
    engine_on(monkeypatch)
    lines = (*longer_lines(5), (40.0, "Esteban", NAMES, "es"))
    recording = a_spanish_call(admin, tmp_path, settings, lines=lines)
    transcript = recording.transcript
    spoken = spoken_by_number(transcript)
    names_at = next(number for number, text in spoken.items() if text == NAMES)

    def how(numbers, call):
        # A line of names reads the same in English however it is asked.
        return [
            {"n": one, "english": NAMES}
            if one == names_at
            else {"n": one, "english": f"English of line {one}"}
            for one in numbers
        ]

    calls = engine_answering(monkeypatch, how)
    row = translation.queue_run(recording)
    translation.run(row.pk)
    row.refresh_from_db()
    # Every line, then the one handed back in a window, then that line alone.
    assert [len(one["numbers"]) for one in calls] == [6, 1, 1]
    assert row.state == assistant.DONE and row.reason_class == ""
    assert row.lines_written == 6 and row.lines_missing == 0 and row.left_why == {}
    names = transcript.segments.get(text=NAMES)
    assert names.english == NAMES and not translation.awaits(names)
    # Nothing on the page says a line was left: no strip, no mark.
    assert translation.left_out(transcript) == {}
    details = last_call().details
    assert details["handed_back"] == 2 and details["taken_alone"] == 1
    assert details["passes"] == 3


def test_every_line_handed_back_is_asked_for_alone_however_many(
    admin, tmp_path, settings, monkeypatch
):
    engine_on(monkeypatch)
    count = translation.ALONE_AT_MOST + 5
    recording = a_spanish_call(admin, tmp_path, settings, lines=longer_lines(count))
    transcript = recording.transcript
    spoken = spoken_by_number(transcript)
    calls = engine_answering(monkeypatch, lambda numbers, call: handed(numbers, spoken))
    row = translation.queue_run(recording)
    translation.run(row.pk)
    row.refresh_from_db()
    sizes = [len(one["numbers"]) for one in calls]
    # Two windows, six small ones, then every line by itself: the limit on
    # the last pass is for lines left for other reasons, and a line handed
    # back is settled only by being asked for alone.
    assert sizes[:8] == [23, 22, 8, 8, 8, 7, 7, 7]
    assert sizes[8:] == [1] * count
    assert row.state == assistant.DONE and row.lines_missing == 0
    assert row.lines_written == count and row.left_why == {}
    assert not translation.awaits_any(transcript)
    details = last_call().details
    assert details["handed_back"] == 2 * count and details["taken_alone"] == count


def test_many_lines_left_for_another_reason_are_still_not_asked_for_alone(
    admin, tmp_path, settings, monkeypatch
):
    engine_on(monkeypatch)
    count = translation.ALONE_AT_MOST + 5
    recording = a_spanish_call(admin, tmp_path, settings, lines=longer_lines(count))
    transcript = recording.transcript
    spoken = spoken_by_number(transcript)
    first = min(spoken)

    def how(numbers, call):
        # One line handed back; every other line left out of every answer.
        return handed([one for one in numbers if one == first], spoken)

    calls = engine_answering(monkeypatch, how)
    row = translation.queue_run(recording)
    translation.run(row.pk)
    row.refresh_from_db()
    sizes = [len(one["numbers"]) for one in calls]
    # Only the line handed back is asked for alone; the rest are counted.
    assert sizes[-1] == 1 and sizes.count(1) == 1
    assert row.lines_written == 1 and row.lines_missing == count - 1
    assert row.left_why == {translation.SKIPPED: count - 1}
    # The strip's words are the ones it had: nothing new is said on a page.
    assert "left out of its answers" in translation.left_out(transcript)["why"]


# The Recordings translated before this Release ----------------------------------------


def as_the_old_check_left_it(transcript, texts=None):
    """Lines written as the check took them before v1.320.3: the English the
    same as the words, with the signature that says it is fresh."""
    changed = 0
    for one in transcript.segments.filter(language="es"):
        if texts is not None and one.text not in texts:
            one.english = "An English written before."
        else:
            one.english = one.text
            changed += 1
        one.english_of = translation.signature(one.text)
        one.save(update_fields=["english", "english_of"])
    return changed


def the_upgrade_step():
    module = importlib.import_module("core.migrations.0140_lines_handed_back")
    module.queue_the_runs(real_apps, None)


def test_the_upgrade_queues_one_run_for_a_transcript_with_lines_handed_back(
    admin, tmp_path, settings, monkeypatch
):
    engine_on(monkeypatch)
    recording = a_spanish_call(admin, tmp_path, settings, lines=longer_lines(6))
    transcript = recording.transcript
    assert as_the_old_check_left_it(transcript) == 6
    # As it was: every line counts as written, and nothing is offered.
    assert not translation.awaits_any(transcript)
    the_upgrade_step()
    row = Translation.objects.get()
    assert row.transcript_id == transcript.pk and row.state == assistant.QUEUED
    assert row.how == translation.MENDED and row.lines == 6
    # No line is changed by the upgrade itself; the page says it is to come.
    assert not translation.awaits_any(transcript)
    assert translation.words(transcript) == ("English to follow", "warn")
    # Run twice, the step queues nothing more: one live run a Transcript.
    the_upgrade_step()
    assert Translation.objects.count() == 1
    # The minute sweep finds the run, which has no task behind it.
    assert row in translation.queued_without_a_task(older_than_seconds=-1)

    calls = engine_answering(monkeypatch, lambda numbers, call: english_of(numbers))
    translation.run(row.pk)
    row.refresh_from_db()
    assert [len(one["numbers"]) for one in calls] == [6]
    assert row.state == assistant.DONE and row.lines_written == 6
    assert row.lines_missing == 0
    lines = transcript.segments.filter(language="es")
    assert all(one.english.startswith("English of line") for one in lines)
    details = last_call().details
    assert details["how"] == translation.MENDED and details["reopened"] == 6
    queued = Row.objects.filter(event="Translation queued").order_by("-at").first()
    assert queued.details["how"] == translation.MENDED and queued.details["lines"] == 6


def test_the_upgrade_leaves_a_transcript_alone_that_has_nothing_handed_back(
    admin, tmp_path, settings, monkeypatch
):
    engine_on(monkeypatch)
    # Short lines the same in both languages, and lines said in English.
    lines = (
        (0.0, "Marisol", "Sí, okay.", "es"),
        (4.0, "Esteban", "Rosa Delgado.", "es"),
        (8.0, "Marisol", "Which papers did you bring?", "en"),
    )
    recording = a_spanish_call(admin, tmp_path, settings, lines=lines)
    transcript = recording.transcript
    as_the_old_check_left_it(transcript)
    # An English line holding its own words in the English column, which the
    # run never writes, is not a line handed back either.
    english = transcript.segments.get(language="en")
    english.english = english.text
    english.save(update_fields=["english"])
    the_upgrade_step()
    assert not Translation.objects.exists()


def test_the_upgrade_does_not_queue_beside_a_run_already_live(
    admin, tmp_path, settings, monkeypatch
):
    engine_on(monkeypatch)
    recording = a_spanish_call(admin, tmp_path, settings, lines=longer_lines(4))
    transcript = recording.transcript
    as_the_old_check_left_it(transcript)
    live = Translation.objects.create(transcript=transcript, how="again", lines=1)
    the_upgrade_step()
    assert list(Translation.objects.all()) == [live]


def test_a_mended_run_opens_only_the_lines_handed_back(
    admin, tmp_path, settings, monkeypatch
):
    engine_on(monkeypatch)
    recording = a_spanish_call(admin, tmp_path, settings, lines=longer_lines(6))
    transcript = recording.transcript
    kept_back = {one.text for one in transcript.segments.order_by("start")[:2]}
    assert as_the_old_check_left_it(transcript, texts=kept_back) == 2
    the_upgrade_step()
    row = Translation.objects.get()
    assert row.lines == 2
    calls = engine_answering(monkeypatch, lambda numbers, call: english_of(numbers))
    translation.run(row.pk)
    row.refresh_from_db()
    assert [len(one["numbers"]) for one in calls] == [2]
    assert row.lines == 2 and row.lines_written == 2
    # The four lines written properly before are as they were.
    before = transcript.segments.filter(english="An English written before.")
    assert before.count() == 4


def test_the_changelog_says_what_changed():
    changelog = (HERE / "CHANGELOG.md").read_text(encoding="utf-8")
    section = changelog.split("## v1.320.3", 1)[1].split("\n## ", 1)[0]
    assert "Models: unchanged" in section and "Database: migrates" in section
    assert "handed back" in section

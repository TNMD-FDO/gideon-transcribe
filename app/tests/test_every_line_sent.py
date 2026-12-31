"""Every line is sent for English where a language was chosen (v1.320.4;
Phase 1 chapter 7, "Translation from the words as spoken").

Cohere Transcribe names no language, so under Spanish each line is labelled
Spanish or English by its small words, and a line labelled English was not
sent for English. On the office's server a Recording kept Spanish inside
lines labelled English for that. Every other language chosen in the box
already carries the one language on every line, so every line was sent;
from this Release Spanish is the same.

A dry run on 2026-12-31, by counts alone and writing nothing: asked under
the language chosen, the language model gave back all 157 plainly English
lines as they were and wrote English for the Spanish in mixed ones; asked
under the label English it gave all 186 back unchanged.
"""

from __future__ import annotations

import importlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from core import assistant, engine, prompts, translation
from core.assistant import Translation
from core.audit import Row
from core.models import User
from django.apps import apps as real_apps
from tests.helpers import signed_in
from tests.test_translation import (
    QWEN,
    a_spanish_call,
    engine_on,
    numbers_asked,
)

PASSWORD = "a-long-enough-password"
HERE = Path(__file__).resolve().parent.parent.parent
COHERE = {"settings_used": {"recogniser": "cohere-transcribe"}}

# A made-up call: two lines in Spanish, one plainly in English, and one that
# changes language part way and so was labelled English by its small words.
PLAIN = "Which papers did you bring with you?"
MIXED = "I told him that the car is en la casa de mi hermana."
MIXED_ENGLISH = "I told him that the car is at my sister's house."
LINES = (
    (0.0, "Marisol", "¿Hablaste con el abogado ayer?", "es"),
    (4.0, "Esteban", PLAIN, "en"),
    (8.0, "Marisol", MIXED, "en"),
    (12.0, "Esteban", "Sí, dijo que la audiencia es el catorce.", "es"),
)


@pytest.fixture
def admin(db):
    return User.objects.create_local_admin("adm", PASSWORD)


def a_chosen_call(person, tmp_path, settings, *, chosen="es", by=COHERE, lines=LINES):
    """A translated call written by Cohere Transcribe with Spanish chosen in
    the box, unless told otherwise."""
    recording = a_spanish_call(person, tmp_path, settings, lines=lines)
    recording.spoken_language = chosen
    recording.save(update_fields=["spoken_language"])
    transcript = recording.transcript
    transcript.provenance = {"run-1": by}
    transcript.save(update_fields=["provenance"])
    return recording


def a_model_that_leaves_english_alone(monkeypatch):
    """The engine as the dry run found it: a line already in English comes
    back as it is, the Spanish in a mixed line is written in English, and a
    Spanish line gets an English. Keeps what it was sent."""
    sent: list[str] = []

    def complete(messages, **options):
        user = messages[-1]["content"]
        sent.append(user)
        out = []
        for line in user.splitlines():
            if "(context, do not answer)" in line or not line.startswith("["):
                continue
            number = int(line[1 : line.index("]")])
            if line.endswith(PLAIN):
                english = PLAIN
            elif line.endswith(MIXED):
                english = MIXED_ENGLISH
            else:
                english = f"English of line {number}"
            out.append({"n": number, "english": english})
        return {
            "text": json.dumps({"lines": out}),
            "finish_reason": "stop",
            "model": "qwen-chat",
            "input_tokens": 10,
            "output_tokens": 10,
        }

    monkeypatch.setattr(engine, "complete", complete)
    return sent


def last_call() -> Row:
    return Row.objects.filter(event="AI assistant call").order_by("-at").first()


# Which Transcripts --------------------------------------------------------------------


def test_every_line_is_for_a_language_chosen_under_cohere_transcribe(
    admin, tmp_path, settings
):
    recording = a_chosen_call(admin, tmp_path, settings)
    transcript = recording.transcript
    assert translation.every_line(transcript)
    # "Not sure" names no language: Qwen3-ASR writes those and says each
    # piece's language itself, so they go as they always did.
    recording.spoken_language = ""
    recording.save(update_fields=["spoken_language"])
    assert not translation.every_line(transcript)
    # English chosen: nothing is in another language to send.
    recording.spoken_language = "en"
    recording.save(update_fields=["spoken_language"])
    assert not translation.every_line(transcript)
    # No tick: the labels decide, as before.
    recording.spoken_language = "es"
    recording.translate = False
    recording.save(update_fields=["spoken_language", "translate"])
    assert not translation.every_line(transcript)
    assert not translation.every_line(None)


def test_a_transcript_qwen3_asr_wrote_goes_as_it_always_did(admin, tmp_path, settings):
    recording = a_chosen_call(admin, tmp_path, settings, by=QWEN)
    transcript = recording.transcript
    assert not translation.every_line(transcript)
    assert [one.text for one in translation.to_do(transcript)] == [
        LINES[0][2],
        LINES[3][2],
    ]


def test_a_line_labelled_english_waits_only_where_every_line_is_sent():
    line = SimpleNamespace(text=PLAIN, language="en", english="", english_of="")
    assert not translation.awaits(line)
    assert translation.awaits(line, True)
    line.english, line.english_of = PLAIN, translation.signature(PLAIN)
    assert not translation.awaits(line, True)
    # A line with no words waits for nothing either way.
    line.text = "  "
    assert not translation.awaits(line, True)


# The check ----------------------------------------------------------------------------


def test_a_line_labelled_english_is_taken_the_same_at_the_first_answer():
    lines = [
        prompts.Line(1, 1, 0.0, "A", PLAIN),
        prompts.Line(2, 2, 4.0, "B", "¿Dónde dejaste el carro anoche?"),
    ]
    window = {"asked": lines, "context": []}
    raw = [{"n": one.number, "english": one.text} for one in lines]
    kept, left = translation.sort_answer(raw, window, plain=frozenset({1}))
    # The English line as it is; the Spanish line handed back is asked again.
    assert kept == {1: PLAIN}
    assert left == {2: translation.SAME}


# The run ------------------------------------------------------------------------------


def test_the_run_sends_every_line_under_the_language_chosen(
    admin, tmp_path, settings, monkeypatch
):
    engine_on(monkeypatch)
    recording = a_chosen_call(admin, tmp_path, settings)
    transcript = recording.transcript
    sent = a_model_that_leaves_english_alone(monkeypatch)
    row = translation.queue_run(recording)
    assert row.lines == 4
    translation.run(row.pk)
    row.refresh_from_db()
    # One window of all four lines, and nothing asked a second time: the
    # English line that came back the same was taken at the first answer.
    assert len(sent) == 1 and numbers_asked(sent[0]) == [1, 2, 3, 4]
    # Every line goes under the language chosen, the lines labelled English
    # too: told a line is English, the engine gives it back whatever it holds.
    assert sent[0].count(" (es) ") == 4 and "(en)" not in sent[0]
    assert row.state == assistant.DONE and row.reason_class == ""
    assert row.lines == 4 and row.lines_written == 4 and row.lines_missing == 0
    by_text = {one.text: one for one in transcript.segments.all()}
    assert by_text[PLAIN].english == PLAIN
    assert by_text[MIXED].english == MIXED_ENGLISH
    assert by_text[LINES[0][2]].english == "English of line 1"
    # The labels are as the count gave them; only what is sent has moved.
    assert by_text[PLAIN].language == "en" and by_text[MIXED].language == "en"
    assert not translation.awaits_any(transcript)
    assert translation.left_out(transcript) == {}
    assert translation.words(transcript) == ("English ready", "ok")
    details = last_call().details
    assert details["every_line"] is True and details["labelled_english"] == 2
    assert details["handed_back"] == 0 and details["passes"] == 1
    # Counts only: no word of the Recording is in the row.
    assert "papers" not in json.dumps(details)


def test_a_qwen3_asr_run_sends_what_it_sent_before(
    admin, tmp_path, settings, monkeypatch
):
    engine_on(monkeypatch)
    recording = a_chosen_call(admin, tmp_path, settings, chosen="", by=QWEN)
    transcript = recording.transcript
    sent = a_model_that_leaves_english_alone(monkeypatch)
    row = translation.queue_run(recording)
    assert row.lines == 2
    translation.run(row.pk)
    row.refresh_from_db()
    assert len(sent) == 1 and numbers_asked(sent[0]) == [1, 4]
    # Each line under its own label, the English ones there as context only.
    assert sent[0].count(" (es) ") == 2
    assert row.lines_written == 2 and row.lines_missing == 0
    by_text = {one.text: one for one in transcript.segments.all()}
    assert by_text[PLAIN].english == "" and by_text[MIXED].english == ""
    details = last_call().details
    assert details["every_line"] is False and details["labelled_english"] == 0


def test_a_correction_to_an_english_line_has_it_written_again(
    admin, tmp_path, settings, monkeypatch
):
    engine_on(monkeypatch)
    recording = a_chosen_call(admin, tmp_path, settings)
    transcript = recording.transcript
    a_model_that_leaves_english_alone(monkeypatch)
    translation.run(translation.queue_run(recording).pk)
    line = transcript.segments.get(text=PLAIN)
    line.text = "Which papers did you bring today?"
    line.save(update_fields=["text"])
    # Its English is stale, as a Spanish line's is after a Correction.
    assert [one.pk for one in translation.to_do(transcript)] == [line.pk]


# The pages ----------------------------------------------------------------------------


def test_the_page_marks_an_english_line_as_waiting_until_it_is_written(
    client, admin, tmp_path, settings, monkeypatch
):
    engine_on(monkeypatch)
    recording = a_chosen_call(admin, tmp_path, settings)
    signed_in(client, admin)
    told = client.get(f"/recording/{recording.pk}/segments").json()
    assert told["translation"]["every"] is True
    assert [one["awaits"] for one in told["segments"]] == [True, True, True, True]
    a_model_that_leaves_english_alone(monkeypatch)
    translation.run(translation.queue_run(recording).pk)
    told = client.get(f"/recording/{recording.pk}/segments").json()
    assert [one["awaits"] for one in told["segments"]] == [False] * 4
    assert told["segments"][1]["english"] == PLAIN


def test_the_page_script_knows_an_english_line_can_wait():
    script = (HERE / "app" / "static" / "viewer.js").read_text(encoding="utf-8")
    assert "translationState.every" in script


# The Recordings translated before this Release ----------------------------------------


def as_before_this_release(transcript):
    """The Spanish lines written, the lines labelled English never sent."""
    for one in transcript.segments.filter(language="es"):
        one.english = "An English written before."
        one.english_of = translation.signature(one.text)
        one.save(update_fields=["english", "english_of"])


def the_upgrade_step():
    module = importlib.import_module("core.migrations.0141_every_line_sent")
    module.queue_the_runs(real_apps, None)


def test_the_upgrade_queues_a_run_for_the_lines_never_sent(
    admin, tmp_path, settings, monkeypatch
):
    engine_on(monkeypatch)
    recording = a_chosen_call(admin, tmp_path, settings)
    transcript = recording.transcript
    as_before_this_release(transcript)
    the_upgrade_step()
    row = Translation.objects.get()
    assert row.transcript_id == transcript.pk and row.state == assistant.QUEUED
    assert row.how == translation.EVERY_LINE and row.lines == 2
    assert translation.words(transcript) == ("English to follow", "warn")
    # Run twice, the step queues nothing more: one live run a Transcript.
    the_upgrade_step()
    assert Translation.objects.count() == 1
    assert row in translation.queued_without_a_task(older_than_seconds=-1)

    sent = a_model_that_leaves_english_alone(monkeypatch)
    translation.run(row.pk)
    row.refresh_from_db()
    # Only the two lines never sent are asked for; the others are context.
    assert len(sent) == 1 and numbers_asked(sent[0]) == [2, 3]
    assert row.state == assistant.DONE and row.lines == 2 and row.lines_written == 2
    by_text = {one.text: one for one in transcript.segments.all()}
    assert by_text[PLAIN].english == PLAIN
    assert by_text[MIXED].english == MIXED_ENGLISH
    assert by_text[LINES[0][2]].english == "An English written before."
    details = last_call().details
    assert details["how"] == translation.EVERY_LINE
    assert details["labelled_english"] == 2 and details["reopened"] == 0
    queued = Row.objects.filter(event="Translation queued").order_by("-at").first()
    assert queued.details["how"] == translation.EVERY_LINE
    assert queued.details["lines"] == 2


@pytest.mark.parametrize(
    ("chosen", "by", "translate"),
    [
        ("", QWEN, True),  # Not sure: Qwen3-ASR wrote it
        ("es", QWEN, True),  # the Panel's row set back to Qwen3-ASR
        ("en", COHERE, True),  # English chosen
        ("es", COHERE, False),  # no tick
    ],
)
def test_the_upgrade_leaves_every_other_transcript_alone(
    admin, tmp_path, settings, monkeypatch, chosen, by, translate
):
    engine_on(monkeypatch)
    recording = a_chosen_call(admin, tmp_path, settings, chosen=chosen, by=by)
    recording.translate = translate
    recording.save(update_fields=["translate"])
    as_before_this_release(recording.transcript)
    the_upgrade_step()
    assert not Translation.objects.exists()


def test_the_upgrade_does_not_queue_beside_a_run_already_live(
    admin, tmp_path, settings, monkeypatch
):
    engine_on(monkeypatch)
    recording = a_chosen_call(admin, tmp_path, settings)
    transcript = recording.transcript
    as_before_this_release(transcript)
    live = Translation.objects.create(transcript=transcript, how="again", lines=1)
    the_upgrade_step()
    assert list(Translation.objects.all()) == [live]


def test_the_changelog_says_what_changed():
    changelog = (HERE / "CHANGELOG.md").read_text(encoding="utf-8")
    section = changelog.split("## v1.320.4", 1)[1].split("\n## ", 1)[0]
    assert "Models: unchanged" in section and "Database: migrates" in section
    assert "every line" in section

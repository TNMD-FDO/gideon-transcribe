"""A Recording deleted while the assistant is at work on it (v1.320.2).

On 30 December 2026 a Recording was deleted while its video was being
enriched and its lines translated. Both tasks then tried to save to rows
that had gone with it, and ended as failed with error traces in the log.
Nothing was hung and nothing was left behind, but a deletion is not a
failure: the task now stops with one plain line and no error. A writer
whose row is still there fails as loudly as it always did.
"""

from __future__ import annotations

import logging
from pathlib import Path

import pytest
from core import assistant, audit, engine, tasks, translation
from core.cases import Case
from core.jobs import Transcript
from core.models import User
from core.recordings import Batch, MediaState, Recording

PASSWORD = "a-long-enough-password"
HERE = Path(__file__).resolve().parent.parent.parent


@pytest.fixture
def person(db):
    return User.objects.create_local_admin("keeper", PASSWORD)


@pytest.fixture
def transcript(person):
    recording = Recording.objects.create(
        batch=Batch.objects.create(user=person),
        user=person,
        case=Case.objects.create(owner=person, name="Harbour"),
        title="one",
        original_filename="one.mp4",
        media_state=MediaState.READY,
    )
    return Transcript.objects.create(recording=recording, language="es")


def delete_the_recording(transcript) -> None:
    Recording.objects.filter(pk=transcript.recording_id).delete()
    assert not Transcript.objects.filter(pk=transcript.pk).exists()


def errors_in(caplog) -> list:
    return [one for one in caplog.records if one.levelno >= logging.ERROR]


# The last resort every writer shares ---------------------------------------------


def test_a_writer_whose_row_was_deleted_stops_without_an_error(transcript, caplog):
    row = assistant.Translation.objects.create(
        transcript=transcript, state=assistant.RUNNING
    )
    delete_the_recording(transcript)
    caplog.set_level("INFO", logger="transcribe.tasks")
    with tasks.or_failed(assistant.Translation, row.pk):
        raise Transcript.DoesNotExist("the row went")
    assert errors_in(caplog) == []
    assert "was deleted while its task was at work" in caplog.text
    # The line names the row and the kind of error, never a word of content.
    assert str(row.pk) in caplog.text and "DoesNotExist" in caplog.text


def test_a_writer_whose_row_is_still_there_fails_as_before(transcript, caplog):
    row = assistant.Translation.objects.create(
        transcript=transcript, state=assistant.RUNNING
    )
    caplog.set_level("INFO", logger="transcribe.tasks")
    last_resort = tasks.or_failed(assistant.Translation, row.pk)
    with pytest.raises(RuntimeError), last_resort:
        raise RuntimeError("a slip")
    row.refresh_from_db()
    assert row.state == assistant.FAILED and row.reason_class == engine.INTERNAL
    assert len(errors_in(caplog)) == 1


def test_not_knowing_whether_the_row_is_there_hides_nothing(monkeypatch):
    class Broken:
        __name__ = "Broken"

        class objects:  # noqa: N801 - stands in for a manager
            @staticmethod
            def filter(**fields):
                raise RuntimeError("the database is away")

    assert tasks._gone(Broken, "1") is False


# The translation ------------------------------------------------------------------


def test_a_translation_whose_recording_was_deleted_ends_quietly(
    transcript, monkeypatch, caplog
):
    row = assistant.Translation.objects.create(
        transcript=transcript, state=assistant.QUEUED
    )

    def run(translation_id, attempt):
        # What the server did: the window's English came back, and the write
        # found no transcript to lock.
        delete_the_recording(transcript)
        translation._write(transcript, {"1": "the English"}, {"1": "las palabras"})

    monkeypatch.setattr(translation, "run", run)
    with caplog.at_level("INFO"):
        tasks.translate_lines(str(row.pk))
    assert errors_in(caplog) == []
    assert not assistant.Translation.objects.filter(pk=row.pk).exists()


# The vision -----------------------------------------------------------------------


@pytest.fixture
def no_plan(monkeypatch):
    monkeypatch.setattr(
        assistant,
        "prepare_plan",
        lambda recording, transcript: {"descriptions": 0, "parts": 0},
    )


def test_a_preparation_whose_recording_was_deleted_stops_without_an_error(
    transcript, no_plan, monkeypatch, caplog
):
    def deleted_then_broken(recording):
        # A description coming back to a transcript that has gone: the save
        # breaks in the database, not at the engine.
        delete_the_recording(transcript)
        raise RuntimeError("no row to save to")

    monkeypatch.setattr(assistant, "playable_video", deleted_then_broken)
    before = audit.Row.objects.count()
    with caplog.at_level("INFO", logger="transcribe.assistant"):
        assert assistant.prepare(transcript) is False
    assert errors_in(caplog) == []
    assert "stopped: its Recording was deleted" in caplog.text
    # Nothing failed, so nothing is written down as a failed enrichment.
    assert audit.Row.objects.count() == before


def test_a_preparation_deleted_as_the_engine_gave_a_problem_stops_too(
    transcript, no_plan, monkeypatch, caplog
):
    def deleted_then_refused(recording):
        delete_the_recording(transcript)
        raise engine.Problem(engine.ERROR, "the engine said no")

    monkeypatch.setattr(assistant, "playable_video", deleted_then_refused)
    before = audit.Row.objects.count()
    with caplog.at_level("INFO", logger="transcribe.assistant"):
        assert assistant.prepare(transcript) is False
    assert errors_in(caplog) == []
    assert audit.Row.objects.count() == before


def test_the_vision_task_ends_quietly_when_the_recording_goes(
    transcript, monkeypatch, caplog
):
    transcript.prepare_state = assistant.QUEUED
    transcript.save(update_fields=["prepare_state"])
    monkeypatch.setattr(assistant, "playable_video", lambda recording: True)

    def prepare(found, **more):
        delete_the_recording(transcript)
        raise RuntimeError("something before or after the preparation")

    monkeypatch.setattr(assistant, "prepare", prepare)
    with caplog.at_level("INFO"):
        tasks.prepare_video(str(transcript.pk))
    assert errors_in(caplog) == []


def test_a_preparation_that_breaks_with_its_row_there_still_says_failed(
    transcript, no_plan, monkeypatch, caplog
):
    def broken(recording):
        raise RuntimeError("not the engine's doing")

    monkeypatch.setattr(assistant, "playable_video", broken)
    with caplog.at_level("INFO", logger="transcribe.assistant"):
        assert assistant.prepare(transcript) is False
    transcript.refresh_from_db()
    assert transcript.prepare_state == assistant.FAILED
    assert transcript.prepare_reason == engine.INTERNAL
    assert len(errors_in(caplog)) == 1


# Written down ---------------------------------------------------------------------


def test_the_changelog_says_what_changed():
    changelog = (HERE / "CHANGELOG.md").read_text(encoding="utf-8")
    section = changelog.split("## v1.320.2", 1)[1].split("\n## ", 1)[0]
    assert "Models: unchanged" in section and "Database: unchanged" in section
    assert "deleted" in section

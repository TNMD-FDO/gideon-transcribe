"""The code review of 11 December 2026 (v1.268.0): the rules it fixed, kept.

A Live recording whose page died is ended by the minute sweep, with what had
arrived, and one only paused is left alone; a job the queue gives up on
takes its own row with it; a video's preparation never leaves itself
"running"; a Preservation copy left "making" is taken up again; six seconds
of silence from the service hold the Jobs out there and do not fail them; a
Recording's Playback copy is asked for once at a time; one Clip comes down
as a stream; a Recording deleted while it uploads takes its pieces with it;
a working folder left in scratch/ goes after a day; the old dumps are
pruned on every way out of a backup and at the end of an upgrade.
"""

from __future__ import annotations

import io
import json
import os
import time
import zipfile
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest
from core import (
    assistant,
    engine,
    lifecycle,
    live,
    preservation,
    queue,
    settings_store,
    sweeping,
    tasks,
    uploads,
    whisperx,
)
from core.cases import Case
from core.clips import Clip, RenderState
from core.jobs import Job, JobState, Reason, Run, Segment, Transcript
from core.models import User
from core.recordings import Batch, MediaState, Recording, Side
from django.utils import timezone
from procrastinate import exceptions
from tests.helpers import signed_in

PASSWORD = "a-long-enough-password"
HERE = Path(__file__).resolve().parent.parent.parent
SCRIPT = (HERE / "transcribe").read_text(encoding="utf-8")


@pytest.fixture(autouse=True)
def room(monkeypatch):
    monkeypatch.setattr(uploads, "free_disk_bytes", lambda: 10**15)


@pytest.fixture(autouse=True)
def switches(db):
    settings_store.set_to("folder_management", True)
    settings_store.set_to("live_recording", True)
    settings_store.set_to("clips_available", True)


@pytest.fixture
def person(db):
    return User.objects.create_local_admin("keeper", PASSWORD)


@pytest.fixture
def a_case(person):
    return Case.objects.create(owner=person, name="Harbour")


def a_recording(person, case=None, *, state=MediaState.READY, **more):
    return Recording.objects.create(
        batch=Batch.objects.create(user=person),
        user=person,
        case=case,
        title=more.pop("title", "one"),
        original_filename="one.mp4",
        media_state=state,
        **more,
    )


def a_job(recording, *, service_job_id="s1", state=JobState.QUEUED):
    side = recording.sides.first() or Side.objects.create(
        recording=recording, number=1, kind=Side.WHOLE, name=""
    )
    job = Job.objects.create(recording=recording, batch=recording.batch, state=state)
    Run.objects.create(job=job, side=side, service_job_id=service_job_id)
    return job


def aged(path: Path, hours: float) -> None:
    then = time.time() - hours * 3600
    os.utime(path, (then, then))


# A Live recording left open ----------------------------------------------------


def a_live_upload(recording, tmp_path, name="tus1", body=b"\x1aE\xdf\xa3sound"):
    live.note_upload(recording, name)
    pieces = tmp_path / "uploads" / name
    pieces.write_bytes(body)
    pieces.with_name(f"{name}.info").write_text(
        json.dumps({"MetaData": {"recording": str(recording.pk)}}), encoding="utf-8"
    )
    return pieces


def test_a_live_recording_nothing_arrived_for_is_ended_with_what_came(
    person, a_case, tmp_path, monkeypatch
):
    asked = []
    monkeypatch.setattr(
        tasks.prepare_recording, "defer", lambda **fields: asked.append(fields)
    )
    paused = live.start(person, a_case)
    fresh = a_live_upload(paused, tmp_path, "tus1")
    aged(fresh, 1)
    left = live.start(person, a_case)
    stale = a_live_upload(left, tmp_path, "tus2")
    aged(stale, 3)

    assert live.end_those_left_open() == 1

    paused.refresh_from_db()
    left.refresh_from_db()
    # An hour's quiet is a Pause; the recording goes on.
    assert paused.media_state == MediaState.UPLOADING and not paused.live["ended"]
    assert fresh.exists()
    # Three hours' is a page that died: ended, and its sound taken in.
    assert left.live["ended"] == "quiet"
    assert left.media_state == MediaState.CHECKING
    assert left.original_path.read_bytes() == b"\x1aE\xdf\xa3sound"
    assert not stale.exists()
    assert asked == [{"recording_id": str(left.pk)}]
    assert "two hours" in live.provenance_rows(left)[0][1]
    # Nothing left to end the second time round.
    assert live.end_those_left_open() == 0


def test_one_that_never_sent_a_byte_says_so(person, a_case):
    recording = live.start(person, a_case)
    Recording.objects.filter(pk=recording.pk).update(
        created=timezone.now() - timedelta(hours=3)
    )
    assert live.end_those_left_open() == 1
    recording.refresh_from_db()
    assert recording.media_state == MediaState.FAILED
    assert "before any sound arrived" in recording.failure_message


def test_one_stopped_whose_last_piece_never_came_is_taken_in(
    person, a_case, tmp_path, monkeypatch
):
    monkeypatch.setattr(tasks.prepare_recording, "defer", lambda **fields: None)
    recording = live.start(person, a_case)
    pieces = a_live_upload(recording, tmp_path)
    live.ended(recording, how="stop")
    recording.refresh_from_db()
    # Stop leaves the taking to the upload's own finish.
    assert recording.media_state == MediaState.UPLOADING
    aged(pieces, 3)
    assert live.end_those_left_open() == 1
    recording.refresh_from_db()
    assert recording.media_state == MediaState.CHECKING
    assert recording.live["ended"] == "stop"


def test_the_minute_sweep_ends_them():
    import inspect

    assert "end_those_left_open" in inspect.getsource(tasks.keep_the_queue_moving)


# A job the queue gave up on ----------------------------------------------------


def test_a_recording_left_checking_fails_and_offers_retry(person, a_case):
    recording = a_recording(person, a_case, state=MediaState.CHECKING)
    assert tasks.give_up_on("prepare_recording", {"recording_id": str(recording.pk)})
    recording.refresh_from_db()
    assert recording.media_state == MediaState.FAILED
    assert recording.refusal_class == Reason.INTERNAL
    # One that got through is left as it is.
    ready = a_recording(person, a_case)
    assert not tasks.give_up_on("prepare_recording", {"recording_id": str(ready.pk)})
    ready.refresh_from_db()
    assert ready.media_state == MediaState.READY


def test_a_video_left_preparing_and_a_check_left_running_fail(person, a_case):
    transcript = Transcript.objects.create(
        recording=a_recording(person, a_case),
        language="en",
        prepare_state=assistant.PREPARING,
    )
    assert tasks.give_up_on("prepare_video", {"transcript_id": str(transcript.pk)})
    transcript.refresh_from_db()
    assert transcript.prepare_state == assistant.FAILED
    assert transcript.prepare_reason == engine.INTERNAL

    check = assistant.SpeakerCheck.objects.create(
        transcript=transcript, state=assistant.RUNNING
    )
    assert tasks.give_up_on("check_speakers", {"check_id": str(check.pk)})
    check.refresh_from_db()
    assert check.state == assistant.FAILED and check.reason_class == engine.INTERNAL
    # Ended already: nothing to do, and nothing changed.
    assert not tasks.give_up_on("check_speakers", {"check_id": str(check.pk)})
    # A job that names no row of the app's needs nothing done.
    assert not tasks.give_up_on("sweep_the_disk", {"timestamp": 0})
    assert not tasks.give_up_on("write_summary", {})


def test_a_copy_left_making_fails_and_one_handed_back_is_made(person, a_case):
    recording = a_recording(person, a_case)
    recording.folder.mkdir(parents=True, exist_ok=True)
    stuck = preservation.start(a_case, person)
    preservation.PreservationCopy.objects.filter(pk=stuck.pk).update(
        state=preservation.MAKING
    )
    # Handed back by the queue after its worker stopped: made, not passed by.
    preservation.make(str(stuck.pk))
    stuck.refresh_from_db()
    assert stuck.state == preservation.READY

    again = preservation.start(a_case, person)
    preservation.PreservationCopy.objects.filter(pk=again.pk).update(
        state=preservation.MAKING
    )
    assert tasks.give_up_on("make_preservation_copy", {"copy_id": str(again.pk)})
    again.refresh_from_db()
    assert again.state == preservation.FAILED
    assert preservation.under_way(a_case) is None


def test_the_stalled_sweep_marks_the_row_as_it_fails_the_job(monkeypatch):
    import asyncio

    seen = []
    monkeypatch.setattr(
        tasks, "give_up_on", lambda name, args: seen.append((name, args))
    )

    class Manager:
        async def get_stalled_jobs(self):
            return [
                SimpleNamespace(
                    id=7,
                    task_name="prepare_video",
                    attempts=2,
                    task_kwargs={"transcript_id": "t"},
                )
            ]

        async def retry_job(self, job):
            raise AssertionError("given up on, not retried")

        async def finish_job(self, job, status, delete_job):
            seen.append(status.value)

    original = tasks.app.job_manager
    tasks.app.job_manager = Manager()
    try:
        asyncio.run(tasks.retry_stalled_jobs.func(0))
    finally:
        tasks.app.job_manager = original
    assert seen == ["failed", ("prepare_video", {"transcript_id": "t"})]


def test_a_preparation_that_breaks_says_failed_not_running(person, a_case, monkeypatch):
    transcript = Transcript.objects.create(
        recording=a_recording(person, a_case), language="en"
    )

    def broken(recording):
        raise RuntimeError("not the engine's doing")

    monkeypatch.setattr(assistant, "playable_video", broken)
    monkeypatch.setattr(
        assistant,
        "prepare_plan",
        lambda recording, transcript: {"descriptions": 0, "parts": 0},
    )
    assert assistant.prepare(transcript) is False
    transcript.refresh_from_db()
    assert transcript.prepare_state == assistant.FAILED
    assert transcript.prepare_reason == engine.INTERNAL


def test_a_speaker_check_that_breaks_says_failed_not_running(
    person, a_case, monkeypatch
):
    from core import speaker_check

    transcript = Transcript.objects.create(
        recording=a_recording(person, a_case), language="en"
    )
    check = assistant.SpeakerCheck.objects.create(transcript=transcript)

    def broken(check_id, attempt=1):
        assistant.SpeakerCheck.objects.filter(pk=check_id).update(
            state=assistant.RUNNING
        )
        raise RuntimeError("not the engine's doing")

    monkeypatch.setattr(speaker_check, "run", broken)
    with pytest.raises(RuntimeError):
        tasks.check_speakers.func(str(check.pk))
    check.refresh_from_db()
    assert check.state == assistant.FAILED and check.reason_class == engine.INTERNAL


def test_a_reading_of_the_lines_in_doubt_that_breaks_says_failed(
    person, a_case, monkeypatch
):
    from core import voices_first

    transcript = Transcript.objects.create(
        recording=a_recording(person, a_case), language="en"
    )
    check = assistant.SpeakerCheck.objects.create(
        transcript=transcript, second_look={"reading": {"state": "running"}}
    )

    def broken(check_id):
        raise RuntimeError("not the engine's doing")

    monkeypatch.setattr(voices_first, "read_doubts", broken)
    with pytest.raises(RuntimeError):
        tasks.read_doubts.func(str(check.pk))
    check.refresh_from_db()
    assert check.second_look["reading"]["state"] == "failed"


def test_every_writer_named_for_the_give_up_is_a_row_with_those_fields():
    for name, (model, named, state, reason) in tasks._writers().items():
        fields = {one.name for one in model._meta.get_fields()}
        assert {state, reason} <= fields, name
        assert named.endswith("_id"), name


def test_a_question_on_an_incident_reaches_its_answering(monkeypatch):
    # The task named a row that never existed, so it stopped on its first
    # line and every question asked about an incident waited for good.
    import uuid

    from core import incident_chat

    reached = []
    monkeypatch.setattr(
        incident_chat,
        "answer_incident_turn",
        lambda turn_id, attempt=1: reached.append(turn_id),
    )
    turn = str(uuid.uuid4())
    tasks.answer_incident_turn.func(turn)
    assert reached == [turn]


# The service gone quiet --------------------------------------------------------


def away():
    raise whisperx.ServiceError("connection refused", "service_unreachable")


def test_a_silent_service_holds_the_jobs_and_the_poll_asks_on(
    person, a_case, monkeypatch
):
    job = a_job(a_recording(person, a_case))
    again = []
    monkeypatch.setattr(
        tasks, "_poll_again", lambda attempt, when=3: again.append((attempt, when))
    )
    monkeypatch.setattr(whisperx, "jobs", away)
    monkeypatch.setattr(whisperx, "fast_lane_configured", lambda: False)

    tasks.poll_service.func(attempt=1)
    job.refresh_from_db()
    assert job.held_since is None and again == [(2, 3)]

    tasks.poll_service.func(attempt=queue.POLLS_BEFORE_GIVING_UP)
    job.refresh_from_db()
    assert job.state == JobState.QUEUED
    assert job.held_since is not None
    assert job.failure_class == "service_unreachable"
    # Asked again, slowly, at the same strike.
    assert again[-1] == (
        queue.POLLS_BEFORE_GIVING_UP,
        tasks.POLL_SECONDS_WHILE_QUEUED,
    )

    # The service answers again: the Job is let go and goes on.
    monkeypatch.setattr(
        whisperx, "jobs", lambda lane="": [{"id": "s1", "state": "running"}]
    )
    tasks.poll_service.func(attempt=1)
    job.refresh_from_db()
    assert job.held_since is None and job.failure_class == ""
    assert job.state in JobState.LIVE
    assert job.runs.get().state == "running"


def test_a_service_that_refuses_the_app_still_fails_them_at_once(
    person, a_case, monkeypatch
):
    job = a_job(a_recording(person, a_case))

    def refused():
        raise whisperx.ServiceError("unknown token", "service_refused")

    monkeypatch.setattr(tasks, "_poll_again", lambda attempt, when=3: None)
    monkeypatch.setattr(whisperx, "jobs", refused)
    monkeypatch.setattr(whisperx, "fast_lane_configured", lambda: False)
    monkeypatch.setattr(whisperx, "delete", lambda job_id, lane="": None)
    tasks.poll_service.func(attempt=queue.POLLS_BEFORE_GIVING_UP)
    job.refresh_from_db()
    assert job.state == JobState.FAILED and job.failure_class == "service_refused"


def test_a_job_held_at_its_hand_over_is_not_let_go_by_the_poll(person, a_case):
    job = a_job(a_recording(person, a_case), service_job_id="")
    job.held_since = timezone.now()
    job.failure_class = "recogniser_unavailable"
    job.save(update_fields=["held_since", "failure_class"])
    assert not queue.release(job)
    job.refresh_from_db()
    assert job.held_since is not None


# One Playback copy at a time ---------------------------------------------------


def test_a_playback_copy_is_asked_for_under_the_recordings_own_lock(
    person, a_case, monkeypatch
):
    recording = a_recording(person, a_case, playback_ready=False)
    Recording.objects.filter(pk=recording.pk).update(
        created=timezone.now() - timedelta(hours=1)
    )
    asked = []
    waiting = {"already": False}

    def configure(**how):
        def defer(**fields):
            if waiting["already"]:
                raise exceptions.AlreadyEnqueued("one is waiting")
            asked.append({**how, **fields})

        return SimpleNamespace(defer=defer)

    monkeypatch.setattr(tasks.make_playback_copy, "configure", configure)
    assert tasks.ask_for_playback_copy(recording.pk)
    name = f"playback-{recording.pk}"
    assert asked == [
        {"lock": name, "queueing_lock": name, "recording_id": str(recording.pk)}
    ]
    # One already waiting: nothing is queued, and the sweep counts no try.
    waiting["already"] = True
    assert not tasks.ask_for_playback_copy(recording.pk)

    import inspect

    sweep = inspect.getsource(tasks.keep_the_queue_moving)
    assert "ask_for_playback_copy" in sweep
    assert "make_playback_copy.defer" not in inspect.getsource(tasks)


def test_a_copy_already_made_is_not_made_again(person, a_case, monkeypatch):
    from core import pipeline

    made = []
    monkeypatch.setattr(pipeline, "make_playback", lambda recording: made.append(1))
    done = a_recording(person, a_case, playback_ready=True)
    tasks.make_playback_copy.func(str(done.pk))
    assert made == []
    owed = a_recording(person, a_case, playback_ready=False)
    tasks.make_playback_copy.func(str(owed.pk))
    assert made == [1]


# One Clip, streamed ------------------------------------------------------------


def a_ready_clip(recording, person, *, excerpt):
    clip = Clip.objects.create(
        recording=recording,
        user=person,
        title="The warning",
        start=0.0,
        end=5.0,
        state=RenderState.READY,
        include_excerpt=excerpt,
    )
    clip.folder.mkdir(parents=True, exist_ok=True)
    clip.path.write_bytes(b"ID3 not really sound")
    return clip


def test_one_clip_comes_down_as_a_stream(person, client):
    recording = a_recording(person, playback_ready=True)
    recording.folder.mkdir(parents=True, exist_ok=True)
    transcript = Transcript.objects.create(recording=recording, language="en")
    Segment.objects.create(
        transcript=transcript, start=0, end=4, text="Good morning.", speaker="Rowe"
    )
    signed_in(client, person)

    bare = a_ready_clip(recording, person, excerpt=False)
    answer = client.get(f"/clip/{bare.pk}/download")
    assert answer.status_code == 200 and answer.streaming
    assert b"".join(answer.streaming_content) == b"ID3 not really sound"
    assert answer["Content-Disposition"].startswith("attachment; filename*=")
    bare.refresh_from_db()
    assert bare.downloads == 1

    bundled = a_ready_clip(recording, person, excerpt=True)
    answer = client.get(f"/clip/{bundled.pk}/download")
    assert answer.status_code == 200 and answer.streaming
    assert answer["Content-Type"] == "application/zip"
    bundle = zipfile.ZipFile(io.BytesIO(b"".join(answer.streaming_content)))
    kinds = sorted(Path(name).suffix for name in bundle.namelist())
    assert len(kinds) == 3 and ".srt" in kinds and ".txt" in kinds
    media = next(one for one in bundle.infolist() if one.file_size == 20)
    # Stored, not deflated: a media file does not compress.
    assert media.compress_type == zipfile.ZIP_STORED
    assert bundle.read(media) == b"ID3 not really sound"


# What no sweep removed ---------------------------------------------------------


def test_a_recording_deleted_while_it_uploads_takes_its_pieces(person, tmp_path):
    recording = a_recording(person, state=MediaState.UPLOADING)
    pieces = tmp_path / "uploads" / "abc"
    pieces.write_bytes(b"half a file")
    info = tmp_path / "uploads" / "abc.info"
    info.write_text(
        json.dumps({"MetaData": {"recording": str(recording.pk)}}), encoding="utf-8"
    )
    other = tmp_path / "uploads" / "def"
    other.write_bytes(b"somebody else's")
    (tmp_path / "uploads" / "def.info").write_text(
        json.dumps({"MetaData": {"recording": "another"}}), encoding="utf-8"
    )
    lifecycle.remove_recording(recording, cause="cancel", actor=person)
    assert not pieces.exists() and not info.exists()
    assert other.exists()


def test_a_working_folder_left_in_scratch_goes_after_a_day(person, tmp_path):
    scratch = tmp_path / "scratch"
    scratch.mkdir(exist_ok=True)
    old_still = scratch / "still-abc123"
    old_export = scratch / "tmpq1w2e3"
    new_still = scratch / "still-new456"
    someones = scratch / str(person.pk)
    for folder in (old_still, old_export, new_still, someones):
        folder.mkdir()
        (folder / "frame.jpg").write_bytes(b"picture")
    for folder in (old_still, old_export, someones):
        aged(folder, 30)
    assert sweeping.stray_working_folders() == 2
    assert not old_still.exists() and not old_export.exists()
    # One being written now, and a person's own folder, are left alone.
    assert new_still.exists() and someones.exists()


# The old dumps -----------------------------------------------------------------


def body_of(function: str) -> str:
    start = SCRIPT.index(f"\n{function}() {{")
    return SCRIPT[start : SCRIPT.index("\n}\n", start)]


def test_the_dumps_are_pruned_on_every_way_out_of_a_backup_and_an_upgrade():
    prune = body_of("prune_local_dumps")
    assert "pre-*.dump" in prune and "nightly-" in prune
    # Nothing in it can end the script: an empty folder, or no dump to find.
    assert "grep '^nightly-.*\\.dump$' || true" in prune
    backup = body_of("cmd_backup")
    off = backup[backup.index("if ! backup_on") : backup.index("for key in")]
    assert off.index("prune_local_dumps") < off.index("exit 0")
    assert "step=local-dumps\n  prune_local_dumps" in backup
    failure = body_of("record_backup_failure")
    assert failure.index("prune_local_dumps") < failure.index("exit 1")
    upgrade = body_of("finish_the_upgrade")
    assert upgrade.index("prune_local_dumps") < upgrade.index("cmd_check")

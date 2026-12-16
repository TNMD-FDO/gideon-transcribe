"""A Process again joins the Batch a person already has going (v1.288.0).

Three car cameras had meant three waits: Process again made a Batch of one,
a person has one unfinished Batch at a time, and each press after the first
was refused until the one before had finished, audio made again and all.
Now a press made while the person's own Process again Batch is still going
joins that Batch. The rule stands; the Batch grows, up to the office's files
per Batch. An upload Batch still refuses.

A Batch that holds several Recordings made its Cancel matter: it had removed
the Recordings themselves, where the specification says a cancelled Process
again gives up only the new work. So that is built here too, and the old
Transcript is locked from the press, not only from the Job.
"""

from pathlib import Path

import pytest
from core import audit, pages, pipeline, settings_store, tasks, viewer, whisperx
from core.jobs import Job, JobState, Transcript
from core.models import User
from core.recordings import Batch, MediaState, Recording, Refusal, Side
from tests.helpers import signed_in

PASSWORD = "a-long-enough-password"
ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def person(db, tmp_path, settings):
    settings.DATA_DIR = tmp_path
    settings.SCRATCH_DIR = tmp_path / "scratch"
    return User.objects.create_local_admin("again", PASSWORD)


@pytest.fixture
def service(monkeypatch):
    """The service answering, and the media worker's task only noted."""
    asked = []
    monkeypatch.setattr(whisperx, "is_alive", lambda: True)
    monkeypatch.setattr(
        tasks.prepare_audio_again, "defer", lambda **fields: asked.append(fields)
    )
    return asked


def done(person, title, batch=None):
    """A Recording with its Transcript, as an upload leaves it."""
    recording = Recording.objects.create(
        batch=batch or Batch.objects.create(user=person),
        user=person,
        title=title,
        original_filename=f"{title}.mp4",
        media_state=MediaState.READY,
        duration_seconds=600.0,
    )
    Transcript.objects.create(recording=recording, language="en")
    return recording


def press(client, recording):
    return client.post(
        f"/recording/{recording.pk}/process-again", "{}", "application/json"
    )


def test_a_second_press_joins_the_batch_in_progress(person, client, service):
    first, second = done(person, "car one"), done(person, "car two")
    signed_in(client, person)

    began = press(client, first)
    assert began.status_code == 200
    assert "added" not in began.json()

    joined = press(client, second)
    assert joined.status_code == 200
    said = joined.json()
    # The same Batch, and no second one made.
    assert said["batch"] == began.json()["batch"]
    assert Batch.objects.filter(is_reprocessing=True).count() == 1
    assert said["added"] == (
        "Added to the batch you have in progress: 2 recordings being processed again."
    )
    second.refresh_from_db()
    assert str(second.batch_id) == said["batch"]
    assert second.media_state == MediaState.PREPARING
    # Each has its audio made again, in the order pressed.
    assert service == [
        {"recording_id": str(first.pk)},
        {"recording_id": str(second.pk)},
    ]
    # One row a press, and the second says what it did.
    rows = list(audit.Row.objects.filter(event="Batch submitted").order_by("at", "pk"))
    assert [row.details.get("why") for row in rows] == [
        "process again",
        "process again, added to the batch in progress",
    ]


def test_a_third_counts_what_is_still_going(person, client, service):
    one, two, three = (done(person, name) for name in ("a", "b", "c"))
    signed_in(client, person)
    press(client, one)
    press(client, two)
    # The first has finished meanwhile: its audio made, its Job done.
    Recording.objects.filter(pk=one.pk).update(media_state=MediaState.READY)
    one.refresh_from_db()
    Job.objects.create(recording=one, batch=one.batch, state=JobState.DONE)

    said = press(client, three).json()
    assert said["added"].endswith("2 recordings being processed again.")
    assert one.batch.recordings.count() == 3


def test_the_batch_page_says_it_was_added(person, client, service):
    first, second = done(person, "car one"), done(person, "car two")
    signed_in(client, person)
    press(client, first)
    batch = press(client, second).json()["batch"]

    page = client.get(f"/batch/{batch}").content.decode()
    assert pages.ADDED_TO_BATCH.format(count=2) in page
    # And the Batch lists both.
    state = client.get(f"/batch/{batch}/state").json()
    assert state["reprocessing"] is True
    assert {one["title"] for one in state["recordings"]} == {"car one", "car two"}


def test_an_upload_batch_still_refuses(person, client, service):
    """Its page and its download are that upload's own."""
    upload = Batch.objects.create(user=person)
    Recording.objects.create(
        batch=upload,
        user=person,
        title="arriving",
        original_filename="arriving.mp4",
        media_state=MediaState.UPLOADING,
    )
    waiting = done(person, "an older one")
    signed_in(client, person)

    answer = press(client, waiting)
    assert answer.status_code == 409
    said = answer.json()
    assert said["reason_class"] == Refusal.BATCH_IN_PROGRESS
    assert said["error"] == "You have a batch in progress; wait for it to finish."
    assert said["batch"] == str(upload.pk)
    waiting.refresh_from_db()
    assert waiting.media_state == MediaState.READY
    assert service == []


@pytest.mark.parametrize(
    "most, words",
    [
        (2, "Your batch already holds 2 recordings; wait for it to finish."),
        (1, "Your batch already holds 1 recording; wait for it to finish."),
    ],
)
def test_a_full_batch_refuses(person, client, service, monkeypatch, most, words):
    """The office's files per Batch bounds it, as it bounds an upload."""
    monkeypatch.setattr(settings_store, "files_per_batch", lambda: most)
    recordings = [done(person, f"camera {n}") for n in range(most + 1)]
    signed_in(client, person)
    for recording in recordings[:most]:
        assert press(client, recording).status_code == 200

    answer = press(client, recordings[most])
    assert answer.status_code == 409
    said = answer.json()
    assert said["reason_class"] == Refusal.LIMIT_EXCEEDED
    assert said["error"] == words
    recordings[most].refresh_from_db()
    assert recordings[most].media_state == MediaState.READY
    assert len(service) == most


def test_somebody_elses_batch_is_neither_joined_nor_in_the_way(person, client, service):
    other = User.objects.create_local_admin("other", PASSWORD)
    theirs = Batch.objects.create(user=other, is_reprocessing=True)
    busy = done(other, "theirs", batch=theirs)
    Recording.objects.filter(pk=busy.pk).update(media_state=MediaState.PREPARING)
    mine = done(person, "mine")
    signed_in(client, person)

    said = press(client, mine).json()
    assert "added" not in said
    assert said["batch"] != str(theirs.pk)


def test_a_recording_whose_audio_is_being_made_takes_no_second_press(
    person, client, service
):
    recording = done(person, "car one")
    signed_in(client, person)
    assert press(client, recording).status_code == 200

    again = press(client, recording)
    assert again.status_code == 409
    assert again.json()["error"] == (
        "This recording is being transcribed; wait for it to finish."
    )
    assert len(service) == 1


def test_the_old_transcript_is_locked_from_the_press(person, client, service):
    """From the press, not from the Job: in a Batch of several the audio
    step can last, and a correction made meanwhile would be lost."""
    recording = done(person, "car one")
    assert viewer.being_replaced(recording) is False
    signed_in(client, person)
    press(client, recording)

    recording.refresh_from_db()
    assert viewer.being_replaced(recording) is True
    page = client.get(f"/recording/{recording.pk}").content.decode()
    assert "A new transcription is in progress" in page
    assert 'class="process-again"' not in page
    row = pages._with_their_state(Recording.objects.filter(pk=recording.pk))[0]
    assert row.being_replaced is True
    assert row.state_word == "Processing again"


# Cancel ----------------------------------------------------------------------


def test_cancel_gives_up_the_new_work_and_keeps_every_recording(
    person, client, service, monkeypatch
):
    """The specification's exception, built: a cancelled Process again
    discards only the new Job. Until v1.288.0 the Batch's Cancel removed the
    Recording itself."""
    dropped = []
    monkeypatch.setattr(
        whisperx, "delete", lambda job_id, lane="": dropped.append(job_id)
    )
    running, preparing, finished = (
        done(person, name) for name in ("running", "preparing", "finished")
    )
    signed_in(client, person)
    for recording in (running, preparing, finished):
        press(client, recording)
    batch = Batch.objects.get(is_reprocessing=True)
    # One is at the service, one still has its audio being made, one landed.
    Recording.objects.filter(pk__in=[running.pk, finished.pk]).update(
        media_state=MediaState.READY
    )
    live = Job.objects.create(recording=running, batch=batch, state=JobState.RUNNING)
    side = Side.objects.create(recording=running, number=1, kind=Side.WHOLE)
    live.runs.create(side=side, service_job_id="at-the-service")
    Job.objects.create(recording=finished, batch=batch, state=JobState.DONE)

    answer = client.post(f"/batch/{batch.pk}/cancel")
    assert answer.status_code == 200
    assert answer.json() == {"cancelled": True, "kept": True}

    # Nothing is removed, and every Transcript is still there.
    for recording in (running, preparing, finished):
        recording.refresh_from_db()
        assert recording.media_state == MediaState.READY
        assert Transcript.objects.filter(recording=recording).exists()
        assert viewer.being_replaced(recording) is False
    live.refresh_from_db()
    assert live.state == JobState.CANCELLED
    assert dropped == ["at-the-service"]
    assert not audit.Row.objects.filter(event="Recording deleted").exists()
    assert audit.Row.objects.filter(event="Job cancelled").count() == 2
    assert batch.is_finished


def test_the_media_worker_makes_no_job_for_one_cancelled_before_its_turn(
    person, client, service
):
    recording = done(person, "car one")
    signed_in(client, person)
    press(client, recording)
    client.post(f"/batch/{recording.batch_id}/cancel")

    tasks.prepare_audio_again(recording_id=str(recording.pk))
    assert not Job.objects.filter(recording=recording).exists()


def test_the_media_worker_makes_no_job_for_one_cancelled_while_it_worked(
    person, client, service, monkeypatch
):
    recording = done(person, "car one")
    signed_in(client, person)
    press(client, recording)

    def cancelled_meanwhile(one):
        client.post(f"/batch/{one.batch_id}/cancel")

    monkeypatch.setattr(pipeline, "_make_asr_audio", cancelled_meanwhile)
    tasks.prepare_audio_again(recording_id=str(recording.pk))

    assert not Job.objects.filter(recording=recording).exists()
    recording.refresh_from_db()
    assert recording.media_state == MediaState.READY


def test_cancelling_an_upload_batch_keeps_what_is_done(person, client, monkeypatch):
    """Fixed by the specification and said by the guide, and not what the
    code did: a Done Recording stays when its Batch is cancelled."""
    monkeypatch.setattr(whisperx, "delete", lambda job_id, lane="": None)
    batch = Batch.objects.create(user=person)
    landed = done(person, "landed", batch=batch)
    Job.objects.create(recording=landed, batch=batch, state=JobState.DONE)
    waiting = Recording.objects.create(
        batch=batch,
        user=person,
        title="waiting",
        original_filename="waiting.mp4",
        media_state=MediaState.READY,
    )
    Job.objects.create(recording=waiting, batch=batch, state=JobState.QUEUED)
    signed_in(client, person)

    answer = client.post(f"/batch/{batch.pk}/cancel")
    assert answer.json() == {"cancelled": True, "kept": False}
    assert Recording.objects.filter(pk=landed.pk).exists()
    assert Transcript.objects.filter(recording=landed).exists()
    assert not Recording.objects.filter(pk=waiting.pk).exists()


# The words ---------------------------------------------------------------------


def test_the_page_asks_the_right_question_before_each_cancel():
    script = (ROOT / "app" / "static" / "batch.js").read_text(encoding="utf-8")
    assert "Cancel processing again?" in script
    assert "Nothing is removed." in script
    assert "A recording that is already transcribed stays." in script


def test_the_documents_carry_the_words():
    spec = (ROOT / "docs" / "spec" / "SPEC-PHASE-1.md").read_text(encoding="utf-8")
    guide = (ROOT / "docs" / "user-guide.md").read_text(encoding="utf-8")
    glossary = (ROOT / "CONTEXT.md").read_text(encoding="utf-8")
    added = pages.ADDED_TO_BATCH.format(count="N")
    full = Refusal.MESSAGES[Refusal.BATCH_FULL].format(
        limit="N", recordings="recordings"
    )
    assert added in spec
    assert full in spec
    assert "joins that Batch" in spec
    assert "joins that batch" in guide
    assert "joins the Batch" in glossary

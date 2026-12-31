"""The background work, and when it runs.

Three queues on one image, as the specification fixes: `media` for ffmpeg and
audiowaveform, `default` for the queue and the schedules, and `llm` for the AI
assistant. Procrastinate runs them on the app's own PostgreSQL, which is why
there is no Redis, no Valkey, and no scheduler container.

Media work is CPU only. No container built from the app image ever sees a GPU.
"""

from __future__ import annotations

import contextlib
import functools
import logging

from procrastinate import exceptions
from procrastinate.contrib.django import app

log = logging.getLogger("transcribe.tasks")

# Two lines of work at the assistant (ADR 0031, v1.269.0). A job somebody is
# waiting on at a page (a chat answer, Test connection, the minute check
# that decides whether the assistant is offered at all) takes the next of
# the assistant's four lanes ahead of everything else queued; the queue
# hands out the higher number first, and every other job carries nought.
AHEAD = 10


def _in_the_background(task):
    """A task whose every engine call is background work: the engine is
    asked to answer people first, and the Panel's Background work at once
    limits how many such calls are at the engine together."""

    @functools.wraps(task)
    def run(*args, **kwargs):
        from core import engine

        with engine.background_work():
            return task(*args, **kwargs)

    return run


# One poll waiting at a time, and three seconds between them, as the
# specification fixes. Three seconds while a Run is running at the service
# (v1.134.0); while everything is still queued there is nothing to read but
# its place in the line, so thirty seconds between polls is enough, and a
# hand-over asks for a poll at once anyway.
POLL_LOCK = "whisperx-poll"
POLL_SECONDS = 3
POLL_SECONDS_WHILE_QUEUED = 30


@app.task(queue="media", name="prepare_recording")
def prepare_recording(recording_id: str) -> None:
    """Take one Recording from arrived to Ready, then start its Playback copy.

    The Playback copy is a job of its own rather than the end of this one, so
    that a Recording joins the transcription queue the moment it is Ready and
    waits for nothing.
    """
    from core import pieces, pipeline
    from core.recordings import MediaState, Recording

    recording = Recording.objects.filter(pk=recording_id).first()
    if recording is None:
        # The Recording went while this was waiting its turn: a Workspace
        # ended, or somebody cancelled. There is nothing to do and nothing
        # wrong.
        log.info("recording %s is gone; nothing to prepare", recording_id)
        return

    recording = pipeline.prepare(recording)
    if not Recording.objects.filter(pk=recording.pk).exists():
        # Cancelled or deleted while the media worker held it (v1.131.0).
        log.info("recording %s went while it was prepared", recording.pk)
        return
    if recording.media_state == MediaState.READY:
        # The line first: a Recording joins it the moment it is Ready, and the
        # Playback copy is made beside the transcription rather than before it.
        from core import live, queue

        if live.stretches_of(recording):
            # Transcribed in stretches while it recorded: only the tail is
            # left, on the Job that has been open since the first stretch.
            job = live.finish_stretches(recording)
        elif not pieces.transcription_installed():
            # The transcription piece is not installed (v1.83.0): the
            # Recording stays Ready with no Job, and keep_the_queue_moving
            # hands it over within a minute of the piece being added.
            job = None
        else:
            job = queue.make_job(recording)
        if job is not None:
            hand_over_job.defer(job_id=str(job.pk))
        ask_for_playback_copy(recording.pk)
    else:
        # A Recording that failed here has ended, and may have been the last
        # thing its Batch was waiting on.
        from core import mail

        mail.note_batch_progress(recording)


@app.task(queue="media", name="read_document")
def read_document(document_id: str) -> None:
    """A Document's pages read, split and drawn (Phase 8 chapter 4, part 1)."""
    from core import documents

    documents.read(document_id)


@app.task(queue="media", name="make_preservation_copy")
def make_preservation_copy(copy_id: str) -> None:
    """A Case's Preservation copy written and zipped (Phase 14 chapter 1). On
    the media queue: it is CPU work, as ffmpeg's is, and can take minutes."""
    from core import preservation

    preservation.make(copy_id)


@app.task(queue="media", name="read_camera_path")
def read_camera_path(path_id: str) -> None:
    """A camera's path file read again by a newer parser (Phase 12 chapter 1)."""
    from core import camera_paths

    camera_paths.read(path_id)


@app.task(queue="media", name="prepare_audio_again")
def prepare_audio_again(recording_id: str) -> None:
    """Remake a Recording's prepared audio, then put it in the line.

    Process again's first step. It runs on the media queue because it is
    ffmpeg work, and the Job is made only once the audio is there, so the
    service is never handed a file that is being rewritten under it.
    """
    from core import pipeline, queue
    from core.recordings import MediaState, Recording

    recording = Recording.objects.filter(pk=recording_id).first()
    if recording is None:
        log.info("recording %s is gone; nothing to process again", recording_id)
        return

    if recording.media_state != MediaState.PREPARING:
        # Cancelled before its turn came (v1.288.0): the Batch's Cancel put
        # it back to Ready, and there is nothing to make.
        log.info("recording %s is no longer to be processed again", recording_id)
        return

    try:
        recording = pipeline.prepare_audio_again(recording)
    except pipeline.NotWanted:
        log.info("recording %s was cancelled while its audio was made", recording_id)
        return
    if recording.media_state != MediaState.READY:
        # The audio could not be prepared, so the Recording is Failed and says
        # why. There is nothing to hand the service.
        log.warning("recording %s could not be prepared again", recording_id)
        return

    job = queue.make_job(recording)
    hand_over_job.defer(job_id=str(job.pk))


@app.task(queue="media", name="make_playback_copy")
def make_playback_copy(recording_id: str) -> None:
    """The copy the browser plays, and the peaks it draws."""
    from core import pipeline
    from core.recordings import Recording

    recording = Recording.objects.filter(pk=recording_id).first()
    if recording is None:
        return
    if recording.playback_ready:
        # Asked for a second time while the first was at it (the minute
        # sweep, v1.268.0), and the first has made it: nothing to do.
        return
    pipeline.make_playback(recording)
    # The copy is there: read the camera's stamp now, when the office says so
    # (Phase 6 chapter 1), so the case page can place the camera at once.
    from core import incidents

    incidents.after_playback(recording)


def ask_for_playback_copy(recording_id) -> bool:
    """Ask for one Recording's Playback copy; whether a job was queued.

    One at a time for a Recording, and one waiting at most (v1.268.0). The
    minute sweep counts its ten minutes from the day the row was made, which
    for the later files of a Batch is before they were uploaded, so a video
    whose copy took more than a minute was given a second, a third and a
    fourth transcode on the three minutes after, all four writing the one
    part file and filling every media slot. The lock keeps a second job
    from starting while the first runs; the queueing lock keeps a third
    from waiting; and the job that does start second finds the copy made
    and stops.
    """
    name = f"playback-{recording_id}"
    try:
        make_playback_copy.configure(lock=name, queueing_lock=name).defer(
            recording_id=str(recording_id)
        )
    except exceptions.AlreadyEnqueued:
        log.debug("a playback copy of %s is already waiting", recording_id)
        return False
    return True


@app.task(queue="llm", name="read_stamp_early")
@_in_the_background
def read_stamp_early(recording_id: str) -> None:
    """The camera's stamp, read as the playback copy lands (Phase 6 chapter 1)."""
    from core import incidents
    from core.recordings import Recording

    recording = Recording.objects.filter(pk=recording_id).first()
    if recording is not None:
        incidents.read_early(recording)


@app.task(queue="llm", name="read_stamp_again")
def read_stamp_again(recording_id: str, by_id: str = "") -> None:
    """The camera's clock read again on request (v1.101.0)."""
    from core import assistant
    from core.models import User
    from core.recordings import Recording

    recording = Recording.objects.filter(pk=recording_id).first()
    if recording is None:
        return
    by = User.objects.filter(pk=by_id).first() if by_id else None
    stamp = assistant.read_stamp(recording, asked_by=by, again=True)
    # The camera placed again from what was read (v1.101.1), where its place
    # was the clock's or a guess; a place set by hand or by the sound stands.
    if stamp.get("time"):
        from core import incidents

        for camera in recording.incident_cameras.select_related("incident"):
            if camera.placed in (
                "",
                incidents.GUESS,
                incidents.CLOCK,
                incidents.CLOCK_UNCHECKED,
            ):
                incidents.place_from_clock(camera, by=by)


@app.task(queue="media", name="match_sound")
def match_sound(camera_id: str) -> None:
    """A match queued or left running by a worker that died (v1.131.0)."""
    """One camera's sound compared with a placed camera's (Phase 6 chapter 1)."""
    from core import incidents
    from core.incidents import IncidentCamera

    camera = (
        IncidentCamera.objects.filter(pk=camera_id).select_related("recording").first()
    )
    if camera is not None and camera.match_state in (
        incidents.MATCH_QUEUED,
        incidents.MATCH_RUNNING,
    ):
        incidents.run_match(camera)


@app.task(queue="media", name="match_clock")
def match_clock(recording_id: str) -> None:
    """A clockless video's sound compared with the placed videos of its case
    (Phase 10 chapter 5, v1.186.0), for the Not-on-the-clock panel."""
    from core import clock_match

    clock_match.run(recording_id)


@app.task(queue="llm", name="propose_incident_events")
def propose_incident_events(incident_id: str, attempt: int = 1) -> None:
    """Propose events on an Incident (Phase 6 chapter 3)."""
    from core import incident_assistant
    from core.incidents import Incident

    with or_failed(
        Incident, incident_id, state="proposals_state", reason="proposals_reason"
    ):
        incident_assistant.propose(incident_id, attempt)


@app.task(queue="llm", name="propose_case_events")
def propose_case_events(case_id: str, attempt: int = 1) -> None:
    """Propose events over a whole case (Phase 10 chapter 4, v1.169.0)."""
    from core import proposals

    run = proposals.ProposalRun.objects.filter(case_id=case_id).first()
    if run is None:
        return
    with or_failed(proposals.ProposalRun, run.pk, state="state", reason="reason"):
        proposals.propose_for_case(case_id, attempt)


@app.task(queue="llm", name="compare_report")
@_in_the_background
def compare_report(comparison_id: str, attempt: int = 1) -> None:
    """Compare with the report (Phase 8 chapter 4, part 3)."""
    from core import comparison

    with or_failed(comparison.Comparison, comparison_id):
        comparison.compare(comparison_id, attempt=attempt)


@app.task(queue="llm", name="compare_when_read")
@_in_the_background
def compare_when_read(
    document_id: str, against: str, user_id, attempt: int = 1
) -> None:
    """Compare when it is read (Phase 12 chapter 11, v1.213.0): the add page's
    choice, asked for once the document's reading is done; while it is still
    being read the task asks again later."""
    from core import document_pages

    document_pages.compare_when_read(document_id, against, user_id, attempt)


@app.task(queue="llm", name="compare_report_case")
@_in_the_background
def compare_report_case(comparison_id: str, attempt: int = 1) -> None:
    """Compare with the case (Phase 10 chapter 4, v1.170.0): one child run
    per recording, in turn."""
    from core import comparison

    with or_failed(comparison.Comparison, comparison_id):
        comparison.compare_for_case(comparison_id, attempt=attempt)


@app.task(queue="llm", name="write_incident_memo")
def write_incident_memo(
    memo_id: str, attempt: int = 1, from_sheet: bool = False
) -> None:
    """The Incident memo (Phase 6 chapter 3), in two passes since v1.91.0;
    `from_sheet` is Rewrite from the sheet."""
    from core import incident_assistant

    with or_failed(incident_assistant.IncidentMemo, memo_id):
        incident_assistant.write_memo(memo_id, attempt, from_sheet=from_sheet)


@app.task(queue="default", name="hand_over_job")
def hand_over_job(job_id: str) -> None:
    """Give a Job's Sides to the WhisperX service, and start watching."""
    from core import queue
    from core.jobs import Job, JobState

    job = Job.objects.filter(pk=job_id).select_related("recording").first()
    if job is None:
        return

    job = queue.hand_over(job)
    if job.state in JobState.LIVE:
        _poll_again(1, when=0)


@app.task(queue="media", name="prepare_stretch")
def prepare_stretch(recording_id: str, number: int, attempt: int = 1) -> None:
    """Cut one closed stretch of a Live recording and send it to the service.

    The pieces the stretch needs may still be arriving when the page says it
    has closed, so a cut that comes back short is tried again in a few
    seconds, a few times; after that, what there is goes, and the Provenance
    keeps the stretch's length either way.
    """
    from core import live, media
    from core.recordings import Recording

    recording = Recording.objects.filter(pk=recording_id).first()
    if recording is None:
        return
    try:
        got = live.cut_stretch(recording, number)
    except media.MediaError:
        log.exception("stretch %d of %s could not be cut", number, recording_id)
        live.mark_stretch(recording, number, "failed")
        return
    if got == "gone":
        live.mark_stretch(recording, number, "failed")
        return
    if got == "short" and attempt < live.STRETCH_TRIES:
        prepare_stretch.configure(
            schedule_in={"seconds": live.STRETCH_RETRY_SECONDS}
        ).defer(recording_id=recording_id, number=number, attempt=attempt + 1)
        return
    live.runs_for_stretch(recording, number)
    live.mark_stretch(recording, number, "sent")
    hand_over_job.defer(job_id=str(live.open_job(recording).pk))


@app.task(queue="default", name="reread_clock")
def reread_clock(transcript_id: str) -> None:
    """The clock re-read (ADR 0023): send every marked block's window to the
    service, outside the Queue, and start asking after it."""
    from core import clock_check
    from core.jobs import Transcript

    transcript = Transcript.objects.filter(pk=transcript_id).first()
    if transcript is None:
        return
    state = clock_check.ask(transcript)
    if state.get("state") == "waiting":
        poll_reread.configure(
            schedule_in={"seconds": clock_check.REREAD_POLL_SECONDS}
        ).defer(transcript_id=transcript_id)


@app.task(queue="default", name="poll_reread")
def poll_reread(transcript_id: str) -> None:
    """Ask after the windows out for one Transcript; land what is done; ask
    again in ten seconds while any is still out."""
    from core import clock_check
    from core.jobs import Transcript

    transcript = Transcript.objects.filter(pk=transcript_id).first()
    if transcript is None:
        return
    state = clock_check.poll(transcript)
    if state.get("state") == "waiting":
        poll_reread.configure(
            schedule_in={"seconds": clock_check.REREAD_POLL_SECONDS}
        ).defer(transcript_id=transcript_id)


@app.task(queue="llm", name="listen_again")
def listen_again(transcript_id: str) -> None:
    """Listen again (Phase 5 chapter 2, v1.283.0): the voice step reads the
    lines of the Speakers a person moved lines between, outside the Queue.
    On the lane the Speaker check makes the same request from, so a long
    answer never holds up the minute's own tasks."""
    from core import voice_relearn

    voice_relearn.run(transcript_id)


@app.task(queue="default", name="poll_service")
def poll_service(attempt: int = 1) -> None:
    """Ask the service about every Run at once, then ask again in a moment.

    One request every three seconds gets the state of every Run, which is what
    the contract intends. The queueing lock keeps exactly one poll waiting, so
    a slow answer cannot pile requests up behind it.

    Two failures in a row and the service is taken to be away: six seconds,
    so one dropped packet changes nothing. The Jobs out there are then held,
    not failed (v1.268.0), as a hand-over that meets a silent service has
    been held since v1.163.1: the row says what it waits for, the poll asks
    again every thirty seconds, and only a Job held past the half hour
    fails. Until this release six seconds of silence failed every Job, the
    held ones too, while the service kept its line across the restart and
    did the work for nobody; each Retry then had the card do it again.
    """
    from core import queue, whisperx

    jobs = list(queue.live_jobs())
    if not jobs:
        return

    silent: set[str] = set()
    try:
        states = {one["id"]: one for one in whisperx.jobs()}
        if whisperx.fast_lane_configured():
            # The lane's jobs too, in the same answer. A lane that does not
            # answer leaves its Runs where they were this time round; the
            # batch service's silence is what gives up on everything.
            try:
                states.update({one["id"]: one for one in whisperx.jobs(whisperx.FAST)})
            except whisperx.ServiceError:
                log.warning("the fast lane did not answer the poll")
                silent.add(whisperx.FAST)
    except whisperx.ServiceError as problem:
        # A refused connection is given two strikes; a service that is busy
        # and slow to answer, more (v1.132.0): a model loading for a minute
        # used to fail every live Job as unreachable.
        strikes = (
            queue.POLLS_BEFORE_GIVING_UP
            if "timed out" not in str(problem).lower()
            else queue.POLLS_BEFORE_GIVING_UP_ON_A_SLOW_ANSWER
        )
        if attempt < strikes:
            _poll_again(attempt + 1)
            return
        if not problem.wait:
            # The service refused the app itself (its token, its API): no
            # waiting mends that.
            log.warning("the service refused the poll; failing what is out there")
            for job in jobs:
                queue.fail(job, problem.reason_class)
            return
        log.warning("the service has not answered; holding what is out there")
        for job in jobs:
            queue.hold(job, problem.reason_class)
        if queue.live_jobs().exists():
            _poll_again(attempt, when=POLL_SECONDS_WHILE_QUEUED)
        return

    for job in jobs:
        # The service answers again: a Job the poll held is let go.
        queue.release(job)
        queue.take_state_from(job, states, silent_lanes=frozenset(silent))

    if queue.live_jobs().exists():
        _poll_again(1, when=_poll_cadence())


def _poll_cadence() -> int:
    """Three seconds while a Run is running; thirty while all are queued."""
    from core import queue

    return POLL_SECONDS if queue.something_is_running() else POLL_SECONDS_WHILE_QUEUED


def _poll_again(attempt: int, when: int = POLL_SECONDS) -> None:
    """Ask for one more poll, unless one is already waiting.

    The queueing lock allows exactly one poll to be waiting, and asking for a
    second raises rather than being ignored. That is the lock doing its work,
    not a fault: whichever poll is already queued will find whatever this one
    would have. The plain lock beside it (v1.134.0) keeps two polls from
    running at once now that the default worker runs two jobs at a time: a
    waiting poll is not started while one is running.
    """
    try:
        poll_service.configure(
            lock=POLL_LOCK, queueing_lock=POLL_LOCK, schedule_in={"seconds": when}
        ).defer(attempt=attempt)
    except exceptions.AlreadyEnqueued:
        log.debug("a poll is already waiting")


@app.periodic(cron="* * * * *")
@app.task(queue="default", name="keep_the_queue_moving")
def keep_the_queue_moving(timestamp: int) -> None:
    """Every minute, make sure nothing is sitting still.

    Two things can leave the queue stopped: a Recording that became Ready
    while nothing was watching, and a poll that was lost with a worker. Both
    are cheap to check and neither should need a person to notice.
    """
    from core import clock_match, pieces, queue, uploads

    # A clock match left queued or running by a worker that died (v1.186.0).
    stale = clock_match.requeue_stale()
    if stale:
        log.info("%d clock match(es) asked for again", stale)
    finished = uploads.finish_the_complete()
    if finished:
        log.info("%d complete upload(s) were taken in without their finish", finished)
    dropped = uploads.drop_abandoned()
    if dropped:
        log.info("%d abandoned upload(s) were dropped", dropped)
    # A Live recording whose page died without saying so (v1.268.0).
    from core import live

    left_open = live.end_those_left_open()
    if left_open:
        log.info("%d live recording(s) left open were ended", left_open)

    # Not while the transcription piece is absent (v1.83.0): a Job made now
    # would only fail at the hand-over. The Recordings wait, Ready with no
    # Job, and this sweep takes them the minute the piece is added.
    if pieces.transcription_installed():
        for recording in queue.ready_without_a_job():
            job = queue.make_job(recording)
            if job is not None:
                hand_over_job.defer(job_id=str(job.pk))
        # A Job whose hand-over was lost is handed over again (v1.131.0).
        for job in queue.never_handed_over():
            if job.held_since is not None:
                # Held while the service or a container of its own was not
                # answering (v1.163.1): tried again every minute.
                log.info(
                    "job %s held (%s); handed over again", job.pk, job.failure_class
                )
            else:
                log.warning("job %s was never handed over; again", job.pk)
            hand_over_job.defer(job_id=str(job.pk))
    # A playback copy that never came is made again, three times at most
    # (v1.132.0); each try is counted on the row.
    from core.recordings import Recording as _Recording

    for recording in queue.without_a_playback_copy():
        # A try is counted when a job was queued for it (v1.268.0), not
        # each minute one was already waiting behind the copy being made.
        if not ask_for_playback_copy(recording.pk):
            continue
        _Recording.objects.filter(pk=recording.pk).update(
            playback_tries=recording.playback_tries + 1
        )
        log.warning("recording %s has no playback copy yet; asked again", recording.pk)

    # A video left queued for vision with no task behind it (v1.54.1).
    from core import vision

    for transcript in vision.queued_without_a_task():
        log.warning("vision for %s had no task; queued again", transcript.pk)
        prepare_video.defer(transcript_id=str(transcript.pk))

    # A document read by an older splitter is read again (Phase 8 chapter 4).
    from core import documents

    again = documents.read_again_the_old()
    if again:
        log.info("%d document(s) read again after a splitter change", again)
    # A path file read by an older parser is read again (chapter 6.11,
    # v1.211.0): the jump rules reach the files already on the case.
    from core import camera_paths

    again = camera_paths.read_again_the_old()
    if again:
        log.info("%d path file(s) read again after a parser change", again)

    # A listening left with no task behind it (v1.283.0).
    from core import voice_relearn

    for left in voice_relearn.left_without_a_task():
        log.warning("listen again for %s had no task; sent again", left.pk)
        listen_again.defer(transcript_id=str(left.pk))

    # The Catch-up (v1.318.0): the next Recording in a Case the voice step
    # has not listened to, while nothing else waits.
    try:
        voice_relearn.catch_up()
    except Exception:  # noqa: BLE001 - the Catch-up never stops the minute's work
        log.exception("the voices' catch-up failed this minute")

    # A speaker check left queued with no task behind it (v1.56.1).
    from core import speaker_check

    for check in speaker_check.queued_without_a_task():
        log.warning("speaker check %s had no task; queued again", check.pk)
        check_speakers.defer(check_id=str(check.pk))

    # A translation left queued with no task behind it, or waiting for the
    # engine to come back (ADR 0026, v1.162.0): queued again every minute
    # while the engine answers the minute check.
    from core import translation

    for run in translation.queued_without_a_task():
        if run.reason_class == translation.ENGINE_AWAY and not engine_answers():
            continue
        log.info("translation %s queued again", run.pk)
        translate_lines.defer(translation_id=str(run.pk))

    if queue.live_jobs().exists():
        _poll_again(1)


@app.periodic(cron="* * * * *")
@app.task(queue="default", name="mind_the_workspaces")
def mind_the_workspaces(timestamp: int) -> None:
    """Every minute: end sessions that have sat idle, and run the Discards.

    This is what makes the standing line on every page true. A Workspace that
    is neither Open, nor Busy, nor inside its grace period is removed within
    the minute, and there is no undo: what somebody wanted to keep, they
    exported before they left.
    """
    from core import lifecycle

    ended = lifecycle.end_idle_sessions()
    if ended:
        log.info("%d login session(s) ended after sitting idle", ended)

    for user in lifecycle.workspaces_to_discard():
        lifecycle.discard(user)


@app.periodic(cron="* * * * *")
@app.task(queue="default", name="mind_the_night")
def mind_the_night(timestamp: int) -> None:
    """Every minute: inside the office's overnight window the oldest video
    marked tonight is queued for vision when none is being enriched; outside
    it the ones still waiting are marked not reached (Phase 4 chapter 5).
    Under as each transcript lands, a video left marked tonight is queued.
    Then the night's summaries, while no video is being enriched (Phase 9
    chapter 5)."""
    from core import summaries_tonight, vision

    did = vision.mind_the_night()
    summaries_tonight.mind_the_night(did)


@app.periodic(cron="* * * * *")
@app.task(queue="llm", name="check_the_engine", priority=AHEAD)
def check_the_engine(timestamp: int) -> None:
    """Does the engine answer? Asked once a minute, from the one container that can.

    Only llm-worker is on the engine's network, so the check lives on its
    queue. What it finds goes on the status row, which is all the viewer and
    the Status page read: neither ever touches that network. Quiet while no
    engine is configured.
    """
    from core import engine

    engine.check()


@app.task(queue="llm", name="test_the_engine", priority=AHEAD)
def test_the_engine() -> None:
    """The panel's Test connection, run where the engine can be reached."""
    from core import engine

    engine.test_connection()


# The AI assistant's three features, each one task on the llm queue, run by
# llm-worker with concurrency 4: four calls in flight, the rest waiting in
# order. None of them ever holds a Job in Running.


@app.task(queue="llm", name="answer_case_turn", priority=AHEAD)
def answer_case_turn(turn_id: str) -> None:
    """One Case Chat question: its Readings and, when in parts, the combining call."""
    from core import case_chat

    with or_failed(case_chat.CaseChatTurn, turn_id):
        case_chat.answer_case_turn(turn_id)


@app.task(queue="llm", name="answer_incident_turn", priority=AHEAD)
def answer_incident_turn(turn_id: str, attempt: int = 1) -> None:
    """One question to Gideon on the incident page (Phase 7 chapter 5)."""
    from core import case_chat, incident_chat

    # An incident's question is a Case Chat turn (v1.268.0). This line had
    # named a row that never existed since v1.131.0, so the task stopped
    # here, before the answering, and the question waited for good.
    with or_failed(case_chat.CaseChatTurn, turn_id):
        incident_chat.answer_incident_turn(turn_id, attempt=attempt)


@contextlib.contextmanager
def or_failed(model, pk, *, state="state", reason="reason_class", states=None):
    """The last resort for a writer (v1.131.0): an error that is not the
    engine's used to leave the row "running" for ever, a chat refusing every
    question and one overnight summary stopping every night's. The row is
    marked failed with the app's own reason, and the error goes to the log.

    A row that is gone is not a failure (v1.320.2): a Recording deleted
    while its translation or its vision was at work takes the row with it,
    and the writer's next save has nowhere to land. The task stops there,
    with one plain line in the log and no error."""
    try:
        yield
    except Exception as error:
        if _gone(model, pk):
            log.info(
                "%s %s was deleted while its task was at work; the task stopped (%s)",
                model.__name__,
                pk,
                type(error).__name__,
            )
            return
        _mark_failed(model, pk, state=state, reason=reason, states=states)
        log.exception("%s %s failed in the app's own code", model.__name__, pk)
        raise


def _gone(model, pk) -> bool:
    """Whether the row a writer was working for is no longer there. When
    that cannot be read, the answer is no, so a real error is never hidden
    on a guess."""
    try:
        return not model.objects.filter(pk=pk).exists()
    except Exception:  # noqa: BLE001 - not knowing is not the row being gone
        return False


def _mark_failed(model, pk, *, state="state", reason="reason_class", states=None):
    """A row still waiting or running, marked failed with the app's own
    reason; how many rows that was (none when it had already ended)."""
    from core import engine

    waiting = list(states or ("queued", "running"))
    return model.objects.filter(pk=pk, **{f"{state}__in": waiting}).update(
        **{state: "failed", reason: engine.INTERNAL}
    )


def _writers() -> dict:
    """Each writer's task by name: its row, the argument that names the row,
    and the row's state and reason fields. What give_up_on reads."""
    from core import (
        assistant,
        case_chat,
        comparison,
        incident_assistant,
    )
    from core.incidents import Incident
    from core.jobs import Transcript

    plain = ("state", "reason_class")
    return {
        "write_summary": (assistant.Summary, "summary_id", *plain),
        "answer_turn": (assistant.ChatTurn, "turn_id", *plain),
        "answer_case_turn": (case_chat.CaseChatTurn, "turn_id", *plain),
        "answer_incident_turn": (case_chat.CaseChatTurn, "turn_id", *plain),
        "suggest_names": (assistant.SuggestionRun, "run_id", *plain),
        "check_speakers": (assistant.SpeakerCheck, "check_id", *plain),
        "translate_lines": (assistant.Translation, "translation_id", *plain),
        "compare_report": (comparison.Comparison, "comparison_id", *plain),
        "compare_report_case": (comparison.Comparison, "comparison_id", *plain),
        "write_incident_memo": (incident_assistant.IncidentMemo, "memo_id", *plain),
        "propose_incident_events": (
            Incident,
            "incident_id",
            "proposals_state",
            "proposals_reason",
        ),
        "prepare_video": (
            Transcript,
            "transcript_id",
            "prepare_state",
            "prepare_reason",
        ),
    }


def give_up_on(task_name: str, args: dict) -> bool:
    """The app's own row behind a job the queue has given up on, marked
    failed; whether there was one still waiting (v1.268.0).

    retry_stalled_jobs fails a job that has stopped its worker twice, but
    until this release only the queue's row was failed. The app's row went
    on saying "checking", "running" or "making" for good, and each of those
    holds something else up: a Recording left Checking refuses its owner's
    next upload, a video left preparing stops every night's enrichment for
    the whole office, and a Preservation copy left making holds the Delete
    that waits on it. A job that names no row here needs nothing done.
    """
    args = args or {}
    if task_name in ("prepare_recording", "prepare_audio_again"):
        from core import mail, media, pipeline
        from core.jobs import Reason
        from core.recordings import MediaState, Recording

        recording = Recording.objects.filter(
            pk=args.get("recording_id"),
            media_state__in=(MediaState.CHECKING, MediaState.PREPARING),
        ).first()
        if recording is None:
            return False
        pipeline._failed(
            recording,
            media.MediaError(Reason.MESSAGES[Reason.INTERNAL], Reason.INTERNAL),
        )
        mail.note_batch_progress(recording)
        return True
    if task_name == "make_preservation_copy":
        from core import preservation

        copy = preservation.PreservationCopy.objects.filter(
            pk=args.get("copy_id"), state__in=preservation.UNDER_WAY
        ).first()
        if copy is None:
            return False
        preservation._fail(copy, "Something went wrong while it was being made.")
        copy.path.with_suffix(".partial").unlink(missing_ok=True)
        return True
    if task_name == "render_clip":
        from core import clip_work
        from core.clips import Clip, RenderState

        clip = Clip.objects.filter(
            pk=args.get("clip_id"), state=RenderState.RENDERING
        ).first()
        if clip is None:
            return False
        clip_work._failed(clip, "clip_render_failed", "the render stopped its worker")
        return True
    if task_name == "render_compilation":
        from core import compilation_work
        from core.clips import RenderState
        from core.compilations import Compilation

        compilation = Compilation.objects.filter(
            pk=args.get("compilation_id"), state=RenderState.RENDERING
        ).first()
        if compilation is None:
            return False
        compilation_work._failed(compilation, "the join stopped its worker")
        return True
    if task_name == "propose_case_events":
        from core import proposals

        run = proposals.ProposalRun.objects.filter(case_id=args.get("case_id")).first()
        return run is not None and bool(
            _mark_failed(proposals.ProposalRun, run.pk, reason="reason")
        )
    found = _writers().get(task_name)
    if found is None:
        return False
    model, named, state, reason = found
    return bool(_mark_failed(model, args.get(named), state=state, reason=reason))


@app.task(queue="llm", name="write_summary")
def write_summary(summary_id: str, attempt: int = 1) -> None:
    from core import assistant, engine

    # A summary of the night's run is background work; one asked for now has
    # somebody waiting (ADR 0031).
    overnight = assistant.Summary.objects.filter(pk=summary_id, overnight=True).exists()
    try:
        with (
            or_failed(assistant.Summary, summary_id),
            engine.background_work(overnight),
        ):
            assistant.write_summary(summary_id, attempt)
    finally:
        # A recording that was to go to a colleague once its memo is written
        # ("Then send it to", v1.264.0) goes now, or says why not. Nothing
        # here may change how the summary itself ended.
        try:
            from core import dictation

            dictation.after_memo(summary_id)
        except Exception:  # noqa: BLE001 - the summary stands whatever happens
            log.exception("the sending after summary %s did not run", summary_id)


@app.task(queue="llm", name="answer_turn", priority=AHEAD)
def answer_turn(turn_id: str, attempt: int = 1) -> None:
    from core import assistant

    with or_failed(assistant.ChatTurn, turn_id):
        assistant.answer_turn(turn_id, attempt)


@app.task(queue="llm", name="suggest_names")
def suggest_names(run_id: str) -> None:
    from core import assistant

    with or_failed(assistant.SuggestionRun, run_id):
        assistant.suggest_names(run_id)


@app.task(queue="llm", name="check_speakers")
def check_speakers(check_id: str, attempt: int = 1) -> None:
    """The Speaker check (Phase 5 chapter 3): one run, window by window."""
    from core import assistant, speaker_check

    # The last resort the other writers have (v1.268.0).
    with or_failed(assistant.SpeakerCheck, check_id):
        speaker_check.run(check_id, attempt)


@app.task(queue="llm", name="translate_lines")
@_in_the_background
def translate_lines(translation_id: str, attempt: int = 1) -> None:
    """The English from the words as spoken (ADR 0026): one run, window by
    window; a run that finds the engine away stays queued for the sweep."""
    from core import translation

    with or_failed(translation.Translation, translation_id):
        translation.run(translation_id, attempt)


def engine_answers() -> bool:
    from core import engine

    return engine.is_reachable()


@app.task(queue="llm", name="read_doubts")
def read_doubts(check_id: str) -> None:
    """Voices first (v1.145.0): the words' second reading of the lines in
    doubt, with the named cast in hand."""
    from core import assistant, engine, voices_first

    try:
        voices_first.read_doubts(check_id)
    except Exception:
        # The reading's state lives inside the check's second look, so the
        # last resort is written out here (v1.268.0): "running" for good
        # otherwise, and the reading could never be asked for again.
        check = assistant.SpeakerCheck.objects.filter(pk=check_id).first()
        if check is not None:
            look = dict(check.second_look or {})
            look["reading"] = {
                "state": "failed",
                "rows": 0,
                "said": assistant.what_to_say(engine.INTERNAL),
            }
            check.second_look = look
            check.save(update_fields=["second_look"])
        log.exception("the lines in doubt of check %s failed", check_id)
        raise


@app.task(queue="llm", name="describe_moment")
def describe_moment(moment_id: str) -> None:
    """One Moment: the clip cut here, on this worker, and shown to the engine."""
    from core import assistant

    assistant.describe_moment(moment_id)


@app.task(queue="llm", name="prepare_video")
@_in_the_background
def prepare_video(transcript_id: str, attempt: int = 1) -> None:
    """A video prepared as its transcript lands (Phase 4 chapter 7), once the
    Playback copy is there; a minute later when it is not yet.

    A transcript still marked running is one this job was at when its worker
    stopped (an upgrade restarts the workers): retry_stalled_jobs gives the job
    back, and the preparation goes on from the descriptions that stand.
    """
    from core import assistant
    from core.jobs import Transcript

    transcript = (
        Transcript.objects.filter(pk=transcript_id).select_related("recording").first()
    )
    if transcript is None:
        return
    if transcript.prepare_state not in (assistant.QUEUED, assistant.PREPARING):
        # On its first go the job may have been taken up before the mark
        # that queued it was committed (v1.54.0 lost two videos this way):
        # look again in a few seconds rather than take it for nothing to do.
        if attempt == 1:
            prepare_video.configure(
                schedule_in={"seconds": assistant.QUEUE_GRACE_SECONDS}
            ).defer(transcript_id=transcript_id, attempt=attempt + 1)
        return
    if (
        not assistant.playable_video(transcript.recording)
        and attempt < assistant.PLAYBACK_RETRIES
    ):
        prepare_video.configure(
            schedule_in={"seconds": assistant.PLAYBACK_RETRY_SECONDS}
        ).defer(transcript_id=transcript_id, attempt=attempt + 1)
        return
    # The last resort the other writers have (v1.268.0). The preparation
    # now catches its own errors; this is for what it does before and after.
    with or_failed(
        Transcript, transcript_id, state="prepare_state", reason="prepare_reason"
    ):
        assistant.prepare(transcript)


@app.task(queue="llm", name="describe_intervals")
@_in_the_background
def describe_intervals(run_id: str) -> None:
    """The picture record: the whole recording described span by span."""
    from core import assistant

    assistant.describe_intervals(run_id)


def _not_half_past_three() -> bool:
    """The queue's schedule runs on UTC, so a nightly task wakes at half past
    every hour and does its work at half past three in the office's own time
    (v1.132.0): the sweeps had run at 03:30 UTC, an evening hour here."""
    from django.utils import timezone

    return timezone.localtime().hour != 3


@app.periodic(cron="30 * * * *")
@app.task(queue="default", name="retention_sweep")
def retention_sweep(timestamp: int) -> None:
    """The Retention policy's nightly pass, at half past three.

    Marks the warning, moves due Cases to the Recycle bin, wipes what has sat
    there past the bin period, and writes one row with the counts. Nothing at
    all while Folder management is off. The chapter puts it before the disk
    sweeper and the audit sweep; here they share the minute, and the order does
    not matter, because a binned Case keeps every row and the disk sweeper
    removes only what no row claims.
    """
    from core import dictation, retention

    if _not_half_past_three():
        return
    try:
        retention.sweep()
    finally:
        # The Dictations' own pass, whatever Folder management says, and
        # whatever the retention pass did (v1.132.0).
        dictation.sweep()


@app.periodic(cron="30 * * * *")
@app.task(queue="default", name="sweep_audit_log")
def sweep_audit_log(timestamp: int) -> None:
    """Remove audit rows past the retention setting, nightly at half past three.

    The same quiet hour as the media sweeper, after the Directory check. It
    runs under the sweep role, which is the only thing in the app that can
    remove an audit row, and it writes its own row saying what it removed.
    """
    from core import audit, settings_store

    if _not_half_past_three():
        return
    audit.sweep(settings_store.audit_retention_months())


@app.periodic(cron="30 * * * *")
@app.task(queue="default", name="count_usage")
def count_usage(timestamp: int) -> None:
    """Usage (Phase 13 chapter 3), nightly at half past three: this month
    and last counted again from the Jobs and the audit log into their rows,
    numbers only, and the marks older than last month deleted. It shares the
    minute with the audit sweep; the order does not matter, since a month is
    counted every night while its rows are months from being swept."""
    from core import usage

    if _not_half_past_three():
        return
    usage.tally()


@app.periodic(cron="40 * * * *")
@app.task(queue="default", name="mind_the_endpoint")
def mind_the_endpoint(timestamp: int) -> None:
    """The Endpoint (Phase 13 chapter 17), hourly: a call's sound or job
    left behind by a web process that was killed part way is deleted, unread.
    And at the night's quiet hour, a line of the record of calls 90 days old
    is deleted; the month's counts on the Usage page were taken from it long
    before."""
    from core import endpoints

    endpoints.tidy()
    if _not_half_past_three():
        return
    gone = endpoints.sweep_the_record()
    if gone:
        log.info("the record of calls: %s lines past their 90 days removed", gone)


@app.task(queue="default", name="check_audit_integrity")
def check_audit_integrity(by_id: str = "") -> None:
    """The Status page's Integrity check, run here rather than in the request
    (v1.134.0): the walk reads the whole audit log, which is minutes on a
    long one, and a request held that long timed out at the proxy. The
    result lands in the audit log as the row the view used to write, in the
    name of the Admin who pressed the button; `./transcribe integrity-check`
    keeps its own path.
    """
    from core import audit
    from core.models import User

    by = User.objects.filter(pk=by_id).first() if by_id else None
    result = audit.check_integrity()
    audit.write(
        audit.Category.ADMIN,
        "Integrity check run",
        actor=by,
        system=None if by is not None else "worker",
        outcome=(
            audit.Outcome.SUCCESS if result["unbroken"] else audit.Outcome.FAILURE
        ),
        rows=result["rows"],
        message=result["message"],
    )


@app.periodic(cron="15 * * * *")
@app.task(queue="default", name="sweep_quota_raises")
def sweep_quota_raises(timestamp: int) -> None:
    """A quota raised for a while (v1.155.0): hourly, a Raise whose days ran
    out closes or comes back down, and one coming back down closes when the
    storage reaches the usual figure."""
    from core import quota_raises

    quota_raises.sweep()


@app.periodic(cron="25 * * * *")
@app.task(queue="default", name="sweep_refused_uploads")
def sweep_refused_uploads(timestamp: int) -> None:
    """A refused upload's row (v1.181.0): hourly, one older than the week its
    row said it would stay is removed, as its row and the Recordings tab
    said it would be. Nothing transcribed is lost; the file was refused."""
    from core import lifecycle

    lifecycle.sweep_refused()


@app.periodic(cron="20 * * * *")
@app.task(queue="default", name="purge_forgotten_voices")
def purge_forgotten_voices(timestamp: int) -> None:
    """The unit's voice book (v1.158.1): hourly, a forgotten voice older
    than the sixty days the Voices place shows it is deleted with its check
    rows. Nothing of a voice is in such a row; this is the database kept
    tidy."""
    from core import voice_book

    voice_book.purge_forgotten()


@app.periodic(cron="45 * * * *")
@app.task(queue="default", name="forget_old_jobs")
async def forget_old_jobs(timestamp: int) -> None:
    """The queue's own finished rows, nightly (v1.132.0): a failed job's
    arguments are kept a week for the log's sake and then go; successful ones
    are deleted as they end since v1.130.0, and the rows from before that
    release go here too. Async, as retry_stalled_jobs is, because the queue's
    manager is."""
    if _not_half_past_three():
        return
    await app.job_manager.delete_old_jobs(nb_hours=24 * 7, include_failed=True)


@app.periodic(cron="30 * * * *")
@app.task(queue="media", name="sweep_the_disk")
def sweep_the_disk(timestamp: int) -> None:
    """The daily tidy, at the same quiet hour as the audit sweep.

    Three things that should never be there and occasionally are: upload
    pieces nobody finished, a folder under scratch/ whose Recording is gone,
    and a Recording left marked Discarding by a crash.
    """
    from core import sweeping

    if _not_half_past_three():
        return
    sweeping.sweep()
    sweeping.measure_disks()


@app.periodic(cron="0 * * * *")
@app.task(queue="default", name="check_the_directory")
def check_the_directory(timestamp: int) -> None:
    """Compare the accounts against the directory, at the hour the panel sets.

    Procrastinate's schedule is fixed when the worker starts and the hour is
    an admin setting, so this wakes every hour and does its work only at the
    hour that is set. Changing the setting therefore takes effect the same
    night, without a restart.
    """
    from datetime import datetime

    from core import directory, settings_store

    if datetime.now().hour != settings_store.get("directory_check_hour"):
        return
    directory.check_accounts()


@app.periodic(cron="30 * * * *")
@app.task(queue="default", name="watch_the_backups")
def watch_the_backups(timestamp: int) -> None:
    """The two overdue tests, once an hour: no Snapshot in 26 hours, a drill
    more than three days late. Each writes one audit row a day while it holds,
    so the log shows the gap without filling with it, and each sends the
    Operator one message a day.

    The Model scan's overdue test rides with them (v1.301.0): no complete
    scan in three days, said the same way."""
    from core import backups, model_scan

    backups.watch()
    model_scan.watch()


@app.task(queue="default", name="send_email")
def send_email(**fields) -> None:
    """One message to the relay: three tries within thirty minutes, then dropped.

    The first try is at once; the second 5 minutes on; the third 25 minutes
    on. Each try is its own task, so a relay that is down does not hold the
    worker, and the third failure writes the "Email failed" row.
    """
    from core import mail

    wait = mail.attempt(**fields)
    if wait is not None:
        fields["tries"] = fields.get("tries", 1) + 1
        send_email.configure(schedule_in={"minutes": wait}).defer(**fields)


@app.task(queue="media", name="render_compilation")
def render_compilation(compilation_id: str) -> None:
    """Join one Compilation from its Clips' files (Phase 13 chapter 11).

    On the media queue, as a Clip's render is, and one Compilation at a time
    by its lock (compilation_pages.start_render): a join of sixty Clips is
    work enough for one slot. It is not a Job.
    """
    from core import compilation_work
    from core.compilations import Compilation

    compilation = (
        Compilation.objects.filter(pk=compilation_id).select_related("case").first()
    )
    if compilation is None:
        # Deleted, or its Case went, while this waited its turn.
        log.info("compilation %s is gone; nothing to join", compilation_id)
        return

    compilation_work.render(compilation)


@app.task(queue="media", name="render_clip")
def render_clip(clip_id: str) -> None:
    """Cut one Clip from the Playback copy.

    On the media queue, so a Clip render never waits behind a transcription
    and never holds one up. It is not a Job: it does not keep a Workspace
    alive and it takes no place in the line.
    """
    from core import clip_work
    from core.clips import Clip

    clip = Clip.objects.filter(pk=clip_id).select_related("recording").first()
    if clip is None:
        # The Recording went while this waited its turn, and the half-made
        # file went with its folder. There is nothing to do.
        log.info("clip %s is gone; nothing to render", clip_id)
        return

    clip_work.render(clip)


@app.periodic(cron="*/10 * * * *")
@app.task(
    queue="default",
    name="retry_stalled_jobs",
    queueing_lock="retry_stalled_jobs",
)
async def retry_stalled_jobs(timestamp: int) -> None:
    """Give back the background work of a worker that died holding it.

    Not the transcription queue: that is the service's line, and a Run lost
    there fails with its own reason class and offers Retry. This is the app's
    own background jobs, the media work and the polls and the schedules. A
    worker writes a heartbeat every ten seconds, and one whose heartbeat is
    over thirty seconds old is considered stalled; its jobs are still marked
    as being done and would sit there for ever.

    The queueing lock means two workers cannot both be putting the same jobs
    back at once.
    """
    from asgiref.sync import sync_to_async
    from procrastinate import jobs as queue_jobs

    stalled = await app.job_manager.get_stalled_jobs()
    for job in stalled:
        if job.attempts >= 2:
            # Twice is enough (v1.132.0): a job that kills its own worker
            # (the memory cap) used to be handed back every ten minutes for
            # ever. It is failed, and the journal names it.
            log.error(
                "job %s (%s) has stopped its worker %d times; failed",
                job.id,
                job.task_name,
                job.attempts,
            )
            await app.job_manager.finish_job(
                job, status=queue_jobs.Status.FAILED, delete_job=False
            )
            # The app's own row too (v1.268.0), or it says "running" for good.
            try:
                await sync_to_async(give_up_on)(
                    job.task_name, getattr(job, "task_kwargs", None) or {}
                )
            except Exception:  # noqa: BLE001 - the sweep goes on to the next job
                log.exception("the row behind job %s was not marked failed", job.id)
            continue
        log.warning("job %s was left by a worker that stopped; queued again", job.id)
        await app.job_manager.retry_job(job)

"""Taking a file from arrived to Ready, and saying why when it cannot be.

The order is fixed by the Media handling chapter: hash, probe and acceptance,
Sides, then the audio the service is sent. A Recording is Ready after that, and
the Playback copy and the waveform follow without holding recognition up.

Nothing is deleted because a step failed. A Recording that fails keeps
everything it has, says what went wrong in plain words, and offers Retry, so a
Retry can reuse the steps that already worked.
"""

from __future__ import annotations

import logging
import shutil
from pathlib import Path

from django.db import DatabaseError

from core import audit, media, settings_store
from core.jobs import Reason
from core.models import User
from core.recordings import Batch, MediaState, Recording, Refusal, Side

log = logging.getLogger("transcribe.media")


def accept(
    user: User,
    batch: Batch,
    source: Path,
    original_filename: str,
    **choices,
) -> Recording:
    """Make the Recording and put the file where it belongs.

    The bytes are moved into the Recording's own folder, named by id and never
    by anything a person typed: no file name, user name, or title ever appears
    in a path.
    """
    recording = Recording.objects.create(
        batch=batch,
        user=user,
        title=Path(original_filename).stem or original_filename,
        original_filename=original_filename,
        size_bytes=source.stat().st_size,
        media_state=MediaState.CHECKING,
        **choices,
    )
    recording.folder.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, recording.original_path)
    return recording


def prepare(recording: Recording) -> Recording:
    """Everything between arriving and Ready. Safe to run again after a failure."""
    try:
        _check(recording)
        _find_sides(recording)
        _make_asr_audio(recording)
        _length_from_the_prepared_audio(recording)
    except media.MediaError as problem:
        return _failed(recording, problem)
    except Gone:
        return recording
    except Exception:  # noqa: BLE001 - the last resort: Failed, with Retry
        log.exception("recording %s failed in the app's own code", recording.pk)
        return _failed(
            recording,
            media.MediaError(Reason.MESSAGES[Reason.INTERNAL], Reason.INTERNAL),
        )

    recording.media_state = MediaState.READY
    if not _keep(recording):
        return recording
    # The figure on disk, now that the prepared audio is there (v1.134.0).
    recording.measure_disk()
    _record_accepted(recording)
    # A path file that waited on the case for this video (Phase 12 chapter 6)
    # becomes its Path now that the video is known; never a reason to fail.
    try:
        from core import camera_paths

        camera_paths.pair_waiting(recording)
    except Exception:  # noqa: BLE001 - the pairing is a courtesy, not the pipeline
        log.exception("the waiting path file for %s could not be paired", recording.pk)
    log.info(
        "recording %s is ready: %.1f minutes, %d side(s)",
        recording.id,
        (recording.duration_seconds or 0) / 60,
        recording.sides.count(),
    )
    return recording


def _check(recording: Recording) -> None:
    """Hash it, look inside it, and decide whether it can be accepted at all."""
    recording.media_state = MediaState.CHECKING
    recording.save(update_fields=["media_state"])

    path = recording.original_path
    if not path.exists() or path.stat().st_size == 0:
        raise media.MediaError(Refusal.MESSAGES[Refusal.EMPTY_FILE], Refusal.EMPTY_FILE)

    recording.sha256 = media.hash_file(path)

    already = duplicate_of(recording)
    if already is not None:
        raise media.MediaError(
            Refusal.MESSAGES[Refusal.ALREADY_UPLOADED].format(title=already.title),
            Refusal.ALREADY_UPLOADED,
        )

    probed = media.probe(path)
    recording.probe = probed.raw
    _keep_the_probe(recording, probed.raw)
    recording.duration_seconds = probed.duration_seconds
    recording.tracks_found = len(probed.tracks)

    if not probed.has_audio:
        raise media.MediaError(Refusal.MESSAGES[Refusal.NO_AUDIO], Refusal.NO_AUDIO)

    longest = settings_store.longest_recording_seconds()
    if probed.duration_seconds > longest:
        raise media.MediaError(
            Refusal.MESSAGES[Refusal.TOO_LONG].format(limit=_hours(longest)),
            Refusal.TOO_LONG,
        )

    media.test_decode(path, probed.best_track)
    _keep(recording)


class Gone(Exception):
    """The Recording's row went (a Cancel, a Delete, a Workspace's end) while
    the media worker held it; nothing more is to be written."""


class NotWanted(Exception):
    """A Process again was cancelled while its audio was being made again
    (v1.288.0): the Recording is Ready as it was, and no Job is wanted."""


def _keep(recording: Recording) -> bool:
    """Save the row as an update and never an insert (v1.131.0).

    A full save on an object whose row is gone inserts it again: a cancelled
    recording came back as a ghost with no files. A forced update on a
    missing row raises instead, and the step stops.
    """
    if not Recording.objects.filter(pk=recording.pk).exists():
        raise Gone(str(recording.pk))
    try:
        recording.save(force_update=True)
    except DatabaseError as problem:
        raise Gone(str(recording.pk)) from problem
    return True


def _find_sides(recording: Recording) -> None:
    """Work out what has to be transcribed separately.

    Most recordings are one Side. A file with genuinely different audio tracks
    is one Side per track, so nothing on any track is missed. A narrowband
    two-channel recording whose channels carry different things is a call, and
    each channel is a Side.
    """
    probed = media.probe(recording.original_path)
    track = probed.best_track

    # A Live recording transcribed in stretches made its Sides at the first
    # stretch, and its Runs hang off them; they are kept, not remade. And
    # under a Transcript the Sides never change (v1.131.0): a Retry after a
    # failed Process again had deleted them, and every line with them.
    if recording.sides.exists() and (
        recording.is_live or hasattr(recording, "transcript")
    ):
        return

    recording.sides.all().delete()

    # A Live recording made with the computer's sound is a call by the fact of
    # how it was made: the microphone on one channel, the computer on the
    # other. It is not asked whether it looks like one.
    live_call = "computer" in ((recording.live or {}).get("sources") or [])

    if live_call or (
        track is not None and media.looks_like_a_call(recording.original_path, track)
    ):
        recording.is_two_channel_call = True
        recording.tracks_distinct = 1
        names = ("This side", "The other side") if live_call else ("Side 1", "Side 2")
        for number, name in zip((1, 2), names, strict=True):
            Side.objects.create(
                recording=recording,
                number=number,
                kind=Side.CHANNEL,
                name=name,
            )
        log.info("recording %s is a two-channel call", recording.id)
    else:
        recording.is_two_channel_call = False
        recording.tracks_distinct = 1
        Side.objects.create(recording=recording, number=1, kind=Side.WHOLE, name="")

    _keep(recording)


def _length_from_the_prepared_audio(recording: Recording) -> None:
    """A length for a file whose header carries none.

    A Live recording streamed from the browser is written without its length,
    so the probe of the original reads zero. The prepared audio is a whole
    file with one, so the length is read from it once it exists. An uploaded
    file with its length is left alone.
    """
    if recording.duration_seconds:
        return
    side = recording.sides.order_by("number").first()
    if side is None or not side.asr_path.exists():
        return
    recording.duration_seconds = media.probe(side.asr_path).duration_seconds
    recording.save(update_fields=["duration_seconds"])


def _make_asr_audio(recording: Recording) -> None:
    """One prepared file per Side, which is what the service is sent."""
    recording.media_state = MediaState.PREPARING
    recording.save(update_fields=["media_state"])

    probed = media.probe(recording.original_path)
    track = probed.best_track

    for side in recording.sides.all():
        channel = side.number - 1 if side.kind == Side.CHANNEL else None
        media.make_asr_audio(
            recording.original_path,
            side.asr_path,
            track,
            channel=channel,
            profile=recording.preprocessing,
        )


def prepare_audio_again(recording: Recording) -> Recording:
    """Remake the audio the model hears, from the uploaded bytes.

    Process again used to hand the audio prepared at upload straight back to
    the service, so a Recording could never be improved by a change to how
    audio is prepared: a fix reached new uploads and nothing already on the
    disk, and the only way to mend one was to delete it and put it up again.
    Remaking it is what the uploaded bytes are kept for.

    The Sides are left as they are. What splits a Recording into Sides is a
    fact about the file, and Sides that changed under a Recording would leave
    a Transcript whose Speakers no longer meant anything.
    """
    try:
        _make_asr_audio(recording)
    except media.MediaError as problem:
        return _failed(recording, problem)
    except Gone:
        return recording
    except Exception:  # noqa: BLE001 - the last resort (v1.132.0)
        log.exception("recording %s failed in the app's own code", recording.pk)
        return _failed(
            recording,
            media.MediaError(Reason.MESSAGES[Reason.INTERNAL], Reason.INTERNAL),
        )

    # Ready only if it is still Preparing (v1.288.0): a Batch's Cancel puts
    # a Recording back to Ready while this runs, and the caller must be able
    # to tell that from the audio being made, or it would make the Job the
    # person cancelled.
    still = Recording.objects.filter(
        pk=recording.pk, media_state=MediaState.PREPARING
    ).update(media_state=MediaState.READY)
    recording.media_state = MediaState.READY
    recording.measure_disk()
    if not still:
        raise NotWanted
    return recording


def make_playback(recording: Recording) -> Recording:
    """The Playback copy and the waveform, after the Recording is Ready.

    Recognition never waits for these: a Job can be at the WhisperX service
    while they are still being made, and the pages say "Preparing audio" or
    "Preparing video" until they are there.
    """
    try:
        probed = media.probe(recording.original_path)
        target = recording.folder / f"playback{media.playback_suffix(probed)}"
        media.make_playback_copy(
            recording.original_path, target, probed, recording.preprocessing
        )
        media.make_waveform(
            target,
            recording.waveform_path,
            probed.duration_seconds,
            split_channels=recording.is_two_channel_call,
        )
    except media.MediaError as problem:
        # A Recording without a Playback copy is still transcribable, so this
        # is not a failure of the Recording. The pages keep saying it is being
        # prepared, and the journal says what went wrong.
        log.warning(
            "the playback copy of recording %s could not be made: %s",
            recording.id,
            problem.message,
        )
        return recording
    except Exception:  # noqa: BLE001 - the last resort (v1.132.0)
        log.exception("the playback copy of recording %s failed", recording.id)
        return recording

    recording.playback_ready = True
    recording.save(update_fields=["playback_ready"])
    # The copy and the waveform are the last files the pipeline adds, so the
    # figure on disk is taken again here (v1.134.0).
    recording.measure_disk()
    log.info("recording %s can be played", recording.id)
    return recording


def duplicate_of(recording: Recording) -> Recording | None:
    """The Recording this one is a second copy of, in the same place, or none.

    The same file twice in the same place. Other people's files are never
    looked at, so nobody learns what anybody else has uploaded, and the
    refusal applies per destination: the same file in another Case is
    allowed, because a Case is a different place to keep it. The Batch page
    asks again, to link the refusal to the recording it already is.
    """
    if not recording.sha256:
        return None
    same_place = (
        Recording.objects.filter(case=recording.case)
        if recording.case_id
        else Recording.objects.filter(user=recording.user, case__isnull=True)
    )
    return (
        same_place.filter(sha256=recording.sha256)
        .exclude(pk=recording.pk)
        .exclude(media_state=MediaState.REJECTED)
        .order_by("created")
        .first()
    )


def _keep_the_probe(recording: Recording, raw: dict) -> None:
    """Write the raw ffprobe output beside the Recording's own bytes.

    It is on the database row as well, which is what the Details panel reads.
    It is on disk because the file set a Recording carries is fixed: original,
    probe.json, the ASR audio per Side, the playback copy, the waveform, and
    clips. In Phase 2 that set is what a Case keeps, and a file that was never
    written cannot be kept.
    """
    import json

    try:
        recording.folder.mkdir(parents=True, exist_ok=True)
        (recording.folder / "probe.json").write_text(
            json.dumps(raw, indent=2), encoding="utf-8"
        )
    except OSError:
        # The Recording is transcribable without it, and the same facts are on
        # its row, so this is worth a line in the journal and nothing more.
        log.warning(
            "the probe output of recording %s could not be written", recording.id
        )


def _failed(recording: Recording, problem: media.MediaError) -> Recording:
    """A refusal or a failure, said plainly, with nothing thrown away.

    A refusal is the file's own fault and the Recording never joins the
    person's list. A failure is the app's, and Retry is offered.
    """
    refused = problem.reason_class in Refusal.ALL
    recording.media_state = MediaState.REJECTED if refused else MediaState.FAILED
    recording.refusal_class = problem.reason_class
    recording.failure_message = problem.message
    try:
        _keep(recording)
    except Gone:
        return recording

    audit.write(
        audit.Category.RECORDINGS,
        "upload rejected" if refused else "upload accepted",
        actor=recording.user,
        outcome=audit.Outcome.FAILURE,
        reason_class=problem.reason_class,
        object_type="recording",
        object_id=recording.id,
        object_label=recording.original_filename,
    )
    log.info("recording %s refused: %s", recording.id, problem.reason_class)
    return recording


def _hours(seconds: float) -> str:
    hours = seconds / 3600
    whole = int(hours)
    return f"{whole} hour{'s' if whole != 1 else ''}"


def _record_accepted(recording: Recording) -> None:
    """The audit row for a Recording that got as far as Ready."""
    audit.write(
        audit.Category.RECORDINGS,
        "upload accepted",
        actor=recording.user,
        object_type="recording",
        object_id=recording.id,
        object_label=recording.original_filename,
        size_bytes=recording.size_bytes,
        duration_seconds=round(recording.duration_seconds or 0, 1),
        sha256=recording.sha256[:8],
        sides=recording.sides.count(),
        two_channel_call=recording.is_two_channel_call,
        tracks_found=recording.tracks_found,
    )

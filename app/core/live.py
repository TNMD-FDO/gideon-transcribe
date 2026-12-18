"""Live recording: a Recording made in the browser (Phase 3, Live recording).

The Record page records; the browser hands the audio to the server in pieces
as it goes, through the upload sidecar, as an upload of unknown length; when
the recording ends the pieces are one file and the pipeline takes it from
there, at the front of the service's line. Nothing rougher than the finished
Transcript is ever shown, and nothing leaves the building.

A Live recording is a Recording: it joins a Case as it starts, and every rule
about a Recording in a Case applies. This module holds what is particular to
it: the setting, the start, the end, and the words the page reads while the
Transcript is on its way.
"""

from __future__ import annotations

import logging
import shutil
from datetime import timedelta
from pathlib import Path

from django.db import transaction
from django.utils import timezone

from core import audit, cases, settings_store
from core.recordings import Batch, MediaState, Recording, Side

log = logging.getLogger(__name__)

# The service's priority for a Live recording: ahead of every uploaded one.
PRIORITY = 100

FILENAME_SUFFIX = ".webm"

# Until twenty jobs have been measured, the published figure: about sixty
# times real time.
ASSUMED_SPEED = 60.0
SPEED_WINDOW = 20

# The three styles the New recording page offers, each a preset: the
# Recording type it takes, whether Speakers are told apart, whether the
# computer's sound is recorded, and the word the row's button uses for the
# product. A recording made from a Case page takes a style too. The line
# under each name is the maintainer's own wording (v1.262.0).
STYLES = {
    "dictation": {
        "name": "Dictation",
        "line": "Dictation from this computer.",
        "type": "Dictation",
        "diarize": False,
        "computer": False,
        "product": "memo",
    },
    "meeting": {
        "name": "Meeting or interview in the room",
        "line": "Record several people in the same room.",
        "type": "Interview",
        "diarize": True,
        "computer": False,
        "product": "summary",
    },
    "call": {
        "name": "Call or meeting on this computer",
        "line": (
            "Records a virtual meeting from platforms such as Teams, Zoom, or any "
            "other virtual meeting occurring on this computer."
        ),
        "type": "Meeting",
        # The two Sides are the two speakers. Telling voices apart within a
        # side is asked for under More options, since on a call it splits one
        # person into several as often as it finds a second (v1.36.0).
        "diarize": False,
        "computer": True,
        "product": "summary",
    },
}


def on() -> bool:
    """Whether the Record page exists: the setting, under Folder management."""
    return cases.folder_management_on() and bool(settings_store.get("live_recording"))


def longest_seconds() -> int:
    return int(settings_store.get("live_longest_minutes") or 180) * 60


class Refused(Exception):
    """Why a recording may not start, in the person's words."""


# The kind, chosen before Record (v1.295.0) ------------------------------------------
#
# Under the three styles the page asks one more question: what kind of
# meeting, or what kind of dictation. Each kind is a Summary template the
# office has ticked for it on the Templates page, and the memo or summary is
# laid out by the one chosen: written by itself when that was ticked, by
# "Write the memo" on My recordings, and as what the Summary tab starts
# with. A meeting's kind must be chosen every time; a dictation's may be the
# person's usual one, from their Default Dictation preferences. "Transcript
# only", for a dictation, is the one kind that is no template: nothing is
# written. The question is not asked, and nothing is required, while the
# office has the assistant's summaries off or offers no kind.

NO_KIND_NAME = "Transcript only"
NO_KIND_LINE = "Just the transcript. Nothing is written up."
KIND_MISSING = {
    "meeting": "Choose what kind of meeting this is. Nothing has been recorded.",
    "dictation": "Choose what kind of dictation this is. Nothing has been recorded.",
}


def recorded_as(style: str) -> str:
    """What a style records, as the Templates page's ticks name it."""
    return "dictation" if style == "dictation" else "meeting"


def kinds_on() -> bool:
    """Whether a memo or summary can be written at all: the two settings."""
    return bool(settings_store.get("assistant_available")) and bool(
        settings_store.get("summary_available")
    )


def kinds(what: str) -> list[dict]:
    """The kinds the page offers for a meeting or a dictation: the name and
    the line under it, as the Templates page has them; none while the
    assistant's summaries are off."""
    from core.assistant import NO_KIND, SummaryTemplate

    if not kinds_on():
        return []
    found = [
        {"id": str(one.pk), "name": one.name, "line": one.description}
        for one in SummaryTemplate.offered(what)
    ]
    if found and what == "dictation":
        found.append({"id": NO_KIND, "name": NO_KIND_NAME, "line": NO_KIND_LINE})
    return found


def settle_kind(style: str, asked: str):
    """The kind chosen for a recording of this style, settled before
    anything is recorded: the template and whether it is Transcript only.
    Refused when one is offered and none was chosen."""
    from core.assistant import NO_KIND, SummaryTemplate

    if style not in STYLES or not kinds_on():
        return None, False
    what = recorded_as(style)
    offered = SummaryTemplate.offered(what)
    if not offered:
        return None, False
    asked = str(asked or "")
    if asked == NO_KIND and what == "dictation":
        return None, True
    for one in offered:
        if str(one.pk) == asked:
            return one, False
    raise Refused(KIND_MISSING[what])


def start(
    user,
    case,
    *,
    recording_type: str = "",
    title: str = "",
    language: str = "",
    translate: bool = False,
    browser: str = "",
    with_computer: bool = False,
    dictation: bool = False,
    style: str = "",
    diarize: bool | None = None,
    memo: bool = False,
    send_to=None,
    folder=None,
    kind=None,
    transcript_only: bool = False,
    request=None,
) -> Recording:
    """Make the Recording a Live recording will become, before a byte arrives.

    Its own Batch, marked live so it never holds up the person's uploads; in
    the Case from the first moment, or in none for a Dictation; Uploading
    until the recording ends. The room checked is the Case owner's, as for
    an upload into the Case, or the person's own for a Dictation.
    """
    from core import uploads

    if not on():
        raise Refused("Live recording is off.")
    if case is None and not dictation:
        raise Refused("Choose a case to record into.")
    if (
        case is not None
        and not case.member(user)
        and not getattr(user, "is_admin", False)
    ):
        raise Refused("That case is not yours to record into.")
    if uploads.free_disk_bytes() < settings_store.minimum_free_disk_bytes():
        raise Refused("The server is low on space, so nothing can be recorded. Ask IT.")
    owner = case.owner if case is not None else user
    if uploads.room_left(owner) <= 0:
        whose = "Your" if owner.pk == user.pk else f"{owner.shown_name}'s"
        raise Refused(f"{whose} storage space is full, so nothing can be recorded.")

    when = timezone.localtime(timezone.now())
    # The style presets the type, the diarization, and the computer's sound.
    # The New recording page offered a type of its own under More options
    # until v1.296.0; a caller that still gives one is heard.
    chosen = STYLES.get(style) or (STYLES["dictation"] if dictation else None)
    if chosen is not None:
        recording_type = (recording_type or "").strip() or chosen["type"]
        with_computer = with_computer or chosen["computer"]
    if diarize is None:
        diarize = chosen["diarize"] if chosen is not None else True
    diarize = bool(diarize)
    # With no title given the recording is named for its kind and the moment
    # (v1.296.0): "Client meeting 17 Dec 2026 14:05", "Letter ...". With no
    # kind, or Transcript only, for its type as before; and so is the shipped
    # As dictated, which says how the words are written up, not what they are.
    named_for = ""
    if kind is not None and not transcript_only:
        as_dictated = kind.built_in and kind.key == "dictation"
        named_for = "" if as_dictated else kind.name
    title = (title or "").strip()[:300] or (
        f"{named_for or recording_type or 'Recording'} {when:%d %b %Y %H:%M}"
    )
    sources = ["microphone", "computer"] if with_computer else ["microphone"]
    # The memo written automatically (v1.263.0): only for a recording kept
    # on its own, where Write the memo is, and only while one can be written.
    if memo:
        from core import dictation as _dictation

        memo = bool(dictation) and case is None and _dictation.memo_offered()
    # The kind (v1.295.0): Transcript only writes nothing, so nothing is
    # written by itself either.
    if transcript_only:
        kind, memo = None, False
    kind_key = "none" if transcript_only else (str(kind.pk) if kind else "")
    kind_name = NO_KIND_NAME if transcript_only else (kind.name if kind else "")
    # "Then send it to" (v1.264.0): a colleague, for a recording kept on its
    # own; a case is shared by its own rules.
    if send_to is not None and not (dictation and case is None):
        send_to = None
    # "Save it in folder" (v1.266.0): the person's own Folder, for a
    # recording kept on its own. Sorting only.
    if folder is not None and not (
        dictation and case is None and folder.user_id == user.pk
    ):
        folder = None
    batch = Batch.objects.create(user=user, is_live=True)
    recording = Recording.objects.create(
        batch=batch,
        user=user,
        case=case,
        recording_type=(recording_type or "").strip()[:60],
        title=title,
        original_filename=f"{title[:200]}{FILENAME_SUFFIX}",
        media_state=MediaState.UPLOADING,
        spoken_language=(language or "")[:10],
        translate=bool(translate),
        diarize=diarize,
        preprocessing="standard",
        is_dictation=bool(dictation),
        last_used=when if dictation else None,
        memo_wanted=bool(memo),
        send_to=send_to,
        sort_folder=folder,
        live={
            "started": when.isoformat(),
            "style": style if style in STYLES else ("dictation" if dictation else ""),
            "sources": sources,
            "browser": (browser or "")[:120],
            "pauses": [],
            "ended": "",
            # The kind chosen before Record (v1.295.0): the template's id, or
            # "none" for Transcript only, and its name as it was that day.
            "kind": kind_key,
            "kind_name": kind_name,
        },
    )
    audit.write(
        audit.Category.RECORDINGS,
        "Live recording started",
        actor=user,
        request=request,
        affected_user=owner if owner.pk != user.pk else None,
        object_type="recording",
        object_id=recording.pk,
        object_label=recording.original_filename,
        case=case.name if case is not None else "",
        dictation=bool(dictation),
        style=style if style in STYLES else "",
        kind=kind_name,
        sources=sources,
        language=language or "auto",
        translate=bool(translate),
        memo=bool(memo),
        send_to=send_to.username if send_to is not None else "",
    )
    if case is not None:
        cases.note_activity(case, by=user)
    return recording


# Transcription during the recording (Phase 3, step five) ----------------------------
#
# While a recording continues, every closed stretch of it is transcribed at
# finished quality, so that at Stop only the last stretch remains. A stretch
# is five minutes of recorded audio, closed when the next begins, at a pause,
# or at Stop; each is cut from the pieces already on the server, prepared as
# a Side is, and sent to the service as a Run of the Recording's one open Job
# at the live priority. Nothing is shown until the Transcript is whole.

# A pause closes a stretch only when it is long enough to be worth a job of
# its own; a shorter one runs on into the next.
SHORTEST_STRETCH = 20.0
# The cut may come back short while the last pieces are still arriving; it
# is tried again a few times before what there is goes.
STRETCH_TRIES = 6
STRETCH_RETRY_SECONDS = 10
# Speakers across stretches: the engine labels each stretch on its own, and
# the labels are matched across stretches by their voice embeddings. Two
# labels this close are one person.
SAME_VOICE = 0.72


def stretches_of(recording: Recording) -> list:
    return list((recording.live or {}).get("stretches") or [])


def change_live(recording: Recording, change) -> dict:
    """Change the recording's live facts under a row lock, on a fresh copy.

    The page (a web process) and the media worker both write into the one
    JSON field while a recording runs: the page adds a stretch, the worker
    marks one sent. Each reads the row afresh, locked, so neither writes
    over the other's change with a stale copy of the whole. `change` is
    given the facts and edits them in place; what it returns is returned.
    """
    with transaction.atomic():
        fresh = Recording.objects.select_for_update().get(pk=recording.pk)
        live = dict(fresh.live or {})
        told = change(live)
        fresh.live = live
        fresh.save(update_fields=["live"])
    recording.live = live
    return told


def stretch_path(recording: Recording, number: int, side_number: int) -> Path:
    """Where one stretch of one Side lives, prepared for the service."""
    return recording.folder / "stretches" / f"{number:03d}-{side_number}.wav"


def stretch_closed(
    recording: Recording, end_seconds: float, request=None
) -> dict | None:
    """The page says a stretch has closed at `end_seconds` of recorded time.

    Written down and handed to the media worker, which cuts and sends it. A
    stretch shorter than the shortest is not closed: it runs on. Nothing is
    closed on a recording that has ended, which the tail handles itself.
    """
    if recording.media_state != MediaState.UPLOADING:
        return None
    end = round(float(end_seconds), 1)

    def close(live: dict):
        if live.get("ended"):
            return None
        stretches = list(live.get("stretches") or [])
        start = float(stretches[-1]["end"]) if stretches else 0.0
        if end - start < SHORTEST_STRETCH:
            return None
        one = {
            "number": len(stretches) + 1,
            "start": start,
            "end": end,
            "state": "cutting",
        }
        stretches.append(one)
        live["stretches"] = stretches
        return one

    one = change_live(recording, close)
    if one is None:
        return None

    from core.tasks import prepare_stretch

    prepare_stretch.defer(
        recording_id=str(recording.pk), number=one["number"], attempt=1
    )
    log.info(
        "recording %s: stretch %d closed at %.1f s", recording.pk, one["number"], end
    )
    return one


def _live_sides(recording: Recording) -> list:
    """The Sides a Live recording has by how it was made: two for a call
    with the computer's sound, one otherwise. Made once, kept after."""
    if recording.sides.exists():
        return list(recording.sides.order_by("number"))
    if "computer" in ((recording.live or {}).get("sources") or []):
        recording.is_two_channel_call = True
        recording.tracks_distinct = 1
        for number, name in zip((1, 2), ("This side", "The other side"), strict=True):
            Side.objects.create(
                recording=recording, number=number, kind=Side.CHANNEL, name=name
            )
    else:
        recording.is_two_channel_call = False
        recording.tracks_distinct = 1
        Side.objects.create(recording=recording, number=1, kind=Side.WHOLE, name="")
    recording.save(update_fields=["is_two_channel_call", "tracks_distinct"])
    return list(recording.sides.order_by("number"))


def _source_for_stretches(recording: Recording) -> Path | None:
    """The bytes to cut from: the sidecar's growing file while it records,
    the original once it has ended and been taken."""
    if recording.original_path.exists():
        return recording.original_path
    return _arrived(recording)


def cut_stretch(recording: Recording, number: int) -> str:
    """Cut one stretch from what has arrived and prepare it for the service.

    Returns "ready" when the cut is the length the page said, "short" when
    the last pieces have not arrived yet (the caller tries again), and
    "gone" when there is nothing to cut from.
    """
    from core import media

    one = next((s for s in stretches_of(recording) if s["number"] == number), None)
    if one is None:
        return "gone"
    source = _source_for_stretches(recording)
    if source is None:
        return "gone"
    start, end = float(one["start"]), float(one["end"])
    probed = media.probe(source)
    track = probed.best_track
    shortest = None
    for side in _live_sides(recording):
        channel = side.number - 1 if side.kind == Side.CHANNEL else None
        target = stretch_path(recording, number, side.number)
        media.make_asr_audio(
            source,
            target,
            track,
            channel=channel,
            profile=recording.preprocessing,
            span=(start, end),
        )
        got = media.probe(target).duration_seconds or 0.0
        shortest = got if shortest is None else min(shortest, got)
    if shortest is not None and shortest < (end - start) - 2.0:
        return "short"
    return "ready"


def open_job(recording: Recording):
    """The one Job a recording in stretches has, open until its last stretch."""
    from core.jobs import Job, JobState

    # Under the recording's row lock (v1.131.0): a short stretch's retry and
    # the next stretch can both arrive here, and two open Jobs would leave one
    # never merged.
    with transaction.atomic():
        Recording.objects.select_for_update().get(pk=recording.pk)
        job = Job.objects.filter(recording=recording, open=True).first()
        if job is None:
            job = Job.objects.create(
                recording=recording,
                batch=recording.batch,
                open=True,
                state=JobState.QUEUED,
            )
    return job


def runs_for_stretch(recording: Recording, number: int) -> list:
    """One Run per Side for a stretch that is cut, on the recording's open Job."""
    from core.jobs import Run

    one = next(s for s in stretches_of(recording) if s["number"] == number)
    job = open_job(recording)
    made = []
    for side in _live_sides(recording):
        run, _ = Run.objects.get_or_create(
            job=job,
            side=side,
            stretch=number,
            defaults={
                "offset_seconds": float(one["start"]),
                "seconds": float(one["end"]) - float(one["start"]),
            },
        )
        made.append(run)
    return made


def mark_stretch(recording: Recording, number: int, state: str) -> None:
    def mark(live: dict):
        for one in live.get("stretches") or []:
            if one["number"] == number:
                one["state"] = state

    change_live(recording, mark)


def finish_stretches(recording: Recording):
    """At Stop, once the whole file is in: the last stretch, and the Job closed.

    The tail runs from the last closed stretch to the end; a tail too short
    to be a job of its own (a person who pressed Stop a moment after a
    stretch closed) is still sent, since the words in it are the words that
    ended the meeting. A Job with no Runs at all (every stretch failed to
    cut) is closed and left to fail plainly.
    """
    from core import media
    from core.jobs import JobState

    stretches = stretches_of(recording)
    if not stretches:
        return None
    seconds = float(recording.duration_seconds or 0.0)
    last_end = float(stretches[-1]["end"])
    job = open_job(recording)
    # A stretch that failed while recording gets one more try now that the
    # whole file is in and nothing is still arriving.
    for one in stretches:
        if one.get("state") == "failed":
            try:
                cut_stretch(recording, one["number"])
            except media.MediaError:
                number = one["number"]
                log.exception("stretch %d failed again (%s)", number, recording.pk)
                continue
            runs_for_stretch(recording, one["number"])
            mark_stretch(recording, one["number"], "sent")
    if seconds - last_end > 0.5:
        number = len(stretches) + 1

        def add_tail(live: dict):
            live["stretches"] = list(live.get("stretches") or []) + [
                {
                    "number": number,
                    "start": last_end,
                    "end": round(seconds, 1),
                    "state": "cutting",
                }
            ]

        change_live(recording, add_tail)
        try:
            cut_stretch(recording, number)
        except media.MediaError:
            log.exception("the tail of recording %s could not be cut", recording.pk)
            mark_stretch(recording, number, "failed")
        else:
            runs_for_stretch(recording, number)
            mark_stretch(recording, number, "sent")
    job.open = False
    if not job.runs.exists():
        job.state = JobState.FAILED
        job.failure_class = "media_failed"
    job.save(update_fields=["open", "state", "failure_class"])
    return job


def note_upload(recording: Recording, tus_id: str) -> bool:
    """The sidecar upload this recording's pieces go into, remembered.

    Only an id in the sidecar's own shape is kept (v1.130.0): the id is later
    joined onto the uploads folder and moved, so a path is never one.
    """
    from core.uploads import UPLOAD_ID

    if not UPLOAD_ID.match(tus_id or ""):
        return False
    change_live(recording, lambda live: live.update(tus_id=tus_id))
    return True


def _arrived(recording: Recording) -> Path | None:
    """The sidecar's file this recording's pieces went into, if it is there."""
    from core.uploads import arrived_file

    return arrived_file((recording.live or {}).get("tus_id", ""))


# The speakers pass (v1.94.0) --------------------------------------------------------
#
# Under Nemotron a stretch carries no voice prints, so the labels the stretches
# gave cannot be matched by voice and every stretch numbers its own speakers.
# One diarize-only pass over the whole recording at Stop, on the fast lane,
# matches them: queue.relabel gives each line the whole recording's speaker.


def wants_speakers_pass(recording: Recording, results: dict) -> bool:
    """Whether the stretches' speakers still need matching: more than one
    stretch carried speakers, and none carried the voice prints that match
    them at merge (pyannote's)."""
    if not recording.diarize:
        return False
    with_speakers = [
        one for one in results.values() if (one.get("speakers") or {}).get("labels")
    ]
    if len(with_speakers) < 2:
        return False
    return not any(
        (one.get("speakers") or {}).get("embeddings") for one in with_speakers
    )


def ask_for_speakers_pass(recording: Recording, results: dict):
    """One Job of the speakers kind, a Run per Side over the whole prepared
    audio, handed to the service like any other. The Transcript is already
    on the page; the labels change when the pass lands."""
    if not wants_speakers_pass(recording, results):
        return None
    from core.jobs import SPEAKERS, Job, JobState, Run
    from core.tasks import hand_over_job

    job = Job.objects.create(
        recording=recording, batch=recording.batch, kind=SPEAKERS, state=JobState.QUEUED
    )
    for side in _live_sides(recording):
        Run.objects.create(job=job, side=side)
    mark_speakers_pass(recording, "waiting")
    from core.deferring import after_commit

    after_commit(lambda: hand_over_job.defer(job_id=str(job.pk)))
    log.info("recording %s: speakers pass asked for", recording.pk)
    return job


def mark_speakers_pass(recording: Recording, state: str) -> None:
    change_live(recording, lambda live: live.update(speakers_pass=state))


def speakers_pass_state(recording) -> str:
    """ "", or waiting, running, done, failed."""
    return str((getattr(recording, "live", None) or {}).get("speakers_pass") or "")


def ended(
    recording: Recording,
    *,
    how: str,
    pauses: list | None = None,
    seconds: float | None = None,
    computer_ended_at: float | None = None,
    taps: list | None = None,
    marks: list | None = None,
    request=None,
) -> None:
    """The recording has ended: by Stop, the limit, the disk, or the page closing.

    Whatever arrived is the Recording. When the sidecar has already finished
    the upload, the pipeline is on its way and this only writes the facts
    down; when it has not (the page closed, the browser died), the pieces on
    the server are taken as the file and the pipeline starts from them.
    """
    if (recording.live or {}).get("ended"):
        return

    def end(live: dict):
        if live.get("ended"):
            return False
        live["ended"] = how if how in ENDINGS and how else "closed"
        live["ended_at"] = timezone.localtime(timezone.now()).isoformat()
        live["pauses"] = [
            {"at": float(one.get("at", 0)), "seconds": float(one.get("seconds", 0))}
            for one in (pauses or [])
            if isinstance(one, dict)
        ][:200]
        if seconds is not None:
            live["seconds"] = round(float(seconds), 1)
        if computer_ended_at is not None:
            live["computer_ended_at"] = round(float(computer_ended_at), 1)
        return True

    if not change_live(recording, end):
        return
    live = recording.live
    recording.speaker_taps = _clean_taps(taps)
    recording.marks = _clean_marks(marks)
    recording.save(update_fields=["speaker_taps", "marks"])

    if recording.media_state == MediaState.UPLOADING and how != "stop":
        _take_what_arrived(recording)

    audit.write(
        audit.Category.RECORDINGS,
        "Live recording finished",
        actor=request.user if request is not None and how == "stop" else None,
        system=(
            None
            if request is not None and how == "stop"
            else ("sweeper" if how == "quiet" else "record page")
        ),
        request=request,
        object_type="recording",
        object_id=recording.pk,
        object_label=recording.original_filename,
        how=live["ended"],
        seconds=live.get("seconds"),
        pauses=len(live["pauses"]),
        taps=len(recording.speaker_taps),
        marks=len(recording.marks),
        stretches=len(live.get("stretches") or []),
    )


def _clean_taps(taps) -> list:
    """The taps as moments and names, in time order, at most five hundred."""
    kept = []
    for one in taps or []:
        if not isinstance(one, dict):
            continue
        name = str(one.get("name") or "").strip()[:60]
        try:
            at = max(0.0, float(one.get("at", 0)))
        except (TypeError, ValueError):
            continue
        if name:
            kept.append({"at": round(at, 1), "name": name})
    kept.sort(key=lambda one: one["at"])
    return kept[:500]


def _clean_marks(marks) -> list:
    kept = []
    for one in marks or []:
        if not isinstance(one, dict):
            continue
        try:
            at = max(0.0, float(one.get("at", 0)))
        except (TypeError, ValueError):
            continue
        kept.append(
            {"at": round(at, 1), "word": str(one.get("word") or "").strip()[:80]}
        )
    kept.sort(key=lambda one: one["at"])
    return kept[:500]


# Speaker names from the taps ------------------------------------------------------


def name_from_taps(recording: Recording, transcript) -> int:
    """Give each diarized Speaker the name whose taps cover most of its speech.

    A tap covers from its moment to the next tap's. For a one-channel
    Recording every Segment counts; for a Two-channel call only the first
    Side's, the microphone's, since the far side of a call was not in the
    room to be tapped. A label nobody's taps cover keeps its name. Each
    naming is the ordinary rename, and a tapped person who is not yet a
    Person of the Case becomes one.
    """
    taps = recording.speaker_taps or []
    if not taps or transcript is None:
        return 0
    from core import people

    spans = []
    for index, tap in enumerate(taps):
        until = taps[index + 1]["at"] if index + 1 < len(taps) else float("inf")
        spans.append((tap["at"], until, tap["name"]))

    segments = transcript.segments.all()
    if recording.is_two_channel_call:
        first = recording.sides.order_by("number").first()
        segments = segments.filter(side=first) if first is not None else segments

    coverage: dict[str, dict[str, float]] = {}
    for segment in segments:
        label = segment.speaker_label or segment.speaker
        if not label:
            continue
        for start, until, name in spans:
            overlap = min(segment.end, until) - max(segment.start, start)
            if overlap > 0:
                coverage.setdefault(label, {}).setdefault(name, 0.0)
                coverage[label][name] += overlap

    named = 0
    for label, by_name in coverage.items():
        name = max(by_name.items(), key=lambda pair: pair[1])[0]
        changed = (
            segments.filter(speaker_label=label)
            .exclude(speaker=name)
            .update(speaker=name)
        )
        if changed:
            named += 1
            people.on_named(recording, name, by=recording.user, how="named from taps")
    if named:
        audit.write(
            audit.Category.EDITS,
            "Speakers named from taps",
            system="record page",
            affected_user=recording.user,
            object_type="recording",
            object_id=recording.pk,
            object_label=recording.original_filename,
            labels_named=named,
        )
        change_live(recording, lambda live: live.update(named_from_taps=named))
    return named


def people_expected(case) -> list[str]:
    """The Case's People, for the Record page's buttons."""
    return list(case.people.order_by("name").values_list("name", flat=True))


def _take_what_arrived(recording: Recording) -> None:
    """The sidecar's partial file becomes the Recording's original.

    The browser did not finish the upload (the page closed, the computer
    slept). The pieces that reached the sidecar are on its disk under the
    upload's id; they are moved into place and the pipeline starts, as the
    post-finish hook would have done. Nothing arrived at all is a Recording
    with nothing in it, which is marked failed and says why.
    """
    from core.tasks import prepare_recording
    from core.uploads import claim

    if not claim(recording):
        # The sidecar's finish took it first; nothing to do.
        return
    arrived = _arrived(recording)
    if arrived is None or arrived.stat().st_size == 0:
        recording.media_state = MediaState.FAILED
        recording.failure_message = "The recording ended before any sound arrived."
        recording.save(update_fields=["media_state", "failure_message"])
        return
    recording.folder.mkdir(parents=True, exist_ok=True)
    shutil.move(str(arrived), recording.original_path)
    recording.measure_disk()
    arrived.with_name(f"{arrived.name}.info").unlink(missing_ok=True)
    recording.size_bytes = recording.original_path.stat().st_size
    recording.media_state = MediaState.CHECKING
    recording.save(update_fields=["size_bytes", "media_state"])
    prepare_recording.defer(recording_id=str(recording.pk))
    log.info(
        "live recording %s ended early; %d bytes taken",
        recording.pk,
        recording.size_bytes,
    )


# A recording left open (v1.268.0) ---------------------------------------------------
#
# Only the page ends a Live recording: Stop, or the message it sends as it
# closes. A browser that crashes, a battery that runs flat or a network that
# drops sends neither, and the Recording stayed "recording" for good while the
# nightly sweep threw its sound away as a day-old piece belonging to nothing.
# The minute sweep now ends one itself once nothing has arrived for it for
# two hours, with what had been sent. Two hours and not a few minutes because
# a Pause sends nothing either, and a recording paused over lunch must not be
# ended under the person; the sound is in no danger for a day.

LEFT_OPEN_AFTER = timedelta(hours=2)


def end_those_left_open() -> int:
    """End each Live recording nothing has arrived for in two hours.

    How long it has been quiet is read from the pieces on the disk, as it is
    for an upload; one with no piece at all is timed from when it was made.
    One the person stopped, whose last piece then never came, is taken in
    the same way: Stop leaves the taking to the upload's own finish.
    """
    from core import uploads

    waiting = Recording.objects.filter(
        media_state=MediaState.UPLOADING, batch__is_live=True
    )
    if not waiting.exists():
        return 0
    arriving = uploads.in_flight()
    now = timezone.now()
    ended_now = 0
    for recording in waiting:
        if not recording.live:
            continue
        _received, quiet_for = arriving.get(str(recording.pk), (None, None))
        if quiet_for is None:
            quiet_for = (now - recording.created).total_seconds()
        if quiet_for < LEFT_OPEN_AFTER.total_seconds():
            continue
        if recording.live.get("ended"):
            _take_what_arrived(recording)
        else:
            ended(recording, how="quiet")
        log.warning(
            "live recording %s was left open; ended with what had arrived",
            recording.pk,
        )
        ended_now += 1
    return ended_now


# The queue line -------------------------------------------------------------------


def measured_speed() -> float:
    """Audio seconds per second of transcription, over the last twenty jobs."""
    from core.jobs import Job, JobState

    audio = 0.0
    took = 0.0
    for job in (
        Job.objects.filter(state=JobState.DONE, finished__isnull=False)
        .select_related("recording")
        .order_by("-created")[:SPEED_WINDOW]
    ):
        length = job.recording.duration_seconds or 0
        seconds = (job.finished - job.created).total_seconds()
        if length > 0 and seconds > 0:
            audio += length
            took += seconds
    return audio / took if took > 0 and audio > 0 else ASSUMED_SPEED


def line_for(recording: Recording) -> dict:
    """Where a Recording stands, in words, for the page and the Case row.

    "state" is one of recording, preparing, queued, transcribing, ready,
    failed; "says" is the sentence a person reads.
    """
    from core.jobs import JobState

    if hasattr(recording, "transcript"):
        return {"state": "ready", "says": "Ready."}
    if recording.media_state in (MediaState.FAILED, MediaState.REJECTED):
        return {
            "state": "failed",
            "says": recording.failure_message or "The recording could not be used.",
        }
    if recording.media_state == MediaState.UPLOADING:
        return {"state": "recording", "says": "Recording."}
    job = recording.jobs.order_by("-created").first()
    if job is None or job.state not in (JobState.QUEUED, JobState.RUNNING):
        return {"state": "preparing", "says": "Preparing the sound."}
    if job.in_stretches:
        # Most of it was transcribed while it recorded; what is left is the
        # last stretch, which is minutes at most.
        left = job.runs.exclude(state="done").order_by("-stretch").first()
        if left is None:
            return {"state": "transcribing", "says": "Finishing."}
        wait = max(1.0, left.seconds) / measured_speed()
        about = max(1, int(wait) + (1 if wait > int(wait) else 0))
        return {
            "state": "transcribing",
            "says": f"Finishing: about {about} minute{'s' if about != 1 else ''}.",
        }
    run = job.runs.order_by("side__number").first()
    if job.state == JobState.RUNNING or (run is not None and run.state == "running"):
        return {"state": "transcribing", "says": "Transcribing."}
    ahead = run.position if run is not None and run.position is not None else 0
    minutes_ahead = (
        run.audio_minutes_ahead if run is not None and run.audio_minutes_ahead else 0.0
    )
    own = (recording.duration_seconds or 0) / 60.0
    wait = (minutes_ahead + own) / measured_speed()
    about = max(1, int(wait) + (1 if wait > int(wait) else 0))
    minutes = f"{about} minute{'s' if about != 1 else ''}"
    if ahead <= 0:
        return {"state": "queued", "says": f"Next in line, about {minutes}."}
    return {
        "state": "queued",
        "says": f"{ahead} recording{'s' if ahead != 1 else ''} ahead, about {minutes}.",
    }


# The Provenance --------------------------------------------------------------------

ENDINGS = {
    "stop": "ended by Stop",
    "limit": "stopped at the longest allowed length",
    "closed": "ended when the page closed, with what had been sent",
    "disk": "ended when the server stopped taking it",
    "device": "ended when the microphone stopped, with what had been sent",
    "quiet": (
        "ended by the server after nothing had arrived for two hours, "
        "with what had been sent"
    ),
    "": "still recording",
}


def provenance_rows(recording) -> list[tuple[str, str]]:
    """What the Details panel and the Word export say about a Live recording."""
    facts = recording.live or {}
    if not facts:
        return []
    sources = facts.get("sources") or ["microphone"]
    said = (
        "the microphone"
        if sources == ["microphone"]
        else "the microphone and the computer's sound"
    )
    ending = ENDINGS.get(facts.get("ended", ""), "ended")
    rows = [("Recorded live", f"On the Record page, from {said}; {ending}")]
    stretches = facts.get("stretches") or []
    if stretches:
        count = len(stretches)
        rows.append(
            (
                "Transcribed while recording",
                f"in {count} stretch{'es' if count != 1 else ''}, the last at Stop",
            )
        )
    matched = facts.get("speakers_pass")
    if matched == "done":
        rows.append(("Speakers", "matched over the whole recording at Stop"))
    elif matched == "failed":
        rows.append(
            ("Speakers", "numbered within each stretch; the pass at Stop failed")
        )
    elif matched:
        rows.append(("Speakers", "being matched over the whole recording"))
    if facts.get("named_from_taps"):
        count = facts["named_from_taps"]
        rows.append(
            ("Speakers named from taps", f"{count} speaker{'s' if count != 1 else ''}")
        )
    if recording.marks:
        count = len(recording.marks)
        rows.append(("Marks", f"{count} mark{'s' if count != 1 else ''}"))
    if facts.get("computer_ended_at") is not None:
        at = facts["computer_ended_at"]
        rows.append(
            (
                "The computer's sound",
                f"stopped at {int(at // 60)}:{int(at % 60):02d}; the microphone "
                "alone after that",
            )
        )
    if facts.get("browser"):
        rows.append(("Recorded with", facts["browser"][:80]))
    pauses = facts.get("pauses") or []
    if pauses:
        rows.append(
            (
                "Pauses",
                "; ".join(
                    f"at {int(one['at'] // 60)}:{int(one['at'] % 60):02d} for "
                    f"{int(one['seconds'])} s"
                    for one in pauses
                ),
            )
        )
    return rows

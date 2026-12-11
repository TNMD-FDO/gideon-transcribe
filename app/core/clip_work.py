"""Making a Clip's file, and everything a Clip is downloaded as.

The render runs on the media worker beside Playback copies, within that
worker's own concurrency, never in the serial Queue: ten Clips saved at once
wait their turn showing Rendering, and none of them keeps a Workspace alive.
"""

from __future__ import annotations

import logging
import tempfile
import zipfile
from pathlib import Path

from django.utils import timezone

from core import audit, exports, media
from core.clips import Clip, RenderState, transcript_mark

log = logging.getLogger("transcribe.clips")

# A render fails after the Clip's own length plus five minutes. A one-minute
# clip that has not finished in six is not going to. An Incident clip gets a
# minute more per camera (Phase 7 chapter 1).
EXTRA_SECONDS = 5 * 60
CAMERA_SECONDS = 60


def timeout_for(clip: Clip) -> int:
    cameras = len((clip.picture or {}).get("cameras") or [])
    return int(clip.seconds) + EXTRA_SECONDS + CAMERA_SECONDS * cameras


def tiles_of(clip: Clip) -> tuple[list[media.Tile], int, str]:
    """An Incident clip's tiles from its own picture, and the sound's index.

    Nothing is read from the Incident, the Event or the camera rows: the
    offsets, ids and recording ids were copied when the clip was made, so
    Render again is the same render. The third value is the plain reason
    when a tile cannot be made, with an empty list then.
    """
    from core.recordings import Recording

    picture = clip.picture or {}
    cameras = picture.get("cameras") or []
    wanted = [str(one.get("recording", "")) for one in cameras]
    found = {str(one.pk): one for one in Recording.objects.filter(pk__in=wanted)}
    tiles = []
    for one in cameras:
        recording = found.get(str(one.get("recording", "")))
        if recording is not None and recording.case_id != clip.recording.case_id:
            # A camera moved to another case: its pictures stay there.
            return [], 0, f"camera {one.get('label', '')} is no longer in this case"
        source = recording.playback_path() if recording is not None else None
        if source is None or not source.exists():
            return (
                [],
                0,
                f"the playback copy of camera {one.get('label', '')} is missing",
            )
        tiles.append(
            media.Tile(
                source=source,
                offset=float(one.get("offset", 0.0)),
                label=str(one.get("label", "")),
            )
        )
    ids = [str(one.get("camera", "")) for one in cameras]
    if not tiles or str(picture.get("sound", "")) not in ids:
        return [], 0, "the sound camera is not among the clip's cameras"
    return tiles, ids.index(str(picture.get("sound"))), ""


def render(clip: Clip) -> Clip:
    """Cut the file, and say plainly if it could not be cut.

    Burned captions are written to a temporary file and given to ffmpeg; they
    are never stored beside the rendered file, because everything else about a
    Clip is built when it is downloaded. An Incident clip is cut from its own
    picture instead, by cut_wall, with the same states and rows.
    """
    picture = clip.picture
    tiles: list = []
    sound = 0
    if picture is None:
        source = clip.recording.playback_path()
        if source is None or not source.exists():
            return _failed(clip, "clip_render_failed", "there is no playback copy yet")
    else:
        tiles, sound, why = tiles_of(clip)
        if why:
            return _failed(clip, "clip_render_failed", why)

    clip.state = RenderState.RENDERING
    clip.save(update_fields=["state"])

    captions = None
    written = None
    try:
        if picture is not None:
            burn_clock = (
                bool(picture.get("burn_clock")) and picture.get("clock") is not None
            )
            media.cut_wall(
                tiles,
                clip.path,
                clip.seconds,
                layout=picture.get("layout", media.GRID),
                sound=sound,
                clock=int(picture["clock"]) if burn_clock else None,
                labels=bool(picture.get("burn_ids", True)),
                timeout=timeout_for(clip),
            )
        else:
            if clip.burn_captions and clip.is_video:
                # ffmpeg reads it by name, so it is written and closed first
                # and taken away in the finally below however this ends.
                handle, name = tempfile.mkstemp(suffix=".srt")
                written = Path(name)
                with open(handle, "w", encoding="utf-8") as into:
                    into.write(srt_for(clip))
                captions = written

            media.cut_clip(
                source,
                clip.path,
                clip.start,
                clip.end,
                captions=captions,
                timeout=timeout_for(clip),
            )
    except media.MediaError as problem:
        return _failed(clip, problem.reason_class, problem.message)
    except Exception:  # noqa: BLE001 - a render failing must not stop the worker
        log.exception("the render of clip %s failed", clip.id)
        if picture is not None:
            # A wall that timed out leaves a part-written file; it must not
            # count against anybody's quota.
            clip.path.unlink(missing_ok=True)
            clip.recording.measure_disk()
        return _failed(clip, "clip_render_failed", "the render failed")
    finally:
        if written is not None:
            written.unlink(missing_ok=True)

    clip.state = RenderState.READY
    clip.failure_class = ""
    clip.rendered = timezone.now()
    clip.size_bytes = clip.path.stat().st_size
    clip.captions_of = transcript_mark(clip.recording) if clip.burn_captions else ""
    # The copy somebody already holds is now the wrong one.
    clip.first_downloaded = None
    clip.downloads = 0
    clip.save()
    # The Recording's figure on disk, now that a file landed in its folder
    # (v1.134.0).
    clip.recording.measure_disk()

    log.info(
        "clip %s rendered: %.1f s, %d bytes", clip.id, clip.seconds, clip.size_bytes
    )
    return clip


def _failed(clip: Clip, reason: str, why: str) -> Clip:
    log.warning("clip %s failed: %s", clip.id, why)
    clip.state = RenderState.FAILED
    clip.failure_class = reason
    clip.save(update_fields=["state", "failure_class"])
    audit.write(
        audit.Category.CLIPS,
        "Clip render failed",
        system="media worker",
        affected_user=clip.recording.user,
        object_type="clip",
        object_id=clip.pk,
        object_label=clip.span_label,
        outcome=audit.Outcome.FAILURE,
        reason_class=reason,
    )
    return clip


# What comes down with a Clip ---------------------------------------------------


# How long a Camera caption stays on screen inside a Clip, at most.
CAMERA_CAPTION_SECONDS = 4.0


def srt_for(clip: Clip) -> str:
    """The cues inside the span, shifted so the file starts at zero.

    A described Moment inside the span is a cue as well, marked Camera, so a
    Clip made for the courtroom carries what the picture showed with what was
    said (Phase 4).
    """
    timed = [
        (segment.start, min(segment.end, clip.end), None, segment)
        for segment in clip.segments()
    ]
    for moment in camera_moments_in(clip):
        timed.append(
            (moment.at, min(moment.at + CAMERA_CAPTION_SECONDS, clip.end), moment, None)
        )
    timed.sort(key=lambda one: one[0])
    cues = []
    for number, (start, end, moment, segment) in enumerate(timed, start=1):
        if moment is not None:
            text = "Camera: " + exports.camera_text(moment)
        else:
            # The English when the engine wrote one (ADR 0026).
            from core import translation

            said = translation.reading(segment)
            text = f"{segment.speaker}: {said}" if segment.speaker else said
        cues.append(
            f"{number}\r\n"
            f"{exports.srt_time(start - clip.start)} --> "
            f"{exports.srt_time(end - clip.start)}\r\n"
            f"{text}\r\n"
        )
    return "\r\n".join(cues)


def camera_moments_in(clip: Clip) -> list:
    """The described Moments whose time falls inside the Clip, in order."""
    transcript = getattr(clip.recording, "transcript", None)
    return [
        one
        for one in exports.camera_moments(transcript)
        if clip.start <= one.at < clip.end
    ]


def excerpt_for(clip: Clip) -> str:
    """The plain-text export's shape, cut to the span, with its own notice.

    The excerpt keeps the Recording's own times rather than starting at zero,
    so that a line found here can be found in the full Transcript.
    """
    recording = clip.recording
    transcript = getattr(recording, "transcript", None)
    if transcript is None:
        return ""

    segments = clip.segments()
    who = exports.appearances(segments)

    head = [
        exports.title_of(recording),
        (
            f"{exports.kind_line(transcript)}. {recording.original_filename}, "
            f"{exports.clock(clip.start)} to {exports.clock(clip.end)}, uploaded "
            f"{recording.created:{exports.DAY}} by {recording.user.username}. "
            f"Processed {transcript.created:{exports.DAY}} with "
            f"{exports.engine_of(transcript)}."
        ),
    ]
    if who:
        head.append(
            "Speakers: "
            + "; ".join(
                f"{one.name} ({one.label})" if one.label else one.name for one in who
            )
        )

    notice = exports.notice_for(transcript)
    if any(segment.corrected for segment in segments):
        notice += " " + exports.CORRECTED_LEGEND_TEXT
    head.append(notice)
    head.append("")

    lines = []
    for segment in segments:
        name = segment.speaker
        if name and segment.corrected:
            name = f"{name} (corrected)"
        elif not name and segment.corrected:
            name = "corrected"
        at = f"[{exports.clock(segment.start)}]"
        lines.append(f"{at} {name}: {segment.text}" if name else f"{at} {segment.text}")

    return "\r\n".join(head + lines) + "\r\n"


def file_name(clip: Clip, ending: str = "") -> str:
    """The Recording's title, the Clip's title, and the span, made safe."""
    stem = (
        f"{exports.safe_name(exports.title_of(clip.recording))} - "
        f"{exports.safe_name(clip.title)} "
        f"{_stamp(clip.start)}-{_stamp(clip.end)}"
    )
    return f"{stem}{ending}"


def _stamp(seconds: float) -> str:
    """A time a file name can carry: no colons."""
    return exports.clock(seconds).replace(":", ".")


def one_clip(clip: Clip):
    """What comes down when somebody downloads one Clip: an open file to
    stream, its name, and its type.

    With the excerpt on, a zip of the media file, the text, and the captions.
    With it off, the bare media file.

    Never read whole (v1.268.0): the file used to be read into memory, and
    with the excerpt on read again into a zip built in memory and deflated,
    so a long video Clip was held two or three times over by a web process
    with two gigabytes to its name. The bare file is handed over as it
    lies on the disk; the zip is built in a spool file, the media stored
    and not deflated, as every other zip of Clips already is.
    """
    if not clip.include_excerpt or not hasattr(clip.recording, "transcript"):
        return (
            clip.path.open("rb"),
            file_name(clip, clip.suffix),
            "video/mp4" if clip.suffix == ".mp4" else "audio/mpeg",
        )

    spool = exports.spool()
    with zipfile.ZipFile(spool, "w", zipfile.ZIP_DEFLATED) as bundle:
        bundle.write(
            clip.path, file_name(clip, clip.suffix), compress_type=zipfile.ZIP_STORED
        )
        bundle.writestr(file_name(clip, ".txt"), excerpt_for(clip).encode("utf-8"))
        bundle.writestr(file_name(clip, ".srt"), srt_for(clip).encode("utf-8"))
    return spool, file_name(clip, ".zip"), "application/zip"


def add_to_zip(bundle: zipfile.ZipFile, clip: Clip, taken: set[str]) -> None:
    """One Ready Clip inside a bigger zip, flat, with its two files beside it."""
    if clip.state != RenderState.READY or not clip.path.exists():
        return
    # Copied from the file into the zip (v1.134.0), never read whole; and
    # stored, not deflated, because a media file does not compress.
    bundle.write(
        clip.path,
        exports.without_clashes(taken, file_name(clip, clip.suffix)),
        compress_type=zipfile.ZIP_STORED,
    )
    if clip.include_excerpt and hasattr(clip.recording, "transcript"):
        bundle.writestr(
            exports.without_clashes(taken, file_name(clip, ".txt")),
            excerpt_for(clip).encode("utf-8"),
        )
        bundle.writestr(
            exports.without_clashes(taken, file_name(clip, ".srt")),
            srt_for(clip).encode("utf-8"),
        )


def mark_downloaded(clip: Clip, by_the_owner: bool) -> None:
    """The downloaded mark, which only the owner's own download sets.

    An Admin's download is audited and never sets it: the mark is there to
    tell the owner whether they have the file, and an Admin taking a copy
    does not mean they do.
    """
    if not by_the_owner:
        return
    clip.downloads += 1
    if clip.first_downloaded is None:
        clip.first_downloaded = timezone.now()
    clip.save(update_fields=["downloads", "first_downloaded"])

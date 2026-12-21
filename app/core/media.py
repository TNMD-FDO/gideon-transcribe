"""The media pipeline: what happens to a file between arriving and being Ready.

In order: hash it, look inside it, decide whether it can be accepted, work out
its Sides, and make the audio the WhisperX service is sent. The Playback copy
and the waveform come afterwards and never hold recognition up.

All of it runs on the media worker, on CPU only. No container built from the
app image ever sees a GPU.

Everything here shells out to ffmpeg and ffprobe rather than linking anything
into the app: calling a program through pipes and arguments leaves the app's
own terms untouched, and ffmpeg is where thirty years of other people's
knowledge about broken files lives.
"""

from __future__ import annotations

import hashlib
import json
import logging
import math
import os
import subprocess
from dataclasses import dataclass
from pathlib import Path

log = logging.getLogger("transcribe.media")

# What the WhisperX service expects, and what whisperx's own loader produces,
# so the audio passes through it untouched.
SAMPLE_RATE = 16000

# The acceptance decode: ten seconds is enough to know whether a file can be
# read at all, and short enough that a refused upload is refused quickly.
TEST_DECODE_SECONDS = 10

# ffprobe on a large file is quick; ffmpeg on a long one is not. The caps are
# generous, and exist so that a broken file cannot hold a worker for ever.
PROBE_TIMEOUT = 120
DECODE_TIMEOUT = 60 * 60
# A Moment's clip is seconds long and small; two minutes is generous.
DESCRIPTION_TIMEOUT = 120

# The Standard preparation, as the Media handling chapter fixes it: remove the
# DC offset, resample, and normalise loudness in two linear passes so the
# change is a pure volume scale. Off is the same without the loudness pass.
HIGH_PASS = "highpass=f=20"

# Keep wall-clock time. A body-worn camera drops audio, leaving holes in the
# stream. An mp4 keeps a hole, because it carries a timestamp per frame; a WAV
# cannot, so ffmpeg writes the samples end to end and the file comes out
# shorter than the recording by the length of every hole. The transcript is
# then in one timeline and the player in another, and every word after a hole
# is early by the total of the holes before it.
#
# `async=1` fills each hole with silence instead of closing it, and
# `first_pts=0` pads a stream that starts late so the file starts at zero.
# On a file with no holes it does nothing.
KEEP_THE_CLOCK = "aresample=async=1:first_pts=0"
LOUDNORM = "loudnorm=I=-16:TP=-1.5:LRA=20"

# What tells a two-party call from an ordinary stereo recording. Build
# constants rather than admin settings, because an office has no way to judge
# them, and tuned on the office's own two-channel recordings.
#
# The test is the difference signal. Subtract one channel from the other and
# measure what is left, against the quieter of the two channels. On a
# recording where both channels carry the same sound the difference cancels
# and sits below either channel. On a call with one party per channel it does
# not, because the two parties are not talking at the same time.
#
# Measured on the sample corpus on 2026-09-03, as (quieter channel) minus
# (difference), in decibels:
#
#     two-party calls        -13.1, -3.0, -2.6, -2.1
#     ordinary stereo         +1.2, +2.1, +5.0
#
# Zero separates them with room on both sides. A dual-mono recording, where
# the two channels are identical, sits far higher again, because the
# difference cancels almost completely.
DIFFERENCE_MARGIN_DB = 0.0

# A channel this far below the other is silence rather than a party. The
# quietest real call in the corpus had 12.9 dB between its two channels.
SILENT_CHANNEL_DB = 30.0

# Narrowband is what a phone system gives. Nothing wider is tested, because an
# interview recorder and a body-worn camera are stereo without being a call.
NARROWBAND_HZ = 16000


class MediaError(Exception):
    """A media step that could not finish, with words for the person."""

    def __init__(self, message: str, reason_class: str) -> None:
        super().__init__(message)
        self.message = message
        self.reason_class = reason_class


@dataclass(frozen=True)
class Track:
    """One audio stream inside the file."""

    index: int
    codec: str
    channels: int
    sample_rate: int


@dataclass(frozen=True)
class Probe:
    """What ffprobe said, in the shape the pipeline asks questions of."""

    raw: dict
    duration_seconds: float
    tracks: tuple[Track, ...]

    @property
    def has_audio(self) -> bool:
        return bool(self.tracks)

    @property
    def best_track(self) -> Track | None:
        """The track with the most channels, which is whisperx's own rule."""
        return max(self.tracks, key=lambda track: track.channels, default=None)


def threads_per_job() -> int:
    """How many threads one ffmpeg may take.

    The media worker runs several jobs at once and shares the server with the
    web process, the queue, and Postgres. Left alone, each ffmpeg takes every
    core it can see, so four transcodes make the rest of the app wait behind
    them. The office sets this in .env; the specification's default is eight.
    """
    try:
        wanted = int(os.environ.get("MEDIA_THREADS_PER_JOB", "8"))
    except ValueError:
        return 8
    return wanted if wanted > 0 else 8


def _run(arguments: list[str], timeout: int) -> subprocess.CompletedProcess:
    # Every ffmpeg and ffprobe this app runs goes through here, so the cap is
    # applied here rather than at each of the dozen call sites, where it would
    # be forgotten at the thirteenth. It goes before the input, which is where
    # ffmpeg reads a global option.
    if arguments and Path(arguments[0]).name.startswith(("ffmpeg", "ffprobe")):
        arguments = [arguments[0], "-threads", str(threads_per_job()), *arguments[1:]]

    try:
        finished = subprocess.run(
            arguments, capture_output=True, text=True, timeout=timeout, check=False
        )
    except subprocess.TimeoutExpired as problem:
        # The cap is a media failure like any other (v1.131.0): the library's
        # own error had escaped every step and left a Recording "checking".
        raise MediaError(
            "This recording took too long to prepare.", "media_timeout"
        ) from problem
    if finished.returncode != 0:
        _say_why(arguments, finished)
    return finished


def _say_why(arguments: list[str], finished: subprocess.CompletedProcess) -> None:
    """A failed media command's last lines go to the journal, and a full disk
    is named as such (v1.132.0): every failure had been "could not be made"
    with nothing to say why, and the floor was tested only at upload."""
    from core import settings_store, uploads

    tail = (finished.stderr or "").strip().splitlines()[-3:]
    log.warning(
        "%s exited %d: %s",
        Path(arguments[0]).name if arguments else "?",
        finished.returncode,
        " | ".join(line[:200] for line in tail) or "(nothing on stderr)",
    )
    if uploads.free_disk_bytes() < settings_store.minimum_free_disk_bytes():
        # Not the upload refusal's class: that would mark the file as the
        # person's fault; this is the server's, with Retry once there is room.
        raise MediaError("The server's disk is full. Tell IT.", "server_disk_full")


def hash_file(path: Path) -> str:
    """The SHA-256 of what was uploaded, read once, a megabyte at a time."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


# What ffprobe says of an MP4 whose index (the moov box) is missing. A camera
# or an export writes the index last, when the recording is closed, so its
# absence means the file was cut short or copied while still being written:
# a different refusal from undecodable, with a different cure.
NO_INDEX = "moov atom not found"


def refusal_for(stderr: str) -> tuple[str, str]:
    """The message and the reason class for a file ffprobe or ffmpeg refused."""
    from core.recordings import Refusal

    if NO_INDEX in (stderr or ""):
        return Refusal.MESSAGES[Refusal.INCOMPLETE_FILE], Refusal.INCOMPLETE_FILE
    return Refusal.MESSAGES[Refusal.UNDECODABLE], Refusal.UNDECODABLE


def probe(path: Path) -> Probe:
    """Look inside the file. The extension and the declared type are ignored.

    Recordings arrive under extensions that mean nothing, so what is inside
    the file is the only thing worth trusting.
    """
    finished = _run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_format",
            "-show_streams",
            "-of",
            "json",
            str(path),
        ],
        timeout=PROBE_TIMEOUT,
    )
    if finished.returncode != 0:
        raise MediaError(*refusal_for(finished.stderr))

    try:
        raw = json.loads(finished.stdout or "{}")
    except json.JSONDecodeError:
        raise MediaError(
            "The audio in this file could not be decoded", "undecodable"
        ) from None

    tracks = tuple(
        Track(
            index=stream.get("index", 0),
            codec=stream.get("codec_name", ""),
            channels=int(stream.get("channels") or 0),
            sample_rate=int(stream.get("sample_rate") or 0),
        )
        for stream in raw.get("streams", [])
        if stream.get("codec_type") == "audio"
    )

    duration = raw.get("format", {}).get("duration")
    try:
        seconds = float(duration)
    except (TypeError, ValueError):
        seconds = 0.0

    return Probe(raw=raw, duration_seconds=seconds, tracks=tracks)


def forced_decoder(track: Track | None) -> list[str]:
    """Name the decoder when ffmpeg could not work it out for itself.

    A phone system exports G.729 inside a WAV container. A recent ffmpeg
    identifies it; an older one calls the codec unknown and decodes it only
    when told. Naming it costs nothing when it is not needed.
    """
    if track is None or not track.codec or track.codec == "none":
        return ["-c:a", "g729"]
    return []


def test_decode(path: Path, track: Track | None) -> None:
    """Decode the first few seconds, or refuse the file.

    A file with an audio stream that will not decode is refused here rather
    than at the front of the transcription queue an hour later.
    """
    finished = _run(
        [
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            *forced_decoder(track),
            "-i",
            str(path),
            "-t",
            str(TEST_DECODE_SECONDS),
            "-f",
            "null",
            "-",
        ],
        timeout=PROBE_TIMEOUT,
    )
    if finished.returncode != 0:
        raise MediaError(*refusal_for(finished.stderr))


# Sides -----------------------------------------------------------------------


def _astats(path: Path, track: Track | None, filters: str) -> dict[str, float]:
    """Run one astats pass and read the numbers out of what ffmpeg printed."""
    finished = _run(
        [
            "ffmpeg",
            "-nostdin",
            "-v",
            "info",
            *forced_decoder(track),
            "-i",
            str(path),
            # Sound alone (v1.134.0): with "-f null" and no "-vn" ffmpeg
            # decoded a video's whole picture to throw it away.
            "-vn",
            "-af",
            filters,
            "-f",
            "null",
            "-",
        ],
        timeout=DECODE_TIMEOUT,
    )

    return read_levels(finished.stderr)


def read_levels(output: str) -> dict[str, float]:
    """The per-channel levels out of what ffmpeg printed.

    Every line a filter prints carries a prefix naming the filter and its
    address, as `[Parsed_astats_0 @ 0x7f...] Channel: 1`, so the prefix comes
    off before anything is read. Missing that is why this returned nothing at
    all the first time, and a two-party jail call was transcribed as one side.
    """
    found: dict[str, float] = {}
    channel = "overall"
    for raw in output.splitlines():
        line = raw.split("] ", 1)[-1].strip()
        if line.startswith("Channel:"):
            channel = line.split(":", 1)[1].strip()
        elif line.startswith("Overall"):
            channel = "overall"
        elif line.startswith("RMS level dB:"):
            value = line.split(":", 1)[1].strip()
            try:
                found[channel] = float(value)
            except ValueError:
                # A silent channel prints -inf, which is a number to a person
                # and not to Python.
                found[channel] = float("-inf")
    return found


def looks_like_a_call(path: Path, track: Track) -> bool:
    """Whether a two-channel track is one party per channel.

    Three things have to hold. The audio has to be narrowband, because that is
    what a phone system gives and an interview recorder does not. Both channels
    have to carry something, because a silent channel is a fault rather than a
    party. And subtracting one channel from the other has to leave something
    behind: on a recording where both channels carry the same sound, the
    difference cancels to tens of decibels below either channel.
    """
    if track.channels != 2:
        return False
    if track.sample_rate > NARROWBAND_HZ:
        return False

    levels = _astats(path, track, "astats")
    left = levels.get("1", float("-inf"))
    right = levels.get("2", float("-inf"))
    if left == float("-inf") or right == float("-inf"):
        return False
    if abs(left - right) > SILENT_CHANNEL_DB:
        return False

    difference = _astats(path, track, "pan=1c|c0=c0-c1,astats").get("1", float("-inf"))
    if difference == float("-inf"):
        return False

    margin = min(left, right) - difference
    log.info(
        "channels at %.1f and %.1f dB, difference at %.1f dB, margin %.1f dB",
        left,
        right,
        difference,
        margin,
    )
    return margin < DIFFERENCE_MARGIN_DB


# The ASR audio ---------------------------------------------------------------


def _span_arguments(span: tuple[float, float] | None) -> list[str]:
    """The seek and the length for one stretch of the source, before the
    input so the decoder starts near it, and the length after it."""
    if span is None:
        return []
    start, end = span
    return ["-ss", f"{max(0.0, start):.3f}"]


def _span_length(span: tuple[float, float] | None) -> list[str]:
    if span is None:
        return []
    start, end = span
    return ["-t", f"{max(0.0, end - max(0.0, start)):.3f}"]


def _measure_loudness(
    path: Path,
    track: Track | None,
    channel: int | None,
    span: tuple[float, float] | None = None,
) -> dict:
    """The first loudness pass, whose figures the second pass carries.

    Two passes in linear mode keep the change a pure volume scale. In dynamic
    mode the filter would push quiet speech up and loud speech down, which
    would change what the model hears from moment to moment.
    """
    finished = _run(
        [
            "ffmpeg",
            "-nostdin",
            "-v",
            "info",
            *forced_decoder(track),
            *_span_arguments(span),
            "-i",
            str(path),
            *_span_length(span),
            # Sound alone (v1.134.0): the first pass decoded a video's whole
            # picture to measure its loudness.
            "-vn",
            "-af",
            # The same chain the second pass runs, so the figures describe the
            # signal that is actually written.
            f"{KEEP_THE_CLOCK},{_channel_filter(channel)}{HIGH_PASS}"
            f",{LOUDNORM}:print_format=json",
            "-f",
            "null",
            "-",
        ],
        timeout=DECODE_TIMEOUT,
    )
    text = finished.stderr
    start, end = text.rfind("{"), text.rfind("}")
    if start < 0 or end < start:
        return {}
    try:
        return json.loads(text[start : end + 1])
    except json.JSONDecodeError:
        return {}


def _channel_filter(channel: int | None) -> str:
    """Take one channel of a two-channel call, or the whole thing."""
    if channel is None:
        return ""
    return f"pan=1c|c0=c{channel},"


def make_asr_audio(
    source: Path,
    target: Path,
    track: Track | None,
    channel: int | None = None,
    profile: str = "standard",
    span: tuple[float, float] | None = None,
) -> None:
    """One Side, as the service expects it: WAV, 16 kHz, mono, 16-bit PCM.

    This is the format whisperx's own loader produces, so it passes through the
    service untouched. Nothing here trims, removes silence, or drops a track;
    the only thing that can leave speech out is a voice-activity decision, and
    that happens inside the service where it is recorded as a setting.

    `span` is the one exception, and it is not a trim: a stretch of a Live
    recording transcribed while it records (Phase 3, step five) is that span
    of the source, from its start to its end, and the rest is other stretches.
    The loudness is measured over the span, so each stretch is normalised on
    its own, as a whole recording is.
    """
    target.parent.mkdir(parents=True, exist_ok=True)
    filters = f"{KEEP_THE_CLOCK},{_channel_filter(channel)}{HIGH_PASS}"

    if profile == "standard":
        measured = _measure_loudness(source, track, channel, span)
        if measured:
            filters += (
                f",{LOUDNORM}:linear=true"
                f":measured_I={measured['input_i']}"
                f":measured_TP={measured['input_tp']}"
                f":measured_LRA={measured['input_lra']}"
                f":measured_thresh={measured['input_thresh']}"
                f":offset={measured['target_offset']}"
            )
        else:
            # The measurement failed, so the second pass would fall back to
            # dynamic mode without saying so. One pass at the target is
            # honest, and the Provenance records what happened.
            filters += f",{LOUDNORM}"
            log.warning("loudness could not be measured; normalising in one pass")

    finished = _run(
        [
            "ffmpeg",
            "-nostdin",
            "-y",
            "-v",
            "error",
            *forced_decoder(track),
            *_span_arguments(span),
            "-i",
            str(source),
            *_span_length(span),
            "-af",
            filters,
            "-ar",
            str(SAMPLE_RATE),
            "-ac",
            "1",
            "-c:a",
            "pcm_s16le",
            str(target),
        ],
        timeout=DECODE_TIMEOUT,
    )
    if finished.returncode != 0 or not target.exists():
        raise MediaError(
            "The audio in this file could not be prepared for transcription",
            "media_failed",
        )


# The Playback copy ------------------------------------------------------------
#
# Every Recording gets exactly one, and the player never touches the uploaded
# bytes. Chrome and Edge cannot play PCM inside mp4, G.729, or HEVC without
# hardware support, and they seek badly in variable-bitrate MP3. One
# predictable copy removes all of that, and the faithful file of record stays
# outside the app.

# Video already in this shape is copied rather than re-encoded, which turns a
# 50-minute body-worn camera export into a remux of well under a minute.
PLAYBACK_VIDEO_CODEC = "h264"
PLAYBACK_MAX_HEIGHT = 720

# The Playback copy's audio is pinned to 48 kHz, and pinning it is not a
# detail. The loudness filter resamples to 192 kHz inside itself, and with no
# rate asked for, the AAC encoder settles on 96 kHz: a rate browsers refuse to
# decode in an MP4, which fails the whole file rather than only its sound. The
# source is 48 kHz or below in every recording this app accepts.
PLAYBACK_SAMPLE_RATE = 48000

# What a voice recording needs and no more. Anything above this is spent on
# room noise.
PLAYBACK_BITRATE_MONO = "96k"
PLAYBACK_BITRATE_STEREO = "128k"


@dataclass(frozen=True)
class Video:
    """The video stream, when there is one."""

    codec: str
    height: int


def video_stream(raw: dict) -> Video | None:
    for stream in raw.get("streams", []):
        if stream.get("codec_type") == "video":
            # A cover image inside an audio file is a video stream that is one
            # frame long, and is not video.
            if stream.get("disposition", {}).get("attached_pic"):
                continue
            return Video(
                codec=stream.get("codec_name", ""),
                height=int(stream.get("height") or 0),
            )
    return None


def can_copy_video(video: Video) -> bool:
    """Whether the video can be kept as it is rather than encoded again."""
    return (
        video.codec == PLAYBACK_VIDEO_CODEC and 0 < video.height <= PLAYBACK_MAX_HEIGHT
    )


def make_playback_copy(
    source: Path,
    target: Path,
    probed: Probe,
    profile: str = "standard",
) -> None:
    """One file the browser can play, seek in, and start before it has it all.

    The sound is normalised exactly as the ASR audio is, with the figures
    measured in the first pass, so what the listener hears is what the model
    heard. Channels are kept as recorded, so a two-party call still has one
    side per ear.

    Always with the index at the front: a video plays as it downloads only
    when its index is there, and ffmpeg writes it at the end unless told
    otherwise.
    """
    target.parent.mkdir(parents=True, exist_ok=True)
    track = probed.best_track
    video = video_stream(probed.raw)

    # The same first filter the ASR audio gets, so both copies hold a hole the
    # same way and both start at zero. Without it the two are in step only by
    # luck: an mp4 keeps a hole as a jump in its timestamps and a WAV cannot,
    # so they would agree on a clean file and disagree on a body-worn camera's.
    filters = f"{KEEP_THE_CLOCK},{HIGH_PASS}"
    if profile == "standard":
        measured = _measure_loudness(source, track, None)
        if measured:
            filters += (
                f",{LOUDNORM}:linear=true"
                f":measured_I={measured['input_i']}"
                f":measured_TP={measured['input_tp']}"
                f":measured_LRA={measured['input_lra']}"
                f":measured_thresh={measured['input_thresh']}"
                f":offset={measured['target_offset']}"
            )
        else:
            filters += f",{LOUDNORM}"

    channels = 2 if (track and track.channels >= 2) else 1
    arguments = [
        "ffmpeg",
        "-nostdin",
        "-y",
        "-v",
        "error",
        *forced_decoder(track),
        "-i",
        str(source),
        "-af",
        filters,
        "-c:a",
        "aac",
        "-b:a",
        PLAYBACK_BITRATE_STEREO if channels == 2 else PLAYBACK_BITRATE_MONO,
        "-ac",
        str(channels),
        "-ar",
        str(PLAYBACK_SAMPLE_RATE),
        "-movflags",
        "+faststart",
    ]

    if video is None:
        arguments += ["-vn"]
    elif can_copy_video(video):
        arguments += ["-c:v", "copy"]
    else:
        arguments += [
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "23",
            # Down to 720 at most, keeping the shape, and never scaled up.
            # The frame rate is left alone.
            "-vf",
            f"scale=-2:'min({PLAYBACK_MAX_HEIGHT},ih)'",
            "-pix_fmt",
            "yuv420p",
        ]

    # Written under another name and renamed when whole, so that a file under
    # the name the viewer looks for is always a finished one. ffmpeg opens the
    # target at once and, with +faststart, writes the index last and then
    # rewrites the whole file to move it to the front; a browser handed the
    # file in between finds no index, reads blindly, and stalls. That is what
    # a person saw as a frozen player for the minute after transcription
    # finished, because recognition on the GPU is done before this copy is.
    # The extension is kept so ffmpeg still knows the container.
    partial = partial_name(target)
    arguments.append(str(partial))
    finished = _run(arguments, timeout=DECODE_TIMEOUT)
    if finished.returncode != 0 or not partial.exists():
        partial.unlink(missing_ok=True)
        raise MediaError(
            "The playback copy of this recording could not be made", "media_failed"
        )
    os.replace(partial, target)


def partial_name(target: Path) -> Path:
    """`playback.part.mp4` for `playback.mp4`: never a name a page looks for.

    The viewer finds the copy by its exact name and Caddy serves only the
    exact names it is told, so a file still being written under this name is
    invisible to both until the rename.
    """
    return target.with_name(f"{target.stem}.part{target.suffix}")


def playback_suffix(probed: Probe) -> str:
    """mp4 when there is a picture, m4a when there is only sound."""
    return ".mp4" if video_stream(probed.raw) else ".m4a"


# The waveform -----------------------------------------------------------------


# The Timeline draws the whole Recording across the width of the page and
# never zooms, so it can use a few pairs of peaks per pixel and no more. About
# this many pairs for any Recording, whatever its length: two or more per pixel
# on a 4K screen, and a file under 100 KB for a six-hour Recording, where 256
# samples a pair made 27 MB that every opening of the viewer fetched again.
WAVEFORM_PAIRS = 8192
# Never finer than this, audiowaveform's own default: a Recording under about
# 45 seconds is drawn exactly as before.
WAVEFORM_FINEST_ZOOM = 256


def waveform_zoom(
    duration_seconds: float | None, sample_rate: int = PLAYBACK_SAMPLE_RATE
) -> int:
    """Samples per pair of peaks, so that a Recording gives about WAVEFORM_PAIRS."""
    if not duration_seconds or duration_seconds <= 0:
        return WAVEFORM_FINEST_ZOOM
    wanted = math.ceil(duration_seconds * sample_rate / WAVEFORM_PAIRS)
    return max(WAVEFORM_FINEST_ZOOM, wanted)


def make_waveform(
    source: Path,
    target: Path,
    duration_seconds: float | None = None,
    split_channels: bool = False,
) -> None:
    """The peaks the player draws, from the Playback copy.

    audiowaveform reads MP3, WAV, FLAC, Ogg Vorbis, and Opus, and the Playback
    copy is AAC, which is none of them. So ffmpeg decodes it to WAV on the way
    through rather than a second file being written and deleted.

    Eight bits, and as many samples a pair as gives about WAVEFORM_PAIRS pairs
    for the whole Recording: the peaks are a picture the width of the page, and
    more of them would only make the file bigger. The file's own header records
    the zoom used, and that header is where the viewer reads it.

    A Two-channel call gets one lane per Side, audiowaveform's own
    --split-channels; anything else is mixed to one lane, as the chapter says.
    """
    target.parent.mkdir(parents=True, exist_ok=True)
    # Under another name until whole, for the same reason as the playback
    # copy: the page reads this file by its exact name the moment it exists.
    partial = partial_name(target)

    decode = subprocess.Popen(
        [
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            "-i",
            str(source),
            "-f",
            "wav",
            "-",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    try:
        peaks = subprocess.run(
            [
                "audiowaveform",
                "-i",
                "-",
                "--input-format",
                "wav",
                "-o",
                str(partial),
                "--output-format",
                "json",
                "-z",
                str(waveform_zoom(duration_seconds)),
                "-b",
                "8",
                *(["--split-channels"] if split_channels else []),
            ],
            stdin=decode.stdout,
            capture_output=True,
            text=True,
            timeout=DECODE_TIMEOUT,
            check=False,
        )
    except subprocess.TimeoutExpired as problem:
        # The decoder is killed with the reader (v1.132.0): the library's
        # timeout had escaped raw and left an ffmpeg running.
        decode.kill()
        partial.unlink(missing_ok=True)
        raise MediaError(
            "The waveform for this recording took too long to make", "media_timeout"
        ) from problem
    finally:
        if decode.stdout:
            decode.stdout.close()
        try:
            decode.wait(timeout=DECODE_TIMEOUT)
        except subprocess.TimeoutExpired:
            decode.kill()

    if peaks.returncode != 0 or not partial.exists():
        partial.unlink(missing_ok=True)
        raise MediaError(
            "The waveform for this recording could not be made", "media_failed"
        )
    os.replace(partial, target)


# Clips ------------------------------------------------------------------------


# White with a dark outline at the bottom of the picture, one cue per Segment.
# Fixed in code, with no setting: a caption style is a thing to get right once.
def cut_for_description(
    source: Path,
    target: Path,
    start: float,
    end: float,
    *,
    fps: float,
    height: int,
    timeout: int = DESCRIPTION_TIMEOUT,
) -> None:
    """A few seconds of the Playback copy as a small silent video for the engine.

    Seek before the input, as cut_clip does, so the cut is exact and its clock
    starts at zero; the frames are thinned to `fps` and scaled to `height` (never
    up) so the engine is handed as little as tells the story; no sound, since
    the words go as text. The file is the caller's to delete: it is content and
    never kept.

    `fps` is a fraction for a long record span (sixteen frames over twenty
    seconds is 0.8 a second) and goes to ffmpeg as one: rounded to a whole
    number it would be zero, and a zero frame rate cuts nothing, ever.
    """
    span = (start, end)
    arguments = [
        "ffmpeg",
        "-nostdin",
        "-y",
        "-v",
        "error",
        *_span_arguments(span),
        "-i",
        str(source),
        *_span_length(span),
        "-an",
        "-vf",
        f"fps={float(fps):g},scale=-2:'min({int(height)},ih)'",
        "-c:v",
        "libx264",
        "-preset",
        "ultrafast",
        "-crf",
        "28",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        str(target),
    ]
    finished = _run(arguments, timeout=timeout)
    if finished.returncode != 0 or not target.exists() or target.stat().st_size == 0:
        raise MediaError(
            "The clip could not be cut for the camera description", "media_failed"
        )


def grab_frames(
    source: Path,
    folder: Path,
    times: list[float],
    *,
    height: int,
    timeout: int = DESCRIPTION_TIMEOUT,
    up: bool = False,
) -> list[Path]:
    """One JPEG per time from the Playback copy, scaled to `height` and never up
    unless `up` (v1.101.1: the stamp's digits on a 480-line video are read
    wrong at their own size and right scaled to 720).

    For a question about a moment: a few frames at the camera's own detail,
    where the small clip would lose a thing on a seat. The files are the
    caller's to delete; they are content and never kept.
    """
    written = []
    for number, at in enumerate(times, start=1):
        target = folder / f"frame-{number}.jpg"
        arguments = [
            "ffmpeg",
            "-nostdin",
            "-y",
            "-v",
            "error",
            "-ss",
            f"{max(0.0, at):.3f}",
            "-i",
            str(source),
            "-frames:v",
            "1",
            "-vf",
            f"scale=-2:{int(height)}" if up else f"scale=-2:'min({int(height)},ih)'",
            "-q:v",
            "3",
            str(target),
        ]
        finished = _run(arguments, timeout=timeout)
        if (
            finished.returncode != 0
            or not target.exists()
            or target.stat().st_size == 0
        ):
            raise MediaError(
                "A frame could not be taken for the camera question", "media_failed"
            )
        written.append(target)
    return written


CAPTION_STYLE = (
    "FontName=DejaVu Sans,Fontsize=22,PrimaryColour=&H00FFFFFF,"
    "OutlineColour=&H80000000,BorderStyle=1,Outline=2,Shadow=0,"
    "Alignment=2,MarginV=28"
)


def cut_clip(
    source: Path,
    target: Path,
    start: float,
    end: float,
    captions: Path | None = None,
    timeout: int = 600,
) -> None:
    """A span of the Playback copy as its own file, cut frame-accurately.

    The seek is given before the input, and the length after it. Since the
    picture is re-encoded, ffmpeg decodes from the keyframe before the point
    and drops every frame up to it, so the cut is exact: a Clip that starts
    half a second late is no use to somebody playing it at a hearing. It also
    makes the frames' clock start at zero, which is what the burned captions
    are timed from. A seek after the input keeps the source's clock, and the
    captions, timed from zero, then fall before the clip and never draw;
    that was the first version of this, and a Clip with "captions" that
    showed none. The picture is re-encoded because captions burned in cannot
    be copied through.
    """
    target.parent.mkdir(parents=True, exist_ok=True)
    video = target.suffix == ".mp4"
    begin = max(0.0, start)
    length = max(0.0, end - begin)

    arguments = [
        "ffmpeg",
        "-nostdin",
        "-y",
        "-v",
        "error",
        "-ss",
        f"{begin:.3f}",
        "-i",
        str(source),
        "-t",
        f"{length:.3f}",
    ]

    if video:
        if captions is not None:
            # The caption file's times start at zero, as the frames' clock
            # does after the seek above, so they line up.
            escaped = str(captions).replace("\\", "/").replace(":", r"\:")
            arguments += ["-vf", f"subtitles='{escaped}':force_style='{CAPTION_STYLE}'"]
        arguments += [
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "23",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            PLAYBACK_BITRATE_STEREO,
            "-movflags",
            "+faststart",
        ]
    else:
        arguments += ["-vn", "-c:a", "libmp3lame", "-q:a", "2"]

    arguments.append(str(target))
    finished = _run(arguments, timeout=timeout)
    if finished.returncode != 0 or not target.exists():
        raise MediaError(
            "This clip could not be made from the recording", "clip_render_failed"
        )


# The clip across cameras (Phase 7 chapter 1) -----------------------------------------
#
# One file from several Playback copies: each camera cut from its own moment
# on its own clock, scaled into its tile, the tiles stacked into one picture
# 1280 wide, the Incident clock and each camera's id drawn on, the sound from
# one camera. The design and the reasons for each filter are in
# docs/research/incident-clip.md.

# The typeface the captions use by name, given here by path so that a missing
# font is a loud ffmpeg error and never a quiet substitute. The app image
# installs fonts-dejavu-core and checks the file at build.
CAPTION_FONT_FILE = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
WALL_WIDTH = 1280
WALL_FPS = 30
FOCUS = "focus"
GRID = "grid"
# Focus holds the large tile and up to four small ones under it; Grid up to
# nine. The chapter fixes both.
FOCUS_MOST = 5
WALL_MOST = 9
# A camera id is cut to what fits its tile: drawtext neither wraps nor
# shrinks, and DejaVu Sans is about nine pixels a character at 16 px.
ID_LABEL_MOST = 40
ID_LABEL_SMALL = 30


@dataclass(frozen=True)
class Tile:
    """One camera in an Incident clip's picture."""

    source: Path  # the camera's Playback copy
    # The camera's own second at the clip's first frame; negative when the
    # camera starts inside the span.
    offset: float
    label: str  # the camera id for the tile's bottom left

    @property
    def seek(self) -> float:
        return max(0.0, self.offset)

    @property
    def lead(self) -> float:
        """Seconds of black before the camera's first frame."""
        return max(0.0, -self.offset)


def tile_boxes(
    layout: str, count: int
) -> tuple[list[tuple[int, int, int, int]], tuple[int, int]]:
    """Each tile's (x, y, w, h) in tile order, and the picture's (w, h).

    Focus: the first tile at 1280 by 720 with up to four 320 by 180 tiles
    centred on the row under it. Grid: two across at 640 by 360 for up to
    four, three across at 426 by 240 for up to nine, the last row short when
    the count is odd. Every size is even, as yuv420p needs; the three
    columns sit at 0, 428 and 854 so the picture stays 1280 wide and every
    tile starts on an even pixel.
    """
    if count < 1 or count > WALL_MOST:
        raise ValueError("Up to nine cameras in one clip.")
    if layout == FOCUS:
        if count > FOCUS_MOST:
            raise ValueError("Focus holds up to five cameras.")
        boxes = [(0, 0, WALL_WIDTH, 720)]
        if count == 1:
            return boxes, (WALL_WIDTH, 720)
        left = (WALL_WIDTH - 320 * (count - 1)) // 2
        for index in range(count - 1):
            boxes.append((left + 320 * index, 720, 320, 180))
        return boxes, (WALL_WIDTH, 900)
    if layout != GRID:
        raise ValueError("Focus or Grid.")
    if count == 1:
        return [(0, 0, WALL_WIDTH, 720)], (WALL_WIDTH, 720)
    if count <= 4:
        across, width, height, columns = 2, 640, 360, (0, 640)
    else:
        # Even columns, because a tile at an odd x would have its colour
        # planes copied half a chroma sample (one luma pixel) off its luma.
        across, width, height, columns = 3, 426, 240, (0, 428, 854)
    rows = -(-count // across)
    boxes = [
        (columns[index % across], (index // across) * height, width, height)
        for index in range(count)
    ]
    return boxes, (WALL_WIDTH, rows * height)


def clock_text(delta: int) -> str:
    """The clock drawtext's text: the frame's second plus `delta`, as hh:mm:ss.

    The string passes three of ffmpeg's parsers. The graph parser copies what
    is inside single quotes literally; the option parser then turns each
    backslash-colon into a colon; drawtext's own expander splits the
    function's arguments on the colons that are left. %T is strftime's own
    spelling of %H:%M:%S, so no colon inside the format needs a third layer
    of escaping. gmtime rather than localtime, because `delta` is already the
    second of the day on the Incident clock and the container's time zone
    must not be applied; and rather than hms, because gmtime wraps at
    midnight as the page's clock does.
    """
    return r"%{pts\:gmtime\:" + str(int(delta)) + r"\:%T}"


def filter_path(path: Path | str) -> str:
    """A file name inside a filter: slashes, the colon escaped, in quotes."""
    escaped = str(path).replace("\\", "/").replace(":", r"\:")
    return f"'{escaped}'"


def id_label(label: str, width: int) -> str:
    """The camera id as the tile draws it: one line, cut to what fits."""
    flat = " ".join(str(label or "").split())
    return flat[: ID_LABEL_MOST if width >= 640 else ID_LABEL_SMALL]


def _text_style(size: int) -> str:
    """The captions' look: white with a half-transparent black outline."""
    return (
        f"fontfile={filter_path(CAPTION_FONT_FILE)}:fontsize={size}:"
        "fontcolor=white:borderw=2:bordercolor=black@0.5"
    )


def wall_filter(
    tiles: list[Tile],
    layout: str,
    length: float,
    *,
    sound: int,
    clock: int | None,
    id_files: list[Path] | None,
) -> str:
    """The whole -filter_complex string, one chain per tile and the stack.

    Per tile, in order: setpts pins the first frame to zero whatever fraction
    of a frame the seek landed on; fps gives every tile one frame rate before
    they are stacked (xstack would otherwise emit at the combined rate of a
    25 and a 30 fps camera and the clock would tick unevenly), and tells
    tpad how many frames a second of black is; scale fits the picture by its
    display aspect (a 4:3 or a portrait phone gets black bars, an anamorphic
    source is not squashed); pad centres it in the tile; setsar squares the
    pixels; tpad IS the black tile, before a camera that starts inside the
    span and after one that ends inside it, bounded so no stream is ever
    infinite; format makes every stacked input the same; drawtext, after
    tpad so the id is on the black frames too, reads the id from a file with
    no expansion, so a colon, a quote or a percent sign in a title is drawn
    as it is. With one tile there is no stack. The sound is the one camera's,
    silence put where it was not yet running and after it ends.
    """
    boxes, _ = tile_boxes(layout, len(tiles))
    chains = []
    for index, (tile, box) in enumerate(zip(tiles, boxes, strict=True)):
        _, _, width, height = box
        chain = (
            f"[{index}:v]setpts=PTS-STARTPTS,fps={WALL_FPS},"
            f"scale=w='trunc(min({width},{height}*dar)/2)*2'"
            f":h='trunc(min({height},{width}/dar)/2)*2',"
            f"pad={width}:{height}:-1:-1:color=black,setsar=1,"
            f"tpad=start_duration={tile.lead:.3f}:stop_duration={length:.3f}"
            ":color=black,format=yuv420p"
        )
        if id_files is not None:
            chain += (
                f",drawtext={_text_style(22 if height >= 360 else 16)}"
                f":textfile={filter_path(id_files[index])}:expansion=none"
                ":x=8:y=h-th-8"
            )
        chains.append(chain)
    if len(tiles) > 1:
        positions = "|".join(f"{x}_{y}" for x, y, _, _ in boxes)
        chains = [chain + f"[t{index}]" for index, chain in enumerate(chains)]
        picture = (
            "".join(f"[t{index}]" for index in range(len(tiles)))
            + f"xstack=inputs={len(tiles)}:layout={positions}:fill=black"
        )
    else:
        picture = chains.pop()
    if clock is not None:
        picture += (
            f",drawtext={_text_style(28)}:x=w-tw-16:y=16:text='{clock_text(clock)}'"
        )
    chains.append(picture + "[v]")
    heard = tiles[sound]
    if heard.lead > 0:
        # adelay writes the lead as silence (ffmpeg 7.1 emits the common
        # delay as silent frames before the first input frame); the resample
        # with a first pts of zero then pins the track's start to zero
        # whatever the copy's own start time, as every playback copy gets.
        audio = (
            f"[{sound}:a]adelay=delays={round(heard.lead * 1000)}:all=1,"
            f"{KEEP_THE_CLOCK},apad=whole_dur={length:.3f}[a]"
        )
    else:
        audio = f"[{sound}:a]apad=whole_dur={length:.3f}[a]"
    chains.append(audio)
    return ";".join(chains)


def wall_arguments(
    tiles: list[Tile],
    target: Path,
    length: float,
    *,
    layout: str,
    sound: int,
    clock: int | None,
    id_files: list[Path] | None,
) -> list[str]:
    """The ffmpeg command for one Incident clip, from "ffmpeg" to the target.

    Each input carries its own seek and length, written before it, so each
    camera is cut frame-accurately from its own moment (cut_clip's rule) and
    nothing past the span is decoded. The thread cap goes before every input
    and before the encoder, because the one _run() prepends reaches the
    first input alone.
    """
    threads = str(threads_per_job())
    arguments = ["ffmpeg", "-nostdin", "-y", "-v", "error"]
    for tile in tiles:
        arguments += [
            "-threads",
            threads,
            "-ss",
            f"{tile.seek:.3f}",
            "-t",
            f"{max(0.0, length - tile.lead):.3f}",
            "-i",
            str(tile.source),
        ]
    arguments += [
        "-filter_complex_threads",
        threads,
        "-filter_complex",
        wall_filter(tiles, layout, length, sound=sound, clock=clock, id_files=id_files),
        "-map",
        "[v]",
        "-map",
        "[a]",
        "-t",
        f"{length:.3f}",
        "-threads",
        threads,
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "23",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-b:a",
        PLAYBACK_BITRATE_STEREO,
        "-movflags",
        "+faststart",
        str(target),
    ]
    return arguments


def cut_wall(
    tiles: list[Tile],
    target: Path,
    length: float,
    *,
    layout: str,
    sound: int,
    clock: int | None,
    labels: bool = True,
    timeout: int = 600,
) -> None:
    """Several Playback copies as one file: cut_clip's sibling for an Incident.

    The camera ids are written to files in a folder of their own, which goes
    however this ends, so that no id ever passes through the filter string.
    A partial file is removed on failure so it never counts against a quota.
    """
    import tempfile

    if not tiles:
        raise MediaError("This clip has no cameras", "clip_render_failed")
    target.parent.mkdir(parents=True, exist_ok=True)
    boxes, _ = tile_boxes(layout, len(tiles))
    with tempfile.TemporaryDirectory(prefix="wall-") as folder:
        id_files = None
        if labels:
            id_files = []
            for index, (tile, box) in enumerate(zip(tiles, boxes, strict=True)):
                path = Path(folder) / f"tile-{index}.txt"
                path.write_text(id_label(tile.label, box[2]), encoding="utf-8")
                id_files.append(path)
        arguments = wall_arguments(
            tiles,
            target,
            length,
            layout=layout,
            sound=sound,
            clock=clock,
            id_files=id_files,
        )
        try:
            finished = _run(arguments, timeout=timeout)
        except BaseException:
            target.unlink(missing_ok=True)
            raise
    if finished.returncode != 0 or not target.exists() or not target.stat().st_size:
        # With -v error the output is short and names codecs, filters and a
        # missing font, never a word of content.
        log.warning(
            "the wall of %d cameras could not be cut: %s",
            len(tiles),
            (finished.stderr or "")[-2000:],
        )
        target.unlink(missing_ok=True)
        raise MediaError(
            "This clip could not be made from the cameras", "clip_render_failed"
        )


# The Compilation (Phase 13 chapter 11) -----------------------------------------
#
# Several Clips' own files as one. Each Clip is fitted into one picture size
# and encoded once to a part, each card is a part, and the parts are joined
# without encoding again. One ffmpeg per part keeps the memory of a join of
# sixty Clips at the memory of one, and a part that fails names itself. The
# design and the reasons are in docs/research/compilation.md.

JOIN_WIDTH = 1280
JOIN_HEIGHT = 720
JOIN_FPS = 30
JOIN_RATE = 48000
JOIN_FAILED = "compilation_render_failed"
# One sound shape for every part, so the join copies it: resampled with a
# first pts of zero, two channels, and padded so a part's sound is never
# shorter than its picture (the -t on the part ends both).
JOIN_SOUND = f"aresample={JOIN_RATE}:first_pts=0,aformat=channel_layouts=stereo,apad"
# A line of a card is cut to what fits 1280 at its size; drawtext neither
# wraps nor shrinks.
CARD_LINE_MOST = 46
CORNER_MOST = 80


@dataclass(frozen=True)
class CardLine:
    """One line of words on a card: the file it is read from, its size, and
    whether it is drawn dimmer than the title."""

    file: Path
    size: int
    dim: bool = False


def _part_encoding() -> list[str]:
    """Every part the same, so the join can copy: the Clip's own encoder
    settings, one frame rate, one sound rate, in a transport stream, the
    container that joins end to end without a gap in the sound."""
    return [
        "-r",
        str(JOIN_FPS),
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "23",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-b:a",
        PLAYBACK_BITRATE_STEREO,
        "-ar",
        str(JOIN_RATE),
        "-ac",
        "2",
        "-f",
        "mpegts",
    ]


def corner_text(name: str, second: int | None) -> str:
    """What the corner line's file holds: where the Clip is from and, when
    `second` is given, the running time from it as hh:mm:ss.

    The file is read by drawtext with its expansion on, for the running
    time, so the name is made safe for that one parser: a backslash and a
    percent sign are escaped, and nothing else in a title means anything to
    it. The name never passes through the filter string.
    """
    flat = " ".join(str(name or "").split())[:CORNER_MOST]
    safe = flat.replace("\\", "\\\\").replace("%", "\\%")
    if second is None:
        return safe
    return f"{safe}  %{{pts:gmtime:{int(second)}:%T}}"


def card_filter(lines: list[CardLine]) -> str:
    """A card's words, each line centred, the block centred on the frame."""
    heights = [round(line.size * 1.5) for line in lines]
    top = (JOIN_HEIGHT - sum(heights)) // 2
    drawn = ["format=yuv420p"]
    for line, height in zip(lines, heights, strict=True):
        colour = "white@0.75" if line.dim else "white"
        drawn.append(
            f"drawtext=fontfile={filter_path(CAPTION_FONT_FILE)}"
            f":fontsize={line.size}:fontcolor={colour}"
            f":textfile={filter_path(line.file)}:expansion=none"
            f":x=(w-tw)/2:y={top}"
        )
        top += height
    return ",".join(drawn)


def _captions_filter(captions: Path) -> str:
    return f"subtitles={filter_path(captions)}:force_style='{CAPTION_STYLE}'"


def card_arguments(
    target: Path,
    lines: list[CardLine],
    seconds: float,
    *,
    sound: Path | None = None,
    captions: Path | None = None,
) -> list[str]:
    """A card as a part: black, its words, silence under it; or, for a Clip
    of sound alone, the Clip's sound under it for the Clip's length."""
    arguments = [
        "ffmpeg",
        "-nostdin",
        "-y",
        "-v",
        "error",
        "-f",
        "lavfi",
        "-i",
        f"color=c=black:s={JOIN_WIDTH}x{JOIN_HEIGHT}:r={JOIN_FPS}:d={seconds:.3f}",
    ]
    if sound is None:
        arguments += ["-f", "lavfi", "-i", f"anullsrc=r={JOIN_RATE}:cl=stereo"]
    else:
        arguments += ["-i", str(sound)]
    picture = card_filter(lines)
    if captions is not None:
        picture += "," + _captions_filter(captions)
    arguments += ["-t", f"{seconds:.3f}", "-vf", picture]
    if sound is not None:
        arguments += ["-af", JOIN_SOUND]
    return arguments + _part_encoding() + [str(target)]


def fitted_arguments(
    source: Path,
    target: Path,
    seconds: float,
    *,
    has_sound: bool = True,
    corner: Path | None = None,
    captions: Path | None = None,
) -> list[str]:
    """A Clip's own file as a part: fitted inside the picture by its display
    aspect with black bars (the wall's own scale and pad), thirty frames a
    second, the captions and then the corner line drawn on. The corner line
    is top left, where neither an Incident clip's camera ids nor the
    captions are. A Clip with no sound gets silence."""
    arguments = ["ffmpeg", "-nostdin", "-y", "-v", "error", "-i", str(source)]
    if not has_sound:
        arguments += ["-f", "lavfi", "-i", f"anullsrc=r={JOIN_RATE}:cl=stereo"]
    picture = (
        f"setpts=PTS-STARTPTS,fps={JOIN_FPS},"
        f"scale=w='trunc(min({JOIN_WIDTH},{JOIN_HEIGHT}*dar)/2)*2'"
        f":h='trunc(min({JOIN_HEIGHT},{JOIN_WIDTH}/dar)/2)*2',"
        f"pad={JOIN_WIDTH}:{JOIN_HEIGHT}:-1:-1:color=black,setsar=1,format=yuv420p"
    )
    if captions is not None:
        picture += "," + _captions_filter(captions)
    if corner is not None:
        picture += (
            f",drawtext={_text_style(20)}:textfile={filter_path(corner)}:x=12:y=10"
        )
    arguments += ["-t", f"{seconds:.3f}", "-vf", picture]
    if has_sound:
        arguments += ["-af", JOIN_SOUND]
    else:
        arguments += ["-map", "0:v:0", "-map", "1:a:0"]
    return arguments + _part_encoding() + [str(target)]


def join_arguments(listing: Path, target: Path) -> list[str]:
    """The parts end to end, copied, as one mp4 that starts playing at once."""
    return [
        "ffmpeg",
        "-nostdin",
        "-y",
        "-v",
        "error",
        "-f",
        "concat",
        "-safe",
        "0",
        "-i",
        str(listing),
        "-c",
        "copy",
        "-bsf:a",
        "aac_adtstoasc",
        "-movflags",
        "+faststart",
        str(target),
    ]


def join_listing(parts: list[Path]) -> str:
    """The list the join reads: each part by its bare name, beside the list,
    so no folder name passes through the list's own quoting."""
    return "".join(f"file '{part.name}'\n" for part in parts)


def make_part(arguments: list[str], timeout: int) -> None:
    """Run one part's command, and say plainly if it made nothing."""
    target = Path(arguments[-1])
    finished = _run(arguments, timeout=timeout)
    if finished.returncode != 0 or not target.exists() or not target.stat().st_size:
        # With -v error the output names codecs, filters and a missing font,
        # never a word of content.
        log.warning(
            "a part of a compilation could not be made: %s",
            (finished.stderr or "")[-2000:],
        )
        target.unlink(missing_ok=True)
        raise MediaError("This compilation could not be made", JOIN_FAILED)

"""A few seconds of a camera's sound, as a picture (Phase 13 chapter 10).

Sync by hand puts two cameras side by side and draws a few seconds of each
one's sound, one above the other, so a person can slide one until its peaks
sit under the other's. The picture the app keeps for a whole Recording (the
viewer's waveform) is the width of a page and cannot show one second, so
this reads the sound itself: the ASR audio the app already keeps for every
Recording (16 kHz, mono, 16-bit), the file the sound match reads.

Nothing is stored and nothing goes to the engine. A stretch is read on the
request, a hundred levels a second, and thrown away with the answer.

Two things are read:

- `levels`: how loud each hundredth of a second is, 0 to 255, against the
  loudest moment of the stretch, for drawing.
- `sharp`: the moments in a longer stretch where the sound jumps (a door,
  a shout, a radio breaking in): what a person lines two cameras up on.
"""

from __future__ import annotations

import wave
from pathlib import Path

import numpy as np

# A level is a hundredth of a second: two cameras a tenth of a second apart
# are ten levels apart, which shows.
PER_SECOND = 100
# The most a picture covers, and the most a search for sharp sounds reads.
MOST_SECONDS = 30.0
SCAN_SECONDS = 180.0
# A sharp sound stands this many decibels over the half second before it,
# and within this many of the stretch's loudest moment, so a rustle in a
# quiet room is not one. No two are closer than a second, and a stretch
# gives at most a dozen, the strongest.
SHARP_RISE = 12.0
SHARP_NEAR_LOUDEST = 25.0
SHARP_APART = 1.0
SHARP_MOST = 12
_BEFORE = PER_SECOND // 2
# Below this (of 32768) a stretch is taken as silence when the levels are
# scaled, so the hiss of an empty room is not drawn as if it were speech.
_QUIET = 150.0
# The picture is drawn a little compressed, so speech shows beside a slam.
_SHAPE = 0.6


class NoSound(Exception):
    """The Recording's sound cannot be read: no file, or not the kept kind."""


def path_of(recording) -> Path | None:
    """The kept sound of a Recording's first Side, or None when there is none."""
    side = recording.sides.order_by("number").first()
    path = side.asr_path if side is not None else None
    return path if path is not None and path.exists() else None


def _loudness(path: Path, start: float, length: float) -> np.ndarray:
    """How loud each hundredth of a second of [start, start + length) is.

    The stretch may begin before the sound does or run past its end; those
    hundredths are silence, so a picture always has the width it was asked.
    """
    wanted = max(1, round(length * PER_SECOND))
    first = round(start * PER_SECOND)
    out = np.zeros(wanted, dtype=np.float32)
    try:
        with wave.open(str(path), "rb") as sound:
            if sound.getsampwidth() != 2:
                raise NoSound("the sound is not 16-bit")
            channels = sound.getnchannels()
            per = max(1, sound.getframerate() // PER_SECOND)
            there = sound.getnframes() // per
            low, high = max(0, first), min(there, first + wanted)
            if high <= low:
                return out
            sound.setpos(low * per)
            raw = sound.readframes((high - low) * per)
    except (wave.Error, EOFError, OSError) as why:
        raise NoSound("the sound could not be read") from why
    samples = np.frombuffer(raw, dtype=np.int16).astype(np.float32)
    if channels > 1:
        samples = samples[: (len(samples) // channels) * channels]
        samples = samples.reshape(-1, channels).mean(axis=1)
    whole = (len(samples) // per) * per
    if not whole:
        return out
    block = samples[:whole].reshape(-1, per)
    loud = np.sqrt((block * block).mean(axis=1))
    out[low - first : low - first + len(loud)] = loud
    return out


def levels(path: Path, start: float, length: float) -> list[int]:
    """The stretch as levels to draw: 0 to 255, a hundred a second."""
    length = max(1.0, min(MOST_SECONDS, float(length)))
    loud = _loudness(path, float(start), length)
    top = max(float(loud.max()), _QUIET)
    return [int(one) for one in np.round(((loud / top) ** _SHAPE) * 255)]


def sharp(path: Path, start: float, length: float = SCAN_SECONDS) -> list[float]:
    """The sharp sounds of the stretch, as seconds into the sound, in order."""
    length = max(1.0, min(SCAN_SECONDS, float(length)))
    start = float(start)
    loud = _loudness(path, start, length)
    if float(loud.max()) < _QUIET:
        return []
    level = 20.0 * np.log10(loud / 32768.0 + 1e-6)
    # Each hundredth against the mean of the half second before it.
    summed = np.concatenate([[0.0], np.cumsum(level, dtype=np.float64)])
    rise = np.zeros(len(level), dtype=np.float64)
    rise[_BEFORE:] = (
        level[_BEFORE:] - (summed[_BEFORE:-1] - summed[: -_BEFORE - 1]) / _BEFORE
    )
    over = rise >= SHARP_RISE
    # Where the jump begins: the first hundredth over the line, not the
    # loudest one a moment later, since the beginning is what two cameras
    # share. Its strength is the most it rises in the tenth that follows.
    begins = np.flatnonzero(over & ~np.concatenate([[False], over[:-1]]))
    loudest = float(level.max())
    strength = {
        int(at): float(rise[at : at + PER_SECOND // 10].max())
        for at in begins
        if float(level[at : at + PER_SECOND // 10].max())
        >= loudest - SHARP_NEAR_LOUDEST
    }
    apart = round(SHARP_APART * PER_SECOND)
    kept: list[int] = []
    for at in sorted(strength, key=lambda one: -strength[one]):
        if all(abs(at - other) >= apart for other in kept):
            kept.append(at)
        if len(kept) >= SHARP_MOST:
            break
    return [round(start + at / PER_SECOND, 2) for at in sorted(kept)]

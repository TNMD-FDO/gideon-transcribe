"""A line heard on both Sides of a call is shown on the louder Side (Phase 1
chapter 7, "Cohere Transcribe writes uploads", ADR 0035; v1.320.0).

Cohere Transcribe hears the other party's voice where it leaks across a
call's two channels, and writes it on both Sides: on the office's eighteen
such calls 2,307 of its 4,307 lines would have been met twice by a reader
(`docs/research/cohere-as-the-writer-stage-0.md`). So, for a Recording whose
Runs it wrote, before the app's own rule for a stretch on both Sides
(`queue._the_stretch_on_both_sides`):

- a line of three words or more, four fifths of whose words the other Side
  also holds in the same order within two seconds, was **heard on both
  Sides**;
- where the other Side's audio over that line's own span is louder by 3 dB
  or more, the line is marked as the second copy of a stretch on both Sides
  is marked (`Segment.same_as_other_side`): kept in the database, and out
  of the reading, the exports, Search, Summary and Chat. The louder Side's
  line stays under its own Speaker;
- where the two are within 3 dB both lines stay as written.

The figures are fixed and are not settings. They were set from the counts
alone: nobody has judged whether the louder Side is always the speaker's.

How loud each Side is comes from the transcription service, which reports
it with each Run when asked (`side_levels`, service 0.13.0): one figure for
every tenth of a second of the prepared audio, the same audio the model was
sent. The app holds both Sides' results at the moment it stores the
Transcript, so the rule runs here and no audio is read a second time. The
trial measured the span sample by sample; a tenth of a second at each end
is the most the two can differ by.

Nothing here reads or changes a word.
"""

from __future__ import annotations

import bisect
import difflib
import math
import re

RECOGNISER = "cohere-transcribe"

# A line shorter than this is not judged: two people both say "yeah".
LEAST_WORDS = 3
# How much of the line the other Side must hold, in order.
SHARE = 0.8
# How far outside the line's own span the other Side's words may start.
WITHIN_SECONDS = 2.0
# The line goes to the other Side where that Side is louder by this much.
LOUDER_BY_DB = 3.0
SILENCE_DB = -120.0


def spoken(text: str) -> list[str]:
    """The words of a line as the rule compares them: lower case, split at
    anything that is not a letter, a digit or an apostrophe."""
    return re.sub(r"[^\w\s']", " ", (text or "").lower()).split()


def shared_in_order(a: list[str], b: list[str]) -> int:
    """How many words two readings have in common, in the same order."""
    matcher = difflib.SequenceMatcher(None, a, b, autojunk=False)
    return sum(block.size for block in matcher.get_matching_blocks())


def level(levels: dict, start: float, end: float) -> float:
    """How loud one Side is between two moments, in decibels, from the
    figures its Run reported; silence where the span holds no figure."""
    step = float(levels.get("step_seconds") or 0)
    figures = levels.get("db") or []
    if step <= 0 or not figures:
        return SILENCE_DB
    first = max(0, int(math.floor(start / step)))
    last = min(len(figures), int(math.ceil(end / step)))
    if last <= first:
        return SILENCE_DB
    power = sum(10 ** (float(one) / 10) for one in figures[first:last])
    return max(SILENCE_DB, 10 * math.log10(power / (last - first) + 1e-12))


def _usable(result: dict) -> bool:
    used = result.get("settings_used") or {}
    levels = result.get("levels")
    return (
        used.get("recogniser") == RECOGNISER
        and isinstance(levels, dict)
        and bool(levels.get("db"))
    )


def mark(recording, segments: list, results_by_side: dict) -> dict | None:
    """Mark the lines of a call that the other Side heard louder, and say
    how many; None where the rule does not apply (not a call with two
    Sides, a Run another model wrote, or a Run that reported no levels),
    and then nothing is touched.

    `segments` are the Transcript's lines, not yet saved, each with its
    Side; `results_by_side` the service's result for each Side, by Side id.
    """
    if not getattr(recording, "is_two_channel_call", False):
        return None
    if len(results_by_side) != 2:
        return None
    if not all(_usable(result) for result in results_by_side.values()):
        return None

    sides = sorted(results_by_side)
    lines: dict = {side: [] for side in sides}
    for one in segments:
        if one.side_id in lines:
            lines[one.side_id].append(one)
    # Each Side's words in the order they start, a word at a time, so that
    # the words near a line of the other Side are found without a search.
    words: dict = {}
    for side in sides:
        words[side] = sorted(
            (float(word.get("start") or 0.0), token)
            for line in lines[side]
            for word in (line.words or [])
            for token in spoken(str(word.get("word") or ""))
        )

    heard = moved = 0
    for side, other in ((sides[0], sides[1]), (sides[1], sides[0])):
        there = words[other]
        there_at = [at for at, _ in there]
        for line in lines[side]:
            mine = spoken(line.text)
            if len(mine) < LEAST_WORDS:
                continue
            near = [
                token
                for _, token in there[
                    bisect.bisect_left(
                        there_at, line.start - WITHIN_SECONDS
                    ) : bisect.bisect_left(there_at, line.end + WITHIN_SECONDS)
                ]
            ]
            if shared_in_order(mine, near) < SHARE * len(mine):
                continue
            heard += 1
            own = level(results_by_side[side]["levels"], line.start, line.end)
            theirs = level(results_by_side[other]["levels"], line.start, line.end)
            # To a hundredth of a decibel, so that three exactly is three:
            # the service reports tenths, and the sums above are not exact.
            if round(own - theirs, 2) <= -LOUDER_BY_DB:
                line.same_as_other_side = True
                moved += 1
    return {"lines": moved, "heard_on_both": heard, "louder_by_db": LOUDER_BY_DB}


def shown(transcript) -> int:
    """How many lines of this Transcript are shown on the louder Side alone,
    for the pill at its head; 0 on almost every Transcript."""
    told = (getattr(transcript, "provenance", None) or {}).get("louder_side")
    if not isinstance(told, dict):
        return 0
    try:
        return max(0, int(told.get("lines") or 0))
    except (TypeError, ValueError):
        return 0

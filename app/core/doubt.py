"""Doubtful words (Phase 1 chapter 7, v1.279.0): what the pages and the
exports say of a Transcript whose audio the recogniser could not follow.

Over music or steady noise Qwen3-ASR writes a run of words again and again
with nothing between, and writes words the aligner finds no place for in
the sound. The transcription service catches both (its `recognising.catch`,
service 0.10.0), and only on a Run that is badly hit: over a quarter of its
words, and at least a hundred words, are a Repeat's second and later
writings. On every other Run the
service changes nothing and nothing here shows: no mark, no notice, no row.

The service does the catching; this module only reads what it left. On a
marked line that is `Segment.doubt`:

    {"repeated": 9, "piece": 12}       a Repeat, written 9 times, kept once
    {"unclear": true, "piece": 12}     a line of a piece that is Unclear audio

and both keys on a Repeat inside Unclear audio. `piece` is the number of the
piece of audio the line came from, which is what lets the page put one mark
at the head of each unclear piece and a dotted rule down the rest of it.
The counts are the Run's own, in its `settings_used`.

No word of a marked line is changed here, and a mark is never taken as a
reason to leave a line out of a search, a Summary or a Chat: the Repeats are
gone from the Transcript before any of them reads it, and what is left is
left for a person to listen to.
"""

from __future__ import annotations

# The words on a line's mark. The reason comes first and what it means for
# the reader second (the maintainer's ask of 2026-12-15); never "music",
# which the app cannot know.
UNCLEAR_WORDS = "audio not clear, words uncertain"
REPEAT_WORDS = "repeated {times} times, shown once"
# The shorter mark an export prints on every line of an unclear piece, where
# there is no dotted rule to run down them.
UNCLEAR_MARK = "(audio not clear)"

NOTICE = (
    "The audio was not clear for much of this recording, and the recogniser "
    "repeated itself. {counted} Listen before relying on a marked line."
)
UNCLEAR_LEGEND = (
    "Lines marked (audio not clear) are in a stretch where the recogniser "
    "could not place most of the words in the sound; the words are uncertain."
)
REPEAT_LEGEND = (
    "A line marked (repeated N times, shown once) was written by the "
    "recogniser N times in a row and is printed once."
)


def of_result(segment: dict) -> dict | None:
    """The mark the service put on one of its segments, as the line keeps
    it, or None: on almost every line of almost every Transcript, None."""
    told = segment.get("doubt")
    if not isinstance(told, dict):
        return None
    kept: dict = {}
    try:
        times = int(told.get("repeated") or 0)
    except (TypeError, ValueError):
        times = 0
    if times >= 2:
        kept["repeated"] = times
    if told.get("unclear") is True:
        kept["unclear"] = True
    if not kept:
        return None
    try:
        kept["piece"] = int(told.get("piece") or 0)
    except (TypeError, ValueError):
        kept["piece"] = 0
    return kept


def counts(transcript) -> dict | None:
    """What the catch did to this Transcript, summed over the Runs it acted
    on, or None when it acted on none: the Repeats shown once, the words
    left out with them, and the pieces marked Unclear audio."""
    repeats = left_out = unclear = 0
    acted = False
    provenance = getattr(transcript, "provenance", None) or {}
    for run in provenance.values():
        if not isinstance(run, dict):
            continue
        used = run.get("settings_used") or {}
        if used.get("repeats_caught") is not True:
            continue
        acted = True
        repeats += _whole(used.get("repeats_shown_once"))
        left_out += _whole(used.get("words_left_out"))
        unclear += _whole(used.get("pieces_unclear"))
    if not acted:
        return None
    return {"repeats": repeats, "left_out": left_out, "unclear": unclear}


def _whole(value) -> int:
    try:
        return max(0, int(value or 0))
    except (TypeError, ValueError):
        return 0


def _counted(found: dict) -> str:
    said = []
    if found["repeats"]:
        one = found["repeats"] == 1
        said.append(
            f"{found['repeats']:,} repeat{'' if one else 's'} "
            f"{'is' if one else 'are'} shown once"
        )
    if found["unclear"]:
        one = found["unclear"] == 1
        said.append(
            f"{found['unclear']:,} stretch{'' if one else 'es'} "
            f"{'is' if one else 'are'} marked"
        )
    if not said:
        return ""
    joined = " and ".join(said)
    return joined[0].upper() + joined[1:] + "."


def notice(transcript) -> str:
    """The notice over a badly hit Transcript, on the page and in an
    export's notices; "" on every other Transcript."""
    found = counts(transcript) if transcript is not None else None
    if found is None:
        return ""
    return " ".join(NOTICE.format(counted=_counted(found)).split())


def details(transcript) -> str:
    """The Doubtful words row of Details and of the Processing record; ""
    where the catch did not act, and a row with nothing to say is not
    printed."""
    found = counts(transcript) if transcript is not None else None
    if found is None:
        return ""
    one = found["repeats"] == 1
    words = found["left_out"]
    said = (
        f"{found['repeats']:,} repeat{'' if one else 's'} shown once "
        f"({words:,} word{'' if words == 1 else 's'} left out)"
    )
    one = found["unclear"] == 1
    return (
        f"{said}; {found['unclear']:,} stretch{'' if one else 'es'} "
        "marked audio not clear"
    )


def marks(segments) -> dict:
    """The marks of the lines given, in the order given, by line id: how
    many times a Repeat was written, whether the line is Unclear audio, and
    whether it is the first line of its unclear piece, which is where the
    page puts the words."""
    out: dict = {}
    seen: set = set()
    for segment in segments:
        doubt = getattr(segment, "doubt", None)
        if not doubt:
            continue
        one = {
            "repeated": _whole(doubt.get("repeated")),
            "unclear": bool(doubt.get("unclear")),
            "head": False,
        }
        if one["unclear"]:
            piece = (segment.side_id, doubt.get("piece"))
            if piece not in seen:
                seen.add(piece)
                one["head"] = True
        out[segment.pk] = one
    return out


def export_marks(segment) -> tuple[str, str]:
    """The marks an export prints on one line: before the speaker's name,
    and after the words. Two empty strings on almost every line."""
    doubt = getattr(segment, "doubt", None) or {}
    before = UNCLEAR_MARK + " " if doubt.get("unclear") else ""
    times = _whole(doubt.get("repeated"))
    after = f" ({REPEAT_WORDS.format(times=times)})" if times >= 2 else ""
    return before, after


def export_legends(transcript, segments) -> list[str]:
    """The sentences an export adds to its notices on a badly hit
    Transcript: the notice, then a legend for each mark its lines carry."""
    told = notice(transcript)
    if not told:
        return []
    out = [told]
    carried = [getattr(one, "doubt", None) or {} for one in segments]
    if any(one.get("unclear") for one in carried):
        out.append(UNCLEAR_LEGEND)
    if any(_whole(one.get("repeated")) >= 2 for one in carried):
        out.append(REPEAT_LEGEND)
    return out

"""Doubtful words (Phase 1 chapter 7, v1.279.0; the banner from v1.299.0):
what the pages and the exports say of a Transcript whose audio the
recogniser could not follow.

Two things make a Recording's audio not clear, and either puts one banner
at the head of its Transcript:

- A Run of it was **badly hit**. Over music or steady noise Qwen3-ASR
  writes a run of words again and again with nothing between. The
  transcription service catches that (its `recognising.catch`, service
  0.10.0) on a Run where over a quarter of the words, and at least a
  hundred words, are a Repeat's second and later writings: it keeps each
  Repeat once and says so in the Run's `settings_used`.
- **Half or more of its words found no place in the sound**, on a Recording
  of at least a hundred words (v1.299.0). Every Qwen3-ASR Run records how
  many of its words the aligner gave no length (`words_unlengthed`); the
  app sets their sum against the words the Transcript's lines hold. This is
  the app's own rule, on figures already recorded, so the service does not
  change and a Transcript made before the rule is judged like any other.

From v1.319.0 a Repeat in one stretch does too. A long Recording with one
stuck stretch is far under the quarter, so the service (0.12.0) also keeps
once, on any Run, a Repeat written ten times or more in a piece written at
six words a second or faster, which nobody speaks, and says how many in
`repeats_faster_than_speech` (the pace is the piece's own from service
0.12.1; 0.12.0 took it from the aligner's times and acted on nothing).
Such a Run is not badly hit and nothing else of it is touched; the banner
carries the same sentence about the places.

From v1.303.0 a third thing puts the same banner there, with the same
words: a **Second reading** recovered a place. With the Panel's switch on,
the service reads again, in shorter cuts, each piece that holds plenty of
sound and few words, and keeps the new words where Whisper hears half of
them too (its `recognising.second_reading`, service 0.11.0). A Run says how
many pieces were recovered and how many words that added. A place the
first reading missed is a sign the audio there was not clear, so the reader
is told as for the other two; no line is marked, and the banner gains no
sentence (the maintainer, 2026-12-18: "I only want the banner at the top,
which signifies to users the audio isn't clear enough").

From v1.320.0 a Run **Cohere Transcribe** wrote is judged by one ground of
its own, which takes the place of the first two (neither can happen under
it: the service's catch does not run on such a Run, and the model times
every word itself). The model gives each word-part it writes a likelihood,
and a piece's Sureness is the mean of their logarithms; a piece under -0.3
is one the model was unsure of, and the Run says how many of its words sit
in such pieces (`words_unsure`, of `words_written`; service 0.13.0). The
audio is not clear when **a twentieth or more of the words sit in such
pieces, on at least a hundred words**, summed over the Runs. Both figures
are fixed; they were set from the counts alone
(`docs/research/cohere-as-the-writer-stage-0.md`), and nobody has judged
whether the Recordings they mark are the right ones. The banner's words do
not change, no line is marked, and the sentence about Repeats is never
added, since none are shown once. A Run Qwen3-ASR wrote is judged exactly
as before.

On every other Recording nothing here shows: no banner, no mark, no row.

The only mark a line carries is a Repeat's, `Segment.doubt`:

    {"repeated": 9, "piece": 12}       a Repeat, written 9 times, kept once

The service also marks the lines of an unclear piece on a badly hit Run
(`"unclear": true`); the app keeps that on the line and, from v1.299.0,
draws nothing from it. The banner speaks for the whole Transcript (the
maintainer's shape: "I don't want to necessarily tag each line with the
issue, but I want a clear banner that stays on top of the transcript
window").

No word of a line is changed here, and neither the banner nor a mark is
ever taken as a reason to leave a line out of a search, a Summary or a
Chat: the Repeats are gone from the Transcript before any of them reads it,
and what is left is left for a person to listen to.
"""

from __future__ import annotations

# The line for a Recording that is hard to hear without repeating itself:
# half its words unplaced, on at least a hundred words. Fixed figures and
# not settings; the counts they were drawn from are in
# `docs/research/doubtful-words.md`, and the tables there are made again
# before either moves.
NOT_CLEAR_SHARE = 0.5
NOT_CLEAR_LEAST_WORDS = 100
# The line for a Run Cohere Transcribe wrote (v1.320.0): a twentieth of its
# words in pieces the model was unsure of, on the same hundred words.
UNSURE_SHARE = 0.05
COHERE_TRANSCRIBE = "cohere-transcribe"

# The banner. Its first two words are the bold ones on the page; the app
# never says "music", which it cannot know.
BANNER_HEAD = "Audio not clear."
BANNER_WORDS = "Words in this transcript may be wrong or missing."
BANNER_REPEATS = "The recogniser also repeated itself in {places}; {each} shown once."
BANNER_LISTEN = (
    "Listen to the recording before relying on any line. If a clearer copy "
    "of the recording exists, upload that one."
)

# The words on a Repeat's line.
REPEAT_WORDS = "repeated {times} times, shown once"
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


def _whole(value) -> int:
    try:
        return max(0, int(value or 0))
    except (TypeError, ValueError):
        return 0


def _runs(transcript) -> list[dict]:
    """What each Run of the Transcript says it used, as the Provenance
    keeps it."""
    provenance = getattr(transcript, "provenance", None) or {}
    return [
        run.get("settings_used") or {}
        for run in provenance.values()
        if isinstance(run, dict)
    ]


def _words_written(transcript) -> int:
    """How many words the Transcript's lines hold, counted in the database
    from each line's own word list. A Correction leaves that list as it
    was and a split shares it between the two halves, so the count does not
    move as people work on the Transcript."""
    lines = getattr(transcript, "segments", None)
    if lines is None:
        return 0
    from django.db.models import CharField, F, Func, IntegerField, Sum

    kind = Func(F("words"), function="jsonb_typeof", output_field=CharField())
    length = Func(
        F("words"), function="jsonb_array_length", output_field=IntegerField()
    )
    counted = lines.annotate(words_kind=kind).filter(words_kind="array")
    return _whole(counted.aggregate(written=Sum(length))["written"])


def counts(transcript) -> dict | None:
    """What makes this Transcript's audio not clear, or None when nothing
    does: the Repeats shown once and the words left out with them, summed
    over the Runs the catch acted on (a badly hit Run, or one with a Repeat
    written faster than speech); and the words that found no place in
    the sound beside the words the lines hold (both 0 where the lines could
    not be counted). For the Runs Cohere Transcribe wrote, the words in
    pieces the model was unsure of and the words they were counted over
    (`unsure`, `unsure_of`), there only where that ground holds."""
    if transcript is None:
        return None
    repeats = left_out = unplaced = unsure = unsure_of = 0
    caught = False
    for used in _runs(transcript):
        if used.get("recogniser") == COHERE_TRANSCRIBE:
            # Its own ground, from the Run's own figures: no catch ran on
            # it and no word of it is without a length.
            unsure += _whole(used.get("words_unsure"))
            unsure_of += _whole(used.get("words_written"))
            continue
        unplaced += _whole(used.get("words_unlengthed"))
        # A Run acted on: badly hit as a whole, or (service 0.12.0) holding
        # a Repeat written faster than speech. A Run that says neither has
        # nothing shown once, whatever else it carries.
        if used.get("repeats_caught") is True or _whole(
            used.get("repeats_faster_than_speech")
        ):
            caught = True
            repeats += _whole(used.get("repeats_shown_once"))
            left_out += _whole(used.get("words_left_out"))
    # The lines are counted only where the answer could matter: half of a
    # hundred words is fifty, so under fifty unplaced words nothing is
    # asked of the database unless the catch acted.
    words = 0
    if caught or unplaced * 2 >= NOT_CLEAR_LEAST_WORDS:
        words = _words_written(transcript)
    hard_to_hear = (
        words >= NOT_CLEAR_LEAST_WORDS and unplaced / words >= NOT_CLEAR_SHARE
    )
    not_sure = unsure_of >= NOT_CLEAR_LEAST_WORDS and unsure / unsure_of >= UNSURE_SHARE
    if not caught and not hard_to_hear and not not_sure:
        return None
    found = {
        "repeats": repeats,
        "left_out": left_out,
        "unplaced": min(unplaced, words),
        "words": words,
    }
    if not_sure:
        found["unsure"] = min(unsure, unsure_of)
        found["unsure_of"] = unsure_of
    return found


def recovered(transcript) -> dict | None:
    """What a Second reading recovered in this Transcript, summed over its
    Runs, or None where none recovered anything: the places (pieces of
    about 45 seconds) whose words were taken from the second reading, and
    how many words that added."""
    if transcript is None:
        return None
    places = words = 0
    for used in _runs(transcript):
        found = _whole(used.get("pieces_recovered"))
        if found:
            places += found
            words += _whole(used.get("words_recovered"))
    if not places:
        return None
    return {"places": places, "words": words}


def _repeats_said(repeats: int) -> str:
    if not repeats:
        return ""
    one = repeats == 1
    return BANNER_REPEATS.format(
        places=f"{repeats:,} place{'' if one else 's'}",
        each="it is" if one else "each is",
    )


def banner(transcript) -> dict | None:
    """The banner at the head of a Transcript whose audio is not clear, as
    the page draws it (the head in bold, then the rest); None on every
    other Transcript."""
    found = counts(transcript)
    if found is None and recovered(transcript) is None:
        return None
    repeats = found["repeats"] if found is not None else 0
    rest = [BANNER_WORDS, _repeats_said(repeats), BANNER_LISTEN]
    return {"head": BANNER_HEAD, "rest": " ".join(one for one in rest if one)}


def notice(transcript) -> str:
    """The banner's sentences as one line, for an export's notices; "" on
    every other Transcript."""
    told = banner(transcript)
    if told is None:
        return ""
    return f"{told['head']} {told['rest']}"


def details(transcript) -> str:
    """The Doubtful words row of Details and of the Processing record; ""
    where the audio is not said to be unclear, and a row with nothing to
    say is not printed."""
    found = counts(transcript)
    if found is None:
        return ""
    said = []
    if found["repeats"]:
        one = found["repeats"] == 1
        words = found["left_out"]
        said.append(
            f"{found['repeats']:,} repeat{'' if one else 's'} shown once "
            f"({words:,} word{'' if words == 1 else 's'} left out)"
        )
    if found.get("unsure_of"):
        said.append(
            f"audio not clear: the recogniser was unsure of {found['unsure']:,} "
            f"of {found['unsure_of']:,} words"
        )
    elif found["words"]:
        said.append(
            f"audio not clear: {found['unplaced']:,} of {found['words']:,} "
            "words could not be matched to the sound"
        )
    else:
        said.append("audio not clear")
    joined = "; ".join(said)
    return joined[0].upper() + joined[1:]


def second_reading(transcript) -> str:
    """The Second reading row of Details and of the Processing record; ""
    where no place was recovered, and a row with nothing to say is not
    printed."""
    found = recovered(transcript)
    if found is None:
        return ""
    places, words = found["places"], found["words"]
    return (
        f"{places:,} place{'' if places == 1 else 's'} read again, "
        f"{words:,} word{'' if words == 1 else 's'} added"
    )


def marks(segments) -> dict:
    """The Repeats among the lines given, by line id: how many times each
    was written. Empty for almost every Transcript. A line of an unclear
    piece has no mark of its own from v1.299.0."""
    out: dict = {}
    for segment in segments:
        times = _whole((getattr(segment, "doubt", None) or {}).get("repeated"))
        if times >= 2:
            out[segment.pk] = {"repeated": times}
    return out


def export_mark(segment) -> str:
    """What an export prints after the words of a Repeat's line; "" on
    every other line."""
    times = _whole((getattr(segment, "doubt", None) or {}).get("repeated"))
    return f" ({REPEAT_WORDS.format(times=times)})" if times >= 2 else ""


def export_legends(transcript, segments) -> list[str]:
    """The sentences an export adds to its notices where the audio is not
    clear: the banner's, then the legend of the Repeat's mark where a line
    carries one."""
    told = notice(transcript)
    if not told:
        return []
    out = [told]
    if any(export_mark(one) for one in segments):
        out.append(REPEAT_LEGEND)
    return out

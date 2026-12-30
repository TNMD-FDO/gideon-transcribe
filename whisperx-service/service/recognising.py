"""Qwen3-ASR's path through the service (ADR 0025, service 0.8.0): the pieces
the audio is cut into, the words the recogniser container sends back, the
lines built from them, and the languages the pieces were heard in.

Nothing here touches a model or the card, so all of it is tested on its own.
The model process calls it piece by piece, and the recogniser container does
the recognising and the word timing.
"""

from __future__ import annotations

import difflib
import io
import re
import traceback
import wave
from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import Any

SAMPLE_RATE = 16000

# The pieces (the trial of 2026-10-26, docs/research/qwen3-asr.md): on the
# package's 180-second pieces the decoder stops early and leaves minutes
# empty; at 45 seconds it keeps up everywhere. The cut lands on the quietest
# 100 ms within five seconds of the target, the package's own rule, so a
# piece never ends in the middle of a word when there is a pause near by.
PIECE_SECONDS = 45.0
PIECE_SEARCH_SECONDS = 5.0
QUIET_WINDOW_MS = 100.0
# A tail shorter than this is left on the piece before it rather than sent
# as a piece of its own.
SHORTEST_TAIL_SECONDS = 1.0
# A piece shorter than this holds no word and is not sent (service 0.11.0):
# the recogniser's own front end cannot read a few milliseconds, and answers
# with a fault instead of with nothing.
SHORTEST_PIECE_SECONDS = 0.1

# The lines: a new one at a pause this long between words, after a sentence
# end, or when the line would run past either cap. Whisper's lines ran to
# about this length; the app's pages and the Speaker check read lines, so
# the shape stays familiar.
PAUSE_SECONDS = 0.7
LONGEST_LINE_SECONDS = 15.0
LONGEST_LINE_WORDS = 40
SENTENCE_ENDS = ".?!"

# A word the aligner gives no length (issue 197: start equal to end, about
# one word in twelve on conversational audio) takes this much, cut short at
# the next word.
UNLENGTHED_SPAN_SECONDS = 0.3

# The names the model answers with, as the two-letter codes the contract and
# the app use (Whisper's codes). A name not listed is passed on lower-cased.
LANGUAGE_CODES = {
    "english": "en",
    "spanish": "es",
    "chinese": "zh",
    "cantonese": "yue",
    "french": "fr",
    "german": "de",
    "italian": "it",
    "portuguese": "pt",
    "russian": "ru",
    "japanese": "ja",
    "korean": "ko",
    "arabic": "ar",
    "vietnamese": "vi",
    "thai": "th",
    "indonesian": "id",
    "malay": "ms",
    "dutch": "nl",
    "turkish": "tr",
    "polish": "pl",
    "hindi": "hi",
    "urdu": "ur",
    "swedish": "sv",
    "danish": "da",
    "norwegian": "no",
    "finnish": "fi",
    "czech": "cs",
    "filipino": "tl",
    "persian": "fa",
    "greek": "el",
    "hungarian": "hu",
    "romanian": "ro",
    "ukrainian": "uk",
    "bulgarian": "bg",
    "hebrew": "he",
    "bengali": "bn",
    "tamil": "ta",
    "telugu": "te",
}


# Doubtful words (service 0.10.0; Phase 1 chapter 7, "Doubtful words"). Over
# music or steady noise the recogniser writes a run of words again and again
# with nothing between, and writes words the aligner then finds no place for
# in the sound. The catch below looks at the whole job first and acts on the
# whole of it only where it is badly hit; on every other job it takes out
# nothing but a Repeat written faster than anybody speaks (service 0.12.0),
# and a job with none leaves here exactly as before.
#
# A Repeat: the same run of words written back to back, a run of one word
# six times or more, of two words four times or more, of three to twelve
# words three times or more.
REPEAT_LEAST = {1: 6, 2: 4}
REPEAT_LEAST_LONGER = 3
REPEAT_LONGEST_RUN = 12
# Badly hit: over this share of the job's words are a Repeat's second and
# later writings. A fixed figure and not a setting: over the 102 Transcripts
# the office's server held on 2026-12-15 the shares ran 56, 53 and 35% for
# three car cameras with music playing, then 15, 10 and 10%, then 3% and
# under for the other 96 (docs/research/doubtful-words.md). It changes in a
# Release, with that table made again first.
BADLY_HIT_SHARE = 0.25
# And at least this many words are such writings. A share alone would catch
# a clip of a few seconds in which somebody really does say one thing six
# times over, a shouted order on a body camera for one: there the repeats
# are real, and few. The smallest of the three recordings the line was drawn
# on had 684.
BADLY_HIT_LEAST_WORDS = 100
# Faster than speech (service 0.12.0, measured anew in 0.12.1; "Repeats in
# one stretch"): in a piece the recogniser wrote at this many words a second
# or more, a Repeat written at least this many times is kept once on any
# job, badly hit or not. One stuck stretch in a long recording is far under
# a quarter of its words, so the share above never sees it. The pace is the
# piece's own: the words written for it over the seconds of audio it holds.
# Nobody speaks six words a second for most of a minute. It is not taken
# from the aligner's times (as 0.12.0 took it): on a stuck piece the aligner
# places almost no word, and the times it hands out run minutes past the
# end of the piece, so a Repeat written 137 times in 49 seconds measured
# 3.4 words a second and was left alone. A piece shorter than
# FASTER_LEAST_SECONDS is never judged: a burst of quick words can pass six
# a second for a few seconds. Fixed figures and not settings
# (docs/research/doubtful-words.md); they change in a Release.
FASTER_LEAST_TIMES = 10
FASTER_WORDS_A_SECOND = 6.0
FASTER_LEAST_SECONDS = 20.0
# Unclear audio: a piece of at least this many words where at least this
# share got no length from the aligner. Nothing of it is left out.
UNCLEAR_LEAST_WORDS = 10
UNCLEAR_SHARE = 0.5

# Second reading (service 0.11.0; Phase 1 chapter 7, "Second reading"). On
# a long piece the recogniser sometimes stops writing while people are still
# speaking, and reads the same sound in full when it is given in shorter
# cuts. So a piece with plenty of sound and few words is read again in
# three cuts, and the new words are kept only where a second model, Whisper,
# hears enough of them too. Every figure below is the one the trial of
# 2026-12-18 was counted with (docs/research/second-reading.md), fixed and
# not a setting: a figure moves in a Release, with that trial run again
# first.
#
# A thin piece: at least this long, with at least this much sound above the
# background, and fewer words than seconds of that sound.
THIN_LEAST_SECONDS = 20.0
THIN_LEAST_SOUND_SECONDS = 15.0
# The sound above the background, by loudness alone: the level of each
# 20 ms, set against the recording's own quiet (the tenth part of its
# levels) and loud (the ninety-fifth). It is a gauge of sound and not of
# speech; music counts.
SOUND_FRAME_SAMPLES = 320
SOUND_QUIET_PART = 10
SOUND_LOUD_PART = 95
SOUND_LEAST_DB = 6.0
SOUND_RANGE_SHARE = 0.4
# The cuts: three, each at the quietest point within two seconds of its
# target, and a last cut under five seconds joined to the one before it.
SECOND_CUTS = 3
SECOND_CUT_SEARCH_SECONDS = 2.0
SECOND_CUT_LEAST_SECONDS = 5.0
# Worth checking: the cuts wrote at least this many words more.
SECOND_LEAST_GAIN = 10
# Kept: the second model has at least this share of the cuts' words, in the
# same order (the line the maintainer set after listening to 26 places:
# "A half to start is fine").
SECOND_VOUCH_SHARE = 0.5


@dataclass(frozen=True)
class Word:
    """One word as the aligner timed it, in the whole file's seconds.

    The last three are the catch's marks and stay at rest on every job it
    does not act on: `repeat` numbers the Repeat this word is the one kept
    writing of (-1 for none), `repeated` is how many times that run was
    written, `unclear` says the word's piece is Unclear audio."""

    text: str
    start: float
    end: float
    piece: int
    repeat: int = -1
    repeated: int = 0
    unclear: bool = False


# The pieces -------------------------------------------------------------------


def cut_points(
    audio,
    rate: int = SAMPLE_RATE,
    piece_seconds: float = PIECE_SECONDS,
    search_seconds: float = PIECE_SEARCH_SECONDS,
    window_ms: float = QUIET_WINDOW_MS,
) -> list[tuple[int, int]]:
    """Where the audio is cut, as sample ranges laid end to end with no gap
    and no overlap: at the quietest short window within `search_seconds` of
    each target, by the sum of absolute amplitudes, then the quietest sample
    inside that window."""
    import numpy as np

    total = len(audio)
    most = int(piece_seconds * rate)
    search = int(search_seconds * rate)
    window = max(4, int(window_ms / 1000.0 * rate))
    tail = int(SHORTEST_TAIL_SECONDS * rate)
    pieces: list[tuple[int, int]] = []
    start = 0
    while total - start > most + tail:
        target = start + most
        low = max(start + 1, target - search)
        high = min(total, target + search)
        boundary = target
        if high - low > window:
            loud = np.abs(audio[low:high])
            sums = np.convolve(loud, np.ones(window, dtype=loud.dtype), mode="valid")
            at = int(np.argmin(sums))
            inside = int(np.argmin(loud[at : at + window]))
            boundary = low + at + inside
        boundary = max(start + 1, min(boundary, total))
        if total - boundary < tail:
            # The quietest point is at the very end of the file (service
            # 0.11.0): a cut there would leave a sliver of a few
            # milliseconds as a piece of its own, which the recogniser
            # cannot read. The tail stays on this piece, as the rule above
            # says.
            break
        pieces.append((start, boundary))
        start = boundary
    pieces.append((start, total))
    return pieces


def wav_bytes(samples, rate: int = SAMPLE_RATE) -> bytes:
    """One piece as the 16 kHz mono 16-bit WAV the container reads."""
    import numpy as np

    clipped = np.clip(np.asarray(samples, dtype="float32"), -1.0, 1.0)
    pcm = (clipped * 32767.0).astype("<i2").tobytes()
    out = io.BytesIO()
    with wave.open(out, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(pcm)
    return out.getvalue()


# The words --------------------------------------------------------------------


def code_of(name: str | None) -> str:
    """The model's language name as a code; the first of a joined list."""
    first = (name or "").split(",")[0].strip().lower()
    if not first:
        return ""
    return LANGUAGE_CODES.get(first, first)


def name_of(code: str | None) -> str | None:
    """A code the Consumer named as the name the model is told, or None to
    let the model hear the language itself."""
    for name, known in LANGUAGE_CODES.items():
        if known == (code or "").strip().lower():
            return name.capitalize()
    return None


def words_of(items: list[dict[str, Any]], offset: float, piece: int) -> list[Word]:
    """The container's timed words for one piece, moved to the whole file's
    clock. An item with no text is dropped; an item with no time is kept at
    the piece's offset with no length and spanned below."""
    words: list[Word] = []
    for item in items:
        text = str(item.get("text") or "").strip()
        if not text:
            continue
        start = item.get("start")
        end = item.get("end")
        start = offset + float(start if start is not None else 0.0)
        end = offset + float(end if end is not None else 0.0)
        words.append(Word(text, round(start, 3), round(max(end, start), 3), piece))
    return words


def span_unlengthed(
    words: list[Word], span: float = UNLENGTHED_SPAN_SECONDS
) -> tuple[list[Word], int]:
    """Give a word with no length a short span: forward to the next word's
    start when there is room, else back from its own time to the previous
    word's end. Returns the words and how many were spanned."""
    out: list[Word] = []
    count = 0
    for index, word in enumerate(words):
        if word.end > word.start:
            out.append(word)
            continue
        count += 1
        start, end = word.start, word.start + span
        following = words[index + 1] if index + 1 < len(words) else None
        if following is None or following.start > start:
            if following is not None:
                end = min(end, following.start)
        else:
            previous = out[-1] if out else None
            floor = previous.end if previous is not None else 0.0
            start = max(floor, start - span)
            end = word.start
        if end <= start:
            end = start + 0.05
        out.append(replace(word, start=round(start, 3), end=round(end, 3)))
    return out, count


# Doubtful words ---------------------------------------------------------------


def token(text: str) -> str:
    """A word as the catch compares it: lower case, letters, digits and
    apostrophes only, so "Thank" and "thank," are one word."""
    return re.sub(r"[^\w']+", "", text.lower())


def repeats(tokens: list[str]) -> list[tuple[int, int, int]]:
    """The Repeats in one piece's words, in order and never overlapping:
    where each begins, how many words its run has, how many times the run
    is written. At a place where runs of several lengths repeat, the one
    covering the most words is taken."""
    found: list[tuple[int, int, int]] = []
    at = 0
    count = len(tokens)
    while at < count:
        best: tuple[int, int, int] | None = None
        for length in range(1, REPEAT_LONGEST_RUN + 1):
            if at + 2 * length > count:
                break
            run = tokens[at : at + length]
            times = 1
            while tokens[at + times * length : at + (times + 1) * length] == run:
                times += 1
            if times >= REPEAT_LEAST.get(length, REPEAT_LEAST_LONGER) and (
                best is None or times * length > best[1] * best[2]
            ):
                best = (at, length, times)
        if best is None:
            at += 1
            continue
        found.append(best)
        at = best[0] + best[1] * best[2]
    return found


def faster_than_speech(written: int, seconds: float | None) -> bool:
    """Whether a piece was written too fast to have been said: at
    FASTER_WORDS_A_SECOND or more over the audio it holds, on a piece of at
    least FASTER_LEAST_SECONDS. A piece whose length is not known is never
    judged."""
    if not seconds or seconds < FASTER_LEAST_SECONDS:
        return False
    return written / seconds >= FASTER_WORDS_A_SECOND


def catch(
    words: list[Word], seconds: dict[int, float] | None = None
) -> tuple[list[Word], dict[str, Any]]:
    """The Doubtful words catch, over the words as the aligner gave them
    (before any is spanned). It counts first: the share of the job's words
    that are a Repeat's second and later writings. Over BADLY_HIT_SHARE,
    with at least BADLY_HIT_LEAST_WORDS such writings, the job is badly
    hit: each Repeat is kept once, its one writing marked with how many
    there were, and every word left in a piece that is Unclear audio is
    marked so. On every other job only a Repeat written ten times or more
    in a piece written faster than speech is kept once and marked (service
    0.12.0), and where there is none the words come back as they were.
    `seconds` maps a piece's index to the seconds of audio it holds; a piece
    it does not name is never judged faster than speech. Returns the words
    and the counts `settings_used` carries."""
    pieces: dict[int, list[int]] = {}
    for index, word in enumerate(words):
        pieces.setdefault(word.piece, []).append(index)

    # Per piece: the places of its real words (a mark of punctuation alone
    # is no word), the Repeats among them, and whether it is Unclear audio.
    read: list[tuple[list[int], list[int], list[tuple[int, int, int]], bool]] = []
    total = 0
    written_again = 0
    for places in pieces.values():
        spoken = [place for place in places if token(words[place].text)]
        found = repeats([token(words[place].text) for place in spoken])
        unlengthed = sum(
            1 for place in spoken if words[place].end <= words[place].start
        )
        unclear = (
            len(spoken) >= UNCLEAR_LEAST_WORDS
            and unlengthed / len(spoken) >= UNCLEAR_SHARE
        )
        read.append((places, spoken, found, unclear))
        total += len(spoken)
        written_again += sum(length * (times - 1) for _, length, times in found)

    share = written_again / total if total else 0.0
    counts: dict[str, Any] = {
        "repeat_share": round(share, 4),
        "repeats_caught": (
            share > BADLY_HIT_SHARE and written_again >= BADLY_HIT_LEAST_WORDS
        ),
        "repeats_shown_once": 0,
        "repeats_faster_than_speech": 0,
        "repeats_ten_or_more": 0,
        "words_left_out": 0,
        "pieces_unclear": 0,
    }
    badly_hit = counts["repeats_caught"]

    marks: dict[int, dict[str, Any]] = {}
    left_out: set[int] = set()
    number = 0
    lengths = seconds or {}
    for places, spoken, found, unclear in read:
        piece = words[places[0]].piece if places else -1
        fast = faster_than_speech(len(spoken), lengths.get(piece))
        for at, length, times in found:
            if times >= FASTER_LEAST_TIMES:
                counts["repeats_ten_or_more"] += 1
            first = spoken[at]
            kept_to = spoken[at + length - 1]
            last = spoken[at + length * times - 1]
            if not badly_hit:
                # Under the line a Repeat in a piece written at a pace
                # somebody could speak at stays word for word, and so does
                # one written fewer than ten times: only listening can say
                # what it is.
                if not (fast and times >= FASTER_LEAST_TIMES):
                    continue
                counts["repeats_faster_than_speech"] += 1
            for place in range(first, kept_to + 1):
                marks.setdefault(place, {}).update(repeat=number, repeated=times)
            left_out.update(range(kept_to + 1, last + 1))
            number += 1
        if unclear and badly_hit:
            counts["pieces_unclear"] += 1
            for place in places:
                marks.setdefault(place, {})["unclear"] = True
    if not number:
        return words, counts
    counts["repeats_shown_once"] = number
    counts["words_left_out"] = len(left_out)
    kept = [
        replace(word, **marks[index]) if index in marks else word
        for index, word in enumerate(words)
        if index not in left_out
    ]
    return kept, counts


# Second reading ---------------------------------------------------------------


def spoken(text: str) -> list[str]:
    """The words of a reading as the second reading counts and compares
    them: lower case, split at anything that is not a letter, a digit or an
    apostrophe."""
    return re.sub(r"[^\w\s']", " ", (text or "").lower()).split()


def sound_frames(audio, frame: int = SOUND_FRAME_SAMPLES):
    """For each 20 ms of the audio, whether it is sound above the
    recording's own background: louder than its quiet level by 6 dB or by
    two fifths of the way to its loud level, whichever is more."""
    import numpy as np

    count = len(audio) // frame
    if count == 0:
        return np.zeros(0, dtype=bool)
    level = np.empty(count, dtype="float32")
    # A few thousand frames at a time, so a recording of many hours is never
    # squared whole.
    step = 3000
    for at in range(0, count, step):
        block = np.asarray(
            audio[at * frame : min(count, at + step) * frame], dtype="float32"
        ).reshape(-1, frame)
        level[at : at + len(block)] = 10 * np.log10(
            np.mean(block * block, axis=1) + 1e-12
        )
    quiet = float(np.percentile(level, SOUND_QUIET_PART))
    loud = float(np.percentile(level, SOUND_LOUD_PART))
    return level > quiet + max(SOUND_LEAST_DB, SOUND_RANGE_SHARE * (loud - quiet))


def thin_pieces(
    pieces: list[tuple[int, int]],
    active,
    written: dict[int, int],
    rate: int = SAMPLE_RATE,
    frame: int = SOUND_FRAME_SAMPLES,
) -> list[int]:
    """Which pieces are thin: long enough, with enough sound above the
    background, and fewer words written than seconds of that sound.
    `written` is how many words each piece holds after the catch."""
    thin: list[int] = []
    for index, (a, b) in enumerate(pieces):
        if (b - a) / rate < THIN_LEAST_SECONDS:
            continue
        sound = float(active[a // frame : b // frame].sum()) * frame / rate
        if sound >= THIN_LEAST_SOUND_SECONDS and written.get(index, 0) < sound:
            thin.append(index)
    return thin


def cuts_of(
    samples, rate: int = SAMPLE_RATE, many: int = SECOND_CUTS
) -> list[tuple[int, int]]:
    """One piece cut for its second reading: into `many` at the quietest
    point near each target, a last cut under five seconds joined to the one
    before it."""
    cuts = cut_points(
        samples,
        rate=rate,
        piece_seconds=len(samples) / rate / many,
        search_seconds=SECOND_CUT_SEARCH_SECONDS,
    )
    least = int(SECOND_CUT_LEAST_SECONDS * rate)
    while len(cuts) > 1 and cuts[-1][1] - cuts[-1][0] < least:
        cuts[-2:] = [(cuts[-2][0], cuts[-1][1])]
    return cuts


def shared_in_order(a: list[str], b: list[str]) -> int:
    """How many words two readings have in common, in the same order."""
    matcher = difflib.SequenceMatcher(None, a, b, autojunk=False)
    return sum(block.size for block in matcher.get_matching_blocks())


def vouched(cuts: list[str], other: list[str]) -> bool:
    """Whether the second model has enough of the cuts' words, in order,
    for them to be kept."""
    return bool(cuts) and shared_in_order(cuts, other) / len(cuts) >= SECOND_VOUCH_SHARE


def second_reading(
    audio,
    pieces: list[tuple[int, int]],
    words: list[Word],
    rows: list[dict[str, Any]],
    read_cut: Callable[[Any], dict[str, Any]],
    read_other: Callable[[Any, int], str],
    rate: int = SAMPLE_RATE,
    progress: Callable[[int, int], None] | None = None,
) -> tuple[list[Word], dict[str, Any]]:
    """The Second reading, over the words of the first (before the catch
    and before any word is spanned).

    Each thin piece is read again in three cuts by `read_cut`, which takes
    the samples of one cut and gives the recogniser container's answer.
    Where the cuts wrote ten words more than the first reading kept, the
    piece is read once by `read_other`, which takes the piece's samples and
    its index and gives the second model's words as text. Where that model
    has half the cuts' words in order, the cuts' words take the place of
    the piece's first reading, and the piece's row takes the language the
    cuts were heard in when it had none. Every other piece is left exactly
    as it was.

    A reading that fails ends the Second reading where it stands: the
    pieces already settled keep what they were given, the rest keep their
    first reading, and the job goes on. Returns the words and the counts
    `settings_used` carries."""
    counts: dict[str, Any] = {
        "second_reading": True,
        "pieces_thin": 0,
        "pieces_read_again": 0,
        "pieces_checked": 0,
        "pieces_recovered": 0,
        "words_recovered": 0,
        "second_reading_stopped": False,
    }
    # What the first reading would keep: the catch leaves a Repeat's later
    # writings out, and a piece that is all one phrase over and over is thin
    # once they are gone. Nothing of this catch is kept; the job's own catch
    # runs afterwards, over the words as the Second reading leaves them.
    kept, _ = catch(words, {i: (b - a) / rate for i, (a, b) in enumerate(pieces)})
    written: dict[int, int] = {}
    for word in kept:
        written[word.piece] = written.get(word.piece, 0) + len(spoken(word.text))
    thin = thin_pieces(pieces, sound_frames(audio), written, rate)
    counts["pieces_thin"] = len(thin)
    if not thin:
        return words, counts

    by_piece: dict[int, list[Word]] = {}
    for word in words:
        by_piece.setdefault(word.piece, []).append(word)

    for done, index in enumerate(thin):
        a, b = pieces[index]
        samples = audio[a:b]
        try:
            again: list[Word] = []
            heard_in = ""
            for c, d in cuts_of(samples, rate):
                answer = read_cut(samples[c:d])
                again += words_of(answer.get("words") or [], (a + c) / rate, index)
                heard_in = heard_in or code_of(answer.get("language"))
            counts["pieces_read_again"] += 1
            cuts = [one for word in again for one in spoken(word.text)]
            gain = len(cuts) - written.get(index, 0)
            if gain >= SECOND_LEAST_GAIN:
                counts["pieces_checked"] += 1
                if vouched(cuts, spoken(read_other(samples, index))):
                    by_piece[index] = again
                    counts["pieces_recovered"] += 1
                    counts["words_recovered"] += gain
                    if not rows[index].get("language"):
                        rows[index]["language"] = heard_in
        except Exception:  # noqa: BLE001 - the first reading stands
            # The journal gets the fault: a traceback carries code, never
            # content.
            traceback.print_exc()
            counts["second_reading_stopped"] = True
            break
        if progress is not None:
            progress(done + 1, len(thin))

    if not counts["pieces_recovered"]:
        return words, counts
    out: list[Word] = []
    for index in range(len(pieces)):
        out += by_piece.get(index, [])
    return out, counts


# The lines --------------------------------------------------------------------


def lines_of(
    words: list[Word],
    languages: dict[int, str],
    pause: float = PAUSE_SECONDS,
    longest_seconds: float = LONGEST_LINE_SECONDS,
    longest_words: int = LONGEST_LINE_WORDS,
    sentence_least_words: int = 1,
) -> list[dict[str, Any]]:
    """The segments, built from the words: a new one at a pause, after a
    sentence end, where a piece in another language begins, or when the
    line would pass either cap. `languages` maps a piece's index to its
    code; each segment carries the language of the piece its words came
    from. `sentence_least_words` is how many words a line must hold before
    a sentence end starts a new one: 1 under Qwen3-ASR, which writes almost
    no punctuation, and SENTENCE_LEAST_WORDS under Cohere Transcribe."""
    segments: list[dict[str, Any]] = []
    current: list[Word] = []

    def close() -> None:
        if current:
            segments.append(_segment(current, languages.get(current[0].piece, "")))
            current.clear()

    for word in words:
        if current:
            last = current[-1]
            # Doubtful words (service 0.10.0): a Repeat's one writing is a
            # line of its own, never cut inside, and a line never runs from
            # Unclear audio into clear or from one Unclear piece into the
            # next. On a job the catch left alone none of this is ever so.
            in_a_repeat = word.repeat >= 0 and word.repeat == last.repeat
            marked_apart = (
                word.repeat != last.repeat
                or word.unclear != last.unclear
                or (word.unclear and word.piece != last.piece)
            )
            if not in_a_repeat and (
                marked_apart
                or word.start - last.end >= pause
                or (
                    last.text[-1:] in SENTENCE_ENDS
                    and len(current) >= sentence_least_words
                )
                or languages.get(word.piece, "") != languages.get(last.piece, "")
                or word.end - current[0].start > longest_seconds
                or len(current) >= longest_words
            ):
                close()
        current.append(word)
    close()
    return segments


def _segment(words: list[Word], language: str) -> dict[str, Any]:
    segment: dict[str, Any] = {
        "start": words[0].start,
        "end": words[-1].end,
        "text": " ".join(word.text for word in words),
        "language": language,
        "words": [
            {"word": word.text, "start": word.start, "end": word.end} for word in words
        ],
    }
    # The catch's marks, on a marked line only: how many times its words
    # were written, whether its piece is Unclear audio, and which piece.
    doubt: dict[str, Any] = {}
    if words[0].repeat >= 0:
        doubt["repeated"] = words[0].repeated
    if words[0].unclear:
        doubt["unclear"] = True
    if doubt:
        doubt["piece"] = words[0].piece
        segment["doubt"] = doubt
    return segment


def split_at_speakers(segments: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """After the diarizer has given each word its speaker: a line whose words
    belong to two speakers is split where the speaker changes, so a line is
    one voice. A word with no speaker stays with the run it is in."""
    out: list[dict[str, Any]] = []
    for segment in segments:
        words = segment.get("words") or []
        runs: list[list[dict[str, Any]]] = []
        who: str | None = None
        for word in words:
            speaker = word.get("speaker")
            if runs and (speaker is None or speaker == who):
                runs[-1].append(word)
                continue
            runs.append([word])
            who = speaker
        if len(runs) <= 1:
            out.append(segment)
            continue
        for run in runs:
            speaker = next((w.get("speaker") for w in run if w.get("speaker")), None)
            piece = {
                "start": run[0]["start"],
                "end": run[-1]["end"],
                "text": " ".join(w["word"] for w in run),
                "language": segment.get("language", ""),
                "words": run,
            }
            if speaker:
                piece["speaker"] = speaker
            if segment.get("doubt"):
                piece["doubt"] = segment["doubt"]
            out.append(piece)
    return out


def fill_speakers(segments: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], int]:
    """A line none of whose words fell inside a diarizer span has no speaker
    (service 0.8.1): under lines cut at pauses such a fragment is a line of
    its own, where Whisper's longer utterance carried it under a speaker.
    It takes the speaker of its nearest neighbour in time, the previous
    line when the gaps are equal; a file with no speaker anywhere is left
    as it is. Returns the lines and how many were filled."""
    if not any(segment.get("speaker") for segment in segments):
        return segments, 0
    out: list[dict[str, Any]] = []
    filled = 0
    for index, segment in enumerate(segments):
        if segment.get("speaker"):
            out.append(segment)
            continue
        before = next((s for s in reversed(segments[:index]) if s.get("speaker")), None)
        after = next((s for s in segments[index + 1 :] if s.get("speaker")), None)
        chosen = None
        if before is not None and after is not None:
            gap_before = segment["start"] - before["end"]
            gap_after = after["start"] - segment["end"]
            chosen = before if gap_before <= gap_after else after
        else:
            chosen = before if before is not None else after
        if chosen is None:
            out.append(segment)
            continue
        out.append({**segment, "speaker": chosen["speaker"]})
        filled += 1
    return out, filled


# The languages ----------------------------------------------------------------

# A second language counts as present, and the file as mixed, from this
# much of it: a greeting in the other language does not make a call mixed.
MIXED_LEAST_SECONDS = 10.0
MIXED_LEAST_SHARE = 0.1


def language_part(
    pieces: list[dict[str, Any]], requested: str | None
) -> dict[str, Any]:
    """The result's `language` part from the pieces: the most spoken wins,
    its share of the seconds stands as the probability, and the file is
    mixed when a second language holds enough of it."""
    seconds: dict[str, float] = {}
    for piece in pieces:
        code = piece.get("language") or ""
        if not code:
            continue
        seconds[code] = seconds.get(code, 0.0) + float(piece.get("seconds") or 0.0)
    total = sum(seconds.values())
    combined = {
        code: round(amount / total, 4) if total else 0.0
        for code, amount in sorted(seconds.items())
    }
    detected = (
        max(combined, key=lambda code: (combined[code], code)) if combined else ""
    )
    others = [
        code
        for code, amount in seconds.items()
        if code != detected
        and amount >= MIXED_LEAST_SECONDS
        and total
        and amount / total >= MIXED_LEAST_SHARE
    ]
    return {
        "requested": requested or "",
        "detected": requested or detected,
        "probability": combined.get(detected) if detected else None,
        "windows": [],
        "combined": combined,
        "mixed": bool(others),
        "pieces": [
            {
                "offset_seconds": piece.get("offset_seconds"),
                "seconds": piece.get("seconds"),
                "language": piece.get("language") or "",
            }
            for piece in pieces
        ],
    }


def count_words(text: str) -> int:
    """The prompt rule's counter under this recogniser: the context is a
    system message with no token slot to fit, so words stand for tokens."""
    return len(text.split())


# Cohere Transcribe ------------------------------------------------------------
#
# Cohere Transcribe's path through the service (Phase 1 chapter 7, "Cohere
# Transcribe writes uploads", ADR 0035; service 0.13.0). The pieces, the
# lines, the split at speakers and the result's shape are the ones above;
# what follows is what differs. Every figure is the one the counts of
# 2026-12-30 were made with (docs/research/cohere-as-the-writer-stage-0.md),
# fixed and not a setting: a figure moves in a Release.

# The languages the model's card lists. A job in any other is Whisper's.
COHERE_LANGUAGES = (
    "ar",
    "de",
    "el",
    "en",
    "es",
    "fr",
    "it",
    "ja",
    "ko",
    "nl",
    "pl",
    "pt",
    "vi",
    "zh",
)
# A piece shorter than this is not sent: the trial sent none.
COHERE_SHORTEST_PIECE_SECONDS = 0.5
# A sentence end starts a new line only once the line holds this many words:
# the model writes eleven to fifteen sentence ends in every hundred words,
# and a line of every short sentence was 1.72 times the lines of today.
SENTENCE_LEAST_WORDS = 12
# A piece whose Sureness is under this is one the model was unsure of.
UNSURE_BELOW = -0.3
# The levels a Run reports for a call's Side: one figure for each step.
LEVEL_STEP_SECONDS = 0.1

# The small words the line count knows a language by. The two lists are the
# trial's own; a word in neither says nothing.
_SPANISH_SMALL_WORDS = (
    "de la que el en y los se del las un por con una su para es al lo como "
    "más pero sus le ya este sí porque esta cuando muy sin sobre también "
    "hasta hay donde quien desde todo nos uno les ni ese eso ellos esto "
    "antes qué yo otro otra él esa estos mucho nada ella estar algo nosotros "
    "mi mis tú te tu está estoy tengo tiene bueno entonces pues aquí allá "
    "usted ustedes fue era son están"
)
_ENGLISH_SMALL_WORDS = (
    "the be to of and in that have i it for not on with he as you do at this "
    "but his by from they we say her she or an will my one all would there "
    "their what so up out if about who get which go when make can like time "
    "just him know take into your good some could them see other than then "
    "now look only its over think also back after use two how our work first "
    "well way even new want because any these give day most us is was are "
    "were been has had did yeah okay"
)
SPANISH_SMALL_WORDS = frozenset(_SPANISH_SMALL_WORDS.split())
ENGLISH_SMALL_WORDS = frozenset(_ENGLISH_SMALL_WORDS.split())


def loops(texts: list[str]) -> int:
    """How many Repeats of ten or more one piece's reading holds: a run of
    one to twelve words written back to back FASTER_LEAST_TIMES times or
    more. A piece with one is read again."""
    tokens = [token for text in texts for token in spoken(text)]
    return sum(1 for _, _, times in repeats(tokens) if times >= FASTER_LEAST_TIMES)


def line_guess(tokens: list[str]) -> str:
    """A line's language from its own small words, or "" where they do not
    say: two or more of one language's and not a tie; or, on a line of four
    words or fewer, one of one language's and none of the other's."""
    spanish = sum(1 for token in tokens if token in SPANISH_SMALL_WORDS)
    english = sum(1 for token in tokens if token in ENGLISH_SMALL_WORDS)
    if max(spanish, english) >= 2 and spanish != english:
        return "es" if spanish > english else "en"
    if len(tokens) <= 4 and max(spanish, english) == 1 and min(spanish, english) == 0:
        return "es" if spanish else "en"
    return ""


def line_languages(segments: list[dict[str, Any]], otherwise: str = "en") -> list[str]:
    """Each line's language, Spanish or English, by the count of its small
    words; a line that cannot say takes the language of the line before it,
    and the first lines that of the line after. `otherwise` stands where no
    line says anything at all."""
    out: list[str] = []
    last = ""
    for segment in segments:
        last = line_guess(spoken(segment.get("text") or "")) or last
        out.append(last)
    following = ""
    for index in range(len(out) - 1, -1, -1):
        following = out[index] or following
        out[index] = out[index] or following or otherwise
    return out


def pieces_by_language(
    pieces: list[tuple[int, int]],
    segments: list[dict[str, Any]],
    otherwise: str,
    rate: int = SAMPLE_RATE,
) -> list[dict[str, Any]]:
    """The rows `language_part` reads, one for each piece, under a model
    that does not say what it heard: a piece's language is the one most of
    the seconds of the lines that begin in it carry, and `otherwise` for a
    piece no line begins in."""
    rows: list[dict[str, Any]] = []
    at = 0
    ordered = sorted(segments, key=lambda one: float(one.get("start") or 0.0))
    for a, b in pieces:
        start, end = a / rate, b / rate
        seconds: dict[str, float] = {}
        while at < len(ordered) and float(ordered[at].get("start") or 0.0) < end:
            one = ordered[at]
            code = one.get("language") or ""
            if code:
                length = float(one.get("end") or 0.0) - float(one.get("start") or 0.0)
                seconds[code] = seconds.get(code, 0.0) + max(length, 0.0)
            at += 1
        heard = (
            max(seconds, key=lambda code: (seconds[code], code))
            if seconds
            else otherwise
        )
        rows.append(
            {
                "offset_seconds": round(start, 3),
                "seconds": round(end - start, 3),
                "language": heard,
            }
        )
    return rows


def levels(
    audio, rate: int = SAMPLE_RATE, step_seconds: float = LEVEL_STEP_SECONDS
) -> dict[str, Any]:
    """How loud the prepared audio is, step by step, for a Consumer that
    holds both Sides of a call and must say which heard a line louder: the
    mean square of each step in decibels, to one decimal place, with silence
    at -120."""
    import numpy as np

    step = max(1, int(round(step_seconds * rate)))
    count = len(audio) // step
    out: list[float] = []
    # A few thousand steps at a time, so a recording of many hours is never
    # squared whole.
    block_steps = 3000
    for at in range(0, count, block_steps):
        block = np.asarray(
            audio[at * step : min(count, at + block_steps) * step], dtype="float32"
        ).reshape(-1, step)
        power = np.mean(block * block, axis=1)
        out += [
            round(float(value), 1)
            for value in np.maximum(10 * np.log10(power + 1e-12), -120.0)
        ]
    return {"step_seconds": step / rate, "db": out}

"""Translation by the chat engine from the words as spoken (ADR 0026, Phase 1
chapter 7 "Translation from the words as spoken", v1.162.0).

Under the Qwen3-ASR recogniser (ADR 0025) a Recording is transcribed in the
language spoken and lands readable at once, each Segment carrying its
language. When Translate to English was asked (or the mixed rule applies),
a run follows: one row like the Speaker check's, one live per Transcript,
queued on commit to the llm queue, waiting while the engine is away as
Summaries tonight does. Only lines not in English are sent, in windows cut
to a token budget with a few lines of context, the lines numbered, one JSON
answer per line, checked line by line; each line keeps a hash of the spoken
text its English came from, so a Correction leaves that one line stale and
the next run writes it again. Both texts are kept: `Segment.text` the words
as spoken, `Segment.english` the engine's rendering. Every reader takes the
English when there is one, else the words as spoken (`reading`).

A line of three words or more that comes back the same as its words is the
line handed back, not a translation (v1.320.3): it is asked for again in a
smaller window and then alone, and only what comes back the same when asked
for alone is taken as it comes.

Nothing here is logged, exported or sent anywhere but the engine; the audit
rows carry counts.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import logging
import time

from django.db import IntegrityError, transaction
from django.utils import timezone

from core import assistant, audit, engine, expectation, prompts, settings_store
from core.assistant import DONE, FAILED, QUEUED, RUNNING, PromptTemplate, Translation

log = logging.getLogger(__name__)

FEATURE = "translation"
ENGLISH = "en"
# A queued run's reason while it waits for the engine; never a failure.
ENGINE_AWAY = "engine_away"
# A run done with lines it could not write, said on the page.
LINES_MISSING = "lines_missing"
# Lines sent around a window for the sentence to read whole; never answered.
CONTEXT_LINES = 3
# An English longer than this many times its source is not a translation.
LONGEST_RATIO = 4
# The hash kept on a line: enough to tell a changed text, never the text.
SIGNATURE_CHARS = 16
# "English not written: the engine was away all night" past this wait.
ALL_NIGHT = dt.timedelta(hours=8)
# "English ready" shows for this long after a run, then only the pill.
READY_SHOWS_FOR = dt.timedelta(hours=1)
# The answer's room: twice the source and a floor, under the window.
ANSWER_FLOOR_TOKENS = 600
# A window is cut at this share of the engine's window at most.
WINDOW_SHARE = 4
# The answer wraps every line: its number, the two names, the quotes and the
# comma. On the office's engine that came to about 24 tokens a line, whatever
# the line's length (measured 2026-12-07), which is three times the words of
# a short line. Room for it is left a line at a time, with a margin.
WRAP_TOKENS = 40
# The passes of a run, each the most lines a window holds: every line first,
# then what was left in small windows, then what is still left a line at a
# time. Thirty lines a window is one answer every half minute or so, which
# is what moves the percentage on the pages (v1.256.0).
PASSES = (30, 8, 1)
# The last pass costs a call a line: it is for a few stubborn lines, and is
# not run over more than this many. The lines handed back as spoken are the
# exception (v1.320.3): each is asked for alone however many there are,
# because that ask is what settles them.
ALONE_AT_MOST = 40
# An English the same as the words as spoken is the line handed back, not a
# translation, once the line holds this many words (v1.320.3). A shorter line
# (a name, "ok", a figure) often reads the same in both languages and is
# taken as it comes.
SAME_LEAST_WORDS = 3
# What queued a run by the upgrade to v1.320.3 (migration 0140): a Transcript
# whose English held lines handed back as spoken, taken as English by the
# check as it was. Such a run opens those lines again before it asks.
MENDED = "mended"
# The same for a run the upgrade to v1.320.4 queues: the lines labelled
# English of a Transcript whose every line is now sent (migration 0141).
EVERY_LINE = "every_line"

# Why a line was left out of an answer, as the run counts it; never a word.
CUT = "cut"  # the answer ran out of room before reaching the line
UNREADABLE = "unreadable"  # the whole answer could not be read
SKIPPED = "skipped"  # the answer left the line's number out
EMPTY = "empty"  # the answer gave the line no English
TOO_LONG = "too_long"  # the English was far longer than a translation
SAME = "same"  # the answer gave the words as spoken back as the English
NOT_REACHED = "not_reached"  # the run never asked for it


# What a line reads as -----------------------------------------------------------------


def signature(text: str) -> str:
    return hashlib.sha256((text or "").strip().encode("utf-8")).hexdigest()[
        :SIGNATURE_CHARS
    ]


def is_english(segment) -> bool:
    return (getattr(segment, "language", "") or "").lower().startswith(ENGLISH)


def reading(segment) -> str:
    """The English when the engine wrote one, else the words as spoken. A
    line-shaped object without the column (a test's stand-in, a Clip's
    excerpt row) reads as its words."""
    return getattr(segment, "english", "") or segment.text


def awaits(segment, every: bool = False) -> bool:
    """A line said in another language whose English is not written, or is
    stale after a Correction. `every` is `every_line` of its Transcript: a
    line labelled English waits for its English too."""
    if not (segment.text or "").strip():
        return False
    if is_english(segment) and not every:
        return False
    english = getattr(segment, "english", "")
    return not english or getattr(segment, "english_of", "") != signature(segment.text)


def word_count(text: str) -> int:
    """How many words a line holds: its runs of letters, figures left out."""
    return len("".join(ch if ch.isalpha() else " " for ch in (text or "")).split())


def handed_back(spoken: str, english: str) -> bool:
    """Whether an English is the words as spoken given back (v1.320.3): the
    same text, capitals and outer spaces aside, on a line of three words or
    more. On the office's server a whole window of 24 lines came back so, 23
    of them unchanged, and was taken as English; asked for the same way again
    it came back the same, and asked for eight lines at a time it was
    written (2026-12-31, by counts alone)."""
    same = (english or "").strip().casefold() == (spoken or "").strip().casefold()
    return same and word_count(spoken) >= SAME_LEAST_WORDS


def every_line(transcript) -> bool:
    """Whether every line is sent for English, the lines labelled English
    with the rest (v1.320.4): Translate to English was ticked, a language
    other than English was chosen in the box, and Cohere Transcribe wrote
    the words.

    Cohere Transcribe names no language, so under Spanish the service labels
    each line Spanish or English by its small words, and until v1.320.4 a
    line labelled English was not sent. A line that changes language part
    way kept its Spanish for that. Every other language chosen in the box
    already carries the one language on every line, so every line was sent;
    this makes Spanish the same. Asked under the chosen language, the engine
    gave back all 157 plainly English lines of one Recording as they were
    and wrote English for the Spanish in mixed ones; asked under the label
    English it gave all 186 back unchanged (2026-12-31, by counts alone).

    Not so where nothing was chosen ("Not sure"): Qwen3-ASR writes those and
    says each piece's language itself, and they go as they always did."""
    from core import exports

    if transcript is None:
        return False
    recording = transcript.recording
    chosen = (recording.spoken_language or "").strip().lower()
    if not recording.translate or not chosen or chosen.startswith(ENGLISH):
        return False
    return exports.recogniser_of(transcript) == settings_store.COHERE_TRANSCRIBE


def to_do(transcript) -> list:
    """The lines a run has to write, in order."""
    every = every_line(transcript)
    rows = transcript.segments.filter(same_as_other_side=False).order_by("start", "id")
    return [one for one in rows if awaits(one, every)]


def awaits_any(transcript) -> bool:
    every = every_line(transcript)
    rows = transcript.segments.filter(same_as_other_side=False)
    return any(awaits(one, every) for one in rows)


# Whether the English is the engine's --------------------------------------------------


def asked(transcript) -> bool:
    """Whether the Recording asked for English: Translate to English, or
    the mixed rule on a Transcript found mixed."""
    recording = transcript.recording
    if recording.translate:
        return True
    return bool(settings_store.get("translate_mixed")) and bool(
        transcript.language_mixed
    )


def as_spoken(transcript) -> bool:
    """Whether the Transcript's words were kept as spoken, in whatever
    language that was: written by Qwen3-ASR or by Cohere Transcribe (ADR
    0035), or asked of Cohere Transcribe and passed to Whisper for a
    language it does not know, which the service then asks Whisper to
    write and not to translate."""
    from core import exports

    if transcript is None:
        return False
    if settings_store.keeps_the_words_as_spoken(exports.recogniser_of(transcript)):
        return True
    return any(
        (run.get("settings_used") or {}).get("recogniser_asked")
        == settings_store.COHERE_TRANSCRIBE
        for run in exports.runs_of(transcript)
    )


def by_engine(transcript) -> bool:
    """A Transcript whose English is the chat engine's from the words as
    spoken: the recogniser kept the words as spoken, and English was asked
    for. The exports, the notices and the pills key on this; under Whisper
    nothing moves."""
    if not as_spoken(transcript):
        return False
    return asked(transcript)


def offered() -> bool:
    """The engine is there to write with."""
    return bool(settings_store.get("assistant_available")) and engine.configured()


def wanted(transcript) -> bool:
    """Whether a run has anything to do now."""
    if transcript is None or not by_engine(transcript) or not offered():
        return False
    return bool(to_do(transcript))


# The run row --------------------------------------------------------------------------


def live():
    return Translation.objects.filter(state__in=(QUEUED, RUNNING))


def busy(transcript) -> bool:
    return transcript.translations.filter(state__in=(QUEUED, RUNNING)).exists()


def pending(transcript) -> bool:
    """A live run, or lines still waiting for one: what holds the batch mail."""
    if transcript is None or not by_engine(transcript):
        return False
    return busy(transcript)


def latest(transcript):
    if transcript is None:
        return None
    return transcript.translations.order_by("-created").first()


def queue_run(recording, *, by=None, how: str = "landed") -> Translation | None:
    """One run queued for this Recording's Transcript when there is something
    to write; nothing is queued twice."""
    transcript = getattr(recording, "transcript", None)
    if not wanted(transcript) or busy(transcript):
        return None
    from core import tasks

    lines = to_do(transcript)
    size = sum(prompts.tokens(one.text) for one in lines)
    try:
        with transaction.atomic():
            run_row = Translation.objects.create(
                transcript=transcript,
                asked_by=by,
                how=how,
                lines=len(lines),
                expectation=expectation.note(FEATURE, size),
            )
    except IntegrityError:
        return None

    def send():
        tasks.translate_lines.defer(translation_id=str(run_row.pk))

    transaction.on_commit(send)
    audit.write(
        audit.Category.RECORDINGS,
        "Translation queued",
        actor=by,
        affected_user=(
            recording.user if by is not None and recording.user_id != by.pk else None
        ),
        object_type="recording",
        object_id=recording.pk,
        object_label=recording.original_filename,
        how=how,
        lines=len(lines),
    )
    return run_row


def on_transcript(recording) -> None:
    """The queue's hook, as each Transcript lands."""
    try:
        queue_run(recording)
    except Exception:  # noqa: BLE001 - the transcript is not held up by the run
        log.exception("translation for %s could not be queued", recording.pk)


def on_correction(segment, *, by=None) -> None:
    """A Correction on the words as spoken: the line's English is stale, and
    a run writes it again. The caller has saved the text."""
    transcript = segment.transcript
    if not by_engine(transcript):
        return
    if segment.english or segment.english_of:
        segment.english = ""
        segment.english_of = ""
        segment.save(update_fields=["english", "english_of"])
    try:
        queue_run(transcript.recording, by=by, how="corrected")
    except Exception:  # noqa: BLE001 - the correction stands whatever the run does
        log.exception("translation after a correction on %s", transcript.pk)


def again(recording, *, by=None) -> Translation | None:
    """Translate again, from the Details tab."""
    return queue_run(recording, by=by, how="again")


def queued_without_a_task(older_than_seconds: int = 120):
    """The runs marked queued with no task waiting or at them: what the
    minute sweep queues again, including the ones waiting for the engine."""
    stale = timezone.now() - dt.timedelta(seconds=older_than_seconds)
    return [
        one
        for one in Translation.objects.filter(state=QUEUED, created__lt=stale)
        if not task_waiting_for(one)
    ]


def task_waiting_for(run_row) -> bool:
    try:
        from procrastinate.contrib.django.models import ProcrastinateJob

        return ProcrastinateJob.objects.filter(
            task_name="translate_lines",
            status__in=("todo", "doing"),
            args__translation_id=str(run_row.pk),
        ).exists()
    except Exception:  # noqa: BLE001 - the table is the queue's, not the app's
        return True


# The windows --------------------------------------------------------------------------


def numbered(transcript) -> list[prompts.Line]:
    """Every line of the Transcript with the words as spoken, numbered from
    1, so a window's numbers and its context lines' are one scheme."""
    return prompts.lines_of(transcript, spoken=True)


def window_of(lines: list[prompts.Line], asked_here: list[prompts.Line]) -> dict:
    """One window: the lines asked for, and up to CONTEXT_LINES lines either
    side of them for the sentence to read whole."""
    by_index = {one.segment_id: index for index, one in enumerate(lines)}
    first = by_index[asked_here[0].segment_id]
    last = by_index[asked_here[-1].segment_id]
    inside = {one.segment_id for one in asked_here}
    before = [
        one
        for one in lines[max(0, first - CONTEXT_LINES) : first]
        if one.segment_id not in inside
    ]
    after = [
        one
        for one in lines[last + 1 : last + 1 + CONTEXT_LINES]
        if one.segment_id not in inside
    ]
    return {"asked": asked_here, "context": before + after}


def windows(
    lines: list[prompts.Line], asked_ids: set, budget: int, most: int = 0
) -> list[dict]:
    """The windows over the lines to write, each within the budget and of
    `most` lines at most (0 for any number), each carrying up to
    CONTEXT_LINES lines either side for the sentence to read whole. A window
    is {"asked": [Line], "context": [Line]}."""
    wanted_lines = [one for one in lines if one.segment_id in asked_ids]
    if not wanted_lines:
        return []
    out = []
    for start, end in assistant.digest_windows(wanted_lines, budget):
        for part in in_parts(wanted_lines[start:end], most):
            out.append(window_of(lines, part))
    return out


def in_parts(asked_here: list, most: int) -> list[list]:
    """The lines in as few parts of `most` at most as hold them, the parts
    even, so the last is never a stray line or two."""
    if most <= 0 or len(asked_here) <= most:
        return [asked_here]
    count = -(-len(asked_here) // most)
    size, spare = divmod(len(asked_here), count)
    parts, at = [], 0
    for index in range(count):
        step = size + (1 if index < spare else 0)
        parts.append(asked_here[at : at + step])
        at += step
    return parts


def answer_room(asked_here: list[prompts.Line]) -> int:
    """The cap on a window's answer: twice each line's words and the answer's
    wrapping of it, with a floor. Before v1.256.0 the wrapping was not
    counted, and a window of short lines had its answer cut off before the
    end, twice over, so a long Recording finished with lines left out."""
    return max(
        ANSWER_FLOOR_TOKENS,
        sum(2 * prompts.tokens(one.text) + WRAP_TOKENS for one in asked_here),
    )


def window_input(window: dict, language_of: dict) -> str:
    """The user message: the lines in order, each with its language, the
    context lines marked as such."""
    rows = sorted(window["asked"] + window["context"], key=lambda one: one.number)
    inside = {one.segment_id for one in window["asked"]}
    out = []
    for line in rows:
        label = f" {line.speaker}:" if line.speaker.strip() else ""
        code = language_of.get(line.segment_id, "")
        tag = f" ({code})" if code else ""
        mark = "" if line.segment_id in inside else " (context, do not answer)"
        out.append(
            f"[{line.number}]{tag}{mark} {prompts.clock(line.start)}{label} "
            f"{line.text}".rstrip()
        )
    return "\n".join(out)


def sort_answer(
    raw,
    window: dict,
    *,
    cut: bool = False,
    alone: bool = False,
    plain: frozenset = frozenset(),
) -> tuple[dict, dict]:
    """The answer's lines that pass the checks, and why each other line asked
    for was left: ({segment_id: english}, {segment_id: reason}). A line
    passes with a number from this window's asked lines and an English that
    is a non-empty string, not absurdly long, and not the words as spoken
    handed back (v1.320.3). `cut` says the answer ran out of room, which is
    then why a line it never reached is missing. `alone` says the line was
    asked for by itself: an English the same as its words is then taken as
    it comes, since a name or a line already in English reads so. `plain`
    holds the lines labelled English (v1.320.4, where every line is sent):
    the same is true of them from the first answer."""
    by_number = {one.number: one for one in window["asked"]}
    kept: dict = {}
    left: dict = {}
    for one in raw if isinstance(raw, list) else []:
        if not isinstance(one, dict):
            continue
        number = one.get("n")
        if not isinstance(number, int) or number not in by_number:
            continue
        source = by_number[number]
        if source.segment_id in kept:
            continue
        english = one.get("english")
        if not isinstance(english, str) or not english.strip():
            left[source.segment_id] = EMPTY
            continue
        if len(english) > LONGEST_RATIO * len(source.text) + 40:
            left[source.segment_id] = TOO_LONG
            continue
        expected = alone or source.segment_id in plain
        if not expected and handed_back(source.text, english):
            left[source.segment_id] = SAME
            continue
        kept[source.segment_id] = english.strip()
        left.pop(source.segment_id, None)
    for source in window["asked"]:
        if source.segment_id not in kept and source.segment_id not in left:
            left[source.segment_id] = CUT if cut else SKIPPED
    return kept, left


def keep_lines(raw, window: dict) -> dict:
    """The answer's lines that pass the checks, {segment_id: english}."""
    return sort_answer(raw, window)[0]


def _write(transcript, kept: dict, sources: dict) -> int:
    """The window's English written under the transcript's row lock, each
    line only while its words are still the ones the English came from."""
    from core.jobs import Segment, Transcript

    written = 0
    with transaction.atomic():
        Transcript.objects.select_for_update().get(pk=transcript.pk)
        for segment_id, english in kept.items():
            source = sources.get(segment_id, "")
            written += Segment.objects.filter(
                pk=segment_id, transcript=transcript, text=source
            ).update(english=english, english_of=signature(source))
    return written


def reopen(transcript) -> int:
    """The lines whose English is the words as spoken handed back, which the
    check took as English before v1.320.3, set back to waiting under the
    transcript's row lock: what a run queued by the upgrade does first, once
    the engine is there to ask. They read the same meanwhile, the two texts
    being one. How many."""
    from core.jobs import Segment, Transcript

    with transaction.atomic():
        Transcript.objects.select_for_update().get(pk=transcript.pk)
        rows = transcript.segments.filter(same_as_other_side=False).exclude(english="")
        found = [
            one.pk
            for one in rows
            if not is_english(one) and handed_back(one.text, one.english)
        ]
        if found:
            Segment.objects.filter(pk__in=found).update(english="", english_of="")
    return len(found)


def _budget() -> int:
    """A window's budget in tokens: the Digest's setting, held under a share
    of the engine's window so the answer, about as long again, fits."""
    return max(
        ANSWER_FLOOR_TOKENS,
        min(settings_store.digest_window_tokens(), assistant.window() // WINDOW_SHARE),
    )


def why_left(still: list, why: dict) -> dict:
    """The lines still to write, counted by why each was last left out:
    {reason: count}. A line the run never asked for (the engine failed first,
    or the words changed under it) counts as not reached."""
    counted: dict = {}
    for one in still:
        reason = why.get(one.pk, NOT_REACHED)
        counted[reason] = counted.get(reason, 0) + 1
    return counted


# The run ------------------------------------------------------------------------------


def run(translation_id, attempt: int = 1) -> None:
    """One run: the lines to write, in windows, each a call; the English
    written as each window lands. The engine away leaves the row queued for
    the sweep. One audit row for the run, counts only."""
    run_row = (
        Translation.objects.filter(pk=translation_id)
        .select_related("transcript", "transcript__recording")
        .first()
    )
    if run_row is None:
        if attempt == 1:
            from core import tasks

            tasks.translate_lines.configure(
                schedule_in={"seconds": assistant.QUEUE_GRACE_SECONDS}
            ).defer(translation_id=str(translation_id), attempt=attempt + 1)
        return
    if run_row.state not in (QUEUED, RUNNING):
        return
    transcript = run_row.transcript
    recording = transcript.recording
    if not engine.is_reachable():
        # Waits, as Summaries tonight does: the sweep queues it again every
        # minute once the engine answers the minute check.
        if run_row.reason_class != ENGINE_AWAY:
            run_row.reason_class = ENGINE_AWAY
            run_row.save(update_fields=["reason_class"])
        return

    started = time.monotonic()
    ground = PromptTemplate.named(PromptTemplate.GROUND_RULES)
    template = PromptTemplate.named(PromptTemplate.TRANSLATION)
    templates_line = f"ground-rules v{ground.version}; Translation v{template.version}"
    run_row.state = RUNNING
    run_row.reason_class = ""
    run_row.started_at = timezone.now()
    run_row.expectation = expectation.started(run_row.expectation)
    run_row.save(update_fields=["state", "reason_class", "started_at", "expectation"])

    usage = {"input_tokens": 0, "output_tokens": 0}
    model = ""
    calls = 0
    written = 0
    lost = 0
    cut = 0
    passes = 0
    # Lines handed back as spoken (v1.320.3): how many answers did so in a
    # window, how many were taken as they came when asked for alone, and how
    # many a run queued by the upgrade opened again. Counts for the audit row.
    handed = 0
    taken_alone = 0
    reopened = 0
    # Whether every line is sent (v1.320.4), and how many of the lines sent
    # were labelled English. For the audit row too.
    every = False
    sent_plain = 0
    # Why each line still to write was last left out; counts reach the row.
    why: dict = {}
    try:
        if not offered():
            raise engine.Problem(engine.ERROR, "the AI assistant is off")
        if run_row.how in (MENDED, EVERY_LINE):
            if run_row.how == MENDED:
                reopened = reopen(transcript)
            # The row a run's queueing writes, which the upgrade could not.
            audit.write(
                audit.Category.RECORDINGS,
                "Translation queued",
                actor=None,
                object_type="recording",
                object_id=recording.pk,
                object_label=recording.original_filename,
                how=run_row.how,
                lines=reopened if run_row.how == MENDED else len(to_do(transcript)),
            )
        # Every line is sent, under the language chosen in the box (v1.320.4).
        every = every_line(transcript)
        chosen = (recording.spoken_language or "").strip().lower()
        system = prompts.system_message(
            ground.text, template.text, prompts.TRANSLATION_FORMAT
        )
        limit = assistant.time_limit(FEATURE)
        budget = _budget()
        # Three passes (v1.256.0; two of the same size before): every line,
        # then what the first pass left in small windows (an answer cut off,
        # a missing number, a rejected English, a lost window, a line handed
        # back as spoken), then what is still left a line at a time, when it
        # is only a few.
        for most in PASSES:
            todo = to_do(transcript)
            if not todo:
                break
            if most == 1 and len(todo) > ALONE_AT_MOST:
                # With many left, only the lines handed back as spoken are
                # asked for alone (v1.320.3): that ask settles each of them,
                # as English or as a line that reads the same in English.
                todo = [one for one in todo if why.get(one.pk) == SAME]
                if not todo:
                    break
            passes += 1
            lines = numbered(transcript)
            language_of = {one.pk: one.language for one in todo}
            # The lines labelled English: an English the same as their words
            # is what is expected of them, so it is taken at the first answer.
            plain = frozenset(one.pk for one in todo if is_english(one))
            if every:
                # Told a line is English, the engine gives it back whatever
                # it holds; told the language chosen, it writes English for
                # the part that is not and leaves the rest as it was.
                language_of = {one.segment_id: chosen for one in lines}
            sources = {one.pk: one.text for one in todo}
            spans = windows(lines, set(sources), budget, most)
            if passes == 1:
                sent_plain = len(plain)
                run_row.windows = len(spans)
                run_row.lines = len(todo)
                run_row.save(update_fields=["windows", "lines"])
            while spans:
                window = spans.pop(0)
                user = window_input(window, language_of)
                answer_cap = answer_room(window["asked"])
                if not prompts.fits(
                    system, user, answer_cap=answer_cap, window=assistant.window()
                ):
                    if len(window["asked"]) == 1:
                        raise engine.Problem(engine.TOO_LONG, "a line is too long")
                    # Too much for the engine's window with its answer: the
                    # window goes as two halves instead of failing the run.
                    half = len(window["asked"]) // 2
                    spans[:0] = [
                        window_of(lines, window["asked"][:half]),
                        window_of(lines, window["asked"][half:]),
                    ]
                    if passes == 1:
                        run_row.windows += 1
                        run_row.save(update_fields=["windows"])
                    continue
                answer = engine.complete(
                    assistant._messages(system, user),
                    max_completion_tokens=answer_cap,
                    thinking=False,
                    timeout=limit,
                    schema=prompts.translation_schema(),
                    **assistant.SUGGESTION_SAMPLING,
                )
                calls += 1
                model = answer.get("model", "") or model
                usage["input_tokens"] += answer.get("input_tokens", 0)
                usage["output_tokens"] += answer.get("output_tokens", 0)
                # An answer that ran out of room is kept as far as its last
                # whole line; the lines after it go to the next pass.
                cut_here = answer.get("finish_reason") == "length"
                cut += cut_here
                unreadable = False
                try:
                    try:
                        parsed = json.loads(answer["text"])
                    except ValueError:
                        parsed = json.loads(prompts.salvage_json(answer["text"]))
                    raw = parsed.get("lines", [])
                except (ValueError, AttributeError):
                    # One unreadable window is a lost window, not a lost run.
                    lost += 1
                    unreadable = True
                    log.warning(
                        "translation for %s: a window's answer was unreadable",
                        transcript.pk,
                    )
                    raw = []
                alone = most == 1
                kept, left = sort_answer(
                    raw, window, cut=cut_here, alone=alone, plain=plain
                )
                if unreadable:
                    left = {one: UNREADABLE for one in left}
                handed += sum(1 for reason in left.values() if reason == SAME)
                if alone:
                    taken_alone += sum(
                        1
                        for one, english in kept.items()
                        if handed_back(sources.get(one, ""), english)
                    )
                written += _write(transcript, kept, sources)
                why.update(left)
                # Every window moves the count the pages show, in every pass.
                run_row.lines_written = written
                if passes == 1:
                    run_row.windows_done += 1
                run_row.save(update_fields=["windows_done", "lines_written"])
        still = to_do(transcript)
        missing = len(still)
        run_row.lines_written = written
        run_row.lines_missing = missing
        run_row.left_why = why_left(still, why)
        run_row.state = DONE
        run_row.reason_class = LINES_MISSING if missing else ""
        run_row.finished_at = timezone.now()
        run_row.save()
        if written:
            # The English changes what a Reading holds (Phase 9 chapter 6,
            # v1.163.0): the share is counted again at the next draw.
            from core import one_reading

            one_reading.changed(transcript)
        assistant._record(
            FEATURE,
            recording,
            actor=run_row.asked_by,
            templates=templates_line,
            model=model,
            usage=usage,
            started=started,
            outcome="ok",
            windows=calls,
            lines=run_row.lines,
            written=written,
            missing=missing,
            lost=lost,
            cut=cut,
            passes=passes,
            left_why=run_row.left_why,
            handed_back=handed,
            taken_alone=taken_alone,
            reopened=reopened,
            every_line=every,
            labelled_english=sent_plain,
            how=run_row.how,
            **expectation.for_audit(run_row.expectation),
        )
    except engine.Problem as problem:
        still = to_do(transcript)
        run_row.lines_written = written
        run_row.lines_missing = len(still)
        run_row.left_why = why_left(still, why)
        run_row.state = FAILED
        run_row.reason_class = problem.reason
        run_row.finished_at = timezone.now()
        run_row.save()
        assistant._record(
            FEATURE,
            recording,
            actor=run_row.asked_by,
            templates=templates_line,
            model=model,
            usage=usage,
            started=started,
            outcome=problem.reason,
            reason=problem.reason,
            windows=calls,
            lines=run_row.lines,
            written=written,
            missing=run_row.lines_missing,
            lost=lost,
            cut=cut,
            passes=passes,
            handed_back=handed,
            taken_alone=taken_alone,
            reopened=reopened,
            every_line=every,
            labelled_english=sent_plain,
            how=run_row.how,
        )
    finally:
        # The batch mail waited for this (ADR 0026); whatever happened, it
        # may go now.
        try:
            from core import mail

            mail.note_batch_progress(recording)
        except Exception:  # noqa: BLE001 - the mail is never the run's failure
            log.exception("translation for %s: the batch mail", transcript.pk)


# The words on the pages ---------------------------------------------------------------


def words(transcript, brief: bool = False) -> tuple[str, str]:
    """What the head, a row and Home say about the English, in Vision's
    family of words; nothing for a Transcript that is not the engine's to
    translate. `brief` is the row's one or two words."""
    if transcript is None or not by_engine(transcript):
        return "", ""
    run_row = latest(transcript)
    if run_row is None:
        if awaits_any(transcript) and offered():
            return "English to follow", "warn"
        return "", ""
    if run_row.state == QUEUED:
        if (
            run_row.reason_class == ENGINE_AWAY
            and timezone.now() - run_row.created > ALL_NIGHT
        ):
            return (
                "English not written: the engine was away all night",
                "danger",
            )
        return "English to follow", "warn"
    if run_row.state == RUNNING:
        # The percentage (v1.256.0; "English, 3 of 7" windows before): the
        # lines written of the lines to write, moving as each answer lands.
        said = f"English, {percent(run_row)}%"
        if not brief:
            seconds, measured = expectation.expect(
                FEATURE, int((run_row.expectation or {}).get("size_tokens") or 0)
            )
            said += " · " + expectation.words(seconds, measured)
        return said, "warn"
    if run_row.lines_missing:
        # Done or stopped with lines left: how many, here; why, and the
        # button to try them again, in the strip beside it (`left_out`).
        count = run_row.lines_missing
        lines = "line" if count == 1 else "lines"
        return f"English for {count} {lines} not written", "danger"
    if run_row.state == DONE:
        fresh = run_row.finished_at and (
            timezone.now() - run_row.finished_at < READY_SHOWS_FOR
        )
        if fresh:
            return ("" if brief else "English ready"), "ok"
        return "", ""
    why = assistant.what_to_say(run_row.reason_class)
    return f"English not written: {why}", "danger"


def percent(run_row) -> int:
    """How far a run is, as a whole number: the lines whose English is
    written of the lines it has to write. Never 100 while it works; the
    page says Ready then, not a figure."""
    if run_row is None or not run_row.lines:
        return 0
    return max(0, min(99, run_row.lines_written * 100 // run_row.lines))


def progress(transcript) -> dict:
    """A live run as a row shows it beside its pill (v1.256.0): the
    percentage for the bar and the count in words; nothing when no run is
    queued or working."""
    run_row = latest(transcript)
    if run_row is None or run_row.state not in (QUEUED, RUNNING):
        return {}
    if run_row.state == QUEUED:
        waiting = (
            "waiting for the language model"
            if run_row.reason_class == ENGINE_AWAY
            else "waiting its turn"
        )
        return {"working": False, "percent": 0, "count": waiting}
    return {
        "working": True,
        "percent": percent(run_row),
        "count": f"{run_row.lines_written:,} of {run_row.lines:,} lines",
    }


# What the strip says of each reason: for a single line left, for one line
# among others, and for several; the count goes where the braces are.
WHY_WORDS = {
    SKIPPED: (
        "it left it out of its answers",
        "{n} it left out of its answers",
        "{n} it left out of its answers",
    ),
    EMPTY: (
        "it gave nothing for it",
        "for {n} it gave nothing",
        "for {n} it gave nothing",
    ),
    TOO_LONG: (
        "it gave far too much for it to be a translation",
        "for {n} it gave far too much to be a translation",
        "for {n} it gave far too much to be a translation",
    ),
    CUT: (
        "its answers stopped short of it",
        "{n} its answers stopped short of",
        "{n} its answers stopped short of",
    ),
    UNREADABLE: (
        "it was in answers that could not be read",
        "{n} was in answers that could not be read",
        "{n} were in answers that could not be read",
    ),
    NOT_REACHED: (
        "the run did not reach it",
        "{n} the run did not reach",
        "{n} the run did not reach",
    ),
}


def why_words(left_why: dict, count: int) -> str:
    """The reasons in a sentence's tail: "2 it left out of its answers, and
    for 1 it gave nothing". Empty for a run from before reasons were kept."""
    found = [
        (reason, (left_why or {}).get(reason, 0))
        for reason in WHY_WORDS
        if (left_why or {}).get(reason, 0)
    ]
    if not found:
        return ""
    if count == 1 and len(found) == 1:
        return WHY_WORDS[found[0][0]][0]
    said = [
        WHY_WORDS[reason][1 if number == 1 else 2].format(n=f"{number:,}")
        for reason, number in found
    ]
    if len(said) == 1:
        return said[0]
    return ", ".join(said[:-1]) + ", and " + said[-1]


def left_out(transcript) -> dict:
    """The strip over a Transcript whose latest run ended with lines left
    (v1.256.0): how many, why in plain words, and how many are written.
    Nothing while a run waits or works, or when every line is written.
    Counts and fixed words only."""
    if transcript is None or not by_engine(transcript):
        return {}
    run_row = latest(transcript)
    if run_row is None or run_row.state not in (DONE, FAILED):
        return {}
    count = run_row.lines_missing
    if not count:
        return {}
    one = count == 1
    them = "it" if one else "them"
    if run_row.state == FAILED:
        why = (
            f"The run stopped before reaching {them}. "
            f"{assistant.what_to_say(run_row.reason_class)}"
        )
    else:
        listed = why_words(run_row.left_why, count)
        times = "three times" if count <= ALONE_AT_MOST else "twice"
        if listed:
            why = f"The language model was asked for {them} {times}: {listed}."
        elif one:
            why = "It was left out of the language model's answers."
        else:
            why = "They were left out of the language model's answers."
    rows = transcript.segments.filter(same_as_other_side=False)
    every = every_line(transcript)
    written = sum(1 for row in rows if row.english and not awaits(row, every))
    if not written:
        others = ""
    elif written == 1:
        others = "The other line is written."
    else:
        others = f"The other {written:,} lines are written."
    return {
        "count": count,
        "head": "1 line has no English."
        if one
        else f"{count:,} lines have no English.",
        "why": why,
        "marked": (
            "It reads as spoken below and is marked"
            if one
            else "They read as spoken below and are marked"
        ),
        "others": others,
        "may_try": offered(),
    }


def state_json(transcript) -> dict:
    """What the page polls for: the words and where the run stands."""
    said, tone = words(transcript)
    run_row = latest(transcript)
    working = bool(run_row and run_row.state == RUNNING)
    return {
        "words": said,
        "tone": tone,
        "state": run_row.state if run_row else "",
        "windows": run_row.windows if run_row else 0,
        "done": run_row.windows_done if run_row else 0,
        "missing": run_row.lines_missing if run_row else 0,
        "pending": pending(transcript),
        # Whether a line labelled English waits for its English too (v1.320.4).
        "every": every_line(transcript),
        # The percentage and the count behind it (v1.256.0), while it works.
        "working": working,
        "percent": percent(run_row) if working else 0,
        "written": run_row.lines_written if run_row else 0,
        "lines": run_row.lines if run_row else 0,
        # The strip when the latest run ended with lines left, else nothing.
        "left": left_out(transcript) or None,
    }


def case_state(case) -> dict:
    """What a Case's Recordings tab asks for every few seconds while a row's
    English is on its way (v1.256.0): each Recording with a run queued or
    working, by its id, with the row's words, the bar and the count."""
    rows = {}
    live_runs = (
        live()
        .filter(transcript__recording__case=case)
        .select_related("transcript", "transcript__recording")
    )
    for run_row in live_runs:
        transcript = run_row.transcript
        said, tone = words(transcript, brief=True)
        rows[str(transcript.recording_id)] = {
            "words": said,
            "tone": tone,
            **progress(transcript),
        }
    return {"rows": rows}


def mail_line(recordings) -> str:
    """The Batch-finished mail's line about the English, when any Recording
    had it written or waiting."""
    counted = 0
    written = 0
    for one in recordings:
        transcript = getattr(one, "transcript", None)
        if transcript is None or not by_engine(transcript):
            continue
        counted += 1
        if not awaits_any(transcript):
            written += 1
    if not counted:
        return ""
    if written == counted:
        return (
            "The English was written from the words as spoken for "
            f"{'the recording' if counted == 1 else f'all {counted} recordings'}."
        )
    return (
        f"The English was written from the words as spoken for {written} of "
        f"{counted} recordings; the rest read in the language spoken."
    )

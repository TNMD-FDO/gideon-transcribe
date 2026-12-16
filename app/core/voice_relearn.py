"""Listen again (Phase 5 chapter 2, "The voice listens again after a
correction", v1.283.0; ADR 0021 noted 2026-12-15).

Until this release a Person's Voice print was taught at one moment only,
when a whole unnamed Speaker took the name, from the print the Speaker
check had kept for that label: a print of the lines as the engine grouped
them. A line given to somebody else afterwards taught nothing, so a label
that held two people taught a blend of both and no correction mended it.

Now, whenever a person moves lines between Speakers on a recording in a
Case where the voice listens and Remember voices across a case is on, the
voice step is asked again for the lines the touched Speakers hold now, and
nobody else's. Each one's print on the recording is made again: a named
Speaker's share of their Person's print is replaced, an unnamed Speaker's
kept label print likewise, and a share that can no longer be made (too
little voice, or the voice unable to listen after four tries) is set aside
rather than kept, since it was learnt from lines a person has since given
to somebody else.

A quarter of a minute after the last change, so a run of corrections is
heard once; one listening at a time for a recording; outside the Queue.
The Transcript holds the names waiting and what the last listening did, as
words and counts, never a vector. Nothing is logged but counts.
"""

from __future__ import annotations

import datetime as dt
import logging

from django.db import transaction
from django.utils import timezone

from core import audit

log = logging.getLogger(__name__)

WAITING, LISTENING, DONE, FAILED = "waiting", "listening", "done", "failed"
# The voice listens this long after the last change, so a run of corrections
# is heard once.
SETTLE_SECONDS = 15
# A request the service cannot answer is tried this often, this far apart.
TRIES = 4
RETRY_SECONDS = 60
# The page's line stays this long after a listening ended; a failure stays
# until it is tried again.
SHOWN_MINUTES = 10
# A listening still marked as going after this long lost its worker.
LOST_SECONDS = 900
TASK = "listen_again"


def wanted(recording) -> bool:
    """Whether a correction on this recording is listened to: in a Case,
    the Admin's switch on, and the voice listening on the recording's type
    (the Speaker check on, the type under Voices help the check)."""
    from core import speaker_check, voice_prints, voices

    return bool(
        recording is not None
        and recording.case_id is not None
        and voice_prints.on()
        and speaker_check.on()
        and voices.on_for(recording)
    )


def _now() -> str:
    return timezone.now().isoformat(timespec="seconds")


def _since(stamp: str) -> float:
    try:
        return (timezone.now() - dt.datetime.fromisoformat(stamp)).total_seconds()
    except (TypeError, ValueError):
        return 1e9


def _clean(names) -> list[str]:
    from core import call_system

    out: list[str] = []
    for one in names or []:
        one = (one or "").strip()
        if one and not call_system.is_system(one) and one not in out:
            out.append(one)
    return out


def _defer(transcript_id, seconds: int) -> None:
    from core import tasks

    def send():
        tasks.listen_again.configure(schedule_in={"seconds": max(1, seconds)}).defer(
            transcript_id=str(transcript_id)
        )

    transaction.on_commit(send)


def ask(transcript, names, *, by=None) -> bool:
    """A person moved lines between these Speakers: the voice is to listen
    again for them. Names already waiting are joined; a listening under way
    is followed by another for the names asked meanwhile. True when the
    names were taken."""
    from core.jobs import Transcript

    names = _clean(names)
    if not names or transcript is None or not wanted(transcript.recording):
        return False
    with transaction.atomic():
        row = Transcript.objects.select_for_update().get(pk=transcript.pk)
        state = dict(row.voices_again or {})
        who = getattr(by, "username", "") or state.get("by", "")
        if state.get("state") == WAITING:
            state["names"] = _clean(list(state.get("names") or []) + names)
            state["asked"] = _now()
            state["by"] = who
        elif state.get("state") == LISTENING:
            state["more"] = _clean(list(state.get("more") or []) + names)
            state["asked"] = _now()
            state["more_by"] = who
        else:
            state = {
                "state": WAITING,
                "names": names,
                "asked": _now(),
                "by": who,
                "tries": 0,
            }
            _defer(row.pk, SETTLE_SECONDS)
        row.voices_again = state
        row.save(update_fields=["voices_again"])
    transcript.voices_again = state
    return True


def follow(transcript, was: str, now: str) -> None:
    """A Speaker waiting to be listened to took another name: the names
    waiting follow it."""
    from core.jobs import Transcript

    if not was or not now or was == now or transcript is None:
        return
    if not (getattr(transcript, "voices_again", None) or {}):
        return
    with transaction.atomic():
        row = Transcript.objects.select_for_update().get(pk=transcript.pk)
        state = dict(row.voices_again or {})
        if state.get("state") not in (WAITING, LISTENING):
            return
        changed = False
        for key in ("names", "more"):
            held = list(state.get(key) or [])
            if was in held:
                state[key] = _clean([now if one == was else one for one in held])
                changed = True
        if changed:
            row.voices_again = state
            row.save(update_fields=["voices_again"])
            transcript.voices_again = state


def again(transcript, *, by=None) -> bool:
    """Listen again, pressed after the voice could not: the same Speakers
    are asked for once more."""
    state = dict(transcript.voices_again or {})
    if state.get("state") != FAILED:
        return False
    return ask(transcript, state.get("names") or [], by=by)


# The listening ------------------------------------------------------------------------


def _prints_now(transcript, names: list[str]) -> tuple[dict, dict, dict]:
    """The touched Speakers' prints on this recording from the lines they
    hold now: {name: {"vector", "lines", "seconds"}}, each line's closeness
    to its own Speaker's print, and the service's cost. Raises
    voices.Unavailable when the service cannot answer."""
    from core import voice_prints, voices

    try:
        answer = voices.ask(transcript, only=set(names))
    except voices.NothingToRead:
        return {}, {}, {}
    judge = voices.Judge(
        transcript, answer["stretches"], voices.floor_for(transcript.recording)
    )
    fits: dict[int, float | None] = {}
    for sid in judge.stretches:
        try:
            pk = int(sid)
        except (TypeError, ValueError):
            continue
        own = judge.name_of(sid)
        fits[pk] = judge.cos_to(sid, own) if own else None
    return voice_prints.label_prints(judge), fits, answer.get("cost") or {}


def _home(transcript):
    """The run that keeps the labels' prints: the newest that has any, else
    the newest run; None on a recording that has had no run."""
    return (
        transcript.speaker_checks.exclude(prints={}).order_by("-created").first()
        or transcript.speaker_checks.order_by("-created").first()
    )


def _drop_kept(transcript, name: str) -> None:
    """A label's kept print is taken from every run that holds one."""
    for check in transcript.speaker_checks.exclude(prints={}):
        prints = dict(check.prints or {})
        if name in prints:
            del prints[name]
            check.prints = prints
            check.save(update_fields=["prints"])


def _land(transcript, names: list[str], made: dict, *, by: str) -> dict:
    """What a listening did, Speaker by Speaker: {"learnt", "kept", "later",
    "too_little", "set_aside"}, each a list of names."""
    from core import people, voice_prints
    from core.assistant import _is_a_label

    recording = transcript.recording
    told: dict[str, list[str]] = {
        "learnt": [],
        "kept": [],
        "later": [],
        "too_little": [],
        "set_aside": [],
    }
    home = _home(transcript)
    for name in names:
        holds = transcript.segments.filter(
            speaker=name, same_as_other_side=False
        ).exists()
        fresh = made.get(name)
        _drop_kept(transcript, name)
        if fresh and home is not None:
            home.refresh_from_db(fields=["prints"])
            prints = dict(home.prints or {})
            prints[name] = fresh
            home.prints = prints
            home.save(update_fields=["prints"])
        person = None if _is_a_label(name) else people.find(recording.case, name)
        if person is None:
            if fresh:
                told["kept" if home is not None else "later"].append(name)
            elif holds:
                told["too_little"].append(name)
            continue
        if fresh:
            voice_prints.learn_again(recording, person, fresh, by=by)
            told["learnt"].append(person.name)
        elif voice_prints.forget_recording(recording, person.name):
            if holds:
                told["set_aside"].append(person.name)
        elif holds:
            told["too_little"].append(person.name)
    return told


def _give_up(transcript, names: list[str]) -> dict:
    """The voice could not listen: what was kept of the touched Speakers
    from this recording is set aside, so nothing a person has said is wrong
    stays in a voice."""
    from core import people, voice_prints
    from core.assistant import _is_a_label

    recording = transcript.recording
    aside: list[str] = []
    for name in names:
        _drop_kept(transcript, name)
        if _is_a_label(name):
            continue
        person = people.find(recording.case, name)
        if person is not None and voice_prints.forget_recording(recording, name):
            aside.append(person.name)
    return {"set_aside": aside}


def _row(transcript, event: str, *, outcome=None, **details) -> None:
    recording = transcript.recording
    audit.write(
        audit.Category.RECORDINGS,
        event,
        system="voices",
        **({"outcome": outcome} if outcome else {}),
        affected_user=recording.user,
        object_type="recording",
        object_id=recording.pk,
        object_label=recording.original_filename,
        **details,
    )


def run(transcript_id) -> str:
    """One listening for one Transcript. Returns the state it left."""
    from core import speaker_check, voice_prints, voices
    from core.jobs import Segment, Transcript
    from core.viewer import being_replaced

    with transaction.atomic():
        row = (
            Transcript.objects.select_for_update(of=("self",))
            .filter(pk=transcript_id)
            .select_related("recording")
            .first()
        )
        if row is None:
            return ""
        state = dict(row.voices_again or {})
        if state.get("state") != WAITING:
            return state.get("state", "")
        waited = _since(state.get("asked", ""))
        if waited < SETTLE_SECONDS and not state.get("tries"):
            # Asked again since this task was sent: wait out the quarter minute.
            _defer(row.pk, int(SETTLE_SECONDS - waited) + 1)
            return WAITING
        state["state"] = LISTENING
        state["started"] = _now()
        row.voices_again = state
        row.save(update_fields=["voices_again"])
    transcript = row
    recording = transcript.recording
    names = _clean(state.get("names"))
    if not wanted(recording) or being_replaced(recording) or not names:
        # The switch went off, or the transcript is being replaced: nothing
        # is kept of the ask.
        Transcript.objects.filter(pk=transcript.pk).update(voices_again={})
        return ""
    started = timezone.now()
    try:
        made, fits, cost = _prints_now(transcript, names)
    except voices.Unavailable as why:
        log.warning(
            "listen again for %s: the voice could not listen (%s)", transcript.pk, why
        )
        return _retry_or_give_up(transcript, names, str(why))
    with transaction.atomic():
        row = Transcript.objects.select_for_update().get(pk=transcript.pk)
        state = dict(row.voices_again or {})
        told = _land(transcript, names, made, by=state.get("by", ""))
        if fits:
            rows = list(transcript.segments.filter(pk__in=list(fits)))
            for seg in rows:
                seg.voice_fit = fits.get(seg.pk)
            Segment.objects.bulk_update(rows, ["voice_fit"], batch_size=500)
        more = _clean(state.get("more"))
        state = {
            "state": DONE,
            "names": names,
            "told": told,
            "finished": _now(),
            "by": state.get("by", ""),
        }
        if more:
            # Lines moved while the voice was listening: once more, for those.
            state.update(
                {
                    "state": WAITING,
                    "names": more,
                    "asked": _now(),
                    "tries": 0,
                    "by": (row.voices_again or {}).get("more_by") or state["by"],
                }
            )
            _defer(row.pk, SETTLE_SECONDS)
        row.voices_again = state
        row.save(update_fields=["voices_again"])
    # The voices waiting are matched again against the Case's prints as they
    # stand now, as after a name (v1.144.1).
    home = transcript.speaker_checks.exclude(prints={}).order_by("-created").first()
    if home is not None and home.state == speaker_check.DONE:
        try:
            voice_prints.match(home)
        except Exception:  # noqa: BLE001 - a match is a proposal, never the name
            log.exception("listen again for %s: the matches failed", transcript.pk)
    voice_prints.settle(transcript)
    _row(
        transcript,
        "Voices listened to again",
        speakers=len(names),
        learnt=len(told["learnt"]),
        kept=len(told["kept"]) + len(told["later"]),
        too_little=len(told["too_little"]),
        set_aside=len(told["set_aside"]),
        seconds=round((timezone.now() - started).total_seconds(), 1),
        service_seconds=round(float(cost.get("seconds") or 0.0), 1),
    )
    return state["state"]


def _retry_or_give_up(transcript, names: list[str], why: str) -> str:
    from core.jobs import Transcript

    with transaction.atomic():
        row = Transcript.objects.select_for_update().get(pk=transcript.pk)
        state = dict(row.voices_again or {})
        tries = int(state.get("tries") or 0) + 1
        more = _clean(state.get("more"))
        if tries < TRIES:
            state.update(
                {
                    "state": WAITING,
                    "tries": tries,
                    "names": _clean(names + more),
                    "more": [],
                }
            )
            row.voices_again = state
            row.save(update_fields=["voices_again"])
            _defer(row.pk, RETRY_SECONDS)
            return WAITING
        everyone = _clean(names + more)
        told = _give_up(transcript, everyone)
        row.voices_again = {
            "state": FAILED,
            "names": everyone,
            "told": told,
            "finished": _now(),
            "by": state.get("by", ""),
        }
        row.save(update_fields=["voices_again"])
    _row(
        transcript,
        "Voices not listened to again",
        outcome=audit.Outcome.FAILURE,
        speakers=len(everyone),
        set_aside=len(told["set_aside"]),
        tries=tries,
        why=why[:80],
    )
    return FAILED


# The minute sweep ---------------------------------------------------------------------


def task_waiting_for(transcript) -> bool:
    """Whether a listen_again job for this Transcript is waiting or running;
    yes when the queue's table cannot be read, so nothing is sent twice on a
    guess."""
    try:
        from procrastinate.contrib.django.models import ProcrastinateJob

        return ProcrastinateJob.objects.filter(
            task_name=TASK,
            status__in=("todo", "doing"),
            args__transcript_id=str(transcript.pk),
        ).exists()
    except Exception:  # noqa: BLE001 - the table is the queue's, not the app's
        return True


def left_without_a_task() -> list:
    """The Transcripts whose listening has no task behind it: waiting past
    its time, or marked as going since before any request would have ended.
    The second is made waiting again here, counted as a try."""
    from core.jobs import Transcript

    out = []
    for row in Transcript.objects.filter(
        voices_again__state__in=[WAITING, LISTENING]
    ).select_related("recording"):
        state = dict(row.voices_again or {})
        if state.get("state") == WAITING:
            if _since(state.get("asked", "")) < SETTLE_SECONDS + RETRY_SECONDS + 60:
                continue
        elif _since(state.get("started", "")) < LOST_SECONDS:
            continue
        if task_waiting_for(row):
            continue
        if state.get("state") == LISTENING:
            state.update(
                {
                    "state": WAITING,
                    "tries": int(state.get("tries") or 0) + 1,
                    "names": _clean(
                        list(state.get("names") or []) + list(state.get("more") or [])
                    ),
                    "more": [],
                }
            )
            Transcript.objects.filter(pk=row.pk).update(voices_again=state)
        out.append(row)
    return out


# What the page says -------------------------------------------------------------------


def _and(names: list[str]) -> str:
    names = [one for one in names if one]
    if len(names) < 2:
        return "".join(names)
    return ", ".join(names[:-1]) + " and " + names[-1]


def told(transcript) -> dict:
    """The line under the Undo line: {"state", "words", "again"} or nothing.
    While the voice listens, who for; for ten minutes after, what it did
    with each Speaker; a failure until it is tried again."""
    state = dict(getattr(transcript, "voices_again", None) or {})
    kind = state.get("state")
    if kind in (WAITING, LISTENING):
        return {
            "state": "listening",
            "words": (
                f"The voice is listening again to {_and(state.get('names') or [])}, "
                "so what the case knows of their voices matches the lines "
                "they hold now."
            ),
            "again": False,
        }
    if kind not in (DONE, FAILED):
        return {}
    did = state.get("told") or {}
    if kind == FAILED:
        aside = did.get("set_aside") or []
        return {
            "state": "failed",
            "words": (
                "The voice could not listen again"
                + (
                    f", so what it had learnt here of {_and(aside)} was set "
                    "aside rather than kept wrong."
                    if aside
                    else "."
                )
            ),
            "again": True,
        }
    if _since(state.get("finished", "")) > SHOWN_MINUTES * 60:
        return {}
    said = []
    if did.get("learnt"):
        said.append(f"learnt {_and(did['learnt'])} afresh from this recording")
    if did.get("kept"):
        said.append(f"kept {_and(did['kept'])} for when they are named")
    if did.get("later"):
        said.append(f"will learn {_and(did['later'])} when they are named")
    if did.get("set_aside"):
        said.append(
            f"set aside what it had learnt here of {_and(did['set_aside'])}, "
            "who has too little voice left here"
        )
    words = "The voice listened again" + (
        ": it " + "; ".join(said) + "." if said else "."
    )
    for name in did.get("too_little") or []:
        words += f" Too little of {name}'s voice here to learn it."
    return {"state": "done", "words": words, "again": False}

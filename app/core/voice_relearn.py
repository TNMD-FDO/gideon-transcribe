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

Every name teaches a voice (v1.318.0; ADR 0021 noted 2026-12-28). The
listening no longer looks at the Recording's type or at whether the Speaker
check is on: it needs a Case and the switch, and nothing else. So a name
given on a body camera recording teaches the Person's print as one given on
a call always did. Two things are added on the same listening:

- **The whole recording, once.** For each Recording in a Case the voice
  step listens to every Speaker nobody's print is kept for: the Speakers
  not yet named get one kept vector each (on the Transcript where no run of
  the check keeps them), so the list that asks who a Speaker is can say who
  sounds alike on every type, and a named Person holding lines there with
  no share from it is taught. The Transcript is stamped when that is done.
- **The Catch-up.** Every minute, while the Queue is empty and nobody's own
  listening waits, the next Recording not yet stamped is listened to, one
  at a time. That is all the Catch-up is: after the upgrade, and after the
  switch is turned on, every Recording in a Case reads as not yet listened
  to. The Case keeps the counts, and one audit row says when it is done.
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


# A whole listening the voice could not make is tried again this much later.
WHOLE_AGAIN_HOURS = 6
# How many Recordings the Catch-up stamps in one minute when they need no
# listening at all (everything on them is already kept).
STAMPS_A_MINUTE = 200


def wanted(recording) -> bool:
    """Whether the voice listens on this recording: in a Case, with the
    Admin's switch on. Since v1.318.0 nothing else: not the Recording's
    type, and not whether the Speaker check is on."""
    from core import voice_prints

    return bool(
        recording is not None and recording.case_id is not None and voice_prints.on()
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
    """The run that keeps the labels' prints: the newest that has any.
    None where no run keeps any: the Transcript keeps them itself then
    (v1.318.0), so they do not hang on a run that may be made again."""
    return transcript.speaker_checks.exclude(prints={}).order_by("-created").first()


def _kept_on_transcript(transcript, change) -> None:
    """The Transcript's own kept prints, changed under its row's lock."""
    from core.jobs import Transcript

    row = Transcript.objects.select_for_update().get(pk=transcript.pk)
    kept = dict(row.kept_voices or {})
    prints = dict(kept.get("prints") or {})
    if change(prints) is False:
        return
    kept["prints"] = prints
    row.kept_voices = kept
    row.save(update_fields=["kept_voices"])
    transcript.kept_voices = kept


def _drop_kept(transcript, name: str) -> None:
    """A label's kept print is taken from every run that holds one, and
    from the Transcript."""
    for check in transcript.speaker_checks.exclude(prints={}):
        prints = dict(check.prints or {})
        if name in prints:
            del prints[name]
            check.prints = prints
            check.save(update_fields=["prints"])
    if name in ((transcript.kept_voices or {}).get("prints") or {}):
        _kept_on_transcript(
            transcript, lambda prints: prints.pop(name, None) is not None
        )


def _keep(transcript, home, name: str, fresh: dict) -> None:
    """A Speaker's print on this recording is kept: on the run that keeps
    the others, else on the Transcript."""
    if home is not None:
        home.refresh_from_db(fields=["prints"])
        prints = dict(home.prints or {})
        prints[name] = fresh
        home.prints = prints
        home.save(update_fields=["prints"])
        return
    _kept_on_transcript(transcript, lambda prints: prints.update({name: fresh}))


def _land(transcript, names: list[str], made: dict, *, by: str) -> dict:
    """What a listening did, Speaker by Speaker: {"learnt", "kept", "later",
    "too_little", "set_aside"}, each a list of names; and {"first": {name:
    recordings}} for a Person this recording taught for the first time, with
    how many recordings their print comes from now."""
    from core import people, voice_prints
    from core.assistant import _is_a_label

    recording = transcript.recording
    told: dict[str, list[str]] = {
        "learnt": [],
        "kept": [],
        "later": [],
        "too_little": [],
        "set_aside": [],
        "first": {},
    }
    home = _home(transcript)
    for name in names:
        holds = transcript.segments.filter(
            speaker=name, same_as_other_side=False
        ).exists()
        fresh = made.get(name)
        _drop_kept(transcript, name)
        if fresh:
            _keep(transcript, home, name, fresh)
        person = None if _is_a_label(name) else people.find(recording.case, name)
        if person is None:
            if fresh:
                told["kept"].append(name)
            elif holds:
                told["too_little"].append(name)
            continue
        if fresh:
            had = str(recording.pk) in ((person.voice_print or {}).get("parts") or {})
            voice_prints.learn_again(recording, person, fresh, by=by)
            told["learnt"].append(person.name)
            if not had:
                told["first"][person.name] = len(
                    (person.voice_print or {}).get("parts") or {}
                )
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
    from core import voice_prints, voices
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
        settles = not state.get("whole") or bool(state.get("by"))
        if settles and waited < SETTLE_SECONDS and not state.get("tries"):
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
        # What the landing kept on the Transcript is read back before the
        # row is saved, so the stamp below never writes over it.
        row.refresh_from_db(fields=["kept_voices"])
        if fits:
            rows = list(transcript.segments.filter(pk__in=list(fits)))
            for seg in rows:
                seg.voice_fit = fits.get(seg.pk)
            Segment.objects.bulk_update(rows, ["voice_fit"], batch_size=500)
        more = _clean(state.get("more"))
        whole = bool(state.get("whole"))
        state = {
            "state": DONE,
            "names": names,
            "told": told,
            "finished": _now(),
            "by": state.get("by", ""),
        }
        if whole:
            # The whole recording was listened to: stamped, so the Catch-up
            # passes it by. Quiet on the page when nobody asked.
            state["whole"] = True
            kept = dict(row.kept_voices or {})
            kept["heard"] = _now()
            kept.pop("failed", None)
            row.kept_voices = kept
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
        row.save(update_fields=["voices_again", "kept_voices"])
    # The voices waiting are matched again against the Case's prints as they
    # stand now, as after a name (v1.144.1); since v1.318.0 from whatever
    # keeps them, a run or the Transcript.
    transcript.refresh_from_db(fields=["kept_voices"])
    try:
        voice_prints.match_kept(transcript)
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
        **({"whole_recording": True} if whole else {}),
    )
    if whole:
        _counted(recording, learnt=len(told["learnt"]))
        # The next Recording waiting follows at once, not a minute later.
        try:
            catch_up()
        except Exception:  # noqa: BLE001 - the minute's sweep takes it up
            log.exception("the voices' catch-up did not go on")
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
        row.refresh_from_db(fields=["kept_voices"])
        row.voices_again = {
            "state": FAILED,
            "names": everyone,
            "told": told,
            "finished": _now(),
            "by": state.get("by", ""),
        }
        if state.get("whole"):
            # Nobody asked for this listening: the page says nothing unless
            # something was set aside, and the Catch-up tries again later.
            row.voices_again["whole"] = True
            kept = dict(row.kept_voices or {})
            kept["failed"] = _now()
            row.kept_voices = kept
        row.save(update_fields=["voices_again", "kept_voices"])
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


def _first_time(transcript, names: list[str]) -> tuple[str, int] | None:
    """The one named Person waiting whom this recording has not taught yet,
    and how many lines they hold here; None when the listening is a
    correction, or for more than one Speaker."""
    from core import people
    from core.assistant import _is_a_label

    if len(names) != 1 or _is_a_label(names[0]):
        return None
    recording = transcript.recording
    if recording.case_id is None:
        return None
    person = people.find(recording.case, names[0])
    if person is None:
        return None
    if str(recording.pk) in ((person.voice_print or {}).get("parts") or {}):
        return None
    lines = transcript.segments.filter(
        speaker=person.name, same_as_other_side=False
    ).count()
    return (person.name, lines) if lines else None


def told(transcript) -> dict:
    """The line under the Undo line: {"state", "words", "again"} or nothing.
    While the voice listens, who for; for ten minutes after, what it did
    with each Speaker; a failure until it is tried again."""
    state = dict(getattr(transcript, "voices_again", None) or {})
    kind = state.get("state")
    # The app's own listening to the whole recording, which nobody asked
    # for: the page says nothing of it, unless it had to set something aside.
    if (
        state.get("whole")
        and not state.get("by")
        and (kind != FAILED or not (state.get("told") or {}).get("set_aside"))
    ):
        return {}
    if kind in (WAITING, LISTENING):
        first = _first_time(transcript, state.get("names") or [])
        if first:
            name, lines = first
            return {
                "state": "listening",
                "words": (
                    f"The app is listening to {name}'s {lines} "
                    f"line{'' if lines == 1 else 's'} here, to learn their voice."
                ),
                "again": False,
            }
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
    first = did.get("first") or {}
    if (
        len(first) == 1
        and did.get("learnt") == list(first)
        and not any(did.get(key) for key in ("kept", "later", "set_aside"))
        and not did.get("too_little")
    ):
        # A name taught a voice here for the first time (v1.318.0).
        name, parts = next(iter(first.items()))
        return {
            "state": "done",
            "words": (
                f"{name}'s voice print now comes from {parts} "
                f"recording{'' if parts == 1 else 's'}."
            ),
            "again": False,
        }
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


# The whole recording, once, and the Catch-up (v1.318.0) ------------------------------


def heard(transcript) -> bool:
    """Whether the voice step has listened to the whole recording."""
    return bool((getattr(transcript, "kept_voices", None) or {}).get("heard"))


def _unheard_names(transcript) -> list[str]:
    """The Speakers of this recording nothing is kept for: a label with no
    kept print, and a named Person with no share from here. Left out: the
    Call system, and a Person whose voice was unlearnt and who has not been
    named since."""
    from core import people, voice_prints
    from core.assistant import _is_a_label

    recording = transcript.recording
    names = _clean(
        transcript.segments.filter(same_as_other_side=False)
        .exclude(speaker="")
        .values_list("speaker", flat=True)
        .distinct()
    )
    out = []
    for name in names:
        if _is_a_label(name):
            if voice_prints.print_of(transcript, name) is None:
                out.append(name)
            continue
        person = people.find(recording.case, name)
        if person is None:
            continue
        if person.voice_unlearnt_at is not None and not person.voice_print:
            continue
        if str(recording.pk) in ((person.voice_print or {}).get("parts") or {}):
            continue
        out.append(name)
    return out


def _stamp(transcript, why: str = "") -> None:
    from core.jobs import Transcript

    with transaction.atomic():
        row = Transcript.objects.select_for_update().get(pk=transcript.pk)
        kept = dict(row.kept_voices or {})
        kept["heard"] = _now()
        kept.pop("failed", None)
        if why:
            kept["why"] = why
        row.kept_voices = kept
        row.save(update_fields=["kept_voices"])
    transcript.kept_voices = kept


def ask_whole(transcript) -> str:
    """The voice step is to listen to the whole recording, once: every
    Speaker nothing is kept for. Returns "asked" when a listening was sent,
    "stamped" when there was nothing to listen to, "no_audio" when the
    prepared audio is no longer on disk, and "" when it is not wanted now."""
    from core.jobs import Transcript
    from core.viewer import being_replaced

    recording = transcript.recording
    if not wanted(recording) or being_replaced(recording) or heard(transcript):
        return ""
    if (transcript.voices_again or {}).get("state") in (WAITING, LISTENING):
        return ""
    names = _unheard_names(transcript)
    if not names:
        _stamp(transcript)
        _counted(recording)
        return "stamped"
    if any(not side.asr_path.exists() for side in recording.sides.all()):
        _stamp(transcript, "no_audio")
        _counted(recording, no_audio=1)
        return "no_audio"
    with transaction.atomic():
        row = Transcript.objects.select_for_update().get(pk=transcript.pk)
        if (row.voices_again or {}).get("state") in (WAITING, LISTENING):
            return ""
        row.voices_again = {
            "state": WAITING,
            "names": names,
            "asked": _now(),
            "by": "",
            "tries": 0,
            "whole": True,
        }
        row.save(update_fields=["voices_again"])
        _defer(row.pk, 1)
    transcript.voices_again = row.voices_again
    return "asked"


def _waiting_in(case) -> int:
    """How many Recordings of the Case the voice step has not listened to."""
    from core.jobs import Transcript

    return Transcript.objects.filter(
        recording__case=case, kept_voices__heard__isnull=True
    ).count()


def _counted(recording, *, learnt: int = 0, no_audio: int = 0) -> None:
    """One Recording of a Case was dealt with: the Case's Catch-up counts
    it, and when none is left says so once, in counts."""
    from core.cases import Case

    if recording.case_id is None:
        return
    with transaction.atomic():
        case = Case.objects.select_for_update().get(pk=recording.case_id)
        state = dict(case.voice_catch_up or {})
        if not state.get("started") or state.get("finished"):
            return
        state["done"] = int(state.get("done") or 0) + 1
        state["learnt"] = int(state.get("learnt") or 0) + learnt
        state["no_audio"] = int(state.get("no_audio") or 0) + no_audio
        left = _waiting_in(case)
        if not left:
            state["finished"] = _now()
        case.voice_catch_up = state
        case.save(update_fields=["voice_catch_up"])
    if left:
        return
    audit.write(
        audit.Category.CASES,
        "Voices caught up",
        system="voices",
        object_type="case",
        object_id=case.pk,
        recordings=state["done"],
        shares_learnt=state["learnt"],
        no_audio=state["no_audio"],
        seconds=round(_since(state["started"])),
    )


def _begin(case, waiting: int, landed_now: bool) -> None:
    """A Case with Recordings not yet listened to: its Catch-up is opened,
    unless the one waiting has only just landed, which is not a Catch-up."""
    state = dict(case.voice_catch_up or {})
    if state.get("started") and not state.get("finished"):
        return
    if waiting <= 1 and landed_now:
        return
    case.voice_catch_up = {
        "started": _now(),
        "done": 0,
        "learnt": 0,
        "no_audio": 0,
    }
    case.save(update_fields=["voice_catch_up"])


def busy() -> bool:
    """Whether the Catch-up waits: the Queue has work, or somebody's own
    listening is waiting or going. The app's own work comes first."""
    from core.jobs import Job, JobState, Transcript

    if Job.objects.filter(state__in=JobState.LIVE).exists():
        return True
    return Transcript.objects.filter(
        voices_again__state__in=[WAITING, LISTENING]
    ).exists()


def catch_up() -> str:
    """The minute's step: the next Recording in a Case the voice step has
    not listened to is listened to, one at a time, while nothing else
    waits. Recordings that need no listening are stamped as it goes.
    Returns what it did, for the log and the tests."""
    from django.db.models import Count, Max

    from core import voice_prints
    from core.cases import Case
    from core.jobs import Transcript

    if not voice_prints.on() or busy():
        return ""
    again_after = timezone.now() - dt.timedelta(hours=WHOLE_AGAIN_HOURS)
    waiting = (
        Transcript.objects.filter(
            recording__case__isnull=False,
            recording__case__deleted_on__isnull=True,
            kept_voices__heard__isnull=True,
        )
        .select_related("recording__case")
        .order_by("created")
    )
    # Every Case with Recordings waiting has its Catch-up opened first, so
    # its Speakers tab can say how far along it is before its turn comes.
    hour_ago = timezone.now() - dt.timedelta(hours=1)
    counts = {
        one["recording__case"]: one
        for one in Transcript.objects.filter(
            recording__case__isnull=False,
            recording__case__deleted_on__isnull=True,
            kept_voices__heard__isnull=True,
        )
        .order_by()
        .values("recording__case")
        .annotate(n=Count("pk"), newest=Max("created"))
    }
    for case in Case.objects.filter(pk__in=list(counts)):
        one = counts[case.pk]
        _begin(case, one["n"], one["newest"] >= hour_ago)
    stamped = 0
    for transcript in waiting.iterator(chunk_size=50):
        failed = (transcript.kept_voices or {}).get("failed") or ""
        if failed:
            try:
                if dt.datetime.fromisoformat(failed) > again_after:
                    continue
            except ValueError:
                pass
        did = ask_whole(transcript)
        if did == "asked":
            return "asked"
        if did in ("stamped", "no_audio"):
            stamped += 1
            if stamped >= STAMPS_A_MINUTE:
                break
    return "stamped" if stamped else ""


def progress(case) -> dict:
    """The Case's Catch-up for its Speakers tab: {"running", "done",
    "total", "no_audio"}; running only between its start and its end."""
    from core import voice_prints
    from core.jobs import Transcript

    state = dict(case.voice_catch_up or {})
    if not voice_prints.on() or not state.get("started") or state.get("finished"):
        return {"running": False}
    rows = Transcript.objects.filter(recording__case=case)
    total = rows.count()
    left = rows.filter(kept_voices__heard__isnull=True).count()
    return {
        "running": bool(left),
        "done": total - left,
        "total": total,
        "no_audio": int(state.get("no_audio") or 0),
    }

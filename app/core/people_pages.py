"""The Speakers tab of a Case page, and its acts.

The tab lists the Case's People, where each appears, and the Recordings whose
Speakers are still unnamed. Rename, Edit, Merge into and Delete act on a
Person across the whole Case; every act is a form that posts and comes back to
the tab, and each writes its own audit row through core/people.py, never with
a name in it. Hidden, like every Cases page, while Folder management is Off.
"""

from __future__ import annotations

import json

from django.contrib.auth.decorators import login_required
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.views.decorators.http import require_POST

from core import call_system, cases, people
from core.case_pages import _on_or_404, _their_case
from core.people import Person


def tab_context(case, user=None) -> dict:
    """What the tab shows: the People with where they appear, and the
    unnamed. A handful of queries for the case (v1.134.0): the People, every
    Speaker's recordings grouped, the recordings' rows once."""
    from core.recordings import Recording

    everyone = list(case.people.all())
    spoken = people.speakers_in(case)
    wanted = {
        recording_id
        for person in everyone
        for recording_id in spoken.get(person.name.strip().casefold(), {})
    }
    recordings = {one.pk: one for one in Recording.objects.filter(pk__in=list(wanted))}
    rows = []
    for person in everyone:
        where = person.recordings(spoken, recordings)
        rows.append(
            {
                "person": person,
                "first_line": (person.notes or "").strip().splitlines()[0]
                if (person.notes or "").strip()
                else "",
                "recordings": where,
                # Where they are heard, as the card's list reads it
                # (v1.257.0): the recording, and the time of their first line.
                "heard": [
                    {"recording": recording, "start": start, "clock": _clock(start)}
                    for recording, start in where
                ],
                "others": [one for one in everyone if one.pk != person.pk],
            }
        )
    unnamed = people.unnamed_by_recording(case, spoken)
    named_on, heard_in = _named_on(spoken)
    done = len(heard_in) - len(unnamed)
    # The Case remembers (v1.144.0): the Voice column, the alarms, the counts.
    from core import voice_prints

    voice = voice_prints.tab_rows(case, everyone)
    from core import voice_book

    # Every name teaches a voice (v1.318.0): where each Person is still
    # being listened to, in one query for the case.
    toward = _toward_a_print(case, rows) if voice["remember"] else {}
    for row in rows:
        row["voice"] = voice["per_person"].get(row["person"].pk)
        row["toward"] = toward.get(row["person"].pk) or {}
        # The unit's voice book (v1.146.0): kept, an offer, or a role not kept.
        row["book"] = voice_book.tab_line(row["person"], user) if user else None
        line = row["book"] or {}
        if line.get("state") == "offer" and line.get("admin"):
            # The Admin's tick boxes (v1.157.0), as the confirm box reads them.
            row["book"]["choices_json"] = json.dumps(
                [
                    {
                        "value": one,
                        "label": one,
                        "checked": one == row["book"]["unit"],
                        "why": "this case's unit" if one == row["book"]["unit"] else "",
                    }
                    for one in row["book"]["choices"]
                ]
            )
        # The card's facts (v1.151.0, the tab as people): what waits on this
        # person, and the kinds the filter chips sort by.
        v = row["voice"] or {}
        row["waiting_count"] = len(v.get("waiting") or [])
        kinds = []
        if v.get("has_print"):
            kinds.append("voice")
        else:
            kinds.append("novoice")
        if (row["book"] or {}).get("state") == "kept":
            kinds.append("kept")
        if row["waiting_count"]:
            kinds.append("waiting")
        row["kinds"] = " ".join(kinds)
        row["lines_heard"] = len(row["recordings"])
    # Anyone with something waiting first, then by how much they are heard,
    # the same order every time.
    rows.sort(
        key=lambda row: (-row["waiting_count"], -row["lines_heard"], row["person"].name)
    )
    counts = {
        "all": len(rows),
        "voice": sum(1 for row in rows if "voice" in row["kinds"].split()),
        "novoice": sum(1 for row in rows if "novoice" in row["kinds"].split()),
        "kept": sum(1 for row in rows if "kept" in row["kinds"].split()),
        "waiting": sum(1 for row in rows if "waiting" in row["kinds"].split()),
    }
    # What needs you (v1.151.0): the review workflow in a strip of cards,
    # each pointing at the place that decides.
    # (`unnamed` is (recording, count) here; the case page adds each one's
    # minutes of talk and fills unnamed_minutes in.)
    needs = {
        "unnamed_voices": sum(one[1] for one in unnamed),
        "unnamed_recordings": len(unnamed),
        # The headline counts recordings (v1.257.0): how many have speakers
        # at all, and how many of those have every one named.
        "recordings": len(heard_in),
        "done": done,
        "percent": round(100 * done / len(heard_in)) if heard_in else 0,
        "unnamed_minutes": 0,
        "first_unnamed": unnamed[0][0] if unnamed else None,
        "waiting": voice["waiting"],
        # One button per call and speaker, though two people may claim it.
        "waiting_rows": list(
            {
                (one["recording"].pk, one["speaker"]): one
                for row in rows
                for one in ((row["voice"] or {}).get("waiting") or [])
            }.values()
        )[:3],
        "alarms": len(voice["side_alarms"]),
    }
    line = _lead(len(rows), len(heard_in), len(unnamed))
    # People with no print yet whom the app is listening to (v1.318.0).
    listening_for = sum(
        1
        for row in rows
        if row["toward"].get("listening") and not (row["voice"] or {}).get("has_print")
    )
    from core import voice_relearn

    catch_up = voice_relearn.progress(case) if voice["remember"] else {}
    if voice["remember"] and (voice["any_voice"] or listening_for):
        line += (
            f". Voices are remembered for this case: {voice['with_print']} "
            f"{'person has' if voice['with_print'] == 1 else 'people have'} a voice "
            f"print, "
            + (
                f"the app is listening for {listening_for} more, "
                if listening_for
                else ""
            )
            + f"and {voice['waiting']} "
            f"voice{'' if voice['waiting'] == 1 else 's'} "
            f"wait{'s' if voice['waiting'] == 1 else ''} to be decided on "
            f"{'its call' if voice['waiting'] == 1 else 'their calls'}"
        )
    return {
        "people": rows,
        "unnamed": unnamed,
        "named_on": named_on,
        "roles": people.roles(),
        "people_line": line,
        "voice": voice,
        "catch_up": catch_up,
        "people_counts": counts,
        "needs": needs,
    }


def _clock(seconds: float) -> str:
    """A time on a recording as the pages write it: 0:07, 12:40, 1:02:05."""
    whole = int(seconds or 0)
    hours, rest = divmod(whole, 3600)
    minutes, secs = divmod(rest, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"


def _named_on(spoken: dict) -> tuple[dict, set]:
    """From speakers_in: {recording id: the names its Speakers carry}, and
    the ids of every recording with a Speaker at all. A name is a Speaker
    with lines of its own that no longer wears the app's label; the Call
    system is never a person and is left out."""
    from core.assistant import _is_a_label

    named: dict = {}
    heard: set = set()
    system = call_system.NAME.casefold()
    for key, where in spoken.items():
        a_name = key != system and not _is_a_label(key.title())
        for recording_id, row in where.items():
            if not row["own"]:
                continue
            heard.add(recording_id)
            if a_name:
                name = row.get("name") or key.title()
                named.setdefault(recording_id, []).append(name)
    for names in named.values():
        names.sort(key=str.casefold)
    return named, heard


def _lead(people_count: int, recordings: int, left: int) -> str:
    """The line under the tabs (v1.257.0): it counts recordings, never
    Speakers as though each were a person."""
    line = (
        f"{people_count} {'person is' if people_count == 1 else 'people are'} "
        "named in this case"
    )
    if not recordings:
        return line
    if not left:
        return (
            f"{line}. Every speaker on its {recordings} "
            f"recording{'' if recordings == 1 else 's'} has a name"
        )
    return (
        f"{line}. {recordings - left} of {recordings} "
        f"recording{'' if recordings == 1 else 's'} "
        f"{'has' if recordings == 1 else 'have'} every speaker named; {left} still "
        f"{'has' if left == 1 else 'have'} a speaker without a name"
    )


def _back(case) -> HttpResponse:
    return redirect(reverse("case", args=[case.pk]) + "?tab=speakers")


@login_required
@require_POST
def add_person(request: HttpRequest, case_id) -> HttpResponse:
    _on_or_404()
    case = _their_case(request, case_id)
    name = request.POST.get("name", "").strip()
    if not name:
        return _back(case)
    if people.find(case, name) is not None:
        request.session["people_said"] = f"{name} is already in this case."
        return _back(case)
    people.join_or_create(
        case,
        name,
        by=request.user,
        how="typed on the tab",
        request=request,
        role=request.POST.get("role", "").strip(),
        notes=request.POST.get("notes", "").strip(),
    )
    cases.note_activity(case, by=request.user)
    return _back(case)


@login_required
@require_POST
def person_action(request: HttpRequest, person_id) -> HttpResponse:
    _on_or_404()
    person = get_object_or_404(Person, pk=person_id)
    case = _their_case(request, person.case_id)
    action = request.POST.get("action", "")
    try:
        if action == "rename":
            people.rename(
                person, request.POST.get("name", ""), by=request.user, request=request
            )
        elif action == "edit":
            people.edit(
                person,
                role=request.POST.get("role", ""),
                notes=request.POST.get("notes", ""),
                by=request.user,
                request=request,
            )
            # Also called and Also heard as (v1.156.0), on the person's card.
            if "called" in request.POST or "spellings" in request.POST:
                from core import vocabulary

                vocabulary.set_person_spellings(
                    person,
                    request.POST.get("spellings", ""),
                    called=request.POST.get("called", ""),
                    by=request.user,
                    request=request,
                )
        elif action == "merge":
            survivor = get_object_or_404(
                Person, pk=request.POST.get("into", ""), case=case
            )
            people.merge(person, survivor, by=request.user, request=request)
        elif action == "delete":
            people.delete(person, by=request.user, request=request)
        elif action in ("keep", "stop-keeping"):
            # The unit's voice book (v1.146.0).
            from core import voice_book

            if action == "keep" and request.POST.getlist("unit"):
                # An Admin's units of choice (v1.157.0).
                books = voice_book.keep_for(
                    person,
                    request.POST.getlist("unit"),
                    by=request.user,
                    request=request,
                )
                names = [one.unit for one in books]
                request.session["people_said"] = (
                    (
                        f"{person.name}'s voice is kept for the "
                        f"{' and '.join(names)} unit{'' if len(names) == 1 else 's'}. "
                        "Anyone in the unit can now check an unnamed speaker against "
                        "it by hand; nothing is named by it on its own."
                    )
                    if names
                    else f"{person.name}'s voice was already kept for those units."
                )
            elif action == "keep":
                book = voice_book.keep(person, by=request.user, request=request)
                request.session["people_said"] = (
                    f"{person.name}'s voice is kept for the {book.unit} unit. "
                    "Anyone in the unit can now check an unnamed speaker against it "
                    "by hand; nothing is named by it on its own."
                )
            else:
                unit = request.POST.get("unit", "").strip()
                voice_book.stop_keeping(
                    person, by=request.user, request=request, unit=unit
                )
                person.refresh_from_db()
                request.session["people_said"] = (
                    f"{person.name}'s voice is no longer kept for the "
                    f"{unit + ' ' if unit else ''}unit from this case. "
                    + (
                        "It stays kept for the other unit."
                        if person.kept_for_unit
                        else "The case's own print stays."
                    )
                )
        elif action == "unlearn":
            from core import voice_prints

            done = voice_prints.unlearn(person, by=request.user, request=request)
            request.session["people_said"] = (
                f"{person.name}'s voice is unlearnt: "
                f"{done['segments_returned']} line"
                f"{'' if done['segments_returned'] == 1 else 's'} on "
                f"{done['recordings_returned']} recording"
                f"{'' if done['recordings_returned'] == 1 else 's'} returned to "
                f"unnamed and marked; {done['matches_withdrawn']} waiting match"
                f"{'' if done['matches_withdrawn'] == 1 else 'es'} withdrawn. "
                "The names given by hand stay."
            )
        else:
            return _back(case)
    except ValueError as refused:
        request.session["people_said"] = str(refused)
        return _back(case)
    cases.note_activity(case, by=request.user)
    return _back(case)


def _toward_a_print(case, rows) -> dict:
    """Per Person, how they stand toward a Voice print (v1.318.0, Every name
    teaches a voice): on how many Recordings they hold lines that have not
    taught their print yet and are still to be listened to ("listening"),
    and whether a Recording the voice step has listened to made no print of
    their lines ("heard": too little clear voice). A Recording whose audio
    is gone is neither. One query for the case."""
    from core import voice_relearn
    from core.jobs import Transcript

    state = {}
    for recording_id, heard, why, again in Transcript.objects.filter(
        recording__case=case
    ).values_list(
        "recording_id", "kept_voices__heard", "kept_voices__why", "voices_again"
    ):
        going = (again or {}).get("state") in (
            voice_relearn.WAITING,
            voice_relearn.LISTENING,
        )
        names = set()
        if going:
            names = set((again or {}).get("names") or []) | set(
                (again or {}).get("more") or []
            )
        state[recording_id] = (bool(heard), names, why == "no_audio")
    out = {}
    for row in rows:
        person = row["person"]
        parts = (person.voice_print or {}).get("parts") or {}
        unlearnt = person.voice_unlearnt_at is not None and not person.voice_print
        listening = 0
        too_little = False
        for recording, _start in row["recordings"]:
            if str(recording.pk) in parts or recording.pk not in state:
                continue
            heard, names, no_audio = state[recording.pk]
            if person.name in names or (not heard and not unlearnt):
                listening += 1
            elif heard and not no_audio:
                # Listened to, and their lines there made no print.
                too_little = True
        out[person.pk] = {"listening": listening, "heard": too_little}
    return out

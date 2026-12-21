"""The Case's Clips tab, as redrawn in v1.305.0 (Phase 2 chapter 6).

The tab is the Case's list of Clips, colleagues' included: a picture of each,
the file playing beside the list with the words said in it, a box that finds
a Clip by those words, and several Clips ticked at once. This module gives
the page what it draws; the rules about who may do what stay where they were,
in clip_pages.
"""

from __future__ import annotations

import json
from collections import defaultdict
from datetime import timedelta

from django.db.models import Q
from django.urls import reverse

from core import (
    clip_sets,
    exports,
    incidents,
    media_access,
    settings_store,
    translation,
)
from core.clips import Clip, RenderState

# What a Clip is made of, which the chips above the list sort by.
ONE = "one"
MANY = "many"
SOUND = "sound"

# How far either end of a Clip can be moved from the tab, in seconds, and so
# how far either side of it the page is given the lines said (Phase 13
# chapter 12). Past this the viewer is the place.
NUDGE_MOST = 10


def kind_of(clip: Clip) -> str:
    """One camera, several cameras, or sound only."""
    cameras = len((clip.picture or {}).get("cameras") or [])
    if cameras > 1:
        return MANY
    return ONE if clip.is_video else SOUND


def still_of(clip: Clip, kind: str = "") -> str:
    """Where a Clip's picture is asked for, or nothing for sound alone.

    A several-camera Clip that has a file is shown by that file's first
    frame, the wall of cameras it plays (Phase 13 chapter 12); any other, and
    a wall not yet made, by its Recording's frame at the Clip's first moment
    (viewer.still)."""
    kind = kind or kind_of(clip)
    if kind == SOUND:
        return ""
    if kind == MANY and clip.state == RenderState.READY:
        return reverse("clip-still", args=[clip.pk])
    return (
        reverse("recording-still", args=[clip.recording_id]) + f"?t={int(clip.start)}"
    )


def when_of(clip: Clip):
    """The day the Clip's first moment fell on and its time of day, where the
    Recording's clock is known (ADR 0027): a date or None, and "20:31:05" or
    nothing. An Incident clip carries the clock's second at its first frame;
    any other Clip is its Recording's start plus its own."""
    recording = clip.recording
    if recording.clock_date is None:
        return None, ""
    burned = (clip.picture or {}).get("clock")
    if burned is not None:
        second = float(burned)
    elif recording.clock_start is not None:
        second = float(recording.clock_start) + float(clip.start)
    else:
        # The day alone was placed: the Clip has a day and no time of day.
        return recording.clock_date, ""
    day = recording.clock_date + timedelta(days=int(second // incidents.DAY))
    return day, incidents.hms(second)


def day_words(day) -> str:
    """Thursday 6 November 2025."""
    return f"{day:%A} {day.day} {day:%B %Y}" if day else ""


def _lines_of(clips: list, margin: float = 0.0) -> dict:
    """The Transcript lines inside each Clip's span, in one query: the Clip's
    id to its lines in order. With a `margin`, the lines up to that many
    seconds either side of the span as well, which the Start and end box
    shows as an end is moved (Phase 13 chapter 12)."""
    from core.jobs import Segment

    if not clips:
        return {}
    wanted = Q()
    for clip in clips:
        wanted |= Q(
            transcript__recording_id=clip.recording_id,
            start__lt=clip.end + margin,
            end__gt=clip.start - margin,
        )
    by_recording = defaultdict(list)
    for line in (
        Segment.objects.filter(wanted).order_by("start").select_related("transcript")
    ):
        by_recording[line.transcript.recording_id].append(line)
    return {
        clip.pk: [
            line
            for line in by_recording.get(clip.recording_id, [])
            if line.start < clip.end + margin and line.end > clip.start - margin
        ]
        for clip in clips
    }


def _inside(clip: Clip, line) -> bool:
    return line.start < clip.end and line.end > clip.start


def _said(clip: Clip, lines: list) -> list:
    """What is said in the Clip, as the pane lists it: the time on the
    Recording, who, the words (the English where the engine wrote one), and
    the seconds into the Clip's own file the line runs from and until, so the
    line being said can be lit while the file plays."""
    return [
        {
            "t": exports.clock(line.start),
            "who": line.speaker,
            "words": translation.reading(line),
            "from": f"{max(0.0, line.start - clip.start):.2f}",
            "until": f"{max(0.0, min(line.end, clip.end) - clip.start):.2f}",
        }
        for line in lines
    ]


def _edges(lines: list) -> list:
    """Where each of those lines runs on the Recording itself, in the same
    order: what the Start and end box needs to tell whether a line is inside
    a span that has been moved."""
    return [{"start": f"{line.start:.2f}", "end": f"{line.end:.2f}"} for line in lines]


def held_in(case) -> dict:
    """Each Clip's id to the Compilations of the Case that hold it, as
    (title, place, how many, ready), oldest Compilation first: what the Start
    and end box and the Preservation copy say of a Clip."""
    out: dict = defaultdict(list)
    for one in case.compilations.order_by("created"):
        parts = one.parts or []
        for place, part in enumerate(parts, start=1):
            out[str(part.get("clip"))].append(
                {
                    "title": one.title,
                    "place": place,
                    "count": len(parts),
                    "ready": one.state == RenderState.READY,
                }
            )
    return out


def rows(case, asker) -> list:
    """Every Clip of every Recording in the Case, in the order things
    happened where the Recordings' clocks say so, the rest after them under
    their Recordings."""
    from core.clip_pages import _row

    if not settings_store.get("clips_available"):
        return []

    clips = list(
        Clip.objects.filter(recording__case=case).select_related(
            "recording",
            "recording__case",
            "recording__transcript",
            "user",
            "event",
            "incident",
        )
    )
    lines = _lines_of(clips, margin=NUDGE_MOST)
    held = held_in(case) if clips else {}
    # The Sets each Clip is in (Phase 13 chapter 13), in the Sets' own order.
    in_sets = clip_sets.standing(case) if clips else {"sets": [], "clips": {}}
    set_names = {one["id"]: one["name"] for one in in_sets["sets"]}
    longest = settings_store.longest_clip_seconds()
    out = []
    for clip in clips:
        row = _row(clip, asker=asker)
        kind = kind_of(clip)
        day, at = when_of(clip)
        of_an_incident = clip.picture is not None and clip.incident is not None
        # Cut from a Multiview that still lives (Phase 13 chapter 14).
        of_a_multiview = (
            clip.picture is not None
            and not of_an_incident
            and clip.multiview_id is not None
            and clip.multiview is not None
        )
        ready = clip.state == RenderState.READY
        around = lines.get(clip.pk, [])
        said = [line for line in around if _inside(clip, line)]
        near = [line for line in around if not _inside(clip, line)]
        # The Start and end box (Phase 13 chapter 12): a Ready Clip of one
        # Recording, to whoever may change it.
        nudge = None
        if row["may_adjust"] and ready:
            nudge = {
                "length": f"{float(clip.recording.duration_seconds or 0):.2f}",
                "longest": longest,
                "most": NUDGE_MOST,
                "playback": media_access.playback_url(clip.recording),
                "holds": json.dumps(
                    [one["title"] for one in held.get(str(clip.pk), []) if one["ready"]]
                ),
            }
        row.update(
            kind=kind,
            # A picture of the Clip, cut on request and never kept; a Clip of
            # sound alone has none.
            still=still_of(clip, kind),
            nudge=nudge,
            sets=[
                {"id": one, "name": set_names[one]}
                for one in in_sets["clips"].get(str(clip.pk), [])
            ],
            near=[
                {**told, **edges}
                for told, edges in zip(_said(clip, near), _edges(near), strict=True)
            ],
            day=day_words(day),
            at=at,
            # Sorts the Clips of a day by their time, the days in order, and
            # the Clips with no day known after them by Recording and start.
            when_key=(
                f"{day.isoformat()} {at or '99:99:99'}"
                if day
                else f"9999 {clip.recording.title} {clip.start:012.2f}"
            ),
            saved_key=clip.created.isoformat(),
            # The heading a Clip sits under when the list is shown by
            # Recording: an Incident clip under its Incident.
            group=(
                f"Incident: {clip.incident.name}"
                if of_an_incident
                else f"Multiview: {clip.multiview.name}"
                if of_a_multiview
                else clip.recording.title
            ),
            where=(
                clip.incident.name
                if of_an_incident
                else clip.multiview.name
                if of_a_multiview
                else clip.recording.title
            ),
            multiview_url=(
                reverse("multiview", args=[clip.multiview_id]) if of_a_multiview else ""
            ),
            mine=clip.user_id == getattr(asker, "pk", None),
            ready=ready,
            has_transcript=hasattr(clip.recording, "transcript"),
            said=[
                {**told, **edges}
                for told, edges in zip(_said(clip, said), _edges(said), strict=True)
            ],
        )
        out.append(row)
    out.sort(key=lambda one: one["when_key"])
    return out


def sets_data(case, asker, shown: list) -> dict:
    """The Case's Sets as its Clips tab draws them (Phase 13 chapter 13):
    the row above the find box, and the page's own copy that the script
    draws from again after every change. Members change them; an Admin who
    is not a member reads them."""
    told = clip_sets.standing(case) if shown else {"sets": [], "clips": {}}
    return {
        "sets": told["sets"],
        "free": sum(1 for one in shown if not told["clips"].get(one["id"])),
        "page": {
            "sets": told["sets"],
            "clips": told["clips"],
            "may_change": bool(
                settings_store.get("clips_available") and case.member(asker)
            ),
            "url": reverse("clip-sets", args=[case.pk]),
        },
    }


def counts(shown: list) -> dict:
    """How many Clips each chip above the list stands for."""
    return {
        "all": len(shown),
        "one": sum(1 for one in shown if one["kind"] == ONE),
        "many": sum(1 for one in shown if one["kind"] == MANY),
        "sound": sum(1 for one in shown if one["kind"] == SOUND),
        "mine": sum(1 for one in shown if one["mine"]),
        "stale": sum(1 for one in shown if one["stale"]),
        "failed": sum(1 for one in shown if one["state"] == RenderState.FAILED),
        "ready": sum(1 for one in shown if one["ready"]),
    }

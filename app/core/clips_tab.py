"""The Case's Clips tab, as redrawn in v1.305.0 (Phase 2 chapter 6).

The tab is the Case's list of Clips, colleagues' included: a picture of each,
the file playing beside the list with the words said in it, a box that finds
a Clip by those words, and several Clips ticked at once. This module gives
the page what it draws; the rules about who may do what stay where they were,
in clip_pages.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import timedelta

from django.db.models import Q
from django.urls import reverse

from core import exports, incidents, settings_store, translation
from core.clips import Clip, RenderState

# What a Clip is made of, which the chips above the list sort by.
ONE = "one"
MANY = "many"
SOUND = "sound"


def kind_of(clip: Clip) -> str:
    """One camera, several cameras, or sound only."""
    cameras = len((clip.picture or {}).get("cameras") or [])
    if cameras > 1:
        return MANY
    return ONE if clip.is_video else SOUND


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


def _lines_of(clips: list) -> dict:
    """The Transcript lines inside each Clip's span, in one query: the Clip's
    id to its lines in order."""
    from core.jobs import Segment

    if not clips:
        return {}
    wanted = Q()
    for clip in clips:
        wanted |= Q(
            transcript__recording_id=clip.recording_id,
            start__lt=clip.end,
            end__gt=clip.start,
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
            if line.start < clip.end and line.end > clip.start
        ]
        for clip in clips
    }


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
    lines = _lines_of(clips)
    out = []
    for clip in clips:
        row = _row(clip, asker=asker)
        kind = kind_of(clip)
        day, at = when_of(clip)
        of_an_incident = clip.picture is not None and clip.incident is not None
        row.update(
            kind=kind,
            # The frame at the Clip's first moment, cut on request and never
            # kept (viewer.still); a Clip of sound alone has none.
            still=(
                ""
                if kind == SOUND
                else reverse("recording-still", args=[clip.recording_id])
                + f"?t={int(clip.start)}"
            ),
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
                else clip.recording.title
            ),
            where=clip.incident.name if of_an_incident else clip.recording.title,
            mine=clip.user_id == getattr(asker, "pk", None),
            ready=clip.state == RenderState.READY,
            has_transcript=hasattr(clip.recording, "transcript"),
            said=_said(clip, lines.get(clip.pk, [])),
        )
        out.append(row)
    out.sort(key=lambda one: one["when_key"])
    return out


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

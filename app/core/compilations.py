"""Compilations: several Clips of one Case joined into one file.

Phase 13 chapter 11 (v1.306.0). A Compilation is a row of its own and the
Clip model is not changed by it. Once made it is its own thing: it holds its
own file and, in `parts`, its own record of what is in it (each Clip's title,
what it is from, when, the words said, the notice its Transcript carried),
all copied when it is made. A Clip adjusted, renamed or deleted afterwards
changes nothing here; only a person pressing Change the clips or the order
does, and that copies everything afresh.
"""

from __future__ import annotations

import logging
import uuid
from pathlib import Path

from django.db import models

from core.clips import RenderState, spell

log = logging.getLogger("transcribe.compilations")

# Two Clips at least, or it is a Clip; sixty at most and two hours at most
# with its cards (the chapter fixes both in code, not in settings).
LEAST = 2
MOST = 60
LONGEST_SECONDS = 2 * 60 * 60
# How long the card before each Clip stays up.
CARD_SECONDS = 3.0
# How long the title card at the very start stays up (Phase 13 chapter 13):
# a second longer, as it has more to read and is read once.
LEAD_SECONDS = 4.0
TITLE_LINE_MOST = 80

FOLDER = "compilations"


class Compilation(models.Model):
    """One joined file of a Case, and its own copy of what is in it."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    case = models.ForeignKey(
        "core.Case", on_delete=models.CASCADE, related_name="compilations"
    )
    # Who made it. A Compilation belongs to the Case, so it stays when the
    # person goes, with their name as it was.
    user = models.ForeignKey(
        "core.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="compilations",
    )
    made_by_name = models.CharField(max_length=200, blank=True, default="")

    title = models.CharField(max_length=120)

    # The three choices of the arranging page.
    cards = models.BooleanField(default=True)
    corner = models.BooleanField(default=True)
    burn_captions = models.BooleanField(default=False)
    # The title card at the start (Phase 13 chapter 13, v1.308.0), and the
    # second line the person typed for it. Off for every Compilation made
    # before; the arranging page ticks it for a new one.
    title_card = models.BooleanField(default=False)
    title_line = models.CharField(max_length=TITLE_LINE_MOST, blank=True, default="")

    # Its own copy of each Clip, in order: see part_of.
    parts = models.JSONField(default=list, blank=True)
    # The whole length, cards included.
    seconds = models.FloatField(default=0)

    state = models.CharField(
        max_length=20, choices=RenderState.CHOICES, default=RenderState.RENDERING
    )
    failure_class = models.CharField(max_length=40, blank=True, default="")
    # How far along its making is, written by the media worker as it goes:
    # 0 waiting its turn, 1 to n the Clip being fitted, n + 1 the join. It
    # means nothing once the Compilation is Ready or Failed.
    step = models.PositiveSmallIntegerField(default=0)
    rendered = models.DateTimeField(null=True, blank=True)
    size_bytes = models.BigIntegerField(default=0)

    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created"]

    def __str__(self) -> str:
        return f"{self.title} ({len(self.parts or [])} clips)"

    @property
    def folder(self) -> Path:
        """In the Case's own folder, so it is binned, restored and wiped
        with the Case and rides in its Snapshot."""
        return self.case.folder / FOLDER

    @property
    def path(self) -> Path:
        return self.folder / f"{self.id}.mp4"

    @property
    def url(self) -> str:
        """Where the web server serves it from, after media_access is asked."""
        return f"/case-media/{self.case_id}/{FOLDER}/{self.id}.mp4"

    @property
    def length(self) -> str:
        return spell(self.seconds)

    @property
    def count_words(self) -> str:
        count = len(self.parts or [])
        return f"{count} clip{'' if count == 1 else 's'}"

    @property
    def made_with(self) -> str:
        """What was put on the picture, as the row and the pane say it."""
        said = []
        if self.title_card:
            said.append("a title card")
        if self.cards:
            said.append("a card before each clip")
        if self.corner:
            said.append("where each is from on every frame")
        if self.burn_captions:
            said.append("captions burned in")
        return ", ".join(said) if said else "nothing added to the picture"

    @property
    def label(self) -> str:
        """What an audit row carries: how many and how long, never a title."""
        return f"{len(self.parts or [])} clips, {self.seconds:.1f} s"

    @property
    def shown_state(self) -> str:
        return dict(RenderState.CHOICES).get(self.state, self.state)


def next_title(case) -> str:
    """`Compilation 1`, `Compilation 2`, by Case."""
    return f"Compilation {case.compilations.count() + 1}"


def kept_bytes(case) -> int:
    """What the Case's Compilations weigh, for the Case's size on disk."""
    total = case.compilations.aggregate(total=models.Sum("size_bytes"))["total"]
    return total or 0


# Who may do what ---------------------------------------------------------------


def may_change(case, asker) -> bool:
    """Who may make, rename, change or retry one: the members of the Case,
    as with a Clip. An Admin who is not a member plays, downloads and deletes
    (see may_delete) and no more."""
    return bool(case.member(asker))


def may_delete(case, asker) -> bool:
    return may_change(case, asker) or bool(getattr(asker, "is_admin", False))


NOT_THEIRS = (
    "Only the people this case belongs to may make or change a compilation. "
    "An Admin may play it, download it and delete it."
)


# Its own copy of each Clip -------------------------------------------------------


def part_of(clip, lines: list) -> dict:
    """Everything the Compilation keeps of one Clip, copied now.

    `lines` are the Transcript's lines inside the Clip's span. The Clip's id
    is kept only so that Change the clips or the order can start from the
    same Clips where they still exist; nothing else here reads the Clip
    again once the file is made.
    """
    from core import clips_tab, exports

    kind = clips_tab.kind_of(clip)
    day, at = clips_tab.when_of(clip)
    picture = clip.picture or {}
    of_an_incident = clip.picture is not None and clip.incident is not None
    transcript = getattr(clip.recording, "transcript", None)

    # The corner line's running time: the Recording's own second at the
    # Clip's first frame; for an Incident clip the Incident clock's, and none
    # at all when that clock is already burned into the Clip's picture.
    if clip.picture is None:
        runs_from = int(clip.start)
    elif picture.get("clock") is not None and not picture.get("burn_clock"):
        runs_from = int(picture["clock"])
    else:
        runs_from = None

    return {
        "clip": str(clip.pk),
        "recording": str(clip.recording_id),
        "title": clip.title,
        "where": clip.incident.name if of_an_incident else clip.recording.title,
        "kind": kind,
        "cameras": clip.cameras_line,
        "day": clips_tab.day_words(day),
        "short": f"{day.day} {day:%b %Y}" if day else "",
        "at": at,
        "when_key": (
            f"{day.isoformat()} {at or '99:99:99'}"
            if day
            else f"9999 {clip.recording.title} {clip.start:012.2f}"
        ),
        "span": clip.span,
        "start": float(clip.start),
        "seconds": float(clip.seconds),
        "runs_from": runs_from,
        # Captions already in the Clip's picture are not burned a second time.
        "captioned": bool(clip.burn_captions and clip.is_video),
        "said": clips_tab._said(clip, lines),
        "notice": exports.notice_for(transcript) if transcript is not None else "",
    }


def lay_out(parts: list, cards: bool, lead: bool = False) -> float:
    """Write where each Clip starts in the Compilation (`at_in`, after the
    title card when there is one and after its own card when there are
    cards) and give the whole length."""
    at = LEAD_SECONDS if lead else 0.0
    for part in parts:
        if cards:
            at += CARD_SECONDS
        part["at_in"] = round(at, 3)
        at += float(part["seconds"])
    return round(at, 3)


def parts_from(case, clip_ids: list[str]) -> tuple[list, str]:
    """The parts for these Clips in this order, and a plain problem if they
    cannot make a Compilation: a Clip that is not this Case's, is not Ready
    or is named twice; too few; too many; too long."""
    from core import clips_tab
    from core.clips import Clip

    wanted = []
    for one in clip_ids:
        try:
            wanted.append(str(uuid.UUID(str(one))))
        except ValueError:
            return [], "One of those clips could not be found."
    if len(set(wanted)) != len(wanted):
        return [], "A clip can be in a compilation once."
    if len(wanted) < LEAST:
        return [], "It takes two clips or more."
    if len(wanted) > MOST:
        return [], f"A compilation holds {MOST} clips at most."

    found = {
        str(clip.pk): clip
        for clip in Clip.objects.filter(
            pk__in=wanted, recording__case=case
        ).select_related(
            "recording", "recording__case", "recording__transcript", "incident"
        )
    }
    chosen = []
    for one in wanted:
        clip = found.get(one)
        if clip is None:
            return [], "One of those clips is no longer in this case."
        if clip.state != RenderState.READY:
            return [], f"The clip {clip.title} is not ready yet."
        chosen.append(clip)

    lines = clips_tab._lines_of(chosen)
    return [part_of(clip, lines.get(clip.pk, [])) for clip in chosen], ""


def too_long(parts: list, cards: bool, lead: bool = False) -> str:
    """The plain refusal when the whole would pass two hours, or nothing."""
    whole = sum(float(part["seconds"]) for part in parts)
    if cards:
        whole += CARD_SECONDS * len(parts)
    if lead:
        whole += LEAD_SECONDS
    if whole > LONGEST_SECONDS:
        return (
            f"That would be {spell(whole)}. A compilation is two hours long "
            "at most; leave a clip out."
        )
    return ""


# How far along its making is ------------------------------------------------------


def progress(compilation: Compilation) -> dict:
    """What a page says while the file is made: the words, and how much of
    the thin bar is filled. Each Clip is one share and the join a last,
    shorter one, so the bar is never full before the file is ready."""
    total = len(compilation.parts or [])
    step = max(0, min(int(compilation.step or 0), total + 1))
    if step == 0:
        words = "Waiting its turn"
    elif step <= total:
        words = f"Clip {step} of {total}"
    else:
        words = "Putting the clips together"
    share = round(100 * min(step, total + 0.6) / (total + 1)) if total else 0
    return {"step": step, "words": words, "share": share}


# What the Clips tab draws ---------------------------------------------------------


def clock(seconds: float) -> str:
    """A place in the Compilation: 00:03, 12:40, 1:02:05."""
    whole = int(seconds or 0)
    hours, rest = divmod(whole, 3600)
    minutes, secs = divmod(rest, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"


def walls_of(found: list) -> set:
    """Of these Compilations' several-camera Clips, the ids of the ones still
    in their Case with a file: each is shown by its own first frame, the wall
    it plays (Phase 13 chapter 12). One query for them all."""
    from core.clips import Clip

    wanted = {
        part.get("clip")
        for one in found
        for part in (one.parts or [])[:4]
        if part.get("kind") == "many" and part.get("clip")
    }
    if not wanted:
        return set()
    return {
        str(pk)
        for pk in Clip.objects.filter(
            pk__in=wanted,
            recording__case_id__in={one.case_id for one in found},
            state=RenderState.READY,
        ).values_list("pk", flat=True)
    }


def row(
    compilation: Compilation,
    asker,
    change: bool | None = None,
    walls: set | None = None,
) -> dict:
    """One Compilation as the Clips tab draws it: the row and the pane.
    `change` is whether the asker may change it, when the caller has asked
    already (it is one answer for the whole Case); `walls` likewise, the
    several-camera Clips that can show their own picture (walls_of)."""
    from django.urls import reverse
    from django.utils import timezone

    parts = compilation.parts or []
    if change is None:
        change = may_change(compilation.case, asker)
    if walls is None:
        walls = walls_of([compilation])
    shown = []
    for number, part in enumerate(parts, start=1):
        shown.append(
            {
                "number": number,
                "title": part.get("title", ""),
                "where": part.get("where", ""),
                "span": part.get("span", ""),
                "kind": part.get("kind", ""),
                "seconds": part.get("seconds", 0),
                "at_in": part.get("at_in", 0),
                "at_words": clock(part.get("at_in", 0)),
                "until": float(part.get("at_in", 0)) + float(part.get("seconds", 0)),
            }
        )
    stills = [
        (
            reverse("clip-still", args=[part["clip"]])
            if part.get("clip") in walls
            else reverse("recording-still", args=[part["recording"]])
            + f"?t={int(part.get('start', 0))}"
        )
        for part in parts[:4]
        if part.get("kind") != "sound" and part.get("recording")
    ]
    return {
        "id": str(compilation.pk),
        "title": compilation.title,
        "count": len(parts),
        "count_words": compilation.count_words,
        "length": compilation.length,
        "seconds": compilation.seconds,
        "made_with": compilation.made_with,
        "state": compilation.state,
        "shown_state": compilation.shown_state,
        "ready": compilation.state == RenderState.READY,
        "failed": compilation.state == RenderState.FAILED,
        "size": compilation.size_bytes,
        "made": f"{timezone.localtime(compilation.created):%d %b %H:%M}",
        "made_by": compilation.made_by_name,
        "url": compilation.url,
        "stills": stills,
        "parts": shown,
        "cards": compilation.cards,
        # The title card: the first line of "In this compilation" and the
        # block marked T at the head of the strip.
        "title_card": compilation.title_card,
        "lead_seconds": LEAD_SECONDS,
        # While the file is made: the words and the bar (progress).
        "progress": (
            progress(compilation)
            if compilation.state == RenderState.RENDERING
            else None
        ),
        "may_change": change,
        "may_delete": change or bool(getattr(asker, "is_admin", False)),
    }


def rows(case, asker) -> list:
    """The Case's Compilations, newest first; none while Clips are off."""
    from core import settings_store

    if not settings_store.get("clips_available"):
        return []
    change = may_change(case, asker)
    found = list(case.compilations.all())
    walls = walls_of(found)
    return [row(one, asker, change, walls) for one in found]

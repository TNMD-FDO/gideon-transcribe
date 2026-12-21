"""Multiviews: several videos of one Case side by side, in step.

Phase 13 chapter 14. A Multiview is built on the page where it plays: a
person drags the Case's videos in and each lands where its Recording's clock
puts it (ADR 0027: read from its picture, from its path file, or placed on
the case's chronology). A camera that is a little out is moved Earlier or
Later, and that move is the Multiview's own: it is kept on the camera's row
here and changes neither the Recording's clock nor any Incident.

A Multiview belongs to the Case. A video may be in any number of them and in
an Incident besides. A Clip cut from one carries its own copy of the places
(its `picture`, as an Incident clip's), so a later change here changes no
Clip already made.
"""

from __future__ import annotations

import uuid

from django.db import models

DAY = 86400.0
NAME_MOST = 120
# How the pictures are laid out on the page: so many across, or one large
# with the rest in a row under it.
LAYOUTS = ("2", "3", "4", "large")
LAYOUT_DEFAULT = "4"
# A camera is moved by hand by up to a day either way: a video with no clock
# known may need hours, and nothing sensible needs more.
MOVE_MOST = DAY
# The Clips tab and the page list at most this many of a Case.
MOST_OF_A_CASE = 60

# How a camera came to sit where it does, by the Recording's clock_how.
PLACED_WORDS = {
    "clock": "From its clock",
    "path": "From its path file",
    "hand": "Placed by hand",
    "file": "From its file's time",
    "name": "From its file's name",
    "sound": "Matched by sound",
}
NO_CLOCK = "No clock known"
MOVED = "Moved by hand"

NOT_THEIRS = (
    "Only the people this case is shared with can build or change a multiview. "
    "You can play it and cut nothing from it."
)
TOO_MANY = "A multiview holds {most} videos at most."
TOO_MANY_OF_A_CASE = (
    "This case has {most} multiviews, the most it holds. Delete one first."
)
GONE = "That video is not in this case any more."
NO_PICTURE = "That recording has no picture to show."
NOT_READY = "That video is not ready to play yet."


class Multiview(models.Model):
    """One arrangement of a Case's videos on one clock."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    case = models.ForeignKey(
        "core.Case", on_delete=models.CASCADE, related_name="multiviews"
    )
    # Who made it. It belongs to the Case, so it stays when the person goes,
    # with their name as it was.
    user = models.ForeignKey(
        "core.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="multiviews",
    )
    made_by_name = models.CharField(max_length=200, blank=True, default="")
    name = models.CharField(max_length=NAME_MOST)
    layout = models.CharField(max_length=8, default=LAYOUT_DEFAULT)
    # The camera that is heard; the first when this one is taken out.
    sound = models.ForeignKey(
        "core.Recording",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    created = models.DateTimeField(auto_now_add=True)
    changed = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-changed"]

    def __str__(self) -> str:  # pragma: no cover
        return self.name

    @property
    def label(self) -> str:
        """What an audit row calls it: how many videos, never its name."""
        count = self.cameras.count()
        return f"{count} video{'' if count == 1 else 's'}"


class MultiviewCamera(models.Model):
    """One video's place in a Multiview."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    multiview = models.ForeignKey(
        Multiview, on_delete=models.CASCADE, related_name="cameras"
    )
    recording = models.ForeignKey(
        "core.Recording", on_delete=models.CASCADE, related_name="multiview_places"
    )
    order = models.PositiveSmallIntegerField(default=0)
    # Seconds later than where it would sit (negative for earlier): the move
    # a person made here, the Multiview's own.
    moved = models.FloatField(default=0.0)
    # Where a video with no clock known landed, as a second on the
    # Multiview's own line; unused while the Recording has a clock.
    landed = models.FloatField(null=True, blank=True)

    class Meta:
        ordering = ["order", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["multiview", "recording"], name="one_place_per_video"
            )
        ]


# Who may do what ---------------------------------------------------------------


def on() -> bool:
    """Multiviews are offered wherever Clips are."""
    from core import settings_store

    return bool(settings_store.get("clips_available"))


def most() -> int:
    """The most videos one Multiview holds: as many as the office lets a PC
    play at once (the Wall's number), and never more than a clip can draw."""
    from core import media, settings_store

    return max(2, min(int(settings_store.get("incidents_wall")), media.WALL_MOST))


def may_change(case, asker) -> bool:
    """Who may build, change, cut from or delete one: the members of the
    Case, as with a Clip. An Admin who is not a member plays it and deletes
    it (see may_delete) and no more."""
    return bool(case.member(asker))


def may_delete(case, asker) -> bool:
    return may_change(case, asker) or bool(getattr(asker, "is_admin", False))


# Where a video sits ------------------------------------------------------------


def clock_of(recording) -> float | None:
    """The Recording's start as one number, days and all: the second since
    day one of the calendar, so videos of different days keep their distance.
    None while the Recording has no clock, or a day and no hour.

    The clock is the Recording's own by the app's one rule (ADR 0027,
    case_chronology.clock_of): the stamp read from its picture first, else
    where it was placed, by its path file, by sound or by a person."""
    from core import case_chronology

    date, start, _how = case_chronology.clock_of(recording)
    if date is None or start is None:
        return None
    return date.toordinal() * DAY + float(start)


def how_of(recording) -> str:
    """The pill for where a video's place comes from."""
    from core import case_chronology

    date, start, how = case_chronology.clock_of(recording)
    if date is None or start is None:
        return NO_CLOCK
    return PLACED_WORDS.get(how, PLACED_WORDS["clock"])


def base_of(camera: MultiviewCamera) -> float:
    """Where the camera would sit unmoved: its Recording's clock, else where
    it landed."""
    known = clock_of(camera.recording)
    if known is not None:
        return known
    return float(camera.landed or 0.0)


def start_of(camera: MultiviewCamera) -> float:
    return base_of(camera) + float(camera.moved or 0.0)


def length_of(recording) -> float:
    return float(recording.duration_seconds or 0.0)


def placed_words(camera: MultiviewCamera) -> str:
    if camera.moved:
        return MOVED
    return how_of(camera.recording)


def name_of(recording) -> str:
    """The id the camera burned into its picture, else the recording's
    title: what an Incident calls the same camera."""
    stamp = recording.stamp or {}
    return (stamp.get("camera") or "").strip() or recording.title


def cameras_of(multiview: Multiview) -> list[MultiviewCamera]:
    """Its cameras in order, leaving out a video that has since moved to
    another Case (its pictures stay there)."""
    return [
        one
        for one in multiview.cameras.select_related("recording")
        if one.recording.case_id == multiview.case_id
    ]


def videos_of(case) -> list:
    """The Case's recordings that have a picture and a playback copy, by
    their clock where known and then by name: what the tray offers."""
    from core import incidents

    found = [
        one
        for one in case.recordings.all()
        if one.playback_ready and incidents.is_video(one)
    ]
    found.sort(
        key=lambda one: (
            clock_of(one) is None,
            clock_of(one) or 0.0,
            (one.title or "").lower(),
        )
    )
    return found


def hms(second: float) -> str:
    whole = int(second % DAY)
    return f"{whole // 3600:02d}:{whole // 60 % 60:02d}:{whole % 60:02d}"


def day_words(second: float) -> str:
    """The day a second on the line falls on, as the Clips tab writes days."""
    from datetime import date

    from core import clips_tab

    return clips_tab.day_words(date.fromordinal(int(second // DAY)))


def span_of(cameras: list[MultiviewCamera]) -> tuple[float, float] | None:
    if not cameras:
        return None
    starts = [start_of(one) for one in cameras]
    ends = [start_of(one) + length_of(one.recording) for one in cameras]
    return min(starts), max(ends)


def together(cameras: list[MultiviewCamera]) -> tuple[float, float] | None:
    """The stretch every camera runs in, or None when there is none."""
    if len(cameras) < 2:
        return None
    low = max(start_of(one) for one in cameras)
    high = min(start_of(one) + length_of(one.recording) for one in cameras)
    return (low, high) if high > low else None


# What the page is told ---------------------------------------------------------


def camera_json(camera: MultiviewCamera) -> dict:
    from django.urls import reverse

    from core import media_access

    recording = camera.recording
    known = clock_of(recording) is not None
    return {
        "id": str(recording.pk),
        "name": name_of(recording),
        "title": recording.title,
        "start": round(start_of(camera), 3),
        "length": round(length_of(recording), 3),
        "moved": round(float(camera.moved or 0.0), 1),
        "has_clock": known,
        "placed": placed_words(camera),
        "media_url": media_access.playback_url(recording),
        "still_url": reverse("recording-still", args=[recording.pk]),
    }


def video_json(recording) -> dict:
    """One card of the tray."""
    from django.urls import reverse

    known = clock_of(recording)
    length = length_of(recording)
    return {
        "id": str(recording.pk),
        "name": name_of(recording),
        "title": recording.title,
        "has_clock": known is not None,
        "placed": how_of(recording),
        "when": (
            f"{hms(known)} to {hms(known + length)}"
            if known is not None
            else spell_length(length)
        ),
        "day": day_words(known) if known is not None else "",
        "still_url": reverse("recording-still", args=[recording.pk]),
    }


def spell_length(seconds: float) -> str:
    whole = int(round(seconds))
    if whole < 60:
        return f"{whole} second{'' if whole == 1 else 's'} long"
    minutes = int(round(whole / 60))
    return f"{minutes} minute{'' if minutes == 1 else 's'} long"


def state(case, multiview: Multiview | None, asker) -> dict:
    """Everything the page draws, answered whole after every change."""
    from django.urls import reverse

    cameras = cameras_of(multiview) if multiview is not None else []
    inside = {str(one.recording_id) for one in cameras}
    span = span_of(cameras)
    clocked = any(clock_of(one.recording) is not None for one in cameras)
    both = together(cameras)
    sound = ""
    if multiview is not None and cameras:
        sound = (
            str(multiview.sound_id)
            if str(multiview.sound_id) in inside
            else str(cameras[0].recording_id)
        )
    return {
        "id": str(multiview.pk) if multiview is not None else "",
        "name": multiview.name if multiview is not None else next_name(case),
        "url": (
            reverse("multiview", args=[multiview.pk]) if multiview is not None else ""
        ),
        "layout": multiview.layout if multiview is not None else LAYOUT_DEFAULT,
        "sound": sound,
        "cameras": [camera_json(one) for one in cameras],
        "tray": [
            video_json(one) for one in videos_of(case) if str(one.pk) not in inside
        ],
        # The line the pictures sit on: its two ends, whether it is a time
        # of day (a camera with a clock is here) or counts from nothing, and
        # the day at its start.
        "from": round(span[0], 3) if span else 0.0,
        "until": round(span[1], 3) if span else 0.0,
        "clocked": clocked,
        "day": day_words(span[0]) if span and clocked else "",
        "together": [round(both[0], 3), round(both[1], 3)] if both else None,
        "most": most(),
        "may_change": may_change(case, asker),
        "may_delete": may_delete(case, asker),
        "clips": clips_json(multiview) if multiview is not None else [],
        # Make an incident: offered while Incidents are on, with what stands
        # in the way said in plain words.
        "incident": incident_offer(cameras),
    }


def incident_offer(cameras: list) -> dict:
    """Whether Make an incident is offered, and what stands in the way."""
    from core import incidents

    if not incidents.on():
        return {"offered": False, "ready": False, "why": ""}
    if len(cameras) < 2:
        return {"offered": True, "ready": False, "why": "An incident needs two videos."}
    if len(cameras) > incidents.most_cameras():
        return {
            "offered": True,
            "ready": False,
            "why": f"An incident holds {incidents.most_cameras()} cameras at most.",
        }
    return {"offered": True, "ready": True, "why": ""}


def clips_json(multiview: Multiview) -> list:
    """The Clips cut from it, for the strip's lane: each one's span on the
    line, from the picture it carries."""
    out = []
    for clip in multiview.clips.all().order_by("created"):
        picture = clip.picture or {}
        span = picture.get("line") or []
        if len(span) != 2:
            continue
        out.append(
            {"id": str(clip.pk), "title": clip.title, "from": span[0], "until": span[1]}
        )
    return out


def next_name(case) -> str:
    return f"Multiview {case.multiviews.count() + 1}"


def row(multiview: Multiview, asker) -> dict:
    """One card of the Clips tab's Multiviews page."""
    from django.urls import reverse

    cameras = cameras_of(multiview)
    span = span_of(cameras)
    clocked = any(clock_of(one.recording) is not None for one in cameras)
    count = len(cameras)
    cut = multiview.clips.count()
    when = ""
    if span and clocked:
        when = f"{day_words(span[0])}, {hms(span[0])[:5]} to {hms(span[1])[:5]}"
    return {
        "id": str(multiview.pk),
        "name": multiview.name,
        "url": reverse("multiview", args=[multiview.pk]),
        "count": count,
        "count_words": (
            f"{count} camera{'' if count == 1 else 's'}" if count else "No videos yet"
        ),
        "when": when,
        "cut_words": (
            f"{cut} clip{'' if cut == 1 else 's'} cut from it" if cut else ""
        ),
        "made_by": multiview.made_by_name,
        "stills": [
            {
                "name": name_of(one.recording),
                "url": reverse("recording-still", args=[one.recording_id]),
            }
            for one in cameras[:4]
        ],
        "may_change": may_change(multiview.case, asker),
        "may_delete": may_delete(multiview.case, asker),
    }


def rows(case, asker) -> list:
    return [row(one, asker) for one in case.multiviews.all()[:MOST_OF_A_CASE]]


# Changing one ------------------------------------------------------------------


def clean_name(typed: str) -> str:
    return " ".join(str(typed or "").split())[:NAME_MOST]


def create(case, person) -> Multiview:
    return Multiview.objects.create(
        case=case,
        user=person,
        made_by_name=(
            getattr(person, "shown_name", "") or getattr(person, "username", "") or ""
        ),
        name=next_name(case),
    )


def _renumber(multiview: Multiview) -> None:
    for index, one in enumerate(multiview.cameras.all()):
        if one.order != index:
            one.order = index
            one.save(update_fields=["order"])


def add(multiview: Multiview, recording, *, before=None, at=None) -> str:
    """Add one video; the answer is what stands in the way, or nothing.

    `before` is the recording it is dropped in front of, and `at` the moment
    on the line being watched: a video with no clock known lands there, so
    its first frame is on the page at once.
    """
    from core import incidents

    if recording.case_id != multiview.case_id:
        return GONE
    if not incidents.is_video(recording):
        return NO_PICTURE
    if not recording.playback_ready:
        return NOT_READY
    cameras = cameras_of(multiview)
    if any(one.recording_id == recording.pk for one in cameras):
        return ""
    if len(cameras) >= most():
        return TOO_MANY.format(most=most())
    landed = None
    if clock_of(recording) is None:
        span = span_of(cameras)
        landed = float(at) if at is not None else (span[0] if span else 0.0)
    elif cameras and all(clock_of(one.recording) is None for one in cameras):
        # The first camera with a clock: those already here, which have
        # none, keep their distance from each other and move as one to sit
        # with it, so the line stays one stretch of time.
        shift = clock_of(recording) - min(start_of(one) for one in cameras)
        for one in cameras:
            one.landed = float(one.landed or 0.0) + shift
            one.save(update_fields=["landed"])
    order = len(cameras)
    if before is not None:
        for one in cameras:
            if str(one.recording_id) == str(before):
                order = one.order
                break
        for one in cameras:
            if one.order >= order:
                one.order += 1
                one.save(update_fields=["order"])
    MultiviewCamera.objects.create(
        multiview=multiview, recording=recording, order=order, landed=landed
    )
    _renumber(multiview)
    if multiview.sound_id is None:
        multiview.sound = recording
    multiview.save()
    return ""


def take_out(multiview: Multiview, recording_id) -> None:
    multiview.cameras.filter(recording_id=recording_id).delete()
    _renumber(multiview)
    if str(multiview.sound_id) == str(recording_id):
        first = multiview.cameras.first()
        multiview.sound_id = first.recording_id if first else None
    multiview.save()


def move(multiview: Multiview, recording_id, moved: float) -> None:
    """Set how far one camera is moved, to the tenth of a second."""
    moved = max(-MOVE_MOST, min(MOVE_MOST, round(float(moved), 1)))
    multiview.cameras.filter(recording_id=recording_id).update(moved=moved)
    multiview.save()


def reorder(multiview: Multiview, ids: list) -> None:
    """The pictures in the order given; a camera left out keeps its turn
    after those named."""
    known = {str(one.recording_id): one for one in multiview.cameras.all()}
    named = [one for one in dict.fromkeys(str(one) for one in ids) if one in known]
    rest = [one for one in known if one not in named]
    for index, key in enumerate(named + rest):
        one = known[key]
        if one.order != index:
            one.order = index
            one.save(update_fields=["order"])
    multiview.save()


def bring_incident(multiview: Multiview, incident) -> str:
    """An Incident's cameras, each where the Incident has it: a camera the
    Incident moved by hand comes in moved by the same."""
    cameras = list(incident.cameras.select_related("recording"))
    inside = {one.recording_id for one in multiview.cameras.all()}
    fresh = [one for one in cameras if one.recording_id not in inside]
    if len(inside) + len(fresh) > most():
        return TOO_MANY.format(most=most())
    # One camera of the Incident fixes where its clock sits on the line: a
    # camera with a clock of its own, else the line's start.
    anchor = next(
        (
            one
            for one in cameras
            if one.starts_at is not None and clock_of(one.recording) is not None
        ),
        None,
    )
    span = span_of(cameras_of(multiview))
    for camera in fresh:
        problem = add(multiview, camera.recording)
        if problem:
            return problem
        if camera.starts_at is None:
            continue
        place = multiview.cameras.get(recording=camera.recording)
        if anchor is not None:
            want = (
                clock_of(anchor.recording)
                + float(camera.starts_at)
                - float(anchor.starts_at)
            )
        else:
            want = (span[0] if span else 0.0) + float(camera.starts_at)
        if clock_of(camera.recording) is None:
            place.landed = want
            place.save(update_fields=["landed"])
        else:
            drift = round(want - clock_of(camera.recording), 1)
            if drift:
                place.moved = drift
                place.save(update_fields=["moved"])
    return ""

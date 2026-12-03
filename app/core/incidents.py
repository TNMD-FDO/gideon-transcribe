"""Incidents (Phase 6 chapter 1): the cameras of one event, on one clock.

An Incident is a named group of a Case's videos that ran at the same time.
Each camera in it is placed on the Incident clock, the time of day the
cameras burn into their pictures: from its checked stamp, from its sound
matched against a placed camera, from the time its file carries, or by a
person's hand, and the page says which. The Wall plays the placed cameras in
step in the browser; nothing here re-encodes or stores a file. Everything an
Incident is, is rows: this module's two tables and the stamp on the
Recording.

The words are the glossary's: Incident, Incident clock, Placed, Wall. The
pages say camera for a video in an Incident.
"""

from __future__ import annotations

import datetime as dt
import logging
import uuid

from django.db import models, transaction
from django.urls import reverse
from django.utils import timezone

from core import audit, settings_store

log = logging.getLogger("transcribe.incidents")

CATEGORY = audit.Category.CASES

# How a camera came to sit where it does (the Placed pill).
NOT_PLACED = ""
CLOCK = "clock"
CLOCK_UNCHECKED = "clock_unchecked"
SOUND = "sound"
FILE = "file"
HAND = "hand"
# From the clock of its path file (v1.240.0): an in-car unit's file beside
# the video says when its recording began. Settled, as a read clock is.
PATH = "path"
# The app's best guess for a camera with no clock (v1.60.0): its file's time
# when the Incident has a clock and the file carries one, else the
# Incident's start. On the wall, marked Not synced yet, until Sync fixes it.
GUESS = "guess"

PLACED_WORDS = {
    NOT_PLACED: "Not synced yet",
    GUESS: "Not synced yet",
    CLOCK: "From its clock, checked",
    CLOCK_UNCHECKED: "From its clock, unchecked",
    SOUND: "Matched by sound",
    FILE: "From its file, unchecked",
    HAND: "Synced by hand",
    PATH: "From its path file",
}
PLACED_TONES = {
    NOT_PLACED: "warn",
    GUESS: "warn",
    CLOCK: "ok",
    CLOCK_UNCHECKED: "warn",
    SOUND: "ok",
    FILE: "warn",
    HAND: "",
    PATH: "ok",
}
# The states a person has settled, as against the app's guess.
SYNCED = (CLOCK, CLOCK_UNCHECKED, SOUND, FILE, HAND, PATH)

# The sound match's states, on the camera row while one runs.
MATCH_QUEUED = "queued"
MATCH_RUNNING = "running"
MATCH_DONE = "done"
MATCH_FAILED = "failed"

# The sound match's lines, from the probe on the office's own cameras
# (docs/research/sound-match.md, 2026-11-02). Over an unknown shift the
# match is unreliable and its strength says nothing, so a match found over
# the whole range is never applied by itself. Near a known shift (the
# files' own times) it is accurate: within a minute of it, 1.8 or more is
# Clear and applied; within ten minutes, agreeing with that time to two
# seconds at 1.5 or more is Likely and applied; anything else is Unclear,
# shown with the lag and left to the person.
STRONG_MATCH = 1.5
CLEAR_MATCH = 1.8
NEAR_WINDOW = 60.0
WIDE_WINDOW = 600.0
AGREE_SECONDS = 2.0
SURETY_CLEAR = "clear"
SURETY_LIKELY = "likely"
SURETY_UNCLEAR = "unclear"

# How an Incident came to be.
FROM_OFFER = "offer"
BY_HAND = "hand"
# From the case's chronology (Phase 10 chapter 2, v1.167.0).
FROM_CHRONOLOGY = "chronology"
# Built on the Incidents tab's strip, and from the Map tab's circle (Phase
# 12 chapter 8, v1.200.0).
FROM_STRIP = "strip"
FROM_MAP = "map"
HOW_WORDS = {
    BY_HAND: "by hand",
    FROM_OFFER: "from the offer",
    FROM_CHRONOLOGY: "from the chronology",
    FROM_STRIP: "from the strip",
    FROM_MAP: "from the map's circle",
}

DAY = 86400.0


# The switches --------------------------------------------------------------------


def on() -> bool:
    """Incidents as a whole: inside Cases, and the office's own switch."""
    from core import cases

    return bool(cases.folder_management_on() and settings_store.get("incidents"))


def proposed_on() -> bool:
    return bool(on() and settings_store.get("incidents_proposed"))


def wall_size() -> int:
    return int(settings_store.get("incidents_wall"))


def most_cameras() -> int:
    return int(settings_store.get("incidents_most_cameras"))


def stamp_early_on() -> bool:
    from core import assistant

    return bool(
        on() and assistant.stamp_on() and settings_store.get("incidents_stamp_early")
    )


def sound_match_on() -> bool:
    return bool(on() and settings_store.get("incidents_sound_match"))


# The rows -------------------------------------------------------------------------


class Incident(models.Model):
    """One event's cameras in one Case, on one clock."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    case = models.ForeignKey(
        "core.Case", on_delete=models.CASCADE, related_name="incidents"
    )
    name = models.CharField(max_length=200)
    created_by = models.ForeignKey(
        "core.User", on_delete=models.SET_NULL, null=True, blank=True
    )
    created = models.DateTimeField(auto_now_add=True)
    # From the case page's offer, or New incident.
    how = models.CharField(max_length=10, default=BY_HAND)
    # The Incident clock: the second of the day that a camera's starts_at of
    # zero falls on, from the first camera placed from a checked stamp, with
    # the date as that stamp printed it. Null while no camera has a clock, in
    # which case the page counts from the first camera.
    clock_zero = models.FloatField(null=True, blank=True)
    clock_date = models.CharField(max_length=40, blank=True, default="")
    # Whether the clock came from a checked stamp (v1.101.1: with no checked
    # stamp among the cameras, the first unchecked one sets the clock, so the
    # cameras line up by their readings instead of all starting together).
    clock_checked = models.BooleanField(default=True)
    # The camera rows on the Wall, in order, once a person has swapped one;
    # empty means the clock's order.
    wall = models.JSONField(default=list, blank=True)
    # The last Propose events run (chapter 3): its state, why it failed, when
    # it ended, who pressed it, and what it found.
    proposals_state = models.CharField(max_length=10, blank=True, default="")
    proposals_reason = models.CharField(max_length=40, blank=True, default="")
    proposals_at = models.DateTimeField(null=True, blank=True)
    proposals_by = models.ForeignKey(
        "core.User", on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    proposals_found = models.IntegerField(default=0)
    proposals_cameras = models.IntegerField(default=0)
    # Phase 7 chapter 2: how many answers the cap cut, how many proposals the
    # watch phrases found, and what the person asked this run to look for
    # (given to the run alone and cleared when it ends).
    proposals_cut = models.IntegerField(default=0)
    proposals_watch = models.IntegerField(default=0)
    proposals_look_for = models.CharField(max_length=300, blank=True, default="")
    # The run's time expectation, given at the ask (v1.95.0).
    proposals_expectation = models.JSONField(default=dict, blank=True)
    # The Look for run (v1.96.0): whether the last run looked for one thing
    # alone, and when the last full run ended, which "Not yet read" goes by
    # since a Look for run proposes nothing else from a camera.
    proposals_looked = models.BooleanField(default=False)
    proposals_full_at = models.DateTimeField(null=True, blank=True)
    # About this chronology (Phase 7 chapter 1): the office's paragraph
    # before the events, printed on the export's cover and told to the memo.
    about = models.TextField(max_length=2000, blank=True, default="")
    # Made from the case's chronology (Phase 10 chapter 2, v1.167.0): where
    # it came from ("made": the day and the span), the span it covers now on
    # that day ("span"), and each addition from the chronology since
    # ("changes"). Empty on an incident made any other way, until a span of
    # the chronology adds to it.
    from_chronology = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["created"]

    def __str__(self) -> str:
        return self.name

    def has_clock(self) -> bool:
        return self.clock_zero is not None

    def url(self) -> str:
        return reverse("incident", args=[self.case_id, self.pk])


class IncidentCamera(models.Model):
    """One video in an Incident, and where it sits on the clock."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    incident = models.ForeignKey(
        Incident, on_delete=models.CASCADE, related_name="cameras"
    )
    recording = models.ForeignKey(
        "core.Recording", on_delete=models.CASCADE, related_name="incident_cameras"
    )
    # Seconds on the Incident clock at which this camera starts; null while
    # not placed.
    starts_at = models.FloatField(null=True, blank=True)
    placed = models.CharField(max_length=20, blank=True, default=NOT_PLACED)
    placed_by = models.ForeignKey(
        "core.User", on_delete=models.SET_NULL, null=True, blank=True
    )
    placed_at = models.DateTimeField(null=True, blank=True)
    # The sound match, while one runs and after: against which camera, what
    # it found, and how clearly.
    match_state = models.CharField(max_length=10, blank=True, default="")
    match_against = models.ForeignKey(
        "self", on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    match_lag = models.FloatField(null=True, blank=True)
    match_strength = models.FloatField(null=True, blank=True)
    match_reason = models.CharField(max_length=60, blank=True, default="")
    # How surely the match stands (v1.183.0): clear, likely or unclear, by
    # how near a known time it was found and how strongly.
    match_surety = models.CharField(max_length=10, blank=True, default="")
    # Pinned: kept in the Sitting with what it showed whatever else is added
    # (Phase 8 chapter 9). The incident's, and it survives a re-sync.
    pinned = models.BooleanField(default=False)
    # The camera's share of the Sitting, kept so the case page draws the bar
    # without reading a Digest (Phase 8 chapter 10): its record as chapter 9
    # counts it (the Digest, or the transcript), its transcript alone, and
    # when the two were counted. Refreshed when the Digest is newer.
    record_tokens = models.IntegerField(default=0)
    words_tokens = models.IntegerField(default=0)
    record_made_at = models.DateTimeField(null=True, blank=True)
    added = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["added"]
        constraints = [
            models.UniqueConstraint(
                fields=["incident", "recording"], name="one_camera_per_recording"
            )
        ]

    def __str__(self) -> str:
        return self.recording.title

    def is_placed(self) -> bool:
        """On the clock, by a person's or the app's doing: on the wall."""
        return self.starts_at is not None and self.placed != NOT_PLACED

    def is_synced(self) -> bool:
        """Settled, as against the app's guess."""
        return self.starts_at is not None and self.placed in SYNCED

    def length(self) -> float:
        return float(self.recording.duration_seconds or 0.0)

    def ends_at(self) -> float | None:
        return None if self.starts_at is None else self.starts_at + self.length()

    def camera_id(self) -> str:
        """The id the camera burned into its picture, else the recording's title."""
        stamp = self.recording.stamp or {}
        return (stamp.get("camera") or "").strip() or self.recording.title


# The stamp, as a clock -------------------------------------------------------


def is_video(recording) -> bool:
    """A recording with a picture: from the probe, which every checked
    upload carries, and from the copy on disk only for a row whose probe
    says nothing (v1.134.0: the case page and the incident poll had asked
    the disk twice per recording)."""
    from core import media

    probe = recording.probe or {}
    if probe.get("streams"):
        try:
            return media.video_stream(probe) is not None
        except Exception:  # noqa: BLE001 - an odd probe is not a picture
            return False
    playback = recording.playback_path()
    if playback is not None:
        return playback.suffix == ".mp4"
    return False


def videos_of(recordings):
    """These recordings narrowed to the ones that may have a picture, in
    SQL (v1.134.0): a probe with a video stream, or one that says nothing
    about its streams, which is_video then settles row by row."""
    from django.db.models import Q

    return recordings.filter(
        Q(probe__streams__contains=[{"codec_type": "video"}])
        | ~Q(probe__has_key="streams")
    )


def playback_name(recording) -> str:
    """The playback copy's file name from the record, never the disk:
    mp4 for a picture, m4a for sound alone; "" until the copy is ready."""
    if not recording.playback_ready:
        return ""
    return "playback.mp4" if is_video(recording) else "playback.m4a"


def clock_zero_of(recording) -> float | None:
    """The second of the day the recording started at, by its stamp; else None."""
    from core import prompts

    stamp = recording.stamp or {}
    if not stamp.get("time"):
        return None
    seconds = prompts.clock_seconds(stamp.get("time", ""))
    if seconds is None:
        return None
    return float((seconds - int(float(stamp.get("at", 0.0)))) % DAY)


def path_clocks(recording_ids) -> dict:
    """The path files that carry a clock of their own (an in-car unit's),
    by recording id, in one query: the page asks for every camera of an
    incident at once (v1.240.0). Only the clock is read, never the fixes:
    the page asks every few seconds."""
    from core.camera_paths import CameraPath

    return {
        one.recording_id: one
        for one in CameraPath.objects.filter(
            recording_id__in=list(recording_ids), clock_start__isnull=False
        ).only("recording_id", "clock_start", "clock_agrees")
    }


def _path_of(recording, clocks: dict | None = None):
    if clocks is not None:
        return clocks.get(recording.pk)
    return path_clocks([recording.pk]).get(recording.pk)


def path_time_of(recording, clocks: dict | None = None) -> tuple[str, float | None]:
    """When the recording began by its path file's own clock, in the
    office's time: the words and the second of the day; ("", None) when
    it has no path file or the file carries no clock (a body camera's).
    `clocks` is path_clocks' answer when the caller asked already."""
    path = _path_of(recording, clocks)
    if path is None or path.clock_start is None:
        return "", None
    local = timezone.localtime(path.clock_start)
    return local.strftime("%d %b %Y %H:%M:%S"), float(
        local.hour * 3600 + local.minute * 60 + local.second + local.microsecond / 1e6
    )


def stamp_checked(recording) -> bool:
    return bool((recording.stamp or {}).get("checked"))


def plain_date(text: str) -> str:
    """A date as the camera burned it, in the form the rest of the page uses
    (v1.123.0): "11/06/2025" reads "06 Nov 2025"; anything else stays as read.
    Every form the one reader knows, from v1.186.1."""
    from core import prompts

    when = prompts.stamp_date_of(text)
    return when.strftime("%d %b %Y") if when is not None else text


def stamp_words(recording) -> tuple[str, str]:
    """The case page's Clock in the picture cell: the words and the pill's tone."""
    if not is_video(recording):
        return "", ""
    stamp = recording.stamp
    if stamp is None:
        return "not read yet", ""
    if not stamp.get("time"):
        # Many videos carry no clock; that is not a fault, so nothing shows.
        return "", ""
    date = plain_date((stamp.get("date") or "").strip())
    when = f"{date} {stamp['time']}".strip()
    return (
        (f"{when}, checked", "ok")
        if stamp.get("checked")
        else (f"{when}, unchecked", "warn")
    )


def hms(seconds: float) -> str:
    seconds = int(round(seconds)) % int(DAY)
    return f"{seconds // 3600:02d}:{(seconds % 3600) // 60:02d}:{seconds % 60:02d}"


def elapsed(seconds: float) -> str:
    seconds = max(0, int(round(seconds)))
    hours, rest = divmod(seconds, 3600)
    minutes, secs = divmod(rest, 60)
    return f"{hours}:{minutes:02d}:{secs:02d}" if hours else f"{minutes}:{secs:02d}"


def time_of_day(incident: Incident, at: float) -> str:
    """The clock's words at `at` seconds into the Incident."""
    if incident.clock_zero is None:
        return elapsed(at)
    return hms(incident.clock_zero + at)


def _wrapped(seconds: float) -> float:
    """A difference of clock times, taken the short way round midnight."""
    while seconds < -DAY / 2:
        seconds += DAY
    while seconds > DAY / 2:
        seconds -= DAY
    return seconds


def clock_place_of(camera) -> float | None:
    """Where the camera's own clock would put it on the Incident clock, in
    seconds; None when it has no clock read, or the Incident has none. Sync
    by hand says how far a person has moved a camera from here (Phase 13
    chapter 10, v1.255.0)."""
    zero = clock_zero_of(camera.recording)
    if zero is None or camera.incident.clock_zero is None:
        return None
    return _wrapped(zero - camera.incident.clock_zero)


def file_time_of(recording) -> tuple[str, float | None]:
    """The moment the file says recording began, in the office's own time.

    Cameras write it in UTC into the container; the probe keeps it. Shown as
    the clock would show it, and offered as a way to place the camera, marked
    unchecked because nobody has checked it against the picture.
    """
    local = file_moment_of(recording)
    if local is None:
        return "", None
    return local.strftime("%d %b %Y %H:%M:%S"), float(
        local.hour * 3600 + local.minute * 60 + local.second
    )


def file_moment_of(recording) -> dt.datetime | None:
    """The moment the file says it began, in the office's own time; None
    when the file carries none."""
    tags = ((recording.probe or {}).get("format") or {}).get("tags") or {}
    text = tags.get("creation_time") or ""
    if not text:
        return None
    try:
        when = dt.datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=dt.UTC)
    return timezone.localtime(when)


def file_date_of(recording) -> dt.date | None:
    """The day the file says it began (v1.186.0), for the clock match's
    candidates and the day chips' count of what is not on the clock."""
    local = file_moment_of(recording)
    return local.date() if local is not None else None


# The offer -----------------------------------------------------------------------


def _span(recording):
    """(date, start, end) on the clock for a video with a checked stamp, else None."""
    if not is_video(recording) or not stamp_checked(recording):
        return None
    zero = clock_zero_of(recording)
    if zero is None:
        return None
    date = ((recording.stamp or {}).get("date") or "").strip()
    return date, zero, zero + float(recording.duration_seconds or 0.0)


def _chained(spans: list) -> list[list]:
    """Recordings whose spans overlap, chained into groups.

    Takes [(recording, date, start, end)]; a group is two or more.
    """
    groups: list[list] = []
    for date in sorted({one[1] for one in spans}):
        todays = sorted((one for one in spans if one[1] == date), key=lambda o: o[2])
        current: list = []
        reach = None
        for item in todays:
            if current and reach is not None and item[2] <= reach:
                current.append(item)
                reach = max(reach, item[3])
            else:
                if len(current) > 1:
                    groups.append(current)
                current = [item]
                reach = item[3]
        if len(current) > 1:
            groups.append(current)
    return groups


def offer_key(ids) -> str:
    """The key Not these keeps for a set of videos, whether the set came
    from the clocks' overlap (the offer) or from the strip's forming
    bracket (Phase 10 chapter 5): one key, so declining either declines both."""
    return "new:" + ",".join(sorted(str(one) for one in ids))


def _new_key(recordings) -> str:
    return offer_key(one.pk for one in recordings)


def taken_ids(case) -> set:
    """The recordings already a camera of one of the case's incidents, as
    strings: the offer and the strip's forming runs leave them out."""
    return {
        str(one)
        for one in IncidentCamera.objects.filter(incident__case=case).values_list(
            "recording_id", flat=True
        )
    }


def _add_key(incident: Incident, recording) -> str:
    return f"add:{incident.pk}:{recording.pk}"


def offers(case) -> list[dict]:
    """What the case page offers: groups to make, and videos to add to an Incident."""
    from core import sitting

    if not proposed_on():
        return []
    declined = set(case.declined_offers or [])
    in_one = set(
        IncidentCamera.objects.filter(incident__case=case).values_list(
            "recording_id", flat=True
        )
    )
    loose = [one for one in case.recordings.all() if one.pk not in in_one]
    spans = []
    for recording in loose:
        span = _span(recording)
        if span is not None:
            spans.append((recording, *span))
    offered: list[dict] = []
    incidents = list(case.incidents.all())
    # A video that ran during an existing Incident is offered to it first.
    taken: set = set()
    for incident in incidents:
        low, high = span_of(incident)
        if low is None or not incident.has_clock():
            continue
        for recording, date, start, end in spans:
            if date != incident.clock_date or recording.pk in taken:
                continue
            # Where this video would sit on the Incident's clock, and
            # whether that overlaps what is placed already.
            sits = _wrapped(start - incident.clock_zero)
            if sits <= high and sits + (end - start) >= low:
                key = _add_key(incident, recording)
                taken.add(recording.pk)
                if key in declined:
                    continue
                offered.append(
                    {
                        "kind": "add",
                        "key": key,
                        "incident": incident,
                        "recording": recording,
                        "line": (f"1 more video ran during {incident.name}. Add it?"),
                        # The sitting as it would read with the video in
                        # (Phase 8 chapter 10).
                        "sitting": sitting.json_for(incident, [recording]),
                    }
                )
    rest = [one for one in spans if one[0].pk not in taken]
    limit = most_cameras()
    for group in _chained(rest):
        recordings = [one[0] for one in group]
        more = len(recordings) > limit
        recordings = recordings[:limit]
        key = _new_key(recordings)
        if key in declined:
            continue
        date = group[0][1]
        line = f"{len(recordings)} videos ran at the same time on {date}."
        if more:
            line += (
                f" The first {limit} by their clocks are offered; "
                f"an incident holds at most {limit}."
            )
        offered.append(
            {
                "kind": "new",
                "key": key,
                "recordings": recordings,
                "date": date,
                "line": line + " Make them an incident?",
                # The sitting as the incident would read (Phase 8 chapter 10).
                "sitting": sitting.json_for_recordings(recordings),
            }
        )
    return offered


def decline(case, key: str) -> None:
    """Not these: the offer with this key is not shown again."""
    declined = list(case.declined_offers or [])
    if key not in declined:
        declined.append(key)
        case.declined_offers = declined
        case.save(update_fields=["declined_offers"])


# Making and changing an Incident ------------------------------------------------


def units_of(recordings, case=None, heads: dict | None = None) -> list[list]:
    """A vehicle's streams as one camera (Phase 12 chapter 9, v1.205.0): the
    recordings grouped by the first stream they belong to, in order of first
    appearance; a recording with no twin is a unit of its own. `heads` is
    the case's stream_heads when the caller read them already."""
    from core import camera_paths

    recordings = list(recordings)
    if not recordings:
        return []
    if heads is None:
        heads = camera_paths.stream_heads(case or recordings[0].case)
    groups: dict = {}
    order = []
    for one in recordings:
        key = heads.get(str(one.pk), str(one.pk))
        if key not in groups:
            groups[key] = []
            order.append(key)
        groups[key].append(one)
    return [groups[key] for key in order]


def unit_count(recordings, case=None, heads: dict | None = None) -> int:
    return len(units_of(recordings, case, heads))


def within_cap(recordings, case=None, room: int | None = None) -> list:
    """The recordings whose units fit the cap (or the room given), whole
    units first, so a vehicle's streams count as one camera."""
    limit = most_cameras() if room is None else room
    out = []
    for group in units_of(recordings, case)[: max(0, limit)]:
        out.extend(group)
    return out


def make(
    case, name: str, recordings, *, by, how: str = BY_HAND, request=None, details=None
):
    """A new Incident with these videos, the clocked ones placed at once.
    `details` go on the audit row (the chronology's day and span)."""
    recordings = within_cap(recordings, case)
    with transaction.atomic():
        incident = Incident.objects.create(
            case=case,
            name=(name or "").strip()[:200] or "Incident",
            created_by=by,
            how=how,
        )
        _add(incident, recordings, by=by)
    audit.write(
        CATEGORY,
        "incident made",
        actor=by,
        affected_user=case.owner,
        object_type="incident",
        object_id=incident.pk,
        object_label=incident.name,
        request=request,
        case=case.name,
        how=how,
        cameras=len(recordings),
        **(details or {}),
    )
    from core import cases

    cases.note_activity(case, by=by)
    return incident


def _add(incident: Incident, recordings, *, by) -> list[IncidentCamera]:
    """Add cameras and place from their clocks, the checked ones first."""
    made = []
    for recording in recordings:
        camera, _ = IncidentCamera.objects.get_or_create(
            incident=incident, recording=recording
        )
        made.append(camera)
    ordered = sorted(
        made,
        key=lambda one: (
            0 if stamp_checked(one.recording) else 1,
            clock_zero_of(one.recording) or 0.0,
        ),
    )
    for camera in ordered:
        if clock_zero_of(camera.recording) is not None and not camera.is_placed():
            place_from_clock(camera, by=by, quietly=True)
    # Then the path file's own clock (v1.240.0), which the case's clock
    # already goes by: an in-car video arrives where its file says.
    clocks = path_clocks([one.recording_id for one in ordered])
    for camera in ordered:
        if not camera.is_placed() and camera.recording_id in clocks:
            place_from_path(camera, by=by, quietly=True)
    for camera in ordered:
        if not camera.is_placed():
            guess(camera)
    return made


def guess(camera: IncidentCamera) -> None:
    """The app's best guess for a camera with no clock: on the wall, marked
    Not synced yet, so Sync has something to nudge."""
    incident = camera.incident
    _, second = file_time_of(camera.recording)
    if second is None and incident.clock_zero is not None:
        second = _known_start(camera.recording)
    if incident.clock_zero is not None and second is not None:
        starts_at = _wrapped(second - incident.clock_zero)
    else:
        low, _ = span_of(incident)
        starts_at = low if low is not None else 0.0
    camera.starts_at = float(starts_at)
    camera.placed = GUESS
    camera.save(update_fields=["starts_at", "placed"])
    _notes_follow(camera)


def _known_start(recording) -> float | None:
    """Where else the app has a start for a video whose file carries no
    time (v1.240.0): the case's clock, when something placed it there (a
    sound match taken on the case, the minute in a name), else the minute
    in its own file's name. Only ever a guess's start: the camera still
    says Not synced yet."""
    from core import camera_paths, case_chronology

    _date, start, _how = case_chronology.clock_of(recording)
    if start is not None:
        return float(start)
    named = camera_paths.name_moment_of(recording.original_filename)
    if named is None:
        return None
    return float(named.hour * 3600 + named.minute * 60)


def _notes_follow(camera: IncidentCamera) -> None:
    """The camera's note events made right after its place changed (Phase 8
    chapter 11): a note on a synced camera's line is on the Chronology at the
    line's moment, and moves with the camera."""
    from core import notes

    notes.reflect_camera(camera)


# The rounds (Phase 6 chapter 5): what the app tries on a camera, in the
# order that works, before it asks for a hand.
ROUND_CLOCK = "clock"
ROUND_UNCHECKED = "unchecked"
ROUND_PATH = "path"
ROUND_MATCHING = "matching"
ROUND_HAND = "hand"
ROUND_SYNCED = "synced"


def needs_hand_reason(camera: IncidentCamera, clocks: dict | None = None) -> str:
    """Why the app could not sync this camera by itself, in one line, or ""
    while it is synced or the app still has a round to try. `clocks` is
    path_clocks' answer when the page asked for every camera at once."""
    if camera.is_synced():
        return ""
    recording = camera.recording
    if clock_zero_of(recording) is not None:
        # The clock is there: From its clock is one press away.
        return ""
    if path_time_of(recording, clocks)[1] is not None:
        # So is its path file's: From its path file.
        return ""
    if camera.match_state in (MATCH_QUEUED, MATCH_RUNNING):
        return ""
    if camera.match_state == MATCH_FAILED:
        return f"no match: {camera.match_reason or 'the sounds did not line up'}"
    if camera.match_state == MATCH_DONE and camera.match_lag is not None:
        return "a weak match; listen, then use it or nudge it"
    if recording.stamp is None:
        return "the clock has not been read yet"
    if not (recording.stamp or {}).get("time"):
        if not sound_match_on():
            return "no clock in the picture, and Match by sound is off"
        if not any(
            one.is_synced() for one in camera.incident.cameras.exclude(pk=camera.pk)
        ):
            return "no clock in the picture, and no camera in step to match against"
        return "no clock in the picture"
    return "no clock in the picture"


def _match_partner(camera: IncidentCamera) -> IncidentCamera | None:
    """The synced camera that overlaps this one the most; the earlier one on a tie."""
    best = None
    best_overlap = -1.0
    low = camera.starts_at if camera.starts_at is not None else 0.0
    high = low + camera.length()
    for other in camera.incident.cameras.select_related("recording").order_by(
        "starts_at"
    ):
        if other.pk == camera.pk or not other.is_synced() or other.starts_at is None:
            continue
        overlap = min(high, other.ends_at()) - max(low, other.starts_at)
        if overlap > best_overlap:
            best, best_overlap = other, overlap
    return best


def sync_rounds(incident: Incident, cameras, *, by, request=None, force=False) -> dict:
    """Sync all, or Sync ticked: each camera tried in the order that works
    (its clock checked, its clock unchecked, its path file's clock, the
    sound against the camera it overlaps most, then a hand). Returns what
    each round got, by camera id."""
    got: dict[str, str] = {}
    cameras = list(cameras)
    clocks = path_clocks([one.recording_id for one in cameras])
    for camera in cameras:
        if camera.is_synced() and not force:
            got[str(camera.pk)] = ROUND_SYNCED
            continue
        if clock_zero_of(camera.recording) is not None:
            place_from_clock(camera, by=by, request=request)
            camera.refresh_from_db()
            got[str(camera.pk)] = (
                ROUND_CLOCK if camera.placed == CLOCK else ROUND_UNCHECKED
            )
            continue
        if camera.recording_id in clocks and place_from_path(
            camera, by=by, request=request
        ):
            got[str(camera.pk)] = ROUND_PATH
            continue
        partner = _match_partner(camera) if sound_match_on() else None
        if partner is not None and ask_for_match(camera, partner, by=by):
            got[str(camera.pk)] = ROUND_MATCHING
            continue
        got[str(camera.pk)] = ROUND_HAND
    return got


def unconfirmed(incident: Incident) -> list:
    """The cameras whose clock is not confirmed (v1.129.3): read once and
    not checked by the second frame, or not read at all, with a picture."""
    return [
        camera
        for camera in incident.cameras.select_related("recording").order_by("starts_at")
        if is_video(camera.recording) and not stamp_checked(camera.recording)
    ]


def check_clocks(incident: Incident, *, by) -> int:
    """Check the clocks (v1.129.3): read every unconfirmed camera's clock
    again, one after another on the engine worker, so a stamp read before
    the app could read its form (a zone after the time) is confirmed
    without a press per camera. Returns how many reads were queued."""
    queued = 0
    for camera in unconfirmed(incident):
        if read_again(camera.recording, by=by):
            queued += 1
    return queued


def match_many(cameras, against: IncidentCamera, *, by) -> int:
    """Sync ticked by the sound (v1.129.3): every ticked camera matched by
    its audio against one anchor the person chose, so a set of cameras the
    clocks placed to the second falls into step to a fraction of one.
    Returns how many matches were queued."""
    queued = 0
    for camera in cameras:
        if camera.pk == against.pk:
            continue
        if ask_for_match(camera, against, by=by):
            queued += 1
    return queued


def rounds_line(got: dict) -> str:
    """The state line: "Syncing 6 cameras: 3 from their clocks, 1 matching
    the sound, 2 need a hand"."""
    counts = {
        key: 0
        for key in (
            ROUND_CLOCK,
            ROUND_UNCHECKED,
            ROUND_PATH,
            ROUND_MATCHING,
            ROUND_HAND,
            ROUND_SYNCED,
        )
    }
    for value in got.values():
        counts[value] = counts.get(value, 0) + 1
    tried = len(got) - counts[ROUND_SYNCED]
    if not tried:
        return "Every camera is synced already."
    parts = []
    clocks = counts[ROUND_CLOCK] + counts[ROUND_UNCHECKED]
    if clocks:
        parts.append(
            f"{clocks} from "
            + ("its clock" if clocks == 1 else "their clocks")
            + (
                f" ({counts[ROUND_UNCHECKED]} read once)"
                if counts[ROUND_UNCHECKED]
                else ""
            )
        )
    if counts[ROUND_PATH]:
        parts.append(
            f"{counts[ROUND_PATH]} from "
            + ("its path file" if counts[ROUND_PATH] == 1 else "their path files")
        )
    if counts[ROUND_MATCHING]:
        parts.append(f"{counts[ROUND_MATCHING]} matching the sound")
    if counts[ROUND_HAND]:
        parts.append(
            f"{counts[ROUND_HAND]} need{'s' if counts[ROUND_HAND] == 1 else ''} a hand"
        )
    return (
        f"Syncing {tried} camera{'' if tried == 1 else 's'}: " + ", ".join(parts) + "."
    )


def guess_the_unplaced(incident: Incident, cameras=None) -> None:
    """Cameras added before v1.60.0 with no place yet get the guess when the
    page next draws them; `cameras` is the list the page loaded."""
    if cameras is None:
        cameras = incident.cameras.select_related("recording")
    for camera in cameras:
        if not camera.is_placed():
            guess(camera)


def add_cameras(incident: Incident, recordings, *, by, request=None) -> int:
    recordings = [
        one
        for one in recordings
        if not IncidentCamera.objects.filter(incident=incident, recording=one).exists()
    ]
    already = [one.recording for one in incident.cameras.select_related("recording")]
    room = most_cameras() - unit_count(already, incident.case)
    recordings = within_cap(recordings, incident.case, room)
    if not recordings:
        return 0
    _add(incident, recordings, by=by)
    _changed(incident, by, request, what="cameras added", count=len(recordings))
    return len(recordings)


def remove_camera(camera: IncidentCamera, *, by, request=None) -> None:
    from core import notes

    incident = camera.incident
    # Its note events go with it (chapter 11); a person's events stay, without
    # their camera.
    notes.drop_note_events(camera.recording, incident)
    camera.delete()
    _changed(incident, by, request, what="camera removed")


def set_about(incident: Incident, about: str, *, by, request=None) -> None:
    """About this chronology, saved; the row says only that it changed."""
    # One line per line typed, the spacing tidied, blank lines dropped.
    cleaned = "\n".join(
        " ".join(line.split()) for line in (about or "").splitlines() if line.strip()
    )[:2000]
    incident.about = cleaned
    incident.save(update_fields=["about"])
    _changed(incident, by, request, about=True)


def rename(incident: Incident, name: str, *, by, request=None) -> None:
    incident.name = (name or "").strip()[:200] or incident.name
    incident.save(update_fields=["name"])
    _changed(incident, by, request, what="renamed")


def pin(camera: IncidentCamera, pinned: bool, *, by, request=None) -> None:
    """Always read what it showed, or Read it like the others (Phase 8
    chapter 9): the camera kept in the Sitting with its Digest whatever else
    is added. One audit row each way."""
    if camera.pinned == pinned:
        return
    camera.pinned = pinned
    camera.save(update_fields=["pinned"])
    audit.write(
        CATEGORY,
        "Camera pinned" if pinned else "Camera unpinned",
        actor=by,
        affected_user=camera.incident.case.owner,
        object_type="incident",
        object_id=camera.incident.pk,
        object_label=camera.incident.name,
        request=request,
        case=camera.incident.case.name,
        camera=camera.camera_id(),
    )


def _changed(incident: Incident, by, request, **details) -> None:
    audit.write(
        CATEGORY,
        "incident changed",
        actor=by,
        affected_user=incident.case.owner,
        object_type="incident",
        object_id=incident.pk,
        object_label=incident.name,
        request=request,
        case=incident.case.name,
        **details,
    )
    from core import cases

    cases.note_activity(incident.case, by=by)


def delete(incident: Incident, *, by, request=None) -> None:
    """The Incident, its placements and nothing else: never a recording."""
    case = incident.case
    name = incident.name
    # A report whose only home was this incident goes with it, with its own
    # row (v1.131.0); one that is also about a camera's recording stays.
    from core import documents

    for document in documents.Document.objects.filter(
        incident=incident, recording__isnull=True
    ):
        documents.remove(document, by=by, request=request)
    incident.delete()
    audit.write(
        CATEGORY,
        "incident deleted",
        actor=by,
        affected_user=case.owner,
        object_type="incident",
        object_label=name,
        request=request,
        case=case.name,
    )


def left_the_case(recording) -> None:
    """A recording deleted or moved out leaves its Incident, and its note
    events leave the Chronology (chapter 11); the notes stay on the lines."""
    from core import notes

    notes.drop_note_events(recording)
    IncidentCamera.objects.filter(recording=recording).delete()


# Placing ----------------------------------------------------------------------------


def _events_follow(camera: IncidentCamera, was: float | None) -> int:
    """The camera's own events move with it (v1.131.0).

    An event made from a camera's line carries the incident second of that
    moment; placed again, the camera's lines and note events moved and its
    accepted events did not. Note events follow through the notes; the rest
    are shifted by the move. Nothing moves on a first placement.
    """
    if was is None or camera.starts_at is None:
        return 0
    delta = float(camera.starts_at) - float(was)
    if not delta:
        return 0
    from django.db.models import F

    from core.chronology import Event

    own = Event.objects.filter(
        camera=camera, segment__isnull=True, moment_note__isnull=True
    )
    moved = own.update(at=F("at") + delta)
    own.filter(until__isnull=False).update(until=F("until") + delta)
    return moved


def _followers_follow(incident: Incident, *, by, request) -> None:
    """Cameras matched by sound sit their lag after their anchor; when the
    anchor moved, they move too (v1.131.0)."""
    for follower in (
        incident.cameras.filter(placed=SOUND, match_against__isnull=False)
        .exclude(match_lag=None)
        .select_related("match_against")
    ):
        anchor = IncidentCamera.objects.get(pk=follower.match_against_id)
        if not anchor.is_synced():
            continue
        wanted = anchor.starts_at + follower.match_lag
        if abs(wanted - float(follower.starts_at or 0.0)) < 0.001:
            continue
        _placed(follower, SOUND, wanted, by=by, request=request, quietly=True)


def _placed(
    camera: IncidentCamera, how: str, starts_at: float, *, by, request, quietly
):
    was = camera.starts_at if camera.is_placed() else None
    camera.starts_at = float(starts_at)
    camera.placed = how
    camera.placed_by = by
    camera.placed_at = timezone.now()
    camera.save(update_fields=["starts_at", "placed", "placed_by", "placed_at"])
    _notes_follow(camera)
    _events_follow(camera, was)
    if not quietly:
        audit.write(
            CATEGORY,
            "camera placed",
            actor=by,
            affected_user=camera.incident.case.owner,
            object_type="recording",
            object_id=camera.recording_id,
            object_label=camera.recording.title,
            request=request,
            incident=camera.incident.name,
            how=how,
        )
        from core import cases

        cases.note_activity(camera.incident.case, by=by)


def place_from_clock(
    camera: IncidentCamera, *, by, request=None, quietly: bool = False
) -> bool:
    """From the stamp; the first checked clock sets the Incident's."""
    zero = clock_zero_of(camera.recording)
    if zero is None:
        return False
    incident = camera.incident
    checked = stamp_checked(camera.recording)
    if incident.clock_zero is None:
        # The first clock sets the Incident's, checked or not (v1.101.1): an
        # unchecked one is said to be unchecked on the page, since a later
        # camera's checked reading says nothing about this one's.
        incident.clock_zero = zero
        incident.clock_date = ((camera.recording.stamp or {}).get("date") or "").strip()
        incident.clock_checked = checked
        incident.save(update_fields=["clock_zero", "clock_date", "clock_checked"])
        _placed(
            camera,
            CLOCK if checked else CLOCK_UNCHECKED,
            0.0,
            by=by,
            request=request,
            quietly=quietly,
        )
        return True
    if camera.placed in (CLOCK, CLOCK_UNCHECKED) and camera.starts_at == 0.0:
        # The camera that set the clock, read again (v1.102.0): the clock
        # takes its new reading, date and checked flag. When the time moved,
        # the cameras placed by their clocks or their files follow it; a
        # place by hand or by the sound is relative to this camera and stands.
        moved = zero != incident.clock_zero
        incident.clock_zero = zero
        incident.clock_date = ((camera.recording.stamp or {}).get("date") or "").strip()
        incident.clock_checked = checked
        incident.save(update_fields=["clock_zero", "clock_date", "clock_checked"])
        _placed(
            camera,
            CLOCK if checked else CLOCK_UNCHECKED,
            0.0,
            by=by,
            request=request,
            quietly=quietly,
        )
        if moved:
            others = incident.cameras.exclude(pk=camera.pk).select_related("recording")
            for other in others:
                if other.placed in (CLOCK, CLOCK_UNCHECKED):
                    theirs = clock_zero_of(other.recording)
                elif other.placed == FILE:
                    _, theirs = file_time_of(other.recording)
                elif other.placed == PATH:
                    _, theirs = path_time_of(other.recording)
                else:
                    continue
                if theirs is not None:
                    _placed(
                        other,
                        other.placed,
                        _wrapped(theirs - zero),
                        by=by,
                        request=request,
                        quietly=True,
                    )
            _followers_follow(incident, by=by, request=request)
        return True
    _placed(
        camera,
        CLOCK if checked else CLOCK_UNCHECKED,
        _wrapped(zero - incident.clock_zero),
        by=by,
        request=request,
        quietly=quietly,
    )
    return True


def place_from_file(camera: IncidentCamera, *, by, request=None) -> bool:
    """From the time the file carries; needs the Incident to have a clock."""
    incident = camera.incident
    _, second = file_time_of(camera.recording)
    if second is None or incident.clock_zero is None:
        return False
    _placed(
        camera,
        FILE,
        _wrapped(second - incident.clock_zero),
        by=by,
        request=request,
        quietly=False,
    )
    return True


def place_from_path(
    camera: IncidentCamera, *, by, request=None, quietly: bool = False
) -> bool:
    """From the clock of its path file (v1.240.0): an in-car unit's file
    says when its recording began, and the case's clock goes by it already
    (Phase 12 chapter 2). With no clock on the Incident yet, this one sets
    it, said to be checked when the file's first and last readings agree.
    False when the recording has no such file."""
    path = _path_of(camera.recording)
    _, second = path_time_of(camera.recording, {camera.recording_id: path})
    if second is None:
        return False
    incident = camera.incident
    if incident.clock_zero is None:
        incident.clock_zero = second
        incident.clock_date = timezone.localtime(path.clock_start).strftime("%m/%d/%Y")
        incident.clock_checked = bool(path.clock_agrees)
        incident.save(update_fields=["clock_zero", "clock_date", "clock_checked"])
    _placed(
        camera,
        PATH,
        _wrapped(second - incident.clock_zero),
        by=by,
        request=request,
        quietly=quietly,
    )
    return True


def path_file_changed(recording, *, by) -> int:
    """A path file was added to, replaced on or taken off a video that sits
    in incidents (v1.240.0). Where the app's own guess stands, or an
    earlier path file's place, the camera takes the file's clock; where the
    file that placed it has gone or carries no clock, it goes back to the
    guess. A place from the picture's clock, by the sound, by hand or from
    the file's time stands. Returns how many cameras moved."""
    moved = 0
    for camera in recording.incident_cameras.select_related("incident", "recording"):
        if camera.placed not in (NOT_PLACED, GUESS, PATH):
            continue
        if place_from_path(camera, by=by, quietly=True):
            moved += 1
        elif camera.placed == PATH:
            guess(camera)
            moved += 1
    return moved


def catch_up_path_places() -> int:
    """Once, at the upgrade to v1.240.0: every incident camera the app had
    only guessed at, whose path file carries a clock, takes it, under the
    name of whoever added the file. Nothing settled moves. Returns how
    many were placed."""
    from core.camera_paths import CameraPath

    placed = 0
    for path in CameraPath.objects.filter(clock_start__isnull=False).select_related(
        "recording", "added_by"
    ):
        for camera in path.recording.incident_cameras.select_related(
            "incident", "recording"
        ):
            if camera.placed not in (NOT_PLACED, GUESS):
                continue
            try:
                if place_from_path(camera, by=path.added_by, quietly=True):
                    placed += 1
            except Exception:  # noqa: BLE001 - one odd file must not stop the rest
                log.exception("catch-up path place of camera %s failed", camera.pk)
    return placed


def place_by_hand(
    camera: IncidentCamera, starts_at: float, *, by, request=None
) -> None:
    _placed(camera, HAND, starts_at, by=by, request=request, quietly=False)


def apply_match(camera: IncidentCamera, *, by, request=None) -> bool:
    """A finished sound match, taken: the camera sits its lag after the other."""
    against = camera.match_against
    if camera.match_state != MATCH_DONE or camera.match_lag is None or against is None:
        return False
    if not against.is_synced():
        return False
    _placed(
        camera,
        SOUND,
        against.starts_at + camera.match_lag,
        by=by,
        request=request,
        quietly=False,
    )
    return True


def ask_for_match(camera: IncidentCamera, against: IncidentCamera, *, by) -> bool:
    """Queue the sound match on the media worker."""
    if not sound_match_on() or not against.is_synced() or against.pk == camera.pk:
        return False
    camera.match_state = MATCH_QUEUED
    camera.match_against = against
    camera.match_lag = None
    camera.match_strength = None
    camera.match_reason = ""
    camera.save(
        update_fields=[
            "match_state",
            "match_against",
            "match_lag",
            "match_strength",
            "match_reason",
        ]
    )
    from core import tasks

    transaction.on_commit(lambda: tasks.match_sound.defer(camera_id=str(camera.pk)))
    return True


def run_match(camera: IncidentCamera) -> None:
    """The worker's side: compare the two ASR audio files and keep the result."""
    from core import sound_match

    against = camera.match_against
    placed_then = camera.placed_at
    camera.match_state = MATCH_RUNNING
    camera.save(update_fields=["match_state"])
    try:
        if against is None:
            raise sound_match.NoMatch("no camera to match against")
        mine = _first_side_audio(camera.recording)
        theirs = _first_side_audio(against.recording)
        expected = None
        _, my_file = file_time_of(camera.recording)
        _, their_file = file_time_of(against.recording)
        if my_file is not None and their_file is not None:
            expected = _wrapped(my_file - their_file)
        found, surety = _match_near(theirs, mine, expected)
    except sound_match.NoMatch as why:
        camera.match_state = MATCH_FAILED
        camera.match_reason = str(why)[:60]
        camera.save(update_fields=["match_state", "match_reason"])
        return
    except Exception as why:  # noqa: BLE001 - the page says it failed, the log says why
        log.warning("the sound match of camera %s failed: %s", camera.pk, why)
        camera.match_state = MATCH_FAILED
        camera.match_reason = "the match failed"
        camera.save(update_fields=["match_state", "match_reason"])
        return
    camera.match_state = MATCH_DONE
    camera.match_lag = found.lag
    camera.match_strength = found.strength
    camera.match_surety = surety
    camera.match_reason = ""
    camera.save(
        update_fields=[
            "match_state",
            "match_lag",
            "match_strength",
            "match_surety",
            "match_reason",
        ]
    )
    if surety in (SURETY_CLEAR, SURETY_LIKELY):
        # Not over a placement made while the match ran (v1.131.0): a hand
        # placed meanwhile stands, as it does for a clock read again.
        now = (
            IncidentCamera.objects.filter(pk=camera.pk)
            .values_list("placed_at", flat=True)
            .first()
        )
        if now == placed_then:
            apply_match(camera, by=camera.placed_by)
        else:
            log.info("camera %s was placed while its match ran; left", camera.pk)


def _match_near(theirs, mine, expected):
    """The match the way the probe found it trustworthy (v1.183.0): near
    the files' own shift first, then wider, else over the whole range as
    Unclear. Returns the match and its surety."""
    from core import sound_match

    if expected is None:
        return sound_match.lag_between(theirs, mine), SURETY_UNCLEAR
    near = None
    try:
        near = sound_match.lag_between(
            theirs, mine, expected=expected, window=NEAR_WINDOW
        )
    except sound_match.NoMatch:
        near = None
    if near is not None and near.strength >= CLEAR_MATCH:
        return near, SURETY_CLEAR
    wide = sound_match.lag_between(theirs, mine, expected=expected, window=WIDE_WINDOW)
    if abs(wide.lag - expected) <= AGREE_SECONDS and wide.strength >= STRONG_MATCH:
        return wide, SURETY_LIKELY
    if near is not None and near.strength >= wide.strength:
        return near, SURETY_UNCLEAR
    return wide, SURETY_UNCLEAR


SURETY_WORDS = {
    SURETY_CLEAR: (
        "Clear",
        "the sound lines up within a minute of the file's own time",
        "ok",
    ),
    SURETY_LIKELY: ("Likely", "the sound lines up near the file's own time", ""),
    SURETY_UNCLEAR: ("Unclear", "the sound lines up, but not clearly", "warn"),
}


def surety_of(camera: IncidentCamera, clocks: dict | None = None) -> dict:
    """How surely a camera sits where it does (v1.183.0): a word, why, and a
    tone, from how it was placed and, for a sound match, how the match was
    found. Shown beside the placed pill everywhere the pill is. `clocks`
    is path_clocks' answer when the page asked for every camera at once."""
    how = camera.placed
    if how == CLOCK:
        word, why, tone = "Clear", "from its clock, checked on two frames", "ok"
    elif how == CLOCK_UNCHECKED:
        word, why, tone = "Likely", "from its clock, read once", ""
    elif how == SOUND:
        word, why, tone = SURETY_WORDS.get(
            camera.match_surety or SURETY_UNCLEAR, SURETY_WORDS[SURETY_UNCLEAR]
        )
        if (camera.match_surety or SURETY_UNCLEAR) == SURETY_UNCLEAR:
            why = "placed by hand on a match that was not clear"
    elif how == HAND:
        word, why, tone = "As typed", "synced by hand", ""
    elif how == FILE:
        word, why, tone = (
            "Unchecked",
            "from its file's own time, checked by nobody",
            "warn",
        )
    elif how == PATH:
        # The map's own words for the same clock (Phase 12 chapter 2).
        from core import camera_paths

        path = _path_of(camera.recording, clocks)
        word, why, tone = (
            camera_paths.SURETY_PATH_CLEAR
            if path is not None and path.clock_agrees
            else camera_paths.SURETY_PATH_ONCE
        )
    else:
        word, why, tone = "Not placed", "", "warn"
    return {"word": word, "why": why, "tone": tone}


def _first_side_audio(recording):
    from core import sound_match

    side = recording.sides.order_by("number").first()
    path = side.asr_path if side is not None else None
    if path is None or not path.exists():
        raise sound_match.NoMatch("no sound to compare")
    return path


# The clock's words and the page's state ----------------------------------------------


def span_of(incident: Incident, cameras=None) -> tuple[float | None, float | None]:
    """Where the placed cameras start and end on the Incident clock;
    `cameras` is the incident's list when the page loaded it (v1.134.0)."""
    if cameras is None:
        cameras = incident.cameras.select_related("recording")
    placed = [one for one in cameras if one.is_placed()]
    if not placed:
        return None, None
    return min(one.starts_at for one in placed), max(one.ends_at() for one in placed)


def span_words(incident: Incident, cameras=None) -> str:
    low, high = span_of(incident, cameras)
    if low is None:
        return "no camera placed"
    if incident.clock_zero is None:
        return f"{elapsed(high - low)} from the first camera; no camera clock"
    date = f"{incident.clock_date} " if incident.clock_date else ""
    return f"{date}{time_of_day(incident, low)} to {time_of_day(incident, high)}"


def placed_words(incident: Incident, cameras=None) -> tuple[str, str]:
    """ "3 of 4 synced", and the pill's tone; `cameras` is the incident's
    list when the page loaded it already (v1.134.0)."""
    if cameras is None:
        cameras = list(incident.cameras.all())
    cameras = list(cameras)
    synced = sum(1 for one in cameras if one.is_synced())
    if not cameras:
        return "no cameras", "warn"
    words = f"{synced} of {len(cameras)} synced"
    return words, "ok" if synced == len(cameras) else "warn"


def strip_rows(case) -> list[dict]:
    """The case page's Incidents strip, one line per Incident. The cameras
    and the event counts for every incident at once (v1.134.0)."""
    from django.db.models import Count, Exists, OuterRef

    from core import incident_assistant, sitting
    from core.camera_paths import CameraPath
    from core.chronology import Event

    cameras: dict = {}
    # Whether the camera has a path file (Phase 12 chapter 1), in this query.
    for camera in (
        IncidentCamera.objects.filter(incident__case=case)
        .select_related("recording")
        .annotate(
            on_map=Exists(
                CameraPath.objects.filter(recording_id=OuterRef("recording_id"))
            )
        )
    ):
        cameras.setdefault(camera.incident_id, []).append(camera)
    events = {
        row["incident"]: row["n"]
        for row in Event.objects.filter(incident__case=case, proposed=False)
        .order_by()
        .values("incident")
        .annotate(n=Count("id"))
    }
    rows = []
    for incident in case.incidents.all():
        own = cameras.get(incident.pk, [])
        words, tone = placed_words(incident, own)
        rows.append(
            {
                "incident": incident,
                "cameras": len(own),
                "span": span_words(incident, own),
                "placed": words,
                "tone": tone,
                "events": events.get(incident.pk, 0),
                "memo": incident_assistant.memo_line(incident),
                "url": incident.url(),
                "on_map": any(camera.on_map for camera in own),
                # The sitting in small (Phase 8 chapter 10), from the kept shares.
                "sitting": sitting.json_for(incident),
            }
        )
    return rows


def incident_of(recording) -> IncidentCamera | None:
    return (
        IncidentCamera.objects.filter(recording=recording)
        .select_related("incident")
        .first()
    )


def link_for(recording) -> dict | None:
    """All cameras: where the Incident page opens for this recording, or None."""
    if not on():
        return None
    camera = incident_of(recording)
    if camera is None or not camera.is_placed():
        return None
    # A guessed camera is on the wall but not in step: All cameras waits.
    if not camera.is_synced():
        return None
    return {
        "url": camera.incident.url(),
        "starts_at": camera.starts_at,
        "name": camera.incident.name,
    }


def all_cameras_url(recording, seconds: float) -> str:
    """The Incident page at this recording's moment, or ""."""
    return url_at(link_for(recording), seconds)


def url_at(link: dict | None, seconds: float) -> str:
    """All cameras at a moment, from a link link_for or links_in gave; or ""."""
    if link is None:
        return ""
    return f"{link['url']}?t={link['starts_at'] + float(seconds):.2f}"


def links_in(case) -> dict:
    """Every synced camera's All cameras link in one Case, by recording id, in
    one query (Phase 9 chapter 1): what link_for gives, for a page that draws
    hundreds of rows."""
    if not on():
        return {}
    links = {}
    for camera in IncidentCamera.objects.filter(incident__case=case).select_related(
        "incident"
    ):
        if camera.recording_id in links or not camera.is_placed():
            continue
        if not camera.is_synced():
            continue
        links[camera.recording_id] = {
            "url": camera.incident.url(),
            "starts_at": camera.starts_at,
            "name": camera.incident.name,
        }
    return links


def wall_of(
    incident: Incident, cameras=None, heads: dict | None = None
) -> list[IncidentCamera]:
    """The cameras on the Wall, in the person's order or the clock's;
    `cameras` is the incident's list when the page loaded it (v1.134.0)."""
    if cameras is None:
        cameras = incident.cameras.select_related("recording")
    placed = sorted(
        (one for one in cameras if one.is_placed()),
        key=lambda one: (one.starts_at, one.added),
    )
    by_id = {str(one.pk): one for one in placed}
    chosen = [by_id[key] for key in (incident.wall or []) if key in by_id]
    for one in placed:
        if one not in chosen:
            chosen.append(one)
    # The wall counts units (v1.205.0): a vehicle's streams are its tiles.
    from core import camera_paths

    if heads is None:
        heads = camera_paths.stream_heads(incident.case)
    out: list[IncidentCamera] = []
    units: set = set()
    for one in chosen:
        key = heads.get(str(one.recording_id), str(one.recording_id))
        if key not in units and len(units) >= wall_size():
            continue
        units.add(key)
        out.append(one)
    return out


def set_wall(incident: Incident, camera_ids: list[str]) -> None:
    incident.wall = [str(one) for one in camera_ids][: wall_size()]
    incident.save(update_fields=["wall"])


# The stamp, read early ------------------------------------------------------------


def wants_early_stamp(recording) -> bool:
    return bool(
        recording.case_id
        and recording.playback_ready
        and recording.stamp is None
        and is_video(recording)
        and stamp_early_on()
    )


def after_playback(recording) -> None:
    """The playback copy landed: read the stamp now, when the office says so."""
    if not wants_early_stamp(recording):
        return
    from core import engine, tasks

    if not engine.is_reachable():
        return
    tasks.read_stamp_early.defer(recording_id=str(recording.pk))


def read_again(recording, *, by) -> bool:
    """Read the clock again, on request (v1.101.0): queued for the engine
    worker, whatever was read before. False while a read is already
    waiting, or the recording has no picture."""
    from core import engine, tasks

    if not is_video(recording) or not engine.is_reachable() or stamp_reading(recording):
        return False
    tasks.read_stamp_again.defer(
        recording_id=str(recording.pk), by_id=str(by.pk) if by else ""
    )
    return True


def stamp_reading(recording) -> bool:
    """Whether a read of this recording's clock is waiting or running, from
    the queue's own table; no on a table that cannot be read."""
    return str(recording.pk) in stamp_reading_in([recording.pk])


def stamp_reading_in(recording_ids) -> set[str]:
    """The ids, as strings, of these recordings whose clock is being read,
    in one query for all of them (v1.134.0); none on a table that cannot
    be read."""
    if not recording_ids:
        return set()
    try:
        from procrastinate.contrib.django.models import ProcrastinateJob

        return {
            str(one.get("recording_id", ""))
            for one in ProcrastinateJob.objects.filter(
                task_name="read_stamp_again",
                status__in=("todo", "doing"),
                args__recording_id__in=[str(one) for one in recording_ids],
            ).values_list("args", flat=True)
        }
    except Exception:  # noqa: BLE001 - the table is the queue's, not the app's
        return set()


def read_early(recording) -> None:
    """The task's side."""
    from core import assistant

    recording.refresh_from_db()
    if recording.stamp is not None or not is_video(recording):
        return
    assistant.read_stamp(recording, asked_by=None)

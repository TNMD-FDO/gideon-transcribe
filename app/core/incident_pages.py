"""The Incident page and its endpoints (Phase 6 chapter 1).

A page of its own inside a case, in the Speakers page's shape: the Wall of
cameras playing in step, one transport, one clock, the strip across the
width, and the Cameras and Details tabs. The browser keeps the cameras in
step; this side keeps the rows and says what each camera is.
"""

from __future__ import annotations

import datetime as dt
import uuid

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.http import Http404, HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from core import (
    camera_paths,
    case_bar,
    cases,
    chronology,
    documents,
    engine,
    home,
    incident_assistant,
    incident_chat,
    incident_clips,
    incidents,
    media,
    numbers,
    settings_store,
    sharing,
    sitting,
    timeline_report,
)
from core.case_pages import _their_case
from core.incidents import Incident, IncidentCamera
from core.media_access import playback_url
from core.recordings import Recording
from core.viewer import colour_for


def _on_or_404() -> None:
    if not incidents.on():
        raise Http404("Incidents are off")


def _incident(request, case_id, incident_id) -> tuple:
    _on_or_404()
    case = _their_case(request, case_id)
    incident = get_object_or_404(Incident, pk=incident_id, case=case)
    return case, incident


@login_required
def page(request: HttpRequest, case_id, incident_id) -> HttpResponse:
    case, incident = _incident(request, case_id, incident_id)
    role = case.role_of(request.user)
    if role != "admin":
        cases.note_activity(case, by=request.user)
    if role == "collaborator":
        sharing.note_opened(case, request.user)
    state = state_json(incident, request.user)
    map_url = camera_paths.incident_map_url(incident)
    # The map pane (Phase 12 chapter 5): the same map as the Map tab's, on a
    # Map panel following this page's clock, when a camera has a path file.
    map_pane = {}
    if map_url:
        from core.case_pages import _map_context

        map_pane = _map_context(case, request.user)
    return render(
        request,
        "incident.html",
        {
            "page": "cases",
            "case_bar": case_bar.bar(case, on="incidents", here=incident.name),
            "case": case,
            "here_case": home.here_case_for(request.user, case),
            "incident": incident,
            "role": role,
            "state": state,
            # On the map (Phase 12 chapter 1): the Map tab scoped to this
            # incident, when a camera of it has a path file.
            "map_url": map_url,
            "map_pane": bool(map_url),
            **map_pane,
            # Ask Gideon (Phase 7 chapter 5).
            "gideon_on": bool(incident_chat.on() and engine.is_reachable()),
            "gideon_why": (
                "The incident chat is off."
                if not incident_chat.on()
                else (
                    ""
                    if engine.is_reachable()
                    else engine.WHAT_TO_SAY[engine.UNREACHABLE]
                )
            ),
            "at": _asked_moment(request, incident, state),
            # A citation's words, for the event box to open with (chapter 2):
            # the line at the moment of the cited recording, read again here
            # by its id (v1.130.0) rather than carried in the URL.
            "event_words": _cited_words(request, incident),
            # A search hit opens on a tab, at a paragraph (Phase 7 chapter 3).
            "open_tab": request.GET.get("tab", "")
            if request.GET.get("tab")
            in ("chronology", "memo", "cameras", "details", "map")
            else "",
            "para": _number(request.GET.get("para", "")),
        },
    )


@login_required
def chat_state(request: HttpRequest, case_id, incident_id) -> JsonResponse:
    """Gideon on the incident page (Phase 7 chapter 5): the conversations."""
    from core import incident_chat

    _, incident = _incident(request, case_id, incident_id)
    return JsonResponse(incident_chat.state_json(incident, request.user))


@login_required
@require_POST
def new_chat(request: HttpRequest, case_id, incident_id) -> JsonResponse:
    from core import incident_chat

    case, incident = _incident(request, case_id, incident_id)
    if not incident_chat.on():
        return JsonResponse({"error": "the incident chat is off"}, status=403)
    chat = incident_chat.new_chat(incident, by=request.user)
    cases.note_activity(case, by=request.user)
    return JsonResponse({"id": str(chat.pk)})


def _number(text: str) -> str:
    try:
        return str(max(0, int(text)))
    except (TypeError, ValueError):
        return ""


def _cited_words(request: HttpRequest, incident) -> str:
    """The cited line for the event box: ?cite=<recording> names a camera of
    this incident and ?t= its moment on the incident clock; the line is read
    from the record."""
    from core.case_chat_pages import _line_at

    cited = request.GET.get("cite", "")
    if cited:
        try:
            uuid.UUID(cited)
        except ValueError:
            return ""
        camera = incident.cameras.filter(recording_id=cited).first()
        if camera is None or camera.starts_at is None:
            return ""
        try:
            at = float(request.GET.get("t", ""))
        except ValueError:
            return ""
        own = at - camera.starts_at
        if own < 0:
            return ""
        return _line_at(camera.recording, own)[: chronology.TEXT_MOST]
    return ""


def find(request: HttpRequest, case_id, incident_id) -> JsonResponse:
    """Find on the incident page (Phase 7 chapter 3): the hits as moments.
    The term is never logged."""
    from core import case_search

    _, incident = _incident(request, case_id, incident_id)
    from core.viewer import asked_words

    return JsonResponse(case_search.find(incident, asked_words(request)))


def _asked_moment(request, incident: Incident, state: dict) -> float:
    """Where the page opens: ?t= on the Incident clock, ?recording=&at= on a
    camera's own clock, else the first placed camera's start."""
    low = state["incident"]["span_low"]
    try:
        if request.GET.get("t"):
            # Clamped to the span's low end (v1.131.0), which is below zero
            # for a camera that began before the one that set the clock.
            floor = float(low) if low is not None else 0.0
            asked = numbers.finite(request.GET["t"])
            if asked is None:
                raise ValueError("not a moment")
            return max(floor, asked)
        if request.GET.get("recording") and request.GET.get("at"):
            camera = IncidentCamera.objects.filter(
                incident=incident, recording_id=request.GET["recording"]
            ).first()
            if camera is not None and camera.is_placed():
                return camera.starts_at + float(request.GET["at"])
    except (TypeError, ValueError):
        pass
    return float(low) if low is not None else 0.0


def _waiting_notes(cameras) -> list[dict]:
    """For each camera not yet synced (guessed, or off the clock), how many
    notes sit on its recording: on lines and at moments. They become events
    only once the camera is synced, so the page says they wait."""
    from core.jobs import Segment
    from core.notes import MomentNote

    out = []
    for camera in cameras:
        recording_id = camera.recording_id
        count = (
            Segment.objects.filter(
                transcript__recording_id=recording_id, same_as_other_side=False
            )
            .exclude(note="")
            .count()
            + MomentNote.objects.filter(recording_id=recording_id).count()
        )
        if count:
            out.append(
                {"camera": str(camera.pk), "name": camera.camera_id(), "count": count}
            )
    return out


def _loose(case, cameras) -> list:
    """The case's videos not among `cameras`, by title. The videos are
    narrowed in SQL (v1.134.0), not every recording of the case asked
    twice of the disk on every poll."""
    inside = {one.recording_id for one in cameras}
    return [
        recording
        for recording in incidents.videos_of(case.recordings.order_by("title"))
        if recording.pk not in inside and incidents.is_video(recording)
    ]


def _others(
    case, incident: Incident, cameras=None, loose=None, clocks=None
) -> list[dict]:
    """The case's videos not in this Incident, for the tray; `cameras` is
    the incident's list when the page loaded it (v1.134.0), and `loose` and
    `clocks` the videos and their path files' clocks when the page read
    them already (v1.310.0)."""
    if cameras is None:
        cameras = incident.cameras.all()
    if loose is None:
        loose = _loose(case, cameras)
    if clocks is None:
        clocks = incidents.path_clocks([one.pk for one in loose])
    # One query for every placement in the case (v1.132.0): the row had
    # looked each recording's incident up on every three-second poll.
    elsewhere_by = {
        camera.recording_id: camera
        for camera in incidents.IncidentCamera.objects.filter(
            recording__case=case
        ).select_related("incident")
    }
    rows = []
    for recording in loose:
        elsewhere = elsewhere_by.get(recording.pk)
        words, tone = incidents.stamp_words(recording)
        rows.append(
            {
                "recording": recording,
                "clock": words,
                "tone": tone,
                "elsewhere": elsewhere.incident.name if elsewhere else "",
                **_tray_card(recording, clocks),
            }
        )
    return rows


# Where a video will be placed from when it joins (Phase 13 chapter 15): the
# tray's pill, in the order Add places a camera.
LANDS_WORDS = {
    "clock": "From its clock",
    "path": "From its path file",
    "none": "No clock known",
}


def _tray_card(recording, clocks: dict) -> dict:
    """One card of the tray (Phase 13 chapter 15, v1.310.0): the name an
    Incident calls the camera by, where Add would place it from, and the
    times it ran by that clock, else how long it is."""
    from core import multiviews

    length = float(recording.duration_seconds or 0.0)
    start = incidents.clock_zero_of(recording)
    lands = "clock"
    if start is None:
        _words, start = incidents.path_time_of(recording, clocks)
        lands = "path" if start is not None else "none"
    stamp = recording.stamp or {}
    return {
        "name": (stamp.get("camera") or "").strip() or recording.title,
        "lands": lands,
        "lands_words": LANDS_WORDS[lands],
        "when": (
            f"{incidents.hms(start)} to {incidents.hms(start + length)}"
            if start is not None
            else multiviews.spell_length(length)
        ),
        "still_url": reverse("recording-still", args=[recording.pk]),
    }


def _camera_json(
    camera: IncidentCamera,
    colour: str,
    on_wall: bool,
    reading: set | None = None,
    clocks: dict | None = None,
) -> dict:
    """One camera as the page draws it; `reading` is the set of recording
    ids whose clock is being read, and `clocks` the path files that carry
    a clock (v1.240.0), each from one query for the incident."""
    recording = camera.recording
    if reading is None:
        reading = incidents.stamp_reading_in([recording.pk])
    if clocks is None:
        clocks = incidents.path_clocks([recording.pk])
    path_words, _ = incidents.path_time_of(recording, clocks)
    words, tone = incidents.stamp_words(recording)
    file_words, _ = incidents.file_time_of(recording)
    return {
        "id": str(camera.pk),
        "recording": str(recording.pk),
        "title": recording.title,
        "camera_id": camera.camera_id(),
        "colour": colour,
        "starts_at": camera.starts_at,
        "length": camera.length(),
        "placed": camera.placed,
        "placed_words": incidents.PLACED_WORDS.get(camera.placed, ""),
        "placed_tone": incidents.PLACED_TONES.get(camera.placed, ""),
        "placed_by": camera.placed_by.shown_name if camera.placed_by else "",
        "placed_at": camera.placed_at.isoformat() if camera.placed_at else "",
        "on_wall": on_wall,
        "media_url": playback_url(recording),
        "clock": words,
        "clock_tone": tone,
        "file_time": file_words,
        # When its path file's own clock says it began (v1.240.0), for
        # From its path file; "" without such a file.
        "path_time": path_words,
        "has_clock": incidents.clock_zero_of(recording) is not None,
        # Where its own clock would put it (v1.255.0), for Sync by hand's
        # "1.3 s earlier than where its clock put it"; None without one.
        "clock_at": incidents.clock_place_of(camera),
        # Confirmed by the second frame (v1.129.3, for Check the clocks).
        "clock_checked": incidents.stamp_checked(recording),
        # A read of the clock waiting or running (v1.101.0).
        "clock_reading": str(recording.pk) in reading,
        "synced": camera.is_synced(),
        "ends_at": camera.ends_at(),
        # Why the app could not sync it by itself (Phase 6 chapter 5).
        "needs_hand": incidents.needs_hand_reason(camera, clocks),
        "has_transcript": hasattr(recording, "transcript"),
        "viewer_url": reverse("viewer", args=[recording.pk]),
        "match": {
            "state": camera.match_state,
            "against": str(camera.match_against_id) if camera.match_against_id else "",
            "lag": camera.match_lag,
            "strength": camera.match_strength,
            "surety": camera.match_surety,
            "reason": camera.match_reason,
        },
        # How surely it sits where it does (v1.183.0): a word beside the
        # placed pill.
        "surety": incidents.surety_of(camera, clocks),
    }


def state_json(incident: Incident, user) -> dict:
    """Everything the page draws from, in one answer. The cameras come once,
    with their recordings and transcripts, and every helper that read them
    again is handed the list (v1.134.0); the clock reads for all of them
    come from one query."""
    from core import comparison

    # The reports (v1.213.0): the documents about the incident and the
    # comparisons against it, asked once each and shared by the citations'
    # list and the Reports line.
    about_docs = documents.for_incident(incident) if documents.on() else []
    against = comparison.against_rows(incident) if documents.on() else []
    cameras = list(
        incident.cameras.select_related(
            "recording", "recording__transcript", "placed_by"
        )
    )
    incidents.guess_the_unplaced(incident, cameras)
    reading = incidents.stamp_reading_in([one.recording_id for one in cameras])
    # The path files that carry a clock, for the cameras and for the tray's
    # cards alike, in the one query the cameras' own always took (v1.310.0).
    loose = _loose(incident.case, cameras)
    clocks = incidents.path_clocks(
        [one.recording_id for one in cameras] + [one.pk for one in loose]
    )
    placed = sorted(
        (one for one in cameras if one.is_placed()),
        key=lambda one: (one.starts_at, one.added),
    )
    unplaced = [one for one in cameras if not one.is_placed()]
    ordered = placed + unplaced
    colours = {str(one.pk): colour_for(index) for index, one in enumerate(ordered)}
    # The vehicles' streams, read once for the wall and the count (v1.205.0).
    from core import camera_paths

    heads = camera_paths.stream_heads(incident.case)
    on_wall = [str(one.pk) for one in incidents.wall_of(incident, cameras, heads)]
    wall = set(on_wall)
    low, high = incidents.span_of(incident, cameras)
    placed_words, placed_tone = incidents.placed_words(incident, cameras)
    return {
        "incident": {
            "id": str(incident.pk),
            "name": incident.name,
            "case": incident.case.name,
            "case_url": reverse("case", args=[incident.case_id]),
            "has_clock": incident.has_clock(),
            "clock_zero": incident.clock_zero,
            "clock_date": incident.clock_date,
            "clock_checked": incident.clock_checked,
            "span_low": low,
            "span_high": high,
            "span_words": incidents.span_words(incident, cameras),
            "placed_words": placed_words,
            "placed_tone": placed_tone,
            # Notes on a camera not yet synced (v1.207.0): a note becomes an
            # event only once its camera is synced, so on a guessed or
            # unplaced camera it waits, and the chronology says so.
            "waiting_notes": _waiting_notes(
                [one for one in cameras if not one.is_synced()]
            ),
            # Cameras as units (v1.205.0): a vehicle's streams are one camera
            # and several pictures.
            "count": incidents.unit_count(
                [one.recording for one in cameras], incident.case, heads
            ),
            "pictures": len(cameras),
            "wall_size": incidents.wall_size(),
            "most": incidents.most_cameras(),
            "sound_match": incidents.sound_match_on(),
            # The layout a person starts with (chapter 4); the browser keeps
            # the person's own choice.
            "layout": settings_store.get("incidents_layout"),
            "created_by": incident.created_by.shown_name if incident.created_by else "",
            "created": incident.created.isoformat(),
            "how": incident.how,
            # About this chronology and the To check count (Phase 7 chapter 1).
            "about": incident.about,
            # From the case's chronology (Phase 10 chapter 2, v1.167.0).
            "from_chronology": _from_chronology(incident),
            "to_check": chronology.to_check_count(incident),
            # Clip this event, and the Clips chapter's limits for the box.
            "clips": incident_clips.on(),
            "clips_url": reverse("case", args=[incident.case_id]) + "?tab=clips",
            "clip_longest": settings_store.longest_clip_seconds(),
            "clip_focus_most": media.FOCUS_MOST,
            "clip_most": media.WALL_MOST,
            # The reports (Phase 12 chapter 11, v1.213.0): what Gideon reads
            # beside this incident, for the citations, and the Reports line
            # on Details (the comparisons against it, the documents about it,
            # the doors to the shelf). Add the report left with the Report tab.
            "documents_on": documents.on(),
            "case_id": str(incident.case_id),
            "documents": (
                [
                    documents.as_json(one)
                    for one in documents.read_with(
                        incident,
                        about=about_docs,
                        compared=[one.document for one in against],
                    )
                ]
                if documents.on()
                else []
            ),
            "reports": (
                comparison.details_line(incident, about=about_docs, comparisons=against)
                if documents.on()
                else None
            ),
        },
        "cameras": [
            _camera_json(
                one, colours[str(one.pk)], str(one.pk) in wall, reading, clocks
            )
            for one in ordered
        ],
        # The Wall's order, the person's or the clock's (v1.60.1).
        "wall": on_wall,
        # The case's other videos, for Add cameras, drawn afresh on every
        # answer so a camera just removed can come straight back.
        "others": [
            {
                "recording": str(one["recording"].pk),
                "title": one["recording"].title,
                "clock": one["clock"],
                "tone": one["tone"],
                "elsewhere": one["elsewhere"],
                # The tray's card (Phase 13 chapter 15, v1.310.0).
                "name": one["name"],
                "lands": one["lands"],
                "lands_words": one["lands_words"],
                "when": one["when"],
                "still_url": one["still_url"],
            }
            for one in _others(incident.case, incident, cameras, loose, clocks)
        ],
        # The Chronology (chapter 2).
        "events": chronology.events_json(incident),
        # The Clips lane (Phase 8 chapter 5).
        "clips": incident_clips.lane_json(incident) if incident_clips.on() else [],
        # The assistant on the Incident (chapter 3).
        "proposals": incident_assistant.proposals_json(incident),
        "memo": incident_assistant.memo_json(incident),
        # The Timeline report (Phase 8 chapter 14): offered on the Export menu.
        "report": timeline_report.json_for(incident),
        # One sitting (Phase 8 chapter 9): the Cameras tab's bar and the
        # line the memo, the comparison and Gideon carry.
        "sitting": sitting.json_for(incident),
    }


def busy_json(incident: Incident) -> dict:
    """Whether anything on the page is still at work, from the same five
    conditions the full state reports (the proposals, the memo, a clip
    rendering, a sound match, a clock being read), in three queries
    (v1.134.0): what the page polls between full states."""
    from core.clips import RenderState

    busy = incident.proposals_state in (
        incident_assistant.QUEUED,
        incident_assistant.RUNNING,
    )
    if not busy:
        busy = (
            Incident.objects.filter(pk=incident.pk)
            .filter(
                Q(
                    memo__state__in=(
                        incident_assistant.QUEUED,
                        incident_assistant.RUNNING,
                    )
                )
                | Q(events__clips__state=RenderState.RENDERING)
                | Q(
                    cameras__match_state__in=(
                        incidents.MATCH_QUEUED,
                        incidents.MATCH_RUNNING,
                    )
                )
            )
            .exists()
        )
    if not busy:
        ids = list(incident.cameras.values_list("recording_id", flat=True))
        busy = bool(incidents.stamp_reading_in(ids))
    return {"busy": busy}


@login_required
def state(request: HttpRequest, case_id, incident_id) -> JsonResponse:
    """The page's state; with ?what=busy, only whether anything is still at
    work (v1.134.0), for the poll between full states."""
    _, incident = _incident(request, case_id, incident_id)
    if request.GET.get("what") == "busy":
        return JsonResponse(busy_json(incident))
    return JsonResponse(state_json(incident, request.user))


@login_required
def lines(request: HttpRequest, camera_id) -> JsonResponse:
    """One camera's words and camera lines, for the line under its tile."""
    _on_or_404()
    camera = get_object_or_404(IncidentCamera, pk=camera_id)
    recording = camera.recording
    if not cases.standing(recording, request.user):
        raise Http404("not this person's recording")
    transcript = getattr(recording, "transcript", None)
    if transcript is None:
        return JsonResponse({"segments": [], "moments": []})
    names = list(
        transcript.segments.filter(same_as_other_side=False)
        .exclude(speaker="")
        .order_by("speaker")
        .values_list("speaker", flat=True)
        .distinct()
    )
    colours = {name: colour_for(index) for index, name in enumerate(names)}
    from core.assistant import DONE, Moment, _is_a_label

    # A numbered label (Speaker 1) is this recording's alone and means
    # nothing beside another camera's, so only a name shows (chapter 3).
    return JsonResponse(
        {
            "segments": [
                {
                    "start": one.start,
                    "end": one.end,
                    "speaker": "" if _is_a_label(one.speaker or "") else one.speaker,
                    "colour": colours.get(one.speaker, ""),
                    "text": one.text,
                }
                for one in transcript.segments.filter(same_as_other_side=False)
            ],
            "moments": [
                {"start": one.span_start, "end": one.span_end, "text": one.text}
                for one in transcript.moments.filter(state=DONE, source=Moment.INTERVAL)
                .exclude(text="")
                .order_by("span_start")
            ],
        }
    )


@login_required
def sound(request: HttpRequest, camera_id) -> JsonResponse:
    """A few seconds of one camera's sound as a picture, for Sync by hand
    (Phase 13 chapter 10, v1.255.0): `from` seconds into the recording and
    `length` seconds of it, a hundred levels a second; or, with `sharp` set
    to next or before, the sharp sounds of the three minutes that way. Read
    from the sound the app keeps, on the request; nothing is stored, nothing
    goes to the engine, and it writes no audit row, as the lines under a
    tile write none."""
    from core import incident_sound

    _on_or_404()
    camera = get_object_or_404(
        IncidentCamera.objects.select_related("recording"), pk=camera_id
    )
    recording = camera.recording
    if not cases.standing(recording, request.user):
        raise Http404("not this person's recording")
    start = numbers.finite(
        request.GET.get("from", ""),
        least=-numbers.A_DAY_AND_MORE,
        most=numbers.A_DAY_AND_MORE,
    )
    if start is None:
        return JsonResponse({"error": "From when?"}, status=400)
    nothing = {"none": True, "levels": [], "sharp": []}
    path = incident_sound.path_of(recording)
    if path is None:
        return JsonResponse(nothing)
    way = request.GET.get("sharp", "")
    try:
        if way in ("next", "before"):
            low = start if way == "next" else start - incident_sound.SCAN_SECONDS
            return JsonResponse(
                {
                    "from": low,
                    "length": incident_sound.SCAN_SECONDS,
                    "sharp": incident_sound.sharp(path, low),
                }
            )
        length = numbers.finite(
            request.GET.get("length", ""), least=1.0, most=incident_sound.MOST_SECONDS
        )
        if length is None:
            return JsonResponse({"error": "How long?"}, status=400)
        return JsonResponse(
            {
                "from": start,
                "length": length,
                "per_second": incident_sound.PER_SECOND,
                "levels": incident_sound.levels(path, start, length),
            }
        )
    except incident_sound.NoSound:
        return JsonResponse(nothing)


def _camera_of(incident: Incident, camera_id) -> IncidentCamera:
    return get_object_or_404(
        IncidentCamera.objects.select_related("recording"),
        pk=camera_id,
        incident=incident,
    )


@login_required
@require_POST
def act(request: HttpRequest, case_id, incident_id) -> JsonResponse:
    """The page's changes, one endpoint: place, match, wall, rename, add,
    remove, delete. Every answer carries the state, so the page redraws."""
    case, incident = _incident(request, case_id, incident_id)
    action = request.POST.get("action", "")
    user = request.user
    said = ""
    if action == "place":
        camera = _camera_of(incident, request.POST.get("camera"))
        how = request.POST.get("how", "")
        if how == "clock":
            if not incidents.place_from_clock(camera, by=user, request=request):
                return JsonResponse(
                    {"error": "This camera has no clock in its picture."}, status=400
                )
        elif how == "file":
            if not incidents.place_from_file(camera, by=user, request=request):
                return JsonResponse(
                    {
                        "error": (
                            "The file carries no time, or the incident "
                            "has no clock yet."
                        )
                    },
                    status=400,
                )
        elif how == "path":
            # From its path file (v1.240.0): an in-car unit's own clock.
            if not incidents.place_from_path(camera, by=user, request=request):
                return JsonResponse(
                    {"error": "This camera has no path file with a clock of its own."},
                    status=400,
                )
        elif how == "hand":
            starts_at = numbers.finite(
                request.POST.get("starts_at", ""),
                least=-numbers.A_DAY_AND_MORE,
                most=numbers.A_DAY_AND_MORE,
            )
            if starts_at is None:
                return JsonResponse({"error": "Where should it start?"}, status=400)
            incidents.place_by_hand(camera, starts_at, by=user, request=request)
        elif how == "match":
            if not incidents.apply_match(camera, by=user, request=request):
                return JsonResponse({"error": "No finished match to take."}, status=400)
        else:
            return JsonResponse({"error": "How?"}, status=400)
    elif action == "read_clock":
        # Read the clock again (v1.101.0): the engine reads the frames afresh;
        # the place is the person's to set from it after.
        camera = _camera_of(incident, request.POST.get("camera"))
        if not incidents.read_again(camera.recording, by=user):
            return JsonResponse(
                {
                    "error": "The clock cannot be read now: the engine is away, "
                    "a read is already waiting, or this recording has no picture."
                },
                status=400,
            )
        said = (
            "Reading the clock again; a few seconds. The camera is placed from "
            "what is read."
        )
    elif action == "sync_all":
        # Sync all, or Sync ticked (Phase 6 chapter 5): the rounds on every
        # camera not yet synced, or on the ticked ones whether synced or not.
        # Sync ticked by the sound (v1.129.3): the ticked ones matched by
        # their audio against one anchor.
        wanted = [one for one in request.POST.getlist("cameras") if one]
        cameras = list(
            incident.cameras.select_related("recording").order_by("starts_at")
        )
        if wanted:
            cameras = [one for one in cameras if str(one.pk) in wanted]
        if request.POST.get("how") == "sound":
            if not wanted:
                return JsonResponse({"error": "Tick the cameras first."}, status=400)
            anchor = _camera_of(incident, request.POST.get("against"))
            if not anchor.is_synced():
                return JsonResponse(
                    {"error": "The camera to match against must be synced."},
                    status=400,
                )
            queued = incidents.match_many(cameras, anchor, by=user)
            if not queued:
                return JsonResponse(
                    {
                        "error": "Nothing to match: the sound match is off, "
                        "or only the anchor was ticked."
                    },
                    status=400,
                )
            said = (
                f"Matching {queued} camera{'' if queued == 1 else 's'} by the sound "
                f"against {anchor.camera_id()}; about a minute each."
            )
        else:
            got = incidents.sync_rounds(
                incident, cameras, by=user, request=request, force=bool(wanted)
            )
            said = incidents.rounds_line(got)
    elif action == "check_clocks":
        # Check the clocks (v1.129.3): every unconfirmed camera's clock read
        # again, one after another; each is placed from what is read.
        queued = incidents.check_clocks(incident, by=user)
        if not queued:
            return JsonResponse(
                {
                    "error": "No clock to check: every camera's clock is confirmed, "
                    "a read is already waiting, or the engine is away."
                },
                status=400,
            )
        said = (
            f"Reading {queued} clock{'' if queued == 1 else 's'} again, one after "
            "another; a few seconds each. Each camera is placed from what is read."
        )
    elif action == "match":
        camera = _camera_of(incident, request.POST.get("camera"))
        against = _camera_of(incident, request.POST.get("against"))
        if not incidents.ask_for_match(camera, against, by=user):
            return JsonResponse(
                {"error": "The sound match needs a placed camera to match against."},
                status=400,
            )
        said = "Matching the sound; about a minute."
    elif action == "wall":
        wanted = [one for one in request.POST.get("cameras", "").split(",") if one]
        incidents.set_wall(incident, wanted)
    elif action == "rename":
        incidents.rename(
            incident, request.POST.get("name", ""), by=user, request=request
        )
    elif action == "about":
        incidents.set_about(
            incident, request.POST.get("about", ""), by=user, request=request
        )
    elif action == "add":
        wanted = request.POST.getlist("recordings")
        chosen = list(case.recordings.filter(pk__in=wanted))
        added = incidents.add_cameras(incident, chosen, by=user, request=request)
        said = f"{added} camera{'' if added == 1 else 's'} added."
        # From the tray (Phase 13 chapter 15, v1.310.0): one video at a
        # time, and the page says where it landed itself. A full incident
        # refuses in words, where the count alone said "0 cameras added."
        if request.POST.get("tray"):
            if not added:
                most = incidents.most_cameras()
                return JsonResponse(
                    {
                        "error": f"An incident holds {most} cameras at most. "
                        "Take one out to make room."
                    },
                    status=400,
                )
            said = ""
    elif action == "remove":
        camera = _camera_of(incident, request.POST.get("camera"))
        incidents.remove_camera(camera, by=user, request=request)
    # One sitting (Phase 8 chapter 9): the pin, and the dialog's bar as it
    # will read with the ticked cameras in.
    elif action in ("pin", "unpin"):
        camera = _camera_of(incident, request.POST.get("camera"))
        incidents.pin(camera, action == "pin", by=user, request=request)
    elif action == "sitting_preview":
        wanted = request.POST.getlist("recordings")
        chosen = list(case.recordings.filter(pk__in=wanted))
        return JsonResponse({"sitting": sitting.json_for(incident, chosen)})
    elif action == "delete":
        incidents.delete(incident, by=user, request=request)
        return JsonResponse({"ok": True, "redirect": reverse("case", args=[case.pk])})
    elif action == "event_add":
        try:
            chronology.add(incident, _event_fields(request), by=user, request=request)
        except ValueError as why:
            return JsonResponse({"error": str(why)}, status=400)
    elif action == "event_change":
        event = get_object_or_404(
            chronology.Event, pk=request.POST.get("event"), incident=incident
        )
        note_was = request.POST.get("note_was")
        if note_was is not None and note_was != (event.note or ""):
            # The note changed while the card was open (v1.123.0).
            writer = event.note_by.shown_name if event.note_by else "somebody"
            return JsonResponse(
                {
                    "error": (
                        f"This event's note was changed by {writer} since you "
                        "opened it. Read it again before replacing it."
                    )
                },
                status=409,
            )
        try:
            chronology.change(event, _event_fields(request), by=user, request=request)
        except ValueError as why:
            return JsonResponse({"error": str(why)}, status=400)
    elif action == "event_remove":
        event = get_object_or_404(
            chronology.Event, pk=request.POST.get("event"), incident=incident
        )
        chronology.remove(event, by=user, request=request)
    # The assistant on the Incident (chapter 3).
    elif action == "propose":
        look_for = " ".join(request.POST.get("look_for", "").split())[:300]
        if not incident_assistant.ask_for_proposals(
            incident, by=user, look_for=look_for
        ):
            return JsonResponse(
                {"error": "Nothing to read yet: sync a camera that has a transcript."},
                status=400,
            )
        said = "Reading the cameras; a minute or two."
    elif action in (
        "event_accept",
        "event_dismiss",
        "event_accept_all",
        "event_dismiss_all",
    ) and (incident.proposals_state in incident_assistant.PROPOSING):
        # The run replaces the pending proposals as it goes, camera by camera:
        # a proposal accepted while it runs is left out of what the later
        # cameras are told, so they propose it again (v1.63.2).
        return JsonResponse(
            {"error": "The assistant is still proposing. Wait for it to finish."},
            status=409,
        )
    elif action in ("event_accept", "event_dismiss"):
        # A Proposal row (v1.168.0), else an Event row from before it.
        from core import proposals

        asked = request.POST.get("event", "")
        try:
            uuid.UUID(str(asked))
        except ValueError:
            raise Http404("no such proposal") from None
        try:
            one = proposals.Proposal.objects.get(
                pk=asked, incident=incident, state=proposals.WAITING
            )
        except proposals.Proposal.DoesNotExist:
            one = get_object_or_404(
                chronology.Event, pk=asked, incident=incident, proposed=True
            )
        try:
            if action == "event_accept":
                incident_assistant.accept(one, by=user, request=request)
            else:
                incident_assistant.dismiss(one, by=user, request=request)
        except ValueError as why:
            return JsonResponse({"error": str(why)}, status=400)
    elif action == "event_accept_all":
        count = incident_assistant.accept_all(incident, by=user, request=request)
        said = f"{count} note{'' if count == 1 else 's'} written."
    elif action == "event_dismiss_all":
        # v1.96.0: every pending proposal put away at once.
        count = incident_assistant.dismiss_all(incident, by=user, request=request)
        said = f"{count} proposed event{'' if count == 1 else 's'} dismissed."
    elif action == "memo":
        if incident_assistant.ask_for_memo(incident, by=user) is None:
            _, why = incident_assistant.memo_possible(incident)
            return JsonResponse(
                {"error": why or "The memo cannot be written."}, status=400
            )
        said = "Writing the memo."
    elif action == "memo_rewrite":
        # Rewrite from the sheet (v1.91.0): the second pass alone.
        if incident_assistant.ask_for_rewrite(incident, by=user) is None:
            return JsonResponse(
                {
                    "error": "The memo cannot be rewritten from its facts sheet "
                    "now; use Regenerate."
                },
                status=400,
            )
        said = "Rewriting the memo from its facts sheet."
    elif action == "memo_cancel":
        incident_assistant.cancel_memo(incident)
    else:
        return JsonResponse({"error": "Unknown action"}, status=400)
    return JsonResponse({"ok": True, "said": said, "state": state_json(incident, user)})


def _event_fields(request) -> dict:
    """An Event's fields as the box posts them; the cameras only when given."""
    fields = {
        key: request.POST.get(key, "")
        for key in ("at", "until", "text", "source", "camera", "note", "to_check")
    }
    if request.POST.get("cameras_given"):
        fields["cameras"] = request.POST.getlist("cameras")
    return fields


@login_required
def export(request: HttpRequest, case_id, incident_id, kind: str) -> HttpResponse:
    """The Chronology's two exports (chapter 2; Phase 8 chapter 12): Word
    with the chronology figure drawn here, and the spreadsheet. The strip
    picture the page drew is gone with v1.85.0."""
    _, incident = _incident(request, case_id, incident_id)
    if kind == "csv":
        body = chronology.spreadsheet(incident)
        content_type = "text/csv; charset=utf-8"
        name = chronology.export_name(incident, "csv")
    elif kind == "word":
        body = chronology.word(incident, None, request.user.shown_name)
        content_type = (
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        )
        name = chronology.export_name(incident, "docx")
    elif kind == "report":
        # The Timeline report (Phase 8 chapter 14): the chronology as a
        # document with stills, made while the person waits, never kept.
        from core import timeline_report

        if not timeline_report.on():
            raise Http404("the timeline report is off")
        body = timeline_report.word(incident, request.user.shown_name)
        content_type = (
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        )
        name = timeline_report.export_name(incident)
    elif kind == "memo":
        # The Incident memo (chapter 3), with the Chronology as its last pages.
        memo = incident_assistant.memo_of(incident)
        if memo is None or memo.state != incident_assistant.DONE:
            raise Http404("no memo yet")
        body = incident_assistant.memo_word(memo, None, request.user.shown_name)
        content_type = (
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        )
        name = incident_assistant.memo_export_name(incident)
        incident_assistant.record_memo_export(request, incident)
        response = HttpResponse(body, content_type=content_type)
        response["Content-Disposition"] = f'attachment; filename="{name}"'
        return response
    else:
        raise Http404("no such export")
    chronology.record_export(request, incident, kind)
    response = HttpResponse(body, content_type=content_type)
    response["Content-Disposition"] = f'attachment; filename="{name}"'
    return response


# From the case page --------------------------------------------------------------


@login_required
@require_POST
def new_incident(request: HttpRequest, case_id) -> HttpResponse:
    """New incident, or the offer's Make it: the videos ticked, named, opened.

    The Incidents tab asks with `answer=json` (v1.243.0) and is told the new
    incident's id and address, or why none was made: the tab clears its ticks
    only once the incident exists, and goes to the address itself.
    """
    _on_or_404()
    case = _their_case(request, case_id)
    as_json = request.POST.get("answer") == "json"

    def made(incident, at=""):
        if as_json:
            return JsonResponse({"id": str(incident.pk), "url": incident.url() + at})
        return redirect(incident.url() + at)

    wanted = request.POST.getlist("recordings")
    chosen = [
        one
        for one in case.recordings.filter(pk__in=wanted).order_by("created")
        if incidents.is_video(one)
    ]
    if not chosen:
        if as_json:
            return JsonResponse(
                {"error": "Tick at least one video for the incident."}, status=400
            )
        messages.error(request, "Tick at least one video for the incident.")
        return redirect("case", case.pk)
    how = {
        "offer": incidents.FROM_OFFER,
        "strip": incidents.FROM_STRIP,
        "map": incidents.FROM_MAP,
    }.get(request.POST.get("how", ""), incidents.BY_HAND)
    name = request.POST.get("name", "").strip() or _suggested_name(chosen)
    # The builder's span (Phase 12 chapter 9, v1.201.0): the ticked cameras'
    # first start to last end, narrowed by the person's handles, posted as
    # the day and two times of day. Kept as a chronology-made incident keeps
    # its span, and the incident opens at the span's start.
    span = None
    if how in (incidents.FROM_STRIP, incidents.FROM_MAP):
        span = _posted_span(request)
    if span is None:
        incident = incidents.make(
            case, name, chosen, by=request.user, how=how, request=request
        )
        return made(incident)
    from core import case_chronology

    date, low, high = span
    incident = case_chronology.make_incident(
        case, date, (low, high), name, chosen, by=request.user, request=request, how=how
    )
    at = ""
    if incident.clock_zero is not None:
        at = f"?t={max(0.0, low - float(incident.clock_zero)):.1f}"
    return made(incident, at)


def _posted_span(request: HttpRequest):
    """The builder's posted span, or None when it is missing or will not read:
    `date` as YYYY-MM-DD, `from` and `to` as seconds of the day, at least a
    minute apart."""
    try:
        date = dt.date.fromisoformat(request.POST.get("date", "").strip())
        low = float(request.POST.get("from", ""))
        high = float(request.POST.get("to", ""))
    except (TypeError, ValueError):
        return None
    if not (0 <= low < high <= 2 * 86400) or high - low < 60:
        return None
    return date, low, high


def _from_chronology(incident) -> dict:
    """The Details tab's lines for an incident made or widened from the
    case's chronology: where it came from, the span now, and each change."""
    from core import case_chronology

    kept = incident.from_chronology or {}
    if not kept:
        return {}
    span = kept.get("span") or kept.get("made") or {}
    url = ""
    if span and incident.how in (incidents.FROM_STRIP, incidents.FROM_MAP):
        # Built on the Incidents tab (v1.201.0): the link goes back to its day.
        url = (
            reverse("case", args=[incident.case_id])
            + f"?tab=incidents&day={span['date']}"
        )
    elif span:
        url = (
            reverse("case", args=[incident.case_id])
            + f"?tab=notes&shape=chronology&day={span['date']}"
            + f"&from={span['from']}&to={span['to']}"
        )
    return {
        "made": case_chronology.span_words(kept.get("made")),
        "span": case_chronology.span_words(span),
        "url": url,
        "changes": [
            {
                "words": (
                    (f"widened to {one['span']}" if one.get("widened") else "added to")
                    + f", {one['added']} camera{'' if one['added'] == 1 else 's'}"
                    + f", by {one['by']}"
                ),
                "at": one.get("at", ""),
            }
            for one in kept.get("changes", [])
        ],
    }


def _suggested_name(recordings) -> str:
    """The date of the first clock among them with its camera's id (v1.89.0),
    else the first title."""
    for recording in recordings:
        stamp = recording.stamp or {}
        date = (stamp.get("date") or "").strip()
        if date and incidents.stamp_checked(recording):
            camera = (stamp.get("camera") or "").strip()
            return f"{date}, {camera}" if camera else date
    return recordings[0].title


@login_required
@require_POST
def decline_offer(request: HttpRequest, case_id) -> HttpResponse:
    """Not these: the offer is not shown again for that set of videos."""
    _on_or_404()
    case = _their_case(request, case_id)
    key = request.POST.get("key", "")[:2000]
    if key:
        incidents.decline(case, key)
    # The strip's Not these (v1.180.0) asks for JSON and redraws in place;
    # the offer's form lands back on the Incidents tab.
    if "application/json" in request.headers.get("Accept", ""):
        return JsonResponse({"ok": True})
    return redirect(f"{reverse('case', args=[case.pk])}?tab=incidents")


@login_required
@require_POST
def add_to_incident(request: HttpRequest, case_id) -> HttpResponse:
    """The offer's Add it: one video into the Incident it ran during."""
    _on_or_404()
    case = _their_case(request, case_id)
    incident = get_object_or_404(Incident, pk=request.POST.get("incident"), case=case)
    recording = get_object_or_404(
        Recording, pk=request.POST.get("recording"), case=case
    )
    incidents.add_cameras(incident, [recording], by=request.user, request=request)
    return redirect(incident.url())

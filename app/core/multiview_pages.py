"""The Multiview's page and what is done on it (Phase 13 chapter 14).

One page builds and plays a Multiview. Every change a person makes there
(a video dragged in or taken out, a camera moved Earlier or Later, the
pictures put in another order, the layout, the camera that is heard, the
name) goes to one address, `act`, and the answer is the whole state, which
the page redraws from. A new Multiview is saved at its first video, so a
page opened and left makes nothing.
"""

from __future__ import annotations

import json

from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.views.decorators.http import require_GET, require_POST

from core import audit, cases, clip_pages, incidents, media, multiviews, settings_store
from core.case_pages import _their_case
from core.cases import Case
from core.clips import SHORTEST_SECONDS, Clip
from core.multiviews import Multiview


def _the_case(request, case_id) -> Case:
    """The Case, to whoever may open it; not found to anybody else, while it
    is in the Recycle bin, and while Clips are switched off."""
    case = get_object_or_404(Case, pk=case_id, deleted_on__isnull=True)
    if not case.role_of(request.user) or not multiviews.on():
        raise Http404("not this person's case")
    return case


def _theirs(request, multiview_id) -> Multiview:
    multiview = (
        Multiview.objects.filter(pk=multiview_id, case__deleted_on__isnull=True)
        .select_related("case", "case__owner")
        .first()
    )
    if (
        multiview is None
        or not multiview.case.role_of(request.user)
        or not multiviews.on()
    ):
        raise Http404("no such multiview")
    return multiview


def _record(request, multiview: Multiview, event: str, **extra) -> None:
    """Every row carries the id and how many videos; never the name and
    never which videos."""
    owner = multiview.case.owner
    audit.write(
        audit.Category.CLIPS,
        event,
        actor=request.user,
        request=request,
        affected_user=owner if owner.pk != request.user.pk else None,
        object_type="multiview",
        object_id=multiview.pk,
        object_label=multiview.label,
        **extra,
    )


def tab_url(case) -> str:
    return f"{reverse('case', args=[case.pk])}?tab=clips&page=multiviews"


def _page(request, case, multiview: Multiview | None) -> HttpResponse:
    state = multiviews.state(case, multiview, request.user)
    return render(
        request,
        "multiview.html",
        {
            "case": case,
            "multiview": multiview,
            "state": state,
            # The word the Help link reads: the guide's section on cases.
            "page": "cases",
            "mv": {
                "state": state,
                "act_url": reverse("multiview-act", args=[case.pk]),
                "tab_url": tab_url(case),
                "incidents": [
                    {"id": str(one.pk), "name": one.name, "count": one.cameras.count()}
                    for one in case.incidents.all().order_by("name")
                ]
                if incidents.on()
                else [],
                "longest": settings_store.longest_clip_seconds(),
                "shortest": SHORTEST_SECONDS,
                "focus_most": media.FOCUS_MOST,
            },
            "tab_url": tab_url(case),
        },
    )


@login_required
@require_GET
def new(request: HttpRequest, case_id) -> HttpResponse:
    """The page with nothing on it yet. Nothing is saved by opening it."""
    case = _the_case(request, case_id)
    if not multiviews.may_change(case, request.user):
        raise Http404("only a member or an Admin builds one")
    # The Admin access row (ADR 0004), when the Case is somebody else's.
    _their_case(request, case.pk)
    return _page(request, case, None)


@login_required
@require_GET
def page(request: HttpRequest, multiview_id) -> HttpResponse:
    multiview = _theirs(request, multiview_id)
    # The Admin access row (ADR 0004), when the Case is somebody else's.
    _their_case(request, multiview.case_id)
    return _page(request, multiview.case, multiview)


def _said(problem: str, status: int = 400) -> JsonResponse:
    return JsonResponse({"error": problem}, status=status)


def _number(value):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if number == number and abs(number) != float("inf") else None


@login_required
@require_POST
def act(request: HttpRequest, case_id) -> JsonResponse:
    """One change, then the whole state."""
    case = _the_case(request, case_id)
    if not multiviews.may_change(case, request.user):
        return _said(multiviews.NOT_THEIRS, 403)
    try:
        wanted = json.loads(request.body or b"{}")
    except json.JSONDecodeError:
        wanted = None
    if not isinstance(wanted, dict):
        return _said("That could not be read.")
    do = str(wanted.get("do") or "")
    multiview = None
    if wanted.get("id"):
        multiview = Multiview.objects.filter(pk=wanted.get("id"), case=case).first()
        if multiview is None:
            return _said("That multiview is gone. Somebody may have deleted it.", 404)
    made = False
    if multiview is None:
        if do not in ("add", "incident"):
            return _said("Drag a video in first.")
        if case.multiviews.count() >= multiviews.MOST_OF_A_CASE:
            return _said(
                multiviews.TOO_MANY_OF_A_CASE.format(most=multiviews.MOST_OF_A_CASE)
            )
        multiview = multiviews.create(case, request.user)
        made = True

    problem = ""
    if do == "add":
        recording = case.recordings.filter(pk=wanted.get("video")).first()
        problem = (
            multiviews.GONE
            if recording is None
            else multiviews.add(
                multiview,
                recording,
                before=wanted.get("before") or None,
                at=_number(wanted.get("at")),
            )
        )
    elif do == "incident":
        incident = case.incidents.filter(pk=wanted.get("incident")).first()
        problem = (
            "That incident is gone."
            if incident is None or not incidents.on()
            else multiviews.bring_incident(multiview, incident)
        )
    elif do == "take_out":
        multiviews.take_out(multiview, wanted.get("video"))
    elif do == "move":
        moved = _number(wanted.get("moved"))
        if moved is None:
            problem = "That move could not be read."
        else:
            multiviews.move(multiview, wanted.get("video"), moved)
    elif do == "order":
        order = wanted.get("order")
        if not isinstance(order, list):
            problem = "That order could not be read."
        else:
            multiviews.reorder(multiview, order)
    elif do == "layout":
        layout = str(wanted.get("layout") or "")
        if layout not in multiviews.LAYOUTS:
            problem = "That layout is not one of the four."
        else:
            multiview.layout = layout
            multiview.save()
    elif do == "sound":
        heard = multiview.cameras.filter(recording_id=wanted.get("video")).first()
        if heard is None:
            problem = multiviews.GONE
        else:
            multiview.sound_id = heard.recording_id
            multiview.save()
    elif do == "rename":
        name = multiviews.clean_name(wanted.get("name"))
        if not name:
            problem = "Give it a name."
        else:
            multiview.name = name
            multiview.save()
    else:
        problem = "That could not be read."

    if made:
        if problem:
            # Nothing landed, so nothing is kept.
            multiview.delete()
            return _said(problem)
        _record(request, multiview, "Multiview created")
        cases.note_activity(case, by=request.user)
    elif problem:
        return _said(problem)
    return JsonResponse({"state": multiviews.state(case, multiview, request.user)})


@login_required
@require_POST
def delete(request: HttpRequest, multiview_id) -> JsonResponse:
    """Delete one. The Clips cut from it stay, each with its own picture."""
    multiview = _theirs(request, multiview_id)
    case = multiview.case
    if not multiviews.may_delete(case, request.user):
        return _said(multiviews.NOT_THEIRS, 403)
    _record(request, multiview, "Multiview deleted")
    multiview.delete()
    return JsonResponse({"ok": True, "url": tab_url(case)})


@login_required
@require_POST
def clip(request: HttpRequest, multiview_id) -> JsonResponse:
    """Cut a Clip across its cameras: the checks of an Incident clip, the
    same picture and the same maker (Phase 7 chapter 1)."""
    multiview = _theirs(request, multiview_id)
    case = multiview.case
    if not multiviews.may_change(case, request.user):
        return _said(multiviews.NOT_THEIRS, 403)
    try:
        wanted = json.loads(request.body or b"{}")
    except json.JSONDecodeError:
        wanted = None
    if not isinstance(wanted, dict):
        return _said("That could not be read.")
    from_at = _number(wanted.get("from"))
    until_at = _number(wanted.get("until"))
    if from_at is None or until_at is None:
        return _said("Those times could not be read.")
    if until_at - from_at < SHORTEST_SECONDS:
        return _said("A clip is at least one second long.")
    longest = settings_store.longest_clip_seconds()
    if until_at - from_at > longest:
        return _said(f"A clip may be up to {longest // 60} minutes long.")

    known = {str(one.recording_id): one for one in multiviews.cameras_of(multiview)}
    asked = [
        one
        for one in dict.fromkeys(str(one) for one in (wanted.get("cameras") or []))
        if one
    ]
    # In the order the pictures are in on the page, whatever order was sent.
    asked = [one for one in known if one in asked]
    if not asked:
        return _said("Tick at least one camera.")
    if len(asked) > media.WALL_MOST:
        return _said("Up to nine cameras in one clip.")
    layout = media.FOCUS if wanted.get("layout") == media.FOCUS else media.GRID
    if layout == media.FOCUS and len(asked) > media.FOCUS_MOST:
        return _said(
            f"One large holds up to {media.FOCUS_MOST} cameras in a clip. "
            "Choose Side by side, or untick some."
        )
    chosen = []
    for key in asked:
        camera = known[key]
        name = multiviews.name_of(camera.recording)
        playback = camera.recording.playback_path()
        if playback is None or not playback.exists():
            return _said(f"{name} has no playback copy.")
        start = multiviews.start_of(camera)
        if not (
            start < until_at
            and start + multiviews.length_of(camera.recording) > from_at
        ):
            return _said(
                f"{name} is not running then. Untick it, or mark another stretch."
            )
        chosen.append(camera)
    sound = known.get(str(wanted.get("sound") or ""))
    if sound is None or sound not in chosen:
        return _said("The sound must come from one of the clip's cameras.")
    from core.viewer import being_replaced

    if being_replaced(sound.recording):
        return _said(
            f"{multiviews.name_of(sound.recording)} is being transcribed again, "
            "so a new clip cannot be saved until it lands.",
            409,
        )

    clocked = any(multiviews.clock_of(one.recording) is not None for one in chosen)
    second = int(round(from_at)) % int(multiviews.DAY) if clocked else None
    line_from = multiviews.span_of(list(known.values()))[0]
    picture = {
        # The span counted from the Multiview's first frame, as an Incident
        # clip's is counted from its Incident's zero: what the audit row
        # carries, which is no time of day.
        "span": [round(from_at - line_from, 3), round(until_at - line_from, 3)],
        # The same span on the Multiview's own line, for its lane of the
        # Clips cut from it.
        "line": [round(from_at, 3), round(until_at, 3)],
        "clock": second,
        "layout": layout,
        "sound": str(sound.pk),
        "burn_clock": bool(wanted.get("burn_clock", True)) and second is not None,
        "burn_ids": bool(wanted.get("burn_ids", True)),
        "from_multiview": True,
        "cameras": [
            {
                "camera": str(one.pk),
                "recording": str(one.recording_id),
                # The camera's own second at the clip's first frame; negative
                # when it starts inside the span.
                "offset": round(from_at - multiviews.start_of(one), 3),
                "label": media.id_label(
                    multiviews.name_of(one.recording), media.WALL_WIDTH
                ),
            }
            for one in chosen
        ],
    }
    sound_start = multiviews.start_of(sound)
    made = Clip.objects.create(
        recording=sound.recording,
        user=request.user,
        title=(
            multiviews.clean_name(wanted.get("title"))
            or f"{multiviews.hms(from_at)} to {multiviews.hms(until_at)}"
        )[:120],
        # The span on the sound camera's own clock, unclamped, as an
        # Incident clip keeps it.
        start=from_at - sound_start,
        end=until_at - sound_start,
        burn_captions=False,
        include_excerpt=True,
        multiview=multiview,
        picture=picture,
    )
    clip_pages._record(
        request,
        made,
        "Clip created",
        cameras=len(chosen),
        layout=layout,
        way="from a multiview",
    )
    clip_pages._start_render(made)
    cases.used(sound.recording, by=request.user)
    return JsonResponse(
        {
            "ok": True,
            "said": "Saved. The clip is being made and is on the Clips page.",
            "state": multiviews.state(case, multiview, request.user),
        }
    )


@login_required
@require_POST
def make_incident(request: HttpRequest, multiview_id) -> JsonResponse:
    """Make an Incident of its videos, each camera where the Multiview has
    it. The Multiview stays as it is."""
    multiview = _theirs(request, multiview_id)
    case = multiview.case
    if not multiviews.may_change(case, request.user):
        return _said(multiviews.NOT_THEIRS, 403)
    cameras = multiviews.cameras_of(multiview)
    offer = multiviews.incident_offer(cameras)
    if not offer.get("offered"):
        return _said("Incidents are switched off.", 403)
    if not offer.get("ready"):
        return _said(offer.get("why") or "An incident cannot be made of these.")
    incident = incidents.make(
        case,
        multiview.name,
        [one.recording for one in cameras],
        by=request.user,
        request=request,
        details={"way": "from a multiview"},
    )
    places = {
        one.recording_id: one for one in incident.cameras.select_related("recording")
    }
    if len(places) < len(cameras):
        # The cap counts a vehicle's streams as one camera, so it may have
        # left one out: nothing half made is kept.
        incident.delete()
        return _said(f"An incident holds {incidents.most_cameras()} cameras at most.")
    # One camera fixes where the Multiview's line sits on the Incident
    # clock: one the Incident placed from its own clock and the Multiview
    # did not move, else the first. Every other camera whose place there
    # differs from the Multiview's is put where the Multiview has it, by hand.
    anchor = next(
        (
            one
            for one in cameras
            if not one.moved
            and places[one.recording_id].starts_at is not None
            and places[one.recording_id].is_synced()
        ),
        cameras[0],
    )
    anchor_place = places[anchor.recording_id]
    if anchor_place.starts_at is None:
        incidents.place_by_hand(anchor_place, 0.0, by=request.user, request=request)
        anchor_place.refresh_from_db()
    for one in cameras:
        if one.pk == anchor.pk:
            continue
        place = places[one.recording_id]
        want = float(anchor_place.starts_at) + (
            multiviews.start_of(one) - multiviews.start_of(anchor)
        )
        if place.starts_at is None or abs(float(place.starts_at) - want) > 0.05:
            incidents.place_by_hand(place, want, by=request.user, request=request)
    return JsonResponse({"ok": True, "url": incident.url()})

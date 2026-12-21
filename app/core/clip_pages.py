"""What a person does with a Clip: save one, adjust it, download it, delete it.

Every Clip belongs to a Recording and follows it everywhere. An Admin may play
and download another person's Clip, each download an audit row naming whose it
was, and may not adjust, rename, or delete it: those are the owner's.
"""

from __future__ import annotations

import json
import logging
import zipfile

from django.contrib.auth.decorators import login_required
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from core import audit, cases, clip_work, exports, settings_store
from core.clips import SHORTEST_SECONDS, Clip, RenderState, next_title, spell
from core.media_access import media_root
from core.recordings import Recording

log = logging.getLogger("transcribe.clips")

__all__ = ["spell"]


def clips_are_on() -> bool:
    return bool(settings_store.get("clips_available"))


def _their_recording(request, recording_id) -> Recording | None:
    recording = Recording.objects.filter(pk=recording_id).select_related("user").first()
    if recording is None or not cases.standing(recording, request.user):
        # Not theirs, not a Case they are in, not an Admin; or a Recording in
        # a binned Case, which is nobody's until the Case is restored.
        return None
    return recording


def _their_clip(request, clip_id) -> Clip | None:
    clip = (
        Clip.objects.filter(pk=clip_id)
        .select_related("recording", "recording__user", "user")
        .first()
    )
    if clip is None or not cases.standing(clip.recording, request.user):
        return None
    return clip


def _may_change(clip: Clip, asker) -> bool:
    """Who may adjust, rename, or re-render a Clip.

    The uploader and every member of the Case, because a Clip can be redone
    and nothing inside a shared Case is one person's. An Admin who is not on
    the Case plays, downloads and deletes (see _may_delete) and no more.
    """
    return asker is None or cases.standing(clip.recording, asker) == "own"


NOT_THEIRS = (
    "Only the people this clip's recording belongs to may change it. "
    "An Admin may play it, download it and delete it."
)


def _may_delete(clip: Clip, asker) -> bool:
    """Who may delete a Clip: whoever may change it, and any Admin (v1.242.0).

    An Admin may already delete a whole Recording in somebody else's Case,
    its Clips with it, so refusing them one Clip guarded nothing; and an
    Admin could save a Clip there that they could then never remove. The
    row written names whose material it was, as every Admin act does.
    """
    if _may_change(clip, asker):
        return True
    return bool(
        getattr(asker, "is_admin", False) and cases.standing(clip.recording, asker)
    )


def _row(clip: Clip, here=None, asker=None) -> dict:
    """One Clip, as the sheet and the Case's Clips tab both draw it.

    `here` is the Recording whose page this is, so a Clip from elsewhere in
    the Case can say where it came from. `asker` decides what may be changed:
    an Admin who does not own the Recording may play and download and nothing
    else, in a Case as in a Workspace.
    """
    in_a_case = bool(clip.recording.case_id)
    may_change = _may_change(clip, asker)
    return {
        "here": here is None or clip.recording_id == here.pk,
        "in_a_case": in_a_case,
        "may_change": may_change,
        "may_delete": _may_delete(clip, asker),
        # Who saved it, which a Case shows because Collaborators exist. In a
        # Workspace it is always the one person, so it is not drawn.
        "saved_by": clip.user.shown_name or clip.user.username,
        "id": str(clip.pk),
        "recording": str(clip.recording_id),
        "recording_title": clip.recording.title,
        "title": clip.title,
        "note": clip.note,
        "start": clip.start,
        "end": clip.end,
        "seconds": clip.seconds,
        # As a person reads them: clocks for the span, words for the length.
        "span": clip.span,
        "length": clip.length,
        # An Incident clip (Phase 7 chapter 1): its cameras and layout, the
        # event it came from, and the incident page to open it on. Its span
        # is its event's; only a new clip changes it.
        "picture": clip.picture is not None,
        "cameras": clip.cameras_line,
        "from_event": clip.from_event,
        "incident_url": (
            clip.incident.url() if clip.incident_id and clip.incident else ""
        ),
        "may_adjust": may_change and clip.picture is None,
        "burn_captions": clip.burn_captions,
        "include_excerpt": clip.include_excerpt,
        "state": clip.state,
        "shown_state": clip.shown_state,
        "stale": clip.captions_are_stale,
        "size": clip.size_bytes,
        # Nothing is lost at sign-out in a Case, so a Case never says
        # whether a Clip has been downloaded.
        "downloaded": (
            ""
            if clip.recording.case_id
            else (
                f"Downloaded {timezone.localtime(clip.first_downloaded):%d %b %H:%M}"
                if clip.first_downloaded
                else "Not yet"
            )
        ),
        "saved": f"{timezone.localtime(clip.created):%d %b %H:%M}",
        "is_video": clip.is_video,
        "url": f"{media_root(clip.recording)}/clips/{clip.pk}{clip.suffix}",
    }


def _record(request, clip: Clip, event: str, **extra) -> None:
    """Every row carries the id, the span, and the options, never the title.

    An Incident clip's row adds its cameras and layout (Phase 7 chapter 1)
    and never a word of the event.
    """
    audit.write(
        audit.Category.CLIPS,
        event,
        actor=request.user,
        request=request,
        affected_user=(
            clip.recording.user if clip.recording.user_id != request.user.pk else None
        ),
        object_type="clip",
        object_id=clip.pk,
        object_label=clip.span_label,
        burn_captions=clip.burn_captions,
        include_excerpt=clip.include_excerpt,
        **extra,
    )


# Incident clips render one at a time on the media worker, which runs several
# jobs at once: nine decoders and one encoder are work enough for one slot.
INCIDENT_CLIP_LOCK = "incident-clip"


def _start_render(clip: Clip) -> None:
    from core.tasks import render_clip

    if clip.picture is not None:
        render_clip.configure(lock=INCIDENT_CLIP_LOCK).defer(clip_id=str(clip.pk))
        return
    render_clip.defer(clip_id=str(clip.pk))


# Saving, adjusting, deleting ---------------------------------------------------


@login_required
def clips_of(request: HttpRequest, recording_id) -> JsonResponse:
    """The Clips sheet's list.

    One Recording's Clips in the Workspace. In a Case, every Clip of every
    Recording in that Case, with this Recording's own first, because somebody
    working through a matter wants the Clips they have already taken from it
    to hand rather than a page away.
    """
    recording = _their_recording(request, recording_id)
    if recording is None:
        return JsonResponse({"error": "no such recording"}, status=404)
    if not clips_are_on():
        return JsonResponse({"clips": [], "available": False})

    return JsonResponse(
        {
            "available": True,
            "next_title": next_title(recording),
            "longest_seconds": settings_store.longest_clip_seconds(),
            "in_case": bool(recording.case_id) and cases.folder_management_on(),
            "clips": [
                _row(one, here=recording, asker=request.user)
                for one in _the_ones_to_show(recording)
            ],
        }
    )


def _the_ones_to_show(recording):
    """This Recording's Clips, or the whole Case's with these first.

    An Incident clip is left out: it is cut from several cameras and lives
    on the case's Clips tab and the Clips page, where its cameras are said.
    The viewer's tab plays and adjusts one recording's own spans, and nothing
    in it changes (Phase 7 chapter 1).
    """
    own = recording.clips.filter(picture__isnull=True)
    if not recording.case_id or not cases.folder_management_on():
        return list(own)

    mine = list(own)
    others = list(
        Clip.objects.filter(recording__case_id=recording.case_id, picture__isnull=True)
        .exclude(recording_id=recording.pk)
        .select_related("recording", "user")
        .order_by("recording__created", "created")
    )
    return mine + others


@login_required
@require_POST
def save_clip(request: HttpRequest, recording_id) -> JsonResponse:
    """A new Clip, which starts rendering at once."""
    recording = _their_recording(request, recording_id)
    if recording is None:
        return JsonResponse({"error": "no such recording"}, status=404)
    if not clips_are_on():
        return JsonResponse({"error": "clips are switched off"}, status=403)
    if not recording.playback_ready:
        return JsonResponse(
            {"error": "this recording cannot be played yet"}, status=400
        )

    from core.viewer import being_replaced

    if being_replaced(recording):
        return JsonResponse(
            {
                "error": "This recording is being transcribed again, so a new "
                "clip cannot be saved until it lands."
            },
            status=409,
        )

    try:
        wanted = json.loads(request.body or b"{}")
    except json.JSONDecodeError:
        return JsonResponse({"error": "that could not be read"}, status=400)

    problem, start, end = _span(wanted, recording)
    if problem:
        return JsonResponse({"error": problem}, status=400)

    clip = Clip.objects.create(
        recording=recording,
        user=request.user,
        title=(wanted.get("title") or next_title(recording))[:120],
        note=(wanted.get("note") or "")[:1000],
        start=start,
        end=end,
        burn_captions=bool(wanted.get("burn_captions")),
        include_excerpt=wanted.get("include_excerpt", True),
    )
    _record(request, clip, "Clip created")
    _start_render(clip)

    from core import cases

    # Saving a Clip is use of the Case the Recording is in.
    cases.used(recording, by=request.user)

    return JsonResponse({"clip": _row(clip)})


def _span(wanted: dict, recording) -> tuple[str, float, float]:
    """The two times, checked against the shortest and longest a Clip may be."""
    from core import numbers

    start = numbers.finite(
        wanted.get("start", 0), least=0.0, most=numbers.A_DAY_AND_MORE
    )
    end = numbers.finite(wanted.get("end", 0), least=0.0, most=numbers.A_DAY_AND_MORE)
    if start is None or end is None:
        return "those times could not be read", 0.0, 0.0

    length = recording.duration_seconds or end
    end = min(end, length)

    if end - start < SHORTEST_SECONDS:
        return "A clip is at least one second long.", 0.0, 0.0

    longest = settings_store.longest_clip_seconds()
    if end - start > longest:
        return (
            f"A clip may be up to {longest // 60} minutes long.",
            0.0,
            0.0,
        )
    return "", start, end


@login_required
@require_POST
def change_clip(request: HttpRequest, clip_id) -> JsonResponse:
    """Adjust or Rename.

    Adjust changes the span or an option and re-renders. Rename changes the
    title or the note and renders nothing, which is why the two are told
    apart here rather than by two endpoints: what a person changed decides.
    """
    clip = _their_clip(request, clip_id)
    if clip is None:
        return JsonResponse({"error": "no such clip"}, status=404)
    if not _may_change(clip, request.user):
        # An Admin plays, downloads and deletes another person's Clip and
        # no more.
        return JsonResponse({"error": NOT_THEIRS}, status=403)

    try:
        wanted = json.loads(request.body or b"{}")
    except json.JSONDecodeError:
        return JsonResponse({"error": "that could not be read"}, status=400)

    if "title" in wanted:
        clip.title = (wanted.get("title") or clip.title)[:120]
    if "note" in wanted:
        clip.note = (wanted.get("note") or "")[:1000]

    if clip.picture is not None and any(
        key in wanted for key in ("start", "end", "burn_captions")
    ):
        return JsonResponse(
            {
                "error": "An incident clip is cut from its event; make a new "
                "one to change the span."
            },
            status=400,
        )

    adjusting = False
    if "start" in wanted or "end" in wanted:
        problem, start, end = _span(
            {
                "start": wanted.get("start", clip.start),
                "end": wanted.get("end", clip.end),
            },
            clip.recording,
        )
        if problem:
            return JsonResponse({"error": problem}, status=400)
        adjusting = adjusting or (start != clip.start or end != clip.end)
        clip.start, clip.end = start, end

    for option in ("burn_captions", "include_excerpt"):
        if option in wanted and bool(wanted[option]) != getattr(clip, option):
            setattr(clip, option, bool(wanted[option]))
            adjusting = True

    if adjusting:
        # Its file no longer matches its span, so it reads Rendering from now
        # and not only once the media worker picks the render up (Phase 13
        # chapter 12): the tab waits on that word.
        clip.state = RenderState.RENDERING
    clip.save()

    if adjusting:
        _start_render(clip)
    return JsonResponse({"clip": _row(clip), "rendering": adjusting})


@login_required
def clip_state(request: HttpRequest, clip_id) -> JsonResponse:
    """Whether a Clip's file is still being made, for the tab that waits on
    it after Save the change."""
    clip = _their_clip(request, clip_id)
    if clip is None:
        return JsonResponse({"error": "no such clip"}, status=404)
    return JsonResponse({"state": clip.state})


# A several-camera Clip's picture holds several cameras in the space of one,
# so it is cut at twice the height of a Recording's still.
WALL_STILL_HEIGHT = 216


@login_required
def clip_still(request: HttpRequest, clip_id) -> HttpResponse:
    """The first frame of a Clip's own file (Phase 13 chapter 12): for a
    several-camera Clip, the wall of cameras it plays. Cut on request and
    never kept, as a Recording's still is (viewer.still), and sent to whoever
    may open the Clip. Not found for anybody else, for a Clip of sound alone,
    and while the Clip has no file."""
    import tempfile
    from pathlib import Path

    from django.conf import settings
    from django.http import Http404

    from core import media
    from core.viewer import STILL_TIMEOUT

    clip = _their_clip(request, clip_id)
    if clip is None:
        raise Http404("no such clip")
    if not clip.is_video or clip.state != RenderState.READY or not clip.path.exists():
        raise Http404("no picture")
    Path(settings.SCRATCH_DIR).mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(
        prefix="still-", dir=str(settings.SCRATCH_DIR)
    ) as folder:
        try:
            written = media.grab_frames(
                clip.path,
                Path(folder),
                [0.0],
                height=WALL_STILL_HEIGHT,
                timeout=STILL_TIMEOUT,
            )
        except media.MediaError as problem:
            raise Http404("no frame") from problem
        data = written[0].read_bytes()
    answer = HttpResponse(data, content_type="image/jpeg")
    answer["Cache-Control"] = "private, no-store"
    return answer


@login_required
@require_POST
def rerender_clip(request: HttpRequest, clip_id) -> JsonResponse:
    """Retry a failed render, or bring burned captions up to date."""
    clip = _their_clip(request, clip_id)
    if clip is None:
        return JsonResponse({"error": "no such clip"}, status=404)
    if not _may_change(clip, request.user):
        return JsonResponse({"error": NOT_THEIRS}, status=403)

    _start_render(clip)
    return JsonResponse({"rendering": True})


@login_required
@require_POST
def delete_clip(request: HttpRequest, clip_id) -> JsonResponse:
    """Remove one Clip and its file, and nothing else."""
    clip = _their_clip(request, clip_id)
    if clip is None:
        return JsonResponse({"error": "no such clip"}, status=404)
    if not _may_delete(clip, request.user):
        return JsonResponse({"error": NOT_THEIRS}, status=403)

    _record(request, clip, "Clip deleted")
    clip.path.unlink(missing_ok=True)
    clip.delete()
    return JsonResponse({"deleted": True})


# Downloading -------------------------------------------------------------------


@login_required
def download_clip(request: HttpRequest, clip_id) -> HttpResponse:
    """One Clip: the file alone, or a zip with its excerpt and captions."""
    clip = _their_clip(request, clip_id)
    if clip is None or clip.state != RenderState.READY or not clip.path.exists():
        return HttpResponse("There is no such clip.", status=404)

    _record(request, clip, "Clip downloaded")
    clip_work.mark_downloaded(clip, clip.recording.user_id == request.user.pk)
    # Streamed from the file or from a spool, never held whole (v1.268.0).
    body, name, kind = clip_work.one_clip(clip)
    return exports.hand_over_file(body, name, kind)


@login_required
def download_all_clips(request: HttpRequest) -> HttpResponse:
    """Every Ready Clip on the My clips page, flat, with no zip inside a zip.

    With `?recording=`, every Ready Clip of that one Recording instead, for
    the viewer's Clips tab: in a Case that is every collaborator's, as the
    tab lists them; elsewhere the person's own.
    """
    wanted = request.GET.get("recording", "")
    if wanted:
        recording = Recording.objects.filter(pk=wanted).first()
        if recording is None or not cases.standing(recording, request.user):
            return redirect(reverse("clips"))
        clips = [
            one
            for one in Clip.objects.filter(recording=recording, picture__isnull=True)
            .select_related("recording", "recording__case", "recording__user")
            .order_by("start")
            if one.state == RenderState.READY
            and one.path.exists()
            and (recording.case_id or one.user_id == request.user.pk)
        ]
        stem = exports.safe_name(exports.title_of(recording))
    else:
        clips = [
            one
            for one in my_clips(request.user)
            if one.state == RenderState.READY and one.path.exists()
        ]
        stem = "clips"

    # On disk and stored, never deflated (v1.132.0): video does not compress,
    # and a zip of two hundred clips built in memory took the web worker past
    # its time limit and answered nothing.
    spool = exports.spool()
    taken: set[str] = set()
    with zipfile.ZipFile(spool, "w", zipfile.ZIP_STORED) as bundle:
        for clip in clips:
            clip_work.add_to_zip(bundle, clip, taken)
            _record(request, clip, "Clip downloaded")
            clip_work.mark_downloaded(clip, True)

    return exports.hand_over_file(
        spool,
        f"{stem} clips {timezone.localtime():%Y-%m-%d %H%M}.zip",
        "application/zip",
    )


# The Clips page ----------------------------------------------------------------


def my_clips(user) -> list:
    """Every Clip this person saved that they can still reach, newest first.

    A Clip of a Recording in a binned Case is nobody's until the Case is
    restored, so it is left out, as the viewer leaves the Recording out.
    """
    return [
        one
        for one in Clip.objects.filter(user=user)
        .select_related(
            "recording", "recording__case", "recording__user", "event", "incident"
        )
        .order_by("-created")
        if cases.reachable(one.recording)
    ]


def groups_of(clips: list, user, standing: str) -> list:
    """The Clips grouped under where each lives, the group touched last on top.

    Three kinds of place: a Case (kept with it, shared with its people), the
    Recordings made with Record now and kept on their own ("Recorded here"),
    and the Workspace ("This session", gone at sign-out). A person looking
    for a clip they made in a case finds it under that case's name; the
    heading says how long that place keeps things and opens it.
    """
    by_key: dict = {}
    for one in clips:
        recording = one.recording
        if recording.case_id:
            case = recording.case
            key = ("case", case.pk)
            heading = {
                "name": case.name,
                "url": reverse("case", args=[case.pk]) + "?tab=clips",
                "line": "Kept with the case, with its people.",
                "kind": "case",
            }
        elif recording.is_dictation:
            key = ("here", user.pk)
            heading = {
                "name": "Recorded here",
                "url": reverse("recordings"),
                "line": (
                    "Clips of your own recordings, kept for as long as the "
                    "recordings are."
                ),
                "kind": "here",
            }
        else:
            key = ("session", user.pk)
            heading = {
                "name": "This session",
                "url": reverse("recordings"),
                "line": standing,
                "kind": "session",
            }
        group = by_key.setdefault(
            key, {**heading, "key": f"{key[0]}-{key[1]}", "clips": []}
        )
        group["clips"].append(one)

    # The Compilations this person made, under their Cases (Phase 13 chapter
    # 12): a Case with one and no Clip of theirs gets a heading of its own.
    from core import compilations

    the_cases = {
        one.recording.case_id: one.recording.case
        for one in clips
        if one.recording.case_id
    }
    for made in my_compilations(user):
        case = made.case
        the_cases[case.pk] = case
        key = ("case", case.pk)
        group = by_key.setdefault(
            key,
            {
                "name": case.name,
                "url": reverse("case", args=[case.pk]) + "?tab=clips",
                "line": "Kept with the case, with its people.",
                "kind": "case",
                "key": f"case-{case.pk}",
                "clips": [],
            },
        )
        told = compilations.row(made, user)
        told["newest"] = made.created
        told["open"] = f"{group['url']}&page=compilations#compilation-{made.pk}"
        group.setdefault("compilations", []).append(told)
    for key, group in by_key.items():
        group.setdefault("compilations", [])
        group["make_url"] = ""
        # Make a compilation, on the heading of a Case the person may make
        # one in.
        if key[0] == "case" and compilations.may_change(the_cases[key[1]], user):
            group["make_url"] = reverse("compilation-arrange", args=[key[1]])

    def newest(group):
        dates = [one.created for one in group["clips"][:1]]
        dates += [one["newest"] for one in group["compilations"][:1]]
        return max(dates)

    # Newest first within a group already; the groups by their newest.
    return sorted(by_key.values(), key=newest, reverse=True)


@login_required
@require_POST
def change_sets(request: HttpRequest, case_id) -> JsonResponse:
    """Put Clips of a Case in Sets and take them out (Phase 13 chapter 13):
    `clips` are the Clips, `add` the names of the Sets to put them in (made
    if new) and `remove` the ids of the Sets to take them out of. Answers
    with every Set of the Case and which each Clip is in, so the page draws
    itself again from one answer. Members only; no audit row, as a Clip's
    rename writes none."""
    from core import clip_sets
    from core.cases import Case

    case = Case.objects.filter(pk=case_id, deleted_on__isnull=True).first()
    if case is None or not case.role_of(request.user):
        return JsonResponse({"error": "no such case"}, status=404)
    if not clips_are_on():
        return JsonResponse({"error": "clips are switched off"}, status=403)
    if not case.member(request.user):
        return JsonResponse({"error": clip_sets.NOT_THEIRS}, status=403)
    try:
        wanted = json.loads(request.body or b"{}")
    except json.JSONDecodeError:
        return JsonResponse({"error": "that could not be read"}, status=400)
    if not isinstance(wanted, dict):
        return JsonResponse({"error": "that could not be read"}, status=400)
    clips, add, remove = (wanted.get(key) or [] for key in ("clips", "add", "remove"))
    if not all(isinstance(one, list) for one in (clips, add, remove)):
        return JsonResponse({"error": "that could not be read"}, status=400)

    problem = clip_sets.change(case, request.user, clips, add, remove)
    if problem:
        return JsonResponse({"error": problem}, status=400)
    # Putting Clips in a Set is use of the Case.
    cases.note_activity(case, by=request.user)
    return JsonResponse(clip_sets.standing(case))


def my_compilations(user) -> list:
    """Every Compilation this person made in a Case they can still open,
    newest first; none while Cases are switched off."""
    from core.compilations import Compilation

    if not cases.folder_management_on():
        return []
    return [
        one
        for one in Compilation.objects.filter(user=user, case__deleted_on__isnull=True)
        .select_related("case", "case__owner")
        .order_by("-created")
        if one.case.role_of(user)
    ]


@login_required
def clips_page(request: HttpRequest) -> HttpResponse:
    """My clips: every Clip the person saved, grouped under where each lives.

    One table, one row per Clip, with a heading row for each place: a Case,
    Recorded here, or This session. A Clip made inside a Case is under that
    Case's name here and on the Case's own Clips tab, so a person finds it
    wherever they look; the Case's tab also shows what colleagues saved there.
    """
    if not clips_are_on():
        return redirect(reverse("home"))

    from core import clip_sets
    from core.pages import standing_line

    clips = my_clips(request.user)
    total = 0
    # The Sets a Clip of a Case is in (Phase 13 chapter 13), to read: asked
    # once for each Case.
    set_names: dict = {}
    for one in clips:
        one.url = f"{media_root(one.recording)}/clips/{one.pk}{one.suffix}"
        total += one.size_bytes
        case = one.recording.case if one.recording.case_id else None
        if case is not None and case.pk not in set_names:
            set_names[case.pk] = clip_sets.names_by_clip(case)
        one.set_names = (
            set_names[case.pk].get(str(one.pk), []) if case is not None else []
        )
    groups = groups_of(clips, request.user, standing_line())
    # What the person's Compilations weigh is in the size the lead gives.
    made = sum(len(group["compilations"]) for group in groups)
    total += sum(one["size"] for group in groups for one in group["compilations"])

    return render(
        request,
        "clips.html",
        {
            "page": "clips",
            "clips": clips,
            "groups": groups,
            "compilations_made": made,
            "total": f"{total / 1024 / 1024:.1f} MB",
            "any_ready": any(one.state == RenderState.READY for one in clips),
        },
    )

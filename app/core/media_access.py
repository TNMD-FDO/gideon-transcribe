"""Who may hear a Recording, asked before Caddy serves a byte of it.

Playback copies, waveforms, and Clip files are served straight from disk by
Caddy, with range requests, because a multi-gigabyte stream must never pass
through Python. What does pass through Python is the question of whether this
Login session may have that file.

An Admin may open anybody's material (ADR 0004), and every time one does, a row
is written naming the Admin, the item, and the owner. That row and the banner
on the screen are the whole of the guard rails, so neither is optional.
"""

from __future__ import annotations

import logging
from urllib.parse import unquote, urlparse

from django.http import HttpRequest, HttpResponse

from core import audit
from core.recordings import Recording

log = logging.getLogger("transcribe.media")

# What may be asked for out of a Recording's folder. Anything else, including
# the uploaded bytes and the prepared audio, is never served: the uploaded
# original is not downloadable, and keeping the media means making a Clip.
SERVABLE = ("playback.mp4", "playback.m4a", "waveform.json")
CLIPS = "clips/"
# Where the session keeps the recordings an Admin's looking in has been
# written down for, and how many it keeps.
RECORDED_KEY = "admin_served"
RECORDED_MOST = 50


def _wanted(request: HttpRequest) -> tuple[str, str, str] | None:
    """The holder and recording ids out of the path Caddy was asked for.

    The holder is the person whose Workspace it is, or the Case it is kept in,
    which is exactly the folder the file sits in on disk.

    The path arrives either as `/media/<holder>/<recording>/<file>` or with
    the prefix already stripped, because Caddy sorts the directives in a route
    and may run the strip before it asks. Both are read, so that the order of
    two lines in a Caddyfile cannot silently refuse every recording in the
    office.
    """
    path = request.headers.get("X-Forwarded-Uri") or request.META.get("PATH_INFO", "")
    path = unquote(urlparse(path).path)

    if "\x00" in path or "\\" in path:
        return None
    parts = [piece for piece in path.split("/") if piece]
    if any(piece in (".", "..") for piece in parts):
        return None
    if parts and parts[0] in ("media", "case-media"):
        parts = parts[1:]

    # <user id or case id> / <recording id> / <file>
    if len(parts) < 3:
        return None
    return parts[0], parts[1], "/".join(parts[2:])


def media_root(recording) -> str:
    """The URL a Recording's files hang off, which follows where they live.

    Caddy is given two roots, `scratch/` and `cases/`, so the prefix says
    which. A Recording that moves into a Case changes prefix with its files
    and its old URL stops working, which is the intent.
    """
    if recording.case_id:
        return f"/case-media/{recording.case_id}/{recording.pk}"
    return f"/media/{recording.user_id}/{recording.pk}"


def playback_url(recording) -> str:
    """The playback copy's URL from the record alone (v1.134.0): the root
    and the name the probe gives it; "" until the copy is ready."""
    from core import incidents

    name = incidents.playback_name(recording)
    return f"{media_root(recording)}/{name}" if name else ""


def holder_of(recording) -> str:
    """The folder a Recording's files sit in, named as the URL names it.

    Checked rather than trusted: a path claiming the wrong holder is refused,
    so a Recording moved into a Case cannot still be fetched by its old URL.
    """
    return str(recording.case_id) if recording.case_id else str(recording.user_id)


def servable(name: str) -> bool:
    """One of the three fixed names, or one file directly under clips/.

    Nothing that climbs (v1.130.0): Caddy's file server resolves ".." inside
    its root, which is every holder's folder, so a clip name that climbed out
    of its recording would have been approved here for a recording the
    session had and served from one it did not.
    """
    if name in SERVABLE:
        return True
    if not name.startswith(CLIPS):
        return False
    rest = name[len(CLIPS) :]
    return (
        bool(rest) and "/" not in rest and rest not in (".", "..") and "\\" not in rest
    )


def may_serve(request: HttpRequest) -> HttpResponse:
    """Caddy's question: may this session have this file?

    Answered with nothing but a status. Caddy serves the bytes itself if the
    answer is yes.
    """
    if not request.user.is_authenticated:
        return HttpResponse(status=401)

    asked = _wanted(request)
    if asked is None:
        return HttpResponse(status=404)
    owner_id, recording_id, name = asked

    from core import compilations

    if recording_id == compilations.FOLDER:
        # A Compilation's file sits in its Case's folder, beside the
        # Recordings' folders and not inside one (Phase 13 chapter 11).
        return _may_serve_compilation(request, owner_id, name)

    if not servable(name):
        # The uploaded bytes and the audio the model heard are not for
        # anybody: what a person keeps, they keep as a Clip or an export.
        return HttpResponse(status=404)

    recording = Recording.objects.filter(pk=recording_id).select_related("user").first()
    if recording is None or holder_of(recording) != owner_id:
        return HttpResponse(status=404)

    # Nothing in a Case that is in the Recycle bin is served to anybody; the
    # uploader and the members of the Recording's Case have it as their own;
    # an Admin looking in is audited; nobody else is told it is there.
    from core import cases

    standing = cases.standing(recording, request.user)
    if not standing:
        return HttpResponse(status=404)
    if standing == "own":
        return HttpResponse(status=200)

    # One row per recording per Login session (v1.134.0): the player asks
    # for a byte range at a time, and each range had written a row, so one
    # scrub wrote dozens. The session remembers which recordings it has
    # recorded; a new sign-in starts afresh and writes again.
    recorded = request.session.get(RECORDED_KEY) or []
    if str(recording.pk) in recorded:
        return HttpResponse(status=200)
    request.session[RECORDED_KEY] = (recorded + [str(recording.pk)])[-RECORDED_MOST:]

    audit.write(
        audit.Category.ADMIN,
        "Playback copy served to an Admin",
        actor=request.user,
        request=request,
        affected_user=cases.affected_by(recording, request.user),
        object_type="recording",
        object_id=recording.pk,
        object_label=recording.original_filename,
        file=name,
    )
    return HttpResponse(status=200)


def _may_serve_compilation(request, case_id: str, name: str) -> HttpResponse:
    """May this session have this Compilation's file: `<its id>.mp4`,
    directly under the Case's compilations folder, Ready, in a Case that is
    not in the Recycle bin, asked by a member of the Case or by an Admin,
    whose looking is written down once a Login session as a Recording's is.
    Anything else is not found."""
    import uuid

    from core.cases import Case
    from core.clips import RenderState
    from core.compilations import Compilation

    stem, dot, ending = name.partition(".")
    if dot != "." or ending != "mp4":
        return HttpResponse(status=404)
    try:
        wanted = uuid.UUID(stem)
        case_key = uuid.UUID(case_id)
    except ValueError:
        return HttpResponse(status=404)
    if stem != str(wanted):
        # Only the id as the app writes it: nothing that merely parses.
        return HttpResponse(status=404)

    compilation = (
        Compilation.objects.filter(pk=wanted, case_id=case_key, state=RenderState.READY)
        .select_related("case", "case__owner")
        .first()
    )
    if compilation is None:
        return HttpResponse(status=404)
    case: Case = compilation.case
    if case.deleted_on is not None:
        return HttpResponse(status=404)
    role = case.role_of(request.user)
    if not role:
        return HttpResponse(status=404)
    if role != "admin":
        return HttpResponse(status=200)

    recorded = request.session.get(RECORDED_KEY) or []
    if str(compilation.pk) in recorded:
        return HttpResponse(status=200)
    request.session[RECORDED_KEY] = (recorded + [str(compilation.pk)])[-RECORDED_MOST:]
    audit.write(
        audit.Category.ADMIN,
        "Playback copy served to an Admin",
        actor=request.user,
        request=request,
        affected_user=case.owner,
        object_type="compilation",
        object_id=compilation.pk,
        object_label=compilation.label,
        file=name,
    )
    return HttpResponse(status=200)


def may_serve_map(request: HttpRequest) -> HttpResponse:
    """Caddy's question before the street map (Phase 12 chapter 1): the one
    file under the maps root, to any signed-in person while Maps are on. It
    is a public map of the region and not content, so no row is written."""
    if not request.user.is_authenticated:
        return HttpResponse(status=401)
    from core import camera_paths, maps

    if not camera_paths.on():
        return HttpResponse(status=404)
    path = request.headers.get("X-Forwarded-Uri") or request.META.get("PATH_INFO", "")
    path = unquote(urlparse(path).path)
    parts = [piece for piece in path.split("/") if piece]
    if parts and parts[0] == "maps":
        parts = parts[1:]
    if parts != [maps.BASEMAP_NAME]:
        return HttpResponse(status=404)
    return HttpResponse(status=200)

"""The Compilation's pages: the arranging page, and what its row can do.

Phase 13 chapter 11. Who may do what is the Clips' own rule, read from the
Case: every member makes, renames, changes, retries, downloads and deletes;
an Admin who is not a member plays, downloads and deletes and no more;
anybody else is told it is not there.
"""

from __future__ import annotations

import json
import logging

from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from core import audit, case_bar, cases, compilation_work, compilations, exports
from core.cases import Case
from core.clip_pages import clips_are_on
from core.clips import RenderState
from core.compilations import Compilation

log = logging.getLogger("transcribe.compilations")

# One Compilation is joined at a time on the media worker, which runs several
# jobs at once: a join of sixty Clips is work enough for one slot.
COMPILATION_LOCK = "compilation"


def start_render(compilation: Compilation) -> None:
    from core.tasks import render_compilation

    render_compilation.configure(lock=COMPILATION_LOCK).defer(
        compilation_id=str(compilation.pk)
    )


def _the_case(request, case_id) -> Case:
    """The Case, to whoever may open it; not found to anybody else and while
    it is in the Recycle bin."""
    case = get_object_or_404(Case, pk=case_id, deleted_on__isnull=True)
    if not case.role_of(request.user):
        raise Http404("not this person's case")
    return case


def _theirs(request, compilation_id) -> Compilation | None:
    compilation = (
        Compilation.objects.filter(pk=compilation_id, case__deleted_on__isnull=True)
        .select_related("case", "case__owner")
        .first()
    )
    if compilation is None or not compilation.case.role_of(request.user):
        return None
    return compilation


def _record(request, compilation: Compilation, event: str) -> None:
    """Every row carries the id, how many Clips and how long, and the four
    choices; never the title, never the title card's second line and never
    a word said."""
    owner = compilation.case.owner
    audit.write(
        audit.Category.CLIPS,
        event,
        actor=request.user,
        request=request,
        affected_user=owner if owner.pk != request.user.pk else None,
        object_type="compilation",
        object_id=compilation.pk,
        object_label=compilation.label,
        cards=compilation.cards,
        corner=compilation.corner,
        burn_captions=compilation.burn_captions,
        title_card=compilation.title_card,
    )


def _tab_url(case, compilation: Compilation | None = None) -> str:
    """The Compilations page of the Case's Clips tab (Phase 13 chapter 14
    gave them a page of their own), at one of them when one is given."""
    url = reverse("case", args=[case.pk]) + "?tab=clips&page=compilations"
    return f"{url}#compilation-{compilation.pk}" if compilation is not None else url


# The arranging page ------------------------------------------------------------


def choices(case) -> list:
    """Every Clip of the Case as the arranging page draws it: what a part
    would keep of it, with its picture, its file and whether it can be added."""
    from core import clips_tab
    from core.clips import Clip
    from core.media_access import media_root

    clips = list(
        Clip.objects.filter(recording__case=case).select_related(
            "recording", "recording__case", "recording__transcript", "incident"
        )
    )
    lines = clips_tab._lines_of(clips)
    out = []
    for clip in clips:
        one = compilations.part_of(clip, lines.get(clip.pk, []))
        # The notice is the Word list's; the page has no use for it.
        one.pop("notice", None)
        one.update(
            id=str(clip.pk),
            ready=clip.state == RenderState.READY,
            shown_state=clip.shown_state,
            length=clip.length,
            still=clips_tab.still_of(clip, one["kind"]),
            url=f"{media_root(clip.recording)}/clips/{clip.pk}{clip.suffix}",
        )
        out.append(one)
    out.sort(key=lambda one: one["when_key"])
    return out


@login_required
def arrange(request: HttpRequest, case_id) -> HttpResponse:
    """The arranging page: empty, filled with the Clips ticked on the tab
    (`clips`, in the order things happened), or filled from a Compilation
    (`from`), to change it or, with `copy`, to make a second one."""
    case = _the_case(request, case_id)
    if not clips_are_on() or not compilations.may_change(case, request.user):
        raise Http404("not offered here")

    every = choices(case)
    known = {one["id"]: one for one in every}
    order: list[str] = []
    gone: list[str] = []
    title = ""
    replace = ""
    cards, corner, captions = True, True, False
    # The title card is ticked to start with on a new Compilation, by the
    # maintainer's word (Phase 13 chapter 13); changing or copying one
    # starts from what that one had.
    lead, own = True, ""

    source = None
    asked = request.GET.get("from", "")
    if asked:
        source = Compilation.objects.filter(pk=_uuid_or_none(asked), case=case).first()
        if source is None:
            raise Http404("no such compilation")
    if source is not None:
        for part in source.parts or []:
            if part.get("clip") in known and known[part["clip"]]["ready"]:
                order.append(part["clip"])
            else:
                gone.append(part.get("title", ""))
        cards, corner, captions = source.cards, source.corner, source.burn_captions
        lead, own = source.title_card, source.title_line
        if request.GET.get("copy"):
            title = f"Copy of {source.title}"[:120]
        else:
            title = source.title
            replace = str(source.pk)
    else:
        ticked = {one for one in (request.GET.get("clips", "") or "").split(",") if one}
        # `every` is already in the order things happened.
        order = [one["id"] for one in every if one["id"] in ticked and one["ready"]]

    page = {
        "clips": every,
        "order": order,
        "gone": gone,
        "title": title,
        "replace": replace,
        "cards": cards,
        "corner": corner,
        "captions": captions,
        "lead": lead,
        "own": own,
        "lead_seconds": compilations.LEAD_SECONDS,
        # What the card says while the title box is empty.
        "next_title": compilations.next_title(case),
        "least": compilations.LEAST,
        "most": compilations.MOST,
        "longest": compilations.LONGEST_SECONDS,
        "card_seconds": compilations.CARD_SECONDS,
        "make_url": reverse("compilation-make", args=[case.pk]),
        "back_url": _tab_url(case),
    }
    return render(
        request,
        "compilation.html",
        {
            "case": case,
            # A page inside a case: Cases is lit in the rail, as on its tabs.
            "page": "cases",
            "arranging": page,
            "changing": bool(replace),
            "back_url": page["back_url"],
            "case_bar": case_bar.bar(
                case,
                on="clips",
                here="Change a compilation" if replace else "New compilation",
            ),
        },
    )


def _uuid_or_none(typed: str):
    import uuid

    try:
        return uuid.UUID(str(typed))
    except ValueError:
        return None


@login_required
@require_POST
def make(request: HttpRequest, case_id) -> JsonResponse:
    """Make the compilation: a new row, or with `replace` the same row made
    again from the Clips as they are now. The join starts at once."""
    case = _the_case(request, case_id)
    if not clips_are_on():
        return JsonResponse({"error": "clips are switched off"}, status=403)
    if not compilations.may_change(case, request.user):
        return JsonResponse({"error": compilations.NOT_THEIRS}, status=403)

    try:
        wanted = json.loads(request.body or b"{}")
    except json.JSONDecodeError:
        return JsonResponse({"error": "that could not be read"}, status=400)
    if not isinstance(wanted, dict) or not isinstance(wanted.get("clips"), list):
        return JsonResponse({"error": "that could not be read"}, status=400)

    cards = bool(wanted.get("cards", True))
    # Nothing said about a title card means none, as before v1.308.0; the
    # arranging page always says.
    lead = bool(wanted.get("title_card", False))
    parts, problem = compilations.parts_from(case, wanted["clips"])
    problem = problem or compilations.too_long(parts, cards, lead)
    if problem:
        return JsonResponse({"error": problem}, status=400)
    seconds = compilations.lay_out(parts, cards, lead)

    title = " ".join(str(wanted.get("title") or "").split())[:120]
    by = request.user.shown_name or request.user.username

    replace = wanted.get("replace")
    if replace:
        compilation = Compilation.objects.filter(
            pk=_uuid_or_none(replace), case=case
        ).first()
        if compilation is None:
            return JsonResponse({"error": "no such compilation"}, status=404)
        if compilation.state == RenderState.RENDERING:
            return JsonResponse(
                {"error": "This compilation is still being made. Try again shortly."},
                status=409,
            )
        compilation.title = title or compilation.title
        event = "Compilation changed"
    else:
        compilation = Compilation(
            case=case,
            user=request.user,
            made_by_name=by,
            title=title or compilations.next_title(case),
        )
        event = "Compilation created"

    compilation.cards = cards
    compilation.corner = bool(wanted.get("corner", True))
    compilation.burn_captions = bool(wanted.get("captions", False))
    compilation.title_card = lead
    compilation.title_line = (
        " ".join(str(wanted.get("title_line") or "").split())[
            : compilations.TITLE_LINE_MOST
        ].strip()
        if lead
        else ""
    )
    compilation.step = 0
    compilation.parts = parts
    compilation.seconds = seconds
    compilation.state = RenderState.RENDERING
    compilation.failure_class = ""
    compilation.save()

    _record(request, compilation, event)
    start_render(compilation)
    # Making or changing a Compilation is use of its Case.
    cases.note_activity(case, by=request.user)
    return JsonResponse({"id": str(compilation.pk), "url": _tab_url(case, compilation)})


# What a row can do ---------------------------------------------------------------


@login_required
def state(request: HttpRequest, compilation_id) -> JsonResponse:
    """Whether it is still being made, and while it is, how far along
    (Phase 13 chapter 13), for the tab that waits on it."""
    compilation = _theirs(request, compilation_id)
    if compilation is None:
        return JsonResponse({"error": "no such compilation"}, status=404)
    told = {"state": compilation.state}
    if compilation.state == RenderState.RENDERING:
        told.update(compilations.progress(compilation))
    return JsonResponse(told)


@login_required
@require_POST
def rename(request: HttpRequest, compilation_id) -> JsonResponse:
    """A new title and nothing else: no row, as a Clip's rename writes none."""
    compilation = _theirs(request, compilation_id)
    if compilation is None:
        return JsonResponse({"error": "no such compilation"}, status=404)
    if not compilations.may_change(compilation.case, request.user):
        return JsonResponse({"error": compilations.NOT_THEIRS}, status=403)
    try:
        wanted = json.loads(request.body or b"{}")
    except json.JSONDecodeError:
        return JsonResponse({"error": "that could not be read"}, status=400)
    title = " ".join(str((wanted or {}).get("title") or "").split())[:120]
    if not title:
        return JsonResponse({"error": "A compilation needs a title."}, status=400)
    compilation.title = title
    compilation.save(update_fields=["title"])
    return JsonResponse({"title": title})


@login_required
@require_POST
def retry(request: HttpRequest, compilation_id) -> JsonResponse:
    """Try a failed join again, from the Clips it names."""
    compilation = _theirs(request, compilation_id)
    if compilation is None:
        return JsonResponse({"error": "no such compilation"}, status=404)
    if not clips_are_on():
        return JsonResponse({"error": "clips are switched off"}, status=403)
    if not compilations.may_change(compilation.case, request.user):
        return JsonResponse({"error": compilations.NOT_THEIRS}, status=403)
    if compilation.state != RenderState.FAILED:
        return JsonResponse(
            {"error": "Only a failed compilation is retried."}, status=409
        )
    compilation.state = RenderState.RENDERING
    compilation.failure_class = ""
    compilation.step = 0
    compilation.save(update_fields=["state", "failure_class", "step"])
    start_render(compilation)
    return JsonResponse({"rendering": True})


@login_required
@require_POST
def delete(request: HttpRequest, compilation_id) -> JsonResponse:
    """Remove one Compilation and its file, and nothing else: no Clip goes."""
    compilation = _theirs(request, compilation_id)
    if compilation is None:
        return JsonResponse({"error": "no such compilation"}, status=404)
    if not compilations.may_delete(compilation.case, request.user):
        return JsonResponse({"error": compilations.NOT_THEIRS}, status=403)
    _record(request, compilation, "Compilation deleted")
    compilation.path.unlink(missing_ok=True)
    compilation.delete()
    return JsonResponse({"deleted": True})


@login_required
def download(request: HttpRequest, compilation_id) -> HttpResponse:
    """The zip: the one file, the list of its Clips, the captions."""
    compilation = _theirs(request, compilation_id)
    if (
        compilation is None
        or not clips_are_on()
        or compilation.state != RenderState.READY
        or not compilation.path.exists()
    ):
        return HttpResponse("There is no such compilation.", status=404)
    _record(request, compilation, "Compilation downloaded")
    if compilations.may_change(compilation.case, request.user):
        # A member's download is use of the Case; an Admin looking in is not.
        cases.note_activity(compilation.case, by=request.user)
    body, name, kind = compilation_work.download(compilation)
    return exports.hand_over_file(body, name, kind)

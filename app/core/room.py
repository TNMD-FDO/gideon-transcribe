"""Room before upload (v1.291.0; Phase 2, "Room: the per-user quota"; the
drawing docs/spec/mockups/phase-2-room-before-upload.html).

Until this release a person learnt their files did not fit only after
pressing Upload and transcribe: the Batch and its Recordings were made, each
upload asked the hook, and every row came back Refused. The Upload page and
Bulk transcription now count the chosen files against the space before
anything is sent, and say so with the choices beside it: a Raise of the
person's own while the server has room to spare, sending only the files that
fit, and a list of what is using the space.

This module holds what those pages read: the lines at the head of a page,
the figures the page's script counts with, the list of what is using a
person's space, and the two small views (the Raise of one's own, the list).
The rule of a Raise itself is core.quota_raises.
"""

from __future__ import annotations

from django.contrib.auth.decorators import login_required
from django.db.models import Sum
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_GET, require_POST

from core import quota_raises, uploads

# The list shows this many places by name and sums the rest in one line.
PLACES_SHOWN = 8


def lines(user) -> dict:
    """What stands at the head of Home, the Upload page and Bulk
    transcription about this person's space: the amber line from 80 per
    cent, the quiet line of a Raise, the amber line of a Raise's last week,
    and the Raise of their own beside the first."""
    warning = uploads.storage_warning(user)
    ending = quota_raises.ending(user)
    return {
        "warning": warning,
        "ending": ending,
        # One line about the Raise at a time: its last week says more.
        "notice": None if ending else quota_raises.notice(user),
        "offer": quota_raises.own_offer(user) if warning else None,
    }


def page_data(user, to_cases=()) -> dict:
    """The figures a page's script counts the chosen files with.

    A file going into somebody else's Case counts against that owner's
    space, so each such Case names its owner and the page is given what that
    owner has left, as the Upload page's case list already says in words.
    """
    where: dict[str, str] = {}
    others: dict[str, dict] = {}
    for case in to_cases:
        if case.owner_id == user.pk:
            continue
        key = str(case.owner_id)
        where[str(case.pk)] = key
        if key not in others:
            others[key] = {
                "name": case.owner.shown_name,
                "room": uploads.room_left(case.owner),
            }
    return {
        "mine": {
            "used": uploads.used_bytes(user),
            "quota": uploads.quota_bytes(user),
        },
        "cases": where,
        "others": others,
        "near": uploads.QUOTA_WARNING_SHARE,
        "raise": quota_raises.own_offer(user),
        "notice": quota_raises.notice(user) or "",
        "urls": {"raise": reverse("room-raise"), "using": reverse("room-using")},
    }


def over(user, adding: dict) -> tuple | None:
    """The first space these files would go over: (whose, the figure after
    them, their space), or None when everything fits. `adding` is bytes by
    the person whose space takes them."""
    for whose, size in adding.items():
        space = uploads.quota_bytes(whose)
        after = uploads.used_bytes(whose) + size
        if after > space:
            return whose, after, space
    return None


def _day(moment) -> str:
    local = timezone.localtime(moment)
    if local.date() == timezone.localdate():
        return "today"
    return f"{local.day} {local.strftime('%B %Y')}"


def using(user) -> dict:
    """What is using this person's space, largest first: each Case they own
    (one the Retention policy put in the Recycle bin still counts until it is
    restored or deleted permanently) and their recordings in no Case. Counted
    as uploads.used_bytes counts, so the list adds up to the figure the
    person is told."""
    from core.cases import Case
    from core.documents import Document
    from core.recordings import Recording, summed_disk_bytes

    # Any Recording never measured is measured once, as the quota does.
    in_cases = Recording.objects.filter(case__owner=user)
    summed_disk_bytes(in_cases)
    sizes: dict = {}
    for row in in_cases.values("case").annotate(total=Sum("on_disk_bytes")):
        sizes[row["case"]] = row["total"] or 0
    papers = Document.objects.filter(case__owner=user)
    for row in papers.values("case").annotate(total=Sum("size_bytes")):
        sizes[row["case"]] = sizes.get(row["case"], 0) + (row["total"] or 0)

    rows = []
    for case in Case.objects.filter(pk__in=list(sizes)):
        size = sizes.get(case.pk, 0)
        if size <= 0:
            continue
        binned = case.is_binned
        rows.append(
            {
                "name": case.name,
                "what": "in the Recycle bin" if binned else "your case",
                "bytes": size,
                "last": _day(case.last_activity),
                "url": (
                    reverse("recycle-bin")
                    if binned
                    else reverse("case", args=[case.pk])
                ),
                "link": "Recycle bin" if binned else "Open the case",
                "binned": binned,
            }
        )
    loose = summed_disk_bytes(user.recordings.filter(case__isnull=True))
    if loose > 0:
        rows.append(
            {
                "name": "Recordings in no case",
                "what": "",
                "bytes": loose,
                "last": "this session",
                "url": reverse("recordings"),
                "link": "My recordings",
                "binned": False,
            }
        )
    rows.sort(key=lambda one: -one["bytes"])
    for one in rows:
        one["size"] = uploads.as_size(one["bytes"])
    shown, rest = rows[:PLACES_SHOWN], rows[PLACES_SHOWN:]
    return {
        "rows": shown,
        "rest": len(rest),
        "rest_size": uploads.as_size(sum(one["bytes"] for one in rest)),
        "binned": any(one["binned"] for one in rows),
        "total": uploads.as_size(sum(one["bytes"] for one in rows)),
    }


@login_required
@require_GET
def using_page(request: HttpRequest) -> HttpResponse:
    """The list alone, fetched when its fold is first opened."""
    return render(request, "room-using.html", {"using": using(request.user)})


def _wants_json(request: HttpRequest) -> bool:
    return "application/json" in (request.headers.get("Accept") or "")


@login_required
@require_POST
def raise_own(request: HttpRequest) -> HttpResponse:
    """A person raises their own space. The Upload page's script asks for an
    answer it can read, so the chosen files stay chosen; a plain form (the
    amber line on Home) is sent back to the page it stood on."""
    try:
        quota_raises.raise_own(request.user, request=request)
    except quota_raises.NotOffered as trouble:
        if _wants_json(request):
            return JsonResponse({"error": str(trouble)}, status=409)
    if _wants_json(request):
        from core import cases

        to_cases = cases.cases_for(request.user) if cases.folder_management_on() else ()
        return JsonResponse({"room": page_data(request.user, to_cases)})
    back = request.POST.get("next") or ""
    if not url_has_allowed_host_and_scheme(
        back, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        back = reverse("home")
    return redirect(back)

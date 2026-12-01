"""The pages of a Maintenance window (Phase 13 chapter 6).

Three things: the Maintenance page a held person is shown, the small answer
a page's script is given in its place, and the Admin panel's Maintenance
page, where a window is scheduled, changed, cancelled and ended.

Scheduling is outside the settings tray, as the Users page's actions are: a
window is an event and not a setting, so it takes effect when the button is
pressed, with its own audit row.
"""

from __future__ import annotations

from django.contrib import messages
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone

from core import maintenance, signin
from core.maintenance import MaintenanceWindow
from core.panel import admins_only, furniture

# How often the Maintenance page and a covered page ask whether the site is
# back, in seconds.
ASK_EVERY = 60


# What a held person is shown ----------------------------------------------------


def page(request: HttpRequest, turned_away: bool = False) -> HttpResponse:
    """The Maintenance page, with the status 503 so nothing takes it for the
    page that was asked for.

    Three sets of closing words: for a sign-in just turned away, for a person
    who is signed in and held, and for anyone else who opens the site.
    """
    window = maintenance.open_now()
    if window is None:
        # The window closed between the question and the answer.
        return redirect(reverse("sign-in"))
    session = signin.current_session(request)
    answer = render(
        request,
        "maintenance.html",
        {
            **maintenance.state_for(request.user),
            # The page is drawn without the rail and the idle warning: every
            # place in the rail leads back here, and the clock stands still.
            "bare": True,
            "signed_in": session is not None,
            "turned_away": turned_away,
            # Where the page goes when the site is back. An address that was
            # asked for plainly is asked for again; one that was sent a form
            # is not, since that would send the form a second time.
            "go": (
                ""
                if request.method == "GET"
                else (reverse("sign-in") if turned_away else reverse("home"))
            ),
            "ask_every": ASK_EVERY,
            "has_logo": _has_logo(),
            "office_name": _office_name(),
        },
        status=503,
    )
    left = max(int((window.ends - timezone.now()).total_seconds()), ASK_EVERY)
    answer["Retry-After"] = str(left)
    return answer


def held_json(request: HttpRequest) -> JsonResponse:
    """What a page's script is told while its person is held."""
    return JsonResponse(
        {"maintenance": True, **maintenance.state_for(request.user)}, status=503
    )


def state(request: HttpRequest) -> JsonResponse:
    """Whether a window is open and whether it holds whoever asks. Asked by
    the Maintenance page and by a covered page, once a minute; it says the
    hour the site is back and the Admin's message, which the sign-in page
    shows to anyone in any case, and nothing else."""
    return JsonResponse(maintenance.state_for(request.user))


def recording_live(request: HttpRequest) -> bool:
    """Whether this person is in the middle of a Live recording and is asking
    for something of the Record page. It is let finish: a recording of a
    person speaking cannot be made again."""
    if not request.user.is_authenticated or not request.path.startswith("/record/"):
        return False
    from core.recordings import MediaState, Recording

    return Recording.objects.filter(
        user=request.user, batch__is_live=True, media_state=MediaState.UPLOADING
    ).exists()


def _has_logo() -> bool:
    from core import branding

    return branding.current() is not None


def _office_name() -> str:
    from core import branding

    return branding.office_name()


# The Admin panel's page ---------------------------------------------------------


def _row(window: MaintenanceWindow, now) -> dict:
    local_start = timezone.localtime(window.starts)
    local_end = timezone.localtime(window.ends)
    if window.cancelled_at is not None:
        ended = (
            f"Cancelled on {maintenance.short_day(window.cancelled_at)} "
            f"by {window.cancelled_by_name or 'an Admin'}"
        )
    elif window.closed_at is not None:
        ended = (
            f"Ended early at {maintenance.clock(window.closed_at)} "
            f"by {window.closed_by_name or 'an Admin'}"
        )
    else:
        ended = "Ran to its end"
    return {
        "id": window.pk,
        "when": maintenance.short_span(window.starts, window.ends),
        "long_when": maintenance.span_words(window.starts, window.ends),
        "message": window.message,
        "by": window.scheduled_by_name,
        "at": f"{maintenance.short_day(window.scheduled_at)} "
        f"{maintenance.clock(window.scheduled_at)}",
        "ended": ended,
        "starts_day": f"{local_start:%Y-%m-%d}",
        "starts_time": f"{local_start:%H:%M}",
        "ends_day": f"{local_end:%Y-%m-%d}",
        "ends_time": f"{local_end:%H:%M}",
        "left": maintenance.left_words(window.ends - now),
        "until": maintenance.clock(window.ends),
    }


@admins_only
def panel_page(request: HttpRequest) -> HttpResponse:
    """Schedule, change, cancel, end; and while one is open, who is held and
    what is still running."""
    if request.method == "POST":
        return _act(request)

    now = timezone.now()
    open_window = maintenance.open_now(now)
    changing = None
    wanted = request.GET.get("change", "")
    if wanted.isdigit():
        found = MaintenanceWindow.objects.filter(pk=int(wanted)).first()
        if found is not None and found.is_coming(now):
            changing = _row(found, now)

    # What the form starts with: a refused form's own values, then the window
    # being changed, then nothing.
    form = request.session.pop("maintenance_form", None) or changing or {}

    opened = None
    if open_window is not None:
        running = maintenance.still_running()
        opened = {
            **_row(open_window, now),
            "people": maintenance.people_held(),
            "turned_away": maintenance.turned_away(open_window),
            **running,
            "busy": bool(running["running"] or running["queued"]),
        }
    local_now = timezone.localtime(now)
    return render(
        request,
        "panel/maintenance.html",
        {
            **furniture(request, "panel-maintenance"),
            "opened": opened,
            "coming": [_row(one, now) for one in maintenance.coming(now)],
            "past": [_row(one, now) for one in maintenance.past(now)],
            "form": form,
            "changing": changing,
            "problem": request.session.pop("maintenance_problem", ""),
            "warning_hours": maintenance.warning_hours(),
            "today": f"{local_now:%Y-%m-%d}",
            "message_most": maintenance.MESSAGE_MOST,
            "time_zone": timezone.get_current_timezone_name(),
        },
    )


def _act(request: HttpRequest) -> HttpResponse:
    """One of the page's five buttons."""
    here = reverse("panel-maintenance")
    action = request.POST.get("action", "")
    found = None
    wanted = request.POST.get("window", "")
    if wanted.isdigit():
        found = MaintenanceWindow.objects.filter(pk=int(wanted)).first()

    try:
        if action == "schedule":
            starts, ends = _span(request)
            window = maintenance.schedule(
                request.user,
                starts,
                ends,
                request.POST.get("message", ""),
                request=request,
            )
            messages.info(
                request,
                f"Scheduled: {maintenance.span_words(starts, ends)}. "
                f"{_the_warning(window)}",
            )
        elif action == "change" and found is not None:
            starts, ends = _span(request)
            maintenance.change(
                found,
                request.user,
                starts,
                ends,
                request.POST.get("message", ""),
                request=request,
            )
            messages.info(
                request,
                f"Changed: {maintenance.span_words(found.starts, found.ends)}.",
            )
        elif action == "end-time" and found is not None:
            ends = maintenance.moment_from(
                request.POST.get("ends_day", ""), request.POST.get("ends_time", "")
            )
            maintenance.change(
                found, request.user, found.starts, ends, found.message, request=request
            )
            messages.info(request, f"The window now ends at {maintenance.clock(ends)}.")
        elif action == "cancel" and found is not None:
            maintenance.cancel(found, request.user, request=request)
            messages.info(request, "Cancelled. The warning has gone from every page.")
        elif action == "end" and found is not None:
            maintenance.end_now(found, request.user, request=request)
            messages.info(request, "Ended. Everyone can use the site again.")
        else:
            messages.info(request, "That window is no longer there.")
    except maintenance.Refused as refusal:
        request.session["maintenance_problem"] = str(refusal)
        if action in ("schedule", "change"):
            request.session["maintenance_form"] = {
                "starts_day": request.POST.get("starts_day", ""),
                "starts_time": request.POST.get("starts_time", ""),
                "ends_day": request.POST.get("ends_day", ""),
                "ends_time": request.POST.get("ends_time", ""),
                "message": request.POST.get("message", ""),
            }
            if action == "change" and found is not None:
                return redirect(f"{here}?change={found.pk}")
    return redirect(here)


def _span(request: HttpRequest):
    return (
        maintenance.moment_from(
            request.POST.get("starts_day", ""), request.POST.get("starts_time", "")
        ),
        maintenance.moment_from(
            request.POST.get("ends_day", ""), request.POST.get("ends_time", "")
        ),
    )


def _the_warning(window: MaintenanceWindow) -> str:
    """When people begin to be warned, said to the Admin so nothing is assumed."""
    from datetime import timedelta

    begins = window.starts - timedelta(hours=maintenance.warning_hours())
    if begins <= timezone.now():
        return "People are being warned on every page from now."
    return (
        f"The warning starts on {maintenance.day_words(begins)} "
        f"at {maintenance.clock(begins)}."
    )

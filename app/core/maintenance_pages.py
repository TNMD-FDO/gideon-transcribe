"""The pages of a Maintenance window (Phase 13 chapter 6).

Three things: the Maintenance page a held person is shown, the small answer
a page's script is given in its place, and the Admin panel's Maintenance
page, where a window is scheduled, changed, cancelled and ended.

Scheduling is outside the settings tray, as the Users page's actions are: a
window is an event and not a setting, so it takes effect when the button is
pressed, with its own audit row.
"""

from __future__ import annotations

from datetime import timedelta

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
#
# Redrawn in Phase 13 chapter 7: Start maintenance now, a calendar in which
# any number of days is pressed, two clocks whose hours and minutes are
# scrolled, and Add time on the window that is open. The page works as plain
# HTML (the days are tick boxes and the clocks are lists); its script makes
# the lists scroll and writes the sentence that says what will happen.

# What the clocks read before anything is touched: an evening, two hours.
STARTS_AT = (18, 0)
ENDS_AT = (20, 0)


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
        "days": [f"{local_start:%Y-%m-%d}"],
        "starts_hour": local_start.hour,
        "starts_minute": local_start.minute,
        "ends_hour": local_end.hour,
        "ends_minute": local_end.minute,
        "left": maintenance.left_words(window.ends - now),
        "until": maintenance.clock(window.ends),
    }


def _whole(words, otherwise: int = -1) -> int:
    try:
        return int(str(words).strip())
    except (TypeError, ValueError):
        return otherwise


def _choices(values, chosen: int) -> list[dict]:
    return [
        {"value": one, "words": f"{one:02d}", "on": one == chosen} for one in values
    ]


def _clock(form: dict, which: str, otherwise: tuple[int, int]) -> dict:
    """One clock's two lists, lit at what the form holds."""
    hour = _whole(form.get(f"{which}_hour"), otherwise[0])
    minute = _whole(form.get(f"{which}_minute"), otherwise[1])
    return {
        "hours": _choices(range(24), hour),
        "minutes": _choices(maintenance.minute_choices(minute), minute),
    }


@admins_only
def panel_page(request: HttpRequest) -> HttpResponse:
    """Start now, schedule, change, cancel, add time, end; and while a window
    is open, who is held and what is still running."""
    if request.method == "POST":
        return _act(request)

    now = timezone.now()
    local_now = timezone.localtime(now)
    open_window = maintenance.open_now(now)
    changing = found = None
    wanted = request.GET.get("change", "")
    if wanted.isdigit():
        found = MaintenanceWindow.objects.filter(pk=int(wanted)).first()
        if found is not None and found.is_coming(now):
            changing = _row(found, now)
        else:
            found = None

    # What the form starts with: a refused form's own values, then the window
    # being changed, then an evening with no day pressed.
    form = request.session.pop("maintenance_form", None) or changing or {}

    running = maintenance.still_running()
    people = maintenance.people_held()
    opened = None
    if open_window is not None:
        row = _row(open_window, now)
        opened = {
            **row,
            "people": people,
            "turned_away": maintenance.turned_away(open_window),
            **running,
            "busy": bool(running["running"] or running["queued"]),
            "clock": _clock(row, "ends", ENDS_AT),
        }

    # Where a refusal is said: beside the card it came from. Start now's
    # card is not drawn while a window is open, so its refusal is said on
    # the open window's.
    problem_at = request.session.pop("maintenance_problem_at", "")
    if problem_at == "now" and opened is not None:
        problem_at = "open"

    # Until a set time, on Start maintenance now: an hour on, to the next
    # five minutes, until something else is scrolled to.
    step = maintenance.MINUTE_STEP
    hour_on = local_now + timedelta(hours=1, minutes=(-local_now.minute) % step)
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
            "problem_at": problem_at,
            "warning_hours": maintenance.warning_hours(),
            "message_most": maintenance.MESSAGE_MOST,
            "time_zone": timezone.get_current_timezone_name(),
            "months": maintenance.calendar(now, set(form.get("days") or []), but=found),
            "starts": _clock(form, "starts", STARTS_AT),
            "ends": _clock(form, "ends", ENDS_AT),
            "until": _clock({}, "until", (hour_on.hour, hour_on.minute)),
            "start_in": maintenance.START_IN,
            "start_for": [
                {
                    "minutes": one,
                    "words": maintenance.left_words(timedelta(minutes=one)),
                }
                for one in maintenance.START_FOR
            ],
            "add_time": [
                {
                    "minutes": one,
                    "words": maintenance.left_words(timedelta(minutes=one)),
                }
                for one in maintenance.ADD_TIME
            ],
            "lengths": [
                {
                    "minutes": one,
                    "words": maintenance.left_words(timedelta(minutes=one)),
                }
                for one in (30, 60, 120, 180, 240, 480)
            ],
            "people": people,
            **{f"jobs_{name}": count for name, count in running.items()},
            # What the page's script needs to say what will happen, and to
            # say a clash before the button is pressed. The server decides
            # all of it again when the form arrives.
            "page_data": {
                "now": f"{local_now:%Y-%m-%dT%H:%M}",
                "taken": maintenance.standing_spans(now, but=found),
                "warning_hours": maintenance.warning_hours(),
                "people": people,
                "running": running["running"],
                "queued": running["queued"],
                "longest": int(maintenance.LONGEST.total_seconds() // 60),
            },
        },
    )


def _act(request: HttpRequest) -> HttpResponse:
    """One of the page's buttons."""
    here = reverse("panel-maintenance")
    sent = request.POST
    action = sent.get("action", "")
    found = None
    wanted = sent.get("window", "")
    if wanted.isdigit():
        found = MaintenanceWindow.objects.filter(pk=int(wanted)).first()

    try:
        if action == "start-now":
            until = None
            if sent.get("for") == "until":
                until = maintenance.time_from(
                    sent.get("until_hour", ""), sent.get("until_minute", "")
                )
            window = maintenance.start_now(
                request.user,
                _whole(sent.get("in", "0")),
                None if until else _whole(sent.get("for")),
                until,
                sent.get("message", ""),
                request=request,
            )
            if window.is_open():
                said = (
                    "Maintenance has started. It closes by itself at "
                    f"{maintenance.clock(window.ends)}."
                )
            else:
                said = (
                    f"Maintenance starts at {maintenance.clock(window.starts)} and "
                    f"closes at {maintenance.clock(window.ends)}. Everyone signed in "
                    "sees the minutes counting down."
                )
            messages.info(request, said)
        elif action == "schedule":
            spans = _spans(request)
            made = maintenance.schedule_many(
                request.user, spans, sent.get("message", ""), request=request
            )
            if len(made) == 1:
                said = f"Scheduled: {maintenance.span_words(*spans[0])}."
            else:
                said = (
                    f"Scheduled {len(made)} windows: "
                    f"{_and([maintenance.short_day(starts) for starts, _ in spans])}, "
                    f"each {maintenance.clock(spans[0][0])} to "
                    f"{maintenance.clock(spans[0][1])}."
                )
            messages.info(request, f"{said} {_the_warning(made[0])}")
        elif action == "change" and found is not None:
            spans = _spans(request)
            if len(spans) != 1:
                raise maintenance.Refused(
                    "A window that is changed stays one window: press one day."
                )
            maintenance.change(
                found,
                request.user,
                spans[0][0],
                spans[0][1],
                sent.get("message", ""),
                request=request,
            )
            messages.info(
                request,
                f"Changed: {maintenance.span_words(found.starts, found.ends)}.",
            )
        elif action == "add-time" and found is not None:
            maintenance.add_time(
                found, request.user, _whole(sent.get("minutes")), request=request
            )
            messages.info(
                request, f"The window now ends at {maintenance.clock(found.ends)}."
            )
        elif action == "end-time" and found is not None:
            maintenance.end_at(
                found,
                request.user,
                maintenance.time_from(
                    sent.get("ends_hour", ""), sent.get("ends_minute", "")
                ),
                request=request,
            )
            messages.info(
                request, f"The window now ends at {maintenance.clock(found.ends)}."
            )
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
        request.session["maintenance_problem_at"] = (
            "now"
            if action == "start-now"
            else ("open" if action in ("add-time", "end-time", "end") else "plan")
        )
        if action in ("schedule", "change"):
            request.session["maintenance_form"] = {
                "days": sent.getlist("days"),
                "starts_hour": sent.get("starts_hour", ""),
                "starts_minute": sent.get("starts_minute", ""),
                "ends_hour": sent.get("ends_hour", ""),
                "ends_minute": sent.get("ends_minute", ""),
                "message": sent.get("message", ""),
            }
            if action == "change" and found is not None:
                return redirect(f"{here}?change={found.pk}")
    return redirect(here)


def _spans(request: HttpRequest):
    """The days pressed and the two clocks, as one span for each day."""
    sent = request.POST
    return maintenance.spans_for(
        sent.getlist("days"),
        maintenance.time_from(
            sent.get("starts_hour", ""), sent.get("starts_minute", "")
        ),
        maintenance.time_from(sent.get("ends_hour", ""), sent.get("ends_minute", "")),
    )


def _and(words: list[str]) -> str:
    if len(words) < 2:
        return "".join(words)
    return f"{', '.join(words[:-1])} and {words[-1]}"


def _the_warning(window: MaintenanceWindow) -> str:
    """When people begin to be warned, said to the Admin so nothing is assumed."""
    begins = window.starts - timedelta(hours=maintenance.warning_hours())
    if begins <= timezone.now():
        return "People are being warned on every page from now."
    return (
        f"The warning starts on {maintenance.day_words(begins)} "
        f"at {maintenance.clock(begins)}."
    )

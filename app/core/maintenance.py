"""Maintenance windows (Phase 13 chapter 6).

An Admin schedules a span of time in which the app may be upgraded or tested.
While it is open only Admins use the app; everyone else is shown the
Maintenance page at every address. Three things are decided here on purpose:

Nobody is signed out. A Workspace is discarded when its Login session ends,
so a window that ended sessions would delete people's work to keep them out.
A person is held at the page with their session as it was, and the idle
clock of a held person stands still for the length of the window.

Nothing in the Queue is paused. A Job running or queued carries on, as the
fixed rule says; the Admin's page shows what is still running, because the
upgrade command waits for it.

The window opens and closes by the clock. Nothing has to be pressed, so a
forgotten window cannot keep the office out past the end it was told.
"""

from __future__ import annotations

import datetime as dt
import logging
from datetime import timedelta

from django.conf import settings
from django.db import models
from django.utils import timezone

from core import audit, settings_store

log = logging.getLogger("transcribe.maintenance")

MESSAGE_MOST = 200
LONGEST = timedelta(hours=24)
# A start a few minutes gone is taken as "now": the Admin typed the minute
# they were in and then pressed the button.
PAST_GRACE = timedelta(minutes=5)
# The warning's last stretch, when Hide is gone and the time left is said.
LAST_STRETCH = timedelta(hours=1)
# How near its end an open window says so to the Admins in the warning colour.
CLOSING_SOON = timedelta(minutes=10)
PAST_SHOWN = 10

# The Admin's page as redrawn (Phase 13 chapter 7). Start maintenance now:
# how many minutes ahead it may begin, and the lengths it offers. Add time on
# an open window. The step of the minutes the clocks scroll through, the
# months the calendar reaches, and the most days one press may schedule.
START_IN = (0, 5, 15)
START_FOR = (30, 60, 120, 240)
ADD_TIME = (15, 30, 60)
MINUTE_STEP = 5
MONTHS_AHEAD = 12
DAYS_MOST = 100

REASON = "maintenance"

SCHEDULED = "Maintenance window scheduled"
CHANGED = "Maintenance window changed"
CANCELLED = "Maintenance window cancelled"
ENDED_EARLY = "Maintenance window ended early"


class MaintenanceWindow(models.Model):
    """One window. Its times are kept as moments; the pages say them in the
    office's time."""

    starts = models.DateTimeField()
    ends = models.DateTimeField(db_index=True)
    message = models.CharField(max_length=MESSAGE_MOST, blank=True, default="")

    # Who did what, with the name as it was, so a leaver's window stays named.
    scheduled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    scheduled_by_name = models.CharField(max_length=150, blank=True, default="")
    scheduled_at = models.DateTimeField(default=timezone.now)

    cancelled_at = models.DateTimeField(null=True, blank=True)
    cancelled_by_name = models.CharField(max_length=150, blank=True, default="")

    # End now: the window closed before its end. The end it was given stays,
    # so the Past list can say both.
    closed_at = models.DateTimeField(null=True, blank=True)
    closed_by_name = models.CharField(max_length=150, blank=True, default="")

    class Meta:
        ordering = ["starts"]

    def __str__(self) -> str:
        return span_words(self.starts, self.ends)

    def save(self, *args, **kwargs) -> None:
        super().save(*args, **kwargs)
        # The answer kept for this request is no longer the answer.
        settings_store.forget(f"memo:{MEMO}")

    @property
    def closes(self) -> dt.datetime:
        """When it stops holding people: its end, or the moment of End now."""
        return self.closed_at or self.ends

    def is_open(self, now: dt.datetime | None = None) -> bool:
        now = now or timezone.now()
        return self.cancelled_at is None and self.starts <= now < self.closes

    def is_coming(self, now: dt.datetime | None = None) -> bool:
        now = now or timezone.now()
        return (
            self.cancelled_at is None and self.closed_at is None and now < self.starts
        )


class Refused(Exception):
    """A window that will not be scheduled or changed, with the words why."""


# Which window ------------------------------------------------------------------


def _standing():
    """Windows that were not cancelled."""
    return MaintenanceWindow.objects.filter(cancelled_at__isnull=True)


MEMO = "maintenance"


def _nearest(now: dt.datetime | None = None) -> MaintenanceWindow | None:
    """The one window that matters at a moment: the one that is open, else
    the next to open. Windows never overlap, so it is the first by its start
    among those not yet over.

    Every request asks whether a window is open, and a page asks again for
    its line, so the answer is read once per request and kept for it (the
    settings' own per-request memo). A window that is saved drops the kept
    answer. A moment given by the caller is always asked afresh.
    """

    def ask(at: dt.datetime | None = None) -> MaintenanceWindow | None:
        return (
            _standing()
            .filter(closed_at__isnull=True, ends__gt=at or timezone.now())
            .order_by("starts")
            .first()
        )

    if now is not None:
        return ask(now)
    return settings_store.memo(MEMO, ask)


def open_now(now: dt.datetime | None = None) -> MaintenanceWindow | None:
    """The window that is open at this moment, if one is."""
    window = _nearest(now)
    now = now or timezone.now()
    if window is None or window.starts > now:
        return None
    return window


def coming(now: dt.datetime | None = None) -> list[MaintenanceWindow]:
    """The windows still to open, soonest first."""
    now = now or timezone.now()
    return list(
        _standing().filter(closed_at__isnull=True, starts__gt=now).order_by("starts")
    )


def past(now: dt.datetime | None = None) -> list[MaintenanceWindow]:
    """The last few windows that are over or were cancelled, newest first."""
    now = now or timezone.now()
    over = MaintenanceWindow.objects.filter(
        models.Q(cancelled_at__isnull=False)
        | models.Q(closed_at__isnull=False)
        | models.Q(ends__lte=now)
    ).order_by("-starts")
    return list(over[:PAST_SHOWN])


def warning_hours() -> int:
    return int(settings_store.get("maintenance_warning_hours"))


def to_warn_of(now: dt.datetime | None = None) -> MaintenanceWindow | None:
    """The next window, once it is near enough to warn people of."""
    soonest = _nearest(now)
    now = now or timezone.now()
    if soonest is None or soonest.starts <= now:
        return None
    if soonest.starts - now > timedelta(hours=warning_hours()):
        return None
    return soonest


def holds(user, now: dt.datetime | None = None) -> MaintenanceWindow | None:
    """The open window, when it holds this person: anyone who is not an Admin."""
    if getattr(user, "is_authenticated", False) and user.is_admin:
        return None
    return open_now(now)


def held_between(since: dt.datetime, until: dt.datetime) -> timedelta:
    """How much of a span fell inside Maintenance windows.

    This is what makes the idle clock stand still: a held person could not
    have come back to the app in that time, so it is not counted as idleness.
    Worked out when it is asked, never stored, because the worker that would
    have to keep a tally is itself stopped during an upgrade.
    """
    if until <= since:
        return timedelta()
    total = timedelta()
    for window in _standing().filter(starts__lt=until, ends__gt=since):
        first = max(window.starts, since)
        last = min(window.closes, until)
        if last > first:
            total += last - first
    return total


# The words ---------------------------------------------------------------------


def _local(moment: dt.datetime) -> dt.datetime:
    return timezone.localtime(moment)


def clock(moment: dt.datetime) -> str:
    return f"{_local(moment):%H:%M}"


def day_words(moment: dt.datetime) -> str:
    """Saturday 5 December."""
    local = _local(moment)
    return f"{local:%A} {local.day} {local:%B}"


def short_day(moment: dt.datetime) -> str:
    """Sat 5 Dec."""
    local = _local(moment)
    return f"{local:%a} {local.day} {local:%b}"


def span_words(starts: dt.datetime, ends: dt.datetime) -> str:
    """Saturday 5 December, 18:00 to 21:00; both days named when it crosses
    midnight."""
    if _local(starts).date() == _local(ends).date():
        return f"{day_words(starts)}, {clock(starts)} to {clock(ends)}"
    return f"{day_words(starts)} {clock(starts)} to {day_words(ends)} {clock(ends)}"


def short_span(starts: dt.datetime, ends: dt.datetime) -> str:
    if _local(starts).date() == _local(ends).date():
        return f"{short_day(starts)}, {clock(starts)} to {clock(ends)}"
    return f"{short_day(starts)} {clock(starts)} to {short_day(ends)} {clock(ends)}"


def back_words(closes: dt.datetime, now: dt.datetime | None = None) -> str:
    """When the site is back, said from today: 21:00 today, 02:00 tomorrow,
    or the hour on a named day."""
    now = now or timezone.now()
    days = (_local(closes).date() - _local(now).date()).days
    if days <= 0:
        return f"{clock(closes)} today"
    if days == 1:
        return f"{clock(closes)} tomorrow"
    return f"{clock(closes)} on {day_words(closes)}"


def left_words(left: timedelta) -> str:
    """A length of time in whole minutes, rounded up: 2 hours 14 minutes."""
    seconds = max(left.total_seconds(), 0)
    minutes = int(-(-seconds // 60))
    if minutes < 1:
        return "less than a minute"
    hours, minutes = divmod(minutes, 60)
    parts = []
    if hours:
        parts.append(f"{hours} hour{'' if hours == 1 else 's'}")
    if minutes:
        parts.append(f"{minutes} minute{'' if minutes == 1 else 's'}")
    return " ".join(parts)


def state_for(user, now: dt.datetime | None = None) -> dict:
    """What a page or its script is told about the window open now."""
    window = open_now(now)
    now = now or timezone.now()
    if window is None:
        return {"open": False, "held": False}
    return {
        "open": True,
        "held": not (getattr(user, "is_authenticated", False) and user.is_admin),
        "back": back_words(window.ends, now),
        "day": day_words(window.ends),
        "until": clock(window.ends),
        "message": window.message,
    }


def line_for(user, now: dt.datetime | None = None) -> dict | None:
    """The one line across a signed-in person's pages, or None.

    For an Admin while a window is open: that it is open and until when,
    in the warning colour once it is about to close. For everyone before a
    window: the Maintenance warning, with Hide until its last hour.
    """
    window = open_now(now)
    coming = None if window is not None else to_warn_of(now)
    now = now or timezone.now()
    if window is not None:
        if not user.is_admin:
            return None
        left = window.ends - now
        soon = left <= CLOSING_SOON
        return {
            "kind": "open",
            "soon": soon,
            "strong": (
                f"A Maintenance window closes at {clock(window.ends)}, "
                f"in {left_words(left)}."
                if soon
                else f"A Maintenance window is open until {clock(window.ends)}."
            ),
            "rest": (
                "Everyone else comes back then; move the end if you need longer."
                if soon
                else "Only Admins can use the site."
            ),
            "hide": False,
            "admin": True,
            "key": "",
            "starts": "",
            "last": "",
        }
    window = coming
    if window is None:
        return None
    left = window.starts - now
    last = left <= LAST_STRETCH
    if last:
        strong = f"Maintenance starts at {clock(window.starts)}, in {left_words(left)},"
        rest = (
            f"and runs until {back_words(window.ends, now).removesuffix(' today')}. "
            "Finish uploading now; you will not be signed out and your work is kept."
        )
    else:
        strong = f"Maintenance on {span_words(window.starts, window.ends)}."
        rest = (
            "The site is closed for that time. Work already in the Queue "
            "carries on; finish uploading before it starts."
        )
    return {
        "kind": "warning",
        "soon": False,
        "strong": strong,
        "rest": rest,
        "hide": not last,
        "admin": user.is_admin,
        # What a hidden line is remembered by: a window that is moved is a
        # new thing to be told about.
        "key": f"{window.pk}:{int(window.starts.timestamp())}",
        "starts": window.starts.isoformat(),
        "last": (window.starts - LAST_STRETCH).isoformat(),
    }


def sign_in_line(now: dt.datetime | None = None) -> str:
    """The Maintenance warning as the sign-in page says it, or nothing."""
    window = to_warn_of(now)
    if window is None:
        return ""
    return (
        f"Maintenance on {span_words(window.starts, window.ends)}. "
        "The site is closed for that time."
    )


# Scheduling --------------------------------------------------------------------


def moment_from(day: str, time: str) -> dt.datetime:
    """A day and a time as the form sends them, read in the office's time."""
    try:
        naive = dt.datetime.strptime(f"{day.strip()} {time.strip()}", "%Y-%m-%d %H:%M")
    except ValueError:
        raise Refused("Give a day and a time for both the start and the end.") from None
    return timezone.make_aware(naive)


def _check(
    starts: dt.datetime,
    ends: dt.datetime,
    message: str,
    *,
    changing: MaintenanceWindow | None = None,
    now: dt.datetime,
) -> None:
    """The guards, each with the sentence the form shows."""
    if ends <= starts:
        raise Refused("The end must be after the start.")
    already_open = changing is not None and changing.is_open(now)
    if not already_open and starts < now - PAST_GRACE:
        raise Refused(
            "The start is in the past. Give a time from now on; a start within "
            "the last five minutes opens the window at once."
        )
    if ends <= now:
        raise Refused("The end is in the past.")
    if ends - starts > LONGEST:
        raise Refused(
            "A Maintenance window runs for 24 hours at most. For longer, "
            "schedule a second one after it."
        )
    if len(message) > MESSAGE_MOST:
        raise Refused(
            f"The message is {len(message)} characters; the most is {MESSAGE_MOST}."
        )
    others = _standing().filter(closed_at__isnull=True, ends__gt=now)
    if changing is not None:
        others = others.exclude(pk=changing.pk)
    for other in others:
        if starts < other.ends and other.starts < ends:
            raise Refused(
                "That overlaps the window already scheduled for "
                f"{short_span(other.starts, other.ends)}. Change that one, or "
                "choose times clear of it."
            )


def _tidy(message: str) -> str:
    return " ".join((message or "").split())


def schedule(
    by,
    starts: dt.datetime,
    ends: dt.datetime,
    message: str = "",
    request=None,
    now: dt.datetime | None = None,
    **detail,
) -> MaintenanceWindow:
    now = now or timezone.now()
    message = _tidy(message)
    _check(starts, ends, message, now=now)
    window = MaintenanceWindow.objects.create(
        starts=starts,
        ends=ends,
        message=message,
        scheduled_by=by,
        scheduled_by_name=by.username,
        scheduled_at=now,
    )
    audit.write(
        audit.Category.ADMIN,
        SCHEDULED,
        actor=by,
        request=request,
        object_type="maintenance window",
        object_id=window.pk,
        object_label=short_span(starts, ends),
        starts=starts.isoformat(),
        ends=ends.isoformat(),
        message=message,
        **detail,
    )
    log.info("%s scheduled a Maintenance window: %s", by.username, window)
    return window


# The calendar and the clocks (Phase 13 chapter 7) -------------------------------


def time_from(hour: str, minute: str) -> dt.time:
    """An hour and a minute as the page's two columns send them."""
    try:
        return dt.time(int(str(hour).strip()), int(str(minute).strip()))
    except (TypeError, ValueError):
        raise Refused(
            "Give an hour and a minute for both the start and the end."
        ) from None


def _on(day: dt.date, at: dt.time) -> dt.datetime:
    return timezone.make_aware(dt.datetime.combine(day, at))


def next_at(after: dt.datetime, at: dt.time) -> dt.datetime:
    """The first time the office's clock reads `at` after a moment: later the
    same day, or the next day."""
    day = _local(after).date()
    first = _on(day, at)
    return first if first > after else _on(day + timedelta(days=1), at)


def spans_for(
    days: list[str], starts_at: dt.time, ends_at: dt.time
) -> list[tuple[dt.datetime, dt.datetime]]:
    """One span for each day pressed in the calendar, at the same hours. An
    end that is not after the start on the clock is the next day's."""
    if starts_at == ends_at:
        raise Refused(
            "The end is the same as the start. Scroll the end to a later time."
        )
    seen = set()
    for word in days:
        try:
            seen.add(dt.date.fromisoformat(str(word).strip()))
        except ValueError:
            raise Refused("Press the day in the calendar.") from None
    if not seen:
        raise Refused("Press at least one day in the calendar.")
    if len(seen) > DAYS_MOST:
        raise Refused(
            f"That is {len(seen)} days; the most at one press is {DAYS_MOST}. "
            "Schedule them in two goes."
        )
    spans = []
    for day in sorted(seen):
        starts = _on(day, starts_at)
        ends = _on(day if ends_at > starts_at else day + timedelta(days=1), ends_at)
        spans.append((starts, ends))
    return spans


def schedule_many(
    by,
    spans: list[tuple[dt.datetime, dt.datetime]],
    message: str = "",
    request=None,
    now: dt.datetime | None = None,
) -> list[MaintenanceWindow]:
    """A window for each span, all of them or none: a day the guards refuse
    stops the lot, and the refusal names the day."""
    from django.db import transaction

    now = now or timezone.now()
    made = []
    with transaction.atomic():
        for starts, ends in spans:
            try:
                made.append(
                    schedule(by, starts, ends, message, request=request, now=now)
                )
            except Refused as refusal:
                if len(spans) == 1:
                    raise
                raise Refused(
                    f"{short_day(starts)}: {refusal} Nothing was scheduled."
                ) from None
    return made


def start_now(
    by,
    in_minutes: int = 0,
    minutes: int | None = None,
    until: dt.time | None = None,
    message: str = "",
    request=None,
    now: dt.datetime | None = None,
) -> MaintenanceWindow:
    """Start maintenance now, or a few minutes from now so that people see
    the countdown first. It is an ordinary window whose start is this minute:
    it has an end, as every window has, so it closes by itself."""
    now = now or timezone.now()
    if in_minutes not in START_IN:
        raise Refused("Choose Now, In 5 minutes or In 15 minutes.")
    if open_now(now) is not None:
        raise Refused(
            "A Maintenance window is already open. Add time to it, or end it."
        )
    starts = now.replace(second=0, microsecond=0) + timedelta(minutes=in_minutes)
    if until is not None:
        ends = next_at(starts, until)
    elif minutes in START_FOR:
        ends = starts + timedelta(minutes=minutes)
    else:
        raise Refused("Choose how long it runs.")
    return schedule(
        by,
        starts,
        ends,
        message,
        request=request,
        now=now,
        how="started at once" if not in_minutes else f"started in {in_minutes} minutes",
    )


def add_time(
    window: MaintenanceWindow,
    by,
    minutes: int,
    request=None,
    now: dt.datetime | None = None,
) -> MaintenanceWindow:
    """Move an open window's end later by one press."""
    now = now or timezone.now()
    if minutes not in ADD_TIME:
        raise Refused("Choose 15 minutes, 30 minutes or 1 hour.")
    if not window.is_open(now):
        raise Refused("That window is not open.")
    return change(
        window,
        by,
        window.starts,
        window.ends + timedelta(minutes=minutes),
        window.message,
        request=request,
        now=now,
    )


def end_at(
    window: MaintenanceWindow,
    by,
    at: dt.time,
    request=None,
    now: dt.datetime | None = None,
) -> MaintenanceWindow:
    """Give an open window a new end by the clock: the next time it reads so."""
    now = now or timezone.now()
    if not window.is_open(now):
        raise Refused("That window is not open.")
    return change(
        window,
        by,
        window.starts,
        next_at(now, at),
        window.message,
        request=request,
        now=now,
    )


def minute_choices(*also: int) -> list[int]:
    """The minutes a clock scrolls through, with any odd minute a window
    already has, so that changing it does not move it."""
    return sorted({*range(0, 60, MINUTE_STEP), *(m for m in also if 0 <= m < 60)})


def calendar(
    now: dt.datetime | None = None,
    picked: set[str] | None = None,
    but: MaintenanceWindow | None = None,
) -> list[dict]:
    """The months the page draws, each day with what the page needs: whether
    it is over, whether it is today, whether it is pressed, and the window
    already standing on it."""
    import calendar as months

    now = now or timezone.now()
    today = _local(now).date()
    picked = picked or set()
    standing: dict[dt.date, str] = {}
    for window in _standing().filter(closed_at__isnull=True, ends__gt=now):
        if but is not None and window.pk == but.pk:
            continue
        day = _local(window.starts).date()
        words = f"{clock(window.starts)} to {clock(window.ends)}"
        standing[day] = f"{standing[day]}, {words}" if day in standing else words
    out = []
    year, month = today.year, today.month
    for _ in range(MONTHS_AHEAD):
        first = dt.date(year, month, 1)
        days = []
        for n in range(1, months.monthrange(year, month)[1] + 1):
            day = dt.date(year, month, n)
            key = day.isoformat()
            days.append(
                {
                    "key": key,
                    "n": n,
                    "gone": day < today,
                    "today": day == today,
                    "on": key in picked and day >= today,
                    "has": standing.get(day, ""),
                    "words": f"{day:%A} {n} {day:%B}",
                }
            )
        out.append(
            {
                "name": f"{first:%B} {year}",
                # The week begins on Sunday; Monday is weekday 0 to Python.
                "blanks": range((first.weekday() + 1) % 7),
                "days": days,
            }
        )
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)
    return out


def standing_spans(
    now: dt.datetime | None = None, but: MaintenanceWindow | None = None
) -> list[dict]:
    """The windows open or coming, as the page's script needs them to say a
    clash before the button is pressed: the office's own clock readings, with
    no time zone, so the browser's zone cannot move them."""
    now = now or timezone.now()
    out = []
    for window in _standing().filter(closed_at__isnull=True, ends__gt=now):
        if but is not None and window.pk == but.pk:
            continue
        out.append(
            {
                "starts": f"{_local(window.starts):%Y-%m-%dT%H:%M}",
                "ends": f"{_local(window.ends):%Y-%m-%dT%H:%M}",
                "words": short_span(window.starts, window.ends),
            }
        )
    return out


def change(
    window: MaintenanceWindow,
    by,
    starts: dt.datetime,
    ends: dt.datetime,
    message: str = "",
    request=None,
    now: dt.datetime | None = None,
) -> MaintenanceWindow:
    """Move a window or reword it. One that is open keeps its start."""
    now = now or timezone.now()
    if window.cancelled_at is not None or window.closes <= now:
        raise Refused("That window is over, so there is nothing to change.")
    if window.is_open(now):
        starts = window.starts
    message = _tidy(message)
    _check(starts, ends, message, changing=window, now=now)
    was = {
        "starts": window.starts.isoformat(),
        "ends": window.ends.isoformat(),
        "message": window.message,
    }
    was_words = short_span(window.starts, window.ends)
    window.starts, window.ends, window.message = starts, ends, message
    window.save(update_fields=["starts", "ends", "message"])
    audit.write(
        audit.Category.ADMIN,
        CHANGED,
        actor=by,
        request=request,
        object_type="maintenance window",
        object_id=window.pk,
        object_label=short_span(starts, ends),
        was=was_words,
        now=short_span(starts, ends),
        was_message=was["message"],
        message=message,
        was_starts=was["starts"],
        was_ends=was["ends"],
        starts=starts.isoformat(),
        ends=ends.isoformat(),
    )
    log.info("%s changed a Maintenance window to %s", by.username, window)
    return window


def cancel(window: MaintenanceWindow, by, request=None, now=None) -> None:
    """Withdraw a window that has not opened."""
    now = now or timezone.now()
    if not window.is_coming(now):
        raise Refused(
            "Only a window that has not opened can be cancelled. One that is "
            "open is ended with End now."
        )
    window.cancelled_at = now
    window.cancelled_by_name = by.username
    window.save(update_fields=["cancelled_at", "cancelled_by_name"])
    audit.write(
        audit.Category.ADMIN,
        CANCELLED,
        actor=by,
        request=request,
        object_type="maintenance window",
        object_id=window.pk,
        object_label=short_span(window.starts, window.ends),
    )
    log.info("%s cancelled a Maintenance window: %s", by.username, window)


def end_now(window: MaintenanceWindow, by, request=None, now=None) -> None:
    """Close an open window before its end; everyone comes back at once."""
    now = now or timezone.now()
    if not window.is_open(now):
        raise Refused("That window is not open.")
    window.closed_at = now
    window.closed_by_name = by.username
    window.save(update_fields=["closed_at", "closed_by_name"])
    audit.write(
        audit.Category.ADMIN,
        ENDED_EARLY,
        actor=by,
        request=request,
        object_type="maintenance window",
        object_id=window.pk,
        object_label=short_span(window.starts, window.ends),
        was_to_end=window.ends.isoformat(),
    )
    log.info("%s ended a Maintenance window early: %s", by.username, window)


# What the Admin's page counts --------------------------------------------------


def people_held() -> int:
    """People with a Login session who are not Admins: they see the page."""
    from core.models import LoginSession

    open_sessions = LoginSession.objects.filter(ended__isnull=True).select_related(
        "user"
    )
    return len({one.user_id for one in open_sessions if not one.user.is_admin})


def turned_away(window: MaintenanceWindow) -> int:
    """Sign-ins this window has turned away, counted from the audit log."""
    return audit.Row.objects.filter(
        category=audit.Category.SIGN_IN,
        reason_class=REASON,
        at__gte=window.starts,
        at__lte=window.closes,
    ).count()


def still_running() -> dict:
    """The work an upgrade waits for: the Jobs running and queued."""
    from core.jobs import Job, JobState

    return {
        "running": Job.objects.filter(state=JobState.RUNNING).count(),
        "queued": Job.objects.filter(state=JobState.QUEUED).count(),
    }

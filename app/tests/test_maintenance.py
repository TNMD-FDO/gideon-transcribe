"""v1.251.0 and v1.252.0: Maintenance windows (Phase 13 chapters 6 and 7).

The rules checked here: a window opens and closes by the clock; its guards
refuse an end before its start, a start in the past, a span over a day and an
overlap, each in plain words; scheduling, changing, cancelling and ending
early each write one audit row. While a window is open anyone who is not an
Admin is shown the Maintenance page at every address, with the status 503,
and is neither signed out nor has their idle clock moved; an Admin passes; a
script is answered plainly; the health check, the sidecar's hook and sign-in
still answer. A sign-in that is right and is not an Admin's is turned away
with no session, no new account and one audit row. The idle clock of a held
person stands still for the window. The Maintenance warning shows from the
set hours before, with Hide until the last hour. The Admin panel's page is
the Admins' alone and opening it writes no audit row. The Stand-in page is
one fixed file that Caddy serves only when the app does not answer.

v1.252.0 redrew the Admin's page: Start maintenance now opens a window at
once, or in five or fifteen minutes, and it always has an end; any number of
days pressed in the calendar make a window each at the same hours, all of
them or none; an end before the start on the clock is the next morning; Add
time moves an open window's end by one press.
"""

from __future__ import annotations

import datetime as dt
import json
import re
from datetime import timedelta
from pathlib import Path

import pytest
from core import audit, directory, lifecycle, maintenance, settings_store
from core.audit import Row
from core.maintenance import MaintenanceWindow
from core.models import LoginSession, User
from core.recordings import Batch, MediaState, Recording
from django.conf import settings as django_settings
from django.urls import reverse
from django.utils import timezone
from tests.helpers import signed_in

PASSWORD = "a-long-enough-password"
ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def admin(db):
    return User.objects.create_local_admin("asker", PASSWORD)


@pytest.fixture
def person(db):
    return User.objects.create(username="ana", display_name="Ana Alvarez")


def window(starts_in=-1.0, lasts=3.0, message="Upgrading and testing.", **more):
    """A window by hours from now: open by default, an hour in."""
    now = timezone.now()
    starts = now + timedelta(hours=starts_in)
    return MaintenanceWindow.objects.create(
        starts=starts, ends=starts + timedelta(hours=lasts), message=message, **more
    )


def rows(event):
    return Row.objects.filter(event=event)


def directory_says(monkeypatch, username="ana", in_admin_group=False):
    def fake_sign_in(typed, password):
        return {
            "ok": True,
            "username": username,
            "directory_address": f"{username}@corp.example",
            "display_name": username.title(),
            "email": f"{username}@example.org",
            "in_admin_group": in_admin_group,
        }

    monkeypatch.setattr(directory, "sign_in", fake_sign_in)
    monkeypatch.setattr(directory, "is_on", lambda: True)


# The window and its guards ------------------------------------------------------


def test_a_window_opens_and_closes_by_the_clock(admin):
    now = timezone.now()
    made = maintenance.schedule(
        admin, now + timedelta(hours=2), now + timedelta(hours=5), "  Upgrading.  "
    )
    assert made.message == "Upgrading."
    assert maintenance.open_now(now) is None
    assert maintenance.coming(now) == [made]
    assert maintenance.open_now(now + timedelta(hours=3)) == made
    assert maintenance.open_now(now + timedelta(hours=5)) is None
    assert maintenance.past(now + timedelta(hours=6)) == [made]
    row = rows(maintenance.SCHEDULED).get()
    assert row.category == audit.Category.ADMIN
    assert row.actor_username == "asker"
    assert row.object_id == str(made.pk)
    assert row.details["message"] == "Upgrading."


@pytest.mark.parametrize(
    ("starts_in", "lasts", "words"),
    [
        (2, -1, "The end must be after the start."),
        (-3, 5, "The start is in the past."),
        (2, 25, "24 hours at most"),
    ],
)
def test_the_guards_refuse_in_plain_words(admin, starts_in, lasts, words):
    now = timezone.now()
    starts = now + timedelta(hours=starts_in)
    with pytest.raises(maintenance.Refused, match=re.escape(words)):
        maintenance.schedule(admin, starts, starts + timedelta(hours=lasts))
    assert not MaintenanceWindow.objects.exists()
    assert not rows(maintenance.SCHEDULED).exists()


def test_a_start_just_gone_opens_the_window_at_once(admin):
    now = timezone.now()
    made = maintenance.schedule(
        admin, now - timedelta(minutes=3), now + timedelta(hours=1)
    )
    assert maintenance.open_now() == made


def test_windows_never_overlap_and_a_long_message_is_refused(admin):
    now = timezone.now()
    maintenance.schedule(admin, now + timedelta(hours=2), now + timedelta(hours=4))
    with pytest.raises(maintenance.Refused, match="overlaps"):
        maintenance.schedule(admin, now + timedelta(hours=3), now + timedelta(hours=6))
    # One that begins as the other ends is clear of it.
    maintenance.schedule(admin, now + timedelta(hours=4), now + timedelta(hours=6))
    with pytest.raises(maintenance.Refused, match="201 characters"):
        maintenance.schedule(
            admin, now + timedelta(hours=8), now + timedelta(hours=9), "x" * 201
        )
    assert MaintenanceWindow.objects.count() == 2


def test_a_cancelled_window_leaves_its_hours_free(admin):
    now = timezone.now()
    first = maintenance.schedule(
        admin, now + timedelta(hours=2), now + timedelta(hours=4)
    )
    maintenance.cancel(first, admin)
    assert maintenance.coming() == []
    assert rows(maintenance.CANCELLED).count() == 1
    maintenance.schedule(admin, now + timedelta(hours=3), now + timedelta(hours=5))
    with pytest.raises(maintenance.Refused, match="has not opened"):
        maintenance.cancel(first, admin)


def test_a_change_moves_a_window_and_says_what_it_was(admin):
    now = timezone.now()
    made = maintenance.schedule(
        admin, now + timedelta(hours=2), now + timedelta(hours=4), "First words."
    )
    maintenance.change(
        made, admin, now + timedelta(hours=6), now + timedelta(hours=7), "New words."
    )
    made.refresh_from_db()
    assert made.starts == now + timedelta(hours=6)
    assert made.message == "New words."
    row = rows(maintenance.CHANGED).get()
    assert row.details["was_message"] == "First words."
    assert row.details["message"] == "New words."
    assert row.details["was"] != row.details["now"]


def test_an_open_window_keeps_its_start_and_can_be_ended_early(admin):
    made = window()
    began = made.starts
    later = timezone.now() + timedelta(hours=4)
    maintenance.change(made, admin, timezone.now() + timedelta(hours=1), later)
    made.refresh_from_db()
    assert made.starts == began and made.ends == later
    with pytest.raises(maintenance.Refused, match="The end is in the past"):
        maintenance.change(made, admin, began, timezone.now() - timedelta(minutes=1))
    with pytest.raises(maintenance.Refused, match="End now"):
        maintenance.cancel(made, admin)

    maintenance.end_now(made, admin)
    made.refresh_from_db()
    assert made.closed_at is not None and made.closed_by_name == "asker"
    assert made.ends == later, "the end it was given stays, for the Past list"
    assert maintenance.open_now() is None
    assert rows(maintenance.ENDED_EARLY).count() == 1
    with pytest.raises(maintenance.Refused, match="not open"):
        maintenance.end_now(made, admin)


def test_the_words_for_a_span_and_for_the_time_left(db):
    start = timezone.make_aware(timezone.datetime(2026, 12, 5, 18, 0))
    end = start + timedelta(hours=3)
    assert maintenance.span_words(start, end) == "Saturday 5 December, 18:00 to 21:00"
    assert maintenance.short_span(start, end) == "Sat 5 Dec, 18:00 to 21:00"
    over_night = start + timedelta(hours=8)
    assert maintenance.span_words(start, over_night) == (
        "Saturday 5 December 18:00 to Sunday 6 December 02:00"
    )
    assert maintenance.back_words(end, start) == "21:00 today"
    assert maintenance.back_words(over_night, start) == "02:00 tomorrow"
    assert maintenance.back_words(end, start - timedelta(days=3)) == (
        "21:00 on Saturday 5 December"
    )
    assert maintenance.left_words(timedelta(hours=2, minutes=13, seconds=20)) == (
        "2 hours 14 minutes"
    )
    assert maintenance.left_words(timedelta(minutes=1)) == "1 minute"
    assert maintenance.left_words(timedelta(hours=1)) == "1 hour"
    assert maintenance.left_words(timedelta(seconds=-5)) == "less than a minute"


# Who is held, and what still answers --------------------------------------------


def test_a_person_is_shown_the_page_and_is_not_signed_out(client, person):
    signed_in(client, person)
    session = LoginSession.objects.get(user=person)
    before = timezone.now() - timedelta(minutes=30)
    LoginSession.objects.filter(pk=session.pk).update(last_request=before)
    window()

    answer = client.get(reverse("home"))
    assert answer.status_code == 503
    assert int(answer["Retry-After"]) > 0
    page = answer.content.decode()
    assert "The site is under maintenance" in page
    assert "Upgrading and testing." in page
    assert "You are still signed in and your work is kept." in page
    # Drawn bare: no rail to lead back here, no idle warning, no session script.
    assert 'class="rail"' not in page
    assert "idle-warning" not in page and "session.js" not in page

    session.refresh_from_db()
    assert session.ended is None, "nobody is signed out by a window"
    assert session.last_request == before, "and their clock is not moved"
    assert not Row.objects.filter(category=audit.Category.SIGN_IN).exists()


def test_an_admin_uses_the_site_and_is_told_a_window_is_open(client, admin):
    signed_in(client, admin)
    made = window()
    answer = client.get(reverse("home"))
    assert answer.status_code == 200
    page = answer.content.decode()
    assert f"A Maintenance window is open until {maintenance.clock(made.ends)}." in page
    assert "Only Admins can use the site." in page
    assert 'class="banner maintenance calm"' in page
    assert reverse("panel-maintenance") in page


def test_an_admin_is_told_when_the_window_is_about_to_close(client, admin):
    signed_in(client, admin)
    window(starts_in=-1.0, lasts=1.1)
    page = client.get(reverse("home")).content.decode()
    assert "A Maintenance window closes at" in page
    assert "move the end if you need longer" in page
    assert 'class="banner maintenance"' in page, "the warning colour, not the calm one"


def test_a_script_is_answered_plainly(client, person):
    signed_in(client, person)
    made = window()
    answer = client.get(
        reverse("session-state"), headers={"X-Requested-With": "transcribe"}
    )
    assert answer.status_code == 503
    said = answer.json()
    assert said["maintenance"] is True and said["open"] and said["held"]
    assert said["until"] == maintenance.clock(made.ends)
    assert said["message"] == "Upgrading and testing."


def test_what_still_answers_while_a_window_is_open(client, person):
    window()
    assert client.get("/healthz").status_code == 200
    # Nobody signed in: the state says held, since only an Admin is not.
    said = client.get(reverse("maintenance-state")).json()
    assert said == {**said, "open": True, "held": True}
    # No logo uploaded: the logo's own answer, not the Maintenance page.
    assert client.get(reverse("logo")).status_code == 404
    # The sidecar's hook reaches its view.
    hook = client.post(
        "/upload-hook/",
        data=json.dumps({"Type": "post-create", "Event": {}}),
        content_type="application/json",
    )
    assert hook.status_code == 200
    # Caddy's question before a file is a bare status and no page.
    signed_in(client, person)
    media = client.get("/media-auth")
    assert media.status_code == 503 and media.content == b""


def test_the_state_tells_an_admin_they_are_not_held(client, admin):
    assert client.get(reverse("maintenance-state")).json() == {
        "open": False,
        "held": False,
    }
    window()
    signed_in(client, admin)
    said = client.get(reverse("maintenance-state")).json()
    assert said["open"] is True and said["held"] is False


def test_a_live_recording_under_way_is_let_finish(client, person):
    signed_in(client, person)
    recording = Recording.objects.create(
        batch=Batch.objects.create(user=person, is_live=True),
        user=person,
        title="An interview",
        original_filename="live.webm",
        media_state=MediaState.UPLOADING,
    )
    window()
    asked = client.get(
        reverse("record-state", args=[recording.pk]),
        headers={"X-Requested-With": "transcribe"},
    )
    assert asked.status_code != 503, "the Record page's own questions are answered"
    assert client.get(reverse("home")).status_code == 503, "and nothing else is"

    recording.media_state = MediaState.READY
    recording.save(update_fields=["media_state"])
    asked = client.get(
        reverse("record-state", args=[recording.pk]),
        headers={"X-Requested-With": "transcribe"},
    )
    assert asked.status_code == 503, "once it has ended the person is held"


def test_when_the_window_closes_the_person_carries_on(client, person, admin):
    signed_in(client, person)
    made = window()
    assert client.get(reverse("home")).status_code == 503
    maintenance.end_now(made, admin)
    assert client.get(reverse("home")).status_code == 200
    assert LoginSession.objects.get(user=person).ended is None


def test_a_page_asks_about_the_window_once(client, person, admin):
    """The holding, the line and the page's own words share one reading."""
    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    def asked_of_the_windows(who):
        signed_in(client, who)
        with CaptureQueriesContext(connection) as asked:
            client.get(reverse("home"))
        return sum("core_maintenancewindow" in one["sql"] for one in asked)

    assert asked_of_the_windows(person) == 1, "with none scheduled"
    window(starts_in=5)
    assert asked_of_the_windows(person) == 1, "with the warning showing"
    assert asked_of_the_windows(admin) == 1
    MaintenanceWindow.objects.all().delete()
    window()
    assert asked_of_the_windows(person) == 1, "held at the Maintenance page"
    assert asked_of_the_windows(admin) == 1, "with the Admin's line"


# Sign-in ------------------------------------------------------------------------


def test_the_sign_in_address_shows_the_page_with_a_door_for_admins(client, db):
    made = window()
    for address in (reverse("sign-in"), reverse("home"), "/case/nothing-here"):
        answer = client.get(address)
        assert answer.status_code == 503, address
        page = answer.content.decode()
        assert "The site is under maintenance" in page
        assert f"{reverse('sign-in')}?admin=1" in page
        assert 'name="password"' not in page

    form = client.get(reverse("sign-in") + "?admin=1")
    assert form.status_code == 200
    page = form.content.decode()
    assert 'name="password"' in page
    assert f"A Maintenance window is open until {maintenance.clock(made.ends)}." in page
    assert "Only Admins can sign in." in page


def test_a_right_password_that_is_not_an_admins_is_turned_away(client, db, monkeypatch):
    directory_says(monkeypatch, "ana", in_admin_group=False)
    made = window()
    answer = client.post(
        reverse("sign-in") + "?admin=1", {"username": "ana", "password": "right"}
    )
    assert answer.status_code == 503
    page = answer.content.decode()
    assert "Only Admins can sign in until then." in page
    assert f'data-go="{reverse("sign-in")}"' in page
    assert not LoginSession.objects.exists(), "no session is begun"
    assert not User.objects.filter(username="ana").exists(), "and no account made"
    row = rows("sign-in failed").get()
    assert row.reason_class == audit.Reason.MAINTENANCE == maintenance.REASON
    assert row.outcome == audit.Outcome.FAILURE
    assert maintenance.turned_away(made) == 1


def test_a_wrong_password_reads_as_it_always_does(client, admin):
    window()
    answer = client.post(
        reverse("sign-in") + "?admin=1", {"username": "asker", "password": "wrong"}
    )
    assert answer.status_code == 400
    assert "do not match" in answer.content.decode()


def test_admins_sign_in_during_a_window(client, admin, monkeypatch):
    window()
    answer = client.post(
        reverse("sign-in"), {"username": "asker", "password": PASSWORD}
    )
    assert answer.status_code == 302 and answer["Location"] == reverse("home")
    client.post(reverse("sign-out"))

    # The Admin group, as the directory answers at this sign-in.
    directory_says(monkeypatch, "boss", in_admin_group=True)
    answer = client.post(reverse("sign-in"), {"username": "boss", "password": "right"})
    assert answer.status_code == 302
    assert LoginSession.objects.filter(user__username="boss", ended=None).exists()
    client.post(reverse("sign-out"))

    # And the flag an Admin set by hand.
    User.objects.create(username="flagged", admin_flag=True)
    directory_says(monkeypatch, "flagged", in_admin_group=False)
    answer = client.post(
        reverse("sign-in"), {"username": "flagged", "password": "right"}
    )
    assert answer.status_code == 302


def test_outside_a_window_sign_in_is_as_it_was(client, db, monkeypatch):
    directory_says(monkeypatch, "ana")
    assert client.get(reverse("sign-in")).status_code == 200
    answer = client.post(reverse("sign-in"), {"username": "ana", "password": "right"})
    assert answer.status_code == 302
    assert User.objects.filter(username="ana").exists()


# The idle clock -------------------------------------------------------------------


def idle_session(user, hours):
    session = LoginSession.objects.create(user=user, session_key="k" * 8)
    LoginSession.objects.filter(pk=session.pk).update(
        last_request=timezone.now() - timedelta(hours=hours)
    )
    session.refresh_from_db()
    return session


def test_the_time_inside_windows_is_added_up(db):
    now = timezone.now()
    window(starts_in=-6, lasts=2)
    early = window(starts_in=-3, lasts=2)
    early.closed_at = now - timedelta(hours=2)
    early.save()
    window(starts_in=-10, lasts=1, cancelled_at=now - timedelta(hours=11))
    # The helper reads the clock a moment after this test did, so the sums
    # are compared to the second.
    near = timedelta(seconds=1)
    held = maintenance.held_between(now - timedelta(hours=12), now)
    assert abs(held - timedelta(hours=3)) < near, (
        "two hours, one before End now, none cancelled"
    )
    # Only the part of a window inside the span counts.
    part = maintenance.held_between(now - timedelta(hours=5), now)
    assert abs(part - timedelta(hours=2)) < near
    assert maintenance.held_between(now, now - timedelta(hours=1)) == timedelta()


def test_a_held_person_is_not_ended_for_the_hours_they_were_kept_out(person):
    assert settings_store.idle_timeout() == timedelta(hours=8)
    session = idle_session(person, hours=9)
    window(starts_in=-5, lasts=3)
    assert (
        timedelta(hours=5, minutes=59)
        < session.idle_for()
        < timedelta(hours=6, minutes=1)
    )
    assert lifecycle.end_idle_sessions() == 0
    session.refresh_from_db()
    assert session.ended is None


def test_without_a_window_the_same_wait_ends_the_session(person):
    idle_session(person, hours=9)
    assert lifecycle.end_idle_sessions() == 1


def test_an_admins_clock_runs_on_through_a_window(admin):
    session = idle_session(admin, hours=9)
    window(starts_in=-5, lasts=3)
    assert session.idle_for() > timedelta(hours=8, minutes=59)
    assert lifecycle.end_idle_sessions() == 1


def test_a_held_person_comes_back_to_an_open_session(client, person, admin):
    signed_in(client, person)
    LoginSession.objects.filter(user=person).update(
        last_request=timezone.now() - timedelta(hours=9)
    )
    made = window(starts_in=-5, lasts=6)
    assert client.get(reverse("home")).status_code == 503
    maintenance.end_now(made, admin)
    assert client.get(reverse("home")).status_code == 200, "not signed out for idling"


# The Maintenance warning ----------------------------------------------------------


def test_the_warning_shows_from_the_set_hours_before(client, person):
    signed_in(client, person)
    made = window(starts_in=30)
    assert "maintenance-line" not in client.get(reverse("home")).content.decode()

    settings_store.set_to("maintenance_warning_hours", 48)
    page = client.get(reverse("home")).content.decode()
    assert 'id="maintenance-line"' in page
    assert f"Maintenance on {maintenance.span_words(made.starts, made.ends)}." in page
    assert 'id="maintenance-hide"' in page
    assert f'data-key="{made.pk}:{int(made.starts.timestamp())}"' in page
    # A person who is not an Admin is given no way to the Panel.
    assert reverse("panel-maintenance") not in page


def test_in_the_last_hour_the_warning_says_how_long_and_stays(client, person):
    signed_in(client, person)
    made = window(starts_in=0.4)
    page = client.get(reverse("home")).content.decode()
    assert (
        f"Maintenance starts at {maintenance.clock(made.starts)}, in 24 minutes,"
        in page
    )
    assert "you will not be signed out and your work is kept" in page
    assert 'id="maintenance-hide"' not in page


def test_the_sign_in_page_carries_the_warning(client, db):
    assert "closed-note" not in client.get(reverse("sign-in")).content.decode()
    made = window(starts_in=5)
    page = client.get(reverse("sign-in")).content.decode()
    assert f"Maintenance on {maintenance.span_words(made.starts, made.ends)}." in page
    assert 'name="password"' in page


def test_a_cancelled_window_is_warned_of_no_longer(client, person, admin):
    signed_in(client, person)
    made = window(starts_in=5)
    assert "maintenance-line" in client.get(reverse("home")).content.decode()
    maintenance.cancel(made, admin)
    assert "maintenance-line" not in client.get(reverse("home")).content.decode()


# The Admin panel's page -------------------------------------------------------------
#
# Redrawn in v1.252.0 (Phase 13 chapter 7): Start maintenance now, a calendar
# in which any number of days is pressed, two clocks, and Add time.


def evening(days_on=2, hour=18, minute=0):
    """A moment on a day ahead, by the office's clock: clear of midnight and
    of the small hours in which the clocks change."""
    day = timezone.localdate() + timedelta(days=days_on)
    return timezone.make_aware(dt.datetime.combine(day, dt.time(hour, minute)))


def form_for(starts, ends, message="", days=None, **more):
    """The form as the page sends it: the days pressed and the two clocks."""
    first = timezone.localtime(starts)
    last = timezone.localtime(ends)
    return {
        "days": days or [f"{first:%Y-%m-%d}"],
        "starts_hour": first.hour,
        "starts_minute": first.minute,
        "ends_hour": last.hour,
        "ends_minute": last.minute,
        "message": message,
        **more,
    }


def test_the_page_is_the_admins_alone_and_looking_writes_no_row(client, person, admin):
    signed_in(client, person)
    answer = client.get(reverse("panel-maintenance"))
    assert answer.status_code == 302 and answer["Location"] == reverse("home")

    signed_in(client, admin)
    answer = client.get(reverse("panel-maintenance"))
    assert answer.status_code == 200
    page = answer.content.decode()
    assert "Start maintenance now" in page and "Schedule for later" in page
    assert "Nothing is scheduled." in page and "No window has been held yet." in page
    assert f'href="{reverse("panel-maintenance")}" class="on"' in page, "in the rail"
    assert not Row.objects.filter(category=audit.Category.ADMIN).exists()


def test_the_page_works_as_it_stands_and_its_script_adds_the_ease(client, admin):
    """The days are tick boxes and the clocks are lists, so the form can be
    sent with no script at all; the script is loaded to make them scroll."""
    signed_in(client, admin)
    page = client.get(reverse("panel-maintenance")).content.decode()
    today = timezone.localdate()
    assert f'type="checkbox" name="days" value="{today:%Y-%m-%d}"' in page
    yesterday = today - timedelta(days=1)
    if yesterday.month == today.month:
        gone = page[page.index(f'value="{yesterday:%Y-%m-%d}"') :][:160]
        assert " disabled" in gone, "a day that is over cannot be pressed"
    assert page.count('<fieldset class="mcal-month">') == maintenance.MONTHS_AHEAD
    for name in ("starts_hour", "starts_minute", "ends_hour", "ends_minute"):
        assert f'<select name="{name}" data-reel' in page
    assert '<option value="18" selected>18</option>' in page, "an evening to begin with"
    assert '<option value="55">55</option>' in page
    assert '<option value="7">07</option>' in page, "the hours are all there"
    minutes = page.split('name="starts_minute"')[1].split("</select>")[0]
    assert '<option value="7">07</option>' not in minutes, "the minutes go in fives"
    assert "maintenance-panel.js" in page
    assert 'id="maintenance-data" type="application/json"' in page

    script = (ROOT / "app" / "static" / "maintenance-panel.js").read_text(
        encoding="utf-8"
    )
    for part in ("wheel", "ArrowDown", "shiftKey", "Give them 5 minutes"):
        assert part in script, part
    assert chr(8212) not in script


def test_scheduling_from_the_page(client, admin):
    signed_in(client, admin)
    starts, ends = evening(), evening(hour=21)
    answer = client.post(
        reverse("panel-maintenance"),
        form_for(starts, ends, "Upgrading.", action="schedule"),
        follow=True,
    )
    made = MaintenanceWindow.objects.get()
    assert (made.starts, made.ends, made.message) == (starts, ends, "Upgrading.")
    assert made.scheduled_by == admin
    page = answer.content.decode()
    assert f"Scheduled: {maintenance.span_words(starts, ends)}." in page
    assert "The warning starts on" in page
    assert maintenance.short_span(starts, ends) in page
    assert f"?change={made.pk}" in page
    assert "A window is already scheduled this day, 18:00 to 21:00" in page, (
        "the calendar marks the day"
    )


def test_several_days_pressed_make_a_window_on_each(client, admin):
    signed_in(client, admin)
    days = [timezone.localdate() + timedelta(days=n) for n in (3, 10, 17)]
    answer = client.post(
        reverse("panel-maintenance"),
        form_for(
            evening(3),
            evening(3, hour=20),
            "Saturdays.",
            days=[day.isoformat() for day in reversed(days)],
            action="schedule",
        ),
        follow=True,
    )
    made = list(MaintenanceWindow.objects.order_by("starts"))
    assert [timezone.localtime(one.starts).date() for one in made] == days
    assert {maintenance.clock(one.starts) for one in made} == {"18:00"}
    assert {maintenance.clock(one.ends) for one in made} == {"20:00"}
    assert {one.message for one in made} == {"Saturdays."}
    assert rows(maintenance.SCHEDULED).count() == 3, "a row for each"
    page = answer.content.decode()
    assert "Scheduled 3 windows:" in page and "each 18:00 to 20:00." in page


def test_a_day_the_guards_refuse_stops_the_lot_and_is_named(client, admin):
    signed_in(client, admin)
    there = window(starts_in=0, lasts=1)
    there.starts, there.ends = evening(5, hour=19), evening(5, hour=20)
    there.save()
    days = [(timezone.localdate() + timedelta(days=n)).isoformat() for n in (4, 5, 6)]
    answer = client.post(
        reverse("panel-maintenance"),
        form_for(evening(4), evening(4, hour=21), days=days, action="schedule"),
        follow=True,
    )
    assert MaintenanceWindow.objects.count() == 1, "all of them or none"
    assert not rows(maintenance.SCHEDULED).exists()
    page = answer.content.decode()
    assert f"{maintenance.short_day(evening(5))}: That overlaps the window" in page
    assert "Nothing was scheduled." in page
    for day in days:
        kept = page[page.index(f'name="days" value="{day}"') :][:120]
        assert " checked" in kept, "the days pressed are still pressed"


def test_an_end_before_the_start_on_the_clock_is_the_next_morning(admin):
    (span,) = maintenance.spans_for(
        [evening().date().isoformat()], dt.time(22, 0), dt.time(2, 30)
    )
    assert span == (evening(hour=22), evening(3, hour=2, minute=30))
    with pytest.raises(maintenance.Refused, match="same as the start"):
        maintenance.spans_for(["2031-01-04"], dt.time(18, 0), dt.time(18, 0))
    with pytest.raises(maintenance.Refused, match="at least one day"):
        maintenance.spans_for([], dt.time(18, 0), dt.time(19, 0))
    with pytest.raises(maintenance.Refused, match="Press the day"):
        maintenance.spans_for(["soon"], dt.time(18, 0), dt.time(19, 0))
    many = [
        (dt.date(2031, 1, 1) + timedelta(days=n)).isoformat()
        for n in range(maintenance.DAYS_MOST + 1)
    ]
    with pytest.raises(maintenance.Refused, match="the most at one press"):
        maintenance.spans_for(many, dt.time(18, 0), dt.time(19, 0))
    with pytest.raises(maintenance.Refused, match="an hour and a minute"):
        maintenance.time_from("six", "")
    assert maintenance.minute_choices(42)[8:10] == [40, 42], "an odd minute is kept"


def test_a_refused_form_says_why_and_keeps_what_was_chosen(client, admin):
    signed_in(client, admin)
    starts = evening()
    answer = client.post(
        reverse("panel-maintenance"),
        form_for(starts, starts, "Still here.", action="schedule"),
        follow=True,
    )
    page = answer.content.decode()
    assert "The end is the same as the start." in page
    assert 'value="Still here."' in page
    assert not MaintenanceWindow.objects.exists()

    answer = client.post(
        reverse("panel-maintenance"),
        {"action": "schedule", "starts_hour": "18", "starts_minute": "0"},
        follow=True,
    )
    assert "Give an hour and a minute" in answer.content.decode()
    answer = client.post(
        reverse("panel-maintenance"),
        form_for(starts, evening(hour=19), days=["never"], action="schedule"),
        follow=True,
    )
    assert "Press the day in the calendar." in answer.content.decode()


def test_start_maintenance_now_opens_a_window_that_closes_by_itself(
    client, admin, person
):
    signed_in(client, admin)
    before = timezone.now()
    answer = client.post(
        reverse("panel-maintenance"),
        {"action": "start-now", "in": "0", "for": "60", "message": "A quick one."},
        follow=True,
    )
    made = MaintenanceWindow.objects.get()
    assert made.is_open() and made.message == "A quick one."
    assert made.ends - made.starts == timedelta(hours=1)
    assert before - timedelta(minutes=1) <= made.starts <= timezone.now()
    row = rows(maintenance.SCHEDULED).get()
    assert row.details["how"] == "started at once"
    page = answer.content.decode()
    assert "Maintenance has started. It closes by itself at" in page
    assert "Open now" in page and "Start maintenance now" not in page

    # Somebody who is not an Admin is held from that moment.
    signed_in(client, person)
    assert client.get(reverse("home")).status_code == 503

    signed_in(client, admin)
    answer = client.post(
        reverse("panel-maintenance"),
        {"action": "start-now", "in": "0", "for": "30"},
        follow=True,
    )
    assert "A Maintenance window is already open." in answer.content.decode()
    assert MaintenanceWindow.objects.count() == 1


def test_start_in_five_minutes_warns_first(client, admin, person):
    signed_in(client, admin)
    answer = client.post(
        reverse("panel-maintenance"),
        {"action": "start-now", "in": "5", "for": "30"},
        follow=True,
    )
    made = MaintenanceWindow.objects.get()
    assert not made.is_open() and made.is_coming()
    assert timedelta(minutes=4) <= made.starts - timezone.now() <= timedelta(minutes=5)
    assert rows(maintenance.SCHEDULED).get().details["how"] == "started in 5 minutes"
    assert "sees the minutes counting down" in answer.content.decode()

    # Everyone signed in is told, in the line that cannot be put away.
    signed_in(client, person)
    page = client.get(reverse("home")).content.decode()
    assert "Maintenance starts at" in page and 'id="maintenance-hide"' not in page


def test_start_now_until_a_set_time_and_its_refusals(admin):
    now = timezone.now()
    at = timezone.localtime(now + timedelta(hours=2)).time().replace(second=0)
    at = at.replace(microsecond=0)
    made = maintenance.start_now(admin, 0, None, at, now=now)
    assert maintenance.clock(made.ends) == f"{at:%H:%M}"
    assert timedelta(hours=1, minutes=58) <= made.ends - now <= timedelta(hours=2)
    maintenance.end_now(made, admin)

    with pytest.raises(maintenance.Refused, match="Choose Now"):
        maintenance.start_now(admin, 7, 60)
    with pytest.raises(maintenance.Refused, match="how long"):
        maintenance.start_now(admin, 0, 45)
    # A window an hour off: two hours from now would run into it.
    window(starts_in=1, lasts=1)
    with pytest.raises(maintenance.Refused, match="overlaps"):
        maintenance.start_now(admin, 0, 120)
    assert maintenance.start_now(admin, 0, 30).is_open()

    # The next time the clock reads so: later today, or tomorrow.
    noon = evening(hour=12)
    assert maintenance.next_at(noon, dt.time(15, 0)) == evening(hour=15)
    assert maintenance.next_at(noon, dt.time(9, 0)) == evening(3, hour=9)


def test_changing_cancelling_and_ending_from_the_page(client, admin, person):
    signed_in(client, admin)
    made = window(starts_in=30, lasts=2, message="First.")
    made.starts, made.ends = evening(), evening(hour=20, minute=12)
    made.save()
    page = client.get(
        f"{reverse('panel-maintenance')}?change={made.pk}"
    ).content.decode()
    assert "Save the change" in page and 'value="First."' in page
    assert f'type="radio" name="days" value="{evening():%Y-%m-%d}"' in page, (
        "a window that is changed keeps to one day"
    )
    assert '<option value="12" selected>12</option>' in page, "its odd minute is kept"
    assert "A window is already scheduled this day" not in page, (
        "it does not clash with itself"
    )

    starts, ends = evening(4), evening(4, hour=19)
    client.post(
        reverse("panel-maintenance"),
        form_for(starts, ends, "Second.", action="change", window=made.pk),
    )
    made.refresh_from_db()
    assert (made.starts, made.ends, made.message) == (starts, ends, "Second.")

    answer = client.post(
        reverse("panel-maintenance"),
        form_for(
            starts,
            ends,
            days=[evening(4).date().isoformat(), evening(5).date().isoformat()],
            action="change",
            window=made.pk,
        ),
        follow=True,
    )
    assert "stays one window: press one day" in answer.content.decode()

    client.post(reverse("panel-maintenance"), {"action": "cancel", "window": made.pk})
    made.refresh_from_db()
    assert made.cancelled_at is not None

    opened = window()
    LoginSession.objects.create(user=person, session_key="held")
    page = client.get(reverse("panel-maintenance")).content.decode()
    assert "Open now" in page
    assert "1 person is signed in and sees the Maintenance page." in page
    assert "No Job is running or queued." in page
    assert "Cancelled on" in page, "the cancelled one is in the Past list"
    assert 'name="minutes" value="15"' in page and "End at a set time" in page

    was = opened.ends
    answer = client.post(
        reverse("panel-maintenance"),
        {"action": "add-time", "window": opened.pk, "minutes": "30"},
        follow=True,
    )
    opened.refresh_from_db()
    assert opened.ends == was + timedelta(minutes=30)
    assert "The window now ends at" in answer.content.decode()
    answer = client.post(
        reverse("panel-maintenance"),
        {"action": "add-time", "window": opened.pk, "minutes": "600"},
        follow=True,
    )
    assert "Choose 15 minutes, 30 minutes or 1 hour." in answer.content.decode()

    later = timezone.localtime(timezone.now() + timedelta(minutes=50))
    client.post(
        reverse("panel-maintenance"),
        {
            "action": "end-time",
            "window": opened.pk,
            "ends_hour": later.hour,
            "ends_minute": later.minute,
        },
    )
    opened.refresh_from_db()
    assert opened.ends == later.replace(second=0, microsecond=0)

    answer = client.post(
        reverse("panel-maintenance"),
        {"action": "end", "window": opened.pk},
        follow=True,
    )
    opened.refresh_from_db()
    assert opened.closed_at is not None
    assert "Everyone can use the site again." in answer.content.decode()
    assert "Ended early at" in answer.content.decode()
    assert [
        rows(event).count()
        for event in (
            maintenance.CHANGED,
            maintenance.CANCELLED,
            maintenance.ENDED_EARLY,
        )
    ] == [3, 1, 1]


def test_the_open_card_counts_the_jobs_an_upgrade_waits_for(client, admin, person):
    from core.jobs import Job, JobState

    signed_in(client, admin)
    window()
    for state in (JobState.RUNNING, JobState.QUEUED, JobState.QUEUED, JobState.DONE):
        recording = Recording.objects.create(
            batch=Batch.objects.create(user=person),
            user=person,
            title="t",
            original_filename="t.m4a",
        )
        Job.objects.create(recording=recording, batch=recording.batch, state=state)
    page = client.get(reverse("panel-maintenance")).content.decode()
    assert "1 Job running, 2 queued." in page
    assert "An upgrade waits until nothing is running." in page


def test_the_dialog_can_offer_a_middle_way():
    """Start now's question has three answers; the app's own dialog gives the
    third without changing what the other two have always answered."""
    script = (ROOT / "app" / "static" / "ui.js").read_text(encoding="utf-8")
    assert "class='ui-also' hidden" in script
    assert 'dialog.returnValue === "also" ? "also" : dialog.returnValue === "ok"' in (
        script
    )


# The setting, the order, and the Stand-in page ---------------------------------------


def test_the_warning_is_a_setting_on_the_sign_in_page_and_in_the_catalogue():
    known = settings_store.definition("maintenance_warning_hours")
    assert (known.page, known.default, known.least, known.most) == (
        settings_store.SIGN_IN,
        24,
        1,
        168,
    )
    catalogue = (ROOT / "docs" / "spec" / "ADMIN-SETTINGS-CATALOGUE.md").read_text(
        encoding="utf-8"
    )
    assert "| Maintenance warning |" in catalogue


def test_the_holding_sits_above_the_login_session():
    order = django_settings.MIDDLEWARE
    holding = order.index("core.middleware.MaintenanceMiddleware")
    assert (
        order.index("django.contrib.auth.middleware.AuthenticationMiddleware") < holding
    )
    assert holding < order.index("core.middleware.LoginSessionMiddleware"), (
        "a held person's session must be neither ended nor moved"
    )


def test_the_stand_in_page_is_one_fixed_file_caddy_serves_when_the_app_is_down():
    caddyfile = (ROOT / "caddy" / "Caddyfile").read_text(encoding="utf-8")
    errors = caddyfile[caddyfile.index("\thandle_errors {") :]
    errors = errors[: errors.index("\n\t}\n")]
    assert "{err.status_code} in [502, 503, 504]" in errors
    assert "header Accept *text/html*" in errors, "a page for a browser, not a script"
    assert "method GET HEAD" in errors
    assert "root * /srv/stand-in" in errors and "rewrite * /stand-in.html" in errors
    assert caddyfile.count("handle_errors") == 1

    compose = (ROOT / "compose.yaml").read_text(encoding="utf-8")
    assert "- ./caddy/stand-in:/srv/stand-in:ro" in compose

    page = (ROOT / "caddy" / "stand-in" / "stand-in.html").read_text(encoding="utf-8")
    assert "Gideon Transcribe is being worked on" in page
    assert '<meta http-equiv="refresh" content="30">' in page
    # Nothing is fetched: nothing else is up to serve it.
    assert not re.search(r"(src|href)=", page)
    assert chr(8212) not in page, "no em dash"


def test_the_words_are_in_the_glossary_and_the_chapter():
    glossary = (ROOT / "CONTEXT.md").read_text(encoding="utf-8")
    for word in (
        "**Maintenance window**:",
        "**Maintenance page**:",
        "**Maintenance warning**:",
        "**Stand-in page**:",
    ):
        assert word in glossary, word
    chapter = (ROOT / "docs" / "spec" / "SPEC-PHASE-13.md").read_text(encoding="utf-8")
    assert "## 6. Maintenance windows (v1.251.0)" in chapter
    assert "## 7. Maintenance: Start now, and a calendar to press (v1.252.0)" in (
        chapter
    )

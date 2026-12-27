"""The idle clock, and the rule that a person has one session at a time."""

from __future__ import annotations

import logging
from datetime import timedelta

from django.contrib import messages
from django.http import HttpResponse, JsonResponse
from django.shortcuts import redirect
from django.urls import reverse
from django.utils import timezone

from core import audit, settings_store
from core.models import LoginSession
from core.signin import SIGNED_IN_ELSEWHERE

log = logging.getLogger("transcribe.signin")

# Paths that do not belong to a person, so they neither need a session nor
# move anyone's idle clock.
# The Endpoint's call (Phase 13 chapter 17) is made by a program with a key:
# it has no session, and a session that rides along with it is not looked at.
NOT_A_PERSON = ("/healthz", "/v1/audio/transcriptions")

# Paths a signed-in person's page asks about the session itself (Phase 8
# chapter 7): they are checked like any other, so an idle session ends on
# the question, but a question about the clock never moves the clock.
NOT_MOVING = ("/session",)

# How a page's script marks its request, so the app answers it plainly
# rather than with the sign-in page (Phase 8 chapter 7). session.js sets
# it on every same-origin fetch; nothing a browser does by itself sends it.
SCRIPT_HEADER = "X-Requested-With"
SCRIPT_VALUE = "transcribe"

# What the script is told, by the session's end reason: the same causes the
# audit row records, in the words the page's line is composed from.
ENDED_BY_ADMIN = "An Admin ended your session."
CANNOT_SIGN_IN = "This account cannot sign in. Contact IT."

# How stale the idle clock may get before it is written again. The clock's own
# timeout is hours, so a clock that is up to a minute behind ends a session at
# the same minute it would have anyway.
#
# It is throttled because of what a browser does with a video. Every range of
# bytes it asks for is a question to this app, and a person jumping about in a
# recording asks several at once; without this, each one wrote a row to the
# database before a single byte was served.
CLOCK_STEP = timedelta(minutes=1)


def from_a_script(request) -> bool:
    """Whether a page's script asked, rather than the browser following a link."""
    return request.headers.get(SCRIPT_HEADER) == SCRIPT_VALUE


def _why_it_ended(request) -> str:
    """The cause a script is told when the cookie outlived the Login session.

    The commonest is a newer sign-in somewhere else; an Admin's End sessions
    is the other that is worth naming. Anything else reads as gone.
    """
    last = (
        LoginSession.objects.filter(
            user=request.user,
            session_key=request.session.session_key or "",
            ended__isnull=False,
        )
        .order_by("-ended")
        .first()
    )
    if last is None:
        return "gone"
    if last.end_reason == LoginSession.ADMIN_ENDED:
        return "ended"
    if last.end_reason == LoginSession.ELSEWHERE:
        return "elsewhere"
    return "gone"


class LoginSessionMiddleware:
    """Keeps the Login session in step with what the person is doing.

    Three things happen here on every request a signed-in person makes: the
    session is ended if it has sat idle for longer than the timeout, the person
    is told if they have signed in somewhere else since, and otherwise the idle
    clock is moved on.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path in NOT_A_PERSON:
            return self.get_response(request)

        if not request.user.is_authenticated:
            # No session at all. A page's script that asks anyway (a page
            # left open after its session ended, or opened from an old tab)
            # is told so plainly, where the browser would be sent to Sign in.
            response = self.get_response(request)
            if (
                from_a_script(request)
                and response.status_code in (301, 302)
                and response["Location"].startswith(reverse("sign-in"))
            ):
                return self._ended_json("gone")
            return response

        session = LoginSession.objects.filter(
            user=request.user,
            session_key=request.session.session_key or "",
            ended__isnull=True,
        ).first()

        if session is not None:
            # The person is already in hand, so the session need not fetch
            # them again to ask whether a Maintenance window held them.
            session.user = request.user

        if session is None:
            # The browser still has a cookie, but the Login session behind it
            # has ended. The commonest reason is a newer sign-in somewhere
            # else, and it is the only one worth naming to the person here.
            why = _why_it_ended(request)
            message = ENDED_BY_ADMIN if why == "ended" else SIGNED_IN_ELSEWHERE
            return self._end(request, message, why)

        if session.idle_for() > settings_store.idle_timeout():
            session.end(LoginSession.IDLE)
            audit.write(
                audit.Category.SIGN_IN,
                "sign-out",
                system="sweeper",
                affected_user=request.user,
                login_session=session,
                cause=LoginSession.IDLE,
            )
            log.info("%s was signed out after sitting idle", request.user.username)
            return self._end(request, "You were signed out after a long wait.", "idle")

        if not request.user.is_active:
            reason = (
                LoginSession.BLOCKED
                if request.user.blocked_at
                else LoginSession.DEACTIVATED
            )
            session.end(reason)
            audit.write(
                audit.Category.SIGN_IN,
                "sign-out",
                system="sweeper",
                affected_user=request.user,
                login_session=session,
                cause=reason,
            )
            return self._end(request, CANNOT_SIGN_IN, reason)

        # Only a person's own request moves their clock. An Admin looking at
        # somebody else's Workspace is not that person being here.
        now = timezone.now()
        if request.path not in NOT_MOVING and now - session.last_request >= CLOCK_STEP:
            session.last_request = now
            session.save(update_fields=["last_request"])
        request.login_session = session

        return self.get_response(request)

    def _end(self, request, message: str, why: str):
        from django.contrib.auth import logout

        username = request.user.username
        logout(request)
        # Who it was, kept in the fresh anonymous session so that Sign in
        # again returns the same person to the page and nobody else.
        request.session["ended_user"] = username
        if from_a_script(request):
            return self._ended_json(why)
        messages.info(request, message)
        return redirect(reverse("sign-in"))

    @staticmethod
    def _ended_json(why: str):
        """What a page's script is told: the cause, and whether things stay."""
        return JsonResponse(
            {
                "signed_in": False,
                "why": why,
                "kept": bool(settings_store.get("folder_management")),
            },
            status=401,
        )


# Maintenance windows (Phase 13 chapter 6) ----------------------------------------

# What still answers while a window holds a person. The health check and the
# sidecar's hook belong to no person; the logo is drawn on the Maintenance
# page; sign-in is how an Admin gets in, and its view decides what to show;
# sign-out stays a held person's right; and the state is what the page asks
# to learn that the site is back.
OPEN_DURING_MAINTENANCE = (
    "/healthz",
    # The Endpoint's call answers for itself during a window: a refusal in
    # JSON with the code `maintenance`, never the Maintenance page.
    "/v1/audio/transcriptions",
    "/upload-hook/",
    "/branding/logo",
    "/sign-in",
    "/sign-out",
    "/maintenance/state",
)


ASKED_BY_CADDY = ("/media-auth", "/maps-auth")


class MaintenanceMiddleware:
    """While a Maintenance window is open, anyone who is not an Admin is
    answered with the Maintenance page at every address.

    It sits above the Login session's own middleware and returns before it,
    on purpose: a held person's session is neither ended nor moved on. Their
    Workspace hangs off that session, so ending it would discard their work,
    and the clock it carries stands still for the window (LoginSession's
    idle_for). A page's script is answered plainly, as it is when a session
    has ended, so a page left open can cover itself where it stands.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path in OPEN_DURING_MAINTENANCE:
            return self.get_response(request)

        from core import maintenance

        window = maintenance.holds(request.user)
        if window is None:
            return self.get_response(request)

        from core import maintenance_pages

        # A Live recording under way is let finish: the Record page's own
        # questions and its end are answered until it has ended.
        if maintenance_pages.recording_live(request):
            return self.get_response(request)
        if request.path in ASKED_BY_CADDY:
            # Caddy's question before it serves a file: a status and no page.
            return HttpResponse(status=503)
        if from_a_script(request):
            return maintenance_pages.held_json(request)
        return maintenance_pages.page(request)


# What a browser may keep --------------------------------------------------------

NO_STORE = "private, no-store"


class NoStoreMiddleware:
    """Every answer says `Cache-Control: private, no-store` unless it set its own.

    The recordings themselves have been sent that way by Caddy since the media
    routes were built; the pages carried no Cache-Control at all, so a browser
    could show Home with a batch that Done with these had already removed
    (seen on 2026-09-26), and could keep a case page on the disk of whatever
    machine opened it after the session that was allowed to see it had ended.
    An answer that sets its own header (the office logo, a document's page
    pictures) keeps it. Static files do not pass through here: WhiteNoise
    answers them above this middleware.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        answer = self.get_response(request)
        if not answer.has_header("Cache-Control"):
            answer["Cache-Control"] = NO_STORE
        return answer


class SettingsCacheMiddleware:
    """Each setting read once per request (v1.123.0): see settings_store.get.
    The kept copies live for one request in one thread and go with it."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        from core import settings_store

        settings_store.start_request_cache()
        try:
            return self.get_response(request)
        finally:
            settings_store.end_request_cache()

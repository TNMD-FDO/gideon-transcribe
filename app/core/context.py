"""What every page is given without asking for it."""

from __future__ import annotations

from core import reports, settings_store


def _voice_book(user) -> dict:
    from core import voice_book

    return voice_book.rail(user)


def maintenance_line(request) -> dict:
    """The one line about a Maintenance window (Phase 13 chapter 6): the
    Maintenance warning before one, and for an Admin while one is open, that
    it is open and until when. Nothing while there is nothing to say."""
    if not request.user.is_authenticated:
        return {}
    from core import maintenance

    return {"maintenance_line": maintenance.line_for(request.user)}


def workspace(request) -> dict:
    """The idle timeout, which the countdown on every page is worked out from.

    The clock moves on every request a person makes, so the time left at the
    moment a page loads is the whole timeout. The browser counts down from
    there and warns fifteen minutes before the end, rather than the server
    telling a page something it can only tell it once.
    """
    if not request.user.is_authenticated:
        return {}
    from core import home

    # One query for both rail items (v1.173.0).
    session = home.session_state(request.user)
    return {
        # The rail's Home item says how many batches wait for their download
        # (Phase 8 chapter 13), until Done with these.
        "ready_count": len(session["ready"]),
        # The rail's Bulk transcription item (v1.173.0): where this session's
        # batch stands.
        "bulk_pill": home.bulk_pill(session),
        "idle_timeout_seconds": int(settings_store.idle_timeout().total_seconds()),
        # What the chat is called on the pages (Phase 7 chapter 5).
        "chat_name": settings_store.chat_name(),
        # Off hides the Clips page and every way to reach it.
        "clips_available": settings_store.get("clips_available"),
        # Report a problem (Phase 8 chapter 3): the link, and the Release the
        # box names in its where line.
        "reports_on": bool(settings_store.get("reports")),
        "report_release": reports.release(),
        # Off hides every Case from everyone, Admins included, and keeps them:
        # the pages go, the rows and the files stay.
        "folder_management": settings_store.get("folder_management"),
        # Off hides Record everywhere (Phase 3, Live recording).
        "live_recording": bool(
            settings_store.get("folder_management")
            and settings_store.get("live_recording")
        ),
        # The unit's voice book (v1.146.0): the Voices place, for a person in
        # a unit while the switch is on; an Admin's reads every unit.
        "voice_book": _voice_book(request.user),
        "dictation": bool(
            settings_store.get("folder_management")
            and settings_store.get("live_recording")
            and settings_store.get("dictation")
        ),
    }

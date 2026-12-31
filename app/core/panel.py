"""The Admin panel: the settings pages, and the tray that applies them.

A setting never applies as it is edited. Edits collect in a tray at the foot
of the panel, kept across pages, and Apply writes them all in one step with
one audit row each. That is the whole point of the tray: an Admin changing
four things changes them together, and the log says why, once, in their own
words.

The tray lives in the Admin's own browser session rather than in the
database, because a half-made set of edits is not office configuration and
should not outlive the person who is making it.
"""

from __future__ import annotations

import logging
from functools import wraps

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.text import slugify
from django.views.decorators.http import require_POST

from core import audit, settings_store

log = logging.getLogger("transcribe.panel")

TRAY = "settings_tray"
TRAY_NOTE = "settings_tray_note"

# The rail, in three groups. Only pages that exist are listed: a page that is
# not built is absent rather than greyed, as Phase 2's rows are. From v1.282.0
# the Settings group is drawn from SETTINGS_FOLDS below, not from its list
# here, which stays as the one list of every page under it.
RAIL = [
    (
        "Overview",
        [
            ("Status", "panel-status"),
            ("Reports", "panel-reports"),
            ("Queue", "panel-queue"),
            ("Usage", "panel-usage"),
            ("Users", "panel-users"),
            # Other programs that may send sound here (Phase 13 chapter 17).
            ("Endpoints", "panel-endpoints"),
            ("Audit log", "panel-audit"),
        ],
    ),
    (
        "Settings",
        # The settings pages, then the AI assistant's templates, which are
        # edited outside the tray and so have a page of their own.
        [(name, key) for key, name in settings_store.PAGES]
        + [("Templates", "panel-templates")],
    ),
    (
        "Server",
        [
            ("Installation", "panel-installation"),
            # Maintenance windows (Phase 13 chapter 6).
            ("Maintenance", "panel-maintenance"),
        ],
    ),
]


# The Settings group's pages in four folds by subject (v1.282.0, the drawing
# docs/spec/mockups/phase-1-panel-menu-groups.html; finding 9, second part, of
# the Admin Panel review of 2026-12-14). Fifteen links in the order they were
# built had become a list nobody could scan. A fold is a name and its pages;
# the page draws every fold open when the whole menu fits in the window and,
# when it does not, folds the ones the Admin is not in.
SETTINGS_FOLDS = [
    (
        "Transcription",
        [settings_store.TRANSCRIPTION, settings_store.SPEAKERS, settings_store.NOTICES],
    ),
    (
        "AI assistant",
        [settings_store.ASSISTANT, settings_store.VISION, "panel-templates"],
    ),
    (
        "Cases",
        [settings_store.CASES, settings_store.INCIDENTS, settings_store.DOCUMENTS],
    ),
    (
        "Office",
        [
            settings_store.FEATURES,
            settings_store.LIMITS,
            settings_store.SIGN_IN,
            settings_store.EMAIL,
            settings_store.APPEARANCE,
            settings_store.AUDIT,
        ],
    ),
]


def settings_folds() -> list[tuple[str, list[tuple[str, str]]]]:
    """The Settings group as folds of (name, key) pages.

    A settings page that no fold names is put in the last one, so that a
    page added later is never missing from the menu; a test says none is.
    """
    names = {key: name for name, key in dict(RAIL)["Settings"]}
    folds = [
        (heading, [(names[key], key) for key in keys if key in names])
        for heading, keys in SETTINGS_FOLDS
    ]
    placed = {key for _, pages in folds for _, key in pages}
    folds[-1][1].extend((name, key) for key, name in names.items() if key not in placed)
    return folds


def admins_only(view):
    """Users never see any of this, and an Admin is the only one who does.

    A signed-in person who is not an Admin lands on Home with a word
    (v1.93.1); before, they were sent through the sign-in page and on to
    Home with none, which read as a sign-in that had not taken.
    """

    @wraps(view)
    def gate(request, *args, **kwargs):
        if not request.user.is_admin:
            messages.info(request, "That page is for Admins.")
            return redirect(reverse("home"))
        return view(request, *args, **kwargs)

    return login_required(gate)


# The tray ---------------------------------------------------------------------


def tray_of(request) -> dict:
    return request.session.get(TRAY, {})


def waiting_on(page: str, tray: dict) -> int:
    """How many edits are waiting for one settings page, for the rail."""
    return sum(1 for key in tray if settings_store.definition(key).page == page)


def tray_rows(tray: dict) -> list[dict]:
    """Each waiting edit, as the setting's name with its old and new value."""
    rows = []
    for key, wanted in tray.items():
        known = settings_store.definition(key)
        note = ""
        if key == "remember_voices" and not wanted:
            # The page says what Off deletes before the switch is thrown
            # (Phase 5 chapter 2 rule 4).
            from core import voice_prints

            held = voice_prints.counts_for_switch()
            note = (
                "Off deletes every voice print the office holds: "
                f"{held['people']} {'person' if held['people'] == 1 else 'people'} "
                f"across {held['cases']} case{'' if held['cases'] == 1 else 's'}. "
                "The names stay; only the voices are forgotten."
            )
        if key == "recorded_here_days" and int(wanted) < int(settings_store.get(key)):
            # A lower number can delete tonight, and these have no Recycle
            # bin (v1.266.0): the count is said before Apply is pressed.
            from core import dictation

            gone = dictation.would_be_deleted(int(wanted))
            note = (
                (
                    f"{gone} recording{'' if gone == 1 else 's'} under Recorded "
                    f"here {'has' if gone == 1 else 'have'} not been used for "
                    f"{int(wanted)} days or more and will be deleted at tonight's "
                    "sweep, for good. There is no Recycle bin for these."
                )
                if gone
                else (
                    "No recording under Recorded here has gone unused that "
                    "long yet, so nothing is deleted tonight."
                )
            )
        if key == "unit_voices" and not wanted:
            # Off deletes every unit's voice book (v1.146.0); the note counts
            # the voices per unit before the switch is thrown.
            from core import voice_book

            per_unit = voice_book.counts_for_switch()
            note = (
                "Off deletes every voice book: "
                + (
                    ", ".join(
                        f"{n} voice{'' if n == 1 else 's'} in the {unit} unit"
                        for unit, n in per_unit.items()
                    )
                    if per_unit
                    else "none is kept yet"
                )
                + ". The cases' own prints and names stay; the Voices place leaves "
                "the rail."
            )
        rows.append(
            {
                "key": key,
                "name": known.name,
                "page": known.page,
                "was": settings_store.shown(key),
                "now": settings_store.shown(key, wanted),
                "note": note,
            }
        )
    return sorted(rows, key=lambda one: one["name"])


def furniture(request, page: str = "") -> dict:
    """What every panel page is drawn with."""
    tray = tray_of(request)
    settings_pages = dict(settings_store.PAGES)

    def link(name: str, key: str) -> dict:
        return {
            "name": name,
            "url": (
                reverse("panel-settings", args=[key])
                if key in settings_pages
                else reverse(key)
            ),
            "here": key == page,
            "waiting": waiting_on(key, tray) if key in settings_pages else 0,
            # The requests waiting for an Admin, beside Vision; the New
            # reports, beside Reports (Phase 8 chapter 3).
            "alerts": (
                _requests_waiting()
                if key == settings_store.VISION
                else (_new_reports() if key == "panel-reports" else 0)
            ),
        }

    def fold(heading: str, pages: list[tuple[str, str]]) -> dict:
        links = [link(name, key) for name, key in pages]
        return {
            "name": heading,
            "pages": links,
            "here": any(one["here"] for one in links),
            # A folded group carries the numbers of the pages inside it.
            "waiting": sum(one["waiting"] for one in links),
            "alerts": sum(one["alerts"] for one in links),
        }

    return {
        "rail": [
            {
                "group": group,
                "pages": [] if group == "Settings" else [link(n, k) for n, k in pages],
                "folds": (
                    [fold(heading, inside) for heading, inside in settings_folds()]
                    if group == "Settings"
                    else []
                ),
            }
            for group, pages in RAIL
        ],
        "tray": tray_rows(tray),
        "tray_note": request.session.get(TRAY_NOTE, ""),
        "here": page,
        "page": "panel",
    }


# The settings pages -----------------------------------------------------------

# Listed at the foot of every settings page, so that nobody looks for them
# among the settings. Each one is fixed in code and named in the chapter that
# fixes it.
# What the Transcription defaults page says above its settings (ADR 0032,
# v1.270.0): what writes the words, tells voices apart and writes the
# English. Fixed in the app and shown so that nobody looks for a setting:
# (what, who, the rest of the sentence).
# The Uploads line names whichever model the row Recogniser for uploads
# holds (ADR 0035, v1.320.0; the words are the drawing's), so the list is
# made as the page is drawn: how_transcribed() below.
UPLOADS_LINE = (
    "writes the words of a recording uploaded, in the language spoken. "
    "Which model writes uploads is a setting below."
)
# While the row holds Cohere Transcribe: the one kind of upload it does not
# write (v1.320.1, the drawing phase-1-translate-from.html). The sentence
# about Whisper that stood here in v1.320.0 went with the Spoken language
# list: the Upload page's box offers no language the model does not know.
UPLOADS_LINE_NOT_SURE = (
    " Qwen3-ASR writes an upload sent with Translate to English and "
    '"Not sure", because it can say which language it heard.'
)
HOW_TRANSCRIBED = [
    (
        "Recordings made in the app",
        "Whisper",
        "writes the words while the person is still speaking, so a live "
        "recording never waits behind an upload. Which Whisper model is a "
        "setting below.",
    ),
    (
        "Speakers",
        "Nemotron",
        "tells the voices apart, in an upload and, when it ends, in a "
        "recording made in the app. Up to eight voices.",
    ),
    (
        "Translation to English",
        "The AI assistant's engine",
        "writes an upload's English from the words as spoken, which are "
        "kept; with no engine the Upload page greys the tick. A recording "
        "made in the app is translated by Whisper.",
    ),
]


def how_transcribed() -> list:
    """The box's lines, the Uploads line first and naming the model the
    Panel's row holds."""
    name = settings_store.recogniser_name()
    says = UPLOADS_LINE
    if settings_store.recogniser() == settings_store.COHERE_TRANSCRIBE:
        says += UPLOADS_LINE_NOT_SURE
    return [("Uploads", name, says), *HOW_TRANSCRIBED]


FIXED_RULES = [
    "One unfinished Batch per user, Admins included.",
    "One sign-in per user at a time; the newest wins.",
    "The grace period after a session's last Job equals the idle timeout.",
    "No Queue priority and no Pause.",
    "The Discard runs within a minute, and the sweeper at 03:30.",
    # v1.275.0: the Upload page offers these three; "with Whisper's own
    # list" had stood here since the list was cut down.
    "Spoken language starts at Automatic; the other choices are English and Spanish.",
    # v1.315.0: the three settings that claimed to decide these left the
    # Transcription defaults page, since nothing had ever read them.
    "On the Upload page, Tell the speakers apart and Translate to English "
    "start unticked.",
    "Every recording gets the Standard audio clean-up.",
    "The AI assistant's sampling, answer caps, and time limits.",
    "Pages ask again every five seconds and the worker every three.",
    "Three uploads at once per browser; leaving the Upload page abandons them.",
    "The Two-channel call detection thresholds.",
    "Export layouts, file names, and formats, and the Clip caption style.",
    "The transcription service's own settings, in its environment file: batch size, "
    "voice activity, limits, timeouts, alignment languages, the model cache.",
    "The audit log's field set and the list of what is never logged.",
    "Five sign-in failures, then a fifteen-minute wait.",
    "The storage warning past 80% of a user's space.",
    "No Workspace retention setting, because nothing in a Workspace survives "
    "the Login session; and no bulk-upload switch, because Files per Batch set "
    "to 1 does it.",
]


def _appearance() -> dict:
    from core import branding

    row = branding.current()
    return {
        "logo": row is not None,
        "kind": row.content_type if row else "",
        "uploaded_at": row.uploaded_at if row else None,
        "uploaded_by": row.uploaded_by.username if row and row.uploaded_by else "",
        "said": "",
    }


@admins_only
@require_POST
def logo(request: HttpRequest) -> HttpResponse:
    """Upload or remove the office logo, at once, with its audit row."""
    from core import branding

    back = reverse("panel-settings", args=[settings_store.APPEARANCE])
    if request.POST.get("action") == "remove":
        branding.remove(by=request.user, request=request)
        return redirect(back)
    sent = request.FILES.get("logo")
    try:
        branding.upload(sent.read() if sent else b"", by=request.user, request=request)
    except branding.Refused as refused:
        request.session["appearance_said"] = str(refused)
    return redirect(back)


# Added to the Office Vocabulary row's help while Cohere Transcribe writes
# uploads (ADR 0035): the model takes no list of names. The drawing's words.
OFFICE_VOCABULARY_UNUSED = (
    " Cohere Transcribe does not use these names; they still help recordings "
    "made in the app and the uploads Qwen3-ASR writes."
)


def _help(known) -> str:
    """A row's help as the page prints it: the setting's own words, and for
    the Office Vocabulary one sentence more while its names reach no
    upload."""
    if (
        known.key == "office_vocabulary"
        and settings_store.recogniser() == settings_store.COHERE_TRANSCRIBE
    ):
        return known.what_it_does + OFFICE_VOCABULARY_UNUSED
    return known.what_it_does


def _greyed_because(known) -> str:
    """Why a row is closed: under a toggle that is off, while mail is not
    configured, or, for Engine window, while the engine reports its own
    figure (Phase 8 chapter 9), which is then what every fit reads."""
    if known.key == "engine_window_tokens":
        from core import engine

        if engine.window_source() == "engine":
            return (
                f"Read from the engine: {engine.window():,} tokens. This value "
                "is the fallback while the engine does not say."
            )
    return settings_store.greyed_because(known)


def _count_says(rows: list[dict], at_rest: str) -> str:
    """What a fold says of the settings inside it, so that a shut fold never
    hides that something in it is changed or waiting."""
    changed = sum(1 for row in rows if row["changed"])
    waiting = sum(1 for row in rows if row["waiting"])
    says = f"{changed} changed" if changed else at_rest
    return says + (f", {waiting} waiting in the tray" if waiting else "")


def _blocks(page: str, rows: list[dict], mail_off: bool) -> list[dict]:
    """A settings page's rows under its headings and folds (v1.280.0).

    A block is a heading with what stands under it. Most blocks stand open
    with their rows. The AI assistant page's settings that an office rarely
    touches are one block, folded shut, with a small heading over each part.
    The Email page's subjects and bodies fold in pairs to the message they
    word, and while the server has no mail relay both its blocks fold shut
    under the notice. A fold opens by itself when a setting inside it is
    waiting in the tray, so nothing waits out of sight.
    """
    by_key = {row["key"]: row for row in rows}
    blocks: list[dict] = []
    for heading, fold, known in settings_store.page_parts(page):
        mine = [by_key[one.key] for one in known]
        part = {
            "heading": heading if fold else "",
            "anchor": "part-" + slugify(heading),
            "rows": mine,
            "messages": [],
            "changed": any(row["changed"] for row in mine),
            "waiting": any(row["waiting"] for row in mine),
            # The Engine and Token rows, which are read and never set here,
            # stand with the engine's own settings.
            "engine": any(row["key"] == "engine_address" for row in mine),
        }
        if fold and blocks and blocks[-1]["heading"] == fold:
            blocks[-1]["parts"].append(part)
            continue
        block = {
            "heading": fold or heading,
            "fold": bool(fold) or (page == settings_store.EMAIL and mail_off),
            # Beside a fold's heading; `brief` is the same without the count,
            # for the list beside the page.
            "says": "",
            "brief": "",
            "lead": settings_store.RARELY_CHANGED_SAYS if fold else "",
            "parts": [part],
        }
        block["anchor"] = ("fold-" if block["fold"] else "part-") + slugify(
            block["heading"]
        )
        if page == settings_store.EMAIL and heading == settings_store.MESSAGE_WORDING:
            # The rules every message keeps, said once under the heading.
            block["lead"] = settings_store.MESSAGE_WORDING_SAYS
            # Subject then body, as the layout lists them.
            for subject, body in zip(mine[::2], mine[1::2], strict=True):
                pair = [subject, body]
                part["messages"].append(
                    {
                        "name": subject["name"].rsplit(":", 1)[0],
                        "anchor": "msg-" + subject["key"].removesuffix("_subject"),
                        "changed": any(row["changed"] for row in pair),
                        "waiting": any(row["waiting"] for row in pair),
                        "rows": pair,
                    }
                )
            part["rows"] = []
        blocks.append(block)

    for block in blocks:
        inside = [
            row
            for part in block["parts"]
            for row in part["rows"]
            + [row for message in part["messages"] for row in message["rows"]]
        ]
        block["open"] = any(row["waiting"] for row in inside)
        messages = [m for part in block["parts"] for m in part["messages"]]
        if messages:
            changed = sum(1 for message in messages if message["changed"])
            waiting = sum(1 for message in messages if message["waiting"])
            block["says"] = (
                f"{len(messages)} messages, "
                + (f"{changed} changed" if changed else "all in the default wording")
                + (f", {waiting} waiting in the tray" if waiting else "")
            )
        elif block["fold"] and page == settings_store.EMAIL:
            block["says"] = f"{len(inside)} settings"
        elif block["fold"]:
            block["brief"] = _count_says(inside, "all at default")
            block["says"] = f"{len(inside)} settings, {block['brief']}"
    return blocks


@admins_only
def settings_page(request: HttpRequest, page: str) -> HttpResponse:
    """One settings page: name and help on the left, the control on the right."""
    if page not in dict(settings_store.PAGES):
        return redirect(reverse("panel-settings", args=[settings_store.FEATURES]))

    tray = tray_of(request)
    # The Email page while the server has no mail relay: every row is closed,
    # and the page says why once, in a notice, not under each row (v1.280.0).
    mail_off = False
    if page == settings_store.EMAIL:
        from core import mail

        mail_off = not mail.configured()
    rows = []
    for known in settings_store.page_settings(page):
        waiting = known.key in tray
        because = _greyed_because(known)
        rows.append(
            {
                "key": known.key,
                "name": known.name,
                "group": known.group,
                "kind": known.kind,
                "help": _help(known),
                "when_changed": known.when_changed,
                "unit": known.unit,
                "least": known.least,
                "most": known.most,
                "choices": known.choices,
                "lines": known.lines,
                "value": tray[known.key] if waiting else settings_store.get(known.key),
                "waiting": waiting,
                # Not through shown(): that redacts a content setting to
                # "(changed)", which says nothing about what it starts as.
                "default": (
                    settings_store.shown(known.key, known.default)
                    if not known.content
                    else (known.default or "(empty)")
                ),
                "changed": not settings_store.is_at_default(known.key),
                # Greyed under a toggle that is off, or while mail is not
                # configured: the value is kept and shown, the control is
                # closed, and the row says why.
                "greyed": bool(because),
                "greyed_because": (
                    "" if because == settings_store.MAIL_NOT_SET_UP else because
                ),
                # Every number and a Notification's template offer Reset to
                # default, which puts the default in the field for the tray to
                # carry; the page offers one for all of them at once.
                "resettable": known.kind == settings_store.NUMBER
                or (bool(known.needs_mail) and known.kind == settings_store.TEXT),
                "raw_default": (
                    known.default
                    if known.kind in (settings_store.TEXT, settings_store.NUMBER)
                    else ""
                ),
            }
        )

    # The AI assistant page shows the engine's token as set or missing and
    # nothing more: it lives in a file on the server, never in the panel or
    # the database, and changing it is a file change and a restart.
    token = None
    if page == settings_store.ASSISTANT:
        import os

        from core import engine

        token = {
            "set": engine.token_is_set(),
            "file": os.environ.get("LLM_API_TOKEN_FILE", "./secrets/llm_api_token"),
        }

    engine_story = None
    if page == settings_store.ASSISTANT:
        from core import local_engine

        engine_story = local_engine.story()

    # The Email page carries the Test message button, outside the tray, and
    # says whether mail is configured and where the Operator address is.
    email = None
    if page == settings_store.EMAIL:
        from core import mail

        email = {
            "configured": mail.configured(),
            "host": mail.host(),
            "sender": mail.mail_from(),
            "operator": mail.operator_email(),
            "to": request.user.email or mail.operator_email(),
        }

    return render(
        request,
        "panel/settings.html",
        {
            **furniture(request, page),
            "title": dict(settings_store.PAGES)[page],
            "rows": rows,
            # The same rows under the page's headings and folds, which is
            # what the page and its jump list are drawn from.
            "blocks": _blocks(page, rows, mail_off),
            "mail_off": mail_off,
            "token": token,
            # Which engine this office uses and the server command that
            # changes it (ADR 0031): the page says, and runs nothing.
            "engine_story": engine_story,
            "email": email,
            "email_said": request.session.pop("email_said", ""),
            # The Vision page carries the requests waiting for an Admin at
            # the top (Phase 4 chapter 5).
            "vision_requests": (
                _vision_requests() if page == settings_store.VISION else None
            ),
            "vision_said": request.session.pop("vision_said", ""),
            "fixed_rules": FIXED_RULES,
            # The Transcription defaults page opens with what is fixed
            # (ADR 0032): a box that is not a setting.
            "how_transcribed": (
                how_transcribed() if page == settings_store.TRANSCRIPTION else None
            ),
            "directory": _directory_facts() if page == settings_store.SIGN_IN else None,
            # The Appearance page carries the logo, which is a file and not a
            # setting: uploaded and removed at once, outside the tray.
            "appearance": _appearance() if page == settings_store.APPEARANCE else None,
            "appearance_said": request.session.pop("appearance_said", ""),
            "limits_cross_reference": page == settings_store.LIMITS,
        },
    )


@admins_only
@require_POST
def edit(request: HttpRequest, page: str) -> HttpResponse:
    """Put one page's changes in the tray. Nothing is applied here."""
    tray = tray_of(request)
    problems = []

    for known in settings_store.page_settings(page):
        # A closed control is not submitted, and an absent toggle would read
        # as Off: a greyed row is never read back.
        if settings_store.greyed_because(known):
            continue
        if known.kind == settings_store.TOGGLE:
            wanted = known.key in request.POST
        elif known.key not in request.POST:
            continue
        else:
            wanted = request.POST[known.key]

        try:
            wanted = settings_store.check(known.key, wanted)
        except ValueError as refusal:
            problems.append(str(refusal))
            continue

        if wanted == settings_store.get(known.key):
            tray.pop(known.key, None)
        else:
            tray[known.key] = wanted

    request.session[TRAY] = tray
    request.session[TRAY_NOTE] = request.POST.get("note", "")
    for problem in problems:
        _tell(request, problem)
    return redirect(reverse("panel-settings", args=[page]))


@admins_only
@require_POST
def apply(request: HttpRequest) -> HttpResponse:
    """Write every waiting change in one step, one audit row each."""
    tray = tray_of(request)
    note = request.POST.get("note", request.session.get(TRAY_NOTE, ""))

    # The one rule that spans two settings is judged on the whole tray before
    # anything is written, so a pair that is wrong together is refused
    # together and nothing is half applied.
    try:
        settings_store.check_together(tray)
    except ValueError as problem:
        _tell(request, f"Nothing was applied. {problem}")
        return redirect(request.POST.get("back") or reverse("panel"))

    for key, wanted in tray.items():
        known = settings_store.definition(key)
        was = settings_store.shown(key)
        settings_store.set_to(key, wanted)
        audit.write(
            audit.Category.ADMIN,
            "Setting changed",
            actor=request.user,
            request=request,
            object_type="setting",
            object_id=key,
            object_label=known.name,
            # A Vocabulary is content, so its row says only that it changed.
            was=was,
            now=settings_store.shown(key),
            note=note,
        )
        log.info("%s changed %s", request.user.username, known.name)

    request.session[TRAY] = {}
    request.session[TRAY_NOTE] = ""
    _tell(request, f"{len(tray)} setting{'' if len(tray) == 1 else 's'} applied.")
    return redirect(request.POST.get("back") or reverse("panel"))


@admins_only
@require_POST
def cancel_all(request: HttpRequest) -> HttpResponse:
    """Drop every waiting change."""
    request.session[TRAY] = {}
    request.session[TRAY_NOTE] = ""
    return redirect(request.POST.get("back") or reverse("panel"))


@admins_only
def panel(request: HttpRequest) -> HttpResponse:
    """The panel's front door, which is the Status page."""
    return redirect(reverse("panel-status"))


def _tell(request, message: str) -> None:
    from django.contrib import messages

    messages.info(request, message)


def _directory_facts() -> list[tuple[str, str]]:
    """The eight directory keys, read-only, and never a password's value."""
    import os

    keys = [
        "LDAP_ENABLED",
        "LDAP_SERVER_URI",
        "LDAP_CA_FILE",
        "LDAP_BIND_USER",
        "LDAP_SEARCH_BASE",
        "LDAP_SIGNIN_GROUP",
        "LDAP_ADMIN_GROUP",
    ]
    facts = [(key, os.environ.get(key, "") or "not set") for key in keys]
    password = os.environ.get("LDAP_BIND_PASSWORD_FILE", "")
    facts.append(
        (
            "LDAP_BIND_PASSWORD_FILE",
            f"{password} (set)" if _file_has_something(password) else "missing",
        )
    )
    return facts


def _file_has_something(path: str) -> bool:
    from pathlib import Path

    try:
        return bool(path) and Path(path).is_file() and Path(path).stat().st_size > 0
    except OSError:
        return False


# Vision requests (Phase 4 chapter 5) -----------------------------------------------


def _new_reports() -> int:
    from core import reports

    return reports.new_count()


def _requests_waiting() -> int:
    from core import vision

    try:
        return vision.requests_waiting().count()
    except Exception:  # noqa: BLE001 - the rail is drawn before the tables exist
        return 0


def _vision_requests() -> list[dict]:
    from core import vision

    rows = []
    for one in vision.requests_waiting():
        rows.append(
            {
                "id": str(one.pk),
                "who": one.asked_by.shown_name,
                "what": one.what,
                "case_id": str(one.case_id),
                "when": timezone.localtime(one.asked_at).strftime("%d %b %H:%M"),
                "about": vision.estimate_words(one.transcripts()),
                "why": one.why,
            }
        )
    return rows


@admins_only
@require_POST
def vision_request(request: HttpRequest, request_id) -> HttpResponse:
    """Allow or decline one request, with an optional line back."""
    from core import vision

    found = vision.VisionRequest.objects.filter(
        pk=request_id, state=vision.VisionRequest.WAITING
    ).first()
    if found is None:
        request.session["vision_said"] = "That request was already decided."
        return redirect(reverse("panel-settings", args=[settings_store.VISION]))
    line = request.POST.get("line", "")
    if request.POST.get("action") == "allow":
        count = vision.allow(found, by=request.user, line=line)
        request.session["vision_said"] = (
            f"Allowed: {count} video{'' if count == 1 else 's'} enriching now."
        )
    else:
        vision.decline(found, by=request.user, line=line)
        request.session["vision_said"] = "Declined; the asker sees it on the case page."
    return redirect(reverse("panel-settings", args=[settings_store.VISION]))

"""Mail: the app's one way out by email (Phase 2, Email notifications).

Plain text over the office's relay, and nothing else. Four kinds of
Notification to people (the Retention digest, a Case shared with them, a Case
handed to them, a Batch finished) and Operator mail to one IT mailbox. Mail
announces and never acts: nothing waits for a message, deletion least of all,
and a person without an Email address loses the message and nothing else.

A message says what an audit row may: names of Cases and Recordings, counts,
dates, display names, one link. Never content. The never-logged list is the
never-mailed list.

Every message is one background task on the worker, tried three times within
thirty minutes (at once, after 5 minutes, after 25), then dropped with an
"Email failed" row. The digest simply comes again the next night; the other
kinds are not resent, because the app's pages are the record.
"""

from __future__ import annotations

import logging
import os
import smtplib
import string
from email.message import EmailMessage
from email.utils import formataddr, make_msgid
from pathlib import Path

from django.db import models
from django.utils import timezone

from core import audit, settings_store

log = logging.getLogger(__name__)

# The kinds, as the audit rows and the Status page name them.
DIGEST = "retention_digest"
SHARED = "case_shared"
HANDED = "case_handed"
BATCH = "batch_finished"
VISION_DONE = "vision_done"
VISION_REQUEST = "vision_requested"
VISION_ALLOWED = "vision_allowed"
DICTATION = "dictation_sent"
PRESERVATION = "preservation_copy"
OPERATOR = "operator"
TEST = "test"

# The reason classes when the relay will not take a message.
SMTP_UNREACHABLE = "smtp_unreachable"
SMTP_REFUSED = "smtp_refused"
SMTP_AUTH_FAILED = "smtp_auth_failed"

TIMEOUT_SECONDS = 20
TRIES = 3
# Minutes before the second and the third try: at once, then 5, then 25.
WAITS = (5, 20)

# The four Notifications' templates: their setting keys, their placeholders,
# and the defaults the chapter fixes. The blocks ({cases}, {shared},
# {failed_list}) and the footer are the app's own lines.
TEMPLATES = {
    DIGEST: {
        "subject_key": "digest_subject",
        "body_key": "digest_body",
        "placeholders": {"name", "cases", "shared", "dictations", "copies", "link"},
        "subject": "Gideon Transcribe: cases deleting soon",
        "body": (
            "Hello {name},\n"
            "\n"
            "These cases delete unless someone uses them:\n"
            "{cases}\n"
            "\n"
            "{shared}\n"
            "\n"
            "{dictations}\n"
            "\n"
            "{copies}\n"
            "\n"
            "Open a case, or press Keep on the Cases page, to start its clock "
            "over: {link}\n"
        ),
    },
    # A deleted Case's Preservation copy, to its owners (Phase 14 chapter 3).
    # The app writes the four blocks; the frame is an Admin's to edit.
    PRESERVATION: {
        "subject_key": "preservation_subject",
        "body_key": "preservation_body",
        "placeholders": {"name", "case", "happened", "copy", "owners", "link"},
        "subject": 'Gideon Transcribe: save the Preservation copy of "{case}"',
        "body": ("Hello {name},\n\n{happened}\n\n{copy}\n\n{owners}\n\n{link}\n"),
    },
    DICTATION: {
        "subject_key": "dictation_subject",
        "body_key": "dictation_body",
        "placeholders": {"name", "by", "title", "link"},
        "subject": "Gideon Transcribe: {by} sent you a recording",
        "body": (
            "Hello {name},\n"
            "\n"
            '{by} sent you the recording "{title}". It is under Sent to you on '
            "your My recordings page.\n"
            "\n"
            "Open it: {link}\n"
        ),
    },
    SHARED: {
        "subject_key": "shared_subject",
        "body_key": "shared_body",
        "placeholders": {"name", "owner", "case", "link"},
        "subject": 'Gideon Transcribe: {owner} shared the case "{case}" with you',
        "body": (
            "Hello {name},\n"
            "\n"
            '{owner} shared the case "{case}" with you. You can do everything in '
            "it except share, rename, transfer, or delete it; recordings you add "
            "count against {owner}'s space.\n"
            "\n"
            "Open it: {link}\n"
        ),
    },
    HANDED: {
        "subject_key": "handed_subject",
        "body_key": "handed_body",
        "placeholders": {"name", "by", "case", "days", "link"},
        "subject": 'Gideon Transcribe: the case "{case}" is now yours',
        "body": (
            "Hello {name},\n"
            "\n"
            '{by} handed you the case "{case}". It deletes in {days} days unless '
            "used, so open it to start its clock over.\n"
            "\n"
            "Open it: {link}\n"
        ),
    },
    BATCH: {
        "subject_key": "batch_subject",
        "body_key": "batch_body",
        "placeholders": {
            "name",
            "count",
            "done",
            "failed",
            "failed_list",
            "prepared",
            "where",
            "time",
            "link",
        },
        "subject": (
            "Gideon Transcribe: your batch has finished ({done} done, {failed} failed)"
        ),
        "body": (
            "Hello {name},\n"
            "\n"
            "Your batch of {count} recordings finished at {time}: {done} "
            "transcribed, {failed} failed.\n"
            "\n"
            "{failed_list}\n"
            "\n"
            "{prepared}\n"
            "\n"
            "The recordings are {where}.\n"
            "\n"
            "Open them: {link}\n"
        ),
    },
    VISION_DONE: {
        "subject_key": "vision_done_subject",
        "body_key": "vision_done_body",
        "placeholders": {"name", "count", "failed", "where", "time", "link"},
        "subject": "Gideon Transcribe: {count} enriched with vision in {where}",
        "body": (
            "Hello {name},\n"
            "\n"
            "Enriched with vision: {count} in {where}, ready for summaries "
            "and chat, at {time}.\n"
            "\n"
            "{failed}\n"
            "\n"
            "Open them: {link}\n"
        ),
    },
    VISION_REQUEST: {
        "subject_key": "vision_request_subject",
        "body_key": "vision_request_body",
        "placeholders": {"name", "who", "what", "about", "why", "link"},
        "subject": "Gideon Transcribe: {who} asks for vision now on {what}",
        "body": (
            "Hello {name},\n"
            "\n"
            "{who} asks for vision now on {what}, {about} of engine time "
            "by day.\n"
            "\n"
            "{why}\n"
            "\n"
            "Allow or decline it in the Panel: {link}\n"
        ),
    },
    VISION_ALLOWED: {
        "subject_key": "vision_allowed_subject",
        "body_key": "vision_allowed_body",
        "placeholders": {"name", "what", "about", "by", "link"},
        "subject": "Gideon Transcribe: vision is running now on {what}",
        "body": (
            "Hello {name},\n"
            "\n"
            "{by} allowed your request: vision is running now on {what}, "
            "{about}. You get another message when it is done.\n"
            "\n"
            "Open it: {link}\n"
        ),
    },
}


class MailStatus(models.Model):
    """One row: what the Status page's Email line says."""

    last_sent_at = models.DateTimeField(null=True, blank=True)
    last_sent_kind = models.CharField(max_length=40, blank=True, default="")
    last_failed_at = models.DateTimeField(null=True, blank=True)
    last_failed_reason = models.CharField(max_length=40, blank=True, default="")
    # Whether the most recent try, sent or failed, failed: the line is red then.
    last_try_failed = models.BooleanField(default=False)

    @classmethod
    def the_one(cls) -> MailStatus:
        row, _ = cls.objects.get_or_create(pk=1)
        return row


class MailFailure(Exception):
    """The relay would not take the message, with the reason class."""

    def __init__(self, reason_class: str, detail: str = ""):
        super().__init__(detail or reason_class)
        self.reason_class = reason_class
        self.detail = detail


# The environment ------------------------------------------------------------------


def _env(key: str, default: str = "") -> str:
    return (os.environ.get(key) or default).strip()


def host() -> str:
    return _env("SMTP_HOST")


def port() -> int:
    try:
        return int(_env("SMTP_PORT", "25"))
    except ValueError:
        return 25


def starttls_mode() -> str:
    """auto, always, or never; anything else reads as auto."""
    mode = _env("SMTP_STARTTLS", "auto").lower()
    return mode if mode in ("auto", "always", "never") else "auto"


def user() -> str:
    return _env("SMTP_USER")


def password() -> str:
    path = _env("SMTP_PASSWORD_FILE")
    if not path:
        return ""
    try:
        with open(path, encoding="utf-8") as file:
            return file.read().strip()
    except OSError:
        return ""


def mail_from() -> str:
    return _env("MAIL_FROM")


def operator_email() -> str:
    return _env("OPERATOR_EMAIL")


def configured() -> bool:
    """Whether the app can send mail at all: a relay and a sender are named."""
    return bool(host()) and bool(mail_from())


def notifications_on() -> bool:
    """Whether mail to people goes: configured, and the Admin switch On."""
    return configured() and bool(settings_store.get("email_notifications"))


def batch_mail_on() -> bool:
    """Whether the Upload page offers its tick at all."""
    return notifications_on() and bool(settings_store.get("batch_finished_emails"))


def app_url(path: str = "/") -> str:
    """The app's address, as the links and the footer print it."""
    hostname = _env("APP_HOSTNAME", "localhost")
    https_port = _env("HTTPS_PORT", "8443")
    port_part = "" if https_port == "443" else f":{https_port}"
    return f"https://{hostname}{port_part}{path}"


def footer() -> str:
    replies = operator_email()
    line = f"Sent automatically by Gideon Transcribe ({app_url()})."
    if replies:
        line += f" Replies go to {replies}."
    return line


# The templates -------------------------------------------------------------------


def placeholders_in(text: str) -> set[str]:
    """The {names} a template uses; anything else in braces is left alone."""
    found = set()
    for _, name, _, _ in string.Formatter().parse(text):
        if name:
            found.add(name.split(".")[0].split("[")[0])
    return found


def check_template(kind: str, text: str) -> str:
    """Why a template cannot be applied, or "" when it can.

    Apply refuses a placeholder the kind does not have, as the chapter says.
    It does not refuse an omitted one: an office may drop a line it does not
    want, and a message with fewer facts is still a true message.
    """
    allowed = TEMPLATES[kind]["placeholders"]
    strange = sorted(placeholders_in(text) - allowed)
    if strange:
        which = ", ".join("{" + one + "}" for one in strange)
        return f"This message has no placeholder {which}."
    return ""


def template_kind_of(key: str) -> str:
    """Which kind a template setting belongs to, or "" for any other setting."""
    for kind, told in TEMPLATES.items():
        if key in (told["subject_key"], told["body_key"]):
            return kind
    return ""


class _Filled(dict):
    """Leaves an unknown placeholder as it was rather than failing the message."""

    def __missing__(self, key):
        return "{" + key + "}"


def _fill(text: str, values: dict) -> str:
    return string.Formatter().vformat(text, (), _Filled(values))


def _collapse(text: str) -> str:
    """An empty block leaves no blank paragraph behind it."""
    lines = text.split("\n")
    out: list[str] = []
    for line in lines:
        if not line.strip() and out and not out[-1].strip():
            continue
        out.append(line)
    return "\n".join(out).strip("\n") + "\n"


def render(kind: str, **values) -> tuple[str, str]:
    """The subject and the body of one message, footer included.

    The templates are the settings; the blocks come in through `values` as
    the app built them. A template an Admin has emptied falls back to the
    default, so no message ever goes out blank.
    """
    told = TEMPLATES[kind]
    subject = (settings_store.get(told["subject_key"]) or told["subject"]).strip()
    body = settings_store.get(told["body_key"]) or told["body"]
    subject = " ".join(_fill(subject, values).split())
    body = _collapse(_fill(body, values)) + "\n" + footer() + "\n"
    return subject, body


def with_footer(body: str) -> str:
    """A fixed-wording message (Operator mail, the test) gets the footer too."""
    return _collapse(body) + "\n" + footer() + "\n"


# Sending -----------------------------------------------------------------------------


def build(to_address: str, subject: str, body: str, attachment=None) -> EmailMessage:
    """One plain-text message, marked automatic so nothing auto-replies to it.

    `attachment` is one (filename, bytes) pair or a list of them, for the one
    kind of message that carries files: a recording sent to a colleague, its
    memo or summary and the recording itself, when the office has turned
    that on.
    """
    message = EmailMessage()
    message["From"] = formataddr(("Gideon Transcribe", mail_from()))
    message["To"] = to_address
    message["Subject"] = subject
    message["Date"] = timezone.now()
    message["Message-ID"] = make_msgid(domain=mail_from().rsplit("@", 1)[-1] or None)
    if operator_email():
        message["Reply-To"] = operator_email()
    # RFC 3834 for everybody, and the header Exchange reads, so that
    # out-of-office replies and vacation responders stay quiet.
    message["Auto-Submitted"] = "auto-generated"
    message["X-Auto-Response-Suppress"] = "All"
    message["Precedence"] = "bulk"
    message.set_content(body)
    files = (
        attachment
        if isinstance(attachment, list)
        else ([attachment] if attachment else [])
    )
    for filename, data in files:
        maintype, subtype = _mime_of(filename)
        message.add_attachment(
            data, maintype=maintype, subtype=subtype, filename=filename
        )
    return message


def _mime_of(filename: str) -> tuple[str, str]:
    """The type a file is sent as, from its ending: a Word file, a recording,
    or a Preservation copy's zip."""
    ending = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    return {
        "docx": (
            "application",
            "vnd.openxmlformats-officedocument.wordprocessingml.document",
        ),
        "m4a": ("audio", "mp4"),
        "mp4": ("video", "mp4"),
        "webm": ("audio", "webm"),
        "mp3": ("audio", "mpeg"),
        "wav": ("audio", "wav"),
        "zip": ("application", "zip"),
    }.get(ending, ("application", "octet-stream"))


def deliver(to_address: str, subject: str, body: str, attachment=None) -> str:
    """Hand one message to the relay, now, and return the relay's reply.

    Raises MailFailure with the reason class when the relay will not take it.
    The three SMTP steps are taken one at a time so the reply to the last is
    the relay's own words, which the test message shows on the page.
    """
    if not configured():
        raise MailFailure(SMTP_UNREACHABLE, "mail is not configured")
    message = build(to_address, subject, body, attachment)
    try:
        with smtplib.SMTP(host(), port(), timeout=TIMEOUT_SECONDS) as relay:
            relay.ehlo()
            offers_tls = relay.has_extn("starttls")
            mode = starttls_mode()
            if mode == "always" or (mode == "auto" and offers_tls):
                if not offers_tls:
                    raise MailFailure(
                        SMTP_UNREACHABLE, "the relay offers no TLS and always was asked"
                    )
                relay.starttls()
                relay.ehlo()
            elif password() and mode == "auto":
                raise MailFailure(
                    SMTP_AUTH_FAILED, "the relay offered no TLS while a password is set"
                )
            if password():
                relay.login(user() or mail_from(), password())
            code, words = relay.mail(mail_from())
            if code not in (250, 251):
                raise MailFailure(
                    SMTP_REFUSED, f"sender refused: {code} {_text(words)}"
                )
            code, words = relay.rcpt(to_address)
            if code not in (250, 251):
                raise MailFailure(
                    SMTP_REFUSED, f"recipient refused: {code} {_text(words)}"
                )
            code, words = relay.data(message.as_bytes())
            if code != 250:
                raise MailFailure(
                    SMTP_REFUSED, f"message refused: {code} {_text(words)}"
                )
            return f"{code} {_text(words)}"
    except MailFailure:
        raise
    except smtplib.SMTPAuthenticationError as why:
        raise MailFailure(SMTP_AUTH_FAILED, _text(why.smtp_error)) from why
    except (
        smtplib.SMTPRecipientsRefused,
        smtplib.SMTPSenderRefused,
        smtplib.SMTPDataError,
        smtplib.SMTPResponseException,
    ) as why:
        raise MailFailure(SMTP_REFUSED, str(why)[:200]) from why
    except (smtplib.SMTPException, OSError) as why:
        raise MailFailure(SMTP_UNREACHABLE, str(why)[:200]) from why


def _text(words) -> str:
    if isinstance(words, bytes):
        return words.decode("utf-8", "replace").strip()
    return str(words).strip()


# The queue: one task per message, three tries --------------------------------------


def send_to_person(
    kind: str,
    person,
    subject: str,
    body: str,
    *,
    object_type: str = "",
    object_id: str = "",
    object_label: str = "",
    **details,
) -> bool:
    """Queue one Notification to a person, when it may go.

    Nothing is queued and nothing is written while mail to people is Off,
    while the person has no Email address, or while they are Deactivated or
    Blocked: the pages are the record, and they lose nothing else.
    """
    if not notifications_on():
        return False
    if not person.email or not person.is_active:
        return False
    _queue(
        kind,
        person.email,
        person.username,
        subject,
        body,
        object_type=object_type,
        object_id=str(object_id),
        object_label=object_label,
        details=details,
    )
    return True


def send_to_operator(kind: str, subject: str, body: str, **details) -> bool:
    """Queue one message to the Operator address, which obeys `.env` alone."""
    if not configured() or not operator_email():
        return False
    _queue(
        kind,
        operator_email(),
        "operator",
        subject,
        with_footer(body),
        object_type="",
        object_id="",
        object_label="",
        details=details,
    )
    return True


def _queue(kind, to_address, recipient, subject, body, **fields) -> None:
    from core.deferring import after_commit
    from core.tasks import send_email

    after_commit(
        lambda: send_email.defer(
            kind=kind,
            to_address=to_address,
            recipient=recipient,
            subject=subject,
            body=body,
            tries=1,
            **fields,
        )
    )


def attempt(
    *,
    kind: str,
    to_address: str,
    recipient: str,
    subject: str,
    body: str,
    tries: int,
    object_type: str = "",
    object_id: str = "",
    object_label: str = "",
    details: dict | None = None,
) -> str | None:
    """One try. Returns the wait in minutes before the next, or None when done.

    Done is either sent, with its row, or failed for the last time, with its
    row and the Status page's red line. The recipient in the row is a
    username or "operator", never an address.
    """
    details = details or {}
    status = MailStatus.the_one()
    attachment = None
    if details.get("attach_memo"):
        # The attachments, built now: the memo or summary as it stands when
        # the mail goes, and the recording itself when it fits the office's
        # limit. A recording left out for size is said so in the body.
        files, left_out = _attachments_for(details.get("attach_memo"))
        attachment = files
        if left_out:
            body = body.replace(
                "\nSent automatically by",
                f"\n{left_out}\n\nSent automatically by",
                1,
            )
        details = {key: value for key, value in details.items() if key != "attach_memo"}
        details["attached"] = bool(files)
        details["files"] = [name for name, _ in files]
    if "attach_copy" in details:
        # A Preservation copy's zip (Phase 14 chapter 3), read now: whether
        # it may be attached was decided when the message was written. A
        # file that has since gone (removed, or its days up) is said so.
        path = Path(details.get("attach_copy") or "")
        name = details.get("attach_name") or "preservation copy.zip"
        details = {
            key: value
            for key, value in details.items()
            if key not in ("attach_copy", "attach_name")
        }
        if path.is_file():
            attachment = [(name, path.read_bytes())]
        else:
            body = body.replace(
                "\nSent automatically by",
                "\nThe file is no longer there to attach; the copy has been "
                "removed.\n\nSent automatically by",
                1,
            )
        details["attached"] = bool(attachment)
    try:
        reply = deliver(to_address, subject, body, attachment)
    except MailFailure as why:
        if tries < TRIES:
            log.info(
                "mail (%s) to %s failed on try %d (%s); trying again",
                kind,
                recipient,
                tries,
                why.reason_class,
            )
            return WAITS[tries - 1]
        audit.write(
            audit.Category.EMAIL,
            "Email failed",
            system="mailer",
            outcome=audit.Outcome.FAILURE,
            reason_class=why.reason_class,
            object_type=object_type,
            object_id=object_id,
            object_label=object_label,
            kind=kind,
            recipient=recipient,
            tries=tries,
            **details,
        )
        status.last_failed_at = timezone.now()
        status.last_failed_reason = why.reason_class
        status.last_try_failed = True
        status.save()
        log.warning("mail (%s) to %s dropped after %d tries", kind, recipient, tries)
        return None
    audit.write(
        audit.Category.EMAIL,
        "Email sent",
        system="mailer",
        object_type=object_type,
        object_id=object_id,
        object_label=object_label,
        kind=kind,
        recipient=recipient,
        **details,
    )
    status.last_sent_at = timezone.now()
    status.last_sent_kind = kind
    status.last_try_failed = False
    status.save()
    log.info("mail (%s) to %s accepted: %s", kind, recipient, reply)
    return None


def _attachments_for(recording_id) -> tuple[list, str]:
    """The files a sent recording's mail carries, and the line for one left out.

    The memo or summary as a Word file when there is one; the recording's
    playback copy (its original when there is none yet) when it is no larger
    than the office's limit, else a line saying so.
    """
    from core.recordings import Recording

    files: list = []
    recording = Recording.objects.filter(pk=recording_id).first()
    if recording is None:
        return files, ""
    memo = _memo_file(recording_id)
    if memo is not None:
        files.append(memo)
    path = recording.playback_path() or (
        recording.original_path if recording.original_path.exists() else None
    )
    if path is None or not path.exists():
        return files, ""
    limit = int(settings_store.get("attachment_most_mb") or 20) * 1024 * 1024
    size = path.stat().st_size
    if size > limit:
        return files, (
            f"The recording itself ({size / 1024 / 1024:.0f} MB) is too large to "
            f"attach (the office's limit is {limit // 1024 // 1024} MB); the link "
            "above opens it."
        )
    stem = "".join(ch for ch in recording.title if ch.isalnum() or ch in " -_")[:80]
    files.append((f"{stem.strip() or 'Recording'}{path.suffix}", path.read_bytes()))
    return files, ""


def _memo_file(recording_id) -> tuple | None:
    """A dictation's Memo as a Word file, or None when there is no Memo yet."""
    from core import dictation, exports
    from core.recordings import Recording

    recording = Recording.objects.filter(pk=recording_id).first()
    if recording is None:
        return None
    memo = dictation.memo_of(recording)
    if memo is None or not memo.text:
        return None
    name = "".join(ch for ch in recording.title if ch.isalnum() or ch in " -_")[:80]
    return (
        f"{name.strip() or 'Dictation'} - memo.docx",
        exports.summary_word(memo, "mail"),
    )


# The test message -----------------------------------------------------------------


TEST_SUBJECT = "Gideon Transcribe: test message"
TEST_BODY = (
    "This is a test message from Gideon Transcribe. If it reached you, the "
    "relay takes mail from the app's server and lets its sender address "
    "through. Nothing else was checked, and nothing needs doing."
)


def send_test(to_address: str, actor=None, request=None) -> str:
    """The test message, sent within the request so its reply can be shown.

    One try, no queue: an Admin pressing the button wants the relay's own
    words now, not a row half an hour later. The row records the address and
    the reply, or the reason class when the relay would not take it.
    """
    try:
        reply = deliver(to_address, TEST_SUBJECT, with_footer(TEST_BODY))
    except MailFailure as why:
        audit.write(
            audit.Category.EMAIL,
            "Test email sent",
            actor=actor,
            system=None if actor is not None else "check",
            outcome=audit.Outcome.FAILURE,
            reason_class=why.reason_class,
            request=request,
            recipient_address=to_address,
            reply=why.detail[:200],
        )
        raise
    audit.write(
        audit.Category.EMAIL,
        "Test email sent",
        actor=actor,
        system=None if actor is not None else "check",
        request=request,
        recipient_address=to_address,
        reply=reply[:200],
    )
    status = MailStatus.the_one()
    status.last_sent_at = timezone.now()
    status.last_sent_kind = TEST
    status.last_try_failed = False
    status.save()
    return reply


# The Status page ------------------------------------------------------------------


def people_without_email() -> int:
    from core.models import User

    return User.objects.filter(
        deactivated_at__isnull=True, blocked_at__isnull=True, email=""
    ).count()


KIND_WORDS = {
    DIGEST: "retention digest",
    DICTATION: "recording sent",
    PRESERVATION: "preservation copy kept",
    SHARED: "case shared",
    HANDED: "case handed over",
    BATCH: "batch finished",
    VISION_DONE: "vision done",
    VISION_REQUEST: "vision requested",
    VISION_ALLOWED: "vision allowed",
    OPERATOR: "operator",
    TEST: "test message",
}

REASON_WORDS = {
    SMTP_UNREACHABLE: "the relay could not be reached",
    SMTP_REFUSED: "the relay refused the message",
    SMTP_AUTH_FAILED: "the relay refused the password",
}


def status_for_the_panel() -> dict:
    """The Email line: not configured, or last sent and last failure."""
    if not configured():
        return {
            "colour": "plain",
            "says": "not configured",
            "without_email": people_without_email(),
        }
    row = MailStatus.the_one()
    parts = []
    if row.last_sent_at:
        when = timezone.localtime(row.last_sent_at).strftime("%a %H:%M")
        kind = KIND_WORDS.get(row.last_sent_kind, row.last_sent_kind)
        parts.append(f"last sent {when} ({kind})")
    else:
        parts.append("nothing sent yet")
    if row.last_failed_at:
        when = timezone.localtime(row.last_failed_at).strftime("%a %H:%M")
        why = REASON_WORDS.get(row.last_failed_reason, row.last_failed_reason)
        parts.append(f"last failure {when} ({why})")
    return {
        "colour": "red" if row.last_try_failed else "plain",
        "says": "; ".join(parts),
        "without_email": people_without_email(),
    }


# The kinds: what each message says, and when it goes --------------------------------
#
# Each builder fills a template with the app's own blocks and queues the
# message when it may go. None of them is ever waited on.


def _when(moment) -> str:
    """A time in office time, as a message prints it."""
    return timezone.localtime(moment).strftime("%d %B %Y %H:%M")


def _digest_line(line: dict) -> str:
    """One Case's line in the digest: the number the Cases page shows."""
    left = line["days_left"]
    days = f"{left} day{'' if left == 1 else 's'}"
    return f"deletes in {days} unless used"


def _copies_block(told: dict) -> str:
    """The digest's block for Preservation copies (Phase 14 chapter 3): the
    ones not yet saved, every night; and, once, the ones somebody else took."""
    parts = []
    waiting = told.get("waiting") or []
    if waiting:
        parts.append(
            "Preservation copies not yet saved to the client's file:\n"
            + "\n".join(
                f"- {one['case']}: kept until {one['until']:%d %B %Y} "
                f"({one['days_left']} day{'' if one['days_left'] == 1 else 's'} left"
                + ("; the case is in the Recycle bin" if one.get("in_bin") else "")
                + ")"
                for one in waiting
            )
            + f"\nDownload them from Archived: {app_url('/cases/archived')}"
        )
    done = told.get("done") or []
    if done:
        parts.append(
            "Preservation copies saved by someone else:\n"
            + "\n".join(
                f"- {one['case']}: {one['how']} by {one['by']} on "
                f"{one['when']:%d %B %Y}. Nothing more for you to do."
                for one in done
            )
        )
    return "\n\n".join(parts)


def preservation_copy(
    people: list,
    *,
    case_id,
    case_name: str,
    owner_name: str,
    happened: str,
    download: str,
    saved: str,
    until,
    path,
    filename: str,
    size_bytes: int,
) -> int:
    """ "Preservation copy kept", to each of a copy's owners (Phase 14 chapter 3).

    The file goes with it only when the office has turned that on, the
    message goes to one person, and the zip fits the office's limit: a file
    in two mailboxes is a file nobody can know was saved once. With nobody
    to tell, the Operator address is told the Case's name, never the file.
    """
    if not settings_store.get("preservation_mail"):
        return 0
    to = [one for one in people if one is not None and one.is_active and one.email]
    if not to:
        send_to_operator(
            OPERATOR,
            "Gideon Transcribe: a Preservation copy with nobody to tell",
            f'The case "{case_name}" (owner: {owner_name}) was deleted and its '
            f"Preservation copy is kept until {until:%d %B %Y}. None of its "
            "owners can be mailed. An Admin can download it from Archived: "
            f"{app_url('/cases/archived')}\n",
            case=case_name,
        )
        return 0
    limit = int(settings_store.get("preservation_attach_most_mb") or 20)
    megabytes = size_bytes / 1024 / 1024
    wanted = bool(settings_store.get("preservation_attach")) and len(to) == 1
    attach = wanted and size_bytes <= limit * 1024 * 1024
    if attach:
        copy_words = (
            "Its Preservation copy is attached: everything made in the case, as "
            "Word documents. Save it to the client's file of record."
        )
        link_words = (
            f"The copy is also kept in the app until {until:%d %B %Y}: {download}\n"
            "\n"
            "Saved it from this message? Press here so you are not reminded: "
            f"{saved}"
        )
    else:
        copy_words = (
            f"Its Preservation copy is {megabytes:.0f} MB, too large to attach "
            f"(the office's limit is {limit} MB). It is to be saved to the "
            "client's file of record."
            if wanted
            else "Its Preservation copy, everything made in the case as Word "
            "documents, is to be saved to the client's file of record."
        )
        link_words = f"Download it, until {until:%d %B %Y}: {download}"
    owners_words = ""
    if len(people) > 1:
        names = [f"{people[0].shown_name} (owner)"] + [
            one.shown_name for one in people[1:]
        ]
        owners_words = (
            f"This went to {', '.join(names[:-1])} and {names[-1]}. Only one of "
            "you needs to save it. Whoever downloads it is recorded, and the "
            "others are told it is done."
        )
    sent = 0
    for person in to:
        subject, body = render(
            PRESERVATION,
            name=person.shown_name,
            case=case_name,
            happened=happened,
            copy=copy_words,
            owners=owners_words,
            link=link_words,
        )
        more = {"attach_copy": str(path), "attach_name": filename} if attach else {}
        if send_to_person(
            PRESERVATION,
            person,
            subject,
            body,
            object_type="case",
            object_id=case_id,
            object_label=case_name,
            recipients=len(to),
            **more,
        ):
            sent += 1
    return sent


def send_digests(
    digests: dict, dictations: dict | None = None, copies: dict | None = None
) -> int:
    """The night's Retention digests, one per person, and the Operator's message.

    `digests` is retention.digests_for_tonight()'s answer: per person, their
    lines, an owner's own and the ones shared with them (marked shared_by);
    `dictations` is dictation.for_tonights_digest()'s, per person. Deactivated
    and Blocked people are never mailed; their own Cases go to the Operator
    address instead, so an Admin can Reassign or Keep.
    """
    from core.models import User

    dictations = dictations or {}
    copies = copies or {}
    sent = 0
    for user_id in set(digests) | set(dictations) | set(copies):
        lines = digests.get(user_id, [])
        person = User.objects.filter(pk=user_id).first()
        if person is None or not person.is_active:
            continue
        own = [one for one in lines if not one.get("shared_by")]
        shared = [one for one in lines if one.get("shared_by")]
        theirs = dictations.get(user_id, [])
        dictation_block = ""
        if theirs:
            dictation_block = "Dictations deleting soon:\n" + "\n".join(
                f"- {one['title']}: {_digest_line(one)}" for one in theirs
            ).replace("unless used", "unless opened")
        cases_block = "\n".join(
            f"- {one['case']}: {_digest_line(one)} (last used "
            f"{timezone.localtime(one['last_used']):%Y-%m-%d}, "
            f"{one['recordings']} recording{'' if one['recordings'] == 1 else 's'})"
            for one in own
        )
        if not own:
            # The editable line above the block introduces it, so an empty
            # block says so rather than leaving the line hanging.
            cases_block = "- (none of your own)"
        shared_block = ""
        if shared:
            shared_block = "Shared with you:\n" + "\n".join(
                f"- {one['case']} (owner: {one['shared_by']}): {_digest_line(one)}"
                for one in shared
            )
        if not own and not shared and theirs:
            cases_block = "- (none)"
        copies_block = _copies_block(copies.get(user_id, {}))
        subject, body = render(
            DIGEST,
            name=person.shown_name,
            cases=cases_block,
            shared=shared_block,
            dictations=dictation_block,
            copies=copies_block,
            link=app_url("/cases"),
        )
        edited = settings_store.get(TEMPLATES[DIGEST]["body_key"]) or ""
        if copies_block and edited and "{copies}" not in edited:
            # An office that edited the digest before this block existed
            # does not lose the reminder: it goes at the foot.
            body = body.replace(
                "\nSent automatically by",
                f"\n{copies_block}\n\nSent automatically by",
                1,
            )
        if send_to_person(
            DIGEST,
            person,
            subject,
            body,
            object_type="digest",
            object_label="digest",
            own=len(own),
            shared=len(shared),
            dictations=len(theirs),
            copies=len(copies.get(user_id, {}).get("waiting") or []),
        ):
            sent += 1
    return sent


def dictation_sent(recording, by, to_whom, attach_memo: bool = False) -> bool:
    """ "Dictation sent", at once, to the colleague; the Memo attached when asked."""
    subject, body = render(
        DICTATION,
        name=to_whom.shown_name,
        by=by.shown_name,
        title=recording.title,
        # My recordings, where the words say it is; "/" has been Home since
        # v1.86.0 (mended in v1.262.0).
        link=app_url("/recordings"),
    )
    return send_to_person(
        DICTATION,
        to_whom,
        subject,
        body,
        object_type="recording",
        object_id=recording.pk,
        object_label=recording.original_filename,
        **({"attach_memo": str(recording.pk)} if attach_memo else {}),
    )


def send_owner_left(lines: list) -> bool:
    """The Operator's nightly message: Cases whose owner has left, deleting soon.

    One line per Case whose owner is Deactivated or Blocked and that is inside
    the warning window: its name, its owner, its days left. Nothing on a
    night with no such Case.
    """
    if not lines:
        return False
    body = (
        "These cases belong to people who can no longer sign in, and they "
        "delete unless somebody uses them. Reassign or Keep them from the "
        'Cases page\'s "Owner deactivated" and "Expiring" filters.\n'
        "\n"
        + "\n".join(
            f"- {one['case']} (owner: {one['owner']}): {_digest_line(one)}"
            for one in lines
        )
        + f"\n\nThe Cases page: {app_url('/cases?who=everyone&owner_deactivated=1')}\n"
    )
    return send_to_operator(
        OPERATOR,
        "Gideon Transcribe: cases whose owner has left are deleting soon",
        body,
        cases=len(lines),
    )


def case_shared(case, person, owner) -> bool:
    """ "Case shared with you", at once, to the new Collaborator."""
    subject, body = render(
        SHARED,
        name=person.shown_name,
        owner=owner.shown_name,
        case=case.name,
        link=app_url(f"/case/{case.pk}"),
    )
    return send_to_person(
        SHARED,
        person,
        subject,
        body,
        object_type="case",
        object_id=case.pk,
        object_label=case.name,
    )


def case_handed(case, by, to_whom, days_left: int) -> bool:
    """ "Case handed to you", at once, to the new owner, on Transfer or Reassign."""
    subject, body = render(
        HANDED,
        name=to_whom.shown_name,
        by=by.shown_name,
        case=case.name,
        days=days_left,
        link=app_url(f"/case/{case.pk}"),
    )
    return send_to_person(
        HANDED,
        to_whom,
        subject,
        body,
        object_type="case",
        object_id=case.pk,
        object_label=case.name,
    )


def batch_finished(batch) -> bool:
    """ "Batch finished", once, when the last Recording in a Batch has ended.

    Only for a Batch whose person ticked the box, and only once: the Batch
    remembers that it was sent. A Batch with nothing left in it (cancelled
    whole) sends nothing.
    """
    from core.jobs import JobState
    from core.recordings import MediaState

    if not batch.email_when_done or batch.mail_sent_at is not None:
        return False
    if not batch.is_finished:
        return False
    recordings = list(batch.recordings.select_related("case").order_by("created"))
    if not recordings:
        return False
    # The videos' preparation (Phase 4 chapter 7) is part of finishing: the
    # mail waits for it, and says how it went.
    if any(_still_preparing(one) for one in recordings):
        return False
    failed_lines = []
    done = 0
    for recording in recordings:
        job = recording.jobs.order_by("-created").first()
        if recording.media_state == MediaState.FAILED:
            why = recording.failure_message or "could not be prepared"
            failed_lines.append(f"- {recording.title}: {why}")
        elif job is not None and job.state == JobState.FAILED:
            failed_lines.append(
                f"- {recording.title}: {job.failure_message or 'transcription failed'}"
            )
        elif job is not None and job.state == JobState.DONE:
            done += 1
    failed = len(failed_lines)
    into = next((one.case for one in recordings if one.case_id), None)
    if into is not None:
        where = f"in the case {into.name}"
        link = app_url(f"/case/{into.pk}")
    else:
        where = "in your recordings until your session ends"
        link = app_url("/recordings")
    subject, body = render(
        BATCH,
        name=batch.user.shown_name,
        count=len(recordings),
        done=done,
        failed=failed,
        failed_list="\n".join(failed_lines),
        prepared=_prepared_and_summaries_line(recordings),
        where=where,
        time=_when(timezone.now()),
        link=link,
    )
    # Claimed by one update (v1.131.0): two recordings of one Batch ending
    # at the same moment on two workers would otherwise both send it.
    from core.recordings import Batch

    now = timezone.now()
    if not Batch.objects.filter(pk=batch.pk, mail_sent_at__isnull=True).update(
        mail_sent_at=now
    ):
        return False
    batch.mail_sent_at = now
    return send_to_person(
        BATCH,
        batch.user,
        subject,
        body,
        object_type="batch",
        object_id=batch.pk,
        object_label=f"{len(recordings)} recordings",
        done=done,
        failed=failed,
    )


def _still_preparing(recording) -> bool:
    transcript = getattr(recording, "transcript", None)
    if transcript is None:
        return False
    if transcript.prepare_state in ("queued", "running"):
        return True
    # The English to follow (ADR 0026, v1.162.0): the mail waits for it as
    # it waits for a video's prepare.
    from core import translation

    return translation.pending(transcript)


def _prepared_and_summaries_line(recordings) -> str:
    """The {prepared} line, and under it the one line about the summaries
    scheduled for tonight (Phase 9 chapter 5), when there are any; and the
    English written from the words as spoken (ADR 0026)."""
    from core import summaries_tonight, translation

    lines = [
        _prepared_line(recordings),
        translation.mail_line(recordings),
        summaries_tonight.mail_line(recordings),
    ]
    return "\n".join(one for one in lines if one)


def _prepared_line(recordings) -> str:
    """How the videos' vision went, for the Batch's mail; nothing without them.
    Under a schedule (chapter 5) the line says what will happen and that a
    second message follows."""
    from core import assistant, vision

    if vision.scheduled():
        videos = [
            one
            for one in recordings
            if one.vision_wanted and one.case_id is not None and vision.eligible(one)
        ]
        if not videos:
            return ""
        count = f"{len(videos)} video{'' if len(videos) == 1 else 's'}"
        if vision.position() == vision.OVERNIGHT:
            return (
                f"The {count} are enriched with vision tonight; you will get a "
                "second message when that is done."
            )
        return (
            f"The {count} are enriched with vision when an Admin allows it; you "
            "will get a second message when that is done."
        )

    prepared = 0
    failed = 0
    seconds = 0.0
    for recording in recordings:
        transcript = getattr(recording, "transcript", None)
        if transcript is None:
            continue
        if transcript.prepare_state == assistant.DONE:
            prepared += 1
            if transcript.prepare_started and transcript.prepared_at:
                seconds += (
                    transcript.prepared_at - transcript.prepare_started
                ).total_seconds()
        elif transcript.prepare_state == assistant.FAILED:
            failed += 1
    if not prepared and not failed:
        return ""
    line = (
        f"{prepared} video{'' if prepared == 1 else 's'} prepared for summaries "
        f"and chat"
    )
    if seconds:
        line += f" in {assistant.about(int(seconds)).replace('about ', '')}"
    if failed:
        line += f"; {failed} could not be prepared"
    return line + "."


def note_batch_progress(recording) -> None:
    """Called wherever a Recording ends: the Batch may have finished with it."""
    try:
        batch = recording.batch
    except Exception:  # noqa: BLE001 - a Recording with no Batch has no mail
        return
    if batch is None or not batch.email_when_done or batch.mail_sent_at:
        return
    batch_finished(batch)


# The Backup chapter's four Operator messages --------------------------------------


def backup_failed(step: str, reason: str, why: str = "") -> bool:
    """`why` is one of the fixed sentences of backups.CAUSES, when the store
    would not open (v1.278.0); it names nothing of the office's."""
    return send_to_operator(
        OPERATOR,
        "Gideon Transcribe: last night's backup failed",
        (
            f'The backup did not complete. It stopped at the step "{step}" '
            f"({reason}).\n" + (f"What stopped it: {why}.\n" if why else "") + "\n"
            "Nothing was lost: the app is running as before, and the last "
            "good Snapshot is still in the store. Run ./transcribe backup on "
            "the server to try again and see what it says, and check the "
            "Status page's Backup line.\n"
        ),
        about="backup_failed",
        step=step,
        reason=reason,
    )


def backup_overdue(last_good) -> bool:
    when = _when(last_good) if last_good else "never"
    return send_to_operator(
        OPERATOR,
        "Gideon Transcribe: no successful backup in 26 hours",
        (
            f"The last successful Snapshot was at {when}. The nightly backup "
            "has not completed since.\n"
            "\n"
            "Run ./transcribe backup on the server to see what stops it. This "
            "message comes once a day until a Snapshot succeeds.\n"
        ),
        about="backup_overdue",
    )


def drill_failed(step: str, why: str = "") -> bool:
    return send_to_operator(
        OPERATOR,
        "Gideon Transcribe: the restore drill failed",
        (
            f'The monthly restore drill stopped at the step "{step}".\n'
            + (f"What stopped it: {why}.\n" if why else "")
            + "\n"
            "The backups may still be sound; the drill is what proves it. Run "
            "./transcribe restore-drill on the server to see what it says.\n"
        ),
        about="drill_failed",
        step=step,
    )


def drill_overdue(last_drill) -> bool:
    return send_to_operator(
        OPERATOR,
        "Gideon Transcribe: the restore drill is overdue",
        (
            f"The last restore drill ran at {_when(last_drill)}, more than a "
            "month and three days ago.\n"
            "\n"
            "Run ./transcribe restore-drill on the server, and check that its "
            "timer is on: systemctl list-timers transcribe-backup-drill.timer\n"
        ),
        about="drill_overdue",
    )


def restore_completed(report: dict) -> bool:
    return send_to_operator(
        OPERATOR,
        "Gideon Transcribe: a restore completed",
        (
            f"The app was restored from Snapshot {report.get('snapshot', '')} "
            f"taken at {report.get('snapshot_at', '')}.\n"
            "\n"
            f"Cases: {report.get('cases', 0)}; recordings in cases: "
            f"{report.get('case_recordings', 0)}; {report.get('case_gigabytes', 0)} "
            "GB. Everybody was signed out, and every workspace was discarded. "
            f"Audit log chain unbroken: {report.get('integrity_unbroken')}.\n"
        ),
        about="restore_completed",
    )


# The Model scan's five Operator messages (v1.301.0) -------------------------------
#
# Each is fixed wording around a list the scan made: model names, file names,
# sizes and checksums of files anybody can download. Nothing of a Recording's
# and nothing of the office's is ever in one.

MODEL_SCAN_GUIDE = (
    'The admin guide\'s section "The Model scan" says what each line means.'
)


def _listed(lines: list) -> str:
    return "\n".join(lines) + "\n"


def model_files_first_recorded(lines: list, count: int, beside: tuple) -> bool:
    files, programs = beside
    said_beside = (
        (
            f"{files:,} other files sit beside the models, {programs:,} of them "
            "programs: the caches the model programs write for themselves. They "
            "are counted and not compared, because they change whenever a "
            "program starts on a new version.\n\n"
        )
        if files
        else ""
    )
    return send_to_operator(
        OPERATOR,
        "Gideon Transcribe: the model files were recorded for the first time",
        (
            "The Model scan read every model file on the server for the first "
            f"time and recorded {count} of them. From now on each scan is "
            "compared with this list, and you are told when a file is new, "
            "changed or gone.\n"
            "\n" + _listed(lines) + "\n"
            "The scan reads a file without loading it. A file in a numbers-only "
            "format cannot carry code. A file that can carry code passes when it "
            "names only what a file of weights needs.\n"
            "\n" + said_beside + "The Status page's Model files line shows the "
            "last scan. To run one by hand: ./transcribe model-scan\n"
        ),
        about="model_files_first_recorded",
        files=count,
    )


def model_files_updated(lines: list) -> bool:
    return send_to_operator(
        OPERATOR,
        "Gideon Transcribe: the model files were updated",
        (
            "A model download was run on the server, and the Model scan that "
            "followed found these files new, changed or gone:\n"
            "\n" + _listed(lines) + "\n"
            "This is the record of an update somebody ran: an upgrade, an "
            "install step, or ./transcribe engine local on. If nobody in IT ran "
            "one, treat it as a change nobody asked for. " + MODEL_SCAN_GUIDE + "\n"
        ),
        about="model_files_updated",
    )


def model_files_changed_unasked(lines: list) -> bool:
    return send_to_operator(
        OPERATOR,
        "Gideon Transcribe: a model file changed and no update was run",
        (
            "The Model scan found these files new, changed or gone since the "
            "scan before it, and no model download had been run through "
            "./transcribe:\n"
            "\n" + _listed(lines) + "\n"
            "First ask whether anybody in IT fetched models by hand or put the "
            "model folder back from a copy. If somebody did, this is that, and "
            "nothing more is needed.\n"
            "\n"
            "If nobody did, somebody or something changed a model on the server. "
            "Find out what before trusting a transcript made since the scan "
            "before this one. " + MODEL_SCAN_GUIDE + "\n"
            "\n"
            "The Status page's Model files line stays red for a week.\n"
        ),
        about="model_files_changed_unasked",
    )


def model_file_failed(lines: list) -> bool:
    return send_to_operator(
        OPERATOR,
        "Gideon Transcribe: a model file failed its scan",
        (
            "The Model scan found a model file it will not pass:\n"
            "\n" + _listed(lines) + "\n"
            "A file fails when it names something that can run a command, open "
            "a file or reach the network as the model is loaded, or when its "
            "bytes no longer match the checksum recorded when it was "
            "downloaded.\n"
            "\n"
            "The app is running as before: the scan reports and stops nothing. "
            "Do not wait on this one. " + MODEL_SCAN_GUIDE + " This message "
            "comes after every scan until the file passes or is gone.\n"
        ),
        about="model_file_failed",
    )


def model_scan_overdue(last_complete) -> bool:
    when = _when(last_complete) if last_complete else "never"
    return send_to_operator(
        OPERATOR,
        "Gideon Transcribe: the model scan is overdue",
        (
            f"The last complete Model scan was at {when}. It runs every night, "
            "and none has completed in three days.\n"
            "\n"
            "Run ./transcribe model-scan on the server to see what stops it, and "
            "check that its timer is on: systemctl list-timers "
            "transcribe-model-scan.timer\n"
            "If the timer is not listed: sudo ./transcribe install-timers\n"
            "\n"
            "This message comes once a day until a scan completes.\n"
        ),
        about="model_scan_overdue",
    )


# Vision (Phase 4 chapter 5) ------------------------------------------------------


def _vision_where(where) -> str:
    """The batch or the request a Vision done message is about, in words."""
    from core.recordings import Batch

    if isinstance(where, Batch):
        return f"your batch of {where.recordings.count()} recordings"
    return where.what


def vision_done(person, videos, *, where, link_case) -> bool:
    """Enriched with vision: to the batch's person, or to the asker."""
    from core import assistant

    done = [
        one
        for one in videos
        if getattr(one, "transcript", None) is not None
        and one.transcript.prepare_state == assistant.DONE
    ]
    failed = len(videos) - len(done)
    count = f"{len(done)} video{'' if len(done) == 1 else 's'}"
    subject, body = render(
        VISION_DONE,
        name=person.shown_name,
        count=count,
        failed=(
            f"{failed} could not be enriched; the case page says why." if failed else ""
        ),
        where=_vision_where(where),
        time=_when(timezone.now()),
        link=(
            app_url(f"/case/{link_case.pk}") if link_case is not None else app_url("/")
        ),
    )
    return send_to_person(
        VISION_DONE,
        person,
        subject,
        body,
        object_type="case" if link_case is not None else "batch",
        object_id=link_case.pk if link_case is not None else "",
        object_label=count,
        done=len(done),
        failed=failed,
    )


def _admins_with_addresses():
    from core.models import User

    return [one for one in User.objects.all() if one.is_admin and one.email]


def vision_requested(request) -> int:
    """Vision requested now: to every Admin with an address, else the operator."""
    from core import vision

    about = vision.estimate_words(request.transcripts())
    sent = 0
    admins = _admins_with_addresses()
    for admin in admins:
        subject, body = render(
            VISION_REQUEST,
            name=admin.shown_name,
            who=request.asked_by.shown_name,
            what=request.what,
            about=about,
            why=request.why,
            link=app_url("/panel/settings/vision"),
        )
        if send_to_person(
            VISION_REQUEST,
            admin,
            subject,
            body,
            object_type="case",
            object_id=request.case_id,
            object_label=request.what,
        ):
            sent += 1
    if not admins:
        subject, body = render(
            VISION_REQUEST,
            name="Operator",
            who=request.asked_by.shown_name,
            what=request.what,
            about=about,
            why=request.why,
            link=app_url("/panel/settings/vision"),
        )
        if send_to_operator(VISION_REQUEST, subject, body, case=str(request.case_id)):
            sent += 1
    return sent


def vision_allowed(request) -> bool:
    """Vision allowed: to the asker, with the estimate."""
    from core import vision

    subject, body = render(
        VISION_ALLOWED,
        name=request.asked_by.shown_name,
        what=request.what,
        about=vision.estimate_words(request.transcripts()),
        by=request.decided_by.shown_name if request.decided_by else "An Admin",
        link=app_url(f"/case/{request.case_id}"),
    )
    return send_to_person(
        VISION_ALLOWED,
        request.asked_by,
        subject,
        body,
        object_type="case",
        object_id=request.case_id,
        object_label=request.what,
    )

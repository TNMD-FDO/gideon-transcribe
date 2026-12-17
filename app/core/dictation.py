"""Dictation: a recording of one person's speech, kept on its own (Phase 3).

A Dictation is a Recording made on the Dictate page, kept past sign-out, the
person's alone until sent, in no Case unless they add it to one afterwards.
Its product is a Memo: a Summary written by the shipped As dictated
template, which writes the dictated words out and never summarises. Send to
hands one Dictation to one colleague, who reads it under "Sent to you" on
their own Dictations page.

The office's Retention period applies to each Dictation on its own: days
since it was last used, no Recycle bin.
"""

from __future__ import annotations

import logging

from django.db import models, transaction
from django.utils import timezone

from core import audit, settings_store
from core.recordings import Recording

log = logging.getLogger(__name__)

CATEGORY = audit.Category.RECORDINGS

# The words a person reads before sending, fixed in the app.
SEND_WORDS = (
    "They will see this recording, its transcript, and its memo or summary "
    "under Sent to you on their My recordings page, and they will be mailed "
    "that it is there.",
)
SEND_WORDS_WITH_FILE = SEND_WORDS + (
    "The memo or summary, as a Word file, and the recording itself will be "
    "attached to that mail.",
)


class DictationShare(models.Model):
    """One Dictation, sent to one colleague."""

    recording = models.ForeignKey(
        "core.Recording", on_delete=models.CASCADE, related_name="dictation_shares"
    )
    person = models.ForeignKey(
        "core.User", on_delete=models.CASCADE, related_name="dictations_received"
    )
    sent_by = models.ForeignKey(
        "core.User", on_delete=models.SET_NULL, null=True, related_name="+"
    )
    sent_on = models.DateTimeField(default=timezone.now)
    last_opened = models.DateTimeField(null=True, blank=True)
    # Whether the Memo rode with the mail, for the row and the page.
    attached = models.BooleanField(default=False)
    # Sent by the app as the recording finished ("Then send it to",
    # v1.264.0), not by a press on My recordings.
    automatic = models.BooleanField(default=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["recording", "person"], name="one_dictation_share_per_person"
            )
        ]
        ordering = ["sent_on"]


# The setting --------------------------------------------------------------------


def on() -> bool:
    """Whether the Dictations tab exists: the setting, under Live recording."""
    from core import live

    return live.on() and bool(settings_store.get("dictation"))


def by_email() -> bool:
    from core import mail

    return mail.configured() and bool(settings_store.get("dictation_by_email"))


# Whose, and who may read --------------------------------------------------------


def mine(user):
    """This person's Dictations, newest first, in a Case or not."""
    return (
        Recording.objects.filter(user=user, is_dictation=True)
        .select_related("case")
        .order_by("-created")
    )


def sent_to(user):
    """The Dictations colleagues have sent this person, newest first."""
    return (
        DictationShare.objects.filter(person=user)
        .select_related("recording", "recording__user", "sent_by")
        .order_by("-sent_on")
    )


def is_recipient(recording, user) -> bool:
    if not getattr(recording, "is_dictation", False) or user is None:
        return False
    return DictationShare.objects.filter(
        recording=recording, person_id=user.pk
    ).exists()


# Use, and the clock --------------------------------------------------------------


def note_used(recording: Recording, by=None) -> None:
    """A Dictation was used: the clock starts over; a recipient's opening is noted."""
    if not recording.is_dictation:
        return
    Recording.objects.filter(pk=recording.pk).update(last_used=timezone.now())
    if by is not None and by.pk != recording.user_id:
        DictationShare.objects.filter(recording=recording, person_id=by.pk).update(
            last_opened=timezone.now()
        )


def days_left(recording: Recording) -> int:
    """Days until the sweep takes a Dictation in no Case; the Case's clock otherwise."""
    from core import retention

    if recording.case_id:
        return retention.days_left(recording.case)
    since = recording.last_used or recording.created
    unused = (timezone.localdate() - timezone.localtime(since).date()).days
    # Recorded here's own number since v1.266.0; the Retention period before.
    return keep_days() - unused


# The Memo ---------------------------------------------------------------------------


def memo_template():
    from core.assistant import SummaryTemplate

    SummaryTemplate.shipped()
    return SummaryTemplate.objects.filter(key="dictation").first()


def memo_of(recording: Recording):
    """The Dictation's Memo: its newest Summary, if any."""
    return recording.summaries.order_by("-created").first()


def product_of(recording: Recording) -> str:
    """ "memo" for a dictation, "summary" for a meeting or a call."""
    from core import live

    style = (recording.live or {}).get("style") or "dictation"
    return live.STYLES.get(style, live.STYLES["dictation"])["product"]


def memo_offered() -> bool:
    """Whether a memo or summary can be asked for at all: the two settings.

    The settings alone, never the engine's minute check: a tick made while
    the engine is restarting is still a tick, and the writing waits its turn
    as any Summary does.
    """
    return bool(settings_store.get("assistant_available")) and bool(
        settings_store.get("summary_available")
    )


def written_automatically(recording: Recording) -> bool:
    """Whether the one memo or summary there is came from the tick."""
    return bool(recording.memo_wanted) and recording.summaries.count() == 1


def on_transcript(recording: Recording) -> bool:
    """The Transcript has landed on a recording whose person ticked
    "Automatically write and include the memo" before Record (v1.263.0).

    The memo or summary is asked for exactly as the press on My recordings
    asks, in the person's name, once: a recording that already has one (a
    Process again, a press that came first) is left alone. A refusal (the
    assistant turned off meanwhile) leaves the row with its button.
    """
    if not recording.is_dictation or not hasattr(recording, "transcript"):
        return False
    asked = False
    if recording.memo_wanted and not recording.summaries.exists():
        try:
            write_memo(recording, recording.user)
            asked = True
        except Refused as why:
            log.info("no automatic memo for recording %s: %s", recording.pk, why)
            # What was to be sent was the memo with it: nothing goes.
            _not_sent(recording, _memo_not_written(recording))
    # "Then send it to" without the memo ticked: it goes as soon as the
    # transcript is there. With the memo ticked it goes when the memo is
    # written (after_memo, below).
    if recording.send_to_id and not recording.memo_wanted:
        send_by_itself(recording)
    return asked


def write_memo(recording: Recording, by, request=None):
    """Ask for the product: a Memo for a dictation, a summary for the others.

    One Summary, by the kind chosen before Record (v1.295.0); for a
    recording with none, the template the viewer would choose for its type
    (As dictated for a dictation, the Interview or Meeting summary for the
    others). At the Detailed length for a memo, so nothing is cut short; a
    kind that writes the words out is given no length to fit at all.
    """
    from core import assistant, expectation, tasks
    from core.assistant import Summary, SummaryTemplate

    word = product_of(recording)
    if not assistant.features()["summary"]:
        raise Refused(f"The AI assistant is off, so no {word} can be written. Ask IT.")
    if getattr(recording, "transcript", None) is None:
        raise Refused("The transcript is not there yet.")
    template = SummaryTemplate.chosen_for(recording)
    if word == "memo" and SummaryTemplate.kind_of(recording) is None:
        template = memo_template() or template
    summary = Summary.objects.create(
        recording=recording,
        asked_by=by,
        template=template,
        template_name=template.name,
        template_version=template.version,
        focus="",
        length="detailed" if word == "memo" else "standard",
        expectation=expectation.note(
            "summary", assistant.reading_size(getattr(recording, "transcript", None))
        ),
    )
    tasks.write_summary.defer(summary_id=str(summary.pk))
    note_used(recording, by=by)
    return summary


class Refused(Exception):
    """Why a Dictation cannot be sent or written up, in the person's words."""


# Send to ----------------------------------------------------------------------------


def colleagues(user):
    """The colleagues this person may send a recording to: the Share list's
    rule. A colleague is here once they have signed in to the app."""
    from core.models import User

    return (
        User.objects.filter(
            last_sign_in__isnull=False,
            deactivated_at__isnull=True,
            blocked_at__isnull=True,
            is_local=False,
        )
        .exclude(pk=getattr(user, "pk", user))
        .order_by("display_name", "username")
    )


def candidates(recording: Recording):
    """The colleagues a Dictation may be sent to: those it has not gone to."""
    return colleagues(recording.user_id).exclude(
        dictations_received__recording=recording
    )


def find(recording: Recording, typed: str):
    """One candidate for what was typed, the Share dialog's way."""
    return _pick(candidates(recording), typed)


def find_colleague(user, typed: str):
    """The colleague named on the New recording page before Record
    (v1.264.0): the same rule and the same words, before there is a
    recording to send."""
    return _pick(colleagues(user), typed)


def _pick(people, typed: str):
    from django.db.models import Q

    typed = (typed or "").strip()
    if not typed:
        raise Refused("Type a colleague's name.")
    found = people.filter(username__iexact=typed).first()
    if found is None:
        named = list(people.filter(display_name__iexact=typed)[:2])
        if len(named) == 1:
            found = named[0]
        elif len(named) > 1:
            raise Refused(
                f'More than one person is called "{typed}". Use their username.'
            )
    if found is None:
        near = list(
            people.filter(
                Q(display_name__icontains=typed) | Q(username__icontains=typed)
            )[:2]
        )
        if len(near) == 1:
            found = near[0]
        elif len(near) > 1:
            raise Refused(
                f'More than one person matches "{typed}". Type more of the name.'
            )
    if found is None:
        raise Refused(
            f'Nobody called "{typed}" can be sent this. A colleague appears here once '
            "they have signed in to the app."
        )
    return found


@transaction.atomic
def send(
    recording: Recording, person, actor, request=None, automatic: bool = False
) -> DictationShare:
    """Send one Dictation to one colleague: the share, the row, the mail."""
    from core import mail

    share, made = DictationShare.objects.get_or_create(
        recording=recording,
        person=person,
        defaults={"sent_by": actor, "automatic": automatic},
    )
    # A press settles whatever the app was still to send, or could not:
    # the person has seen to it themselves.
    if not automatic and (recording.send_to_id or recording.send_problem):
        Recording.objects.filter(pk=recording.pk).update(send_to=None, send_problem="")
    if not made:
        return share
    # With the switch on, the mail carries what there is: the memo or summary
    # when one is written, and the recording itself when it fits the limit.
    attach = by_email()
    share.attached = attach
    share.save(update_fields=["attached"])
    audit.write(
        CATEGORY,
        "Dictation sent",
        actor=actor,
        request=request,
        object_type="recording",
        object_id=recording.pk,
        object_label=recording.original_filename,
        recipient=person.username,
        attached=attach,
        automatic=automatic,
    )
    note_used(recording, by=actor)
    mail.dictation_sent(recording, actor, person, attach_memo=attach)
    return share


# Folders (v1.266.0) -----------------------------------------------------------------
#
# A person's own names for groups of their recordings under Recorded here.
# Sorting and nothing else: a Folder changes nothing about how long a
# recording is kept, who sees it or where it is stored, and removing one
# deletes nothing.

FOLDERS_MOST = 50
FOLDER_NAME_MOST = 40


class RecordingFolder(models.Model):
    """One Folder: one person's, with a name."""

    user = models.ForeignKey(
        "core.User", on_delete=models.CASCADE, related_name="recording_folders"
    )
    name = models.CharField(max_length=FOLDER_NAME_MOST)
    created = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["name", "pk"]

    def __str__(self) -> str:
        return self.name


def folders(user):
    """The person's Folders, by name."""
    return RecordingFolder.objects.filter(user=user)


def folder_of(user, key):
    """The person's own Folder for an id, or None for "no folder". An id
    that is nobody's, or somebody else's, is refused."""
    key = str(key or "").strip()
    if not key:
        return None
    found = folders(user).filter(pk=key).first() if key.isdigit() else None
    if found is None:
        raise Refused("That folder is not there any more.")
    return found


def _folder_name(user, typed: str, but=None) -> str:
    name = " ".join((typed or "").split())
    if not name:
        raise Refused("Type a name for the folder.")
    if len(name) > FOLDER_NAME_MOST:
        raise Refused(f"A folder's name can be {FOLDER_NAME_MOST} characters at most.")
    same = folders(user).filter(name__iexact=name)
    if but is not None:
        same = same.exclude(pk=but.pk)
    if same.exists():
        raise Refused(f'You already have a folder called "{name}".')
    return name


def make_folder(user, typed: str, request=None) -> RecordingFolder:
    name = _folder_name(user, typed)
    if folders(user).count() >= FOLDERS_MOST:
        raise Refused(
            f"You have {FOLDERS_MOST} folders, which is the most. Remove one first."
        )
    folder = RecordingFolder.objects.create(user=user, name=name)
    audit.write(
        CATEGORY,
        "Folder made",
        actor=user,
        request=request,
        object_type="folder",
        object_id=folder.pk,
        object_label=name,
    )
    return folder


def rename_folder(folder: RecordingFolder, typed: str, request=None) -> RecordingFolder:
    was = folder.name
    folder.name = _folder_name(folder.user, typed, but=folder)
    folder.save(update_fields=["name"])
    audit.write(
        CATEGORY,
        "Folder renamed",
        actor=folder.user,
        request=request,
        object_type="folder",
        object_id=folder.pk,
        object_label=folder.name,
        was=was,
    )
    return folder


def remove_folder(folder: RecordingFolder, request=None) -> int:
    """Remove a Folder. Its recordings stay, in no folder; how many."""
    held = Recording.objects.filter(sort_folder=folder, case__isnull=True).count()
    audit.write(
        CATEGORY,
        "Folder removed",
        actor=folder.user,
        request=request,
        object_type="folder",
        object_id=folder.pk,
        object_label=folder.name,
        recordings=held,
    )
    folder.delete()
    return held


def put_in_folder(recording: Recording, folder) -> None:
    """Move one recording to a Folder of its owner's, or to none. Sorting
    is not use: the clock is left alone."""
    if folder is not None and folder.user_id != recording.user_id:
        raise Refused("That folder is not there any more.")
    Recording.objects.filter(pk=recording.pk).update(sort_folder=folder)
    recording.sort_folder = folder


# How long Recorded here is kept (v1.266.0) --------------------------------------------


def keep_days() -> int:
    """The Admin setting "Recorded here: kept for"."""
    return int(settings_store.get("recorded_here_days"))


def would_be_deleted(days: int) -> int:
    """How many recordings under Recorded here, the office over, have gone
    unused for this many days or more: what tonight's sweep would take if
    the setting were this number. For the tray, before an Admin applies it."""
    today = timezone.localdate()
    count = 0
    for recording in Recording.objects.filter(
        is_dictation=True, case__isnull=True
    ).only("last_used", "created"):
        since = recording.last_used or recording.created
        if (today - timezone.localtime(since).date()).days >= days:
            count += 1
    return count


# Default Dictation preferences (v1.265.0) -------------------------------------------
#
# What one person's New recording page starts with, from Record now: the
# style, the memo tick, the colleague to send to. Their own; the page shows
# them filled in, and changing the page changes only that one recording.


class DictationPreferences(models.Model):
    """One person's Default Dictation preferences: one row, or none."""

    user = models.OneToOneField(
        "core.User", on_delete=models.CASCADE, related_name="dictation_preferences"
    )
    # One of live.STYLES; empty is the page as it ships (Dictation first).
    style = models.CharField(max_length=20, blank=True, default="")
    memo = models.BooleanField(default=False)
    send_to = models.ForeignKey(
        "core.User", on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    # The Folder each recording is saved in (v1.266.0).
    folder = models.ForeignKey(
        "core.RecordingFolder",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    # The person's usual kind of dictation (v1.295.0): a Summary template's
    # id, "none" for Transcript only, or empty to be asked every time.
    kind = models.CharField(max_length=40, blank=True, default="")
    updated = models.DateTimeField(default=timezone.now)


def preferences(user) -> dict:
    """The person's preferences as the New recording page applies them now.

    What can no longer be honoured is left out, and said: a colleague who
    can no longer be sent recordings is named in "lost", and the memo tick
    is not set while the office has the assistant's summaries off.
    """
    from core import live

    row = (
        DictationPreferences.objects.filter(user=user).select_related("send_to").first()
    )
    out = {
        "saved": row is not None,
        "style": "",
        "memo": False,
        "memo_saved": False,
        "send_to": "",
        "send_name": "",
        "lost": "",
        "folder": "",
        "kind": "",
    }
    if row is None:
        return out
    # The usual kind of dictation (v1.295.0), while the office still offers
    # it; one since unticked or disabled is simply asked for again.
    if row.kind and any(one["id"] == row.kind for one in live.kinds("dictation")):
        out["kind"] = row.kind
    # The Folder each recording is saved in (v1.266.0). One since removed
    # is simply no folder: the person removed it themself.
    out["folder"] = str(row.folder_id) if row.folder_id else ""
    out["style"] = row.style if row.style in live.STYLES else ""
    out["memo_saved"] = bool(row.memo)
    out["memo"] = bool(row.memo) and memo_offered()
    person = row.send_to
    if person is not None:
        if colleagues(user).filter(pk=person.pk).exists():
            out["send_to"] = _typed_for(user, person)
            out["send_name"] = person.shown_name
        else:
            out["lost"] = person.shown_name
    return out


def _typed_for(user, person) -> str:
    """What to put in the box for this colleague: their name when it finds
    them and nobody else, their username when it does not."""
    try:
        if _pick(colleagues(user), person.shown_name).pk == person.pk:
            return person.shown_name
    except Refused:
        pass
    return person.username


def save_preferences(
    user,
    *,
    style: str,
    memo: bool,
    send_to: str,
    folder: str = "",
    kind: str = "",
    request=None,
) -> dict:
    """Save the person's own preferences; the colleague is settled here by
    Send to's own rule, so a name that cannot be sent to is never saved."""
    from core import live

    if style not in live.STYLES:
        raise Refused("Choose what you usually record.")
    person = find_colleague(user, send_to) if (send_to or "").strip() else None
    kept_in = folder_of(user, folder)
    # The usual kind of dictation: one the office offers, or none saved.
    usual = {one["id"]: one["name"] for one in live.kinds("dictation")}
    kind = kind if kind in usual else ""
    DictationPreferences.objects.update_or_create(
        user=user,
        defaults={
            "style": style,
            "memo": bool(memo),
            "send_to": person,
            "folder": kept_in,
            "kind": kind,
            "updated": timezone.now(),
        },
    )
    audit.write(
        CATEGORY,
        "Dictation preferences saved",
        actor=user,
        request=request,
        style=style,
        memo=bool(memo),
        send_to=person.username if person is not None else "",
        folder=kept_in.name if kept_in is not None else "",
        kind=usual.get(kind, ""),
    )
    return preferences(user)


# Sent by itself ("Then send it to", v1.264.0) ---------------------------------------
#
# A colleague named on the New recording page before Record. The recording
# goes to them once it is finished: as its memo or summary is written when
# that was ticked too, as its transcript lands when it was not. It goes in
# the person's own name, by the same Send to, to the same kind of colleague.
# It goes once, and only when everything it was to carry is there: a
# transcript that fails, or a memo that cannot be written, sends nothing,
# and the row and Home say so until the person has seen to it.


ENDED_WITHOUT_THE_PRESS = (
    "The recording ended without Stop and send, so nothing was sent."
)
TRANSCRIPT_NOT_MADE = "The transcript could not be made, so nothing was sent."


def _memo_not_written(recording: Recording) -> str:
    return f"The {product_of(recording)} could not be written, so nothing was sent."


def _memo_cut_short(recording: Recording) -> str:
    return f"The {product_of(recording)} was cut short, so nothing was sent."


def _not_sent(recording: Recording, why: str) -> None:
    """Write down why it did not go; nothing when nobody was to get it."""
    if not recording.send_to_id or recording.send_problem:
        return
    recording.send_problem = why[:200]
    Recording.objects.filter(pk=recording.pk).update(
        send_problem=recording.send_problem
    )


def send_by_itself(recording: Recording) -> bool:
    """Send the finished recording to the colleague named before Record."""
    person = recording.send_to
    if person is None or recording.send_problem:
        return False
    if not on():
        _not_sent(recording, "Record now is off, so nothing was sent.")
        return False
    if recording.is_live and (recording.live or {}).get("ended") != "stop":
        # Only the person's own press sends it: a recording that ended by
        # the page closing, the limit, the disk or the microphone going away
        # may not be what they meant to send.
        _not_sent(recording, ENDED_WITHOUT_THE_PRESS)
        return False
    if not colleagues(recording.user_id).filter(pk=person.pk).exists():
        _not_sent(recording, f"{person.shown_name} can no longer be sent recordings.")
        return False
    send(recording, person, recording.user, automatic=True)
    recording.send_to = None
    Recording.objects.filter(pk=recording.pk).update(send_to=None, send_problem="")
    return True


def after_memo(summary_id) -> None:
    """A memo or summary has finished, written or not. When it is the one
    the tick asked for and a colleague waits for it, it goes, or the reason
    it did not is written down."""
    from core import assistant

    summary = (
        assistant.Summary.objects.filter(pk=summary_id)
        .select_related("recording", "recording__send_to", "recording__user")
        .first()
    )
    if summary is None:
        return
    recording = summary.recording
    if not recording.send_to_id or recording.send_problem or not recording.memo_wanted:
        return
    if not recording.is_dictation or recording.summaries.count() != 1:
        # A memo asked for by hand afterwards is not the one that was to go.
        return
    if summary.state == assistant.DONE and summary.text and summary.cut_short:
        # Written, but it stops early (v1.294.0): a colleague is not sent
        # half a memo in the person's name. The row and Home say so, and the
        # person writes it again or sends it as it is, by hand.
        _not_sent(recording, _memo_cut_short(recording))
    elif summary.state == assistant.DONE and summary.text:
        send_by_itself(recording)
    elif summary.state == assistant.FAILED or summary.state == assistant.DONE:
        _not_sent(recording, _memo_not_written(recording))


def transcript_failed(recording: Recording) -> None:
    """The transcript could not be made: nothing goes."""
    if recording.is_dictation and recording.send_to_id:
        _not_sent(recording, TRANSCRIPT_NOT_MADE)


def hold(recording: Recording) -> None:
    """The person says not to send it after all: "Stop, do not send" on the
    New recording page, "Do not send" on the row, or seeing to a recording
    that could not be sent."""
    if recording.send_to_id or recording.send_problem:
        recording.send_to = None
        recording.send_problem = ""
        Recording.objects.filter(pk=recording.pk).update(send_to=None, send_problem="")


def sending(recording: Recording) -> dict | None:
    """Where a recording's sending by itself stands, for its row and Home:
    waiting (and for what), or not sent (and why). None when nothing is to
    come: nobody was named, it has gone, or the person held it."""
    if not recording.send_to_id:
        return None
    name = recording.send_to.shown_name
    product = product_of(recording)
    why = recording.send_problem
    if not why:
        # What nothing wrote down: a recording that failed before it had a
        # job, a memo a sweep marked failed.
        from core import live

        if recording.is_live and live.line_for(recording)["state"] == "failed":
            why = TRANSCRIPT_NOT_MADE
        elif recording.memo_wanted:
            memo = memo_of(recording)
            if memo is not None and memo.state == "failed":
                why = _memo_not_written(recording)
        if why:
            # Written down, so a later try by hand does not set it going.
            _not_sent(recording, why)
    if why:
        return {"state": "not_sent", "name": name, "why": why}
    return {
        "state": "waiting",
        "name": name,
        "why": (
            f"as soon as the {product} is written"
            if recording.memo_wanted
            else "as soon as the transcript is ready"
        ),
    }


def not_sent(user) -> list[dict]:
    """The person's recordings that were to go by themselves and did not,
    for Home's notice: the title, who, and why."""
    if not on():
        return []
    out = []
    for recording in (
        Recording.objects.filter(user=user, is_dictation=True, send_to__isnull=False)
        .select_related("send_to")
        .order_by("-created")[:20]
    ):
        standing = sending(recording)
        if standing and standing["state"] == "not_sent":
            out.append({"title": recording.title, **standing})
    return out


def take_back(share: DictationShare, actor, request=None) -> None:
    recording = share.recording
    person = share.person
    share.delete()
    audit.write(
        CATEGORY,
        "Dictation taken back",
        actor=actor,
        request=request,
        object_type="recording",
        object_id=recording.pk,
        object_label=recording.original_filename,
        recipient=person.username,
    )
    note_used(recording, by=actor)


# The sweep --------------------------------------------------------------------------


def sweep() -> dict:
    """The nightly pass over Dictations in no Case: delete what has run out.

    Independent of Folder management, since Dictations do not depend on
    Cases. Each is its own clock; the Recording's own row says it went.
    """
    from core import lifecycle

    deleted = 0
    for recording in Recording.objects.filter(is_dictation=True, case__isnull=True):
        if days_left(recording) <= 0:
            lifecycle.remove_recording(recording, cause="retention", actor=None)
            deleted += 1
    if deleted:
        log.info("the dictation sweep deleted %d dictation(s)", deleted)
    return {"deleted": deleted}


def for_tonights_digest() -> dict:
    """Per person, the Dictations inside the warning window: the digest's block."""
    from core import retention

    lines: dict = {}
    for recording in Recording.objects.filter(
        is_dictation=True, case__isnull=True
    ).select_related("user"):
        left = days_left(recording)
        if retention.is_warned(left) and left > 0:
            lines.setdefault(recording.user_id, []).append(
                {"title": recording.title, "days_left": left}
            )
    return lines

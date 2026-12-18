"""The app's side of the Model scan: what `./transcribe model-scan` tells it.

The scan itself runs on the host, in a throwaway container with no network
and a read-only view of a model folder (`core/model_scan_reader.py` is the
whole of what runs there). What it found comes here as lines of JSON, one per
folder, through the `record_model_scan` command inside the `app` container.
This module keeps the list of model files from one scan to the next, says
what is new, changed or gone, writes the audit rows, sends the Operator mail,
and gives the Status page its line.

The list is kept in the database, which no model container can reach: a
program that could swap a model file could not also rewrite what the file
was last seen to be.

A change is **expected** when the scan follows a model download the tool ran
(`./transcribe upgrade`, `add transcription`, the install), or comes within
two days of `./transcribe engine local on`, whose engine fetches its own
model as it starts. Any other change is one nobody ran an update for, and is
said as that.
"""

from __future__ import annotations

import os
import re
from datetime import timedelta

from django.db import models
from django.utils import timezone

from core import audit, pieces

# No complete scan for this long is overdue: the Status line turns red and
# the Operator is told once a day.
OVERDUE = timedelta(days=3)
# How long after `engine local on` the engine's own download is expected.
EXPECT_FOR = timedelta(days=2)
# How long the Status line stays red after a change nobody ran an update for.
SAID_FOR = timedelta(days=7)

TIMER = "timer"
DOWNLOAD = "download"
HAND = "hand"
TRIGGERS = (TIMER, DOWNLOAD, HAND)

# The two folders the tool reads, by the label it gives each.
ROOTS = {
    "whisperx": "the transcription models' folder",
    "engine": "the Local engine's folder",
}

PASS = "pass"
LOOK = "look"
FAIL = "fail"

NEW = "new"
CHANGED = "changed"
GONE = "gone"

# Reason classes (Appendix C).
FILE_FAILED = "model_file_failed"
FILES_CHANGED = "model_files_changed"
SCAN_INCOMPLETE = "model_scan_incomplete"
SCAN_OVERDUE = "model_scan_overdue"

_IN_THE_HUB = re.compile(
    r"models--(?P<maker>[^/]+?)--(?P<name>[^/]+)/snapshots/(?P<revision>[^/]+)/(?P<file>.+)$"
)


class ModelScanStatus(models.Model):
    """One row: the last Model scan, for the Status page and the watch."""

    last_scan_at = models.DateTimeField(null=True, blank=True)
    # The last scan that read every folder it was given.
    last_complete_at = models.DateTimeField(null=True, blank=True)
    last_trigger = models.CharField(max_length=20, blank=True, default="")
    files = models.IntegerField(default=0)
    failing = models.IntegerField(default=0)
    to_read = models.IntegerField(default=0)
    # What the last scan found changed, and whether an update was run.
    last_changes = models.IntegerField(default=0)
    last_changes_expected = models.BooleanField(default=True)
    # The last change nobody ran an update for: the line stays red a week.
    unexpected_at = models.DateTimeField(null=True, blank=True)
    unexpected_files = models.IntegerField(default=0)
    # The folders the last scan could not read, by label, comma-separated.
    unread = models.CharField(max_length=80, blank=True, default="")
    # The folders whose list has been recorded once, the same way. Until a
    # folder is here its files are recorded, and none is called new.
    recorded = models.CharField(max_length=80, blank=True, default="")
    # The programs' own caches beside the models: counted, never compared.
    beside_files = models.IntegerField(default=0)
    beside_programs = models.IntegerField(default=0)
    # A download the tool started and did not wait for (the Local engine's).
    expecting_root = models.CharField(max_length=20, blank=True, default="")
    expecting_since = models.DateTimeField(null=True, blank=True)
    overdue_said_on = models.DateField(null=True, blank=True)
    watched_since = models.DateTimeField(null=True, blank=True)

    @classmethod
    def the_one(cls) -> ModelScanStatus:
        row, _ = cls.objects.get_or_create(pk=1)
        return row


class ModelFile(models.Model):
    """One downloaded model file as the last scan found it."""

    path = models.CharField(max_length=700, unique=True)
    root = models.CharField(max_length=20, db_index=True)
    size = models.BigIntegerField(default=0)
    sha256 = models.CharField(max_length=64, blank=True, default="")
    # "numbers" and "data" cannot carry code; "weights" can; "program" is a
    # program file found in a downloaded model's folder.
    kind = models.CharField(max_length=20, blank=True, default="")
    verdict = models.CharField(max_length=10, blank=True, default="")
    # The names a person should read, never more than the reader's cap.
    names = models.JSONField(default=list, blank=True)
    # Its bytes no longer match the checksum recorded at download.
    mismatch = models.BooleanField(default=False)
    first_seen_at = models.DateTimeField()
    changed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["path"]

    @property
    def fails(self) -> bool:
        return self.verdict == FAIL or self.mismatch


# What .env says -----------------------------------------------------------------------


def scan_time() -> str:
    return os.environ.get("MODEL_SCAN_TIME", "05:30") or "05:30"


def has_models() -> bool:
    """Whether this installation keeps model files at all: the Transcription
    piece, or the Local engine."""
    return pieces.transcription_installed() or "llm" in pieces.profiles()


def next_run() -> str:
    """When the nightly timer fires next, in the office's day."""
    try:
        hour, minute = (int(part) for part in scan_time().split(":")[:2])
    except ValueError:
        hour, minute = 5, 30
    now = timezone.localtime()
    when = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if when <= now:
        when += timedelta(days=1)
    return when.strftime("%a %H:%M")


# Naming a file ------------------------------------------------------------------------


def model_of(path: str) -> tuple[str, str, str]:
    """The model a file belongs to, its pinned revision and its own name."""
    found = _IN_THE_HUB.search(path)
    if found:
        return (
            f"{found['maker']}/{found['name']}",
            found["revision"][:12],
            found["file"],
        )
    name = path.rsplit("/", 1)[-1]
    if "/checkpoints/" in path:
        return ("word-timing models (torch hub)", "", name)
    root = path.split("/", 1)[0]
    return (ROOTS.get(root, root), "", path.split("/", 1)[-1])


def size_words(size: int) -> str:
    if size >= 1024**3:
        return f"{size / 1024**3:.1f} GB"
    return f"{size / 1024**2:.1f} MB"


def _carries_code(kind: str) -> bool:
    return kind in ("weights", "program")


# Recording a scan ---------------------------------------------------------------------


def expect(root: str) -> ModelScanStatus:
    """A download was started that the tool does not wait for: the next two
    days' new files in that folder are expected."""
    status = ModelScanStatus.the_one()
    status.expecting_root = root if root in ROOTS else ""
    status.expecting_since = timezone.now() if status.expecting_root else None
    status.save(update_fields=["expecting_root", "expecting_since"])
    return status


def record(documents: list[dict], *, trigger: str, attempted: list[str]) -> dict:
    """The end of one scan: the list, the audit rows, the mail, the Status line.

    `documents` is what the reader printed, one per folder; `attempted` is
    the folders the tool set out to read. A folder with no complete document
    could not be read, and nothing is concluded about its files."""
    now = timezone.now()
    trigger = trigger if trigger in TRIGGERS else HAND
    status = ModelScanStatus.the_one()
    recorded = {one for one in status.recorded.split(",") if one}
    by_root = {
        one.get("root"): one
        for one in documents
        if isinstance(one, dict) and one.get("root")
    }

    if status.expecting_since and now - status.expecting_since > EXPECT_FOR:
        status.expecting_root, status.expecting_since = "", None

    changes: list[dict] = []
    first_rows: list[ModelFile] = []
    unread: list[str] = []
    beside_files = beside_programs = 0
    for root in attempted:
        if root not in ROOTS:
            continue
        document = by_root.get(root)
        known = {one.path: one for one in ModelFile.objects.filter(root=root)}
        if document is None or not (document.get("complete") or document.get("absent")):
            unread.append(root)
            continue
        # The tool's own download fetches the transcription models only.
        expected = (trigger == DOWNLOAD and root == "whisperx") or (
            status.expecting_root == root
        )
        found = {} if document.get("absent") else _by_path(document, root)
        beside = document.get("beside") or {}
        beside_files += int(beside.get("files") or 0)
        beside_programs += int(beside.get("programs") or 0)
        if document.get("unreadable"):
            # A folder inside could not be opened: its files are not gone.
            unread.append(root)
        for path, seen in found.items():
            row = known.get(path)
            if row is None:
                row = ModelFile(path=path, root=root, first_seen_at=now)
                _take(row, seen)
                row.save()
                if root in recorded:
                    changes.append(_change(NEW, row, expected))
                else:
                    # This folder's first reading: there is nothing to
                    # compare with, so the file is recorded and not called new.
                    first_rows.append(row)
                continue
            was = row.sha256
            _take(row, seen)
            if was != row.sha256:
                row.changed_at = now
                changes.append(_change(CHANGED, row, expected, was=was))
            row.save()
        if document.get("unreadable"):
            continue
        for path, row in known.items():
            if path not in found:
                changes.append(_change(GONE, row, expected))
                row.delete()
        recorded.add(root)

    rows = list(ModelFile.objects.all())
    failing = [one for one in rows if one.fails]
    to_read = [one for one in rows if one.verdict == LOOK and not one.mismatch]
    unexpected = [one for one in changes if not one["expected"]]
    first = bool(first_rows)

    status.last_scan_at = now
    status.last_trigger = trigger
    status.files = len(rows)
    status.failing = len(failing)
    status.to_read = len(to_read)
    status.unread = ",".join(unread)
    status.recorded = ",".join(sorted(recorded))
    status.beside_files = beside_files
    status.beside_programs = beside_programs
    status.last_changes = len(changes)
    status.last_changes_expected = not unexpected
    if unexpected:
        status.unexpected_at = now
        status.unexpected_files = len(unexpected)
    if not unread:
        status.last_complete_at = now
        status.overdue_said_on = None
    status.save()

    _write_the_rows(
        status,
        changes=changes,
        failing=failing,
        unread=unread,
        first=first,
        unexpected=unexpected,
    )
    _send_the_mail(
        rows=first_rows,
        changes=changes,
        failing=failing,
        first=first,
        unexpected=unexpected,
        beside=(beside_files, beside_programs),
    )
    return {
        # How many files were recorded for the first time: a folder's first
        # reading has nothing to compare with, and none of them is called new.
        "first": len(first_rows),
        "files": len(rows),
        "changes": changes,
        "unexpected": len(unexpected),
        "failing": [one.path for one in failing],
        "to_read": [one.path for one in to_read],
        "unread": unread,
    }


def _by_path(document: dict, root: str) -> dict[str, dict]:
    found = {}
    for one in document.get("files") or []:
        path = str(one.get("path") or "")
        # A path outside its own folder's label is not this folder's to say.
        if path.startswith(root + "/") and len(path) <= 700:
            found[path] = one
    return found


def _take(row: ModelFile, seen: dict) -> None:
    row.size = int(seen.get("size") or 0)
    row.sha256 = str(seen.get("sha256") or "")[:64]
    row.kind = str(seen.get("kind") or "")[:20]
    verdict = str(seen.get("verdict") or "")
    row.verdict = verdict if verdict in (PASS, LOOK, FAIL) else ""
    names = seen.get("names") or []
    row.names = [
        {
            "name": str(one.get("name") or "")[:200],
            "where": str(one.get("where") or "")[:200],
            "verdict": str(one.get("verdict") or "")[:10],
        }
        for one in names[:20]
        if isinstance(one, dict)
    ]
    recorded = str(seen.get("recorded") or "")
    row.mismatch = bool(recorded) and recorded != row.sha256


def _change(what: str, row: ModelFile, expected: bool, was: str = "") -> dict:
    model, revision, name = model_of(row.path)
    return {
        "what": what,
        "path": row.path,
        "model": model,
        "revision": revision,
        "file": name,
        "size": row.size,
        "kind": row.kind,
        "verdict": row.verdict,
        "sha256": row.sha256,
        "was": was,
        "expected": expected,
    }


def _write_the_rows(status, *, changes, failing, unread, first, unexpected) -> None:
    """One row for the scan, and one for each model whose files changed."""
    if failing:
        reason = FILE_FAILED
    elif unexpected:
        reason = FILES_CHANGED
    elif unread:
        reason = SCAN_INCOMPLETE
    else:
        reason = ""
    audit.write(
        audit.Category.SYSTEM,
        "Model scan ran",
        system="transcribe model-scan",
        outcome=audit.Outcome.FAILURE if reason else audit.Outcome.SUCCESS,
        reason_class=reason,
        trigger=status.last_trigger,
        files=status.files,
        new=sum(1 for one in changes if one["what"] == NEW),
        changed=sum(1 for one in changes if one["what"] == CHANGED),
        gone=sum(1 for one in changes if one["what"] == GONE),
        failing=len(failing),
        to_read=status.to_read,
        first=first,
        **({"unread": ",".join(unread)} if unread else {}),
    )
    for (model, revision), group in grouped(changes).items():
        expected = all(one["expected"] for one in group)
        audit.write(
            audit.Category.SYSTEM,
            "Model files changed",
            system="transcribe model-scan",
            outcome=audit.Outcome.SUCCESS if expected else audit.Outcome.FAILURE,
            reason_class="" if expected else FILES_CHANGED,
            object_type="model",
            object_label=model,
            revision=revision,
            new=sum(1 for one in group if one["what"] == NEW),
            changed=sum(1 for one in group if one["what"] == CHANGED),
            gone=sum(1 for one in group if one["what"] == GONE),
            update_run=expected,
        )


def grouped(changes: list[dict]) -> dict[tuple[str, str], list[dict]]:
    groups: dict[tuple[str, str], list[dict]] = {}
    for one in changes:
        groups.setdefault((one["model"], one["revision"]), []).append(one)
    return groups


def _send_the_mail(*, rows, changes, failing, first, unexpected, beside) -> None:
    from core import mail

    if first:
        mail.model_files_first_recorded(inventory_lines(rows), len(rows), beside)
    if unexpected:
        mail.model_files_changed_unasked(change_lines(unexpected))
        asked = [one for one in changes if one["expected"]]
        if asked:
            mail.model_files_updated(change_lines(asked))
    elif changes:
        mail.model_files_updated(change_lines(changes))
    if failing:
        mail.model_file_failed(failing_lines(failing))


# The lines a message lists ------------------------------------------------------------

_WORDS = {NEW: "new", CHANGED: "changed", GONE: "gone"}
_VERDICT_WORDS = {
    PASS: "scan: pass",
    LOOK: "scan: for a person to read",
    FAIL: "scan: FAILED",
}


def change_lines(changes: list[dict]) -> list[str]:
    """One paragraph per model: the files that can carry code each by name,
    the numbers-only files as a count."""
    lines: list[str] = []
    for (model, revision), group in sorted(grouped(changes).items()):
        lines.append(model + (f" (pinned at {revision})" if revision else ""))
        plain: dict[str, list[dict]] = {}
        for one in sorted(group, key=lambda one: one["file"]):
            if _carries_code(one["kind"]) or one["what"] == CHANGED:
                lines.append("  " + _file_line(one))
            else:
                plain.setdefault(one["what"], []).append(one)
        for what, ones in plain.items():
            total = size_words(sum(one["size"] for one in ones))
            count = len(ones)
            lines.append(
                f"  {count} file{'' if count == 1 else 's'} {_WORDS[what]}, {total}, "
                "in a numbers-only format"
            )
        lines.append("")
    return lines[:-1] if lines else lines


def _file_line(one: dict) -> str:
    words = [one["file"], _WORDS[one["what"]], size_words(one["size"])]
    if one["what"] != GONE and one["verdict"]:
        words.append(_VERDICT_WORDS.get(one["verdict"], ""))
    line = "; ".join(word for word in words if word)
    if one["what"] == CHANGED and one["was"]:
        line += f"\n    checksum was {one['was']}\n    checksum now {one['sha256']}"
    elif one["what"] != GONE and one["sha256"]:
        line += f"\n    checksum {one['sha256']}"
    return line


def inventory_lines(rows: list[ModelFile]) -> list[str]:
    """The first scan's list: every model, its files and their verdicts."""
    as_changes = [_change(NEW, row, True) for row in rows]
    lines: list[str] = []
    for (model, revision), group in sorted(grouped(as_changes).items()):
        total = size_words(sum(one["size"] for one in group))
        count = len(group)
        lines.append(
            model
            + (f" (pinned at {revision})" if revision else "")
            + f": {count} file{'' if count == 1 else 's'}, {total}"
        )
        code = [one for one in group if _carries_code(one["kind"])]
        if not code:
            lines.append("  all in a numbers-only format, which cannot carry code")
        for one in sorted(code, key=lambda one: one["file"]):
            verdict = _VERDICT_WORDS.get(one["verdict"], "")
            lines.append(f"  {one['file']}; can carry code; {verdict}")
        lines.append("")
    return lines[:-1] if lines else lines


def failing_lines(failing: list[ModelFile]) -> list[str]:
    lines: list[str] = []
    for row in failing:
        model, revision, name = model_of(row.path)
        lines.append(
            f"{model}" + (f" (pinned at {revision})" if revision else "") + f": {name}"
        )
        if row.mismatch:
            lines.append(
                "  its bytes no longer match the checksum recorded when it was "
                "downloaded"
            )
        for one in row.names:
            if one.get("verdict") == FAIL:
                lines.append(f"  it names: {one.get('name')}")
        lines.append(f"  checksum {row.sha256}")
        lines.append("")
    return lines[:-1] if lines else lines


# The Status page's line ---------------------------------------------------------------


# What a card with something wrong adds under its lines.
SEE_THE_MESSAGE = (
    "The message sent to IT lists the files. The admin guide's section The "
    "Model scan says what to do."
)
RUN_IT_TO_SEE = "On the server, ./transcribe model-scan shows why."
NO_CARD = {
    "colour": "plain",
    "shown": False,
    "headline": "",
    "when": "",
    "more": "",
    "short": "",
}


def status_for_the_panel() -> dict:
    """The Model files card (v1.302.0; a line in the service's card in
    v1.301.0, which the maintainer looked for and did not see).

    `headline` is the card's boxed line, `when` the small line under it,
    `more` what to do when something is wrong, and `short` what the page's
    top line says when the colour is not plain. Not `shown` on an
    installation that keeps no models."""
    status = ModelScanStatus.the_one()
    if not has_models() and status.last_scan_at is None:
        return dict(NO_CARD)
    now = timezone.now()
    local = timezone.localtime
    if status.last_scan_at is None:
        if status.watched_since is not None and now - status.watched_since > OVERDUE:
            return {
                "colour": "red",
                "shown": True,
                "headline": "Not scanned in three days",
                "when": "The nightly scan has never run on this server.",
                "more": (
                    "On the server, sudo ./transcribe install-timers turns the "
                    "nightly scan on."
                ),
                "short": "the model files have never been scanned",
            }
        return {
            "colour": "plain",
            "shown": True,
            "headline": "Not scanned yet",
            "when": f"The first scan runs {next_run()}.",
            "more": "",
            "short": "",
        }
    count = status.files
    files = f"{count} file{'' if count == 1 else 's'}"
    colour = "plain"
    wrong: list[str] = []
    more: list[str] = []
    if status.unread:
        colour = "amber"
        where = " and ".join(ROOTS.get(one, one) for one in status.unread.split(","))
        wrong.append(f"the last model scan could not read {where}")
        more.append(RUN_IT_TO_SEE)
    if status.unexpected_at is not None and now - status.unexpected_at <= SAID_FOR:
        colour = "red"
        changed = status.unexpected_files
        wrong.append(
            f"{changed} model file{'' if changed == 1 else 's'} changed on "
            f"{local(status.unexpected_at):%a} {local(status.unexpected_at).day} "
            f"{local(status.unexpected_at):%b} and no update was run"
        )
        more.append(SEE_THE_MESSAGE)
    if status.failing:
        colour = "red"
        failing = status.failing
        wrong.append(
            f"{failing} model file{'' if failing == 1 else 's'} failed the scan"
        )
        if SEE_THE_MESSAGE not in more:
            more.append(SEE_THE_MESSAGE)
    since = status.last_complete_at or status.watched_since
    if since is not None and now - since > OVERDUE:
        colour = "red"
        wrong.append("no complete model scan in three days")
        if RUN_IT_TO_SEE not in more:
            more.append(RUN_IT_TO_SEE)
    last = f"Last scan {local(status.last_scan_at):%a %H:%M}"
    if wrong:
        headline = "; ".join(wrong)
        headline = headline[0].upper() + headline[1:]
        when = f"{last}, {files}. Next scan {next_run()}."
    else:
        headline = files + (
            f", {status.last_changes} new or changed with an update that was run"
            if status.last_changes
            else ", none changed"
        )
        when = f"{last}. Next scan {next_run()}."
    if status.to_read:
        read = status.to_read
        when += (
            f" {read} file{' is' if read == 1 else 's are'} for a person to "
            "read: ./transcribe model-scan lists them."
        )
    return {
        "colour": colour,
        "shown": True,
        "headline": headline,
        "when": when,
        "more": " ".join(more),
        "short": "; ".join(wrong),
    }


def watch() -> list[str]:
    """The hourly overdue test: one audit row and one Operator message a day
    while no complete scan has run in three days."""
    if not has_models():
        return []
    status = ModelScanStatus.the_one()
    now = timezone.now()
    today = timezone.localdate()
    if status.watched_since is None:
        status.watched_since = now
        status.save(update_fields=["watched_since"])
    if status.overdue_said_on == today:
        return []
    since = status.last_complete_at or status.watched_since
    if now - since <= OVERDUE:
        return []
    audit.write(
        audit.Category.SYSTEM,
        "Model scan overdue",
        system="worker",
        outcome=audit.Outcome.FAILURE,
        reason_class=SCAN_OVERDUE,
        last_complete=(
            status.last_complete_at.isoformat() if status.last_complete_at else ""
        ),
    )
    from core import mail

    mail.model_scan_overdue(status.last_complete_at)
    status.overdue_said_on = today
    status.save(update_fields=["overdue_said_on"])
    return ["scan"]

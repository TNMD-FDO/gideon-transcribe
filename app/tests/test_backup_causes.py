"""A backup the store refuses says why (v1.278.0).

On one office's server the nightly backup failed for thirteen nights with
"target_unreachable" while the store answered at once: its account had
expired, the store said so, and the script threw the words away. These tests
hold the mend: the script keeps the store's answer and names one cause from a
fixed list, and the app says that cause in fixed plain words on the Status
page, on the Installation page and in the Operator mail.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from datetime import timedelta
from pathlib import Path

import pytest
from core import backups, mail
from core.audit import Row
from core.backups import BackupStatus
from django.core.management import call_command
from django.utils import timezone

HERE = Path(__file__).resolve().parent.parent.parent
SCRIPT = HERE / "transcribe"
TEXT = SCRIPT.read_text(encoding="utf-8")

# The bash that PATH finds, by its full path (see test_transcribe.py).
BASH = shutil.which("bash")


def bash_works() -> bool:
    if BASH is None:
        return False
    probe = subprocess.run([BASH, "-c", "echo ok"], capture_output=True, text=True)
    return probe.returncode == 0 and probe.stdout.strip() == "ok"


needs_bash = pytest.mark.skipif(not bash_works(), reason="no working bash here")


@pytest.fixture
def on(monkeypatch):
    monkeypatch.setenv("BACKUP_TARGET", "sftp:backup@store:/gideon-backup")
    monkeypatch.setenv("BACKUP_TIME", "02:00")
    monkeypatch.setenv("RELEASE_TAG", "v1.278.0")


# The script ---------------------------------------------------------------------------

# What ssh and restic print, with a made-up store. The first is the shape of
# the answer that went unread: two warnings, the store's sentence, the close.
EXPIRED = "\n".join(
    [
        "Container transcribe-backup-run-0123456789ab Creating",
        "Container transcribe-backup-run-0123456789ab Created",
        "subprocess ssh: ** WARNING: connection is not using a post-quantum "
        "key exchange algorithm.",
        "subprocess ssh: Your account has expired; please contact your system "
        "administrator",
        "subprocess ssh: Connection closed by 192.0.2.10 port 22",
        "Fatal: unable to open repository at sftp:backup@store.example:/backup: "
        "unable to start the sftp session",
    ]
)

SAID = {
    "account_expired": EXPIRED,
    "key_refused": (
        "subprocess ssh: backup@store.example: Permission denied (publickey,password)."
    ),
    "host_key_changed": (
        "subprocess ssh: @ WARNING: REMOTE HOST IDENTIFICATION HAS CHANGED! @\n"
        "subprocess ssh: Host key verification failed."
    ),
    "wrong_password": "Fatal: wrong password or no key found",
    "no_repository": (
        "Fatal: repository does not exist: unable to open config file: "
        "Lstat: file does not exist\nIs there a repository at the following location?"
    ),
    "name_not_found": (
        "subprocess ssh: ssh: Could not resolve hostname store.example: "
        "Name or service not known"
    ),
    "no_answer": (
        "subprocess ssh: ssh: connect to host store.example port 22: "
        "Connection timed out"
    ),
    "unknown": "something nobody has seen before",
}

REFUSED = {
    "account_expired",
    "key_refused",
    "host_key_changed",
    "wrong_password",
    "no_repository",
}


def open_with(said: str, code: int = 1):
    """Source the script, stand a fake in for restic, and open the store."""
    program = f"""
source "{SCRIPT.as_posix()}" >/dev/null 2>&1
set +e
restic_ro() {{
  echo '{{"id":"the-repository-id"}}'
  printf '%s\\n' "$SAID" >&2
  return {code}
}}
open_the_store
echo "opened=$? cause=$STORE_CAUSE reason=$(store_reason "$STORE_CAUSE")"
"""
    return subprocess.run(
        [BASH, "-c", program],
        capture_output=True,
        text=True,
        env={**os.environ, "SAID": said},
        cwd=HERE,
    )


@needs_bash
@pytest.mark.parametrize("cause", sorted(SAID))
def test_the_script_names_the_cause_from_what_the_store_said(cause):
    done = open_with(SAID[cause])
    reason = "target_refused" if cause in REFUSED else "target_unreachable"
    assert f"opened=1 cause={cause} reason={reason}" in done.stdout, (
        done.stdout + done.stderr
    )
    # The store's own words reach the journal, which is where IT reads them;
    # Compose's lines about its container do not.
    assert SAID[cause].splitlines()[-1] in done.stderr
    assert "Creating" not in done.stderr
    # The repository's configuration is never printed.
    assert "the-repository-id" not in done.stdout + done.stderr


@needs_bash
def test_a_store_that_opens_says_nothing_and_leaves_no_cause():
    done = open_with("", code=0)
    assert done.stdout.strip() == "opened=0 cause= reason=target_unreachable"
    assert done.stderr.strip() == ""


def body_of(function: str) -> str:
    start = TEXT.index(f"\n{function}() {{")
    return TEXT[start : TEXT.index("\n}\n", start)]


def test_the_nightly_the_weekly_and_the_drill_all_open_the_store_first():
    # The answer is never thrown away again.
    nightly = body_of("cmd_backup")
    assert "restic_ro cat config" not in nightly
    assert nightly.index("stage_config") < nightly.index("open_the_store")
    assert nightly.index("open_the_store") < nightly.index("restic_ro backup")
    assert 'record_backup_failure "$step" "$(store_reason "$STORE_CAUSE")"' in nightly
    weekly = body_of("cmd_backup_weekly")
    assert weekly.index("open_the_store") < weekly.index("restic_ro prune")
    drill = body_of("cmd_restore_drill")
    assert drill.index('step="opening the store"') < drill.index('step="room"')
    assert 'drill_failed "$step" "$STORE_CAUSE"' in drill
    # Both records are handed the cause.
    assert '--cause "${3:-}"' in body_of("record_backup_failure")
    assert '--cause "${2:-}"' in drill
    # Every cause the script can name has its words in the app, and the
    # other way round.
    named = body_of("store_cause")
    for cause in backups.CAUSES:
        assert f"echo {cause} ;;" in named, cause
    assert named.count("echo ") == len(backups.CAUSES)


# The app ------------------------------------------------------------------------------


@pytest.mark.django_db
def test_a_refused_backup_says_why_on_the_page_and_in_the_audit_row(on, tmp_path):
    call_command(
        "record_backup",
        "failed",
        "--step",
        "snapshot",
        "--reason",
        "target_refused",
        "--cause",
        "account_expired",
    )
    status = BackupStatus.the_one()
    assert status.last_snapshot_cause == "account_expired"
    row = Row.objects.get(category="system", event="Backup failed")
    assert row.reason_class == "target_refused"
    assert row.details["cause"] == "account_expired"
    line = backups.status_for_the_panel()
    assert line["colour"] == "red"
    assert (
        ": the store says the backup account has expired (target_refused, at snapshot)"
        in (line["says"])
    )
    assert line["short"].endswith(": the store says the backup account has expired")
    last = json.loads((tmp_path / "backup" / "last-run.json").read_text())
    assert last["cause"] == "account_expired"
    assert backups._last_run_words().endswith(
        "; the store says the backup account has expired"
    )

    # A good run clears it.
    call_command("record_backup", "ok", "--held", "1")
    status.refresh_from_db()
    assert status.last_snapshot_cause == ""
    assert "expired" not in backups.status_for_the_panel()["says"]


@pytest.mark.django_db
def test_a_failure_with_no_cause_reads_as_it_always_did(on):
    call_command(
        "record_backup", "failed", "--step", "snapshot", "--reason", "snapshot_failed"
    )
    line = backups.status_for_the_panel()
    assert re.match(
        r"failed \w{3} \d\d:\d\d \(snapshot_failed, at snapshot\); next run",
        line["says"],
    ), line["says"]
    assert "cause" not in Row.objects.get(event="Backup failed").details


@pytest.mark.django_db
def test_a_cause_the_app_never_heard_of_is_dropped(on):
    # Only the fixed words are ever shown or mailed, whatever the script sends.
    call_command(
        "record_backup",
        "failed",
        "--step",
        "snapshot",
        "--reason",
        "target_unreachable",
        "--cause",
        "store.example said something",
    )
    assert BackupStatus.the_one().last_snapshot_cause == ""
    assert "store.example" not in json.dumps(backups.status_for_the_panel())
    assert backups.cause_words("store.example said something") == ""


@pytest.mark.django_db
def test_since_carries_the_date_once_the_day_alone_misleads(on):
    status = BackupStatus.the_one()
    now = timezone.now()
    status.last_snapshot_at = now
    status.last_snapshot_ok = False
    status.last_snapshot_reason = "target_refused"
    status.last_snapshot_step = "snapshot"
    status.last_snapshot_cause = "account_expired"
    status.last_good_snapshot_at = now - timedelta(days=13)
    status.save()
    when = timezone.localtime(status.last_good_snapshot_at)
    dated = f"{when:%a} {when.day} {when:%b}"
    line = backups.status_for_the_panel()
    assert f"no successful Snapshot since {dated}" in line["says"]
    assert line["short"] == (
        f"none has succeeded since {dated}; "
        "the store says the backup account has expired"
    )
    # Inside a week the day and the hour still say which night it was.
    status.last_good_snapshot_at = now - timedelta(hours=30)
    status.save()
    when = timezone.localtime(status.last_good_snapshot_at)
    assert (
        f"none has succeeded since {when:%a %H:%M};"
        in (backups.status_for_the_panel()["short"])
    )


@pytest.mark.django_db
def test_a_drill_the_store_refused_says_why(on):
    call_command(
        "record_drill",
        "failed",
        "--step",
        "opening the store",
        "--cause",
        "host_key_changed",
    )
    status = BackupStatus.the_one()
    assert status.last_drill_cause == "host_key_changed"
    assert Row.objects.get(event="Restore drill ran").details["cause"] == (
        "host_key_changed"
    )
    assert backups.status_for_the_panel()["drill"].endswith(
        "at opening the store: the store's host key differs from the one "
        "recorded at install"
    )
    call_command("record_drill", "ok", "--duration", "300")
    status.refresh_from_db()
    assert status.last_drill_cause == ""


def test_the_operator_mail_says_what_stopped_it(monkeypatch):
    sent = []
    monkeypatch.setattr(
        mail,
        "send_to_operator",
        lambda kind, subject, body, **details: sent.append((subject, body)) or True,
    )
    why = backups.cause_words("account_expired")
    mail.backup_failed("snapshot", "target_refused", why)
    mail.drill_failed("opening the store", why)
    mail.backup_failed("dump", "dump_failed")
    for _subject, body in sent[:2]:
        assert (
            "What stopped it: the store says the backup account has expired.\n" in body
        )
    assert '"snapshot" (target_refused).\nWhat stopped it' in sent[0][1]
    assert "What stopped it" not in sent[2][1]
    assert '"dump" (dump_failed).\n\nNothing was lost' in sent[2][1]


def test_the_words_name_nothing_of_an_office():
    # Fixed sentences, no address, no account, no punctuation that would
    # break the sentence they are set into.
    for cause, words in backups.CAUSES.items():
        assert cause == cause.lower() and " " not in cause
        assert words.startswith(("the store", "the repository")), words
        assert not words.endswith(".") and "@" not in words and "sftp" not in words


# The documents ------------------------------------------------------------------------


def test_the_specification_and_the_guide_carry_the_mend():
    spec = (HERE / "docs" / "spec" / "SPEC-PHASE-2.md").read_text(encoding="utf-8")
    assert "| Backup failed | `target_refused` |" in spec
    assert spec.count("`target_refused`") >= 3
    for cause in backups.CAUSES:
        assert f"`{cause}`" in spec, cause
    assert "2026-12-15, v1.278.0" in spec
    admin = (HERE / "docs" / "admin-guide.md").read_text(encoding="utf-8")
    for words in backups.CAUSES.values():
        assert words in admin, words
    assert "never expires" in admin
    changelog = (HERE / "CHANGELOG.md").read_text(encoding="utf-8")
    section = changelog.split("## v1.278.0", 1)[1].split("\n## ", 1)[0]
    assert "Database: migrates" in section and "0127" in section

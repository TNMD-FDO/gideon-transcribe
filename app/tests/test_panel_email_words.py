"""v1.300.0: the help on the Email page, in plain words.

The drawing is docs/spec/mockups/phase-1-panel-help-text-email.html (Phase 1
chapter 14; finding 14 of the Admin Panel review of 2026-12-14, after the ten
pages of v1.289.0, v1.290.0, v1.292.0 and v1.293.0). The page's twenty-five
settings are reworded to the same rules: what the setting does for the
users; for a message, when it is sent, to whom, and what the less obvious
words in braces stand for; a "When changed" line only where it says more
than "from the next message"; staff are "users". Three rules that hold for
every message are said once, under the Message wording heading. No setting
is added, removed or renamed, no range or default changes, and no message's
own wording changes. The app reads every one of these settings.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from core import mail, panel, settings_store
from core.models import User
from django.urls import reverse
from tests.helpers import signed_in

APP = Path(panel.__file__).resolve().parent.parent
ROOT = APP.parent
PASSWORD = "a-long-enough-password"

# The three switches whose line says what Off does.
KEPT = {"email_notifications", "batch_finished_emails", "preservation_mail"}
NAMES = [
    "Email notifications",
    "Batch finished emails",
    "Dictation by email",
    "Largest recording attached",
    "Preservation copy mail",
    "Attach the Preservation copy",
    "Largest Preservation copy attached",
    "Recording sent: subject",
    "Recording sent: body",
    "Retention digest: subject",
    "Retention digest: body",
    "Preservation copy kept: subject",
    "Preservation copy kept: body",
    "Case shared with you: subject",
    "Case shared with you: body",
    "Case handed to you: subject",
    "Case handed to you: body",
    "Batch finished: subject",
    "Batch finished: body",
    "Vision done: subject",
    "Vision done: body",
    "Vision requested: subject",
    "Vision requested: body",
    "Vision allowed: subject",
    "Vision allowed: body",
]


@pytest.fixture
def admin(db):
    who = User.objects.create_local_admin("it", PASSWORD)
    who.is_local = True
    who.admin_flag = True
    who.save()
    return who


def rows():
    return settings_store.page_settings(settings_store.EMAIL)


def test_no_setting_is_added_removed_or_renamed():
    assert sorted(one.name for one in rows()) == sorted(NAMES)
    assert len(rows()) == 25


def test_no_message_changes_its_own_wording():
    # The settings' defaults are the messages; only the help beside them moved.
    known = settings_store.DEFINITIONS
    for told in mail.TEMPLATES.values():
        assert known[told["subject_key"]].default == told["subject"]
        assert known[told["body_key"]].default == told["body"]


def test_the_help_says_nothing_about_how_it_is_built():
    built = ("relay", "SMTP", "template", "ADR", "v1.", "Phase", "chapter", "At once")
    for one in rows():
        said = f"{one.what_it_does} {one.when_changed}"
        for word in built:
            assert word not in said, (one.key, word)
        # Staff are "users" on Panel pages (the maintainer, 2026-12-14).
        assert not re.search(r"\b(a person|people|somebody)\b", said), one.key
        assert one.what_it_does.endswith("."), one.key
        # "Prepared" is a word the glossary keeps off pages; the placeholder
        # {prepared} is a name and stays.
        assert "prepared for" not in said, one.key


def test_when_changed_is_kept_only_where_it_says_more():
    kept = {one.key for one in rows() if one.when_changed}
    assert kept == KEPT
    known = settings_store.DEFINITIONS
    for key in KEPT:
        line = known[key].when_changed
        assert line.startswith("Off "), key
        assert "The next" not in line, key


def test_each_subject_names_its_words_and_each_body_says_when():
    known = settings_store.DEFINITIONS
    for kind, told in mail.TEMPLATES.items():
        subject = known[told["subject_key"]].what_it_does
        body = known[told["body_key"]].what_it_does
        assert subject.startswith("Placeholders: "), kind
        assert body.startswith("Sent "), kind
        # Nothing in braces that the message does not have.
        for said in (subject, body):
            strange = mail.placeholders_in(said) - told["placeholders"]
            assert not strange, (kind, strange)
        # Every word the message has is named under its subject or its body.
        named = mail.placeholders_in(subject) | mail.placeholders_in(body)
        if kind == mail.DIGEST:
            # The digest's subject says "the four lists" and its body names them.
            assert {"cases", "shared", "dictations", "copies"} <= named
        if kind == mail.PRESERVATION:
            assert {"happened", "copy", "owners", "link"} <= named


def test_what_the_help_now_says_outright():
    known = settings_store.DEFINITIONS
    switch = known["email_notifications"]
    # The switch stops nine messages; the help had named four.
    for one in (
        "Retention digest",
        "shared or handed over",
        "a batch finished",
        "a recording sent to a colleague",
        "a Preservation copy kept",
        "the three about vision",
    ):
        assert one in switch.what_it_does, one
    assert "Mail to the Operator address still goes." in switch.when_changed
    batch = known["batch_finished_emails"]
    assert '"Email me when this batch finishes"' in batch.what_it_does
    assert "A batch already ticked still gets its message." in batch.when_changed
    # A Preservation copy can be attached too, so this is not "the one
    # message the app sends that carries content".
    dictation = known["dictation_by_email"].what_it_does
    assert "The one message" not in dictation
    assert "through the office's mail system" in dictation
    copy = known["preservation_mail"]
    assert "the Case's owner and anyone marked Also an owner" in copy.what_it_does
    assert "the Operator address is told instead" in copy.what_it_does
    assert "kept in Archived all the same" in copy.when_changed
    asked = known["vision_request_body"].what_it_does
    assert "with no such Admin, to the Operator address" in asked
    allowed = known["vision_allowed_body"].what_it_does
    assert "No message is sent when a request is declined" in allowed
    handed = known["handed_body"].what_it_does
    assert "(Transfer)" in handed and "(Reassign)" in handed


def test_the_words_grow_only_by_what_was_missing():
    # 730 words before v1.300.0 and 922 as drawn: the rise is each message
    # saying when it is sent, to whom, and what its words stand for.
    words = sum(
        len(one.what_it_does.split()) + len(one.when_changed.split()) for one in rows()
    )
    assert words <= 935, words


def test_the_rules_every_message_keeps_are_true():
    # The line under the Message wording heading says three things; each is
    # how the app behaves.
    says = settings_store.MESSAGE_WORDING_SAYS
    assert "refused when you apply" in says
    assert mail.check_template(mail.SHARED, "Hello {nobody}") != ""
    assert mail.check_template(mail.SHARED, "Hello") == ""
    assert "goes back to the default" in says
    assert "adds a last line to every message" in says
    assert mail.with_footer("x").rstrip().endswith(mail.footer())


@pytest.mark.django_db
def test_the_page_prints_the_lines_it_keeps_and_the_rules_once(admin, client):
    signed_in(client, admin)
    page = client.get(reverse("panel-settings", args=["email"])).content.decode()
    printed = 0
    for one in rows():
        row = page.split(f'id="row-{one.key}"', 1)[1]
        # A row's own line, not a note the page prints under something else.
        for end in ('<div class="arow', "</details>", "</form>", "<h2"):
            row = row.split(end, 1)[0]
        has = '<div class="effect">' in row
        assert has == bool(one.when_changed), one.key
        printed += has
    assert printed == len(KEPT)
    assert '<div class="effect"></div>' not in page
    # Said once, and after the heading it belongs to.
    start = "Words in braces are filled in by the app."
    assert page.count(start) == 1
    assert page.index("Message wording") < page.index(start)


def test_the_documents_say_the_same():
    spec = (ROOT / "docs/spec/SPEC-PHASE-1.md").read_text(encoding="utf-8")
    catalogue = (ROOT / "docs/spec/ADMIN-SETTINGS-CATALOGUE.md").read_text(
        encoding="utf-8"
    )
    guide = (ROOT / "docs/admin-guide.md").read_text(encoding="utf-8")
    log = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    drawing = "docs/spec/mockups/phase-1-panel-help-text-email.html"
    assert drawing in spec
    assert "- **2026-12-18, v1.300.0, at the maintainer's word**" in spec
    assert "the Email page (v1.300.0" in catalogue
    # The heading gained v1.304.0 when the Incidents page was reworded.
    assert "(v1.289.0, v1.290.0, v1.292.0, v1.293.0, v1.300.0" in guide
    assert "## v1.300.0, 2026-12-18" in log
    assert (ROOT / drawing).exists()

"""v1.290.0: the help on four more settings pages, in plain words.

The drawing is docs/spec/mockups/phase-1-panel-help-text-office.html (Phase 1
chapter 14; finding 14 of the Admin Panel review of 2026-12-14, after the
Limits page in v1.289.0). Features, Sign-in and directory, Appearance and
Audit settings are reworded to the same rules: what the setting does for the
users and what is kept or removed; no words about how the app is built; a
"When changed" line only where it says more than "from the next time"; and
staff are "users" on these pages, the Limits page now too. No setting is
added, removed or renamed, and no range or default changes.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from core import panel, settings_store
from core.models import User
from django.urls import reverse
from tests.helpers import signed_in

APP = Path(panel.__file__).resolve().parent.parent
ROOT = APP.parent
PASSWORD = "a-long-enough-password"

# The pages reworded so far, and how many "When changed" lines each prints.
LINES = {
    settings_store.FEATURES: 7,
    settings_store.SIGN_IN: 3,
    settings_store.APPEARANCE: 1,
    settings_store.AUDIT: 1,
    # Two from v1.291.0: Length of a user's own raise keeps the same words
    # as Temporary quota length.
    settings_store.LIMITS: 2,
}
NAMES = {
    settings_store.FEATURES: [
        "Diarization available",
        "Translation available",
        "Clips available",
        "Reports",
        "Maps",
        "Live recording",
        "Record now",
    ],
    settings_store.SIGN_IN: [
        "Idle timeout",
        "Maintenance warning",
        "Units",
        "Directory check time",
    ],
    settings_store.APPEARANCE: [
        "What the chat is called",
        "Marking on exports",
        "Office name",
        "Logo on Word exports",
    ],
    settings_store.AUDIT: ["Audit log retention"],
}


@pytest.fixture
def admin(db):
    who = User.objects.create_local_admin("it", PASSWORD)
    who.is_local = True
    who.admin_flag = True
    who.save()
    return who


def reworded():
    return [one for page in LINES for one in settings_store.page_settings(page)]


def test_no_setting_is_added_removed_or_renamed():
    for page, names in NAMES.items():
        found = [one.name for one in settings_store.page_settings(page)]
        assert sorted(found) == sorted(names), page


def test_the_help_says_users_and_nothing_about_how_it_is_built():
    for one in reworded():
        said = f"{one.what_it_does} {one.when_changed}"
        for word in ("endpoint", "Phase", "chapter", "ADR", "Start page"):
            assert word not in said, (one.key, word)
        # Staff are "users" on Panel pages (the maintainer, 2026-12-14).
        assert not re.search(r"\b(a person|person's|people|People)\b", said), one.key
        assert not said.startswith("At once") and "At once." not in said, one.key
        assert one.what_it_does.endswith("."), one.key


def test_when_changed_is_kept_only_where_it_says_more():
    for page, lines in LINES.items():
        kept = [
            one.key for one in settings_store.page_settings(page) if one.when_changed
        ]
        assert len(kept) == lines, (page, kept)
    known = settings_store.DEFINITIONS
    for key in ("directory_check_hour", "chat_name", "export_marking", "office_name"):
        assert known[key].when_changed == "", key
    # A switch keeps its line: it says what Off hides and what is kept.
    for one in settings_store.page_settings(settings_store.FEATURES):
        assert one.when_changed.startswith("Off hides "), one.key


def test_what_the_help_now_says_outright():
    known = settings_store.DEFINITIONS
    idle = known["idle_timeout_minutes"].what_it_does
    assert "is signed out, with a warning fifteen minutes before" in idle
    assert "its Recordings and Transcripts are removed" in idle
    assert "kept until the last finishes and this long after" in idle
    # Record now left the Start page at v1.86.0; the help had gone on saying it.
    assert "from Record now in the menu" in known["dictation"].what_it_does
    assert "front of the Queue" in known["live_recording"].what_it_does
    assert "Reports already sent stay" in known["reports"].when_changed
    audit = known["audit_retention_months"]
    assert "so is the record that an Admin opened it" in audit.what_it_does
    assert audit.when_changed == "Shortening it removes the older rows the same night."
    units = known["units"].what_it_does
    for form in (
        "Appeals | OU=Appeals,OU=Staff",
        "Trial | group=Trial Attorneys",
        "Trial | department=Trial Division",
        "Office | everyone",
    ):
        assert form in units, form
    assert "a unit inside another goes above its parent" in units


def test_limits_says_user():
    known = settings_store.DEFINITIONS
    assert "a user can upload" in known["largest_file_gb"].what_it_does
    assert "a user can save" in known["longest_clip_minutes"].what_it_does
    assert "have users upload one at a time" in known["files_per_batch"].what_it_does
    assert "each user's recordings" in known["default_quota_gb"].what_it_does
    assert "one user's space" in known["temporary_quota_days"].what_it_does


def test_the_words_are_no_longer():
    # 731 words of help and "When changed" lines on the four pages before
    # v1.290.0. The rewording is for the voice; it may add a word or two where
    # today's was too short to follow (Idle timeout), and no more than that.
    # v1.309.0 adds six: "Compilations and Multiviews come with it." under
    # Clips available, so an Admin knows what the switch takes with it.
    four = [one for page in NAMES for one in settings_store.page_settings(page)]
    words = sum(
        len(one.what_it_does.split()) + len(one.when_changed.split()) for one in four
    )
    assert words <= 746, words


@pytest.mark.django_db
def test_each_page_prints_the_lines_it_keeps(admin, client):
    signed_in(client, admin)
    for page_key, lines in LINES.items():
        page = client.get(reverse("panel-settings", args=[page_key])).content.decode()
        printed = 0
        for one in settings_store.page_settings(page_key):
            row = page.split(f'id="row-{one.key}"', 1)[1].split('<div class="arow', 1)[
                0
            ]
            # A row's own line, not a note the page prints under something else.
            has = (
                '<div class="effect">' in row.split("</form>", 1)[0].split("<h2", 1)[0]
            )
            assert has == bool(one.when_changed), one.key
            printed += has
            assert "Default: " in row, one.key
        assert printed == lines, page_key
        assert '<div class="effect"></div>' not in page


@pytest.mark.django_db
def test_the_pages_not_yet_reworded_keep_every_line(admin, client):
    # Reworded in v1.292.0 and v1.293.0, and checked in
    # test_panel_transcription_words.py and test_panel_cases_words.py.
    later = {
        settings_store.TRANSCRIPTION,
        settings_store.SPEAKERS,
        settings_store.NOTICES,
        settings_store.CASES,
        settings_store.DOCUMENTS,
        # Reworded in v1.300.0, and checked in test_panel_email_words.py.
        settings_store.EMAIL,
        # Reworded in v1.304.0, and checked in test_panel_incidents_words.py.
        settings_store.INCIDENTS,
        # Reworded in v1.311.0, and checked in test_panel_assistant_words.py.
        settings_store.ASSISTANT,
        # Reworded in v1.312.0, and checked in test_panel_vision_words.py.
        settings_store.VISION,
    }
    for page_key, _name in settings_store.PAGES:
        if page_key in LINES or page_key in later:
            continue
        rows = settings_store.page_settings(page_key)
        assert all(one.when_changed for one in rows), page_key


def test_the_documents_say_the_same():
    spec = (ROOT / "docs/spec/SPEC-PHASE-1.md").read_text(encoding="utf-8")
    catalogue = (ROOT / "docs/spec/ADMIN-SETTINGS-CATALOGUE.md").read_text(
        encoding="utf-8"
    )
    guide = (ROOT / "docs/admin-guide.md").read_text(encoding="utf-8")
    log = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "docs/spec/mockups/phase-1-panel-help-text-office.html" in spec
    assert "- **2026-12-16, v1.290.0, at the maintainer's word**" in spec
    assert "## How a settings page words a setting" in catalogue
    assert "Features, Sign-in and directory, Appearance and Audit settings" in catalogue
    # The heading gained v1.292.0 when three more pages were reworded.
    assert "**The words under a setting** (v1.289.0, v1.290.0" in guide
    assert "## v1.290.0, 2026-12-16" in log
    assert (ROOT / "docs/spec/mockups/phase-1-panel-help-text-office.html").exists()

"""v1.293.0: the help on Case settings and Documents, in plain words.

The drawing is docs/spec/mockups/phase-1-panel-help-text-cases.html (Phase 1
chapter 14; finding 14 of the Admin Panel review of 2026-12-14, after the
eight pages of v1.289.0, v1.290.0 and v1.292.0). The two pages are reworded
to the same rules: what the setting does for the users and what is kept,
hidden, moved or deleted; no words about how the app is built; a "When
changed" line only where it says more than "from the next time"; staff are
"users", and "a Person" and "People" stay where they mean someone in a case.
No setting is added, removed or renamed, and no range or default changes.
The app reads every one of these twenty-one settings.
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

# How many "When changed" lines each of the two pages prints.
LINES = {
    settings_store.CASES: 9,
    settings_store.DOCUMENTS: 3,
}
NAMES = {
    settings_store.CASES: [
        "Folder management",
        "Sharing",
        "Retention period",
        "Recorded here: kept for",
        "Warning before deletion",
        "Recycle bin",
        "Preservation copy at deletion",
        "Preservation copy kept",
        "Recording types",
        "Speaker roles",
    ],
    settings_store.DOCUMENTS: [
        "Documents",
        "Largest document",
        "Documents per case",
        "Read scans with OCR",
        "Reading ceiling",
        "Compare with the report",
        "Comparison answer cap",
        "Omissions at most",
        "Comparison time limit",
        "Stills in Comparison to Word",
        "Most stills in Comparison to Word",
    ],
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
    assert len(reworded()) == 21


def test_the_help_says_nothing_about_how_it_is_built():
    built = (
        "JSON",
        "Tesseract",
        "window",
        "ADR",
        "v1.",
        "Phase",
        "chapter",
        "At once",
        "Users may",
        "Owners may",
    )
    for one in reworded():
        said = f"{one.what_it_does} {one.when_changed}"
        for word in built:
            assert word not in said, (one.key, word)
        # Staff are "users" on Panel pages (the maintainer, 2026-12-14). "A
        # Person" and "People", capitalised, are someone in a case.
        assert not re.search(r"\b(a person|people)\b", said), one.key
        assert one.what_it_does.endswith("."), one.key
        # A line that only says when ("The next upload.") is not printed.
        assert not one.when_changed.startswith("The next "), one.key


def test_when_changed_is_kept_only_where_it_says_more():
    for page, lines in LINES.items():
        kept = [
            one.key for one in settings_store.page_settings(page) if one.when_changed
        ]
        assert len(kept) == lines, (page, kept)
    known = settings_store.DEFINITIONS
    for key in (
        "warning_days",
        "documents_pages_most",
        "documents_per_case",
        "documents_reading_most",
        "documents_compare_answer_tokens",
        "documents_compare_left_out_most",
        "documents_compare_time_seconds",
        "documents_compare_stills",
        "documents_compare_stills_most",
    ):
        assert known[key].when_changed == "", key
    # On Case settings a line says what is moved, wiped or deleted that night.
    for key in (
        "retention_days",
        "recorded_here_days",
        "recycle_bin_days",
        "preservation_copy_days",
    ):
        assert "that night" in known[key].when_changed, key
    for key in ("folder_management", "sharing", "documents", "documents_compare"):
        assert known[key].when_changed.startswith("Off hides "), key


def test_what_the_help_now_says_outright():
    known = settings_store.DEFINITIONS
    folders = known["folder_management"]
    assert "which stay after they sign out" in folders.what_it_does
    assert "Users see the word cases, never folders." in folders.what_it_does
    assert "nothing is deleted" in folders.when_changed
    # Three things the pages did not say before, each from the glossary.
    sharing = known["sharing"].what_it_does
    assert "Recordings they add count against the owner's space." in sharing
    bin_ = known["recycle_bin_days"].what_it_does
    assert "its owner or an Admin can restore it" in bin_
    assert "A Case a user deletes does not go there." in bin_
    copy = known["preservation_at_deletion"].what_it_does
    assert "one zip of the case's work as Word documents" in copy
    assert "listed in it, not included" in copy
    assert "at half past three" in known["retention_days"].when_changed
    recorded = known["recorded_here_days"]
    assert "There is no Recycle bin for these." in recorded.what_it_does
    assert "the tray says how many before you apply" in recorded.when_changed
    # The marks a comparison gives, as they have been since v1.253.0: the
    # help had gone on saying "not on camera".
    compare = known["documents_compare"].what_it_does
    assert "Agrees, Differs, Officer says so, Not found or Not in the report" in compare
    assert "not on camera" not in compare.lower()
    assert "English only." in known["documents_ocr"].what_it_does
    stills = known["documents_compare_stills_most"].what_it_does
    assert "while the user waits" in stills


def test_the_words_grow_only_by_what_was_missing():
    # 794 words of help and "When changed" lines on the two pages before
    # v1.293.0, and 879 as drawn: the rise is the three things the pages did
    # not say (Sharing, Recycle bin, Preservation copy at deletion).
    words = sum(
        len(one.what_it_does.split()) + len(one.when_changed.split())
        for one in reworded()
    )
    assert words <= 890, words


@pytest.mark.django_db
def test_each_page_prints_the_lines_it_keeps(admin, client):
    signed_in(client, admin)
    for page_key, lines in LINES.items():
        page = client.get(reverse("panel-settings", args=[page_key])).content.decode()
        printed = 0
        for one in settings_store.page_settings(page_key):
            row = page.split(f'id="row-{one.key}"', 1)[1]
            # A row's own line, not a note the page prints under something else.
            for end in ('<div class="arow', "</form>", "<h2"):
                row = row.split(end, 1)[0]
            has = '<div class="effect">' in row
            assert has == bool(one.when_changed), one.key
            printed += has
            assert "Default: " in row, one.key
        assert printed == lines, page_key
        assert '<div class="effect"></div>' not in page


def test_the_documents_say_the_same():
    spec = (ROOT / "docs/spec/SPEC-PHASE-1.md").read_text(encoding="utf-8")
    catalogue = (ROOT / "docs/spec/ADMIN-SETTINGS-CATALOGUE.md").read_text(
        encoding="utf-8"
    )
    guide = (ROOT / "docs/admin-guide.md").read_text(encoding="utf-8")
    log = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    drawing = "docs/spec/mockups/phase-1-panel-help-text-cases.html"
    assert drawing in spec
    assert "- **2026-12-17, v1.293.0, at the maintainer's word**" in spec
    assert "Case settings and Documents (v1.293.0" in catalogue
    # The heading gained v1.300.0 when the Email page was reworded.
    assert "(v1.289.0, v1.290.0, v1.292.0, v1.293.0" in guide
    assert "## v1.293.0, 2026-12-17" in log
    assert (ROOT / drawing).exists()

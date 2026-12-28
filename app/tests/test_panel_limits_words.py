"""v1.289.0: the Limits page's help, in plain words.

The drawing is docs/spec/mockups/phase-1-panel-help-text-limits.html (Phase 1
chapter 14; finding 14 of the Admin Panel review of 2026-12-14, the Limits
page as a sample of the voice). The rules checked here: the help says what a
setting does for the people using the app and what happens at the limit; no
chapter or decision number stands in it; a "When changed" line is printed
only where a change does more than take hold from the next time; three Case
chat settings carry plainer names on the same keys, ranges and defaults; and
no other page loses a line.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from core import panel, settings_store
from core.models import User
from django.urls import reverse
from django.utils.html import escape
from tests.helpers import signed_in

APP = Path(panel.__file__).resolve().parent.parent
ROOT = APP.parent
PASSWORD = "a-long-enough-password"

NAMES = {
    "largest_file_gb": "Largest file",
    "longest_recording_minutes": "Longest Recording",
    "longest_clip_minutes": "Longest Clip",
    "live_longest_minutes": "Longest live recording",
    "files_per_batch": "Files per Batch",
    "case_chat_hours": "Case chat: whole case read up to",
    "case_chat_picks_most": "Case chat: recordings read in full in a bigger case",
    "case_chat_readings_after": "Case chat: Readings in a bigger case",
    "default_quota_gb": "Default Workspace quota per user",
    "temporary_quota_days": "Temporary quota length",
    "own_raise_on": "Users may raise their own space",
    "own_raise_gb": "Space after a user's own raise",
    "own_raise_days": "Length of a user's own raise",
    "minimum_free_disk_gb": "Minimum free disk space",
}
# The three settings of a Raise of one's own came in v1.291.0, after the
# page's rewording; they are checked in test_room_before_upload.py.
SINCE = ("own_raise_on", "own_raise_gb", "own_raise_days")
KEEP_DATES = "Raises already made keep their dates."
OLD_NAMES = (
    "hours of talk read whole per question",
    "most recordings the overviews may point to",
    "Readings after the overviews",
)


@pytest.fixture
def admin(db):
    who = User.objects.create_local_admin("it", PASSWORD)
    who.is_local = True
    who.admin_flag = True
    who.save()
    return who


def limits():
    return settings_store.page_settings(settings_store.LIMITS)


def test_the_fourteen_settings_and_their_names():
    assert {one.key: one.name for one in limits()} == NAMES


def test_the_three_renamed_settings_keep_their_figures():
    known = settings_store.DEFINITIONS
    hours = known["case_chat_hours"]
    assert (hours.default, hours.least, hours.most) == (120, 6, 600)
    assert hours.unit == "hours"
    picks = known["case_chat_picks_most"]
    assert (picks.default, picks.least, picks.most) == (30, 5, 60)
    after = known["case_chat_readings_after"]
    assert (after.default, after.least, after.most) == (1, 1, 4)


def test_the_help_carries_no_chapter_number_and_no_longer_runs_on():
    said = [one.what_it_does for one in limits()]
    for text in said:
        assert "Phase" not in text and "chapter" not in text and "ADR" not in text
        assert text.endswith(".")
    # The page was 342 words of help and "When changed" lines before v1.289.0;
    # the rewording is for the voice, and it may not make the page longer.
    # The three settings added since are new lines, so they are not counted.
    then = [one for one in limits() if one.key not in SINCE]
    words = sum(len(one.what_it_does.split()) for one in then)
    words += sum(len(one.when_changed.split()) for one in then)
    assert words <= 342, words


def test_the_help_says_what_happens_at_the_limit():
    known = settings_store.DEFINITIONS
    assert "about 13 GB" in known["largest_file_gb"].what_it_does
    assert "refused after it uploads" in known["longest_recording_minutes"].what_it_does
    assert "saved as two Clips" in known["longest_clip_minutes"].what_it_does
    assert "stops by itself" in known["live_longest_minutes"].what_it_does
    assert "upload one at a time" in known["files_per_batch"].what_it_does
    assert "needs Summaries" in known["case_chat_hours"].what_it_does
    assert "is not read for that question" in known["case_chat_picks_most"].what_it_does
    assert "about six hours of talk" in known["case_chat_readings_after"].what_it_does
    assert "removes nothing already stored" in known["default_quota_gb"].what_it_does
    assert "nothing of theirs is removed" in known["temporary_quota_days"].what_it_does
    free = known["minimum_free_disk_gb"].what_it_does
    assert "every upload is refused" in free and "amber under twice" in free


def test_when_changed_is_kept_only_where_it_says_more():
    kept = {one.key: one.when_changed for one in limits() if one.when_changed}
    assert kept == {"temporary_quota_days": KEEP_DATES, "own_raise_days": KEEP_DATES}


@pytest.mark.django_db
def test_the_page_prints_a_when_changed_line_only_where_kept(admin, client):
    signed_in(client, admin)
    page = client.get(reverse("panel-settings", args=["limits"])).content.decode()
    for key, name in NAMES.items():
        row = page.split(f'id="row-{key}"', 1)[1].split('<div class="arow', 1)[0]
        assert f"<b>{escape(name)}</b>" in row, key
        assert '<div class="help">' in row and "Default: " in row, key
        kept = key in ("temporary_quota_days", "own_raise_days")
        assert ('class="effect"' in row) == kept, key
    assert page.count('class="effect"') == 2
    assert page.count(f'<div class="effect">{KEEP_DATES}</div>') == 2
    assert '<div class="effect"></div>' not in page
    for old in OLD_NAMES:
        assert old not in page, old
    assert "Phase 9 chapter 6" not in page


@pytest.mark.django_db
def test_the_other_pages_keep_every_line(admin, client):
    signed_in(client, admin)
    # The pages reworded since (v1.290.0: Features, Sign-in and directory,
    # Appearance, Audit settings) are checked in test_panel_office_words.py,
    # those of v1.292.0 (Transcription defaults, Speakers, Notices) in
    # test_panel_transcription_words.py, those of v1.293.0 (Case settings,
    # Documents) in test_panel_cases_words.py, the Email page (v1.300.0) in
    # test_panel_email_words.py, the Incidents page (v1.304.0) in
    # test_panel_incidents_words.py, the AI assistant page (v1.311.0) in
    # test_panel_assistant_words.py, and the Vision page (v1.312.0), the
    # last, in test_panel_vision_words.py.
    done = {
        settings_store.LIMITS,
        settings_store.FEATURES,
        settings_store.SIGN_IN,
        settings_store.APPEARANCE,
        settings_store.AUDIT,
        settings_store.TRANSCRIPTION,
        settings_store.SPEAKERS,
        settings_store.NOTICES,
        settings_store.CASES,
        settings_store.DOCUMENTS,
        settings_store.EMAIL,
        settings_store.INCIDENTS,
        settings_store.ASSISTANT,
        settings_store.VISION,
    }
    for page_key, _name in settings_store.PAGES:
        if page_key in done:
            continue
        rows = settings_store.page_settings(page_key)
        assert all(one.when_changed for one in rows), page_key
    # Every settings page is reworded from v1.312.0: the Vision page, which
    # printed a line under each of its settings until then, prints nine
    # (eight from v1.315.0, when its second master switch was folded away).
    assert {key for key, _name in settings_store.PAGES} == done
    page = client.get(reverse("panel-settings", args=["vision"])).content.decode()
    rows = settings_store.page_settings(settings_store.VISION)
    assert len(re.findall(r'<div class="effect">', page)) == 8 < len(rows)


def test_the_stylesheet_still_names_the_line():
    css = (APP / "static" / "app.css").read_text(encoding="utf-8")
    assert '.effect::before { content: "When changed: ";' in css


def test_the_documents_say_the_same():
    spec = (ROOT / "docs/spec/SPEC-PHASE-1.md").read_text(encoding="utf-8")
    two = (ROOT / "docs/spec/SPEC-PHASE-2.md").read_text(encoding="utf-8")
    nine = (ROOT / "docs/spec/SPEC-PHASE-9.md").read_text(encoding="utf-8")
    catalogue = (ROOT / "docs/spec/ADMIN-SETTINGS-CATALOGUE.md").read_text(
        encoding="utf-8"
    )
    guide = (ROOT / "docs/admin-guide.md").read_text(encoding="utf-8")
    log = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    # The changelog is wrapped, so a name may run over two lines there.
    told = " ".join(log.split())
    assert "docs/spec/mockups/phase-1-panel-help-text-limits.html" in spec
    assert "printed only where a change does more than take hold" in spec
    assert "- **2026-12-16, v1.289.0, at the maintainer's word**" in spec
    for name in (
        "Case chat: whole case read up to",
        "Case chat: recordings read in full in a bigger case",
        "Case chat: Readings in a bigger case",
    ):
        assert f"| {name} (until v1.289.0: " in catalogue, name
        assert f"**{name}**" in two, name
        assert name in nine, name
        assert f"**{name}**" in guide, name
        assert name in told, name
    assert "On the page from v1.289.0" in catalogue
    assert "## v1.289.0, 2026-12-16" in log
    assert (ROOT / "docs/spec/mockups/phase-1-panel-help-text-limits.html").exists()

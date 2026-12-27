"""v1.304.0: the help on the Incidents page, in plain words.

The drawing is docs/spec/mockups/phase-1-panel-help-text-incidents.html (Phase
1 chapter 14; finding 14 of the Admin Panel review of 2026-12-14, after the
eleven pages of v1.289.0 to v1.300.0). The page's twenty-eight settings are
reworded to the same rules: what the setting does for the users; no word
about how the app is built; a "When changed" line only where it says more
than "from the next time"; staff are "users". Six things are put right where
the app had moved on since the help was written, and one thing is said that
the page left out. No setting is added, removed or renamed, and no range or
default changes. The app reads every one of these settings.
"""

from __future__ import annotations

import inspect
import re
from pathlib import Path

import pytest
from core import (
    assistant,
    case_chronology,
    incident_assistant,
    incident_chat,
    panel,
    proposals,
    settings_store,
)
from core.models import User
from django.urls import reverse
from tests.helpers import signed_in

APP = Path(panel.__file__).resolve().parent.parent
ROOT = APP.parent
PASSWORD = "a-long-enough-password"

# The lines that say what Off does, or what is kept.
KEPT = {
    "incidents",
    "incidents_proposed",
    "incidents_most_cameras",
    "incidents_stamp_early",
    "incidents_case_chat",
    "incidents_propose",
    "incidents_chat",
    "incidents_memo",
    "incidents_report",
    "incidents_clips",
}
NAMES = [
    "Incidents",
    "Incidents proposed",
    "Cameras on the wall",
    "Most cameras in an incident",
    "Incident layout",
    "Stamp reads early",
    "Match by sound",
    "Case chat knows the incidents",
    "Assistant proposes events",
    "Proposed events answer cap",
    "Proposed events time limit",
    "About this office and case",
    "Proposed events window",
    "Second look",
    "Watch phrases",
    "Incident chat",
    "Incident chat answer cap",
    "Incident chat time limit",
    "Incident memo",
    "Incident memo answer cap",
    "Facts sheet answer cap",
    "Incident memo time limit",
    "Timeline report",
    "Stills in the report",
    "Still height",
    "Most stills in a report",
    "Words around an event",
    "Incident clips",
]
THINKS = "Let the model think before answering"


@pytest.fixture
def admin(db):
    who = User.objects.create_local_admin("it", PASSWORD)
    who.is_local = True
    who.admin_flag = True
    who.save()
    return who


def rows():
    return settings_store.page_settings(settings_store.INCIDENTS)


def test_no_setting_is_added_removed_or_renamed():
    assert sorted(one.name for one in rows()) == sorted(NAMES)
    assert len(rows()) == 28


def test_the_help_says_nothing_about_how_it_is_built():
    built = (
        "JSON",
        "media worker",
        "engine",
        "workstation",
        "decodes",
        "tiles",
        "window",
        "ADR",
        "v1.",
        "Phase",
        "chapter",
        "At once",
        "The next ",
        "Ask Gideon",
    )
    for one in rows():
        said = f"{one.what_it_does} {one.when_changed}"
        for word in built:
            assert word not in said, (one.key, word)
        # Staff are "users" on Panel pages (the maintainer, 2026-12-14).
        assert not re.search(r"\b(a person|people|somebody)\b", said), one.key
        assert one.what_it_does.endswith((".", '."')), one.key


def test_when_changed_is_kept_only_where_it_says_more():
    kept = {one.key for one in rows() if one.when_changed}
    assert kept == KEPT
    known = settings_store.DEFINITIONS
    for key in KEPT - {"incidents_most_cameras"}:
        assert known[key].when_changed.startswith(("Off ", "Off: ")), key
    assert "keeps its cameras" in known["incidents_most_cameras"].when_changed


def test_the_words_do_not_grow():
    # 1,151 words before v1.304.0 and 1,140 as drawn.
    words = sum(
        len(one.what_it_does.split()) + len(one.when_changed.split()) for one in rows()
    )
    assert words <= 1151, words


def test_what_the_help_puts_right():
    known = settings_store.DEFINITIONS
    # Cameras below the wall's number wait in the strip.
    assert "wait in the strip to swap in" in known["incidents_wall"].what_it_does
    # The chat is named by the office, so the page says "the Ask button".
    assert known["incidents_chat"].what_it_does.startswith("The Ask button")
    assert known["chat_name"].page == settings_store.APPEARANCE
    # The setting's own name, and it stands on the AI assistant page.
    assert known["assistant_thinks"].name == THINKS
    for key in (
        "incidents_events_time_seconds",
        "incidents_chat_time_seconds",
        "incidents_memo_time_seconds",
    ):
        assert f"Doubled while {THINKS} is on." in known[key].what_it_does, key
    # The clip limits are on the Limits page.
    assert "the clip limits on the Limits page" in known["incidents_clips"].what_it_does
    assert known["longest_clip_minutes"].page == settings_store.LIMITS
    # The stamp setting it needs, by its own name and page.
    early = known["incidents_stamp_early"].what_it_does
    assert "Needs Read the camera's stamp on the Vision page." in early
    stamp = [one for one in known.values() if one.name == "Read the camera's stamp"]
    assert len(stamp) == 1 and stamp[0].page == settings_store.VISION


def test_the_figures_the_help_quotes_are_the_apps_own():
    known = settings_store.DEFINITIONS
    assert incident_assistant.WINDOW_MOST == 12
    assert "up to twelve proposals" in known["incidents_events_window"].what_it_does
    assert incident_assistant.MEMO_CALLS_MOST == 3
    assert "three calls at most" in known["incidents_memo_answer_tokens"].what_it_does
    wall = known["incidents_wall"].what_it_does
    assert "At eight, the most an incident holds" in wall
    assert known["incidents_most_cameras"].most == 8


@pytest.mark.django_db
def test_every_time_limit_doubles_while_the_model_thinks():
    for feature in (
        incident_assistant.FEATURE_EVENTS,
        incident_assistant.FEATURE_MEMO,
        incident_chat.FEATURE,
    ):
        settings_store.set_to("assistant_thinks", False)
        plain = assistant.time_limit(feature)
        assert plain == settings_store.time_limit_seconds(feature)
        settings_store.set_to("assistant_thinks", True)
        assert assistant.time_limit(feature) == 2 * plain


@pytest.mark.django_db
def test_propose_events_reaches_the_case_tab_and_stays_for_watch_phrases():
    known = settings_store.DEFINITIONS["incidents_propose"]
    assert "on a case's Proposed events tab" in known.what_it_does
    assert "While Watch phrases are listed, the button stays" in known.when_changed
    settings_store.set_to("folder_management", True)
    settings_store.set_to("incidents", True)
    settings_store.set_to("assistant_available", True)
    settings_store.set_to("incidents_propose", False)
    settings_store.set_to("incidents_watch_phrases", "gun")
    assert incident_assistant.proposer_offered()
    assert proposals.tab_offered()
    settings_store.set_to("incidents_watch_phrases", "")
    assert not incident_assistant.proposer_offered()
    assert not proposals.tab_offered()


def test_the_case_chronology_to_word_follows_the_stills_settings():
    known = settings_store.DEFINITIONS
    says = known["incidents_report_stills"].what_it_does
    assert "Chronology to Word" in says and "the three settings below" in says
    source = inspect.getsource(case_chronology.word)
    for key in (
        "incidents_report_stills",
        "incidents_report_still_height",
        "incidents_report_stills_most",
        "incidents_report_words_seconds",
    ):
        assert f'"{key}"' in source, key
    # The three stand under it on the page, in this order.
    order = [one.key for one in rows()]
    at = order.index("incidents_report_stills")
    assert order[at + 1 : at + 4] == [
        "incidents_report_still_height",
        "incidents_report_stills_most",
        "incidents_report_words_seconds",
    ]


@pytest.mark.django_db
def test_the_page_prints_only_the_lines_it_keeps(admin, client):
    signed_in(client, admin)
    page = client.get(reverse("panel-settings", args=["incidents"])).content.decode()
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


def test_the_documents_say_the_same():
    spec = (ROOT / "docs/spec/SPEC-PHASE-1.md").read_text(encoding="utf-8")
    catalogue = (ROOT / "docs/spec/ADMIN-SETTINGS-CATALOGUE.md").read_text(
        encoding="utf-8"
    )
    guide = (ROOT / "docs/admin-guide.md").read_text(encoding="utf-8")
    log = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    drawing = "docs/spec/mockups/phase-1-panel-help-text-incidents.html"
    assert drawing in spec
    assert "- **2026-12-18, v1.304.0, at the maintainer's word**" in spec
    assert "the Incidents page (v1.304.0" in catalogue
    # The heading gained v1.311.0 when the AI assistant page was reworded.
    assert "(v1.289.0, v1.290.0, v1.292.0, v1.293.0, v1.300.0, v1.304.0" in guide
    assert "## v1.304.0, 2026-12-18" in log
    assert (ROOT / drawing).exists()

"""v1.311.0: the help on the AI assistant page, in plain words.

The drawing is docs/spec/mockups/phase-1-panel-help-text-assistant.html (Phase
1 chapter 14; finding 14 of the Admin Panel review of 2026-12-14, after the
twelve pages of v1.289.0 to v1.304.0). Twenty-eight of the page's twenty-nine
settings are reworded to the same rules: what the setting does for the
users; no word about how the app is built; a "When changed" line only where
it says more than "from the next time"; staff are "users". Five things are
put right or said for the first time, each as the app behaves. One setting,
Speaker suggestion method, is read by nothing in the app and its words are
left as they were until the maintainer decides. No setting is added, removed
or renamed, and no range or default changes.
"""

from __future__ import annotations

import inspect
import re
from pathlib import Path

import pytest
from core import (
    assistant,
    case_chat,
    comparison,
    engine,
    panel,
    settings_store,
)
from core.models import User
from django.urls import reverse
from tests.helpers import signed_in

APP = Path(panel.__file__).resolve().parent.parent
ROOT = APP.parent
PASSWORD = "a-long-enough-password"

# Read by nothing in the app, so its words are left as they were.
UNREAD = "suggestion_method"
# The six switches whose line says what Off does.
KEPT = {
    "assistant_available",
    "chat_available",
    "chat_across_cases",
    "summary_available",
    "summaries_tonight_tick_default",
    "suggestions_available",
}
NAMES = [
    "AI assistant",
    "Chat",
    "Chat across cases",
    "Summary",
    "Summaries tonight starts ticked",
    "Speaker suggestions",
    "Speaker suggestion method",
    "Let the model think before answering",
    "Chat answer cap",
    "Summary answer cap, Short",
    "Summary answer cap, Standard",
    "Summary answer cap, Detailed",
    "Speaker suggestions answer cap",
    "Thinking allowance",
    "Chat time limit",
    "Summary time limit",
    "Translation time limit",
    "Speaker suggestions time limit",
    "Chat history",
    "Engine window",
    "Reading size",
    "Readings at once",
    "Background work at once",
    "Case chat answer cap, each part",
    "Case chat answer cap, combined",
    "Case chat question time limit",
    "Engine address",
    "Model name",
    "Model display name",
]


@pytest.fixture
def admin(db):
    who = User.objects.create_local_admin("it", PASSWORD)
    who.is_local = True
    who.admin_flag = True
    who.save()
    return who


def rows():
    return settings_store.page_settings(settings_store.ASSISTANT)


def reworded():
    return [one for one in rows() if one.key != UNREAD]


def test_no_setting_is_added_removed_or_renamed():
    assert sorted(one.name for one in rows()) == sorted(NAMES)
    assert len(rows()) == 29


def test_the_help_says_nothing_about_how_it_is_built():
    built = (
        "JSON",
        "ADR",
        "Phase",
        "chapter",
        "vLLM",
        "lanes",
        "v1.",
        "At once",
        "The next ",
        "small engine",
        "toggle",
    )
    for one in reworded():
        said = f"{one.what_it_does} {one.when_changed}"
        for word in built:
            assert word not in said, (one.key, word)
        # Staff are "users" on Panel pages (the maintainer, 2026-12-14).
        assert not re.search(r"\b(a person|people|somebody)\b", said), one.key
        assert one.what_it_does.endswith((".", '."')), one.key


def test_the_setting_nothing_reads_is_left_as_it_was():
    known = settings_store.DEFINITIONS[UNREAD]
    assert known.what_it_does.startswith("How Suggest names works out who")
    assert known.when_changed == "The next Suggest names."
    assert known.choices == ("evidence",)
    # Nothing outside the settings file names it. When something does, this
    # setting is read: reword it then, and take it out of UNREAD.
    for path in (APP / "core").glob("*.py"):
        if path.name != "settings_store.py":
            assert UNREAD not in path.read_text(encoding="utf-8"), path.name


def test_when_changed_is_kept_only_where_it_says_more():
    kept = {one.key for one in reworded() if one.when_changed}
    assert kept == KEPT
    known = settings_store.DEFINITIONS
    for key in KEPT:
        assert known[key].when_changed.startswith(("Off ", "Off: ")), key


def test_the_words_grow_only_in_the_switches():
    # 1,013 words before v1.311.0 and 1,204 as drawn: the rise is the eight
    # switches and the three engine settings, whose help was a few words.
    words = sum(
        len(one.what_it_does.split()) + len(one.when_changed.split()) for one in rows()
    )
    assert words <= 1210, words


@pytest.mark.django_db
def test_the_master_switch_names_what_it_turns_off():
    known = settings_store.DEFINITIONS["assistant_available"]
    for one in (
        "Summary",
        "the case chat",
        "speaker suggestions and the Speaker check",
        "vision",
        "translation to English",
        "Compare with the report",
        "its part in incidents",
    ):
        assert one in known.what_it_does, one
    assert "Test connection, on the Status page" in known.what_it_does
    assert known.default is False
    settings_store.set_to("assistant_available", False)
    told = assistant.features()
    for one in ("summary", "chat", "suggestions", "moments", "speaker_check"):
        assert told[one] is False, one


@pytest.mark.django_db
def test_chat_off_takes_compare_away_and_leaves_the_case_chat():
    known = settings_store.DEFINITIONS["chat_available"]
    assert "Compare with the report with it" in known.when_changed
    assert "have their own switches" in known.when_changed
    for key in ("assistant_available", "documents", "documents_compare"):
        settings_store.set_to(key, True)
    settings_store.set_to("folder_management", True)
    settings_store.set_to("chat_across_cases", True)
    settings_store.set_to("chat_available", True)
    assert comparison.on()
    settings_store.set_to("chat_available", False)
    assert not comparison.on()
    # The case chat does not need the Chat switch, as its own help says.
    assert case_chat.available()
    across = settings_store.DEFINITIONS["chat_across_cases"].what_it_does
    assert "does not need the Chat switch above" in across


def test_the_messages_are_quoted_as_the_app_says_them():
    known = settings_store.DEFINITIONS
    late = engine.WHAT_TO_SAY[engine.TIMEOUT]
    assert f'"{late}"' in known["chat_time_seconds"].what_it_does
    long = engine.WHAT_TO_SAY[engine.TOO_LONG]
    assert f'"{long}"' in known["engine_window_tokens"].what_it_does
    assert '"The answer was cut short."' in known["chat_answer_tokens"].what_it_does
    # The page that "says so" names the setting to turn off.
    assert "Let the model think before answering" in assistant.THOUGHT_IT_AWAY
    assert "the page says so" in known["thinking_allowance_tokens"].what_it_does


@pytest.mark.django_db
def test_engine_window_is_used_only_while_the_engine_does_not_say():
    known = settings_store.DEFINITIONS["engine_window_tokens"]
    assert "used only while the engine does not say" in known.what_it_does
    status = engine.EngineStatus.the_one()
    status.window_tokens = None
    status.save()
    assert engine.window() == settings_store.get("engine_window_tokens")
    status.window_tokens = 5000
    status.save()
    assert engine.window() == 5000


@pytest.mark.django_db
def test_thinking_doubles_the_limits_it_says_and_not_visions():
    known = settings_store.DEFINITIONS
    says = known["assistant_thinks"].what_it_does
    assert "Chat 4 minutes, Summary 10, speaker suggestions 6" in says
    assert "not Vision's" in says
    assert known["chat_time_seconds"].default == 120
    assert known["summary_time_seconds"].default == 300
    assert known["suggestions_time_seconds"].default == 180
    for feature in ("chat_turn", "summary", "speaker_suggestions", "translation"):
        settings_store.set_to("assistant_thinks", False)
        plain = assistant.time_limit(feature)
        settings_store.set_to("assistant_thinks", True)
        assert assistant.time_limit(feature) == 2 * plain, feature
    # Vision's calls take the setting as it stands.
    source = inspect.getsource(assistant)
    assert 'timeout=settings_store.time_limit_seconds("moment")' in source
    assert 'time_limit("moment")' not in source
    # And the allowance is added to a cap while it is on.
    assert "adds the Thinking allowance to every answer cap" in says
    assert assistant.cap(100) == 100 + settings_store.thinking_allowance()
    for key in (
        "chat_time_seconds",
        "summary_time_seconds",
        "translation_time_seconds",
        "suggestions_time_seconds",
        "case_chat_question_minutes",
    ):
        assert "Doubled while the model may think." in known[key].what_it_does, key


def test_what_else_the_help_points_at_is_there():
    known = settings_store.DEFINITIONS
    # The server's commands the Engine address names.
    address = known["engine_address"].what_it_does
    script = (ROOT / "transcribe").read_text(encoding="utf-8")
    assert '"./transcribe engine"' in address
    assert '"./transcribe engine local on"' in address
    assert "engine local on" in script
    # The tick, and the two settings that say when the night is.
    tick = known["summaries_tonight_tick_default"].what_it_does
    page = (APP / "templates" / "upload-settings.html").read_text(encoding="utf-8")
    assert "Write each recording's summary tonight" in tick
    assert "Write each recording's summary tonight" in page
    assert "between Overnight from and Overnight until on the Vision page" in tick
    assert known["vision_window_start"].name == "Overnight from"
    assert known["vision_window_end"].name == "Overnight until"
    assert known["vision_window_start"].page == settings_store.VISION
    # Four at once is the most either number goes to.
    assert "four things at once at most" in known["readings_at_once"].what_it_does
    assert known["readings_at_once"].most == 4
    assert known["background_at_once"].most == 4
    # The display name falls back to the setting above it on the page.
    order = [one.key for one in rows()]
    assert order.index("engine_model") + 1 == order.index("engine_display_name")
    assert "the Model name above" in known["engine_display_name"].what_it_does


@pytest.mark.django_db
def test_the_page_prints_only_the_lines_it_keeps(admin, client):
    signed_in(client, admin)
    page = client.get(reverse("panel-settings", args=["assistant"])).content.decode()
    printed = 0
    for one in rows():
        row = page.split(f'id="row-{one.key}"', 1)[1]
        # A row's own line, not a note the page prints under something else.
        for end in ('<div class="arow', "</details>", "</form>", "<h2"):
            row = row.split(end, 1)[0]
        has = '<div class="effect">' in row
        assert has == bool(one.when_changed), one.key
        printed += has
    assert printed == len(KEPT) + 1
    assert '<div class="effect"></div>' not in page


def test_the_documents_say_the_same():
    spec = (ROOT / "docs/spec/SPEC-PHASE-1.md").read_text(encoding="utf-8")
    catalogue = (ROOT / "docs/spec/ADMIN-SETTINGS-CATALOGUE.md").read_text(
        encoding="utf-8"
    )
    guide = (ROOT / "docs/admin-guide.md").read_text(encoding="utf-8")
    log = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    drawing = "docs/spec/mockups/phase-1-panel-help-text-assistant.html"
    assert drawing in spec
    assert "- **2026-12-27, v1.311.0, at the maintainer's word**" in spec
    assert "the AI assistant page (v1.311.0" in catalogue
    # A prefix: later pages add their release to the same heading.
    assert "v1.293.0, v1.300.0, v1.304.0, v1.311.0" in guide
    assert "## v1.311.0, 2026-12-27" in log
    assert (ROOT / drawing).exists()

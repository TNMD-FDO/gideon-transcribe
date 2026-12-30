"""v1.292.0: the help on three more settings pages, in plain words.

The drawing is docs/spec/mockups/phase-1-panel-help-text-transcription.html
(Phase 1 chapter 14; finding 14 of the Admin Panel review of 2026-12-14,
after Limits in v1.289.0 and four small pages in v1.290.0). Transcription
defaults, Speakers and Notices are reworded to the same rules: what the
setting does for the users and what is kept, hidden or deleted; no words
about how the app is built; a "When changed" line only where it says more
than "from the next time"; staff are "users", and "a person" stays where it
means someone in a case. No setting is added, removed or renamed, and no
range or default changes.

Three settings on Transcription defaults were left exactly as they were:
the app did not read them, which was reported to the maintainer with the
drawing. In v1.315.0, at the maintainer's word, they left the page.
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

# How many "When changed" lines each of the three pages prints.
LINES = {
    # Seven from v1.303.0, which added Second reading and its line; four
    # from v1.315.0, when the three settings nothing read left with theirs;
    # five from v1.320.0, which added Recogniser for uploads (ADR 0035).
    settings_store.TRANSCRIPTION: 5,
    settings_store.SPEAKERS: 5,
    settings_store.NOTICES: 0,
}
NAMES = {
    settings_store.TRANSCRIPTION: [
        "Translate mixed-language Recordings to English automatically",
        "Office Vocabulary",
        "Recogniser for uploads",
        "Second reading",
        "Whisper model for live recordings",
    ],
    settings_store.SPEAKERS: [
        "Speaker check",
        "Speaker check runs",
        "Speaker check window",
        "Speaker check answer cap",
        "Speaker check time limit",
        "Voices help the check",
        "Remember voices across a case",
        "Keep voices for the unit",
        "Call system",
        "Call system phrases",
    ],
    settings_store.NOTICES: [
        "Transcription notice",
        "Transcription notice, speakers told apart",
        "Sentence added when speakers were told apart",
        "Translation notice",
        "Translation notice, by the chat engine",
        "AI notice",
        "Sign-in page notice",
    ],
}
# Gone in v1.315.0: the app never read these three.
GONE = ("diarize_by_default", "translate_by_default", "preprocessing")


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
    # Twenty as reworded in v1.292.0, Second reading from v1.303.0, and
    # Recogniser for uploads from v1.320.0.
    assert len(reworded()) == 22


def test_the_three_the_app_never_read_are_gone():
    for key in GONE:
        assert key not in settings_store.DEFINITIONS, key
    # So that nobody looks for them, the Fixed rules fold says how it is.
    rules = " ".join(panel.FIXED_RULES)
    assert (
        "On the Upload page, Tell the speakers apart and Translate to English "
        "start unticked." in rules
    )
    assert "Every recording gets the Standard audio clean-up." in rules
    # And the Upload page no longer says IT sets what IT cannot set.
    upload = (APP / "templates/upload-settings.html").read_text(encoding="utf-8")
    assert '<span class="muted small">Standard</span>' in upload
    assert "set by IT" not in upload
    assert '<input type="checkbox" id="diarize">' in upload


def test_the_help_says_nothing_about_how_it_is_built():
    built = (
        "JSON",
        "container",
        "Provenance",
        "ADR",
        "v1.",
        "Phase",
        "chapter",
        "engine",
        "the service",
    )
    for one in reworded():
        said = f"{one.what_it_does} {one.when_changed}"
        for word in built:
            assert word not in said, (one.key, word)
        # Staff are "users" on Panel pages (the maintainer, 2026-12-14). "A
        # person" stays where it means someone in a case.
        assert not re.search(r"\b(people|People)\b", said), one.key
        assert one.what_it_does.endswith("."), one.key
        # A line that only says when ("The next check.") is not printed.
        only_when = re.fullmatch(r"The next [^.]*\.", one.when_changed)
        assert not (only_when and len(one.when_changed.split()) <= 8), one.key


def test_when_changed_is_kept_only_where_it_says_more():
    for page, lines in LINES.items():
        kept = [
            one.key for one in settings_store.page_settings(page) if one.when_changed
        ]
        assert len(kept) == lines, (page, kept)
    known = settings_store.DEFINITIONS
    for key in (
        "speaker_check_runs",
        "speaker_check_window_seconds",
        "speaker_check_answer_tokens",
        "speaker_check_time_seconds",
        "call_system_phrases",
    ):
        assert known[key].when_changed == "", key
    # A switch that deletes says so first.
    for key, starts in (
        ("remember_voices", "Off deletes every voice print the office holds"),
        ("unit_voices", "Off deletes every voice book at once"),
        ("speaker_check_available", "Off runs no check"),
    ):
        assert known[key].when_changed.startswith(starts), key


def test_what_the_help_now_says_outright():
    known = settings_store.DEFINITIONS
    mixed = known["translate_mixed"]
    assert "the words as spoken are not kept" in mixed.what_it_does
    assert "in its main language alone, with a warning" in mixed.when_changed
    words = known["office_vocabulary"]
    assert "so they are more likely to be spelt right" in words.what_it_does
    assert "Keep the list short" in words.what_it_does
    assert "not its words" in words.when_changed
    assert "600 seconds is ten minutes" in (
        known["speaker_check_window_seconds"].what_it_does
    )
    check = known["speaker_check_available"].what_it_does
    assert "Nothing moves until a user accepts one on the Speakers page" in check
    voices = known["voices_types"].what_it_does
    assert "agrees, is against or cannot tell" in voices
    assert "checked on words alone" in voices
    remember = known["remember_voices"].what_it_does
    assert "Nothing is named by the voice alone" in remember
    assert "never logged, exported or used in another case" in remember
    book = known["unit_voices"]
    assert "A unit reads and writes only its own book" in book.what_it_does
    assert "Voices leaves the menu" in book.when_changed
    call = known["call_system_available"]
    assert "the Call system, never a person" in call.what_it_does
    assert "three lines carry the phrases" in call.what_it_does
    assert call.when_changed.startswith("Transcripts already made do not change until")
    # A notice's gaps are said as what the app puts in them.
    for key, gaps in (
        ("transcription_notice", ("{model}",)),
        ("transcription_notice_speakers", ("{model}", "{voices}")),
        ("speaker_notice", ("{voices}",)),
        ("translation_notice", ("{language}", "{model}")),
        ("translation_notice_engine", ("{language}", "{model}")),
        ("ai_notice", ("{model}", "{date}")),
    ):
        said = known[key].what_it_does
        assert "the app puts" in said, key
        for gap in gaps:
            assert gap in said, (key, gap)
    assert "Leave it empty to show nothing." in known["sign_in_notice"].what_it_does


def test_the_words_are_about_as_many():
    # 1,141 words of help and "When changed" lines on the three pages before
    # v1.292.0. These pages were short of plain words, not long on spare
    # ones, so the count holds about level: 1,167 as drawn.
    three = [one for page in LINES for one in settings_store.page_settings(page)]
    words = sum(
        len(one.what_it_does.split()) + len(one.when_changed.split()) for one in three
    )
    # v1.303.0 added one setting, Second reading, and its 84 words; v1.320.0
    # another, Recogniser for uploads, and its 70.
    assert words <= 1180 + 84 + 70, words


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
    drawing = "docs/spec/mockups/phase-1-panel-help-text-transcription.html"
    assert drawing in spec
    assert "- **2026-12-17, v1.292.0, at the maintainer's word**" in spec
    assert "Transcription defaults, Speakers and Notices (v1.292.0" in catalogue
    assert "the app did not read" in catalogue
    # The heading gained v1.293.0 when two more pages were reworded.
    assert "(v1.289.0, v1.290.0, v1.292.0" in guide
    assert "## v1.292.0, 2026-12-17" in log
    assert (ROOT / drawing).exists()

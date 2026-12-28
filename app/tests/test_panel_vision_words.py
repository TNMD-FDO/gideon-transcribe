"""v1.312.0: the help on the Vision page, in plain words.

The drawing is docs/spec/mockups/phase-1-panel-help-text-vision.html (Phase 1
chapter 14; finding 14 of the Admin Panel review of 2026-12-14, the last
settings page, after the thirteen of v1.289.0 to v1.311.0). The page's
twenty-seven settings are reworded to the same rules: what the setting does
for the users; the words the pages use (description, enriched), not the
app's inside words (Moment, picture record, span); no word about how the app
is built; a "When changed" line only where it says more than "from the next
time". Four things are put right, each as the app behaves, and one of them
by mending the app (test_vision.py holds that test). No setting is added,
removed or renamed, and no range or default changes.

v1.315.0, at the maintainer's word: Picture record for summaries, in effect
a second master switch for Vision, is folded into the Vision switch and
leaves the page, which holds twenty-six settings and eight lines from then.
"""

from __future__ import annotations

import inspect
import re
from pathlib import Path

import pytest
from core import assistant, incidents, panel, settings_store, vision
from core.models import User
from django.urls import reverse
from tests.helpers import signed_in

APP = Path(panel.__file__).resolve().parent.parent
ROOT = APP.parent
PASSWORD = "a-long-enough-password"

# The seven switches whose line says what Off does (eight until v1.315.0).
SWITCHES = {
    "moments_available",
    "vision_tick_default",
    "moments_in_answers",
    "digests_available",
    "stamp_available",
    "exports_camera_section",
    "transcript_exports_camera_section",
}
# And the one line that says what a change does to videos already waiting.
KEPT = SWITCHES | {"vision_runs"}
NAMES = [
    "Vision",
    "Vision runs",
    "Overnight from",
    "Overnight until",
    "Enrich with vision starts ticked",
    "Summaries at once overnight",
    "Descriptions reach summaries and chat",
    "Description answer cap",
    "Description time limit",
    "Description frames a second",
    "Description frame height",
    "Description style",
    "Picture change threshold",
    "Loudness rise",
    "Gap between change points",
    "Longest stretch per description",
    "Shortest stretch per description",
    "Most descriptions per video",
    "Frames per description",
    "Digests",
    "Digest window",
    "Digest part cap",
    "Chat: descriptions near an asked time",
    "Read the camera's stamp",
    "Exports carry what the camera showed",
    "Transcript exports carry what the camera showed",
]


@pytest.fixture
def admin(db):
    who = User.objects.create_local_admin("it", PASSWORD)
    who.is_local = True
    who.admin_flag = True
    who.save()
    return who


def rows():
    return settings_store.page_settings(settings_store.VISION)


def test_no_setting_is_added_removed_or_renamed():
    assert sorted(one.name for one in rows()) == sorted(NAMES)
    assert len(rows()) == 26


def test_the_help_uses_the_pages_words_and_says_nothing_of_the_build():
    built = (
        "JSON",
        "ADR",
        "Phase",
        "chapter",
        "lanes",
        "v1.",
        "At once",
        "The next ",
        "Moments",
        "a Moment",
        "Describe the whole",
        "picture record",
        "span",
        "window",
        "engine call",
        "look-closer",
        "toggle",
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
    for key in SWITCHES:
        assert known[key].kind == settings_store.TOGGLE, key
        assert known[key].when_changed.startswith(("Off ", "Off: ", "Off, ")), key


def test_the_words_stay_about_as_many():
    # 1,110 words before v1.312.0 and 1,159 as drawn: the rise is the
    # switches, which now say what Off does.
    words = sum(
        len(one.what_it_does.split()) + len(one.when_changed.split()) for one in rows()
    )
    assert words <= 1165, words


@pytest.mark.django_db
def test_the_vision_switch_alone_decides_whether_videos_are_enriched():
    """Picture record for summaries was a second master switch under an older
    name: Off stopped all enriching. From v1.315.0 the Vision switch decides
    alone, and an old stored Off is never read."""
    assert "picture_record_available" not in settings_store.DEFINITIONS
    settings_store.set_to("assistant_available", True)
    settings_store.set_to("moments_available", True)
    assert assistant.record_on() and vision.tick(None)["offered"]
    settings_store.Setting.objects.create(
        key="picture_record_available", value=0, text=""
    )
    settings_store.forget("picture_record_available")
    assert assistant.record_on() and vision.tick(None)["offered"]
    settings_store.set_to("moments_available", False)
    assert not assistant.record_on()
    assert not vision.tick(None)["offered"]
    # Everything that enriches a video asks the one question.
    assert "assistant.record_on()" in inspect.getsource(vision.eligible)
    assert "record_on()" in inspect.getsource(assistant.queue_preparation)
    assert "picture_record_available" not in inspect.getsource(assistant)
    # And the Vision switch's own line already says what Off does.
    line = settings_store.DEFINITIONS["moments_available"].when_changed
    assert "enriches nothing" in line


@pytest.mark.django_db
def test_an_office_that_had_the_old_switch_off_is_moved_to_asked():
    """So that nothing starts enriching by surprise at the upgrade."""
    import importlib

    from django.apps import apps

    step = importlib.import_module("core.migrations.0138_one_vision_switch")
    # Left On, as it ships, or never touched: nothing is stored or moved.
    step.move_to_asked(apps, None)
    assert not settings_store.Setting.objects.filter(key="vision_runs").exists()
    settings_store.Setting.objects.create(
        key="picture_record_available", value=1, text=""
    )
    step.move_to_asked(apps, None)
    assert not settings_store.Setting.objects.filter(key="vision_runs").exists()
    # Off: Vision runs becomes "asked", whatever it was.
    settings_store.set_to("vision_runs", "overnight")
    settings_store.Setting.objects.filter(key="picture_record_available").update(
        value=0
    )
    step.move_to_asked(apps, None)
    settings_store.forget("vision_runs")
    assert settings_store.vision_runs() == "asked"
    # The old row is left alone.
    assert settings_store.Setting.objects.filter(
        key="picture_record_available", value=0
    ).exists()


@pytest.mark.django_db
def test_vision_off_and_asked_offer_no_tick():
    known = settings_store.DEFINITIONS
    assert "Off offers no Enrich with vision tick" in (
        known["moments_available"].when_changed
    )
    assert "It needs the AI assistant switch" in known["moments_available"].what_it_does
    assert "the upload page offers no tick" in known["vision_runs"].what_it_does
    settings_store.set_to("assistant_available", True)
    settings_store.set_to("moments_available", True)
    settings_store.set_to("vision_runs", "asked")
    assert not vision.tick(None)["offered"]
    settings_store.set_to("vision_runs", "overnight")
    assert vision.tick(None)["offered"]
    settings_store.set_to("assistant_available", False)
    assert not assistant.features()["moments"]


def test_vision_runs_says_what_the_app_now_does():
    """The line said waiting videos are queued at once under lands; the app
    did not do it until v1.312.0 (test_vision.py holds the test)."""
    line = settings_store.DEFINITIONS["vision_runs"].when_changed
    assert "are enriched at once, oldest first, when this moves to lands" in line
    assert "wait for an Admin when it moves to asked" in line
    source = inspect.getsource(vision.mind_the_night)
    assert "queue_the_waiting()" in source
    assert 'order_by("created")' in inspect.getsource(vision.waiting_tonight)


def test_the_overnight_hours_hold_what_the_help_says():
    known = settings_store.DEFINITIONS
    start = known["vision_window_start"].what_it_does
    assert "Vision goes first, then the summaries marked for tonight" in start
    assert "Speaker checks set to run overnight start at this time too" in start
    from core import speaker_check, summaries_tonight

    assert "vision.window()" in inspect.getsource(speaker_check.seconds_until_the_night)
    night = inspect.getsource(summaries_tonight.mind_the_night)
    assert 'vision_did in ("queued", "busy")' in night
    # Four at once is the most the night's summaries go to.
    assert "four things at once at most" in (
        known["summaries_at_once_overnight"].what_it_does
    )
    assert known["summaries_at_once_overnight"].most == summaries_tonight.AT_ONCE_MOST
    assert summaries_tonight.AT_ONCE_MOST == 4
    assert "its row says so" in known["vision_window_end"].what_it_does
    assert vision.NOT_REACHED == "not_reached"


def test_descriptions_off_means_no_digest_and_words_alone():
    line = settings_store.DEFINITIONS["moments_in_answers"].when_changed
    assert "written from the words alone, and no digest is made" in line
    assert "Descriptions are still made" in line
    prepare = inspect.getsource(assistant.prepare)
    assert "if digests_on() and moments_for_answers(transcript):" in prepare
    assert 'settings_store.get("moments_in_answers")' in inspect.getsource(
        assistant.moments_for_answers
    )
    # The record itself does not ask this switch.
    assert "moments_in_answers" not in inspect.getsource(assistant.record_on)


def test_a_description_is_never_given_the_doubled_limit():
    known = settings_store.DEFINITIONS["moments_time_seconds"]
    assert "Not doubled while the model may think" in known.what_it_does
    assert "Reading the camera's clock has the same limit" in known.what_it_does
    source = inspect.getsource(assistant)
    assert source.count('timeout=settings_store.time_limit_seconds("moment")') == 2
    assert 'time_limit("moment")' not in source


def test_the_digest_is_made_as_the_video_is_enriched():
    known = settings_store.DEFINITIONS
    said = known["digests_available"].what_it_does
    assert "made as the video is enriched" in said
    assert "when a summary is asked for" not in said
    assert "make_digest(" in inspect.getsource(assistant.prepare)
    # The same figure sizes a translation's stretches.
    from core import translation

    assert "no larger than this too" in known["digest_window_tokens"].what_it_does
    assert "settings_store.digest_window_tokens()" in inspect.getsource(
        translation._budget
    )
    assert known["digest_window_tokens"].default == 4000


def test_the_stamp_is_kept_with_the_recording_and_off_stops_the_early_reading():
    known = settings_store.DEFINITIONS
    said = known["stamp_available"].what_it_does
    assert "kept with the recording" in said and "on the transcript" not in said
    assert "recording.stamp is None and stamp_on()" in inspect.getsource(
        assistant.prepare
    )
    line = known["stamp_available"].when_changed
    assert "Stamp reads early on the Incidents page" in line
    early = known["incidents_stamp_early"]
    assert early.name == "Stamp reads early" and early.page == settings_store.INCIDENTS
    assert "assistant.stamp_on()" in inspect.getsource(incidents.stamp_early_on)


def test_what_else_the_help_points_at_is_there():
    known = settings_store.DEFINITIONS
    # The template that holds the description rules is named as its page
    # names it.
    assert 'The "Moment" template on the Templates page' in (
        known["moment_style"].what_it_does
    )
    assert assistant.PromptTemplate.DEFAULTS[assistant.PromptTemplate.MOMENT][0] == (
        "Moment"
    )
    # The figures the help quotes are the defaults.
    assert known["moments_answer_tokens"].default == 250
    assert "250 tokens" in known["moments_answer_tokens"].what_it_does
    assert known["moment_frame_height"].default == 360
    assert known["moment_interval_seconds"].default == 15
    assert (
        "at 15 seconds is 240 or more" in known["moment_interval_seconds"].what_it_does
    )
    # Past the most, the longest stretch allowed is doubled until they fit.
    assert "is doubled, and doubled again" in known["moment_interval_most"].what_it_does
    assert "ceiling *= 2" in inspect.getsource(assistant.record_spans)
    # The two export switches point the right way.
    assert "own switch below" in known["exports_camera_section"].when_changed
    order = [one.key for one in rows()]
    assert order.index("exports_camera_section") + 1 == order.index(
        "transcript_exports_camera_section"
    )
    assert known["transcript_exports_camera_section"].default is False


@pytest.mark.django_db
def test_the_page_prints_only_the_lines_it_keeps(admin, client):
    signed_in(client, admin)
    page = client.get(reverse("panel-settings", args=["vision"])).content.decode()
    printed = 0
    for one in rows():
        row = page.split(f'id="row-{one.key}"', 1)[1]
        # A row's own line, not a note the page prints under something else.
        for end in ('<div class="arow', "</details>", "</form>", "<h2"):
            row = row.split(end, 1)[0]
        has = '<div class="effect">' in row
        assert has == bool(one.when_changed), one.key
        printed += has
    assert printed == len(KEPT) == 8
    assert '<div class="effect"></div>' not in page


def test_the_documents_say_the_same():
    spec = (ROOT / "docs/spec/SPEC-PHASE-1.md").read_text(encoding="utf-8")
    four = (ROOT / "docs/spec/SPEC-PHASE-4.md").read_text(encoding="utf-8")
    catalogue = (ROOT / "docs/spec/ADMIN-SETTINGS-CATALOGUE.md").read_text(
        encoding="utf-8"
    )
    guide = (ROOT / "docs/admin-guide.md").read_text(encoding="utf-8")
    log = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    drawing = "docs/spec/mockups/phase-1-panel-help-text-vision.html"
    assert drawing in spec
    assert "- **2026-12-27, v1.312.0, at the maintainer's word**" in spec
    assert "the Vision page (v1.312.0" in catalogue
    assert "v1.304.0, v1.311.0 and v1.312.0)" in guide
    assert "## v1.312.0, 2026-12-27" in log
    # The rule the mend builds stands in its own chapter, with a line that
    # says when the app came to do it.
    assert "are queued at once, oldest first, when the position moves" in four
    assert "v1.312.0" in four
    assert (ROOT / drawing).exists()


# v1.316.0: four names and the heading over them, in the help's own words. The
# drawing is docs/spec/mockups/phase-1-panel-vision-renames.html.
RENAMED = {
    "moment_interval_seconds": "Longest stretch per description",
    "picture_shortest_span": "Shortest stretch per description",
    "moment_interval_most": "Most descriptions per video",
    "picture_frames_most": "Frames per description",
}


def test_the_four_are_named_in_the_words_their_help_uses():
    known = settings_store.DEFINITIONS
    for key, name in RENAMED.items():
        assert known[key].name == name, key
        assert known[key].group == "How a video is divided", key
        assert known[key].page == settings_store.VISION, key
    # They follow one another on the page, in the order they had.
    keys = [one.key for one in rows()]
    first = keys.index("moment_interval_seconds")
    assert keys[first : first + 4] == list(RENAMED)
    # No name or heading on the page says the old words any more.
    for one in rows():
        said = f"{one.name} {one.group}"
        assert "Picture record" not in said, one.key
        assert "span" not in said, one.key
        assert one.group != "The record", one.key
    # Only the words changed: what each is, and what it may be set to.
    assert (
        known["moment_interval_seconds"].default,
        known["moment_interval_seconds"].least,
        known["moment_interval_seconds"].most,
    ) == (15, 5, 600)
    assert (
        known["picture_shortest_span"].default,
        known["picture_shortest_span"].least,
        known["picture_shortest_span"].most,
    ) == (3, 1, 30)
    assert (
        known["moment_interval_most"].default,
        known["moment_interval_most"].least,
        known["moment_interval_most"].most,
    ) == (600, 5, 2000)
    assert (
        known["picture_frames_most"].default,
        known["picture_frames_most"].least,
        known["picture_frames_most"].most,
    ) == (16, 4, 64)


@pytest.mark.django_db
def test_the_page_shows_the_new_names_and_heading(client):
    who = User.objects.create_local_admin("it", PASSWORD)
    who.is_local = True
    who.admin_flag = True
    who.save()
    signed_in(client, who)
    page = client.get(reverse("panel-settings", args=["vision"])).content.decode()
    assert (
        '<h2 class="settings-group" id="part-how-a-video-is-divided">'
        "How a video is divided</h2>" in page
    )
    assert '<p class="jump-grp">How a video is divided</p>' in page
    assert ">The record<" not in page
    assert "Picture record:" not in page
    for name in RENAMED.values():
        assert name in page, name


def test_the_documents_name_the_four_as_the_page_does():
    spec = (ROOT / "docs/spec/SPEC-PHASE-1.md").read_text(encoding="utf-8")
    four = (ROOT / "docs/spec/SPEC-PHASE-4.md").read_text(encoding="utf-8")
    catalogue = (ROOT / "docs/spec/ADMIN-SETTINGS-CATALOGUE.md").read_text(
        encoding="utf-8"
    )
    log = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    drawing = "docs/spec/mockups/phase-1-panel-vision-renames.html"
    assert drawing in spec and drawing in four and drawing in catalogue
    assert "- **2026-12-28, v1.316.0, at the maintainer's word**" in spec
    assert "## v1.316.0, 2026-12-28" in log
    section = log.split("## v1.316.0, 2026-12-28", 1)[1].split("\n## v", 1)[0]
    assert "Models: unchanged" in section and "Database: unchanged" in section
    for name in RENAMED.values():
        assert f"| {name} |" in catalogue, name
        assert f"**{name}**" in four, name
        assert name in section, name
    assert (ROOT / drawing).exists()

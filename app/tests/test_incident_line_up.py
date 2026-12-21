"""v1.310.0: lining a camera up under its picture on the Incident page, and
the tray of the case's videos (Phase 13 chapter 15).

The rules checked here: the page's state gives each of the case's other
videos as a card of the tray, saying where Add will place it from and when
it ran; a video added from the tray joins without the count's line, and a
full Incident refuses in words; Keep is the act a placing by hand always
was, with its audit row, and brought back to its clock a camera reads From
its clock; and the page holds the foot under each picture, the step, the
tray and the guards, with the box of ticks gone.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from core import incidents, settings_store
from core.audit import Row
from core.cases import Case
from core.models import User
from core.recordings import Batch, MediaState, Recording
from tests.helpers import signed_in, stamp

PASSWORD = "a-long-enough-password"
APP = Path(__file__).resolve().parents[1]
ROOT = APP.parent


@pytest.fixture(autouse=True)
def switched_on(db):
    settings_store.set_to("folder_management", True)
    settings_store.set_to("incidents", True)


@pytest.fixture
def person(db):
    return User.objects.create_local_admin("asker", PASSWORD)


@pytest.fixture
def a_case(person):
    return Case.objects.create(owner=person, name="Traffic stop")


def video(person, case, title, *, seconds=600.0, read=None):
    recording = Recording.objects.create(
        batch=Batch.objects.create(user=person),
        user=person,
        case=case,
        title=title,
        original_filename=f"{title}.mp4",
        media_state=MediaState.READY,
        duration_seconds=seconds,
        playback_ready=True,
        stamp=read,
        probe={},
    )
    recording.folder.mkdir(parents=True, exist_ok=True)
    (recording.folder / "playback.mp4").write_bytes(b"not really media")
    return recording


def an_incident(person, case):
    first = video(person, case, "first", read=stamp("21:56:19", "BWC2-1"))
    second = video(person, case, "second", read=stamp("21:56:30", "BWC2-2"))
    incident = incidents.make(case, "Stop", [first, second], by=person)
    return incident, {one.recording.title: one for one in incident.cameras.all()}


# The tray's cards ---------------------------------------------------------------------


def test_the_state_gives_each_other_video_as_a_card(person, a_case, client):
    incident, _cams = an_incident(person, a_case)
    clocked = video(person, a_case, "third", read=stamp("21:57:00", "BWC2-3"))
    mute = video(person, a_case, "car park", seconds=900.0, read={})
    short = video(person, a_case, "doorbell", seconds=42.0, read=None)
    signed_in(client, person)
    page = client.get(f"/case/{a_case.pk}/incident/{incident.pk}")
    assert page.status_code == 200
    cards = {one["title"]: one for one in page.context["state"]["others"]}
    assert set(cards) == {"third", "car park", "doorbell"}

    # A clock read from its picture: the name the camera burned in, where
    # Add places it from, and the times it ran by that clock (the read was
    # two seconds in, so it began at 21:56:58).
    third = cards["third"]
    assert third["name"] == "BWC2-3" and third["recording"] == str(clocked.pk)
    assert third["lands"] == "clock" and third["lands_words"] == "From its clock"
    assert third["when"] == "21:56:58 to 22:06:58"
    assert third["still_url"] == f"/recording/{clocked.pk}/still"

    # No clock: the title for a name, and how long it is.
    assert cards["car park"]["name"] == "car park"
    assert cards["car park"]["lands"] == "none"
    assert cards["car park"]["lands_words"] == "No clock known"
    assert cards["car park"]["when"] == "15 minutes long"
    assert cards["doorbell"]["when"] == "42 seconds long"
    assert mute.pk != short.pk


def test_a_video_from_the_tray_joins_without_the_counts_line(person, a_case, client):
    incident, _cams = an_incident(person, a_case)
    third = video(person, a_case, "third", read=stamp("21:57:00", "BWC2-3"))
    mute = video(person, a_case, "car park", read={})
    signed_in(client, person)
    act = f"/case/{a_case.pk}/incident/{incident.pk}/act"

    said = client.post(
        act, {"action": "add", "recordings": [str(third.pk)], "tray": "1"}
    ).json()
    assert said["ok"] and not said.get("said")
    joined = {one["title"]: one for one in said["state"]["cameras"]}["third"]
    # Placed from its clock, so it plays in step at once.
    assert joined["synced"] and joined["placed"] == "clock"
    assert [one["title"] for one in said["state"]["others"]] == ["car park"]

    # A video with no clock gets the app's guess, as it always did: the
    # page then tries it where the line stands, and nothing is saved.
    said = client.post(
        act, {"action": "add", "recordings": [str(mute.pk)], "tray": "1"}
    ).json()
    guessed = {one["title"]: one for one in said["state"]["cameras"]}["car park"]
    assert not guessed["synced"] and guessed["placed"] == incidents.GUESS
    assert guessed["starts_at"] is not None and guessed["has_clock"] is False

    # Any other caller still hears the count.
    fourth = video(person, a_case, "fourth", read=stamp("21:58:00", "BWC2-4"))
    said = client.post(act, {"action": "add", "recordings": [str(fourth.pk)]}).json()
    assert said["said"] == "1 camera added."


def test_a_full_incident_refuses_the_tray_in_words(person, a_case, client):
    incident, _cams = an_incident(person, a_case)
    third = video(person, a_case, "third", read=stamp("21:57:00", "BWC2-3"))
    settings_store.set_to("incidents_most_cameras", 2)
    signed_in(client, person)
    act = f"/case/{a_case.pk}/incident/{incident.pk}/act"
    answer = client.post(
        act, {"action": "add", "recordings": [str(third.pk)], "tray": "1"}
    )
    assert answer.status_code == 400
    assert answer.json() == {
        "error": "An incident holds 2 cameras at most. Take one out to make room."
    }
    assert incident.cameras.count() == 2


# Keep ---------------------------------------------------------------------------------


def test_keep_is_a_placing_by_hand_and_back_at_its_clock_reads_so(
    person, a_case, client
):
    incident, cams = an_incident(person, a_case)
    signed_in(client, person)
    act = f"/case/{a_case.pk}/incident/{incident.pk}/act"
    second = cams["second"]
    assert second.starts_at == pytest.approx(11.0)
    before = Row.objects.count()

    # Two seconds earlier, kept: what the page posts at Keep.
    said = client.post(
        act,
        {"action": "place", "camera": second.pk, "how": "hand", "starts_at": "9.00"},
    ).json()
    kept = {one["title"]: one for one in said["state"]["cameras"]}["second"]
    assert kept["placed"] == "hand" and kept["placed_words"] == "Synced by hand"
    assert kept["starts_at"] == pytest.approx(9.0)
    # Where its own clock would put it rides along, for "2 seconds earlier
    # than its clock" under the picture.
    assert kept["clock_at"] == pytest.approx(11.0)
    assert Row.objects.count() == before + 1

    # Moved back to where its clock puts it, the page keeps it as From its
    # clock, which it is.
    said = client.post(
        act, {"action": "place", "camera": second.pk, "how": "clock"}
    ).json()
    back = {one["title"]: one for one in said["state"]["cameras"]}["second"]
    assert back["placed"] == "clock" and back["starts_at"] == pytest.approx(11.0)


# The page -----------------------------------------------------------------------------


def test_the_page_holds_the_foot_the_step_and_the_tray():
    page = (APP / "templates" / "incident.html").read_text(encoding="utf-8")
    script = (APP / "static" / "incident.js").read_text(encoding="utf-8")
    sheet = (APP / "static" / "app.css").read_text(encoding="utf-8")

    # The step beside Layout, and the tray over the pictures.
    assert "Earlier and Later move by" in page and 'id="lu-step"' in page
    for size in ("a tenth of a second", "1 second", "5 seconds"):
        assert f">{size}</option>" in page
    assert 'id="lu-add"' in page and ">Add videos</button>" in page
    assert 'id="lu-tray"' in page and "The videos of this case" in page
    assert (
        "Drag one down onto the pictures. Drag a picture up here to take it out."
        in page
    )
    assert "Done adding" in page
    assert page.index('id="lu-tray"') < page.index('id="wall"')

    # The box of ticks is gone, from the page, the script and the sheet.
    for gone in ('id="add-box"', 'id="add-list"', 'id="add-go"'):
        assert gone not in page
    assert "openAddBox" not in script and "previewSitting" not in script
    assert ".inc-check" not in sheet

    # Under a picture: Earlier, the ruler, Later, the line and the box.
    for words in (
        "This camera shows the moment after the others do: bring it earlier",
        "This camera shows the moment before the others do: move it later",
        "Drag left for earlier, right for later",
        "Save where it is now, for everybody who opens this incident",
        "Back to where it is kept; nothing is saved",
        '": tried, not kept yet."',
        '": not synced until you keep it."',
        '" than where it is kept"',
        '"As its clock says"',
        '"As its path file says"',
        '" is back where it is kept."',
        ", for everybody who opens this incident.",
        "Drag sideways to move this camera",
    ):
        assert words in script, words

    # A move not kept is in the way of an event, a clip and another
    # camera's Sync by hand, and the browser asks before the page is left.
    for before in ("making an event", "making a clip", "opening Sync by hand"):
        assert f'notKeptYet("{before}")' in script
    assert (
        "is moved and not kept yet. Press Keep or Put it back under its picture"
        in script
    )
    assert '"beforeunload"' in script

    # Keep is the act a placing by hand always was.
    keep = script[script.index("function keepTry(") :]
    keep = keep[: keep.index("\n  }\n")]
    assert 'how: "hand", starts_at: at.toFixed(2)' in keep
    assert 'how: "clock"' in keep

    # The tray adds one video at a time and says where it landed.
    assert 'action: "add", recordings: [recording], tray: "1"' in script
    assert "It plays in step with the others at once." in script
    assert "so it starts where the line stands." in script
    assert "Every video in this case is already here." in script
    assert "It is back in the tray; the recording stays in the case." in script

    # The page's own word for the old four buttons stays out of its words.
    assert (
        "nudge"
        not in script[script.index("function footFor(") :].split("// The player bar")[0]
    )

    # The sheet: the foot, the box, and where the foot is put away.
    for rule in (".lu-foot {", ".lu-kept {", ".inc-tile.lu-tried {"):
        assert rule in sheet
    assert ".inc-tile.film .lu-foot" in sheet
    assert ".inc-desk.by-hand .lu-foot" in sheet


def test_the_chapter_the_glossary_the_guide_and_the_changelog_say_so():
    spec = (ROOT / "docs" / "spec" / "SPEC-PHASE-13.md").read_text(encoding="utf-8")
    assert (
        "15. The Incident page: lining a camera up under its picture, and the tray"
        in spec
    )
    chapter = spec[spec.index("## 15. The Incident page") :]
    for part in (
        "### Words",
        "### Under each picture",
        "### The tray",
        "### A move not kept",
        "### What it changes in the chapters in force",
        "### Where this differs from the drawing",
        "### Tried before the Release",
        "Sources:",
    ):
        assert part in chapter, part
    glossary = (ROOT / "CONTEXT.md").read_text(encoding="utf-8")
    assert "From v1.310.0 (Phase 13 chapter 15)" in glossary
    assert "the **tray** over the pictures" in glossary
    guide = (ROOT / "docs" / "user-guide.md").read_text(encoding="utf-8")
    assert "**Lining a camera up under its picture, and adding videos**" in guide
    changes = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    section = changes[changes.index("## v1.310.0") : changes.index("## v1.309.0")]
    assert "Models: unchanged\nDatabase: unchanged" in section
    assert "Phase 13 chapter 15" in section

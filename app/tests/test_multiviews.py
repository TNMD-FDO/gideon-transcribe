"""v1.309.0: the Multiview, several videos of one Case side by side, in step.

The rules checked here (Phase 13 chapter 14): the Clips tab is three pages,
its Clips, its Compilations and its Multiviews; a member of the Case builds
a Multiview on the page where it plays, and it is kept at its first video;
a video lands where its Recording's clock puts it and one with no clock
known lands where the line stands; a camera moved Earlier or Later is moved
in that Multiview alone, and neither the Recording's clock nor an Incident
changes; it holds as many videos as the office's Cameras on the wall says;
a Clip cut from it is a several-camera Clip made by the maker Incident clips
use, carrying its own copy of each camera's place; Make an incident makes
an Incident of its videos with each camera where the Multiview has it; an
Admin who is not a member builds, changes and deletes as a member does
(v1.317.0), each opening on the audit log, and nobody else is told it is
there; and every act that makes or removes something writes one audit row that
carries no name.
"""

from __future__ import annotations

import datetime
import json
from pathlib import Path

import pytest
from core import clip_work, incidents, settings_store, tasks
from core.audit import Row
from core.cases import Case
from core.clips import Clip
from core.models import User
from core.multiviews import Multiview
from core.recordings import Batch, MediaState, Recording
from django.urls import reverse
from tests.helpers import signed_in, stamp

APP = Path(__file__).resolve().parents[1]
PASSWORD = "a long enough password 1"
DAY = datetime.date(2025, 11, 6)
EVENING = 20 * 3600 + 25 * 60  # 20:25:00


@pytest.fixture
def owner(db):
    return User.objects.from_directory("jsmith", display_name="J Smith")


@pytest.fixture
def stranger(db):
    return User.objects.from_directory("mjones", display_name="M Jones")


@pytest.fixture
def admin(db):
    return User.objects.create_local_admin("mv-admin", PASSWORD)


@pytest.fixture
def a_case(owner):
    settings_store.set_to("clips_available", True)
    settings_store.set_to("folder_management", True)
    settings_store.set_to("incidents", True)
    return Case.objects.create(owner=owner, name="Ramirez")


@pytest.fixture
def deferred(monkeypatch):
    """No clip goes to the queue; what would have gone is remembered."""
    seen = []

    class Deferrer:
        def defer(self, **fields):
            seen.append(fields)

    monkeypatch.setattr(tasks.render_clip, "configure", lambda **o: Deferrer())
    monkeypatch.setattr(tasks.render_clip, "defer", lambda **f: seen.append(f))
    return seen


def a_video(person, case, title, second=None, length=600.0, video=True):
    """A video of the Case, placed on the case's clock at `second` of the
    evening's day when one is given."""
    recording = Recording.objects.create(
        batch=Batch.objects.create(user=person),
        user=person,
        case=case,
        title=title,
        original_filename="stop.mp4" if video else "call.m4a",
        media_state=MediaState.READY,
        playback_ready=True,
        duration_seconds=length,
        clock_date=DAY if second is not None else None,
        clock_start=second,
        clock_how="hand" if second is not None else "",
    )
    recording.folder.mkdir(parents=True, exist_ok=True)
    name = "playback.mp4" if video else "playback.m4a"
    (recording.folder / name).write_bytes(b"not really a film")
    return recording


def act(client, case, **body):
    return client.post(
        reverse("multiview-act", args=[case.pk]),
        data=json.dumps(body),
        content_type="application/json",
    )


def built(client, case, *videos):
    """A Multiview of these videos, built as the page builds one."""
    state = None
    for video in videos:
        answer = act(
            client,
            case,
            do="add",
            video=str(video.pk),
            id=state["id"] if state else "",
        )
        assert answer.status_code == 200, answer.content
        state = answer.json()["state"]
    return Multiview.objects.get(pk=state["id"]), state


def start_of(state, video):
    return next(one for one in state["cameras"] if one["id"] == str(video.pk))


# The Clips tab's three pages ---------------------------------------------------


def test_the_clips_tab_is_three_pages(client, owner, a_case):
    one = a_video(owner, a_case, "Officer 1", EVENING)
    two = a_video(owner, a_case, "Officer 2", EVENING + 30)
    signed_in(client, owner)
    built(client, a_case, one, two)
    base = reverse("case", args=[a_case.pk])

    clips = client.get(f"{base}?tab=clips").content.decode()
    for page in ("Clips", "Compilations", "Multiviews"):
        assert f">{page} <span" in clips
    assert "No clips in this case yet" in clips
    assert "mv-cards" not in clips

    compilations = client.get(f"{base}?tab=clips&page=compilations").content.decode()
    assert "No compilations in this case yet" in compilations
    assert "mv-cards" not in compilations

    page = client.get(f"{base}?tab=clips&page=multiviews").content.decode()
    assert "A multiview is several videos of this case playing side by side" in page
    assert "Multiview 1" in page and "2 cameras" in page
    assert "Thursday 6 November 2025, 20:25 to 20:35" in page
    assert "New multiview" in page
    # An address nobody offers falls back to the Clips.
    assert (
        "No clips in this case yet"
        in client.get(f"{base}?tab=clips&page=elsewhere").content.decode()
    )


def test_with_clips_off_there_is_no_multiview(client, owner, a_case):
    one = a_video(owner, a_case, "Officer 1", EVENING)
    signed_in(client, owner)
    multiview, _ = built(client, a_case, one)
    settings_store.set_to("clips_available", False)
    assert client.get(reverse("multiview", args=[multiview.pk])).status_code == 404
    assert client.get(reverse("multiview-new", args=[a_case.pk])).status_code == 404
    assert act(client, a_case, do="add", video=str(one.pk)).status_code == 404


# Building one ------------------------------------------------------------------


def test_opening_the_page_keeps_nothing_and_the_first_video_does(client, owner, a_case):
    one = a_video(owner, a_case, "Officer 1", EVENING)
    a_video(owner, a_case, "A call", video=False)
    signed_in(client, owner)
    page = client.get(reverse("multiview-new", args=[a_case.pk]))
    assert page.status_code == 200
    assert Multiview.objects.count() == 0
    told = page.context["state"]
    # The tray offers the videos, never a recording of sound alone.
    assert [video["name"] for video in told["tray"]] == ["Officer 1"]
    assert told["tray"][0]["placed"] == "Placed by hand"
    assert told["tray"][0]["when"] == "20:25:00 to 20:35:00"

    multiview, state = built(client, a_case, one)
    assert multiview.name == "Multiview 1" and multiview.made_by_name == "J Smith"
    assert state["tray"] == [] and state["clocked"]
    assert state["day"] == "Thursday 6 November 2025"
    made = Row.objects.filter(event="Multiview created")
    assert made.count() == 1
    assert "Multiview 1" not in json.dumps(made.get().details, default=str)
    assert made.get().object_label == "1 video"


def test_a_change_that_cannot_be_made_keeps_no_empty_multiview(client, owner, a_case):
    elsewhere = Case.objects.create(owner=owner, name="Another")
    other = a_video(owner, elsewhere, "Not this case's", EVENING)
    signed_in(client, owner)
    answer = act(client, a_case, do="add", video=str(other.pk))
    assert answer.status_code == 400
    assert answer.json()["error"] == "That video is not in this case any more."
    assert Multiview.objects.count() == 0
    assert act(client, a_case, do="rename", name="No").json()["error"] == (
        "Drag a video in first."
    )


def test_videos_land_from_their_clocks_and_one_without_lands_at_the_line(
    client, owner, a_case
):
    one = a_video(owner, a_case, "Officer 1", EVENING)
    two = a_video(owner, a_case, "Officer 2", EVENING + 52)
    none = a_video(owner, a_case, "Car park", None, length=300.0)
    signed_in(client, owner)
    multiview, state = built(client, a_case, one, two)
    first, second = start_of(state, one), start_of(state, two)
    assert second["start"] - first["start"] == 52.0
    assert first["has_clock"] and first["placed"] == "Placed by hand"
    assert state["together"] == [second["start"], first["start"] + 600.0]

    at = first["start"] + 120.0
    answer = act(
        client, a_case, do="add", video=str(none.pk), id=str(multiview.pk), at=at
    )
    landed = start_of(answer.json()["state"], none)
    assert landed["start"] == at and not landed["has_clock"]
    assert landed["placed"] == "No clock known"
    # Added a second time, it is there once.
    again = act(client, a_case, do="add", video=str(none.pk), id=str(multiview.pk))
    assert len(again.json()["state"]["cameras"]) == 3


def test_a_stamp_read_from_the_picture_places_a_video(client, owner, a_case):
    read = a_video(owner, a_case, "Read", None)
    read.stamp = {**stamp("20:26:10", "AXON 7"), "date": "11/06/2025", "at": 0.0}
    read.save(update_fields=["stamp"])
    signed_in(client, owner)
    _, state = built(client, a_case, read)
    camera = state["cameras"][0]
    assert camera["name"] == "AXON 7" and camera["placed"] == "From its clock"
    assert camera["start"] % 86400 == 20 * 3600 + 26 * 60 + 10


def test_the_first_clock_brings_the_unclocked_videos_to_it(client, owner, a_case):
    none = a_video(owner, a_case, "Car park", None, length=300.0)
    other = a_video(owner, a_case, "Shop", None, length=300.0)
    one = a_video(owner, a_case, "Officer 1", EVENING)
    signed_in(client, owner)
    multiview, state = built(client, a_case, none)
    assert not state["clocked"] and state["day"] == ""
    answer = act(
        client, a_case, do="add", video=str(other.pk), id=str(multiview.pk), at=40.0
    )
    assert start_of(answer.json()["state"], other)["start"] == 40.0
    answer = act(client, a_case, do="add", video=str(one.pk), id=str(multiview.pk))
    state = answer.json()["state"]
    clocked = start_of(state, one)["start"]
    # They keep their distance from each other and sit with the clock.
    assert start_of(state, none)["start"] == clocked
    assert start_of(state, other)["start"] == clocked + 40.0
    assert state["clocked"] and state["until"] - state["from"] == 600.0


def test_it_holds_as_many_videos_as_the_wall(client, owner, a_case):
    settings_store.set_to("incidents_wall", 2)
    videos = [a_video(owner, a_case, f"Officer {n}", EVENING + n) for n in range(3)]
    signed_in(client, owner)
    multiview, state = built(client, a_case, videos[0], videos[1])
    assert state["most"] == 2
    answer = act(
        client, a_case, do="add", video=str(videos[2].pk), id=str(multiview.pk)
    )
    assert answer.status_code == 400
    assert answer.json()["error"] == "A multiview holds 2 videos at most."
    assert multiview.cameras.count() == 2


# Moving, arranging, naming -----------------------------------------------------


def test_a_move_is_the_multiviews_own(client, owner, a_case):
    one = a_video(owner, a_case, "Officer 1", EVENING)
    two = a_video(owner, a_case, "Officer 2", EVENING + 52)
    signed_in(client, owner)
    multiview, before = built(client, a_case, one, two)
    incident = incidents.make(a_case, "The stop", [one, two], by=owner)
    places = {
        camera.recording_id: camera.starts_at for camera in incident.cameras.all()
    }
    second, state = built(client, a_case, one, two)

    answer = act(
        client, a_case, do="move", video=str(two.pk), moved=-2.04, id=str(multiview.pk)
    )
    after = answer.json()["state"]
    moved = start_of(after, two)
    # To the tenth of a second.
    assert moved["moved"] == -2.0 and moved["placed"] == "Moved by hand"
    assert moved["start"] == start_of(before, two)["start"] - 2.0
    assert start_of(after, one)["moved"] == 0.0

    two.refresh_from_db()
    assert (two.clock_date, two.clock_start, two.clock_how) == (
        DAY,
        EVENING + 52,
        "hand",
    )
    assert {
        camera.recording_id: camera.starts_at for camera in incident.cameras.all()
    } == places
    # Another Multiview of the same videos is where it was.
    page = client.get(reverse("multiview", args=[second.pk]))
    assert start_of(page.context["state"], two)["moved"] == 0.0

    back = act(
        client, a_case, do="move", video=str(two.pk), moved=0, id=str(multiview.pk)
    )
    assert start_of(back.json()["state"], two)["placed"] == "Placed by hand"


def test_order_layout_sound_name_and_take_out(client, owner, a_case):
    one = a_video(owner, a_case, "Officer 1", EVENING)
    two = a_video(owner, a_case, "Officer 2", EVENING + 5)
    three = a_video(owner, a_case, "Officer 3", EVENING + 9)
    signed_in(client, owner)
    multiview, state = built(client, a_case, one, two)
    key = str(multiview.pk)
    assert state["sound"] == str(one.pk)

    # Dropped on a picture, a video goes in front of it.
    answer = act(
        client, a_case, do="add", video=str(three.pk), before=str(one.pk), id=key
    )
    assert [c["name"] for c in answer.json()["state"]["cameras"]] == [
        "Officer 3",
        "Officer 1",
        "Officer 2",
    ]
    answer = act(client, a_case, do="order", order=[str(two.pk), str(one.pk)], id=key)
    assert [c["name"] for c in answer.json()["state"]["cameras"]] == [
        "Officer 2",
        "Officer 1",
        "Officer 3",
    ]
    assert act(client, a_case, do="layout", layout="large", id=key).json()["state"][
        "layout"
    ] == ("large")
    assert act(client, a_case, do="layout", layout="9", id=key).status_code == 400
    assert act(client, a_case, do="sound", video=str(two.pk), id=key).json()["state"][
        "sound"
    ] == str(two.pk)
    named = act(client, a_case, do="rename", name="  The   stop ", id=key)
    assert named.json()["state"]["name"] == "The stop"
    assert act(client, a_case, do="rename", name=" ", id=key).status_code == 400

    # The camera that is heard is taken out: the first is heard instead.
    out = act(client, a_case, do="take_out", video=str(two.pk), id=key)
    state = out.json()["state"]
    assert [c["name"] for c in state["cameras"]] == ["Officer 1", "Officer 3"]
    assert state["sound"] == str(one.pk)
    assert [video["name"] for video in state["tray"]] == ["Officer 2"]


def test_an_incidents_cameras_come_in_where_the_incident_has_them(
    client, owner, a_case
):
    one = a_video(owner, a_case, "Officer 1", EVENING)
    two = a_video(owner, a_case, "Officer 2", EVENING + 52)
    signed_in(client, owner)
    incident = incidents.make(a_case, "The stop", [one, two], by=owner)
    cameras = {camera.recording_id: camera for camera in incident.cameras.all()}
    if cameras[one.pk].starts_at is None or cameras[two.pk].starts_at is None:
        incidents.place_by_hand(cameras[one.pk], 0.0, by=owner)
        incidents.place_by_hand(cameras[two.pk], 52.0, by=owner)
    # In the Incident, Officer 2 was put three seconds later by hand.
    cameras[two.pk].refresh_from_db()
    cameras[one.pk].refresh_from_db()
    incidents.place_by_hand(
        cameras[two.pk], float(cameras[one.pk].starts_at) + 55.0, by=owner
    )
    answer = act(client, a_case, do="incident", incident=str(incident.pk))
    assert answer.status_code == 200, answer.content
    state = answer.json()["state"]
    first, second = start_of(state, one), start_of(state, two)
    assert second["start"] - first["start"] == 55.0
    assert second["moved"] == 3.0 and first["moved"] == 0.0
    page = client.get(reverse("multiview", args=[state["id"]]))
    assert page.context["mv"]["incidents"] == [
        {"id": str(incident.pk), "name": "The stop", "count": 2}
    ]


# A clip from it ----------------------------------------------------------------


def a_clip_of(client, multiview, **body):
    return client.post(
        reverse("multiview-clip", args=[multiview.pk]),
        data=json.dumps(body),
        content_type="application/json",
    )


def test_a_clip_carries_each_cameras_place(client, owner, a_case, deferred):
    one = a_video(owner, a_case, "Officer 1", EVENING)
    two = a_video(owner, a_case, "Officer 2", EVENING + 52)
    signed_in(client, owner)
    multiview, state = built(client, a_case, one, two)
    act(client, a_case, do="move", video=str(two.pk), moved=-2, id=str(multiview.pk))
    start = start_of(state, one)["start"]
    answer = a_clip_of(
        client,
        multiview,
        **{"from": start + 100.0, "until": start + 130.0},
        cameras=[str(two.pk), str(one.pk)],
        sound=str(two.pk),
        layout="grid",
        title="The door is opened",
    )
    assert answer.status_code == 200, answer.content
    assert answer.json()["said"] == (
        "Saved. The clip is being made and is on the Clips page."
    )
    clip = Clip.objects.get()
    assert clip.recording == two and clip.multiview == multiview
    assert clip.title == "The door is opened"
    # On the sound camera's own clock: it starts 50 seconds after Officer 1.
    assert (clip.start, clip.end) == (50.0, 80.0)
    picture = clip.picture
    assert picture["from_multiview"] and picture["layout"] == "grid"
    assert picture["clock"] == EVENING + 100 and picture["burn_clock"]
    # In the order of the pictures on the page, whatever order was sent.
    assert [(c["recording"], c["offset"]) for c in picture["cameras"]] == [
        (str(one.pk), 100.0),
        (str(two.pk), 50.0),
    ]
    assert clip.span == "20:26:40 to 20:27:10"
    assert clip.from_event == "from the multiview Multiview 1"
    assert deferred == [{"clip_id": str(clip.pk)}]
    assert answer.json()["state"]["clips"] == [
        {
            "id": str(clip.pk),
            "title": "The door is opened",
            "from": start + 100.0,
            "until": start + 130.0,
        }
    ]
    # The maker Incident clips use reads it as it stands.
    tiles, sound, why = clip_work.tiles_of(clip)
    assert why == "" and sound == 1
    assert [tile.offset for tile in tiles] == [100.0, 50.0]
    row = Row.objects.get(event="Clip created")
    assert row.details["way"] == "from a multiview" and row.details["cameras"] == 2
    assert "door" not in json.dumps(row.details, default=str)

    # A later move changes the Multiview and not the Clip.
    act(client, a_case, do="move", video=str(two.pk), moved=9, id=str(multiview.pk))
    clip.refresh_from_db()
    assert clip.picture["cameras"][1]["offset"] == 50.0

    # The Clips page says where it is from, and the Multiview deleted leaves it.
    tab = client.get(reverse("case", args=[a_case.pk]) + "?tab=clips").content.decode()
    assert "from the multiview Multiview 1" in tab and "Open the multiview" in tab
    assert (
        client.post(reverse("multiview-delete", args=[multiview.pk])).status_code == 200
    )
    clip.refresh_from_db()
    assert clip.multiview is None
    assert clip.from_event == "from a multiview since deleted"


def test_what_a_clip_refuses(client, owner, a_case, deferred):
    one = a_video(owner, a_case, "Officer 1", EVENING)
    two = a_video(owner, a_case, "Officer 2", EVENING + 300, length=60.0)
    signed_in(client, owner)
    multiview, state = built(client, a_case, one, two)
    start = start_of(state, one)["start"]
    both = [str(one.pk), str(two.pk)]

    def refused(**body):
        answer = a_clip_of(client, multiview, **body)
        assert answer.status_code == 400, answer.content
        return answer.json()["error"]

    span = {"from": start + 10.0, "until": start + 40.0}
    assert refused(**{"from": start, "until": start + 0.5}, cameras=both) == (
        "A clip is at least one second long."
    )
    longest = settings_store.longest_clip_seconds()
    assert "A clip may be up to" in refused(
        **{"from": start, "until": start + longest + 5}, cameras=both
    )
    assert refused(**span, cameras=[]) == "Tick at least one camera."
    assert refused(**span, cameras=both, sound=str(one.pk)) == (
        "Officer 2 is not running then. Untick it, or mark another stretch."
    )
    assert refused(**span, cameras=[str(one.pk)], sound=str(two.pk)) == (
        "The sound must come from one of the clip's cameras."
    )
    assert Clip.objects.count() == 0 and deferred == []


def test_a_clip_with_no_clock_burns_none(client, owner, a_case, deferred):
    one = a_video(owner, a_case, "Car park", None)
    two = a_video(owner, a_case, "Shop", None)
    signed_in(client, owner)
    multiview, _ = built(client, a_case, one, two)
    answer = a_clip_of(
        client,
        multiview,
        **{"from": 10.0, "until": 20.0},
        cameras=[str(one.pk), str(two.pk)],
        sound=str(one.pk),
        layout="focus",
        burn_clock=True,
    )
    assert answer.status_code == 200, answer.content
    picture = Clip.objects.get().picture
    assert picture["clock"] is None and picture["burn_clock"] is False
    assert picture["layout"] == "focus"


# Make an incident --------------------------------------------------------------


def test_make_an_incident_puts_each_camera_where_the_multiview_has_it(
    client, owner, a_case
):
    one = a_video(owner, a_case, "Officer 1", EVENING)
    two = a_video(owner, a_case, "Officer 2", EVENING + 52)
    none = a_video(owner, a_case, "Car park", None, length=300.0)
    signed_in(client, owner)
    multiview, state = built(client, a_case, one, two)
    key = str(multiview.pk)
    assert state["incident"] == {"offered": True, "ready": True, "why": ""}
    base = start_of(state, one)["start"]
    act(client, a_case, do="add", video=str(none.pk), id=key, at=base + 90.0)
    act(client, a_case, do="move", video=str(two.pk), moved=-2, id=key)
    act(client, a_case, do="rename", name="The stop", id=key)

    answer = client.post(reverse("multiview-incident", args=[multiview.pk]))
    assert answer.status_code == 200, answer.content
    incident = incidents.Incident.objects.get()
    assert answer.json()["url"] == incident.url()
    assert incident.name == "The stop"
    places = {
        camera.recording_id: float(camera.starts_at)
        for camera in incident.cameras.all()
    }
    assert places[two.pk] - places[one.pk] == 50.0
    assert places[none.pk] - places[one.pk] == 90.0
    # The Multiview stays as it is, and the Recording's clock is untouched.
    assert Multiview.objects.filter(pk=multiview.pk).exists()
    two.refresh_from_db()
    assert two.clock_start == EVENING + 52
    row = Row.objects.get(event="incident made")
    assert row.details["way"] == "from a multiview"


def test_when_an_incident_is_not_offered_or_not_ready(client, owner, a_case):
    one = a_video(owner, a_case, "Officer 1", EVENING)
    two = a_video(owner, a_case, "Officer 2", EVENING + 52)
    signed_in(client, owner)
    multiview, state = built(client, a_case, one)
    assert state["incident"] == {
        "offered": True,
        "ready": False,
        "why": "An incident needs two videos.",
    }
    answer = client.post(reverse("multiview-incident", args=[multiview.pk]))
    assert answer.status_code == 400
    assert answer.json()["error"] == "An incident needs two videos."

    act(client, a_case, do="add", video=str(two.pk), id=str(multiview.pk))
    settings_store.set_to("incidents", False)
    page = client.get(reverse("multiview", args=[multiview.pk]))
    assert page.context["state"]["incident"]["offered"] is False
    assert "Make an incident" not in page.content.decode()
    assert (
        client.post(reverse("multiview-incident", args=[multiview.pk])).status_code
        == 403
    )
    assert incidents.Incident.objects.count() == 0


# Who may -----------------------------------------------------------------------


def test_an_admin_builds_in_any_case_and_a_stranger_is_told_nothing(
    client, owner, admin, stranger, a_case, deferred
):
    one = a_video(owner, a_case, "Officer 1", EVENING)
    two = a_video(owner, a_case, "Officer 2", EVENING + 52)
    signed_in(client, owner)
    multiview, _ = built(client, a_case, one, two)
    key = str(multiview.pk)

    signed_in(client, stranger)
    assert client.get(reverse("multiview", args=[multiview.pk])).status_code == 404
    assert client.get(reverse("multiview-new", args=[a_case.pk])).status_code == 404
    assert act(client, a_case, do="rename", name="Mine", id=key).status_code == 404
    assert (
        client.post(reverse("multiview-delete", args=[multiview.pk])).status_code == 404
    )

    signed_in(client, admin)
    page = client.get(reverse("multiview", args=[multiview.pk]))
    assert page.status_code == 200
    text = page.content.decode()
    assert page.context["state"]["may_change"] is True
    for control in ("mv-traybtn", "mv-rename", "mv-clip", "mv-make-incident"):
        assert f'id="{control}"' in text
    # Opening somebody else's is on the audit log, with whose it was.
    looked = Row.objects.filter(event="admin access", affected_user_id=owner.pk)
    assert looked.count() == 1

    # The way in: the card on the Multiviews page, and the page behind it.
    tab = client.get(
        reverse("case", args=[a_case.pk]) + "?tab=clips&page=multiviews"
    ).content.decode()
    assert "Drag the videos in and watch them line up." in tab
    before = looked.count()
    assert client.get(reverse("multiview-new", args=[a_case.pk])).status_code == 200
    assert looked.count() == before + 1

    # An Admin's act is not use, so the Retention clock does not move.
    clock = Case.objects.get(pk=a_case.pk).last_activity
    theirs, state = built(client, a_case, one, two)
    assert theirs.user_id == admin.pk
    made = Row.objects.filter(event="Multiview created", actor_user_id=admin.pk).get()
    assert made.affected_user_id == owner.pk
    moved = act(client, a_case, do="move", video=str(two.pk), moved=5, id=key)
    assert moved.status_code == 200
    assert multiview.cameras.get(recording=two).moved == 5.0
    start = start_of(state, two)["start"]
    cut = a_clip_of(
        client,
        theirs,
        **{"from": start + 10.0, "until": start + 20.0},
        cameras=[str(one.pk), str(two.pk)],
        sound=str(one.pk),
        layout="grid",
    )
    assert cut.status_code == 200, cut.content
    assert Clip.objects.get().user_id == admin.pk
    assert (
        client.post(reverse("multiview-incident", args=[theirs.pk])).status_code == 200
    )
    assert a_case.incidents.count() == 1
    assert Case.objects.get(pk=a_case.pk).last_activity == clock

    assert (
        client.post(reverse("multiview-delete", args=[multiview.pk])).status_code == 200
    )
    assert not Multiview.objects.filter(pk=multiview.pk).exists()
    assert Row.objects.filter(event="Multiview deleted").count() == 1


def test_a_video_moved_to_another_case_leaves_the_multiview(client, owner, a_case):
    one = a_video(owner, a_case, "Officer 1", EVENING)
    two = a_video(owner, a_case, "Officer 2", EVENING + 52)
    signed_in(client, owner)
    multiview, _ = built(client, a_case, one, two)
    two.case = Case.objects.create(owner=owner, name="Another")
    two.save(update_fields=["case"])
    page = client.get(reverse("multiview", args=[multiview.pk]))
    assert [c["name"] for c in page.context["state"]["cameras"]] == ["Officer 1"]


# The page and its script -------------------------------------------------------


def test_the_page_carries_the_drawings_words(client, owner, a_case):
    one = a_video(owner, a_case, "Officer 1", EVENING)
    signed_in(client, owner)
    multiview, _ = built(client, a_case, one)
    text = client.get(reverse("multiview", args=[multiview.pk])).content.decode()
    for words in (
        "The videos of this case",
        "Drag one down into the multiview.",
        "Done adding",
        "Back 5 s",
        "Forward 5 s",
        "Earlier and Later move by",
        "a tenth of a second",
        "One large",
        "A clip from this multiview",
        "The time of day burned in",
        "Each camera's name burned in",
        "Drag the line to move",
        "Kept as you go",
        "Make an incident",
    ):
        assert words in text, words
    script = (APP / "static" / "multiview.js").read_text(encoding="utf-8")
    for words in (
        "Earlier",
        "Later",
        "Put it back",
        "Hear this",
        "Take out",
        "Moved by hand",
        "As its clock says",
        "Where it landed",
        "Drag a video here from the tray above",
        "End the clip here",
        "Clips cut from it",
        "Swapped. A clip cut now is drawn in this order.",
        "Taken out. It is back in the tray.",
    ):
        assert words in script, words
    for name in ("multiview.js", "multiviews-tab.js"):
        assert "innerHTML" not in (APP / "static" / name).read_text(encoding="utf-8")

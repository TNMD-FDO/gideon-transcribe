"""v1.255.0: scrubbing through an Incident's cameras, and Sync by hand
(Phase 13 chapter 10).

The rules checked here: a few seconds of a camera's kept sound come back as
a hundred levels a second, silence where the sound has not begun or has
ended; the sharp sounds of a stretch are where the sound jumps, no two
within a second; the page's endpoint gives both to a person with standing
and nobody else, says so when a camera keeps no sound, stores nothing and
writes no audit row; a camera says where its own clock would put it; and
the page holds the strip's grip, the steps, the keys and the Sync by hand
box, with the four nudges and the drag of a bar that asked to confirm gone.
"""

from __future__ import annotations

import wave
from pathlib import Path

import numpy as np
import pytest
from core import incident_sound, incidents, settings_store
from core.audit import Row
from core.cases import Case
from core.models import User
from core.recordings import Batch, MediaState, Recording, Side
from tests.helpers import signed_in, stamp

PASSWORD = "a-long-enough-password"
RATE = 16000
APP = Path(__file__).resolve().parents[1]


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


def knocks(path: Path, at: tuple[float, ...], seconds: float = 40.0) -> Path:
    """A quiet room with a loud knock at each of the moments, as the kept sound."""
    rng = np.random.default_rng(3)
    sound = rng.normal(0, 60, int(RATE * seconds))
    for moment in at:
        first = int(moment * RATE)
        fade = np.linspace(1, 0, RATE // 5)
        sound[first : first + RATE // 5] += rng.normal(0, 9000, RATE // 5) * fade
    with wave.open(str(path), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(RATE)
        out.writeframes(np.clip(sound, -32768, 32767).astype(np.int16).tobytes())
    return path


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


# The sound itself ---------------------------------------------------------------------


def test_a_stretch_of_sound_is_a_hundred_levels_a_second(tmp_path):
    path = knocks(tmp_path / "asr-side1.wav", (5.0, 12.5, 12.9, 30.25))
    levels = incident_sound.levels(path, 4.0, 3.0)
    assert len(levels) == 300 and max(levels) == 255
    # The knock begins at the fifth second: quiet before it, loud from it.
    assert max(levels[:100]) < 40 and min(levels[100:105]) > 150
    # Before the sound begins and after it ends is silence, and the picture
    # keeps the width it was asked for.
    early = incident_sound.levels(path, -2.0, 4.0)
    assert len(early) == 400 and early[:200] == [0] * 200 and early[200] > 0
    late = incident_sound.levels(path, 39.0, 5.0)
    assert len(late) == 500 and late[99] > 0 and late[100:] == [0] * 400
    # No more than thirty seconds, no less than one.
    assert len(incident_sound.levels(path, 0.0, 500.0)) == 3000
    assert len(incident_sound.levels(path, 0.0, 0.01)) == 100


def test_the_sharp_sounds_are_where_the_sound_jumps(tmp_path):
    path = knocks(tmp_path / "asr-side1.wav", (5.0, 12.5, 12.9, 30.25))
    # The knock four tenths after another is the same sharp sound.
    assert incident_sound.sharp(path, 0.0) == [5.0, 12.5, 30.25]
    assert incident_sound.sharp(path, 10.0) == [12.5, 30.25]
    # Past the end, and in a room where nothing happens, there is none.
    assert incident_sound.sharp(path, 100.0) == []
    assert incident_sound.sharp(knocks(tmp_path / "still.wav", ()), 0.0) == []


def test_a_sound_that_is_not_the_kept_kind_is_no_sound(tmp_path):
    odd = tmp_path / "asr-side1.wav"
    with wave.open(str(odd), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(1)
        out.setframerate(RATE)
        out.writeframes(bytes(RATE))
    with pytest.raises(incident_sound.NoSound):
        incident_sound.levels(odd, 0.0, 2.0)
    broken = tmp_path / "broken.wav"
    broken.write_bytes(b"not a sound at all")
    with pytest.raises(incident_sound.NoSound):
        incident_sound.sharp(broken, 0.0)


# The page's endpoint ------------------------------------------------------------------


def test_the_page_is_given_a_cameras_sound_and_stores_nothing(person, a_case, client):
    first = video(person, a_case, "first", read=stamp("21:56:19", "BWC2-1"))
    second = video(person, a_case, "second", read=stamp("21:56:30", "BWC2-2"))
    incident = incidents.make(a_case, "Stop", [first, second], by=person)
    cams = {one.recording.title: one for one in incident.cameras.all()}
    Side.objects.create(recording=first, number=1)
    knocks(first.folder / "asr-side1.wav", (5.0, 12.5, 30.25))
    signed_in(client, person)
    before = Row.objects.count()
    address = f"/incident-camera/{cams['first'].pk}/sound"

    got = client.get(address, {"from": "4", "length": "3"})
    assert got.status_code == 200
    body = got.json()
    assert body["from"] == 4.0 and body["length"] == 3.0 and body["per_second"] == 100
    assert len(body["levels"]) == 300 and max(body["levels"]) == 255

    # The sharp sounds after a moment, and in the three minutes before one.
    assert client.get(address, {"from": "6", "sharp": "next"}).json()["sharp"] == [
        12.5,
        30.25,
    ]
    back = client.get(address, {"from": "20", "sharp": "before"}).json()
    assert back["from"] == -160.0 and back["sharp"] == [5.0, 12.5]

    # A question it cannot answer is refused in plain words.
    assert client.get(address).status_code == 400
    assert client.get(address, {"from": "x", "length": "3"}).json() == {
        "error": "From when?"
    }
    assert client.get(address, {"from": "4"}).json() == {"error": "How long?"}
    assert client.get(address, {"from": "4", "length": "90"}).status_code == 400

    # A camera that keeps no sound says so, and the page draws none.
    none = client.get(
        f"/incident-camera/{cams['second'].pk}/sound", {"from": "0", "length": "6"}
    ).json()
    assert none == {"none": True, "levels": [], "sharp": []}

    # Reading the sound is not an act: no audit row, as the lines write none.
    assert Row.objects.count() == before
    # Nothing was left beside the sound.
    assert sorted(one.name for one in first.folder.iterdir()) == [
        "asr-side1.wav",
        "playback.mp4",
    ]


def test_the_sound_is_for_a_person_with_standing_only(person, a_case, client):
    first = video(person, a_case, "first", read=stamp("21:56:19", "BWC2-1"))
    second = video(person, a_case, "second", read=stamp("21:56:30", "BWC2-2"))
    incident = incidents.make(a_case, "Stop", [first, second], by=person)
    camera = incident.cameras.get(recording=first)
    Side.objects.create(recording=first, number=1)
    knocks(first.folder / "asr-side1.wav", (5.0,))
    address = f"/incident-camera/{camera.pk}/sound"
    # Not signed in: the sign-in page, not the sound.
    assert client.get(address, {"from": "0", "length": "3"}).status_code in (302, 403)
    other = User.objects.create(username="stranger", display_name="stranger")
    signed_in(client, other)
    assert client.get(address, {"from": "0", "length": "3"}).status_code == 404
    # Incidents off for the office, the address is not there for anyone.
    signed_in(client, person)
    settings_store.set_to("incidents", False)
    assert client.get(address, {"from": "0", "length": "3"}).status_code == 404


def test_a_camera_says_where_its_own_clock_would_put_it(person, a_case, client):
    first = video(person, a_case, "first", read=stamp("21:56:19", "BWC2-1"))
    second = video(person, a_case, "second", read=stamp("21:56:30", "BWC2-2"))
    mute = video(person, a_case, "mute", read={})
    incident = incidents.make(a_case, "Stop", [first, second, mute], by=person)
    cams = {one.recording.title: one for one in incident.cameras.all()}
    assert incidents.clock_place_of(cams["first"]) == pytest.approx(0.0)
    assert incidents.clock_place_of(cams["second"]) == pytest.approx(11.0)
    assert incidents.clock_place_of(cams["mute"]) is None
    # Moved by hand, its clock still says where it would be, so the page
    # can say how far from it the camera is kept and offer the way back.
    incidents.place_by_hand(cams["second"], 9.7, by=person)
    cams["second"].refresh_from_db()
    assert cams["second"].placed == incidents.HAND
    assert incidents.clock_place_of(cams["second"]) == pytest.approx(11.0)
    signed_in(client, person)
    page = client.get(f"/case/{a_case.pk}/incident/{incident.pk}")
    assert page.status_code == 200
    state = {one["camera_id"]: one for one in page.context["state"]["cameras"]}
    assert state["BWC2-2"]["clock_at"] == pytest.approx(11.0)
    assert state["BWC2-2"]["starts_at"] == pytest.approx(9.7)


# The page -----------------------------------------------------------------------------


def test_the_page_holds_the_scrubbing_and_the_steps():
    page = (APP / "templates" / "incident.html").read_text(encoding="utf-8")
    script = (APP / "static" / "incident.js").read_text(encoding="utf-8")
    sheet = (APP / "static" / "app.css").read_text(encoding="utf-8")
    # The steps on the transport: five seconds, one second, one frame.
    for step in ('data-seek="-5"', 'data-seek="-1"', 'data-seek="1"', 'data-seek="5"'):
        assert step in page
    assert 'data-frame="-1"' in page and 'data-frame="1"' in page
    assert "Back one frame, a thirtieth of a second (comma)" in page
    assert "Back five seconds (Shift and Left)" in page
    # The keys: Left and Right a second, with Shift five; comma and full
    # stop a frame.
    assert "seek(now() - (event.shiftKey ? 5 : 1))" in script
    assert "seek(now() + (event.shiftKey ? 5 : 1))" in script
    assert 'event.key === ","' in script and 'event.key === "."' in script
    assert "var FRAME = 1 / 30;" in script
    # The line's grip with the time on it, and the time under a hand.
    assert "id='now-grip' title='Drag to scrub every camera'" in script
    assert 'id="strip-hover"' in page and ".inc-strip .now-grip" in sheet
    # A drag on the clock row or a lane scrubs: no bar is moved by it, and
    # the question that drag used to ask is gone.
    assert 'strip.addEventListener("pointerdown"' in script
    assert "by hand?" not in script
    assert 'lanesBox.addEventListener("mousedown"' not in script
    assert "bar && byHand && lane && lane.dataset.camera === byHand.id" in script
    # The strip comes in close, and its help says how it is worked now.
    assert 'data-zoom="20">20 s</button>' in page
    assert "Drag the line, the clock row or any lane to scrub every camera" in page
    assert "Drag a camera's bar to sync it by hand" not in page


def test_the_page_holds_sync_by_hand():
    page = (APP / "templates" / "incident.html").read_text(encoding="utf-8")
    script = (APP / "static" / "incident.js").read_text(encoding="utf-8")
    sheet = (APP / "static" / "app.css").read_text(encoding="utf-8")
    assert '<div class="inc-hand" id="hand-box" hidden></div>' in page
    assert ".inc-hand .shape canvas" in sheet
    # Sync on a tile opens it; the four nudges that saved at each press are
    # gone from the Cameras tab and the Sync sheet, one button in their place.
    assert 'if (button.dataset.tile === "sync") { openHand(cam.id); }' in script
    assert "data-act='nudge'" not in script and 'act === "nudge"' not in script
    assert script.count('else if (act === "hand") { openHand(cam.id); }') == 2
    assert ">Sync by hand</button>" in script
    # The two tiles say their parts, and the box its words.
    assert '"the one you are moving" : "stays where it is"' in script
    for words in (
        "Play it round and round",
        "Sharp sound before",
        "Next sharp sound",
        "One camera in each ear",
        "<span class='eyebrow'>Earlier</span>",
        "<span class='eyebrow'>Later</span>",
        ">Keep</button>",
        ">Put it back</button>",
        ">Back to its clock</button>",
        ">Other ways to sync it</button>",
        "<b>Tried, not kept yet.</b>",
        "No sound picture for this camera.",
    ):
        assert words in script, words
    # Nothing is saved before Keep: one place posts the move, and closing
    # with a move in hand says it was not kept.
    assert script.count('how: "hand", starts_at: moving.starts_at.toFixed(2)') == 1
    assert '"Not kept: " + cam.camera_id + " is where it was."' in script
    assert (
        'if (event.key === "Escape" && byHand) { closeHand(false); return; }' in script
    )
    # The square brackets move it a tenth, with Shift a second.
    assert "moveHand(event.shiftKey ? -1 : -0.1)" in script
    assert "moveHand(event.shiftKey ? 1 : 0.1)" in script
    # The sound pictures come from the camera's own address.
    assert 'C.lines + cam.id + "/sound?from="' in script
    # No em dash anywhere in what was written.
    for text in (page, script):
        assert "\u2014" not in text

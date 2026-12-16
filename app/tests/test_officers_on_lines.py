"""The cameras' files where speakers are named (v1.287.0; Phase 12 chapter 4).

Two amendments built together, the third piece of naming line by line. A
recording says whose camera it is: the officer its path file names is said
in one sentence where speakers are named, is marked on a Speaker who has
that name, and stands first in every list that asks who a Speaker is, fix
or no fix. And while a person answers yes or no for a name the files give,
each line says where that officer's camera was when it was said, asked of
the files for all the lines at once. Distances and times, never a position;
nothing is kept, no row is written, and the app names nobody by itself.
"""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

import pytest
from core import camera_paths, case_chronology, settings_store, speakers_page, viewer
from core.audit import Row
from core.jobs import Segment, Transcript
from core.models import User
from django.urls import reverse
from tests.helpers import signed_in
from tests.test_camera_paths import LAT, added, body_file, car_file, video
from tests.test_camera_paths import a_case as _a_case  # noqa: F401
from tests.test_camera_paths import person as _person  # noqa: F401
from tests.test_camera_paths import switched_on as _switched_on  # noqa: F401

HERE = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def switched_on(_switched_on):  # noqa: F811
    return _switched_on


@pytest.fixture
def person(_person):  # noqa: F811
    return _person


@pytest.fixture
def a_case(_a_case):  # noqa: F811
    return _a_case


def spoken(recording, lines):
    """A transcript for a camera: (start, speaker, words) for each line."""
    transcript = Transcript.objects.create(recording=recording, language="en")
    for start, speaker, text in lines:
        Segment.objects.create(
            transcript=transcript,
            start=start,
            end=start + 4,
            text=text,
            speaker=speaker,
            speaker_label="SPEAKER_00",
        )
    return transcript


def a_stop(person, a_case):
    """An in-car unit and a body camera standing where the car begins, on
    one clock, each with its path file; the car's officer has a second body
    camera there too. The car speaks: two lines of a label, one of a name."""
    car = video(person, a_case, "Dash-4", seconds=300)
    added(car, car_file(), by=person)
    body = video(person, a_case, "BWC2-1", name="BWC2-1_202511061420_x.mp4")
    case_chronology.place(body, dt.date(2025, 11, 6), 51603.0, by=person)
    added(body, body_file(seconds=300, still=True), by=person)
    second = video(person, a_case, "BWC9-1", name="BWC9-1_202511061420_y.mp4")
    case_chronology.place(second, dt.date(2025, 11, 6), 51603.0, by=person)
    added(second, body_file(seconds=300, still=True), by=person)
    camera_paths.CameraPath.objects.filter(recording=second).update(wearer="Sam Roe")
    spoken(
        car,
        [
            (0.0, "Speaker 1", "Unit nine oh eight two, stopping one."),
            (40.0, "Sam Roe", "Step out of the car for me."),
            (200.0, "Speaker 1", "Copy that."),
        ],
    )
    return car, body, second


# Whose camera it is -----------------------------------------------------------------


def test_a_recording_says_whose_camera_it_is(person, a_case, client):
    car, body, _second = a_stop(person, a_case)
    own = camera_paths.own_officer(car)
    assert own["name"] == "Sam Roe" and own["car"] is True
    assert own["mark"] == "drove this unit"
    assert own["words"].startswith("Sam Roe drove this unit (")
    assert own["words"].endswith("), from its path file.")
    theirs = camera_paths.own_officer(body)
    assert theirs["name"] == "Pat Doe" and theirs["car"] is False
    assert theirs["mark"] == "wore this camera"
    assert theirs["words"].startswith("Pat Doe wore this camera")
    assert theirs["words"].endswith(", from its path file.")
    # Never a position, and nothing about who is speaking.
    assert str(LAT) not in json.dumps(own) and "lat" not in json.dumps(own)

    signed_in(client, person)
    # The recording's page: one sentence beside the Speakers, and the mark
    # on the Speaker who has that name and on no other.
    page = client.get(reverse("viewer", args=[car.pk])).content.decode()
    assert 'id="cast-camera"' in page and own["words"] in page
    chips = page.split('id="speakers"', 1)[1].split("</ul>", 1)[0]
    assert chips.count('class="pill own-camera"') == 1
    assert "drove this unit</span>" in chips
    assert 'id="camera-officer"' in page
    # Manage speakers reads it with the Speakers, and the list of names too.
    feed = client.get(f"/recording/{car.pk}/speakers/cards").json()
    assert feed["camera"] == own and feed["has_path"] is True
    offer = client.get(f"/recording/{car.pk}/picker").json()
    assert offer["camera"] == own
    # Every name the files give, a Speaker already on the recording included,
    # with what the files say; the rows to choose from leave that one out.
    assert {one["name"] for one in offer["officers"]} == {"Sam Roe", "Pat Doe"}
    assert {one["name"] for one in offer["wearers"]} == {"Pat Doe"}
    sam = next(one for one in offer["officers"] if one["name"] == "Sam Roe")
    assert "drove unit" in sam["facts"] and "from its path file" in sam["facts"]


def test_whose_camera_is_absent_where_the_files_do_not_say(person, a_case, client):
    car, _body, _second = a_stop(person, a_case)
    signed_in(client, person)
    # The file names nobody.
    camera_paths.CameraPath.objects.filter(recording=car).update(wearer="  ")
    assert camera_paths.own_officer(car) is None
    page = client.get(reverse("viewer", args=[car.pk])).content.decode()
    assert 'id="cast-camera"' not in page and "own-camera" not in page
    assert client.get(f"/recording/{car.pk}/speakers/cards").json()["camera"] is None
    # Maps off: nothing is said, and nothing says it is missing.
    camera_paths.CameraPath.objects.filter(recording=car).update(wearer="Sam Roe")
    assert camera_paths.own_officer(car) is not None
    settings_store.set_to("maps", False)
    assert camera_paths.own_officer(car) is None
    feed = client.get(f"/recording/{car.pk}/speakers/cards").json()
    assert feed["camera"] is None and feed["has_path"] is False
    settings_store.set_to("maps", True)
    # No path file: a recording of the case that has none.
    plain = video(person, a_case, "Phone clip")
    spoken(plain, [(0.0, "Speaker 1", "Hello.")])
    assert camera_paths.own_officer(plain) is None
    feed = client.get(f"/recording/{plain.pk}/speakers/cards").json()
    assert feed["camera"] is None and feed["has_path"] is False
    page = client.get(reverse("viewer", args=[plain.pk])).content.decode()
    assert 'id="cast-camera"' not in page and 'id="camera-officer"' not in page


def test_the_mark_goes_on_the_speaker_with_that_name_only(person, a_case):
    car, _body, _second = a_stop(person, a_case)
    transcript = car.transcript
    speakers = viewer.speakers_of(transcript, viewer._people_of(car))
    officer = viewer._mark_own_officer(car, speakers)
    assert officer["name"] == "Sam Roe"
    marked = {one["name"]: one.get("camera_mark") for one in speakers}
    assert marked == {"Speaker 1": None, "Sam Roe": "drove this unit"}
    # The picker's feed carries it for a whole Speaker's list as well.
    offer = speakers_page.picker(car, transcript, speakers, whose="Speaker 1")
    assert offer["camera"]["name"] == "Sam Roe" and offer["whole"] is not None


# The fact on each line --------------------------------------------------------------


def test_the_files_answer_for_all_of_a_speakers_lines_at_once(person, a_case, client):
    car, _body, _second = a_stop(person, a_case)
    told = camera_paths.officers_at(car, [0.0, 40.0, 200.0])
    assert told["has_path"] is True and told["wearer"] == "Sam Roe"
    assert told["near_metres"] == 50
    assert [row["t"] for row in told["at"]] == [0.0, 40.0, 200.0]
    first = told["at"][0]
    # The other officer's camera stood where the car began; the car's own
    # officer's second camera is nobody else being near.
    assert first["fix"] is True and first["metres"] == {"Pat Doe": 0}
    assert first["when"]
    # The car drives off: the same officer is farther at a later line.
    later = told["at"][2]
    assert later["metres"]["Pat Doe"] > first["metres"]["Pat Doe"]
    assert "Sam Roe" not in json.dumps([row["metres"] for row in told["at"]])
    # One moment's reading and the many agree.
    one = camera_paths.where_at(car, 200.0)
    near = [n for n in one["near"] if n["wearer"] == "Pat Doe"]
    assert near[0]["metres"] == later["metres"]["Pat Doe"]
    # Still never a position.
    assert str(LAT) not in json.dumps(told) and "lat" not in json.dumps(told)

    signed_in(client, person)
    url = reverse("camera-path-officers", args=[car.pk])
    before = Row.objects.count()
    answer = client.post(
        url, data=json.dumps({"times": [0, 200]}), content_type="application/json"
    )
    assert answer.status_code == 200
    assert [row["metres"] for row in answer.json()["at"]] == [
        first["metres"],
        later["metres"],
    ]
    # A reading: no row is written and nothing is kept.
    assert Row.objects.count() == before


def test_what_the_door_refuses_and_who_may_ask(person, a_case, client):
    car, _body, _second = a_stop(person, a_case)
    url = reverse("camera-path-officers", args=[car.pk])
    signed_in(client, person)

    def ask(body):
        return client.post(url, data=body, content_type="application/json")

    assert client.get(url).status_code == 405
    assert ask("{}").status_code == 400
    assert ask('{"times": []}').status_code == 400
    assert ask('{"times": ["soon"]}').status_code == 400
    assert ask("not json").status_code == 400
    assert ask('{"times": [NaN]}').status_code == 400
    many = json.dumps({"times": [0.0] * (camera_paths.OFFICER_MOMENTS + 1)})
    assert ask(many).status_code == 400
    assert ask(json.dumps({"times": [0.0] * 3})).status_code == 200
    # A moment before the start is read as the start.
    assert ask('{"times": [-5]}').json()["at"][0]["t"] == 0.0
    # A recording with no path file answers that it has none.
    plain = video(person, a_case, "Phone clip")
    none = client.post(
        reverse("camera-path-officers", args=[plain.pk]),
        data='{"times": [1]}',
        content_type="application/json",
    )
    assert none.status_code == 200 and none.json() == {"has_path": False}
    # Maps off: the door is not there.
    settings_store.set_to("maps", False)
    assert ask('{"times": [1]}').status_code == 404
    settings_store.set_to("maps", True)
    # Somebody with no standing on the recording.
    signed_in(client, User.objects.create(username="nobody", display_name="nobody"))
    assert ask('{"times": [1]}').status_code == 404


def test_without_a_fix_nobody_is_placed_but_the_camera_is_still_theirs(person, a_case):
    """Whose camera it is does not depend on where it was."""
    car = video(person, a_case, "Dash-4", seconds=300)
    added(car, car_file(), by=person)
    body = video(person, a_case, "BWC2-1", name="BWC2-1_202511061420_x.mp4")
    case_chronology.place(body, dt.date(2025, 11, 6), 51603.0, by=person)
    # No position from 10 s to 60 s: indoors, say.
    added(body, body_file(seconds=120, still=True, gap=(10, 60)), by=person)
    told = camera_paths.officers_at(body, [5.0, 30.0])
    assert told["wearer"] == "Pat Doe"
    assert told["at"][0]["fix"] is True and "Sam Roe" in told["at"][0]["metres"]
    assert told["at"][1]["fix"] is False and told["at"][1]["metres"] == {}
    assert camera_paths.own_officer(body)["name"] == "Pat Doe"
    one = camera_paths.where_at(body, 30.0)
    assert one["has_path"] is True and one["fix"] is False
    assert one["wearer"] == "Pat Doe"


# The pages --------------------------------------------------------------------------


def test_the_pages_carry_the_files_where_speakers_are_named():
    static = HERE / "static"
    guided = (static / "speakers-guided.js").read_text(encoding="utf-8")
    for piece in (
        # What is read, and the two questions asked of the files.
        "camera = (all[0] && all[0].camera) || null;",
        "hasPath = !!(all[0] && all[0].has_path);",
        '"/path/where?t="',
        '"/path/officers"',
        # Whose camera it is: the sentence, and the mark on that name.
        "id='sg-camera'",
        "escape(camera.words)",
        "if (isOwn(one.name) && one.named) {",
        "<span class='pill small own-camera'>",
        # The answers, in the order the files give.
        "Here when these lines were said, from the cameras' files",
        "This camera's own officer, from its path file",
        "Elsewhere, from the cameras' files",
        "From the cameras' files",
        '"this camera\'s own officer"',
        "one.away <= placed.reach",
        # An officer's own second camera never makes them near themselves.
        "one.own || name === out.own",
        "<div class='why files'>",
        # The fact on each line, in a place of its own.
        "<div class='slot files'>",
        '\'s camera was " + awayWords(row.metres) + " when this was said."',
        'escape(camera.mark) + "."',
    ):
        assert piece in guided, piece
    picker = (static / "picker.js").read_text(encoding="utf-8")
    for piece in (
        # Whose camera it is does not depend on a fix or a moment.
        "told && told.has_path ? told : null",
        "if (!here.own && data.camera) { here.own = lower(data.camera.name); }",
        "function filesLine(name) {",
        "function ownPill(name) {",
        "<span class='files'>",
        "This camera's own officer, from its path file",
        "Here when this was said",
    ):
        assert piece in picker, piece
    # The pill a long name cut short is gone: the line under the name says it.
    assert "function herePill(" not in picker and "pill here" not in picker
    script = (static / "viewer.js").read_text(encoding="utf-8")
    for piece in (
        "askWalkFiles(walking);",
        '"/path/officers"',
        "<p class='files-fact'>",
        "' away when this was said.'".replace("'", '"'),
        'document.getElementById("camera-officer")',
    ):
        assert piece in script, piece
    # Nothing here answers a line: the files' fact is drawn, never pressed.
    for text in (guided, script):
        assert "files-fact' data-" not in text and "slot files' data-" not in text
    css = (static / "app.css").read_text(encoding="utf-8")
    for rule in (
        ".pill.own-camera {",
        ".sg-cast .gentle.own-camera {",
        ".sg-choice .why.files {",
        ".picker .opt .files {",
        ".picker .hear-now .files-fact {",
    ):
        assert rule in css, rule
    template = (HERE / "templates" / "viewer.html").read_text(encoding="utf-8")
    assert 'id="cast-camera"' in template
    assert '{{ camera_officer|json_script:"camera-officer" }}' in template

"""A camera's path from its path file (Phase 12 chapter 1, v1.187.0).

The rules checked here: the file beside a body-worn or in-car video is read
into fixes and marks with the wearer, the unit and, for an in-car unit, its
own clock; what is not a path file is refused with the reason and a file
with no position is kept for its readings; the file lands in the recording's
folder, is measured, goes with the recording and is never served; the map's
clock comes from the path file, then the recording's clock, then the file's
name; several files find their videos by name and the rest come back to be
settled; the readings give the lights, the siren, the mic and standing
still in the office's time of day, the chat's block says the same and never
a coordinate, the forming offer names cameras that kept close; the joins
link from hits, notes and incidents; one audit row each, never a position.

Every place here is fictional: the fixes sit in the open Atlantic.
"""

from __future__ import annotations

import datetime as dt
import io
import json
from pathlib import Path

import pytest
from core import (
    camera_paths,
    case_chronology,
    case_search,
    dashboard,
    maps,
    media_access,
    notes,
    settings_store,
)
from core.audit import Row
from core.cases import Case
from core.incidents import Incident, IncidentCamera
from core.models import User
from core.recordings import Batch, MediaState, Recording
from django.urls import reverse
from django.utils import timezone
from tests.helpers import signed_in, stamp

PASSWORD = "a-long-enough-password"
HERE = Path(__file__).resolve().parents[1]
LAT, LON = 10.0, -30.0


@pytest.fixture(autouse=True)
def switched_on(db, settings, tmp_path):
    settings.DATA_DIR = tmp_path
    settings_store.set_to("folder_management", True)
    settings_store.set_to("incidents", True)
    settings_store.set_to("maps", True)


@pytest.fixture
def person(db):
    return User.objects.create_local_admin("walker", PASSWORD)


@pytest.fixture
def a_case(person):
    return Case.objects.create(owner=person, name="Harbour Street stop")


def video(person, case, title, *, name=None, stamp=None, seconds=120.0):
    recording = Recording.objects.create(
        batch=Batch.objects.create(user=person),
        user=person,
        case=case,
        title=title,
        original_filename=name or f"{title}.mp4",
        media_state=MediaState.READY,
        duration_seconds=seconds,
        playback_ready=True,
        stamp=stamp,
        probe={},
    )
    recording.folder.mkdir(parents=True, exist_ok=True)
    (recording.folder / "playback.mp4").write_bytes(b"not really media")
    return recording


def clock(seconds: float) -> str:
    whole = int(seconds)
    millis = int(round((seconds - whole) * 1000))
    return f"{whole // 3600:02d}:{whole % 3600 // 60:02d}:{whole % 60:02d}.{millis:03d}"


def vtt(cues, *, crlf=False, bom=False) -> bytes:
    """A path file as the camera writes it: numbered cues, one JSON reading each."""
    lines = ["WEBVTT", ""]
    for number, (start, end, reading) in enumerate(cues, 1):
        body = json.dumps(reading) if isinstance(reading, dict) else reading
        lines += [str(number), f"{clock(start)} --> {clock(end)}", body, ""]
    text = "\n".join(lines)
    if crlf:
        text = text.replace("\n", "\r\n")
    if bom:
        text = "﻿" + text
    return text.encode("utf-8")


def body_reading(t: float, *, mic=0, where=True, officer="Pat Doe"):
    return {
        "gpsCoordinates": f"N{LAT + t * 0.0001:.6f} W{-LON:.6f}" if where else "",
        "mic": str(mic),
        "low battery": "0",
        "officer": officer,
        "vehicle": "",
        "department": "Demo Police",
        "eventDate": "",
    }


def body_file(seconds=120, *, activated_at=61, gap=None, still=False) -> bytes:
    cues = []
    for t in range(seconds):
        where = not (gap and gap[0] <= t < gap[1])
        reading = body_reading(
            0 if still else t, mic=int(t >= activated_at), where=where
        )
        cues.append((t, t + 1, reading))
    return vtt(cues)


def car_reading(
    t: float,
    *,
    when="11/06/25 14:20:03",
    lights=0,
    siren=0,
    brakes=0,
    bookmark=0,
    speed=0,
):
    moment = dt.datetime.strptime(when, "%m/%d/%y %H:%M:%S") + dt.timedelta(seconds=t)
    return {
        "gpsCoordinates": f"N{LAT + t * 0.0002:.6f} W{-LON:.6f}",
        "mic": "1",
        "officer": "Sam Roe",
        "vehicle": "9082",
        "department": "Demo Police",
        "eventDate": moment.strftime("%m/%d/%y %H:%M:%S"),
        "patrolSpeed": str(speed),
        "speedUnit": "MPH",
        "lights": str(lights),
        "siren": str(siren),
        "brakes": str(brakes),
        "crash": "0",
        "aux": "0",
        "bookmark": str(bookmark),
    }


def car_file(seconds=300, *, drift=0.0) -> bytes:
    """Lights on from 20 s to 140 s, siren 20 to 80, brakes at 78, a bookmark
    at 200, speed rising to 41 then falling."""
    cues = []
    for t in range(seconds):
        reading = car_reading(
            t + (drift if t == seconds - 1 else 0.0),
            lights=int(20 <= t < 140),
            siren=int(20 <= t < 80),
            brakes=int(t == 78),
            bookmark=int(t == 200),
            speed=min(41, t // 2) if t < 150 else max(0, 41 - (t - 150)),
        )
        cues.append((t, t + 1, reading))
    return vtt(cues)


def added(recording, data, *, by, filename=None, replace=False):
    return camera_paths.add(
        recording,
        data=data,
        filename=filename or Path(recording.original_filename).stem + ".vtt",
        by=by,
        replace=replace,
    )


# The parser --------------------------------------------------------------------


def test_a_body_camera_file_is_read_to_fixes_marks_and_the_wearer():
    parsed = camera_paths.parse(body_file().decode())
    assert parsed.source == camera_paths.BODY
    assert parsed.wearer == "Pat Doe" and parsed.department == "Demo Police"
    assert parsed.cues == 120 and parsed.fix_count == 120 and parsed.length == 120.0
    assert parsed.fixes[0] == [0.0, LAT, LON]
    assert parsed.first_fix == 0.0 and parsed.last_fix == 119.0
    # The mic's first value, then its one change.
    assert [one for one in parsed.marks if one[1] == "mic"] == [
        [0.0, "mic", 0],
        [61.0, "mic", 1],
    ]
    assert parsed.clock_start is None and parsed.bounds[0] == LAT


def test_an_in_car_file_gives_the_clock_from_its_event_date_in_the_office_zone():
    parsed = camera_paths.parse(car_file().decode())
    assert parsed.source == camera_paths.CAR
    assert parsed.unit == "9082" and parsed.speed_unit == "MPH"
    local = timezone.localtime(parsed.clock_start)
    assert (local.hour, local.minute, local.second) == (14, 20, 3)
    assert local.date() == dt.date(2025, 11, 6)
    assert parsed.clock_agrees is True


def test_first_and_last_dated_cues_disagreeing_makes_the_clock_likely(person, a_case):
    clear = camera_paths.parse(car_file().decode())
    drifted = camera_paths.parse(car_file(drift=5.0).decode())
    assert clear.clock_agrees and not drifted.clock_agrees
    one = video(person, a_case, "Dash-4")
    path, _ = added(one, car_file(), by=person)
    assert camera_paths.zero_of(one, path)["surety"]["word"] == "Clear"
    two = video(person, a_case, "Dash-5")
    path, _ = added(two, car_file(drift=5.0), by=person)
    assert camera_paths.zero_of(two, path)["surety"]["word"] == "Likely"


def test_consecutive_cues_at_one_position_collapse_to_one_fix():
    parsed = camera_paths.parse(body_file(still=True).decode())
    assert parsed.cues == 120 and parsed.fix_count == 1


def test_empty_coordinates_make_a_gap_and_no_fix():
    parsed = camera_paths.parse(body_file(gap=(30, 50)).decode())
    assert parsed.gaps == [[30.0, 50.0]]
    assert parsed.fix_count == 100
    # Five seconds without a fix is not a gap.
    short = camera_paths.parse(body_file(gap=(30, 35)).decode())
    assert short.gaps == []


def test_south_and_west_read_as_negative_and_out_of_range_is_no_fix():
    assert camera_paths._coordinates("S10.5 E20.25") == (-10.5, 20.25)
    assert camera_paths._coordinates("N10.5 W20.25") == (10.5, -20.25)
    assert camera_paths._coordinates("N95.0 W20.25") is None
    assert camera_paths._coordinates("") is None


def test_odd_cues_endings_and_a_byte_order_mark_are_read():
    cues = [
        (0.0, 0.0, body_reading(0)),  # zero-length
        (0.5, 1.0, body_reading(1)),  # half a second
        (1.0, 2.0, "not json at all"),
        (2.0, 3.0, body_reading(3)),
    ]
    parsed = camera_paths.parse(vtt(cues, crlf=True, bom=True).decode("utf-8-sig"))
    assert parsed.cues == 4 and parsed.unread == 1 and parsed.fix_count == 3


def test_a_file_that_is_not_webvtt_is_refused_with_the_reason():
    with pytest.raises(camera_paths.Refused) as told:
        camera_paths.parse("Hello\n\n00:00:00.000 --> 00:00:01.000\n{}")
    assert "WEBVTT" in str(told.value)
    with pytest.raises(camera_paths.Refused) as told:
        camera_paths.parse(vtt([(0, 1, {"caption": "words"})]).decode())
    assert "not a camera's path file" in str(told.value)


def test_a_file_with_no_position_is_kept_for_its_readings(person, a_case):
    one = video(person, a_case, "BWC3-1")
    cues = [
        (t, t + 1, body_reading(t, mic=int(t >= 61), where=False)) for t in range(90)
    ]
    path, warnings = added(one, vtt(cues), by=person)
    assert path.fix_count == 0 and path.bounds is None and path.has_fixes is False
    assert [e["words"] for e in camera_paths.events_of(path)] == [
        "Camera on",
        "Activated",
        "Camera off",
    ]


def test_a_file_over_the_cap_is_refused_before_it_is_read(person, a_case):
    one = video(person, a_case, "BWC3-1")
    with pytest.raises(camera_paths.Refused) as told:
        added(one, b"W" * (camera_paths.MOST_BYTES + 1), by=person)
    assert "MB" in str(told.value)
    assert camera_paths.of(one) is None


# Adding, replacing, removing ----------------------------------------------------


def test_the_file_lands_in_the_folder_is_measured_and_goes_with_the_recording(
    person, a_case
):
    one = video(person, a_case, "BWC2-1")
    before = one.on_disk_bytes
    path, warnings = added(one, body_file(), by=person)
    assert warnings == []
    assert (one.folder / camera_paths.FILE_NAME).exists()
    one.refresh_from_db()
    assert one.on_disk_bytes > (before or 0)
    row = Row.objects.get(event="Path file added")
    assert row.object_label == "BWC2-1"
    assert row.details["source"] == "body" and row.details["fixes"] == 120
    assert row.details["name_matches"] is True and row.details["clock"] is False
    # Never a position, a wearer, a unit or a department in a row.
    said = json.dumps(row.details)
    assert "Pat" not in said and "Demo" not in said and str(LAT) not in said
    one.delete()
    assert not camera_paths.CameraPath.objects.filter(pk=path.pk).exists()


def test_a_mismatched_name_is_taken_with_a_warning(person, a_case):
    one = video(person, a_case, "BWC2-1", name="BWC2-1_202511062027_abc.mp4")
    path, warnings = added(one, body_file(), by=person, filename="other.vtt")
    assert path.stem_matches is False
    assert any("name does not match" in w for w in warnings)


def test_a_second_add_replaces_only_when_asked(person, a_case):
    one = video(person, a_case, "BWC2-1")
    added(one, body_file(), by=person)
    with pytest.raises(camera_paths.Refused):
        added(one, body_file(seconds=60), by=person)
    path, _ = added(one, body_file(seconds=60), by=person, replace=True)
    assert path.cues == 60
    assert Row.objects.filter(event="Path file replaced").count() == 1
    assert Row.objects.filter(event="Path file removed").count() == 0


def test_removing_takes_the_file_and_writes_a_row(person, a_case):
    one = video(person, a_case, "BWC2-1")
    path, _ = added(one, body_file(), by=person)
    camera_paths.remove(path, by=person)
    assert not (one.folder / camera_paths.FILE_NAME).exists()
    assert camera_paths.of(one) is None
    assert Row.objects.get(event="Path file removed").object_label == "BWC2-1"


def test_the_path_file_is_never_servable():
    assert camera_paths.FILE_NAME not in media_access.SERVABLE


# The clock ----------------------------------------------------------------------


def test_the_zero_comes_from_the_path_file_then_the_clock_then_the_name(person, a_case):
    car = video(person, a_case, "Dash-4", name="Dash-4_202511062027_x.mp4")
    path, _ = added(car, car_file(), by=person)
    zero = camera_paths.zero_of(car, path)
    assert zero["how"] == "path" and zero["date"] == "2025-11-06"
    assert zero["second"] == 14 * 3600 + 20 * 60 + 3

    placed = video(person, a_case, "BWC1-1", name="BWC1-1_202511062027_x.mp4")
    case_chronology.place(placed, dt.date(2025, 11, 6), 50000.0, by=person)
    path, _ = added(placed, body_file(), by=person)
    zero = camera_paths.zero_of(placed, path)
    assert zero["how"] == "hand" and zero["second"] == 50000.0

    named = video(person, a_case, "BWC2-1", name="BWC2-1_202511062027_x.mp4")
    path, _ = added(named, body_file(), by=person)
    zero = camera_paths.zero_of(named, path)
    assert zero["how"] == "name" and zero["surety"]["word"] == "By its name"
    expected = timezone.localtime(dt.datetime(2025, 11, 6, 20, 27, tzinfo=dt.UTC))
    assert zero["date"] == expected.date().isoformat()
    assert zero["second"] == expected.hour * 3600 + expected.minute * 60

    nameless = video(person, a_case, "BWC3-1", name="clip.mp4")
    path, _ = added(nameless, body_file(), by=person)
    assert camera_paths.zero_of(nameless, path) is None


def test_a_word_on_the_picture_is_not_taken_for_a_unit(person, a_case):
    """v1.261.3: the take-in compares the unit inside the file with the
    camera name read off the picture. A plain word read off the picture is
    no unit, so it is not compared; a name with a digit in it still is."""
    words = "The unit inside it reads"
    parsed = camera_paths.parse(car_file().decode())
    assert parsed.unit == "9082"

    def flagged(title, camera):
        recording = video(
            person,
            a_case,
            title,
            seconds=300.0,
            stamp={"at": 0.0, "date": "", "time": "", "camera": camera},
        )
        told = camera_paths.warnings_for(recording, parsed, f"{title}.vtt")
        return any(one.startswith(words) for one in told)

    # A word printed on the picture: nothing to compare.
    assert not flagged("CAR1", "FRONT")
    assert not flagged("CAR2", "Rear Seat")
    # The same unit, however it is spaced: not flagged.
    assert not flagged("CAR3", "90-82")
    # Another unit: still flagged.
    assert flagged("CAR4", "5540")
    assert flagged("CAR5", "Unit 5540")
    # No name read at all: nothing to compare, as before.
    assert not flagged("CAR6", "")


def test_a_file_that_names_its_wearer_unassigned_names_nobody(person, a_case):
    """v1.261.2: an export writes "Unassigned" where no officer was assigned
    to the camera. It was shown as the camera's name and offered as a
    speaker's; now the file names nobody, and an older reading is read
    again."""
    cues = [(t, t + 1, body_reading(t, officer=" unassigned ")) for t in range(30)]
    parsed = camera_paths.parse(vtt(cues).decode())
    assert parsed.wearer == "" and parsed.fix_count == 30
    named = camera_paths.parse(body_file().decode())
    assert named.wearer == "Pat Doe"
    # Part of a name is a name: only the word alone means nobody.
    cues = [(t, t + 1, body_reading(t, officer="Unassigned Pool 4")) for t in range(5)]
    assert camera_paths.parse(vtt(cues).decode()).wearer == "Unassigned Pool 4"

    recording = video(person, a_case, "BWC7-1")
    cues = [(t, t + 1, body_reading(t, officer="Unassigned")) for t in range(120)]
    path, _ = added(recording, vtt(cues), by=person)
    assert path.wearer == ""
    assert camera_paths.wearers_of(a_case) == []
    assert camera_paths.who_of(path) == "BWC7-1"
    assert camera_paths.names_of(a_case)[str(recording.pk)]["name"] == ""
    # A file read before this release is queued to be read again.
    camera_paths.CameraPath.objects.filter(pk=path.pk).update(
        read_version=2, wearer="Unassigned"
    )
    camera_paths.read(path.pk)
    path.refresh_from_db()
    assert path.wearer == "" and path.read_version == camera_paths.READ_VERSION


def test_a_name_in_local_time_is_not_flagged_against_its_videos_clock(
    person, a_case, settings
):
    """v1.261.1: the take-in's check reads the minute in the name both ways,
    as UTC and as written. In an office nine hours from UTC, a file named in
    the local time its camera shows sat nine hours from its video's clock
    when read as UTC alone, and every file of such a case was flagged."""
    settings.TIME_ZONE = "Asia/Tokyo"
    words = "The minute in its name sits over an hour"

    def flagged(name, time):
        recording = video(
            person,
            a_case,
            name,
            name=f"{name}.mp4",
            stamp={"at": 0.0, "date": "11/06/2025", "time": time, "camera": ""},
        )
        parsed = camera_paths.parse(body_file().decode())
        told = camera_paths.warnings_for(recording, parsed, f"{name}.vtt")
        return any(one.startswith(words) for one in told)

    # Named as written: 20:27 in the name, 20:27 on the picture's clock.
    assert not flagged("BWC1-1_202511062027_a", "20:27:10")
    # Named in UTC: 11:27 UTC is 20:27 on this office's clock.
    assert not flagged("BWC2-1_202511061127_b", "20:27:10")
    # Neither reading is near: another hour of the day altogether.
    assert flagged("BWC3-1_202511061527_c", "20:27:10")
    # The as-written reading is the name's digits on the office's own clock.
    when = camera_paths.name_moment_as_written("BWC1-1_202511062027_a.vtt")
    assert (when.hour, when.minute) == (20, 27)
    assert when.utcoffset() == dt.timedelta(hours=9)
    assert camera_paths.name_moment_as_written("nothing-here.vtt") is None
    assert camera_paths.name_moment_as_written("x_209913990000_y.vtt") is None


def test_the_file_names_minute_is_read_as_utc():
    when = camera_paths.name_moment_of("BWC2-1_202511062027_abc.vtt")
    assert when == dt.datetime(2025, 11, 6, 20, 27, tzinfo=dt.UTC)
    assert camera_paths.name_moment_of("nothing-here.vtt") is None
    assert camera_paths.name_moment_of("x_209913990000_y.vtt") is None


# The readings and the chat ---------------------------------------------------------


def test_the_readings_give_lights_siren_brakes_bookmark_and_speed(person, a_case):
    car = video(person, a_case, "Dash-4")
    path, _ = added(car, car_file(), by=person)
    events = {(e["kind"], e["value"]): e for e in camera_paths.events_of(path)}
    assert (
        events[("lights", 1)]["t"] == 20.0 and events[("lights", 1)]["until"] == 140.0
    )
    assert events[("siren", 1)]["until"] == 80.0 and events[("siren", 0)]["t"] == 80.0
    assert events[("brakes", 1)]["t"] == 78.0
    assert events[("bookmark", 1)]["t"] == 200.0
    assert events[("speed", 41)]["words"] == "Reached 41 mph"
    words = camera_paths.readings_words(path, camera_paths.zero_of(car, path))
    assert "lights on 14:20:23 to 14:22:23" in words
    assert "siren on 14:20:23 to 14:21:23" in words
    assert "recording began 14:20:03" in words


def test_a_body_camera_activated_and_standing_still_are_read(person, a_case):
    one = video(person, a_case, "BWC2-1")
    path, _ = added(one, body_file(seconds=200, still=True), by=person)
    events = camera_paths.events_of(path)
    assert [e["words"] for e in events if e["kind"] == "mic"] == ["Activated"]
    still = [e for e in events if e["kind"] == "still"]
    assert still and still[0]["t"] == 0.0 and still[0]["until"] == 200.0
    words = camera_paths.readings_words(path, None)
    assert any(w.startswith("activated 1:01 in") for w in words)
    assert any(w.startswith("stood still") and "(3 minutes)" in w for w in words)


def test_the_chats_block_names_the_camera_and_the_time_and_never_a_coordinate(
    person, a_case
):
    car = video(person, a_case, "Dash-4")
    added(car, car_file(), by=person)
    body = video(person, a_case, "BWC2-1", name="BWC2-1_202511061420_x.mp4")
    added(body, body_file(), by=person)
    block = camera_paths.readings_block(a_case, [car, body])
    assert block.startswith("The cameras' own files")
    assert "Recording 1 (Dash-4; an in-car camera, unit 9082, officer Sam Roe" in block
    assert "clock from its own file" in block
    # v1.235.0: each reading carries the reference that opens it, into the
    # recording, and who was near at that moment, worked out by the app. A
    # trial on an office's case had the engine write the time of day as the
    # reference, which opened nothing.
    lines = block.split("\n")
    assert "- recording began 14:20:03 [Recording 1, 00:00:00]" in lines
    assert (
        "- lights on 14:20:23 [Recording 1, 00:00:20] to 14:22:23. Within 50 m "
        "then: nobody else's camera. Nearest beyond: officer Pat Doe 189 m."
    ) in lines
    assert "- brakes 14:21:21 [Recording 1, 00:01:18]" in lines
    assert "- recording ended 14:25:03 [Recording 1, 00:05:00]" in lines
    assert "Recording 2 (BWC2-1; a body camera, worn by Pat Doe" in block
    assert (
        "- activated 14:21:01 [Recording 2, 00:01:01] (the minute before is the "
        "camera's buffer, without sound). Within 50 m then: nobody else's "
        "camera. Nearest beyond: unit 9082 (officer Sam Roe) 612 m."
    ) in lines
    # Every reference is one the chat can open: inside its recording.
    import re

    for number, h, m, sec in re.findall(
        r"\[Recording (\d+), (\d\d):(\d\d):(\d\d)\]", block
    ):
        length = camera_paths.of([car, body][int(number) - 1]).length
        assert int(h) * 3600 + int(m) * 60 + int(sec) <= length
    # No time of day stands inside a reference.
    assert "[Recording 1, 14:" not in block and "[Recording 2, 14:" not in block
    assert str(LAT) not in block and str(LON) not in block and "N10" not in block
    # Nothing to say without a path, and nothing while maps are off.
    assert camera_paths.readings_block(a_case, []) == ""
    settings_store.set_to("maps", False)
    assert camera_paths.readings_block(a_case, [car]) == ""


def test_the_readings_rule_joins_both_chats():
    case_chat = (HERE / "core" / "case_chat.py").read_text(encoding="utf-8")
    incident_chat = (HERE / "core" / "incident_chat.py").read_text(encoding="utf-8")
    # The case's chat has a rule of its own from v1.235.0: the reference is
    # given with the reading, and who was near is the app's to work out.
    assert (
        "camera_paths.readings_block(" in case_chat
        and "camera_paths.CASE_RULE" in case_chat
        and "camera_paths.RULE" not in case_chat
    )
    assert "readings_block_for_incident(" in incident_chat
    assert "camera_paths.RULE" in incident_chat
    assert "[Recording N, HH:MM:SS]" in camera_paths.RULE
    assert "is never a time of day" in camera_paths.CASE_RULE
    assert "do not work it out again" in camera_paths.CASE_RULE


def test_two_cameras_that_kept_close_are_together_and_make_the_offer(person, a_case):
    a = video(person, a_case, "BWC1-1")
    b = video(person, a_case, "BWC2-1")
    case_chronology.place(a, dt.date(2025, 11, 6), 50000.0, by=person)
    case_chronology.place(b, dt.date(2025, 11, 6), 50000.0, by=person)
    added(a, body_file(seconds=400, still=True), by=person)
    added(b, body_file(seconds=400, still=True), by=person)
    told = camera_paths.map_of(a_case, viewer=person)
    assert told["most"] == 8, "the circle's list reads the cap (v1.203.0)"
    assert len(told["offer"]) == 1
    offer = told["offer"][0]
    assert sorted(offer["recordings"]) == sorted([str(a.pk), str(b.pk)])
    assert "within 50" in offer["line"] and "in no incident" in offer["line"]
    # v1.235.0: one officer's own two cameras are not "someone nearby".
    block = camera_paths.readings_block(a_case, [a, b])
    assert "for a minute or more" not in block
    assert block.count("Within 50 m then: nobody else's camera.") == 2
    # Two officers: each camera's paragraph names the other officer, at the
    # moment of each reading and as the spell they kept close.
    camera_paths.CameraPath.objects.filter(recording=b).update(wearer="Lee Kim")
    block = camera_paths.readings_block(a_case, [a, b])
    first, second = block.split("Recording 2 (")
    assert "Within 50 m then: officer Lee Kim." in first
    assert (
        "- within 50 m of this camera for a minute or more: officer Lee Kim "
        "13:53:20 to 14:00:00"
    ) in first
    assert "Within 50 m then: officer Pat Doe." in second
    assert "for a minute or more: officer Pat Doe 13:53:20 to 14:00:00" in second
    # Without the spells, for a case too large for them: the readings stay.
    lean = camera_paths.readings_block(a_case, [a, b], spells=False)
    assert "for a minute or more" not in lean
    assert "Within 50 m then: officer Lee Kim." in lean
    # Who was near at a moment, as data: within, and the nearest beyond.
    paths = camera_paths.for_case(a_case)
    zeros = {
        one.recording_id: camera_paths.zero_of(one.recording, one) for one in paths
    }
    mine = camera_paths.of(a)
    assert camera_paths.near_at(mine, 61.0, paths, zeros) == {
        "within": ["officer Lee Kim"],
        "nearest": [],
    }
    assert camera_paths.who_of(mine) == "officer Pat Doe"
    incident = Incident.objects.create(case=a_case, name="Stop", created_by=person)
    IncidentCamera.objects.create(incident=incident, recording=a)
    assert camera_paths.map_of(a_case, viewer=person)["offer"] == []


# Matching files to their videos ------------------------------------------------------


def test_several_files_land_on_their_videos_by_name_and_the_rest_come_back(
    person, a_case
):
    one = video(person, a_case, "BWC1-1", name="BWC1-1_202511061420_a.mp4")
    two = video(person, a_case, "BWC2-1", name="BWC2-1_202511061420_b.mp4")
    has = video(person, a_case, "BWC3-1", name="BWC3-1_202511061420_c.mp4")
    added(has, body_file(), by=person)
    flagged = video(
        person,
        a_case,
        "Dash-4",
        name="Dash-4_202511061420_d.mp4",
        stamp=stamp("14:20:03", "BWC7"),
    )
    told = camera_paths.match_files(
        a_case,
        [
            ("BWC1-1_202511061420_a.vtt", body_file(), ""),
            ("bwc2-1_202511061420_B.vtt", body_file(), ""),
            ("BWC3-1_202511061420_c.vtt", body_file(), ""),
            ("Dash-4_202511061420_d.vtt", car_file(), ""),
            ("nobody.vtt", body_file(), ""),
            ("notes.vtt", vtt([(0, 1, {"caption": "x"})]), ""),
        ],
        by=person,
    )
    assert {row["recording"] for row in told["landed"]} == {str(one.pk), str(two.pk)}
    whys = {row["file"]: row["why"] for row in told["leftovers"]}
    assert whys == {
        "BWC3-1_202511061420_c.vtt": "has_one",
        "Dash-4_202511061420_d.vtt": "flagged",
        "notes.vtt": "refused",
    }
    by_file = {row["file"]: row for row in told["leftovers"]}
    assert "9082" in by_file["Dash-4_202511061420_d.vtt"]["words"]
    # A file of no video's name waits on the case (chapter 6, v1.194.0).
    assert [row["file"] for row in told["waiting"]] == ["nobody.vtt"]
    assert camera_paths.WaitingPathFile.objects.filter(case=a_case).count() == 1
    # Settled: the flagged one taken anyway, the unmatched one given its
    # video, the one with a file replaced.
    settled = camera_paths.match_files(
        a_case,
        [
            ("Dash-4_202511061420_d.vtt", car_file(), str(flagged.pk)),
            ("nobody.vtt", body_file(seconds=30), str(has.pk)),
        ],
        by=person,
        replace_ids=[str(has.pk)],
    )
    assert settled["leftovers"] == []
    assert {row["recording"] for row in settled["landed"]} == {
        str(flagged.pk),
        str(has.pk),
    }
    assert camera_paths.of(has).cues == 30


def test_two_in_car_streams_of_one_unit_are_twins(person, a_case):
    front = video(person, a_case, "Dash-4 front")
    cabin = video(person, a_case, "Dash-4 cabin")
    added(front, car_file(), by=person)
    added(cabin, car_file(), by=person)
    told = camera_paths.map_of(a_case, viewer=person)
    by_id = {row["id"]: row for row in told["cameras"]}
    assert by_id[str(front.pk)]["twin_of"] == ""
    assert by_id[str(cabin.pk)]["twin_of"] == str(front.pk)


# The page and the endpoints -----------------------------------------------------------


def test_map_json_lists_this_cases_cameras_and_no_others(client, person, a_case):
    one = video(person, a_case, "Dash-4")
    added(one, car_file(), by=person)
    other = Case.objects.create(owner=person, name="Marsh Lane")
    added(video(person, other, "BWC9-1"), body_file(), by=person)
    without = video(person, a_case, "BWC5-1")
    signed_in(client, person)
    told = client.get(reverse("case-map", args=[a_case.pk])).json()
    assert [c["title"] for c in told["cameras"]] == ["Dash-4"]
    assert told["videos_without_path"] == [{"id": str(without.pk), "title": "BWC5-1"}]
    assert told["days"] == [
        {"date": "2025-11-06", "cameras": 1, "words": "06 Nov 2025"}
    ]
    assert told["day"] == "2025-11-06"
    assert told["basemap"] == {
        "present": False,
        "url": "",
        "attribution": maps.ATTRIBUTION,
    }
    assert told["may_add"] is True and told["add_url"].endswith("/paths/add")
    cam = told["cameras"][0]
    assert cam["zero"]["second"] == 51603.0 and cam["surety"]["word"] == "Clear"
    assert cam["fixes"][0][1] == LAT and cam["events"][0]["words"] == "Camera on"
    # Off, the tab's reading is not there.
    settings_store.set_to("maps", False)
    assert client.get(reverse("case-map", args=[a_case.pk])).status_code == 404


def test_the_posts_add_replace_and_remove_a_file_on_one_recording(
    client, person, a_case
):
    one = video(person, a_case, "BWC2-1")
    signed_in(client, person)
    url = reverse("camera-path-add", args=[one.pk])
    told = client.post(url, {"file": io.BytesIO(body_file())}).json()
    assert told["ok"] is True and told["fixes"] == 120
    assert told["words"].startswith("120 fixes over 2 minutes, body camera")
    again = client.post(url, {"file": io.BytesIO(body_file())})
    assert again.status_code == 400 and "replace" in again.json()["error"]
    replaced = client.post(
        url, {"file": io.BytesIO(body_file(seconds=30)), "replace": "1"}
    )
    assert replaced.status_code == 200 and camera_paths.of(one).cues == 30
    gone = client.post(reverse("camera-path-remove", args=[one.pk]))
    assert gone.json() == {"ok": True} and camera_paths.of(one) is None
    assert client.post(url, {}).status_code == 400


def test_the_post_refuses_a_recording_the_person_cannot_open(client, person, a_case):
    one = video(person, a_case, "BWC2-1")
    stranger = User.objects.create(username="stranger", display_name="stranger")
    signed_in(client, stranger)
    answer = client.post(
        reverse("camera-path-add", args=[one.pk]), {"file": io.BytesIO(body_file())}
    )
    assert answer.status_code == 404
    assert camera_paths.of(one) is None


def test_several_files_post_to_the_case_and_land(client, person, a_case):
    one = video(person, a_case, "BWC1-1", name="BWC1-1_202511061420_a.mp4")
    signed_in(client, person)
    told = client.post(
        reverse("case-paths-add", args=[a_case.pk]),
        {
            "files": [
                io.BytesIO(body_file()),
            ],
        },
    )
    # The browser names the file; the test client does not, so the name is "file".
    assert told.status_code == 200
    one_file = io.BytesIO(body_file())
    one_file.name = "BWC1-1_202511061420_a.vtt"
    told = client.post(
        reverse("case-paths-add", args=[a_case.pk]), {"files": [one_file]}
    ).json()
    assert [row["recording"] for row in told["landed"]] == [str(one.pk)]
    assert camera_paths.of(one) is not None


def test_the_map_route_is_answered_for_a_signed_in_person_and_refused_for_nobody(
    rf, person
):
    from django.contrib.auth.models import AnonymousUser

    request = rf.get("/maps-auth", HTTP_X_FORWARDED_URI="/maps/basemap.pmtiles")
    request.user = AnonymousUser()
    assert media_access.may_serve_map(request).status_code == 401
    request.user = person
    assert media_access.may_serve_map(request).status_code == 200
    stripped = rf.get("/maps-auth", HTTP_X_FORWARDED_URI="/basemap.pmtiles?x=1")
    stripped.user = person
    assert media_access.may_serve_map(stripped).status_code == 200
    other = rf.get("/maps-auth", HTTP_X_FORWARDED_URI="/maps/../cases/x.mp4")
    other.user = person
    assert media_access.may_serve_map(other).status_code == 404
    settings_store.set_to("maps", False)
    assert media_access.may_serve_map(request).status_code == 404


def test_the_basemap_state_says_absent_until_the_file_is_there(settings, tmp_path):
    assert maps.basemap_present() is False
    assert maps.basemap_state()["present"] is False
    assert maps.basemap_json()["url"] == ""
    maps.maps_dir().mkdir(parents=True, exist_ok=True)
    maps.basemap_file().write_bytes(b"PMTiles" + b"\0" * 100)
    assert maps.basemap_present() is True
    state = maps.basemap_state()
    assert state["present"] is True and state["words"].startswith("installed, 0 MB")
    assert maps.basemap_json()["url"] == "/maps/basemap.pmtiles"


def test_the_status_line_says_what_a_fetched_map_holds(settings, tmp_path, rf, person):
    """v1.232.0: `./transcribe basemap fetch` leaves a note beside the map,
    and the Status line reads it. A file placed by hand has none, and a note
    that cannot be read changes nothing."""
    maps.maps_dir().mkdir(parents=True, exist_ok=True)
    maps.basemap_file().write_bytes(b"PMTiles" + b"\0" * 100)
    by_hand = maps.basemap_state()["words"]
    assert by_hand.startswith("installed, 0 MB, placed ")
    note = maps.maps_dir() / maps.NOTE_NAME
    note.write_text(
        '{\n  "areas": "US",\n'
        '  "words": "the whole United States and its territories",\n'
        '  "build": "2026-11-11"\n}\n',
        encoding="utf-8",
    )
    assert maps.basemap_state()["words"].startswith(
        "installed, 0 MB, the whole United States and its territories, "
        "build of 11 Nov 2026, placed "
    )
    for unreadable in ("not a note", '["a", "list"]', '{"words": 7, "build": "soon"}'):
        note.write_text(unreadable, encoding="utf-8")
        assert maps.basemap_state()["words"] == by_hand
    # The note is the server's own: the map's route serves the map alone.
    request = rf.get("/maps-auth", HTTP_X_FORWARDED_URI="/maps/basemap.json")
    request.user = person
    assert media_access.may_serve_map(request).status_code == 404


# The joins -------------------------------------------------------------------------


def test_the_counts_and_links_reach_home_search_notes_and_incidents(
    client, person, a_case
):
    one = video(person, a_case, "BWC2-1")
    added(one, body_file(), by=person)
    case_chronology.place(one, dt.date(2025, 11, 6), 50000.0, by=person)
    video(person, a_case, "BWC5-1")
    counts = dashboard.counts_for([a_case], person)[a_case.pk]
    assert counts["paths"] == 1
    pills = dashboard.pills(a_case, "owner", person, counts)
    assert any(p["words"] == "1 camera on the map" for p in pills)
    note = notes.MomentNote.objects.create(
        recording=one, at=12.0, note="the stop begins", note_by=person
    )
    rows = notes._moment_rows(a_case)
    assert rows[0]["map"].endswith(f"?tab=map&recording={one.pk}&at=12.0")
    hits = case_search.search(a_case, "stop")
    notes_hits = [
        h for g in hits["groups"] for h in g["hits"] if h["who"].startswith("Note")
    ]
    assert notes_hits and notes_hits[0]["map"].endswith(f"&recording={one.pk}&at=12.0")
    day = case_chronology.day_of(a_case, dt.date(2025, 11, 6))
    entries = [e for spell in day["spells"] for e in spell["entries"]]
    assert entries and entries[0]["map"].endswith(f"&recording={one.pk}&at=12.0")
    assert entries[0]["id"] == note.pk
    incident = Incident.objects.create(case=a_case, name="Stop", created_by=person)
    IncidentCamera.objects.create(incident=incident, recording=one)
    # The incident's day as the chips compare it, ISO, whatever the incident keeps.
    incident.clock_date = "11/06/2025"
    incident.save()
    spans = camera_paths.map_of(a_case, viewer=person)["incidents"]
    assert spans[0]["date"] == "2025-11-06" and spans[0]["name"] == "Stop"
    assert camera_paths.incident_map_url(incident).endswith(
        f"?tab=map&incident={incident.pk}"
    )
    signed_in(client, person)
    # On the map from the Incidents tab's Reader (Phase 12 chapter 7).
    told = client.get(f"/case/{a_case.pk}/incidents/strip.json").json()
    map_url = told["incidents_all"][0]["map_url"]
    assert map_url.endswith(f"?tab=map&incident={incident.pk}")
    page = client.get(reverse("case", args=[a_case.pk]) + "?tab=details")
    assert "1 camera with a path file" in page.content.decode()
    assert "1 video without" in page.content.decode()
    settings_store.set_to("maps", False)
    counts = dashboard.counts_for([a_case], person)[a_case.pk]
    assert counts["paths"] == 1
    pills = dashboard.pills(a_case, "owner", person, counts)
    assert not any("on the map" in p["words"] for p in pills)
    assert camera_paths.incident_map_url(incident) == ""


# The path file's clock places the recording (chapter 2, v1.188.0) ----------------


def test_an_in_car_file_places_a_clockless_recording_and_goes_with_the_file(
    person, a_case
):
    car = video(person, a_case, "Dash-4", name="clip.mp4", seconds=300)
    assert case_chronology.clock_of(car) == (None, None, "")
    path, _ = added(car, car_file(), by=person)
    car.refresh_from_db()
    assert case_chronology.clock_of(car) == (dt.date(2025, 11, 6), 51603.0, "path")
    assert case_chronology.placed_words(car) == "from its path file, walker"
    assert case_chronology.clock_surety(car)["word"] == "Clear"
    row = Row.objects.get(event="recording placed on the clock")
    assert row.details["how"] == "path"
    # A replacement places afresh; a removal takes the clock with the file.
    added(car, car_file(drift=5.0), by=person, replace=True)
    car.refresh_from_db()
    assert case_chronology.clock_of(car)[2] == "path"
    assert case_chronology.clock_surety(car)["word"] == "Likely"
    camera_paths.remove(camera_paths.of(car), by=person)
    car.refresh_from_db()
    assert case_chronology.clock_of(car) == (None, None, "")
    assert Row.objects.filter(event="recording taken off the clock").count() == 1


def test_the_path_clock_never_takes_over_a_clock_somebody_else_gave(person, a_case):
    by_hand = video(person, a_case, "Dash-5", seconds=300)
    case_chronology.place(by_hand, dt.date(2025, 11, 6), 1000.0, by=person)
    added(by_hand, car_file(), by=person)
    by_hand.refresh_from_db()
    placed = case_chronology.clock_of(by_hand)
    assert placed == (dt.date(2025, 11, 6), 1000.0, "hand")
    stamped = video(
        person, a_case, "Dash-6", seconds=300, stamp=stamp("09:00:00", "D6")
    )
    added(stamped, car_file(), by=person)
    stamped.refresh_from_db()
    assert case_chronology.clock_of(stamped)[2] == "clock"
    body = video(person, a_case, "BWC2-1")
    added(body, body_file(), by=person)
    body.refresh_from_db()
    assert case_chronology.clock_of(body) == (None, None, "")
    assert Row.objects.filter(event="recording placed on the clock").count() == 1


# The readings in the memo, the comparison and the timeline report (chapter 2) -----


def test_the_readings_join_the_memo_the_comparison_and_the_report(person, a_case):
    from core import prompts, timeline_report

    car = video(person, a_case, "Dash-4", seconds=300)
    added(car, car_file(), by=person)
    incident = Incident.objects.create(case=a_case, name="Stop", created_by=person)
    IncidentCamera.objects.create(incident=incident, recording=car)
    lines = camera_paths.readings_lines_for_incident(incident)
    assert len(lines) == 1 and lines[0].startswith("Camera ")
    assert "lights on" in lines[0] and "unit" not in lines[0].split(":")[0].lower()
    block = camera_paths.readings_block_for_incident(incident)
    assert block.startswith("The cameras' own files")
    memo = prompts.incident_memo_input("Cameras: one", [], "the record", readings=block)
    assert block in memo and memo.index("the record") < memo.index(block)
    without = prompts.incident_memo_input("Cameras: one", [], "the record")
    assert "own files" not in without
    compare = prompts.comparison_input(
        "head", [], "the record", "1. words", first=1, last=1, readings=block
    )
    assert block in compare and compare.index(block) < compare.index("The report")
    source = (HERE / "core" / "comparison.py").read_text(encoding="utf-8")
    assert "readings_block_for_incident(comparison.incident)" in source
    source = (HERE / "core" / "incident_assistant.py").read_text(encoding="utf-8")
    assert "readings=readings" in source and "camera_paths.RULE" in source
    report = (HERE / "core" / "timeline_report.py").read_text(encoding="utf-8")
    assert "readings_lines_for_incident(incident)" in report
    assert "The cameras' own files" in report
    assert str(LAT) not in block and "N10" not in "".join(lines)
    _ = timeline_report


# The Readings list, Offer to the chronology and Who was near here (chapter 3) -------


def test_a_muted_spell_knows_when_the_mic_came_back():
    cues = []
    for t in range(200):
        on = not (80 <= t < 140)
        cues.append((t, t + 1, body_reading(t, mic=int(on and t >= 10))))
    parsed = camera_paths.parse(vtt(cues).decode())
    kept = {k: getattr(parsed, k) for k in ("fixes", "marks", "gaps", "length")}
    path = camera_paths.CameraPath(**kept)
    path.source = parsed.source
    events = {(e["kind"], e["value"], e["t"]): e for e in camera_paths.events_of(path)}
    assert events[("mic", 0, 80.0)]["until"] == 140.0
    assert events[("mic", 1, 140.0)]["words"] == "Activated"
    words = camera_paths.readings_words(path, None)
    assert "muted 1:20 in to 2:20 in" in words


def test_a_reading_offered_from_the_map_waits_on_the_proposed_events_tab(
    client, person, a_case, monkeypatch
):
    from core import proposals

    monkeypatch.setattr(proposals, "tab_offered", lambda: True)
    car = video(person, a_case, "Dash-4", seconds=300)
    added(car, car_file(), by=person)
    incident = Incident.objects.create(case=a_case, name="Stop", created_by=person)
    IncidentCamera.objects.create(incident=incident, recording=car)
    signed_in(client, person)
    url = reverse("camera-path-offer", args=[car.pk])
    told = client.post(
        url,
        json.dumps({"t": 20.0, "until": 140.0, "words": "Lights on"}),
        content_type="application/json",
    )
    assert told.status_code == 200 and "Proposed events tab" in told.json()["words"]
    proposal = proposals.Proposal.objects.get(recording=car)
    assert proposal.source == "path" and proposal.text == "Lights on"
    assert proposal.at == 20.0 and proposal.until == 140.0
    assert proposal.incident_id == incident.pk and proposal.proposed_by_id == person.pk
    assert proposal.state == proposals.WAITING
    assert proposals.source_words("path") == "From the camera's file"
    assert "camera's own file" in proposals.origin_words("path")
    assert not proposals.is_assistants(proposal.origin())
    row = Row.objects.get(event="Reading offered to the chronology")
    assert row.details["reading"] == "lights" and str(LAT) not in json.dumps(
        row.details
    )
    # Offered once; the tab lists it; accepting writes the note as any proposal.
    again = client.post(
        url,
        json.dumps({"t": 20.0, "until": 140.0, "words": "Lights on"}),
        content_type="application/json",
    )
    assert again.status_code == 400 and "already" in again.json()["error"]
    assert any(
        one["source_words"] == "From the camera's file"
        for one in proposals.day_rows(a_case)
    )
    proposals.accept(proposal, by=person)
    proposal.refresh_from_db()
    assert proposal.state == proposals.ACCEPTED and proposal.note_moment_id
    # Withheld, with the reason, while the tab is off.
    monkeypatch.setattr(proposals, "tab_offered", lambda: False)
    body = json.dumps({"t": 78.0, "words": "Brakes"})
    off = client.post(url, body, content_type="application/json")
    assert off.status_code == 400 and "off" in off.json()["error"]
    told = camera_paths.map_of(a_case, viewer=person)
    assert told["may_offer"] is False and told["offer_why"]


def test_the_map_script_lists_readings_and_answers_within_a_circle():
    # Who was near here (chapter 3) grew a handle in chapter 6: the circle.
    script = (HERE / "static" / "map.js").read_text(encoding="utf-8")
    assert "function readingsOf(cam)" in script and "data-act='readings'" in script
    assert "data-act='offer'" in script and '"/path/offer"' in script
    assert "function placeCircle(lngLat)" in script
    assert "function metres(a, b)" in script and "function circleHits()" in script
    # Answered from the fixes in hand: no request carries a position.
    near = script[
        script.index("function placeCircle") : script.index("function clearCircle")
    ]
    assert "fetch(" not in near and "postJson(" not in near
    assert "svg class='spd'" in script and "em class='off'" in script
    css = (HERE / "static" / "app.css").read_text(encoding="utf-8")
    assert ".map-readings" in css and ".map-circle-handle" in css and "svg.spd" in css


# The wearer on the Speakers page, and where a line was said (chapter 4) -------------


def test_the_path_files_names_are_offered_in_the_speaker_picker(client, person, a_case):
    body = video(person, a_case, "BWC2-1", stamp=stamp("14:20:03", "BWC2-1"))
    added(body, body_file(), by=person)
    car = video(person, a_case, "Dash-4", seconds=300)
    added(car, car_file(), by=person)
    wearers = camera_paths.wearers_of(a_case)
    assert wearers == [
        {"name": "Pat Doe", "facts": "wore BWC2-1, from its path file"},
        {"name": "Sam Roe", "facts": "drove unit 9082, from its path file"},
    ]
    source = (HERE / "core" / "speakers_page.py").read_text(encoding="utf-8")
    assert "camera_paths.wearers_of(recording.case)" in source
    assert '"wearers": wearers' in source
    settings_store.set_to("maps", False)
    assert camera_paths.wearers_of(a_case) == []
    script = (HERE / "static" / "picker.js").read_text(encoding="utf-8")
    assert "From the cameras' files" in script and "data.wearers" in script


def test_where_a_line_was_said_names_the_other_cameras_by_distance(
    client, person, a_case
):
    car = video(person, a_case, "Dash-4", seconds=300)
    added(car, car_file(), by=person)
    body = video(person, a_case, "BWC2-1", name="BWC2-1_202511061420_x.mp4")
    case_chronology.place(body, dt.date(2025, 11, 6), 51603.0, by=person)
    added(body, body_file(seconds=300, still=True), by=person)
    # The car drives north at 0.0002 degrees a second; the body camera stands.
    told = camera_paths.where_at(car, 0.0)
    assert told["has_path"] and told["fix"] and told["when"] == "14:20:03"
    assert told["near"][0]["title"] == "BWC2-1" and told["near"][0]["metres"] == 0
    told = camera_paths.where_at(car, 100.0)
    assert 2100 < told["near"][0]["metres"] < 2300
    assert told["map_url"].endswith(f"?tab=map&recording={car.pk}&at=100.0")
    assert "lat" not in json.dumps(told) and str(LAT) not in json.dumps(told)
    gapped = video(person, a_case, "BWC3-1")
    added(gapped, body_file(gap=(30, 50)), by=person)
    told = camera_paths.where_at(gapped, 40.0)
    assert told["fix"] is False and told["when"] == "0:40 in" and told["near"] == []
    signed_in(client, person)
    answer = client.get(reverse("camera-path-where", args=[car.pk]) + "?t=100")
    assert answer.status_code == 200 and answer.json()["near"][0]["title"] == "BWC2-1"
    nothing = video(person, a_case, "Call")
    assert client.get(reverse("camera-path-where", args=[nothing.pk])).json() == {
        "has_path": False
    }
    page = client.get(reverse("viewer", args=[car.pk])).content.decode()
    assert "hasPath: true" in page
    page = client.get(reverse("viewer", args=[nothing.pk])).content.decode()
    assert "hasPath: false" in page
    script = (HERE / "static" / "viewer.js").read_text(encoding="utf-8")
    assert "function whereOn(index)" in script and '"/path/where?t="' in script


# The clock's order, the catch-up and the strip's suggestions (chapter 6, v1.197.0) --


def test_the_path_files_clock_stands_over_sound_and_the_name_places_last(
    person, a_case
):
    import datetime as dt

    from core import case_chronology

    # A sound placement gives way to an in-car file's own clock.
    car = video(person, a_case, "Dash-4", name="Dash-4_202511061420_d.mp4")
    case_chronology.place(
        car, dt.date(2025, 11, 6), 51000.0, by=person, how=case_chronology.SOUND
    )
    assert case_chronology.clock_of(car)[2] == case_chronology.SOUND
    added(car, car_file(), by=person)
    assert case_chronology.clock_of(car)[2] == case_chronology.PATH
    # Sound does not replace a path placement.
    from core import clock_match

    try:
        clock_match.place_by_sound(car, by=person)
    except ValueError as refused:
        assert "sound match" in str(refused) or "path file" in str(refused)
    assert case_chronology.clock_of(car)[2] == case_chronology.PATH
    # A hand placement stands over the file.
    hand = video(person, a_case, "Dash-5", name="Dash-5_202511061420_e.mp4")
    case_chronology.place(hand, dt.date(2025, 11, 6), 50000.0, by=person)
    added(hand, car_file(), by=person)
    assert case_chronology.clock_of(hand)[2] == case_chronology.HAND
    # A body camera's file carries no clock: the minute in its name places it last.
    body = video(person, a_case, "BWC2-1", name="BWC2-1_202511061420_a.mp4")
    assert case_chronology.clock_of(body)[2] == ""
    added(body, body_file(), by=person)
    date, second, how = case_chronology.clock_of(body)
    assert how == case_chronology.NAME
    named = camera_paths.name_moment_of("BWC2-1_202511061420_a.mp4")
    assert (date.isoformat(), second) == camera_paths._day_second(named)
    assert case_chronology.clock_surety(body)["word"] == "By its name"
    assert case_chronology.placed_words(body).startswith("by its file's name")
    # Sound (or the hand) replaces a name placement.
    case_chronology.place(
        body, dt.date(2025, 11, 6), 52000.0, by=person, how=case_chronology.SOUND
    )
    assert case_chronology.clock_of(body)[2] == case_chronology.SOUND
    assert camera_paths.place_from_path(camera_paths.of(body), by=person) is False


def test_the_catch_up_places_the_files_that_came_before_placing_existed(person, a_case):
    from core import case_chronology

    car = video(person, a_case, "Dash-4", name="Dash-4_202511061420_d.mp4")
    added(car, car_file(), by=person)
    body = video(person, a_case, "BWC2-1", name="BWC2-1_202511061420_a.mp4")
    added(body, body_file(), by=person)
    # As the files stood before v1.188.0: read, and placing nothing.
    for one in (car, body):
        one.clock_date = None
        one.clock_start = None
        one.clock_how = ""
        one.save(update_fields=["clock_date", "clock_start", "clock_how"])
        assert case_chronology.clock_of(one)[2] == ""
    assert camera_paths.catch_up_placements() == 2
    car.refresh_from_db()
    body.refresh_from_db()
    assert case_chronology.clock_of(car)[2] == case_chronology.PATH
    assert case_chronology.clock_of(body)[2] == case_chronology.NAME
    # Run again, nothing moves.
    assert camera_paths.catch_up_placements() == 0
    migration = (
        HERE / "core" / "migrations" / "0106_place_from_paths_catch_up.py"
    ).read_text(encoding="utf-8")
    assert "camera_paths.catch_up_placements()" in migration


def test_the_strip_lists_the_cameras_together_by_their_paths(person, a_case):
    from core import case_chronology

    a = video(person, a_case, "BWC1-1", name="BWC1-1_202511061420_a.mp4", seconds=400)
    b = video(person, a_case, "BWC2-1", name="BWC2-1_202511061420_b.mp4", seconds=400)
    added(a, body_file(seconds=400, still=True), by=person)
    added(b, body_file(seconds=400, still=True), by=person)
    date = case_chronology.clock_of(a)[0].isoformat()
    told = camera_paths.strip_suggestions(a_case, date)
    assert len(told) == 1
    one = told[0]
    assert sorted(one["ids"]) == sorted([str(a.pk), str(b.pk)])
    assert one["source"] == "from their paths" and one["names"] == [
        "Pat Doe",
        "Pat Doe",
    ]
    assert one["to"] > one["from"] and one["key"].startswith("new:")
    # The day's strip JSON carries them; a declined one is left out.
    day = case_chronology.day_of(a_case, case_chronology.clock_of(a)[0], strip=True)
    assert [s["key"] for s in day["paths"]] == [one["key"]]
    from core import incidents

    incidents.decline(a_case, one["key"])
    a_case.refresh_from_db()
    assert camera_paths.strip_suggestions(a_case, date) == []
    assert camera_paths.strip_suggestions(a_case, "1999-01-01") == []


def test_a_vehicles_streams_are_one_camera_on_the_cap_the_wall_and_the_page(
    person, a_case, client
):
    """A vehicle's streams as one camera (Phase 12 chapter 9, v1.205.0): the
    cap and the wall count units, the page says cameras and pictures, and
    the strip folds the streams into one lane."""
    from core import case_chronology, incidents, settings_store
    from django.urls import reverse
    from tests.helpers import signed_in

    front = video(person, a_case, "Dash-4 front")
    cabin = video(person, a_case, "Dash-4 cabin")
    body = video(person, a_case, "BWC2-1")
    other = video(person, a_case, "BWC3-1")
    added(front, car_file(), by=person)
    added(cabin, car_file(), by=person)
    assert camera_paths.stream_heads(a_case) == {str(cabin.pk): str(front.pk)}
    assert [len(group) for group in incidents.units_of([front, cabin, body])] == [2, 1]
    settings_store.set_to("incidents_most_cameras", 2)
    incident = incidents.make(
        a_case, "Unit and one", [front, cabin, body, other], by=person
    )
    titles = sorted(one.recording.title for one in incident.cameras.all())
    assert titles == ["BWC2-1", "Dash-4 cabin", "Dash-4 front"], "two units, 3 pictures"
    assert incidents.add_cameras(incident, [other], by=person) == 0, "no room left"
    settings_store.set_to("incidents_most_cameras", 8)
    assert incidents.add_cameras(incident, [other], by=person) == 1
    for camera in incident.cameras.all():
        incidents._placed(
            camera, incidents.HAND, 0.0, by=person, request=None, quietly=True
        )
    settings_store.set_to("incidents_wall", 2)
    on_wall = sorted(one.recording.title for one in incidents.wall_of(incident))
    assert len(on_wall) == 3 and "Dash-4 cabin" in on_wall, "the wall counts units"
    settings_store.set_to("incidents_wall", 8)
    signed_in(client, person)
    told = client.get(reverse("incident-state", args=[a_case.pk, incident.pk])).json()
    assert told["incident"]["count"] == 3 and told["incident"]["pictures"] == 4
    # The strip: one lane for the unit, its streams the head first.
    case_chronology.place(front, dt.date(2025, 11, 6), 50000.0, by=person)
    case_chronology.place(cabin, dt.date(2025, 11, 6), 50000.0, by=person)
    reading = case_chronology.day_of(a_case, dt.date(2025, 11, 6), strip=True)
    lanes = {bar["id"]: bar for bar in reading["bars"]}
    assert str(cabin.pk) not in lanes
    assert lanes[str(front.pk)]["streams"] == [str(front.pk), str(cabin.pk)]


# A path file that arrives after the writing is done (v1.235.0) ------------------------


def test_a_memo_or_comparison_written_before_a_path_file_says_so(person, a_case):
    """The maintainer's question: what if a path file is added after the
    summaries and everything else are written? What a page reads from the
    files is read afresh every time. A memo and a comparison are given the
    cameras' files when they are written, and had no way to say that one
    arrived, changed or left afterwards; now each remembers which files its
    cameras had."""
    from core import comparison, incident_assistant, incidents
    from core.assistant import DONE
    from core.comparison import Comparison
    from core.incident_assistant import IncidentMemo

    car = video(person, a_case, "Dash-4")
    incident = Incident.objects.create(case=a_case, name="Stop", created_by=person)
    camera = IncidentCamera.objects.create(incident=incident, recording=car)
    # Synced by a person already, so the file's arrival moves nothing
    # (v1.240.0: over the app's guess it would sync the camera, and the memo
    # would say that too).
    incidents.place_by_hand(camera, 0.0, by=person)

    def written(signature: str, when=None):
        fields = {
            "incident": incident,
            "state": DONE,
            "events_signature": incident_assistant.events_signature(incident),
            "cameras_signature": incident_assistant.cameras_signature(incident),
            "paths_signature": signature,
            "written_at": when or timezone.now(),
        }
        return IncidentMemo(**fields), Comparison(**fields)

    def marks(memo, compared) -> tuple[str, str]:
        return (
            incident_assistant.stale_words(memo, incident),
            comparison.stale_words(compared),
        )

    # No camera has a file: the signature says so, and nothing is marked.
    assert camera_paths.paths_signature(incident) == "none"
    memo, compared = written(camera_paths.paths_signature(incident))
    assert marks(memo, compared) == ("", "")
    # A file arrives: both say so, with the offer they already make.
    added(car, car_file(), by=person)
    with_one = camera_paths.paths_signature(incident)
    assert with_one != "none" and len(with_one) == 16
    assert marks(memo, compared) == (
        "The chronology has changed since this memo was written: a camera's "
        "path file was added, replaced or removed. Regenerate to write it on them.",
        "a camera's path file changed since",
    )
    # Written again with the file in hand: current.
    memo, compared = written(with_one)
    assert marks(memo, compared) == ("", "")
    # The file is replaced by another, then removed: marked each time.
    added(car, car_file(seconds=200), by=person, replace=True)
    assert camera_paths.paths_signature(incident) != with_one
    assert "path file" in marks(memo, compared)[0]
    memo, compared = written(camera_paths.paths_signature(incident))
    camera_paths.remove(camera_paths.of(car), by=person)
    assert "path file" in marks(memo, compared)[0]
    assert marks(memo, compared)[1] == "a camera's path file changed since"
    # A row from before this was kept has no signature and is judged by the
    # files' own dates: marked only when a file came after it was written.
    added(car, car_file(), by=person)
    before = timezone.now() - dt.timedelta(days=2)
    after = timezone.now() + dt.timedelta(minutes=5)
    assert "path file" in marks(*written("", before))[0]
    assert marks(*written("", after)) == ("", "")
    # A file on a camera of another incident, or of none, marks nothing here.
    other = video(person, a_case, "Dash-9")
    added(other, car_file(), by=person)
    memo, compared = written(camera_paths.paths_signature(incident))
    assert marks(memo, compared) == ("", "")
    # With Maps off nothing about path files is said anywhere.
    camera_paths.remove(camera_paths.of(car), by=person)
    assert "path file" in marks(memo, compared)[0]
    settings_store.set_to("maps", False)
    assert marks(memo, compared) == ("", "")


# Search finds the cameras' readings (v1.236.0) ----------------------------------------


def test_search_finds_what_the_cameras_files_record(person, a_case, client):
    """The surest way to ask when the lights were on: no assistant, every
    such moment in the case, each one to press. Found by the reading's own
    words and by whose camera it is."""
    car = video(person, a_case, "Dash-4")
    added(car, car_file(), by=person)
    body = video(person, a_case, "BWC2-1", name="BWC2-1_202511061420_x.mp4")
    added(body, body_file(), by=person)

    def readings(asked: str, kind: str = "") -> list[dict]:
        found = case_search.search(a_case, asked, kind)
        count = {one["key"]: one["count"] for one in found["kinds"]}.get("readings", 0)
        hits = [
            hit
            for group in found["groups"]
            for hit in group["hits"]
            if hit["who"] == "Camera's file"
        ]
        assert count == len(hits)
        return hits

    (lights,) = readings("lights")
    assert lights["when"] == "00:00:20" and lights["at"] == 20.0
    assert lights["url"] == f"/recording/{car.pk}?t=20.0"
    assert str(lights["text"]) == (
        "<mark>Lights</mark> on 14:20:23 to 14:22:23. Within 50 m then: nobody "
        "else&#x27;s camera. Nearest beyond: officer Pat Doe 189 m."
    )
    assert str(lights["under"]) == "unit 9082 (officer Sam Roe), an in-car camera"
    # A Search hit plays where you are and opens the Map at that moment.
    assert lights["preview"]["recording"] == str(car.pk)
    assert lights["map"].startswith(f"/case/{a_case.pk}") and lights["close"] is False
    # No reference stands in a reading on the page: that is the chat's.
    assert "[Recording" not in str(lights["text"])

    assert [one["when"] for one in readings("siren")] == ["00:00:20"]
    (activated,) = readings("activated")
    assert activated["url"].startswith(f"/recording/{body.pk}?t=61")
    assert "unit 9082 (officer Sam Roe) 612 m" in str(activated["text"])
    assert [one["when"] for one in readings("bookmark")] == ["00:03:20"]
    # By whose camera it is: one officer's lights, and every reading of a unit.
    assert len(readings("roe lights")) == 1 and readings("kim lights") == []
    # The unit's own eight readings, and the body camera's activation, which
    # names the unit as the nearest then.
    assert len(readings("9082")) == 9
    # And by who was near: the lights that came on with this officer nearest
    # are found by that officer's name, which is lit in the reading's words.
    (near_doe,) = readings("doe lights")
    assert "officer Pat <mark>Doe</mark> 189 m" in str(near_doe["text"])
    assert "<mark>Roe</mark>" in str(readings("roe lights")[0]["under"])
    # A word's other form finds it too, marked as close like any other kind.
    (close,) = readings("light")
    assert close["close"] is True
    # The kind narrows as every kind does, and stands with the others.
    assert case_search.KINDS[2] == ("readings", "Readings")
    only = case_search.search(a_case, "lights", "readings")
    assert only["kind"] == "readings" and len(only["groups"]) == 1
    # Never a position.
    every = " ".join(str(one["text"]) for one in readings("9082"))
    assert str(LAT) not in every and str(LON) not in every
    # On the page: the chip, the row, and the play button of a Search hit.
    signed_in(client, person)
    page = client.get(f"/case/{a_case.pk}?tab=search&q=lights").content.decode()
    assert "Readings (1)" in page and "Camera&#x27;s file" in page
    assert 'data-preview-seen="1"' in page
    # With Maps off, and in a case with no path file, there are none.
    settings_store.set_to("maps", False)
    assert readings("lights") == []
    settings_store.set_to("maps", True)
    camera_paths.remove(camera_paths.of(car), by=person)
    assert readings("lights") == [] and len(readings("activated")) == 1


# The officers who were here come first in the speaker picker (v1.237.0) ---------------


def test_the_cameras_file_says_whose_cameras_were_near_for_the_picker(
    person, a_case, client
):
    """Whoever is talking on a body camera is its wearer or someone within
    earshot, and the files know who that was. The file's answer for a moment
    names whose camera this is and whose cameras were near, and the picker,
    given a line's moment, offers those officers first. It orders and says how
    far; it names nobody by itself."""
    car = video(person, a_case, "Dash-4", seconds=300)
    added(car, car_file(), by=person)
    body = video(person, a_case, "BWC2-1", name="BWC2-1_202511061420_x.mp4")
    case_chronology.place(body, dt.date(2025, 11, 6), 51603.0, by=person)
    added(body, body_file(seconds=300, still=True), by=person)
    # A second camera of the car's own officer, standing where the car begins.
    second = video(person, a_case, "BWC9-1", name="BWC9-1_202511061420_y.mp4")
    case_chronology.place(second, dt.date(2025, 11, 6), 51603.0, by=person)
    added(second, body_file(seconds=300, still=True), by=person)
    camera_paths.CameraPath.objects.filter(recording=second).update(wearer="Sam Roe")

    told = camera_paths.where_at(car, 0.0)
    assert told["wearer"] == "Sam Roe" and told["near_metres"] == 50
    near = {one["title"]: one for one in told["near"]}
    assert near["BWC2-1"]["wearer"] == "Pat Doe" and near["BWC2-1"]["own"] is False
    assert near["BWC2-1"]["metres"] == 0
    # The officer's own other camera is marked as theirs: nobody else is near.
    assert near["BWC9-1"]["wearer"] == "Sam Roe" and near["BWC9-1"]["own"] is True
    # Still never a position.
    assert str(LAT) not in json.dumps(told) and "lat" not in json.dumps(told)
    signed_in(client, person)
    answer = client.get(reverse("camera-path-where", args=[car.pk]) + "?t=0").json()
    assert answer["wearer"] == "Sam Roe" and len(answer["near"]) == 2

    # The picker's script: a line's moment, the file asked once, the group.
    static = HERE / "static"
    picker = (static / "picker.js").read_text(encoding="utf-8")
    assert '"/path/where?t="' in picker and 'typeof options.at !== "number"' in picker
    assert "Here when this was said" in picker
    assert "Elsewhere, from the cameras' files" in picker
    assert "this camera's own officer" in picker
    # An officer's own second camera never makes them "near" themselves.
    assert "one.own || name === here.own" in picker
    # Without a moment or a file the picker is built as it was. Since
    # v1.287.0 the answer is kept without a fix: it then places nobody, and
    # still says whose camera this is (tests/test_officers_on_lines.py).
    assert "told && told.has_path ? told : null" in picker
    # The two places a line is given a speaker pass the line's own moment.
    for script in ("viewer.js", "speakers-page.js"):
        assert "at: segment.start," in (static / script).read_text(encoding="utf-8")


# The player's line: what the camera's own file says was happening (v1.238.0) ----------


def test_the_players_line_says_what_the_cameras_file_says(person, a_case, client):
    """One line in the Preview, kept in step with the picture: the lights and
    the siren while they are on, the speed, whether a body camera had been
    activated, standing still or moving, and who was near. From the file
    alone, wherever the player opens; without a path file, no line."""
    car = video(person, a_case, "Dash-4", seconds=300)
    added(car, car_file(), by=person)
    body = video(person, a_case, "BWC2-1", name="BWC2-1_202511061420_x.mp4")
    added(body, body_file(), by=person)

    def at(told: dict, t: float) -> list[dict]:
        return next(s for s in told["spans"] if s["from"] <= t < s["to"])["pills"]

    def words(told: dict, t: float) -> list[str]:
        return [one["text"] for one in at(told, t)]

    told = camera_paths.status_spans(car, 0.0, 300.0)
    # The recording's first second by the office's clock: 14:20:03.
    assert told["clock"] == 14 * 3600 + 20 * 60 + 3
    # Lights from 20 s to 140 s, the siren from 20 s to 80 s, each shown from
    # its own second and not from the next sample.
    assert "lights on" not in words(told, 10.0)
    assert {"lights on", "siren on"} <= set(words(told, 30.0))
    assert "lights on" in words(told, 100.0) and "siren on" not in words(told, 100.0)
    assert "lights on" not in words(told, 200.0)
    starts = {span["from"] for span in told["spans"]}
    assert {20.0, 80.0, 140.0} <= starts
    assert {"text": "lights on", "kind": "on"} in at(told, 30.0)
    # An in-car unit's speed, in its own unit; and who was near, or nearest.
    assert any(one.endswith(" mph") for one in words(told, 90.0))
    last = at(told, 30.0)[-1]
    assert last["kind"] in ("near", "quiet")
    assert last["text"].startswith(("near: ", "nearest: ", "nobody else within 50 m"))
    assert "officer" not in last["text"]
    # The spans cover the stretch asked for, end to end, in order.
    assert told["spans"][0]["from"] == 0.0 and told["spans"][-1]["to"] == 300.0
    for one, following in zip(told["spans"], told["spans"][1:], strict=False):
        assert one["to"] == following["from"] and one["pills"] != following["pills"]

    # A body camera: the silent minute before the officer activates it, then
    # that it was activated, and moving.
    mine = camera_paths.status_spans(body, 0.0, 120.0)
    assert words(mine, 30.0)[0] == "not yet activated: no sound"
    assert at(mine, 30.0)[0]["kind"] == "quiet"
    assert "activated 14:21:01" in words(mine, 90.0) and "moving" in words(mine, 90.0)
    assert 61.0 in {span["from"] for span in mine["spans"]}
    # Standing in one place, and for how long.
    stood = video(
        person, a_case, "BWC5-1", name="BWC5-1_202511061420_z.mp4", seconds=400
    )
    added(stood, body_file(seconds=400, still=True), by=person)
    there = camera_paths.status_spans(stood, 0.0, 400.0)
    assert "stood still 3 min" in words(there, 200.0)
    assert "moving" not in words(there, 200.0)
    # A stretch with no position says so, and names nobody as near.
    gapped = video(person, a_case, "BWC3-1", name="BWC3-1_202511061420_g.mp4")
    added(gapped, body_file(gap=(30, 50)), by=person)
    lost = camera_paths.status_spans(gapped, 0.0, 120.0)
    assert words(lost, 40.0)[-1] == "no position just now"
    # A whole long recording is sampled more coarsely, never without end.
    assert len(told["spans"]) <= camera_paths.STATUS_MOST + 10
    # Never a position.
    every = json.dumps([told, mine, there, lost])
    # (the latitude, 10.0, is also a time in seconds here: the longitude tells)
    assert str(LON) not in every and "lat" not in every and "lon" not in every

    # The player's reading carries it, asked for or not, wherever it opens.
    signed_in(client, person)
    got = client.get(f"/recording/{car.pk}/around", {"t": "30"}).json()
    assert got["seen"] == [] and got["status"]["clock"] == told["clock"]
    assert any(
        {"text": "lights on", "kind": "on"} in span["pills"]
        for span in got["status"]["spans"]
    )
    # No path file, or Maps off: no line at all.
    nothing = video(person, a_case, "Call")
    assert camera_paths.status_spans(nothing, 0.0, 60.0) is None
    assert (
        client.get(f"/recording/{nothing.pk}/around", {"t": "5"}).json()["status"]
        is None
    )
    settings_store.set_to("maps", False)
    assert camera_paths.status_spans(car, 0.0, 300.0) is None
    settings_store.set_to("maps", True)

    # The player: the line sits between the picture and the words, is drawn
    # for every opener (not only chat and Search, the maintainer's choice),
    # and is left out only of the small window that plays a voice sample.
    script = (HERE / "static" / "preview.js").read_text(encoding="utf-8")
    card = script.split("card.innerHTML =", 1)[1].split("if (column)", 1)[0]
    assert card.index("preview-media") < card.index("preview-status")
    assert card.index("preview-status") < card.index("preview-lines")
    assert "var status = told && !isSnippet() ? told.status : null;" in script
    assert "from the camera's file" in script
    line = script.split("function drawStatus(now)", 1)[1].split("function follow(", 1)[
        0
    ]
    assert "asked.seen" not in line
    assert "drawStatus(now);" in script.split("function follow(now, jump)", 1)[1][:200]
    css = (HERE / "static" / "app.css").read_text(encoding="utf-8")
    assert ".preview-status[hidden] { display: none; }" in css


# The path file's clock on an incident (v1.240.0) --------------------------------------
#
# The in-car file's clock in these tests is 14:20:03, second 51603 of the day.


def test_an_incident_places_an_in_car_video_from_its_path_file(person, a_case):
    """Until v1.240.0 an incident never read a path file's clock: the in-car
    video stood at the incident's start, Not synced yet, while the case's
    clock had it right."""
    from core import incidents

    body = video(person, a_case, "BWC2-1", stamp=stamp("14:10:05", "BWC2-1"))
    car = video(person, a_case, "Dash-4", seconds=300)
    added(car, car_file(), by=person)
    incident = incidents.make(a_case, "Stop", [car, body], by=person)
    cams = {one.recording.title: one for one in incident.cameras.all()}
    assert cams["BWC2-1"].placed == incidents.CLOCK and cams["BWC2-1"].starts_at == 0.0
    # Ten minutes after the body camera, as the two clocks say.
    assert cams["Dash-4"].placed == incidents.PATH
    assert cams["Dash-4"].starts_at == pytest.approx(600.0)
    assert cams["Dash-4"].is_synced() and cams["Dash-4"].placed_by == person
    assert incidents.PLACED_WORDS[incidents.PATH] == "From its path file"
    assert incidents.surety_of(cams["Dash-4"])["word"] == "Clear"
    assert incidents.placed_words(incident)[0] == "2 of 2 synced"
    # Placed in the making, as a read clock is: no row of its own.
    assert not Row.objects.filter(event="camera placed").exists()


def test_with_no_clock_in_any_picture_the_path_file_sets_the_incidents_clock(
    person, a_case
):
    from core import incidents

    car = video(person, a_case, "Dash-4", seconds=300)
    added(car, car_file(drift=5.0), by=person)
    mute = video(person, a_case, "Mute", seconds=300)
    incident = incidents.make(a_case, "Stop", [mute, car], by=person)
    incident.refresh_from_db()
    assert incident.clock_zero == pytest.approx(51603.0)
    assert incident.clock_date == "11/06/2025"
    # First and last readings five seconds apart: said to be unchecked.
    assert incident.clock_checked is False
    camera = incident.cameras.get(recording=car)
    assert camera.placed == incidents.PATH and camera.starts_at == 0.0
    assert incidents.surety_of(camera)["word"] == "Likely"


def test_sync_all_takes_the_path_file_before_the_sound_and_says_so(person, a_case):
    from core import incidents

    body = video(person, a_case, "BWC2-1", stamp=stamp("14:10:05", "BWC2-1"))
    car = video(person, a_case, "Dash-4", seconds=300)
    added(car, car_file(), by=person)
    incident = incidents.make(a_case, "Stop", [body, car], by=person)
    camera = incident.cameras.get(recording=car)
    # As it stood before this release: the app's guess at the start.
    IncidentCamera.objects.filter(pk=camera.pk).update(
        placed=incidents.GUESS, starts_at=0.0
    )
    camera.refresh_from_db()
    assert incidents.needs_hand_reason(camera) == "", "one press away"
    got = incidents.sync_rounds(incident, list(incident.cameras.all()), by=person)
    assert got[str(camera.pk)] == incidents.ROUND_PATH
    assert incidents.rounds_line(got) == "Syncing 1 camera: 1 from its path file."
    camera.refresh_from_db()
    assert camera.placed == incidents.PATH and camera.starts_at == pytest.approx(600.0)
    row = Row.objects.get(event="camera placed")
    assert row.details["how"] == "path"


def test_a_path_file_that_comes_or_goes_moves_only_what_the_app_guessed(person, a_case):
    from core import incidents

    body = video(person, a_case, "BWC2-1", stamp=stamp("14:10:05", "BWC2-1"))
    car = video(person, a_case, "Dash-4", seconds=300)
    by_hand = video(person, a_case, "Dash-5", seconds=300)
    incident = incidents.make(a_case, "Stop", [body, car, by_hand], by=person)
    hand = incident.cameras.get(recording=by_hand)
    incidents.place_by_hand(hand, 42.0, by=person)
    assert incident.cameras.get(recording=car).placed == incidents.GUESS
    # The files arrive after the incident was made.
    added(car, car_file(), by=person)
    added(by_hand, car_file(), by=person)
    camera = incident.cameras.get(recording=car)
    assert camera.placed == incidents.PATH and camera.starts_at == pytest.approx(600.0)
    hand.refresh_from_db()
    assert hand.placed == incidents.HAND and hand.starts_at == 42.0, "a person's stands"
    # A replacement places afresh; a removal sends the camera back to the guess.
    added(car, car_file(drift=5.0), by=person, replace=True)
    camera.refresh_from_db()
    assert camera.placed == incidents.PATH
    assert incidents.surety_of(camera)["word"] == "Likely"
    camera_paths.remove(camera_paths.of(car), by=person)
    camera.refresh_from_db()
    assert camera.placed == incidents.GUESS and not camera.is_synced()


def test_the_incident_page_offers_from_its_path_file(person, a_case, client):
    from core import incidents

    body = video(person, a_case, "BWC2-1", stamp=stamp("14:10:05", "BWC2-1"))
    car = video(person, a_case, "Dash-4", seconds=300)
    added(car, car_file(), by=person)
    incident = incidents.make(a_case, "Stop", [body, car], by=person)
    camera = incident.cameras.get(recording=car)
    incidents.place_by_hand(camera, 0.0, by=person)
    signed_in(client, person)
    told = client.get(reverse("incident-state", args=[a_case.pk, incident.pk])).json()
    by_title = {one["title"]: one for one in told["cameras"]}
    assert by_title["Dash-4"]["path_time"] == "06 Nov 2025 14:20:03"
    assert by_title["BWC2-1"]["path_time"] == ""
    act = reverse("incident-act", args=[a_case.pk, incident.pk])
    answer = client.post(
        act, {"action": "place", "camera": str(camera.pk), "how": "path"}
    )
    assert answer.status_code == 200
    mine = {one["title"]: one for one in answer.json()["state"]["cameras"]}["Dash-4"]
    assert mine["placed"] == "path" and mine["placed_words"] == "From its path file"
    assert mine["starts_at"] == pytest.approx(600.0) and mine["synced"] is True
    assert mine["surety"]["word"] == "Clear"
    refused = client.post(
        act,
        {
            "action": "place",
            "camera": str(incident.cameras.get(recording=body).pk),
            "how": "path",
        },
    )
    assert refused.status_code == 400
    script = (HERE / "static" / "incident.js").read_text(encoding="utf-8")
    assert "data-how='path'" in script and 'path: "Path file"' in script


def test_the_catch_up_places_the_guessed_cameras_with_a_path_clock_once(person, a_case):
    from core import incidents

    body = video(person, a_case, "BWC2-1", stamp=stamp("14:10:05", "BWC2-1"))
    car = video(person, a_case, "Dash-4", seconds=300)
    settled = video(person, a_case, "Dash-5", seconds=300)
    added(car, car_file(), by=person)
    added(settled, car_file(), by=person)
    incident = incidents.make(a_case, "Stop", [body, car, settled], by=person)
    # As the two stood before this release, one of them set by a person since.
    IncidentCamera.objects.filter(recording=car).update(
        placed=incidents.GUESS, starts_at=0.0, placed_by=None
    )
    incidents.place_by_hand(incident.cameras.get(recording=settled), 7.0, by=person)
    assert incidents.catch_up_path_places() == 1
    camera = incident.cameras.get(recording=car)
    assert camera.placed == incidents.PATH and camera.starts_at == pytest.approx(600.0)
    assert camera.placed_by == person, "whoever added the file"
    assert incident.cameras.get(recording=settled).placed == incidents.HAND
    assert incidents.catch_up_path_places() == 0, "run again, nothing moves"
    migration = (
        HERE / "core" / "migrations" / "0112_incident_path_places.py"
    ).read_text(encoding="utf-8")
    assert "incidents.catch_up_path_places()" in migration


def test_a_guess_starts_at_the_minute_in_the_name_when_the_file_has_no_time(
    person, a_case
):
    from core import incidents

    body = video(person, a_case, "BWC2-1", stamp=stamp("14:10:05", "BWC2-1"))
    named = video(person, a_case, "BWC3-1", name="BWC3-1_202511062027_abc.mp4")
    plain = video(person, a_case, "Plain")
    incident = incidents.make(a_case, "Stop", [body, named, plain], by=person)
    minute = camera_paths.name_moment_of(named.original_filename)
    wanted = incidents._wrapped(minute.hour * 3600 + minute.minute * 60 - 51003.0)
    camera = incident.cameras.get(recording=named)
    assert camera.placed == incidents.GUESS and not camera.is_synced()
    assert camera.starts_at == pytest.approx(wanted)
    # With nothing to go by, the incident's start, as before.
    assert incident.cameras.get(recording=plain).starts_at == 0.0


def test_the_clocks_camera_read_again_moves_the_path_placed_with_it(person, a_case):
    from core import incidents

    body = video(person, a_case, "BWC2-1", stamp=stamp("14:10:05", "BWC2-1"))
    car = video(person, a_case, "Dash-4", seconds=300)
    added(car, car_file(), by=person)
    incident = incidents.make(a_case, "Stop", [body, car], by=person)
    body.stamp = stamp("14:10:15", "BWC2-1")
    body.save(update_fields=["stamp"])
    incidents.place_from_clock(incident.cameras.get(recording=body), by=person)
    camera = incident.cameras.get(recording=car)
    assert camera.placed == incidents.PATH and camera.starts_at == pytest.approx(590.0)


def test_a_time_typed_on_the_cases_clock_stands_over_the_path_file(person, a_case):
    """From the strip or the chronology a camera placed by hand on the case's
    clock arrives by hand, whatever its path file says."""
    from core import incidents

    body = video(person, a_case, "BWC2-1", stamp=stamp("14:10:05", "BWC2-1"))
    body.stamp["date"] = "11/06/2025"
    body.save(update_fields=["stamp"])
    car = video(person, a_case, "Dash-4", seconds=300)
    case_chronology.place(car, dt.date(2025, 11, 6), 51303.0, by=person)
    added(car, car_file(), by=person)
    incident = case_chronology.make_incident(
        a_case, dt.date(2025, 11, 6), (51000.0, 52000.0), "Stop", [body, car], by=person
    )
    camera = incident.cameras.get(recording=car)
    assert camera.placed == incidents.HAND and camera.starts_at == pytest.approx(300.0)

"""Endpoints: other programs send sound and get its words back (Phase 13
chapter 17, ADR 0034).

The rules checked here. The Endpoint is Off as shipped and cannot be turned
on without the Fast lane. A Service has a key of its own, shown once and
kept only as a fingerprint. A call is answered in the one call, by the Fast
lane, at the lowest priority there is, below every job of the app's own;
its sound and its job are deleted whatever happened; and it is refused with
a code and one plain sentence, cheapest check first. A line is kept for
every call for 90 days, never the sound or the words; a call writes no
audit row, and every change on the Endpoints page writes one. The month's
counts go to the Usage page and the Usage report, by Service, and never go
down.
"""

from __future__ import annotations

import html
import json
import shutil
import time
from datetime import timedelta
from io import BytesIO
from pathlib import Path

import numpy as np
import pytest
from core import endpoints, panel, queue, settings_store, usage, usage_report, whisperx
from core.audit import Row
from core.endpoints import EndpointCall, EndpointLife, Service, ServiceKey
from core.models import User
from core.usage import UsageMonth
from django.conf import settings as django_settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.urls import reverse
from django.utils import timezone
from docx import Document
from tests.helpers import signed_in, write_wav

PASSWORD = "a-long-enough-password"
ROOT = Path(__file__).resolve().parents[2]
URL = endpoints.PATH
MACHINE = "192.0.2.10"


@pytest.fixture
def admin(db):
    return User.objects.create_local_admin("asker", PASSWORD)


@pytest.fixture
def person(db):
    return User.objects.create(username="ana", display_name="Ana Alvarez")


class Lane:
    """The Fast lane, standing in: it takes a job, says where it stands when
    asked, gives the words, and remembers what it was told to delete."""

    def __init__(self) -> None:
        self.submitted: list[dict] = []
        self.deleted: list[tuple] = []
        self.states = ["queued", "running", "done"]
        self.segments = [{"text": " Hello there."}, {"text": "How are you? "}]
        self.listed: list[dict] = []

    def submit(self, audio, request, lane="", own=True, timeout=600):
        self.submitted.append(
            {
                "request": request,
                "lane": lane,
                "own": own,
                "there": Path(audio).exists(),
                "name": Path(audio).name,
            }
        )
        return whisperx.Submitted(id="job-1", position=0, audio_minutes_ahead=0.0)

    def status_of(self, job_id, lane="", timeout=30):
        state = self.states.pop(0) if len(self.states) > 1 else self.states[0]
        if isinstance(state, dict):
            return {"id": job_id, **state}
        return {"id": job_id, "state": state}

    def result(self, job_id, lane="", timeout=600):
        return {"segments": self.segments}

    def delete(self, job_id, lane=""):
        self.deleted.append((job_id, lane))

    def jobs(self, lane=""):
        return self.listed


@pytest.fixture
def lane(db, settings, monkeypatch):
    """The Fast lane installed and answering, the sound decoded by a
    stand-in (CI has no ffmpeg), and no waiting between questions."""
    settings.WHISPERX_FAST_URL = "http://whisperx-fast:8000"
    fake = Lane()
    for name in ("submit", "status_of", "result", "delete", "jobs"):
        monkeypatch.setattr(whisperx, name, getattr(fake, name))
    monkeypatch.setattr(whisperx, "is_alive", lambda lane="", timeout=5: True)
    whisperx.forget_alive()
    monkeypatch.setattr(endpoints.time, "sleep", lambda seconds: None)

    fake.seconds = 19.0
    fake.decoded = []

    def decode(source, target, most_seconds):
        fake.decoded.append((Path(source), Path(target), most_seconds))
        Path(target).write_bytes(b"RIFF")
        if fake.seconds > most_seconds:
            raise endpoints.TooLong
        return fake.seconds

    monkeypatch.setattr(endpoints, "decode", decode)
    return fake


@pytest.fixture
def on(lane, admin):
    endpoints.turn(True, admin)
    return lane


def a_service(admin, name="GIDEON", **more) -> tuple[Service, str]:
    return endpoints.add_service(
        name=name,
        purpose=more.pop("purpose", "Dictation in its chat box"),
        places=more.pop("places", ""),
        per_minute=more.pop("per_minute", 30),
        actor=admin,
    )


def call(client, key=None, sound=b"not really sound", machine=MACHINE, **fields):
    data = dict(fields)
    if sound is not None:
        data["file"] = SimpleUploadedFile("what the caller named it.webm", sound)
    headers = {"HTTP_X_FORWARDED_FOR": machine}
    if key:
        headers["HTTP_AUTHORIZATION"] = f"Bearer {key}"
    return client.post(URL, data=data, **headers)


def refused(answer) -> str:
    said = json.loads(answer.content)
    assert set(said) == {"error"} and set(said["error"]) == {"code", "message"}
    assert said["error"]["message"].endswith(".")
    return said["error"]["code"]


def left_in_scratch() -> list:
    folder = Path(django_settings.SCRATCH_DIR) / "endpoint"
    return sorted(folder.iterdir()) if folder.is_dir() else []


# Off as shipped, and the switch ----------------------------------------------------


def test_the_endpoint_is_off_as_shipped_and_refuses_every_call(lane, admin, client):
    assert endpoints.on() is False
    _service, key = a_service(admin)
    answer = call(client, key)
    assert answer.status_code == 503 and refused(answer) == "endpoint_off"
    # Nothing was read, nothing sent on, and the line names the Service.
    assert lane.decoded == [] and lane.submitted == []
    line = EndpointCall.objects.get()
    assert (line.how, line.service_name, line.machine) == (
        "endpoint_off",
        "GIDEON",
        MACHINE,
    )


def test_it_cannot_be_turned_on_without_the_fast_lane(admin, settings, client):
    settings.WHISPERX_FAST_URL = ""
    with pytest.raises(endpoints.Refused, match="Fast lane"):
        endpoints.turn(True, admin)
    assert endpoints.on() is False and endpoints.first_on() is None
    page = signed_in(client, admin).get(reverse("panel-endpoints")).content.decode()
    assert "The Fast lane is not installed on this server," in page
    assert "<code>./transcribe add fast-lane</code>" in page
    assert 'class="small primary" disabled' in page


def test_the_switch_writes_an_audit_row_each_way_and_remembers_the_first_day(
    lane, admin
):
    before = Row.objects.count()
    endpoints.turn(True, admin)
    assert endpoints.on() and endpoints.first_on() is not None
    first = endpoints.first_on()
    endpoints.turn(True, admin)  # already on: nothing happens
    endpoints.turn(False, admin)
    endpoints.turn(True, admin)
    events = list(Row.objects.order_by("id").values_list("event", flat=True)[before:])
    assert events == ["Endpoint turned on", "Endpoint turned off", "Endpoint turned on"]
    assert endpoints.first_on() == first and EndpointLife.objects.count() == 1


# A Service and its key --------------------------------------------------------------


def test_a_key_is_long_random_and_kept_only_as_a_fingerprint(on, admin):
    service, key = a_service(admin)
    assert key.startswith(endpoints.KEY_STARTS) and len(key) >= 40
    assert a_service(admin, "Another")[1] != key
    held = ServiceKey.objects.get(service=service)
    assert (
        held.fingerprint == endpoints.fingerprint(key) and len(held.fingerprint) == 64
    )
    assert key not in held.fingerprint
    # Nothing the app keeps of a Service holds the key.
    kept = json.dumps(
        list(Service.objects.values()) + list(ServiceKey.objects.values()), default=str
    )
    assert key not in kept and key[len(endpoints.KEY_STARTS) :] not in kept
    assert endpoints.service_for(key) == service
    assert endpoints.service_for(key + "x") is None
    assert endpoints.service_for("") is None


def test_adding_a_service_shows_its_key_once_and_writes_a_row(on, admin, client):
    signed_in(client, admin)
    before = Row.objects.count()
    answer = client.post(
        reverse("panel-endpoint-add"),
        {
            "name": "  Intake   kiosk ",
            "purpose": "The front desk's form",
            "places": "192.0.2.31",
            "per_minute": "6",
        },
    )
    assert answer.status_code == 200
    page = answer.content.decode()
    service = Service.objects.get(name="Intake kiosk")
    assert (service.per_minute, service.places, service.added_by) == (
        6,
        "192.0.2.31",
        "asker",
    )
    assert "The key for Intake kiosk" in page
    assert "This is the only time this key is shown." in page
    assert "through the office password manager. Never by email or chat." in page
    shown = page.split('<code id="ep-key-words">', 1)[1].split("</code>", 1)[0]
    assert endpoints.service_for(shown) == service
    row = Row.objects.order_by("-id").first()
    assert Row.objects.count() == before + 1
    assert (row.event, row.object_label, row.actor_username) == (
        "Endpoint service added",
        "Intake kiosk",
        "asker",
    )
    assert shown not in json.dumps(row.details)
    # A second look never finds the key: not on the page, not in its details.
    again = client.get(reverse("panel-endpoints"), {"service": service.pk})
    assert shown not in again.content.decode()
    assert "One key, made" in again.content.decode()


def test_a_name_is_needed_and_is_one_services_alone(on, admin, client):
    a_service(admin, "GIDEON")
    for name, why in (
        ("", "Type a name for the service."),
        ("gideon", 'There is already a service called "gideon".'),
        ("x" * 61, "A service's name can be 60 characters at most."),
    ):
        with pytest.raises(endpoints.Refused) as refusal:
            a_service(admin, name)
        assert str(refusal.value) == why
    # On the page the form comes back with the reason and what was typed.
    answer = signed_in(client, admin).post(
        reverse("panel-endpoint-add"), {"name": "GIDEON", "purpose": "Again"}
    )
    page = answer.content.decode()
    assert "There is already a service called &quot;GIDEON&quot;." in page
    assert 'value="Again"' in page and Service.objects.count() == 1


def test_where_a_service_calls_from_is_addresses_and_ranges(on, admin):
    assert endpoints.places_from(" 192.0.2.10, 192.0.2.0/24\n2001:db8::1 ") == [
        "192.0.2.10",
        "192.0.2.0/24",
        "2001:db8::1",
    ]
    assert endpoints.places_from("192.0.2.10/32 192.0.2.10") == ["192.0.2.10"]
    with pytest.raises(endpoints.Refused, match='"the-kiosk" is not an address'):
        endpoints.places_from("192.0.2.10, the-kiosk")
    service, _key = a_service(admin, places="192.0.2.10, 198.51.100.0/24")
    assert endpoints.places_words(service) == "192.0.2.10, 198.51.100.0/24 only"
    assert endpoints.may_call_from(service, "192.0.2.10")
    assert endpoints.may_call_from(service, "198.51.100.77")
    assert endpoints.may_call_from(service, "::ffff:192.0.2.10")
    assert not endpoints.may_call_from(service, "192.0.2.11")
    assert not endpoints.may_call_from(service, "")
    assert not endpoints.may_call_from(service, None)
    anywhere, _key = a_service(admin, "Anywhere")
    assert endpoints.places_words(anywhere) == "Any machine in the office"
    assert endpoints.may_call_from(anywhere, "203.0.113.9")


# A call that is answered ------------------------------------------------------------


def test_a_call_is_answered_in_the_one_call_and_leaves_nothing(on, admin, client):
    service, key = a_service(admin)
    audit_before = Row.objects.count()
    answer = call(client, key, prompt="Alvarez, Ruiz\nMiranda")
    assert answer.status_code == 200
    assert json.loads(answer.content) == {"text": "Hello there. How are you?"}

    sent = on.submitted[0]
    assert sent["lane"] == whisperx.FAST and sent["own"] is False
    # The sound was there for the call, named by the app and not the caller.
    assert sent["there"] and sent["name"].endswith(".wav")
    assert "caller" not in sent["name"]
    request = sent["request"]
    assert request["priority"] == endpoints.PRIORITY == 0
    assert request["model"] == "large-v3-turbo"  # none was named
    assert request["task"] == "transcribe" and request["recogniser"] == "whisper"
    assert request["diarize"] is False and request["language"] == ""
    assert request["vocabulary"] == ["Alvarez", "Ruiz", "Miranda"]
    assert request["client_reference"].startswith("endpoint-")
    # The job and its result are deleted at once, and so is the sound.
    assert on.deleted == [("job-1", whisperx.FAST)]
    assert left_in_scratch() == []

    line = EndpointCall.objects.get()
    assert (line.how, line.service, line.service_name) == (
        "answered",
        service,
        "GIDEON",
    )
    assert (line.machine, line.model, line.sound_seconds) == (
        MACHINE,
        "large-v3-turbo",
        19.0,
    )
    assert line.file_bytes == len(b"not really sound") and line.took_seconds >= 0
    assert Service.objects.get(pk=service.pk).last_call == line.at
    # A call writes no audit row, and nothing of its content is kept.
    assert Row.objects.count() == audit_before
    kept = json.dumps(list(EndpointCall.objects.values()), default=str)
    for word in ("Hello", "Alvarez", "caller", "webm"):
        assert word not in kept


def test_a_call_may_ask_for_the_fuller_model_a_language_and_plain_text(
    on, admin, client
):
    _service, key = a_service(admin)
    answer = call(client, key, model="large-v3", language="ES", response_format="text")
    assert answer.status_code == 200
    assert answer["Content-Type"].startswith("text/plain")
    assert answer.content.decode() == "Hello there. How are you?"
    request = on.submitted[0]["request"]
    assert (request["model"], request["language"]) == ("large-v3", "es")
    assert EndpointCall.objects.get().model == "large-v3"


def test_an_empty_sound_gives_empty_words_and_the_lane_is_not_asked(on, admin, client):
    _service, key = a_service(admin)
    on.seconds = 0.0
    answer = call(client, key)
    assert answer.status_code == 200 and json.loads(answer.content) == {"text": ""}
    assert on.submitted == [] and left_in_scratch() == []
    assert EndpointCall.objects.get().how == "answered"


def test_no_session_no_cookie_and_no_csrf_token_are_part_of_a_call(on, admin):
    from django.test import Client

    _service, key = a_service(admin)
    strict = Client(enforce_csrf_checks=True)
    answer = call(strict, key)
    assert answer.status_code == 200
    assert not answer.cookies
    # A signed-in Admin's session is no key.
    signed_in(strict, admin)
    answer = call(strict)
    assert answer.status_code == 401 and refused(answer) == "no_key"


def test_only_post_is_a_call(on, client):
    answer = client.get(URL)
    assert answer.status_code == 405 and answer["Allow"] == "POST"
    assert json.loads(answer.content)["error"]["code"] == "post_only"
    assert EndpointCall.objects.count() == 0


# Refusals, cheapest first -----------------------------------------------------------


def test_no_key_and_a_wrong_key_are_one_line_a_minute_for_a_machine(on, client):
    for _ in range(3):
        answer = call(client, "gte_not-a-key-the-app-knows")
        assert answer.status_code == 401 and refused(answer) == "wrong_key"
    assert call(client).status_code == 401
    assert refused(call(client, machine="192.0.2.44")) == "no_key"
    lines = {(one.how, one.machine): one.number for one in EndpointCall.objects.all()}
    assert lines == {
        ("wrong_key", MACHINE): 3,
        ("no_key", MACHINE): 1,
        ("no_key", "192.0.2.44"): 1,
    }
    assert all(one.service is None for one in EndpointCall.objects.all())
    assert on.decoded == [] and on.submitted == []
    # A minute later the same machine starts a line of its own.
    EndpointCall.objects.update(at=timezone.now() - timedelta(seconds=61))
    call(client, "gte_not-a-key-the-app-knows")
    assert EndpointCall.objects.filter(how="wrong_key").count() == 2


def test_a_paused_service_is_refused_and_resumed_with_the_same_key(on, admin, client):
    service, key = a_service(admin)
    endpoints.pause(service, admin)
    answer = call(client, key)
    assert answer.status_code == 403 and refused(answer) == "service_paused"
    assert on.decoded == []
    endpoints.resume(Service.objects.get(pk=service.pk), admin)
    assert call(client, key).status_code == 200
    assert list(Row.objects.order_by("-id").values_list("event", flat=True)[:2]) == [
        "Endpoint service resumed",
        "Endpoint service paused",
    ]


def test_a_right_key_from_a_wrong_place_is_refused_and_written(on, admin, client):
    _service, key = a_service(admin, places="192.0.2.10")
    assert call(client, key).status_code == 200
    answer = call(client, key, machine="192.0.2.99")
    assert answer.status_code == 403 and refused(answer) == "wrong_place"
    line = EndpointCall.objects.order_by("-id").first()
    assert (line.how, line.machine, line.service_name) == (
        "wrong_place",
        "192.0.2.99",
        "GIDEON",
    )
    assert len(on.decoded) == 1


def test_calls_a_minute_is_the_services_own(on, admin, client):
    _service, key = a_service(admin, per_minute=2)
    assert call(client, key).status_code == 200
    assert call(client, key).status_code == 200
    answer = call(client, key)
    assert answer.status_code == 429 and refused(answer) == "too_many"
    assert 1 <= int(answer["Retry-After"]) <= 60
    assert "over its 2 calls a minute" in json.loads(answer.content)["error"]["message"]
    # A refusal for being over does not itself count, so the minute ends.
    assert call(client, key).status_code == 429
    EndpointCall.objects.filter(how="answered").update(
        at=timezone.now() - timedelta(seconds=61)
    )
    assert call(client, key).status_code == 200
    # Another Service's calls are its own.
    _other, other_key = a_service(admin, "Intake kiosk")
    assert call(client, other_key).status_code == 200


def test_a_file_over_the_largest_is_refused_before_it_is_read(on, admin, client):
    _service, key = a_service(admin)
    settings_store.set_to("endpoint_largest_mb", 1)
    answer = call(client, key, sound=b"x" * (1024 * 1024 + 70 * 1024))
    assert answer.status_code == 413 and refused(answer) == "too_large"
    assert "larger than 1 MB" in json.loads(answer.content)["error"]["message"]
    assert on.decoded == [] and left_in_scratch() == []
    line = EndpointCall.objects.get()
    assert (line.how, line.over, line.file_bytes) == ("too_large", 1, None)
    assert endpoints.ended_words(line.how, line.over) == "over 1 MB"


def test_a_file_that_says_less_than_it_sends_is_stopped_at_the_limit(
    on, admin, client, monkeypatch
):
    from core import endpoint_pages

    _service, key = a_service(admin)
    settings_store.set_to("endpoint_largest_mb", 1)
    # The declared length is believed too readily here, so the reading itself
    # must stop: the same call with a generous allowance for the form.
    monkeypatch.setattr(endpoint_pages, "FORM_ALLOWANCE", 10 * 1024 * 1024)
    answer = call(client, key, sound=b"x" * (1024 * 1024 + 70 * 1024))
    assert answer.status_code == 413 and refused(answer) == "too_large"
    assert on.decoded == [] and left_in_scratch() == []


def test_a_wrong_model_or_language_is_refused_with_what_is_allowed(on, admin, client):
    _service, key = a_service(admin)
    answer = call(client, key, model="whisper-1")
    assert answer.status_code == 400 and refused(answer) == "wrong_model"
    said = json.loads(answer.content)["error"]["message"]
    assert "large-v3-turbo" in said and "large-v3" in said
    answer = call(client, key, language="xx")
    assert answer.status_code == 400 and refused(answer) == "wrong_language"
    assert refused(call(client, key, language="english")) == "wrong_language"
    assert on.submitted == [] and left_in_scratch() == []


def test_a_call_with_no_sound_or_no_readable_sound_is_refused(
    on, admin, client, monkeypatch
):
    _service, key = a_service(admin)
    answer = call(client, key, sound=None, model="large-v3")
    assert answer.status_code == 400 and refused(answer) == "not_sound"
    assert refused(call(client, key, sound=b"")) == "not_sound"

    def not_sound(source, target, most_seconds):
        raise endpoints.NotSound

    monkeypatch.setattr(endpoints, "decode", not_sound)
    answer = call(client, key)
    assert answer.status_code == 400 and refused(answer) == "not_sound"
    assert on.submitted == [] and left_in_scratch() == []


def test_sound_over_the_longest_is_refused_without_being_written(on, admin, client):
    _service, key = a_service(admin)
    on.seconds = 5 * 60 + 40
    answer = call(client, key)
    assert answer.status_code == 400 and refused(answer) == "too_long"
    assert "longer than 5 minutes" in json.loads(answer.content)["error"]["message"]
    assert on.submitted == [] and left_in_scratch() == []
    # The decoding was told to stop at the limit.
    assert on.decoded[0][2] == 5 * 60
    line = EndpointCall.objects.get()
    assert endpoints.ended_words(line.how, line.over) == "over 5 minutes"


def test_a_call_not_answered_in_time_is_told_busy_and_its_job_cancelled(
    on, admin, client, monkeypatch
):
    _service, key = a_service(admin)
    on.states = ["queued"]  # behind the office's own work, and it stays there
    clock = iter(range(0, 10000, 7))
    monkeypatch.setattr(endpoints.time, "monotonic", lambda: next(clock))
    answer = call(client, key)
    assert answer.status_code == 503 and refused(answer) == "busy"
    assert answer["Retry-After"] == str(endpoints.BUSY_RETRY)
    assert on.deleted == [("job-1", whisperx.FAST)]
    assert left_in_scratch() == []
    assert EndpointCall.objects.get().how == "busy"


def test_one_call_more_than_the_app_holds_is_told_busy_at_once(
    on, admin, client, monkeypatch
):
    _service, key = a_service(admin)
    monkeypatch.setattr(endpoints, "held_at_once", lambda: 0)
    answer = call(client, key)
    assert answer.status_code == 503 and refused(answer) == "busy"
    assert "as many calls as it may" in json.loads(answer.content)["error"]["message"]
    assert on.decoded == [] and on.submitted == []


def test_the_places_for_calls_are_counted_across_connections(db, monkeypatch):
    monkeypatch.setattr(endpoints, "held_at_once", lambda: 2)
    other = connection.copy()
    try:
        with other.cursor() as cursor:
            for place in range(2):
                cursor.execute(
                    "SELECT pg_try_advisory_lock(%s, %s)", [endpoints.PLACE_LOCK, place]
                )
                assert cursor.fetchone()[0] is True
            # Every place is held elsewhere: this request gets none.
            assert endpoints.take_a_place() is None
            cursor.execute(
                "SELECT pg_advisory_unlock(%s, %s)", [endpoints.PLACE_LOCK, 1]
            )
            assert endpoints.take_a_place() == 1
            endpoints.give_back(1)
    finally:
        other.close()


def test_the_calls_held_at_once_are_a_quarter_of_the_web_tier(monkeypatch):
    monkeypatch.delenv("GUNICORN_WORKERS", raising=False)
    monkeypatch.delenv("GUNICORN_THREADS", raising=False)
    assert endpoints.held_at_once() == 4
    monkeypatch.setenv("GUNICORN_WORKERS", "2")
    monkeypatch.setenv("GUNICORN_THREADS", "2")
    assert endpoints.held_at_once() == 1
    monkeypatch.setenv("GUNICORN_WORKERS", "16")
    assert endpoints.held_at_once() == 8


def test_a_maintenance_window_refuses_a_call_in_json(on, admin, client):
    from core import maintenance

    _service, key = a_service(admin)
    now = timezone.now()
    maintenance.MaintenanceWindow.objects.create(
        starts=now - timedelta(minutes=5),
        ends=now + timedelta(minutes=30),
        scheduled_by=admin,
    )
    assert maintenance.open_now() is not None
    answer = call(client, key)
    assert answer.status_code == 503 and refused(answer) == "maintenance"
    assert answer["Content-Type"].startswith("application/json")
    assert on.decoded == []


def test_a_lane_that_is_down_or_fails_is_not_available(on, admin, client, monkeypatch):
    _service, key = a_service(admin)

    def down(*args, **kwargs):
        raise whisperx.ServiceError("not there", "service_unreachable")

    monkeypatch.setattr(whisperx, "submit", down)
    answer = call(client, key)
    assert answer.status_code == 503 and refused(answer) == "not_available"
    assert left_in_scratch() == []
    monkeypatch.setattr(whisperx, "submit", on.submit)
    on.states = [{"state": "failed", "failure": {"reason_class": "internal"}}]
    answer = call(client, key)
    assert answer.status_code == 503 and refused(answer) == "not_available"
    assert on.deleted[-1] == ("job-1", whisperx.FAST)
    # A file the service itself could not read is the caller's, not the lane's.
    on.states = [{"state": "failed", "failure": {"reason_class": "bad_input"}}]
    assert refused(call(client, key)) == "not_sound"


def test_a_job_taken_before_its_answer_was_lost_is_looked_for_and_deleted(
    on, monkeypatch
):
    def lost(audio, request, lane="", own=True, timeout=600):
        on.listed = [
            {"id": "job-7", "client_reference": request["client_reference"]},
            {"id": "job-8", "client_reference": "a-run-of-the-apps-own"},
        ]
        raise whisperx.ServiceError("cut short", "service_unreachable")

    monkeypatch.setattr(whisperx, "submit", lost)
    with pytest.raises(endpoints.NotAvailable):
        endpoints.transcribe(
            Path("sound.wav"),
            model="large-v3-turbo",
            language="",
            vocabulary=[],
            deadline=time.monotonic() + 30,
        )
    assert on.deleted == [("job-7", whisperx.FAST)]


# Last in line -----------------------------------------------------------------------


def test_every_job_of_the_apps_own_on_the_lane_is_above_a_call(monkeypatch, tmp_path):
    sent = []

    def taken(method, path, body=None, content_type=None, timeout=30, lane=""):
        whole = body.read_all()
        request = whole.split(b"application/json\r\n\r\n", 1)[1].split(b"\r\n--", 1)[0]
        sent.append((lane, json.loads(request)["priority"]))
        return 202, {"id": "j", "position": 0, "audio_minutes_ahead": 0.0}

    monkeypatch.setattr(whisperx, "_request", taken)
    audio = tmp_path / "side.wav"
    audio.write_bytes(b"RIFF")
    lowest = endpoints.PRIORITY
    whisperx.submit(audio, {"priority": 0}, whisperx.FAST)
    whisperx.submit(audio, {}, whisperx.FAST)
    whisperx.submit(audio, {"priority": 90}, whisperx.FAST)
    whisperx.submit(audio, {"priority": lowest}, whisperx.FAST, own=False)
    whisperx.submit(audio, {"priority": 0}, "")
    assert sent == [
        (whisperx.FAST, whisperx.OWN_LEAST_ON_THE_LANE),
        (whisperx.FAST, whisperx.OWN_LEAST_ON_THE_LANE),
        (whisperx.FAST, 90),
        (whisperx.FAST, 0),
        # The batch service's line is not the Endpoint's: uploads keep 0.
        ("", 0),
    ]
    assert whisperx.OWN_LEAST_ON_THE_LANE > endpoints.PRIORITY


def test_a_live_recording_asks_far_more_than_a_call(db):
    from core.jobs import Job, Run
    from core.recordings import Batch, MediaState, Recording, Side

    person = User.objects.create_local_admin("lane", PASSWORD)
    batch = Batch.objects.create(user=person, is_live=True)
    recording = Recording.objects.create(
        batch=batch,
        user=person,
        title="one",
        original_filename="one.webm",
        media_state=MediaState.READY,
        duration_seconds=60.0,
        live={"started": "2026-09-07T10:00:00Z"},
    )
    side = Side.objects.create(recording=recording, number=1, kind=Side.WHOLE)
    job = Job.objects.create(recording=recording, batch=batch)
    run = Run.objects.create(job=job, side=side)
    assert queue.request_for(run)["priority"] > endpoints.PRIORITY


# Keys replaced, Services removed -----------------------------------------------------


def test_replacing_a_key_keeps_the_old_one_working_until_it_is_ended(on, admin, client):
    service, old = a_service(admin)
    signed_in(client, admin)
    answer = client.post(
        reverse("panel-endpoint-service", args=[service.pk]), {"action": "replace-key"}
    )
    page = answer.content.decode()
    assert "The new key for GIDEON" in page and "the old key is still working" in page
    new = page.split('<code id="ep-key-words">', 1)[1].split("</code>", 1)[0]
    assert new != old and service.keys.count() == 2

    from django.test import Client

    caller = Client()
    assert call(caller, old).status_code == 200
    assert call(caller, new).status_code == 200
    details = client.get(
        reverse("panel-endpoint-service-details", args=[service.pk])
    ).content.decode()
    assert "The old key is still working" in details and "End the old key" in details
    assert new not in details
    # A Service has at most two keys.
    with pytest.raises(endpoints.Refused, match="End the old key first"):
        endpoints.replace_key(service, admin)

    client.post(
        reverse("panel-endpoint-service", args=[service.pk]), {"action": "end-old-key"}
    )
    assert service.keys.count() == 1
    assert refused(call(caller, old)) == "wrong_key"
    assert call(caller, new).status_code == 200
    events = list(Row.objects.order_by("-id").values_list("event", flat=True)[:2])
    assert events == ["Endpoint old key ended", "Endpoint key replaced"]


def test_removing_a_service_ends_its_key_and_keeps_its_name_on_its_calls(
    on, admin, client
):
    service, key = a_service(admin)
    assert call(client, key).status_code == 200
    endpoints.remove(service, admin)
    assert Service.objects.count() == 0 and ServiceKey.objects.count() == 0
    assert refused(call(client, key)) == "wrong_key"
    past = EndpointCall.objects.get(how="answered")
    assert past.service is None and past.service_name == "GIDEON"
    assert Row.objects.order_by("-id").first().event == "Endpoint service removed"


def test_a_service_can_be_given_less_than_the_office_never_more(on, admin, client):
    service, key = a_service(admin)
    endpoints.set_limits(
        service, per_minute="12", longest="2", largest="3", actor=admin
    )
    service.refresh_from_db()
    assert (service.per_minute, service.longest_minutes, service.largest_mb) == (
        12,
        2,
        3,
    )
    assert (
        endpoints.longest_minutes(service) == 2 and endpoints.largest_mb(service) == 3
    )
    row = Row.objects.order_by("-id").first()
    assert row.event == "Endpoint service limits changed"
    assert row.details["now"] == (
        "12 calls a minute, sound up to 2 minutes, files up to 3 MB"
    )
    with pytest.raises(endpoints.Refused, match="may be from 1 to 5 minutes"):
        endpoints.set_limits(
            service, per_minute="12", longest="6", largest="", actor=admin
        )
    with pytest.raises(endpoints.Refused, match="Calls a minute may be from 1 to 600"):
        endpoints.set_limits(
            service, per_minute="0", longest="", largest="", actor=admin
        )
    # The office's limit comes down below the Service's own: the lower stands.
    settings_store.set_to("endpoint_longest_minutes", 1)
    assert endpoints.longest_minutes(service) == 1
    on.seconds = 90
    assert refused(call(client, key)) == "too_long"
    # Empty is the office's limit again.
    endpoints.set_limits(service, per_minute="12", longest="", largest="", actor=admin)
    service.refresh_from_db()
    assert service.longest_minutes is None and service.largest_mb is None


def test_changing_where_a_service_calls_from_writes_what_it_was_and_is(on, admin):
    service, _key = a_service(admin)
    endpoints.change_places(service, "192.0.2.10", admin)
    row = Row.objects.order_by("-id").first()
    assert (row.event, row.details["was"], row.details["now"]) == (
        "Endpoint service place changed",
        "Any machine in the office",
        "192.0.2.10 only",
    )
    before = Row.objects.count()
    endpoints.change_places(service, " 192.0.2.10 ", admin)  # the same: no row
    assert Row.objects.count() == before
    with pytest.raises(endpoints.Refused):
        endpoints.change_places(service, "next door", admin)
    assert Service.objects.get(pk=service.pk).places == "192.0.2.10"


# The office's limits, and the settings ----------------------------------------------


def test_the_office_limits_are_set_at_once_each_with_its_row(on, admin, client):
    signed_in(client, admin)
    before = Row.objects.count()
    client.post(
        reverse("panel-endpoint-limits"),
        {
            "endpoint_longest_minutes": "10",
            "endpoint_largest_mb": "25",
            "endpoint_give_up_seconds": "45",
        },
    )
    assert endpoints.longest_minutes() == 10 and endpoints.give_up_seconds() == 45
    rows = list(Row.objects.order_by("id")[before:])
    assert [(row.event, row.object_label) for row in rows] == [
        ("Endpoint limit changed", "Longest sound file"),
        ("Endpoint limit changed", "Give up after"),
    ]
    assert (rows[0].details["was"], rows[0].details["now"]) == (
        "5 minutes",
        "10 minutes",
    )
    # One figure out of range, and nothing is changed.
    answer = client.post(
        reverse("panel-endpoint-limits"),
        {"endpoint_longest_minutes": "3", "endpoint_largest_mb": "51"},
        follow=True,
    )
    assert "Nothing was changed." in answer.content.decode()
    assert endpoints.longest_minutes() == 10 and endpoints.largest_mb() == 25
    assert Row.objects.count() == before + 2


def test_the_four_settings_are_the_endpoints_pages_own_and_in_the_catalogue():
    keys = [one.key for one in settings_store.page_settings(settings_store.ENDPOINTS)]
    assert keys == ["endpoint", *endpoints.OFFICE_LIMITS]
    assert settings_store.ENDPOINTS not in dict(settings_store.PAGES)
    shipped = {key: settings_store.definition(key) for key in keys}
    assert shipped["endpoint"].default is False
    for key, default, least, most in (
        ("endpoint_longest_minutes", 5, 1, 30),
        ("endpoint_largest_mb", 25, 1, 50),
        ("endpoint_give_up_seconds", 30, 5, 120),
    ):
        one = shipped[key]
        assert (one.default, one.least, one.most) == (default, least, most)
    catalogue = (ROOT / "docs" / "spec" / "ADMIN-SETTINGS-CATALOGUE.md").read_text(
        encoding="utf-8"
    )
    for one in shipped.values():
        assert f"| {one.name} |" in catalogue


# The record, and the tidying ---------------------------------------------------------


def test_a_line_is_kept_for_ninety_days(db):
    now = timezone.now()
    for days in (89, 91, 400):
        EndpointCall.objects.create(
            at=now - timedelta(days=days), service_name="GIDEON", how="answered"
        )
    assert endpoints.sweep_the_record() == 2
    assert EndpointCall.objects.count() == 1


def test_a_sound_or_a_job_left_behind_is_deleted_unread(on, settings):
    import os

    folder = endpoints.scratch()
    old, fresh = folder / "old.upload", folder / "fresh.wav"
    old.write_bytes(b"left by a killed process")
    fresh.write_bytes(b"a call in hand")
    long_ago = time.time() - 3600
    os.utime(old, (long_ago, long_ago))
    now = timezone.now()
    on.listed = [
        {
            "id": "old-call",
            "client_reference": "endpoint-1",
            "created": (now - timedelta(hours=1)).isoformat(),
        },
        {
            "id": "call-in-hand",
            "client_reference": "endpoint-2",
            "created": now.isoformat(),
        },
        {
            "id": "a-run",
            "client_reference": "5f3c",
            "created": (now - timedelta(hours=1)).isoformat(),
        },
    ]
    assert endpoints.tidy() == {"sounds": 1, "jobs": 1}
    assert not old.exists() and fresh.exists()
    assert on.deleted == [("old-call", whisperx.FAST)]


def test_the_hint_becomes_vocabulary_and_the_words_are_joined():
    assert endpoints.vocabulary_from("") == []
    assert endpoints.vocabulary_from("Alvarez,  Ruiz ,\r\nAlvarez\n\n") == [
        "Alvarez",
        "Ruiz",
    ]
    assert len(endpoints.vocabulary_from(",".join(str(n) for n in range(500)))) == 200
    assert endpoints.words_of({}) == ""
    assert endpoints.words_of({"segments": [{"text": " a "}, {"text": ""}, {}]}) == "a"


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="needs ffmpeg")
def test_the_sound_is_decoded_and_measured_before_anything_is_sent(
    db, tmp_path, monkeypatch
):
    from core import uploads

    # The test's own disk is not the server's: it is never "full" here.
    monkeypatch.setattr(uploads, "free_disk_bytes", lambda: 10**15)
    source, target = tmp_path / "in.wav", tmp_path / "out.wav"
    write_wav(source, np.zeros(44100 * 3, dtype=np.int16), rate=44100)
    assert endpoints.decode(source, target, 60) == pytest.approx(3.0, abs=0.05)
    assert target.exists()
    # Over the longest allowed: refused, and decoded no further than a second past.
    with pytest.raises(endpoints.TooLong):
        endpoints.decode(source, tmp_path / "long.wav", 1)
    words = tmp_path / "words.txt"
    words.write_text("not sound at all")
    with pytest.raises(endpoints.NotSound):
        endpoints.decode(words, tmp_path / "none.wav", 60)


# The Endpoints page -----------------------------------------------------------------


def test_the_page_is_for_admins_alone_and_opening_it_writes_no_row(
    on, admin, person, client
):
    answer = signed_in(client, person).get(reverse("panel-endpoints"))
    assert answer.status_code == 302 and answer["Location"] == reverse("home")
    for name, args in (
        ("panel-endpoint-switch", []),
        ("panel-endpoint-limits", []),
        ("panel-endpoint-add", []),
    ):
        assert client.post(reverse(name, args=args), {"on": "0"}).status_code == 302
    assert endpoints.on() and Service.objects.count() == 0

    service, _key = a_service(admin)
    before = Row.objects.count()
    signed_in(client, admin)
    for address in (
        reverse("panel-endpoints"),
        reverse("panel-endpoints") + f"?service={service.pk}",
        reverse("panel-endpoints") + "?calls=1",
        reverse("panel-endpoints") + "?calls=refused",
        reverse("panel-endpoints") + "?add=1",
        reverse("panel-endpoint-service-details", args=[service.pk]),
    ):
        assert client.get(address).status_code == 200
    assert Row.objects.count() == before


def test_the_page_says_the_drawings_words(on, admin, client):
    service, key = a_service(admin, places="192.0.2.10")
    call(client, key)
    on.seconds = 400
    call(client, key)
    call(client, "gte_a-wrong-key", machine="192.0.2.44")
    signed_in(client, admin)
    page = client.get(reverse("panel-endpoints")).content.decode()
    for words in (
        '<h1 class="grow m0">Endpoints</h1>',
        "Nothing a service sends is kept: not the sound, and not the words.",
        'Transcription <span class="pill ok">On</span>',
        "http://testserver/v1/audio/transcriptions",
        "Whisper large-v3-turbo and large-v3, on the Fast lane",
        '<span class="pill small ok">Ready</span>',
        "Gideon Transcribe's own work always goes first. A service's call waits "
        "last in line, behind everything of yours.",
        "A call over a limit is refused with the reason.",
        "calls today",
        "1 answered",
        "calls in the last 30 days",
        "typical answer",
        "refused in the last 30 days",
        "1 over the longest sound file",
        "call with no key or a wrong key",
        ", from 192.0.2.44",
        "1 service. Press one to see its details and to act on it. Every action "
        "applies at once.",
        "<b>GIDEON</b>",
        "Dictation in its chat box",
        "Every call is the record of calls, a line each, kept for 90 days.",
        "Press a service in the list to see its details here.",
        "Add and show its key",
    ):
        assert words in page, words
    assert key not in page
    assert f'{reverse("panel-audit")}?event=Endpoint"' in page
    assert f'{reverse("panel-usage")}#usage-endpoints"' in page

    details = client.get(
        reverse("panel-endpoint-service-details", args=[service.pk])
    ).content.decode()
    for words in (
        f'data-service-details="{service.pk}"',
        "by asker",
        "192.0.2.10 only",
        "A call with this key from anywhere else is refused.",
        "<dd>1 call</dd>",
        "1 over 5 minutes",
        "0:19",
        '<span class="pill small warn">Refused</span> over 5 minutes',
        "A line for each call is kept for 90 days",
        "Its calls are refused at once until you press Resume. The key is kept.",
        "Makes a new key and shows it once.",
        "Its key stops working at once. Its calls stay in the figures and in the "
        "record of calls.",
        "Every change made here is written in the Audit log, with who made it.",
    ):
        assert words in details, words


def test_every_call_is_the_record_with_refused_only(on, admin, client):
    _service, key = a_service(admin)
    call(client, key, model="large-v3")
    on.seconds = 400
    call(client, key)
    for _ in range(2):
        call(client, "gte_a-wrong-key", machine="192.0.2.44")
    signed_in(client, admin)
    every = client.get(reverse("panel-endpoints"), {"calls": "1"}).content.decode()
    assert '<h2 class="grow m0">Every call</h2>' in every
    assert "The last 90 days, newest first." in every
    table = every.split('id="ep-calls"', 1)[1].split("</table>", 1)[0]
    assert table.count("<tr>") == 4  # the head, and three lines
    assert "Answered" in table and "large-v3" in table
    assert '<span class="muted">No service</span>' in table
    assert "a wrong key" in table and "2 calls in that minute" in table
    only = client.get(reverse("panel-endpoints"), {"calls": "refused"}).content.decode()
    table = only.split('id="ep-calls"', 1)[1].split("</table>", 1)[0]
    assert table.count("<tr>") == 3 and "Answered" not in table


def test_the_presses_on_the_page_do_what_they_say(on, admin, client):
    service, _key = a_service(admin)
    signed_in(client, admin)
    where = reverse("panel-endpoint-service", args=[service.pk])
    client.post(where, {"action": "pause"})
    assert Service.objects.get(pk=service.pk).paused
    page = client.get(reverse("panel-endpoints"), {"service": service.pk}).content
    assert b'<span class="pill warn">Paused</span>' in page
    assert b"Its calls are answered again from the next one." in page
    client.post(where, {"action": "resume"})
    client.post(where, {"action": "places", "places": "192.0.2.10"})
    client.post(
        where, {"action": "limits", "per_minute": "6", "longest": "", "largest": ""}
    )
    service.refresh_from_db()
    assert (service.paused, service.places, service.per_minute) == (
        False,
        "192.0.2.10",
        6,
    )
    answer = client.post(where, {"action": "places", "places": "nowhere"}, follow=True)
    assert "is not an address or a range of addresses" in answer.content.decode()
    client.post(reverse("panel-endpoint-switch"), {"on": "0"})
    assert endpoints.on() is False
    page = client.get(reverse("panel-endpoints")).content.decode()
    assert "<b>Off.</b> Every call is refused" in page
    answer = client.post(where, {"action": "remove"}, follow=True)
    assert "GIDEON is removed. Its key no longer works." in answer.content.decode()
    assert Service.objects.count() == 0
    assert client.get(reverse("panel-endpoints")).status_code == 200
    assert client.post(where, {"action": "pause"}).status_code == 404


def test_endpoints_is_in_the_panels_menu_after_users():
    overview = dict(panel.RAIL)["Overview"]
    names = [name for name, _key in overview]
    assert names[names.index("Users") + 1] == "Endpoints"
    assert ("Endpoints", "panel-endpoints") in overview


# Usage, and the report --------------------------------------------------------------


def calls_in(
    month, name, answered=0, refused=0, how="too_many", model="large-v3-turbo"
):
    start, _end = usage.span(month)
    at = start + timedelta(days=2)
    for n in range(answered):
        EndpointCall.objects.create(
            at=at,
            service_name=name,
            how="answered",
            model=model,
            sound_seconds=60.0,
            took_seconds=0.5 + (n % 3) * 0.3,
        )
    for _ in range(refused):
        EndpointCall.objects.create(at=at, service_name=name, how=how)


def last_month():
    return usage.before(usage.this_month())


def test_the_nightly_count_keeps_each_services_numbers_by_name(on, admin):
    month = last_month()
    calls_in(month, "GIDEON", answered=5, refused=2)
    calls_in(month, "GIDEON", refused=1, how="busy")
    calls_in(month, "Intake kiosk", answered=3, model="large-v3")
    EndpointCall.objects.create(
        at=usage.span(month)[0] + timedelta(days=3),
        how="wrong_key",
        machine="192.0.2.44",
        number=4,
    )
    usage.tally()
    counts = UsageMonth.objects.get(month=month).counts
    assert counts["ep_calls"] == {"GIDEON": 8, "Intake kiosk": 3, "": 4}
    assert counts["ep_answered"] == {"GIDEON": 5, "Intake kiosk": 3}
    assert counts["ep_refused"] == {"GIDEON": 3, "": 4}
    assert counts["ep_why"] == {
        "GIDEON\ntoo_many": 2,
        "GIDEON\nbusy": 1,
        "\nwrong_key": 4,
    }
    assert counts["ep_seconds"] == {"GIDEON": 300, "Intake kiosk": 180}
    assert counts["ep_models"] == {
        "GIDEON\nlarge-v3-turbo": 5,
        "Intake kiosk\nlarge-v3": 3,
    }
    assert counts["ep_typicals"] == {"GIDEON": 0.8, "Intake kiosk": 0.8}
    assert (counts["ep_timed"], counts["ep_typical"]) == (8, 0.8)

    # The record's 90 days change no past month: a count never goes down.
    EndpointCall.objects.all().delete()
    usage.tally()
    again = UsageMonth.objects.get(month=month).counts
    assert again["ep_calls"] == counts["ep_calls"]
    assert again["ep_typicals"] == counts["ep_typicals"]
    assert again["ep_typical"] == 0.8


def test_the_usage_page_names_each_service_once_the_endpoint_has_been_on(
    lane, admin, client
):
    month = last_month()
    calls_in(month, "GIDEON", answered=40, refused=2)
    calls_in(month, "Intake kiosk", answered=3)
    usage.tally()
    signed_in(client, admin)
    # Never turned on: the page has no part for it.
    page = client.get(reverse("panel-usage")).content.decode()
    assert 'id="usage-endpoints"' not in page and "Endpoints:" not in page
    assert usage.page()["endpoints"] is None

    endpoints.turn(True, admin)
    shown = usage.page()
    ep = shown["endpoints"]
    assert (ep["calls"], ep["how_many"], ep["refused"]) == (45, 2, "2")
    assert [one["words"] for one in ep["bars"]] == ["GIDEON", "Intake kiosk"]
    assert ep["reason"] == "over a service's calls a minute"
    assert ep["typical"] == "0.8 s" and len(ep["months"]) == 12
    assert [one["figure"] for one in ep["months"]][-2:] == ["45", ""]
    line = [one for one in shown["copy"].splitlines() if one.startswith("Endpoints:")]
    assert line == [
        "Endpoints: 45 calls from 2 services (43 min of sound): GIDEON 42, "
        "Intake kiosk 3; typical answer 0.8 s; 4.4% refused"
    ]
    page = client.get(reverse("panel-usage")).content.decode()
    part = page.split('id="usage-endpoints"', 1)[1].split("usage-plain", 1)[0]
    for words in (
        "Calls from services, month by month",
        "The endpoint was first turned on on",
        "A call is one sound",
        "other programs in the office, by service",
        "45 calls from 2 services, 43 min of sound in all.",
        "Typical time for an answer: 0.8 s.",
        "Refused: 2 (4.4% of every call), most often over a service's calls a minute.",
        "A service is a program, not a person, so it is named here.",
    ):
        assert words in html.unescape(" ".join(part.split())), words
    # Sound is said in minutes until there is an hour of it.
    assert [usage.sound_sent(n) for n in (0, 20, 90, 3599, 3600, 90000)] == [
        "0 min",
        "under 1 min",
        "2 min",
        "1.0 h",
        "1.0 h",
        "25 h",
    ]
    # A month with no call says so.
    assert usage.page(usage.MONTH)["endpoints"]["copy"] == (
        "Endpoints: no calls from a service in this period"
    )


def test_the_usage_report_has_the_endpoints_part(on, admin):
    month = last_month()
    calls_in(month, "GIDEON", answered=40, refused=2)
    calls_in(month, "Intake kiosk", answered=3, model="large-v3")
    usage.tally()
    shown = usage.page(usage.A_MONTH, f"{month:%Y-%m}")
    document = Document(BytesIO(usage_report.word(shown, "asker")))
    words = "\n".join(paragraph.text for paragraph in document.paragraphs)
    cells = [
        cell.text
        for table in document.tables
        for row in table.rows
        for cell in row.cells
    ]
    assert "Endpoints" in words
    assert "45 calls from 2 services, 43 min of sound in all." in words
    assert (
        "GIDEON: 40 answered, 2 refused (most often over its calls a minute); "
        "40 min of sound; typical answer 0.8 s; 40 by large-v3-turbo." in words
    )
    assert "Intake kiosk: 3 answered, 0 refused; 3 min of sound" in words
    assert "The endpoint was first turned on on" in words
    assert "SERVICE" in cells and "GIDEON" in cells and "42" in cells
    assert "CALLS" in cells

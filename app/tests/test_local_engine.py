"""v1.269.0 (ADR 0031): an office on its own runs the full model as its Local
engine, one engine at a time.

The rules checked here: the Panel says which engine the office uses, what
its own model holds of which card, and the server command that changes it,
and runs nothing; the Engine address and Model name are greyed while the
office's own engine is on; the office's own model left running beside
another engine is said in amber; the app sends work in two lines, somebody
waiting ahead of background work, and background work is limited by a Panel
setting and held back while the office's own engine's working room is
nearly full; and the app's figures are the script's.
"""

from __future__ import annotations

import threading
import time

import pytest
from core import engine, local_engine, pieces, settings_store, tasks
from core.models import User
from django.urls import reverse
from tests.helpers import signed_in

COUNTERS = """# HELP vllm:num_requests_running Number of requests running.
# TYPE vllm:num_requests_running gauge
vllm:num_requests_running{engine="0",model_name="local-engine"} 2.0
vllm:num_requests_waiting{engine="0",model_name="local-engine"} 0.0
vllm:kv_cache_usage_perc{engine="0",model_name="local-engine"} 0.14
vllm:num_requests_waiting_by_reason{reason="capacity"} 7.0
"""


@pytest.fixture
def admin(db):
    who = User.objects.create_local_admin("it", "a-long-enough-password")
    who.is_local = True
    who.admin_flag = True
    who.save()
    return who


@pytest.fixture(autouse=True)
def _nothing_kept():
    local_engine.forget()
    yield
    local_engine.forget()


def own_model(monkeypatch, *, card="1", gb="72", share="0.64", alone="no"):
    monkeypatch.setenv("COMPOSE_PROFILES", "transcription,llm")
    monkeypatch.setenv("LLM_LOCAL_MODEL", "Qwen/Qwen3.8-27B-FP8")
    monkeypatch.setenv("LLM_LOCAL_GPU_FRACTION", share)
    monkeypatch.setenv("LLM_LOCAL_CARD", card)
    monkeypatch.setenv("LLM_LOCAL_CARD_GB", gb)
    monkeypatch.setenv("LLM_LOCAL_CARD_ALONE", alone)


# Which engine ---------------------------------------------------------------------


def test_an_address_is_the_offices_own_engine_by_its_host():
    assert local_engine.is_local("http://vllm:8000/v1")
    assert local_engine.is_local("http://vllm/v1")
    assert not local_engine.is_local("http://vllm-other:8000/v1")
    assert not local_engine.is_local("http://office-engine:8000/v1")
    assert not local_engine.is_local("")
    assert not local_engine.is_local("http://[broken")


@pytest.mark.django_db
def test_the_four_kinds_of_office(monkeypatch):
    monkeypatch.setattr(engine, "token_is_set", lambda: True)
    monkeypatch.setenv("COMPOSE_PROFILES", "transcription")
    settings_store.set_to("engine_address", "http://office-engine:8000/v1")
    assert local_engine.kind() == local_engine.SHARED
    # Its own model, and the app pointed at it.
    own_model(monkeypatch)
    settings_store.set_to("engine_address", "http://vllm:8000/v1")
    assert local_engine.kind() == local_engine.OWN and local_engine.in_use()
    # Its own model running, and the app pointed somewhere else.
    settings_store.set_to("engine_address", "http://office-engine:8000/v1")
    assert local_engine.kind() == local_engine.LEFT_RUNNING
    assert not local_engine.in_use()
    # Nothing running here and nothing named.
    monkeypatch.setenv("COMPOSE_PROFILES", "transcription")
    settings_store.set_to("engine_address", "")
    assert local_engine.kind() == local_engine.NONE
    # The Panel still pointed at the office's own engine after it was
    # stopped by hand: there is no engine.
    settings_store.set_to("engine_address", "http://vllm:8000/v1")
    assert local_engine.kind() == local_engine.NONE


@pytest.mark.django_db
def test_the_offices_own_model_is_told_with_its_card_and_what_it_holds(monkeypatch):
    own_model(monkeypatch)
    settings_store.set_to("engine_address", "http://vllm:8000/v1")
    told = local_engine.story(fetch=lambda url: COUNTERS)
    assert told["kind"] == "own" and told["tone"] == "plain"
    assert told["lines"][0] == (
        "This office runs its own model on this server (the Local engine, "
        "Qwen3.8-27B, on card 1)."
    )
    assert told["lines"][1] == (
        "It holds 48 GB of the 72 GB card for as long as it runs, whether or "
        "not anyone is asking."
    )
    assert told["lines"][2] == (
        "Right now: 2 answers being written, none waiting. Working room in use: 14%."
    )
    assert told["command"] == "./transcribe engine"
    assert "stops this model, which frees the card" in told["after"]
    assert told["short"]["name"] == "Local engine"
    # 0.64 of 72 GB is 46 GB inside the share, and 46 less the model's 31 is
    # 15 GB of room: ten hours of talk by the room, eight by the engine's
    # own limit on requests at once.
    assert told["short"]["room"] == (
        "Room for about 8 one-hour recordings being read at once, or one of six hours."
    )


@pytest.mark.django_db
def test_an_engine_that_does_not_say_leaves_the_line_out(monkeypatch):
    own_model(monkeypatch)
    settings_store.set_to("engine_address", "http://vllm:8000/v1")

    def down(url):
        raise OSError("connection refused")

    told = local_engine.story(fetch=down)
    assert len(told["lines"]) == 2
    assert not any("Right now" in one for one in told["lines"])


@pytest.mark.django_db
def test_a_model_left_running_beside_another_engine_is_amber(monkeypatch):
    own_model(monkeypatch)
    settings_store.set_to("engine_address", "http://office-engine:8000/v1")
    told = local_engine.story()
    assert told["kind"] == "left_running" and told["tone"] == "amber"
    assert told["lines"] == [
        "The office's own model is still running, and nothing uses it.",
        "The assistant is pointed at another engine "
        "(http://office-engine:8000/v1), but the Local engine still holds "
        "48 GB of card 1.",
    ]
    assert told["command"] == "./transcribe engine local off"
    assert "only the unused model stops" in told["after"]


@pytest.mark.django_db
def test_a_shared_engine_and_no_engine_say_how_to_change(monkeypatch):
    monkeypatch.setattr(engine, "token_is_set", lambda: True)
    monkeypatch.setenv("COMPOSE_PROFILES", "transcription")
    settings_store.set_to("engine_address", "http://office-engine:8000/v1")
    shared = local_engine.story()
    assert "a Shared engine, at http://office-engine:8000/v1" in shared["lines"][0]
    assert shared["lines"][1] == (
        "No model is loaded on this server's card for the assistant."
    )
    assert shared["command"] == "./transcribe engine local on"
    settings_store.set_to("engine_address", "")
    none = local_engine.story()
    assert none["kind"] == "none" and none["command"] == "./transcribe add engine"


def test_an_install_from_before_the_card_was_written_down_still_reads(monkeypatch):
    """The model and the profile alone: no card, no size, no share."""
    monkeypatch.setenv("COMPOSE_PROFILES", "llm")
    for name in ("LLM_LOCAL_CARD", "LLM_LOCAL_CARD_GB", "LLM_LOCAL_GPU_FRACTION"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("LLM_LOCAL_MODEL", "Qwen/Qwen3.5-4B")
    told = local_engine.facts()
    assert told["model"] == "Qwen3.5-4B" and told["card"] is None
    assert told["holds_gb"] is None and told["room_gb"] is None
    # A model the figures are not for is told without a working room.
    monkeypatch.setenv("LLM_LOCAL_GPU_FRACTION", "0.21")
    monkeypatch.setenv("LLM_LOCAL_CARD_GB", "96")
    told = local_engine.facts()
    assert told["holds_gb"] == 20 and told["room_gb"] is None


# The engine's own counters -----------------------------------------------------


def test_the_counters_are_read_by_name_and_nothing_near_a_name():
    told = local_engine.read_counters(COUNTERS)
    assert told == {"running": 2, "waiting": 0, "room_used": 0.14}
    # A page without one of the three says nothing rather than half.
    assert local_engine.read_counters("vllm:num_requests_running 1.0\n") is None
    assert local_engine.read_counters("") is None


@pytest.mark.django_db
def test_the_counters_are_asked_for_once_in_a_while_and_only_of_our_own(monkeypatch):
    asked = []

    def fetch(url):
        asked.append(url)
        return COUNTERS

    monkeypatch.setattr(engine, "token_is_set", lambda: True)
    # A Shared engine is never asked: its counters are its owner's.
    monkeypatch.setenv("COMPOSE_PROFILES", "transcription")
    settings_store.set_to("engine_address", "http://office-engine:8000/v1")
    assert local_engine.load(fetch) is None and asked == []
    own_model(monkeypatch)
    settings_store.set_to("engine_address", "http://vllm:8000/v1")
    assert local_engine.load(fetch)["running"] == 2
    assert local_engine.load(fetch)["running"] == 2
    assert asked == ["http://vllm:8000/metrics"]


# The Panel ------------------------------------------------------------------------


@pytest.mark.django_db
def test_the_address_and_the_model_name_are_greyed_while_our_own_engine_is_on(
    admin, client, monkeypatch
):
    signed_in(client, admin)
    url = reverse("panel-settings", args=[settings_store.ASSISTANT])
    address = settings_store.definition("engine_address")
    name = settings_store.definition("engine_model")
    monkeypatch.setenv("COMPOSE_PROFILES", "transcription")
    assert settings_store.greyed_because(address) == ""
    assert 'id="row-engine_address"' in client.get(url).content.decode()
    own_model(monkeypatch)
    for known in (address, name):
        said = settings_store.greyed_because(known)
        assert said.startswith("Greyed while the Local engine is on.")
        assert "./transcribe engine on the server" in said
    page = client.get(url).content.decode()
    assert 'class="arow greyed" id="row-engine_address"' in page
    assert 'class="arow greyed" id="row-engine_model"' in page
    # A greyed row is never read back as a change.
    client.post(
        reverse("panel-edit", args=[settings_store.ASSISTANT]),
        {"engine_address": "http://elsewhere:8000/v1", "engine_model": "other"},
    )
    assert settings_store.get("engine_address") == "http://vllm:8000/v1"


@pytest.mark.django_db
def test_the_settings_page_and_the_status_page_say_which_engine(
    admin, client, monkeypatch
):
    signed_in(client, admin)
    own_model(monkeypatch)
    monkeypatch.setattr(local_engine, "_fetch", lambda url: COUNTERS)
    page = client.get(
        reverse("panel-settings", args=[settings_store.ASSISTANT])
    ).content.decode()
    assert 'id="row-engine"' in page and "Local engine" in page
    assert "this office&#x27;s own model on this server: Qwen3.8-27B, on card 1" in page
    assert "<code>./transcribe engine</code>" in page
    assert "this page cannot start or stop a model" in page
    assert 'id="row-background_at_once"' in page
    # Another settings page carries no engine row.
    other = client.get(
        reverse("panel-settings", args=[settings_store.LIMITS])
    ).content.decode()
    assert 'id="row-engine"' not in other
    status = client.get(reverse("panel-status")).content.decode()
    assert 'id="engine-story"' in status and 'id="engine-command"' in status
    told = client.get(reverse("panel-status-lines")).json()["engine"]
    assert told["kind"] == "own" and len(told["lines"]) == 3
    assert told["command"] == "./transcribe engine"


# Two lines of work ----------------------------------------------------------------


class _Answer:
    class _Choice:
        finish_reason = "stop"

        class message:
            content = "ready"

    class usage:
        prompt_tokens, completion_tokens = 3, 1

    choices = [_Choice()]
    model = "the-model"


def _stood_in(monkeypatch, sent: list, *, slow: float = 0.0, seen: dict | None = None):
    lock = threading.Lock()

    class Completions:
        def create(self, **request):
            if seen is not None:
                with lock:
                    seen["now"] = seen.get("now", 0) + 1
                    seen["most"] = max(seen.get("most", 0), seen["now"])
            if slow:
                time.sleep(slow)
            if seen is not None:
                with lock:
                    seen["now"] -= 1
            sent.append(request)
            return _Answer()

    class Client:
        class chat:
            completions = Completions()

    monkeypatch.setattr(engine, "client", lambda timeout: Client())
    monkeypatch.setattr(engine, "model_name", lambda: "the-model")


def _ask():
    return engine.complete(
        [{"role": "user", "content": "hi"}],
        max_completion_tokens=8,
        temperature=0,
        top_p=1,
        thinking=False,
        timeout=5,
    )


@pytest.mark.django_db
def test_somebody_waiting_goes_ahead_of_background_work_at_the_engine(monkeypatch):
    sent: list = []
    _stood_in(monkeypatch, sent)
    _ask()
    with engine.background_work():
        assert engine.is_background()
        _ask()
        # A piece of background work stays one whatever it calls inside.
        with engine.background_work(False):
            assert engine.is_background()
    assert not engine.is_background()
    _ask()
    assert [one["extra_body"]["priority"] for one in sent] == [1, 2, 1]
    # A client of a Shared engine sends 1 or higher, never nought (the box
    # ledger's shared-engine paragraph), and the lower number goes first.
    assert 0 < engine.WAITING < engine.BACKGROUND


@pytest.mark.django_db
def test_background_work_at_once_is_the_panels_number(monkeypatch):
    settings_store.set_to("background_at_once", 2)
    assert engine.background_at_once() == 2

    # The lanes below are threads, and in a test a thread has a database
    # connection of its own, which cannot see this test's uncommitted
    # setting (on GitHub's runner they read the default, 4, and the test
    # failed; v1.269.0). So the lanes are handed the number, which is what
    # the line above has just shown the setting to give.
    def at_the_engine_with(limit: int) -> tuple[int, int]:
        monkeypatch.setattr(engine, "background_at_once", lambda: limit)
        sent: list = []
        seen: dict = {}
        _stood_in(monkeypatch, sent, slow=0.3, seen=seen)

        def piece():
            with engine.background_work():
                _ask()

        lanes = [threading.Thread(target=piece) for _ in range(4)]
        for lane in lanes:
            lane.start()
        for lane in lanes:
            lane.join(timeout=30)
        return len(sent), seen["most"]

    # Four pieces are all sent, never more than the number at the same time.
    assert at_the_engine_with(2) == (4, 2)
    assert at_the_engine_with(1) == (4, 1)
    # And at 4, the assistant's four lanes, nothing is held back.
    assert at_the_engine_with(4) == (4, 4)
    # Every place is given back, a failed call's too.
    assert engine._at_the_engine == 0

    class Broken:
        class chat:
            class completions:
                @staticmethod
                def create(**request):
                    raise RuntimeError("the engine fell over")

    monkeypatch.setattr(engine, "client", lambda timeout: Broken())
    with engine.background_work(), pytest.raises(engine.Problem):
        _ask()
    assert engine._at_the_engine == 0


def test_the_number_starts_where_the_install_worked_it_out(monkeypatch):
    monkeypatch.delenv("BACKGROUND_AT_ONCE", raising=False)
    # Four, the assistant's four lanes: what every install had before.
    assert settings_store.background_at_once_default() == 4
    for given, wanted in (("2", 2), ("3", 3), ("", 4), ("9", 4), ("nonsense", 4)):
        monkeypatch.setenv("BACKGROUND_AT_ONCE", given)
        assert settings_store.background_at_once_default() == wanted
    known = settings_store.definition("background_at_once")
    assert (known.least, known.most) == (1, 4)
    assert known.page == settings_store.ASSISTANT


@pytest.mark.django_db
def test_a_piece_is_held_back_while_our_own_engines_room_is_nearly_full(monkeypatch):
    sent: list = []
    _stood_in(monkeypatch, sent)
    readings = [0.97, 0.91, 0.40]
    slept: list = []

    def load():
        return {"running": 4, "waiting": 0, "room_used": readings.pop(0)}

    monkeypatch.setattr(local_engine, "load", load)
    monkeypatch.setattr(engine.time, "sleep", lambda seconds: slept.append(seconds))
    with engine.background_work():
        _ask()
    # Two looks found it full, the third found room, and the piece went.
    assert slept == [engine.HOLD_LOOK_SECONDS, engine.HOLD_LOOK_SECONDS]
    assert len(sent) == 1
    # Somebody waiting is never held.
    monkeypatch.setattr(
        local_engine, "load", lambda: {"running": 4, "waiting": 9, "room_used": 1.0}
    )
    slept.clear()
    _ask()
    assert slept == [] and len(sent) == 2


@pytest.mark.django_db
def test_a_held_piece_is_sent_in_the_end_and_a_shared_engine_is_never_asked(
    monkeypatch,
):
    sent: list = []
    _stood_in(monkeypatch, sent)
    slept: list = []
    monkeypatch.setattr(engine.time, "sleep", lambda seconds: slept.append(seconds))
    monkeypatch.setattr(
        local_engine, "load", lambda: {"running": 4, "waiting": 0, "room_used": 0.99}
    )
    with engine.background_work():
        _ask()
    assert sum(slept) == engine.HOLD_LONGEST_SECONDS and len(sent) == 1
    # An engine that is not the office's own says nothing, and nothing waits.
    monkeypatch.setattr(local_engine, "load", lambda: None)
    slept.clear()
    with engine.background_work():
        _ask()
    assert slept == [] and len(sent) == 2


def test_the_tasks_say_which_line_they_are_in():
    """Background: the night's summaries, translation, comparisons, vision.
    A job somebody waits on takes the next lane ahead of what is queued."""
    for name in (
        "read_stamp_early",
        "compare_report",
        "compare_when_read",
        "compare_report_case",
        "translate_lines",
        "prepare_video",
        "describe_intervals",
    ):
        task = getattr(tasks, name)
        assert hasattr(task.func, "__wrapped__"), name
        assert task.priority == 0, name
    for name in (
        "answer_turn",
        "answer_case_turn",
        "answer_incident_turn",
        "test_the_engine",
        "check_the_engine",
    ):
        task = getattr(tasks, name)
        assert task.priority == tasks.AHEAD > 0, name
        assert not hasattr(task.func, "__wrapped__"), name


def test_a_background_task_runs_its_work_as_background(monkeypatch):
    from core import translation

    seen = []
    monkeypatch.setattr(
        translation, "run", lambda pk, attempt: seen.append(engine.is_background())
    )
    monkeypatch.setattr(
        tasks, "or_failed", lambda *a, **k: __import__("contextlib").nullcontext()
    )
    tasks.translate_lines.func(translation_id="x", attempt=1)
    assert seen == [True] and not engine.is_background()


@pytest.mark.django_db
def test_only_the_nights_summary_is_background(monkeypatch):
    from core import assistant, dictation

    seen = []
    monkeypatch.setattr(
        assistant,
        "write_summary",
        lambda pk, attempt: seen.append(engine.is_background()),
    )
    monkeypatch.setattr(dictation, "after_memo", lambda pk: None)
    monkeypatch.setattr(
        tasks, "or_failed", lambda *a, **k: __import__("contextlib").nullcontext()
    )

    class Rows:
        def __init__(self, found):
            self.found = found

        def filter(self, **kwargs):
            assert kwargs["overnight"] is True
            return self

        def exists(self):
            return self.found

    monkeypatch.setattr(assistant.Summary, "objects", Rows(True))
    tasks.write_summary.func(summary_id="x")
    monkeypatch.setattr(assistant.Summary, "objects", Rows(False))
    tasks.write_summary.func(summary_id="x")
    assert seen == [True, False]


# The figures -------------------------------------------------------------------


def test_the_engine_beside_transcription_is_given_what_is_left():
    """The script's rule, in the app: all that transcription and the
    diarizer do not need, less the fast lane's place when the card can keep
    one; nought when that is under what the model needs."""
    assert pieces.ENGINE_GB == 48 and pieces.MODEL_GB + pieces.ENGINE_OVERHEAD_GB == 33
    assert pieces.engine_gb_beside(48) == 0
    assert pieces.engine_gb_beside(71) == 0
    assert pieces.engine_gb_beside(72) == 48
    assert pieces.engine_gb_beside(79) == 55
    assert pieces.engine_gb_beside(80) == 48
    assert pieces.engine_gb_beside(96) == 64
    assert pieces.engine_gb_beside(72, fast_lane_on=True) == 0
    assert pieces.engine_gb_beside(96, fast_lane_on=True) == 64
    # The share leaves out what the engine holds beyond it (measured,
    # 1.3 GB), and the sum is the share's: what is held and the room.
    assert pieces.engine_share_beside(72) == 0.64
    assert pieces.engine_sum(72, 0.64) == (48, 15)
    assert pieces.engine_share_beside(96) == 0.65
    assert pieces.engine_sum(96, 0.65) == (64, 31)
    assert pieces.engine_sum(96, 0.92) == (90, 57)
    # What was measured on 2026-12-14: 0.49 of a 96 GB card held 48 GB of
    # it with a working room of 15.6 GB.
    assert pieces.engine_sum(96, 0.49) == (49, 16)
    assert pieces.engine_share_beside(71) == 0.0
    # An hour of talk takes about 1.5 GB of room, and the engine answers
    # eight requests at once at most, whatever the room.
    assert local_engine.room_in_words(15) == (
        "about 8 one-hour recordings being read at once, or one of six hours"
    )
    assert local_engine.room_in_words(6) == (
        "about 4 one-hour recordings being read at once; one of six hours would wait"
    )
    assert local_engine.room_in_words(31) == (
        "about 8 one-hour recordings being read at once, or 3 of six hours each"
    )

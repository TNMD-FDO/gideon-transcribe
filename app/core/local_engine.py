"""The office's own model, the Local engine, as the Panel tells it (ADR 0031).

An installation uses its Local engine or a Shared engine, never both, and
which one is chosen on the server: the Panel cannot start or stop a model,
because the app is never given the Docker socket (ADR 0009). What the Panel
can do is say plainly which engine the office is on, what that holds of which
card, and the one server command that changes it. This module is those words,
for the Status page and the AI assistant settings page.

What it reads: the environment Compose passes the app (the `llm` profile and
the lines the install wrote about the model and its card), the Engine address
setting, and, while the office's own engine is the one in use, that engine's
own counters: answers being written, answers waiting, and how full its
working room is. Nothing here reaches any engine but the office's own, on
the project's own network.
"""

from __future__ import annotations

import contextlib
import os
import time
from urllib.parse import urlsplit

from core import pieces

# The Local engine's name on the project network: an Engine address with this
# host is the office's own model.
HOST = "vllm"

# What the model holds of the engine's share of the card, and what the
# engine holds beyond that share, in GB; the rest of the share is the
# working room. The same numbers `./transcribe` sizes by, and a test keeps
# the two the same.
MODEL_GB = pieces.MODEL_GB
# The engine answers at most this many requests at once, whatever the room.
ENGINE_AT_ONCE = pieces.ENGINE_AT_ONCE
# The model those figures are for: another one named in .env (a developer's
# machine) is told without them.
SIZED_FOR = "Qwen/Qwen3.8-27B-FP8"

# An hour of talk being read takes about this much working room, and the
# longest the engine reads at once (a whole window, about six hours) about
# this much. Measured on 2026-12-14: 9.8% and 50.8% of a room of 15.6 GB for
# an hour and for 126,500 tokens (docs/research/local-engine-model.md).
HOUR_OF_TALK_GB = 1.5
LONGEST_READING_GB = 8.3

# The engine's counters, as vLLM names them.
RUNNING = "vllm:num_requests_running"
WAITING = "vllm:num_requests_waiting"
ROOM_USED = "vllm:kv_cache_usage_perc"
# The counters are asked for at most this often, by a page or by the worker.
LOOK_EVERY_SECONDS = 5
LOOK_TIMEOUT = 2

OWN = "own"
SHARED = "shared"
LEFT_RUNNING = "left_running"
NONE = "none"

TO_SHARED = "./transcribe engine"
TO_LOCAL = "./transcribe engine local on"
STOP = "./transcribe engine local off"


def is_on() -> bool:
    """Whether the office's own engine is part of what this server runs."""
    return "llm" in pieces.profiles()


def is_local(address: str) -> bool:
    """Whether an Engine address is the office's own engine."""
    try:
        return urlsplit(str(address or "").strip()).hostname == HOST
    except ValueError:
        return False


def in_use() -> bool:
    """The office's own engine is on and it is the one the app talks to."""
    from core import engine

    return is_on() and is_local(engine.address())


def _number(name: str, kind=int):
    try:
        value = kind(os.environ.get(name, "").strip())
    except ValueError:
        return None
    return value if value > 0 else None


def facts() -> dict:
    """What the install wrote about the model and its card. Any of them may
    be missing on an install from before v1.269.0; the words cope."""
    model = os.environ.get("LLM_LOCAL_MODEL", "").strip()
    share = _number("LLM_LOCAL_GPU_FRACTION", float)
    card_gb = _number("LLM_LOCAL_CARD_GB")
    # The share is what the engine keeps within. The full model holds a
    # little beyond it, and its working room is the share less the model
    # (the script's sum); what another model holds beyond its share is not
    # known and not guessed.
    holds = room = None
    if card_gb and share:
        holds = int(card_gb * share + 0.5)
        if model == SIZED_FOR:
            holds, room = pieces.engine_sum(card_gb, share)
            room = max(0, room)
    return {
        "model": short_name(model),
        "card": _number("LLM_LOCAL_CARD"),
        "card_gb": card_gb,
        "alone": os.environ.get("LLM_LOCAL_CARD_ALONE", "").strip() == "yes",
        "holds_gb": holds,
        "room_gb": room,
    }


def short_name(model: str) -> str:
    """A model as people say it: Qwen/Qwen3.8-27B-FP8 is Qwen3.8-27B."""
    name = model.rsplit("/", 1)[-1]
    for ending in ("-FP8", "-AWQ", "-GGUF"):
        if name.endswith(ending):
            name = name[: -len(ending)]
    return name


def room_in_words(room_gb: int) -> str:
    """A working room as what it holds, in the install's own words."""
    hours = min(ENGINE_AT_ONCE, int(room_gb * 10) // int(HOUR_OF_TALK_GB * 10))
    whole = int(room_gb / LONGEST_READING_GB)
    if whole == 1:
        return (
            f"about {hours} one-hour recordings being read at once, or one of six hours"
        )
    if whole > 1:
        return (
            f"about {hours} one-hour recordings being read at once, "
            f"or {whole} of six hours each"
        )
    return (
        f"about {hours} one-hour recordings being read at once; one of six "
        "hours would wait"
    )


# The engine's own counters -------------------------------------------------------

_looked: dict = {}


def _fetch(url: str) -> str:
    """The engine's counters page. The engine's token guards its /v1 paths
    only, so this needs none, and it is asked on the project's own network."""
    import httpx2

    answer = httpx2.get(url, timeout=LOOK_TIMEOUT)
    answer.raise_for_status()
    return answer.text


def read_counters(text: str) -> dict | None:
    """The three figures out of the engine's counters page, or None when any
    is missing. Each line is a name, perhaps labels in braces, and a value."""
    found: dict = {}
    for line in text.splitlines():
        for name in (RUNNING, WAITING, ROOM_USED):
            if line.startswith(name) and line[len(name) : len(name) + 1] in ("{", " "):
                with contextlib.suppress(ValueError):
                    found[name] = float(line.rsplit(" ", 1)[-1])
    if len(found) < 3:
        return None
    return {
        "running": int(found[RUNNING]),
        "waiting": int(found[WAITING]),
        # vLLM's figure is a fraction, 1 for full, whatever its name says.
        "room_used": max(0.0, min(1.0, found[ROOM_USED])),
    }


def load(fetch=None) -> dict | None:
    """What the office's own engine is doing right now, or None when it is
    not the engine in use or does not say. Asked at most once every
    LOOK_EVERY_SECONDS in a process, and never raises."""
    if not in_use():
        return None
    from core import engine

    fetch = fetch or _fetch
    now = time.monotonic()
    held = _looked.get("load")
    if held is not None and held[2] is fetch and now - held[0] < LOOK_EVERY_SECONDS:
        return held[1]
    parts = urlsplit(engine.address())
    try:
        answer = read_counters(fetch(f"{parts.scheme}://{parts.netloc}/metrics"))
    except Exception:  # noqa: BLE001 - an engine that does not say is not an error
        answer = None
    _looked["load"] = (now, answer, fetch)
    return answer


def forget() -> None:
    """The kept reading dropped, so the next look asks the engine."""
    _looked.clear()


# The words ---------------------------------------------------------------------


def kind() -> str:
    """Which of the four this office is: its own model in use, a Shared
    engine, a Shared engine with its own model left running, or no engine."""
    from core import engine

    address = engine.address()
    if is_on():
        if address and not is_local(address):
            return LEFT_RUNNING
        return OWN
    if engine.configured() and address and not is_local(address):
        return SHARED
    return NONE


def _on_the_card(told: dict) -> str:
    if told["card"] is None:
        return ""
    return f", on card {told['card']}"


def _holds(told: dict) -> str:
    """What the model holds, as far as the install wrote it down."""
    if told["holds_gb"] is None:
        return "its share of the card"
    if told["card_gb"]:
        return f"{told['holds_gb']} GB of the {told['card_gb']} GB card"
    return f"{told['holds_gb']} GB of its card"


def story(fetch=None) -> dict:
    """Which engine this office uses, in lines a page prints as they are.

    `lines` are sentences; `command` is the one thing to run on the server
    and `after` what it does; `tone` is "amber" for the one state somebody
    should act on. `short` is the settings page's row: a name and a line.
    """
    from core import engine

    told = facts()
    which = kind()
    if which == OWN:
        model = told["model"] or "the model .env names"
        lines = [
            "This office runs its own model on this server (the Local engine, "
            f"{model}{_on_the_card(told)}).",
            f"It holds {_holds(told)} for as long as it runs, whether or not "
            "anyone is asking.",
        ]
        now = load(fetch)
        if now is not None:
            waiting = (
                "none waiting" if not now["waiting"] else f"{now['waiting']} waiting"
            )
            lines.append(
                f"Right now: {now['running']} "
                f"answer{'' if now['running'] == 1 else 's'} being written, "
                f"{waiting}. Working room in use: {round(now['room_used'] * 100)}%."
            )
        room = (
            f"Room for {room_in_words(told['room_gb'])}."
            if told["room_gb"] is not None
            else ""
        )
        return {
            "kind": which,
            "tone": "plain",
            "lines": lines,
            "lead": "To use another engine instead, run on the server:",
            "command": TO_SHARED,
            "after": (
                "It points the app at the other engine and stops this model, "
                "which frees the card."
            ),
            "short": {
                "name": "Local engine",
                "says": (
                    "this office's own model on this server: "
                    f"{model}{_on_the_card(told)}"
                ),
                "room": room,
            },
        }
    if which == LEFT_RUNNING:
        where = f"card {told['card']}" if told["card"] is not None else "its card"
        holds = (
            f"{told['holds_gb']} GB of {where}"
            if told["holds_gb"] is not None
            else f"its share of {where}"
        )
        return {
            "kind": which,
            "tone": "amber",
            "lines": [
                "The office's own model is still running, and nothing uses it.",
                f"The assistant is pointed at another engine ({engine.address()}), "
                f"but the Local engine still holds {holds}.",
            ],
            "lead": "To stop it and free the card, run on the server:",
            "command": STOP,
            "after": (
                "The assistant keeps the engine it has; only the unused model stops."
            ),
            "short": {
                "name": "Shared engine",
                "says": (
                    "and the office's own model is still running, unused, "
                    f"holding {holds}"
                ),
                "room": "",
            },
        }
    if which == SHARED:
        return {
            "kind": which,
            "tone": "plain",
            "lines": [
                "This office uses an engine it runs elsewhere (a Shared engine, "
                f"at {engine.address()}).",
                "No model is loaded on this server's card for the assistant.",
            ],
            "lead": (
                "To run the office's own model on this server instead, run on "
                "the server:"
            ),
            "command": TO_LOCAL,
            "after": "",
            "short": {
                "name": "Shared engine",
                "says": (
                    "an engine the office runs elsewhere; no model is loaded on "
                    "this server for the assistant"
                ),
                "room": "",
            },
        }
    return {
        "kind": which,
        "tone": "plain",
        "lines": [
            "This office has no engine. Summaries, chat and translation to "
            "English wait until there is one.",
        ],
        "lead": "To add one, run on the server:",
        "command": "./transcribe add engine",
        "after": (
            "It asks whether this server runs the model itself or the office "
            "already runs an engine."
        ),
        "short": {
            "name": "No engine",
            "says": "the AI assistant has nothing to talk to",
            "room": "",
        },
    }

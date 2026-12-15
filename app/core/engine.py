"""The engine the AI assistant talks to: one client, one check, one status row.

The app talks to one engine at a time through the engine's OpenAI-compatible
API, chat completions only, with the `openai` client. Which engine is a panel
matter, the Engine address and Model name settings; the bearer token is a
secret file and is never in the panel or the database.

Only `llm-worker` is on the engine's network, so everything here that reaches
the engine runs there: the once a minute check that decides whether the
viewer offers the assistant at all, the panel's Test connection, and every
call. The web container reads the status row those leave behind.

Nothing here logs a prompt or an answer. Failures are reported as one of six
reason classes, never as text.
"""

from __future__ import annotations

import contextlib
import contextvars
import functools
import logging
import os
import threading
import time
from pathlib import Path

from django.db import models
from django.utils import timezone

from core import settings_store

log = logging.getLogger("transcribe.engine")

# Where Compose mounts the token inside a container that declares the secret.
# The .env key of the same name names the file on the server, and the panel
# shows that name; this is the one the code reads.
TOKEN_PATH = Path("/run/secrets/llm_api_token")

# The seven reason classes the AI assistant chapter adds to the catalogue.
UNREACHABLE = "llm_unreachable"
TIMEOUT = "llm_timeout"
REFUSED = "llm_refused"
TOO_LONG = "llm_too_long"
BAD_OUTPUT = "llm_bad_output"
ERROR = "llm_error"
# A Moment asked of an engine that takes text only (Phase 4).
NO_VISION = "llm_no_vision"
# The Case Chat's own: a question over more talk than the ceiling allows.
CASE_TOO_LARGE = "llm_case_too_large"

# The app's own code failed around the call (v1.131.0): not the engine's
# fault, and said so, with Try again.
INTERNAL = "internal"
# The minute check has not run for this long: the worker that runs it is
# gone (v1.132.0).
STALE_CHECK_SECONDS = 180

WHAT_TO_SAY = {
    INTERNAL: (
        "Something went wrong in the app. Try again, and if it happens again, tell IT."
    ),
    UNREACHABLE: "The assistant is not available right now.",
    TIMEOUT: "The assistant took too long. Try again.",
    REFUSED: "The engine refused the connection. Tell whoever looks after the server.",
    TOO_LONG: "This transcript is too long for the AI assistant.",
    BAD_OUTPUT: "The assistant's answer did not come through. Try again.",
    ERROR: "The assistant hit a problem. Try again.",
    NO_VISION: "This engine cannot look at video.",
    CASE_TOO_LARGE: "This case is too large for one question.",
}

# Every request carries a priority, as the box ledger's shared-engine paragraph
# asks of a client (GIDEON's line 17, "1 or higher"): the lower number goes
# first, and the app's calls never ask to go ahead of the engine's owner.
# Two lines of work from v1.269.0 (ADR 0031): somebody waiting at a page
# carries 1, as every request did before, and background work carries 2, so
# among the app's own requests waiting at an engine the person goes first.
# A request already being answered is never interrupted.
WAITING = 1
BACKGROUND = 2
PRIORITY = WAITING

# Background work is held back while the office's own engine's working room
# is this full, looked at this often, and for no longer than this: after
# that the piece is sent anyway and the engine queues it, which is slow and
# never wrong. Left to the build by ADR 0031; the load test may move it.
HOLD_AT = 0.85
HOLD_LOOK_SECONDS = 5
HOLD_LONGEST_SECONDS = 600

# What a vLLM says in its 400 when a text-only model is handed a picture or a
# clip. The words differ by version, so any of these means the same thing.
NO_VISION_WORDS = ("video", "image", "multimodal", "multi-modal", "modality")

# The engine reads at least this many tokens a second, so a call's time limit
# grows by one second for every 500 tokens it sends, on top of the feature's
# setting (v1.87.0): a Reading of a hundred thousand tokens gets more than
# three minutes on top, and a small chat call keeps its own limit. Measured on
# the office's engine, where two Readings of 125,000 tokens ran at once in 76
# and 92 seconds; the figure is a floor, not the rate.
TOKENS_PER_SECOND = 500
# The check and Test connection are quick questions, not calls.
CHECK_TIMEOUT = 10
# A request this small (estimated tokens) is retried once on any connection
# failure; a larger one only when the connection was never made (v1.134.0).
# The openai client's APIConnectionError also covers a connection reset
# part-way through generation, and sending a Reading of a hundred thousand
# tokens twice to an engine that just dropped it is the wrong answer.
SMALL_REQUEST_TOKENS = 4000
# What Test connection asks the model, and the only answer it wants.
TINY_QUESTION = "Reply with the single word: ready"


class Problem(Exception):
    """A failed call, carrying its reason class and a line for the person."""

    def __init__(self, reason: str, detail: str = ""):
        super().__init__(WHAT_TO_SAY.get(reason, WHAT_TO_SAY[ERROR]))
        self.reason = reason
        self.detail = detail


# The token and the client ------------------------------------------------------


def token_path() -> Path:
    """The secret where Compose mounts it, or the .env path on a workstation."""
    if TOKEN_PATH.exists():
        return TOKEN_PATH
    return Path(os.environ.get("LLM_API_TOKEN_FILE", "./secrets/llm_api_token"))


def token() -> str:
    path = token_path()
    try:
        return path.read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def token_is_set() -> bool:
    return bool(token())


def address() -> str:
    return str(settings_store.get("engine_address") or "").strip()


def model_name() -> str:
    return str(settings_store.get("engine_model") or "").strip()


def configured() -> bool:
    """Whether there is an engine to talk to at all.

    An installation without one leaves the AI assistant off and everything
    else works; the check stays quiet rather than failing every minute.
    """
    return bool(settings_store.get("assistant_available")) or token_is_set()


def client(timeout: float):
    """One client per call, so a changed address or token is used at once."""
    from openai import OpenAI

    return OpenAI(
        base_url=address(),
        api_key=token() or "unset",
        timeout=timeout,
        # The app does its own one retry where the chapter allows one, and
        # never on a timeout.
        max_retries=0,
    )


def classify(problem: Exception) -> str:
    """Which of the six reason classes a failure is."""
    from openai import (
        APIConnectionError,
        APITimeoutError,
        AuthenticationError,
        BadRequestError,
        PermissionDeniedError,
    )

    if isinstance(problem, Problem):
        return problem.reason
    if isinstance(problem, (AuthenticationError, PermissionDeniedError)):
        return REFUSED
    if isinstance(problem, APITimeoutError):
        return TIMEOUT
    if isinstance(problem, APIConnectionError):
        return UNREACHABLE
    if isinstance(problem, BadRequestError):
        said = str(problem).lower()
        if "context length" in said:
            return TOO_LONG
        if any(word in said for word in NO_VISION_WORDS):
            return NO_VISION
    return ERROR


# The status row ----------------------------------------------------------------


class EngineStatus(models.Model):
    """What the last minute's check found. One row, read by every page.

    `since` is when the answer last changed, so the status page can say
    "unreachable since 10:31" and the viewer can disable the buttons the
    moment the engine goes away, without either of them touching the network.
    """

    reachable = models.BooleanField(default=False)
    since = models.DateTimeField(default=timezone.now)
    checked_at = models.DateTimeField(null=True, blank=True)
    served_models = models.JSONField(default=list, blank=True)
    # What the engine says it can read at once (vLLM's max_model_len on the
    # served model), read with the minute check; None when it did not say
    # (Phase 8 chapter 9). Every fit and every bar reads window() below.
    window_tokens = models.IntegerField(null=True, blank=True)
    reason = models.CharField(max_length=40, blank=True, default="")
    # The panel's Test connection: when, what the engine listed, what it
    # answered, and how long it took. Never a prompt beyond the tiny question.
    last_test = models.JSONField(default=dict, blank=True)

    class Meta:
        verbose_name = "engine status"

    @classmethod
    def the_one(cls) -> EngineStatus:
        row, _ = cls.objects.get_or_create(pk=1)
        return row

    def record(
        self, reachable: bool, *, served_models=None, reason="", window_tokens=None
    ) -> None:
        now = timezone.now()
        if reachable != self.reachable or self.checked_at is None:
            self.since = now
        self.reachable = reachable
        self.checked_at = now
        self.served_models = list(served_models or [])
        self.window_tokens = window_tokens
        self.reason = reason
        self.save()


def is_reachable() -> bool:
    """What the viewer and the tasks ask before offering or making a call."""
    return EngineStatus.the_one().reachable


def window() -> int:
    """What the engine can read at once: the figure the engine reported at its
    last check, else the Panel's Engine window setting (Phase 8 chapter 9).

    One place, so the fit checks and the incident page's bar never disagree.
    """
    read = EngineStatus.the_one().window_tokens
    if read:
        return int(read)
    return int(settings_store.get("engine_window_tokens"))


def window_source() -> str:
    """'engine' when the figure came from the engine, else 'setting'."""
    return "engine" if EngineStatus.the_one().window_tokens else "setting"


# The check and Test connection -------------------------------------------------


def list_models() -> list[str]:
    return sorted(served_models_and_windows())


def served_models_and_windows() -> dict[str, int | None]:
    """Each served model's id and the window it reports, or None when the
    listing carries no `max_model_len` (an engine that is not vLLM, or a relay
    that strips the field)."""
    answer = client(CHECK_TIMEOUT).models.list()
    found: dict[str, int | None] = {}
    for one in answer.data:
        extra = getattr(one, "model_extra", None) or {}
        raw = extra.get("max_model_len")
        try:
            found[one.id] = int(raw) if raw else None
        except (TypeError, ValueError):
            found[one.id] = None
    return found


def check() -> EngineStatus:
    """The once a minute question: does the engine answer, with the token?

    Writes the status row and nothing else: no audit row, because a check that
    ran is not an event, and no log line while nothing changes.
    """
    status = EngineStatus.the_one()
    if not configured():
        status.record(False, reason="")
        return status
    try:
        windows = served_models_and_windows()
    except Exception as problem:  # noqa: BLE001 - every failure is a reason class
        reason = classify(problem)
        if status.reachable or status.checked_at is None:
            log.warning("the engine is unreachable: %s", reason)
        status.record(False, reason=reason)
        return status
    served = sorted(windows)
    # The window of the model the app talks to; the only one, when the
    # engine names none of ours. A change is worth one log line, since every
    # bar in the app follows it.
    read = windows.get(model_name())
    if read is None and len(windows) == 1:
        read = next(iter(windows.values()))
    if not status.reachable:
        log.info("the engine answers; it serves %s", ", ".join(served) or "nothing")
    if read != status.window_tokens:
        log.info(
            "the engine's window is %s tokens (was %s)",
            read if read else "not reported",
            status.window_tokens or "not reported",
        )
    status.record(True, served_models=served, window_tokens=read)
    return status


def test_connection() -> dict:
    """The panel's Test connection: list the models, then one tiny completion.

    Runs on llm-worker, because only it can reach the engine; the result is
    kept on the status row for the panel to read on its next poll.
    """
    began = time.monotonic()
    result = {"at": timezone.now().isoformat(timespec="seconds"), "ok": False}
    try:
        served = list_models()
        result["models"] = served
        if model_name() not in served:
            result["warning"] = (
                f"The engine does not list {model_name() or '(no model name set)'}. "
                "Check the Model name setting."
            )
        answer = complete(
            [{"role": "user", "content": TINY_QUESTION}],
            max_completion_tokens=8,
            temperature=0,
            top_p=1,
            thinking=False,
            timeout=CHECK_TIMEOUT * 3,
        )
        result["answered"] = answer["text"].strip()[:80]
        result["ok"] = True
    except Exception as problem:  # noqa: BLE001 - reported, never raised at the page
        result["reason"] = classify(problem)
        result["says"] = WHAT_TO_SAY[result["reason"]]
    result["seconds"] = round(time.monotonic() - began, 1)

    status = EngineStatus.the_one()
    status.last_test = result
    status.save(update_fields=["last_test"])
    check()
    return result


def status_for_the_panel() -> dict:
    """The Status page's AI assistant line."""
    status = EngineStatus.the_one()
    local = timezone.localtime
    if not configured():
        # An address with no token is a part half set up, and the Status
        # page's card says so in a line of its own (v1.277.0).
        no_token = bool(address()) and not token_is_set()
        return {
            "state": "off",
            "says": (
                "off; no engine token yet"
                if no_token
                else "off; no engine is configured"
            ),
            "no_token": no_token,
            "test": status.last_test,
        }
    if status.checked_at is None:
        return {"state": "unknown", "says": "not checked yet", "test": status.last_test}
    stale = (timezone.now() - status.checked_at).total_seconds()
    if stale > STALE_CHECK_SECONDS:
        # The minute check has stopped (v1.132.0): the engine worker that
        # runs it is down, whatever the last check said.
        return {
            "state": "unknown",
            "says": (
                f"not checked for {int(stale // 60)} minutes; the engine worker "
                "may be down"
            ),
            "models": status.served_models,
            "test": status.last_test,
            "window": window(),
        }
    if status.reachable:
        return {
            "state": "reachable",
            "says": (
                f"reachable, model {model_name() or '(none set)'}, "
                f"checked {local(status.checked_at):%H:%M}"
            ),
            "models": status.served_models,
            "test": status.last_test,
            "window": window(),
            "window_source": window_source(),
            "window_says": (
                f"{window():,} tokens, read from the engine at "
                f"{local(status.checked_at):%H:%M}; the Panel's Engine window "
                f"setting ({int(settings_store.get('engine_window_tokens')):,}) "
                "is the fallback while the engine does not say"
                if status.window_tokens
                else f"{window():,} tokens, from the setting; the engine did not say"
            ),
        }
    return {
        "state": "unreachable",
        "says": f"unreachable since {local(status.since):%H:%M}",
        "reason": status.reason,
        "test": status.last_test,
    }


# Background work ---------------------------------------------------------------
#
# The night's summaries, translation to English, comparisons and vision are
# background work: nobody is watching a page for the next answer. The task
# that does such work says so once, and every call it makes inside follows.

_background: contextvars.ContextVar[bool] = contextvars.ContextVar(
    "background_work", default=False
)


@contextlib.contextmanager
def background_work(really: bool = True):
    """Every call made inside is background work (when `really`)."""
    marker = _background.set(bool(really) or _background.get())
    try:
        yield
    finally:
        _background.reset(marker)


def in_the_background(task):
    """A task whose every engine call is background work."""

    @functools.wraps(task)
    def run(*args, **kwargs):
        with background_work():
            return task(*args, **kwargs)

    return run


def is_background() -> bool:
    return _background.get()


def background_at_once() -> int:
    """How many pieces of background work may be at the engine at the same
    time: the Panel's setting, one to the assistant's four lanes."""
    try:
        wanted = int(settings_store.get("background_at_once"))
    except (TypeError, ValueError):
        wanted = 4
    return max(1, min(4, wanted))


# The pieces of background work at the engine now, in this worker. The
# assistant's worker is one process with four lanes, so a count in the
# process is the whole count.
_places = threading.Condition()
_at_the_engine = 0


def _room_is_short() -> bool:
    """The office's own engine says its working room is nearly full. A
    Shared engine is never asked: its room is its owner's to mind."""
    from core import local_engine

    now = local_engine.load()
    return now is not None and now["room_used"] >= HOLD_AT


@contextlib.contextmanager
def _a_background_place():
    """One of the places background work has at the engine: waits for one,
    then waits while the office's own engine's working room is nearly full
    (never past HOLD_LONGEST_SECONDS), and gives the place back after."""
    global _at_the_engine
    with _places:
        # Looked at again every few seconds, so a changed setting is followed
        # without anybody having to finish first.
        while _at_the_engine >= background_at_once():
            _places.wait(timeout=HOLD_LOOK_SECONDS)
        _at_the_engine += 1
    try:
        waited = 0
        while waited < HOLD_LONGEST_SECONDS and _room_is_short():
            if waited == 0:
                log.info("the engine's working room is nearly full; a piece waits")
            time.sleep(HOLD_LOOK_SECONDS)
            waited += HOLD_LOOK_SECONDS
        yield
    finally:
        with _places:
            _at_the_engine -= 1
            _places.notify_all()


# One call ----------------------------------------------------------------------


def _text_chars(messages: list[dict]) -> int:
    """The characters of text a request sends; a picture or a clip counts
    nothing here."""
    chars = 0
    for message in messages:
        content = message.get("content")
        if isinstance(content, str):
            chars += len(content)
        elif isinstance(content, list):
            for part in content:
                if isinstance(part, dict) and isinstance(part.get("text"), str):
                    chars += len(part["text"])
    return chars


def reading_allowance(messages: list[dict]) -> float:
    """The seconds a call's time limit grows by for what it sends: one for
    every TOKENS_PER_SECOND tokens, the text estimated at four characters a
    token. A picture or a clip in a message counts nothing here."""
    return _text_chars(messages) / 4 / TOKENS_PER_SECOND


def retry_allowed(problem: Exception, messages: list[dict]) -> bool:
    """Whether a failed call is sent once more (v1.134.0): when the
    connection was never made (httpx's ConnectError is the cause), or when
    the request is small enough that sending it twice costs the engine
    nothing worth counting. A reset part-way through a large request is
    reported as unreachable instead."""
    # The client's transport is httpx2, not httpx (v1.134.1): the openai
    # package since its version 3 depends on httpx2 alone, and the app image
    # carries no httpx; v1.134.0 imported the wrong name, which the tests did
    # not catch because the service's dev list brings httpx into CI.
    import httpx2

    cause = getattr(problem, "__cause__", None)
    if isinstance(cause, httpx2.ConnectError):
        return True
    return _text_chars(messages) / 4 <= SMALL_REQUEST_TOKENS


def complete(
    messages: list[dict],
    *,
    max_completion_tokens: int,
    temperature: float,
    top_p: float,
    thinking: bool,
    timeout: float,
    schema: dict | None = None,
    extra: dict | None = None,
) -> dict:
    """One chat completion, whole, with the chapter's rules applied.

    Explicit sampling on every call, the answer cap always sent, thinking
    turned on or off per request, a JSON schema through vLLM's structured
    output when a feature wants one, and the priority every request carries:
    1 for somebody waiting, 2 for background work, which also waits here for
    one of its places (the Panel's Background work at once).
    `extra` is merged into the request's vLLM-only fields, for a feature that
    needs one more (a Moment's frame sampling). One automatic retry on a
    connection error, when retry_allowed() says so, and none on a timeout.
    Returns the text, the finish reason, the engine's usage figures, and the
    model, and raises Problem otherwise. A message's content may be a string
    or a list of parts, as the OpenAI shape allows; nothing here looks inside
    it.

    The answer is read whole, not streamed (v1.134.0, looked at and left):
    a stream with an idle limit would tell a dead engine from a slow one,
    but this app's requests carry the lowest priority on a shared engine,
    and the wait for the first token on a busy night can honestly pass any
    idle limit worth having. The time limits stay as they are and the
    Speaker check's whole read is capped instead.
    """
    from openai import APIConnectionError, APITimeoutError

    timeout = timeout + reading_allowance(messages)
    background = is_background()
    extra_body: dict = {
        "chat_template_kwargs": {"enable_thinking": thinking},
        "priority": BACKGROUND if background else WAITING,
    }
    if schema is not None:
        extra_body["structured_outputs"] = {"json": schema}
    if extra:
        extra_body.update(extra)

    def once():
        return client(timeout).chat.completions.create(
            model=model_name(),
            messages=messages,
            max_completion_tokens=max_completion_tokens,
            temperature=temperature,
            top_p=top_p,
            extra_body=extra_body,
        )

    def send():
        try:
            return once()
        except APITimeoutError:
            raise
        except APIConnectionError as failed:
            if not retry_allowed(failed, messages):
                raise
            return once()

    try:
        if background:
            # Background work takes one of its places first, so it never
            # fills the engine's working room ahead of somebody waiting.
            with _a_background_place():
                answer = send()
        else:
            answer = send()
    except Exception as problem:  # noqa: BLE001 - every failure becomes a reason class
        raise Problem(classify(problem), str(problem)[:200]) from problem

    choice = answer.choices[0]
    usage = answer.usage
    return {
        "text": choice.message.content or "",
        "finish_reason": choice.finish_reason or "",
        "input_tokens": getattr(usage, "prompt_tokens", 0) if usage else 0,
        "output_tokens": getattr(usage, "completion_tokens", 0) if usage else 0,
        "model": answer.model or model_name(),
    }

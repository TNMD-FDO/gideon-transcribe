"""The WhisperX service's side of the Cohere Transcribe container (ADR 0035,
service 0.13.0): Cohere Transcribe 2.0, one piece at a time.

Two calls on the service's private network, nothing else: is the container
up; here is one piece as a prepared WAV and the language to tell the model,
give me the words with their times and the piece's Sureness. The standard
library alone, as the recogniser's client is. An empty COHERE_URL means this
copy of the service has no such container (the Fast lane), and every job
under `cohere-transcribe` is refused there.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any

from service.diarizer_client import frame

DEFAULT_URL = "http://cohere:8300"
HEALTH_TIMEOUT = 3.0


def url() -> str:
    return os.environ.get("COHERE_URL", DEFAULT_URL).rstrip("/")


def configured() -> bool:
    return bool(url())


def health() -> dict[str, Any] | None:
    """The container's /healthz body when it answers, else None. The model
    loads on the first piece, so `loaded` may be false while it is up."""
    if not configured():
        return None
    try:
        target = f"{url()}/healthz"
        with urllib.request.urlopen(target, timeout=HEALTH_TIMEOUT) as answer:
            if answer.status != 200:
                return None
            return json.loads(answer.read().decode("utf-8"))
    except (urllib.error.URLError, OSError, ValueError):
        return None


def is_up() -> bool:
    return health() is not None


def recognise(
    wav: bytes, timeout: float, language: str | None = None, again: bool = False
) -> dict[str, Any]:
    """POST one piece; the timed words and the piece's Sureness back.
    `again` asks for the reading that forbids a run of word-parts from being
    written twice, for a piece whose plain reading looped. Raises on any
    failure: the model process turns that into the job's failure with its
    reason."""
    asked: dict[str, Any] = {"again": bool(again)}
    if language:
        asked["language"] = language
    body = frame(asked, wav)
    request = urllib.request.Request(
        f"{url()}/v1/recognise",
        data=body,
        method="POST",
        headers={
            "Content-Type": "application/octet-stream",
            "Content-Length": str(len(body)),
        },
    )
    with urllib.request.urlopen(request, timeout=timeout) as answer:
        return json.loads(answer.read().decode("utf-8"))

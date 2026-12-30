"""The Cohere Transcribe container (Phase 1 chapter 7, "Cohere Transcribe
writes uploads", ADR 0035): Cohere Transcribe 2.0, loaded from the shared
model folder and served on the WhisperX service's private network.

One call: `POST /v1/recognise` takes one piece of prepared audio (16 kHz,
mono, 16-bit PCM) with the language to be told, framed as the recogniser's
request is (four bytes of JSON length, the JSON, the WAV), and answers with
every word and its time, and the piece's Sureness: the mean of the
logarithms of the likelihoods the model gave the word-parts it wrote. The
WhisperX service is the only caller: it cuts the audio into pieces, asks
for a piece again where the plain reading looped, builds the lines and
diarizes, so the result shape is one whichever recogniser ran. Nothing here
reads the network: the weights were fetched by the service's `pull` and
`HF_HUB_OFFLINE` is on.

The model takes no context and no list of names, so none is sent. It reads
at most 35 seconds at a time: its own processor cuts a longer piece once
more at a quiet point and the words come back on the piece's one clock.

The model loads on the first piece, not at start, so an office that set
Recogniser for uploads back to Qwen3-ASR pays nothing on the card for this
container.
"""

from __future__ import annotations

import json
import logging
import os
import struct
import threading
import time
import wave
from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as package_version

import numpy as np
import torch
from fastapi import FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse

log = logging.getLogger("cohere")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

MODEL = os.environ.get("COHERE_MODEL", "CohereLabs/cohere-transcribe-2.0")
REVISION = os.environ.get("COHERE_REVISION", "")
# A piece over this is refused: the service cuts at about 45 seconds.
MOST_SECONDS = float(os.environ.get("COHERE_MOST_SECONDS", "180"))
# The setting a piece is read again with when its plain reading looped
# (ADR 0035): no run of this many word-parts may be written twice. Fixed,
# and the figure the trial of 2026-12-29 ended every loop with
# (docs/research/cohere-as-the-writer-stage-0.md). Never used on a piece's
# first reading: a person who gives the same order twice says such a run
# twice.
AGAIN_NO_REPEAT_PARTS = 8
RATE = 16000

app = FastAPI(
    title="Gideon Transcribe Cohere Transcribe", docs_url=None, redoc_url=None
)
_lock = threading.Lock()
_model = None
_processor = None
_loaded: dict = {}


def _version(name: str) -> str | None:
    try:
        return package_version(name)
    except PackageNotFoundError:
        return None


def _snapshot(repository: str, revision: str) -> str:
    """The model's folder inside the offline cache at its pinned revision:
    a lookup by name would read the hub's note of where a branch points,
    which a fetch of one revision never writes."""
    from huggingface_hub import snapshot_download

    if revision:
        return snapshot_download(repository, revision=revision)
    return snapshot_download(repository)


def load() -> None:
    """Load the model and its processor once, from the offline cache, onto
    the card, in the number format the model's own configuration names
    (bfloat16)."""
    global _model, _processor
    from transformers import AutoModelForSpeechSeq2Seq, AutoProcessor

    began = time.monotonic()
    folder = _snapshot(MODEL, REVISION)
    _processor = AutoProcessor.from_pretrained(folder)
    model = AutoModelForSpeechSeq2Seq.from_pretrained(
        folder, device_map="cuda:0", dtype="auto"
    )
    model.eval()
    _model = model
    _loaded.update(
        {
            "loaded": True,
            "load_seconds": round(time.monotonic() - began, 1),
            "dtype": str(model.dtype).replace("torch.", ""),
            "card_gb_after_load": round(torch.cuda.memory_allocated() / 1e9, 2)
            if torch.cuda.is_available()
            else None,
        }
    )
    log.info("loaded %s in %.1f s", MODEL, _loaded["load_seconds"])


def _ensure_loaded() -> None:
    if _model is None:
        with _lock:
            if _model is None:
                load()


def _facts() -> dict:
    return {
        "model": MODEL,
        "revision": REVISION,
        "versions": {
            "transformers": _version("transformers"),
            "tokenizers": _version("tokenizers"),
            "torch": torch.__version__,
        },
        "loaded": bool(_loaded.get("loaded")),
        **{key: value for key, value in _loaded.items() if key != "loaded"},
    }


@app.get("/healthz")
def healthz() -> JSONResponse:
    """Up as soon as the process answers; `loaded` says whether the model
    is on the card yet."""
    return JSONResponse({"ok": True, **_facts()})


def _unframe(body: bytes) -> tuple[dict, bytes]:
    if len(body) < 4:
        raise HTTPException(status_code=400, detail="the body is not framed")
    (length,) = struct.unpack(">I", body[:4])
    if length <= 0 or 4 + length > len(body):
        raise HTTPException(status_code=400, detail="the body's frame is wrong")
    try:
        asked = json.loads(body[4 : 4 + length].decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise HTTPException(
            status_code=400, detail="the request part is not JSON"
        ) from None
    return asked, body[4 + length :]


def _read_wav(data: bytes) -> np.ndarray:
    import io

    try:
        with wave.open(io.BytesIO(data), "rb") as handle:
            if (
                handle.getnchannels() != 1
                or handle.getsampwidth() != 2
                or handle.getframerate() != RATE
            ):
                raise HTTPException(
                    status_code=400,
                    detail=(
                        "the audio must be 16 kHz, mono, 16-bit PCM, as the "
                        "service prepares it"
                    ),
                )
            frames = handle.readframes(handle.getnframes())
    except wave.Error:
        raise HTTPException(
            status_code=400, detail="the audio is not a WAV file"
        ) from None
    return np.frombuffer(frames, dtype="<i2").astype("float32") / 32768.0


def sureness_of(steps, sequences, pad: int, end: int) -> tuple[float | None, int]:
    """A piece's Sureness: the mean, over the word-parts the model wrote, of
    the logarithm of the likelihood it gave each, and how many were counted.
    The padding and the end mark are not word-parts and are left out. None
    where nothing was written."""
    if not steps:
        return None, 0
    written = sequences[:, -len(steps) :]
    keep = (written != pad) & (written != end)
    total, kept = 0.0, 0
    for at, step in enumerate(steps):
        logs = torch.log_softmax(step.float(), dim=-1)
        logs = logs.gather(-1, written[:, at : at + 1]).squeeze(-1)
        mask = keep[:, at] & torch.isfinite(logs)
        total += float(logs[mask].sum())
        kept += int(mask.sum())
    return (total / kept if kept else None), kept


def _recognise_piece(audio: np.ndarray, language: str | None, again: bool) -> dict:
    """The model's work on one piece, under the lock: called on a thread."""
    _ensure_loaded()
    settings = {"no_repeat_ngram_size": AGAIN_NO_REPEAT_PARTS} if again else {}
    with _lock:
        if torch.cuda.is_available():
            torch.cuda.reset_peak_memory_stats()
        inputs = _processor.apply_transcription_request(audio, language=language)
        inputs = inputs.to(_model.device, dtype=_model.dtype)
        index = inputs["audio_chunk_index"]
        with torch.inference_mode():
            outputs = _model.generate(
                **inputs,
                return_alignment_logits=True,
                output_scores=True,
                **settings,
            )
        sequences = outputs.sequences
        config = _model.generation_config
        mean, parts_counted = sureness_of(
            getattr(outputs, "scores", None),
            sequences,
            config.pad_token_id,
            config.eos_token_id,
        )
        words: list[dict] = []
        untimed = False
        try:
            parts = _processor.decode(sequences, skip_special_tokens=True)
            stamps = _processor.align_word_timestamps(
                parts,
                outputs.alignment_logits,
                inputs["attention_mask"],
                language=language,
                audio_chunk_index=index,
            )
            first = stamps[0] if isinstance(stamps, (list, tuple)) else stamps
            for chunk in first.get("chunks") or []:
                stamp = chunk.get("timestamp") or (None, None)
                words.append(
                    {
                        "text": chunk.get("text") or "",
                        "start": None if stamp[0] is None else float(stamp[0]),
                        "end": None if stamp[1] is None else float(stamp[1]),
                    }
                )
        except Exception:  # noqa: BLE001 - the words are kept without times
            # Never met in the trial (no piece of 5,235 failed to time). The
            # words are still the model's; the service spans them and says
            # how many in `words_untimed`.
            log.exception("the words of a piece could not be timed")
            untimed = True
            whole = _processor.decode(
                sequences, skip_special_tokens=True, audio_chunk_index=index
            )
            text = whole[0] if isinstance(whole, (list, tuple)) else str(whole)
            words = [{"text": one, "start": None, "end": None} for one in text.split()]
    return {
        "words": words,
        "sureness": None if mean is None else round(mean, 4),
        "word_parts": parts_counted,
        "cuts": int(len(index)),
        "untimed": untimed,
    }


@app.post("/v1/recognise")
async def recognise(request: Request) -> JSONResponse:
    """One piece in; the timed words and the piece's Sureness out. One at a
    time, as the WhisperX service itself runs one job at a time."""
    body = await request.body()
    asked, wav_bytes = _unframe(body)
    language = asked.get("language") or None
    again = bool(asked.get("again"))
    audio = _read_wav(wav_bytes)
    seconds = len(audio) / RATE
    if seconds > MOST_SECONDS:
        raise HTTPException(
            status_code=413,
            detail=(
                f"the piece is {seconds:.0f} seconds long, and the most is "
                f"{MOST_SECONDS:.0f}"
            ),
        )
    if len(audio) == 0:
        raise HTTPException(status_code=400, detail="no audio in the piece")
    began = time.monotonic()
    # On a thread, off the event loop, so /healthz is answered while a piece
    # is read or the model loads (the recogniser container's lesson of
    # v1.163.1). The lock still runs one piece at a time.
    result = await run_in_threadpool(_recognise_piece, audio, language, again)
    return JSONResponse(
        {
            **result,
            "text": " ".join(word["text"] for word in result["words"]),
            "again": again,
            "seconds": round(time.monotonic() - began, 2),
            "audio_seconds": round(seconds, 3),
            "card_peak_gb": round(torch.cuda.max_memory_allocated() / 1e9, 2)
            if torch.cuda.is_available()
            else None,
            "model": {"name": MODEL, "revision": REVISION},
        }
    )

"""The model process: the only part of the service that touches the card.

It is a separate process for one reason. Nothing in whisperx, faster-whisper,
or CTranslate2 can be interrupted: there is no callback that stops a batch and
no flag that ends a generation. So the way to stop a running job is to kill the
process that is running it, and the way to survive a driver fault is to start a
fresh one. Everything else in the service stays up while that happens.

It holds one model at a time and runs one job at a time. It talks to the parent
over two queues and writes its result straight to a file, because a transcript
is too big to be worth passing through a pipe.
"""

from __future__ import annotations

import dataclasses
import importlib
import json
import threading
import time
import traceback
from pathlib import Path
from typing import Any

from service import errors, fitting
from service.detection import Window, combine, decide
from service.prompt import build as build_prompt
from service.version import API_VERSION, SERVICE_VERSION

SAMPLE_RATE = 16000

# How often the child tells the parent what the card is doing. The status
# endpoint reports video memory at all times, and this is where the figures
# come from.
HEARTBEAT_SECONDS = 3.0

BYTES_PER_GB = 1024**3


def _message(kind: str, **fields: Any) -> dict[str, Any]:
    return {"type": kind, **fields}


class Engine:
    """whisperx, held across jobs so the model is not reloaded for each one."""

    def __init__(self, settings: dict[str, Any]) -> None:
        self.settings = settings
        self.model_name: str | None = None
        self.pipeline = None
        self.aligners: dict[str, Any] = {}

    # Loading -----------------------------------------------------------------

    def pipeline_for(self, model_name: str):
        """The transcription pipeline, swapping models only when asked to.

        The last-used model stays loaded and nothing is unloaded when idle: a
        swap costs one reload, and an office that uses one model never pays it.
        """
        import whisperx

        if self.pipeline is not None and self.model_name == model_name:
            return self.pipeline

        # By the folder its pinned revision was fetched into when there is one
        # (service 0.5.0): a lookup by name
        # reads the hub's note of where a branch points, which a fetch of one
        # revision never writes, and would reach for the network to find out.
        source = self.settings.get("model_folders", {}).get(model_name, model_name)
        self.pipeline = whisperx.load_model(
            source,
            device="cuda",
            compute_type="float16",
            vad_options={
                "vad_onset": self.settings["vad_onset"],
                "vad_offset": self.settings["vad_offset"],
            },
        )
        self.model_name = model_name
        return self.pipeline

    def unload_whisper(self) -> None:
        """Let go of the Whisper model and its aligners (ADR 0025): a job
        under Qwen3-ASR loads no Whisper model, and holding the last one
        across it would put both recognisers' memory on the card at once.
        The next Whisper job pays one reload."""
        if self.pipeline is None and not self.aligners:
            return
        _off_the_card(self.pipeline)
        self.pipeline = None
        self.model_name = None
        self.aligners = {}
        import gc

        gc.collect()
        try:
            import torch

            if torch.cuda.is_available():
                torch.cuda.empty_cache()
        except ImportError:  # pragma: no cover - the image always has torch
            pass

    def aligner_for(self, language: str):
        """The alignment model for a language, or None when there is not one.

        The service runs offline after the pull, so a language whose model was
        never pulled gets one attempt at fetching it. If that fails the job
        still finishes, with segment timing and a reason saying why.
        """
        if language in self.aligners:
            return self.aligners[language]

        import whisperx

        # Offline, always (service 0.5.0). Until then a language outside the
        # pulled list made one fetch from the hub at run time, by repository
        # name and with no revision, through a model loader with a published
        # flaw; the one path on which something not pinned could have reached
        # the service. A language that was not pulled completes with segment
        # timing (no_alignment_model); an office that needs it adds the
        # language to WHISPERX_ALIGN_LANGUAGES and pulls.
        try:
            model, metadata = whisperx.load_align_model(
                language_code=language, device="cuda"
            )
            self.aligners[language] = (model, metadata)
        except Exception:  # noqa: BLE001 - any failure here is the same failure
            self.aligners[language] = None
        return self.aligners[language]

    # Detection ---------------------------------------------------------------

    def detect(self, audio, duration: float) -> list[Window]:
        """One language and one probability per window.

        whisperx's own detect call reads the first 30 seconds and returns only
        the code, so the model is asked directly: a jail call that opens with
        an English announcement would otherwise be heard as an English call.
        """
        from service.detection import WINDOW_SECONDS, window_offsets

        model = self.pipeline.model
        windows: list[Window] = []
        for offset in window_offsets(duration):
            start = int(offset * SAMPLE_RATE)
            end = start + int(WINDOW_SECONDS * SAMPLE_RATE)
            sample = audio[start:end]
            if len(sample) == 0:
                continue
            language, probability, _ = model.detect_language(audio=sample)
            windows.append(Window(round(offset, 3), language, float(probability)))
        return windows


def _off_the_card(pipeline) -> None:
    """Have CTranslate2 take a Whisper model's weights off the card itself
    (service 0.11.1), before the service drops its own hold on the pipeline.

    Dropping the hold frees the card only when nothing else holds the
    pipeline, and on 2026-12-18 something did (`_import_ahead` has the
    story): 3.8 GB stayed on the card after a model was "let go". The
    library's own unloading freed it even then, so it is asked every time,
    and what happens to the Python object afterwards no longer decides what
    the card holds. A pipeline that has no such call is left to the old way.
    """
    if pipeline is None:
        return
    try:
        pipeline.model.model.unload_model()
    except AttributeError:
        pass
    except Exception:  # noqa: BLE001 - letting go must never fail a job
        traceback.print_exc()


# The parts whisperx loads only when they are first used: its `__init__`
# reaches each through `_lazy_import`. Read from whisperx 3.8.6, the pinned
# version; read it again when the pin moves.
WHISPERX_PARTS = ("alignment", "asr", "audio", "diarize", "log_utils")


def _import_ahead() -> None:
    """Load whisperx's late parts before any job (service 0.11.1).

    whisperx loads these the first time one of its functions is called, and
    something in what they import keeps hold of the functions that were
    running at that moment, for the life of the process. Until this was
    done here, that was the first job to load a Whisper model: the job's
    own function stayed alive after it ended, and with it the model on the
    card (3.8 GB, measured on 2026-12-18) and the job's audio in memory,
    whatever `unload_whisper` let go of afterwards. Loaded from here, what
    is kept is this function and `run`, which hold nothing and never end.

    It takes about two seconds and no memory on the card. A part that will
    not load is left for the job that needs it to report.
    """
    for part in WHISPERX_PARTS:
        try:
            importlib.import_module(f"whisperx.{part}")
        except Exception:  # noqa: BLE001 - the job that needs it says so
            traceback.print_exc()


def _vram() -> tuple[float, float]:
    """Video memory used and free, in gigabytes, as the driver sees it.

    The driver's own figure is the one that counts: CTranslate2 allocates
    outside torch's allocator, so torch's accounting would miss most of what
    a transcription actually uses.
    """
    import torch

    if not torch.cuda.is_available():
        return 0.0, 0.0
    free, total = torch.cuda.mem_get_info()
    return (total - free) / BYTES_PER_GB, free / BYTES_PER_GB


def _card() -> dict[str, Any]:
    import torch

    if not torch.cuda.is_available():
        return {"uuid": None, "name": None}
    properties = torch.cuda.get_device_properties(0)
    uuid = getattr(properties, "uuid", None)
    return {
        "uuid": f"GPU-{uuid}" if uuid else None,
        "name": properties.name,
    }


def _heartbeat(outbox, stop: threading.Event) -> None:
    while not stop.wait(HEARTBEAT_SECONDS):
        used, free = _vram()
        outbox.put(_message("gpu", used_gb=round(used, 2), free_gb=round(free, 2)))


def run(inbox, outbox, settings: dict[str, Any]) -> None:
    """The child's whole life: load, then one job at a time until it is killed."""
    engine = Engine(settings)
    stop = threading.Event()
    threading.Thread(target=_heartbeat, args=(outbox, stop), daemon=True).start()

    outbox.put(_message("ready", card=_card()))
    # After "ready", so the service is not kept waiting for it, and before
    # the first job is taken, so no job's function is what gets kept.
    _import_ahead()

    while True:
        job = inbox.get()
        if job is None:
            stop.set()
            return
        try:
            _run_one(engine, job, outbox)
        except Exception as exc:  # noqa: BLE001 - every failure is reported
            # The Consumer gets a reason class and a bare exception name. The
            # detail goes to the journal, which is where the contract says to
            # look for it: a traceback carries code, never content.
            traceback.print_exc()
            outbox.put(
                _message(
                    "failure",
                    job_id=job["job_id"],
                    reason_class=_class_of(exc),
                    message=_safe(exc),
                )
            )


def _class_of(exc: Exception) -> str:
    """Which reason class an engine failure belongs to.

    Only a card fault is worth trying again, and only once, after the process
    has been started fresh.
    """
    if isinstance(exc, RecogniserDown):
        return errors.RECOGNISER_UNAVAILABLE
    text = f"{type(exc).__name__}: {exc}".lower()
    if "cuda" in text or "out of memory" in text or "cublas" in text:
        return errors.GPU_ERROR
    if "ffmpeg" in text or "decode" in text or "no such file" in text:
        return errors.BAD_INPUT
    return errors.INTERNAL


def _safe(exc: Exception) -> str:
    """A short message with nothing in it that could be content."""
    return type(exc).__name__


def _run_one(engine: Engine, job: dict[str, Any], outbox) -> None:
    import whisperx

    job_id = job["job_id"]
    request = job["request"]
    timings: dict[str, float] = {}

    def stage(name: str, percent: float | None = None) -> None:
        outbox.put(_message("stage", job_id=job_id, stage=name, percent=percent))

    if request.get("task") == "diarize":
        _run_diarize_only(engine, job, outbox, stage)
        return
    if request.get("recogniser") == "qwen3-asr":
        _run_qwen(engine, job, outbox, stage)
        return
    # Cohere Transcribe's path (ADR 0035), unless the language it found is
    # one the model does not know: then Whisper writes the job, below, and
    # the result says who was asked and why.
    passed_on = False
    if request.get("recogniser") == "cohere-transcribe":
        if _run_cohere(engine, job, outbox, stage):
            return
        passed_on = True
        request = {**request, "recogniser": "whisper"}
        job = {**job, "request": request}

    started = time.monotonic()
    stage("loading model")
    pipeline = engine.pipeline_for(request["model"])
    outbox.put(
        _message(
            "loaded",
            model=request["model"],
            revision=engine.settings["model_revisions"].get(request["model"]),
        )
    )
    audio = whisperx.load_audio(job["audio_path"])
    duration = len(audio) / SAMPLE_RATE
    peak_used, _ = _vram()

    # What to run -------------------------------------------------------------
    #
    # Detection is counted as part of getting ready rather than as a stage of
    # its own: the contract fixes the six timings a result carries, and this is
    # work done before any transcription starts. What it cost goes to the
    # journal, where the gate can read it.

    detection = None
    if not request.get("language"):
        at = time.monotonic()
        windows = engine.detect(audio, duration)
        detection = combine(windows)
        outbox.put(
            _message(
                "detected",
                job_id=job_id,
                seconds=round(time.monotonic() - at, 3),
                windows=len(windows),
                language=detection.detected,
                mixed=detection.mixed,
            )
        )

    timings["load"] = round(time.monotonic() - started, 3)
    decision = decide(
        request.get("task", "transcribe"),
        request.get("language"),
        bool(request.get("translate_if_mixed")),
        detection,
    )

    prompt = build_prompt(
        request.get("context") or "",
        list(request.get("vocabulary") or []),
        _counter(pipeline),
    )
    # Set on every job, an empty prompt as none (service 0.7.1): the pipeline
    # is held across jobs and whisperx never clears the prompt, so a job with
    # no vocabulary was read with the last job's names, another Case's.
    pipeline.options = with_prompt(pipeline.options, prompt.text or None)

    # Transcribe --------------------------------------------------------------

    stage("transcribing", 0.0)
    at = time.monotonic()
    transcribed = pipeline.transcribe(
        audio,
        batch_size=engine.settings["batch_size"],
        language=decision.language,
        task=decision.task_run,
        progress_callback=lambda percent: stage("transcribing", round(percent, 1)),
    )
    timings["transcribe"] = round(time.monotonic() - at, 3)
    peak_used = max(peak_used, _vram()[0])

    # Align -------------------------------------------------------------------

    word_timestamps = True
    reason = None
    timings["align"] = 0.0

    if decision.task_run == "translate":
        # whisperx disables alignment for translation itself: there is nothing
        # in the English text to line up against the foreign audio.
        word_timestamps = False
        reason = "translation"
    else:
        aligner = engine.aligner_for(decision.language or transcribed["language"])
        if aligner is None:
            word_timestamps = False
            reason = "no_alignment_model"
        else:
            stage("aligning")
            at = time.monotonic()
            model, metadata = aligner
            segments = transcribed["segments"]
            if request.get("fit_words_over_whole"):
                # Service 0.7.0: one segment over the whole file, so the
                # fitter may place every word anywhere in it.
                segments = fitting.one_segment_over(segments, duration)
            transcribed = whisperx.align(
                segments,
                model,
                metadata,
                audio,
                "cuda",
                return_char_alignments=False,
            )
            timings["align"] = round(time.monotonic() - at, 3)

    # Diarize -----------------------------------------------------------------

    transcribed, speakers, diarizer_used, timings["diarize"] = _diarize(
        engine, job, audio, transcribed, stage
    )
    peak_used = max(peak_used, _vram()[0])

    # The result --------------------------------------------------------------

    stage("finishing")
    timings["queued"] = job.get("queued_seconds", 0.0)
    timings["total"] = round(time.monotonic() - started, 3)

    result = {
        "audio": job["audio"],
        "language": _language_part(request, detection, decision),
        "word_timestamps": {"present": word_timestamps, "reason": reason},
        "segments": _segments(transcribed),
        "speakers": speakers,
        "settings_used": _settings_used(
            engine, request, decision, prompt, diarizer_used
        ),
        "service": _service(),
        "timings_seconds": timings,
        "gpu": _card(),
    }
    if passed_on:
        # Asked of Cohere Transcribe and written by Whisper (ADR 0035): the
        # language found is not one of the model's fourteen.
        result["settings_used"]["recogniser_asked"] = "cohere-transcribe"
        result["settings_used"]["recogniser_reason"] = "language_not_known"

    path = Path(job["result_path"])
    path.write_text(json.dumps(result), encoding="utf-8")
    outbox.put(
        _message(
            "result",
            job_id=job_id,
            path=str(path),
            wall_seconds=timings["total"],
            peak_vram_gb=round(peak_used, 2),
        )
    )


def _diarize(
    engine: Engine, job: dict[str, Any], audio, transcribed: dict[str, Any], stage
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any], float]:
    """The speakers for a transcription, whichever recogniser wrote it: the
    words given their Speakers, the labels, which diarizer ran, and the
    seconds it took. Nothing when the job did not ask."""
    import whisperx

    request = job["request"]
    if not request.get("diarize"):
        return transcribed, {"labels": []}, {}, 0.0

    stage("diarizing")
    at = time.monotonic()
    # Phase 5 chapter 4: the diarizer container reads the prepared WAV and
    # answers with the spans; the words are given their Speakers here. From
    # service 0.9.0 this is the only way: the pyannote pipeline, its speaker
    # count and its vectors were taken out (the app's ADR 0033).
    from service import diarizer_client

    answer = diarizer_client.diarize(
        Path(job["audio_path"]), timeout=_diarizer_timeout(job)
    )
    diarized = _spans_frame(answer.get("spans") or [])
    diarizer_used = {
        "name": "nemotron",
        "model": (answer.get("model") or {}).get("name", ""),
        "revision": (answer.get("model") or {}).get("revision", "")
        or engine.settings.get("diarizer_revision")
        or "",
        "nemo": (answer.get("model") or {}).get("nemo", ""),
    }

    transcribed = whisperx.assign_word_speakers(diarized, transcribed, None)
    seconds = round(time.monotonic() - at, 3)

    labels = sorted(
        {
            segment["speaker"]
            for segment in transcribed["segments"]
            if segment.get("speaker")
        }
    )
    speakers: dict[str, Any] = {"labels": labels}
    return transcribed, speakers, diarizer_used, seconds


class RecogniserDown(RuntimeError):
    """The recogniser container stopped answering during a job."""


def _run_qwen(engine: Engine, job: dict[str, Any], outbox, stage) -> None:
    """Qwen3-ASR's path (Phase 1 chapter 7, ADR 0025; service 0.8.0).

    No Whisper model is loaded. The prepared audio is cut into pieces of
    about 45 seconds at the quietest point near each target, each piece goes
    to the recogniser container with the prompt rule's text as the model's
    context and comes back as timed words in the language heard, the words
    are spanned where the aligner gave none a length, the lines are built
    from them, and the diarizer runs over the whole file as under Whisper,
    a line split where the speaker changes. The result has the one shape,
    with a language on every segment and the pieces under `language`.
    """
    import whisperx

    from service import recogniser_client, recognising

    job_id = job["job_id"]
    request = job["request"]
    timings: dict[str, float] = {}
    started = time.monotonic()
    revisions = engine.settings.get("recogniser_revisions") or {}

    stage("loading model")
    health = recogniser_client.health()
    if health is None:
        raise RecogniserDown("the recogniser container is not answering")
    engine.unload_whisper()
    outbox.put(_message("loaded", model="qwen3-asr", revision=revisions.get("asr")))
    audio = whisperx.load_audio(job["audio_path"])
    duration = len(audio) / SAMPLE_RATE
    peak_used, _ = _vram()
    timings["load"] = round(time.monotonic() - started, 3)

    # The context is a system message with no token slot to fit, so the
    # prompt rule counts words; the cap and the order of dropping stand.
    prompt = build_prompt(
        request.get("context") or "",
        list(request.get("vocabulary") or []),
        recognising.count_words,
    )
    named = recognising.name_of(request.get("language"))

    # Recognise, piece by piece ----------------------------------------------

    stage("transcribing", 0.0)
    at = time.monotonic()
    pieces = recognising.cut_points(audio)
    words: list[recognising.Word] = []
    rows: list[dict[str, Any]] = []
    # With a Second reading to come, the first takes the bar to nine tenths.
    second = bool(request.get("second_reading"))
    whole = 90.0 if second else 100.0

    def read(samples) -> dict[str, Any]:
        """One piece, or one cut of a piece, read by the recogniser
        container. A piece too short to hold a word is not sent (service
        0.11.0): the container cannot read a few milliseconds."""
        if len(samples) < recognising.SHORTEST_PIECE_SECONDS * SAMPLE_RATE:
            return {"words": [], "language": ""}
        return recogniser_client.recognise(
            recognising.wav_bytes(samples),
            prompt.text or "",
            timeout=_recogniser_timeout(len(samples) / SAMPLE_RATE),
            language=named,
        )

    for index, (a, b) in enumerate(pieces):
        try:
            answer = read(audio[a:b])
        except (OSError, ValueError) as exc:
            raise RecogniserDown("the recogniser container failed on a piece") from exc
        offset = a / SAMPLE_RATE
        words += recognising.words_of(answer.get("words") or [], offset, index)
        rows.append(
            {
                "offset_seconds": round(offset, 3),
                "seconds": round((b - a) / SAMPLE_RATE, 3),
                "language": request.get("language")
                or recognising.code_of(answer.get("language")),
            }
        )
        stage("transcribing", round((index + 1) / len(pieces) * whole, 1))

    # Second reading (service 0.11.0), only when the job asks: the thin
    # pieces read again in three cuts, and the new words kept where Whisper
    # hears half of them too. Its time is part of the transcribing.
    reread: dict[str, Any] = {"second_reading": False}
    if second:
        words, reread, peak = _second_reading(
            engine, request, audio, pieces, words, rows, read, stage
        )
        peak_used = max(peak_used, peak)
    timings["transcribe"] = round(time.monotonic() - at, 3)
    peak_used = max(peak_used, _vram()[0])

    # Doubtful words (service 0.10.0): the catch counts the job's Repeats
    # and acts only on a job that is badly hit, before any word is spanned,
    # since a word with no length is what it reads Unclear audio from.
    words, doubt = recognising.catch(
        words, {i: (b - a) / SAMPLE_RATE for i, (a, b) in enumerate(pieces)}
    )

    # The aligner ran inside each piece; the lines are built here.
    words, unlengthed = recognising.span_unlengthed(words)
    languages = {index: row["language"] for index, row in enumerate(rows)}
    transcribed: dict[str, Any] = {"segments": recognising.lines_of(words, languages)}
    timings["align"] = 0.0

    # Diarize -----------------------------------------------------------------

    transcribed, speakers, diarizer_used, timings["diarize"] = _diarize(
        engine, job, audio, transcribed, stage
    )
    speakers_filled = 0
    if request.get("diarize"):
        transcribed["segments"] = recognising.split_at_speakers(transcribed["segments"])
        transcribed["segments"], speakers_filled = recognising.fill_speakers(
            transcribed["segments"]
        )
    peak_used = max(peak_used, _vram()[0])

    # The result --------------------------------------------------------------

    stage("finishing")
    timings["queued"] = job.get("queued_seconds", 0.0)
    timings["total"] = round(time.monotonic() - started, 3)
    language = recognising.language_part(rows, request.get("language"))
    used = diarizer_used or {}
    settings_used = {
        "task": request.get("task", "transcribe"),
        "task_run": "transcribe",
        "task_reason": "requested",
        "language": language["detected"],
        # The model that wrote the words; the Whisper model the request named
        # is validated and reported, and not used.
        "model": "qwen3-asr-1.7b",
        "model_revision": revisions.get("asr"),
        "model_note": (
            f"the request named the whisper model {request.get('model', '')}, "
            "which the qwen3-asr recogniser does not use"
        ),
        "recogniser": "qwen3-asr",
        "recogniser_version": revisions.get("asr"),
        "aligner_version": revisions.get("aligner"),
        "attention": health.get("attention"),
        "piece_seconds": recognising.PIECE_SECONDS,
        "pieces": len(pieces),
        "words_unlengthed": unlengthed,
        "speakers_filled": speakers_filled,
        **doubt,
        **reread,
        "compute_type": "bfloat16",
        "diarize": bool(request.get("diarize")),
        "diarizer": used.get("name") if used else None,
        "diarizer_version": used.get("revision") if used else None,
        "diarizer_nemo": used.get("nemo") or None,
        "speakers": request.get("speakers"),
        "vocabulary_terms_given": len(request.get("vocabulary") or []),
        "vocabulary_terms_used": prompt.vocabulary_terms_used,
        "context_given": bool(request.get("context")),
        "prompt_tokens": prompt.prompt_tokens,
        "return_speaker_embeddings": bool(request.get("return_speaker_embeddings")),
        "fit_words_over_whole": False,
    }
    service = _service()
    service["recogniser"] = health.get("versions") or {}
    result = {
        "audio": job["audio"],
        "language": language,
        "word_timestamps": {"present": True, "reason": None},
        "segments": _segments(transcribed),
        "speakers": speakers,
        "settings_used": settings_used,
        "service": service,
        "timings_seconds": timings,
        "gpu": _card(),
    }
    path = Path(job["result_path"])
    path.write_text(json.dumps(result), encoding="utf-8")
    outbox.put(
        _message(
            "result",
            job_id=job_id,
            path=str(path),
            wall_seconds=timings["total"],
            peak_vram_gb=round(peak_used, 2),
        )
    )
    del duration


def _run_cohere(engine: Engine, job: dict[str, Any], outbox, stage) -> bool:
    """Cohere Transcribe's path (Phase 1 chapter 7, "Cohere Transcribe
    writes uploads", ADR 0035; service 0.13.0). Returns False, having
    written nothing, where the language found is one the model does not
    know and Whisper is to write the job instead.

    The prepared audio is cut into the same pieces as under Qwen3-ASR. Each
    goes to the Cohere Transcribe container and comes back as words with the
    model's own times and the piece's Sureness; a piece whose plain reading
    holds a Repeat of ten or more is read once more with the setting that
    forbids a run of word-parts from being written twice, and that reading
    stands. Nothing is caught, kept once or left out, and no Second reading
    is made. The lines are built as under Qwen3-ASR, a sentence end starting
    a new one only once the line holds twelve words, and the diarizer runs
    over the whole file.

    The model does not say which language it heard. Where the job names one
    it is told it. Where it does not, Whisper's three windows say (the
    service's own detection, as on the Whisper path), Whisper is let go
    again before the first piece is read, and the model is told the winner,
    or nothing where the windows found the file mixed. Where the file is
    Spanish or English each line's language is the count of its small words.
    """
    import whisperx

    from service import cohere_client, recognising

    job_id = job["job_id"]
    request = job["request"]
    timings: dict[str, float] = {}
    started = time.monotonic()
    revision = engine.settings.get("cohere_revision")

    stage("loading model")
    health = cohere_client.health()
    if health is None:
        raise RecogniserDown("the cohere container is not answering")
    audio = whisperx.load_audio(job["audio_path"])
    duration = len(audio) / SAMPLE_RATE
    peak_used, _ = _vram()

    # The language -----------------------------------------------------------

    requested = request.get("language") or ""
    detection = None
    detect_seconds = None
    if not requested:
        at = time.monotonic()
        engine.pipeline_for(request["model"])
        windows = engine.detect(audio, duration)
        detection = combine(windows)
        detect_seconds = round(time.monotonic() - at, 3)
        peak_used = max(peak_used, _vram()[0])
        outbox.put(
            _message(
                "detected",
                job_id=job_id,
                seconds=detect_seconds,
                windows=len(windows),
                language=detection.detected,
                mixed=detection.mixed,
            )
        )
        if detection.detected not in recognising.COHERE_LANGUAGES:
            # Whisper's, with its model still loaded for it.
            return False
        # Never held across the reading: the two would share the card.
        engine.unload_whisper()
    outbox.put(_message("loaded", model="cohere-transcribe", revision=revision))
    timings["load"] = round(time.monotonic() - started, 3)

    told = requested or (
        None if detection is None or detection.mixed else detection.detected
    )
    # The count of small words tells Spanish from English and no other pair:
    # it is used where nothing but those two was found.
    heard = {requested} if requested else {detection.detected}
    if detection is not None:
        from service.detection import MIXED_PROBABILITY

        heard |= {
            window.language
            for window in detection.windows
            if window.probability >= MIXED_PROBABILITY
        }
    counted = not requested and heard <= {"en", "es"}
    winner = requested or detection.detected

    # Recognise, piece by piece ----------------------------------------------

    stage("transcribing", 0.0)
    at = time.monotonic()
    pieces = recognising.cut_points(audio)
    words: list[recognising.Word] = []
    read_again = 0
    repeats_kept = 0
    untimed_pieces = 0
    unsure: set[int] = set()
    sureness: list[float | None] = []

    def read(samples, again: bool) -> dict[str, Any]:
        return cohere_client.recognise(
            recognising.wav_bytes(samples),
            timeout=_recogniser_timeout(len(samples) / SAMPLE_RATE),
            language=told,
            again=again,
        )

    for index, (a, b) in enumerate(pieces):
        samples = audio[a:b]
        answer: dict[str, Any] = {"words": [], "sureness": None}
        if len(samples) >= recognising.COHERE_SHORTEST_PIECE_SECONDS * SAMPLE_RATE:
            try:
                answer = read(samples, False)
                looped = recognising.loops(
                    [str(item.get("text") or "") for item in answer.get("words") or []]
                )
                if looped:
                    # Read once more, and that reading stands whatever it
                    # holds: what is left of a loop stays as written.
                    answer = read(samples, True)
                    read_again += 1
                    repeats_kept += recognising.loops(
                        [
                            str(item.get("text") or "")
                            for item in answer.get("words") or []
                        ]
                    )
            except (OSError, ValueError) as exc:
                raise RecogniserDown("the cohere container failed on a piece") from exc
        words += recognising.words_of(answer.get("words") or [], a / SAMPLE_RATE, index)
        mean = answer.get("sureness")
        sureness.append(mean)
        if mean is not None and float(mean) < recognising.UNSURE_BELOW:
            unsure.add(index)
        if answer.get("untimed"):
            untimed_pieces += 1
        stage("transcribing", round((index + 1) / len(pieces) * 100.0, 1))
    timings["transcribe"] = round(time.monotonic() - at, 3)
    peak_used = max(peak_used, _vram()[0])

    # The words counted before anything else touches them.
    written = len(words)
    words_unsure = sum(1 for word in words if word.piece in unsure)
    by_piece: dict[int, list[str]] = {}
    for word in words:
        by_piece.setdefault(word.piece, []).append(recognising.token(word.text))
    repeated = 0
    for tokens in by_piece.values():
        tokens = [one for one in tokens if one]
        for _, length, times in recognising.repeats(tokens):
            repeated += length * (times - 1)

    # The model's own times stand. A word it gave none (a piece it could not
    # time, never met in the trial) is spanned as an aligner's would be.
    words, untimed = recognising.span_unlengthed(words)
    transcribed: dict[str, Any] = {
        "segments": recognising.lines_of(
            words, {}, sentence_least_words=recognising.SENTENCE_LEAST_WORDS
        )
    }
    timings["align"] = 0.0

    # Diarize -----------------------------------------------------------------

    transcribed, speakers, diarizer_used, timings["diarize"] = _diarize(
        engine, job, audio, transcribed, stage
    )
    speakers_filled = 0
    if request.get("diarize"):
        transcribed["segments"] = recognising.split_at_speakers(transcribed["segments"])
        transcribed["segments"], speakers_filled = recognising.fill_speakers(
            transcribed["segments"]
        )
    peak_used = max(peak_used, _vram()[0])

    # Each line's language ----------------------------------------------------

    segments = transcribed["segments"]
    if counted:
        codes = recognising.line_languages(segments, otherwise=winner)
    else:
        codes = [winner] * len(segments)
    segments = [
        {**segment, "language": code}
        for segment, code in zip(segments, codes, strict=True)
    ]
    transcribed["segments"] = segments
    # The shares and the mixed finding from the lines' own seconds: a piece
    # holds both languages of a conversation that moves between them, and a
    # count by whole pieces would lose the lesser one. The pieces are still
    # listed, each under the language most of it carries.
    language = recognising.language_part(
        [
            {
                "seconds": max(0.0, float(one["end"]) - float(one["start"])),
                "language": one["language"],
            }
            for one in segments
        ],
        requested,
    )
    language["pieces"] = recognising.pieces_by_language(pieces, segments, winner)
    if not language["detected"]:
        # No line at all: the language named or found still stands.
        language["detected"] = winner
    if detection is not None:
        language["windows"] = [
            {
                "offset_seconds": window.offset_seconds,
                "language": window.language,
                "probability": round(window.probability, 4),
            }
            for window in detection.windows
        ]
        if not counted:
            language["mixed"] = bool(detection.mixed)

    # The result --------------------------------------------------------------

    stage("finishing")
    timings["queued"] = job.get("queued_seconds", 0.0)
    timings["total"] = round(time.monotonic() - started, 3)
    used = diarizer_used or {}
    known = [float(one) for one in sureness if one is not None]
    settings_used = {
        "task": request.get("task", "transcribe"),
        "task_run": "transcribe",
        "task_reason": "requested",
        "language": language["detected"],
        # What the model was told, and how it was found where the job named
        # none: Whisper's three windows, in so many seconds.
        "language_told": told or None,
        "language_found_by": "request" if requested else "whisper_windows",
        "language_detect_seconds": detect_seconds,
        "line_languages": "small_words" if counted else "one",
        # The model that wrote the words; the Whisper model the request named
        # is validated and, where the language had to be found, used for
        # that alone.
        "model": "cohere-transcribe-2.0",
        "model_revision": revision,
        "model_note": (
            f"the request named the whisper model {request.get('model', '')}, "
            "which the cohere-transcribe recogniser uses only to find the "
            "language where the request names none"
        ),
        "recogniser": "cohere-transcribe",
        "recogniser_version": revision,
        "piece_seconds": recognising.PIECE_SECONDS,
        "pieces": len(pieces),
        "sentence_least_words": recognising.SENTENCE_LEAST_WORDS,
        # No aligner: the times are the model's own, and none is spanned
        # unless a piece could not be timed at all.
        "words_unlengthed": 0,
        "words_untimed": untimed,
        "pieces_untimed": untimed_pieces,
        "speakers_filled": speakers_filled,
        # What ADR 0035 has every such Run report. None acts on anything.
        "pieces_read_again": read_again,
        "repeats_ten_or_more": repeats_kept,
        "words_written": written,
        "words_unsure": words_unsure,
        "pieces_unsure": len(unsure),
        "unsure_below": recognising.UNSURE_BELOW,
        "sureness_mean": round(sum(known) / len(known), 4) if known else None,
        "repeat_share": round(repeated / written, 4) if written else 0.0,
        "repeats_caught": False,
        "second_reading": False,
        "compute_type": health.get("dtype") or "bfloat16",
        "diarize": bool(request.get("diarize")),
        "diarizer": used.get("name") if used else None,
        "diarizer_version": used.get("revision") if used else None,
        "diarizer_nemo": used.get("nemo") or None,
        "speakers": request.get("speakers"),
        # The model takes no list of names and no context.
        "vocabulary_terms_given": len(request.get("vocabulary") or []),
        "vocabulary_terms_used": 0,
        "context_given": bool(request.get("context")),
        "prompt_tokens": 0,
        "return_speaker_embeddings": bool(request.get("return_speaker_embeddings")),
        "fit_words_over_whole": False,
    }
    service = _service()
    service["cohere"] = health.get("versions") or {}
    result = {
        "audio": job["audio"],
        "language": language,
        "word_timestamps": {"present": True, "reason": None},
        "segments": _segments(transcribed),
        "speakers": speakers,
        "settings_used": settings_used,
        "service": service,
        "timings_seconds": timings,
        "gpu": _card(),
    }
    if request.get("side_levels"):
        # For a Consumer that holds both Sides of a call (service 0.13.0).
        result["levels"] = recognising.levels(audio)
    path = Path(job["result_path"])
    path.write_text(json.dumps(result), encoding="utf-8")
    outbox.put(
        _message(
            "result",
            job_id=job_id,
            path=str(path),
            wall_seconds=timings["total"],
            peak_vram_gb=round(peak_used, 2),
        )
    )
    return True


# The model that checks a Second reading: the one the trial of 2026-12-18
# drew its line with. Both Whisper models are on every server (models.yaml);
# the job's own model stands in on a copy of the service that lacks this one.
SECOND_READING_MODEL = "large-v3"


def _second_reading(
    engine: Engine,
    request: dict[str, Any],
    audio,
    pieces: list[tuple[int, int]],
    words: list,
    rows: list[dict[str, Any]],
    read,
    stage,
) -> tuple[list, dict[str, Any], float]:
    """The Second reading's two models, for `recognising.second_reading`,
    which holds the rule: the recogniser container reads each cut, and
    Whisper, loaded here only when a piece is worth checking, reads that
    piece once. Whisper is let go again before the diarizer runs, so the
    two recognisers share the card only while the few pieces are checked
    (the ledger's GPU 1 row). Returns the words, the counts and the most
    video memory seen."""
    from service import recognising, submission

    at = time.monotonic()
    # Only a model that is on disk: the service never fetches at run time.
    on_disk = engine.settings.get("model_folders") or {}
    model = SECOND_READING_MODEL
    if model not in on_disk:
        model = request["model"]
    # One language for the checking model: the one asked for, else the one
    # most of the first reading was heard in; left to Whisper to hear where
    # it knows neither.
    heard = recognising.language_part(rows, request.get("language"))["detected"]
    language = heard if heard in submission.WHISPER_LANGUAGES else None
    peak = 0.0
    loaded: list[str] = []

    def read_other(samples, index: int) -> str:
        nonlocal peak
        pipeline = engine.pipeline_for(model)
        if not loaded:
            # The same vocabulary and context the first reading was given,
            # fitted to this model's own prompt.
            given = build_prompt(
                request.get("context") or "",
                list(request.get("vocabulary") or []),
                _counter(pipeline),
            )
            pipeline.options = with_prompt(pipeline.options, given.text or None)
            loaded.append(model)
        transcribed = pipeline.transcribe(
            samples,
            batch_size=engine.settings["batch_size"],
            language=language,
            task="transcribe",
        )
        peak = max(peak, _vram()[0])
        return " ".join(
            str(segment.get("text") or "") for segment in transcribed["segments"]
        )

    def progress(done: int, of: int) -> None:
        stage("transcribing", round(90.0 + done / of * 10.0, 1))

    try:
        words, counts = recognising.second_reading(
            audio, pieces, words, rows, read, read_other, progress=progress
        )
    finally:
        # Never held across the diarizer, nor into the next job.
        engine.unload_whisper()
    # Which model checked, and its pin; nothing where no piece was worth
    # checking and Whisper was never loaded.
    counts["second_reading_model"] = loaded[0] if loaded else None
    counts["second_reading_model_revision"] = (
        (engine.settings.get("model_revisions") or {}).get(model) if loaded else None
    )
    counts["second_reading_seconds"] = round(time.monotonic() - at, 3)
    stage("transcribing", 100.0)
    return words, counts, peak


def _recogniser_timeout(piece_seconds: float) -> float:
    """Generous: a 45-second piece takes a second or two once the models
    are loaded, and the first piece after a container start loads them."""
    return 300.0 + 4.0 * piece_seconds


def _run_diarize_only(engine: Engine, job: dict[str, Any], outbox, stage) -> None:
    """The diarize-only task (service 0.4.0): who spoke when over the whole
    file, and no words.

    A Consumer that transcribed a file in pieces while it was being recorded
    has one set of words and one set of speaker labels per piece; this pass
    gives it one set of speakers across the whole file, in a minute, without
    transcribing the words again. Nemotron answers from the diarizer
    container as for a transcription with speakers. The result has the
    result's shape with no segments and, under `speakers`, the `turns`.
    """
    job_id = job["job_id"]
    request = job["request"]
    started = time.monotonic()
    stage("diarizing")
    at = time.monotonic()
    peak_used, _ = _vram()
    from service import diarizer_client

    answer = diarizer_client.diarize(
        Path(job["audio_path"]), timeout=_diarizer_timeout(job)
    )
    spans = _spans_frame(answer.get("spans") or [])
    diarizer_used = {
        "name": "nemotron",
        "model": (answer.get("model") or {}).get("name", ""),
        "revision": (answer.get("model") or {}).get("revision", "")
        or engine.settings.get("diarizer_revision")
        or "",
        "nemo": (answer.get("model") or {}).get("nemo", ""),
    }
    peak_used = max(peak_used, _vram()[0])
    turns = sorted(
        (
            {
                "start": round(float(row["start"]), 3),
                "end": round(float(row["end"]), 3),
                "speaker": str(row["speaker"]),
            }
            for _, row in spans.iterrows()
        ),
        key=lambda one: (one["start"], one["end"]),
    )
    labels = sorted({one["speaker"] for one in turns})
    seconds = round(time.monotonic() - at, 3)

    stage("finishing")
    total = round(time.monotonic() - started, 3)
    result = {
        "audio": job["audio"],
        "language": {
            "requested": request.get("language") or "",
            "detected": "",
            "probability": None,
            "windows": [],
            "combined": {},
            "mixed": False,
        },
        "word_timestamps": {"present": False, "reason": "diarize_only"},
        "segments": [],
        "speakers": {"labels": labels, "turns": turns},
        "settings_used": {
            "task": "diarize",
            "task_run": "diarize",
            "task_reason": "requested",
            "language": request.get("language") or "",
            "model": request.get("model", ""),
            "model_revision": engine.settings["model_revisions"].get(
                request.get("model", "")
            ),
            "diarize": True,
            "speakers": request.get("speakers") or {},
            "diarizer": diarizer_used.get("name"),
            "diarizer_version": diarizer_used.get("revision")
            or engine.settings.get("diarizer_revision")
            or "",
            "diarizer_nemo": diarizer_used.get("nemo") or None,
            "return_speaker_embeddings": False,
        },
        "service": _service(),
        "timings_seconds": {
            "queued": job.get("queued_seconds", 0.0),
            "load": 0.0,
            "transcribe": 0.0,
            "align": 0.0,
            "diarize": seconds,
            "total": total,
        },
        "gpu": _card(),
    }
    path = Path(job["result_path"])
    path.write_text(json.dumps(result), encoding="utf-8")
    outbox.put(
        _message(
            "result",
            job_id=job_id,
            path=str(path),
            wall_seconds=total,
            peak_vram_gb=round(peak_used, 2),
        )
    )


def with_prompt(options, text: str | None):
    """The transcription options with the vocabulary prompt set (v1.141.1),
    or cleared when the text is None (service 0.7.1).

    faster-whisper 1.2 made TranscriptionOptions a dataclass; before it the
    options were a NamedTuple with `_replace`. The first service called
    `_replace`, and from the pins release (v1.135.0) every job that carried a
    vocabulary or a context failed as internal while a job without one ran,
    which hid it for five days. Both shapes are taken here, and the
    self-test proves the shape at bring-up.
    """
    if dataclasses.is_dataclass(options):
        return dataclasses.replace(options, initial_prompt=text)
    if hasattr(options, "_replace"):
        return options._replace(initial_prompt=text)
    raise TypeError("the transcription options take no prompt the service can set")


def _counter(pipeline):
    """Count tokens the way the model does, so the prompt cap is the real one."""

    def count(text: str) -> int:
        try:
            return len(pipeline.tokenizer.encode(text))
        except Exception:  # noqa: BLE001 - a rough count beats no prompt at all
            return len(text.split())

    return count


def _segments(transcribed: dict[str, Any]) -> list[dict[str, Any]]:
    segments = []
    for segment in transcribed.get("segments", []):
        one: dict[str, Any] = {
            "start": segment.get("start"),
            "end": segment.get("end"),
            "text": (segment.get("text") or "").strip(),
        }
        if segment.get("speaker"):
            one["speaker"] = segment["speaker"]
        if segment.get("language"):
            # Each piece's own language under Qwen3-ASR (ADR 0025).
            one["language"] = segment["language"]
        if segment.get("doubt"):
            # The catch's marks on a marked line (service 0.10.0).
            one["doubt"] = segment["doubt"]
        words = segment.get("words")
        if words:
            one["words"] = [
                {
                    key: word[key]
                    for key in ("word", "start", "end", "score", "speaker")
                    if key in word
                }
                for word in words
            ]
        segments.append(one)
    return segments


def _language_part(request, detection, decision) -> dict[str, Any]:
    part: dict[str, Any] = {
        "requested": request.get("language") or "",
        "detected": decision.language,
        "probability": None,
        "windows": [],
        "combined": {},
        "mixed": False,
    }
    if detection is not None:
        part["detected"] = detection.detected
        part["probability"] = round(detection.probability, 4)
        part["windows"] = [
            {
                "offset_seconds": window.offset_seconds,
                "language": window.language,
                "probability": round(window.probability, 4),
            }
            for window in detection.windows
        ]
        part["combined"] = {
            language: round(total, 4) for language, total in detection.combined.items()
        }
        part["mixed"] = detection.mixed
    return part


def _spans_frame(spans: list[dict[str, Any]]):
    """The diarizer container's spans in the shape whisperx's word assignment
    reads: a table of start, end, speaker."""
    import pandas

    return pandas.DataFrame(
        [
            {
                "start": float(one["start"]),
                "end": float(one["end"]),
                "speaker": str(one["speaker"]),
            }
            for one in spans
        ],
        columns=["start", "end", "speaker"],
    )


def _diarizer_timeout(job: dict[str, Any]) -> float:
    """Generous: the model runs a minute of audio in well under a second, so
    ten minutes plus a minute per hour of audio is far from the mark."""
    seconds = float((job.get("audio") or {}).get("duration_seconds", 0.0) or 0.0)
    hours = seconds / 3600
    return 600.0 + 60.0 * hours


def _settings_used(
    engine, request, decision, prompt, diarizer_used=None
) -> dict[str, Any]:
    used = diarizer_used or {}
    return {
        "task": request.get("task", "transcribe"),
        "task_run": decision.task_run,
        "task_reason": decision.task_reason,
        "language": decision.language,
        "model": request["model"],
        "model_revision": engine.settings["model_revisions"].get(request["model"]),
        "compute_type": "float16",
        "batch_size": engine.settings["batch_size"],
        "vad": {
            "method": "pyannote",
            "onset": engine.settings["vad_onset"],
            "offset": engine.settings["vad_offset"],
            "chunk_seconds": 30,
        },
        "diarize": bool(request.get("diarize")),
        # Which model wrote the words (ADR 0025): this path is Whisper's.
        "recogniser": "whisper",
        # Which model told the voices apart (Phase 5 chapter 4), and its pin.
        "diarizer": used.get("name") if used else None,
        "diarizer_version": used.get("revision") if used else None,
        "diarizer_nemo": used.get("nemo") or None,
        "speakers": request.get("speakers"),
        "vocabulary_terms_given": len(request.get("vocabulary") or []),
        "vocabulary_terms_used": prompt.vocabulary_terms_used,
        "context_given": bool(request.get("context")),
        "prompt_tokens": prompt.prompt_tokens,
        "return_speaker_embeddings": bool(request.get("return_speaker_embeddings")),
        "fit_words_over_whole": bool(request.get("fit_words_over_whole")),
    }


def _service() -> dict[str, Any]:
    from service.pins import versions

    return {
        "version": SERVICE_VERSION,
        "api_version": API_VERSION,
        "pins": versions(),
    }

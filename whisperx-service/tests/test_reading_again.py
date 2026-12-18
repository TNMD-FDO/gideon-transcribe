"""Second reading (Phase 1 chapter 7; service 0.11.0), where the two models
meet: the Qwen3-ASR path run whole with stand-ins for whisperx, the
recogniser container and the card, because no test machine has a card. The
rule itself is tested on its own in test_recognising.py."""

import dataclasses
import json
import queue
import sys
import types

import numpy as np
import pytest
from service import errors, model_process, recogniser_client

RATE = 16000
FEW = "yes sir"
MANY = "he said step out of the car and keep your hands up"


@dataclasses.dataclass
class Options:
    initial_prompt: str | None = None


class Whisper:
    """The pipeline whisperx hands back, as far as the check uses it."""

    def __init__(self, heard: str):
        self.heard = heard
        self.options = Options()
        self.asked: list[dict] = []
        self.tokenizer = types.SimpleNamespace(encode=lambda text: text.split())

    def transcribe(self, samples, batch_size, language, task):
        self.asked.append(
            {
                "seconds": round(len(samples) / RATE),
                "batch_size": batch_size,
                "language": language,
                "task": task,
                "prompt": self.options.initial_prompt,
            }
        )
        return {"segments": [{"text": self.heard}, {"text": self.heard}]}


@pytest.fixture
def run(monkeypatch, tmp_path):
    """A job of two loud pieces and a quiet one under Qwen3-ASR. The
    recogniser container writes two words of a whole piece and twelve of
    each shorter cut; Whisper hears what `heard` says."""
    rng = np.random.default_rng(3)
    audio = np.concatenate(
        [
            rng.standard_normal(90 * RATE) * 0.3,
            rng.standard_normal(30 * RATE) * 0.001,
        ]
    ).astype("float32")
    loads: list[tuple] = []
    sent: list[dict] = []
    state: dict = {"whisper": None, "heard": " ".join([MANY] * 2), "fail_at": None}

    def load_model(source, device, compute_type, vad_options):
        loads.append((source, device, compute_type))
        state["whisper"] = Whisper(state["heard"])
        return state["whisper"]

    fake = types.ModuleType("whisperx")
    fake.load_audio = lambda path: audio
    fake.load_model = load_model
    monkeypatch.setitem(sys.modules, "whisperx", fake)

    def recognise(wav, context, timeout, language=None):
        seconds = (len(wav) - 44) / 2 / RATE
        sent.append({"seconds": seconds, "context": context, "language": language})
        if state["fail_at"] is not None and len(sent) > state["fail_at"]:
            raise OSError("HTTP Error 500")
        text = FEW if seconds > 25 else MANY
        return {
            "language": "English",
            "words": [
                {"text": one, "start": at * 0.5, "end": at * 0.5 + 0.3}
                for at, one in enumerate(text.split())
            ],
        }

    monkeypatch.setattr(recogniser_client, "recognise", recognise)
    monkeypatch.setattr(
        recogniser_client,
        "health",
        lambda: {"attention": "sdpa", "versions": {"qwen-asr": "1.0"}},
    )
    monkeypatch.setattr(model_process, "_vram", lambda: (0.0, 0.0))
    monkeypatch.setattr(model_process, "_card", lambda: {"uuid": None, "name": None})

    engine = model_process.Engine(
        {
            "batch_size": 16,
            "vad_onset": 0.5,
            "vad_offset": 0.363,
            "model_folders": {"large-v3": "/models/large-v3"},
            "model_revisions": {"large-v3": "edaa852", "large-v3-turbo": "0a363e9"},
            "recogniser_revisions": {"asr": "asr-pin", "aligner": "aligner-pin"},
        }
    )

    def go(**request):
        job = {
            "job_id": "j1",
            "audio_path": str(tmp_path / "j1.wav"),
            "result_path": str(tmp_path / "j1.json"),
            "audio": {"duration_seconds": 120.0},
            "request": {
                "task": "transcribe",
                "recogniser": "qwen3-asr",
                "model": "large-v3-turbo",
                "language": "",
                "diarize": False,
                "vocabulary": ["Whitfield"],
                "context": "A traffic stop.",
                **request,
            },
        }
        outbox = queue.Queue()
        stages: list[tuple] = []

        def stage(name, percent=None):
            stages.append((name, percent))

        model_process._run_qwen(engine, job, outbox, stage)
        result = json.loads((tmp_path / "j1.json").read_text(encoding="utf-8"))
        return result, stages

    return types.SimpleNamespace(
        go=go, loads=loads, sent=sent, state=state, engine=engine
    )


def words_of(result) -> list[str]:
    return [word["word"] for line in result["segments"] for word in line["words"]]


def test_a_job_that_does_not_ask_is_read_once_and_loads_no_whisper(run):
    result, stages = run.go()
    used = result["settings_used"]
    assert used["second_reading"] is False
    assert "pieces_recovered" not in used and "pieces_thin" not in used
    assert len(run.sent) == used["pieces"] == 3
    assert run.loads == []
    assert words_of(result) == FEW.split() * 3
    # The bar runs to the full hundred on the one reading, as before.
    assert stages[-2] == ("transcribing", 100.0)


def test_the_thin_pieces_are_read_again_and_kept_where_whisper_agrees(run):
    result, stages = run.go(second_reading=True)
    used = result["settings_used"]
    # Two loud pieces of two words each are thin; the quiet one is not.
    assert used["second_reading"] is True
    assert used["pieces_thin"] == 2 and used["pieces_read_again"] == 2
    assert used["pieces_checked"] == 2 and used["pieces_recovered"] == 2
    assert used["second_reading_stopped"] is False
    cuts = [one for one in run.sent[3:]]
    assert 6 <= len(cuts) <= 8 and all(5 <= one["seconds"] <= 25 for one in cuts)
    assert used["words_recovered"] == len(MANY.split()) * len(cuts) - 4
    # Every cut carried the first reading's own context and vocabulary.
    assert {one["context"] for one in run.sent} == {run.sent[0]["context"]}
    assert "Whitfield" in run.sent[0]["context"]

    # Whisper: the model the line was drawn with, from its pinned folder,
    # loaded once, given the same names, asked for each whole piece in the
    # language the first reading heard, and let go before the diarizer.
    assert run.loads == [("/models/large-v3", "cuda", "float16")]
    assert used["second_reading_model"] == "large-v3"
    assert used["second_reading_model_revision"] == "edaa852"
    asked = run.state["whisper"].asked
    assert len(asked) == 2 and sum(one["seconds"] for one in asked) in (89, 90, 91)
    assert all(40 <= one["seconds"] <= 50 for one in asked)
    assert all(one["language"] == "en" and one["task"] == "transcribe" for one in asked)
    assert all("Whitfield" in one["prompt"] for one in asked)
    assert run.engine.pipeline is None and run.engine.model_name is None

    # The words: the cuts' for the two loud pieces, the first reading's for
    # the quiet one, in order on the whole file's clock.
    words = words_of(result)
    assert words == MANY.split() * len(cuts) + FEW.split()
    starts = [w["start"] for line in result["segments"] for w in line["words"]]
    assert starts == sorted(starts) and starts[-1] >= 85.0
    # The model that wrote every word is still Qwen3-ASR.
    assert used["recogniser"] == "qwen3-asr" and used["model"] == "qwen3-asr-1.7b"
    # The bar: nine tenths on the first reading, the rest on the second.
    percents = [percent for name, percent in stages if name == "transcribing"]
    assert percents[3] == 90.0 and percents[-1] == 100.0
    assert percents == sorted(percents)
    assert used["second_reading_seconds"] >= 0.0


def test_words_whisper_does_not_hear_leave_the_first_reading_standing(run):
    run.state["heard"] = "music"
    result, _ = run.go(second_reading=True)
    used = result["settings_used"]
    assert used["pieces_checked"] == 2 and used["pieces_recovered"] == 0
    assert used["words_recovered"] == 0
    assert words_of(result) == FEW.split() * 3
    assert run.engine.pipeline is None


def test_a_cut_the_recogniser_fails_on_ends_the_second_reading_not_the_job(run):
    # The three whole pieces are read, then the first cut fails.
    run.state["fail_at"] = 3
    result, stages = run.go(second_reading=True)
    used = result["settings_used"]
    assert used["second_reading_stopped"] is True
    assert used["pieces_recovered"] == 0 and used["second_reading_model"] is None
    assert words_of(result) == FEW.split() * 3
    assert run.loads == []
    assert stages[-1] == ("finishing", None)


def test_a_piece_the_recogniser_fails_on_fails_the_job_with_a_class_the_line_knows(
    run,
):
    run.state["fail_at"] = 1
    with pytest.raises(model_process.RecogniserDown) as told:
        run.go(second_reading=True)
    assert model_process._class_of(told.value) in errors.REASON_CLASSES
    assert model_process._class_of(told.value) == "recogniser_unavailable"


def test_a_file_of_a_few_milliseconds_is_not_sent_to_the_recogniser(run, monkeypatch):
    whisperx = sys.modules["whisperx"]
    monkeypatch.setattr(
        whisperx, "load_audio", lambda path: np.zeros(64, dtype="float32")
    )
    result, _ = run.go(second_reading=True)
    assert run.sent == [] and result["segments"] == []
    assert result["settings_used"]["pieces"] == 1


# Letting go of Whisper (service 0.11.1) ---------------------------------------
#
# On 2026-12-18 the WhisperX container still held 3.8 GB of the card after a
# Second reading had let its model go. whisperx loads some of its parts the
# first time they are used, and what they import keeps hold of the functions
# running at that moment: the first job to load Whisper never ended, as far
# as the card was concerned. Two guards, and each is tested here.


def test_whisperxs_late_parts_are_loaded_before_the_first_job_is_taken(monkeypatch):
    happened: list[str] = []
    monkeypatch.setattr(model_process, "_vram", lambda: (0.0, 0.0))
    monkeypatch.setattr(model_process, "_card", lambda: {"uuid": None, "name": None})
    monkeypatch.setattr(
        model_process, "_import_ahead", lambda: happened.append("parts loaded")
    )

    class Inbox:
        def get(self):
            happened.append("a job is taken")
            return None

    class Outbox:
        def put(self, message):
            happened.append(message["type"])

    model_process.run(Inbox(), Outbox(), {})
    # After "ready", so the service is not kept waiting; before any job, so
    # no job's own function is the one that is kept.
    assert happened == ["ready", "parts loaded", "a job is taken"]


def test_every_late_part_is_asked_for_and_one_that_fails_stops_nothing(monkeypatch):
    asked: list[str] = []

    def import_module(name):
        asked.append(name)
        if name == "whisperx.asr":
            raise ImportError("no such part")
        return types.ModuleType(name)

    monkeypatch.setattr(
        model_process,
        "importlib",
        types.SimpleNamespace(import_module=import_module),
    )
    model_process._import_ahead()
    assert asked == [
        "whisperx.alignment",
        "whisperx.asr",
        "whisperx.audio",
        "whisperx.diarize",
        "whisperx.log_utils",
    ]


def test_letting_go_asks_the_library_to_take_the_model_off_the_card():
    unloaded: list[str] = []

    def a_pipeline(unload):
        inner = types.SimpleNamespace(unload_model=unload)
        return types.SimpleNamespace(model=types.SimpleNamespace(model=inner))

    engine = model_process.Engine({})
    engine.pipeline = a_pipeline(lambda: unloaded.append("asked"))
    engine.model_name = "large-v3"
    engine.unload_whisper()
    assert unloaded == ["asked"]
    assert engine.pipeline is None and engine.model_name is None

    # Nothing held: nothing to ask, and nothing asked twice.
    engine.unload_whisper()
    assert unloaded == ["asked"]

    # A library that cannot, or will not, never fails the job that lets go.
    def refuses():
        raise RuntimeError("the card is busy")

    for held in (a_pipeline(refuses), types.SimpleNamespace(), Whisper("words")):
        engine.pipeline = held
        engine.unload_whisper()
        assert engine.pipeline is None

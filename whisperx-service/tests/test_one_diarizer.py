"""Service 0.9.0 (the app's ADR 0033): one diarizer, Nemotron, in its own
container. The step that gives the words their Speakers, and the
diarize-only pass, run here with stand-ins for whisperx and the container,
because no test machine has a card and these are the lines that changed."""

import json
import queue
import sys
import types
from pathlib import Path

import pytest
from service import diarizer_client, model_process

HERE = Path(__file__).resolve().parent.parent

SPANS = [
    {"start": 0.0, "end": 2.0, "speaker": "speaker_0"},
    {"start": 2.0, "end": 4.0, "speaker": "speaker_1"},
]
ANSWER = {
    "spans": SPANS,
    "model": {"name": "nemotron-3", "revision": "f667ed7", "nemo": "abc123"},
}


class Engine:
    settings = {"diarizer_revision": "pinned", "model_revisions": {"large-v3": "e"}}


@pytest.fixture
def stand_ins(monkeypatch):
    """whisperx's word assignment and the diarizer container, as they answer."""
    asked = []

    def assign(spans, transcribed, embeddings=None):
        asked.append(("assign", spans, embeddings))
        for segment, span in zip(transcribed["segments"], spans, strict=False):
            segment["speaker"] = span["speaker"]
        return transcribed

    fake = types.ModuleType("whisperx")
    fake.assign_word_speakers = assign
    monkeypatch.setitem(sys.modules, "whisperx", fake)

    def diarize(path, timeout):
        asked.append(("diarize", str(path), timeout))
        return ANSWER

    monkeypatch.setattr(diarizer_client, "diarize", diarize)
    # The table whisperx reads is pandas'; the spans themselves do here.
    monkeypatch.setattr(model_process, "_spans_frame", lambda spans: spans)
    return asked


def a_job(**request):
    return {
        "job_id": "j1",
        "audio_path": "/srv/state/audio/j1.wav",
        "audio": {"duration_seconds": 600.0},
        "request": {"model": "large-v3", **request},
    }


def test_a_job_without_speakers_asks_nobody(stand_ins):
    transcribed = {"segments": [{"text": "one"}]}
    out = model_process._diarize(Engine(), a_job(), None, transcribed, lambda s: None)
    assert out == (transcribed, {"labels": []}, {}, 0.0)
    assert stand_ins == []


def test_the_words_get_their_speakers_from_the_container(stand_ins):
    stages = []
    transcribed = {"segments": [{"text": "one"}, {"text": "two"}]}
    job = a_job(diarize=True, diarizer="nemotron")
    out, speakers, used, seconds = model_process._diarize(
        Engine(), job, None, transcribed, stages.append
    )
    assert stages == ["diarizing"]
    assert [one[0] for one in stand_ins] == ["diarize", "assign"]
    assert stand_ins[0][1].replace("\\", "/") == "/srv/state/audio/j1.wav"
    # No vectors are handed on, and none come back: there are none to have.
    assert stand_ins[1][2] is None
    assert speakers == {"labels": ["speaker_0", "speaker_1"]}
    assert used == {
        "name": "nemotron",
        "model": "nemotron-3",
        "revision": "f667ed7",
        "nemo": "abc123",
    }
    assert [segment["speaker"] for segment in out["segments"]] == [
        "speaker_0",
        "speaker_1",
    ]
    assert seconds >= 0.0


def test_a_job_stored_with_the_old_diarizer_is_run_by_nemotron_all_the_same(
    stand_ins,
):
    """A job that was already in the line when the service was upgraded: its
    stored request may still say pyannote. It is not failed; the one
    diarizer there is runs it, and the result says which did."""
    transcribed = {"segments": [{"text": "one"}]}
    job = a_job(diarize=True, diarizer="pyannote", speakers={"exactly": 2})
    _, speakers, used, _ = model_process._diarize(
        Engine(), job, None, transcribed, lambda s: None
    )
    assert used["name"] == "nemotron"
    assert speakers == {"labels": ["speaker_0"]}
    source = (HERE / "service" / "model_process.py").read_text(encoding="utf-8")
    # Every result names the diarizer that ran, not the one that was asked.
    assert 'request.get("diarizer"' not in source
    assert source.count('"diarizer": used.get("name") if used else None,') == 2


class Table(list):
    """The one thing the pass asks of pandas' table: its rows, numbered."""

    def iterrows(self):
        return enumerate(self)


@pytest.fixture
def whole_pass(monkeypatch, tmp_path):
    """The diarize-only pass with the container and the card stood in: the
    app asks for it when a recording made in the app has more than one
    stretch with speakers, to match the speakers across them."""
    asked = []

    def diarize(path, timeout):
        asked.append((str(path), timeout))
        # Out of order on purpose: the pass sorts the turns.
        return {**ANSWER, "spans": list(reversed(SPANS))}

    monkeypatch.setattr(diarizer_client, "diarize", diarize)
    monkeypatch.setattr(model_process, "_spans_frame", Table)
    # No test machine has a card: the two readings of it are stood in.
    monkeypatch.setattr(model_process, "_vram", lambda: (0.0, 0.0))
    monkeypatch.setattr(model_process, "_card", lambda: {"uuid": None, "name": None})

    def run(**request):
        job = a_job(task="diarize", diarize=True, **request)
        job["audio_path"] = str(tmp_path / "j1.wav")
        job["result_path"] = str(tmp_path / "j1.json")
        outbox = queue.Queue()
        stages = []
        model_process._run_diarize_only(Engine(), job, outbox, stages.append)
        result = json.loads((tmp_path / "j1.json").read_text(encoding="utf-8"))
        return result, stages, outbox.get_nowait(), asked

    return run


def test_the_whole_recording_pass_gives_the_turns_and_no_words(whole_pass):
    result, stages, message, asked = whole_pass(diarizer="nemotron")
    assert stages == ["diarizing", "finishing"]
    assert len(asked) == 1 and asked[0][0].endswith("j1.wav")
    assert result["segments"] == []
    assert result["word_timestamps"] == {"present": False, "reason": "diarize_only"}
    assert result["speakers"] == {
        "labels": ["speaker_0", "speaker_1"],
        "turns": [
            {"start": 0.0, "end": 2.0, "speaker": "speaker_0"},
            {"start": 2.0, "end": 4.0, "speaker": "speaker_1"},
        ],
    }
    used = result["settings_used"]
    assert used["task"] == "diarize" and used["diarize"] is True
    assert used["diarizer"] == "nemotron"
    assert used["diarizer_version"] == "f667ed7"
    assert used["diarizer_nemo"] == "abc123"
    assert used["return_speaker_embeddings"] is False
    assert "embeddings" not in result["speakers"]
    assert result["service"]["version"] == "0.10.0"
    assert message["type"] == "result" and message["job_id"] == "j1"
    assert message["path"].endswith("j1.json")


def test_the_whole_recording_pass_stored_with_the_old_diarizer_is_nemotrons(
    whole_pass,
):
    """As for a transcription: a pass already in the line at the upgrade is
    run by the one diarizer there is, and the result names it."""
    result, _, message, _ = whole_pass(diarizer="pyannote", speakers={"exactly": 2})
    assert result["settings_used"]["diarizer"] == "nemotron"
    assert result["speakers"]["labels"] == ["speaker_0", "speaker_1"]
    assert message["type"] == "result"


def test_a_diarize_task_goes_to_the_whole_recording_pass():
    source = (HERE / "service" / "model_process.py").read_text(encoding="utf-8")
    start = source.index("def _run_one(")
    body = source[start : source.index("\ndef ", start + 1)]
    assert "_run_diarize_only(engine, job, outbox, stage)" in body


def test_the_job_code_holds_nothing_of_pyannotes():
    source = (HERE / "service" / "model_process.py").read_text(encoding="utf-8")
    for gone in (
        "DiarizationPipeline",
        "HF_TOKEN_FILE",
        "num_speakers",
        "return_embeddings",
        "diarization_model",
    ):
        assert gone not in source, gone
    pull = (HERE / "service" / "pull.py").read_text(encoding="utf-8")
    for gone in ("HF_TOKEN_FILE", "_read_token", "token=", "_pull_diarization"):
        assert gone not in pull, gone
    models = (HERE / "models.yaml").read_text(encoding="utf-8")
    assert "\ndiarization:" not in models and "gated: true" not in models

"""Service 0.9.0 (the app's ADR 0033): one diarizer, Nemotron, in its own
container. The step that gives the words their Speakers, and the
diarize-only pass, run here with stand-ins for whisperx and the container,
because no test machine has a card and these are the lines that changed."""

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

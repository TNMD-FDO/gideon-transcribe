"""v1.274.0: the Status page's Transcription service card.

The drawing is docs/spec/mockups/phase-1-status-page-transcription-service.html
(Phase 1 chapter 14, the Status page). The rules checked here: the card is
named for what the program does and not after Whisper, which since ADR 0032
writes only a recording made in the app; a row says whether Qwen3-ASR, which
writes every upload, answers, and one says the same of Nemotron; a model
that does not answer says that uploads wait and then fail, which is what
the hand-over does (v1.163.1), and gives the command that shows why; the
page is told which Whisper model writes a recording made in the app and the
plain words for the service's stages; and the same page name stands on the
Installation page, in the Longest Recording help and in the fixed rules.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from core import jobs, panel, settings_store, whisperx
from core.models import User
from django.urls import reverse
from tests.helpers import signed_in

APP = Path(panel.__file__).resolve().parent.parent
ROOT = APP.parent
PASSWORD = "a-long-enough-password"


@pytest.fixture
def admin(db):
    who = User.objects.create_local_admin("it", PASSWORD)
    who.is_local = True
    who.admin_flag = True
    who.save()
    return who


def script() -> str:
    return (APP / "static" / "panel-status.js").read_text(encoding="utf-8")


def test_the_card_is_named_for_what_the_program_does():
    page = (APP / "templates" / "panel" / "status.html").read_text(encoding="utf-8")
    assert "<h2>Transcription service</h2>" in page
    assert "WhisperX" not in page
    assert "Receives every upload, keeps the line of waiting work" in page
    # The technical rows fold, and the fold is hidden until the service answers.
    assert '<details class="more-facts" id="service-more-fold" hidden>' in page
    assert "<summary>More about the service</summary>" in page
    assert '<dl id="service-more" class="kv kv-long"></dl>' in page
    # The Fast lane says which model it writes with.
    assert "writes the words with Whisper." in " ".join(page.split())
    # No row on the page is named after Whisper's wrapper either.
    assert "WhisperX" not in script()
    assert '["Transcription service", state.versions.service]' in script()


def test_a_row_says_whether_each_model_answers():
    text = script()
    # The three rows of the box on Transcription defaults (ADR 0032).
    # The Uploads line names whichever model the Panel's row holds (ADR
    # 0035, v1.320.0), so it is made as the page is drawn.
    assert [what for what, _, _ in panel.HOW_TRANSCRIBED[:2]] == [
        "Recordings made in the app",
        "Speakers",
    ]
    assert panel.UPLOADS_LINE.startswith("writes the words of a recording uploaded")
    assert 'return [("Uploads", name, says), *HOW_TRANSCRIBED]' in (
        Path(panel.__file__).read_text(encoding="utf-8")
    )
    assert '["Uploads", service.recognisers' in text
    assert "model(uploads.name, service.recognisers[uploads.key]," in text
    assert '["Recordings made in the app", whisper]' in text
    assert '["Speakers", service.diarizers' in text
    assert 'model("Nemotron", service.diarizers.nemotron,' in text
    # An older service says nothing of either, and the row says that.
    assert text.count('escape("not reported by this service version")') == 2


def test_a_model_that_does_not_answer_says_what_waits_and_how_to_look():
    text = script()
    # The hand-over is held for half an hour before it is a failure, so the
    # page does not say that uploads fail at once.
    for reason in (
        jobs.Reason.RECOGNISER_UNAVAILABLE,
        jobs.Reason.DIARIZER_UNAVAILABLE,
    ):
        assert "for half an hour" in jobs.Reason.MESSAGES[reason]
        assert reason in jobs.Reason.WAITING_WORDS
    assert (
        '"Uploads wait for it, and fail after half an hour.", uploads.container)'
        in text
    )
    assert (
        '"Uploads that ask for speakers wait for it, and fail after half an hour.", '
        '"diarizer")' in text
    )
    assert 'mark("danger", "not answering")' in text
    assert '<code>./transcribe logs " + escape(container) + "</code>' in text
    # The two names are the Compose services the command takes.
    compose = (ROOT / "whisperx-service" / "compose.yaml").read_text(encoding="utf-8")
    assert "\n  recogniser:" in compose and "\n  diarizer:" in compose
    assert "\n  cohere:" in compose


def test_the_plain_rows_and_the_fold():
    text = script()
    for name in ("Waiting", "Working on now", "Card memory", "Last failure"):
        assert f'["{name}", ' in text, name
    for name in (
        "Version",
        "Running for",
        "Graphics card",
        "Whisper model held",
        "Measured speed",
        "Allowed to use it",
    ):
        assert f'["{name}", ' in text, name
    # The old names are gone from both cards.
    for gone in ('"Model loaded"', '"VRAM"', '"GPU"', '"In line"', '"Running now"'):
        assert gone not in text, gone
    assert '"Consumers"' not in text and "job(s)" not in text.split("media")[0]
    # The line is counted in the Queue's own word, since a call with two
    # Sides is two in the line and one recording.
    assert '" in the line"' in text and "recordings," not in text


@pytest.mark.django_db
def test_the_page_is_told_the_live_model_and_the_stage_words(
    admin, client, monkeypatch
):
    monkeypatch.setenv("COMPOSE_PROFILES", "transcription")
    monkeypatch.setattr(whisperx, "is_alive", lambda lane="": True)
    monkeypatch.setattr(
        whisperx,
        "status",
        lambda lane="", timeout=None: {
            "recognisers": {"whisper": True, "qwen3-asr": False},
            "diarizers": {"nemotron": True, "voices": True},
            "queue": {"length": 2, "audio_minutes": 41},
        },
    )
    signed_in(client, admin)
    told = client.get(reverse("panel-status-lines")).json()
    assert told["live_model"] == settings_store.get("model") == "large-v3-turbo"
    assert told["steps"] == {
        "loading model": "loading the model",
        "transcribing": "transcribing",
        "aligning": "aligning words",
        "diarizing": "separating speakers",
        "finishing": "finishing",
    }
    # What the service says of its models reaches the page whole.
    assert told["service"]["up"] is True
    assert told["service"]["recognisers"]["qwen3-asr"] is False
    assert told["service"]["diarizers"]["nemotron"] is True


@pytest.mark.django_db
def test_the_same_name_on_the_other_pages(admin, client, monkeypatch):
    monkeypatch.setattr(whisperx, "status", lambda lane="", timeout=None: {})
    signed_in(client, admin)
    page = client.get(reverse("panel-installation")).content.decode()
    # From v1.281.0 the service's rows stand in a card headed Transcription,
    # where "Transcription service" on each row would say the heading again.
    assert "<h2>Transcription</h2>" in page
    for name in ("Service address", "Graphics card", "Transcription service token"):
        assert f"<dt>{name}</dt>" in page, name
    assert "WhisperX" not in page
    assert "Eight hours is the most the transcription service takes" in (
        settings_store.definition("longest_recording_minutes").what_it_does
    )
    assert any(
        rule.startswith("The transcription service's own settings")
        for rule in panel.FIXED_RULES
    )
    assert not any("WhisperX" in rule for rule in panel.FIXED_RULES)


def test_the_documents_say_the_same():
    glossary = (ROOT / "CONTEXT.md").read_text(encoding="utf-8")
    entry = glossary.split("**WhisperX service**:", 1)[1].split("\n\n", 1)[0]
    assert 'On a page it reads "Transcription service" (v1.274.0)' in entry
    assert "keep the name WhisperX service" in entry
    spec = (ROOT / "docs" / "spec" / "SPEC-PHASE-1.md").read_text(encoding="utf-8")
    panel_chapter = spec.split("## 14. Admin panel", 1)[1].split("\n## 15. ", 1)[0]
    assert "| Transcription service | The WhisperX service's status endpoint" in (
        panel_chapter
    )
    assert "phase-1-status-page-transcription-service.html" in panel_chapter
    assert (
        ROOT / "docs/spec/mockups/phase-1-status-page-transcription-service.html"
    ).is_file()
    guide = (ROOT / "docs" / "admin-guide.md").read_text(encoding="utf-8")
    assert '**Transcription service** (headed "WhisperX service" until v1.274.0' in (
        guide
    )
    assert "`./transcribe logs recogniser`" in guide

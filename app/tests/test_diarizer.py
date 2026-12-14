"""Phase 5 chapter 4, The diarizer (as ADR 0032 changed it).

The rules checked here: voices are always told apart by Nemotron and there
is no Diarizer setting; every job carries it; no speaker-count hint and no
stretch embeddings are sent; from v1.271.0 the Upload page and Bulk
transcription offer no hint and none is kept from a submitted batch; the
Details tab and the exports say which model told the voices apart.
"""

from __future__ import annotations

import pytest
from core import exports, pages, queue, settings_store, uploads, whisperx
from core.jobs import Job, Run
from core.models import LoginSession, User
from core.recordings import Batch, MediaState, Recording, Side
from django.urls import reverse

PASSWORD = "a-long-enough-password"


@pytest.fixture
def person(db):
    return User.objects.create_local_admin("asker", PASSWORD)


def a_run(person, **fields) -> Run:
    recording = Recording.objects.create(
        batch=Batch.objects.create(user=person),
        user=person,
        title="a stop",
        original_filename="a-stop.mp4",
        media_state=MediaState.READY,
        diarize=True,
        **fields,
    )
    side = Side.objects.create(recording=recording, number=1)
    job = Job.objects.create(recording=recording, batch=recording.batch)
    return Run.objects.create(job=job, side=side)


@pytest.mark.django_db
def test_voices_are_always_nemotrons_and_no_hint_is_sent(person):
    assert settings_store.diarizer() == "nemotron"
    # Diarizer is no longer a setting (ADR 0032).
    with pytest.raises(KeyError):
        settings_store.definition("diarizer")
    run = a_run(person, speakers_exactly=3)
    asked = queue.request_for(run)
    assert asked["diarizer"] == "nemotron"
    # Nemotron counts the voices itself and returns no embeddings: neither
    # is asked for, whatever the Recording's old hint says.
    assert "speakers" not in asked
    assert asked["return_speaker_embeddings"] is False


@pytest.mark.django_db
def test_the_pages_offer_no_speaker_hint_and_say_the_app_counts(
    client, person, monkeypatch
):
    monkeypatch.setattr(whisperx, "is_alive", lambda *a, **k: True)
    monkeypatch.setattr(uploads, "free_disk_bytes", lambda: 10**15)
    client.force_login(person)
    LoginSession.objects.create(user=person, session_key=client.session.session_key)
    for name in ("upload", "bulk"):
        page = client.get(reverse(name), follow=True).content.decode()
        assert 'id="diarize"' in page, name
        # The field that stood greyed under the ticks is gone (v1.271.0, the
        # drawing phase-1-upload-page-without-the-speaker-hint.html).
        assert 'id="hint"' not in page and 'id="hint-wrap"' not in page, name
        assert "the hint is not used" not in page, name
        # The help behind the question mark says what the hint used to.
        assert "The app counts the voices itself, up to eight." in page, name


def test_a_hint_sent_all_the_same_is_not_kept():
    # An old page still open in a browser may send one; nothing reads it.
    asked = {"diarize": True, "speakers": {"exactly": 3}}
    kept = pages._settings_from({"settings": asked}, {})
    assert kept["diarize"] is True
    assert "speakers_exactly" not in kept and "speakers_between" not in kept
    kept = pages._settings_from({}, {"diarize": True, "speakers": {"between": [2, 4]}})
    assert "speakers_exactly" not in kept and "speakers_between" not in kept


def test_the_status_page_names_the_one_diarizer_and_no_message_offers_another():
    """v1.272.0, the drawing phase-1-status-page-one-speaker-tool.html."""
    from pathlib import Path

    from core.jobs import Reason

    static = Path(pages.__file__).resolve().parent.parent / "static"
    status = (static / "panel-status.js").read_text(encoding="utf-8")
    # From v1.274.0 the row is named Speakers, as on Transcription defaults
    # (the drawing phase-1-status-page-transcription-service.html).
    assert '["Speakers", service.diarizers' in status
    assert 'model("Nemotron", service.diarizers.nemotron,' in status
    assert "Diarizers" not in status and "pyannote " not in status
    assert "Hugging Face" not in status
    # There is no other recogniser or diarizer to choose (ADR 0032).
    for reason in (Reason.RECOGNISER_UNAVAILABLE, Reason.DIARIZER_UNAVAILABLE):
        words = Reason.MESSAGES[reason]
        assert "choose" not in words, words
        assert words.endswith("Check that its container is running."), words


def test_the_scripts_carry_no_hint():
    from pathlib import Path

    static = Path(pages.__file__).resolve().parent.parent / "static"
    card = (static / "upload-settings.js").read_text(encoding="utf-8")
    assert "hint-a" not in card and "speakers:" not in card
    # The narrow window's table of single files, and Bulk's one line.
    assert '"told apart" : "not separated"' in (static / "upload.js").read_text(
        encoding="utf-8"
    )
    assert "the app decides" not in (static / "upload.js").read_text(encoding="utf-8")
    assert "exactly" not in (static / "bulk.js").read_text(encoding="utf-8")


def test_the_words_for_which_diarizer_ran():
    assert exports.diarizer_words({"diarize": False}) == "not diarized"
    assert (
        exports.diarizer_words(
            {
                "diarize": True,
                "diarizer": "nemotron",
                "diarizer_version": "f667ed73aee5",
            }
        )
        == "Nemotron 3 Diarization (f667ed73)"
    )
    # A result from before the choice existed is pyannote's.
    assert exports.diarizer_words({"diarize": True}) == "pyannote community-1"

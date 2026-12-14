"""Phase 5 chapter 4, The diarizer (as ADR 0032 changed it).

The rules checked here: voices are always told apart by Nemotron and there
is no Diarizer setting; every job carries it; no speaker-count hint and no
stretch embeddings are sent; the Upload page greys the hint with its reason;
the Details tab and the exports say which model told the voices apart.
"""

from __future__ import annotations

import pytest
from core import exports, queue, settings_store, uploads, whisperx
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
def test_the_upload_page_greys_the_hint(client, person, monkeypatch):
    monkeypatch.setattr(whisperx, "is_alive", lambda *a, **k: True)
    monkeypatch.setattr(uploads, "free_disk_bytes", lambda: 10**15)
    client.force_login(person)
    LoginSession.objects.create(user=person, session_key=client.session.session_key)
    page = client.get(reverse("upload")).content.decode()
    assert 'id="hint" disabled' in page
    assert "The diarizer counts the speakers itself" in page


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

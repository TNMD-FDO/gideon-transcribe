"""Phase 1 chapter 7, The recogniser (ADR 0025, as ADR 0032 changed it).

The rules checked here: an upload is written by the model the Panel's
Recogniser for uploads row holds (ADR 0035, v1.320.0: Cohere Transcribe as
shipped, Qwen3-ASR set back; tests/test_cohere_transcribe.py has that row's
own rules) and the old Recogniser setting stays gone; the Whisper model is
a setting for recordings made
in the app, greyed while Live recording is off; a Live recording and the
clock re-read stay on Whisper, and nothing that asks for English goes to
Qwen3-ASR; the Transcription defaults page opens with what is fixed; the
Upload page greys Translate to English with its reason while there is no
engine; the Details tab and the exports say which recogniser wrote the words;
a Transcript Qwen3-ASR wrote gets no clock re-read; the catalogue has the rows.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from core import clock_check, engine, exports, queue, settings_store, uploads, whisperx
from core.jobs import Job, Run, Transcript
from core.models import LoginSession, User
from core.recordings import Batch, MediaState, Recording, Side
from django.urls import reverse

PASSWORD = "a-long-enough-password"
ROOT = Path(__file__).resolve().parent.parent.parent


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
def test_an_upload_is_never_whispers_and_the_whisper_model_is_for_live_recordings():
    assert settings_store.recogniser() == "cohere-transcribe"
    settings_store.set_to("upload_recogniser", "Qwen3-ASR")
    assert settings_store.recogniser() == "qwen3-asr"
    # The old Recogniser key is no longer a setting (ADR 0032), and the new
    # row offers no Whisper.
    assert "Whisper" not in settings_store.definition("upload_recogniser").choices
    with pytest.raises(KeyError):
        settings_store.definition("recogniser")
    model = settings_store.definition("model")
    assert model.name == "Whisper model for live recordings"
    assert model.page == settings_store.TRANSCRIPTION
    assert model.choices == ("large-v3-turbo", "large-v3")
    assert model.group == "What can be changed: recordings made in the app only"
    assert model.needs == "live_recording" and model.needs_value == ()
    # Nothing asks Whisper for words while Live recording is off.
    assert not settings_store.get("live_recording")
    assert "Greyed while Live recording is off" in settings_store.greyed_because(model)
    settings_store.set_to("live_recording", True)
    # A row under a greyed switch is greyed with it (v1.315.0): Live recording
    # needs Folder management, and is itself greyed while that is off.
    assert "Greyed while Folder management is off" in (
        settings_store.greyed_because(model)
    )
    settings_store.set_to("folder_management", True)
    assert settings_store.greyed_because(model) == ""
    settings_store.set_to("folder_management", False)
    settings_store.set_to("live_recording", False)
    # The mixed rule is for every recording, as before: its key and name
    # stand, in the first group.
    mixed = settings_store.definition("translate_mixed")
    assert mixed.name == "Translate mixed-language Recordings to English automatically"
    assert mixed.group == "What can be changed: uploads and recordings made in the app"


@pytest.mark.django_db
def test_an_upload_goes_to_qwen_and_a_live_recording_to_whisper(person):
    # With the Panel's row set back to Qwen3-ASR (ADR 0035), as every upload
    # was from v1.270.0 to v1.319.1.
    settings_store.set_to("upload_recogniser", "Qwen3-ASR")
    asked = queue.request_for(a_run(person, translate=True))
    assert asked["recogniser"] == "qwen3-asr"
    # Qwen3-ASR never writes English: the recording is transcribed in the
    # language spoken, and the mixed rule is not sent either.
    assert asked["task"] == "transcribe"
    assert "translate_if_mixed" not in asked
    plain = queue.request_for(a_run(person))
    assert plain["recogniser"] == "qwen3-asr"
    assert plain["task"] == "transcribe" and "translate_if_mixed" not in plain

    # A Live recording stays on Whisper, as the Fast lane does, and Whisper
    # writes its English and applies the mixed rule.
    live = a_run(person, live={"started": "2026-10-27T09:00:00"})
    assert live.job.recording.is_live
    asked = queue.request_for(live)
    assert asked["recogniser"] == "whisper" and asked["task"] == "transcribe"
    assert asked["translate_if_mixed"] is True
    english = a_run(person, live={"started": "2026-10-27T09:00:00"}, translate=True)
    asked = queue.request_for(english)
    assert asked["recogniser"] == "whisper"
    assert asked["task"] == "translate_if_needed"


@pytest.mark.django_db
def test_the_clock_reread_runs_on_whisper_and_only_for_whispers_transcripts(
    person, monkeypatch
):
    run = a_run(person)
    recording = run.job.recording
    transcript = Transcript.objects.create(recording=recording, language="en")
    asked = clock_check.reread_request(recording, transcript, head=1)
    assert asked["recogniser"] == "whisper"
    assert asked["fit_words_over_whole"] is True

    # A Transcript Qwen3-ASR wrote keeps its marks and gets no re-read.
    monkeypatch.setattr(
        exports,
        "runs_of",
        lambda t: [{"settings_used": {"recogniser": "qwen3-asr", "model": "x"}}],
    )
    assert exports.recogniser_of(transcript) == "qwen3-asr"
    monkeypatch.setattr(
        exports,
        "runs_of",
        lambda t: [{"settings_used": {"model": "large-v3-turbo"}}],
    )
    # A result from before the choice existed is Whisper's.
    assert exports.recogniser_of(transcript) == "whisper"


@pytest.mark.django_db
def test_the_upload_page_greys_translate_while_there_is_no_engine(
    client, person, monkeypatch
):
    monkeypatch.setattr(whisperx, "is_alive", lambda *a, **k: True)
    monkeypatch.setattr(uploads, "free_disk_bytes", lambda: 10**15)
    client.force_login(person)
    LoginSession.objects.create(user=person, session_key=client.session.session_key)
    # An upload's English is the chat engine's (ADR 0026), for every office
    # now (ADR 0032): greyed only while no engine is configured, with the
    # reason.
    monkeypatch.setattr(engine, "configured", lambda: False)
    page = client.get(reverse("upload")).content.decode()
    assert 'id="translate" disabled' in page
    flat = " ".join(page.split())
    assert "no engine is configured" in flat
    settings_store.set_to("assistant_available", True)
    monkeypatch.setattr(engine, "configured", lambda: True)
    page = client.get(reverse("upload")).content.decode()
    assert 'id="translate" disabled' not in page
    assert "the English follows" in page


@pytest.mark.django_db
def test_the_page_opens_with_what_is_fixed_and_offers_only_what_can_change(
    client, person
):
    client.force_login(person)
    LoginSession.objects.create(user=person, session_key=client.session.session_key)
    url = reverse("panel-settings", args=[settings_store.TRANSCRIPTION])
    page = " ".join(client.get(url).content.decode().split())
    # The box that is not a setting (ADR 0032).
    assert 'id="how-transcribed"' in page
    assert "How recordings are transcribed here" in page
    assert "Nothing in this box can be changed." in page
    for what, who in (
        ("Uploads", "Cohere Transcribe"),
        ("Recordings made in the app", "Whisper"),
        ("Speakers", "Nemotron"),
        ("Translation to English", "The AI assistant&#x27;s engine"),
    ):
        assert f"<dt>{what}</dt> <dd><b>{who}</b>" in page, what
    # The two choices are gone, and the rest stand in groups, in order.
    assert 'id="row-recogniser"' not in page and 'id="row-diarizer"' not in page
    order = [
        page.index(marker)
        for marker in (
            "What can be changed: uploads and recordings made in the app</h2>",
            'id="row-translate_mixed"',
            'id="row-office_vocabulary"',
            # Second reading (v1.303.0), under a heading of its own.
            "What can be changed: uploads only</h2>",
            'id="row-second_reading"',
            "What can be changed: recordings made in the app only</h2>",
            'id="row-model"',
        )
    ]
    assert order == sorted(order)
    assert "<b>Whisper model for live recordings</b>" in page
    # The box is this page's alone.
    other = reverse("panel-settings", args=[settings_store.ASSISTANT])
    assert 'id="how-transcribed"' not in client.get(other).content.decode()


def test_the_words_for_which_recogniser_wrote_the_words():
    assert exports.recogniser_words({"model": "large-v3-turbo"}) == (
        "Whisper large-v3-turbo"
    )
    assert exports.recogniser_words({"recogniser": "whisper", "model": "large-v3"}) == (
        "Whisper large-v3"
    )
    assert (
        exports.recogniser_words(
            {
                "recogniser": "qwen3-asr",
                "model": "qwen3-asr-1.7b",
                "recogniser_version": "7278e1e70fe2",
            }
        )
        == "Qwen3-ASR 1.7B (7278e1e7)"
    )
    assert exports.pieces_words({"recogniser": "whisper"}) == ""
    assert exports.pieces_words(
        {
            "recogniser": "qwen3-asr",
            "pieces": 3,
            "piece_seconds": 45.0,
            "words_unlengthed": 1,
        }
    ) == (
        "3 pieces of about 45 s, the lines built from the aligner's words; "
        "1 word given a span"
    )


def test_the_catalogue_and_the_guides_carry_the_recogniser():
    catalogue = (ROOT / "docs" / "spec" / "ADMIN-SETTINGS-CATALOGUE.md").read_text(
        encoding="utf-8"
    )
    # Recogniser and Diarizer are no longer settings (ADR 0032): the
    # catalogue keeps one row for the Whisper model and says what is fixed.
    assert "| Recogniser | whisper or qwen3-asr" not in catalogue
    assert "| Diarizer | nemotron or pyannote" not in catalogue
    assert (
        "| Whisper model for live recordings | large-v3-turbo or large-v3 "
        "| large-v3-turbo |" in catalogue
    )
    assert "until then an upload was always written by Qwen3-ASR" in catalogue
    compose = (ROOT / "whisperx-service" / "compose.yaml").read_text(encoding="utf-8")
    assert "gideon-transcribe-recogniser:${RELEASE_TAG:-dev}" in compose
    assert 'RECOGNISER_URL: ""' in compose
    rules = (ROOT / "CLAUDE.md").read_text(encoding="utf-8")
    assert "Five images are built here" in rules


SAMPLE_CHANGELOG = """# Changelog

## Unreleased

- a line

## v1.160.2, 2026-10-27

```
Models: changed
Database: unchanged
```

## v1.160.1, 2026-10-27

```
Models: unchanged
Database: unchanged
```

## v1.160.0, 2026-10-27

```
Models: changed
Database: unchanged
```

## v1.159.2, 2026-10-26

```
Models: unchanged
Database: migrates
```

## v1.159.1, 2026-10-26

```
Models: changed
Database: unchanged
```
"""


def sections_between(tag: str, before: str) -> str:
    """Run the script's own reader on the sample, through bash."""
    import shutil
    import subprocess

    bash = shutil.which("bash")
    if bash is None:
        pytest.skip("no bash on this machine")
    script = (ROOT / "transcribe").read_text(encoding="utf-8")
    function = script.split("sections_between() {", 1)[1].split("\n}\n", 1)[0]
    program = (
        f"sections_between() {{{function}\n}}\nsections_between '{tag}' '{before}'"
    )
    done = subprocess.run(
        [bash, "-c", program],
        input=SAMPLE_CHANGELOG,
        capture_output=True,
        text=True,
        check=True,
    )
    return done.stdout


def test_the_upgrade_reads_every_release_it_steps_over():
    # v1.160.2: an office that went from v1.159.2 to v1.160.1 was never asked
    # for v1.160.0's models.
    stepped = sections_between("v1.160.1", "v1.159.2")
    assert "## v1.160.1" in stepped and "## v1.160.0" in stepped
    assert "## v1.159.2" not in stepped and "Unreleased" not in stepped
    assert stepped.count("Models: changed") == 1
    # The target alone when nothing is stepped over.
    own = sections_between("v1.160.1", "v1.160.0")
    assert "## v1.160.1" in own and "## v1.160.0" not in own
    assert "Models: changed" not in own
    # A running release the changelog does not name: read to the end, which
    # errs towards fetching.
    unknown = sections_between("v1.160.1", "v0.9.0")
    assert "## v1.159.1" in unknown and "Models: changed" in unknown
    # No running release given: the same.
    assert "## v1.159.1" in sections_between("v1.160.1", "")
    # A tag is matched whole: v1.16 is not v1.160.1.
    assert sections_between("v1.16", "") == ""
    script = (ROOT / "transcribe").read_text(encoding="utf-8")
    assert 'models_changed "$tag" "$before"' in script
    assert 'read_the_release_lines "$tag" "$before"' in script
    assert 'sections_between "$1" "${2:-}" | grep -qE' in script


def test_the_reader_reads_the_whole_changelog_under_pipefail(tmp_path):
    # v1.161.1: the script runs under pipefail, and a reader that quit at
    # the running release's heading closed the pipe on `git show` while it
    # was still writing, which killed the upgrade to v1.161.0 silently.
    import shutil
    import subprocess

    bash = shutil.which("bash")
    if bash is None:
        pytest.skip("no bash on this machine")
    big = tmp_path / "CHANGELOG.md"
    # Well past a pipe's buffer, with the running release near the top.
    big.write_text(SAMPLE_CHANGELOG + ("- a line of padding\n" * 200000))
    script = (ROOT / "transcribe").read_text(encoding="utf-8")
    function = script.split("sections_between() {", 1)[1].split("\n}\n", 1)[0]
    program = (
        "set -o pipefail\n"
        f"sections_between() {{{function}\n}}\n"
        f"cat '{big.as_posix()}' | sections_between v1.160.1 v1.159.2 | wc -l"
    )
    done = subprocess.run([bash, "-c", program], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    assert int(done.stdout.strip()) > 0

"""Translate to English asks the language (v1.320.1, ADR 0035 as amended).

v1.320.0 had Whisper listen to three windows of an upload left on Automatic
before Cohere Transcribe wrote it, and on the office's server that check took
a noisy recording in English for another language and had Whisper write it.
The check went. A plain transcript asks nothing about language; ticking
Translate to English opens a box that asks it (the drawing
`docs/spec/mockups/phase-1-translate-from.html`, at the maintainer's words: "a
clean and intuitive, pop up selector", with "a disclaimer that selecting the
language gves the best results", and "they need to know that mixed language
conversations will be in all english").

Who writes what while the Panel's row holds Cohere Transcribe:

- not ticked: Cohere Transcribe, told no language;
- ticked, Spanish or another of its languages: Cohere Transcribe, told it;
- ticked, "Not sure" (no language): Qwen3-ASR, as before v1.320.0, because it
  says which language it heard.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from core import engine, exports, queue, settings_store, uploads, whisperx
from core.jobs import Job, Run
from core.models import LoginSession, User
from core.recordings import Batch, MediaState, Recording, Side
from django.urls import reverse

PASSWORD = "a-long-enough-password"
ROOT = Path(__file__).resolve().parent.parent.parent
APP = ROOT / "app"
COHERE = "cohere-transcribe"
QWEN = "qwen3-asr"


@pytest.fixture
def person(db):
    return User.objects.create_local_admin("asker", PASSWORD)


def sign_in(client, person) -> None:
    client.force_login(person)
    LoginSession.objects.create(user=person, session_key=client.session.session_key)


def a_run(person, **fields) -> Run:
    recording = Recording.objects.create(
        batch=Batch.objects.create(user=person),
        user=person,
        title="an interview",
        original_filename="an-interview.mp4",
        media_state=MediaState.READY,
        **fields,
    )
    side = Side.objects.create(recording=recording, number=1)
    job = Job.objects.create(recording=recording, batch=recording.batch)
    return Run.objects.create(job=job, side=side)


def flat(page: str) -> str:
    return " ".join(page.split())


# Who writes an upload ----------------------------------------------------------------


@pytest.mark.django_db
def test_who_writes_an_upload_follows_the_tick_and_the_language():
    writes = settings_store.recogniser_for
    # The row as shipped: Cohere Transcribe, but for "Not sure".
    assert writes(False, "") == COHERE
    assert writes(False, "es") == COHERE
    assert writes(True, "es") == COHERE
    assert writes(True, "fr") == COHERE
    assert writes(True, "") == QWEN
    # Set back, every upload is Qwen3-ASR's.
    settings_store.set_to("upload_recogniser", "Qwen3-ASR")
    for translate in (False, True):
        for language in ("", "es", "fr"):
            assert writes(translate, language) == QWEN


@pytest.mark.django_db
def test_not_sure_is_sent_to_qwen3_asr_and_a_language_to_cohere_transcribe(person):
    # "Not sure": no language is sent, and the model that says what it heard
    # writes the Recording in the language spoken, as before v1.320.0.
    asked = queue.request_for(a_run(person, translate=True))
    assert asked["recogniser"] == QWEN and asked["language"] == ""
    assert asked["task"] == "transcribe" and "translate_if_mixed" not in asked
    # The louder-Side rule is Cohere Transcribe's alone.
    call = queue.request_for(a_run(person, translate=True, is_two_channel_call=True))
    assert call["recogniser"] == QWEN and "side_levels" not in call
    # Spanish, and each language of the box's list, is told to Cohere
    # Transcribe; neither writes English, which is the chat engine's.
    for code in ("es", *[code for code, _ in settings_store.OTHER_LANGUAGES]):
        asked = queue.request_for(a_run(person, translate=True, spoken_language=code))
        assert asked["recogniser"] == COHERE, code
        assert asked["language"] == code and asked["task"] == "transcribe", code
    # A plain transcript: Cohere Transcribe, told nothing.
    asked = queue.request_for(a_run(person))
    assert asked["recogniser"] == COHERE and asked["language"] == ""


def test_the_boxs_list_is_the_models_languages_less_english_and_spanish():
    listed = settings_store.OTHER_LANGUAGES
    assert {code for code, _ in listed} == settings_store.COHERE_LANGUAGES - {
        "en",
        "es",
    }
    assert len(listed) == 12
    # By name, in the alphabet's order, and named as an export names them.
    names = [name for _, name in listed]
    assert names == sorted(names)
    for code, name in listed:
        assert exports.LANGUAGE_NAMES[code] == name, code


# The pages ---------------------------------------------------------------------------


@pytest.fixture
def pages(client, person, monkeypatch):
    monkeypatch.setattr(whisperx, "is_alive", lambda *a, **k: True)
    monkeypatch.setattr(uploads, "free_disk_bytes", lambda: 10**15)
    monkeypatch.setattr(engine, "configured", lambda: True)
    settings_store.set_to("assistant_available", True)
    sign_in(client, person)
    return {
        name: flat(client.get(reverse(name)).content.decode())
        for name in ("upload", "bulk")
    }


@pytest.mark.django_db
def test_both_pages_carry_the_box_with_the_words_as_drawn(pages):
    for name, page in pages.items():
        assert page.count('<dialog class="ui-dialog translate-from"') == 1, name
        box = page.split('id="translate-from"', 1)[1].split("</dialog>", 1)[0]
        assert "What language is the recording in?</h2>" in box, name
        assert "Choosing the language gives the best results.</p>" in box, name
        # Three choices, in the drawing's order.
        order = [
            box.index(mark)
            for mark in (
                'value="es"> Spanish',
                'value="other"> Another language',
                'value="auto"> Not sure',
            )
        ]
        assert order == sorted(order), name
        assert '<span class="why">the app works it out</span>' in box, name
        assert (
            "A conversation partly in English? Choose the other language. "
            "The whole transcript will read in English.</p>" in box
        ), name
        # The list: "Choose", then the twelve.
        assert '<option value="">Choose</option>' in box, name
        assert box.count("<option ") == 13, name
        for code, language in settings_store.OTHER_LANGUAGES:
            assert f'<option value="{code}">{language}</option>' in box, name
        assert "English</option>" not in box and "Spanish</option>" not in box
        # Cancel, then OK, which is the form's own button.
        assert box.index('id="translate-from-cancel">Cancel') < box.index(
            'id="translate-from-ok" value="ok">OK'
        ), name
        assert 'method="dialog"' in box, name


@pytest.mark.django_db
def test_the_language_left_more_options_and_a_line_stands_under_the_tick(pages):
    for name, page in pages.items():
        # No Spoken language list: a plain transcript asks nothing.
        assert "Spoken language" not in page, name
        assert "Choosing a language switches detection off" not in page, name
        assert '<select id="language"' not in page, name
        # What was chosen is kept in a hidden field the script reads.
        assert '<input type="hidden" id="language" value="">' in page, name
        # Under the tick: what was chosen, and Change. Hidden until ticked.
        tick = page.split('id="translate"', 1)[1].split('<div class="tick-block"', 1)[0]
        assert '<p class="muted small from-line" id="from-line" hidden>' in tick, name
        assert (
            '<button type="button" class="link" id="from-change">Change</button>'
            in (tick)
        ), name
    assert "More options: vocabulary, context, audio clean-up" in pages["upload"]
    # The Upload page's exceptions: one column, not two.
    assert "<th>To English</th><th></th>" in pages["upload"]
    assert "<th>Language</th>" not in pages["upload"]


@pytest.mark.django_db
def test_with_no_chat_engine_the_tick_is_greyed_and_no_line_stands(
    client, person, monkeypatch
):
    monkeypatch.setattr(whisperx, "is_alive", lambda *a, **k: True)
    monkeypatch.setattr(uploads, "free_disk_bytes", lambda: 10**15)
    monkeypatch.setattr(engine, "configured", lambda: False)
    sign_in(client, person)
    for name in ("upload", "bulk"):
        page = flat(client.get(reverse(name)).content.decode())
        assert 'id="translate" disabled' in page, name
        assert 'id="from-line"' not in page, name


def test_the_script_opens_the_box_on_spanish_and_keeps_the_choice():
    script = (APP / "static" / "upload-settings.js").read_text(encoding="utf-8")
    # A tick just turned on opens the box with Spanish chosen.
    assert 'var code = fresh ? "es" : languageField.value;' in script
    assert "if (translateBox.checked) { openFrom(true); }" in script
    # OK needs a choice, and "Another language" a language.
    assert (
        'by("translate-from-ok").disabled = !picked || '
        '(picked === "other" && !fromList.value);' in script
    )
    # Until OK nothing is asked, and Cancel takes a fresh tick off again.
    assert 'translate: by("translate").checked && !asking,' in script
    assert "} else if (fresh) {\n        translateBox.checked = false;" in script
    # The answer is taken at the press, not on the dialog's own close event,
    # which a browser sends a frame later: found on the local walk, where a
    # late answer landed on a box opened again.
    assert 'addEventListener("submit", function (event) {' in script
    assert 'addEventListener("cancel", function () { settle(false); });' in script
    assert 'fromBox.addEventListener("close"' not in script
    # The line under the tick, in the drawing's words.
    assert '"From " + languageName(languageField.value) + "."' in script
    assert '"The app works out the language."' in script
    # What the pages' own lines say.
    assert '"to English from " + languageName(values.language)' in script
    assert '"to English, language not chosen"' in script
    upload = (APP / "static" / "upload.js").read_text(encoding="utf-8")
    assert '"yes, language not chosen"' in upload
    assert "marks.push(window.UploadSettings.toEnglish(values));" in upload
    assert '"automatic"' not in upload
    bulk = (APP / "static" / "bulk.js").read_text(encoding="utf-8")
    assert "window.UploadSettings.toEnglish(values)" in bulk
    assert "language detected" not in bulk


def test_the_status_page_names_the_row_for_uploads_with_no_language_chosen():
    script = (APP / "static" / "panel-status.js").read_text(encoding="utf-8")
    assert '"Uploads, language not chosen"' in script
    assert (
        "Uploads sent with Translate to English and no language chosen wait "
        "for it, and fail after half an hour." in script
    )


# The documents -----------------------------------------------------------------------


def test_the_documents_say_the_same():
    def read(name: str) -> str:
        return (ROOT / name).read_text(encoding="utf-8")

    spec = read("docs/spec/SPEC-PHASE-1.md")
    assert "**Amended 2026-12-30, v1.320.1 (service 0.13.1)" in spec
    assert "What language is the recording in?" in spec
    adr = read(
        "docs/adr/0035-uploads-are-written-by-cohere-transcribe-and-a-setting-"
        "goes-back-to-qwen3-asr.md"
    )
    assert "## Amended 2026-12-30 (v1.320.1)" in adr
    catalogue = read("docs/spec/ADMIN-SETTINGS-CATALOGUE.md")
    for key in ("upload_recogniser", "second_reading"):
        known = settings_store.DEFINITIONS[key]
        row = next(
            one for one in catalogue.splitlines() if one.startswith(f"| {known.name} |")
        )
        assert known.what_it_does in row, key
    contract = read("docs/whisperx-api.md")
    assert "**service 0.13.1** (v1.320.1;" in contract
    changes = read("CHANGELOG.md")
    section = changes.split("## v1.320.1, 2026-12-30\n", 1)[1].split("\n## v", 1)[0]
    assert section.lstrip().startswith(
        "```\nModels: unchanged\nDatabase: unchanged\n```\n"
    )
    assert (ROOT / "docs/spec/mockups/phase-1-translate-from.html").exists()
    for guide in ("docs/user-guide.md", "docs/admin-guide.md"):
        assert "Not sure" in read(guide), guide

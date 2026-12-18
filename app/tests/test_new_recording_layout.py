"""The New recording page on one screen (v1.296.0).

At the maintainer's word, drawn first
(docs/spec/mockups/phase-3-new-recording-one-screen.html): "Right now a user
has to scroll down to see everything". The two questions stand at the left
and one box at the right holds Record and every option on a line of its
own, nothing folded away. The microphone's level moves across the Record
button. The Recording type is no longer asked for. Tell the speakers apart
carries no words under it: its warning is the Upload page's, from one
shared file, as a box that only OK closes, and both pages gain a sentence
saying the speakers can be set by hand afterwards.

v1.297.0, at the maintainer's word ("It's just to[o] long, nobody is gonna
rea[d] it"): the warning is two sentences, and the box on a transcript that
offers Tell the speakers apart reads the same file.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from core import settings_store, tasks, uploads, whisperx
from core.assistant import SummaryTemplate
from core.cases import Case
from core.models import User
from core.recordings import Recording
from django.urls import reverse
from django.utils import timezone
from tests.helpers import signed_in

PASSWORD = "a-long-enough-password"
APP = Path(__file__).resolve().parents[1]
STATIC = APP / "static"
TEMPLATES = APP / "templates"
WARNING = (
    "Speaker labels can be inaccurate: two people can be run together, or one "
    "person split in two. Best practice after choosing Tell the speakers apart: "
    "check the labels against the audio, and use Manage speakers on the "
    "transcript to label the speakers manually."
)


@pytest.fixture(autouse=True)
def its_own_disk(tmp_path, settings, monkeypatch):
    settings.DATA_DIR = tmp_path
    settings.SCRATCH_DIR = tmp_path / "scratch"
    settings.UPLOADS_DIR = tmp_path / "uploads"
    (tmp_path / "uploads").mkdir()
    monkeypatch.setattr(uploads, "free_disk_bytes", lambda: 10**15)
    monkeypatch.setattr(whisperx, "is_alive", lambda *args, **kwargs: True)
    whisperx.forget_alive()


@pytest.fixture(autouse=True)
def on(db):
    settings_store.set_to("folder_management", True)
    settings_store.set_to("live_recording", True)
    settings_store.set_to("dictation", True)
    settings_store.set_to("assistant_available", True)


@pytest.fixture(autouse=True)
def quiet_tasks(monkeypatch):
    monkeypatch.setattr(tasks.write_summary, "defer", lambda **f: None)
    monkeypatch.setattr(tasks.send_email, "defer", lambda **f: None)


@pytest.fixture
def ana(db):
    who = User.objects.create_local_admin("ana", PASSWORD)
    who.display_name = "Ana Ruiz"
    who.last_sign_in = timezone.now()
    who.save()
    return who


def kind(key: str) -> SummaryTemplate:
    SummaryTemplate.shipped()
    return SummaryTemplate.objects.get(built_in=True, key=key)


def post(client, **wanted):
    return client.post(
        reverse("record-start"),
        json.dumps({"dictation": True, **wanted}),
        "application/json",
    )


def words(text: str) -> str:
    return " ".join(re.sub(r"<[^>]+>", " ", text).split())


def test_the_page_has_two_sides_and_nothing_is_folded_away(ana, client):
    signed_in(client, ana)
    page = client.get(reverse("record-new")).content.decode()
    before = page.split('<section id="before"')[1].split('<section id="during"')[0]
    assert before.startswith(' class="record-sides">')
    asks, box = before.split('<div class="card record-box">')
    # The left side is the two questions and nothing else.
    assert '<b class="record-question">What are you recording?</b>' in asks
    assert "What kind of meeting is it?" in asks and 'id="computer-help"' in asks
    assert "<input" not in asks.replace('<input type="radio"', "")
    # The right side: Record first, then every option, each there to see.
    assert box.index('id="start"') < box.index('id="mic-choice"')
    order = [
        'id="record-memo"',
        'id="record-send"',
        'id="record-folder"',
        'id="record-translate"',
        'id="record-diarize"',
        'id="record-computer"',
        'id="record-language"',
        'id="record-title"',
        'id="record-person"',
    ]
    places = [box.index(one) for one in order]
    assert places == sorted(places), places
    assert "<details" not in before and "More options" not in page
    # No Recording type is asked for, and nothing stands under the tick.
    assert 'id="record-type"' not in page and "Recording type" not in page
    assert 'id="record-diarize-help"' not in page
    assert "Off for a call" not in page
    # The preferences line rides the heading; the column is no longer narrow.
    head = page.split('<header class="page-head">')[1].split("</header>")[0]
    assert 'id="open-preferences"' in head
    assert "max44" not in before and 'style="' not in before


def test_the_level_moves_across_record(ana, client):
    signed_in(client, ana)
    page = client.get(reverse("record-new")).content.decode()
    go = page.split('<div class="row record-go">')[1].split("</div>")[0]
    assert 'id="start"' in go
    assert (
        '<span class="record-level" aria-hidden="true">'
        '<span class="meter-bar" id="meter-before"></span></span>' in go
    )
    assert "Say a few words: Record lights up as it hears you." in page
    # The Remote Desktop advice stands in the warning shown when no sound comes.
    silent = page.split('id="mic-silent"')[1].split("</p>")[0]
    assert "Remote Audio" in silent
    css = (STATIC / "app.css").read_text(encoding="utf-8")
    assert ".record-level { position: absolute; inset: 0;" in css
    assert ".record-sides:not([hidden]) { display: grid;" in css
    # The script still listens by itself where the microphone is allowed.
    script = (STATIC / "record.js").read_text(encoding="utf-8")
    assert 'document.getElementById("meter-before")' in script
    assert "if (allowed) { checkMicrophone(); }" in script


def test_from_a_case_the_heading_says_where_it_goes(ana, client):
    signed_in(client, ana)
    case = Case.objects.create(owner=ana, name="Harbour Street stop")
    page = client.get(reverse("record-new") + f"?case={case.pk}").content.decode()
    head = page.split('<header class="page-head">')[1].split("</header>")[0]
    assert "Into the case <b>Harbour Street stop</b>" in head
    assert 'id="open-preferences"' not in page
    # Nothing is written or sent by itself for a case's recording.
    assert 'id="when-finished"' not in page and 'id="record-diarize"' in page


def test_the_speakers_warning_is_one_file_for_every_page(ana, client):
    shared = words((TEMPLATES / "speakers-warning.html").read_text(encoding="utf-8"))
    # Two sentences since v1.297.0: short enough to be read.
    assert shared == WARNING and len(shared.split()) < 45
    signed_in(client, ana)
    Case.objects.create(owner=ana, name="Harbour Street stop")
    record = client.get(reverse("record-new")).content.decode()
    box = record.split('id="speakers-warning"')[1].split("</dialog>")[0]
    assert words(box.split('<p class="notice warn m0">')[1].split("</p>")[0]) == shared
    # One way out of the box: OK.
    assert box.count("<button") == 1 and 'id="speakers-warning-ok">OK</button>' in box
    upload = client.get("/upload").content.decode()
    theirs = upload.split('id="diarize-warning" hidden>')[1].split("</p>")[0]
    assert words(theirs) == shared
    # No page keeps a copy of its own, nor does the script of the box on a
    # transcript (v1.297.0), which reads the words the page carries.
    for name in ("record.html", "upload-settings.html", "viewer.html"):
        text = (TEMPLATES / name).read_text(encoding="utf-8")
        assert '{% include "speakers-warning.html" %}' in text, name
        assert "Speaker labels can be inaccurate" not in text, name
    viewer = (TEMPLATES / "viewer.html").read_text(encoding="utf-8")
    assert (
        '<template id="speakers-warning-words">'
        '{% include "speakers-warning.html" %}</template>' in viewer
    )
    script = (STATIC / "again.js").read_text(encoding="utf-8")
    assert 'document.getElementById("speakers-warning-words")' in script
    assert "Speaker separation is not always right" not in script
    assert "Speaker labels can be inaccurate" not in script


def test_the_script_opens_the_box_at_the_tick_and_at_record():
    script = (STATIC / "record.js").read_text(encoding="utf-8")
    assert 'document.getElementById("speakers-warning")' in script
    # Turned on by the person: at once.
    assert "if (apartTick.checked) { warnOfSpeakers(); }" in script
    # Turned on by the style: once, when Record is pressed, after the kind.
    kind_asked = script.index('this is. Nothing has been recorded.");')
    at_record = script.index("warnOfSpeakers().then(function () { button.click(); });")
    asks_microphone = script.index("settleColleague()\n")
    assert kind_asked < at_record < asks_microphone
    # Escape does not close it.
    assert 'apartBox.addEventListener("cancel"' in script
    # The type is no longer sent, and the words no longer point above.
    assert "record-type" not in script and "recording_type" not in script
    assert ", above." not in script


def test_a_recording_takes_the_styles_type_and_its_kinds_name(ana, client):
    signed_in(client, ana)
    client_meeting = kind("client_meeting")
    answer = post(client, style="meeting", kind=str(client_meeting.pk))
    assert answer.status_code == 200, answer.content
    meeting = Recording.objects.get(pk=answer.json()["id"])
    # The type is the style's, as it was while the page's list read
    # "The style's own": a case's voices and proposed events go by it.
    assert meeting.recording_type == "Interview"
    # With no title given it is named for its kind and the moment.
    assert re.fullmatch(r"Client meeting \d\d \w{3} \d{4} \d\d:\d\d", meeting.title)

    letter = post(client, style="dictation", kind=str(kind("letter").pk))
    letter = Recording.objects.get(pk=letter.json()["id"])
    assert letter.recording_type == "Dictation" and letter.title.startswith("Letter ")
    # As dictated says how the words are written up, not what they are.
    usual = post(client, style="dictation", kind=str(kind("dictation").pk))
    usual = Recording.objects.get(pk=usual.json()["id"])
    assert usual.title.startswith("Dictation ")
    # Transcript only is no kind: named for its type, as before.
    plain = post(client, style="dictation", kind="none")
    plain = Recording.objects.get(pk=plain.json()["id"])
    assert plain.title.startswith("Dictation ")
    # A title the person gave is kept.
    own = post(client, style="dictation", kind="none", title="Site visit, Tuesday")
    assert Recording.objects.get(pk=own.json()["id"]).title == "Site visit, Tuesday"

"""The kind of recording, chosen before Record (v1.295.0).

The ask: a person recording a meeting chooses what kind of meeting it is,
always, and the summary is laid out for that kind; a dictation has kinds of
its own; and the office edits every kind in the Panel, its name, the line
under it, and its wording. What would be expensive to get wrong: a recording
made with no kind chosen; a kind the office no longer offers taken anyway;
the kind chosen forgotten when the memo or summary is written; Transcript
only writing something; a dictation written out but squeezed to a word
limit; and an upgrade that undoes the office's own name or line.
"""

from __future__ import annotations

import json
from importlib import import_module
from pathlib import Path

import pytest
from core import assistant, dictation, engine, live, prompts, settings_store, tasks
from core.assistant import Summary, SummaryTemplate
from core.audit import Row
from core.cases import Case
from core.dictation import DictationPreferences
from core.jobs import Segment, Transcript
from core.models import User
from core.recordings import MediaState, Recording
from django.urls import reverse
from django.utils import timezone
from tests.helpers import signed_in

PASSWORD = "a-long-enough-password"
STATIC = Path(__file__).resolve().parents[1] / "static"

MEETING = [
    "Unit meeting notes",
    "Case team meeting",
    "Client meeting",
    "Witness interview notes",
    "Training or presentation",
    "General meeting",
]
DICTATION = ["As dictated", "Letter", "Memo to file", "File note", "Field notes"]


@pytest.fixture(autouse=True)
def its_own_disk(tmp_path, settings, monkeypatch):
    from core import uploads

    settings.DATA_DIR = tmp_path
    settings.SCRATCH_DIR = tmp_path / "scratch"
    settings.UPLOADS_DIR = tmp_path / "uploads"
    (tmp_path / "uploads").mkdir()
    monkeypatch.setattr(uploads, "free_disk_bytes", lambda: 10**15)


@pytest.fixture(autouse=True)
def on(db):
    settings_store.set_to("folder_management", True)
    settings_store.set_to("live_recording", True)
    settings_store.set_to("dictation", True)
    settings_store.set_to("assistant_available", True)


@pytest.fixture(autouse=True)
def quiet_tasks(monkeypatch):
    queued = []
    monkeypatch.setattr(tasks.write_summary, "defer", lambda **f: queued.append(f))
    monkeypatch.setattr(tasks.send_email, "defer", lambda **f: None)
    return queued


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


def transcribed(recording, lines: int = 1):
    recording.media_state = MediaState.READY
    recording.duration_seconds = 90
    recording.save()
    transcript = Transcript.objects.create(recording=recording, language="en")
    Segment.objects.bulk_create(
        Segment(
            transcript=transcript,
            start=index * 7.0,
            end=index * 7.0 + 6,
            text=(
                "Dear colleague, new paragraph, I write about the hearing set "
                f"for the morning and the item numbered {index} on the list."
            ),
            speaker="A",
        )
        for index in range(lines)
    )
    return Recording.objects.get(pk=recording.pk)


# What is offered ----------------------------------------------------------------


def test_the_shipped_kinds_are_offered_in_their_order_with_their_lines(db):
    assert [one["name"] for one in live.kinds("meeting")] == MEETING
    # A dictation's kinds end with the one that is no template.
    assert [one["name"] for one in live.kinds("dictation")] == [
        *DICTATION,
        "Transcript only",
    ]
    assert live.kinds("dictation")[-1] == {
        "id": "none",
        "name": "Transcript only",
        "line": "Just the transcript. Nothing is written up.",
    }
    # The line under each name is the template's own, one line each.
    lines = {one["name"]: one["line"] for one in live.kinds("meeting")}
    assert lines["Unit meeting notes"] == (
        "Your unit's regular meeting: what was decided and who owes what."
    )
    assert all(line and len(line) <= 70 for line in lines.values())
    # Today's Meeting and Interview summaries stay for files that arrive as
    # uploads, and are not offered when recording.
    for key in ("meeting", "interview", "standard", "jail_call"):
        assert kind(key).offered_for == []
    # No new kind is for a Recording type: no upload takes one by itself.
    for key in assistant.SHIPPED_OFFERED:
        if key != "dictation":
            assert kind(key).recording_types == []


def test_no_question_while_summaries_are_off_or_nothing_is_offered(ana, client):
    signed_in(client, ana)
    settings_store.set_to("summary_available", False)
    assert live.kinds("meeting") == [] and live.kinds("dictation") == []
    page = client.get(reverse("record-new")).content.decode()
    assert "What kind of" not in page
    # And nothing is required: the recording is made as it always was.
    answer = post(client, style="meeting")
    assert answer.status_code == 200, answer.content
    settings_store.set_to("summary_available", True)

    # An office that unticks every kind for a meeting asks nothing there.
    SummaryTemplate.shipped()
    for one in SummaryTemplate.objects.all():
        if "meeting" in one.offered_for:
            one.offered_for = []
            one.save()
    assert live.kinds("meeting") == []
    assert post(client, style="call").status_code == 200
    page = client.get(reverse("record-new")).content.decode()
    assert "What kind of meeting is it?" not in page
    assert "What kind of dictation is it?" in page


# The page -----------------------------------------------------------------------


def test_the_page_asks_the_kind_with_nothing_chosen_for_a_meeting(ana, client):
    signed_in(client, ana)
    page = client.get(reverse("record-new")).content.decode()
    assert "What kind of meeting is it?" in page
    assert "What kind of dictation is it?" in page
    assert page.count('name="kind_meeting"') == 6
    assert page.count('name="kind_dictation"') == 6
    # Nothing is chosen for anybody who has saved no usual kind.
    assert (
        'name="kind_meeting" value="' in page
        and "checked>"
        not in (page.split('id="kind-meeting"')[1].split('id="kind-dictation"')[0])
    )
    assert 'value="none"' in page and "Transcript only" in page
    assert "Nothing is written for Transcript only." in page
    assert "The summary is laid out for the kind you choose." in page
    for name in MEETING + DICTATION:
        assert f"<b>{name}</b>" in page
    # The same question from a case's own door.
    case = Case.objects.create(owner=ana, name="Ramirez")
    inside = client.get(reverse("record-new") + f"?case={case.pk}").content.decode()
    assert "What kind of meeting is it?" in inside
    assert "What kind of dictation is it?" in inside
    # The script holds Record until one is chosen, and sends it.
    script = (STATIC / "record.js").read_text(encoding="utf-8")
    assert "kind: kindChosen()," in script
    assert "Nothing has been recorded." in script


def test_record_is_refused_until_a_kind_is_chosen(ana, client):
    signed_in(client, ana)
    for style, word in (("meeting", "meeting"), ("call", "meeting")):
        answer = post(client, style=style)
        assert answer.status_code == 400
        assert answer.json()["why"] == (
            f"Choose what kind of {word} this is, above. Nothing has been recorded."
        )
    answer = post(client, style="dictation")
    assert answer.json()["why"] == (
        "Choose what kind of dictation this is, above. Nothing has been recorded."
    )
    # A dictation's kind is not a meeting's, and the other way about.
    assert post(client, style="meeting", kind=str(kind("letter").pk)).status_code == 400
    assert post(client, style="meeting", kind="none").status_code == 400
    assert (
        post(client, style="dictation", kind=str(kind("training").pk)).status_code
        == 400
    )
    # One the office has disabled or unticked is not taken either.
    unit = kind("unit_meeting")
    unit.enabled = False
    unit.save()
    assert post(client, style="meeting", kind=str(unit.pk)).status_code == 400
    assert post(client, style="meeting", kind="not-an-id").status_code == 400
    # Nothing was recorded by any of it.
    assert not Recording.objects.exists()
    # Inside a case the same rule holds.
    case = Case.objects.create(owner=ana, name="Ramirez")
    inside = client.post(
        reverse("record-start"),
        json.dumps({"case": str(case.pk), "style": "meeting"}),
        "application/json",
    )
    assert inside.status_code == 400 and not Recording.objects.exists()


def test_the_kind_is_kept_and_lays_out_the_summary(ana, client, quiet_tasks):
    signed_in(client, ana)
    unit = kind("unit_meeting")
    answer = post(client, style="meeting", kind=str(unit.pk), memo=True)
    assert answer.status_code == 200, answer.content
    recording = Recording.objects.get(pk=answer.json()["id"])
    assert recording.live["kind"] == str(unit.pk)
    assert recording.live["kind_name"] == "Unit meeting notes"
    # The style still sets the type it always set.
    assert recording.recording_type == "Interview"
    row = Row.objects.get(event="Live recording started")
    assert row.details["kind"] == "Unit meeting notes"

    # Written by itself as the transcript lands: the kind's template, not
    # the Interview summary the type would have taken.
    recording = transcribed(recording)
    assert dictation.on_transcript(recording) is True
    summary = Summary.objects.get(recording=recording)
    assert summary.template == unit and summary.template_name == "Unit meeting notes"
    assert summary.length == "standard"
    assert quiet_tasks == [{"summary_id": str(summary.pk)}]
    # And what the Summary tab starts with, said in a line.
    assert SummaryTemplate.chosen_for(recording) == unit
    state = client.get(f"/recording/{recording.pk}/assistant").json()
    assert state["default_template"] == str(unit.pk)
    assert state["type_line"] == "Unit meeting notes was chosen when this was recorded."

    # A kind the office disables afterwards falls back to the type's own.
    unit.enabled = False
    unit.save()
    assert SummaryTemplate.kind_of(recording) is None
    assert SummaryTemplate.chosen_for(recording).key == "interview"

    # A recording with no kind (made before this release, or uploaded) is
    # as it always was.
    older = transcribed(live.start(ana, None, dictation=True))
    assert older.live["kind"] == ""
    assert dictation.write_memo(older, ana).template.key == "dictation"


def test_a_dictations_kind_writes_the_memo(ana, client):
    signed_in(client, ana)
    note = kind("file_note")
    answer = post(client, style="dictation", kind=str(note.pk))
    recording = transcribed(Recording.objects.get(pk=answer.json()["id"]))
    memo = dictation.write_memo(recording, ana)
    # The kind chosen, not As dictated; a memo is still asked for at Detailed.
    assert memo.template == note and memo.length == "detailed"


def test_transcript_only_writes_nothing_by_itself(ana, client, quiet_tasks):
    signed_in(client, ana)
    answer = post(client, style="dictation", kind="none", memo=True)
    assert answer.status_code == 200, answer.content
    recording = Recording.objects.get(pk=answer.json()["id"])
    assert recording.live["kind"] == "none"
    assert recording.live["kind_name"] == "Transcript only"
    # The tick is not kept, so nothing is written as the transcript lands.
    assert recording.memo_wanted is False
    recording = transcribed(recording)
    assert dictation.on_transcript(recording) is False
    assert quiet_tasks == [] and not Summary.objects.exists()
    # Asked for later all the same, it is written as dictated.
    assert dictation.write_memo(recording, ana).template.key == "dictation"


# A person's usual kind ---------------------------------------------------------


def test_a_usual_kind_of_dictation_is_saved_and_a_meetings_never_is(ana, client):
    signed_in(client, ana)
    letter = kind("letter")
    saved = client.post(
        reverse("record-preferences"),
        json.dumps({"style": "dictation", "memo": False, "kind": str(letter.pk)}),
        "application/json",
    )
    assert saved.status_code == 200, saved.content
    assert DictationPreferences.objects.get(user=ana).kind == str(letter.pk)
    assert Row.objects.get(event="Dictation preferences saved").details["kind"] == (
        "Letter"
    )
    page = client.get(reverse("record-new")).content.decode()
    assert f'name="kind_dictation" value="{letter.pk}" checked>' in page
    assert "Letter is your usual kind, from your Default Dictation preferences." in page
    assert f'data-kind="{letter.pk}"' in page
    # A meeting's kind is still asked for every time.
    assert (
        "checked>"
        not in (page.split('id="kind-meeting"')[1].split('id="kind-dictation"')[0])
    )
    # A meeting's kind cannot be saved as the usual one.
    client.post(
        reverse("record-preferences"),
        json.dumps(
            {"style": "meeting", "memo": False, "kind": str(kind("training").pk)}
        ),
        "application/json",
    )
    assert DictationPreferences.objects.get(user=ana).kind == ""
    # Transcript only can.
    client.post(
        reverse("record-preferences"),
        json.dumps({"style": "dictation", "memo": False, "kind": "none"}),
        "application/json",
    )
    assert dictation.preferences(ana)["kind"] == "none"
    # A usual kind the office stops offering is simply asked for again.
    client.post(
        reverse("record-preferences"),
        json.dumps({"style": "dictation", "memo": False, "kind": str(letter.pk)}),
        "application/json",
    )
    letter.offered_for = []
    letter.save()
    assert dictation.preferences(ana)["kind"] == ""


# The Panel ---------------------------------------------------------------------


def test_the_panel_edits_each_kinds_name_line_and_whether_it_is_offered(ana, client):
    signed_in(client, ana)
    unit = kind("unit_meeting")
    page = client.get(reverse("panel-templates")).content.decode()
    assert "Offer on the New recording page for:" in page
    assert "Name, as people see it" in page and "The line under the name" in page
    assert "Instruction text, which the assistant works from" in page
    assert page.count('<span class="pill ok" title="Offered on the New') == 11
    assert 'title="Offered on the New recording page for a meeting">Offered' in page

    # A built-in kind's name and line are the office's to change.
    client.post(
        reverse("panel-summary-template", args=[unit.pk]),
        {
            "action": "save",
            "name": "Trial unit meeting",
            "description": "Tuesday's meeting: what we decided.",
            "text": unit.text,
            "offered": ["meeting", "dictation"],
        },
    )
    unit.refresh_from_db()
    assert unit.name == "Trial unit meeting"
    assert unit.description == "Tuesday's meeting: what we decided."
    assert unit.offered_for == ["meeting", "dictation"] and unit.version == 1
    row = Row.objects.filter(event__icontains="summary template saved").latest("at")
    assert row.details["offered"] == ["meeting", "dictation"]
    # The page a person records on says so at once, in both lists.
    first = live.kinds("meeting")[0]
    assert first["name"] == "Trial unit meeting"
    assert first["line"] == "Tuesday's meeting: what we decided."
    assert "Trial unit meeting" in [one["name"] for one in live.kinds("dictation")]

    # Unticked, it leaves the page; the template itself stays.
    client.post(
        reverse("panel-summary-template", args=[unit.pk]),
        {"action": "save", "name": unit.name, "description": unit.description},
    )
    assert "Trial unit meeting" not in [one["name"] for one in live.kinds("meeting")]
    assert SummaryTemplate.objects.filter(pk=unit.pk, enabled=True).exists()

    # The office's own kind, added with a tick, comes after the shipped ones.
    client.post(
        reverse("panel-add-summary-template"),
        {
            "name": "Arraignment day notes",
            "description": "The morning calendar, client by client.",
            "text": "Write the notes of the calendar, client by client.",
            "offered": ["meeting"],
        },
    )
    assert live.kinds("meeting")[-1]["name"] == "Arraignment day notes"
    # Disabled, a kind is not offered.
    client.post(
        reverse("panel-summary-template", args=[kind("training").pk]),
        {"action": "disable"},
    )
    assert "Training or presentation" not in [
        one["name"] for one in live.kinds("meeting")
    ]


def test_an_upgrade_keeps_the_offices_own_name_and_line(db):
    letter = kind("letter")
    letter.name = "Client letter"
    letter.description = "Ours."
    # An unedited wording from an earlier release, as an upgrade finds it.
    letter.text = "The older shipped wording."
    letter.shipped_hash = prompts.text_hash(letter.text)
    letter.save()
    SummaryTemplate.shipped()
    letter.refresh_from_db()
    # The wording follows the release; the name and the line stay the office's.
    assert letter.text == prompts.SHIPPED_SUMMARIES["letter"] and letter.version == 2
    assert letter.name == "Client letter" and letter.description == "Ours."
    # A line the app itself shipped earlier is brought to today's.
    memo = kind("dictation")
    memo.description = assistant.FORMER_DESCRIPTIONS["dictation"][0]
    memo.text = "The older shipped wording."
    memo.shipped_hash = prompts.text_hash(memo.text)
    memo.save()
    SummaryTemplate.shipped()
    memo.refresh_from_db()
    assert memo.description == "Your words typed up clean. Nothing cut, nothing added."


def test_the_migration_renames_the_dictation_memo_once_and_keeps_its_wording(db):
    """An office upgrading already has the Dictation memo, perhaps edited."""
    from django.apps import apps

    migration = import_module("core.migrations.0132_kinds_offered")
    row = kind("dictation")
    row.name = "Dictation memo"
    row.description = migration.WAS_LINE
    row.offered_for = []
    row.save_text("Our own wording for a memo.")
    row.save()
    migration.as_dictated(apps, None)
    row.refresh_from_db()
    assert row.name == "As dictated" and row.offered_for == ["dictation"]
    assert row.description == "Your words typed up clean. Nothing cut, nothing added."
    assert row.text == "Our own wording for a memo." and row.version == 2
    # An office that had reworded its line, or renames it later, keeps that.
    row.name, row.description = "Typed up", "Ours."
    row.save()
    migration.as_dictated(apps, None)
    row.refresh_from_db()
    assert (row.name, row.description) == ("Typed up", "Ours.")


# Written out, not summarised ----------------------------------------------------


def an_engine(monkeypatch):
    monkeypatch.setattr(engine, "is_reachable", lambda: True)
    monkeypatch.setattr(engine, "address", lambda: "http://gideon-generator:8000/v1")
    asked = []

    def complete(messages, **options):
        asked.append({"messages": messages, **options})
        return {
            "text": "Dear colleague,\n\nI write about the hearing.",
            "finish_reason": "stop",
            "input_tokens": 100,
            "output_tokens": 40,
            "model": "the-model",
        }

    monkeypatch.setattr(engine, "complete", complete)
    return asked


def written(recording, person, key: str, length: str = "detailed") -> Summary:
    template = kind(key)
    summary = Summary.objects.create(
        recording=recording,
        asked_by=person,
        template=template,
        template_name=template.name,
        template_version=template.version,
        length=length,
    )
    assistant.write_summary(summary.pk)
    return summary


def test_the_written_out_kinds_are_the_three_that_write_the_words_out(db):
    assert sorted(prompts.WRITTEN_OUT) == ["dictation", "letter", "memo_to_file"]
    for key in prompts.WRITTEN_OUT:
        assert "do not summarise" in prompts.SHIPPED_SUMMARIES[key]
        assert kind(key).written_out
    for key in ("file_note", "field_notes", "unit_meeting", "standard"):
        assert not kind(key).written_out
    # Only the shipped ones: an office's own template keeps its length.
    own = SummaryTemplate.objects.create(name="Ours", text="Write it.", key="")
    assert not own.written_out
    assert prompts.length_line("detailed", 2.0, written_out=True) == (
        prompts.WRITTEN_OUT_LINE
    )
    assert "words" not in prompts.WRITTEN_OUT_LINE


def test_a_dictation_written_out_is_given_no_length_and_room_for_all_of_it(
    ana, monkeypatch
):
    asked = an_engine(monkeypatch)
    # About half an hour of dictation: under the size where a summary grows,
    # and far more words than the 1,500 a Detailed one is asked for.
    recording = transcribed(live.start(ana, None, dictation=True), lines=200)
    read = prompts.tokens(prompts.render(prompts.lines_of(recording.transcript)))
    assert 3500 < read <= prompts.SUMMARY_GROWS_PAST

    for key in sorted(prompts.WRITTEN_OUT):
        written(recording, ana, key)
        call = asked[-1]
        said = call["messages"][-1]["content"]
        assert prompts.WRITTEN_OUT_LINE in said
        assert "1,500 words" not in said and "Keep the whole summary" not in said
        # Room for the whole transcript again, and the time to write it.
        assert call["max_completion_tokens"] == read
        assert call["timeout"] > 300
    # Whatever length was chosen on the Summary tab.
    written(recording, ana, "dictation", length="short")
    assert prompts.WRITTEN_OUT_LINE in asked[-1]["messages"][-1]["content"]
    assert asked[-1]["max_completion_tokens"] == read

    # A kind that lays the words out under headings keeps its length, as
    # every summary does.
    written(recording, ana, "file_note")
    call = asked[-1]
    assert prompts.LENGTH_LINES["detailed"] in call["messages"][-1]["content"]
    assert call["max_completion_tokens"] == 3500 and call["timeout"] == 300

    # A short dictation is given the ordinary room, never less.
    short = transcribed(live.start(ana, None, dictation=True), lines=3)
    written(short, ana, "letter")
    assert asked[-1]["max_completion_tokens"] == 3500 and asked[-1]["timeout"] == 300


def test_one_too_long_to_fit_whole_is_given_what_any_summary_is(ana, monkeypatch):
    asked = an_engine(monkeypatch)
    recording = transcribed(live.start(ana, None, dictation=True), lines=200)
    read = prompts.tokens(prompts.render(prompts.lines_of(recording.transcript)))
    # An engine with room to read it, but not to write all of it again.
    monkeypatch.setattr(engine, "window", lambda: read + 6000)
    summary = written(recording, ana, "dictation")
    summary.refresh_from_db()
    assert summary.state == assistant.DONE
    call = asked[-1]
    assert prompts.WRITTEN_OUT_LINE in call["messages"][-1]["content"]
    assert call["max_completion_tokens"] == 3500

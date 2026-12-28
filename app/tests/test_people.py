"""People: inside a Case a Speaker's name means a person.

The rules checked here: naming a Speaker in a Case makes or joins a Person and
a label never does; rename and merge reach every Recording of the Case and
delete puts the Speakers back to Speaker 1, Speaker 2; the AI assistant's
Suggest names reads the People first and drops a name nothing in the
Transcript backs; the Speakers tab renders, and the Role reaches the viewer's
badges and the Word export. Every audit row is checked never to carry a name.
"""

from __future__ import annotations

import json

import pytest
from core import assistant, people, prompts, queue, settings_store
from core.audit import Row
from core.cases import Case
from core.jobs import Segment, Transcript
from core.models import User
from core.people import Person
from core.recordings import Batch, MediaState, Recording
from tests.helpers import signed_in

PASSWORD = "a-long-enough-password"


@pytest.fixture
def owner(db):
    return User.objects.create_local_admin("case-owner", PASSWORD)


@pytest.fixture
def a_case(owner):
    # Cases, and so People, exist only while Folder management is On.
    settings_store.set_to("folder_management", True)
    return Case.objects.create(owner=owner, name="Ramirez")


def a_recording(owner, case, title="an interview", speakers=("Speaker 1", "Speaker 2")):
    recording = Recording.objects.create(
        batch=Batch.objects.create(user=owner),
        user=owner,
        case=case,
        title=title,
        original_filename="interview.m4a",
        media_state=MediaState.READY,
        duration_seconds=900.0,
        diarize=True,
    )
    transcript = Transcript.objects.create(recording=recording, language="en")
    lines = (
        (0.0, speakers[0], "SPEAKER_00", "This is Detective Ruiz."),
        (12.4, speakers[1], "SPEAKER_01", "Thanks, Maria."),
        (724.0, speakers[0], "SPEAKER_00", "Tell me about the car."),
    )
    for start, speaker, label, text in lines:
        Segment.objects.create(
            transcript=transcript,
            start=start,
            end=start + 5,
            text=text,
            speaker=speaker,
            speaker_label=label,
        )
    return recording


def names_in(recording) -> set[str]:
    return set(
        Segment.objects.filter(transcript__recording=recording).values_list(
            "speaker", flat=True
        )
    )


def no_name_in_the_audit(*names):
    for row in Row.objects.filter(category="cases"):
        text = json.dumps(row.details) + (row.object_label or "")
        for name in names:
            assert name not in text, (row.event, text)


# Naming makes a Person ------------------------------------------------------------


@pytest.mark.django_db
def test_naming_a_speaker_in_a_case_makes_a_person_and_a_label_does_not(owner, a_case):
    recording = a_recording(owner, a_case)
    assert people.on_named(recording, "Speaker 3", by=owner, how="test") is None
    made = people.on_named(recording, "Detective Ruiz", by=owner, how="test")
    assert made is not None and made.case == a_case
    # The same name, in any case of letters, joins rather than doubles.
    again = people.on_named(recording, "detective ruiz", by=owner, how="test")
    assert again.pk == made.pk
    assert Person.objects.filter(case=a_case).count() == 1
    row = Row.objects.get(category="cases", event="Person added")
    assert row.details["how"] == "test"
    no_name_in_the_audit("Ruiz")


@pytest.mark.django_db
def test_a_workspace_recording_makes_no_person(owner):
    recording = a_recording(owner, None)
    assert people.on_named(recording, "Detective Ruiz", by=owner, how="test") is None
    assert Person.objects.count() == 0


@pytest.mark.django_db
def test_a_recording_moved_in_brings_its_named_speakers(owner, a_case):
    recording = a_recording(owner, a_case, speakers=("Detective Ruiz", "Speaker 2"))
    assert people.moved_in(recording, by=owner) == 1
    assert [one.name for one in a_case.people.all()] == ["Detective Ruiz"]


@pytest.mark.django_db
def test_the_viewer_rename_and_an_accepted_suggestion_reach_the_case(
    owner, a_case, client
):
    recording = a_recording(owner, a_case)
    signed_in(client, owner)
    answer = client.post(
        f"/recording/{recording.pk}/speakers",
        data=json.dumps({"from": "Speaker 1", "to": "Detective Ruiz"}),
        content_type="application/json",
    )
    assert answer.status_code == 200
    assert Person.objects.get(case=a_case).name == "Detective Ruiz"


# The tab's acts reach every recording ----------------------------------------------


@pytest.mark.django_db
def test_rename_reaches_every_recording_and_refuses_a_taken_name(owner, a_case):
    first = a_recording(owner, a_case, "first", speakers=("Ruiz", "Speaker 2"))
    second = a_recording(owner, a_case, "second", speakers=("Ruiz", "Maria"))
    ruiz, _ = people.join_or_create(a_case, "Ruiz", by=owner, how="test")
    maria, _ = people.join_or_create(a_case, "Maria", by=owner, how="test")

    assert people.rename(ruiz, "Detective Ruiz", by=owner) == 4
    assert names_in(first) == {"Detective Ruiz", "Speaker 2"}
    assert names_in(second) == {"Detective Ruiz", "Maria"}
    with pytest.raises(ValueError):
        people.rename(ruiz, "maria", by=owner)
    no_name_in_the_audit("Ruiz", "Maria")


@pytest.mark.django_db
def test_merge_renames_the_merged_persons_speakers_and_keeps_the_notes(owner, a_case):
    first = a_recording(owner, a_case, "first", speakers=("Ruiz", "Speaker 2"))
    second = a_recording(owner, a_case, "second", speakers=("D. Ruiz", "Maria"))
    ruiz, _ = people.join_or_create(a_case, "Ruiz", by=owner, how="test", notes="Lead.")
    other, _ = people.join_or_create(
        a_case, "D. Ruiz", by=owner, how="test", notes="Also on the second call."
    )

    changed, recordings = people.merge(other, ruiz, by=owner)
    assert (changed, recordings) == (2, 1)
    assert names_in(first) == {"Ruiz", "Speaker 2"}
    assert names_in(second) == {"Ruiz", "Maria"}
    ruiz.refresh_from_db()
    assert ruiz.notes == "Lead.\n\nD. Ruiz: Also on the second call."
    assert not Person.objects.filter(pk=other.pk).exists()
    no_name_in_the_audit("Ruiz")


@pytest.mark.django_db
def test_delete_puts_the_speakers_back_to_their_labels(owner, a_case):
    recording = a_recording(owner, a_case, speakers=("Detective Ruiz", "Maria"))
    ruiz, _ = people.join_or_create(a_case, "Detective Ruiz", by=owner, how="test")
    assert people.delete(ruiz, by=owner) == 2
    assert names_in(recording) == {"Speaker 1", "Maria"}


@pytest.mark.django_db
def test_unname_works_out_the_labels_per_side_as_at_storage(owner, a_case):
    recording = a_recording(owner, a_case, speakers=("Maria", "Speaker 1"))
    # Maria carries SPEAKER_00, the first label; she goes back to Speaker 1 and
    # the other speaker, whose label is SPEAKER_01, is Speaker 2 again.
    assert queue.unname(recording.transcript, "maria") == 2
    assert names_in(recording) == {"Speaker 1"}
    assert queue.unname(recording.transcript, "Speaker 1") == 3
    assert names_in(recording) == {"Speaker 1", "Speaker 2"}


@pytest.mark.django_db
def test_the_tab_posts_add_rename_edit_merge_and_delete(owner, a_case, client):
    a_recording(owner, a_case, speakers=("Ruiz", "Speaker 2"))
    signed_in(client, owner)
    tab = f"/case/{a_case.pk}?tab=speakers"

    added = client.post(f"/case/{a_case.pk}/people", {"name": "Ruiz", "role": "Agent"})
    assert added.status_code == 302 and added["Location"] == tab
    ruiz = Person.objects.get(case=a_case)
    assert ruiz.role == "Agent"

    # The same name again is refused, and the tab says so once.
    client.post(f"/case/{a_case.pk}/people", {"name": "ruiz"})
    page = client.get(tab)
    assert b"is already in this case" in page.content
    assert b"is already in this case" not in client.get(tab).content
    assert Person.objects.filter(case=a_case).count() == 1

    client.post(f"/person/{ruiz.pk}", {"action": "edit", "role": "", "notes": "Lead."})
    ruiz.refresh_from_db()
    assert (ruiz.role, ruiz.notes) == ("", "Lead.")

    client.post(f"/person/{ruiz.pk}", {"action": "rename", "name": "Detective Ruiz"})
    ruiz.refresh_from_db()
    assert ruiz.name == "Detective Ruiz"

    client.post(f"/case/{a_case.pk}/people", {"name": "D. Ruiz"})
    other = Person.objects.get(case=a_case, name="D. Ruiz")
    client.post(f"/person/{other.pk}", {"action": "merge", "into": str(ruiz.pk)})
    assert not Person.objects.filter(pk=other.pk).exists()

    client.post(f"/person/{ruiz.pk}", {"action": "delete"})
    assert Person.objects.filter(case=a_case).count() == 0


@pytest.mark.django_db
def test_the_tab_renders_the_people_and_the_unnamed(owner, a_case, client):
    recording = a_recording(owner, a_case, speakers=("Detective Ruiz", "Speaker 2"))
    people.join_or_create(
        a_case, "Detective Ruiz", by=owner, how="test", role="Agent", notes="Lead."
    )
    signed_in(client, owner)
    page = client.get(f"/case/{a_case.pk}?tab=speakers")
    assert page.status_code == 200
    text = page.content.decode()
    assert 'Speakers <span class="count">1</span>' in text
    assert (
        "1 person is named in this case. 0 of 1 recording has every speaker "
        "named; 1 still has a speaker without a name."
    ) in text
    assert "Detective Ruiz" in text and "Agent" in text and "Lead." in text
    assert f"/recording/{recording.pk}?t=0.0" in text
    assert "1 speaker</td>" in text
    # The other tabs count the people too, for the tab's label.
    front = client.get(f"/case/{a_case.pk}").content.decode()
    assert 'Speakers <span class="count">1</span>' in front


# The tab on a large case (v1.257.0; the drawing
# phase-5-speakers-tab-large-case.html) ---------------------------------------------


@pytest.mark.django_db
def test_the_headline_counts_recordings_not_speakers(owner, a_case, client):
    """Six unnamed Speakers on three recordings were "6 voices to name",
    which read as six people. The tile counts the recordings, and says the
    Speakers are counted recording by recording."""
    for n in range(3):
        a_recording(owner, a_case, f"Call {n}")
    named = a_recording(owner, a_case, "Named", speakers=("Ruiz", "Maria"))
    signed_in(client, owner)
    text = client.get(f"/case/{a_case.pk}?tab=speakers").content.decode()
    assert "voices to name" not in text and "voice to name" not in text
    assert "3 recordings to name</div>" in text
    assert "1 of 4 recordings have every speaker named" in text
    assert 'style="width: 25%"' in text
    assert (
        "6 unnamed speakers between them, counted recording by recording: one "
        "person heard on forty recordings counts forty times. It is not a "
        "count of people."
    ) in text
    assert "0 people are named in this case. 1 of 4 recordings have every" in text
    # Name the next one goes to the recording with the most talk, and the
    # named recording is not in the list.
    assert "Name the next one</a>" in text and 'href="#to-name"' in text
    assert f"/recording/{named.pk}/speakers" not in text


@pytest.mark.django_db
def test_a_single_recording_to_name_says_so_plainly(owner, a_case, client):
    a_recording(owner, a_case, "Only")
    signed_in(client, owner)
    text = client.get(f"/case/{a_case.pk}?tab=speakers").content.decode()
    assert "1 recording to name</div>" in text
    assert "2 unnamed speakers on it" in text and "count of people" not in text


@pytest.mark.django_db
def test_a_card_says_how_many_recordings_and_lists_them_on_a_press(
    owner, a_case, client
):
    """A card carried a chip for every recording, each name cut short. It
    says the count in one line; the list is inside it, whole names with the
    time of the first line, and a find box once it is long."""
    made = [
        a_recording(
            owner, a_case, f"Interview room four, part {n:02d}", ("Ruiz", "Speaker 2")
        )
        for n in range(9)
    ]
    people.join_or_create(a_case, "Ruiz", by=owner, how="test")
    people.join_or_create(a_case, "Nobody Yet", by=owner, how="test")
    signed_in(client, owner)
    text = client.get(f"/case/{a_case.pk}?tab=speakers").content.decode()
    assert 'class="where"' not in text
    assert ">Heard on 9 recordings</summary>" in text
    assert 'placeholder="Find among 9"' in text
    assert (
        f'<a href="/recording/{made[0].pk}?t=0.0" title="Open Interview room '
        'four, part 00 at their first line">Interview room four, part 00</a>'
        "<span>first at 0:00</span>"
    ) in text
    assert "Not heard on any recording yet" in text
    assert 'data-name="ruiz"' in text and 'data-find-for="people"' in text


@pytest.mark.django_db
def test_the_recordings_to_name_are_a_table_with_who_is_named_so_far(
    owner, a_case, client
):
    nobody = a_recording(owner, a_case, "Nobody named")
    partly = a_recording(owner, a_case, "Partly named", ("Detective Ruiz", "Speaker 2"))
    a_recording(owner, a_case, "All named", ("Detective Ruiz", "Maria"))
    # The Call system is never a person: it is not among the named.
    Segment.objects.create(
        transcript=partly.transcript,
        start=1.0,
        end=4.0,
        text="This call is recorded.",
        speaker="Call system",
        speaker_label="CALL_SYSTEM",
    )
    signed_in(client, owner)
    shown = client.get(f"/case/{a_case.pk}?tab=speakers").context
    rows = {one["recording"].pk: one for one in shown["to_name"]}
    assert set(rows) == {nobody.pk, partly.pk}
    assert rows[partly.pk]["named"] == ["Detective Ruiz"]
    assert (rows[partly.pk]["left"], rows[nobody.pk]["left"]) == (1, 2)
    assert rows[nobody.pk]["named"] == []
    assert shown["to_name_counts"] == {"all": 2, "none": 1, "some": 1}
    assert (shown["needs"]["recordings"], shown["needs"]["done"]) == (3, 1)
    text = client.get(f"/case/{a_case.pk}?tab=speakers").content.decode()
    assert 'id="to-name-tbl"' in text and "Recordings to name</h2>" in text
    assert "Unnamed speakers, by recording" not in text
    assert ">Nobody named 1</button>" in text and ">Partly named 1</button>" in text
    assert 'data-kind="some" data-talk="0" data-left="1"' in text
    assert ">nobody yet</td>" in text and ">Name them</a>" in text
    # The row opens the transcript at its first unnamed speaker (v1.260.0).
    assert f'<a href="/recording/{partly.pk}?name=next" title="Partly named">' in text


@pytest.mark.django_db
def test_with_every_speaker_named_the_tab_says_so(owner, a_case, client):
    a_recording(owner, a_case, "All named", ("Detective Ruiz", "Maria"))
    people.join_or_create(a_case, "Detective Ruiz", by=owner, how="test")
    signed_in(client, owner)
    text = client.get(f"/case/{a_case.pk}?tab=speakers").content.decode()
    assert (
        "1 person is named in this case. Every speaker on its 1 recording has a name."
    ) in text
    assert "to name</div>" not in text and 'id="to-name-tbl"' not in text
    assert "Every speaker in this case has a name." in text
    assert "Nothing waits on you in this case." in text


@pytest.mark.django_db
def test_the_tab_is_gone_while_folder_management_is_off(owner, a_case, client):
    signed_in(client, owner)
    settings_store.set_to("folder_management", False)
    assert client.get(f"/case/{a_case.pk}?tab=speakers").status_code == 404
    assert client.post(f"/case/{a_case.pk}/people", {"name": "Ruiz"}).status_code == 404


# The Role reaches the viewer and the export -------------------------------------------


@pytest.mark.django_db
def test_the_role_shows_in_the_viewer_and_the_list_offers_the_people(
    owner, a_case, client
):
    recording = a_recording(owner, a_case, speakers=("Detective Ruiz", "Speaker 2"))
    people.join_or_create(a_case, "Detective Ruiz", by=owner, how="test", role="Agent")
    signed_in(client, owner)
    text = client.get(f"/recording/{recording.pk}").content.decode()
    assert '<span class="pill role">Agent</span>' in text
    # The rename box that listed the people under the chips is withdrawn
    # (v1.260.0) for the list that asks who a whole speaker is; the people
    # reach the page through that list's own answer.
    assert 'id="rename-box"' not in text and 'id="people-pick"' not in text
    assert "datalist" not in text
    said = client.get(f"/recording/{recording.pk}/picker?for=Speaker 2").json()
    assert [
        (one["name"], one["role"], one["recordings"], one["here"])
        for one in said["whole"]["everyone"]
    ] == [("Detective Ruiz", "Agent", 1, True)]


@pytest.mark.django_db
def test_a_workspace_viewer_has_no_rename_box(owner, client):
    recording = a_recording(owner, None)
    signed_in(client, owner)
    text = client.get(f"/recording/{recording.pk}").content.decode()
    assert 'id="rename-box"' not in text


@pytest.mark.django_db
def test_the_word_export_fills_the_role_column_inside_a_case(owner, a_case):
    from io import BytesIO

    from core import exports
    from docx import Document

    recording = a_recording(owner, a_case, speakers=("Detective Ruiz", "Speaker 2"))
    people.join_or_create(a_case, "Detective Ruiz", by=owner, how="test", role="Agent")
    document = Document(BytesIO(exports.word(recording, "case-owner")))
    cells = [
        cell.text
        for table in document.tables
        for row in table.rows
        for cell in row.cells
    ]
    assert "Agent" in cells


# What Suggest names reads ----------------------------------------------------------


@pytest.mark.django_db
def test_known_names_lists_the_people_first_then_the_vocabularies(owner, a_case):
    recording = a_recording(owner, a_case)
    recording.vocabulary = ["Maria Lopez", "Detective Ruiz"]
    recording.save(update_fields=["vocabulary"])
    settings_store.set_to("office_vocabulary", "Maria Lopez\nRamirez")
    people.join_or_create(a_case, "Detective Ruiz", by=owner, how="test", role="Agent")
    assert people.known_names(recording) == [
        "Detective Ruiz (Agent)",
        "Maria Lopez",
        "Ramirez",
    ]


def test_known_in_counts_the_recordings_a_person_speaks_in(owner, a_case):
    """v1.114.0: a suggested name's card says "In this case already, in 2
    recordings" from this count; a name the case has not met, and a
    recording outside a case, count nothing."""
    first = a_recording(owner, a_case)
    second = a_recording(owner, a_case)
    people.join_or_create(a_case, "Detective Ruiz", by=owner, how="test")
    assert people.known_in(first, "Detective Ruiz") == 0
    for recording in (first, second):
        recording.transcript.segments.filter(speaker="Speaker 1").update(
            speaker="Detective Ruiz"
        )
    assert people.known_in(first, "detective ruiz") == 2
    assert people.known_in(first, "Nobody Yet") == 0
    assert people.known_in(first, "") == 0


def test_the_evidence_finds_introductions_and_addresses():
    lines = [
        prompts.Line(1, 1, 0.0, "Speaker 1", "This is Detective Ruiz, good morning."),
        prompts.Line(2, 2, 12.4, "Speaker 2", "Thanks, Maria, I understand."),
        prompts.Line(3, 3, 20.0, "Speaker 1", "Yes sir, I am sure of it."),
    ]
    found = prompts.evidence(lines)
    assert [(one["kind"], one["speaker"], one["name"]) for one in found] == [
        ("introduces", "Speaker 1", "Ruiz"),
        ("addresses", "Speaker 2", "Maria"),
    ]
    assert prompts.backed_by_evidence("Detective Ruiz", found)
    assert prompts.backed_by_evidence("Maria Lopez", found)
    assert not prompts.backed_by_evidence("Carlos", found)


def test_a_name_without_evidence_is_dropped_and_a_role_is_kept():
    lines = [
        prompts.Line(1, 1, 0.0, "Speaker 1", "This is Detective Ruiz."),
        prompts.Line(2, 2, 12.4, "Speaker 2", "Thanks, Maria."),
    ]
    found = prompts.evidence(lines)
    raw = [
        {
            "speaker": "Speaker 1",
            "name": "Detective Ruiz",
            "kind": "name",
            "confidence": "high",
            "line": 1,
            "quote": "This is Detective Ruiz.",
        },
        {
            "speaker": "Speaker 2",
            "name": "Carlos",
            "kind": "name",
            "confidence": "high",
            "line": 2,
            "quote": "Thanks, Maria.",
        },
    ]
    kept = prompts.keep_suggestions(
        raw, ["Speaker 1", "Speaker 2"], set(), lines, found
    )
    assert [one["name"] for one in kept] == ["Detective Ruiz"]
    raw[1]["name"], raw[1]["kind"] = "Interviewer", "role"
    kept = prompts.keep_suggestions(
        raw, ["Speaker 1", "Speaker 2"], set(), lines, found
    )
    assert [one["name"] for one in kept] == ["Detective Ruiz", "Interviewer"]


def test_a_name_a_speaker_calls_someone_by_is_never_their_own():
    """v1.105.0: on the office's copy three name suggestions in nine were for
    the speaker who said "Hey ..." to someone else. The evidence was held
    and its direction ignored. A name is kept only when the speaker says it
    of themselves or a different speaker calls someone by it; the line shown
    is the app's evidence; with three voices, who was spoken to is a guess,
    so the app says medium. "Hey Tony" with no comma is evidence too."""
    lines = [
        prompts.Line(1, 1, 0.0, "Speaker 1", "Hey Tony come over here."),
        prompts.Line(2, 2, 4.0, "Speaker 2", "What is it?"),
        prompts.Line(3, 3, 8.0, "Speaker 3", "Hi, I'm Maria Lopez."),
        prompts.Line(4, 4, 12.0, "Speaker 1", "Thanks Maria."),
    ]
    found = prompts.evidence(lines)
    assert [(one["kind"], one["speaker"], one["name"]) for one in found] == [
        ("addresses", "Speaker 1", "Tony"),
        ("introduces", "Speaker 3", "Maria Lopez"),
        ("addresses", "Speaker 1", "Maria"),
    ]
    told = prompts.evidence_lines(found)
    assert "Speaker 1 calls someone else Tony (so Tony is not Speaker 1)" in told
    assert "Speaker 3 introduces themselves as Maria Lopez" in told

    def suggested(speaker, name, line):
        return {
            "speaker": speaker,
            "name": name,
            "kind": "name",
            "confidence": "high",
            "line": line,
            "quote": "the engine's own pick",
        }

    unnamed = ["Speaker 1", "Speaker 2", "Speaker 3"]
    kept = prompts.keep_suggestions(
        [
            suggested("Speaker 1", "Tony", 1),
            suggested("Speaker 3", "Maria Lopez", 3),
        ],
        unnamed,
        set(),
        lines,
        found,
    )
    assert [(one["speaker"], one["name"], one["basis"]) for one in kept] == [
        ("Speaker 3", "Maria Lopez", "introduces")
    ]
    assert kept[0]["confidence"] == "high" and kept[0]["quote"] == lines[2].text
    (tony,) = prompts.keep_suggestions(
        [suggested("Speaker 2", "Tony", 2)], unnamed, set(), lines, found
    )
    assert (tony["basis"], tony["confidence"]) == ("addressed", "medium")
    assert tony["line"] == 1 and tony["quote"] == "Hey Tony come over here."
    # A name somebody else says of themselves is theirs, whoever is thanked.
    assert not prompts.keep_suggestions(
        [suggested("Speaker 2", "Maria", 4)], unnamed, set(), lines, found
    )
    # Two voices: the one spoken to can only be the other, and high stands.
    pair = lines[:2]
    (tony,) = prompts.keep_suggestions(
        [suggested("Speaker 2", "Tony", 2)],
        ["Speaker 1", "Speaker 2"],
        set(),
        pair,
        prompts.evidence(pair),
    )
    assert (tony["basis"], tony["confidence"]) == ("addressed", "high")
    # The wording says it, and the template is re-shipped.
    assert "belongs to the person spoken to" in prompts.SUGGESTIONS
    assert "never the name they call someone else by" in prompts.SUGGESTIONS_FORMAT
    assert (
        prompts.text_hash(prompts.SUGGESTIONS)
        in prompts.SHIPPED_HISTORY["prompt:suggestions"]
    )


@pytest.mark.django_db
def test_suggest_names_tells_the_engine_the_people_the_roles_and_the_evidence(
    owner, a_case, monkeypatch
):
    from core import engine
    from core.assistant import SuggestionRun

    recording = a_recording(owner, a_case)
    people.join_or_create(a_case, "Maria Lopez", by=owner, how="test", role="Client")
    settings_store.set_to("assistant_available", True)
    settings_store.set_to("suggestions_available", True)
    monkeypatch.setattr(engine, "is_reachable", lambda: True)
    monkeypatch.setattr(engine, "address", lambda: "http://gideon-generator:8000/v1")
    asked = []

    def complete(messages, **options):
        asked.append(messages)
        return {
            "text": json.dumps({"suggestions": []}),
            "finish_reason": "stop",
            "input_tokens": 1,
            "output_tokens": 1,
            "model": "the-model",
        }

    monkeypatch.setattr(engine, "complete", complete)
    run = SuggestionRun.objects.create(transcript=recording.transcript, asked_by=owner)
    assistant.suggest_names(run.pk)
    user_message = asked[0][-1]["content"]
    assert "Known names: Maria Lopez (Client)" in user_message
    assert "Roles to choose from:" in user_message
    assert "Evidence found in the transcript:" in user_message
    assert "Ruiz" in user_message and "Maria" in user_message


def test_the_suggestion_method_setting_is_gone():
    # A list with the one choice "evidence", read by nothing: it left the AI
    # assistant page in v1.315.0. Speaker suggestions keeps its switch.
    assert "suggestion_method" not in settings_store.DEFINITIONS
    assert "suggestions_available" in settings_store.DEFINITIONS

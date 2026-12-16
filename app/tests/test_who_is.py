"""Who a whole speaker is (v1.260.0; Phase 5 chapter 3; the drawing
phase-5-naming-in-the-app.html): one list from a chip, a name on a line and
a line's speaker button, the Case's People by how alike their voices sound;
the line that says what a naming did; the tab's links to the transcript."""

import json
from pathlib import Path

import pytest
from core import settings_store, viewer, voice_prints
from core.people import Person
from tests.helpers import signed_in
from tests.test_people import a_case, a_recording, owner  # noqa: F401
from tests.test_voice_prints import (  # noqa: F401
    a_check,
    a_print,
    label_print,
    part,
    remembering,
)

HERE = Path(__file__).resolve().parents[1]
ROOT = HERE.parent


def a_case_with_voices(owner, a_case):  # noqa: F811
    """Dana taught on two calls, Tom on one, Ana with no voice kept; a third
    call with two unnamed Speakers whose prints are Dana's and Tom's."""
    first = a_recording(
        owner, a_case, title="Call 1", speakers=("Dana Reyes", "Tom Hale")
    )
    second = a_recording(
        owner, a_case, title="Call 2", speakers=("Dana Reyes", "Speaker 2")
    )
    Person.objects.create(
        case=a_case,
        name="Dana Reyes",
        role="Client",
        voice_print=a_print(
            (str(first.pk), part(1)), (str(second.pk), part(1, voice_prints.VOICE))
        ),
    )
    Person.objects.create(
        case=a_case, name="Tom Hale", voice_print=a_print((str(first.pk), part(2)))
    )
    Person.objects.create(case=a_case, name="Ana Bell")
    recording = a_recording(
        owner, a_case, title="Call 3", speakers=("Speaker 1", "Speaker 2")
    )
    a_check(recording, {"Speaker 1": label_print(1), "Speaker 2": label_print(2)})
    return first, second, recording


@pytest.mark.django_db
def test_how_alike_is_said_by_the_rule_a_match_is_rated_by(
    owner,  # noqa: F811
    a_case,  # noqa: F811
    remembering,  # noqa: F811
):
    first, second, recording = a_case_with_voices(owner, a_case)
    transcript = recording.transcript
    dana = Person.objects.get(name="Dana Reyes")
    tom = Person.objects.get(name="Tom Hale")
    ana = Person.objects.get(name="Ana Bell")
    one = voice_prints.alike(transcript, "Speaker 1")
    # Dana's own voice, heard long, a print from two recordings: very like.
    assert one[dana.pk]["word"] == voice_prints.VERY and one[dana.pk]["bar"] >= 95
    # Another voice altogether is under the alarm's line.
    assert one[tom.pk]["word"] == voice_prints.NOT and one[tom.pk]["bar"] <= 35
    # Nobody without a kept voice is given a word.
    assert ana.pk not in one
    # Tom's own voice against a print from one recording: a bit like at most.
    two = voice_prints.alike(transcript, "Speaker 2")
    assert two[tom.pk]["word"] == voice_prints.BIT
    # A print taught on another kind of recording is never above a bit like.
    for taught in (first, second):
        taught.recording_type = "Jail call"
        taught.save(update_fields=["recording_type"])
    recording.recording_type = "Body camera"
    recording.save(update_fields=["recording_type"])
    crossed = voice_prints.alike(transcript, "Speaker 1")
    assert crossed[dana.pk]["word"] == voice_prints.BIT
    # A Speaker the recording keeps no print of, and the switch off: nothing.
    assert voice_prints.alike(transcript, "Speaker 9") == {}
    settings_store.set_to("remember_voices", False)
    assert voice_prints.alike(transcript, "Speaker 1") == {}


@pytest.mark.django_db
def test_the_list_orders_the_cases_people_by_voice_then_by_name(
    owner,  # noqa: F811
    a_case,  # noqa: F811
    remembering,  # noqa: F811
    client,
):
    _, _, recording = a_case_with_voices(owner, a_case)
    signed_in(client, owner)
    said = client.get(f"/recording/{recording.pk}/picker?for=Speaker 1").json()
    whole = said["whole"]
    assert (whole["speaker"], whole["named"], whole["lines"]) == ("Speaker 1", False, 2)
    assert [one["name"] for one in whole["everyone"]] == [
        "Dana Reyes",
        "Tom Hale",
        "Ana Bell",
    ]
    dana, tom, ana = whole["everyone"]
    assert dana["voice"]["word"] == "very" and tom["voice"]["word"] == "not"
    assert ana["voice"] is None and ana["recordings"] == 0
    # The score itself never leaves the server, only its word and its bar.
    assert set(dana["voice"]) == {"word", "bar"} and "_score" not in dana
    assert dana["recordings"] == 2 and dana["here"] is False and dana["now"] is False
    assert dana["sample"]["title"] in ("Call 1", "Call 2")
    # The picker as it was is still there beside it, for one line.
    assert [one["name"] for one in said["on_call"]] == ["Speaker 1", "Speaker 2"]
    assert said["on_call"][0]["named"] is False
    # Asked of nobody, or of a name not on the recording: the picker alone.
    assert client.get(f"/recording/{recording.pk}/picker").json()["whole"] is None
    gone = client.get(f"/recording/{recording.pk}/picker?for=Speaker 9").json()
    assert gone["whole"] is None
    # With no voice kept the list is the Case's People by name, no word said.
    settings_store.set_to("remember_voices", False)
    plain = client.get(f"/recording/{recording.pk}/picker?for=Speaker 1").json()
    assert [one["name"] for one in plain["whole"]["everyone"]] == [
        "Ana Bell",
        "Dana Reyes",
        "Tom Hale",
    ]
    assert all(one["voice"] is None for one in plain["whole"]["everyone"])


@pytest.mark.django_db
def test_the_line_above_the_transcript_says_what_a_naming_did(
    owner,  # noqa: F811
    a_case,  # noqa: F811
    client,
):
    a_recording(owner, a_case, title="Call 1", speakers=("Dana Reyes", "Tom Hale"))
    Person.objects.create(case=a_case, name="Dana Reyes", role="Client")
    recording = a_recording(
        owner, a_case, title="Call 2", speakers=("Speaker 1", "Speaker 2")
    )
    transcript = recording.transcript
    signed_in(client, owner)
    assert viewer.last_change_told(transcript) == {}
    answer = client.post(
        f"/recording/{recording.pk}/speakers",
        data=json.dumps({"from": "Speaker 1", "to": "Dana Reyes"}),
        content_type="application/json",
    )
    assert answer.status_code == 200
    transcript.refresh_from_db()
    told = viewer.last_change_told(transcript)
    assert told["words"] == (
        "Speaker 1 is now Dana Reyes on this recording: 2 lines. "
        "Dana Reyes is heard on 2 recordings in this case. "
        "1 speaker left to name here."
    )
    assert told["tab_url"] == f"/case/{a_case.pk}?tab=speakers"
    page = client.get(f"/recording/{recording.pk}").content.decode()
    assert 'class="small muted told" id="speakers-undo-line">' in page
    assert 'data-what="renaming Speaker 1 to Dana Reyes"' in page
    assert f'<a href="/case/{a_case.pk}?tab=speakers">See the Speakers tab</a>' in page
    # One line given away: its time, whose it is now, what the Speaker keeps.
    line = transcript.segments.get(speaker="Speaker 2")
    client.post(
        f"/recording/{recording.pk}/segment/{line.pk}/speaker",
        data=json.dumps({"speaker": "Dana Reyes"}),
        content_type="application/json",
    )
    transcript.refresh_from_db()
    assert viewer.last_change_told(transcript)["words"] == (
        "The line at 0:12 is now Dana Reyes's. Speaker 2 has no line left here."
    )
    # Undo takes it back, and the line says the change before it again.
    client.post(f"/recording/{recording.pk}/speakers/undo")
    transcript.refresh_from_db()
    assert viewer.last_change_told(transcript)["words"].startswith(
        "Speaker 1 is now Dana Reyes on this recording: 2 lines."
    )
    # The last Speaker named: nobody is left.
    client.post(
        f"/recording/{recording.pk}/speakers",
        data=json.dumps({"from": "Speaker 2", "to": "Tom Hale"}),
        content_type="application/json",
    )
    transcript.refresh_from_db()
    assert viewer.last_change_told(transcript)["words"].endswith(
        "Every speaker here has a name."
    )
    # A name the recording already has: the two are one Speaker now.
    client.post(
        f"/recording/{recording.pk}/speakers",
        data=json.dumps({"from": "Tom Hale", "to": "Dana Reyes"}),
        content_type="application/json",
    )
    transcript.refresh_from_db()
    assert viewer.last_change_told(transcript)["words"].startswith(
        "Tom Hale and Dana Reyes are one speaker on this recording now, "
        "Dana Reyes: 1 line joined."
    )


@pytest.mark.django_db
def test_outside_a_case_the_line_says_the_recording_alone(owner, client):  # noqa: F811
    recording = a_recording(owner, None)
    signed_in(client, owner)
    client.post(
        f"/recording/{recording.pk}/speakers",
        data=json.dumps({"from": "Speaker 1", "to": "Pat Doe"}),
        content_type="application/json",
    )
    recording.transcript.refresh_from_db()
    told = viewer.last_change_told(recording.transcript)
    assert told == {
        "words": "Speaker 1 is now Pat Doe on this recording: 2 lines."
        " 1 speaker left to name here.",
        "tab_url": "",
    }
    page = client.get(f"/recording/{recording.pk}").content.decode()
    assert "See the Speakers tab" not in page
    said = client.get(f"/recording/{recording.pk}/picker?for=Speaker 2").json()
    assert said["in_case"] is False and said["whole"]["everyone"] == []


@pytest.mark.django_db
def test_the_pages_open_the_one_list_and_the_tab_opens_the_transcript(
    owner,  # noqa: F811
    a_case,  # noqa: F811
    client,
):
    recording = a_recording(owner, a_case, speakers=("Dana Reyes", "Speaker 2"))
    signed_in(client, owner)
    page = client.get(f"/recording/{recording.pk}").content.decode()
    # The rename box is gone; a chip says whether it still has no name.
    assert 'id="rename-box"' not in page and 'id="people-pick"' not in page
    assert 'data-name="Speaker 2" data-unnamed="1"' in page
    assert 'data-name="Dana Reyes" data-unnamed' not in page
    assert 'title="Say who this speaker is"' in page
    # The tab's naming links open the transcript at the first unnamed Speaker.
    tab = client.get(f"/case/{a_case.pk}?tab=speakers").content.decode()
    assert f'href="/recording/{recording.pk}?name=next"' in tab
    assert ">Name the next one</a>" in tab and ">Name them</a>" in tab
    assert "its transcript comes up at the first of them" in tab


def test_someone_new_keeps_its_own_columns_in_the_whole_speaker_list():
    """v1.285.1: the list's rule for a named row (a key, a dot, the name, the
    facts, a play) also matched the Someone new row, whose words then sat in
    the dot's 10 px and showed as their first letter. The row's own rule has
    to come after the list's, since the two weigh the same."""
    css = (HERE / "static" / "app.css").read_text(encoding="utf-8")
    named = css.index(".picker.who-is .opt { grid-template-columns: 22px 10px ")
    own = ".picker.who-is .opt.add { grid-template-columns: 22px minmax(0, 1fr) auto; }"
    assert own in css and css.index(own) > named


def test_the_scripts_and_the_specification_carry_the_one_list():
    page = (HERE / "static" / "viewer.js").read_text(encoding="utf-8")
    assert "function whoIs(name, index, chip, unpressed)" in page
    assert 'asked.get("name") === "next"' in page and "function nameNext" in page
    # The three ways in: the chip, the name on a line, the line's button.
    assert "whoIs(chip.dataset.name, null, chip)" in page
    assert '.closest(".who .name.who-is")' in page
    assert (
        'speakerButton.title = systemNames[segment.speaker] ? "Give this line' in page
    )
    # The rename box's script went with the box.
    assert "rename-input" not in page and "people-pick" not in page
    picker = (HERE / "static" / "picker.js").read_text(encoding="utf-8")
    for words in (
        "In this case, best voice match first",
        "In this case, no voice to compare yet",
        "Correct multiple lines",
        "Back to the whole speaker",
        "sounds very like",
        "sounds a bit like",
        "hard to tell",
        "does not sound like",
        "Hear this speaker",
    ):
        assert words in picker, words
    # The whole speaker's list has no foot since v1.284.0 (Phase 5 chapter 3,
    # "Naming line by line"): a name no longer goes on every line.
    assert "This line is not " not in picker
    assert "Names every line of this speaker on this recording, and" not in picker
    css = (HERE / "static" / "app.css").read_text(encoding="utf-8")
    assert ".picker .alike.very" in css and "#speakers-undo-line.fresh" in css
    # In front of the page (v1.260.1): the list is not put into the
    # transcript, so nothing moves to make room for it, and the page does
    # not scroll back when it closes.
    assert (
        "float: by," in page and 'float: row ? row.querySelector(".who .name")' in page
    )
    assert "if (!floated && holdRow && holdRow.isConnected)" in page
    assert "opened.floats = !!floatAt;" in picker and "function settle(" not in picker
    assert ".picker.floats { position: fixed;" in css and ".seg.in-hand" in css
    # Scrolled, the list stays where it was scrolled to (v1.260.2): its own
    # scrolling does not place it again, and a placing gives the scroll back.
    assert "opened.box.contains(event.target)) { return; }" in picker
    assert 'document.addEventListener("scroll", onScroll, true);' in picker
    assert 'document.addEventListener("scroll", place, true);' not in picker
    assert "if (box.scrollTop !== scrolled) { box.scrollTop = scrolled; }" in picker
    assert "overscroll-behavior: contain;" in css
    spec = (ROOT / "docs" / "spec" / "SPEC-PHASE-5.md").read_text(encoding="utf-8")
    assert "**Who a whole speaker is (v1.260.0;" in spec
    assert "**What a naming did (v1.260.0).**" in spec
    assert "**From the tab to the transcript (v1.260.0).**" in spec
    assert "**The list floats in front of the page (v1.260.1).**" in spec
    assert (
        ROOT / "docs" / "spec" / "mockups" / "phase-5-naming-in-the-app.html"
    ).exists()

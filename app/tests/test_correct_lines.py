"""Correct multiple lines, the question before two speakers join, and Listen
again (v1.283.0; Phase 5 chapters 2 and 3; ADR 0021 noted 2026-12-15).

Several lines go to one Speaker in one change and one Undo; a name already
on the recording joins nothing until the page has asked; a correction by
hand teaches the voice from the lines each Speaker holds now; a share that
can no longer be made is set aside; Undo of a line no longer makes a print
forget the whole recording. Nothing here needs the service: its answer is
made here, and no audit row carries a name.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest
from core import (
    settings_store,
    viewer,
    voice_prints,
    voice_relearn,
    whisperx,
)
from core.assistant import SpeakerCheck
from core.audit import Row
from core.people import Person
from tests.helpers import signed_in
from tests.test_people import a_case as _a_case  # noqa: F401
from tests.test_people import a_recording
from tests.test_people import owner as _owner  # noqa: F401
from tests.test_voice_prints import a_print, part
from tests.test_voices import VOICE_A, VOICE_B, a_call, fake_service

HERE = Path(__file__).resolve().parents[1]


@pytest.fixture
def owner(_owner):  # noqa: F811
    return _owner


@pytest.fixture
def a_case(_a_case):  # noqa: F811
    return _a_case


@pytest.fixture
def listening(db, monkeypatch):
    """The office remembers voices, the check is on, and the quarter of a
    minute is not waited out."""
    settings_store.set_to("folder_management", True)
    settings_store.set_to("remember_voices", True)
    settings_store.set_to("assistant_available", True)
    settings_store.set_to("speaker_check_available", True)
    monkeypatch.setattr(voice_relearn, "SETTLE_SECONDS", 0)
    yield
    settings_store.set_to("remember_voices", False)


def post(client, url, body):
    return client.post(url, data=json.dumps(body), content_type="application/json")


def cos(a, b) -> float:
    a, b = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    return float(a @ b / (np.linalg.norm(a) * np.linalg.norm(b)))


def lines_of(recording, name):
    return list(
        recording.transcript.segments.filter(speaker=name)
        .order_by("start")
        .values_list("pk", flat=True)
    )


# Several lines at once ------------------------------------------------------------


def test_several_lines_go_to_a_new_speaker_in_one_change(client, owner, a_case):
    recording = a_recording(owner, a_case)
    signed_in(client, owner)
    first, second, third = recording.transcript.segments.order_by("start")
    answer = post(
        client,
        f"/recording/{recording.pk}/lines/speaker",
        {"segments": [first.pk, second.pk], "fresh": True},
    )
    assert answer.status_code == 200
    assert answer.json()["changed"] == 2 and answer.json()["to"] == "Speaker 3"
    first.refresh_from_db()
    second.refresh_from_db()
    third.refresh_from_db()
    # Lines under different names go to the one new Speaker; the rest stay.
    assert first.speaker == second.speaker == "Speaker 3"
    assert third.speaker == "Speaker 1"
    transcript = recording.transcript
    transcript.refresh_from_db()
    assert len(transcript.speaker_changes) == 1
    last = transcript.speaker_changes[-1]
    assert last["lines"] and last["fresh"] and len(last["moves"]) == 2
    told = viewer.last_change_told(transcript)["words"]
    assert "2 lines from 0:00 to 0:12 are now Speaker 3's." in told
    assert "Speaker 1 keeps 1 line here." in told
    assert "Speaker 2 has no line left here." in told
    assert "a new speaker with no name yet" in told
    assert viewer.last_change_line(transcript) == "giving 2 lines to Speaker 3"
    # One row, counts only.
    row = Row.objects.get(event="Speaker changed on several lines")
    assert row.details["segments_changed"] == 2 and row.details["new_speaker"] is True
    assert "Speaker" not in json.dumps(row.details)
    # One Undo puts each line back under the name it had.
    assert client.post(f"/recording/{recording.pk}/speakers/undo").status_code == 200
    first.refresh_from_db()
    second.refresh_from_db()
    assert (first.speaker, second.speaker) == ("Speaker 1", "Speaker 2")
    transcript.refresh_from_db()
    assert transcript.speaker_changes == []


def test_lines_go_to_a_name_and_the_case_gains_the_person(client, owner, a_case):
    recording = a_recording(owner, a_case)
    signed_in(client, owner)
    first, second, third = recording.transcript.segments.order_by("start")
    answer = post(
        client,
        f"/recording/{recording.pk}/lines/speaker",
        {"segments": [first.pk, third.pk], "speaker": "  Sam   Carver ", "role": ""},
    )
    assert answer.json() == {
        "changed": 2,
        "to": "Sam Carver",
        "undo": "giving 2 lines to Sam Carver",
    }
    assert Person.objects.filter(case=a_case, name="Sam Carver").exists()
    second.refresh_from_db()
    assert second.speaker == "Speaker 2"
    # The lines already hers stay, and nothing is recorded as a change.
    again = post(
        client,
        f"/recording/{recording.pk}/lines/speaker",
        {"segments": [first.pk], "speaker": "Sam Carver"},
    )
    assert again.json()["changed"] == 0
    recording.transcript.refresh_from_db()
    assert len(recording.transcript.speaker_changes) == 1
    row = Row.objects.get(event="Speaker changed on several lines")
    assert "Carver" not in json.dumps(row.details) + (row.object_label or "")


def test_what_the_lines_door_refuses(client, owner, a_case):
    from core import call_system

    recording = a_recording(owner, a_case)
    signed_in(client, owner)
    first = recording.transcript.segments.order_by("start").first()
    url = f"/recording/{recording.pk}/lines/speaker"
    assert post(client, url, {"segments": [], "fresh": True}).status_code == 400
    assert post(client, url, {"segments": [first.pk]}).status_code == 400
    assert post(client, url, {"segments": ["x"], "fresh": True}).status_code == 400
    # A line that is not on this transcript: nothing moves.
    gone = post(client, url, {"segments": [first.pk, 999999999], "fresh": True})
    assert gone.status_code == 409
    first.refresh_from_db()
    assert first.speaker == "Speaker 1"
    # The Call system is nobody: no line is given to it by hand.
    system = post(client, url, {"segments": [first.pk], "speaker": call_system.NAME})
    assert system.status_code == 409
    other = a_recording(owner, a_case, title="another")
    theirs = other.transcript.segments.first()
    assert (
        post(client, url, {"segments": [theirs.pk], "fresh": True}).status_code == 409
    )


# The question before two speakers join -------------------------------------------


def test_nothing_joins_until_the_page_has_asked(client, owner, a_case):
    recording = a_recording(owner, a_case)
    signed_in(client, owner)
    url = f"/recording/{recording.pk}/speakers"
    asked = post(client, url, {"from": "Speaker 1", "to": "Speaker 2", "join": "ask"})
    assert asked.status_code == 409
    assert asked.json() == {"joins": True, "lines": 2, "theirs": 1}
    assert len(lines_of(recording, "Speaker 1")) == 2
    recording.transcript.refresh_from_db()
    assert recording.transcript.speaker_changes == []
    # A name nobody on the recording has is no join, and goes through.
    named = post(client, url, {"from": "Speaker 1", "to": "Pat Doe", "join": "ask"})
    assert named.status_code == 200
    # The person has answered: the two join.
    joined = post(client, url, {"from": "Speaker 2", "to": "Pat Doe", "join": "yes"})
    assert joined.status_code == 200
    assert len(lines_of(recording, "Pat Doe")) == 3


def test_the_speakers_page_merges_as_before(client, owner, a_case):
    recording = a_recording(owner, a_case)
    signed_in(client, owner)
    merged = post(
        client,
        f"/recording/{recording.pk}/speakers",
        {"from": "Speaker 1", "to": "Speaker 2"},
    )
    assert merged.status_code == 200
    assert len(lines_of(recording, "Speaker 2")) == 3


# Listen again ----------------------------------------------------------------------


def a_case_call(owner, case, tmp_path, settings, *, wrong=(4, 5, 16, 17), lines=40):
    """A Jail call in the Case: Speaker 1 and Speaker 2, with the lines in
    `wrong` under Speaker 1 but said in Speaker 2's voice."""
    recording, truth = a_call(owner, tmp_path, settings, lines=lines, wrong=wrong)
    recording.case = case
    recording.save(update_fields=["case"])
    # The prepared audio sits where a recording of the Case keeps it.
    for side in recording.sides.all():
        side.asr_path.parent.mkdir(parents=True, exist_ok=True)
        side.asr_path.write_bytes(b"RIFFfake wav")
    return recording, truth


def run(recording) -> str:
    return voice_relearn.run(str(recording.transcript.pk))


def state_of(recording) -> dict:
    recording.transcript.refresh_from_db()
    return recording.transcript.voices_again


def test_a_correction_teaches_the_voice(
    client, owner, a_case, listening, tmp_path, settings, monkeypatch
):
    recording, truth = a_case_call(owner, a_case, tmp_path, settings)
    monkeypatch.setattr(whisperx, "voices", fake_service(truth))
    check = SpeakerCheck.objects.create(transcript=recording.transcript, state="done")
    signed_in(client, owner)
    # Named with no kept print: the voice listens for the Person then.
    named = post(
        client,
        f"/recording/{recording.pk}/speakers",
        {"from": "Speaker 1", "to": "Pat Doe", "join": "ask"},
    )
    assert named.status_code == 200
    assert state_of(recording)["state"] == voice_relearn.WAITING
    # The first time a name teaches a voice here, the page says so in the
    # words of v1.318.0.
    assert (
        voice_relearn.told(recording.transcript)["words"]
        == "The app is listening to Pat Doe's 20 lines here, to learn their voice."
    )
    assert run(recording) == voice_relearn.DONE
    state_of(recording)
    assert (
        voice_relearn.told(recording.transcript)["words"]
        == "Pat Doe's voice print now comes from 1 recording."
    )
    pat = Person.objects.get(case=a_case, name="Pat Doe")
    share = pat.voice_print["parts"][str(recording.pk)]
    # A share first made this way counts as named by hand.
    assert share["how"] == voice_prints.HAND and share["lines"] == 20
    blended = cos(share["vector"], VOICE_B)

    # Four of Pat's lines are somebody else: they go to a new Speaker.
    ordered = list(recording.transcript.segments.order_by("start"))
    wrong = [ordered[n].pk for n in (4, 5, 16, 17)]
    moved = post(
        client,
        f"/recording/{recording.pk}/lines/speaker",
        {"segments": wrong, "fresh": True},
    )
    assert moved.json()["to"] == "Speaker 3"
    assert sorted(state_of(recording)["names"]) == ["Pat Doe", "Speaker 3"]
    assert run(recording) == voice_relearn.DONE

    pat.refresh_from_db()
    share = pat.voice_print["parts"][str(recording.pk)]
    # The share is the lines Pat holds now: the other voice has left it.
    assert share["lines"] == 16
    assert cos(share["vector"], VOICE_B) < blended
    assert cos(share["vector"], VOICE_A) > 0.9
    assert share["how"] == voice_prints.HAND
    assert share["again_by"] == owner.username and share["again_at"]
    # The new Speaker's voice is kept on the run for when they are named.
    # Since v1.318.0 on the Transcript, where no run keeps any print.
    check.refresh_from_db()
    assert check.prints == {}
    recording.transcript.refresh_from_db()
    kept = voice_prints.print_of(recording.transcript, "Speaker 3")
    assert cos(kept["vector"], VOICE_B) > 0.9
    assert kept["lines"] == 4
    told = state_of(recording)["told"]
    assert told["learnt"] == ["Pat Doe"] and told["kept"] == ["Speaker 3"]
    words = voice_relearn.told(recording.transcript)["words"]
    assert "learnt Pat Doe afresh from this recording" in words
    assert "kept Speaker 3 for when they are named" in words
    # The Chain says a person moved lines there since.
    chain = voice_prints.tab_rows(a_case, [pat])["per_person"][pat.pk]["chain_rows"]
    assert chain[0]["again_by"] == owner.username and chain[0]["again_when"]
    # Counts only in the log, and never a vector on the Transcript.
    row = Row.objects.filter(event="Voices listened to again").latest("pk")
    assert row.details["speakers"] == 2 and row.details["learnt"] == 1
    logged = json.dumps(row.details)
    assert "Pat" not in logged and "Speaker" not in logged
    assert "vector" not in json.dumps(state_of(recording))

    # Named afterwards, the new Speaker's Person learns from the kept print.
    post(
        client,
        f"/recording/{recording.pk}/speakers",
        {"from": "Speaker 3", "to": "Sam Carver", "join": "ask"},
    )
    sam = Person.objects.get(case=a_case, name="Sam Carver")
    assert cos(sam.voice_print["parts"][str(recording.pk)]["vector"], VOICE_B) > 0.9


def test_too_little_voice_sets_the_share_aside(
    client, owner, a_case, listening, tmp_path, settings, monkeypatch
):
    recording, truth = a_case_call(owner, a_case, tmp_path, settings, lines=12)
    monkeypatch.setattr(whisperx, "voices", fake_service(truth))
    signed_in(client, owner)
    post(
        client,
        f"/recording/{recording.pk}/speakers",
        {"from": "Speaker 2", "to": "Pat Doe", "join": "ask"},
    )
    assert run(recording) == voice_relearn.DONE
    pat = Person.objects.get(case=a_case, name="Pat Doe")
    assert str(recording.pk) in pat.voice_print["parts"]
    # All but two of Pat's lines turn out to be somebody else's.
    theirs = lines_of(recording, "Pat Doe")
    post(
        client,
        f"/recording/{recording.pk}/lines/speaker",
        {"segments": theirs[2:], "speaker": "Speaker 1"},
    )
    assert run(recording) == voice_relearn.DONE
    pat.refresh_from_db()
    assert str(recording.pk) not in (pat.voice_print or {}).get("parts", {})
    assert state_of(recording)["told"]["set_aside"] == ["Pat Doe"]
    assert (
        "too little voice left here"
        in voice_relearn.told(recording.transcript)["words"]
    )


def test_the_voice_cannot_listen(
    client, owner, a_case, listening, tmp_path, settings, monkeypatch
):
    recording, truth = a_case_call(owner, a_case, tmp_path, settings)
    signed_in(client, owner)
    pat = Person.objects.create(case=a_case, name="Pat Doe")
    recording.transcript.segments.filter(speaker="Speaker 1").update(speaker="Pat Doe")
    pat.voice_print = a_print((str(recording.pk), part(3, label="Speaker 1")))
    pat.save()

    def down(audio, request, lane=""):
        raise whisperx.ServiceError("down", "service_unreachable")

    monkeypatch.setattr(whisperx, "voices", down)
    ordered = list(recording.transcript.segments.order_by("start"))
    post(
        client,
        f"/recording/{recording.pk}/lines/speaker",
        {"segments": [ordered[4].pk], "fresh": True},
    )
    # Four tries, then it is set aside rather than kept wrong.
    for _ in range(voice_relearn.TRIES - 1):
        assert run(recording) == voice_relearn.WAITING
    assert run(recording) == voice_relearn.FAILED
    pat.refresh_from_db()
    assert str(recording.pk) not in (pat.voice_print or {}).get("parts", {})
    assert state_of(recording)["state"] == voice_relearn.FAILED
    told = voice_relearn.told(recording.transcript)
    assert told["again"] is True and "could not listen again" in told["words"]
    row = Row.objects.get(event="Voices not listened to again")
    assert row.outcome == "failure" and row.details["tries"] == voice_relearn.TRIES
    assert "Pat" not in json.dumps(row.details)
    # Listen again, pressed on the page, asks once more; now it answers.
    monkeypatch.setattr(whisperx, "voices", fake_service(truth))
    pressed = client.post(f"/recording/{recording.pk}/voices/again")
    assert pressed.json()["state"] == "listening"
    assert run(recording) == voice_relearn.DONE
    pat.refresh_from_db()
    assert str(recording.pk) in pat.voice_print["parts"]


def test_lines_moved_while_it_listens_are_heard_next(
    owner, a_case, listening, tmp_path, settings, monkeypatch
):
    recording, truth = a_case_call(owner, a_case, tmp_path, settings)
    transcript = recording.transcript
    assert voice_relearn.ask(transcript, ["Speaker 1"], by=owner)
    # Asked again before the task ran: the names are joined, one listening.
    assert voice_relearn.ask(transcript, ["Speaker 2", "Speaker 1"], by=owner)
    assert state_of(recording)["names"] == ["Speaker 1", "Speaker 2"]
    seen = []

    def slow(audio, request, lane=""):
        # A person moves a line while the service is answering.
        if not seen:
            seen.append(1)
            voice_relearn.ask(transcript, ["Speaker 2"], by=owner)
        return fake_service(truth)(audio, request, lane)

    monkeypatch.setattr(whisperx, "voices", slow)
    assert run(recording) == voice_relearn.WAITING
    assert state_of(recording)["names"] == ["Speaker 2"]
    assert run(recording) == voice_relearn.DONE
    # A rename while waiting is followed.
    voice_relearn.ask(transcript, ["Speaker 2"], by=owner)
    voice_relearn.follow(transcript, "Speaker 2", "Pat Doe")
    assert state_of(recording)["names"] == ["Pat Doe"]


def test_only_the_touched_speakers_are_read(
    owner, a_case, listening, tmp_path, settings, monkeypatch
):
    recording, truth = a_case_call(owner, a_case, tmp_path, settings)
    asked = []

    def watching(audio, request, lane=""):
        asked.extend(one["id"] for one in request["stretches"])
        return fake_service(truth)(audio, request, lane)

    monkeypatch.setattr(whisperx, "voices", watching)
    voice_relearn.ask(recording.transcript, ["Speaker 2"], by=owner)
    assert run(recording) == voice_relearn.DONE
    assert sorted(asked) == sorted(str(pk) for pk in lines_of(recording, "Speaker 2"))


def test_the_voice_listens_on_every_type_in_a_case(
    owner, a_case, listening, tmp_path, settings
):
    # Until v1.318.0 a Recording whose type was not under Voices help the
    # check, or that had no type, was never listened to. Now it is: a Case
    # and the switch are all the listening needs.
    recording, _ = a_case_call(owner, a_case, tmp_path, settings)
    recording.recording_type = ""
    recording.save(update_fields=["recording_type"])
    assert voice_relearn.ask(recording.transcript, ["Speaker 1"], by=owner) is True
    recording.transcript.voices_again = {}
    recording.transcript.save(update_fields=["voices_again"])
    # Nor does it need the Speaker check to be on.
    settings_store.set_to("speaker_check_available", False)
    assert voice_relearn.ask(recording.transcript, ["Speaker 1"], by=owner) is True
    recording.transcript.voices_again = {}
    recording.transcript.save(update_fields=["voices_again"])
    assert state_of(recording) == {}
    # Never outside a Case, nor with the switch off.
    recording.recording_type = "Jail call"
    recording.case = None
    recording.save(update_fields=["recording_type", "case"])
    assert voice_relearn.ask(recording.transcript, ["Speaker 1"], by=owner) is False
    recording.case = a_case
    recording.save(update_fields=["case"])
    settings_store.set_to("remember_voices", False)
    assert voice_relearn.ask(recording.transcript, ["Speaker 1"], by=owner) is False
    assert voice_relearn.told(recording.transcript) == {}


# Undo -------------------------------------------------------------------------------


def test_undo_of_one_line_keeps_the_share(client, owner, a_case):
    """Until v1.283.0 the Undo of one line made the Person's print forget
    the whole recording, their own lines included."""
    settings_store.set_to("remember_voices", True)
    recording = a_recording(owner, a_case, speakers=("Pat Doe", "Speaker 2"))
    signed_in(client, owner)
    pat = Person.objects.create(case=a_case, name="Pat Doe")
    pat.voice_print = a_print((str(recording.pk), part(3)))
    pat.save()
    theirs = recording.transcript.segments.get(speaker="Speaker 2")
    post(
        client,
        f"/recording/{recording.pk}/segment/{theirs.pk}/speaker",
        {"speaker": "Pat Doe"},
    )
    assert client.post(f"/recording/{recording.pk}/speakers/undo").status_code == 200
    theirs.refresh_from_db()
    assert theirs.speaker == "Speaker 2"
    pat.refresh_from_db()
    assert str(recording.pk) in pat.voice_print["parts"]
    settings_store.set_to("remember_voices", False)


def test_undo_forgets_where_no_line_is_left(client, owner, a_case):
    settings_store.set_to("remember_voices", True)
    recording = a_recording(owner, a_case)
    SpeakerCheck.objects.create(
        transcript=recording.transcript,
        state="done",
        prints={"Speaker 1": {"vector": part(3)["vector"], "lines": 5, "seconds": 20}},
    )
    signed_in(client, owner)
    post(
        client,
        f"/recording/{recording.pk}/speakers",
        {"from": "Speaker 1", "to": "Pat Doe"},
    )
    pat = Person.objects.get(case=a_case, name="Pat Doe")
    assert str(recording.pk) in pat.voice_print["parts"]
    assert client.post(f"/recording/{recording.pk}/speakers/undo").status_code == 200
    pat.refresh_from_db()
    assert str(recording.pk) not in (pat.voice_print or {}).get("parts", {})
    settings_store.set_to("remember_voices", False)


def test_undo_of_a_correction_listens_again(
    client, owner, a_case, listening, tmp_path, settings, monkeypatch
):
    recording, truth = a_case_call(owner, a_case, tmp_path, settings)
    monkeypatch.setattr(whisperx, "voices", fake_service(truth))
    signed_in(client, owner)
    ordered = list(recording.transcript.segments.order_by("start"))
    post(
        client,
        f"/recording/{recording.pk}/lines/speaker",
        {"segments": [ordered[0].pk, ordered[2].pk], "fresh": True},
    )
    assert run(recording) == voice_relearn.DONE
    assert client.post(f"/recording/{recording.pk}/speakers/undo").status_code == 200
    waiting = state_of(recording)
    assert waiting["state"] == voice_relearn.WAITING
    assert sorted(waiting["names"]) == ["Speaker 1", "Speaker 2", "Speaker 3"]


# The page ---------------------------------------------------------------------------


def test_the_page_carries_the_flow(client, owner, a_case):
    recording = a_recording(owner, a_case)
    signed_in(client, owner)
    page = client.get(f"/recording/{recording.pk}").content.decode()
    assert 'id="correct-lines"' in page and "Correct multiple lines" in page
    assert 'id="voices-again-line"' in page and "Listen again" in page
    offer = client.get(f"/recording/{recording.pk}/picker").json()
    assert offer["next_label"] == "Speaker 3"
    script = (HERE / "static" / "viewer.js").read_text(encoding="utf-8")
    for words in (
        "function correctLines(list, prefer)",
        "Tick each line that has the wrong speaker.",
        "Next: say who said them",
        "Untick all",
        "Who said these ",
        "backToLines",
        'join: joined ? "yes" : "ask"',
        "/lines/speaker",
        "/voices/again",
    ):
        assert words in script, words
    picker = (HERE / "static" / "picker.js").read_text(encoding="utf-8")
    for words in (
        "A new speaker, not named yet",
        "Someone already on this recording",
        "Someone in this case, not yet on this recording",
        "Back to the lines",
        " is already a speaker on this recording",
        "Which do you mean?",
        "Only this line is ",
        "Several lines are ",
        " are one person: join them",
        "Nothing has changed yet. Whichever you choose, Undo puts it back.",
    ):
        assert words in picker, words
    css = (HERE / "static" / "app.css").read_text(encoding="utf-8")
    assert "body.picking #transcript li.seg.can-tick::before" in css

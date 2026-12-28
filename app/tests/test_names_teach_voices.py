"""Every name teaches a voice (v1.318.0; Phase 5 chapter 2; ADR 0021 noted
2026-12-28).

Until this release a name taught a Voice print only where the Recording's
type was under Voices help the check, so on a body camera recording, or on
one with no type, a named person read "no print yet" for good. Now a Case
and the switch are all it needs: a name teaches on every type, the voice
step listens once to the whole of every Recording in a Case, and the app
catches up by itself with what was named before. Nothing here needs the
service: its answer is made here, and no audit row carries a name.
"""

from __future__ import annotations

import json

import pytest
from core import people_pages, settings_store, voice_prints, voice_relearn, whisperx
from core.assistant import SpeakerCheck, VoiceMatch
from core.audit import Row
from core.cases import Case
from core.jobs import Job, JobState
from core.people import Person
from tests.helpers import signed_in
from tests.test_correct_lines import a_case_call, cos, post, run, state_of
from tests.test_people import a_case as _a_case  # noqa: F401
from tests.test_people import owner as _owner  # noqa: F401
from tests.test_voices import VOICE_A, VOICE_B, fake_service


@pytest.fixture
def owner(_owner):  # noqa: F811
    return _owner


@pytest.fixture
def a_case(_a_case):  # noqa: F811
    return _a_case


@pytest.fixture
def remembering(db, monkeypatch):
    """The office remembers voices. The Speaker check is off and no type is
    under Voices help the check: neither is needed any more."""
    settings_store.set_to("folder_management", True)
    settings_store.set_to("remember_voices", True)
    settings_store.set_to("voices_types", [])
    monkeypatch.setattr(voice_relearn, "SETTLE_SECONDS", 0)
    yield
    settings_store.set_to("remember_voices", False)


def body_camera(owner, case, tmp_path, settings, title="Body camera 1"):
    """A recording of a type the check's voice never listened on."""
    recording, truth = a_case_call(owner, case, tmp_path, settings, wrong=())
    recording.recording_type = "Body camera"
    recording.title = title
    recording.save(update_fields=["recording_type", "title"])
    return recording, truth


def kept(recording) -> dict:
    recording.transcript.refresh_from_db()
    return recording.transcript.kept_voices


def named_already(recording, case, label="Speaker 1", name="Pat Doe") -> Person:
    """A Speaker named before the switch was on: the name is on the lines
    and the Person is in the Case, and no voice was ever learnt."""
    recording.transcript.segments.filter(speaker=label).update(speaker=name)
    return Person.objects.get_or_create(case=case, name=name)[0]


# A name teaches on every type -------------------------------------------------------


def test_a_name_on_a_body_camera_recording_teaches_the_voice(
    client, owner, a_case, remembering, tmp_path, settings, monkeypatch
):
    recording, truth = body_camera(owner, a_case, tmp_path, settings)
    monkeypatch.setattr(whisperx, "voices", fake_service(truth))
    signed_in(client, owner)
    named = post(
        client,
        f"/recording/{recording.pk}/speakers",
        {"from": "Speaker 1", "to": "Pat Doe", "join": "ask"},
    )
    assert named.status_code == 200
    assert state_of(recording)["names"] == ["Pat Doe"]
    assert (
        voice_relearn.told(recording.transcript)["words"]
        == "The app is listening to Pat Doe's 20 lines here, to learn their voice."
    )
    assert run(recording) == voice_relearn.DONE
    pat = Person.objects.get(case=a_case, name="Pat Doe")
    share = pat.voice_print["parts"][str(recording.pk)]
    assert share["how"] == voice_prints.HAND and share["lines"] == 20
    assert cos(share["vector"], VOICE_A) > 0.9
    state_of(recording)
    assert (
        voice_relearn.told(recording.transcript)["words"]
        == "Pat Doe's voice print now comes from 1 recording."
    )
    # No run of the check on this recording: the vector sits on the
    # Transcript, and never among the words the page is told.
    assert "Pat Doe" in kept(recording)["prints"]
    assert "vector" not in json.dumps(state_of(recording))


def test_a_name_teaches_at_once_from_what_was_kept(
    client, owner, a_case, remembering, tmp_path, settings, monkeypatch
):
    recording, truth = body_camera(owner, a_case, tmp_path, settings)
    monkeypatch.setattr(whisperx, "voices", fake_service(truth))
    assert voice_relearn.ask_whole(recording.transcript) == "asked"
    assert run(recording) == voice_relearn.DONE
    signed_in(client, owner)
    post(
        client,
        f"/recording/{recording.pk}/speakers",
        {"from": "Speaker 2", "to": "Dana Reyes", "join": "ask"},
    )
    # The Speaker's vector was kept when the recording was listened to, so
    # the name teaches from it with no second listening.
    dana = Person.objects.get(case=a_case, name="Dana Reyes")
    assert cos(dana.voice_print["parts"][str(recording.pk)]["vector"], VOICE_B) > 0.9
    assert state_of(recording)["state"] == voice_relearn.DONE


# The whole recording, once ------------------------------------------------------------


def test_the_whole_recording_is_listened_to_once(
    owner, a_case, remembering, tmp_path, settings, monkeypatch
):
    recording, truth = body_camera(owner, a_case, tmp_path, settings)
    calls = []
    service = fake_service(truth)

    def counted(audio, request, lane=""):
        calls.append(len(request["stretches"]))
        return service(audio, request, lane)

    monkeypatch.setattr(whisperx, "voices", counted)
    assert voice_relearn.ask_whole(recording.transcript) == "asked"
    assert state_of(recording)["whole"] is True
    # Nobody asked for it: the recording's page says nothing.
    assert voice_relearn.told(recording.transcript) == {}
    assert run(recording) == voice_relearn.DONE
    held = kept(recording)
    assert held["heard"] and sorted(held["prints"]) == ["Speaker 1", "Speaker 2"]
    assert cos(held["prints"]["Speaker 1"]["vector"], VOICE_A) > 0.9
    assert cos(held["prints"]["Speaker 2"]["vector"], VOICE_B) > 0.9
    assert voice_relearn.told(recording.transcript) == {}
    assert calls == [40]
    # Once: it is not listened to again.
    assert voice_relearn.ask_whole(recording.transcript) == ""
    assert voice_relearn.catch_up() == ""
    assert calls == [40]
    row = Row.objects.filter(event="Voices listened to again").latest("pk")
    assert row.details["whole_recording"] is True and row.details["speakers"] == 2
    assert "Speaker" not in json.dumps(row.details)


def test_what_a_run_of_the_check_keeps_is_not_listened_to_again(
    owner, a_case, remembering, tmp_path, settings, monkeypatch
):
    recording, truth = body_camera(owner, a_case, tmp_path, settings)
    monkeypatch.setattr(whisperx, "voices", fake_service(truth))
    a = {"vector": list(VOICE_A), "lines": 20, "seconds": 58.0}
    b = {"vector": list(VOICE_B), "lines": 20, "seconds": 58.0}
    SpeakerCheck.objects.create(
        transcript=recording.transcript,
        state="done",
        prints={"Speaker 1": a, "Speaker 2": b},
    )
    assert voice_relearn.ask_whole(recording.transcript) == "stamped"
    assert kept(recording)["heard"] and state_of(recording) == {}


def test_sounds_like_is_proposed_on_every_type(
    owner, a_case, remembering, tmp_path, settings, monkeypatch
):
    first, truth = body_camera(owner, a_case, tmp_path, settings)
    second, more = body_camera(owner, a_case, tmp_path, settings, "Body camera 2")
    monkeypatch.setattr(whisperx, "voices", fake_service({**truth, **more}))
    dana = named_already(first, a_case, "Speaker 2", "Dana Reyes")
    assert voice_relearn.ask_whole(first.transcript) == "asked"
    assert run(first) == voice_relearn.DONE
    dana.refresh_from_db()
    assert str(first.pk) in dana.voice_print["parts"]
    # The next recording waiting follows by itself.
    assert state_of(second)["state"] == voice_relearn.WAITING
    assert run(second) == voice_relearn.DONE
    # The unnamed Speaker on the second recording sounds like her: an
    # offer, with no run of the check behind it, and no name given.
    offer = VoiceMatch.objects.get(transcript=second.transcript, state="pending")
    assert offer.speaker == "Speaker 2" and offer.person == dana
    assert offer.run is None and offer.rating == voice_prints.MEDIUM
    assert second.transcript.segments.filter(speaker="Dana Reyes").count() == 0


# The Catch-up -------------------------------------------------------------------------


def test_the_catch_up_teaches_the_people_already_named(
    owner, a_case, remembering, tmp_path, settings, monkeypatch
):
    first, truth = body_camera(owner, a_case, tmp_path, settings)
    second, more = body_camera(owner, a_case, tmp_path, settings, "Body camera 2")
    monkeypatch.setattr(whisperx, "voices", fake_service({**truth, **more}))
    pat = named_already(first, a_case)
    named_already(second, a_case)
    assert not pat.voice_print

    assert voice_relearn.catch_up() == "asked"
    a_case.refresh_from_db()
    assert a_case.voice_catch_up["started"] and not a_case.voice_catch_up.get(
        "finished"
    )
    assert voice_relearn.progress(a_case) == {
        "running": True,
        "done": 0,
        "total": 2,
        "no_audio": 0,
    }
    # One recording at a time.
    assert voice_relearn.busy() and voice_relearn.catch_up() == ""
    assert sum(1 for one in (first, second) if state_of(one)) == 1
    # The first listened to, the next follows at once.
    assert run(first) == voice_relearn.DONE
    assert state_of(second)["state"] == voice_relearn.WAITING
    assert voice_relearn.progress(a_case)["done"] == 1
    assert run(second) == voice_relearn.DONE

    pat.refresh_from_db()
    assert sorted(pat.voice_print["parts"]) == sorted([str(first.pk), str(second.pk)])
    assert all(
        one["how"] == voice_prints.HAND for one in pat.voice_print["parts"].values()
    )
    assert cos(pat.voice_print["vector"], VOICE_A) > 0.9
    a_case.refresh_from_db()
    assert a_case.voice_catch_up["finished"] and a_case.voice_catch_up["done"] == 2
    assert voice_relearn.progress(a_case) == {"running": False}
    row = Row.objects.filter(event="Voices caught up").get()
    assert row.details["recordings"] == 2 and row.details["shares_learnt"] == 2
    assert row.details["no_audio"] == 0 and "Pat" not in json.dumps(row.details)
    # Nothing is left to do, and nothing is done twice.
    assert voice_relearn.catch_up() == ""
    assert Row.objects.filter(event="Voices caught up").count() == 1


def test_the_catch_up_waits_behind_the_queue(
    owner, a_case, remembering, tmp_path, settings
):
    recording, _ = body_camera(owner, a_case, tmp_path, settings)
    other, _ = body_camera(owner, a_case, tmp_path, settings, "Body camera 2")
    job = Job.objects.create(recording=other, batch=other.batch, state=JobState.QUEUED)
    assert voice_relearn.catch_up() == ""
    assert state_of(recording) == {}
    job.state = JobState.DONE
    job.save(update_fields=["state"])
    assert voice_relearn.catch_up() == "asked"


def test_one_recording_just_landed_is_not_called_a_catch_up(
    owner, a_case, remembering, tmp_path, settings, monkeypatch
):
    recording, truth = body_camera(owner, a_case, tmp_path, settings)
    monkeypatch.setattr(whisperx, "voices", fake_service(truth))
    assert voice_relearn.catch_up() == "asked"
    assert run(recording) == voice_relearn.DONE
    a_case.refresh_from_db()
    assert a_case.voice_catch_up == {} and kept(recording)["heard"]
    assert not Row.objects.filter(event="Voices caught up").exists()


def test_a_recording_whose_audio_is_gone_is_counted_and_passed_by(
    owner, a_case, remembering, tmp_path, settings
):
    first, _ = body_camera(owner, a_case, tmp_path, settings)
    second, _ = body_camera(owner, a_case, tmp_path, settings, "Body camera 2")
    for one in (first, second):
        for side in one.sides.all():
            side.asr_path.unlink()
    assert voice_relearn.catch_up() == "stamped"
    assert kept(first)["why"] == "no_audio" and kept(second)["why"] == "no_audio"
    row = Row.objects.filter(event="Voices caught up").get()
    assert row.details["recordings"] == 2 and row.details["no_audio"] == 2


def test_an_unlearnt_voice_is_left_alone(
    owner, a_case, remembering, tmp_path, settings
):
    from django.utils import timezone

    recording, _ = body_camera(owner, a_case, tmp_path, settings)
    pat = named_already(recording, a_case)
    pat.voice_unlearnt_at = timezone.now()
    pat.save(update_fields=["voice_unlearnt_at"])
    assert voice_relearn.ask_whole(recording.transcript) == "asked"
    # The Speaker nobody has named is listened to; the unlearnt Person is not.
    assert state_of(recording)["names"] == ["Speaker 2"]


def test_a_listening_the_voice_could_not_make_is_quiet_and_tried_later(
    owner, a_case, remembering, tmp_path, settings, monkeypatch
):
    recording, _ = body_camera(owner, a_case, tmp_path, settings)

    def down(audio, request, lane=""):
        raise whisperx.ServiceError("the service is not answering", "service_down")

    monkeypatch.setattr(whisperx, "voices", down)
    assert voice_relearn.ask_whole(recording.transcript) == "asked"
    for _ in range(voice_relearn.TRIES - 1):
        assert run(recording) == voice_relearn.WAITING
    assert run(recording) == voice_relearn.FAILED
    state_of(recording)
    assert voice_relearn.told(recording.transcript) == {}
    assert kept(recording)["failed"] and not kept(recording).get("heard")
    # Not at once: some hours later.
    assert voice_relearn.catch_up() == ""
    monkeypatch.setattr(voice_relearn, "WHOLE_AGAIN_HOURS", 0)
    assert voice_relearn.catch_up() == "asked"


def test_never_outside_a_case_and_never_with_the_switch_off(
    owner, a_case, remembering, tmp_path, settings
):
    recording, _ = body_camera(owner, a_case, tmp_path, settings)
    recording.case = None
    recording.save(update_fields=["case"])
    assert voice_relearn.ask_whole(recording.transcript) == ""
    assert voice_relearn.catch_up() == ""
    recording.case = a_case
    recording.save(update_fields=["case"])
    settings_store.set_to("remember_voices", False)
    assert voice_relearn.catch_up() == ""
    assert state_of(recording) == {} and kept(recording) == {}


def test_the_switch_off_forgets_what_was_kept_and_on_catches_up_again(
    owner, a_case, remembering, tmp_path, settings, monkeypatch
):
    first, truth = body_camera(owner, a_case, tmp_path, settings)
    second, more = body_camera(owner, a_case, tmp_path, settings, "Body camera 2")
    monkeypatch.setattr(whisperx, "voices", fake_service({**truth, **more}))
    assert voice_relearn.catch_up() == "asked"
    run(first)
    run(second)
    assert kept(first)["prints"] and Case.objects.get(pk=a_case.pk).voice_catch_up
    voice_prints.forget_everything()
    assert kept(first) == {} and kept(second) == {}
    assert Case.objects.get(pk=a_case.pk).voice_catch_up == {}
    # Turned on again, every recording reads as not yet listened to.
    assert voice_relearn.catch_up() == "asked"


# The Case's Speakers tab --------------------------------------------------------------


def test_the_tab_says_where_each_person_stands(
    client, owner, a_case, remembering, tmp_path, settings, monkeypatch
):
    first, truth = body_camera(owner, a_case, tmp_path, settings)
    second, more = body_camera(owner, a_case, tmp_path, settings, "Body camera 2")
    monkeypatch.setattr(whisperx, "voices", fake_service({**truth, **more}))
    pat = named_already(first, a_case)
    named_already(second, a_case)
    Person.objects.create(case=a_case, name="Lee Ortiz")
    signed_in(client, owner)

    def toward(name):
        a_case.refresh_from_db()
        rows = people_pages.tab_context(a_case, owner)
        row = next(one for one in rows["people"] if one["person"].name == name)
        return row["toward"], rows

    # Before anything is listened to.
    stands, shown = toward("Pat Doe")
    assert stands == {"listening": 2, "heard": False}
    assert "the app is listening for 1 more, and 0 voices wait" in shown["people_line"]
    page = client.get(f"/case/{a_case.pk}?tab=speakers").content.decode()
    assert "no print yet · listening to their lines on 2 recordings" in page
    # Not heard on any recording: the bare words, as before.
    assert toward("Lee Ortiz")[0] == {"listening": 0, "heard": False}

    # Half way: one recording taught, one still to come.
    assert voice_relearn.catch_up() == "asked"
    run(first)
    stands, shown = toward("Pat Doe")
    assert stands["listening"] == 1 and shown["catch_up"]["running"]
    page = client.get(f"/case/{a_case.pk}?tab=speakers").content.decode()
    assert "· listening on 1 more" in page
    assert (
        "The app is listening to the people already named in this case, to "
        "learn their voices: 1 of 2 recordings done. There is nothing for you to do."
    ) in page
    assert "1 person has a voice print, and 0 voices wait" in shown["people_line"]

    run(second)
    stands, shown = toward("Pat Doe")
    assert stands["listening"] == 0 and not shown["catch_up"]["running"]
    page = client.get(f"/case/{a_case.pk}?tab=speakers").content.decode()
    assert "listening on" not in page and 'id="catch-up"' not in page
    pat.refresh_from_db()
    assert len(pat.voice_print["parts"]) == 2


def test_too_little_voice_is_said_as_that(
    client, owner, a_case, remembering, tmp_path, settings, monkeypatch
):
    recording, truth = body_camera(owner, a_case, tmp_path, settings)
    # Two lines only under the name: a print needs three of two seconds.
    lines = list(recording.transcript.segments.order_by("start")[:2])
    for line in lines:
        line.speaker = "Sam Cole"
        line.save(update_fields=["speaker"])
    Person.objects.create(case=a_case, name="Sam Cole")
    monkeypatch.setattr(whisperx, "voices", fake_service(truth))
    assert voice_relearn.ask_whole(recording.transcript) == "asked"
    assert run(recording) == voice_relearn.DONE
    assert not Person.objects.get(name="Sam Cole").voice_print
    signed_in(client, owner)
    page = client.get(f"/case/{a_case.pk}?tab=speakers").content.decode()
    assert "no print yet · too little clear voice so far" in page
    assert "A print needs a few lines of two seconds or more." in page


def test_the_panel_says_what_the_switch_does_now():
    words = settings_store.definition("remember_voices")
    assert "on every type of recording" in words.what_it_does
    assert "Voices help the check" not in words.what_it_does
    assert "everyone already named in every case" in words.when_changed

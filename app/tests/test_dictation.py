"""Dictation (Phase 3): a recording kept on its own, a memo, Send to.

What would be expensive to get wrong: the tab exists only under its setting;
a dictation is kept outside the Workspace and off the Recordings page; the
memo is one click with the shipped template; Send to gives one colleague
that one dictation and nothing more, and the mail carries the memo only when
the office says so; the office's retention takes each dictation on its own.
"""

from __future__ import annotations

import json
from datetime import timedelta

import pytest
from core import dictation, lifecycle, live, mail, settings_store, tasks
from core.assistant import Summary, SummaryTemplate
from core.audit import Row
from core.dictation import DictationShare
from core.jobs import Segment, Transcript
from core.models import User
from core.recordings import MediaState, Recording
from django.urls import reverse
from django.utils import timezone
from tests.helpers import signed_in

PASSWORD = "a-long-enough-password"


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
    queued = {"summaries": [], "mail": []}
    monkeypatch.setattr(
        tasks.write_summary, "defer", lambda **f: queued["summaries"].append(f)
    )
    monkeypatch.setattr(tasks.send_email, "defer", lambda **f: queued["mail"].append(f))
    return queued


def as_dictated(key: str = "dictation") -> str:
    """The kind every older test here records as (v1.295.0): As dictated,
    which writes what the Dictation memo always wrote; a general meeting for
    the two meeting styles."""
    from core.assistant import SummaryTemplate

    SummaryTemplate.shipped()
    return str(SummaryTemplate.objects.get(built_in=True, key=key).pk)


def person(username, name, email="", local=False):
    who = User.objects.create_local_admin(username, PASSWORD)
    who.is_local = local
    who.display_name = name
    who.email = email
    who.last_sign_in = timezone.now()
    who.save()
    return who


@pytest.fixture
def ana(db):
    return person("ana", "Ana Ruiz", "ana@example.org")


@pytest.fixture
def ben(db):
    return person("ben", "Ben Cole", "ben@example.org")


def a_dictation(who, ready=True):
    recording = live.start(who, None, dictation=True)
    if ready:
        recording.media_state = MediaState.READY
        recording.duration_seconds = 90
        recording.save()
        transcript = Transcript.objects.create(recording=recording, language="en")
        Segment.objects.create(
            transcript=transcript, start=0, end=5, text="Dear colleague", speaker="A"
        )
    return recording


def rows(event):
    return Row.objects.filter(event=event)


# The tab and the setting --------------------------------------------------------


def test_recording_exists_only_under_its_setting(ana, client):
    signed_in(client, ana)
    # Record now is the rail's button, on Home and on every page.
    start = client.get(reverse("recordings")).content.decode()
    assert "Record now" in start and 'href="/record/new"' in start
    home = client.get(reverse("recordings")).content.decode()
    assert "Recorded here" in home and "Uploaded this session" in home
    assert client.get(reverse("record-new")).status_code == 200
    # The old addresses lead to the new pages.
    assert client.get(reverse("record")).status_code == 302
    assert client.get(reverse("dictations")).status_code == 302
    assert client.get(reverse("dictate")).status_code == 302
    settings_store.set_to("dictation", False)
    assert client.get(reverse("record-new")).status_code == 404
    assert (
        'href="/record/new"' not in client.get(reverse("recordings")).content.decode()
    )
    assert "Recorded here" not in client.get(reverse("recordings")).content.decode()
    told = settings_store.definition("dictation")
    assert told.needs == "live_recording" and told.default is False


# A dictation stands on its own -----------------------------------------------------


def test_a_dictation_is_kept_on_its_own_outside_the_workspace(ana, client):
    signed_in(client, ana)
    answer = client.post(
        reverse("record-start"),
        json.dumps({"dictation": True, "kind": as_dictated()}),
        "application/json",
    )
    assert answer.status_code == 200, answer.content
    assert answer.json()["case"] == "/recordings"
    recording = Recording.objects.get(pk=answer.json()["id"])
    assert recording.is_dictation and recording.case is None
    assert recording.recording_type == "Dictation" and not recording.diarize
    assert recording.title.startswith("Dictation") and recording.last_used is not None
    assert rows("Live recording started").get().details["dictation"] is True
    # Not the Workspace's: not discarded at sign-out, and on the My recordings
    # page under Recorded here rather than Uploaded this session.
    assert list(lifecycle.in_the_workspace(ana)) == []
    recording.media_state = MediaState.READY
    recording.save()
    page = client.get(reverse("recordings") + f"?new={recording.pk}").content.decode()
    assert recording.title in page and "Record now" in page
    assert (
        page.index("Recorded here")
        < page.index(recording.title)
        < page.index("Uploaded this session")
    )
    # The one just recorded is marked on top, with Play once its copy is there.
    assert "Just recorded" in page and "Press play to check" in page
    assert "play-row" not in page
    recording.playback_ready = True
    recording.save()
    recording.folder.mkdir(parents=True, exist_ok=True)
    (recording.folder / "playback.m4a").write_bytes(b"x")
    page = client.get(reverse("recordings")).content.decode()
    assert f'data-src="/media/{ana.pk}/{recording.pk}/playback.m4a"' in page
    # Without the setting a dictation cannot start.
    settings_store.set_to("dictation", False)
    answer = client.post(
        reverse("record-start"),
        json.dumps({"dictation": True, "kind": as_dictated()}),
        "application/json",
    )
    assert answer.status_code == 400


def test_a_failed_recording_says_why_and_is_not_watched(ana, client):
    recording = live.start(ana, None, dictation=True)
    recording.media_state = MediaState.REJECTED
    recording.failure_message = "The file is empty"
    recording.save()
    signed_in(client, ana)
    page = client.get(reverse("recordings")).content.decode()
    # The row says what went wrong, in its own words, and nothing on it asks
    # the server where it stands: a final state drawn is a final state kept.
    assert 'class="small failed-line">The file is empty</div>' in page
    assert "queue-line" not in page
    # A recording still on its way is watched, and says the state it started in.
    waiting = live.start(ana, None, dictation=True)
    waiting.media_state = MediaState.READY
    waiting.save()
    page = client.get(reverse("recordings")).content.decode()
    assert 'class="muted small queue-line" data-state="preparing"' in page


def test_the_new_recording_page_asks_one_question(ana, client):
    signed_in(client, ana)
    page = client.get(reverse("record-new")).content.decode()
    assert "<h1>New recording</h1>" in page
    # Nothing is folded away since v1.296.0: every option stands on the page.
    assert "What are you recording?" in page and "More options" not in page
    # The microphone check: a chooser, a level bar, and the Remote Desktop line.
    assert 'id="mic-choice"' in page and 'id="meter-before"' in page
    assert "Remote Audio" in page
    assert page.count('name="style"') == 3 and ">My recordings</a>" in page


def test_the_new_recording_page_carries_the_notice_and_plain_words(ana, client):
    """v1.262.0: the notice on top, the styles said simply, two lines gone."""
    from pathlib import Path

    from core import cases

    signed_in(client, ana)
    page = client.get(reverse("record-new")).content.decode()
    notice = (
        "<b>Record Responsibly:</b> This application does NOT notify users that "
        "a recording is in progress. Please follow local policies and specific "
        "laws that govern consent to record."
    )
    # Across the top: above the question, and so above every style.
    assert 'id="record-notice"' in page and notice in page
    assert page.index(notice) < page.index("What are you recording?")
    for line in (
        "Dictation from this computer.",
        "Record several people in the same room.",
        "Records a virtual meeting from platforms such as Teams, Zoom, or any "
        "other virtual meeting occurring on this computer.",
    ):
        assert f'<span class="muted small">{line}</span>' in page
    # The line under the styles and the line above Record are gone.
    assert "Kept under Recorded here" not in page
    assert "Nothing leaves the building" not in page
    assert "stops by itself after" not in page
    # From inside a case too: the same notice, and the case's own line stays.
    case = cases.create(ana, "Practice matter")
    page = client.get(reverse("record-new") + f"?case={case.pk}").content.decode()
    assert notice in page and "Into the case <b>Practice matter</b>" in page
    # After Stop, a recording kept on its own lands on My recordings, where
    # "Just recorded" is; "/" has been Home since v1.86.0.
    script = (
        Path(__file__).resolve().parent.parent / "static" / "record.js"
    ).read_text(encoding="utf-8")
    assert '"/recordings?new=" + recording.id' in script
    assert '"/?new="' not in script


def test_the_styles_preset_the_type_the_sides_and_the_product(ana):
    meeting = live.start(ana, None, dictation=True, style="meeting")
    assert meeting.recording_type == "Interview" and meeting.diarize
    assert meeting.live["style"] == "meeting" and meeting.live["sources"] == [
        "microphone"
    ]
    assert dictation.product_of(meeting) == "summary"
    call = live.start(ana, None, dictation=True, style="call")
    assert call.recording_type == "Meeting" and call.live["sources"] == [
        "microphone",
        "computer",
    ]
    assert dictation.product_of(call) == "summary"
    # A type chosen under More options wins over the style's.
    jail = live.start(
        ana, None, dictation=True, style="call", recording_type="Jail call"
    )
    assert jail.recording_type == "Jail call"
    plain = live.start(ana, None, dictation=True, style="dictation")
    assert plain.recording_type == "Dictation" and not plain.diarize
    assert dictation.product_of(plain) == "memo"
    # The Meeting summary ships for the Meeting type.
    assert SummaryTemplate.chosen_for(call).key == "meeting"
    assert SummaryTemplate.chosen_for(meeting).key == "interview"


# The memo ---------------------------------------------------------------------------


def test_the_memo_is_written_automatically_when_ticked_before_record(
    ana, client, quiet_tasks
):
    """v1.263.0: "Automatically write and include the memo"."""
    import inspect

    from core import cases, queue

    signed_in(client, ana)
    # The tick is on the New recording page from Record now, not ticked.
    page = client.get(reverse("record-new")).content.decode()
    # With the other options in the box beside the questions (v1.296.0).
    assert 'id="when-finished"' in page
    assert '<input type="checkbox" id="record-memo">' in page
    assert (
        "<b>Automatically write and include the "
        '<span class="product-word">memo</span></b>' in page
    )
    assert page.count('data-product="memo"') == 1
    assert page.count('data-product="summary"') == 2
    # Not from inside a case, where Write the memo is not.
    case = cases.create(ana, "Practice matter")
    in_case = client.get(reverse("record-new") + f"?case={case.pk}").content.decode()
    assert "When the recording is finished:" not in in_case

    # Ticked: the recording remembers it, and its row says so.
    answer = client.post(
        reverse("record-start"),
        json.dumps({"dictation": True, "kind": as_dictated(), "memo": True}),
        "application/json",
    )
    assert answer.status_code == 200, answer.content
    recording = Recording.objects.get(pk=answer.json()["id"])
    assert recording.memo_wanted is True
    assert rows("Live recording started").get().details["memo"] is True
    page = client.get(reverse("recordings") + f"?new={recording.pk}").content.decode()
    assert "automatically, after the transcript" in page
    assert "The memo is written automatically and will be here" in page

    # Nothing before the transcript; with it, one memo, asked as the press
    # asks: the person's own, the As dictated template, Detailed.
    assert dictation.on_transcript(recording) is False
    assert quiet_tasks["summaries"] == []
    recording.media_state = MediaState.READY
    recording.save()
    transcript = Transcript.objects.create(recording=recording, language="en")
    Segment.objects.create(
        transcript=transcript, start=0, end=5, text="Dear colleague", speaker="A"
    )
    recording = Recording.objects.get(pk=recording.pk)
    assert dictation.on_transcript(recording) is True
    summary = Summary.objects.get(recording=recording)
    assert summary.asked_by == ana and summary.template.key == "dictation"
    assert summary.length == "detailed"
    assert quiet_tasks["summaries"] == [{"summary_id": str(summary.pk)}]
    page = client.get(reverse("recordings")).content.decode()
    assert '<span class="pill warn">Writing</span>' in page
    assert '<div class="small muted">automatically</div>' in page
    # Never twice: a Process again brings the transcript back, not a memo.
    assert dictation.on_transcript(recording) is False
    assert Summary.objects.filter(recording=recording).count() == 1
    # Written: the row says how it came.
    summary.state = "done"
    summary.text = "Dear colleague."
    summary.save()
    page = client.get(reverse("recordings")).content.decode()
    assert "Open the memo</a>" in page
    assert '<div class="small muted">written automatically</div>' in page
    # A second one, asked for by hand, is nobody's automatic memo.
    dictation.write_memo(recording, ana)
    assert dictation.written_automatically(recording) is False

    # The hook runs as the transcript is stored, and cannot cost it.
    merge = inspect.getsource(queue.merge)
    assert "dictation.on_transcript(job.recording)" in merge
    assert merge.index("summaries_tonight.on_transcript") < merge.index(
        "dictation.on_transcript"
    )


def test_no_automatic_memo_without_the_tick_a_case_or_the_assistant(
    ana, client, quiet_tasks
):
    from core import cases

    # Not ticked: as before, the button waits for a press.
    plain = a_dictation(ana)
    assert plain.memo_wanted is False and dictation.on_transcript(plain) is False
    # A recording made into a case never carries it.
    case = cases.create(ana, "Practice matter")
    into_case = live.start(ana, case, memo=True)
    assert into_case.memo_wanted is False
    # A meeting kept on its own gets its summary the same way.
    meeting = live.start(ana, None, dictation=True, style="meeting", memo=True)
    assert meeting.memo_wanted is True
    transcript = Transcript.objects.create(recording=meeting, language="en")
    Segment.objects.create(
        transcript=transcript, start=0, end=5, text="Good morning", speaker="A"
    )
    meeting = Recording.objects.get(pk=meeting.pk)
    assert dictation.on_transcript(meeting) is True
    summary = Summary.objects.get(recording=meeting)
    assert summary.template.key == "interview" and summary.length == "standard"

    # With the assistant's summaries off the tick is greyed, with the reason,
    # a recording started then does not carry it, and one that did is left
    # with its button.
    waiting = live.start(ana, None, dictation=True, memo=True)
    settings_store.set_to("summary_available", False)
    assert dictation.memo_offered() is False
    signed_in(client, ana)
    page = client.get(reverse("record-new")).content.decode()
    assert '<input type="checkbox" id="record-memo" disabled>' in page
    assert "The AI assistant is off, so nothing can be written automatically." in page
    assert live.start(ana, None, dictation=True, memo=True).memo_wanted is False
    transcript = Transcript.objects.create(recording=waiting, language="en")
    Segment.objects.create(
        transcript=transcript, start=0, end=5, text="Dear colleague", speaker="A"
    )
    waiting = Recording.objects.get(pk=waiting.pk)
    assert dictation.on_transcript(waiting) is False
    assert not Summary.objects.filter(recording=waiting).exists()


# Then send it to (v1.264.0) -----------------------------------------------------


def started(client, **wanted):
    """A recording begun from the New recording page, as Record begins it."""
    meeting = wanted.get("style") in ("meeting", "call")
    kind = as_dictated("general_meeting" if meeting else "dictation")
    answer = client.post(
        reverse("record-start"),
        json.dumps({"dictation": True, "kind": kind, **wanted}),
        "application/json",
    )
    assert answer.status_code == 200, answer.content
    return Recording.objects.get(pk=answer.json()["id"])


def stopped(client, recording, **told):
    """Stop pressed on the page: the end, as the page tells it."""
    answer = client.post(
        reverse("record-ended", args=[recording.pk]),
        json.dumps({"how": "stop", "seconds": 12, **told}),
        "application/json",
    )
    assert answer.status_code == 200, answer.content


def transcribed(recording):
    """The transcript has landed, as the worker would find the recording."""
    Recording.objects.filter(pk=recording.pk).update(
        media_state=MediaState.READY, duration_seconds=12
    )
    transcript = Transcript.objects.create(recording_id=recording.pk, language="en")
    Segment.objects.create(
        transcript=transcript, start=0, end=5, text="Dear colleague", speaker="A"
    )
    return Recording.objects.get(pk=recording.pk)


def test_then_send_it_to_sends_once_the_memo_is_written(
    ana, ben, client, quiet_tasks, monkeypatch
):
    """The attorney's way: name the colleague, Record, Stop and send, leave."""
    import inspect

    from core import queue

    monkeypatch.setenv("SMTP_HOST", "relay.example")
    monkeypatch.setenv("MAIL_FROM", "transcribe@example.org")
    signed_in(client, ana)
    # The tick, the field and the colleagues are on the page, not ticked.
    page = client.get(reverse("record-new")).content.decode()
    assert '<input type="checkbox" id="record-send">' in page
    assert "<b>Then send it to</b>" in page
    assert '<option value="ben" label="Ben Cole (ben)"></option>' in page
    assert 'id="stop-only" hidden>Stop, do not send</button>' in page
    assert "<b>You can leave this page now.</b>" in page

    # The name is settled before anything is recorded.
    said = client.post(
        reverse("record-colleague"), json.dumps({"who": "Ben Cole"}), "application/json"
    )
    assert said.status_code == 200 and said.json()["username"] == "ben"
    for who in ("nobody at all", "ana", ""):
        refused = client.post(
            reverse("record-colleague"), json.dumps({"who": who}), "application/json"
        )
        assert refused.status_code == 400 and refused.json()["why"]
    refused = client.post(
        reverse("record-start"),
        json.dumps(
            {"dictation": True, "kind": as_dictated(), "send_to": "nobody at all"}
        ),
        "application/json",
    )
    assert refused.status_code == 400 and not Recording.objects.exists()

    recording = started(client, memo=True, send_to="ben")
    assert recording.send_to == ben and recording.memo_wanted is True
    assert rows("Live recording started").get().details["send_to"] == "ben"
    stopped(client, recording)
    # Waiting: the row names who and when, and offers the way out.
    page = client.get(reverse("recordings") + f"?new={recording.pk}").content.decode()
    assert "Ben Cole, as soon as the memo is written" in page
    assert ">Do not send</button>" in page
    assert "The memo is written automatically and then sent to Ben Cole" in page
    assert "nobody yet" not in page
    state = client.get(reverse("dictation-state", args=[recording.pk])).json()
    assert state["sending"] == "waiting"

    # The transcript lands: the memo is asked for, and nothing goes yet.
    recording = transcribed(recording)
    assert dictation.on_transcript(recording) is True
    summary = Summary.objects.get(recording=recording)
    assert not DictationShare.objects.exists() and quiet_tasks["mail"] == []
    # Still being written: nothing goes.
    dictation.after_memo(summary.pk)
    assert not DictationShare.objects.exists()

    # Written: it goes, once, in the person's own name, marked as automatic.
    summary.state = "done"
    summary.text = "Dear colleague."
    summary.save()
    dictation.after_memo(summary.pk)
    dictation.after_memo(summary.pk)
    share = DictationShare.objects.get(recording=recording)
    assert share.person == ben and share.sent_by == ana and share.automatic is True
    row = rows("Dictation sent").get()
    assert row.actor_username == "ana" and row.details["automatic"] is True
    assert row.details["recipient"] == "ben"
    assert len(quiet_tasks["mail"]) == 1
    assert quiet_tasks["mail"][0]["to_address"] == "ben@example.org"
    recording = Recording.objects.get(pk=recording.pk)
    assert recording.send_to is None and dictation.sending(recording) is None
    page = client.get(reverse("recordings") + f"?new={recording.pk}").content.decode()
    assert '<span class="muted">(sent by itself)</span>' in page
    assert "Recorded and sent to Ben Cole." in page
    assert ">Take back</button>" in page and ">Do not send</button>" not in page
    assert "was not sent" not in client.get(reverse("home")).content.decode()
    # Ben has it; Take back takes it away again.
    signed_in(client, ben)
    assert recording.title in client.get(reverse("recordings")).content.decode()
    signed_in(client, ana)
    client.post(
        reverse("dictation-take-back", args=[recording.pk]), {"share": share.pk}
    )
    assert not DictationShare.objects.exists()

    # The task that writes a summary runs the sending whatever its end, and
    # a transcript that fails is told to the same rules.
    assert "dictation.after_memo(summary_id)" in inspect.getsource(tasks)
    assert "dictation.transcript_failed(job.recording)" in inspect.getsource(queue.fail)


def test_without_the_memo_it_goes_as_the_transcript_lands(
    ana, ben, client, quiet_tasks
):
    signed_in(client, ana)
    recording = started(client, send_to="Ben Cole")
    assert recording.send_to == ben and recording.memo_wanted is False
    stopped(client, recording)
    page = client.get(reverse("recordings")).content.decode()
    assert "Ben Cole, as soon as the transcript is ready" in page
    recording = transcribed(recording)
    assert dictation.on_transcript(recording) is False  # no memo was asked for
    share = DictationShare.objects.get(recording=recording)
    assert share.person == ben and share.automatic is True
    assert not Summary.objects.exists()
    # A Process again brings the transcript back, and sends nothing more.
    DictationShare.objects.all().delete()
    dictation.on_transcript(Recording.objects.get(pk=recording.pk))
    assert not DictationShare.objects.exists()


def test_nothing_is_sent_unless_everything_is_there_and_the_person_said_so(
    ana, ben, client, quiet_tasks
):
    signed_in(client, ana)

    def nothing_went(recording, why):
        recording = Recording.objects.get(pk=recording.pk)
        assert not DictationShare.objects.filter(recording=recording).exists()
        assert quiet_tasks["mail"] == []
        standing = dictation.sending(recording)
        assert standing == {"state": "not_sent", "name": "Ben Cole", "why": why}
        return recording

    # Stop, do not send: it stays with the person, and nothing is said.
    held = started(client, send_to="ben")
    stopped(client, held, hold=True)
    held = transcribed(held)
    assert held.send_to is None
    dictation.on_transcript(held)
    assert not DictationShare.objects.exists()
    assert dictation.not_sent(ana) == []

    # The page closed while recording: only the person's own press sends.
    closed = started(client, send_to="ben", title="Closed early")
    Recording.objects.filter(pk=closed.pk).update(media_state=MediaState.READY)
    live.ended(Recording.objects.get(pk=closed.pk), how="closed")
    dictation.on_transcript(transcribed(closed))
    closed = nothing_went(closed, dictation.ENDED_WITHOUT_THE_PRESS)
    # Home says so, since the person had left; the row says so too.
    home = client.get(reverse("home")).content.decode()
    assert "The recording <b>Closed early</b> was not sent to Ben Cole." in home
    assert dictation.ENDED_WITHOUT_THE_PRESS in home
    page = client.get(reverse("recordings")).content.decode()
    assert "Not sent to Ben Cole. " + dictation.ENDED_WITHOUT_THE_PRESS in page
    # Got it: seen to, and nothing more is said or sent.
    assert client.post(reverse("dictation-hold", args=[closed.pk])).status_code == 200
    assert "was not sent" not in client.get(reverse("home")).content.decode()
    assert dictation.sending(Recording.objects.get(pk=closed.pk)) is None

    # The memo cannot be written: nothing goes, not even the recording.
    failed = started(client, memo=True, send_to="ben")
    stopped(client, failed)
    failed = transcribed(failed)
    dictation.on_transcript(failed)
    summary = Summary.objects.get(recording=failed)
    summary.state = "failed"
    summary.save()
    dictation.after_memo(summary.pk)
    failed = nothing_went(failed, "The memo could not be written, so nothing was sent.")
    # Written by hand afterwards, it still does not go by itself.
    again = dictation.write_memo(failed, ana)
    again.state = "done"
    again.text = "Dear colleague."
    again.save()
    dictation.after_memo(again.pk)
    nothing_went(failed, "The memo could not be written, so nothing was sent.")
    # Sending it by hand settles it.
    dictation.send(failed, ben, ana)
    assert dictation.sending(Recording.objects.get(pk=failed.pk)) is None
    assert DictationShare.objects.get(recording=failed).automatic is False
    quiet_tasks["mail"].clear()
    DictationShare.objects.all().delete()

    # The transcript cannot be made.
    lost = started(client, send_to="ben")
    stopped(client, lost)
    dictation.transcript_failed(Recording.objects.get(pk=lost.pk))
    nothing_went(lost, dictation.TRANSCRIPT_NOT_MADE)
    dictation.hold(Recording.objects.get(pk=lost.pk))

    # Do not send, pressed on the row while it waits.
    waiting = started(client, send_to="ben")
    stopped(client, waiting)
    client.post(reverse("dictation-hold", args=[waiting.pk]))
    dictation.on_transcript(transcribed(waiting))
    assert not DictationShare.objects.exists()

    # The colleague can no longer be sent recordings by the time it is ready.
    gone = started(client, send_to="ben")
    stopped(client, gone)
    # Another person's recording cannot be held from here.
    signed_in(client, ben)
    assert client.post(reverse("dictation-hold", args=[gone.pk])).status_code == 404
    signed_in(client, ana)
    ben.deactivated_at = timezone.now()
    ben.save()
    dictation.on_transcript(transcribed(gone))
    nothing_went(gone, "Ben Cole can no longer be sent recordings.")


def test_a_memo_cut_short_is_not_sent_by_itself(ana, ben, client, quiet_tasks):
    """v1.294.0: a colleague is not sent half a memo in the person's name.
    The row and Home say why, and the row says where the way out is."""
    signed_in(client, ana)
    recording = started(client, memo=True, send_to="ben", title="Long meeting")
    stopped(client, recording)
    recording = transcribed(recording)
    dictation.on_transcript(recording)
    summary = Summary.objects.get(recording=recording)
    summary.state = "done"
    summary.text = "Dear colleague, the first half of it"
    summary.cut_short = True
    summary.save()
    dictation.after_memo(summary.pk)
    dictation.after_memo(summary.pk)

    assert not DictationShare.objects.exists() and quiet_tasks["mail"] == []
    why = "The memo was cut short, so nothing was sent."
    recording = Recording.objects.get(pk=recording.pk)
    assert dictation.sending(recording) == {
        "state": "not_sent",
        "name": "Ben Cole",
        "why": why,
    }
    home = client.get(reverse("home")).content.decode()
    assert "The recording <b>Long meeting</b> was not sent to Ben Cole." in home
    assert why in home
    page = client.get(reverse("recordings")).content.decode()
    assert "Not sent to Ben Cole. " + why in page
    assert "It was cut short. Open it to write it again, longer." in page

    # Written again whole by hand, the row stops saying so; it still does not
    # go by itself, as any recording once said to be not sent.
    summary.cut_short = False
    summary.save()
    dictation.after_memo(summary.pk)
    page = client.get(reverse("recordings")).content.decode()
    assert "It was cut short." not in page
    assert not DictationShare.objects.exists()

    # A meeting's product is a summary, and the words follow it.
    meeting = started(client, memo=True, send_to="ben", style="meeting")
    stopped(client, meeting)
    meeting = transcribed(meeting)
    dictation.on_transcript(meeting)
    cut = Summary.objects.get(recording=meeting)
    cut.state = "done"
    cut.text = "Overview: the first half of it"
    cut.cut_short = True
    cut.save()
    dictation.after_memo(cut.pk)
    assert dictation.sending(Recording.objects.get(pk=meeting.pk))["why"] == (
        "The summary was cut short, so nothing was sent."
    )


def test_send_by_itself_is_only_for_a_recording_kept_on_its_own(ana, ben, client):
    from core import cases

    signed_in(client, ana)
    case = cases.create(ana, "Practice matter")
    in_case = client.get(reverse("record-new") + f"?case={case.pk}").content.decode()
    assert "Then send it to" not in in_case
    answer = client.post(
        reverse("record-start"),
        json.dumps({"case": str(case.pk), "send_to": "ben"}),
        "application/json",
    )
    assert answer.status_code == 200, answer.content
    assert Recording.objects.get(pk=answer.json()["id"]).send_to is None
    # With nobody to send to, the tick is greyed and says why.
    ben.delete()
    page = client.get(reverse("record-new")).content.decode()
    assert '<input type="checkbox" id="record-send" disabled>' in page
    assert "Nobody can be sent a recording yet." in page


# Default Dictation preferences (v1.265.0) ---------------------------------------


def saved(client, **wanted):
    return client.post(
        reverse("record-preferences"), json.dumps(wanted), "application/json"
    )


def test_default_dictation_preferences_are_each_persons_own(ana, ben, client):
    """The attorney's way: set it once, and every recording starts with it."""
    from core import cases
    from core.dictation import DictationPreferences

    signed_in(client, ana)
    # The line and the dialog are on the page, in the maintainer's words,
    # and the page opens as it always has until something is saved.
    page = client.get(reverse("record-new")).content.decode()
    assert (
        '<button type="button" class="link" id="open-preferences">Set default '
        "Dictation preferences</button>. Changing anything below only affects "
        "this recording." in page
    )
    assert '<h2 class="ui-dialog-title">Default Dictation preferences</h2>' in page
    assert 'value="dictation" data-product="memo" checked>' in page
    assert '<input type="checkbox" id="record-memo">' in page
    assert '<input type="checkbox" id="record-send">' in page
    assert not DictationPreferences.objects.exists()

    # A name that cannot be sent to is never saved, and neither is a tick
    # with no name or a style there is not.
    for wanted in (
        {"style": "dictation", "send": True, "send_to": "nobody at all"},
        {"style": "dictation", "send": True, "send_to": ""},
        {"style": "something else"},
    ):
        refused = saved(client, **wanted)
        assert refused.status_code == 400 and refused.json()["why"]
    assert not DictationPreferences.objects.exists()

    # Saved: a meeting, its summary written, sent to Ben.
    answer = saved(client, style="meeting", memo=True, send=True, send_to="ben")
    assert answer.status_code == 200, answer.content
    mine = DictationPreferences.objects.get(user=ana)
    assert (mine.style, mine.memo, mine.send_to) == ("meeting", True, ben)
    row = rows("Dictation preferences saved").get()
    assert row.actor_username == "ana"
    assert row.details == {
        "style": "meeting",
        "memo": True,
        "send_to": "ben",
        "folder": "",
        "kind": "",
    }
    # The page opens with them filled in, and the dialog on what is saved.
    page = client.get(reverse("record-new")).content.decode()
    assert 'value="meeting" data-product="summary" checked>' in page
    assert 'value="dictation" data-product="memo">' in page
    assert '<input type="checkbox" id="record-memo" checked>' in page
    assert '<input type="checkbox" id="record-send" checked>' in page
    assert 'list="record-colleagues" value="Ben Cole" placeholder' in page
    assert 'data-style="meeting" data-memo="1" data-send="Ben Cole"' in page
    # They are a starting point and nothing more: what Record sends decides.
    plain = started(client)
    assert plain.send_to is None and plain.memo_wanted is False

    # Ben's page is his own, and a case's door opens as it always has.
    signed_in(client, ben)
    theirs = client.get(reverse("record-new")).content.decode()
    assert 'value="dictation" data-product="memo" checked>' in theirs
    assert '<input type="checkbox" id="record-send">' in theirs
    signed_in(client, ana)
    case = cases.create(ana, "Practice matter")
    in_case = client.get(reverse("record-new") + f"?case={case.pk}").content.decode()
    assert "Set default Dictation preferences" not in in_case
    assert 'value="dictation" data-product="memo" checked>' in in_case
    assert "preferences-dialog" not in in_case

    # Saving again replaces the one row; unticking Then send it to clears it.
    saved(client, style="dictation", memo=False, send=False, send_to="ben")
    mine = DictationPreferences.objects.get(user=ana)
    assert (mine.style, mine.memo, mine.send_to) == ("dictation", False, None)
    assert DictationPreferences.objects.count() == 1


def test_preferences_that_can_no_longer_be_honoured_are_left_out_and_said(
    ana, ben, client
):
    signed_in(client, ana)
    saved(client, style="dictation", memo=True, send=True, send_to="Ben Cole")
    # The colleague can no longer be sent recordings: not ticked, and said.
    ben.deactivated_at = timezone.now()
    ben.save()
    page = client.get(reverse("record-new")).content.decode()
    assert "Your default colleague, Ben Cole, can no longer be sent recordings" in page
    assert 'id="record-send" disabled>' in page  # nobody else to send to here
    assert 'list="record-colleagues" value="" placeholder' in page
    # The office turns the assistant off: the tick is greyed, not ticked,
    # and what was saved is kept for when it is back.
    settings_store.set_to("assistant_available", False)
    page = client.get(reverse("record-new")).content.decode()
    assert '<input type="checkbox" id="record-memo" disabled>' in page
    assert 'data-memo="1"' in page
    assert dictation.preferences(ana)["memo"] is False


def test_the_memo_is_one_click_with_the_shipped_template(ana, client, quiet_tasks):
    recording = a_dictation(ana)
    template = dictation.memo_template()
    assert template is not None and template.recording_types == ["Dictation"]
    assert "do not summarise" in template.text and "[unclear]" in template.text
    signed_in(client, ana)
    page = client.get(reverse("recordings")).content.decode()
    assert "Write the memo" in page
    answer = client.post(reverse("dictation-memo", args=[recording.pk]))
    assert answer.status_code == 200
    memo = Summary.objects.get(pk=answer.json()["memo_id"])
    assert memo.template.key == "dictation" and memo.length == "detailed"
    assert quiet_tasks["summaries"] == [{"summary_id": str(memo.pk)}]
    told = client.get(reverse("dictation-state", args=[recording.pk])).json()
    assert told["memo"] == "queued" and told["state"] == "ready"
    # Written: the page offers Open the memo.
    memo.state = "done"
    memo.text = "Dear colleague"
    memo.save()
    page = client.get(reverse("recordings")).content.decode()
    assert (
        "Open the memo" in page and f"/recording/{recording.pk}?panel=summary" in page
    )
    # The viewer preselects As dictated for a dictation.
    assert SummaryTemplate.chosen_for(recording).key == "dictation"


def test_no_memo_before_the_transcript_or_without_the_assistant(ana, client):
    recording = a_dictation(ana, ready=False)
    signed_in(client, ana)
    answer = client.post(reverse("dictation-memo", args=[recording.pk]))
    assert answer.status_code == 400 and "transcript" in answer.json()["why"]


# Send to ---------------------------------------------------------------------------


def test_send_to_gives_one_colleague_that_dictation(
    ana, ben, client, quiet_tasks, monkeypatch
):
    monkeypatch.setenv("SMTP_HOST", "relay.example")
    monkeypatch.setenv("MAIL_FROM", "transcribe@example.org")
    recording = a_dictation(ana)
    signed_in(client, ana)
    told = client.get(reverse("dictation-who", args=[recording.pk])).json()
    assert [one["username"] for one in told["people"]] == ["ben"]
    answer = client.post(
        reverse("dictation-send", args=[recording.pk]),
        json.dumps({"who": "Ben Cole"}),
        "application/json",
    )
    assert answer.status_code == 200, answer.content
    share = DictationShare.objects.get(recording=recording, person=ben)
    assert share.attached is False  # no memo yet, and the setting is off
    row = rows("Dictation sent").get()
    assert row.details["recipient"] == "ben" and row.details["attached"] is False
    assert len(quiet_tasks["mail"]) == 1
    sent = quiet_tasks["mail"][0]
    assert sent["kind"] == mail.DICTATION and sent["to_address"] == "ben@example.org"
    assert (
        "sent you a recording" in sent["subject"]
        and "attach_memo" not in sent["details"]
    )
    # The link opens My recordings, where the words say it is, not Home
    # (v1.262.0).
    assert "Open it: " + mail.app_url("/recordings") + "\n" in sent["body"]
    # Ben sees it under Sent to you, reads it, and can do nothing more with it.
    signed_in(client, ben)
    page = client.get(reverse("recordings")).content.decode()
    assert "Sent to you" in page and recording.title in page
    assert "Write the memo" not in page and "Send to" not in page
    assert client.get(reverse("viewer", args=[recording.pk])).status_code == 200
    assert (
        client.post(
            reverse("dictation-send", args=[recording.pk]), "{}", "application/json"
        ).status_code
        == 404
    )
    assert (
        client.post(reverse("delete-recording", args=[recording.pk])).status_code == 404
    )
    # Sending again changes nothing; taking back removes it.
    signed_in(client, ana)
    client.post(
        reverse("dictation-send", args=[recording.pk]),
        json.dumps({"who": "ben"}),
        "application/json",
    )
    assert DictationShare.objects.filter(recording=recording).count() == 1
    answer = client.post(
        reverse("dictation-take-back", args=[recording.pk]), {"share": share.pk}
    )
    assert answer.status_code == 200
    assert not DictationShare.objects.filter(pk=share.pk).exists()
    assert rows("Dictation taken back").get().details["recipient"] == "ben"
    signed_in(client, ben)
    # "No page here" (v1.123.0), as a case somebody is not on answers.
    assert client.get(reverse("viewer", args=[recording.pk])).status_code == 404


def test_the_memo_rides_with_the_mail_only_when_the_office_says_so(
    ana, ben, client, quiet_tasks, monkeypatch
):
    monkeypatch.setenv("SMTP_HOST", "relay.example")
    monkeypatch.setenv("MAIL_FROM", "transcribe@example.org")
    recording = a_dictation(ana)
    memo = dictation.write_memo(recording, ana)
    memo.state = "done"
    memo.text = "Dear colleague, new paragraph."
    memo.save()
    settings_store.set_to("dictation_by_email", True)
    assert dictation.by_email()
    dictation.send(recording, ben, ana)
    sent = quiet_tasks["mail"][-1]
    assert sent["details"]["attach_memo"] == str(recording.pk)
    assert DictationShare.objects.get(recording=recording).attached is True
    # The files themselves, built when the mail goes: the memo as Word, and
    # the recording when it fits the limit.
    recording.folder.mkdir(parents=True, exist_ok=True)
    (recording.folder / "playback.m4a").write_bytes(b"\x00" * 2048)
    files, left_out = mail._attachments_for(str(recording.pk))
    names = [name for name, _ in files]
    assert names[0].endswith(" - memo.docx") and names[1].endswith(".m4a")
    assert names[0].startswith("Dictation") and names[1].startswith("Dictation")
    assert files[0][1][:2] == b"PK" and left_out == ""
    message = mail.build("ben@example.org", "s", "body", files)
    parts = [
        (part.get_filename(), part.get_content_type())
        for part in message.iter_attachments()
    ]
    assert parts[1] == (names[1], "audio/mp4")
    # Too large for the office's limit: left out, and the mail says so.
    settings_store.set_to("attachment_most_mb", 1)
    (recording.folder / "playback.m4a").write_bytes(b"\x00" * (2 * 1024 * 1024))
    files, left_out = mail._attachments_for(str(recording.pk))
    assert [name for name, _ in files] == [names[0]]
    assert "too large to attach" in left_out and "1 MB" in left_out
    # Off: nothing rides.
    settings_store.set_to("dictation_by_email", False)
    other = person("cy", "Cy Ng", "cy@example.org")
    dictation.send(recording, other, ana)
    assert "attach_memo" not in quiet_tasks["mail"][-1]["details"]


# Retention ----------------------------------------------------------------------------


def test_the_offices_retention_takes_each_dictation_on_its_own(ana, client):
    recording = a_dictation(ana)
    assert dictation.days_left(recording) == 30
    Recording.objects.filter(pk=recording.pk).update(
        last_used=timezone.now() - timedelta(days=25)
    )
    recording.refresh_from_db()
    assert dictation.days_left(recording) == 5
    signed_in(client, ana)
    page = client.get(reverse("recordings")).content.decode()
    assert "unless opened" in page and 'class="expiring"' in page
    assert dictation.for_tonights_digest() == {
        ana.pk: [{"title": recording.title, "days_left": 5}]
    }
    # Opening it starts the clock over.
    client.get(reverse("viewer", args=[recording.pk]))
    recording.refresh_from_db()
    assert dictation.days_left(recording) == 30
    # Run out: the sweep deletes it, for good, with the recording's own row.
    Recording.objects.filter(pk=recording.pk).update(
        last_used=timezone.now() - timedelta(days=31)
    )
    assert dictation.sweep() == {"deleted": 1}
    assert not Recording.objects.filter(pk=recording.pk).exists()
    assert rows("Recording deleted").get().details["cause"] == "retention"
    # The sweep runs whatever Folder management says.
    settings_store.set_to("folder_management", False)
    assert dictation.sweep() == {"deleted": 0}


def test_the_digest_carries_the_dictations_block(ana, ben, monkeypatch, quiet_tasks):
    monkeypatch.setenv("SMTP_HOST", "relay.example")
    monkeypatch.setenv("MAIL_FROM", "transcribe@example.org")
    recording = a_dictation(ana)
    sent = mail.send_digests({}, {ana.pk: [{"title": recording.title, "days_left": 3}]})
    assert sent == 1
    body = quiet_tasks["mail"][-1]["body"]
    assert "Dictations deleting soon:" in body
    assert f"- {recording.title}: deletes in 3 days unless opened" in body
    assert "- (none)" in body


# Folders, and Recorded here's own keep period (v1.266.0) --------------------------


def folder_post(client, address, *args, **body):
    return client.post(
        reverse(address, args=args), json.dumps(body), "application/json"
    )


def test_folders_sort_a_persons_own_recordings_and_nothing_else(ana, ben, client):
    """A Folder is the person's own name for a group of their recordings."""
    from core.dictation import RecordingFolder

    letter = a_dictation(ana)
    notes = a_dictation(ana)
    signed_in(client, ana)
    # With no Folder the page is as it was, plus New folder.
    page = client.get(reverse("recordings")).content.decode()
    assert (
        '<button type="button" class="chip sys" id="new-folder">New folder</button>'
        in page
    )
    assert "folder-head" not in page and "folder-of" not in page
    assert "Folders are yours, for sorting; they do not change how long" in page

    # Made, with its row in the log; a name is needed, once, and not too long.
    made = folder_post(client, "folder-new", name="  Dictations  ")
    assert made.status_code == 200 and made.json()["name"] == "Dictations"
    folder = RecordingFolder.objects.get(user=ana)
    assert rows("Folder made").get().object_label == "Dictations"
    for name in ("", "dictations", "x" * 41):
        refused = folder_post(client, "folder-new", name=name)
        assert refused.status_code == 400 and refused.json()["why"]
    assert RecordingFolder.objects.count() == 1

    # A recording is moved in by the box on its row. Sorting is not use:
    # the clock is where it was.
    Recording.objects.filter(pk=letter.pk).update(
        last_used=timezone.now() - timedelta(days=10)
    )
    moved = folder_post(client, "dictation-folder", letter.pk, folder=str(folder.pk))
    assert moved.status_code == 200 and moved.json()["folder"] == "Dictations"
    letter.refresh_from_db()
    assert letter.sort_folder == folder and dictation.days_left(letter) == 20
    page = client.get(reverse("recordings")).content.decode()
    assert "<b>Dictations</b>" in page and "1 recording</span>" in page
    assert "<b>In no folder</b>" in page
    assert f'<option value="{folder.pk}" selected>Dictations</option>' in page
    # One folder alone, by its name over the list.
    only = client.get(reverse("recordings") + f"?folder={folder.pk}").content.decode()
    assert f'data-recording="{letter.pk}"' in only
    assert f'<tr data-recording="{notes.pk}"' not in only
    loose = client.get(reverse("recordings") + "?folder=none").content.decode()
    assert f'<tr data-recording="{notes.pk}"' in loose
    assert f'<tr data-recording="{letter.pk}"' not in loose

    # Nobody else's: Ben cannot rename it, remove it, or put his own in it,
    # and Ana cannot sort a recording that is not hers.
    bens = a_dictation(ben)
    signed_in(client, ben)
    assert (
        folder_post(client, "folder-rename", folder.pk, name="Mine").status_code == 404
    )
    assert folder_post(client, "folder-remove", folder.pk).status_code == 404
    refused = folder_post(client, "dictation-folder", bens.pk, folder=str(folder.pk))
    assert refused.status_code == 400
    assert "Dictations" not in client.get(reverse("recordings")).content.decode()
    signed_in(client, ana)
    assert (
        folder_post(
            client, "dictation-folder", bens.pk, folder=str(folder.pk)
        ).status_code
        == 404
    )

    # Sent to Ben, it is under Sent to you for him as ever, with no folder.
    dictation.send(letter, ben, ana)
    signed_in(client, ben)
    theirs = client.get(reverse("recordings")).content.decode()
    assert letter.title in theirs and "folder-head" not in theirs
    signed_in(client, ana)

    # Renamed; then removed, which deletes nothing: the recording is in no
    # folder, and the row says how many it held.
    renamed = folder_post(client, "folder-rename", folder.pk, name="Letters")
    assert renamed.status_code == 200
    assert rows("Folder renamed").get().details["was"] == "Dictations"
    removed = folder_post(client, "folder-remove", folder.pk)
    assert removed.json() == {"ok": True, "recordings": 1}
    assert rows("Folder removed").get().details["recordings"] == 1
    letter.refresh_from_db()
    assert letter.sort_folder is None
    assert Recording.objects.filter(pk__in=[letter.pk, notes.pk]).count() == 2
    assert not RecordingFolder.objects.exists()


def test_the_folder_is_chosen_before_record_and_in_the_preferences(ana, ben, client):
    from core import cases
    from core.dictation import DictationPreferences

    signed_in(client, ana)
    mine = dictation.make_folder(ana, "Investigation notes")
    bens = dictation.make_folder(ben, "Ben's own")
    page = client.get(reverse("record-new")).content.decode()
    assert "<b>Save it in folder</b>" in page and "<b>Save them in folder</b>" in page
    assert f'<option value="{mine.pk}">Investigation notes</option>' in page
    assert "Ben's own" not in page and "Ben&#x27;s own" not in page
    assert (
        "A folder only sorts it on My recordings. It is kept for 30 days either way."
        in page
    )

    # Chosen before Record: the recording is made in it.
    assert started(client, folder=str(mine.pk)).sort_folder == mine
    assert started(client).sort_folder is None
    # Somebody else's folder, or one that is gone, costs no recording.
    before = Recording.objects.count()
    for wrong in (str(bens.pk), "999999"):
        answer = client.post(
            reverse("record-start"),
            json.dumps({"dictation": True, "kind": as_dictated(), "folder": wrong}),
            "application/json",
        )
        assert answer.status_code == 400 and "folder" in answer.json()["why"]
    assert Recording.objects.count() == before
    # A recording into a case has no folder, whatever is sent.
    case = cases.create(ana, "Practice matter")
    in_case = client.post(
        reverse("record-start"),
        json.dumps({"case": str(case.pk), "folder": str(mine.pk)}),
        "application/json",
    )
    assert Recording.objects.get(pk=in_case.json()["id"]).sort_folder is None
    assert "Save it in folder" not in (
        client.get(reverse("record-new") + f"?case={case.pk}").content.decode()
    )

    # In the preferences: saved, and the page opens with it chosen.
    assert saved(client, style="dictation", folder=str(bens.pk)).status_code == 400
    assert saved(client, style="dictation", folder=str(mine.pk)).status_code == 200
    assert DictationPreferences.objects.get(user=ana).folder == mine
    assert rows("Dictation preferences saved").get().details["folder"] == (
        "Investigation notes"
    )
    page = client.get(reverse("record-new")).content.decode()
    assert f'<option value="{mine.pk}" selected>Investigation notes</option>' in page
    assert f'data-folder="{mine.pk}"' in page
    # The folder removed: the preference is simply no folder.
    dictation.remove_folder(mine)
    assert dictation.preferences(ana)["folder"] == ""


def test_recorded_here_is_kept_by_its_own_setting(ana, client):
    """One Admin number for Recorded here, apart from the Retention period."""
    from core import panel

    recording = a_dictation(ana)
    Recording.objects.filter(pk=recording.pk).update(
        last_used=timezone.now() - timedelta(days=20)
    )
    recording.refresh_from_db()
    assert dictation.days_left(recording) == 10
    # The Retention period moves cases, not these.
    settings_store.set_to("retention_days", 90)
    assert dictation.days_left(recording) == 10
    settings_store.set_to("recorded_here_days", 60)
    assert dictation.days_left(recording) == 40
    signed_in(client, ana)
    page = client.get(reverse("recordings")).content.decode()
    assert "kept 60 days</span>" in page
    assert "Kept for 60 days, counted from the last time each was opened." in page

    # Lowered: the tray says how many go tonight, before it is applied; a
    # number that takes nothing says that; a higher one says nothing.
    note = panel.tray_rows({"recorded_here_days": 14})[0]["note"]
    assert note == (
        "1 recording under Recorded here has not been used for 14 days or more "
        "and will be deleted at tonight's sweep, for good. There is no Recycle "
        "bin for these."
    )
    assert (
        "nothing is deleted tonight"
        in (panel.tray_rows({"recorded_here_days": 45})[0]["note"])
    )
    assert panel.tray_rows({"recorded_here_days": 90})[0]["note"] == ""
    # And the sweep takes it at the new number, not before.
    assert dictation.sweep() == {"deleted": 0}
    settings_store.set_to("recorded_here_days", 14)
    assert dictation.sweep() == {"deleted": 1}

    # The warning must fit inside it, as inside the Retention period.
    with pytest.raises(ValueError, match="Recorded here: kept for"):
        settings_store.check_together({"recorded_here_days": 7})
    settings_store.check_together({"recorded_here_days": 7, "warning_days": 3})


# One place for a recording (v1.258.0) --------------------------------------------


def test_a_recording_added_to_a_case_leaves_the_list_and_is_counted_under_it(
    ana, ben, client
):
    # Until v1.258.0 a recording made here and added to a case stayed in
    # Recorded here with the case's name under its title, and was in the case
    # as well: in two places.
    from core.cases import Case

    settings_store.set_to("folder_management", True)
    case = Case.objects.create(owner=ana, name="Harbour Lane")
    kept = a_dictation(ana)
    kept.title = "Dictation kept on its own"
    kept.save()
    moved = a_dictation(ana)
    moved.title = "Dictation that went to a case"
    moved.case = case
    moved.save()
    share = DictationShare.objects.create(recording=moved, person=ben, sent_by=ana)
    signed_in(client, ana)
    page = client.get(reverse("recordings")).content.decode()
    assert "What is yours and in no case." in page
    listed = page.split('id="my-dictations"')[1].split("</table>")[0]
    assert "Dictation kept on its own" in listed
    assert "Dictation that went to a case" not in listed
    assert "In the case Harbour Lane" not in page
    # One line under the list counts it, and opens it with its case; Send to
    # and Take back are kept there, since they live nowhere else.
    assert "1 recording you made is in a case</summary>" in page
    fold = page.split('id="cased-dictations"')[1].split("</table>")[0]
    assert "Dictation that went to a case" in fold
    assert f'<a href="/case/{case.pk}">Harbour Lane</a>' in fold
    assert f'data-share="{share.pk}"' in fold and "Take back" in fold
    assert f'class="btn small send-to" data-recording="{moved.pk}"' in fold
    assert "Add to a case" not in fold and "Delete" not in fold
    # Each part says how long it is kept, beside its heading.
    assert ">kept 30 days</span>" in page and ">gone at sign-out</span>" in page
    # Home counts what is in no case, as the page lists it.
    home = client.get(reverse("home")).content.decode()
    assert "1 recorded here" in home
    # The case lists it either way.
    assert (
        "Dictation that went to a case"
        in client.get(reverse("case", args=[case.pk])).content.decode()
    )


def test_nothing_in_a_case_shows_no_line(ana, client):
    a_dictation(ana)
    signed_in(client, ana)
    page = client.get(reverse("recordings")).content.decode()
    assert 'id="made-in-case"' not in page and "in a case</summary>" not in page

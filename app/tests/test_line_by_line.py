"""Naming line by line and Checked lines (v1.284.0; Phase 5 chapter 3).

A person says who a Speaker is, then answers yes or no to its lines; one
button gives the name to the lines answered yes and to no other. The lines a
person answered for are Checked lines, the Speaker check's proposal on a line
answered either way is closed as answered by a person, and one Undo puts all
of it back. No audit row carries a name.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from core import speaker_check, viewer
from core.assistant import Handover, SpeakerCorrection
from core.audit import Row
from core.jobs import Segment
from core.people import Person
from tests.helpers import signed_in
from tests.test_people import a_case as _a_case  # noqa: F401
from tests.test_people import a_recording
from tests.test_people import owner as _owner  # noqa: F401

HERE = Path(__file__).resolve().parents[1]


@pytest.fixture
def owner(_owner):  # noqa: F811
    return _owner


@pytest.fixture
def a_case(_a_case):  # noqa: F811
    return _a_case


def post(client, url, body):
    return client.post(url, data=json.dumps(body), content_type="application/json")


def a_long_recording(owner, case):
    """Speaker 1 holds five lines (two of them really somebody else's) and
    Speaker 2 one."""
    recording = a_recording(owner, case)
    transcript = recording.transcript
    for start, text in ((40.0, "Step out."), (80.0, "Of course."), (120.0, "Hands.")):
        Segment.objects.create(
            transcript=transcript,
            start=start,
            end=start + 4,
            text=text,
            speaker="Speaker 1",
            speaker_label="SPEAKER_00",
        )
    return recording


def lines_of(recording, name):
    return list(
        recording.transcript.segments.filter(speaker=name)
        .order_by("start")
        .values_list("pk", flat=True)
    )


def checked_of(recording):
    return set(
        recording.transcript.segments.filter(checked=True).values_list("pk", flat=True)
    )


# The one button -------------------------------------------------------------------


def test_the_name_goes_on_the_lines_answered_yes_and_no_other(client, owner, a_case):
    recording = a_long_recording(owner, a_case)
    signed_in(client, owner)
    mine = lines_of(recording, "Speaker 1")
    yes, no = [mine[0], mine[1], mine[4]], [mine[2], mine[3]]
    answer = post(
        client,
        f"/recording/{recording.pk}/speaker/by-line",
        {"from": "Speaker 1", "to": "Dana Reyes", "yes": yes, "no": no},
    )
    assert answer.status_code == 200, answer.content
    assert answer.json()["changed"] == 3 and answer.json()["left"] == 2
    # The lines answered no keep the app's label.
    assert lines_of(recording, "Dana Reyes") == yes
    assert lines_of(recording, "Speaker 1") == no
    # Only the lines a person said yes to are checked.
    assert checked_of(recording) == set(yes)
    assert Person.objects.filter(case=a_case, name="Dana Reyes").exists()
    transcript = recording.transcript
    transcript.refresh_from_db()
    assert len(transcript.speaker_changes) == 1
    told = viewer.last_change_told(transcript)
    assert "3 lines from 0:00 to 12:04 are now Dana Reyes's." in told["words"]
    assert "Speaker 1 keeps 2 lines here." in told["words"]
    assert "Dana Reyes is heard on 1 recording in this case." in told["words"]
    assert "unheard" not in told
    assert viewer.last_change_line(transcript) == (
        "giving 3 lines of Speaker 1 to Dana Reyes, line by line"
    )
    # One row, counts only, and none of the rows another way of moving writes.
    row = Row.objects.get(event="Speaker named line by line")
    assert row.details["lines_given"] == 3 and row.details["lines_left"] == 2
    assert row.details["lines_unheard"] == 0 and row.details["joined"] is False
    assert "Dana" not in json.dumps(row.details)
    assert not Row.objects.filter(
        event__in=["Speaker changed on several lines", "Speaker renamed"]
    ).exists()
    # One Undo: the lines go back and so do the marks.
    assert client.post(f"/recording/{recording.pk}/speakers/undo").status_code == 200
    assert lines_of(recording, "Speaker 1") == mine
    assert checked_of(recording) == set()


def test_every_line_yes_is_the_rename(client, owner, a_case):
    recording = a_long_recording(owner, a_case)
    signed_in(client, owner)
    mine = lines_of(recording, "Speaker 1")
    answer = post(
        client,
        f"/recording/{recording.pk}/speaker/by-line",
        {"from": "Speaker 1", "to": "Dana Reyes", "yes": mine},
    )
    assert answer.status_code == 200 and answer.json()["left"] == 0
    assert lines_of(recording, "Speaker 1") == []
    assert checked_of(recording) == set(mine)
    transcript = recording.transcript
    transcript.refresh_from_db()
    last = transcript.speaker_changes[-1]
    assert last["from"] == "Speaker 1" and last["by_line"]["yes"] == 5
    words = viewer.last_change_told(transcript)["words"]
    assert "Speaker 1 is now Dana Reyes on this recording: 5 lines." in words
    assert Row.objects.filter(event="Speaker named line by line").count() == 1
    assert not Row.objects.filter(event="Speaker renamed").exists()
    assert client.post(f"/recording/{recording.pk}/speakers/undo").status_code == 200
    assert lines_of(recording, "Speaker 1") == mine and checked_of(recording) == set()


def test_the_rest_are_all_takes_lines_unheard_and_says_so(client, owner, a_case):
    recording = a_long_recording(owner, a_case)
    signed_in(client, owner)
    mine = lines_of(recording, "Speaker 1")
    answer = post(
        client,
        f"/recording/{recording.pk}/speaker/by-line",
        {
            "from": "Speaker 1",
            "to": "Dana Reyes",
            "yes": mine[:1],
            "no": mine[1:2],
            "unheard": mine[2:],
        },
    )
    assert answer.status_code == 200 and answer.json()["changed"] == 4
    # A line taken unheard has the name and is not a checked line.
    assert lines_of(recording, "Dana Reyes") == [mine[0], *mine[2:]]
    assert checked_of(recording) == {mine[0]}
    recording.transcript.refresh_from_db()
    told = viewer.last_change_told(recording.transcript)
    assert told["unheard"] == 3 and told["unheard_name"] == "Dana Reyes"
    assert (
        Row.objects.get(event="Speaker named line by line").details["lines_unheard"]
        == 3
    )
    page = client.get(f"/recording/{recording.pk}").content.decode()
    assert "You did not hear 3 of those lines." in page
    assert "If some are not Dana Reyes's, press" in page


def test_a_name_already_on_the_recording_joins_line_by_line(client, owner, a_case):
    recording = a_long_recording(owner, a_case)
    signed_in(client, owner)
    # Speaker 2 is named first, by the rename as before.
    assert (
        post(
            client,
            f"/recording/{recording.pk}/speakers",
            {"from": "Speaker 2", "to": "Dana Reyes", "join": "ask"},
        ).status_code
        == 200
    )
    mine = lines_of(recording, "Speaker 1")
    answer = post(
        client,
        f"/recording/{recording.pk}/speaker/by-line",
        {"from": "Speaker 1", "to": "Dana Reyes", "yes": mine},
    )
    # No question: the yes to each line was the answer.
    assert answer.status_code == 200
    assert len(lines_of(recording, "Dana Reyes")) == 6
    row = Row.objects.get(event="Speaker named line by line")
    assert row.details["joined"] is True
    assert not Row.objects.filter(event="Speakers merged").exists()
    assert client.post(f"/recording/{recording.pk}/speakers/undo").status_code == 200
    assert lines_of(recording, "Speaker 1") == mine
    assert len(lines_of(recording, "Dana Reyes")) == 1


def test_what_the_door_refuses(client, owner, a_case):
    recording = a_long_recording(owner, a_case)
    signed_in(client, owner)
    url = f"/recording/{recording.pk}/speaker/by-line"
    mine = lines_of(recording, "Speaker 1")
    other = lines_of(recording, "Speaker 2")
    # A name is needed, and a different one.
    assert (
        post(client, url, {"from": "Speaker 1", "to": "", "yes": mine}).status_code
        == 400
    )
    assert (
        post(
            client, url, {"from": "Speaker 1", "to": "Speaker 1", "yes": mine}
        ).status_code
        == 400
    )
    # Nothing answered yes.
    assert (
        post(client, url, {"from": "Speaker 1", "to": "Dana", "no": mine}).status_code
        == 400
    )
    # A line that is not that Speaker's, and a line answered twice.
    assert (
        post(client, url, {"from": "Speaker 1", "to": "Dana", "yes": other}).status_code
        == 409
    )
    assert (
        post(
            client,
            url,
            {"from": "Speaker 1", "to": "Dana", "yes": mine[:2], "no": mine[1:3]},
        ).status_code
        == 409
    )
    assert (
        post(client, url, {"from": "Speaker 1", "to": "Dana", "yes": "x"}).status_code
        == 400
    )
    assert lines_of(recording, "Speaker 1") == mine
    assert not Row.objects.filter(event="Speaker named line by line").exists()
    # Somebody with no standing on the recording.
    from core.models import User

    signed_in(client, User.objects.create(username="nobody", display_name="nobody"))
    assert (
        post(client, url, {"from": "Speaker 1", "to": "Dana", "yes": mine}).status_code
        == 404
    )


# Not sure, skip (v1.285.0) ----------------------------------------------------------


def test_a_skipped_line_stays_and_nothing_is_recorded_against_it(client, owner, a_case):
    recording = a_long_recording(owner, a_case)
    signed_in(client, owner)
    url = f"/recording/{recording.pk}/speaker/by-line"
    mine = lines_of(recording, "Speaker 1")
    yes, no, skipped = mine[:2], [mine[2]], [mine[3], mine[4]]
    on_no = a_proposal(recording, mine[2])
    on_skipped = a_proposal(recording, mine[3])
    answer = post(
        client,
        url,
        {
            "from": "Speaker 1",
            "to": "Dana Reyes",
            "yes": yes,
            "no": no,
            "skipped": skipped,
        },
    )
    assert answer.status_code == 200, answer.content
    assert answer.json()["changed"] == 2 and answer.json()["left"] == 3
    # A skipped line keeps the app's label, as a no does, and is not checked.
    assert lines_of(recording, "Dana Reyes") == yes
    assert lines_of(recording, "Speaker 1") == no + skipped
    assert checked_of(recording) == set(yes)
    # A no is an answer and closes the check's proposal; a skip is none.
    on_no.refresh_from_db()
    on_skipped.refresh_from_db()
    assert on_no.state == SpeakerCorrection.ANSWERED
    assert on_skipped.state == SpeakerCorrection.PENDING
    # The row counts the skipped, and still holds no name.
    row = Row.objects.get(event="Speaker named line by line")
    assert row.details["lines_skipped"] == 2 and row.details["lines_left"] == 3
    assert row.details["proposals_closed"] == 1
    assert "Dana" not in json.dumps(row.details)
    transcript = recording.transcript
    transcript.refresh_from_db()
    assert transcript.speaker_changes[-1]["by_line"]["skipped"] == 2
    # One Undo, as for any naming.
    assert client.post(f"/recording/{recording.pk}/speakers/undo").status_code == 200
    assert lines_of(recording, "Speaker 1") == mine


def test_what_the_door_refuses_of_skipped_lines(client, owner, a_case):
    recording = a_long_recording(owner, a_case)
    signed_in(client, owner)
    url = f"/recording/{recording.pk}/speaker/by-line"
    mine = lines_of(recording, "Speaker 1")
    other = lines_of(recording, "Speaker 2")
    # Skipping every line gives nobody a line.
    body = {"from": "Speaker 1", "to": "Dana", "skipped": mine}
    assert post(client, url, body).status_code == 400
    # A skipped line that is not that Speaker's, and one also answered.
    body = {"from": "Speaker 1", "to": "Dana", "yes": mine[:1], "skipped": other}
    assert post(client, url, body).status_code == 409
    body = {"from": "Speaker 1", "to": "Dana", "yes": mine[:2], "skipped": mine[1:3]}
    assert post(client, url, body).status_code == 409
    body = {"from": "Speaker 1", "to": "Dana", "yes": mine[:1], "skipped": "x"}
    assert post(client, url, body).status_code == 400
    assert lines_of(recording, "Speaker 1") == mine
    assert not Row.objects.filter(event="Speaker named line by line").exists()


# The check's own proposals ----------------------------------------------------------


def a_proposal(recording, pk, to="Speaker 2", **more):
    segment = Segment.objects.get(pk=pk)
    return SpeakerCorrection.objects.create(
        transcript=recording.transcript,
        segment=segment,
        start=segment.start,
        quote=segment.text,
        speaker_from=segment.speaker,
        speaker_to=to,
        **more,
    )


def test_an_answer_settles_the_checks_proposal_for_that_line(client, owner, a_case):
    recording = a_long_recording(owner, a_case)
    signed_in(client, owner)
    mine = lines_of(recording, "Speaker 1")
    on_yes = a_proposal(recording, mine[0])
    on_no = a_proposal(recording, mine[2])
    not_reached = a_proposal(recording, mine[4])
    mixed = a_proposal(recording, mine[1], split_at=1, split_part="second")
    answer = post(
        client,
        f"/recording/{recording.pk}/speaker/by-line",
        {"from": "Speaker 1", "to": "Dana Reyes", "yes": mine[:2], "no": mine[2:4]},
    )
    assert answer.status_code == 200
    for one in (on_yes, on_no, not_reached, mixed):
        one.refresh_from_db()
    # Either answer closes it, as neither accepted nor dismissed.
    assert on_yes.state == on_no.state == SpeakerCorrection.ANSWERED
    assert on_yes.decided_by == owner
    # A line not reached keeps its proposal; a mixed line's split is never
    # closed by an answer, since neither answer can give half a line.
    assert not_reached.state == SpeakerCorrection.PENDING
    assert mixed.state != SpeakerCorrection.ANSWERED
    assert speaker_check.score(recording.transcript).get("answered") == 2
    assert (
        Row.objects.get(event="Speaker named line by line").details["proposals_closed"]
        == 2
    )
    # Undo brings back what the naming closed.
    assert client.post(f"/recording/{recording.pk}/speakers/undo").status_code == 200
    on_yes.refresh_from_db()
    on_no.refresh_from_db()
    assert on_yes.state == on_no.state == SpeakerCorrection.PENDING
    assert on_yes.decided_by is None


def test_a_hand_over_closes_once_every_line_after_it_is_answered(client, owner, a_case):
    recording = a_long_recording(owner, a_case)
    signed_in(client, owner)
    mine = lines_of(recording, "Speaker 1")
    handover = Handover.objects.create(
        transcript=recording.transcript, speaker="Speaker 1", at=100.0, lines_after=2
    )
    url = f"/recording/{recording.pk}/speaker/by-line"
    # One of the two lines after it is not reached: the Hand-over waits.
    post(client, url, {"from": "Speaker 1", "to": "Dana Reyes", "yes": mine[:4]})
    handover.refresh_from_db()
    assert handover.state == Handover.PENDING
    client.post(f"/recording/{recording.pk}/speakers/undo")
    # Both answered, one yes and one no: the yes and no was the split.
    post(
        client,
        url,
        {"from": "Speaker 1", "to": "Dana Reyes", "yes": mine[:4], "no": mine[4:]},
    )
    handover.refresh_from_db()
    assert handover.state == Handover.ANSWERED
    client.post(f"/recording/{recording.pk}/speakers/undo")
    handover.refresh_from_db()
    assert handover.state == Handover.PENDING


def test_the_check_proposes_nothing_for_a_checked_line(owner, a_case):
    recording = a_long_recording(owner, a_case)
    transcript = recording.transcript
    mine = lines_of(recording, "Speaker 1")
    Segment.objects.filter(pk=mine[0]).update(checked=True)

    def found(pk):
        return {
            "segment_id": pk,
            "start": 0.0,
            "quote": "words",
            "from": "Speaker 1",
            "to": "Speaker 2",
            "reason": "a reason",
        }

    speaker_check._store(transcript, {1: found(mine[0]), 2: found(mine[1])})
    assert list(transcript.corrections.values_list("segment_id", flat=True)) == [
        mine[1]
    ]


# Checked lines, wherever a line changes hands ---------------------------------------


def test_a_line_given_by_hand_is_checked_and_a_swap_takes_the_mark(
    client, owner, a_case
):
    recording = a_long_recording(owner, a_case)
    signed_in(client, owner)
    mine = lines_of(recording, "Speaker 1")
    # One line by its own list.
    assert (
        post(
            client,
            f"/recording/{recording.pk}/segment/{mine[0]}/speaker",
            {"speaker": "Dana Reyes"},
        ).status_code
        == 200
    )
    assert checked_of(recording) == {mine[0]}
    # Lines ticked together: every ticked line, one already theirs among them.
    assert (
        post(
            client,
            f"/recording/{recording.pk}/lines/speaker",
            {"segments": [mine[0], mine[1]], "speaker": "Dana Reyes"},
        ).status_code
        == 200
    )
    assert checked_of(recording) == {mine[0], mine[1]}
    # A swap moves lines with no answer for each, so their marks go.
    assert (
        post(
            client,
            f"/recording/{recording.pk}/speakers/swap",
            {"a": "Dana Reyes", "b": "Speaker 2", "start": 0, "end": 30},
        ).status_code
        == 200
    )
    assert checked_of(recording) == {mine[1]}
    # Undo of the swap puts the mark back; Undo of the ticks takes theirs.
    client.post(f"/recording/{recording.pk}/speakers/undo")
    assert checked_of(recording) == {mine[0], mine[1]}
    client.post(f"/recording/{recording.pk}/speakers/undo")
    assert checked_of(recording) == {mine[0]}
    client.post(f"/recording/{recording.pk}/speakers/undo")
    assert checked_of(recording) == set()


def test_one_accept_checks_the_line_and_accept_all_does_not(client, owner, a_case):
    recording = a_long_recording(owner, a_case)
    signed_in(client, owner)
    mine = lines_of(recording, "Speaker 1")
    alone = a_proposal(recording, mine[0])
    assert client.post(f"/correction/{alone.pk}/accept").json()["changed"] == 1
    assert checked_of(recording) == {mine[0]}
    a_proposal(recording, mine[1])
    a_proposal(recording, mine[2])
    transcript = recording.transcript
    for one in transcript.corrections.filter(state=SpeakerCorrection.PENDING):
        speaker_check.accept(one, by=owner, alone=False)
    assert checked_of(recording) == {mine[0]}
    # A rename keeps the marks: the line has not changed hands.
    post(
        client,
        f"/recording/{recording.pk}/speakers",
        {"from": "Speaker 2", "to": "Sam Okafor", "join": "ask"},
    )
    assert checked_of(recording) == {mine[0]}


# The page ---------------------------------------------------------------------------


def test_the_page_carries_the_flow_and_the_notices(client, owner, a_case):
    recording = a_long_recording(owner, a_case)
    signed_in(client, owner)
    page = client.get(f"/recording/{recording.pk}").content.decode()
    # The notice beside the Speakers, in a quiet voice.
    assert 'id="cast-careful"' in page
    assert "Speakers are the app's best guess." in page
    assert "Listen before you rely on who said a line." in page
    assert "You did not hear" not in page
    script = (HERE / "static" / "viewer.js").read_text(encoding="utf-8")
    for words in (
        "function walkLines(name, to, role, pressed)",
        "function whoNext(at)",
        "The app sorted these lines by voice, and it can be wrong. Say who this "
        "is, then you hear each line and say yes or no.",
        "Lines for ",
        "<b>Is this ",
        "'s lines in turn, and the transcript follows. Say yes or no to each, "
        "or skip one you cannot tell.",
        # Not sure, skip (v1.285.0).
        "<kbd>S</kbd><span class='nm'>Not sure, skip",
        " skipped · ",
        " · you skipped it",
        " of those you skipped.",
        "data-hear-skipped>Hear the skipped ",
        "function walkAgain()",
        'else if (key === "s") { walkAnswer("skip"); }',
        "the ones you skipped",
        " you said no to",
        "skipped: []",
        "Hear again <kbd>Space</kbd>",
        "<kbd>Y</kbd><span class='nm'>Yes, ",
        "<kbd>N</kbd><span class='nm'>No, someone else",
        " to hear</span>",
        "Back one line",
        "The rest are all ",
        "Stop here",
        ", to name next.",
        "That is every line of ",
        " of them you did not hear.",
        "Go back",
        "Who next?",
        "Still to name on this recording",
        "the ones you said no to",
        "Each goes the same way: say who it is, then yes or no to each line.",
        "Done for now",
        "Undo, above the transcript, takes it back.",
        "/speaker/by-line",
    ):
        assert words in script, words
    picker = (HERE / "static" / "picker.js").read_text(encoding="utf-8")
    assert "options.notice" in picker and "class='gentle'" in picker
    css = (HERE / "static" / "app.css").read_text(encoding="utf-8")
    for rule in (
        ".picker .hear-answers",
        ".picker .playbar",
        "body.picking #transcript li.seg.now-playing",
        ".cast.folded .gentle",
        "li.seg.can-tick.said-skip::before",
        ".picker .hear-answers button.skip",
    ):
        assert rule in css, rule


def test_the_box_begins_where_the_person_pressed():
    """v1.289.1, at the maintainer's word of 2026-12-16: a naming begun from a
    line in the middle of a transcript had gone "all the way back at the top"
    of that Speaker, "jarring and confusing". The box begins at the Speaker's
    next line after the one pressed and comes round to the earlier lines
    after the last, saying so beside the count. The line pressed is still a
    yes that is not asked, and with no line pressed it begins at the first."""
    script = (HERE / "static" / "viewer.js").read_text(encoding="utf-8")
    start = script.index("  function walkLines(name, to, role, pressed) {")
    walk = script[start : script.index("window.Picker.sheet({", start)]
    # The line pressed, found among the Speaker's lines, and counted as yes.
    assert (
        'var began = typeof pressed === "number" ? queue.indexOf(pressed) : -1;' in walk
    )
    assert "if (began !== -1) { answers[pressed] = true; }" in walk
    # First the lines after it, then the lines before it.
    after = walk.index("for (var after = began + 1; after < queue.length")
    before = walk.index("for (var before = 0; before < began")
    assert after < before
    # The old start, the first line with no answer from the top, is gone.
    assert "var pos = 0;" not in walk
    assert "began: began" in walk
    # Among the earlier lines the count says so, in the row that is always
    # there, so the answers do not move.
    assert '(w.pos < w.began ? " · earlier in the recording" : "")' in script
    # The words of the specification that say so.
    spec = (HERE.parent / "docs" / "spec" / "SPEC-PHASE-5.md").read_text(
        encoding="utf-8"
    )
    assert "It now **begins where the person is**" in spec
    assert "counts as yes already and is not asked." in spec

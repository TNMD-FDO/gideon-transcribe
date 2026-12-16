"""Manage speakers, line by line (v1.286.0; Phase 5 chapter 3).

The Speakers page of a recording becomes the sit-down version of naming line
by line: every Speaker in turn, with a count of the lines a person has
checked. Three things are new on the server. A Speaker named before has its
lines checked through the same door, and the lines answered no become a new
Speaker without a name. A label remembers who it is not. And a Speaker
nobody can place is left with its label ("I can't tell who this is"), with
its own audit row. One Undo puts each of them back, and no row carries a
name.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from core import viewer
from core.assistant import SpeakerCorrection
from core.audit import Row
from tests.helpers import signed_in
from tests.test_line_by_line import (
    a_long_recording,
    a_proposal,
    checked_of,
    lines_of,
    post,
)
from tests.test_people import a_case as _a_case  # noqa: F401
from tests.test_people import owner as _owner  # noqa: F401

HERE = Path(__file__).resolve().parents[1]


@pytest.fixture
def owner(_owner):  # noqa: F811
    return _owner


@pytest.fixture
def a_case(_a_case):  # noqa: F811
    return _a_case


def named_unheard(client, recording, name="Dana Reyes"):
    """Speaker 1's five lines take a name with nobody hearing them, as "The
    rest are all" gives them: a Speaker named, with no line checked."""
    mine = lines_of(recording, "Speaker 1")
    answer = post(
        client,
        f"/recording/{recording.pk}/speaker/by-line",
        {"from": "Speaker 1", "to": name, "unheard": mine},
    )
    assert answer.status_code == 200, answer.content
    assert checked_of(recording) == set()
    return mine


def said(recording):
    recording.transcript.refresh_from_db()
    return viewer.said_about(recording.transcript)


# A Speaker named before -------------------------------------------------------------


def test_a_named_speakers_noes_become_a_new_speaker_under_the_next_number(
    client, owner, a_case
):
    recording = a_long_recording(owner, a_case)
    signed_in(client, owner)
    mine = named_unheard(client, recording)
    on_yes = a_proposal(recording, mine[0])
    on_no = a_proposal(recording, mine[2])
    url = f"/recording/{recording.pk}/speaker/by-line"
    answer = post(
        client,
        url,
        {
            "from": "Dana Reyes",
            "to": "Dana Reyes",
            "yes": mine[:2],
            "no": [mine[2]],
            "skipped": [mine[3]],
        },
    )
    assert answer.status_code == 200, answer.content
    told = answer.json()
    assert told["apart"] == "Speaker 3" and told["changed"] == 1
    assert told["checked"] == 2
    # The line answered no leaves her and has no name; the rest stay hers.
    assert lines_of(recording, "Speaker 3") == [mine[2]]
    assert lines_of(recording, "Dana Reyes") == [mine[0], mine[1], mine[3], mine[4]]
    # Only the lines answered yes are checked: not the skipped one, not the
    # one that was not reached, and not the one that left.
    assert checked_of(recording) == set(mine[:2])
    # The new label remembers who it is not.
    assert said(recording) == {"cant": [], "not": {"Speaker 3": ["Dana Reyes"]}}
    # Either answer closes the check's proposal for the line.
    on_yes.refresh_from_db()
    on_no.refresh_from_db()
    assert on_yes.state == on_no.state == SpeakerCorrection.ANSWERED
    transcript = recording.transcript
    assert viewer.last_change_line(transcript) == (
        "checking the lines of Dana Reyes, 1 line set apart as Speaker 3"
    )
    words = viewer.last_change_told(transcript)["words"]
    assert "is now Speaker 3's." in words and "Dana Reyes keeps 4 lines here." in words
    assert "Speaker 3 is a new speaker with no name yet" in words
    assert "unheard" not in viewer.last_change_told(transcript)
    # The second row is the check: counts only, and it says the Speaker had
    # a name already.
    rows = list(Row.objects.filter(event="Speaker named line by line").order_by("id"))
    assert len(rows) == 2
    details = rows[1].details
    assert details["named_before"] is True and details["joined"] is False
    assert details["lines_given"] == 2 and details["lines_left"] == 1
    assert details["lines_skipped"] == 1 and details["proposals_closed"] == 2
    assert "Dana" not in json.dumps(details) and "Speaker" not in json.dumps(details)
    # One Undo: the line goes back, the marks go, the label forgets, and the
    # proposals wait again.
    undone = client.post(f"/recording/{recording.pk}/speakers/undo")
    assert undone.status_code == 200 and undone.json()["back_to"] == "Dana Reyes"
    assert lines_of(recording, "Dana Reyes") == mine
    assert lines_of(recording, "Speaker 3") == []
    assert checked_of(recording) == set()
    assert said(recording) == {"cant": [], "not": {}}
    on_yes.refresh_from_db()
    assert on_yes.state == SpeakerCorrection.PENDING


def test_every_answer_yes_checks_the_lines_and_moves_none(client, owner, a_case):
    recording = a_long_recording(owner, a_case)
    signed_in(client, owner)
    mine = named_unheard(client, recording)
    url = f"/recording/{recording.pk}/speaker/by-line"
    answer = post(
        client, url, {"from": "Dana Reyes", "to": "Dana Reyes", "yes": mine[:3]}
    )
    assert answer.status_code == 200, answer.content
    assert answer.json()["changed"] == 0 and answer.json()["apart"] == ""
    assert lines_of(recording, "Dana Reyes") == mine
    assert checked_of(recording) == set(mine[:3])
    transcript = recording.transcript
    transcript.refresh_from_db()
    assert viewer.last_change_line(transcript) == "checking the lines of Dana Reyes"
    assert viewer.last_change_told(transcript)["words"] == (
        "3 lines of Dana Reyes are checked by a person now."
    )
    # "Hear them again" over lines already checked changes nothing.
    again = post(
        client, url, {"from": "Dana Reyes", "to": "Dana Reyes", "yes": mine[:3]}
    )
    assert again.status_code == 200 and checked_of(recording) == set(mine[:3])
    # Undo of that takes nothing back but its own (empty) change, and the
    # next Undo takes the marks. Nobody is renamed by either.
    undone = client.post(f"/recording/{recording.pk}/speakers/undo")
    assert undone.status_code == 200 and undone.json()["restored"] == 0
    assert checked_of(recording) == set(mine[:3])
    undone = client.post(f"/recording/{recording.pk}/speakers/undo")
    assert undone.status_code == 200 and undone.json()["restored"] == 0
    assert checked_of(recording) == set()
    assert lines_of(recording, "Dana Reyes") == mine
    assert Row.objects.filter(event="Speaker change undone").count() == 2


def test_what_the_door_refuses_of_a_named_speaker(client, owner, a_case):
    recording = a_long_recording(owner, a_case)
    signed_in(client, owner)
    mine = named_unheard(client, recording)
    other = lines_of(recording, "Speaker 2")
    url = f"/recording/{recording.pk}/speaker/by-line"
    before = Row.objects.filter(event="Speaker named line by line").count()

    def check(**body):
        return post(client, url, {"from": "Dana Reyes", "to": "Dana Reyes", **body})

    # No yes and no no: nothing to save.
    assert check(skipped=mine[:1]).status_code == 400
    assert check(unheard=mine).status_code == 400
    # A line that is not hers, and a line answered twice.
    assert check(yes=other).status_code == 409
    assert check(yes=mine[:2], no=mine[1:3]).status_code == 409
    # A label is never checked against itself: it has no name to check.
    assert (
        post(
            client, url, {"from": "Speaker 2", "to": "Speaker 2", "yes": other}
        ).status_code
        == 400
    )
    assert lines_of(recording, "Dana Reyes") == mine
    assert checked_of(recording) == set()
    assert Row.objects.filter(event="Speaker named line by line").count() == before


# A Speaker left over ----------------------------------------------------------------


def test_a_label_left_over_remembers_who_it_is_not(client, owner, a_case):
    recording = a_long_recording(owner, a_case)
    signed_in(client, owner)
    mine = lines_of(recording, "Speaker 1")
    url = f"/recording/{recording.pk}/speaker/by-line"
    answer = post(
        client,
        url,
        {
            "from": "Speaker 1",
            "to": "Dana Reyes",
            "yes": mine[:2],
            "no": [mine[2]],
            "skipped": [mine[3]],
        },
    )
    assert answer.status_code == 200
    assert said(recording) == {"cant": [], "not": {"Speaker 1": ["Dana Reyes"]}}
    # The page reads it with the Speakers.
    feed = client.get(f"/recording/{recording.pk}/speakers/cards").json()
    assert feed["said"]["not"] == {"Speaker 1": ["Dana Reyes"]}
    assert {one["name"] for one in feed["cards"]} == {
        "Speaker 1",
        "Speaker 2",
        "Dana Reyes",
    }
    assert feed["undo"].startswith("giving 2 lines of Speaker 1 to Dana Reyes")
    # A second person the lines are not is remembered beside the first.
    left = lines_of(recording, "Speaker 1")
    answer = post(
        client,
        url,
        {"from": "Speaker 1", "to": "Lee Ortiz", "yes": left[:1], "no": left[1:2]},
    )
    assert answer.status_code == 200
    assert said(recording)["not"] == {"Speaker 1": ["Dana Reyes", "Lee Ortiz"]}
    # Undo forgets only what that change remembered.
    assert client.post(f"/recording/{recording.pk}/speakers/undo").status_code == 200
    assert said(recording)["not"] == {"Speaker 1": ["Dana Reyes"]}
    # Once the label has no line left, nothing said about it is read.
    left = lines_of(recording, "Speaker 1")
    answer = post(client, url, {"from": "Speaker 1", "to": "Lee Ortiz", "yes": left})
    assert answer.status_code == 200
    assert said(recording) == {"cant": [], "not": {}}


def test_a_skip_alone_says_nothing_about_who_the_label_is_not(client, owner, a_case):
    recording = a_long_recording(owner, a_case)
    signed_in(client, owner)
    mine = lines_of(recording, "Speaker 1")
    answer = post(
        client,
        f"/recording/{recording.pk}/speaker/by-line",
        {"from": "Speaker 1", "to": "Dana Reyes", "yes": mine[:2], "skipped": mine[2:]},
    )
    assert answer.status_code == 200
    assert said(recording) == {"cant": [], "not": {}}


def test_a_number_used_afresh_carries_nothing_said_about_the_old_label(
    client, owner, a_case
):
    recording = a_long_recording(owner, a_case)
    transcript = recording.transcript
    # Something said about a Speaker 3 that no longer holds a line.
    stale = {"cant": ["Speaker 3"], "not": {"Speaker 3": ["Dana Reyes"]}}
    transcript.speakers_said = stale
    transcript.save(update_fields=["speakers_said"])
    assert said(recording) == {"cant": [], "not": {}}
    mine = lines_of(recording, "Speaker 1")
    done = viewer.move_lines(transcript, mine[:2], "", by=owner, fresh=True)
    assert done["to"] == "Speaker 3"
    # The new Speaker 3 is not the old one.
    assert said(recording) == {"cant": [], "not": {}}
    transcript.refresh_from_db()
    assert transcript.speakers_said == {"cant": [], "not": {}}
    signed_in(client, owner)
    assert client.post(f"/recording/{recording.pk}/speakers/undo").status_code == 200
    transcript.refresh_from_db()
    assert transcript.speakers_said == stale


# I can't tell who this is -----------------------------------------------------------


def test_cant_tell_keeps_the_label_and_undo_takes_it_back(client, owner, a_case):
    recording = a_long_recording(owner, a_case)
    signed_in(client, owner)
    url = f"/recording/{recording.pk}/speaker/cant-tell"
    before = lines_of(recording, "Speaker 2")
    answer = post(client, url, {"speaker": "Speaker 2"})
    assert answer.status_code == 200, answer.content
    assert answer.json()["lines"] == 1
    assert answer.json()["undo"] == "saying you can't tell who Speaker 2 is"
    # Nothing moved, nothing is checked, and the label is counted apart.
    assert lines_of(recording, "Speaker 2") == before
    assert checked_of(recording) == set()
    assert said(recording) == {"cant": ["Speaker 2"], "not": {}}
    transcript = recording.transcript
    assert viewer.last_change_told(transcript)["words"] == (
        "Speaker 2 keeps its label: you said you can't tell who it is."
    )
    # The row holds the count of its lines and never the label.
    row = Row.objects.get(event="Speaker left without a name")
    assert row.details["lines"] == 1
    assert "Speaker" not in json.dumps(row.details)
    # Said twice, it is said once: no second row, no second Undo.
    assert post(client, url, {"speaker": "Speaker 2"}).status_code == 200
    assert Row.objects.filter(event="Speaker left without a name").count() == 1
    transcript.refresh_from_db()
    assert len(transcript.speaker_changes) == 1
    # Undo takes the answer back and touches nothing else.
    undone = client.post(f"/recording/{recording.pk}/speakers/undo")
    assert undone.status_code == 200 and undone.json()["restored"] == 0
    # Undo says whose change it was, so the page can go back to that Speaker.
    assert undone.json()["back_to"] == "Speaker 2"
    assert said(recording) == {"cant": [], "not": {}}
    assert lines_of(recording, "Speaker 2") == before


def test_a_name_given_later_takes_the_speaker_out_of_that_count(client, owner, a_case):
    recording = a_long_recording(owner, a_case)
    signed_in(client, owner)
    mine = lines_of(recording, "Speaker 1")
    assert (
        post(
            client,
            f"/recording/{recording.pk}/speaker/cant-tell",
            {"speaker": "Speaker 1"},
        ).status_code
        == 200
    )
    assert said(recording)["cant"] == ["Speaker 1"]
    # Part of it is named: what is left is back on the list of things to do.
    answer = post(
        client,
        f"/recording/{recording.pk}/speaker/by-line",
        {"from": "Speaker 1", "to": "Dana Reyes", "yes": mine[:2], "no": mine[2:3]},
    )
    assert answer.status_code == 200
    assert said(recording) == {"cant": [], "not": {"Speaker 1": ["Dana Reyes"]}}
    # Undo of the naming puts "can't tell who" back as it stood.
    assert client.post(f"/recording/{recording.pk}/speakers/undo").status_code == 200
    assert said(recording) == {"cant": ["Speaker 1"], "not": {}}


def test_what_cant_tell_refuses(client, owner, a_case):
    recording = a_long_recording(owner, a_case)
    signed_in(client, owner)
    named_unheard(client, recording)
    url = f"/recording/{recording.pk}/speaker/cant-tell"
    # A Speaker with a name, no Speaker at all, and a label with no line here.
    assert post(client, url, {"speaker": "Dana Reyes"}).status_code == 400
    assert post(client, url, {}).status_code == 400
    assert post(client, url, {"speaker": "Speaker 9"}).status_code == 409
    assert client.post(url, data="not json", content_type="text/plain").status_code == (
        400
    )
    assert client.get(url).status_code == 405
    assert not Row.objects.filter(event="Speaker left without a name").exists()
    assert said(recording) == {"cant": [], "not": {}}
    # Somebody with no standing on the recording.
    from core.models import User

    signed_in(client, User.objects.create(username="nobody", display_name="nobody"))
    assert post(client, url, {"speaker": "Speaker 2"}).status_code == 404
    assert client.get(f"/recording/{recording.pk}/speakers/cards").status_code == 404


# What the page reads ----------------------------------------------------------------


def test_the_lines_feed_says_which_lines_a_person_has_checked(client, owner, a_case):
    recording = a_long_recording(owner, a_case)
    signed_in(client, owner)
    mine = lines_of(recording, "Speaker 1")
    post(
        client,
        f"/recording/{recording.pk}/speaker/by-line",
        {"from": "Speaker 1", "to": "Dana Reyes", "yes": mine[:2], "no": mine[2:]},
    )
    feed = client.get(f"/recording/{recording.pk}/segments?words=0").json()
    marks = {one["id"]: one["checked"] for one in feed["segments"]}
    assert {pk for pk, mark in marks.items() if mark} == set(mine[:2])
    assert len(marks) == 6


def test_the_page_is_three_columns_and_the_script_keeps_the_flow(client, owner, a_case):
    recording = a_long_recording(owner, a_case)
    signed_in(client, owner)
    page = client.get(f"/recording/{recording.pk}/speakers").content.decode()
    assert 'class="sg-desk three"' in page and 'id="sg-cast"' in page
    assert 'id="sg-tally"' in page and "Next speaker" in page
    assert page.index('id="sg-cast"') < page.index('id="sg-focus"')
    assert page.index('id="sg-focus"') < page.index('id="sg-context"')
    # The floating list is not this page's any more: the answers are on it.
    assert "picker.js" not in page and 'id="sg-chips"' not in page
    template = (HERE / "templates" / "speakers-guided.html").read_text(encoding="utf-8")
    # The picture sits above the transcript on a recording that has one.
    assert 'id="sg-picture"' in template and "Hide the picture" in template
    assert template.index('id="sg-picture"') < template.index('id="sg-context"')
    assert "{% if media_url and is_video %}" in template
    script = (HERE / "static" / "speakers-guided.js").read_text(encoding="utf-8")
    for piece in (
        # What the page reads, and the two doors it presses.
        "/speakers/cards",
        "/segments?words=0",
        "/assistant",
        "/picker",
        '"/speaker/by-line"',
        '"/speaker/cant-tell"',
        "/speakers/undo",
        # Where am I, and the count.
        '"Step 1 of 2 · Say who"',
        '"Step 2 of 2 · Yes or no to each line"',
        "lines checked by a person · ",
        " speakers named",
        " nobody could place",
        # The speakers at the left.
        "Speakers on this recording",
        " · no name yet",
        " · can’t tell who",
        " lines checked",
        "Finish or cancel the speaker in hand first.",
        "Speakers are the app's best guess. It can put two people under one "
        "speaker, or split one person in two. A line counts as checked when a "
        "person has heard it and said whose it is.",
        # Step 1.
        '"Who is " + escape(card.name) + "?"',
        "The app sorted these lines by voice, and it can be wrong.",
        "already on this recording: the lines you say yes to join theirs",
        "you said these lines are not theirs",
        "Other people in this case",
        "Someone new: type a name",
        "Skip this speaker",
        "I can’t tell who this is",
        "Choose a name here if you find out.",
        "Change who this is",
        # Step 2: the same three answers as the recording's page.
        '"<div class=\'sg-q\'>Is this " + to + "?</div>"',
        "Hear again <kbd>Space</kbd>",
        "<kbd>Y</kbd><span class='nm'>Yes, ",
        "<kbd>N</kbd><span class='nm'>No, someone else</span>",
        "<kbd>S</kbd><span class='nm'>Not sure, skip</span>",
        "Back one line",
        "The rest are all ",
        "Stop here",
        "Hear the skipped ",
        '"Give " + plural(c.given, "line") + " to " + to',
        "Save these answers",
        "The app is unsure about this line.</b> Listen closely.",
        # The end.
        "That is all for now",
        "Left to look at",
        "Every speaker is named and every line is checked",
        "Every speaker is named or set aside",
        "A line nobody could place keeps the app's label",
    ):
        assert piece in script, piece
    # Nothing here names every line of a Speaker by one answer any more, and
    # nothing says whom the check would give a line to.
    for gone in ("/voice-match/", '/book-check/"', "not this voice", "/stage/"):
        assert gone not in script, gone
    css = (HERE / "static" / "app.css").read_text(encoding="utf-8")
    for rule in (
        ".sg-desk.three {",
        ".sg-cast .row.on {",
        ".sg-tally .meter {",
        ".sg-focus .hear-answers button.skip {",
        ".sg-picture .screen video {",
        ".sg-ctx-line.wide.now {",
        "@media (max-width: 1100px) {",
    ):
        assert rule in css, rule


def test_a_page_in_its_own_window_has_the_whole_width(client, owner, a_case):
    """Mended in v1.286.0: a window hides the menu at the left, and the
    page's frame kept the menu's column, so every page opened in a window
    of its own (the Speakers page among them) sat squeezed in it."""
    recording = a_long_recording(owner, a_case)
    signed_in(client, owner)
    page = client.get(f"/recording/{recording.pk}/window/speakers").content.decode()
    assert 'class="viewer speakers-guided window"' in page
    assert 'class="sg-desk three"' in page and 'class="frame"' in page
    css = (HERE / "static" / "app.css").read_text(encoding="utf-8")
    hidden = css.index("body.window .nav, body.window .rail,")
    whole = css.index("body.window .frame { grid-template-columns: minmax(0, 1fr); }")
    # After the frame's own two-column rules, so it wins at every width.
    assert whole > hidden > css.index("  .frame { grid-template-columns: 148px")
    assert whole > css.index("body.incident-page .frame {")

"""v1.73.0: the comparison, part 3 (Phase 8, chapter 4).

The rules checked here: Compare with the report reads the report in windows
of pages against the incident record and the chronology, and against a
recording's transcript; every finding kept cites a real paragraph and a real
moment for its mark, and one with a side missing is dropped; what the report
leaves out is asked once against the whole report; the findings land as JSON
for the layer with the four marks and their counts; a person dismisses,
notes and makes one an event that rests on the paragraph with source report;
the comparison goes stale when the chronology changes; Comparison to Word;
the settings; the audit rows, never a word.
"""

from __future__ import annotations

import io
import json

import pytest
from core import (
    chronology,
    comparison,
    documents,
    incidents,
    prompts,
    settings_store,
    tasks,
)
from core.audit import Row
from core.cases import Case
from core.comparison import Comparison
from core.models import User
from core.recordings import Batch, MediaState, Recording
from tests.helpers import signed_in, stamp
from tests.test_documents import REPORT, make_pdf
from tests.test_prepare import engine_answering

PASSWORD = "a-long-enough-password"


@pytest.fixture(autouse=True)
def switched_on(db, monkeypatch):
    settings_store.set_to("folder_management", True)
    settings_store.set_to("incidents", True)
    settings_store.set_to("assistant_available", True)
    settings_store.set_to("chat_available", True)
    monkeypatch.setattr(
        tasks.read_document, "defer", lambda **f: documents.read(f["document_id"])
    )
    monkeypatch.setattr(tasks.compare_report, "defer", lambda **f: None)


@pytest.fixture
def person(db):
    return User.objects.create_local_admin("asker", PASSWORD)


@pytest.fixture
def a_case(person):
    return Case.objects.create(owner=person, name="Traffic stop")


LINES = (
    (0.0, "Officer Hale", "Step out of the vehicle for me."),
    (30.0, "Officer Hale", "I got, I got gun, I got gun."),
    (60.0, "Driver", "That bag is not mine."),
)


def video(person, case, title, *, stamp=None, lines=()):
    from core.jobs import Segment, Transcript

    recording = Recording.objects.create(
        batch=Batch.objects.create(user=person),
        user=person,
        case=case,
        title=title,
        original_filename=f"{title}.mp4",
        media_state=MediaState.READY,
        duration_seconds=600.0,
        playback_ready=True,
        stamp=stamp,
        probe={},
    )
    recording.folder.mkdir(parents=True, exist_ok=True)
    (recording.folder / "playback.mp4").write_bytes(b"not really media")
    if lines:
        transcript = Transcript.objects.create(recording=recording, language="en")
        for start, speaker, text in lines:
            Segment.objects.create(
                transcript=transcript,
                start=start,
                end=start + 4,
                text=text,
                speaker=speaker,
                speaker_label=speaker.upper().replace(" ", "_"),
            )
    return recording


def a_report(person, case, home, title="Incident report"):
    report = documents.add(
        case,
        about=home,
        data=make_pdf(REPORT),
        filename="report.pdf",
        title=title,
        by=person,
    )
    report.refresh_from_db()
    return report


@pytest.fixture
def stop(person, a_case):
    first = video(
        person, a_case, "first", stamp=stamp("21:56:19", "BWC2-1"), lines=LINES
    )
    second = video(person, a_case, "second", stamp=stamp("22:01:00", "BWC2-2"))
    incident = incidents.make(a_case, "Stop", [first, second], by=person)
    cams = {one.camera_id(): one for one in incident.cameras.all()}
    chronology.add(
        incident,
        {"at": "30", "text": "Gun found", "camera": str(cams["BWC2-1"].pk)},
        by=person,
    )
    report = a_report(person, a_case, {"incident": incident})
    return incident, report, first


def findings_json(*items):
    return json.dumps({"findings": list(items)})


# The run ------------------------------------------------------------------------------
def test_an_agrees_on_an_officers_words_alone_is_officer_says_so(
    stop, person, monkeypatch
):
    """v1.90.1: on the office's copy the comparison marked "agrees" on who was
    driving from an officer's "I'm assuming he's the driver". The model now
    says what each finding rests on, and an agrees resting on an officer's
    words alone, or on nothing, is kept as not on camera with the why saying
    so; the picture and a civilian's words still agree; a differs is left as
    the model marked it. From v1.253.0 that one mark is two: Officer says so
    for the officer's words alone, Not found for nothing."""
    incident, report, first = stop
    made = comparison.ask_for(report, incident, by=person)
    settings_store.set_to("documents_compare_left_out_most", 7)
    asked = engine_answering(
        monkeypatch,
        [
            findings_json(
                {
                    "page": 1,
                    "paragraph": 2,
                    "claim": "Aldridge was the driver",
                    "at": "21:56:17",
                    "mark": "agrees",
                    "basis": "officer",
                    "why": "Officer Hale says I'm assuming he's the driver.",
                },
                {
                    "page": 1,
                    "paragraph": 2,
                    "claim": "The driver was asked out of the car",
                    "at": "21:56:17",
                    "mark": "agrees",
                    "basis": "picture",
                    "why": "The camera shows the driver stepping out.",
                },
                {
                    "page": 1,
                    "paragraph": 3,
                    "claim": "The driver said the bag was not his",
                    "at": "21:57:17",
                    "mark": "differs",
                    "basis": "officer",
                    "why": "An officer says the driver admitted the bag.",
                },
                {
                    "page": 1,
                    "paragraph": 3,
                    "claim": "The bag was in the car",
                    "at": "21:57:17",
                    "mark": "agrees",
                    "basis": "none",
                    "why": "Nothing shows the bag.",
                },
            ),
            findings_json(),
        ],
    )
    comparison.compare(made.pk)
    made.refresh_from_db()
    assert made.state == "done"
    rows = {one["claim"]: one for one in made.findings}
    driver = rows["Aldridge was the driver"]
    assert driver["mark"] == "officer_says_so" and driver["basis"] == "officer"
    assert driver["why"].startswith("An officer's words alone: Officer Hale says")
    assert driver["at"] == 0.0
    assert rows["The driver was asked out of the car"]["mark"] == "agrees"
    assert rows["The driver said the bag was not his"]["mark"] == "differs"
    bag = rows["The bag was in the car"]
    assert bag["mark"] == "not_found"
    assert bag["why"].startswith("Nothing on the record: ")
    assert made.counts() == {
        "agrees": 1,
        "differs": 1,
        "officer_says_so": 1,
        "not_found": 1,
        "not_in_report": 0,
    }
    assert "1 officer says so, 1 not found" in comparison.counts_words(made.counts())
    # The cap's default rose with the walk: one window's findings had been cut
    # at 3,000 on a five-page report.
    assert settings_store.definition("documents_compare_answer_tokens").default == 6000
    assert "basis" in prompts.COMPARISON_FORMAT
    # The omissions cap is the Admin's (v1.91.0), 15 as shipped.
    assert "7 at most" in asked[1]["messages"][-1]["content"]


def test_a_differs_on_nothing_shown_or_on_colour_alone_is_not_a_difference(
    stop, person, monkeypatch
):
    """v1.103.0: on the office's copy the comparison marked "differs" where
    the record simply showed nothing (footage starting after a reported
    time), and on the colour and make of a car from the picture. Each
    finding now says what the record does (otherwise or nothing) and what
    it turns on; the app keeps a differs on nothing as not on camera, drops
    a finding that turns on colour, size, make, count or wording alone and
    counts it, and keeps one difference per paragraph and moment. From
    v1.253.0 a differs on nothing is Not found, and one that turns on a small
    thing alone is not dropped: it agrees, and the row says what it is apart
    on."""
    incident, report, first = stop
    made = comparison.ask_for(report, incident, by=person)
    base = {"page": 1, "paragraph": 2, "at": "21:56:17", "basis": "picture"}
    engine_answering(
        monkeypatch,
        [
            findings_json(
                dict(
                    base,
                    claim="Officers arrived at 21:50",
                    mark="differs",
                    shown="nothing",
                    kind="time",
                    why="The footage starts at 21:56.",
                ),
                dict(
                    base,
                    claim="A gold SUV",
                    mark="differs",
                    shown="otherwise",
                    kind="colour",
                    why="The camera shows a silver SUV.",
                ),
                dict(
                    base,
                    claim="Officers said stop",
                    mark="agrees",
                    shown="otherwise",
                    kind="wording",
                    why="They said halt.",
                ),
                dict(
                    base,
                    claim="Taken into custody without force",
                    mark="differs",
                    shown="otherwise",
                    kind="force",
                    why="The camera shows the person forced to the ground.",
                ),
                dict(
                    base,
                    claim="Resisted by pulling away",
                    mark="differs",
                    shown="otherwise",
                    kind="act",
                    why="The camera shows the person forced to the ground.",
                ),
                dict(
                    base,
                    paragraph=3,
                    at="21:57:17",
                    claim="The driver said the bag was not his",
                    mark="differs",
                    shown="otherwise",
                    kind="words",
                    why="He said it was his.",
                ),
            ),
            findings_json(),
        ],
    )
    comparison.compare(made.pk)
    made.refresh_from_db()
    assert made.state == "done"
    rows = {one["claim"]: one for one in made.findings}
    arrived = rows["Officers arrived at 21:50"]
    assert arrived["mark"] == "not_found" and arrived["kind"] == "time"
    assert arrived["why"].startswith("Nothing on the record shows otherwise: ")
    assert rows["Taken into custody without force"]["mark"] == "differs"
    assert rows["The driver said the bag was not his"]["mark"] == "differs"
    assert "Resisted by pulling away" not in rows
    suv = rows["A gold SUV"]
    assert suv["mark"] == "agrees" and suv["apart"] == "colour"
    told = comparison.as_json(made, report, incident)
    drawn = next(one for one in told["findings"] if one["claim"] == "A gold SUV")
    assert drawn["apart_said"] == {"label": "Apart only on the colour", "words": ""}
    # v1.103.1: differences alone are narrowed; an agreement is a finding
    # whatever it turns on.
    assert rows["Officers said stop"]["mark"] == "agrees"
    assert made.dropped == {"same moment told twice": 1}
    said = told["words"]
    assert "1 finding dropped: same moment told twice 1" in said
    assert made.counts() == {
        "agrees": 2,
        "differs": 2,
        "officer_says_so": 0,
        "not_found": 1,
        "not_in_report": 0,
    }
    assert '"shown": "otherwise" or "nothing"' in prompts.COMPARISON_FORMAT
    assert '"kind": "who"' in prompts.COMPARISON_FORMAT
    assert "Absence is never a difference" in prompts.COMPARISON


def test_the_omissions_pass_keeps_what_it_names_and_says_when_it_cannot_be_read(
    stop, person, monkeypatch, caplog
):
    """v1.103.1: on the office's copy a run lost all sixteen omissions: the
    pass shared the findings' format, was asked for fields an omission does
    not have, and its answer could not be read. It answers in its own short
    format; an item with no mark is an omission, never narrowed by what it
    turns on; and an answer that cannot be read is logged with its size and
    first characters."""
    incident, report, first = stop
    made = comparison.ask_for(report, incident, by=person)
    engine_answering(
        monkeypatch,
        [
            findings_json(),
            findings_json(
                {"claim": "Gun found", "at": "21:56:47", "why": "Never mentioned."},
                {
                    "claim": "He said it was not his",
                    "at": "21:57:17",
                    "mark": "not_in_report",
                    "kind": "wording",
                    "why": "Never mentioned.",
                },
            ),
        ],
    )
    comparison.compare(made.pk)
    made.refresh_from_db()
    assert made.state == "done" and made.dropped == {}
    assert [(one["mark"], one["claim"]) for one in made.findings] == [
        ("not_in_report", "Gun found"),
        ("not_in_report", "He said it was not his"),
    ]
    again = comparison.ask_for(report, incident, by=person)
    engine_answering(monkeypatch, [findings_json(), '{"findings": [{"claim": oops'])
    with caplog.at_level("WARNING", logger="transcribe.comparison"):
        comparison.compare(again.pk)
    again.refresh_from_db()
    assert again.state == "done" and again.unreadable == 1
    assert "the left-out answer was unreadable (28 chars, starts" in caplog.text


def checks_json(*items):
    return json.dumps({"checks": list(items)})


def test_the_check_reads_each_row_beside_the_records_lines_and_acts_where_two_agree(
    stop, person, monkeypatch
):
    """v1.104.0: the writer of a finding does not police it. On the office's
    copy it marked an officer's assumption as a person's words, differences
    where the record only lacked the thing, and a car's colour. Each Agrees
    and Differs row is read again, twice, beside the record's lines at the
    moments it cites; where both readings say the same the app acts. From
    the picture a colour or a count is an impression; said by a person a
    number is a fact. A reading that fails changes nothing. From v1.253.0
    a difference both readings find to rest on a small thing alone agrees,
    apart on that thing, where it was dropped before."""
    incident, report, first = stop
    made = comparison.ask_for(report, incident, by=person)
    base = {"page": 1, "paragraph": 3, "basis": "person", "shown": "otherwise"}
    first_reading = [
        {"n": 1, "record": "shows", "source": "officer", "but_for": "none"},
        {"n": 2, "record": "otherwise", "source": "picture", "but_for": "colour"},
        {"n": 3, "record": "otherwise", "source": "officer", "but_for": "count"},
        {"n": 4, "record": "lacks", "source": "picture", "but_for": "none"},
        {"n": 5, "record": "otherwise", "source": "officer", "but_for": "none"},
    ]
    second_reading = [dict(one) for one in first_reading]
    second_reading[4]["but_for"] = "wording"
    asked = engine_answering(
        monkeypatch,
        [
            findings_json(
                dict(
                    base,
                    paragraph=2,
                    claim="Aldridge was the driver",
                    at="21:56:17",
                    mark="agrees",
                    kind="who",
                    why="The record identifies him as the driver at 21:57:17.",
                ),
                dict(
                    base,
                    paragraph=2,
                    claim="A gold SUV",
                    at="21:56:47",
                    mark="differs",
                    basis="picture",
                    kind="thing",
                    why="The camera shows a silver SUV.",
                ),
                dict(
                    base,
                    claim="Three orders were given",
                    at="21:56:17",
                    mark="differs",
                    basis="officer",
                    kind="act",
                    why="One order is heard.",
                ),
                dict(
                    base,
                    claim="The bag held a pistol",
                    at="21:57:17",
                    mark="differs",
                    kind="thing",
                    why="The record shows no pistol.",
                ),
                dict(
                    base,
                    claim="Unknown liquid",
                    at="21:56:47",
                    mark="differs",
                    kind="words",
                    why="An officer says it was water.",
                ),
            ),
            findings_json(),
            checks_json(*first_reading),
            "```json\n" + checks_json(*second_reading) + "\n```",
        ],
    )
    comparison.compare(made.pk)
    made.refresh_from_db()
    assert made.state == "done" and made.unreadable == 0
    rows = {one["claim"]: one for one in made.findings}
    driver = rows["Aldridge was the driver"]
    assert driver["mark"] == "officer_says_so" and driver["basis"] == "officer"
    assert driver["why"].startswith("An officer's words alone: The record identifies")
    suv = rows["A gold SUV"]
    assert suv["mark"] == "agrees" and suv["apart"] == "colour"
    assert made.dropped == {}
    assert rows["Three orders were given"]["mark"] == "differs"
    pistol = rows["The bag held a pistol"]
    assert pistol["mark"] == "not_found"
    assert pistol["why"].startswith("Nothing on the record shows otherwise: ")
    assert rows["Unknown liquid"]["mark"] == "differs"
    assert made.second_look == {
        "rows": 5,
        "moved": 2,
        "dropped": 0,
        "small": 1,
        "apart": 1,
        "unread": 0,
        "calls": 2,
    }
    said = comparison.as_json(made, report, incident)["words"]
    assert (
        "5 findings checked against the record's lines, 2 moved to officer says "
        "so or not found, 1 taken as agreeing but for a small difference; 1 left "
        "as written where the two checks differed"
    ) in said
    # The check is given each row with the record's lines at its moments (its
    # own, and a time its why names), the same words both times, and nothing
    # of the report or the rest of the record.
    assert len(asked) == 4
    system, user = (str(m["content"]) for m in asked[2]["messages"][:2])
    assert prompts.COMPARISON_CHECK in system
    assert prompts.COMPARISON_CHECK_FORMAT in system
    assert "Finding 1\nThe report's claim: Aldridge was the driver" in user
    one = user.split("Finding 2")[0]
    assert "Step out of the vehicle for me." in one and "That bag is not mine." in one
    assert "I got gun" not in one and "[Report, page" not in user
    assert asked[3]["messages"] == asked[2]["messages"]
    row = Row.objects.filter(event="AI assistant call").order_by("-at").first()
    assert row.details["calls"] == 4
    assert row.details["checked"] == 5 and row.details["moved"] == 2
    # A check that cannot be read changes nothing, and the page says so.
    again = comparison.ask_for(report, incident, by=person)
    engine_answering(
        monkeypatch,
        [
            findings_json(
                dict(
                    base,
                    claim="The bag held a pistol",
                    at="21:57:17",
                    mark="differs",
                    kind="thing",
                    why="The record shows no pistol.",
                )
            ),
            findings_json(),
            "not json",
            "not json either",
        ],
    )
    comparison.compare(again.pk)
    again.refresh_from_db()
    assert again.state == "done" and again.unreadable == 0
    assert [one["mark"] for one in again.findings] == ["differs"]
    assert again.second_look["unread"] == 1 and again.second_look["moved"] == 0
    said = comparison.as_json(again, report, incident)["words"]
    assert "the findings could not be checked against the record's lines" in said
    # A comparison written before the check says nothing of it.
    again.second_look = {}
    assert comparison.second_look_words(again) == ""


def test_the_comparison_reads_windows_keeps_cited_findings_and_drops_the_rest(
    stop, person, monkeypatch
):
    incident, report, first = stop
    made = comparison.ask_for(report, incident, by=person)
    assert made is not None and made.state == "queued"
    # A second ask while it runs returns the same one.
    assert comparison.ask_for(report, incident, by=person).pk == made.pk
    asked = engine_answering(
        monkeypatch,
        [
            # The one window of pages: kept, kept, and four dropped (a made-up
            # paragraph, a time outside the incident, no mark, no time on agrees).
            findings_json(
                {
                    "page": 1,
                    "paragraph": 2,
                    "claim": "The driver was asked out of the car",
                    "at": "21:56:17",
                    "mark": "agrees",
                    "why": "Officer Hale says step out at the start.",
                },
                {
                    "page": 1,
                    "paragraph": 3,
                    "claim": "The driver said the bag was not his",
                    "at": "21:57:17",
                    "mark": "differs",
                    "why": "The camera hears the driver say the bag is not mine.",
                },
                {
                    "page": 2,
                    "paragraph": 2,
                    "claim": "Officer Reyes stood by the passenger door",
                    "at": "",
                    "mark": "not on camera",
                    "why": "No camera shows the passenger door.",
                },
                {
                    "page": 9,
                    "paragraph": 1,
                    "claim": "x",
                    "at": "21:56:17",
                    "mark": "agrees",
                },
                {
                    "page": 1,
                    "paragraph": 1,
                    "claim": "y",
                    "at": "03:00:00",
                    "mark": "agrees",
                },
                {"page": 1, "paragraph": 1, "claim": "z", "at": "21:56:17"},
                {"page": 1, "paragraph": 1, "claim": "w", "at": "", "mark": "agrees"},
                {
                    "page": 1,
                    "paragraph": 3,
                    "claim": "The driver said the bag was not his",
                    "at": "21:57:17",
                    "mark": "differs",
                },
            ),
            # What the report leaves out: the gun, and a stray agrees dropped.
            findings_json(
                {
                    "page": "",
                    "paragraph": "",
                    "claim": "Gun found",
                    "at": "21:56:47",
                    "mark": "not_in_report",
                    "why": "No paragraph mentions a gun.",
                },
                {
                    "page": 1,
                    "paragraph": 2,
                    "claim": "stray",
                    "at": "21:56:17",
                    "mark": "agrees",
                },
            ),
        ],
    )
    comparison.compare(made.pk)
    made.refresh_from_db()
    assert made.state == "done" and made.windows == 1 and made.cut_short == 0
    marks = [(one["mark"], one["page"], one["n"], one["at"]) for one in made.findings]
    # The report's findings in page order, then what the report leaves out.
    assert marks == [
        ("agrees", 1, 2, 0.0),
        ("differs", 1, 3, 60.0),
        ("not_found", 2, 2, None),
        ("not_in_report", 0, 0, 30.0),
    ]
    assert made.findings[0]["paragraph"].startswith("On 7 June")
    assert made.counts() == {
        "agrees": 1,
        "differs": 1,
        "officer_says_so": 0,
        "not_found": 1,
        "not_in_report": 1,
    }
    assert made.cameras_used == ["BWC2-1"] and made.events_signature
    # The window's text: the record, the chronology and the pages, then the
    # left-out check against the whole report.
    user = asked[0]["messages"][-1]["content"]
    assert "The report, pages 1 to 2" in user
    assert "[Report, page 1, paragraph 3] A small bag was found" in user
    assert "Event 1, 21:56:47, Gun found" in user and "I got gun" in user
    assert "Do not report what the report leaves out here." in user
    # v1.102.0: the ask keeps to what could matter, and the template says
    # what does not.
    assert "no difference on a colour, a make, a size, a distance" in user
    # v1.103.1: the narrowing is of differences alone; a claim the record
    # does not show is still asked for, every one.
    assert "every claim the record does not show is not_on_camera" in user
    everything = " ".join(str(m["content"]) for m in asked[0]["messages"])
    assert "a colour or a shade, a make or a model" in everything
    assert "still not on camera and still a finding" in everything
    assert "In doubt, leave it out" not in everything
    # The omissions pass answers in a format of its own (v1.103.1): no
    # paragraph, basis, shown or kind to fill in for a thing the report
    # never says.
    left = " ".join(str(m["content"]) for m in asked[1]["messages"])
    assert prompts.COMPARISON_LEFT_OUT_FORMAT in left
    assert '"shown"' not in left and '"basis"' not in left
    assert "15 at most" in asked[1]["messages"][-1]["content"]
    assert "Radio talk" in asked[1]["messages"][-1]["content"]
    assert (
        "Which events of the chronology does the report not mention"
        in (asked[1]["messages"][-1]["content"])
    )
    assert "Answer with JSON only" in asked[0]["messages"][0]["content"]
    # One assistant row for the run, counting its calls (the window, the
    # omissions, and since v1.104.0 the two readings of the check); one row
    # for the run's counts; never the words.
    call = Row.objects.get(event="AI assistant call")
    assert call.details["calls"] == 4 and call.details["feature"] == "compare_report"
    run = Row.objects.get(event="Comparison run")
    assert run.details["findings"] == 4 and run.details["differs"] == 1
    assert "bag" not in json.dumps(run.details).lower()
    # The page's JSON.
    got = comparison.as_json(made, report, incident)
    assert got["state"] == "done" and got["can_make_note"] is True
    assert got["counts"]["agrees"] == 1 and got["stale"] == ""
    assert (
        "4 findings: 1 agree, 1 differ, 0 officer says so, 1 not found, 1 not in "
        "the report" in got["words"]
    )
    row = got["findings"][1]
    assert row["clock"] == "21:57:17" and row["mark_words"] == "Differs"
    assert row["paragraph_url"] == f"{report.url()}?page=1&para=3"
    assert got["findings"][3]["paragraph_url"] == ""
    assert got["export_url"].endswith(f"/comparison/export?incident={incident.pk}")
    # Stale once the chronology changes; Compare again replaces it.
    chronology.add(incident, {"at": "100", "text": "Tow arrives"}, by=person)
    assert (
        comparison.as_json(made, report, incident)["stale"]
        == "the chronology changed since"
    )
    again = comparison.ask_for(report, incident, by=person)
    assert again.pk != made.pk and not Comparison.objects.filter(pk=made.pk).exists()


def test_a_finding_is_dismissed_noted_and_made_an_event_that_rests_on_the_paragraph(
    stop, person, client, monkeypatch
):
    incident, report, first = stop
    made = comparison.ask_for(report, incident, by=person)
    engine_answering(
        monkeypatch,
        [
            findings_json(
                {
                    "page": 1,
                    "paragraph": 3,
                    "claim": "The driver said the bag was not his",
                    "at": "21:57:17",
                    "mark": "differs",
                    "why": "Heard on camera.",
                },
                {
                    "page": 2,
                    "paragraph": 2,
                    "claim": "Reyes at the passenger door",
                    "at": "",
                    "mark": "not_on_camera",
                    "why": "",
                },
            ),
            findings_json(),
        ],
    )
    comparison.compare(made.pk)
    made.refresh_from_db()
    signed_in(client, person)
    base = f"/case/{incident.case_id}/document/{report.pk}"
    state = client.get(f"{base}/comparison?incident={incident.pk}").json()
    first_id, second_id = (one["id"] for one in state["findings"])
    act = f"{base}/comparison/act"
    got = client.post(
        act,
        {
            "incident": str(incident.pk),
            "action": "note",
            "finding": first_id,
            "note": "  Check the  audio.",
        },
    ).json()
    assert got["findings"][0]["note"] == "Check the audio."
    got = client.post(
        act, {"incident": str(incident.pk), "action": "dismiss", "finding": second_id}
    ).json()
    assert got["findings"][1]["dismissed"] is True and got["counts"]["not_found"] == 0
    got = client.post(
        act, {"incident": str(incident.pk), "action": "undismiss", "finding": second_id}
    ).json()
    assert got["findings"][1]["dismissed"] is False
    # Make it a note (v1.168.0): a note on the camera's line at the moment,
    # in the person's name, saying it came from the report; the chronology
    # shows it as a note event resting on the paragraph with the mark as
    # its why. The office's own note on the finding stays on the finding.
    got = client.post(
        act, {"incident": str(incident.pk), "action": "make_note", "finding": first_id}
    ).json()
    assert got["findings"][0]["note_id"] and got["findings"][0]["note_kind"] == "line"
    from core.jobs import Segment

    line = Segment.objects.get(pk=got["findings"][0]["note_id"])
    assert line.start == 60.0 and line.note == "The driver said the bag was not his"
    assert line.note_by == person
    assert line.note_from["words"] == "from the report, page 1, paragraph 3"
    assert got["findings"][0]["note"] == "Check the audio."
    event = chronology.Event.objects.get(segment=line)
    assert event.source == "note" and event.at == 60.0 and event.proposed is False
    assert event.text == "The driver said the bag was not his"
    assert event.rests_on.startswith("[Report, page 1, paragraph 3] A small bag")
    assert event.why == "Differs: Heard on camera."
    state = client.get(f"{incident.url()}/state").json()
    row = next(one for one in state["events"] if one["id"] == str(event.pk))
    assert row["source_words"].startswith("Note by ") and row["source_words"].endswith(
        ", from the report, page 1, paragraph 3"
    )
    assert row["rests_on"].startswith("[Report")
    # The memo reads the paragraph the event rests on.
    from core.incident_assistant import _chronology_lines

    lines, _ = _chronology_lines(incident)
    assert any(
        "from the report, which says: [Report, page 1, paragraph 3]" in one
        for one in lines
    )
    # Not on camera needs a moment; a stray finding is refused. At 45 s
    # nothing is being said, so the note sits at the moment.
    told = client.post(
        act,
        {"incident": str(incident.pk), "action": "make_note", "finding": second_id},
    )
    assert told.status_code == 400 and "moment" in told.json()["error"]
    told = client.post(
        act,
        {
            "incident": str(incident.pk),
            "action": "make_note",
            "finding": second_id,
            "at": "45",
        },
    )
    assert told.status_code == 200
    assert told.json()["findings"][1]["note_kind"] == "moment"
    assert chronology.Event.objects.filter(source="note").count() == 2
    assert (
        client.post(
            act, {"incident": str(incident.pk), "action": "dismiss", "finding": "nope"}
        ).status_code
        == 404
    )
    # Comparison to Word, with one row.
    word = client.get(f"{base}/comparison/export?incident={incident.pk}")
    assert word.status_code == 200 and "comparison.docx" in word["Content-Disposition"]
    from docx import Document as Docx

    text = "\n".join(
        cell.text
        for table in Docx(io.BytesIO(word.content)).tables
        for row in table.rows
        for cell in row.cells
    )
    assert "Differs" in text and "Check the audio." in text and "21:57:17" in text
    assert Row.objects.get(event="comparison exported").details["kind"] == "comparison"
    # Against any camera of the case (v1.213.0; until then only the report's
    # own home): nothing compared yet there, and possible.
    other = client.get(f"{base}/comparison?recording={first.pk}").json()
    assert other["state"] == "" and other["possible"] is True


def test_the_comparison_runs_against_a_recording_and_refuses_when_it_cannot(
    person, a_case, client, monkeypatch
):
    recording = video(person, a_case, "first", lines=LINES)
    report = a_report(person, a_case, {"recording": recording})
    signed_in(client, person)
    base = f"/case/{a_case.pk}/document/{report.pk}"
    got = client.get(f"{base}/comparison?recording={recording.pk}").json()
    assert got["state"] == "" and got["possible"] is True
    assert got["can_make_note"] is True
    told = client.post(f"{base}/compare", {"recording": str(recording.pk)}).json()
    assert told["state"] == "queued" and told["busy"] is True
    made = Comparison.objects.get()
    engine_answering(
        monkeypatch,
        [
            findings_json(
                {
                    "page": 1,
                    "paragraph": 3,
                    "claim": "The bag was not his",
                    "at": "00:01:00",
                    "mark": "agrees",
                    "why": "Said at one minute.",
                },
                {
                    "page": 1,
                    "paragraph": 2,
                    "claim": "Too late",
                    "at": "00:20:00",
                    "mark": "agrees",
                },
            )
        ],
    )
    comparison.compare(made.pk)
    made.refresh_from_db()
    assert made.state == "done" and len(made.findings) == 1
    assert made.findings[0]["at"] == 60.0 and made.cameras_used == ["first"]
    got = client.get(f"{base}/comparison?recording={recording.pk}").json()
    assert got["findings"][0]["clock"] == "00:01:00" and got["stale"] == ""
    # Off, the button is gone and a run is refused; a recording without a
    # transcript cannot be compared against.
    settings_store.set_to("documents_compare", False)
    got = client.get(f"{base}/comparison?recording={recording.pk}").json()
    assert got["on"] is False and got["possible"] is False
    told = client.post(f"{base}/compare", {"recording": str(recording.pk)})
    assert told.status_code == 400 and "off" in told.json()["error"]
    settings_store.set_to("documents_compare", True)
    bare = video(person, a_case, "bare")
    other = a_report(person, a_case, {"recording": bare})
    assert comparison.possible(other, bare) == (
        False,
        "The recording has no transcript to compare against yet.",
    )
    for key in (
        "documents_compare",
        "documents_compare_answer_tokens",
        "documents_compare_time_seconds",
    ):
        assert settings_store.definition(key).page == "documents"
    assert settings_store.time_limit_seconds("compare_report") == 600
    # The Report tab's state carries the comparison's addresses.
    state = client.get(f"{base}/state").json()
    assert state["compare"].endswith("/compare") and state["recording"] == str(
        recording.pk
    )


def test_a_failed_call_says_so_and_a_cut_answer_is_counted(stop, person, monkeypatch):
    incident, report, _ = stop
    made = comparison.ask_for(report, incident, by=person)
    from core import engine

    def refused(*args, **kwargs):
        raise engine.Problem(engine.ERROR, "llm_error")

    monkeypatch.setattr(engine, "is_reachable", lambda: True)
    monkeypatch.setattr(engine, "complete", refused)
    comparison.compare(made.pk)
    made.refresh_from_db()
    assert made.state == "failed" and made.reason_class == "llm_error"
    got = comparison.as_json(made, report, incident)
    assert got["state"] == "failed" and got["words"]
    # An unreadable answer loses the window, not the run.
    again = comparison.ask_for(report, incident, by=person)
    engine_answering(monkeypatch, ["not json at all", findings_json()])
    comparison.compare(again.pk)
    again.refresh_from_db()
    assert again.state == "done" and again.findings == []
    said = comparison.as_json(again, report, incident)["words"]
    assert "0 findings" in said and "1 answer could not be read" in said
    assert again.unreadable == 1
    # A fenced answer, as the engine wraps JSON when asked for JSON only
    # (v1.74.2, from the first real report), is read like a bare one; the
    # findings it names that the app cannot place are counted by reason.
    fenced = comparison.ask_for(report, incident, by=person)
    kept = {
        "page": 1,
        "paragraph": 2,
        "claim": "The driver was asked out of the car",
        "at": "21:56:17",
        "mark": "agrees",
        "why": "Said on the first camera.",
    }
    on_no_page = dict(kept, page=99, claim="On no page")
    timeless = dict(kept, claim="Timeless", at="", mark="differs")
    marked_oddly = dict(kept, claim="Marked oddly", mark="maybe")
    good = findings_json(kept, on_no_page, timeless, marked_oddly)
    engine_answering(
        monkeypatch,
        [
            "Here you are:\n```json\n" + good + "\n```\n",
            "```json\n" + findings_json() + "\n```",
        ],
    )
    comparison.compare(fenced.pk)
    fenced.refresh_from_db()
    assert fenced.state == "done" and fenced.unreadable == 0
    assert [one["claim"] for one in fenced.findings] == [kept["claim"]]
    assert fenced.dropped == {
        "paragraph not found": 1,
        "no time on the clock": 1,
        "mark unknown": 1,
    }
    said = comparison.as_json(fenced, report, incident)["words"]
    assert "3 findings dropped: mark unknown 1, no time on the clock 1" in said
    row = Row.objects.filter(event="Comparison run").order_by("-at").first()
    assert row.details["dropped"] == 3 and row.details["unreadable"] == 0


# The report in place (Phase 8 chapter 6) ----------------------------------------


def test_the_pages_carry_the_card_and_the_export_links(
    stop, person, client, monkeypatch
):
    """The incident page and the case page load the paragraph card's script;
    Comparison to Word left the incident page's Export menu for the
    Comparison page (v1.213.0); the shelf's row gains the comparison once one
    is done; Gideon's panel has its handle."""
    incident, report, first = stop
    signed_in(client, person)
    page = client.get(incident.url()).content.decode()
    assert "paragraph-card.js" in page and 'id="gideon-grip"' in page
    assert 'id="export-comparison"' not in page
    documents_tab = client.get(
        f"/case/{incident.case_id}?tab=documents"
    ).content.decode()
    assert "Not compared yet" in documents_tab
    made = comparison.ask_for(report, incident, by=person)
    engine_answering(monkeypatch, [findings_json(), findings_json()])
    comparison.compare(made.pk)
    made.refresh_from_db()
    assert made.state == "done"
    documents_tab = client.get(
        f"/case/{incident.case_id}?tab=documents"
    ).content.decode()
    page_url = f"/document/{report.pk}/comparison/page?against=incident:{incident.pk}"
    assert page_url in documents_tab and "Not compared yet" not in documents_tab
    got = client.get(f"/case/{incident.case_id}{page_url}")
    assert got.status_code == 200
    page = got.content.decode()
    assert "comparison-page.js" in page and "paragraph-card.js" in page
    state = client.get(
        f"/case/{incident.case_id}/document/{report.pk}/comparison"
        f"?against=incident:{incident.pk}"
    ).json()
    assert state["export_url"].endswith(f"/comparison/export?incident={incident.pk}")
    case_page = client.get(f"/case/{incident.case_id}").content.decode()
    assert "paragraph-card.js" in case_page

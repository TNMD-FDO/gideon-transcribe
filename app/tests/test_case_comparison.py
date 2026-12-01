"""The comparison against the case (Phase 10 chapter 4, v1.170.0), read by
claim since v1.249.0 (Phase 13 chapter 4).

Checked here: Compare with the case reads the claims off the report once,
asks every recording in scope about that list (one child run each), reads a
claim a recording spoke against once more with every recording's lines
together, and joins the rows, one per claim; a recording that was pointed
elsewhere adds no row; a recording of a day the report does not write is
left out and said so, and a person can choose the days; the acts reach the
claim or the child's row; Make it a note writes the note on the right
recording; the Word export is by claim; a comparison made before v1.249.0 is
drawn as it was; a recording landed since is said; the home is refused for a
document of another case. Comparison to Word for such a run reads down the
page with stills (Phase 13 chapter 5, v1.250.0).
"""

from __future__ import annotations

import datetime as dt
import io
import json

import pytest
from core import (
    case_chronology,
    claims,
    comparison,
    comparison_word,
    documents,
    engine,
    media,
    settings_store,
    tasks,
)
from core.audit import Row
from core.cases import Case
from core.comparison import Comparison
from core.jobs import Segment, Transcript
from core.models import User
from core.recordings import Batch, MediaState, Recording
from tests.helpers import signed_in, stamp
from tests.test_documents import REPORT, make_pdf
from tests.test_names_and_notes import PNG

PASSWORD = "a-long-enough-password"


@pytest.fixture(autouse=True)
def switched_on(db, monkeypatch):
    settings_store.set_to("folder_management", True)
    settings_store.set_to("incidents", True)
    settings_store.set_to("assistant_available", True)
    settings_store.set_to("documents", True)
    settings_store.set_to("documents_compare", True)
    monkeypatch.setattr(tasks.compare_report, "defer", lambda **f: None)
    monkeypatch.setattr(tasks.compare_report_case, "defer", lambda **f: None)
    monkeypatch.setattr(tasks.read_document, "defer", lambda **f: None)


@pytest.fixture
def person(db):
    return User.objects.create_local_admin("asker", PASSWORD)


@pytest.fixture
def a_case(person):
    return Case.objects.create(owner=person, name="Traffic stop")


def video(person, case, title, *, stamp=None, lines=()):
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
        for start, text in lines:
            Segment.objects.create(
                transcript=transcript,
                start=start,
                end=start + 4,
                text=text,
                speaker="Officer Hale",
                speaker_label="OFFICER_HALE",
            )
    return recording


def word_of(content: bytes) -> tuple[str, int]:
    """A Word file's words, the tables' cells among them in their place, and
    how many pictures it carries."""
    from docx import Document as Docx

    doc = Docx(io.BytesIO(content))
    said = [
        "".join(node.text or "" for node in paragraph.iter() if node.tag.endswith("}t"))
        for paragraph in doc.element.body.iter()
        if paragraph.tag.endswith("}p")
    ]
    return "\n".join(said), len(doc.inline_shapes)


def a_report(person, case, home):
    report = documents.add(
        case,
        about=home,
        data=make_pdf(REPORT),
        filename="report.pdf",
        title="Incident report",
        by=person,
    )
    documents.read(report.pk)
    report.refresh_from_db()
    return report


THE_CLAIMS = json.dumps(
    {
        "claims": [
            {"page": 1, "paragraph": 3, "claim": "The driver said the bag was not his"},
            {"page": 2, "paragraph": 2, "claim": "Reyes stood at the passenger door"},
            {"page": 1, "paragraph": 1, "claim": "The passenger was told to stay"},
            {"page": 9, "paragraph": 9, "claim": "A claim on no paragraph"},
            {"page": 1, "paragraph": 3, "claim": "The driver said the bag was not his"},
        ],
        "days": ["2025-06-07", "the seventh"],
    }
)


def answers(*items):
    """One recording's answers: (n, answer, at, basis, why)."""
    return json.dumps(
        {
            "answers": [
                {
                    "n": n,
                    "answer": answer,
                    "at": at,
                    "basis": basis,
                    "kind": "words",
                    "why": why,
                }
                for n, answer, at, basis, why in items
            ]
        }
    )


def answering(monkeypatch, by_words: dict, together: str = "more"):
    """The engine answering by what it was asked: the claims to the first
    reading, each recording by the words of its record, `together` to the
    last reading, and "more" to anything else (the check's readings, which
    then change nothing)."""
    monkeypatch.setattr(engine, "is_reachable", lambda: True)
    monkeypatch.setattr(engine, "address", lambda: "http://gideon-generator:8000/v1")
    asked = []

    def complete(messages, **options):
        user = messages[-1]["content"]
        asked.append(user)
        text = "more"
        if "List the claims these pages make" in user:
            text = THE_CLAIMS
        elif "Answer for each reading on its lines alone" in user:
            text = together
        elif "The report's claims, numbered:" in user:
            record = user.split("The paragraphs of the report")[0]
            for words, answer in by_words.items():
                if words in record:
                    text = answer
                    break
        return {
            "text": text,
            "finish_reason": "stop",
            "input_tokens": 1,
            "output_tokens": 1,
            "model": "m",
        }

    monkeypatch.setattr(engine, "complete", complete)
    return asked


def test_the_case_run_reads_the_claims_once_and_joins_the_recordings(
    person, a_case, client, monkeypatch
):
    first = video(
        person,
        a_case,
        "BWC2-1",
        stamp=stamp("21:56:19", "BWC2-1"),
        lines=(
            (0.0, "Step out of the vehicle for me."),
            (60.0, "That bag is not mine."),
        ),
    )
    call = video(person, a_case, "Call", lines=((5.0, "Stay in the car."),))
    case_chronology.place(call, dt.date(2025, 6, 7), 20 * 3600.0, by=person, how="hand")
    video(
        person,
        a_case,
        "BWC2-2",
        stamp=stamp("21:58:00", "BWC2-2"),
        lines=(
            (10.0, "Hands where I can see them."),
            (20.0, "I told her to stay in the car."),
        ),
    )
    other_day = video(person, a_case, "Next day", lines=((1.0, "Good morning."),))
    case_chronology.place(
        other_day, dt.date(2025, 6, 8), 9 * 3600.0, by=person, how="hand"
    )
    video(person, a_case, "No words")
    report = a_report(person, a_case, {"recording": first})
    assert comparison.possible(report, a_case) == (True, "")
    # The claims sort into the report's order: 1 the passenger (page 1,
    # paragraph 1), 2 the bag (page 1, paragraph 3), 3 Reyes (page 2).
    asked = answering(
        monkeypatch,
        {
            "That bag is not mine": answers(
                (2, "otherwise", "00:01:00", "person", "Heard on camera."),
                (1, "not_here", "", "none", ""),
                (3, "not_here", "", "none", ""),
            ),
            "Stay in the car.": answers(
                (1, "shows", "00:00:05", "person", "She is told to stay."),
                (2, "not_here", "", "none", ""),
            ),
            "Hands where I can see them": answers(
                (2, "otherwise", "00:00:10", "picture", "Another man, by a van."),
                (1, "shows", "00:00:20", "officer", "He says he told her."),
                (3, "shows", "", "none", "Nothing here."),
                (7, "shows", "00:00:01", "picture", "No such claim."),
            ),
        },
        together=json.dumps(
            {
                "readings": [
                    {"n": 1, "same": "yes", "record": "otherwise", "because": "x"},
                    {
                        "n": 2,
                        "same": "another_person",
                        "record": "otherwise",
                        "because": "y",
                    },
                ]
            }
        ),
    )
    made = comparison.ask_for(report, a_case, by=person)
    assert made is not None and made.case == a_case and made.state == "queued"
    assert made.expectation["key"] == "compare_report"
    assert comparison.ask_for(report, a_case, by=person) == made  # one at a time
    comparison.compare_for_case(made.pk)
    made.refresh_from_db()
    assert made.state == "done" and made.stage == "" and made.by_claim is True
    # The first reading: once, and only the claims that sit on a paragraph,
    # each once, in the report's order; the day the report writes.
    assert sum("List the claims these pages make" in one for one in asked) == 1
    assert [(c["page"], c["n"], c["claim"]) for c in made.claims] == [
        (1, 1, "The passenger was told to stay"),
        (1, 3, "The driver said the bag was not his"),
        (2, 2, "Reyes stood at the passenger door"),
    ]
    assert made.scope["by"] == "report" and made.scope["narrowed"] is True
    assert made.scope["report_days"] == ["2025-06-07"]
    # The second reading: the three recordings of the report's day, never
    # the next day's; each asked about the same numbered list.
    children = list(made.children.order_by("created"))
    assert [c.recording.title for c in children] == ["BWC2-1", "Call", "BWC2-2"]
    assert all(c.state == "done" and c.by_claim for c in children)
    assert not any("Good morning" in one for one in asked)
    lists = [one for one in asked if "The report's claims, numbered:" in one]
    assert len(lists) == 3
    assert all(
        "1. (page 1, paragraph 1) The passenger was told to stay" in one
        for one in lists
    )
    assert made.cameras_used == ["BWC2-1", "Call", "BWC2-2"]
    # A recording that was not there adds no row: four rows for nine asks.
    assert len(made.findings) == 4
    assert all(one["claim_id"] and ":" in one["id"] for one in made.findings)
    # The last reading: the one claim a recording spoke against, read twice
    # with both recordings' lines; the second recording's row is set aside.
    again = [one for one in asked if "Answer for each reading" in one]
    assert len(again) == claims.TOGETHER_READINGS
    assert "That bag is not mine" in again[0] and "Hands where I can see" in again[0]
    assert made.together["claims"] == 1 and made.together["aside"] == 1
    by_words = {one["claim"]: one for one in made.claims}
    bag = by_words["The driver said the bag was not his"]
    assert bag["mark"] == "differs"
    assert (bag["otherwise"], bag["shows"], bag["aside"], bag["not_there"]) == (
        1,
        0,
        1,
        1,
    )
    assert bag["strip"] == ["otherwise", "none", "aside"]
    assert bag["lead"] == "1 recording says otherwise"
    assert bag["rest"] == ["none shows it", "1 set aside", "1 was not there"]
    stay = by_words["The passenger was told to stay"]
    assert stay["mark"] == "agrees" and stay["strip"] == ["none", "shows", "officer"]
    assert stay["lead"] == "1 recording shows it"
    assert stay["rest"] == ["2 were not there"]
    reyes = by_words["Reyes stood at the passenger door"]
    assert reyes["mark"] == "not_on_camera" and reyes["strip"] == ["none"] * 3
    assert reyes["lead"] == "No recording shows it" and reyes["rest"] == []
    # The row most worth playing, and the record's lines beside it.
    best = next(one for one in made.findings if one["id"] == bag["best"])
    assert best["recording"] == "BWC2-1" and best["clock_words"].startswith("7 Jun")
    assert [line["text"] for line in best["lines"]] == ["That bag is not mine."]
    assert best["lines"][0]["who"] == "Officer Hale"
    # The page's shape.
    told = comparison.as_json(made, report, a_case)
    assert told["home"] == "case" and told["by_claim"] is True
    assert told["counts"] == {
        "agrees": 1,
        "differs": 1,
        "not_on_camera": 1,
        "not_in_report": 0,
    }
    assert told["recordings"] == ["BWC2-1", "Call", "BWC2-2"]
    assert (
        "3 claims read from the report, each asked of 3 recordings; 1 claim "
        "read again with every recording's lines together, 1 reading set aside"
    ) in told["words"]
    states = {one["recording"] + one["mark"]: one["state"] for one in told["findings"]}
    assert states == {
        "Callagrees": "shows",
        "BWC2-1differs": "otherwise",
        "BWC2-2differs": "aside",
        "BWC2-2not_on_camera": "officer",
    }
    aside = next(one for one in told["findings"] if one["state"] == "aside")
    assert aside["aside_why"] == "another person"
    assert "not the person" in aside["aside_words"]
    assert told["scope"]["narrowed"] is True
    assert told["scope"]["words"] == (
        "read on 3 of 4 recordings: those of 7 June 2025, the day the report "
        "writes; 1 from other days left out"
    )
    assert [(d["key"], d["count"], d["on"]) for d in told["scope"]["days"]] == [
        ("2025-06-07", 3, True),
        ("2025-06-08", 1, False),
    ]
    assert told["export_url"].endswith(f"?case={a_case.pk}")
    # A recording of a day that was left out did not land since.
    assert comparison.stale_words(made) == ""
    # The audit: counts alone, and nothing said.
    whole = Row.objects.get(event="Comparison run", details__whole_case=True)
    assert whole.details["recordings"] == 3 and whole.details["read"] == 3
    assert whole.details["claims"] == 3 and whole.details["left_out"] == 1
    assert Row.objects.filter(event="Comparison run").count() == 4
    readings = [
        row.details.get("reading")
        for row in Row.objects.filter(event="AI assistant call").order_by("at")
    ]
    assert readings == ["claims", "recording", "recording", "recording", "together"]
    for row in Row.objects.all():
        assert "bag" not in json.dumps(row.details).lower()
    # The Documents tab counts the claims and opens the Comparison page.
    signed_in(client, person)
    page = client.get(f"/case/{a_case.pk}?tab=documents").content.decode()
    assert "3 claims: 1 agree, 1 differ, 1 not on camera" in page
    assert f"/document/{report.pk}/comparison/page?against=case" in page
    old = client.get(f"/case/{a_case.pk}?tab=documents&compare={report.pk}")
    assert old.status_code == 302 and old.url.endswith("/comparison/page?against=case")
    base = f"/case/{a_case.pk}/document/{report.pk}"
    act = f"{base}/comparison/act"
    # A reading set aside is put back: the claim has two against it.
    got = client.post(
        act, {"case": str(a_case.pk), "action": "put_back", "finding": aside["id"]}
    ).json()
    bag = next(one for one in got["claims"] if one["id"] == bag["id"])
    assert bag["otherwise"] == 2 and bag["aside"] == 0
    # A person sets a reading aside (Dismiss on the row), and both: the
    # claim falls to Not on camera, since nothing standing shows it.
    for one in got["findings"]:
        if one["claim_id"] == bag["id"]:
            got2 = client.post(
                act, {"case": str(a_case.pk), "action": "dismiss", "finding": one["id"]}
            ).json()
    bag = next(one for one in got2["claims"] if one["id"] == bag["id"])
    assert bag["mark"] == "not_on_camera" and bag["aside"] == 2
    assert got2["counts"]["differs"] == 0 and got2["counts"]["not_on_camera"] == 2
    hand = next(one for one in got2["findings"] if one["id"] == best["id"])
    assert hand["state"] == "aside" and hand["aside_why"] == "set aside here"
    client.post(
        act, {"case": str(a_case.pk), "action": "put_back", "finding": best["id"]}
    )
    # A claim noted and dismissed: it leaves the counts.
    got = client.post(
        act,
        {
            "case": str(a_case.pk),
            "action": "note_claim",
            "claim": bag["id"],
            "note": "Check it.",
        },
    ).json()
    assert next(c for c in got["claims"] if c["id"] == bag["id"])["note"] == "Check it."
    got = client.post(
        act, {"case": str(a_case.pk), "action": "dismiss_claim", "claim": bag["id"]}
    ).json()
    assert got["counts"]["differs"] == 0
    got = client.post(
        act, {"case": str(a_case.pk), "action": "undismiss_claim", "claim": bag["id"]}
    ).json()
    assert got["counts"]["differs"] == 1
    assert (
        client.post(
            act, {"case": str(a_case.pk), "action": "dismiss_claim", "claim": "nope"}
        ).status_code
        == 404
    )
    # Make it a note, on the row's own recording at its moment.
    got = client.post(
        act, {"case": str(a_case.pk), "action": "make_note", "finding": best["id"]}
    ).json()
    row = next(one for one in got["findings"] if one["id"] == best["id"])
    assert row["note_id"] and row["note_kind"] == "line" and row["note_on"] == "BWC2-1"
    assert Segment.objects.get(start=60.0).note == "The driver said the bag was not his"
    assert (
        Segment.objects.get(start=60.0).note_from["words"]
        == "from the report, page 1, paragraph 3"
    )
    assert (
        client.post(
            act, {"case": str(a_case.pk), "action": "dismiss", "finding": "nope:1"}
        ).status_code
        == 404
    )
    # The export reads down the page (v1.250.0): what to look at first, the
    # claim a recording says otherwise on in full with a still of its moment,
    # the claim the recordings agree on with one, the claim on no recording,
    # and how it was read. No table of six columns.
    taken = []

    def grab(source, folder, times, *, height, timeout=0, up=False):
        taken.append((source.parent.name, [round(t, 1) for t in times], height))
        target = folder / "frame-1.png"
        target.write_bytes(PNG)
        return [target]

    monkeypatch.setattr(media, "grab_frames", grab)
    word = client.get(f"{base}/comparison/export?case={a_case.pk}")
    assert word.status_code == 200
    text, pictures = word_of(word.content)
    assert "Moments" not in text and "Light Grid" not in text
    parts = (
        "In short",
        "Where the recordings say otherwise",
        "Where the recordings agree",
        "On no recording",
        "How this was read",
    )
    assert [text.index(part) for part in parts] == sorted(
        text.index(part) for part in parts
    )
    assert "3 claims were read off the report: 1 differs, 1 agrees, 1 is on no" in text
    assert "3 claims: 1 agree, 1 differ, 1 not on camera" in text
    assert "Read on 3 of 4 recordings" in text
    # The claim that differs: the report's words, the reading with its clock
    # and how far in, what it rests on, the record's line, the reading set
    # aside with its reason, and the person's note.
    assert "To look at first:" in text and "Play BWC2-1, 7 Jun 2025" in text
    assert "The report, page 1, paragraph 3" in text
    assert "BWC2-1, 7 Jun 2025" in text and "(1:00 in)" in text
    assert "Officer Hale: That bag is not mine." in text
    # (The other reading on this claim was set aside by a person above.)
    assert (
        "Set aside, 1 reading: BWC2-2, 7 Jun 2025 21:58:08 (0:10 in) (by a person)."
    ) in text
    # An officer's say-so on the claim that agrees is under it, in his words.
    assert "BWC2-2, 7 Jun 2025 21:58:18 (0:20 in). An officer's words alone" in text
    assert "Note: Check it." in text
    # A still for the reading that says otherwise and one for the claim the
    # recordings agree on, each from its recording's playback copy at the
    # moment; none for the reading set aside or the officer's say-so.
    assert len(taken) == 2 and pictures == 2
    assert {one[0] for one in taken} == {str(first.pk), str(call.pk)}
    assert all(one[2] == comparison_word.STILL_HEIGHT for one in taken)
    assert "Stills: 2, each one frame of its recording at the moment named." in text
    assert "A still is one frame of the recording at the moment named" in text
    assert "Dismissed by a person and left out above: none." in text
    # The office's limit: past it a reading prints without one, and it says so.
    settings_store.set_to("documents_compare_stills_most", 1)
    taken.clear()
    text, pictures = word_of(
        client.get(f"{base}/comparison/export?case={a_case.pk}").content
    )
    assert len(taken) == 1 and pictures == 1
    assert (
        "Stills: 1, each one frame of its recording at the moment named; 1 more "
        "reading is without one, since the document carries at most 1."
    ) in text
    # Off: the words alone, and nothing is cut.
    settings_store.set_to("documents_compare_stills", False)
    taken.clear()
    text, pictures = word_of(
        client.get(f"{base}/comparison/export?case={a_case.pk}").content
    )
    assert taken == [] and pictures == 0
    assert "Stills:" not in text and "A still is one frame" not in text
    assert "BWC2-1, 7 Jun 2025" in text and "That bag is not mine." in text
    settings_store.set_to("documents_compare_stills", True)
    settings_store.set_to("documents_compare_stills_most", 60)
    # A still that cannot be cut leaves its reading without one; it prints.
    monkeypatch.setattr(media, "grab_frames", lambda *a, **k: 1 / 0)
    text, pictures = word_of(
        client.get(f"{base}/comparison/export?case={a_case.pk}").content
    )
    assert pictures == 0 and "That bag is not mine." in text
    monkeypatch.setattr(media, "grab_frames", grab)
    # A claim a person dismissed leaves the body and is named at the end.
    client.post(
        act, {"case": str(a_case.pk), "action": "dismiss_claim", "claim": bag["id"]}
    )
    text, pictures = word_of(
        client.get(f"{base}/comparison/export?case={a_case.pk}").content
    )
    assert "Where the recordings say otherwise" not in text
    assert "2 claims were read off the report: 0 differ, 1 agrees" in text
    assert "1 claim a person dismissed is left out and named at the end." in text
    assert f"left out above: {bag['claim']} (page 1, paragraph 3)." in text
    assert pictures == 1
    client.post(
        act, {"case": str(a_case.pk), "action": "undismiss_claim", "claim": bag["id"]}
    )
    # A recording landed since on the report's day is said; one landed on
    # another day is not; Compare again replaces the run.
    late = video(person, a_case, "Late", lines=((1.0, "Later."),))
    case_chronology.place(late, dt.date(2025, 6, 7), 22 * 3600.0, by=person, how="hand")
    elsewhere = video(person, a_case, "Elsewhere", lines=((1.0, "Other."),))
    case_chronology.place(
        elsewhere, dt.date(2025, 6, 9), 9 * 3600.0, by=person, how="hand"
    )
    made.refresh_from_db()
    assert (
        comparison.stale_words(made) == "1 recording landed since and not yet compared"
    )
    again = comparison.ask_for(report, a_case, by=person)
    assert again.pk != made.pk and not Comparison.objects.filter(pk=made.pk).exists()
    assert not Comparison.objects.filter(parent_id=made.pk).exists()
    assert (
        comparison.of(report, first) is None
        or comparison.of(report, first).parent_id is not None
    )


def test_a_person_chooses_the_days_and_a_case_of_one_day_reads_everything(
    person, a_case, client, monkeypatch
):
    one = video(person, a_case, "One", lines=((1.0, "First words."),))
    case_chronology.place(one, dt.date(2025, 6, 7), 9 * 3600.0, by=person, how="hand")
    two = video(person, a_case, "Two", lines=((1.0, "Second words."),))
    case_chronology.place(two, dt.date(2025, 6, 8), 9 * 3600.0, by=person, how="hand")
    video(person, a_case, "No day", lines=((1.0, "Third words."),))
    report = a_report(person, a_case, {"recording": one})
    asked = answering(monkeypatch, {})
    # Before any run the page offers the case's days, all read.
    signed_in(client, person)
    base = f"/case/{a_case.pk}/document/{report.pk}"
    told = client.get(f"{base}/comparison?case={a_case.pk}").json()
    assert told["scope"]["can_change"] is True and told["scope"]["narrowed"] is False
    assert [(d["key"], d["words"], d["on"]) for d in told["scope"]["days"]] == [
        ("2025-06-07", "Saturday 7 June 2025", True),
        ("2025-06-08", "Sunday 8 June 2025", True),
        ("none", "No day on the clock", True),
    ]
    # Left to the report: its day, and the recording with no day (nothing
    # says it is another day's).
    made = comparison.ask_for(report, a_case, by=person)
    comparison.compare_for_case(made.pk)
    made.refresh_from_db()
    assert [c.recording.title for c in made.children.order_by("created")] == [
        "One",
        "No day",
    ]
    assert made.scope["days"] == ["2025-06-07", "none"]
    # A person asks for the second day alone, through the page's Compare.
    told = client.post(
        f"{base}/compare", {"case": str(a_case.pk), "days": "2025-06-08,2031-01-01"}
    ).json()
    assert told["state"] == "queued"
    made = comparison.of(report, a_case)
    assert made.scope == {"chosen": ["2025-06-08"]}
    asked.clear()
    comparison.compare_for_case(made.pk)
    made.refresh_from_db()
    assert [c.recording.title for c in made.children.all()] == ["Two"]
    assert made.scope["by"] == "person" and made.scope["narrowed"] is True
    told = comparison.as_json(made, report, a_case)
    assert told["scope"]["words"] == (
        "read on 1 of 3 recordings: those of 8 June 2025; 2 from other days left out"
    )
    assert not any("First words" in one for one in asked)
    # Every day asked for: nothing is narrowed, whatever the report writes.
    made = comparison.ask_for(report, a_case, by=person, days="all")
    comparison.compare_for_case(made.pk)
    made.refresh_from_db()
    assert made.children.count() == 3 and made.scope["narrowed"] is False
    assert comparison.as_json(made, report, a_case)["scope"]["words"] == ""
    # The scope's rule, on its own.
    assert comparison.scope_for([one, two], [], None)["narrowed"] is False
    assert comparison.scope_for([one], ["2025-06-07"], None)["narrowed"] is False
    assert comparison.scope_for([two], ["2025-06-07"], None)["narrowed"] is False


def test_the_rows_a_recording_may_and_may_not_give(person, a_case):
    recording = video(person, a_case, "Cam", lines=((1.0, "Words."),))
    child = Comparison(document=None, recording=recording)
    batch = [
        {"id": "c1", "page": 1, "n": 1, "paragraph": "P one.", "claim": "First"},
        {"id": "c2", "page": 1, "n": 2, "paragraph": "P two.", "claim": "Second"},
    ]

    def row(taken=None, **item):
        return claims._a_row(child, item, batch, set() if taken is None else taken)

    one, why = row(n=1, answer="shows", at="00:00:05", basis="picture", why="Seen.")
    assert one["mark"] == "agrees" and one["claim_id"] == "c1" and one["at"] == 5.0
    assert one["paragraph"] == "P one." and one["claim"] == "First" and why == ""
    # Not here, in any spelling, is no row and no drop.
    assert row(n=1, answer="not_here") == (None, "")
    assert row(n=1, answer="Not here") == (None, "")
    assert row(n=1, answer="shows", basis="none", at="00:00:05") == (None, "")
    # An officer's words alone: where the say-so is, never an agreement.
    one, _ = row(n=2, answer="shows", at="00:00:09", basis="officer", why="He says so.")
    assert one["mark"] == "not_on_camera"
    assert one["why"] == "An officer's words alone: He says so."
    assert row(n=2, answer="shows", basis="officer", at="") == (None, "")
    # Otherwise on trivia is dropped and counted; without a time, too.
    assert row(n=1, answer="otherwise", at="00:00:05", kind="colour") == (
        None,
        "on colour alone",
    )
    assert row(n=1, answer="otherwise", at="", kind="act")[1] == comparison.NO_TIME
    assert row(n=1, answer="otherwise", at="00:59:00")[1] == comparison.NO_TIME
    one, _ = row(n=1, answer="otherwise", at="00:00:05", kind="act", basis="person")
    assert one["mark"] == "differs"
    # A number that names no claim, and a second answer for one claim.
    assert row(n=0, answer="shows", at="00:00:05")[1] == comparison.NOT_A_FINDING
    assert row(n=3, answer="shows", at="00:00:05")[1] == comparison.NOT_A_FINDING
    assert row(n="x", answer="shows", at="00:00:05")[1] == comparison.NOT_A_FINDING
    taken: set = set()
    assert row(taken, n=1, answer="shows", at="00:00:05", basis="picture")[0]
    assert row(taken, n=1, answer="otherwise", at="00:00:06")[1] == comparison.TWIN
    # The check writes the same words the row does for an officer's say-so.
    import inspect

    assert claims.OFFICER_ALONE in inspect.getsource(comparison._check)


def test_the_join_marks_a_claim_by_what_stands():
    claim = {"id": "c", "page": 1, "n": 1, "paragraph": "P", "claim": "C", "note": "n"}

    def row(pk, mark, recording, **more):
        return {
            "id": pk,
            "claim_id": "c",
            "mark": mark,
            "recording_id": recording,
            "basis": "picture",
            "order": int(pk),
            **more,
        }

    read = [{"id": name, "name": name} for name in ("a", "b", "c", "d")]
    # Shown on two, spoken against on one: Differs, both sides said.
    (got,) = claims.join(
        [claim],
        [
            row("1", "agrees", "a"),
            row("2", "differs", "b", basis="officer"),
            row("3", "agrees", "c"),
        ],
        read,
    )
    assert got["mark"] == "differs" and got["note"] == "n"
    assert got["lead"] == "1 recording says otherwise"
    assert got["rest"] == ["2 show it", "1 was not there"]
    assert got["strip"] == ["shows", "otherwise", "shows", "none"]
    assert got["best"] == "2"
    # The one against set aside: Agrees, and the earliest picture is best.
    (got,) = claims.join(
        [claim],
        [
            row("1", "agrees", "a", basis="officer"),
            row("2", "differs", "b", aside="another moment"),
            row("3", "agrees", "c"),
        ],
        read,
    )
    assert got["mark"] == "agrees" and got["lead"] == "2 recordings show it"
    assert got["rest"] == ["1 set aside", "1 was not there"] and got["best"] == "3"
    assert got["strip"] == ["shows", "aside", "shows", "none"]
    # An officer's say-so alone, and nothing at all: Not on camera.
    (got,) = claims.join([claim], [row("1", "not_on_camera", "a")], read)
    assert got["mark"] == "not_on_camera"
    assert got["rest"] == ["an officer says so on 1"] and got["best"] == "1"
    (got,) = claims.join([claim], [row("1", "agrees", "a", dismissed=True)], read)
    assert got["mark"] == "not_on_camera" and got["rest"] == ["1 set aside"]
    assert got["best"] == ""
    # The last reading acts only where both of its readings agree.
    assert claims._together_verdict({"same": "another_moment"}) == "another moment"
    assert claims._together_verdict({"same": "yes", "record": "lacks"}) == (
        "nothing there says otherwise"
    )
    assert claims._together_verdict({"same": "yes", "record": "otherwise"}) == ""
    assert claims._together_verdict({"same": "yes", "record": "shows"}) == ""


def test_a_comparison_from_before_is_drawn_as_it_was(person, a_case, client):
    first = video(person, a_case, "BWC2-1", lines=((60.0, "That bag is not mine."),))
    report = a_report(person, a_case, {"recording": first})
    parent = Comparison.objects.create(document=report, case=a_case, state="done")
    Comparison.objects.create(
        document=report,
        recording=first,
        parent=parent,
        state="done",
        findings=[
            {
                "id": "f1",
                "mark": "differs",
                "page": 1,
                "n": 3,
                "paragraph": "P",
                "claim": "The bag",
                "at": 60.0,
                "why": "Heard.",
                "dismissed": False,
                "note": "",
            }
        ],
    )
    comparison._merge(parent)
    parent.cameras_used = ["BWC2-1"]
    parent.save()
    told = comparison.as_json(parent, report, a_case)
    assert "by_claim" not in told and "claims" not in told
    assert "against 1 recording, read one at a time" in told["words"]
    assert told["counts"]["differs"] == 1 and len(told["findings"]) == 1
    assert "state" not in told["findings"][0]
    signed_in(client, person)
    page = client.get(f"/case/{a_case.pk}?tab=documents").content.decode()
    assert "1 finding: 0 agree, 1 differ" in page
    act = f"/case/{a_case.pk}/document/{report.pk}/comparison/act"
    refused = client.post(
        act, {"case": str(a_case.pk), "action": "dismiss_claim", "claim": "x"}
    )
    assert refused.status_code == 404
    word = client.get(
        f"/case/{a_case.pk}/document/{report.pk}/comparison/export?case={a_case.pk}"
    )
    assert word.status_code == 200


def test_claims_that_cannot_be_read_fail_the_run(person, a_case, monkeypatch):
    first = video(person, a_case, "BWC2-1", lines=((60.0, "Words."),))
    report = a_report(person, a_case, {"recording": first})
    monkeypatch.setattr(engine, "is_reachable", lambda: True)
    monkeypatch.setattr(engine, "address", lambda: "http://gideon-generator:8000/v1")
    monkeypatch.setattr(
        engine,
        "complete",
        lambda messages, **options: {
            "text": "more",
            "finish_reason": "stop",
            "input_tokens": 1,
            "output_tokens": 1,
            "model": "m",
        },
    )
    made = comparison.ask_for(report, a_case, by=person)
    comparison.compare_for_case(made.pk)
    made.refresh_from_db()
    assert made.state == "failed" and made.reason_class == engine.BAD_OUTPUT
    assert made.children.count() == 0
    row = Row.objects.get(event="AI assistant call")
    assert row.details["reading"] == "claims" and row.outcome == "failure"


def test_the_case_home_is_refused_for_another_case_and_when_off(person, a_case, client):
    other = Case.objects.create(owner=person, name="Other")
    video(person, a_case, "BWC2-1", lines=((0.0, "Step out."),))
    report = a_report(person, a_case, {"recording": a_case.recordings.get()})
    signed_in(client, person)
    base = f"/case/{a_case.pk}/document/{report.pk}"
    assert client.get(f"{base}/comparison?case={other.pk}").status_code == 404
    got = client.get(f"{base}/comparison?case={a_case.pk}").json()
    assert got["state"] == "" and got["possible"] is True and got["home"] == "case"
    told = client.post(f"{base}/compare", {"case": str(a_case.pk)}).json()
    assert told["state"] == "queued" and told["busy"] is True
    # With no recording readable the ask is refused with the reason.
    empty = Case.objects.create(owner=person, name="Empty")
    video(person, empty, "Silent")
    report2 = a_report(person, empty, {"recording": empty.recordings.get()})
    assert comparison.possible(report2, empty) == (
        False,
        "No recording in the case has a transcript yet.",
    )
    page = client.get(f"/case/{empty.pk}?tab=documents").content.decode()
    assert "No recording in the case has a transcript yet." in page


def test_the_page_draws_by_claim_and_keeps_the_older_drawing(person, a_case, client):
    """The Comparison page's script: the by-claim drawing, its presses, and
    the older drawing kept for a comparison made before v1.249.0."""
    from pathlib import Path

    static = Path(__file__).resolve().parents[1] / "static"
    script = (static / "report-panel.js").read_text(encoding="utf-8")
    for words in (
        "C.by_claim",
        "data-claim-order='claim'",
        "Every recording on this claim",
        "It is the same moment: put it back",
        "data-dismiss-claim",
        "data-note-claim",
        "data-run-days",
        "Compare again with these",
        "Open the recording here",
        "By page",  # the older drawing's order, still there
    ):
        assert words in script, words
    # The acts the script posts are the ones the view takes.
    for action in ("dismiss_claim", "undismiss_claim", "note_claim", "put_back"):
        assert f'action: "{action}"' in script
    page_script = (static / "comparison-page.js").read_text(encoding="utf-8")
    assert "claimOpened" in page_script
    styles = (static / "app.css").read_text(encoding="utf-8")
    for rule in (".cams i.otherwise", ".ev-lines li.hit", ".cmp-scope"):
        assert rule in styles
    # The page itself opens for a case with nothing compared yet.
    video(person, a_case, "BWC2-1", lines=((0.0, "Step out."),))
    report = a_report(person, a_case, {"recording": a_case.recordings.get()})
    signed_in(client, person)
    page = client.get(
        f"/case/{a_case.pk}/document/{report.pk}/comparison/page?against=case"
    )
    assert page.status_code == 200
    assert "press a paragraph on the page to find the rows" in page.content.decode()


def test_the_words_of_a_moment_and_of_the_opening_line():
    # Comparison to Word (v1.250.0): a moment is the recording, its clock and
    # how far in, so the file alone finds it; a recording with no clock says
    # how far in alone.
    assert comparison_word.into(204.0) == "3:24"
    assert comparison_word.into(3725) == "1:02:05"
    clocked = {"recording": "BWC-1", "clock_words": "6 Nov 2025 20:28:34", "at": 204.0}
    assert comparison_word.where(clocked) == "BWC-1, 6 Nov 2025 20:28:34 (3:24 in)"
    call = {"recording": "Call", "clock_words": "00:00:20 into Call", "at": 20.0}
    assert comparison_word.where(call) == "Call, 0:20 in"
    assert "".join(comparison_word.in_short(0, 0, 1)) == (
        "1 claim was read off the report: 0 differ, 0 agree, 1 is on no recording."
    )
    # The two settings, on the Documents page under the comparison.
    stills = settings_store.definition("documents_compare_stills")
    most = settings_store.definition("documents_compare_stills_most")
    assert stills.default is True and stills.needs == "documents_compare"
    assert most.default == 60 and most.needs == "documents_compare_stills"
    assert stills.page == most.page == settings_store.definition("documents").page

"""Marks a person can press, and a person's decision on a claim (Phase 13
chapter 9, v1.254.0).

Checked here: why a claim has the app's mark is said in a sentence for each
mark, with what would change it; a person decides a claim (I agree, or
another mark with a few words), the decision is the claim's mark in the
counts with the app's kept beside it, and Undo gives the claim back to the
app; a decision says when the app's mark has moved since; Compare again
carries the decisions and the readings a person made onto the claims it
reads, told by paragraph and words and never guessed, asks about a claim
read in other words, and keeps what found no claim to be listed, tried again
and dropped by a person; a run that fails hands on what it was handed; one
recording alone is searched from an empty square; Comparison to Word prints
the decision under its claim; and the page's script, styles and template
hold the pieces.
"""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from core import case_chronology, claims, comparison, engine, settings_store, tasks
from core.audit import Row
from core.cases import Case
from core.comparison import Comparison
from core.models import User
from django.utils import timezone
from tests import test_case_comparison as scene
from tests.helpers import signed_in, stamp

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


BAG = "The driver said the bag was not his"
STAY = "The passenger was told to stay"
REYES = "Reyes stood at the passenger door"


def the_claims(*items) -> str:
    return json.dumps(
        {
            "claims": [
                {"page": page, "paragraph": n, "claim": words}
                for page, n, words in items
            ],
            "days": ["2025-06-07"],
        }
    )


def a_run(person, case, monkeypatch):
    """Three recordings and a report, compared: the passenger claim agrees
    (the call shows it), the bag claim differs (the first camera says
    otherwise), and nothing is found for where Reyes stood."""
    first = scene.video(
        person,
        case,
        "BWC2-1",
        stamp=stamp("21:56:19", "BWC2-1"),
        lines=(
            (0.0, "Step out of the vehicle for me."),
            (60.0, "That bag is not mine."),
        ),
    )
    call = scene.video(person, case, "Call", lines=((5.0, "Stay in the car."),))
    case_chronology.place(call, dt.date(2025, 6, 7), 20 * 3600.0, by=person, how="hand")
    scene.video(
        person,
        case,
        "BWC2-2",
        stamp=stamp("21:58:00", "BWC2-2"),
        lines=((10.0, "Hands where I can see them."), (30.0, "He is by the door.")),
    )
    report = scene.a_report(person, case, {"recording": first})
    scene.answering(
        monkeypatch,
        {
            "That bag is not mine": scene.answers(
                (2, "otherwise", "00:01:00", "person", "Heard on camera."),
            ),
            "Stay in the car.": scene.answers(
                (1, "shows", "00:00:05", "person", "She is told to stay."),
            ),
            "Hands where I can see them": scene.answers(
                (1, "not_here", "", "none", ""),
            ),
        },
        together=json.dumps(
            {
                "readings": [
                    {"n": 1, "same": "yes", "record": "otherwise", "because": "x"}
                ]
            }
        ),
    )
    made = comparison.ask_for(report, case, by=person)
    comparison.compare_for_case(made.pk)
    made.refresh_from_db()
    assert made.state == "done"
    return report, made


def by_words(told: dict) -> dict:
    return {one["claim"]: one for one in told["claims"]}


def test_why_a_claim_has_its_mark_and_what_would_change_it():
    def row(mark, recording, **more):
        return {"claim_id": "c", "mark": mark, "recording": recording, **more}

    claim = {"id": "c", "claim": "C", "mark": "differs"}
    told = claims.why_of(
        claim, [row("differs", "Car 14"), row("agrees", "Reyes camera")], 5
    )
    assert told["why"] == (
        "Differs, because Car 14 says otherwise, though Reyes camera shows it."
    )
    assert told["turn"].startswith("It would stop being Differs if that reading were")
    # Several recordings are named, three at most, and a reading set aside
    # is said not to count.
    told = claims.why_of(
        claim,
        [row("differs", name) for name in ("A", "B", "C", "D", "E")]
        + [row("differs", "F", aside="another moment")],
        9,
    )
    assert "because A, B, C and 2 more say otherwise" in told["why"]
    assert told["why"].endswith("1 reading that was set aside is not counted.")
    assert "those readings were set aside" in told["turn"]
    # Agrees: how it is shown, the conclusion left out, the other word.
    told = claims.why_of(
        {
            "id": "c",
            "mark": "agrees",
            "conclusion": "narcotics",
            "apart": [{"label": "In other words", "words": "bag for satchel"}],
        },
        [row("agrees", "Reyes camera", basis="picture")],
        5,
    )
    assert told["why"].startswith(
        "Agrees, because Reyes camera shows it, in the picture, and no recording "
        "says otherwise."
    )
    assert "The report's word “narcotics” was left out" in told["why"]
    assert told["why"].endswith("In other words: bag for satchel.")
    assert "It would become Differs" in told["turn"]
    own = claims.why_of(
        {"id": "c", "mark": "agrees"}, [row("agrees", "A", officer_own=True)], 2
    )
    assert "in the officer's own voice" in own["why"]
    # An officer's say-so, and nothing found with the words it was searched by.
    told = claims.why_of(
        {"id": "c", "mark": "officer_says_so"}, [row("officer_says_so", "Lund")], 5
    )
    assert told["why"] == (
        "Officer says so, because the only thing found is an officer telling it, "
        "on Lund. An officer telling a thing does not show the thing."
    )
    assert "Search for it looks for that." in told["turn"]
    told = claims.why_of(
        {"id": "c", "mark": "not_found", "looked": {"words": ["ran", "fled"]}}, [], 5
    )
    assert told["why"] == (
        "Not found, because nothing said or seen was found for it on the 5 "
        "recordings read, searched for by: ran, fled. That is what the app found; "
        "it does not say the thing did not happen."
    )
    assert "press an empty square to search one recording" in told["turn"]
    # The why is of the app's mark, whatever a person decided.
    decided = {"id": "c", "mark": "agrees", "app_mark": "not_found"}
    assert claims.why_of(decided, [], 1)["why"].startswith("Not found, because")
    assert claims.app_mark(decided) == "not_found"
    old = claims.why_of({"id": "c", "mark": "not_on_camera"}, [], 3)
    assert old["why"].startswith("Not on camera, the mark from before v1.253.0")
    for said in (told, own, old):
        assert "\u2014" not in said["why"] + said["turn"]


def test_the_same_claim_is_told_by_its_paragraph_and_its_words():
    def claim(pk, page, n, words):
        return {"id": pk, "page": page, "n": n, "claim": words}

    old = [
        claim("a", 2, 5, "Mr Vale agreed to a search of the car"),
        claim("b", 2, 5, "Mr Vale said the satchel was his"),
        claim("c", 3, 1, "A man in a red jacket walked away"),
        claim("d", 3, 2, "Mr Vale ran towards the harbour wall"),
        claim("e", 4, 1, "The officer read him his rights"),
    ]
    new = [
        # The same words on the same paragraph, in another case of letters.
        claim("n1", 2, 5, "mr vale said the satchel was his."),
        # The same paragraph, most of the longer words the same.
        claim("n2", 2, 5, "Mr Vale consented to a search of the vehicle"),
        # The same words, on the paragraph after.
        claim("n3", 3, 2, "A man in a red jacket walked away"),
        # Another claim altogether on a paragraph an old claim stood on.
        claim("n4", 4, 1, "The car was towed to the yard"),
    ]
    assert claims.carry(old, new) == {
        "b": ("n1", False),
        "c": ("n3", False),
        "a": ("n2", True),
    }
    # A new claim is one old claim's at most: the more alike takes it.
    assert claims.carry(
        [
            claim("x", 1, 1, "The bag was red and open"),
            claim("y", 1, 1, "The bag was red"),
        ],
        [claim("n", 1, 1, "The bag was dark red")],
    ) == {"y": ("n", True)}
    # The paragraph a claim is read off can move between readings: words
    # more alike still are the same claim on another paragraph, and words
    # that would do on the same paragraph are not enough there.
    assert claims.carry(
        [
            claim("p", 5, 1, "The officer took the keys from the ignition"),
            claim("q", 6, 1, "The driver handed over a licence"),
        ],
        [
            claim("n5", 5, 3, "The officer took the keys out of the ignition"),
            claim("n6", 6, 4, "The driver was handed a ticket"),
        ],
    ) == {"p": ("n5", True)}
    assert (
        claims.alike(
            "The driver handed over a licence", "The driver was handed a ticket"
        )
        >= claims.SAME_CLAIM
    )
    assert claims.carry(old, []) == {} and claims.carry([], new) == {}
    assert claims.alike("Mr Vale agreed to a search", "Mr Vale agreed to a search") == 1
    assert claims.alike("The car was towed", "He read him his rights") == 0
    assert claims.alike("", "anything") == 0


def test_nearly_the_same_words_keep_a_decision_without_asking():
    # Most of the words, and no "not", number or name changed.
    assert claims.nearly(
        "The driver handed the keys to Officer Reyes",
        "The driver handed over the keys to Reyes.",
    )
    for old, new in (
        (
            "The driver was handcuffed at the car",
            "The driver was not handcuffed at the car",
        ),
        ("The driver didn't open the door", "The driver did open the door"),
        ("The stop began at 20:24 by the gate", "The stop began at 20:42 by the gate"),
        ("The driver refused twice to step out", "The driver refused to step out"),
        (
            "Officer Reyes handcuffed the driver after the search of the car",
            "Officer Lund handcuffed the driver after the search of the car",
        ),
        ("The bag was red", "A man ran to the harbour wall"),
    ):
        assert not claims.nearly(old, new), old
    # Alike in every longer word, and still not nearly the same: the time.
    assert claims.alike("The stop began at 20:24", "The stop began at 20:42") == 1
    assert claims.same_words("The bag was red.", "the bag was RED")

    def decided(**more):
        return {
            "as": "differs",
            "by": "A",
            "at": "",
            "why": "",
            "app": "agrees",
            **more,
        }

    def carried(old_words, new_words, changed, spot=(1, 1), **more):
        parent = SimpleNamespace(
            claims=[{"id": "n", "page": spot[0], "n": spot[1], "claim": new_words}]
        )
        pending = {
            "claims": [
                {
                    "id": "o",
                    "page": 1,
                    "n": 1,
                    "claim": old_words,
                    "decided": decided(**more),
                }
            ]
        }
        out = comparison._carry_decisions(parent, pending, {"o": ("n", changed)})
        return parent.claims[0]["decided"], out

    first = "The driver handed the keys to the officer"
    near = "The driver handed over the keys to the officer"
    # Nearly the same words on the same paragraph: kept, shown, not asked.
    kept, out = carried(first, near, True)
    assert kept.get("worded") == first and "was" not in kept
    assert (out["kept"], out["nearly"], out["changed"]) == (1, 1, 0)
    told = comparison.decided_json(
        {"decided": kept, "mark": "differs", "app_mark": "agrees"}
    )
    assert told["worded"] == first and told["was"] == "" and not told["moved"]
    # Comparison to Word says the wording it was decided on, and no more.
    from core import comparison_word

    said = comparison_word.decision_words(
        {"decided": kept, "mark": "differs", "app_mark": "agrees"}
    )
    assert f"Decided when the claim read: “{first}”." in said
    assert "not yet looked at again" not in said
    panel = Path(__file__).resolve().parents[1] / "static" / "report-panel.js"
    panel = panel.read_text(encoding="utf-8")
    assert "Compare again read this claim in nearly the same words." in panel
    assert '" on nearly the same words"' in panel
    # The same on another paragraph has no paragraph to vouch for it: asked.
    kept, out = carried(first, near, True, spot=(2, 4))
    assert kept.get("was") == first and "worded" not in kept and out["changed"] == 1
    # A "not" that came or went is asked about, however alike the rest.
    kept, out = carried(
        first, "The driver handed the keys to the officer, not the bag", True
    )
    assert kept.get("was") == first and out["nearly"] == 0
    # Carried again: the likeness is to the wording it was decided on, so
    # small changes cannot add up unseen, and the same words as last time
    # stay quiet.
    kept, out = carried(near, near, False, worded=first)
    assert kept.get("worded") == first and out["nearly"] == 1
    kept, out = carried(
        near, "The driver gave the car keys to an officer there", True, worded=first
    )
    assert kept.get("was") == first and "worded" not in kept
    # Back in the words it was decided on: nothing left to show.
    kept, out = carried(near, first, True, worded=first)
    assert "worded" not in kept and "was" not in kept and out["kept"] == 1
    # One already asked about and not answered is still asked about.
    kept, out = carried(near, near, False, was=first)
    assert kept.get("was") == first and out["changed"] == 1


def test_a_person_decides_a_claim_and_the_marks_follow(
    person, a_case, client, monkeypatch
):
    report, made = a_run(person, a_case, monkeypatch)
    signed_in(client, person)
    act = f"/case/{a_case.pk}/document/{report.pk}/comparison/act"
    told = comparison.as_json(made, report, a_case)
    assert told["decisions"] == {"of": 3, "decided": 0, "otherwise": 0, "again": 0}
    assert [mark["key"] for mark in told["decide_marks"]] == [
        "agrees",
        "differs",
        "officer_says_so",
        "not_found",
    ]
    assert len(told["recording_ids"]) == 3 and told["carried"]["unmatched"] == []
    stay, bag, reyes = (by_words(told)[words] for words in (STAY, BAG, REYES))
    assert stay["decided"] is None and stay["app_mark"] == "agrees"
    assert stay["why_said"]["why"].startswith("Agrees, because Call shows it")
    assert bag["why_said"]["why"].startswith("Differs, because BWC2-1 says otherwise")
    assert reyes["why_said"]["why"].startswith("Not found, because nothing")

    def post(**fields):
        return client.post(act, {"case": str(a_case.pk), **fields})

    # I agree: no mark is given, and the claim takes the app's own.
    got = post(action="decide_claim", claim=stay["id"]).json()
    stay = by_words(got)[STAY]
    assert stay["mark"] == "agrees" and stay["decided"]["as_words"] == "Agrees"
    assert stay["decided"]["by"] == person.shown_name
    assert stay["decided"]["otherwise"] is False and stay["decided"]["moved"] is False
    assert stay["decided"]["day"] and stay["decided"]["when"].endswith(
        str(dt.date.today().year)
    )
    assert got["decisions"] == {"of": 3, "decided": 1, "otherwise": 0, "again": 0}
    # Decided otherwise: the decision is the claim's mark, in the counts and
    # on the shelf, and the app's mark is kept beside it.
    got = post(
        action="decide_claim",
        claim=bag["id"],
        mark="agrees",
        why="  He means the other   bag. ",
    ).json()
    bag = by_words(got)[BAG]
    assert bag["mark"] == "agrees" and bag["app_mark"] == "differs"
    assert bag["mark_words"] == "Agrees" and bag["app_mark_words"] == "Differs"
    assert bag["decided"]["otherwise"] is True
    assert bag["decided"]["why"] == "He means the other bag."
    # What the recordings found is still said as the app found it.
    assert bag["lead"] == "1 recording says otherwise"
    assert bag["why_said"]["why"].startswith("Differs, because")
    assert got["counts"]["agrees"] == 2 and got["counts"]["differs"] == 0
    assert got["decisions"] == {"of": 3, "decided": 2, "otherwise": 1, "again": 0}
    made.refresh_from_db()
    assert made.counts()["agrees"] == 2 and made.counts(app=True)["differs"] == 1
    page = client.get(f"/case/{a_case.pk}?tab=documents").content.decode()
    assert "3 claims: 2 agree, 0 differ, 0 officer says so, 1 not found" in page
    # A mark no claim can be, and a word that is no mark, are refused.
    for mark in ("not_in_report", "not_on_camera", "nonsense"):
        assert (
            post(action="decide_claim", claim=reyes["id"], mark=mark).status_code == 404
        )
    assert post(action="decide_claim", claim="no-such").status_code == 404
    # The app's mark moves after a decision: a person agrees nothing was
    # found, then finds a line and makes it a reading.
    post(action="decide_claim", claim=reyes["id"])
    recording = Comparison.objects.get(pk=made.pk).children.get(
        recording__title="BWC2-2"
    )
    got = post(
        action="add_reading",
        claim=reyes["id"],
        on=str(recording.recording_id),
        at="30",
        says="shows",
        kind="said",
    ).json()
    reyes = by_words(got)[REYES]
    assert reyes["mark"] == "not_found" and reyes["app_mark"] == "agrees"
    assert reyes["decided"]["moved"] is True and reyes["decided"]["otherwise"] is True
    assert reyes["decided"]["then_words"] == "Not found"
    assert got["decisions"]["again"] == 1
    # Still right is the decision made again, as it was, by whoever presses.
    got = post(action="decide_claim", claim=reyes["id"], mark="not_found").json()
    reyes = by_words(got)[REYES]
    assert reyes["decided"]["moved"] is False and reyes["decided"]["otherwise"] is True
    assert got["decisions"]["again"] == 0
    # Undo: the claim is the app's again.
    got = post(action="undecide_claim", claim=bag["id"]).json()
    bag = by_words(got)[BAG]
    assert bag["decided"] is None and bag["mark"] == "differs"
    assert got["counts"]["differs"] == 1
    assert post(action="undecide_claim", claim="no-such").status_code == 404
    # A decision writes no audit row, as a note on a claim writes none.
    assert not Row.objects.filter(event__icontains="decid").exists()
    for row in Row.objects.all():
        assert "other bag" not in json.dumps(row.details)
    # A dismissed claim leaves the count of claims to decide.
    got = post(action="dismiss_claim", claim=stay["id"]).json()
    assert got["decisions"]["of"] == 2 and got["decisions"]["decided"] == 1


def test_compare_again_carries_what_a_person_decided(
    person, a_case, client, monkeypatch
):
    report, made = a_run(person, a_case, monkeypatch)
    signed_in(client, person)
    act = f"/case/{a_case.pk}/document/{report.pk}/comparison/act"

    def post(**fields):
        return client.post(act, {"case": str(a_case.pk), **fields}).json()

    told = comparison.as_json(made, report, a_case)
    stay, bag, reyes = (by_words(told)[words] for words in (STAY, BAG, REYES))
    post(action="decide_claim", claim=stay["id"])
    post(action="decide_claim", claim=bag["id"], mark="agrees", why="The other bag.")
    post(action="decide_claim", claim=reyes["id"], mark="differs", why="He was behind.")
    hand = Comparison.objects.get(pk=made.pk).children.get(recording__title="BWC2-2")
    post(
        action="add_reading",
        claim=stay["id"],
        on=str(hand.recording_id),
        at="10",
        says="shows",
        kind="said",
    )
    made.refresh_from_db()
    lifted = comparison.lift(made)
    assert [one["claim"] for one in lifted["claims"]] == [STAY, BAG, REYES]
    assert len(lifted["readings"]) == 1 and lifted["readings"][0]["at"] == 10.0
    assert lifted["readings"][0]["by"] == person.shown_name
    # Compare again: the passenger claim comes back as it was, the bag claim
    # in other words on its paragraph, where Reyes stood is not read at all,
    # and a claim is new.
    monkeypatch.setattr(
        scene,
        "THE_CLAIMS",
        the_claims(
            (1, 1, STAY),
            (1, 3, "The driver said the bag belonged to another man"),
            (2, 1, "The car was searched"),
        ),
    )
    again = comparison.ask_for(report, a_case, by=person)
    assert again.pk != made.pk and not Comparison.objects.filter(pk=made.pk).exists()
    assert len(again.carried["pending"]["claims"]) == 3
    comparison.compare_for_case(again.pk)
    again.refresh_from_db()
    assert again.state == "done"
    told = comparison.as_json(again, report, a_case)
    words = by_words(told)
    stay = words[STAY]
    assert stay["decided"]["as"] == "agrees" and stay["decided"]["was"] == ""
    assert stay["decided"]["by"] == person.shown_name
    changed = words["The driver said the bag belonged to another man"]
    assert changed["decided"]["as"] == "agrees" and changed["mark"] == "agrees"
    assert changed["app_mark"] == "differs" and changed["decided"]["was"] == BAG
    assert changed["decided"]["why"] == "The other bag."
    assert words["The car was searched"]["decided"] is None
    assert told["decisions"] == {"of": 3, "decided": 2, "otherwise": 1, "again": 1}
    # The reading a person made stands under its claim again, in their name.
    made_by_hand = [one for one in told["findings"] if one.get("by_hand")]
    assert len(made_by_hand) == 1 and made_by_hand[0]["claim_id"] == stay["id"]
    assert made_by_hand[0]["recording"] == "BWC2-2" and made_by_hand[0]["at"] == 10.0
    assert made_by_hand[0]["by_hand"] == person.shown_name
    # Nothing is dropped: the decision whose claim was not read is listed.
    assert told["carried"]["kept"] == 2 and told["carried"]["changed"] == 1
    assert told["carried"]["nearly"] == 0 and stay["decided"]["worded"] == ""
    assert told["carried"]["readings"] == 1
    (left,) = told["carried"]["unmatched"]
    assert left["claim"] == REYES and left["decided"]["as_words"] == "Differs"
    assert left["decided"]["why"] == "He was behind." and (left["page"], left["n"]) == (
        2,
        2,
    )
    run = Row.objects.filter(event="Comparison run", details__whole_case=True).latest(
        "at"
    )
    assert run.details["decisions_carried"] == 2
    assert run.details["decisions_unmatched"] == 1
    # The run's row counts the app's own marks, not the decision carried.
    assert run.details["differs"] == 1 and run.details["agrees"] == 1
    for row in Row.objects.all():
        assert "other bag" not in json.dumps(row.details)
    # Still right: the wording it was decided on is let go.
    got = post(
        action="decide_claim", claim=changed["id"], mark="agrees", why="The other bag."
    )
    assert by_words(got)[changed["claim"]]["decided"]["was"] == ""
    # Compare again once more, and the claim that was not read returns: its
    # decision finds it, having waited.
    monkeypatch.setattr(scene, "THE_CLAIMS", the_claims((1, 1, STAY), (2, 2, REYES)))
    third = comparison.ask_for(report, a_case, by=person)
    assert [one["claim"] for one in third.carried["pending"]["claims"]] == [
        STAY,
        "The driver said the bag belonged to another man",
        REYES,
    ]
    comparison.compare_for_case(third.pk)
    third.refresh_from_db()
    told = comparison.as_json(third, report, a_case)
    reyes = by_words(told)[REYES]
    assert reyes["decided"]["as"] == "differs" and reyes["mark"] == "differs"
    assert reyes["decided"]["why"] == "He was behind."
    (left,) = told["carried"]["unmatched"]
    assert left["claim"] == "The driver said the bag belonged to another man"
    # Read, then dropped by a person.
    assert (
        client.post(
            act, {"case": str(a_case.pk), "action": "drop_carried", "entry": "nope"}
        ).status_code
        == 404
    )
    got = post(action="drop_carried", entry=left["id"])
    assert got["carried"]["unmatched"] == []


def test_a_run_that_fails_hands_on_what_it_was_handed(person, a_case, monkeypatch):
    report, made = a_run(person, a_case, monkeypatch)
    stay = next(one for one in made.claims if one["claim"] == STAY)
    assert comparison.decide_claim(made, stay["id"], "", "", by=person)
    again = comparison.ask_for(report, a_case, by=person)
    pending = again.carried["pending"]
    assert [one["claim"] for one in pending["claims"]] == [STAY]

    def broken(*a, **k):
        raise engine.Problem(engine.ERROR, "down")

    working = engine.complete
    monkeypatch.setattr(engine, "complete", broken)
    comparison.compare_for_case(again.pk)
    again.refresh_from_db()
    assert again.state == "failed" and again.carried == {"pending": pending}
    # The next Compare again takes it up, untouched.
    monkeypatch.setattr(engine, "complete", working)
    third = comparison.ask_for(report, a_case, by=person)
    assert third.carried == {"pending": pending}
    comparison.compare_for_case(third.pk)
    third.refresh_from_db()
    assert third.state == "done"
    stay = next(one for one in third.claims if one["claim"] == STAY)
    assert stay["decided"]["as"] == "agrees" and third.carried["kept"] == 1
    # The decision goes on being carried, and one nobody decided carries nothing.
    fourth = comparison.ask_for(report, a_case, by=person)
    assert [one["claim"] for one in fourth.carried["pending"]["claims"]] == [STAY]
    third.claims = [
        {key: value for key, value in one.items() if key != "decided"}
        for one in third.claims
    ]
    assert comparison.lift(third) == {}


def test_one_recording_alone_is_searched_from_an_empty_square(
    person, a_case, client, monkeypatch
):
    report, made = a_run(person, a_case, monkeypatch)
    signed_in(client, person)
    stay = next(one for one in made.claims if one["claim"] == STAY)
    first = made.children.get(recording__title="BWC2-1")
    other = made.children.get(recording__title="BWC2-2")
    wide = comparison.look_json(made, stay["id"], "vehicle, hands")
    assert {hit["recording"] for hit in wide["hits"]} == {"BWC2-1", "BWC2-2"}
    assert wide["only"] == "" and wide["recordings"] == 3
    got = client.post(
        f"/case/{a_case.pk}/document/{report.pk}/comparison/look",
        {
            "case": str(a_case.pk),
            "claim": stay["id"],
            "words": "vehicle, hands",
            "only": str(first.recording_id),
        },
    ).json()
    assert [hit["recording"] for hit in got["hits"]] == ["BWC2-1"]
    assert got["only"] == "BWC2-1" and got["recordings"] == 1
    assert comparison.look_json(
        made, stay["id"], "hands", only=str(other.recording_id)
    )["hits"]
    # A recording the comparison did not read is no recording to search.
    assert (
        comparison.look_json(made, stay["id"], "hands", only="not-a-recording") is None
    )


def test_comparison_to_word_prints_the_decision_under_its_claim(
    person, a_case, monkeypatch
):
    from core import comparison_word

    report, made = a_run(person, a_case, monkeypatch)
    monkeypatch.setattr(comparison_word, "stills_on", lambda: False)
    plain, _ = scene.word_of(comparison.word(made, "A. Asker"))
    assert "Decided by" not in plain and "A person has decided" not in plain
    by = {one["claim"]: one for one in made.claims}
    comparison.decide_claim(made, by[STAY]["id"], "", "", by=person)
    comparison.decide_claim(made, by[BAG]["id"], "agrees", "The other bag.", by=person)
    made.refresh_from_db()
    made.carried = {
        "unmatched": [
            {
                "id": "x1",
                "page": 2,
                "n": 2,
                "claim": "A claim not read this time",
                "decided": {
                    "as": "differs",
                    "by": "B. Other",
                    "at": "2026-12-01T10:00:00+00:00",
                    "why": "",
                    "app": "agrees",
                },
                "readings": [
                    {"recording": "Call", "at": 5.0, "says": "shows", "by": "x"}
                ],
            }
        ]
    }
    made.save(update_fields=["carried"])
    words, _ = scene.word_of(comparison.word(made, "A. Asker"))
    # The day as the app prints it, by its own time zone: the workstation's
    # own date is a day behind it in the evening, west of Greenwich.
    today = timezone.localdate()
    day = f"{today.day} {today:%B %Y}"
    assert f"Decided by {person.shown_name}, {day}: Agrees." in words
    assert (
        f"Decided by {person.shown_name}, {day}: Agrees (the app marked it Differs). "
        "“The other bag.”"
    ) in words
    assert (
        "A person has decided 2 of the 3 claims, 1 otherwise than the app; the "
        "other 1 carries the app's mark alone."
    ) in words
    # The claim decided otherwise stands under the mark the person gave it.
    assert words.index("Where the recordings agree") < words.index(
        "(the app marked it Differs)"
    )
    assert "Where the recordings say otherwise" not in words
    # And the reading the app's mark rested on is still printed under it, so
    # the page shows what the person decided against.
    assert ", says otherwise. " not in plain
    assert words.index("(the app marked it Differs)") < words.index(
        ", says otherwise. "
    )
    assert "Each claim stands under its mark" in words
    assert (
        "A claim not read this time (page 2, paragraph 2): decided Differs by "
        "B. Other, 1 December 2026, 1 reading a person found"
    ) in words
    assert "\u2014" not in words


def test_the_page_holds_the_marks_to_press_and_the_decision():

    root = Path(__file__).resolve().parents[1]
    script = (root / "static" / "report-panel.js").read_text(encoding="utf-8")
    for words in (
        "data-why='",
        '"why?"',
        "Why the app marked it ",
        "Play the moment: ",
        "I agree: ",
        ">Decide otherwise</button>",
        "the app proposes, you decide",
        "Undo the decision",
        ">Still right</button>",
        "Compare again read this claim in other words.",
        "The app&#39;s mark has changed since this was decided:",
        "data-square='",
        "Search this recording for it",
        "was not there for this claim",
        "Search every recording read",
        "Not yet decided (",
        "Decided otherwise (",
        "To look at again (",
        ' decided"',
        "not read this time",
        ">Drop it</button>",
        "openWhy: openWhy",
    ):
        assert words in script, words
    for action in ("decide_claim", "undecide_claim", "drop_carried"):
        assert f'action: "{action}"' in script
    # Undo stands under a decided mark too (v1.255.0), where I agree stood:
    # one press made the decision and one press there takes it back.
    assert script.count("data-undecide='") == 2
    assert "Take the decision off: the claim is the app&#39;s again" in script
    # The words the glossary keeps for other things stay theirs.
    for words in ("verdict", "Reviewed", "reviewed"):
        assert words not in script, words
    beside = (root / "static" / "comparison-page.js").read_text(encoding="utf-8")
    for words in ("doc-tick", "data-page-go", "panel.openWhy(picked)", "drawMarks"):
        assert words in beside, words
    styles = (root / "static" / "app.css").read_text(encoding="utf-8")
    for rule in (
        ".claim-rows .mark-press.decided",
        ".cams button.sq.otherwise",
        ".cmp-why .decide",
        ".cmp-carried li",
        ".cmp-sheet .doc-tick.decided",
        ".cmp-page-marks .dots i",
        ".cmp-progress progress",
    ):
        assert rule in styles, rule
    page = (root / "templates" / "comparison.html").read_text(encoding="utf-8")
    assert 'id="cmp-page-marks"' in page and "a bar in the margin is a claim" in page

"""v1.277.0: the Status page's top line and the mark on each card.

The drawing is docs/spec/mockups/phase-1-status-page-one-line-and-marks.html
(Phase 1 chapter 14, the Status page). The rules checked here: one line at
the top says "All is well" or names each thing that needs attention, with
the card it is on; a part the office has not added is "not set up" and
never a fault, except the Backup, whose absence is red as the
specification has it; the Pieces card is gone and each optional part's
card carries its own mark; a part that is off says what that costs and
gives one command, and the Fast lane has one command on the page; the page
says "Users" and "Email" and "AI assistant" throughout; and the cards stand
in three groups, the working parts first.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from core import (
    backups,
    engine,
    mail,
    panel,
    panel_pages,
    pieces,
    status_summary,
    uploads,
    whisperx,
)
from core.models import User
from django.urls import reverse
from tests.helpers import signed_in

APP = Path(panel.__file__).resolve().parent.parent
ROOT = APP.parent
PASSWORD = "a-long-enough-password"


@pytest.fixture
def admin(db):
    who = User.objects.create_local_admin("it", PASSWORD)
    who.is_local = True
    who.admin_flag = True
    who.save()
    return who


def page() -> str:
    return (APP / "templates" / "panel" / "status.html").read_text(encoding="utf-8")


def script() -> str:
    return (APP / "static" / "panel-status.js").read_text(encoding="utf-8")


def row(name: str, state: str, cost: str = "") -> dict:
    return {
        "name": name,
        "title": pieces.TITLES[name],
        "state": state,
        "says": "",
        "cost": cost,
        "command": pieces.command(name),
    }


def office(**changed) -> dict:
    """What the page is told in an office with every part added and working."""
    told = {
        "pieces": [row(name, pieces.ON) for name in pieces.PIECES],
        "services": [
            {
                "name": "app",
                "title": "The app",
                "state": "healthy",
                "says": "answering",
            },
            {
                "name": "whisperx",
                "title": "Transcription service",
                "state": "healthy",
                "says": "answering",
            },
        ],
        "service": {
            "up": True,
            "recognisers": {"whisper": True, "qwen3-asr": True},
            "diarizers": {"nemotron": True},
        },
        "fast_lane": {"configured": True, "up": True},
        "assistant": {"state": "reachable", "says": "reachable, model m"},
        "engine": {"tone": "plain"},
        "backup": {"colour": "plain", "says": "last Snapshot Mon 02:10", "short": ""},
        "email": {"colour": "plain", "says": "nothing sent yet", "without_email": 0},
        "storage": {"free": "1,204 GB", "colour": "plain", "floor": "200 GB"},
        "directory": {"on": True, "reachable": True, "says": "reachable"},
    }
    told.update(changed)
    return told


def with_piece(told: dict, name: str, state: str, cost: str = "") -> dict:
    told["pieces"] = [
        row(name, state, cost) if one["name"] == name else one for one in told["pieces"]
    ]
    return told


def test_all_is_well_when_every_part_added_is_working():
    said = status_summary.of(office())
    assert said["heading"] == "All is well"
    assert said["says"] == "Every part that is set up is working."
    assert said["tone"] == "ok"
    assert said["faults"] == [] and said["not_set_up"] == [] and said["off"] == {}
    assert said["marks"] == {
        card: {"word": "on", "tone": "ok"} for card in status_summary.PIECE_OF
    }


def test_a_part_not_added_is_not_a_fault():
    told = office(
        fast_lane={"configured": False},
        assistant={"state": "off", "says": "off; no engine is configured"},
        directory={"on": False},
        email={"colour": "plain", "says": "not configured", "without_email": 3},
    )
    with_piece(told, "fast-lane", pieces.OFF, "Recordings wait their turn.")
    with_piece(told, "engine", pieces.OFF)
    with_piece(told, "directory", pieces.OFF, "Local admins only.")
    with_piece(told, "mail", pieces.OFF, "No mail relay is named.")
    said = status_summary.of(told)
    assert said["heading"] == "All is well" and said["faults"] == []
    assert [one["title"] for one in said["not_set_up"]] == [
        "Fast lane",
        "AI assistant",
        "Directory",
        "Email",
    ]
    for card in ("fast", "assistant", "directory", "email"):
        assert said["marks"][card] == {"word": "off", "tone": ""}, card
    # What being without it costs, and the one command in the one shape.
    assert said["off"]["fast"] == {
        "says": "Recordings wait their turn.",
        "command": "./transcribe add fast-lane",
        "tone": "",
    }
    assert said["off"]["directory"]["command"] == "./transcribe add directory"
    assert said["off"]["email"]["command"] == "./transcribe add mail"
    # With no engine the card's own sentences say it and give the command;
    # the line adds only whether the card has room for the Local engine.
    assert said["off"]["assistant"] == {"says": "", "command": "", "tone": ""}
    with_piece(told, "engine", pieces.OFF, "The card has room for the Local engine.")
    assert status_summary.of(told)["off"]["assistant"] == {
        "says": "The card has room for the Local engine.",
        "command": "",
        "tone": "",
    }


def test_an_engine_address_without_its_token_is_said():
    told = office(
        assistant={"state": "off", "says": "off; no engine token yet", "no_token": True}
    )
    with_piece(told, "engine", pieces.OFF)
    said = status_summary.of(told)
    assert said["off"]["assistant"]["says"] == (
        "An engine's address is named, but no token for it yet."
    )


def test_no_card_at_all():
    told = office(
        service={"up": False, "installed": False, "says": "not installed"},
        fast_lane={"configured": False},
    )
    told["services"][1]["state"] = "not installed"
    with_piece(told, "transcription", pieces.NOT_INSTALLED, "No card yet.")
    with_piece(told, "fast-lane", pieces.NOT_INSTALLED, "Needs the service first.")
    said = status_summary.of(told)
    assert said["faults"] == []
    assert said["marks"]["service"] == {"word": "not installed", "tone": ""}
    assert said["marks"]["fast"] == {"word": "not installed", "tone": ""}
    assert said["off"]["service"]["command"] == "./transcribe add transcription"
    # The Fast lane's command would be refused, so its card gives none.
    assert said["off"]["fast"] == {
        "says": "Needs the service first.",
        "command": "",
        "tone": "",
    }
    assert [one["card"] for one in said["not_set_up"]] == ["service", "fast"]


def test_the_backup_is_the_one_part_whose_absence_is_a_fault():
    told = office(
        backup={
            "colour": "red",
            "says": "off: no Backup target is named, so nothing is backed up",
            "short": "off, so nothing is backed up",
            "drill": "",
        }
    )
    with_piece(told, "backup", pieces.OFF, "No Backup target is named.")
    said = status_summary.of(told)
    assert said["heading"] == "1 thing needs attention" and said["tone"] == "danger"
    assert said["faults"] == [
        {
            "card": "backup",
            "title": "Backup",
            "says": "off, so nothing is backed up",
            "tone": "red",
        }
    ]
    assert said["not_set_up"] == []
    assert said["marks"]["backup"] == {"word": "off", "tone": "danger"}
    assert said["off"]["backup"] == {
        "says": "No Backup target is named.",
        "command": "./transcribe add backup",
        "tone": "danger",
    }


def test_three_things_wrong_are_each_named_with_their_card():
    told = office(
        service={
            "up": True,
            "recognisers": {"whisper": True, "qwen3-asr": False},
            "diarizers": {"nemotron": True},
        },
        directory={"on": True, "reachable": False, "says": "timed out"},
        backup={
            "colour": "red",
            "says": "failed Mon 02:10 (the target could not be reached)",
            "short": "the last one failed, Mon 02:10",
        },
    )
    said = status_summary.of(told)
    assert said["heading"] == "3 things need attention"
    assert [(one["card"], one["says"]) for one in said["faults"]] == [
        ("service", "Qwen3-ASR is not answering, so uploads wait"),
        ("directory", "it cannot be reached"),
        ("backup", "the last one failed, Mon 02:10"),
    ]
    # The service answers and one model does not: its card needs attention.
    assert said["marks"]["service"] == {"word": "needs attention", "tone": "danger"}
    assert said["marks"]["directory"] == {"word": "not answering", "tone": "danger"}
    assert said["marks"]["backup"] == {"word": "needs attention", "tone": "danger"}
    assert said["marks"]["fast"] == {"word": "on", "tone": "ok"}


def test_the_model_that_writes_uploads_is_the_one_whose_silence_counts():
    # ADR 0035 (v1.320.0): the page says which model the Panel's Recogniser
    # for uploads row holds, and only that one's silence holds uploads up.
    cohere = {"key": "cohere-transcribe", "name": "Cohere Transcribe"}

    def service(qwen: bool, other: bool) -> dict:
        return {
            "up": True,
            "recognisers": {
                "whisper": True,
                "qwen3-asr": qwen,
                "cohere-transcribe": other,
            },
            "diarizers": {"nemotron": True},
        }

    well = status_summary.of(
        office(service=service(False, True), upload_recogniser=cohere)
    )
    assert well["heading"] == "All is well" and not well["faults"]
    silent = status_summary.of(
        office(service=service(True, False), upload_recogniser=cohere)
    )
    assert [(one["card"], one["says"]) for one in silent["faults"]] == [
        ("service", "Cohere Transcribe is not answering, so uploads wait"),
    ]
    # Set back to Qwen3-ASR, it is Qwen3-ASR's silence that counts again.
    back = status_summary.of(
        office(
            service=service(False, True),
            upload_recogniser={"key": "qwen3-asr", "name": "Qwen3-ASR"},
        )
    )
    assert back["faults"][0]["says"] == "Qwen3-ASR is not answering, so uploads wait"
    # v1.320.1: while the row holds Cohere Transcribe, Qwen3-ASR still writes
    # an upload sent with Translate to English and no language chosen, so
    # its silence holds those up and is said, in its own words.
    also = {"key": "qwen3-asr", "name": "Qwen3-ASR", "container": "recogniser"}
    partly = status_summary.of(
        office(
            service=service(False, True),
            upload_recogniser=cohere,
            translate_recogniser=also,
        )
    )
    assert [(one["card"], one["says"]) for one in partly["faults"]] == [
        (
            "service",
            "Qwen3-ASR is not answering, so uploads sent with Translate to "
            "English and no language chosen wait",
        ),
    ]
    both = status_summary.of(
        office(
            service=service(True, True),
            upload_recogniser=cohere,
            translate_recogniser=also,
        )
    )
    assert both["heading"] == "All is well" and not both["faults"]


def test_a_silent_service_is_counted_once():
    told = office(service={"up": False, "says": "timed out"})
    told["services"][1].update(state="unreachable", says="it did not answer in time")
    said = status_summary.of(told)
    assert [(one["card"], one["says"]) for one in said["faults"]] == [
        ("service", "it does not answer, so uploads wait")
    ]
    assert said["marks"]["service"] == {"word": "not answering", "tone": "danger"}
    # Another program that does not answer is named under Services.
    told = office()
    told["services"].append(
        {
            "name": "tusd",
            "title": "Upload receiver",
            "state": "unreachable",
            "says": "its name was not found on the network",
        }
    )
    said = status_summary.of(told)
    assert said["faults"] == [
        {
            "card": "services",
            "title": "Services",
            "says": "Upload receiver, its name was not found on the network",
            "tone": "red",
        }
    ]


def test_amber_things_are_counted_and_the_line_is_amber():
    told = office(
        storage={"free": "350 GB", "colour": "amber", "floor": "200 GB"},
        engine={"tone": "amber"},
        backup={
            "colour": "amber",
            "says": "no Snapshot yet; the first runs Tue 02:00",
            "short": "none has run yet; the first runs Tue 02:00",
        },
        fast_lane={"configured": True, "up": False},
        email={"colour": "red", "says": "last failure Mon 09:00", "without_email": 0},
        assistant={"state": "unreachable", "says": "unreachable since 10:42"},
    )
    said = status_summary.of(told)
    by_card = {one["card"]: one for one in said["faults"]}
    assert by_card["storage"]["says"] == "350 GB free, close to the floor of 200 GB"
    assert by_card["storage"]["tone"] == "amber"
    assert by_card["backup"]["tone"] == "amber"
    assert by_card["fast"]["says"] == "it does not answer"
    assert by_card["email"]["says"] == "the last message could not be sent"
    assert by_card["assistant"]["says"] == "unreachable since 10:42"
    assert said["marks"]["backup"] == {"word": "needs attention", "tone": "warn"}
    assert said["marks"]["email"] == {"word": "needs attention", "tone": "danger"}
    assert said["marks"]["assistant"] == {"word": "not answering", "tone": "danger"}
    assert said["tone"] == "danger"
    # Amber alone makes the line amber, and the model left running is said.
    only = status_summary.of(office(engine={"tone": "amber"}))
    assert only["tone"] == "warn" and only["heading"] == "1 thing needs attention"
    assert only["faults"][0]["says"] == (
        "the office's own model is still running, and nothing uses it"
    )
    assert only["marks"]["assistant"] == {"word": "needs attention", "tone": "warn"}
    red = status_summary.of(
        office(storage={"free": "150 GB", "colour": "red", "floor": "200 GB"})
    )
    assert red["faults"][0]["says"] == "150 GB free, under the floor of 200 GB"


@pytest.mark.django_db
def test_the_page_is_told_the_summary(admin, client, monkeypatch, settings):
    # An office with no card, no engine, no directory, no mail and no backup.
    settings.LDAP_ENABLED = False
    monkeypatch.setenv("LDAP_ENABLED", "false")
    monkeypatch.setenv("COMPOSE_PROFILES", "")
    monkeypatch.delenv("CARD_MEMORY_GB", raising=False)
    monkeypatch.setattr(whisperx, "is_alive", lambda lane="": False)
    monkeypatch.setattr(backups, "is_on", lambda: False)
    monkeypatch.setattr(mail, "configured", lambda: False)
    monkeypatch.setattr(engine, "configured", lambda: False)
    # No engine address at all, whatever a test before this one left named.
    monkeypatch.setattr(engine, "address", lambda: "")
    # The programs and the disk are well, which a test's own machine is not.
    monkeypatch.setattr(
        panel_pages,
        "_services",
        lambda: [
            {"name": "app", "title": "The app", "state": "healthy", "says": "here"}
        ],
    )
    monkeypatch.setattr(uploads, "free_disk_bytes", lambda: 10**13)
    signed_in(client, admin)
    told = client.get(reverse("panel-status-lines")).json()
    said = told["summary"]
    assert said["heading"] == "1 thing needs attention"
    assert [one["card"] for one in said["faults"]] == ["backup"]
    assert said["faults"][0]["says"] == "off, so nothing is backed up"
    assert [one["title"] for one in said["not_set_up"]] == [
        "Transcription service",
        "Fast lane",
        "AI assistant",
        "Directory",
        "Email",
    ]
    assert said["off"]["service"] == {
        "says": "This server has no graphics card for it yet, so recordings "
        "uploaded wait.",
        "command": "./transcribe add transcription",
        "tone": "",
    }
    assert said["off"]["backup"]["says"] == (
        "No Backup target is named, so nothing is backed up."
    )
    assert said["off"]["email"]["says"] == (
        "No mail relay is named, so no message is sent."
    )
    assert said["off"]["directory"]["says"] == (
        "Local admins only: nobody signs in through a directory."
    )
    assert said["off"]["assistant"]["says"] == (
        "The Local engine needs a card of 72 GB or a second card of 48 GB; an "
        "engine the office already runs on the LAN needs no card."
    )
    # The environment's name is no longer on the page.
    assert "BACKUP_TARGET" not in told["backup"]["says"]
    # With a card that has room, the Fast lane's line says so.
    monkeypatch.setenv("COMPOSE_PROFILES", "transcription")
    monkeypatch.setenv("CARD_MEMORY_GB", "48")
    monkeypatch.setattr(whisperx, "fast_lane_configured", lambda: False)
    said = client.get(reverse("panel-status-lines")).json()["summary"]
    assert said["off"]["fast"] == {
        "says": "Recordings made in the app wait their turn behind uploads. "
        "The card has room for it.",
        "command": "./transcribe add fast-lane",
        "tone": "",
    }
    assert said["marks"]["service"] == {"word": "not answering", "tone": "danger"}


@pytest.mark.django_db
def test_the_backup_line_has_its_few_words(monkeypatch):
    monkeypatch.setattr(backups, "is_on", lambda: False)
    line = backups.status_for_the_panel()
    assert line["colour"] == "red" and line["short"] == "off, so nothing is backed up"
    monkeypatch.setattr(backups, "is_on", lambda: True)
    line = backups.status_for_the_panel()
    assert line["colour"] == "amber"
    assert line["short"].startswith("none has run yet; the first runs ")


def test_the_page_has_one_line_three_groups_and_no_pieces_card():
    text = page()
    assert '<div id="status-top" class="status-top">' in text
    assert "<h2>Pieces</h2>" not in text and 'id="pieces"' not in text
    groups = ["Doing the work", "Set up for this office", "For reference"]
    assert [
        line.split(">")[1].split("<")[0]
        for line in text.splitlines()
        if 'class="status-group"' in line
    ] == groups
    # The cards in their order, each a place a jump can land on.
    order = [
        "st-service",
        "st-fast",
        "st-assistant",
        "st-storage",
        "st-directory",
        "st-email",
        "st-backup",
        # The Model scan's card (v1.302.0), hidden where no models are kept.
        "st-models",
        "st-services",
    ]
    assert [
        line.split('id="')[1].split('"')[0]
        for line in text.splitlines()
        if '<div class="card" id="st-' in line
    ] == order
    assert text.index("<h2>Versions</h2>") < text.index("<h2>Audit log</h2>")
    assert '<div class="card-stack">' in text
    # A mark, a line for when the part is off, and the readings it replaces.
    for card in status_summary.PIECE_OF:
        assert f'<span id="mark-{card}" class="pill" hidden></span>' in text, card
        assert f'<p id="off-{card}" class="small" hidden></p>' in text, card
        assert f'<div id="live-{card}">' in text, card
        assert f'id="st-{card}"' in text, card
    for card in status_summary.TITLES:
        assert f'id="st-{card}"' in text, card
        assert f"<h2>{status_summary.TITLES[card]}</h2>" in text, card


def test_one_fast_lane_command_and_one_name_for_each_thing():
    text, drawn = page(), script()
    for gone in ("fast-lane on", "Turned on at install"):
        assert gone not in " ".join(text.split()), gone
        assert gone not in drawn, gone
    assert pieces.command("fast-lane") == "./transcribe add fast-lane"
    # The script still takes both, so nothing an office types stops working.
    tool = (ROOT / "transcribe").read_text(encoding="utf-8")
    assert "./transcribe fast-lane on|off" in tool
    # "Users", and a way to them.
    assert '"Users without an email address: "' in drawn
    assert "People without" not in drawn
    assert (
        '<a id="email-without" href="{% url \'panel-users\' %}?show=no-email"></a>'
        in text
    )
    # The Pieces card's "Engine" and "Mail" are not page words any more.
    assert "state.pieces" not in drawn
    assert ">Engine<" not in text and ">Mail<" not in text


def test_the_script_prints_what_it_is_told():
    drawn = script()
    assert "if (state.summary) { summarise(state.summary); }" in drawn
    assert '"<a href=\'#st-" + escape(one.card) + "\'>"' in drawn
    assert '" To add it, on the server: <code>" + escape(off.command) + "</code>"' in (
        drawn
    )
    # Written again only when its words change, so a jump is not lost.
    assert "if (html !== topDrawn) {" in drawn
    css = (APP / "static" / "app.css").read_text(encoding="utf-8")
    for rule in (
        ".notice.ok { border-left-color: var(--ok); }",
        ".card-head { display: flex;",
        ".card-stack { display: grid;",
        ".card:target { outline: 2px solid var(--accent);",
        ".status-group {",
    ):
        assert rule in css, rule


@pytest.mark.django_db
def test_the_users_link_opens_the_filter(admin, client):
    signed_in(client, admin)
    answer = client.get(reverse("panel-users") + "?show=no-email")
    assert answer.status_code == 200
    assert answer.context["show"] == "no-email"


def test_the_documents_say_the_same():
    spec = (ROOT / "docs" / "spec" / "SPEC-PHASE-1.md").read_text(encoding="utf-8")
    chapter = spec.split("## 14. Admin panel", 1)[1].split("\n## 15. ", 1)[0]
    assert "phase-1-status-page-one-line-and-marks.html" in chapter
    assert "**The top line.**" in chapter
    assert (
        ROOT / "docs/spec/mockups/phase-1-status-page-one-line-and-marks.html"
    ).is_file()
    guide = (ROOT / "docs" / "admin-guide.md").read_text(encoding="utf-8")
    assert "**The top line**" in guide
    assert "**Pieces**:" not in guide
    glossary = (ROOT / "CONTEXT.md").read_text(encoding="utf-8")
    entry = glossary.split("**Piece**:", 1)[1].split("\n\n", 1)[0]
    assert "the mark on its own card of the Status page" in entry

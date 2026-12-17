"""v1.291.0: room before upload.

The drawing is docs/spec/mockups/phase-2-room-before-upload.html (Phase 2,
"Room: the per-user quota"). What would be expensive to get wrong: that a
Raise of a person's own is offered only where the rule allows it (the switch,
the server's room to spare, one at a time, not again until they are back
under the usual figure) and is the same Raise in every other way; that files
which would go over a space are refused before a Batch or a Recording is
made, with the figures the page needs to show the choices; that a file going
into somebody else's Case is counted against that owner; that a Raise's last
week says so; and that the list of what is using a space adds up.
"""

from __future__ import annotations

import json
from datetime import timedelta
from pathlib import Path

import pytest
from core import (
    audit,
    cases,
    panel,
    quota_raises,
    room,
    settings_store,
    sharing,
    uploads,
    whisperx,
)
from core.cases import Case
from core.models import User
from core.recordings import Batch, MediaState, Recording, Refusal
from django.urls import reverse
from django.utils import timezone
from tests.helpers import signed_in

APP = Path(panel.__file__).resolve().parent.parent
ROOT = APP.parent
PASSWORD = "a-long-enough-password"
GB = settings_store.GB
LABEL = "Raise my space to 100 GB for 30 days"


def colleague(username: str, name: str) -> User:
    person = User.objects.create_local_admin(username, PASSWORD)
    person.is_local = False
    person.display_name = name
    person.last_sign_in = timezone.now()
    person.save()
    return person


@pytest.fixture
def person(db):
    return colleague("pat", "Pat Okonkwo")


@pytest.fixture
def owner(db):
    return colleague("ana", "Ana Ruiz")


@pytest.fixture
def admin(db):
    return User.objects.create_local_admin("the-admin", PASSWORD)


@pytest.fixture(autouse=True)
def a_roomy_server(db, monkeypatch):
    """The runner's own disk is never the question: a terabyte free."""
    settings_store.set_to("default_quota_gb", 50)
    settings_store.set_to("minimum_free_disk_gb", 200)
    monkeypatch.setattr(uploads, "free_disk_bytes", lambda: 1000 * GB)
    monkeypatch.setattr(whisperx, "is_alive", lambda *args, **kwargs: True)


def stored(monkeypatch, figures):
    """What each person has stored, in GB, by username; 0 for anybody else."""
    monkeypatch.setattr(
        uploads, "used_bytes", lambda user: int(figures.get(user.username, 0) * GB)
    )


# The rule of a Raise of one's own ---------------------------------------------------


def test_the_three_settings_stand_under_space():
    known = settings_store.DEFINITIONS
    assert known["own_raise_on"].kind == settings_store.TOGGLE
    assert known["own_raise_on"].default is True
    assert (known["own_raise_gb"].default, known["own_raise_gb"].unit) == (100, "GB")
    days = known["own_raise_days"]
    assert (days.default, days.unit) == (30, "days")
    assert known["own_raise_gb"].needs == "own_raise_on"
    assert known["own_raise_days"].needs == "own_raise_on"
    keys = [one.key for one in settings_store.page_settings(settings_store.LIMITS)]
    space = keys[keys.index("default_quota_gb") :]
    assert space == [
        "default_quota_gb",
        "temporary_quota_days",
        "own_raise_on",
        "own_raise_gb",
        "own_raise_days",
        "minimum_free_disk_gb",
    ]


def test_offered_with_its_words_while_the_server_has_room(person, monkeypatch):
    stored(monkeypatch, {"pat": 41})
    offer = quota_raises.own_offer(person)
    assert offer["shown"] and offer["offered"] and offer["why"] == ""
    assert offer["label"] == LABEL
    assert offer["words"].startswith("Your space becomes 100 GB until ")
    assert "remove the cases and recordings you no longer need" in offer["words"]
    assert "Nothing is ever deleted for you" in offer["words"]
    assert offer["words"].endswith("until you are back under 50 GB.")


def test_never_shown_where_it_could_not_apply(person, monkeypatch):
    stored(monkeypatch, {"pat": 41})
    settings_store.set_to("own_raise_on", False)
    assert not quota_raises.own_offer(person)["shown"]
    with pytest.raises(quota_raises.NotOffered):
        quota_raises.raise_own(person)
    settings_store.set_to("own_raise_on", True)
    # A usual space already as large as the figure: there is nothing to give.
    person.quota_gb = 100
    person.save()
    assert not quota_raises.own_offer(person)["shown"]


def test_greyed_with_its_reason_while_the_server_is_short(person, monkeypatch):
    stored(monkeypatch, {"pat": 41})
    # A Raise adds 50 GB; twice that must be free above the 200 GB floor.
    monkeypatch.setattr(uploads, "free_disk_bytes", lambda: 299 * GB)
    offer = quota_raises.own_offer(person)
    assert offer["shown"] and not offer["offered"]
    short = "Not offered at the moment: the server itself is short of room."
    assert offer["why"] == short
    with pytest.raises(quota_raises.NotOffered):
        quota_raises.raise_own(person)
    monkeypatch.setattr(uploads, "free_disk_bytes", lambda: 300 * GB)
    assert quota_raises.own_offer(person)["offered"]


def test_space_already_promised_is_counted(person, owner, admin, monkeypatch):
    stored(monkeypatch, {"pat": 41, "ana": 60})
    # Ana's Raise to 100 GB with 60 GB stored has 40 GB promised and unused.
    quota_raises.raise_for(owner, 100, 45, "", by=admin)
    assert quota_raises.promised_bytes() == 40 * GB
    monkeypatch.setattr(uploads, "free_disk_bytes", lambda: 339 * GB)
    assert not quota_raises.own_offer(person)["offered"]
    monkeypatch.setattr(uploads, "free_disk_bytes", lambda: 340 * GB)
    assert quota_raises.own_offer(person)["offered"]


def test_the_raise_is_one_like_any_other_and_one_at_a_time(person, monkeypatch):
    stored(monkeypatch, {"pat": 41})
    made = quota_raises.raise_own(person)
    assert (made.gigabytes, made.days) == (100, 30)
    assert made.raised_by_id == person.pk and made.running
    assert uploads.quota_bytes(person) == 100 * GB
    row = audit.Row.objects.filter(event="temporary quota raised").latest("at")
    assert row.details["by_themselves"] is True
    assert quota_raises.row_for(person)["by"] == "themselves"
    assert quota_raises.notice(person).startswith("Your space is 100 GB until ")
    # While it runs: greyed, with the reason.
    offer = quota_raises.own_offer(person)
    assert offer["shown"] and not offer["offered"]
    assert offer["why"].startswith("Your space is already raised to 100 GB until ")
    with pytest.raises(quota_raises.NotOffered):
        quota_raises.raise_own(person)
    # It ran out with 70 GB stored: not again until they are back under 50 GB.
    stored(monkeypatch, {"pat": 70})
    made.ends = timezone.now() - timedelta(minutes=1)
    made.save(update_fields=["ends"])
    offer = quota_raises.own_offer(person)
    assert not offer["offered"]
    assert offer["why"] == (
        "Your last raise has ended. You can raise your space again once your "
        "recordings are under 50 GB."
    )
    # Back under the usual figure, the hourly pass closes it and it is offered again.
    stored(monkeypatch, {"pat": 40})
    quota_raises.sweep()
    assert quota_raises.own_offer(person)["offered"]


def test_an_admins_raise_row_keeps_its_words(person, admin, monkeypatch):
    stored(monkeypatch, {"pat": 41})
    quota_raises.raise_for(person, 120, 45, "Discovery", by=admin)
    row = audit.Row.objects.filter(event="temporary quota raised").latest("at")
    assert "by_themselves" not in row.details
    assert quota_raises.row_for(person)["by"] == "the-admin"


def test_the_last_week_of_a_raise_says_what_has_to_go(person, monkeypatch):
    stored(monkeypatch, {"pat": 41})
    made = quota_raises.raise_own(person)
    stored(monkeypatch, {"pat": 79.3})
    assert quota_raises.ending(person) is None
    made.ends = timezone.now() + timedelta(days=6, hours=20)
    made.save(update_fields=["ends"])
    words = quota_raises.ending(person)
    assert words.startswith("Your space goes back to 50 GB on ")
    assert ", in 7 days. You have 79.3 GB stored, so about 29.3 GB needs to go" in words
    assert "Nothing is deleted for you" in words
    said = room.lines(person)
    assert said["ending"] == words and said["notice"] is None
    # With the storage under the usual figure there is nothing to remind of.
    stored(monkeypatch, {"pat": 48})
    assert quota_raises.ending(person) is None
    assert room.lines(person)["notice"].startswith("Your space is 100 GB until ")


# What the pages are given ------------------------------------------------------------


def test_the_amber_line_carries_the_choices_from_80_per_cent(person, monkeypatch):
    stored(monkeypatch, {"pat": 30})
    said = room.lines(person)
    assert said["warning"] is None and said["offer"] is None
    stored(monkeypatch, {"pat": 41})
    said = room.lines(person)
    assert said["warning"].startswith("Your recordings use 41 GB of your 50 GB")
    assert said["offer"]["offered"]


def test_a_shared_cases_room_is_its_owners(person, owner, monkeypatch):
    settings_store.set_to("folder_management", True)
    settings_store.set_to("sharing", True)
    stored(monkeypatch, {"pat": 41, "ana": 47})
    own = Case.objects.create(owner=person, name="Harbour Street stop")
    theirs = Case.objects.create(owner=owner, name="Ramirez")
    sharing.grant(theirs, person, actor=owner)
    data = room.page_data(person, cases.cases_for(person))
    assert data["mine"] == {"used": 41 * GB, "quota": 50 * GB}
    assert str(own.pk) not in data["cases"]
    assert data["cases"] == {str(theirs.pk): str(owner.pk)}
    assert data["others"] == {str(owner.pk): {"name": "Ana Ruiz", "room": 3 * GB}}
    assert data["near"] == uploads.QUOTA_WARNING_SHARE
    assert data["raise"]["offered"]
    assert data["urls"] == {"raise": "/space/raise", "using": "/space/using"}


def submit(client, files, batch=None):
    return client.post(
        reverse("submit"),
        data=json.dumps({"files": files, "batch": batch or {}}),
        content_type="application/json",
    )


def test_files_over_the_space_are_refused_before_anything_is_made(
    person, client, monkeypatch
):
    stored(monkeypatch, {"pat": 41})
    signed_in(client, person)
    files = [
        {"name": "one.mp4", "size": 5 * GB},
        {"name": "two.mp4", "size": 5 * GB},
    ]
    answer = submit(client, files)
    assert answer.status_code == 409
    body = answer.json()
    assert body["reason_class"] == Refusal.QUOTA_EXCEEDED
    assert body["error"].startswith(
        "This batch would go over your storage space (51 GB of 50 GB)."
    )
    assert body["room"]["mine"] == {"used": 41 * GB, "quota": 50 * GB}
    assert body["room"]["raise"]["offered"]
    assert not Batch.objects.exists() and not Recording.objects.exists()
    row = audit.Row.objects.get(event="quota refused an upload")
    assert row.details["before_the_batch"] is True and row.details["files"] == 2
    # After a Raise of their own the same files are taken.
    quota_raises.raise_own(person)
    answer = submit(client, files)
    assert answer.status_code == 200, answer.content
    assert Recording.objects.count() == 2
    assert all(
        one.media_state == MediaState.UPLOADING for one in Recording.objects.all()
    )


def test_a_file_into_somebody_elses_case_counts_against_them(
    person, owner, client, monkeypatch
):
    settings_store.set_to("folder_management", True)
    settings_store.set_to("sharing", True)
    stored(monkeypatch, {"pat": 0, "ana": 47})
    theirs = Case.objects.create(owner=owner, name="Ramirez")
    sharing.grant(theirs, person, actor=owner)
    signed_in(client, person)
    answer = submit(
        client, [{"name": "one.mp4", "size": 5 * GB}], {"case": str(theirs.pk)}
    )
    assert answer.status_code == 409
    assert "Ana Ruiz's storage space" in answer.json()["error"]
    assert not Batch.objects.exists()
    # A file that fits in the owner's space is taken, into the case.
    answer = submit(
        client, [{"name": "one.mp4", "size": 2 * GB}], {"case": str(theirs.pk)}
    )
    assert answer.status_code == 200, answer.content
    assert Recording.objects.get().case_id == theirs.pk


def test_a_raise_from_the_upload_page_answers_with_the_new_figures(
    person, client, monkeypatch
):
    stored(monkeypatch, {"pat": 41})
    signed_in(client, person)
    answer = client.post(reverse("room-raise"), HTTP_ACCEPT="application/json")
    assert answer.status_code == 200
    fresh = answer.json()["room"]
    assert fresh["mine"]["quota"] == 100 * GB
    assert fresh["notice"].startswith("Your space is 100 GB until ")
    assert not fresh["raise"]["offered"]
    # Asked again, it is refused with the reason, and nothing changes.
    again = client.post(reverse("room-raise"), HTTP_ACCEPT="application/json")
    assert again.status_code == 409
    assert again.json()["error"].startswith("Your space is already raised to 100 GB")
    assert quota_raises.QuotaRaise.objects.count() == 1


def test_a_raise_from_the_amber_line_goes_back_to_its_page(person, client, monkeypatch):
    stored(monkeypatch, {"pat": 41})
    signed_in(client, person)
    answer = client.post(reverse("room-raise"), {"next": "/bulk"})
    assert answer.status_code == 302 and answer["Location"] == "/bulk"
    assert uploads.quota_bytes(person) == 100 * GB
    # Never to an address outside the app.
    answer = client.post(reverse("room-raise"), {"next": "https://elsewhere.example/"})
    assert answer.status_code == 302 and answer["Location"] == reverse("home")
    assert client.get(reverse("room-raise")).status_code == 405


def test_the_pages_carry_the_line_the_card_place_and_the_figures(
    person, client, monkeypatch
):
    settings_store.set_to("folder_management", True)
    Case.objects.create(owner=person, name="Harbour Street stop")
    stored(monkeypatch, {"pat": 41})
    signed_in(client, person)
    for name in ("home", "upload", "bulk"):
        page = client.get(reverse(name)).content.decode()
        assert 'id="room-top"' in page, name
        assert "Your recordings use 41 GB of your 50 GB" in page, name
        assert f'<button type="submit" class="btn small">{LABEL}</button>' in page, name
        assert 'data-confirm-ok="Raise my space"' in page, name
        assert "remove the cases and recordings you no longer need" in page, name
        assert 'data-room-using="/space/using"' in page, name
        assert "room.js" in page, name
    for name in ("upload", "bulk"):
        page = client.get(reverse(name)).content.decode()
        assert '<div id="room" class="room-mount" aria-live="polite"></div>' in page
        assert '<script id="room-data" type="application/json">' in page
    # With room to spare the pages say nothing about space at all.
    stored(monkeypatch, {"pat": 10})
    page = client.get(reverse("home")).content.decode()
    assert 'id="room-top"' not in page and LABEL not in page
    assert '<p class="notice" id="room-notice" hidden></p>' in page


def test_a_server_short_of_room_greys_the_choice_on_the_page(
    person, client, monkeypatch
):
    stored(monkeypatch, {"pat": 41})
    monkeypatch.setattr(uploads, "free_disk_bytes", lambda: 250 * GB)
    signed_in(client, person)
    page = client.get(reverse("home")).content.decode()
    assert f'<button type="button" class="btn small" disabled>{LABEL}</button>' in page
    assert "the server itself is short of room" in page
    assert 'action="/space/raise"' not in page


def test_the_last_week_stands_in_amber_on_home(person, client, monkeypatch):
    stored(monkeypatch, {"pat": 41})
    made = quota_raises.raise_own(person)
    made.ends = timezone.now() + timedelta(days=3)
    made.save(update_fields=["ends"])
    stored(monkeypatch, {"pat": 79.3})
    signed_in(client, person)
    page = client.get(reverse("home")).content.decode()
    assert 'id="room-ending"' in page
    assert "Your space goes back to 50 GB on " in page
    assert "Your space is 100 GB until" not in page


def test_what_is_using_the_space_adds_up(person, client):
    settings_store.set_to("folder_management", True)
    harbour = Case.objects.create(owner=person, name="Harbour Street stop")
    quarry = Case.objects.create(owner=person, name="Quarry Road calls")
    binned = Case.objects.create(
        owner=person, name="Old matter", deleted_on=timezone.localdate()
    )
    batch = Batch.objects.create(user=person)

    def kept(case, gigabytes):
        return Recording.objects.create(
            batch=batch,
            user=person,
            case=case,
            title="a recording",
            original_filename="a.mp4",
            media_state=MediaState.READY,
            on_disk_bytes=int(gigabytes * GB),
        )

    kept(harbour, 9)
    kept(quarry, 12)
    kept(quarry, 6.6)
    kept(binned, 4)
    kept(None, 2.1)
    told = room.using(person)
    assert [(one["name"], one["size"]) for one in told["rows"]] == [
        ("Quarry Road calls", "18.6 GB"),
        ("Harbour Street stop", "9.0 GB"),
        ("Old matter", "4.0 GB"),
        ("Recordings in no case", "2.1 GB"),
    ]
    assert told["binned"] and told["rows"][2]["what"] == "in the Recycle bin"
    assert sum(one["bytes"] for one in told["rows"]) == uploads.used_bytes(person)
    signed_in(client, person)
    page = client.get(reverse("room-using")).content.decode()
    assert "<b>Quarry Road calls</b>" in page and "18.6 GB" in page
    assert f'href="{reverse("case", args=[quarry.pk])}"' in page
    assert f'href="{reverse("recycle-bin")}"' in page
    assert "A case in the Recycle bin still counts" in page
    assert "Deleting a case or a recording frees its space at once." in page


def test_the_users_page_says_a_raise_was_their_own(person, admin, client, monkeypatch):
    stored(monkeypatch, {"pat": 41})
    quota_raises.raise_own(person)
    signed_in(client, admin)
    page = client.get(reverse("panel-users") + "?user=pat").content.decode()
    assert "raised by themselves on " in page
    assert "Raised to 100 GB until " in page


# The scripts, the stylesheet and the documents --------------------------------------


def test_the_scripts_and_the_stylesheet_carry_the_card():
    script = (APP / "static" / "room.js").read_text(encoding="utf-8")
    for words in (
        "Send only what fits",
        "Nothing has been sent and nothing is lost. Choose what to do:",
        "Does not fit yet",
        "You are close to your storage space: ",
        "See what is using your space",
    ):
        assert words in script, words
    for name in ("upload.js", "bulk.js"):
        page = (APP / "static" / name).read_text(encoding="utf-8")
        assert "window.Room.attach(" in page and "room.refused(trouble.room)" in page
    css = (APP / "static" / "app.css").read_text(encoding="utf-8")
    assert ".room-card {" in css and ".room-opt.best {" in css


def test_the_documents_say_the_same():
    two = (ROOT / "docs/spec/SPEC-PHASE-2.md").read_text(encoding="utf-8")
    one = (ROOT / "docs/spec/SPEC-PHASE-1.md").read_text(encoding="utf-8")
    catalogue = (ROOT / "docs/spec/ADMIN-SETTINGS-CATALOGUE.md").read_text(
        encoding="utf-8"
    )
    glossary = (ROOT / "CONTEXT.md").read_text(encoding="utf-8")
    log = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "docs/spec/mockups/phase-2-room-before-upload.html" in two
    assert "- 2026-12-17, v1.291.0, at the maintainer's word" in two
    assert "**Room before upload**" in two
    assert "v1.291.0" in one and "phase-2-room-before-upload.html" in one
    for name in (
        "Users may raise their own space",
        "Space after a user's own raise",
        "Length of a user's own raise",
    ):
        assert f"| {name} |" in catalogue, name
    assert "a Raise of their own" in glossary
    assert "## v1.291.0, 2026-12-17" in log
    assert (ROOT / "docs/spec/mockups/phase-2-room-before-upload.html").exists()

"""The Users page as a list with details (v1.276.0; the Admin Panel review of
2026-12-14, finding 3; drawn first as
docs/spec/mockups/phase-1-users-page-list-and-details.html).

One line per user (who, role, status, space, last sign-in), found by a box,
filtered by chips and sorted by a heading; every control the page had on
every row is in that user's details, which open in a pane. Nothing a button
does changed, so the actions' own tests stand where they were; these are
about the list, the details, and an action answering where it was pressed.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from core import panel, quota_raises, settings_store, uploads
from core.models import User
from django.urls import reverse
from django.utils import timezone
from tests.helpers import signed_in

APP = Path(panel.__file__).resolve().parent.parent
PASSWORD = "a-long-test-password"
GB = settings_store.GB


@pytest.fixture
def admin(db):
    return User.objects.create_local_admin("it", PASSWORD)


def someone(username, name="", email="", signed=True):
    who = User.objects.from_directory(username)
    who.display_name = name
    who.email = email
    who.last_sign_in = timezone.now() if signed else None
    who.save()
    return who


def line_of(page: str, username: str) -> str:
    return page.split(f'data-user="{username}"', 1)[1].split("</tr>", 1)[0]


def test_one_line_per_user_and_no_action_on_it(admin, client):
    someone("b.ford", "B. Ford", "b.ford@example.org")
    someone("a.new", "A. New", "", signed=False)
    signed_in(client, admin)
    page = client.get(reverse("panel-users")).content.decode()
    body = page.split("<tbody>", 1)[1].split("</tbody>", 1)[0]
    assert body.count("<tr ") == 3
    # No form and no button stands on a line; the name is a link to the
    # details, which is what works where the page's script does not.
    assert "<form" not in body and "<button" not in body
    ford = line_of(page, "b.ford")
    assert 'href="/panel/users?user=b.ford"' in ford
    assert "<b>B. Ford</b>" in ford and ">b.ford</span>" in ford
    assert 'data-find="b. ford b.ford"' in ford
    assert 'data-details="/panel/users/b.ford/details"' in ford
    assert "User" in ford and '<span class="pill ok">Active</span>' in ford
    assert "0.0 of 50 GB" in ford and "No email" not in ford
    new = line_of(page, "a.new")
    assert "Never signed in" in new and ">No email</span>" in new
    assert 'data-marks="all no-email never"' in new and 'data-last="0"' in new
    mine = line_of(page, "it")
    assert '<span class="pill">Admin</span>' in mine and "admins" in mine
    # Nobody is opened until a line is pressed.
    assert 'id="user-pane-body" hidden' in page and "data-user-details=" not in page
    assert "Press a user in the list to see their details here." in page
    assert "panel-users" in page and ".js" in page


def test_the_chips_count_the_whole_office(admin, client, monkeypatch):
    settings_store.set_to("default_quota_gb", 50)
    someone("a.new", signed=False)
    blocked = someone("b.out", email="b@example.org")
    blocked.blocked_at = timezone.now()
    blocked.save()
    full = someone("c.full", email="c@example.org")
    figures = {
        "workspace": {full.pk: (3, 41 * GB)},
        "cases": {},
        "documents": {},
    }
    from core import panel_pages

    monkeypatch.setattr(panel_pages, "_people_figures", lambda: figures)
    signed_in(client, admin)
    page = client.get(reverse("panel-users")).content.decode()
    for chip in (
        "Everyone (4)",
        "Admins (1)",
        "Blocked or deactivated (1)",
        "No email address (2)",
        "Never signed in (2)",
        "Near their quota (1)",
    ):
        assert f">{chip}</button>" in page, chip
    assert '<span class="pill danger">Blocked</span>' in line_of(page, "b.out")
    # Near their quota is the mark at which the person is already warned.
    assert uploads.QUOTA_WARNING_SHARE == 0.80
    near = line_of(page, "c.full")
    assert 'class="space near"' in near and "41.0 of 50 GB" in near
    assert 'data-space="0.8200"' in near and "near" in near.split('data-marks="')[1]
    # A chip nobody fits is greyed, never Everyone.
    monkeypatch.setattr(
        panel_pages,
        "_people_figures",
        lambda: {"workspace": {}, "cases": {}, "documents": {}},
    )
    page = client.get(reverse("panel-users")).content.decode()
    assert 'data-chip="near" disabled' in page and 'data-chip="all">' in page


def test_the_details_open_on_a_user_and_alone(admin, client):
    settings_store.set_to("folder_management", True)
    someone("b.ford", "B. Ford", "b.ford@example.org")
    signed_in(client, admin)
    page = client.get(reverse("panel-users") + "?user=b.ford").content.decode()
    assert 'data-user-details="b.ford"' in page
    assert page.count("data-user-details=") == 1
    assert 'class="pane-detail user-pane open"' in page
    assert 'class="on"' in line_of(page, "b.ford")
    alone = client.get(reverse("panel-user-details", args=["b.ford"]))
    assert alone.status_code == 200
    alone = alone.content.decode()
    # The details alone: no page around them.
    assert "<html" not in alone and 'data-user-details="b.ford"' in alone
    for heading in ("About", "Space", "Look", "Account", "Their cases"):
        assert f"<h3>{heading}</h3>" in alone
    assert "<h3>Local admin</h3>" not in alone
    assert "b.ford@example.org" in alone
    # Each red button says beside it what it does.
    for words in (
        "They cannot sign in until an Admin lifts it.",
        "This is how to free their space.",
        "This is final.",
    ):
        assert words in alone
    # A Local admin's own controls, and the flag greyed with its reason.
    mine = client.get(reverse("panel-user-details", args=["it"])).content.decode()
    assert "<h3>Local admin</h3>" in mine and ">Change password</button>" in mine
    assert "Every Local admin is an Admin, so this cannot be changed here." in mine
    # Somebody who is not there.
    assert client.get(reverse("panel-user-details", args=["nobody"])).status_code == 404
    assert "data-user-details=" not in (
        client.get(reverse("panel-users") + "?user=nobody").content.decode()
    )


def test_cases_actions_are_greyed_with_the_reason_in_words(admin, client):
    settings_store.set_to("folder_management", False)
    someone("b.ford")
    signed_in(client, admin)
    page = client.get(reverse("panel-user-details", args=["b.ford"])).content.decode()
    assert 'value="reassign"' not in page and 'value="delete-data"' not in page
    assert "Reassign acts on cases. Turn Folder management on to use it." in page
    assert "Delete data acts on cases. Turn Folder management on to use it." in page


def test_only_an_admin_reads_the_details(admin, client):
    other = someone("b.ford")
    signed_in(client, other)
    answer = client.get(reverse("panel-user-details", args=["it"]))
    assert answer.status_code in (302, 403, 404)
    assert b"data-user-details" not in answer.content


def test_an_action_answers_on_the_user_it_was_pressed_for(admin, client):
    someone("b.ford", "B. Ford")
    signed_in(client, admin)
    answer = client.post("/panel/users/b.ford", {"action": "quota", "quota_gb": "60"})
    assert answer.status_code == 302 and answer.url == "/panel/users?user=b.ford"
    page = client.get(answer.url).content.decode()
    assert 'data-user-details="b.ford"' in page
    assert "of 60 GB" in line_of(page, "b.ford")
    # A Local admin: made, changed, and refused, each answers on them or on
    # the form; deleted, the plain list.
    made = client.post(
        reverse("panel-create-local-admin"),
        {"username": "spare", "password": PASSWORD},
    )
    assert made.url == "/panel/users?user=spare"
    again = client.post(
        reverse("panel-create-local-admin"),
        {"username": "spare", "password": PASSWORD},
    )
    assert again.url == "/panel/users?create=1"
    form = client.get(again.url).content.decode()
    assert 'id="user-pane-create">' in form and "There is already an account" in form
    changed = client.post("/panel/users/spare/local", {"action": "email", "email": ""})
    assert changed.url == "/panel/users?user=spare"
    gone = client.post("/panel/users/spare/local", {"action": "delete"})
    assert gone.url == "/panel/users"
    assert not User.objects.filter(username="spare").exists()


def test_the_space_rule_is_one_rule(admin, monkeypatch):
    """The list works a user's space out from figures it already holds; the
    rule it uses is the one every other reader uses."""
    settings_store.set_to("default_quota_gb", 50)
    usual = quota_raises.usual_bytes(admin)
    assert quota_raises.space_given(usual, None, 70 * GB) == 50 * GB
    quota_raises.raise_for(admin, 100, 30, "", by=admin)
    one = quota_raises.current(admin)
    assert quota_raises.in_force() == {admin.pk: one}
    assert quota_raises.space_given(usual, one, 0) == 100 * GB
    monkeypatch.setattr(uploads, "used_bytes", lambda user: 70 * GB)
    assert quota_raises.effective_bytes(admin) == 100 * GB
    # Run out with more stored than the usual figure: what is stored, no more.
    one.ends = timezone.now()
    one.save(update_fields=["ends"])
    assert quota_raises.space_given(usual, one, 70 * GB) == 70 * GB
    assert quota_raises.effective_bytes(admin) == 70 * GB


def test_the_pages_script_and_styles():
    script = (APP / "static" / "panel-users.js").read_text(encoding="utf-8")
    # A line is fetched, not navigated to, so the list keeps its place; and
    # anything that is not the details is never put in the pane.
    assert 'row.getAttribute("data-details")' in script
    assert 'markup.indexOf("data-user-details=") < 0' in script
    # A question in front takes Escape before the pane does.
    assert 'document.querySelector("dialog[open]")' in script
    css = (APP / "static" / "app.css").read_text(encoding="utf-8")
    # In front on a laptop, where the list has the whole width; beside the
    # list from 1800 pixels (at 1600 the list lost its last column there).
    assert ".user-pane { position: fixed; top: 0; right: 0; bottom: 0;" in css
    assert "\n.panes.users { grid-template-columns: minmax(0, 1fr); }\n" in css
    wide = css.split("@media (min-width: 1800px) {\n", 1)[1].split("\n}\n", 1)[0]
    assert ".panes.users { grid-template-columns: minmax(0, 1fr) 440px; }" in wide
    assert ".user-pane { position: sticky;" in wide
    assert css.count(".panes.users {") == 3
    assert ".space.near .space-bar i { background: var(--warn); }" in css

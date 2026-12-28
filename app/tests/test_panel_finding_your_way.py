"""v1.280.0: finding your way round the Panel.

The drawing is docs/spec/mockups/phase-1-panel-finding-your-way.html (Phase 1
chapter 14; findings 9 in its first part, 11, 12 and 13 of the Admin Panel
review of 2026-12-14). The rules checked here: the Panel's menu stays in view
and every Panel page has one width; the long settings pages carry headings,
with the AI assistant's caps, time limits and reading sizes folded shut under
"Rarely changed"; a fold says when something inside it is changed and opens
by itself when something inside it is waiting in the tray; the Email page
says once that mail is not set up, closes every row while it is not, and
folds each message's subject and body to the message's name.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from core import panel, settings_store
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


@pytest.fixture
def mail_set_up(monkeypatch):
    """A relay and a sender named, as on a server where mail is set up."""
    monkeypatch.setenv("SMTP_HOST", "relay.example")
    monkeypatch.setenv("MAIL_FROM", "transcribe@example.org")


def shown(client, page: str) -> str:
    """A settings page as the browser gets it, on one line."""
    found = client.get(reverse("panel-settings", args=[page]))
    assert found.status_code == 200
    return " ".join(found.content.decode().split())


def template(name: str) -> str:
    return (APP / "templates" / "panel" / name).read_text(encoding="utf-8")


# The layout -----------------------------------------------------------------------


def test_every_setting_of_a_laid_out_page_is_placed_once():
    for page, parts in settings_store.LAYOUTS.items():
        placed = [key for _, _, keys in parts for key in keys]
        assert len(placed) == len(set(placed)), page
        assert sorted(placed) == sorted(
            one.key for one in settings_store.page_settings(page)
        ), page
        # A fold's parts stand together, so the fold is one fold.
        folds = [fold for _, fold, _ in parts if fold]
        assert len(set(folds)) <= 1, page
    wording = dict(
        (heading, keys)
        for heading, _, keys in settings_store.LAYOUTS[settings_store.EMAIL]
    )[settings_store.MESSAGE_WORDING]
    # Subject then body, message by message, which is how they fold.
    assert len(wording) == 18
    for subject, body in zip(wording[::2], wording[1::2], strict=True):
        assert subject.endswith("_subject") and body.endswith("_body")
        assert subject.removesuffix("_subject") == body.removesuffix("_body")


def test_a_page_that_is_not_laid_out_keeps_its_order_and_its_own_headings():
    assert settings_store.VISION not in settings_store.LAYOUTS
    parts = settings_store.page_parts(settings_store.VISION)
    flat = [one for _, _, known in parts for one in known]
    assert flat == settings_store.page_settings(settings_store.VISION)
    assert all(fold == "" for _, fold, _ in parts)
    for heading, _, known in parts:
        assert {one.group for one in known} == {heading}
    # A page with no headings at all is one part.
    features = settings_store.page_parts(settings_store.FEATURES)
    assert len(features) == 1 and features[0][0] == ""


# The AI assistant page ------------------------------------------------------------


def test_the_ai_assistant_page_has_three_headings_and_one_fold(admin, client):
    signed_in(client, admin)
    page = shown(client, settings_store.ASSISTANT)
    form = page.split('id="settings-form"', 1)[1].split("</form>", 1)[0]
    on = form.index('<h2 class="settings-group" id="part-what-is-switched-on">')
    engine = form.index('<h2 class="settings-group" id="part-the-engine">')
    fold = form.index('<details class="fold-head panel-fold" id="fold-rarely-changed">')
    assert on < engine < fold
    # The engine's five rows stand together: the two that are read and never
    # set here, then its three settings. They had been at the two ends.
    together = [
        form.index(f'id="row-{key}"')
        for key in (
            "engine",
            "token",
            "engine_address",
            "engine_model",
            "engine_display_name",
        )
    ]
    assert together == sorted(together) and engine < together[0] < together[-1] < fold
    assert 'id="row-engine"' not in page.split('id="settings-form"', 1)[0]
    # The fold is shut, counts what it holds, and has a small heading a part.
    assert (
        "<summary><b>Rarely changed</b> "
        '<span class="muted small">18 settings, all at default</span></summary>' in form
    )
    assert settings_store.RARELY_CHANGED_SAYS in form
    inside = form[fold:].split("</details>", 1)[0]
    for anchor, heading in (
        ("part-answer-caps", "Answer caps"),
        ("part-time-limits", "Time limits"),
        ("part-readings-and-history", "Readings and history"),
    ):
        assert f'<h3 class="settings-sub" id="{anchor}">{heading}</h3>' in inside
    assert inside.count('class="arow') == 18
    # Thirty-one until v1.315.0, when Speaker suggestion method left the page.
    assert form.count('class="arow') == 30
    # The list beside the page follows the same headings; a part of the fold
    # is one line with how many settings it holds.
    jump = page.split('class="pane-detail jumplist"', 1)[1].split("</aside>", 1)[0]
    assert [
        " ".join(re.sub(r"<[^>]+>", " ", found).split())
        for found in re.findall(r'<p class="jump-grp">(.*?)</p>', jump)
    ] == ["What is switched on", "The engine", "Rarely changed (all at default)"]
    assert '<a href="#row-engine">Engine</a>' in jump
    assert '<a href="#row-token">Token</a>' in jump
    assert (
        '<a href="#part-answer-caps">Answer caps</a> <span class="muted small">8</span>'
        in jump
    )
    assert 'href="#row-chat_answer_tokens"' not in jump
    assert 'href="#row-chat_available"' in jump


def test_a_fold_never_hides_a_change(admin, client):
    signed_in(client, admin)
    # Waiting in the tray: the fold opens by itself and says so.
    client.post(
        reverse("panel-edit", args=[settings_store.ASSISTANT]),
        {"chat_answer_tokens": "2000"},
    )
    page = shown(client, settings_store.ASSISTANT)
    assert (
        '<details class="fold-head panel-fold" id="fold-rarely-changed" open>' in page
    )
    assert "18 settings, all at default, 1 waiting in the tray" in page
    assert (
        '<a href="#part-answer-caps">Answer caps</a> '
        '<span class="muted small">8</span> <span class="pill warn">waiting</span>'
        in page
    )
    # Applied: the fold is shut again and says one is changed.
    client.post(reverse("panel-apply"), {"note": ""})
    assert settings_store.get("chat_answer_tokens") == 2000
    page = shown(client, settings_store.ASSISTANT)
    assert '<details class="fold-head panel-fold" id="fold-rarely-changed">' in page
    assert "18 settings, 1 changed</span>" in page
    assert 'Rarely changed <span class="muted">(1 changed)</span>' in page
    assert (
        '<a href="#part-answer-caps">Answer caps</a> '
        '<span class="muted small">8</span> <span class="pill">changed</span>' in page
    )


# The other long pages -------------------------------------------------------------


def test_limits_documents_and_case_settings_carry_headings(admin, client):
    signed_in(client, admin)
    for page, headings in (
        (settings_store.LIMITS, ["Recordings and files", "Case chat", "Space"]),
        (settings_store.DOCUMENTS, ["Documents", "Comparison"]),
        (settings_store.CASES, ["Working in cases", "Keeping and deleting"]),
    ):
        got = shown(client, page)
        form = got.split('id="settings-form"', 1)[1].split("</form>", 1)[0]
        found = re.findall(r'<h2 class="settings-group" id="[^"]+">(.*?)</h2>', form)
        assert found == headings, page
        assert "<details" not in form, page
        assert form.count('class="arow') == len(settings_store.page_settings(page))
        jump = got.split('class="pane-detail jumplist"', 1)[1].split("</aside>", 1)[0]
        assert re.findall(r'<p class="jump-grp">(.*?)</p>', jump) == headings, page


# The Email page -------------------------------------------------------------------

AMBER = "Greyed while mail is not configured"


def test_the_email_page_folds_each_message_to_its_name(admin, client, mail_set_up):
    signed_in(client, admin)
    page = shown(client, settings_store.EMAIL)
    form = page.split('id="settings-form"', 1)[1].split("</form>", 1)[0]
    assert "Mail is not set up on this server" not in page
    assert re.findall(r'<h2 class="settings-group" id="[^"]+">(.*?)</h2>', form) == [
        "What is sent",
        "Message wording",
    ]
    assert (
        "9 messages, all in the default wording. "
        "Press one to see its subject and body." in form
    )
    names = re.findall(
        r'<details class="msg-fold" id="msg-[a-z_]+"> <summary><b>(.*?)</b>', form
    )
    assert names == [
        "Recording sent",
        "Retention digest",
        "Preservation copy kept",
        "Case shared with you",
        "Case handed to you",
        "Batch finished",
        "Vision done",
        "Vision requested",
        "Vision allowed",
    ]
    assert form.count('<span class="muted small">default wording</span>') == 9
    assert "panel-fold" not in form
    # Each fold holds its subject and its body and nothing else.
    shared = form.split('id="msg-shared">', 1)[1].split("</details>", 1)[0]
    assert shared.count('class="arow') == 2
    assert 'id="row-shared_subject"' in shared and 'id="row-shared_body"' in shared
    # The list beside the page names the message, not its two boxes.
    jump = page.split('class="pane-detail jumplist"', 1)[1].split("</aside>", 1)[0]
    assert '<a href="#msg-shared">Case shared with you</a>' in jump
    assert 'href="#row-shared_subject"' not in jump
    assert 'href="#row-email_notifications"' in jump


def test_a_message_says_when_its_wording_is_changed_or_waiting(
    admin, client, mail_set_up
):
    signed_in(client, admin)
    settings_store.set_to("batch_subject", "Your batch is done")
    client.post(
        reverse("panel-edit", args=[settings_store.EMAIL]),
        {"shared_body": "Hello {name}"},
    )
    page = shown(client, settings_store.EMAIL)
    assert (
        '<details class="msg-fold" id="msg-batch"> <summary><b>Batch finished</b> '
        '<span class="pill">changed</span></summary>' in page
    )
    # Waiting in the tray: that message opens by itself.
    assert (
        '<details class="msg-fold" id="msg-shared" open> '
        "<summary><b>Case shared with you</b> "
        '<span class="pill warn">waiting</span></summary>' in page
    )
    assert "9 messages, 1 changed, 1 waiting in the tray." in page


def test_mail_not_set_up_is_said_once_and_closes_every_row(admin, client, monkeypatch):
    monkeypatch.setenv("SMTP_HOST", "")
    monkeypatch.setenv("MAIL_FROM", "")
    # Two switches of the Preservation copy's mail had stayed open with no
    # mail to send; every setting on the Email page closes now.
    for known in settings_store.page_settings(settings_store.EMAIL):
        assert settings_store.greyed_because(known), known.key
    for key in ("preservation_mail", "preservation_attach"):
        assert (
            settings_store.greyed_because(settings_store.definition(key))
            == settings_store.MAIL_NOT_SET_UP
        )
    signed_in(client, admin)
    page = shown(client, settings_store.EMAIL)
    form = page.split('id="settings-form"', 1)[1].split("</form>", 1)[0]
    assert (
        '<div class="notice warn"> <b>Mail is not set up on this server</b>, '
        "so nothing on this page can be changed yet. To set it up, run on the "
        "server: <code>./transcribe add mail</code> Every value here is kept "
        "for then. </div>" in form
    )
    # The sentence that had stood under 21 rows stands under none.
    assert AMBER not in page
    assert form.count('class="arow greyed"') == 25
    assert form.count('class="arow') == 25
    # Both blocks fold shut under the notice.
    assert (
        '<details class="fold-head panel-fold" id="fold-what-is-sent"> '
        "<summary><b>What is sent</b> "
        '<span class="muted small">7 settings</span></summary>' in form
    )
    assert (
        '<details class="fold-head panel-fold" id="fold-message-wording"> '
        "<summary><b>Message wording</b> "
        '<span class="muted small">9 messages, all in the default wording</span>'
        "</summary>" in form
    )
    assert form.count('<details class="msg-fold"') == 9
    # The notice says it once, so the list does not say "greyed" on every line.
    jump = page.split('class="pane-detail jumplist"', 1)[1].split("</aside>", 1)[0]
    assert "greyed" not in jump
    # A closed row is never read back as a change.
    client.post(
        reverse("panel-edit", args=[settings_store.EMAIL]),
        {"preservation_attach": "on", "shared_body": "Hello {name}"},
    )
    assert not client.session.get(panel.TRAY)
    assert "waiting in the tray" not in shown(client, settings_store.EMAIL)


def test_a_row_closed_for_another_reason_still_says_why(admin, client, mail_set_up):
    # Mail is set up; Dictation by email is off, so the size limit under it is
    # closed and says so, as before.
    signed_in(client, admin)
    page = shown(client, settings_store.EMAIL)
    row = page.split('id="row-attachment_most_mb"', 1)[1].split('class="effect"', 1)[0]
    assert "Greyed while Dictation by email is off; the value is kept." in row
    jump = page.split('class="pane-detail jumplist"', 1)[1].split("</aside>", 1)[0]
    assert '<span class="muted small">greyed</span>' in jump


# The menu and the width -----------------------------------------------------------


def test_the_menu_stays_in_view_and_every_page_has_one_width():
    css = (APP / "static" / "app.css").read_text(encoding="utf-8")
    assert (
        "@media (min-width: 900px) {\n"
        "  .panel-shell > .rail { position: sticky; top: 0; align-self: start; "
        "height: 100vh; overflow-y: auto; scrollbar-width: thin; }\n}" in css
    )
    assert (
        ".panel-page { padding: 20px 28px 120px; min-width: 0; max-width: 1700px; }"
        in css
    )
    assert "max-width: 1100px; }" not in css.split("/* The admin panel")[1][:3000]
    assert ".panel-page.workbench { max-width: none; }" not in css
    for rule in (".settings-sub {", ".panel-fold {", ".msg-fold {", ".jump-grp {"):
        assert rule in css, rule
    # The menu opens with the current page's link in view.
    base = template("base.html")
    assert 'menu.querySelector("a.on")' in base and "menu.scrollTop" in base


def test_a_jump_into_a_fold_opens_it():
    page = template("settings.html")
    assert "function open(at)" in page and 'up.tagName === "DETAILS"' in page
    assert '.addEventListener("invalid"' in page
    assert '"hashchange"' in page


# The documents --------------------------------------------------------------------


def test_the_documents_say_the_same():
    spec = (ROOT / "docs" / "spec" / "SPEC-PHASE-1.md").read_text(encoding="utf-8")
    catalogue = (ROOT / "docs" / "spec" / "ADMIN-SETTINGS-CATALOGUE.md").read_text(
        encoding="utf-8"
    )
    guide = (ROOT / "docs" / "admin-guide.md").read_text(encoding="utf-8")
    drawing = "phase-1-panel-finding-your-way.html"
    assert (ROOT / "docs" / "spec" / "mockups" / drawing).exists()
    assert drawing in spec and drawing in catalogue
    assert "stays in view while the page scrolls" in spec
    assert "1,700 pixels" in spec
    assert "Rarely changed" in spec and "Rarely changed" in catalogue
    assert "Rarely changed" in guide
    assert "./transcribe add mail" in guide

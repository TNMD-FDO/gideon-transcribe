"""v1.281.0: the Panel's three long pages.

The drawing is docs/spec/mockups/phase-1-panel-long-pages.html (Phase 1
chapter 14; findings 18 to 21 of the Admin Panel review of 2026-12-14). The
rules checked here: the Audit log's filters are one line and a fold that
stands open while one of its five is in use, and a row of the log opens to
its details, which are still on the page; each template is folded to one
line with an "edited" mark when its wording is no longer the shipped one, an
"On this page" list stands beside them, "Add template" is a button, and a
save comes back to the template saved; the Installation page is small cards
by subject, each saying what its values are called in the environment file,
with no row twice and no Compose word on the page.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from core import audit, panel, prompts
from core.assistant import PromptTemplate, SummaryTemplate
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


def shown(client, name: str, **asked) -> str:
    """A Panel page as the browser gets it, on one line."""
    found = client.get(reverse(name), asked)
    assert found.status_code == 200
    return " ".join(found.content.decode().split())


def template(name: str) -> str:
    return (APP / "templates" / "panel" / name).read_text(encoding="utf-8")


def stylesheet() -> str:
    return (APP / "static" / "app.css").read_text(encoding="utf-8")


# The Audit log --------------------------------------------------------------------


def test_the_filters_are_one_line_and_a_fold(admin, client):
    signed_in(client, admin)
    page = shown(client, "panel-audit")
    top = page[
        page.index('class="filters-top"') : page.index('class="fold-head more-filters"')
    ]
    for name in ('name="since"', 'name="until"', 'name="actor"', 'name="category"'):
        assert name in top, name
    assert ">Filter</button>" in top and ">Clear</a>" in top
    more = page[page.index('class="filters-more"') : page.index("</form>")]
    for name in ("affected", "event", "outcome", "object", "client"):
        assert f'name="{name}"' in more and f'name="{name}"' not in top, name
    # Shut, and saying so, while none of the five is in use.
    assert '<details class="fold-head more-filters" id="more-filters">' in page
    assert 'More filters</span> <span class="muted small">none in use</span>' in page


def test_the_fold_stands_open_while_one_of_its_filters_is_in_use(admin, client):
    signed_in(client, admin)
    page = shown(client, "panel-audit", event="sign", outcome="success")
    assert 'id="more-filters" open data-in-use="1"' in page
    assert "2 in use" in page
    # A filter on the line does not open it.
    page = shown(client, "panel-audit", actor="it")
    assert 'id="more-filters">' in page and "none in use" in page


def test_a_row_opens_to_its_details_which_stay_on_the_page(admin, client):
    signed_in(client, admin)
    audit.write(audit.Category.ADMIN, "With details", actor=admin, cause="one")
    audit.write(audit.Category.ADMIN, "Without details", actor=admin)
    page = shown(client, "panel-audit")
    # The row with details is the one that opens; its details are on the
    # page, hidden until it is pressed.
    assert (
        '<button type="button" class="row-open" aria-expanded="false">'
        "With details</button>" in page
    )
    assert '<span class="row-none">Without details</span>' in page
    hidden = re.findall(
        r'<tr class="audit-details-row" hidden> '
        r'<td colspan="8" class="audit-details">(.*?)</td>',
        page,
    )
    assert any("cause: one" in one for one in hidden)
    assert page.count('class="can-open"') == len(hidden)
    assert "Press a row to see its details." in page
    assert """id="audit-open-all">Open every row's details</button>""" in page
    # A browser without scripts shows them all, as the page used to.
    assert ".audit-details-row[hidden] { display: table-row !important; }" in page


def test_an_empty_log_offers_nothing_to_open(admin, client):
    signed_in(client, admin)
    page = shown(client, "panel-audit", event="no such event anywhere")
    assert "Nothing matches that" in page
    assert "audit-open-all" not in page.split("<script>")[0]
    assert "Press a row to see its details." not in page


def test_the_audit_log_rules_are_in_the_stylesheet_and_the_page():
    sheet = stylesheet()
    assert (
        ".audit-filters .filters-top "
        "{ grid-template-columns: repeat(4, minmax(0, 1fr)) auto; }" in sheet
    )
    # From 1500 pixels, in the pane on the left, the fold's line is hidden
    # only once the page's script has opened the fold.
    assert (
        ".audit-filters .more-filters.stands-open > summary { display: none; }" in sheet
    )
    assert ".audit-filters .filters-top > .row { order: 2; margin-top: 4px; }" in sheet
    assert (
        '.row-open[aria-expanded="true"]::before { transform: rotate(90deg); }' in sheet
    )
    page = template("audit.html")
    assert 'window.matchMedia("(min-width: 1500px)")' in page
    assert 'fold.classList.toggle("stands-open", wide.matches)' in page
    # A press that ends a selection of text does not open the row.
    assert "String(window.getSelection())" in page
    assert 'sessionStorage.setItem("audit-details"' in page


# Templates ------------------------------------------------------------------------


def test_each_template_is_folded_to_one_line(admin, client):
    signed_in(client, admin)
    page = shown(client, "panel-templates")
    prompts_here = len(PromptTemplate.DEFAULTS)
    summaries = SummaryTemplate.objects.count()
    assert (
        page.count('<details class="msg-fold tpl-fold" id="tpl-')
        == prompts_here + 3 + summaries
    )
    # Folded: none stands open as the page arrives.
    assert not re.search(r'<details class="msg-fold tpl-fold" id="[^"]+" open', page)
    assert (
        '<details class="msg-fold tpl-fold" id="tpl-ground_rules"> '
        "<summary> <b>Ground rules</b>" in page
    )
    assert 'id="tpl-chat_starters"' in page and 'id="tpl-case_chat_starters"' in page
    # The incident chat's list joined the other two in v1.315.0.
    assert 'id="tpl-incident_chat_starters"' in page
    standard = SummaryTemplate.standard()
    line = page[page.index(f'id="tpl-{standard.pk}"') :]
    line = line[: line.index("</summary>")]
    assert "<b>Standard summary</b>" in line and "built in" in line
    assert standard.description in line
    assert (
        '<span class="pill ok">Default</span>' in line
        and f"version {standard.version}" in line
    )
    # Nothing is edited on a fresh office.
    assert '<span class="pill">edited</span>' not in page
    assert "Press one to read or edit it." in page


def test_on_this_page_lists_every_template_under_the_three_headings(admin, client):
    signed_in(client, admin)
    page = shown(client, "panel-templates")
    aside = page[
        page.index('<aside class="pane-detail jumplist">') : page.index("</aside>")
    ]
    assert (
        f'Prompt templates <span class="muted">({len(PromptTemplate.DEFAULTS)})</span>'
        in aside
    )
    assert 'Starter questions <span class="muted">(3)</span>' in aside
    assert (
        'Summary templates <span class="muted">'
        f"({SummaryTemplate.objects.count()})</span>" in aside
    )
    for anchor in re.findall(r'<details class="msg-fold tpl-fold" id="([^"]+)"', page):
        assert f'href="#{anchor}"' in aside, anchor
    assert 'Standard summary</a> <span class="muted small">default</span>' in aside
    # "Add template" is a button under the heading and at the foot of the list.
    assert (
        '<details class="tpl-add" id="tpl-add"> '
        '<summary class="btn small">Add template</summary>' in page
    )
    assert '<a href="#tpl-add" class="btn small">Add template</a>' in aside
    # One form for it, inside the fold the button opens.
    assert page.count(f'action="{reverse("panel-add-summary-template")}"') == 1


def test_an_edited_template_says_so_on_its_line_and_in_the_list(admin, client):
    signed_in(client, admin)
    answer = client.post(
        reverse("panel-prompt-template", args=["chat"]),
        {"action": "save", "text": "Answer from the transcript only."},
    )
    # The save comes back to the template saved; the page opens it.
    assert (
        answer.status_code == 302
        and answer.url == reverse("panel-templates") + "#tpl-chat"
    )
    page = shown(client, "panel-templates")
    line = page[page.index('id="tpl-chat"') :]
    line = line[: line.index("</summary>")]
    assert '<span class="pill">edited</span>' in line and "version 2" in line
    aside = page[
        page.index('<aside class="pane-detail jumplist">') : page.index("</aside>")
    ]
    assert 'href="#tpl-chat">Chat</a> <span class="pill">edited</span>' in aside
    assert page.count('<span class="pill">edited</span>') == 2
    # Reset puts the shipped wording back and the mark goes.
    client.post(reverse("panel-prompt-template", args=["chat"]), {"action": "reset"})
    assert '<span class="pill">edited</span>' not in shown(client, "panel-templates")


def test_line_ends_and_trimmed_ends_are_not_an_edit(admin, client):
    signed_in(client, admin)
    row = PromptTemplate.named("chat")
    # What a browser sends back for an untouched box: its own line ends.
    row.text = row.default_text.replace("\n", "\r\n").strip() + "\r\n"
    row.save(update_fields=["text"])
    assert '<span class="pill">edited</span>' not in shown(client, "panel-templates")


def test_starter_questions_and_summaries_carry_the_mark_too(admin, client):
    signed_in(client, admin)
    answer = client.post(
        reverse("panel-starter-questions", args=["chat_starters"]),
        {"text": "What is this about?"},
    )
    assert answer.url.endswith("#tpl-chat_starters")
    SummaryTemplate.shipped()
    body = SummaryTemplate.objects.get(built_in=True, key="body_camera")
    answer = client.post(
        reverse("panel-summary-template", args=[body.pk]),
        {"action": "save", "text": "Something else.", "description": body.description},
    )
    assert answer.url.endswith(f"#tpl-{body.pk}")
    page = shown(client, "panel-templates")
    for anchor in ("tpl-chat_starters", f"tpl-{body.pk}"):
        line = page[page.index(f'id="{anchor}"') :]
        assert '<span class="pill">edited</span>' in line[: line.index("</summary>")], (
            anchor
        )
    assert page.count('<span class="pill">edited</span>') == 4
    assert prompts.SHIPPED_SUMMARIES["body_camera"] != "Something else."


def test_a_template_added_here_keeps_its_name_box_inside_the_fold(admin, client):
    signed_in(client, admin)
    answer = client.post(
        reverse("panel-add-summary-template"),
        {
            "name": "Office memo",
            "description": "For the office.",
            "text": "Write a memo.",
        },
    )
    added = SummaryTemplate.objects.get(name="Office memo")
    assert answer.url.endswith(f"#tpl-{added.pk}")
    page = shown(client, "panel-templates")
    fold = page[page.index(f'id="tpl-{added.pk}"') :]
    fold = fold[: fold.index("</details>")]
    line, inside = fold.split("</summary>")
    assert (
        "<b>Office memo</b>" in line
        and "added here" in line
        and "For the office." in line
    )
    assert 'name="name" value="Office memo"' in inside and ">Delete</button>" in inside
    # Never marked edited: it has no shipped wording to differ from.
    assert "edited" not in line
    # A form sent without a name or its text comes back to the form.
    answer = client.post(
        reverse("panel-add-summary-template"), {"name": "", "text": ""}
    )
    assert answer.url.endswith("#tpl-add")
    # Deleted, the page comes back to the heading it stood under.
    answer = client.post(
        reverse("panel-summary-template", args=[added.pk]), {"action": "delete"}
    )
    assert answer.url.endswith("#part-summary")


def test_the_templates_rules_are_in_the_stylesheet_and_the_page():
    sheet = stylesheet()
    assert (
        ".tpl-fold .tpl-says { flex: 1 1 0; min-width: 0; overflow: hidden; "
        "text-overflow: ellipsis; white-space: nowrap; }" in sheet
    )
    assert ".panes.templates { grid-template-columns: minmax(0, 1fr) 280px; }" in sheet
    assert (
        ".panes.templates .jumplist { max-height: calc(100vh - 24px); "
        "overflow-y: auto; scrollbar-width: thin; }" in sheet
    )
    page = template("templates.html")
    # A jump, and the address a save comes back to, open the fold first.
    assert 'if (up.tagName === "DETAILS") { up.open = true; }' in page
    assert 'window.addEventListener("hashchange", land);' in page
    assert '<aside class="pane-detail">' not in page


# Installation ---------------------------------------------------------------------


def cards_of(page: str) -> dict[str, str]:
    found = {}
    for card in page.split('<div class="card">')[1:]:
        heading = re.search(r"<h2>(.*?)</h2>", card)[1]
        found[heading] = card
    return found


def test_the_installation_page_is_cards_by_subject(admin, client, monkeypatch):
    monkeypatch.setenv("APP_HOSTNAME", "transcribe.example")
    monkeypatch.setenv("COMPOSE_PROFILES", "transcription")
    monkeypatch.setenv("LLM_NETWORK", "an-engine-network")
    monkeypatch.setenv("SMTP_HOST", "relay.example")
    monkeypatch.setenv("OPERATOR_EMAIL", "operator@example.org")
    signed_in(client, admin)
    page = shown(client, "panel-installation")
    cards = cards_of(page)
    assert list(cards) == [
        "Address and network",
        "Storage",
        "Transcription",
        "What the card opens",
        "Backup",
        "Mail",
        "Secrets",
        "How this office gets releases",
    ]
    assert "This server" not in cards
    assert "<dt>Address</dt><dd>transcribe.example</dd>" in cards["Address and network"]
    assert (
        "<dt>Network the engine is on</dt><dd>an-engine-network</dd>"
        in cards["Address and network"]
    )
    assert "<dt>Free disk space</dt>" in cards["Storage"]
    assert (
        "<dt>Optional parts switched on</dt><dd>transcription</dd>"
        in cards["Transcription"]
    )
    assert "<dt>Service address</dt>" in cards["Transcription"]
    assert "<dt>Graphics card</dt>" in cards["Transcription"]
    # Inside a card the subject is not said again on each row.
    for name in ("Target", "Schedule", "Keep rule", "Last run"):
        assert f"<dt>{name}</dt>" in cards["Backup"], name
    for name in ("Relay", "Relay port", "TLS", "Sign-in name", "Sender"):
        assert f"<dt>{name}</dt>" in cards["Mail"], name
    assert "<dt>Relay</dt><dd>relay.example</dd>" in cards["Mail"]
    # One address, said once, under Mail.
    assert page.count("operator@example.org") == 1
    assert "<dt>Operator address</dt><dd>operator@example.org</dd>" in cards["Mail"]
    assert "Operator address" not in cards["Backup"]
    # Compose's words are off the page (the glossary keeps "profile" off
    # every page).
    for word in (
        "Compose profiles",
        "Engine network",
        "Backup target",
        "Mail relay port",
    ):
        assert word not in page, word
    assert "profile" not in page.lower().replace("compose_profiles", "")


def test_each_card_says_what_its_values_are_called_in_the_file(admin, client):
    signed_in(client, admin)
    page = shown(client, "panel-installation")
    cards = cards_of(page)
    assert page.count("<summary>Their names in the environment file</summary>") == 5
    for heading, pairs in {
        "Address and network": {
            "Address": "<code>APP_HOSTNAME</code>",
            "Port": "<code>HTTPS_PORT</code>",
            "Allowed client networks": "<code>ALLOWED_CLIENT_CIDRS</code>",
            "Network the engine is on": "<code>LLM_NETWORK</code>",
        },
        "Storage": {
            "App data folder": "<code>APP_DATA_DIR</code>",
            "Free disk space": '<span class="muted">measured now</span>',
        },
        "Transcription": {
            "Service address": "<code>WHISPERX_URL</code>",
            "Graphics card": '<span class="muted">asked of the service</span>',
            "Optional parts switched on": "<code>COMPOSE_PROFILES</code>",
        },
        "Backup": {
            "Schedule": "<code>BACKUP_TIME</code>, <code>DRILL_TIME</code>",
            "Last run": '<span class="muted">written by the nightly backup</span>',
        },
        "Mail": {
            "Relay": "<code>SMTP_HOST</code>",
            "Operator address": "<code>OPERATOR_EMAIL</code>",
        },
    }.items():
        fold = cards[heading].split(
            "<summary>Their names in the environment file</summary>"
        )[1]
        for name, said in pairs.items():
            assert f"<dt>{name}</dt><dd>{said}</dd>" in fold, (heading, name)
    assert "Each card says what its values are called in that file." in page


def test_every_name_the_page_gives_is_a_line_of_the_example_file(admin, client):
    signed_in(client, admin)
    page = shown(client, "panel-installation")
    example = (ROOT / ".env.example").read_text(encoding="utf-8")
    lines = set(re.findall(r"^#? ?([A-Z][A-Z0-9_]+)=", example, re.M))
    named = set(re.findall(r"<code>([A-Z][A-Z0-9_]+)</code>", page))
    assert len(named) >= 20
    # DRILL_TIME and APP_DATA_DIR are read by the app and its scripts with a
    # default and are not lines an office has to fill in.
    assert named - lines <= {"DRILL_TIME", "APP_DATA_DIR"}, named - lines


def test_no_secret_and_no_card_is_lost(admin, client):
    signed_in(client, admin)
    page = shown(client, "panel-installation")
    for name in (
        "Django key",
        "Database password",
        "Transcription service token",
        "Engine token",
        "Mail relay password",
    ):
        assert f"<dt>{name}</dt>" in page, name
    assert "What the card opens" in page and "How this office gets releases" in page
    assert "Shown as set or missing. No value is ever shown here." in page


# The documents --------------------------------------------------------------------


def test_the_documents_say_the_same():
    spec = (ROOT / "docs/spec/SPEC-PHASE-1.md").read_text(encoding="utf-8")
    assert "on one line with the other five under a fold, More filters" in spec
    assert (
        "folded to one line" in spec and "Their names in the environment file" in spec
    )
    guide = (ROOT / "docs/admin-guide.md").read_text(encoding="utf-8")
    assert "More filters" in guide
    assert "Their names in the environment file" in guide
    assert "edited" in guide
    log = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "## v1.281.0" in log

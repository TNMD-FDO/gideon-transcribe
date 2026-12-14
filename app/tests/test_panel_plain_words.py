"""v1.275.0: the Panel in plainer words.

The drawing is docs/spec/mockups/phase-1-panel-plain-words.html (Phase 1
chapter 14). Nothing the Panel does changes; what its pages say does. The
rules checked here: the Status page names each program for what it is for
and says an error in plain words; no card repeats its heading; the Users
page's buttons say what they set, and Reassign has a label and a form of its
own under More; a settings page names the tray where it is, says "Users may"
throughout, puts "At once." first, and folds the fixed rules; the Queue says
when it is empty; the Audit log shows plain Category names while the stored
value stays; and the Audit log's filters stay put only beside the table.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from core import audit, panel, panel_pages, settings_store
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


def template(name: str) -> str:
    return " ".join(
        (APP / "templates" / "panel" / name).read_text(encoding="utf-8").split()
    )


def static(name: str) -> str:
    return (APP / "static" / name).read_text(encoding="utf-8")


def test_the_status_page_says_what_it_is_for():
    page = template("status.html")
    assert (
        "Whether each part of this installation is working. "
        "Read again every five seconds." in page
    )
    # No decision record's number and no talk of how the app is built.
    import re

    shown = re.sub(r"{% comment %}.*?{% endcomment %}", "", page)
    assert "ADR" not in shown
    assert "Docker socket" not in page
    assert "The programs the app is made of." in page
    # Every card says it is reading until its first answer.
    assert page.count("Reading...") >= 9


def test_each_service_has_a_plain_name_and_a_plain_error(monkeypatch):
    for key in ("app", "caddy", "tusd", "postgres", "whisperx", "workers"):
        assert key in panel_pages.SERVICE_TITLES, key
    assert panel_pages.SERVICE_TITLES["caddy"] == "Web server"
    assert panel_pages.SERVICE_TITLES["whisperx"] == "Transcription service"
    row = panel_pages._for_a_reader(
        {
            "name": "tusd",
            "state": "unreachable",
            "says": "<urlopen error [Errno 11001] getaddrinfo failed>",
        }
    )
    assert row["title"] == "Upload receiver"
    assert row["says"] == "its name was not found on the network"
    # The error itself is kept, for the pointer to show.
    assert "getaddrinfo failed" in row["raw"]
    refused = panel_pages._for_a_reader(
        {
            "name": "caddy",
            "state": "unreachable",
            "says": "[Errno 111] Connection refused",
        }
    )
    assert refused["says"] == "it is not accepting connections"
    # An error nobody has put into words is shown as it came.
    odd = panel_pages._for_a_reader(
        {"name": "caddy", "state": "unreachable", "says": "something new"}
    )
    assert odd["says"] == "something new" and "raw" not in odd
    # A healthy row is left alone.
    well = panel_pages._for_a_reader(
        {"name": "postgres", "state": "healthy", "says": "answering"}
    )
    assert well == {
        "name": "postgres",
        "state": "healthy",
        "says": "answering",
        "title": "Database",
    }


def test_the_status_script_repeats_no_heading_and_counts_in_words():
    text = static("panel-status.js")
    for gone in ('"Backup: "', '"Email: "', '"AI assistant: "', "job(s)", "part(s)"):
        assert gone not in text, gone
    assert 'counted(state.media.running, "media job", "media jobs")' in text
    assert "one.title || one.name" in text
    assert "one.raw" in text


@pytest.mark.django_db
def test_free_space_carries_its_thousands_mark(admin, client, monkeypatch):
    from core import uploads

    monkeypatch.setattr(uploads, "free_disk_bytes", lambda: 13721 * 1024**3)
    signed_in(client, admin)
    told = client.get(reverse("panel-status-lines")).json()
    assert told["storage"]["free"] == "13,721 GB"
    assert [one["title"] for one in told["services"]][:4] == [
        "The app",
        "Web server",
        "Upload receiver",
        "Database",
    ]


def test_the_users_page_buttons_say_what_they_set():
    page = template("users.html")
    for name in ("Set unit", "Set quota", "Set email"):
        assert f">{name}</button>" in page, name
    assert ">Set</button>" not in page
    assert "outside the tray" not in page
    assert "Never signed in" in page
    assert (
        "A user who has never signed in cannot be added to a case until they do."
        in page
    )
    # Block stays beside More when More is opened, in a current browser
    # (which lays out the box More's list sits in) and an older one.
    sheet = static("app.css")
    assert (
        ".user-acts .more-acts::details-content { order: 1; flex-basis: 100%; }"
        in sheet
    )
    assert ".user-acts .more-acts .menu { order: 1; }" in sheet
    # More stands before Block on the row.
    acts = page.split('class="row user-acts"', 1)[1]
    assert acts.index('<details class="more-acts">') < acts.index('value="block"')


@pytest.mark.django_db
def test_reassign_has_a_label_and_a_form_of_its_own(admin, client):
    settings_store.set_to("folder_management", True)
    other = User.objects.create(username="keeper", display_name="Keeper")
    signed_in(client, admin)
    page = client.get(reverse("panel-users")).content.decode()
    assert f'<label for="give-to-{other.username}">Give their cases to</label>' in page
    assert f'id="give-to-{other.username}" form="give-{other.username}"' in page
    # The form the box and the button belong to carries the token and
    # nothing else, so Enter in the box can only press Reassign.
    form = page.split(f'id="give-{other.username}">', 1)[1].split("</form>", 1)[0]
    assert "csrfmiddlewaretoken" in form and "<button" not in form
    assert 'placeholder="username" aria-label=' not in page


@pytest.mark.django_db
def test_a_settings_page_in_plain_words(admin, client):
    signed_in(client, admin)
    page = " ".join(
        client.get(reverse("panel-settings", args=["features"]))
        .content.decode()
        .split()
    )
    assert (
        "Changes wait in the tray at the top of the page until you press Apply." in page
    )
    assert "foot of the panel" not in page
    assert "People may" not in page
    assert page.count("Users may") >= 6
    # The fixed rules fold shut under their heading, with their count.
    count = len(panel.FIXED_RULES)
    assert (
        '<details class="fold-head mt28"> <summary><b>Fixed rules, not settings</b> '
        f'<span class="muted small">{count}, fixed in the app</span></summary>' in page
    )
    assert "Spoken language starts at Automatic; the other choices are" in page
    assert "Whisper&#x27;s own list" not in page and "Whisper's own list" not in page
    # The menu and the page's heading say which Cases page this is.
    assert (
        "> Case settings </a>" in page
        and "> Cases </a>"
        not in page.split('class="panel-shell', 1)[-1].split("</nav>", 1)[0]
    )
    cases = client.get(reverse("panel-settings", args=["cases"])).content.decode()
    assert "<h1>Case settings</h1>" in cases


def test_at_once_stands_first():
    for one in settings_store.DEFINITIONS.values():
        said = (one.when_changed or "").strip()
        assert not said.endswith("At once."), one.key
    assert dict(settings_store.PAGES)[settings_store.CASES] == "Case settings"


def test_the_queue_says_when_it_is_empty():
    page = template("queue.html")
    assert "Every job, newest first, and where it stands" in page
    assert "There is no priority" not in page
    assert "No jobs yet. " in static("panel-queue.js")
    # The rule itself is still said, among the fixed rules.
    assert "No Queue priority and no Pause." in panel.FIXED_RULES


@pytest.mark.django_db
def test_the_audit_log_shows_plain_category_names(admin, client):
    # Every category has a name, and only the page reads it.
    values = [v for k, v in vars(audit.Category).items() if not k.startswith("_")]
    assert sorted(values) == sorted(audit.CATEGORY_NAMES)
    assert audit.CATEGORY_NAMES[audit.Category.LLM] == "AI assistant"
    audit.write(
        audit.Category.LLM,
        "Engine tested",
        actor=admin,
        outcome=audit.Outcome.SUCCESS,
    )
    signed_in(client, admin)
    page = " ".join(client.get(reverse("panel-audit")).content.decode().split())
    assert '<option value="llm">AI assistant</option>' in page
    assert "<td>AI assistant</td>" in page and "<td>llm</td>" not in page
    assert "Who did what, and when." in page
    assert "Metadata only" not in page
    assert (
        '<summary><span class="small">What is never written here</span></summary>'
        in page
    )
    # The filter still asks by the stored word, and finds the row.
    found = client.get(reverse("panel-audit"), {"category": "llm"}).content.decode()
    assert "Engine tested" in found
    assert audit.Row.objects.filter(category="llm").exists()


def test_the_audit_filters_stay_put_only_beside_the_table():
    sheet = static("app.css")
    assert ".pane-filters { position: static; }" in sheet
    wide = sheet.split("@media (min-width: 1500px) {\n  .panes.audit {", 1)[1]
    assert (
        ".panes.audit .pane-filters { position: sticky; top: 12px; }"
        in wide.split("\n}", 1)[0]
    )
    assert sheet.count(".pane-filters { position: sticky") == 1


def test_reports_and_templates_say_at_once():
    for name in ("reports.html", "templates.html"):
        assert "outside the tray" not in template(name), name


def test_the_documents_say_the_same():
    spec = (ROOT / "docs" / "spec" / "SPEC-PHASE-1.md").read_text(encoding="utf-8")
    catalogue = (ROOT / "docs" / "spec" / "ADMIN-SETTINGS-CATALOGUE.md").read_text(
        encoding="utf-8"
    )
    guide = (ROOT / "docs" / "admin-guide.md").read_text(encoding="utf-8")
    assert "tray fixed at the top of the window" in spec
    assert "phase-1-panel-plain-words.html" in spec
    assert "Whisper's own list;" not in catalogue
    assert "People may" not in catalogue
    assert "a bar at the top of the window" in guide
    assert "the Case settings page" in guide
    assert (
        ROOT / "docs" / "spec" / "mockups" / "phase-1-panel-plain-words.html"
    ).exists()

"""v1.315.0: five small tidies to the Panel.

The drawing is docs/spec/mockups/phase-1-panel-five-tidies.html (Phase 1
chapter 14), built at the maintainer's "Build all five" of 2026-12-27. They
are the loose ends the Admin Panel review of 2026-12-14 left for the
maintainer to decide:

1. Four settings nothing read leave their pages (test_panel_transcription_
   words.py and test_panel_assistant_words.py hold those).
2. Picture record for summaries is folded into the Vision switch
   (test_panel_vision_words.py holds that, with its step of data).
3. The incident chat's starter questions join the Templates page, and each
   of the three lists says where it is offered.
4. Compare with the report is greyed while Chat is off, and a row under a
   greyed switch is greyed with it.
5. The Fixed rules fold says "user", as the rest of the Panel does.

This file holds 3, 4 and 5, and what the documents say of all five.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from core import audit, panel, settings_store, template_pages
from core.models import User
from django.urls import reverse
from tests.helpers import signed_in

APP = Path(panel.__file__).resolve().parent.parent
ROOT = APP.parent
PASSWORD = "a-long-enough-password"

SAYS = {
    "chat_starters": "Offered when a Chat on a recording&#x27;s page is empty.",
    "case_chat_starters": "Offered when a case chat is empty.",
    "incident_chat_starters": (
        "Offered when an incident chat is empty. It ships with these two."
    ),
}
SHIPS_WITH = "What happened, in order?\nWhere do the cameras disagree with the report?"


@pytest.fixture
def admin(db):
    who = User.objects.create_local_admin("it", PASSWORD)
    who.is_local = True
    who.admin_flag = True
    who.save()
    return who


def fold(page: str, key: str) -> str:
    return page.split(f'id="tpl-{key}"', 1)[1].split("</details>", 1)[0]


# 3. Starter questions --------------------------------------------------------


@pytest.mark.django_db
def test_the_templates_page_edits_all_three_lists_and_says_where_each_shows(
    admin, client
):
    signed_in(client, admin)
    assert template_pages.STARTERS == (
        "chat_starters",
        "case_chat_starters",
        "incident_chat_starters",
    )
    page = client.get(reverse("panel-templates")).content.decode()
    for key, line in SAYS.items():
        part = fold(page, key)
        assert f'<p class="muted small m0 mb8">{line}</p>' in part, key
        assert 'value="save"' in part, key
    # What is written for a list and what its fold shows are the same words,
    # and the inside words are gone from them.
    known = settings_store.DEFINITIONS
    for key in SAYS:
        said = known[key].what_it_does + known[key].when_changed
        assert known[key].when_changed == "", key
        for inside in ("viewer", "tray", "chips"):
            assert inside not in said, (key, inside)
    assert "Starter questions <span" in page and "(3)</span>" in page
    # The incident chat's list shows the two it ships with.
    assert "What happened, in order?" in fold(page, "incident_chat_starters")


@pytest.mark.django_db
def test_only_the_list_that_ships_with_questions_offers_reset(admin, client):
    signed_in(client, admin)
    page = client.get(reverse("panel-templates")).content.decode()
    assert "Reset to default" in fold(page, "incident_chat_starters")
    assert "Reset to default" not in fold(page, "chat_starters")
    assert "Reset to default" not in fold(page, "case_chat_starters")
    assert settings_store.DEFINITIONS["incident_chat_starters"].default == SHIPS_WITH
    assert settings_store.DEFINITIONS["chat_starters"].default == ""


@pytest.mark.django_db
def test_the_incident_list_is_saved_audited_and_put_back(admin, client):
    signed_in(client, admin)
    address = reverse("panel-starter-questions", args=["incident_chat_starters"])
    client.post(address, {"action": "save", "text": " Who arrived first? \n\n"})
    assert settings_store.lines_of("incident_chat_starters") == ["Who arrived first?"]
    row = audit.Row.objects.filter(object_id="incident_chat_starters").latest("pk")
    assert row.event == "Setting changed"
    assert row.details["note"] == "from the Templates page"
    page = client.get(reverse("panel-templates")).content.decode()
    assert "Who arrived first?" in fold(page, "incident_chat_starters")
    # Reset puts back what it ships with, whatever is in the box.
    client.post(address, {"action": "reset", "text": "ignored"})
    assert settings_store.get("incident_chat_starters") == SHIPS_WITH
    assert settings_store.is_at_default("incident_chat_starters")
    # A list that ships empty has no reset: the word saves the box as it is.
    other = reverse("panel-starter-questions", args=["chat_starters"])
    client.post(other, {"action": "reset", "text": "What was said about the car?"})
    assert settings_store.lines_of("chat_starters") == ["What was said about the car?"]


# 4. Greyed -------------------------------------------------------------------


@pytest.mark.django_db
def test_compare_with_the_report_is_greyed_while_chat_is_off():
    known = settings_store.DEFINITIONS["documents_compare"]
    assert known.what_it_does.endswith("Needs Chat, on the AI assistant page.")
    # The AI assistant ships Off, and the row says so.
    assert settings_store.greyed_because(known) == (
        "Greyed while AI assistant is off; the value is kept."
    )
    settings_store.set_to("assistant_available", True)
    assert settings_store.greyed_because(known) == ""
    settings_store.set_to("chat_available", False)
    assert settings_store.greyed_because(known) == (
        "Greyed while Chat is off; the value is kept."
    )
    # Its own switch above it still comes first.
    settings_store.set_to("documents", False)
    assert settings_store.greyed_because(known) == (
        "Greyed while Documents is off; the value is kept."
    )
    # The value is kept throughout.
    assert settings_store.get("documents_compare") is True


@pytest.mark.django_db
def test_a_row_under_a_greyed_switch_is_greyed_with_it():
    known = settings_store.DEFINITIONS
    settings_store.set_to("assistant_available", True)
    under = (
        "documents_compare_answer_tokens",
        "documents_compare_left_out_most",
        "documents_compare_time_seconds",
        "documents_compare_stills",
        "documents_compare_stills_most",
    )
    for key in under:
        assert settings_store.greyed_because(known[key]) == "", key
    # Until v1.315.0 these five stayed open with Documents off.
    settings_store.set_to("documents", False)
    for key in under:
        assert settings_store.greyed_because(known[key]) == (
            "Greyed while Documents is off; the value is kept."
        ), key
    settings_store.set_to("documents", True)
    settings_store.set_to("chat_available", False)
    for key in under:
        assert settings_store.greyed_because(known[key]) == (
            "Greyed while Chat is off; the value is kept."
        ), key
    # A switch's own reason still comes before the one above it.
    settings_store.set_to("chat_available", True)
    settings_store.set_to("documents_compare_stills", False)
    assert settings_store.greyed_because(known["documents_compare_stills_most"]) == (
        "Greyed while Stills in Comparison to Word is off; the value is kept."
    )


@pytest.mark.django_db
def test_the_documents_page_draws_them_closed_and_never_reads_them_back(admin, client):
    signed_in(client, admin)
    settings_store.set_to("assistant_available", True)
    settings_store.set_to("chat_available", False)
    page = client.get(reverse("panel-settings", args=["documents"])).content.decode()
    for key in ("documents_compare", "documents_compare_answer_tokens"):
        row = page.split(f'id="row-{key}"', 1)[0].rsplit("<div", 1)[1]
        assert "greyed" in row, key
        rest = page.split(f'id="row-{key}"', 1)[1].split('<div class="arow', 1)[0]
        assert "Greyed while Chat is off; the value is kept." in rest, key
        assert " disabled" in rest, key
    # A closed switch is not submitted, and must not be read back as Off.
    client.post(
        reverse("panel-edit", args=["documents"]), {"documents": "on"}, follow=True
    )
    assert "documents_compare" not in client.session.get(panel.TRAY, {})
    assert settings_store.get("documents_compare") is True


# 5. Fixed rules --------------------------------------------------------------


def test_the_fixed_rules_say_user_and_hold_the_two_new_lines():
    rules = panel.FIXED_RULES
    assert len(rules) == 18
    said = " ".join(rules)
    assert "person" not in said
    for line in (
        "One unfinished Batch per user, Admins included.",
        "One sign-in per user at a time; the newest wins.",
        "The storage warning past 80% of a user's space.",
        "On the Upload page, Tell the speakers apart and Translate to English "
        "start unticked.",
        "Every recording gets the Standard audio clean-up.",
    ):
        assert line in rules, line


@pytest.mark.django_db
def test_every_settings_page_prints_the_fold(admin, client):
    signed_in(client, admin)
    page = client.get(reverse("panel-settings", args=["limits"])).content.decode()
    assert "18, fixed in the app" in page
    assert "The storage warning past 80% of a user&#x27;s space." in page


# The documents ---------------------------------------------------------------


def test_the_documents_say_the_same():
    spec = (ROOT / "docs/spec/SPEC-PHASE-1.md").read_text(encoding="utf-8")
    vision = (ROOT / "docs/spec/SPEC-PHASE-4.md").read_text(encoding="utf-8")
    catalogue = (ROOT / "docs/spec/ADMIN-SETTINGS-CATALOGUE.md").read_text(
        encoding="utf-8"
    )
    guide = (ROOT / "docs/admin-guide.md").read_text(encoding="utf-8")
    log = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    drawing = "docs/spec/mockups/phase-1-panel-five-tidies.html"
    assert drawing in spec
    assert "- **2026-12-28, v1.315.0, at the maintainer's word**" in spec
    assert "v1.315.0" in vision and "folded into the Vision switch" in vision
    assert "## v1.315.0, 2026-12-28" in log
    section = log.split("## v1.315.0, 2026-12-28", 1)[1].split("\n## v", 1)[0]
    assert "Models: unchanged" in section and "Database: " in section
    # The rows that left are out of the catalogue's tables, and it says why.
    for name in (
        "| Diarization ticked by default |",
        '| "Translate to English" ticked by default |',
        "| Preprocessing profile |",
        "| Speaker suggestion method |",
        "| Picture record for summaries |",
    ):
        assert name not in catalogue, name
    assert "left their pages in v1.315.0" in catalogue
    assert "the incident chat's list had no page until then" in catalogue
    assert "Greyed while Chat is off" in catalogue
    assert "v1.315.0" in guide
    assert (ROOT / drawing).exists()

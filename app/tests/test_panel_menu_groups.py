"""v1.282.0: the Panel's menu in groups.

The drawing is docs/spec/mockups/phase-1-panel-menu-groups.html (Phase 1
chapter 14; finding 9, in its second part, of the Admin Panel review of
2026-12-14). The rules checked here: the fifteen settings links stand in
four groups under Settings, each page in exactly one; a group is drawn open
and the page folds the ones the Admin is not in when the whole menu does not
fit in the window; a folded group carries the numbers of the pages inside
it; under 900 pixels the menu is the row of chips it was.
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

GROUPS = [
    ("Transcription", ["Transcription defaults", "Speakers", "Notices"]),
    ("AI assistant", ["AI assistant", "Vision", "Templates"]),
    ("Cases", ["Case settings", "Incidents", "Documents"]),
    (
        "Office",
        [
            "Features",
            "Limits",
            "Sign-in and directory",
            "Email",
            "Appearance",
            "Audit settings",
        ],
    ),
]


@pytest.fixture
def admin(db):
    who = User.objects.create_local_admin("it", PASSWORD)
    who.is_local = True
    who.admin_flag = True
    who.save()
    return who


def menu_of(page: str) -> str:
    start = page.index('<nav class="rail">')
    return page[start : page.index("</nav>", start)]


def folds_of(menu: str) -> list[tuple[str, str, str]]:
    """Each group as (its classes, its name's button, its pages)."""
    return re.findall(
        r'<div class="(rail-fold[^"]*)">\s*'
        r"(<button .*?</button>)\s*"
        r'<div class="rail-fold-pages">(.*?)</div>\s*</div>',
        menu,
        re.S,
    )


def names_in(html: str) -> list[str]:
    return [
        found.strip()
        for found in re.findall(r"<a [^>]*>\s*([^<]+?)\s*(?:<|</a>)", html)
    ]


def test_the_settings_pages_stand_in_four_groups():
    assert [
        (heading, [name for name, _ in pages])
        for heading, pages in panel.settings_folds()
    ] == GROUPS
    # Every settings page, and Templates, is in exactly one group.
    placed = [key for _, pages in panel.settings_folds() for _, key in pages]
    assert sorted(placed) == sorted(
        [key for key, _ in settings_store.PAGES] + ["panel-templates"]
    )
    assert len(placed) == len(set(placed)) == 15
    # And every key a group names is a page that exists.
    assert {key for _, keys in panel.SETTINGS_FOLDS for key in keys} == set(placed)


def test_a_page_no_group_names_is_still_in_the_menu(monkeypatch):
    monkeypatch.setattr(
        panel,
        "RAIL",
        [
            (
                group,
                pages + [("A new page", "panel-status")]
                if group == "Settings"
                else pages,
            )
            for group, pages in panel.RAIL
        ],
    )
    last_heading, last_pages = panel.settings_folds()[-1]
    assert last_heading == "Office" and last_pages[-1] == ("A new page", "panel-status")


def test_the_menu_draws_the_groups_under_settings(admin, client):
    signed_in(client, admin)
    page = client.get(reverse("panel-status")).content.decode()
    menu = menu_of(page)
    # The four headings stay, in their order; the groups are under Settings.
    assert re.findall(r'<div class="grp">(.*?)</div>', menu) == [
        "Overview",
        "Settings",
        "Server",
        "Help",
    ]
    settings = menu[menu.index(">Settings</div>") : menu.index(">Server</div>")]
    folds = folds_of(settings)
    assert len(folds) == len(folds_of(menu)) == 4
    for (classes, button, pages), (heading, names) in zip(folds, GROUPS, strict=True):
        # Drawn open: a browser without scripts shows every page.
        assert classes == "rail-fold"
        assert button.startswith(
            '<button type="button" class="rail-fold-name" aria-expanded="true">'
        )
        assert re.sub(r"<[^>]+>", "", button) == heading
        assert names_in(pages) == names
    # Nothing else moved: the same links, each once; Endpoints joined them
    # after Users (Phase 13 chapter 17).
    assert names_in(menu) == (
        ["Status", "Reports", "Queue", "Usage", "Users", "Endpoints", "Audit log"]
        + [name for _, names in GROUPS for name in names]
        + [
            "Installation",
            "Maintenance",
            "Admin guide",
            "User guide",
            "Back to the app",
        ]
    )
    # No address changed.
    assert f'href="{reverse("panel-settings", args=["limits"])}"' in settings
    assert f'href="{reverse("panel-templates")}"' in settings


def test_the_group_holding_the_page_is_marked(admin, client):
    signed_in(client, admin)
    where = {
        reverse("panel-settings", args=["limits"]): "Office",
        reverse("panel-settings", args=["vision"]): "AI assistant",
        reverse("panel-templates"): "AI assistant",
        reverse("panel-settings", args=["cases"]): "Cases",
        reverse("panel-settings", args=["notices"]): "Transcription",
        reverse("panel-status"): None,
        reverse("panel-installation"): None,
    }
    for url, group in where.items():
        menu = menu_of(client.get(url).content.decode())
        marked = [
            re.sub(r"<[^>]+>", "", button)
            for classes, button, _ in folds_of(menu)
            if classes == "rail-fold has-here"
        ]
        assert marked == ([group] if group else []), url
        assert menu.count('class="on"') == 1, url
        assert f'<a href="{url}" class="on">' in menu, url


def test_a_group_carries_the_numbers_of_its_pages(admin, client, monkeypatch):
    signed_in(client, admin)
    waiting = {settings_store.LIMITS: 2, settings_store.EMAIL: 1}
    monkeypatch.setattr(panel, "waiting_on", lambda page, tray: waiting.get(page, 0))
    monkeypatch.setattr(panel, "_requests_waiting", lambda: 3)
    menu = menu_of(client.get(reverse("panel-status")).content.decode())
    buttons = {
        re.sub(r"<[^>]+>|\d", "", button): button for _, button, _ in folds_of(menu)
    }
    assert (
        '<span class="cnt" title="Changes waiting in the tray">3</span></button>'
        in buttons["Office"]
    )
    assert (
        '<span class="cnt warn" title="Requests waiting for an Admin">3</span></button>'
        in buttons["AI assistant"]
    )
    assert "cnt" not in buttons["Transcription"] and "cnt" not in buttons["Cases"]
    # The pages inside keep their own numbers, as before.
    assert menu.count('<span class="cnt">2</span>') == 1
    assert menu.count('<span class="cnt">1</span>') == 1
    assert (
        menu.count(
            '<span class="cnt warn" title="Requests waiting for an Admin">3</span>'
        )
        == 2
    )


def test_the_page_folds_the_groups_when_the_menu_does_not_fit():
    base = (APP / "templates/panel/base.html").read_text(encoding="utf-8")
    script = base[base.index("<script>") : base.index("</script>")]
    # Every group open first; under 900 pixels (the row of chips) nothing folds.
    assert "every(function () { return true; });" in script
    assert "if (window.innerWidth < 900) { return; }" in script
    # The menu's length is to the foot of its last link, against what the
    # window shows of it with the page at its top.
    assert "last.offsetTop + last.offsetHeight + 12 > room()" in script
    assert "menu.parentNode.getBoundingClientRect().top + window.scrollY" in script
    assert (
        'every(function (fold) { return fold.classList.contains("has-here"); });'
        in script
    )
    # A name is pressed to fold or open its group, and says which it is.
    assert 'event.target.closest(".rail-fold-name")' in script
    assert 'setAttribute("aria-expanded", open ? "true" : "false")' in script
    assert 'window.addEventListener("resize", fit);' in script
    # The menu moves to the current page's link only when it is out of view.
    assert "here.offsetTop + here.offsetHeight > room()" in script
    # One link's markup, drawn in a group or out of one.
    assert base.count('{% include "panel/_rail_link.html" %}') == 2


def test_the_stylesheet_has_the_groups_rules():
    css = (APP / "static/app.css").read_text(encoding="utf-8")
    for rule in (
        ".rail-fold { display: flex; flex-direction: column; gap: 2px; }",
        '.rail-fold-name[aria-expanded="true"]::before { transform: rotate(90deg); }',
        ".rail-fold:not(.shut) > .rail-fold-name .cnt { display: none; }",
        ".rail-fold.has-here.shut > .rail-fold-name { color: var(--accent); }",
        ".rail-fold-pages > a { padding-left: 27px; }",
        ".rail-fold.shut > .rail-fold-pages { display: none; }",
        ".rail a .cnt.warn, .rail-fold-name .cnt.warn "
        "{ color: var(--warn); font-weight: 600; opacity: 1; }",
        # The row of chips: every page a chip, and no group names.
        "  .panel-shell .rail .rail-fold, .panel-shell .rail .rail-fold-pages, "
        ".panel-shell .rail .rail-fold.shut > .rail-fold-pages { display: contents; }",
        "  .panel-shell .rail .rail-fold-name { display: none; }",
    ):
        assert rule in css, rule
    # The chips' rules come after the groups', so a folded group is still chips.
    assert css.index(
        "  .panel-shell .rail .rail-fold-name { display: none; }"
    ) > css.index(".rail-fold.shut > .rail-fold-pages { display: none; }")


def test_the_documents_say_the_same():
    spec = (ROOT / "docs/spec/SPEC-PHASE-1.md").read_text(encoding="utf-8")
    guide = (ROOT / "docs/admin-guide.md").read_text(encoding="utf-8")
    log = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "docs/spec/mockups/phase-1-panel-menu-groups.html" in spec
    assert (
        "| Settings | In four groups: Transcription (Transcription defaults, "
        "Speakers, Notices); AI assistant (AI assistant, Vision, Templates); "
        "Cases (Case settings, Incidents, Documents); Office (Features, Limits, "
        "Sign-in and directory, Email, Appearance, Audit settings) |"
    ) in spec
    assert "the groups the Admin is not in fold to their names" in spec
    assert "Transcription, AI assistant, Cases and Office" in guide
    assert "## v1.282.0" in log
    assert (ROOT / "docs/spec/mockups/phase-1-panel-menu-groups.html").exists()

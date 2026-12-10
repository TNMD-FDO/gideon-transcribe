"""The Panel's bars float at the top (v1.181.0, at the maintainer's word).

The tray's bar stands above the page's title, one line with Apply and the
changes folded under their count; a settings page carries the edits bar
and its form the id the bar's button names.
"""

from __future__ import annotations

import pytest
from core.models import User
from django.urls import reverse
from tests.helpers import signed_in

PASSWORD = "a-long-enough-password"


@pytest.fixture
def admin(db):
    return User.objects.create_local_admin("bars-admin", PASSWORD)


def test_the_tray_bar_stands_above_the_title_and_folds_its_changes(admin, client):
    signed_in(client, admin)
    page = client.get(reverse("panel-settings", args=["cases"])).content.decode()
    assert 'id="tray-bar"' not in page
    assert 'id="edits-bar"' in page and 'form="settings-form"' in page
    assert 'id="settings-form"' in page
    # A change put in the tray: the bar, above the title, folded.
    client.post(reverse("panel-edit", args=["cases"]), {"folder_management": "on"})
    page = client.get(reverse("panel-settings", args=["cases"])).content.decode()
    assert 'id="tray-bar"' in page
    assert page.index('id="tray-bar"') < page.index("<h1>")
    assert "change waiting in the tray" in page
    assert '<details class="grow">' in page and "Apply</button>" in page


def test_a_list_nobody_touched_is_not_put_in_the_tray(admin, client):
    """Until v1.266.1 a browser's line endings made an untouched list read
    as a change: lowering one number on the Cases page put three in the tray."""
    from core import panel, settings_store

    signed_in(client, admin)
    # With Cases on, or the page's rows are greyed and never read back.
    settings_store.set_to("folder_management", True)
    types = settings_store.get("recording_types")
    roles = settings_store.get("speaker_roles")
    assert "\n" in types and "\r" not in types

    def post(**changed):
        # The whole form goes, as a browser sends it: every row as it
        # stands, a switch only when it is on, and lines ended CRLF.
        form = {}
        for known in settings_store.page_settings("cases"):
            now = settings_store.get(known.key)
            if known.kind == settings_store.TOGGLE:
                if now:
                    form[known.key] = "on"
            else:
                form[known.key] = str(now).replace("\n", "\r\n")
        return client.post(reverse("panel-edit", args=["cases"]), {**form, **changed})

    post(retention_days="45")
    tray = client.session[panel.TRAY]
    assert set(tray) == {"retention_days"}
    # A list that was changed still goes, and is kept with plain line ends.
    post(recording_types=types.replace("\n", "\r\n") + "\r\nSite visit")
    tray = client.session[panel.TRAY]
    assert tray["recording_types"] == types + "\nSite visit"
    assert "speaker_roles" not in tray
    # One stored the old way reads back plain, and so matches the form.
    settings_store.Setting.objects.update_or_create(
        key="speaker_roles",
        defaults={"text": roles.replace("\n", "\r\n"), "value": None},
    )
    assert settings_store.get("speaker_roles") == roles
    assert settings_store.is_at_default("speaker_roles")
    post()
    assert "speaker_roles" not in client.session[panel.TRAY]

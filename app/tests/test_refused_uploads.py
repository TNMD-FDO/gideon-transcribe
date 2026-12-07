"""Refused uploads go (v1.181.0, at the maintainer's word).

A refused upload's row says when it goes by itself and carries Remove; the
case's Recordings tab counts them and offers Remove all refused; the hourly
sweep removes the ones older than the week, by the sweeper, with the audit
row every removal writes.
"""

from __future__ import annotations

import datetime as dt
import json

import pytest
from core import lifecycle, settings_store, uploads
from core.audit import Row
from core.cases import Case
from core.models import User
from core.recordings import REFUSED_KEPT_DAYS, Batch, MediaState, Recording, Refusal
from django.conf import settings as django_settings
from django.utils import timezone
from tests.helpers import signed_in

PASSWORD = "a-long-enough-password"


@pytest.fixture(autouse=True)
def switches(db):
    settings_store.set_to("folder_management", True)


@pytest.fixture
def owner(db):
    return User.objects.create_local_admin("refused-owner", PASSWORD)


@pytest.fixture
def a_case(owner):
    return Case.objects.create(owner=owner, name="Harbour Street stop")


def a_recording(owner, case, title, *, refused=False, days_ago=0):
    one = Recording.objects.create(
        batch=Batch.objects.create(user=owner),
        user=owner,
        case=case,
        title=title,
        original_filename=f"{title}.mp4",
        media_state=MediaState.REJECTED if refused else MediaState.READY,
        refusal_class=Refusal.NO_AUDIO if refused else "",
        failure_message="The file has no sound." if refused else "",
        duration_seconds=0.0 if refused else 600.0,
    )
    if days_ago:
        Recording.objects.filter(pk=one.pk).update(
            created=timezone.now() - dt.timedelta(days=days_ago)
        )
        one.refresh_from_db()
    return one


def test_the_tab_says_how_many_were_refused_and_each_row_when_it_goes(
    owner, a_case, client
):
    good = a_recording(owner, a_case, "BWC1-1")
    bad = a_recording(owner, a_case, "Silent clip", refused=True)
    signed_in(client, owner)
    page = client.get(f"/case/{a_case.pk}").content.decode()
    assert "1 upload in this case was refused and is still listed" in page
    assert "Remove all refused" in page
    when = bad.created + dt.timedelta(days=REFUSED_KEPT_DAYS)
    goes = f"{when.day} {when:%b}"
    assert f"goes by itself on {goes}" in page
    assert f'data-refused="1" data-recording="{bad.pk}"' in page
    assert f'data-refused="1" data-recording="{good.pk}"' not in page
    # My recordings says it too, for a refused upload outside any case.
    loose = a_recording(owner, None, "Loose silent clip", refused=True)
    mine = client.get("/recordings").content.decode()
    assert loose.title in mine and f"goes by itself on {goes}" in mine
    # Nothing refused: no line.
    bad.delete()
    page = client.get(f"/case/{a_case.pk}").content.decode()
    assert "refused and" not in page


def test_remove_all_refused_takes_only_the_refused_ones(owner, a_case, client):
    good = a_recording(owner, a_case, "BWC1-1")
    a_recording(owner, a_case, "Silent clip", refused=True)
    a_recording(owner, a_case, "Empty clip", refused=True)
    signed_in(client, owner)
    answer = client.post(f"/case/{a_case.pk}/refused/remove")
    assert answer.status_code == 302 and answer["Location"].endswith("?tab=recordings")
    assert list(a_case.recordings.values_list("title", flat=True)) == ["BWC1-1"]
    assert good.pk == a_case.recordings.get().pk
    rows = Row.objects.filter(event="Recording deleted")
    assert rows.count() == 2 and {row.details.get("cause") for row in rows} == {
        "refused"
    }


def test_the_sweep_removes_refused_rows_older_than_the_week(owner, a_case):
    fresh = a_recording(owner, a_case, "Refused today", refused=True)
    old = a_recording(owner, a_case, "Refused last week", refused=True, days_ago=8)
    kept_good = a_recording(owner, a_case, "Old but fine", days_ago=30)
    assert lifecycle.sweep_refused() == 1
    titles = set(a_case.recordings.values_list("title", flat=True))
    assert titles == {fresh.title, kept_good.title}
    assert not Recording.objects.filter(pk=old.pk).exists()
    row = Row.objects.get(event="Recording deleted")
    assert row.details.get("cause") == "refused" and row.actor_user_id is None
    # Nothing older now: nothing swept.
    assert lifecycle.sweep_refused() == 0


# Refused before a byte arrives (v1.255.1) --------------------------------------
#
# The hook's refusal is the Recording's own state. The row used to go on
# saying "uploading" for ten minutes, holding the person's one Batch open.

GB = 1024**3


@pytest.fixture
def room(monkeypatch):
    """A disk with room and a person 49 GB into a quota the test sets."""
    space = {"quota": 50 * GB}
    monkeypatch.setattr(uploads, "free_disk_bytes", lambda: 500 * GB)
    monkeypatch.setattr(uploads, "used_bytes", lambda user: 49 * GB)
    monkeypatch.setattr(uploads, "quota_bytes", lambda user: space["quota"])
    return space


def uploading(owner, title="Interview room 2"):
    return Recording.objects.create(
        batch=Batch.objects.create(user=owner),
        user=owner,
        title=title,
        original_filename=f"{title}.mp4",
        media_state=MediaState.UPLOADING,
    )


def may_it_start(client, recording, size=3 * GB):
    body = {
        "Type": "pre-create",
        "Event": {
            "Upload": {
                "ID": "abc",
                "Size": size,
                "MetaData": {"recording": str(recording.pk)},
            },
            "HTTPRequest": {
                "Header": {
                    "Cookie": [
                        f"{django_settings.SESSION_COOKIE_NAME}={client.session.session_key}"
                    ]
                }
            },
        },
    }
    return client.post(
        "/upload-hook/",
        json.dumps(body),
        "application/json",
        HTTP_HOOK_NAME="pre-create",
    ).json()


def test_a_refusal_before_upload_is_the_recordings_own_state(owner, client, room):
    signed_in(client, owner)
    one = uploading(owner)
    told = may_it_start(client, one)
    assert told["RejectUpload"] is True
    said = json.loads(told["HTTPResponse"]["Body"])
    assert said["reason_class"] == Refusal.QUOTA_EXCEEDED

    one.refresh_from_db()
    # Refused, with the words the browser was given, and not "uploading".
    assert one.media_state == MediaState.REJECTED
    assert one.refusal_class == Refusal.QUOTA_EXCEEDED
    assert one.failure_message == said["error"]
    assert "52" in one.failure_message and "50" in one.failure_message
    # The person's one Batch is not held open by it.
    assert Batch.unfinished_for(owner) is None
    # Both rows the specification names.
    refused = Row.objects.get(event="upload rejected")
    assert refused.reason_class == Refusal.QUOTA_EXCEEDED
    assert refused.object_id == str(one.pk)
    told_system = Row.objects.get(event="quota refused an upload")
    assert told_system.actor_kind == "system"
    assert told_system.details["size_bytes"] == 3 * GB
    # It is listed as the other refused uploads are.
    mine = client.get("/recordings").content.decode()
    assert one.title in mine and "goes by itself on" in mine


def test_try_again_puts_a_refused_upload_back_once_there_is_room(owner, client, room):
    signed_in(client, owner)
    one = uploading(owner)
    may_it_start(client, one)
    Recording.objects.filter(pk=one.pk).update(
        created=timezone.now() - dt.timedelta(minutes=25)
    )
    # Still no room: refused again, and it stays refused.
    assert may_it_start(client, one)["RejectUpload"] is True
    one.refresh_from_db()
    assert one.media_state == MediaState.REJECTED
    assert Row.objects.filter(event="upload rejected").count() == 2

    room["quota"] = 60 * GB
    assert "RejectUpload" not in may_it_start(client, one)
    one.refresh_from_db()
    assert one.media_state == MediaState.UPLOADING
    assert one.refusal_class == "" and one.failure_message == ""
    assert Batch.unfinished_for(owner) == one.batch
    # The ten-minute rule counts from now: its first byte is only now on
    # its way, so the sweep leaves it.
    assert timezone.now() - one.created < dt.timedelta(minutes=1)
    assert uploads.drop_abandoned() == 0
    assert Recording.objects.filter(pk=one.pk).exists()


def test_try_again_waits_for_a_batch_started_since(owner, client, room):
    signed_in(client, owner)
    one = uploading(owner)
    may_it_start(client, one)
    other = uploading(owner, "Lobby camera")
    room["quota"] = 60 * GB
    told = may_it_start(client, one)
    assert told["RejectUpload"] is True
    assert (
        json.loads(told["HTTPResponse"]["Body"])["reason_class"]
        == Refusal.BATCH_IN_PROGRESS
    )
    one.refresh_from_db()
    other.refresh_from_db()
    assert one.media_state == MediaState.REJECTED
    assert other.media_state == MediaState.UPLOADING


def test_an_upload_refused_after_it_arrived_is_not_put_back(owner, client, room):
    signed_in(client, owner)
    one = uploading(owner)
    Recording.objects.filter(pk=one.pk).update(
        media_state=MediaState.REJECTED, refusal_class=Refusal.NO_AUDIO
    )
    room["quota"] = 60 * GB
    told = may_it_start(client, one)
    assert told["RejectUpload"] is True
    one.refresh_from_db()
    assert one.media_state == MediaState.REJECTED
    assert one.refusal_class == Refusal.NO_AUDIO

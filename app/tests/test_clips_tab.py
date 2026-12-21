"""v1.305.0: the Case's Clips tab is a list with a pane, not a table.

The rules checked here (Phase 2 chapter 6, "The Clips tab"): every Clip of the
Case has a row with the frame at its first moment (a sound mark for a Clip of
sound alone) and keeps the address a link to one Clip uses; the rows stand in
the order things happened where the Recordings' clocks say so, under a
heading for each day, with the Clips of no known day after them; the words
said in a Clip's span are on the page for the pane and the find box, the
English where one was written; a chip is drawn only when it stands for a
Clip; Rename, Re-render and Delete are offered by the same rules as before;
no Downloaded mark is shown; the ticked Clips come down as one zip, one audit
row each, and never a Clip of another Case; and the whole list costs the
same handful of queries however many Clips it has.
"""

from __future__ import annotations

import datetime
import io
import zipfile
from pathlib import Path

import pytest
from core import clips_tab, settings_store
from core.audit import Row
from core.cases import Case
from core.clips import Clip, RenderState
from core.jobs import Segment, Transcript
from core.models import User
from core.recordings import Batch, MediaState, Recording
from django.db import connection
from django.test.utils import CaptureQueriesContext
from tests.helpers import signed_in

APP = Path(__file__).resolve().parents[1]


@pytest.fixture
def owner(db):
    return User.objects.from_directory("jsmith", display_name="J Smith")


@pytest.fixture
def colleague(db):
    return User.objects.from_directory("mjones", display_name="M Jones")


@pytest.fixture
def a_case(owner):
    settings_store.set_to("clips_available", True)
    settings_store.set_to("folder_management", True)
    return Case.objects.create(owner=owner, name="Ramirez")


def a_recording(person, case, title="Stop", video=False, day=None, second=None):
    recording = Recording.objects.create(
        batch=Batch.objects.create(user=person),
        user=person,
        case=case,
        title=title,
        original_filename="stop.mp4" if video else "call.m4a",
        media_state=MediaState.READY,
        playback_ready=True,
        clock_date=day,
        clock_start=second,
    )
    recording.folder.mkdir(parents=True, exist_ok=True)
    # A Recording with a picture is one whose playback file is an mp4.
    if video:
        (recording.folder / "playback.mp4").write_bytes(b"not really a film")
    return recording


def a_clip(recording, person, title, start=0.0, length=5.0, state=RenderState.READY):
    clip = Clip.objects.create(
        recording=recording,
        user=person,
        title=title,
        start=start,
        end=start + length,
        state=state,
        include_excerpt=False,
    )
    if state == RenderState.READY:
        clip.folder.mkdir(parents=True, exist_ok=True)
        clip.path.write_bytes(b"not really a file")
    return clip


def said(recording, *lines):
    transcript = Transcript.objects.create(recording=recording, language="en")
    for start, end, speaker, text in lines:
        Segment.objects.create(
            transcript=transcript, start=start, end=end, speaker=speaker, text=text
        )
    return transcript


def the_tab(client, case) -> str:
    return client.get(f"/case/{case.pk}?tab=clips").content.decode()


def names_in(answer) -> list[str]:
    body = b"".join(answer.streaming_content) if answer.streaming else answer.content
    return sorted(zipfile.ZipFile(io.BytesIO(body)).namelist())


# The rows ---------------------------------------------------------------------------


def test_every_clip_has_a_row_with_its_picture_or_a_sound_mark(a_case, owner, client):
    camera = a_recording(owner, a_case, "Camera", video=True)
    call = a_recording(owner, a_case, "Call")
    seen = a_clip(camera, owner, "Seen", start=12.0)
    heard = a_clip(call, owner, "Heard")
    signed_in(client, owner)
    page = the_tab(client, a_case)

    # The address a search hit and My clips link to.
    assert f'id="clip-{seen.pk}"' in page and f'id="clip-{heard.pk}"' in page
    # The frame at the clip's first moment, asked for only when it is in view.
    assert (
        f'<img src="/recording/{camera.pk}/still?t=12" alt="" loading="lazy">' in page
    )
    assert f"/recording/{call.pk}/still" not in page
    assert '<span class="pill small">sound only</span>' in page
    # Nothing of a clip's file is fetched until Play is pressed.
    assert page.count('preload="none"') == 2 and "autoplay" not in page
    # A table no longer.
    assert "clips-tbl" not in page and "2 clips in this case." in page
    # A case's tab never says whether a clip was downloaded.
    assert "ownloaded" not in page.split('id="ct-list"')[1].split('id="ct-pane"')[0]


def test_the_kinds_are_told_apart(a_case, owner, colleague):
    camera = a_recording(owner, a_case, "Camera", video=True)
    call = a_recording(owner, a_case, "Call")
    one = a_clip(camera, owner, "One")
    sound = a_clip(call, colleague, "Sound")
    many = a_clip(camera, owner, "Many")
    Clip.objects.filter(pk=many.pk).update(
        picture={"cameras": [{"id": "a"}, {"id": "b"}], "layout": "grid"}
    )
    many.refresh_from_db()
    assert clips_tab.kind_of(one) == clips_tab.ONE
    assert clips_tab.kind_of(sound) == clips_tab.SOUND
    assert clips_tab.kind_of(many) == clips_tab.MANY

    counted = clips_tab.counts(clips_tab.rows(a_case, owner))
    assert (counted["all"], counted["one"], counted["many"], counted["sound"]) == (
        3,
        1,
        1,
        1,
    )
    assert counted["mine"] == 2 and counted["ready"] == 3


def test_a_chip_is_drawn_only_when_it_stands_for_a_clip(a_case, owner, client):
    call = a_recording(owner, a_case, "Call")
    a_clip(call, owner, "Heard")
    signed_in(client, owner)
    page = the_tab(client, a_case)
    assert 'data-ct-filter="all">All (1)</button>' in page
    assert 'data-ct-filter="sound">Sound only (1)</button>' in page
    for absent in ("one", "many", "stale", "failed"):
        assert f'data-ct-filter="{absent}"' not in page
    # Every clip is the asker's own, so Saved by me would say nothing.
    assert 'data-ct-filter="mine"' not in page


# The order things happened ------------------------------------------------------------


def test_the_rows_stand_in_the_order_things_happened(a_case, owner, client):
    day = datetime.date(2025, 11, 6)
    # 20:25:00 and 20:27:00 on the cameras' own clocks.
    first = a_recording(owner, a_case, "Zulu", video=True, day=day, second=73500.0)
    second = a_recording(owner, a_case, "Alpha", video=True, day=day, second=73620.0)
    unknown = a_recording(owner, a_case, "No clock")
    late = a_clip(second, owner, "Late", start=600.0)  # 20:37:00
    early = a_clip(first, owner, "Early", start=194.0)  # 20:28:14
    middle = a_clip(second, owner, "Middle", start=60.0)  # 20:27:00 + 60 s = 20:28:00
    adrift = a_clip(unknown, owner, "Adrift")

    assert clips_tab.when_of(early) == (day, "20:28:14")
    assert clips_tab.when_of(adrift) == (None, "")
    assert clips_tab.day_words(day) == "Thursday 6 November 2025"

    titles = [row["title"] for row in clips_tab.rows(a_case, owner)]
    assert titles == ["Middle", "Early", "Late", "Adrift"]
    assert middle.pk and late.pk

    signed_in(client, owner)
    page = the_tab(client, a_case)
    assert page.index("Thursday 6 November 2025") < page.index("No day known")
    assert page.count('class="ct-head"') == 2
    assert '<span class="mono">20:28:14</span>' in page


def test_a_clip_that_runs_past_midnight_starts_on_the_next_day(a_case, owner):
    day = datetime.date(2025, 11, 6)
    night = a_recording(owner, a_case, "Night", video=True, day=day, second=86000.0)
    clip = a_clip(night, owner, "After midnight", start=1000.0)
    assert clips_tab.when_of(clip) == (datetime.date(2025, 11, 7), "00:10:00")


def test_an_incident_clip_takes_the_clock_burned_at_its_first_frame(a_case, owner):
    day = datetime.date(2025, 11, 6)
    sound = a_recording(owner, a_case, "Sound camera", video=True, day=day, second=0.0)
    clip = a_clip(sound, owner, "Wall", start=30.0)
    Clip.objects.filter(pk=clip.pk).update(
        picture={"cameras": [{"id": "a"}, {"id": "b"}], "clock": 73865.0}
    )
    clip.refresh_from_db()
    assert clips_tab.when_of(clip) == (day, "20:31:05")


# The words said -----------------------------------------------------------------------


def test_the_words_said_in_the_span_are_on_the_page(a_case, owner, client):
    call = a_recording(owner, a_case, "Call")
    said(
        call,
        (0.0, 4.0, "Rowe", "Before the clip."),
        (9.0, 12.0, "Rowe", "Can I see the insurance card?"),
        (12.0, 14.0, "Sam", "One second."),
        (30.0, 34.0, "Rowe", "After the clip."),
    )
    Segment.objects.filter(text="One second.").update(english="A moment.")
    clip = a_clip(call, owner, "The card", start=10.0, length=5.0)

    row = clips_tab.rows(a_case, owner)[0]
    assert [line["words"] for line in row["said"]] == [
        "Can I see the insurance card?",
        "A moment.",
    ]
    # Counted from the clip's own start, for lighting the line as it plays.
    assert row["said"][0]["from"] == "0.00" and row["said"][0]["until"] == "2.00"
    assert row["said"][1]["from"] == "2.00" and row["said"][1]["t"] == "00:00:12"
    assert clip.pk

    signed_in(client, owner)
    page = the_tab(client, a_case)
    assert "Can I see the insurance card?" in page and "A moment." in page
    assert "After the clip." not in page
    assert 'data-from="2.00" data-until="4.00"' in page
    # From v1.307.0 a line within ten seconds of the span is on the page for
    # the Start and end box, hidden until an end is moved to take it in, and
    # the find box does not look in it.
    assert page.count("Before the clip.") == 1
    assert (
        '<div class="ct-line ct-near" data-start="0.00" data-end="4.00" hidden>' in page
    )
    script = (APP / "static" / "clips-tab.js").read_text(encoding="utf-8")
    assert 'querySelectorAll(".ct-line:not(.ct-near)")' in script


def test_a_clip_with_no_transcript_or_no_words_says_so(a_case, owner, client):
    bare = a_recording(owner, a_case, "No transcript")
    quiet = a_recording(owner, a_case, "Quiet")
    said(quiet, (100.0, 104.0, "Rowe", "Much later."))
    a_clip(bare, owner, "Bare")
    a_clip(quiet, owner, "Silent")
    signed_in(client, owner)
    page = the_tab(client, a_case)
    assert "The recording has no transcript yet" in page
    assert "Nothing is said in this span." in page


def test_the_list_costs_the_same_queries_however_long_it_is(a_case, owner):
    call = a_recording(owner, a_case, "Call")
    said(call, (0.0, 4.0, "Rowe", "Good morning."))
    a_clip(call, owner, "One")
    with CaptureQueriesContext(connection) as few:
        clips_tab.rows(a_case, owner)
    for number in range(6):
        other = a_recording(owner, a_case, f"Call {number}")
        said(other, (0.0, 4.0, "Rowe", "Good morning."))
        a_clip(other, owner, f"Clip {number}")
    with CaptureQueriesContext(connection) as many:
        assert len(clips_tab.rows(a_case, owner)) == 7
    assert len(many) <= len(few) + 2, (len(few), len(many))


# Who may do what ----------------------------------------------------------------------


def test_a_collaborator_is_offered_rename_and_delete(a_case, owner, client):
    call = a_recording(owner, a_case, "Call")
    clip = a_clip(call, owner, "Mine")
    signed_in(client, owner)
    page = the_tab(client, a_case)
    assert 'class="ct-rename">Rename</button>' in page
    assert f'class="ct-rename-form" data-clip="{clip.pk}" hidden' in page
    assert f'data-clip="{clip.pk}" data-title="Mine">Delete</button>' in page
    assert "Open in viewer" in page
    # A Ready clip with its captions in date has nothing to render again.
    assert "rerender" not in page


def test_a_failed_clip_offers_retry_and_has_no_tick(a_case, owner, client):
    call = a_recording(owner, a_case, "Call")
    clip = a_clip(call, owner, "Broken", state=RenderState.FAILED)
    signed_in(client, owner)
    page = the_tab(client, a_case)
    assert f'class="rerender" data-clip="{clip.pk}">Retry</button>' in page
    assert '<span class="pill danger">Failed</span>' in page
    assert 'data-ct-filter="failed">Failed (1)</button>' in page
    assert 'class="ct-tickzone off"' in page and "disabled>" in page
    assert f"/clip/{clip.pk}/download" not in page
    # Nothing can be downloaded, so nothing offers to download everything.
    assert "Download all clips" not in page


def test_the_tab_is_empty_handed_without_clips(a_case, owner, client):
    signed_in(client, owner)
    page = the_tab(client, a_case)
    assert "No clips in this case yet" in page and 'id="ct-list"' not in page


# Several at once ----------------------------------------------------------------------


def test_the_ticked_clips_come_down_as_one_zip(a_case, owner, client):
    call = a_recording(owner, a_case, "Call")
    one = a_clip(call, owner, "One")
    two = a_clip(call, owner, "Two", start=10.0)
    three = a_clip(call, owner, "Three", start=20.0)
    elsewhere = Case.objects.create(owner=owner, name="Other")
    theirs = a_clip(a_recording(owner, elsewhere, "Other call"), owner, "Not here")
    signed_in(client, owner)

    answer = client.post(
        f"/case/{a_case.pk}/download-clips",
        {"clips": f"{one.pk},{three.pk},{theirs.pk},not-an-id"},
    )
    assert answer.status_code == 200
    names = names_in(answer)
    assert len(names) == 2 and not any("Two" in name or "Not" in name for name in names)
    rows = Row.objects.filter(event="Clip downloaded")
    assert rows.count() == 2
    assert two.pk

    # Download all is as it was: everything Ready in the case.
    assert len(names_in(client.get(f"/case/{a_case.pk}/download-clips"))) == 3


def test_ticks_that_name_nothing_downloadable_are_refused(a_case, owner, client):
    call = a_recording(owner, a_case, "Call")
    failed = a_clip(call, owner, "Broken", state=RenderState.FAILED)
    signed_in(client, owner)
    address = f"/case/{a_case.pk}/download-clips"
    assert client.post(address, {"clips": str(failed.pk)}).status_code == 404
    assert client.post(address, {"clips": ""}).status_code == 404
    assert not Row.objects.filter(event="Clip downloaded").exists()


def test_a_stranger_downloads_nothing(a_case, owner, colleague, client):
    clip = a_clip(a_recording(owner, a_case, "Call"), owner, "One")
    signed_in(client, colleague)
    answer = client.post(f"/case/{a_case.pk}/download-clips", {"clips": str(clip.pk)})
    assert answer.status_code == 404


# The page's own files -----------------------------------------------------------------


def test_the_script_and_the_styles_are_the_tabs_own():
    case = (APP / "templates" / "case.html").read_text(encoding="utf-8")
    assert "{% static 'clips-tab.js' %}" in case
    script = (APP / "static" / "clips-tab.js").read_text(encoding="utf-8")
    # Words found in a clip are put on the page as text, never as markup.
    assert "innerHTML" not in script and "createTextNode" in script
    # Rename is the existing address, which renders nothing.
    assert '"/clip/" + form.dataset.clip' in script
    css = (APP / "static" / "app.css").read_text(encoding="utf-8")
    assert ".ct-row.on { background: var(--accent-soft);" in css
    assert ".ct-line.now { background: var(--now); color: var(--now-ink); }" in css

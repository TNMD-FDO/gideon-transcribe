"""v1.307.0: the Clips tab, refined (Phase 13 chapter 12).

The rules checked here: a several-camera Clip that has a file is pictured by
that file's first frame, wherever the Clip has a picture, and by its one
camera until then; the frame is cut on request, never kept, and sent only to
whoever may open the Clip; the bar for ticked Clips offers Play these, which
makes and keeps nothing; a Ready Clip of one Recording gets the Start and end
box, to whoever may change it, with the lines said up to ten seconds either
side of it so the page can show what a change takes in, and the Compilations
that keep their own copy named; a Clip whose span is saved reads Rendering at
once and the tab can ask how it stands; the Rail's Clips page lists the
Compilations the person made under their Cases, a colleague's never; and the
Preservation copy records Compilations in its record of clips without
putting any Case that has none behind.
"""

from __future__ import annotations

import datetime
import io
import json
from pathlib import Path

import pytest
from core import (
    clip_pages,
    clips_tab,
    compilations,
    media,
    preservation,
    settings_store,
)
from core.cases import Case
from core.clips import Clip, RenderState
from core.compilations import Compilation
from core.jobs import Segment, Transcript
from core.models import User
from core.recordings import Batch, MediaState, Recording
from django.utils import timezone
from docx import Document
from tests.helpers import signed_in

APP = Path(__file__).resolve().parents[1]
ROOT = APP.parent
PASSWORD = "a long enough password 1"


@pytest.fixture
def owner(db):
    return User.objects.from_directory("jsmith", display_name="J Smith")


@pytest.fixture
def colleague(db):
    return User.objects.from_directory("mjones", display_name="M Jones")


@pytest.fixture
def admin(db):
    return User.objects.create_local_admin("refine-admin", PASSWORD)


@pytest.fixture
def a_case(owner):
    settings_store.set_to("clips_available", True)
    settings_store.set_to("folder_management", True)
    return Case.objects.create(owner=owner, name="Ramirez")


def a_recording(person, case, title="Stop", video=True, seconds=600.0):
    recording = Recording.objects.create(
        batch=Batch.objects.create(user=person),
        user=person,
        case=case,
        title=title,
        original_filename="stop.mp4" if video else "call.m4a",
        media_state=MediaState.READY,
        playback_ready=True,
        duration_seconds=seconds,
        clock_date=datetime.date(2025, 11, 6),
        clock_start=51600,
    )
    recording.folder.mkdir(parents=True, exist_ok=True)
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


def a_wall(recording, person, title, state=RenderState.READY):
    """A several-camera Clip: the same row with its picture set."""
    clip = a_clip(recording, person, title, start=30.0, length=20.0, state=state)
    Clip.objects.filter(pk=clip.pk).update(
        picture={"cameras": [{"id": "a"}, {"id": "b"}, {"id": "c"}], "layout": "grid"}
    )
    clip.refresh_from_db()
    return clip


def said(recording, *lines):
    transcript = Transcript.objects.create(recording=recording, language="en")
    for start, end, speaker, text in lines:
        Segment.objects.create(
            transcript=transcript, start=start, end=end, speaker=speaker, text=text
        )
    return transcript


def a_compilation(case, person, clips, title="Motion hearing", ready=True):
    parts, problem = compilations.parts_from(case, [str(clip.pk) for clip in clips])
    assert not problem, problem
    made = Compilation.objects.create(
        case=case,
        user=person,
        made_by_name=person.shown_name,
        title=title,
        parts=parts,
        seconds=compilations.lay_out(parts, True),
    )
    if ready:
        made.folder.mkdir(parents=True, exist_ok=True)
        made.path.write_bytes(b"a joined file")
        made.state = RenderState.READY
        made.size_bytes = 13
        made.rendered = timezone.now()
        made.save()
    return made


def the_tab(client, case) -> str:
    return client.get(f"/case/{case.pk}?tab=clips").content.decode()


def row_of(case, asker, clip) -> dict:
    return next(one for one in clips_tab.rows(case, asker) if one["id"] == str(clip.pk))


def text_of(body: bytes) -> str:
    document = Document(io.BytesIO(body))
    cells = [
        cell.text
        for table in document.tables
        for row in table.rows
        for cell in row.cells
    ]
    return "\n".join([p.text for p in document.paragraphs] + cells)


# A several-camera Clip's picture ------------------------------------------------------


def test_a_wall_is_pictured_by_its_own_first_frame_once_it_has_a_file(
    a_case, owner, client
):
    camera = a_recording(owner, a_case, "Camera")
    one = a_clip(camera, owner, "One camera", start=12.0)
    wall = a_wall(camera, owner, "The walk")
    waiting = a_wall(camera, owner, "Not made yet", state=RenderState.RENDERING)
    signed_in(client, owner)
    page = the_tab(client, a_case)

    assert f'<img src="/clip/{wall.pk}/still" alt="" loading="lazy">' in page
    # Its player's poster in the pane is the same picture.
    assert f'poster="/clip/{wall.pk}/still"' in page
    # A wall with no file yet keeps the one camera's frame; so does a
    # one-camera Clip, always.
    assert f"/clip/{waiting.pk}/still" not in page
    assert (
        f'<img src="/recording/{camera.pk}/still?t=30" alt="" loading="lazy">' in page
    )
    assert f"/clip/{one.pk}/still" not in page
    assert (
        f'<img src="/recording/{camera.pk}/still?t=12" alt="" loading="lazy">' in page
    )
    # The mark that says how many cameras stays on the row.
    assert '<span class="pill small">3 cameras, Grid</span>' in page


def test_the_frame_is_cut_from_the_clips_file_and_never_kept(
    a_case, owner, colleague, client, monkeypatch
):
    camera = a_recording(owner, a_case, "Camera")
    call = a_recording(owner, a_case, "Call", video=False)
    wall = a_wall(camera, owner, "The walk")
    waiting = a_wall(camera, owner, "Not made yet", state=RenderState.RENDERING)
    heard = a_clip(call, owner, "Heard")
    asked = []

    def grab(source, folder, times, *, height, timeout):
        asked.append((Path(source), list(times), height))
        target = Path(folder) / "frame-1.jpg"
        target.write_bytes(b"a picture")
        return [target]

    monkeypatch.setattr(media, "grab_frames", grab)

    # Nobody but a person who may open the Clip is told it is there.
    signed_in(client, colleague)
    assert client.get(f"/clip/{wall.pk}/still").status_code == 404
    assert asked == []

    signed_in(client, owner)
    answer = client.get(f"/clip/{wall.pk}/still")
    assert answer.status_code == 200 and answer.content == b"a picture"
    assert answer["Content-Type"] == "image/jpeg"
    assert answer["Cache-Control"] == "private, no-store"
    # The Clip's own file, its first frame, at twice a Recording still's height.
    assert asked == [(wall.path, [0.0], clip_pages.WALL_STILL_HEIGHT)]
    assert clip_pages.WALL_STILL_HEIGHT == 216

    # No picture of sound alone, nor of a Clip that has no file.
    assert client.get(f"/clip/{heard.pk}/still").status_code == 404
    assert client.get(f"/clip/{waiting.pk}/still").status_code == 404

    def cannot(*args, **more):
        raise media.MediaError("no frame", "media_failed")

    monkeypatch.setattr(media, "grab_frames", cannot)
    assert client.get(f"/clip/{wall.pk}/still").status_code == 404


def test_a_compilation_shows_a_wall_while_the_clip_is_in_the_case(a_case, owner):
    camera = a_recording(owner, a_case, "Camera")
    one = a_clip(camera, owner, "One camera", start=12.0)
    wall = a_wall(camera, owner, "The walk")
    made = a_compilation(a_case, owner, [one, wall])

    stills = compilations.rows(a_case, owner)[0]["stills"]
    assert stills == [
        f"/recording/{camera.pk}/still?t=12",
        f"/clip/{wall.pk}/still",
    ]
    # The Clip deleted, the Compilation stays and falls back to the camera.
    wall.delete()
    made.refresh_from_db()
    assert compilations.rows(a_case, owner)[0]["stills"] == [
        f"/recording/{camera.pk}/still?t=12",
        f"/recording/{camera.pk}/still?t=30",
    ]


# Play these -------------------------------------------------------------------------


def test_the_bar_offers_play_these_and_the_page_makes_nothing(a_case, owner, client):
    camera = a_recording(owner, a_case, "Camera")
    a_clip(camera, owner, "One")
    signed_in(client, owner)
    page = the_tab(client, a_case)
    # The bar up to its last button (from v1.308.0 the list of Sets is a
    # block inside it, so it is not cut at the first closing tag).
    bar = page.split('id="ct-bar"')[1].split('id="ct-delete-chosen"')[0]
    assert 'id="ct-play-chosen"' in bar and "Play these" in bar
    # Before Add to a set and Make a compilation, which stays the bar's main
    # button.
    assert (
        bar.index("ct-play-chosen")
        < bar.index("ct-set-chosen")
        < bar.index("ct-make-chosen")
    )

    script = (APP / "static" / "clips-tab.js").read_text(encoding="utf-8")
    for words in (
        '"Playing "',
        '"Played "',
        '"Previous"',
        '"Next"',
        '"Stop"',
        '"Play again"',
        '"Make a compilation of these"',
        "The ticked clips play one after another, in the order they happened. "
        "Nothing is made or saved.",
        "Nothing was made or saved. The clips are still ticked.",
    ):
        assert words in script, words
    # The run asks the app for nothing: no address is posted to from it.
    # (Its part of the script ends where the Sets' part begins, v1.308.0.)
    run = script.split("// Play these (Phase 13 chapter 12)")[1].split(
        "// Sets (Phase 13 chapter 13)"
    )[0]
    assert "drawRun" in run
    assert "fetch(" not in run and "POST" not in run


# Start and end ------------------------------------------------------------------------


def test_the_start_and_end_box_is_a_members_on_a_ready_clip_of_one_recording(
    a_case, owner, admin, client
):
    camera = a_recording(owner, a_case, "Camera", seconds=300.0)
    clip = a_clip(camera, owner, "Step out", start=60.0, length=20.0)
    waiting = a_clip(camera, owner, "Waiting", state=RenderState.RENDERING)
    wall = a_wall(camera, owner, "The walk")
    signed_in(client, owner)
    page = the_tab(client, a_case)

    mine = page.split(f'id="clip-{clip.pk}"')[1].split('<div class="ct-row"')[0]
    assert f'<div class="ct-span" data-clip="{clip.pk}" data-start="60.00"' in mine
    assert 'data-end="80.00"' in mine and 'data-length="300.00"' in mine
    assert f'data-most="{clips_tab.NUDGE_MOST}"' in mine
    assert f'data-longest="{settings_store.longest_clip_seconds()}"' in mine
    # Try it plays the Recording's own playback copy.
    assert f'data-playback="/case-media/{a_case.pk}/{camera.pk}/playback.mp4"' in mine
    assert mine.count("1 s earlier") == 2 and mine.count("1 s later") == 2
    for words in (
        "Start and end",
        "Try it",
        "Save the change",
        "Put it back",
        "For a bigger change, Open in viewer.",
        "Try it plays the new start and end. Save makes the clip's file again, "
        "which takes a few seconds.",
    ):
        assert words in mine, words

    # Not on a Clip that has no file yet, and not with buttons on a wall.
    assert row_of(a_case, owner, waiting)["nudge"] is None
    assert row_of(a_case, owner, wall)["nudge"] is None
    assert clips_tab.NUDGE_MOST == 10

    # An Admin who is not a member plays and downloads and no more.
    signed_in(client, admin)
    theirs = the_tab(client, a_case)
    assert 'class="ct-span"' not in theirs and "Save the change" not in theirs
    assert 'id="ct-play-chosen"' in theirs


def test_the_page_is_given_the_lines_ten_seconds_either_side(a_case, owner, client):
    camera = a_recording(owner, a_case, "Camera", seconds=300.0)
    said(
        camera,
        (38.0, 45.0, "Officer", "Far before."),
        (57.5, 59.0, "Officer", "Engine off, please."),
        (61.0, 64.0, "Officer", "Step out of the car."),
        (79.0, 82.0, "Driver", "All right."),
        (85.0, 88.0, "Officer", "Thank you."),
        (95.0, 99.0, "Officer", "Far after."),
    )
    clip = a_clip(camera, owner, "Step out", start=60.0, length=20.0)
    told = row_of(a_case, owner, clip)
    # Inside the span, as before, now with where each runs on the Recording.
    assert [(one["words"], one["start"], one["end"]) for one in told["said"]] == [
        ("Step out of the car.", "61.00", "64.00"),
        ("All right.", "79.00", "82.00"),
    ]
    # Just outside it, up to ten seconds either way and no further.
    assert [one["words"] for one in told["near"]] == [
        "Engine off, please.",
        "Thank you.",
    ]

    signed_in(client, owner)
    page = the_tab(client, a_case)
    assert "Far before." not in page and "Far after." not in page
    assert (
        '<div class="ct-line ct-near" data-start="57.50" data-end="59.00" hidden>'
        in page
    )
    assert '<span class="ct-gain-note">now inside the clip</span>' in page
    assert (
        'data-from="1.00" data-until="4.00" data-start="61.00" data-end="64.00"' in page
    )

    # The same lines are not handed to somebody who cannot move the ends.
    Clip.objects.filter(pk=clip.pk).update(state=RenderState.RENDERING)
    assert "Engine off, please." not in the_tab(client, a_case)


def test_the_box_names_the_compilations_that_keep_their_own_copy(a_case, owner):
    camera = a_recording(owner, a_case, "Camera")
    one = a_clip(camera, owner, "One", start=10.0)
    two = a_clip(camera, owner, "Two", start=40.0)
    a_compilation(a_case, owner, [one, two], title="Motion hearing")
    a_compilation(a_case, owner, [two, one], title="Still being made", ready=False)

    assert json.loads(row_of(a_case, owner, one)["nudge"]["holds"]) == [
        "Motion hearing"
    ]
    held = clips_tab.held_in(a_case)[str(two.pk)]
    assert [(h["title"], h["place"], h["count"]) for h in held] == [
        ("Motion hearing", 2, 2),
        ("Still being made", 1, 2),
    ]
    script = (APP / "static" / "clips-tab.js").read_text(encoding="utf-8")
    assert "keeps the copy it has and does not change." in script
    assert "Trying the new start and end" in script
    assert '" long. Nothing is saved yet."' in script


def test_a_saved_span_reads_rendering_at_once_and_the_tab_can_ask(
    a_case, owner, colleague, client, monkeypatch
):
    camera = a_recording(owner, a_case, "Camera", seconds=300.0)
    clip = a_clip(camera, owner, "Step out", start=60.0, length=20.0)
    started = []
    monkeypatch.setattr(clip_pages, "_start_render", lambda one: started.append(one.pk))
    signed_in(client, owner)

    assert client.get(f"/clip/{clip.pk}/state").json() == {"state": "ready"}
    answer = client.post(
        f"/clip/{clip.pk}",
        data=json.dumps({"start": 59.0, "end": 81.0}),
        content_type="application/json",
    )
    assert answer.status_code == 200 and answer.json()["rendering"] is True
    clip.refresh_from_db()
    assert (clip.start, clip.end, clip.state) == (59.0, 81.0, RenderState.RENDERING)
    assert started == [clip.pk]
    assert client.get(f"/clip/{clip.pk}/state").json() == {"state": "rendering"}

    # A rename renders nothing and leaves the state alone.
    Clip.objects.filter(pk=clip.pk).update(state=RenderState.READY)
    client.post(
        f"/clip/{clip.pk}",
        data=json.dumps({"title": "Stepping out"}),
        content_type="application/json",
    )
    clip.refresh_from_db()
    assert clip.state == RenderState.READY and started == [clip.pk]

    # The limits are the viewer's: a Clip is a second long at least.
    short = client.post(
        f"/clip/{clip.pk}",
        data=json.dumps({"start": 80.5, "end": 81.0}),
        content_type="application/json",
    )
    assert short.status_code == 400

    signed_in(client, colleague)
    assert client.get(f"/clip/{clip.pk}/state").status_code == 404


# The Rail's Clips page ----------------------------------------------------------------


def test_the_rails_page_lists_the_compilations_the_person_made(
    a_case, owner, colleague, client
):
    from core.sharing import Share

    settings_store.set_to("sharing", True)
    Share.objects.create(case=a_case, person=colleague)
    camera = a_recording(owner, a_case, "Camera")
    one = a_clip(camera, owner, "One", start=10.0)
    two = a_clip(camera, owner, "Two", start=40.0)
    mine = a_compilation(a_case, owner, [one, two], title="Motion hearing")
    a_compilation(a_case, colleague, [two, one], title="A colleague's own")

    signed_in(client, owner)
    page = client.get("/clips").content.decode()
    assert "Every clip you have saved and every compilation" in page
    assert "a compilation is several clips of one case joined into one file." in page
    assert "2 clips, 1 compilation</span>" in page
    assert "Compilations you made in this case" in page
    assert "<b>Motion hearing</b>" in page and "2 clips joined" in page
    assert f'href="/compilation/{mine.pk}/download"' in page
    assert f'id="detail-{mine.pk}"' in page
    # On the tab's Compilations page, a page of their own from v1.309.0.
    assert (
        f'/case/{a_case.pk}?tab=clips&amp;page=compilations#compilation-{mine.pk}"'
        in page
    )
    assert "Open in the case" in page
    assert f'href="/case/{a_case.pk}/compilation/new"' in page
    # A colleague's is on the Case's own tab, not here.
    assert "A colleague&#x27;s own" not in page

    # A Case the person made a Compilation in and saved no Clip in is listed.
    signed_in(client, colleague)
    theirs = client.get("/clips").content.decode()
    assert "A colleague&#x27;s own" in theirs and "Motion hearing" not in theirs
    assert "0 clips, 1 compilation</span>" in theirs
    assert "No clips yet" not in theirs

    # The filter by place takes the two lines with their place.
    script = (APP / "static" / "clips.js").read_text(encoding="utf-8")
    assert 'table.querySelectorAll("tr.sub")' in script


def test_the_rails_page_is_as_it_was_for_somebody_with_no_compilation(
    a_case, owner, client
):
    camera = a_recording(owner, a_case, "Camera")
    a_clip(camera, owner, "One")
    signed_in(client, owner)
    page = client.get("/clips").content.decode()
    assert "Compilations you made in this case" not in page
    assert "1 clip</span>" in page
    # Make a compilation is on the heading of a Case they may make one in.
    assert f'href="/case/{a_case.pk}/compilation/new"' in page


# The Preservation copy ---------------------------------------------------------------


def test_the_record_of_clips_records_compilations(a_case, owner):
    camera = a_recording(owner, a_case, "Camera")
    one = a_clip(camera, owner, "One", start=10.0)
    two = a_clip(camera, owner, "Two", start=40.0)
    a_compilation(a_case, owner, [two, one], title="Motion hearing")

    by_name = {item.name: item for item in preservation.plan(a_case, owner)}
    first = text_of(by_name["00 Read me first"].word())
    assert "A record of 2 clips and 1 compilation (file 07)" in first
    assert "The 2 clips and 1 compilation as files." in first
    assert "which clips each compilation joined, in what order" in first

    record = text_of(by_name["07 Record of clips"].word())
    assert "In compilations" in record and "Motion hearing (clip 2 of 2)" in record
    assert "COMPILATIONS" in record and "1. Motion hearing" in record
    assert "The files are not in this copy" in record
    assert "Motion hearing.mp4, 0.0 MB" in record
    assert "a card before each clip" in record
    # Its Clips in order, with where each starts in it.
    assert record.index("Starts at") < record.index("00:03") < record.index("00:11")
    assert "by J Smith" in record

    # A Compilation whose Clips have all gone is still recorded.
    Clip.objects.filter(recording__case=a_case).delete()
    by_name = {item.name: item for item in preservation.plan(a_case, owner)}
    alone = text_of(by_name["07 Record of clips"].word())
    assert "No clip is left in this case." in alone and "1. Motion hearing" in alone
    assert "A record of 1 compilation (file 07)" in text_of(
        by_name["00 Read me first"].word()
    )


def test_only_a_case_with_a_compilation_counts_them(a_case, owner):
    camera = a_recording(owner, a_case, "Camera")
    one = a_clip(camera, owner, "One", start=10.0)
    two = a_clip(camera, owner, "Two", start=40.0)
    before = preservation.signature(a_case)
    # With none, the Case reads as it did before the app counted them.
    source = (APP / "core" / "preservation.py").read_text(encoding="utf-8")
    assert "if case.compilations.exists():" in source

    made = a_compilation(a_case, owner, [one, two], ready=False)
    behind = preservation.signature(a_case)
    assert behind != before
    # Made again, the copy is behind again.
    made.rendered = timezone.now()
    made.save(update_fields=["rendered"])
    assert preservation.signature(a_case) != behind
    made.delete()
    assert preservation.signature(a_case) == before


# The chapter, the changelog, the guide -----------------------------------------------


def test_the_chapter_and_the_changelog_say_it():
    chapter = (ROOT / "docs" / "spec" / "SPEC-PHASE-13.md").read_text(encoding="utf-8")
    assert "## 12. The Clips tab, refined" in chapter
    for words in ("Play these", "Start and end", "Compilations you made in this case"):
        assert words in chapter.split("## 12. The Clips tab, refined")[1], words
    changes = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    section = changes.split("## v1.307.0")[1].split("\n## v")[0]
    assert "Models: unchanged\nDatabase: unchanged" in section
    for words in ("Play these", "Start and end", "Preservation copy"):
        assert words in section, words
    guide = (ROOT / "docs" / "user-guide.md").read_text(encoding="utf-8")
    for words in (
        "**Play these**",
        "**Start and end**",
        "**Compilations you made in this case**",
        "**07 Record of clips**: what each clip was cut from",
    ):
        assert words in guide, words
    fourteen = (ROOT / "docs" / "spec" / "SPEC-PHASE-14.md").read_text(encoding="utf-8")
    assert "a part headed Compilations" in fourteen

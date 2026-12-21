"""v1.306.0: the Compilation, several Clips of one Case joined into one file.

The rules checked here (Phase 13 chapter 11): a member of the Case makes one
from two to sixty Ready Clips of that Case, each once, two hours at most,
while Clips are on; it keeps its own copy of each Clip, so a Clip renamed or
deleted afterwards changes nothing in it; the file is made from the Clips'
own files in parts joined without a second encoding, a card before each Clip
and the corner line and captions as chosen, and a failure is said plainly
with no file left; a member renames, changes, retries, downloads and
deletes, an Admin who is not a member plays, downloads and deletes, and
nobody else is told it is there; what comes down is the file, the list of
its Clips as a Word document and the captions timed to the Compilation;
every act but a rename writes one audit row that carries no title and no
word said; the file is served only as the app names it, only when Ready;
and the Case's size counts it.
"""

from __future__ import annotations

import datetime
import io
import json
import uuid
import zipfile
from pathlib import Path

import pytest
from core import (
    compilation_pages,
    compilation_work,
    compilations,
    media,
    settings_store,
    tasks,
)
from core.audit import Row
from core.cases import Case
from core.clips import Clip, RenderState
from core.compilations import Compilation
from core.jobs import Segment, Transcript
from core.models import User
from core.recordings import Batch, MediaState, Recording
from django.urls import reverse
from docx import Document
from tests.helpers import signed_in

APP = Path(__file__).resolve().parents[1]
PASSWORD = "a long enough password 1"


@pytest.fixture
def owner(db):
    return User.objects.from_directory("jsmith", display_name="J Smith")


@pytest.fixture
def stranger(db):
    return User.objects.from_directory("mjones", display_name="M Jones")


@pytest.fixture
def admin(db):
    return User.objects.create_local_admin("comp-admin", PASSWORD)


@pytest.fixture
def a_case(owner):
    settings_store.set_to("clips_available", True)
    settings_store.set_to("folder_management", True)
    return Case.objects.create(owner=owner, name="Ramirez")


@pytest.fixture
def deferred(monkeypatch):
    """Nothing goes to the queue; what would have gone is remembered."""
    seen = []

    class Deferrer:
        def __init__(self, **options):
            self.options = options

        def defer(self, **fields):
            seen.append({"options": self.options, **fields})

    monkeypatch.setattr(
        tasks.render_compilation, "configure", lambda **o: Deferrer(**o)
    )
    return seen


def a_recording(person, case, title="Stop", video=True, day=None, second=None):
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


@pytest.fixture
def three(owner, a_case):
    """Three Ready Clips of the Case: two with a picture, one of sound alone."""
    film = a_recording(
        owner, a_case, "Officer1", day=datetime.date(2025, 11, 6), second=51600
    )
    said(film, (61.0, 64.0, "Officer", "Step out of the car."))
    call = a_recording(owner, a_case, "Call", video=False)
    return [
        a_clip(film, owner, "Step out", start=60.0, length=20.0),
        a_clip(film, owner, "Breath test", start=200.0, length=30.0),
        a_clip(call, owner, "The hearing date", start=10.0, length=10.0),
    ]


def make(client, case, clips, **more):
    body = {"clips": [str(clip.pk) for clip in clips], **more}
    return client.post(
        reverse("compilation-make", args=[case.pk]),
        data=json.dumps(body),
        content_type="application/json",
    )


def made(client, case, clips, **more) -> Compilation:
    answer = make(client, case, clips, **more)
    assert answer.status_code == 200, answer.content
    return Compilation.objects.get(pk=answer.json()["id"])


def ready(compilation: Compilation, body: bytes = b"a joined file") -> Compilation:
    compilation.folder.mkdir(parents=True, exist_ok=True)
    compilation.path.write_bytes(body)
    compilation.state = RenderState.READY
    compilation.size_bytes = len(body)
    compilation.save(update_fields=["state", "size_bytes"])
    return compilation


def served(client, compilation, name=None):
    name = name or f"{compilation.pk}.mp4"
    return client.get(
        reverse("media-auth"),
        HTTP_X_FORWARDED_URI=(
            f"/case-media/{compilation.case_id}/{compilations.FOLDER}/{name}"
        ),
    ).status_code


# Making one ------------------------------------------------------------------------


def test_a_member_makes_one_and_the_join_is_sent_to_the_media_worker(
    client, owner, a_case, three, deferred
):
    signed_in(client, owner)
    answer = make(client, a_case, three, title="  Motion   hearing ")
    assert answer.status_code == 200
    compilation = Compilation.objects.get()
    # To the tab's Compilations page, a page of their own from v1.309.0.
    assert answer.json()["url"].endswith(
        f"?tab=clips&page=compilations#compilation-{compilation.pk}"
    )
    assert compilation.title == "Motion hearing"
    assert compilation.case == a_case and compilation.user == owner
    assert compilation.made_by_name == "J Smith"
    assert compilation.state == RenderState.RENDERING
    # On to start with: the card and the corner line; off: captions burned in.
    assert (compilation.cards, compilation.corner, compilation.burn_captions) == (
        True,
        True,
        False,
    )
    assert deferred == [
        {
            "options": {"lock": compilation_pages.COMPILATION_LOCK},
            "compilation_id": str(compilation.pk),
        }
    ]
    assert tasks.render_compilation.queue == "media"


def test_it_keeps_the_order_asked_and_says_where_each_clip_starts(
    client, owner, a_case, three, deferred
):
    signed_in(client, owner)
    late, early, call = three[1], three[0], three[2]
    compilation = made(client, a_case, [late, call, early])
    assert [part["title"] for part in compilation.parts] == [
        "Breath test",
        "The hearing date",
        "Step out",
    ]
    # A three second card before each: 3, then 3 + 30 + 3, then that + 10 + 3.
    assert [part["at_in"] for part in compilation.parts] == [3.0, 36.0, 49.0]
    assert compilation.seconds == 69.0
    assert compilation.count_words == "3 clips"

    plain = made(client, a_case, [late, call, early], cards=False)
    assert [part["at_in"] for part in plain.parts] == [0.0, 30.0, 40.0]
    assert plain.seconds == 60.0


def test_a_title_left_empty_is_numbered_by_case(client, owner, a_case, three, deferred):
    signed_in(client, owner)
    assert made(client, a_case, three[:2]).title == "Compilation 1"
    assert made(client, a_case, three[:2], title="").title == "Compilation 2"


def test_its_copy_of_a_clip_does_not_follow_the_clip_afterwards(
    client, owner, a_case, three, deferred
):
    signed_in(client, owner)
    compilation = made(client, a_case, three)
    first = three[0]
    part = compilation.parts[0]
    assert part["clip"] == str(first.pk)
    assert part["where"] == "Officer1"
    assert part["span"] == first.span
    assert part["kind"] != compilation.parts[2]["kind"]
    assert [line["words"] for line in part["said"]] == ["Step out of the car."]

    first.title = "Renamed afterwards"
    first.save(update_fields=["title"])
    three[1].delete()
    compilation.refresh_from_db()
    assert [part["title"] for part in compilation.parts] == [
        "Step out",
        "Breath test",
        "The hearing date",
    ]
    row = compilations.row(compilation, owner)
    assert row["count"] == 3 and row["parts"][1]["title"] == "Breath test"


@pytest.mark.parametrize(
    "pick, told",
    [
        (lambda c: c[:1], "It takes two clips or more."),
        (lambda c: [c[0], c[0]], "A clip can be in a compilation once."),
        (lambda c: [c[0], "not-an-id"], "One of those clips could not be found."),
    ],
)
def test_too_few_a_clip_twice_and_a_bad_id_are_refused_plainly(
    client, owner, a_case, three, deferred, pick, told
):
    signed_in(client, owner)
    chosen = [str(getattr(one, "pk", one)) for one in pick(three)]
    answer = client.post(
        reverse("compilation-make", args=[a_case.pk]),
        data=json.dumps({"clips": chosen}),
        content_type="application/json",
    )
    assert answer.status_code == 400
    assert answer.json()["error"] == told
    assert not Compilation.objects.exists() and deferred == []


def test_a_clip_of_another_case_or_not_ready_is_refused(
    client, owner, a_case, three, deferred
):
    signed_in(client, owner)
    other = Case.objects.create(owner=owner, name="Another matter")
    foreign = a_clip(a_recording(owner, other, "Elsewhere"), owner, "Not this case")
    answer = make(client, a_case, [three[0], foreign])
    assert answer.status_code == 400
    assert answer.json()["error"] == "One of those clips is no longer in this case."

    waiting = a_clip(
        three[0].recording, owner, "Still rendering", state=RenderState.RENDERING
    )
    answer = make(client, a_case, [three[0], waiting])
    assert answer.status_code == 400
    assert answer.json()["error"] == "The clip Still rendering is not ready yet."
    assert not Compilation.objects.exists()


def test_more_than_sixty_clips_and_more_than_two_hours_are_refused(owner, a_case):
    film = a_recording(owner, a_case, "Long")
    many = [str(uuid.uuid4()) for _ in range(compilations.MOST + 1)]
    assert compilations.parts_from(a_case, many) == (
        [],
        "A compilation holds 60 clips at most.",
    )

    long_ones = [
        a_clip(film, owner, f"Hour {n}", start=n * 4000.0, length=3599.0)
        for n in range(2)
    ]
    parts, problem = compilations.parts_from(a_case, [str(c.pk) for c in long_ones])
    assert problem == ""
    # Two clips a second short of an hour each fit; their two cards tip it over.
    assert compilations.too_long(parts, cards=False) == ""
    told = compilations.too_long(parts, cards=True)
    assert "two hours long at most" in told and told.startswith("That would be 2 h")


def test_nobody_makes_one_while_clips_are_off(client, owner, a_case, three, deferred):
    signed_in(client, owner)
    settings_store.set_to("clips_available", False)
    assert make(client, a_case, three).status_code == 403
    assert (
        client.get(reverse("compilation-arrange", args=[a_case.pk])).status_code == 404
    )
    assert compilations.rows(a_case, owner) == []


# Who may do what -------------------------------------------------------------------


def test_an_admin_who_is_not_a_member_plays_downloads_and_deletes_and_no_more(
    client, owner, admin, a_case, three, deferred
):
    signed_in(client, owner)
    compilation = ready(made(client, a_case, three))
    client.logout()

    signed_in(client, admin)
    assert make(client, a_case, three).status_code == 403
    assert (
        client.get(reverse("compilation-arrange", args=[a_case.pk])).status_code == 404
    )
    rename = client.post(
        reverse("compilation-rename", args=[compilation.pk]),
        data=json.dumps({"title": "Theirs now"}),
        content_type="application/json",
    )
    assert rename.status_code == 403
    assert rename.json()["error"] == compilations.NOT_THEIRS
    assert (
        client.post(reverse("compilation-retry", args=[compilation.pk])).status_code
        == 403
    )
    row = compilations.row(compilation, admin)
    assert (row["may_change"], row["may_delete"]) == (False, True)

    assert served(client, compilation) == 200
    assert (
        client.get(reverse("compilation-download", args=[compilation.pk])).status_code
        == 200
    )
    assert (
        client.post(reverse("compilation-delete", args=[compilation.pk])).status_code
        == 200
    )
    assert not Compilation.objects.exists()


def test_somebody_else_is_told_it_is_not_there(
    client, owner, stranger, a_case, three, deferred
):
    signed_in(client, owner)
    compilation = ready(made(client, a_case, three))
    client.logout()

    signed_in(client, stranger)
    assert make(client, a_case, three).status_code == 404
    for name in ("state", "download"):
        url = reverse(f"compilation-{name}", args=[compilation.pk])
        assert client.get(url).status_code == 404
    for name in ("rename", "retry", "delete"):
        url = reverse(f"compilation-{name}", args=[compilation.pk])
        assert client.post(url).status_code == 404
    assert served(client, compilation) == 404
    assert Compilation.objects.filter(pk=compilation.pk).exists()


# What a row can do -----------------------------------------------------------------


def test_a_rename_changes_the_title_and_writes_no_row(
    client, owner, a_case, three, deferred
):
    signed_in(client, owner)
    compilation = made(client, a_case, three)
    before = Row.objects.count()
    url = reverse("compilation-rename", args=[compilation.pk])
    answer = client.post(
        url,
        data=json.dumps({"title": " For  the hearing "}),
        content_type="application/json",
    )
    assert answer.status_code == 200 and answer.json() == {"title": "For the hearing"}
    compilation.refresh_from_db()
    assert compilation.title == "For the hearing"
    assert Row.objects.count() == before

    empty = client.post(
        url, data=json.dumps({"title": "   "}), content_type="application/json"
    )
    assert empty.status_code == 400
    assert empty.json()["error"] == "A compilation needs a title."


def test_changing_one_keeps_the_row_and_makes_the_file_again(
    client, owner, a_case, three, deferred
):
    signed_in(client, owner)
    compilation = made(client, a_case, three, title="For the hearing")

    # While its file is still being made it is left alone.
    busy = make(client, a_case, three[:2], replace=str(compilation.pk))
    assert busy.status_code == 409
    assert "still being made" in busy.json()["error"]

    ready(compilation)
    deferred.clear()
    again = make(
        client,
        a_case,
        [three[2], three[0]],
        replace=str(compilation.pk),
        cards=False,
        captions=True,
    )
    assert again.status_code == 200 and again.json()["id"] == str(compilation.pk)
    assert Compilation.objects.count() == 1
    compilation.refresh_from_db()
    assert compilation.title == "For the hearing"
    assert [part["title"] for part in compilation.parts] == [
        "The hearing date",
        "Step out",
    ]
    assert (compilation.cards, compilation.burn_captions) == (False, True)
    assert compilation.state == RenderState.RENDERING
    assert len(deferred) == 1
    assert (
        list(
            Row.objects.filter(object_type="compilation").values_list(
                "event", flat=True
            )
        ).count("Compilation changed")
        == 1
    )


def test_only_a_failed_one_is_retried(client, owner, a_case, three, deferred):
    signed_in(client, owner)
    compilation = made(client, a_case, three)
    deferred.clear()
    url = reverse("compilation-retry", args=[compilation.pk])
    assert client.post(url).status_code == 409

    compilation.state = RenderState.FAILED
    compilation.failure_class = media.JOIN_FAILED
    compilation.save(update_fields=["state", "failure_class"])
    assert client.post(url).status_code == 200
    compilation.refresh_from_db()
    assert (
        compilation.state == RenderState.RENDERING and compilation.failure_class == ""
    )
    assert [one["compilation_id"] for one in deferred] == [str(compilation.pk)]


def test_deleting_one_takes_its_file_and_no_clip(
    client, owner, a_case, three, deferred
):
    signed_in(client, owner)
    compilation = ready(made(client, a_case, three))
    path = compilation.path
    assert path.exists()
    answer = client.post(reverse("compilation-delete", args=[compilation.pk]))
    assert answer.status_code == 200
    assert not path.exists() and not Compilation.objects.exists()
    assert Clip.objects.count() == 3
    assert all(clip.path.exists() for clip in three)


def test_the_state_is_told_to_the_tab_that_waits(
    client, owner, a_case, three, deferred
):
    signed_in(client, owner)
    compilation = made(client, a_case, three)
    url = reverse("compilation-state", args=[compilation.pk])
    # From v1.308.0, while it is being made, how far along it is as well
    # (Phase 13 chapter 13).
    assert client.get(url).json() == {
        "state": "rendering",
        "step": 0,
        "words": "Waiting its turn",
        "share": 0,
    }
    ready(compilation)
    assert client.get(url).json() == {"state": "ready"}


# The audit rows --------------------------------------------------------------------


def test_each_act_writes_one_row_with_no_title_and_no_word_said(
    client, owner, admin, a_case, three, deferred
):
    signed_in(client, owner)
    compilation = ready(made(client, a_case, three, title="Privileged title"))
    client.get(reverse("compilation-download", args=[compilation.pk]))
    client.logout()
    signed_in(client, admin)
    client.post(reverse("compilation-delete", args=[compilation.pk]))

    rows = list(Row.objects.filter(object_type="compilation").order_by("id"))
    assert [row.event for row in rows] == [
        "Compilation created",
        "Compilation downloaded",
        "Compilation deleted",
    ]
    for row in rows:
        assert row.category == "clips"
        assert row.object_id == str(compilation.pk)
        assert row.object_label == "3 clips, 69.0 s"
        kept = json.dumps(row.details) + row.object_label
        assert "Privileged" not in kept and "Step out" not in kept
        assert row.details["cards"] is True and row.details["burn_captions"] is False
    # The owner's own acts name nobody else; the Admin's names the owner.
    assert rows[0].affected_username == ""
    assert rows[2].affected_username == owner.username


# The file is served only as the app names it ------------------------------------------


def test_the_file_is_served_to_a_member_only_when_ready_and_only_by_its_own_name(
    client, owner, a_case, three, deferred
):
    signed_in(client, owner)
    compilation = made(client, a_case, three)
    assert served(client, compilation) == 404  # still being made

    ready(compilation)
    assert served(client, compilation) == 200
    for name in (
        f"{compilation.pk}.partial.mp4",
        f"{compilation.pk}.ts",
        f"{str(compilation.pk).upper()}.mp4",
        f"{compilation.pk.hex}.mp4",
        f"{uuid.uuid4()}.mp4",
        "../" + f"{compilation.pk}.mp4",
        "playback.mp4",
    ):
        assert served(client, compilation, name) == 404, name

    # Under another Case's address it is not found, nor from the Recycle bin.
    other = Case.objects.create(owner=owner, name="Another matter")
    wrong = client.get(
        reverse("media-auth"),
        HTTP_X_FORWARDED_URI=(
            f"/case-media/{other.pk}/{compilations.FOLDER}/{compilation.pk}.mp4"
        ),
    )
    assert wrong.status_code == 404
    a_case.deleted_on = datetime.datetime.now(datetime.UTC)
    a_case.save(update_fields=["deleted_on"])
    assert served(client, compilation) == 404


def test_an_admin_looking_in_is_written_down_once_a_session(
    client, owner, admin, a_case, three, deferred
):
    signed_in(client, owner)
    compilation = ready(made(client, a_case, three))
    client.logout()
    signed_in(client, admin)
    for _ in range(6):
        assert served(client, compilation) == 200
    rows = Row.objects.filter(
        event="Playback copy served to an Admin", object_type="compilation"
    )
    assert rows.count() == 1
    assert rows.get().object_id == str(compilation.pk)
    assert rows.get().affected_username == owner.username


# The commands the join runs ---------------------------------------------------------


def test_the_corner_line_is_made_safe_for_the_one_parser_that_reads_it():
    assert media.corner_text("Officer1", None) == "Officer1"
    assert media.corner_text("Officer1", 3600) == "Officer1  %{pts:gmtime:3600:%T}"
    # A percent sign and a backslash mean something to that parser; nothing
    # else in a name does, and the name never reaches the filter string.
    assert media.corner_text("100% C:\\cam {x}: 'a'", None) == (
        "100\\% C:\\\\cam {x}: 'a'"
    )
    assert media.corner_text("  two\n lines  ", None) == "two lines"
    assert len(media.corner_text("n" * 300, None)) == media.CORNER_MOST


def test_a_part_is_fitted_to_one_picture_size_and_the_parts_are_joined_by_copy(
    tmp_path,
):
    source, target = tmp_path / "clip.mp4", tmp_path / "part-000.ts"
    corner, captions = tmp_path / "corner.txt", tmp_path / "captions.srt"
    fitted = media.fitted_arguments(
        source, target, 20.0, corner=corner, captions=captions
    )
    line = " ".join(fitted)
    assert fitted[-1] == str(target) and str(source) in fitted
    assert "1280" in line and "720" in line
    assert "libx264" in fitted and "aac" in fitted and "mpegts" in fitted
    assert fitted[fitted.index("-r") + 1] == str(media.JOIN_FPS)
    # The words drawn come from files, never from the command itself.
    assert "textfile=" in line and "corner.txt" in line and "captions.srt" in line
    # A clip with no sound still gets a sound track, or the join would break.
    silent = " ".join(media.fitted_arguments(source, target, 20.0, has_sound=False))
    assert "anullsrc" in silent

    card = " ".join(
        media.card_arguments(
            target, [media.CardLine(file=tmp_path / "t.txt", size=40, dim=False)], 3.0
        )
    )
    assert "color=" in card and "anullsrc" in card and "t.txt" in card
    assert "expansion=none" in card

    listing = tmp_path / "parts.txt"
    joined = media.join_arguments(listing, tmp_path / "out.mp4")
    assert joined[joined.index("-c") + 1] == "copy"
    assert "concat" in joined and "+faststart" in joined
    assert "libx264" not in joined
    assert (
        media.join_listing([tmp_path / "a.ts", tmp_path / "b's.ts"]).count("file ") == 2
    )


def test_a_card_says_which_clip_what_from_and_when_and_cuts_long_words_at_a_word():
    part = {
        "title": "Passenger side: " + "the bag on the floor " * 12,
        "where": "Officer3 " + "Harbour Street car park " * 8,
        "short": "6 Nov 2025",
        "span": "00:04:00 to 00:04:35",
    }
    lines = compilation_work.card_words(2, 6, part, sound_only=True)
    words = [text for text, _size, _dim in lines]
    assert words[0] == "2 of 6"
    assert words[-2:] == ["6 Nov 2025, 00:04:00 to 00:04:35", "sound only"]
    titles = [text for text, size, _dim in lines if size == 40]
    wheres = [text for text, size, _dim in lines if size == 24]
    assert len(titles) == compilation_work.TITLE_LINES and titles[-1].endswith(" ...")
    assert len(wheres) == compilation_work.WHERE_LINES and wheres[-1].endswith(" ...")
    assert all(len(text) <= media.CARD_LINE_MOST for text in titles)

    short = compilation_work.card_words(1, 2, {"title": "Breath test"}, False)
    assert [text for text, _s, _d in short] == ["1 of 2", "Breath test"]


# The join itself, with the commands stood in for --------------------------------------


@pytest.fixture
def a_join(monkeypatch):
    """Every command "runs" by writing its target; the commands are kept."""
    ran = []

    def stand_in(arguments, timeout):
        ran.append(list(arguments))
        Path(arguments[-1]).write_bytes(b"x" * 10)

    class Looked:
        has_audio = True

    monkeypatch.setattr(media, "make_part", stand_in)
    monkeypatch.setattr(media, "probe", lambda path: Looked())
    return ran


def test_the_join_makes_a_card_and_a_part_for_each_clip_then_one_file(
    client, owner, a_case, three, deferred, a_join
):
    signed_in(client, owner)
    compilation = made(client, a_case, three, captions=True)
    done = compilation_work.render(compilation)
    assert done.state == RenderState.READY and done.failure_class == ""
    assert done.path.exists() and done.size_bytes == 10 and done.rendered
    # A card and a part for each of the three, then the join.
    assert len(a_join) == 7
    assert a_join[-1][a_join[-1].index("-c") + 1] == "copy"
    # The Clip of sound alone plays under its own card, not a fitted picture.
    lines = [" ".join(one) for one in a_join[:-1]]
    assert sum("-f lavfi -i color=" in line for line in lines) == 4
    # Only the finished file is left beside it.
    assert [p.name for p in done.folder.iterdir()] == [f"{done.pk}.mp4"]

    a_join.clear()
    plain = made(client, a_case, three[:2], cards=False, corner=False)
    compilation_work.render(plain)
    assert len(a_join) == 3
    assert not any("textfile=" in " ".join(one) for one in a_join)


def test_a_join_that_fails_says_so_and_leaves_no_file(
    client, owner, a_case, three, deferred, monkeypatch
):
    signed_in(client, owner)
    compilation = ready(made(client, a_case, three))

    def refuse(arguments, timeout):
        raise media.MediaError("This compilation could not be made", media.JOIN_FAILED)

    class Looked:
        has_audio = True

    monkeypatch.setattr(media, "make_part", refuse)
    monkeypatch.setattr(media, "probe", lambda path: Looked())
    done = compilation_work.render(compilation)
    assert done.state == RenderState.FAILED
    assert done.failure_class == "compilation_render_failed"
    assert not done.path.exists() and done.size_bytes == 0
    assert list(done.folder.iterdir()) == []
    row = Row.objects.get(event="Compilation render failed")
    assert row.outcome == "failure" and row.reason_class == "compilation_render_failed"
    assert row.object_id == str(compilation.pk)


def test_a_clip_gone_since_it_was_made_fails_the_join_plainly(
    client, owner, a_case, three, deferred, a_join
):
    signed_in(client, owner)
    compilation = made(client, a_case, three)
    three[1].delete()
    done = compilation_work.render(compilation)
    assert done.state == RenderState.FAILED and a_join == []
    # What it kept of the Clip is still there to read.
    assert len(done.parts) == 3


def test_one_deleted_while_its_file_is_made_leaves_nothing_behind(
    client, owner, a_case, three, deferred, monkeypatch
):
    signed_in(client, owner)
    compilation = made(client, a_case, three, cards=False)
    folder = compilation.folder

    def stand_in(arguments, timeout):
        Path(arguments[-1]).write_bytes(b"x")
        if "concat" in arguments:
            Compilation.objects.filter(pk=compilation.pk).delete()

    class Looked:
        has_audio = True

    monkeypatch.setattr(media, "make_part", stand_in)
    monkeypatch.setattr(media, "probe", lambda path: Looked())
    compilation_work.render(compilation)
    assert not Compilation.objects.exists()
    assert list(folder.iterdir()) == []


def test_a_join_whose_worker_died_is_marked_failed(
    client, owner, a_case, three, deferred
):
    signed_in(client, owner)
    compilation = made(client, a_case, three)
    args = {"compilation_id": str(compilation.pk)}
    assert tasks.give_up_on("render_compilation", args) is True
    compilation.refresh_from_db()
    assert compilation.state == RenderState.FAILED
    # A second sweep finds nothing left to do.
    assert tasks.give_up_on("render_compilation", args) is False


# What comes down --------------------------------------------------------------------


def test_what_comes_down_is_the_file_the_list_and_the_captions(
    client, owner, a_case, three, deferred
):
    signed_in(client, owner)
    compilation = ready(
        made(client, a_case, three, title="Motion: hearing / 14 Nov"), b"the film"
    )
    answer = client.get(reverse("compilation-download", args=[compilation.pk]))
    assert answer.status_code == 200
    body = b"".join(answer.streaming_content) if answer.streaming else answer.content
    bundle = zipfile.ZipFile(io.BytesIO(body))
    names = bundle.namelist()
    assert len(names) == 3
    film = next(name for name in names if name.endswith(".mp4"))
    word = next(name for name in names if name.endswith(" - clips.docx"))
    captions = next(name for name in names if name.endswith(".srt"))
    # A title's slashes and colons never reach a file name.
    assert not any(mark in name for name in names for mark in "/\\:")
    assert bundle.read(film) == b"the film"
    assert bundle.getinfo(film).compress_type == zipfile.ZIP_STORED

    # The captions are timed to the Compilation: the Clip starts 3 s in,
    # after its card, and the line is said 1 s into the Clip.
    cues = bundle.read(captions).decode()
    assert "00:00:04,000 --> 00:00:07,000" in cues
    assert "Officer: Step out of the car." in cues

    document = Document(io.BytesIO(bundle.read(word)))
    text = "\n".join(p.text for p in document.paragraphs)
    cells = "\n".join(
        cell.text
        for table in document.tables
        for row in table.rows
        for cell in row.cells
    )
    assert "Motion: hearing / 14 Nov" in text
    assert compilation_work.WORD_KIND in text
    assert "1. Step out" in text and "3. The hearing date" in text
    assert "Step out of the car." in text
    assert "Ramirez" in cells and "00:03 in the compilation" in cells
    assert "Officer1" in cells


def test_a_download_needs_a_ready_file(client, owner, a_case, three, deferred):
    signed_in(client, owner)
    compilation = made(client, a_case, three)
    url = reverse("compilation-download", args=[compilation.pk])
    assert client.get(url).status_code == 404
    ready(compilation)
    compilation.path.unlink()
    assert client.get(url).status_code == 404
    assert not Row.objects.filter(event="Compilation downloaded").exists()


# The pages ---------------------------------------------------------------------------


def page_data(client, url) -> dict:
    body = client.get(url).content.decode()
    start = body.index('<script id="cp-data" type="application/json">')
    start = body.index(">", start) + 1
    return json.loads(body[start : body.index("</script>", start)])


def test_the_arranging_page_opens_empty_with_ticked_clips_or_from_one(
    client, owner, a_case, three, deferred
):
    signed_in(client, owner)
    base = reverse("compilation-arrange", args=[a_case.pk])
    body = client.get(base).content.decode()
    assert "New compilation" in body and "Make the compilation" in body
    assert "The clips themselves are not changed." in body
    assert "compilation.js" in body

    empty = page_data(client, base)
    assert empty["order"] == [] and len(empty["clips"]) == 3
    assert (empty["cards"], empty["corner"], empty["captions"]) == (True, True, False)
    assert (empty["least"], empty["most"]) == (2, 60)
    assert empty["make_url"] == reverse("compilation-make", args=[a_case.pk])
    one = empty["clips"][0]
    assert one["url"].startswith(f"/case-media/{a_case.pk}/") and one["ready"] is True
    assert "notice" not in one

    waiting = a_clip(
        three[0].recording, owner, "Not ready", state=RenderState.RENDERING
    )
    ids = ",".join(str(c.pk) for c in (three[1], three[0], waiting))
    ticked = page_data(client, f"{base}?clips={ids}")
    # In the order things happened, and never one that is not Ready.
    assert ticked["order"] == [str(three[0].pk), str(three[1].pk)]

    compilation = ready(
        made(client, a_case, [three[2], three[0]], title="Mine", cards=False)
    )
    three[0].delete()
    change = page_data(client, f"{base}?from={compilation.pk}")
    assert change["order"] == [str(three[2].pk)]
    assert change["gone"] == ["Step out"]
    assert change["title"] == "Mine" and change["replace"] == str(compilation.pk)
    assert change["cards"] is False
    assert (
        "Change a compilation"
        in client.get(f"{base}?from={compilation.pk}").content.decode()
    )
    copy = page_data(client, f"{base}?from={compilation.pk}&copy=1")
    assert copy["title"] == "Copy of Mine" and copy["replace"] == ""
    assert client.get(f"{base}?from={uuid.uuid4()}").status_code == 404


def test_the_clips_tab_lists_them_on_a_page_of_their_own(
    client, owner, a_case, three, deferred
):
    signed_in(client, owner)
    tab = client.get(f"/case/{a_case.pk}?tab=clips").content.decode()
    assert "3 clips in this case." in tab
    assert "A compilation is several clips joined into one file" in tab
    assert 'id="cm-make"' in tab and 'id="ct-make-chosen"' in tab
    assert 'id="cm-list"' not in tab

    compilation = ready(made(client, a_case, three, title="For the hearing"))
    failed = made(client, a_case, three[:2], title="Went wrong")
    failed.state = RenderState.FAILED
    failed.save(update_fields=["state"])
    tab = client.get(f"/case/{a_case.pk}?tab=clips").content.decode()
    assert "3 clips and 2 compilations in this case." in tab
    # v1.309.0: the Clips page lists the Clips alone, and the Compilations
    # have the tab's second page, with the same lead and the same pane.
    assert 'id="ct-list"' in tab and 'id="cm-list"' not in tab
    assert ">Compilations <span" in tab
    tab = client.get(f"/case/{a_case.pk}?tab=clips&page=compilations").content.decode()
    assert "3 clips and 2 compilations in this case." in tab
    assert 'id="cm-list"' in tab and 'id="ct-list"' not in tab
    assert 'id="cm-make"' in tab and 'id="ct-pane"' in tab
    assert f'id="compilation-{compilation.pk}"' in tab
    assert "For the hearing" in tab and "In this compilation" in tab
    assert reverse("compilation-download", args=[compilation.pk]) in tab
    assert f"?from={compilation.pk}&amp;copy=1" in tab
    assert compilation.url in tab
    # The failed one offers Retry and no Download.
    assert reverse("compilation-download", args=[failed.pk]) not in tab
    assert tab.count('class="cm-retry"') >= 1 or "cm-retry" in tab
    assert "compilations-tab.js" in tab


def test_they_stay_on_the_tab_when_every_clip_has_gone(
    client, owner, a_case, three, deferred
):
    signed_in(client, owner)
    compilation = ready(made(client, a_case, three))
    Clip.objects.all().delete()
    tab = client.get(f"/case/{a_case.pk}?tab=clips&page=compilations").content.decode()
    assert "0 clips and 1 compilation in this case." in tab
    assert f'id="compilation-{compilation.pk}"' in tab
    assert 'id="ct-list"' not in tab and 'id="ct-pane"' in tab


def test_an_admin_looking_in_sees_them_and_is_offered_no_making(
    client, owner, admin, a_case, three, deferred
):
    signed_in(client, owner)
    compilation = ready(made(client, a_case, three))
    client.logout()
    signed_in(client, admin)
    tab = client.get(f"/case/{a_case.pk}?tab=clips&page=compilations").content.decode()
    assert f'id="compilation-{compilation.pk}"' in tab
    assert 'id="cm-make"' not in tab and 'id="ct-make-chosen"' not in tab
    assert "Change the clips or the order" not in tab
    assert "cm-delete" in tab


# The Case's size ---------------------------------------------------------------------


def test_the_case_counts_what_its_compilations_weigh(
    client, owner, a_case, three, deferred
):
    signed_in(client, owner)
    before = a_case.disk_bytes()
    ready(made(client, a_case, three), b"x" * 4096)
    assert compilations.kept_bytes(a_case) == 4096
    assert a_case.disk_bytes() == before + 4096


# The pieces every page of the app answers to -----------------------------------------


def test_the_word_is_in_the_glossary_and_the_old_one_nowhere_staff_can_see():
    glossary = (APP.parent / "CONTEXT.md").read_text(encoding="utf-8")
    assert "**Compilation**" in glossary
    for path in (
        APP / "templates" / "compilation.html",
        APP / "templates" / "case-compilations.html",
        APP / "templates" / "case-clips.html",
        APP / "static" / "compilation.js",
        APP / "static" / "compilations-tab.js",
    ):
        assert "supercut" not in path.read_text(encoding="utf-8").lower(), path.name

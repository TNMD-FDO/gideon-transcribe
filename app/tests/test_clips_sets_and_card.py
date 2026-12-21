"""v1.308.0: how far along a Compilation is, Sets, and the title card
(Phase 13 chapter 13).

The rules checked here: a Compilation being made says "Waiting its turn",
then which Clip it is on, then "Putting the clips together", from one small
number the media worker writes as it goes, and the tab can ask for it; a Set
is a name of up to 40 characters on some Clips of one Case, one name to a
Case whatever the capitals, sixty at most, kept only while a Clip is in it;
every member of the Case sees and changes the Sets, an Admin who is not a
member only sees them, and nobody else is told the Case is there; the tab
shows a row of Sets, a pill on each Clip's row and the Sets in the page's
data, the Rail's page and the Preservation copy show them to read, and no
audit row is written; a Compilation can begin with a title card of four
seconds (its title, a second line the person typed, how many Clips and how
long), which moves everything after it four seconds later, counts towards
the two hours, is ticked to start with on the arranging page and is off for
every Compilation made before; and the audit rows carry whether there is a
title card and never its words.
"""

from __future__ import annotations

import datetime
import io
import json
from pathlib import Path

import pytest
from core import (
    clip_sets,
    clips_tab,
    compilation_work,
    compilations,
    media,
    preservation,
    settings_store,
    tasks,
)
from core.audit import Row
from core.cases import Case
from core.clip_sets import ClipSet
from core.clips import Clip, RenderState
from core.compilations import Compilation
from core.models import User
from core.recordings import Batch, MediaState, Recording
from core.sharing import Share
from django.urls import reverse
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
def stranger(db):
    return User.objects.from_directory("pbrown", display_name="P Brown")


@pytest.fixture
def admin(db):
    return User.objects.create_local_admin("sets-admin", PASSWORD)


@pytest.fixture
def a_case(owner, colleague):
    settings_store.set_to("clips_available", True)
    settings_store.set_to("folder_management", True)
    settings_store.set_to("sharing", True)
    case = Case.objects.create(owner=owner, name="Ramirez")
    Share.objects.create(case=case, person=colleague)
    return case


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


def a_recording(person, case, title="Stop", video=True):
    recording = Recording.objects.create(
        batch=Batch.objects.create(user=person),
        user=person,
        case=case,
        title=title,
        original_filename="stop.mp4" if video else "call.m4a",
        media_state=MediaState.READY,
        playback_ready=True,
        duration_seconds=600.0,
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


@pytest.fixture
def three(owner, a_case):
    film = a_recording(owner, a_case, "Officer1")
    return [
        a_clip(film, owner, "Step out", start=60.0, length=20.0),
        a_clip(film, owner, "Breath test", start=200.0, length=30.0),
        a_clip(film, owner, "The walk back", start=300.0, length=10.0),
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


def put(client, case, clips, add=(), remove=()):
    return client.post(
        reverse("clip-sets", args=[case.pk]),
        data=json.dumps(
            {
                "clips": [str(clip.pk) for clip in clips],
                "add": list(add),
                "remove": list(remove),
            }
        ),
        content_type="application/json",
    )


def the_tab(client, case) -> str:
    return client.get(f"/case/{case.pk}?tab=clips").content.decode()


def the_compilations(client, case) -> str:
    """The tab's Compilations page (v1.309.0 gave them a page of their own)."""
    return client.get(f"/case/{case.pk}?tab=clips&page=compilations").content.decode()


def text_of(body: bytes) -> str:
    document = Document(io.BytesIO(body))
    cells = [
        cell.text
        for table in document.tables
        for row in table.rows
        for cell in row.cells
    ]
    return "\n".join([p.text for p in document.paragraphs] + cells)


# How far along ----------------------------------------------------------------


def test_the_words_follow_the_step(owner, a_case, three, client, deferred):
    signed_in(client, owner)
    one = made(client, a_case, three)
    assert one.step == 0
    said = []
    for step in range(5):
        one.step = step
        told = compilations.progress(one)
        said.append((told["words"], told["share"]))
    assert [words for words, share in said] == [
        "Waiting its turn",
        "Clip 1 of 3",
        "Clip 2 of 3",
        "Clip 3 of 3",
        "Putting the clips together",
    ]
    shares = [share for words, share in said]
    # The bar only ever fills, and is not full until the file is ready.
    assert shares == sorted(shares) and shares[0] == 0 and shares[-1] < 100


def test_the_worker_writes_where_it_is(
    owner, a_case, three, client, deferred, monkeypatch
):
    signed_in(client, owner)
    one = made(client, a_case, three, cards=True, title_card=True)
    seen = []

    def part(arguments, *, timeout):
        seen.append(Compilation.objects.get(pk=one.pk).step)
        Path(arguments[-1]).write_bytes(b"a part")

    monkeypatch.setattr(media, "make_part", part)
    monkeypatch.setattr(
        media, "probe", lambda path: type("Probe", (), {"has_audio": True})()
    )
    compilation_work.render(one)
    one.refresh_from_db()
    assert one.state == RenderState.READY
    # The title card and each Clip's card are part of the Clip they come
    # before: the title card and card and Clip 1, card and Clip 2, card and
    # Clip 3, then the join.
    assert seen == [1, 1, 1, 2, 2, 3, 3, 4]


def test_the_tab_can_ask_and_shows_it(owner, a_case, three, stranger, client, deferred):
    signed_in(client, owner)
    one = made(client, a_case, three)
    Compilation.objects.filter(pk=one.pk).update(step=2)
    answer = client.get(reverse("compilation-state", args=[one.pk])).json()
    assert answer["state"] == "rendering" and answer["words"] == "Clip 2 of 3"
    assert answer["step"] == 2 and 0 < answer["share"] < 100

    page = the_compilations(client, a_case)
    assert page.count('<span class="cm-far-words">Clip 2 of 3</span>') == 2
    assert 'class="cm-far"' in page and '<progress value="' in page
    script = (APP / "static" / "compilations-tab.js").read_text(encoding="utf-8")
    assert ".cm-far-words" in script and "one.words" in script
    # The Rail's Clips page says the same words under Rendering.
    assert "Clip 2 of 3" in client.get("/clips").content.decode()

    # A change, or a retry, starts again from waiting.
    Compilation.objects.filter(pk=one.pk).update(state=RenderState.FAILED, step=3)
    client.post(reverse("compilation-retry", args=[one.pk]))
    one.refresh_from_db()
    assert one.step == 0 and compilations.progress(one)["words"] == "Waiting its turn"

    # Ready, there is nothing to say.
    Compilation.objects.filter(pk=one.pk).update(state=RenderState.READY)
    assert "cm-far" not in the_compilations(client, a_case)
    assert client.get(reverse("compilation-state", args=[one.pk])).json() == {
        "state": "ready"
    }

    signed_in(client, stranger)
    assert client.get(reverse("compilation-state", args=[one.pk])).status_code == 404


# Sets -------------------------------------------------------------------------


def test_a_set_is_a_name_on_clips_of_one_case(owner, a_case, three):
    first, second, third = three
    assert (
        clip_sets.change(
            a_case, owner, [first.pk, second.pk], ["  For the   hearing "], []
        )
        == ""
    )
    one = ClipSet.objects.get()
    assert one.name == "For the hearing" and one.case == a_case and one.user == owner
    # The same name in other capitals is the same Set.
    assert clip_sets.change(a_case, owner, [third.pk], ["for the HEARING"], []) == ""
    assert ClipSet.objects.count() == 1 and one.clips.count() == 3
    assert clip_sets.change(a_case, owner, [third.pk], ["Driver's side"], []) == ""

    told = clip_sets.standing(a_case)
    assert [(s["name"], s["count"]) for s in told["sets"]] == [
        ("Driver's side", 1),
        ("For the hearing", 3),
    ]
    ids = {s["name"]: s["id"] for s in told["sets"]}
    assert told["clips"][str(third.pk)] == [
        ids["Driver's side"],
        ids["For the hearing"],
    ]
    assert clip_sets.names_by_clip(a_case)[str(first.pk)] == ["For the hearing"]

    # 40 characters, and a name of nothing is refused with nothing changed.
    assert clip_sets.change(a_case, owner, [first.pk], ["x" * 60], []) == ""
    assert ClipSet.objects.filter(name="x" * 40).exists()
    assert (
        clip_sets.change(a_case, owner, [first.pk], ["Kept", "   "], [])
        == clip_sets.NO_NAME
    )
    assert not ClipSet.objects.filter(name="Kept").exists()


def test_a_set_lasts_while_a_clip_is_in_it(owner, a_case, three):
    first, second, _third = three
    clip_sets.change(a_case, owner, [first.pk, second.pk], ["For the hearing"], [])
    one = ClipSet.objects.get()
    clip_sets.change(a_case, owner, [first.pk], [], [str(one.pk)])
    assert [s["count"] for s in clip_sets.of_case(a_case)] == [1]
    # The last Clip taken out: the Set is gone.
    clip_sets.change(a_case, owner, [second.pk], [], [str(one.pk)])
    assert not ClipSet.objects.exists()
    # The last Clip deleted: the Set is not shown, and its name is free.
    clip_sets.change(a_case, owner, [first.pk], ["For the hearing"], [])
    first.delete()
    assert clip_sets.of_case(a_case) == []
    clip_sets.change(a_case, owner, [second.pk], ["for the hearing"], [])
    assert [s["name"] for s in clip_sets.of_case(a_case)] == ["For the hearing"]


def test_a_clip_of_another_case_and_too_many_sets_are_refused(owner, a_case, three):
    other = Case.objects.create(owner=owner, name="Other")
    elsewhere = a_clip(a_recording(owner, other, "Elsewhere"), owner, "Not here")
    assert (
        clip_sets.change(a_case, owner, [three[0].pk, elsewhere.pk], ["Mixed"], [])
        == clip_sets.GONE
    )
    assert clip_sets.change(a_case, owner, [], ["None"], []) == clip_sets.GONE
    assert not ClipSet.objects.exists()

    for number in range(clip_sets.SETS_MOST):
        assert (
            clip_sets.change(a_case, owner, [three[0].pk], [f"Set {number}"], []) == ""
        )
    assert (
        clip_sets.change(a_case, owner, [three[0].pk], ["One more"], [])
        == clip_sets.TOO_MANY
    )
    assert ClipSet.objects.count() == clip_sets.SETS_MOST == 60
    # A name already there is not one more.
    assert clip_sets.change(a_case, owner, [three[1].pk], ["set 7"], []) == ""


def test_members_change_sets_and_nobody_else(
    owner, colleague, admin, stranger, a_case, three, client
):
    signed_in(client, colleague)
    answer = put(client, a_case, three[:2], add=["For the hearing"])
    assert answer.status_code == 200
    told = answer.json()
    assert [(s["name"], s["count"]) for s in told["sets"]] == [("For the hearing", 2)]
    assert set(told["clips"]) == {str(three[0].pk), str(three[1].pk)}
    one = ClipSet.objects.get()
    # No audit row, as a rename writes none.
    assert not Row.objects.filter(event__icontains="set").exists()

    signed_in(client, owner)
    assert put(client, a_case, three[:1], remove=[str(one.pk)]).status_code == 200
    assert one.clips.count() == 1
    assert put(client, a_case, three[:1], add=[""]).status_code == 400

    # An Admin who is not a member sees them and changes nothing.
    signed_in(client, admin)
    refused = put(client, a_case, three[:1], add=["Admin's own"])
    assert (
        refused.status_code == 403 and refused.json()["error"] == clip_sets.NOT_THEIRS
    )
    assert ClipSet.objects.count() == 1
    theirs = the_tab(client, a_case)
    assert "For the hearing" in theirs and 'id="ct-set-chosen"' not in theirs
    assert '"may_change": false' in theirs

    signed_in(client, stranger)
    assert put(client, a_case, three[:1], add=["Theirs"]).status_code == 404

    settings_store.set_to("clips_available", False)
    signed_in(client, owner)
    assert put(client, a_case, three[:1], add=["Off"]).status_code == 403


def test_the_tab_shows_the_sets(owner, a_case, three, client):
    signed_in(client, owner)
    bare = the_tab(client, a_case)
    # No Set in the Case: no row of them, and the ways in are still there.
    assert '<div class="ct-sets" id="ct-sets" hidden>' in bare
    assert 'id="ct-set-chosen"' in bare and "Add to a set" in bare
    assert 'placeholder="Find by title, note, set or the words said"' in bare
    assert '<option value="set">set</option>' in bare

    clip_sets.change(
        a_case, owner, [one.pk for one in three[:2]], ["For the hearing"], []
    )
    clip_sets.change(a_case, owner, [three[1].pk], ["Driver's side"], [])
    page = the_tab(client, a_case)
    assert '<div class="ct-sets" id="ct-sets">' in page
    ids = {s["name"]: s["id"] for s in clip_sets.of_case(a_case)}
    hearing = ids["For the hearing"]
    assert (
        f'<button type="button" class="pill small ct-set" data-set="{hearing}">'
        "For the hearing (2)</button>" in page
    )
    assert 'data-set="-">In no set (1)</button>' in page
    assert "Show all" in page
    # A pill on the row of each Clip that is in one, in the Sets' order.
    row = page.split(f'id="clip-{three[1].pk}"')[1].split(
        '<template class="ct-pane-src">'
    )[0]
    assert row.index("Driver&#x27;s side") < row.index("For the hearing")
    assert row.count('class="pill small ct-setpill"') == 2
    none = page.split(f'id="clip-{three[2].pk}"')[1].split(
        '<template class="ct-pane-src">'
    )[0]
    assert "ct-setpill" not in none
    # The page's own copy, which the script draws from after a change.
    data = json.loads(
        page.split('id="ct-sets-data" type="application/json">')[1].split("</script>")[
            0
        ]
    )
    assert data["may_change"] is True and data["url"] == reverse(
        "clip-sets", args=[a_case.pk]
    )
    assert data["clips"][str(three[1].pk)] == [ids["Driver's side"], hearing]
    assert clips_tab.rows(a_case, owner)[0]["sets"] is not None

    script = (APP / "static" / "clips-tab.js").read_text(encoding="utf-8")
    for words in (
        "Name a new set, or choose one below",
        "Already in this case:",
        "Take the clip out of this set",
        '" of them in it"',
        "A new set",
        "In no set",
    ):
        assert words in script, words


def test_the_rails_page_and_the_preservation_copy_show_sets(
    owner, a_case, three, client
):
    clip_sets.change(
        a_case, owner, [three[0].pk], ["For the hearing", "Driver's side"], []
    )
    signed_in(client, owner)
    page = client.get("/clips").content.decode()
    assert page.count('<span class="pill small ct-setpill">') == 2
    assert "For the hearing" in page

    by_name = {item.name: item for item in preservation.plan(a_case, owner)}
    record = text_of(by_name["07 Record of clips"].word())
    assert "Sets" in record and "Driver's side; For the hearing" in record


# The title card ---------------------------------------------------------------


def test_the_title_card_moves_everything_four_seconds(
    owner, a_case, three, client, deferred
):
    signed_in(client, owner)
    plain = made(client, a_case, three, cards=False)
    # Nothing said about one: none, as every Compilation made before has none.
    assert plain.title_card is False and plain.title_line == ""
    assert [part["at_in"] for part in plain.parts] == [0, 20.0, 50.0]
    assert plain.seconds == 60.0 and "title card" not in plain.made_with

    carded = made(
        client,
        a_case,
        three,
        cards=False,
        title="Motion hearing",
        title_card=True,
        title_line="  Shown at the   hearing of 14 November ",
    )
    assert carded.title_card is True
    assert carded.title_line == "Shown at the hearing of 14 November"
    assert compilations.LEAD_SECONDS == 4.0
    assert [part["at_in"] for part in carded.parts] == [4.0, 24.0, 54.0]
    assert carded.seconds == 64.0
    assert carded.made_with.startswith("a title card")
    # 80 characters, and no second line without a card.
    longer = made(client, a_case, three, title_card=True, title_line="y" * 200)
    assert len(longer.title_line) == 80
    without = made(client, a_case, three, title_card=False, title_line="Not kept")
    assert without.title_line == ""

    # The two hours count it.
    parts = [{"seconds": compilations.LONGEST_SECONDS / 2 - 1.0} for _ in range(2)]
    assert compilations.too_long(parts, False) == ""
    assert "two hours" in compilations.too_long(parts, False, True)


def test_the_card_says_the_title_the_line_and_what_follows(
    owner, a_case, three, client, deferred, monkeypatch
):
    signed_in(client, owner)
    one = made(
        client,
        a_case,
        three,
        cards=False,
        title="Motion hearing, 14 November",
        title_card=True,
        title_line="Shown at the hearing",
    )
    words = compilation_work.title_words(one)
    assert [text for text, size, dim in words] == [
        "Motion hearing, 14 November",
        "Shown at the hearing",
        "3 clips, 1 min 4 s",
    ]
    # Never the Case's name, and no person's.
    assert not any("Ramirez" in text or "Smith" in text for text, size, dim in words)

    made_parts = []

    def part(arguments, *, timeout):
        made_parts.append(arguments)
        Path(arguments[-1]).write_bytes(b"a part")

    monkeypatch.setattr(media, "make_part", part)
    monkeypatch.setattr(
        media, "probe", lambda path: type("Probe", (), {"has_audio": True})()
    )
    compilation_work.render(one)
    # The title card, three Clips, the join; the card first, four seconds.
    assert len(made_parts) == 5
    first = " ".join(made_parts[0])
    assert "color=c=black" in first and "d=4.000" in first
    assert made_parts[0][-1].endswith("part-000.ts")


def test_the_pane_and_the_arranging_page_know_the_card(
    owner, a_case, three, client, deferred
):
    signed_in(client, owner)
    one = made(
        client, a_case, three, title_card=True, title_line="Shown at the hearing"
    )
    Compilation.objects.filter(pk=one.pk).update(state=RenderState.READY)
    page = the_compilations(client, a_case)
    pane = page.split('<template class="cm-pane-src">')[1].split("</template>")[0]
    assert '<span class="t">00:00</span>' in pane and "The title card" in pane
    assert 'class="t" data-at="0" data-until="4' in pane
    assert "a title card" in pane
    assert "The title card in the file keeps the title it was made with." in pane

    # A new one starts ticked; a change or a copy starts from what it had.
    def arranging(query=""):
        body = client.get(
            reverse("compilation-arrange", args=[a_case.pk]) + query
        ).content.decode()
        return json.loads(
            body.split('id="cp-data" type="application/json">')[1].split("</script>")[0]
        ), body

    fresh, body = arranging()
    assert fresh["lead"] is True and fresh["own"] == "" and fresh["lead_seconds"] == 4.0
    assert fresh["next_title"] == "Compilation 2"
    for words in (
        "At the start",
        "A title card",
        "how many clips are in it and how long it runs, for four seconds. "
        "Nothing else goes on it unless you type it here.",
        "A second line, if you want one. For example: "
        "Shown at the hearing of 14 November",
    ):
        assert words in body, words
    assert body.index("At the start") < body.index("Between the clips")
    assert 'id="cp-own" maxlength="80"' in body
    changing, _ = arranging(f"?from={one.pk}")
    assert changing["lead"] is True and changing["own"] == "Shown at the hearing"
    Compilation.objects.filter(pk=one.pk).update(title_card=False, title_line="")
    copying, _ = arranging(f"?from={one.pk}&copy=1")
    assert copying["lead"] is False

    script = (APP / "static" / "compilation.js").read_text(encoding="utf-8")
    assert "title_card: S.lead" in script and '"The title card"' in script


def test_the_audit_row_says_whether_and_never_what(
    owner, a_case, three, client, deferred
):
    signed_in(client, owner)
    made(
        client,
        a_case,
        three,
        title="Motion hearing",
        title_card=True,
        title_line="A line nobody should find in the log",
    )
    row = Row.objects.get(event="Compilation created")
    kept = json.dumps(
        {field.name: str(getattr(row, field.name)) for field in row._meta.fields}
    )
    assert "title_card" in kept
    assert "nobody should find" not in kept and "Motion hearing" not in kept


# The database, the glossary, the chapter, the changelog, the guide ------------


def test_the_words_are_written_down():
    glossary = (ROOT / "CONTEXT.md").read_text(encoding="utf-8")
    assert "**Set**:" in glossary
    entry = glossary.split("**Set**:")[1].split("\n\n")[0]
    assert "_Avoid_" in entry and "label" in entry and "tag" in entry
    assert "title card" in glossary.split("**Compilation**:")[1].split("\n\n")[0]

    chapter = (ROOT / "docs" / "spec" / "SPEC-PHASE-13.md").read_text(encoding="utf-8")
    thirteen = chapter.split("## 13. The Clips tab, refined")[1]
    for words in (
        "Waiting its turn",
        "In no set",
        "A title card",
        "Tried before the Release",
    ):
        assert words in thirteen, words

    changes = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    section = changes.split("## v1.308.0")[1].split("\n## v")[0]
    assert "Models: unchanged\nDatabase: migrates" in section
    for words in ("Sets", "title card", "Waiting its turn"):
        assert words in section, words

    guide = (ROOT / "docs" / "user-guide.md").read_text(encoding="utf-8")
    for words in ("**Sets**", "**A title card**", "**Waiting its turn**"):
        assert words in guide, words

    migrations = sorted(
        path.name for path in (APP / "core" / "migrations").glob("0135_*.py")
    )
    assert len(migrations) == 1

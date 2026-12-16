"""The guided Speakers page (Phase 5 chapter 3, "The guided page", v1.148.0):
the Speakers address draws the guide, the question and its context from
the check's state; the classic page stays at /classic; the script keeps
the six rules' pieces and acts only through the endpoints the page had.

Since v1.286.0 the page goes line by line ("Manage speakers, line by line";
tests/test_manage_line_by_line.py): the steps are Say who, then Yes or no to
each line, for each Speaker in turn, and the answers go through the door the
recording's page uses."""

from pathlib import Path

import pytest
from core import settings_store
from tests.helpers import signed_in
from tests.test_people import a_case as _a_case  # noqa: F401
from tests.test_people import a_recording
from tests.test_people import owner as _owner  # noqa: F401

HERE = Path(__file__).resolve().parents[1]


@pytest.fixture
def owner(_owner):  # noqa: F811
    return _owner


@pytest.fixture
def a_case(_a_case):  # noqa: F811
    return _a_case


def test_the_speakers_address_is_the_guided_page_and_classic_is_kept(
    owner, a_case, client
):
    recording = a_recording(owner, a_case)
    signed_in(client, owner)
    page = client.get(f"/recording/{recording.pk}/speakers").content.decode()
    assert 'id="sg"' in page and 'id="guide"' in page
    assert 'id="sg-focus"' in page and 'id="sg-context"' in page
    assert 'id="sg-next"' in page and 'id="sg-back"' in page and 'id="sg-undo"' in page
    assert "speakers-guided.js" in page and "preview.js" in page
    assert 'id="sg-cards"' in page and "Done for now" in page
    assert f"/recording/{recording.pk}/speakers/classic" in page
    # The classic page keeps what the guided page no longer has as steps
    # (v1.286.0): the check's proposals, beside the lanes, zoom and swap.
    assert "Lanes, zoom, swap and the check's proposals (the classic page)" in page
    # The classic page is the page as it was, at its own address.
    classic = client.get(f"/recording/{recording.pk}/speakers/classic").content.decode()
    assert 'class="sp-cast"' in classic and 'id="sg"' not in classic
    assert 'class="viewer speakers-page"' in classic
    # POST at the Speakers address is still the rename and merge endpoint.
    answer = client.post(
        f"/recording/{recording.pk}/speakers",
        data='{"from": "Speaker 1", "to": "Dana Reyes", "role": ""}',
        content_type="application/json",
    )
    assert answer.status_code == 200


def test_the_no_type_line_and_the_empty_page_sit_in_the_guided_frame(
    owner, a_case, client
):
    settings_store.set_to("speaker_check_available", True)
    settings_store.set_to("voices_types", "Jail call")
    recording = a_recording(owner, a_case)
    signed_in(client, owner)
    page = client.get(f"/recording/{recording.pk}/speakers").content.decode()
    assert "This recording has no type, so the check reads the words alone" in page
    recording.transcript.segments.all().delete()
    page = client.get(f"/recording/{recording.pk}/speakers").content.decode()
    assert "no speaker labels to tag" in page and 'id="guide"' not in page
    settings_store.set_to("speaker_check_available", False)


def test_the_script_keeps_the_six_rules_and_the_old_endpoints():
    script = (HERE / "static" / "speakers-guided.js").read_text(encoding="utf-8")
    # Where am I, what now, what next, how back. Since v1.286.0 the steps are
    # Say who, then Yes or no to each line, for each Speaker in turn.
    for piece in (
        '"Step 1 of 2 · Say who"',
        '"Step 2 of 2 · Yes or no to each line"',
        '" · line " + (walk.pos + 1) + " of " + walk.queue.length',
        "Finish",
        "Skip this speaker",
        "Back one line",
    ):
        assert piece in script, piece
    # The answers in plain words, ranked.
    assert "sounds very like" in script and "sounds a bit like" in script
    assert "a name said on the call" in script and '"Who is " + ' in script
    # What went with v1.286.0, by the specification: one answer naming every
    # line, the samples with "not this voice", and Lines in doubt, The
    # check's proposals and Done as steps of this page (the classic page
    # keeps the proposals).
    for gone in (
        "Next voice",
        "Skip this voice",
        "not this voice",
        "Lines in doubt",
        "/stage/",
        "/voice-match/",
        "/corrections/",
        "Accept all",
        "accept-all",
    ):
        assert gone not in script, gone
    # Every act goes through an endpoint the app already had, or one of the
    # two this release adds for the page.
    for url in (
        "/assistant",
        "/segments?words=0",
        "/picker",
        "/speakers/cards",
        "/speakers/undo",
        '"/speaker/by-line"',
        '"/speaker/cant-tell"',
        '/book-check"',
        "speakers/system-line/",
    ):
        assert url in script, url
    css = (HERE / "static" / "app.css").read_text(encoding="utf-8")
    assert (
        ".sg-guide {" in css
        and ".sg-choice.best" in css
        and "@media (max-width: 900px)" in css
    )
    template = (HERE / "templates" / "speakers-guided.html").read_text(encoding="utf-8")
    assert "speakers-classic" in template and "type-hint.js" in template


def test_done_for_now_is_on_the_top_line_and_leads_back_where_they_came_from(
    owner, a_case, client
):
    # v1.258.0: it was the last thing on the page, below the window's foot on
    # a laptop, and always opened the recording's page.
    recording = a_recording(owner, a_case)
    signed_in(client, owner)
    page = client.get(f"/recording/{recording.pk}/speakers").content.decode()
    assert page.count('id="sg-done"') == 1
    assert page.index('id="sg-done"') < page.index('id="guide"')
    top = page.split('class="sg-top"')[1].split('id="guide"')[0]
    foot = page.split('class="sg-foot"')[1]
    assert "Done for now" in top and "Done for now" not in foot
    assert f'href="/recording/{recording.pk}"' in top
    assert "back to the recording" in top
    # From the case's Speakers tab it goes back to the tab, and says so.
    page = client.get(f"/recording/{recording.pk}/speakers?from=case").content.decode()
    top = page.split('class="sg-top"')[1].split('id="guide"')[0]
    assert f'href="/case/{a_case.pk}?tab=speakers"' in top
    assert "back to the case&#x27;s Speakers tab" in top
    assert f'backUrl: "/case/{a_case.pk}?tab=speakers"' in page
    # The tab's naming links open the transcript since v1.260.0 (the one
    # list that asks who a speaker is); its Decide and Hear it on that call
    # links still come here and say where the person came from.
    tab = client.get(f"/case/{a_case.pk}?tab=speakers").content.decode()
    assert f'href="/recording/{recording.pk}?name=next"' in tab
    template = (HERE / "templates" / "case.html").read_text(encoding="utf-8")
    assert "&amp;from=case" in template
    # In its own window the top line carries Close this window instead.
    window = client.get(f"/recording/{recording.pk}/window/speakers").content.decode()
    top = window.split('class="sg-top"')[1].split('id="guide"')[0]
    assert 'id="sg-done-window"' in top and 'id="sg-done"' not in window


def test_from_case_means_nothing_on_a_recording_in_no_case(owner, client):
    recording = a_recording(owner, None)
    signed_in(client, owner)
    page = client.get(f"/recording/{recording.pk}/speakers?from=case").content.decode()
    top = page.split('class="sg-top"')[1].split('id="guide"')[0]
    assert f'href="/recording/{recording.pk}"' in top and "back to the recording" in top

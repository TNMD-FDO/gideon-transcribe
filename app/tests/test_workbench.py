"""The Workbench Layout on the pages that are documents: Upload, Recordings, Batch.

Each page has two shapes, chosen by the width of the window, and the script
asks the same question as the stylesheet. These tests hold the pieces together
without a browser.
"""

from pathlib import Path

APP = Path(__file__).resolve().parent.parent
WIDE = "(min-width: 1280px)"


def page(name):
    return (APP / "templates" / name).read_text(encoding="utf-8")


def script(name):
    return (APP / "static" / name).read_text(encoding="utf-8")


def test_the_upload_page_keeps_its_three_steps_and_gains_the_wide_shape():
    upload = page("upload.html")
    assert 'class="page workbench upload"' in upload
    for step in ("step-1", "step-2", "step-3"):
        assert f'id="{step}"' in upload
    assert "<h2>1. Choose files</h2>" in upload
    assert 'id="exceptions-block"' in upload
    js = script("upload.js")
    assert f'window.matchMedia("{WIDE}")' in js
    # Every step is shown at once on the wide shape, and the review follows.
    assert "element.hidden = allAtOnce() ? false : each !== number;" in js
    # Held too while the files do not fit in the space (v1.291.0).
    assert "start.disabled = !usable().length || roomHeld;" in js


def test_the_recordings_page_is_a_table_with_one_details_block_per_row():
    recordings = page("recordings.html")
    assert 'id="recordings"' in recordings
    assert 'class="pick"' in recordings
    assert 'class="detail-row"' in recordings
    assert 'id="detail-{{ recording.pk }}"' in recordings
    assert 'id="detail-pane"' in recordings
    # The row and the details say the same word, worked out once.
    assert recordings.count("{{ recording.state_word }}") == 2
    js = script("recordings.js")
    assert f'window.matchMedia("{WIDE}")' in js
    assert "pane.appendChild(detail)" in js


def test_the_batch_page_has_the_ready_now_pane():
    batch = page("batch.html")
    assert 'id="ready"' in batch and 'id="ready-none"' in batch
    assert 'id="while-running"' in batch
    js = script("batch.js")
    assert "one.has_transcript" in js
    assert "still to come" in js


def test_the_stylesheet_has_both_shapes_for_the_pages():
    css = script("app.css")
    assert ".panes { display: grid;" in css
    assert "#detail-pane { display: none; }" in css
    wide = css[css.index("@media " + WIDE + " {\n  .page.workbench") :]
    assert "#detail-pane { display: block; }" in wide
    assert '"one two" "one three"' in wide
    assert ".workbench #exceptions-block { display: none; }" in wide


def test_the_cases_pages_share_the_strip_and_the_chooser():
    cases = page("cases.html")
    assert '{% include "cases-tabs.html" %}' in cases
    # One door since the maintainer's ask: the Cases table has no pane and
    # no details under a row; a row opens the case.
    assert 'id="recordings"' in cases and 'id="detail-pane"' not in cases
    assert 'class="pick goes' in cases
    assert "Everyone else's" not in cases
    strip = page("cases-tabs.html")
    for view in ("mine", "everyone", "bin"):
        assert f"who == '{view}'" in strip
    bin_page = page("recycle-bin.html")
    assert '{% include "cases-tabs.html" %}' in bin_page
    one = page("case.html")
    # About this case is the Details tab since v1.165.0, no right column.
    assert 'class="case-details about-case"' in one and "pane-detail" not in one
    # The case page's rows open under themselves: no pane for them.
    assert 'id="recordings"' in one and 'id="detail-pane"' not in one
    js = script("recordings.js")
    assert "pane !== null" in js
    assert 'addEventListener("rows-changed", settle)' in js


def test_the_clips_page_is_one_table_with_a_player():
    clips = page("clips.html")
    assert 'id="clip-filter"' in clips
    assert 'data-of="{{ group.key }}"' in clips
    assert 'class="clipplayer" src="{{ clip.url }}"' in clips
    # One table still: the places are heading rows inside it, not tables.
    assert clips.count("<table") == 1 and 'class="group"' in clips
    # v1.137.3: the table scrolls inside its column instead of running under
    # the pane, and beside the pane the columns the detail repeats are hidden.
    assert '<div class="tbl-wrap">' in clips
    assert '<table class="tbl as-cards clips" id="recordings">' in clips
    assert 'class="muted cameras"' in clips and 'class="muted saved"' in clips
    css = script("app.css")
    assert ".panes.benched .tbl.clips .acts { display: none; }" in css
    js = script("clips.js")
    assert 'new Event("rows-changed")' in js


def test_the_notes_page_bar_has_boost_and_the_sides():
    """v1.122.0: the recording page's two controls on the Notes page's bar,
    the audio graph built again for each player the left side makes."""
    bar = page("notes-desk.html")
    assert 'id="np-boost"' in bar and 'id="np-balance"' in bar
    assert 'id="np-balance-label" hidden' in bar
    js = script("notes-page.js")
    assert "createMediaElementSource(player)" in js
    assert "sound.source.disconnect()" in js
    assert "told.two_channel" in js


def test_the_panel_pages_spread_out_and_the_guides_have_their_rail():
    for name in (
        "panel/audit.html",
        "panel/users.html",
        "panel/settings.html",
        "panel/guide.html",
    ):
        assert "{% block page_class %} workbench{% endblock %}" in page(name), name
    assert 'class="panes audit"' in page("panel/audit.html")
    assert 'class="panes users"' in page("panel/users.html")
    settings = page("panel/settings.html")
    # v1.280.0: a setting's row is its own file, because it now stands in the
    # open, in a fold, or under a message's name.
    assert 'id="row-{{ row.key }}"' in page("panel/setting-row.html")
    assert 'href="#row-{{ row.key }}"' in settings
    for name in ("guide.html", "panel/guide.html"):
        assert 'class="guide-body"' in page(name), name
        assert "guide.js" in page(name), name
    css = script("app.css")
    # v1.280.0: one width for every Panel page. These had run the whole of a
    # wide monitor while the rest stopped at 1100.
    assert ".panel-page.workbench { max-width: none; }" not in css
    assert (
        ".panel-page { padding: 20px 28px 120px; min-width: 0; max-width: 1700px; }"
        in css
    )
    assert ".guide.workbench {" in css
    assert "IntersectionObserver" in script("guide.js")


def test_help_lands_on_the_section_about_the_page():
    from core.templatetags.help_links import SECTIONS, help_url

    assert help_url("recordings").endswith("/#my-recordings")
    assert help_url("viewer").endswith("/#reading-a-transcript")
    assert help_url("panel").endswith("/panel/help")
    assert "#" not in help_url("help")
    # Every anchor is a heading the user guide actually has, as Python-Markdown
    # names it: lower case, spaces to hyphens.
    guide = (APP.parent / "docs" / "user-guide.md").read_text(encoding="utf-8")
    headings = {
        line[3:].strip().lower().replace(" ", "-")
        for line in guide.splitlines()
        if line.startswith("## ")
    }
    for anchor in SECTIONS.values():
        assert anchor in headings, anchor


def test_the_guide_opens_beside_the_page():
    base = page("base.html")
    assert "{% load static help_links icons %}" in base
    assert 'id="help-beside"' in base and 'id="help-pane"' in base
    assert '<div class="shell">' in base
    assert base.count("{% help_url page %}") == 3
    js = script("help-pane.js")
    assert 'window.matchMedia("(min-width: 1500px)")' in js
    assert 'one.id = "help-" + one.id' in js
    css = script("app.css")
    assert ".help-pane {" in css and ".shell > main { flex: 1; min-width: 0; }" in css
    assert "a.help-beside { display: inline-block; }" in css

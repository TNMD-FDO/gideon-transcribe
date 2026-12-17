"""A Summary's size follows its recording, and one cut short goes on (v1.294.0).

The report: a Standard summary of a 70 minute meeting stopped at its cap,
twice, because the size allowed was the same whatever the recording. What
would be expensive to get wrong: a long recording is asked for more words
and given the room and the time to write them; a Short summary stays short;
one still cut at the cap carries on from where it stopped and is stitched
whole; one cut after the last call says so with the way out; and an engine
too small for the larger size gets the ordinary one, never a refusal.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import pytest
from core import assistant, engine, prompts, settings_store
from core.assistant import Summary, SummaryTemplate
from core.audit import Row
from core.jobs import Segment, Transcript
from core.models import User
from core.recordings import Batch, MediaState, Recording
from tests.helpers import signed_in

PASSWORD = "a-long-enough-password"
STATIC = Path(__file__).resolve().parents[1] / "static"


# The arithmetic, without a database ---------------------------------------------


def test_the_size_grows_with_the_transcript_and_a_short_one_never_does():
    past = prompts.SUMMARY_GROWS_PAST
    # Up to about half an hour of talk: the ordinary size.
    assert prompts.summary_growth("standard", 0) == 1.0
    assert prompts.summary_growth("standard", past) == 1.0
    # Past it, in proportion: the 70 minute meeting of the report.
    assert prompts.summary_growth("standard", 26561) == 2.2
    assert prompts.summary_growth("detailed", past * 2) == 2.0
    # Never more than the most, however long the recording.
    assert prompts.summary_growth("standard", 10**7) == prompts.SUMMARY_GROWS_MOST
    # Short is the person's ask for a short one.
    assert prompts.summary_growth("short", 10**7) == 1.0


def test_the_length_line_asks_for_the_grown_words_to_the_hundred():
    assert prompts.length_line("standard") == prompts.LENGTH_LINES["standard"]
    assert prompts.length_line("standard", 1.0) == prompts.LENGTH_LINES["standard"]
    assert prompts.length_line("standard", 2.2) == (
        "Keep the whole summary to about 1,300 words."
    )
    assert prompts.length_line("detailed", 2.0) == (
        "Write up to about 3,000 words; be thorough."
    )
    assert prompts.length_line("short", 4.0) == prompts.LENGTH_LINES["short"]
    assert prompts.length_line("nonsense", 2.0) == (
        "Keep the whole summary to about 1,200 words."
    )
    # The figures in the shipped lines are the ones the growth multiplies.
    for length, words in prompts.LENGTH_WORDS.items():
        assert f"{words:,} words" in prompts.LENGTH_LINES[length]
    said = prompts.summary_input("the car", "standard", growth=2.2)
    assert said.startswith("Keep the whole summary to about 1,300 words.")
    assert "Concentrate on: the car." in said


# Against a fake engine ----------------------------------------------------------


@pytest.fixture
def person(db):
    return User.objects.create_local_admin("asker", PASSWORD)


def a_recording(person, lines: int):
    recording = Recording.objects.create(
        batch=Batch.objects.create(user=person),
        user=person,
        title="Unit meeting",
        original_filename="meeting.wav",
        media_state=MediaState.READY,
        duration_seconds=lines * 7.0,
        diarize=True,
    )
    transcript = Transcript.objects.create(recording=recording, language="en")
    Segment.objects.bulk_create(
        Segment(
            transcript=transcript,
            start=index * 7.0,
            end=index * 7.0 + 6,
            text=(
                "We went through the list again and agreed who would follow "
                f"up on item {index} before the next meeting of the unit."
            ),
            speaker=f"Speaker {index % 3 + 1}",
            speaker_label=f"SPEAKER_{index % 3 + 1}",
        )
        for index in range(lines)
    )
    settings_store.set_to("assistant_available", True)
    return recording


@pytest.fixture
def short_one(person, tmp_path, settings):
    settings.DATA_DIR = tmp_path
    return a_recording(person, 3)


@pytest.fixture
def long_one(person, tmp_path, settings):
    """About an hour and a half of talk: well past the ordinary size."""
    settings.DATA_DIR = tmp_path
    return a_recording(person, 800)


def an_engine(monkeypatch, pieces):
    """An engine that is up and answers each call with the next piece; the
    last piece answers every call after it."""
    monkeypatch.setattr(engine, "is_reachable", lambda: True)
    monkeypatch.setattr(engine, "address", lambda: "http://gideon-generator:8000/v1")
    asked = []
    left = list(pieces)

    def complete(messages, **options):
        asked.append({"messages": messages, **options})
        text, finish = left.pop(0) if len(left) > 1 else left[0]
        return {
            "text": text,
            "finish_reason": finish,
            "input_tokens": 100,
            "output_tokens": 40,
            "model": "the-model",
        }

    monkeypatch.setattr(engine, "complete", complete)
    return asked


def asked_for(recording, person, length="standard") -> Summary:
    template = SummaryTemplate.the_default()
    return Summary.objects.create(
        recording=recording,
        asked_by=person,
        template=template,
        template_name=template.name,
        template_version=template.version,
        length=length,
    )


def growth_of(recording, length="standard") -> float:
    rendered = prompts.render(prompts.lines_of(recording.transcript))
    return prompts.summary_growth(length, prompts.tokens(rendered))


@pytest.mark.django_db
def test_a_long_recording_is_asked_for_more_and_given_the_room_and_the_time(
    long_one, short_one, person, monkeypatch
):
    asked = an_engine(monkeypatch, [("Summary:\nA long meeting.", "stop")])
    growth = growth_of(long_one)
    assert 1.5 < growth <= prompts.SUMMARY_GROWS_MOST

    summary = asked_for(long_one, person)
    assistant.write_summary(summary.pk)
    summary.refresh_from_db()
    assert summary.state == assistant.DONE and not summary.cut_short
    call = asked[-1]
    user = call["messages"][-1]["content"]
    assert prompts.length_line("standard", growth) in user
    assert prompts.LENGTH_LINES["standard"] not in user
    assert call["max_completion_tokens"] == int(1600 * growth)
    assert call["timeout"] == math.ceil(300 * growth)

    # Detailed grows the same way, from its own figures.
    detailed = asked_for(long_one, person, "detailed")
    assistant.write_summary(detailed.pk)
    call = asked[-1]
    assert prompts.length_line("detailed", growth) in call["messages"][-1]["content"]
    assert call["max_completion_tokens"] == int(3500 * growth)

    # Short never grows, and an ordinary recording is as it always was.
    short = asked_for(long_one, person, "short")
    assistant.write_summary(short.pk)
    call = asked[-1]
    assert prompts.LENGTH_LINES["short"] in call["messages"][-1]["content"]
    assert call["max_completion_tokens"] == 800 and call["timeout"] == 300
    plain = asked_for(short_one, person)
    assistant.write_summary(plain.pk)
    call = asked[-1]
    assert prompts.LENGTH_LINES["standard"] in call["messages"][-1]["content"]
    assert call["max_completion_tokens"] == 1600 and call["timeout"] == 300

    # The office's own cap is what grows, not the shipped figure.
    settings_store.set_to("summary_standard_tokens", 2000)
    again = asked_for(long_one, person)
    assistant.write_summary(again.pk)
    assert asked[-1]["max_completion_tokens"] == int(2000 * growth)


@pytest.mark.django_db
def test_a_summary_cut_at_the_cap_goes_on_from_where_it_stopped(
    short_one, person, monkeypatch
):
    asked = an_engine(
        monkeypatch,
        [
            ("Summary:\nIt began at [00:00:00]. The list came up at", "length"),
            ("The list came up at [00:00:07].\nPeople:\n- Speaker 1", "stop"),
        ],
    )
    summary = asked_for(short_one, person)
    assistant.write_summary(summary.pk)
    summary.refresh_from_db()
    assert summary.state == assistant.DONE and not summary.cut_short
    assert summary.stage == ""
    # Cut back to its last whole sentence, then stitched: no seam in a word,
    # nothing said twice.
    assert summary.text == (
        "Summary:\nIt began at [00:00:00]. The list came up at [00:00:07].\n"
        "People:\n- Speaker 1"
    )
    assert summary.citations == {"[00:00:00]": 0.0, "[00:00:07]": 7.0}
    # The second call: the same system and input, then the summary so far as
    # the assistant's turn, then the ask to go on, with the same room.
    assert len(asked) == 2
    first, second = asked[0]["messages"], asked[1]["messages"]
    assert second[:2] == first
    assert second[2] == {
        "role": "assistant",
        "content": "Summary:\nIt began at [00:00:00].",
    }
    assert second[3] == {"role": "user", "content": prompts.CONTINUE_SUMMARY}
    assert asked[1]["max_completion_tokens"] == asked[0]["max_completion_tokens"]
    # One audit row for the summary, the calls counted and their tokens added.
    row = Row.objects.get(event="AI assistant call")
    assert row.details["calls"] == 2 and row.details["cut_short"] is False
    assert row.details["input_tokens"] == 200 and row.details["output_tokens"] == 80


@pytest.mark.django_db
def test_still_cut_after_the_last_call_says_so_and_offers_the_next_length(
    short_one, person, client, monkeypatch
):
    from core import tasks

    monkeypatch.setattr(tasks.write_summary, "defer", lambda **fields: None)
    asked = an_engine(monkeypatch, [("Summary:\nMore and more of it.", "length")])
    summary = asked_for(short_one, person)
    assistant.write_summary(summary.pk)
    summary.refresh_from_db()
    # Three calls at most, and then it is said as it is.
    assert len(asked) == prompts.SUMMARY_CALLS_MOST == 3
    assert summary.state == assistant.DONE and summary.cut_short
    row = Row.objects.get(event="AI assistant call")
    assert row.details["calls"] == 3 and row.details["cut_short"] is True

    signed_in(client, person)
    shown = client.get(f"/recording/{short_one.pk}/assistant").json()["summaries"][0]
    assert shown["cut_short"] is True and shown["longer"] == "detailed"
    assert shown["cut_line"] == (
        "This summary was cut short: it ran past the size allowed for a "
        "Standard summary."
    )
    # Write it again, longer: the same choices at the next length up.
    again = client.post(
        f"/summary/{summary.pk}/regenerate",
        json.dumps({"longer": True}),
        "application/json",
    )
    assert again.status_code == 200
    summary.refresh_from_db()
    assert summary.length == "detailed" and summary.state == assistant.QUEUED
    assert not summary.cut_short and summary.text == ""

    # A Detailed one has no longer length: the line says what is left to do.
    assistant.write_summary(summary.pk)
    summary.refresh_from_db()
    assert summary.cut_short and summary.length == "detailed"
    shown = client.get(f"/recording/{short_one.pk}/assistant").json()["summaries"][0]
    assert shown["longer"] == ""
    assert "the largest size the office allows" in shown["cut_line"]
    assert "ask IT" in shown["cut_line"]

    # A plain Regenerate keeps the length, and "longer" does nothing to a
    # summary that was written whole.
    whole = asked_for(short_one, person)
    whole.state = assistant.DONE
    whole.text = "Summary:\nAll of it."
    whole.save()
    shown = client.get(f"/recording/{short_one.pk}/assistant").json()["summaries"]
    assert {one["id"]: one["cut_line"] for one in shown}[str(whole.pk)] == ""
    client.post(
        f"/summary/{whole.pk}/regenerate",
        json.dumps({"longer": True}),
        "application/json",
    )
    whole.refresh_from_db()
    assert whole.length == "standard"


@pytest.mark.django_db
def test_an_engine_too_small_for_the_larger_size_gets_the_ordinary_one(
    long_one, person, monkeypatch
):
    asked = an_engine(monkeypatch, [("Summary:\nA long meeting.", "stop")])
    first = asked_for(long_one, person)
    assistant.write_summary(first.pk)
    grown = asked[-1]
    assert grown["max_completion_tokens"] > 1600
    # A window with room for what is read and the ordinary cap, no more.
    system, user = (one["content"] for one in grown["messages"])
    tight = prompts.tokens(system) + prompts.tokens(user) + 1600 + 20
    monkeypatch.setattr(assistant, "window", lambda: tight)

    second = asked_for(long_one, person)
    assistant.write_summary(second.pk)
    second.refresh_from_db()
    assert second.state == assistant.DONE
    call = asked[-1]
    assert call["max_completion_tokens"] == 1600 and call["timeout"] == 300
    assert prompts.LENGTH_LINES["standard"] in call["messages"][-1]["content"]


@pytest.mark.django_db
def test_a_cut_summary_that_no_longer_fits_the_engine_is_left_as_it_is(
    short_one, person, monkeypatch
):
    asked = an_engine(monkeypatch, [("Summary:\nMore and more of it.", "length")])
    first = asked_for(short_one, person)
    assistant.write_summary(first.pk)
    system, user = (one["content"] for one in asked[0]["messages"][:2])
    # Room for the first call alone: going on would not fit.
    tight = prompts.tokens(system) + prompts.tokens(user) + 1600 + 5
    monkeypatch.setattr(assistant, "window", lambda: tight)
    asked.clear()
    second = asked_for(short_one, person)
    assistant.write_summary(second.pk)
    second.refresh_from_db()
    assert len(asked) == 1
    assert second.state == assistant.DONE and second.cut_short


# The page and the settings ------------------------------------------------------


def test_the_card_says_it_where_the_text_stops_and_offers_the_way_out():
    script = (STATIC / "assistant.js").read_text(encoding="utf-8")
    assert "one.cut_line" in script and "write-longer" in script
    assert ">Write it again, longer</button>" in script
    assert "{ longer: true }" in script
    # A long summary carrying on says so while it is written.
    assert "Writing a long summary (part " in script


def test_the_settings_say_what_the_caps_now_mean():
    for key in ("summary_standard_tokens", "summary_detailed_tokens"):
        said = settings_store.DEFINITIONS[key].what_it_does
        assert "up to four times" in said and "three calls at most" in said
    short = settings_store.DEFINITIONS["summary_short_tokens"].what_it_does
    assert "three calls at most" in short and "four times" not in short
    assert "longer in proportion" in (
        settings_store.DEFINITIONS["summary_time_seconds"].what_it_does
    )
    # The words match the figures in the code.
    assert prompts.SUMMARY_GROWS_MOST == 4 and prompts.SUMMARY_CALLS_MOST == 3

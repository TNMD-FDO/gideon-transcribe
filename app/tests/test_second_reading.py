"""Phase 1 chapter 7, Second reading (v1.303.0, service 0.11.0).

The rules checked here: the Panel's switch ships Off, and with it Off the
request the service is given is the one it always was; with it On an upload
asks for a Second reading and a recording made in the app never does; a
Transcript with a recovered place shows the Audio not clear banner with its
words as they are, no line marked, and one row in Details and in the
Processing record; a Transcript whose Second reading recovered nothing
shows nothing new anywhere; the words under the switch are the ones the
maintainer agreed; the documents say the same.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from core import doubt, exports, queue, settings_store
from core.jobs import Job, Run
from core.models import LoginSession, User
from core.recordings import Batch, MediaState, Recording, Side
from django.urls import reverse

PASSWORD = "a-long-enough-password"
ROOT = Path(__file__).resolve().parent.parent.parent

BANNER = (
    "Audio not clear. Words in this transcript may be wrong or missing. "
    "Listen to the recording before relying on any line. If a clearer copy "
    "of the recording exists, upload that one."
)
ASKED = {
    "repeat_share": 0.01,
    "repeats_caught": False,
    "repeats_shown_once": 0,
    "words_left_out": 0,
    "pieces_unclear": 0,
    "words_unlengthed": 1,
    "second_reading": True,
    "pieces_thin": 5,
    "pieces_read_again": 5,
    "pieces_checked": 3,
    "second_reading_stopped": False,
    "second_reading_model": "large-v3",
}
RECOVERED = {**ASKED, "pieces_recovered": 2, "words_recovered": 61}
NOTHING = {**ASKED, "pieces_recovered": 0, "words_recovered": 0}


@pytest.fixture
def person(db):
    return User.objects.create_local_admin("reader", PASSWORD)


def line(start: float, text: str) -> dict:
    words = [
        {"word": word, "start": start + index * 0.1, "end": start + index * 0.1 + 0.1}
        for index, word in enumerate(text.split())
    ]
    return {
        "start": start,
        "end": start + 2.0,
        "text": text,
        "language": "en",
        "words": words,
    }


def a_recording(person, **more) -> Recording:
    return Recording.objects.create(
        batch=Batch.objects.create(user=person),
        user=person,
        title="an interview",
        original_filename="an-interview.mp4",
        media_state=MediaState.READY,
        **more,
    )


def a_transcript(person, counts: dict):
    recording = a_recording(person)
    side = Side.objects.create(recording=recording, number=1)
    job = Job.objects.create(recording=recording, batch=recording.batch)
    run = Run.objects.create(job=job, side=side)
    result = {
        "language": {"detected": "en", "probability": 1.0},
        "word_timestamps": {"present": True, "reason": None},
        "segments": [line(1.0, "Good evening."), line(46.0, "Step out of the car.")],
        "settings_used": {
            "recogniser": "qwen3-asr",
            "model": "qwen3-asr-1.7b",
            "task_run": "transcribe",
            "pieces": 4,
            "piece_seconds": 45.0,
            **counts,
        },
        "service": {"version": "0.11.0"},
    }
    return queue._store(job, {run.pk: result})


def sign_in(client, person) -> None:
    client.force_login(person)
    LoginSession.objects.create(user=person, session_key=client.session.session_key)


# The switch and the request ---------------------------------------------------


@pytest.mark.django_db
def test_the_switch_ships_off_and_only_an_upload_ever_asks(person):
    known = settings_store.DEFINITIONS["second_reading"]
    assert known.default is False and known.kind == settings_store.TOGGLE
    assert known.page == settings_store.TRANSCRIPTION
    assert known.group == "What can be changed: uploads only"
    assert settings_store.get("second_reading") is False

    recording = a_recording(person)
    side = Side.objects.create(recording=recording, number=1)
    run = Run.objects.create(
        job=Job.objects.create(recording=recording, batch=recording.batch), side=side
    )
    # A Second reading is Qwen3-ASR's alone (ADR 0035, v1.320.0): this is an
    # office that set the Panel's Recogniser for uploads back to it.
    settings_store.set_to("upload_recogniser", "Qwen3-ASR")
    # Off: the request is the one it always was, with no new key at all.
    asked = queue.request_for(run)
    assert asked["recogniser"] == "qwen3-asr" and "second_reading" not in asked

    settings_store.set_to("second_reading", True)
    asked = queue.request_for(run)
    assert asked["second_reading"] is True and asked["recogniser"] == "qwen3-asr"

    # A recording made in the app is Whisper's, and is never read again.
    live = a_recording(person, live={"started": "2026-12-18T09:00:00"})
    assert live.is_live
    live_run = Run.objects.create(
        job=Job.objects.create(recording=live, batch=live.batch),
        side=Side.objects.create(recording=live, number=1),
    )
    asked = queue.request_for(live_run)
    assert asked["recogniser"] == "whisper" and "second_reading" not in asked


def test_the_words_under_the_switch_are_the_ones_agreed():
    known = settings_store.DEFINITIONS["second_reading"]
    assert known.name == "Second reading"
    assert known.what_it_does == (
        "When an upload has a stretch with plenty of sound but few words, the "
        "app reads that stretch again in shorter cuts. The new words are kept "
        "only where a second model, Whisper, hears at least half of them too, "
        "and the transcript shows the Audio not clear banner. This adds a few "
        "seconds to most uploads and several minutes to a recording of many "
        "hours. It applies to the uploads Qwen3-ASR writes."
    )
    assert known.when_changed == (
        "Applies to recordings transcribed from now on. A recording already "
        "transcribed gains its recovered places on Process again."
    )


# A recovered place --------------------------------------------------------------


@pytest.mark.django_db
def test_a_recovered_place_shows_the_banner_as_it_is_and_one_row(client, person):
    transcript = a_transcript(person, RECOVERED)
    recording = transcript.recording
    assert doubt.recovered(transcript) == {"places": 2, "words": 61}
    # Not one of the two older causes: the Doubtful words row has nothing to say.
    assert doubt.counts(transcript) is None and doubt.details(transcript) == ""
    # The banner, with its own words and no sentence added.
    assert doubt.banner(transcript) == {
        "head": "Audio not clear.",
        "rest": BANNER[len("Audio not clear. ") :],
    }
    assert doubt.notice(transcript) == BANNER

    sign_in(client, person)
    page = " ".join(
        client.get(reverse("viewer", args=[recording.pk])).content.decode().split()
    )
    assert (
        "<p><b>Audio not clear.</b> "
        + BANNER[len("Audio not clear. ") :]
        + "</p></div>"
    ) in page
    assert page.index('id="doubt-notice"') < page.index('id="cast"')
    for never in ("read a second time", "missed at first", "Second reading"):
        assert never not in page, never

    # No line is marked.
    lines = client.get(reverse("segments", args=[recording.pk])).json()["segments"]
    assert [one["doubt"] for one in lines] == [None, None]

    rows = client.get(reverse("details", args=[recording.pk])).json()["rows"]
    names = [name for name, _ in rows]
    assert "Doubtful words" not in names
    assert dict(rows)["Second reading"] == "2 places read again, 61 words added"

    # An export says the banner once among its notices, and nothing on a line.
    text = exports.plain_text(recording)
    head, _, body = text.partition("\r\n\r\n")
    assert BANNER in head and doubt.REPEAT_LEGEND not in head
    assert "second" not in body.lower() and "not clear" not in body
    record = dict(exports._provenance(recording, transcript, [], 0, "x"))
    assert record["Second reading"] == "2 places read again, 61 words added"
    assert not record.get("Doubtful words")


@pytest.mark.django_db
def test_a_second_reading_that_recovered_nothing_shows_nothing(client, person):
    transcript = a_transcript(person, NOTHING)
    recording = transcript.recording
    assert doubt.recovered(transcript) is None and doubt.banner(transcript) is None
    assert doubt.notice(transcript) == "" and doubt.second_reading(transcript) == ""

    sign_in(client, person)
    page = client.get(reverse("viewer", args=[recording.pk])).content.decode()
    assert "doubt-notice" not in page
    rows = client.get(reverse("details", args=[recording.pk])).json()["rows"]
    assert "Second reading" not in [name for name, _ in rows]
    assert "not clear" not in exports.plain_text(recording)


def test_the_row_counts_in_plain_words_and_sums_two_sides():
    class Held:
        def __init__(self, *runs):
            self.provenance = {
                str(at): {"settings_used": used} for at, used in enumerate(runs)
            }
            self.provenance["n"] = 3

    one = Held({"pieces_recovered": 1, "words_recovered": 1})
    assert doubt.second_reading(one) == "1 place read again, 1 word added"
    many = Held(
        {"pieces_recovered": 12, "words_recovered": 1486},
        {"pieces_recovered": 1, "words_recovered": 14},
        # A Run that recovered nothing adds nothing, whatever else it says.
        {"pieces_recovered": 0, "words_recovered": 99, "pieces_read_again": 40},
        # A Run from before the service knew of it.
        {"recogniser": "qwen3-asr"},
    )
    assert doubt.second_reading(many) == "13 places read again, 1,500 words added"
    assert doubt.recovered(Held({"pieces_recovered": "x"})) is None
    assert doubt.recovered(None) is None and doubt.second_reading(None) == ""


def test_a_recovered_place_beside_repeats_keeps_the_repeats_sentence():
    class Both:
        provenance = {
            "1": {
                "settings_used": {
                    "repeats_caught": True,
                    "repeats_shown_once": 37,
                    "words_left_out": 1680,
                    "pieces_recovered": 4,
                    "words_recovered": 120,
                }
            }
        }

    told = doubt.notice(Both())
    assert "repeated itself in 37 places; each is shown once." in told
    assert told.startswith("Audio not clear.") and "second" not in told.lower()
    assert doubt.second_reading(Both()) == "4 places read again, 120 words added"
    assert doubt.details(Both()).startswith("37 repeats shown once")


# The documents ----------------------------------------------------------------


def test_the_documents_say_the_same():
    def read(name: str) -> str:
        return (ROOT / name).read_text(encoding="utf-8")

    spec = read("docs/spec/SPEC-PHASE-1.md")
    assert "### Second reading (2026-12-18; built in v1.303.0, service 0.11.0)" in spec
    assert "- **2026-12-18, v1.303.0 (service 0.11.0), at the maintainer's word" in spec
    assert "I only want the banner at the top" in spec
    glossary = read("CONTEXT.md")
    entry = glossary.split("**Second reading**:\n", 1)[1].split("\n\n", 1)[0]
    assert "thin piece" in entry and "recovered place" in entry
    assert "Until v1.128.0 the name meant something else" in entry
    known = settings_store.DEFINITIONS["second_reading"]
    catalogue = read("docs/spec/ADMIN-SETTINGS-CATALOGUE.md")
    row = next(
        one for one in catalogue.splitlines() if one.startswith("| Second reading |")
    )
    assert known.what_it_does in row and known.when_changed in row
    assert "| On or Off | Off |" in row
    assert '"What can be changed: uploads only"' in catalogue
    contract = read("docs/whisperx-api.md")
    assert "| `second_reading` | boolean |" in contract
    assert "- 2026-12-18, **service 0.11.0** (v1.303.0;" in contract
    # The mend of how Whisper is let go (v1.303.1).
    assert "- 2026-12-18, **service 0.11.1** (v1.303.1)" in contract
    for key in ("pieces_recovered", "words_recovered", "second_reading_stopped"):
        assert f"`{key}`" in contract, key
    assert "**Second reading** (v1.303.0; Phase 1 chapter 7)." in read(
        "docs/admin-guide.md"
    )
    assert "**Second reading** (v1.303.0)." in read("docs/user-guide.md")
    log = read("CHANGELOG.md")
    section = log.split("## v1.303.0, 2026-12-18\n")[1].split("\n## v")[0]
    assert "Models: unchanged\nDatabase: unchanged" in section
    assert "ships off" in section and "Second reading" in section
    note = read("docs/research/second-reading.md")
    assert "| 50% | 39 | 25 | 1,486 |" in note
    # The service and the note agree on the figures.
    service = read("whisperx-service/service/recognising.py")
    for figure in (
        "THIN_LEAST_SECONDS = 20.0",
        "THIN_LEAST_SOUND_SECONDS = 15.0",
        "SECOND_CUTS = 3",
        "SECOND_LEAST_GAIN = 10",
        "SECOND_VOUCH_SHARE = 0.5",
    ):
        assert figure in service, figure
    for name in (
        "docs/research/second-reading.md",
        "docs/user-guide.md",
        "docs/admin-guide.md",
    ):
        assert "\u2014" not in read(name).split("**Second reading**")[-1], name

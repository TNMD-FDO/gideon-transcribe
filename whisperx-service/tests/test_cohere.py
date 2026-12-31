"""Cohere Transcribe's path (Phase 1 chapter 7, "Cohere Transcribe writes
uploads", ADR 0035; service 0.13.0). The rules first, which need no card,
then the path run whole with stand-ins for whisperx, the Cohere Transcribe
container and the card, because no test machine has a card."""

import dataclasses
import json
import queue
import sys
import types

import numpy as np
import pytest
from service import cohere_client, errors, model_process, recognising
from service.recognising import Word

RATE = 16000


def words(texts: list[str], step: float = 0.4, piece: int = 0) -> list[Word]:
    return [
        Word(text, round(at * step, 3), round(at * step + 0.3, 3), piece)
        for at, text in enumerate(texts)
    ]


# The lines ---------------------------------------------------------------------


def test_a_sentence_end_starts_a_line_only_once_the_line_holds_twelve_words():
    short = ["Stop.", "Hands", "up.", "Now.", "Turn", "around.", "Do", "it", "now."]
    assert len(short) == 9
    # Under Qwen3-ASR's rule every short sentence is a line of its own.
    assert len(recognising.lines_of(words(short), {})) == 5
    # Under Cohere Transcribe's they stay together.
    built = recognising.lines_of(
        words(short), {}, sentence_least_words=recognising.SENTENCE_LEAST_WORDS
    )
    assert [line["text"] for line in built] == [" ".join(short)]

    long = (
        "one two three four five six seven eight nine ten eleven twelve. " * 2
    ).split()
    built = recognising.lines_of(
        words(long), {}, sentence_least_words=recognising.SENTENCE_LEAST_WORDS
    )
    assert [len(line["words"]) for line in built] == [12, 12]


def test_the_pause_and_the_caps_still_cut_a_line_under_twelve_words():
    said = words(["yes", "sir.", "no", "sir."])
    late = [
        dataclasses.replace(one, start=one.start + 5, end=one.end + 5) for one in said
    ]
    built = recognising.lines_of(
        said + late, {}, sentence_least_words=recognising.SENTENCE_LEAST_WORDS
    )
    assert len(built) == 2
    many = words(["word"] * 100, step=0.1)
    built = recognising.lines_of(
        many, {}, sentence_least_words=recognising.SENTENCE_LEAST_WORDS
    )
    assert max(len(line["words"]) for line in built) <= recognising.LONGEST_LINE_WORDS


# The loops ---------------------------------------------------------------------


def test_a_loop_is_a_run_written_ten_times_or_more():
    assert recognising.loops(["thank", "you."] * 9) == 0
    assert recognising.loops(["Thank", "you."] * 10) == 1
    assert recognising.loops(["go"] * 9 + ["stop"] + ["go"] * 12) == 1
    # A person who gives the same order four times is not a loop.
    assert recognising.loops(["get", "out", "of", "the", "car"] * 4) == 0
    assert recognising.loops([]) == 0


# The languages -----------------------------------------------------------------


def test_a_lines_language_is_the_count_of_its_small_words():
    guess = recognising.line_guess
    assert guess(["i", "was", "at", "the", "house", "with", "my", "brother"]) == "en"
    assert guess(["yo", "estaba", "en", "la", "casa", "con", "mi", "hermano"]) == "es"
    # One small word says, on a line of four words or fewer.
    assert guess(["okay"]) == "en"
    assert guess(["sí", "señor"]) == "es"
    # A tie, a longer line with one small word, and no small word say nothing.
    assert guess(["the", "la"]) == ""
    assert guess(["martinez", "went", "home", "yesterday", "the"]) == ""
    assert guess(["martinez"]) == ""


def test_a_line_that_cannot_say_takes_the_line_before_and_the_first_the_one_after():
    lines = [
        {"text": "Martinez."},
        {"text": "Yo estaba en la casa."},
        {"text": "Ramirez."},
        {"text": "I was at the house with him."},
        {"text": "Okay."},
    ]
    assert recognising.line_languages(lines) == ["es", "es", "es", "en", "en"]
    # Where no line says anything, the language found stands.
    silent = [{"text": "Martinez."}, {"text": "Ramirez."}]
    assert recognising.line_languages(silent, otherwise="es") == ["es", "es"]
    assert recognising.line_languages([]) == []


def test_each_piece_takes_the_language_most_of_its_lines_seconds_carry():
    pieces = [(0, 45 * RATE), (45 * RATE, 90 * RATE), (90 * RATE, 120 * RATE)]
    lines = [
        {"start": 1.0, "end": 9.0, "language": "en"},
        {"start": 10.0, "end": 12.0, "language": "es"},
        {"start": 50.0, "end": 70.0, "language": "es"},
    ]
    rows = recognising.pieces_by_language(pieces, lines, "en")
    assert [row["language"] for row in rows] == ["en", "es", "en"]
    assert [row["seconds"] for row in rows] == [45.0, 45.0, 30.0]
    part = recognising.language_part(rows, None)
    assert part["detected"] == "en" and part["mixed"] is True


# The levels --------------------------------------------------------------------


def test_the_levels_are_one_figure_a_step_and_tell_loud_from_quiet():
    loud = np.full(RATE, 0.5, dtype="float32")
    quiet = np.full(RATE, 0.05, dtype="float32")
    told = recognising.levels(np.concatenate([loud, quiet, np.zeros(RATE, "float32")]))
    assert told["step_seconds"] == 0.1 and len(told["db"]) == 30
    assert told["db"][0] == pytest.approx(-6.0, abs=0.1)
    assert told["db"][10] == pytest.approx(-26.0, abs=0.1)
    assert told["db"][0] - told["db"][10] == pytest.approx(20.0, abs=0.1)
    assert told["db"][-1] == -120.0
    assert recognising.levels(np.zeros(10, "float32")) == {
        "step_seconds": 0.1,
        "db": [],
    }


# The path, whole ---------------------------------------------------------------


@dataclasses.dataclass
class Options:
    initial_prompt: str | None = None


class Whisper:
    """The pipeline whisperx hands back, as far as detection uses it."""

    def __init__(self, hears: list[tuple[str, float]]):
        self.options = Options()
        self.windows = list(hears)
        self.asked = 0
        self.tokenizer = types.SimpleNamespace(encode=lambda text: text.split())
        self.model = types.SimpleNamespace(detect_language=self.detect_language)

    def detect_language(self, audio):
        language, probability = self.windows[self.asked % len(self.windows)]
        self.asked += 1
        return language, probability, None

    def transcribe(self, audio, batch_size, language, task, progress_callback=None):
        return {"language": language or "ru", "segments": [{"text": "privet"}]}


SAID = "He said step out of the car. I was at the house with my brother then."
LOOP = "Thank you. " * 12


@pytest.fixture
def run(monkeypatch, tmp_path):
    """A job of 120 seconds under Cohere Transcribe: three pieces. The
    container writes SAID for each, at whatever Sureness `state` gives the
    piece, and a loop where `state` says a piece loops."""
    rng = np.random.default_rng(5)
    audio = (rng.standard_normal(120 * RATE) * 0.3).astype("float32")
    loads: list[tuple] = []
    sent: list[dict] = []
    state: dict = {
        "whisper": None,
        "hears": [("en", 0.98)],
        "loops": set(),
        "still_loops": False,
        "sureness": {},
        "said": SAID,
        "fail_at": None,
    }

    def load_model(source, device, compute_type, vad_options):
        loads.append((source, device, compute_type))
        state["whisper"] = Whisper(state["hears"])
        return state["whisper"]

    fake = types.ModuleType("whisperx")
    fake.load_audio = lambda path: audio
    fake.load_model = load_model
    monkeypatch.setitem(sys.modules, "whisperx", fake)

    def recognise(wav, timeout, language=None, again=False):
        seconds = (len(wav) - 44) / 2 / RATE
        piece = len({one["at"] for one in sent if not one["again"]}) - (
            1 if again else 0
        )
        sent.append(
            {"seconds": seconds, "language": language, "again": again, "at": piece}
        )
        if state["fail_at"] is not None and len(sent) > state["fail_at"]:
            raise OSError("HTTP Error 500")
        looping = piece in state["loops"] and (not again or state["still_loops"])
        text = LOOP if looping else state["said"]
        return {
            "words": [
                {"text": one, "start": at * 0.5, "end": at * 0.5 + 0.3}
                for at, one in enumerate(text.split())
            ],
            "sureness": state["sureness"].get(piece, -0.05),
            "untimed": False,
        }

    monkeypatch.setattr(cohere_client, "recognise", recognise)
    monkeypatch.setattr(
        cohere_client,
        "health",
        lambda: {"dtype": "bfloat16", "versions": {"transformers": "5.27.1"}},
    )
    monkeypatch.setattr(model_process, "_vram", lambda: (0.0, 0.0))
    monkeypatch.setattr(model_process, "_card", lambda: {"uuid": None, "name": None})

    engine = model_process.Engine(
        {
            "batch_size": 16,
            "vad_onset": 0.5,
            "vad_offset": 0.363,
            "model_folders": {"large-v3-turbo": "/models/turbo"},
            "model_revisions": {"large-v3-turbo": "0a363e9"},
            "cohere_revision": "cohere-pin",
        }
    )

    def go(**request):
        job = {
            "job_id": "j1",
            "audio_path": str(tmp_path / "j1.wav"),
            "result_path": str(tmp_path / "j1.json"),
            "audio": {"duration_seconds": 120.0},
            "request": {
                "task": "transcribe",
                "recogniser": "cohere-transcribe",
                "model": "large-v3-turbo",
                "language": "",
                "diarize": False,
                "vocabulary": ["Whitfield"],
                "context": "A traffic stop.",
                **request,
            },
        }
        outbox = queue.Queue()
        stages: list[tuple] = []

        def stage(name, percent=None):
            stages.append((name, percent))

        model_process._run_cohere(engine, job, outbox, stage)
        path = tmp_path / "j1.json"
        result = json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
        messages = []
        while not outbox.empty():
            messages.append(outbox.get())
        return types.SimpleNamespace(result=result, stages=stages, messages=messages)

    return types.SimpleNamespace(
        go=go, loads=loads, sent=sent, state=state, engine=engine
    )


def texts_of(result) -> list[str]:
    return [word["word"] for line in result["segments"] for word in line["words"]]


def test_a_job_that_names_its_language_loads_no_whisper_and_is_read_once(run):
    told = run.go(language="en")
    used = told.result["settings_used"]
    assert run.loads == []
    assert len(run.sent) == used["pieces"] == 3
    assert {one["language"] for one in run.sent} == {"en"}
    assert not any(one["again"] for one in run.sent)
    assert texts_of(told.result) == SAID.split() * 3
    assert used["recogniser"] == "cohere-transcribe"
    assert used["model"] == "cohere-transcribe-2.0"
    assert used["model_revision"] == used["recogniser_version"] == "cohere-pin"
    assert used["language_told"] == "en" and used["language_found_by"] == "request"
    # English or Spanish named: the lines are still counted (see below).
    assert used["line_languages"] == "small_words"
    assert {line["language"] for line in told.result["segments"]} == {"en"}
    assert told.result["language"]["detected"] == "en"
    assert told.result["language"]["requested"] == "en"
    assert told.result["word_timestamps"] == {"present": True, "reason": None}
    # Nothing is caught, read a second time or given a span.
    assert used["pieces_read_again"] == 0 and used["repeats_ten_or_more"] == 0
    assert used["repeats_caught"] is False and used["second_reading"] is False
    assert used["words_unlengthed"] == 0 and used["words_untimed"] == 0
    assert "repeats_shown_once" not in used and "words_left_out" not in used
    assert all("doubt" not in line for line in told.result["segments"])
    # The model takes no names, and says so.
    assert used["vocabulary_terms_given"] == 1 and used["vocabulary_terms_used"] == 0
    assert used["prompt_tokens"] == 0
    assert told.result["service"]["cohere"] == {"transformers": "5.27.1"}
    assert "levels" not in told.result
    assert told.stages[-1] == ("finishing", None)


def test_a_job_that_names_no_language_is_told_nothing_and_loads_no_whisper(run):
    # Service 0.13.1: Whisper's windows are not asked. They had taken the
    # first such upload on a server for a language the model does not know.
    run.state["hears"] = [("nn", 0.86)]
    told = run.go()
    used = told.result["settings_used"]
    assert run.loads == [] and run.state["whisper"] is None
    assert len(run.sent) == used["pieces"] == 3
    assert {one["language"] for one in run.sent} == {None}
    assert used["recogniser"] == "cohere-transcribe"
    assert used["language_told"] is None
    assert used["language_found_by"] == "small_words"
    assert "language_detect_seconds" not in used
    assert used["line_languages"] == "small_words"
    assert "does not use" in used["model_note"]
    assert {line["language"] for line in told.result["segments"]} == {"en"}
    assert told.result["language"]["detected"] == "en"
    assert told.result["language"]["requested"] == ""
    assert told.result["language"]["windows"] == []
    assert told.result["language"]["mixed"] is False
    assert "detected" not in [message["type"] for message in told.messages]
    assert texts_of(told.result) == SAID.split() * 3


def test_a_whisper_model_left_by_the_job_before_is_let_go_first(run):
    # As under Qwen3-ASR: the two never share the card across a reading.
    run.engine.pipeline = Whisper([("en", 0.9)])
    run.engine.model_name = "large-v3-turbo"
    run.go()
    assert run.engine.pipeline is None and run.engine.model_name is None
    assert run.loads == []


def test_a_file_in_two_languages_is_counted_line_by_line(run):
    run.state["said"] = (
        "Yo estaba en la casa con mi hermano y mi tío esa noche entonces. "
        "I was at the house with my brother and my uncle that night."
    )
    told = run.go()
    used = told.result["settings_used"]
    assert {one["language"] for one in run.sent} == {None}
    assert used["language_told"] is None and used["line_languages"] == "small_words"
    heard = {line["language"] for line in told.result["segments"]}
    assert heard == {"en", "es"}
    assert told.result["language"]["mixed"] is True
    assert set(told.result["language"]["combined"]) == {"en", "es"}
    assert told.result["language"]["detected"] in {"en", "es"}


def test_a_spanish_file_that_names_no_language_is_found_spanish_by_its_words(run):
    run.state["said"] = (
        "Yo estaba en la casa con mi hermano y mi tío esa noche entonces. "
        "Pero ella no estaba porque ya era muy tarde para nosotros."
    )
    told = run.go()
    assert {line["language"] for line in told.result["segments"]} == {"es"}
    assert told.result["language"]["detected"] == "es"
    assert told.result["language"]["mixed"] is False


def test_a_file_whose_words_say_no_language_is_taken_for_english(run):
    # The count knows Spanish and English alone. Another language sent
    # without being named is written as spoken and its lines are labelled
    # English: the page says to choose the language for such a recording.
    run.state["said"] = "Privet mir zdravstvuyte spasibo pozhaluysta."
    told = run.go()
    assert {line["language"] for line in told.result["segments"]} == {"en"}
    assert told.result["language"]["detected"] == "en"
    assert model_process.COUNTED_OTHERWISE == "en"


def test_a_conversation_sent_as_spanish_keeps_its_english_lines_as_english(run):
    # Service 0.13.1: the Upload page's box says a conversation partly in
    # English reads wholly in English. The English lines are told apart by
    # the count, so nothing writes English under them; Spanish stands as the
    # file's language because the person said so.
    run.state["said"] = (
        "Yo estaba en la casa con mi hermano y mi tío esa noche entonces. "
        "I was at the house with my brother and my uncle that night."
    )
    told = run.go(language="es")
    used = told.result["settings_used"]
    assert {one["language"] for one in run.sent} == {"es"}
    assert used["language_told"] == "es" and used["language_found_by"] == "request"
    assert used["line_languages"] == "small_words"
    assert {line["language"] for line in told.result["segments"]} == {"en", "es"}
    assert told.result["language"]["detected"] == "es"
    assert told.result["language"]["requested"] == "es"
    assert model_process.COUNTED_LANGUAGES == ("", "en", "es")


def test_a_line_that_cannot_say_takes_the_language_named(run):
    run.state["said"] = "Privet mir zdravstvuyte spasibo pozhaluysta."
    told = run.go(language="es")
    assert {line["language"] for line in told.result["segments"]} == {"es"}
    assert told.result["language"]["detected"] == "es"


def test_a_language_named_outside_spanish_and_english_stands_on_every_line(run):
    told = run.go(language="fr")
    used = told.result["settings_used"]
    assert {one["language"] for one in run.sent} == {"fr"}
    assert used["line_languages"] == "one" and used["language_found_by"] == "request"
    assert {line["language"] for line in told.result["segments"]} == {"fr"}
    assert told.result["language"]["detected"] == "fr"
    assert told.result["language"]["mixed"] is False


def test_a_piece_that_looped_is_read_once_more_and_that_reading_stands(run):
    run.state["loops"] = {1}
    told = run.go(language="en")
    used = told.result["settings_used"]
    assert [one["again"] for one in run.sent] == [False, False, True, False]
    assert used["pieces_read_again"] == 1 and used["repeats_ten_or_more"] == 0
    assert texts_of(told.result) == SAID.split() * 3
    assert used["repeat_share"] == 0.0


def test_a_loop_the_setting_did_not_end_stays_as_written_and_is_counted(run):
    run.state["loops"] = {1}
    run.state["still_loops"] = True
    told = run.go(language="en")
    used = told.result["settings_used"]
    assert used["pieces_read_again"] == 1 and used["repeats_ten_or_more"] == 1
    # Read twice and no more; every word of it is kept, and no line marked.
    assert len(run.sent) == 4
    assert texts_of(told.result).count("Thank") == 12
    assert used["repeat_share"] > 0.2 and used["repeats_caught"] is False
    assert all("doubt" not in line for line in told.result["segments"])


def test_the_words_of_an_unsure_piece_are_counted_and_nothing_is_done_to_them(run):
    run.state["sureness"] = {2: -0.41}
    told = run.go(language="en")
    used = told.result["settings_used"]
    each = len(SAID.split())
    assert used["words_written"] == 3 * each
    assert used["words_unsure"] == each and used["pieces_unsure"] == 1
    assert used["unsure_below"] == -0.3
    assert used["sureness_mean"] == pytest.approx((-0.05 - 0.05 - 0.41) / 3, abs=1e-4)
    assert texts_of(told.result) == SAID.split() * 3


def test_the_lines_are_cut_at_twelve_words_before_a_sentence_end(run):
    told = run.go(language="en")
    assert told.result["settings_used"]["sentence_least_words"] == 12
    # SAID is a sentence of seven words and one of nine: one line, where
    # Qwen3-ASR's rule would make two.
    first = told.result["segments"][0]
    assert first["text"] == SAID and first["start"] == 0.0


def test_the_levels_come_with_the_result_only_when_asked(run):
    told = run.go(language="en", side_levels=True)
    levels = told.result["levels"]
    assert levels["step_seconds"] == 0.1 and len(levels["db"]) == 1200


def test_a_piece_the_container_fails_on_fails_the_job_with_a_class_the_line_knows(run):
    run.state["fail_at"] = 1
    with pytest.raises(model_process.RecogniserDown) as told:
        run.go(language="en")
    assert model_process._class_of(told.value) in errors.REASON_CLASSES
    assert model_process._class_of(told.value) == "recogniser_unavailable"


def test_a_container_that_is_not_answering_fails_the_job_before_anything_loads(
    run, monkeypatch
):
    monkeypatch.setattr(cohere_client, "health", lambda: None)
    with pytest.raises(model_process.RecogniserDown):
        run.go()
    assert run.loads == [] and run.sent == []


def test_a_file_of_a_few_milliseconds_is_not_sent(run, monkeypatch):
    whisperx = sys.modules["whisperx"]
    monkeypatch.setattr(
        whisperx, "load_audio", lambda path: np.zeros(64, dtype="float32")
    )
    told = run.go(language="en")
    assert run.sent == [] and told.result["segments"] == []
    assert told.result["settings_used"]["words_written"] == 0
    assert told.result["settings_used"]["repeat_share"] == 0.0


def test_the_model_list_and_the_pull_know_the_model():
    import yaml
    from service.models_file import MODELS_FILE, Models

    raw = yaml.safe_load(MODELS_FILE.read_text(encoding="utf-8"))
    assert raw["cohere"]["repository"] == "CohereLabs/cohere-transcribe-2.0"
    assert raw["cohere"]["revision"] == "e7a14c47621a0b2f905fe22e42f601ac0e218201"
    assert raw["cohere"]["licence"] == "Apache-2.0" and raw["cohere"]["gated"] is False
    models = Models.load()
    assert models.cohere.revision == raw["cohere"]["revision"]
    # Qwen3-ASR's two stay until it leaves.
    assert set(models.recogniser) == {"asr", "aligner"}


def test_the_client_sends_the_language_and_whether_to_read_again(monkeypatch):
    seen: dict = {}

    class Answer:
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, *gone):
            return False

        def read(self):
            return b'{"words": []}'

    def urlopen(request, timeout):
        body = request.data
        length = int.from_bytes(body[:4], "big")
        seen.update(json.loads(body[4 : 4 + length]), url=request.full_url)
        return Answer()

    monkeypatch.setenv("COHERE_URL", "http://cohere:8300/")
    monkeypatch.setattr(cohere_client.urllib.request, "urlopen", urlopen)
    assert cohere_client.recognise(b"RIFF", 5.0, language="es", again=True) == {
        "words": []
    }
    assert seen == {
        "again": True,
        "language": "es",
        "url": "http://cohere:8300/v1/recognise",
    }
    # No container named (the Fast lane): never asked, never up.
    monkeypatch.setenv("COHERE_URL", "")
    assert cohere_client.configured() is False and cohere_client.is_up() is False


def test_a_job_that_names_no_language_is_never_handed_to_whisper(
    run, monkeypatch, tmp_path
):
    """Through the model process's own door: asked of Cohere Transcribe with
    no language named, Cohere Transcribe writes it, whatever Whisper would
    have heard (service 0.13.1)."""
    run.state["hears"] = [("ru", 0.97)]
    job = {
        "job_id": "j1",
        "audio_path": str(tmp_path / "j1.wav"),
        "result_path": str(tmp_path / "j1.json"),
        "audio": {"duration_seconds": 120.0},
        "request": {
            "task": "transcribe",
            "recogniser": "cohere-transcribe",
            "model": "large-v3-turbo",
            "language": "",
            "diarize": False,
            "vocabulary": [],
            "context": "",
        },
    }
    model_process._run_one(run.engine, job, queue.Queue())
    result = json.loads((tmp_path / "j1.json").read_text(encoding="utf-8"))
    used = result["settings_used"]
    assert run.loads == [] and len(run.sent) == 3
    assert used["recogniser"] == "cohere-transcribe"
    assert "recogniser_asked" not in used and "recogniser_reason" not in used
    assert result["language"]["detected"] == "en"

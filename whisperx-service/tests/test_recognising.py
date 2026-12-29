"""Qwen3-ASR's path (ADR 0025, service 0.8.0), the parts that need no card:
the pieces, the spanned words, the lines, the speaker split, the languages.
"""

import wave
from io import BytesIO

import numpy as np
from service import recognising
from service.recognising import Word

RATE = 16000


def quiet_at(seconds: float, gaps: list[float], loud: float = 0.5) -> np.ndarray:
    """Noise of a given length with 300 ms of silence at each gap."""
    rng = np.random.default_rng(1)
    audio = (rng.standard_normal(int(seconds * RATE)) * loud).astype("float32")
    for gap in gaps:
        a = int(gap * RATE)
        audio[a : a + int(0.3 * RATE)] = 0.0
    return audio


# The pieces -------------------------------------------------------------------


def test_a_short_file_is_one_piece():
    audio = quiet_at(30.0, [])
    assert recognising.cut_points(audio) == [(0, len(audio))]


def test_pieces_lie_end_to_end_and_cut_at_the_quietest_point():
    # A pause at 43.1 s sits inside the five-second search around the
    # 45-second target, so the cut lands in it; the second target at
    # about 88 s finds its pause at 90.5 s.
    audio = quiet_at(100.0, [43.1, 90.5])
    pieces = recognising.cut_points(audio)
    assert pieces[0][0] == 0 and pieces[-1][1] == len(audio)
    for (_, end), (start, _) in zip(pieces, pieces[1:], strict=False):
        assert end == start
    first_cut = pieces[0][1] / RATE
    assert 43.1 <= first_cut <= 43.4
    second_cut = pieces[1][1] / RATE
    assert 90.5 <= second_cut <= 90.8
    assert len(pieces) == 3


def test_a_tail_under_a_second_stays_on_the_last_piece():
    audio = quiet_at(45.5, [])
    assert len(recognising.cut_points(audio)) == 1


def test_a_cut_never_leaves_a_sliver_at_the_end_of_the_file():
    # Service 0.11.0. A file of 49 seconds whose only quiet is its last
    # 300 ms: the quietest point near the 45-second target is at the very
    # end, and a cut there left a piece of a few milliseconds, which the
    # recogniser cannot read. The tail stays on the piece before it.
    audio = quiet_at(49.0, [48.7])
    pieces = recognising.cut_points(audio)
    assert pieces == [(0, len(audio))]
    for a, b in recognising.cut_points(quiet_at(140.0, [139.75])):
        assert (b - a) / RATE >= 1.0


def test_the_piece_is_a_prepared_wav():
    data = recognising.wav_bytes(np.zeros(RATE, dtype="float32"))
    with wave.open(BytesIO(data), "rb") as handle:
        assert handle.getnchannels() == 1
        assert handle.getsampwidth() == 2
        assert handle.getframerate() == RATE
        assert handle.getnframes() == RATE


# The words --------------------------------------------------------------------


def test_language_names_become_codes_and_back():
    assert recognising.code_of("English") == "en"
    assert recognising.code_of("Spanish,English") == "es"
    assert recognising.code_of("") == ""
    assert recognising.code_of("Klingon") == "klingon"
    assert recognising.name_of("es") == "Spanish"
    assert recognising.name_of("") is None
    assert recognising.name_of("xx") is None


def test_words_move_to_the_whole_files_clock():
    words = recognising.words_of(
        [
            {"text": "Hello", "start": 0.5, "end": 0.9},
            {"text": " ", "start": 1, "end": 1},
        ],
        offset=45.25,
        piece=1,
    )
    assert words == [Word("Hello", 45.75, 46.15, 1)]


def test_a_word_with_no_length_takes_a_span_from_its_neighbours():
    words = [
        Word("one", 1.0, 1.4, 0),
        Word("two", 1.5, 1.5, 0),
        Word("three", 1.6, 2.0, 0),
        Word("four", 2.0, 2.0, 0),
        Word("five", 2.0, 2.4, 0),
    ]
    out, count = recognising.span_unlengthed(words)
    assert count == 2
    # Forward to the next word's start when there is room.
    assert (out[1].start, out[1].end) == (1.5, 1.6)
    # No room forward (the next word starts at the same time) and none back
    # (the previous word ends at the same time): the least span there is.
    assert (out[3].start, out[3].end) == (2.0, 2.05)
    assert all(word.end > word.start for word in out)


# The lines --------------------------------------------------------------------


def test_lines_cut_at_pauses_sentence_ends_and_language_changes():
    words = [
        Word("Good", 0.0, 0.2, 0),
        Word("morning.", 0.3, 0.6, 0),
        Word("How", 0.7, 0.8, 0),
        Word("are", 0.9, 1.0, 0),
        Word("you", 1.1, 1.3, 0),
        Word("fine", 2.5, 2.8, 0),
        Word("gracias", 46.0, 46.4, 1),
    ]
    segments = recognising.lines_of(words, {0: "en", 1: "es"})
    assert [one["text"] for one in segments] == [
        "Good morning.",
        "How are you",
        "fine",
        "gracias",
    ]
    assert [one["language"] for one in segments] == ["en", "en", "en", "es"]
    assert segments[1]["start"] == 0.7 and segments[1]["end"] == 1.3
    assert segments[1]["words"][0] == {"word": "How", "start": 0.7, "end": 0.8}


def test_a_long_line_is_cut_at_the_caps():
    words = [Word(f"w{i}", i * 0.5, i * 0.5 + 0.4, 0) for i in range(50)]
    segments = recognising.lines_of(words, {0: "en"})
    assert all(len(one["words"]) <= recognising.LONGEST_LINE_WORDS for one in segments)
    assert all(
        one["end"] - one["start"] <= recognising.LONGEST_LINE_SECONDS + 0.5
        for one in segments
    )
    assert sum(len(one["words"]) for one in segments) == 50


def test_a_line_is_split_where_the_speaker_changes():
    segments = [
        {
            "start": 0.0,
            "end": 2.0,
            "text": "yes no maybe so",
            "language": "en",
            "speaker": "speaker_0",
            "words": [
                {"word": "yes", "start": 0.0, "end": 0.4, "speaker": "speaker_0"},
                {"word": "no", "start": 0.5, "end": 0.9},
                {"word": "maybe", "start": 1.0, "end": 1.4, "speaker": "speaker_1"},
                {"word": "so", "start": 1.5, "end": 2.0, "speaker": "speaker_1"},
            ],
        }
    ]
    out = recognising.split_at_speakers(segments)
    assert [(one["text"], one["speaker"]) for one in out] == [
        ("yes no", "speaker_0"),
        ("maybe so", "speaker_1"),
    ]
    assert out[0]["end"] == 0.9 and out[1]["start"] == 1.0
    assert out[1]["language"] == "en"


def test_a_line_of_one_voice_is_left_alone():
    segment = {
        "start": 0.0,
        "end": 1.0,
        "text": "yes",
        "words": [{"word": "yes", "start": 0.0, "end": 1.0, "speaker": "speaker_0"}],
    }
    assert recognising.split_at_speakers([segment]) == [segment]


# The languages ----------------------------------------------------------------


def test_the_most_spoken_language_wins_and_mixed_needs_enough_of_the_other():
    pieces = [
        {"offset_seconds": 0.0, "seconds": 45.0, "language": "en"},
        {"offset_seconds": 45.0, "seconds": 45.0, "language": "en"},
        {"offset_seconds": 90.0, "seconds": 30.0, "language": "es"},
    ]
    part = recognising.language_part(pieces, None)
    assert part["detected"] == "en"
    assert part["probability"] == 0.75
    assert part["combined"] == {"en": 0.75, "es": 0.25}
    assert part["mixed"] is True
    assert part["windows"] == []
    assert len(part["pieces"]) == 3

    short = [
        {"offset_seconds": 0.0, "seconds": 45.0, "language": "en"},
        {"offset_seconds": 45.0, "seconds": 45.0, "language": "en"},
        {"offset_seconds": 90.0, "seconds": 4.0, "language": "es"},
    ]
    assert recognising.language_part(short, None)["mixed"] is False


def test_a_requested_language_stands_as_detected():
    part = recognising.language_part(
        [{"offset_seconds": 0.0, "seconds": 10.0, "language": "en"}], "es"
    )
    assert part["requested"] == "es" and part["detected"] == "es"


def test_an_empty_file_has_no_language():
    part = recognising.language_part([], None)
    assert part["detected"] == "" and part["probability"] is None
    assert part["mixed"] is False


def test_a_line_with_no_speaker_takes_its_nearest_neighbours():
    # Service 0.8.1: a fragment none of whose words fell inside a diarizer
    # span is a line of its own under lines cut at pauses; it takes the
    # speaker of the neighbour nearest in time, the previous one when equal.
    segments = [
        {"start": 0.0, "end": 1.0, "text": "a", "speaker": "speaker_0", "words": []},
        {"start": 1.2, "end": 1.6, "text": "b", "words": []},
        {"start": 3.0, "end": 4.0, "text": "c", "speaker": "speaker_1", "words": []},
        {"start": 4.1, "end": 4.4, "text": "d", "words": []},
        {"start": 4.5, "end": 5.0, "text": "e", "speaker": "speaker_0", "words": []},
        {"start": 9.0, "end": 9.5, "text": "f", "words": []},
    ]
    out, filled = recognising.fill_speakers(segments)
    assert filled == 3
    assert [one["speaker"] for one in out] == [
        "speaker_0",
        "speaker_0",  # nearer the line before (0.2 s) than the one after (1.4 s)
        "speaker_1",
        "speaker_1",  # equal gaps of 0.1 s: the previous line
        "speaker_0",
        "speaker_0",  # nothing after it: the previous line
    ]
    assert [one["text"] for one in out] == ["a", "b", "c", "d", "e", "f"]
    assert "speaker" not in segments[1], "the input is not changed"


def test_a_file_with_no_speaker_anywhere_is_left_alone():
    segments = [{"start": 0.0, "end": 1.0, "text": "a", "words": []}]
    assert recognising.fill_speakers(segments) == (segments, 0)


# Doubtful words (service 0.10.0) ----------------------------------------------


def said(text: str, piece: int = 0, at: float = 0.0, lengthed: bool = True):
    """Words half a second apart from `at`, each 0.4 s long, or with no
    length at all, as the aligner leaves a word it could not place."""
    return [
        Word(one, at + i * 0.5, at + i * 0.5 + (0.4 if lengthed else 0.0), piece)
        for i, one in enumerate(text.split())
    ]


def test_a_word_is_compared_without_its_case_or_its_marks():
    assert recognising.token("Thank,") == recognising.token("thank") == "thank"
    assert recognising.token("don't.") == "don't"
    assert recognising.token("...") == ""


def test_a_repeat_needs_six_of_one_word_four_of_two_three_of_more():
    assert recognising.repeats(["no"] * 5) == []
    assert recognising.repeats(["no"] * 6) == [(0, 1, 6)]
    assert recognising.repeats(["thank", "you"] * 3) == []
    assert recognising.repeats(["thank", "you"] * 4) == [(0, 2, 4)]
    assert recognising.repeats(["after", "the", "break"] * 2) == []
    assert recognising.repeats(["hello"] + ["after", "the", "break"] * 3) == [(1, 3, 3)]


def test_a_run_longer_than_twelve_words_is_not_looked_for():
    run = [f"w{i}" for i in range(13)]
    assert recognising.repeats(run * 3) == []
    run = [f"w{i}" for i in range(12)]
    assert recognising.repeats(run * 3) == [(0, 12, 3)]


def test_two_repeats_in_one_piece_are_both_found_and_never_overlap():
    tokens = ["no"] * 6 + ["well"] + ["thank", "you"] * 4
    assert recognising.repeats(tokens) == [(0, 1, 6), (7, 2, 4)]


def test_a_job_under_the_line_comes_back_exactly_as_it_went_in():
    # Ten words of a hundred are a Repeat's later writings: 10%, the share
    # of an ordinary jail call. Nothing is touched, not even the Repeat.
    words = said("no " * 11 + " ".join(f"w{i}" for i in range(89)))
    out, counts = recognising.catch(words)
    assert out is words
    assert counts == {
        "repeat_share": 0.1,
        "repeats_caught": False,
        "repeats_shown_once": 0,
        "repeats_faster_than_speech": 0,
        "repeats_ten_or_more": 1,
        "words_left_out": 0,
        "pieces_unclear": 0,
    }
    assert all("doubt" not in one for one in recognising.lines_of(out, {0: "en"}))


def test_exactly_a_quarter_is_not_over_the_line():
    words = said("no " * 6 + " ".join(f"w{i}" for i in range(14)))
    out, counts = recognising.catch(words)
    assert counts["repeat_share"] == 0.25 and counts["repeats_caught"] is False
    assert out is words


def test_unclear_audio_alone_never_makes_a_job_badly_hit():
    # Every word unplaced and not one Repeat: an ordinary rough recording.
    words = said(" ".join(f"w{i}" for i in range(30)), lengthed=False)
    out, counts = recognising.catch(words)
    assert out is words and counts["repeats_caught"] is False
    assert counts["pieces_unclear"] == 0


def test_a_few_real_repeats_in_a_short_clip_are_left_alone():
    # Somebody shouting one order eight times is most of a short clip, and
    # every word of it was said: under a hundred words of repeats, nothing
    # is touched, whatever the share.
    words = said("Stop right there. " * 8 + "Okay okay.")
    out, counts = recognising.catch(words)
    assert counts["repeat_share"] == round(21 / 26, 4)
    assert counts["repeats_caught"] is False and out is words


def test_a_hundred_words_of_repeats_is_where_it_begins():
    under = said("la " * 100 + "one two three")
    assert recognising.catch(under)[1]["repeats_caught"] is False
    at = said("la " * 101 + "one two three")
    assert recognising.catch(at)[1]["repeats_caught"] is True


# A long run of one sound, as music leaves it: enough to put a job over the
# line whatever else is in it.
STUCK = "la " * 120


def test_a_badly_hit_job_keeps_each_repeat_once_and_says_how_many():
    words = (
        said("Good evening.", piece=0)
        + said("Coming up after the break. " * 9, piece=0, at=2.0)
        + said("no no no no no no no", piece=1, at=50.0)
        + said("Back to you.", piece=1, at=60.0)
        + said(STUCK, piece=2, at=100.0)
    )
    out, counts = recognising.catch(words)
    kept = "Good evening. Coming up after the break. no Back to you. la"
    assert " ".join(one.text for one in out) == kept
    assert counts == {
        "repeat_share": round((40 + 6 + 119) / 177, 4),
        "repeats_caught": True,
        "repeats_shown_once": 3,
        "repeats_faster_than_speech": 0,
        "repeats_ten_or_more": 1,
        "words_left_out": 165,
        "pieces_unclear": 0,
    }
    # The one writing kept is the first, at its own times.
    assert out[2].start == 2.0 and out[2].repeated == 9 and out[2].repeat == 0
    assert out[7].repeated == 7 and out[7].repeat == 1
    assert out[0].repeat == -1 and out[8].repeat == -1


def test_a_repeat_shown_once_is_a_line_of_its_own():
    words = (
        said("Good evening and", piece=0)
        + said("Coming up. After the break " * 9, piece=0, at=1.5)
        + said("so stay there", piece=0, at=30.0)
        + said(STUCK, piece=1, at=100.0)
    )
    out, _ = recognising.catch(words)
    lines = recognising.lines_of(out, {0: "en", 1: "en"})
    assert [one["text"] for one in lines] == [
        "Good evening and",
        # Not cut at its own sentence end, and apart from its neighbours
        # with no pause either side.
        "Coming up. After the break",
        "so stay there",
        "la",
    ]
    assert lines[1]["doubt"] == {"repeated": 9, "piece": 0}
    assert "doubt" not in lines[0] and "doubt" not in lines[2]


def test_a_piece_half_unplaced_is_unclear_audio_and_loses_nothing():
    words = (
        # Piece 0: the Repeats that make the job badly hit, every word timed.
        said(STUCK, piece=0)
        # Piece 1: ten words, five with no length. Unclear audio.
        + said("one two three four five", piece=1, at=65.0)
        + said("six seven eight nine ten", piece=1, at=68.0, lengthed=False)
        # Piece 2: also unclear, and no pause before it.
        + said("a b c d e f g h i j", piece=2, at=70.5, lengthed=False)
        # Piece 3: nine words, too few to judge, though none has a length.
        + said("k l m n o p q r s", piece=3, at=110.0, lengthed=False)
        # Piece 4: ten words, four with no length. Clear.
        + said("t u v w x y", piece=4, at=155.0)
        + said("z1 z2 z3 z4", piece=4, at=158.0, lengthed=False)
    )
    out, counts = recognising.catch(words)
    assert counts["repeats_caught"] is True
    assert counts["pieces_unclear"] == 2
    assert counts["words_left_out"] == 119
    assert [one.unclear for one in out if one.piece == 1] == [True] * 10
    assert [one.unclear for one in out if one.piece == 2] == [True] * 10
    assert not any(one.unclear for one in out if one.piece in (0, 3, 4))

    spanned, _ = recognising.span_unlengthed(out)
    assert [one.unclear for one in spanned] == [one.unclear for one in out]
    lines = recognising.lines_of(spanned, {})
    marked = [one for one in lines if one.get("doubt", {}).get("unclear")]
    # No line runs from one Unclear piece into the next, so each piece has
    # a first line of its own to carry the mark.
    assert {one["doubt"]["piece"] for one in marked} == {1, 2}
    assert " ".join(one["text"] for one in marked) == (
        "one two three four five six seven eight nine ten a b c d e f g h i j"
    )
    assert lines[0]["doubt"] == {"repeated": 120, "piece": 0}


def test_a_repeat_inside_unclear_audio_carries_both_marks():
    words = said("stay tuned " * 60, lengthed=False)
    out, counts = recognising.catch(words)
    assert counts["repeats_shown_once"] == 1 and counts["pieces_unclear"] == 1
    lines = recognising.lines_of(recognising.span_unlengthed(out)[0], {})
    assert len(lines) == 1
    assert lines[0]["text"] == "stay tuned"
    assert lines[0]["doubt"] == {"repeated": 60, "unclear": True, "piece": 0}


# Repeats in one stretch (service 0.12.0, measured anew in 0.12.1) -------------


def junk_timed(text: str, piece: int, at: float, over: float = 200.0):
    """Words as the aligner leaves a stuck piece: none with a length, their
    times spread far past the end of the piece's audio."""
    words = text.split()
    step = over / max(1, len(words))
    return [
        Word(one, round(at + i * step, 3), round(at + i * step, 3), piece)
        for i, one in enumerate(words)
    ]


def long_talk(pieces: range) -> list[Word]:
    """Ordinary talk, eighty different words to a piece of 45 seconds."""
    words: list[Word] = []
    for piece in pieces:
        text = " ".join(f"p{piece}w{i}" for i in range(80))
        words += said(text, piece=piece, at=piece * 45.0)
    return words


def each_45(count: int) -> dict[int, float]:
    return dict.fromkeys(range(count), 45.0)


def test_the_figures_are_the_ones_the_maintainer_chose():
    assert recognising.FASTER_LEAST_TIMES == 10
    assert recognising.FASTER_WORDS_A_SECOND == 6.0
    assert recognising.FASTER_LEAST_SECONDS == 20.0


def test_a_piece_is_judged_by_its_words_over_its_own_seconds():
    assert recognising.faster_than_speech(270, 45.0)
    assert not recognising.faster_than_speech(269, 45.0)
    # A short piece is never judged, nor one whose length is not known.
    assert not recognising.faster_than_speech(200, 19.9)
    assert recognising.faster_than_speech(120, 20.0)
    assert not recognising.faster_than_speech(500, None)


def test_one_stuck_piece_in_a_long_recording_is_shown_once():
    # The piece the office's server read on 2026-12-29, in its figures: 728
    # words for 49.5 seconds of audio, one run of five words written 137
    # times, and the aligner's times running 200 seconds, far past the
    # piece. By those times the Repeat ran at 3.4 words a second, which is
    # why 0.12.0 left it. By the piece's own seconds it is 14.7.
    stuck = junk_timed(
        "so then we went " + "mind the step going down " * 137 + "and after that " * 9,
        piece=5,
        at=225.0,
    )
    assert len(stuck) == 716
    words = long_talk(range(0, 5)) + stuck + long_talk(range(6, 41))
    lengths = {**each_45(41), 5: 49.5}
    out, counts = recognising.catch(words, lengths)
    assert counts == {
        "repeat_share": round((680 + 24) / 3916, 4),
        "repeats_caught": False,
        "repeats_shown_once": 1,
        "repeats_faster_than_speech": 1,
        "repeats_ten_or_more": 1,
        "words_left_out": 680,
        "pieces_unclear": 0,
    }
    assert len(out) == len(words) - 680
    lines = recognising.lines_of(recognising.span_unlengthed(out)[0], {})
    marked = [one for one in lines if "doubt" in one]
    assert [(one["text"], one["doubt"]) for one in marked] == [
        ("mind the step going down", {"repeated": 137, "piece": 5})
    ]
    # A Repeat written fewer than ten times stays word for word, even in
    # the stuck piece: the nine writings after it are all still there.
    assert sum(1 for one in out if one.text == "after") == 9


def test_without_the_pieces_lengths_nothing_is_judged():
    stuck = junk_timed("mind the step going down " * 137, piece=5, at=225.0)
    words = long_talk(range(0, 5)) + stuck + long_talk(range(6, 41))
    out, counts = recognising.catch(words)
    assert out is words and counts["repeats_faster_than_speech"] == 0
    assert counts["repeats_ten_or_more"] == 1


def test_a_long_repeat_in_a_piece_at_a_speaking_pace_stays_word_for_word():
    # Forty writings of four words in a piece of 45 seconds: 160 words,
    # 3.6 a second. Somebody could have said it, so under the quarter it
    # is left alone, and the count says there was such a Repeat.
    chant = said("keep your hands up " * 40, piece=30, at=1350.0)
    words = long_talk(range(0, 30)) + chant
    out, counts = recognising.catch(words, each_45(31))
    assert counts["repeats_caught"] is False and out is words
    assert counts["repeats_ten_or_more"] == 1
    assert counts["repeats_shown_once"] == 0


def test_nine_writings_are_too_few_however_fast_the_piece():
    filler = " ".join(f"x{i}" for i in range(280))
    for times, taken in ((9, 0), (10, 1)):
        stuck = junk_timed(filler + " mind the step" * times, piece=5, at=225.0)
        words = long_talk(range(0, 5)) + stuck
        out, counts = recognising.catch(words, each_45(6))
        assert counts["repeats_faster_than_speech"] == taken
        assert len(words) - len(out) == taken * 27


def test_a_fast_piece_marks_no_piece_unclear_under_the_quarter():
    # The stuck piece is half unplaced and more, and another piece beside
    # it too: Unclear audio is marked only on a badly hit job.
    stuck = junk_timed("mind the step going down " * 60, piece=5, at=225.0)
    rough = said("a b c d e f g h i j k l", piece=6, at=270.0, lengthed=False)
    words = long_talk(range(0, 5)) + stuck + rough + long_talk(range(7, 20))
    out, counts = recognising.catch(words, each_45(20))
    assert counts["repeats_caught"] is False
    assert counts["repeats_shown_once"] == 1 and counts["pieces_unclear"] == 0
    assert not any(one.unclear for one in out)


def test_a_badly_hit_job_counts_none_under_the_second_rule():
    # Over the quarter every Repeat goes under the first rule, and the
    # second has nothing left to count.
    words = junk_timed(STUCK, piece=0, at=0.0) + said("well then", piece=0, at=40.0)
    out, counts = recognising.catch(words, {0: 45.0})
    assert counts["repeats_caught"] is True
    assert counts["repeats_shown_once"] == 1
    assert counts["repeats_faster_than_speech"] == 0


def test_a_stuck_piece_shown_once_is_thin_for_the_second_reading():
    # The Second reading counts a piece's words as the catch would leave
    # them, and gives the catch the pieces' own lengths to judge by.
    import inspect

    source = inspect.getsource(recognising.second_reading)
    assert "catch(words, {i: (b - a) / rate" in source


def test_a_marked_line_split_at_a_speaker_keeps_its_mark_on_both_parts():
    segment = {
        "start": 0.0,
        "end": 2.0,
        "text": "one two",
        "language": "en",
        "doubt": {"unclear": True, "piece": 3},
        "words": [
            {"word": "one", "start": 0.0, "end": 0.5, "speaker": "speaker_0"},
            {"word": "two", "start": 1.0, "end": 2.0, "speaker": "speaker_1"},
        ],
    }
    out = recognising.split_at_speakers([segment])
    assert [one["doubt"] for one in out] == [{"unclear": True, "piece": 3}] * 2


# Second reading (service 0.11.0) ----------------------------------------------


def speech_then_hush(loud_seconds: float, quiet_seconds: float) -> np.ndarray:
    """Loud noise, then a quiet hiss: sound above the background, and the
    background."""
    rng = np.random.default_rng(2)
    loud = rng.standard_normal(int(loud_seconds * RATE)) * 0.3
    quiet = rng.standard_normal(int(quiet_seconds * RATE)) * 0.001
    return np.concatenate([loud, quiet]).astype("float32")


def heard_at(text: str, start: float, piece: int) -> list[Word]:
    """Words a second apart from `start`, in one piece."""
    return [
        Word(one, start + at, start + at + 0.4, piece)
        for at, one in enumerate(text.split())
    ]


def answer_of(text: str, language: str = "English") -> dict:
    return {
        "language": language,
        "words": [
            {"text": one, "start": at * 0.5, "end": at * 0.5 + 0.3}
            for at, one in enumerate(text.split())
        ],
    }


LONG = (
    "we stopped the car at the corner and he asked for my licence and I "
    "gave it to him then he told me to step out and wait by the wall"
)


def test_sound_is_what_stands_above_the_recordings_own_background():
    audio = speech_then_hush(30.0, 60.0)
    active = recognising.sound_frames(audio)
    frame = recognising.SOUND_FRAME_SAMPLES
    assert len(active) == len(audio) // frame
    loud = active[: 30 * RATE // frame]
    quiet = active[30 * RATE // frame :]
    assert loud.mean() > 0.99 and quiet.mean() < 0.01
    assert len(recognising.sound_frames(np.zeros(10, dtype="float32"))) == 0


def test_a_thin_piece_is_long_full_of_sound_and_short_of_words():
    # Three pieces of 30 seconds of sound and one of hush.
    audio = np.concatenate([speech_then_hush(90.0, 0.0), speech_then_hush(0.0, 30.0)])
    pieces = [(0, 30 * RATE), (30 * RATE, 60 * RATE), (60 * RATE, 90 * RATE)]
    pieces.append((90 * RATE, 120 * RATE))
    active = recognising.sound_frames(audio)
    # 5 words over 30 s of sound: thin. 30 words: one a second, not thin.
    # No word at all in the hush: no sound there, so not thin either.
    assert recognising.thin_pieces(pieces, active, {0: 5, 1: 30, 2: 29}) == [0, 2]
    # A piece under twenty seconds is never thin, whatever it holds.
    short = [(0, 19 * RATE)]
    assert recognising.thin_pieces(short, active, {}) == []


def test_a_piece_is_cut_in_three_and_never_into_a_sliver():
    samples = quiet_at(45.0, [14.2, 31.0])
    cuts = recognising.cuts_of(samples)
    assert len(cuts) == 3
    assert cuts[0][0] == 0 and cuts[-1][1] == len(samples)
    assert 14.2 <= cuts[0][1] / RATE <= 14.5 and 31.0 <= cuts[1][1] / RATE <= 31.3
    # Early cuts leave a fourth part of under five seconds: it is joined on,
    # so the last cut is never a sliver. No cut is far under a third.
    for seconds in (20.0, 27.3, 38.9, 45.0, 49.9):
        for gaps in ([], [seconds / 3 - 1.9, 2 * seconds / 3 - 3.8, seconds - 0.4]):
            cuts = recognising.cuts_of(quiet_at(seconds, gaps))
            assert (cuts[-1][1] - cuts[-1][0]) / RATE >= 5.0, (seconds, gaps)
            assert all((b - a) / RATE >= 4.0 for a, b in cuts), (seconds, gaps)
            assert len(cuts) in (2, 3, 4), (seconds, gaps)
            assert cuts[0][0] == 0 and cuts[-1][1] == int(seconds * RATE)
            for (_, end), (start, _) in zip(cuts, cuts[1:], strict=False):
                assert end == start


def test_words_shared_in_order_are_counted_and_half_is_the_line():
    spoken = recognising.spoken
    assert spoken("Stop! Don't move, OK?") == ["stop", "don't", "move", "ok"]
    a = spoken("he asked for my licence and I gave it to him")
    assert recognising.shared_in_order(a, a) == len(a)
    assert recognising.shared_in_order(a, spoken("gave him my licence")) == 2
    assert recognising.shared_in_order(a, []) == 0
    ten = spoken("one two three four five six seven eight nine ten")
    assert recognising.vouched(ten, spoken("one two three four five"))
    assert not recognising.vouched(ten, spoken("one two three four"))
    assert not recognising.vouched(ten, spoken("ten nine eight seven six five"))
    assert not recognising.vouched([], [])


def second(words, read_cut, read_other, rows=None, audio=None):
    audio = speech_then_hush(90.0, 30.0) if audio is None else audio
    pieces = [(0, 45 * RATE), (45 * RATE, 90 * RATE), (90 * RATE, 120 * RATE)]
    rows = rows if rows is not None else [{"language": "en"} for _ in pieces]
    return recognising.second_reading(audio, pieces, words, rows, read_cut, read_other)


def test_a_thin_piece_whisper_vouches_for_takes_the_cuts_words():
    first = (
        heard_at(LONG, 0.0, 0) + heard_at("yes sir", 50.0, 1) + heard_at("ok", 100.0, 2)
    )
    cuts: list[int] = []
    checked: list[int] = []

    def read_cut(samples):
        cuts.append(len(samples))
        return answer_of("he said step out of the car and keep your hands up")

    def read_other(samples, index):
        checked.append(index)
        assert len(samples) == 45 * RATE
        # Whisper hears most of each cut, in its own spelling.
        return " ".join(["He said, step out of the car and keep your hands."] * 3)

    rows = [{"language": "en"}, {"language": ""}, {"language": "en"}]
    words, counts = second(first, read_cut, read_other, rows)
    # Piece 0 has 30 words over 45 s of sound and piece 1 has 2: both thin.
    # The first reading of piece 0 is not bettered by ten words, so only
    # piece 1 is checked; piece 2 is hush and is never read again.
    assert counts == {
        "second_reading": True,
        "pieces_thin": 2,
        "pieces_read_again": 2,
        "pieces_checked": 1,
        "pieces_recovered": 1,
        "words_recovered": 34,
        "second_reading_stopped": False,
    }
    assert len(cuts) == 6 and checked == [1]
    assert [w for w in words if w.piece == 0] == [w for w in first if w.piece == 0]
    assert [w for w in words if w.piece == 2] == [w for w in first if w.piece == 2]
    recovered = [w for w in words if w.piece == 1]
    assert len(recovered) == 36 and recovered[0].text == "he"
    # On the whole file's clock, inside the piece, and in order.
    assert all(45.0 <= w.start < 90.0 for w in recovered)
    assert [w.start for w in recovered] == sorted(w.start for w in recovered)
    assert [w.piece for w in words] == sorted(w.piece for w in words)
    # A piece the first reading heard no language in takes the cuts'.
    assert rows[1]["language"] == "en"


def test_words_whisper_does_not_hear_are_not_kept():
    first = heard_at("yes sir", 50.0, 1)

    def read_cut(samples):
        return answer_of("thank you for watching thank you so much for watching")

    words, counts = second(first, read_cut, lambda samples, index: "music playing")
    assert words == first
    assert counts["pieces_checked"] == 2 and counts["pieces_recovered"] == 0
    assert counts["words_recovered"] == 0


def test_a_piece_the_cuts_do_not_better_by_ten_words_never_reaches_whisper():
    first = heard_at("yes sir I understand", 50.0, 1)

    def read_other(samples, index):
        raise AssertionError("Whisper was asked")

    # Piece 0 held nothing: 3 words in each of three cuts is 9 more, under
    # ten. Piece 1 held 4: 13 would be the least.
    words, counts = second(first, lambda s: answer_of("yes I do"), read_other)
    assert words == first
    assert counts["pieces_read_again"] == 2 and counts["pieces_checked"] == 0


def test_a_recording_with_no_thin_piece_asks_nothing():
    def never(*told):
        raise AssertionError("a reading was asked for")

    full = " ".join(["word"] * 50)
    first = heard_at(full, 0.0, 0) + heard_at(full, 45.0, 1)
    words, counts = second(first, never, never)
    assert words == first and counts["pieces_thin"] == 0
    assert counts["second_reading"] is True


def test_a_repeat_the_catch_would_drop_does_not_hide_a_thin_piece():
    # Piece 0 is one phrase 60 times: 180 words, but a Repeat kept once is
    # 3, so the piece is thin once the catch has had its say. The words the
    # Second reading hands back are the first reading's own where nothing
    # is recovered; the job's catch runs afterwards.
    first = heard_at(" ".join(["thank you everyone"] * 60), 0.0, 0)
    asked: list[int] = []

    def read_cut(samples):
        asked.append(1)
        return answer_of("")

    words, counts = second(first, read_cut, lambda samples, index: "")
    assert asked and counts["pieces_thin"] == 2 and words == first


def test_a_reading_that_fails_ends_it_and_the_first_reading_stands(capsys):
    first = heard_at("yes sir", 50.0, 1)
    calls: list[int] = []

    def read_cut(samples):
        calls.append(1)
        if len(calls) > 3:
            raise OSError("the recogniser container stopped answering")
        return answer_of("he said step out of the car and keep your hands up")

    def read_other(samples, index):
        return " ".join(["he said step out of the car and keep your hands up"] * 3)

    words, counts = second(first, read_cut, read_other)
    # Piece 0 was settled before the fault and keeps its recovered words;
    # piece 1 keeps its first reading.
    assert counts["second_reading_stopped"] is True
    assert counts["pieces_recovered"] == 1 and counts["pieces_read_again"] == 1
    assert [w.text for w in words if w.piece == 1] == ["yes", "sir"]
    assert len([w for w in words if w.piece == 0]) == 36
    # The journal has the fault's kind and no word of any reading.
    told = capsys.readouterr().err
    assert "OSError" in told and "hands" not in told

    def broken(samples, index):
        raise RuntimeError("CUDA out of memory")

    calls.clear()
    words, counts = second(first, lambda s: answer_of(LONG), broken)
    assert words == first and counts["second_reading_stopped"] is True
    assert counts["pieces_recovered"] == 0

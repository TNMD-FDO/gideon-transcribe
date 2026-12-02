"""The comparison against the whole case, by claim (Phase 13 chapter 4,
v1.249.0): the three readings, and the join.

Until v1.249.0 a whole-case comparison read the report against each
recording alone and stacked what came back, so one sentence of the report
returned once for every recording that was pointed somewhere else, worded
afresh each time, and a recording that showed another moment was read as a
difference. Here the claims are read off the report once (`read_claims`);
each recording is asked about that fixed list and answers shows, otherwise
or not here (`ask_recording`); a claim some recording spoke against is read
once more with every recording's lines together, and a reading that holds
another moment or another person is set aside (`read_together`); and the
rows are joined, one per claim (`join`).

From v1.253.0 (Phase 13 chapter 8) the first reading also says, of each
claim, what a recording can hold of it when its words carry a conclusion,
whether it is what an officer said, and the words to search for it by; a
recording that holds the thing under another word, or apart on a colour, a
size, a make or a count by eye, shows it; an officer's own words show what
an officer said; and a claim nothing was found for is searched for in the
recordings read, what the search finds being read once more
(`search_again`), before the join says Not found.

Nothing here keeps a row: `core.comparison` owns the Comparison rows and
calls these with what it has. The functions take a Comparison only to read
its recording's clock, so one that was never saved serves a trial.
"""

from __future__ import annotations

import datetime as dt
import json
import logging
import re
import uuid

from core import assistant, engine, prompts

log = logging.getLogger("transcribe.comparison")

# The most claims kept from one report, and the most one call asks a
# recording about when the whole list does not fit beside its record.
CLAIMS_MOST = 120
CLAIMS_A_CALL = 30
# The record's lines kept beside a row: those within this many seconds of
# its moment, the nearest first. The page shows them under the row and the
# last reading is given them.
LINES_NEAR = 15.0
LINES_KEPT = 12
# The last reading: how many times each claim is read, and the most
# recordings' rows one reading is given. The app acts only where the
# readings agree, as the check does.
TOGETHER_READINGS = 2
TOGETHER_MOST = 12
# Searched again (v1.253.0): the most words kept to search a claim by, the
# most hits one search of the page lists, and the most passages one claim's
# reading is given, a passage being the lines around one hit.
LOOK_WORDS = 8
LOOK_WORD_MOST = 40
LOOK_SHOWN = 40
PASSAGES_MOST = 8
CONCLUSION_MOST = 80
APART_MOST = 120
SAID = "said"
SEEN = "seen"
# Words too common to search a claim by, when the first reading gave none.
_COMMON = frozenset(
    {
        "about",
        "after",
        "again",
        "against",
        "because",
        "before",
        "being",
        "could",
        "during",
        "every",
        "first",
        "found",
        "other",
        "officer",
        "person",
        "police",
        "report",
        "should",
        "their",
        "there",
        "these",
        "thing",
        "those",
        "through",
        "under",
        "until",
        "which",
        "while",
        "would",
    }
)

SHOWS = "shows"
OTHERWISE = "otherwise"
NOT_HERE = "not_here"
# Why a reading was set aside, as the page says it.
ASIDE_MOMENT = "another moment"
ASIDE_PERSON = "another person"
ASIDE_LACKS = "nothing there says otherwise"
ASIDE_BY_HAND = "set aside here"
ASIDE_WORDS = {
    ASIDE_MOMENT: (
        "Read beside the other recordings, it is not the moment the report describes."
    ),
    ASIDE_PERSON: (
        "Read beside the other recordings, it is not the person or the thing "
        "the report describes."
    ),
    ASIDE_LACKS: (
        "Read beside the other recordings, it does not show or say otherwise."
    ),
    ASIDE_BY_HAND: "Set aside by a person on this page.",
}
# A recording's part in a claim, as the strip of squares draws it.
STATE_SHOWS = "shows"
STATE_OTHERWISE = "otherwise"
STATE_ASIDE = "aside"
STATE_OFFICER = "officer"
STATE_NOT_THERE = "none"
# How a row that rests on an officer's words alone opens its why; the check
# (v1.104.0) writes the same words when it moves a row for that reason.
OFFICER_ALONE = "An officer's words alone: "


def _complete(system: str, user: str, cap: int, usage: dict) -> dict:
    from core import comparison

    answer = engine.complete(
        assistant._messages(system, user),
        max_completion_tokens=cap,
        thinking=assistant.thinking(),
        timeout=assistant.time_limit(comparison.FEATURE),
        **assistant.SAMPLING,
    )
    usage["input_tokens"] += answer.get("input_tokens", 0) or 0
    usage["output_tokens"] += answer.get("output_tokens", 0) or 0
    return answer


def _parsed(text: str):
    from core import comparison

    text = comparison._unfenced(text)
    try:
        return json.loads(text)
    except ValueError:
        return json.loads(prompts.salvage_json(text))


def _listed(parsed, key: str) -> list:
    raw = parsed.get(key, []) if isinstance(parsed, dict) else parsed
    if not isinstance(raw, list):
        raise ValueError("not a list")
    return raw


def _a_day(text) -> str:
    """ "2026-01-31" when the text is a day, else nothing."""
    try:
        return dt.date.fromisoformat(str(text).strip()[:10]).isoformat()
    except ValueError:
        return ""


# The first reading: the claims, off the report, once ------------------------------


def read_claims(document, ground_text: str, cap: int, usage: dict) -> dict:
    """The report's claims as a fixed list, each with its page and paragraph,
    and the days the report says they happened. The report is read in windows
    of pages, in one when the whole fits."""
    from core import comparison

    windows = comparison._paragraph_windows(document)
    if not windows:
        raise engine.Problem(engine.ERROR, "the document has no words to compare")
    system = prompts.system_message(
        ground_text, prompts.COMPARISON_CLAIMS, prompts.COMPARISON_CLAIMS_FORMAT
    )

    def user_of(rows: list[dict]) -> str:
        return prompts.comparison_claims_input(
            comparison._paragraph_lines(rows),
            first=rows[0]["page"],
            last=rows[-1]["page"],
        )

    def fits(rows: list[dict]) -> bool:
        return prompts.fits(
            system, user_of(rows), answer_cap=cap, window=assistant.window()
        )

    windows = comparison._one_window_if_it_fits(windows, fits)
    known = {
        (row["page"], row["n"]): row["text"] for window in windows for row in window
    }
    out: dict = {
        "claims": [],
        "days": [],
        "calls": 0,
        "cut": 0,
        "unreadable": 0,
        "left": 0,
        "model": "",
        "windows": len(windows),
    }
    taken: set = set()
    for window in windows:
        if not fits(window):
            raise engine.Problem(engine.TOO_LONG, "the report is too long")
        answer = _complete(system, user_of(window), cap, usage)
        out["calls"] += 1
        out["model"] = answer.get("model", "") or out["model"]
        if answer.get("finish_reason") == "length":
            out["cut"] += 1
        if assistant.thought_it_away(answer):
            raise assistant.ThoughtItAway()
        try:
            parsed = _parsed(answer["text"])
            raw = _listed(parsed, "claims")
        except (ValueError, AttributeError, TypeError):
            # The size and the first characters, never the words.
            log.warning(
                "comparison: the claims answer was unreadable (%d chars, starts %r)",
                len(answer.get("text") or ""),
                (answer.get("text") or "")[:12],
            )
            out["unreadable"] += 1
            continue
        for item in raw:
            one = _a_claim(item, known, taken)
            if one is None:
                continue
            if len(out["claims"]) >= CLAIMS_MOST:
                out["left"] += 1
                continue
            out["claims"].append(one)
        said = parsed.get("days", []) if isinstance(parsed, dict) else []
        for day in said if isinstance(said, list) else []:
            day = _a_day(day)
            if day and day not in out["days"]:
                out["days"].append(day)
    out["claims"].sort(key=lambda one: (one["page"], one["n"]))
    return out


def _a_claim(item, known: dict, taken: set) -> dict | None:
    """One claim from the answer, or None: its paragraph must be one of the
    report's, and its words not said already of that paragraph."""
    from core import comparison

    if not isinstance(item, dict):
        return None
    try:
        page = int(item.get("page"))
        n = int(item.get("paragraph"))
    except (TypeError, ValueError):
        return None
    paragraph = known.get((page, n), "")
    words = " ".join(str(item.get("claim", "")).split())[: comparison.CLAIM_MOST]
    if not paragraph or not words:
        return None
    key = (page, n, words.lower()[:60])
    if key in taken:
        return None
    taken.add(key)
    # v1.253.0: the claim as a recording can hold it, the report's word that
    # was left out of it, whether it is what an officer said, and the words
    # to search for it by. Each is empty when the answer gave none.
    ask = " ".join(str(item.get("ask") or "").split())[: comparison.CLAIM_MOST]
    conclusion = " ".join(str(item.get("conclusion") or "").split())
    if not conclusion or ask.lower() == words.lower():
        ask = ""
    said = item.get("officer_said")
    return {
        "id": uuid.uuid4().hex[:12],
        "page": page,
        "n": n,
        "paragraph": paragraph,
        "claim": words,
        "ask": ask,
        "conclusion": conclusion[:CONCLUSION_MOST] if ask else "",
        "officer_said": said is True or str(said).strip().lower() in ("true", "yes"),
        "look": clean_words(item.get("look")),
        "dismissed": False,
        "note": "",
    }


def clean_words(given) -> list[str]:
    """Words to search by, as the first reading or a person gave them: each
    one word or a few, in lower case, said once, at most eight."""
    if isinstance(given, str):
        given = given.split(",")
    words: list[str] = []
    for one in given if isinstance(given, (list, tuple)) else []:
        word = " ".join(str(one or "").replace('"', " ").split()).lower()
        if 2 <= len(word) <= LOOK_WORD_MOST and word not in words:
            words.append(word)
    return words[:LOOK_WORDS]


def look_words(claim: dict) -> list[str]:
    """The words a claim is searched for by: those the first reading gave,
    or, when it gave none, the claim's own longer words."""
    from core import close

    given = clean_words(claim.get("look"))
    if given:
        return given
    own = sorted(
        (
            word
            for word in close.words_of(claim.get("ask") or claim.get("claim") or "")
            if len(word) >= 5 and word not in _COMMON
        ),
        key=lambda word: (-len(word), word),
    )
    return own[:4]


# The second reading: one recording, asked about the list -----------------------------


def ask_recording(
    child,
    claims: list[dict],
    against: dict,
    ground_text: str,
    template_text: str,
    cap: int,
    usage: dict,
    drop,
) -> dict:
    """One recording's answers to the claims: a row for each claim it shows,
    says otherwise on, or holds only in an officer's words, each with the
    record's lines at its moment; nothing for a claim it does not hold. The
    Agrees and Differs rows are then checked against the record's own lines
    as every comparison's are (v1.104.0), and a row the check finds the
    record lacks is no row at all: the recording was not there."""
    from core import comparison

    system = prompts.system_message(
        ground_text, template_text, prompts.COMPARISON_ASK_FORMAT
    )

    def user_of(some: list[dict]) -> str:
        return prompts.comparison_ask_input(against["head"], against["record"], some)

    def fits(some: list[dict]) -> bool:
        return prompts.fits(
            system, user_of(some), answer_cap=cap, window=assistant.window()
        )

    if fits(claims):
        batches = [claims]
    else:
        batches = [
            claims[start : start + CLAIMS_A_CALL]
            for start in range(0, len(claims), CLAIMS_A_CALL)
        ]
    out: dict = {"rows": [], "calls": 0, "cut": 0, "unreadable": 0, "model": ""}
    taken: set = set()
    for batch in batches:
        if not fits(batch):
            raise engine.Problem(engine.TOO_LONG, "the record is too long")
        answer = _complete(system, user_of(batch), cap, usage)
        out["calls"] += 1
        out["model"] = answer.get("model", "") or out["model"]
        if answer.get("finish_reason") == "length":
            out["cut"] += 1
        if assistant.thought_it_away(answer):
            raise assistant.ThoughtItAway()
        try:
            raw = _listed(_parsed(answer["text"]), "answers")
        except (ValueError, AttributeError, TypeError):
            log.warning(
                "comparison %s: a recording's answers were unreadable "
                "(%d chars, starts %r)",
                child.pk,
                len(answer.get("text") or ""),
                (answer.get("text") or "")[:12],
            )
            out["unreadable"] += 1
            continue
        for item in raw:
            one, why = _a_row(child, item, batch, taken)
            if one is not None:
                out["rows"].append(one)
            elif why:
                drop(why)
    rows, second_look = comparison._check(
        child, out["rows"], against, ground_text, cap, usage, drop
    )
    out["calls"] += second_look["calls"]
    # A row the check found the record to lack is a recording that was not
    # there; one moved for resting on an officer's words alone stays, since
    # it says where the say-so is.
    kept = [one for one in rows if one["mark"] != comparison.NOT_FOUND]
    second_look["moved"] = max(0, second_look["moved"] - (len(rows) - len(kept)))
    second_look["not_there"] = len(rows) - len(kept)
    record_rows = comparison._record_rows(against)
    for one in kept:
        one["lines"] = _lines_at(child, record_rows, one)
    kept.sort(key=lambda one: (one["page"], one["n"], one["at"] or 0))
    out["rows"] = kept
    out["second_look"] = second_look
    return out


def _a_row(child, item, batch: list[dict], taken: set) -> tuple[dict | None, str]:
    """One answer as a row, or None and why it was dropped (nothing for an
    answer that says the recording does not hold the claim)."""
    from core import comparison

    if not isinstance(item, dict):
        return None, comparison.NOT_A_FINDING
    try:
        number = int(item.get("n"))
    except (TypeError, ValueError):
        return None, comparison.NOT_A_FINDING
    if not 1 <= number <= len(batch):
        return None, comparison.NOT_A_FINDING
    claim = batch[number - 1]
    one, why = _make_row(
        child, claim, item, comparison._seconds_of(child, str(item.get("at", "")))
    )
    if one is None:
        return None, why
    # One row a claim from one recording: its first answer stands.
    if claim["id"] in taken:
        return None, comparison.TWIN
    taken.add(claim["id"])
    return one, ""


def _make_row(child, claim: dict, item: dict, at) -> tuple[dict | None, str]:
    """What one recording answered on one claim, as a row: Agrees where it
    shows the claim, Differs where it says otherwise, Officer says so where
    it holds the claim only in an officer's words. None, and why when the
    answer was a row and was dropped."""
    from core import comparison

    said = str(item.get("answer", "")).strip().lower().replace(" ", "_")
    if said not in (SHOWS, OTHERWISE):
        return None, ""
    basis = str(item.get("basis", "")).strip().lower()
    kind = str(item.get("kind", "")).strip().lower()
    why = " ".join(str(item.get("why", "")).split())[: comparison.WHY_MOST]
    apart = " ".join(str(item.get("apart") or "").split())[:APART_MOST]
    # Otherwise on a small thing alone is the same thing on the recording
    # (v1.253.0): it shows the claim, apart on that thing. Until then the
    # answer was dropped, and a claim no other recording held fell to Not
    # on camera though this one showed it.
    if said == OTHERWISE and kind in comparison.TRIVIAL_KINDS:
        said = SHOWS
        apart = apart or kind
    if said == OTHERWISE:
        apart = ""
    if said == SHOWS and basis == "none":
        return None, ""
    own = False
    if said == SHOWS and basis == comparison.OFFICER:
        if at is None:
            return None, ""
        if claim.get("officer_said"):
            # What an officer said is shown by the officer saying it.
            mark = comparison.AGREES
            own = True
        else:
            # The record agrees only on the picture or a civilian's words
            # (v1.90.1): an officer saying it is where the say-so is.
            mark = comparison.OFFICER_SAYS
            why = (OFFICER_ALONE + why)[: comparison.WHY_MOST]
    elif said == SHOWS:
        mark = comparison.AGREES
    else:
        mark = comparison.DIFFERS
    if at is None:
        return None, comparison.NO_TIME
    return {
        "id": uuid.uuid4().hex[:12],
        "claim_id": claim["id"],
        "mark": mark,
        "page": claim["page"],
        "n": claim["n"],
        "paragraph": claim["paragraph"],
        "claim": claim["claim"],
        "ask": claim.get("ask", ""),
        "at": at,
        "basis": basis,
        "kind": kind,
        "apart": apart if mark == comparison.AGREES else "",
        "officer_own": own,
        "why": why,
        "aside": "",
        "dismissed": False,
        "note": "",
        "note_id": "",
    }, ""


def _lines_at(child, record_rows: list, row: dict) -> list[dict]:
    """The record's lines at a row's moment and at the times its why names:
    [{"at", "text"}], in the record's order."""
    from core import comparison

    times = [float(row["at"])]
    for stamp in comparison.STAMP.finditer(row.get("why") or ""):
        at = comparison._seconds_of(child, stamp.group(0))
        if at is not None and all(abs(at - other) > LINES_NEAR for other in times):
            times.append(at)
    picked: list[tuple[float, str]] = []
    for at in times[: comparison.CHECK_TIMES]:
        # A line that carries a time of its own: a heading takes the time
        # of the line before it and is no line of the record.
        near = [
            one
            for one in record_rows
            if abs(one[0] - at) <= LINES_NEAR and comparison.STAMP.search(one[1])
        ]
        near.sort(key=lambda one, at=at: abs(one[0] - at))
        picked.extend(near[: LINES_KEPT // len(times[: comparison.CHECK_TIMES]) or 1])
    seen: set = set()
    lines = []
    for at, text in sorted(picked, key=lambda one: one[0]):
        if text not in seen:
            seen.add(text)
            lines.append({"at": at, "text": text})
    return lines[:LINES_KEPT]


# Searched again: a claim nothing was found for (v1.253.0) -----------------------------


def find_hits(recordings: list, words, most: int = LOOK_SHOWN) -> dict:
    """What the case's Search finds of any of the words in the recordings
    given: the lines said and what the cameras were seen to show, by the
    whole word, a close form of it or a near spelling, as Search finds them
    and never by meaning. {"hits", "more"}: the hits that hold a word itself
    first and the near matches after them, each in the recordings' order,
    then by time, so a near spelling never pushes the word itself off the
    list; a line found by several of the words is one hit that names them."""
    from core import case_search, close, comparison
    from core.jobs import Segment, Transcript

    words = clean_words(words)
    if not recordings or not words:
        return {"hits": [], "more": False}
    order = {one.pk: number for number, one in enumerate(recordings)}
    lines = Segment.objects.filter(
        transcript__recording__in=recordings, same_as_other_side=False
    )
    seen = case_search._seen(Transcript.objects.filter(recording__in=recordings))
    found: dict[tuple, dict] = {}
    more = False

    def take(recording, kind, at, who, text, word, terms, also, near) -> None:
        key = (recording.pk, kind, round(float(at), 1))
        hit = found.get(key)
        if hit is None:
            hit = found[key] = {
                "recording_id": str(recording.pk),
                "recording": comparison._recording_words(recording),
                "at": round(float(at), 2),
                "kind": kind,
                "who": who,
                "text": text,
                "html": str(case_search.mark(text, terms, also)),
                "words": [],
                "close": True,
                "order": order.get(recording.pk, 0),
            }
        if word not in hit["words"]:
            hit["words"].append(word)
        hit["close"] = hit["close"] and bool(near)

    for word in words:
        terms = case_search.terms(f'"{word}"' if " " in word else word)
        if len("".join(terms)) < case_search.SHORTEST:
            continue
        also = close.forms(
            terms, sources=[(lines, "text"), (lines, "english"), (seen, "text")]
        )
        said, over = case_search._with_close(
            lines.select_related("transcript__recording").order_by(
                "transcript__recording__created", "start"
            ),
            ["text", "english"],
            terms,
            also,
            most=most,
        )
        more = more or over
        for one, near in said:
            take(
                one.transcript.recording,
                SAID,
                one.start,
                one.speaker,
                case_search._line_text(one, terms),
                word,
                terms,
                also,
                near,
            )
        shown, over = case_search._with_close(
            seen.order_by("transcript__recording__created", "at"),
            ["text"],
            terms,
            also,
            most=most,
        )
        more = more or over
        for one, near in shown:
            take(
                one.transcript.recording,
                SEEN,
                one.at,
                "Camera",
                case_search.sentence_with(one.text, terms, also),
                word,
                terms,
                also,
                near,
            )
    hits = sorted(
        found.values(), key=lambda hit: (hit["close"], hit["order"], hit["at"])
    )
    return {"hits": hits[:most], "more": more or len(hits) > most}


def _passages(hits: list[dict], children: dict, lines_of) -> list[dict]:
    """The hits worth reading, each with its recording's lines around it:
    those found by the most words first, an exact word before a close form,
    one a moment of a recording, at most PASSAGES_MOST."""
    ranked = sorted(
        hits,
        key=lambda hit: (-len(hit["words"]), hit["close"], hit["order"], hit["at"]),
    )
    picked: list[dict] = []
    for hit in ranked:
        child = children.get(hit["recording_id"])
        if child is None:
            continue
        if any(
            one["recording_id"] == hit["recording_id"]
            and abs(one["at"] - hit["at"]) <= LINES_NEAR
            for one in picked
        ):
            continue
        lines = lines_of(child, hit["at"])
        if not lines:
            continue
        picked.append({**hit, "child": child, "lines": lines})
        if len(picked) >= PASSAGES_MOST:
            break
    picked.sort(key=lambda one: (one["order"], one["at"]))
    return picked


def search_again(
    claims: list[dict],
    rows: list[dict],
    recordings: list,
    children: dict,
    against_of,
    ground_text: str,
    cap: int,
    usage: dict,
    drop,
) -> tuple[dict, dict]:
    """Each claim no recording gave a row for, searched for in the recordings
    read by its words and by other words for the same thing, and what the
    search found read once: a passage a hit, the recording's own lines
    around it. A passage that shows the claim or says otherwise becomes a
    row of its recording, marked as found by the search, and is then checked
    against the record's lines as every row is. `children` are the
    recordings' own comparisons by recording id, and `against_of` gives the
    record of one. Returns {child: [rows]} and what was done; each claim
    searched gains "looked": the words, the hits, the passages read and the
    rows found. A reading that fails changes nothing."""
    from core import comparison

    summary = {"claims": 0, "hits": 0, "read": 0, "found": 0, "calls": 0, "unread": 0}
    have = {one.get("claim_id") for one in rows}
    by_id = {claim["id"]: claim for claim in claims}
    system = prompts.system_message(
        ground_text, prompts.COMPARISON_PASSAGES, prompts.COMPARISON_PASSAGES_FORMAT
    )
    record_rows: dict = {}

    def lines_of(child, at) -> list[dict]:
        if child.pk not in record_rows:
            record_rows[child.pk] = comparison._record_rows(against_of(child))
        return _lines_at(child, record_rows[child.pk], {"at": at, "why": ""})

    def user_of(claim: dict, passages: list[dict]) -> str:
        return prompts.comparison_passages_input(
            claim,
            [
                {
                    "recording": one["recording"],
                    "word": ", ".join(one["words"]),
                    "lines": [line["text"] for line in one["lines"]],
                }
                for one in passages
            ],
        )

    new: dict = {}
    for claim in claims:
        if claim["id"] in have:
            continue
        words = look_words(claim)
        claim["looked"] = {"words": words, "hits": 0, "read": 0, "found": 0}
        summary["claims"] += 1
        hits = find_hits(recordings, words)["hits"]
        claim["looked"]["hits"] = len(hits)
        summary["hits"] += len(hits)
        passages = _passages(hits, children, lines_of)
        while passages and not prompts.fits(
            system, user_of(claim, passages), answer_cap=cap, window=assistant.window()
        ):
            passages = passages[: len(passages) // 2]
        if not passages:
            continue
        try:
            answer = _complete(system, user_of(claim, passages), cap, usage)
        except engine.Problem as problem:
            log.warning(
                "comparison: a claim could not be searched again (%s)", problem.reason
            )
            summary["unread"] += 1
            continue
        summary["calls"] += 1
        try:
            raw = _listed(_parsed(answer.get("text") or ""), "passages")
        except (ValueError, AttributeError, TypeError):
            log.warning(
                "comparison: a search's reading was unreadable (%d chars, finish %s)",
                len(answer.get("text") or ""),
                answer.get("finish_reason"),
            )
            summary["unread"] += 1
            continue
        claim["looked"]["read"] = len(passages)
        summary["read"] += len(passages)
        taken: set = set()
        for item in raw:
            if not isinstance(item, dict):
                continue
            try:
                number = int(item.get("n"))
            except (TypeError, ValueError):
                continue
            if not 1 <= number <= len(passages):
                continue
            passage = passages[number - 1]
            child = passage["child"]
            if child.pk in taken:
                continue
            # The moment is the line the answer names when that line is in
            # the passage, otherwise the hit itself.
            at = comparison._seconds_of(child, str(item.get("at", "")))
            if at is None or abs(at - passage["at"]) > LINES_NEAR:
                at = passage["at"]
            one, why = _make_row(child, claim, item, at)
            if one is None:
                if why:
                    drop(why)
                continue
            taken.add(child.pk)
            one["looked"] = True
            new.setdefault(child.pk, (child, []))[1].append(one)
    found: dict = {}
    for child, mine in new.values():
        checked, look = comparison._check(
            child, mine, against_of(child), ground_text, cap, usage, drop
        )
        summary["calls"] += look["calls"]
        kept = [one for one in checked if one["mark"] != comparison.NOT_FOUND]
        for one in kept:
            one["lines"] = _lines_at(child, record_rows[child.pk], one)
            by_id[one["claim_id"]]["looked"]["found"] += 1
            summary["found"] += 1
        if kept:
            found[child] = kept
    return found, summary


# The last reading: a claim spoken against, every recording's lines together ----------


def read_together(
    claims: list[dict], rows: list[dict], ground_text: str, cap: int, usage: dict
) -> tuple[dict[str, str], dict]:
    """Each claim a recording says otherwise on, read again with every
    recording's row on it beside the others: {row id: why it is set aside}
    for the Differs rows both readings found to hold another moment or
    another person, or to lack the thing; and what was done. A reading that
    fails changes nothing."""
    from core import comparison

    summary = {
        "claims": 0,
        "rows": 0,
        "aside": 0,
        "apart": 0,
        "unread": 0,
        "calls": 0,
    }
    aside: dict[str, str] = {}
    system = prompts.system_message(
        ground_text, prompts.COMPARISON_TOGETHER, prompts.COMPARISON_TOGETHER_FORMAT
    )
    for claim in claims:
        mine = [one for one in rows if one["claim_id"] == claim["id"]]
        # A reading a person made and that was carried across Compare again
        # (v1.254.0) is the person's own judgement: it is read beside the
        # others and never set aside by this reading.
        against = [
            one
            for one in mine
            if one["mark"] == comparison.DIFFERS and not one.get("by_hand")
        ]
        if not against:
            continue
        summary["claims"] += 1
        summary["rows"] += len(against)
        # Every row that says otherwise is read; the rows that show the
        # claim go beside them while there is room, the earliest first.
        beside = [one for one in mine if one not in against]
        given = (against + beside)[: max(TOGETHER_MOST, len(against))]
        user = prompts.comparison_together_input(
            claim,
            [
                {
                    "recording": one.get("recording", ""),
                    "found": (
                        "says otherwise"
                        if one["mark"] == comparison.DIFFERS
                        else (
                            "shows the claim"
                            if one["mark"] == comparison.AGREES
                            else "an officer says so"
                        )
                    ),
                    "moment": one.get("clock_words", ""),
                    "why": one.get("why", ""),
                    "lines": [
                        line.get("raw") or line["text"] for line in one.get("lines", [])
                    ],
                }
                for one in given
            ],
        )
        said: dict[str, list[str]] = {}
        if prompts.fits(system, user, answer_cap=cap, window=assistant.window()):
            for _ in range(TOGETHER_READINGS):
                try:
                    answer = _complete(system, user, cap, usage)
                except engine.Problem as problem:
                    log.warning(
                        "comparison: a claim could not be read together (%s)",
                        problem.reason,
                    )
                    continue
                summary["calls"] += 1
                try:
                    readings = _together_parsed(answer.get("text") or "")
                except (ValueError, AttributeError, TypeError):
                    log.warning(
                        "comparison: a reading together was unreadable "
                        "(%d chars, finish %s)",
                        len(answer.get("text") or ""),
                        answer.get("finish_reason"),
                    )
                    continue
                for number, one in enumerate(given, start=1):
                    if number in readings and one["mark"] == comparison.DIFFERS:
                        said.setdefault(one["id"], []).append(
                            _together_verdict(readings[number])
                        )
        for one in against:
            verdicts = said.get(one["id"], [])
            if len(verdicts) < TOGETHER_READINGS:
                summary["unread"] += 1
            elif len(set(verdicts)) > 1:
                summary["apart"] += 1
            elif verdicts[0]:
                aside[one["id"]] = verdicts[0]
                summary["aside"] += 1
    return aside, summary


def _together_parsed(text: str) -> dict[int, dict]:
    raw = _listed(_parsed(text), "readings")
    readings: dict[int, dict] = {}
    for one in raw:
        if not isinstance(one, dict):
            continue
        try:
            number = int(one.get("n"))
        except (TypeError, ValueError):
            continue
        readings[number] = {
            key: str(one.get(key, "")).strip().lower().replace(" ", "_")
            for key in ("same", "record")
        }
    return readings


def _together_verdict(reading: dict) -> str:
    """Why one reading sets a Differs row aside, or nothing when it stands."""
    if reading.get("same") == "another_moment":
        return ASIDE_MOMENT
    if reading.get("same") == "another_person":
        return ASIDE_PERSON
    if reading.get("record") == "lacks":
        return ASIDE_LACKS
    return ""


# The join: one row per claim ---------------------------------------------------------


def standing(row: dict) -> bool:
    """A row that counts: not set aside by the last reading or by a person."""
    return not row.get("aside") and not row.get("dismissed")


def aside_of(row: dict) -> str:
    """Why a row is set aside, or nothing."""
    if row.get("dismissed"):
        return ASIDE_BY_HAND
    return row.get("aside") or ""


def state_of(row: dict) -> str:
    from core import comparison

    if not standing(row):
        return STATE_ASIDE
    if row["mark"] == comparison.DIFFERS:
        return STATE_OTHERWISE
    if row["mark"] == comparison.AGREES:
        return STATE_SHOWS
    return STATE_OFFICER


# The squares' order of precedence where a recording has more than one row
# on a claim (it cannot, from one reading; a put-back row and a new run can).
_RANK = {
    STATE_OTHERWISE: 0,
    STATE_SHOWS: 1,
    STATE_ASIDE: 2,
    STATE_OFFICER: 3,
    STATE_NOT_THERE: 4,
}


def _count(number: int, one: str, many: str) -> str:
    return f"{number} {one if number == 1 else many}"


def apart_of(row: dict) -> dict | None:
    """What a row that shows a claim is apart from it on, as the page says
    it: another word for the same thing, or a small thing by eye. A label,
    and the two wordings where the reading gave them. None for a row that
    is apart on nothing."""
    from core import comparison

    apart = row.get("apart") or ""
    if not apart:
        return None
    if apart in comparison.APART_WORDS:
        return {
            "label": f"Apart only on {comparison.APART_WORDS[apart]}",
            "words": "",
        }
    kind = row.get("kind") or ""
    if kind in ("colour", "size", "make", "count"):
        return {
            "label": f"Apart only on {comparison.APART_WORDS[kind]}",
            "words": apart,
        }
    return {"label": "In other words", "words": apart}


def apart_said(row: dict) -> str:
    """The same as one phrase: "In other words: bag for satchel"."""
    apart = apart_of(row)
    if not apart:
        return ""
    return apart["label"] + (f": {apart['words']}" if apart["words"] else "")


def join(
    claims: list[dict], rows: list[dict], recordings: list[dict], old: bool = False
) -> list[dict]:
    """The claims with what the recordings made of each: the mark (Differs
    where a standing row says otherwise, else Agrees where one shows it,
    else Officer says so where an officer tells it, else Not found), the
    counts, a state for each recording read in the case's order, the words
    under the claim, what the rows that show it are apart from it on, and
    the row most worth playing. `recordings` are the recordings read:
    [{"id", "name"}]. A claim's own dismissal, note and what it was
    searched for by are kept. `old` joins a comparison made before v1.253.0
    as it was joined then, the last two marks being one, Not on camera."""
    from core import comparison

    out = []
    for claim in claims:
        mine = [one for one in rows if one.get("claim_id") == claim["id"]]
        by_state: dict[str, list[dict]] = {}
        for one in mine:
            by_state.setdefault(state_of(one), []).append(one)
        otherwise = by_state.get(STATE_OTHERWISE, [])
        shows = by_state.get(STATE_SHOWS, [])
        officer = by_state.get(STATE_OFFICER, [])
        aside = by_state.get(STATE_ASIDE, [])
        if otherwise:
            mark = comparison.DIFFERS
        elif shows:
            mark = comparison.AGREES
        elif old:
            mark = comparison.NOT_ON_CAMERA
        elif officer:
            mark = comparison.OFFICER_SAYS
        else:
            mark = comparison.NOT_FOUND
        strip = []
        for recording in recordings:
            states = [
                state_of(one)
                for one in mine
                if one.get("recording_id") == recording["id"]
            ]
            strip.append(min(states, key=_RANK.get) if states else STATE_NOT_THERE)
        not_there = sum(
            1
            for state in strip
            if state == STATE_NOT_THERE or (old and state == STATE_OFFICER)
        )
        if mark == comparison.DIFFERS:
            lead = _count(
                len(otherwise), "recording says otherwise", "recordings say otherwise"
            )
            rest = [
                _count(len(shows), "shows it", "show it") if shows else "none shows it"
            ]
        elif mark == comparison.AGREES:
            lead = _count(len(shows), "recording shows it", "recordings show it")
            rest = (
                ["the officer's own words"]
                if all(one.get("officer_own") for one in shows)
                else []
            )
        elif mark == comparison.OFFICER_SAYS:
            lead = "An officer says so on " + _count(
                len(officer), "recording", "recordings"
            )
            rest = ["no recording shows it"]
        elif mark == comparison.NOT_FOUND:
            lead = "Nothing found on the " + _count(
                len(recordings), "recording read", "recordings read"
            )
            rest = []
        else:
            lead = "No recording shows it"
            rest = [f"an officer says so on {len(officer)}"] if officer else []
        if officer and not old and mark in (comparison.DIFFERS, comparison.AGREES):
            rest.append(f"an officer says so on {len(officer)}")
        if aside:
            rest.append(f"{len(aside)} set aside")
        if not_there and mark in (comparison.DIFFERS, comparison.AGREES):
            rest.append(_count(not_there, "was not there", "were not there"))
        apart: list[dict] = []
        for one in shows:
            said = apart_of(one)
            if said and said not in apart:
                apart.append(said)
        best = _best(otherwise or shows or officer)
        # A person's decision (v1.254.0) is the claim's mark, in the counts,
        # on the shelf and in Word; the app's own mark is kept beside it.
        decided = decision_of(claim)
        out.append(
            {
                **claim,
                "mark": decided["as"] if decided else mark,
                "app_mark": mark,
                "shows": len(shows),
                "otherwise": len(otherwise),
                "officer": len(officer),
                "aside": len(aside),
                "not_there": not_there,
                "strip": strip,
                "lead": lead,
                "rest": rest,
                "apart": apart,
                "best": best["id"] if best else "",
            }
        )
    return out


def _best(rows: list[dict]) -> dict | None:
    """The row most worth playing: one that rests on the picture or a
    civilian's words before one on an officer's, then the earliest."""
    if not rows:
        return None
    return min(
        rows,
        key=lambda one: (
            one.get("basis") not in ("picture", "person"),
            one.get("order", 0),
        ),
    )


# A person's decision, and why the app's mark (Phase 13 chapter 9, v1.254.0) ----------

# How many recordings a why sentence names before it says "and 3 more".
NAMES_MOST = 3
# A decision's own words, and how alike two wordings of a claim on one
# paragraph must be to be taken as the same claim after Compare again: the
# share of their longer words that both hold (Dice), 0 to 1.
DECISION_WHY_MOST = 300
SAME_CLAIM = 0.5
# The same on another paragraph, where there is no paragraph to vouch for
# it: the paragraph a claim is read off moves between readings (the trial
# of v1.254.0 saw one report's claims on eight paragraphs, then four).
SAME_CLAIM_ELSEWHERE = 0.7
# Nearly the same words: a decision is carried onto such a wording without
# asking (the trial of v1.254.0 saw about half a long report's claims come
# back in other words, most of them nearly the same). Only where none of
# the small things that turn a sentence round has changed: a "not", a
# number, a name.
NEARLY_SAME = 0.8
_NOT = frozenset(
    {
        "not",
        "no",
        "never",
        "none",
        "nobody",
        "nothing",
        "neither",
        "nor",
        "without",
        "cannot",
    }
)
_NUMBER_WORDS = frozenset(
    [
        "one",
        "two",
        "three",
        "four",
        "five",
        "six",
        "seven",
        "eight",
        "nine",
        "ten",
        "eleven",
        "twelve",
        "once",
        "twice",
        "thrice",
        "both",
        "half",
        "first",
        "second",
        "third",
    ]
)
# Capitalised words that are not a name: how a sentence opens, and titles.
_NOT_A_NAME = frozenset(
    [
        "the",
        "a",
        "an",
        "he",
        "she",
        "they",
        "it",
        "his",
        "her",
        "their",
        "this",
        "that",
        "these",
        "those",
        "when",
        "after",
        "before",
        "while",
        "as",
        "at",
        "in",
        "on",
        "during",
        "then",
        "there",
        "one",
        "two",
        "both",
        "officer",
        "officers",
        "mr",
        "mrs",
        "ms",
        "miss",
        "dr",
        "sgt",
        "sergeant",
        "deputy",
        "detective",
        "det",
        "lt",
        "lieutenant",
        "cpl",
        "corporal",
        "trooper",
        "agent",
    ]
)
_CAPITAL = re.compile(r"\b[A-Z][A-Za-z0-9']*")
_WORD = re.compile(r"[a-z0-9']+")


def app_mark(claim: dict) -> str:
    """The mark the app gave a claim, whatever a person has decided since. A
    claim joined before v1.254.0 has only the one mark, which is the app's."""
    return claim.get("app_mark") or claim.get("mark") or ""


def decision_of(claim: dict) -> dict | None:
    """A person's decision on a claim, when it holds a mark the app knows."""
    from core import comparison

    decided = claim.get("decided")
    if isinstance(decided, dict) and decided.get("as") in comparison.MARK_WORDS:
        return decided
    return None


def _names(rows: list[dict]) -> tuple[str, int]:
    """The recordings of some rows as a sentence names them, and how many."""
    names: list[str] = []
    for one in rows:
        name = str(one.get("recording") or "").strip()
        if name and name not in names:
            names.append(name)
    if not names:
        return "a recording", 1
    if len(names) == 1:
        return names[0], 1
    if len(names) <= NAMES_MOST:
        return ", ".join(names[:-1]) + " and " + names[-1], len(names)
    return (
        ", ".join(names[:NAMES_MOST]) + f" and {len(names) - NAMES_MOST} more",
        len(names),
    )


def why_of(claim: dict, rows: list[dict], read: int) -> dict:
    """Why a claim has the app's mark, in one sentence a person can check
    against the squares, and what would change it. `rows` are the claim's
    readings as the comparison holds them merged, `read` how many recordings
    were read. No reading by the assistant: the sentence is built from what
    the join already counted."""
    from core import comparison

    mark = app_mark(claim)
    by_state: dict[str, list[dict]] = {}
    for one in rows:
        by_state.setdefault(state_of(one), []).append(one)
    otherwise = by_state.get(STATE_OTHERWISE, [])
    shows = by_state.get(STATE_SHOWS, [])
    officer = by_state.get(STATE_OFFICER, [])
    aside = by_state.get(STATE_ASIDE, [])
    if mark == comparison.DIFFERS:
        names, count = _names(otherwise)
        why = f"Differs, because {names} {'says' if count == 1 else 'say'} otherwise"
        if shows:
            shown, many = _names(shows)
            why += f", though {shown} {'shows' if many == 1 else 'show'} it"
        why += "."
        turn = (
            "It would stop being Differs if "
            + ("that reading were" if len(otherwise) == 1 else "those readings were")
            + " set aside as another moment or another person."
        )
    elif mark == comparison.AGREES:
        names, count = _names(shows)
        best = _best(shows) or {}
        if shows and all(one.get("officer_own") for one in shows):
            how = (
                ", in the officer's own voice, which is the thing itself where "
                "the claim is what an officer said"
            )
        elif best.get("basis") == "picture":
            how = ", in the picture"
        elif best.get("basis") == "person":
            how = ", in what a person says"
        else:
            how = ""
        why = (
            f"Agrees, because {names} {'shows' if count == 1 else 'show'} it{how}, "
            "and no recording says otherwise."
        )
        if claim.get("conclusion"):
            why += (
                f" The report's word “{claim['conclusion']}” was left out "
                "of what the recordings were asked: no recording can show it, and "
                "whether it is so is yours to judge."
            )
        for said in claim.get("apart") or []:
            why += f" {said['label']}" + (
                f": {said['words']}." if said.get("words") else "."
            )
        turn = (
            "It would become Differs if a recording said otherwise about the "
            "same moment and the same person."
        )
    elif mark == comparison.OFFICER_SAYS:
        names, _ = _names(officer)
        why = (
            "Officer says so, because the only thing found is an officer telling "
            f"it, on {names}. An officer telling a thing does not show the thing."
        )
        turn = (
            "It would become Agrees if the picture, or the words of the person it "
            "is about, showed it. Search for it looks for that."
        )
    elif mark == comparison.NOT_FOUND:
        words = (claim.get("looked") or {}).get("words") or []
        why = (
            "Not found, because nothing said or seen was found for it on the "
            + _count(read, "recording read", "recordings read")
            + (f", searched for by: {', '.join(words)}" if words else "")
            + ". That is what the app found; it does not say the thing did not "
            "happen."
        )
        turn = (
            "It would change if a line or a picture turned up: Search for it, or "
            "press an empty square to search one recording."
        )
    else:
        why = (
            "Not on camera, the mark from before v1.253.0: no recording that was "
            "read shows it"
            + (
                ", and an officer says so on "
                + _count(len(officer), "recording", "recordings")
                if officer
                else ""
            )
            + "."
        )
        turn = (
            "Compare again gives it one of the two marks that took its place: "
            "Officer says so, or Not found."
        )
    if aside:
        why += (
            " "
            + _count(
                len(aside),
                "reading that was set aside is",
                "readings that were set aside are",
            )
            + " not counted."
        )
    return {"why": why, "turn": turn}


def _plain(text) -> str:
    return " ".join(_WORD.findall(str(text or "").lower()))


def _longer_words(text) -> set[str]:
    return {
        word
        for word in _WORD.findall(str(text or "").lower())
        if len(word) >= 3 and word not in _COMMON
    }


def alike(old, new) -> float:
    """How alike two wordings of a claim are: the share of their longer
    words that both hold, 0 to 1."""
    first, second = _longer_words(old), _longer_words(new)
    if not first or not second:
        return 0.0
    return 2 * len(first & second) / (len(first) + len(second))


def same_words(old, new) -> bool:
    """Two wordings of a claim that differ in nothing but capitals and
    punctuation."""
    return _plain(old) == _plain(new)


def _telling(text) -> tuple[frozenset, frozenset, frozenset]:
    """The small things in a claim's wording that turn it round though most
    of its words stay: its negations, its numbers and its names."""
    text = str(text or "").replace("\u2019", "'")
    words = _WORD.findall(text.lower())
    names = {one.lower().removesuffix("'s") for one in _CAPITAL.findall(text)}
    return (
        frozenset(one for one in words if one in _NOT or one.endswith("n't")),
        frozenset(
            one
            for one in words
            if one in _NUMBER_WORDS or any(sign.isdigit() for sign in one)
        ),
        frozenset(names - _NOT_A_NAME),
    )


def nearly(old, new) -> bool:
    """Whether a claim came back in nearly the same words: most of the
    longer words in both (`NEARLY_SAME`), and the same negations, numbers
    and names. A decision made on the one is kept on the other without
    asking; anything less is asked about."""
    return alike(old, new) >= NEARLY_SAME and _telling(old) == _telling(new)


def carry(old: list[dict], new: list[dict]) -> dict[str, tuple[str, bool]]:
    """Which claim of a new reading each claim of the one before is, so what
    a person decided is carried across Compare again and never guessed:
    {old id: (new id, whether the words changed)}. In order: the same
    paragraph and the same words; the same words on another paragraph; the
    same paragraph and words alike enough (`SAME_CLAIM`), the most alike
    first; words more alike still (`SAME_CLAIM_ELSEWHERE`) on another
    paragraph. A new claim is given to one old claim at most, and an old
    claim that finds none is left out, for the page to list."""
    out: dict[str, tuple[str, bool]] = {}
    taken: set[str] = set()

    def give(one: dict, to: dict, changed: bool) -> None:
        out[one["id"]] = (to["id"], changed)
        taken.add(to["id"])

    def spot(claim: dict) -> tuple:
        return (claim.get("page"), claim.get("n"))

    for same_spot in (True, False):
        for one in old:
            if one["id"] in out:
                continue
            for to in new:
                if (
                    to["id"] not in taken
                    and (spot(to) == spot(one)) is same_spot
                    and _plain(to.get("claim")) == _plain(one.get("claim"))
                    and _plain(one.get("claim"))
                ):
                    give(one, to, False)
                    break
    for same_spot, least in ((True, SAME_CLAIM), (False, SAME_CLAIM_ELSEWHERE)):
        pairs = sorted(
            (
                (alike(one.get("claim"), to.get("claim")), at, one, to)
                for at, one in enumerate(old)
                if one["id"] not in out
                for to in new
                if to["id"] not in taken and (spot(to) == spot(one)) is same_spot
            ),
            key=lambda pair: (-pair[0], pair[1]),
        )
        for score, _, one, to in pairs:
            if score < least:
                break
            if one["id"] not in out and to["id"] not in taken:
                give(one, to, True)
    return out

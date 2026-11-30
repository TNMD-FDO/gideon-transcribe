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

Nothing here keeps a row: `core.comparison` owns the Comparison rows and
calls these with what it has. The functions take a Comparison only to read
its recording's clock, so one that was never saved serves a trial.
"""

from __future__ import annotations

import datetime as dt
import json
import logging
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
    return {
        "id": uuid.uuid4().hex[:12],
        "page": page,
        "n": n,
        "paragraph": paragraph,
        "claim": words,
        "dismissed": False,
        "note": "",
    }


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
    # A row the check moved to not on camera for want of anything on the
    # record is a recording that was not there; one moved for resting on an
    # officer's words alone stays, since it says where the say-so is.
    kept = [
        one
        for one in rows
        if one["mark"] != comparison.NOT_ON_CAMERA
        or one["why"].startswith(OFFICER_ALONE)
    ]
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
    said = str(item.get("answer", "")).strip().lower().replace(" ", "_")
    if said not in (SHOWS, OTHERWISE):
        return None, ""
    basis = str(item.get("basis", "")).strip().lower()
    kind = str(item.get("kind", "")).strip().lower()
    why = " ".join(str(item.get("why", "")).split())[: comparison.WHY_MOST]
    at = comparison._seconds_of(child, str(item.get("at", "")))
    if said == SHOWS and basis == "none":
        return None, ""
    if said == SHOWS and basis == comparison.OFFICER:
        # The record agrees only on the picture or a civilian's words
        # (v1.90.1): an officer saying it is where the say-so is, no more.
        if at is None:
            return None, ""
        mark = comparison.NOT_ON_CAMERA
        why = (OFFICER_ALONE + why)[: comparison.WHY_MOST]
    elif said == SHOWS:
        mark = comparison.AGREES
    else:
        if kind in comparison.TRIVIAL_KINDS:
            return None, f"on {kind} alone"
        mark = comparison.DIFFERS
    if at is None:
        return None, comparison.NO_TIME
    # One row a claim from one recording: its first answer stands.
    if claim["id"] in taken:
        return None, comparison.TWIN
    taken.add(claim["id"])
    return {
        "id": uuid.uuid4().hex[:12],
        "claim_id": claim["id"],
        "mark": mark,
        "page": claim["page"],
        "n": claim["n"],
        "paragraph": claim["paragraph"],
        "claim": claim["claim"],
        "at": at,
        "basis": basis,
        "kind": kind,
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
        against = [one for one in mine if one["mark"] == comparison.DIFFERS]
        if not against:
            continue
        summary["claims"] += 1
        summary["rows"] += len(against)
        # Every row that says otherwise is read; the rows that show the
        # claim go beside them while there is room, the earliest first.
        beside = [one for one in mine if one["mark"] != comparison.DIFFERS]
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


def join(claims: list[dict], rows: list[dict], recordings: list[dict]) -> list[dict]:
    """The claims with what the recordings made of each: the mark (Differs
    where a standing row says otherwise, else Agrees where one shows it,
    else Not on camera), the counts, a state for each recording read in the
    case's order, the words under the claim, and the row most worth
    playing. `recordings` are the recordings read: [{"id", "name"}]. A
    claim's own dismissal and note are kept."""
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
        else:
            mark = comparison.NOT_ON_CAMERA
        strip = []
        for recording in recordings:
            states = [
                state_of(one)
                for one in mine
                if one.get("recording_id") == recording["id"]
            ]
            strip.append(min(states, key=_RANK.get) if states else STATE_NOT_THERE)
        not_there = sum(
            1 for state in strip if state in (STATE_NOT_THERE, STATE_OFFICER)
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
            rest = []
        else:
            lead = "No recording shows it"
            rest = [f"an officer says so on {len(officer)}"] if officer else []
        if aside:
            rest.append(f"{len(aside)} set aside")
        if not_there and mark != comparison.NOT_ON_CAMERA:
            rest.append(_count(not_there, "was not there", "were not there"))
        best = _best(otherwise or shows or officer)
        out.append(
            {
                **claim,
                "mark": mark,
                "shows": len(shows),
                "otherwise": len(otherwise),
                "officer": len(officer),
                "aside": len(aside),
                "not_there": not_there,
                "strip": strip,
                "lead": lead,
                "rest": rest,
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

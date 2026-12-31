"""The Status page's top line and the mark on each card (v1.277.0).

The drawing is docs/spec/mockups/phase-1-status-page-one-line-and-marks.html
(Phase 1 chapter 14, the Status page). Until this release an Admin read
eleven cards to learn whether all was well, and a Pieces card said in its
own words what six of the others said again. Now one line at the top says
"All is well" or names each thing that needs attention, and each optional
part's card carries its own mark.

`of` is given what the page is about to be told (the same lines the cards
are drawn from) and adds nothing of its own: a fault here is a line some
card already shows in red or amber. So the top line can never disagree with
the cards under it.

The rules:

- A part the office has not added is "not set up", never a fault. The
  Backup is the exception: off is red, as the specification has it.
- A part that is added and silent is "not answering".
- A part that is added and answers, with something red or amber in its
  card, "needs attention".
"""

from __future__ import annotations

from core import pieces

# The cards that carry a mark, by the Piece each stands for, in the order of
# the page; and the three cards a fault may point at that are no Piece.
PIECE_OF = {
    "service": "transcription",
    "fast": "fast-lane",
    "assistant": "engine",
    "directory": "directory",
    "email": "mail",
    "backup": "backup",
}
TITLES = {
    "service": "Transcription service",
    "fast": "Fast lane",
    "assistant": "AI assistant",
    "storage": "Storage and workspaces",
    "directory": "Directory",
    "email": "Email",
    "backup": "Backup",
    "models": "Model files",
    "services": "Services",
}

RED = "red"
AMBER = "amber"

NEEDS_ATTENTION = "needs attention"
ALL_IS_WELL = "All is well"
WORKING = "Every part that is set up is working."


# The writer of uploads where the page was not told one (see `of`).
UPLOADS_BEFORE = {"key": "qwen3-asr", "name": "Qwen3-ASR"}


def _mark(word: str, tone: str = "") -> dict:
    """A card's mark: the word, and the pill's tone ("ok", "warn", "danger"
    or none for a part that is simply not there)."""
    return {"word": word, "tone": tone}


def of(told: dict) -> dict:
    """The top line, the marks and the lines for the parts that are off."""
    piece = {one["name"]: one for one in told["pieces"]}
    marks: dict[str, dict] = {}
    off: dict[str, dict] = {}
    faults: list[dict] = []
    not_set_up: list[dict] = []

    def fault(card: str, says: str, tone: str = RED) -> None:
        faults.append({"card": card, "title": TITLES[card], "says": says, "tone": tone})

    def absent(card: str, *, command: bool = True, tone: str = "") -> None:
        """The card says what being without the part costs, and the command
        that adds it."""
        row = piece[PIECE_OF[card]]
        off[card] = {
            "says": row["cost"],
            "command": row["command"] if command else "",
            "tone": tone,
        }

    def unset(card: str) -> None:
        not_set_up.append({"card": card, "title": TITLES[card]})

    # The Transcription service: not there, silent, or one of its models silent.
    service = told["service"]
    whole_service_silent = False
    if piece["transcription"]["state"] == pieces.NOT_INSTALLED:
        marks["service"] = _mark(pieces.NOT_INSTALLED)
        absent("service")
        unset("service")
    elif not service.get("up"):
        whole_service_silent = True
        marks["service"] = _mark(pieces.NOT_ANSWERING, "danger")
        fault("service", "it does not answer, so uploads wait")
    else:
        silent = []
        # Whichever model the Panel's Recogniser for uploads row holds
        # (ADR 0035, v1.320.0): the other one's silence holds nothing up.
        # The page is told which (`upload_recogniser`), so nothing is read
        # here; a caller that does not say meant Qwen3-ASR, the writer of
        # every upload until then.
        uploads = told.get("upload_recogniser") or UPLOADS_BEFORE
        recognisers = service.get("recognisers")
        if recognisers is not None and not recognisers.get(uploads["key"]):
            silent.append(f"{uploads['name']} is not answering, so uploads wait")
        # The model that writes an upload sent with Translate to English
        # and no language chosen, where the page names one (v1.320.1): only
        # those uploads wait.
        also = told.get("translate_recogniser")
        if (
            also
            and recognisers is not None
            and also["key"] != uploads["key"]
            and not recognisers.get(also["key"])
        ):
            silent.append(
                f"{also['name']} is not answering, so uploads sent with "
                "Translate to English and no language chosen wait"
            )
        diarizers = service.get("diarizers")
        if diarizers is not None and not diarizers.get("nemotron"):
            silent.append(
                "Nemotron is not answering, so uploads that ask for speakers wait"
            )
        for says in silent:
            fault("service", says)
        marks["service"] = (
            _mark(NEEDS_ATTENTION, "danger") if silent else _mark(pieces.ON, "ok")
        )

    # The Fast lane.
    lane = told["fast_lane"]
    if piece["fast-lane"]["state"] == pieces.NOT_INSTALLED:
        # Its command would be refused; the card beside it gives the one
        # that comes first.
        marks["fast"] = _mark(pieces.NOT_INSTALLED)
        absent("fast", command=False)
        unset("fast")
    elif not lane.get("configured"):
        marks["fast"] = _mark(pieces.OFF)
        absent("fast")
        unset("fast")
    elif not lane.get("up"):
        marks["fast"] = _mark(pieces.NOT_ANSWERING, "danger")
        fault("fast", "it does not answer")
    else:
        marks["fast"] = _mark(pieces.ON, "ok")

    # The AI assistant. With no engine the card's own sentences say what
    # that costs and give the command (ADR 0031), so the line here adds only
    # what they do not: whether the card has room for the Local engine, or
    # that an address is named and its token is not.
    assistant = told["assistant"]
    if assistant.get("state") == "off":
        marks["assistant"] = _mark(pieces.OFF)
        off["assistant"] = {
            "says": (
                "An engine's address is named, but no token for it yet."
                if assistant.get("no_token")
                else piece["engine"]["cost"]
            ),
            "command": "",
            "tone": "",
        }
        unset("assistant")
    elif assistant.get("state") == "unreachable":
        marks["assistant"] = _mark(pieces.NOT_ANSWERING, "danger")
        fault("assistant", assistant.get("says") or "it does not answer")
    elif (told.get("engine") or {}).get("tone") == AMBER:
        # The office's own model left running with nothing using it.
        marks["assistant"] = _mark(NEEDS_ATTENTION, "warn")
        fault(
            "assistant",
            "the office's own model is still running, and nothing uses it",
            AMBER,
        )
    else:
        marks["assistant"] = _mark(pieces.ON, "ok")

    # Storage: no Piece and no mark, but its line may be red or amber.
    storage = told["storage"]
    if storage.get("colour") == RED:
        fault(
            "storage",
            f"{storage['free']} free, under the floor of {storage['floor']}",
        )
    elif storage.get("colour") == AMBER:
        fault(
            "storage",
            f"{storage['free']} free, close to the floor of {storage['floor']}",
            AMBER,
        )

    # The Directory.
    directory = told["directory"]
    if piece["directory"]["state"] == pieces.OFF or not directory.get("on"):
        marks["directory"] = _mark(pieces.OFF)
        absent("directory")
        unset("directory")
    elif not directory.get("reachable"):
        marks["directory"] = _mark(pieces.NOT_ANSWERING, "danger")
        fault("directory", "it cannot be reached")
    else:
        marks["directory"] = _mark(pieces.ON, "ok")

    # Email.
    if piece["mail"]["state"] == pieces.OFF:
        marks["email"] = _mark(pieces.OFF)
        absent("email")
        unset("email")
    elif told["email"].get("colour") == RED:
        marks["email"] = _mark(NEEDS_ATTENTION, "danger")
        fault("email", "the last message could not be sent")
    else:
        marks["email"] = _mark(pieces.ON, "ok")

    # The Backup: the one part whose absence is a fault.
    backup = told["backup"]
    if piece["backup"]["state"] == pieces.OFF:
        marks["backup"] = _mark(pieces.OFF, "danger")
        absent("backup", tone="danger")
        fault("backup", backup.get("short") or "off, so nothing is backed up")
    elif backup.get("colour") == RED:
        marks["backup"] = _mark(NEEDS_ATTENTION, "danger")
        fault("backup", backup.get("short") or backup.get("says", ""))
    elif backup.get("colour") == AMBER:
        marks["backup"] = _mark(NEEDS_ATTENTION, "warn")
        fault("backup", backup.get("short") or backup.get("says", ""), AMBER)
    else:
        marks["backup"] = _mark(pieces.ON, "ok")

    # The Model files card (v1.302.0; a line in the service's card in
    # v1.301.0): no Piece, but a card with a mark of its own wherever models
    # are kept. A file that failed the Model scan, a change nobody ran an
    # update for, or no scan in three days is its fault and not the
    # Transcription service's, which may be answering all the while.
    scan = told.get("model_scan") or {}
    if scan.get("shown"):
        if scan.get("colour") == RED:
            marks["models"] = _mark(NEEDS_ATTENTION, "danger")
            fault("models", scan.get("short") or scan.get("headline", ""))
        elif scan.get("colour") == AMBER:
            marks["models"] = _mark(NEEDS_ATTENTION, "warn")
            fault("models", scan.get("short") or scan.get("headline", ""), AMBER)
        else:
            marks["models"] = _mark(pieces.ON, "ok")

    # The programs the app is made of. The service's own row is left out
    # while its card has already said the whole service is silent.
    for row in told["services"]:
        if row["state"] in ("healthy", pieces.NOT_INSTALLED):
            continue
        if row["name"] == "whisperx" and whole_service_silent:
            continue
        fault("services", f"{row.get('title') or row['name']}, {row['says']}")

    count = len(faults)
    return {
        "tone": (
            "ok"
            if not faults
            else "danger"
            if any(one["tone"] == RED for one in faults)
            else "warn"
        ),
        "heading": (
            ALL_IS_WELL
            if not faults
            else "1 thing needs attention"
            if count == 1
            else f"{count} things need attention"
        ),
        "says": WORKING if not faults else "",
        "faults": faults,
        "not_set_up": not_set_up,
        "marks": marks,
        "off": off,
    }

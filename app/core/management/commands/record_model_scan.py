"""The Model scan's last step: the list, the audit rows, the mail, the Status line.

    record_model_scan record --trigger timer --attempted whisperx,engine < lines
    record_model_scan expect --root engine

`record` reads what the reader printed, one line of JSON per folder, on
standard input. `--attempted` names the folders the tool set out to read: a
folder with no line could not be read, and nothing is concluded about it.

`expect` says a download was started that the tool does not wait for (the
Local engine fetches its own model as it starts), so the next two days' new
files in that folder are not said to be a change nobody ran.

Run inside the app container by ./transcribe model-scan.
"""

from __future__ import annotations

import json
import sys

from django.core.management.base import BaseCommand

from core import model_scan


class Command(BaseCommand):
    help = "Record a Model scan, or expect a download."

    def add_arguments(self, parser) -> None:
        parser.add_argument("action", choices=["record", "expect"])
        parser.add_argument("--trigger", default=model_scan.HAND)
        parser.add_argument("--attempted", default="")
        parser.add_argument("--root", default="")

    def handle(self, *args, **options) -> None:
        if options["action"] == "expect":
            status = model_scan.expect(options["root"])
            self.stdout.write(
                "expecting: " + (status.expecting_root or "nothing (no such folder)")
            )
            return
        documents = []
        for line in sys.stdin:
            line = line.strip()
            if not line.startswith("{"):
                continue
            try:
                documents.append(json.loads(line))
            except ValueError:
                continue
        attempted = [one for one in options["attempted"].split(",") if one]
        said = model_scan.record(
            documents, trigger=options["trigger"], attempted=attempted
        )
        for line in said_lines(said):
            self.stdout.write(line)


def said_lines(said: dict) -> list[str]:
    """What the terminal is told. The first word is the tool's cue: OK, NOTE
    or FAIL."""
    count = said["files"]
    files = f"{count} model file{'' if count == 1 else 's'}"
    lines = []
    if said["failing"]:
        lines.append(f"FAIL: {len(said['failing'])} of {files} failed the scan:")
        lines += [f"  {path}" for path in said["failing"]]
    if said["unexpected"]:
        lines.append(
            f"FAIL: {said['unexpected']} changed since the last scan, and no "
            "update was run"
        )
    if said["unread"]:
        where = ", ".join(model_scan.ROOTS.get(one, one) for one in said["unread"])
        lines.append(f"NOTE: could not read {where}")
    if said["to_read"]:
        lines.append(f"NOTE: {len(said['to_read'])} for a person to read:")
        lines += [f"  {path}" for path in said["to_read"]]
    if said["first"]:
        first = said["first"]
        lines.append(
            f"OK: {first} model file{'' if first == 1 else 's'} recorded for "
            "the first time"
        )
    if (
        (not said["first"] or said["changes"])
        and not said["failing"]
        and not said["unexpected"]
    ):
        changed = len(said["changes"])
        lines.append(
            f"OK: {files}, "
            + (
                f"{changed} new, changed or gone with this update"
                if changed
                else "none changed"
            )
        )
    return lines

"""The comparison (Phase 8 chapter 4, part 3): a report against the record.

Compare with the report reads one Document in windows of pages against the
incident record and the Chronology (or one Recording's transcript and
Digest), and gathers findings: one row each, the report's paragraph and the
record's moment both cited, marked agrees, differs, not on camera or not in
the report. A finding with a side missing is dropped by the app. The rows
land as a layer; a person marks them and makes one an Event. The comparison
is kept on its home, one per document, replaced by Compare again, stale when
the cameras or the Chronology change, as the memo is.
"""

from __future__ import annotations

import datetime as dt
import json
import logging
import re
import time
import uuid
from urllib.parse import urlparse

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import DatabaseError, models
from django.urls import reverse
from django.utils import timezone

from core import (
    assistant,
    audit,
    chronology,
    engine,
    expectation,
    incidents,
    prompts,
    proposals,
    settings_store,
)
from core.assistant import DONE, FAILED, QUEUED, RUNNING, PromptTemplate
from core.documents import PICTURES, READY, Document

log = logging.getLogger("transcribe.comparison")

FEATURE = "compare_report"
AGREES = "agrees"
DIFFERS = "differs"
NOT_IN_REPORT = "not_in_report"
# From v1.253.0 (Phase 13 chapter 8) Not on camera is two marks, each named
# for what was found: an officer telling it and nothing else, or nothing.
OFFICER_SAYS = "officer_says_so"
NOT_FOUND = "not_found"
MARKS = (AGREES, DIFFERS, OFFICER_SAYS, NOT_FOUND, NOT_IN_REPORT)
# The mark of a comparison made before v1.253.0, kept and drawn as it was
# until its Compare again; and still the engine's own word in an answer
# against an incident or a camera, which the app reads as one of the two.
NOT_ON_CAMERA = "not_on_camera"
OLD_MARKS = (AGREES, DIFFERS, NOT_ON_CAMERA, NOT_IN_REPORT)
MARK_WORDS = {
    AGREES: "Agrees",
    DIFFERS: "Differs",
    OFFICER_SAYS: "Officer says so",
    NOT_FOUND: "Not found",
    NOT_ON_CAMERA: "Not on camera",
    NOT_IN_REPORT: "Not in the report",
}
# The window of pages one call reads against the whole record.
PAGES_A_WINDOW = 8
# What the expectation's size allows for the system message and the
# chronology when it asks whether the whole report reads in one window
# (v1.134.0); the run itself fits the real text.
SIZE_TEMPLATES_ALLOWANCE = 6000
# The most findings kept from one window, and per comparison.
WINDOW_MOST = 25
FINDINGS_MOST = 200
STAMP = re.compile(r"(\d{1,2}):(\d{2}):(\d{2})")
CLAIM_MOST = 300
WHY_MOST = 300


class Comparison(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    document = models.ForeignKey(
        Document, on_delete=models.CASCADE, related_name="comparisons"
    )
    incident = models.ForeignKey(
        "core.Incident",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="comparisons",
    )
    recording = models.ForeignKey(
        "core.Recording",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="comparisons",
    )
    # The whole case as the home (Phase 10 chapter 4, v1.170.0): one row that
    # reads the document against every recording of the case in turn, each
    # reading a child row of its own with `parent` set; the parent holds the
    # findings merged, each naming its recording, by day and time.
    case = models.ForeignKey(
        "core.Case",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="comparisons",
    )
    parent = models.ForeignKey(
        "self",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="children",
    )
    asked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True
    )
    state = models.CharField(max_length=10, default=QUEUED)
    stage = models.CharField(max_length=80, blank=True, default="")
    reason_class = models.CharField(max_length=40, blank=True, default="")
    # [{"id", "mark", "page", "n", "paragraph", "claim", "at", "why",
    #   "dismissed", "note", "event"}]
    findings = models.JSONField(default=list, blank=True)
    windows = models.IntegerField(default=0)
    cut_short = models.IntegerField(default=0)
    left_out_check = models.BooleanField(default=False)
    # The time expectation given at the ask (v1.95.0): the size measured,
    # the office's figure, when it was asked for and when the worker began.
    expectation = models.JSONField(default=dict, blank=True)
    # v1.74.2: answers the app could not read, and the findings it dropped
    # by reason, so an empty comparison says why.
    unreadable = models.IntegerField(default=0)
    dropped = models.JSONField(default=dict, blank=True)
    # The check against the record's lines (v1.104.0): how many Agrees and
    # Differs rows it read, how many it moved to not on camera or dropped,
    # how many it left because its two readings differed or could not be
    # read. {"rows", "moved", "dropped", "apart", "unread", "calls"}
    second_look = models.JSONField(default=dict, blank=True)
    model = models.CharField(max_length=120, blank=True, default="")
    template_version = models.IntegerField(default=1)
    ground_rules_version = models.IntegerField(default=1)
    cameras_used = models.JSONField(default=list, blank=True)
    # Read by their words alone to fit the Sitting (Phase 8 chapter 9).
    cameras_words_alone = models.JSONField(default=list, blank=True)
    record_lines = models.IntegerField(default=0)
    events_signature = models.CharField(max_length=32, blank=True, default="")
    cameras_signature = models.CharField(max_length=32, blank=True, default="")
    # Which path files the cameras had when this was written (v1.235.0), so
    # one written before a camera's file was added, replaced or removed says
    # so. "" for a row from before this was kept, judged by the files' dates.
    paths_signature = models.CharField(max_length=32, blank=True, default="")
    # The whole case, by claim (Phase 13 chapter 4, v1.249.0). `by_claim`
    # says the row was read the new way: the claims read off the report once
    # and kept here on the parent, each recording asked about that list (a
    # child's findings each carry `claim_id`), and the claims a recording
    # spoke against read again with every recording's lines together. A row
    # from before is drawn as it was until its Compare again.
    by_claim = models.BooleanField(default=False)
    # [{"id", "page", "n", "paragraph", "claim", "dismissed", "note"}], and
    # once joined each with its mark, counts, strip, words and best row.
    claims = models.JSONField(default=list, blank=True)
    # Which recordings were read: {"by": "report" | "person" | "", "days":
    # [the day keys read], "report_days": [the days the report writes],
    # "chosen": [the day keys a person asked for]}.
    scope = models.JSONField(default=dict, blank=True)
    # The last reading: {"claims", "rows", "aside", "apart", "unread",
    # "calls"}; and "left", the claims over the most a report may give.
    together = models.JSONField(default=dict, blank=True)
    # What a person decided and found, carried across Compare again (Phase 13
    # chapter 9, v1.254.0). While the comparison is read: {"pending":
    # {"claims": [{"id", "page", "n", "claim", "decided"}], "readings":
    # [{"claim", "recording_id", "recording", "at", "says", "why", "by"}]}},
    # taken off the one before. Once it is done: {"kept", "changed",
    # "nearly", "readings", "unmatched": [{"id", "page", "n", "claim",
    # "decided", "readings"}]}, the last being what found no claim to
    # rest on; "changed" are the decisions asked about and "nearly" those
    # kept on nearly the same words without asking.
    carried = models.JSONField(default=dict, blank=True)
    created = models.DateTimeField(auto_now_add=True)
    written_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created"]

    def __str__(self) -> str:
        return f"comparison of {self.document_id}"

    def home(self):
        return self.incident or self.recording or self.case

    def old_marks(self) -> bool:
        """Made before v1.253.0: it carries Not on camera, and keeps it. A
        claim says so by the app's own mark, whatever a person decided."""
        rows = (
            [*self.claims, *self.findings]
            if (self.by_claim and self.case_id)
            else self.findings
        )
        return any(
            NOT_ON_CAMERA in (one.get("mark"), one.get("app_mark")) for one in rows
        )

    def marks(self) -> tuple:
        return OLD_MARKS if self.old_marks() else MARKS

    def counts(self, app: bool = False) -> dict:
        """The claims by mark; `app` counts the app's own marks, leaving
        aside what a person decided otherwise (v1.254.0)."""
        out = {mark: 0 for mark in self.marks()}
        if self.by_claim and self.case_id:
            # By claim (v1.249.0): what is counted is the claims.
            for one in self.claims:
                mark = (one.get("app_mark") if app else None) or one.get("mark")
                if not one.get("dismissed") and mark in out:
                    out[mark] += 1
            return out
        for one in self.findings:
            if not one.get("dismissed"):
                out[one["mark"]] = out.get(one["mark"], 0) + 1
        return out


# The settings -------------------------------------------------------------------------


def on() -> bool:
    return bool(
        settings_store.get("documents")
        and settings_store.get("documents_compare")
        and assistant.features()["chat"]
    )


def answer_cap() -> int:
    return int(settings_store.get("documents_compare_answer_tokens"))


def possible(document: Document, home) -> tuple[bool, str]:
    """Whether a comparison can run: the document read, and the home with
    words to compare against."""
    if not on():
        return False, "The comparison is off."
    if document.kind in PICTURES:
        return False, "A picture of the map has no words to compare."
    if document.state != READY:
        return False, "The document is still being read."
    if isinstance(home, incidents.Incident):
        from core.incident_assistant import synced_cameras

        if not any(
            getattr(one.recording, "transcript", None) is not None
            for one in synced_cameras(home)
        ):
            return False, "Sync a camera that has a transcript first."
        return True, ""
    if _is_case(home):
        if not _readable(home):
            return False, "No recording in the case has a transcript yet."
        return True, ""
    if getattr(home, "transcript", None) is None:
        return False, "The recording has no transcript to compare against yet."
    return True, ""


def _is_case(home) -> bool:
    from core.cases import Case

    return isinstance(home, Case)


def _readable(case) -> list:
    """The recordings a case comparison reads: those with a transcript."""
    return [
        one
        for one in case.recordings.select_related("transcript").order_by(
            "created", "title"
        )
        if getattr(one, "transcript", None) is not None
    ]


def of(document: Document, home) -> Comparison | None:
    if isinstance(home, incidents.Incident):
        return document.comparisons.filter(incident=home).first()
    if _is_case(home):
        return document.comparisons.filter(case=home).first()
    return document.comparisons.filter(recording=home).first()


def ask_for(document: Document, home, *, by, days=None) -> Comparison | None:
    """Compare with the report: one comparison per document and home,
    replaced by Compare again; the call runs on the llm queue. Against the
    case, `days` are the day keys a person asked to have read (v1.249.0);
    without them the report's own days decide."""
    can, _ = possible(document, home)
    if not can:
        return None
    old = of(document, home)
    if old is not None and old.state in (QUEUED, RUNNING):
        return old
    # What a person decided and found on the one being replaced goes with
    # the new one (v1.254.0), to be put on the claims it reads.
    lifted = lift(old) if old is not None and _is_case(home) else {}
    if old is not None:
        # Every older one, not the first found (v1.131.0); a case row's
        # children go with it.
        if _is_case(home):
            document.comparisons.filter(case=home).delete()
        else:
            document.comparisons.filter(
                incident=home if isinstance(home, incidents.Incident) else None,
                recording=home if not isinstance(home, incidents.Incident) else None,
                parent__isnull=True,
            ).delete()
    if isinstance(home, incidents.Incident):
        fields = {"incident": home}
    elif _is_case(home):
        fields = {"case": home}
    else:
        fields = {"recording": home}
    chosen = _day_keys_asked(home, days) if _is_case(home) else None
    if chosen is not None:
        fields["scope"] = {"chosen": chosen}
    if lifted:
        fields["carried"] = {"pending": lifted}
    comparison = Comparison.objects.create(
        document=document,
        asked_by=by,
        expectation=expectation.note(
            "compare_report", _size_of(document, home, days=chosen)
        ),
        **fields,
    )
    from core import tasks

    if _is_case(home):
        tasks.compare_report_case.defer(comparison_id=str(comparison.pk))
    else:
        tasks.compare_report.defer(comparison_id=str(comparison.pk))
    return comparison


# The reading --------------------------------------------------------------------------


def _size_of(document: Document, home, days=None) -> int:
    """What the comparison is given, in tokens (v1.95.0): the record once per
    window of pages, and the pages themselves."""
    from core import sitting

    windows = _paragraph_windows(document)
    if _is_case(home):
        # Every recording read in turn (v1.170.0): the sum of their readings;
        # those of the days asked for, when a person chose (v1.249.0).
        return sum(
            _size_of(document, one)
            for one in _readable(home)
            if days is None or day_key(one) in days
        )
    if isinstance(home, incidents.Incident):
        record = sitting.record_tokens(home)
    else:
        record = assistant.reading_size(getattr(home, "transcript", None))
    pages = sum(prompts.tokens(_paragraph_lines(one)) for one in windows)
    # Read in one window when the whole report fits beside the record
    # (v1.134.0), the templates allowed for at SIZE_TEMPLATES_ALLOWANCE.
    one_window = (
        record + pages + assistant.cap(answer_cap()) + SIZE_TEMPLATES_ALLOWANCE
        <= assistant.window()
    )
    return (1 if one_window else len(windows)) * record + pages


def _paragraph_windows(document: Document) -> list[list[dict]]:
    """The document's paragraphs in windows of pages."""
    rows = []
    for page in document.page_rows.order_by("number"):
        for one in page.paragraphs:
            rows.append({"page": page.number, "n": one["n"], "text": one["text"]})
    windows: list[list[dict]] = []
    for row in rows:
        if not windows or (row["page"] - windows[-1][0]["page"]) >= PAGES_A_WINDOW:
            windows.append([row])
        else:
            windows[-1].append(row)
    return windows


def _paragraph_lines(rows: list[dict]) -> str:
    return "\n".join(
        f"[Report, page {row['page']}, paragraph {row['n']}] {row['text']}"
        for row in rows
    )


def _one_window_if_it_fits(windows: list[list[dict]], fits) -> list[list[dict]]:
    """The report's windows of pages as one window when the whole report fits
    beside the record (v1.134.0); `fits` is given the rows and says. The
    windows as they were otherwise."""
    if len(windows) <= 1:
        return windows
    whole = [row for window in windows for row in window]
    return [whole] if fits(whole) else windows


def _record_for(comparison: Comparison) -> dict:
    """What the report is compared against: the incident record and the
    chronology on the incident clock, or the recording's lines and digest."""
    if comparison.incident_id:
        from core.incident_assistant import (
            _cameras_line,
            _chronology_lines,
            _record_text,
            record_of,
        )

        incident = comparison.incident
        record = record_of(incident, words_alone=set(comparison.cameras_words_alone))
        event_lines, _ = _chronology_lines(incident)
        return {
            "head": _cameras_line(incident),
            "events": event_lines,
            "rows": record["rows"],
            "record": _record_text(incident, record, set()),
            "lines": len(record["rows"]),
            "cameras": record["used"] + record["transcript_only"],
            "words_alone": record["words_alone"],
            "clock": incident.has_clock(),
        }
    recording = comparison.recording
    transcript = recording.transcript
    lines = prompts.lines_of(transcript)
    digest = assistant.digest_text(transcript) if assistant.digests_on() else ""
    body = prompts.render(lines)
    return {
        "head": prompts.nature_line(recording, transcript)
        + " Every time is hh:mm:ss into the recording.",
        "events": [],
        "record": body + ("\n\n" + prompts.digest_block(digest) if digest else ""),
        "lines": len(lines),
        "cameras": [recording.title],
        "clock": False,
    }


def _seconds_of(comparison: Comparison, stamp: str) -> float | None:
    """A [hh:mm:ss] in an answer as seconds on the home's clock, or None
    when it is not a time or lies outside the home."""
    found = STAMP.search(stamp or "")
    if not found:
        return None
    h, m, s = (int(part) for part in found.groups())
    whole = h * 3600 + m * 60 + s
    if comparison.incident_id:
        incident = comparison.incident
        low, high = incidents.span_of(incident)
        at = (
            float(whole - incident.clock_zero) if incident.has_clock() else float(whole)
        )
        if incident.has_clock():
            at = (
                incidents._wrapped(whole - incident.clock_zero)
                if hasattr(incidents, "_wrapped")
                else at
            )
        if at < low - 1 or at > high + 1:
            return None
        return round(max(low, at), 2)
    length = float(comparison.recording.duration_seconds or 0)
    if whole > length + 1:
        return None
    return round(min(float(whole), length), 2)


# Why a finding was dropped, as the state line says it.
NOT_A_FINDING = "not a finding"
MARK_UNKNOWN = "mark unknown"
PARAGRAPH_NOT_FOUND = "paragraph not found"
NO_TIME = "no time on the clock"
NO_CLAIM = "no claim"
TWIN = "said twice"
TWIN_MOMENT = "same moment told twice"
SHOWN_NOTHING = "nothing"
# What a finding turns on (v1.103.0). A finding that turns on one of these
# alone is dropped and counted: a vision model's colours, makes and counts
# are impressions, and wording is not a fact.
TRIVIAL_KINDS = ("colour", "size", "make", "count", "wording")


def _keep(comparison: Comparison, item: dict, known: dict, taken: set) -> dict | None:
    """One finding from an answer, or None: the mark must be one of the
    four, the paragraph real (except for not in the report), the moment real
    (except for not on camera). `_why_dropped` says the reason."""
    one, _ = _keep_or_why(comparison, item, known, taken)
    return one


def _keep_or_why(
    comparison: Comparison, item: dict, known: dict, taken: set
) -> tuple[dict | None, str]:
    if not isinstance(item, dict):
        return None, NOT_A_FINDING
    mark = str(item.get("mark", "")).strip().lower().replace(" ", "_")
    if mark not in OLD_MARKS:
        return None, MARK_UNKNOWN
    basis = str(item.get("basis", "")).strip().lower()
    why = " ".join(str(item.get("why", "")).split())[:WHY_MOST]
    # Not on camera is the engine's word still; the app reads it as one of
    # the two marks that took its place (v1.253.0): an officer telling it
    # and nothing else, or nothing found.
    if mark == NOT_ON_CAMERA:
        mark = OFFICER_SAYS if basis == OFFICER else NOT_FOUND
    # The record agrees only on the picture or a civilian's words (v1.90.1):
    # an agrees the model rests on an officer's words alone is the officer
    # saying so, one on nothing is nothing found, and the why says which.
    if mark == AGREES and basis in (OFFICER, "none"):
        mark = OFFICER_SAYS if basis == OFFICER else NOT_FOUND
        said = OFFICER_ALONE if basis == OFFICER else "Nothing on the record: "
        why = (said + why)[:WHY_MOST]
    shown = str(item.get("shown", "")).strip().lower()
    kind = str(item.get("kind", "")).strip().lower()
    apart = ""
    # Differences alone are narrowed (v1.103.1). One that turns only on a
    # colour, a size, a make, a count by eye or the wording is the same
    # thing on the record: it agrees, and the row says what it is apart on
    # (v1.253.0; until then it was dropped, and the claim with it).
    if mark == DIFFERS and kind in TRIVIAL_KINDS:
        mark = AGREES
        apart = kind
    if mark == DIFFERS and shown == SHOWN_NOTHING:
        mark = NOT_FOUND
        why = ("Nothing on the record shows otherwise: " + why)[:WHY_MOST]
    page = item.get("page")
    n = item.get("paragraph")
    try:
        page = int(page) if page not in (None, "") else 0
        n = int(n) if n not in (None, "") else 0
    except (TypeError, ValueError):
        return None, PARAGRAPH_NOT_FOUND
    paragraph = known.get((page, n), "")
    if mark != NOT_IN_REPORT and not paragraph:
        return None, PARAGRAPH_NOT_FOUND
    at = _seconds_of(comparison, str(item.get("at", "")))
    if mark in (AGREES, DIFFERS, NOT_IN_REPORT) and at is None:
        return None, NO_TIME
    claim = " ".join(str(item.get("claim", "")).split())[:CLAIM_MOST]
    if not claim:
        return None, NO_CLAIM
    key = (mark, page, n, claim.lower()[:60])
    if key in taken:
        return None, TWIN
    taken.add(key)
    if mark == DIFFERS:
        # One difference per paragraph and moment (v1.103.0): a second on
        # the same picture at the same second is the same finding told twice.
        moment = (DIFFERS, page, n, at)
        if moment in taken:
            return None, TWIN_MOMENT
        taken.add(moment)
    return {
        "id": uuid.uuid4().hex[:12],
        "mark": mark,
        "page": page,
        "n": n,
        "paragraph": paragraph,
        "claim": claim,
        "at": at,
        "basis": basis,
        "kind": kind,
        "apart": apart,
        "why": why,
        "dismissed": False,
        "note": "",
        "note_id": "",
    }, ""


# The check against the record's lines (v1.104.0) -------------------------------
# The lines within this many seconds of a moment a finding cites, the most
# moments, lines a moment and lines a finding; the findings one call checks;
# and the readings each finding gets. The app acts only where the readings
# agree, as the clock's read does.
CHECK_NEAR = 15.0
CHECK_TIMES = 4
CHECK_LINES_A_TIME = 12
CHECK_LINES_A_FINDING = 30
CHECK_BATCH = 20
CHECK_READINGS = 2
# What a difference may not rest on alone. From the picture, a colour, a
# make, a size or a count is a vision model's impression; said by a person,
# a number is a fact (three orders against one is a difference). Spelling
# and wording are never a difference, whoever they come from.
PICTURE_TRIVIA = ("colour", "make", "size", "count")
ANY_TRIVIA = ("spelling", "wording")
LACKS = "lacks"
OFFICER = "officer"
# A difference that both checks find to rest on a small thing alone is not
# dropped any more (v1.253.0): the row agrees, apart on that thing.
APART = "apart:"
# How a row that rests on an officer's words alone opens its why.
OFFICER_ALONE = "An officer's words alone: "
# What a row is apart on, as the page says it.
APART_WORDS = {
    "colour": "the colour",
    "size": "the size",
    "make": "the make",
    "count": "a count by eye",
    "wording": "the wording",
    "spelling": "the spelling",
}


def _record_rows(against: dict) -> list[tuple[float, str]]:
    """The record as (seconds, line): an incident's rows on its clock, or a
    recording's lines by the first time each carries."""
    if against.get("rows") is not None:
        return [(at, f"{name}: {line}") for at, name, line in against["rows"]]
    rows: list[tuple[float, str]] = []
    at = 0.0
    for line in against["record"].splitlines():
        found = STAMP.search(line)
        if found:
            hours, minutes, seconds = (int(part) for part in found.groups())
            at = float(hours * 3600 + minutes * 60 + seconds)
        if line.strip():
            rows.append((at, line))
    return rows


def _check_lines(comparison: Comparison, rows: list, finding: dict) -> list[str]:
    """The record's lines at the moments a finding cites: its own moment and
    every time its why names."""
    times: list[float] = []
    if finding.get("at") is not None:
        times.append(float(finding["at"]))
    for stamp in STAMP.finditer(finding.get("why") or ""):
        at = _seconds_of(comparison, stamp.group(0))
        if at is not None and all(abs(at - other) > CHECK_NEAR for other in times):
            times.append(at)
    picked: list[tuple[float, str]] = []
    for at in times[:CHECK_TIMES]:
        near = [row for row in rows if abs(row[0] - at) <= CHECK_NEAR]
        near.sort(key=lambda row, at=at: abs(row[0] - at))
        picked.extend(near[:CHECK_LINES_A_TIME])
    seen: set[str] = set()
    lines: list[str] = []
    for _, line in sorted(picked, key=lambda row: row[0]):
        if line not in seen:
            seen.add(line)
            lines.append(line)
    return lines[:CHECK_LINES_A_FINDING]


def _verdict(mark: str, check: dict) -> str:
    """What one reading says to do with one finding: APART and the small
    thing a difference rests on alone, LACKS to make it Not found, OFFICER
    to make it Officer says so, or nothing."""
    record = check.get("record", "")
    source = check.get("source", "")
    but_for = check.get("but_for", "")
    if mark == DIFFERS:
        if but_for in ANY_TRIVIA or (but_for in PICTURE_TRIVIA and source == "picture"):
            return f"{APART}{but_for}"
        return LACKS if record == LACKS else ""
    if record == LACKS:
        return LACKS
    return OFFICER if source == OFFICER else ""


def _parse_checks(text: str) -> dict[int, dict]:
    text = _unfenced(text)
    try:
        parsed = json.loads(text)
    except ValueError:
        parsed = json.loads(prompts.salvage_json(text))
    raw = parsed.get("checks", []) if isinstance(parsed, dict) else parsed
    if not isinstance(raw, list):
        raise ValueError("not a list")
    checks: dict[int, dict] = {}
    for one in raw:
        if not isinstance(one, dict):
            continue
        try:
            number = int(one.get("n"))
        except (TypeError, ValueError):
            continue
        checks[number] = {
            key: str(one.get(key, "")).strip().lower()
            for key in ("record", "source", "but_for")
        }
    return checks


def _check(
    comparison: Comparison,
    findings: list[dict],
    against: dict,
    ground_text: str,
    cap: int,
    usage: dict,
    drop,
) -> tuple[list[dict], dict]:
    """The Agrees and Differs rows read again beside the record's lines, twice;
    where both readings say the same, the app acts: a difference that rests
    on a small thing alone agrees, apart on that thing (v1.253.0; dropped
    until then); a row whose lines lack the thing is Not found, and one
    whose lines hold it only in an officer's words is Officer says so. A
    reading that fails changes nothing: the findings stand as written."""
    judged = [one for one in findings if one["mark"] in (AGREES, DIFFERS)]
    summary = {
        "rows": len(judged),
        "moved": 0,
        "dropped": 0,
        "small": 0,
        "apart": 0,
        "unread": 0,
        "calls": 0,
    }
    if not judged:
        return findings, summary
    rows = _record_rows(against)
    system = prompts.system_message(
        ground_text, prompts.COMPARISON_CHECK, prompts.COMPARISON_CHECK_FORMAT
    )
    said: dict[str, list[str]] = {}
    for start in range(0, len(judged), CHECK_BATCH):
        batch = judged[start : start + CHECK_BATCH]
        user = prompts.comparison_check_input(
            [
                {
                    # As a recording can hold it, where a conclusion was
                    # left out of the question (v1.253.0).
                    "claim": one.get("ask") or one["claim"],
                    "mark": one["mark"],
                    "why": one["why"],
                    "lines": _check_lines(comparison, rows, one),
                }
                for one in batch
            ]
        )
        if not prompts.fits(system, user, answer_cap=cap, window=assistant.window()):
            continue
        for _ in range(CHECK_READINGS):
            try:
                answer = engine.complete(
                    assistant._messages(system, user),
                    max_completion_tokens=cap,
                    thinking=assistant.thinking(),
                    timeout=assistant.time_limit(FEATURE),
                    **assistant.SAMPLING,
                )
            except engine.Problem as problem:
                log.warning(
                    "comparison %s: a check could not be asked (%s)",
                    comparison.pk,
                    problem.reason,
                )
                continue
            summary["calls"] += 1
            usage["input_tokens"] += answer.get("input_tokens", 0) or 0
            usage["output_tokens"] += answer.get("output_tokens", 0) or 0
            try:
                checks = _parse_checks(answer.get("text") or "")
            except (ValueError, AttributeError):
                log.warning(
                    "comparison %s: a check was unreadable (%d chars, finish %s)",
                    comparison.pk,
                    len(answer.get("text") or ""),
                    answer.get("finish_reason"),
                )
                continue
            for number, one in enumerate(batch, start=1):
                if number in checks:
                    said.setdefault(one["id"], []).append(
                        _verdict(one["mark"], checks[number])
                    )
    kept: list[dict] = []
    for one in findings:
        if one["mark"] not in (AGREES, DIFFERS):
            kept.append(one)
            continue
        verdicts = said.get(one["id"], [])
        if len(verdicts) < CHECK_READINGS:
            summary["unread"] += 1
            kept.append(one)
            continue
        if len(set(verdicts)) > 1:
            summary["apart"] += 1
            kept.append(one)
            continue
        verdict = verdicts[0]
        if verdict.startswith(APART):
            # The same thing, apart on a small thing alone: it agrees.
            one = {**one, "mark": AGREES, "apart": verdict[len(APART) :]}
            summary["small"] += 1
        elif verdict == LACKS:
            lead = (
                "Nothing on the record shows otherwise: "
                if one["mark"] == DIFFERS
                else "Nothing on the record: "
            )
            one = {**one, "mark": NOT_FOUND, "why": (lead + one["why"])[:WHY_MOST]}
            summary["moved"] += 1
        elif verdict == OFFICER and not one.get("officer_own"):
            # A claim that an officer said something is shown by the
            # officer's own words (v1.253.0): such a row stays.
            one = {
                **one,
                "mark": OFFICER_SAYS,
                "basis": OFFICER,
                "why": (OFFICER_ALONE + one["why"])[:WHY_MOST],
            }
            summary["moved"] += 1
        kept.append(one)
    return kept, summary


FENCE = re.compile(r"^\s*```[a-zA-Z]*\s*\n|\n\s*```\s*$", re.MULTILINE)


def _unfenced(text: str) -> str:
    """The answer without a Markdown code fence around it, and without any
    words before its first brace: the engine wraps JSON in ```json ... ```
    when asked for JSON only (v1.74.2, from the first real report)."""
    text = FENCE.sub("", text or "")
    starts = [at for at in (text.find("{"), text.find("[")) if at >= 0]
    return text[min(starts) :].strip() if starts else text.strip()


def _parse(text: str) -> list:
    text = _unfenced(text)
    try:
        parsed = json.loads(text)
    except ValueError:
        parsed = json.loads(prompts.salvage_json(text))
    raw = parsed.get("findings", []) if isinstance(parsed, dict) else parsed
    if not isinstance(raw, list):
        raise ValueError("not a list")
    return raw


def compare(comparison_id, attempt: int = 1) -> None:
    """The call: the record and the chronology, and the report in windows of
    pages, in; the findings out; one audit row per window and one for the run."""
    comparison = (
        Comparison.objects.filter(pk=comparison_id)
        .select_related(
            "document", "document__case", "incident", "recording", "asked_by"
        )
        .first()
    )
    if comparison is None:
        if attempt == 1:
            from core import tasks

            tasks.compare_report.configure(
                schedule_in={"seconds": assistant.QUEUE_GRACE_SECONDS}
            ).defer(comparison_id=str(comparison_id), attempt=attempt + 1)
        return
    if comparison.state not in (QUEUED, RUNNING):
        return
    document = comparison.document
    started = time.monotonic()
    ground = PromptTemplate.named(PromptTemplate.GROUND_RULES)
    template = PromptTemplate.named(PromptTemplate.COMPARISON)
    templates_line = f"ground-rules v{ground.version}; Comparison v{template.version}"
    comparison.state = RUNNING
    comparison.stage = "Reading the record"
    comparison.template_version = template.version
    comparison.ground_rules_version = ground.version
    comparison.expectation = expectation.started(comparison.expectation)
    comparison.save(
        update_fields=[
            "state",
            "stage",
            "template_version",
            "ground_rules_version",
            "expectation",
        ]
    )
    usage: dict = {"input_tokens": 0, "output_tokens": 0}
    calls = 0
    try:
        problem = assistant._unreachable()
        if problem:
            raise problem
        can, why = possible(document, comparison.home())
        if not can:
            raise engine.Problem(engine.ERROR, why or "the comparison cannot run")
        windows = _paragraph_windows(document)
        if not windows:
            raise engine.Problem(engine.ERROR, "the document has no words to compare")
        against = _record_for(comparison)
        if not against["record"].strip():
            raise engine.Problem(engine.ERROR, "nothing to compare against")
        known = {
            (row["page"], row["n"]): row["text"] for window in windows for row in window
        }
        # The cameras' own files (Phase 12 chapter 2): an incident's readings
        # beside the record, so a report's claim about the lights, the siren
        # or a camera turned off is read against the file that knows.
        from core import camera_paths

        readings = (
            camera_paths.readings_block_for_incident(comparison.incident)
            if comparison.incident_id
            else ""
        )
        system = prompts.system_message(
            ground.text,
            template.text,
            prompts.COMPARISON_FORMAT
            + "\n\n"
            + prompts.INCIDENT_RULES
            + ("\n\n" + camera_paths.RULE if readings else ""),
        )
        cap = assistant.cap(answer_cap())
        # One sitting (Phase 8 chapter 9): the record fitted once, against
        # the largest page window, the longest cameras' pictures going first.
        if comparison.incident_id:
            from core import sitting

            largest = max(windows, key=lambda window: len(_paragraph_lines(window)))
            try:
                _, _, words_alone = sitting.fit(
                    comparison.incident,
                    system=system,
                    wrap=lambda body: prompts.comparison_input(
                        against["head"],
                        against["events"],
                        body,
                        _paragraph_lines(largest),
                        first=largest[0]["page"],
                        last=largest[-1]["page"],
                        readings=readings,
                    ),
                    answer_cap=cap,
                )
            except sitting.TooLong:
                raise engine.Problem(
                    engine.TOO_LONG, "the words alone are too long"
                ) from None
            comparison.cameras_words_alone = list(words_alone)
            against = _record_for(comparison)
        # The whole report in one window when it fits beside the record
        # (v1.134.0): the record was sent once per eight pages, whatever
        # the room. Eight-page windows only when the whole does not fit.
        windows = _one_window_if_it_fits(
            windows,
            lambda rows: prompts.fits(
                system,
                prompts.comparison_input(
                    against["head"],
                    against["events"],
                    against["record"],
                    _paragraph_lines(rows),
                    first=rows[0]["page"],
                    last=rows[-1]["page"],
                    readings=readings,
                ),
                answer_cap=cap,
                window=assistant.window(),
            ),
        )
        findings: list[dict] = []
        taken: set = set()
        cut = 0
        model = ""
        unreadable = 0
        dropped: dict = {}

        def drop(why: str) -> None:
            dropped[why] = dropped.get(why, 0) + 1

        for number, window in enumerate(windows, start=1):
            comparison.stage = f"Reading pages, window {number} of {len(windows)}"
            comparison.save(update_fields=["stage"])
            user = prompts.comparison_input(
                against["head"],
                against["events"],
                against["record"],
                _paragraph_lines(window),
                first=window[0]["page"],
                last=window[-1]["page"],
                readings=readings,
            )
            if not prompts.fits(
                system, user, answer_cap=cap, window=assistant.window()
            ):
                raise engine.Problem(engine.TOO_LONG, "the record is too long")
            answer = engine.complete(
                assistant._messages(system, user),
                max_completion_tokens=cap,
                thinking=assistant.thinking(),
                timeout=assistant.time_limit(FEATURE),
                **assistant.SAMPLING,
            )
            calls += 1
            usage["input_tokens"] += answer.get("input_tokens", 0) or 0
            usage["output_tokens"] += answer.get("output_tokens", 0) or 0
            model = answer.get("model", "") or model
            if answer.get("finish_reason") == "length":
                cut += 1
            if assistant.thought_it_away(answer):
                raise assistant.ThoughtItAway()
            try:
                raw = _parse(answer["text"])
            except (ValueError, AttributeError):
                log.warning(
                    "comparison %s: an answer was unreadable (%d chars, starts %r)",
                    comparison.pk,
                    len(answer.get("text") or ""),
                    (answer.get("text") or "")[:12],
                )
                unreadable += 1
                continue
            kept_here = 0
            for item in raw:
                if kept_here >= WINDOW_MOST or len(findings) >= FINDINGS_MOST:
                    break
                one, why = _keep_or_why(comparison, item, known, taken)
                if one is None:
                    drop(why)
                    continue
                if one["mark"] == NOT_IN_REPORT:
                    continue
                findings.append(one)
                kept_here += 1
        # What the report leaves out: the chronology against the whole
        # report, when the whole fits; otherwise said so.
        left_out_check = False
        if against["events"] and comparison.incident_id:
            comparison.stage = "Checking what the report leaves out"
            comparison.save(update_fields=["stage"])
            whole = _paragraph_lines([row for window in windows for row in window])
            user = prompts.comparison_left_out_input(
                against["head"],
                against["events"],
                whole,
                most=settings_store.compare_left_out_most(),
            )
            # The omissions answer in a format of their own (v1.103.1).
            system_left = prompts.system_message(
                ground.text,
                template.text,
                prompts.COMPARISON_LEFT_OUT_FORMAT + "\n\n" + prompts.INCIDENT_RULES,
            )
            if prompts.fits(
                system_left, user, answer_cap=cap, window=assistant.window()
            ):
                answer = engine.complete(
                    assistant._messages(system_left, user),
                    max_completion_tokens=cap,
                    thinking=assistant.thinking(),
                    timeout=assistant.time_limit(FEATURE),
                    **assistant.SAMPLING,
                )
                calls += 1
                usage["input_tokens"] += answer.get("input_tokens", 0) or 0
                usage["output_tokens"] += answer.get("output_tokens", 0) or 0
                if answer.get("finish_reason") == "length":
                    cut += 1
                if assistant.thought_it_away(answer):
                    raise assistant.ThoughtItAway()
                try:
                    for item in _parse(answer["text"]):
                        if len(findings) >= FINDINGS_MOST:
                            break
                        # Everything this pass names is an omission; a mark
                        # left off is not a reason to lose it.
                        if isinstance(item, dict) and not item.get("mark"):
                            item = {**item, "mark": NOT_IN_REPORT}
                        one, why = _keep_or_why(comparison, item, known, taken)
                        if one is None:
                            drop(why)
                        elif one["mark"] == NOT_IN_REPORT:
                            findings.append(one)
                except (ValueError, AttributeError):
                    # The size and the first characters, never the words
                    # (v1.103.1): the next unreadable answer can be told
                    # from a cut one or a refusal.
                    log.warning(
                        "comparison %s: the left-out answer was unreadable "
                        "(%d chars, starts %r, finish %s)",
                        comparison.pk,
                        len(answer.get("text") or ""),
                        (answer.get("text") or "")[:12],
                        answer.get("finish_reason"),
                    )
                    unreadable += 1
            else:
                left_out_check = True
        # The check against the record's lines (v1.104.0), once everything
        # is written: a reading that fails changes nothing.
        comparison.stage = "Checking the findings against the record"
        comparison.save(update_fields=["stage"])
        findings, second_look = _check(
            comparison, findings, against, ground.text, cap, usage, drop
        )
        calls += second_look["calls"]
        findings.sort(
            key=lambda one: (one["page"] or 9999, one["n"] or 9999, one["at"] or 0)
        )
        if not Comparison.objects.filter(pk=comparison.pk).exists():
            return
        comparison.findings = findings
        comparison.windows = len(windows)
        comparison.cut_short = cut
        comparison.unreadable = unreadable
        comparison.dropped = dropped
        comparison.second_look = second_look
        comparison.left_out_check = left_out_check
        comparison.model = model
        comparison.cameras_used = against["cameras"]
        comparison.record_lines = against["lines"]
        if comparison.incident_id:
            from core.incident_assistant import cameras_signature, events_signature

            comparison.events_signature = events_signature(comparison.incident)
            comparison.cameras_signature = cameras_signature(comparison.incident)
            from core import camera_paths

            comparison.paths_signature = camera_paths.paths_signature(
                comparison.incident
            )
        comparison.stage = ""
        comparison.state = DONE
        comparison.reason_class = ""
        comparison.written_at = timezone.now()
        comparison.save()
        _audit(
            comparison,
            templates_line,
            usage,
            started,
            "ok",
            calls=calls,
            words_alone=len(comparison.cameras_words_alone),
            checked=second_look["rows"],
            moved=second_look["moved"],
            **expectation.for_audit(comparison.expectation),
        )
        counts = comparison.counts()
        audit.write(
            audit.Category.CASES,
            "Comparison run",
            actor=comparison.asked_by,
            affected_user=(
                document.case.owner
                if comparison.asked_by is not None
                and document.case.owner_id != comparison.asked_by.pk
                else None
            ),
            object_type="document",
            object_id=document.pk,
            object_label=document.title,
            windows=len(windows),
            findings=len(findings),
            unreadable=unreadable,
            dropped=sum(dropped.values()),
            **{mark: counts.get(mark, 0) for mark in MARKS},
        )
    except engine.Problem as problem:
        if not Comparison.objects.filter(pk=comparison.pk).exists():
            return
        comparison.state = FAILED
        comparison.stage = ""
        comparison.reason_class = (
            assistant.THOUGHT_AWAY
            if isinstance(problem, assistant.ThoughtItAway)
            else problem.reason
        )
        comparison.save(update_fields=["state", "stage", "reason_class"])
        _audit(
            comparison,
            templates_line,
            usage,
            started,
            problem.reason,
            reason=problem.reason,
            **expectation.for_audit(comparison.expectation),
        )


# The case as the home (Phase 10 chapter 4, v1.170.0), by claim (Phase 13
# chapter 4, v1.249.0) ---------------------------------------------------------------

# A recording with no day on the case's clock, and every day, as the page's
# day keys say them.
NO_DAY = "none"
ALL_DAYS = "all"
_LINE_LEAD = re.compile(r"^(?:\[\d+\]\s*)?(?:\[\d{1,2}:\d{2}:\d{2}\]\s*)?")
_LINE_WHO = re.compile(r"^([^:\[\]]{1,40}):\s+(.+)$")


def day_key(recording) -> str:
    """The day a recording sits on by the case's clock, as "2026-01-31", or
    "none" for one with no day."""
    from core import case_chronology

    date, _, _ = case_chronology.clock_of(recording)
    return date.isoformat() if date is not None else NO_DAY


def day_words(key: str) -> str:
    """ "Friday 6 November 2026", or the words for a recording with no day."""
    if key == NO_DAY:
        return "No day on the clock"
    date = dt.date.fromisoformat(key)
    return f"{date:%A} {date.day} {date:%B %Y}"


def _day_keys_asked(case, days) -> list[str] | None:
    """The day keys a person asked to have read, as the case has them: None
    when nothing was asked (the report's own days decide), ["all"] for every
    recording."""
    if not days:
        return None
    asked = days.split(",") if isinstance(days, str) else list(days)
    asked = [str(one).strip() for one in asked if str(one).strip()]
    if ALL_DAYS in asked:
        return [ALL_DAYS]
    have = {day_key(one) for one in _readable(case)}
    return sorted(one for one in set(asked) if one in have) or None


def scope_for(recordings: list, report_days: list[str], chosen) -> dict:
    """Which of the case's recordings a run reads (v1.249.0). The days a
    person asked for, when they asked. Otherwise, where the report writes
    its day and the case has recordings on that day and on others, those of
    the report's days, with the recordings that have no day (nothing says
    they are another day's). Otherwise every recording."""
    keys = sorted({day_key(one) for one in recordings})
    base = {"report_days": list(report_days), "chosen": list(chosen or [])}
    if chosen and ALL_DAYS not in chosen:
        days = [key for key in keys if key in chosen]
        if days:
            return {**base, "by": "person", "days": days, "narrowed": days != keys}
    if chosen:
        return {**base, "by": "person", "days": keys, "narrowed": False}
    on_days = [key for key in keys if key in report_days]
    elsewhere = [key for key in keys if key not in report_days and key != NO_DAY]
    if on_days and elsewhere:
        days = [key for key in keys if key in report_days or key == NO_DAY]
        return {**base, "by": "report", "days": days, "narrowed": True}
    return {**base, "by": "", "days": keys, "narrowed": False}


def _in_scope(parent: Comparison, recordings: list) -> list:
    """The recordings a by-claim run reads or read: all of them, or those of
    the days it was narrowed to."""
    scope = parent.scope or {}
    if not scope.get("narrowed"):
        return recordings
    days = set(scope.get("days") or [])
    if scope.get("by") == "report":
        # A recording that lands later on the report's day, or with no day,
        # is in scope though its key was not among the keys of the run.
        days |= set(scope.get("report_days") or []) | {NO_DAY}
    return [one for one in recordings if day_key(one) in days]


def _case_failed(parent: Comparison, reason: str) -> None:
    if not Comparison.objects.filter(pk=parent.pk).exists():
        return
    parent.state = FAILED
    parent.stage = ""
    parent.reason_class = reason
    parent.save(update_fields=["state", "stage", "reason_class"])


def compare_for_case(comparison_id, attempt: int = 1) -> None:
    """The whole case, by claim (v1.249.0). Three readings: the claims are
    read off the report once and kept on the parent row; each recording in
    scope is asked about that fixed list, a child row each, since one record
    of a whole case does not fit a call; and each claim a recording spoke
    against is read once more with every recording's lines together, a
    reading that holds another moment or another person set aside. The
    parent says how far it has got, and when it is done holds the rows
    merged by day and time on the case's clock and the claims joined, one
    row each."""
    from core import claims as claims_of

    parent = (
        Comparison.objects.filter(pk=comparison_id, case__isnull=False)
        .select_related("document", "document__case", "case", "asked_by")
        .first()
    )
    if parent is None or parent.state not in (QUEUED, RUNNING):
        return
    document = parent.document
    started = time.monotonic()
    ground = PromptTemplate.named(PromptTemplate.GROUND_RULES)
    template = PromptTemplate.named(PromptTemplate.COMPARISON)
    templates_line = f"ground-rules v{ground.version}; Comparison v{template.version}"
    parent.state = RUNNING
    parent.stage = "Reading the report's claims"
    parent.by_claim = True
    parent.template_version = template.version
    parent.ground_rules_version = ground.version
    parent.expectation = expectation.started(parent.expectation)
    parent.save(
        update_fields=[
            "state",
            "stage",
            "by_claim",
            "template_version",
            "ground_rules_version",
            "expectation",
        ]
    )
    usage: dict = {"input_tokens": 0, "output_tokens": 0}
    cap = assistant.cap(answer_cap())
    # The first reading: the claims, once.
    try:
        problem = assistant._unreachable()
        if problem:
            raise problem
        read = claims_of.read_claims(document, ground.text, cap, usage)
        if not read["claims"] and read["unreadable"]:
            raise engine.Problem(engine.BAD_OUTPUT, "the claims could not be read")
    except engine.Problem as problem:
        _case_failed(
            parent,
            assistant.THOUGHT_AWAY
            if isinstance(problem, assistant.ThoughtItAway)
            else problem.reason,
        )
        _audit(
            parent,
            templates_line,
            usage,
            started,
            problem.reason,
            reason=problem.reason,
            reading="claims",
        )
        return
    if not Comparison.objects.filter(pk=parent.pk).exists():
        return
    parent.model = read["model"]
    _audit(
        parent,
        templates_line,
        usage,
        started,
        "ok",
        calls=read["calls"],
        reading="claims",
        claims=len(read["claims"]),
    )
    everything = _readable(parent.case)
    parent.scope = scope_for(
        everything, read["days"], (parent.scope or {}).get("chosen")
    )
    recordings = _in_scope(parent, everything)
    parent.claims = read["claims"]
    # Carried across Compare again (v1.254.0): each claim a person decided
    # on the comparison before is found again among the claims just read,
    # by its paragraph and its words, and takes the decision with it.
    pending = (parent.carried or {}).get("pending") or {}
    same = claims_of.carry(pending.get("claims") or [], parent.claims)
    carried = _carry_decisions(parent, pending, same)
    parent.windows = read["windows"]
    parent.stage = f"Asking recording 1 of {len(recordings)}"
    parent.save(update_fields=["model", "scope", "claims", "windows", "stage"])
    # The second reading: each recording, asked about the list.
    asked = 0
    failed = ""
    for number, recording in enumerate(recordings if read["claims"] else [], 1):
        if not Comparison.objects.filter(pk=parent.pk).exists():
            return
        child = Comparison.objects.create(
            document=document,
            recording=recording,
            parent=parent,
            asked_by=parent.asked_by,
            by_claim=True,
            expectation=expectation.note(
                "compare_report", _size_of(document, recording)
            ),
        )
        _ask_child(child, read["claims"], ground, template, templates_line, cap)
        child.refresh_from_db()
        if child.state == DONE:
            asked += 1
        else:
            failed = child.reason_class or failed
        Comparison.objects.filter(pk=parent.pk).update(
            stage=f"Asked {number} of {len(recordings)} recordings"
        )
    if not Comparison.objects.filter(pk=parent.pk).exists():
        return
    parent.refresh_from_db()
    if read["claims"] and not asked:
        _case_failed(parent, failed or engine.ERROR)
        return
    # The rows are merged first, so each names its recording and its moment
    # on the case's clock.
    _merge(parent)
    # The readings a person made on the comparison before are put back under
    # the claims found again (v1.254.0), before the search, which then has
    # no need to look for a claim a person already found.
    if _carry_readings(parent, pending, same, carried):
        _merge(parent)
    # Searched again (v1.253.0): a claim no recording gave a row for is
    # searched for in the recordings read, by its words and by other words
    # for the same thing, and what the search finds is read once more,
    # before the page may say Not found.
    parent.stage = "Searching again for the claims nothing was found for"
    parent.save(update_fields=["stage"])
    usage = {"input_tokens": 0, "output_tokens": 0}
    began = time.monotonic()
    searched_drops: dict = {}

    def drop_searched(why: str) -> None:
        searched_drops[why] = searched_drops.get(why, 0) + 1

    read_children = list(
        parent.children.filter(state=DONE)
        .order_by("created")
        .select_related("recording", "recording__transcript")
    )
    records: dict = {}

    def against_of(child: Comparison) -> dict:
        if child.pk not in records:
            records[child.pk] = _record_for(child)
        return records[child.pk]

    found: dict = {}
    searched = {"claims": 0, "hits": 0, "read": 0, "found": 0, "calls": 0, "unread": 0}
    try:
        found, searched = claims_of.search_again(
            parent.claims,
            parent.findings,
            [child.recording for child in read_children],
            {str(child.recording_id): child for child in read_children},
            against_of,
            ground.text,
            cap,
            usage,
            drop_searched,
        )
    except DatabaseError:
        # A search that fails changes nothing: the claims stand as read.
        log.warning("comparison %s: the claims could not be searched again", parent.pk)
    if not Comparison.objects.filter(pk=parent.pk).exists():
        return
    for child, new in found.items():
        child.findings = sorted(
            [*child.findings, *new],
            key=lambda one: (one["page"], one["n"], one["at"] or 0),
        )
        child.save(update_fields=["findings"])
    if searched["calls"]:
        _audit(
            parent,
            templates_line,
            usage,
            began,
            "ok",
            calls=searched["calls"],
            reading="search",
            claims=searched["claims"],
            found=searched["found"],
        )
    # The claims now say what each was searched for by.
    parent.save(update_fields=["claims"])
    if found:
        _merge(parent)
    # The last reading: the claims a recording spoke against, every
    # recording's lines together.
    parent.stage = "Reading the claims a recording spoke against"
    parent.save(update_fields=["stage"])
    usage = {"input_tokens": 0, "output_tokens": 0}
    began = time.monotonic()
    aside, together = claims_of.read_together(
        parent.claims, parent.findings, ground.text, cap, usage
    )
    if together["calls"]:
        _audit(
            parent,
            templates_line,
            usage,
            began,
            "ok",
            calls=together["calls"],
            reading="together",
            claims=together["claims"],
            set_aside=together["aside"],
        )
    children = list(parent.children.all())
    for child in children:
        changed = False
        for one in child.findings:
            why = aside.get(f"{child.pk}:{one['id']}")
            if why:
                one["aside"] = why
                changed = True
        if changed:
            child.save(update_fields=["findings"])
    if not Comparison.objects.filter(pk=parent.pk).exists():
        return
    _merge(parent)
    parent.together = {**together, "left": read["left"], "searched": searched}
    parent.cameras_used = [
        _recording_words(child.recording)
        for child in parent.children.filter(state=DONE)
        .order_by("created")
        .select_related("recording")
    ]
    parent.cut_short = read["cut"] + sum(child.cut_short for child in children)
    parent.unreadable = read["unreadable"] + sum(child.unreadable for child in children)
    dropped: dict = dict(searched_drops)
    for child in children:
        for why, count in (child.dropped or {}).items():
            dropped[why] = dropped.get(why, 0) + count
    parent.dropped = dropped
    parent.record_lines = sum(child.record_lines for child in children)
    # Done: what was carried is counted, and what found no claim is kept to
    # be listed, never dropped (v1.254.0).
    parent.carried = carried if pending else {}
    parent.stage = ""
    parent.state = DONE
    parent.reason_class = ""
    parent.written_at = timezone.now()
    parent.save()
    # The run's audit row counts the app's own marks, not a decision
    # carried onto a claim.
    counts = parent.counts(app=True)
    audit.write(
        audit.Category.CASES,
        "Comparison run",
        actor=parent.asked_by,
        affected_user=(
            document.case.owner
            if parent.asked_by is not None
            and document.case.owner_id != parent.asked_by.pk
            else None
        ),
        object_type="document",
        object_id=document.pk,
        object_label=document.title,
        whole_case=True,
        by_claim=True,
        recordings=len(recordings),
        left_out=len(everything) - len(recordings),
        read=asked,
        claims=len(parent.claims),
        findings=len(parent.findings),
        set_aside=together["aside"],
        searched=searched["claims"],
        found_by_search=searched["found"],
        decisions_carried=int(carried.get("kept") or 0),
        decisions_unmatched=sum(
            1 for one in carried.get("unmatched") or [] if one.get("decided")
        ),
        **{mark: counts.get(mark, 0) for mark in MARKS},
    )


# Carried across Compare again (Phase 13 chapter 9, v1.254.0) -------------------------


def lift(old: Comparison) -> dict:
    """What a person decided and found on a whole-case comparison, taken off
    it before Compare again replaces it: each claim that carries a decision
    or a reading a person made, and those readings. One that did not finish
    hands on what it was itself handed, untouched; one that finished also
    hands on what found no claim last time, to be tried again."""
    from core import claims as claims_of

    if not (old.case_id and old.by_claim):
        return {}
    kept = old.carried or {}
    if old.state != DONE:
        return kept.get("pending") or {}
    made: dict[str, list[dict]] = {}
    for one in old.findings:
        if one.get("by_hand") and one.get("at") is not None:
            made.setdefault(one.get("claim_id"), []).append(
                {
                    "recording_id": one.get("recording_id", ""),
                    "recording": one.get("recording", ""),
                    "at": one["at"],
                    "says": claims_of.SHOWS
                    if one.get("mark") == AGREES
                    else claims_of.OTHERWISE,
                    "why": one.get("why", ""),
                    "by": one["by_hand"],
                }
            )
    out: dict = {"claims": [], "readings": []}

    def hand_on(pk: str, claim: dict, decided, readings: list) -> None:
        out["claims"].append(
            {
                "id": pk,
                "page": claim.get("page"),
                "n": claim.get("n"),
                "claim": claim.get("claim", ""),
                "decided": decided,
            }
        )
        out["readings"].extend({**one, "claim": pk} for one in readings)

    for claim in old.claims:
        decided = claims_of.decision_of(claim)
        readings = made.get(claim["id"], [])
        if decided or readings:
            hand_on(claim["id"], claim, decided, readings)
    for entry in kept.get("unmatched") or []:
        hand_on(entry["id"], entry, entry.get("decided"), entry.get("readings") or [])
    return out if out["claims"] else {}


def _without(row: dict, key: str) -> dict:
    return {name: value for name, value in row.items() if name != key}


def _carry_decisions(parent: Comparison, pending: dict, same: dict) -> dict:
    """The decisions handed on, put on the claims just read. A claim found
    again in other words keeps the wording it was decided on: as `was`,
    which the page asks about, or as `worded`, which it only shows, where
    the words are nearly the same (the same paragraph, or the same words
    as last time; no "not", number or name changed). The likeness is
    always to the wording the decision was made on, so small changes
    cannot add up unseen. Returns the count so far and what found no
    claim."""
    from core import claims as claims_of

    by_id = {claim["id"]: claim for claim in parent.claims}
    out: dict = {
        "kept": 0,
        "changed": 0,
        "nearly": 0,
        "readings": 0,
        "unmatched": [],
    }
    for one in pending.get("claims") or []:
        to, changed = same.get(one["id"], ("", False))
        decided = one.get("decided")
        if not to:
            out["unmatched"].append(
                {
                    "id": uuid.uuid4().hex[:12],
                    "page": one.get("page"),
                    "n": one.get("n"),
                    "claim": one.get("claim", ""),
                    "decided": decided,
                    "readings": [
                        _without(reading, "claim")
                        for reading in pending.get("readings") or []
                        if reading.get("claim") == one["id"]
                    ],
                }
            )
            continue
        if not decided:
            continue
        kept = _without(_without(decided, "was"), "worded")
        now = by_id[to]
        # The wording the decision was made on, however often it has been
        # carried since.
        first = decided.get("was") or decided.get("worded") or one.get("claim", "")
        if decided.get("was"):
            # Asked about already and not yet answered: still asked.
            kept["was"] = first
            out["changed"] += 1
        elif changed or decided.get("worded"):
            vouched = not changed or (now.get("page"), now.get("n")) == (
                one.get("page"),
                one.get("n"),
            )
            if claims_of.same_words(first, now.get("claim")):
                pass  # Back in the words it was decided on.
            elif vouched and claims_of.nearly(first, now.get("claim")):
                kept["worded"] = first
                out["nearly"] += 1
            else:
                # Kept until a person says it is still right.
                kept["was"] = first
                out["changed"] += 1
        by_id[to]["decided"] = kept
        out["kept"] += 1
    return out


def _carry_readings(
    parent: Comparison, pending: dict, same: dict, carried: dict
) -> bool:
    """The readings a person made, put back under the claims found again:
    each on its recording at its moment, in the person's name. One whose
    recording was not read this time is kept with what found no claim; one
    the app itself now found at that moment is not added twice. Whether any
    was added."""
    readings = [
        one for one in pending.get("readings") or [] if same.get(one.get("claim"))
    ]
    if not readings:
        return False
    by_id = {claim["id"]: claim for claim in parent.claims}
    olds = {one["id"]: one for one in pending.get("claims") or []}
    children = {
        str(child.recording_id): child
        for child in parent.children.filter(state=DONE).select_related(
            "recording", "recording__transcript"
        )
    }
    added = False
    for one in readings:
        claim = by_id[same[one["claim"]][0]]
        child = children.get(str(one.get("recording_id")))
        if child is None:
            old = olds.get(one["claim"], {})
            carried["unmatched"].append(
                {
                    "id": uuid.uuid4().hex[:12],
                    "page": old.get("page"),
                    "n": old.get("n"),
                    "claim": old.get("claim", ""),
                    "decided": None,
                    "readings": [_without(one, "claim")],
                }
            )
            continue
        if _put_reading(
            child,
            claim,
            one.get("at"),
            one.get("says"),
            by=one.get("by", ""),
            why=one.get("why", ""),
            once=True,
        ):
            carried["readings"] += 1
            added = True
    return added


def _ask_child(
    child: Comparison, claim_list: list[dict], ground, template, templates_line, cap
) -> None:
    """One recording asked about the claims: a run of its own, with its own
    audit rows, that fails alone."""
    from core import claims as claims_of

    document = child.document
    started = time.monotonic()
    child.state = RUNNING
    child.stage = "Reading the record"
    child.template_version = template.version
    child.ground_rules_version = ground.version
    child.expectation = expectation.started(child.expectation)
    child.save(
        update_fields=[
            "state",
            "stage",
            "template_version",
            "ground_rules_version",
            "expectation",
        ]
    )
    usage: dict = {"input_tokens": 0, "output_tokens": 0}
    try:
        can, why = possible(document, child.recording)
        if not can:
            raise engine.Problem(engine.ERROR, why or "the comparison cannot run")
        against = _record_for(child)
        if not against["record"].strip():
            raise engine.Problem(engine.ERROR, "nothing to compare against")
        dropped: dict = {}

        def drop(why: str) -> None:
            dropped[why] = dropped.get(why, 0) + 1

        got = claims_of.ask_recording(
            child, claim_list, against, ground.text, template.text, cap, usage, drop
        )
        if not Comparison.objects.filter(pk=child.pk).exists():
            return
        second_look = got["second_look"]
        child.findings = got["rows"]
        child.windows = 1
        child.cut_short = got["cut"]
        child.unreadable = got["unreadable"]
        child.dropped = dropped
        child.second_look = second_look
        child.model = got["model"]
        child.cameras_used = against["cameras"]
        child.record_lines = against["lines"]
        child.stage = ""
        child.state = DONE
        child.reason_class = ""
        child.written_at = timezone.now()
        child.save()
        _audit(
            child,
            templates_line,
            usage,
            started,
            "ok",
            calls=got["calls"],
            reading="recording",
            checked=second_look["rows"],
            moved=second_look["moved"],
            **expectation.for_audit(child.expectation),
        )
        counts = child.counts()
        audit.write(
            audit.Category.CASES,
            "Comparison run",
            actor=child.asked_by,
            affected_user=(
                document.case.owner
                if child.asked_by is not None
                and document.case.owner_id != child.asked_by.pk
                else None
            ),
            object_type="document",
            object_id=document.pk,
            object_label=document.title,
            windows=1,
            findings=len(got["rows"]),
            unreadable=got["unreadable"],
            dropped=sum(dropped.values()),
            **{mark: counts.get(mark, 0) for mark in MARKS},
        )
    except engine.Problem as problem:
        if not Comparison.objects.filter(pk=child.pk).exists():
            return
        child.state = FAILED
        child.stage = ""
        child.reason_class = (
            assistant.THOUGHT_AWAY
            if isinstance(problem, assistant.ThoughtItAway)
            else problem.reason
        )
        child.save(update_fields=["state", "stage", "reason_class"])
        _audit(
            child,
            templates_line,
            usage,
            started,
            problem.reason,
            reason=problem.reason,
            reading="recording",
            **expectation.for_audit(child.expectation),
        )


def _recording_words(recording) -> str:
    return str((recording.stamp or {}).get("camera") or recording.title)


def _line_for_page(line: dict, start) -> dict:
    """One of the record's lines as the page draws it under a row: the time
    (on the case's clock when the recording has one), who, and the words."""
    from core import case_chronology, exports

    text = _LINE_LEAD.sub("", str(line.get("text") or "")).strip()
    who = ""
    found = _LINE_WHO.match(text)
    if found:
        who, text = found.group(1).strip(), found.group(2).strip()
    at = float(line.get("at") or 0)
    return {
        "at": at,
        "clock": (
            case_chronology.hms(start + at) if start is not None else exports.clock(at)
        ),
        "who": who,
        "text": text,
    }


def _merge(parent: Comparison) -> None:
    """The children's findings as one list on the parent: each id the
    child's and the finding's joined, the recording named, the moment as
    the case's clock has it, in day and time order with the recordings' own
    order inside a moment; a Not on camera finding first on its recording.
    By claim (v1.249.0) the claims are then joined to the rows, one row per
    claim."""
    from core import case_chronology, exports

    rows = []
    children = list(
        parent.children.filter(state=DONE)
        .order_by("created")
        .select_related("recording")
    )
    for child in children:
        recording = child.recording
        name = _recording_words(recording)
        date, start, how = case_chronology.clock_of(recording)
        for one in child.findings:
            at = one.get("at")
            # The key: the day, the moment on the case's clock, then the
            # recording; a finding with no moment sorts at its recording's
            # start, before its timed ones.
            day = date or dt.date.max
            if at is None:
                key = (day, start or 0.0, -1, name)
                clock = ""
            elif date is not None and start is not None:
                key = (day, start + float(at), 0, name)
                clock = (
                    f"{case_chronology.day_words(date)} "
                    f"{case_chronology.hms(start + float(at))}"
                )
            elif date is not None:
                key = (day, float(at), 0, name)
                clock = (
                    f"{case_chronology.day_words(date)} · "
                    f"{exports.clock(float(at))} into {name}"
                )
            else:
                key = (day, float(at), 0, name)
                clock = f"{exports.clock(float(at))} into {name}"
            merged = {
                **one,
                "id": f"{child.pk}:{one['id']}",
                "recording": name,
                "recording_id": str(recording.pk),
                "child": str(child.pk),
                "clock_words": clock,
            }
            if "lines" in one:
                merged["lines"] = [
                    {**_line_for_page(line, start), "raw": line.get("text", "")}
                    for line in one["lines"]
                ]
            rows.append((key, merged))
    rows.sort(key=lambda row: row[0])
    # A comparison made before v1.253.0 is joined as it was then: said
    # before the rows change, by the mark its claims carry.
    old = parent.old_marks()
    parent.findings = [{**row[1], "order": order} for order, row in enumerate(rows)]
    if not parent.by_claim:
        parent.save(update_fields=["findings"])
        return
    from core import claims as claims_of

    parent.claims = claims_of.join(
        parent.claims,
        parent.findings,
        [
            {"id": str(child.recording_id), "name": _recording_words(child.recording)}
            for child in children
        ],
        old=old,
    )
    parent.save(update_fields=["findings", "claims"])


def _resolve(parent: Comparison, finding_id: str):
    """A merged finding's child comparison and its own id there."""
    child_id, _, own = str(finding_id).partition(":")
    if not own:
        return None, ""
    try:
        uuid.UUID(child_id)
    except ValueError:
        return None, ""
    child = parent.children.filter(pk=child_id).first()
    return child, own


def not_yet_compared(parent: Comparison) -> int:
    """Recordings with a transcript the case run has not read: landed since."""
    if not parent.case_id:
        return 0
    read = set(parent.children.values_list("recording_id", flat=True))
    # By claim (v1.249.0) a run may have been narrowed to some days: a
    # recording of a day it left out did not land since.
    return sum(
        1 for one in _in_scope(parent, _readable(parent.case)) if one.pk not in read
    )


def sitting_read_words(comparison: Comparison) -> str:
    """ "everything said on 12 cameras and what 7 of them showed" (Phase 8
    chapter 9), for the state line and the Word export."""
    from core import sitting

    count = len(comparison.cameras_used)
    alone = list(comparison.cameras_words_alone)
    return sitting.read_words(count, count - len(alone), alone)


def _audit(
    comparison, templates, usage, started, outcome, *, reason="", **more
) -> None:
    document = comparison.document
    actor = comparison.asked_by
    audit.write(
        audit.Category.LLM,
        "AI assistant call",
        actor=actor,
        outcome=audit.Outcome.SUCCESS if outcome == "ok" else audit.Outcome.FAILURE,
        reason_class=reason,
        affected_user=(
            document.case.owner
            if actor is not None and document.case.owner_id != actor.pk
            else None
        ),
        object_type="document",
        object_id=document.pk,
        object_label=document.title,
        feature=FEATURE,
        model=comparison.model or engine.model_name(),
        endpoint_host=urlparse(engine.address()).hostname or "",
        templates=templates,
        window_source=engine.window_source(),
        input_tokens=usage.get("input_tokens", 0),
        output_tokens=usage.get("output_tokens", 0),
        duration_seconds=round(time.monotonic() - started, 1),
        **more,
    )


# The page -----------------------------------------------------------------------------


def _unshown_words(counts: dict) -> str:
    """ "2 officer says so, 3 not found"; "5 not on camera" for a comparison
    made before v1.253.0, which keeps its mark."""
    if NOT_ON_CAMERA in counts:
        return f"{counts[NOT_ON_CAMERA]} not on camera"
    return (
        f"{counts.get(OFFICER_SAYS, 0)} officer says so, "
        f"{counts.get(NOT_FOUND, 0)} not found"
    )


def counts_words(counts: dict) -> str:
    """ "31 findings: 12 agree, 6 differ, 3 officer says so, 6 not found, 4
    not in the report"."""
    total = sum(counts.values())
    return (
        f"{total} finding{'' if total == 1 else 's'}: "
        f"{counts.get(AGREES, 0)} agree, {counts.get(DIFFERS, 0)} differ, "
        f"{_unshown_words(counts)}, "
        f"{counts.get(NOT_IN_REPORT, 0)} not in the report"
    )


def claims_words(counts: dict) -> str:
    """ "9 claims: 4 agree, 2 differ, 1 officer says so, 2 not found"
    (v1.249.0; the last two were one mark until v1.253.0)."""
    total = sum(count for mark, count in counts.items() if mark != NOT_IN_REPORT)
    return (
        f"{total} claim{'' if total == 1 else 's'}: "
        f"{counts.get(AGREES, 0)} agree, {counts.get(DIFFERS, 0)} differ, "
        f"{_unshown_words(counts)}"
    )


def by_claim_words(comparison: Comparison, document: Document) -> str:
    """The state line of a whole-case comparison read by claim (v1.249.0):
    what was read, what the last reading did, and when."""
    read = len(comparison.cameras_used)
    claims = len(comparison.claims)
    words = (
        f"{document.pages} page{'' if document.pages == 1 else 's'}; "
        f"{claims} claim{'' if claims == 1 else 's'} read from the report, each "
        f"asked of {read} recording{'' if read == 1 else 's'}"
    )
    look = comparison.together or {}
    searched = look.get("searched") or {}
    sought = int(searched.get("claims") or 0)
    if sought:
        words += (
            f"; {sought} claim{'' if sought == 1 else 's'} with nothing found "
            f"searched for again by {'its' if sought == 1 else 'their'} words"
        )
        got = int(searched.get("found") or 0)
        if got:
            words += f", {got} reading{'' if got == 1 else 's'} found that way"
    again = int(look.get("claims") or 0)
    if again:
        words += (
            f"; {again} claim{'' if again == 1 else 's'} read again with every "
            "recording's lines together"
        )
        aside = int(look.get("aside") or 0)
        if aside:
            words += (
                f", {aside} reading{'' if aside == 1 else 's'} set aside as "
                "another moment or another person"
            )
        apart = int(look.get("apart") or 0)
        if apart:
            words += f"; {apart} left standing where the two readings differed"
    left = int(look.get("left") or 0)
    if left:
        words += (
            f"; the report gave {left} more claim{'' if left == 1 else 's'} than "
            "one comparison keeps"
        )
    if comparison.written_at:
        words += f"; written at {timezone.localtime(comparison.written_at):%H:%M}"
    if comparison.cut_short:
        words += (
            f"; {comparison.cut_short} answer"
            f"{'' if comparison.cut_short == 1 else 's'} cut short, "
            "raise the Comparison answer cap"
        )
    unread = int(comparison.unreadable or 0)
    if unread:
        words += f"; {unread} answer{'' if unread == 1 else 's'} could not be read"
    return words


def scope_json(comparison: Comparison | None, case) -> dict:
    """Which recordings a whole-case comparison reads, for the page: the
    case's days with how many recordings each holds and whether it was read,
    and the words when the run was narrowed."""
    recordings = _readable(case)
    by_day: dict[str, int] = {}
    for one in recordings:
        key = day_key(one)
        by_day[key] = by_day.get(key, 0) + 1
    scope = (comparison.scope or {}) if comparison is not None else {}
    narrowed = bool(scope.get("narrowed")) and comparison.by_claim
    if narrowed:
        on = {day_key(one) for one in _in_scope(comparison, recordings)}
    else:
        on = set(by_day)
    words = ""
    if narrowed and comparison.state == DONE:
        inside = sum(count for key, count in by_day.items() if key in on)
        left = len(recordings) - inside
        named = [
            key
            for key in sorted(on)
            if key != NO_DAY
            and (scope.get("by") != "report" or key in scope.get("report_days", []))
        ]
        days = " and ".join(day_words(key).split(" ", 1)[1] for key in named)
        if scope.get("by") == "report":
            which = (
                f"those of {days}, the day{'' if len(named) == 1 else 's'} the "
                "report writes"
            )
        else:
            which = f"those of {days}" if days else "those with no day on the clock"
        words = (
            f"read on {inside} of {len(recordings)} recordings: {which}; "
            f"{left} from other days left out"
        )
    return {
        "narrowed": narrowed,
        "by": scope.get("by", "") if narrowed else "",
        "words": words,
        "can_change": len(by_day) > 1,
        "days": [
            {
                "key": key,
                "words": day_words(key),
                "count": by_day[key],
                "on": key in on,
            }
            for key in sorted(by_day, key=lambda key: (key == NO_DAY, key))
        ],
    }


# A row's part in its claim, as the page says it (v1.249.0).
STATE_WORDS = {
    "shows": "Shows it",
    "otherwise": "Says otherwise",
    "officer": "An officer says so",
    "aside": "Set aside",
}


def dropped_words(comparison: Comparison) -> str:
    """ "; 1 answer could not be read; 5 findings dropped: paragraph not
    found 3, no time on the clock 2", or nothing."""
    words = ""
    unread = int(comparison.unreadable or 0)
    if unread:
        words += f"; {unread} answer{'' if unread == 1 else 's'} could not be read"
    dropped = comparison.dropped or {}
    total = sum(dropped.values())
    if total:
        by_reason = ", ".join(
            f"{why} {count}"
            for why, count in sorted(dropped.items(), key=lambda one: (-one[1], one[0]))
        )
        words += f"; {total} finding{'' if total == 1 else 's'} dropped: {by_reason}"
    return words


def second_look_words(comparison: Comparison) -> str:
    """ "; 6 findings checked against the record's lines, 4 moved to not on
    camera, 1 dropped; 1 left as written where the two checks differed", or
    nothing for a comparison written before the check (v1.104.0)."""
    look = comparison.second_look or {}
    rows = int(look.get("rows") or 0)
    if not rows:
        return ""
    unread = int(look.get("unread") or 0)
    if unread >= rows:
        return "; the findings could not be checked against the record's lines"
    words = (
        f"; {rows} finding{'' if rows == 1 else 's'} checked against the record's lines"
    )
    if look.get("moved"):
        # "not on camera" for a comparison made before v1.253.0.
        where = (
            "not on camera"
            if comparison.old_marks()
            else "officer says so or not found"
        )
        words += f", {look['moved']} moved to {where}"
    if look.get("small"):
        words += f", {look['small']} taken as agreeing but for a small difference"
    if look.get("dropped"):
        words += f", {look['dropped']} dropped"
    if look.get("apart"):
        words += f"; {look['apart']} left as written where the two checks differed"
    if unread:
        words += f"; {unread} could not be checked"
    return words


def stale_words(comparison: Comparison) -> str:
    if comparison.state == DONE and comparison.case_id:
        left = not_yet_compared(comparison)
        return (
            f"{left} recording{'' if left == 1 else 's'} landed since and "
            "not yet compared"
            if left
            else ""
        )
    if comparison.state != DONE or not comparison.incident_id:
        return ""
    from core.incident_assistant import cameras_signature, events_signature

    incident = comparison.incident
    if comparison.events_signature != events_signature(incident):
        return "the chronology changed since"
    if comparison.cameras_signature != cameras_signature(incident):
        return "the cameras changed since"
    from core import camera_paths

    # v1.235.0: the comparison reads each camera's own file beside the record.
    if camera_paths.paths_changed_since(
        incident, comparison.paths_signature, comparison.written_at
    ):
        return "a camera's path file changed since"
    return ""


def clock_words(comparison: Comparison, at) -> str:
    if at is None:
        return ""
    if comparison.incident_id:
        return incidents.time_of_day(comparison.incident, float(at))
    return prompts.clock(float(at)).strip("[]")


def as_json(
    comparison: Comparison | None, document: Document, home, *, light: bool = False
) -> dict:
    """The comparison as the page draws it; `light` for the shelf, which
    needs the counts and the words and not the days of the case."""
    can, why = possible(document, home)
    base = {
        "on": on(),
        "possible": can,
        "why": why,
        "document": document.title,
        "document_url": document.url(),
        "compare_url": reverse(
            "document-compare", args=[document.case_id, document.pk]
        ),
        "act_url": reverse(
            "document-comparison-act", args=[document.case_id, document.pk]
        ),
        "home": (
            "incident"
            if isinstance(home, incidents.Incident)
            else ("case" if _is_case(home) else "recording")
        ),
        "home_id": str(home.pk),
        "against_words": against_words(home),
        "page_url": page_url(document, home),
        "can_make_note": True,
        "marks": [
            {"key": mark, "words": MARK_WORDS[mark]}
            for mark in (comparison.marks() if comparison is not None else MARKS)
        ],
    }
    if _is_case(home) and not light:
        base["scope"] = scope_json(None, home)
    if comparison is None:
        return {
            **base,
            "state": "",
            "words": "",
            "findings": [],
            "counts": {},
            "busy": False,
        }
    if comparison.state == QUEUED:
        words = "Waiting for the engine..."
    elif comparison.state == RUNNING:
        words = comparison.stage or "Reading..."
    elif comparison.state == DONE and comparison.case_id and comparison.by_claim:
        words = by_claim_words(comparison, document)
    elif comparison.state == DONE and comparison.case_id:
        counts = comparison.counts()
        when = (
            timezone.localtime(comparison.written_at).strftime("%H:%M")
            if comparison.written_at
            else ""
        )
        read = len(comparison.cameras_used)
        words = (
            f"{document.pages} pages against {read} "
            f"{'recording' if read == 1 else 'recordings'}, read one at a time; "
            + counts_words(counts)
            + (f"; written at {when}" if when else "")
            + (
                f"; {comparison.cut_short} answer"
                f"{'' if comparison.cut_short == 1 else 's'} cut short, "
                "raise the Comparison answer cap"
                if comparison.cut_short
                else ""
            )
        )
    elif comparison.state == FAILED:
        words = assistant.what_to_say(comparison.reason_class)
    else:
        counts = comparison.counts()
        when = (
            timezone.localtime(comparison.written_at).strftime("%H:%M")
            if comparison.written_at
            else ""
        )
        cut = comparison.cut_short
        words = (
            f"{document.pages} pages against "
            + (
                sitting_read_words(comparison)
                if comparison.incident_id
                else f"{len(comparison.cameras_used)} "
                f"{'camera' if len(comparison.cameras_used) == 1 else 'cameras'}"
            )
            + "; "
            + counts_words(counts)
            + (f"; written at {when}" if when else "")
            + (
                f"; {cut} answer{'' if cut == 1 else 's'} cut short, "
                "raise the Comparison answer cap"
                if cut
                else ""
            )
            + (
                "; the report was too long to check for what it leaves out"
                if comparison.left_out_check
                else ""
            )
            + dropped_words(comparison)
            + second_look_words(comparison)
        )
    joined = bool(comparison.case_id and comparison.by_claim)
    from core import claims as claims_of

    if joined:
        done = comparison.state == DONE
        rows_of: dict[str, list[dict]] = {}
        if done and not light:
            for row in comparison.findings:
                rows_of.setdefault(row.get("claim_id"), []).append(row)
        read = len(comparison.cameras_used)
        base = {
            **base,
            "by_claim": True,
            # Search for it (v1.253.0), on a claim nothing was found for.
            "look_url": reverse(
                "document-comparison-look", args=[document.case_id, document.pk]
            ),
            "scope": {} if light else scope_json(comparison, home),
            "recordings": list(comparison.cameras_used),
            # The recordings read, in the squares' order (v1.254.0): a
            # square pressed plays or searches its own recording.
            "recording_ids": (
                [
                    str(pk)
                    for pk in comparison.children.filter(state=DONE)
                    .order_by("created")
                    .values_list("recording_id", flat=True)
                ]
                if done and not light
                else []
            ),
            "decide_marks": [
                {"key": mark, "words": MARK_WORDS[mark]}
                for mark in decide_marks(comparison)
            ],
            "decisions": decisions_json(comparison) if done else {},
            "carried": carried_json(comparison) if done and not light else {},
            "claims": [
                {
                    **one,
                    "mark_words": MARK_WORDS.get(one.get("mark", ""), ""),
                    "app_mark": claims_of.app_mark(one),
                    "app_mark_words": MARK_WORDS.get(claims_of.app_mark(one), ""),
                    "decided": decided_json(one),
                    "why_said": (
                        {}
                        if light
                        else claims_of.why_of(one, rows_of.get(one["id"], []), read)
                    ),
                    "paragraph_url": (
                        f"{document.url()}?page={one['page']}&para={one['n']}"
                    ),
                }
                for one in comparison.claims
                if one.get("mark")
            ]
            if done
            else [],
        }
    return {
        **base,
        "id": str(comparison.pk),
        "state": comparison.state,
        "busy": comparison.state in (QUEUED, RUNNING),
        "words": words,
        "stale": stale_words(comparison),
        "counts": comparison.counts() if comparison.state == DONE else {},
        "export_url": reverse(
            "document-comparison-export", args=[document.case_id, document.pk]
        )
        + f"?{base['home']}={home.pk}",
        "findings": [
            {
                **one,
                "mark_words": MARK_WORDS.get(one["mark"], one["mark"]),
                "clock": (
                    one.get("clock_words", "")
                    if comparison.case_id
                    else clock_words(comparison, one.get("at"))
                ),
                "paragraph_url": (
                    f"{document.url()}?page={one['page']}&para={one['n']}"
                    if one.get("page")
                    else ""
                ),
                # What a row that agrees is apart from the claim on.
                "apart_said": claims_of.apart_of(one),
                **(
                    {
                        "state": claims_of.state_of(one),
                        "state_words": STATE_WORDS[claims_of.state_of(one)],
                        "aside_why": claims_of.aside_of(one),
                        "aside_words": claims_of.ASIDE_WORDS.get(
                            claims_of.aside_of(one), ""
                        ),
                    }
                    if joined
                    else {}
                ),
            }
            for one in comparison.findings
        ]
        if comparison.state == DONE
        else [],
    }


def _when(stamp) -> dt.datetime | None:
    """A decision's moment, as it was written on the claim."""
    try:
        when = dt.datetime.fromisoformat(str(stamp or ""))
    except ValueError:
        return None
    return timezone.localtime(when) if timezone.is_aware(when) else when


def decided_json(claim: dict) -> dict | None:
    """A person's decision on a claim, for the page and for Word (Phase 13
    chapter 9, v1.254.0): the mark, who and when, their words, whether it
    is otherwise than the app's mark, whether the app's mark has moved since
    it was made, and the wording it was made on where Compare again read the
    claim in other words."""
    from core import claims as claims_of

    decided = claims_of.decision_of(claim)
    if decided is None:
        return None
    app = claims_of.app_mark(claim)
    then = decided.get("app") or app
    when = _when(decided.get("at"))
    return {
        "as": decided["as"],
        "as_words": MARK_WORDS[decided["as"]],
        "by": decided.get("by", ""),
        "day": f"{when.day} {when:%b}" if when else "",
        "when": f"{when.day} {when:%B %Y}" if when else "",
        "why": decided.get("why", ""),
        "otherwise": decided["as"] != app,
        "moved": then != app,
        "then_words": MARK_WORDS.get(then, ""),
        "was": decided.get("was", ""),
        # Decided on nearly the same words: shown, not asked about.
        "worded": decided.get("worded", ""),
    }


def decisions_json(comparison: Comparison) -> dict:
    """How far a person has got: the claims decided, of those not dismissed,
    how many otherwise than the app, and how many to look at again."""
    out = {"of": 0, "decided": 0, "otherwise": 0, "again": 0}
    for one in comparison.claims:
        if one.get("dismissed") or not one.get("mark"):
            continue
        out["of"] += 1
        told = decided_json(one)
        if told is None:
            continue
        out["decided"] += 1
        out["otherwise"] += 1 if told["otherwise"] else 0
        out["again"] += 1 if (told["moved"] or told["was"]) else 0
    return out


def carried_json(comparison: Comparison) -> dict:
    """What Compare again carried over from the comparison before, and what
    found no claim to rest on, each to be read and dropped by a person."""
    from core import claims as claims_of
    from core import exports

    kept = comparison.carried or {}
    unmatched = []
    for entry in kept.get("unmatched") or []:
        decided = decided_json({"decided": entry.get("decided"), "mark": ""})
        unmatched.append(
            {
                "id": entry.get("id", ""),
                "page": entry.get("page"),
                "n": entry.get("n"),
                "claim": entry.get("claim", ""),
                "decided": decided,
                "readings": [
                    {
                        "recording": one.get("recording", ""),
                        "clock": exports.clock(float(one.get("at") or 0)),
                        "says_words": (
                            "shows it"
                            if one.get("says") == claims_of.SHOWS
                            else "says otherwise"
                        ),
                        "by": one.get("by", ""),
                    }
                    for one in entry.get("readings") or []
                ],
            }
        )
    return {
        "kept": int(kept.get("kept") or 0),
        "changed": int(kept.get("changed") or 0),
        "nearly": int(kept.get("nearly") or 0),
        "readings": int(kept.get("readings") or 0),
        "unmatched": unmatched,
    }


# The shelf and the Comparison page (Phase 12 chapter 11, v1.213.0) -------------------


def against_key(home) -> str:
    """ "case", "incident:<id>" or "recording:<id>", as the page's address says it."""
    if _is_case(home):
        return "case"
    kind = "incident" if isinstance(home, incidents.Incident) else "recording"
    return f"{kind}:{home.pk}"


def against_words(home) -> str:
    """ "the case", the incident's name or the camera's title."""
    if _is_case(home):
        return "the case"
    if isinstance(home, incidents.Incident):
        return home.name
    return home.title or home.original_filename


def page_url(document: Document, home) -> str:
    return (
        reverse("document-comparison-page", args=[document.case_id, document.pk])
        + f"?against={against_key(home)}"
    )


def home_from_key(case, key: str):
    """The record a key names, checked to be the case's; None for a key that
    names nothing of the case."""
    key = (key or "").strip()
    if key in ("", "case"):
        return case
    kind, _, pk = key.partition(":")
    if kind == "incident":
        return incidents.Incident.objects.filter(pk=pk, case=case).first()
    if kind == "recording":
        from core.recordings import Recording

        return Recording.objects.filter(pk=pk, case=case).first()
    return None


def _bar(counts: dict) -> list[dict]:
    """The four-colour bar's parts, as percentages that sum to 100."""
    total = sum(counts.values()) or 0
    if not total:
        return []
    return [
        {
            "key": mark,
            "words": MARK_WORDS[mark],
            "n": counts.get(mark, 0),
            "pct": round(100 * counts.get(mark, 0) / total, 1),
        }
        for mark in MARK_WORDS
        if counts.get(mark, 0)
    ]


def shelf_row(comparison: Comparison, document: Document) -> dict:
    """One comparison as the shelf lists it under its report."""
    home = comparison.home()
    told = as_json(comparison, document, home, light=True)
    counts = told.get("counts") or {}
    total = sum(counts.values())
    written = (
        timezone.localtime(comparison.written_at) if comparison.written_at else None
    )
    when = f"{written.day} {written:%b %H:%M}" if written else ""
    by_claim = bool(comparison.case_id and comparison.by_claim)
    if comparison.state == DONE and by_claim:
        words = claims_words(counts)
    elif comparison.state == DONE:
        words = counts_words(counts)
    elif comparison.state == FAILED:
        words = "did not finish"
    else:
        words = "running"
    return {
        "id": str(comparison.pk),
        "against": against_key(home),
        "against_words": against_words(home),
        "kind": told["home"],
        "state": comparison.state,
        "busy": told["busy"],
        "words": words,
        "when": when,
        "stale": told.get("stale") or "",
        "counts": counts,
        "total": total,
        "unit": "claim" if by_claim else "finding",
        "bar": _bar(counts),
        "url": page_url(document, home),
        "export_url": told.get("export_url", "") if comparison.state == DONE else "",
    }


def shelf_rows(document: Document) -> list[dict]:
    """Every comparison of a report (the parents alone, a case row's children
    being its own), the case first, then by the record's name."""
    rows = [
        shelf_row(one, document)
        for one in document.comparisons.filter(parent__isnull=True).select_related(
            "incident", "recording", "case"
        )
    ]
    rows.sort(key=lambda one: (one["kind"] != "case", one["against_words"].lower()))
    return rows


def targets_of(document: Document) -> list[dict]:
    """The records a report could be read against (Compare against), each
    with whether it can run and why not, and whether a comparison already
    exists: the case, the case's incidents, the case's cameras with a
    transcript."""
    case = document.case
    done = {
        against_key(one.home())
        for one in document.comparisons.filter(parent__isnull=True)
    }
    out = []

    def one(home, kind):
        can, why = possible(document, home)
        return {
            "key": against_key(home),
            "kind": kind,
            "name": against_words(home),
            "possible": can,
            "why": why,
            "exists": against_key(home) in done,
            "url": page_url(document, home),
            "first": False,
        }

    out.append(one(case, "case"))
    if incidents.on():
        for incident in case.incidents.order_by("created"):
            out.append(one(incident, "incident"))
    for recording in case.recordings.select_related("transcript").order_by(
        "created", "title"
    ):
        if getattr(recording, "transcript", None) is None:
            continue
        out.append(one(recording, "recording"))
    # The about is offered first (the chapter's principle): it moves up under
    # the case and wears a mark.
    about = {against_key(document.incident)} if document.incident_id else set()
    if document.recording_id:
        about.add(against_key(document.recording))
    for row in out:
        row["first"] = row["key"] in about
    out.sort(key=lambda row: (row["kind"] != "case", not row["first"]))
    return out


def against_rows(home) -> list[Comparison]:
    """The comparisons against an incident or a recording (the parents
    alone), newest first, each with its document."""
    field = "incident" if isinstance(home, incidents.Incident) else "recording"
    return list(
        Comparison.objects.filter(**{field: home}, parent__isnull=True)
        .select_related("document")
        .order_by("-created")
    )


def details_line(home, *, about=None, comparisons=None) -> dict:
    """The Reports line on an incident's or a recording's Details (Phase 12
    chapter 11): the comparisons against it with their counts and stale
    words, the documents about it, and the doors to the shelf. A page that
    has the lists already hands them in."""
    from core import documents as docs

    is_incident = isinstance(home, incidents.Incident)
    if comparisons is None:
        comparisons = against_rows(home)
    if about is None:
        about = docs.for_incident(home) if is_incident else docs.for_recording(home)
    compared = []
    for one in comparisons:
        row = shelf_row(one, one.document)
        row["title"] = one.document.title
        compared.append(row)
    shelf = reverse("case", args=[home.case_id]) + "?tab=documents"
    return {
        "on": on(),
        "compared": compared,
        "about": [docs.as_json(one) for one in about],
        "shelf_url": shelf,
        "compare_url": f"{shelf}&against={against_key(home)}",
        "words": "this incident" if is_incident else "this camera",
    }


# Marks on the findings ----------------------------------------------------------------


def _finding(comparison: Comparison, finding_id: str) -> dict | None:
    return next((one for one in comparison.findings if one["id"] == finding_id), None)


def _on_child(comparison: Comparison, finding_id: str, act):
    """An act on a case row's finding: done on the child's own, then merged."""
    child, own = _resolve(comparison, finding_id)
    if child is None:
        return None
    out = act(child, own)
    _merge(comparison)
    return out


def set_dismissed(comparison: Comparison, finding_id: str, dismissed: bool) -> bool:
    if comparison.case_id:
        return bool(
            _on_child(
                comparison,
                finding_id,
                lambda child, own: set_dismissed(child, own, dismissed),
            )
        )
    one = _finding(comparison, finding_id)
    if one is None:
        return False
    one["dismissed"] = dismissed
    comparison.save(update_fields=["findings"])
    return True


def set_note(comparison: Comparison, finding_id: str, note: str) -> bool:
    if comparison.case_id:
        return bool(
            _on_child(
                comparison, finding_id, lambda child, own: set_note(child, own, note)
            )
        )
    one = _finding(comparison, finding_id)
    if one is None:
        return False
    one["note"] = " ".join(str(note or "").split())[:2000]
    comparison.save(update_fields=["findings"])
    return True


def _claim(comparison: Comparison, claim_id: str) -> dict | None:
    return next((one for one in comparison.claims if one["id"] == claim_id), None)


def set_claim_dismissed(comparison: Comparison, claim_id: str, dismissed: bool) -> bool:
    """Dismiss a claim, or undo it (v1.249.0): the claim leaves the counts
    and stays on the page, struck through."""
    one = _claim(comparison, claim_id) if comparison.by_claim else None
    if one is None:
        return False
    one["dismissed"] = dismissed
    comparison.save(update_fields=["claims"])
    return True


def set_claim_note(comparison: Comparison, claim_id: str, note: str) -> bool:
    one = _claim(comparison, claim_id) if comparison.by_claim else None
    if one is None:
        return False
    one["note"] = " ".join(str(note or "").split())[:2000]
    comparison.save(update_fields=["claims"])
    return True


def decide_marks(comparison: Comparison) -> list[str]:
    """The marks a person may decide a claim to be: the comparison's own,
    less Not in the report, which no claim can be."""
    return [mark for mark in comparison.marks() if mark != NOT_IN_REPORT]


def decide_claim(
    comparison: Comparison, claim_id: str, mark: str, why: str, *, by
) -> bool:
    """A person's decision on a claim (Phase 13 chapter 9, v1.254.0): I
    agree (no mark given, or the app's own) or another mark, with a few
    words of their own, their name and the moment. The decision is the
    claim's mark from then on, the app's kept beside it. One decision a
    claim, the last person's; deciding again replaces it, which is also how
    a decision carried on changed words is said to be still right."""
    from core import claims as claims_of

    one = (
        _claim(comparison, claim_id)
        if comparison.by_claim and comparison.state == DONE
        else None
    )
    if one is None:
        return False
    app = claims_of.app_mark(one)
    mark = mark or app
    if mark not in decide_marks(comparison):
        return False
    one["decided"] = {
        "as": mark,
        "by": by.shown_name,
        "at": timezone.now().isoformat(timespec="seconds"),
        "why": " ".join(str(why or "").split())[: claims_of.DECISION_WHY_MOST],
        # The app's mark when it was decided, so the page can say when the
        # app's mark has moved since.
        "app": app,
    }
    _merge(comparison)
    return True


def undecide_claim(comparison: Comparison, claim_id: str) -> bool:
    """The decision is undone: the claim is the app's again."""
    one = _claim(comparison, claim_id) if comparison.by_claim else None
    if one is None:
        return False
    one.pop("decided", None)
    _merge(comparison)
    return True


def drop_carried(comparison: Comparison, entry_id: str) -> bool:
    """A decision or a reading that found no claim after Compare again is
    dropped by a person, once read."""
    kept = dict(comparison.carried or {})
    left = [one for one in kept.get("unmatched") or [] if one.get("id") != entry_id]
    if len(left) == len(kept.get("unmatched") or []):
        return False
    kept["unmatched"] = left
    comparison.carried = kept
    comparison.save(update_fields=["carried"])
    return True


def put_back(comparison: Comparison, finding_id: str) -> bool:
    """A reading that was set aside, by the last reading or by a person,
    counts again (v1.249.0): the claim's mark follows."""
    if not (comparison.case_id and comparison.by_claim):
        return False

    def act(child: Comparison, own: str) -> bool:
        one = _finding(child, own)
        if one is None:
            return False
        one["aside"] = ""
        one["dismissed"] = False
        one["put_back"] = True
        child.save(update_fields=["findings"])
        return True

    return bool(_on_child(comparison, finding_id, act))


def look_json(
    comparison: Comparison, claim_id: str, words, only: str = ""
) -> dict | None:
    """Search for it (v1.253.0): what the case's Search finds of the words
    in the recordings this comparison read, for a claim nothing was found
    for. The words are the person's, or the claim's own when none are
    given. Nothing is kept and nothing is asked of the engine. With `only`
    (v1.254.0) the search is of that one recording, for any claim: an empty
    square pressed."""
    from core import case_chronology, exports
    from core import claims as claims_of

    if not (comparison.case_id and comparison.by_claim) or comparison.state != DONE:
        return None
    claim = _claim(comparison, claim_id)
    if claim is None:
        return None
    children = list(
        comparison.children.filter(state=DONE)
        .order_by("created")
        .select_related("recording")
    )
    if only:
        children = [one for one in children if str(one.recording_id) == str(only)]
        if not children:
            return None
    starts = {
        str(child.recording_id): case_chronology.clock_of(child.recording)[1]
        for child in children
    }
    asked = claims_of.clean_words(words) or claims_of.look_words(claim)
    got = claims_of.find_hits([child.recording for child in children], asked)
    made = {
        (one.get("recording_id"), round(float(one.get("at") or 0)))
        for one in comparison.findings
        if one.get("claim_id") == claim_id and one.get("by_hand")
    }
    hits = []
    for hit in got["hits"]:
        start = starts.get(hit["recording_id"])
        hits.append(
            {
                "recording_id": hit["recording_id"],
                "recording": hit["recording"],
                "at": hit["at"],
                "clock": (
                    case_chronology.hms(start + hit["at"])
                    if start is not None
                    else exports.clock(hit["at"])
                ),
                "kind": hit["kind"],
                "kind_words": "Seen" if hit["kind"] == claims_of.SEEN else "Said",
                "who": hit["who"],
                "html": hit["html"],
                "close": hit["close"],
                "added": (hit["recording_id"], round(hit["at"])) in made,
            }
        )
    return {
        "claim": claim_id,
        "words": asked,
        "hits": hits,
        "more": got["more"],
        "recordings": len(children),
        "only": _recording_words(children[0].recording) if only else "",
    }


def _hit_words(recording, kind: str, at: float) -> str:
    """The line said or the thing seen at a hit, as a reading's why."""
    from core import claims as claims_of
    from core.assistant import DONE as MOMENT_DONE
    from core.assistant import Moment
    from core.jobs import Segment

    if kind == claims_of.SEEN:
        seen = (
            Moment.objects.filter(
                transcript__recording=recording,
                state=MOMENT_DONE,
                at__gte=at - 0.1,
                at__lte=at + 0.1,
            )
            .exclude(text="")
            .first()
        )
        return f"Camera: {seen.text}" if seen is not None else ""
    line = Segment.objects.filter(
        transcript__recording=recording, start__gte=at - 0.1, start__lte=at + 0.1
    ).first()
    if line is None:
        return ""
    words = line.english or line.text
    return f"{line.speaker}: {words}" if line.speaker else words


def add_reading(
    comparison: Comparison, claim_id: str, recording_id, at, says: str, kind: str, *, by
) -> bool:
    """A hit of Search for it made a reading by a person (v1.253.0): a row
    of that recording at that moment which shows the claim or says
    otherwise, carrying the person's name, with the record's lines beside
    it. The claim's mark follows. It is the person's own judgement, so the
    check does not read it; it is taken off again with `take_off`."""
    from core import claims as claims_of

    claim = _claim(comparison, claim_id) if comparison.by_claim else None
    if claim is None or says not in (claims_of.SHOWS, claims_of.OTHERWISE):
        return False
    try:
        at = round(float(at), 2)
        child = (
            comparison.children.filter(state=DONE, recording_id=recording_id)
            .select_related("recording", "recording__transcript")
            .first()
        )
    except (TypeError, ValueError, ValidationError):
        return False
    if child is None:
        return False
    length = float(child.recording.duration_seconds or 0)
    if at < 0 or (length and at > length + 1):
        return False
    if any(
        one.get("by_hand")
        and one.get("claim_id") == claim_id
        and abs(float(one.get("at") or 0) - at) < 1
        for one in child.findings
    ):
        return True
    _put_reading(child, claim, at, says, by=by.shown_name, kind=kind)
    _merge(comparison)
    return True


def _put_reading(
    child: Comparison,
    claim: dict,
    at,
    says: str,
    *,
    by: str,
    kind: str = "",
    why: str = "",
    once: bool = False,
) -> bool:
    """A reading a person made, written on its recording's own row: at the
    moment, with the record's lines beside it and the line itself as its
    why (or the why it carried across Compare again, v1.254.0). With `once`
    it is not written where the recording's own reading already says the
    same of the claim within a second of the moment. The caller merges."""
    from core import claims as claims_of

    try:
        at = round(float(at), 2)
    except (TypeError, ValueError):
        return False
    if says not in (claims_of.SHOWS, claims_of.OTHERWISE) or not by:
        return False
    mark = AGREES if says == claims_of.SHOWS else DIFFERS
    if once and any(
        one.get("claim_id") == claim["id"]
        and one.get("mark") == mark
        and one.get("at") is not None
        and abs(float(one["at"]) - at) < 1
        and claims_of.standing(one)
        for one in child.findings
    ):
        return False
    row = {
        "id": uuid.uuid4().hex[:12],
        "claim_id": claim["id"],
        "mark": mark,
        "page": claim["page"],
        "n": claim["n"],
        "paragraph": claim["paragraph"],
        "claim": claim["claim"],
        "ask": claim.get("ask", ""),
        "at": at,
        "basis": "",
        "kind": "",
        "apart": "",
        "officer_own": False,
        "why": "",
        "aside": "",
        "dismissed": False,
        "note": "",
        "note_id": "",
        "by_hand": by,
    }
    row["lines"] = claims_of._lines_at(child, _record_rows(_record_for(child)), row)
    why = why or _hit_words(child.recording, kind, at)
    if not why and row["lines"]:
        nearest = min(row["lines"], key=lambda line: abs(line["at"] - at))
        why = _LINE_LEAD.sub("", nearest["text"]).strip()
    row["why"] = " ".join(why.split())[:WHY_MOST]
    child.findings = sorted(
        [*child.findings, row],
        key=lambda one: (one["page"], one["n"], one["at"] or 0),
    )
    child.save(update_fields=["findings"])
    return True


def take_off(comparison: Comparison, finding_id: str) -> bool:
    """A reading a person made is taken off again (v1.253.0): the claim's
    mark follows. Only a reading made by a person can be taken off."""
    if not (comparison.case_id and comparison.by_claim):
        return False

    def act(child: Comparison, own: str) -> bool:
        one = _finding(child, own)
        if one is None or not one.get("by_hand"):
            return False
        child.findings = [row for row in child.findings if row["id"] != own]
        child.save(update_fields=["findings"])
        return True

    return bool(_on_child(comparison, finding_id, act))


def make_note(comparison: Comparison, finding_id: str, *, at=None, by, request=None):
    """Make it a note (Phase 10 chapter 4, v1.168.0): the claim becomes a note
    on the recording at the moment, in the person's name, saying it came
    from the report, page and paragraph; on an incident the note goes on
    the camera running at the moment, the one with a line being spoken
    first. The chronology shows it as a note event resting on the paragraph."""
    if comparison.case_id:
        child, own = _resolve(comparison, finding_id)
        if child is None:
            raise ValueError("no such finding")
        home = make_note(child, own, at=at, by=by, request=request)
        _merge(comparison)
        return home
    one = _finding(comparison, finding_id)
    if one is None:
        raise ValueError("no such finding")
    if one.get("note_id"):
        return None
    moment = one.get("at") if at is None else at
    if moment is None:
        raise ValueError("Say the moment this note is at.")
    moment = float(moment)
    if comparison.incident_id:
        incident = comparison.incident
        running = [
            cam
            for cam in incident.cameras.select_related("recording")
            if str(cam.pk) in chronology.running_cameras(incident, moment)
        ]
        if not running:
            raise ValueError(
                "No camera runs at that moment, so there is no line to note."
            )
        from core import notes

        camera = next(
            (
                cam
                for cam in running
                if notes.spoken_at(
                    getattr(cam.recording, "transcript", None), moment - cam.starts_at
                )
                is not None
            ),
            running[0],
        )
        recording = camera.recording
        seconds = max(0.0, moment - camera.starts_at)
        where = camera.camera_id()
    else:
        recording = comparison.recording
        seconds = max(0.0, moment)
        where = recording.title or recording.original_filename
    rests = (
        f"[Report, page {one['page']}, paragraph {one['n']}] {one['paragraph']}"
        if one.get("page")
        else ""
    )
    why = MARK_WORDS.get(one["mark"], "") + (
        f": {one['why']}" if one.get("why") else ""
    )
    origin = {
        "kind": "finding",
        "source": "report",
        "why": why,
        "rests_on": rests,
        "comparison": str(comparison.pk),
        "finding": one["id"],
        "words": proposals.origin_words("report", page=one.get("page"), n=one.get("n")),
    }
    kind, home = proposals.write_note(
        recording, seconds, one["claim"], origin=origin, by=by, request=request
    )
    one["note_id"] = str(home.pk)
    one["note_kind"] = kind
    one["note_on"] = where
    comparison.save(update_fields=["findings"])
    return home


# The export ---------------------------------------------------------------------------


def _word_by_claim(comparison: Comparison, exported_by: str) -> bytes:
    """Comparison to Word for a whole case read by claim: the document that
    reads down the page, with stills (v1.250.0; a table in v1.249.0)."""
    from core import comparison_word

    return comparison_word.word(comparison, exported_by)


def word(comparison: Comparison, exported_by: str) -> bytes:
    """Comparison to Word: the cover, then one table of the findings; a whole
    case read by claim reads down the page instead (comparison_word)."""
    if comparison.case_id and comparison.by_claim:
        return _word_by_claim(comparison, exported_by)
    import io

    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Pt

    from core import exports

    document = comparison.document
    home = comparison.home()
    home_name = (
        home.name if (comparison.incident_id or comparison.case_id) else home.title
    )
    doc = exports._open_record_document()
    exports._office_head(doc)
    heading = doc.add_paragraph(f"Comparison: {document.title}")
    heading.alignment = WD_ALIGN_PARAGRAPH.CENTER
    heading.runs[0].bold = True
    heading.runs[0].font.size = Pt(20)
    counts = comparison.counts()
    exports._facts(
        doc,
        [
            (
                "Against",
                (
                    f"the case {home_name}, every recording with a transcript"
                    if comparison.case_id
                    else f"{'Incident' if comparison.incident_id else 'Recording'} "
                    f"{home_name}"
                ),
            ),
            (
                "Recordings" if comparison.case_id else "Cameras",
                ", ".join(comparison.cameras_used) or "none",
            ),
            ("Report", f"{document.title}, {document.pages_line()}"),
            ("Findings", counts_words(counts)),
            (
                "Written",
                f"{timezone.localtime(comparison.written_at):%d %B %Y %H:%M}"
                if comparison.written_at
                else "",
            ),
            ("Exported", f"{timezone.localtime():%d %B %Y %H:%M} by {exported_by}"),
        ],
        __import__("docx.shared", fromlist=["Inches"]).Inches,
    )
    doc.add_paragraph()
    notice = doc.add_paragraph(
        "The report is the officer's account and the cameras are the record; a "
        "description of the picture is a description. Every finding cites the "
        "paragraph and the moment; a person marks them. Not a legal conclusion."
    )
    notice.runs[0].italic = True
    whole = bool(comparison.case_id)
    table = doc.add_table(rows=1, cols=7 if whole else 6)
    table.style = "Light Grid Accent 1"
    titles = ("Mark", "Paragraph", "Claim", "Moment", "Why", "Note")
    if whole:
        titles = ("Mark", "Recording", "Paragraph", "Claim", "Moment", "Why", "Note")
    for cell, title in zip(table.rows[0].cells, titles, strict=True):
        cell.text = title
    for one in comparison.findings:
        cells = list(table.add_row().cells)
        cells[0].text = MARK_WORDS.get(one["mark"], one["mark"]) + (
            " (dismissed)" if one.get("dismissed") else ""
        )
        if whole:
            cells[1].text = one.get("recording", "")
            cells = [cells[0]] + cells[2:]
        cells[1].text = (
            f"Page {one['page']}, paragraph {one['n']}: {one['paragraph']}"
            if one.get("page")
            else ""
        )
        cells[2].text = one["claim"]
        cells[3].text = (
            one.get("clock_words", "")
            if whole
            else clock_words(comparison, one.get("at"))
        )
        from core import claims as claims_of

        apart = claims_of.apart_said(one)
        cells[4].text = one.get("why", "") + (f" ({apart}.)" if apart else "")
        cells[5].text = one.get("note", "")
    exports.stamp_pages(
        doc, f"{document.title}, {home_name}", "Comparison", document.title
    )
    holder = io.BytesIO()
    doc.save(holder)
    return holder.getvalue()


def export_name(comparison: Comparison) -> str:
    from core import exports

    return exports.without_clashes(
        set(), f"{exports.safe_name(comparison.document.title)} comparison.docx"
    )

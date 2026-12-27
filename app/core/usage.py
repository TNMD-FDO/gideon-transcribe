"""Usage: how much the office uses the app (Phase 13 chapter 3, v1.239.0).

One row a month of numbers, counted each night from what the app already
keeps (the Jobs, the Recordings and the audit log) and kept for the life of
the install, so sweeping a Case or the audit log does not change history.
Counts only: never a Recording's name, a Case's name, a word that was said,
a question that was asked, or who did anything. The Panel's Usage page is
drawn from these rows and nothing else.

Two rules the counting keeps. A count never goes down: a month is counted
again each night until it and the month after it have ended, and where a
later count is lower (a Case was swept in between) the higher figure stands.
And a month that had already ended when it was first counted is told apart
on the page, because it could only be counted from what the server still
held that day.
"""

from __future__ import annotations

import logging
import shutil
from datetime import date, datetime, time, timedelta
from statistics import median

from django.conf import settings
from django.db import models
from django.db.models import Count, Min, Q, Sum
from django.db.models.fields.json import KeyTextTransform
from django.utils import timezone

from core import audit

log = logging.getLogger("transcribe.usage")

# A first count never reaches further back than this many months.
FIRST_COUNT_MONTHS = 36
# The page's chart, and its middle period.
YEAR = 12

MONTH = "month"
TWELVE = "year"
ALL = "all"
PERIODS = (
    (MONTH, "This month"),
    (TWELVE, "Last 12 months"),
    (ALL, "Since the install"),
)
# A fourth period (Phase 13 chapter 16, v1.313.0): one finished month, chosen
# from the months counted. It is not in PERIODS because it needs a month.
A_MONTH = "a-month"


class UsageMonth(models.Model):
    """One month's numbers. `month` is its first day, in the office's time."""

    month = models.DateField(unique=True)
    counts = models.JSONField(default=dict)
    first_counted = models.DateTimeField(default=timezone.now)
    counted_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["month"]

    def __str__(self) -> str:
        return f"{self.month:%Y-%m}"


class UsageMark(models.Model):
    """That a person used a part of the app this month, for the parts that
    write no audit row (a search, the Map). Kept only until the month after
    has ended: by then the month's count is final and the marks are deleted,
    so what stays is the number and never who."""

    month = models.DateField()
    part = models.CharField(max_length=20)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["month", "part", "user"], name="usage_mark_once_a_month"
            )
        ]


# The parts of the app the page counts people for: the key, the words on the
# page, and the audit rows that show a person used it (None where the app
# writes no row, and a mark is kept instead).
CHAT_FEATURES = (
    "chat_turn",
    "incident_chat",
    "case_chat_turn",
    "case_chat_two_pass",
    "case_chat_files",
)
SEARCH = "search"
MAP = "map"
BULK = "bulk"
PARTS = (
    (
        "notes",
        "Notes",
        Q(
            category=audit.Category.EDITS,
            event__in=(
                "Note added",
                "Note changed",
                "Note removed",
                "note marked to check",
            ),
        ),
    ),
    (SEARCH, "Search in a case", None),
    (
        "chat",
        "Chat",
        Q(category=audit.Category.LLM, details__feature__in=CHAT_FEATURES),
    ),
    ("clips", "Clips", Q(category=audit.Category.CLIPS)),
    ("exports", "Exports", Q(category=audit.Category.EXPORTS)),
    (
        "speakers",
        "Naming speakers",
        Q(category=audit.Category.EDITS, event__startswith="Speaker"),
    ),
    (
        "corrections",
        "Corrections",
        Q(
            category=audit.Category.EDITS,
            event__in=("Segment corrected", "Line split at a word"),
        ),
    ),
    (
        "incidents",
        "Incidents",
        Q(
            event__in=(
                "incident made",
                "incident changed",
                "camera placed",
                "Camera pinned",
                "recording placed on the clock",
            )
        ),
    ),
    (MAP, "Map", None),
    ("comparison", "Comparison", Q(event="Comparison run")),
    ("sharing", "Sharing", Q(event="Share granted")),
    ("dictation", "Dictation", Q(event="Dictation sent")),
    ("live", "Live recording", Q(event="Live recording started")),
    (BULK, "Bulk transcription", None),
)
MARKED = tuple(key for key, _words, rows in PARTS if rows is None)

# The AI assistant's work, by the audit row's feature.
AI = (
    ("chat", "Chat questions", CHAT_FEATURES),
    ("summary", "Summaries written", ("summary",)),
    ("speaker_check", "Speaker checks", ("speaker_check",)),
    ("proposals", "Proposed events runs", ("incident_events",)),
    ("memo", "Incident memos", ("incident_memo",)),
    ("comparison", "Comparisons", ("compare_report",)),
    ("translation", "Translations", ("translation",)),
    ("names", "Speaker suggestions", ("speaker_suggestions",)),
)
# Vision's own work on a video (v1.239.1): a call for every span described,
# every part of a Digest and every camera clock read, thousands where a
# person asked for tens. Counted, and said in a sentence under the bars, so
# the bars stay what people asked for.
AI_BACKGROUND = (
    ("described", "descriptions of the picture", ("moment", "moment_finder")),
    ("digest", "parts of a Digest", ("digest",)),
    ("stamp", "camera clocks read", ("stamp",)),
)
AI_BACKGROUND_ONE = {
    "described": "description of the picture",
    "digest": "part of a Digest",
    "stamp": "camera clock read",
}
AI_OTHER = ("other", "Other")
# What the first count of v1.239.0 got wrong and v1.239.1 counts again.
AI_KEYS = ("ai", "ai_failed", "ai_reasons", "chat_timed", "chat_typical")
WAIT_KEYS = ("waits", "wait_typical", "wait_longest")
# Why an AI assistant call failed, in the page's words.
REASON_WORDS = {
    "llm_unreachable": "the engine could not be reached",
    "llm_timeout": "the engine took too long",
    "llm_refused": "the engine refused",
    "llm_too_long": "too long for the engine",
    "llm_bad_output": "an answer the app could not use",
    "llm_error": "an engine error",
    "llm_no_vision": "an engine that takes no video",
}

# Figures that are a level on the day of the count, not a count of the month:
# the newest stands, and only the month being lived in sets them.
LEVELS = ("disk_held", "disk_free", "disk_total", "accounts")
# A typical figure and the count it was worked out from: the one worked out
# from more stands.
TYPICALS = {
    "wait_typical": "waits",
    "chat_typical": "chat_timed",
    # The Endpoint's typical answer (Phase 13 chapter 17).
    "ep_typical": "ep_timed",
}
# Each Service's typical answer, by name: the one worked out from more of
# that Service's answered calls stands.
NAMED_TYPICALS = {"ep_typicals": "ep_answered"}


# Months ------------------------------------------------------------------------


def month_of(day: date) -> date:
    return day.replace(day=1)


def after(month: date) -> date:
    return (month.replace(day=28) + timedelta(days=4)).replace(day=1)


def before(month: date) -> date:
    return (month - timedelta(days=1)).replace(day=1)


def span(month: date) -> tuple[datetime, datetime]:
    """The month's first instant and the next month's, in the office's time."""
    zone = timezone.get_current_timezone()
    return (
        timezone.make_aware(datetime.combine(month, time.min), zone),
        timezone.make_aware(datetime.combine(after(month), time.min), zone),
    )


def this_month() -> date:
    return month_of(timezone.localdate())


def month_from(words: str) -> date | None:
    """The month a page's address names, as `2026-11`, or none."""
    try:
        return datetime.strptime((words or "").strip(), "%Y-%m").date()
    except ValueError:
        return None


def day_words(day: date) -> str:
    return f"{day.day} {day:%B %Y}"


# The marks ---------------------------------------------------------------------


def seen(user, part: str) -> None:
    """Remember that this person used a part this month. One small row, and
    never a reason for a page to fail."""
    if not getattr(user, "is_authenticated", False) or part not in MARKED:
        return
    try:
        UsageMark.objects.bulk_create(
            [UsageMark(month=this_month(), part=part, user=user)],
            ignore_conflicts=True,
        )
    except Exception:  # noqa: BLE001 - a count is never worth a broken page
        log.exception("a usage mark was not kept")


# Counting ----------------------------------------------------------------------


def count(month: date) -> dict:
    """The month's numbers, from what the server holds now."""
    from core.jobs import Job, JobState
    from core.models import User
    from core.recordings import Recording

    start, end = span(month)
    counts: dict = {}

    # What was transcribed: each Recording once, however often it was run.
    jobs = (
        Job.objects.filter(
            kind="", state=JobState.DONE, finished__gte=start, finished__lt=end
        )
        .select_related("recording", "recording__transcript", "batch")
        .order_by("finished")
    )
    recordings: dict = {}
    waits: list[float] = []
    for job in jobs.iterator(chunk_size=500):
        recordings[job.recording_id] = job.recording
        # The wait a person feels (v1.239.1): from the file's arrival, since
        # a Job is made only once the file has been prepared. A Process
        # again and a Live recording are timed from the Job's own making:
        # the first's file arrived long before, the second's while it was
        # still being recorded.
        began = job.created
        batch = job.batch
        if (
            batch is not None
            and not batch.is_reprocessing
            and not batch.is_live
            and job.recording.created
        ):
            began = (
                min(began, job.recording.created) if began else job.recording.created
            )
        if began and job.finished and job.finished >= began:
            waits.append((job.finished - began).total_seconds())
    types: dict[str, float] = {}
    languages: dict[str, float] = {}
    seconds = translated = 0.0
    for recording in recordings.values():
        length = float(recording.duration_seconds or 0)
        seconds += length
        kind = (recording.recording_type or "").strip()
        types[kind] = types.get(kind, 0.0) + length
        transcript = getattr(recording, "transcript", None)
        language = (getattr(transcript, "language", "") or "").strip().lower()
        if language:
            languages[language] = languages.get(language, 0.0) + length
        if recording.translate:
            translated += length
    counts["recordings"] = len(recordings)
    counts["seconds"] = round(seconds)
    counts["types"] = {key: round(value) for key, value in types.items()}
    counts["languages"] = {key: round(value) for key, value in languages.items()}
    counts["translated_seconds"] = round(translated)
    counts["waits"] = len(waits)
    if waits:
        counts["wait_typical"] = round(median(waits))
        counts["wait_longest"] = round(max(waits))

    rows = audit.Row.objects.filter(at__gte=start, at__lt=end)
    people = rows.filter(actor_kind="user").exclude(actor_user_id=None)
    counts["people"] = people.values("actor_user_id").distinct().count()

    # The cases worked on: one named on a row, or holding a Recording named on one.
    cases = set(
        people.filter(object_type="case").values_list("object_id", flat=True).distinct()
    )
    touched = [
        value
        for value in people.filter(object_type="recording")
        .values_list("object_id", flat=True)
        .distinct()
        if value
    ]
    for at in range(0, len(touched), 500):
        cases.update(
            str(value)
            for value in Recording.objects.filter(pk__in=touched[at : at + 500])
            .exclude(case=None)
            .values_list("case_id", flat=True)
        )
    cases.discard("")
    counts["cases"] = len(cases)
    counts["cases_opened"] = rows.filter(event="case created").count()

    # Who used which part: the audit rows, and the marks where there are none.
    parts: dict[str, int] = {}
    for key, _words, told in PARTS:
        if told is None:
            parts[key] = (
                UsageMark.objects.filter(month=month, part=key)
                .values("user_id")
                .distinct()
                .count()
            )
        else:
            parts[key] = people.filter(told).values("actor_user_id").distinct().count()
    counts["parts"] = parts

    # The AI assistant, by feature and outcome.
    calls = rows.filter(category=audit.Category.LLM, event="AI assistant call")
    group_of = {
        feature: key
        for key, _words, features in (*AI, *AI_BACKGROUND)
        for feature in features
    }
    asked: dict[str, int] = {}
    failed = 0
    for row in (
        calls.annotate(feature=KeyTextTransform("feature", "details"))
        .values("feature", "outcome")
        .annotate(n=Count("id"))
    ):
        key = group_of.get(row["feature"] or "", AI_OTHER[0])
        asked[key] = asked.get(key, 0) + row["n"]
        if row["outcome"] != audit.Outcome.SUCCESS:
            failed += row["n"]
    counts["ai"] = asked
    counts["ai_failed"] = failed
    counts["ai_reasons"] = {
        row["reason_class"]: row["n"]
        for row in calls.exclude(outcome=audit.Outcome.SUCCESS)
        .exclude(reason_class="")
        .values("reason_class")
        .annotate(n=Count("id"))
    }
    took = []
    for value in (
        calls.filter(outcome=audit.Outcome.SUCCESS, details__feature__in=CHAT_FEATURES)
        .annotate(took=KeyTextTransform("duration_seconds", "details"))
        .values_list("took", flat=True)
    ):
        try:
            took.append(float(value))
        except (TypeError, ValueError):
            continue
    counts["chat_timed"] = len(took)
    if took:
        counts["chat_typical"] = round(median(took))

    counts["uploads"] = rows.filter(event="upload accepted").count()
    counts["refused"] = rows.filter(event="upload rejected").count()
    counts["jobs_failed"] = rows.filter(event="Job failed").count()

    # The Endpoint (Phase 13 chapter 17): each Service's calls, by name,
    # counted from the record of calls while it still holds the month.
    from core import endpoints

    counts.update(endpoints.month_counts(start, end))

    # The levels, only for the month being lived in.
    if month == this_month():
        held = Recording.objects.aggregate(n=Sum("on_disk_bytes"))["n"] or 0
        counts["disk_held"] = int(held)
        try:
            disk = shutil.disk_usage(settings.DATA_DIR)
            counts["disk_free"] = int(disk.free)
            counts["disk_total"] = int(disk.total)
        except OSError:
            log.warning("the data folder's drive could not be measured")
        counts["accounts"] = User.objects.filter(
            deactivated_at=None, blocked_at=None
        ).count()
    return counts


def merged(old: dict, new: dict) -> dict:
    """The stored numbers and a fresh count, as one: a count never goes down,
    a level is the newest, and a typical figure is the one worked out from more."""
    out = dict(old)
    for key, value in new.items():
        if key in LEVELS or key in TYPICALS or key in NAMED_TYPICALS:
            continue
        was = old.get(key)
        if isinstance(value, dict):
            was = was if isinstance(was, dict) else {}
            out[key] = {
                name: max(value.get(name, 0), was.get(name, 0))
                for name in {*value, *was}
            }
        else:
            out[key] = max(value, was or 0)
    for key in LEVELS:
        if key in new:
            out[key] = new[key]
    for key, basis in TYPICALS.items():
        if key in new and new.get(basis, 0) >= (old.get(basis) or 0):
            out[key] = new[key]
    for key, basis in NAMED_TYPICALS.items():
        if key not in new:
            continue
        kept = dict(old.get(key) or {})
        fresh_basis, old_basis = new.get(basis) or {}, old.get(basis) or {}
        for name, value in new[key].items():
            if fresh_basis.get(name, 0) >= old_basis.get(name, 0):
                kept[name] = value
        out[key] = kept
    return out


def recount() -> int:
    """Count again, once, what v1.239.0's first count got wrong (v1.239.1):
    the AI assistant's calls by kind, which put Vision's own work under
    Other, and the waits, which began at the Job's making. A month's figures
    are replaced only where the server still holds as much as was counted,
    so a month the audit log no longer reaches keeps what it has."""
    done = 0
    for row in UsageMonth.objects.all():
        fresh = count(row.month)
        old = row.counts
        changed = False
        if sum((fresh.get("ai") or {}).values()) >= sum((old.get("ai") or {}).values()):
            for key in AI_KEYS:
                old.pop(key, None)
                if key in fresh:
                    old[key] = fresh[key]
            changed = True
        if fresh.get("waits", 0) >= (old.get("waits") or 0):
            for key in WAIT_KEYS:
                old.pop(key, None)
                if key in fresh:
                    old[key] = fresh[key]
            changed = True
        if changed:
            row.counts = old
            row.save(update_fields=["counts"])
            done += 1
    return done


def _earliest() -> date | None:
    """The first month the server holds anything of."""
    from core.endpoints import EndpointCall
    from core.jobs import Job

    firsts = [
        audit.Row.objects.aggregate(n=Min("at"))["n"],
        Job.objects.exclude(finished=None).aggregate(n=Min("finished"))["n"],
        EndpointCall.objects.aggregate(n=Min("at"))["n"],
    ]
    firsts = [timezone.localtime(value).date() for value in firsts if value]
    return month_of(min(firsts)) if firsts else None


def tally() -> dict:
    """The nightly step. The month being lived in and the one before it are
    counted again; on the first night every month the server still holds
    anything of is counted once. Marks older than last month are deleted."""
    now = timezone.now()
    current = this_month()
    last = before(current)
    months = [last, current]
    if not UsageMonth.objects.exists():
        first = _earliest()
        floor = current
        for _ in range(FIRST_COUNT_MONTHS):
            floor = before(floor)
        month = max(first, floor) if first else current
        months = []
        while month <= current:
            months.append(month)
            month = after(month)
    done = 0
    for month in months:
        fresh = count(month)
        row = UsageMonth.objects.filter(month=month).first()
        if row is None:
            # A month with nothing in it, before anything was ever counted,
            # is not a month of use.
            if month != current and not _anything(fresh):
                continue
            row = UsageMonth(month=month, first_counted=now, counts={})
        row.counts = merged(row.counts, fresh)
        row.counted_at = now
        row.save()
        done += 1
    swept, _ = UsageMark.objects.filter(month__lt=last).delete()
    log.info("usage counted: %s months, %s old marks removed", done, swept)
    return {"months": done, "marks_removed": swept}


def _anything(counts: dict) -> bool:
    return bool(
        counts.get("recordings")
        or counts.get("people")
        or counts.get("uploads")
        or sum((counts.get("ai") or {}).values())
        # A month in which only a Service called is a month of use too.
        or sum((counts.get("ep_calls") or {}).values())
    )


# The page ----------------------------------------------------------------------


def _number(value) -> str:
    return f"{int(round(value or 0)):,}"


def hours(seconds) -> str:
    value = (seconds or 0) / 3600
    if 0 < value < 10:
        return f"{value:.1f} h"
    return f"{_number(value)} h"


def sound_sent(seconds) -> str:
    """The sound Services sent, which is clips of seconds: minutes until
    there is an hour of it, since "0.0 h" says nothing."""
    seconds = seconds or 0
    minutes = round(seconds / 60)
    if minutes >= 60:
        return hours(seconds)
    if 0 < seconds < 60:
        return "under 1 min"
    return f"{minutes} min"


def length(seconds) -> str:
    """A wait, in the unit that suits it."""
    seconds = int(round(seconds or 0))
    if seconds < 90:
        return f"{seconds} s"
    minutes = round(seconds / 60)
    if minutes < 90:
        return f"{minutes} min"
    whole, rest = divmod(minutes, 60)
    if whole >= 48:
        return f"{round(minutes / 1440)} days"
    return f"{whole} h {rest} min" if rest else f"{whole} h"


def size(figure) -> str:
    figure = float(figure or 0)
    if figure >= 1024**4:
        return f"{figure / 1024**4:.1f} TB"
    if figure >= 1024**3:
        return f"{figure / 1024**3:.0f} GB"
    return f"{figure / 1024**2:.0f} MB"


def _share(part, whole) -> str:
    if not whole:
        return ""
    value = 100 * part / whole
    if 0 < value < 10:
        return f"{value:.1f}%"
    return f"{value:.0f}%"


def _people(n: int) -> str:
    return f"{_number(n)} {'person' if n == 1 else 'people'}"


def _bars(pairs, said) -> list[dict]:
    """Rows with a bar each, the longest full width."""
    most = max((value for _words, value in pairs), default=0)
    return [
        {
            "words": words,
            "figure": said(value),
            "width": round(100 * value / most) if most else 0,
            "quiet": bool(most) and value * 10 < most,
        }
        for words, value in pairs
    ]


def _language_name(code: str) -> str:
    from core import exports

    return exports.language_name(code)


def page(period: str = TWELVE, month: str = "") -> dict:
    """Everything the Usage page is drawn with, for one period. With the
    period A month, `month` names which, as `2026-11`; a month that was not
    counted, or the month being lived in, becomes the newest finished one."""
    from core import reports, settings_store

    every = list(UsageMonth.objects.all())
    current = this_month()
    by_month = {row.month: row for row in every}
    # The months to choose from: every one counted that has ended, newest first.
    finished = sorted((one for one in by_month if one < current), reverse=True)
    chosen = None
    if period == A_MONTH and finished:
        chosen = month_from(month)
        if chosen not in finished:
            chosen = finished[0]
    elif period not in dict(PERIODS):
        period = TWELVE
    shown = {
        "period": period,
        "periods": [
            {"key": key, "words": words, "here": key == period}
            for key, words in PERIODS
        ],
        "any": bool(every),
        "finished": [
            {"key": f"{one:%Y-%m}", "words": f"{one:%B %Y}", "here": one == chosen}
            for one in finished
        ],
        "month": f"{chosen:%Y-%m}" if chosen else "",
        "month_words": f"{chosen:%B %Y}" if chosen else "",
        # What a link to this same period carries.
        "query": f"period={period}" + (f"&month={chosen:%Y-%m}" if chosen else ""),
    }
    if not every:
        return shown

    first_count = min(row.first_counted for row in every)
    last_count = max(row.counted_at for row in every)
    # The year's months, oldest first, with an empty month where none was
    # counted: the twelve to today, or to the end of the month chosen.
    year = [chosen or current]
    while len(year) < YEAR:
        year.insert(0, before(year[0]))
    if chosen:
        rows = [by_month[chosen]]
    elif period == MONTH:
        rows = [by_month[current]] if current in by_month else []
    elif period == TWELVE:
        rows = [by_month[month] for month in year if month in by_month]
    else:
        rows = every
    ended = [row for row in rows if row.month != current]

    def total(key: str) -> float:
        return sum(row.counts.get(key) or 0 for row in rows)

    def totals(key: str) -> dict:
        out: dict = {}
        for row in rows:
            for name, value in (row.counts.get(key) or {}).items():
                out[name] = out.get(name, 0) + value
        return out

    def typical(key: str) -> int:
        """One month's figure where the period is one month; else a typical
        month's, since the same people cannot be told apart across months."""
        basis = ended if (period != MONTH and ended) else rows
        values = [row.counts.get(key) or 0 for row in basis]
        return round(median(values)) if values else 0

    one = period == MONTH or bool(chosen)
    seconds = total("seconds")
    recordings = total("recordings")
    newest = by_month.get(current) or every[-1]
    accounts = newest.counts.get("accounts")

    # The waits: one month's own, or the middle of the months' typical waits.
    waited = [row for row in rows if row.counts.get("wait_typical") is not None]
    wait = (
        round(median(row.counts["wait_typical"] for row in waited)) if waited else None
    )
    longest = max((row.counts.get("wait_longest") or 0 for row in rows), default=0)

    working_days = max(1, round(len(rows) * 21))
    shown["tiles"] = [
        {
            "figure": hours(seconds),
            "words": "of recordings transcribed",
            "more": "",
        },
        {
            "figure": _number(recordings),
            "words": "recording" if recordings == 1 else "recordings",
            "more": (
                f"about {_number(recordings / working_days)} each working day"
                if not one and recordings >= working_days
                else ""
            ),
        },
        {
            "figure": _number(typical("people")),
            "words": (
                "people used the app"
                if one
                else "people used the app in a typical month"
            ),
            "more": f"of {_number(accounts)} with an account now" if accounts else "",
        },
        {
            "figure": _number(typical("cases")),
            "words": "cases worked on" if one else "cases worked on in a typical month",
            "more": f"{_number(total('cases_opened'))} opened in this period",
        },
        {
            "figure": length(wait) if wait is not None else "none yet",
            "words": "typical wait, from a file's arrival to ready",
            "more": f"longest: {length(longest)}" if longest else "",
            "warn": bool(wait) and longest > wait * 6,
        },
    ]

    # Twelve bars, always the last twelve months, whatever the period; with a
    # month chosen, the twelve to its end, and its own bar marked.
    month_seconds = [
        (
            month,
            (by_month[month].counts.get("seconds") or 0) if month in by_month else 0,
        )
        for month in year
    ]
    tallest = max((value for _month, value in month_seconds), default=0)
    shown["months"] = [
        {
            "label": f"{month:%b}",
            "title": f"{month:%B %Y}",
            "figure": _number(value / 3600) if value else "",
            "height": max(2, round(100 * value / tallest)) if tallest and value else 0,
            "now": month == current,
            "here": month == chosen,
            "late": month in by_month
            and span(month)[1] <= by_month[month].first_counted,
        }
        for month, value in month_seconds
    ]

    # What was transcribed, by Recording type: the six largest, the rest folded.
    types = sorted(totals("types").items(), key=lambda pair: -pair[1])
    listed = [(name or "No type given", value) for name, value in types[:6]]
    if len(types) > 6:
        listed.append(("Other types", sum(value for _name, value in types[6:])))
    shown["types"] = _bars(listed, hours)
    languages = sorted(totals("languages").items(), key=lambda pair: -pair[1])
    shown["languages"] = ", ".join(
        f"{_language_name(code)} {hours(value)}" for code, value in languages[:4]
    )
    if len(languages) > 4:
        rest = sum(value for _code, value in languages[4:])
        shown["languages"] += f", {len(languages) - 4} more {hours(rest)}"
    translated = total("translated_seconds")
    shown["translated"] = (
        f"{hours(translated)} ({_share(translated, seconds)})" if translated else ""
    )

    # Who used which part: the same people cannot be told apart across
    # months, so a period longer than a month shows its last whole month. A
    # month that had ended before the first count has no marks for the parts
    # the audit log does not record, so it is not the month shown: until a
    # whole month has been counted as it was lived, the month so far is.
    told = rows[-1] if rows else None
    if not one:
        lived = [row for row in ended if span(row.month)[1] > row.first_counted]
        if lived:
            told = lived[-1]
        elif current in by_month:
            told = by_month[current]
    parts = (told.counts.get("parts") or {}) if told else {}
    shown["parts_month"] = (
        f"{told.month:%B %Y}" + (" so far" if told.month == current else "")
        if told
        else ""
    )
    shown["parts_people"] = (told.counts.get("people") or 0) if told else 0
    pairs = sorted(
        ((words, parts.get(key, 0)) for key, words, _rows in PARTS),
        key=lambda pair: -pair[1],
    )
    shown["parts"] = _bars(pairs, _people)
    marked_words = [words for key, words, rows in PARTS if rows is None]
    shown["marked"] = (
        ", ".join(marked_words[:-1]) + " and " + marked_words[-1]
        if len(marked_words) > 1
        else "".join(marked_words)
    )
    shown["first_count"] = timezone.localtime(first_count)
    shown["last_count"] = timezone.localtime(last_count)
    late = [row for row in rows if span(row.month)[1] <= row.first_counted]
    shown["late"] = bool(late)

    # The AI assistant.
    asked = totals("ai")
    calls = sum(asked.values())
    pairs = [(words, asked.get(key, 0)) for key, words, _features in AI]
    if asked.get(AI_OTHER[0]):
        pairs.append((AI_OTHER[1], asked[AI_OTHER[0]]))
    shown["ai"] = _bars([pair for pair in pairs if pair[1]], _number)
    behind = [
        f"{_number(asked[key])} {AI_BACKGROUND_ONE[key] if asked[key] == 1 else words}"
        for key, words, _features in AI_BACKGROUND
        if asked.get(key)
    ]
    shown["ai_behind"] = (
        ", ".join(behind[:-1]) + " and " + behind[-1]
        if len(behind) > 1
        else "".join(behind)
    )
    failed = total("ai_failed")
    reasons = sorted(totals("ai_reasons").items(), key=lambda pair: -pair[1])
    timed = [row for row in rows if row.counts.get("chat_typical") is not None]
    shown["ai_words"] = {
        "calls": calls,
        "chat_typical": (
            length(median(row.counts["chat_typical"] for row in timed)) if timed else ""
        ),
        "failed": _number(failed),
        "failed_share": _share(failed, calls),
        "reason": REASON_WORDS.get(reasons[0][0], reasons[0][0]) if reasons else "",
    }

    # The disk: the newest level, and how fast it has grown.
    levels = [row for row in every if row.counts.get("disk_held") is not None]
    disk: dict = {}
    if levels:
        level = levels[-1].counts
        disk = {
            "held": size(level["disk_held"]),
            "total": size(level.get("disk_total")) if level.get("disk_total") else "",
            "free": size(level.get("disk_free")) if level.get("disk_free") else "",
        }
        # The last three month-to-month steps, where that many were counted.
        recent = levels[-4:]
        steps = [
            later.counts["disk_held"] - earlier.counts["disk_held"]
            for earlier, later in zip(recent, recent[1:], strict=False)
        ]
        if steps:
            growth = sum(steps) / len(steps)
            disk["steps"] = len(steps)
            if growth > 0:
                disk["growth"] = size(growth)
                room = (
                    level.get("disk_free") or 0
                ) - settings_store.minimum_free_disk_bytes()
                if level.get("disk_free"):
                    months_left = max(0, room) / growth
                    disk["room"] = (
                        "more than five years"
                        if months_left > 60
                        else f"about {round(months_left)} months"
                        if months_left >= 1.5
                        else "about a month or less"
                    )
                    disk["tight"] = months_left < 6
    if disk and chosen:
        # A past month has no level of its own: the disk is today's, said
        # so, and how fast it grows is no figure of one month.
        disk = {key: disk[key] for key in ("held", "total", "free")}
        disk["today"] = True
    shown["disk"] = disk

    uploads, refused = total("uploads"), total("refused")
    shown["wrong"] = {
        "refused": _number(refused),
        "refused_share": _share(refused, uploads + refused),
        "jobs_failed": _number(total("jobs_failed")),
    }

    shown["endpoints"] = _endpoints(rows, year, by_month, current, chosen)

    # The figures as plain words, for the Admin to copy where they choose.
    period_words = shown["month_words"] or dict(PERIODS)[period].lower()
    lines = [
        f"Gideon Transcribe, usage, {period_words} (counts only)",
        f"Recordings transcribed: {_number(recordings)} ({hours(seconds)})",
        f"{shown['tiles'][2]['words'].capitalize()}: {shown['tiles'][2]['figure']}",
        f"{shown['tiles'][3]['words'].capitalize()}: {shown['tiles'][3]['figure']}",
    ]
    if wait is not None:
        lines.append(f"Typical wait from a file's arrival to ready: {length(wait)}")
    if translated:
        lines.append(f"Translated to English: {_share(translated, seconds)} of hours")
    if calls:
        said = ", ".join(
            f"{row['figure']} {row['words'].lower()}" for row in shown["ai"]
        )
        lines.append(
            f"AI assistant: {said}"
            + (f"; {_share(failed, calls)} of calls failed" if failed else "")
        )
    if disk:
        lines.append(
            f"Disk: recordings hold {disk['held']}"
            + (
                f", growing about {disk['growth']} a month"
                if disk.get("growth")
                else ""
            )
            + (" (as it stands today)" if disk.get("today") else "")
        )
    if shown["endpoints"]:
        lines.append(shown["endpoints"]["copy"])
    lines.append(f"Release: {reports.release()}")
    shown["copy"] = "\n".join(lines)

    # The Usage report's own facts: its title, its days and its file's name.
    today = timezone.localdate()
    if chosen:
        first_day, last_day = chosen, after(chosen) - timedelta(days=1)
        title = f"Usage: {chosen:%B %Y}"
        name = f"usage-{chosen:%Y-%m}.docx"
    elif period == MONTH:
        first_day, last_day = current, today
        title = f"Usage: {current:%B %Y} so far"
        name = f"usage-{current:%Y-%m}-so-far.docx"
    elif period == TWELVE:
        first_day, last_day = year[0], today
        title = "Usage: the last 12 months"
        name = f"usage-12-months-to-{today:%Y-%m-%d}.docx"
    else:
        first_day, last_day = every[0].month, today
        title = "Usage: since the install"
        name = f"usage-since-install-{today:%Y-%m-%d}.docx"
    shown["report"] = {
        "title": title,
        "file": name,
        "days": f"{day_words(first_day)} to {day_words(last_day)}",
    }
    return shown


# The Endpoint's part (Phase 13 chapter 17) ----------------------------------------


def _answer(seconds) -> str:
    """How long an answer took, to a tenth: 0.8 s."""
    from core import endpoints

    return endpoints.seconds_words(seconds)


def _endpoints(rows, year, by_month, current, chosen) -> dict | None:
    """The Endpoint's figures for the period: the calls from Services month
    by month, and each Service by name. Nothing until the Endpoint has first
    been turned on. A Service is a program an Admin added, so it is named;
    one that was removed keeps its count under its name."""
    from core import endpoints

    first_on = endpoints.first_on()
    if first_on is None:
        return None

    def totals(key: str) -> dict:
        out: dict = {}
        for row in rows:
            for name, value in (row.counts.get(key) or {}).items():
                out[name] = out.get(name, 0) + value
        return out

    def named(month_counts: dict) -> int:
        return sum(n for name, n in (month_counts or {}).items() if name)

    calls_by = {name: n for name, n in totals("ep_calls").items() if name}
    answered_by = totals("ep_answered")
    refused_by = totals("ep_refused")
    seconds_by = totals("ep_seconds")
    calls = sum(calls_by.values())
    refused = sum(n for name, n in refused_by.items() if name)
    seconds = sum(n for name, n in seconds_by.items() if name)
    keyless = totals("ep_calls").get("", 0)

    # Why calls were refused: over every Service, and Service by Service.
    reasons: dict = {}
    reasons_by: dict = {}
    for key, n in totals("ep_why").items():
        name, _, how = key.partition(endpoints.JOIN)
        if not name:
            continue
        reasons[how] = reasons.get(how, 0) + n
        reasons_by.setdefault(name, {})[how] = reasons_by.get(name, {}).get(how, 0) + n
    commonest = max(reasons.items(), key=lambda pair: pair[1], default=None)
    models_by: dict = {}
    for key, n in totals("ep_models").items():
        name, _, model = key.partition(endpoints.JOIN)
        if name:
            models_by.setdefault(name, {})[model] = n

    timed = [row for row in rows if row.counts.get("ep_typical") is not None]
    typical = median(row.counts["ep_typical"] for row in timed) if timed else None

    def typical_of(name: str):
        values = [
            row.counts["ep_typicals"][name]
            for row in rows
            if name in (row.counts.get("ep_typicals") or {})
        ]
        return median(values) if values else None

    order = sorted(calls_by.items(), key=lambda pair: (-pair[1], pair[0].lower()))
    services = []
    for name, n in order:
        why = max(
            (reasons_by.get(name) or {}).items(), key=lambda p: p[1], default=None
        )
        services.append(
            {
                "name": name,
                "calls": _number(n),
                "answered": _number(answered_by.get(name, 0)),
                "refused": _number(refused_by.get(name, 0)),
                "why": endpoints.ended_words(why[0], counted=True) if why else "",
                "sound": sound_sent(seconds_by.get(name, 0)),
                "typical": _answer(typical_of(name)),
                "models": ", ".join(
                    f"{_number(count)} by {model}"
                    for model, count in sorted(
                        (models_by.get(name) or {}).items(), key=lambda p: -p[1]
                    )
                ),
            }
        )

    month_calls = [
        (
            month,
            named(by_month[month].counts.get("ep_calls")) if month in by_month else 0,
        )
        for month in year
    ]
    tallest = max((value for _month, value in month_calls), default=0)
    said = {
        "first_on": timezone.localtime(first_on),
        "months": [
            {
                "label": f"{month:%b}",
                "title": f"{month:%B %Y}",
                "figure": _number(value) if value else "",
                "height": max(2, round(100 * value / tallest))
                if tallest and value
                else 0,
                "now": month == current,
                "here": month == chosen,
            }
            for month, value in month_calls
        ],
        "bars": _bars(order, _number),
        "services": services,
        "calls": calls,
        "calls_words": _number(calls),
        "how_many": len(calls_by),
        "sound": sound_sent(seconds),
        "typical": _answer(typical),
        "refused": _number(refused),
        "refused_share": _share(refused, calls),
        "reason": endpoints.commonest_words(commonest[0]) if commonest else "",
        "keyless": _number(keyless) if keyless else "",
    }
    if calls:
        each = ", ".join(f"{name} {_number(n)}" for name, n in order[:6])
        if len(order) > 6:
            each += f", {len(order) - 6} more"
        said["copy"] = (
            f"Endpoints: {said['calls_words']} call{'' if calls == 1 else 's'} from "
            f"{len(calls_by)} service{'' if len(calls_by) == 1 else 's'} "
            f"({said['sound']} of sound): {each}"
            + (f"; typical answer {said['typical']}" if said["typical"] else "")
            + (f"; {said['refused_share']} refused" if refused else "")
        )
    else:
        said["copy"] = "Endpoints: no calls from a service in this period"
    return said

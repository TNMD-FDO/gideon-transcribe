"""v1.313.0: the Usage report, and a month by itself (Phase 13 chapter 16).

The rules checked here: a fourth period on the Usage page, A month, shows
one finished month chosen from the months counted, newest first, the month
being lived in left out; that month's people and Cases are its own counts;
the disk is always as it stands today and says so; Copy the figures gives
the month; Download a report gives the page as one Word document for the
period shown, made from the page's own figures, with no marking of privilege,
named for its period, for Admins alone, and with no audit row.
"""

from __future__ import annotations

from datetime import timedelta
from io import BytesIO

import pytest
from core import settings_store, usage, usage_report
from core.audit import Row
from core.models import User
from core.usage import UsageMonth
from django.urls import reverse
from django.utils import timezone
from docx import Document
from tests.helpers import signed_in

PASSWORD = "a-long-enough-password"
GB = 1024**3


@pytest.fixture
def admin(db):
    return User.objects.create_local_admin("asker", PASSWORD)


@pytest.fixture
def person(db):
    return User.objects.create(username="ana", display_name="Ana Alvarez")


def back(months: int):
    month = usage.this_month()
    for _ in range(months):
        month = usage.before(month)
    return month


def counted(months_back: int, **counts) -> UsageMonth:
    """A month's row as the nightly count leaves it, counted as it was lived."""
    month = back(months_back)
    figures = {
        "recordings": 4,
        "seconds": 3600 * 10,
        "types": {"Body camera": 3600 * 8, "Jail call": 3600 * 2},
        "languages": {"en": 3600 * 9, "es": 3600},
        "translated_seconds": 3600,
        "people": 5,
        "cases": 3,
        "cases_opened": 1,
        "parts": {"notes": 4, "chat": 2, "clips": 1},
        "ai": {"chat": 40, "summary": 12, "described": 900},
        "ai_failed": 2,
        "ai_reasons": {"llm_timeout": 2},
        "chat_timed": 30,
        "chat_typical": 25,
        "waits": 4,
        "wait_typical": 540,
        "wait_longest": 4000,
        "uploads": 9,
        "refused": 1,
        "jobs_failed": 1,
    }
    figures.update(counts)
    start, _end = usage.span(month)
    return UsageMonth.objects.create(
        month=month, counts=figures, first_counted=start + timedelta(days=1)
    )


@pytest.fixture
def three_months(db):
    """Two finished months and the month being lived in, each its own size."""
    floor = settings_store.minimum_free_disk_bytes()
    level = {"disk_total": 1000 * GB, "disk_free": floor + 120 * GB}
    counted(2, recordings=2, seconds=3600 * 4, people=3, cases=2)
    counted(1, recordings=7, seconds=3600 * 20, people=9, cases=6, cases_opened=4)
    counted(0, recordings=1, seconds=3600, people=2, disk_held=120 * GB, **level)
    # Earlier months held less, so the disk has a rate over the year.
    for months_back, held in ((2, 100 * GB), (1, 110 * GB)):
        row = UsageMonth.objects.get(month=back(months_back))
        row.counts = {**row.counts, "disk_held": held, **level}
        row.save()


def words_of(body: bytes) -> str:
    """Every word of a Word document: its lines, its tables, its head and foot."""
    document = Document(BytesIO(body))
    said = [line.text for line in document.paragraphs]
    for table in document.tables:
        for row in table.rows:
            said.extend(cell.text for cell in row.cells)
    for section in document.sections:
        said.extend(line.text for line in section.header.paragraphs)
        said.extend(line.text for line in section.footer.paragraphs)
    return "\n".join(said)


# A month ---------------------------------------------------------------------------


def test_a_month_lists_the_finished_months_newest_first(three_months):
    shown = usage.page(usage.TWELVE)
    assert [one["key"] for one in shown["finished"]] == [
        f"{back(1):%Y-%m}",
        f"{back(2):%Y-%m}",
    ]
    # No month is chosen until A month is asked for.
    assert shown["month"] == "" and not any(one["here"] for one in shown["finished"])


def test_a_month_shows_that_month_alone(three_months):
    month = back(2)
    shown = usage.page(usage.A_MONTH, f"{month:%Y-%m}")
    assert shown["month"] == f"{month:%Y-%m}"
    assert shown["month_words"] == f"{month:%B %Y}"
    assert shown["tiles"][0]["figure"] == "4.0 h"
    assert shown["tiles"][1]["figure"] == "2"
    # The people and the cases are that month's own, not a typical month's.
    assert shown["tiles"][2] == {
        "figure": "3",
        "words": "people used the app",
        "more": "",
    }
    assert shown["tiles"][3]["words"] == "cases worked on"
    assert shown["parts_month"] == f"{month:%B %Y}"
    assert shown["parts_people"] == 3


def test_a_month_without_one_named_is_the_newest_finished(three_months):
    newest = f"{back(1):%Y-%m}"
    assert usage.page(usage.A_MONTH)["month"] == newest
    # The month being lived in is This month, and a month never counted is none.
    assert usage.page(usage.A_MONTH, f"{back(0):%Y-%m}")["month"] == newest
    assert usage.page(usage.A_MONTH, "1999-01")["month"] == newest
    assert usage.page(usage.A_MONTH, "not a month")["month"] == newest


def test_with_no_finished_month_there_is_none_to_choose(db):
    counted(0)
    shown = usage.page(usage.A_MONTH)
    assert shown["finished"] == [] and shown["month"] == ""
    assert shown["period"] == usage.TWELVE


def test_the_twelve_bars_end_at_the_month_chosen(three_months):
    month = back(2)
    bars = usage.page(usage.A_MONTH, f"{month:%Y-%m}")["months"]
    assert len(bars) == 12
    assert bars[-1]["title"] == f"{month:%B %Y}" and bars[-1]["here"]
    assert [one["here"] for one in bars].count(True) == 1
    # The month being lived in is not among them, so none is the month so far.
    assert not any(one["now"] for one in bars)
    # Without a month chosen, no bar is marked.
    assert not any(one["here"] for one in usage.page(usage.TWELVE)["months"])


def test_the_disk_is_always_as_it_stands_today(three_months):
    year = usage.page(usage.TWELVE)["disk"]
    assert year["held"] == "120 GB" and year["growth"] == "10 GB"
    month = usage.page(usage.A_MONTH, f"{back(2):%Y-%m}")
    # Today's level, said so, and no rate: a past month has none of its own.
    assert month["disk"] == {
        "held": "120 GB",
        "total": "1000 GB",
        "free": year["free"],
        "today": True,
    }
    assert "Disk: recordings hold 120 GB (as it stands today)" in month["copy"]


def test_copy_the_figures_gives_the_month(three_months):
    month = back(1)
    words = usage.page(usage.A_MONTH, f"{month:%Y-%m}")["copy"]
    assert words.startswith(f"Gideon Transcribe, usage, {month:%B %Y} (counts only)")
    assert "Recordings transcribed: 7 (20 h)" in words
    assert "People used the app: 9" in words


def test_the_page_offers_a_month_and_marks_the_one_shown(client, admin, three_months):
    signed_in(client, admin)
    page = client.get(reverse("panel-usage")).content.decode()
    assert '<a href="/panel/usage?period=a-month" class="btn small">A month</a>' in page
    # The list of months is shown only once A month is chosen.
    assert 'id="usage-month"' not in page and "One month." not in page
    month = back(2)
    page = client.get(
        reverse("panel-usage") + f"?period=a-month&month={month:%Y-%m}"
    ).content.decode()
    assert f'<option value="{month:%Y-%m}" selected>{month:%B %Y}</option>' in page
    assert f'<option value="{back(1):%Y-%m}">' in page
    assert f"<b>One month.</b> The page shows {month:%B %Y}" in page
    assert "as it stands today" in page
    assert f"the twelve months to {month:%B %Y}, its bar marked" in page
    assert 'class="usage-month here' in page
    # The report's link carries the period the page is showing.
    assert f'href="/panel/usage/report?period=a-month&amp;month={month:%Y-%m}"' in page


def test_before_any_finished_month_the_page_offers_none(client, admin):
    counted(0)
    signed_in(client, admin)
    page = client.get(reverse("panel-usage")).content.decode()
    assert "A month</a>" not in page
    assert "Download a report" in page


# The report ------------------------------------------------------------------------


def test_the_report_is_named_for_its_period(three_months):
    today = timezone.localdate()
    month = back(1)
    names = {
        usage.TWELVE: f"usage-12-months-to-{today:%Y-%m-%d}.docx",
        usage.MONTH: f"usage-{back(0):%Y-%m}-so-far.docx",
        usage.ALL: f"usage-since-install-{today:%Y-%m-%d}.docx",
    }
    titles = {
        usage.TWELVE: "Usage: the last 12 months",
        usage.MONTH: f"Usage: {back(0):%B %Y} so far",
        usage.ALL: "Usage: since the install",
    }
    for period, name in names.items():
        facts = usage.page(period)["report"]
        assert facts["file"] == name and facts["title"] == titles[period]
    facts = usage.page(usage.A_MONTH, f"{month:%Y-%m}")["report"]
    assert facts["file"] == f"usage-{month:%Y-%m}.docx"
    assert facts["title"] == f"Usage: {month:%B %Y}"
    # A month runs from its first day to its last.
    last = usage.after(month) - timedelta(days=1)
    assert facts["days"] == f"1 {month:%B %Y} to {last.day} {last:%B %Y}"


def test_the_report_holds_the_pages_figures(three_months):
    shown = usage.page(usage.TWELVE)
    said = words_of(usage_report.word(shown, made_by="Asker Admin"))
    assert "Usage: the last 12 months" in said
    assert "by Asker Admin" in said and "Counts only." in said
    for part in (
        "In short",
        "Hours transcribed, month by month",
        "What was transcribed",
        "Which parts of the app are used",
        "The AI assistant",
        "Disk, and what went wrong",
        "How these figures are counted",
    ):
        assert part in said, part
    # Every top figure of the page, in the page's words.
    for tile in shown["tiles"]:
        assert tile["figure"] in said and tile["words"] in said
    assert f"{back(0):%B %Y}, so far" in said
    assert "Body camera" in said and "Jail call" in said
    assert f"Spoken: {shown['languages']}." in said
    assert "Chat questions" in said and "Summaries written" in said
    assert "Vision's own work on videos, a call each: 2,700 descriptions" in said
    assert "Calls that failed: 6 (0.2% of every call), most often the engine" in said
    assert "Recordings hold 120 GB of 1000 GB" in said
    assert "growing about 10 GB a month: about 12 months of room" in said
    assert "Uploads refused: 3 (10%). Transcriptions that failed: 3." in said
    assert "The app sent it nowhere." in said


def test_a_months_report_is_that_month(three_months):
    month = back(2)
    shown = usage.page(usage.A_MONTH, f"{month:%Y-%m}")
    said = words_of(usage_report.word(shown, made_by="asker"))
    assert f"Usage: {month:%B %Y}" in said
    assert f"1 {month:%B %Y} to " in said
    assert "people used the app\n" in said and "typical month" not in said
    assert f"at least once in {month:%B %Y}, of 3" in said
    assert "free, as it stands today." in said and "growing about" not in said


def test_the_report_carries_no_marking_of_privilege(three_months):
    settings_store.set_to("export_marking", "PRIVILEGED AND CONFIDENTIAL")
    body = usage_report.word(usage.page(usage.TWELVE), made_by="asker")
    assert "PRIVILEGED" not in words_of(body)
    document = Document(BytesIO(body))
    head = document.sections[0].header.paragraphs[0].text
    assert head == "Usage: the last 12 months"
    foot = document.sections[0].footer.paragraphs[0].text
    assert foot.startswith("Usage report    Page ") and "Gideon Transcribe" in foot


def test_a_part_with_nothing_is_left_out(db):
    counted(0, types={}, languages={}, ai={}, ai_failed=0, ai_reasons={})
    said = words_of(usage_report.word(usage.page(usage.MONTH), made_by="asker"))
    assert "What was transcribed" not in said
    assert "The AI assistant" not in said
    # No level was counted, so the disk has no sentence; what went wrong has.
    assert "Recordings hold" not in said and "Uploads refused: 1" in said


def test_a_month_that_ended_before_the_first_count_says_it_may_be_low(db):
    counted(0)
    row = counted(1)
    row.first_counted = usage.span(back(0))[0] + timedelta(days=3)
    row.save()
    shown = usage.page(usage.A_MONTH, f"{back(1):%Y-%m}")
    assert shown["late"]
    said = words_of(usage_report.word(shown, made_by="asker"))
    assert "so they may be low." in said


def test_the_download_is_the_admins_alone_and_writes_no_audit_row(
    client, admin, person, three_months
):
    signed_in(client, person)
    answer = client.get(reverse("panel-usage-report"))
    assert answer.status_code == 302 and answer.url == reverse("home")
    signed_in(client, admin)
    month = back(1)
    before = Row.objects.count()
    answer = client.get(
        reverse("panel-usage-report") + f"?period=a-month&month={month:%Y-%m}"
    )
    # Counts only: as opening the page, no reading of anybody's work.
    assert Row.objects.count() == before
    assert answer.status_code == 200
    assert answer["Content-Type"].endswith("wordprocessingml.document")
    assert f"usage-{month:%Y-%m}.docx" in answer["Content-Disposition"]
    assert "no-store" in answer["Cache-Control"]
    said = words_of(answer.content)
    assert f"Usage: {month:%B %Y}" in said and "by asker" in said
    assert "Ana Alvarez" not in said


def test_before_the_first_count_there_is_no_report(client, admin):
    signed_in(client, admin)
    answer = client.get(reverse("panel-usage-report"))
    assert answer.status_code == 302 and answer.url == reverse("panel-usage")

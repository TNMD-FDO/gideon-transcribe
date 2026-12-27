"""The Usage report (Phase 13 chapter 16, v1.313.0): the Usage page as one
Word document, for the period the page is showing.

The report is the page. It is written from what `usage.page` hands the page
and from nothing else, so no figure is worked out here and the two cannot
disagree. Counts only, as the page: no Recording's name, no Case's name, no
word that was said, no question that was asked, no person and no Unit.

Two things set it apart from the app's other Word documents. Its bars are
drawn in the document itself, as shaded runs in a table's cell, so the page
prints as it reads and no picture file is made. And its running head is the
title alone, without the office's marking: it holds counts, not a client's
material, and it is made to be handed to somebody outside the Case work.
"""

from __future__ import annotations

from io import BytesIO

from django.utils import timezone

# The bars' two shades, as Word takes them: the app's accent, and a lighter
# one for the month so far and for what the page draws grey.
ACCENT = "1F5F7A"
SOFT = "A9C4D1"
RULE = "C9CED6"
# A full bar, in the small no-break spaces it is made of, and the widths of
# a table of name, figure and bar, in inches across the page.
BAR = 150
WIDTHS = (1.6, 0.8, 4.1)

COUNTS_ONLY = (
    "Counts only. This report holds no recording's or case's name, no word that "
    "was said, no question that was asked, and nothing about who did what."
)
HOW = (
    "The app counts its own use once a night and keeps the counts for good, so "
    "a case that has since been removed, or an audit log that has since been "
    "cleared, does not change a past month.",
    "People are counted a month at a time, as a number; the app keeps no "
    "record of who.",
    "This document was made on the office's own server from those counts and "
    "downloaded by the Admin named above. The app sent it nowhere.",
)


def word(shown: dict, made_by: str) -> bytes:
    """The report, from what the Usage page is drawn with."""
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Inches, Pt, RGBColor

    from core import exports, reports, usage
    from core.comparison_word import _rule, _Writer

    def when(moment) -> str:
        return f"{usage.day_words(moment)} {moment:%H:%M}"

    grey = RGBColor(0x66, 0x6B, 0x73)
    facts = shown["report"]
    document = exports._open_record_document()
    exports._office_head(document)
    heading = document.add_paragraph(facts["title"])
    heading.alignment = WD_ALIGN_PARAGRAPH.CENTER
    heading.runs[0].bold = True
    heading.runs[0].font.size = Pt(20)
    now = timezone.localtime()
    exports._facts(
        document,
        [
            ("Period", facts["days"]),
            ("Last counted", when(shown["last_count"])),
            ("Made", f"{when(now)} by {made_by}"),
            ("Release", reports.release()),
        ],
        Inches,
    )
    page = _Writer(document, {})
    page.small(COUNTS_ONLY, after=2)

    def shade(run, colour: str) -> None:
        mark = OxmlElement("w:shd")
        mark.set(qn("w:val"), "clear")
        mark.set(qn("w:color"), "auto")
        mark.set(qn("w:fill"), colour)
        run._r.get_or_add_rPr().append(mark)

    def bars(heads: tuple, rows: list[tuple], more: bool = False) -> None:
        """A table with a bar for each line: the name, the figure, and a bar
        as long as its share of the longest (0 to 100), soft where told. A
        name may be set in bold, and `more` says a sentence about the table
        follows it, which is then kept on the table's page."""
        made = document.add_table(rows=1, cols=3)
        made.autofit = False
        for at, words in enumerate(heads):
            cell = made.rows[0].cells[at]
            cell.width = Inches(WIDTHS[at])
            line = cell.paragraphs[0]
            run = line.add_run(words.upper())
            run.font.size = Pt(8)
            run.font.color.rgb = grey
            run.bold = True
            if at == 1:
                line.alignment = WD_ALIGN_PARAGRAPH.RIGHT
            _rule(line, "bottom", RULE, size=6, space=2)
            page.space(line, after=2, keep=True)
        for row, (words, figure, share, soft, *strong) in enumerate(rows):
            cells = made.add_row().cells
            for at, cell in enumerate(cells):
                cell.width = Inches(WIDTHS[at])
                # A table stays whole, under its heading, on one page.
                keep = more or row < len(rows) - 1
                page.space(cell.paragraphs[0], after=1, keep=keep)
            for at, said in enumerate((words, figure)):
                run = cells[at].paragraphs[0].add_run(said)
                run.font.size = Pt(10)
                run.bold = bool(strong and strong[0])
            cells[1].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.RIGHT
            if share > 0:
                bar = (
                    cells[2]
                    .paragraphs[0]
                    .add_run("\u00a0" * max(1, round(share * BAR / 100)))
                )
                bar.font.size = Pt(7)
                shade(bar, SOFT if soft else ACCENT)
        page.gap(4)
        # The gap is a line of its own, so it too holds on to what follows.
        document.paragraphs[-1].paragraph_format.keep_with_next = more

    def sentence(words: str) -> None:
        page.space(document.add_paragraph(words), after=3)

    # In short: the page's top figures, a line each.
    page.part("In short", ACCENT)
    short = document.add_table(rows=0, cols=3)
    short.autofit = False
    for one in shown["tiles"]:
        cells = short.add_row().cells
        for cell, width in zip(cells, (1.2, 3.1, 2.2), strict=True):
            cell.width = Inches(width)
            page.space(cell.paragraphs[0], after=2)
        figure = cells[0].paragraphs[0].add_run(one["figure"])
        figure.bold = True
        figure.font.size = Pt(15)
        cells[1].paragraphs[0].add_run(one["words"])
        page.quiet(cells[2].paragraphs[0].add_run(one.get("more") or ""))
    page.gap(4)

    # Hours transcribed, month by month: the page's twelve bars, as lines.
    page.part("Hours transcribed, month by month", ACCENT)
    bars(
        ("Month", "Hours", ""),
        [
            (
                one["title"] + (", so far" if one["now"] else ""),
                one["figure"] or "0",
                one["height"],
                one["now"],
                one.get("here"),
            )
            for one in shown["months"]
        ],
        more=bool(shown.get("late")),
    )
    if shown.get("late"):
        page.small(
            "Months that had ended before the first count on "
            f"{usage.day_words(shown['first_count'])} were counted from what the "
            "server still held that day, so they may be low.",
            italic=False,
        )

    if shown.get("types"):
        page.part("What was transcribed", ACCENT, "by Recording type")
        bars(
            ("Type", "Hours", ""),
            [
                (
                    one["words"],
                    one["figure"].removesuffix(" h"),
                    one["width"],
                    one["quiet"],
                )
                for one in shown["types"]
            ],
            more=bool(shown.get("languages")),
        )
        if shown.get("languages"):
            page.small(
                f"Spoken: {shown['languages']}."
                + (
                    f" Translated to English: {shown['translated']}."
                    if shown.get("translated")
                    else ""
                ),
                italic=False,
            )

    if shown.get("parts_month"):
        page.part(
            "Which parts of the app are used",
            ACCENT,
            f"people who used each at least once in {shown['parts_month']}, "
            f"of {shown['parts_people']}",
        )
        bars(
            ("Part", "People", ""),
            [
                (one["words"], one["figure"].split(" ")[0], one["width"], one["quiet"])
                for one in shown["parts"]
            ],
            more=True,
        )
        page.small(
            f"{shown['marked']} are counted from "
            f"{usage.day_words(shown['first_count'])}; the app kept no record of "
            "them before.",
            italic=False,
        )

    if shown.get("ai"):
        page.part("The AI assistant", ACCENT)
        bars(
            ("Kind", "Count", ""),
            [
                (one["words"], one["figure"], one["width"], one["quiet"])
                for one in shown["ai"]
            ],
            more=True,
        )
        said = shown["ai_words"]
        words = (
            f"Typical time for a chat answer: {said['chat_typical']}. "
            if said.get("chat_typical")
            else ""
        )
        words += f"Calls that failed: {said['failed']}"
        if said.get("failed_share"):
            words += f" ({said['failed_share']} of every call)"
        if said.get("reason"):
            words += f", most often {said['reason']}"
        page.small(words + ".", italic=False, keep=bool(shown.get("ai_behind")))
        if shown.get("ai_behind"):
            page.small(
                f"Vision's own work on videos, a call each: {shown['ai_behind']}.",
                italic=False,
            )

    ep = shown.get("endpoints")
    if ep:
        # The Endpoint's part (Phase 13 chapter 17): the calls, the sound,
        # the typical answer and the refusals; a line for each Service; and
        # the calls month by month.
        page.part("Endpoints", ACCENT, "other programs in the office, by service")
        if ep["calls"]:
            words = (
                f"{ep['calls_words']} call{'' if ep['calls'] == 1 else 's'} from "
                f"{ep['how_many']} service{'' if ep['how_many'] == 1 else 's'}, "
                f"{ep['sound']} of sound in all."
            )
            if ep.get("typical"):
                words += f" Typical time for an answer: {ep['typical']}."
            words += f" Refused: {ep['refused']}"
            if ep.get("refused_share"):
                words += f" ({ep['refused_share']} of every call)"
            if ep.get("reason"):
                words += f", most often {ep['reason']}"
            words += "."
        else:
            words = "No service called in this period."
        if ep.get("keyless"):
            words += (
                " Calls with no key or a wrong key, which belong to no service: "
                f"{ep['keyless']}."
            )
        sentence(words)
        if ep["bars"]:
            bars(
                ("Service", "Calls", ""),
                [
                    (one["words"], one["figure"], one["width"], one["quiet"])
                    for one in ep["bars"]
                ],
                more=True,
            )
            for at, one in enumerate(ep["services"]):
                said = (
                    f"{one['name']}: {one['answered']} answered, "
                    f"{one['refused']} refused"
                )
                if one["why"]:
                    said += f" (most often {one['why']})"
                said += f"; {one['sound']} of sound"
                if one["typical"]:
                    said += f"; typical answer {one['typical']}"
                if one["models"]:
                    said += f"; {one['models']}"
                page.small(said + ".", italic=False, keep=at < len(ep["services"]) - 1)
        bars(
            ("Month", "Calls", ""),
            [
                (
                    one["title"] + (", so far" if one["now"] else ""),
                    one["figure"] or "0",
                    one["height"],
                    one["now"],
                    one.get("here"),
                )
                for one in ep["months"]
            ],
            more=True,
        )
        page.small(
            f"The endpoint was first turned on on {usage.day_words(ep['first_on'])}. "
            "A call is one sound file sent by a service and answered or refused. "
            "A service is a program, not a person, so it is named; one that has "
            "been removed keeps its count under its name.",
            italic=False,
        )

    page.part("Disk, and what went wrong", ACCENT)
    disk = shown.get("disk") or {}
    if disk:
        words = f"Recordings hold {disk['held']}"
        if disk.get("total"):
            words += f" of {disk['total']}"
        if disk.get("free"):
            words += f", with {disk['free']} free"
        if disk.get("today"):
            words += ", as it stands today."
        elif disk.get("growth"):
            words += f", growing about {disk['growth']} a month"
            words += (
                f": {disk['room']} of room at this rate." if disk.get("room") else "."
            )
        elif disk.get("steps"):
            words += ". Not growing over the last months counted."
        else:
            words += "."
        sentence(words)
    wrong = shown["wrong"]
    sentence(
        f"Uploads refused: {wrong['refused']}"
        + (f" ({wrong['refused_share']})" if wrong.get("refused_share") else "")
        + f". Transcriptions that failed: {wrong['jobs_failed']}."
    )

    page.part("How these figures are counted", ACCENT)
    for words in HOW:
        sentence(words)

    # The running head is the title alone, with no marking of privilege; the
    # foot is the page of pages and the day the report was made.
    for section in document.sections:
        section.header.is_linked_to_previous = False
        section.footer.is_linked_to_previous = False
        above = section.header.paragraphs[0]
        above.text = facts["title"]
        above.alignment = WD_ALIGN_PARAGRAPH.CENTER
        for run in above.runs:
            run.font.size = Pt(8)
            run.font.color.rgb = RGBColor(0x55, 0x55, 0x55)
        below = section.footer.paragraphs[0]
        below.alignment = WD_ALIGN_PARAGRAPH.CENTER
        exports._page_of_pages(below, "Usage report", Pt, RGBColor)

    out = BytesIO()
    document.save(out)
    return out.getvalue()

"""Comparison to Word for a whole case read by claim (Phase 13 chapter 5,
v1.250.0).

The document reads down the page: the facts, what to look at first, the
claims a recording says otherwise on in full (the report's own words, then
each reading with a still of its recording at the moment and the record's
lines), the claims the recordings agree on a line a reading, the claims on no
recording, and last how it was read. v1.249.0 printed one table of six
columns, three of them long, so every row was a tall stack of narrow cells
and the claims that matter looked like the ones that do not.

A comparison against an incident or one camera, and one made before
v1.249.0, keeps the table (comparison.word).

From v1.253.0 (Phase 13 chapter 8) the claims on no recording are two parts,
An officer says so and Not found, and a claim says what it was asked of the
recordings as, what the report's own word for it was, what a reading that
shows it is apart from it on, and the words it was searched for by. A
comparison made before then keeps its one part, On no recording.
"""

from __future__ import annotations

import contextlib
import io
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from django.conf import settings
from django.utils import timezone

from core import claims as claims_of
from core import settings_store

STILL_HEIGHT = 360
# A still beside a reading that says otherwise, and the smaller one beside a
# claim the recordings agree on.
WIDE_INCHES = 2.3
SMALL_INCHES = 1.6
CUTTERS = 4
PAGE_INCHES = 6.5
# The rule under a part's heading, by its mark, and the rule beside a line.
RULES = {
    "differs": "B45309",
    "agrees": "2F7D4F",
    "officer_says_so": "0F5E86",
    "not_found": "6B7280",
    "not_on_camera": "6B7280",
}
QUIET_RULE = "C9CED6"
BASIS_WORDS = {
    "picture": "from the picture",
    "person": "from what a person says",
    "officer": "an officer's words",
}
NOTICE = (
    "The report is the officer's account and the recordings are the record; "
    "a description of the picture is a description. Each claim was read "
    "off the report once and asked of every recording; a recording that "
    "holds another moment was not there. "
)
NOTICE_STILLS = (
    "A still is one frame of the recording at the moment named and may not "
    "hold the whole of an act. "
)
NOTICE_END = "A person marks the claims. Not a legal conclusion."


def stills_on() -> bool:
    return bool(settings_store.get("documents_compare_stills"))


def stills_most() -> int:
    return int(settings_store.get("documents_compare_stills_most") or 0)


# The words ---------------------------------------------------------------------------


def into(at) -> str:
    """How far into the recording, as a player shows it: 3:24, 1:02:05."""
    seconds = int(float(at or 0))
    hours, rest = divmod(seconds, 3600)
    minutes, secs = divmod(rest, 60)
    return f"{hours}:{minutes:02d}:{secs:02d}" if hours else f"{minutes}:{secs:02d}"


def where(row: dict) -> str:
    """The recording and the moment: the clock where the recording has one,
    and how far in, so the file alone is enough to find it."""
    name = row.get("recording", "")
    clock = row.get("clock_words") or ""
    if row.get("at") is None:
        return name
    if not clock or " into " in clock:
        return f"{name}, {into(row['at'])} in"
    return f"{name}, {clock} ({into(row['at'])} in)"


def _aside_why(row: dict) -> str:
    """Why a reading is set aside, as the document says it."""
    if row.get("dismissed"):
        return "by a person"
    return claims_of.aside_of(row) or "set aside"


def _count(number: int, one: str, many: str) -> str:
    return f"{number} {one if number == 1 else many}"


def in_short(
    differs: int, agrees: int, none: int, officer: int | None = None
) -> tuple[str, str, str]:
    """The opening sentence in three runs, the middle one in bold. With
    `officer`, the claims on no recording are told as two (v1.253.0): those
    an officer says, and those nothing was found for; without it, as the one
    a comparison made before then keeps."""
    total = differs + agrees + none + (officer or 0)
    first = f"{_count(total, 'claim was', 'claims were')} read off the report: "
    if officer is None:
        return (
            first,
            _count(differs, "differs", "differ"),
            f", {_count(agrees, 'agrees', 'agree')}, "
            f"{_count(none, 'is', 'are')} on no recording.",
        )
    return (
        first,
        _count(differs, "differs", "differ"),
        f", {_count(agrees, 'agrees', 'agree')}, "
        f"{_count(officer, 'rests', 'rest')} on an officer's word alone, "
        f"and nothing was found for {none}.",
    )


def decision_words(claim: dict) -> str:
    """A person's decision on a claim, as the document says it under the
    claim (Phase 13 chapter 9, v1.254.0): who, the day, the mark, the app's
    own mark where the person decided otherwise, and their words. Nothing
    for a claim that carries the app's mark alone."""
    from core import comparison as comparisons

    told = comparisons.decided_json(claim)
    if told is None:
        return ""
    words = f"Decided by {told['by']}, {told['when']}: {told['as_words']}"
    if told["otherwise"]:
        app = comparisons.MARK_WORDS.get(claims_of.app_mark(claim), "")
        words += f" (the app marked it {app})"
    words += "."
    if told["why"]:
        words += f" \u201c{told['why']}\u201d"
    if told["was"]:
        words += (
            " Decided when the claim read: "
            f"\u201c{told['was']}\u201d; not yet looked at again."
        )
    elif told["moved"]:
        words += (
            f" The app's mark was {told['then_words']} when this was decided; "
            "not yet looked at again."
        )
    if told["worded"] and not told["was"]:
        words += f" Decided when the claim read: \u201c{told['worded']}\u201d."
    return words


def decided_line(claims: list[dict]) -> str:
    """In short, how far a person has got: nothing when no claim is decided."""
    from core import comparison as comparisons

    told = [comparisons.decided_json(one) for one in claims]
    decided = [one for one in told if one is not None]
    if not decided:
        return ""
    otherwise = sum(1 for one in decided if one["otherwise"])
    left = len(claims) - len(decided)
    words = (
        f" A person has decided {len(decided)} of the "
        f"{_count(len(claims), 'claim', 'claims')}"
    )
    if otherwise:
        words += f", {otherwise} otherwise than the app"
    words += (
        "; each says so under it."
        if not left
        else f"; the other {left} "
        f"{'carries' if left == 1 else 'carry'} the app's mark alone."
    )
    return words


def _why(row: dict) -> str:
    """A reading's why, with what it is apart from the claim on and who or
    what found it when it was not the recording's own reading."""
    words = row.get("why") or ""
    apart = claims_of.apart_said(row)
    if apart:
        words += f" {apart}."
    if row.get("by_hand"):
        words += f" Found by {row['by_hand']}."
    elif row.get("looked"):
        words += " Found by searching again."
    return words.strip()


# The stills --------------------------------------------------------------------------


def _wanted(by: dict, rows_of: dict) -> list[dict]:
    """The readings a still is cut for, in the order the limit is spent: each
    standing reading that says otherwise or shows a claim that differs, then
    the first reading that shows each claim the recordings agree on. Never a
    reading set aside, and never one that is an officer's words alone."""
    seen = (claims_of.STATE_OTHERWISE, claims_of.STATE_SHOWS)
    wanted = []
    for claim in by["differs"]:
        for state in seen:
            wanted += [
                one
                for one in rows_of[claim["id"]]
                if claims_of.state_of(one) == state and one.get("at") is not None
            ]
    for claim in by["agrees"]:
        wanted += [
            one
            for one in rows_of[claim["id"]]
            if claims_of.state_of(one) == claims_of.STATE_SHOWS
            and one.get("at") is not None
        ][:1]
    return wanted


def cut_stills(case, wanted: list[dict], folder: Path) -> tuple[dict, int]:
    """A still for each wanted reading on a video of the case, up to the
    office's limit; and how many went without one for the limit. A frame
    that cannot be cut leaves its reading without a picture, and the
    document still prints."""
    from core import media
    from core.recordings import Recording
    from core.timeline_report import _as_jfif

    if not wanted or not stills_on():
        return {}, 0
    recordings = {
        str(one.pk): one
        for one in Recording.objects.filter(
            case=case, pk__in={one.get("recording_id") for one in wanted}
        )
    }
    plan = []
    for row in wanted:
        recording = recordings.get(str(row.get("recording_id")))
        source = recording.playback_path() if recording is not None else None
        if source is None or Path(source).suffix != ".mp4":
            continue
        plan.append((row["id"], Path(source), float(row["at"])))
    most = stills_most()
    left_out = max(0, len(plan) - most)
    plan = plan[:most]

    def one(item):
        index, (key, source, at) = item
        target = folder / f"still-{index}"
        target.mkdir(parents=True, exist_ok=True)
        try:
            written = media.grab_frames(source, target, [at], height=STILL_HEIGHT)
            if written:
                _as_jfif(written[0])
                return key, written[0]
        except Exception:  # noqa: BLE001 - a still is never worth failing the export
            return key, None
        return key, None

    if not plan:
        return {}, left_out
    with ThreadPoolExecutor(max_workers=CUTTERS) as pool:
        cut = dict(pool.map(one, enumerate(plan)))
    return {key: still for key, still in cut.items() if still is not None}, left_out


# The page's pieces -------------------------------------------------------------------


def _rule(paragraph, side: str, colour: str, size: int = 8, space: int = 4) -> None:
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    props = paragraph._p.get_or_add_pPr()
    box = props.find(qn("w:pBdr"))
    if box is None:
        box = OxmlElement("w:pBdr")
        props.append(box)
    edge = OxmlElement(f"w:{side}")
    edge.set(qn("w:val"), "single")
    edge.set(qn("w:sz"), str(size))
    edge.set(qn("w:space"), str(space))
    edge.set(qn("w:color"), colour)
    box.append(edge)


class _Writer:
    """The document being written, with the few shapes the page is made of."""

    def __init__(self, doc, stills: dict) -> None:
        from docx.shared import Inches, Pt, RGBColor

        self.doc = doc
        self.stills = stills
        self.Inches = Inches
        self.Pt = Pt
        self.grey = RGBColor(0x66, 0x6B, 0x73)

    def space(self, paragraph, before=0, after=4, left=0.0, keep=False):
        fmt = paragraph.paragraph_format
        fmt.space_before = self.Pt(before)
        fmt.space_after = self.Pt(after)
        if left:
            fmt.left_indent = self.Inches(left)
        fmt.keep_with_next = keep
        return paragraph

    def quiet(self, run):
        run.font.size = self.Pt(9.5)
        run.font.color.rgb = self.grey
        return run

    def small(self, words: str, left=0.0, italic=True, after=4, keep=False):
        line = self.doc.add_paragraph()
        self.quiet(line.add_run(words)).italic = italic
        return self.space(line, after=after, left=left, keep=keep)

    def part(self, words: str, colour: str, tail: str = "") -> None:
        line = self.doc.add_paragraph()
        run = line.add_run(words)
        run.bold = True
        run.font.size = self.Pt(14)
        if tail:
            self.quiet(line.add_run(f"   {tail}")).font.size = self.Pt(10)
        _rule(line, "bottom", colour, size=12, space=3)
        self.space(line, before=16, after=8, keep=True)

    def note(self, words: str, into=None, label: str = "Note: ") -> None:
        line = (into or self.doc).add_paragraph()
        line.add_run(label).bold = True
        line.add_run(words)
        self.space(line, before=2, after=4, left=0.0 if into is not None else 0.25)

    def beside(self, still, width: float):
        """A row of two cells without lines: the still at the left, the words
        at the right, kept on one page. A still Word will not take leaves
        its cell empty; the words matter more than the picture."""
        from docx.oxml import OxmlElement

        table = self.doc.add_table(rows=1, cols=2)
        table.autofit = False
        row = table.rows[0]
        row._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))
        left, right = row.cells
        left.width = self.Inches(width + 0.1)
        right.width = self.Inches(PAGE_INCHES - width - 0.1)
        picture = left.paragraphs[0]
        with contextlib.suppress(Exception):  # the words matter more
            picture.add_run().add_picture(str(still), width=self.Inches(width))
        self.space(picture, after=0)
        return right

    def gap(self, points: float = 4) -> None:
        """Two tables with nothing between them join into one in Word."""
        line = self.doc.add_paragraph()
        line.paragraph_format.space_before = self.Pt(0)
        line.paragraph_format.space_after = self.Pt(0)
        line.paragraph_format.line_spacing = self.Pt(points)

    def said(self, into, one: dict, left: float):
        """One line of the record: its clock, who, the words, beside a rule."""
        quote = into.add_paragraph()
        self.quiet(quote.add_run(f"{one.get('clock', '')}   "))
        if one.get("who"):
            who = quote.add_run(f"{one['who']}: ")
            who.bold = True
            who.font.size = self.Pt(9.5)
        quote.add_run(one.get("text", "")).font.size = self.Pt(9.5)
        _rule(quote, "left", QUIET_RULE, size=12, space=8)
        quote.paragraph_format.left_indent = self.Inches(left)
        return quote

    def reading(self, row: dict) -> None:
        """One reading in full: where and when, what it rests on, why, and
        the record's lines either side of the moment; its still at the left
        when one was cut."""
        still = self.stills.get(row.get("id"))
        lines = row.get("lines") or []
        if still is not None:
            body = self.beside(still, WIDE_INCHES)
            head = body.paragraphs[0]
        else:
            body = None
            head = self.doc.add_paragraph()
        head.add_run(where(row)).bold = True
        basis = BASIS_WORDS.get(row.get("basis") or "")
        if basis:
            self.quiet(head.add_run(f"   {basis}"))
        if body is not None:
            self.space(head, after=2)
            self.space(body.add_paragraph(_why(row)), after=4)
            for one in lines:
                self.space(self.said(body, one, 0.15), after=0)
            if row.get("note"):
                self.note(row["note"], into=body, label="Note on this moment: ")
            self.gap(6)
            return
        self.space(head, before=4, after=1, left=0.25, keep=True)
        why = self.doc.add_paragraph(_why(row))
        self.space(why, after=3, left=0.25, keep=bool(lines))
        for n, one in enumerate(lines):
            last = n == len(lines) - 1
            quote = self.said(self.doc, one, 0.5)
            self.space(quote, after=5 if last else 0, left=0.5, keep=not last)
        if row.get("note"):
            self.note(row["note"], label="Note on this moment: ")

    def of_claim(self, claim: dict) -> None:
        """Under a claim (v1.253.0): what the recordings were asked when a
        conclusion was left out of it, the report's own word, and the words
        it was searched for by when nothing was found. First of all, a
        person's decision on it (v1.254.0)."""
        said = decision_words(claim)
        if said:
            self.small(said, left=0.25, italic=False, after=2, keep=True)
        if claim.get("ask"):
            self.small(
                f"Asked of the recordings as: {claim['ask']}",
                left=0.25,
                italic=False,
                after=1,
                keep=True,
            )
        if claim.get("conclusion"):
            self.small(
                f"The report's conclusion, \u201c{claim['conclusion']}\u201d, is "
                "not something a recording can show; the readings say what was "
                "seen and said.",
                left=0.25,
                after=2,
                keep=True,
            )
        looked = claim.get("looked") or {}
        if looked.get("words") and claims_of.app_mark(claim) == "not_found":
            self.small(
                "Searched for: " + ", ".join(looked["words"]) + ".",
                left=0.25,
                after=2,
            )

    def aside(self, rows: list[dict]) -> None:
        if not rows:
            return
        said = "; ".join(f"{where(one)} ({_aside_why(one)})" for one in rows)
        self.small(
            f"Set aside, {_count(len(rows), 'reading', 'readings')}: {said}.",
            left=0.25,
        )


# The document ------------------------------------------------------------------------


def word(comparison, exported_by: str) -> bytes:
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Inches, Pt

    from core import comparison as comparisons
    from core import exports

    document = comparison.document
    case = comparison.case
    claims = [one for one in comparison.claims if one.get("mark")]
    kept = [one for one in claims if not one.get("dismissed")]
    gone = [one for one in claims if one.get("dismissed")]
    by = {mark: [one for one in kept if one["mark"] == mark] for mark in RULES}
    rows_of = {
        claim["id"]: [
            one for one in comparison.findings if one.get("claim_id") == claim["id"]
        ]
        for claim in claims
    }
    number = {}
    for mark in RULES:
        for claim in by[mark]:
            number[claim["id"]] = len(number) + 1
    scope = comparisons.scope_json(comparison, case)
    told = scope["words"] or "every recording with a transcript"
    told = told[:1].upper() + told[1:]

    doc = exports._open_record_document()
    exports._office_head(doc)
    heading = doc.add_paragraph(f"Comparison: {document.title}")
    heading.alignment = WD_ALIGN_PARAGRAPH.CENTER
    heading.runs[0].bold = True
    heading.runs[0].font.size = Pt(20)
    exports._facts(
        doc,
        [
            ("Case", case.name),
            ("Report", f"{document.title}, {document.pages_line()}"),
            ("Recordings", told),
            ("Claims", comparisons.claims_words(comparison.counts())),
            (
                "Written",
                f"{timezone.localtime(comparison.written_at):%d %B %Y %H:%M}"
                if comparison.written_at
                else "",
            ),
            ("Exported", f"{timezone.localtime():%d %B %Y %H:%M} by {exported_by}"),
        ],
        Inches,
    )

    Path(settings.SCRATCH_DIR).mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=str(settings.SCRATCH_DIR)) as folder:
        stills, left_out = cut_stills(case, _wanted(by, rows_of), Path(folder))
        page = _Writer(doc, stills)
        _in_short(page, by, rows_of, number, gone)
        _differs(page, by["differs"], rows_of, number)
        _agrees(page, by["agrees"], rows_of, number)
        _on_no_recording(
            page,
            by["officer_says_so"],
            rows_of,
            number,
            "An officer says so",
            "The report says these, and the only thing on the recordings read is "
            "an officer telling it.",
            RULES["officer_says_so"],
        )
        _on_no_recording(
            page,
            by["not_found"],
            rows_of,
            number,
            "Not found",
            "The report says these; nothing said or seen was found for them on "
            "the recordings read, by the words each names.",
            RULES["not_found"],
        )
        _on_no_recording(
            page,
            by["not_on_camera"],
            rows_of,
            number,
            "On no recording",
            "The report says these; no recording that was read shows them or "
            "says otherwise.",
            RULES["not_on_camera"],
        )
        _how_it_was_read(page, comparison, told, gone, len(stills), left_out)
        exports.stamp_pages(
            doc, f"{document.title}, {case.name}", "Comparison", document.title
        )
        holder = io.BytesIO()
        doc.save(holder)
    return holder.getvalue()


def _ref(claim: dict) -> str:
    return f"page {claim['page']}, paragraph {claim['n']}"


def _state(row: dict) -> str:
    return claims_of.state_of(row)


def _in_short(page: _Writer, by: dict, rows_of: dict, number: dict, gone) -> None:
    doc = page.doc
    head = doc.add_paragraph()
    run = head.add_run("In short")
    run.bold = True
    run.font.size = page.Pt(14)
    page.space(head, before=16, after=6, keep=True)
    if by["not_on_camera"]:
        first, bold, rest = in_short(
            len(by["differs"]), len(by["agrees"]), len(by["not_on_camera"])
        )
    else:
        first, bold, rest = in_short(
            len(by["differs"]),
            len(by["agrees"]),
            len(by["not_found"]),
            len(by["officer_says_so"]),
        )
    line = doc.add_paragraph()
    line.add_run(first)
    line.add_run(bold).bold = True
    line.add_run(rest)
    if gone:
        dismissed = _count(
            len(gone), "claim a person dismissed is", "claims a person dismissed are"
        )
        line.add_run(f" {dismissed} left out and named at the end.")
    line.add_run(decided_line([one for mark in by for one in by[mark]]))
    page.space(line, after=6, keep=bool(by["differs"]))
    if by["differs"]:
        page.space(doc.add_paragraph("To look at first:"), after=3, keep=True)
    for claim in by["differs"]:
        rows = rows_of[claim["id"]]
        best = next((one for one in rows if one.get("id") == claim.get("best")), None)
        if best is None or not claims_of.standing(best):
            best = next(
                (one for one in rows if _state(one) == claims_of.STATE_OTHERWISE),
                None,
            )
        item = doc.add_paragraph()
        item.add_run(f"{number[claim['id']]}.  {claim['claim']}. ").bold = True
        lead = claim.get("lead", "")
        decided = claims_of.decision_of(claim)
        if decided and decided.get("as") != claims_of.app_mark(claim):
            # The lead says what the app found; a person decided otherwise.
            item.add_run(f"Decided by {decided.get('by', '')}. ")
        elif lead:
            item.add_run(lead[:1].upper() + lead[1:] + ". ")
        if best is not None:
            item.add_run(f"Play {where(best)}.")
        page.space(item, after=3, left=0.25)


def _differs(page: _Writer, claims: list, rows_of: dict, number: dict) -> None:
    """The claims a recording says otherwise on, each in full."""
    if not claims:
        return
    doc = page.doc
    page.part(
        "Where the recordings say otherwise",
        RULES["differs"],
        _count(len(claims), "claim", "claims"),
    )
    for claim in claims:
        rows = rows_of[claim["id"]]
        title = doc.add_paragraph()
        run = title.add_run(f"{number[claim['id']]}.  {claim['claim']}")
        run.bold = True
        run.font.size = page.Pt(12)
        page.space(title, before=10, after=3, keep=True)
        page.small(f"The report, {_ref(claim)}", italic=False, after=1, keep=True)
        quote = doc.add_paragraph()
        quote.add_run(f"“{claim.get('paragraph', '')}”").italic = True
        page.space(quote, after=6, left=0.25, keep=True)
        page.of_claim(claim)
        page.small("The recordings", italic=False, after=2, keep=True)
        for want in (
            claims_of.STATE_OTHERWISE,
            claims_of.STATE_SHOWS,
            claims_of.STATE_OFFICER,
        ):
            for row in rows:
                if _state(row) == want:
                    page.reading(row)
        page.aside([one for one in rows if _state(one) == claims_of.STATE_ASIDE])
        if claim.get("note"):
            page.note(claim["note"])


def _against(page: _Writer, claim: dict, rows: list, printed: tuple) -> None:
    """A claim a person decided otherwise than the app stands under the
    person's mark, and that part prints only its own kind of reading. The
    standing readings the app's mark rested on are printed here, a line each,
    so the page shows what the decision was made against (v1.254.0)."""
    decided = claims_of.decision_of(claim)
    if not decided or decided.get("as") == claims_of.app_mark(claim):
        return
    words = {
        claims_of.STATE_OTHERWISE: "says otherwise",
        claims_of.STATE_SHOWS: "shows it",
    }
    for row in rows:
        state = _state(row)
        if state in words and state not in printed:
            page.small(
                f"{where(row)}, {words[state]}. {_why(row)}".strip(),
                left=0.25,
                italic=False,
            )


def _agrees(page: _Writer, claims: list, rows_of: dict, number: dict) -> None:
    """The claims the recordings agree on: the claim, a line a reading, and
    one still of the first reading that has one."""
    if not claims:
        return
    doc = page.doc
    page.part(
        "Where the recordings agree",
        RULES["agrees"],
        _count(len(claims), "claim", "claims"),
    )
    for claim in claims:
        rows = rows_of[claim["id"]]
        title = doc.add_paragraph()
        title.add_run(f"{number[claim['id']]}.  {claim['claim']}").bold = True
        page.quiet(title.add_run(f"   {_ref(claim)}"))
        page.space(title, before=8, after=2, keep=True)
        page.of_claim(claim)
        shown = [one for one in rows if _state(one) == claims_of.STATE_SHOWS]
        still = next(
            (page.stills[one["id"]] for one in shown if one.get("id") in page.stills),
            None,
        )
        body = page.beside(still, SMALL_INCHES) if still is not None else None
        for n, row in enumerate(shown):
            if body is None:
                item = doc.add_paragraph()
                page.space(item, after=2, left=0.25, keep=n < len(shown) - 1)
            else:
                item = body.paragraphs[0] if n == 0 else body.add_paragraph()
                page.space(item, after=3)
            item.add_run(where(row) + ". ").bold = True
            item.add_run(_why(row))
            if row.get("note"):
                item.add_run(f" Note on this moment: {row['note']}").italic = True
        if body is not None:
            page.gap(2)
        for row in rows:
            if _state(row) == claims_of.STATE_OFFICER:
                page.small(f"{where(row)}. {row.get('why') or ''}", left=0.25)
        _against(page, claim, rows, (claims_of.STATE_SHOWS,))
        page.aside([one for one in rows if _state(one) == claims_of.STATE_ASIDE])
        if claim.get("note"):
            page.note(claim["note"])


def _on_no_recording(
    page: _Writer,
    claims: list,
    rows_of: dict,
    number: dict,
    title: str,
    said: str,
    rule: str,
) -> None:
    """The claims no recording shows, a line each; an officer's say-so under
    its claim in the officer's words. Told as two parts from v1.253.0, An
    officer says so and Not found, and as one for a comparison made before."""
    if not claims:
        return
    doc = page.doc
    page.part(title, rule, _count(len(claims), "claim", "claims"))
    page.small(said, after=6, keep=True)
    for claim in claims:
        rows = rows_of[claim["id"]]
        item = doc.add_paragraph()
        item.add_run(f"{number[claim['id']]}.  {claim['claim']}").bold = True
        page.quiet(item.add_run(f"   {_ref(claim)}"))
        officer = [one for one in rows if _state(one) == claims_of.STATE_OFFICER]
        looked = (claim.get("looked") or {}).get("words")
        under = bool(
            officer
            or claim.get("note")
            or claim.get("ask")
            or decision_words(claim)
            or (looked and claims_of.app_mark(claim) == "not_found")
        )
        page.space(item, after=1 if under else 5, keep=under)
        page.of_claim(claim)
        for row in officer:
            page.small(f"{where(row)}. {row.get('why') or ''}", left=0.25)
        _against(page, claim, rows, ())
        page.aside([one for one in rows if _state(one) == claims_of.STATE_ASIDE])
        if claim.get("note"):
            page.note(claim["note"])


def comparisons_decided(entry: dict) -> str:
    """A decision that found no claim after Compare again, in a few words."""
    from core import comparison as comparisons

    told = comparisons.decided_json({"decided": entry.get("decided"), "mark": ""})
    readings = len(entry.get("readings") or [])
    words = (
        f"decided {told['as_words']} by {told['by']}, {told['when']}" if told else ""
    )
    if readings:
        words += (", " if words else "") + _count(
            readings, "reading a person found", "readings a person found"
        )
    return words


def _how_it_was_read(
    page: _Writer, comparison, told: str, gone: list, stills: int, left_out: int
) -> None:
    """The housekeeping, last: what was read, what was set aside, the stills,
    the claims a person dismissed, and the notice."""
    doc = page.doc
    head = doc.add_paragraph()
    run = head.add_run("How this was read")
    run.bold = True
    run.font.size = page.Pt(14)
    _rule(head, "bottom", QUIET_RULE, size=8, space=3)
    page.space(head, before=18, after=6, keep=True)
    used = comparison.cameras_used or []
    look = comparison.together or {}
    facts = [
        f"Recordings read ({len(used)}): {', '.join(used) or 'none'}.",
        f"{told}.",
    ]
    if look.get("claims"):
        aside = int(look.get("aside") or 0)
        facts.append(
            f"Read again: {_count(look['claims'], 'claim', 'claims')} a recording "
            "spoke against, with every recording's lines together; "
            f"{_count(aside, 'reading', 'readings')} set aside."
        )
    searched = look.get("searched") or {}
    if searched.get("claims"):
        facts.append(
            f"Searched again: {_count(searched['claims'], 'claim', 'claims')} "
            "with nothing found, by the claim's words and other words for the "
            "same thing in the recordings read; "
            f"{_count(int(searched.get('found') or 0), 'reading', 'readings')} "
            "found that way."
        )
    if stills or left_out:
        words = f"Stills: {stills}, each one frame of its recording at the moment named"
        if left_out:
            words += (
                f"; {_count(left_out, 'more reading is', 'more readings are')} "
                f"without one, since the document carries at most {stills_most()}"
            )
        facts.append(words + ".")
    facts.append(
        "Each claim stands under its mark: the app's, or a person's decision "
        "where one was made, which then says the app's own mark beside it."
    )
    waiting = (comparison.carried or {}).get("unmatched") or []
    if waiting:
        told = []
        for entry in waiting:
            decided = comparisons_decided(entry)
            told.append(
                f"{entry.get('claim', '')} (page {entry.get('page')}, paragraph "
                f"{entry.get('n')})" + (f": {decided}" if decided else "")
            )
        facts.append(
            "Decided or found by a person before Compare again, on claims that "
            "were not read this time, and so not above: " + "; ".join(told) + "."
        )
    facts.append(
        "Dismissed by a person and left out above: "
        + ("; ".join(f"{one['claim']} ({_ref(one)})" for one in gone) or "none")
        + "."
    )
    for words in facts:
        page.space(doc.add_paragraph(words, style="List Bullet"), after=2)
    notice = doc.add_paragraph()
    said = NOTICE + (NOTICE_STILLS if stills else "") + NOTICE_END
    notice.add_run(said).italic = True
    page.space(notice, before=8, after=0)

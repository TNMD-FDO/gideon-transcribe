"""Making a Compilation's file, and everything one is downloaded as.

Phase 13 chapter 11. The join runs on the media worker, one Compilation at a
time, never in the serial Queue. It is made from the Clips' own files: each
is fitted and encoded once to a part, each card is a part, and the parts are
joined without encoding again (docs/research/compilation.md). What comes down
with it, the list of its Clips as a Word document and the captions as a file,
is built from the row's own copy, so it reads the same whatever has happened
to the Clips since.
"""

from __future__ import annotations

import io
import logging
import os
import tempfile
import textwrap
import time
import zipfile
from pathlib import Path

from django.conf import settings
from django.utils import timezone

from core import audit, exports, media
from core.clips import Clip, RenderState, spell
from core.compilations import CARD_SECONDS, LEAD_SECONDS, Compilation, clock

log = logging.getLogger("transcribe.compilations")

FAILED = media.JOIN_FAILED
# The whole render fails after the Compilation's length plus five minutes and
# half a minute for each Clip.
EXTRA_SECONDS = 5 * 60
EACH_SECONDS = 30
# A card's title is wrapped to three lines at most.
TITLE_LINES = 3
WHERE_LINES = 2


def timeout_for(compilation: Compilation) -> int:
    return (
        int(compilation.seconds)
        + EXTRA_SECONDS
        + EACH_SECONDS * len(compilation.parts or [])
    )


def card_words(number: int, total: int, part: dict, sound_only: bool) -> list:
    """A card's lines as (words, size, dim): "2 of 6", the title (wrapped),
    what the Clip is from, its day and span, and "sound only" on the card a
    Clip of sound alone plays under."""
    most = media.CARD_LINE_MOST
    lines = [(f"{number} of {total}", 22, True)]
    title = " ".join(str(part.get("title", "")).split()) or "Clip"
    # A long title or name is cut at a word, and says so with three dots,
    # never in the middle of one.
    for line in textwrap.wrap(
        title, width=most, max_lines=TITLE_LINES, placeholder=" ..."
    ):
        lines.append((line, 40, False))
    where = " ".join(str(part.get("where", "")).split())
    for line in textwrap.wrap(
        where, width=most + 20, max_lines=WHERE_LINES, placeholder=" ..."
    ):
        lines.append((line, 24, False))
    when = ", ".join(
        one for one in (part.get("short", ""), part.get("span", "")) if one
    )
    if when:
        lines.append((when, 22, True))
    if sound_only:
        lines.append(("sound only", 20, True))
    return lines


def title_words(compilation: Compilation) -> list:
    """The title card's lines as (words, size, dim): the title (wrapped),
    the second line if the person typed one, and how many Clips and how
    long. Nothing else: not the Case's name, and no name of a person."""
    most = media.CARD_LINE_MOST
    lines = []
    title = " ".join(str(compilation.title or "").split()) or "Compilation"
    for line in textwrap.wrap(
        title, width=most, max_lines=TITLE_LINES, placeholder=" ..."
    ):
        lines.append((line, 40, False))
    own = " ".join(str(compilation.title_line or "").split())
    for line in textwrap.wrap(
        own, width=most + 20, max_lines=WHERE_LINES, placeholder=" ..."
    ):
        lines.append((line, 24, False))
    lines.append((f"{compilation.count_words}, {spell(compilation.seconds)}", 22, True))
    return lines


def _at_step(compilation: Compilation, step: int) -> None:
    """Write how far along the making is, for the page that waits on it."""
    Compilation.objects.filter(pk=compilation.pk).update(step=step)
    compilation.step = step


def _card_lines(folder: Path, stem: str, words: list) -> list[media.CardLine]:
    """The lines written to files of their own, so that no title ever passes
    through a filter string."""
    lines = []
    for index, (text, size, dim) in enumerate(words):
        path = folder / f"{stem}-{index}.txt"
        path.write_text(text, encoding="utf-8")
        lines.append(media.CardLine(file=path, size=size, dim=dim))
    return lines


def render(compilation: Compilation) -> Compilation:
    """Join the file, and say plainly if it could not be joined."""
    from core import clip_work

    parts = compilation.parts or []
    found = {
        str(clip.pk): clip
        for clip in Clip.objects.filter(
            pk__in=[part.get("clip") for part in parts],
            recording__case_id=compilation.case_id,
        ).select_related("recording", "recording__transcript")
    }
    for part in parts:
        clip = found.get(str(part.get("clip")))
        if clip is None:
            return _failed(compilation, "a clip in it is no longer in the case")
        if clip.state != RenderState.READY or not clip.path.exists():
            return _failed(compilation, "a clip in it has no file to join")
    if len(parts) < 2:
        return _failed(compilation, "there are fewer than two clips in it")

    compilation.state = RenderState.RENDERING
    compilation.step = 0
    compilation.save(update_fields=["state", "step"])

    deadline = time.monotonic() + timeout_for(compilation)

    def left(most: int) -> int:
        """What a step may take: its own allowance, or what is left of the
        whole render's, whichever is less."""
        remaining = int(deadline - time.monotonic())
        if remaining <= 0:
            raise media.MediaError("This compilation took too long to make.", FAILED)
        return min(most, remaining)

    compilation.folder.mkdir(parents=True, exist_ok=True)
    partial = compilation.folder / f"{compilation.id}.partial.mp4"
    Path(settings.SCRATCH_DIR).mkdir(parents=True, exist_ok=True)
    try:
        with tempfile.TemporaryDirectory(
            prefix="join-", dir=str(settings.SCRATCH_DIR)
        ) as name:
            folder = Path(name)
            made: list[Path] = []
            total = len(parts)
            if compilation.title_card:
                # The title card is part of the Clip it comes before.
                _at_step(compilation, 1)
                target = folder / f"part-{len(made):03d}.ts"
                lines = _card_lines(folder, "title", title_words(compilation))
                media.make_part(
                    media.card_arguments(target, lines, LEAD_SECONDS),
                    timeout=left(EXTRA_SECONDS),
                )
                made.append(target)
            for index, part in enumerate(parts):
                _at_step(compilation, index + 1)
                clip = found[str(part["clip"])]
                seconds = float(part.get("seconds") or clip.seconds)
                sound_only = clip.suffix != ".mp4"

                captions = None
                if compilation.burn_captions and not part.get("captioned"):
                    cues = clip_work.srt_for(clip)
                    if cues.strip():
                        captions = folder / f"captions-{index}.srt"
                        captions.write_text(cues, encoding="utf-8")

                if compilation.cards:
                    target = folder / f"part-{len(made):03d}.ts"
                    lines = _card_lines(
                        folder,
                        f"card-{index}",
                        card_words(index + 1, total, part, False),
                    )
                    media.make_part(
                        media.card_arguments(target, lines, CARD_SECONDS),
                        timeout=left(EXTRA_SECONDS),
                    )
                    made.append(target)

                target = folder / f"part-{len(made):03d}.ts"
                if sound_only:
                    lines = _card_lines(
                        folder,
                        f"sound-{index}",
                        card_words(index + 1, total, part, True),
                    )
                    arguments = media.card_arguments(
                        target, lines, seconds, sound=clip.path, captions=captions
                    )
                else:
                    corner = None
                    if compilation.corner:
                        corner = folder / f"corner-{index}.txt"
                        corner.write_text(
                            media.corner_text(
                                part.get("where", ""), part.get("runs_from")
                            ),
                            encoding="utf-8",
                        )
                    arguments = media.fitted_arguments(
                        clip.path,
                        target,
                        seconds,
                        has_sound=media.probe(clip.path).has_audio,
                        corner=corner,
                        captions=captions,
                    )
                media.make_part(arguments, timeout=left(int(seconds) + EXTRA_SECONDS))
                made.append(target)

            _at_step(compilation, total + 1)
            listing = folder / "parts.txt"
            listing.write_text(media.join_listing(made), encoding="utf-8")
            media.make_part(
                media.join_arguments(listing, partial), timeout=left(EXTRA_SECONDS)
            )
        if not Compilation.objects.filter(pk=compilation.pk).exists():
            # Deleted while its file was being made: nothing of it stays.
            partial.unlink(missing_ok=True)
            log.info("compilation %s was deleted during its join", compilation.id)
            return compilation
        os.replace(partial, compilation.path)
    except media.MediaError as problem:
        partial.unlink(missing_ok=True)
        return _failed(compilation, problem.message, problem.reason_class)
    except Exception:  # noqa: BLE001 - a join failing must not stop the worker
        log.exception("the join of compilation %s failed", compilation.id)
        partial.unlink(missing_ok=True)
        return _failed(compilation, "the join failed")

    compilation.state = RenderState.READY
    compilation.failure_class = ""
    compilation.rendered = timezone.now()
    compilation.size_bytes = compilation.path.stat().st_size
    compilation.save(update_fields=["state", "failure_class", "rendered", "size_bytes"])
    log.info(
        "compilation %s joined: %d clips, %.1f s, %d bytes",
        compilation.id,
        len(parts),
        compilation.seconds,
        compilation.size_bytes,
    )
    return compilation


def _failed(compilation: Compilation, why: str, reason: str = FAILED) -> Compilation:
    """Failed, with no file: after a change the old file no longer matches
    what the row says is in it, so it does not stay."""
    log.warning("compilation %s failed: %s", compilation.id, why)
    compilation.path.unlink(missing_ok=True)
    if not Compilation.objects.filter(pk=compilation.pk).exists():
        # Deleted meanwhile: there is no row to mark and nobody to tell.
        return compilation
    compilation.state = RenderState.FAILED
    # A step that ran out of time is said as this Compilation's failure.
    compilation.failure_class = FAILED if reason == "media_timeout" else reason
    compilation.size_bytes = 0
    compilation.save(update_fields=["state", "failure_class", "size_bytes"])
    audit.write(
        audit.Category.CLIPS,
        "Compilation render failed",
        system="media worker",
        affected_user=compilation.case.owner,
        object_type="compilation",
        object_id=compilation.pk,
        object_label=compilation.label,
        outcome=audit.Outcome.FAILURE,
        reason_class=compilation.failure_class,
    )
    return compilation


# What comes down with a Compilation -----------------------------------------------


def srt_of(compilation: Compilation) -> str:
    """The captions as a file, timed to the Compilation: each Clip's lines
    moved to where the Clip starts in it."""
    cues = []
    number = 0
    for part in compilation.parts or []:
        base = float(part.get("at_in", 0))
        for line in part.get("said") or []:
            start = base + float(line.get("from", 0))
            end = base + float(line.get("until", 0))
            if end <= start:
                continue
            number += 1
            who = line.get("who", "")
            words = line.get("words", "")
            cues.append(
                f"{number}\r\n"
                f"{exports.srt_time(start)} --> {exports.srt_time(end)}\r\n"
                f"{f'{who}: {words}' if who else words}\r\n"
            )
    return "\r\n".join(cues)


WORD_KIND = "Clips in this compilation"


def word_of(compilation: Compilation) -> bytes:
    """The list of its Clips as a Word document, from the row's own copy."""
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Inches, Pt, RGBColor

    case = compilation.case
    parts = compilation.parts or []
    document = exports._open_record_document()
    exports._office_head(document)
    title = document.add_paragraph(compilation.title)
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title.runs[0].bold = True
    title.runs[0].font.size = Pt(20)
    kind = document.add_paragraph(WORD_KIND)
    kind.alignment = WD_ALIGN_PARAGRAPH.CENTER
    kind.runs[0].font.size = Pt(13)
    document.add_paragraph()

    made = exports.local(compilation.created)
    exports._facts(
        document,
        [
            ("Case", case.name),
            (
                "Made",
                f"{made:{exports.DAY_AND_TIME}}"
                + (
                    f" by {compilation.made_by_name}"
                    if compilation.made_by_name
                    else ""
                ),
            ),
            ("Length", f"{compilation.length}, {compilation.count_words}"),
            ("Made with", compilation.made_with),
        ],
        Inches,
    )
    document.add_paragraph()
    document.add_paragraph(
        "Each clip below is in the compilation in this order. The times beside "
        "the words said are the recording's own, so a line can be found in the "
        "full transcript."
    )

    for number, part in enumerate(parts, start=1):
        top = document.add_paragraph(f"{number}. {part.get('title', '')}")
        top.runs[0].bold = True
        top.paragraph_format.space_before = Pt(12)
        when = ", ".join(
            one for one in (part.get("day", ""), part.get("at", "")) if one
        )
        rows = [
            ("Starts at", f"{clock(part.get('at_in', 0))} in the compilation"),
            ("From", part.get("where", "")),
            ("Span", part.get("span", "")),
        ]
        if when:
            rows.append(("When", when))
        if part.get("cameras"):
            rows.append(("Cameras", part["cameras"]))
        rows.append(("Length", f"{round(float(part.get('seconds', 0)))} s"))
        exports._facts(document, rows, Inches)
        for line in part.get("said") or []:
            said = document.add_paragraph()
            said.paragraph_format.left_indent = Inches(0.3)
            said.paragraph_format.space_after = Pt(0)
            stamp = said.add_run(f"[{line.get('t', '')}] ")
            stamp.font.name = "Consolas"
            stamp.font.size = Pt(9)
            stamp.font.color.rgb = RGBColor(0x55, 0x55, 0x55)
            who = line.get("who", "")
            words = said.add_run((f"{who}: " if who else "") + line.get("words", ""))
            words.font.size = Pt(10)

    notices = []
    for part in parts:
        notice = part.get("notice", "")
        if notice and notice not in notices:
            notices.append(notice)
    if notices:
        document.add_paragraph()
        for notice in notices:
            line = document.add_paragraph(notice)
            line.runs[0].italic = True
            line.runs[0].font.size = Pt(9)

    exports.stamp_pages(document, case.name, WORD_KIND, "")
    holder = io.BytesIO()
    document.save(holder)
    return holder.getvalue()


def stem_of(compilation: Compilation) -> str:
    return exports.safe_name(compilation.title) or "Compilation"


def download(compilation: Compilation):
    """What comes down: a zip of the one file, the Word list and the
    captions, as an open spool, its name and its type. The mp4 is copied
    from the disk into the zip and stored, never read whole."""
    stem = stem_of(compilation)
    spool = exports.spool()
    with zipfile.ZipFile(spool, "w", zipfile.ZIP_DEFLATED) as bundle:
        bundle.write(compilation.path, f"{stem}.mp4", compress_type=zipfile.ZIP_STORED)
        bundle.writestr(f"{stem} - clips.docx", word_of(compilation))
        bundle.writestr(f"{stem}.srt", srt_of(compilation).encode("utf-8"))
    return spool, f"{stem}.zip", "application/zip"

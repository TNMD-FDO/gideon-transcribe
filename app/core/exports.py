"""What a person takes out of a Workspace.

Three shapes: a Word document built for printing and for citing by page and
line, a plain-text file, and Captions. Nothing here is ever stored: an export
is built from the live Transcript when it is asked for and handed straight to
the browser.

Every export except Captions carries exactly one notice, the Translation
notice on a translated Transcript and the Transcription notice on every other,
and never both. Captions carry none, because an SRT file has nowhere to put a
notice that would not appear on screen.

Layouts, file names, and formats are code, not settings. The only
admin-editable text on any export is the two notices.
"""

from __future__ import annotations

import io
import logging
import math
import re
import zipfile
from urllib.parse import quote

from django.contrib.auth.decorators import login_required
from django.http import HttpRequest, HttpResponse, HttpResponseNotFound
from django.shortcuts import redirect
from django.urls import reverse
from django.utils import timezone

from core import doubt, settings_store
from core.jobs import Transcript
from core.recordings import Recording

log = logging.getLogger("transcribe.exports")

CORRECTED_LEGEND_TEXT = "Lines marked (corrected) were corrected by staff."
CORRECTED_LEGEND_WORD = "Segments marked * were corrected by staff."
# The exports that say "with notes" (Phase 8 chapter 2) carry the office's
# own notes under the lines; the plain exports never do.
NOTES_LEGEND_TEXT = (
    "Lines beginning Note are the office's own notes, not the words spoken."
)
NOTES_LEGEND_WORD = (
    "The lines in italics beginning Note are the office's own notes, not the "
    "words spoken."
)
# The described Moments, in a section of their own at the end of an export
# (v1.51.0; among the lines before that).
CAMERA_LEGEND = (
    "What the camera showed is a model's description of the picture at the "
    "listed times, not the transcript."
)
CAMERA_HEADING = "What the camera showed"


def camera_moments(transcript, *, for_transcript: bool = False) -> list:
    """The described Moments of a Transcript, in time order, for the exports.

    Two switches (v1.57.0): a summary's export and a clip's captions carry
    them unless the office says otherwise; a transcript's export carries
    them only when the office asks, since a transcript export is the words.
    """
    from core import settings_store

    allowed = (
        settings_store.transcript_exports_camera_section()
        if for_transcript
        else settings_store.exports_camera_section()
    )
    if not allowed:
        return []
    return described_moments(transcript)


def described_moments(transcript) -> list:
    """The described Moments themselves, whatever the export switches say:
    what the Details panel counts."""
    if transcript is None or not hasattr(transcript, "moments"):
        return []
    from core import assistant

    return list(transcript.moments.filter(state=assistant.DONE).exclude(text=""))


def camera_text(moment) -> str:
    """A Moment's words for an export, its question in front when it answered one."""
    from core import prompts

    return prompts.camera_line_text(moment)


def camera_when(moment) -> str:
    """A Moment's time for an export: its span when it is one of the record."""
    from core import prompts

    start, end = prompts.span_of(moment)
    if end > start:
        return f"[{clock(start)}]-[{clock(end)}]"
    return f"[{clock(moment.at)}]"


# What both parties of a call heard: the recorded announcement before it
# connects is on both channels, so both Sides transcribe it. The app prints it
# once, named for both, and says here that it did. It is never the app's to
# decide quietly what a transcript shows.
BOTH_SIDES_LEGEND = (
    "{count} passage{s} at the same moment on both sides, which a phone "
    "system's recorded announcement is, {is_or_are} printed once and named "
    "Side 1 and Side 2. Both copies are kept."
)


def both_sides_legend(transcript) -> str:
    count = transcript.shared_segments
    if not count:
        return ""
    one = count == 1
    return BOTH_SIDES_LEGEND.format(
        count=count, s="" if one else "s", is_or_are="is" if one else "are"
    )


# Dates read the same way everywhere an export prints one.
DAY = "%d %B %Y"
DAY_AND_TIME = "%d %B %Y %H:%M"


def local(when):
    """A stored time in the office's zone, for a cover or a file name
    (v1.121.3): the database keeps UTC, and a cover printed it raw beside an
    Exported line in local time, five hours apart in one table."""
    if when is None:
        return None
    return timezone.localtime(when) if timezone.is_aware(when) else when


# The words --------------------------------------------------------------------


def clock(seconds: float) -> str:
    """[hh:mm:ss], hours always shown, matching the way Citations are written."""
    whole = max(0, int(seconds or 0))
    return f"{whole // 3600:02d}:{(whole % 3600) // 60:02d}:{whole % 60:02d}"


def link_time(start: float) -> str:
    """A line's start as a link to the Recording page carries it (?t=): to a
    tenth of a second and never before the line starts (v1.260.3). The page
    lights the last line that has started by the time it is given, so a
    start rounded down (28.22 written as 28.2) lit the line above, and a
    note opened from the Notes tab, a Search hit or a proposed event showed
    under the wrong line or not at all."""
    return f"{math.ceil(round(max(0.0, float(start or 0.0)) * 10, 6)) / 10:.1f}"


LANGUAGE_NAMES = {
    "en": "English",
    "es": "Spanish",
    "fr": "French",
    "de": "German",
    "it": "Italian",
    "pt": "Portuguese",
    "nl": "Dutch",
    "pl": "Polish",
    "ru": "Russian",
    "uk": "Ukrainian",
    "ar": "Arabic",
    "fa": "Persian",
    "he": "Hebrew",
    "tr": "Turkish",
    "hi": "Hindi",
    "ur": "Urdu",
    "pa": "Punjabi",
    "bn": "Bengali",
    "vi": "Vietnamese",
    "th": "Thai",
    "km": "Khmer",
    "lo": "Lao",
    "zh": "Chinese",
    "ja": "Japanese",
    "ko": "Korean",
    "tl": "Tagalog",
    "so": "Somali",
    "am": "Amharic",
    "sw": "Swahili",
    "ht": "Haitian Creole",
    "ro": "Romanian",
    "sr": "Serbian",
    "hr": "Croatian",
    "el": "Greek",
}


def language_name(code: str) -> str:
    """A language a person can read, falling back to whatever the engine said."""
    return LANGUAGE_NAMES.get((code or "").lower(), code or "an unknown language")


def title_of(recording: Recording) -> str:
    """The Recording title, falling back to the file name without its extension."""
    if recording.title:
        return recording.title
    name = recording.original_filename or "recording"
    return name.rsplit(".", 1)[0] if "." in name else name


def languages_heard(transcript: Transcript) -> str:
    """The languages of a mixed Recording, read out: "Spanish and English"."""
    counts = (transcript.detection or {}).get("combined") or {}
    names = [
        language_name(code) for code in sorted(counts, key=counts.get, reverse=True)
    ]
    if not names:
        return "more than one language"
    if len(names) == 1:
        return names[0]
    return ", ".join(names[:-1]) + " and " + names[-1]


def english_words(transcript: Transcript) -> str:
    """The Details row for the English the chat engine wrote from the words
    as spoken (ADR 0026): how many lines have it, and where a run stands."""
    from core import translation

    every = translation.every_line(transcript)
    total = transcript.segments.filter(same_as_other_side=False).count()
    english = transcript.segments.filter(same_as_other_side=False).count() - sum(
        1
        for one in transcript.segments.filter(same_as_other_side=False)
        if translation.awaits(one, every)
    )
    said = (
        "written by the chat engine from the words as spoken by "
        f"{engine_of(transcript)}, {english} of {total} lines"
    )
    state, _ = translation.words(transcript)
    return f"{said} ({state})" if state else said


def kind_line(transcript: Transcript) -> str:
    """What this document is, in one line, on the cover and at the head."""
    from core import translation

    if translation.by_engine(transcript):
        if transcript.language_mixed:
            return f"Translated to English ({languages_heard(transcript)} detected)"
        return f"Translated to English from {language_name(transcript.language)}"
    if transcript.task_run == "translate":
        if transcript.language_mixed:
            return f"Translated to English ({languages_heard(transcript)} detected)"
        return f"Translated to English from {language_name(transcript.language)}"
    if transcript.language and transcript.language.lower() != "en":
        return f"Transcript in {language_name(transcript.language)}"
    return "Transcript"


def notice_for(transcript: Transcript) -> str:
    """The one notice, with its placeholders filled from the Provenance."""
    from core import translation

    apart = told_apart(transcript)
    spoken = (
        languages_heard(transcript)
        if transcript.language_mixed
        else language_name(transcript.language)
    )
    if translation.by_engine(transcript):
        # The second wording (ADR 0026): the English is the chat engine's,
        # from the words as spoken, which are kept; {model} names the
        # recogniser that wrote them.
        notice = _fill(
            settings_store.get("translation_notice_engine"),
            language=spoken,
            model=engine_of(transcript),
        )
    elif transcript.task_run == "translate":
        notice = _fill_models(
            settings_store.get("translation_notice"), transcript, language=spoken
        )
    else:
        # A Transcript that was not translated (v1.248.0): the wording that
        # names both models when the speakers were told apart, the plain one
        # otherwise. An office that emptied the first falls back on the second.
        wording = (
            settings_store.get("transcription_notice_speakers") if apart else ""
        ) or settings_store.get("transcription_notice")
        return _fill_models(wording, transcript)
    if apart:
        # A translated Transcript keeps its own notice and gains the
        # speakers' sentence, so no Transcript whose speakers a model told
        # apart goes out without saying so.
        more = _fill_models(settings_store.get("speaker_notice"), transcript)
        notice = f"{notice} {more}".strip()
    return notice


def told_apart(transcript: Transcript) -> bool:
    """Whether a model told this Transcript's speakers apart: what a Run
    says it was given, or what the Recording asked for where no Run says."""
    said = [
        (run.get("settings_used") or {}).get("diarize") for run in runs_of(transcript)
    ]
    if any(one is not None for one in said):
        return any(said)
    return bool(transcript.recording.diarize)


def recogniser_name(transcript: Transcript) -> str:
    """The model that wrote the words, as a notice names it: "Whisper
    large-v3-turbo" or "Qwen3-ASR 1.7B", without the version mark the
    processing record carries."""
    for run in runs_of(transcript):
        used = run.get("settings_used") or {}
        if used.get("model") or used.get("recogniser"):
            return recogniser_words({**used, "recogniser_version": ""})
    return "Whisper"


def voices_name(transcript: Transcript) -> str:
    """The model that told the speakers apart, as a notice names it."""
    for run in runs_of(transcript):
        used = run.get("settings_used") or {}
        if used.get("diarize"):
            return diarizer_words({**used, "diarizer_version": ""})
    return diarizer_words({"diarize": True})


def _fill_models(notice: str, transcript: Transcript, **filling) -> str:
    """{model} and {voices} from the Provenance (v1.248.0).

    {model} is the recogniser by its whole name. The wordings shipped until
    v1.247.0 had "Whisper" typed in before the placeholder, which printed
    "Whisper qwen3-asr-1.7b" on a Transcript Qwen3-ASR wrote; a wording an
    office kept from then is mended as it is filled, not rewritten.
    """
    name = recogniser_name(transcript)
    notice = notice.replace("Whisper {model}", name)
    return _fill(notice, model=name, voices=voices_name(transcript), **filling)


def _fill(notice: str, **filling) -> str:
    """Put the Provenance into an Admin's wording, whatever they wrote.

    An Admin writing a notice can leave a placeholder out or put one in that
    the app does not fill, and neither should raise on an export: a notice
    with an unknown placeholder prints as it was written.
    """
    for name, value in filling.items():
        notice = notice.replace("{" + name + "}", str(value))
    return notice


def runs_of(transcript) -> list[dict]:
    """The per-Run provenance entries, and only those: v1.32.0 wrote a
    stretch count beside them, which every reader here skips."""
    return [
        one
        for one in (getattr(transcript, "provenance", None) or {}).values()
        if isinstance(one, dict)
    ]


def model_of(transcript: Transcript) -> str:
    for run in runs_of(transcript):
        model = (run.get("settings_used") or {}).get("model")
        if model:
            return model
    return ""


def recogniser_of(transcript: Transcript) -> str:
    """Which model wrote the words (ADR 0025), from the first Run that says:
    a Transcript from before the choice existed is Whisper's."""
    for run in runs_of(transcript):
        which = (run.get("settings_used") or {}).get("recogniser")
        if which:
            return str(which)
    return "whisper"


def recogniser_words(used: dict) -> str:
    """The recogniser and its model as the pages and exports print them
    after "Processed ... with", from settings_used."""
    if used.get("recogniser") == "qwen3-asr":
        version = used.get("recogniser_version") or ""
        return "Qwen3-ASR 1.7B" + (f" ({version[:8]})" if version else "")
    if used.get("recogniser") == "cohere-transcribe":
        version = used.get("recogniser_version") or ""
        return "Cohere Transcribe 2.0" + (f" ({version[:8]})" if version else "")
    return f"Whisper {used.get('model') or ''}".strip()


def engine_of(transcript: Transcript) -> str:
    """The words after "Processed ... with": "Whisper large-v3-turbo" or
    "Qwen3-ASR 1.7B", from the first Run that names a model."""
    for run in runs_of(transcript):
        used = run.get("settings_used") or {}
        if used.get("model") or used.get("recogniser"):
            return recogniser_words(used)
    return "Whisper"


def pieces_words(used: dict) -> str:
    """How Qwen3-ASR read the audio (ADR 0025), for Details: the pieces and
    the words the aligner gave no length to; "" under Whisper. Under Cohere
    Transcribe (ADR 0035) the pieces, and how many were read again because
    the first reading looped: the model times every word itself."""
    count = used.get("pieces") or 0
    seconds = used.get("piece_seconds") or 0
    if used.get("recogniser") == "cohere-transcribe":
        again = used.get("pieces_read_again") or 0
        return (
            f"{count} piece{'s' if count != 1 else ''} of about {seconds:.0f} s, "
            f"the lines built from the model's own word times; {again} piece"
            f"{'s' if again != 1 else ''} read again"
        )
    if used.get("recogniser") != "qwen3-asr":
        return ""
    spanned = used.get("words_unlengthed") or 0
    return (
        f"{count} piece{'s' if count != 1 else ''} of about {seconds:.0f} s, "
        f"the lines built from the aligner's words; {spanned} word"
        f"{'s' if spanned != 1 else ''} given a span"
    )


def length_of(recording: Recording) -> str:
    """A length a person reads, not a number of seconds."""
    seconds = int(recording.duration_seconds or 0)
    hours, rest = divmod(seconds, 3600)
    minutes = rest // 60
    if hours and minutes:
        return f"{hours} h {minutes} min"
    if hours:
        return f"{hours} h"
    if minutes:
        return f"{minutes} min"
    return f"{seconds} sec"


class Appearance:
    """One Speaker, as the Appearances table and the Speakers line read them."""

    def __init__(
        self,
        name: str,
        label: str,
        side: str,
        count: int,
        talking: float,
        first: float,
        role: str = "",
    ):
        self.name = name
        self.label = label
        self.side = side
        self.count = count
        self.talking = talking
        self.first = first
        # Carried from Phase 1 and empty until a Recording is in a Case and
        # the Person holds a Role. The column below is drawn only when
        # something fills it, so Phase 2 fills a column rather than adding one.
        self.role = role

    @property
    def speaking_time(self) -> str:
        whole = int(self.talking)
        return f"{whole // 60}:{whole % 60:02d}"


def appearances(segments) -> list[Appearance]:
    """Who spoke, in the order they were first heard.

    Speaking time is the sum of the Segments a Speaker holds, and first heard
    is the start of the earliest: both are read off the Segments themselves,
    which is the only record of who spoke when after a rename or a merge.
    """
    found: dict[str, Appearance] = {}
    for segment in segments:
        if not segment.speaker:
            continue
        one = found.get(segment.speaker)
        if one is None:
            found[segment.speaker] = Appearance(
                name=segment.speaker,
                label=segment.speaker_label,
                side=segment.side.name if segment.side else "",
                count=1,
                talking=max(0.0, segment.end - segment.start),
                first=segment.start,
            )
            continue
        one.count += 1
        one.talking += max(0.0, segment.end - segment.start)
        if not one.label:
            one.label = segment.speaker_label
    return sorted(found.values(), key=lambda one: one.first)


# Plain text -------------------------------------------------------------------


def note_line(segment) -> str:
    """A note as the exports print it: "Note (writer, date): the words"."""
    from core import notes

    who = segment.note_by.shown_name if segment.note_by else ""
    when = notes.date_of(segment.note_changed)
    inside = ", ".join(one for one in (who, when) if one)
    return f"Note ({inside}): " if inside else "Note: "


def moment_notes_of(recording, with_notes: bool) -> list:
    """The notes where nothing was said (v1.99.0), for an export with notes;
    none for a plain export, which never carries a note."""
    if not with_notes:
        return []
    from core import notes

    return list(notes.moments_of(recording))


def moment_note_line(one) -> str:
    """A note at a moment as the exports print it, at its own time:
    "[00:03:30] Note (writer, date): the words"."""
    from core import notes

    who = one.note_by.shown_name if one.note_by else ""
    when = notes.date_of(one.note_changed)
    inside = ", ".join(part for part in (who, when) if part)
    head = f"Note ({inside}): " if inside else "Note: "
    return f"[{clock(one.at)}] {head}"


def _due(waiting: list, before: float | None) -> list:
    """The notes at moments that fall before a line, taken off the list; all
    that are left when there is no line to come."""
    due = [one for one in waiting if before is None or one.at < before]
    for one in due:
        waiting.remove(one)
    return due


def plain_text(
    recording: Recording, with_notes: bool = False, with_spoken: bool = False
) -> str:
    """The four-line head, a blank line, then one line per Segment.

    This is also the shape the AI assistant reads and the shape a Clip's
    excerpt uses, so it stays one thing rather than three that drift apart.
    With notes (Phase 8 chapter 2), and only then, each note follows its line.
    A line reads as its English when the chat engine wrote one (ADR 0026);
    with the words as spoken, and only then, they follow under each such line.
    """
    from core import translation

    transcript = recording.transcript
    segments = list(
        transcript.segments.filter(same_as_other_side=False).select_related(
            "side", "note_by"
        )
    )
    who = appearances(segments)

    head = [
        title_of(recording),
        (
            f"{kind_line(transcript)}. {recording.original_filename}, "
            f"{length_of(recording)}, uploaded {local(recording.created):{DAY}} by "
            f"{recording.user.username}. Processed {local(transcript.created):{DAY}} "
            f"with {engine_of(transcript)}."
        ),
    ]
    if who:
        head.append(
            "Speakers: "
            + "; ".join(
                f"{one.name} ({one.label})" if one.label else one.name for one in who
            )
        )

    notice = notice_for(transcript)
    if any(segment.corrected for segment in segments):
        notice += " " + CORRECTED_LEGEND_TEXT
    shared = both_sides_legend(transcript)
    if shared:
        notice += " " + shared
    waiting = moment_notes_of(recording, with_notes)
    if with_notes and (waiting or any(segment.note for segment in segments)):
        notice += " " + NOTES_LEGEND_TEXT
    # Doubtful words (v1.279.0; the banner's sentences from v1.299.0):
    # where the audio is not clear, said once here, with the legend of a
    # Repeat's mark where a line carries one; nothing on any other.
    for legend in doubt.export_legends(transcript, segments):
        notice += " " + legend
    head.append(notice)
    head.append("")

    lines = []
    for segment in segments:
        # A note where nothing was said prints at its own time, between the
        # lines (v1.99.0).
        for one in _due(waiting, segment.start):
            lines.append("    " + moment_note_line(one) + one.note.replace("\n", " "))
        if not (segment.text or "").strip():
            # A Segment the model heard nothing on (v1.93.1): a stamp with no
            # words after it says nothing a reader can use.
            continue
        name = segment.speaker
        if name and segment.corrected:
            name = f"{name} (corrected)"
        elif not name and segment.corrected:
            name = "corrected"
        start = f"[{clock(segment.start)}]"
        said = translation.reading(segment)
        # "(repeated N times, shown once)" after a Repeat's words
        # (v1.279.0); no line is marked for unclear audio from v1.299.0.
        said = f"{said}{doubt.export_mark(segment)}"
        lines.append(f"{start} {name}: {said}" if name else f"{start} {said}")
        if with_spoken and segment.english:
            lines.append("    (as spoken) " + segment.text.replace("\n", " "))
        if with_notes and segment.note:
            lines.append("    " + note_line(segment) + segment.note.replace("\n", " "))
    for one in _due(waiting, None):
        lines.append("    " + moment_note_line(one) + one.note.replace("\n", " "))

    # What the camera showed, after the talk (v1.51.0; among the lines before).
    lines.extend(camera_lines_text(transcript))
    # Windows line endings: these are read on office workstations.
    return "\r\n".join(head + lines) + "\r\n"


def camera_lines_text(transcript) -> list[str]:
    """The end section of a plain-text export: the record, one line per Moment."""
    moments = camera_moments(transcript, for_transcript=True)
    if not moments:
        return []
    return ["", CAMERA_HEADING, CAMERA_LEGEND] + [
        f"{camera_when(one)} {camera_text(one)}" for one in moments
    ]


# Captions ---------------------------------------------------------------------


def srt(recording: Recording, offset: float = 0.0) -> str:
    """One cue per Segment, `Speaker: text`, and no notice."""
    cues = []
    from core import translation

    wanted = recording.transcript.segments.filter(same_as_other_side=False)
    for number, segment in enumerate(wanted, start=1):
        # Captions carry the English when the engine wrote one (ADR 0026).
        said = translation.reading(segment)
        text = f"{segment.speaker}: {said}" if segment.speaker else said
        cues.append(
            f"{number}\r\n"
            f"{srt_time(segment.start - offset)} --> "
            f"{srt_time(segment.end - offset)}\r\n"
            f"{text}\r\n"
        )
    return "\r\n".join(cues)


def srt_time(seconds: float) -> str:
    seconds = max(0.0, seconds)
    whole = int(seconds)
    milliseconds = int(round((seconds - whole) * 1000))
    if milliseconds == 1000:
        whole, milliseconds = whole + 1, 0
    return (
        f"{whole // 3600:02d}:{(whole % 3600) // 60:02d}:"
        f"{whole % 60:02d},{milliseconds:03d}"
    )


# Word -------------------------------------------------------------------------


def word(
    recording: Recording,
    exported_by: str,
    with_notes: bool = False,
    with_spoken: bool = False,
) -> bytes:
    """Layout "Record": a cover page, the line-numbered talk, then the record.

    US Letter, one-inch margins, the talk in a fixed-width face so that a
    printed page cites the same way whoever prints it. With notes (Phase 8
    chapter 2), and only then, each note prints in italics under its line.
    With the words as spoken (ADR 0026), and only then, each line's English
    prints with the words as spoken under it in the small type.
    """
    from docx import Document
    from docx.enum.section import WD_SECTION
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Inches, Pt, RGBColor

    from core import translation

    transcript = recording.transcript
    segments = list(
        transcript.segments.filter(same_as_other_side=False).select_related(
            "side", "note_by"
        )
    )
    waiting = moment_notes_of(recording, with_notes)
    noted = (
        sum(1 for segment in segments if segment.note) + len(waiting)
        if with_notes
        else 0
    )
    who = appearances(segments)
    # Inside a Case the Role column fills from the People; blank otherwise.
    if recording.case_id:
        from core import people

        for one in who:
            one.role = people.role_of(recording, one.name)
    # The Call system (ADR 0021) is said for what it is, in or out of a Case.
    from core import call_system

    for one in who:
        if call_system.is_system(one.name):
            one.role = "the phone system's recorded voice, not a person"
    corrections = sum(1 for segment in segments if segment.corrected)
    title = title_of(recording)
    kind = kind_line(transcript) + (", with notes" if with_notes else "")

    document = Document()
    normal = document.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(11)

    for section in document.sections:
        section.page_width = Inches(8.5)
        section.page_height = Inches(11)
        section.left_margin = section.right_margin = Inches(1)
        section.top_margin = section.bottom_margin = Inches(1)

    # The cover -----------------------------------------------------------------
    _office_head(document)
    heading = document.add_paragraph(title)
    heading.alignment = WD_ALIGN_PARAGRAPH.CENTER
    heading.runs[0].bold = True
    heading.runs[0].font.size = Pt(20)

    said = document.add_paragraph(kind)
    said.alignment = WD_ALIGN_PARAGRAPH.CENTER
    said.runs[0].font.size = Pt(13)
    document.add_paragraph()

    # The Case, when there is one. The upload date stays the only date on the
    # cover; a Case has no date of its own that belongs here.
    in_a_case = (
        [("Case", recording.case.name)] if getattr(recording, "case", None) else []
    )

    _facts(
        document,
        [
            ("Recording", recording.original_filename),
            *in_a_case,
            ("Length", length_of(recording)),
            (
                "Uploaded",
                f"{local(recording.created):{DAY}} by {recording.user.username}",
            ),
            (
                "Speakers",
                "; ".join(one.name for one in who) if who else "not separated",
            ),
            ("Language", language_name(transcript.language)),
            (
                "Processed",
                f"{local(transcript.created):{DAY}} with {engine_of(transcript)}",
            ),
            ("SHA-256", recording.sha256),
        ],
        Inches,
    )

    document.add_paragraph()
    notice = document.add_paragraph(notice_for(transcript))
    notice.runs[0].italic = True
    if corrections:
        legend = document.add_paragraph(CORRECTED_LEGEND_WORD)
        legend.runs[0].italic = True
    shared = both_sides_legend(transcript)
    if shared:
        both = document.add_paragraph(shared)
        both.runs[0].italic = True
    # Doubtful words (v1.279.0, v1.299.0), where the audio is not clear.
    for told in doubt.export_legends(transcript, segments):
        legend = document.add_paragraph(told)
        legend.runs[0].italic = True
    if with_notes:
        counted = document.add_paragraph(f"With the office's notes: {noted}.")
        counted.runs[0].italic = True
        if noted:
            legend = document.add_paragraph(NOTES_LEGEND_WORD)
            legend.runs[0].italic = True
    if who:
        document.add_paragraph()
        appearing = document.add_paragraph("Appearances")
        appearing.runs[0].bold = True
        _appearances_table(document, who, Pt)

    # The talk ------------------------------------------------------------------
    talk = document.add_section(WD_SECTION.NEW_PAGE)
    _number_the_lines(talk)
    _running_head(talk, title, kind, recording.sha256, Pt, RGBColor)

    def moment_paragraph(one) -> None:
        under = document.add_paragraph()
        under.paragraph_format.left_indent = Inches(0.5)
        under.paragraph_format.space_after = Pt(6)
        told = under.add_run(moment_note_line(one) + one.note)
        told.italic = True
        told.font.size = Pt(10)

    for segment in segments:
        for one in _due(waiting, segment.start):
            moment_paragraph(one)
        if not (segment.text or "").strip():
            continue
        line = document.add_paragraph()
        line.paragraph_format.space_after = Pt(6)
        mark = "*" if segment.corrected else " "
        name = f"{segment.speaker.upper()}: " if segment.speaker else ""
        said = translation.reading(segment)
        repeated = doubt.export_mark(segment)
        run = line.add_run(f"[{clock(segment.start)}]{mark} {name}{said}{repeated}")
        run.font.name = "Consolas"
        run.font.size = Pt(10)
        if with_spoken and segment.english:
            # The words as spoken under their English (ADR 0026).
            spoken = document.add_paragraph()
            spoken.paragraph_format.left_indent = Inches(0.5)
            spoken.paragraph_format.space_after = Pt(6)
            told = spoken.add_run(segment.text)
            told.font.name = "Consolas"
            told.font.size = Pt(8)
            told.font.color.rgb = RGBColor(0x55, 0x55, 0x55)
        if with_notes and segment.note:
            # The office's note under its line, in italics (Phase 8 chapter 2).
            under = document.add_paragraph()
            under.paragraph_format.left_indent = Inches(0.5)
            under.paragraph_format.space_after = Pt(6)
            told = under.add_run(note_line(segment) + segment.note)
            told.italic = True
            told.font.size = Pt(10)
    for one in _due(waiting, None):
        moment_paragraph(one)

    if not segments:
        document.add_paragraph("This transcript has no segments.")

    # What the camera showed, in a section of its own after the talk
    # (v1.51.0; among the lines before that), when the office asks for it in
    # a transcript's export (v1.57.0).
    _camera_section(document, transcript, for_transcript=True)

    # The processing record -----------------------------------------------------
    record = document.add_section(WD_SECTION.NEW_PAGE)
    _running_head(record, title, kind, recording.sha256, Pt, RGBColor)

    label = document.add_paragraph("Processing record")
    label.runs[0].bold = True
    label.runs[0].font.size = Pt(14)
    _facts(
        document,
        _provenance(recording, transcript, segments, corrections, exported_by)
        + (
            [("Office's notes", f"{noted} printed under their lines")]
            if with_notes
            else []
        ),
        Inches,
    )

    holder = io.BytesIO()
    document.save(holder)
    return holder.getvalue()


def _facts(document, rows, Inches) -> None:
    """A two-column table of label and value: the cover facts and the record."""
    table = document.add_table(rows=0, cols=2)
    table.style = "Table Grid"
    table.autofit = False
    for label, value in rows:
        cells = table.add_row().cells
        cells[0].text = str(label)
        cells[1].text = str(value)
        cells[0].width = Inches(1.8)
        cells[1].width = Inches(4.7)
        for run in cells[0].paragraphs[0].runs:
            run.bold = True


def _appearances_table(document, who, Pt) -> None:
    """Name, Role, label, Side, segments, speaking time, first heard.

    The Role column is carried and hidden while empty, which is every Phase 1
    export: nothing fills a Role until a Recording is in a Case. It is written
    here rather than added later so that Phase 2 fills a column instead of
    changing the shape of the table.
    """
    roles = any(one.role for one in who)
    columns = ["Name"]
    if roles:
        columns.append("Role")
    columns += ["Label", "Side", "Segments", "Speaking time", "First heard"]
    table = document.add_table(rows=1, cols=len(columns))
    table.style = "Table Grid"
    for index, heading in enumerate(columns):
        cell = table.rows[0].cells[index]
        cell.text = heading
        for run in cell.paragraphs[0].runs:
            run.bold = True
            run.font.size = Pt(9)

    for one in who:
        cells = table.add_row().cells
        values = [one.name]
        if roles:
            values.append(one.role)
        values += [
            one.label,
            one.side,
            str(one.count),
            one.speaking_time,
            clock(one.first),
        ]
        for index, value in enumerate(values):
            cells[index].text = value
            for run in cells[index].paragraphs[0].runs:
                run.font.size = Pt(9)


def diarizer_words(used: dict) -> str:
    """Which model split the voices (Phase 5 chapter 4), from settings_used:
    a result from before the choice existed is pyannote's."""
    if not used.get("diarize"):
        return "not diarized"
    which = used.get("diarizer") or "pyannote"
    version = used.get("diarizer_version") or ""
    if which == "nemotron":
        return "Nemotron 3 Diarization" + (f" ({version[:8]})" if version else "")
    return "pyannote community-1" + (f" ({version[:8]})" if version else "")


def _provenance(recording, transcript, segments, corrections, exported_by):
    """How this Transcript came to be, as the rows the last pages print.

    The raw ffprobe output stays in the Details panel and is not printed.
    """
    runs = runs_of(transcript)
    first = runs[0] if runs else {}
    used = first.get("settings_used") or {}
    service = first.get("service") or {}
    vad = used.get("vad") or {}
    sides = list(recording.sides.all())

    from core import live

    rows = [
        *live.provenance_rows(recording),
        ("Original name", recording.original_filename),
        ("Size", f"{recording.size_bytes / 1024 / 1024:.1f} MB"),
        ("SHA-256", recording.sha256),
        (
            "Uploaded by",
            f"{recording.user.username} on {local(recording.created):{DAY_AND_TIME}}",
        ),
        ("Sides", ", ".join(str(one) for one in sides) if sides else "1"),
        (
            "Two-channel call",
            "yes, one side per party" if recording.is_two_channel_call else "no",
        ),
        (
            "Preprocessing",
            f"{recording.preprocessing.title()}, loudness normalised "
            "(linear, -16 LUFS)",
        ),
        ("Model", used.get("model", "")),
        ("Model revision", used.get("model_revision", "")),
        ("Recogniser", recogniser_words(used) if used else ""),
        ("Pieces", pieces_words(used)),
        ("Doubtful words", doubt.details(transcript)),
        ("Second reading", doubt.second_reading(transcript)),
        (
            "Task",
            f"{used.get('task_run', '')} ({used.get('task_reason', '')})"
            if used.get("task_run")
            else "",
        ),
        (
            "Language",
            language_name(transcript.language)
            + (
                f", detected with {transcript.language_probability:.0%} confidence"
                if transcript.language_probability
                else ""
            ),
        ),
        (
            "Word timing",
            "yes"
            if transcript.word_timestamps
            else f"no ({transcript.word_timestamps_reason or 'not available'})",
        ),
        ("Diarization", "yes" if used.get("diarize") else "no"),
        ("Voices told apart by", diarizer_words(used)),
        ("Compute type", used.get("compute_type", "")),
        ("Batch size", str(used.get("batch_size", ""))),
        (
            "Voice activity",
            f"{vad.get('method', '')} onset {vad.get('onset', '')}, offset "
            f"{vad.get('offset', '')}, {vad.get('chunk_seconds', '')} s chunks"
            if vad
            else "",
        ),
        (
            "Vocabulary",
            f"{used.get('vocabulary_terms_used', 0)} of "
            f"{used.get('vocabulary_terms_given', 0)} terms used"
            if used.get("vocabulary_terms_given")
            else "none given",
        ),
        ("Service version", service.get("version", "")),
        (
            "Service pins",
            ", ".join(
                f"{name} {value}"
                for name, value in sorted((service.get("pins") or {}).items())
            ),
        ),
        ("Processed", f"{local(transcript.created):{DAY_AND_TIME}}"),
        ("Segments", str(len(segments))),
        ("Corrections", str(corrections)),
        ("Camera moments", camera_moments_row(transcript, for_transcript=True)),
        ("Camera stamp", stamp_row(transcript)),
        ("Exported", f"{timezone.localtime():{DAY_AND_TIME}} by {exported_by}"),
    ]
    return [(label, value) for label, value in rows if str(value).strip()]


def stamp_row(transcript) -> str:
    """The camera's burned-in stamp as read, or nothing."""
    from core import prompts

    # The stamp is the Recording's (Phase 6 chapter 1); a caller may hold
    # either.
    recording = getattr(transcript, "recording", transcript)
    stamp = getattr(recording, "stamp", None) or {}
    return prompts.stamp_row(stamp)


def camera_moments_row(
    transcript, *, for_transcript: bool = False, gated: bool = True
) -> str:
    """How many Moments the export carries, by which model, or nothing; the
    Details panel asks ungated, since it counts what is there."""
    moments = (
        camera_moments(transcript, for_transcript=for_transcript)
        if gated
        else described_moments(transcript)
    )
    if not moments:
        return ""
    models = sorted({one.model for one in moments if one.model})
    edited = sum(1 for one in moments if one.edited)
    row = f"{len(moments)} described by {', '.join(models) or 'the engine'}"
    if edited:
        row += f", {edited} edited by staff"
    return row


def _number_the_lines(section) -> None:
    """Line numbers down the margin, running on through the talk.

    They run through rather than restarting on each page, so a citation to a
    line means the same thing whatever a printer does with the page breaks.
    """
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    numbering = OxmlElement("w:lnNumType")
    numbering.set(qn("w:countBy"), "1")
    numbering.set(qn("w:restart"), "continuous")
    numbering.set(qn("w:distance"), "360")
    section._sectPr.append(numbering)


def marking() -> str:
    """The office's marking for its exports (v1.90.0), or nothing."""
    return str(settings_store.get("export_marking") or "").strip()


def stamp_pages(document, title: str, kind: str, label: str) -> None:
    """The running head and foot on a one-section export (v1.90.0): the
    marking and the title above, the label, the page of pages and the date
    below, as the transcript's pages have carried since Phase 1."""
    from docx.shared import Pt, RGBColor

    for section in document.sections:
        _running_head(section, title, kind, label, Pt, RGBColor)


def _running_head(section, title, kind, sha256, Pt, RGBColor) -> None:
    """The marking, the title and kind above; the fingerprint (or the label),
    page, and date below.

    The exporter's name is in the Processing record only, never on every page.
    """
    from docx.enum.text import WD_ALIGN_PARAGRAPH

    section.header.is_linked_to_previous = False
    section.footer.is_linked_to_previous = False

    above = section.header.paragraphs[0]
    marked = marking()
    above.text = (f"{marked}    " if marked else "") + f"{title} - {kind}"
    above.alignment = WD_ALIGN_PARAGRAPH.CENTER
    for run in above.runs:
        run.font.size = Pt(8)
        run.font.color.rgb = RGBColor(0x55, 0x55, 0x55)

    below = section.footer.paragraphs[0]
    below.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _page_of_pages(below, sha256, Pt, RGBColor)


def _page_of_pages(paragraph, sha256, Pt, RGBColor) -> None:
    """ "<fingerprint>  Page X of Y  Gideon Transcribe, exported <date>".

    X and Y are Word fields rather than numbers, because only Word knows how
    many pages a transcript came to once it laid the text out.
    """
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    def quiet(run):
        run.font.size = Pt(8)
        run.font.color.rgb = RGBColor(0x55, 0x55, 0x55)
        return run

    def field(name):
        holder = quiet(paragraph.add_run())
        begin = OxmlElement("w:fldChar")
        begin.set(qn("w:fldCharType"), "begin")
        instruction = OxmlElement("w:instrText")
        instruction.set(qn("xml:space"), "preserve")
        instruction.text = f" {name} "
        end = OxmlElement("w:fldChar")
        end.set(qn("w:fldCharType"), "end")
        holder._r.append(begin)
        holder._r.append(instruction)
        holder._r.append(end)

    quiet(paragraph.add_run(f"{sha256[:12]}    Page "))
    field("PAGE")
    quiet(paragraph.add_run(" of "))
    field("NUMPAGES")
    quiet(
        paragraph.add_run(
            f"    Gideon Transcribe, exported {timezone.localtime():{DAY}}"
        )
    )


# File names -------------------------------------------------------------------

# Windows will not take these as a file name, whatever follows the dot.
RESERVED = (
    {"CON", "PRN", "AUX", "NUL"}
    | {f"COM{number}" for number in range(1, 10)}
    | {f"LPT{number}" for number in range(1, 10)}
)

# Letters, digits, spaces, and these survive; everything else becomes a hyphen.
NOT_ALLOWED = re.compile(r"[^A-Za-z0-9 \-_.,()']")


def safe_name(title: str) -> str:
    """A file name a Windows machine will take, from a title a person typed."""
    name = NOT_ALLOWED.sub("-", title or "")
    name = re.sub(r"\s+", " ", name).strip()[:80].strip().rstrip(".")
    if not name:
        return "recording"
    if name.split(".")[0].strip().upper() in RESERVED:
        name = f"{name} (file)"
    return name


def export_name(recording: Recording, ending: str) -> str:
    """`<title> - transcript.docx` and its neighbours."""
    return f"{safe_name(title_of(recording))} - {ending}"


def zip_name(kind: str = "Transcripts") -> str:
    return f"{kind} {timezone.localtime():%Y-%m-%d %H%M}.zip"


def without_clashes(taken: set[str], name: str) -> str:
    """Two Recordings can carry the same title; two zip entries cannot."""
    if name not in taken:
        taken.add(name)
        return name
    stem, dot, ending = name.rpartition(".")
    number = 2
    while True:
        tried = f"{stem} ({number}){dot}{ending}" if dot else f"{name} ({number})"
        if tried not in taken:
            taken.add(tried)
            return tried
        number += 1


# Many at once -----------------------------------------------------------------


TEXT = "text"
WORD = "word"


def zip_shape(request) -> str:
    """Which file each Transcript is in a zip of many: `?as=word` asks for
    the Word document, anything else is plain text, as the zips always were."""
    return WORD if request.GET.get("as") == WORD else TEXT


def zip_kind(shape: str) -> str:
    """The word the audit row carries for one file of such a zip."""
    return "transcript word" if shape == WORD else "transcript text"


def zip_label(shape: str, label: str = "Transcripts") -> str:
    """The zip's name says which it holds, so two taken together are told
    apart in a Downloads folder."""
    return f"{label} Word" if shape == WORD else label


def transcripts_zip(recordings, shape: str = TEXT, exported_by: str = "") -> tuple:
    """One file per Done Recording, and which ones went in.

    Plain text, or with `shape` WORD the Word document (v1.242.0): the very
    document Export to Word gives for that Recording alone, with its notice
    and its Processing record, never a document of many. Recordings not yet
    Done are left out. The caller writes the audit rows: a zip writes one row
    per file inside it. The zip is built in a spool file (v1.134.0), not in
    memory, and the caller hands it over with hand_over_file so the response
    streams it.
    """
    holder = spool()
    taken: set[str] = set()
    included = []
    with zipfile.ZipFile(holder, "w", zipfile.ZIP_DEFLATED) as bundle:
        for recording in recordings:
            if not hasattr(recording, "transcript"):
                continue
            if shape == WORD:
                name = without_clashes(taken, export_name(recording, "transcript.docx"))
                bundle.writestr(name, word(recording, exported_by))
            else:
                name = without_clashes(taken, export_name(recording, "transcript.txt"))
                bundle.writestr(name, plain_text(recording).encode("utf-8"))
            included.append(recording)
    return holder, included


def everything_zip(recordings, exported_by: str) -> tuple:
    """For every Done Recording, its Word document and its plain-text file.

    In Phase 1 the Word document is the Word Transcript; the combined document
    gains the Summaries and Chats when those are built. Every Ready Clip goes
    in beside its Recording's two files, with its excerpt and captions. The
    shape inside is flat, because a Workspace is a holding area rather than a
    filing system and folders would only add a level to click through. Built
    in a spool file (v1.134.0): a Workspace's clips can be gigabytes, and the
    zip used to be held whole in the request's memory.
    """
    from core import clip_work

    holder = spool()
    taken: set[str] = set()
    made = []
    clips = []
    with zipfile.ZipFile(holder, "w", zipfile.ZIP_DEFLATED) as bundle:
        for recording in recordings:
            if not hasattr(recording, "transcript"):
                continue
            document = without_clashes(taken, export_name(recording, "transcript.docx"))
            bundle.writestr(document, word(recording, exported_by))
            made.append((recording, "transcript word"))

            text = without_clashes(taken, export_name(recording, "transcript.txt"))
            bundle.writestr(text, plain_text(recording).encode("utf-8"))
            made.append((recording, "transcript text"))

            # Every Ready Clip of this Recording, beside its two files.
            for clip in _clips_of(recording):
                clip_work.add_to_zip(bundle, clip, taken)
                clips.append(clip)
    return holder, made, clips


def _clips_of(recording):
    """The Ready Clips of one Recording, or none while Clips are switched off."""
    from core import settings_store

    if not settings_store.get("clips_available"):
        return []
    return [
        one
        for one in recording.clips.all()
        if one.state == "ready" and one.path.exists()
    ]


# Handing them over ------------------------------------------------------------


def _may_open(request, recording_id):
    """The Recording, if this person may take it out.

    An Admin may export another person's material, and the row says whose.
    """
    recording = Recording.objects.filter(pk=recording_id).select_related("user").first()
    if recording is None:
        return None

    # Nothing in a Case that is in the Recycle bin is exported by anybody;
    # the uploader, the Case's members, and an Admin may take it out.
    from core import cases

    if not cases.standing(recording, request.user):
        return None
    return recording


def record_export(request, recording, kind) -> None:
    """One "export made" row per file, naming the kind and never any text."""
    from core import audit, cases

    audit.write(
        audit.Category.EXPORTS,
        "export made",
        actor=request.user,
        request=request,
        affected_user=cases.affected_by(recording, request.user),
        object_type="recording",
        object_id=recording.pk,
        object_label=recording.original_filename,
        kind=kind,
    )


def _record_clip(request, clip) -> None:
    """One "Clip downloaded" row per Clip inside any zip."""
    from core import audit, clip_work

    audit.write(
        audit.Category.CLIPS,
        "Clip downloaded",
        actor=request.user,
        request=request,
        object_type="clip",
        object_id=clip.pk,
        object_label=f"{clip.start:.1f}-{clip.end:.1f}",
        burn_captions=clip.burn_captions,
        include_excerpt=clip.include_excerpt,
    )
    clip_work.mark_downloaded(clip, clip.recording.user_id == request.user.pk)


def spool():
    """A temporary file a download is built in (v1.132.0), removed when it
    is closed; the response streams it rather than holding it in memory."""
    import tempfile

    return tempfile.TemporaryFile(prefix="transcribe-download-")


def hand_over_file(spool, filename: str, content_type: str):
    """A download streamed from a spool file, named as hand_over names it."""
    from urllib.parse import quote

    from django.http import FileResponse

    spool.seek(0)
    answer = FileResponse(spool, content_type=content_type)
    answer["Content-Disposition"] = f"attachment; filename*=UTF-8''{quote(filename)}"
    answer["Cache-Control"] = "private, no-store"
    return answer


def hand_over(body, filename: str, content_type: str) -> HttpResponse:
    """A download, named so that the browser keeps the name the app chose."""
    answer = HttpResponse(body, content_type=content_type)
    answer["Content-Disposition"] = f"attachment; filename*=UTF-8''{quote(filename)}"
    return answer


WORD_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


@login_required
def export(request: HttpRequest, recording_id, shape: str) -> HttpResponse:
    """The three exports the viewer offers: Word, text, and Captions."""
    recording = _may_open(request, recording_id)
    if recording is None:
        return HttpResponseNotFound("There is no such recording.")
    if not hasattr(recording, "transcript"):
        return redirect(reverse("viewer", args=[recording.pk]))

    from core import cases

    # Exporting is use of the Case the Recording is in.
    cases.used(recording, by=request.user)

    # With notes (Phase 8 chapter 2): a separate choice, never the default.
    with_notes = request.GET.get("notes") == "1"
    # With the words as spoken (ADR 0026): the same way, only where the
    # English is the chat engine's.
    from core import translation

    with_spoken = request.GET.get("spoken") == "1" and translation.by_engine(
        recording.transcript
    )
    suffix = (" with notes" if with_notes else "") + (
        " with the words as spoken" if with_spoken else ""
    )

    if shape == "word":
        body = word(
            recording,
            request.user.username,
            with_notes=with_notes,
            with_spoken=with_spoken,
        )
        record_export(request, recording, "transcript word" + suffix)
        return hand_over(
            body, export_name(recording, f"transcript{suffix}.docx"), WORD_TYPE
        )

    if shape == "text":
        body = plain_text(
            recording, with_notes=with_notes, with_spoken=with_spoken
        ).encode("utf-8")
        record_export(request, recording, "transcript text" + suffix)
        return hand_over(
            body,
            export_name(recording, f"transcript{suffix}.txt"),
            "text/plain; charset=utf-8",
        )

    body = srt(recording).encode("utf-8")
    record_export(request, recording, "captions")
    return hand_over(
        body, export_name(recording, "captions.srt"), "application/x-subrip"
    )


@login_required
def batch_download(request: HttpRequest, batch_id) -> HttpResponse:
    """The Batch page's one button: every Done Recording of this Batch, as text.

    Recordings still in the queue are simply left out, which is why the button
    says how many are not ready. So is a Recording in a Case that is out of
    reach, because a hidden Case is hidden from every list, page, and zip.
    """
    from core import cases
    from core.recordings import Batch

    batch = Batch.objects.filter(pk=batch_id).select_related("user").first()
    if batch is None or (
        batch.user_id != request.user.pk and not request.user.is_admin
    ):
        return HttpResponseNotFound("There is no such batch.")

    wanted = batch.recordings.select_related("transcript", "user").order_by("created")
    if not cases.folder_management_on():
        wanted = wanted.filter(case__isnull=True)

    shape = zip_shape(request)
    bundle, included = transcripts_zip(wanted, shape, request.user.username)
    for recording in included:
        record_export(request, recording, zip_kind(shape))

    return hand_over_file(bundle, zip_name(zip_label(shape)), "application/zip")


@login_required
def workspace_download(request: HttpRequest, shape: str) -> HttpResponse:
    """The sign-out dialog's downloads: every Done Recording in the Workspace.

    Not offered on the Batch page, which has its own download of its own
    Recordings only. The Workspace is what has no Case: what is in a Case is
    kept, so it is not among the things a person is being offered before they
    lose them.
    """
    recordings = (
        Recording.objects.filter(user=request.user, case__isnull=True)
        .select_related("transcript", "user")
        .order_by("created")
    )

    if shape == "everything":
        bundle, made, clips = everything_zip(recordings, request.user.username)
        for recording, kind in made:
            record_export(request, recording, kind)
        for clip in clips:
            _record_clip(request, clip)
        return hand_over_file(bundle, zip_name("Everything"), "application/zip")

    # My recordings asks for the Word documents with `?as=word` (v1.242.0);
    # the sign-out dialog's own link is the text, as it always was.
    as_shape = zip_shape(request)
    bundle, included = transcripts_zip(recordings, as_shape, request.user.username)
    for recording in included:
        record_export(request, recording, zip_kind(as_shape))
    return hand_over_file(bundle, zip_name(zip_label(as_shape)), "application/zip")


# The Summary and Chat exports -----------------------------------------------------
#
# Each on its own, in layout Record's typography: the cover facts with no
# Appearances table and no Processing record, the header block, the AI notice
# above the Transcript's own notice, then the body with Citations printed as
# [hh:mm:ss] in grey. Summaries and Chat answers are English whatever the
# Transcript's language.


def _open_record_document():
    from docx import Document
    from docx.shared import Inches, Pt

    document = Document()
    normal = document.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(11)
    for section in document.sections:
        section.page_width = Inches(8.5)
        section.page_height = Inches(11)
        section.left_margin = section.right_margin = Inches(1)
        section.top_margin = section.bottom_margin = Inches(1)
    return document


def _office_head(document) -> None:
    """The office logo and name above a cover's title, when the Admin set them."""
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Pt, RGBColor

    from core import branding

    branding.stamp(document)
    name = branding.office_name()
    if name:
        line = document.add_paragraph(name)
        line.alignment = WD_ALIGN_PARAGRAPH.CENTER
        line.runs[0].font.size = Pt(11)
        line.runs[0].font.color.rgb = RGBColor(0x77, 0x77, 0x77)


def _cover(document, recording, transcript, kind: str) -> None:
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Inches, Pt

    _office_head(document)
    heading = document.add_paragraph(title_of(recording))
    heading.alignment = WD_ALIGN_PARAGRAPH.CENTER
    heading.runs[0].bold = True
    heading.runs[0].font.size = Pt(20)
    said = document.add_paragraph(kind)
    said.alignment = WD_ALIGN_PARAGRAPH.CENTER
    said.runs[0].font.size = Pt(13)
    document.add_paragraph()
    in_a_case = (
        [("Case", recording.case.name)] if getattr(recording, "case", None) else []
    )
    _facts(
        document,
        [
            ("Recording", recording.original_filename),
            *in_a_case,
            ("Length", length_of(recording)),
            ("Uploaded", f"{recording.created:{DAY}} by {recording.user.username}"),
            ("Language", language_name(transcript.language)),
            (
                "Processed",
                f"{local(transcript.created):{DAY}} with {engine_of(transcript)}",
            ),
            ("SHA-256", recording.sha256),
        ],
        Inches,
    )
    document.add_paragraph()


def _notices(document, transcript, ai_notice: str) -> None:
    for text in (ai_notice, notice_for(transcript)):
        if text:
            line = document.add_paragraph(text)
            line.runs[0].italic = True


CITED = re.compile(r"(\[\d{1,2}:\d{2}:\d{2}\])")


def _paragraph_with_citations(document, text: str, citations: dict, style=None):
    """One paragraph, the matched times in grey, everything else as it came."""
    from docx.shared import RGBColor

    paragraph = (
        document.add_paragraph(style=style) if style else document.add_paragraph()
    )
    for piece in CITED.split(text):
        if not piece:
            continue
        run = paragraph.add_run(piece)
        if piece in citations:
            run.font.color.rgb = RGBColor(0x77, 0x77, 0x77)
    return paragraph


def _summary_body(document, summary) -> None:
    """The template's parts as Heading 2, read off the lines that end in a colon."""
    for raw in summary.text.splitlines():
        line = raw.rstrip()
        if not line:
            continue
        stripped = line.lstrip("#* ").rstrip()
        if stripped.endswith(":") and len(stripped) <= 60:
            document.add_heading(stripped[:-1], level=2)
            continue
        if stripped.startswith(("- ", "* ", "• ")):
            _paragraph_with_citations(
                document, stripped[2:], summary.citations, style="List Bullet"
            )
            continue
        _paragraph_with_citations(document, line, summary.citations)
    if summary.cut_short:
        note = document.add_paragraph("The answer was cut short.")
        note.runs[0].italic = True


def summary_word(summary, exported_by: str) -> bytes:
    from docx.shared import Inches

    from core import assistant

    recording = summary.recording
    transcript = recording.transcript
    document = _open_record_document()
    _cover(document, recording, transcript, f"Summary ({summary.template_name})")
    written = summary.written_at or summary.created
    _facts(
        document,
        [
            ("Template", f"{summary.template_name} v{summary.template_version}"),
            ("Focus", summary.focus or "none"),
            ("Length", summary.length.capitalize()),
            (
                "Written",
                f"{local(written):{DAY_AND_TIME}} by "
                f"{summary.model or 'the AI assistant'}",
            ),
            ("Exported", f"{timezone.localtime():{DAY_AND_TIME}} by {exported_by}"),
        ],
        Inches,
    )
    document.add_paragraph()
    _notices(document, transcript, assistant.notice(summary.model, written))
    document.add_paragraph()
    _summary_body(document, summary)
    _camera_section(document, transcript)
    stamp_pages(document, title_of(recording), "Summary", recording.sha256)
    holder = io.BytesIO()
    document.save(holder)
    return holder.getvalue()


def _camera_section(document, transcript, *, for_transcript: bool = False) -> None:
    """What the camera showed: the described Moments a summary could draw on."""
    from docx.shared import Pt

    moments = camera_moments(transcript, for_transcript=for_transcript)
    if not moments:
        return
    document.add_paragraph()
    heading = document.add_paragraph(CAMERA_HEADING)
    heading.runs[0].bold = True
    heading.runs[0].font.size = Pt(12)
    legend = document.add_paragraph(CAMERA_LEGEND)
    legend.runs[0].italic = True
    for one in moments:
        line = document.add_paragraph()
        line.paragraph_format.space_after = Pt(4)
        when = line.add_run(f"{camera_when(one)} ")
        when.bold = True
        said = line.add_run(camera_text(one))
        said.italic = True


def chat_word(chat, exported_by: str) -> bytes:
    from docx.shared import Inches

    from core import assistant

    recording = chat.recording
    transcript = recording.transcript
    turns = list(chat.turns.filter(state="done"))
    document = _open_record_document()
    _cover(document, recording, transcript, "Chat")
    first_when = turns[0].answered_at if turns else chat.created
    first_model = next((one.model for one in turns if one.model), "")
    _facts(
        document,
        [
            ("Started", f"{local(chat.created):{DAY_AND_TIME}}"),
            ("Questions", str(len(turns))),
            ("Model", first_model or "the AI assistant"),
            ("Exported", f"{timezone.localtime():{DAY_AND_TIME}} by {exported_by}"),
        ],
        Inches,
    )
    document.add_paragraph()
    _notices(document, transcript, assistant.notice(first_model, first_when))
    for turn in turns:
        document.add_paragraph()
        document.add_heading(f"Question {turn.number}.", level=2)
        asked = document.add_paragraph(turn.question)
        asked.runs[0].italic = True
        for paragraph in turn.answer.split("\n"):
            if paragraph.strip():
                _paragraph_with_citations(document, paragraph, turn.citations)
        if turn.cut_short:
            note = document.add_paragraph("The answer was cut short.")
            note.runs[0].italic = True
    stamp_pages(document, title_of(recording), "Chat", recording.sha256)
    holder = io.BytesIO()
    document.save(holder)
    return holder.getvalue()


CASE_CITED = re.compile(r"(\[Recording \d{1,3}, \d{1,2}:\d{2}:\d{2}\])")


def case_chat_word(chat, exported_by: str) -> bytes:
    """The Case Chat export: the Case's cover facts, then the questions in order.

    The cover lists the Recordings the Chat has read across its questions,
    each with its title, type, upload date and length, in the order first read.
    A Citation prints as the Recording's title and [hh:mm:ss] in grey; one
    whose Recording has left the Case prints as it was written, marked.
    """
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Inches, Pt, RGBColor

    from core import assistant
    from core.recordings import Recording

    case = chat.case
    turns = list(chat.turns.filter(state="done"))
    document = _open_record_document()
    _office_head(document)
    heading = document.add_paragraph(case.name)
    heading.alignment = WD_ALIGN_PARAGRAPH.CENTER
    heading.runs[0].bold = True
    heading.runs[0].font.size = Pt(20)
    from core import settings_store

    said = document.add_paragraph(
        f"{settings_store.chat_name()}: {chat.name}"
        + (f" ({chat.incident.name})" if chat.incident_id else "")
    )
    said.alignment = WD_ALIGN_PARAGRAPH.CENTER
    said.runs[0].font.size = Pt(13)
    document.add_paragraph()

    read: dict[str, dict] = {}
    for turn in turns:
        for one in turn.readings or []:
            read.setdefault(one["recording"], one)
    first_when = turns[0].answered_at if turns else chat.created
    first_model = next((one.model for one in turns if one.model), "")
    _facts(
        document,
        [
            ("Case", case.name),
            ("Owner", case.owner.username),
            ("Recordings read", str(len(read))),
            ("Started", f"{local(chat.created):{DAY_AND_TIME}}"),
            ("Questions", str(len(turns))),
            ("Model", first_model or "the AI assistant"),
            ("Exported", f"{timezone.localtime():{DAY_AND_TIME}} by {exported_by}"),
        ],
        Inches,
    )
    if read:
        document.add_paragraph()
        table = document.add_table(rows=1, cols=4)
        table.style = "Light Grid Accent 1"
        for cell, word in zip(
            table.rows[0].cells,
            ("Recording", "Type", "Uploaded", "Length"),
            strict=True,
        ):
            cell.text = word
        for one in read.values():
            row = table.add_row().cells
            row[0].text = one["title"]
            row[1].text = one.get("type") or ""
            row[2].text = one.get("uploaded") or ""
            row[3].text = one.get("length") or ""
    document.add_paragraph()

    # The AI notice, the Transcription notice, and the Translation notice when
    # any Recording read was translated, each filled from a Transcript read.
    notices = [assistant.notice(first_model, first_when)]
    seen_kinds: set[str] = set()
    for one in read.values():
        recording = Recording.objects.filter(pk=one["recording"]).first()
        transcript = getattr(recording, "transcript", None) if recording else None
        if transcript is None or transcript.task_run in seen_kinds:
            continue
        seen_kinds.add(transcript.task_run)
        notices.append(notice_for(transcript))
    for text in notices:
        if text:
            line = document.add_paragraph(text)
            line.runs[0].italic = True

    titles = {key: one["title"] for key, one in read.items()}
    for turn in turns:
        document.add_paragraph()
        document.add_heading(f"Question {turn.number}.", level=2)
        asked = document.add_paragraph(turn.question)
        asked.runs[0].italic = True
        # What the question read (Phase 9 chapter 6), under it.
        from core import case_scope

        read_words = case_scope.read_words(turn) if getattr(turn, "route", "") else ""
        if read_words:
            scope_line = document.add_paragraph(read_words)
            scope_line.runs[0].italic = True
            scope_line.runs[0].font.color.rgb = RGBColor(0x77, 0x77, 0x77)
        for paragraph in turn.answer.split("\n"):
            if not paragraph.strip():
                continue
            line = document.add_paragraph()
            for piece in CASE_CITED.split(paragraph):
                if not piece:
                    continue
                where = (turn.citations or {}).get(piece)
                if where is None:
                    line.add_run(piece)
                    continue
                if isinstance(where, dict) and where.get("recording"):
                    title = titles.get(where["recording"], "recording removed")
                    run = line.add_run(f"{title} [{clock(where['seconds'])}]")
                else:
                    # An incident citation: the time on the incident clock.
                    run = line.add_run(piece)
                run.font.color.rgb = RGBColor(0x77, 0x77, 0x77)
        if turn.cut_short:
            note = document.add_paragraph("The answer was cut short.")
            note.runs[0].italic = True
    stamp_pages(document, case.name, "Case chat", case.name)
    holder = io.BytesIO()
    document.save(holder)
    return holder.getvalue()


def case_chat_name(chat) -> str:
    return (
        f"{safe_name(chat.case.name)} - case chat "
        f"{local(chat.created):%Y-%m-%d %H%M}.docx"
    )


def summary_name(summary) -> str:
    when = summary.written_at or summary.created
    return (
        f"{safe_name(title_of(summary.recording))} - summary "
        f"({safe_name(summary.template_name)}) {local(when):%Y-%m-%d %H%M}.docx"
    )


def chat_name(chat) -> str:
    return (
        f"{safe_name(title_of(chat.recording))} - chat "
        f"{local(chat.created):%Y-%m-%d %H%M}.docx"
    )

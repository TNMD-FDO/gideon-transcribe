"""The viewer: reading a Transcript, and correcting it.

The Transcript comes first, at reading width. Everything else on the page is
there to serve reading it: the player above, the speakers beside it, and the
tools out of the way until they are wanted.
"""

from __future__ import annotations

import json
import logging
import tempfile
from pathlib import Path

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import Http404, HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from core import (
    assistant,
    audit,
    case_bar,
    cases,
    clock_check,
    documents,
    doubt,
    engine,
    home,
    notes,
    one_reading,
    settings_store,
    translation,
)
from core.jobs import Segment
from core.media_access import media_root
from core.recordings import Recording

log = logging.getLogger("transcribe.viewer")

# One colour per Speaker, used for the name and the bar beside the row, so
# that the same person is the same colour everywhere. They
# are the stylesheet's own tokens rather than fixed colours, because each one
# has a light and a dark value and a person may be reading in either.
SPEAKER_COLOURS = [
    "var(--sp1)",
    "var(--sp2)",
    "var(--sp3)",
    "var(--sp4)",
    "var(--sp5)",
    "var(--sp6)",
    "var(--sp7)",
    "var(--sp8)",
]


def speakers_of(transcript, case_people: list[dict]) -> list[dict]:
    """The Speakers on a Transcript as every page names and colours them:
    name, colour, Role and whether it is the Call system. Shared by the
    recording page, the Speakers page and the picker (v1.142.0)."""
    if transcript is None:
        return []
    # order_by("speaker") is not for the order: it clears the Segment's own
    # ordering, which is by start and id. Without that, Django puts those
    # two columns in the SELECT to order by them, DISTINCT then sees every
    # row as different, and the panel shows one chip per segment instead of
    # one per speaker.
    names = list(
        transcript.segments.filter(same_as_other_side=False)
        .exclude(speaker="")
        .order_by("speaker")
        .values_list("speaker", flat=True)
        .distinct()
    )
    # The Case's People once (v1.134.0), for the roles and the rename box.
    roles = {one["name"].strip().casefold(): one["role"] for one in case_people}
    from core import call_system
    from core.assistant import _is_a_label as is_a_label

    return [
        {
            "name": name,
            # The Call system (ADR 0021) is grey, not a Speaker's colour.
            "colour": (
                "var(--muted)" if call_system.is_system(name) else colour_for(number)
            ),
            # The Role badge, inside a Case, when the name is a Person's.
            "role": roles.get(name.strip().casefold(), ""),
            "system": call_system.is_system(name),
            # Still the engine's own label, no name given yet (v1.260.0).
            "unnamed": is_a_label(name) and not call_system.is_system(name),
        }
        for number, name in enumerate(names)
    ]


@login_required
def picker(request: HttpRequest, recording_id) -> JsonResponse:
    """What the speaker picker offers (v1.142.0): the speakers on this
    recording with their samples, the Case's People not yet on it with
    where their voice can be heard, and the Admin's roles for someone new."""
    recording = Recording.objects.filter(pk=recording_id).first()
    if recording is None or not cases.standing(recording, request.user):
        return JsonResponse({"error": "no such recording"}, status=404)
    transcript = getattr(recording, "transcript", None)
    if transcript is None:
        empty = {"on_call": [], "people": [], "roles": [], "in_case": False}
        return JsonResponse(empty)
    from core import speakers_page

    speakers = speakers_of(transcript, _people_of(recording))
    # Asked who one whole Speaker is (v1.260.0): the Case's People by voice.
    whose = (request.GET.get("for") or "").strip()
    if whose not in {one["name"] for one in speakers}:
        whose = ""
    offer = speakers_page.picker(recording, transcript, speakers, whose=whose)
    # The label a new Speaker with no name yet would take (v1.283.0).
    offer["next_label"] = next_label(transcript)
    return JsonResponse(offer)


# The most lines one naming line by line may carry (v1.284.0): a long
# recording's Speaker can still be given whole by "The rest are all".
BY_LINE_AT_ONCE = 20000

# The most lines one Correct multiple lines may carry (v1.283.0).
LINES_AT_ONCE = 2000


def colour_for(index: int) -> str:
    return SPEAKER_COLOURS[index % len(SPEAKER_COLOURS)]


def open_recording(request: HttpRequest, recording_id) -> Recording | None:
    """The Recording, if this person may open it, with the Admin row written.

    An Admin may open anybody's material, and every opening writes a row
    naming the Admin, the item, and the owner. The banner on the page says the
    same thing to the Admin.
    """
    recording = (
        Recording.objects.filter(pk=recording_id)
        .select_related("user", "case", "case__owner")
        .first()
    )
    if recording is None:
        return None

    # A Recording in a Case the Retention policy has put in the Recycle bin is
    # nobody's to open, an Admin's included, until the Case is restored.

    standing = cases.standing(recording, request.user)
    if not standing:
        return None

    if standing == "own":
        if recording.is_dictation:
            from core import dictation

            dictation.note_used(recording, by=request.user)
        # A Collaborator's opening names the owner as the affected user, so
        # the log's "Access to their material" filter shows it beside Admins'.
        audit.write(
            audit.Category.RECORDINGS,
            "Recording opened",
            actor=request.user,
            request=request,
            affected_user=cases.affected_by(recording, request.user),
            object_type="recording",
            object_id=recording.pk,
            object_label=recording.original_filename,
        )
        return recording

    audit.write(
        audit.Category.ADMIN,
        "another user's item opened",
        actor=request.user,
        request=request,
        affected_user=recording.user,
        object_type="recording",
        object_id=recording.pk,
        object_label=recording.original_filename,
        item="recording",
    )
    return recording


# The tabs of the work area, and the windows a person may open: each tab in
# its own window, and the Speakers window for tagging voices while it plays.
# (Moments was a tab from v1.38.0 to v1.51.0.)
PANELS = ["clips", "summary", "chat", "details"]
WINDOWS = PANELS + ["speakers"]
WINDOW_TITLES = {
    "clips": "Clips",
    "summary": "Summary",
    "chat": "Chat",
    "details": "Details",
    "speakers": "Speakers",
}


@login_required
def viewer(request: HttpRequest, recording_id) -> HttpResponse:
    """The page itself."""
    recording = open_recording(request, recording_id)
    if recording is None:
        # The same answer as a case somebody is not on (v1.123.0).
        raise Http404("not this person's recording")

    # Opening a Recording in a Case is use of that Case, so its Retention
    # clock moves. An Admin looking into somebody else's does not count.
    cases.used(recording, by=request.user)

    return render(
        request,
        "viewer.html",
        {
            "page": "viewer",
            # The case bar (v1.171.0): the case page's head carried along.
            "case_bar": (
                case_bar.bar(recording.case, on="recordings", here=recording.title)
                if recording.case_id
                else None
            ),
            "panels_shown": PANELS,
            "here_case": home.here_case_for(request.user, recording.case),
            **_page_context(request, recording),
        },
    )


@login_required
def window(request: HttpRequest, recording_id, panel: str) -> HttpResponse:
    """One tab of the work area, or the Speakers window, in a window of its own.

    The page it belongs to is already open and has written its rows; this is
    a second view of the same Recording, kept in step with the page through
    the browser's own channel between them. A tab the page does not offer is
    not offered here either.
    """
    if panel not in WINDOWS:
        raise Http404
    recording = (
        Recording.objects.filter(pk=recording_id)
        .select_related("user", "case", "case__owner")
        .first()
    )
    if recording is None or not cases.standing(recording, request.user):
        raise Http404("not this person's recording")
    context = _page_context(request, recording)
    transcript = context["transcript"]
    features = context["assistant"]
    offered = {
        "clips": bool(settings_store.get("clips_available")),
        "summary": bool(features["summary"] and transcript is not None),
        "chat": bool(features["chat"] and transcript is not None),
        "details": True,
        "speakers": transcript is not None,
    }
    if not offered[panel]:
        raise Http404
    if panel == "speakers":
        # The Speakers page in a window of its own (v1.50.0; before that a
        # window with a roster of its own): the guided page since v1.154.0,
        # which the window had shown in its classic form until then.
        from core import speakers_page

        return render(
            request,
            "speakers-guided.html",
            speakers_page.context(request, recording, in_window=True),
        )
    return render(
        request,
        "viewer-window.html",
        {
            "page": "viewer",
            "panel": panel,
            "panel_title": WINDOW_TITLES[panel],
            "panels_shown": [panel],
            **context,
        },
    )


def _speakers_pass_running(recording) -> bool:
    from core import live

    return live.speakers_pass_state(recording) in ("waiting", "running")


def _assignment_context(recording, user) -> dict:
    """The head's pill and the action line's button (Phase 9 chapter 3)."""
    from core import assignments

    if recording.case_id is None or recording.assigned_to_id is None:
        return {"assigned": False}
    mine = recording.assigned_to_id == user.pk
    reviewed = recording.reviewed_on is not None
    return {
        "assigned": True,
        "mine": mine,
        "to": "you" if mine else recording.assigned_to.shown_name,
        "reviewed": reviewed,
        "reviewed_words": assignments.reviewed_words(recording, user),
        "may_mark": assignments.may_mark(recording, user),
        "my_notes": assignments.my_notes_on(recording, user),
    }


def type_hint(recording) -> dict | None:
    """The quiet line with the type picker (v1.147.1): on a Recording in a
    Case with no type, while the Speaker check is on and Voices help the
    check lists some types, so a person sees why the check read the words
    alone and can give the type where they stand. None otherwise."""
    from core import cases

    if recording.case_id is None or not cases.folder_management_on():
        return None
    if (recording.recording_type or "").strip():
        return None
    if not settings_store.get("speaker_check_available"):
        return None
    listed = [
        one.strip()
        for one in (settings_store.get("voices_types") or "").splitlines()
        if one.strip()
    ]
    if not listed:
        return None
    from core import call_system

    types = cases.recording_types()
    # The Call system found by its phrases (v1.149.0): the line says the
    # announcements were heard and offers the jail-call type in one press,
    # when the office's list has such a type.
    heard = call_system.found_by_phrases(getattr(recording, "transcript", None))
    suggested = next(
        (one for one in types if one.strip().casefold() == call_system.JAIL_CALL_TYPE),
        "",
    )
    return {
        "listed": listed,
        "listed_text": ", ".join(listed),
        "types": types,
        "description": recording.description or "",
        "heard": heard,
        "suggested": suggested if heard else "",
    }


def _mark_own_officer(recording, speakers: list[dict]) -> dict | None:
    """Whose camera made this recording (v1.287.0; Phase 12 chapter 4), and
    the mark on a Speaker who has that name: "wore this camera". It says
    whose camera it is, never who is speaking."""
    from core import camera_paths

    officer = camera_paths.own_officer(recording)
    if officer is None:
        return None
    name = officer["name"].casefold()
    for speaker in speakers:
        if " ".join(str(speaker["name"]).split()).casefold() == name:
            speaker["camera_mark"] = officer["mark"]
    return officer


def _has_path(recording) -> bool:
    from core import camera_paths

    return camera_paths.on() and camera_paths.of(recording) is not None


def _page_context(request: HttpRequest, recording: Recording) -> dict:
    """What the viewer's page and its windows are drawn from."""
    from core import comparison, exports

    transcript = getattr(recording, "transcript", None)
    # Ready, not merely present: the copy is written under another name until
    # it is whole, and the flag is set only once the waveform is there too.
    # Recognition finishes before the copy does, so a page opened in between
    # shows "Preparing video" and asks again until this says yes.
    playback = recording.playback_path() if recording.playback_ready else None

    case_people = _people_of(recording)
    speakers = speakers_of(transcript, case_people)
    camera_officer = _mark_own_officer(recording, speakers)

    job = recording.jobs.order_by("-created").first()
    from core import incidents

    return {
        "recording": recording,
        # The no-type line (v1.147.1): a recording in a Case with no type,
        # while the voice listens on some types, says so with the picker.
        "type_hint": type_hint(recording),
        # All cameras (Phase 6 chapter 1): the incident page at this moment,
        # for a placed camera of an incident.
        "all_cameras": incidents.link_for(recording),
        # Which of the AI assistant's three features the page offers;
        # the panels' contents come from the assistant's own endpoint.
        "assistant": assistant.features(),
        # Ask Gideon (Phase 7 chapter 5): the drawer takes the page's Chat panel in.
        "gideon_kind": (
            "recording"
            if assistant.features()["chat"] and transcript is not None
            else ""
        ),
        "gideon_on": bool(
            assistant.features()["chat"]
            and transcript is not None
            and engine.is_reachable()
        ),
        # Why the button is greyed, in words, whichever the reason (v1.75.1).
        "gideon_why": (
            engine.WHAT_TO_SAY[engine.UNREACHABLE]
            if not engine.is_reachable()
            else "The chat is off for this office."
            if not assistant.features()["chat"]
            else "There is no transcript yet to ask about."
            if transcript is None
            else ""
        ),
        # The Case's People, for the rename box to offer; none in a Workspace.
        "people": case_people,
        "speaker_roles": _roles_if_in_a_case(recording),
        # The case's Chat tab, for the link under the viewer's chat.
        "case_chat_url": _case_chat_url(recording),
        # The rest of the case, so somebody working through a matter moves
        # between its recordings without going back to the case page.
        "in_case": (in_case := _the_rest_of_the_case(recording)),
        # The recording walker in the head (Phase 13 chapter 2, v1.221.0):
        # where this recording stands in the case and the ready ones either
        # side; it took the place of the list under the video.
        "walk": _walk_hand_off(_walk(in_case), recording, request.user),
        # The Map tab (Phase 13 chapter 2, release 3, v1.223.0): its shape by
        # what the recording holds, and the case map's context when there is
        # one to draw.
        "map_tab": (
            map_shape := map_tab(
                recording,
                bool(playback and playback.suffix == ".mp4")
                or (playback is None and _expects_video(recording)),
            )
        ),
        **(_map_tab_context(recording, request.user) if map_shape else {}),
        "transcript": transcript,
        # The notice the exports print, above the words on the page too
        # (v1.248.0): a person reading here is told what a reader of the
        # export is told.
        "transcript_notice": (
            exports.notice_for(transcript) if transcript is not None else ""
        ),
        # Over a Recording whose audio is not clear, and only there
        # (Doubtful words, v1.279.0): one banner at the head of the
        # Transcript's window, which stays there (v1.299.0).
        "doubt_banner": doubt.banner(transcript),
        # The speakers pass over a Live recording still to land (v1.94.0).
        "speakers_pass_running": _speakers_pass_running(recording),
        "speakers": speakers,
        # Whose camera made this recording, as its path file says (v1.287.0;
        # Phase 12 chapter 4): one quiet sentence beside the Speakers.
        "camera_officer": camera_officer,
        "language_name": (
            exports.language_name(transcript.language) if transcript is not None else ""
        ),
        # The English from the words as spoken (ADR 0026, v1.162.0): the
        # head's pill, its state, and the export menu's second pair.
        "by_engine": translation.by_engine(transcript) if transcript else False,
        "english_state": translation.words(transcript) if transcript else ("", ""),
        "has_english": (
            transcript.segments.exclude(english="").exists() if transcript else False
        ),
        "sides": list(recording.sides.all()),
        "job": job,
        "is_someone_elses": cases.standing(recording, request.user) == "admin",
        # Assigned to and Reviewed (Phase 9 chapter 3).
        "assignment": _assignment_context(recording, request.user),
        # What Undo in the Speakers panel would undo, in words.
        "last_change": last_change_line(transcript) if transcript else "",
        # What that change did, said for the page (v1.260.0): the line above
        # the transcript after a Speaker is named or a line changes hands.
        "last_change_told": last_change_told(transcript) if transcript else {},
        # Listen again (v1.283.0): what the voice is doing, or did, about the
        # Speakers whose lines a person moved.
        "voices_again": _voices_again_told(transcript) if transcript else {},
        "being_replaced": being_replaced(recording),
        # The last Process again failed after this transcript was made
        # (v1.141.1): said on the page, since the earlier transcript staying
        # had looked like the new one landing with the old speakers and names.
        "replacement_failed": replacement_failed(recording),
        # The Export menu's with-notes entries show only while a line has one.
        "has_notes": bool(
            transcript is not None and transcript.segments.exclude(note="").exists()
        ),
        # The reports (Phase 12 chapter 11, v1.213.0): the Reports line on
        # Details, the comparisons against this camera and the documents
        # about it, with the doors to the case's shelf. The Report tab and
        # Add the report left with v1.212.0.
        "documents_on": documents.on() and bool(recording.case_id),
        "reports": (
            comparison.details_line(recording)
            if documents.on() and recording.case_id
            else None
        ),
        "media_url": (f"{media_root(recording)}/{playback.name}" if playback else ""),
        # While the copy is still being written there is no file to judge
        # by, so the overlay's word comes from the probe: "Preparing
        # video" for a recording with a picture, and not "audio".
        # Where a line was said (Phase 12 chapter 4): the row's "where" press,
        # for a recording with a path file while Maps are on.
        "has_path": _has_path(recording),
        "is_video": (
            bool(playback and playback.suffix == ".mp4")
            or (playback is None and _expects_video(recording))
        ),
        "waveform_url": (
            f"{media_root(recording)}/waveform.json"
            if recording.playback_ready and recording.waveform_path.exists()
            else ""
        ),
        "frame_rate": frame_rate(recording),
    }


@login_required
def segments(request: HttpRequest, recording_id) -> JsonResponse:
    """The Transcript itself, as the page reads it; with ?words=0, the lines
    without their word timings (v1.134.0)."""
    recording = Recording.objects.filter(pk=recording_id).first()
    if recording is None or not cases.standing(recording, request.user):
        return JsonResponse({"error": "no such recording"}, status=404)

    transcript = getattr(recording, "transcript", None)
    if transcript is None:
        return JsonResponse({"segments": []})
    with_words = request.GET.get("words", "1") != "0"

    from core import live, speakers_page

    # The lines whose timing is a guess (v1.141.0): a phrase the recogniser
    # repeated, or words spread far thinner than the recording's pace.
    guessed = speakers_page.guesses(transcript)
    # The second copy of what both Sides heard is kept in the database and
    # left out of the reading, so the announcement at the head of a call is
    # read once rather than twice.
    shown = list(
        transcript.segments.filter(same_as_other_side=False).select_related("note_by")
    )
    # Doubtful words (v1.279.0): the Repeats among a badly hit Recording's
    # lines; empty for every other. Unclear audio marks no line from
    # v1.299.0, when the banner took its place.
    doubted = doubt.marks(shown)
    # Whether a line labelled English waits for its English too (v1.320.4).
    every = translation.every_line(transcript)

    return JsonResponse(
        {
            "word_timestamps": transcript.word_timestamps,
            "word_timestamps_reason": transcript.word_timestamps_reason,
            # The speakers pass over a Live recording (v1.94.0): "", waiting,
            # running, done or failed; the page watches it while it runs.
            "speakers_pass": live.speakers_pass_state(recording),
            # The notes where nothing was said (v1.99.0), shown between the
            # lines at their moments and never as lines.
            "moment_notes": [
                notes.moment_json(one) for one in notes.moments_of(recording)
            ],
            # What both Sides of a call said together: shown once, named for
            # both, and counted here so the page can say so plainly.
            "shared_segments": transcript.shared_segments,
            # The English from the words as spoken (ADR 0026, v1.162.0):
            # whether this Transcript's English is the engine's, and where
            # the run stands, so the page can show the switch and the state.
            "translation": {
                "by_engine": translation.by_engine(transcript),
                **translation.state_json(transcript),
            },
            "segments": [
                {
                    "id": segment.pk,
                    "start": segment.start,
                    "end": segment.end,
                    "text": segment.text,
                    # The line's language and its English (ADR 0026); `awaits`
                    # when the English is still to be written.
                    "language": segment.language,
                    "english": segment.english,
                    "awaits": translation.awaits(segment, every),
                    "speaker": segment.speaker,
                    # A Checked line (v1.284.0), shown since v1.286.0.
                    "checked": segment.checked,
                    "corrected": segment.corrected,
                    "guess": segment.pk in guessed,
                    # The clock verdict (ADR 0022, v1.151.0): None when the
                    # audio agrees with the line's clock.
                    "clock": clock_check.verdict_json(segment),
                    # A Repeat shown once, or a line of Unclear audio
                    # (Doubtful words, v1.279.0); on almost every line, None.
                    "doubt": doubted.get(segment.pk),
                    # The word timings, unless ?words=0 asked for the lines
                    # alone (v1.134.0): the Speakers page draws no words,
                    # and they were most of the answer.
                    **({"words": segment.words or []} if with_words else {}),
                    # The note on the line (Phase 8 chapter 2).
                    **notes.line_json(segment),
                }
                for segment in shown
            ],
        }
    )


@login_required
def find(request: HttpRequest, recording_id) -> JsonResponse:
    """Find on the recording's page (v1.97.0): the lines that carry a close
    form of what was typed, and what the camera showed. The page finds the
    exact words itself. The term is never logged."""
    recording = Recording.objects.filter(pk=recording_id).first()
    if recording is None or not cases.standing(recording, request.user):
        return JsonResponse({"error": "no such recording"}, status=404)
    from core import case_search

    return JsonResponse(case_search.find_in(recording, asked_words(request)))


def asked_words(request: HttpRequest) -> str:
    """The Find box's words, from a posted body (v1.130.0) so that they never
    ride in a URL the front door's request record would keep; a GET with
    ?q= is read still, for an older page."""
    if request.method == "POST":
        try:
            body = json.loads(request.body or b"{}")
        except json.JSONDecodeError:
            body = {}
        typed = body.get("q", "") if isinstance(body, dict) else ""
        return str(typed or "")[:200]
    return request.GET.get("q", "")[:200]


# The Preview (v1.98.0): how far each side of the moment its lines reach.
AROUND_BEFORE = 45.0
AROUND_AFTER = 90.0


# A still's height in lines (v1.185.0): twice the card's 54 px, so it is
# crisp on a dense screen, and small enough that a frame is a few tenths of a
# second to cut and a few kilobytes to send.
STILL_HEIGHT = 108
# A still is cut while the person waits, so it gets seconds, not the two
# minutes a description's frames get on the worker.
STILL_TIMEOUT = 20


@login_required
def still(request: HttpRequest, recording_id) -> HttpResponse:
    """One frame of a video at a moment (Phase 10 chapter 5, v1.185.0): the
    still a forming card, a day card and the picker show, cut on request from
    the playback copy by the grabber the notes export uses, sent as content
    to whoever may open the recording, and never kept, as Phase 4 rules.
    Not found for anybody else, for an audio recording, for a moment past the
    end, and for a frame that cannot be cut: the card keeps its name."""
    from core import incidents, media, numbers

    recording = Recording.objects.filter(pk=recording_id).first()
    if recording is None or not cases.standing(recording, request.user):
        raise Http404("no such recording")
    if not incidents.is_video(recording):
        raise Http404("not a video")
    source = recording.playback_path()
    if source is None or source.suffix != ".mp4":
        raise Http404("no playback copy")
    at = numbers.finite(
        request.GET.get("t", "0"), least=0.0, most=numbers.A_DAY_AND_MORE
    )
    if at is None:
        at = 0.0
    length = float(recording.duration_seconds or 0)
    if length and at > length:
        raise Http404("past the end")
    Path(settings.SCRATCH_DIR).mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(
        prefix="still-", dir=str(settings.SCRATCH_DIR)
    ) as folder:
        try:
            written = media.grab_frames(
                Path(source),
                Path(folder),
                [float(at)],
                height=STILL_HEIGHT,
                timeout=STILL_TIMEOUT,
            )
        except media.MediaError as problem:
            raise Http404("no frame") from problem
        data = written[0].read_bytes()
    answer = HttpResponse(data, content_type="image/jpeg")
    # Never kept on the disk of the machine that looked, like every
    # playback copy and a report's page pictures.
    answer["Cache-Control"] = "private, no-store"
    return answer


@login_required
def around(request: HttpRequest, recording_id) -> JsonResponse:
    """The Preview's reading (v1.98.0): the recording's lines around one
    moment, with what the card needs to play it, to open it and to write a
    note. Read by whoever may read the transcript; nothing is written and
    the moment is never logged.

    What the camera showed comes with the lines only when it is asked for
    (`seen=1`, v1.234.0), and only a chat answer's reference and a Search
    hit ask: those are the two places a person meets a seen moment, and the
    player opened from anywhere else (a note, the chronology, the Map, a
    comparison, a voice) plays the words alone."""
    from core import camera_paths, exports, incidents, speakers_page
    from core.assistant import DONE, Moment

    recording = Recording.objects.filter(pk=recording_id).first()
    if recording is None or not cases.standing(recording, request.user):
        return JsonResponse({"error": "no such recording"}, status=404)
    from core import numbers

    at = numbers.finite(
        request.GET.get("t", "0"), least=0.0, most=numbers.A_DAY_AND_MORE
    )
    if at is None:
        at = 0.0
    # The whole recording (Phase 9 chapter 4, the Notes page's pop-out): every
    # line, not the minutes around the moment.
    whole = request.GET.get("whole", "") == "1"
    with_seen = request.GET.get("seen", "") == "1"
    length = float(recording.duration_seconds or 0)
    if whole:
        low, high = 0.0, max(length, at) + 1.0
    else:
        low, high = max(0.0, at - AROUND_BEFORE), at + AROUND_AFTER
    transcript = getattr(recording, "transcript", None)
    lines = []
    seen = []
    if transcript is not None:
        lines = list(
            transcript.segments.filter(
                same_as_other_side=False, end__gte=low, start__lte=high
            )
            .select_related("note_by")
            .order_by("start")
        )
    if transcript is not None and with_seen:
        seen = list(
            Moment.objects.filter(
                transcript=transcript,
                state=DONE,
                source=Moment.INTERVAL,
                span_end__gte=low,
                span_start__lte=high,
            )
            .exclude(text="")
            .order_by("at")
        )
    # The line the citation points to: the one that starts in that second,
    # as the pill's hover has it. When none does, the citation is of what
    # was seen. A note goes on the line being spoken at the moment, and
    # where nothing is being said it is kept at the moment itself (v1.99.0:
    # it used to fall to the nearest line, which a silence put a minute off).
    cited = next((one for one in lines if int(one.start) == int(at)), None)
    shown = None
    if cited is None:
        shown = next(
            (one for one in seen if one.span_start <= at <= max(one.span_end, one.at)),
            None,
        )
        if shown is None:
            # The chat cites the Digest's times, which need not fall inside
            # a description's own span: the nearest one within half a minute.
            near = [one for one in seen if abs(one.at - at) <= 30.0]
            shown = min(near, key=lambda one: abs(one.at - at)) if near else None
    spoken = cited if cited is not None else notes.spoken_at(transcript, at)
    silence = notes.silence_at(transcript, at) if spoken is None else None
    playback = recording.playback_path() if recording.playback_ready else None
    replaced = being_replaced(recording)
    camera = incidents.incident_of(recording) if incidents.on() else None
    from core import assignments, assistant

    return JsonResponse(
        {
            "title": exports.title_of(recording),
            # The Notes page's left side (Phase 9 chapter 4): the facts its
            # head and its fold show, and the waveform's peaks.
            "length": exports.clock(length) if length else "",
            "length_seconds": length,
            "type": recording.recording_type,
            # The bar's sides control (v1.122.0): the two Sides' names on a
            # two-channel call, as the recording page's Balance has them.
            "two_channel": recording.is_two_channel_call,
            "sides": (
                [str(side) for side in recording.sides.all()]
                if recording.is_two_channel_call
                else []
            ),
            "summarised": assistant.Summary.objects.filter(
                recording=recording, state=assistant.DONE
            ).exists(),
            "overview": assistant.overview_of(recording),
            "waveform": (
                f"{media_root(recording)}/waveform.json"
                if recording.playback_ready and recording.waveform_path.exists()
                else ""
            ),
            "assigned": (
                recording.assigned_to.shown_name if recording.assigned_to_id else ""
            ),
            "reviewed": assignments.reviewed_words(recording, request.user),
            "may_mark": assignments.may_mark(recording, request.user),
            "whole": whole,
            "seconds": at,
            "clock": exports.clock(at),
            "from": low,
            "to": high,
            "media": f"{media_root(recording)}/{playback.name}" if playback else "",
            "is_video": bool(playback and playback.suffix == ".mp4"),
            "open": f"{reverse('viewer', args=[recording.pk])}?t={at:.1f}",
            "all": incidents.all_cameras_url(recording, at),
            "note_url": f"/recording/{recording.pk}/segment/",
            "can_note": not replaced,
            "why_not": (
                "This transcript is being replaced, so a note cannot be written "
                "until the new one lands."
                if replaced
                else ""
            ),
            # A note on a synced camera's line is an event on the chronology.
            "on_chronology": bool(camera is not None and camera.is_synced()),
            "cited": cited.pk if cited is not None else None,
            "cited_seen": str(shown.pk) if shown is not None else None,
            "note_on": spoken.pk if spoken is not None else None,
            # The clock verdict of the moment's line (ADR 0022, v1.151.0),
            # so the Preview plays to where the sound is and says so; and
            # the samples of one speaker on this recording, when asked
            # (?speaker=), for the Preview's row of plays.
            "clock_verdict": clock_check.verdict_json(spoken) if spoken else None,
            "samples": (
                speakers_page.samples_for(transcript, request.GET.get("speaker", ""))
                if transcript is not None and request.GET.get("speaker")
                else []
            ),
            # v1.99.0: where the Note button writes, and the silence it is in.
            "note_at_url": f"/recording/{recording.pk}/note-at",
            "silence": (
                {
                    **silence,
                    "words": "Nothing is said for "
                    + _span_words(silence["seconds"])
                    + ".",
                }
                if silence
                else None
            ),
            "moment_notes": [
                notes.moment_json(one) for one in notes.moments_of(recording, low, high)
            ],
            "lines": [
                {
                    "id": one.pk,
                    "start": one.start,
                    "end": one.end,
                    "clock": exports.clock(one.start),
                    "speaker": one.speaker,
                    "text": translation.reading(one),
                    "verdict": clock_check.verdict_json(one),
                    **notes.line_json(one),
                }
                for one in lines
            ],
            # What the camera's own file says was happening (v1.238.0), for
            # the line the player keeps in step with the picture; None
            # without a path file, and the player then shows no line.
            "status": camera_paths.status_spans(recording, low, high),
            "seen": [
                {
                    "id": str(one.pk),
                    "at": one.at,
                    "clock": exports.clock(one.at),
                    "text": one.text,
                }
                for one in seen
            ],
        }
    )


def _span_words(seconds: float) -> str:
    """ "47 seconds", "1 minute 47 seconds", "12 minutes"."""
    whole = int(round(seconds))
    minutes, rest = divmod(whole, 60)
    parts = []
    if minutes:
        parts.append(f"{minutes} minute{'' if minutes == 1 else 's'}")
    if rest or not minutes:
        parts.append(f"{rest} second{'' if rest == 1 else 's'}")
    return " ".join(parts)


@login_required
@require_POST
def note_at(request: HttpRequest, recording_id) -> JsonResponse:
    """A note written at a moment (v1.99.0), from the Preview. The app picks
    where it is kept: on the line being spoken at that moment, as any note
    on a line, or at the moment itself when nothing is being said. With an
    id, the note at a moment of that id is changed, or removed when its
    words are cleared. The audit row never holds the words."""
    recording = Recording.objects.filter(pk=recording_id).first()
    if recording is None or not cases.standing(recording, request.user):
        return JsonResponse({"error": "no such recording"}, status=404)

    cases.used(recording, by=request.user)

    if being_replaced(recording):
        return JsonResponse(
            {
                "error": "This transcript is being replaced, so a note cannot be "
                "written until the new one lands."
            },
            status=409,
        )
    try:
        wanted = json.loads(request.body or b"{}")
    except json.JSONDecodeError:
        return JsonResponse({"error": "that could not be read"}, status=400)
    words = wanted.get("note", "")
    # Where the note came from (Phase 12 chapter 6): the map says so, in the
    # app's own words; nothing else the page sends is kept.
    origin = None
    if wanted.get("from") == "map":
        origin = {"kind": "map", "words": "from the map"}
    if wanted.get("id"):
        one = notes.MomentNote.objects.filter(
            pk=wanted["id"], recording=recording
        ).first()
        if one is None:
            return JsonResponse({"error": "no such note"}, status=404)
        saved = notes.set_moment_note(one, words, by=request.user, request=request)
        return JsonResponse({"saved": True, "on": "moment", "moment": saved})
    from core import numbers

    at = numbers.finite(wanted.get("at"), least=0.0, most=numbers.A_DAY_AND_MORE)
    if at is None:
        return JsonResponse({"error": "that is not a moment"}, status=400)
    length = recording.duration_seconds
    if at < 0 or (length and at > float(length) + 1):
        return JsonResponse(
            {"error": "that moment is not in the recording"}, status=400
        )
    spoken = notes.spoken_at(getattr(recording, "transcript", None), at)
    if spoken is not None:
        saved = notes.set_note(
            spoken, words, by=request.user, request=request, origin=origin
        )
        return JsonResponse({"saved": True, "on": "line", "line": spoken.pk, **saved})
    saved = notes.note_at(
        recording, at, words, by=request.user, request=request, origin=origin
    )
    return JsonResponse({"saved": True, "on": "moment", "moment": saved})


def replacement_failed(recording) -> str:
    """The plain reason when the latest Process again of this Recording
    failed after its Transcript was made, else "" (v1.141.1)."""
    from core.jobs import JobState

    transcript = getattr(recording, "transcript", None)
    if transcript is None:
        return ""
    again = recording.jobs.filter(batch__is_reprocessing=True)
    last = again.filter(created__gt=transcript.created).order_by("-created").first()
    if last is None or last.state != JobState.FAILED:
        return ""
    return last.failure_message or "the transcription service failed"


def split_line(
    transcript, segment, *, at: int, part: str, to: str, by, request=None
) -> int:
    """A mixed line split at a word (v1.145.0): the words from `at` become a
    line of their own; the `part` named ("second" or "first") goes to `to`,
    the other keeps the line's speaker. One change Undo puts back whole."""
    from core import people
    from core.jobs import Segment, Transcript

    words = [w for w in (segment.words or []) if isinstance(w, dict)]
    if not to or at <= 0 or at >= len(words):
        return 0

    def text_of(ws) -> str:
        return " ".join(
            str(w.get("word") or w.get("text") or "").strip() for w in ws
        ).strip()

    first, second = words[:at], words[at:]
    recording = transcript.recording
    with transaction.atomic():
        Transcript.objects.select_for_update().get(pk=transcript.pk)
        segment.refresh_from_db()
        old = {
            "end": segment.end,
            "text": segment.text,
            "words": segment.words,
            "speaker": segment.speaker,
        }
        try:
            new_start = float(second[0].get("start", segment.start))
            first_end = float(first[-1].get("end", new_start))
        except (TypeError, ValueError):
            return 0
        made = Segment.objects.create(
            transcript=transcript,
            side=segment.side,
            start=new_start,
            end=segment.end,
            text=text_of(second) or segment.text,
            speaker=to if part == "second" else segment.speaker,
            speaker_label=(
                str(second[0].get("speaker") or segment.speaker_label)
                if part == "second"
                else segment.speaker_label
            ),
            words=second,
            corrected=True,
            # Both halves of a marked line stay marked (v1.279.0).
            doubt=segment.doubt,
        )
        segment.end = first_end
        segment.text = text_of(first) or segment.text
        segment.words = first
        if part == "first":
            segment.speaker = to
        segment.corrected = True
        segment.voice_fit = None
        segment.save(
            update_fields=["end", "text", "words", "speaker", "corrected", "voice_fit"]
        )
        # Both halves are new words as spoken (ADR 0026): the first's English
        # goes and a run writes both.
        translation.on_correction(segment, by=by)
        one_reading.changed(transcript)
        changes = list(transcript.speaker_changes or [])
        changes.append(
            {
                "split_line": True,
                "segment": segment.pk,
                "made": made.pk,
                "from": old["speaker"],
                "to": to,
                "part": part,
                "original_end": old["end"],
                "original_text": old["text"],
                "original_words": old["words"],
                "original_speaker": old["speaker"],
                "at": timezone.now().isoformat(),
            }
        )
        transcript.speaker_changes = changes[-20:]
        transcript.save(update_fields=["speaker_changes"])
    people.on_named(recording, to, by=by, how="named in the viewer", request=request)
    audit.write(
        audit.Category.EDITS,
        "Line split at a word",
        actor=by,
        request=request,
        affected_user=(
            recording.user if by is not None and recording.user_id != by.pk else None
        ),
        object_type="recording",
        object_id=recording.pk,
        object_label=recording.original_filename,
        part=part,
        words_moved=len(second if part == "second" else first),
    )
    from core import voice_relearn

    voice_relearn.ask(transcript, [old["speaker"], to], by=by)
    return 1


def being_replaced(recording) -> bool:
    """Whether a Process again is running against this Recording.

    While it is, the old Transcript is readable and nothing else: a correction
    to text that is about to be replaced would be lost without anybody being
    told.
    """
    from core.jobs import JobState
    from core.recordings import MediaState

    # From the press, not from the Job (v1.288.0): the audio is made again
    # first, and in a Batch of several that step can last.
    if (
        recording.media_state == MediaState.PREPARING
        and recording.batch.is_reprocessing
    ):
        return True
    return recording.jobs.filter(
        state__in=JobState.LIVE, batch__is_reprocessing=True
    ).exists()


@login_required
@require_POST
def correct(request: HttpRequest, recording_id, segment_id) -> JsonResponse:
    """Change one Segment's text.

    The audit row says which Segment and when, and never what it said before
    or after: the text of a correction is on the never-logged list, like the
    Transcript it belongs to.
    """
    recording = Recording.objects.filter(pk=recording_id).first()
    if recording is None or not cases.standing(recording, request.user):
        return JsonResponse({"error": "no such recording"}, status=404)

    cases.used(recording, by=request.user)

    if being_replaced(recording):
        return JsonResponse(
            {
                "error": "This transcript is being replaced, so it cannot be "
                "corrected until the new one lands."
            },
            status=409,
        )

    segment = Segment.objects.filter(
        pk=segment_id, transcript__recording=recording
    ).first()
    if segment is None:
        return JsonResponse({"error": "no such segment"}, status=404)

    try:
        wanted = json.loads(request.body or b"{}")
    except json.JSONDecodeError:
        return JsonResponse({"error": "that could not be read"}, status=400)

    segment.text = (wanted.get("text") or "").strip()
    segment.corrected = True
    segment.save(update_fields=["text", "corrected"])
    # A Correction is made on the words as spoken (ADR 0026): the line's
    # English is stale, and a run writes it again.
    translation.on_correction(segment, by=request.user)
    one_reading.changed(segment.transcript)

    audit.write(
        audit.Category.EDITS,
        "Segment corrected",
        actor=request.user,
        request=request,
        affected_user=(
            recording.user if recording.user_id != request.user.pk else None
        ),
        object_type="segment",
        object_id=segment.pk,
        object_label=f"{segment.start:.1f}-{segment.end:.1f}",
    )
    return JsonResponse({"corrected": True})


@login_required
@require_POST
def note(request: HttpRequest, recording_id, segment_id) -> JsonResponse:
    """A note on one line (Phase 8 chapter 2): written, changed or cleared by
    whoever may correct the transcript. The audit row never holds the words."""
    recording = Recording.objects.filter(pk=recording_id).first()
    if recording is None or not cases.standing(recording, request.user):
        return JsonResponse({"error": "no such recording"}, status=404)

    cases.used(recording, by=request.user)

    if being_replaced(recording):
        return JsonResponse(
            {
                "error": "This transcript is being replaced, so a note cannot be "
                "written until the new one lands."
            },
            status=409,
        )

    segment = Segment.objects.filter(
        pk=segment_id, transcript__recording=recording, same_as_other_side=False
    ).first()
    if segment is None:
        return JsonResponse({"error": "no such segment"}, status=404)

    try:
        wanted = json.loads(request.body or b"{}")
    except json.JSONDecodeError:
        return JsonResponse({"error": "that could not be read"}, status=400)

    was = wanted.get("was")
    if was is not None and str(was) != segment.note:
        # The note changed while the box was open (v1.123.0): nobody's words
        # are replaced unseen.
        writer = segment.note_by.shown_name if segment.note_by else "somebody"
        return JsonResponse(
            {
                "error": (
                    f"This note was changed by {writer} since you opened it. "
                    "Read it again before replacing it."
                ),
                **notes.line_json(segment),
            },
            status=409,
        )
    saved = notes.set_note(
        segment, wanted.get("note", ""), by=request.user, request=request
    )
    return JsonResponse({"saved": True, **saved})


@login_required
@require_POST
def speakers(request: HttpRequest, recording_id) -> JsonResponse:
    """Rename a Speaker, or merge one into another.

    Renaming applies to every Segment of that Speaker; merging relabels every
    Segment of the merged one. Neither row holds a name, because a Speaker's
    name is on the never-logged list.
    """
    recording = Recording.objects.filter(pk=recording_id).first()
    if recording is None or not cases.standing(recording, request.user):
        return JsonResponse({"error": "no such recording"}, status=404)

    cases.used(recording, by=request.user)

    transcript = getattr(recording, "transcript", None)
    if transcript is None:
        return JsonResponse({"error": "there is no transcript yet"}, status=404)
    if being_replaced(recording):
        return JsonResponse(
            {
                "error": "This transcript is being replaced, so its speakers "
                "cannot be changed until the new one lands."
            },
            status=409,
        )

    try:
        wanted = json.loads(request.body or b"{}")
    except json.JSONDecodeError:
        return JsonResponse({"error": "that could not be read"}, status=400)

    was = (wanted.get("from") or "").strip()
    now = (wanted.get("to") or "").strip()
    if not was or not now:
        return JsonResponse({"error": "both names are needed"}, status=400)
    from core import call_system

    if call_system.is_system(was) or call_system.is_system(now):
        return JsonResponse(
            {
                "error": "The call system is the phone system's recorded voice, "
                "not a person: it cannot be renamed, named or merged."
            },
            status=409,
        )
    # The Speakers page names a new Person with a Role at once (v1.50.0). A
    # Role not on the Admin's list is ignored; a Person that exists keeps its own.
    from core import people

    role = (wanted.get("role") or "").strip()
    if role not in people.roles():
        role = ""
    # The question before two speakers join (v1.283.0): the recording page
    # says "ask" until a person has answered it, and "yes" once they have.
    join = str(wanted.get("join") or "")

    # One transaction under the transcript's row lock (v1.131.0): the
    # Speaker check's store takes the same lock, and two renames at once no
    # longer lose an undo entry.
    with transaction.atomic():
        return _speakers_under_the_lock(
            request, recording, transcript, was, now, role, join
        )


def _speakers_under_the_lock(request, recording, transcript, was, now, role, join=""):
    from core.jobs import Transcript

    Transcript.objects.select_for_update().get(pk=transcript.pk)
    transcript.refresh_from_db()
    merging = transcript.segments.filter(speaker=now).exists()
    if merging and was != now and join == "ask":
        # Nothing joins unasked (v1.283.0): the page puts the question.
        return JsonResponse(
            {
                "joins": True,
                "lines": transcript.segments.filter(speaker=was).count(),
                "theirs": transcript.segments.filter(speaker=now).count(),
            },
            status=409,
        )
    return JsonResponse(_rename(request, recording, transcript, was, now, role))


def _rename(
    request,
    recording,
    transcript,
    was,
    now,
    role,
    *,
    event="",
    details=None,
    entry=None,
) -> dict:
    """Every line of `was` takes the name `now`: a rename, or a join where
    `now` is already a Speaker here. Under the transcript's row lock, which
    the caller holds. `event`, `details` and `entry` (v1.284.0) let Naming
    line by line write its own audit row and add to the Undo entry."""
    from core import people

    merging = transcript.segments.filter(speaker=now).exists()
    moved = list(transcript.segments.filter(speaker=was).values_list("pk", flat=True))
    changed = transcript.segments.filter(pk__in=moved).update(speaker=now)
    # The Speaker check's corrections follow the change (v1.129.0): a merge
    # settles the ones it fulfils, the rest keep their proposal under the
    # new label. Undo puts them back with the lines.
    from core import speaker_check

    followed = speaker_check.follow(transcript, was, now, by=request.user)
    # Remembered on the Transcript, so a merge made by mistake can be undone
    # later, exactly: these Segments go back to that name and no others do.
    changes = list(transcript.speaker_changes or [])
    changes.append(
        {
            "from": was,
            "to": now,
            "segments": moved,
            "merged": merging,
            "corrections": followed,
            "at": timezone.now().isoformat(),
            **(entry or {}),
        }
    )
    transcript.speaker_changes = changes[-20:]
    transcript.save(update_fields=["speaker_changes"])
    # Inside a Case, a name means a person: the new name joins or makes one.
    people.on_named(
        recording,
        now,
        by=request.user,
        how="named in the viewer",
        request=request,
        role=role,
    )
    # The Case remembers the voice (v1.144.0): the label's print on this
    # recording teaches the Person's, when the Admin's switch is on.
    from core import voice_prints, voice_relearn

    # Listen again (v1.283.0): where the voice listens, two Speakers joined
    # are heard together, so the share is the print of every line the
    # Person holds now and not of the label that joined them alone.
    listens = voice_relearn.wanted(recording)
    learnt = False
    if not (merging and listens):
        learnt = voice_prints.learn_on_name(recording, was, now, by=request.user)
    # The re-read after a name (v1.144.1): the proposals catch up with it,
    # the print just taught among what the voices are matched against.
    speaker_check.reread_after_name(
        transcript, was, now, by=request.user, followed=followed
    )
    # A join, or a name for a Speaker no print is kept for: the voice
    # listens for the Person then.
    if listens and was != now and (merging or not learnt):
        voice_relearn.ask(transcript, [now], by=request.user)

    audit.write(
        audit.Category.EDITS,
        event or ("Speakers merged" if merging else "Speaker renamed"),
        actor=request.user,
        request=request,
        affected_user=(
            recording.user if recording.user_id != request.user.pk else None
        ),
        object_type="recording",
        object_id=recording.pk,
        object_label=recording.original_filename,
        segments_changed=changed,
        corrections_settled=len(followed.get("accepted", []))
        + len(followed.get("moot", [])),
        **(details or {}),
    )
    return {
        "changed": changed,
        "merged": merging,
        "settled": len(followed.get("accepted", [])),
        "undo": last_change_line(transcript),
    }


@login_required
@require_POST
def speakers_swap(request: HttpRequest, recording_id) -> JsonResponse:
    """Swap two Speakers between two times (v1.56.0): every line of one in
    the stretch becomes the other's, and the other way round. The shape a
    diarizer's error takes when it confuses two voices for a passage, and
    the shape a run of Speaker corrections between the same two takes.
    Remembered for Undo; the row holds no name."""
    recording = Recording.objects.filter(pk=recording_id).first()
    if recording is None or not cases.standing(recording, request.user):
        return JsonResponse({"error": "no such recording"}, status=404)
    transcript = getattr(recording, "transcript", None)
    if transcript is None:
        return JsonResponse({"error": "there is no transcript yet"}, status=404)
    if being_replaced(recording):
        return JsonResponse({"error": "This transcript is being replaced."}, status=409)
    try:
        wanted = json.loads(request.body or b"{}")
        start = float(wanted.get("start", 0))
        end = float(wanted.get("end", 0))
    except (json.JSONDecodeError, TypeError, ValueError):
        return JsonResponse({"error": "that could not be read"}, status=400)
    a = (wanted.get("a") or "").strip()
    b = (wanted.get("b") or "").strip()
    if not a or not b or a == b:
        return JsonResponse({"error": "two different speakers are needed"}, status=400)
    if not (0 <= start < end):
        return JsonResponse({"error": "the times must run forward"}, status=400)
    names = set(
        transcript.segments.exclude(speaker="").values_list("speaker", flat=True)
    )
    if a not in names or b not in names:
        return JsonResponse({"error": "no such speaker"}, status=404)
    cases.used(recording, by=request.user)
    inside = transcript.segments.filter(start__gte=start, start__lt=end)
    were_a = list(inside.filter(speaker=a).values_list("pk", flat=True))
    were_b = list(inside.filter(speaker=b).values_list("pk", flat=True))
    if not were_a and not were_b:
        return JsonResponse(
            {"error": "neither speaker has a line in that stretch"}, status=409
        )
    transcript.segments.filter(pk__in=were_a).update(speaker=b)
    transcript.segments.filter(pk__in=were_b).update(speaker=a)
    changes = list(transcript.speaker_changes or [])
    changes.append(
        {
            "swap": True,
            "a": a,
            "b": b,
            "segments_a": were_a,
            "segments_b": were_b,
            "start": start,
            "end": end,
            "at": timezone.now().isoformat(),
            # The lines changed hands by no answer for each (v1.284.0).
            **_mark_checked(transcript, cleared=were_a + were_b),
        }
    )
    transcript.speaker_changes = changes[-20:]
    transcript.save(update_fields=["speaker_changes"])
    # The Speaker check's corrections in the stretch are settled by the swap:
    # the ones it fulfilled are accepted, the others put away.
    from core.assistant import SpeakerCorrection

    for one in transcript.corrections.filter(
        state=SpeakerCorrection.PENDING, segment_id__in=were_a + were_b
    ):
        landed = b if one.segment_id in were_a else a
        one.state = (
            SpeakerCorrection.ACCEPTED
            if one.speaker_to == landed
            else SpeakerCorrection.DISMISSED
        )
        one.decided_by = request.user
        one.decided_at = timezone.now()
        one.save(update_fields=["state", "decided_by", "decided_at"])
    audit.write(
        audit.Category.EDITS,
        "Speakers swapped",
        actor=request.user,
        request=request,
        affected_user=(
            recording.user if recording.user_id != request.user.pk else None
        ),
        object_type="recording",
        object_id=recording.pk,
        object_label=recording.original_filename,
        segments_changed=len(were_a) + len(were_b),
        seconds=round(end - start),
    )
    from core import speaker_check, voice_relearn

    speaker_check.rescore(transcript)
    voice_relearn.ask(transcript, [a, b], by=request.user)
    return JsonResponse(
        {"changed": len(were_a) + len(were_b), "undo": last_change_line(transcript)}
    )


def _clock(seconds: float) -> str:
    whole = max(0, int(seconds))
    hours, rest = divmod(whole, 3600)
    minutes, secs = divmod(rest, 60)
    return f"{hours}:{minutes:02d}:{secs:02d}" if hours else f"{minutes}:{secs:02d}"


def next_label(transcript) -> str:
    """The next free "Speaker N" on this Transcript, for a split (ADR 0021)."""
    import re

    taken = 0
    for name in transcript.segments.values_list("speaker", flat=True).distinct():
        found = re.fullmatch(r"(?:Side \d+ )?Speaker (\d+)", name or "")
        if found:
            taken = max(taken, int(found.group(1)))
    return f"Speaker {taken + 1}"


def split_speaker(
    transcript, name: str, at: float, *, by, request=None, into: str = ""
) -> str:
    """A Hand-over accepted (ADR 0021): every line of `name` from `at` on
    becomes another Speaker's, as one change Undo puts back: a new Speaker,
    or the speaker or person picked (`into`, v1.142.0), who inside a Case
    is joined as a Person as any naming is. Returns that Speaker's name, or
    "" when nothing lay after the time."""
    from core.jobs import Transcript

    into = " ".join((into or "").split())
    if into.casefold() == name.casefold():
        return ""
    with transaction.atomic():
        Transcript.objects.select_for_update().get(pk=transcript.pk)
        transcript.refresh_from_db()
        moved = list(
            transcript.segments.filter(speaker=name, start__gte=at).values_list(
                "pk", flat=True
            )
        )
        if not moved:
            return ""
        made = into or next_label(transcript)
        # A number used afresh carries nothing said about a label that had
        # it before (v1.286.0).
        forgot = {} if into else _say(transcript, forget=made)
        transcript.segments.filter(pk__in=moved).update(speaker=made)
        changes = list(transcript.speaker_changes or [])
        changes.append(
            {
                "from": name,
                "to": made,
                "segments": moved,
                "merged": False,
                "split": True,
                "at_seconds": at,
                "at": timezone.now().isoformat(),
                # The lines changed hands by no answer for each (v1.284.0).
                **_mark_checked(transcript, cleared=moved),
                **forgot,
            }
        )
        transcript.speaker_changes = changes[-20:]
        transcript.save(update_fields=["speaker_changes"])
    recording = transcript.recording
    if into:
        from core import people

        people.on_named(
            recording, made, by=by, how="named in the viewer", request=request
        )
    audit.write(
        audit.Category.EDITS,
        "Speakers split",
        actor=by,
        request=request,
        affected_user=(
            recording.user if by is not None and recording.user_id != by.pk else None
        ),
        object_type="recording",
        object_id=recording.pk,
        object_label=recording.original_filename,
        lines=len(moved),
        at_seconds=round(at, 1),
    )
    from core import voice_relearn

    voice_relearn.ask(transcript, [name, made], by=by)
    return made


def last_change_line(transcript) -> str:
    """What Undo would undo, in words, or nothing."""
    changes = transcript.speaker_changes or []
    if not changes:
        return ""
    last = changes[-1]
    if last.get("split_line"):
        return (
            f"splitting one line of {last['from']} at a word, "
            f"the {last.get('part', 'second')} part to {last['to']}"
        )
    if last.get("split"):
        return (
            f"splitting {last['from']} at {_clock(last.get('at_seconds', 0))} "
            f"into {last['to']}"
        )
    if last.get("swap"):
        return (
            f"swapping {last['a']} and {last['b']} between "
            f"{_clock(last.get('start', 0))} and {_clock(last.get('end', 0))}"
        )
    if last.get("cant"):
        # "I can't tell who this is" (v1.286.0).
        return f"saying you can't tell who {last['from']} is"
    if (last.get("by_line") or {}).get("check"):
        # A Speaker named before, checked line by line (v1.286.0).
        apart = len(last.get("segments") or [])
        return f"checking the lines of {last['by_line'].get('from', '')}" + (
            f", {_count(apart, 'line', 'lines')} set apart as {last['to']}"
            if apart
            else ""
        )
    if last.get("by_line"):
        # Naming line by line (v1.284.0).
        return (
            f"giving {_count(len(last.get('segments') or []), 'line', 'lines')} "
            f"of {last['by_line'].get('from', '')} to {last['to']}, line by line"
        )
    if last.get("lines"):
        return (
            f"giving {_count(len(last.get('segments') or []), 'line', 'lines')} "
            f"to {last['to']}"
        )
    if last.get("line"):
        return f"giving one line of {last['from']} to {last['to']}"
    if last.get("merged"):
        return f"the merge of {last['from']} into {last['to']}"
    return f"renaming {last['from']} to {last['to']}"


def _count(n: int, one: str, many: str) -> str:
    return f"{n} {one if n == 1 else many}"


def last_change_told(transcript) -> dict:
    """What the last naming did, for the line above the transcript
    (v1.260.0; the drawing phase-5-naming-in-the-app.html): the Speaker's
    lines that took the name, in how many of the Case's recordings that
    Person now speaks, how many Speakers here still have no name, and the
    way to the Case's Speakers tab. For one line given away: the line's
    time, whose it is now, and what the Speaker it left keeps. Nothing for
    a split or a swap, which keep their own words (last_change_line)."""
    from core import call_system, people
    from core.assistant import _is_a_label

    changes = transcript.speaker_changes or []
    if not changes:
        return {}
    last = changes[-1]
    if last.get("split_line") or last.get("split") or last.get("swap"):
        return {}
    was, now = last.get("from", ""), last.get("to", "")
    moved = last.get("segments") or []
    recording = transcript.recording
    tab_url = (
        reverse("case", args=[recording.case_id]) + "?tab=speakers"
        if recording.case_id
        else ""
    )
    if last.get("cant"):
        # "I can't tell who this is" (v1.286.0): nothing moved.
        return {
            "words": f"{was} keeps its label: you said you can't tell who it is.",
            "tab_url": tab_url,
        }
    if last.get("checked_only"):
        # A named Speaker's lines checked, every answer a yes (v1.286.0).
        said_yes = int((last.get("by_line") or {}).get("yes") or 0)
        return {
            "words": f"{_count(said_yes, 'line', 'lines')} of {was} "
            f"{'is' if said_yes == 1 else 'are'} checked by a person now.",
            "tab_url": tab_url,
        }
    if last.get("lines") and now:
        # Correct multiple lines (v1.283.0): the lines by their times, whose
        # they are now, and what each Speaker they left keeps.
        starts = list(
            transcript.segments.filter(pk__in=moved)
            .order_by("start")
            .values_list("start", flat=True)
        )
        if not starts:
            return {}
        words = (
            f"{len(starts)} lines from {_clock(starts[0])} to {_clock(starts[-1])} "
            f"are now {now}'s."
            if len(starts) > 1
            else f"The line at {_clock(starts[0])} is now {now}'s."
        )
        for move in last.get("moves") or []:
            left = move.get("from", "")
            kept = transcript.segments.filter(
                speaker=left, same_as_other_side=False
            ).count()
            words += (
                f" {left} keeps {_count(kept, 'line', 'lines')} here."
                if kept
                else f" {left} has no line left here."
            )
        if last.get("fresh") and _is_a_label(now):
            words += (
                f" {now} is a new speaker with no name yet: press the name "
                "on a line to say who it is."
            )
        if last.get("by_line") and recording.case_id:
            # Naming line by line (v1.284.0): in how many of the case's
            # recordings the person is now heard, as after any naming.
            person = people.find(recording.case, now)
            if person is not None:
                heard = (
                    person.segments()
                    .values("transcript__recording_id")
                    .distinct()
                    .count()
                )
                words += (
                    f" {now} is heard on {_count(heard, 'recording', 'recordings')} "
                    "in this case."
                )
        return {"words": words, "tab_url": tab_url, **_unheard_told(last, now)}
    if not was or not now:
        return {}
    if last.get("line"):
        segment = transcript.segments.filter(pk__in=moved).first()
        at = f" at {_clock(segment.start)}" if segment is not None else ""
        kept = transcript.segments.filter(speaker=was, same_as_other_side=False).count()
        words = f"The line{at} is now {now}'s. " + (
            f"{was} keeps {_count(kept, 'line', 'lines')} here."
            if kept
            else f"{was} has no line left here."
        )
        return {"words": words, "tab_url": tab_url}
    lines = _count(len(moved), "line", "lines")
    if last.get("merged"):
        words = (
            f"{was} and {now} are one speaker on this recording now, {now}: "
            f"{lines} joined."
        )
    else:
        words = f"{was} is now {now} on this recording: {lines}."
    if recording.case_id:
        person = people.find(recording.case, now)
        if person is not None:
            heard = (
                person.segments().values("transcript__recording_id").distinct().count()
            )
            words += (
                f" {now} is heard on {_count(heard, 'recording', 'recordings')} "
                "in this case."
            )
    names = (
        transcript.segments.filter(same_as_other_side=False)
        .exclude(speaker="")
        .order_by("speaker")
        .values_list("speaker", flat=True)
        .distinct()
    )
    left = sum(
        1 for one in names if _is_a_label(one) and not call_system.is_system(one)
    )
    words += (
        f" {_count(left, 'speaker', 'speakers')} left to name here."
        if left
        else " Every speaker here has a name."
    )
    return {"words": words, "tab_url": tab_url, **_unheard_told(last, now)}


def _unheard_told(last: dict, now: str) -> dict:
    """The notice after lines were taken unheard (v1.284.0; Phase 5 chapter
    3, "The notices"): how many, and whose they now are, for the page to say
    beside the way to put a wrong one right."""
    unheard = int((last.get("by_line") or {}).get("unheard") or 0)
    return {"unheard": unheard, "unheard_name": now} if unheard else {}


# Checked lines (v1.284.0; Phase 5 chapter 3, "Naming line by line") -----------------


def _mark_checked(transcript, checked=(), cleared=()) -> dict:
    """The mark set on the lines a person answered for, and taken from the
    lines that changed hands with no answer for each. Returns only what this
    call changed, for the change's Undo entry to put back."""
    yes = {int(pk) for pk in checked}
    no = {int(pk) for pk in cleared} - yes
    out: dict = {}
    if yes:
        newly = list(
            transcript.segments.filter(pk__in=yes, checked=False).values_list(
                "pk", flat=True
            )
        )
        if newly:
            transcript.segments.filter(pk__in=newly).update(checked=True)
            out["checked_set"] = newly
    if no:
        gone = list(
            transcript.segments.filter(pk__in=no, checked=True).values_list(
                "pk", flat=True
            )
        )
        if gone:
            transcript.segments.filter(pk__in=gone).update(checked=False)
            out["checked_cleared"] = gone
    return out


def _unmark_checked(transcript, entry: dict) -> None:
    """Undo puts the marks back as they were before the change."""
    if entry.get("checked_set"):
        transcript.segments.filter(pk__in=entry["checked_set"]).update(checked=False)
    if entry.get("checked_cleared"):
        transcript.segments.filter(pk__in=entry["checked_cleared"]).update(checked=True)


# What people have said about a label (v1.286.0; Phase 5 chapter 3, "Manage
# speakers, line by line") ----------------------------------------------------------


def said_about(transcript) -> dict:
    """What people have said about the labels that still hold a line here:
    {"cant": [label], "not": {label: [name]}}. A label whose lines have all
    gone elsewhere is left out, so nothing said about it attaches to another
    Speaker."""
    said = transcript.speakers_said or {}
    if not said.get("cant") and not said.get("not"):
        return {"cant": [], "not": {}}
    here = set(
        transcript.segments.filter(same_as_other_side=False)
        .values_list("speaker", flat=True)
        .distinct()
    )
    return {
        "cant": [label for label in said.get("cant") or [] if label in here],
        "not": {
            label: list(names)
            for label, names in (said.get("not") or {}).items()
            if label in here and names
        },
    }


def _say(transcript, *, cant="", placed="", is_not=None, forget="") -> dict:
    """One change to what is said about a label, under the Transcript's row
    lock, which the caller holds. `cant` is a label nobody could place;
    `placed` takes that answer back, as a name given does; `is_not` is
    (label, name) from lines answered no; `forget` drops everything said
    about a label whose number is about to be used afresh. Returns
    {"said_was": ...} when something changed, for the change's Undo entry to
    put back, and nothing otherwise."""
    was = transcript.speakers_said or {}
    before = {
        "cant": list(was.get("cant") or []),
        "not": {label: list(names) for label, names in (was.get("not") or {}).items()},
    }
    cants = list(before["cant"])
    nots = {label: list(names) for label, names in before["not"].items()}
    for label in (forget, placed):
        if label and label in cants:
            cants.remove(label)
    if forget:
        nots.pop(forget, None)
    if cant and cant not in cants:
        cants.append(cant)
    if is_not:
        label, name = is_not
        names = nots.setdefault(label, [])
        if name not in names:
            names.append(name)
    now = {"cant": cants, "not": nots}
    if now == before:
        return {}
    transcript.speakers_said = now
    transcript.save(update_fields=["speakers_said"])
    return {"said_was": was}


@login_required
@require_POST
def line_speaker(request: HttpRequest, recording_id, segment_id) -> JsonResponse:
    """Give one line to a Speaker: the Speakers window's number keys.

    One Segment changes hands; the change is remembered beside the renames
    and merges, so Undo puts that one line back. The row holds no name.
    """
    recording = Recording.objects.filter(pk=recording_id).first()
    if recording is None or not cases.standing(recording, request.user):
        return JsonResponse({"error": "no such recording"}, status=404)
    cases.used(recording, by=request.user)
    transcript = getattr(recording, "transcript", None)
    if transcript is None:
        return JsonResponse({"error": "there is no transcript yet"}, status=404)
    if being_replaced(recording):
        return JsonResponse(
            {
                "error": "This transcript is being replaced, so its speakers "
                "cannot be changed until the new one lands."
            },
            status=409,
        )
    try:
        wanted = json.loads(request.body or b"{}")
    except json.JSONDecodeError:
        return JsonResponse({"error": "that could not be read"}, status=400)
    now = (wanted.get("speaker") or "").strip()
    if not now:
        return JsonResponse({"error": "a name is needed"}, status=400)
    segment = transcript.segments.filter(pk=segment_id).first()
    if segment is None:
        return JsonResponse({"error": "no such line"}, status=404)
    if segment.speaker == now:
        return JsonResponse({"changed": 0, "undo": last_change_line(transcript)})
    # Someone new from the picker brings a Role (v1.142.0); one not on the
    # Admin's list is ignored, as the Speakers page's name box does.
    from core import people

    role = (wanted.get("role") or "").strip()
    if role not in people.roles():
        role = ""
    move_line(transcript, segment, now, by=request.user, request=request, role=role)
    return JsonResponse({"changed": 1, "undo": last_change_line(transcript)})


def move_line(
    transcript,
    segment,
    now: str,
    *,
    by,
    request=None,
    event: str = "Speaker changed on a line",
    role: str = "",
    checked: bool = True,
    **details,
) -> int:
    """One line given to a Speaker: the change, remembered for Undo, the
    Person joined inside a Case, and the audit row. The number keys and an
    accepted Speaker correction (Phase 5 chapter 3) both come through here,
    so a correction is a change like any other. `checked` (v1.284.0): the
    person answered for this line itself, so it is a Checked line; False for
    one of many accepted by a single press, which loses the mark instead."""
    recording = transcript.recording
    was = segment.speaker
    if was == now:
        return 0
    segment.speaker = now
    # The fit was to the old speaker's print (v1.142.0); the re-score below
    # fills it again while the run's vectors last.
    segment.voice_fit = None
    segment.save(update_fields=["speaker", "voice_fit"])
    changes = list(transcript.speaker_changes or [])
    changes.append(
        {
            "from": was,
            "to": now,
            "segments": [segment.pk],
            "merged": False,
            "line": True,
            "at": timezone.now().isoformat(),
            **_mark_checked(
                transcript,
                checked=[segment.pk] if checked else [],
                cleared=[] if checked else [segment.pk],
            ),
        }
    )
    transcript.speaker_changes = changes[-20:]
    transcript.save(update_fields=["speaker_changes"])
    from core import people

    # Someone new from the picker (v1.142.0) brings a Role; a Person that
    # exists keeps their own.
    people.on_named(
        recording, now, by=by, how="named in the viewer", request=request, role=role
    )
    audit.write(
        audit.Category.EDITS,
        event,
        actor=by,
        request=request,
        affected_user=(
            recording.user if by is not None and recording.user_id != by.pk else None
        ),
        object_type="recording",
        object_id=recording.pk,
        object_label=recording.original_filename,
        segments_changed=1,
        **details,
    )
    # A hand move closes the proposals it made moot and re-scores the rest
    # (v1.140.0); an accepted correction re-scores after its own bookkeeping.
    if details.get("how") != "check":
        from core import speaker_check

        speaker_check.rescore(transcript)
    # Listen again (v1.283.0): both Speakers are heard from the lines they
    # hold now, so a correction teaches the voice.
    from core import voice_relearn

    voice_relearn.ask(transcript, [was, now], by=by)
    return 1


def move_lines(
    transcript,
    segment_ids,
    now: str,
    *,
    by,
    request=None,
    fresh=False,
    role: str = "",
    checked=None,
    event: str = "Speaker changed on several lines",
    details=None,
    entry=None,
) -> dict:
    """Correct multiple lines (Phase 5 chapter 3, v1.283.0): the lines named
    go to one Speaker, whoever each is under now. `fresh` makes that Speaker
    the next free label, to be named afterwards. Lines already the Speaker's
    stay as they are. One change, remembered for Undo with the name each
    line had; one audit row, counts only. Returns {"changed", "to"}, or
    {"missing": True} when a line named is no longer on the Transcript.

    Since v1.284.0 the lines a person ticked are Checked lines. Naming line
    by line comes through here too: `checked` names the lines the person
    answered yes to (the rest were taken unheard and lose the mark), and
    `event`, `details` and `entry` give it its own audit row and add to the
    Undo entry."""
    from core import people, speaker_check, voice_relearn
    from core.jobs import Transcript

    recording = transcript.recording
    wanted = sorted({int(one) for one in segment_ids})
    with transaction.atomic():
        Transcript.objects.select_for_update().get(pk=transcript.pk)
        transcript.refresh_from_db()
        rows = list(
            transcript.segments.filter(
                pk__in=wanted, same_as_other_side=False
            ).order_by("start", "id")
        )
        if len(rows) != len(wanted):
            return {"missing": True}
        forgot = {}
        if fresh:
            now = next_label(transcript)
            # A number used afresh carries nothing said about a label that
            # had it before (v1.286.0).
            forgot = _say(transcript, forget=now)
        moves: dict[str, list[int]] = {}
        for row in rows:
            if row.speaker != now:
                moves.setdefault(row.speaker, []).append(row.pk)
        moved = [pk for pks in moves.values() for pk in pks]
        if not moved:
            return {"changed": 0, "to": now}
        # The fit was to the old speaker's print (v1.142.0).
        transcript.segments.filter(pk__in=moved).update(speaker=now, voice_fit=None)
        changes = list(transcript.speaker_changes or [])
        changes.append(
            {
                "lines": True,
                "to": now,
                "fresh": bool(fresh),
                "segments": moved,
                "moves": [
                    {"from": name, "segments": pks} for name, pks in moves.items()
                ],
                "merged": False,
                "at": timezone.now().isoformat(),
                **_mark_checked(
                    transcript,
                    checked=wanted if checked is None else checked,
                    cleared=moved,
                ),
                **forgot,
                **(entry or {}),
            }
        )
        transcript.speaker_changes = changes[-20:]
        transcript.save(update_fields=["speaker_changes"])
        people.on_named(
            recording, now, by=by, how="named in the viewer", request=request, role=role
        )
    audit.write(
        audit.Category.EDITS,
        event,
        actor=by,
        request=request,
        affected_user=(
            recording.user if by is not None and recording.user_id != by.pk else None
        ),
        object_type="recording",
        object_id=recording.pk,
        object_label=recording.original_filename,
        segments_changed=len(moved),
        **(
            details
            if details is not None
            else {"speakers_left": len(moves), "new_speaker": bool(fresh)}
        ),
    )
    # A hand move closes the proposals it made moot and re-scores the rest.
    speaker_check.rescore(transcript)
    voice_relearn.ask(transcript, [*moves, now], by=by)
    return {"changed": len(moved), "to": now}


@login_required
@require_POST
def lines_speaker(request: HttpRequest, recording_id) -> JsonResponse:
    """Correct multiple lines (v1.283.0): several lines, or one, given to one
    Speaker: a name, or a new Speaker with no name yet. The row holds no name."""
    recording = Recording.objects.filter(pk=recording_id).first()
    if recording is None or not cases.standing(recording, request.user):
        return JsonResponse({"error": "no such recording"}, status=404)
    cases.used(recording, by=request.user)
    transcript = getattr(recording, "transcript", None)
    if transcript is None:
        return JsonResponse({"error": "there is no transcript yet"}, status=404)
    if being_replaced(recording):
        return JsonResponse(
            {
                "error": "This transcript is being replaced, so its speakers "
                "cannot be changed until the new one lands."
            },
            status=409,
        )
    try:
        wanted = json.loads(request.body or b"{}")
        ids = [int(one) for one in (wanted.get("segments") or [])]
    except (json.JSONDecodeError, TypeError, ValueError, AttributeError):
        return JsonResponse({"error": "that could not be read"}, status=400)
    fresh = bool(wanted.get("fresh"))
    now = "" if fresh else " ".join(str(wanted.get("speaker") or "").split())[:60]
    if not ids or len(ids) > LINES_AT_ONCE:
        return JsonResponse({"error": "tick the lines first"}, status=400)
    if not fresh and not now:
        return JsonResponse({"error": "a name is needed"}, status=400)
    from core import call_system, people

    if call_system.is_system(now):
        return JsonResponse(
            {
                "error": "The call system is the phone system's recorded voice, "
                "not a person: lines are not given to it by hand."
            },
            status=409,
        )
    role = (wanted.get("role") or "").strip()
    if role not in people.roles():
        role = ""
    done = move_lines(
        transcript, ids, now, by=request.user, request=request, fresh=fresh, role=role
    )
    if done.get("missing"):
        return JsonResponse(
            {
                "error": "One of those lines is not on this transcript any "
                "more. Load the page again."
            },
            status=409,
        )
    return JsonResponse({**done, "undo": last_change_line(transcript)})


def name_by_line(
    request,
    recording,
    transcript,
    was,
    now,
    *,
    yes,
    no=(),
    unheard=(),
    skipped=(),
    role="",
) -> dict:
    """Naming line by line (Phase 5 chapter 3, v1.284.0): a person said who
    the Speaker `was` is, then answered yes or no to its lines. The lines
    answered yes take the name `now`, with the lines taken unheard by "The
    rest are all"; the lines answered no, and any not reached, keep the label
    they had. Where every line is given it is the rename, or the join when
    `now` is already a Speaker here; otherwise the lines move as Correct
    multiple lines moves them. The lines answered yes are Checked lines, and
    the Speaker check's proposal on a line answered either way is closed as
    answered by a person. A Skipped line (v1.285.0: heard, and no answer
    given) is checked as the others are and nothing is done for it, so the
    check's proposal on it stays open. One change, one Undo, one audit row
    with counts only. Returns {"changed", "to"}, or {"missing": True} when
    the lines are no longer all under that Speaker."""
    from core import speaker_check
    from core.jobs import Transcript

    yes = {int(one) for one in yes}
    no = {int(one) for one in no}
    unheard = {int(one) for one in unheard}
    skipped = {int(one) for one in skipped}
    with transaction.atomic():
        Transcript.objects.select_for_update().get(pk=transcript.pk)
        transcript.refresh_from_db()
        mine = set(
            transcript.segments.filter(
                speaker=was, same_as_other_side=False
            ).values_list("pk", flat=True)
        )
        named = yes | no | unheard | skipped
        each = len(yes) + len(no) + len(unheard) + len(skipped)
        if not mine or named - mine or len(named) != each:
            return {"missing": True}
        given = yes | unheard
        if not given:
            return {"changed": 0, "to": now}
        left = len(mine - given)
        joined = transcript.segments.filter(speaker=now).exists()
        # Before anything moves, so a proposal the answers settle is closed
        # as answered and not as one the move made moot.
        closed = speaker_check.answer(transcript, yes | no, was, by=request.user)
        details = {
            "lines_given": len(given),
            "lines_left": left,
            "lines_unheard": len(unheard),
            "lines_skipped": len(skipped),
            "joined": joined,
            "proposals_closed": len(closed.get("answered", []))
            + len(closed.get("answered_handovers", [])),
        }
        entry = {
            "by_line": {
                "from": was,
                "yes": len(yes),
                "no": len(no),
                "unheard": len(unheard),
                "skipped": len(skipped),
                "left": left,
            },
            **closed,
            # The label is placed now, and where lines were answered no it
            # remembers who it is not (v1.286.0).
            **_say(transcript, placed=was, is_not=(was, now) if no else None),
        }
        if not left:
            # Every line is theirs: the rename, or the join. A line that took
            # the name unheard keeps whatever mark it had.
            done = _rename(
                request,
                recording,
                transcript,
                was,
                now,
                role,
                event="Speaker named line by line",
                details=details,
                entry={**entry, **_mark_checked(transcript, checked=yes)},
            )
        else:
            done = move_lines(
                transcript,
                sorted(given),
                now,
                by=request.user,
                request=request,
                role=role,
                checked=yes,
                event="Speaker named line by line",
                details=details,
                entry=entry,
            )
            if done.get("missing"):
                return done
    return {"changed": done.get("changed", 0), "to": now, "left": left}


def check_by_line(
    request,
    recording,
    transcript,
    name,
    *,
    yes,
    no=(),
    unheard=(),
    skipped=(),
) -> dict:
    """A Speaker named before, checked line by line (Phase 5 chapter 3,
    "Manage speakers, line by line", v1.286.0). The lines answered yes are
    that person's and become Checked lines. The lines answered no leave the
    Speaker and become a new Speaker without a name, under the next free
    number, and that label remembers who it is not. A line taken unheard or
    skipped stays as it is and is not checked. The Speaker check's proposal
    on a line answered either way is closed as answered by a person. One
    change, one Undo, one audit row with counts only. Returns {"changed",
    "to", "apart", "checked"}, or {"missing": True} when the lines are no
    longer all under that Speaker."""
    from core import speaker_check
    from core.jobs import Transcript

    yes = {int(one) for one in yes}
    no = {int(one) for one in no}
    unheard = {int(one) for one in unheard}
    skipped = {int(one) for one in skipped}
    apart = ""
    with transaction.atomic():
        Transcript.objects.select_for_update().get(pk=transcript.pk)
        transcript.refresh_from_db()
        mine = set(
            transcript.segments.filter(
                speaker=name, same_as_other_side=False
            ).values_list("pk", flat=True)
        )
        named = yes | no | unheard | skipped
        each = len(yes) + len(no) + len(unheard) + len(skipped)
        if not mine or named - mine or len(named) != each:
            return {"missing": True}
        if not yes and not no:
            return {"changed": 0, "to": name, "apart": "", "checked": 0}
        closed = speaker_check.answer(transcript, yes | no, name, by=request.user)
        details = {
            "lines_given": len(yes),
            "lines_left": len(no),
            "lines_unheard": len(unheard),
            "lines_skipped": len(skipped),
            "joined": False,
            "named_before": True,
            "proposals_closed": len(closed.get("answered", []))
            + len(closed.get("answered_handovers", [])),
        }
        entry = {
            "by_line": {
                "from": name,
                "check": True,
                "yes": len(yes),
                "no": len(no),
                # Nothing took a name unheard here: the lines not answered
                # keep the name they had.
                "unheard": 0,
                "skipped": len(skipped),
                "left": len(no),
            },
            **closed,
        }
        if no:
            apart = next_label(transcript)
            entry.update(_say(transcript, forget=apart, is_not=(apart, name)))
            entry["fresh"] = True
            done = move_lines(
                transcript,
                sorted(no),
                apart,
                by=request.user,
                request=request,
                checked=yes,
                event="Speaker named line by line",
                details=details,
                entry=entry,
            )
            if done.get("missing"):
                return done
        else:
            entry.update(_mark_checked(transcript, checked=yes))
            changes = list(transcript.speaker_changes or [])
            changes.append(
                {
                    "from": name,
                    "to": name,
                    "segments": [],
                    "merged": False,
                    "checked_only": True,
                    "at": timezone.now().isoformat(),
                    **entry,
                }
            )
            transcript.speaker_changes = changes[-20:]
            transcript.save(update_fields=["speaker_changes"])
            audit.write(
                audit.Category.EDITS,
                "Speaker named line by line",
                actor=request.user,
                request=request,
                affected_user=(
                    recording.user if recording.user_id != request.user.pk else None
                ),
                object_type="recording",
                object_id=recording.pk,
                object_label=recording.original_filename,
                segments_changed=0,
                **details,
            )
    return {"changed": len(no), "to": name, "apart": apart, "checked": len(yes)}


@login_required
@require_POST
def speaker_cant_tell(request: HttpRequest, recording_id) -> JsonResponse:
    """The answer "I can't tell who this is" (Phase 5 chapter 3, "Manage speakers, line
    by line", v1.286.0): the Speaker keeps the app's label and leaves the
    list of things left to do. Nothing moves. Undo takes the answer back;
    the audit row holds the count of its lines and never the label."""
    from core import call_system
    from core.assistant import _is_a_label
    from core.jobs import Transcript

    recording = Recording.objects.filter(pk=recording_id).first()
    if recording is None or not cases.standing(recording, request.user):
        return JsonResponse({"error": "no such recording"}, status=404)
    cases.used(recording, by=request.user)
    transcript = getattr(recording, "transcript", None)
    if transcript is None:
        return JsonResponse({"error": "there is no transcript yet"}, status=404)
    if being_replaced(recording):
        return JsonResponse(
            {
                "error": "This transcript is being replaced, so its speakers "
                "cannot be changed until the new one lands."
            },
            status=409,
        )
    try:
        wanted = json.loads(request.body or b"{}")
        label = str(wanted.get("speaker") or "").strip()
    except (json.JSONDecodeError, TypeError, ValueError, AttributeError):
        return JsonResponse({"error": "that could not be read"}, status=400)
    if not label or not _is_a_label(label) or call_system.is_system(label):
        return JsonResponse(
            {"error": "Only a speaker with no name yet can be left without one."},
            status=400,
        )
    with transaction.atomic():
        Transcript.objects.select_for_update().get(pk=transcript.pk)
        transcript.refresh_from_db()
        lines = transcript.segments.filter(
            speaker=label, same_as_other_side=False
        ).count()
        if not lines:
            return JsonResponse(
                {"error": "That speaker has no line here now. Load the page again."},
                status=409,
            )
        said = _say(transcript, cant=label)
        if said:
            changes = list(transcript.speaker_changes or [])
            changes.append(
                {
                    "from": label,
                    "to": label,
                    "segments": [],
                    "merged": False,
                    "cant": True,
                    "at": timezone.now().isoformat(),
                    **said,
                }
            )
            transcript.speaker_changes = changes[-20:]
            transcript.save(update_fields=["speaker_changes"])
            audit.write(
                audit.Category.EDITS,
                "Speaker left without a name",
                actor=request.user,
                request=request,
                affected_user=(
                    recording.user if recording.user_id != request.user.pk else None
                ),
                object_type="recording",
                object_id=recording.pk,
                object_label=recording.original_filename,
                lines=lines,
            )
    return JsonResponse({"lines": lines, "undo": last_change_line(transcript)})


@login_required
@require_POST
def speaker_by_line(request: HttpRequest, recording_id) -> JsonResponse:
    """Naming line by line (v1.284.0): the one button at the end of the yes
    and no. The row holds counts and never a name. With the same name in
    `from` and `to` (v1.286.0) it is a Speaker named before whose lines are
    being checked: check_by_line."""
    recording = Recording.objects.filter(pk=recording_id).first()
    if recording is None or not cases.standing(recording, request.user):
        return JsonResponse({"error": "no such recording"}, status=404)
    cases.used(recording, by=request.user)
    transcript = getattr(recording, "transcript", None)
    if transcript is None:
        return JsonResponse({"error": "there is no transcript yet"}, status=404)
    if being_replaced(recording):
        return JsonResponse(
            {
                "error": "This transcript is being replaced, so its speakers "
                "cannot be changed until the new one lands."
            },
            status=409,
        )
    try:
        wanted = json.loads(request.body or b"{}")
        yes = [int(one) for one in (wanted.get("yes") or [])]
        no = [int(one) for one in (wanted.get("no") or [])]
        unheard = [int(one) for one in (wanted.get("unheard") or [])]
        skipped = [int(one) for one in (wanted.get("skipped") or [])]
    except (json.JSONDecodeError, TypeError, ValueError, AttributeError):
        return JsonResponse({"error": "that could not be read"}, status=400)
    was = str(wanted.get("from") or "").strip()
    now = " ".join(str(wanted.get("to") or "").split())[:60]
    from core.assistant import _is_a_label

    again = bool(was) and was == now
    if not was or not now or (again and _is_a_label(was)):
        return JsonResponse({"error": "both names are needed"}, status=400)
    if again and not yes and not no:
        return JsonResponse({"error": "say yes or no to a line first"}, status=400)
    if not again and not yes and not unheard:
        return JsonResponse({"error": "say yes to a line first"}, status=400)
    if len(yes) + len(no) + len(unheard) + len(skipped) > BY_LINE_AT_ONCE:
        return JsonResponse({"error": "that is too many lines at once"}, status=400)
    from core import call_system, people

    if call_system.is_system(was) or call_system.is_system(now):
        return JsonResponse(
            {
                "error": "The call system is the phone system's recorded voice, "
                "not a person: it cannot be named, and lines are not given to it."
            },
            status=409,
        )
    if again:
        done = check_by_line(
            request,
            recording,
            transcript,
            was,
            yes=yes,
            no=no,
            unheard=unheard,
            skipped=skipped,
        )
        if done.get("missing"):
            return JsonResponse(
                {
                    "error": "Those lines are not all under that speaker any more. "
                    "Load the page again."
                },
                status=409,
            )
        return JsonResponse({**done, "undo": last_change_line(transcript)})
    role = (wanted.get("role") or "").strip()
    if role not in people.roles():
        role = ""
    done = name_by_line(
        request,
        recording,
        transcript,
        was,
        now,
        yes=yes,
        no=no,
        unheard=unheard,
        skipped=skipped,
        role=role,
    )
    if done.get("missing"):
        return JsonResponse(
            {
                "error": "Those lines are not all under that speaker any more. "
                "Load the page again."
            },
            status=409,
        )
    return JsonResponse({**done, "undo": last_change_line(transcript)})


def _voices_again_told(transcript) -> dict:
    from core import voice_relearn

    return voice_relearn.told(transcript)


@login_required
def voices_again(request: HttpRequest, recording_id) -> JsonResponse:
    """Listen again (v1.283.0): what the voice is doing, or did, about the
    Speakers whose lines a person moved; a POST asks once more after the
    voice could not."""
    recording = Recording.objects.filter(pk=recording_id).first()
    if recording is None or not cases.standing(recording, request.user):
        return JsonResponse({"error": "no such recording"}, status=404)
    transcript = getattr(recording, "transcript", None)
    if transcript is None:
        return JsonResponse({})
    if request.method == "POST":
        from core import voice_relearn

        if being_replaced(recording):
            return JsonResponse(
                {"error": "This transcript is being replaced."}, status=409
            )
        cases.used(recording, by=request.user)
        voice_relearn.again(transcript, by=request.user)
        transcript.refresh_from_db(fields=["voices_again"])
    return JsonResponse(_voices_again_told(transcript))


def _whose_change(last: dict) -> str:
    """The Speaker a remembered change was made to, for the page to go back to
    after Undo (v1.286.0): the one it names, or, for lines moved from several
    Speakers, the first of them."""
    if last.get("from"):
        return str(last["from"])
    moves = last.get("moves") or []
    return str(moves[0].get("from", "")) if moves else ""


@login_required
@require_POST
def speakers_undo(request: HttpRequest, recording_id) -> JsonResponse:
    """Undo the last rename or merge: the Segments it moved take their old name.

    Only those Segments, and only if they still carry the name they were
    given, so a later rename of the same people is not disturbed.
    """
    recording = Recording.objects.filter(pk=recording_id).first()
    if recording is None or not cases.standing(recording, request.user):
        return JsonResponse({"error": "no such recording"}, status=404)
    transcript = getattr(recording, "transcript", None)
    if transcript is None or not transcript.speaker_changes:
        return JsonResponse({"error": "nothing to undo"}, status=404)
    if being_replaced(recording):
        return JsonResponse({"error": "the transcript is being replaced"}, status=409)

    changes = list(transcript.speaker_changes)
    last = changes.pop()
    if last.get("split_line"):
        # A line split at a word (v1.145.0) goes back whole: the part made
        # is deleted and the line takes its old end, words, text and name.
        made = transcript.segments.filter(pk=last.get("made")).first()
        original = transcript.segments.filter(pk=last.get("segment")).first()
        restored = 0
        if original is not None:
            original.end = float(last.get("original_end", original.end))
            original.text = last.get("original_text", original.text)
            original.words = last.get("original_words", original.words)
            original.speaker = last.get("original_speaker", original.speaker)
            original.save(update_fields=["end", "text", "words", "speaker"])
            restored = 1
        if made is not None:
            made.delete()
    elif last.get("swap"):
        # A swap goes back on both sides, each line only where it still
        # carries the other's name (v1.56.0).
        restored = transcript.segments.filter(
            pk__in=last.get("segments_a") or [], speaker=last.get("b", "")
        ).update(speaker=last.get("a", ""))
        restored += transcript.segments.filter(
            pk__in=last.get("segments_b") or [], speaker=last.get("a", "")
        ).update(speaker=last.get("b", ""))
    elif last.get("lines"):
        # Correct multiple lines (v1.283.0): each line goes back under the
        # name it had, where it still carries the name it was given.
        restored = 0
        for move in last.get("moves") or []:
            restored += transcript.segments.filter(
                pk__in=move.get("segments") or [], speaker=last.get("to", "")
            ).update(speaker=move.get("from", ""), voice_fit=None)
    else:
        restored = transcript.segments.filter(
            pk__in=last.get("segments") or [], speaker=last.get("to", "")
        ).update(speaker=last.get("from", ""))
        if last.get("corrections"):
            from core import speaker_check

            speaker_check.unfollow(
                transcript,
                last.get("from", ""),
                last.get("to", ""),
                last.get("corrections"),
            )
    # Checked lines and what a naming line by line closed (v1.284.0): the
    # marks go back as they were, and the check's proposals wait again.
    _unmark_checked(transcript, last)
    if last.get("answered") or last.get("answered_handovers"):
        from core import speaker_check

        speaker_check.unanswer(transcript, last)
    transcript.speaker_changes = changes
    transcript.save(update_fields=["speaker_changes"])
    # What people had said about the labels (v1.286.0) goes back as it stood
    # before the change.
    if "said_was" in last:
        transcript.speakers_said = last.get("said_was") or {}
        transcript.save(update_fields=["speakers_said"])
    if last.get("cant") or last.get("checked_only"):
        # Nothing moved and nobody was renamed: "I can't tell who this is",
        # or a named Speaker's lines checked with every answer a yes. The
        # answer is taken back and nothing else is touched.
        audit.write(
            audit.Category.EDITS,
            "Speaker change undone",
            actor=request.user,
            request=request,
            affected_user=(
                recording.user if recording.user_id != request.user.pk else None
            ),
            object_type="recording",
            object_id=recording.pk,
            object_label=recording.original_filename,
            segments_changed=0,
            was_merge=False,
            was_swap=False,
        )
        return JsonResponse(
            {
                "restored": 0,
                "undo": last_change_line(transcript),
                "back_to": _whose_change(last),
            }
        )
    from core import voice_relearn

    # The Speakers the change had moved lines between, for the voice.
    if last.get("swap"):
        touched = [last.get("a", ""), last.get("b", "")]
    elif last.get("lines"):
        touched = [one.get("from", "") for one in last.get("moves") or []]
        touched.append(last.get("to", ""))
    else:
        touched = [last.get("from", ""), last.get("to", "")]
    lines_moved = bool(
        last.get("swap")
        or last.get("lines")
        or last.get("line")
        or last.get("split")
        or last.get("split_line")
        or last.get("merged")
    )
    listens = voice_relearn.wanted(recording)
    if recording.case_id and not last.get("swap"):
        from core import people, voice_prints

        for name in touched[:-1]:
            people.on_named(
                recording,
                name,
                by=request.user,
                how="undo in the viewer",
                request=request,
            )
        if last.get("book_check"):
            # The book's row goes back to waiting (v1.146.0).
            from core import voice_book

            voice_book.undo_accept(transcript, last)
        # Undo takes the name back and the print forgets this call
        # (v1.144.0). Since v1.283.0 only where the Person has no line left
        # here: with a line of theirs still on the recording the share is
        # made again from what they hold now (Listen again), and where the
        # voice does not listen, a share a join had overwritten goes.
        to = last.get("to", "")
        holds = bool(to) and transcript.segments.filter(speaker=to).exists()
        if not holds or (last.get("merged") and not listens):
            voice_prints.forget_recording(recording, to)
    if lines_moved:
        voice_relearn.ask(transcript, touched, by=request.user)
    audit.write(
        audit.Category.EDITS,
        "Speaker change undone",
        actor=request.user,
        request=request,
        affected_user=(
            recording.user if recording.user_id != request.user.pk else None
        ),
        object_type="recording",
        object_id=recording.pk,
        object_label=recording.original_filename,
        segments_changed=restored,
        was_merge=bool(last.get("merged")),
        was_swap=bool(last.get("swap")),
    )
    from core import speaker_check

    if last.get("line") or last.get("lines") or last.get("split_line"):
        # Lines went back and no Speaker changed name (v1.283.0): the
        # proposals are scored again, as after the move, and none is
        # rewritten. Until this release the re-read below ran here too, and
        # read the Speaker the line had gone to as though it had been renamed.
        speaker_check.rescore(transcript)
    else:
        # Undo of a name is a name back (v1.144.1): the proposals are re-read
        # for the label again and the re-read's note goes.
        speaker_check.reread_after_name(
            transcript, last.get("to", ""), last.get("from", ""), by=request.user
        )
    # Who the change was made to, so Manage speakers can go back there
    # (v1.286.0); the Speaker the person was looking at, not a line's words.
    return JsonResponse(
        {
            "restored": restored,
            "undo": last_change_line(transcript),
            "back_to": _whose_change(last),
        }
    )


@login_required
@require_POST
def rename(request: HttpRequest, recording_id) -> JsonResponse:
    """Give a Recording a new title, after the fact.

    The people who work in it may (the uploader, a case's members); an Admin
    looking in may not. The file's own name is kept: the title is what pages
    and exports show, the file name is what arrived.
    """
    recording = Recording.objects.filter(pk=recording_id).first()
    if recording is None or cases.standing(recording, request.user) != "own":
        return JsonResponse({"error": "no such recording"}, status=404)
    try:
        wanted = json.loads(request.body or b"{}")
    except json.JSONDecodeError:
        return JsonResponse({"error": "that could not be read"}, status=400)
    title = str(wanted.get("title") or "").strip()[:300]
    if not title:
        return JsonResponse({"error": "a title is needed"}, status=400)
    recording.title = title
    recording.save(update_fields=["title"])
    cases.used(recording, by=request.user)
    audit.write(
        audit.Category.EDITS,
        "Recording renamed",
        actor=request.user,
        request=request,
        affected_user=(
            recording.user if recording.user_id != request.user.pk else None
        ),
        object_type="recording",
        object_id=recording.pk,
        object_label=recording.original_filename,
    )
    return JsonResponse({"title": recording.title})


@login_required
def media_state(request: HttpRequest, recording_id) -> JsonResponse:
    """Whether the Playback copy is ready yet, for a page that opened before it was.

    Asked every five seconds by a viewer showing "Preparing video", so it
    writes no audit row: an Admin's opening was recorded when the page was
    opened, and a poll is not another opening.
    """

    recording = Recording.objects.filter(pk=recording_id).select_related("user").first()
    if recording is None or not cases.standing(recording, request.user):
        return JsonResponse({"error": "no such recording"}, status=404)
    return JsonResponse({"ready": recording.playback_ready})


@login_required
@login_required
@require_POST
def translate_again(request: HttpRequest, recording_id) -> JsonResponse:
    """Translate again (ADR 0026, v1.162.0): the lines whose English is not
    written, or stale, sent to the engine once more, from the Details tab."""
    recording = Recording.objects.filter(pk=recording_id).first()
    if recording is None or not cases.standing(recording, request.user):
        return JsonResponse({"error": "no such recording"}, status=404)
    transcript = getattr(recording, "transcript", None)
    if transcript is None or not translation.by_engine(transcript):
        return JsonResponse(
            {"error": "This transcript's English is not the chat engine's."},
            status=409,
        )
    if translation.busy(transcript):
        return JsonResponse({"queued": False, "words": "English to follow"})
    if not translation.offered():
        return JsonResponse(
            {"error": "The chat engine is off, so nothing can be translated."},
            status=409,
        )
    queued = translation.again(recording, by=request.user)
    said, _ = translation.words(transcript)
    return JsonResponse({"queued": queued is not None, "words": said})


@login_required
def english_state(request: HttpRequest, recording_id) -> JsonResponse:
    """Where the English stands (Phase 1 chapter 7, v1.256.0): what the page
    asks every few seconds while a run works, so the percentage moves
    without the whole Transcript being sent each time. Counts and fixed
    words only."""
    recording = Recording.objects.filter(pk=recording_id).first()
    if recording is None or not cases.standing(recording, request.user):
        return JsonResponse({"error": "no such recording"}, status=404)
    transcript = getattr(recording, "transcript", None)
    if transcript is None:
        return JsonResponse({"by_engine": False})
    return JsonResponse(
        {
            "by_engine": translation.by_engine(transcript),
            **translation.state_json(transcript),
        }
    )


def details(request: HttpRequest, recording_id) -> JsonResponse:
    """The Provenance: where a Recording came from and how it was processed.

    The same facts the Word export prints on its last pages, as name and value
    pairs, and never a word of the Transcript.
    """
    from core import exports

    recording = (
        Recording.objects.filter(pk=recording_id).select_related("user", "case").first()
    )
    if recording is None or not cases.standing(recording, request.user):
        return JsonResponse({"error": "no such recording"}, status=404)

    transcript = getattr(recording, "transcript", None)
    probe = recording.probe or {}

    # A Recording in a Case says so first, because it is the fact that decides
    # whether it survives the sign-out.
    in_a_case = []
    if recording.case_id:
        in_a_case = [("Case", recording.case.name)]
        if recording.recording_type:
            in_a_case.append(("Recording type", recording.recording_type))
        if recording.description:
            in_a_case.append(("Description", recording.description))

    rows = [
        *in_a_case,
        *_live_rows(recording),
        ("Original name", recording.original_filename),
        ("Size", f"{recording.size_bytes / 1024 / 1024:.1f} MB"),
        ("SHA-256", recording.sha256),
        (
            "Uploaded by",
            f"{recording.user.username} on "
            f"{timezone.localtime(recording.created):%d %B %Y %H:%M}",
        ),
        ("Length", exports.clock(recording.duration_seconds or 0)),
        ("Container", probe.get("format_name", "")),
        (
            "Frame rate",
            f"{frame_rate(recording):g} per second" if _has_video(recording) else "",
        ),
        ("Sound sources found", str(recording.tracks_found)),
        ("Distinct sources", str(recording.tracks_distinct)),
        (
            "Two-channel call",
            "yes, one side per party" if recording.is_two_channel_call else "no",
        ),
        (
            "Sides",
            # A Recording with one side has nobody to name, so it reads as a
            # count rather than as "side 1".
            ", ".join(one.name for one in recording.sides.all() if one.name)
            or str(recording.sides.count() or 1),
        ),
        (
            "Preprocessing",
            f"{recording.preprocessing.title()}, loudness normalised "
            "(linear, -16 LUFS)",
        ),
    ]

    if transcript is not None:
        runs = exports.runs_of(transcript)
        used = (runs[0].get("settings_used") if runs else {}) or {}
        service = (runs[0].get("service") if runs else {}) or {}
        timings = (runs[0].get("timings_seconds") if runs else {}) or {}
        rows += [
            ("Model", used.get("model", "")),
            ("Model revision", used.get("model_revision", "")),
            # Which model wrote the words (ADR 0025), and how it read the
            # audio under Qwen3-ASR.
            ("Recogniser", exports.recogniser_words(used) if used else ""),
            ("Pieces", exports.pieces_words(used)),
            ("Task", f"{used.get('task_run', '')} ({used.get('task_reason', '')})"),
            ("Language", exports.language_name(transcript.language)),
            # The English from the words as spoken (ADR 0026, v1.162.0).
            *(
                [("English", exports.english_words(transcript))]
                if translation.by_engine(transcript)
                else []
            ),
            (
                "Word timing",
                "yes"
                if transcript.word_timestamps
                else f"no ({transcript.word_timestamps_reason or 'not available'})",
            ),
            ("Diarization", "yes" if used.get("diarize") else "no"),
            ("Voices told apart by", exports.diarizer_words(used)),
            # Only on a Recording that was given one: no hint is taken from
            # v1.271.0 (ADR 0032), and "none" on every page said nothing.
            *(
                [
                    (
                        "Speaker hint",
                        str(recording.speakers_exactly or recording.speakers_between),
                    )
                ]
                if recording.speakers_exactly or recording.speakers_between
                else []
            ),
            (
                "Vocabulary",
                f"{used.get('vocabulary_terms_used', 0)} of "
                f"{used.get('vocabulary_terms_given', 0)} terms used"
                if used.get("vocabulary_terms_given")
                else "none given",
            ),
            (
                "Service version",
                (service.get("versions") or {}).get("service", "")
                or service.get("version", ""),
            ),
            (
                "Processing time",
                _plainly(timings.get("total", 0)) if timings else "",
            ),
            ("Processed", f"{timezone.localtime(transcript.created):%d %B %Y %H:%M}"),
            ("Segments", str(transcript.segments.count())),
            # Only on a Recording whose audio is not clear (v1.279.0,
            # v1.299.0); a row with nothing to say is not shown.
            ("Doubtful words", doubt.details(transcript)),
            # Only where a Second reading recovered a place (v1.303.0).
            ("Second reading", doubt.second_reading(transcript)),
        ]

    # The Moments described so far, as a count; their words are content and
    # stay in the Moments tab and the exports.
    if transcript is not None:
        camera = exports.camera_moments_row(transcript, gated=False)
        if camera:
            rows.append(("Camera moments", camera))
        stamp = exports.stamp_row(transcript)
        if stamp:
            rows.append(("Camera stamp", stamp))
        # The Digest (Phase 4 chapter 6): that it exists and what it was made
        # from; its words are never shown.
        parts = list(transcript.digest_parts.all())
        made = max((one.made_at for one in parts if one.made_at), default=None)
        used = sum(one.moments_used for one in parts)
        if parts and made is not None:
            rows.append(
                (
                    "Digest",
                    f"made {timezone.localtime(made):%d %B %Y %H:%M} "
                    "from the transcript and "
                    f"{used} description{'' if used == 1 else 's'}, "
                    f"in {len(parts)} part{'' if len(parts) == 1 else 's'}",
                )
            )

    # One line per Clip that exists now; a deleted Clip simply drops out.
    for clip in recording.clips.all():
        rows.append(
            (
                f"Clip: {clip.title}",
                f"{exports.clock(clip.start)} to {exports.clock(clip.end)}, "
                f"{'captions burned, ' if clip.burn_captions else ''}"
                f"{'excerpt' if clip.include_excerpt else 'no excerpt'}"
                + (
                    f", rendered {timezone.localtime(clip.rendered):%d %b %H:%M}"
                    if clip.rendered
                    else ""
                ),
            )
        )

    # The Marks a person dropped while recording live: each a time the page
    # seeks to, with its word. Content, so shown here and never in a row.
    marks = [
        {
            "at": one["at"],
            "clock": exports.clock(one["at"]),
            "word": one.get("word", ""),
        }
        for one in (recording.marks or [])
    ]
    answer = {
        "rows": [[name, value] for name, value in rows if str(value).strip()],
        "marks": marks,
        # The camera's file (Phase 13 chapter 2, release 3): the offer of the
        # case's Map tab for a camera in a case with no path file yet.
        "camera_file": _camera_file_words(recording),
    }
    # The Digest itself, and the record's descriptions, for an Admin only
    # (Phase 4 chapter 7): what a summary was written from, so the prompting
    # can be refined. The row the audit log writes when an Admin opens
    # somebody's recording covers the look.
    if transcript is not None and request.user.is_admin:
        answer["digest"] = _digest_for_admins(transcript)
    # Translate again (ADR 0026): offered when the English is the engine's
    # and lines are still to be written, or the last run failed.
    answer["translate_again"] = bool(
        transcript is not None
        and translation.by_engine(transcript)
        and translation.offered()
        and not translation.busy(transcript)
        and translation.awaits_any(transcript)
    )
    return JsonResponse(answer)


def _digest_for_admins(transcript) -> dict:
    from core import assistant, exports, prompts

    return {
        "parts": [
            {
                "number": one.number,
                "span": (
                    f"{exports.clock(one.span_start)} to {exports.clock(one.span_end)}"
                ),
                "text": one.text,
                "model": one.model,
                "made": (
                    f"{timezone.localtime(one.made_at):%d %B %Y %H:%M}"
                    if one.made_at
                    else ""
                ),
                "cut_short": one.cut_short,
            }
            for one in transcript.digest_parts.all()
        ],
        "splits": len(transcript.digest_splits or []),
        "descriptions": [
            {
                "span": prompts.span_clock(one),
                "text": one.text,
                "source": one.source,
                "model": one.model,
                "edited": one.edited,
            }
            for one in transcript.moments.filter(state=assistant.DONE).exclude(text="")
        ],
        "prepared": assistant.prepare_words(transcript)[0],
        "templates": {
            key: assistant.PromptTemplate.named(key).version
            for key in (
                assistant.PromptTemplate.GROUND_RULES,
                assistant.PromptTemplate.MOMENT,
                assistant.PromptTemplate.DIGEST,
            )
        },
    }


def _plainly(seconds: float) -> str:
    """A duration a person reads, in the units that suit its size."""
    seconds = float(seconds or 0)
    if seconds < 1:
        return "under a second"
    if seconds < 90:
        return f"{seconds:.0f} second{'' if round(seconds) == 1 else 's'}"
    minutes = seconds / 60
    return f"{minutes:.0f} minute{'' if round(minutes) == 1 else 's'}"


def _live_rows(recording) -> list:
    """The Provenance's lines for a Live recording; none for an uploaded one."""
    from core import live

    return live.provenance_rows(recording)


def _the_rest_of_the_case(recording) -> list:
    """Every Recording in this one's Case, in the order the Case page lists them.

    Empty for a Recording in no Case, and empty while Folder management is
    off, so the rail simply is not drawn.
    """
    from core import exports

    if not recording.case_id or not cases.folder_management_on():
        return []

    from core.jobs import Job, JobState, Transcript

    # Three queries whatever the case's size (v1.132.0): the rail had asked
    # twice per recording, 1,600 queries for a case of 800.
    siblings = list(recording.case.recordings.order_by("-created"))
    with_transcript = set(
        Transcript.objects.filter(recording__in=siblings).values_list(
            "recording_id", flat=True
        )
    )
    in_the_queue = set(
        Job.objects.filter(recording__in=siblings, state__in=JobState.LIVE).values_list(
            "recording_id", flat=True
        )
    )
    rows = []
    for one in siblings:
        rows.append(
            {
                "recording": one,
                "here": one.pk == recording.pk,
                "length": exports.clock(one.duration_seconds or 0),
                "ready": one.pk in with_transcript,
                "in_the_queue": one.pk in in_the_queue,
                "failed": one.media_state in ("failed", "rejected"),
                # Where it starts on the case's clock (release 4, v1.224.0),
                # so the case column's rows keep the moment as the walker does.
                "start": _clock_seconds(one),
            }
        )
    return rows


def _waiting_for(recording):
    """A path file waiting on the case for this camera: flagged against it
    when it came, or named like its video."""
    from django.db.models import Q

    from core import camera_paths

    return (
        camera_paths.WaitingPathFile.objects.filter(case_id=recording.case_id)
        .filter(
            Q(flagged_recording=recording)
            | Q(stem=camera_paths.stem_of(recording.original_filename or ""))
        )
        .first()
    )


def _others_on_the_day(recording, day: str) -> bool:
    """Whether another camera of the case has fixes on this day, placed as
    the map places it (v1.224.1: the map's own rule, not the recording's
    clock fields alone)."""
    from core import camera_paths

    for path in camera_paths.for_case(recording.case):
        if path.recording_id == recording.pk or not path.has_fixes:
            continue
        zero = camera_paths.zero_of(path.recording, path)
        if zero and zero.get("second") is not None and zero.get("date") == day:
            return True
    return False


def map_tab(recording, is_video: bool) -> dict:
    """The Map tab's shape (Phase 13 chapter 2, release 3; figure 9 of the
    drawing): "own" for a camera with its own path file on the case's
    clock, "waiting" for one whose file waits on the case, "around" for one
    with no file of its own on a day other cameras have fixes, and empty
    (no tab) otherwise, as for every recording without a picture."""
    from core import camera_paths

    if not is_video or recording.case_id is None or not camera_paths.on():
        return {}
    own = camera_paths.of(recording)
    # Placed as the map places it (v1.224.1): the path file's own clock, then
    # the clock the app holds, then the file's time, then the name. The first
    # release read the recording's clock fields alone, and on the office's
    # server 60 of 102 cameras with a file had no tab.
    zero = camera_paths.zero_of(recording, own)
    on_clock = bool(zero and zero.get("second") is not None)
    told = {
        "day": zero["date"] if on_clock else "",
        "second": float(zero["second"]) if on_clock else None,
        "own": bool(own is not None and own.has_fixes),
    }
    if own is not None and own.has_fixes and on_clock:
        return {**told, "shape": "own"}
    waiting = _waiting_for(recording)
    if waiting is not None:
        return {
            **told,
            "shape": "waiting",
            "waiting": {
                "id": str(waiting.pk),
                "file": waiting.original_filename,
                "kind": (
                    "in-car" if waiting.source == camera_paths.CAR else "body camera"
                ),
                "cues": waiting.cues,
                "flagged": waiting.flagged,
            },
        }
    if on_clock and _others_on_the_day(recording, told["day"]):
        return {**told, "shape": "around"}
    return {}


def _camera_file_words(recording) -> dict:
    """The Details tab's "Camera's file" row for a video in a case while the
    maps are on: the file's name when it has one, else "none yet" with the
    case's Map tab as the place to add it, and whether the recording is on
    the case's clock."""
    from django.urls import reverse

    from core import camera_paths, incidents

    if (
        recording.case_id is None
        or not camera_paths.on()
        or not incidents.is_video(recording)
    ):
        return {}
    own = camera_paths.of(recording)
    if own is not None:
        return {"words": own.original_filename, "url": "", "link": ""}
    zero = camera_paths.zero_of(recording, None)
    on_clock = bool(zero and zero.get("second") is not None)
    return {
        "words": "none yet" + ("" if on_clock else " · not on the case's clock"),
        "url": f"{reverse('case', args=[recording.case_id])}?tab=map",
        "link": "add it on the case's Map tab",
    }


def _map_tab_context(recording, user) -> dict:
    """The case map's context for the recording page's Map tab: the same the
    case page gives its own tab (the JSON address, the basemap, the zone)."""
    from core import case_pages

    return case_pages._map_context(recording.case, user)


def _walk(rows: list[dict]) -> dict:
    """The recording walker (Phase 13 chapter 2): where this recording stands
    in the case's list (1-based, counting every recording), and the nearest
    recording with a transcript before and after it in the list's order, or
    None at either end. Empty outside a case."""
    here = next((i for i, one in enumerate(rows) if one["here"]), None)
    if here is None:
        return {}
    before = next(
        (one["recording"] for one in reversed(rows[:here]) if one["ready"]), None
    )
    after = next((one["recording"] for one in rows[here + 1 :] if one["ready"]), None)
    return {"place": here + 1, "count": len(rows), "prev": before, "next": after}


def _clock_seconds(recording) -> float | None:
    """Where a recording starts on the case's clock, as seconds on one scale
    across days (the day's ordinal times 86400 plus the second of the day),
    or None for a recording not placed on the clock (ADR 0027)."""
    if recording is None or recording.clock_date is None:
        return None
    if recording.clock_start is None:
        return None
    return recording.clock_date.toordinal() * 86400 + float(recording.clock_start)


def _walk_hand_off(walk: dict, recording, user) -> dict:
    """The hand-off (Phase 13 chapter 2, release 2, v1.222.0): the walker's
    neighbours with where each starts on the case's clock and how long it
    runs, so the page can keep the moment from one camera to the next; and
    the reader's next assigned recording of the case for the list's foot."""
    from core import assignments

    if not walk:
        return walk
    walk["here_start"] = _clock_seconds(recording)
    for key in ("prev", "next"):
        other = walk[key]
        walk[f"{key}_start"] = _clock_seconds(other)
        walk[f"{key}_length"] = (other.duration_seconds or 0) if other else 0
    walk["assigned_next"] = assignments.next_for(user, recording)
    return walk


def _people_of(recording) -> list[dict]:
    """The Case's People with how many recordings each speaks in, from two
    queries (v1.134.0): the People, and every Speaker's recordings grouped."""
    from core import people

    if not people._in_a_case(recording):
        return []
    spoken = people.speakers_in(recording.case)
    return [
        {
            "name": one.name,
            "role": one.role,
            "count": len(spoken.get(one.name.strip().casefold(), {})),
        }
        for one in recording.case.people.all()
    ]


def _case_chat_url(recording) -> str:
    from core import case_chat

    if not recording.case_id or not case_chat.available():
        return ""
    return f"{reverse('case', args=[recording.case_id])}?tab=chat"


def _roles_if_in_a_case(recording) -> list[str]:
    from core import people

    return people.roles() if people._in_a_case(recording) else []


def _has_video(recording) -> bool:
    playback = recording.playback_path()
    return bool(playback and playback.suffix == ".mp4")


def _expects_video(recording) -> bool:
    """Whether the recording has a picture, from the probe, before any copy exists."""
    from core import media

    try:
        return media.video_stream(recording.probe or {}) is not None
    except Exception:  # noqa: BLE001 - an odd probe is not a reason to fail the page
        return False


def frame_rate(recording) -> float:
    """The frame rate the viewer steps by, from the Provenance.

    An audio-only Recording has none, and the viewer steps a tenth of a second
    instead.
    """
    for stream in (recording.probe or {}).get("streams", []):
        if stream.get("codec_type") != "video":
            continue
        rate = stream.get("avg_frame_rate") or stream.get("r_frame_rate") or ""
        if "/" in rate:
            over, under = rate.split("/", 1)
            try:
                if float(under):
                    return float(over) / float(under)
            except ValueError:
                pass
    return 0.0

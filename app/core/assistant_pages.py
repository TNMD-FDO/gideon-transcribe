"""The AI assistant's endpoints: what the viewer's Summary and Chat tabs and the
Speakers panel ask for, and what they send.

One state answer covers everything on a Recording, polled every two seconds
while a call is in progress. Every action is one POST. Nothing here logs a
question, an answer, a Summary, or a name; the rows that are written are the
chapter's, metadata only.
"""

from __future__ import annotations

import json
import math

from django.contrib.auth.decorators import login_required
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.views.decorators.http import require_POST

from core import (
    assistant,
    audit,
    cases,
    expectation,
    exports,
    incidents,
    settings_store,
    speaker_check,
    summaries_tonight,
    tasks,
)
from core.assistant import (
    Chat,
    ChatTurn,
    CueRun,
    Moment,
    Suggestion,
    SuggestionRun,
    Summary,
    SummaryTemplate,
)
from core.recordings import Recording

LENGTHS = ("short", "standard", "detailed")
# The next length up, for "Write it again, longer" on a Summary that was cut
# short (v1.294.0). A Detailed one has nowhere to go but the office's setting.
LONGER = {"short": "standard", "standard": "detailed"}


def cut_line(summary: Summary) -> str:
    """What a Summary cut short says under its last line, and what to do."""
    if not summary.cut_short:
        return ""
    if summary.length in LONGER:
        return (
            "This summary was cut short: it ran past the size allowed for a "
            f"{summary.length.capitalize()} summary."
        )
    return (
        "This summary was cut short: it ran past the largest size the office "
        "allows. Write a new one with a Focus to narrow it, or ask IT to raise "
        "the size allowed."
    )


def _recording(request, recording_id) -> Recording | None:
    recording = Recording.objects.filter(pk=recording_id).select_related("user").first()
    if recording is None or not cases.standing(recording, request.user):
        return None
    return recording


def _body(request) -> dict:
    try:
        return json.loads(request.body or b"{}")
    except json.JSONDecodeError:
        return {}


def _role_of(recording, name: str) -> str:
    from core import people

    return people.role_of(recording, name)


def _known_in(recording, name: str) -> int:
    from core import people

    return people.known_in(recording, name)


def _affected(request, recording):
    return cases.affected_by(recording, request.user)


def _summary_json(summary: Summary, transcript) -> dict:
    earlier = (
        transcript is not None
        and summary.transcript_created is not None
        and summary.transcript_created < transcript.created
    )
    return {
        "id": str(summary.pk),
        "state": summary.state,
        # Waiting for the overnight window (Phase 9 chapter 5): when.
        "due": (
            summaries_tonight.when_written(summary)
            if summary.state == assistant.TONIGHT
            else ""
        ),
        "reason": summary.reason_class,
        "said": assistant.what_to_say(summary.reason_class)
        if summary.reason_class
        else "",
        "template": summary.template_name,
        "focus": summary.focus,
        "length": summary.length,
        "describe_first": summary.describe_first,
        "moments_used": summary.moments_used,
        "digest_parts": summary.digest_parts,
        # The card's line (chapter 5): from the transcript and the vision,
        # from the transcript, or from the transcript with the vision there
        # now for a Regenerate to take in.
        "written_from": (
            "both"
            if summary.digest_parts
            else (
                "transcript_vision"
                if transcript is not None
                and summary.state == assistant.DONE
                and assistant.prepared(transcript)
                else "transcript"
            )
        ),
        "stage": summary.stage,
        "expectation": expectation.json_of(
            summary.expectation, summary.state, "summary"
        ),
        "text": summary.text,
        "citations": summary.citations,
        "cut_short": summary.cut_short,
        # Said where the text stops, with the way out (v1.294.0): the next
        # length up while there is one.
        "cut_line": cut_line(summary),
        "longer": LONGER.get(summary.length, "") if summary.cut_short else "",
        "notice": assistant.notice(summary.model, summary.written_at)
        if summary.text
        else "",
        "when": timezone.localtime(summary.written_at or summary.created).strftime(
            "%H:%M"
        ),
        "earlier": (
            f"Based on an earlier transcript of this recording (processed "
            f"{timezone.localtime(summary.transcript_created):%H:%M})"
            if earlier
            else ""
        ),
    }


def _chat_json(chat: Chat, transcript) -> dict:
    turns = list(chat.turns.all())
    earlier = transcript is not None and any(
        one.transcript_created is not None
        and one.transcript_created < transcript.created
        for one in turns
        if one.state == assistant.DONE
    )
    first_model = next((one.model for one in turns if one.model), "")
    first_when = next((one.answered_at for one in turns if one.answered_at), None)
    return {
        "id": str(chat.pk),
        "name": chat.name or "New chat",
        "started": chat.created.isoformat(),
        "busy": any(
            one.state in (assistant.QUEUED, assistant.RUNNING) for one in turns
        ),
        "notice": assistant.notice(first_model, first_when) if first_when else "",
        "earlier": (
            "Earlier answers are based on a previous transcript of this recording; "
            "new questions use the current one"
            if earlier
            else ""
        ),
        "turns": [
            {
                "id": str(one.pk),
                "number": one.number,
                "question": one.question,
                "answer": one.answer,
                "citations": one.citations,
                "state": one.state,
                "said": assistant.what_to_say(one.reason_class)
                if one.reason_class
                else "",
                "cut_short": one.cut_short,
                "expectation": expectation.json_of(one.expectation, one.state, "chat"),
                "asked_at": one.asked_at.isoformat() if one.asked_at else "",
                "answered_at": one.answered_at.isoformat() if one.answered_at else "",
            }
            for one in turns
        ],
    }


def _moment_json(one: Moment) -> dict:
    return {
        "id": str(one.pk),
        "at": one.at,
        "clock": exports.clock(one.at),
        "span_start": one.span_start,
        "span_end": one.span_end,
        "source": one.source,
        "question": one.question,
        "segment": str(one.segment_id) if one.segment_id else "",
        "state": one.state,
        "said": assistant.what_to_say(one.reason_class) if one.reason_class else "",
        "text": one.text,
        "edited": one.edited,
        "model": one.model,
        "notice": (
            assistant.notice(one.model, one.described_at) if one.described_at else ""
        ),
        "when": one.described_at.isoformat() if one.described_at else "",
    }


def _run_json(run) -> dict | None:
    if run is None:
        return None
    return {
        "state": run.state,
        "found": run.found,
        "total": run.total,
        "said": assistant.what_to_say(run.reason_class) if run.reason_class else "",
    }


def _digest_json(transcript) -> dict | None:
    """The Digest as it stands, for the lines that say when it was made."""
    if not assistant.digests_on():
        return None
    made = assistant.digest_made_at(transcript)
    parts = transcript.digest_parts.count()
    return {
        "parts": parts,
        "made": timezone.localtime(made).strftime("%H:%M") if made else "",
        "moments": sum(one.moments_used for one in transcript.digest_parts.all()),
        "current": bool(parts and assistant.digest_current(transcript)),
    }


def _moments_and_runs(recording, transcript, features) -> tuple[list, dict]:
    """The Moments and the record's run and plan; none while off."""
    if transcript is None or not features["moments"]:
        return [], {}
    moments = list(transcript.moments.all())
    # What Describe the whole recording would make now, so the tab and the
    # summary dialog can say so before the press (chapter 6): the spans of
    # the cut, an estimate by the clock alone until the picture is scanned.
    spans, estimated = (
        assistant.planned_spans(recording, transcript)
        if assistant.record_on()
        else ([], False)
    )
    count = len(spans)
    intervals = {
        "every": settings_store.moment_interval_seconds(),
        "count": count,
        "estimated": estimated,
        # About how long the run would take, for the dialog's line.
        "minutes": math.ceil(count * assistant.MOMENT_SECONDS_GUESS / 60),
    }
    described = sum(1 for one in moments if one.state == assistant.DONE and one.text)
    runs = {
        "interval": _run_json(
            transcript.cue_runs.filter(source=CueRun.INTERVAL).first()
        ),
        "intervals": intervals,
        "record": assistant.record_on(),
        "digest": _digest_json(transcript),
        "stamp": exports.stamp_row(transcript),
        # The preparation (chapter 7): its state, its count and the time left,
        # for the cards and the dialog's cost line.
        "prepare": assistant.prepare_json(transcript),
        "described": described,
        "answers_use_moments": bool(settings_store.get("moments_in_answers")),
    }
    return [_moment_json(one) for one in moments], runs


BUSY = (assistant.QUEUED, assistant.RUNNING)


def _at_work(recording, transcript, moments_on: bool) -> list[str]:
    """What the assistant is doing for this Recording now, as short words
    (v1.134.0): each busy summary with its stage, each chat answering, the
    names run, each moment being described, the whole-recording run.

    The page asks for this every two seconds while anything is at work and
    for the whole state only when the list changes or empties, so it must
    say the same things the whole state's `busy` is made of, in a handful
    of queries rather than every summary's text and every answer; it does
    not ask after the engine, which the whole state's features do."""
    doing = [
        f"summary {pk} {stage}"
        for pk, stage in recording.summaries.filter(state__in=BUSY).values_list(
            "pk", "stage"
        )
    ]
    doing += [
        f"chat {pk}"
        for pk in recording.chats.filter(turns__state__in=BUSY)
        .distinct()
        .values_list("pk", flat=True)
    ]
    if transcript is not None:
        last = transcript.suggestion_runs.first()
        if last is not None and last.state in BUSY:
            doing.append(f"names {last.state}")
        if moments_on:
            doing += [
                f"moment {pk}"
                for pk in transcript.moments.filter(state__in=BUSY).values_list(
                    "pk", flat=True
                )
            ]
            record_run = transcript.cue_runs.filter(source=CueRun.INTERVAL).first()
            if record_run is not None and record_run.state in BUSY:
                doing.append(f"describing {record_run.state}")
    return doing


def _doing_from(summaries, chats, run, moments, cue_runs) -> list[str]:
    """The same words as _at_work, from the whole state's lists."""
    doing = [
        f"summary {one['id']} {one['stage']}"
        for one in summaries
        if one["state"] in BUSY
    ]
    doing += [f"chat {one['id']}" for one in chats if one["busy"]]
    if run is not None and run["state"] in BUSY:
        doing.append(f"names {run['state']}")
    doing += [f"moment {one['id']}" for one in moments if one["state"] in BUSY]
    record_run = cue_runs.get("interval")
    if record_run is not None and record_run["state"] in BUSY:
        doing.append(f"describing {record_run['state']}")
    return doing


@login_required
def state(request: HttpRequest, recording_id) -> JsonResponse:
    """Everything the tabs and the Speakers panel show, in one answer.

    With `?what=busy` (v1.134.0), only whether anything is at work and what,
    as the page's small question while it waits."""
    recording = _recording(request, recording_id)
    if recording is None:
        return JsonResponse({"error": "no such recording"}, status=404)
    transcript = getattr(recording, "transcript", None)

    if request.GET.get("what") == "busy":
        moments_on = bool(settings_store.get("assistant_available")) and bool(
            settings_store.get("moments_available")
        )
        doing = _at_work(recording, transcript, moments_on)
        return JsonResponse({"busy": bool(doing), "stage": "; ".join(doing)})

    features = assistant.features()

    summaries = [_summary_json(one, transcript) for one in recording.summaries.all()]
    chats = [_chat_json(one, transcript) for one in recording.chats.all()]
    moments, cue_runs = _moments_and_runs(recording, transcript, features)

    suggestions, run = [], None
    unnamed: list[str] = []
    if transcript is not None:
        unnamed = assistant.unnamed_speakers(transcript)
        suggestions = [
            {
                "id": str(one.pk),
                "speaker": one.speaker,
                "name": one.name,
                "kind": one.kind,
                "confidence": one.confidence,
                # How the transcript backs the name (v1.105.0): said of
                # themselves, or called that by another speaker.
                "basis": one.basis,
                # The Also called form the name came through (v1.140.0).
                "form": one.form,
                "quote": one.quote,
                "start": one.start,
                "clock": exports.clock(one.start),
                # Who said the quoted line (v1.114.0, the name's card): the
                # speaker themselves, or the one who called them by the name.
                "said_by": one.segment.speaker if one.segment is not None else "",
                # The Role, when the suggested name is one of the Case's People,
                # and how many of the Case's recordings that person speaks in.
                "role": _role_of(recording, one.name),
                "known_in": _known_in(recording, one.name),
            }
            for one in transcript.suggestions.filter(
                state=Suggestion.PENDING
            ).select_related("segment")
        ]
        last = transcript.suggestion_runs.first()
        if last is not None:
            run = {
                "state": last.state,
                "found": last.found,
                "said": assistant.what_to_say(last.reason_class)
                if last.reason_class
                else "",
            }

    templates = SummaryTemplate.enabled_ones() if features["summary"] else []
    # The template chosen for this Recording: the one for its type, else the
    # office's Default; the ones for its type are listed first.
    chosen = SummaryTemplate.chosen_for(recording) if features["summary"] else None
    for_type = (
        SummaryTemplate.for_type(recording.recording_type)
        if features["summary"]
        else []
    )
    for_type_ids = {one.pk for one in for_type}
    templates = for_type + [one for one in templates if one.pk not in for_type_ids]
    type_line = ""
    kind = SummaryTemplate.kind_of(recording) if features["summary"] else None
    if kind is not None and chosen is not None and chosen.pk == kind.pk:
        # The kind chosen before Record (v1.295.0) is what the tab starts with.
        if len(templates) > 1:
            type_line = f"{chosen.name} was chosen when this was recorded."
    elif chosen is not None and chosen.pk in for_type_ids and len(templates) > 1:
        type_line = (
            f"This is a {recording.recording_type.lower()}, so the "
            f"{chosen.name} is chosen."
        )
    elif chosen is not None and chosen.key == "video" and len(templates) > 1:
        type_line = f"This is a video, so the {chosen.name} is chosen."
    # Busy, and what is at work in words (v1.134.0): the page asks the
    # small question while these words stand, and for everything again
    # when they change.
    doing = _doing_from(summaries, chats, run, moments, cue_runs)

    return JsonResponse(
        {
            **features,
            "busy": bool(doing),
            "stage": "; ".join(doing),
            "summaries": summaries,
            "chats": chats,
            # What the camera showed, and the lines that point at something.
            "moments": moments,
            "cue_runs": cue_runs,
            "video": assistant.playable_video(recording),
            # All cameras (Phase 6 chapter 1), for a placed camera of an incident.
            "all_cameras": incidents.link_for(recording),
            # The office's starter questions for an empty chat; none by default.
            "starters": settings_store.lines_of("chat_starters"),
            "templates": [
                {
                    "id": str(one.pk),
                    "name": one.name,
                    "description": one.description,
                    "for_type": one.pk in for_type_ids,
                }
                for one in templates
            ],
            "default_template": str(chosen.pk) if chosen else "",
            "default_template_key": chosen.key if chosen else "",
            "type_line": type_line,
            "unnamed": unnamed,
            # "pending", not "suggestions": that word is the feature's own flag above.
            "pending": suggestions,
            "suggestion_run": run,
            # The Speaker check (Phase 5 chapter 3): its corrections and its run.
            "speaker_check": speaker_check.state_json(transcript, request.user),
        }
    )


# Summaries -------------------------------------------------------------------------


@login_required
@require_POST
def new_summary(request: HttpRequest, recording_id) -> JsonResponse:
    recording = _recording(request, recording_id)
    if recording is None:
        return JsonResponse({"error": "no such recording"}, status=404)
    if not assistant.features()["summary"]:
        return JsonResponse({"error": "Summary is off"}, status=404)
    if getattr(recording, "transcript", None) is None:
        return JsonResponse({"error": "there is no transcript yet"}, status=409)
    wanted = _body(request)
    template = None
    if wanted.get("template"):
        template = SummaryTemplate.objects.filter(
            pk=wanted["template"], enabled=True
        ).first()
    # None named: the one the page preselects for this recording (its type's,
    # or the Video summary), never the office's Default over it.
    template = template or SummaryTemplate.chosen_for(recording)
    length = wanted.get("length") if wanted.get("length") in LENGTHS else "standard"
    cases.used(recording, by=request.user)
    summary = Summary.objects.create(
        recording=recording,
        asked_by=request.user,
        template=template,
        template_name=template.name,
        template_version=template.version,
        focus=str(wanted.get("focus", ""))[:200],
        length=length,
        expectation=expectation.note(
            "summary", assistant.reading_size(getattr(recording, "transcript", None))
        ),
    )
    tasks.write_summary.defer(summary_id=str(summary.pk))
    return JsonResponse({"id": str(summary.pk)})


@login_required
@require_POST
def regenerate_summary(request: HttpRequest, summary_id) -> JsonResponse:
    summary = get_object_or_404(Summary, pk=summary_id)
    if _recording(request, summary.recording_id) is None:
        return JsonResponse({"error": "no such recording"}, status=404)
    template = summary.template or SummaryTemplate.the_default()
    summary.template = template
    summary.template_name = template.name
    summary.template_version = template.version
    # "Write it again, longer" on one that was cut short (v1.294.0): the
    # same choices at the next length up.
    if _body(request).get("longer") and summary.cut_short:
        summary.length = LONGER.get(summary.length, summary.length)
    summary.state = assistant.QUEUED
    summary.reason_class = ""
    summary.text = ""
    summary.citations = {}
    summary.cut_short = False
    summary.asked_by = request.user
    summary.expectation = expectation.note(
        "summary",
        assistant.reading_size(getattr(summary.recording, "transcript", None)),
    )
    summary.save()
    tasks.write_summary.defer(summary_id=str(summary.pk))
    return JsonResponse({"id": str(summary.pk)})


@login_required
@require_POST
def delete_summary(request: HttpRequest, summary_id) -> JsonResponse:
    summary = get_object_or_404(Summary, pk=summary_id)
    recording = _recording(request, summary.recording_id)
    if recording is None:
        return JsonResponse({"error": "no such recording"}, status=404)
    summary.delete()
    audit.write(
        audit.Category.EDITS,
        "Summary deleted",
        actor=request.user,
        request=request,
        affected_user=_affected(request, recording),
        object_type="recording",
        object_id=recording.pk,
        object_label=recording.original_filename,
    )
    return JsonResponse({"ok": True})


# Chats --------------------------------------------------------------------------------


@login_required
@require_POST
def new_chat(request: HttpRequest, recording_id) -> JsonResponse:
    recording = _recording(request, recording_id)
    if recording is None:
        return JsonResponse({"error": "no such recording"}, status=404)
    if not assistant.features()["chat"]:
        return JsonResponse({"error": "Chat is off"}, status=404)
    chat = Chat.objects.create(recording=recording, asked_by=request.user)
    return JsonResponse({"id": str(chat.pk)})


@login_required
@require_POST
def ask(request: HttpRequest, chat_id) -> JsonResponse:
    chat = get_object_or_404(Chat, pk=chat_id)
    recording = _recording(request, chat.recording_id)
    if recording is None:
        return JsonResponse({"error": "no such recording"}, status=404)
    if getattr(recording, "transcript", None) is None:
        return JsonResponse({"error": "there is no transcript yet"}, status=409)
    question = str(_body(request).get("question", "")).strip()
    if not question:
        return JsonResponse({"error": "ask something"}, status=400)
    if chat.turns.filter(state__in=(assistant.QUEUED, assistant.RUNNING)).exists():
        return JsonResponse(
            {"error": "the last question is still being answered"}, status=409
        )
    cases.used(recording, by=request.user)
    number = chat.turns.count() + 1
    if not chat.name:
        chat.name = Chat.name_from(question)
        chat.save(update_fields=["name"])
    turn = ChatTurn.objects.create(
        chat=chat,
        number=number,
        question=question[:4000],
        expectation=expectation.note(
            "chat_turn",
            assistant.reading_size(getattr(chat.recording, "transcript", None)),
        ),
    )
    tasks.answer_turn.defer(turn_id=str(turn.pk))
    return JsonResponse({"id": str(turn.pk)})


@login_required
@require_POST
def delete_chat(request: HttpRequest, chat_id) -> JsonResponse:
    chat = get_object_or_404(Chat, pk=chat_id)
    recording = _recording(request, chat.recording_id)
    if recording is None:
        return JsonResponse({"error": "no such recording"}, status=404)
    chat.delete()
    audit.write(
        audit.Category.EDITS,
        "Chat deleted",
        actor=request.user,
        request=request,
        affected_user=_affected(request, recording),
        object_type="recording",
        object_id=recording.pk,
        object_label=recording.original_filename,
    )
    return JsonResponse({"ok": True})


# Speaker suggestions ------------------------------------------------------------------


@login_required
@require_POST
def suggest(request: HttpRequest, recording_id) -> JsonResponse:
    recording = _recording(request, recording_id)
    if recording is None:
        return JsonResponse({"error": "no such recording"}, status=404)
    if not assistant.features()["suggestions"]:
        return JsonResponse({"error": "Speaker suggestions are off"}, status=404)
    transcript = getattr(recording, "transcript", None)
    if transcript is None:
        return JsonResponse({"error": "there is no transcript yet"}, status=409)
    if len(assistant.unnamed_speakers(transcript)) < 2:
        return JsonResponse(
            {"error": "fewer than two speakers are unnamed"}, status=409
        )
    if transcript.suggestion_runs.filter(
        state__in=(assistant.QUEUED, assistant.RUNNING)
    ).exists():
        return JsonResponse({"error": "a run is already in progress"}, status=409)
    cases.used(recording, by=request.user)
    run = SuggestionRun.objects.create(transcript=transcript, asked_by=request.user)
    tasks.suggest_names.defer(run_id=str(run.pk))
    return JsonResponse({"id": str(run.pk)})


@login_required
@require_POST
def decide(request: HttpRequest, suggestion_id, verdict: str) -> JsonResponse:
    """Accept renames every Segment of that Speaker; Reject dismisses it."""
    suggestion = get_object_or_404(
        Suggestion, pk=suggestion_id, state=Suggestion.PENDING
    )
    recording = _recording(request, suggestion.transcript.recording_id)
    if recording is None:
        return JsonResponse({"error": "no such recording"}, status=404)
    changed = 0
    if verdict == "accept":
        changed = suggestion.transcript.segments.filter(
            speaker=suggestion.speaker
        ).update(speaker=suggestion.name)
        suggestion.state = Suggestion.ACCEPTED
        # Inside a Case the accepted name joins or makes a Person.
        from core import people

        people.on_named(
            recording,
            suggestion.name,
            by=request.user,
            how="suggestion accepted",
            request=request,
        )
        from core import voice_prints

        voice_prints.learn_on_name(
            recording, suggestion.speaker, suggestion.name, by=request.user
        )
    else:
        suggestion.state = Suggestion.REJECTED
    suggestion.save(update_fields=["state"])
    if verdict == "accept":
        # The check's proposals follow the name and are re-read for it
        # (v1.144.1); until now a name accepted here left them as they were.
        from core import speaker_check

        followed = speaker_check.follow(
            suggestion.transcript, suggestion.speaker, suggestion.name, by=request.user
        )
        speaker_check.reread_after_name(
            suggestion.transcript,
            suggestion.speaker,
            suggestion.name,
            by=request.user,
            followed=followed,
        )
    audit.write(
        audit.Category.EDITS,
        "Suggestion accepted" if verdict == "accept" else "Suggestion rejected",
        actor=request.user,
        request=request,
        affected_user=_affected(request, recording),
        object_type="recording",
        object_id=recording.pk,
        object_label=recording.original_filename,
        segments_changed=changed,
    )
    return JsonResponse({"ok": True, "changed": changed})


# Sounds like (Phase 5 chapter 2, v1.144.0) -----------------------------------


@login_required
@require_POST
def decide_voice_match(
    request: HttpRequest, match_id: int, verdict: str
) -> JsonResponse:
    """Accept names the Speaker as the Person on every line and teaches the
    print; dismiss sets the match aside for this recording. On a conflict
    each Person has a row of its own, so the one pressed is the answer."""
    from core import voice_prints
    from core.assistant import VoiceMatch

    row = get_object_or_404(
        VoiceMatch.objects.select_related("transcript", "person"),
        pk=match_id,
        state=VoiceMatch.PENDING,
    )
    recording = _recording(request, row.transcript.recording_id)
    if recording is None:
        return JsonResponse({"error": "no such recording"}, status=404)
    if verdict == "accept":
        changed = voice_prints.accept(row, by=request.user, request=request)
        return JsonResponse({"ok": True, "changed": changed, "made": row.person.name})
    voice_prints.dismiss(row, by=request.user, request=request)
    return JsonResponse({"ok": True, "changed": 0})


# Voices first (Phase 5 chapter 3, v1.145.0) ---------------------------------


@login_required
@require_POST
def speakers_stage(request: HttpRequest, recording_id, stage: int) -> JsonResponse:
    """The person moves the Speakers page to a stage: 1 the voices, 2 the
    lines in doubt (the words' second reading is asked for), 3 done (the
    words' run over the whole call against the named cast)."""
    from core import voices_first

    recording = _recording(request, recording_id)
    if recording is None:
        return JsonResponse({"error": "no such recording"}, status=404)
    transcript = getattr(recording, "transcript", None)
    if transcript is None:
        return JsonResponse({"error": "no transcript"}, status=404)
    answer = voices_first.set_stage(
        transcript, int(stage), by=request.user, request=request
    )
    return JsonResponse(answer, status=200 if answer.get("ok") else 409)


# The Speaker check (Phase 5 chapter 3) ----------------------------------------


@login_required
@require_POST
def speaker_check_run(request: HttpRequest, recording_id) -> JsonResponse:
    """Check the speakers, pressed on the Speakers page: one run, now."""
    recording = _recording(request, recording_id)
    if recording is None:
        return JsonResponse({"error": "no such recording"}, status=404)
    if not speaker_check.on():
        return JsonResponse({"error": "The speaker check is off"}, status=404)
    transcript = getattr(recording, "transcript", None)
    if transcript is None:
        return JsonResponse({"error": "there is no transcript yet"}, status=409)
    if not speaker_check.possible(transcript):
        return JsonResponse(
            {"error": "fewer than two speakers were told apart"}, status=409
        )
    if speaker_check.busy(transcript):
        return JsonResponse({"error": "a check is already running"}, status=409)
    cases.used(recording, by=request.user)
    check = speaker_check.queue_check(recording, by=request.user, how="pressed")
    return JsonResponse({"id": str(check.pk) if check else ""})


@login_required
@require_POST
def decide_correction(
    request: HttpRequest, correction_id, verdict: str
) -> JsonResponse:
    """Accept moves the line as a person would; Dismiss puts it away."""
    from core.assistant import SpeakerCorrection

    correction = get_object_or_404(
        SpeakerCorrection.objects.select_related("transcript", "segment"),
        pk=correction_id,
        state=SpeakerCorrection.PENDING,
    )
    recording = _recording(request, correction.transcript.recording_id)
    if recording is None:
        return JsonResponse({"error": "no such recording"}, status=404)
    if verdict not in ("accept", "dismiss"):
        return JsonResponse({"error": "accept or dismiss"}, status=400)
    from core.viewer import being_replaced, last_change_line

    if being_replaced(recording):
        return JsonResponse({"error": "This transcript is being replaced."}, status=409)
    cases.used(recording, by=request.user)
    changed = 0
    if verdict == "accept":
        changed = speaker_check.accept(correction, by=request.user, request=request)
    else:
        speaker_check.dismiss(correction, by=request.user, request=request)
    return JsonResponse(
        {
            "ok": True,
            "changed": changed,
            "stale": verdict == "accept" and changed == 0,
            "undo": last_change_line(correction.transcript),
        }
    )


@login_required
@require_POST
def decide_handover(
    request: HttpRequest, handover_id: int, verdict: str
) -> JsonResponse:
    """A Hand-over's Yes or No (ADR 0021): Yes splits the label at the time
    into a new Speaker, with Undo; No puts the finding away."""
    from core.assistant import Handover
    from core.viewer import being_replaced, last_change_line

    handover = get_object_or_404(
        Handover.objects.select_related("transcript"),
        pk=handover_id,
        state=Handover.PENDING,
    )
    recording = _recording(request, handover.transcript.recording_id)
    if recording is None:
        return JsonResponse({"error": "no such recording"}, status=404)
    if verdict not in ("accept", "dismiss"):
        return JsonResponse({"error": "accept or dismiss"}, status=400)
    if being_replaced(recording):
        return JsonResponse({"error": "This transcript is being replaced."}, status=409)
    cases.used(recording, by=request.user)
    made = ""
    if verdict == "accept":
        # Into whom (v1.142.0): a speaker or person the picker gave, or a
        # new Speaker when nothing was picked.
        try:
            into = str((json.loads(request.body or b"{}") or {}).get("into") or "")
        except ValueError:
            into = ""
        made = speaker_check.accept_handover(
            handover, by=request.user, request=request, into=into[:60]
        )
    else:
        speaker_check.dismiss_handover(handover, by=request.user, request=request)
    return JsonResponse(
        {
            "ok": True,
            "made": made,
            "stale": verdict == "accept" and not made,
            "undo": last_change_line(handover.transcript),
        }
    )


@login_required
@require_POST
def accept_corrections(request: HttpRequest, recording_id) -> JsonResponse:
    """Accept every voice-backed stretch (v1.128.0): the pending corrections
    the voice step itself heard the other Speaker on, each through the same
    move; the rest are decided card by card."""
    from core.assistant import SpeakerCorrection
    from core.viewer import being_replaced, last_change_line

    recording = _recording(request, recording_id)
    if recording is None:
        return JsonResponse({"error": "no such recording"}, status=404)
    transcript = getattr(recording, "transcript", None)
    if transcript is None:
        return JsonResponse({"error": "there is no transcript yet"}, status=409)
    if being_replaced(recording):
        return JsonResponse({"error": "This transcript is being replaced."}, status=409)
    cases.used(recording, by=request.user)
    changed = 0
    for one in list(
        transcript.corrections.filter(
            state=SpeakerCorrection.PENDING, voice=SpeakerCorrection.VOICE_AGREES
        ).select_related("segment")
    ):
        # Many by one press: none of them is a Checked line (v1.284.0).
        changed += speaker_check.accept(
            one, by=request.user, request=request, alone=False
        )
    return JsonResponse(
        {"ok": True, "changed": changed, "undo": last_change_line(transcript)}
    )


@login_required
@require_POST
def decide_corrections(
    request: HttpRequest, recording_id, verdict: str
) -> JsonResponse:
    """A card's worth at once (v1.128.0): Accept the stretch, or Not the
    same and Dismiss, over the corrections the card names, each through
    the same move or the same dismissal."""
    from core.assistant import SpeakerCorrection
    from core.viewer import being_replaced, last_change_line

    recording = _recording(request, recording_id)
    if recording is None:
        return JsonResponse({"error": "no such recording"}, status=404)
    transcript = getattr(recording, "transcript", None)
    if transcript is None:
        return JsonResponse({"error": "there is no transcript yet"}, status=409)
    if verdict not in ("accept", "dismiss"):
        return JsonResponse({"error": "accept or dismiss"}, status=400)
    if being_replaced(recording):
        return JsonResponse({"error": "This transcript is being replaced."}, status=409)
    import uuid

    ids = []
    for one in request.POST.get("ids", "").split(","):
        try:
            ids.append(uuid.UUID(one.strip()))
        except ValueError:
            continue
    rows = list(
        transcript.corrections.filter(
            state=SpeakerCorrection.PENDING, pk__in=ids[:500]
        ).select_related("segment")
    )
    if not rows:
        return JsonResponse({"error": "nothing left to decide"}, status=409)
    cases.used(recording, by=request.user)
    changed = 0
    for one in rows:
        if verdict == "accept":
            changed += speaker_check.accept(
                one, by=request.user, request=request, alone=len(rows) == 1
            )
        else:
            speaker_check.dismiss(one, by=request.user, request=request)
    return JsonResponse(
        {
            "ok": True,
            "changed": changed,
            "decided": len(rows),
            "undo": last_change_line(transcript),
        }
    )


# Exports ------------------------------------------------------------------------------


@login_required
def export_summary(request: HttpRequest, summary_id) -> HttpResponse:
    summary = get_object_or_404(Summary, pk=summary_id)
    recording = _recording(request, summary.recording_id)
    if recording is None or summary.state != assistant.DONE:
        return HttpResponse(status=404)
    exports.record_export(request, recording, "summary")
    return _docx(
        exports.summary_word(summary, request.user.username),
        exports.summary_name(summary),
    )


@login_required
def export_chat(request: HttpRequest, chat_id) -> HttpResponse:
    chat = get_object_or_404(Chat, pk=chat_id)
    recording = _recording(request, chat.recording_id)
    if recording is None:
        return HttpResponse(status=404)
    exports.record_export(request, recording, "chat")
    return _docx(
        exports.chat_word(chat, request.user.username), exports.chat_name(chat)
    )


def _docx(content: bytes, name: str) -> HttpResponse:
    answer = HttpResponse(
        content,
        content_type=(
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        ),
    )
    answer["Content-Disposition"] = f'attachment; filename="{name}"'
    return answer

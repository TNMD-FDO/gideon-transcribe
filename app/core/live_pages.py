"""The Record page and its calls (Phase 3, Live recording).

One page in three states: before (the case, the type, the title, the
language), during (the clock, the meter, Pause and Stop), and after (the
queue line until the Transcript is there). The browser records and uploads;
these views make the Recording, remember the upload, write down how it
ended, and answer where it stands.
"""

from __future__ import annotations

import json

from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from core import cases, home, live, mail, settings_store
from core.cases import Case
from core.recordings import Recording

LANGUAGES = [("", "Automatic"), ("es", "Spanish"), ("en", "English")]


def _on_or_404() -> None:
    if not live.on():
        raise Http404("Live recording is off")


def _their_live_recording(request, recording_id) -> Recording:
    """The Live recording this person is making; nobody else's, and no upload's."""
    recording = get_object_or_404(Recording, pk=recording_id, user=request.user)
    if not recording.is_live:
        raise Http404("not a live recording")
    return recording


def _body(request) -> dict:
    try:
        return json.loads(request.body or b"{}")
    except json.JSONDecodeError:
        return {}


@login_required
def record(request: HttpRequest) -> HttpResponse:
    """The New recording page: one question, then Record.

    From a Case page (`?case=`) the Case is preset and the recording lands in
    it; from Record now there is no Case and the recording is kept on its
    own. Either way the three styles are the same presets.
    """
    _on_or_404()
    from core import dictation

    asked = request.GET.get("case", "")
    case = None
    if asked:
        case = cases.cases_for(request.user).filter(pk=asked).first()
        if case is None:
            raise Http404("not a case this person may record into")
    elif not dictation.on():
        # Without Record now, a recording needs a Case to land in.
        raise Http404("choose a case to record into")
    # Default Dictation preferences (v1.265.0): the person's own, for a
    # recording from Record now; a case's door opens as it always has.
    prefs = dictation.preferences(request.user) if case is None else None
    return render(
        request,
        "record.html",
        {
            "page": "cases" if case is not None else "record",
            "here_case": home.here_case_for(request.user, case),
            "chosen_case": str(case.pk) if case is not None else "",
            "case_name": case.name if case is not None else "",
            "styles": list(live.STYLES.items()),
            "prefs": prefs,
            # The kind, chosen before Record (v1.295.0): what the office
            # offers for a meeting and for a dictation. Empty while the
            # assistant's summaries are off, and the question is not asked.
            "kinds_meeting": live.kinds("meeting"),
            "kinds_dictation": live.kinds("dictation"),
            # "Save it in folder" (v1.266.0): the person's own Folders, and
            # the days Recorded here is kept, said beside them so nobody
            # takes a Folder for a way to keep a recording longer.
            "folders": (list(dictation.folders(request.user)) if case is None else []),
            "keep_days": dictation.keep_days(),
            "start_style": (prefs or {}).get("style") or next(iter(live.STYLES)),
            "types": cases.recording_types(),
            "languages": LANGUAGES,
            "longest_seconds": live.longest_seconds(),
            # "Automatically write and include the memo" (v1.263.0): offered
            # where Write the memo is, greyed with the reason when the office
            # has the assistant's summaries off.
            "memo_offered": dictation.memo_offered(),
            # "Then send it to" (v1.264.0): the colleagues who may be sent a
            # recording, as the Send to box lists them, and what the mail
            # will carry, so the words read before Record are true.
            "colleagues": (
                [
                    {
                        "username": one.username,
                        "label": (
                            one.shown_name
                            if one.shown_name == one.username
                            else f"{one.shown_name} ({one.username})"
                        ),
                    }
                    for one in dictation.colleagues(request.user)
                ]
                if case is None
                else []
            ),
            "mail_on": mail.configured(),
            "by_email": dictation.by_email(),
            "attach_mb": int(settings_store.get("attachment_most_mb") or 20),
        },
    )


@login_required
@require_POST
def preferences(request: HttpRequest) -> JsonResponse:
    """Save the person's own Default Dictation preferences (v1.265.0)."""
    _on_or_404()
    from core import dictation

    if not dictation.on():
        raise Http404("Record now is off")
    wanted = _body(request)
    typed = str(wanted.get("send_to") or "").strip()
    try:
        if wanted.get("send") and not typed:
            raise dictation.Refused(
                "Type the colleague to send it to, or untick Then send it to."
            )
        dictation.save_preferences(
            request.user,
            style=str(wanted.get("style") or ""),
            memo=bool(wanted.get("memo")),
            send_to=typed if wanted.get("send") else "",
            folder=str(wanted.get("folder") or ""),
            kind=str(wanted.get("kind") or ""),
            request=request,
        )
    except dictation.Refused as why:
        return JsonResponse({"ok": False, "why": str(why)}, status=400)
    return JsonResponse({"ok": True})


@login_required
@require_POST
def colleague(request: HttpRequest) -> JsonResponse:
    """The colleague typed beside "Then send it to", checked before the
    microphone is asked for (v1.264.0): one person, or why not, in the Send
    to box's own words."""
    _on_or_404()
    from core import dictation

    if not dictation.on():
        raise Http404("Record now is off")
    try:
        person = dictation.find_colleague(
            request.user, str(_body(request).get("who") or "")
        )
    except dictation.Refused as why:
        return JsonResponse({"ok": False, "why": str(why)}, status=400)
    return JsonResponse(
        {"ok": True, "username": person.username, "name": person.shown_name}
    )


@login_required
@require_POST
def start(request: HttpRequest) -> JsonResponse:
    """Record pressed: the Recording is made, and the browser may upload into it."""
    _on_or_404()
    wanted = _body(request)
    is_dictation = bool(wanted.get("dictation"))
    if is_dictation:
        from core import dictation

        if not dictation.on():
            return JsonResponse({"ok": False, "why": "Dictation is off."}, status=400)
    case = Case.objects.filter(
        pk=wanted.get("case") or None, deleted_on__isnull=True
    ).first()
    if case is None and not is_dictation:
        return JsonResponse(
            {"ok": False, "why": "Choose a case to record into."}, status=400
        )
    # The kind (v1.295.0), settled first: a recording with none chosen is
    # never made.
    style = str(wanted.get("style") or "")
    if style not in live.STYLES and is_dictation and case is None:
        style = "dictation"
    try:
        kind, transcript_only = live.settle_kind(style, wanted.get("kind"))
    except live.Refused as why:
        return JsonResponse({"ok": False, "why": str(why)}, status=400)
    # "Then send it to": the colleague is settled before anything is
    # recorded, so a name that cannot be sent to never costs a recording.
    send_to = None
    typed = str(wanted.get("send_to") or "").strip()
    if typed and is_dictation and case is None:
        from core import dictation

        try:
            send_to = dictation.find_colleague(request.user, typed)
        except dictation.Refused as why:
            return JsonResponse({"ok": False, "why": str(why)}, status=400)
    # "Save it in folder": the person's own Folder, settled the same way.
    folder = None
    if wanted.get("folder") and is_dictation and case is None:
        from core import dictation

        try:
            folder = dictation.folder_of(request.user, wanted.get("folder"))
        except dictation.Refused as why:
            return JsonResponse({"ok": False, "why": str(why)}, status=400)
    try:
        recording = live.start(
            request.user,
            case,
            recording_type=str(wanted.get("recording_type") or ""),
            title=str(wanted.get("title") or ""),
            language=str(wanted.get("language") or ""),
            translate=bool(wanted.get("translate")),
            browser=request.headers.get("User-Agent", "")[:120],
            with_computer=bool(wanted.get("with_computer")),
            dictation=is_dictation,
            style=str(wanted.get("style") or ""),
            diarize=(bool(wanted.get("diarize")) if "diarize" in wanted else None),
            memo=bool(wanted.get("memo")),
            send_to=send_to,
            folder=folder,
            kind=kind,
            transcript_only=transcript_only,
            request=request,
        )
    except live.Refused as why:
        return JsonResponse({"ok": False, "why": str(why)}, status=400)
    return JsonResponse(
        {
            "ok": True,
            "id": str(recording.pk),
            "title": recording.title,
            "filename": recording.original_filename,
            "case": (
                reverse("case", args=[case.pk])
                if case is not None
                else reverse("recordings")
            ),
            "longest_seconds": live.longest_seconds(),
            "send_to": send_to.shown_name if send_to is not None else "",
        }
    )


@login_required
@require_POST
def note_upload(request: HttpRequest, recording_id) -> JsonResponse:
    """The sidecar upload the pieces go into, so an early end can take them."""
    recording = _their_live_recording(request, recording_id)
    if not live.note_upload(recording, str(_body(request).get("tus") or "")):
        return JsonResponse({"ok": False, "why": "That is not an upload."}, status=400)
    return JsonResponse({"ok": True})


@login_required
@require_POST
def stretch(request: HttpRequest, recording_id) -> JsonResponse:
    """A stretch of the recording has closed at `end` seconds of recorded
    time, and its pieces have reached the server: cut it and send it (Phase
    3, step five). A stretch too short to close runs on, and says so."""
    recording = _their_live_recording(request, recording_id)
    try:
        end = float(_body(request).get("end") or 0)
    except (TypeError, ValueError):
        return JsonResponse({"ok": False, "error": "end?"}, status=400)
    closed = live.stretch_closed(recording, end, request=request)
    return JsonResponse({"ok": True, "closed": closed is not None, "stretch": closed})


@login_required
@require_POST
def ended(request: HttpRequest, recording_id) -> JsonResponse:
    """The recording ended: by Stop, the limit, or the page closing (a beacon).

    A beacon arrives as a form, with the CSRF token in it, because a beacon
    carries no headers of its own; Stop arrives as JSON.
    """
    recording = _their_live_recording(request, recording_id)
    if request.content_type and "json" in request.content_type:
        told = _body(request)
        pauses = told.get("pauses") or []
    else:
        told = request.POST
        try:
            pauses = json.loads(told.get("pauses") or "[]")
        except json.JSONDecodeError:
            pauses = []
    from core import numbers

    seconds = (
        numbers.finite(told.get("seconds") or 0, least=0.0, most=numbers.A_DAY_AND_MORE)
        or None
    )
    computer_ended_at = numbers.finite(
        told.get("computer_ended_at"), least=0.0, most=numbers.A_DAY_AND_MORE
    )
    taps = _list_of(told, "taps")
    marks = _list_of(told, "marks")
    # "Stop, do not send" (v1.264.0): this one stays with the person.
    if str(told.get("hold") or "").lower() in ("1", "true"):
        from core import dictation

        dictation.hold(recording)
    live.ended(
        recording,
        how=str(told.get("how") or "closed"),
        pauses=pauses if isinstance(pauses, list) else [],
        seconds=seconds,
        computer_ended_at=computer_ended_at,
        taps=taps,
        marks=marks,
        request=request,
    )
    return JsonResponse({"ok": True})


def _list_of(told, key: str) -> list:
    """A list from a JSON body, or from a form field holding JSON (a beacon)."""
    value = told.get(key)
    if isinstance(value, str):
        try:
            value = json.loads(value or "[]")
        except json.JSONDecodeError:
            value = []
    return value if isinstance(value, list) else []


@login_required
def people(request: HttpRequest) -> JsonResponse:
    """The chosen Case's People, for the Record page's buttons."""
    _on_or_404()
    case = Case.objects.filter(
        pk=request.GET.get("case") or None, deleted_on__isnull=True
    ).first()
    if case is None or not (case.member(request.user) or request.user.is_admin):
        return JsonResponse({"people": []})
    return JsonResponse({"people": live.people_expected(case)})


@login_required
def state(request: HttpRequest, recording_id) -> JsonResponse:
    """Where the recording stands, for the page's after state and the Case row."""
    recording = _their_live_recording(request, recording_id)
    told = live.line_for(recording)
    told["viewer"] = (
        reverse("viewer", args=[recording.pk]) if told["state"] == "ready" else ""
    )
    told["case"] = (
        reverse("case", args=[recording.case_id])
        if recording.case_id
        else (reverse("recordings") if recording.is_dictation else "")
    )
    return JsonResponse(told)

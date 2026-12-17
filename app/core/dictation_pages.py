"""Recorded here on My recordings, and its calls (Phase 3, Dictation and the styles).

One tab, one door: everything the person recorded from it (dictations,
meetings in the room, calls on the computer), newest first, with what
colleagues have sent them under "Sent to you"; New recording; and, on each
row, Open, the memo or summary, Send to, Add to a case, Delete.
"""

from __future__ import annotations

import json

from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from core import cases, dictation, expectation, exports, live, media_access, retention
from core.dictation import DictationShare
from core.recordings import Recording


def _on_or_404() -> None:
    if not dictation.on():
        raise Http404("Dictation is off")


def _my_dictation(request, recording_id) -> Recording:
    recording = get_object_or_404(Recording, pk=recording_id, is_dictation=True)
    if recording.user_id != request.user.pk:
        raise Http404("not this person's dictation")
    return recording


def _body(request) -> dict:
    try:
        return json.loads(request.body or b"{}")
    except json.JSONDecodeError:
        return {}


def _memo_state(recording) -> tuple[str, str]:
    """The Memo's state word and its id: none, queued, running, done, failed."""
    from core import assistant

    memo = dictation.memo_of(recording)
    if memo is None:
        return "none", ""
    if memo.state == assistant.QUEUED:
        return "queued", str(memo.pk)
    if memo.state == assistant.RUNNING:
        return "running", str(memo.pk)
    if memo.state == assistant.FAILED:
        return "failed", str(memo.pk)
    return ("done" if memo.text else "failed"), str(memo.pk)


def _memo_expectation(recording) -> dict:
    """The Memo's time expectation while it is written (v1.95.0)."""
    memo = dictation.memo_of(recording)
    if memo is None:
        return {}
    return expectation.json_of(memo.expectation, memo.state, "dictation")


def _style_name(recording: Recording) -> str:
    key = (recording.live or {}).get("style") or "dictation"
    return live.STYLES.get(key, live.STYLES["dictation"])["name"]


def _row(recording: Recording, viewer, mine: bool) -> dict:
    line = (
        live.line_for(recording)
        if recording.is_live
        else {"state": "ready", "says": ""}
    )
    memo_state, memo_id = _memo_state(recording)
    left = dictation.days_left(recording) if not recording.case_id else None
    playback = recording.playback_path() if recording.playback_ready else None
    return {
        "recording": recording,
        "line": line,
        "ready": hasattr(recording, "transcript"),
        # Play, to check it is the right recording before sending it on.
        "media_url": (
            f"{media_access.media_root(recording)}/{playback.name}" if playback else ""
        ),
        "length": exports.clock(recording.duration_seconds or 0),
        "memo_state": memo_state,
        "memo_id": memo_id,
        # Written, but it stops early (v1.294.0): the row says so, since
        # the way out is on the memo itself.
        "memo_cut": memo_state == "done"
        and bool(getattr(dictation.memo_of(recording), "cut_short", False)),
        "sent_to": list(recording.dictation_shares.select_related("person"))
        if mine
        else [],
        "days_left": left,
        "warned": left is not None and retention.is_warned(left),
        "deletes_line": (
            retention.deletes_line(left).replace("unless used", "unless opened")
            if left is not None
            else ""
        ),
        "in_case": recording.case.name if recording.case_id else "",
        "folder_id": recording.sort_folder_id,
        "mine": mine,
        "style": _style_name(recording),
        "product": dictation.product_of(recording),
        # "Then send it to" (v1.264.0): waiting to go, or why it did not.
        "sending": dictation.sending(recording) if mine else None,
        # "Automatically write and include the memo" (v1.263.0): the tick
        # the recording was made with, and whether the one memo or summary
        # it has came from it.
        "memo_wanted": recording.memo_wanted,
        "memo_automatic": (
            dictation.written_automatically(recording)
            if recording.memo_wanted and memo_state != "none"
            else False
        ),
    }


def tab_context(request) -> dict:
    """What "Recorded here" on the My recordings page needs.

    The list is what the person recorded and keeps in no case; what they
    recorded and then added to a case is listed with the case, and counted in
    one line under the list that opens them (v1.258.0: until then a recording
    added to a case stayed in the list as well, and so was in two places).
    """
    rows = [_row(one, request.user, True) for one in dictation.mine(request.user)]
    mine = [row for row in rows if not row["recording"].case_id]
    in_a_case = [row for row in rows if row["recording"].case_id]
    if in_a_case:
        # A link to the case only where the person may still open it.
        theirs = set(cases.cases_for(request.user).values_list("pk", flat=True))
        for row in in_a_case:
            case_id = row["recording"].case_id
            row["case_url"] = (
                reverse("case", args=[case_id]) if case_id in theirs else ""
            )
    # Folders (v1.266.0): the person's own, each a heading over its
    # recordings; one pressed in the row over the list shows that one alone.
    # Somebody with no Folder sees the list as it always was.
    own = list(dictation.folders(request.user))
    showing = request.GET.get("folder", "")
    if showing != "none" and showing not in {str(one.pk) for one in own}:
        showing = ""
    groups = []
    if own:
        for folder in own:
            groups.append(
                {
                    "key": str(folder.pk),
                    "name": folder.name,
                    "folder": folder,
                    "rows": [row for row in mine if row["folder_id"] == folder.pk],
                }
            )
        theirs_ids = {one.pk for one in own}
        loose = [row for row in mine if row["folder_id"] not in theirs_ids]
        if loose or showing == "none":
            groups.append(
                {"key": "none", "name": "In no folder", "folder": None, "rows": loose}
            )
        if showing:
            groups = [group for group in groups if group["key"] == showing]
    elif mine:
        groups = [{"key": "", "name": "", "folder": None, "rows": mine}]
    new_id = request.GET.get("new", "")
    received = [
        {**_row(share.recording, request.user, False), "share": share}
        for share in dictation.sent_to(request.user)
        if cases.reachable(share.recording)
    ]
    just_made = next((row for row in rows if str(row["recording"].pk) == new_id), None)
    return {
        "mine": mine,
        "groups": groups,
        "folders": own,
        "showing": showing,
        "keep_days": dictation.keep_days(),
        "in_a_case": in_a_case,
        "received": received,
        # What the line over the one just made says: what is still to come
        # by itself, and what is left for the person to do.
        "new_line": _just_recorded(just_made) if just_made else "",
        # The recording just made, marked on top so the person finds it; one
        # made straight into a case opens the line that lists it.
        "new_id": new_id,
        "new_in_a_case": any(str(row["recording"].pk) == new_id for row in in_a_case),
        "by_email": dictation.by_email(),
        "send_words": (
            dictation.SEND_WORDS_WITH_FILE
            if dictation.by_email()
            else dictation.SEND_WORDS
        ),
    }


def _just_recorded(row: dict) -> str:
    """The line over a recording just made (v1.263.0, v1.264.0)."""
    product = row["product"]
    standing = row["sending"]
    gone = [share for share in row["sent_to"] if share.automatic]
    if standing and standing["state"] == "not_sent":
        return f"Recorded, but not sent to {standing['name']}. {standing['why']}"
    if standing:
        if row["memo_wanted"]:
            what = f"The {product} is written automatically and then sent"
        else:
            what = "It is sent"
        return (
            f"Recorded. {what} to {standing['name']}, {standing['why']}. There is "
            "nothing more to press; Do not send is beside their name."
        )
    if gone:
        return (
            f"Recorded and sent to {gone[0].person.shown_name}. Take back is "
            "beside their name."
        )
    if row["memo_wanted"]:
        return (
            f"Recorded. The {product} is written automatically and will be here "
            "when it is ready. Press play to check it is the right recording, "
            "then Send to a colleague."
        )
    return (
        "Recorded. Press play to check it is the right one, then Write the memo "
        "or summary and Send to a colleague."
    )


@login_required
def record_tab(request: HttpRequest) -> HttpResponse:
    """The Record tab's old address: My recordings now, with Recorded here on it."""
    from django.shortcuts import redirect

    new = request.GET.get("new", "")
    return redirect(reverse("recordings") + (f"?new={new}" if new else ""))


@login_required
def dictate(request: HttpRequest) -> HttpResponse:
    """The old address of the Dictate page: the New recording page now."""
    from django.shortcuts import redirect

    return redirect(reverse("record-new"))


@login_required
def dictations(request: HttpRequest) -> HttpResponse:
    """The old address of the Dictations page: My recordings now."""
    from django.shortcuts import redirect

    return redirect(reverse("recordings"))


@login_required
def state(request: HttpRequest, recording_id) -> JsonResponse:
    """Where a Dictation and its Memo stand, for the page's rows."""
    _on_or_404()
    recording = get_object_or_404(Recording, pk=recording_id, is_dictation=True)
    if not cases.standing(recording, request.user):
        raise Http404("not this person's dictation")
    line = (
        live.line_for(recording)
        if recording.is_live
        else {"state": "ready", "says": ""}
    )
    memo_state, memo_id = _memo_state(recording)
    return JsonResponse(
        {
            **line,
            "memo": memo_state,
            "memo_id": memo_id,
            # Whether it is still waiting to go by itself (v1.264.0).
            "sending": (dictation.sending(recording) or {}).get("state", ""),
            "memo_expectation": _memo_expectation(recording),
            "viewer": reverse("viewer", args=[recording.pk]),
        }
    )


@login_required
@require_POST
def memo(request: HttpRequest, recording_id) -> JsonResponse:
    """Write the memo: one click."""
    _on_or_404()
    recording = _my_dictation(request, recording_id)
    try:
        summary = dictation.write_memo(recording, request.user, request=request)
    except dictation.Refused as why:
        return JsonResponse({"ok": False, "why": str(why)}, status=400)
    return JsonResponse({"ok": True, "memo_id": str(summary.pk)})


@login_required
def who(request: HttpRequest, recording_id) -> JsonResponse:
    _on_or_404()
    recording = _my_dictation(request, recording_id)
    return JsonResponse(
        {
            "people": [
                {"username": one.username, "name": one.shown_name}
                for one in dictation.candidates(recording)
            ]
        }
    )


@login_required
@require_POST
def send(request: HttpRequest, recording_id) -> JsonResponse:
    _on_or_404()
    recording = _my_dictation(request, recording_id)
    try:
        person = dictation.find(recording, str(_body(request).get("who") or ""))
        share = dictation.send(recording, person, request.user, request=request)
    except dictation.Refused as why:
        return JsonResponse({"ok": False, "why": str(why)}, status=400)
    return JsonResponse(
        {
            "ok": True,
            "share": {
                "id": share.pk,
                "name": person.shown_name,
                "attached": share.attached,
                "sent_on": timezone.localtime(share.sent_on).strftime("%d %b %Y"),
            },
        }
    )


@login_required
@require_POST
def hold(request: HttpRequest, recording_id) -> JsonResponse:
    """Do not send it after all, or the person has seen that it was not sent
    (v1.264.0): nothing more is sent by itself for this recording."""
    _on_or_404()
    recording = _my_dictation(request, recording_id)
    dictation.hold(recording)
    return JsonResponse({"ok": True})


# Folders (v1.266.0): a person's own, for sorting what is under Recorded
# here. Each answer is the Folder as it now stands, or why not.


def _my_folder(request, folder_id):
    return get_object_or_404(dictation.RecordingFolder, pk=folder_id, user=request.user)


@login_required
@require_POST
def folder_new(request: HttpRequest) -> JsonResponse:
    _on_or_404()
    try:
        folder = dictation.make_folder(
            request.user, str(_body(request).get("name") or ""), request=request
        )
    except dictation.Refused as why:
        return JsonResponse({"ok": False, "why": str(why)}, status=400)
    return JsonResponse({"ok": True, "id": str(folder.pk), "name": folder.name})


@login_required
@require_POST
def folder_rename(request: HttpRequest, folder_id: int) -> JsonResponse:
    _on_or_404()
    folder = _my_folder(request, folder_id)
    try:
        dictation.rename_folder(
            folder, str(_body(request).get("name") or ""), request=request
        )
    except dictation.Refused as why:
        return JsonResponse({"ok": False, "why": str(why)}, status=400)
    return JsonResponse({"ok": True, "id": str(folder.pk), "name": folder.name})


@login_required
@require_POST
def folder_remove(request: HttpRequest, folder_id: int) -> JsonResponse:
    """Remove a Folder. Nothing is deleted: its recordings go to no folder."""
    _on_or_404()
    held = dictation.remove_folder(_my_folder(request, folder_id), request=request)
    return JsonResponse({"ok": True, "recordings": held})


@login_required
@require_POST
def folder_put(request: HttpRequest, recording_id) -> JsonResponse:
    """Move one recording of the person's own to a Folder, or to none."""
    _on_or_404()
    recording = _my_dictation(request, recording_id)
    try:
        folder = dictation.folder_of(request.user, _body(request).get("folder"))
        dictation.put_in_folder(recording, folder)
    except dictation.Refused as why:
        return JsonResponse({"ok": False, "why": str(why)}, status=400)
    return JsonResponse(
        {"ok": True, "folder": folder.name if folder is not None else ""}
    )


@login_required
@require_POST
def take_back(request: HttpRequest, recording_id) -> JsonResponse:
    _on_or_404()
    recording = _my_dictation(request, recording_id)
    share = get_object_or_404(
        DictationShare,
        pk=request.POST.get("share") or _body(request).get("share"),
        recording=recording,
    )
    dictation.take_back(share, request.user, request=request)
    return JsonResponse({"ok": True})

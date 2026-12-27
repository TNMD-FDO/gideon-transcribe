"""The Endpoint's address, and the Endpoints page of the Panel (Phase 13
chapter 17; the drawing docs/spec/mockups/phase-1-panel-endpoints.html).

Two things live here. The call itself, `POST /v1/audio/transcriptions`,
which a Service makes with its key and no session: it is answered with the
words in the one call, or refused with a short code and one plain sentence
as JSON, never a page. And the page an Admin sees and controls it from.
"""

from __future__ import annotations

import contextlib
import logging
import time
import uuid

from django.core.exceptions import RequestDataTooBig, TooManyFieldsSent
from django.core.files.uploadhandler import FileUploadHandler, StopUpload
from django.http import (
    Http404,
    HttpRequest,
    HttpResponse,
    JsonResponse,
    UnreadablePostError,
)
from django.http.multipartparser import MultiPartParserError
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from core import endpoints, settings_store
from core.endpoints import EndpointCall, Service
from core.panel import _tell, admins_only, furniture

log = logging.getLogger("transcribe.endpoints")

MB = 1024 * 1024
# What a form carries beside its file: the boundary lines and the few fields.
FORM_ALLOWANCE = 64 * 1024
# The record of calls, a page at a time.
CALLS_A_PAGE = 200


# The call ------------------------------------------------------------------------


class _ToScratch(FileUploadHandler):
    """The call's one file, written to the scratch folder as it arrives and
    never held in memory. It is named by the app, not by the caller, and it
    stops at the largest file allowed."""

    def __init__(self, request, most_bytes: int) -> None:
        super().__init__(request)
        self.most_bytes = most_bytes
        self.path = None
        self.size = 0
        self.too_large = False
        self._handle = None
        self._taking = False

    def new_file(self, field_name, *args, **kwargs):
        super().new_file(field_name, *args, **kwargs)
        self._taking = field_name == "file" and self.path is None
        if self._taking:
            self.path = endpoints.scratch() / f"{uuid.uuid4().hex}.upload"
            self._handle = self.path.open("wb")

    def receive_data_chunk(self, raw_data, start):
        if not self._taking:
            # Any other file a caller sends is read past and kept nowhere.
            return None
        self.size += len(raw_data)
        if self.size > self.most_bytes:
            self.too_large = True
            self._close()
            raise StopUpload(connection_reset=False)
        self._handle.write(raw_data)
        return None

    def file_complete(self, file_size):
        self._close()
        return None

    def upload_interrupted(self):
        self._close()

    def _close(self) -> None:
        if self._handle is not None:
            self._handle.close()
            self._handle = None


class _Refuse(Exception):
    def __init__(self, code: str, message: str = "", retry=None, over=None):
        super().__init__(code)
        self.code = code
        self.message = message
        self.retry = retry
        self.over = over


def _key_of(request: HttpRequest) -> str:
    """The key a call carries as `Authorization: Bearer`, or nothing. A
    cookie is never looked at: a signed-in person's session is no key."""
    given = request.headers.get("Authorization", "")
    scheme, _, key = given.partition(" ")
    return key.strip() if scheme.lower() == "bearer" else ""


def _refusal(code: str, message: str = "", retry=None) -> JsonResponse:
    status, sentence = endpoints.REFUSALS[code]
    response = JsonResponse(
        {"error": {"code": code, "message": message or sentence}}, status=status
    )
    if retry:
        response["Retry-After"] = str(int(retry))
    return response


@csrf_exempt
def transcriptions(request: HttpRequest) -> HttpResponse:
    """One Endpoint call. The checks run cheapest first, and the sound is
    read only once every one of them has passed."""
    from core import maintenance, signin

    arrived = time.monotonic()
    if request.method != "POST":
        response = JsonResponse(
            {"error": {"code": "post_only", "message": "Send the sound with POST."}},
            status=405,
        )
        response["Allow"] = "POST"
        return response

    machine = signin.address_of(request)
    key = _key_of(request)
    service = endpoints.service_for(key) if key else None
    # What the call's line will say, filled in as the call goes on.
    said: dict = {"model": "", "sound": None, "size": None}
    place = None
    handler = None
    wav = None

    try:
        if not endpoints.on():
            raise _Refuse("endpoint_off")
        if maintenance.open_now() is not None:
            raise _Refuse("maintenance", retry=300)
        if not endpoints.lane_installed():
            raise _Refuse("not_available")
        if not key:
            raise _Refuse("no_key")
        if service is None:
            raise _Refuse("wrong_key")
        if service.paused:
            raise _Refuse("service_paused")
        if not endpoints.may_call_from(service, machine):
            raise _Refuse("wrong_place")
        wait = endpoints.wait_for_the_minute(service)
        if wait is not None:
            raise _Refuse(
                "too_many",
                f"This service is over its {service.per_minute} calls a minute. "
                f"Try again in {wait} second{'' if wait == 1 else 's'}.",
                retry=wait,
            )
        largest = endpoints.largest_mb(service)
        too_large = _Refuse(
            "too_large",
            f"The file is larger than {largest} MB, the largest allowed.",
            over=largest,
        )
        try:
            declared = int(request.headers.get("Content-Length") or 0)
        except ValueError:
            declared = 0
        if declared > largest * MB + FORM_ALLOWANCE:
            raise too_large

        place = endpoints.take_a_place()
        if place is None:
            raise _Refuse(
                "busy",
                "The app is answering as many calls as it may. Try again in a "
                "few seconds.",
                retry=endpoints.BUSY_RETRY,
            )

        # Only now is the sound read.
        handler = _ToScratch(request, largest * MB)
        request.upload_handlers = [handler]
        try:
            fields = request.POST
        except RequestDataTooBig:
            raise too_large from None
        except (MultiPartParserError, TooManyFieldsSent, UnreadablePostError):
            raise _Refuse("not_sound") from None
        if handler.too_large:
            raise too_large
        if handler.path is None or not handler.size:
            raise _Refuse(
                "not_sound",
                "The call carried no sound. Send it as the field called file, "
                "in a multipart form.",
            )
        said["size"] = handler.size

        model = (fields.get("model") or "").strip() or endpoints.MODELS[0]
        if model not in endpoints.MODELS:
            raise _Refuse("wrong_model")
        said["model"] = model
        language = (fields.get("language") or "").strip().lower()
        if language and language not in endpoints.LANGUAGES:
            raise _Refuse("wrong_language")
        as_text = (fields.get("response_format") or "").strip().lower() == "text"
        vocabulary = endpoints.vocabulary_from(fields.get("prompt") or "")

        longest = endpoints.longest_minutes(service)
        wav = handler.path.with_suffix(".wav")
        try:
            seconds = endpoints.decode(handler.path, wav, longest * 60)
        except endpoints.NotSound:
            raise _Refuse("not_sound") from None
        except endpoints.NotAvailable:
            raise _Refuse("not_available", retry=endpoints.BUSY_RETRY) from None
        except endpoints.TooLong:
            raise _Refuse(
                "too_long",
                f"The sound is longer than {longest} minute"
                f"{'' if longest == 1 else 's'}, the longest allowed.",
                over=longest,
            ) from None
        said["sound"] = round(seconds, 2)

        if seconds <= 0:
            # An empty sound gives empty words, and the service is not asked.
            text = ""
        else:
            try:
                text = endpoints.transcribe(
                    wav,
                    model=model,
                    language=language,
                    vocabulary=vocabulary,
                    deadline=arrived + endpoints.give_up_seconds(),
                )
            except endpoints.Busy:
                raise _Refuse("busy", retry=endpoints.BUSY_RETRY) from None
            except endpoints.NotSound:
                raise _Refuse("not_sound") from None
            except endpoints.NotAvailable:
                raise _Refuse("not_available", retry=endpoints.BUSY_RETRY) from None
    except _Refuse as refused:
        _tidy(handler, wav, place)
        endpoints.note(
            service=service,
            machine=machine,
            how=refused.code,
            model=said["model"],
            sound=said["sound"],
            size=said["size"],
            over=refused.over,
        )
        return _refusal(refused.code, refused.message, refused.retry)
    except Exception:
        # Nothing of a call is left behind, whatever went wrong.
        _tidy(handler, wav, place)
        log.exception("an endpoint call could not be answered")
        endpoints.note(
            service=service,
            machine=machine,
            how="not_available",
            model=said["model"],
            sound=said["sound"],
            size=said["size"],
        )
        return _refusal("not_available")

    _tidy(handler, wav, place)
    endpoints.note(
        service=service,
        machine=machine,
        how=endpoints.ANSWERED,
        model=said["model"],
        sound=said["sound"],
        size=said["size"],
        took=round(time.monotonic() - arrived, 2),
    )
    if as_text:
        return HttpResponse(text, content_type="text/plain; charset=utf-8")
    return JsonResponse({"text": text})


def _tidy(handler, wav, place) -> None:
    """The call is over: its sound is deleted and its place given back."""
    if handler is not None:
        handler._close()
    for path in (getattr(handler, "path", None), wav):
        if path is not None:
            with contextlib.suppress(OSError):
                path.unlink(missing_ok=True)
    endpoints.give_back(place)


# The Endpoints page --------------------------------------------------------------


def _address(request: HttpRequest) -> str:
    """The address to give a Service: the one this Admin's own browser used
    to reach the app, with the call's path."""
    return request.build_absolute_uri(endpoints.PATH)


def _lane() -> dict:
    """Whether the Fast lane is there to write a call."""
    from core import whisperx

    installed = endpoints.lane_installed()
    return {
        "installed": installed,
        "ready": installed and whisperx.alive_lately(whisperx.FAST),
    }


def _page(request: HttpRequest, **more) -> HttpResponse:
    """The page, as it stands; `more` is what one press adds to it (a key
    to show once, a form to open again)."""
    lines = endpoints.lines()
    chosen = more.pop("service", None)
    if chosen is None and request.GET.get("service", "").isdigit():
        chosen = Service.objects.filter(pk=request.GET["service"]).first()
    showing = request.GET.get("calls", "")
    calls = None
    if showing and "key" not in more:
        record = EndpointCall.objects.all()
        if showing == "refused":
            record = record.exclude(how=endpoints.ANSWERED)
        total = record.count()
        pages = max(1, -(-total // CALLS_A_PAGE))
        try:
            page = max(1, min(pages, int(request.GET.get("page", "1") or 1)))
        except ValueError:
            page = 1
        first = (page - 1) * CALLS_A_PAGE
        calls = {
            "refused": showing == "refused",
            "query": "refused" if showing == "refused" else "1",
            "lines": [
                endpoints.line_of(one) for one in record[first : first + CALLS_A_PAGE]
            ],
            "total": total,
            "page": page,
            "pages": pages,
            "earlier": page + 1 if page < pages else 0,
            "later": page - 1 if page > 1 else 0,
        }
    adding = more.pop("adding", None)
    if adding is None and request.GET.get("add") and chosen is None:
        adding = {"per_minute": endpoints.PER_MINUTE}
    return render(
        request,
        "panel/endpoints.html",
        {
            **furniture(request, "panel-endpoints"),
            "on": endpoints.on(),
            "address": _address(request),
            "lane": _lane(),
            "limits": {key: settings_store.get(key) for key in endpoints.OFFICE_LIMITS},
            "limit_ranges": {
                key: settings_store.definition(key) for key in endpoints.OFFICE_LIMITS
            },
            "figures": endpoints.figures(),
            "lines": lines,
            "d": endpoints.details(chosen) if chosen is not None else None,
            "calls": calls,
            "adding": adding,
            "record_days": endpoints.RECORD_DAYS,
            **more,
        },
    )


def _service(pk) -> Service:
    service = Service.objects.filter(pk=pk).first()
    if service is None:
        raise Http404("No service by that number.")
    return service


def _back(service: Service | None = None) -> HttpResponse:
    where = reverse("panel-endpoints")
    return redirect(f"{where}?service={service.pk}" if service else where)


@admins_only
def page(request: HttpRequest) -> HttpResponse:
    """The Endpoints page. Opening it writes no audit row, as no Panel page
    does."""
    return _page(request)


@admins_only
def service_details(request: HttpRequest, pk: int) -> HttpResponse:
    """One Service's details alone, for the page's script to put in the pane
    without the list moving."""
    return render(
        request,
        "panel/endpoint-service.html",
        {"d": endpoints.details(_service(pk))},
    )


@admins_only
@require_POST
def switch(request: HttpRequest) -> HttpResponse:
    try:
        endpoints.turn(request.POST.get("on") == "1", request.user, request)
    except endpoints.Refused as why:
        _tell(request, str(why))
    return _back()


@admins_only
@require_POST
def limits(request: HttpRequest) -> HttpResponse:
    try:
        moved = endpoints.set_office_limits(request.POST, request.user, request)
    except endpoints.Refused as why:
        _tell(request, str(why))
    else:
        if moved:
            _tell(request, "The office's limits are set, from the next call.")
    return _back()


@admins_only
@require_POST
def add(request: HttpRequest) -> HttpResponse:
    """Add a service, then show its key: once, on the page that answers this
    press, and kept nowhere a second look could find it."""
    typed = {
        "name": request.POST.get("name", ""),
        "purpose": request.POST.get("purpose", ""),
        "places": request.POST.get("places", ""),
        "per_minute": request.POST.get("per_minute", "") or endpoints.PER_MINUTE,
    }
    try:
        service, key = endpoints.add_service(
            **typed, actor=request.user, request=request
        )
    except endpoints.Refused as why:
        return _page(request, adding={**typed, "problem": str(why)})
    return _page(request, service=service, key=key, key_is_new_service=True)


@admins_only
@require_POST
def act(request: HttpRequest, pk: int) -> HttpResponse:
    """One press in a Service's details. Each applies at once."""
    service = _service(pk)
    action = request.POST.get("action", "")
    try:
        if action == "pause":
            endpoints.pause(service, request.user, request)
        elif action == "resume":
            endpoints.resume(service, request.user, request)
        elif action == "remove":
            name = service.name
            endpoints.remove(service, request.user, request)
            _tell(request, f"{name} is removed. Its key no longer works.")
            return _back()
        elif action == "replace-key":
            key = endpoints.replace_key(service, request.user, request)
            return _page(request, service=service, key=key)
        elif action == "end-old-key":
            endpoints.end_old_key(service, request.user, request)
            _tell(request, f"The old key for {service.name} no longer works.")
        elif action == "places":
            endpoints.change_places(
                service, request.POST.get("places", ""), request.user, request
            )
        elif action == "limits":
            endpoints.set_limits(
                service,
                per_minute=request.POST.get("per_minute", ""),
                longest=request.POST.get("longest", ""),
                largest=request.POST.get("largest", ""),
                actor=request.user,
                request=request,
            )
    except endpoints.Refused as why:
        _tell(request, str(why))
    return _back(service)

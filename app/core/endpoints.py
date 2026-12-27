"""Endpoints: other programs send sound and get its words back (Phase 13
chapter 17, ADR 0034).

A Service is another program in the office, never a person. It calls the
app at the office's own address with a key of its own, sends one short
sound file, and is answered with the words in the same call. The app hands
the sound to the Fast lane under its own token, last in line behind all of
the office's own work, and keeps nothing of the content: not the sound, not
the words, not the hint a Service sent with them.

What is kept is the record of calls: a line for each Endpoint call for 90
days (when, which Service, from which machine, which model, how long the
sound was, how big the file, how long it took and how it ended), and the
month's counts on the Usage page, kept for good.

This module is the Services, their keys, the record and the call's own
work. The pages and the call's address are in endpoint_pages.py.
"""

from __future__ import annotations

import hashlib
import ipaddress
import logging
import os
import secrets
import time
import uuid
import wave
from datetime import UTC, datetime, timedelta
from pathlib import Path
from statistics import median

from django.conf import settings
from django.db import connection, models
from django.db.models import Count, F, Q, Sum
from django.utils import timezone

from core import audit, settings_store

log = logging.getLogger("transcribe.endpoints")

# The call's address on the app.
PATH = "/v1/audio/transcriptions"

# The Endpoint's two models. A call that names none is given the first.
MODELS = ("large-v3-turbo", "large-v3")

# The record of calls keeps a line this long.
RECORD_DAYS = 90

# A key: these letters, then 43 more from 32 random bytes. Shown once; the
# app keeps its SHA-256 and nothing else. A key is long and random, so a
# plain hash cannot be worked backwards, and a call is looked up by it in
# one indexed read.
KEY_STARTS = "gte_"
KEYS_MOST = 2

NAME_MOST = 60
PURPOSE_MOST = 200
PLACES_MOST = 20
PER_MINUTE = 30
PER_MINUTE_LEAST, PER_MINUTE_MOST = 1, 600

# Where a call stands in the Fast lane's line: the lowest there is. Every
# job of the app's own on the lane is given more (whisperx.OWN_LEAST_ON_THE
# _LANE), so a call that is waiting stands behind all of the office's work.
PRIORITY = 0

# What a refused caller is told to wait, in seconds, when the line was busy.
BUSY_RETRY = 5

# How a call ended, when it was answered; otherwise the refusal's code.
ANSWERED = "answered"

# A call's sound, decoded to the service's own form before it is sent.
DECODE_SECONDS = 60
# How often the app asks the service whether the words are ready: quickly
# at first, since a warm call takes under half a second, then less often.
ASK_EVERY = 0.15
ASK_EVERY_LATER = 0.4
ASK_LATER_AFTER = 3.0

# The two-number lock that counts the calls held at once (below).
PLACE_LOCK = 20261227

# Whisper's own two-letter language codes, which is what a call may name.
_CODES = (
    "af am ar as az ba be bg bn bo br bs ca cs cy da de el en es et eu fa fi "
    "fo fr gl gu ha he hi hr ht hu hy id is it ja jw ka kk km kn ko la lb ln "
    "lo lt lv mg mi mk ml mn mr ms mt my ne nl nn no oc pa pl ps pt ro ru sa "
    "sd si sk sl sn so sq sr su sv sw ta te tg th tk tl tr tt uk ur uz vi yi "
    "yo zh"
)
LANGUAGES = frozenset(_CODES.split())


# What is kept --------------------------------------------------------------------


class Service(models.Model):
    """Another program in the office that may call the Endpoint."""

    name = models.CharField(max_length=NAME_MOST, unique=True)
    purpose = models.CharField(max_length=PURPOSE_MOST, blank=True, default="")
    # Where it may call from: addresses or ranges, one a line. Empty is any
    # machine inside the office's allowed networks.
    places = models.TextField(blank=True, default="")
    per_minute = models.PositiveIntegerField(default=PER_MINUTE)
    # Its own limits, where it has been given less than the office's.
    longest_minutes = models.PositiveIntegerField(null=True, blank=True)
    largest_mb = models.PositiveIntegerField(null=True, blank=True)
    paused = models.BooleanField(default=False)
    added = models.DateTimeField(default=timezone.now)
    added_by = models.CharField(max_length=150, blank=True, default="")
    last_call = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class ServiceKey(models.Model):
    """A Service's key, as its fingerprint. The key itself is kept nowhere."""

    service = models.ForeignKey(Service, on_delete=models.CASCADE, related_name="keys")
    fingerprint = models.CharField(max_length=64, unique=True)
    made = models.DateTimeField(default=timezone.now)
    made_by = models.CharField(max_length=150, blank=True, default="")

    class Meta:
        ordering = ["made", "pk"]


class EndpointCall(models.Model):
    """One line of the record of calls. Never the sound, the words, the hint
    or the file's name."""

    at = models.DateTimeField(default=timezone.now, db_index=True)
    # None where the key was missing or wrong, and once a Service is removed;
    # the name stays, so a removed Service's calls keep it.
    service = models.ForeignKey(
        Service, on_delete=models.SET_NULL, null=True, blank=True, related_name="calls"
    )
    service_name = models.CharField(max_length=NAME_MOST, blank=True, default="")
    machine = models.CharField(max_length=45, blank=True, default="")
    model = models.CharField(max_length=20, blank=True, default="")
    sound_seconds = models.FloatField(null=True, blank=True)
    file_bytes = models.BigIntegerField(null=True, blank=True)
    took_seconds = models.FloatField(null=True, blank=True)
    how = models.CharField(max_length=20)
    # The limit a call was over: minutes for too_long, MB for too_large.
    over = models.PositiveIntegerField(null=True, blank=True)
    # More than one where calls of no Service from one machine were written
    # as one line a minute.
    number = models.PositiveIntegerField(default=1)

    class Meta:
        ordering = ["-at", "-pk"]
        indexes = [
            models.Index(fields=["service", "at"], name="endpoint_call_service_at")
        ]


class EndpointLife(models.Model):
    """When the Endpoint was first turned on: one row, or none. The Usage
    page shows the Endpoint's part only from then."""

    first_on = models.DateTimeField(default=timezone.now)


# The switch and the office's limits ----------------------------------------------


def on() -> bool:
    return bool(settings_store.get("endpoint"))


def lane_installed() -> bool:
    from core import whisperx

    return whisperx.fast_lane_configured()


def first_on() -> datetime | None:
    row = EndpointLife.objects.order_by("pk").first()
    return row.first_on if row else None


def longest_minutes(service: Service | None = None) -> int:
    office = int(settings_store.get("endpoint_longest_minutes"))
    own = getattr(service, "longest_minutes", None)
    return min(office, own) if own else office


def largest_mb(service: Service | None = None) -> int:
    office = int(settings_store.get("endpoint_largest_mb"))
    own = getattr(service, "largest_mb", None)
    return min(office, own) if own else office


def give_up_seconds() -> int:
    return int(settings_store.get("endpoint_give_up_seconds"))


def held_at_once() -> int:
    """How many calls the app holds at a time: a quarter of the web tier's
    threads, so the office's pages keep the rest. Four as the app ships
    (four workers of four threads)."""

    def figure(name: str, default: int) -> int:
        try:
            return max(1, int(os.environ.get(name, "") or default))
        except ValueError:
            return default

    threads = figure("GUNICORN_WORKERS", 4) * figure("GUNICORN_THREADS", 4)
    return max(1, min(8, threads // 4))


class Refused(Exception):
    """Why a change on the Endpoints page cannot be made, in the Admin's words."""


def turn(wanted: bool, actor, request=None) -> None:
    """The one switch. On only where the Fast lane is installed."""
    wanted = bool(wanted)
    if wanted and not lane_installed():
        raise Refused(
            "The endpoint needs the Fast lane, and it is not installed on this server."
        )
    if wanted == on():
        return
    settings_store.set_to("endpoint", wanted)
    if wanted and not EndpointLife.objects.exists():
        EndpointLife.objects.create()
    audit.write(
        audit.Category.ADMIN,
        "Endpoint turned on" if wanted else "Endpoint turned off",
        actor=actor,
        request=request,
        object_type="endpoint",
        object_id="transcription",
        object_label="Transcription endpoint",
    )


OFFICE_LIMITS = (
    "endpoint_longest_minutes",
    "endpoint_largest_mb",
    "endpoint_give_up_seconds",
)


def set_office_limits(given: dict, actor, request=None) -> int:
    """The office's three limits, set at once; how many moved. Every one is
    checked before any is written, so a wrong one changes nothing."""
    wanted = {}
    for key in OFFICE_LIMITS:
        if key not in given:
            continue
        try:
            wanted[key] = settings_store.check(key, given[key])
        except ValueError as problem:
            raise Refused(f"Nothing was changed. {_sentence(str(problem))}") from None
    moved = 0
    for key, value in wanted.items():
        if value == settings_store.get(key):
            continue
        was = settings_store.shown(key)
        settings_store.set_to(key, value)
        audit.write(
            audit.Category.ADMIN,
            "Endpoint limit changed",
            actor=actor,
            request=request,
            object_type="setting",
            object_id=key,
            object_label=settings_store.definition(key).name,
            was=was,
            now=settings_store.shown(key),
        )
        moved += 1
    return moved


def _sentence(words: str) -> str:
    words = words.strip()
    words = words[:1].upper() + words[1:]
    return words if words.endswith(".") else words + "."


# Services and their keys ---------------------------------------------------------


def new_key() -> str:
    return KEY_STARTS + secrets.token_urlsafe(32)


def fingerprint(key: str) -> str:
    return hashlib.sha256(key.encode("utf-8", "replace")).hexdigest()


def service_for(key: str) -> Service | None:
    """The Service this key is one of, or none."""
    if not key or len(key) > 200:
        return None
    held = (
        ServiceKey.objects.filter(fingerprint=fingerprint(key))
        .select_related("service")
        .first()
    )
    return held.service if held else None


def _name(typed: str, but: Service | None = None) -> str:
    name = " ".join((typed or "").split())
    if not name:
        raise Refused("Type a name for the service.")
    if len(name) > NAME_MOST:
        raise Refused(f"A service's name can be {NAME_MOST} characters at most.")
    same = Service.objects.filter(name__iexact=name)
    if but is not None:
        same = same.exclude(pk=but.pk)
    if same.exists():
        raise Refused(f'There is already a service called "{name}".')
    return name


def _whole(typed, what: str, least: int, most: int, unit: str = "") -> int:
    try:
        number = int(str(typed).strip())
    except (TypeError, ValueError):
        raise Refused(f"{what} is a whole number.") from None
    if not least <= number <= most:
        raise Refused(f"{what} may be from {least} to {most}{unit}.")
    return number


def places_from(typed: str) -> list[str]:
    """What an Admin typed for where a Service calls from, as addresses and
    ranges in one form: `192.0.2.10`, `192.0.2.0/24`. Commas, spaces and new
    lines all separate. Anything that is neither is refused, by name."""
    out: list[str] = []
    for part in (typed or "").replace(",", " ").replace(";", " ").split():
        try:
            network = ipaddress.ip_network(part, strict=False)
        except ValueError:
            raise Refused(
                f'"{part}" is not an address or a range of addresses. Write an '
                "address like 192.0.2.10, or a range like 192.0.2.0/24."
            ) from None
        one = (
            str(network.network_address) if network.num_addresses == 1 else str(network)
        )
        if one not in out:
            out.append(one)
    if len(out) > PLACES_MOST:
        raise Refused(f"A service can call from {PLACES_MOST} places at most.")
    return out


def places_of(service: Service) -> list[str]:
    return [line for line in (service.places or "").splitlines() if line.strip()]


def places_words(service: Service) -> str:
    places = places_of(service)
    return ", ".join(places) + " only" if places else "Any machine in the office"


def may_call_from(service: Service, address: str | None) -> bool:
    places = places_of(service)
    if not places:
        return True
    try:
        caller = ipaddress.ip_address((address or "").strip())
    except ValueError:
        return False
    # A v4 caller written the v6 way is the same machine.
    mapped = getattr(caller, "ipv4_mapped", None)
    if mapped is not None:
        caller = mapped
    for place in places:
        try:
            network = ipaddress.ip_network(place, strict=False)
        except ValueError:
            continue
        if caller.version == network.version and caller in network:
            return True
    return False


def _row(event: str, service: Service, actor, request, **details) -> None:
    audit.write(
        audit.Category.ADMIN,
        event,
        actor=actor,
        request=request,
        object_type="service",
        object_id=service.pk,
        object_label=service.name,
        **details,
    )


def _make_key(service: Service, actor) -> str:
    key = new_key()
    ServiceKey.objects.create(
        service=service,
        fingerprint=fingerprint(key),
        made_by=getattr(actor, "username", "") or "",
    )
    return key


def add_service(
    *, name: str, purpose: str, places: str, per_minute, actor, request=None
) -> tuple[Service, str]:
    """A new Service, On, and its key: the only time the key is seen."""
    name = _name(name)
    purpose = " ".join((purpose or "").split())[:PURPOSE_MOST]
    where = places_from(places)
    rate = _whole(
        per_minute or PER_MINUTE, "Calls a minute", PER_MINUTE_LEAST, PER_MINUTE_MOST
    )
    service = Service.objects.create(
        name=name,
        purpose=purpose,
        places="\n".join(where),
        per_minute=rate,
        added_by=getattr(actor, "username", "") or "",
    )
    key = _make_key(service, actor)
    _row(
        "Endpoint service added",
        service,
        actor,
        request,
        calls_from=places_words(service),
        calls_a_minute=rate,
    )
    return service, key


def pause(service: Service, actor, request=None) -> None:
    if service.paused:
        return
    service.paused = True
    service.save(update_fields=["paused"])
    _row("Endpoint service paused", service, actor, request)


def resume(service: Service, actor, request=None) -> None:
    if not service.paused:
        return
    service.paused = False
    service.save(update_fields=["paused"])
    _row("Endpoint service resumed", service, actor, request)


def remove(service: Service, actor, request=None) -> None:
    """Its keys stop working at once. Its past calls keep its name, in the
    record of calls and in the Usage counts."""
    _row("Endpoint service removed", service, actor, request)
    service.delete()


def replace_key(service: Service, actor, request=None) -> str:
    """A second key, shown once. The first goes on working until an Admin
    ends it, so nothing stops while the Service is given the new one."""
    if service.keys.count() >= KEYS_MOST:
        raise Refused(
            "This service already has an old key still working. Press End the "
            "old key first, then Replace the key."
        )
    key = _make_key(service, actor)
    _row("Endpoint key replaced", service, actor, request)
    return key


def end_old_key(service: Service, actor, request=None) -> None:
    keys = list(service.keys.all())
    if len(keys) < 2:
        return
    for old in keys[:-1]:
        old.delete()
    _row("Endpoint old key ended", service, actor, request)


def change_places(service: Service, typed: str, actor, request=None) -> None:
    was = places_words(service)
    service.places = "\n".join(places_from(typed))
    if places_words(service) == was:
        return
    service.save(update_fields=["places"])
    _row(
        "Endpoint service place changed",
        service,
        actor,
        request,
        was=was,
        now=places_words(service),
    )


def limits_words(service: Service) -> str:
    said = [f"{service.per_minute} calls a minute"]
    if service.longest_minutes:
        said.append(f"sound up to {service.longest_minutes} minutes")
    if service.largest_mb:
        said.append(f"files up to {service.largest_mb} MB")
    return ", ".join(said)


def set_limits(
    service: Service, *, per_minute, longest, largest, actor, request=None
) -> None:
    """A Service's own limits. Empty is the office's limit; a Service can be
    given less than the office's, never more."""
    was = limits_words(service)
    rate = _whole(per_minute, "Calls a minute", PER_MINUTE_LEAST, PER_MINUTE_MOST)

    def own(typed, what: str, most: int, unit: str):
        if str(typed or "").strip() == "":
            return None
        return _whole(typed, what, 1, most, unit)

    service.per_minute = rate
    service.longest_minutes = own(
        longest, "Longest sound file", longest_minutes(), " minutes"
    )
    service.largest_mb = own(largest, "Largest file", largest_mb(), " MB")
    if limits_words(service) == was:
        return
    service.save(update_fields=["per_minute", "longest_minutes", "largest_mb"])
    _row(
        "Endpoint service limits changed",
        service,
        actor,
        request,
        was=was,
        now=limits_words(service),
    )


# The record of calls -------------------------------------------------------------

# The refusals: the code, its status, and the one sentence a caller is told.
REFUSALS = {
    "no_key": (
        401,
        "This call carried no key. Send the service's key as Authorization: Bearer.",
    ),
    "wrong_key": (401, "This key is not one the app knows."),
    "service_paused": (
        403,
        "This service is paused. An Admin can resume it on the Endpoints page.",
    ),
    "wrong_place": (403, "This service may not call from this machine."),
    "wrong_model": (400, "The model may be large-v3-turbo or large-v3."),
    "wrong_language": (
        400,
        "The language must be a two-letter code the models know, or left "
        "empty to be detected.",
    ),
    "not_sound": (400, "The file holds no sound that could be read."),
    "too_long": (400, "The sound is longer than the longest allowed."),
    "too_large": (413, "The file is larger than the largest allowed."),
    "too_many": (429, "This service is over its calls a minute."),
    "busy": (503, "The words were not ready in time. Try again in a few seconds."),
    "endpoint_off": (503, "The endpoint is turned off."),
    "maintenance": (
        503,
        "A maintenance window is open. Try again when it has closed.",
    ),
    "not_available": (503, "Transcription is not available at the moment."),
}

# Refusals that do not count towards a Service's calls a minute: the ones
# given before the count is looked at, and the count's own.
NOT_COUNTED = (
    "too_many",
    "service_paused",
    "wrong_place",
    "endpoint_off",
    "maintenance",
)
NO_KEY = ("no_key", "wrong_key")

# How an ending reads on a call's own line, and counted in a list.
ENDED = {
    "no_key": ("no key", "with no key"),
    "wrong_key": ("a wrong key", "with a wrong key"),
    "service_paused": ("the service was paused", "while it was paused"),
    "wrong_place": (
        "from a machine it may not call from",
        "from a machine it may not call from",
    ),
    "wrong_model": (
        "a model the endpoint does not have",
        "asking for a model the endpoint does not have",
    ),
    "wrong_language": (
        "a language code the models do not know",
        "with a language code the models do not know",
    ),
    "not_sound": ("not a sound file", "not a sound file"),
    "too_long": ("over the longest sound file", "over the longest sound file"),
    "too_large": ("over the largest file", "over the largest file"),
    "too_many": ("over its calls a minute", "over its calls a minute"),
    "busy": ("the line was busy", "while the line was busy"),
    "endpoint_off": ("the endpoint was off", "while the endpoint was off"),
    "maintenance": (
        "a maintenance window was open",
        "during a maintenance window",
    ),
    "not_available": (
        "the Fast lane was not answering",
        "while the Fast lane was not answering",
    ),
}


def ended_words(how: str, over: int | None = None, counted: bool = False) -> str:
    """A refusal in the page's words: "over 5 minutes", "the line was busy"."""
    if how == "too_long" and over:
        return f"over {over} minute{'' if over == 1 else 's'}"
    if how == "too_large" and over:
        return f"over {over} MB"
    words = ENDED.get(how)
    return words[1 if counted else 0] if words else how


def commonest_words(how: str) -> str:
    """A refusal counted over every Service: "over a service's calls a minute"."""
    if how == "too_many":
        return "over a service's calls a minute"
    return ended_words(how, counted=True)


def note(
    *,
    service: Service | None,
    machine: str | None,
    how: str,
    model: str = "",
    sound: float | None = None,
    size: int | None = None,
    took: float | None = None,
    over: int | None = None,
) -> None:
    """Write the call's line. A call of no Service (no key, a wrong key)
    from one machine is one line a minute with its number, so wrong keys
    cannot fill the record. Never a reason for a call to fail."""
    now = timezone.now()
    machine = (machine or "")[:45]
    try:
        if service is None:
            same = (
                EndpointCall.objects.filter(
                    service=None,
                    service_name="",
                    machine=machine,
                    how=how,
                    at__gt=now - timedelta(seconds=60),
                )
                .order_by("-at")
                .first()
            )
            if same is not None:
                EndpointCall.objects.filter(pk=same.pk).update(number=F("number") + 1)
                return
        EndpointCall.objects.create(
            at=now,
            service=service,
            service_name=service.name if service else "",
            machine=machine,
            model=(model or "")[:20],
            sound_seconds=sound,
            file_bytes=size,
            took_seconds=took,
            how=how,
            over=over,
        )
        if service is not None:
            Service.objects.filter(pk=service.pk).update(last_call=now)
    except Exception:  # noqa: BLE001 - a line is never worth a failed call
        log.exception("an endpoint call's line was not written")


def wait_for_the_minute(service: Service) -> int | None:
    """Seconds until this Service may call again, or None while it is under
    its calls a minute. Counted from the record: the calls of the last sixty
    seconds that got as far as being counted. A call is written when it ends,
    so calls in hand are not yet counted; they are at most the few the app
    holds at once."""
    now = timezone.now()
    recent = EndpointCall.objects.filter(
        service=service, at__gt=now - timedelta(seconds=60)
    ).exclude(how__in=NOT_COUNTED)
    counted = recent.count()
    if counted < service.per_minute:
        return None
    # The call that must leave the minute before another fits.
    leaving = list(
        recent.order_by("at").values_list("at", flat=True)[
            : counted - service.per_minute + 1
        ]
    )
    left = 60 - (now - leaving[-1]).total_seconds() if leaving else 60
    return max(1, min(60, int(left) + 1))


def sweep_the_record(now: datetime | None = None) -> int:
    """The night's work: a line 90 days old is deleted."""
    now = now or timezone.now()
    gone, _ = EndpointCall.objects.filter(
        at__lt=now - timedelta(days=RECORD_DAYS)
    ).delete()
    return gone


# The calls held at once ----------------------------------------------------------


def take_a_place() -> int | None:
    """One of the few places for a call in hand, or None when all are taken.

    A PostgreSQL advisory lock for each place, held by this request's own
    database connection until the call ends. It counts across every worker
    of the web tier, and a worker that dies gives its place back by itself,
    since the lock goes with its connection.
    """
    with connection.cursor() as cursor:
        for place in range(held_at_once()):
            cursor.execute("SELECT pg_try_advisory_lock(%s, %s)", [PLACE_LOCK, place])
            if cursor.fetchone()[0]:
                return place
    return None


def give_back(place: int | None) -> None:
    if place is None:
        return
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT pg_advisory_unlock(%s, %s)", [PLACE_LOCK, place])
    except Exception:  # noqa: BLE001 - the lock goes with the connection anyway
        log.exception("an endpoint call's place was not given back")


# The sound, and its words --------------------------------------------------------


class NotSound(Exception):
    """The file holds no sound that could be read."""


class TooLong(Exception):
    """The sound is over the longest allowed."""


class Busy(Exception):
    """The words were not ready in time."""


class NotAvailable(Exception):
    """The Fast lane is down, or could not write this one."""


def scratch() -> Path:
    """Where a call's sound sits for the length of the call."""
    folder = Path(settings.SCRATCH_DIR) / "endpoint"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def decode(source: Path, target: Path, most_seconds: int) -> float:
    """The sound as the service expects it (WAV, 16 kHz, mono, 16-bit), and
    how long it is, in seconds.

    This is how the length is measured before anything is transcribed. What
    a browser records (WebM holding Opus) says no length in its own header,
    so the file is decoded and the decoded sound is measured. The decoding
    stops a second past the longest allowed, so a file that is far too long
    costs no more than one that is just too long.
    """
    from core import media

    try:
        finished = media._run(
            [
                "ffmpeg",
                "-nostdin",
                "-v",
                "error",
                "-y",
                "-i",
                str(source),
                "-map",
                "0:a:0",
                "-vn",
                "-t",
                str(most_seconds + 1),
                "-ar",
                "16000",
                "-ac",
                "1",
                "-c:a",
                "pcm_s16le",
                "-f",
                "wav",
                str(target),
            ],
            timeout=DECODE_SECONDS,
        )
    except media.MediaError as problem:
        if problem.reason_class == "server_disk_full":
            # The server's trouble, not the caller's file.
            raise NotAvailable from None
        raise NotSound from None
    if finished.returncode != 0 or not target.exists():
        raise NotSound
    try:
        with wave.open(str(target), "rb") as sound:
            seconds = sound.getnframes() / float(sound.getframerate() or 16000)
    except (wave.Error, EOFError, OSError):
        raise NotSound from None
    if seconds > most_seconds:
        raise TooLong
    return seconds


def vocabulary_from(prompt: str) -> list[str]:
    """A call's hint as the service's vocabulary: its names and terms, split
    at commas and new lines, 200 at most. Passed on and kept nowhere."""
    terms: list[str] = []
    for part in (
        (prompt or "")[:4000].replace("\r", "\n").replace(",", "\n").split("\n")
    ):
        term = " ".join(part.split())
        if term and term not in terms:
            terms.append(term[:100])
    return terms[:200]


def words_of(result: dict) -> str:
    return " ".join(
        text
        for text in (
            str(one.get("text") or "").strip() for one in result.get("segments") or []
        )
        if text
    )


def transcribe(
    sound: Path, *, model: str, language: str, vocabulary: list[str], deadline: float
) -> str:
    """Hand the sound to the Fast lane, last in line, wait for its words and
    leave nothing behind: the job and its result are deleted at once, done
    or not. `deadline` is on time.monotonic()."""
    from core import whisperx

    reference = f"endpoint-{uuid.uuid4().hex}"
    request = {
        "task": "transcribe",
        "recogniser": "whisper",
        "language": language,
        "model": model,
        "diarize": False,
        "vocabulary": vocabulary,
        "client_reference": reference,
        "priority": PRIORITY,
    }

    def left() -> float:
        return deadline - time.monotonic()

    if left() <= 0:
        raise Busy
    try:
        submitted = whisperx.submit(
            sound, request, whisperx.FAST, own=False, timeout=max(2, int(left()))
        )
    except whisperx.ServiceError as problem:
        # The job may have been taken before the answer was lost: it is
        # looked for by its reference and deleted, so nothing waits there.
        forget_by_reference(reference)
        if problem.reason_class in ("bad_input", "too_long"):
            raise NotSound from None
        log.warning("the fast lane did not take an endpoint call: %s", problem)
        raise NotAvailable from None

    began = time.monotonic()
    try:
        while True:
            try:
                state = whisperx.status_of(
                    submitted.id, whisperx.FAST, timeout=max(2, int(left()) + 1)
                )
            except whisperx.ServiceError:
                raise NotAvailable from None
            where = (state or {}).get("state")
            if where == "done":
                try:
                    result = whisperx.result(
                        submitted.id, whisperx.FAST, timeout=max(5, int(left()) + 5)
                    )
                except whisperx.ServiceError:
                    raise NotAvailable from None
                return words_of(result)
            if where == "failed":
                reason = ((state or {}).get("failure") or {}).get("reason_class")
                if reason == "bad_input":
                    raise NotSound
                log.warning("the fast lane failed an endpoint call: %s", reason)
                raise NotAvailable
            if where not in ("queued", "running"):
                raise NotAvailable
            if left() <= 0:
                raise Busy
            waited = time.monotonic() - began
            time.sleep(
                min(
                    max(0.01, left()),
                    ASK_EVERY if waited < ASK_LATER_AFTER else ASK_EVERY_LATER,
                )
            )
    finally:
        # Done, late or failed: the service keeps nothing of this call.
        whisperx.delete(submitted.id, whisperx.FAST)


def forget_by_reference(reference: str) -> None:
    from core import whisperx

    try:
        for one in whisperx.jobs(whisperx.FAST):
            if one.get("client_reference") == reference:
                whisperx.delete(one["id"], whisperx.FAST)
    except Exception:  # noqa: BLE001 - the hourly tidy looks again
        log.warning("an endpoint call's job could not be looked for")


# A call's job or sound left behind by a web process that was killed part
# way is this old before the hourly tidy takes it: well past the longest a
# call may wait.
LEFT_BEHIND = timedelta(minutes=10)


def tidy(now: datetime | None = None) -> dict:
    """The hourly tidy: a call's sound left in the scratch folder, and a
    call's job left at the Fast lane, by a web process that was killed part
    way. Neither is ever read; both are deleted."""
    from core import whisperx

    now = now or timezone.now()
    cutoff = (now - LEFT_BEHIND).timestamp()
    sounds = 0
    folder = Path(settings.SCRATCH_DIR) / "endpoint"
    if folder.is_dir():
        for left in folder.iterdir():
            try:
                if left.is_file() and left.stat().st_mtime < cutoff:
                    left.unlink()
                    sounds += 1
            except OSError:
                continue
    jobs = 0
    if lane_installed() and first_on() is not None:
        try:
            for one in whisperx.jobs(whisperx.FAST):
                if not str(one.get("client_reference") or "").startswith("endpoint-"):
                    continue
                made = _moment(one.get("created"))
                if made is None or made.timestamp() < cutoff:
                    whisperx.delete(one["id"], whisperx.FAST)
                    jobs += 1
        except whisperx.ServiceError:
            log.warning("the fast lane did not answer the endpoint's tidy")
    if sounds or jobs:
        log.info("endpoint tidy: %s sound files and %s jobs left behind", sounds, jobs)
    return {"sounds": sounds, "jobs": jobs}


def _moment(words) -> datetime | None:
    try:
        moment = datetime.fromisoformat(str(words).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    return moment if moment.tzinfo else moment.replace(tzinfo=UTC)


# The figures on the Endpoints page -----------------------------------------------


def _today() -> datetime:
    return timezone.localtime().replace(hour=0, minute=0, second=0, microsecond=0)


def _thirty() -> datetime:
    return timezone.now() - timedelta(days=30)


def _n(value) -> str:
    return f"{int(value or 0):,}"


def seconds_words(seconds: float | None, long: bool = False) -> str:
    """How long an answer took: "0.8 s", or "0.8 seconds" in a sentence."""
    if seconds is None:
        return ""
    value = f"{seconds:.1f}" if seconds < 100 else f"{seconds:.0f}"
    return f"{value} seconds" if long else f"{value} s"


def sound_words(seconds: float | None) -> str:
    """A call's sound, as minutes and seconds: 0:19."""
    if seconds is None:
        return ""
    whole = int(round(seconds))
    return f"{whole // 60}:{whole % 60:02d}"


def sound_total_words(seconds: float | None) -> str:
    """Sound in all: 31 h 12 min."""
    minutes = int(round((seconds or 0) / 60))
    return f"{minutes // 60} h {minutes % 60:02d} min"


def _typical(calls) -> tuple[float | None, float | None]:
    """The typical answer and the longest, over the newest answered calls."""
    took = list(
        calls.filter(how=ANSWERED, took_seconds__isnull=False)
        .order_by("-at")
        .values_list("took_seconds", flat=True)[:20000]
    )
    return (median(took), max(took)) if took else (None, None)


def _refusals(calls) -> list[tuple[str, int | None, int]]:
    """The refused calls by reason, the commonest first."""
    counted = (
        calls.exclude(how=ANSWERED)
        .values("how", "over")
        .annotate(n=Sum("number"))
        .order_by("-n", "how")
    )
    return [(one["how"], one["over"], one["n"]) for one in counted]


def figures() -> list[dict]:
    """The page's five figures."""
    theirs = EndpointCall.objects.exclude(service_name="")
    today = theirs.filter(at__gte=_today())
    month = theirs.filter(at__gte=_thirty())
    calls_today = today.count()
    calls_month = month.count()
    typical, longest = _typical(month)
    refusals = _refusals(month)
    refused = sum(n for _how, _over, n in refusals)
    by_reason: dict = {}
    for how, _over, n in refusals:
        by_reason[how] = by_reason.get(how, 0) + n
    commonest = max(by_reason.items(), key=lambda pair: pair[1], default=None)
    keyless = EndpointCall.objects.filter(service_name="", how__in=NO_KEY)
    wrong = keyless.aggregate(n=Sum("number"))["n"] or 0
    last = keyless.order_by("-at").first()
    return [
        {
            "figure": _n(calls_today),
            "words": "call today" if calls_today == 1 else "calls today",
            "more": f"{_n(today.filter(how=ANSWERED).count())} answered"
            if calls_today
            else "",
        },
        {
            "figure": _n(calls_month),
            "words": "call in the last 30 days"
            if calls_month == 1
            else "calls in the last 30 days",
            "more": f"about {_n(calls_month / 21)} each working day"
            if calls_month >= 42
            else "",
        },
        {
            "figure": seconds_words(typical) or "none yet",
            "words": "typical answer",
            "more": f"longest: {seconds_words(longest)}" if longest is not None else "",
        },
        {
            "figure": _n(refused),
            "words": "refused in the last 30 days",
            "more": f"{_n(commonest[1])} {commonest_words(commonest[0])}"
            if commonest
            else "",
        },
        {
            "figure": _n(wrong),
            "words": "call with no key or a wrong key"
            if wrong == 1
            else "calls with no key or a wrong key",
            "last": last,
            "warn": bool(wrong),
        },
    ]


def lines() -> list[dict]:
    """The Services, a line each."""
    today, thirty = _today(), _thirty()
    counted = {
        one["service"]: one
        for one in EndpointCall.objects.filter(service__isnull=False, at__gte=thirty)
        .values("service")
        .annotate(
            today=Count("pk", filter=Q(at__gte=today)),
            month=Count("pk"),
            refused=Count("pk", filter=~Q(how=ANSWERED)),
        )
    }
    return [
        {
            "service": service,
            "today": _n((counted.get(service.pk) or {}).get("today")),
            "month": _n((counted.get(service.pk) or {}).get("month")),
            "refused": _n((counted.get(service.pk) or {}).get("refused")),
        }
        for service in Service.objects.all()
    ]


def details(service: Service) -> dict:
    """Everything a Service's details are drawn with."""
    month = service.calls.filter(at__gte=_thirty())
    answered = month.filter(how=ANSWERED)
    typical, _longest = _typical(month)
    refusals = _refusals(month)
    keys = list(service.keys.all())
    return {
        "service": service,
        "keys": keys,
        "key": keys[-1] if keys else None,
        "old_key": keys[0] if len(keys) > 1 else None,
        "places": places_words(service),
        "places_typed": ", ".join(places_of(service)),
        "any": month.exists() or service.last_call is not None,
        "answered": _n(answered.count()),
        "refused": _n(sum(n for _how, _over, n in refusals)),
        "why": ", ".join(
            f"{_n(n)} {ended_words(how, over, counted=True)}"
            for how, over, n in refusals
        ),
        "typical": seconds_words(typical, long=True),
        "sound": sound_total_words(
            answered.aggregate(n=Sum("sound_seconds"))["n"] or 0
        ),
        "latest": [line_of(call) for call in service.calls.all()[:5]],
        "longest_most": longest_minutes(),
        "largest_most": largest_mb(),
    }


def line_of(call: EndpointCall) -> dict:
    """One line of the record, as the page shows it."""
    refused = call.how != ANSWERED
    return {
        "at": call.at,
        "today": timezone.localtime(call.at).date() == timezone.localdate(),
        "service": call.service_name,
        "machine": call.machine,
        "model": call.model,
        "sound": sound_words(call.sound_seconds),
        "took": seconds_words(call.took_seconds),
        "refused": refused,
        "ended": ended_words(call.how, call.over) if refused else "Answered",
        "number": call.number,
    }


# The month's counts, for the Usage page ------------------------------------------

# A Service's name and a second word (a reason, a model) as one key.
JOIN = "\n"


def month_counts(start: datetime, end: datetime) -> dict:
    """The Endpoint's numbers for one month, counted from the record of
    calls: for each Service by name (the empty name is the calls of no
    Service) the calls, how many were answered, how many refused and why,
    the sound sent, the typical answer and the calls by model."""
    calls = EndpointCall.objects.filter(at__gte=start, at__lt=end)
    if not calls.exists():
        return {}
    counts: dict = {
        "ep_calls": {},
        "ep_answered": {},
        "ep_refused": {},
        "ep_why": {},
        "ep_seconds": {},
        "ep_models": {},
        "ep_typicals": {},
    }
    for one in calls.values("service_name", "how").annotate(n=Sum("number")):
        name, how, n = one["service_name"], one["how"], one["n"]
        counts["ep_calls"][name] = counts["ep_calls"].get(name, 0) + n
        if how == ANSWERED:
            counts["ep_answered"][name] = counts["ep_answered"].get(name, 0) + n
        else:
            counts["ep_refused"][name] = counts["ep_refused"].get(name, 0) + n
            key = f"{name}{JOIN}{how}"
            counts["ep_why"][key] = counts["ep_why"].get(key, 0) + n
    answered = calls.filter(how=ANSWERED)
    for one in answered.values("service_name").annotate(n=Sum("sound_seconds")):
        counts["ep_seconds"][one["service_name"]] = round(one["n"] or 0)
    for one in (
        calls.exclude(model="").values("service_name", "model").annotate(n=Count("pk"))
    ):
        counts["ep_models"][f"{one['service_name']}{JOIN}{one['model']}"] = one["n"]
    every: list[float] = []
    by_name: dict = {}
    for name, took in answered.filter(took_seconds__isnull=False).values_list(
        "service_name", "took_seconds"
    ):
        by_name.setdefault(name, []).append(took)
        every.append(took)
    for name, took in by_name.items():
        counts["ep_typicals"][name] = round(median(took), 1)
    counts["ep_timed"] = len(every)
    if every:
        counts["ep_typical"] = round(median(every), 1)
    return counts

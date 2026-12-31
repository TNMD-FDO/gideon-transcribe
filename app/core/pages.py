"""The pages a person uses: their recordings, uploading, and a Batch running.

The Upload page and the Batch page are one page. Before a Batch it takes
files; after Submit it shows that Batch until every Recording in it has ended,
and then it takes files again. There is no list of past Batches.
"""

from __future__ import annotations

import json
import logging
from datetime import timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Count
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from core import (
    assistant,
    audit,
    cases,
    exports,
    guides,
    lifecycle,
    pieces,
    pipeline,
    quota_raises,
    room,
    settings_store,
    summaries_tonight,
    tasks,
    translation,
    uploads,
    vision,
    vocabulary,
    waiting,
    whisperx,
)
from core.jobs import JobState, Reason
from core.recordings import REFUSED_KEPT_DAYS, Batch, MediaState, Recording, Refusal

log = logging.getLogger("transcribe.pages")

# What the standing line says, with the hours from the idle timeout.
STANDING_LINE = (
    "Your recordings stay until you sign out, or {hours} hours after you stop "
    "working. Export anything you want to keep."
)


def standing_line() -> str:
    hours = settings_store.get("idle_timeout_minutes") / 60
    return STANDING_LINE.format(hours=f"{hours:g}")


@login_required
def recordings(request: HttpRequest) -> HttpResponse:
    """My recordings: everything that is the person's, in two parts.

    Recorded here (what they recorded from the New recording page and keep on
    their own), and Uploaded this session: the Workspace, kept until sign-out.
    A recording moved to a case is listed with the case, not here (until
    v1.86.1 every upload of theirs was listed, the cased ones included, so a
    batch that had gone into a case still offered Done with these, which
    cleared nothing). One place to look for "where did it go".
    """
    from core import dictation, dictation_pages

    recorded_here = dictation_pages.tab_context(request) if dictation.on() else {}
    rows = _with_their_state(
        lifecycle.in_the_workspace(request.user).order_by("-created")
    )
    return render(
        request,
        "recordings.html",
        {
            "page": "recordings",
            "recordings": rows,
            # Grouped by batch (Phase 8 chapter 13), each with its download.
            "groups": batch_groups(rows),
            # Download all transcripts (v1.242.0) is offered once one is ready.
            "any_done": any(hasattr(one, "transcript") for one in rows),
            "standing_line": standing_line(),
            "recorded_here": bool(recorded_here),
            **recorded_here,
        },
    )


@login_required
def start(request: HttpRequest) -> HttpResponse:
    """The Start page, v1.29.0 to v1.85.2: an old link lands on Home (Phase 8
    chapter 13). Not a permanent redirect, so a browser never keeps it."""
    return redirect(reverse("home"))


def _cases_line(user) -> str:
    """One of "12 cases, 2 shared with you", "3 cases shared with you", "None yet"."""
    from core import cases

    if not settings_store.get("folder_management"):
        return ""
    reachable = cases.cases_for(user)
    own = reachable.filter(owner=user).count()
    shared = reachable.exclude(owner=user).count()

    def count(n: int) -> str:
        return f"{n} case{'' if n == 1 else 's'}"

    if own and shared:
        return f"{count(own)}, {shared} shared with you"
    if own:
        return count(own)
    if shared:
        return f"{count(shared)} shared with you"
    if getattr(user, "is_admin", False):
        # An Admin who owns nothing still has the office's cases (v1.75.1).
        from core.cases import Case

        office = Case.objects.filter(deleted_on__isnull=True).count()
        if office:
            return f"None of yours yet; {count(office)} in the office"
    return "None yet"


def batch_groups(rows) -> list[dict]:
    """The recordings page's rows grouped by their batch, newest batch first,
    each group with how many transcripts are ready and the batch's download:
    the transcripts are never only on the batch page (Phase 8 chapter 13)."""
    from core.jobs import Job, JobState
    from core.recordings import MediaState, Recording

    rows = list(rows)
    # Whether each batch is finished, for every batch in two queries
    # (v1.124.0): Batch.is_finished asks two per batch, and Home showed 21.
    ids = {one.batch_id for one in rows}
    unfinished = set(
        Recording.objects.filter(
            batch_id__in=ids, media_state__in=MediaState.UNFINISHED
        )
        .values_list("batch_id", flat=True)
        .distinct()
    )
    live = set(
        Job.objects.filter(batch_id__in=ids, state__in=JobState.LIVE)
        .values_list("batch_id", flat=True)
        .distinct()
    )
    groups: dict = {}
    for one in rows:
        group = groups.get(one.batch_id)
        if group is None:
            group = groups[one.batch_id] = {
                "batch": one.batch,
                "rows": [],
                "done": 0,
                "download": reverse("batch-download", args=[one.batch_id]),
                "url": reverse("batch", args=[one.batch_id]),
                "finished": one.batch_id not in unfinished and one.batch_id not in live,
            }
        group["rows"].append(one)
        if hasattr(one, "transcript"):
            group["done"] += 1
    return list(groups.values())


def _with_their_state(recordings):
    """Each Recording with the one word its row shows.

    A Recording being transcribed again says so, rather than looking done
    while its transcript is about to be replaced. The newest Job of every
    recording comes in one query, the transcript and the batch with the
    rows, and the clip count annotated (v1.134.0): the page had asked three
    questions per row and the template three more.
    """
    from core.jobs import Job

    if hasattr(recordings, "select_related"):
        recordings = recordings.select_related("transcript", "batch").annotate(
            clips_count=Count("clips", distinct=True)
        )
    rows = list(recordings)
    ids = [one.pk for one in rows]
    newest: dict = {}
    for job in (
        Job.objects.filter(recording_id__in=ids)
        .select_related("batch")
        .order_by("recording_id", "-created")
    ):
        newest.setdefault(job.recording_id, job)
    for one in rows:
        job = newest.get(one.pk)
        one.being_replaced = bool(
            job is not None and job.is_live and job.batch.is_reprocessing
        ) or audio_being_made_again(one)
        one.in_the_queue = bool(job is not None and job.is_live)
        # A hand-over held (v1.163.1) says what it waits for; a Job that
        # failed says so, rather than Ready for a recording never transcribed.
        one.job_waiting = (
            job.failure_class if one.in_the_queue and job.held_since is not None else ""
        )
        one.job_failed = bool(job is not None and job.state == JobState.FAILED)
        if not hasattr(one, "clips_count"):
            one.clips_count = one.clips.count()
        # A length, not a count of seconds: the same shape a Citation and an
        # export use, so the app says a length one way everywhere.
        one.length = exports.clock(one.duration_seconds or 0)
        one.state_word, one.state_tone = state_words(one)
        one.refused_goes = refused_goes(one)
    return rows


def audio_being_made_again(recording) -> bool:
    """Whether a Process again has this Recording at its first step, the
    audio made again, before there is a Job (v1.288.0): in a Batch that
    holds several that step can last, and the old Transcript is as much
    about to be replaced as it is once the Job runs."""
    return bool(
        recording.media_state == MediaState.PREPARING
        and recording.batch.is_reprocessing
    )


def refused_goes(one):
    """The day a refused upload's row goes by itself (v1.181.0), or None."""
    if one.media_state != MediaState.REJECTED:
        return None
    return (one.created + timedelta(days=REFUSED_KEPT_DAYS)).date()


def state_words(one) -> tuple[str, str]:
    """The word a Recording's row shows, and the tone of the pill it sits in.

    Worked out here rather than in the template, because the table and the
    details block both say it and they must agree.
    """
    if one.being_replaced:
        return "Processing again", "warn"
    if one.in_the_queue:
        # A hand-over held while the service or a container of its own was
        # not answering (v1.163.1): what it waits for, not "In the queue".
        waiting = Reason.WAITING_WORDS.get(getattr(one, "job_waiting", ""))
        if waiting:
            return waiting, "warn"
        return "In the queue", "warn"
    if getattr(one, "job_failed", False) and not hasattr(one, "transcript"):
        # The media is ready, the Job failed, nothing was transcribed: say so
        # (v1.163.1; before, the row read Ready and could not be opened).
        return "Failed", "danger"
    if hasattr(one, "transcript"):
        # A video whose picture is still being prepared (Phase 4 chapter 7)
        # is not ready for everything: its transcript can be read, but its
        # summary and chat wait, so the pill says so rather than Ready.
        if one.transcript.prepare_state in ("queued", "running"):
            return "Preparing", "warn"
        # The English to follow (ADR 0026, v1.162.0): readable in the
        # language spoken meanwhile, and the row says so.
        from core import translation

        said, tone = translation.words(one.transcript, brief=True)
        if said:
            return said, tone
        return "Ready", "ok"
    if one.media_state == "rejected":
        return "Refused", "danger"
    if one.media_state == "failed":
        return "Failed", "danger"
    if one.media_state == "ready" and not pieces.transcription_installed():
        # Ready, no Job and no transcript: the transcription piece is not
        # installed, and the Recording waits for it (v1.83.0).
        return pieces.WAITING, "warn"
    return one.get_media_state_display(), ""


@login_required
def user_guide(request: HttpRequest) -> HttpResponse:
    """The user guide, at /help/, rendered from the repository's own Markdown.

    Behind the Help link on every page, so that nobody who uses the app needs
    GitHub to read how it works, and always this Release's text (ADR 0012).
    """
    return render(
        request,
        "guide.html",
        {"page": "help", "guide": guides.load(guides.USER)},
    )


def greeting() -> str:
    """Good morning, afternoon or evening, by the office's own clock.

    Home is where signing in lands, so this is the app's first line to a
    person, and it should sound like somebody rather than a form.
    TZ is set at install, so the hour is the office's and not the server's
    idea of UTC.
    """
    hour = timezone.localtime().hour
    if hour < 12:
        return "Good morning"
    if hour < 18:
        return "Good afternoon"
    return "Good evening"


def batch_mail_for(user) -> dict:
    """ "Email me when this batch finishes": offered while the Admin's switch
    is on and mail is configured, greyed for a person with no address, and
    remembered from their last Batch. For the Upload page and Bulk
    transcription alike (v1.174.0)."""
    from core import mail

    last_batch = Batch.objects.filter(user=user, is_reprocessing=False).first()
    return {
        "offered": mail.batch_mail_on(),
        "address": bool(user.email),
        "ticked": bool(last_batch is not None and last_batch.email_when_done),
    }


@login_required
def upload(request: HttpRequest) -> HttpResponse:
    """Say what the files are and which case they go into, choose them, and
    start."""
    batch = Batch.unfinished_for(request.user)
    if batch is not None:
        return redirect(reverse("batch", args=[batch.pk]))

    to_a_case = []
    chosen_case = ""
    if cases.folder_management_on():
        # A Case shared with the person shows its owner's name and the
        # owner's remaining room, since that is the space the upload takes.
        to_a_case = [
            {
                "id": str(one.pk),
                "name": one.name,
                "shared_by": (
                    one.owner.shown_name if one.owner_id != request.user.pk else ""
                ),
                "room": (
                    uploads.as_gb(uploads.room_left(one.owner))
                    if one.owner_id != request.user.pk
                    else ""
                ),
                # The Case vocabulary's names (Phase 9 chapter 2).
                "names": vocabulary.count_in(one),
            }
            for one in cases.cases_for(request.user)
        ]
        asked = request.GET.get("case", "")
        if any(one["id"] == asked for one in to_a_case):
            chosen_case = asked

    # "Email me when this batch finishes": offered while the Admin's switch
    # is on and mail is configured, greyed for a person with no address, and
    # remembered from their last Batch.
    return render(
        request,
        "upload.html",
        {
            "page": "upload",
            "standing_line": standing_line(),
            "to_a_case": to_a_case,
            "chosen_case": chosen_case,
            # Every batch from this page goes into a case (v1.174.0); a person
            # with none yet is sent to make one, or to Bulk transcription.
            "no_case": cases.folder_management_on() and not to_a_case,
            "batch_mail": batch_mail_for(request.user),
            # Enrich with vision (Phase 4 chapter 5): the tick, its start and
            # its caption, from the office's position.
            "vision": vision.tick(request.user),
            # Summaries tonight (Phase 9 chapter 5): the tick under it, for a
            # batch going into a case.
            "summaries": summaries_tonight.tick() if to_a_case else {"offered": False},
            "recording_types": cases.recording_types() if to_a_case else [],
            "storage_warning": uploads.storage_warning(request.user),
            "quota_notice": quota_raises.notice(request.user),
            # Room before upload (v1.291.0): the lines at the head of the
            # page with their choices, and the figures the page's script
            # counts the chosen files with before anything is sent.
            "room": room.lines(request.user),
            "room_data": room.page_data(
                request.user,
                cases.cases_for(request.user) if cases.folder_management_on() else (),
            ),
            "service_is_up": whisperx.alive_lately(),
            "transcription_installed": pieces.transcription_installed(),
            # Under Qwen3-ASR the English is the chat engine's (ADR 0026):
            # Translate to English greys only when there is no engine.
            "translation_offered": translation.offered(),
            # Translate to English is Whisper's until the chat engine's
            # translation is built (ADR 0025, ADR 0026).
            "recogniser": settings_store.recogniser(),
            # Both of an upload's recognisers keep the words as spoken (ADR
            # 0035), so the English of either is the chat engine's; the name
            # is the one the page prints, and the Vocabulary's line says
            # when its names reach no upload.
            "recogniser_name": settings_store.recogniser_name(),
            # The box that asks the language when Translate to English is
            # ticked (v1.320.1): the languages under "Another language".
            "other_languages": settings_store.OTHER_LANGUAGES,
            "vocabulary_unused": (
                settings_store.recogniser() == settings_store.COHERE_TRANSCRIBE
            ),
            "limits": {
                "largest_file": uploads.as_gb(settings_store.largest_file_bytes()),
                "longest_hours": settings_store.longest_recording_seconds() // 3600,
                "files_per_batch": settings_store.files_per_batch(),
            },
            "disk_is_low": (
                uploads.free_disk_bytes() < settings_store.minimum_free_disk_bytes()
            ),
            # The figures for an Admin (v1.124.0): the free space and the floor.
            "disk_free_gb": uploads.as_gb(uploads.free_disk_bytes()),
            "disk_floor_gb": settings_store.get("minimum_free_disk_gb"),
        },
    )


@login_required
@require_POST
def submit(request: HttpRequest) -> JsonResponse:
    """Make the Batch and its Recordings. The browser then uploads the bytes.

    Nothing is sent before this, and there is no draft Batch: the Batch exists
    from the moment somebody presses the button and not before.
    """
    if Batch.unfinished_for(request.user) is not None:
        return JsonResponse(
            {
                "error": Refusal.MESSAGES[Refusal.BATCH_IN_PROGRESS],
                "reason_class": Refusal.BATCH_IN_PROGRESS,
            },
            status=409,
        )

    # Asked when the page opens and again here, because the answer can change
    # in between and a Batch nobody can transcribe is worse than a refusal.
    # Unless the transcription piece is not installed at all (v1.83.0): then
    # the Batch is made, the bytes upload, and the Recordings wait for the
    # card rather than being refused.
    if pieces.transcription_installed() and not whisperx.is_alive():
        return JsonResponse(
            {
                "error": Refusal.MESSAGES[Refusal.SERVICE_UNREACHABLE],
                "reason_class": Refusal.SERVICE_UNREACHABLE,
            },
            status=503,
        )

    try:
        wanted = json.loads(request.body or b"{}")
    except json.JSONDecodeError:
        return JsonResponse({"error": "The request could not be read."}, status=400)

    files = wanted.get("files") or []
    if not files:
        return JsonResponse({"error": "Choose at least one file."}, status=400)

    per_batch = settings_store.files_per_batch()
    if len(files) > per_batch:
        return JsonResponse(
            {
                "error": Refusal.MESSAGES[Refusal.LIMIT_EXCEEDED].format(
                    limit=per_batch, over=len(files) - per_batch
                ),
                "reason_class": Refusal.LIMIT_EXCEEDED,
            },
            status=400,
        )

    # Counted before the Batch is made (v1.291.0): files that would go over
    # somebody's space are refused here, whole, with the fresh figures, so the
    # page shows the choices and no Recording is made only to come back
    # Refused from the hook. The hook still asks, file by file.
    refused = _over_space(request.user, files, wanted.get("batch") or {})
    if refused is not None:
        return refused

    from core import mail

    offered = vision.tick(request.user)["offered"]
    batch = Batch.objects.create(
        user=request.user,
        email_when_done=bool(
            mail.batch_mail_on()
            and request.user.email
            and (wanted.get("batch") or {}).get("email_when_done")
        ),
        vision=bool(offered and (wanted.get("batch") or {}).get("enrich")),
        summaries=bool(
            summaries_tonight.on() and (wanted.get("batch") or {}).get("summaries")
        ),
    )
    made = []
    for one in files:
        settings_for_file = _settings_from(one, wanted.get("batch") or {})
        into, its_type = _case_for(request.user, one, wanted.get("batch") or {})
        recording = Recording.objects.create(
            batch=batch,
            user=request.user,
            case=into,
            recording_type=its_type,
            title=(
                (one.get("title") or "").strip()[:300] or one.get("name", "recording")
            ),
            original_filename=one.get("name", "recording")[:400],
            size_bytes=int(one.get("size") or 0),
            media_state=MediaState.UPLOADING,
            vision_wanted=batch.vision,
            summary_wanted=batch.summaries,
            **settings_for_file,
        )
        made.append({"id": str(recording.pk), "name": one.get("name", "")})

    audit.write(
        audit.Category.JOBS,
        "Batch submitted",
        actor=request.user,
        request=request,
        object_type="batch",
        object_id=batch.pk,
        object_label=f"{len(made)} recordings",
        recordings=[
            {
                "diarize": recording.diarize,
                "translate": recording.translate,
                "language": recording.spoken_language,
                "vocabulary_given": bool(recording.vocabulary),
                "preprocessing": recording.preprocessing,
                "model": recording.model,
            }
            for recording in batch.recordings.all()
        ],
    )

    return JsonResponse({"batch": str(batch.pk), "recordings": made})


def _over_space(user, files: list, batch_settings: dict) -> JsonResponse | None:
    """The refusal when these files would go over a space, or None.

    A file going into somebody else's Case counts against that owner, as the
    hook counts it. The answer carries the page's figures as they now stand,
    which may have moved since the page counted.
    """
    adding: dict = {}
    for one in files:
        into, _its_type = _case_for(user, one, batch_settings)
        whose = into.owner if into is not None and into.owner_id != user.pk else user
        adding[whose] = adding.get(whose, 0) + max(0, int(one.get("size") or 0))
    found = room.over(user, adding)
    if found is None:
        return None
    whose, after, space = found
    if whose.pk != user.pk:
        message = Refusal.MESSAGES[Refusal.QUOTA_EXCEEDED_THEIRS].format(
            owner=whose.shown_name,
            used=uploads.as_gb(after),
            quota=uploads.as_gb(space),
        )
    else:
        message = Refusal.MESSAGES[Refusal.QUOTA_EXCEEDED].format(
            used=uploads.as_gb(after), quota=uploads.as_gb(space)
        )
    audit.write(
        audit.Category.SYSTEM,
        "quota refused an upload",
        system="uploads",
        outcome=audit.Outcome.FAILURE,
        reason_class=Refusal.QUOTA_EXCEEDED,
        affected_user=whose,
        before_the_batch=True,
        files=len(files),
        size_bytes=adding[whose],
        used_bytes=uploads.used_bytes(whose),
        quota_bytes=space,
    )
    return JsonResponse(
        {
            "error": message,
            "reason_class": Refusal.QUOTA_EXCEEDED,
            "room": room.page_data(
                user, cases.cases_for(user) if cases.folder_management_on() else ()
            ),
        },
        status=409,
    )


def _case_for(user, one: dict, batch_settings: dict):
    """Which Case this file goes into, and what type it is called.

    Set once per Batch with a per-Recording override, like every other Batch
    setting. A Recording added this way belongs to its Case from the first
    byte: its files land in the Case's folder and it is never in the Workspace.
    """
    if not cases.folder_management_on():
        return None, ""

    chosen = one.get("settings") or batch_settings
    wanted = chosen.get("case") or batch_settings.get("case") or ""
    if not wanted:
        return None, ""

    into = cases.cases_for(user).filter(pk=wanted).first()
    if into is None:
        # A Case that has gone since the page loaded. The Workspace is the
        # safe answer: nothing is lost, and the person can move it in.
        return None, ""

    its_type = (chosen.get("recording_type") or "").strip()[:60]
    return into, its_type


def _settings_from(one: dict, batch_settings: dict) -> dict:
    """What this file was asked for: its own settings, or the Batch's."""
    chosen = one.get("settings") or batch_settings

    # No speaker-count hint is taken from v1.271.0 (ADR 0032): it was
    # pyannote's alone. The two fields stay on the Recordings that have one.
    return {
        "diarize": bool(chosen.get("diarize")),
        "translate": bool(chosen.get("translate")),
        "spoken_language": (chosen.get("language") or "")[:10],
        "vocabulary": [
            term.strip()
            for term in (chosen.get("vocabulary") or [])
            if str(term).strip()
        ][:200],
        "context": (chosen.get("context") or "").strip()[:500],
        "model": "",
        "preprocessing": "standard",
    }


@login_required
def batch(request: HttpRequest, batch_id) -> HttpResponse:
    """The Batch, while it runs and until every Recording in it has ended."""
    found = Batch.objects.filter(pk=batch_id, user=request.user).first()
    if found is None:
        return redirect(reverse("upload"))

    return render(
        request,
        "batch.html",
        {
            "page": "upload",
            "batch": found,
            "standing_line": standing_line(),
            # The Case the Batch was added to, when it was: the page offers
            # the way back while it runs and returns there when it finishes.
            "case": _case_of(found),
            # The rail's actions carry the case (Phase 8 chapter 13).
            "here_case": _here_case(request.user, _case_of(found)),
        },
    )


def _here_case(user, case_dict):
    from core import home
    from core.cases import Case

    if not case_dict:
        return None
    case = Case.objects.filter(pk=case_dict["id"]).first()
    return home.here_case_for(user, case)


def _case_of(batch) -> dict | None:
    """The one Case every Recording in the Batch went to, while Cases are on.

    A Batch from a Case's Add recordings is one such; a Batch whose files
    went to several places, or to the person's own recordings, has no one
    place to go back to.
    """
    if not cases.folder_management_on():
        return None
    ids = set(batch.recordings.values_list("case_id", flat=True))
    if len(ids) != 1 or None in ids:
        return None
    case = cases.cases_for(batch.user).filter(pk=ids.pop()).first()
    if case is None:
        return None
    return {
        "id": str(case.pk),
        "name": case.name,
        "url": reverse("case", args=[case.pk]),
    }


def _already(recording) -> dict | None:
    """For a duplicate refusal, the recording it already is, to link to."""
    if recording.refusal_class != Refusal.ALREADY_UPLOADED:
        return None
    twin = pipeline.duplicate_of(recording)
    if twin is None:
        return None
    return {
        "id": str(twin.pk),
        "title": twin.title,
        "url": reverse("viewer", args=[twin.pk]),
    }


@login_required
def batch_state(request: HttpRequest, batch_id) -> JsonResponse:
    """What the Batch page asks for every few seconds.

    One request for the whole Batch rather than one per Recording, because a
    Batch of twenty-five would otherwise be twenty-five requests every five
    seconds.
    """
    found = Batch.objects.filter(pk=batch_id, user=request.user).first()
    if found is None:
        return JsonResponse({"error": "no such batch"}, status=404)

    arriving = uploads.in_flight()

    # One call for the whole page rather than one per Recording: the speed the
    # service publishes is the same figure for all of them, and every Run in
    # the line is needed to say who is directly ahead of whom.
    speed = _service_speed()
    in_line = _runs_in_line()
    cases_are_on = cases.folder_management_on()

    # The Batch's recordings with their transcripts and side counts, and
    # every recording's newest Job with its Runs, in three queries for the
    # whole poll (v1.134.0): it had asked six or seven per recording every
    # few seconds.
    recordings = list(
        found.recordings.select_related("transcript")
        .annotate(side_count=Count("sides", distinct=True))
        .order_by("created")
    )
    newest = newest_jobs_of(recordings)
    rows = []
    unfinished = []
    for recording in recordings:
        job = newest.get(recording.pk)
        # A Recording in a Case is the Batch's, so the Batch still shows it,
        # and it is still reachable while Cases are on. While they are off it
        # says where it went and offers no way in, because a hidden Case is
        # out of reach for everyone.
        out_of_reach = bool(recording.case_id) and not cases_are_on
        if job is not None and job.is_live:
            unfinished.append(
                {
                    "run": _first_run(job),
                    "model": recording.model or settings_store.get("model"),
                    "diarize": recording.diarize,
                    "minutes": (recording.duration_seconds or 0) / 60,
                }
            )
        rows.append(
            {
                "id": str(recording.pk),
                "title": recording.title,
                "in_a_case": bool(recording.case_id),
                "out_of_reach": out_of_reach,
                "state": recording.media_state,
                "playback_ready": recording.playback_ready,
                "minutes": round((recording.duration_seconds or 0) / 60, 1),
                "sides": recording.side_count,
                "two_channel_call": recording.is_two_channel_call,
                "message": recording.failure_message,
                "reason": recording.refusal_class,
                "already": _already(recording),
                "received": arriving.get(str(recording.pk), (0, 0))[0],
                "job": _job_state(job, speed, in_line, request.user),
                "has_transcript": (
                    hasattr(recording, "transcript") and not out_of_reach
                ),
                "can_retry": _can_retry(recording, job) and not out_of_reach,
                "can_process_again": (
                    hasattr(recording, "transcript")
                    and job is not None
                    and not job.is_live
                    and not out_of_reach
                ),
                "reprocessing": found.is_reprocessing,
                # Prepared for summaries and chat (Phase 4 chapter 7).
                "prepare": assistant.prepare_json(
                    getattr(recording, "transcript", None)
                )
                if not out_of_reach
                else None,
            }
        )

    # The videos still preparing, and about how long they have to go: the
    # page keeps polling until they are done, and says so.
    preparing = [
        one["prepare"]
        for one in rows
        if one["prepare"] and one["prepare"]["state"] in ("queued", "running")
    ]
    tonight = sum(
        1 for one in rows if one["prepare"] and one["prepare"]["state"] == "tonight"
    )
    return JsonResponse(
        {
            "finished": found.is_finished,
            "started": found.created.isoformat(),
            "reprocessing": found.is_reprocessing,
            "everything_done_by": waiting.everything_done_by(unfinished, speed),
            "recordings": rows,
            "case": _case_of(found),
            "preparing": {
                "count": len(preparing),
                "tonight": tonight,
                "window": vision.window_words(),
                "seconds_left": sum(one["seconds_left"] for one in preparing),
                "about": assistant.about(sum(one["seconds_left"] for one in preparing))
                if preparing
                else "",
            },
        }
    )


# The service's published speed, read at most once a minute (v1.134.0): the
# poll had asked the service on every answer, and waited up to thirty seconds
# for it. One figure for the process, with when it was read and which status
# function read it, so a test that stands another in is not told a stale one.
SPEED_EVERY_SECONDS = 60
_speed: dict = {"at": 0.0, "speed": None, "asked": None}


def _service_speed() -> dict | None:
    """The speed the service publishes, or nothing when it cannot be asked."""
    import time

    now = time.monotonic()
    asked = whisperx.status
    if _speed["asked"] is asked and now - _speed["at"] < SPEED_EVERY_SECONDS:
        return _speed["speed"]
    try:
        try:
            told = whisperx.status(timeout=3)
        except TypeError:
            told = whisperx.status()
        speed = (told or {}).get("speed")
    except Exception:  # noqa: BLE001 - a wait is not worth failing a page for
        speed = None
    _speed.update({"at": now, "speed": speed, "asked": asked})
    return speed


def newest_jobs_of(recordings) -> dict:
    """Every recording's newest Job by recording id, each with its Runs and
    their Sides already loaded, in two queries (v1.134.0)."""
    from django.db.models import Prefetch

    from core.jobs import Job, Run

    ids = [one.pk for one in recordings]
    newest: dict = {}
    for job in (
        Job.objects.filter(recording_id__in=ids)
        .select_related("batch")
        .prefetch_related(
            Prefetch(
                "runs", Run.objects.select_related("side").order_by("side__number")
            )
        )
        .order_by("recording_id", "-created")
    ):
        newest.setdefault(job.recording_id, job)
    return newest


def _first_run(job):
    """The Run of the first Side, from the Runs already loaded."""
    runs = list(job.runs.all())
    return runs[0] if runs else None


def step_of(job) -> str:
    """Job.step from the Runs already loaded on the Job (v1.134.0): the same
    words, without the two queries the property asks per Job."""
    from core.jobs import MERGING, STEPS

    if job.merging:
        return MERGING
    runs = list(job.runs.all())
    running = next((one for one in runs if one.state == "running"), None)
    if running is None:
        return ""
    step = STEPS.get(running.stage or "", "")
    if step == "Transcribing" and running.percent is not None:
        step = f"Transcribing {running.percent:.0f}%"
    if len(runs) > 1:
        return f"Side {running.side.number} of {len(runs)}: {step}"
    return step


def _can_retry(recording, job) -> bool:
    """Whether this Recording is one a person can try again.

    A failed media step and a failed Job are both offered a Retry; nothing is
    thrown away by either failure, so the work that already succeeded is
    reused.
    """
    if recording.media_state == MediaState.FAILED:
        return True
    # A Job the Admin cancelled is offered Retry too (v1.131.0): the recording
    # had been left with no way back but Delete and upload again.
    return job is not None and job.state in (JobState.FAILED, JobState.CANCELLED)


def _runs_in_line():
    """Every Run the app has at the service now, with whose it is.

    Needed to name the person directly ahead. Only the sign-in name of that
    one person is ever shown, and never a title or a file name of theirs.
    """
    from core.jobs import Run

    return list(
        Run.objects.filter(job__state__in=JobState.LIVE).select_related(
            "job__recording__user"
        )
    )


def _job_state(job, speed=None, in_line=None, user=None) -> dict | None:
    """One Job as the Batch page reads it, from a Job newest_jobs_of gave
    (its Runs loaded) or any other (its Runs asked for)."""
    if job is None:
        return None
    run = _first_run(job)
    return {
        "state": job.state,
        "step": step_of(job),
        "percent": run.percent if run else None,
        "position": run.position if run else None,
        "audio_minutes_ahead": run.audio_minutes_ahead if run else None,
        "wait": waiting.for_run(run, speed) if run else None,
        "line": (
            waiting.queued_line(run, in_line or [], user, speed)
            if run is not None and user is not None
            else None
        ),
        "message": job.failure_message,
        "reason": job.failure_class,
    }


@login_required
def what_would_be_cleared(request: HttpRequest) -> JsonResponse:
    """What "Done with these" or "Clear my recordings" would remove.

    Asked before anything happens, so the person is told the counts and the
    size before they agree to it rather than after.
    """
    batch_id = request.GET.get("batch", "")
    wanted = lifecycle.in_the_workspace(request.user)
    if batch_id:
        wanted = wanted.filter(batch_id=batch_id)

    # Two counts and the summed sizes (v1.134.0), not a question per recording.
    from core.clips import Clip
    from core.recordings import summed_disk_bytes

    return JsonResponse(
        {
            "recordings": wanted.count(),
            "transcripts": wanted.filter(transcript__isnull=False).count(),
            "clips": Clip.objects.filter(recording__in=wanted).count(),
            "size": uploads.as_size(summed_disk_bytes(wanted)),
        }
    )


@login_required
@require_POST
def clear_recordings(request: HttpRequest) -> JsonResponse:
    """Remove what this person is finished with, without signing them out.

    With a batch named, that batch only: the loop an office running batches
    actually works in is upload, download, clear, upload again, and until now
    the clearing step meant signing out.
    """
    batch_id = request.POST.get("batch", "")
    wanted = lifecycle.in_the_workspace(request.user)
    if batch_id:
        wanted = wanted.filter(batch_id=batch_id)

    gone, freed = lifecycle.clear_out(list(wanted), actor=request.user, request=request)
    return JsonResponse(
        {
            "ok": True,
            "recordings": gone,
            "freed": uploads.as_size(freed),
            # Done with a Batch: back to Home for the next thing; cleared
            # the whole Workspace: back to the (now empty) page itself.
            "where": reverse("home") if batch_id else reverse("recordings"),
        }
    )


@login_required
@require_POST
def cancel_batch(request: HttpRequest, batch_id) -> JsonResponse:
    """Stop everything in a Batch, and remove what it made.

    Cancelling removes each recording that has not finished, which is what
    the confirmation says, so that a person is never left with half of
    something they meant to be rid of. A recording that is Done stays, as
    the specification fixes (v1.288.0; until then it went with the rest).

    A Process again Batch is the exception the specification names, built
    in v1.288.0: only the new work is given up. Every Recording stays with
    the Transcript it has, which unlocks. Until then this removed the
    Recording itself, and a Batch that now holds several of them made that
    too much to leave.
    """
    found = Batch.objects.filter(pk=batch_id, user=request.user).first()
    if found is None:
        return JsonResponse({"error": "no such batch"}, status=404)

    for recording in found.recordings.all():
        live = list(recording.jobs.filter(state__in=JobState.LIVE))
        for job in live:
            for run in job.runs.exclude(service_job_id=""):
                whisperx.delete(run.service_job_id, run.lane)
            job.state = JobState.CANCELLED
            job.finished = timezone.now()
            job.save()
            audit.write(
                audit.Category.JOBS,
                "Job cancelled",
                actor=request.user,
                request=request,
                object_type="recording",
                object_id=recording.pk,
                object_label=recording.original_filename,
            )
        if found.is_reprocessing:
            # Its audio was still being made again, so there is no Job yet:
            # back to Ready, and the media worker, finding it so, makes none.
            waiting = Recording.objects.filter(
                pk=recording.pk, media_state=MediaState.PREPARING
            ).update(media_state=MediaState.READY)
            if waiting:
                audit.write(
                    audit.Category.JOBS,
                    "Job cancelled",
                    actor=request.user,
                    request=request,
                    object_type="recording",
                    object_id=recording.pk,
                    object_label=recording.original_filename,
                    why="process again, before its audio was ready",
                )
            continue
        if (
            not live
            and recording.media_state == MediaState.READY
            and hasattr(recording, "transcript")
        ):
            continue
        _remove(request, recording, cause="cancel")

    return JsonResponse({"cancelled": True, "kept": found.is_reprocessing})


@login_required
@require_POST
def remove_refused(request: HttpRequest, case_id) -> HttpResponse:
    """Remove all refused (v1.181.0): every refused upload in the case this
    person may throw away, at once; the rest stay with their reasons."""
    case = cases.Case.objects.filter(pk=case_id, deleted_on__isnull=True).first()
    if case is None or not case.role_of(request.user):
        return HttpResponse(status=404)
    gone = 0
    for recording in case.recordings.filter(media_state=MediaState.REJECTED):
        if cases.may_throw_away(recording, request.user):
            _remove(request, recording, cause="refused")
            gone += 1
    messages.success(
        request,
        f"{gone} refused upload{'' if gone == 1 else 's'} removed."
        if gone
        else "Nothing refused was yours to remove.",
    )
    return redirect(f"{reverse('case', args=[case.pk])}?tab=recordings")


def _remove(request, recording: Recording, cause: str) -> None:
    """Take a Recording and everything it made off the disk and the database."""
    lifecycle.remove_recording(
        recording, cause=cause, actor=request.user, request=request
    )


@login_required
@require_POST
def retry(request: HttpRequest, recording_id) -> JsonResponse:
    """Try a Failed Recording again, in a Batch of its own.

    Nothing was thrown away by the failure, so the media work that already
    succeeded is not repeated: a Recording that reached Ready goes straight
    back into the line, and one that failed earlier goes through the media
    steps again from where it stopped.
    """
    recording = Recording.objects.filter(pk=recording_id).first()
    if recording is None or not cases.may_throw_away(recording, request.user):
        return JsonResponse({"error": "no such recording"}, status=404)

    job = recording.jobs.order_by("-created").first()
    if not _can_retry(recording, job):
        return JsonResponse(
            {"error": "there is nothing to try again on this recording"}, status=400
        )

    unfinished = Batch.unfinished_for(request.user)
    if unfinished is not None:
        return JsonResponse(
            {
                "error": Refusal.MESSAGES[Refusal.BATCH_IN_PROGRESS],
                "reason_class": Refusal.BATCH_IN_PROGRESS,
                "batch": str(unfinished.pk),
            },
            status=409,
        )

    if not whisperx.is_alive():
        return JsonResponse(
            {
                "error": (
                    pieces.NEEDS_THE_PIECE
                    if not pieces.transcription_installed()
                    else (
                        "Transcription is not available right now. Uploading is "
                        "paused until it is back."
                    )
                ),
                "reason_class": Refusal.SERVICE_UNREACHABLE,
            },
            status=503,
        )

    batch = Batch.objects.create(user=request.user)
    recording.batch = batch
    recording.failure_message = ""
    recording.refusal_class = ""

    if recording.media_state == MediaState.FAILED:
        # The media work stopped part way. It starts again, and the steps that
        # already produced a file are not repeated.
        recording.media_state = MediaState.CHECKING
        recording.save()
        tasks.prepare_recording.defer(recording_id=str(recording.pk))
    else:
        recording.save()
        from core import queue

        again = queue.make_job(recording)
        tasks.hand_over_job.defer(job_id=str(again.pk))

    audit.write(
        audit.Category.JOBS,
        "Batch submitted",
        actor=request.user,
        request=request,
        object_type="recording",
        object_id=recording.pk,
        object_label=recording.original_filename,
        why="retry",
    )
    return JsonResponse({"batch": str(batch.pk)})


@login_required
@require_POST
def process_again(request: HttpRequest, recording_id) -> JsonResponse:
    """Transcribe a Done Recording again, with settings a person may change.

    The old Transcript stays readable while the new one is made, and is locked
    meanwhile: a Correction to text that is about to be replaced would be lost
    without anybody being told. Cancelling unlocks it untouched.
    """
    recording = Recording.objects.filter(pk=recording_id).first()
    if recording is None or not cases.may_throw_away(recording, request.user):
        return JsonResponse({"error": "no such recording"}, status=404)
    if not hasattr(recording, "transcript"):
        return JsonResponse(
            {"error": "this recording has no transcript to replace"}, status=400
        )
    if (
        recording.media_state == MediaState.PREPARING
        or recording.jobs.filter(state__in=JobState.LIVE).exists()
    ):
        # Not while a Job runs (v1.131.0): the page hides the button, and the
        # endpoint refuses too, so no second Job joins the first's. Nor while
        # its audio is being made again, before there is a Job (v1.288.0).
        return JsonResponse(
            {"error": "This recording is being transcribed; wait for it to finish."},
            status=409,
        )

    # A Process again pressed while the person's own Process again Batch is
    # still going joins that Batch (v1.288.0): three cameras had meant three
    # waits, each with somebody watching for the moment to press again. The
    # rule stands, one unfinished Batch a person; the Batch grows, up to the
    # office's files per Batch, which is the bound an upload has. An upload
    # Batch still refuses: its page and its download are that upload's own.
    unfinished = Batch.unfinished_for(request.user)
    if unfinished is not None and not unfinished.is_reprocessing:
        return JsonResponse(
            {
                "error": Refusal.MESSAGES[Refusal.BATCH_IN_PROGRESS],
                "reason_class": Refusal.BATCH_IN_PROGRESS,
                "batch": str(unfinished.pk),
            },
            status=409,
        )
    if unfinished is not None:
        per_batch = settings_store.files_per_batch()
        if unfinished.recordings.exclude(pk=recording.pk).count() >= per_batch:
            return JsonResponse(
                {
                    "error": Refusal.MESSAGES[Refusal.BATCH_FULL].format(
                        limit=per_batch,
                        recordings="recording" if per_batch == 1 else "recordings",
                    ),
                    "reason_class": Refusal.LIMIT_EXCEEDED,
                    "batch": str(unfinished.pk),
                },
                status=409,
            )

    if not whisperx.is_alive():
        return JsonResponse(
            {
                "error": (
                    pieces.NEEDS_THE_PIECE
                    if not pieces.transcription_installed()
                    else (
                        "Transcription is not available right now. Uploading is "
                        "paused until it is back."
                    )
                ),
                "reason_class": Refusal.SERVICE_UNREACHABLE,
            },
            status=503,
        )

    try:
        wanted = json.loads(request.body or b"{}")
    except json.JSONDecodeError:
        wanted = {}

    # The settings come pre-filled from the Recording and a person may change
    # any of them before submitting.
    # Each field cut at its own column's width (v1.132.0): the language had
    # been cut at 500 where the column is 10, a crash that left a Batch.
    for field, key, most in (
        ("spoken_language", "language", 10),
        ("context", "context", 500),
    ):
        if key in wanted:
            setattr(recording, field, str(wanted.get(key) or "")[:most])
    if "diarize" in wanted:
        recording.diarize = bool(wanted["diarize"])
    if "translate" in wanted:
        recording.translate = bool(wanted["translate"])
    if "vocabulary" in wanted:
        recording.vocabulary = [
            line.strip()
            for line in str(wanted.get("vocabulary") or "").splitlines()
            if line.strip()
        ]

    joined = unfinished is not None
    batch = unfinished or Batch.objects.create(user=request.user, is_reprocessing=True)
    recording.batch = batch
    # Preparing, because the audio the model hears is made again first. Handing
    # back the file prepared at upload would mean a Recording could never be
    # improved by a change to how audio is prepared, which is exactly what a
    # person pressing this button is often trying to do.
    recording.media_state = MediaState.PREPARING
    recording.save()

    tasks.prepare_audio_again.defer(recording_id=str(recording.pk))

    audit.write(
        audit.Category.JOBS,
        "Batch submitted",
        actor=request.user,
        request=request,
        object_type="recording",
        object_id=recording.pk,
        object_label=recording.original_filename,
        why=(
            "process again, added to the batch in progress"
            if joined
            else "process again"
        ),
        diarize=recording.diarize,
        translate=recording.translate,
    )
    if not joined:
        return JsonResponse({"batch": str(batch.pk)})
    # Said on the Batch page the person lands on, and in the answer.
    added = ADDED_TO_BATCH.format(count=_going_in(batch))
    messages.info(request, added)
    return JsonResponse({"batch": str(batch.pk), "added": added})


# What a person is told when a Process again joins the Batch they have going.
ADDED_TO_BATCH = (
    "Added to the batch you have in progress: {count} recordings being processed again."
)


def _going_in(batch: Batch) -> int:
    """How many of a Batch's Recordings have not ended: still being
    prepared, or with a Job queued or running."""
    from core.jobs import Job

    going = set(
        batch.recordings.filter(media_state__in=MediaState.UNFINISHED).values_list(
            "pk", flat=True
        )
    )
    going |= set(
        Job.objects.filter(batch=batch, state__in=JobState.LIVE).values_list(
            "recording_id", flat=True
        )
    )
    return len(going)


@login_required
@require_POST
def delete_recording(request: HttpRequest, recording_id) -> JsonResponse:
    """Remove one Recording and everything about it.

    There is one Delete rather than a "remove the files, keep the text" pair:
    with nothing kept past the session the two would be the same thing.
    On a Recording whose Job has not ended this is the Cancel, because
    stopping the work and keeping the half of it that arrived is not
    something anybody wants.
    """
    recording = Recording.objects.filter(pk=recording_id).select_related("user").first()
    if recording is None or not cases.may_throw_away(recording, request.user):
        return JsonResponse({"error": "no such recording"}, status=404)

    # Whose act: the uploader's own, the Case owner's on a Collaborator's
    # Recording, or an Admin's. The chapter's sources name owner and admin;
    # "case owner" is the build's word for the third.
    if recording.user_id == request.user.pk:
        cause = "owner"
    elif recording.case_id and recording.case.owner_id == request.user.pk:
        cause = "case owner"
    else:
        cause = "admin"

    live = list(recording.jobs.filter(state__in=JobState.LIVE))
    for job in live:
        for run in job.runs.exclude(service_job_id=""):
            whisperx.delete(run.service_job_id, run.lane)
        job.state = JobState.CANCELLED
        job.finished = timezone.now()
        job.save()
        audit.write(
            audit.Category.JOBS,
            "Job cancelled",
            actor=request.user,
            request=request,
            object_type="recording",
            object_id=recording.pk,
            object_label=recording.original_filename,
        )
    if live:
        cause = "cancel"

    _remove(request, recording, cause=cause)
    return JsonResponse({"deleted": True})

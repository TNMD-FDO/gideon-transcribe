"""Batches, Recordings, and Sides: what a person uploads and what it becomes.

A Batch is what somebody submits together. A Recording is one file in it. A
Side is one distinct sound source of a Recording that is transcribed on its
own, which for most recordings is the whole of it, and for a two-party phone
call is each channel.

None of this outlives the Login session that made it, unless it is in a Case.
What a person wants to keep, they put in a Case or they export.
"""

from __future__ import annotations

import uuid
from pathlib import Path

from django.conf import settings as django_settings
from django.db import models


class MediaState:
    """Where a Recording has got to, before any transcription."""

    UPLOADING = "uploading"
    CHECKING = "checking"
    PREPARING = "preparing"
    READY = "ready"
    REJECTED = "rejected"
    FAILED = "failed"

    CHOICES = [
        (UPLOADING, "Uploading"),
        (CHECKING, "Checking"),
        (PREPARING, "Preparing"),
        (READY, "Ready"),
        (REJECTED, "Rejected"),
        (FAILED, "Failed"),
    ]

    # A Batch is unfinished while any Recording in it is still on its way.
    UNFINISHED = (UPLOADING, CHECKING, PREPARING)


# A refused upload's row stays this long (v1.181.0, at the maintainer's word),
# with its reason and Remove on it, so the person sees why; then it goes by
# itself, swept hourly. Nothing of it was transcribed.
REFUSED_KEPT_DAYS = 7


class Refusal:
    """Why an upload was refused. One identifier per reason, never free text.

    The specification fixes `too_large`, `too_long`, `quota_exceeded`,
    `limit_exceeded`, `batch_in_progress`, `service_unreachable`, and
    `disk_full`, and leaves the identifiers for the format, empty-file, and
    duplicate refusals to the build. Those three are named for what they mean
    to the person who sees them.
    """

    TOO_LARGE = "too_large"
    TOO_LONG = "too_long"
    QUOTA_EXCEEDED = "quota_exceeded"
    # The wording key for the same refusal on somebody else's Case; the
    # reason class stays QUOTA_EXCEEDED.
    QUOTA_EXCEEDED_THEIRS = "quota_exceeded_theirs"
    LIMIT_EXCEEDED = "limit_exceeded"
    # The wording key for a Process again Batch that can take no more
    # (v1.288.0); the reason class stays LIMIT_EXCEEDED.
    BATCH_FULL = "batch_full"
    BATCH_IN_PROGRESS = "batch_in_progress"
    SERVICE_UNREACHABLE = "service_unreachable"
    DISK_FULL = "disk_full"

    EMPTY_FILE = "empty_file"
    ARCHIVE = "archive"
    NO_AUDIO = "no_audio"
    UNDECODABLE = "undecodable"
    # An MP4 whose index was never written: the recorder or the export
    # stopped before the end, or the file was copied while still being
    # written. Its own refusal, because the cure is another export, not
    # another format (v1.44.0).
    INCOMPLETE_FILE = "incomplete_file"
    ALREADY_UPLOADED = "already_uploaded"

    # Every refusal identifier, so that a media step can say whether what
    # went wrong was the file's fault or the app's.
    ALL = frozenset(
        {
            TOO_LARGE,
            TOO_LONG,
            QUOTA_EXCEEDED,
            LIMIT_EXCEEDED,
            BATCH_IN_PROGRESS,
            SERVICE_UNREACHABLE,
            DISK_FULL,
            EMPTY_FILE,
            ARCHIVE,
            NO_AUDIO,
            UNDECODABLE,
            INCOMPLETE_FILE,
            ALREADY_UPLOADED,
        }
    )

    # The words the person sees. The figures are filled in where a setting
    # decides them.
    MESSAGES = {
        EMPTY_FILE: "The file is empty",
        ARCHIVE: (
            "Zip files are not accepted. Choose the recordings inside it instead."
        ),
        NO_AUDIO: "This file has no audio track",
        UNDECODABLE: "The audio in this file could not be decoded",
        INCOMPLETE_FILE: (
            "This file is incomplete: its index was never written, usually "
            "because the export or the copy was cut short. Play it on your own "
            "computer; if it will not play there either, export it again from "
            "the system it came from."
        ),
        TOO_LARGE: "Over the size limit ({limit})",
        TOO_LONG: "Over the length limit ({limit})",
        ALREADY_UPLOADED: "You already have this file in your recordings as {title}",
        # Not a reason class of its own: the same refusal, worded for an
        # upload into somebody else's Case, which counts against their space.
        "quota_exceeded_theirs": (
            "This batch would go over {owner}'s storage space ({used} of "
            "{quota}), which recordings added to their case count against. "
            "Remove some files, or ask them to make room."
        ),
        QUOTA_EXCEEDED: (
            "This batch would go over your storage space ({used} of {quota}). "
            "Remove some files, or delete recordings you no longer need. IT can "
            "raise your space."
        ),
        LIMIT_EXCEEDED: (
            "A batch can hold up to {limit} files. Remove {over} to continue."
        ),
        # Not a reason class of its own: a Process again that would join a
        # Batch already holding the office's files per Batch.
        "batch_full": (
            "Your batch already holds {limit} {recordings}; wait for it to finish."
        ),
        BATCH_IN_PROGRESS: "You have a batch in progress; wait for it to finish.",
        SERVICE_UNREACHABLE: (
            "Transcription is not available right now. Try again later."
        ),
        DISK_FULL: "Uploading is paused because the server is low on space. Ask IT.",
    }


class Batch(models.Model):
    """What a person submitted together. A person has one unfinished at a time."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        "core.User", on_delete=models.CASCADE, related_name="batches"
    )
    created = models.DateTimeField(auto_now_add=True)

    # A Process again makes a Batch of one Recording, marked so that lists can
    # say "Processing again" rather than showing it as a new upload.
    is_reprocessing = models.BooleanField(default=False)

    # "Email me when this batch finishes", ticked on the Upload page; and when
    # that message went, so it is sent once and never resent.
    email_when_done = models.BooleanField(default=False)
    mail_sent_at = models.DateTimeField(null=True, blank=True)
    # Enrich with vision, ticked as one for the batch (Phase 4 chapter 5), and
    # when the second message, Vision done, went.
    vision = models.BooleanField(default=False)
    vision_mail_sent_at = models.DateTimeField(null=True, blank=True)
    # Write each recording's summary tonight, ticked as one for the batch
    # (Phase 9 chapter 5).
    summaries = models.BooleanField(default=False)

    # A Live recording's own Batch (Phase 3): one Recording, made on the
    # Record page, which never holds up the person's uploads.
    is_live = models.BooleanField(default=False)

    class Meta:
        ordering = ["-created"]

    def __str__(self) -> str:
        return f"batch {self.id} for {self.user.username}"

    @property
    def is_finished(self) -> bool:
        """Finished when nothing in it is still on its way.

        Two things count, and missing either leaves a Batch looking finished
        while it is not: a Recording still uploading, being checked or being
        prepared, and a Job still queued or running at the service. A Batch
        that only watched the first would stop being watched the moment the
        audio was ready, with the transcription still to come, and it would
        let somebody start a second Batch while the first was still running.

        A Batch with no Recordings at all is finished: everything in it was
        refused, or it never got that far.
        """
        from core.jobs import JobState

        if self.recordings.filter(media_state__in=MediaState.UNFINISHED).exists():
            return False

        return not self.jobs.filter(state__in=JobState.LIVE).exists()

    @classmethod
    def unfinished_for(cls, user) -> Batch | None:
        """The person's one unfinished upload Batch, if any.

        A Live recording's Batch is not one: a person may record while a
        batch runs and upload while a recording is transcribed.

        Two grouped questions, not two per Batch (v1.124.1): Home asked them
        of every Batch a person ever uploaded, 78 queries for 39 batches.
        The newest unfinished Batch is the one, as the walk newest-first
        used to return.
        """
        from core.jobs import Job, JobState

        mine = cls.objects.filter(user=user, is_live=False)
        held = set(
            Recording.objects.filter(
                batch__in=mine, media_state__in=MediaState.UNFINISHED
            ).values_list("batch_id", flat=True)
        )
        held |= set(
            Job.objects.filter(batch__in=mine, state__in=JobState.LIVE).values_list(
                "batch_id", flat=True
            )
        )
        if not held:
            return None
        return mine.filter(pk__in=held).first()


class Recording(models.Model):
    """One file somebody uploaded, and everything the app worked out about it."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    batch = models.ForeignKey(
        Batch, on_delete=models.CASCADE, related_name="recordings"
    )
    user = models.ForeignKey(
        "core.User", on_delete=models.CASCADE, related_name="recordings"
    )

    # Empty means the Workspace, which is where every Recording is in Phase 1
    # and where most are afterwards. A Recording with a Case survives the
    # sign-out that would have discarded it.
    case = models.ForeignKey(
        "core.Case",
        on_delete=models.PROTECT,
        related_name="recordings",
        null=True,
        blank=True,
    )

    # Both are Case fields, and both stay empty in the Workspace: a Recording
    # is given a type and a description when it is added to a Case or moved
    # into one, and either may be skipped.
    recording_type = models.CharField(max_length=60, blank=True, default="")
    description = models.TextField(blank=True, default="")
    # Assigned to and Reviewed (Phase 9 chapter 3): one team member the
    # recording was given to, and the assignee's one mark of completion.
    # Empty outside a Case, like the type.
    assigned_to = models.ForeignKey(
        "core.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="assigned_recordings",
    )
    assigned_by = models.ForeignKey(
        "core.User", on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    assigned_on = models.DateTimeField(null=True, blank=True)
    reviewed_by = models.ForeignKey(
        "core.User", on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    reviewed_on = models.DateTimeField(null=True, blank=True)
    reviewed_nothing_to_note = models.BooleanField(default=False)

    # The title starts as the file name without its extension and can be
    # changed. The original name stays, because it is the only way to
    # recognise a recording after it is discarded.
    title = models.CharField(max_length=300)
    original_filename = models.CharField(max_length=400)
    # Enrich with vision (Phase 4 chapter 5): the upload page's tick, or a
    # press on the case page; means nothing for a sound recording.
    vision_wanted = models.BooleanField(default=False)
    # Summaries tonight (Phase 9 chapter 5): the upload page's tick, or the
    # case page's offer; the Summary is written in the overnight window.
    summary_wanted = models.BooleanField(default=False)

    size_bytes = models.BigIntegerField(default=0)
    # Everything under the Recording's folder, measured when a file lands
    # or goes and once a night (v1.134.0); empty until measured once. The
    # quota, Home, the Cases page and the Status page sum this column
    # instead of walking the disk in a request.
    on_disk_bytes = models.BigIntegerField(null=True, blank=True)
    sha256 = models.CharField(max_length=64, blank=True, default="", db_index=True)
    duration_seconds = models.FloatField(null=True, blank=True)

    media_state = models.CharField(
        max_length=20, choices=MediaState.CHOICES, default=MediaState.UPLOADING
    )
    playback_ready = models.BooleanField(default=False)
    # How many times the minute sweep has asked for the copy again after the
    # first making died (v1.132.0, migration 0079); three at most.
    playback_tries = models.IntegerField(default=0)

    refusal_class = models.CharField(max_length=40, blank=True, default="")
    failure_message = models.CharField(max_length=300, blank=True, default="")

    # The raw ffprobe output, kept for the Provenance. It is a fact about the
    # file, not content.
    probe = models.JSONField(default=dict, blank=True)
    # The camera's burned-in stamp (Phase 4 chapter 3, the Recording's since
    # Phase 6 chapter 1): date, time, camera id, and the second it was read
    # at; null until read, an empty dict when nothing was found. Read as the
    # playback copy lands when the office says so, else with the vision.
    stamp = models.JSONField(null=True, blank=True)
    # The Recording's clock (ADR 0027, v1.164.0): the day and the second of
    # the day it started at, read from the stamp ("clock"), dragged or typed
    # by a person on the case's chronology ("hand"), or the day alone
    # ("day"); who placed it and when. Empty until read or placed. A note's
    # time of day is this plus the note's moment.
    clock_date = models.DateField(null=True, blank=True)
    clock_start = models.FloatField(null=True, blank=True)
    clock_how = models.CharField(max_length=8, blank=True, default="")
    clock_by = models.ForeignKey(
        "core.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    clock_at = models.DateTimeField(null=True, blank=True)
    # Placed by sound (v1.186.0, ADR 0027 widened): the match's strength and
    # the placed video its sound followed; empty for every other way.
    clock_strength = models.FloatField(null=True, blank=True)
    clock_follows = models.ForeignKey(
        "self",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )

    # A Live recording's facts (Phase 3): when it started, its sources, the
    # browser, the pauses, how it ended, and the sidecar upload its pieces
    # went into. Empty for an uploaded Recording. Facts about the recording,
    # never content.
    live = models.JSONField(null=True, blank=True)

    # While a Live recording ran: the moments a person was tapped as they
    # started talking (a moment and a name), from which the Transcript's
    # Speakers are named; and the Marks (a moment and an optional word). A
    # Mark's word is content and is never in a row or a message.
    speaker_taps = models.JSONField(default=list, blank=True)
    marks = models.JSONField(default=list, blank=True)

    # A Dictation (Phase 3): kept past sign-out on its own, in no Case unless
    # added to one, on its own clock (last_used) while it has no Case.
    is_dictation = models.BooleanField(default=False)
    last_used = models.DateTimeField(null=True, blank=True)
    # "Automatically write and include the memo" (v1.263.0): ticked on the
    # New recording page before Record, for a recording kept on its own. Its
    # memo or summary is asked for once, as the Transcript lands, as the
    # press on My recordings would ask.
    memo_wanted = models.BooleanField(default=False)
    # "Then send it to" (v1.264.0): the colleague named on the New recording
    # page before Record, for a recording kept on its own. Set while the
    # sending is still to come; emptied once it is sent, or when the person
    # says not to ("Stop, do not send", "Do not send"). When it could not be
    # sent, the reason, in the person's words, stays beside it until they
    # have seen to it.
    send_to = models.ForeignKey(
        "core.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    send_problem = models.CharField(max_length=200, blank=True, default="")
    # The person's own Folder under Recorded here (v1.266.0): sorting only.
    # Removing the Folder empties this; nothing else changes. (`folder`, below,
    # is where the Recording's bytes live, which is another thing.)
    sort_folder = models.ForeignKey(
        "core.RecordingFolder",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="recordings",
    )

    @property
    def is_live(self) -> bool:
        return bool(self.live)

    # What the person chose, recorded per Recording at submission and copied
    # onto the Job, so the Provenance names exactly what was used.
    diarize = models.BooleanField(default=False)
    speakers_exactly = models.IntegerField(null=True, blank=True)
    speakers_between = models.JSONField(null=True, blank=True)
    translate = models.BooleanField(default=False)
    spoken_language = models.CharField(max_length=10, blank=True, default="")
    vocabulary = models.JSONField(default=list, blank=True)
    context = models.CharField(max_length=500, blank=True, default="")
    model = models.CharField(max_length=40, blank=True, default="")
    preprocessing = models.CharField(max_length=20, default="standard")

    # What the analysis found.
    is_two_channel_call = models.BooleanField(default=False)
    tracks_found = models.IntegerField(default=0)
    tracks_distinct = models.IntegerField(default=0)

    # When the Discard marked this Recording, set before anything is
    # removed, so that a crash half way through leaves the mark: the next
    # minute finishes it, and the daily sweeper finishes anything that has
    # been marked for more than an hour.
    discarding_since = models.DateTimeField(null=True, blank=True)

    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created"]

    def __str__(self) -> str:
        return f"{self.title} ({self.id})"

    @property
    def folder(self) -> Path:
        """Where this Recording's bytes live. Ids only, never a name.

        A Recording in a Case sits under that Case, so moving one into a Case
        is a folder rename and nothing more. Renaming the Case moves nothing,
        because the path carries the Case's id and not its name.
        """
        if self.case_id:
            return (
                Path(django_settings.DATA_DIR)
                / "cases"
                / str(self.case_id)
                / str(self.id)
            )
        return django_settings.SCRATCH_DIR / str(self.user_id) / str(self.id)

    @property
    def original_path(self) -> Path:
        suffix = Path(self.original_filename).suffix.lower()
        return self.folder / f"original{suffix}"

    @property
    def waveform_path(self) -> Path:
        return self.folder / "waveform.json"

    def playback_path(self) -> Path | None:
        """The one file the player is given, whichever shape it took."""
        for suffix in (".mp4", ".m4a"):
            candidate = self.folder / f"playback{suffix}"
            if candidate.exists():
                return candidate
        return None

    def disk_bytes(self) -> int:
        """Everything on disk for this Recording, which is what a quota counts:
        the figure kept on the row, measured now if it never was."""
        if self.on_disk_bytes is None:
            return self.measure_disk()
        return self.on_disk_bytes

    def measure_disk(self) -> int:
        """Walk this one Recording's folder and keep the figure on the row.

        Called where a file lands or goes (the pipeline, a Clip, a stretch,
        the upload) and once a night for everything; a request never walks.
        """
        total = 0
        if self.folder.exists():
            total = sum(
                path.stat().st_size for path in self.folder.rglob("*") if path.is_file()
            )
        if total != self.on_disk_bytes:
            self.on_disk_bytes = total
            if self.pk:
                type(self).objects.filter(pk=self.pk).update(on_disk_bytes=total)
        return total


def summed_disk_bytes(recordings) -> int:
    """The kept sizes of these Recordings in one query, after measuring any
    that never were (the rows from before v1.134.0, once each)."""
    for one in recordings.filter(on_disk_bytes__isnull=True):
        one.measure_disk()
    total = recordings.aggregate(total=models.Sum("on_disk_bytes"))["total"]
    return total or 0


class Side(models.Model):
    """One distinct sound source of a Recording, transcribed on its own.

    Most Recordings have one. A two-party call has one per channel, and a file
    with genuinely different audio tracks has one per track, so that nothing on
    any track is missed.
    """

    WHOLE = "whole"
    CHANNEL = "channel"
    TRACK = "track"

    KINDS = [
        (WHOLE, "the whole recording"),
        (CHANNEL, "one channel of a two-channel call"),
        (TRACK, "one audio track"),
    ]

    recording = models.ForeignKey(
        Recording, on_delete=models.CASCADE, related_name="sides"
    )
    number = models.IntegerField()
    kind = models.CharField(max_length=10, choices=KINDS, default=WHOLE)

    # What a person reads: "Side 1", "Track 2", or nothing at all for a
    # recording with one side.
    name = models.CharField(max_length=40, blank=True, default="")

    class Meta:
        ordering = ["recording", "number"]
        constraints = [
            models.UniqueConstraint(
                fields=["recording", "number"], name="one_number_per_side"
            )
        ]

    def __str__(self) -> str:
        return self.name or f"side {self.number}"

    @property
    def asr_path(self) -> Path:
        """The prepared audio the WhisperX service is sent: 16 kHz, mono, PCM."""
        return self.recording.folder / f"asr-side{self.number}.wav"

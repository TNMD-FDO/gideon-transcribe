"""Jobs, Runs, and the Transcript they produce.

Two lines exist by design and their units differ. The app's Job is one
Recording; the WhisperX service's job is one Side, which the app calls a Run. A
Job holds one Run per Side, and the Runs' Segments are merged into the one
Transcript by time.

The app keeps its own Queue only for what the service cannot know: Batches, the
one-Batch rule, the order of a Recording's Sides, the keep-alive rule, and what
users see. Nothing is held back and nothing is reordered.
"""

from __future__ import annotations

import uuid

from django.conf import settings
from django.db import models


class JobState:
    QUEUED = "queued"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"
    CANCELLED = "cancelled"

    CHOICES = [
        (QUEUED, "Queued"),
        (RUNNING, "Running"),
        (DONE, "Done"),
        (FAILED, "Failed"),
        (CANCELLED, "Cancelled"),
    ]

    LIVE = (QUEUED, RUNNING)


class Reason:
    """Why a Job failed. The service's nine classes pass through unchanged.

    The app adds its own for the things the service cannot know about.
    """

    # The service's, from its contract.
    BAD_INPUT = "bad_input"
    TOO_LARGE = "too_large"
    TOO_LONG = "too_long"
    MODEL_UNAVAILABLE = "model_unavailable"
    GPU_ERROR = "gpu_error"
    TIMEOUT = "timeout"
    CANCELLED = "cancelled"
    SERVICE_RESTARTED = "service_restarted"
    INTERNAL = "internal"

    # The app's own.
    MEDIA_FAILED = "media_failed"
    SERVICE_UNREACHABLE = "service_unreachable"
    SERVICE_REFUSED = "service_refused"
    RESULT_EXPIRED = "result_expired"
    MERGE_FAILED = "merge_failed"
    # The service's two more from 0.8.0, met at the hand-over (v1.163.1): a
    # container of its own was not answering. Held and tried again for a
    # while before they are a failure.
    RECOGNISER_UNAVAILABLE = "recogniser_unavailable"
    DIARIZER_UNAVAILABLE = "diarizer_unavailable"

    # One plain message each, for the person; the class itself is for Admins.
    MESSAGES = {
        BAD_INPUT: "The audio in this recording could not be read.",
        TOO_LARGE: "This recording is too large for the transcription service.",
        TOO_LONG: "This recording is too long for the transcription service.",
        MODEL_UNAVAILABLE: ("The transcription models are not installed. Contact IT."),
        GPU_ERROR: "The transcription service's card faulted. Try again.",
        TIMEOUT: "Transcription took longer than allowed and was stopped.",
        CANCELLED: "Cancelled.",
        SERVICE_RESTARTED: (
            "The transcription service restarted while this was running."
        ),
        INTERNAL: "The transcription service failed. Contact IT.",
        MEDIA_FAILED: "This recording could not be prepared for transcription.",
        SERVICE_UNREACHABLE: (
            "The transcription service could not be reached. Try again later."
        ),
        SERVICE_REFUSED: ("The transcription service refused this app. Contact IT."),
        RESULT_EXPIRED: (
            "The transcript was not collected in time and is gone. Try again."
        ),
        MERGE_FAILED: "The transcript could not be stored. Try again.",
        RECOGNISER_UNAVAILABLE: (
            "The recogniser did not answer for half an hour. Check that its "
            "container is running."
        ),
        DIARIZER_UNAVAILABLE: (
            "The diarizer did not answer for half an hour. Check that its "
            "container is running."
        ),
    }

    # While one of these holds a hand-over, the row says it is waiting.
    WAITING_WORDS = {
        SERVICE_UNREACHABLE: "Waiting for the transcription service",
        RECOGNISER_UNAVAILABLE: "Waiting for the recogniser",
        DIARIZER_UNAVAILABLE: "Waiting for the diarizer",
    }


# What the service reports, and the plain words a person reads instead.
STEPS = {
    "loading model": "Loading the model",
    "transcribing": "Transcribing",
    "aligning": "Aligning words",
    "diarizing": "Separating speakers",
    "finishing": "Finishing",
}
MERGING = "Merging sides"

# A Job's kind (v1.94.0): "" for a transcription, SPEAKERS for the pass over
# a whole Live recording that matches the speakers across its stretches.
SPEAKERS = "speakers"


class Job(models.Model):
    """One Recording's pass through the Queue, made the moment it is Ready."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    recording = models.ForeignKey(
        "core.Recording", on_delete=models.CASCADE, related_name="jobs"
    )
    batch = models.ForeignKey(
        "core.Batch", on_delete=models.CASCADE, related_name="jobs"
    )

    state = models.CharField(
        max_length=20, choices=JobState.CHOICES, default=JobState.QUEUED
    )
    # "" for a transcription; SPEAKERS for the pass at Stop over a whole
    # Live recording, which writes no words and only re-labels the Segments
    # the stretches made (v1.94.0, migration 0064).
    kind = models.CharField(max_length=20, blank=True, default="")
    merging = models.BooleanField(default=False)
    # More Runs are still to come (a Live recording being transcribed in
    # stretches while it records), so the Runs that are done are not merged
    # yet. Closed by the last stretch, at Stop.
    open = models.BooleanField(default=False)

    failure_class = models.CharField(max_length=40, blank=True, default="")

    created = models.DateTimeField(auto_now_add=True)
    started = models.DateTimeField(null=True, blank=True)
    finished = models.DateTimeField(null=True, blank=True)
    # A hand-over held because the service or one of its containers was not
    # answering (v1.163.1): when the holding began. The minute sweep hands
    # the Job over again until it goes through, or until it has been held
    # for queue.HOLD_LIMIT and fails with the reason in failure_class.
    held_since = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["created"]
        indexes = [models.Index(fields=["state"])]
        constraints = [
            # One live transcription Job per recording, the database's rule
            # (v1.131.0): two makers can arrive together.
            models.UniqueConstraint(
                fields=["recording"],
                condition=models.Q(state__in=("queued", "running"), kind=""),
                name="one_live_job_per_recording",
            )
        ]

    def __str__(self) -> str:
        return f"job {self.id} for {self.recording_id}"

    @property
    def is_live(self) -> bool:
        return self.state in JobState.LIVE

    @property
    def in_stretches(self) -> bool:
        """Whether this Job's Runs are stretches rather than whole Sides."""
        return self.runs.filter(stretch__gt=0).exists()

    @property
    def is_speakers_pass(self) -> bool:
        return self.kind == SPEAKERS

    @property
    def failure_message(self) -> str:
        return Reason.MESSAGES.get(self.failure_class, "")

    @property
    def step(self) -> str:
        """The plain words a person reads while this Job runs.

        A Recording with more than one Side says which Side it is on, because
        otherwise the progress appears to go backwards when the second Side
        starts.
        """
        if self.merging:
            return MERGING
        running = self.runs.filter(state="running").order_by("side__number").first()
        if running is None:
            return ""

        step = STEPS.get(running.stage or "", "")
        if step == "Transcribing" and running.percent is not None:
            step = f"Transcribing {running.percent:.0f}%"

        total = self.runs.count()
        if total > 1:
            return f"Side {running.side.number} of {total}: {step}"
        return step


class Run(models.Model):
    """One Side's pass through the WhisperX service."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    job = models.ForeignKey(Job, on_delete=models.CASCADE, related_name="runs")
    side = models.ForeignKey("core.Side", on_delete=models.CASCADE)

    # The service's own id for this Run, and the reference it knows it by. The
    # reference is this Run's id, which is what makes a repeated submission
    # return the job that already exists rather than a second one.
    service_job_id = models.CharField(max_length=64, blank=True, default="")
    # Which copy of the service holds it: "" for the batch service, "fast"
    # for the fast lane. Asked for at hand-over and kept, so a poll, a fetch,
    # and a delete go to the copy that has the job.
    lane = models.CharField(max_length=10, blank=True, default="")
    # A stretch of a Live recording transcribed while it records (Phase 3,
    # step five): which stretch, where it starts in the recording, and how
    # long it is. Zero and zero for a Run over the whole Side.
    stretch = models.IntegerField(default=0)
    offset_seconds = models.FloatField(default=0.0)
    seconds = models.FloatField(default=0.0)

    state = models.CharField(max_length=20, default="pending")
    stage = models.CharField(max_length=30, blank=True, default="")
    percent = models.FloatField(null=True, blank=True)
    position = models.IntegerField(null=True, blank=True)
    audio_minutes_ahead = models.FloatField(null=True, blank=True)

    failure_class = models.CharField(max_length=40, blank=True, default="")
    # Polls in a row at which the service did not list this Run (v1.131.0).
    missing_polls = models.IntegerField(default=0)

    submitted = models.DateTimeField(null=True, blank=True)
    finished = models.DateTimeField(null=True, blank=True)

    # Everything the service echoed back, kept for the Provenance.
    settings_used = models.JSONField(default=dict, blank=True)
    service_versions = models.JSONField(default=dict, blank=True)
    timings = models.JSONField(default=dict, blank=True)

    @property
    def audio_path(self):
        """What is sent to the service: the Side's prepared file, or, for a
        stretch, the stretch's own cut of it."""
        if self.stretch:
            from core import live

            return live.stretch_path(self.job.recording, self.stretch, self.side.number)
        return self.side.asr_path

    class Meta:
        ordering = ["side__number"]
        indexes = [models.Index(fields=["state"])]

    def __str__(self) -> str:
        return f"run {self.id} of {self.job_id}"


class Transcript(models.Model):
    """What a Job produced: one per Recording, replaced by a Process again."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    recording = models.OneToOneField(
        "core.Recording", on_delete=models.CASCADE, related_name="transcript"
    )
    job = models.ForeignKey(Job, on_delete=models.SET_NULL, null=True, blank=True)

    created = models.DateTimeField(auto_now_add=True)

    # What the service ran and why, which is what the viewer's markers and the
    # export notices are built from.
    task_run = models.CharField(max_length=20, blank=True, default="")
    task_reason = models.CharField(max_length=30, blank=True, default="")
    language = models.CharField(max_length=10, blank=True, default="")
    language_probability = models.FloatField(null=True, blank=True)
    language_mixed = models.BooleanField(default=False)
    detection = models.JSONField(default=dict, blank=True)

    word_timestamps = models.BooleanField(default=False)
    word_timestamps_reason = models.CharField(max_length=30, blank=True, default="")

    # How many Segments the two Sides of a call said together, which the app
    # shows once rather than twice. Said out loud in the viewer and on every
    # export, because the app never quietly decides what a transcript shows.
    shared_segments = models.IntegerField(default=0)

    # Every setting the service echoed, its version, and its pins.
    provenance = models.JSONField(default=dict, blank=True)
    # The renames and merges made in the viewer, newest last: what was
    # renamed to what and which Segments moved, so the last can be undone
    # exactly. Kept to the last twenty; nothing here reaches the audit log,
    # since a Speaker's name is on the never-logged list.
    speaker_changes = models.JSONField(default=list, blank=True)
    # Listen again (Phase 5 chapter 2, v1.283.0): the Speakers whose lines a
    # person moved and whom the voice step is to read again, and what the
    # last listening did, as names and counts. Never a vector: those stay
    # on the Person and on the run. {"state", "names", "asked", "by",
    # "tries", "more", "told", "finished"}; empty when nothing was asked.
    voices_again = models.JSONField(default=dict, blank=True)
    # Every name teaches a voice (Phase 5 chapter 2, v1.318.0): for a
    # Recording in a Case, one vector per Speaker label where no run of the
    # Speaker check keeps them, and when the voice step listened to the
    # whole recording. {"prints": {label: {"vector", "lines", "seconds"}},
    # "heard": stamp, "why": "" or "no_audio", "failed": stamp}. Under
    # ADR 0021's decision 5 as noted 2026-12-28: emptied when Remember
    # voices across a case goes off, deleted with the Recording, never
    # logged, never exported.
    kept_voices = models.JSONField(default=dict, blank=True)
    # What people have said about the app's labels on this Transcript
    # (Phase 5 chapter 3, "Manage speakers, line by line", v1.286.0):
    # {"cant": [label, ...]} the Speakers somebody heard and could not place
    # ("I can't tell who this is"), and {"not": {label: [name, ...]}} whom a
    # label is not, from lines answered no. Names, so never in the audit
    # log; a label with no line left is read as absent.
    speakers_said = models.JSONField(default=dict, blank=True)
    # The seconds where the picture or the sound changes sharply, from the
    # scan, kept once per Transcript for the picture record's cut (Phase 4
    # chapter 6); null until scanned.
    change_points = models.JSONField(null=True, blank=True)
    # The camera's burned-in stamp lived here until v1.58.0; it is the
    # Recording's now (Phase 6 chapter 1), so a Process again keeps it.
    # Prepared (Phase 4 chapter 7): the picture record and the Digest made,
    # by themselves as the transcript landed, on first use, or on purpose
    # from the case. The state, its count as it goes, and when it ended.
    prepare_state = models.CharField(max_length=10, blank=True, default="")
    prepare_reason = models.CharField(max_length=40, blank=True, default="")
    prepare_done = models.IntegerField(default=0)
    prepare_total = models.IntegerField(default=0)
    prepare_started = models.DateTimeField(null=True, blank=True)
    prepared_at = models.DateTimeField(null=True, blank=True)
    # The Digest's forced cuts (v1.53.0): the ids of the Segments before which
    # a window is split, added whenever a part came back cut off at the cap.
    digest_splits = models.JSONField(default=list, blank=True)
    # One reading (Phase 9 chapter 6, v1.163.0): this Transcript's share of a
    # Reading as the Case Chat renders it (the words, the Digest, the notes),
    # kept here so the case page's strip sums stored figures and renders
    # nothing to draw. Counted at the landing and whenever stale: never
    # counted, cleared by a Correction or a translation, or a Digest newer
    # than the count.
    reading_tokens = models.IntegerField(default=0)
    reading_made_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created"]

    def __str__(self) -> str:
        return f"transcript of {self.recording_id}"


class Segment(models.Model):
    """One stretch of speech. The Transcript is these, in order."""

    transcript = models.ForeignKey(
        Transcript, on_delete=models.CASCADE, related_name="segments"
    )
    # Set null, never cascade (v1.131.0, migration 0078): a Side deletion
    # had emptied a Transcript through this link.
    side = models.ForeignKey("core.Side", on_delete=models.SET_NULL, null=True)

    start = models.FloatField()
    end = models.FloatField()
    text = models.TextField()

    # The name a person reads, already renamed from the engine's own labels.
    speaker = models.CharField(max_length=60, blank=True, default="")

    # What the engine called this voice, kept beside the name because an
    # export's Appearances table prints both and a rename must not lose the
    # label the Provenance refers to.
    speaker_label = models.CharField(max_length=60, blank=True, default="")

    # Word timings, when the language could be aligned. A word the aligner
    # could not place keeps its word and loses its times.
    words = models.JSONField(default=list, blank=True)

    # The language the line was said in, as the service heard it (ADR 0025,
    # v1.162.0): a code such as "es" or "en", "" when the service gave none
    # (the Whisper path, which reads one language for the whole Run).
    language = models.CharField(max_length=8, blank=True, default="")
    # The English the chat engine wrote from the words as spoken (ADR 0026,
    # v1.162.0), kept beside them: "" for a line said in English and for a
    # line not yet written. `english_of` is a short hash of the spoken text
    # the English came from, so a Correction leaves the line stale and the
    # next run writes it again. Every reader takes the English when there
    # is one, else the words as spoken (core.translation.reading).
    english = models.TextField(blank=True, default="")
    english_of = models.CharField(max_length=16, blank=True, default="")

    # Somebody changed the text. The viewer marks it and exports say so, so
    # that machine text and human text are never confused for one another.
    corrected = models.BooleanField(default=False)
    # How near the line's own words sit to its speaker's voice print, a
    # cosine from the Speaker check's voice step (v1.142.0): the Speakers
    # page's samples are the nearest lines. A score, never a voice; cleared
    # when the line changes hands by hand, refilled while the run's vectors
    # last.
    voice_fit = models.FloatField(null=True, blank=True)
    # The clock verdict (ADR 0022, v1.151.0): None when the audio agrees
    # with this line's clock; else the bound in seconds, where the sound is
    # ("to", "hole") and the block it belongs to, as clock_check writes it.
    clock = models.JSONField(null=True, blank=True)
    # Doubtful words (Phase 1 chapter 7, v1.279.0): None on almost every
    # line; else the mark the service's catch left on a Recording whose
    # audio the recogniser could not follow, as core.doubt reads it:
    # "repeated" (how many times the line's words were written, of which
    # one is kept), "unclear" (the line's piece is Unclear audio) and
    # "piece" (which piece of audio the line came from).
    doubt = models.JSONField(null=True, blank=True)
    # A Checked line (Phase 5 chapter 3, "Naming line by line", v1.284.0): a
    # person has said, for this line itself, whose it is: a yes to it line by
    # line, the line pressed to begin, a line given singly or among lines
    # ticked. False for a line that took its name with its whole Speaker, and
    # cleared when the line changes hands in any way that is not a person's
    # answer for it. A count for people; nothing waits on it.
    checked = models.BooleanField(default=False)

    # A person's own line under this one (Phase 8 chapter 2): the words, who
    # last wrote them, when they last changed. Never the assistant's, never
    # in a plain export, a caption or a Clip.
    note = models.TextField(max_length=2000, blank=True, default="")
    note_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    note_changed = models.DateTimeField(null=True, blank=True)
    # To check (Phase 10 chapter 1, v1.164.0): a question for a colleague on
    # the note, pressed on or off by anyone on the case from the case's
    # chronology, as the incident's events carry it.
    note_to_check = models.BooleanField(default=False)
    # Where the note came from when a person accepted it from a proposed
    # event or a comparison's finding (Phase 10 chapter 4, v1.168.0): the
    # source, the why and what it rested on, so the pill, the why line and
    # the AI notice survive. Empty for a note a person typed.
    note_from = models.JSONField(default=dict, blank=True)

    # The other Side said the same words at the same moment, which is what a
    # phone system's recorded announcement does: both parties hear it, so both
    # Sides transcribe it. This one is the second copy. It is kept, and left
    # out of the reading, the exports, and the search, while its twin is named
    # for both Sides. Nothing is deleted and the transcript says how many.
    same_as_other_side = models.BooleanField(default=False)

    class Meta:
        ordering = ["start", "id"]
        indexes = [models.Index(fields=["transcript", "start"])]

    def __str__(self) -> str:
        return f"{self.start:.1f}-{self.end:.1f}"

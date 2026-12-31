"""The AI assistant: Summary, Chat, and Speaker suggestions.

Three features, each run only when a user asks from the viewer, each working
from one Transcript and nothing else, each arriving whole. The calls run on
llm-worker, the one container on the engine's network; the pages poll. What
is stored lives as long as the Recording does: for the Login session in a
Workspace, and with the Case in a Case. Nothing typed, asked, or answered is
ever logged; the audit row is metadata only.
"""

from __future__ import annotations

import hashlib
import json
import logging
import math
import time
import uuid
from urllib.parse import urlparse

from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

from core import audit, engine, expectation, prompts, settings_store

log = logging.getLogger("transcribe.assistant")

QUEUED, RUNNING, DONE, FAILED = "queued", "running", "done", "failed"
STATES = [(QUEUED, "queued"), (RUNNING, "running"), (DONE, "done"), (FAILED, "failed")]
# A Summary waiting for the overnight window (Phase 9 chapter 5); the Summary's
# own list, so no other model's choices move.
TONIGHT = "tonight"
SUMMARY_STATES = STATES + [(TONIGHT, "tonight")]

# Starting values for the build gate, held in code, never settings: the time
# limits in seconds (doubled while the model may think), and the sampling.
TIME_LIMITS = {
    "summary": 300,
    "chat_turn": 120,
    "speaker_suggestions": 180,
    "moment": 120,
    "translation": 300,
}
SAMPLING = {"temperature": 0.3, "top_p": 0.9}
SUGGESTION_SAMPLING = {"temperature": 0.0, "top_p": 1.0}

# While the model may think, its thinking is billed against the same answer
# budget, so the cap is raised by this much to leave the answer its room: about
# a minute and a half of thinking on the Local engine, inside the doubled time
# limits. A small model thinks at length; when the whole budget still goes on
# thinking the answer is empty, and the page says so rather than "cut short".
THINKING_ALLOWANCE = 8000
# The reason word the page shows for that case; the audit row keeps llm_error.
THOUGHT_AWAY = "llm_thought_it_away"
THOUGHT_IT_AWAY = (
    "The model spent its whole budget thinking and never began the answer. "
    'Turn off "Let the model think before answering" on the AI assistant '
    "settings page, or try again."
)

# Templates ---------------------------------------------------------------------------


class PromptTemplate(models.Model):
    """An Admin-editable instruction: Ground rules, Chat, Speaker suggestions, Case
    chat."""

    GROUND_RULES, CHAT, SUGGESTIONS = "ground_rules", "chat", "suggestions"
    CASE_CHAT = "case_chat"
    CASE_CHAT_SELECT = "case_chat_select"
    MOMENT = "moment"
    DIGEST = "digest"
    SPEAKER_CHECK = "speaker_check"
    INCIDENT_EVENTS = "incident_events"
    # Proposed events by what the recording is (v1.259.0): the case's run
    # reads a call, an interview and any other sound recording each under
    # its own instruction; the one above stays the camera's.
    EVENTS_CALL = "events_call"
    EVENTS_INTERVIEW = "events_interview"
    EVENTS_SOUND = "events_sound"
    INCIDENT_MEMO = "incident_memo"
    MEMO_SHEET = "memo_sheet"
    INCIDENT_CHAT = "incident_chat"
    COMPARISON = "comparison"
    TRANSLATION = "translation"
    DEFAULTS = {
        GROUND_RULES: ("Ground rules", prompts.GROUND_RULES),
        CHAT: ("Chat", prompts.CHAT),
        SUGGESTIONS: ("Speaker suggestions", prompts.SUGGESTIONS),
        CASE_CHAT: ("Case chat", prompts.CASE_CHAT),
        CASE_CHAT_SELECT: ("Case chat: which recordings", prompts.CASE_CHAT_SELECT),
        MOMENT: ("Moment", prompts.MOMENT),
        DIGEST: ("Digest", prompts.DIGEST),
        SPEAKER_CHECK: ("Speaker check", prompts.SPEAKER_CHECK),
        INCIDENT_EVENTS: ("Proposed events", prompts.INCIDENT_EVENTS),
        EVENTS_CALL: ("Proposed events: calls", prompts.EVENTS_CALL),
        EVENTS_INTERVIEW: ("Proposed events: interviews", prompts.EVENTS_INTERVIEW),
        EVENTS_SOUND: (
            "Proposed events: other sound recordings",
            prompts.EVENTS_SOUND,
        ),
        INCIDENT_MEMO: ("Incident memo", prompts.INCIDENT_MEMO),
        MEMO_SHEET: ("Memo facts sheet", prompts.MEMO_SHEET),
        INCIDENT_CHAT: ("Incident chat", prompts.INCIDENT_CHAT),
        COMPARISON: ("Comparison", prompts.COMPARISON),
        TRANSLATION: ("Translation instructions", prompts.TRANSLATION),
    }

    key = models.CharField(max_length=30, unique=True)
    text = models.TextField()
    version = models.IntegerField(default=1)
    updated = models.DateTimeField(auto_now=True)
    # The hash of the shipped wording this row last took (made, reset, or
    # followed), so an upgrade can tell an unedited copy from the office's
    # own words (v1.53.0): unedited, it follows the new shipped wording.
    shipped_hash = models.CharField(max_length=16, blank=True, default="")

    @property
    def name(self) -> str:
        return self.DEFAULTS[self.key][0]

    @property
    def default_text(self) -> str:
        return self.DEFAULTS[self.key][1]

    @property
    def behind(self) -> bool:
        """Whether the shipped wording changed since this copy took it: an
        edited copy the Templates page tells about, so Reset is a choice."""
        return self.shipped_hash != prompts.text_hash(self.default_text)

    @classmethod
    def named(cls, key: str) -> PromptTemplate:
        """The template, made from the chapter's wording when first asked for,
        and brought to a later release's wording while nobody has edited it."""
        default = cls.DEFAULTS[key][1]
        row, _ = cls.objects.get_or_create(
            key=key,
            defaults={
                "text": default,
                "version": 1,
                "shipped_hash": prompts.text_hash(default),
            },
        )
        row.follow_shipped()
        return row

    def follow_shipped(self) -> bool:
        """An unedited copy takes the shipped wording of this release; the
        version rises as if reset. An edited copy is left as it is."""
        default = self.default_text
        if self.text == default:
            return False
        if prompts.text_hash(self.text) != self.shipped_hash:
            return False
        self.text = default
        self.version += 1
        self.shipped_hash = prompts.text_hash(default)
        self.save(update_fields=["text", "version", "shipped_hash", "updated"])
        return True

    def save_text(self, text: str) -> None:
        """Save raises the version by one; the text is never logged."""
        self.text = text
        self.version += 1
        self.save(update_fields=["text", "version", "updated"])

    def reset(self) -> None:
        self.save_text(self.default_text)
        self.shipped_hash = prompts.text_hash(self.default_text)
        self.save(update_fields=["shipped_hash"])


# The templates the app ships: the Standard summary and one per shipped
# Recording type, each with the types it is for. Built in: editable and
# resettable on the Templates page, never deleted, and made once the first
# time they are wanted, so an office that upgrades gets them too.
SHIPPED_TEMPLATES = (
    (
        "standard",
        "Standard summary",
        "A memo to the attorney: summary, people, what happened, statements "
        "that matter, names and dates, unclear parts.",
        (),
    ),
    (
        "video",
        "Video summary",
        "A memo from the words and the picture together: summary, people, what "
        "happened, statements that matter, names and dates.",
        (),
    ),
    (
        "jail_call",
        "Jail call summary",
        "Who is speaking, statements about the case, requests, threats or pressure.",
        ("Jail call",),
    ),
    (
        "body_camera",
        "Body camera summary",
        "A memo of the encounter from the words and the picture: people, what "
        "happened, commands and rights, statements that matter.",
        ("Body camera",),
    ),
    (
        "interview",
        "Interview summary",
        "Questions and answers, the account "
        "given, admissions and changes, rights and pressure.",
        ("Interview",),
    ),
    (
        "phone_call",
        "Phone call summary",
        "Who is speaking, key points, arrangements made.",
        ("Phone call",),
    ),
    (
        "hearing",
        "Hearing summary",
        "Rulings and dates, arguments, testimony, what the defendant says, next steps.",
        ("Hearing",),
    ),
    (
        "dictation",
        "As dictated",
        "Your words typed up clean. Nothing cut, nothing added.",
        ("Dictation",),
    ),
    (
        "meeting",
        "Meeting summary",
        "What was decided, who is to do what, questions left open, what each "
        "person said.",
        ("Meeting",),
    ),
    # The kinds offered on the New recording page (v1.295.0), in the order
    # the page lists them. For no Recording type: a file that arrives as an
    # upload keeps its type's template, and these are chosen by a person.
    (
        "unit_meeting",
        "Unit meeting notes",
        "Your unit's regular meeting: what was decided and who owes what.",
        (),
    ),
    (
        "case_team_meeting",
        "Case team meeting",
        "The team on a case: where it stands and who does what next.",
        (),
    ),
    (
        "client_meeting",
        "Client meeting",
        "A sit-down with a client: what they were told and what they said.",
        (),
    ),
    (
        "witness_interview",
        "Witness interview notes",
        "Your own interview of a witness: their account, in their words.",
        (),
    ),
    (
        "training",
        "Training or presentation",
        "A training or a talk: the main points and what to do with them.",
        (),
    ),
    (
        "general_meeting",
        "General meeting",
        "Anything else: decisions and tasks, then the discussion.",
        (),
    ),
    ("letter", "Letter", "Your words, laid out as a letter.", ()),
    ("memo_to_file", "Memo to file", "Your words, under To, From, Date and Re.", ()),
    (
        "file_note",
        "File note",
        "A call, visit or hearing, talked through and sorted for the file.",
        (),
    ),
    (
        "field_notes",
        "Field notes",
        "A visit or canvass, talked through: where, who, what you saw.",
        (),
    ),
)


SHIPPED_DESCRIPTIONS = {key: line for key, _, line, _ in SHIPPED_TEMPLATES}
SHIPPED_ORDER = {key: at for at, (key, _, _, _) in enumerate(SHIPPED_TEMPLATES)}

# The line under a shipped template's name is the office's to reword
# (v1.295.0), so an upgrade replaces it only while it is still one the app
# shipped: today's, or one of these earlier ones.
FORMER_DESCRIPTIONS = {
    "dictation": (
        "The dictated words written out as the document, nothing summarised.",
    ),
}

# What a person records on the New recording page, for the question under
# the styles (v1.295.0): a meeting (in the room or on this computer) or a
# dictation. A Summary template ticked for one is a kind offered there.
OFFERED_FOR = ("meeting", "dictation")
SHIPPED_OFFERED = {
    "unit_meeting": ("meeting",),
    "case_team_meeting": ("meeting",),
    "client_meeting": ("meeting",),
    "witness_interview": ("meeting",),
    "training": ("meeting",),
    "general_meeting": ("meeting",),
    "dictation": ("dictation",),
    "letter": ("dictation",),
    "memo_to_file": ("dictation",),
    "file_note": ("dictation",),
    "field_notes": ("dictation",),
}
# "Transcript only", the one kind that is not a template: nothing is written.
NO_KIND = "none"


class SummaryTemplate(models.Model):
    """The shape a Summary takes.

    The shipped ones are built in and never deleted; an office adds its own
    with Add template. A template may be for one or more Recording types, and
    the viewer chooses it for a Recording of that type; one for no type is
    for any.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    # The shipped templates' key ("standard", "jail_call", ...); "" for an
    # office's own. What Reset to default puts back is looked up by it.
    key = models.CharField(max_length=40, blank=True, default="")
    name = models.CharField(max_length=80)
    description = models.CharField(max_length=200, blank=True, default="")
    text = models.TextField()
    version = models.IntegerField(default=1)
    enabled = models.BooleanField(default=True)
    is_default = models.BooleanField(default=False)
    built_in = models.BooleanField(default=False)
    # The Recording types this template is for, as the Recording types
    # setting names them; empty means any. A type removed from the setting
    # stays here, as a removed Role stays on a Person.
    recording_types = models.JSONField(default=list, blank=True)
    # What it is offered for on the New recording page (v1.295.0): any of
    # OFFERED_FOR, ticked on the Templates page. Empty: not offered there.
    offered_for = models.JSONField(default=list, blank=True)
    created = models.DateTimeField(auto_now_add=True)
    # The hash of the shipped wording a built-in row last took (v1.53.0);
    # empty for an office's own template. See PromptTemplate.shipped_hash.
    shipped_hash = models.CharField(max_length=16, blank=True, default="")

    class Meta:
        ordering = ["-built_in", "name"]

    @property
    def shipped_text(self) -> str:
        """What Reset to default puts back, for a shipped template."""
        if self.key == "standard":
            return prompts.STANDARD_SUMMARY
        return prompts.SHIPPED_SUMMARIES.get(self.key, "")

    def is_for(self, recording_type: str) -> bool:
        wanted = (recording_type or "").strip().lower()
        return bool(wanted) and any(
            one.strip().lower() == wanted for one in self.recording_types or []
        )

    @classmethod
    def shipped(cls) -> None:
        """Make any shipped template that is not there yet, and bring every
        unedited one to this release's wording (v1.53.0)."""
        rows = {one.key: one for one in cls.objects.filter(built_in=True)}
        for key, name, description, types in SHIPPED_TEMPLATES:
            if key in rows:
                rows[key].follow_shipped()
                continue
            text = (
                prompts.STANDARD_SUMMARY
                if key == "standard"
                else prompts.SHIPPED_SUMMARIES[key]
            )
            cls.objects.create(
                key=key,
                name=name,
                description=description,
                text=text,
                built_in=True,
                recording_types=list(types),
                offered_for=list(SHIPPED_OFFERED.get(key, ())),
                shipped_hash=prompts.text_hash(text),
                is_default=(
                    key == "standard"
                    and not cls.objects.filter(is_default=True).exists()
                ),
            )

    @classmethod
    def standard(cls) -> SummaryTemplate:
        cls.shipped()
        return cls.objects.get(built_in=True, key="standard")

    @classmethod
    def enabled_ones(cls) -> list[SummaryTemplate]:
        cls.shipped()
        return list(cls.objects.filter(enabled=True))

    @classmethod
    def for_type(cls, recording_type: str) -> list[SummaryTemplate]:
        """The Enabled templates for this type: the Default first, then by name."""
        found = [one for one in cls.enabled_ones() if one.is_for(recording_type)]
        return sorted(found, key=lambda one: (not one.is_default, one.name.lower()))

    def follow_shipped_line(self) -> bool:
        """The line under the name, brought to this release's while it is
        still one the app shipped; the office's own words are left. Not saved."""
        now = SHIPPED_DESCRIPTIONS.get(self.key)
        if not now or self.description == now:
            return False
        if self.description and self.description not in FORMER_DESCRIPTIONS.get(
            self.key, ()
        ):
            return False
        self.description = now
        return True

    @property
    def written_out(self) -> bool:
        """A shipped template that writes the dictated words out as the
        document: never given a length to fit (v1.295.0)."""
        return self.built_in and self.key in prompts.WRITTEN_OUT

    @classmethod
    def offered(cls, what: str) -> list[SummaryTemplate]:
        """The kinds the New recording page offers for a meeting or for a
        dictation (v1.295.0): the Enabled templates ticked for it, the
        shipped ones in their shipped order, then the office's own by name."""
        found = [one for one in cls.enabled_ones() if what in (one.offered_for or [])]
        return sorted(
            found,
            key=lambda one: (
                not one.built_in,
                SHIPPED_ORDER.get(one.key, 0) if one.built_in else 0,
                one.name.lower(),
            ),
        )

    @classmethod
    def kind_of(cls, recording) -> SummaryTemplate | None:
        """The kind chosen for a Live recording before Record, while that
        template is still Enabled; None for Transcript only, for a recording
        with none, and for one whose template has since gone."""
        chosen = (getattr(recording, "live", None) or {}).get("kind") or ""
        if not chosen or chosen == NO_KIND:
            return None
        try:
            return cls.objects.filter(pk=chosen, enabled=True).first()
        except (ValueError, ValidationError):
            return None

    @classmethod
    def chosen_for(cls, recording) -> SummaryTemplate:
        """What the viewer preselects: the kind chosen before Record; else the
        type's template; else, for a video whose Moments reach answers, the
        Video summary; else the Default."""
        kind = cls.kind_of(recording)
        if kind is not None:
            return kind
        for_it = cls.for_type(getattr(recording, "recording_type", ""))
        if for_it:
            return for_it[0]
        if (
            features()["moments"]
            and settings_store.get("moments_in_answers")
            and has_picture(recording)
        ):
            video = cls.objects.filter(built_in=True, key="video", enabled=True).first()
            if video is not None:
                return video
        return cls.the_default()

    @classmethod
    def the_default(cls) -> SummaryTemplate:
        """Exactly one Default among the Enabled; the built-in one when none is set."""
        standard = cls.standard()
        chosen = cls.objects.filter(enabled=True, is_default=True).first()
        if chosen is None:
            if not standard.enabled:
                standard.enabled = True
            standard.is_default = True
            standard.save(update_fields=["enabled", "is_default"])
            chosen = standard
        return chosen

    def make_default(self) -> None:
        SummaryTemplate.objects.exclude(pk=self.pk).update(is_default=False)
        self.enabled = True
        self.is_default = True
        self.save(update_fields=["enabled", "is_default"])

    def save_text(self, text: str) -> None:
        self.text = text
        self.version += 1
        self.save(update_fields=["text", "version"])

    def reset(self) -> None:
        """Reset to default: the shipped wording back, the version up."""
        self.save_text(self.shipped_text)
        self.shipped_hash = prompts.text_hash(self.shipped_text)
        self.save(update_fields=["shipped_hash"])

    @property
    def behind(self) -> bool:
        """A built-in copy the office edited, whose shipped wording has since
        changed: the Templates page says so, and Reset is the office's choice."""
        return self.built_in and self.shipped_hash != prompts.text_hash(
            self.shipped_text
        )

    def follow_shipped(self) -> bool:
        """An unedited built-in copy takes this release's shipped wording and
        description; the version rises as if reset. Edited, it is left."""
        shipped = self.shipped_text
        if not self.built_in or self.text == shipped:
            return False
        if prompts.text_hash(self.text) != self.shipped_hash:
            return False
        self.text = shipped
        self.follow_shipped_line()
        self.version += 1
        self.shipped_hash = prompts.text_hash(shipped)
        self.save(update_fields=["text", "description", "version", "shipped_hash"])
        return True


# What the features store -------------------------------------------------------


class Summary(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    recording = models.ForeignKey(
        "core.Recording", on_delete=models.CASCADE, related_name="summaries"
    )
    asked_by = models.ForeignKey(
        "core.User", on_delete=models.SET_NULL, null=True, blank=True
    )
    template = models.ForeignKey(
        SummaryTemplate, on_delete=models.SET_NULL, null=True, blank=True
    )
    # Snapshots, because a template is edited and a Summary keeps what it was made with.
    template_name = models.CharField(max_length=80)
    template_version = models.IntegerField(default=1)
    ground_rules_version = models.IntegerField(default=1)
    focus = models.CharField(max_length=200, blank=True, default="")
    length = models.CharField(max_length=10, default="standard")
    # Describe the recording at intervals before writing (Phase 4), and how
    # many described Moments the summary was handed (chapter 5).
    describe_first = models.BooleanField(default=False)
    moments_used = models.IntegerField(default=0)
    # Written from the Digest (chapter 6): how many parts it had; 0 when it
    # was written from the transcript and the camera block alone. And what
    # the lane is doing while it runs, for the card.
    digest_parts = models.IntegerField(default=0)
    stage = models.CharField(max_length=60, blank=True, default="")
    state = models.CharField(max_length=10, choices=SUMMARY_STATES, default=QUEUED)
    # Written by the night's run, Summaries tonight (Phase 9 chapter 5).
    overnight = models.BooleanField(default=False)
    # An Admin's Enrich now took this one with it (v1.261.0): written as soon
    # as its video's vision ends, whatever the hour, not in the night's turn.
    after_vision = models.BooleanField(default=False)
    # The time expectation given at the ask (v1.95.0): the size measured,
    # the office's figure, when it was asked for and when the worker began.
    expectation = models.JSONField(default=dict, blank=True)
    reason_class = models.CharField(max_length=40, blank=True, default="")
    text = models.TextField(blank=True, default="")
    citations = models.JSONField(default=dict, blank=True)
    cut_short = models.BooleanField(default=False)
    model = models.CharField(max_length=120, blank=True, default="")
    # The Transcript this was written from, so a Summary of an earlier
    # Transcript says so after Process again.
    transcript_created = models.DateTimeField(null=True, blank=True)
    created = models.DateTimeField(auto_now_add=True)
    written_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created"]


class Chat(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    recording = models.ForeignKey(
        "core.Recording", on_delete=models.CASCADE, related_name="chats"
    )
    asked_by = models.ForeignKey(
        "core.User", on_delete=models.SET_NULL, null=True, blank=True
    )
    # From the first question: its first sixty characters, on a word.
    name = models.CharField(max_length=80, blank=True, default="")
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created"]

    @staticmethod
    def name_from(question: str) -> str:
        words = question.strip().split()
        name = ""
        for word in words:
            if len(name) + len(word) + 1 > 60:
                break
            name = f"{name} {word}".strip()
        return name or question.strip()[:60] or "New chat"


class ChatTurn(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    chat = models.ForeignKey(Chat, on_delete=models.CASCADE, related_name="turns")
    number = models.IntegerField()
    question = models.TextField()
    answer = models.TextField(blank=True, default="")
    citations = models.JSONField(default=dict, blank=True)
    state = models.CharField(max_length=10, choices=STATES, default=QUEUED)
    reason_class = models.CharField(max_length=40, blank=True, default="")
    cut_short = models.BooleanField(default=False)
    model = models.CharField(max_length=120, blank=True, default="")
    # The time expectation given at the ask (v1.95.0): the size measured,
    # the office's figure, when it was asked for and when the worker began.
    expectation = models.JSONField(default=dict, blank=True)
    transcript_created = models.DateTimeField(null=True, blank=True)
    asked_at = models.DateTimeField(auto_now_add=True)
    answered_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["number"]


class Suggestion(models.Model):
    """A name for a Speaker who has none, with the line it came from."""

    PENDING, ACCEPTED, REJECTED = "pending", "accepted", "rejected"
    # Closed (v1.144.1): the label was named by hand or by voice before the
    # suggestion was answered; nothing left to accept, and not a rejection.
    CLOSED = "closed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    # On the Transcript, so Process again takes the suggestions with it.
    transcript = models.ForeignKey(
        "core.Transcript", on_delete=models.CASCADE, related_name="suggestions"
    )
    speaker = models.CharField(max_length=60)
    name = models.CharField(max_length=60)
    kind = models.CharField(max_length=10, default="name")
    confidence = models.CharField(max_length=10, default="medium")
    # How the transcript backs a name (v1.105.0): "introduces" when the
    # Speaker says it of themselves, "addressed" when another Speaker calls
    # them by it; empty for a role, and for a suggestion made before this.
    basis = models.CharField(max_length=12, blank=True, default="")
    line = models.IntegerField(default=0)
    segment = models.ForeignKey(
        "core.Segment", on_delete=models.SET_NULL, null=True, blank=True
    )
    start = models.FloatField(default=0.0)
    quote = models.CharField(max_length=300, blank=True, default="")
    # The Also called form the name was reached through (ADR 0021,
    # v1.140.0): "Mama" when the Person is Dana Reyes; empty when the name
    # itself was heard.
    form = models.CharField(max_length=60, blank=True, default="")
    state = models.CharField(max_length=10, default=PENDING)
    created = models.DateTimeField(auto_now_add=True)


class SuggestionRun(models.Model):
    """One Suggest names click: what it is doing, so the panel can wait for it."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    transcript = models.ForeignKey(
        "core.Transcript", on_delete=models.CASCADE, related_name="suggestion_runs"
    )
    asked_by = models.ForeignKey(
        "core.User", on_delete=models.SET_NULL, null=True, blank=True
    )
    state = models.CharField(max_length=10, choices=STATES, default=QUEUED)
    reason_class = models.CharField(max_length=40, blank=True, default="")
    found = models.IntegerField(default=0)
    created = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created"]


class SpeakerCheck(models.Model):
    """One run of the Speaker check (Phase 5 chapter 3): queued as the
    Transcript lands or pressed on the Speakers page, so the page can wait
    for it and say how it went."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    transcript = models.ForeignKey(
        "core.Transcript", on_delete=models.CASCADE, related_name="speaker_checks"
    )
    # Nobody when the check ran by itself as the Transcript landed.
    asked_by = models.ForeignKey(
        "core.User", on_delete=models.SET_NULL, null=True, blank=True
    )
    state = models.CharField(max_length=10, choices=STATES, default=QUEUED)
    reason_class = models.CharField(max_length=40, blank=True, default="")
    found = models.IntegerField(default=0)
    windows = models.IntegerField(default=0)
    # Windows whose list was cut off at the answer cap (v1.56.0), so the
    # page can say the run did not see everything.
    cut_short = models.IntegerField(default=0)
    # The sketch of who is who the run read first (v1.100.0), the engine's
    # reading of the words and never a finding; and whether the Transcript
    # was checked whole, in one window.
    sketch = models.TextField(blank=True, default="")
    whole = models.BooleanField(default=False)
    # What the second reading did with the run's proposals (v1.105.0):
    # {"rows", "backed", "aside", "short", "voice_against", "apart",
    #  "unread", "calls"}. Empty on a run before it.
    second_look = models.JSONField(default=dict, blank=True)
    # The voice step's vectors by line (ADR 0021, v1.139.0), kept while the
    # run's proposals are pending so an acceptance re-scores the rest, and
    # emptied when the check is done. Content, never logged or exported.
    voices = models.JSONField(default=dict, blank=True)
    # One vector per Speaker label (v1.144.0, ADR 0021 decision 6): kept
    # while the Admin's switch Remember voices is on and the recording is in
    # a Case, so a Speaker named later teaches its Person's print; emptied
    # when the switch goes off. {label: {"vector", "lines", "seconds"}}.
    prints = models.JSONField(default=dict, blank=True)
    created = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created"]
        constraints = [
            # One live check per transcript, the database's rule (v1.131.0).
            models.UniqueConstraint(
                fields=["transcript"],
                condition=models.Q(state__in=("queued", "running")),
                name="one_live_check_per_transcript",
            )
        ]


class Translation(models.Model):
    """One run of the chat engine's translation from the words as spoken
    (ADR 0026, Phase 1 chapter 7, v1.162.0): queued as a Transcript lands
    under Qwen3-ASR with Translate to English asked, after a Correction, or
    on Translate again; one live per Transcript. Counts only, never a word."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    transcript = models.ForeignKey(
        "core.Transcript", on_delete=models.CASCADE, related_name="translations"
    )
    asked_by = models.ForeignKey(
        "core.User", on_delete=models.SET_NULL, null=True, blank=True
    )
    state = models.CharField(max_length=10, choices=STATES, default=QUEUED)
    # The engine's reason when the run failed; "engine_away" while a queued
    # run waits for the engine, as Summaries tonight waits; "lines_missing"
    # on a run done with lines it could not write.
    reason_class = models.CharField(max_length=40, blank=True, default="")
    # "landed", "corrected" or "again": what queued it; "mended" for a run
    # the upgrade to v1.320.3 queued (migration 0140), "every_line" for one
    # the upgrade to v1.320.4 queued (migration 0141).
    how = models.CharField(max_length=12, blank=True, default="")
    lines = models.IntegerField(default=0)
    lines_written = models.IntegerField(default=0)
    lines_missing = models.IntegerField(default=0)
    # Why the lines still missing were last left out, counted by reason
    # (v1.256.0): {"skipped": 2, "empty": 1}. Counts only, never a line.
    left_why = models.JSONField(default=dict, blank=True)
    windows = models.IntegerField(default=0)
    windows_done = models.IntegerField(default=0)
    # The time expectation (v1.95.0), noted at the ask and stamped at the start.
    expectation = models.JSONField(default=dict, blank=True)
    created = models.DateTimeField(auto_now_add=True)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created"]
        constraints = [
            models.UniqueConstraint(
                fields=["transcript"],
                condition=models.Q(state__in=("queued", "running")),
                name="one_live_translation_per_transcript",
            )
        ]


class SpeakerCorrection(models.Model):
    """One line the Speaker check says belongs to another Speaker: proposed,
    never applied, until a person accepts it on the Speakers page. Hangs on
    the Transcript, so Process again takes it. Holds the line's words as the
    quote the page shows, and never a name that is not already a Speaker."""

    PENDING, ACCEPTED, DISMISSED = "pending", "accepted", "dismissed"
    # Answered by a person (v1.284.0; Phase 5 chapter 3, "Naming line by
    # line"): a person said yes or no for the line itself, so the proposal is
    # closed. Neither accepted nor dismissed, and counted apart, so the
    # measure of the check stays honest.
    ANSWERED = "answered"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    transcript = models.ForeignKey(
        "core.Transcript", on_delete=models.CASCADE, related_name="corrections"
    )
    segment = models.ForeignKey(
        "core.Segment", on_delete=models.SET_NULL, null=True, blank=True
    )
    start = models.FloatField(default=0.0)
    quote = models.CharField(max_length=300, blank=True, default="")
    speaker_from = models.CharField(max_length=60)
    speaker_to = models.CharField(max_length=60)
    reason = models.CharField(max_length=120, blank=True, default="")
    # The second reading and the voice (v1.105.0). `second` is BACKED when
    # both blind readings gave the line to the same Speaker the check did,
    # ASIDE when they did not (or the line is too short for words to settle,
    # or the voice step was firm on it), empty when no second reading ran. A
    # correction set aside is still pending and still the person's to
    # decide; it is shown apart and Accept all leaves it. `voice` is what
    # the voice step's own word-by-word labels say of the move.
    BACKED, ASIDE = "backed", "aside"
    VOICE_AGREES, VOICE_AGAINST = "agrees", "against"
    second = models.CharField(max_length=10, blank=True, default="")
    # Voices first (v1.145.0): the words' second reading of a line in doubt
    # (agrees with the voice, against it, or empty), with its reason; and a
    # mixed line's split, the word the second part starts at and which part
    # the move takes.
    words = models.CharField(max_length=10, blank=True, default="")
    words_why = models.CharField(max_length=160, blank=True, default="")
    split_at = models.IntegerField(null=True, blank=True)
    split_part = models.CharField(max_length=6, blank=True, default="")
    aside_why = models.CharField(max_length=120, blank=True, default="")
    voice = models.CharField(max_length=10, blank=True, default="")
    # Who proposed it (ADR 0021, v1.139.0): the words (the engine's reading)
    # or the voice (a line far from its own print and near another's).
    WORDS, VOICE = "words", "voice"
    source = models.CharField(max_length=10, default=WORDS)
    state = models.CharField(max_length=10, default=PENDING)
    decided_by = models.ForeignKey(
        "core.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    decided_at = models.DateTimeField(null=True, blank=True)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["start", "created"]


class Handover(models.Model):
    """A Hand-over (ADR 0021, v1.139.0): the voice step's finding that a
    second voice takes over under one Speaker's label from a time. A
    proposal, never applied: a person's Yes splits the label at that time
    into a new Speaker, with Undo; No puts it away. Hangs on the Transcript
    as a correction does."""

    PENDING, ACCEPTED, DISMISSED = "pending", "accepted", "dismissed"
    # Every line from its time on was answered line by line (v1.284.0): the
    # yes and no was the split.
    ANSWERED = "answered"

    id = models.AutoField(primary_key=True)
    transcript = models.ForeignKey(
        "core.Transcript", on_delete=models.CASCADE, related_name="handovers"
    )
    # The run that found it; `run`, since `check` is a name Django's models
    # keep for themselves.
    run = models.ForeignKey(
        SpeakerCheck, on_delete=models.SET_NULL, null=True, blank=True
    )
    speaker = models.CharField(max_length=60)
    side = models.IntegerField(null=True, blank=True)
    # The time the second voice takes over, in seconds of the recording.
    at = models.FloatField()
    lines_after = models.IntegerField(default=0)
    voices = models.IntegerField(default=2)
    loudness_gap_db = models.FloatField(default=0.0)
    # Held by the loudness guard: the two clusters differ mainly in how
    # loud they are, and a shout is not a second voice. Counted, not shown.
    held = models.BooleanField(default=False)
    state = models.CharField(max_length=10, default=PENDING)
    # The Speaker the split made, once accepted.
    made = models.CharField(max_length=60, blank=True, default="")
    decided_by = models.ForeignKey(
        "core.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    decided_at = models.DateTimeField(null=True, blank=True)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["at", "created"]


class VoiceMatch(models.Model):
    """Sounds like (Phase 5 chapter 2, v1.144.0): a Speaker label of one
    Transcript whose voice print matched a Person's, as a proposal on the
    card; two rows on one label are a conflict; a SIDE row is the Side
    rule's alarm (the named Side does not sound like its Person). A row
    left UNLEARNT marks a label Unlearn returned ("was Dana Reyes, by
    voice"). Counts only in the audit rows; never a vector here."""

    MATCH, SIDE = "match", "side"
    PENDING, ACCEPTED, DISMISSED, WITHDRAWN, UNLEARNT = (
        "pending",
        "accepted",
        "dismissed",
        "withdrawn",
        "unlearnt",
    )

    id = models.AutoField(primary_key=True)
    transcript = models.ForeignKey(
        "core.Transcript", on_delete=models.CASCADE, related_name="voice_matches"
    )
    run = models.ForeignKey(
        SpeakerCheck, on_delete=models.SET_NULL, null=True, blank=True
    )
    speaker = models.CharField(max_length=60)
    person = models.ForeignKey(
        "core.Person", on_delete=models.CASCADE, related_name="voice_matches"
    )
    kind = models.CharField(max_length=6, default=MATCH)
    rating = models.CharField(max_length=6, default="medium")
    score = models.FloatField(default=0.0)
    state = models.CharField(max_length=10, default=PENDING)
    decided_by = models.ForeignKey(
        "core.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    decided_at = models.DateTimeField(null=True, blank=True)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["speaker", "-score", "created"]


class Moment(models.Model):
    """What the camera showed at one time of a video Recording, as a model described it.

    Hangs on the Transcript, as a Suggestion does, so Process again takes it
    with the old Transcript. Its text is a description and never the
    Transcript; the clip it was made from is never kept.
    """

    ASKED, CUE, INTERVAL = "asked", "cue", "interval"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    transcript = models.ForeignKey(
        "core.Transcript", on_delete=models.CASCADE, related_name="moments"
    )
    segment = models.ForeignKey(
        "core.Segment", on_delete=models.SET_NULL, null=True, blank=True
    )
    # The chosen second, and the span of the clip shown around it.
    at = models.FloatField()
    span_start = models.FloatField(default=0.0)
    span_end = models.FloatField(default=0.0)
    # Asked for by a person, or one span of the picture record (source
    # interval, chapter 6); "cue" stays on rows made before v1.51.0.
    source = models.CharField(max_length=10, default=ASKED)
    # A question about the moment, answered from still frames; empty means a
    # description of the clip. Content, never logged.
    question = models.TextField(blank=True, default="")
    state = models.CharField(max_length=10, choices=STATES, default=QUEUED)
    reason_class = models.CharField(max_length=40, blank=True, default="")
    text = models.TextField(blank=True, default="")
    edited = models.BooleanField(default=False)
    model = models.CharField(max_length=120, blank=True, default="")
    # How many frames the engine was shown, for the Details panel; and how
    # long the call took, for the preparation's estimates (chapter 7).
    frames = models.IntegerField(default=0)
    seconds = models.FloatField(default=0.0)
    asked_by = models.ForeignKey(
        "core.User", on_delete=models.SET_NULL, null=True, blank=True
    )
    created = models.DateTimeField(auto_now_add=True)
    described_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["at", "created"]

    def __str__(self) -> str:
        return f"moment at {self.at:.1f}s of {self.transcript_id}"

    @property
    def is_question(self) -> bool:
        return bool((self.question or "").strip())


class DigestPart(models.Model):
    """One window of the Digest: the Transcript condensed with the camera lines in it.

    Phase 4 chapter 6. Kept per window with a signature of what it was made
    from, so a later summary remakes only the parts whose words or
    descriptions changed. Content, never logged, never shown.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    transcript = models.ForeignKey(
        "core.Transcript", on_delete=models.CASCADE, related_name="digest_parts"
    )
    number = models.IntegerField(default=1)
    span_start = models.FloatField(default=0.0)
    span_end = models.FloatField(default=0.0)
    signature = models.CharField(max_length=64, blank=True, default="")
    text = models.TextField(blank=True, default="")
    moments_used = models.IntegerField(default=0)
    model = models.CharField(max_length=120, blank=True, default="")
    made_at = models.DateTimeField(null=True, blank=True)
    seconds = models.FloatField(default=0.0)
    # The part came back cut off at the cap and its window could not be
    # split further (one line): kept, and the Admin fold says so.
    cut_short = models.BooleanField(default=False)

    class Meta:
        ordering = ["number"]


class CueRun(models.Model):
    """One Describe the whole recording: the picture record being made.

    What it is doing, so the tab can wait: how many of how many spans are
    described so far. The sources transcript and media are left on rows made
    before v1.51.0, when the finders made Cues.
    """

    TRANSCRIPT, MEDIA, INTERVAL = "transcript", "media", "interval"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    transcript = models.ForeignKey(
        "core.Transcript", on_delete=models.CASCADE, related_name="cue_runs"
    )
    source = models.CharField(max_length=12, default=TRANSCRIPT)
    asked_by = models.ForeignKey(
        "core.User", on_delete=models.SET_NULL, null=True, blank=True
    )
    state = models.CharField(max_length=10, choices=STATES, default=QUEUED)
    reason_class = models.CharField(max_length=40, blank=True, default="")
    found = models.IntegerField(default=0)
    total = models.IntegerField(default=0)
    created = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created"]


# What is on and what is reachable ----------------------------------------------


def features() -> dict:
    """Which of the four features a page may show, and whether the engine answers."""
    on = bool(settings_store.get("assistant_available"))
    reachable = engine.is_reachable() if on else False
    return {
        "assistant": on,
        "summary": on and bool(settings_store.get("summary_available")),
        "chat": on and bool(settings_store.get("chat_available")),
        "suggestions": on and bool(settings_store.get("suggestions_available")),
        "moments": on and bool(settings_store.get("moments_available")),
        "speaker_check": on and bool(settings_store.get("speaker_check_available")),
        "reachable": reachable,
        "unavailable_line": engine.WHAT_TO_SAY.get(engine.UNREACHABLE, ""),
    }


def thinking() -> bool:
    return bool(settings_store.get("assistant_thinks"))


def _moments_on() -> bool:
    """Moments, from the settings alone: never the engine's minute check."""
    return bool(
        settings_store.get("assistant_available")
        and settings_store.get("moments_available")
    )


def record_on() -> bool:
    """The picture record (chapter 6): made wherever Vision is on.

    Until v1.315.0 it had a switch of its own, Picture record for summaries,
    which was in effect a second master switch for Vision under an older
    name. The Vision switch decides alone now; an office that had the old
    switch Off was moved to Vision runs "asked" by migration 0138.
    """
    return _moments_on()


def digests_on() -> bool:
    return bool(_moments_on() and settings_store.get("digests_available"))


def stamp_on() -> bool:
    return bool(_moments_on() and settings_store.get("stamp_available"))


def clock_line(transcript) -> str:
    """The camera's clock for a prompt, when the stamp was read.

    The stamp is the Recording's (Phase 6 chapter 1); the Transcript is what
    every caller holds.
    """
    recording = getattr(transcript, "recording", None)
    return prompts.stamp_line(getattr(recording, "stamp", None))


def time_limit(feature: str) -> int:
    """The feature's time limit as set, doubled while the model may think."""
    return settings_store.time_limit_seconds(feature) * (2 if thinking() else 1)


def cap(answer_tokens: int) -> int:
    """The answer cap as sent: the feature's, plus room to think when thinking is on."""
    return answer_tokens + (settings_store.thinking_allowance() if thinking() else 0)


def window() -> int:
    """What the engine can read at once: read from the engine, else the setting
    (Phase 8 chapter 9)."""
    return engine.window()


class ThoughtItAway(engine.Problem):
    """The call failed the chapter's way, llm_error, but the page can say why."""

    def __init__(self) -> None:
        super().__init__(engine.ERROR, "the whole budget went on thinking")


def thought_it_away(answer: dict) -> bool:
    """Nothing said and the budget gone: every token went into thinking."""
    return answer["finish_reason"] == "length" and not answer["text"].strip()


def notice(model: str, when) -> str:
    """The AI notice with {model} and {date} filled from the call."""
    shown = settings_store.get("engine_display_name") or model or engine.model_name()
    text = settings_store.get("ai_notice") or ""
    return text.replace("{model}", shown).replace(
        "{date}", timezone.localtime(when).strftime("%d %B %Y") if when else ""
    )


# The calls ---------------------------------------------------------------------


def _messages(
    system: str,
    user: str,
    history: list[tuple[str, str]] | None = None,
    *,
    reading: str = "",
):
    """The request's messages: the system message, the chat so far, the
    user's turn.

    `reading` is what the call reads (the transcript, the Digest, the
    papers) and goes at the end of the system message, ahead of the history
    (v1.134.0, ADR 0020): the engine caches the prefix the requests share,
    and with the reading after the history every follow-up question read
    the whole transcript again. The last user message carries the question
    alone.
    """
    content = system + ("\n\n" + reading if reading else "")
    messages = [{"role": "system", "content": content}]
    for question, answer in history or []:
        messages.append({"role": "user", "content": question})
        messages.append({"role": "assistant", "content": answer})
    messages.append({"role": "user", "content": user})
    return messages


def _record(
    feature: str,
    recording,
    *,
    actor,
    templates: str,
    model: str,
    usage: dict,
    started: float,
    outcome: str,
    reason: str = "",
    **more,
):
    """The one audit row a call writes, metadata only, whatever happened.

    `more` is a Moment's source or a Digest part's number, never a word of it.
    """
    host = urlparse(engine.address()).hostname or ""
    audit.write(
        audit.Category.LLM,
        "AI assistant call",
        actor=actor,
        outcome=audit.Outcome.SUCCESS if outcome == "ok" else audit.Outcome.FAILURE,
        reason_class=reason,
        affected_user=(
            recording.user
            if actor is not None and recording.user_id != actor.pk
            else None
        ),
        object_type="recording",
        object_id=recording.pk,
        object_label=recording.original_filename,
        feature=feature,
        model=model or engine.model_name(),
        endpoint_host=host,
        templates=templates,
        window_source=engine.window_source(),
        input_tokens=usage.get("input_tokens", 0),
        output_tokens=usage.get("output_tokens", 0),
        duration_seconds=round(time.monotonic() - started, 1),
        **more,
    )


def _unreachable() -> engine.Problem | None:
    """Nothing waits: a call that finds the engine failing the check fails at once."""
    if not engine.is_reachable():
        return engine.Problem(
            engine.UNREACHABLE, "the engine is failing the minute check"
        )
    return None


def write_summary(summary_id, attempt: int = 1) -> None:
    """One Summary, whole, from the whole Transcript.

    `attempt` counts the times the task was queued again while the video's
    own preparation ran (v1.134.0); the task layer passes it back.
    """
    summary = Summary.objects.filter(pk=summary_id).select_related("recording").first()
    if summary is None or summary.state not in (QUEUED, RUNNING):
        # Done or failed already (v1.131.0): a second run would write the
        # engine's answer over a finished one and count twice.
        return
    recording = summary.recording
    transcript = getattr(recording, "transcript", None)
    started = time.monotonic()
    ground = PromptTemplate.named(PromptTemplate.GROUND_RULES)
    template = summary.template or SummaryTemplate.the_default()
    templates_line = (
        f"ground-rules v{ground.version}; "
        f"{summary.template_name} v{summary.template_version}"
    )
    summary.state = RUNNING
    summary.ground_rules_version = ground.version
    summary.expectation = expectation.started(summary.expectation)
    summary.save(update_fields=["state", "ground_rules_version", "expectation"])

    usage: dict = {}
    try:
        if transcript is None:
            raise engine.Problem(engine.ERROR, "there is no transcript")
        problem = _unreachable()
        if problem:
            raise problem
        # The picture first, when asked: the recording described at
        # intervals, in this lane, so the camera block below is full.
        # A video is prepared first (chapter 7): the record and the Digest,
        # by the transcript's own task if it is at it, else here and now.
        # Under a schedule the summary never starts the vision work: it is
        # written from the transcript, and Regenerate takes the vision in
        # later (chapter 5).
        from core import vision

        if (
            record_on()
            and has_picture(recording)
            and not prepared(transcript)
            and not vision.scheduled()
        ):
            summary.stage = "preparing"
            summary.save(update_fields=["stage"])
            try:
                wait_or_prepare(
                    transcript,
                    asked_by=summary.asked_by,
                    attempt=attempt,
                    since=summary.created,
                )
            except ComeBackLater:
                # The transcript's own task is at it: this lane is given
                # back and the summary is queued again in a minute, its
                # stage still "preparing" for the card.
                from core import tasks

                _later(tasks.write_summary, summary_id=str(summary.pk), attempt=attempt)
                return
            # Deleted while the video was prepared: the preparation stands,
            # the transcript's own, and there is nothing left to write.
            if not Summary.objects.filter(pk=summary.pk).exists():
                return
            transcript.refresh_from_db()
        lines = prompts.lines_of(transcript)
        rendered = prompts.render(lines)
        seen = moments_for_answers(transcript)
        # The Digest (chapter 6): every scene informs, and a long recording
        # is never refused, because the Digest stands in for the transcript
        # when the transcript would not fit beside everything else.
        digest = digest_text(transcript) if seen and digests_on() else ""
        summary.digest_parts = transcript.digest_parts.count() if digest else 0
        summary.stage = "writing"
        summary.save(update_fields=["digest_parts", "stage"])
        # One account from the Digest (chapter 7); the two-source rules only
        # for a Summary that still reads the camera block.
        system = prompts.system_message(
            ground.text,
            template.text,
            prompts.with_narrative_rules(prompts.SUMMARY_FORMAT)
            if digest
            else prompts.with_camera_rules(prompts.SUMMARY_FORMAT, seen),
        )
        picture = prompts.digest_block(digest) if digest else prompts.camera_lines(seen)
        # The size follows the recording (v1.294.0): the words asked for, the
        # room and the time each call is given, all by the one figure.
        read = prompts.tokens(rendered)
        growth = prompts.summary_growth(summary.length, read)
        # Written out, not summarised (v1.295.0): no length to fit, and room
        # for the whole transcript again, since that is what is asked for.
        written_out = template.written_out
        asked = prompts.summary_input(
            summary.focus,
            summary.length,
            len(seen),
            digest=bool(digest),
            growth=growth,
            written_out=written_out,
        )
        nature = "\n".join(
            part
            for part in [
                prompts.nature_line(recording, transcript),
                clock_line(transcript),
            ]
            if part
        )
        ordinary = settings_store.summary_answer_cap(summary.length)
        wanted = int(ordinary * growth)
        if written_out:
            wanted = max(wanted, read)
            growth = max(growth, round(wanted / ordinary, 1))
        user = "\n\n".join(part for part in [nature, rendered, picture, asked] if part)
        if written_out and not prompts.fits(
            system, user, answer_cap=cap(wanted), window=window()
        ):
            # No room for the whole of it beside what is read: the size any
            # summary of this recording is given, and it carries on from
            # where it stops, as any does.
            growth = prompts.summary_growth(summary.length, read)
            wanted = int(ordinary * growth)
        if growth > 1 and not prompts.fits(
            system, user, answer_cap=cap(wanted), window=window()
        ):
            # An engine with no room for the larger size beside what is read:
            # the ordinary size, as before, never a refusal the growth caused.
            growth = 1.0
            asked = prompts.summary_input(
                summary.focus,
                summary.length,
                len(seen),
                digest=bool(digest),
                written_out=written_out,
            )
            wanted = ordinary
            user = "\n\n".join(
                part for part in [nature, rendered, picture, asked] if part
            )
        limit = math.ceil(time_limit("summary") * growth)
        if not prompts.fits(system, user, answer_cap=cap(wanted), window=window()):
            if not digest:
                raise engine.Problem(engine.TOO_LONG, "the transcript is too long")
            user = "\n\n".join(part for part in [nature, picture, asked] if part)
            if not prompts.fits(system, user, answer_cap=cap(wanted), window=window()):
                raise engine.Problem(engine.TOO_LONG, "even the digest is too long")
        messages = _messages(system, user)
        answer = engine.complete(
            messages,
            max_completion_tokens=cap(wanted),
            thinking=thinking(),
            timeout=limit,
            **SAMPLING,
        )
        usage = {
            "input_tokens": answer.get("input_tokens", 0) or 0,
            "output_tokens": answer.get("output_tokens", 0) or 0,
        }
        if thought_it_away(answer):
            raise ThoughtItAway()
        text = answer["text"].strip()
        # A summary cut at the cap goes on from where it stopped (v1.294.0):
        # up to two more calls, each shown the summary so far, stitched in
        # order. One that would no longer fit the engine is left as it is.
        calls = 1
        while (
            answer["finish_reason"] == "length" and calls < prompts.SUMMARY_CALLS_MOST
        ):
            so_far = prompts.cut_back(text)
            if not prompts.fits(
                system,
                user,
                so_far,
                prompts.CONTINUE_SUMMARY,
                answer_cap=cap(wanted),
                window=window(),
            ):
                break
            if not Summary.objects.filter(pk=summary.pk).exists():
                # Deleted while the engine wrote: nothing is kept.
                return
            calls += 1
            summary.stage = f"continuing {calls} of {prompts.SUMMARY_CALLS_MOST}"
            summary.save(update_fields=["stage"])
            answer = engine.complete(
                messages
                + [
                    {"role": "assistant", "content": so_far},
                    {"role": "user", "content": prompts.CONTINUE_SUMMARY},
                ],
                max_completion_tokens=cap(wanted),
                thinking=thinking(),
                timeout=limit,
                **SAMPLING,
            )
            usage["input_tokens"] += answer.get("input_tokens", 0) or 0
            usage["output_tokens"] += answer.get("output_tokens", 0) or 0
            if thought_it_away(answer):
                break
            text = prompts.stitch_continuation(text, answer["text"].rstrip())
        summary.text = prompts.with_heading_colons(text)
        summary.citations = prompts.citations(summary.text, lines, seen)
        summary.cut_short = answer["finish_reason"] == "length"
        summary.model = answer["model"]
        summary.moments_used = len(seen)
        summary.stage = ""
        summary.transcript_created = transcript.created
        summary.state = DONE
        summary.reason_class = ""
        summary.written_at = timezone.now()
        summary.save()
        _record(
            "summary",
            recording,
            actor=summary.asked_by,
            templates=templates_line,
            model=summary.model,
            usage=usage,
            started=started,
            outcome="ok",
            calls=calls,
            cut_short=summary.cut_short,
            **expectation.for_audit(summary.expectation),
        )
    except engine.Problem as problem:
        summary.state = FAILED
        summary.reason_class = (
            THOUGHT_AWAY if isinstance(problem, ThoughtItAway) else problem.reason
        )
        summary.save(update_fields=["state", "reason_class"])
        _record(
            "summary",
            recording,
            actor=summary.asked_by,
            templates=templates_line,
            model="",
            usage=usage,
            started=started,
            outcome=problem.reason,
            reason=problem.reason,
            **expectation.for_audit(summary.expectation),
        )
    if summary.overnight:
        # One of the night's done, whichever way: the next waiting one
        # starts now rather than at the minute tick (v1.134.0, ADR 0017).
        from core import summaries_tonight

        summaries_tonight.carry_on()


def answer_turn(turn_id, attempt: int = 1) -> None:
    """One Chat question, answered from the whole Transcript and the Chat so far.

    `attempt` counts the times the task was queued again while the video's
    own preparation ran (v1.134.0); the task layer passes it back.
    """
    turn = (
        ChatTurn.objects.filter(pk=turn_id)
        .select_related("chat", "chat__recording")
        .first()
    )
    if turn is None or turn.state not in (QUEUED, RUNNING):
        return
    chat = turn.chat
    recording = chat.recording
    transcript = getattr(recording, "transcript", None)
    started = time.monotonic()
    ground = PromptTemplate.named(PromptTemplate.GROUND_RULES)
    template = PromptTemplate.named(PromptTemplate.CHAT)
    templates_line = f"ground-rules v{ground.version}; Chat v{template.version}"
    turn.state = RUNNING
    turn.expectation = expectation.started(turn.expectation)
    turn.save(update_fields=["state", "expectation"])

    usage: dict = {}
    try:
        if transcript is None:
            raise engine.Problem(engine.ERROR, "there is no transcript")
        problem = _unreachable()
        if problem:
            raise problem
        from core import vision

        if (
            record_on()
            and has_picture(recording)
            and not prepared(transcript)
            and not vision.scheduled()
        ):
            try:
                wait_or_prepare(
                    transcript,
                    asked_by=chat.asked_by,
                    attempt=attempt,
                    since=turn.asked_at,
                )
            except ComeBackLater:
                from core import tasks

                _later(tasks.answer_turn, turn_id=str(turn.pk), attempt=attempt)
                return
            transcript.refresh_from_db()
        lines = prompts.lines_of(transcript)
        rendered = prompts.render(lines)
        seen = moments_for_answers(transcript)
        # With a Digest (chapter 6) the chat is told the Digest instead of the
        # whole camera block, and the descriptions whose spans hold the times
        # the question names, so an answer about a time comes from the
        # description itself.
        digest = digest_text(transcript) if seen and digests_on() else ""
        near = (
            prompts.near_descriptions(
                seen,
                prompts.times_in(turn.question, float(recording.duration_seconds or 0)),
                settings_store.chat_descriptions_near(),
            )
            if digest
            else []
        )
        # The reports for this recording (Phase 8 chapter 4, part 2): those
        # about it and those compared with it (Phase 12 chapter 11).
        from core import documents

        papers, papers_note, named = documents.reading_block(
            documents.read_with(recording) if recording.case_id else [],
            turn.question,
            heading="The report for this recording:",
        )
        system = prompts.system_message(
            ground.text,
            template.text,
            (
                prompts.with_record_rules(prompts.CHAT_FORMAT)
                if digest
                else prompts.with_camera_rules(prompts.CHAT_FORMAT, seen)
            )
            + ("\n\n" + documents.RULE if papers else ""),
        )
        earlier = [
            (one.question, one.answer)
            for one in chat.turns.filter(state=DONE, number__lt=turn.number)
        ]
        history = prompts.history_that_fits(
            earlier, settings_store.chat_history_tokens()
        )
        picture = (
            prompts.digest_block(digest) + prompts.near_block(near)
            if digest
            else prompts.camera_lines(seen)
        )
        # The transcript, the picture and the papers go ahead of the chat so
        # far (v1.134.0, ADR 0020); the question is the last message alone.
        reading = "\n\n".join(
            part
            for part in [
                prompts.nature_line(recording, transcript),
                clock_line(transcript),
                rendered,
                picture,
                papers,
            ]
            if part
        )
        user = turn.question
        history_text = "\n".join(q + "\n" + a for q, a in history)
        chat_cap = settings_store.chat_answer_cap()
        if not prompts.fits(
            system,
            reading,
            user,
            history_text,
            answer_cap=cap(chat_cap),
            window=window(),
        ):
            raise engine.Problem(engine.TOO_LONG, "the transcript is too long")
        answer = engine.complete(
            _messages(system, user, history, reading=reading),
            max_completion_tokens=cap(chat_cap),
            thinking=thinking(),
            timeout=time_limit("chat_turn"),
            **SAMPLING,
        )
        usage = answer
        turn.answer = documents.with_note(answer["text"].strip(), papers_note)
        turn.citations = {
            **prompts.citations(turn.answer, lines, seen),
            **documents.citations_in(turn.answer, named),
        }
        if thought_it_away(answer):
            raise ThoughtItAway()
        turn.cut_short = answer["finish_reason"] == "length"
        turn.model = answer["model"]
        turn.transcript_created = transcript.created
        turn.state = DONE
        turn.reason_class = ""
        turn.answered_at = timezone.now()
        turn.save()
        _record(
            "chat_turn",
            recording,
            actor=chat.asked_by,
            templates=templates_line,
            model=turn.model,
            usage=usage,
            started=started,
            outcome="ok",
            **expectation.for_audit(turn.expectation),
        )
    except engine.Problem as problem:
        turn.state = FAILED
        turn.reason_class = (
            THOUGHT_AWAY if isinstance(problem, ThoughtItAway) else problem.reason
        )
        turn.save(update_fields=["state", "reason_class"])
        _record(
            "chat_turn",
            recording,
            actor=chat.asked_by,
            templates=templates_line,
            model="",
            usage=usage,
            started=started,
            outcome=problem.reason,
            reason=problem.reason,
            **expectation.for_audit(turn.expectation),
        )


# Moments (Phase 4) --------------------------------------------------------------------
#
# What the camera showed at one time of a video Recording, on request. The
# clip is cut here, on llm-worker, which runs the app image with its ffmpeg:
# a few seconds from the Playback copy into a file of the container's own,
# read once into the request and deleted whatever happens. Nothing image-like
# ever touches the data directory, and the description is content: shown,
# exported, handed to Summary and Chat, and never logged.

# Two reasons of the Moment's own, beside the engine's table.
MEDIA_NOT_READY = "media_not_ready"
MEDIA_FAILED = "media_failed"
MOMENT_SAYS = {
    MEDIA_NOT_READY: "The video is still being prepared. Try again in a minute.",
    MEDIA_FAILED: "The clip could not be cut from the recording. Try again.",
}


# What one interval description takes the engine, about, so the summary
# dialog can say the minutes; a note, never a limit.
MOMENT_SECONDS_GUESS = 20


def moments_for_answers(transcript) -> list:
    """The Moments Summary and Chat are told about, or none.

    Only while Moments are on and the office hands them to answers; a Moment
    that failed or is still being described is not a description. Thinned to
    the camera block's budget when an office's numbers make it too big.
    """
    if not settings_store.get("moments_in_answers") or not features()["moments"]:
        return []
    return prompts.trim_camera_lines(
        list(transcript.moments.filter(state=DONE).exclude(text="")),
        prompts.CAMERA_BLOCK_TOKENS,
    )


def playable_video(recording) -> bool:
    """Whether the Playback copy exists and carries a picture."""
    playback = recording.playback_path()
    return bool(
        recording.playback_ready and playback is not None and playback.suffix == ".mp4"
    )


def has_picture(recording) -> bool:
    """Whether the Recording carries a picture: the Playback copy says so, or
    the probe does before the copy exists."""
    if playable_video(recording):
        return True
    from core import media

    try:
        return media.video_stream(getattr(recording, "probe", None) or {}) is not None
    except Exception:  # noqa: BLE001 - an odd probe is not a reason to fail the page
        return False


def moment_span(recording, at: float) -> tuple[float, float]:
    """The clip's span around a time: half the setting either side, inside the file."""
    half = ASKED_SPAN_SECONDS / 2
    length = float(recording.duration_seconds or 0.0)
    start = max(0.0, at - half)
    end = at + half
    if length > 0:
        end = min(length, end)
    return round(start, 3), round(max(end, start), 3)


def question_times(at: float, frames: int, length: float) -> list[float]:
    """The seconds a question's frames are taken at, spread a second either side."""
    frames = max(1, frames)
    if frames == 1:
        times = [at]
    else:
        step = 2.0 / (frames - 1)
        times = [at - 1.0 + step * n for n in range(frames)]
    times = [round(max(0.0, t), 3) for t in times]
    if length > 0:
        times = [min(t, round(length, 3)) for t in times]
    return times


def record_frame_plan(span_start: float, span_end: float) -> tuple[float, int]:
    """The frames a second and the height a record span's clip is cut at:
    the settings, the rate thinned so a long still span costs no more than
    a short busy one. One place (v1.134.0), so the clip cut ahead of its
    description is the clip the description would have cut."""
    fps = record_fps(span_end - span_start, settings_store.moment_frames_per_second())
    return fps, settings_store.moment_frame_height()


def cut_record_clip(playback, span_start: float, span_end: float, *, fps, height):
    """A record span's clip, cut into a file of the container's own. Touches
    nothing in the database, so a thread may do it while the engine is busy
    with the span before (v1.134.0). Raises media.MediaError."""
    import os
    import tempfile
    from pathlib import Path

    from core import media

    handle, name = tempfile.mkstemp(suffix=".mp4", prefix="moment-")
    os.close(handle)
    clip = Path(name)
    try:
        media.cut_for_description(
            playback, clip, span_start, span_end, fps=fps, height=height
        )
    except media.MediaError:
        clip.unlink(missing_ok=True)
        raise
    return clip


def describe_moment(moment_id, *, prepared: dict | None = None) -> None:
    """One Moment: a clip cut from the Playback copy, shown with its words.

    Or, when the Moment carries a question, a few still frames at the camera's
    own detail with the question, answered in a fixed shape.

    `prepared` is what the picture record computes once for every span
    (v1.134.0) rather than per span: the transcript's lines, the two
    templates, and the span's clip already cut (a Path), or the failure
    cutting it met (a MediaError). Without it everything is read here.
    """
    import base64
    import shutil
    import tempfile
    from pathlib import Path

    from core import media

    prepared = prepared or {}
    moment = (
        Moment.objects.filter(pk=moment_id)
        .select_related("transcript", "transcript__recording")
        .first()
    )
    if moment is None:
        return
    transcript = moment.transcript
    recording = transcript.recording
    started = time.monotonic()
    ground = prepared.get("ground") or PromptTemplate.named(PromptTemplate.GROUND_RULES)
    template = prepared.get("template") or PromptTemplate.named(PromptTemplate.MOMENT)
    templates_line = f"ground-rules v{ground.version}; Moment v{template.version}"
    moment.state = RUNNING
    moment.save(update_fields=["state"])

    usage: dict = {}
    clip = prepared.get("clip") if isinstance(prepared.get("clip"), Path) else None
    stills = None
    try:
        problem = _unreachable()
        if problem:
            raise problem
        if not playable_video(recording):
            raise engine.Problem(MEDIA_NOT_READY, "no playback copy with a picture")
        record = (
            moment.source == Moment.INTERVAL and moment.span_end > moment.span_start
        )
        if record:
            # One span of the picture record: the span itself, never a clip
            # cut around a time (chapter 6).
            span_start, span_end = moment.span_start, moment.span_end
        else:
            span_start, span_end = moment_span(recording, moment.at)
        moment.span_start, moment.span_end = span_start, span_end
        lines = (
            prepared["lines"]
            if prepared.get("lines") is not None
            else prompts.lines_of(transcript)
        )
        spoken = prompts.lines_in_span(lines, span_start, span_end)
        answer_cap = settings_store.moments_answer_cap()

        if moment.is_question:
            # A question: a few frames at the camera's own detail, and the
            # question's fixed shape; the editable template still applies.
            height = QUESTION_HEIGHT
            times = question_times(
                moment.at,
                QUESTION_FRAMES,
                float(recording.duration_seconds or 0.0),
            )
            frames = len(times)
            system = prompts.system_message(
                ground.text,
                template.text + "\n\n" + prompts.QUESTION,
                prompts.QUESTION_FORMAT,
            )
            text = "\n\n".join(
                [
                    prompts.nature_line(recording, transcript),
                    prompts.question_input(
                        spoken, moment.at, span_start, span_end, moment.question
                    ),
                ]
            )
            extra = prompts.still_tokens(frames, height)
        else:
            if record:
                # A long still span costs no more than a short busy one.
                fps, height = record_frame_plan(span_start, span_end)
            else:
                fps = settings_store.moment_frames_per_second()
                height = settings_store.moment_frame_height()
            frames = max(1, round((span_end - span_start) * fps))
            style = (
                prompts.MOMENT_FORMAT_FULL
                if settings_store.moment_style() == "full"
                else prompts.MOMENT_FORMAT_BRIEF
            )
            previous = previous_description(moment) if record else ""
            if record:
                style = style + "\n" + prompts.RECORD_NEW
            system = prompts.system_message(ground.text, template.text, style)
            text = "\n\n".join(
                [
                    prompts.nature_line(recording, transcript),
                    prompts.moment_input(spoken, span_start, span_end, previous),
                ]
            )
            extra = prompts.video_tokens(frames, height)
        if not prompts.fits(
            system, text, answer_cap=answer_cap, window=window(), extra=extra
        ):
            raise engine.Problem(engine.TOO_LONG, "the clip would not fit")

        parts: list[dict] = [{"type": "text", "text": text}]
        if moment.is_question:
            stills = Path(tempfile.mkdtemp(prefix="moment-"))
            try:
                taken = media.grab_frames(
                    recording.playback_path(), stills, times, height=height
                )
            except media.MediaError as why:
                raise engine.Problem(MEDIA_FAILED, str(why)[:200]) from why
            for frame in taken:
                parts.append(
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": "data:image/jpeg;base64,"
                            + base64.b64encode(frame.read_bytes()).decode("ascii")
                        },
                    }
                )
            shutil.rmtree(stills, ignore_errors=True)
            stills = None
        else:
            ready = prepared.get("clip")
            if isinstance(ready, media.MediaError):
                # Cut ahead by the record, and the cut failed.
                raise engine.Problem(MEDIA_FAILED, str(ready)[:200]) from ready
            if clip is None:
                try:
                    clip = cut_record_clip(
                        recording.playback_path(),
                        span_start,
                        span_end,
                        fps=fps,
                        height=height,
                    )
                except media.MediaError as why:
                    raise engine.Problem(MEDIA_FAILED, str(why)[:200]) from why
            data_url = "data:video/mp4;base64," + base64.b64encode(
                clip.read_bytes()
            ).decode("ascii")
            clip.unlink(missing_ok=True)
            clip = None
            parts.append({"type": "video_url", "video_url": {"url": data_url}})

        messages = [
            {"role": "system", "content": system},
            {"role": "user", "content": parts},
        ]
        # Never thinking: the frames are billed against the same budget, a
        # small model thinks at length over a picture, and a description is
        # perception, not deduction.
        answer = engine.complete(
            messages,
            max_completion_tokens=answer_cap,
            thinking=False,
            timeout=settings_store.time_limit_seconds("moment"),
            **SAMPLING,
        )
        usage = answer
        said = answer["text"].strip()
        if not said:
            raise engine.Problem(engine.BAD_OUTPUT, "an empty description")
        moment.text = said
        moment.model = answer["model"]
        moment.frames = frames
        moment.seconds = round(time.monotonic() - started, 1)
        moment.state = DONE
        moment.reason_class = ""
        moment.edited = False
        moment.described_at = timezone.now()
        moment.save()
        _record(
            "moment",
            recording,
            actor=moment.asked_by,
            templates=templates_line,
            model=moment.model,
            usage=usage,
            started=started,
            outcome="ok",
            source=moment.source,
            kind="question" if moment.is_question else "description",
        )
    except engine.Problem as problem:
        moment.state = FAILED
        moment.reason_class = problem.reason
        moment.save(update_fields=["state", "reason_class", "span_start", "span_end"])
        _record(
            "moment",
            recording,
            actor=moment.asked_by,
            templates=templates_line,
            model="",
            usage=usage,
            started=started,
            outcome=problem.reason,
            reason=problem.reason,
            source=moment.source,
            kind="question" if moment.is_question else "description",
        )
    finally:
        if clip is not None:
            clip.unlink(missing_ok=True)
        if stills is not None:
            shutil.rmtree(stills, ignore_errors=True)


def record_fps(length: float, fps: float, most: int | None = None) -> float:
    """The frames a second for a record span: the setting, thinned so a span never
    costs more than the Frames per description setting."""
    if most is None:
        most = settings_store.picture_frames_most()
    most = max(1, int(most))
    if length <= 0:
        return float(fps)
    return round(min(float(fps), most / length), 3)


def previous_description(moment) -> str:
    """What the record's previous span showed, for the description to build on."""
    before = (
        moment.transcript.moments.filter(
            source=Moment.INTERVAL, state=DONE, at__lt=moment.at
        )
        .exclude(text="")
        .order_by("-at")
        .first()
    )
    return before.text if before is not None else ""


def _cut_spans(
    length: float, points: list[float], longest: float, shortest: float
) -> list[tuple[float, float]]:
    edges = (
        [0.0]
        + sorted({round(p, 2) for p in points if 0 < p < length})
        + [round(length, 2)]
    )
    spans: list[tuple[float, float]] = []
    for a, b in zip(edges, edges[1:], strict=False):
        if spans and (b - a) < shortest:
            spans[-1] = (spans[-1][0], b)
        else:
            spans.append((a, b))
    if len(spans) > 1 and (spans[0][1] - spans[0][0]) < shortest:
        first = spans.pop(0)
        spans[0] = (first[0], spans[0][1])
    cut: list[tuple[float, float]] = []
    for a, b in spans:
        pieces = max(1, math.ceil((b - a) / longest))
        step = (b - a) / pieces
        for n in range(pieces):
            end = b if n == pieces - 1 else round(a + (n + 1) * step, 2)
            cut.append((round(a + n * step, 2), end))
    return cut


def record_spans(
    length: float,
    points: list[float],
    longest: float,
    shortest: float,
    most: int,
    taken: list[tuple[float, float]] | None = None,
) -> list[tuple[float, float]]:
    """The spans of the picture record (chapter 6).

    The recording cut at the change points; a span longer than `longest` cut
    into equal pieces no longer than that; a span shorter than `shortest`
    joined to its neighbour. The spans touch, never overlap, and cover the
    recording; when more than `most`, the cut is made coarser until they fit.
    A span already covered by a Moment (`taken`, as (start, end) pairs) is
    left out: nothing is described twice.
    """
    if length <= 0 or longest <= 0:
        return []
    ceiling = float(longest)
    cut = _cut_spans(length, points, ceiling, shortest)
    while len(cut) > most and ceiling < length:
        ceiling *= 2
        cut = _cut_spans(length, points if ceiling < length else [], ceiling, shortest)
    if len(cut) > most:
        cut = cut[:most]
    taken = taken or []

    def covered(a: float, b: float) -> bool:
        return any(s <= a + 0.5 and e >= b - 0.5 for s, e in taken)

    return [(a, b) for a, b in cut if not covered(a, b)]


def taken_spans(transcript) -> list[tuple[float, float]]:
    """The spans of the Moments that stand: described, or being described."""
    return [
        (one.span_start, one.span_end)
        for one in transcript.moments.exclude(state=FAILED)
        if one.span_end > one.span_start
        and (one.text or one.state in (QUEUED, RUNNING))
    ]


def planned_spans(recording, transcript) -> tuple[list[tuple[float, float]], bool]:
    """What Describe the whole recording would make now, and whether that is an
    estimate (the picture not yet scanned, so the cut is by the clock alone)."""
    points = transcript.change_points
    spans = record_spans(
        float(recording.duration_seconds or 0.0),
        points or [],
        settings_store.moment_interval_seconds(),
        settings_store.picture_shortest_span(),
        settings_store.moment_interval_most(),
        taken_spans(transcript),
    )
    return spans, points is None


def describe_intervals(run_id) -> None:
    """The picture record: one Moment per span, one after another (chapter 6).

    In one lane, so a long recording never takes the assistant's four lanes
    from everyone else. Each span is described with the previous span's
    description in hand, so it says what is new. Stops when the engine goes
    away; a single failed Moment is left failed and the rest go on.
    """
    run = (
        CueRun.objects.filter(pk=run_id)
        .select_related("transcript", "transcript__recording")
        .first()
    )
    if run is None:
        return
    transcript = run.transcript
    recording = transcript.recording
    run.state = RUNNING
    run.save(update_fields=["state"])
    if not playable_video(recording):
        run.state = FAILED
        run.reason_class = MEDIA_NOT_READY
        run.finished_at = timezone.now()
        run.save(update_fields=["state", "reason_class", "finished_at"])
        return
    # The change points first, once per Transcript: the scan of the picture
    # and sound the record is cut by (chapter 6).
    if transcript.change_points is None:
        from core import media, moment_scan

        try:
            moment_scan.change_points_of(transcript, actor=run.asked_by)
        except media.MediaError as why:
            run.state = FAILED
            run.reason_class = why.reason_class
            run.finished_at = timezone.now()
            run.save(update_fields=["state", "reason_class", "finished_at"])
            return
        transcript.refresh_from_db(fields=["change_points"])
    if recording.stamp is None and stamp_on():
        read_stamp(recording, asked_by=run.asked_by)
    spans, _ = planned_spans(recording, transcript)
    moments = [
        Moment.objects.create(
            transcript=transcript,
            at=start,
            span_start=start,
            span_end=end,
            source=Moment.INTERVAL,
            asked_by=run.asked_by,
        )
        for start, end in spans
    ]
    run.total = len(moments)
    run.save(update_fields=["total"])
    # Once for the whole record (v1.134.0): the lines and the templates,
    # which every span used to read again; and each span's clip is cut in a
    # thread while the engine describes the span before it, so the lane's
    # one engine call never waits on ffmpeg. One call in flight, as before.
    from concurrent.futures import ThreadPoolExecutor
    from pathlib import Path

    from core import media

    prepared = {
        "lines": prompts.lines_of(transcript),
        "ground": PromptTemplate.named(PromptTemplate.GROUND_RULES),
        "template": PromptTemplate.named(PromptTemplate.MOMENT),
    }
    playback = recording.playback_path()

    def cut_ahead(moment):
        fps, height = record_frame_plan(moment.span_start, moment.span_end)
        return cut_record_clip(
            playback, moment.span_start, moment.span_end, fps=fps, height=height
        )

    def ready(future):
        if future is None:
            return None
        try:
            return future.result()
        except media.MediaError as why:
            return why

    reason = ""
    with ThreadPoolExecutor(max_workers=1) as pool:
        ahead = pool.submit(cut_ahead, moments[0]) if moments else None
        for index, moment in enumerate(moments):
            clip = ready(ahead)
            following = moments[index + 1] if index + 1 < len(moments) else None
            ahead = (
                pool.submit(cut_ahead, following)
                if following is not None and not reason
                else None
            )
            if reason:
                if isinstance(clip, Path):
                    clip.unlink(missing_ok=True)
                moment.state = FAILED
                moment.reason_class = reason
                moment.save(update_fields=["state", "reason_class"])
                continue
            describe_moment(moment.pk, prepared={**prepared, "clip": clip})
            if isinstance(clip, Path):
                clip.unlink(missing_ok=True)
            moment.refresh_from_db()
            if moment.state == DONE:
                run.found += 1
                run.save(update_fields=["found"])
            elif moment.reason_class == engine.UNREACHABLE:
                reason = engine.UNREACHABLE
            _prepare_tick(transcript)
        leftover = ready(ahead)
        if isinstance(leftover, Path):
            leftover.unlink(missing_ok=True)
    run.state = FAILED if reason else DONE
    run.reason_class = reason
    run.finished_at = timezone.now()
    run.save()


# The camera's stamp (Phase 4, chapter 6) --------------------------------------------
#
# Many body-worn cameras burn a date, a clock time and the camera's id into
# the picture. Read once per Transcript from a frame near the start, at the
# look-closer height, and checked against a second frame a minute on: the
# clock must have moved on by the same minute. Kept on the Transcript; told to
# the Summary, the Chat and the Digest as the camera's clock. Never blocks the
# record: a stamp that cannot be read is an empty one.

STAMP_AT = 2.0
STAMP_CHECK_AFTER = 60.0
STAMP_TOLERANCE = 3
# Where the first frame is tried when the one before showed no time (v1.101.0:
# a clock blurred two seconds in is clear a minute on).
STAMP_TRIES = (2.0, 30.0, 60.0)


def _read_stamp_frame(recording, transcript, at: float) -> tuple[dict, dict]:
    """One frame's stamp as the engine read it, and the call's usage."""
    import base64
    import shutil
    import tempfile
    from pathlib import Path

    from core import media

    ground = PromptTemplate.named(PromptTemplate.GROUND_RULES)
    height = STAMP_HEIGHT
    system = prompts.system_message(ground.text, prompts.STAMP, prompts.STAMP_FORMAT)
    text = "\n\n".join(
        [
            _stamp_nature(recording, transcript),
            f"The frame is from {prompts.clock(at)} of the recording.",
        ]
    )
    folder = Path(tempfile.mkdtemp(prefix="stamp-"))
    try:
        # Scaled up for a small video (v1.101.1): the burned digits of a
        # 480-line file were misread at their own size and read right at 720.
        taken = media.grab_frames(
            recording.playback_path(), folder, [at], height=height, up=True
        )
        parts: list[dict] = [{"type": "text", "text": text}]
        for frame in taken:
            parts.append(
                {
                    "type": "image_url",
                    "image_url": {
                        "url": "data:image/jpeg;base64,"
                        + base64.b64encode(frame.read_bytes()).decode("ascii")
                    },
                }
            )
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    answer = engine.complete(
        [{"role": "system", "content": system}, {"role": "user", "content": parts}],
        max_completion_tokens=prompts.STAMP_CAP,
        thinking=False,
        timeout=settings_store.time_limit_seconds("moment"),
        schema=prompts.STAMP_SCHEMA,
        **SUGGESTION_SAMPLING,
    )
    try:
        parsed = json.loads(answer["text"])
    except ValueError:
        parsed = {}
    if not isinstance(parsed, dict):
        parsed = {}
    read = {
        key: " ".join(str(parsed.get(key, "") or "").split())[:200]
        for key in ("date", "time", "camera", "other")
    }
    return read, answer


def _stamp_nature(recording, transcript) -> str:
    """What the frame is from: the nature line when the transcript exists, else
    the recording's length alone, since the stamp may be read before it."""
    from core import exports

    if transcript is not None:
        return prompts.nature_line(recording, transcript)
    return f"This is a frame from a {exports.length_of(recording)} video recording."


def _agree(first: int | None, second: int | None, apart: float) -> bool:
    """Whether two clock readings sit `apart` seconds from each other, within
    the tolerance, across midnight too."""
    if first is None or second is None:
        return False
    return abs(((second - first) % 86400) - apart) <= STAMP_TOLERANCE


def read_stamp(recording, *, asked_by, again: bool = False) -> dict:
    """The stamp read and checked, kept on the Recording; empty when none.

    Read as the playback copy lands (Phase 6 chapter 1) or when the picture
    record is first made, whichever comes first; never twice by itself, and
    again on request (v1.101.0, `again`).

    The reading (v1.101.0): the first frame is tried two seconds in, then
    thirty, then sixty, until one shows a time. A second frame a minute on
    checks it. When the second disagrees, a third frame a minute later
    settles it: two readings that agree are the clock, and when none agree
    the first time is kept as unchecked rather than thrown away, since one
    misread digit in a second frame used to lose a clock for good.
    """
    from core import media

    transcript = getattr(recording, "transcript", None)
    started = time.monotonic()
    length = float(recording.duration_seconds or 0.0)
    usage: dict = {"input_tokens": 0, "output_tokens": 0, "model": ""}
    stamp: dict = {}
    frames = 0

    def read(at: float) -> dict:
        nonlocal frames
        first, told = _read_stamp_frame(recording, transcript, at)
        frames += 1
        usage["input_tokens"] += told.get("input_tokens") or 0
        usage["output_tokens"] += told.get("output_tokens") or 0
        usage["model"] = told.get("model", "") or usage["model"]
        return first

    try:
        # The first frame: the earliest that shows a time, keeping what the
        # earlier ones read of the date and the camera.
        at = min(STAMP_AT, length) if length > 0 else STAMP_AT
        first = read(at)
        seconds = prompts.clock_seconds(first.get("time", ""))
        for later in STAMP_TRIES[1:]:
            if seconds is not None or length <= later + 5:
                break
            more = read(later)
            if prompts.clock_seconds(more.get("time", "")) is not None:
                first = {key: more.get(key) or first.get(key, "") for key in first}
                at = later
                seconds = prompts.clock_seconds(first.get("time", ""))
            else:
                first = {key: first.get(key) or more.get(key, "") for key in first}
        stamp = {**first, "at": at, "checked": False}
        # The check: a second frame a minute on, and a third when they differ.
        second_at = at + STAMP_CHECK_AFTER
        if seconds is not None and length > second_at + 5:
            second = read(second_at)
            then = prompts.clock_seconds(second.get("time", ""))
            if _agree(seconds, then, STAMP_CHECK_AFTER):
                stamp["checked"] = True
            elif then is not None and length > second_at + STAMP_CHECK_AFTER + 5:
                third = read(second_at + STAMP_CHECK_AFTER)
                again_then = prompts.clock_seconds(third.get("time", ""))
                if _agree(seconds, again_then, 2 * STAMP_CHECK_AFTER):
                    stamp["checked"] = True
                elif _agree(then, again_then, STAMP_CHECK_AFTER):
                    # The first frame was the misread one: the second stands.
                    stamp["time"] = second.get("time", "")
                    stamp["at"] = second_at
                    stamp["checked"] = True
        if not any(stamp.get(key) for key in ("date", "time", "camera")):
            stamp = {}
        outcome = "ok"
        reason = ""
    except (engine.Problem, media.MediaError) as why:
        log.warning("the stamp could not be read: %s", getattr(why, "reason", why))
        stamp = {}
        outcome = getattr(why, "reason", getattr(why, "reason_class", "media_failed"))
        reason = outcome
    recording.stamp = stamp
    recording.save(update_fields=["stamp"])
    # The clock match for the panel (v1.186.0): this video asked when no
    # clock was found, the case's clockless videos when one was.
    from core import clock_match

    clock_match.after_stamp(recording)
    _record(
        "stamp",
        recording,
        actor=asked_by,
        templates="ground-rules; Stamp (fixed)",
        model=usage.get("model", ""),
        usage={
            "input_tokens": usage["input_tokens"],
            "output_tokens": usage["output_tokens"],
        },
        started=started,
        outcome=outcome,
        reason=reason,
        found=bool(stamp),
        checked=bool(stamp.get("checked")),
        frames=frames,
        again=again,
    )
    return stamp


# Prepared videos (Phase 4, chapter 7) --------------------------------------------
#
# A video is prepared once its picture record is complete and its Digest is
# current. It happens by itself as the transcript lands (the task below,
# waiting for the Playback copy), on first use (a summary or a chat question
# prepares first, the card saying so), or on purpose from the case page.
# Nobody presses anything on the recording page. The count and the time left
# are kept on the Transcript, and the estimate comes from what descriptions
# and parts have taken on this engine rather than a guess.

PREPARING = "running"
# What the withdrawn features' settings were (the diary's chapters 1 and 2),
# kept as constants for the code paths that still read them: an asked
# moment's span, a question's frames, and the height the stamp is read at.
ASKED_SPAN_SECONDS = 10
QUESTION_HEIGHT = 720
QUESTION_FRAMES = 3
STAMP_HEIGHT = 720
DIGEST_SECONDS_GUESS = 30
PREPARE_WAIT_SECONDS = 3 * 3600
# A summary or a question that finds the video being prepared by its own
# task is queued again this often (v1.134.0), at most PREPARE_RETRIES times:
# the same three hours, counted in re-queues rather than slept in a lane.
PREPARE_RETRY_SECONDS = 60
PREPARE_RETRIES = PREPARE_WAIT_SECONDS // PREPARE_RETRY_SECONDS
PLAYBACK_RETRY_SECONDS = 60
# How long the task waits before looking again at a transcript it found not
# yet marked queued on its first go (v1.54.1).
QUEUE_GRACE_SECONDS = 5
PLAYBACK_RETRIES = 120


def seconds_per_description() -> float:
    """What one span's description takes on this engine, from the last fifty."""
    recent = list(
        Moment.objects.filter(source=Moment.INTERVAL, state=DONE, seconds__gt=0)
        .order_by("-described_at")
        .values_list("seconds", flat=True)[:50]
    )
    return sum(recent) / len(recent) if recent else float(MOMENT_SECONDS_GUESS)


def seconds_per_part() -> float:
    recent = list(
        DigestPart.objects.filter(seconds__gt=0)
        .order_by("-made_at")
        .values_list("seconds", flat=True)[:50]
    )
    return sum(recent) / len(recent) if recent else float(DIGEST_SECONDS_GUESS)


def prepared(transcript) -> bool:
    """Whether the record is complete and the Digest current, as the last
    preparation left them; a change since (a Process again makes a new
    Transcript anyway) is caught by the Digest's signatures."""
    if transcript.prepare_state != DONE:
        return False
    return not (digests_on() and not digest_current(transcript))


def prepare_plan(recording, transcript) -> dict:
    """What preparing this video would do now, in numbers: the spans left, the
    parts stale, and about how long, from this engine's own pace."""
    spans, estimated = (
        planned_spans(recording, transcript) if record_on() else ([], False)
    )
    parts = 0
    # A Digest is made only once there are descriptions to condense.
    will_have = bool(spans) or bool(moments_for_answers(transcript))
    if digests_on() and will_have:
        have = {one.signature for one in transcript.digest_parts.all() if one.text}
        for window_plan in digest_plan(transcript):
            if window_plan["signature"] not in have:
                parts += 1
    seconds = len(spans) * seconds_per_description() + parts * seconds_per_part()
    return {
        "descriptions": len(spans),
        "estimated": estimated,
        "parts": parts,
        "seconds": int(round(seconds)),
    }


def _prepare_tick(transcript) -> None:
    """One more thing done, for the count the pages show while it runs."""
    if transcript.prepare_state != PREPARING:
        return
    transcript.prepare_done = models.F("prepare_done") + 1
    transcript.save(update_fields=["prepare_done"])
    transcript.refresh_from_db(fields=["prepare_done"])


def _deleted(transcript) -> bool:
    """Whether the transcript went while its video was being prepared
    (v1.320.2): its Recording was deleted, and everything of it with it. The
    preparation stops with one plain line in the log; there is no row left
    to mark, no one to tell, and nothing failed. When that cannot be read,
    the answer is no, so a real error is never hidden on a guess."""
    try:
        gone = not type(transcript).objects.filter(pk=transcript.pk).exists()
    except Exception:  # noqa: BLE001 - not knowing is not the row being gone
        return False
    if gone:
        log.info(
            "the preparation of %s stopped: its Recording was deleted", transcript.pk
        )
    return gone


def prepare(transcript, *, asked_by=None) -> bool:
    """The record, the stamp and the Digest, in this lane, with the count kept.

    Returns whether the video ended up prepared. Never raises: a preparation
    that fails is a state the pages say, and the Batch's mail is told either
    way.
    """
    from core import mail, media, moment_scan

    recording = transcript.recording
    started = time.monotonic()
    # A preparation taken up again (after a worker stopped part-way, or pressed
    # again after a failure) keeps the descriptions that stand and starts the
    # rest afresh: a span left queued, running or failed by the last attempt
    # would otherwise count as taken and never be described.
    transcript.moments.filter(source=Moment.INTERVAL).exclude(state=DONE).delete()
    plan = prepare_plan(recording, transcript)
    transcript.prepare_state = PREPARING
    transcript.prepare_reason = ""
    transcript.prepare_done = 0
    transcript.prepare_total = plan["descriptions"] + plan["parts"]
    transcript.prepare_started = timezone.now()
    transcript.save(
        update_fields=[
            "prepare_state",
            "prepare_reason",
            "prepare_done",
            "prepare_total",
            "prepare_started",
        ]
    )
    reason = ""
    try:
        if not playable_video(recording):
            raise engine.Problem(MEDIA_NOT_READY, "no playback copy with a picture")
        problem = _unreachable()
        if problem:
            raise problem
        if transcript.change_points is None:
            try:
                moment_scan.change_points_of(transcript, actor=asked_by)
            except media.MediaError as why:
                raise engine.Problem(why.reason_class, str(why)) from why
            transcript.refresh_from_db(fields=["change_points"])
            # The cut is known now, so the count the pages show is the cut's.
            plan = prepare_plan(recording, transcript)
            transcript.prepare_total = plan["descriptions"] + plan["parts"]
            transcript.save(update_fields=["prepare_total"])
        if recording.stamp is None and stamp_on():
            read_stamp(recording, asked_by=asked_by)
        if record_on():
            run = CueRun.objects.create(
                transcript=transcript, source=CueRun.INTERVAL, asked_by=asked_by
            )
            describe_intervals(run.pk)
            run.refresh_from_db()
            if run.reason_class == engine.UNREACHABLE:
                raise engine.Problem(engine.UNREACHABLE, "the engine went away")
        if digests_on() and moments_for_answers(transcript):
            make_digest(
                transcript,
                asked_by=asked_by,
                progress=lambda: _prepare_tick(transcript),
            )
        transcript.prepare_state = DONE
        transcript.prepared_at = timezone.now()
    except engine.Problem as problem:
        reason = problem.reason
        transcript.prepare_state = FAILED
        transcript.prepare_reason = reason
        # The engine gone during the night: the video waits for the next
        # window rather than failing (chapter 5).
        from core import vision

        if reason == engine.UNREACHABLE and vision.scheduled():
            transcript.prepare_state = vision.TONIGHT
            transcript.prepare_reason = vision.NOT_REACHED
    except Exception:  # noqa: BLE001 - the last resort (v1.268.0)
        # "Never raises" was true of the engine's problems only: any other
        # error left the video "running" for good, and one such video
        # stopped every night's enrichment for the whole office.
        if _deleted(transcript):
            return False
        log.exception(
            "the preparation of %s failed in the app's own code", transcript.pk
        )
        reason = engine.INTERNAL
        transcript.prepare_state = FAILED
        transcript.prepare_reason = reason
    if _deleted(transcript):
        return False
    transcript.save(update_fields=["prepare_state", "prepare_reason", "prepared_at"])
    audit.write(
        audit.Category.RECORDINGS,
        "Video enriched",
        actor=asked_by,
        outcome=audit.Outcome.SUCCESS if not reason else audit.Outcome.FAILURE,
        reason_class=reason,
        affected_user=(
            recording.user
            if asked_by is not None and recording.user_id != asked_by.pk
            else None
        ),
        object_type="recording",
        object_id=recording.pk,
        object_label=recording.original_filename,
        descriptions=transcript.moments.filter(
            source=Moment.INTERVAL, state=DONE
        ).count(),
        parts=transcript.digest_parts.count(),
        duration_seconds=round(time.monotonic() - started, 1),
    )
    # The Batch's mail waits for its videos to be prepared; under a schedule
    # the second message and the requests are told (chapter 5).
    mail.note_batch_progress(recording)
    from core import vision

    vision.note_progress(recording)
    # A summary an Admin's Enrich now took with it is written now that the
    # vision has ended, not at night (v1.261.0).
    from core import summaries_tonight

    summaries_tonight.hand_over_following()
    return not reason


class ComeBackLater(Exception):
    """The transcript's own task is preparing the video: the caller is to
    give its lane back and be queued again in a minute (v1.134.0). Never a
    sleep in a lane: until this release a summary or a question could hold
    one of the assistant's four lanes for up to three hours doing nothing."""


def wait_or_prepare(transcript, *, asked_by=None, attempt: int = 1, since=None) -> bool:
    """Prepared by the transcript's own task if it is at it, else here and now.

    While the transcript's own task is at it, raises ComeBackLater for the
    caller to queue itself again; `attempt` is how many times it has, and
    `since` when the caller's row was made, so the wait still ends after
    PREPARE_WAIT_SECONDS all told whichever of the two is counted.
    """
    transcript.refresh_from_db(fields=["prepare_state"])
    if transcript.prepare_state in (QUEUED, PREPARING):
        waited_too_long = attempt > PREPARE_RETRIES or (
            since is not None
            and (timezone.now() - since).total_seconds() > PREPARE_WAIT_SECONDS
        )
        if waited_too_long:
            raise engine.Problem(engine.TIMEOUT, "the preparation is taking too long")
        raise ComeBackLater()
    return prepare(transcript, asked_by=asked_by)


def _later(task, *, attempt: int, **fields) -> None:
    """The task queued again a minute on with the next attempt number, when
    its task accepts one; a task layer that does not yet take `attempt` is
    queued without it, and the wait is then bounded by `since` alone."""
    import inspect

    try:
        takes_attempt = "attempt" in inspect.signature(task.func).parameters
    except (AttributeError, TypeError, ValueError):
        takes_attempt = False
    if takes_attempt:
        fields["attempt"] = attempt + 1
    task.configure(schedule_in={"seconds": PREPARE_RETRY_SECONDS}).defer(**fields)


def queue_preparation(recording) -> bool:
    """A video's transcript has landed: its preparation is queued behind the
    Playback copy. Nothing for sound alone, or while the record is off."""
    transcript = getattr(recording, "transcript", None)
    if transcript is None or not record_on() or not has_picture(recording):
        return False
    from core import tasks

    transcript.prepare_state = QUEUED
    transcript.prepare_reason = ""
    transcript.prepare_done = 0
    transcript.prepare_total = 0
    transcript.save(
        update_fields=[
            "prepare_state",
            "prepare_reason",
            "prepare_done",
            "prepare_total",
        ]
    )
    from core.deferring import after_commit

    after_commit(lambda: tasks.prepare_video.defer(transcript_id=str(transcript.pk)))
    return True


def prepare_words(transcript) -> tuple[str, str]:
    """What a page says about a video's vision, and the pill's tone: the one
    family of words chapter 5 fixes (Enriched with vision, Enriching now,
    Enriching tonight, Not yet enriched with vision)."""
    from core import vision

    return vision.words(transcript)


def seconds_left(transcript) -> int:
    """About how long a preparation has to go, from the engine's own pace."""
    if transcript.prepare_state == QUEUED or not transcript.prepare_total:
        return prepare_plan(transcript.recording, transcript)["seconds"]
    left = max(0, transcript.prepare_total - transcript.prepare_done)
    return int(round(left * seconds_per_description()))


def reading_size(transcript) -> int:
    """What a reading of one transcript is given, in tokens (v1.95.0): its
    lines and, when the office keeps digests and one is there, the digest.
    The expectation's size for a summary, a chat turn and a case chat."""
    if transcript is None:
        return 0
    tokens = prompts.tokens(prompts.render(prompts.lines_of(transcript)))
    if digests_on():
        digest = digest_text(transcript)
        if digest:
            tokens += prompts.tokens(digest)
    return tokens


def about(seconds: int) -> str:
    """ "about 18 minutes", "about 2 h 10 min", "under a minute"."""
    if seconds < 60:
        return "under a minute"
    minutes = int(round(seconds / 60))
    if minutes < 60:
        return f"about {minutes} minute{'' if minutes == 1 else 's'}"
    hours, rest = divmod(minutes, 60)
    return f"about {hours} h {rest:02d} min" if rest else f"about {hours} h"


def prepare_json(transcript) -> dict | None:
    """The preparation as the pages read it, or nothing for sound alone."""
    if transcript is None or not (record_on() and has_picture(transcript.recording)):
        return None
    words, tone = prepare_words(transcript)
    left = seconds_left(transcript) if transcript.prepare_state != DONE else 0
    from core import vision

    return {
        "state": transcript.prepare_state or "none",
        "done": transcript.prepare_done,
        "total": transcript.prepare_total,
        "seconds_left": left,
        "line": words,
        "tone": tone,
        "scheduled": vision.scheduled(),
        # The night's hours, for the summary form's line (v1.54.2).
        "window": vision.window_words(),
    }


# The Digest (Phase 4, chapter 6) -------------------------------------------------
#
# One text per Transcript, made in the summary's lane after the record: the
# Transcript in windows, each with the camera lines in it, condensed by one
# call each into a time-ordered record where every line says said, seen or
# both. Kept part by part with what each was made from, so the next summary
# remakes only the parts whose words or descriptions changed. Nobody reads it.


def digest_windows(
    lines: list, budget: int, forced: set[str] | None = None
) -> list[tuple[int, int]]:
    """The windows of the Transcript, cut on line boundaries, each within the
    budget, and cut before any line in `forced` (the splits a cut-off part
    made) whatever the budget says."""
    windows: list[tuple[int, int]] = []
    forced = forced or set()
    start = 0
    used = 0
    for index, line in enumerate(lines):
        cost = prompts.tokens(prompts.render([line])) + 1
        split_here = str(line.segment_id) in forced
        if index > start and (split_here or used + cost > budget):
            windows.append((start, index))
            start, used = index, 0
        used += cost
    if start < len(lines) or not windows:
        windows.append((start, len(lines)))
    return windows


def digest_signature(lines: list, moments: list) -> str:
    """What a part was made from, hashed: its lines and the descriptions in them."""
    digest = hashlib.sha256()
    for line in lines:
        digest.update(
            f"{line.segment_id}|{line.start}|{line.speaker}|{line.text}\n".encode()
        )
    for one in moments:
        digest.update(
            f"{one.pk}|{one.span_start}|{one.span_end}|{one.text}|{one.edited}\n".encode()
        )
    return digest.hexdigest()


def _moments_in(moments: list, start: float, end: float) -> list:
    """The described Moments whose spans fall in the window."""
    found = []
    for one in moments:
        a, b = prompts.span_of(one)
        if b >= start and a < end:
            found.append(one)
    return found


def digest_plan(transcript) -> list[dict]:
    """Each window with its span, its lines, its Moments and its signature."""
    recording = transcript.recording
    lines = prompts.lines_of(transcript)
    if not lines:
        return []
    moments = list(transcript.moments.filter(state=DONE).exclude(text=""))
    windows = digest_windows(
        lines,
        settings_store.digest_window_tokens(),
        set(transcript.digest_splits or []),
    )
    length = float(recording.duration_seconds or 0.0) or (lines[-1].start + 1.0)
    plan = []
    for number, (first, last) in enumerate(windows, start=1):
        start = 0.0 if number == 1 else lines[first].start
        end = lines[windows[number][0]].start if number < len(windows) else length
        mine = _moments_in(moments, start, end)
        plan.append(
            {
                "number": number,
                "total": len(windows),
                "start": start,
                "end": end,
                "lines": lines[first:last],
                "moments": mine,
                "signature": digest_signature(lines[first:last], mine),
            }
        )
    return plan


def digest_current(transcript) -> bool:
    """Whether every part stands for what the Transcript and the record hold now."""
    parts = list(transcript.digest_parts.all())
    plan = digest_plan(transcript)
    if not plan or len(parts) != len(plan):
        return False
    have = {one.signature for one in parts if one.text}
    return all(one["signature"] in have for one in plan)


def digest_text(transcript) -> str:
    """The Digest as it stands, part after part, or nothing."""
    return "\n".join(
        one.text for one in transcript.digest_parts.all() if one.text
    ).strip()


def digest_made_at(transcript):
    """When the Digest was last made: the newest part's time."""
    newest = transcript.digest_parts.exclude(made_at=None).order_by("-made_at").first()
    return newest.made_at if newest is not None else None


def make_digest(transcript, *, asked_by, summary=None, progress=None) -> str:
    """The Digest brought current: only the stale parts are made again.

    Called in the summary's lane, after the record. Raises the engine's
    Problem, which fails the Summary the ordinary way.
    """
    recording = transcript.recording
    ground = PromptTemplate.named(PromptTemplate.GROUND_RULES)
    template = PromptTemplate.named(PromptTemplate.DIGEST)
    templates_line = f"ground-rules v{ground.version}; Digest v{template.version}"
    # A part that comes back cut off at the cap means the window held more
    # than the cap could condense: the window is split in two at its middle
    # line, the split kept on the Transcript, and the plan started over. The
    # parts already made keep their signatures and are not made again; a
    # one-line window cannot split and its part is kept, marked cut.
    while True:
        plan = digest_plan(transcript)
        if not plan:
            return ""
        texts, split = _make_digest_parts(
            transcript,
            recording,
            plan,
            ground,
            template,
            templates_line,
            asked_by=asked_by,
            summary=summary,
            progress=progress,
        )
        if not split:
            break
    transcript.digest_parts.exclude(
        signature__in=[one["signature"] for one in plan]
    ).delete()
    return "\n".join(texts).strip()


def _split_windows(transcript, plan, number) -> int:
    """The window whose part came back cut off is split at its middle line,
    and so is every later window no part has been made for yet: they were cut
    to the same budget from the same kind of talk, and one call each to learn
    the same thing would be the v1.53.0 waste (ten calls thrown away on one
    video). Returns how many windows were split, so the count the pages show
    can grow by as many."""
    made = {one.signature for one in transcript.digest_parts.all() if one.text}
    splits = list(transcript.digest_splits or [])
    added = 0
    for window_plan in plan:
        if window_plan["number"] < number:
            continue
        if window_plan["number"] > number and window_plan["signature"] in made:
            continue
        lines = window_plan["lines"]
        if len(lines) < 2:
            continue
        # A later window keeps its start as a cut too, or the budget would
        # pack the lines afresh across the old boundaries and move them.
        if window_plan["number"] > number:
            first = str(lines[0].segment_id)
            if first not in splits:
                splits.append(first)
        middle = str(lines[len(lines) // 2].segment_id)
        if middle not in splits:
            splits.append(middle)
            added += 1
    transcript.digest_splits = splits
    transcript.save(update_fields=["digest_splits"])
    _prepare_grow(transcript, added)
    return added


def _prepare_grow(transcript, more: int) -> None:
    """More parts to make than the plan counted: the total the pages show
    grows with them, so the count never reads 5 of 4."""
    if more <= 0 or transcript.prepare_state != PREPARING:
        return
    transcript.prepare_total = models.F("prepare_total") + more
    transcript.save(update_fields=["prepare_total"])
    transcript.refresh_from_db(fields=["prepare_total"])


def _make_digest_parts(
    transcript,
    recording,
    plan,
    ground,
    template,
    templates_line,
    *,
    asked_by,
    summary,
    progress,
) -> tuple[list[str], bool]:
    """One pass over the plan: the stale parts made, in order. Returns the
    texts and whether a window was split, in which case the pass stopped
    there and the caller plans again."""
    existing = {one.signature: one for one in transcript.digest_parts.all()}
    texts = []
    for window_plan in plan:
        number = window_plan["number"]
        part = existing.get(window_plan["signature"])
        if part is not None and part.text:
            if part.number != number:
                part.number = number
                part.save(update_fields=["number"])
            texts.append(part.text)
            continue
        if summary is not None:
            summary.stage = f"condensing {number} of {window_plan['total']}"
            summary.save(update_fields=["stage"])
        started = time.monotonic()
        usage: dict = {}
        mine = window_plan["moments"]
        answer_cap = cap(settings_store.digest_part_cap())
        system = prompts.system_message(
            ground.text,
            template.text,
            prompts.with_camera_rules(prompts.DIGEST_FORMAT, mine),
        )
        user = "\n\n".join(
            part
            for part in [
                prompts.nature_line(recording, transcript),
                clock_line(transcript),
                prompts.digest_input(
                    number,
                    window_plan["total"],
                    window_plan["start"],
                    window_plan["end"],
                    prompts.render(window_plan["lines"]),
                    prompts.camera_lines(mine),
                ),
            ]
            if part
        )
        try:
            if not prompts.fits(system, user, answer_cap=answer_cap, window=window()):
                raise engine.Problem(engine.TOO_LONG, "a digest window would not fit")
            answer = engine.complete(
                _messages(system, user),
                max_completion_tokens=answer_cap,
                thinking=False,
                timeout=time_limit("summary"),
                **SAMPLING,
            )
            usage = answer
            text = answer["text"].strip()
            if not text:
                raise engine.Problem(engine.BAD_OUTPUT, "an empty digest part")
        except engine.Problem as problem:
            _record(
                "digest",
                recording,
                actor=asked_by,
                templates=templates_line,
                model="",
                usage=usage,
                started=started,
                outcome=problem.reason,
                reason=problem.reason,
                part=number,
                parts=window_plan["total"],
            )
            raise
        cut = answer["finish_reason"] == "length"
        if cut and len(window_plan["lines"]) > 1:
            _record(
                "digest",
                recording,
                actor=asked_by,
                templates=templates_line,
                model=answer["model"],
                usage=usage,
                started=started,
                outcome="ok",
                part=number,
                parts=window_plan["total"],
                cut=True,
                split=True,
            )
            _split_windows(transcript, plan, number)
            return texts, True
        if part is None:
            part = DigestPart(transcript=transcript, number=number)
        part.number = number
        part.span_start = window_plan["start"]
        part.span_end = window_plan["end"]
        part.signature = window_plan["signature"]
        part.text = text
        part.cut_short = cut
        part.moments_used = len(mine)
        part.model = answer["model"]
        part.made_at = timezone.now()
        part.seconds = round(time.monotonic() - started, 1)
        part.save()
        _record(
            "digest",
            recording,
            actor=asked_by,
            templates=templates_line,
            model=part.model,
            usage=usage,
            started=started,
            outcome="ok",
            part=number,
            parts=window_plan["total"],
            cut=cut,
        )
        texts.append(text)
        if progress is not None:
            progress()
    return texts, False


OVERVIEW_MOST = 600
KNOWN_PARTS_LOWER = frozenset(one.lower() for one in prompts.KNOWN_PARTS)


def overviews_for(recordings) -> dict:
    """Every recording's Overview in one reading of the Summaries (Phase 9
    chapter 6): the newest finished Summary of its current Transcript, else
    its newest finished Summary; "" for a recording with none."""
    by_recording: dict = {}
    ids = [one.pk for one in recordings]
    if not ids:
        return {}
    transcripts = {one.pk: getattr(one, "transcript", None) for one in recordings}
    for summary in Summary.objects.filter(recording_id__in=ids, state=DONE).order_by(
        "-created"
    ):
        transcript = transcripts.get(summary.recording_id)
        current = (
            transcript is not None and summary.transcript_created == transcript.created
        )
        held = by_recording.get(summary.recording_id)
        if held is None or (current and not held[0]):
            by_recording[summary.recording_id] = (current, summary.text or "")
    return {pk: overview_text(text) for pk, (_, text) in by_recording.items()}


def overview_of(recording) -> str:
    """The Overview of a recording's newest finished Summary (Phase 9
    chapters 4 and 6): the lines after its Overview or Summary heading up to
    the next heading; failing such a heading, its first part; a text with no
    heading, its first 600 characters cut at a sentence end. Nothing when
    the recording has no Summary. The Summary's own text, kept for its own
    sake; nothing is indexed."""

    transcript = getattr(recording, "transcript", None)
    summaries = Summary.objects.filter(recording=recording, state=DONE).order_by(
        "-created"
    )
    chosen = None
    if transcript is not None:
        chosen = summaries.filter(transcript_created=transcript.created).first()
    if chosen is None:
        chosen = summaries.first()
    if chosen is None or not (chosen.text or "").strip():
        return ""
    return overview_text(chosen.text)


def overview_text(text: str) -> str:
    """The Overview inside a Summary's text: the rule overview_of states."""
    import re

    if not (text or "").strip():
        return ""
    lines = [one.rstrip() for one in text.splitlines()]

    def heading_of(line: str) -> str:
        bare = re.sub(r"^[#*\s]+|[*\s]+$", "", line).strip()
        if not bare or len(bare) > 60:
            return ""
        if bare.endswith(":"):
            return bare[:-1].strip().lower()
        return bare.lower() if bare.lower() in KNOWN_PARTS_LOWER else ""

    taken: list[str] = []
    first_part: list[str] = []
    inside = False
    seen_heading = False
    for line in lines:
        head = heading_of(line)
        if head:
            if inside:
                break
            seen_heading = True
            inside = head in ("overview", "summary")
            continue
        words = line.strip()
        if not words:
            continue
        if inside:
            taken.append(words)
        elif not seen_heading or not taken:
            # Before any heading, or under a heading that is not the
            # overview: the first part, kept in case no overview comes.
            first_part.append(words)
    text = " ".join(taken) if taken else " ".join(first_part)
    if len(text) > OVERVIEW_MOST:
        cut = text[:OVERVIEW_MOST]
        end = max(cut.rfind(". "), cut.rfind("! "), cut.rfind("? "))
        text = cut[: end + 1] if end > 200 else cut.rsplit(" ", 1)[0] + "..."
    return text.strip()


def unnamed_speakers(transcript) -> list[str]:
    """Speakers still wearing the app's own label, Speaker n or Side n Speaker n."""
    names = (
        transcript.segments.filter(same_as_other_side=False)
        .exclude(speaker="")
        .order_by("speaker")
        .values_list("speaker", flat=True)
        .distinct()
    )
    from core import call_system

    return [
        name for name in names if _is_a_label(name) and not call_system.is_system(name)
    ]


def _is_a_label(name: str) -> bool:
    parts = name.split()
    return bool(parts) and parts[0] in ("Speaker", "Side") and parts[-1].isdigit()


def through_also_called(kept: list[dict], recording, taken: set[str]) -> list[dict]:
    """The name rule of Also called (ADR 0021, v1.140.0): a name heard on
    the recording that is a form on one of the Case's People reaches that
    Person, with the form kept as the reason; a form two People share is
    withheld, and a Person already named on this Transcript is not offered
    again under a form."""
    if not getattr(recording, "case_id", None):
        return kept
    from core import people

    by_form = people.by_also_called(recording.case)
    if not by_form:
        return kept
    out = []
    held = {name.casefold() for name in taken}
    for one in kept:
        owners = by_form.get(" ".join(one["name"].split()).casefold(), [])
        if len(owners) > 1:
            continue
        if len(owners) == 1 and owners[0].name.casefold() != one["name"].casefold():
            if owners[0].name.casefold() in held:
                continue
            one = dict(one, form=one["name"], name=owners[0].name)
        out.append(one)
    return out


def suggest_names(run_id) -> None:
    """One call for the whole Transcript, replacing every pending suggestion."""
    run = (
        SuggestionRun.objects.filter(pk=run_id)
        .select_related("transcript", "transcript__recording")
        .first()
    )
    if run is None or run.state not in (QUEUED, RUNNING):
        return
    transcript = run.transcript
    recording = transcript.recording
    started = time.monotonic()
    ground = PromptTemplate.named(PromptTemplate.GROUND_RULES)
    template = PromptTemplate.named(PromptTemplate.SUGGESTIONS)
    templates_line = (
        f"ground-rules v{ground.version}; Speaker suggestions v{template.version}"
    )
    run.state = RUNNING
    run.save(update_fields=["state"])

    usage: dict = {}
    try:
        problem = _unreachable()
        if problem:
            raise problem
        lines = prompts.lines_of(transcript, without_system=True)
        unnamed = unnamed_speakers(transcript)
        if len(unnamed) < 2:
            raise engine.Problem(engine.ERROR, "fewer than two unnamed speakers")
        all_names = set(
            transcript.segments.exclude(speaker="")
            .values_list("speaker", flat=True)
            .distinct()
        )
        taken = {name for name in all_names if not _is_a_label(name)}
        # Inside a Case the People come first, then the Vocabularies; the roles
        # are the Admin's list; the evidence is what the app found itself.
        from core import people

        known = people.known_names(recording)
        found = prompts.evidence(lines)
        system = prompts.system_message(
            ground.text, template.text, prompts.SUGGESTIONS_FORMAT
        )
        user = "\n\n".join(
            [
                prompts.nature_line(recording, transcript),
                prompts.render(lines),
                prompts.suggestions_input(unnamed, known),
                prompts.roles_line(people.roles()),
                prompts.evidence_lines(found),
            ]
        )
        suggestions_cap = settings_store.suggestions_answer_cap()
        if not prompts.fits(
            system, user, answer_cap=cap(suggestions_cap), window=window()
        ):
            raise engine.Problem(engine.TOO_LONG, "the transcript is too long")

        raw = None
        for attempt in (1, 2):
            answer = engine.complete(
                _messages(system, user),
                max_completion_tokens=cap(suggestions_cap),
                thinking=thinking(),
                timeout=time_limit("speaker_suggestions"),
                schema=prompts.suggestions_schema(unnamed),
                **SUGGESTION_SAMPLING,
            )
            usage = answer
            try:
                try:
                    parsed = json.loads(answer["text"])
                except ValueError:
                    # Cut off at the cap: keep the entries that were finished.
                    parsed = json.loads(prompts.salvage_json(answer["text"]))
                raw = parsed.get("suggestions", [])
                if not isinstance(raw, list):
                    raise ValueError("not a list")
                break
            except (ValueError, AttributeError) as bad:
                if attempt == 2:
                    raise engine.Problem(
                        engine.BAD_OUTPUT, "invalid suggestion JSON twice"
                    ) from bad
        kept = prompts.keep_suggestions(raw or [], unnamed, taken, lines, found)
        kept = through_also_called(kept, recording, taken)

        transcript.suggestions.filter(state=Suggestion.PENDING).delete()
        for one in kept:
            Suggestion.objects.create(
                transcript=transcript,
                speaker=one["speaker"],
                name=one["name"],
                kind=one["kind"],
                confidence=one["confidence"],
                basis=one.get("basis", ""),
                form=one.get("form", ""),
                line=one["line"],
                segment_id=one["segment_id"],
                start=one["start"],
                quote=one["quote"],
            )
        run.found = len(kept)
        run.state = DONE
        run.reason_class = ""
        run.finished_at = timezone.now()
        run.save()
        _record(
            "speaker_suggestions",
            recording,
            actor=run.asked_by,
            templates=templates_line,
            model=answer["model"],
            usage=usage,
            started=started,
            outcome="ok",
        )
    except engine.Problem as problem:
        run.state = FAILED
        run.reason_class = problem.reason
        run.finished_at = timezone.now()
        run.save(update_fields=["state", "reason_class", "finished_at"])
        _record(
            "speaker_suggestions",
            recording,
            actor=run.asked_by,
            templates=templates_line,
            model="",
            usage=usage,
            started=started,
            outcome=problem.reason,
            reason=problem.reason,
        )


def what_to_say(reason: str) -> str:
    """The person's line for a failed call, from the engine's own table."""
    if reason == THOUGHT_AWAY:
        return THOUGHT_IT_AWAY
    if reason in MOMENT_SAYS:
        return MOMENT_SAYS[reason]
    return engine.WHAT_TO_SAY.get(reason, engine.WHAT_TO_SAY.get(engine.ERROR, ""))

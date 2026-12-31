"""Admin settings: the ones an Admin changes in the panel, not in a file.

`.env` holds what an office cannot change without a restart, such as the
hostname and the folders. These are the other kind: an Admin changes them
while the app runs and they take effect on the next thing that reads them.

Every row here is the admin settings catalogue's, with its name, its help, its
default, and the "When changed" line the panel prints beneath the control, so
that the panel has nothing of its own to say about a setting and the two
cannot drift apart. Phase 2 rows are absent rather than greyed.
"""

from __future__ import annotations

import os
import re
import threading
from dataclasses import dataclass, field
from datetime import timedelta

from django.db import models

# The kinds of setting. A kind decides how it is stored, how it is checked,
# and which control the panel draws.
NUMBER = "number"
TOGGLE = "toggle"
CHOICE = "choice"
TEXT = "text"

# The two models that write an upload (ADR 0035, v1.320.0), as the service's
# request names each and as a page does. Both write the speech in its own
# language, so the English of either is the chat engine's (ADR 0026).
COHERE_TRANSCRIBE = "cohere-transcribe"
QWEN3_ASR = "qwen3-asr"
COHERE_TRANSCRIBE_NAME = "Cohere Transcribe"
QWEN3_ASR_NAME = "Qwen3-ASR"
AS_SPOKEN = (COHERE_TRANSCRIBE, QWEN3_ASR)
# The fourteen languages Cohere Transcribe knows, from the model's card; an
# upload that names any other goes to Whisper (none can be chosen on the
# Upload page from v1.320.1, whose box offers these alone). The service
# carries the same list (its recognising.COHERE_LANGUAGES).
COHERE_LANGUAGES = frozenset(
    {"ar", "de", "el", "en", "es", "fr", "it", "ja", "ko", "nl", "pl", "pt", "vi", "zh"}
)

# The panel's Settings pages, in the order the rail lists them.
FEATURES = "features"
LIMITS = "limits"
TRANSCRIPTION = "transcription"
ASSISTANT = "assistant"
VISION = "vision"
INCIDENTS = "incidents"
SPEAKERS = "speakers"
NOTICES = "notices"
SIGN_IN = "sign-in"
AUDIT = "audit"
CASES = "cases"
APPEARANCE = "appearance"
EMAIL = "email"
DOCUMENTS = "documents"
# Not a Settings page: these rows are edited on the Templates page, at once,
# outside the tray, like the prompt templates beside them.
TEMPLATES = "templates"
# Not a Settings page either (Phase 13 chapter 17): the Endpoint's switch and
# its three limits are set on the Endpoints page, at once, outside the tray.
ENDPOINTS = "endpoints"

# The Recording types the app ships with, one per line. A type an office
# removes stays on the Recordings that already hold it.
# The watch phrases shipped (Phase 7 chapter 2): words the office always
# wants an event for, one per line; an office edits the list to its practice.
SHIPPED_WATCH_PHRASES = "\n".join(
    [
        "gun",
        "firearm",
        "pistol",
        "rifle",
        "shotgun",
        "knife",
        "weapon",
        "armed",
        "shoot",
        "shot",
        "shots fired",
        "taser",
        "tase",
        "pepper spray",
        "mace",
        "stop resisting",
        "get on the ground",
        "hands behind your back",
        "I can't breathe",
        "not breathing",
        "ambulance",
        "bleeding",
        "medic",
        "use of force",
        "you're under arrest",
        "you are under arrest",
        "right to remain silent",
        "Miranda",
        "understand your rights",
        "lawyer",
        "attorney",
        "I want a lawyer",
        "I don't want to talk",
        "can I search",
        "mind if I search",
        "consent",
        "search warrant",
        "warrant",
        "probable cause",
        "step out of the vehicle",
        "open the trunk",
        "I did it",
        "it was me",
        "going to kill",
        "I'll kill",
        "threatened",
        "drugs",
        "narcotics",
        "fentanyl",
        "meth",
        "cocaine",
        "marijuana",
        "weed",
        "stolen",
        "identification",
        "licence",
        "license",
        "registration",
    ]
)
WATCH_PHRASES_MOST = 200

# The Call system's shipped phrases (ADR 0021, v1.138.0): a prepaid-call
# system's announcements and prompts in generic form, one per line, matched
# as words inside a line. An office edits the list for its vendor.
SHIPPED_CALL_SYSTEM_PHRASES = "\n".join(
    (
        "this call is from",
        "this is a call from",
        "you have a call from",
        "a prepaid call from",
        "a prepaid debit call from",
        "an inmate at",
        "a correctional facility",
        "to accept this call",
        "to refuse this call",
        "to decline this call",
        "to block this call",
        "subject to monitoring and recording",
        "may be monitored and recorded",
        "this call is being recorded",
        "you have one minute remaining",
        "your call will be disconnected",
        "this call will be disconnected",
        "please wait while your call is being connected",
        "please wait while your call is being processed",
        "it may take several minutes to connect",
        "your current balance is",
        "this call will cost you",
        "for each additional minute",
        "the maximum call duration",
        "for english, press",
        "for a collect call, press",
        "thank you for using",
        "please hold",
        "please enter",
        "please wait while",
        "subject to monitoring",
        "the call is now connected",
        "you may begin speaking",
    )
)

SHIPPED_RECORDING_TYPES = "\n".join(
    [
        "Body camera",
        "Jail call",
        "Interview",
        "Phone call",
        "Hearing",
        "Meeting",
        "Dictation",
        "Other",
    ]
)

PAGES = [
    (FEATURES, "Features"),
    (LIMITS, "Limits"),
    (TRANSCRIPTION, "Transcription defaults"),
    (ASSISTANT, "AI assistant"),
    (VISION, "Vision"),
    (INCIDENTS, "Incidents"),
    (SPEAKERS, "Speakers"),
    (NOTICES, "Notices"),
    (SIGN_IN, "Sign-in and directory"),
    (AUDIT, "Audit settings"),
    # "Case settings" from v1.275.0: "Cases" in the Panel's menu read as the
    # app's own Cases place, two entries under the app menu's.
    (CASES, "Case settings"),
    (DOCUMENTS, "Documents"),
    (APPEARANCE, "Appearance"),
    (EMAIL, "Email"),
]


def background_at_once_default() -> int:
    """Where Background work at once starts (ADR 0031): the number in .env
    when it is 1 to 4, else four, the assistant's four lanes. The install
    writes four for an office's own engine (v1.269.1; in v1.269.0 it worked
    a number out from the working room, 2 on a 72 GB card, which the load
    test of 2026-12-14 found no better for people)."""
    try:
        given = int(os.environ.get("BACKGROUND_AT_ONCE", "").strip())
    except ValueError:
        return 4
    return given if 1 <= given <= 4 else 4


@dataclass(frozen=True)
class Definition:
    """One setting: what it is, what it may be, and what it starts as."""

    key: str
    page: str
    name: str
    kind: str
    default: object
    what_it_does: str
    # What a change does beyond "from the next time". Empty when that is all
    # there is to say, and the page then prints no "When changed" line
    # (v1.289.0, the Limits page first; the other pages as each is reworded).
    when_changed: str = ""
    least: int | None = None
    most: int | None = None
    unit: str = ""
    choices: tuple = ()
    lines: int = 3
    # Vocabulary is content, so its audit row says only that it changed.
    content: bool = False
    # A toggle this setting is greyed under while that toggle is off. The
    # value is kept; only the control is closed, and the page says so.
    needs: str = ""
    # Greyed while mail is not configured (SMTP_HOST and MAIL_FROM in .env),
    # which no toggle can turn on. The value is kept, as under `needs`.
    needs_mail: bool = False
    # Greyed unless another setting holds one value: (key, value). The value
    # is kept, as under `needs`.
    needs_value: tuple = ()
    # The heading a page groups this setting under (the Vision page); empty
    # rows sit under no heading.
    group: str = ""
    aliases: tuple = field(default=(), repr=False)


def _rows() -> list[Definition]:
    return [
        # Features -------------------------------------------------------------
        Definition(
            key="diarization_available",
            page=FEATURES,
            name="Diarization available",
            kind=TOGGLE,
            default=True,
            what_it_does=(
                "Users can have a Recording split by who is speaking (Speaker "
                "1, Speaker 2)."
            ),
            when_changed=(
                "Off hides the Diarization choice on the Upload page. "
                "Recordings already processed keep their Speakers, and Jobs "
                "already waiting run as submitted."
            ),
        ),
        Definition(
            key="translation_available",
            page=FEATURES,
            name="Translation available",
            kind=TOGGLE,
            default=True,
            what_it_does=(
                "Users can ask for a Recording in another language to be put "
                "into English (Translate to English)."
            ),
            when_changed=(
                "Off hides the choice. A Recording with more than one language "
                "is then transcribed in its main language alone, with a "
                "warning, whatever the mixed-language setting says."
            ),
        ),
        Definition(
            key="clips_available",
            page=FEATURES,
            name="Clips available",
            kind=TOGGLE,
            default=True,
            what_it_does=(
                "Users can save a stretch of a Recording as a playable file of "
                "its own, a Clip. Compilations and Multiviews come with it."
            ),
            when_changed=(
                "Off hides New Clip, the Clips sheet and the Clips page, and "
                "leaves Clips out of the sign-out dialog and Download "
                "everything. Clips already made stay until their Recording "
                "goes."
            ),
        ),
        # Documents beside the cameras (Phase 8 chapter 4, part 1).
        Definition(
            key="documents",
            page=DOCUMENTS,
            name="Documents",
            kind=TOGGLE,
            default=True,
            what_it_does=(
                "Users can add a PDF to a case as a police report (Add a "
                "document on the Documents tab) and have it read against the "
                "case, an incident or a camera."
            ),
            when_changed=(
                "Off hides the Documents tab, Add a document and the Reports "
                "line on Details. Documents already added are kept, and nothing "
                "reads them."
            ),
        ),
        Definition(
            key="documents_pages_most",
            page=DOCUMENTS,
            name="Largest document",
            kind=NUMBER,
            default=60,
            least=1,
            most=500,
            unit="pages",
            needs="documents",
            what_it_does=(
                "The most pages a PDF may have. A longer one is refused when it "
                "is added, with the reason."
            ),
        ),
        Definition(
            # Documents per case (v1.213.0, Phase 12 chapter 11), in place of
            # Documents per incident or recording (documents_per_home, 3): a
            # document belongs to the case now, so the cap does too.
            key="documents_per_case",
            page=DOCUMENTS,
            name="Documents per case",
            kind=NUMBER,
            default=12,
            least=1,
            most=50,
            unit="documents",
            needs="documents",
            what_it_does=(
                "The most documents a case can hold, counting reports and saved "
                "pictures of the Map together. At the limit, Add a document and "
                "Save a picture are refused, with the reason."
            ),
        ),
        Definition(
            key="documents_ocr",
            page=DOCUMENTS,
            name="Read scans with OCR",
            kind=TOGGLE,
            default=True,
            needs="documents",
            what_it_does=(
                "A scanned page, which has no words of its own, is read from "
                "its picture and marked as read by OCR. English only."
            ),
            when_changed=(
                "Off keeps and shows a scan and says its words were not read."
            ),
        ),
        Definition(
            key="documents_reading_most",
            page=DOCUMENTS,
            name="Reading ceiling",
            kind=NUMBER,
            default=400,
            least=5,
            most=5000,
            unit="paragraphs",
            needs="documents",
            what_it_does=(
                "The most paragraphs of documents a question can read in full. "
                "Past that, only the paragraphs that match the question are "
                "read, and the answer says so."
            ),
        ),
        Definition(
            key="documents_compare",
            page=DOCUMENTS,
            name="Compare with the report",
            kind=TOGGLE,
            default=True,
            needs="documents",
            what_it_does=(
                "Users can have the AI assistant compare a report with the "
                "recordings of a whole case, an incident or one camera. Each "
                "finding cites the report's paragraph and the moment on the "
                "recording, and is marked Agrees, Differs, Officer says so, Not "
                "found or Not in the report. Needs Chat, on the AI assistant page."
            ),
            when_changed=(
                "Off hides Compare with the report; comparisons already made stay."
            ),
        ),
        Definition(
            key="documents_compare_answer_tokens",
            page=DOCUMENTS,
            name="Comparison answer cap",
            kind=NUMBER,
            default=6000,
            least=500,
            most=16000,
            unit="tokens",
            needs="documents_compare",
            what_it_does=(
                "A long report is compared a few pages at a time. This is the "
                "longest list of findings the AI assistant may give for one "
                "stretch; the comparison's status line counts each answer cut "
                "short."
            ),
        ),
        Definition(
            key="documents_compare_left_out_most",
            page=DOCUMENTS,
            name="Omissions at most",
            kind=NUMBER,
            default=15,
            least=5,
            most=100,
            unit="findings",
            needs="documents_compare",
            what_it_does=(
                "The most events one comparison may list as left out of the "
                "report, the ones that matter most first."
            ),
        ),
        Definition(
            key="documents_compare_time_seconds",
            page=DOCUMENTS,
            name="Comparison time limit",
            kind=NUMBER,
            default=600,
            least=30,
            most=3600,
            unit="seconds",
            needs="documents_compare",
            what_it_does=(
                "How long the AI assistant may take over one stretch. Doubled "
                "while Let the model think before answering is on."
            ),
        ),
        Definition(
            key="documents_compare_stills",
            page=DOCUMENTS,
            name="Stills in Comparison to Word",
            kind=TOGGLE,
            default=True,
            needs="documents_compare",
            what_it_does=(
                "In Comparison to Word for a whole case, a still from the "
                "recording is printed beside each reading that says otherwise, "
                "and beside each claim the recordings agree on. Off prints the "
                "words alone."
            ),
        ),
        Definition(
            key="documents_compare_stills_most",
            page=DOCUMENTS,
            name="Most stills in Comparison to Word",
            kind=NUMBER,
            default=60,
            least=0,
            most=300,
            unit="stills",
            needs="documents_compare_stills",
            what_it_does=(
                "The document is made while the user waits, and each still is "
                "cut from its video. Past this many, the remaining readings "
                "print without a still, and the document says how many."
            ),
        ),
        Definition(
            key="reports",
            page=FEATURES,
            name="Reports",
            kind=TOGGLE,
            default=True,
            what_it_does=(
                "Users can tell the Admins about a problem from any page "
                "(Report a problem)."
            ),
            when_changed=(
                "Off hides the link on every page. Reports already sent stay on "
                "the Reports page."
            ),
        ),
        # Cases ----------------------------------------------------------------
        Definition(
            key="folder_management",
            page=CASES,
            name="Folder management",
            kind=TOGGLE,
            default=False,
            what_it_does=(
                "Users can keep Recordings in Cases, which stay after they sign "
                "out. With it off, uploads live only in a user's Workspace, "
                "which ends with their session. Users see the word cases, never "
                "folders."
            ),
            when_changed=(
                "Off hides every Case from everyone, Admins included, and keeps "
                "it: nothing is deleted, and each Retention clock pauses. On "
                "brings the Cases pages back and the clocks resume."
            ),
        ),
        # Maps (Phase 12 chapter 1): a camera's path from the file beside its
        # video, on the case's Map tab.
        Definition(
            key="maps",
            page=FEATURES,
            name="Maps",
            kind=TOGGLE,
            default=True,
            needs="folder_management",
            what_it_does=(
                "A case gets a Map tab showing where each camera went, on a "
                "street map with a clock, from the camera's path file (.vtt, "
                "exported beside the video), which users add on the Map tab."
            ),
            when_changed=(
                "Off hides the Map tab and the street map. Path files already "
                "added stay."
            ),
        ),
        Definition(
            key="live_recording",
            page=FEATURES,
            name="Live recording",
            kind=TOGGLE,
            default=False,
            needs="folder_management",
            what_it_does=(
                "Users can record from an office computer's microphone, in the "
                "browser, into a case. When it ends, the recording goes to the "
                "front of the Queue."
            ),
            when_changed=(
                "Off hides Record everywhere. A recording in progress finishes."
            ),
        ),
        Definition(
            key="dictation",
            page=FEATURES,
            name="Record now",
            kind=TOGGLE,
            default=False,
            needs="live_recording",
            what_it_does=(
                "Users can record without a case, from Record now in the menu: "
                "a dictation, a meeting in the room, or a call on the computer. "
                "It is kept under Recorded here on My recordings, with a memo "
                "or summary one click away, and sent to colleagues one at a "
                "time."
            ),
            when_changed=(
                "Off hides Record now and Recorded here. Every recording made "
                "there is kept."
            ),
        ),
        Definition(
            key="live_longest_minutes",
            page=LIMITS,
            name="Longest live recording",
            kind=NUMBER,
            default=180,
            least=10,
            most=480,
            unit="minutes",
            needs="live_recording",
            what_it_does=(
                "A recording made on the Record page stops by itself at this length."
            ),
        ),
        Definition(
            key="sharing",
            page=CASES,
            name="Sharing",
            kind=TOGGLE,
            default=False,
            needs="folder_management",
            what_it_does=(
                "A Case's owner can share it with named colleagues, who can "
                "then open it and work in it. Recordings they add count against "
                "the owner's space."
            ),
            when_changed=(
                "Off hides the Share button, the Shared with panel, and shared "
                "Cases from the lists of those they were shared with. Every "
                "Share is kept, and On restores them."
            ),
        ),
        # The Retention policy's three, greyed while Folder management is off.
        # One office-wide number each: there is no per-Case value anywhere.
        Definition(
            key="retention_days",
            page=CASES,
            name="Retention period",
            kind=NUMBER,
            default=30,
            least=7,
            most=3650,
            unit="days",
            needs="folder_management",
            what_it_does=(
                "A Case nobody uses for this many days is moved to the Recycle "
                "bin by the nightly sweep. Any use of the Case starts its clock "
                "over, and days while Folder management is off do not count."
            ),
            when_changed=(
                "A Case already past the new number goes to the Recycle bin "
                "that night, at half past three."
            ),
        ),
        # Recorded here's own number (v1.266.0): a recording kept on its own
        # was kept by the Retention period until then. Under Record now, not
        # Folder management, since Recorded here exists without Cases.
        Definition(
            key="recorded_here_days",
            page=CASES,
            name="Recorded here: kept for",
            kind=NUMBER,
            default=30,
            least=7,
            most=3650,
            unit="days",
            needs="dictation",
            what_it_does=(
                "A recording kept under Recorded here on My recordings (made "
                "from Record now, in no case) is deleted after this many days "
                "without use. Opening it, writing its memo or summary, or "
                "sending it starts its clock over. There is no Recycle bin for "
                "these. A recording added to a case follows the Retention "
                "period from then on."
            ),
            when_changed=(
                "A recording already past the new number is deleted that night, "
                "for good; the tray says how many before you apply."
            ),
        ),
        Definition(
            key="warning_days",
            page=CASES,
            name="Warning before deletion",
            kind=NUMBER,
            default=7,
            least=1,
            most=30,
            unit="days",
            needs="folder_management",
            what_it_does=(
                "For this many days before the Retention policy deletes a Case, "
                "the Case carries an amber warning with a Keep button, and the "
                "nightly Retention digest lists it for its owner and those it "
                "is shared with. Always shorter than the Retention period."
            ),
        ),
        Definition(
            key="recycle_bin_days",
            page=CASES,
            name="Recycle bin",
            kind=NUMBER,
            default=30,
            least=1,
            most=365,
            unit="days",
            needs="folder_management",
            what_it_does=(
                "How many days a Case the Retention policy deleted waits in the "
                "Recycle bin, where its owner or an Admin can restore it, "
                "before it is wiped for good. A Case a user deletes does not go "
                "there."
            ),
            when_changed=(
                "Anything in the bin longer than the new number is wiped that night."
            ),
        ),
        # The Preservation copy at deletion (Phase 14 chapter 2, ADR 0030).
        Definition(
            key="preservation_at_deletion",
            page=CASES,
            name="Preservation copy at deletion",
            kind=TOGGLE,
            default=True,
            needs="folder_management",
            what_it_does=(
                "When a Case is deleted, by its owner, by an Admin or by the "
                "Retention policy, its Preservation copy is made first and kept "
                "in Archived: one zip of the case's work as Word documents. "
                "Recordings and documents that were uploaded are listed in it, "
                "not included."
            ),
            when_changed=(
                "Off: nothing is made or kept when a Case is deleted; copies "
                "already in Archived stay their days."
            ),
        ),
        Definition(
            key="preservation_copy_days",
            page=CASES,
            name="Preservation copy kept",
            kind=NUMBER,
            default=30,
            least=1,
            most=365,
            unit="days",
            needs="folder_management",
            what_it_does=(
                "How many days a deleted Case's Preservation copy is kept in "
                "Archived, counted from the day the Case was gone for good."
            ),
            when_changed=("A copy already past the new number is removed that night."),
        ),
        Definition(
            key="recording_types",
            page=CASES,
            name="Recording types",
            kind=TEXT,
            default=SHIPPED_RECORDING_TYPES,
            lines=8,
            what_it_does=(
                "The types a user can pick for a Recording, at upload or later, "
                "one per line."
            ),
            when_changed=(
                "A type removed from the list stays on the Recordings that hold it."
            ),
        ),
        # Appearance -----------------------------------------------------------
        # Phase 7 chapter 5 (v1.67.0): what the chat is called on the pages.
        Definition(
            key="chat_name",
            page=APPEARANCE,
            name="What the chat is called",
            kind=TEXT,
            default="Gideon",
            lines=1,
            needs="chat_available",
            what_it_does=(
                "What users see the chat called: on its tab, the Ask button, "
                "the drawer's heading and an exported conversation's title. "
                "Leave it empty and it is called Chat. The settings pages and "
                "the audit log always say Chat."
            ),
        ),
        Definition(
            key="export_marking",
            page=APPEARANCE,
            group="Exports",
            name="Marking on exports",
            kind=TEXT,
            default="Privileged and confidential. Attorney work product.",
            lines=2,
            what_it_does=(
                "The line printed at the head of every page of every Word "
                "export, above the document's title. Leave it empty to print no "
                "marking."
            ),
        ),
        Definition(
            key="office_name",
            page=APPEARANCE,
            name="Office name",
            kind=TEXT,
            default="",
            lines=1,
            what_it_does=(
                "Your office's name, shown under the logo on the sign-in page "
                "and on the cover of every Word export. Leave it empty and the "
                "app's name stands alone."
            ),
        ),
        # The Email page (Phase 2, Email notifications): two switches and the
        # four Notifications' wordings. Operator mail obeys .env alone.
        Definition(
            key="email_notifications",
            page=EMAIL,
            name="Email notifications",
            kind=TOGGLE,
            default=True,
            needs_mail=True,
            what_it_does=(
                "The switch for every message the app sends to users: the "
                "nightly Retention digest, a case shared or handed over, a "
                "batch finished, a recording sent to a colleague, a "
                "Preservation copy kept, and the three about vision. A user "
                "without an email address gets none, and misses nothing the "
                "app's pages show."
            ),
            when_changed=(
                "Off stops every one of them and hides the Email me tick on the "
                "Upload page. Mail to the Operator address still goes."
            ),
        ),
        Definition(
            key="batch_finished_emails",
            page=EMAIL,
            name="Batch finished emails",
            kind=TOGGLE,
            default=True,
            needs_mail=True,
            what_it_does=(
                "Users can ask for one message when their batch is done, with "
                'the tick "Email me when this batch finishes" on the Upload '
                "page."
            ),
            when_changed=(
                "Off hides the tick. A batch already ticked still gets its message."
            ),
        ),
        Definition(
            key="dictation_by_email",
            page=EMAIL,
            name="Dictation by email",
            kind=TOGGLE,
            default=False,
            needs_mail=True,
            what_it_does=(
                "When a user sends a recording to a colleague with Send to, the "
                "message carries the memo or summary as a Word file, when one "
                "has been written, and the recording itself up to the size "
                "below. Off: the message carries the link alone. On puts a "
                "recording's words through the office's mail system. The "
                "colleague is always a directory user who has signed in to the "
                "app."
            ),
        ),
        Definition(
            key="attachment_most_mb",
            page=EMAIL,
            name="Largest recording attached",
            kind=NUMBER,
            default=20,
            least=1,
            most=100,
            unit="MB",
            needs="dictation_by_email",
            what_it_does=(
                "With Dictation by email on, the recording itself is attached "
                "up to this size. A larger one is left out, and the message "
                "says so; the link still opens it in the app. Many mail systems "
                "refuse a message above 10 to 25 MB."
            ),
        ),
        Definition(
            key="dictation_subject",
            page=EMAIL,
            name="Recording sent: subject",
            kind=TEXT,
            lines=1,
            default="Gideon Transcribe: {by} sent you a recording",
            needs_mail=True,
            what_it_does=("Placeholders: {name}, {by}, {title}, {link}."),
        ),
        Definition(
            key="dictation_body",
            page=EMAIL,
            name="Recording sent: body",
            kind=TEXT,
            lines=6,
            default=(
                "Hello {name},\n"
                "\n"
                '{by} sent you the recording "{title}". It is under Sent to you '
                "on your My recordings page.\n"
                "\n"
                "Open it: {link}\n"
            ),
            needs_mail=True,
            what_it_does=(
                "Sent at once to the colleague when a recording made with "
                "Record now is sent with Send to. {by} is the sender and {link} "
                "the colleague's My recordings page. With Dictation by email "
                "on, the files ride with it, and the app adds a line when the "
                "recording is too large to attach."
            ),
        ),
        Definition(
            key="digest_subject",
            page=EMAIL,
            name="Retention digest: subject",
            kind=TEXT,
            lines=1,
            default="Gideon Transcribe: cases deleting soon",
            needs_mail=True,
            what_it_does=(
                "Placeholders: {name} and {link}. The four lists are best left "
                "to the body."
            ),
        ),
        Definition(
            key="digest_body",
            page=EMAIL,
            name="Retention digest: body",
            kind=TEXT,
            lines=8,
            default=(
                "Hello {name},\n"
                "\n"
                "These cases delete unless someone uses them:\n"
                "{cases}\n"
                "\n"
                "{shared}\n"
                "\n"
                "{dictations}\n"
                "\n"
                "{copies}\n"
                "\n"
                "Open a case, or press Keep on the Cases page, to start its clock "
                "over: {link}\n"
            ),
            needs_mail=True,
            what_it_does=(
                "Sent each night after the Retention sweep, one message to each "
                "user with something in its last days. The app writes four "
                "lists: {cases}, their own cases about to be deleted; {shared}, "
                "cases shared with them; {dictations}, their recordings under "
                "Recorded here; and {copies}, Preservation copies not yet "
                "saved. A list with nothing in it leaves no gap. {link} is the "
                "Cases page."
            ),
        ),
        # The Preservation copy's mail (Phase 14 chapter 3).
        Definition(
            key="preservation_mail",
            page=EMAIL,
            name="Preservation copy mail",
            kind=TOGGLE,
            default=True,
            needs="email_notifications",
            what_it_does=(
                "When a Case is deleted and its Preservation copy kept, the "
                "copy's owners are told by a message, and reminded in each "
                "night's digest until one of them has downloaded it. The owners "
                "are the Case's owner and anyone marked Also an owner. When "
                "none of them can be mailed, the Operator address is told "
                "instead."
            ),
            when_changed=(
                "Off sends neither the message nor the reminders. The copy is "
                "kept in Archived all the same."
            ),
        ),
        Definition(
            key="preservation_attach",
            page=EMAIL,
            name="Attach the Preservation copy",
            kind=TOGGLE,
            default=False,
            needs="preservation_mail",
            what_it_does=(
                "The zip is attached when the message goes to one user and is "
                "no larger than the limit below. Otherwise, and with this off, "
                "the message carries the link alone. An attachment puts the "
                "Case's written work through the office's mail system."
            ),
        ),
        Definition(
            key="preservation_attach_most_mb",
            page=EMAIL,
            name="Largest Preservation copy attached",
            kind=NUMBER,
            default=20,
            least=1,
            most=100,
            unit="MB",
            needs="preservation_attach",
            what_it_does=(
                "A larger copy is not attached, and the message says so and "
                "gives the link. A file grows by a third in the mail, so a mail "
                "system that takes 30 MB a message holds a file of about 21 MB."
            ),
        ),
        Definition(
            key="preservation_subject",
            page=EMAIL,
            name="Preservation copy kept: subject",
            kind=TEXT,
            lines=1,
            default='Gideon Transcribe: save the Preservation copy of "{case}"',
            needs_mail=True,
            what_it_does=(
                "Placeholders: {name} and {case}. The four blocks the app "
                "writes are best left to the body."
            ),
        ),
        Definition(
            key="preservation_body",
            page=EMAIL,
            name="Preservation copy kept: body",
            kind=TEXT,
            lines=10,
            default=("Hello {name},\n\n{happened}\n\n{copy}\n\n{owners}\n\n{link}\n"),
            needs_mail=True,
            what_it_does=(
                "Sent to a deleted Case's owners when its Preservation copy is "
                "kept. The app writes four blocks: {happened} says how the Case "
                "came to be deleted, {copy} whether the zip is attached, "
                "{owners} who else was sent it (only when more than one), and "
                "{link} where to download it and until when."
            ),
        ),
        Definition(
            key="shared_subject",
            page=EMAIL,
            name="Case shared with you: subject",
            kind=TEXT,
            lines=1,
            default='Gideon Transcribe: {owner} shared the case "{case}" with you',
            needs_mail=True,
            what_it_does=("Placeholders: {name}, {owner}, {case}, {link}."),
        ),
        Definition(
            key="shared_body",
            page=EMAIL,
            name="Case shared with you: body",
            kind=TEXT,
            lines=6,
            default=(
                "Hello {name},\n"
                "\n"
                '{owner} shared the case "{case}" with you. You can do everything '
                "in it except share, rename, transfer, or delete it; recordings you "
                "add count against {owner}'s space.\n"
                "\n"
                "Open it: {link}\n"
            ),
            needs_mail=True,
            what_it_does=(
                "Sent at once to a colleague when a case is shared with them. "
                "{owner} is the case's owner and {link} the case itself."
            ),
        ),
        Definition(
            key="handed_subject",
            page=EMAIL,
            name="Case handed to you: subject",
            kind=TEXT,
            lines=1,
            default='Gideon Transcribe: the case "{case}" is now yours',
            needs_mail=True,
            what_it_does=("Placeholders: {name}, {by}, {case}, {days}, {link}."),
        ),
        Definition(
            key="handed_body",
            page=EMAIL,
            name="Case handed to you: body",
            kind=TEXT,
            lines=6,
            default=(
                "Hello {name},\n"
                "\n"
                '{by} handed you the case "{case}". It deletes in {days} days '
                "unless used, so open it to start its clock over.\n"
                "\n"
                "Open it: {link}\n"
            ),
            needs_mail=True,
            what_it_does=(
                "Sent at once to the new owner when a case is handed over, by "
                "its owner (Transfer) or by an Admin (Reassign). {by} is "
                "whoever handed it over and {days} the days left before the "
                "Retention policy deletes the case unused."
            ),
        ),
        Definition(
            key="batch_subject",
            page=EMAIL,
            name="Batch finished: subject",
            kind=TEXT,
            lines=1,
            default=(
                "Gideon Transcribe: your batch has finished ({done} done, "
                "{failed} failed)"
            ),
            needs_mail=True,
            what_it_does=(
                "Placeholders: {name}, {count}, {done}, {failed}, {where}, "
                "{time}, {link}. {failed_list} and {prepared} are best left to "
                "the body."
            ),
        ),
        Definition(
            key="batch_body",
            page=EMAIL,
            name="Batch finished: body",
            kind=TEXT,
            lines=9,
            default=(
                "Hello {name},\n"
                "\n"
                "Your batch of {count} recordings finished at {time}: {done} "
                "transcribed, {failed} failed.\n"
                "\n"
                "{failed_list}\n"
                "\n"
                "{prepared}\n"
                "\n"
                "The recordings are {where}.\n"
                "\n"
                "Open them: {link}\n"
            ),
            needs_mail=True,
            what_it_does=(
                "Sent once, to a user who ticked Email me when this batch "
                "finishes, when the last recording has ended and any vision or "
                "translation still running for it has finished. The app writes "
                "{failed_list}, one line for each recording that failed; "
                "{prepared}, how the vision step went and what is left for "
                "tonight, or nothing; and {where}, where the recordings are. "
                "{time} is when it finished."
            ),
        ),
        Definition(
            key="vision_done_subject",
            page=EMAIL,
            name="Vision done: subject",
            kind=TEXT,
            lines=1,
            default=("Gideon Transcribe: {count} enriched with vision in {where}"),
            needs_mail=True,
            what_it_does=(
                "Placeholders: {name}, {count}, {where}, {time}, {link}. "
                "{failed} is best left to the body."
            ),
        ),
        Definition(
            key="vision_done_body",
            page=EMAIL,
            name="Vision done: body",
            kind=TEXT,
            lines=7,
            default=(
                "Hello {name},\n"
                "\n"
                "Enriched with vision: {count} in {where}, ready for summaries "
                "and chat, at {time}.\n"
                "\n"
                "{failed}\n"
                "\n"
                "Open them: {link}\n"
            ),
            needs_mail=True,
            what_it_does=(
                "Sent when videos have been enriched with vision: to the user "
                "whose batch they came in, or to the user who asked for vision "
                "now. {count} is how many videos, {where} where they are, and "
                "{failed} a line about any that could not be enriched, or "
                "nothing."
            ),
        ),
        Definition(
            key="vision_request_subject",
            page=EMAIL,
            name="Vision requested: subject",
            kind=TEXT,
            lines=1,
            default="Gideon Transcribe: {who} asks for vision now on {what}",
            needs_mail=True,
            what_it_does=(
                "Placeholders: {name}, {who}, {what}, {about}, {link}. {why} is "
                "best left to the body."
            ),
        ),
        Definition(
            key="vision_request_body",
            page=EMAIL,
            name="Vision requested: body",
            kind=TEXT,
            lines=8,
            default=(
                "Hello {name},\n"
                "\n"
                "{who} asks for vision now on {what}, {about} of engine time "
                "by day.\n"
                "\n"
                "{why}\n"
                "\n"
                "Allow or decline it in the Panel: {link}\n"
            ),
            needs_mail=True,
            what_it_does=(
                "Sent to every Admin with an email address when a user asks for "
                "vision now rather than tonight; with no such Admin, to the "
                "Operator address. {who} is the user asking, {what} the case or "
                "video, {about} how long the work is expected to take, and "
                "{why} the line they wrote, or nothing. {link} is the Vision "
                "settings page, where it is allowed or declined."
            ),
        ),
        Definition(
            key="vision_allowed_subject",
            page=EMAIL,
            name="Vision allowed: subject",
            kind=TEXT,
            lines=1,
            default="Gideon Transcribe: vision is running now on {what}",
            needs_mail=True,
            what_it_does=("Placeholders: {name}, {what}, {about}, {by}, {link}."),
        ),
        Definition(
            key="vision_allowed_body",
            page=EMAIL,
            name="Vision allowed: body",
            kind=TEXT,
            lines=7,
            default=(
                "Hello {name},\n"
                "\n"
                "{by} allowed your request: vision is running now on {what}, "
                "{about}. You get another message when it is done.\n"
                "\n"
                "Open it: {link}\n"
            ),
            needs_mail=True,
            what_it_does=(
                "Sent to the user who asked, when an Admin allows their "
                "request. {by} is the Admin; {what} and {about} are as in the "
                "request. No message is sent when a request is declined; the "
                "case page says so."
            ),
        ),
        Definition(
            key="logo_on_exports",
            page=APPEARANCE,
            name="Logo on Word exports",
            kind=TOGGLE,
            default=False,
            what_it_does=(
                "Puts the office's logo, uploaded on this page, at the head of "
                "the cover of every Word export: Transcripts, Summaries, Chats "
                "and Case Chats."
            ),
            when_changed=("Nothing already exported changes."),
        ),
        Definition(
            key="speaker_roles",
            page=CASES,
            name="Speaker roles",
            kind=TEXT,
            default="Defendant\nWitness\nVictim\nOfficer\nAttorney\nInterpreter\nInterviewer\nCaller",
            lines=8,
            needs="folder_management",
            what_it_does=(
                "The Roles a Person in a case can be given, one per line. "
                "Suggest names offers roles from this list when nobody is "
                "named."
            ),
            when_changed=(
                "A Role removed from the list stays on the People that hold it."
            ),
        ),
        # Limits ---------------------------------------------------------------
        Definition(
            key="largest_file_gb",
            page=LIMITS,
            name="Largest file",
            kind=NUMBER,
            default=10,
            least=1,
            most=100,
            unit="GB",
            what_it_does=(
                "The biggest file a user can upload. A six-hour body-worn "
                "camera export is about 13 GB, so raise this if your office "
                "gets those."
            ),
        ),
        Definition(
            key="longest_recording_minutes",
            page=LIMITS,
            name="Longest Recording",
            kind=NUMBER,
            default=6 * 60,
            least=60,
            most=8 * 60,
            unit="minutes",
            what_it_does=(
                "The longest Recording the app takes, by playing time; a "
                "longer one is refused after it uploads. Eight hours is the "
                "most the transcription service takes."
            ),
        ),
        Definition(
            key="longest_clip_minutes",
            page=LIMITS,
            name="Longest Clip",
            kind=NUMBER,
            default=30,
            least=1,
            most=8 * 60,
            unit="minutes",
            what_it_does=(
                "The longest Clip a user can save. At 30, a 45-minute stretch "
                "has to be saved as two Clips."
            ),
        ),
        Definition(
            key="case_chat_hours",
            page=LIMITS,
            name="Case chat: whole case read up to",
            kind=NUMBER,
            default=120,
            least=6,
            most=600,
            unit="hours",
            what_it_does=(
                "Up to this many hours of talk in a case, a Case Chat question "
                "reads every Transcript in full. In a bigger case it reads each "
                "recording's Summary first, then in full only the recordings "
                "those point to, so a bigger case needs Summaries."
            ),
        ),
        Definition(
            key="case_chat_picks_most",
            page=LIMITS,
            name="Case chat: recordings read in full in a bigger case",
            kind=NUMBER,
            default=30,
            least=5,
            most=60,
            what_it_does=(
                "In a bigger case, the most recordings one question reads in "
                "full. What is left out is not read for that question, so keep "
                "it generous."
            ),
        ),
        Definition(
            key="case_chat_readings_after",
            page=LIMITS,
            name="Case chat: Readings in a bigger case",
            kind=NUMBER,
            default=1,
            least=1,
            most=4,
            what_it_does=(
                "How much of those recordings one question reads; one Reading "
                "is about six hours of talk. When they do not all fit, the "
                "answer says how many it read."
            ),
        ),
        Definition(
            key="files_per_batch",
            page=LIMITS,
            name="Files per Batch",
            kind=NUMBER,
            default=25,
            least=1,
            most=200,
            unit="files",
            what_it_does=(
                "The most files a user can upload together. Set it to 1 to have "
                "users upload one at a time."
            ),
        ),
        Definition(
            key="default_quota_gb",
            page=LIMITS,
            name="Default Workspace quota per user",
            kind=NUMBER,
            default=50,
            least=1,
            most=5000,
            unit="GB",
            what_it_does=(
                "The space each user's recordings may take; an upload that "
                "would go over it is refused. One user's own figure, on the "
                "Users page, wins. Lowering this removes nothing already "
                "stored."
            ),
        ),
        Definition(
            key="temporary_quota_days",
            page=LIMITS,
            name="Temporary quota length",
            kind=NUMBER,
            default=45,
            least=1,
            most=365,
            unit="days",
            what_it_does=(
                "How many days a temporary raise of one user's space lasts, "
                "unless you type another figure when you raise it. When it ends "
                "nothing of theirs is removed: their space shrinks to what they "
                "have stored, then to the usual quota as they delete or cases "
                "are removed under the Retention policy."
            ),
            when_changed="Raises already made keep their dates.",
        ),
        # A Raise of one's own (v1.291.0; the drawing
        # docs/spec/mockups/phase-2-room-before-upload.html).
        Definition(
            key="own_raise_on",
            page=LIMITS,
            name="Users may raise their own space",
            kind=TOGGLE,
            default=True,
            what_it_does=(
                "When a user's files do not fit in their space, the Upload page "
                "offers them one raise of their own, with a reminder to remove "
                "what they no longer need. Offered only while the server has "
                "room to spare, and not again until they are back under their "
                "usual quota. Off, only an Admin raises a space."
            ),
        ),
        Definition(
            key="own_raise_gb",
            page=LIMITS,
            name="Space after a user's own raise",
            kind=NUMBER,
            default=100,
            least=1,
            most=5000,
            unit="GB",
            needs="own_raise_on",
            what_it_does=(
                "The space a user has while their own raise runs. A user whose "
                "usual quota is already this much is not offered one."
            ),
        ),
        Definition(
            key="own_raise_days",
            page=LIMITS,
            name="Length of a user's own raise",
            kind=NUMBER,
            default=30,
            least=1,
            most=365,
            unit="days",
            needs="own_raise_on",
            what_it_does=(
                "How many days a user's own raise lasts. It ends as any raise "
                "does: nothing of theirs is removed, and nothing new uploads "
                "until they are back under their usual quota."
            ),
            when_changed="Raises already made keep their dates.",
        ),
        Definition(
            key="minimum_free_disk_gb",
            page=LIMITS,
            name="Minimum free disk space",
            kind=NUMBER,
            default=200,
            least=10,
            most=10000,
            unit="GB",
            what_it_does=(
                "With less free disk space than this, every upload is refused. "
                "Nothing already stored is removed to make room. The Status "
                "page warns in amber under twice this figure, in red under it."
            ),
        ),
        # Transcription defaults -----------------------------------------------
        # Recogniser (key recogniser, v1.160.0, ADR 0025) and Diarizer (key
        # diarizer, v1.80.0) were retired in v1.270.0 (ADR 0032): an upload
        # is always written by Qwen3-ASR and its voices told apart by
        # Nemotron, and the page says so in a box that is not a setting. A
        # stored row for either old key is left alone and never read.
        # Diarization ticked by default, "Translate to English" ticked by
        # default and Preprocessing profile left the page in v1.315.0 the
        # same way: nothing had ever read them (the Upload page's two ticks
        # start unticked and every recording is given the Standard clean-up),
        # and their stored rows are left alone.
        Definition(
            key="translate_mixed",
            page=TRANSCRIPTION,
            group="What can be changed: uploads and recordings made in the app",
            name="Translate mixed-language Recordings to English automatically",
            kind=TOGGLE,
            default=True,
            what_it_does=(
                "A Recording with more than one language spoken is put into "
                "English without anyone ticking Translate to English. For an "
                "upload the AI assistant writes the English line by line, and "
                "the words as spoken are kept. A recording made in the app is "
                "translated whole by Whisper, and the words as spoken are not "
                "kept."
            ),
            when_changed=(
                "Off: an upload stays in the languages spoken, and a recording "
                "made in the app is transcribed in its main language alone, "
                "with a warning."
            ),
        ),
        Definition(
            key="office_vocabulary",
            page=TRANSCRIPTION,
            group="What can be changed: uploads and recordings made in the app",
            name="Office Vocabulary",
            kind=TEXT,
            default="",
            lines=8,
            content=True,
            what_it_does=(
                "Names and terms your office's recordings often hold (staff, "
                "places, agencies), one per line, so they are more likely to be "
                "spelt right. They are added to every recording without the "
                "user doing anything. Keep the list short: when it and the "
                "user's own Vocabulary together run too long, the office's list "
                "gives way first."
            ),
            when_changed=(
                "The audit log records only that the list changed, not its words."
            ),
        ),
        # Recogniser for uploads (Phase 1 chapter 7, "Cohere Transcribe
        # writes uploads", ADR 0035, v1.320.0): which model writes an upload,
        # there while both are installed. A new key: the old one,
        # `recogniser`, may still hold "whisper" in an office's database and
        # stays unread. The words are the drawing's
        # (phase-1-cohere-as-the-writer.html).
        Definition(
            key="upload_recogniser",
            page=TRANSCRIPTION,
            group="What can be changed: uploads only",
            name="Recogniser for uploads",
            kind=CHOICE,
            default=COHERE_TRANSCRIBE_NAME,
            choices=(COHERE_TRANSCRIBE_NAME, QWEN3_ASR_NAME),
            what_it_does=(
                "The model that writes the words of an uploaded recording. "
                "Cohere Transcribe is the one to use. Qwen3-ASR is the model "
                "this app used before; choose it to go back if something is "
                "wrong. Whichever is chosen, Qwen3-ASR writes an upload sent "
                'with Translate to English and "Not sure". Recordings made in '
                "the app are not affected: Whisper writes those."
            ),
            when_changed=(
                "Applies to recordings transcribed from now on. A recording "
                "already transcribed keeps its transcript; Process again uses "
                "the model chosen here."
            ),
        ),
        # Second reading (Phase 1 chapter 7, v1.303.0): off as shipped, and
        # the words under it are the maintainer's own yes of 2026-12-18.
        Definition(
            key="second_reading",
            page=TRANSCRIPTION,
            group="What can be changed: uploads only",
            name="Second reading",
            kind=TOGGLE,
            default=False,
            what_it_does=(
                "When an upload has a stretch with plenty of sound but few "
                "words, the app reads that stretch again in shorter cuts. The "
                "new words are kept only where a second model, Whisper, hears "
                "at least half of them too, and the transcript shows the Audio "
                "not clear banner. This adds a few seconds to most uploads and "
                "several minutes to a recording of many hours. It applies to "
                "the uploads Qwen3-ASR writes."
            ),
            when_changed=(
                "Applies to recordings transcribed from now on. A recording "
                "already transcribed gains its recovered places on Process "
                "again."
            ),
        ),
        Definition(
            key="model",
            page=TRANSCRIPTION,
            group="What can be changed: recordings made in the app only",
            name="Whisper model for live recordings",
            kind=CHOICE,
            default="large-v3-turbo",
            choices=("large-v3-turbo", "large-v3"),
            what_it_does=(
                "A recording made in the app is written by Whisper while it is "
                "still being recorded. large-v3-turbo is faster and uses less "
                "of the graphics card; large-v3 is slower and a little more "
                "careful. Uploads are not affected."
            ),
            when_changed=(
                "The next recording made in the app waits once, under a minute, "
                "while the model is swapped."
            ),
            # Nothing asks Whisper for words while Live recording is off
            # (ADR 0032): greyed then, and the value is kept.
            needs="live_recording",
        ),
        # AI assistant ---------------------------------------------------------
        Definition(
            key="assistant_available",
            page=ASSISTANT,
            name="AI assistant",
            kind=TOGGLE,
            default=False,
            what_it_does=(
                "The master switch. Everything the AI assistant does needs it: "
                "Summary, Chat, the case chat, speaker suggestions and the "
                "Speaker check, vision, translation to English from the words "
                "as spoken, Compare with the report, and its part in incidents. "
                "It ships Off; turn it on once Test connection, on the Status "
                "page, shows the engine answering."
            ),
            when_changed=(
                "Off hides all of these everywhere. Summaries and chats already "
                "written are hidden, not deleted."
            ),
        ),
        Definition(
            key="chat_available",
            page=ASSISTANT,
            name="Chat",
            kind=TOGGLE,
            default=True,
            what_it_does=(
                "Users can ask questions of one transcript, and the AI "
                "assistant answers from that transcript alone."
            ),
            when_changed=(
                "Off hides Chat on every recording's page, and Compare with the "
                "report with it; chats already written are hidden, not deleted. "
                "The case chat and the incident chat have their own switches."
            ),
        ),
        Definition(
            key="chat_starters",
            page=TEMPLATES,
            name="Chat starter questions",
            kind=TEXT,
            default="",
            lines=5,
            what_it_does="Offered when a Chat on a recording's page is empty.",
        ),
        Definition(
            key="case_chat_starters",
            page=TEMPLATES,
            name="Case chat starter questions",
            kind=TEXT,
            default="",
            lines=5,
            what_it_does="Offered when a case chat is empty.",
        ),
        Definition(
            key="incident_chat_starters",
            page=TEMPLATES,
            name="Incident chat starter questions",
            kind=TEXT,
            default=(
                "What happened, in order?\n"
                "Where do the cameras disagree with the report?"
            ),
            lines=5,
            what_it_does=(
                "Offered when an incident chat is empty. It ships with these two."
            ),
        ),
        Definition(
            key="chat_across_cases",
            page=ASSISTANT,
            name="Chat across cases",
            kind=TOGGLE,
            default=True,
            needs="assistant_available",
            what_it_does=(
                "The case chat: a Chat tab on every case page that answers from "
                "every transcript in the case. It needs the AI assistant "
                "switch, and does not need the Chat switch above."
            ),
            when_changed=(
                "Off hides the Chat tab on every case page and keeps the chats."
            ),
        ),
        Definition(
            key="summary_available",
            page=ASSISTANT,
            name="Summary",
            kind=TOGGLE,
            default=True,
            what_it_does=(
                "Users can have the AI assistant write a Summary of one "
                "transcript. The summary or memo of a recording made in the app "
                "needs this switch too, and so does Summaries tonight."
            ),
            when_changed=(
                "Off hides Summary; summaries already written are hidden, not deleted."
            ),
        ),
        Definition(
            key="summaries_tonight_tick_default",
            page=ASSISTANT,
            name="Summaries tonight starts ticked",
            kind=TOGGLE,
            default=False,
            needs="summary_available",
            what_it_does=(
                'Whether the tick "Write each recording\'s summary tonight" '
                "starts ticked when a user uploads into a case. Ticked, the "
                "summaries are written overnight, between Overnight from and "
                "Overnight until on the Vision page."
            ),
            when_changed=("Off: the tick starts empty, and a user can still tick it."),
        ),
        Definition(
            key="suggestions_available",
            page=ASSISTANT,
            name="Speaker suggestions",
            kind=TOGGLE,
            # Off until an office has seen it do well on its own recordings: a
            # small engine does this badly (docs/research/speaker-suggestions.md).
            default=False,
            what_it_does=(
                "Suggest names: the AI assistant proposes who each unnamed "
                "speaker is, from what is said, with the line that shows why. "
                "Nothing changes until a user accepts a name. It ships Off: try "
                "it on your own recordings and judge before leaving it on."
            ),
            when_changed=("Off hides Suggest names."),
        ),
        Definition(
            key="assistant_thinks",
            page=ASSISTANT,
            name="Let the model think before answering",
            kind=TOGGLE,
            default=False,
            what_it_does=(
                "The model reasons before it writes each answer: slower, "
                "sometimes better. On doubles the AI assistant's time limits "
                "(at the defaults Chat 4 minutes, Summary 10, speaker "
                "suggestions 6; not Vision's) and adds the Thinking allowance "
                "to every answer cap."
            ),
        ),
        # The budgets ----------------------------------------------------------
        #
        # The AI assistant chapter's starting values, held in code until v1.37.0
        # and settings since, at the maintainer's decision: an office tunes them
        # to its engine and puts them back with Reset to default. The defaults
        # are the code values (core/assistant.py, core/prompts.py,
        # core/case_chat.py keep the same figures as their own constants, and a
        # test holds the pairs together).
        Definition(
            key="chat_answer_tokens",
            page=ASSISTANT,
            name="Chat answer cap",
            kind=NUMBER,
            default=1500,
            least=200,
            most=16000,
            unit="tokens",
            what_it_does=(
                "The most a Chat answer may run to: 1,500 tokens is about a "
                "thousand words. An answer that hits the cap is shown as it is, "
                'with "The answer was cut short."'
            ),
        ),
        Definition(
            key="summary_short_tokens",
            page=ASSISTANT,
            name="Summary answer cap, Short",
            kind=NUMBER,
            default=800,
            least=100,
            most=16000,
            unit="tokens",
            what_it_does=(
                "The most one call of a Short Summary may run to. A Summary cut "
                "at the cap goes on from where it stopped, three calls at most."
            ),
        ),
        Definition(
            key="summary_standard_tokens",
            page=ASSISTANT,
            name="Summary answer cap, Standard",
            kind=NUMBER,
            default=1600,
            least=100,
            most=16000,
            unit="tokens",
            what_it_does=(
                "The most one call of a Standard Summary may run to, for a "
                "recording of up to about half an hour of talk. A longer "
                "recording's Summary is asked for more words and given more "
                "room in proportion, up to four times. A Summary cut at the cap "
                "goes on from where it stopped, three calls at most."
            ),
        ),
        Definition(
            key="summary_detailed_tokens",
            page=ASSISTANT,
            name="Summary answer cap, Detailed",
            kind=NUMBER,
            default=3500,
            least=100,
            most=16000,
            unit="tokens",
            what_it_does=(
                "The most one call of a Detailed Summary may run to, for a "
                "recording of up to about half an hour of talk. A longer "
                "recording's Summary is asked for more words and given more "
                "room in proportion, up to four times. A Summary cut at the cap "
                "goes on from where it stopped, three calls at most."
            ),
        ),
        Definition(
            key="suggestions_answer_tokens",
            page=ASSISTANT,
            name="Speaker suggestions answer cap",
            kind=NUMBER,
            default=1500,
            least=200,
            most=16000,
            unit="tokens",
            what_it_does=(
                "The most the Suggest names answer, a short list of names, may run to."
            ),
        ),
        Definition(
            key="thinking_allowance_tokens",
            page=ASSISTANT,
            name="Thinking allowance",
            kind=NUMBER,
            default=8000,
            least=500,
            most=64000,
            unit="tokens",
            needs="assistant_thinks",
            what_it_does=(
                "Added to every answer cap while the model may think, because "
                "its thinking is counted against the same cap. A model that "
                "spends the whole allowance thinking never begins its answer, "
                "and the page says so; raise this, or turn thinking off."
            ),
        ),
        Definition(
            key="chat_time_seconds",
            page=ASSISTANT,
            name="Chat time limit",
            kind=NUMBER,
            default=120,
            least=30,
            most=3600,
            unit="seconds",
            what_it_does=(
                "How long the AI assistant may take over one Chat answer, and "
                "over each Reading of a case chat question. Past it the user "
                'sees "The assistant took too long. Try again." Doubled while '
                "the model may think."
            ),
        ),
        Definition(
            key="summary_time_seconds",
            page=ASSISTANT,
            name="Summary time limit",
            kind=NUMBER,
            default=300,
            least=30,
            most=3600,
            unit="seconds",
            what_it_does=(
                "How long one call of a Summary may take, longer in proportion "
                "for a long recording's larger Summary. Doubled while the model "
                "may think."
            ),
        ),
        Definition(
            key="translation_time_seconds",
            page=ASSISTANT,
            name="Translation time limit",
            kind=NUMBER,
            default=300,
            least=30,
            most=3600,
            unit="seconds",
            what_it_does=(
                "How long the AI assistant may take over one stretch of a "
                "translation to English written from the words as spoken. "
                "Doubled while the model may think."
            ),
        ),
        Definition(
            key="suggestions_time_seconds",
            page=ASSISTANT,
            name="Speaker suggestions time limit",
            kind=NUMBER,
            default=180,
            least=30,
            most=3600,
            unit="seconds",
            what_it_does=(
                "How long one Suggest names call may take. Doubled while the "
                "model may think."
            ),
        ),
        Definition(
            key="chat_history_tokens",
            page=ASSISTANT,
            name="Chat history",
            kind=NUMBER,
            default=16000,
            least=0,
            most=200000,
            unit="tokens",
            what_it_does=(
                "How much of a Chat's earlier questions and answers goes back "
                "to the AI assistant with each new question, the oldest dropped "
                "first. The transcript itself is never dropped. 0 sends none."
            ),
        ),
        Definition(
            key="engine_window_tokens",
            page=ASSISTANT,
            name="Engine window",
            kind=NUMBER,
            default=131072,
            least=4096,
            most=4000000,
            unit="tokens",
            what_it_does=(
                "The most the engine can read at once. The app asks the engine "
                "for this figure and uses the engine's own when it gives one; "
                "this setting is used only while the engine does not say. The "
                "app estimates each request and refuses one that would not fit, "
                'with "This transcript is too long for the AI assistant." The '
                "default is the Local engine's; for a shared engine enter no "
                "more than it truly offers."
            ),
        ),
        Definition(
            key="reading_tokens",
            page=ASSISTANT,
            name="Reading size",
            kind=NUMBER,
            default=100000,
            least=2000,
            most=2000000,
            unit="tokens",
            what_it_does=(
                "How much transcript one Reading of a case chat holds, whole "
                "transcripts packed together up to this much: 100,000 is about "
                "six hours of talk. A case over one Reading is read in parts "
                "and the answers combined. Kept well under the Engine window on "
                "purpose: a model uses the middle of a very long text badly."
            ),
        ),
        Definition(
            key="readings_at_once",
            page=ASSISTANT,
            name="Readings at once",
            kind=NUMBER,
            default=2,
            least=1,
            most=4,
            unit="",
            what_it_does=(
                "How many Readings of one case chat question run at the same "
                "time. The AI assistant does four things at once at most, so a "
                "number below four leaves room for other users while a large "
                "case is read."
            ),
        ),
        Definition(
            key="background_at_once",
            page=ASSISTANT,
            name="Background work at once",
            kind=NUMBER,
            default=background_at_once_default(),
            least=1,
            most=4,
            unit="",
            what_it_does=(
                "How many pieces of background work the AI assistant sends its "
                "engine at the same time: the night's summaries, translation to "
                "English, comparisons, vision. A user waiting for an answer "
                "always goes ahead of these, and on the office's own engine a "
                "piece is held back while the engine's working room is nearly "
                "full. At 4, background work can take everything the assistant "
                "does at once; fewer leaves more room for users. An office that "
                "runs its own model starts at the number the install worked out "
                "from its card."
            ),
        ),
        Definition(
            key="case_chat_part_tokens",
            page=ASSISTANT,
            name="Case chat answer cap, each part",
            kind=NUMBER,
            default=1500,
            least=200,
            most=16000,
            unit="tokens",
            what_it_does=(
                "The most each Reading's answer may run to, when a case is too "
                "large for one Reading and is read in parts."
            ),
        ),
        Definition(
            key="case_chat_combined_tokens",
            page=ASSISTANT,
            name="Case chat answer cap, combined",
            kind=NUMBER,
            default=2000,
            least=200,
            most=16000,
            unit="tokens",
            what_it_does=(
                "The most the combined answer to a question read in parts may run to."
            ),
        ),
        Definition(
            key="case_chat_question_minutes",
            page=ASSISTANT,
            name="Case chat question time limit",
            kind=NUMBER,
            default=15,
            least=2,
            most=120,
            unit="minutes",
            what_it_does=(
                "How long a whole case chat question may take across all its "
                "Readings, on top of the Chat time limit each Reading has. "
                "Doubled while the model may think."
            ),
        ),
        # Moments (Phase 4) ----------------------------------------------------
        Definition(
            key="moments_available",
            page=VISION,
            group="Vision",
            name="Vision",
            kind=TOGGLE,
            default=False,
            what_it_does=(
                "The picture step of a video. The app finds where the picture "
                "and the sound change, reads the camera's clock, describes each "
                "stretch, and writes the digest that summaries and chats are "
                "written from, so a Summary can say what was seen as well as "
                "what was said. It needs the AI assistant switch and an engine "
                "that takes video. It ships Off: try it on your own videos and "
                "judge before leaving it on."
            ),
            when_changed=(
                "Off offers no Enrich with vision tick and enriches nothing. "
                "Descriptions already made are hidden, not deleted."
            ),
        ),
        # Incidents (Phase 6 chapter 1) -------------------------------------
        Definition(
            key="incidents",
            page=INCIDENTS,
            group="Incidents",
            name="Incidents",
            kind=TOGGLE,
            default=True,
            needs="folder_management",
            what_it_does=(
                "A case's videos that ran at the same time become an incident "
                "and play in step on a page of their own, each camera placed on "
                "the clock its picture carries."
            ),
            when_changed=(
                "Off hides the Incidents tab on every case page, the Incident "
                "column, every incident page and every All cameras button. "
                "Every incident, and every camera's place in it, is kept."
            ),
        ),
        Definition(
            key="incidents_proposed",
            page=INCIDENTS,
            group="Incidents",
            name="Incidents proposed",
            kind=TOGGLE,
            default=True,
            needs="incidents",
            what_it_does=(
                "The app offers the videos whose clocks overlap as an incident, "
                "made with one press, and offers a later video to the incident "
                "it ran during."
            ),
            when_changed=("Off makes no offer; New incident stays."),
        ),
        Definition(
            key="incidents_wall",
            page=INCIDENTS,
            group="The wall",
            name="Cameras on the wall",
            kind=NUMBER,
            default=8,
            least=2,
            most=9,
            needs="incidents",
            what_it_does=(
                "How many of an incident's cameras play at once. At eight, the "
                "most an incident holds, every camera plays. Set lower, the "
                "rest of a full incident's cameras wait in the strip to swap "
                "in. A PC plays this many videos at once, so judge it by the "
                "office's own. A multiview holds this many videos too."
            ),
        ),
        Definition(
            key="incidents_most_cameras",
            page=INCIDENTS,
            group="The wall",
            name="Most cameras in an incident",
            kind=NUMBER,
            default=8,
            least=2,
            most=8,
            needs="incidents",
            what_it_does=(
                "The most cameras one incident can hold. New incident and the "
                "app's offer refuse more."
            ),
            when_changed=("An incident already over the new number keeps its cameras."),
        ),
        Definition(
            key="incidents_layout",
            page=INCIDENTS,
            group="The wall",
            name="Incident layout",
            kind=CHOICE,
            default="focus",
            choices=("focus", "side", "grid2", "grid3", "grid4"),
            needs="incidents",
            what_it_does=(
                "The layout a user starts with on an incident page; after that "
                "the browser remembers each user's own choice from the Layout "
                'menu. "focus": one camera large with the others in a filmstrip '
                'under it. "side": the cameras in a grid beside the panel, the '
                'strip at the bottom. "grid2", "grid3", "grid4": the cameras '
                "that many across."
            ),
        ),
        Definition(
            key="incidents_stamp_early",
            page=INCIDENTS,
            group="Placing",
            name="Stamp reads early",
            kind=TOGGLE,
            default=True,
            needs="incidents",
            what_it_does=(
                "The camera's stamp, the clock in its picture, is read as soon "
                "as a video is ready to play, for every video in a case, so its "
                "cameras can be placed at once. It costs two or three short "
                "readings by the vision model for each video, by day. Needs "
                "Read the camera's stamp on the Vision page."
            ),
            when_changed=("Off leaves the stamp to the vision work."),
        ),
        Definition(
            key="incidents_sound_match",
            page=INCIDENTS,
            group="Placing",
            name="Match by sound",
            kind=TOGGLE,
            default=True,
            needs="incidents",
            what_it_does=(
                "For a camera with no clock, the app offers a place found by "
                "comparing its sound with a placed camera's, and says how sure "
                "the match is: on an incident's Cameras tab, and on the "
                "Incidents tab's panel for what is not on the clock. The AI "
                "assistant is not used."
            ),
        ),
        # The assistant on the Incident (Phase 6 chapter 3) --------------
        Definition(
            key="incidents_case_chat",
            page=INCIDENTS,
            group="The assistant",
            name="Case chat knows the incidents",
            kind=TOGGLE,
            default=True,
            needs="incidents",
            what_it_does=(
                "The case chat is told where each synced camera sits on its "
                "incident's clock, so it answers with the time of day and reads "
                "every camera at the same moment."
            ),
            when_changed=(
                "Off: the case chat reads the transcripts as before, without "
                "the incidents."
            ),
        ),
        Definition(
            key="incidents_propose",
            page=INCIDENTS,
            group="The assistant",
            name="Assistant proposes events",
            kind=TOGGLE,
            default=True,
            needs="incidents",
            what_it_does=(
                "Propose events, on an incident's Chronology tab and on a "
                "case's Proposed events tab: the AI assistant reads each "
                "recording and proposes events, each with why it matters. "
                "Nothing joins a chronology until a user accepts it."
            ),
            when_changed=(
                "Off hides Propose events and keeps the proposals that wait. "
                "While Watch phrases are listed, the button stays and finds "
                "those alone."
            ),
        ),
        Definition(
            key="incidents_events_answer_tokens",
            page=INCIDENTS,
            group="The assistant",
            name="Proposed events answer cap",
            kind=NUMBER,
            default=2000,
            least=500,
            most=16000,
            unit="tokens",
            needs="incidents_propose",
            what_it_does=(
                "The longest answer the AI assistant may give for one stretch "
                "of a recording. An answer cut off at the cap keeps the "
                "proposals it had finished."
            ),
        ),
        Definition(
            key="incidents_events_time_seconds",
            page=INCIDENTS,
            group="The assistant",
            name="Proposed events time limit",
            kind=NUMBER,
            default=180,
            least=30,
            most=3600,
            unit="seconds",
            needs="incidents_propose",
            what_it_does=(
                "How long the AI assistant may take over one stretch. Doubled "
                "while Let the model think before answering is on."
            ),
        ),
        # Phase 7 chapter 2 (v1.64.0): the judgement sharpened, the room to
        # think, and the watch phrases under it.
        Definition(
            key="incidents_events_context",
            page=INCIDENTS,
            group="The assistant",
            name="About this office and case",
            kind=TEXT,
            default="",
            lines=5,
            needs="incidents_propose",
            what_it_does=(
                "What the office tells the AI assistant about itself and its "
                "cases, given with every Propose events run so its judgement "
                "fits the office: whom the office defends, what tends to "
                "matter. Background, not rules."
            ),
        ),
        Definition(
            key="incidents_events_window",
            page=INCIDENTS,
            group="The assistant",
            name="Proposed events window",
            kind=NUMBER,
            default=600,
            least=120,
            most=1800,
            unit="seconds",
            needs="incidents_propose",
            what_it_does=(
                "A recording is read a stretch at a time, one call each, so "
                "every answer has room to finish. This is how long a stretch "
                "is; up to twelve proposals are kept from each."
            ),
        ),
        Definition(
            key="incidents_second_look",
            page=INCIDENTS,
            group="The assistant",
            name="Second look",
            kind=TOGGLE,
            default=True,
            needs="incidents_propose",
            what_it_does=(
                "After each stretch's answer, the AI assistant reads the "
                "stretch once more against what it proposed and adds what it "
                "left out. A run then takes twice the calls."
            ),
        ),
        Definition(
            key="incidents_watch_phrases",
            page=INCIDENTS,
            group="The assistant",
            name="Watch phrases",
            kind=TEXT,
            default=SHIPPED_WATCH_PHRASES,
            lines=10,
            needs="incidents",
            what_it_does=(
                "Words and phrases the office always wants an event for, one "
                "per line. On every Propose events run the app itself looks for "
                "each one, whether or not the AI assistant is asked, in two "
                "places: the words spoken (the transcript) and what the camera "
                "showed (the lines the vision model wrote from the picture). "
                "Whole words, any case. Every line that carries one becomes a "
                'proposal marked Watch phrase, so "gun" catches both "I got '
                'gun" and a handgun seen on the ground. An empty list takes '
                "nothing from the assistant's own proposals."
            ),
        ),
        # Phase 7 chapter 5 (v1.67.0): Gideon on the incident page.
        Definition(
            key="incidents_chat",
            page=INCIDENTS,
            group="The assistant",
            name="Incident chat",
            kind=TOGGLE,
            default=True,
            needs="incidents",
            what_it_does=(
                "The Ask button on the incident page: a chat that answers from "
                "the incident's record and its chronology. Every time it gives "
                "is a citation that plays every camera, and a cited line is one "
                "press from becoming an event."
            ),
            when_changed=("Off hides the button and keeps every conversation."),
        ),
        Definition(
            key="incidents_chat_answer_tokens",
            page=INCIDENTS,
            group="The assistant",
            name="Incident chat answer cap",
            kind=NUMBER,
            default=2000,
            least=500,
            most=16000,
            unit="tokens",
            needs="incidents_chat",
            what_it_does=("The most one answer may run to."),
        ),
        Definition(
            key="incidents_chat_time_seconds",
            page=INCIDENTS,
            group="The assistant",
            name="Incident chat time limit",
            kind=NUMBER,
            default=300,
            least=30,
            most=3600,
            unit="seconds",
            needs="incidents_chat",
            what_it_does=(
                "How long the AI assistant may take over one answer. Doubled "
                "while Let the model think before answering is on."
            ),
        ),
        Definition(
            key="incidents_memo",
            page=INCIDENTS,
            group="The assistant",
            name="Incident memo",
            kind=TOGGLE,
            default=True,
            needs="incidents",
            what_it_does=(
                "The Memo tab on the incident page: a memo the AI assistant "
                "writes across every synced camera from the chronology's "
                "events, exported to Word with the chronology."
            ),
            when_changed=("Off hides the tab and keeps every memo."),
        ),
        Definition(
            key="incidents_memo_answer_tokens",
            page=INCIDENTS,
            group="The assistant",
            name="Incident memo answer cap",
            kind=NUMBER,
            default=4000,
            least=500,
            most=16000,
            unit="tokens",
            needs="incidents_memo",
            what_it_does=(
                "The most one call of the memo may run to. A memo cut at the "
                "cap goes on from where it stopped, three calls at most; one "
                'still cut after that shows "The memo was cut short."'
            ),
        ),
        Definition(
            key="incidents_memo_sheet_answer_tokens",
            page=INCIDENTS,
            group="The assistant",
            name="Facts sheet answer cap",
            kind=NUMBER,
            default=12000,
            least=1000,
            most=16000,
            unit="tokens",
            needs="incidents_memo",
            what_it_does=(
                "The most the memo's facts sheet may run to: the facts the AI "
                "assistant draws from the record before it writes the memo from "
                "them. A sheet cut at the cap says so on the Memo tab."
            ),
        ),
        Definition(
            key="incidents_memo_time_seconds",
            page=INCIDENTS,
            group="The assistant",
            name="Incident memo time limit",
            kind=NUMBER,
            default=600,
            least=30,
            most=3600,
            unit="seconds",
            needs="incidents_memo",
            what_it_does=(
                "How long each of the memo's calls may take: the facts sheet, "
                "the memo, and each continuation. Doubled while Let the model "
                "think before answering is on."
            ),
        ),
        # Phase 8 chapter 14: the Timeline report.
        Definition(
            key="incidents_report",
            page=INCIDENTS,
            group="Timeline report",
            name="Timeline report",
            kind=TOGGLE,
            default=True,
            needs="incidents",
            what_it_does=(
                "Timeline report (Word), on the incident page's Export menu: "
                "the chronology as a document to hand over, the events down the "
                "pages in spells, each with a still from its camera at its "
                "moment, the words heard on that camera around it, and what the "
                "camera showed."
            ),
            when_changed=("Off takes it off the Export menu."),
        ),
        Definition(
            key="incidents_report_stills",
            page=INCIDENTS,
            group="Timeline report",
            name="Stills in the report",
            kind=TOGGLE,
            default=True,
            needs="incidents_report",
            what_it_does=(
                "A still from the event's camera at its moment beside each "
                "entry. Off prints the words alone. Chronology to Word, for a "
                "case's own chronology, follows this and the three settings "
                "below."
            ),
        ),
        Definition(
            key="incidents_report_still_height",
            page=INCIDENTS,
            group="Timeline report",
            name="Still height",
            kind=NUMBER,
            default=360,
            least=120,
            most=1080,
            unit="pixels",
            needs="incidents_report_stills",
            what_it_does=(
                "The height each still is cut at, never above the camera's own; "
                "on the page every still prints at one width. Larger is sharper "
                "and makes a bigger file."
            ),
        ),
        Definition(
            key="incidents_report_stills_most",
            page=INCIDENTS,
            group="Timeline report",
            name="Most stills in a report",
            kind=NUMBER,
            default=80,
            least=0,
            most=500,
            unit="stills",
            needs="incidents_report_stills",
            what_it_does=(
                "The report is made while the user waits, and each still is cut "
                "from its video. Past this many events the rest print without a "
                "still, and the report says how many."
            ),
        ),
        Definition(
            key="incidents_report_words_seconds",
            page=INCIDENTS,
            group="Timeline report",
            name="Words around an event",
            kind=NUMBER,
            default=20,
            least=0,
            most=120,
            unit="seconds",
            needs="incidents_report",
            what_it_does=(
                "How far either side of an event's moment the report quotes the "
                "words heard on its camera, eight lines at most, and what the "
                "camera showed. 0 quotes none."
            ),
        ),
        # Phase 7 chapter 1: the clip across cameras.
        Definition(
            key="incidents_clips",
            page=INCIDENTS,
            group="Clips",
            name="Incident clips",
            kind=TOGGLE,
            default=True,
            needs="incidents",
            needs_value=("clips_available", True),
            what_it_does=(
                "Clip this event, on the Chronology tab: one file cut from an "
                "event's cameras over its span, with the focus camera large or "
                "the cameras in a grid, the incident clock and the camera ids "
                "burned in, and the sound from one camera. It is listed with "
                "the case's other clips, and the clip limits on the Limits page "
                "apply."
            ),
            when_changed=("Off hides Clip this event and keeps every clip made."),
        ),
        Definition(
            key="speaker_check_available",
            page=SPEAKERS,
            group="Speaker check",
            name="Speaker check",
            kind=TOGGLE,
            default=False,
            needs="assistant_available",
            what_it_does=(
                "After a Transcript's speakers are told apart, the AI assistant "
                "reads it and proposes corrections: lines whose words show they "
                "belong to another speaker. Nothing moves until a user accepts "
                "one on the Speakers page. With Speaker suggestions on, the "
                "same reading suggests the speakers' names. Try it on your own "
                "recordings before leaving it on."
            ),
            when_changed=(
                "Off runs no check and hides the corrections already found; "
                "they are kept, not deleted."
            ),
        ),
        Definition(
            key="speaker_check_runs",
            page=SPEAKERS,
            group="Speaker check",
            name="Speaker check runs",
            kind=CHOICE,
            default="lands",
            choices=("lands", "overnight"),
            needs="speaker_check_available",
            what_it_does=(
                '"lands": the check runs as soon as each Transcript is ready. '
                '"overnight": it waits for the overnight window set on the '
                "Vision page. Check the speakers on the Speakers page runs it "
                "at once either way."
            ),
        ),
        Definition(
            key="speaker_check_window_seconds",
            page=SPEAKERS,
            group="Speaker check",
            name="Speaker check window",
            kind=NUMBER,
            default=600,
            least=120,
            most=1800,
            unit="seconds",
            needs="speaker_check_available",
            what_it_does=(
                "A long recording is read a stretch at a time, and this is the "
                "length of one: 600 seconds is ten minutes. Shorter stretches "
                "mean more readings, each with less talk in view."
            ),
        ),
        Definition(
            key="speaker_check_answer_tokens",
            page=SPEAKERS,
            group="Speaker check",
            name="Speaker check answer cap",
            kind=NUMBER,
            default=3000,
            least=500,
            most=16000,
            unit="tokens",
            needs="speaker_check_available",
            what_it_does=(
                "The longest answer the AI assistant may give for one stretch: "
                "its list of corrections. An answer cut off at the cap keeps "
                "the corrections it had finished."
            ),
        ),
        Definition(
            key="speaker_check_time_seconds",
            page=SPEAKERS,
            group="Speaker check",
            name="Speaker check time limit",
            kind=NUMBER,
            default=180,
            least=30,
            most=3600,
            unit="seconds",
            needs="speaker_check_available",
            what_it_does=(
                "How long the AI assistant may take over one stretch. Doubled "
                "while the model may think."
            ),
        ),
        # The voice step (ADR 0021, the voice plan's second release, v1.139.0).
        Definition(
            key="voices_types",
            page=SPEAKERS,
            group="The voice",
            name="Voices help the check",
            kind=TEXT,
            default="Jail call",
            lines=4,
            needs="speaker_check_available",
            what_it_does=(
                "The Recording types, one per line, on which the check listens "
                "as well as reads. It compares the voices on the recording "
                "itself and says of each proposed correction whether the voice "
                "agrees, is against or cannot tell; it can propose corrections "
                "of its own and find a second person speaking under one label. "
                "A type not listed, or a recording with no type, is checked on "
                "words alone. Shipped with Jail call, the one type it has been "
                "measured on; add a type after judging the results."
            ),
            when_changed=("Nothing already checked changes."),
        ),
        # Voice prints (Phase 5 chapter 2 in force, ADR 0021 decision 6, the
        # voice plan's fourth release, v1.144.0).
        Definition(
            key="remember_voices",
            page=SPEAKERS,
            group="The voice",
            name="Remember voices across a case",
            kind=TOGGLE,
            default=False,
            needs="folder_management",
            what_it_does=(
                "A case keeps a voice print for each person in it, learnt from "
                "every line under a name a user gave or accepted, on every type "
                "of recording. A later recording in the case can then say an "
                'unnamed speaker "sounds like" that person, with the person\'s '
                "voice to play beside it. Nothing is named by the voice alone. "
                "Voice prints are never logged, exported or used in another case."
            ),
            when_changed=(
                "Off deletes every voice print the office holds, at once, and "
                "each case says so; the names stay. On: the app listens to "
                "everyone already named in every case, by itself and behind "
                "its other work, and to every name given from then on."
            ),
        ),
        # The unit's voice book (Phase 5 chapter 2, the drawing
        # phase-5-voice-book.html; the voice plan's V4b, v1.146.0).
        Definition(
            key="unit_voices",
            page=SPEAKERS,
            group="The voice",
            name="Keep voices for the unit",
            kind=TOGGLE,
            default=False,
            needs="remember_voices",
            what_it_does=(
                "A unit can keep a voice book: voices its users choose to keep "
                "from a case, on the case's Speakers tab, whatever the person's "
                "role. An unnamed speaker on any recording in that unit can "
                "then be checked against the book by a press on the speaker's "
                "card. The book names nobody on its own. A unit reads and "
                "writes only its own book; an Admin reads every unit's. Needs "
                "Units, on the Sign-in and directory page."
            ),
            when_changed=(
                "Off deletes every voice book at once; the cases' own voice "
                "prints and names stay, and Voices leaves the menu. On: Voices "
                "appears in the menu for users in a unit."
            ),
        ),
        # Roles kept for the unit (key unit_voice_roles, v1.146.0) was retired
        # in v1.158.0 (ADR 0024): any role may be kept. A stored row for the
        # old key is left alone and never read.
        # The Call system (ADR 0021, the voice plan's first release, v1.138.0).
        Definition(
            key="call_system_available",
            page=SPEAKERS,
            group="Call system",
            name="Call system",
            kind=TOGGLE,
            default=False,
            what_it_does=(
                "On a jail call, the phone system's recorded announcements "
                '("this call is from", "you have one minute remaining") get a '
                "speaker of their own, the Call system, never a person. A line "
                "is the Call system's when it carries one of the phrases below, "
                "or when both sides of a two-channel call heard it. The Speaker "
                "check and the name suggestions leave those lines alone, and a "
                "memo says the call system announced them. A jail call is a "
                "recording of that Recording type, a two-channel call the app "
                "found, or a recording with no type in which three lines carry "
                "the phrases; its type is still for a user to set."
            ),
            when_changed=(
                "Transcripts already made do not change until one is processed "
                "again, is given the type Jail call, or has a Speaker check run "
                "on it."
            ),
        ),
        Definition(
            key="call_system_phrases",
            page=SPEAKERS,
            group="Call system",
            name="Call system phrases",
            kind=TEXT,
            default=SHIPPED_CALL_SYSTEM_PHRASES,
            lines=12,
            needs="call_system_available",
            what_it_does=(
                "One phrase per line, as the phone system says it. A line of a "
                "call that carries one of them is the Call system's. The "
                "shipped list is a prepaid-call system's wording in general "
                "form; change it to match what your jail's phone system says. "
                "Capitals and punctuation do not matter."
            ),
        ),
        Definition(
            key="vision_runs",
            page=VISION,
            group="Vision",
            name="Vision runs",
            kind=CHOICE,
            default="lands",
            choices=("lands", "overnight", "asked"),
            needs="moments_available",
            what_it_does=(
                '"lands": each video is enriched as soon as its transcript is '
                'ready, in a case or not. "overnight": a video in a case waits '
                "for the overnight hours below, oldest first, one at a time; a "
                'user can ask an Admin for it sooner. "asked": nothing is '
                "enriched until an Admin allows it for a case, on the case page "
                "or by allowing a user's request on this page, and the upload "
                "page offers no tick."
            ),
            when_changed=(
                "Videos already waiting for tonight are enriched at once, "
                "oldest first, when this moves to lands, and wait for an Admin "
                "when it moves to asked."
            ),
        ),
        Definition(
            key="vision_window_start",
            page=VISION,
            group="Vision",
            name="Overnight from",
            kind=TEXT,
            lines=1,
            default="20:00",
            what_it_does=(
                "When the night's work may start, as a time on the server's "
                "clock (hh:mm, such as 20:00). Vision goes first, then the "
                "summaries marked for tonight. Speaker checks set to run "
                "overnight start at this time too."
            ),
        ),
        Definition(
            key="vision_window_end",
            page=VISION,
            group="Vision",
            name="Overnight until",
            kind=TEXT,
            lines=1,
            default="06:00",
            what_it_does=(
                "When the night's work stops starting videos and summaries "
                "(hh:mm, such as 06:00). One part-way through finishes. A video "
                "or summary not reached waits for the next night, and its row "
                "says so."
            ),
        ),
        Definition(
            key="vision_tick_default",
            page=VISION,
            group="Vision",
            name="Enrich with vision starts ticked",
            kind=TOGGLE,
            default=True,
            needs="moments_available",
            what_it_does=(
                "Whether the upload page's Enrich with vision tick starts "
                "ticked for a video. An office that mostly wants transcripts "
                "alone turns this Off."
            ),
            when_changed=("Off: the tick starts empty, and a user can still tick it."),
        ),
        Definition(
            key="summaries_at_once_overnight",
            page=VISION,
            group="Vision",
            name="Summaries at once overnight",
            kind=NUMBER,
            default=1,
            least=1,
            most=4,
            needs="summary_available",
            what_it_does=(
                "How many of the night's summaries are written at the same "
                "time, inside the overnight hours above; the next starts the "
                "moment one finishes. Vision goes first, and a summary waits "
                "for its own video's descriptions. The AI assistant does four "
                "things at once at most, and each summary being written is one "
                "of the four. At 1, the summaries of 800 recorded calls take "
                "two or three nights; at 4, about one."
            ),
        ),
        Definition(
            key="moments_in_answers",
            page=VISION,
            group="The descriptions",
            name="Descriptions reach summaries and chat",
            kind=TOGGLE,
            default=True,
            needs="moments_available",
            what_it_does=(
                "Summary and Chat are given a video's descriptions, marked as "
                "what the camera showed, so an answer can say what was seen as "
                "well as what was said."
            ),
            when_changed=(
                "Off: summaries and chats are written from the words alone, and "
                "no digest is made. Descriptions are still made, and still "
                "shown in Details and in the exports."
            ),
        ),
        Definition(
            key="moments_answer_tokens",
            page=VISION,
            group="The descriptions",
            name="Description answer cap",
            kind=NUMBER,
            default=250,
            least=100,
            most=4000,
            unit="tokens",
            needs="moments_available",
            what_it_does=(
                "The most one description may run to. 250 tokens is a few sentences."
            ),
        ),
        Definition(
            key="moments_time_seconds",
            page=VISION,
            group="The descriptions",
            name="Description time limit",
            kind=NUMBER,
            default=120,
            least=30,
            most=3600,
            unit="seconds",
            needs="moments_available",
            what_it_does=(
                "How long the AI assistant may take over one description, "
                "cutting its short clip included. Reading the camera's clock "
                "has the same limit. Not doubled while the model may think: a "
                "description is written without thinking."
            ),
        ),
        Definition(
            key="moment_frames_per_second",
            page=VISION,
            group="The descriptions",
            name="Description frames a second",
            kind=NUMBER,
            default=2,
            least=1,
            most=4,
            unit="a second",
            needs="moments_available",
            what_it_does=(
                "How many frames of each second the AI assistant is shown. Two "
                "catches most movement; more costs the engine more for little "
                "gain."
            ),
        ),
        Definition(
            key="moment_frame_height",
            page=VISION,
            group="The descriptions",
            name="Description frame height",
            kind=NUMBER,
            default=360,
            least=180,
            most=720,
            unit="pixels",
            needs="moments_available",
            what_it_does=(
                "The height the frames are scaled to before the AI assistant "
                "sees them; a frame is never scaled up. Taller shows finer "
                "detail and costs the engine more: at 360, ten seconds at two "
                "frames a second is about 3,000 tokens."
            ),
        ),
        Definition(
            key="moment_style",
            page=VISION,
            group="The descriptions",
            name="Description style",
            kind=CHOICE,
            default="brief",
            choices=("brief", "full"),
            needs="moments_available",
            what_it_does=(
                '"brief": one to three short sentences. "full": two to five '
                "sentences, the setting first, with the second each thing "
                'happens. The "Moment" template on the Templates page holds the '
                "rules both follow."
            ),
        ),
        Definition(
            key="moment_scene_threshold",
            page=VISION,
            group="The scan",
            name="Picture change threshold",
            kind=NUMBER,
            default=40,
            least=10,
            most=90,
            unit="percent",
            needs="moments_available",
            what_it_does=(
                "How much of the picture must change from one frame to the next "
                "for the app to cut the video there. Lower finds more cuts; a "
                "body camera that swings about needs a higher figure. A video "
                "is scanned once, so one already enriched keeps its cuts."
            ),
        ),
        Definition(
            key="moment_loud_db",
            page=VISION,
            group="The scan",
            name="Loudness rise",
            kind=NUMBER,
            default=12,
            least=3,
            most=30,
            unit="dB",
            needs="moments_available",
            what_it_does=(
                "How far above the recording's usual level the sound must rise "
                "for the app to cut the video there: raised voices, or a bang."
            ),
        ),
        Definition(
            key="moment_media_gap_seconds",
            page=VISION,
            group="The scan",
            name="Gap between change points",
            kind=NUMBER,
            default=3,
            least=1,
            most=120,
            unit="seconds",
            needs="moments_available",
            what_it_does=(
                "Two cuts closer together than this become one, so a struggle "
                "is a few stretches and not fifty."
            ),
        ),
        Definition(
            key="moment_interval_seconds",
            page=VISION,
            group="How a video is divided",
            name="Longest stretch per description",
            kind=NUMBER,
            default=15,
            least=5,
            most=600,
            unit="seconds",
            needs="moments_available",
            what_it_does=(
                "The longest stretch one description covers: where the picture "
                "holds still for longer, the stretch is cut into pieces no "
                "longer than this. Each piece is one request to the engine; an "
                "hour of video at 15 seconds is 240 or more."
            ),
        ),
        Definition(
            key="picture_shortest_span",
            page=VISION,
            group="How a video is divided",
            name="Shortest stretch per description",
            kind=NUMBER,
            default=3,
            least=1,
            most=30,
            unit="seconds",
            needs="moments_available",
            what_it_does=(
                "A stretch shorter than this is joined to its neighbour, so a "
                "flicker does not get a description of its own."
            ),
        ),
        Definition(
            key="moment_interval_most",
            page=VISION,
            group="How a video is divided",
            name="Most descriptions per video",
            kind=NUMBER,
            default=600,
            least=5,
            most=2000,
            unit="descriptions",
            needs="moments_available",
            what_it_does=(
                "The most descriptions one video gets. Past it, the longest "
                "stretch allowed is doubled, and doubled again, until they fit."
            ),
        ),
        Definition(
            key="picture_frames_most",
            page=VISION,
            group="How a video is divided",
            name="Frames per description",
            kind=NUMBER,
            default=16,
            least=4,
            most=64,
            unit="frames",
            needs="moments_available",
            what_it_does=(
                "The most frames the AI assistant is shown of one stretch, "
                "however long: a long still stretch is thinned, so it costs the "
                "engine no more than a short busy one."
            ),
        ),
        Definition(
            key="digests_available",
            page=VISION,
            group="The digest",
            name="Digests",
            kind=TOGGLE,
            default=True,
            needs="moments_available",
            what_it_does=(
                "One digest for each enriched video, made as the video is "
                "enriched: the words and the descriptions condensed, in time "
                "order, into the record that summaries and chats are written "
                "from. Every scene reaches a summary that way, and a long video "
                "is not refused for its length. Users never see it; an Admin "
                "can, under Details."
            ),
            when_changed=(
                "Off: summaries and chats are given the transcript and the "
                "descriptions themselves."
            ),
        ),
        Definition(
            key="digest_window_tokens",
            page=VISION,
            group="The digest",
            name="Digest window",
            kind=NUMBER,
            default=4000,
            least=1000,
            most=40000,
            unit="tokens",
            needs="moments_available",
            what_it_does=(
                "How much of a transcript is condensed in one go: 4,000 tokens "
                "is about ten minutes of talk. A piece whose digest comes back "
                "cut off is split in two and condensed again. A translation to "
                "English from the words as spoken is written in stretches no "
                "larger than this too."
            ),
        ),
        Definition(
            key="digest_part_tokens",
            page=VISION,
            group="The digest",
            name="Digest part cap",
            kind=NUMBER,
            default=1200,
            least=300,
            most=4000,
            unit="tokens",
            needs="moments_available",
            what_it_does=("The most the digest of one such piece may run to."),
        ),
        Definition(
            key="chat_descriptions_near",
            page=VISION,
            group="The chat",
            name="Chat: descriptions near an asked time",
            kind=NUMBER,
            default=6,
            least=0,
            most=30,
            unit="descriptions",
            needs="moments_available",
            what_it_does=(
                "When a Chat question names a time in an enriched video, the AI "
                "assistant is also given the descriptions that cover that time, "
                "up to this many, so the answer comes from the description "
                "itself. 0 gives none."
            ),
        ),
        Definition(
            key="stamp_available",
            page=VISION,
            group="The camera stamp",
            name="Read the camera's stamp",
            kind=TOGGLE,
            default=True,
            needs="moments_available",
            what_it_does=(
                "Read the date, the time and the camera's id printed in the "
                "picture, as a video is enriched, and check the reading against "
                "a second look a minute on. It is kept with the recording, "
                "shown in Details, and given to summaries and chats as the "
                "camera's clock, so a time can be given as the time of day. "
                "Incidents place cameras by it."
            ),
            when_changed=(
                "Off: no clock is read, here or by Stamp reads early on the "
                "Incidents page."
            ),
        ),
        Definition(
            key="exports_camera_section",
            page=VISION,
            group="Exports",
            name="Exports carry what the camera showed",
            kind=TOGGLE,
            default=True,
            what_it_does=(
                "A Summary's Word export carries the section \"What the camera "
                'showed" with its legend, and a Clip carries camera captions.'
            ),
            when_changed=(
                "Off leaves the descriptions in the app only. A transcript's "
                "exports have their own switch below."
            ),
        ),
        Definition(
            key="transcript_exports_camera_section",
            page=VISION,
            group="Exports",
            name="Transcript exports carry what the camera showed",
            kind=TOGGLE,
            default=False,
            what_it_does=(
                "A transcript's Word and text exports carry the section \"What "
                'the camera showed" after the talk.'
            ),
            when_changed=("Off, as shipped: a transcript's export is the words alone."),
        ),
        Definition(
            key="engine_address",
            page=ASSISTANT,
            name="Engine address",
            kind=TEXT,
            default="http://vllm:8000/v1",
            lines=1,
            what_it_does=(
                "Where the engine answers. The server's commands fill this in: "
                '"./transcribe engine" for a shared engine, "./transcribe '
                "engine local on\" for the office's own. Test connection, on the "
                "Status page, lists the models the engine serves and asks it "
                "one tiny question."
            ),
        ),
        Definition(
            key="engine_model",
            page=ASSISTANT,
            name="Model name",
            kind=TEXT,
            default="local-engine",
            lines=1,
            what_it_does=(
                "The name the engine serves its model under. An office on a "
                "shared engine enters that engine's name for it; Test "
                "connection warns when the engine does not serve the name "
                "entered here."
            ),
        ),
        Definition(
            key="engine_display_name",
            page=ASSISTANT,
            name="Model display name",
            kind=TEXT,
            default="",
            lines=1,
            what_it_does=(
                "The name printed where the AI notice says {model}, at the top "
                "of every Summary and Chat and on their exports. Leave it empty "
                "and the Model name above is printed."
            ),
        ),
        # Notices --------------------------------------------------------------
        Definition(
            key="transcription_notice",
            page=NOTICES,
            name="Transcription notice",
            kind=TEXT,
            default=(
                "Transcription is generated by an AI model ({model}) and may "
                "contain errors. Confirm accuracy against the recording. This "
                "is not a certified transcript."
            ),
            what_it_does=(
                "Printed on every export of a Transcript that was not "
                "translated and whose speakers were not told apart, and shown "
                "above the Transcript on its page. Where you write {model}, the "
                "app puts the name of the model that wrote the words."
            ),
        ),
        Definition(
            key="transcription_notice_speakers",
            page=NOTICES,
            name="Transcription notice, speakers told apart",
            kind=TEXT,
            default=(
                "Transcription and speaker separation are generated by AI "
                "models ({model} and {voices}) and may contain errors. Confirm "
                "accuracy against the recording. This is not a certified "
                "transcript."
            ),
            what_it_does=(
                "Printed in the Transcription notice's place when the speakers "
                "were told apart. For {model} the app puts the model that wrote "
                "the words, and for {voices} the model that told the speakers "
                "apart. Leave it empty and the Transcription notice is printed "
                "instead."
            ),
        ),
        Definition(
            key="speaker_notice",
            page=NOTICES,
            name="Sentence added when speakers were told apart",
            kind=TEXT,
            default=(
                "Speaker separation is generated by an AI model ({voices}) and "
                "may contain errors. Confirm accuracy against the recording."
            ),
            what_it_does=(
                "Added to the end of either Translation notice when the "
                "speakers of a translated Transcript were told apart. For "
                "{voices} the app puts the model that told them apart. Leave it "
                "empty to add nothing."
            ),
        ),
        Definition(
            key="translation_notice",
            page=NOTICES,
            name="Translation notice",
            kind=TEXT,
            default=(
                "Machine translation to English from {language} by Whisper "
                "{model}. The original-language text was not kept. This is "
                "not a certified translation."
            ),
            what_it_does=(
                "Printed on every export of a Transcript that Whisper put into "
                "English; never on Captions. For {language} the app puts the "
                "language spoken, and for {model} the Whisper model."
            ),
        ),
        Definition(
            key="translation_notice_engine",
            page=NOTICES,
            name="Translation notice, by the chat engine",
            kind=TEXT,
            default=(
                "Machine translation to English from {language} by the office's "
                "language model, from the words as spoken by {model}, which are "
                "kept and can be shown. This is not a certified translation."
            ),
            what_it_does=(
                "Printed on every export of a Transcript whose English the AI "
                "assistant wrote from the words as spoken; never on Captions. "
                "For {language} the app puts the language spoken, and for "
                "{model} the model that wrote the words as spoken."
            ),
        ),
        Definition(
            key="ai_notice",
            page=NOTICES,
            name="AI notice",
            kind=TEXT,
            default=(
                "AI-generated and unverified. Check against the recording "
                "before relying on it. Written by {model} on {date}."
            ),
            what_it_does=(
                "Shown at the top of every Summary and Chat, and printed on "
                "their exports. For {model} the app puts the model that wrote "
                "it, and for {date} the day."
            ),
        ),
        Definition(
            key="sign_in_notice",
            page=NOTICES,
            name="Sign-in page notice",
            kind=TEXT,
            default="",
            lines=2,
            what_it_does=(
                "A short text under the sign-in form, for an authorised-use "
                "line or a line saying whom to call for help. Leave it empty to "
                "show nothing."
            ),
        ),
        # Sign-in and directory ------------------------------------------------
        Definition(
            key="idle_timeout_minutes",
            page=SIGN_IN,
            name="Idle timeout",
            kind=NUMBER,
            default=8 * 60,
            least=60,
            most=24 * 60,
            unit="minutes",
            what_it_does=(
                "A user who does nothing for this long is signed out, with a "
                "warning fifteen minutes before. Their Workspace ends with the "
                "session: its Recordings and Transcripts are removed. If "
                "uploads are still being transcribed, it is kept until the last "
                "finishes and this long after."
            ),
            when_changed=(
                "Open sessions follow the new figure from their next request."
            ),
        ),
        # Maintenance windows (Phase 13 chapter 6): how long before a window
        # the Maintenance warning begins.
        Definition(
            key="maintenance_warning_hours",
            page=SIGN_IN,
            name="Maintenance warning",
            kind=NUMBER,
            default=24,
            least=1,
            most=168,
            unit="hours",
            what_it_does=(
                "How long before a Maintenance window opens users are warned, "
                "by a line on every page and on the sign-in page. A user can "
                "hide it until the window's last hour. Windows are scheduled on "
                "the Maintenance page."
            ),
            when_changed=("A window already scheduled is warned of by the new figure."),
        ),
        # The unit's voice book (Phase 5 chapter 2, v1.146.0): the units,
        # each with the directory folder its accounts sit under.
        Definition(
            key="units",
            page=SIGN_IN,
            name="Units",
            kind=TEXT,
            default="",
            lines=4,
            what_it_does=(
                "The office's units, one per line: the unit's name, a vertical "
                "bar, then how the directory tells who is in it, in one of four "
                "ways: a folder chain (Appeals | OU=Appeals,OU=Staff), a group "
                "(Trial | group=Trial Attorneys), an attribute (Trial | "
                "department=Trial Division), or everyone (Office | everyone). "
                "At each sign-in the lines are tried from the top and the first "
                "that fits places the user, so a unit inside another goes above "
                "its parent; a user no line fits is in no unit. The Users page "
                "shows each user's unit and the line that placed them; an Admin "
                "can set a user's unit by hand there, and the directory then "
                "leaves it alone. Check directory now counts the users in each "
                "unit and lists those in none, with their folder chains."
            ),
            when_changed=("At each user's next sign-in, and the next directory check."),
        ),
        Definition(
            key="directory_check_hour",
            page=SIGN_IN,
            name="Directory check time",
            kind=NUMBER,
            default=3,
            least=0,
            most=23,
            unit="o'clock",
            what_it_does=(
                "The hour, office time, when the app compares its accounts with "
                "the directory each night."
            ),
        ),
        # Audit log ------------------------------------------------------------
        Definition(
            key="audit_retention_months",
            page=AUDIT,
            name="Audit log retention",
            kind=NUMBER,
            default=3,
            least=1,
            most=120,
            unit="months",
            what_it_does=(
                "How long the audit log keeps a row. Three months is enough to "
                "troubleshoot with. Raise it if your office wants a longer "
                "record of who opened whose material: once a row is gone, so is "
                "the record that an Admin opened it."
            ),
            when_changed=("Shortening it removes the older rows the same night."),
        ),
        # Endpoints (Phase 13 chapter 17) ---------------------------------------
        # Set on the Endpoints page and nowhere else, each change at once
        # with an audit row of its own.
        Definition(
            key="endpoint",
            page=ENDPOINTS,
            name="Transcription endpoint",
            kind=TOGGLE,
            default=False,
            what_it_does=(
                "Whether other programs in the office (Services) may send a "
                "short sound file and get its words back. Off refuses every "
                "call and keeps every key and figure. It can be turned on "
                "only where the Fast lane is installed."
            ),
            when_changed=("From the next call."),
        ),
        Definition(
            key="endpoint_longest_minutes",
            page=ENDPOINTS,
            name="Longest sound file",
            kind=NUMBER,
            default=5,
            least=1,
            most=30,
            unit="minutes",
            what_it_does=(
                "The longest sound a Service may send in one call. A longer "
                "one is refused with the reason, and is not transcribed. A "
                "Service can be given less on its own line, never more."
            ),
            when_changed=("From the next call."),
        ),
        Definition(
            key="endpoint_largest_mb",
            page=ENDPOINTS,
            name="Largest file",
            kind=NUMBER,
            default=25,
            least=1,
            most=50,
            unit="MB",
            what_it_does=(
                "The largest file a Service may send in one call. A larger "
                "one is refused before it is read. A Service can be given "
                "less on its own line, never more."
            ),
            when_changed=("From the next call."),
        ),
        Definition(
            key="endpoint_give_up_seconds",
            page=ENDPOINTS,
            name="Give up after",
            kind=NUMBER,
            default=30,
            least=5,
            most=120,
            unit="seconds",
            what_it_does=(
                "How long a call may wait for its words, counted from its "
                "arrival. A call waits last in line, behind all of the "
                "office's own work; one not answered in time is told to try "
                "again, and its sound is dropped."
            ),
            when_changed=("From the next call."),
        ),
    ]


DEFINITIONS = {one.key: one for one in _rows()}


def lines_of(key: str) -> list[str]:
    """A list setting's lines, trimmed, blanks dropped."""
    return [line.strip() for line in str(get(key) or "").splitlines() if line.strip()]


def page_settings(page: str) -> list[Definition]:
    return [one for one in DEFINITIONS.values() if one.page == page]


# How the long settings pages are laid out (Phase 1 chapter 14, v1.280.0; the
# drawing docs/spec/mockups/phase-1-panel-finding-your-way.html). A page named
# here shows its settings under these headings, in this order; a page not
# named keeps the order of the list above and each setting's own `group`.
# Each entry is (heading, fold, keys): `fold` names the one line the part is
# folded shut under, with its settings an office rarely touches, or is empty
# for a part that stands open. Every setting of a page named here appears
# once; a test holds that.
RARELY_CHANGED = "Rarely changed"
RARELY_CHANGED_SAYS = (
    "How long an answer may be, how long the engine is given, and how much "
    "it reads at once. The defaults suit most offices."
)
MESSAGE_WORDING = "Message wording"
# Under that heading on the Email page (v1.300.0): three rules that hold for
# every message, said once instead of under each subject and body.
MESSAGE_WORDING_SAYS = (
    "Words in braces are filled in by the app. One the message does not have "
    "is refused when you apply; one you leave out is simply not said. Wording "
    "left empty goes back to the default. The app adds a last line to every "
    "message: that it was sent automatically, the app's address, and where "
    "replies go."
)

LAYOUTS = {
    ASSISTANT: (
        (
            "What is switched on",
            "",
            (
                "assistant_available",
                "chat_available",
                "chat_across_cases",
                "summary_available",
                "summaries_tonight_tick_default",
                "suggestions_available",
                "assistant_thinks",
            ),
        ),
        (
            # The Engine and Token rows, which are not settings, open this part.
            "The engine",
            "",
            ("engine_address", "engine_model", "engine_display_name"),
        ),
        (
            "Answer caps",
            RARELY_CHANGED,
            (
                "chat_answer_tokens",
                "summary_short_tokens",
                "summary_standard_tokens",
                "summary_detailed_tokens",
                "suggestions_answer_tokens",
                "thinking_allowance_tokens",
                "case_chat_part_tokens",
                "case_chat_combined_tokens",
            ),
        ),
        (
            "Time limits",
            RARELY_CHANGED,
            (
                "chat_time_seconds",
                "summary_time_seconds",
                "translation_time_seconds",
                "suggestions_time_seconds",
                "case_chat_question_minutes",
            ),
        ),
        (
            "Readings and history",
            RARELY_CHANGED,
            (
                "chat_history_tokens",
                "engine_window_tokens",
                "reading_tokens",
                "readings_at_once",
                "background_at_once",
            ),
        ),
    ),
    LIMITS: (
        (
            "Recordings and files",
            "",
            (
                "largest_file_gb",
                "longest_recording_minutes",
                "longest_clip_minutes",
                "live_longest_minutes",
                "files_per_batch",
            ),
        ),
        (
            "Case chat",
            "",
            ("case_chat_hours", "case_chat_picks_most", "case_chat_readings_after"),
        ),
        (
            "Space",
            "",
            (
                "default_quota_gb",
                "temporary_quota_days",
                "own_raise_on",
                "own_raise_gb",
                "own_raise_days",
                "minimum_free_disk_gb",
            ),
        ),
    ),
    CASES: (
        (
            "Working in cases",
            "",
            ("folder_management", "sharing", "recording_types", "speaker_roles"),
        ),
        (
            "Keeping and deleting",
            "",
            (
                "retention_days",
                "recorded_here_days",
                "warning_days",
                "recycle_bin_days",
                "preservation_at_deletion",
                "preservation_copy_days",
            ),
        ),
    ),
    DOCUMENTS: (
        (
            "Documents",
            "",
            (
                "documents",
                "documents_pages_most",
                "documents_per_case",
                "documents_ocr",
                "documents_reading_most",
            ),
        ),
        (
            "Comparison",
            "",
            (
                "documents_compare",
                "documents_compare_answer_tokens",
                "documents_compare_left_out_most",
                "documents_compare_time_seconds",
                "documents_compare_stills",
                "documents_compare_stills_most",
            ),
        ),
    ),
    EMAIL: (
        (
            "What is sent",
            "",
            (
                "email_notifications",
                "batch_finished_emails",
                "dictation_by_email",
                "attachment_most_mb",
                "preservation_mail",
                "preservation_attach",
                "preservation_attach_most_mb",
            ),
        ),
        (
            # Each message's subject and body fold to the message's name.
            MESSAGE_WORDING,
            "",
            (
                "dictation_subject",
                "dictation_body",
                "digest_subject",
                "digest_body",
                "preservation_subject",
                "preservation_body",
                "shared_subject",
                "shared_body",
                "handed_subject",
                "handed_body",
                "batch_subject",
                "batch_body",
                "vision_done_subject",
                "vision_done_body",
                "vision_request_subject",
                "vision_request_body",
                "vision_allowed_subject",
                "vision_allowed_body",
            ),
        ),
    ),
}


def page_parts(page: str) -> list[tuple[str, str, list[Definition]]]:
    """A settings page's parts in order: (heading, fold, settings).

    From LAYOUTS when the page is laid out there. Otherwise the page's
    settings in the order of the list, a new part at each change of `group`,
    which is how the Vision, Incidents and Speakers pages are headed.
    """
    if page in LAYOUTS:
        return [
            (heading, fold, [DEFINITIONS[key] for key in keys])
            for heading, fold, keys in LAYOUTS[page]
        ]
    parts: list[tuple[str, str, list[Definition]]] = []
    for one in page_settings(page):
        if not parts or parts[-1][0] != one.group:
            parts.append((one.group, "", []))
        parts[-1][2].append(one)
    return parts


class Setting(models.Model):
    """One stored value. Anything not stored is at its default.

    Numbers and toggles are kept in `value` and text in `text`, so that a
    number is a number in the database and a query about one does not have to
    parse it back out of a string.
    """

    key = models.CharField(max_length=100, unique=True)
    value = models.IntegerField(null=True, blank=True)
    text = models.TextField(blank=True, default="")
    changed = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["key"]

    def __str__(self) -> str:
        return f"{self.key} = {self.value if self.text == '' else self.text!r}"


def definition(key: str) -> Definition:
    try:
        return DEFINITIONS[key]
    except KeyError:
        raise KeyError(f"there is no setting called {key!r}") from None


def get(key: str):
    """What this setting is now, which is its default until somebody moves it.

    Inside one request (v1.123.0) each key is read from the database once: a
    page that draws hundreds of rows asked the same toggles hundreds of times,
    one query each. Outside a request, and after a change, it is read afresh.
    """
    kept = getattr(_request, "values", None)
    if kept is not None and key in kept:
        return kept[key]
    known = definition(key)
    stored = Setting.objects.filter(key=key).first()
    if stored is None:
        value = known.default
    elif known.kind == NUMBER:
        value = known.default if stored.value is None else stored.value
    elif known.kind == TOGGLE:
        value = known.default if stored.value is None else bool(stored.value)
    else:
        # One applied from a browser before v1.266.1 was stored with CRLF.
        value = unix_lines(stored.text)
    if kept is not None:
        kept[key] = value
    return value


def unix_lines(text: str) -> str:
    """The text with every line ended LF, however it arrived."""
    return text.replace("\r\n", "\n").replace("\r", "\n")


_request = threading.local()


def start_request_cache() -> None:
    """The middleware's call at the start of a request: from here the settings
    read in this thread are kept until end_request_cache."""
    _request.values = {}


def end_request_cache() -> None:
    _request.values = None


def forget(key: str | None = None) -> None:
    """A setting moved: the request's kept copy goes, so the next read sees
    it; what memo() kept goes with it, since a change may bear on it."""
    kept = getattr(_request, "values", None)
    if kept is None:
        return
    if key is None:
        kept.clear()
    else:
        kept.pop(key, None)
    for name in [one for one in kept if one.startswith("memo:")]:
        kept.pop(name, None)


def memo(key: str, make):
    """A small thing read once per request (v1.124.0): `make()` the first
    time, the kept answer after, nothing kept outside a request."""
    kept = getattr(_request, "values", None)
    if kept is None:
        return make()
    name = f"memo:{key}"
    if name not in kept:
        kept[name] = make()
    return kept[name]


def outside_the_building(address: str) -> str:
    """Why an engine address is refused, or "" when it stays inside.

    Everything the app reads goes to the engine, so the engine has to be in
    the building: a container's bare name on the project network, a private
    address, or a name under a private domain (v1.130.0). A public address
    is refused with the reason, whoever types it.
    """
    import ipaddress
    from urllib.parse import urlsplit

    try:
        parts = urlsplit(address)
    except ValueError:
        return "that is not an address"
    if parts.scheme not in ("http", "https") or not parts.hostname:
        return "an engine address starts with http:// or https:// and names a host"
    host = parts.hostname
    if host == "localhost" or host.endswith(".localhost"):
        return ""
    try:
        where = ipaddress.ip_address(host)
    except ValueError:
        # A name. A bare one is a container on the project network; a dotted
        # one is reached through the office's own resolver, and the public
        # suffixes that could not be the office's are refused outright.
        if "." not in host:
            return ""
        if host.endswith((".local", ".internal", ".lan", ".home", ".corp", ".private")):
            return ""
        public = (".com", ".net", ".org", ".io", ".ai", ".dev", ".app", ".cloud", ".co")
        if host.endswith(public):
            return (
                f"{host} is a public name; the engine has to be in the building, "
                "on the project network or a private address"
            )
        return ""
    if where.is_private or where.is_loopback or where.is_link_local:
        return ""
    return (
        f"{host} is a public address; the engine has to be in the building, "
        "on the project network or a private address"
    )


def check(key: str, value):
    """The value this setting would take, or a refusal saying why not.

    Checked here rather than in a form, so that every way of reaching a
    setting, panel or command line or test, is held to the same rule.
    """
    known = definition(key)

    if known.kind == NUMBER:
        try:
            number = int(value)
        except (TypeError, ValueError):
            raise ValueError(
                f"{known.name} is a number, and {value!r} is not"
            ) from None
        if not known.least <= number <= known.most:
            raise ValueError(
                f"{known.name} may be from {known.least} to {known.most} "
                f"{known.unit}, and {number} is outside that"
            )
        return number

    if known.kind == TOGGLE:
        if isinstance(value, str):
            return value.lower() in ("1", "true", "on", "yes")
        return bool(value)

    if known.kind == CHOICE:
        wanted = str(value)
        if wanted not in known.choices:
            raise ValueError(
                f"{known.name} may be {' or '.join(known.choices)}, and "
                f"{wanted!r} is none of them"
            )
        return wanted

    # A browser sends a text box's lines ended CRLF, whatever they were
    # when the page was drawn (v1.266.1). Kept as LF, so a list nobody
    # touched is not read back as a change.
    text = unix_lines(str(value))
    if key == "units":
        from core import units

        return units.check_setting(text)
    if key == "engine_address":
        if not text.strip():
            # No address is no engine, which is what `./transcribe engine
            # local off` leaves behind. The rule below refused it from
            # v1.130.0 to v1.268.5, so the command's clearing never took.
            return ""
        why = outside_the_building(text.strip())
        if why:
            raise ValueError(f"{known.name}: {why}")
        return text.strip()
    if key in ("vision_window_start", "vision_window_end"):
        text = text.strip()
        if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", text):
            raise ValueError(
                f"{known.name} is a clock time such as 20:00, and {text!r} is not"
            )
        return text
    # A Notification's template may use its kind's placeholders and no
    # other: the Email chapter's rule, kept here so every way in obeys it.
    from core import mail

    template_of = mail.template_kind_of(key)
    if template_of:
        why = mail.check_template(template_of, text)
        if why:
            raise ValueError(f"{known.name}: {why}")
    return text


# Why a setting that sends mail is closed while the server has no relay. The
# Email page says it once, in a notice, in place of this under every row.
MAIL_NOT_SET_UP = (
    "Greyed while mail is not configured (SMTP_HOST and MAIL_FROM in .env); "
    "the value is kept."
)


def greyed_because(known: Definition) -> str:
    """Why a setting's control is closed on the panel, or "" when it is open.

    Under a toggle that is off or is itself greyed, while mail is not
    configured, or, for the engine's address and model name, while the
    office's own engine is on (ADR 0031). The value is kept either way, and
    a closed control is never read back as a change.
    """
    if known.key in ("engine_address", "engine_model"):
        from core import local_engine

        if local_engine.is_on():
            return (
                "Greyed while the Local engine is on. Changing engines is "
                "./transcribe engine on the server, which also stops this model."
            )
    # Second reading was closed here in v1.320.0, while Cohere Transcribe
    # wrote every upload. From v1.320.1 Qwen3-ASR writes an upload sent with
    # Translate to English and no language chosen, whatever the row holds,
    # and the reading is made for those, so the switch is open again.
    if known.needs and not get(known.needs):
        return f"Greyed while {definition(known.needs).name} is off; the value is kept."
    if known.needs_value:
        other, wanted = known.needs_value
        if get(other) != wanted:
            if wanted is True:
                # A second toggle this setting needs on, said as the first is.
                return (
                    f"Greyed while {definition(other).name} is off; the value is kept."
                )
            return (
                f"Greyed unless {definition(other).name} is {wanted}; "
                "the value is kept."
            )
    if known.key == "documents_compare":
        # Compare with the report works only while Chat does
        # (comparison.on()), and until v1.315.0 the row stood open and On
        # with Chat off, as if it were working.
        for other in ("assistant_available", "chat_available"):
            if not get(other):
                return (
                    f"Greyed while {definition(other).name} is off; the value is kept."
                )
    # A row under a greyed switch is greyed with it, for the same reason
    # (v1.315.0): until then, with Documents off, Compare with the report
    # greyed and the five rows under it stayed open.
    for above in (known.needs, known.needs_value[0] if known.needs_value else ""):
        if above:
            because = greyed_because(definition(above))
            if because:
                return because
    # Every setting on the Email page, marked or not (v1.280.0): two switches
    # of the Preservation copy's mail had stayed open with no mail to send.
    if known.needs_mail or known.page == EMAIL:
        from core import mail

        if not mail.configured():
            return MAIL_NOT_SET_UP
    return ""


def check_together(pending: dict) -> None:
    """The one rule that spans two settings, checked before a tray is applied.

    The warning window must be shorter than the Retention period, or a Case
    would be warned from the day it was made. Each value is the pending one
    when the tray holds it and the stored one when it does not, so lowering
    the period and the warning together is judged as the pair it is.
    """

    def value_of(key: str) -> int:
        return int(pending.get(key, get(key)))

    if value_of("warning_days") >= value_of("retention_days"):
        raise ValueError(
            "Warning before deletion must be shorter than the Retention period: "
            f"{value_of('warning_days')} days is not shorter than "
            f"{value_of('retention_days')}."
        )
    # The same for Recorded here's own number (v1.266.0), while Record now
    # is on: with it off nothing is kept there to warn about.
    if get("dictation") and value_of("warning_days") >= value_of("recorded_here_days"):
        raise ValueError(
            "Warning before deletion must be shorter than Recorded here: kept "
            f"for: {value_of('warning_days')} days is not shorter than "
            f"{value_of('recorded_here_days')}."
        )


def set_to(key: str, value) -> None:
    """Move a setting, refusing anything outside what it may be."""
    known = definition(key)
    wanted = check(key, value)

    if known.kind in (NUMBER, TOGGLE):
        Setting.objects.update_or_create(
            key=key, defaults={"value": int(wanted), "text": ""}
        )
    else:
        Setting.objects.update_or_create(
            key=key, defaults={"value": None, "text": wanted}
        )

    forget(key)

    if key == "remember_voices" and not wanted:
        # Off deletes every print (Phase 5 chapter 2 rule 4), at once, and
        # with them every unit's voice book (v1.146.0).
        from core import voice_book, voice_prints

        voice_book.forget_everything()
        voice_prints.forget_everything()
    if key == "unit_voices" and not wanted:
        # Off deletes every voice book; the cases' prints stay (v1.146.0).
        from core import voice_book

        voice_book.forget_everything()
    if key == "call_system_available" and not wanted:
        # Off deletes the phone systems' prints too (v1.159.0); the Call
        # system's lines on the transcripts stay as they are.
        from core import system_voices

        system_voices.forget_everything()

    if key == "folder_management":
        # The days nobody could reach a Case are recorded as they pass,
        # because they cannot be worked out afterwards.
        from core.cases import note_the_toggle

        note_the_toggle(bool(wanted))


def shown(key: str, value=None) -> str:
    """A value as a person reads it, for the tray and the audit row."""
    known = definition(key)
    if value is None:
        value = get(key)
    if known.kind == TOGGLE:
        return "On" if value else "Off"
    if known.kind == NUMBER:
        return f"{value} {known.unit}".strip()
    if known.kind == TEXT and known.content:
        return "(changed)"
    return str(value) if str(value) else "(empty)"


def is_at_default(key: str) -> bool:
    return get(key) == definition(key).default


# What the rest of the app asks for, in the units it works in ------------------

GB = 1024**3


def idle_timeout() -> timedelta:
    return timedelta(minutes=get("idle_timeout_minutes"))


def audit_retention_months() -> int:
    return get("audit_retention_months")


def largest_file_bytes() -> int:
    return get("largest_file_gb") * GB


def longest_recording_seconds() -> int:
    return get("longest_recording_minutes") * 60


def longest_clip_seconds() -> int:
    return get("longest_clip_minutes") * 60


def files_per_batch() -> int:
    return get("files_per_batch")


def default_quota_bytes() -> int:
    return get("default_quota_gb") * GB


def minimum_free_disk_bytes() -> int:
    return get("minimum_free_disk_gb") * GB


# The AI assistant's budgets, read at every call so a change applies to the
# next one. Each default is the chapter's starting value, which the modules
# that used to hold them keep as their own constants.


def chat_answer_cap() -> int:
    return get("chat_answer_tokens")


def summary_answer_cap(length: str) -> int:
    key = {
        "short": "summary_short_tokens",
        "standard": "summary_standard_tokens",
        "detailed": "summary_detailed_tokens",
    }.get(length, "summary_standard_tokens")
    return get(key)


def suggestions_answer_cap() -> int:
    return get("suggestions_answer_tokens")


def thinking_allowance() -> int:
    return get("thinking_allowance_tokens")


def time_limit_seconds(feature: str) -> int:
    key = {
        "chat_turn": "chat_time_seconds",
        "summary": "summary_time_seconds",
        "speaker_suggestions": "suggestions_time_seconds",
        "moment": "moments_time_seconds",
        "speaker_check": "speaker_check_time_seconds",
        "incident_events": "incidents_events_time_seconds",
        "incident_memo": "incidents_memo_time_seconds",
        "incident_chat": "incidents_chat_time_seconds",
        "compare_report": "documents_compare_time_seconds",
        "translation": "translation_time_seconds",
    }[feature]
    return get(key)


def chat_history_tokens() -> int:
    return get("chat_history_tokens")


def engine_window_tokens() -> int:
    return get("engine_window_tokens")


# What tells voices apart (ADR 0032, v1.270.0): fixed, where it was a Panel
# choice (Phase 5 chapter 4). What writes the words of an upload was fixed
# with it and is a choice again while two recognisers are installed (ADR
# 0035, v1.320.0): the Panel's Recogniser for uploads row. A recording made
# in the app is Whisper's, which the queue decides.
DIARIZER = "nemotron"


def recogniser() -> str:
    """Which model writes the words of an upload, as the service's request
    names it: `cohere-transcribe` unless the Panel's row was set back to
    Qwen3-ASR. Anything else stored there reads as the default."""
    if get("upload_recogniser") == QWEN3_ASR_NAME:
        return QWEN3_ASR
    return COHERE_TRANSCRIBE


def recogniser_name() -> str:
    """The same, as a page names it."""
    return QWEN3_ASR_NAME if recogniser() == QWEN3_ASR else COHERE_TRANSCRIBE_NAME


def recogniser_for(translate: bool, language: str) -> str:
    """Which model writes one upload (v1.320.1, ADR 0035 as amended): the
    one the Panel's row holds, with one exception. An upload sent with
    Translate to English and no language chosen ("Not sure" in the page's
    box) is written by Qwen3-ASR whatever the row holds, as every upload was
    before v1.320.0: it says what language each piece is in, which is what
    the English is written from, and Cohere Transcribe says none."""
    if translate and not language:
        return QWEN3_ASR
    return recogniser()


# The languages the Upload page's box offers under "Another language", in
# the order shown: the fourteen Cohere Transcribe knows less English, which
# needs no English written, and Spanish, which has a choice of its own. The
# names are the app's own (exports.LANGUAGE_NAMES holds the same).
OTHER_LANGUAGES = (
    ("ar", "Arabic"),
    ("zh", "Chinese"),
    ("nl", "Dutch"),
    ("fr", "French"),
    ("de", "German"),
    ("el", "Greek"),
    ("it", "Italian"),
    ("ja", "Japanese"),
    ("ko", "Korean"),
    ("pl", "Polish"),
    ("pt", "Portuguese"),
    ("vi", "Vietnamese"),
)


def keeps_the_words_as_spoken(which: str) -> bool:
    """Whether a recogniser writes the speech in its own language and
    leaves the English to the chat engine (ADR 0026): both of an upload's
    do, and Whisper does not."""
    return which in AS_SPOKEN


def diarizer() -> str:
    """Which model tells voices apart: Nemotron, always."""
    return DIARIZER


def reading_tokens() -> int:
    return get("reading_tokens")


def readings_at_once() -> int:
    return get("readings_at_once")


def case_chat_part_cap() -> int:
    return get("case_chat_part_tokens")


def case_chat_combined_cap() -> int:
    return get("case_chat_combined_tokens")


def case_chat_question_seconds() -> int:
    return get("case_chat_question_minutes") * 60


# The Moments' shape (Phase 4).


def moments_answer_cap() -> int:
    return get("moments_answer_tokens")


def moment_frames_per_second() -> int:
    return get("moment_frames_per_second")


def moment_frame_height() -> int:
    return get("moment_frame_height")


def moment_style() -> str:
    return str(get("moment_style") or "brief")


def moment_scene_threshold() -> float:
    return get("moment_scene_threshold") / 100.0


def moment_loud_db() -> float:
    return float(get("moment_loud_db"))


def moment_media_gap_seconds() -> float:
    return float(get("moment_media_gap_seconds"))


def moment_interval_seconds() -> float:
    return float(get("moment_interval_seconds"))


def moment_interval_most() -> int:
    return get("moment_interval_most")


def picture_shortest_span() -> float:
    return float(get("picture_shortest_span"))


def picture_frames_most() -> int:
    return get("picture_frames_most")


def digest_window_tokens() -> int:
    return get("digest_window_tokens")


def digest_part_cap() -> int:
    return get("digest_part_tokens")


def chat_descriptions_near() -> int:
    return get("chat_descriptions_near")


# Vision (Phase 4 chapter 5) ----------------------------------------------------

VISION_LANDS, VISION_OVERNIGHT, VISION_ASKED = "lands", "overnight", "asked"


def vision_runs() -> str:
    """When the picture is described: lands, overnight, or asked."""
    return get("vision_runs")


def speaker_check_runs() -> str:
    """When a check queued as a transcript lands runs: lands or overnight."""
    return get("speaker_check_runs")


def speaker_check_window_seconds() -> int:
    return get("speaker_check_window_seconds")


def speaker_check_answer_cap() -> int:
    return get("speaker_check_answer_tokens")


def incident_events_answer_cap() -> int:
    return get("incidents_events_answer_tokens")


def incident_events_window() -> int:
    return int(get("incidents_events_window"))


def incident_events_context() -> str:
    return " ".join(str(get("incidents_events_context") or "").split())[:2000]


def second_look() -> bool:
    return bool(get("incidents_second_look"))


def watch_phrases() -> list[str]:
    """The office's list, one phrase per line, tidied: spacing folded, empty
    and repeated lines dropped, case kept for showing, at most the ceiling."""
    seen: set[str] = set()
    phrases: list[str] = []
    for line in str(get("incidents_watch_phrases") or "").splitlines():
        phrase = " ".join(line.split())
        if not phrase or phrase.lower() in seen:
            continue
        seen.add(phrase.lower())
        phrases.append(phrase)
    return phrases[:WATCH_PHRASES_MOST]


def chat_name() -> str:
    """What the chat is called on the pages; Chat when the office left it empty."""
    return " ".join(str(get("chat_name") or "").split())[:30] or "Chat"


def incident_chat_answer_cap() -> int:
    return int(get("incidents_chat_answer_tokens"))


def incident_memo_answer_cap() -> int:
    return get("incidents_memo_answer_tokens")


def memo_sheet_answer_cap() -> int:
    return get("incidents_memo_sheet_answer_tokens")


def compare_left_out_most() -> int:
    return get("documents_compare_left_out_most")


def vision_window() -> tuple[str, str]:
    """The night's window as two clock times, hh:mm, in the server's time zone."""
    return get("vision_window_start"), get("vision_window_end")


def vision_tick_default() -> bool:
    return bool(get("vision_tick_default"))


def exports_camera_section() -> bool:
    return bool(get("exports_camera_section"))


def transcript_exports_camera_section() -> bool:
    return bool(get("transcript_exports_camera_section"))

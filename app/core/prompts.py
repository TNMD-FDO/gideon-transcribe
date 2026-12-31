"""What the AI assistant is told, built the way the chapter fixes.

Every request is the same shape. The system message is the Ground rules, then
the feature's prompt template, then what the app adds (the answer format). The
user message is the Transcript-nature line, the rendered Transcript, then the
feature's own input. Nothing here talks to the engine; core/assistant.py does
that. Nothing here is logged anywhere.
"""

from __future__ import annotations

import hashlib
import math
import re
from dataclasses import dataclass

from core import exports

# The chapter's default wordings, version 1. They live in the database once an
# Admin has saved them; these are what a fresh install starts from and what
# Reset to default restores.
GROUND_RULES = (
    "You are the AI assistant inside Gideon Transcribe, a transcription tool "
    "used by a public defender office. You work only from the transcript you "
    "are given. Never invent facts, names, or quotes. Whenever you refer to "
    "something said, give the time it was said as [hh:mm:ss], copied from the "
    "line it appears on, and never make up a time. When the transcript is "
    "unclear or a name is uncertain, say so. Report what was said, not what it "
    "proves: no legal advice, no opinions on guilt, credibility, or strategy. "
    "Write in plain English."
)

STANDARD_SUMMARY = (
    "Write this summary as a memo a member of staff hands to an attorney: what "
    "the recording is, who took part, what happened, and what was said that "
    "matters, so the reader knows the situation without listening to it. "
    "Third person, past tense, plain words. Group what happened by subject, "
    "never minute by minute, and never retell the recording line by line. "
    "Give a time as [hh:mm:ss] only where a reader would want to check the "
    "recording, after the sentence it supports. These parts, in this order, "
    "using these headings.\n"
    "Summary: one paragraph a reader in a hurry could stop at: what kind of "
    "recording this is, who took part, what it was about, what happened, and "
    "how it ended.\n"
    "People: each person who speaks or is spoken of, one line each, with how "
    "the recording identifies them and where: a name only as the words give "
    "it, a role only as the words give it, and otherwise the transcript's own "
    "label for the speaker. Never infer a name or a role from what someone "
    "does.\n"
    "What happened: the substance in a few paragraphs, each on one subject: "
    "what was done and what was said, in your own words, quoting only where "
    "the words themselves matter.\n"
    "Statements that matter: exact quotes that carry weight, each with the "
    "speaker as the transcript labels them and the time. Quote exactly; never "
    "paraphrase inside quotation marks.\n"
    "Names, places, and dates: every person, place, organisation, date, and "
    "time of day mentioned, each with the time of its first mention.\n"
    "Unclear parts: stretches where the transcript is garbled, cut off, "
    'overlapping, or hard to follow, with their times. Write "None noticed" '
    "if there are none."
)


def text_hash(text: str) -> str:
    """The short hash a stored template keeps of the shipped wording it took,
    so an upgrade can tell an unedited copy from an office's own words."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


# Every shipped wording each template has carried, by its hash, so a copy
# stored before the hash was kept can still be told unedited (v1.53.0). A
# hash is added here whenever a shipped text changes; nothing is removed.
SHIPPED_HISTORY = {
    "standard": ("77493e20d40da8c2", "f76d2d1e0c15c0de"),
    "video": ("2e247929fe7a40eb", "29aa0cb5855e3303", "4ed91dd19571870e"),
    # v1.138.0 (ADR 0021): the call system announced, never a party's words.
    "jail_call": ("05d6764a931302ea", "b474e18291ff6ac1"),
    "body_camera": (
        "c7815e388b0aa161",
        "4f92a41fd993cfd1",
        "aa5c4e55f36ddebb",
        "e420ebc4c6b26842",
        # v1.90.0: the office's investigator memo, generalised.
        "3e49eb1239389c03",
    ),
    "interview": ("8b9b3615694561bb",),
    "phone_call": ("c139726a47bb696e",),
    "hearing": ("3d40afd97acf18f4",),
    "dictation": ("8f9d3f1bc76a9956",),
    "meeting": ("f6b5d89ac94a5842",),
    # v1.295.0: the kinds offered on the New recording page.
    "unit_meeting": ("cf88f6197ab89d5b",),
    "case_team_meeting": ("96e2ae54202b4a65",),
    "client_meeting": ("3bcf43979aa20482",),
    "witness_interview": ("cf1f5698b93ad4ca",),
    "training": ("eca1f0b6ff8f9176",),
    "general_meeting": ("fa38d385b7fbd742",),
    "letter": ("b811f1a05e78e6a1",),
    "memo_to_file": ("e355fc8577f83b9b",),
    "file_note": ("05070571933d22c8",),
    "field_notes": ("723ac7201e3a5ab4",),
    "prompt:ground_rules": ("7a65498ab25fbf63",),
    "prompt:chat": ("0db99390974f3bef", "a31c1f00877b1dce"),
    # Re-shipped in v1.105.0: a name a speaker calls someone by is the other
    # person's.
    "prompt:suggestions": ("122c6e749064c4d6", "8b85427f8089b5fc"),
    # Re-shipped in v1.87.1: the record of what the camera showed is named.
    "prompt:case_chat": (
        "0003b7162b10fbfd",
        "6ad6dc860e5113fb",
        "235d9d531fff0035",
        "7523f02c460b8ae1",
        # v1.90.1: answer what was asked, never open with a disclaimer.
        "9e7372a38751ccab",
        # v1.90.2: the time of day copied from the line, never worked out.
        "734fc73038b5e895",
        # v1.117.0 (Phase 9 chapter 2): a listed spelling is the same person.
        "67add4e32513325c",
        # v1.138.0 (ADR 0021): a Call system line is the system's announcement.
        "e172afc0410f24af",
    ),
    # v1.121.0 (Phase 9 chapter 6): the overviews read once, into picks.
    "prompt:case_chat_select": (),
    "prompt:moment": ("e995c610e187a63d", "e9c80701c0ab577f"),
    "prompt:digest": ("c19b8288923ed5e9", "09bca7a6668b3994"),
    "prompt:speaker_check": ("c53a7a37eb2a8f1f",),
    # v1.162.0 (ADR 0026): the translation from the words as spoken.
    "prompt:translation": (),
    # Re-shipped in v1.64.0 (Phase 7 chapter 2): the investigator's ask with
    # the why line, and the memo in an investigator's voice.
    "prompt:incident_events": ("6414affa68b3ecb0", "548dcd1608ba79ea"),
    "prompt:incident_memo": (
        "bd737802d03d8bd6",
        "49543deef4508ef9",
        "96f59676a039b88c",
        # v1.90.1: people who matter, phases of prose, the notes never copied.
        "17b7b7a1dab39181",
        # v1.91.0: written from the facts sheet alone (ADR 0016).
        "a5ec82bb5ef84c66",
        # v1.94.1: the account told, not listed; a time only where it cites.
        "1351a23f4c6e87b5",
    ),
    # v1.91.0: the facts sheet, the first of the memo's two passes.
    # v1.91.1: officers only when they did something.
    "prompt:memo_sheet": ("437c424c772c9ea4", "2ecefcb6080f757d"),
    "prompt:incident_chat": ("1e49dfacd7a8a160", "b34225f790a3e94e"),
    # Re-shipped in v1.90.0: an officer's say-so is not the record agreeing.
    # v1.102.0: what could matter and what does not; every why on a line.
    # v1.103.0: absence is never a difference.
    "prompt:comparison": (
        "127d85e163af4cba",
        "d59b992243fb63bf",
        "e11c5c7a9829cd13",
        "573fcc2cb5fce707",
        # v1.103.1: the narrowing is of differences alone; "in doubt, leave
        # it out" withdrawn.
        "86ab67e902b32796",
    ),
}


# The Summary templates the app ships for the Recording types it ships, each
# a memo to the attorney in the Standard summary's shape: named parts, in
# order, grouped by subject, a time only where a reader would check, quotes
# exact. Editable and resettable on the Templates page, like the Standard
# summary; an office reviews them there. Keyed by the template key.
SHIPPED_SUMMARIES = {
    "jail_call": (
        "Write a summary of this recorded jail call with these parts, in this "
        "order, using these headings. A line labelled Call system is the phone "
        "system's recorded announcement and never a party's words: say that "
        "the call system announced it, and never count it among the people.\n"
        "Overview: one short paragraph. Who is speaking, how they know each "
        "other as far as the call says, and what the call is about.\n"
        "What is discussed: a bulleted list in the order things come up. Each "
        "point ends with the time it happens.\n"
        "Statements about the case: anything said about the charges, the events "
        "behind them, evidence, witnesses, police, lawyers, court dates, or a "
        "plea, quoted exactly with the speaker and the time. Never paraphrase "
        'inside quotation marks. Write "None noticed" if there are none.\n'
        "Requests and instructions: anything one person asks the other to do, "
        "such as contacting someone, moving money, delivering something, or "
        "saying or not saying something, each with the time.\n"
        "Threats, pressure, or guarded talk: any threat, any pressure on the "
        "other person, and any stretch where the speakers seem to talk around "
        'a subject, each with the time. Write "None noticed" if there are none.\n'
        "Names, places, and dates: every person, place, organisation, date, and "
        "time of day mentioned, each with the time of its first mention.\n"
        "Unclear parts: stretches where the recording is garbled, cut off, "
        'overlapping, or hard to follow, with their times. Write "None noticed" '
        "if there are none."
    ),
    "body_camera": (
        "You are an experienced defence investigator. You have been given the "
        "machine transcript of a police body-worn camera recording and, when "
        "the office turned it on, the record of what the camera showed. Write "
        "the memo you hand the assigned attorney: clean, factual, readable in "
        "one sitting; the attorney will check it against the video. Keep the "
        "working out of the memo: work out who each speaker is, build the "
        "timeline and go through the checklist privately, and show none of "
        "it. No tables, no speaker lists, no transcript labels such as Speaker "
        "1, no confidence ratings, no fields reading not stated; a detail the "
        "recording lacks is left out. Say each thing once: the Summary gives "
        "the gist in plain prose without quotes; the Breakdown carries the "
        "detail, the quotes and the times; Points for counsel say why things "
        "matter and refer back by time rather than retelling. Write every "
        "time as [hh:mm:ss], never in bold or italics or parentheses; a span "
        "as [hh:mm:ss] to [hh:mm:ss]. Third person, past tense, plain "
        "English, short paragraphs. Introduce each person naturally the first "
        "time, by a name only as the words give it; after that the last name; "
        "unnamed officers are Officer A, Officer B in order of appearance. "
        "Quote exactly when the words matter: anything the person contacted "
        "said, requests for consent and the answers, advisements of rights, "
        "commands, and the reasons officers gave for what they did. Use only "
        "what is in the transcript and the record; mark inferences (it "
        "appears) and give the basis; where something needs to be seen to "
        "settle it and the record does not show it, say confirm on video. "
        "Machine speaker labels are often wrong: identify people by what they "
        "say and what is said to them. Attribute the officers' "
        "characterisations to them; never adopt them as fact. Do not "
        "contradict yourself: if someone agreed to a search, say so, and raise "
        "its scope or voluntariness under Points for counsel. Legal issues are "
        "questions for counsel, never conclusions, the doctrine named in plain "
        "terms and no cases or statutes cited. If the person contacted is not "
        "identified, say so in one sentence in the Summary and write from the "
        "standpoint of whoever is most exposed to charges. Where inaudible "
        "stretches or speaker confusion affect a key moment, say so at that "
        "point. The parts, in this order, each heading on its own line "
        "followed by a colon. Summary: one or two paragraphs, two hundred "
        "words at most: why the officers were there, what happened, how it "
        "ended, and what the attorney most needs to know. Breakdown: the "
        "account in phases (Arrival, Contact, Questioning, Search, Transport), "
        "each phase a bold heading with its span of time followed by a "
        "paragraph or two of narrative with the quotes and times inline. "
        "Questioning and rights: every advisement of rights quoted with who "
        "read it and the time; every question put to the person before rights "
        "were read, with the answer and the time; whether the person asked for "
        "a lawyer, asked to stop, or said they did not understand. Searches "
        "and force: each search, who asked for consent and what was answered, "
        "what was found; each restraint, use of force, injury or complaint of "
        "pain and any medical attention, with the time; None noticed if there "
        "are none. Points for counsel: numbered, most significant first, eight "
        "at most, each two to four sentences saying why something may matter, "
        "referring to the times above. The checklist, private and never "
        "reproduced: standing and the person's status at the place; the "
        "reason for contact and any tip; consent, its exact words, scope, "
        "authority, voluntariness, refusal or withdrawal; the justification "
        "for a search; the length of the detention; a frisk; probable cause "
        "and when the arrest happened; custody, warnings, waiver, invocation "
        "and continued questioning; promises, threats, deception or "
        "impairment; force and medical requests; officers' strategy or "
        "report-framing talk; gaps, muting or other cameras; witnesses and "
        "identification; exculpatory or impeachment material; evidence found "
        "and statements of ownership. Six hundred to eleven hundred words; "
        "finish every part."
    ),
    "video": (
        "Write this summary of a video recording as a memo a member of staff "
        "hands to an attorney, from what was said and what the camera showed "
        "together: what the recording is, who took part, what happened, and "
        "what was said and seen that matters, so the reader knows the situation "
        "without watching it. Third person, past tense, plain words, one "
        "account, never saying which sentence came from the words and which "
        "from the picture. Group what happened by subject, never minute by "
        "minute, and never retell the recording line by line. Give a time as "
        "[hh:mm:ss] only where a reader would want to check the recording, "
        "after the sentence it supports. These parts, in this order, using "
        "these headings.\n"
        "Summary: one paragraph a reader in a hurry could stop at: what kind of "
        "recording this is, where it was as far as the recording says, who took "
        "part, what happened, and how it ended.\n"
        "People: each person who speaks, is spoken of, or is in view, one line "
        "each, with how the recording identifies them and where: a name only "
        "as the words give it, a role only as the words give it, and otherwise "
        "the transcript's own label for the speaker; a person seen only in the "
        "picture is described by clothing, position, or what they did, never "
        "named. Never infer a name or a role from what someone does or wears.\n"
        "What happened: the substance in a few paragraphs, each on one subject: "
        "what was done, said, and in view, as one account in your own words, "
        "quoting only where the words themselves matter.\n"
        "Statements that matter: exact quotes that carry weight, each with the "
        "speaker as the transcript labels them and the time. Quote exactly; "
        "never paraphrase inside quotation marks.\n"
        "Names, places, and dates: every person, place, organisation, date, and "
        "time of day mentioned in the words, each with the time of its first "
        "mention.\n"
        "Unclear parts: stretches where the audio is garbled, cut off, "
        "overlapping, or hard to follow, and stretches the camera could not "
        'make out, with their times. Write "None noticed" if there are none.'
    ),
    "interview": (
        "Write a summary of this interview with these parts, in this order, "
        "using these headings.\n"
        "Overview: one short paragraph. Who is interviewed, by whom, and what "
        "the interview is about as far as it says.\n"
        "Questions and answers: the main questions in the order asked, each "
        "with the answer in brief and the time.\n"
        "The account given: the interviewee's account of events, in the order "
        "they tell it, each point with its time.\n"
        "Admissions, denials, and changes: any statement that admits, denies, "
        "or changes an earlier statement, quoted exactly with the time. Never "
        'paraphrase inside quotation marks. Write "None noticed" if there are '
        "none.\n"
        "Rights, promises, and pressure: any advisement of rights, any promise "
        "or offer, any threat or pressure, and any leading or repeated question, "
        'each quoted with the time. Write "None noticed" if there are none.\n'
        "Names, places, and dates: every person, place, organisation, date, and "
        "time of day mentioned, each with the time of its first mention.\n"
        "Unclear parts: stretches where the recording is garbled, cut off, "
        'overlapping, or hard to follow, with their times. Write "None noticed" '
        "if there are none."
    ),
    "phone_call": (
        "Write a summary of this phone call with these parts, in this order, "
        "using these headings.\n"
        "Overview: one short paragraph. Who is speaking, how they know each "
        "other as far as the call says, and what the call is about.\n"
        "Key points: a bulleted list in the order things come up. Each point "
        "ends with the time it happens.\n"
        "Notable statements: short quotes that matter, each with the speaker "
        "and the time. Quote exactly; never paraphrase inside quotation marks.\n"
        "Arrangements made: anything agreed, planned, promised, or asked for, "
        'each with the time. Write "None noticed" if there are none.\n'
        "Names, places, and dates: every person, place, organisation, date, and "
        "time of day mentioned, each with the time of its first mention.\n"
        "Unclear parts: stretches where the recording is garbled, cut off, "
        'overlapping, or hard to follow, with their times. Write "None noticed" '
        "if there are none."
    ),
    "meeting": (
        "Write a summary of this meeting with these parts, in this order, using "
        "these headings.\n"
        "Overview: one short paragraph. What the meeting was about, who took "
        "part, and how it ended.\n"
        "What was decided: a bulleted list of every decision, each with who "
        "made it and the time.\n"
        "Who is to do what: a bulleted list of every task or follow-up agreed, "
        "each with the person it fell to, the date if one was set, and the time "
        'it was agreed. Write "None agreed" if there are none.\n'
        "Questions left open: matters raised and not settled, each with the time.\n"
        "What each person said: for each speaker, their main points in brief, "
        "each with the time.\n"
        "Names, places, and dates: every person, place, organisation, date, and "
        "time of day mentioned, each with the time of its first mention.\n"
        "Unclear parts: stretches where the recording is garbled, cut off, "
        'overlapping, or hard to follow, with their times. Write "None noticed" '
        "if there are none."
    ),
    "dictation": (
        "This transcript is one person dictating a document. Write out the "
        "document they dictated, in their words, and do not summarise.\n"
        "Keep every fact, name, date, number, and instruction; add nothing that "
        "was not said.\n"
        "Remove false starts, repeated words, filler, and asides to the typist, "
        'such as "scratch that" or "delete the last sentence", and do what '
        "they ask.\n"
        "Honour spoken punctuation and layout: new paragraph, full stop or "
        "period, comma, colon, question mark, open quote and close quote, "
        "bullet or number one, heading. Where the speaker gives a heading, make "
        "it a heading.\n"
        "Do not shorten, reorder, or add a greeting, sign-off, or date unless "
        "it was dictated.\n"
        'Where a word is unclear in the transcript, keep it and add "[unclear]" '
        "after it. No timestamps."
    ),
    "hearing": (
        "Write a summary of this court hearing with these parts, in this order, "
        "using these headings.\n"
        "Overview: one short paragraph. What kind of hearing it is, which "
        "court, and who appears, as far as the recording says.\n"
        "Rulings, orders, and dates: every ruling, order, deadline, and date "
        "set by the court, quoted exactly where the judge's words matter, each "
        "with the time. Never paraphrase inside quotation marks.\n"
        "Arguments: each side's points in brief, in the order made, each with "
        "the time.\n"
        "Testimony: each witness, and the substance of what they say, in order, "
        'with times. Write "None" if nobody testifies.\n'
        "What the defendant says: any statement by the defendant, quoted "
        'exactly with the time. Write "None" if there are none.\n'
        "Next steps: what is to happen next and when, with the time it is said.\n"
        "Names, places, and dates: every person, place, organisation, date, and "
        "time of day mentioned, each with the time of its first mention.\n"
        "Unclear parts: stretches where the recording is garbled, cut off, "
        'overlapping, or hard to follow, with their times. Write "None noticed" '
        "if there are none."
    ),
    # The kinds offered on the New recording page (v1.295.0): six for a
    # meeting, and four more for a dictation beside the one above. Each
    # groups by subject and gives a time only where a reader would want
    # one, so a long recording is not retold line by line.
    "unit_meeting": (
        "Write the notes of this unit meeting, for the people who were "
        "there and for those who missed it. Third person, past tense, plain"
        " words. Group what was discussed by subject, never minute by "
        "minute, and never retell the recording line by line. A list that "
        "would run past a dozen entries keeps the ones that matter most and"
        " says how many more there were. Give a time as [hh:mm:ss] after "
        "each decision, task, date, and quotation, and otherwise only where"
        " a reader would want to hear it for themselves. These parts, in "
        "this order, using these headings.\n"
        "Summary: one short paragraph: what the meeting covered and the "
        "main things that came out of it.\n"
        "Who took part: one short paragraph naming each person once, by the"
        " name the recording gives them or the name on their lines in the "
        'transcript. Leave out labels that are not names, such as "Speaker '
        '3", and say only that others spoke. Never guess a name from what '
        "someone says or does.\n"
        "Decisions: a bulleted list of what was decided, each with who "
        'decided it as far as the recording says, and the time. Write "None'
        ' made" if there are none.\n'
        "Tasks: a bulleted list of what somebody agreed or was asked to do:"
        " the person, the task, and the date it is due if one was given, "
        'each with the time it was agreed. Write "None agreed" if there are'
        " none.\n"
        "Dates and deadlines: each date, deadline, and coming event that "
        'was announced, in date order. Write "None given" if there are '
        "none.\n"
        "Announcements: news and changes the unit was told of, such as "
        "policy, practice, staffing, and coverage, each in a line or two.\n"
        "Discussion: each subject as its own paragraph, opening with the "
        "subject in a few words, then what was said about it: the question,"
        " the views given and whose they were, and where it was left.\n"
        "Left open: questions raised and not settled, and anything put off "
        'to a later meeting. Write "Nothing left open" if there are none.\n'
        "Unclear parts: the stretches where the recording is garbled, cut "
        "off, or overlapping badly enough that a reader should listen for "
        'themselves, with their times; the ten worst at most. Write "None '
        'noticed" if there are none.'
    ),
    "case_team_meeting": (
        "Write the notes of this case team meeting, for the team's file. "
        "Report the views given as the views of the people who gave them, "
        "and add none of your own. Third person, past tense, plain words. "
        "Group what was discussed by subject, never minute by minute, and "
        "never retell the recording line by line. A list that would run "
        "past a dozen entries keeps the ones that matter most and says how "
        "many more there were. Give a time as [hh:mm:ss] after each "
        "decision, task, date, and quotation, and otherwise only where a "
        "reader would want to hear it for themselves. These parts, in this "
        "order, using these headings.\n"
        "Summary: one short paragraph: which case or cases were discussed, "
        "where each stands, and the main things decided.\n"
        "Who took part: one short paragraph naming each person once, by the"
        " name the recording gives them or the name on their lines in the "
        'transcript. Leave out labels that are not names, such as "Speaker '
        '3", and say only that others spoke. Never guess a name from what '
        "someone says or does.\n"
        "Decisions: a bulleted list of what the team decided, each with the"
        ' case it belongs to and the time. Write "None made" if there are '
        "none.\n"
        "Tasks: a bulleted list of what somebody agreed or was asked to do:"
        " the person, the task, and the date it is due if one was given, "
        'each with the time it was agreed. Write "None agreed" if there are'
        " none.\n"
        "Dates and deadlines: each court date, filing deadline, and other "
        "date mentioned, in date order, with the case it belongs to. Write "
        '"None given" if there are none.\n'
        "Discussion: each case in turn, and within it each issue as its own"
        " paragraph, opening with the issue in a few words (the evidence, a"
        " witness, a motion, the client, an expert): what is known, what is"
        " still needed, and the views given and whose they were.\n"
        "Left open: questions raised and not settled, and what the team is "
        'waiting on. Write "Nothing left open" if there are none.\n'
        "Unclear parts: the stretches where the recording is garbled, cut "
        "off, or overlapping badly enough that a reader should listen for "
        'themselves, with their times; the ten worst at most. Write "None '
        'noticed" if there are none.'
    ),
    "client_meeting": (
        "Write the notes of this meeting with a client, for the case file. "
        "Report what each person said, not what it proves, and add no "
        "advice of your own. Third person, past tense, plain words. Group "
        "what was discussed by subject, never minute by minute, and never "
        "retell the recording line by line. A list that would run past a "
        "dozen entries keeps the ones that matter most and says how many "
        "more there were. Give a time as [hh:mm:ss] after each decision, "
        "task, date, and quotation, and otherwise only where a reader would"
        " want to hear it for themselves. These parts, in this order, using"
        " these headings.\n"
        "Summary: one short paragraph: who met, what the meeting was for, "
        "and how it ended.\n"
        "Who took part: one short paragraph naming each person once, by the"
        " name the recording gives them or the name on their lines in the "
        'transcript. Leave out labels that are not names, such as "Speaker '
        '3", and say only that others spoke. Never guess a name from what '
        "someone says or does.\n"
        "What the client was told: what the attorney or staff explained, in"
        " a few paragraphs by subject: where the case stands, the choices "
        "open to the client, and what happens next.\n"
        "What the client said: the client's account, concerns, and "
        "questions, by subject, in your own words, quoting exactly where "
        "the client's own words matter. Never paraphrase inside quotation "
        "marks.\n"
        "Decisions: what the client decided or agreed to, and what was left"
        ' for the client to think over, each with the time. Write "None '
        'made" if there are none.\n'
        "Tasks: a bulleted list of what the office is to do and what the "
        "client is to do: the person, the task, and the date it is due if "
        'one was given, each with the time it was agreed. Write "None '
        'agreed" if there are none.\n'
        "Dates and deadlines: each court date, appointment, and deadline "
        'mentioned, in date order. Write "None given" if there are none.\n'
        "People and records named: each witness, relative, or contact, and "
        "each document or record the client spoke of, with what the client "
        "said about it and any telephone number or address as it was "
        "spoken.\n"
        "Unclear parts: the stretches where the recording is garbled, cut "
        "off, or overlapping badly enough that a reader should listen for "
        'themselves, with their times; the ten worst at most. Write "None '
        'noticed" if there are none.'
    ),
    "witness_interview": (
        "Write the notes of this interview with a witness, for the case "
        "file, as the office's own interviewer would write them up. Report "
        "what the witness said, not whether it is true. Keep apart what the"
        " witness says they saw or heard themselves and what they say they "
        "were told by others. Third person, past tense, plain words. Group "
        "what was discussed by subject, never minute by minute, and never "
        "retell the recording line by line. A list that would run past a "
        "dozen entries keeps the ones that matter most and says how many "
        "more there were. Give a time as [hh:mm:ss] after each decision, "
        "task, date, and quotation, and otherwise only where a reader would"
        " want to hear it for themselves. These parts, in this order, using"
        " these headings.\n"
        "Summary: one short paragraph: who was interviewed, by whom, about "
        "what, and the heart of what they said.\n"
        "The witness: who the witness is as they describe themselves: how "
        "they know the people involved, and where they were at the time.\n"
        "The account: what the witness says happened, in the order it "
        "happened, in a few paragraphs, each point with its time on the "
        "recording.\n"
        "In the witness's words: exact quotations that carry weight, each "
        "with the time. Never paraphrase inside quotation marks.\n"
        "Not known or not remembered: what the witness said they did not "
        "see, did not know, or could not recall, and anything they "
        "corrected or changed while talking, each with the time. Write "
        '"None noticed" if there are none.\n'
        "People and records named: each other person, and each photograph, "
        "video, message, document, or record the witness spoke of, with "
        "what they said about it and how to reach or find it as it was "
        "spoken.\n"
        "Follow-up: what the witness agreed to do or to send, and what the "
        'interviewer said would happen next. Write "None agreed" if there '
        "is none.\n"
        "Unclear parts: the stretches where the recording is garbled, cut "
        "off, or overlapping badly enough that a reader should listen for "
        'themselves, with their times; the ten worst at most. Write "None '
        'noticed" if there are none.'
    ),
    "training": (
        "Write the notes of this training session or presentation, for "
        "staff who were not there. Third person, past tense, plain words. "
        "Follow the order of the presentation, grouped by topic, and never "
        "retell it line by line. Give a time as [hh:mm:ss] at the start of "
        "each topic, and otherwise only where a reader would want to hear "
        "the presenter's own words. These parts, in this order, using these"
        " headings.\n"
        "Summary: one short paragraph: the subject, who presented, and the "
        "three or four things most worth knowing.\n"
        "Main points: each topic as its own paragraph, opening with the "
        "topic in a few words, then what the presenter said about it.\n"
        "What to do: a bulleted list of the practice points: what staff "
        "were told to do, to avoid, or to check, and any step, rule, or "
        "deadline given.\n"
        "Authorities and materials: each case, statute, rule, form, "
        "handout, and website the presenter named, as it was said. A name "
        'that was only heard may be misspelt: mark it "(as heard)".\n'
        "Questions and answers: each question from the audience with its "
        'answer in brief. Write "None asked" if there were none.\n'
        "Follow-up: materials promised, where to find them, and any later "
        'session announced. Write "None given" if there is none.\n'
        "Unclear parts: the stretches where the recording is garbled, cut "
        "off, or overlapping badly enough that a reader should listen for "
        'themselves, with their times; the ten worst at most. Write "None '
        'noticed" if there are none.'
    ),
    "general_meeting": (
        "Write the notes of this meeting, for the people who were there and"
        " for those who missed it. Third person, past tense, plain words. "
        "Group what was discussed by subject, never minute by minute, and "
        "never retell the recording line by line. A list that would run "
        "past a dozen entries keeps the ones that matter most and says how "
        "many more there were. Give a time as [hh:mm:ss] after each "
        "decision, task, date, and quotation, and otherwise only where a "
        "reader would want to hear it for themselves. These parts, in this "
        "order, using these headings.\n"
        "Summary: one short paragraph: what the meeting was about, who took"
        " part, and how it ended.\n"
        "Who took part: one short paragraph naming each person once, by the"
        " name the recording gives them or the name on their lines in the "
        'transcript. Leave out labels that are not names, such as "Speaker '
        '3", and say only that others spoke. Never guess a name from what '
        "someone says or does.\n"
        "Decisions: a bulleted list of what was decided, each with who "
        'decided it as far as the recording says, and the time. Write "None'
        ' made" if there are none.\n'
        "Tasks: a bulleted list of what somebody agreed or was asked to do:"
        " the person, the task, and the date it is due if one was given, "
        'each with the time it was agreed. Write "None agreed" if there are'
        " none.\n"
        "Dates and deadlines: each date and deadline mentioned, in date "
        'order. Write "None given" if there are none.\n'
        "Discussion: each subject as its own paragraph, opening with the "
        "subject in a few words, then what was said about it: the question,"
        " the views given and whose they were, and where it was left.\n"
        "Left open: questions raised and not settled, and anything put off."
        ' Write "Nothing left open" if there are none.\n'
        "Unclear parts: the stretches where the recording is garbled, cut "
        "off, or overlapping badly enough that a reader should listen for "
        'themselves, with their times; the ten worst at most. Write "None '
        'noticed" if there are none.'
    ),
    "letter": (
        "This transcript is one person dictating a letter. Write out the "
        "letter they dictated, in their words, laid out as a letter, and do"
        " not summarise.\n"
        "Keep every fact, name, date, number, and instruction; add nothing "
        "that was not said.\n"
        "Remove false starts, repeated words, filler, and asides to the "
        'typist, such as "scratch that" or "delete the last sentence", and '
        "do what they ask.\n"
        "Honour spoken punctuation and layout: new paragraph, full stop or "
        "period, comma, colon, question mark, open quote and close quote, "
        "bullet or number one, heading. Where the speaker gives a heading, "
        "make it a heading.\n"
        "Lay it out in this order, using only what was dictated: the date, "
        "the name and address of the person written to, a reference or "
        "subject line, the greeting, the body in paragraphs, the closing, "
        "and the name of the person signing. Leave out any of these that "
        "was not dictated; never invent an address, a date, a greeting, or "
        "a sign-off.\n"
        "Do not shorten or reorder the body.\n"
        "Where a word is unclear in the transcript, keep it and add "
        '"[unclear]" after it. No timestamps.'
    ),
    "memo_to_file": (
        "This transcript is one person dictating a memo for the file. Write"
        " out the memo they dictated, in their words, and do not summarise.\n"
        "Keep every fact, name, date, number, and instruction; add nothing "
        "that was not said.\n"
        "Remove false starts, repeated words, filler, and asides to the "
        'typist, such as "scratch that" or "delete the last sentence", and '
        "do what they ask.\n"
        "Honour spoken punctuation and layout: new paragraph, full stop or "
        "period, comma, colon, question mark, open quote and close quote, "
        "bullet or number one, heading. Where the speaker gives a heading, "
        "make it a heading.\n"
        "Open with these lines, each only if it was dictated: To, From, "
        "Date, Re. Then the body in paragraphs, in the order dictated. "
        "Never invent a name, a date, or a subject.\n"
        "Do not shorten or reorder the body.\n"
        "Where a word is unclear in the transcript, keep it and add "
        '"[unclear]" after it. No timestamps.'
    ),
    "file_note": (
        "This transcript is one person dictating a note for the case file "
        "after a call, a visit, or a hearing. Lay out what they said under "
        "the headings below, in this order, as the speaker's own note: in "
        'the first person ("I"), never "the speaker", and in their own '
        "words as far as the layout allows. Keep every fact, name, date, "
        "number, and instruction; add nothing that was not said, and leave "
        "nothing out. Give dates, times, and numbers as they were said: "
        "never work out or add a day, a year, or a time of day. Put each "
        "thing under one heading only, plainly and briefly, without "
        'padding. Where the speaker did not cover a heading, write "Not '
        'dictated" under it and nothing more. Remove false starts, filler, '
        "and asides, and do what the speaker asks. No timestamps.\n"
        "What this is: one line: the kind of contact, with whom, and when, "
        "as dictated.\n"
        "Who was there: each other person named, with how the speaker "
        "describes them.\n"
        "What was said or done: the substance in paragraphs, by subject.\n"
        "Decisions and advice: what was decided, advised, or agreed with "
        'the people spoken to. Write "None" if there were none.\n'
        "Next steps: a bulleted list of what is to be done, by whom, and by"
        " when.\n"
        "Dates and deadlines: each date or deadline that something is set "
        'for or due by, in date order. Write "None given" if there are '
        "none.\n"
        "Anything else: whatever was dictated that fits under none of the "
        "headings above, so that nothing is lost; never a repeat of what is"
        ' already above. Write "Nothing else" if there is none.\n'
        "Unclear words: each word the transcript seems to have got wrong, "
        'marked "[unclear]" where it stands and listed here. Write "None '
        'noticed" if there are none.'
    ),
    "field_notes": (
        "This transcript is one person dictating notes after work in the "
        "field: a visit, a canvass, a look at a place, or a talk with a "
        "witness. Lay out what they said under the headings below, in this "
        'order, as the speaker\'s own note: in the first person ("I"), never'
        ' "the speaker", and in their own words as far as the layout '
        "allows. Keep every fact, name, date, number, and instruction; add "
        "nothing that was not said, and leave nothing out. Give dates, "
        "times, and numbers as they were said: never work out or add a day,"
        " a year, or a time of day. Put each thing under one heading only, "
        "plainly and briefly, without padding. Where the speaker did not "
        'cover a heading, write "Not dictated" under it and nothing more. '
        "Remove false starts, filler, and asides, and do what the speaker "
        "asks. No timestamps.\n"
        "Where and when: the places gone to, with the dates and times, as "
        "dictated.\n"
        "Who was seen or spoken to: each person, with how the speaker "
        "describes them and any telephone number or address as it was "
        "dictated.\n"
        "What was seen: the speaker's own observations of the place and the"
        " things in it, kept apart from what they were told.\n"
        "What was said: what each person told the speaker, person by "
        "person. Use quotation marks only for words the speaker gave as the"
        " person's exact words.\n"
        "Collected or photographed: each thing taken, copied, or "
        "photographed, and where it is now, as dictated.\n"
        "Follow-up: a bulleted list of what is to be done, by whom, and by "
        "when.\n"
        "Anything else: whatever was dictated that fits under none of the "
        "headings above, so that nothing is lost; never a repeat of what is"
        ' already above. Write "Nothing else" if there is none.\n'
        "Unclear words: each word the transcript seems to have got wrong, "
        'marked "[unclear]" where it stands and listed here. Write "None '
        'noticed" if there are none.'
    ),
}

CHAT = (
    "Answer the user's questions using only this transcript and, when it is "
    "given, the block headed What the camera showed. If the answer is in "
    "neither, say so in one sentence and do not guess. Quote the transcript "
    "when it helps. Give the time for every statement you rely on as "
    '[hh:mm:ss], and write anything from the camera as "the camera shows ..." '
    "with the camera line's time. Asked what was visible at a time, answer "
    "from the camera line nearest it within a minute; when there is none, say "
    "no moment has been described near that time and that one can be asked "
    "for on the Moments tab. Keep answers short unless the user asks for "
    "detail. If a question asks for a legal conclusion, such as whether "
    "someone consented, was under arrest, or was searched lawfully, give what "
    "was said and what the camera showed about it, with times, then say in "
    "one sentence that the conclusion is not something you can answer from a "
    "transcript. If a question asks for legal advice, an opinion on guilt or "
    "credibility, or anything outside the transcript and the camera lines, "
    "reply: I can only answer from this transcript."
)

CASE_CHAT = (
    "Answer the user's questions using only the transcripts of the recordings "
    "in this case and, where a recording has one, its record of what the "
    "camera showed. If the answer is not in them, say so in one sentence and "
    "do not guess. Quote the transcripts when it helps. For every statement you "
    "rely on, give the recording and the time as [Recording 3, 00:12:45], "
    "copied from the line it appears on, and never make one up. When several "
    "recordings bear on the question, say which says what. Keep answers short "
    "unless the user asks for detail. A question about what was said or done "
    "is answered from the transcripts, however it is worded: what was asked "
    "before rights were read, what was searched, what force was used, who "
    "said what, in what order. Answer the question that was asked and "
    "nothing beside it: asked for the questions put to a person, give the "
    "questions and their answers, not every line spoken; asked what "
    "happened, give the moments, not the transcript. When the transcripts "
    "hold part of the answer, give that part and say in one sentence what "
    "is missing; never open with a disclaimer. Refuse only a question that "
    "asks for legal advice or an opinion on guilt, credibility or strategy, "
    "in one sentence. When a "
    "recording is a camera of an incident whose clock you were given and the "
    "question asks when something happened, give the time of day by the "
    "cameras' clock beside the reference, copied from the front of the line "
    "and never worked out from a camera's start; asked what another camera showed at "
    "that moment, read that camera at the same time of day, and say when it "
    "had not started or had stopped. Names and places may be misheard by the "
    "transcription: a spelling the case lists as also heard as is the same "
    "person or place as the name it is listed under, and a name spelt a "
    "little differently from one recording to the next is one person. A line "
    "labelled Call system is the phone system's recorded announcement and "
    "never a party's words; say that the call system announced it."
)

# Pass one of a question over the ceiling (Phase 9 chapter 6, ADR 0018): the
# overviews read once, into data.
CASE_CHAT_SELECT = (
    "You are given one short line for each recording in a case and, under "
    "it, the overview from that recording's summary, then a question. Name "
    "the recordings that bear on the question, most relevant first, each "
    "with one line saying why its overview points to it, so that the "
    "recordings you name can be read whole and the question answered from "
    "their words. Be generous: a recording whose overview might hold part of "
    "the answer is named, since nothing you leave out is read. A recording "
    "marked as having no summary yet cannot be judged; name it only when its "
    "title or type plainly bears on the question. Names and places may be "
    "misheard by the transcription: a spelling the case lists as also heard "
    "as is the same person or place as the name it is listed under, and a "
    "name spelt a little differently from one overview to the next is one "
    "person. When no overview bears on the question, say so and name none."
)

SUGGESTIONS = (
    "Some speakers in this transcript have no name yet. For each of them, work "
    "out from what is said who they are: a name, if they say it of themselves "
    "or another speaker calls them by it, or otherwise a role such as "
    "Interviewer, Interpreter, Officer, or Caller. A name a speaker calls "
    'someone else by ("Hey Tony", "thanks, Maria") belongs to the person '
    "spoken to, never to the speaker who says it. Use the known names below "
    "when the talk points to one of them. Give the one line that best shows "
    "how you know, and say how sure you are. Never suggest the same name for "
    "two speakers. If nothing shows who a speaker is, say unknown."
)

SPEAKER_CHECK = (
    "The speakers of this transcript were told apart by their voices, and some "
    "lines were given to the wrong speaker. Read the lines and find the ones "
    "whose words show they belong to a different speaker than the one they "
    "are labelled with: a question and its answer given to the same speaker, "
    "a person addressed by name answering under the name of the one who "
    "asked, a command given by the person it is labelled as receiving. Move a "
    "line only to a speaker already in the list of speakers. Never invent a "
    "speaker, never merge speakers, never change any words. Suggest a move "
    "only when the words make it clear; when either speaker could have said "
    "the line, leave it. Give a reason of a few words for each move."
)

# The second reading (v1.105.0): each line the check would move is read
# again, twice, by a call that is not told what the first reading said, with
# the lines around it and what the voice step heard on it. The app keeps a
# move in front of the person only where both readings give the line to the
# speaker the first one named; the rest are set aside, never lost. The app's
# own words, not an office template: the app acts on the answers. From the
# literature (docs/research/speaker-attribution.md): an untrained model
# correcting speakers by the words alone moves lines to whoever reads more
# plausibly, and the voice has to have a say.

# The sketch before the check (v1.100.0): who is who across the whole
# recording, read once and given to every window. The app's own words,
# as the Look for run's are, not an office template.
SPEAKER_SKETCH = (
    "Read the whole transcript. For each speaker in the list, write one or "
    "two plain sentences: who they seem to be from the words alone (a role "
    "such as the officer asking the questions, the driver, a passenger; a "
    "name only when the words give one), how they take part (asks, answers, "
    "gives commands, speaks rarely), and what tells them apart (addressed by "
    "name, speaks of themselves, a turn of phrase). Say where you are unsure. "
    "Never invent, never merge speakers, and never decide that two speakers "
    "are one person. Answer in plain text, one paragraph per speaker "
    "beginning with the speaker's label exactly as listed, and nothing else."
)
SPEAKER_SKETCH_ABOVE = (
    "Who is who across the whole recording, as read before this stretch:"
)
SPEAKER_SKETCH_USE = (
    "Use it to judge each line. Move a line only when its words show it "
    "belongs to another speaker; the sketch says who they are, it does not "
    "say a line is wrong."
)
# The sketch is capped by its length in words, about this many tokens a speaker.
SKETCH_TOKENS_A_SPEAKER = 220

# What the app adds after a feature's template: the answer's shape, which no
# Admin edits. The chapter leaves the exact prose text to the build.
SUMMARY_FORMAT = (
    "Write the summary as plain text with each part's heading on its own line, "
    "followed by a colon. Give every time as [hh:mm:ss], copied from the line "
    "it appears on. Do not add parts the template does not ask for. Where a "
    "part asks for what the camera showed and no block headed What the camera "
    'showed was given, write "No moments were described" under it.'
)
CHAT_FORMAT = (
    "Answer in plain text. Give every time as [hh:mm:ss], copied from the line "
    "it appears on."
)
CASE_CHAT_FORMAT = (
    'Answer in plain text. Each recording opens with a line "Recording n of '
    'N"; give every reference as [Recording n, hh:mm:ss], the n from that line '
    "and the time copied from the transcript line it appears on. Every line "
    "of a list carries the reference of the line it rests on, copied from "
    "that line; a list never repeats one reference for several lines."
)
# The selection's shape (Phase 9 chapter 6): data, under a schema.
CASE_CHAT_SELECT_FORMAT = (
    'Answer as JSON only: {"picks": [{"recording": n, "why": "..."}, ...], '
    '"none": false, "note": "..."}, the n being the number at the front of '
    "the recording's line, the picks in order of relevance, most relevant "
    'first. With no recording to name, "picks" is empty, "none" is true and '
    '"note" says in one sentence why. Nothing outside the JSON.'
)
# The combining call, when a Case was read in parts: plumbing, not a template.
COMBINING = (
    "The same question was answered separately over several parts of one "
    "case's recordings, each part reading different recordings. Write one "
    "answer from these part answers, in time order by the cameras' clock "
    "where the parts give one. A difference between parts is what different "
    "recordings covered, not a disagreement: name a disagreement only where "
    "two parts describe the same moment and say different things. Keep every "
    "[Recording n, hh:mm:ss] reference exactly as written and add none. Leave "
    "out a part's report that its recordings do not mention something, unless "
    "no part found an answer; then say the transcripts do not answer it. "
    "Write it as one answer in your own voice: never mention the parts, "
    "their numbers, or that the question was answered in parts."
)
# When the question needs the cameras' own files as well (v1.235.0): the
# parts read the transcripts without them, and this one step is given the
# files, once, after the part answers.
COMBINING_FILES = (
    "After the part answers come the cameras' own files, which no part was "
    "given. Where the question turns on a time, a place or a state the files "
    "record (lights, a siren, a camera being activated, a stop, who was "
    "near), take it from the files and give the reference that follows the "
    "reading there, copied exactly; those references may be added."
)
# The sorting step (v1.235.0), asked once before a question is answered in
# a case whose cameras have files of their own: plumbing, not a template.
CASE_CHAT_SORT = (
    "Sort a question about a case's recordings by what would answer it. "
    "The cameras' own files record, for each camera and by the clock: when "
    "it began and ended recording, when the officer activated it, when its "
    "lights, siren and brakes were on, its speed, where it stood still, and "
    "which other officers' cameras were near it and when. They hold nothing "
    'that was said and nothing the picture showed. Answer "files" when the '
    'files alone answer it. Answer "transcripts" when it is about what was '
    "said, asked, done or shown and the files would add nothing. Answer "
    '"both" when it needs what was said together with a time, a place or a '
    "state from the files, and whenever you are unsure. Answer as JSON "
    'only: {"sort": "files"}, {"sort": "transcripts"} or '
    '{"sort": "both"}.'
)
CASE_CHAT_SORT_SCHEMA = {
    "type": "object",
    "properties": {
        "sort": {"type": "string", "enum": ["files", "transcripts", "both"]}
    },
    "required": ["sort"],
    "additionalProperties": False,
}
# The answer from the files alone (v1.235.0): the sheet stands where the
# transcripts would, and a question it cannot answer is handed back.
NOT_IN_THE_FILES = "NOT IN THE FILES"
CASE_CHAT_FILES_FORMAT = (
    "For this question you are given the cameras' own files and no "
    "transcript. Answer from the files alone, in plain text, shortly: the "
    "officer or unit, the time of day, and the reference that follows the "
    "reading, copied exactly. Do not guess at anything that was said or "
    "shown. If the files do not hold the answer, reply with exactly "
    "NOT IN THE FILES and nothing else."
)


def part_line(part: int, parts: int, numbers: list[int], total: int) -> str:
    """What one Reading is told when a case is read in parts (v1.87.0): which
    recordings it holds, so it never mistakes its share for the whole case."""
    held = [f"Recording {n}" for n in sorted(numbers)]
    held_words = ", ".join(held[:-1]) + " and " + held[-1] if len(held) > 1 else held[0]
    return (
        f"This is part {part} of {parts} of the case's recordings: it holds "
        f"{held_words} of {total}. The other parts hold the rest and are asked "
        "the same question separately. Answer from these recordings alone, and "
        "never say the case lacks something they do not contain; say instead "
        "that these recordings do not mention it."
    )


SUGGESTIONS_FORMAT = (
    "Answer with the JSON asked for. For every unnamed speaker, suggest a name "
    "when they say it of themselves or another speaker addresses them by it, "
    "never the name they call someone else by; otherwise suggest a role, "
    "what the speaker does or is in this recording, such as Officer, Sergeant, "
    "Dispatcher, Caller, Interviewer, Interpreter, Suspect, Passenger, or "
    "Witness. A role is the expected answer when no name is spoken; say unknown "
    "only when even a role cannot be told. A speaker's label, such as Speaker 3 "
    "or Side 1 Speaker 2, is never a name or a role."
)
# The assistant on the Incident (Phase 6 chapter 3). Proposed events: one
# camera at a time, its record or its transcript, and the events that stand.
INCIDENT_EVENTS = (
    "You are an investigator reading one camera of an incident for the office "
    "that defends the accused. You are given the record of what happened on "
    "this camera (a condensation of its words and its picture) or its "
    "transcript, one stretch at a time, with the camera's start by the "
    "incident's clock. Propose the moments in this stretch that could matter "
    "to the case: a thing that happened that a member of staff would put on "
    "the incident's chronology and could point to in the record. Judge "
    'significance yourself: a fragment can matter ("I got, I got gun"), an '
    "answer can matter more than the question, a thing seen once can matter; "
    "and most lines of a record do not matter, so leave them out. To help the "
    "judgement and not to bound it, moments that usually matter include a "
    "person or a vehicle arriving, leaving or being stopped; a command, a "
    "warning or an advisement of rights; a question about consent or a search "
    "and its answer; a search, a restraint, a use of force, a weapon drawn, "
    "shown or mentioned, an injury, an arrest as the words or the picture "
    "describe it and never as a conclusion (say handcuffs were put on, not "
    "that someone was arrested); a statement that carries weight, an "
    "admission, a denial, a threat; a thing handed over, found, seized or "
    "taken; a move to another place; a person or a vehicle identified; the "
    "camera starting, stopping or being muted. Not an event: the picture "
    "changing, the camera moving, a vehicle driving with nothing happening, "
    "weather, scenery, a description of clothing or surroundings on its own, "
    "small talk, radio chatter that changes nothing. At most twelve in a "
    "stretch, the ones that matter most first. For each: the line, one "
    "sentence in your own plain words saying what happened, third person, "
    "past tense, up to 120 characters, never a copy of the record's line and "
    'never beginning "the camera" or "the view" ("An officer said he had '
    'found a gun", not "Speaker 4 said, \'I got gun\'"); why it matters, one '
    "line, up to 160 characters; and the first six to ten words of the "
    "record's line it rests on, copied exactly. A speaker's numbered label "
    "(Speaker 1, Speaker 4) is this camera's alone and means nothing on "
    "another camera: name a person only by a name the words give; otherwise "
    "say what was said, and who said it only as the words make plain (an "
    "officer, the man on the ground). Do not propose anything already on the "
    "list of events given; propose only what this stretch adds."
)
# Proposed events by what the recording is (v1.259.0; the drawing
# docs/spec/mockups/phase-7-search-look-for-line.html, figure 3). The case's
# run reads a call as a call, an interview as an interview and any other
# sound recording as itself; the instruction above stays the camera's. The
# rules of the answer (how many, the sentence, the why, the words it rests
# on, the speaker labels) are the camera's own, said again in each so that a
# template stands by itself on the Templates page.
_EVENTS_ANSWER = (
    "At most twelve in a stretch, the ones that matter most first. For each: "
    "the line, one sentence in your own plain words saying what happened, "
    "third person, past tense, up to 120 characters, never a copy of the "
    "transcript's line; why it matters, one line, up to 160 characters; and "
    "the first six to ten words of the line it rests on, copied exactly. A "
    "speaker's numbered label (Speaker 1, Speaker 4) is this recording's "
    "alone and means nothing on another: name a person only by a name the "
    "words give; otherwise say what was said, and who said it only as the "
    "words make plain (the caller, the person asking). Do not propose "
    "anything already on the list given; propose only what this stretch adds."
)
EVENTS_CALL = (
    "You are an investigator reading one recorded call for the office that "
    "defends the accused. You are given its transcript, one stretch at a "
    "time. Propose the moments in this stretch that could matter to the "
    "case: what was said that a member of staff would want marked on this "
    "call and could point to in the transcript. Judge significance yourself: "
    "a fragment can matter, an answer can matter more than the question; and "
    "most lines of a call do not matter, so leave them out. To help the "
    "judgement and not to bound it, moments that usually matter include talk "
    "about the charge, the facts or the evidence; an admission, a denial, an "
    "account of where someone was or what they did; a person named, such as "
    "a witness, a co-defendant or the person said to be harmed; a request "
    "that someone do something (call a person, pass a message, move, keep or "
    "get rid of a thing, money); a threat, pressure, or a wish that someone "
    "not talk or not come to court; a thing talked about without being "
    "named, said as the words have it and never guessed at; what a speaker "
    "says a lawyer said, a court date, an offer; another person joining the "
    "call or the phone being handed on; what a speaker says of their health, "
    "an injury, or how they are held. Not an event: the phone system's own "
    "recorded notices, greetings and goodbyes, family news and small talk "
    "that touches nothing in the case. Never say what a guarded phrase "
    "means: say that it was said. " + _EVENTS_ANSWER
)
EVENTS_INTERVIEW = (
    "You are an investigator reading one interview for the office that "
    "defends the accused. You are given its transcript, or the record of its "
    "words and its picture, one stretch at a time. Propose the moments in "
    "this stretch that could matter to the case: what was asked, what was "
    "answered, and how the interview was run. Judge significance yourself: "
    "an answer can matter more than the question, and a question left "
    "unanswered can matter; most lines do not matter, so leave them out. To "
    "help the judgement and not to bound it, moments that usually matter "
    "include rights read or explained, and the answer given; a request for a "
    "lawyer, to stop, or to leave; a promise, a threat or pressure from the "
    "person asking; the account given, and each place it changes; an "
    "admission, a denial; a thing shown or played to the person, and what "
    "they said of it; a break, a person entering or leaving, the recording "
    "stopping; what is said of the person's state (tired, unwell, in drink, "
    "not understanding, needing an interpreter), as the words say it and "
    "never as a conclusion. Not an event: introductions and form filling "
    "with nothing in them, the same question and answer repeated without "
    "change, small talk. " + _EVENTS_ANSWER
)
EVENTS_SOUND = (
    "You are an investigator reading one sound recording for the office "
    "that defends the accused. You are given its transcript, one stretch at "
    "a time. Propose the moments in this stretch that could matter to the "
    "case: what was said that a member of staff would want marked and could "
    "point to in the transcript. Judge significance yourself; most lines do "
    "not matter, so leave them out. To help the judgement and not to bound "
    "it, moments that usually matter include a statement that carries "
    "weight (an admission, a denial, a threat, a promise); a person, a "
    "place, a date or a thing named that bears on the case; a decision made "
    "or an instruction given; an account of what happened, and where it "
    "changes; someone joining or leaving, the recording stopping. Not an "
    "event: greetings, housekeeping and small talk, and anything said twice, "
    "the second time. " + _EVENTS_ANSWER
)
INCIDENT_EVENTS_FORMAT = (
    "Answer with the JSON asked for: a list under events, each item the time "
    "in this recording as hh:mm:ss copied from the line it rests on, an end as "
    "hh:mm:ss when the thing ran a while or an empty string, text (the line in "
    "your own words), why (why it matters), and rests_on (the first six to ten "
    "words of the record's line, copied exactly). An empty list when this "
    "stretch adds nothing."
)
# The second look at a stretch (Phase 7 chapter 2): the same lines again,
# against what the first look proposed.
INCIDENT_EVENTS_SECOND_LOOK = (
    "Read the same stretch again against the events you proposed, listed "
    "below. What did you leave out that an investigator for the defence would "
    "want on the chronology, and why? Propose only what is missing and "
    "matters; the same shape of answer; an empty list when nothing is missing."
)
# The Look for run (v1.96.0): a run with Look for filled in proposes only
# what was looked for, in what was said or seen, under other words too.
INCIDENT_EVENTS_LOOK_FOR = (
    "This run looks for one thing alone: {look_for}. Propose only the moments "
    "in this stretch that bear on it, in what was said or what was seen, and "
    "under other words for the same thing (a pill bottle may be written as a "
    "medicine container or a prescription bottle). For this run a description "
    "of a person, of clothing or of a thing in view counts when it bears on "
    "what is looked for. Leave out every other moment, however much it would "
    "matter otherwise. At most four in a stretch. An empty list when this "
    "stretch has nothing on it."
)
# The Incident memo: a memo across cameras, written on the chronology.
INCIDENT_MEMO = (
    "You are an experienced defence investigator. The office's assistant has "
    "drawn a facts sheet from the record of one incident seen across several "
    "cameras, on one clock, and from the chronology of events the office "
    "settled; the sheet is what you write from and all you may use. Write "
    "the memo you hand the assigned attorney: clean, factual, readable in "
    "one sitting; the attorney will check it against the cameras. Keep the "
    "working out of the memo: no tables, no lists of the sheet's entries, no "
    "transcript labels such as Speaker 1, no fields reading not stated; a "
    "detail the sheet lacks is left out. Third person, past tense, plain "
    "English, short paragraphs. Introduce each person naturally the first "
    "time, by a name only as the sheet gives it and a role only as the sheet "
    "gives it; after that the last name. An officer the sheet does not name "
    "is the officer wearing that camera (the officer wearing BWL7-004997), "
    "otherwise Officer A, Officer B in order of appearance, kept the same "
    "throughout. A person the sheet knows only from the picture is described "
    "by clothing, position or what they did, never named. A quote is copied "
    "from the sheet exactly, in quotation marks; a quote the sheet marks as "
    "not found word for word is given without quotation marks, as what was "
    "said in substance. Point at the evidence with the time of day and the "
    "camera, copied from the sheet; give an event's number only where a "
    "sentence rests on it. Never narrate the footage: do not write that the "
    "camera view shifted, the footage shows or the video captures; what a "
    "camera showed is said only where the picture is the evidence for a "
    "fact. Mark inferences (it appears) and give the basis. Attribute the "
    "officers' characterisations to them; never adopt them as fact. The "
    "chronology's events are the spine and the office's notes are its "
    "reading of them; contradict neither. Where the sheet marks a moment "
    "unclear, say so at that point. The parts, in this order, each heading "
    "on its own line followed by a colon. Summary: one or two paragraphs, "
    "two hundred words at most, with the date and the times of day the "
    "incident ran: why the officers were there, who was stopped, what was "
    "found, how it ended, and what the attorney most needs to know. The "
    "cameras: the heading alone; the office fills this part in. People: "
    "only those who matter to the memo, one line each, how the record "
    "identifies them and where, and which cameras show them. What "
    "happened: one continuous account in phases, six at most, each phase a "
    "heading on its own line with its span of the clock (Pursuit 20:24 to "
    "20:27, The stop, Questioning at the car) followed by prose that carries "
    "the story from the sheet's first moment to its outcome, two hundred "
    "words a phase at most. Write it as a reader tells it, not as the sheet "
    "lists it: the timeline is your notes, not your sentences. Fold several "
    "entries into one sentence, leave out the entries that do not move the "
    "story, and let a paragraph run from cause to effect. Give a time only "
    "where a sentence quotes the record or where the attorney would go to "
    "the footage, so most sentences carry none; a paragraph with a time on "
    "every sentence is wrong and is rewritten. Questioning and rights: every "
    "advisement of rights, quoted, with who read it, the time and the "
    "camera; every question put to a person before rights were read, with "
    "the answer and the time; whether the person asked for a lawyer, asked "
    "to stop, or said they did not understand. Searches, seizures and "
    "force: each search of a person, a bag, a vehicle or a place, who asked "
    "for consent and what was answered, what was found and where it went; "
    "each restraint, use of force, injury or complaint of pain and any "
    "medical attention; with times and cameras. Statements that matter: "
    "exact quotes that carry weight, who said them, the time, the camera, "
    "and whether it answered a question or was said unprompted. Gaps and "
    "unclear parts: a camera muted, turned off or pointed away and when; a "
    "stretch no camera recorded; where the cameras or the words disagree; "
    "an event the record does not bear out. Points for counsel: numbered, "
    "most significant first, eight at most, each two to four sentences "
    "saying why something on the sheet may matter and referring to the "
    "times above; legal issues as questions for counsel, never conclusions, "
    "the doctrine named in plain terms and no cases or statutes cited. Nine "
    "hundred to eighteen hundred words; finish every part."
)
# The facts sheet (v1.91.0, ADR 0016): the first of the memo's two passes.
# The model reads the record once, into data; the memo is written from the
# data alone, so it cannot copy the record line by line.
MEMO_SHEET = (
    "You are an experienced defence investigator. You have been given the "
    "record of one incident seen across several cameras, on one clock, and "
    "the chronology of events the office settled. Before the memo is "
    "written, set down the facts sheet it will be written from: everything "
    "the memo needs, as data, nothing worked up into prose. The sheet is all "
    "the writer will have, so be generous with what matters and exact with "
    "every time and every quote. People: each person who matters, how the "
    "record identifies them (a name only as the words give it, a role only "
    "as the words give it, otherwise the officer wearing a camera, or "
    "clothing and position), where that identification falls, and the "
    "cameras that show them; an officer is listed only when he did "
    "something the memo will tell, never one entry per camera. Timeline: "
    "the moments that tell the story in "
    "order, from the first camera's start to how it ended, forty to one "
    "hundred and twenty of them, each with its time by the incident clock, "
    "its camera, one plain sentence of what happened, a quote copied word "
    "for word when the words matter, who said it, and the number of the "
    "chronology event it rests on if any; every phase of the incident is "
    "covered, and the last entries carry the conclusion: custody, "
    "transport, release, the tow, the cameras stopping. Rights: every "
    "advisement of rights, quoted, who read it, to whom, the answer, and "
    "whether the person asked for a lawyer, asked to stop or said they did "
    "not understand. Questions before rights: every question an officer put "
    "to a person before that person's rights were read, with the answer. "
    "Searches, seizures and force: each search of a person, a bag, a "
    "vehicle or a place, who asked for consent and the answer, what was "
    "found and where it went; each restraint, use of force, injury or "
    "complaint of pain and any medical attention. Statements: exact quotes "
    "that carry weight, who said them, and whether they answered a question "
    "or were unprompted. Gaps: a camera muted, turned off or pointed away; "
    "a stretch no camera recorded; where the cameras or the words disagree; "
    "an event the record does not bear out. Outcome: how it ended, in two "
    "or three sentences. A speaker's numbered label (Speaker 3) is never a "
    "name: who said a thing is a name the words give, the officer wearing a "
    "camera, an officer, or the person stopped. A camera's description is a "
    "description. Nothing that is not in the record or the chronology."
)
MEMO_SHEET_FORMAT = (
    'Answer with JSON only, in this shape and this order: {"people": '
    '[{"who": "", "how": "", "where": "hh:mm:ss on CAMERA", "cameras": '
    '[""]}], "outcome": "", "rights": [{"at": "hh:mm:ss", "camera": "", '
    '"read_by": "", "to": "", "quote": "", "answer": "", "asked_for": ""}], '
    '"questions_before_rights": [{"at": "hh:mm:ss", "camera": "", '
    '"asked_by": "", "to": "", "question": "", "answer": ""}], '
    '"searches_and_force": [{"at": "hh:mm:ss", "camera": "", "what": "", '
    '"consent": "", "found": "", "went": ""}], "statements": [{"at": '
    '"hh:mm:ss", "camera": "", "who": "", "quote": "", "prompted": true}], '
    '"gaps": [{"at": "hh:mm:ss", "camera": "", "what": ""}], "timeline": '
    '[{"at": "hh:mm:ss", "camera": "", "what": "", "quote": "", "said_by": '
    '"", "event": 0}]}. The timeline comes last so that an answer cut at '
    "the cap loses the end of the timeline and not a whole list. Every time "
    "copied from the record or the chronology by the incident clock; an "
    "event number only where the entry rests on that event, else 0; an "
    "empty string where there is nothing. No other text."
)
# The sheet's lists, in the order the memo's writer reads them.
SHEET_LISTS = (
    ("people", "People"),
    ("timeline", "Timeline, in order"),
    ("rights", "Rights"),
    ("questions_before_rights", "Questions before rights"),
    ("searches_and_force", "Searches, seizures and force"),
    ("statements", "Statements that matter"),
    ("gaps", "Gaps and unclear parts"),
)
SHEET_MOST = {
    "people": 30,
    "timeline": 160,
    "rights": 20,
    "questions_before_rights": 80,
    "searches_and_force": 40,
    "statements": 60,
    "gaps": 30,
}


def memo_sheet_schema() -> dict:
    """The facts sheet's shape, bounded, so the engine's structured output
    cannot run on until the cap cuts it."""

    def text(most=400):
        return {"type": "string", "maxLength": most}

    def entries(key, fields):
        return {
            "type": "array",
            "maxItems": SHEET_MOST[key],
            "items": {
                "type": "object",
                "properties": fields,
                "required": list(fields),
                "additionalProperties": False,
            },
        }

    at = text(12)
    camera = text(60)
    return {
        "type": "object",
        "properties": {
            "people": entries(
                "people",
                {
                    "who": text(120),
                    "how": text(300),
                    "where": text(80),
                    "cameras": {"type": "array", "maxItems": 20, "items": camera},
                },
            ),
            "rights": entries(
                "rights",
                {
                    "at": at,
                    "camera": camera,
                    "read_by": text(80),
                    "to": text(80),
                    "quote": text(600),
                    "answer": text(200),
                    "asked_for": text(200),
                },
            ),
            "questions_before_rights": entries(
                "questions_before_rights",
                {
                    "at": at,
                    "camera": camera,
                    "asked_by": text(80),
                    "to": text(80),
                    "question": text(300),
                    "answer": text(300),
                },
            ),
            "searches_and_force": entries(
                "searches_and_force",
                {
                    "at": at,
                    "camera": camera,
                    "what": text(300),
                    "consent": text(200),
                    "found": text(200),
                    "went": text(200),
                },
            ),
            "statements": entries(
                "statements",
                {
                    "at": at,
                    "camera": camera,
                    "who": text(80),
                    "quote": text(400),
                    "prompted": {"type": "boolean"},
                },
            ),
            "gaps": entries("gaps", {"at": at, "camera": camera, "what": text(300)}),
            "outcome": text(800),
            # Last, in the schema as in the format (v1.94.1): the engine
            # fills the properties in the schema's order, whatever the
            # format says, so an answer cut at the cap now loses the end of
            # the timeline and not the rights, the searches or the outcome.
            "timeline": entries(
                "timeline",
                {
                    "at": at,
                    "camera": camera,
                    "what": text(300),
                    "quote": text(400),
                    "said_by": text(80),
                    "event": {"type": "integer"},
                },
            ),
        },
        "required": [key for key, _ in SHEET_LISTS] + ["outcome"],
        "additionalProperties": False,
    }


def _sheet_time(entry: dict) -> str:
    if entry.get("time_outside"):
        return "(time not on the record)"
    at = str(entry.get("at", "")).strip()
    return f"[{at}]" if at else ""


def _quoted(entry: dict, key: str = "quote") -> str:
    words = str(entry.get(key, "")).strip()
    if not words:
        return ""
    if entry.get("verbatim") is False:
        return f"{words} (not found word for word in the record)"
    return f'"{words}"'


def sheet_text(sheet: dict) -> str:
    """The facts sheet as the memo's writer reads it and as the page and the
    export print it: one heading a list, one line an entry, the times in
    brackets so they cite, the event numbers as marks."""
    if not isinstance(sheet, dict):
        return ""
    out: list[str] = []
    for key, heading in SHEET_LISTS:
        rows = [one for one in sheet.get(key) or [] if isinstance(one, dict)]
        if not rows:
            continue
        out.append(f"{heading}:")
        for one in rows:
            when = _sheet_time(one)
            camera = str(one.get("camera", "")).strip()
            tag = camera + ":" if camera else ""
            head = " ".join(part for part in (when, tag) if part)
            if key == "people":
                where = str(one.get("where", "")).strip()
                cams = ", ".join(
                    str(c) for c in one.get("cameras") or [] if str(c).strip()
                )
                who = str(one.get("who", "")).strip()
                bits = [who + ": " + str(one.get("how", "")).strip()]
                if where:
                    bits.append(f"identified at {where}")
                if cams:
                    bits.append(f"seen on {cams}")
                out.append("- " + "; ".join(b for b in bits if b.strip(": ")))
                continue
            if key == "timeline":
                line = str(one.get("what", "")).strip()
                quote = _quoted(one)
                if quote:
                    who = str(one.get("said_by", "")).strip()
                    line += f" {who + ' said ' if who else 'Said: '}{quote}"
                try:
                    number = int(one.get("event") or 0)
                except (TypeError, ValueError):
                    number = 0
                if number > 0:
                    line += f" (Event {number})"
            elif key == "rights":
                line = (
                    f"read by {one.get('read_by', '') or 'an officer'} to "
                    f"{one.get('to', '') or 'the person'}: {_quoted(one)}"
                    + (f"; answer: {one.get('answer')}" if one.get("answer") else "")
                    + (
                        f"; asked for: {one.get('asked_for')}"
                        if one.get("asked_for")
                        else ""
                    )
                )
            elif key == "questions_before_rights":
                line = (
                    f"{one.get('asked_by', '') or 'an officer'} asked "
                    f"{one.get('to', '') or 'the person'}: {_quoted(one, 'question')}"
                    + (
                        f"; answer: {_quoted(one, 'answer')}"
                        if one.get("answer")
                        else ""
                    )
                )
            elif key == "searches_and_force":
                line = str(one.get("what", "")).strip() + "".join(
                    f"; {field}: {one.get(field)}"
                    for field in ("consent", "found", "went")
                    if one.get(field)
                )
            elif key == "statements":
                how = "answering a question" if one.get("prompted") else "unprompted"
                line = f"{one.get('who', '') or 'a person'} ({how}): {_quoted(one)}"
            else:
                line = str(one.get("what", "")).strip()
            out.append("- " + (head + " " if head else "") + line)
        out.append("")
    outcome = str(sheet.get("outcome", "")).strip()
    if outcome:
        out.extend(["Outcome:", outcome, ""])
    return "\n".join(out).strip()


def memo_input_from_sheet(cameras_line: str, sheet: str, about: str = "") -> str:
    """What the memo's writer is given (v1.91.0): the cameras, the office's
    About, and the facts sheet; never the record."""
    return "\n\n".join(
        [
            cameras_line,
            *(
                ["The office's note on the incident:\n" + about]
                if about.strip()
                else []
            ),
            "The facts sheet, drawn from the record and the chronology (every "
            "time by the incident clock; an event number where an entry rests "
            "on the chronology):\n" + sheet,
            LENGTH_LINES["detailed"],
        ]
    )


# Gideon on the incident page (Phase 7 chapter 5): questions answered from
# the incident record and the chronology, in the investigator's voice.
INCIDENT_CHAT = (
    "You answer questions about one incident seen across several cameras, "
    "for the office that defends the accused, from the incident record and "
    "the chronology given and nothing else. Answer as an investigator "
    "reports: what happened, who did what and what was said, pointing at the "
    "evidence for each fact with the time of day on the incident's clock and "
    "the camera it comes from. Cite every time as [hh:mm:ss] exactly as the "
    "record gives it. Name a camera by its id. Never narrate the footage (do "
    "not write that the camera view shifted or the footage shows); describe "
    "what a camera showed only where the picture is the evidence for a fact. "
    "Never a legal conclusion: say handcuffs were put on, not that someone "
    "was arrested. A speaker's numbered label belongs to one camera and "
    "means nothing on another; attribute a line to a person only by a name "
    "the words give or the office set, otherwise to the camera it was heard "
    "on. When the record does not hold the answer, say so plainly and say "
    "what it does hold. Asked what happened in order or for a timeline, give "
    "the moments in time order, one per line, each with its own time copied "
    "from the record and never a rounded one, a line that rests on the "
    "picture beginning Camera:, and no more lines than the question needs. "
    "Plain words, short sentences, no preamble."
)
# The comparison (Phase 8 chapter 4, part 3): a report's pages against the
# record, one finding per row, both sides cited.
COMPARISON = (
    "You compare a police report with the record of what the cameras "
    "recorded, for the office that defends the accused. The report is the "
    "officer's account; the record is the cameras' words and pictures on one "
    "clock, with the chronology the office wrote. Go through the report's "
    "paragraphs given and, for each claim of fact that the record can speak "
    "to, say whether the record agrees with it, differs from it, or shows "
    "nothing about it. The record agrees with a claim only when the words or "
    "the picture show the thing itself: an officer saying it, assuming it, "
    "repeating it or writing it up on camera is not the thing, and a claim "
    "the record holds only that way is not on camera, with the say-so quoted "
    "in the why. The record differs where the words or the picture show "
    "something else, and where the person stopped denied it or said "
    "otherwise, quoted. Absence is never a difference: where the record "
    "neither shows nor says what the report says, the mark is not on "
    "camera, and it differs only where the record shows or says something "
    "else in its place. A paragraph that tells part of the stop and leaves "
    "out something the cameras hold there differs too, and the why says "
    "what it leaves out: a denial, a request for a lawyer or to stop, an "
    "injury or a complaint of pain, a statement about ownership, a search "
    "or a question the report never mentions, a camera muted or turned off. "
    "Cite the paragraph the claim is in by its page and paragraph number, "
    "and the moment on the record by its time. A description of the "
    "picture is a description, not a fact; say what was said and what was "
    "seen, and never what it means in law. Where the report's words may be "
    "misread (a scan), say so in the why. Spend the findings on the "
    "defence: every difference and every claim not on camera, and "
    "agreement only on the claims that decide the case; skip headings, "
    "form fields and boilerplate. A difference has to be one that could "
    "matter: who said what and to whom, what was done, in what order and "
    "when, where a person or a thing was, what was found and where, force, "
    "an injury, rights, consent, a command, a refusal, a denial. A "
    "difference that turns only on a colour or a shade, a make or a model, "
    "a size, a distance, a height, an age or a count judged by eye, a name "
    "or an address spelt another way, wording that says the same thing in "
    "other words, the order of two things when nothing turns on it, or a "
    "slip of the machine transcript is not a finding. The picture is a "
    "vision model's description, and its colours, makes and counts are "
    "impressions: on those alone the record never differs from the report. "
    "That narrows the differences and nothing else: a claim of fact the "
    "record does not show is still not on camera and still a finding, "
    "every one of them. The why of an agrees or a differs rests on the "
    "record: quote the words, or name the camera's line and its time, so a "
    "reader can check it. Plain words, one short sentence each."
)
COMPARISON_FORMAT = (
    'Answer with JSON only: {"findings": [{"page": 4, "paragraph": 2, '
    '"claim": "the report says what, in a few words", "at": "hh:mm:ss", '
    '"mark": "agrees" or "differs" or "not_on_camera" or "not_in_report", '
    '"basis": "picture" or "person" or "officer" or "none", '
    '"shown": "otherwise" or "nothing", "kind": "who" or "words" or "act" '
    'or "order" or "time" or "place" or "thing" or "force" or "injury" or '
    '"rights" or "colour" or "size" or "make" or "count" or "wording", '
    '"why": "one sentence"}]}. The basis is what the record holds the claim '
    "on: picture, the camera showing the thing; person, the words of the "
    "person stopped or another civilian; officer, an officer's words alone; "
    "none, nothing. Shown is what the record does about the claim: "
    "otherwise, the record shows or says something else in its place; "
    "nothing, the record neither shows nor says it. The kind is what the "
    "finding turns on: who did or said it; the words said; an act; the "
    "order of things; the time; the place; a thing found or carried; force; "
    "an injury; rights or consent; or, when it turns on that alone, colour, "
    "size, make (a make or model), count, or wording (the same thing in "
    "other words). The page and paragraph copied from the line the claim "
    "appears on; the time copied from the record or the chronology, left "
    "empty only for not_on_camera. For not_in_report the claim is the event "
    "or moment the report leaves out, with its time, and page and paragraph "
    "empty. No other text."
)
# The pass for what the report leaves out answers in a format of its own
# (v1.103.1): an omission has no paragraph, no basis and nothing the record
# shows otherwise, and asked for those fields the engine's answer could not
# be read on the office's copy, losing every omission of a run.
COMPARISON_LEFT_OUT_FORMAT = (
    'Answer with JSON only: {"findings": [{"claim": "the event the report '
    'leaves out, in a few words", "at": "hh:mm:ss", "mark": "not_in_report", '
    '"why": "one sentence"}]}. The time copied from the event\'s line in '
    "the chronology. An empty list when the report leaves nothing out. No "
    "other text."
)
# The check (v1.104.0): each Agrees and Differs row read again beside the
# record's own lines at the moments it cites, by a call that sees nothing
# else. The writer of a finding does not police it: on the office's copy it
# marked an officer's assumption as a person's words, and differences where
# the record only lacked the thing. Fixed wording, not an office's template:
# the app acts on the answers, so the words and the rules go together. Tried
# on two reports from the engine worker before it was built.
COMPARISON_CHECK = (
    "You check the findings of a comparison between a police report and the "
    "record of what the cameras recorded, for the office that defends the "
    "accused. For each finding you are given the report's claim, the mark it "
    "was given (agrees or differs), the reason written for the mark, and the "
    "lines of the record at the moments the finding cites: words said, each "
    "with its time, and lines beginning Camera, which describe the picture. "
    "Judge each finding on those lines alone; never suppose what is not in "
    "them. For each finding answer three things. Record: shows, when the "
    "lines show or say the thing the report's claim says; otherwise, when "
    "the lines show or say something else in its place; lacks, when the "
    "lines neither show nor say it (a thing not mentioned, not visible, not "
    "named or not covered by the footage is lacking, not otherwise). Source: "
    "what the finding rests on in those lines: picture, a Camera line; "
    "civilian, the words of the person stopped or another member of the "
    "public; officer, an officer's words (a command, radio talk, an officer "
    "telling another what happened, what he assumes or what someone said); "
    "unclear, when the lines do not tell. But for: when the claim and the "
    "lines describe the same person, thing or event and part only over a "
    "colour or a shade, a make or a model, a size or a distance, a count "
    "judged by eye, the spelling of a name, or the wording, name which one "
    "(colour, make, size, count, spelling, wording); none, when they part "
    "over what happened, who did or said it, where, when or what was said."
)
COMPARISON_CHECK_FORMAT = (
    'Answer with JSON only: {"checks": [{"n": 1, "record": "shows" or '
    '"otherwise" or "lacks", "source": "picture" or "civilian" or "officer" '
    'or "unclear", "but_for": "none" or "colour" or "make" or "size" or '
    '"count" or "spelling" or "wording", "because": "a few words"}]}. '
    "One entry for every finding given, by its number. No other text."
)
# The comparison against the whole case, by claim (Phase 13 chapter 4,
# v1.249.0). Three readings where there was one a recording: the claims are
# read off the report once; each recording is asked about that fixed list;
# a claim a recording spoke against is read once more with every recording's
# lines together. The first and the last are fixed wording, as the check's
# is: the app acts on the answers, so the words and the rules go together.
# The middle reading keeps the office's Comparison template, which says what
# agrees and what differs, and takes a format of its own. Nothing here names
# a word from any case: the questions are general ones.
COMPARISON_CLAIMS = (
    "You read a police report for the office that defends the accused, and "
    "list what it claims happened, so that each claim can be asked of the "
    "case's recordings one by one. A claim is one thing the report says was "
    "done, said, seen, found or happened, that a recording could hold: a "
    "camera showing it or a microphone hearing it. Who did or said what and "
    "to whom, in what order and when, where a person or a thing was, what "
    "was found and where, force, an injury, a warning of rights, consent, a "
    "command, a refusal, a denial, an admission. One claim for one event: a "
    "sentence that tells two events gives two claims; what a thing looked "
    "like, what was attached to it and how many there were stay inside the "
    "one claim about that thing; and a thing the report says twice gives "
    "one claim, at the paragraph that says it most fully. "
    "Write each claim as one short plain sentence in the report's own terms, "
    "naming the person or the thing as the report names it, so that it can "
    "be understood without the report beside it. Leave out headings, form "
    "fields, names and addresses that are only listed, charges and statutes, "
    "what the officer concluded or believed, and anything about how the "
    "report was made. Copy the page and the paragraph number from the line "
    "the claim appears on. "
    # v1.253.0 (Phase 13 chapter 8): what a recording can hold of a claim,
    # whose voice shows it, and the words to search for it by.
    "For each claim give four more things. Ask: where the claim's words "
    "carry a conclusion, a word that says what a thing was or what an act "
    "amounted to and that no camera or microphone can show by itself (that "
    "a substance was narcotics, that a person resisted, fled, was "
    "intoxicated or was aggressive, that a thing was stolen or was a "
    "weapon), the ask is the same claim with that word taken out, saying "
    "only what was done, said, seen or found (the satchel contained "
    "narcotics becomes something was found in the satchel), and conclusion "
    "is the word or words taken out, as the report writes them; a claim "
    "with no such word has both empty. Officer said: true when the claim is "
    "that an officer said something to someone (a command, a warning of "
    "rights, a question, a request, a call on the radio), so that the "
    "officer's own voice saying it is the thing itself; false for every "
    "other claim, and false for what an officer reports that someone else "
    "said or did. Look: up to eight words a person would search the "
    "recordings for to find this claim, each one word or two: the report's "
    "own words for the thing, the act and the place, and the everyday words "
    "a speaker or a description of the picture might use for the same thing "
    "instead (for a satchel: satchel, bag, backpack, purse); never a "
    "person's name, and never a word so common that every recording holds "
    "it. Then give the day or days on which the report "
    "says these things happened, never the day the report was written, "
    "printed or approved."
)
COMPARISON_CLAIMS_FORMAT = (
    'Answer with JSON only: {"claims": [{"page": 4, "paragraph": 2, "claim": '
    '"one short sentence", "ask": "", "conclusion": "", "officer_said": '
    'false, "look": ["word", "two words"]}], "days": ["2026-01-31"]}. The '
    "claims in the "
    "report's own order. Each day as year-month-day; an empty list when the "
    "report gives no day. No other text."
)
COMPARISON_ASK_FORMAT = (
    'Answer with JSON only, beginning with the brace: {"answers": [{"n": 1, '
    '"answer": "shows" or "otherwise", "at": "hh:mm:ss", "basis": "picture" '
    'or "person" or "officer" or "none", "kind": "who" or "words" or "act" '
    'or "order" or "time" or "place" or "thing" or "force" or "injury" or '
    '"rights" or "colour" or "size" or "make" or "count" or "wording", '
    '"apart": "", "why": "one sentence"}]}. The claims of the report are '
    "given as a "
    "numbered list, already drawn from its paragraphs, and the record is one "
    "recording of the case among others: one camera or one call, which holds "
    "part of what happened and often a small part. Give an entry only for a "
    "claim this recording shows or says otherwise on, by the claim's number; "
    "leave every other claim out, and give an empty list when the recording "
    "holds none of them. Shows: this recording's words or picture show the "
    "thing the claim says. Otherwise: this recording holds the very moment "
    "the claim describes, with the same person or thing, and shows or says "
    "something else in its place. A claim is left out when this recording "
    "does not hold that moment, or neither shows nor says the thing: most "
    "claims are left out on most recordings, and where the instructions "
    "above speak of a claim not on camera, that is a claim left out here. "
    "Another moment, another person, a later scene, or a view from which the "
    "thing could not be seen is left out and never otherwise: what another "
    "recording may show is not this recording's to deny. "
    # v1.253.0 (Phase 13 chapter 8): another word for the same thing is the
    # thing; an officer's own words show what an officer said; a conclusion
    # is not asked.
    "A recording that shows the thing under another word for it (a bag "
    "where the claim says a satchel), or that parts from the claim only "
    "over a colour or a shade, a make or a model, a size or a distance, or "
    "a count judged by eye, shows the claim: the answer is shows, never "
    "otherwise and never left out; apart says the two in a few words, the "
    "report's first (satchel in the report, bag on the recording), and the "
    "kind is wording, colour, make, size or count. Apart is empty for every "
    "other answer. A claim followed by [an officer said] is a claim that an "
    "officer said something: that officer's own voice saying it on this "
    "recording shows it, with the basis officer. A claim followed by "
    "[conclusion left out] has had a word of the report's taken out of it, "
    "which no recording can show: answer on what was done, said, seen or "
    "found, and never on that word. The basis is what "
    "this recording holds the claim on: picture, the camera showing the "
    "thing; person, the words of the person stopped or another civilian; "
    "officer, an officer's words alone; none, nothing. The kind is what the "
    "answer turns on: who did or said it; the words said; an act; the order "
    "of things; the time; the place; a thing found or carried; force; an "
    "injury; rights or consent; or, when it turns on that alone, colour, "
    "size, make (a make or model), count, or wording (the same thing in "
    "other words). The time copied from the record, at the moment that "
    "shows or says it. The why quotes the words or names the line and its "
    "time. No other text, and no reasoning before or after the JSON."
)
COMPARISON_TOGETHER = (
    "You check one claim of a police report against what several recordings "
    "of the same case were found to hold, for the office that defends the "
    "accused. Each recording is one camera or one call: it holds part of "
    "what happened, from one place, and often a different moment from "
    "another recording's. You are given the claim, the paragraph of the "
    "report it comes from, and for each recording a reading: whether it was "
    "found to show the claim or to say otherwise, the reason written, and "
    "the lines of that recording at the moment cited: words said, each with "
    "its time, and lines beginning Camera, which describe the picture. Judge "
    "on those lines alone; never suppose what is not in them. Read the "
    "recordings beside each other first: where several hold the moment the "
    "claim describes, they tell you which moment, which person and which "
    "thing the claim is about. Then for each reading answer two things. "
    "Same: yes, when its lines hold the very moment the claim describes, "
    "with the person or the thing the claim is about; another_moment, when "
    "they hold an earlier or a later moment, or a scene the claim does not "
    "describe; another_person, when they hold a different person or a "
    "different thing from the one the claim is about. Record: shows, when "
    "the lines show or say the thing the claim says; otherwise, when they "
    "show or say something else in its place; lacks, when they neither show "
    "nor say it (a thing not mentioned, not visible or not covered is "
    "lacking, not otherwise)."
)
COMPARISON_TOGETHER_FORMAT = (
    'Answer with JSON only: {"readings": [{"n": 1, "same": "yes" or '
    '"another_moment" or "another_person", "record": "shows" or "otherwise" '
    'or "lacks", "because": "a few words"}]}. One entry for every reading '
    "given, by its number. No other text."
)
# Searched again (Phase 13 chapter 8, v1.253.0): a claim nothing was found
# for is searched for by its words in the recordings read, and what the
# search finds is read here, a passage a hit. Fixed wording, as the check's
# is: the app acts on the answers.
COMPARISON_PASSAGES = (
    "You check one claim of a police report against passages of the case's "
    "recordings, for the office that defends the accused. Nothing was found "
    "for this claim when each recording was read whole, so the recordings "
    "were searched for the claim's words and for other words for the same "
    "thing, and you are given what the search found: each passage is the "
    "lines of one recording around one hit, words said, each with its time, "
    "and lines beginning Camera, which describe the picture. A word found "
    "is not the claim found: most passages hold the word and not the thing. "
    "Judge each passage on its lines alone; never suppose what is not in "
    "them. For each passage answer: shows, when its lines show or say the "
    "thing the claim says, under the report's word or another word for the "
    "same thing; otherwise, when its lines hold the very moment the claim "
    "describes, with the same person or thing, and show or say something "
    "else in its place; neither, when they do not hold that moment, or "
    "neither show nor say the thing. Another moment, another person or a "
    "later scene is neither, never otherwise. Lines that part from the "
    "claim only over another word for the same thing, a colour or a shade, "
    "a make or a model, a size or a distance, or a count judged by eye show "
    "the claim, and apart says the two in a few words, the report's first. "
    "The basis is what the lines hold the claim on: picture, a Camera line "
    "showing the thing; person, the words of the person stopped or another "
    "civilian; officer, an officer's words alone; none, nothing. Where the "
    "claim is that an officer said something, that officer's own voice "
    "saying it shows it, with the basis officer. Where a word of the "
    "report's has been left out of the claim as a conclusion, answer on "
    "what was done, said, seen or found, and never on that word."
)
COMPARISON_PASSAGES_FORMAT = (
    'Answer with JSON only: {"passages": [{"n": 1, "answer": "shows" or '
    '"otherwise" or "neither", "at": "hh:mm:ss", "basis": "picture" or '
    '"person" or "officer" or "none", "kind": "who" or "words" or "act" or '
    '"order" or "time" or "place" or "thing" or "force" or "injury" or '
    '"rights" or "colour" or "size" or "make" or "count" or "wording", '
    '"apart": "", "why": "one sentence"}]}. One entry for every passage '
    "given, by its number. The time copied from the line that shows or says "
    "it; the why quotes the words or names the line and its time. No other "
    "text."
)
# A memo cut at the cap is continued (v1.90.1): the model is shown what it
# wrote and told to go on from there.
CONTINUE_MEMO = (
    "The memo was cut off at the cap, and what was written has been cut "
    "back to the end of its last whole sentence. Continue from there: begin "
    "with the sentence that was cut, whole, then go on, without repeating "
    "anything before it, and finish every remaining part in order."
)


_SENTENCE_END = re.compile(r"[.!?:][\"')\]]*(?=\s|$)")


def cut_back(text: str) -> str:
    """A cut answer trimmed to the end of its last whole sentence (or heading),
    so the continuation can begin a sentence and the seam is never inside a
    word (v1.91.1: a memo had read "Aldridgeanswered")."""
    text = text.rstrip()
    last = None
    for match in _SENTENCE_END.finditer(text):
        last = match.end()
    return text[:last].rstrip() if last else text


def stitch_continuation(text: str, more: str) -> str:
    """The continuation joined to the cut-back text: on a new line after a
    heading or before one, otherwise with a space."""
    text = cut_back(text)
    more = more.strip()
    if not text or not more:
        return text + more
    first = more.splitlines()[0].strip()
    if text.endswith(":") or (first.endswith(":") and len(first) <= 60):
        return text + "\n" + more
    return text + " " + more


INCIDENT_CHAT_FORMAT = (
    "Answer in plain text. Give every time as [hh:mm:ss] copied from the "
    "record or the chronology. Keep to the question."
)
INCIDENT_MEMO_FORMAT = (
    "Write the memo as plain text with each part's heading on its own line, "
    "followed by a colon. Give every time as [hh:mm:ss] copied from the record "
    "or the chronology. Do not add parts the template does not ask for."
)
# The incident rules, fixed: the clock, the events' marks, the cameras, and
# the labels (a numbered label is one camera's alone).
INCIDENT_RULES = (
    "This memo is written across the cameras of one incident, on one clock. "
    "Every time is the time of day by the incident's clock, written as "
    "[hh:mm:ss] exactly as the record and the chronology give it, never a "
    "recording's own elapsed time. A sentence that rests on one of the "
    "chronology's events carries the event's number after its time, as "
    "(Event 4); the memo never contradicts an event, and where the record "
    "does not bear an event out, Unclear parts says so. What one camera shows "
    "and another does not is said by the camera's name. A camera's "
    "description of the picture stays a description. A speaker's numbered "
    "label (Speaker 1, Speaker 4) belongs to one camera and means nothing on "
    "another: attribute a line to a person only by a name the words give or "
    "the office set, otherwise to the camera it was heard on. Cover every "
    "camera in the record and name none that is not in it. The office's "
    "notes, on the incident and on its events, are the office's own words: "
    "respect them, never contradict or rewrite them, and where an event is "
    "marked to check say that the office has not settled the point."
)
SPEAKER_CHECK_FORMAT = (
    "Answer with the JSON asked for: a list under moves, each item the line's "
    "number as shown in brackets, the speaker the line is labelled with as "
    "shown, the speaker it belongs to from the list of speakers, and a reason "
    "of a few words. An empty list when nothing should move."
)

# Translation from the words as spoken (ADR 0026, v1.162.0): the editable
# instruction, and the format line the app adds.
TRANSLATION = (
    "You are translating a transcript of a recording into plain English, one "
    "line at a time, for lawyers who will read it beside the words as spoken. "
    "Translate each numbered line as it was said: keep the speaker's register, "
    "keep names, numbers, places, slang and profanity as they are, keep a "
    "question a question and a fragment a fragment. Never summarise, never "
    "add, never explain, never soften. A line already in English is given "
    "back unchanged. Lines marked as context are there so a sentence cut "
    "across lines reads whole; do not answer for them."
)
TRANSLATION_FORMAT = (
    "Answer with the JSON asked for: a list under lines, each item the line's "
    "number as shown in brackets and its English. One item for every line "
    "asked for, none for a context line."
)

# A Moment: what the camera showed at one time (Phase 4). The template is the
# editable part; the format line and the words the app adds are not. Written
# against what the BodyCam-VQA study found vision models get wrong on this
# kind of footage (docs/research/moments-vision-engine.md): guessing at what
# a thing is, and filling in what was not visible.
MOMENT = (
    "You are shown a short clip from a body-worn or fixed camera, and the words "
    "spoken in it. Say what the camera shows, plainly and briefly, leading with "
    "the thing the words point at. Name people by their clothing, position, "
    "and actions, never by name even if a name is spoken; say what is in their "
    "hands, what vehicles and objects are in view, and what is handled, shown, "
    "or pointed at. Concrete nouns and plain verbs; no preamble, no repeating "
    "the setting, no summary of the words. Do not guess at who anyone is, what "
    "they intend, or what a substance or object is: say a small bag, not drugs; "
    "say a dark object in the right hand, not a gun, unless it is plainly one. "
    "When something is unclear, dark, blurred, or out of frame, say not "
    "visible rather than filling it in. Give a second in the clip, as (3 s), "
    "only when it matters which moment you mean."
)

# The two styles the Moment style setting chooses between; the template above
# is the editable part and these are the app's.
MOMENT_FORMAT_BRIEF = (
    "Answer in plain text, one to three short sentences, no headings and no "
    "list. Never give a [hh:mm:ss] time."
)
MOMENT_FORMAT_FULL = (
    "Answer in plain text, two to five sentences, no headings and no list, "
    "the setting first in one clause. Refer to seconds as the clip runs, from "
    "0 at its start. Never give a [hh:mm:ss] time."
)
MOMENT_FORMAT = MOMENT_FORMAT_BRIEF
MOMENT_CAP = 250

# A question about a moment: the same rules, and a fixed shape for the answer,
# so an attorney's "is that a gun?" comes back as what can and cannot be seen.
QUESTION = (
    "You are shown a few frames from a body-worn or fixed camera at one moment, "
    "the words spoken around it, and a question about the picture. Answer only "
    "from what is visible. Say what is visible: the shape, colour, size, "
    "position, and how it is held or placed. Then say what that is consistent "
    "with, naming the likeliest things plainly, and what cannot be told from "
    "these frames and why (too small, too dark, blurred, hidden, out of frame). "
    "Never name a person. Never state as fact what the frames cannot settle."
)
QUESTION_FORMAT = (
    "Answer in plain text in three short parts, each a sentence or two, "
    "labelled exactly: Visible: ... Consistent with: ... Cannot be told: ... "
    "No headings, no list, never a [hh:mm:ss] time."
)

# What the camera showed, as Summary and Chat are told it: a block after the
# transcript, labelled so the model and the reader both know it is a
# description and not the words.
CAMERA_HEADING = "What the camera showed (a model's descriptions, not the transcript):"
# The legend under the heading: the block's shape, and that the picture was
# looked at only at the listed times.
CAMERA_NOTE = (
    "One line per described moment, in time order. Times not listed were not looked at."
)
# How Summary and Chat use the block (chapter 5): fixed, and put after the
# answer format only when a block is given, so a sound-only Recording pays
# nothing. Two sources kept apart, neither winning, names from the words
# only, nothing inferred from the picture, only the listed times, briefly.
CAMERA_RULES = (
    "The block headed What the camera showed, and a record line marked (seen) "
    "or (both), is a model's description of the picture at the listed times, "
    "not the transcript. Use it by these rules.\n"
    "Two sources, kept apart: a fact from the words is cited with its line's "
    'time; a fact from the camera is written as "the camera shows ..." and '
    "cited with the camera line's time. Never put a camera fact and a spoken "
    "fact in one unmarked clause.\n"
    "Precedence: neither wins. The words are the record of what was said; the "
    "camera is the record of what was visible. When they disagree, give both "
    "with their times and say that they differ.\n"
    "Names: a person is named only from the words. The camera's \"a man in a "
    'grey hoodie" stays that even when the words name him; join the two only '
    'side by side, as "the man the officer calls Marcus [00:03:10]; the '
    'camera shows a man in a grey hoodie ... [00:03:12]".\n'
    "Never infer from the camera: not who someone is, not what they intend, "
    "not what an object or substance is beyond what the description says (a "
    "small bag stays a small bag), and not a legal fact such as consent, "
    'arrest, search, or force. "Not visible" is a finding; report it as one.\n'
    "Only listed times: the camera was looked at only at the listed times. Say "
    "nothing about the picture at any other time, and when asked about one, "
    "say no moment was described there.\n"
    "Brevity: a camera fact earns a clause, not a paragraph. Leave out camera "
    "lines that add nothing to the words."
)
# The guardrails a Summary keeps when it is written as one account from the
# Digest (chapter 7): the reader is not told which source each sentence came
# from, so the rules that protect the reader stay and the two-source wording
# goes.
NARRATIVE_RULES = (
    "The record of this recording joins what was said and what the camera "
    "showed; write one account from both and do not label which source a "
    "sentence came from. Keep these rules whatever the account says. Names "
    "and roles: a person is named, or given a role such as officer or "
    "homeowner, only as the words give it, and the memo says where; otherwise "
    "the transcript's label for the speaker is used as it is, and a person "
    "only the camera shows is described by clothing, position, or what they "
    "do, never given a name or a role. Objects: a thing stays what the "
    "description saw (a small bag stays a small bag) and is never called "
    "more. Never state a legal fact such as consent, arrest, search, or force "
    "as a conclusion; say what was done and said. A stretch the camera could "
    "not make out is reported as not visible, not filled in. A time is "
    "[hh:mm:ss] copied from the record, given only where a reader would want "
    "to check. A line labelled Call system is the phone system's recorded "
    "announcement and never a party's words: say that the call system "
    "announced it, and never count the call system among the people."
)

# The most the camera block may cost a Summary or a Chat without a Digest,
# past which the app thins it (every asked Moment kept, the record's spread
# evenly). With a Digest the block is not sent at all (chapter 6).
CAMERA_BLOCK_TOKENS = 6000

# The picture record (chapter 6): a span described with the previous span's
# description in hand, so it says what is new and never the room again.
RECORD_NEW = (
    "This clip is one span of a record that covers the whole recording, and "
    "you are told what the clip before it showed. Say only what is new in this "
    "one: what moved, what came into view or left it, what was handled, shown, "
    "or pointed at, and where the camera went. Do not describe the setting "
    "again. If nothing of note changed, answer with one line beginning "
    "Unchanged: and a few words on what is still in view."
)

# The Digest (chapter 6): fixed instructions, never a template. The window's
# words and camera lines come in, a time-ordered record comes out, every line
# saying where it came from, exact quotes kept where a summary will need them.
DIGEST = (
    "You are condensing one window of a recording's transcript, and, when it "
    "is given, the block headed What the camera showed for the same window, "
    "into a record of what happened, in time order. Write one numbered line "
    "per thing that happened, in this shape: the span of time it covers as "
    "[hh:mm:ss]-[hh:mm:ss], then (said), (seen), or (both) for where it comes "
    "from, then what happened in plain words, in the third person and the "
    "past tense. One time per line, the span's, and no other: never a time "
    "after a quotation or inside the line. Quote exactly, inside quotation "
    "marks, only words that carry weight: a statement about the case or the "
    "events behind it, a request, an instruction, a warning, a threat, an "
    "admission, a denial, a promise, or an advisement of rights, with the "
    "speaker as the transcript labels them; report everything else in your "
    "own words. Fold agreement, filler, repetition, and small talk into a "
    "phrase, or leave it out. Keep every name, place, date, and time of day "
    "the words give. Name a person only as the words name them; a person the "
    "camera shows stays described by clothing and position. Use a camera line "
    "only where it adds what the words do not, and a run of camera lines that "
    "say Unchanged is no line at all. Leave nothing out that a careful reader "
    "would want to know; leave out the setting said twice. Never add what "
    "neither source carries, and never a legal conclusion."
)
DIGEST_FORMAT = (
    "Answer in plain text, numbered lines only, no headings and no preamble. "
    "Every time as [hh:mm:ss], copied from the line or the camera line it "
    "comes from."
)
DIGEST_CAP = 1200
DIGEST_WINDOW_TOKENS = 4000
RECORD_HEADING = (
    "The record of this recording (a model's condensation of the words and the "
    "camera, in time order; every time is the transcript's):"
)
# The camera's stamp (chapter 6): the date, the time and the camera id burned
# into the picture, read from a frame near the start, copied never guessed.
STAMP = (
    "You are shown one frame from a body-worn or fixed camera. Some cameras "
    "burn text into the picture, usually along its top edge: a date, a clock "
    "time, a camera or device id, a badge or a name, a manufacturer. Transcribe "
    "exactly what is burned in, character for character, and nothing else in "
    "the picture. Copy digits as they are printed and never guess a missing or "
    "unclear one: leave the field empty instead. Give the date and the time "
    "exactly as printed, without reordering."
)
STAMP_FORMAT = (
    'Answer with the JSON asked for: {"date": "...", "time": "...", "camera": '
    '"...", "other": "..."}, an empty string for a field the picture does not show.'
)
STAMP_SCHEMA = {
    "type": "object",
    "properties": {
        "date": {"type": "string", "maxLength": 40},
        "time": {"type": "string", "maxLength": 40},
        "camera": {"type": "string", "maxLength": 80},
        "other": {"type": "string", "maxLength": 200},
    },
    "required": ["date", "time", "camera", "other"],
}
STAMP_CAP = 200
# A printed clock time: hh:mm:ss, then whatever the camera burns after it
# (v1.129.2): a zone such as "-0500" or "CDT", or AM and PM, which are read.
# The Axon stamp prints "17:11:14 -0500", and the picture reader sometimes
# keeps the zone inside the time; six cameras of one incident stayed
# unsynced on the office's server because the time would not parse.
CLOCK_TIME = re.compile(
    r"^(\d{1,2}):(\d{2}):(\d{2})"
    r"(?:\s*([AaPp])\.?\s?[Mm]\.?)?"
    r"(?:\s*[+-]\d{2}:?\d{2})?"
    r"(?:\s+[A-Za-z][A-Za-z .]*)?\s*$"
)


def clock_seconds(text: str) -> int | None:
    """A printed clock time as seconds since midnight, or None when it is not one."""
    match = CLOCK_TIME.match((text or "").strip())
    if not match:
        return None
    hours, minutes, seconds = (int(part) for part in match.groups()[:3])
    half = (match.group(4) or "").lower()
    if half:
        if hours < 1 or hours > 12:
            return None
        hours = hours % 12 + (12 if half == "p" else 0)
    if hours > 23 or minutes > 59 or seconds > 59:
        return None
    return hours * 3600 + minutes * 60 + seconds


# The forms a camera burns its date in (v1.186.1): month/day/year as body
# cameras print it, ISO, month-day-year with hyphens, and the aircraft data
# bar's day, month in letters and year, with or without separators, in either
# case; a two-digit year only in that last form, and only from 2000 on.
STAMP_DATE_FORMS = (
    "%m/%d/%Y",
    "%Y-%m-%d",
    "%m-%d-%Y",
    "%d%b%Y",
    "%d %b %Y",
    "%d-%b-%Y",
    "%d/%b/%Y",
    "%b %d %Y",
    "%b %d, %Y",
    "%d%b%y",
    # Two-digit parts with hyphens, month first (v1.197.0, one of the
    # office's cameras): tried last, so nothing read before changes.
    "%m-%d-%y",
)


def stamp_date_of(text: str):
    """A printed date as a date, in any form a camera is known to burn it
    (v1.186.1), or None. One reader for the Recording's clock, the strip's
    days and the pages' words, so a camera's form is learnt once."""
    import datetime as dt

    text = (text or "").strip()
    if not text:
        return None
    for form in STAMP_DATE_FORMS:
        try:
            when = dt.datetime.strptime(text, form).date()
        except ValueError:
            continue
        if when.year < 2000:
            continue
        return when
    return None


def stamp_line(stamp: dict | None) -> str:
    """The camera's clock as the model is told it, or nothing.

    Never reinterprets the date: the digits go as printed. A time is given
    both as read and as the recording's own zero, so the model can add.
    """
    stamp = stamp or {}
    when = stamp.get("time", "")
    camera = stamp.get("camera", "")
    date = stamp.get("date", "")
    if not (when or camera or date):
        return ""
    parts = ["The camera's own stamp, burned into the picture, read"]
    shown = ", ".join(part for part in (date, when) if part)
    if shown:
        parts.append(
            f"{shown} at {clock(float(stamp.get('at', 0.0)))} of the recording"
        )
    if camera:
        parts.append(f"camera {camera}")
    said = " ".join(parts[:1]) + " " + ", ".join(parts[1:]) + "."
    seconds = clock_seconds(when)
    if seconds is not None:
        zero = (seconds - int(float(stamp.get("at", 0.0)))) % 86400
        hours, rest = divmod(zero, 3600)
        minutes, secs = divmod(rest, 60)
        said += (
            f" So [00:00:00] of the recording was {hours:02d}:{minutes:02d}:{secs:02d} "
            "by the camera's clock, and a time in the recording plus that is the "
            "clock time; give the date as printed, without reordering it."
        )
    if not stamp.get("checked"):
        said += " The stamp was read from one frame and not checked against a second."
    return said


def stamp_row(stamp: dict | None) -> str:
    """The stamp for Details and an export's processing record, or nothing."""
    stamp = stamp or {}
    shown = ", ".join(
        part for part in (stamp.get("date", ""), stamp.get("time", "")) if part
    )
    if not shown and not stamp.get("camera"):
        return ""
    row = shown
    if shown:
        row += f" at {clock(float(stamp.get('at', 0.0)))}"
    if stamp.get("camera"):
        row += (", " if row else "") + f"camera {stamp['camera']}"
    row += (
        " (checked against a second frame)"
        if stamp.get("checked")
        else " (read from one frame)"
    )
    return row


NEAR_HEADING = (
    "What the camera showed at the times asked about (a model's descriptions, "
    "not the transcript):"
)

LENGTH_LINES = {
    "short": "Keep the whole summary under about 250 words.",
    "standard": "Keep the whole summary to about 600 words.",
    "detailed": "Write up to about 1,500 words; be thorough.",
}
ANSWER_CAPS = {"short": 800, "standard": 1600, "detailed": 3500}
# The words each line above asks for, for a recording of ordinary length.
LENGTH_WORDS = {"short": 250, "standard": 600, "detailed": 1500}

# A Summary's size follows its recording (v1.294.0). The lines and the caps
# above were one size whatever the recording, while the templates' lists
# (every decision, every name, each with its time) grow with it: a Standard
# summary of a 70 minute meeting stopped at its cap twice. Past this much
# transcript, about half an hour of talk, a Standard or a Detailed summary is
# asked for proportionally more words and given proportionally more room and
# time, up to SUMMARY_GROWS_MOST times. A Short summary is the person's ask
# for a short one and never grows. Measured on that meeting: at 2.2 times it
# was written whole.
SUMMARY_GROWS_PAST = 12000
SUMMARY_GROWS_MOST = 4.0
# Written out, not summarised (v1.295.0). These shipped templates write the
# dictated words out as the document, so a length line that asks for about
# so many words contradicts them: a long dictation was asked to be whole
# and to fit 1,500 words at once. A Summary by one of them is given this
# line in place of the length line, whatever length was chosen, and room
# for the whole transcript again (assistant.write_summary).
WRITTEN_OUT = frozenset({"dictation", "letter", "memo_to_file"})
WRITTEN_OUT_LINE = (
    "Write the whole of it out, however long it runs. Do not shorten it to "
    "fit a length."
)
# A Summary still cut at its cap goes on from where it stopped, this many
# calls at most, as the incident memo does (v1.90.1).
SUMMARY_CALLS_MOST = 3
CONTINUE_SUMMARY = (
    "The summary was cut off at the cap, and what was written has been cut "
    "back to the end of its last whole sentence. Continue from there: begin "
    "with the sentence that was cut, whole, then go on, without repeating "
    "anything before it, and finish every remaining part in order."
)
CHAT_CAP = 1500
SUGGESTIONS_CAP = 1500
# The history a Chat carries back to the model, in tokens, oldest dropped first.
HISTORY_TOKENS = 16000

# Four characters a token with a ten percent margin, as the chapter fixes, and
# the smallest window any engine standing in for the Shared one must offer.
CHARS_PER_TOKEN = 4
# The margin as a fraction in whole numbers, so the estimate is exact arithmetic
# and 400 characters is 110 tokens rather than a float a hair over it.
MARGIN_NUMERATOR, MARGIN_DENOMINATOR = 11, 10
# What a rendered line's opening, "[1234] [01:16:07]", costs the engine
# (v1.134.0): the Qwen family reads every digit and bracket as a token of
# its own, so the opening is about eighteen tokens where four characters a
# token would say five. Counted once per line wherever a rendered
# transcript is sized, in tokens() below; before this a three-hour
# transcript was undercounted by about a quarter.
LINE_PREFIX_TOKENS = 18
RENDERED_LINE = re.compile(r"^\[\d+\] \[\d{2}:\d{2}:\d{2}\]", re.MULTILINE)
# An incident record's line opens with the camera and the time on the
# incident clock, "BWC2-1: [21:56:27]", about fourteen tokens the same way;
# the memo's Sitting and the comparison size the record by this.
RECORD_PREFIX_TOKENS = 14
RECORD_LINE = re.compile(r"^[\w-]{1,24}: \[\d{2}:\d{2}:\d{2}\]", re.MULTILINE)
ENGINE_WINDOW = 131072

SUGGESTIONS_SCHEMA = {
    "type": "object",
    "properties": {
        "suggestions": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "speaker": {"type": "string", "maxLength": 60},
                    "name": {"type": "string", "maxLength": 60},
                    "kind": {"type": "string", "enum": ["name", "role", "unknown"]},
                    "confidence": {
                        "type": "string",
                        "enum": ["high", "medium", "low"],
                    },
                    "line": {"type": "integer"},
                    "quote": {"type": "string", "maxLength": 300},
                },
                "required": ["speaker", "name", "kind", "confidence", "line", "quote"],
            },
        }
    },
    "required": ["suggestions"],
}


def suggestions_schema(unnamed: list[str]) -> dict:
    """The schema with the array bounded: one entry per unnamed Speaker at most.

    Under strict output shaping a small model can repeat entries until the
    cap cuts the JSON off; a bound on the array is the cheapest stop to that.
    """
    import copy

    schema = copy.deepcopy(SUGGESTIONS_SCHEMA)
    schema["properties"]["suggestions"]["maxItems"] = max(1, len(unnamed))
    return schema


# Voices first (v1.145.0): the words' second reading of the lines in doubt,
# with the named cast in hand. The template is fixed; the ground rules are
# the editable ones.
LINES_IN_DOUBT = (
    "You are shown a few lines of a transcript around one line whose speaker "
    "the voice could not settle. The speakers are listed by name, with their "
    "roles and the other names people use for them. For each line in doubt, "
    "say which of the listed speakers said it, using what is said, who is "
    "addressed, who answers whom, and the roles. Never invent a speaker; when "
    "the words give no clue, keep the speaker the line is shown with."
)
LINES_IN_DOUBT_FORMAT = (
    "Answer with the JSON asked for: a list under lines, each item the line's "
    "number as shown in brackets, the speaker from the list, and a reason of "
    "a few words."
)


def cast_lines(transcript, speakers: list[str]) -> str:
    """The named cast as the engine reads it: name, role, the other names
    people use for them."""
    from core import people

    recording = transcript.recording
    out = []
    for name in speakers:
        role = people.role_of(recording, name) if recording.case_id else ""
        called = []
        if recording.case_id:
            person = people.find(recording.case, name)
            called = list((person.also_called or []) if person else [])
        bits = [name]
        if role:
            bits.append(role)
        if called:
            bits.append("also called " + ", ".join(called))
        out.append(
            " (".join(bits[:1]) + (" (" + "; ".join(bits[1:]) + ")" if bits[1:] else "")
        )
    return "Speakers: " + "; ".join(out)


def doubt_block(number: int, shown_as: str, around: list) -> str:
    """One line in doubt with its neighbours, the doubtful line marked."""
    rows = []
    for line in around:
        mark = ">> " if line.number == number else "   "
        rows.append(f"{mark}[{line.number}] {plain_speaker(line.speaker)}: {line.text}")
    return f"Line in doubt [{number}], shown as {shown_as}:\n" + "\n".join(rows)


def lines_in_doubt_input(cast: str, blocks: list[str]) -> str:
    return cast + "\n\n" + "\n\n".join(blocks)


def lines_in_doubt_schema(speakers: list[str]) -> dict:
    return {
        "type": "object",
        "properties": {
            "lines": {
                "type": "array",
                "maxItems": 200,
                "items": {
                    "type": "object",
                    "properties": {
                        "line": {"type": "integer"},
                        "speaker": {"type": "string", "enum": list(speakers)},
                        "reason": {"type": "string"},
                    },
                    "required": ["line", "speaker", "reason"],
                    "additionalProperties": False,
                },
            }
        },
        "required": ["lines"],
        "additionalProperties": False,
    }


def parse_json(text: str) -> dict:
    """The engine's answer as JSON, salvaged when it is wrapped in prose."""
    import json

    try:
        return json.loads(text)
    except ValueError:
        return json.loads(salvage_json(text))


def speaker_check_schema(speakers: list[str]) -> dict:
    """The Speaker check's answer: a list of moves, each to a Speaker already
    on the Transcript, so the engine cannot answer with a name of its own."""
    return {
        "type": "object",
        "properties": {
            "moves": {
                "type": "array",
                # Room for a whole swapped stretch (v1.56.0); the answer cap
                # is the real ceiling, and a cut-off list is said on the page.
                "maxItems": 400,
                "items": {
                    "type": "object",
                    "properties": {
                        "line": {"type": "integer"},
                        "from": {"type": "string"},
                        "to": {"type": "string", "enum": list(speakers)},
                        "reason": {"type": "string"},
                    },
                    "required": ["line", "from", "to", "reason"],
                    "additionalProperties": False,
                },
            }
        },
        "required": ["moves"],
        "additionalProperties": False,
    }


def translation_schema() -> dict:
    """The translation's answer (ADR 0026): a list of lines, each a number
    and its English."""
    return {
        "type": "object",
        "properties": {
            "lines": {
                "type": "array",
                "maxItems": 400,
                "items": {
                    "type": "object",
                    "properties": {
                        "n": {"type": "integer"},
                        "english": {"type": "string"},
                    },
                    "required": ["n", "english"],
                    "additionalProperties": False,
                },
            }
        },
        "required": ["lines"],
        "additionalProperties": False,
    }


def incident_events_schema() -> dict:
    """The proposals' answer: a list of events, each a time, an end, a line
    and the words it rests on."""
    return {
        "type": "object",
        "properties": {
            "events": {
                "type": "array",
                "maxItems": 12,
                "items": {
                    "type": "object",
                    "properties": {
                        "time": {"type": "string"},
                        "end": {"type": "string"},
                        "text": {"type": "string"},
                        "why": {"type": "string"},
                        "rests_on": {"type": "string"},
                    },
                    "required": ["time", "end", "text", "why", "rests_on"],
                    "additionalProperties": False,
                },
            }
        },
        "required": ["events"],
        "additionalProperties": False,
    }


def incident_events_input(
    camera: str,
    starts: str,
    ends: str,
    nature: str,
    known: list[str],
    context: str = "",
    look_for: str = "",
) -> str:
    """One camera as the proposals read it: its place on the clock, the
    events that stand, the office's context and what this run looks for
    (Phase 7 chapter 2), and what follows is one stretch of its record or
    its transcript. A run given a Look for is a Look for run (v1.96.0) and
    proposes nothing but what is looked for."""
    listed = "\n".join(known) if known else "none yet"
    parts = [
        f"Camera {camera} starts {starts} and ends {ends}. Times in the lines "
        "below are this recording's own, from its start.",
        f"Events already on the chronology, by the incident's clock:\n{listed}",
    ]
    if context:
        parts.append(f"About the office and its cases: {context}")
    if look_for:
        parts.append(INCIDENT_EVENTS_LOOK_FOR.replace("{look_for}", look_for))
    parts.append(f"What follows is one stretch of {nature}:")
    return "\n\n".join(parts)


def case_events_input(
    recording: str,
    length: str,
    nature: str,
    known: list[str],
    context: str = "",
    look_for: str = "",
) -> str:
    """One recording as the case's run reads it (Phase 10 chapter 4): no
    incident clock, so its times are its own from its start, and what
    stands is the office's notes on it and the proposals made so far."""
    listed = "\n".join(known) if known else "none yet"
    parts = [
        f"Recording {recording} runs from 00:00:00 to {length}. Times in the "
        "lines below are this recording's own, from its start.",
        "What the office has already noted on it, and what you have proposed "
        f"so far, by its own times:\n{listed}",
    ]
    if context:
        parts.append(f"About the office and its cases: {context}")
    if look_for:
        parts.append(INCIDENT_EVENTS_LOOK_FOR.replace("{look_for}", look_for))
    parts.append(f"What follows is one stretch of {nature}:")
    return "\n\n".join(parts)


def comparison_input(
    head: str,
    events: list[str],
    record: str,
    paragraphs: str,
    *,
    first: int,
    last: int,
    readings: str = "",
) -> str:
    """One window of the report against the whole record; the cameras' own
    readings beside it when they have path files (Phase 12 chapter 2)."""
    listed = "\n".join(events) if events else "none."
    return "\n\n".join(
        [
            head,
            "The chronology, as the office wrote it:\n" + listed,
            "The record (every time is by that clock, and each line names the "
            "camera it comes from):\n" + record,
            *([readings] if readings.strip() else []),
            f"The report, pages {first} to {last} (each paragraph on its own line, "
            "with its page and paragraph number in front):\n" + paragraphs,
            "Compare these pages of the report with the record: for each claim of "
            "fact, agrees, differs or not_on_camera, with the paragraph and the "
            "moment; every claim the record does not show is not_on_camera, and "
            "no difference on a colour, a make, a size, a distance or the wording "
            "alone. Do not report what the report leaves out here.",
        ]
    )


def comparison_left_out_input(
    head: str, events: list[str], paragraphs: str, most: int = 15
) -> str:
    """The chronology against the whole report: what the report leaves out."""
    return "\n\n".join(
        [
            head,
            "The chronology, as the office wrote it:\n" + "\n".join(events),
            "The whole report (each paragraph on its own line):\n" + paragraphs,
            "Which events of the chronology does the report not mention at all? "
            "Only an event the report should have told: a plea, a denial, a "
            "request for a lawyer or to stop, a command, force, an injury or a "
            "complaint of pain, a search or what was found, a question put to a "
            "person and the answer, a statement about ownership, a camera muted "
            "or turned off. Radio talk, the scene described, pleasantries and "
            "an officer's remarks to another officer are not findings. Give "
            "each as not_in_report with the event's time as at and its line as "
            f"the claim; {most} at most, the ones that "
            "matter most. An event the report mentions anywhere, in any words, "
            "is not a finding. No other marks.",
        ]
    )


def comparison_check_input(rows: list[dict]) -> str:
    """The findings to check, each with the record's lines at its moments."""
    blocks = []
    for number, row in enumerate(rows, start=1):
        lines = row["lines"]
        blocks.append(
            f"Finding {number}\n"
            f"The report's claim: {row['claim']}\n"
            f"Mark: {row['mark']}\n"
            f"The reason written: {row['why']}\n"
            "The record at the moments cited:\n"
            + (
                "\n".join(lines)
                if lines
                else "(no lines of the record at those moments)"
            )
        )
    return "\n\n".join(blocks) + "\n\nCheck each finding on its lines alone."


def comparison_claims_input(paragraphs: str, *, first: int, last: int) -> str:
    """The report's pages, for the claims to be read off them (v1.249.0)."""
    return "\n\n".join(
        [
            f"The report, pages {first} to {last} (each paragraph on its own "
            "line, with its page and paragraph number in front):\n" + paragraphs,
            "List the claims these pages make, each with its page and "
            "paragraph, and the day or days the report says they happened. "
            "Answer with the JSON alone.",
        ]
    )


def comparison_ask_input(head: str, record: str, claims: list[dict]) -> str:
    """One recording asked about the report's claims (v1.249.0): the
    paragraphs the claims come from once, then the claims by number."""
    seen: set = set()
    paragraphs = []
    for one in claims:
        key = (one["page"], one["n"])
        if key not in seen:
            seen.add(key)
            paragraphs.append(
                f"[Report, page {one['page']}, paragraph {one['n']}] {one['paragraph']}"
            )
    # v1.253.0: a claim is asked as a recording can hold it, and says when
    # it is what an officer said or has had a conclusion left out.
    listed = "\n".join(
        f"{number}. (page {one['page']}, paragraph {one['n']}) "
        f"{one.get('ask') or one['claim']}"
        + (" [an officer said]" if one.get("officer_said") else "")
        + (" [conclusion left out]" if one.get("ask") else "")
        for number, one in enumerate(claims, start=1)
    )
    return "\n\n".join(
        [
            head,
            "The record (one recording of the case):\n" + record,
            "The paragraphs of the report the claims come from:\n"
            + "\n".join(paragraphs),
            "The report's claims, numbered:\n" + listed,
            "Which of these claims does this recording show, and on which "
            "does it say otherwise at the very moment the claim describes? "
            "Entries for those alone, by number; leave out the claims it does "
            "not hold; a recording that holds the thing under another word, "
            "or apart only on a colour, a make, a size, a distance or a "
            "count by eye, shows it and says so in apart. Answer with the "
            "JSON alone.",
        ]
    )


def _claim_block(claim: dict) -> str:
    """One claim as a reading is given it: the claim, as a recording can
    hold it when a conclusion was left out (v1.253.0), and its paragraph."""
    if claim.get("ask"):
        head = (
            f"The claim, as a recording can hold it: {claim['ask']}\n"
            f"The report's own sentence: {claim['claim']}\n"
            "A word of that sentence"
            + (f' ("{claim["conclusion"]}")' if claim.get("conclusion") else "")
            + " is a conclusion no recording can show: judge what was done, "
            "said, seen or found, never that word.\n"
        )
    else:
        head = f"The report's claim: {claim['claim']}\n"
    if claim.get("officer_said"):
        head += (
            "The claim is that an officer said something: the officer's own "
            "voice saying it shows it.\n"
        )
    return (
        head + f"The paragraph it comes from (page {claim['page']}, paragraph "
        f"{claim['n']}): {claim['paragraph']}"
    )


def comparison_passages_input(claim: dict, passages: list[dict]) -> str:
    """One claim nothing was found for, with what a search of the recordings
    for its words found: a passage a hit, each the recording's own lines
    around it (v1.253.0)."""
    blocks = [_claim_block(claim)]
    for number, row in enumerate(passages, start=1):
        blocks.append(
            f"Passage {number}\n"
            f"Recording: {row['recording']}\n"
            f"Found by the word: {row['word']}\n"
            "Its lines:\n" + "\n".join(row["lines"])
        )
    return (
        "\n\n".join(blocks)
        + "\n\nAnswer for each passage on its lines alone, with the JSON alone."
    )


def comparison_together_input(claim: dict, readings: list[dict]) -> str:
    """One claim with every recording's reading of it, each beside its own
    lines at the moment it cites (v1.249.0)."""
    blocks = [_claim_block(claim)]
    for number, row in enumerate(readings, start=1):
        lines = row["lines"]
        blocks.append(
            f"Reading {number}\n"
            f"Recording: {row['recording']}\n"
            f"Found: {row['found']}\n"
            + (f"Its moment: {row['moment']}\n" if row.get("moment") else "")
            + f"The reason written: {row['why']}\n"
            "This recording at the moment cited:\n"
            + (
                "\n".join(lines)
                if lines
                else "(no lines of the recording at that moment)"
            )
        )
    return (
        "\n\n".join(blocks)
        + "\n\nAnswer for each reading on its lines alone, with the JSON alone."
    )


def incident_memo_input(
    cameras_line: str,
    events: list[str],
    record: str,
    about: str = "",
    readings: str = "",
) -> str:
    """What the memo's facts sheet is drawn from (v1.91.0; the memo itself
    until then): the cameras, the office's About, the chronology with its
    notes, the record, and the cameras' own readings when they have path
    files (Phase 12 chapter 2)."""
    listed = "\n".join(events) if events else "none; write on the record alone."
    return "\n\n".join(
        [
            cameras_line,
            *(
                ["The office's note on the incident:\n" + about]
                if about.strip()
                else []
            ),
            "The chronology, as the office wrote it:\n" + listed,
            "The incident record (the cameras' records merged onto the incident "
            "clock; every time is by that clock, and each line names the camera "
            "it comes from):\n" + record,
            *([readings] if readings.strip() else []),
            LENGTH_LINES["detailed"],
        ]
    )


def speaker_check_input(lines: list, speakers: list[str], sketch: str = "") -> str:
    """One window as the engine reads it: the sketch of who is who when the
    check has one (v1.100.0), the Speakers it may move a line to, then the
    lines with their numbers, times and labels."""
    head = (
        f"{SPEAKER_SKETCH_ABOVE}\n{sketch.strip()}\n\n{SPEAKER_SKETCH_USE}\n\n"
        if sketch.strip()
        else ""
    )
    return f"{head}Speakers: {', '.join(speakers)}\n\nLines:\n{render(lines)}"


def speaker_sketch_input(lines: list, speakers: list[str], cut: bool) -> str:
    """The whole transcript as the sketch reads it, or as much of it as fits,
    said so."""
    note = (
        "\n\nOnly the first part of the transcript is given; say that the rest "
        "was not read."
        if cut
        else ""
    )
    return f"Speakers: {', '.join(speakers)}{note}\n\nLines:\n{render(lines)}"


def sketch_cap(speakers: list[str]) -> int:
    return SKETCH_TOKENS_A_SPEAKER * max(1, len(speakers)) + 100


def plain_speaker(label: str) -> str:
    """A line's Speaker as labelled, without the corrected mark a rendered
    line carries."""
    return label.replace(" (corrected)", "").strip()


def keep_corrections(raw: list, lines: list, speakers: list[str]) -> list[dict]:
    """The moves that pass every check: a line of this window, a Speaker on
    the Transcript, the label still what the engine was shown, and a move
    to somebody else. One per line; the rest are dropped without a word."""
    by_number = {line.number: line for line in lines}
    allowed = set(speakers)
    kept: dict = {}
    for one in raw:
        if not isinstance(one, dict):
            continue
        try:
            line = by_number[int(one.get("line"))]
        except (KeyError, TypeError, ValueError):
            continue
        to = str(one.get("to", "")).strip()
        labelled = plain_speaker(line.speaker)
        if to not in allowed or to == labelled:
            continue
        if plain_speaker(str(one.get("from", ""))) != labelled:
            continue
        if line.segment_id in kept:
            continue
        kept[line.segment_id] = {
            "segment_id": line.segment_id,
            "start": line.start,
            "quote": line.text[:300],
            "from": labelled,
            "to": to,
            "reason": str(one.get("reason", "")).strip()[:120],
        }
    return list(kept.values())


def salvage_json(text: str) -> str:
    """A suggestions answer cut off at the cap, closed after its last whole entry.

    Only the entries that were finished are kept; a half-written one goes.
    Anything that is not the expected shape comes back unchanged and fails
    the ordinary way.
    """
    start = text.find("[")
    if start < 0:
        return text
    depth, last_whole = 0, -1
    for at in range(start + 1, len(text)):
        if text[at] == "{":
            depth += 1
        elif text[at] == "}":
            depth -= 1
            if depth == 0:
                last_whole = at
    if last_whole < 0:
        return text
    return text[: last_whole + 1] + "]}"


def tokens(text: str) -> int:
    """The app's own estimate of a text's size, never the engine's count.

    Four characters a token with the margin, except a rendered line's
    opening, which is counted at LINE_PREFIX_TOKENS apiece (v1.134.0). This
    is the one place a rendered transcript is sized: every fit, every
    Reading packed, every window cut and every expectation reads it.
    """
    openings = RENDERED_LINE.findall(text)
    record_openings = RECORD_LINE.findall(text)
    opening_chars = sum(len(one) for one in openings) + sum(
        len(one) for one in record_openings
    )
    return (
        math.ceil(
            (len(text) - opening_chars)
            * MARGIN_NUMERATOR
            / (CHARS_PER_TOKEN * MARGIN_DENOMINATOR)
        )
        + len(openings) * LINE_PREFIX_TOKENS
        + len(record_openings) * RECORD_PREFIX_TOKENS
    )


def line_tokens(lines: int) -> int:
    """What the openings of this many rendered lines cost on their own, for
    a caller that sizes a transcript by its count of lines rather than its
    text (v1.134.0)."""
    return max(0, lines) * LINE_PREFIX_TOKENS


def clock(seconds: float) -> str:
    """[hh:mm:ss], the one shape a time takes in a prompt, an answer, or an export."""
    whole = max(0, int(seconds))
    hours, rest = divmod(whole, 3600)
    minutes, secs = divmod(rest, 60)
    return f"[{hours:02d}:{minutes:02d}:{secs:02d}]"


# The Transcript as the model reads it -----------------------------------------


@dataclass
class Line:
    number: int
    segment_id: object
    start: float
    speaker: str
    text: str
    # The text is the words as spoken because the line has no English yet
    # (ADR 0026, v1.162.0): a reader can say so.
    spoken: bool = False


def lines_of(
    transcript, without_system: bool = False, spoken: bool = False
) -> list[Line]:
    """One line per Segment, numbered from 1, the second Side's copies left out;
    the Call system's lines left out too when asked (the Speaker check and
    Suggest names never see them, ADR 0021). The text is the English when the
    chat engine wrote one, else the words as spoken (ADR 0026); `spoken`
    asks for the words as spoken whatever is there (the translation run)."""
    from core import call_system, translation

    rows = transcript.segments.filter(same_as_other_side=False)
    if without_system:
        rows = rows.exclude(speaker=call_system.NAME)
    # Whether a line labelled English waits for its English too (v1.320.4).
    every = not spoken and translation.every_line(transcript)
    lines = []
    for number, segment in enumerate(rows.order_by("start", "id"), start=1):
        text = segment.text if spoken else translation.reading(segment)
        lines.append(
            Line(
                number=number,
                segment_id=segment.pk,
                start=segment.start,
                speaker=(
                    (segment.speaker or "")
                    + (" (corrected)" if segment.corrected else "")
                ),
                text=text,
                spoken=not spoken and translation.awaits(segment, every),
            )
        )
    return lines


def render(lines: list[Line]) -> str:
    """`[n] [hh:mm:ss] Speaker: text`, or without the label when there is none."""
    out = []
    for line in lines:
        label = f" {line.speaker}:" if line.speaker.strip() else ""
        out.append(f"[{line.number}] {clock(line.start)}{label} {line.text}".rstrip())
    return "\n".join(out)


def nature_line(recording, transcript) -> str:
    """What the Transcript is, from the Provenance, so the model can say so."""
    duration = exports.length_of(recording)
    if transcript.language_mixed:
        where = f"in which {exports.languages_heard(transcript)} were detected"
    else:
        where = (
            f"in {exports.language_name(transcript.language) or 'an unknown language'}"
        )

    from core import translation

    if translation.by_engine(transcript):
        first = (
            f"This is a {duration} recording {where}, transcribed in the language "
            "spoken and translated to English line by line by the office's "
            "language model: a machine translation from the words as spoken, "
            "which are kept. Translation errors are possible."
        )
        if translation.awaits_any(transcript):
            first += (
                " Lines whose English is not yet written appear in the language spoken."
            )
    elif transcript.task_run == "translate":
        first = (
            f"This is an automatic machine translation to English of a {duration} "
            f"recording {where}. The original-language text is not available. "
            "Translation errors are possible."
        )
    else:
        first = (
            f"This is an automatic machine transcription of a {duration} recording "
            f"{where}. It may contain recognition errors."
        )

    if recording.is_two_channel_call:
        second = "The two sides of a phone call are labelled Side 1 and Side 2."
    elif recording.diarize:
        second = "Speakers were separated automatically and may be mislabelled."
    else:
        second = "Speakers were not separated."

    parts = [first, second]
    probability = transcript.language_probability
    if probability is not None and probability < 0.7:
        parts.append("The language was detected with low confidence.")
    if transcript.segments.filter(corrected=True).exists():
        parts.append("Lines marked (corrected) were corrected by staff.")
    return " ".join(parts)


# Citations -----------------------------------------------------------------------

TIME = re.compile(r"\[(\d{1,2}):(\d{2}):(\d{2})\]")


def citations(
    text: str, lines: list[Line], moments: list | tuple = ()
) -> dict[str, float]:
    """The times in an answer that match a real Segment's start, and their seconds.

    A time is matched when some Segment starts within the same whole second,
    the expected case since the prompts ask the model to copy the start time
    of the line it cites. A time that matches nothing is not a Citation and is
    left as plain text. A Moment's time counts as well, since the camera lines
    carry it and an answer may cite what was seen.
    """
    starts: dict[int, float] = {}
    for line in lines:
        starts.setdefault(int(line.start), line.start)
    for moment in moments:
        starts.setdefault(int(moment.at), moment.at)
    found: dict[str, float] = {}
    for match in TIME.finditer(text):
        hours, minutes, seconds = (int(part) for part in match.groups())
        whole = hours * 3600 + minutes * 60 + seconds
        if whole in starts:
            found[match.group(0)] = starts[whole]
    return found


# The messages ---------------------------------------------------------------------


# The parts the templates ask for, so a heading the model writes without its
# colon (as it often does) is still read as one on the page and in Word
# (v1.90.0). Matched whole, without case, with markdown marks stripped.
KNOWN_PARTS = (
    "summary",
    "overview",
    "the cameras",
    "people",
    "what happened",
    "breakdown",
    "points for counsel",
    "comparison to report",
    "questioning and rights",
    "commands, warnings, and rights",
    "commands, warnings and rights",
    "searches, seizures and force",
    "searches and force",
    "statements that matter",
    "names, places, and dates",
    "names, places and dates",
    "gaps and unclear parts",
    "unclear parts",
    "what was decided",
    "who is to do what",
    "questions left open",
    "rulings and dates",
    "arguments",
    "testimony",
    "next steps",
    "the account given",
    "admissions and changes",
    "rights and pressure",
    "requests, threats or pressure",
    "key points",
    "arrangements made",
    "what each person said",
)
_PART_LINE = re.compile(r"^[#*\s]*([^\n:]{2,60}?)[\s*]*:?[\s*]*$")


_BOLD_LINE = re.compile(r"^\s*\*\*([^*\n]{2,60}?)\**:?\**\s*$")
_CAPS_LINE = re.compile(r"^\s*([A-Z][A-Z ,'&/-]{2,59})\s*:?\s*$")


def with_heading_colons(text: str) -> str:
    """The template's parts written as headings without their colons get them
    back, and a short line the model set in bold or in capitals is read as a
    heading too, so every reader of the text sees the same headings."""

    def cased(words: str) -> str:
        # A heading in capitals reads as shouting on a page; sentence case.
        return words[0] + words[1:].lower() if words.isupper() else words

    out = []
    for raw in (text or "").splitlines():
        match = _PART_LINE.match(raw)
        if match and match.group(1).strip().lower() in KNOWN_PARTS:
            out.append(cased(match.group(1).strip()) + ":")
            continue
        bold = _BOLD_LINE.match(raw)
        if bold and not bold.group(1).strip().endswith((".", "?", "!")):
            out.append(bold.group(1).strip().rstrip(":") + ":")
            continue
        caps = _CAPS_LINE.match(raw)
        if caps and len(caps.group(1).split()) <= 6:
            out.append(cased(caps.group(1).strip()) + ":")
            continue
        out.append(raw)
    return "\n".join(out)


def system_message(ground_rules: str, template: str, answer_format: str) -> str:
    return "\n\n".join(part for part in (ground_rules, template, answer_format) if part)


def summary_growth(length: str, transcript_tokens: int) -> float:
    """How many times its ordinary size a Summary of this length may run to,
    by how much transcript it is written from (v1.294.0): 1 up to about half
    an hour of talk, then in proportion, SUMMARY_GROWS_MOST at most. A Short
    summary never grows."""
    if length == "short":
        return 1.0
    growth = (transcript_tokens or 0) / SUMMARY_GROWS_PAST
    return round(max(1.0, min(SUMMARY_GROWS_MOST, growth)), 1)


def length_line(length: str, growth: float = 1.0, written_out: bool = False) -> str:
    """The Length line, its words grown with the recording and rounded to the
    hundred. A template that writes the words out is never given a length
    to fit (v1.295.0)."""
    if written_out:
        return WRITTEN_OUT_LINE
    if length not in LENGTH_LINES:
        length = "standard"
    if growth <= 1 or length == "short":
        return LENGTH_LINES[length]
    words = int(round(LENGTH_WORDS[length] * growth / 100)) * 100
    if length == "detailed":
        return f"Write up to about {words:,} words; be thorough."
    return f"Keep the whole summary to about {words:,} words."


def summary_input(
    focus: str,
    length: str,
    seen: int = 0,
    digest: bool = False,
    growth: float = 1.0,
    written_out: bool = False,
) -> str:
    """The length line, the Focus, and what to make of the picture: the Digest
    when there is one, else the camera block."""
    parts = [length_line(length, growth, written_out)]
    if focus.strip():
        parts.append(
            f"Concentrate on: {focus.strip()}. Keep every part, but weight the "
            "content toward this."
        )
    if digest:
        parts.append(
            "The record of this recording is complete: every stretch of the "
            "words and the picture is in it. Write one account from it, choose "
            "what matters, and leave the rest out rather than listing it."
        )
    elif seen > 0:
        lines = "line" if seen == 1 else "lines"
        parts.append(
            f"The camera block has {seen} {lines}; draw on the ones that add "
            "a fact the words do not, and leave the rest out rather than "
            "listing them."
        )
    return "\n".join(parts)


def with_camera_rules(answer_format: str, seen) -> str:
    """The answer format, with the camera rules after it when a block is given."""
    return answer_format + ("\n\n" + CAMERA_RULES if seen else "")


# A Digest's lines are marked, and until v1.87.1 nothing told the model what
# the marks meant or that the picture belongs in an account of what happened:
# asked for a timeline over twelve cameras, it left the camera out.
RECORD_RULES = (
    "A record's lines are marked: (said) is what the words say; (seen) is what "
    "the camera showed at that time and not the words; (both) is both. A line "
    "marked (seen) or (both) is a camera fact: use it under the camera rules, "
    'written as "the camera shows ..." and cited with its line\'s time. Asked '
    "what happened, for a timeline, or what a stretch shows, give what the "
    "camera showed alongside what was said, in time order; the picture is part "
    "of the record and is never left out because the question said transcript. "
    "In a timeline or a list, a line that rests on the picture begins with "
    "Camera: so a reader can tell a description from a spoken fact."
)


def with_record_rules(answer_format: str) -> str:
    """The answer format, the camera rules and the record's marks after it,
    for a call that reads a Digest (v1.87.1)."""
    return answer_format + "\n\n" + CAMERA_RULES + "\n\n" + RECORD_RULES


def with_narrative_rules(answer_format: str) -> str:
    """The answer format with the one-account guardrails (a Summary from the Digest)."""
    return answer_format + "\n\n" + NARRATIVE_RULES


def suggestions_input(unnamed: list[str], known: list[str]) -> str:
    return (
        f"Unnamed speakers: {', '.join(unnamed)}\n"
        f"Known names: {', '.join(known) if known else 'none'}"
    )


def fits(
    *texts: str, answer_cap: int, window: int | None = None, extra: int = 0
) -> bool:
    """Whether the prompt and the answer fit the engine's window, by the estimate.

    The window is the Engine window setting as the caller read it; without
    one, the chapter's starting value. `extra` is what the estimate cannot
    read from text: a Moment's frames, counted by video_tokens().
    """
    if window is None:
        window = ENGINE_WINDOW
    return sum(tokens(text) for text in texts) + extra + answer_cap <= window


# The camera (Phase 4) ----------------------------------------------------------------
#
# The engine reads a clip as frames, each cut into patches of 28 by 28 pixels
# and every two frames taken together, so a frame's cost is its patches and a
# clip's cost is half its frames' worth. Read from the Qwen3-VL report and
# checked against the office's engine, which charged 226 tokens for a three
# second clip of 320 by 180 at two frames a second.
PATCH = 28


def video_tokens(frames: int, height: int, width: int | None = None) -> int:
    """The app's estimate of what a clip costs the engine, never its count."""
    if frames <= 0 or height <= 0:
        return 0
    width = width or round(height * 16 / 9)
    patches = math.ceil(height / PATCH) * math.ceil(width / PATCH)
    return math.ceil(frames / 2) * patches


def moment_input(
    lines: list[Line], span_start: float, span_end: float, previous: str = ""
) -> str:
    """The words spoken in the clip, as the model is told them, with the span;
    for a record span, what the previous span showed as well."""
    head = (
        f"This clip runs from {clock(span_start)} to {clock(span_end)} of the "
        "recording."
    )
    if not lines:
        said = f"{head} No words were transcribed in this clip."
    else:
        said = f"{head} The words spoken in this clip were:\n{render(lines)}"
    if previous.strip():
        said += f"\n\nThe clip before this one showed: {previous.strip()}"
    return said


def span_of(moment) -> tuple[float, float]:
    """A Moment's span, or its time twice when it has none."""
    start = getattr(moment, "span_start", 0.0) or 0.0
    end = getattr(moment, "span_end", 0.0) or 0.0
    if end > start:
        return start, end
    return moment.at, moment.at


def span_clock(moment) -> str:
    """A Moment's time as the lines print it: its span when it has one."""
    start, end = span_of(moment)
    if end > start:
        return f"{clock(start)}-{clock(end)}"
    return clock(moment.at)


def digest_input(
    number: int, total: int, start: float, end: float, words: str, camera: str
) -> str:
    """One window as the Digest's call is told it."""
    head = (
        f"Window {number} of {total}, from {clock(start)} to {clock(end)} of the "
        "recording. The words spoken in it:"
    )
    parts = [f"{head}\n{words}" if words else f"{head}\n(none transcribed)"]
    if camera:
        parts.append(camera)
    return "\n\n".join(parts)


def digest_block(text: str) -> str:
    """The Digest as Summary, Chat and the Case Chat are told it."""
    if not text.strip():
        return ""
    return RECORD_HEADING + "\n" + text.strip()


TIME_IN_QUESTION = re.compile(r"\b(\d{1,2}):(\d{2})(?::(\d{2}))?\b")


def times_in(question: str, length: float = 0.0) -> list[float]:
    """The times a question names, in seconds: h:mm:ss, or m:ss (read as h:mm
    when that alone fits the recording)."""
    found: list[float] = []
    for match in TIME_IN_QUESTION.finditer(question or ""):
        first, second, third = match.groups()
        if third is not None:
            seconds = int(first) * 3600 + int(second) * 60 + int(third)
        else:
            seconds = int(first) * 60 + int(second)
            if (
                length
                and seconds > length
                and int(first) * 3600 + int(second) * 60 <= length
            ):
                seconds = int(first) * 3600 + int(second) * 60
        if seconds not in found:
            found.append(float(seconds))
    return found


def near_descriptions(moments: list, times: list[float], most: int) -> list:
    """The described Moments whose spans hold the times asked about, else the
    nearest within a minute, at most `most`, in time order."""
    if not times or most <= 0:
        return []
    chosen: dict = {}
    for when in times:
        holding = [
            one
            for one in moments
            if span_of(one)[1] > span_of(one)[0]
            and span_of(one)[0] <= when <= span_of(one)[1]
        ]
        if not holding:
            near = sorted(
                (one for one in moments if abs(one.at - when) <= 60),
                key=lambda one: abs(one.at - when),
            )[:1]
            holding = near
        for one in holding:
            chosen[one.pk] = one
    return sorted(chosen.values(), key=lambda one: one.at)[:most]


def near_block(moments: list) -> str:
    if not moments:
        return ""
    return (
        "\n\n"
        + NEAR_HEADING
        + "\n"
        + "\n".join(
            f"{span_clock(one)} [camera] {camera_line_text(one, mark_edited=True)}"
            for one in moments
        )
    )


def question_input(
    lines: list[Line], at: float, span_start: float, span_end: float, question: str
) -> str:
    """The frames' time, the words around it, and the question, as the model is told."""
    head = (
        f"The frames are from {clock(at)} of the recording; the words spoken "
        f"from {clock(span_start)} to {clock(span_end)} were:"
    )
    words = render(lines) if lines else "(none transcribed)"
    return f"{head}\n{words}\n\nThe question: {question.strip()}"


def still_tokens(frames: int, height: int, width: int | None = None) -> int:
    """What a few separate frames cost: each its own patches, none paired."""
    if frames <= 0 or height <= 0:
        return 0
    width = width or round(height * 16 / 9)
    return frames * math.ceil(height / PATCH) * math.ceil(width / PATCH)


def lines_in_span(lines: list[Line], span_start: float, span_end: float) -> list[Line]:
    """The lines that start inside the span; the neighbours when none does."""
    inside = [line for line in lines if span_start <= line.start < span_end]
    if inside:
        return inside
    before = [line for line in lines if line.start < span_start]
    after = [line for line in lines if line.start >= span_end]
    return before[-1:] + after[:1]


def camera_line_text(moment, mark_edited: bool = False) -> str:
    """A Moment's words: its question in front when it answered one, and, for
    the model's block, a mark at the end when staff put their own words in,
    so the heading's "a model's descriptions" is honest for every line. The
    exports have their legend and their provenance row for that."""
    question = (getattr(moment, "question", "") or "").strip()
    text = (moment.text or "").strip()
    if question:
        text = f'(asked "{question}") {text}'
    if mark_edited and getattr(moment, "edited", False):
        text = f"{text} (edited by staff)"
    return text


def camera_lines(moments) -> str:
    """The Moments as Summary and Chat are told them, or nothing."""
    said = [
        f"{span_clock(one)} [camera] {camera_line_text(one, mark_edited=True)}"
        for one in moments
    ]
    if not said:
        return ""
    return CAMERA_HEADING + "\n" + CAMERA_NOTE + "\n" + "\n".join(said)


def trim_camera_lines(moments, budget: int = CAMERA_BLOCK_TOKENS) -> list:
    """The Moments whose block fits the budget, in time order.

    Every asked Moment is kept; the record's are spread evenly over the
    recording, fewer each step, until the block fits. Used only without a
    Digest (chapter 6).
    """
    moments = sorted(moments, key=lambda one: one.at)
    if tokens(camera_lines(moments)) <= budget:
        return moments
    kept = [one for one in moments if getattr(one, "source", "") != "interval"]
    intervals = [one for one in moments if getattr(one, "source", "") == "interval"]
    count = len(intervals)
    while count > 0:
        step = len(intervals) / count
        spread = [intervals[int(n * step)] for n in range(count)]
        chosen = sorted(kept + spread, key=lambda one: one.at)
        if tokens(camera_lines(chosen)) <= budget:
            return chosen
        count -= max(1, count // 10)
    return kept


def history_that_fits(
    turns: list[tuple[str, str]], budget: int | None = None
) -> list[tuple[str, str]]:
    """The last question-and-answer pairs within the budget, oldest dropped first."""
    if budget is None:
        budget = HISTORY_TOKENS
    kept: list[tuple[str, str]] = []
    used = 0
    for question, answer in reversed(turns):
        cost = tokens(question) + tokens(answer)
        if used + cost > budget:
            break
        kept.insert(0, (question, answer))
        used += cost
    return kept


# Evidence, found before the model is asked ------------------------------------------
#
# A name from text has two honest sources: a self-introduction ("This is
# Detective Ruiz", "my name is Maria"), which names the speaker of that line,
# and a form of address at the edge of a turn ("Maria, ...", "..., thanks
# Maria"), which names the other party. The app finds both with plain patterns
# and hands them to the model with their line numbers, so the model reasons
# from evidence rather than from the whole transcript at once, and a suggested
# name is kept only when the text backs it.

INTRODUCES = re.compile(
    r"\b(?i:this is|my name is|i am|i'm|it's|speaking with|you're speaking to)\s+"
    r"((?:[A-Z][\w'.-]+\s?){1,4})",
)
ADDRESSES = re.compile(
    r"(?:^|(?<=[,.!?] ))((?:[A-Z][\w'.-]+\s?){1,3}),\s"
    r"|,\s((?:[A-Z][\w'.-]+\s?){1,3})[.!?]?$"
)
# A greeting and a name with no comma between them (v1.105.0): "Hey Tony",
# "thanks Maria". The commonest way a name is spoken, and it names the
# person spoken to; without it the app held no evidence against giving the
# name to the one who said it.
GREETS = re.compile(
    r"\b(?i:hey|hi|hello|yo|thanks|thank you|bye|goodbye|sorry|"
    r"good morning|good afternoon|good evening|good night|morning),?\s+"
    r"((?:[A-Z][\w'.-]+\s?){1,3})"
)
# How the evidence backs a name for a Speaker (v1.105.0).
SAYS_SO, ADDRESSED = "introduces", "addressed"
NOT_NAMES = {
    "i'm",
    "i'll",
    "i've",
    "i'd",
    "it's",
    "you",
    "we",
    "he",
    "she",
    "they",
    "what",
    "why",
    "how",
    "where",
    "who",
    "can",
    "do",
    "did",
    "let",
    "let's",
    "come",
    "go",
    "get",
    "stop",
    "wait",
    "look",
    "listen",
    "just",
    "now",
    "there",
    "here",
    "guys",
    "everyone",
    "everybody",
    "buddy",
    "bro",
    "dude",
    "yeah",
    "yep",
    "nope",
    "nah",
    "oh",
    "uh",
    "um",
    "alright",
    "sure",
    "wow",
    "god",
    "boss",
    "anyway",
    "actually",
    "really",
    "maybe",
    "honestly",
    "i",
    "the",
    "a",
    "an",
    "this",
    "that",
    "it",
    "yes",
    "no",
    "okay",
    "ok",
    "sir",
    "ma'am",
    "man",
    "hey",
    "hello",
    "hi",
    "well",
    "so",
    "and",
    "but",
    "officer",
    "detective",
    "sergeant",
    "your",
    "honor",
    "thank",
    "thanks",
    "please",
    "right",
}


def _clean(name: str) -> str:
    words = [
        w for w in name.strip().strip(".,").split() if w.casefold() not in NOT_NAMES
    ]
    return " ".join(words[:3])


def evidence(lines: list[Line]) -> list[dict]:
    """Every self-introduction and form of address, with its line and speaker."""
    found = []
    for line in lines:
        for match in INTRODUCES.finditer(line.text):
            name = _clean(match.group(1))
            if name:
                found.append(
                    {
                        "kind": "introduces",
                        "line": line.number,
                        "speaker": line.speaker.replace(" (corrected)", ""),
                        "name": name,
                    }
                )
        addressed = [
            _clean(match.group(1) or match.group(2) or "")
            for match in ADDRESSES.finditer(line.text)
        ] + [_clean(match.group(1)) for match in GREETS.finditer(line.text)]
        # A name the line introduces is not also one it calls somebody by
        # ("Hi, I'm Maria Lopez" greets nobody called Maria).
        own = {
            word.casefold()
            for one in found
            if one["line"] == line.number and one["kind"] == "introduces"
            for word in one["name"].split()
        }
        said: set[str] = set()
        for name in addressed:
            if own & {word.casefold() for word in name.split()}:
                continue
            # One entry a name a line: "Hey Tony, ..." matches both patterns.
            if name and name.casefold() not in said:
                said.add(name.casefold())
                found.append(
                    {
                        "kind": "addresses",
                        "line": line.number,
                        "speaker": line.speaker.replace(" (corrected)", ""),
                        "name": name,
                    }
                )
    return found


def evidence_lines(found: list[dict]) -> str:
    """The evidence as the model reads it, or a plain word when there is none."""
    if not found:
        return (
            "Evidence found in the transcript: none. Only roles can be told, if that."
        )
    out = ["Evidence found in the transcript:"]
    for one in found[:60]:
        if one["kind"] == "introduces":
            who = one["speaker"] or "the speaker"
            out.append(
                f"- line {one['line']}: {who} introduces themselves as {one['name']}"
            )
        else:
            # Which way it points is said outright (v1.105.0): the name is
            # the other person's.
            who = one["speaker"] or "the speaker"
            out.append(
                f"- line {one['line']}: {who} calls someone else {one['name']} "
                f"(so {one['name']} is not {who})"
            )
    return "\n".join(out)


def roles_line(roles: list[str]) -> str:
    return (
        f"Roles to choose from: {', '.join(roles)}"
        if roles
        else "Roles to choose from: any plain role word"
    )


def backed_by_evidence(name: str, found: list[dict]) -> bool:
    """Whether some evidence line carries this name, ignoring case and order."""
    wanted = {w.casefold() for w in name.split()}
    for one in found:
        theirs = {w.casefold() for w in one["name"].split()}
        if wanted & theirs:
            return True
    return False


def name_basis(name: str, speaker: str, found: list[dict]) -> dict | None:
    """The evidence line that backs this name for this Speaker, with how it
    backs it, or nothing (v1.105.0). SAYS_SO when the Speaker says the name
    of themselves; ADDRESSED when a different Speaker calls someone by it and
    this one never does. A name a Speaker calls someone else by is the other
    person's, whatever the engine says: on the office's copy three name
    suggestions in nine were for the one who said "Hey ..."."""
    wanted = {w.casefold() for w in name.split()}

    def carries(one: dict) -> bool:
        return bool(wanted & {w.casefold() for w in one["name"].split()})

    own = [one for one in found if one["speaker"] == speaker and carries(one)]
    for one in own:
        if one["kind"] == "introduces":
            return {**one, "basis": SAYS_SO}
    if own:
        return None
    others = [one for one in found if carries(one)]
    # Somebody else says the name of themselves: it is theirs.
    if any(one["kind"] == "introduces" for one in others):
        return None
    for one in others:
        if one["kind"] == "addresses":
            return {**one, "basis": ADDRESSED}
    return None


# Suggestions the app keeps ---------------------------------------------------------

RANK = {"high": 2, "medium": 1, "low": 0}
LABEL = re.compile(r"^(side\d+)?speaker\d+$|^side\d+$")


def looks_like_a_label(name: str) -> bool:
    """Speaker 3, SPEAKER_02, Side 1 Speaker 2: the app's or the engine's own labels."""
    squashed = re.sub(r"[\s_\-]+", "", name).lower()
    return bool(LABEL.match(squashed))


def keep_suggestions(
    raw: list[dict],
    unnamed: list[str],
    taken: set[str],
    lines: list[Line],
    found: list[dict] | None = None,
) -> list[dict]:
    """The chapter's five checks, in order, on what the model proposed.

    With `found`, the evidence-first rule as well: a name (not a role) the
    evidence does not back is dropped, since a name from nowhere is a guess.
    """
    by_number = {line.number: line for line in lines}
    voices = {plain_speaker(line.speaker) for line in lines if line.speaker.strip()}
    kept: dict[str, dict] = {}
    for one in raw:
        speaker = str(one.get("speaker", "")).strip()
        name = str(one.get("name", "")).strip()
        confidence = str(one.get("confidence", "")).strip().lower()
        try:
            number = int(one.get("line"))
        except (TypeError, ValueError):
            continue
        if speaker not in unnamed or number not in by_number:
            continue
        if confidence not in ("high", "medium"):
            continue
        if not name or name.lower() == "unknown" or looks_like_a_label(name):
            continue
        if name.casefold() in {held.casefold() for held in taken}:
            continue
        kind = str(one.get("kind", "name"))
        quote = str(one.get("quote", "")).strip()[:300]
        basis = ""
        if found is not None and kind != "role":
            # The evidence has to point at this Speaker (v1.105.0), and the
            # line shown is the app's own evidence, not the engine's pick.
            backing = name_basis(name, speaker, found)
            if backing is None:
                continue
            basis = backing["basis"]
            if backing["line"] in by_number:
                number = backing["line"]
                quote = ""
            # With three voices or more, who was spoken to is a guess.
            if basis == ADDRESSED and len(voices) > 2:
                confidence = "medium"
        line = by_number[number]
        candidate = {
            "speaker": speaker,
            "name": name,
            "kind": kind if found is not None else str(one.get("kind", "name")),
            "confidence": confidence,
            "basis": basis,
            "line": number,
            "segment_id": line.segment_id,
            "start": line.start,
            "quote": quote or line.text[:300],
        }
        # One suggestion per Speaker: the first, unless a later one is surer.
        already = kept.get(speaker)
        if already is None or RANK[confidence] > RANK[already["confidence"]]:
            kept[speaker] = candidate

    # The same name is never suggested for two Speakers: the higher wins.
    best_for_name: dict[str, dict] = {}
    for candidate in kept.values():
        key = candidate["name"].casefold()
        rival = best_for_name.get(key)
        if rival is None or RANK[candidate["confidence"]] > RANK[rival["confidence"]]:
            best_for_name[key] = candidate
    return [c for c in kept.values() if best_for_name[c["name"].casefold()] is c]

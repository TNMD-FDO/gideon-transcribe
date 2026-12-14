# 32. Uploads are always written by Qwen3-ASR and their voices told apart by Nemotron; Whisper stays for live recordings

Date: 2026-12-14. Status: accepted by the maintainer (the drawing
`docs/spec/mockups/phase-1-transcription-defaults-one-recogniser.html`,
judged on 2026-12-13, and "Yes, build it" on 2026-12-14). Release: v1.270.0.
It changes ADR 0025, which made the recogniser a choice, and Phase 5
chapter 4, which made the diarizer one.

## Context

The Transcription defaults page offered two choices that an office no
longer makes:

- **Recogniser**, Whisper or Qwen3-ASR (ADR 0025), Whisper by default. The
  office that wrote the app moved its uploads to Qwen3-ASR when it was
  built and has not gone back: it has the words right far more often, does
  not loop or invent words over silence, places its lines truly, and keeps
  each part of a mixed call in its own language.
- **Diarizer**, Nemotron or pyannote (Phase 5 chapter 4), Nemotron by
  default since v1.80.0. pyannote needs a gated model and a Hugging Face
  token and was kept as a way back that nobody took.

A choice that has one right answer is a way to be wrong. A new office that
left Recogniser alone got the weaker recogniser for its uploads without
knowing there was another. And the page read as if Whisper could be taken
out, when it cannot: a recording made in the app is written while the
person is still speaking, on the Fast lane, and that is Whisper's work.

ADR 0025 kept Whisper as the default for one more reason: an office with
no engine for the AI assistant needs Whisper to translate. From v1.269.0
(ADR 0031) an office on its own has the full model as its Local engine, so
that reason no longer holds for an office that wants translation.

## Decision

- **An upload is always written by Qwen3-ASR.** The setting Recogniser is
  retired. The app sends `recogniser=qwen3-asr` for every uploaded
  Recording, and for Process again whatever wrote the Transcript before.
- **A recording made in the app is always written by Whisper**, as before,
  on the Fast lane when the office has one. This is not on the way out.
  Which Whisper model is still a setting, now named **Whisper model for
  live recordings**, the same key (`model`) and the same two choices; it is
  greyed while Live recording is off on the Features page, since nothing
  asks Whisper for words then, and its value is kept.
- **Voices are always told apart by Nemotron.** The setting Diarizer is
  retired. The app no longer sends a speaker-count hint or asks for
  speaker embeddings, which only pyannote took.
- **The page says what is fixed.** Transcription defaults opens with a box,
  "How recordings are transcribed here", that is not a setting: uploads by
  Qwen3-ASR, recordings made in the app by Whisper, speakers by Nemotron,
  and who writes the English. Under it are only the settings that can be
  changed, in two groups: those for uploads and recordings made in the app
  alike, and those for recordings made in the app only.
- **Nothing stored is converted.** A Transcript keeps what wrote it, in its
  Provenance, on Details and in the notices, and reads as it did. A stored
  value for either retired setting is left in the database and never read
  (as `unit_voice_roles` was, v1.158.0). No migration.

## What the drawing got wrong, and what was built instead

The drawing moved **Translate mixed-language Recordings to English
automatically** into the group for recordings made in the app only, on the
word that it "does nothing for uploads" under Qwen3-ASR. That was a
misreading by the session that drew it. Under Qwen3-ASR the service still
reports a mixed Recording, and by ADR 0026 the mixed rule then asks the AI
assistant's engine for the English (`translation.asked`), keeping the words
as spoken. So the setting stays where it was, in the group for every
recording, with its key and its name unchanged and its words made true for
both: an upload's English is the engine's, line by line; a recording made
in the app is translated whole by Whisper. No behaviour of the setting
changes. The drawing's "As proposed" view therefore shows five settings in
the first group and one in the second, not four and two.

The drawing's box also said only that the engine writes the English. A
recording made in the app can ask for English too, and Whisper writes
that; the box as built says both.

## Consequences

- **An office that had left Recogniser at Whisper** has its next upload
  written by Qwen3-ASR. The model was fetched at install (from v1.160.0)
  and the `recogniser` container is part of every transcription install,
  so nothing is fetched.
- **Translate to English on an upload needs the AI assistant's engine**
  for every office now, not only for those that had chosen Qwen3-ASR. An
  office with no engine sees the tick greyed with its reason on the Upload
  page, and its uploads are transcribed in the language spoken. A recording
  made in the app is still translated by Whisper. The release notes say
  this first.
- **An office that had chosen pyannote** has its next Run diarized by
  Nemotron: up to eight voices, and no speaker-count hint. The Upload
  page's hint was already greyed under Nemotron and now is for everyone.
- **Languages.** The Upload page's Spoken language list is still Whisper's,
  about a hundred languages. Qwen3-ASR's aligner, which times the words,
  covers eleven, English and Spanish among them
  (`docs/research/qwen3-asr.md`). What Qwen3-ASR does with an upload in a
  language outside its own was never tried here, and an office with such
  uploads no longer has Whisper as a way round for them. Not tested; the
  first office to meet it should say so, and the answer may be a way to
  send one upload to Whisper, which this record does not rule out.
- **Process again** on a Recording Whisper wrote gives a Transcript
  Qwen3-ASR wrote; the Provenance keeps both processings.
- **The clock re-read** (ADR 0023) is Whisper's and runs only on
  Transcripts Whisper wrote, which from now on are recordings made in the
  app and Transcripts from before.

## Left as it is, on purpose

This release changes what the app asks for and what the page offers. It
does not take anything out of the service or the install, each of which is
its own piece of work with its own drawing or plan:

- The WhisperX service still carries Whisper's upload path and pyannote;
  the app no longer asks for either. Whisper itself stays for good.
  Corrected 2026-12-14: "Whisper's upload path" was loose. Whisper in the
  service is one path and a recording made in the app uses all of it, so
  nothing of Whisper's comes out. pyannote was taken out in v1.273.0,
  service 0.9.0 (ADR 0033).
- The Upload page still shows the speaker-count hint, greyed, with its
  reason. Taking it off the page is a page change and is drawn first.
  Taken off the page in v1.271.0, from the drawing
  `docs/spec/mockups/phase-1-upload-page-without-the-speaker-hint.html`.
- The Status page still reports pyannote as installed or not, and the
  install still asks for the Hugging Face token pyannote's model needs.
  Both mended in v1.272.0: the Status page names Nemotron alone, and the
  install asks for no token (the file is made empty so the stack starts).
  The service's own model fetch fetched pyannote where a token was
  stored, until v1.273.0 took the model out of the list (ADR 0033).
- `docs/whisperx-api.md`, the service's contract, is unchanged: the fields
  are still there for another Consumer. Changed in v1.273.0: the fields
  stay known and are refused, at `/v1/`, by the exception ADR 0033 records.

## Sources

- ADR 0025, ADR 0026, ADR 0031; Phase 5 chapter 4.
- `docs/research/qwen3-asr.md` (the trial of 2026-10-26).
- The drawing named above, and the maintainer's words of 2026-12-13:
  Whisper stays for live recordings, for good; only the upload-side
  choices on Transcription defaults go; the Whisper model for live
  recordings stays a setting on the page.

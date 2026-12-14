# 33. pyannote is taken out of the WhisperX service, and `/v1/` changes without a `/v2/`

Date: 2026-12-14. Status: accepted by the maintainer (the plan of
2026-12-14, and "Yes, build it"). Release: v1.273.0, service 0.9.0. It
finishes ADR 0032, changes ADR 0014, which made the diarizer a choice, and
takes one exception to the contract's own rule on breaking changes.

## Context

ADR 0032 (v1.270.0) had the app tell voices apart with Nemotron alone. The
app stopped sending `diarizer=pyannote`, the speaker-count hint and the
request for speaker embeddings. v1.271.0 took the hint off the Upload page
and v1.272.0 took pyannote off the Status page and the token question out
of the install.

What was left was inside the service, where nothing reached it:

- the pyannote diarization pipeline, loaded on the card when a job asked;
- its model, `pyannote/speaker-diarization-community-1`, the one model in
  `models.yaml` behind a licence gate;
- the Hugging Face token that opened the gate, as a Compose secret, a key
  in the service's `.env`, and a file the install had to make;
- a section of the contract, of the service's README and of the install
  guide telling an office to make an account, accept the model's
  conditions and create a token;
- one line in every model fetch that said a gated model was skipped, which
  read as a fault to an office that had given no token.

Code that no test on a real card would ever run again is a way to be
wrong later, and setup instructions for a thing nobody uses cost every new
office an hour and a shared account.

ADR 0032 also said the service "still carries Whisper's upload path". That
was loose. Whisper in the service is one path, and a recording made in the
app uses all of it. Nothing of Whisper's comes out, here or later.

## Decision

- **The service has one diarizer, Nemotron.** The `diarizer` field stays in
  the request with the one value `nemotron`, so a Consumer that sends it
  changes nothing. `pyannote` is refused, `400 invalid`, with a message
  that names the version it was taken out in.
- **A speaker-count hint and a request for speaker embeddings are refused
  whatever else the job says**, with the reason classes they already had
  under Nemotron (`hint_not_supported`, `embeddings_not_supported`). Both
  fields stay known, so a Consumer still sending one is told why and not
  merely that the field is unknown. Every result still echoes `speakers`
  (empty) and `return_speaker_embeddings` (false), so the result's shape is
  the one it has always had.
- **The gated model leaves `models.yaml`**, and the model fetch reads no
  token and says nothing about a gate. Every model the service fetches is
  open.
- **The Hugging Face token leaves the service**: the Compose secret, the
  mount in both copies of the service, and the key `HF_TOKEN_FILE`. The
  install no longer makes the file (v1.272.0 made it empty so the stack
  would start; nothing needs it now).
- **`/v1/status` reports `diarizers` as `nemotron` and `voices`.**
- **The pyannote.audio package stays in the image, at its pin.** WhisperX
  requires it and its voice-activity detection is built on it, with
  weights that ship inside WhisperX and need no token. No pin moves, so
  `docs/research/whisperx-pinned-stack.md` stands as it is.
- **The contract changes at `/v1/`, not at a new `/v2/`.** See below.

## The exception to the contract's rule

`docs/whisperx-api.md` says the API is versioned by path, "so a breaking
change gets `/v2/` rather than a surprise". Refusing a value the service
accepted yesterday is a breaking change for a Consumer that sends it.

The exception is taken on purpose:

- The service was built for a second Consumer, and none is known. On the
  office's own server one name holds a token, the app's.
- The app, the only known Consumer, stopped sending every one of the
  three things in v1.270.0.
- A `/v2/` would mean two addresses, one of which exists to keep a choice
  nobody makes, with the gated model, the token and the pipeline kept
  behind it. That is the thing this decision removes.

The cost is real for an office that did build a second Consumer and had it
ask for pyannote: its jobs are refused at submit from service 0.9.0, each
with a message that says what to send instead. The release notes say this
first. The service's version moves from 0.8.2 to 0.9.0 to mark it.

## Consequences

- **Given up for good**, short of going back a version: a speaker count
  given by the person uploading, more than eight voices in one recording,
  and per-speaker vectors from the diarizer. The app offered none of them
  after v1.270.0. Voices are compared through the voices model (ADR 0021),
  which is unchanged.
- **Old Transcripts are untouched.** A Transcript whose speakers pyannote
  told apart keeps that in its Provenance, on Details, in exports and in
  the accuracy notice. A Live recording's whole-file speakers pass, which
  exists because Nemotron's labels carry no voice print, is unchanged.
- **An office that gave a token before** keeps three things the upgrade
  does not touch and nothing reads: the file
  `whisperx-service/secrets/hf_token`, the line `HF_TOKEN_FILE=` in the
  service's `.env`, and the model's copy in the model folder (about
  33 MB). The release notes give the commands to remove them, and the
  token can then be deleted at Hugging Face. They are left by the upgrade
  so that going back to v1.272.0 finds pyannote working at once.
- **The transcription image is rebuilt** at the upgrade, because the
  service's own code is in it. The pinned packages are untouched, so only
  the image's last layers change.
- **Not testable before a server with a card.** The service's tests and
  the app's run without one. The first real proof of a release like this
  is on the office's server: both copies of the service start and report
  healthy, then one upload with speakers and one recording made in the
  app with speakers each come back with their speakers.

## The way back

`./transcribe upgrade v1.272.0` returns the service at 0.8.2. Where the
token and the model were left in place, pyannote answers again at once.

## Sources

- The plan put to the maintainer on 2026-12-14 and their word on it.
- `docs/whisperx-api.md`, its sentence on versioning by path, and its
  amendment of 2026-12-14.
- ADR 0014, ADR 0021, ADR 0032.
- A read-only look at the office's server on 2026-12-14: the names in the
  service's tokens file (one), and what the service reported of its
  diarizers.

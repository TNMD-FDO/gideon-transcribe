# 34. Other programs call the app at an Endpoint, and never the WhisperX service

Date: 2026-12-27. Status: accepted by the maintainer (the choices of
2026-12-27: "other machines too", "I want endpoint control and visibility
in the app", and the recommendation taken on one way in for every program).
Release: none yet; Phase 13 chapter 17 is specified and not built. It
narrows the WhisperX service contract's "Operating notes for a second
Consumer" and leaves ADR 0003 as it stands.

## Context

The WhisperX service was built so that a second application could use it
beside the app: a token of its own in the tokens file, a place on the
service's Docker network, and the job API under `/v1/`. Nothing had ever
used that.

On 2026-12-21 the office's other project, GIDEON, asked in the box ledger
for a transcription endpoint for dictation in its chat box, and proposed
that way in: a Docker network of its own, `gideon_speech`, joined by its
API container and the service's container, with a key of the service's.
That would have been a second coupling between the two projects at the
level of Docker, beside the shared engine that ADR 0003 names as the one.

The maintainer then widened the question. The endpoint is to serve other
programs of the office too, some of them on other machines, and the Admin
is to see and control all of it from the Panel.

The service's own way in cannot give either. A program on another machine
cannot join a Docker network on the server, and the service publishes no
port on purpose. And the service's tokens are lines in a file on the
server, read by the service alone. The app is given neither the Docker
socket (ADR 0009) nor the service's files, so it cannot add a token, pause
one or see who used one.

## Decision

Another program reaches transcription through the app and through nothing
else.

- The app answers `POST /v1/audio/transcriptions` at the office's own
  address, behind the same front door, certificate and allowed networks as
  its pages. A program that may call is a **Service**: an Admin adds it in
  the Panel, and the app makes its key, checks it, limits it, records its
  calls and can stop it at once.
- The app hands the sound to the Fast lane of the WhisperX service under
  the app's own token and answers with the words. The app stays the one
  holder of a token of that service that is not a person's at a terminal.
- No program outside this project is given a token of the WhisperX
  service, a place on one of this project's Docker networks, or the
  address of one of its containers. GIDEON is a Service like any other and
  calls the same address.
- The Endpoint serves the Fast lane's two Whisper models, `large-v3-turbo`
  where a call names none and `large-v3` where it asks, and the choices the
  office has made for its own uploads and Live recordings are not touched
  by it.
- Gideon Transcribe always takes precedence. A call waits last in line on
  the lane, behind every job of the app's own, and the maintainer's words
  for it are in Phase 13 chapter 17.

## Why not the service's own tokens

- **The Panel could only watch.** The app would have to read the service's
  job rows to show use, and could change nothing: adding or stopping a
  caller would stay a command at a terminal on the server.
- **Other machines could not call.** The service has no route from outside
  Docker, and giving it one would put a second front door, a second
  certificate and a second allow-list beside the app's.
- **The service has no limits by caller.** It runs one job at a time for
  everybody and leaves caps to each Consumer. A program that misbehaved
  would stand in the same line as a Live recording with nothing to hold it
  back but its own manners.
- **Two places would hold who may call.** Keys in a file for some programs
  and in the Panel for others is the arrangement an Admin gets wrong.

## Consequences

- A call passes through the web tier, which also answers the office's
  pages. The app holds only so many calls at once and refuses the rest as
  busy, and a call is given up after a set time. A flood from one Service
  is stopped by its own calls a minute before it reaches the lane.
- A call costs a second hop: the app receives the file and sends it on.
  For sound of a few minutes at most this is small beside the
  transcription itself.
- The app keeps a line for every call and counts them into Usage. It keeps
  nothing of the sound or the words, as the service keeps nothing.
- GIDEON's container must reach the app's address and trust the app's
  certificate, as a browser in the office does, and its calls must come
  from inside the office's allowed networks. That is asked of GIDEON in
  the box ledger. No Docker network is created or joined by either
  project, so ADR 0003's one coupling stays one.
- The WhisperX service contract's notes for a second Consumer stay true of
  the service and are no longer offered to a program outside this project.
  A part of this project that needs the whole job API (the Pipeline
  service of Phase 11, were it built) may still be a Consumer.
- Whether the app waits on the service by asking again or the service
  gains a call that answers when the words are ready is left to the build;
  the second is a change to the service's contract and is written there
  first.

## The way back

Turn the Endpoint off in the Panel and every Service stops at once; remove
the route in a Release and nothing else of the app changes. A program that
truly needs the service's whole job API on the server itself can still be
made a Consumer by a later decision that says why this one does not serve
it.

## Sources

- GIDEON's entry of 2026-12-21 in `docs/box-ledger.md`, and this project's
  answer of 2026-12-27.
- The maintainer's words of 2026-12-27, quoted in Phase 13 chapter 17.
- `docs/whisperx-api.md`: Tokens, Limits and retention, Operating notes
  for a second Consumer, Two copies on one card.
- ADR 0003 (the separate stack and its one coupling) and ADR 0009 (the app
  is not given the Docker socket).
- The drawing `docs/spec/mockups/phase-1-panel-endpoints.html`.

# 31. An office on its own runs the full model as its Local engine, one engine at a time

Date: 2026-12-13. Status: accepted by the maintainer on 2026-12-13, built
in pieces: in v1.268.6 the mended stop command and priority scheduling at
the Local engine; in v1.269.0 the model, the install's question and sum,
more than one card, the Panel's lines, and the two lines of work; in
v1.269.1 the figures as the load test of 2026-12-14 measured them. The
drawing is `docs/spec/mockups/phase-1-local-engine.html`. The Context and
the Decision below keep the figures as they were reckoned on 2026-12-13,
from the model's published size; where the test changed one, the section
"Measured on 2026-12-14" says so, and that section is the one to go by.

## Context

The office that wrote the app reaches a large model through a Shared engine
that another of its projects runs. Other offices will run Gideon Transcribe
with nothing beside it. For them the app ships a Local engine, but the one
it ships (since v1.10.0) is a small model, `Qwen/Qwen3.5-4B`, put in for
testing the assistant's plumbing: it fits beside transcription in about
20 GB and it is not good enough for a summary, a translation or a memo that
a lawyer reads.

Four things made this a decision rather than a change of one default:

1. **The model is large.** `Qwen/Qwen3.8-27B-FP8` (Apache 2.0, 31 GB of
   weights) is the model the writing office already uses through its Shared
   engine, so every prompt in the app was tuned against it. It does not fit
   in the 20 GB the install gives the Local engine today, on any card.
2. **A loaded model holds the card whether or not anyone uses it.** The
   engine takes its share of the card's memory when it starts and keeps it.
   An office that later points the app at another engine and leaves its own
   model running has lost most of a card for nothing, and today nothing
   says so. `./transcribe engine local off` also clears the Panel's engine
   and turns the assistant off, even when the Panel already points at
   another engine.
3. **Several people use the assistant at once.** What limits them is not
   the model but the engine's working room: the memory it keeps for the
   text of every request in flight, about 1.1 GB for each hour of talk
   being read. That room is fixed when the engine starts. A request that
   does not fit waits; nothing crashes; but a long night job can make
   somebody at a desk wait.
4. **The Panel cannot start or stop a model** (ADR 0009: the app is never
   given the Docker socket). A switch on a page that only repoints the app
   would leave the model loaded, which is the fault in point 2.

Read and not yet tried: the app sends `priority` 1 with every request
(since v1.38.0, as a client of a Shared engine is asked to), and the Local
engine was started without priority scheduling. The engine's own
description of the field says a priority other than 0 "will raise an error
if the served model does not use priority scheduling". Its code at the
pinned version, as far as it was read on 2026-12-13, passes the number
through and its first-come queue ignores it, so whether a call would have
been refused is not known. No office runs the Local engine yet. Starting
it with priority scheduling (v1.268.6) keeps to what the engine documents
either way, and is what the two lines of work below need.

## Decision

- **The Local engine's model is `Qwen/Qwen3.8-27B-FP8`**, pinned at a
  revision as the other weights are, served under the same name
  (`local-engine`) and the same window (131,072 tokens) as today. The
  small model stays available by naming it in `.env`, for a developer's
  machine; it is no longer what an office is offered.
- **One engine at a time.** An installation uses its Local engine or a
  Shared engine, never both, and the Panel's Engine address and Model name
  stay one pair. Which one is chosen on the server, at install or with
  `./transcribe engine` (a Shared engine) and `./transcribe engine local on`.
- **The install asks one plain question**: does this office run Gideon
  Transcribe on its own? `local` downloads the model and sizes it to the
  card; `shared` asks where the office's engine is; `none` leaves the
  assistant off, and says that summaries, chat and translation to English
  wait until there is an engine.
- **Sized by the card, and the install shows the sum.** The least card for
  everything on one card is 72 GB; 96 GB is the one to buy. The install
  lists what transcription, the model, the engine's overhead and the
  working room each take, and says in plain words how many recordings can
  be read at once with what is left. A card too small is told so and is
  offered `shared` or `none` only.
- **A server with more than one card may give the model a card to itself.**
  The install lists every card. The engine runs on one card (the model is
  never split across two), named in `.env` apart from the transcription
  card, as it already is. With a second card that can hold the model alone
  (48 GB or more), the install proposes it, because the model then keeps
  all of that card's remaining memory as working room and transcription
  keeps its own card. The office may still choose the transcription card.
  The Status page and the commands name the card the model is on.
- **Moving to another engine stops the model.** `./transcribe engine`
  already stops a running Local engine in the same step; it will say so,
  say how much of which card came free, and say that the model's files stay
  on disk (31 GB) and how to delete them. `./transcribe engine local off`
  is mended: when the Panel points at another engine it stops the model and
  leaves the assistant as it is; when it does not, it turns the assistant
  off as today. Either way it says which it did. Built in v1.268.6, with a
  third case: when the app does not answer, the Panel is left alone and
  the command says it could not be read.
- **The Panel says it simply and runs nothing.** The AI assistant settings
  page and the Status page each carry one line: which engine this office
  uses, on which card, and the one server command that changes it. While
  the Local engine is on, the Engine address and Model name are greyed,
  since changing engines is the server command that also stops the model.
  When the app points elsewhere and the Local engine still answers, the
  Status page shows an amber line with what it holds and
  `./transcribe engine local off`.
- **Concurrent use is policed by the app, not left to the engine.** The
  engine is started with priority scheduling (built in v1.268.6).
  The app sends work in two lines: somebody waiting at a page (chat, a
  summary asked for now, Test connection) and background work (the night's
  summaries, translation, comparisons, vision). Somebody waiting always
  goes first. Background work is limited by a Panel setting, "Background
  work at once", whose default the install sets from the working room, and
  the app holds a background piece back while the engine's working room is
  nearly full. Priority orders only the waiting line; a request already
  being answered is never interrupted.
- **Measured before it is promised.** The figures the install prints come
  from a load test on a real card with made-up transcripts, read from the
  engine's own counters (requests running and waiting, time to the first
  word, working room in use), against a pass mark the maintainer sets.

## Consequences

- An office with one 72 GB card gets the same model the writing office
  uses, with room, by arithmetic, for about twelve one-hour recordings
  being read at once or one of six hours; a 96 GB card about forty and
  five once Whisper is retired, which is its own decision; a model with a
  card to itself, three whole windows at once on 72 GB and six on 96 GB.
- The first start downloads 31 GB instead of 8, and the engine's container
  needs more of the server's own memory than the 16 GB it is allowed
  today.
- The install's fixed 20 GB for the engine goes; the share is worked out
  from the card. The Pieces card's "room for the Local engine" follows the
  same sum.
- The Shared engine path does not change. The writing office's server
  stays on its Shared engine and runs the Local engine only for the test,
  on the card it shares, turned off afterwards; each run is a line in this
  app's section of the box ledger's log.
- A newer model (the Qwen4 family) needs a newer engine than the one
  pinned, so it is a later decision with its own trial.
- Left to the build: the exact share per card size, the working-room mark
  at which background work is held, and the words of each line, within the
  drawing.

## Decided in the build (v1.269.0)

- **The share.** Beside transcription the engine is given the whole card
  less transcription and the diarizer (24 GB), and less the fast lane's
  8 GB on a card that still leaves the engine 48 GB (80 GB and up),
  whether or not the lane is on; the share is that over the card's size,
  rounded down to two places (0.66 of 72 GB). On a card to itself, 0.92.
- **The least.** 48 GB for the engine: the model's 31, the engine's own 3,
  and 14 of working room beside transcription; a card of 48 GB to itself
  leaves about 10, which still holds the longest reading.
- **The place proposed** is the one with the most working room, a card to
  itself on a tie. The context above said a second card is always
  proposed; with a 96 GB transcription card and a 48 GB second card the
  larger room is beside transcription, so the rule is the room.
- **A card something else is using** is never offered to the model alone:
  a card that is not the transcription card must have the engine's share
  free when the install looks. On the transcription card a shortfall is
  said in amber and not refused, since transcription's own use comes and
  goes.
- **Background work at once** starts at one for each whole six-hour
  reading the working room holds, two at least and four at most: 2 on a
  72 GB card. An installation with no Local engine keeps 4, the assistant's
  four lanes, which is what it sent before, so no existing office slows
  down on an upgrade. The drawing showed 2 as the default for everyone.
- **The setting counts requests at the engine, not jobs in a lane.** A
  piece of background work waiting for its place still holds one of the
  assistant's four lanes. A job somebody waits on takes the next lane
  that comes free ahead of anything queued, but when all four lanes are
  held by long background jobs it waits for one to finish, as it did
  before. Keeping a lane free for people needs the limit moved to where a
  job takes its lane, which is a further piece of work if the load test
  shows people waiting.
- **The mark** at which background work is held is 85 percent of the
  working room, looked at every five seconds, for ten minutes at most.
- **Priorities.** 1 for somebody waiting and 2 for background work, on
  either engine: a Shared engine's owner asks a client for 1 or higher.
- **Host memory.** The Compose default stays 16 GB, which is what an
  `.env` from before knows; a start with the full model writes 40 GB. An
  estimate, for the load test to settle.
- **The model's revision** is pinned in the script and written to `.env`;
  the Compose default is the model's main branch, so an `.env` that names
  another model and no revision still starts.

## Measured on 2026-12-14 (v1.269.1)

The load test this record asked for ran on the writing office's server on
2026-12-14, on a 96 GB card at the share a 72 GB card gives. The readings,
how they were taken and what was not tested are in
`docs/research/local-engine-model.md`. What they change here:

- **What the engine holds.** The model takes 31 GB of the share (its
  weights and the memory it works in), not 31 and a separate 3. The engine
  holds about 1.3 GB beyond its share, which the sums call 2. So the share
  is worked out from what the engine is given less that 1.3: 0.64 of a
  72 GB card where v1.269.0 wrote 0.66, which would have let the engine
  hold about 49 GB of the 48 it was given. The sum the install shows is
  the same 48 GB: the model's 31, 2 beyond the share, and 15 of working
  room.
- **What a reading takes.** An hour of talk takes about 1.5 GB of working
  room, not 1.1; the longest reading, a whole window, 8.2 GB, as reckoned.
- **How many at once.** The engine answers eight requests at once at most,
  so "about 12 one-hour recordings" on a 72 GB card is "about 8", and no
  card says more than 8. Two readings of six hours take turns on a 72 GB
  card; nothing fails when the room is full, requests wait.
- **The server's own memory.** The container read between 5 and 26 GB
  across three starts, the higher figure when the server counted the
  model's files against it. The 40 GB it is allowed stays.
- **People ahead of background work** held at the engine: with four
  six-hour background readings queued, a person's request took the time it
  takes with nothing else running.
- **Background work at once starts at 4 on every card**, where the build
  had it start at 2 on a 72 GB card. A made-up busy day run through four
  lanes, once at 4 and once at 2, found 2 the same for people when quiet,
  slower when busy, and about 70 percent slower for the background work:
  a held-back piece of background work still holds a lane, and the four
  lanes, not the working room, are what people wait for. The room never
  passed 81 percent and the hold never fired. The maintainer decided on
  2026-12-14 ("Yes, start at 4"). The setting stays, for an office to
  lower.
- **How long people wait.** On the share a 72 GB card gives, up to about
  eight people a minute each asking about an hour of talk waited half a
  minute to three quarters; at fourteen a minute a line formed and waits
  reached two to three minutes. Nothing failed at any load.
- **Nothing is kept between requests.** The engine as started keeps no
  cache of what it has read, so a kept reading never takes room from a new
  request. The maintainer's concern on 2026-12-13, that a cache would
  take room from several people at once, does not arise as the engine is
  configured; turning the cache on is a later decision with its own test.
- **An office that already wrote 0.66** on v1.269.0 keeps it until it runs
  `./transcribe engine local on` again. On a 72 GB card that is about 1 GB
  more than the sum allows, inside the slack transcription leaves when
  idle; the guide says to run the command again.

Not tested, and still reckoned: a real 72 GB card, transcription working
on the card at the same moment, a card to itself at 0.92, and real
Recordings through the app's own summaries, chat and vision.

## Sources

- The model's card and files: https://huggingface.co/Qwen/Qwen3.8-27B-FP8
  (read 2026-12-13).
- The engine's scheduling and memory options, as pinned:
  https://docs.vllm.ai/ (read 2026-12-13); the readings are in
  `docs/research/local-engine-model.md` once folded in.
- `docs/research/graphics-cards.md`, ADR 0009, ADR 0025.

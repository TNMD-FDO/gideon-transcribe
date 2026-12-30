# The WhisperX service

Transcription, translation to English, word timing, and speaker separation, on
one GPU, one job at a time, with nothing leaving the building.

This folder is a product of its own. It has its own image, its own settings,
its own version number, and this README, and it runs without the app that
normally consumes it. Any application holding a token for it is a Consumer and
uses the same contract, which is written out in `docs/whisperx-api.md` at the
top of this repository.

It runs exactly one job at a time across every Consumer, in the order they
arrived. That rule lives here rather than in any application, so no Consumer
can transcribe beside another on the same card.

## What you need before you start

- A server with an NVIDIA card, the NVIDIA container toolkit with CDI turned
  on, and Docker with the Compose plugin.
- No HuggingFace account and no token. Every model the service fetches is
  open. (Until service 0.9.0 a second diarizer, pyannote, could be fetched
  with a token from an account that had accepted its model's conditions. It
  was taken out; see "No HuggingFace token" in `docs/whisperx-api.md`.)
- Somewhere for the models (about 16 GB: the Whisper models, the diarizer's,
  from service 0.8.0 the Qwen3-ASR recogniser's two, and from service 0.13.0
  Cohere Transcribe) and somewhere for the service's own state.
- Video memory: see "GPU budget" below.

## Installing it

From v1.83.0 the service and the diarizer start only under the `transcription` Compose profile, so that the whole stack can run on a server with no card yet. Run from this folder, the `.env` written from `.env.example` carries `COMPOSE_PROFILES=transcription` and the commands below need nothing more; run as part of the whole stack, the stack's own `.env` carries the list and `./transcribe add transcription` writes it.

On a full installation of Gideon Transcribe, `./transcribe install` does all of
this and you never edit a file by hand. Running the service on its own:

**1. Settings.** Copy `.env.example` to `.env` and fill in the values written
in angle brackets. Every key has a comment above it saying what it does. The
ones with no sensible default are the card's UUID (`nvidia-smi -L` lists them),
the account the container runs as (`id transcribe`), and the two folders.

**2. The secret file.** One file, `secrets/tokens`, holds a token for each
application that will use the service. It is read by the service, which runs
as the office's own account, so it belongs to that account. Make the folder
and the file first, so the service can start:

```bash
mkdir -p secrets && chmod 700 secrets
sudo touch secrets/tokens && sudo chown transcribe:transcribe secrets/tokens && sudo chmod 400 secrets/tokens
```

Then a token for each application:

```bash
docker compose run --rm whisperx make-token transcribe
```

It prints a line. Put that line in `secrets/tokens`. The service picks up a
change to that file on its own, so adding an application later restarts
nothing.

**3. Build the image.**

```bash
docker compose build
```

Everything installed into it is pinned to an exact version, and the reasons are
in `docs/research/whisperx-pinned-stack.md`. Do not raise a version without
reading that file: the stack was chosen for one generation of card, and several
of the pins hold each other in place. The first build takes a while, because
the torch and CUDA wheels are several gigabytes.

**4. Check the container.**

```bash
docker compose run --rm whisperx selftest
```

It prints what the container can see: the pinned versions, the card and its
compute capability, the ffmpeg version and whether it can decode G.729, and
whether the mounted folders can be written to. It downloads nothing and loads
no model, so it is safe to run at any time. It ends either with "Everything
this container needs is in place" or with a list of what is wrong and what to
look at.

**5. Fetch the models.**

```bash
docker compose run --rm whisperx pull
```

This is the only time the service reaches the network on purpose. It fetches
the two transcription models, the Nemotron diarizer's weights, the voices model's one file (TitaNet-large, ADR 0021),
the Qwen3-ASR recogniser's two models, Cohere Transcribe's one, and the alignment models for the languages in
`WHISPERX_ALIGN_LANGUAGES`, checks each against the revision it is pinned to
in `models.yaml`, and finishes by loading the default model on the card once
so that the driver's compiled kernels are cached and the first person to use
the service does not wait for them.

Every model is open, so no account or token is needed. If a model cannot be
fetched, the cause is almost always that the server cannot reach
`huggingface.co` or its download hosts under `*.hf.co`.

**6. Start it.**

```bash
docker compose up -d
```

`docker compose ps` shows it healthy once the API is up. After this the service
makes no network call at all. A job in a language whose alignment model was
never fetched finishes with sentence timing rather than word timing; add the
language to `WHISPERX_ALIGN_LANGUAGES` and run the pull again to have it.

## Using it

The API is under `/v1/`, reached at `http://whisperx:8000` from inside the
`whisperx` Docker network. There is no published port and no hostname. Submit a
job, poll it, fetch the result, delete it. Everything about it, including what
every field means and what every refusal means, is in `docs/whisperx-api.md`.

## What it keeps, and for how long

- The audio you send is deleted the moment the job ends, whether it worked,
  failed, or was cancelled.
- The result, which holds the transcript, is deleted when you delete the job
  after fetching it, or after a day, whichever comes first.
- The job's own row (its id, which Consumer sent it, how long it took, how it
  ended) stays a month for troubleshooting and holds no text at all.
- The journal holds job ids, Consumer names, stages, timings, and reason
  classes. It never holds transcript text, vocabulary, the context line, or a
  token. `WHISPERX_LOG_LEVEL=debug` adds detail for IT: which model was loaded,
  how long each stage of a job took, what the card was holding, and why a
  language was chosen. It still holds none of the four things above.

## GPU budget

**Allow 20 GB of video memory for this service**, and check that figure before
putting anything else on the same card.

That comes from the Phase 1 benchmark gate, run on 2026-09-03 on an RTX PRO
6000 Blackwell under driver 595, at batch size 16 over about six hours of real
recordings:

| What was running | Video memory high point |
|---|---|
| `large-v3-turbo`, the default, with and without speaker separation | 12.3 GB |
| Both models used in turn, as happens when an admin changes the setting | 16.6 GB |

The 20 GB to allow is the higher figure with room on top. The room matters:
the number is sampled once a second, so a brief spike between samples would
not appear in it, and the card holds what the engine has allocated rather than
what it is using at that instant.

Memory follows the batch size, at roughly a gigabyte for every 8 of it, so an
office short of video memory can lower `WHISPERX_BATCH_SIZE` and lose little.
The comment beside that setting in `.env.example` says what each step costs.
From v1.84.0 `./transcribe` sets the batch size by the card's memory (16 from
32 GB, 8 from 24, 4 from 16, and under 16 the install refuses), and the
self-test prints the card's generation against the list of cards the stack
has been run on and whether the service and the diarizer fit at the batch
size set; `docs/research/graphics-cards.md` keeps the verified cards, what is
expected of the others, and what offices report.

**The diarizer beside it takes about 4 GB more** of the same card for a
recording up to two hours: 1.3 GB held all the time with its model loaded,
3.9 GB at its high point on a 50-minute recording and 6.4 GB on a 104-minute
one (read on 2026-09-24; each diarized in six seconds or less). Its memory
grows with the recording's length, about 2.5 GB for every hour of audio, so an
eight-hour recording would want about 21 GB on the diarizer's side. So allow
24 GB in all for the two, and more if your office sends recordings over two
hours through Nemotron. It is a second container, `diarizer`, on the same card
by the same UUID, with a 4 GB host-memory limit; its stack and the figures are
in `docs/research/diarizer-pinned-stack.md`.

**The recogniser beside them** (service 0.8.0, ADR 0025) is a third
container, `recogniser`, holding Qwen3-ASR-1.7B and its forced aligner for
the Consumer that asks for `recogniser=qwen3-asr`. It loads its models on
the first piece it is sent, not at start, so a service whose Consumers stay
on Whisper pays nothing on the card for it; once loaded it holds about 5.5
GB and about 7 to 8 GB while a piece is recognised (the trial of
2026-10-26, `docs/research/qwen3-asr.md`), with a 10 GB host-memory limit.
Under Qwen3-ASR the Whisper model is not loaded for the job, so the card's
high point for such a job is lower than Whisper's, not higher; a service
that runs both in turn holds both.

**Cohere Transcribe beside them** (service 0.13.0, the app's ADR 0035) is a
fourth container, `cohere`, holding Cohere Transcribe 2.0 for the Consumer
that asks for `recogniser=cohere-transcribe`. It too loads its model on the
first piece it is sent. In the trial of 2026-12-29 and 30 it held about 4.1
GB once loaded and 4.4 GB at its most, with a 10 GB host-memory limit
(`docs/research/cohere-transcribe-image.md`). The Whisper model is not
loaded for such a job, with one exception: where the request names no
language, Whisper is loaded first to find it and let go before the first
piece is read. That step had not been measured on a server when 0.13.0 was
released.

## Measuring it on your own recordings

```bash
docker compose run --rm -v /path/to/recordings:/corpus:ro whisperx bench /corpus
```

It prepares each recording the way the app does, runs it through the service
with each model and with speaker separation on and off, watches the card while
each job runs, and writes a report into the service's state folder. Nothing it
writes goes into this repository: it is made of your own recordings.

`--only=name` runs one recording, `--models=` and `--diarize=` narrow what is
tried, and `--label=` names the report. The batch size and the voice-activity
thresholds are settings rather than per-job choices, so comparing them means
running this again with a different `.env`; every report records the settings
the service actually used.

## When something is wrong

`docker compose logs whisperx` says what the service has been doing, wherever
it is running. In the journal it is under its container's name, which follows
the Compose project: `transcribe-whisperx-1` when the whole stack is up, and
`whisperx-service-whisperx-1` when the service is running on its own. The
status endpoint reports what is loaded,
what the card holds, how long the line is, and the last failure. An admin token
can list and cancel every Consumer's jobs, which is how a wedged line is
cleared from a terminal without touching containers.

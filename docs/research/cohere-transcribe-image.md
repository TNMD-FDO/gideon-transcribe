# The Cohere Transcribe image: what it is built from, and why

Written 2026-12-30 for v1.320.0 (ADR 0035; Phase 1 chapter 7, "Cohere
Transcribe writes uploads"). It is the note the image's files point to
(`whisperx-service/cohere/`), in the way `docs/research/qwen3-asr.md` part 3
is the recogniser image's. The trial it draws on is
`docs/research/newer-free-recognisers.md` part 4 and
`docs/research/cohere-as-the-writer-stage-0.md`. Nothing here is a word of a
recording.

## What is known, and what is not

**Known.** Every Python package the image installs is at the version the
trial ran on the office's server, with one group of exceptions named below.
The model, its revision, its licence and the switches that keep it offline
are the trial's. `pip` resolves the whole list for Python 3.12 on Linux
without changing any held version (a dry run on 2026-12-30, 54 packages).

**Not known.** The image itself had not been built when this was written:
the trial ran in an upstream PyTorch image, as root, and this image is built
on the smaller base the app's other three GPU images use. The first build is
on the office's server at the upgrade to v1.320.0. If it fails, the upgrade
stops before any container changes, and the lines it prints say which
package. The figures for memory below are the trial container's, not this
image's.

## The base

`nvidia/cuda:12.8.2-base-ubuntu24.04`, by the same digest as the WhisperX
service's, the diarizer's and the recogniser's
(`sha256:b382332b575435b081b805b15b3aa1779a350a4e513f4d0449b4d7ad098e94ff`),
so a server that has the others holds this layer already. Ubuntu 24.04 gives
Python 3.12, the version the trial ran. The trial's own base was
`pytorch/pytorch` by digest
`sha256:eee11b3b3872a8c838e35ef48f08b2d5def2080902c7f666831310ca1a0ef2be`,
12.1 GB, which is a general image and is not used here.

From the distribution: `python3`, `python3-venv`, `libsndfile1` (what
`soundfile` reads sound with) and `ca-certificates`.

## The pins

| Package | Version | Why it is there |
|---|---|---|
| torch | 2.11.0+cu128 | the trial's; from https://download.pytorch.org/whl/cu128 |
| torchaudio | 2.11.0+cu128 | the trial's, beside torch |
| transformers | 5.27.1 | carries the model's own classes (`cohere_asr_v2`), so no code is fetched from the model's repository and none is trusted from it |
| tokenizers | 0.23.3 | the trial's |
| safetensors | 0.8.0 | the format the weights are in |
| huggingface_hub | 2.8.0 | finds the model's folder in the cache, offline |
| accelerate | 1.16.0 | places the model on the card |
| soundfile | 0.14.0 | Transformers' audio front end asks for it |
| soxr | 1.2.0 | the same |
| numpy | 2.4.3 | the trial's |
| fastapi | 0.141.1 | the web server, at the recogniser image's version |
| uvicorn | 0.52.4 | the same |

torch here is newer than the 2.8.0 the other three images hold, on the same
CUDA 12.8 runtime. It is the version every count of the trial was made on,
and the model's card asks for a recent Transformers that in turn asks for a
recent torch; an older torch was not tried.

**What these pull in** is held by `requirements-held.txt`, as in the other
images (v1.268.2): the trial's own frozen list, cut down to what runs. The
**exceptions** are the web server's packages, which the trial did not have
because it ran scripts and served nothing: fastapi, uvicorn, starlette,
httptools, uvloop, watchfiles, websockets and python-dotenv are at the
versions the recogniser image already runs. `setuptools` is held at 81.0.0.

**Left out on purpose.** The trial's stack also held `kernels` 0.19.3, which
Transformers can use to fetch compiled attention code from the hub at run
time. The image does not install it and sets `USE_HUB_KERNELS=NO`, as the
trial did: nothing is fetched at run time.

## The model

- Repository `CohereLabs/cohere-transcribe-2.0`, revision
  `e7a14c47621a0b2f905fe22e42f601ac0e218201`, 4.1 GB on disk in bfloat16.
  Read from https://huggingface.co/CohereLabs/cohere-transcribe-2.0
- Licence Apache 2.0, from the model's card (its front matter, its table and
  its terms line). No token and no licence gate.
- Fetched by `./transcribe` with the other models (`service/pull.py`, from
  `models.yaml`), leaving out the repository's `assets/` folder, which holds
  pictures for the card. Never fetched by this container.
- The fourteen languages, from the card: Arabic, Chinese, Dutch, English,
  French, German, Greek, Italian, Japanese, Korean, Polish, Portuguese,
  Spanish and Vietnamese.
- The model reads at most 35 seconds at a time and cuts a longer piece once
  more inside itself; the service's pieces of about 45 seconds are sent as
  they are, as the trial sent them.

## How the container runs

- It answers only the WhisperX service, on the service's private network, at
  port 8300, with no token: `POST /v1/recognise` takes one piece of audio
  and returns its words with their times, and `/healthz` says what is
  loaded.
- It reads the model folder offline (`HF_HUB_OFFLINE=1`,
  `TRANSFORMERS_OFFLINE=1`, `HF_HUB_DISABLE_TELEMETRY=1`).
- The model loads on the first piece, not at start, so an office that set
  the Panel's row back to Qwen3-ASR pays nothing on the card for it.
- It runs as the service's own user, not as root.

## Memory, from the trial

The card held 4,136 MiB once the model was loaded and 4,366 MiB at the most
while reading (5,004 MiB reserved). Host memory at the most was 6,595 MiB
over 64.6 hours of audio. The Compose file limits the container to 10 GB of
host memory, the recogniser container's own limit.

## The language under Automatic

The model does not say which language it heard. Where the Upload page's
Spoken language is Automatic, the WhisperX service finds it with the
three-window detection it already has for recordings made in the app
(Whisper's), then lets Whisper go before the first piece is read, so the two
models are never on the card together for the reading. This costs each such
upload the time to load Whisper and to let it go. That time, and what
Whisper holds of the card for those seconds beside the Cohere Transcribe
container, were not measured in the trial and are measured in the gate by
hand after the upgrade. An upload whose language was chosen loads no
Whisper.

## Sources

- The model card, read from the downloaded copy at the revision above:
  https://huggingface.co/CohereLabs/cohere-transcribe-2.0
- The PyTorch wheel index for CUDA 12.8: https://download.pytorch.org/whl/cu128
- Transformers 5.27.1: https://pypi.org/project/transformers/5.27.1/
- The trial's frozen package list (106 lines), kept with the trial on the
  office's server and filtered into `requirements-held.txt`.

# Third-party licences

Gideon Transcribe's own work is public domain (see `LICENSE`). Everything
shipped beside it, in the five images built from this repository and in the
upstream images the compose file pins, keeps its own licence. This file lists
those components.

The sources for the list are `docs/research/github-distribution-facts.md`
(section 6) and `docs/research/whisperx-pinned-stack.md`, both of which ship
in this repository and carry the URL each licence was read from.

Exact versions are not repeated here: the pinned versions live in
`whisperx-service/` (the service's requirements and Dockerfile) and in the
compose files, and each Release records the ones it ships. The one exception
is ffmpeg, whose package versions each Release must record here (see note 1).

| Component | Licence | Note |
|---|---|---|
| whisperx | BSD-2-Clause | |
| faster-whisper | MIT | |
| CTranslate2 | MIT | |
| pyannote.audio (code) | MIT | |
| pyannote/speaker-diarization-community-1 (weights) | CC-BY-4.0 | not fetched or used from v1.273.0 (ADR 0033). Until then: behind a Hugging Face gate that each office accepted itself; one of two diarizers from v1.80.0, fetched only when a token was given. Kept in this list because Transcripts made with it before are still held and name it; never redistributed with the app |
| NVIDIA NeMo (`nemo-toolkit[asr]`, code) | Apache-2.0 | the diarizer image's toolkit, from a pinned source archive of the NeMo Speech repository checked by hash at build; `docs/research/diarizer-pinned-stack.md` is the list of what it brings |
| nvidia/Nemotron-3-Diarization (weights) | OpenMDW-1.1 | the default diarizer from v1.80.0; open weights, not gated, commercial use allowed; fetched by the model pull into the model folder, never shipped in an image |
| nvidia/speakerverification_en_titanet_large (weights) | CC-BY-4.0 | TitaNet-large, the voices in the diarizer container (ADR 0021, v1.139.0); attribution required and given here; not gated; fetched by the model pull into the model folder, never shipped in an image; `docs/research/speaker-verification.md` is the measurement that chose it |
| every other component pinned on the diarizer stack | as pinned | `docs/research/diarizer-pinned-stack.md` is the list |
| qwen-asr (code) | Apache-2.0 | the recogniser image's package (ADR 0025, v1.160.0), installed without its demo's dependencies; `docs/research/qwen3-asr.md` part 3 is the list of what the image holds |
| Qwen/Qwen3-ASR-1.7B and Qwen/Qwen3-ForcedAligner-0.6B (weights) | Apache-2.0 | the Qwen3-ASR recogniser and its aligner; open weights, not gated; fetched by the model pull into the model folder, never shipped in an image |
| FlashAttention (`flash-attn`) | BSD-3-Clause | the recogniser image's attention kernels, the project's own prebuilt wheel pinned by checksum |
| einops | MIT | what the FlashAttention wheel asks for (v1.160.1) |
| nagisa (with DyNet) | MIT (DyNet Apache-2.0) | the aligner's Japanese word splitter, imported by the package at module level and never called on the office's languages; the package's Korean splitter, soynlp, is GPL-3.0 and is left out of the image, so a Korean recording under this recogniser fails at the aligner |
| every other component pinned on the recogniser stack | as pinned | `docs/research/qwen3-asr.md` part 3 is the list |
| CohereLabs/cohere-transcribe-2.0 (weights) | Apache-2.0 | Cohere Transcribe 2.0, which writes the words of an upload from v1.320.0 (ADR 0035); open weights, not gated; fetched by the model pull into the model folder, never shipped in an image; the licence is on the model's card |
| Transformers, tokenizers, safetensors, huggingface_hub, accelerate (code) | Apache-2.0 | the Cohere Transcribe image's packages; Transformers carries the model's own classes, so no code comes from the model's repository |
| every other component pinned on the Cohere Transcribe stack | as pinned | `docs/research/cohere-transcribe-image.md` is the list |
| OpenAI Whisper (code and model weights) | MIT | the Hugging Face mirror `openai/whisper-large-v3` is tagged Apache-2.0 and is not gated |
| PyTorch | BSD-3-Clause | |
| every other component pinned on the WhisperX stack | as pinned | `docs/research/whisperx-pinned-stack.md` is the list |
| Django | BSD-3-Clause | |
| Procrastinate | MIT | the app's background worker, on PostgreSQL; the stack ships no Redis or Valkey, so there is no licence note for either |
| psycopg | LGPL-3.0 | the app's PostgreSQL driver, used as a library and unmodified |
| gunicorn | MIT | |
| whitenoise | MIT | |
| python-docx | MIT | |
| lxml | BSD-3-Clause | python-docx's own dependency |
| NumPy | BSD-3-Clause | the sound match of Phase 6 chapter 1 (the cross-correlation of two cameras' loudness), in the app image since v1.58.0 |
| python-ldap | Python-style (its own permissive licence) | directory sign-in; see ADR 0010 |
| Markdown (Python-Markdown) | BSD-3-Clause | renders the two guides at build time; see ADR 0012 |
| restic | BSD-2-Clause | the Backup's tool, from its official image `restic/restic` pinned by digest, run as the `backup` Compose service behind its own profile and never on the host; the image carries Alpine's openssh client for SFTP |
| IBM Plex Sans and IBM Plex Mono (fonts) | OFL-1.1 | the app's typeface since v1.14.0, six woff2 files in `app/static/fonts/` with the licence beside them (`OFL-ibm-plex.txt`); the Open Font License permits bundling and use, forbids selling the fonts alone, and reserves the name "Plex", which the app does not use for anything of its own |
| pdfplumber | MIT | reads a PDF's words with their positions (Phase 8 chapter 4), in the app image since v1.71.0 |
| pdfminer.six | MIT | pdfplumber's own dependency |
| pypdfium2 | Apache-2.0 or BSD-3-Clause (the wheel carries PDFium, BSD-3-Clause) | draws a PDF's pages to pictures; pdfplumber's own dependency |
| Pillow | MIT-CMU (HPND) | the pictures in memory; pdfplumber's and pytesseract's dependency |
| pytesseract | Apache-2.0 | the bridge to the OCR engine, which it calls as a separate program |
| Tesseract OCR (with its English data) | Apache-2.0 | in the app image from Debian's `tesseract-ocr` and `tesseract-ocr-eng` packages, called as a separate program; reads a scanned page's words |
| charset-normalizer, cryptography, packaging | MIT; Apache-2.0 or BSD-3-Clause; Apache-2.0 or BSD-2-Clause | pdfminer.six's and pytesseract's own dependencies, pinned so the image builds the same way every time |
| audiowaveform | GPL-3.0-or-later | in the app image, fetched as a `.deb` by version and hash and called as a separate program; source at `github.com/bbc/audiowaveform`; see note 1 |
| Caddy | Apache-2.0 | upstream image |
| PostgreSQL | the PostgreSQL Licence | upstream image |
| tusd | MIT | upstream image |
| tus-js-client | MIT | vendored in the app image's static files (`app/static/vendor/README.md`) |
| MapLibre GL JS | BSD-3-Clause | the Map tab's drawing library (Phase 12), vendored at 5.24.0 in the app image's static files; `app/static/vendor/README.md` has the hashes |
| pmtiles (JavaScript) | BSD-3-Clause | reads the basemap file by byte ranges, vendored at 4.5.0 beside it |
| Protomaps basemaps (the style) | BSD-3-Clause | the two style files under `app/static/maps/` generated once from `@protomaps/basemaps` 5.7.2; the package itself is not shipped |
| Noto Sans glyphs (`basemaps-assets`) | SIL Open Font License 1.1 | three stacks, eight ranges each, under `app/static/maps/fonts/` |
| Protomaps sprites (`basemaps-assets`, from tangrams/icons) | MIT | under `app/static/maps/sprites/` |
| go-pmtiles (Protomaps' cutting tool) | BSD-3-Clause | never shipped: the upstream image `protomaps/go-pmtiles`, pinned by tag and digest in the `transcribe` script, pulled only when an Admin runs `./transcribe basemap fetch`, run once and no part of the running stack |
| OpenStreetMap data (in the office's own basemap file) | ODbL 1.0 | never shipped: each office fetches its own with `./transcribe basemap fetch`, or cuts a region file and places it with `./transcribe basemap`; the Map tab shows "© OpenStreetMap contributors · Protomaps" |
| vLLM | Apache-2.0 | the Local engine's upstream image, behind the `llm` Compose profile, off by default; pulled by digest only when an office turns the profile on |
| Qwen3.8-27B weights (`Qwen/Qwen3.8-27B-FP8`) | Apache-2.0 | the Local engine's model from v1.269.0 (ADR 0031), not gated; downloaded by the Local engine itself on its first start, never shipped in an image; an office that names another model in `LLM_LOCAL_MODEL` takes on that model's licence |
| Qwen3.5-4B weights (`Qwen/Qwen3.5-4B`) | Apache-2.0 | the Local engine's model until v1.269.0, still served when an office's `.env` names it; not gated, downloaded the same way |
| restic | BSD-2-Clause | the Backup chapter's upstream image; not yet shipped |
| `nvidia/cuda` base image | NVIDIA Deep Learning Container Licence (proprietary) | the WhisperX service's base, the diarizer's, the recogniser's and the Cohere Transcribe image's; see note 2 |
| ffmpeg as Debian and Ubuntu build it, with its codec packages | GPL v2 or later | see note 1 |

## 1. ffmpeg and the GPL

The ffmpeg in both images is a GPL build, because it links libx264 (with
libx265 and libxvid), which the app needs for the H.264 Playback copies and
Clips. Calling ffmpeg as a separate program leaves the app's own terms
untouched: running a program through pipes and command-line arguments does not
combine the two works. The same is true of audiowaveform, which draws the
waveform under the player and is GPL-3.0-or-later: the app runs it as a
program and reads the file it writes.

The two images take it from different distributions, because they are built on
different bases: the app image from Debian 13, and the WhisperX service image
from Ubuntu 24.04, which is what its CUDA base image is built on. Both are
recorded below.

Publishing an image that contains that ffmpeg is another matter: whoever
distributes GPL binaries must make the complete corresponding source
available for as long as the binaries are distributed. So **each Release
records the exact ffmpeg and codec package versions it ships in the table
below, with a pointer to Debian's source packages for them.**

| Release | Image | ffmpeg package | codec packages | Source |
|---|---|---|---|---|
| v0.2.0, v0.3.0, v0.4.0, v1.0.0, v1.1.0, v1.2.0, v1.2.1, v1.2.2, v1.2.3, v1.3.0, v1.4.0, v1.5.0, v1.6.0, v1.7.0, v1.8.0, v1.9.0, v1.10.0, v1.10.1, v1.10.2, v1.10.3, v1.10.4, v1.10.5, v1.10.6, v1.11.0, v1.11.1, v1.12.0, v1.13.0, v1.13.1, v1.14.0, v1.15.0, v1.16.0, v1.16.1, v1.17.0, v1.18.0, v1.19.0, v1.19.1, v1.19.2, v1.19.3, v1.19.4, v1.19.5, v1.19.6, v1.19.7, v1.19.8, v1.20.0, v1.21.0, v1.22.0, v1.22.1, v1.23.0, v1.24.0, v1.25.0, v1.26.0, v1.27.0, v1.28.0, v1.28.1, v1.29.0, v1.29.1, v1.29.2, v1.30.0, v1.30.1, v1.31.0, v1.31.1, v1.32.0, v1.32.1, v1.32.2, v1.32.3, v1.32.4, v1.33.0, v1.33.1, v1.34.0, v1.35.0, v1.35.1, v1.36.0, v1.36.1, v1.36.2, v1.36.3, v1.36.4, v1.36.5, v1.36.6, v1.37.0, v1.38.0, v1.39.0, v1.40.0, v1.41.0, v1.42.0, v1.43.0, v1.44.0, v1.45.0, v1.45.1, v1.46.0, v1.47.0, v1.48.0, v1.48.1, v1.49.0, v1.50.0, v1.50.1, v1.51.0, v1.52.0, v1.52.1, v1.52.2, v1.53.0, v1.53.1, v1.53.2, v1.54.0, v1.54.1, v1.54.2, v1.55.0, v1.55.1, v1.56.0, v1.56.1, v1.57.0 | app | `7:7.1.5-0+deb13u1` | `libavcodec61 7:7.1.5-0+deb13u1`, `libx264-164 2:0.164.3108+git31e19f9-2+b1`, `libx265-215 4.1-2`, `libxvidcore4 2:1.3.7-1+b2` | Debian 13 (trixie) source packages |
| v0.2.0, v0.3.0, v0.4.0, v1.0.0, v1.1.0, v1.2.0, v1.2.1, v1.2.2, v1.2.3, v1.3.0, v1.4.0, v1.5.0, v1.6.0, v1.7.0, v1.8.0, v1.9.0, v1.10.0, v1.10.1, v1.10.2, v1.10.3, v1.10.4, v1.10.5, v1.10.6, v1.11.0, v1.11.1, v1.12.0, v1.13.0, v1.13.1, v1.14.0, v1.15.0, v1.16.0, v1.16.1, v1.17.0, v1.18.0, v1.19.0, v1.19.1, v1.19.2, v1.19.3, v1.19.4, v1.19.5, v1.19.6, v1.19.7, v1.19.8, v1.20.0, v1.21.0, v1.22.0, v1.22.1, v1.23.0, v1.24.0, v1.25.0, v1.26.0, v1.27.0, v1.28.0, v1.28.1, v1.29.0, v1.29.1, v1.29.2, v1.30.0, v1.30.1, v1.31.0, v1.31.1, v1.32.0, v1.32.1, v1.32.2, v1.32.3, v1.32.4, v1.33.0, v1.33.1, v1.34.0, v1.35.0, v1.35.1, v1.36.0, v1.36.1, v1.36.2, v1.36.3, v1.36.4, v1.36.5, v1.36.6, v1.37.0, v1.38.0, v1.39.0, v1.40.0, v1.41.0, v1.42.0, v1.43.0, v1.44.0, v1.45.0, v1.45.1, v1.46.0, v1.47.0, v1.48.0, v1.48.1, v1.49.0, v1.50.0, v1.50.1, v1.51.0, v1.52.0, v1.52.1, v1.52.2, v1.53.0, v1.53.1, v1.53.2, v1.54.0, v1.54.1, v1.54.2, v1.55.0, v1.55.1, v1.56.0, v1.56.1, v1.57.0 | whisperx | `7:6.1.1-3ubuntu5` | `libavcodec60 7:6.1.1-3ubuntu5`, `libx264-164 2:0.164.3108+git31e19f9-1`, `libx265-199 3.5-2build1`, `libxvidcore4 2:1.3.7-1build1` | Ubuntu 24.04 (noble) source packages |

The one hundred and ten Releases from v0.2.0 to v1.57.0 share a row each because their
images are the same builds: the base image digest is pinned in both Dockerfiles, and
nothing in either image's package list changed between the tags. The versions
were read from the running images with `dpkg-query` on that day. A later
Release adds a row of its own when a version changes, and repeats the row
when none does. The same rule covers audiowaveform in the app image, whose
version and hash are fixed in the Dockerfile itself (`1.10.2`).

## 2. The WhisperX image

The image built from `whisperx-service/` is a derived container on
`nvidia/cuda`, under the NVIDIA Deep Learning Container Licence. That licence
permits distributing a derived container that adds material functionality,
forbids distributing the base container as a stand-alone product, and
licenses its proprietary parts to run only on systems with NVIDIA GPUs. The
image is proprietary in that respect and is listed as such.

## 3. Models

No model weights ship with the app. The WhisperX service downloads them at
install, each from its public repository; none is behind a gate, and no
account or token is needed. The diarizer, Nemotron, is under OpenMDW-1.1
(see above). Until v1.273.0 an office could also fetch the pyannote
diarization model (CC-BY-4.0, attribution required) from behind a Hugging
Face gate with its own account and token; the app no longer fetches or
uses it (ADR 0033).

# The Dependabot alerts of 2026-12-11

What GitHub's dependency scanner raises against this repository now, what
each alert means on this server, what the scanner does not show, and what it
would take to clear the list. It follows `dependabot-2026-09-19.md`, which
covered the first seven alerts and explains what Dependabot is; the seven are
still open and are counted here. Written from the alerts as GitHub listed them
on 2026-12-11
(`gh api "repos/TNMD-FDO/gideon-transcribe/dependabot/alerts?state=open"`),
from the code at v1.268.0, and from the versions the four running images
reported on the office's server that day.

Followed on 2026-12-13 by `dependabot-2026-12-13.md`: the first alerts against
the app's own packages, eighteen about Django, and what GitHub's scanner was
found to be reading. Two things below are corrected there. The held files
this note calls `constraints.txt` are named `requirements-held.txt` since
v1.268.5. And the scanner no longer finds a held file through a `-c` line, so
v1.268.3 did not bring the alerts this note expects.

## The 104 alerts

All 104 are open, all are in the pins of the transcription service's three
images, and none is in the app's. No alert has ever been raised against
`app/requirements.txt`. The list grew from 7 to 104 between 2026-09-24 and
2026-11-20, 51 of them on 2026-10-23: the diarizer image holds 160 packages
that NVIDIA's NeMo toolkit pulls in, each held at a version by
`whisperx-service/diarizer/constraints.txt`, and the scanner reads every one.

| Severity | Alerts |
|---|---|
| critical | 6 |
| high | 52 |
| medium | 37 |
| low | 9 |

| Image | Alerts | Where the pins are |
|---|---|---|
| Diarizer | 85 | `diarizer/constraints.txt` (81), `diarizer/requirements-torch.txt` (4) |
| Recogniser | 10 | `recogniser/requirements.txt` (6), `recogniser/requirements-torch.txt` (4) |
| WhisperX service | 9 | `requirements.txt` (5), `requirements-torch.txt` (4) |

Thirteen packages carry the 104:

| Package, pinned | Alerts | Fixed in | What the flaws need | Why that is not met here |
|---|---|---|---|---|
| Pillow 12.3.0 (diarizer) | 43, 5 critical | 13.0.0 | a crafted picture, PDF, font or archive to be opened or saved | the diarizer is handed sound and nothing else; neither of its two files imports Pillow |
| aiohttp 3.14.3 (diarizer) | 17 | 3.14.4 | aiohttp to be the web server taking requests, or a client talking to a hostile site | the diarizer's front door is uvicorn, and it makes no outside call |
| filelock 3.32.3 (diarizer) | 12 | 4.2.1 | another account on the same machine placing files beside a lock | the container has one account and nobody signs in to it |
| torch 2.8.0+cu128 (all three) | 12, four in each image | 2.9.1, 2.10.0, 2.13.0 | a hostile checkpoint file, or crafted input to `torch.jit.script`, `torch.lstm_cell` or `unpack_sequence` | the models are the pinned ones; the three functions are not called on anything the service did not make |
| transformers 4.57.6 (service, recogniser) | 10, five in each | 5.0.0rc3 to 5.10.0; one has no fix yet | hostile model files, a hostile training configuration, a chat template's name, or a model on the hub that carries its own generation code | pinned models from the cache, offline; nothing is trained or saved; `trust_remote_code` appears nowhere in the service |
| hydra-core 1.3.2 (diarizer) | 2 | 1.3.6 | a hostile configuration | the only configuration read is the one inside the pinned model file |
| opentelemetry-api 1.44.0 (diarizer) | 2 | 1.45.2 | crafted trace headers on a request | the diarizer's only caller is this service, on its own network |
| certifi 2026.7.22 (diarizer) | 1, critical | 2026.10.18 | a connection to a site whose certificate chains to a certificate authority whose keys were stolen | the diarizer makes no outside connection, so it never reads the list (but see the second gap below) |
| fsspec 2025.12.0 (diarizer) | 1 | 2026.6.0 | a hostile reference file opened through `ReferenceFileSystem` | never opened |
| lightning 2.4.0 (diarizer) | 1 | 2.6.6 | a hostile checkpoint | the pinned model |
| msgpack 1.2.2 (diarizer) | 1 | 1.2.3 | hostile msgpack data | none is taken |
| Werkzeug 3.1.8 (diarizer) | 1 | 3.1.9 | a Windows server handing out files by name | Linux, and Werkzeug serves nothing here |
| accelerate 1.12.0 (recogniser) | 1 | none yet | a hostile sharded checkpoint | the pinned model |

The six critical alerts are five in Pillow (overflows in the FlashPix, JPEG and
TIFF code, stale storage in multi-frame loaders, and an argument passed to
Ghostscript) and the one in certifi.

## What they mean here

The reasoning of the September note holds for all thirteen, and nothing found
today weakens it:

- **The service takes sound and nothing else.** The app hands it a prepared
  sound file with a token, over a Docker network of its own with no published
  port, and reads back words and speakers. The diarizer and the recogniser are
  called only by the service. Nobody hands any of the three a picture, a
  model, a configuration, a template or code.
- **The models are pinned and cached.** Each is named in
  `whisperx-service/models.yaml` at one revision, fetched by
  `./transcribe`'s `pull` and by nothing else, and loaded from the cache with
  `HF_HUB_OFFLINE=1` in all three images.
- **Nothing is trained, saved or scripted**, as in September.

So each flaw either sits in code that never runs, or runs only on what this
repository's own code produced. Somebody who could reach one would already be
running code on the server. The risk to the office from the 104 as listed is
accepted as low.

## Two things the scanner does not show

Looking at what the images really hold turned up two places where a flagged
version matters more than anywhere the scanner pointed.

### 1. The app's own Pillow (mended in v1.268.1)

`app/requirements.txt` pinned the same Pillow 12.3.0, and GitHub raised
nothing against it although it reads the file; why is not known. The app is
the one place Pillow opens something a person sends:

- the picture of the Map a signed-in person's page posts to be kept as a
  Document (`core/documents.py`; it must begin as a PNG);
- the frames the same page posts for a Map timelapse (`core/timelapse.py`);
- stills ffmpeg cut from a video, re-saved for the Timeline report
  (`core/timeline_report.py`), and a picture the app draws itself
  (`core/chronology.py`).

Reaching a flaw there takes a signed-in member of staff posting a crafted
picture on purpose, so the risk was small, but it was a real path. v1.268.1
moves the app to Pillow 13.0.0. What was checked: pip resolves the app's
whole pinned list with it; a Linux build for the image's Python 3.13 exists;
the release notes name four removals (`Image._show`,
`Image.Image.get_child_images`, two `ImageCms` profile attributes,
`ExifTags.IFD.Makernote`) and the app uses none; the 90 tests of the
Documents, timelapse, Timeline report, chronology and export code pass, and
then the whole suite. The notes say text may be drawn slightly differently
(the wheels link a different HarfBuzz); the app draws text in one place, the
chronology's picture, with Pillow's built-in font.

### 2. The service image's certifi (mended in v1.268.2)

The WhisperX service's image is the only one of the four that ever speaks to
the outside: `./transcribe` runs its `pull` to fetch the models from
huggingface.co at install, and again at an upgrade whose changelog says the
models changed. On 2026-12-11 that image held certifi 2026.7.22, the version
the critical alert is about. GitHub cannot see it: the image's two package
lists name nineteen packages and certifi is not one of them, so it
arrives as whatever pip resolved when the layer was built.

What it would take to matter: somebody holding the stolen keys who is also
placed between the server and huggingface.co at the moment of a pull could
pass as the hub. The models are pinned by revision, which trusts the hub to
be the hub; only the two alignment models are also checked against a
checksum. That is a narrow chance, and the server speaks to the hub only on
those few occasions. It is still the one alert on the list with a path from
outside the building.

It also shows a gap in the pins. The diarizer and recogniser images hold
every package at a version through a `constraints.txt`; the service image
does not, so its indirect packages are not written down anywhere. On the same
day it held aiohttp 3.14.5 where the diarizer's held file says 3.14.3.

It was left open in v1.268.1 and mended in v1.268.2, the same day, because
the office is about to fetch new models. `whisperx-service/constraints.txt`
now holds the 114 packages the image's nineteen direct pins pull in, each at
the version the running image reported (`pip freeze`), and the image is built
under it. One line differs from what ran: certifi moves from 2026.7.22 to
2026.11.20, the newest list published. What was checked before any build:
inside the running container, pip asked as a dry run to install the direct
pins under the new file answered that it would change certifi and nothing
else; and the package index was asked, for the image's Python 3.12 on Linux,
for each of the 114 at its held version, and has a build of every one.

Since every other package stays at the version it ran at, the transcription
itself is unchanged by this, and the benchmark gate was not run again. The
image is first built on the office's server at the upgrade; that build is the
part not proven beforehand.

Until v1.268.3 GitHub read neither this file nor the recogniser's: both were
named on pip's command line in the Dockerfile and not inside
`requirements.txt`, which is the only way the scanner finds a constraints
file (the diarizer's is named that way, which is why its 81 alerts appear).
The maintainer chose to have them read, and v1.268.3 adds the line
`-c constraints.txt` to both package lists. Nothing an image holds changes by
it: on the server both running images matched their files line for line, and
pip, asked as a dry run in each to install its list under its held file, would
change nothing. The scanner then sees 114 more packages in the service's
image and 71 more in the recogniser's, and raises whatever is published
against them. Those are alerts about packages that were already there; each
is read as it arrives, against the same question as the table above: what
does the flaw need, and does this image ever give it that.

Correction, 2026-12-13: that did not happen. GitHub's scanner had stopped
following a `-c` line some time after September, so v1.268.3 showed it nothing
new, and when it next read the lists it lost sight of the diarizer's held
packages as well. v1.268.5 renames the three held files to a name the scanner
reads by itself. The account is in `dependabot-2026-12-13.md`.

## What clearing the list would take

- **The diarizer's 81 outside torch** (43 of them Pillow's): ten held
  versions in `diarizer/constraints.txt` moved to the fixed ones
  (aiohttp, certifi, filelock, fsspec, hydra-core, lightning, msgpack,
  opentelemetry-api, pillow, Werkzeug), where NeMo's own bounds allow. filelock
  and Pillow each move a major version. The image is then rebuilt and the
  benchmark gate run by hand on the server, as it was when the pins were set
  (`docs/research/diarizer-pinned-stack.md`).
- **torch and transformers**: as in September, they wait on a whisperx release
  that lifts its pins on torch and huggingface-hub. Whether one exists was not
  looked up today.
- **accelerate, and one of the transformers alerts**: no fixed version is
  published.

## What to do now

1. Nothing on the server beyond the upgrade to v1.268.2, taken before the
   next model fetch.
2. On GitHub, each alert can be dismissed with the reason "Vulnerable code is
   not actually used", as the September note describes; it reopens by itself
   if the pin moves to another affected version. This is the maintainer's to
   do or to ask for.
3. Read the alerts the scanner raises once it sees the service's and the
   recogniser's held files (v1.268.3). The 104 above were dismissed on GitHub
   as not used on 2026-12-11 at the maintainer's word, so an open alert from
   then on is a new one. The diarizer's ten can wait for the stack's next
   move.

## Sources

- The alerts: GitHub, Security, Dependabot, read 2026-12-11 through
  `gh api repos/TNMD-FDO/gideon-transcribe/dependabot/alerts`. The critical
  six: CVE-2026-112398, CVE-2026-96639, CVE-2026-112393, CVE-2026-112900,
  CVE-2026-112403 (Pillow) and CVE-2026-144304 (certifi), each at
  github.com/advisories.
- Pillow 13.0.0's release notes,
  https://pillow.readthedocs.io/en/stable/releasenotes/13.0.0.html, and its
  files at https://pypi.org/project/pillow/13.0.0/, read 2026-12-11.
- The versions in the running images: `importlib.metadata.version` asked of
  each container on the office's server, 2026-12-11.
- `docs/research/dependabot-2026-09-19.md`,
  `docs/research/whisperx-pinned-stack.md`,
  `docs/research/diarizer-pinned-stack.md`.

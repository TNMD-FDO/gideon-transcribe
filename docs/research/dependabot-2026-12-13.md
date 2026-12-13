# The Dependabot alerts of 2026-12-13: Django

On 2026-12-13 GitHub's dependency scanner raised eighteen alerts against the
app's own package lists, the first it has ever raised against the app rather
than the transcription service. All eighteen are about Django 6.1.2, the
framework every page of the app is built on. This note says what each one
needs, why the app does not give it that, and why Django moves to 6.1.4 in
v1.268.4 all the same. It follows `dependabot-2026-12-11.md`, which covers
the 104 alerts on the service's images.

Written from the alerts as GitHub listed them on 2026-12-13
(`gh api "repos/TNMD-FDO/gideon-transcribe/dependabot/alerts?state=open"`),
from Django's own release notes, and from the code at v1.268.3.

## The eighteen alerts

Nine published flaws, each counted twice because two files name Django:
`app/requirements.txt`, which the `app` image installs, and
`app/requirements-dev.txt`, which the tests install. By GitHub's rating: one
critical, one high, seven medium. Two are mended in Django 6.1.3 and seven in
6.1.4.

| Flaw | GitHub rates it | What it needs | Does the app have it |
| --- | --- | --- | --- |
| CVE-2026-132092, SQL injection in the `range` and `in` lookups | critical | a database lookup on an alias or a JSON key whose name holds a percent sign; `range` also needs more than two values, `in` a bilateral transform | No. The app has no `range` lookup and registers no transform. Every lookup name is written in the code; none is built from what a person sends. The one lookup on a JSON key, `args__recording_id__in` in `core/incidents.py`, has a fixed key. |
| CVE-2026-124827, a file written by a `RasterField` | high | GeoDjango (`django.contrib.gis`) and a raster field | No. GeoDjango is not installed; the Map keeps its places as plain numbers. |
| CVE-2026-111362, a request sent by a GeoJSON `crs` member | medium | GeoDjango | No. |
| CVE-2026-111211, log lines forged through a geometry widget | medium | GeoDjango's form fields | No. |
| CVE-2026-132809, an undersized buffer in `OGRGeometry.wkb` | medium | GeoDjango and a geometry over 4 GB | No. |
| CVE-2026-119642, data read through the admin changelist's `pk` alias | medium | Django's admin site (`django.contrib.admin`) | No. The admin site is not installed; the Admin pages are the app's own. |
| CVE-2026-127929, data read through the admin changelist's reverse lookups | medium | Django's admin site | No. |
| CVE-2026-125673, a poisoned page cache through `.` and `..` in a path | medium | Django's page cache (`UpdateCacheMiddleware` or `cache_page`) | No. The app caches no page; `SettingsCacheMiddleware` is its own and holds settings for one request. |
| CVE-2026-115868, script through `truncatechars_html` | medium | that template filter, or `Truncator.chars(html=True)`, with the result put in an HTML attribute | No. Neither is used on any page. |

How each "No" was checked: `INSTALLED_APPS` in `app/transcribe/settings.py`
lists auth, contenttypes, sessions, messages, staticfiles, Procrastinate and
`core`, and nothing else; a search of `app/` for `contrib.gis`,
`contrib.admin`, `cache_page`, `CacheMiddleware`, `truncatechars_html`,
`Truncator`, `__range`, and for lookups built from a dictionary found only
`Comparison.objects.filter(**{field: home})` in `core/comparison.py`, where
`field` is one of two words written in the code.

So none of the nine can be reached as the app is written.

## Why Django moves anyway

- It is the part every browser talks to. "We do not use that part" is true
  today and is a thing somebody has to keep true at every later change; the
  mended version needs no such care.
- The move is small: two maintenance releases in the same 6.1 series, with
  no change to the database and none to how a page is written.
- The two releases mend thirteen flaws by Django's own count (six in 6.1.3,
  seven in 6.1.4), and GitHub alerted on nine. Of the other four, one does
  touch what this app does: CVE-2026-108147, where a crafted file upload
  could be held whole in the server's memory whatever the limit set. The app
  takes such uploads from signed-in people at a few pages (a path file, a
  Document, the Panel's logo); a Recording goes through `tusd` and was never
  affected. The other three need the page cache, the admin site or GeoDjango.

## What changes in behaviour, and why none of it touches the app

Django's notes for the two releases name these changes a project might
notice:

- The `range` lookup now takes exactly two values. The app has no `range`
  lookup.
- `build_absolute_uri()` called with no address keeps `.` and `..` in the
  path. The app calls it once, in `core/reports.py`, always with an address.
- Cache keys tell an absent header from an empty one. The app has no page
  cache.
- GeoDjango refuses outside references in GeoJSON and in a spatial
  reference, and a raster field is no longer editable by default. Not
  installed.
- Two mends to query results: `~F()` on an empty yes-or-no field (SQLite,
  MySQL and Oracle only; the app runs on PostgreSQL and does not use it) and
  the `FETCH_PEERS` fetch mode (not used).

The whole test suite passes on 6.1.4, and `makemigrations --check` finds
nothing to migrate.

## What happened to the alerts

They closed by themselves, as "fixed", on 2026-12-13, about twenty minutes
after v1.268.4 went out. They did not close because of the push. They closed
when GitHub was asked by hand to read the lists again, which is the subject
of the next section.

## Found while looking: how GitHub reads the package lists

### GitHub keeps a copy, made by a job of its own

For Python, GitHub does not read `requirements.txt` at each push. A job of
its own (a "Dependabot graph job"; under the repository's Actions it is the
workflow named Dependency Graph, with runs titled "Graph Update: pip in
/app") clones the repository, lists the packages in each folder and stores
that list. GitHub's documentation says a list made by this job takes
precedence over a plain reading of the file. Every alert is worked out from
the stored list.

### The job stopped starting by itself

By 2026-12-13 the job had run sixteen times since the repository was made on
2026-09-03. Set against every push that changed a package list:

| Pushes that changed a list | Did the job run |
| --- | --- |
| Eleven, 2026-09-03 to 2026-09-04, and one on 2026-09-17 | Yes, every time |
| 2026-09-19 (v1.71.0) | No |
| 2026-09-24 (v1.80.0, the diarizer's folder is new) | Yes |
| 2026-10-14 twice, 2026-10-15, 2026-10-20 | No |
| 2026-10-27 twice (v1.160.0 and v1.160.1, the recogniser's folder is new) | Yes |
| 2026-12-11 (v1.268.1 and v1.268.2) | No |
| 2026-12-13 twice (v1.268.3, v1.268.4) | No |

So each folder's list was frozen at the last run for that folder: the app's
at 2026-09-17, eleven packages with Django at 6.1.1, where the file has held
twenty since v1.71.0. That is why the scanner never alerted on the app's
Pillow, which the note of 2026-12-11 found by hand, and why the eighteen
alerts above stayed open after v1.268.4.

Ruled out as the cause, each against the table: more than one commit in a
push (the push of v1.268.4 was a single commit that changed only the app's
two lists); the Release tag going up in the same push (it did in the pushes
that ran the job as well); words in a commit message; anything in the files
themselves (the job reads them without complaint when it runs); a switch on
the repository (alerts are on, Actions are unrestricted, there is no
`dependabot.yml`). GitHub's documentation describes the job and does not say
what starts it. Why it no longer starts on an ordinary change is not known,
and is on GitHub's side.

### What does start it

An old run cannot be run again (`gh run rerun` answers that the run cannot be
retried) and the workflow has no start by hand. What works is the button
GitHub documents: on the repository, Security, then Dependabot, then the gear
at the top of the list of alerts, then "Refresh Dependabot alerts", once an
hour at most. The maintainer pressed it on 2026-12-13 at 22:22 UTC. One run
followed for every folder, the app's lists were read as they are (twenty and
twenty-three packages, Django 6.1.4, Pillow 13.0.0), and the eighteen alerts
closed.

Until the job starts by itself again, **GitHub sees a change to a package
list only after that button is pressed.** Its silence in between says
nothing.

### The job no longer follows a `-c` line

The same run showed a second thing. On 2026-09-24 the job listed 150 packages
for the diarizer's `requirements.txt`: the two it names and everything in the
`constraints.txt` its `-c` line pointed at. On 2026-12-13 a newer build of
GitHub's tool listed 3 for the same file, and 12 and 10 for the service's and
the recogniser's. It reads a held file through a `-c` line no longer; the
tool's source says it now counts only what pip would install from a list's
own lines.

Two things follow, and both are corrections to what this repository said:

- **v1.268.3 did not do what it set out to do.** It added a `-c` line to the
  service's and the recogniser's lists so that the scanner would read their
  held packages. The scanner had already stopped following such lines.
- **The scanner lost sight of the diarizer's held packages too.** Its 81
  alerts, dismissed as not used on 2026-12-11, now show as "fixed". Nothing
  was fixed; the packages left GitHub's list. The judgement of 2026-12-11
  that none is reachable stands, but from that run on GitHub watched only the
  packages each image names directly: 3, 12 and 10 of the 160, 135 and 85 the
  images hold.

### v1.268.5: the held files take a name the scanner reads

The tool decides that a `.txt` file is a list of packages in its own right by
its name: the name has to hold the word `requirements`, as
`requirements-torch.txt` and `requirements-dev.txt` do, and both of those
have always been listed. A file with `constraint` in its name is treated as
the other kind. So v1.268.5 renames `constraints.txt` to
`requirements-held.txt` in the service's, the diarizer's and the recogniser's
folders. pip does not mind what a held file is called: the three Dockerfiles
and the `-c` line in each `requirements.txt` name the new file, and no
package changes. On the server, pip asked as a dry run inside each of the
three running containers to do what its Dockerfile does, with the renamed
files, would change nothing.

Whether the scanner then lists the held packages is shown only after the
release is on GitHub and the button is pressed once more. If it does, it will
raise what is published against 153, 114 and 71 packages that were already in
the images: for the diarizer, alerts much like the 81 of 2026-12-11, and for
the other two, alerts never seen before. Each is to be read against the
question in the note of 2026-12-11: what does the flaw need, and does this
image ever give it that. It did, the same evening; the next section has what
came.

## After v1.268.5: the scanner reads the held files, and 268 alerts

v1.268.5 went out and onto the office's server on 2026-12-13. The three
images were built from the renamed files there, and each was then found
holding exactly what its lists say: 135, 85 and 162 packages, every held
version matching. The maintainer pressed the button again at 23:26 UTC. The
job ran for every folder and listed `requirements-held.txt` in all three as
a list in its own right: 114 packages for the service, 153 for the diarizer,
71 for the recogniser. So the rename does what it was for.

Two minutes later the scanner raised 268 alerts, numbers 126 to 393, all
against the three held files and none against the app:

| Image | Alerts | In which packages |
|---|---|---|
| WhisperX service | 121 | filelock 44, Pillow 43, nltk 33, opentelemetry-api 1 |
| Diarizer | 108 | Pillow 43, filelock 39, aiohttp 17, hydra-core 2, opentelemetry-api 2, certifi 1, fsspec 1, lightning 1, msgpack 1, Werkzeug 1 |
| Recogniser | 39 | filelock 39 |

By severity: 12 critical, 81 high, 97 medium, 78 low. The twelve critical
are Pillow's five in each of two images, certifi's one in the diarizer, and
one in nltk.

The 268 are 147 different flaws, since one flaw in two images is two alerts.
They fall into three groups.

### 81 flaws read on 2026-12-11, back in the same image

The diarizer's 81 outside torch are raised again under the new file name,
with new numbers, so the dismissals of 2026-12-11 do not carry over to them.
The packages, the versions and the image are the ones that note read, and
its table stands for each: what the flaw needs, and why the diarizer never
gives it that.

### The same flaws, now seen in an image where they were not read

The scanner could not see these packages in the service's and the
recogniser's images before, so the note of 2026-12-11 judged them for the
diarizer only. Read again for where they now show:

| Package, pinned | Image | Alerts | What the flaws need | Why that is not met there |
|---|---|---|---|---|
| Pillow 12.3.0 | service | 43, 5 critical | a crafted picture, PDF, font or archive to be opened or saved | the service is handed sound and nothing else. Pillow is in the image because matplotlib and torchvision ask for it; no file of the service and no file of whisperx imports it |
| filelock 4.2.0 | service | 11 | another account on the same machine placing files beside a lock | see the lock package below |
| filelock 3.32.3 | recogniser | 12 | the same | the same |
| opentelemetry-api 1.45.1 | service | 1 | a crafted `traceparent` header on a request, read by the tracing library | the tracing library is there because pyannote asks for it, with its telemetry switched off in the image; the service's own code never loads it, and its only callers are the app's workers, with a token, on the service's own network |

### 66 flaws never read before

All 66 are in two packages: 33 in nltk, which only the service's image
holds, and 33 in filelock, which all three hold. Each was read in full, and
the three running containers were looked into on 2026-12-13 for what each
package is used for there. None of the 66 can be reached.

**nltk 3.10.3 (service; 33 alerts: 1 critical, 14 high, 18 medium; all
mended in 3.10.4).** nltk is a large toolkit and the service uses one small
piece of it. whisperx, when it lines words up with the sound, loads nltk's
table of sentence endings (`punkt_tab`) and splits a transcript's text into
sentences with it. That is the whole use: whisperx calls nltk in one file,
for that, and no file of the service names it at all. So two things reach
nltk here, and only two: the table, which is built into the image, owned by
root, and cannot be written by the account the service runs as; and the
text of a transcript, handed to the sentence splitter. No flaw of the 33 is
in the sentence splitter.

| What the flaws are in | Flaws | What they need | Why that is not met |
|---|---|---|---|
| nltk starting another program: its Java launcher, Weka, Graphviz, Prover9 | CVE-2026-128138 (the critical one), GHSA-j456-xh4h-cpf2, CVE-2026-128134, CVE-2026-129234, CVE-2026-129221 | code that calls those launchers with arguments, labels or a search path somebody else chose | nothing calls them, and the image holds no Java, no Graphviz and no Prover9 |
| Model files read or written at a path the caller chooses | CVE-2026-81726, CVE-2026-126295, CVE-2026-126296, CVE-2026-128136 | code that trains, saves or loads an nltk model, with a path or a model file from outside | no nltk model is trained, saved or loaded |
| Reading a corpus: the corpus readers, the XML reader, WordNet, the line reader | CVE-2026-126297, CVE-2026-126304, CVE-2026-128137, CVE-2026-128139, CVE-2026-129232, CVE-2026-129231, CVE-2026-129233, CVE-2026-126302, CVE-2026-129223, CVE-2026-129230 | a hostile corpus file to be read, or a link planted inside nltk's data folder | no corpus is read. The data folder holds the one table, from the build, and the service's account cannot write to it |
| Parsers, trees and grammars | CVE-2026-126298, CVE-2026-126299, CVE-2026-129224, CVE-2026-126303, CVE-2026-129222, CVE-2026-129225, CVE-2026-129226, CVE-2026-129227, CVE-2026-129228 | hostile text handed to nltk's parsers, tree builders or grammar readers | none is called; the transcript's text goes to the sentence splitter and nowhere else in nltk |
| Other tokenisers and pattern search | CVE-2026-126300, CVE-2026-126301, CVE-2026-129229 | text handed to the Treebank or syllable tokeniser, or a search pattern chosen by somebody else | neither tokeniser is used, and nothing takes a pattern from outside |
| The downloader | CVE-2026-128135, CVE-2026-128140 | for the first, a link planted in the data folder before a download unpacks into it; for the second, a download index that refers to itself, which makes the download run for ever | the one download happens while the image is built, in a build step nobody else is in, into a folder that step makes. A bad index would hang the build, never the running service |

One thing about the downloader is worth knowing, though it changes none of
the above. whisperx's own code falls back to a download if the table is not
found. The table is in the image, the build itself checks that it loads, and
a test holds the three lines of the Dockerfile that put it there
(`tests/test_offline_edges.py`), so that fallback is not taken; looked at in
the running container, the table was found and the splitter worked without
a fetch. What stops the fetch is the table being there, not the network: the
service's Docker network is an ordinary one.

**filelock 3.32.3 and 4.2.0 (all three images; 33 flaws never read: 8
medium, 25 low; mended in 4.2.1, 4.2.12 and 4.3.0).** The model libraries
use filelock so that two downloads of one model file do not write over each
other. Three facts settle all 33:

- **Locks are taken only while models are being fetched.** That is
  `./transcribe models pull`, at install and upgrade. The running services
  are offline (`HF_HUB_OFFLINE=1`) and fetch nothing. In the model folder
  the newest lock file is dated 2026-10-27, the day of the last pull.
- **Nobody else can reach the folder a lock lives in.** Nearly every one of
  the 33 needs a second party who can plant, swap or remove files beside
  the lock. The model folder belongs to the app's own service account and is
  closed to every other account on the server; each container has that one
  account and nobody signs in to one.
- **32 of the 33 are in kinds of lock that are not used here.** They are in
  filelock's soft locks, strict soft locks, read-write locks and locks for
  asynchronous code, or happen only on Windows. In all three images the lock
  the libraries get is the plain one the operating system provides, and the
  library falls back to a soft lock only on a file system that cannot do
  that; the model folder's can. The diarizer's copy of the download library
  has one soft lock of its own, in code that runs during a download, and
  the diarizer downloads nothing: the pulls run in the service's image.

The one flaw in the plain lock is CVE-2026-144405: after another account
removes a lock file, two processes can both hold the lock. It needs that
other account, in that folder, during a pull.

### What could be done with the list

Nothing here is urgent, and nothing on the server changes because the list
exists: these are packages the images already held. The choices:

- **Dismiss them on GitHub as not used, with this note as the reason**, as
  the 23 in torch, transformers and accelerate were on 2026-12-11. The list
  is then empty again, and a new alert stands out when it comes.
- **Move the versions.** Three moves would clear 241 of the 268: nltk to
  3.10.4 (33 alerts), filelock to 4.3.0 in all three images (122), Pillow to
  13.0.0 in two (86). filelock in two images and Pillow in two each move a
  major version, and the service's contract lets none of its held packages
  move without the benchmark gate run by hand on the server
  (`docs/whisperx-api.md`). The natural time is the next occasion the gate is
  run anyway, such as a change of models.
- **Leave them open.** Nothing breaks, but 268 open alerts hide the next one
  that matters.

## Sources

- The alerts: GitHub, Security, Dependabot, read 2026-12-13 through
  `gh api repos/TNMD-FDO/gideon-transcribe/dependabot/alerts`; numbers 108
  to 125. The advisories: GHSA-c7wh-8726-4mmj, GHSA-fh3p-824r-m74q,
  GHSA-gmp6-3w93-2w6x, GHSA-cc89-hg86-h2hx, GHSA-hp5x-9rj6-742r,
  GHSA-q4vj-h54x-h77f, GHSA-863v-qwvv-xg3r, GHSA-6v66-qxmf-99r3 and
  GHSA-2q44-jvmf-fqjp, each at github.com/advisories.
- Django 6.1.3's release notes,
  https://docs.djangoproject.com/en/6.1/releases/6.1.3/, and 6.1.4's,
  https://docs.djangoproject.com/en/6.1/releases/6.1.4/, read 2026-12-13.
- GitHub's account of the repository's packages: `gh api
  repos/TNMD-FDO/gideon-transcribe/dependency-graph/sbom` and the GraphQL
  field `dependencyGraphManifests`, read 2026-12-13 before and after the
  refresh. The job's runs: `gh api
  repos/TNMD-FDO/gideon-transcribe/actions/workflows/349603372/runs`, and the
  logs of the runs of 2026-09-24 and 2026-12-13 (`gh run view --log`).
- GitHub's documentation, read 2026-12-13:
  https://docs.github.com/en/code-security/concepts/supply-chain-security/dependency-graph-data
  (the job, and which list takes precedence) and
  https://docs.github.com/en/code-security/reference/supply-chain-security/troubleshoot-dependabot/troubleshooting-the-dependency-graph
  (the Refresh button).
- The tool's source, read 2026-12-13 on its main branch:
  https://raw.githubusercontent.com/dependabot/dependabot-core/main/python/lib/dependabot/python/dependency_grapher.rb
  and `dependency_grapher/requirements_layers.rb` beside it (which `.txt`
  files are lists in their own right, and what a `-c` target counts for).
- The 268 alerts: `gh api repos/TNMD-FDO/gideon-transcribe/dependabot/alerts`,
  read 2026-12-13 at 23:30 UTC, each advisory's own text read in full for
  the 66 never read before. The advisories are GitHub's, at
  https://github.com/advisories under the numbers given above.
- What each package is used for: looked at inside the three running
  containers on the office's server, 2026-12-13, reading only (`pip show`
  for what asks for each package, a search of the installed files for what
  names it, the owner and mode of the model and data folders, the dates of
  the lock files, and whisperx's `alignment.py` for its use of nltk).
- `docs/research/dependabot-2026-12-11.md`.

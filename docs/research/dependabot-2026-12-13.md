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
image ever give it that.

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
- `docs/research/dependabot-2026-12-11.md`.

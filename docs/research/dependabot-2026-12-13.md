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

## What to do with the alerts

Once v1.268.4 is on GitHub the scanner should close all eighteen by itself,
since both files then name 6.1.4. It may not, for the reason in the next
section. If any stays open after GitHub has caught up, the honest answer is
"mended", not "not used".

## Found while looking: GitHub's copy of the package lists is old

GitHub's own account of what this repository depends on does not match the
files. Read on 2026-12-13 through
`gh api repos/TNMD-FDO/gideon-transcribe/dependency-graph/sbom` and the
GraphQL field `dependencyGraphManifests`, it lists eleven packages for
`app/requirements.txt`, with Django at 6.1.1. The file has named Django
6.1.2 since v1.135.0 (2026-10-15) and has held pdfplumber, pypdfium2, Pillow
and pytesseract since v1.71.0 (2026-09-19), none of which GitHub lists for
it. So for the app's list the scanner has been reading a copy from before
2026-09-19.

That explains two things. The scanner never alerted on the app's Pillow,
which the note of 2026-12-11 found by hand. And the alerts expected from the
service's and the recogniser's held files (v1.268.3) had not appeared about
an hour after that release went out: GitHub still listed certifi and aiohttp
only at the diarizer's held versions. It also means the eighteen were raised
against Django 6.1.1 as GitHub believes it to be. That changes nothing in the
table above, since 6.1.2 is inside the same range for all nine.

The cause is not known. GitHub's copies of the diarizer's and the
recogniser's lists are later ones (their first alerts are dated 2026-09-24
and 2026-10-27), so its account has moved since September for some files and
not for the app's. Until this is understood, the scanner's silence about the
app's packages is not evidence that they are clean, and moving a pin here may
not close its alerts. It is to be looked into.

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
- `docs/research/dependabot-2026-12-11.md`.

# The Dependabot alerts of 2026-12-22: Pillow and transformers

GitHub raised seven alerts on 2026-12-22, numbers 394 to 400. They were read
on 2026-12-28, after the push of v1.317.0. They are two flaws, each counted
once for every package list that names the package. Neither can be reached in
the app as built, no package moves, and all seven were marked "not used" on
GitHub at the maintainer's word. This follows `dependabot-2026-12-11.md` and
`dependabot-2026-12-13.md`.

| Flaw | GitHub rates it | Alerts | What it needs | Do we have it |
| --- | --- | --- | --- | --- |
| CVE-2026-145808, transformers before 5.25.0 | high | 394 (service, 4.57.6), 395 (recogniser, 4.57.6), 396 (diarizer, 5.17.0) | the package's own web server, started with its `serve` command, which lets a stranger load any model | No. The command is in the images and nothing starts it. |
| CVE-2026-137940, Pillow up to 13.0.0 | medium | 397 and 398 (app, 13.0.0), 399 (diarizer, 12.3.0), 400 (service, 12.3.0) | a division or remainder by -1 with Pillow's `ImageMath`, on a crafted picture; it crashes the program | No. Our code never uses `ImageMath`. |

## How each "No" was checked

- A search of the repository's code for `ImageMath` and for the `serve`
  command of transformers found neither.
- The same search inside the four running images on 2026-12-28 (in the three
  service images leaving out torch and the model definitions of transformers).
  Only transformers' own command files name its server. In the app only
  Pillow's own `ImageMath.py` names `ImageMath`. In the service and the
  diarizer Pillow's GIF reader names it too; those two are handed sound and
  open no picture. The recogniser holds no Pillow.
- The program each service starts: `python -m service serve`, whose `serve`
  is this project's own, and `uvicorn server:app` for the diarizer and the
  recogniser.
- The app does open a picture a person sends (the Map's picture kept as a
  Document, `core/documents.py`). It is verified and measured, with no
  arithmetic on its pixels.

## Why nothing moves

- **Pillow**: 13.0.0 is the newest release, and no mended one was out on
  2026-12-28. A closed alert will not say when one comes, so look for it the
  next time the app's packages are moved.
- **transformers**: the mend is in 5.25.0. The newest whisperx, 3.8.6, still
  holds `huggingface-hub` below 1.0, which transformers 5 cannot work with
  (`whisperx-pinned-stack.md`). The diarizer and the recogniser could be tried
  apart from it, at the price of a rebuild and a fresh check of each, for a
  flaw they do not have.

This reading stops being true if `ImageMath` is ever used, or if the `serve`
command of transformers is ever started.

## Sources

Read 2026-12-28:

- https://github.com/advisories/GHSA-p9cj-vqc4-6qf6 (transformers)
- https://github.com/advisories/GHSA-rr9w-vmjp-9cg9 (Pillow)
- https://pypi.org/pypi/pillow/json and https://pypi.org/pypi/whisperx/json

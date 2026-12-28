# Security policy

## Supported versions

The most recent Release is the supported one. Fixes go into a new Release;
there are no backports to older tags.

## Reporting a vulnerability

**Please report privately, and never in an Issue or a pull request.**

Use GitHub's private vulnerability reporting on this repository: the
**Security** tab, then **Report a vulnerability**. It opens a private
advisory that only you and the maintainer can read.

If the button is not there, this repository is still private and you already
have a direct line to the maintainer who gave you access; use that instead.

Please include what you found, how to reproduce it, what an attacker could do
with it, and the Release tag you were running. You will get an
acknowledgement, and a fix or an explanation of why the behaviour is
intended. Nothing is promised on a schedule: this app is maintained by one
office's IT staff.

## Standing alerts on the pinned stack

Dependency scanning reports advisories against thirteen packages in the three
images of the transcription service (104 alerts on 2026-12-11), and none
against the app's own. Ten of the thirteen are packages NVIDIA's NeMo toolkit
brings into the diarizer image, held at a version there; what each flaw needs
and why it is not met in this service is set out package by package in
`docs/research/dependabot-2026-12-11.md`, with two things the scanner does not
show. The packages each image holds beyond its direct pins are written in a
file in each image's folder, named `requirements-held.txt` since v1.268.5 so
that the scanner reads all three by that name. (v1.268.3 set out to show it
the service's and the recogniser's through a line in `requirements.txt`, which
the scanner had stopped following; and the scanner reads the lists again only
when somebody asks it to, as `docs/research/dependabot-2026-12-13.md`
records.) The first alerts against the app's own packages came on 2026-12-13,
eighteen about Django 6.1.2; none could be reached as the app is written, and
v1.268.4 moves Django to the mended 6.1.4
(`docs/research/dependabot-2026-12-13.md`). Once the scanner could read the
held files, on 2026-12-13, it raised 268 alerts against them: the diarizer's
81 again, the same flaws in the two images it had not seen into, and 66 flaws
never read before, all in nltk and filelock. Each was read against what its
image does and none can be reached; the same note has the reading. Seven more
came on 2026-12-22, two flaws in Pillow and transformers; neither can be
reached (`docs/research/dependabot-2026-12-28.md`). The two that have stood
longest are pinned on purpose.

- **transformers 4.57.6.** It cannot move to 5.x: whisperx caps
  `huggingface-hub` below 1.0 and transformers 5 needs 1.5 or later, so the
  two cannot be satisfied together. Moving would mean a new whisperx release
  (see `docs/research/whisperx-pinned-stack.md`).
- **torch 2.8.0+cu128.** It is pinned by whisperx and by the CUDA path this
  generation of card needs.

None of the paths reported against these two is one this service uses. They are
`save_pretrained` with chat-template names, the LightGlue model loader, the
`Trainer` class, and three torch functions (`torch.jit.script`,
`torch.lstm_cell`, `unpack_sequence`). The service loads its pinned models
from the folders they were fetched into, runs inference, and trains nothing.
It also runs offline after the model pull, on an internal Docker network,
with no published port. (Until service 0.5.0 one path was not offline: a
recording in a language outside the pulled alignment list fetched that
language's aligner from the hub by name, through the `from_pretrained`
loader that CVE-2026-4372 concerns. That fetch is withdrawn.)

This is written down so that the answer is on the record rather than worked
out again each time the alerts are looked at. When whisperx releases a version
that frees the pins, the stack moves as a set, which is what
`docs/research/whisperx-pinned-stack.md` exists to make possible.

## What this app holds

Gideon Transcribe holds recordings, transcripts, and notes that are
privileged and confidential. It is built to run inside one office's network,
signed in against that office's directory, and reachable from nowhere else.
Reports about that boundary, about the audit log, about the Admin-access rule
(see [ADR 0004](docs/adr/0004-admins-see-all-content-every-access-audited.md)),
or about anything that could put transcript text where it does not belong,
are especially welcome.

# Draft for the guides: the Local engine, and changing engines

A draft to judge, not yet part of any guide. It goes with the drawing
`phase-1-local-engine.html` and ADR 0031. It describes the commands as they
would behave after that work is built, so it is folded into
`docs/install.md` and `docs/admin-guide.md` in the same release, not
before. Every figure in gigabytes is arithmetic for now.

**Folded in at v1.269.0 (2026-12-13).** The install guide's "The Local
engine" and the admin guide's "Changing engines" and "How many people can
use the assistant at once" are this draft as built. The guides are the
words to read and to change from here on, and from v1.269.1 they carry the
figures the load test of 2026-12-14 measured (about 8 one-hour recordings at
once on a 72 GB card, not 12); this file stays as the record of
what was judged.

---

## For the install guide: "The Local engine" (replaces the section of that name)

The AI assistant (summaries, chat, translation to English, proposed events,
the memo, vision) needs a language-model engine. The install asks one
question: does this office run Gideon Transcribe on its own?

- **local**: this server runs the assistant's model itself. Nothing else is
  needed. This is the answer for an office with no engine of its own.
- **shared**: the office already runs an engine. The app is pointed at it
  and no model is loaded on this server for the assistant.
- **none**: no assistant for now. Transcription and cases work; summaries,
  chat and translation to English wait until there is an engine.
  `./transcribe add engine` asks again later.

### What "local" needs

The model is Qwen3.8-27B, 31 GB, downloaded once into the app data folder.
It needs room on a graphics card:

| The server has | What happens |
| --- | --- |
| One card of 72 GB (the least) | The model runs beside transcription on that card. Room for about 12 one-hour recordings being read at once, or one of six hours. |
| One card of 96 GB (the one to buy) | The same, with about three times the room. |
| Two cards or more | The install lists every card and offers to give the model a card to itself (any card of 48 GB or more). That gives the assistant the most room and leaves transcription its own card. You may still choose the transcription card. |
| One card under 72 GB | "local" is not offered. Choose "shared" or "none". |

The install prints the sum for your card before you answer: what
transcription takes, what the model takes, and what is left as the
assistant's working room. The working room is what limits how many people
can use the assistant at once. When it is full a request waits its turn;
nothing fails.

### After the install

1. `./transcribe logs vllm` shows the download. The first start takes some
   minutes.
2. `./transcribe check` says when the engine is healthy.
3. On the Panel's **Status** page, press **Test connection**. It should
   answer "ready".
4. On **Settings, AI assistant**, turn the **AI assistant** toggle on.

To turn the Local engine on later, on a server installed without it:

```bash
./transcribe engine local on
```

It lists the cards, proposes one, and asks you to confirm.

---

## For the admin guide: "Changing engines" (new, under "The AI assistant's engine")

An installation uses one engine at a time: its own (the Local engine) or
one the office runs elsewhere (a Shared engine). The Panel shows which, on
the **Status** page and at the top of **Settings, AI assistant**, with the
command that changes it. The Panel itself cannot start or stop a model;
that is always a command on the server.

**A model that is loaded holds its share of the card for as long as it
runs, whether or not anyone is asking it anything.** So when the office
stops using its own model, the model must be stopped, not only left alone.

### Moving from the Local engine to another engine

One command does both halves:

```bash
./transcribe engine
```

It asks for the other engine's network, address and model name, points the
app at it, and stops the Local engine in the same step. It says how much of
which card came free.

Check it worked:

- [ ] The command ended with "Stopped. Card N has ... GB free again."
- [ ] On the Panel's **Status** page, the AI assistant card reads "This
      office uses an engine it runs elsewhere", and **Test connection**
      answers "ready".
- [ ] `nvidia-smi` on the server no longer lists the engine on that card.

### If the model was left running

If someone pointed the Panel at another engine by hand, the Local engine is
still loaded and nothing uses it. The **Status** page says so in amber,
with how much of the card it holds. Stop it with:

```bash
./transcribe engine local off
```

Because the Panel points at another engine, this stops the unused model and
leaves the assistant exactly as it is. The command says which it did.

### Using no engine at all

The same command, on an installation whose Panel points at no other engine,
stops the model and turns the AI assistant off, so nobody sees a button for
an engine that is not there:

```bash
./transcribe engine local off
```

### Freeing the disk

Stopping the model frees the card, not the disk. The model's files (31 GB)
stay in `<App data folder>/models/vllm` so that coming back is quick. An
office that will not come back can delete that folder.

### Coming back to the Local engine

```bash
./transcribe engine local on
```

It starts the model (downloading it again if the folder was deleted) and
points the app at it. Then press **Test connection** on the Status page.

### How many people can use it at once

The Status page shows, for the Local engine, how many answers are being
written, how many are waiting, and how much of the working room is in use.
Somebody waiting at a page always goes ahead of background work (the
night's summaries, translation, comparisons, vision). If people wait often,
lower **Background work at once** on **Settings, AI assistant**, or give
the model a card to itself.

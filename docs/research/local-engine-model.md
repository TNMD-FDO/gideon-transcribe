# The Local engine's model: what fits in 20 GB beside WhisperX

Read on 2026-09-05, for the release that gives the Local engine an on/off
switch and a small model. The maintainer's rule: the model, with its cache,
uses no more than 20 GB of the 96 GB card WhisperX runs on.

## The card

Both cards are NVIDIA RTX PRO 6000 Blackwell Server Edition, 97,887 MiB each
(`nvidia-smi`, on the office server). GPU 0 carries the office's shared vLLM
(88 GB used). GPU 1 carries WhisperX, at 559 MiB idle and more while a
transcription runs. A local engine goes on GPU 1 with a memory share that
leaves WhisperX its room: 20 GB of 96 is `--gpu-memory-utilization 0.21`.

## The chapter's requirement

Any engine that stands in for the Shared engine must offer a window of at
least 131,072 tokens (the AI assistant chapter, "The engine"); the whole
Transcript goes into every call and a six-hour Recording is about 100,000
tokens. So a small model must have that context natively, not by stretching.

## The Qwen families, as published

The Shared engine's model, `Qwen/Qwen3.8-27B-FP8`, has no small sibling: the
Qwen3.8 collection holds the 27B (dense, vision-language, 262,144 native,
Apache-2.0) and a 125B-total mixture, Qwen3.8-Flash-Next, whose 6B active
parameters do not make it small on disk or in memory.

The Qwen3.5 series (February 2026) has the small dense models, all with a
262,144-token native context, all Apache-2.0, all served by vLLM with
`--reasoning-parser qwen3` as the shared engine is:

| Model | Parameters | Weights in bf16 | Official FP8 | Notes |
|---|---|---|---|---|
| `Qwen/Qwen3.5-0.8B` | 0.8B | about 1.6 GB | no | too small to summarise well |
| `Qwen/Qwen3.5-2B` | 2B | about 4 GB | no | |
| `Qwen/Qwen3.5-4B` | 4B | about 8 GB | no | fits the 20 GB rule with the full window |
| `Qwen/Qwen3.5-9B` | 9B | about 18 GB | no | over the rule in bf16; FP8 at load would fit but is a third-party or on-the-fly step |
| `Qwen/Qwen3.5-27B-FP8` | 27B | about 27 GB at FP8 | yes | over the rule |
| `Qwen/Qwen3.5-35B-A3B-FP8` | 35B total, 3B active | about 35 GB at FP8 | yes | over the rule: a mixture's weights all load |

The 4B and 9B are hybrid models (Gated DeltaNet layers with a full-attention
layer every fourth), so their attention cache per token is small: the 9B's
card gives 4 KV heads of dimension 256 on the attention layers, about 32 KB a
token in bf16 across its eight attention layers, so 131,072 tokens of context
is about 4 GB of cache; the 4B is smaller again. Both are vision-language
models; the app sends text only.

## The choice

`Qwen/Qwen3.5-4B` in bf16: about 8 GB of weights and a few GB of cache, inside
20 GB with the chapter's 131,072-token window and no quantisation step, in the
same family and with the same reasoning parser as the shared engine. The
launch the card gives, `vllm serve Qwen/Qwen3.5-4B --max-model-len 262144
--reasoning-parser qwen3`, becomes the app's with `--max-model-len 131072`,
`--gpu-memory-utilization 0.21`, the GPU by UUID, and the served name
`local-engine`. Thinking is on by default at the engine and the app turns it
off per request, as it does for the shared engine.

An office with room for more than 20 GB can put `Qwen/Qwen3.5-9B` in the
same slot with vLLM's `--quantization fp8`; that is a value in `.env`, not a
change to the app, and is not the default because no official FP8 weights
exist and on-the-fly quantisation of a hybrid model was not tried here.

## What changed on 2026-12-13 (ADR 0031, v1.269.0)

The choice above answered a narrower question than an office on its own
asks: what fits in 20 GB beside WhisperX on a card another project also
uses. For an office that runs the app with nothing beside it, the Local
engine's model is now the full one, `Qwen/Qwen3.8-27B-FP8`, and the engine
is sized to the card instead of fitted into 20 GB. The small model stays
available by naming it in `.env`.

What was read on 2026-12-13, and from where:

- The model: `Qwen/Qwen3.8-27B-FP8`, Apache 2.0, 31 GB of weights, its
  main branch at commit `c3a462cc3d38cf351f3b26cbd763469eeb74ef81` (last
  modified 2026-11-07), which is the revision the script pins.
  https://huggingface.co/Qwen/Qwen3.8-27B-FP8 and
  https://huggingface.co/api/models/Qwen/Qwen3.8-27B-FP8
- The engine at the pinned version, v0.27.1. Scheduling:
  `SchedulerPolicy = Literal["fcfs", "priority"]`, default `"fcfs"`; under
  `priority` the lower value is handled earlier and arrival settles a tie.
  The request field's description says a priority other than 0 "will
  raise an error if the served model does not use priority scheduling";
  no code that raises it was found in the files read, so whether a request
  would have been refused is not known. `vllm serve` takes `--revision`
  ("a branch name, a tag name, or a commit id").
  https://docs.vllm.ai/en/v0.27.1/cli/serve.html
- The engine's counters, from
  `vllm/v1/metrics/loggers.py` at v0.27.1: `vllm:num_requests_running`,
  `vllm:num_requests_waiting`, and `vllm:kv_cache_usage_perc`, whose own
  description is "1 means 100 percent usage": a fraction, whatever the
  name says.
- Which paths the engine's token guards, from
  `vllm/entrypoints/serve/utils/server_utils.py` at v0.27.1:
  `GUARDED_PREFIX = ("/v1", "/v2", "/inference", "/cohere")`. The counters
  page and the health page are outside those, so the app reads the
  counters without the token, on the project's own network.

What was arithmetic on 2026-12-13 (3 GB for the engine's own overhead,
about 1.1 GB of working room for each hour of talk, about 8.3 GB for the
longest reading, 40 GB of the server's own memory while the model loads)
was measured the next day; the section below has the readings.

## What was measured on 2026-12-14

A load test on the writing office's server, at the maintainer's word. The
source is the test itself: the engine's own start-up lines and counters
page, `nvidia-smi`, and `docker stats`, read on the day. Sizes here are as
those tools print them, in GiB and MiB; the app's sums call a GiB a GB, as
the cards' names do.

**How it was run.** The Local engine's container alone, started with its
values on the command line, so that nothing stored on the server changed:
`Qwen/Qwen3.8-27B-FP8` at the pinned revision, vLLM v0.27.1, on a 96 GB
card (97,887 MiB) that other work shares, at `--gpu-memory-utilization
0.49`, which is the share a 72 GB card gives the model (46.5 GiB against
the 46.1 GiB of 0.64 of 72), with the window at 131,072 tokens,
`--max-num-seqs 8` and `--scheduling-policy priority`. Transcription was
idle throughout. The requests came from a throwaway process in the
assistant's worker container, through the app's own engine client
(`core.engine.complete`), and every text was made up from a word list: no
Recording was read. An hour of talk was taken as 21,800 tokens, the app's
earlier figure (six hours fill the window); that figure was not measured
again.

**What the engine holds.**

| Reading | Value |
|---|---|
| Weights and the engine's own memory (`consumed memory`) | 28.92 GiB |
| Peak activation, inside the share | 1.99 GiB |
| Working room (the KV cache) at 0.49 of the card | 15.63 GiB, 249,879 tokens, 1.91 windows of 131,072 |
| The share asked for | 46.54 GiB of the 94.97 GiB the engine saw |
| What the card said the engine held, at rest after the start | 46,282 MiB |
| The same once it had worked, and from then on | 48,982 MiB: 1.3 GiB beyond its share, 0.50 of the card |
| The server's own memory, the container's reading | 4.8, 7.7 and 25.8 GiB of the 40 GiB allowed, over three starts; the highest when the server counted the model's files against the container |

So the model takes 30.9 GiB of its share (the sums say 31), the engine
holds 1.3 GiB beyond its share (the sums say 2), and the rest of the share
is working room. From v1.269.1 the install works the share out from what
the engine is given less that 1.3: 0.64 of a 72 GB card, 46 GB, of which
15 GB is working room, and 48 GB held in all.

**How long a start takes.** The first start took 482 seconds: about five
minutes to fetch the 31 GB on the office's line, then 138 seconds to load
and get ready. Two later starts, the files still in the server's memory,
took 73 and 79 seconds. A start after a reboot was not timed.

**What a reading takes of the room, and how long.** One request at a
time, nothing else at the engine:

| Request | Time | Working room in use |
|---|---|---|
| A one-line question | 0.1 s | |
| An hour of talk (22,145 tokens) and an answer of 500 tokens | 14.0 s | 9.8%, 1.5 GiB |
| Six hours of talk (126,564 tokens) and an answer of 335 to 500 tokens | 31.5 to 39.6 s | 50.8%, 7.9 GiB |

A whole window of 131,072 tokens is 8.2 GiB of room by the same measure,
so the sums keep 8.3 GB for the longest reading, and take 1.5 GB for an
hour of talk where the arithmetic had 1.1.

**Several at once.** No request failed and the engine preempted nothing
in any stage.

| At the engine together | Each took | Room in use |
|---|---|---|
| Four people, an hour of talk each | 20 to 23 s | 39% |
| Eight people, an hour each (the engine's limit of eight) | 29 to 34 s | 79% |
| Two people, six hours each | 36 s and 68 s: one at a time, the second waited | 51% |
| Nine requests filling the room to 100% | 44 to 58 s for an hour of talk; all answered | 100% |

**People ahead of background work.** With four background readings of
six hours queued at the engine, a person's one-line question took 2 to 3
seconds and a person's hour of talk 12 to 13 seconds, the same as with
nothing else running. Background work at once at 2 and at 4 gave the
same figures, because the engine reads one six-hour text at a time in a
room of 1.9 windows. In these stages the requests went straight to the
engine; four lanes are in "A busy day" below.

**The hold.** With people holding the room at 93%, three pieces of
background work arriving were kept back by the app (29 of their 32 looks
at the counters said "nearly full"), went in when the room fell under
85%, and were answered. When the hold did not fire and the room reached
100%, everything was still answered, only slower.

**No cache.** The engine as started keeps no cache of what it has read
(`enable_prefix_caching="False"` on its counters page): the same hour of
talk asked twice running cost the same both times, no cache counter
moved, and at rest the room reads 0% in use. So a kept reading never
takes room from a new request, and every chat question reads its
Recording again. Turning the cache on is untried.

**The Panel.** The Status page's live line read the real counters page
correctly. The engine accepted priorities 1 and 2 when started with
priority scheduling; whether an engine started without it refuses them
was not tried.

**A busy day through four lanes.** One made-up day, run twice with the
same arrivals: 26 background jobs (12 at the start, 8 of them six-hour
readings) and 112 people arriving at 3 a minute for five minutes, 8 a
minute for five, then 14 a minute for four, most with an hour of talk,
some with six hours, some with a short question. Four lanes, as the
assistant's worker has; a person goes to the front of the line but needs
a free lane, and a job in a lane is never interrupted. The lanes were a
stand-in inside the test; the gate on background work was the app's own.
Seconds; "middle" is the median.

| | Background work at once 4 | Background work at once 2 |
|---|---|---|
| Requests, failed | 138, none | 138, none |
| The whole day took | 1,072 | 1,215 |
| People at 3 a minute: whole wait, middle / 9 in 10 within / worst | 43 / 60 / 74 | 43 / 57 / 66 |
| People at 8 a minute | 32 / 47 / 57 | 41 / 59 / 68 |
| People at 14 a minute | 137 / 195 / 198 | 187 / 271 / 294 |
| Of that, in line for a lane, middle (3 / 8 / 14 a minute) | 17 / 3 / 105 | 9 / 15 / 147 |
| Background jobs: whole wait, middle / 9 in 10 within / worst | 142 / 380 / 498 | 245 / 594 / 692 |
| Working room in use at most | 80% | 81% |
| Background looks at the room that said "nearly full" | 0 of 26 | 0 of 26 |

Nothing failed and nothing was preempted. What people wait for is a
lane, not the room. A start of 2 was no better for people than 4 and
slower for the background work, since a held-back piece of background
work keeps its lane; from v1.269.1 the install writes 4. One run each
way. A first attempt at this run the same night lost its timings when
the workstation driving it shut down; its engine totals (277 requests,
none failed) agree with the run reported here.

**Not tested.** The worker's own lanes, as against the stand-in. A real 72 GB card. Transcription running on the card at
the same time: about 7.7 GB of the card was free and it was kept idle on
purpose. Real Recordings and the app's own summaries, chat with thinking
on, and vision. A card to itself at 0.92. A start after a reboot.

## Sources

- https://huggingface.co/Qwen/Qwen3.8-27B-FP8 (27B, 262,144 native, Apache-2.0, vLLM launch)
- https://huggingface.co/collections/Qwen/qwen38 (the four models of the Qwen3.8 collection)
- https://huggingface.co/Qwen/Qwen3.8-Flash-Next-FP8 (125B total, 6B active, qwen-community-1.0)
- https://huggingface.co/Qwen/Qwen3.5-4B (4B, 262,144 native, vLLM command, Apache-2.0, February 2026)
- https://huggingface.co/Qwen/Qwen3.5-9B (9B, the architecture figures, 262,144 native, thinking on by default)
- https://huggingface.co/api/models?author=Qwen&search=Qwen3.5 (every Qwen3.5 model id, which have FP8)

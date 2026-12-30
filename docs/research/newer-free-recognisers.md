# Newer free recognisers: is anything better than Qwen3-ASR on poor audio?

Read 2026-12-18 at the maintainer's ask, as the follow-on to
`docs/research/voice-cleaning-models.md`: that note found that cleaning the
sound does not help a large recogniser, and that the recogniser itself is
what copes with poor sound. This note asks whether a free recogniser newer
than the two the app runs (Whisper large-v3 turbo through WhisperX, and
Qwen3-ASR-1.7B with its aligner, `docs/research/qwen3-asr.md`) does better on
recordings like a body-worn camera, a car camera, a jail call or a badly
compressed file. Nothing was run and nothing of the app changed.

**How it was read, and how far to trust it.** Two readers gathered the
facts. Read directly from the pages' own data: the Hugging Face leaderboard
[I1], the Artificial Analysis table [I3], the Hume leaderboard [I4], the
method of the AIMultiple test [I2], and one paper as its PDF [I6].
Everything else came through a page-reading tool that summarises, so those
figures are as relayed and want a second look before they are quoted or
pinned. A model's own figures are its maker's claims. Figures from
different model cards cannot be compared with each other: the leaderboard
changed its test sets during 2026, and the same model shows different
averages on different pages.

## The answer in short

1. **The app already runs the free recogniser that independent tests favour
   most on poor English audio.** Used as released, Qwen3-ASR-1.7B is ahead of
   Whisper large-v3 on real video with background noise, on a police
   department's body-worn cameras, on police radio in one city of two, on
   call-centre recordings, on real telephone audio (in another language) and
   on added noise. The margins on the two tests nearest this office's work
   are small: two to four points.
2. **One newer model is worth watching: Cohere Transcribe 2.0** (Apache-2.0,
   published 2026-12-04). It leads the free models on the public leaderboard,
   its noisy set, long recordings and Spanish included. It is eleven days
   old, has no independent test on real poor audio, and cannot be given a
   list of names.
3. **How the audio is cut and where speech is found matters more than which
   model reads it.** On body-worn cameras the error rate went from 24% with
   pieces marked by a person to 60% with the automatic pipeline. The same
   Whisper went from 11% to 43% by cutting alone. Qwen3-ASR hardly cares how
   it is cut.
4. **Qwen3-ASR's own fault under noise is leaving speech out**, not
   inventing it: it had the second-highest count of dropped stretches in one
   test. That fits a transcript that "misses a lot". (Corrected 2026-12-29:
   this point also said it drops whispered speech "unless its speech
   detection is relaxed". That detector was the study authors' own, put in
   front of the model, and the app runs none on this path; see the table
   under "Left out, invented, repeated".)
5. **Music behind speech cost every decent model little; noise cost four
   times more** (one test, on online video).
6. **On truly bad audio everything is poor**: 29 to 51% errors on body-worn
   cameras for the best models as released. Tuning on tens of hours of an
   office's own corrected audio is the one thing shown to cut that, by a
   sixth to a third, and Whisper is the model with the record for taking it
   well; the one tuning of Qwen3-ASR with human transcripts made it worse.
7. **Nobody has tested any of these models** on English 8 kHz telephone or
   jail calls, a low-bitrate MP3, real Spanish and English mixed in
   conversation, or speech under a radio in a room.

A correction to the first note: "Voxtral Small Transcribe 3", which scored
well in the noisy test quoted there, is not a free model. Its maker lists it
as "Premier", through its service only. The free Voxtral models are the two
of July 2025, and they are weak on noise [M1].

## Part 1. The candidates

Licences are as the model card states them. "Own container" means it needs
software newer than the recogniser image's pins (transformers 4.57.6) or a
different toolkit, so it could not share that image.

### Free, and of a size the card could hold

| Model | Maker, released | Licence of the model | Size | English, Spanish | Its own word times | Takes names | Runs on | Source |
|---|---|---|---|---|---|---|---|---|
| **Qwen3-ASR-1.7B** (the app's) | Alibaba, 2026-01-29 | Apache-2.0 | 1.7B | both, detects | no, a separate aligner | yes, as context | `qwen-asr` 0.0.6, still the only release; the newer `-hf` copies need Transformers 5.13 | [M2] |
| **Cohere Transcribe 2.0** | Cohere Labs, repository made 2026-12-04 | Apache-2.0 | 2B (a 450M "nano" too) | both, detects | yes, and forced alignment | **no**: "No unstructured prompting" | Transformers 5.27 or later, Python 3.11; own container | [M3] |
| Cohere Transcribe 03-2026 | Cohere Labs, 2026-03-26 | Apache-2.0, but gated | 2B | both, language must be given | no | no | Transformers 5.4; own container | [M3] |
| **IBM Granite Speech 5.0 2B** | IBM, 2026-10-20 | Apache-2.0 | 2B | both | no | yes, keywords, "up to 2000" | the card says Transformers 4.52.1 or later (its sister models ask for 5.8 and 5.16) | [M4] |
| Granite Speech 4.1 2B Plus | IBM, 2026-04-28 | Apache-2.0 | 2B | both | yes | yes | Transformers 5.8; own container | [M4] |
| **Parakeet TDT 0.6B v3** | NVIDIA, 2025-08-14 | CC-BY-4.0 | 0.6B | both, detects | yes | no | NeMo 2.4; own container | [M5] |
| Parakeet TDT 0.6B v2 | NVIDIA, 2025-05-01 | CC-BY-4.0 | 0.6B | English only | yes | no | NeMo 2.2; own container | [M5] |
| Canary 1B v2 | NVIDIA, 2025-08-14 | CC-BY-4.0 | 1B | both | yes | no | NeMo; own container | [M5] |
| Canary-Qwen 2.5B | NVIDIA, 2025-07-17 | CC-BY-4.0 | 2.5B | English only | no | not described | NeMo 2.5; own container | [M5] |
| Voxtral Mini 3B (2507) | Mistral, July 2025 | Apache-2.0 | 3B, about 9.5 GB of card | both, detects | no | no | Transformers 4.54 or vLLM | [M1] |
| Phi-4-multimodal | Microsoft, February 2025 | MIT | 5.6B | both | no | no | Transformers 4.48, clips of 40 s | [M6] |
| Whisper large-v3-turbo (the app's) | OpenAI | MIT | 0.8B | both | yes | a prompt | as today | [M7] |
| MOSS-Transcribe-Diarize | OpenMOSS, 2026-07-09 | Apache-2.0 | 0.9B | English; "50+" claimed | yes, with speakers | yes, hotwords | remote code from the repository; one runner "not supported in CUDA 12" | [M8] |

### Free on paper, but out for this app

| Model | Why | Source |
|---|---|---|
| Nemotron 3.5 Transcribe (NVIDIA, OpenMDW-1.1) | 34B; its target is one 80 GB card | [M5] |
| Voxtral Small 24B (2507) | about 55 GB of card | [M1] |
| ishiki-asr-1.0 | 25 GB of weights, English only, a merge of other models | [M8] |
| Kyutai STT | no Spanish | [M9] |
| FireRedASR2, SenseVoice, Dolphin | no Spanish, or Eastern languages | [M10] |
| distil-large-v3.5, OLMoASR | English only | [M7] |

### Not free to run, whatever the name suggests

| Model | The catch | Source |
|---|---|---|
| Voxtral Small and Mini Transcribe 3 (October 2026), Voxtral Mini Transcribe 2 | "Premier", the maker's service only; no weights | [M1] |
| MAI-Transcribe (Microsoft) | the maker's service only | [M6] |
| CrisperWhisper 1 and 2.0 | non-commercial licences | [M7] |
| Rev Reverb | "Rev Model Non-Production License": testing, research and evaluation only | [M10] |
| NVIDIA's Spanish and English code-switched Parakeet | only inside its paid Riva packaging, behind a sign-in | [M5] |
| Calm-Whisper | a paper; no weights released | [M7] |

### Qwen3-ASR since the app adopted it

No new model and no new package since January. Its maker has answered none
of these reports [M2]:

- 129, endless repetition (about one file in ten under vLLM): closed for
  inactivity.
- 197, words with no length from the aligner: open since July; about 2.5% of
  words overall, about 8% on conversation. An unreviewed fix exists in
  someone else's copy.
- 186, the names given as context leaking into the transcript on weak or
  near-silent audio: closed for inactivity.
- 232 (2026-12-15), made-up titles on short clips with no speech: open.
- 213 and 207, the two bugs the app already works round: open.
- 220 and 218: the package's pin of transformers 4.57.6 blocks security
  fixes and clashes with Transformers 5.13 or later.

### What the makers claim (not independent)

- Cohere Transcribe 2.0 [M3]: far-field speech 8.13, CHiME-6 13.26, long
  recordings 7.77, code-switching (SwitchLingua, pairs not listed) 7.05; in
  the same table Whisper large-v3 averages 8.24 and Qwen3-ASR-1.7B 6.15
  against its 4.97. On clips with no speech, output on 0.00% of them, against
  48.71% for its March version, which the earlier card called "eager to
  transcribe, even non-speech sounds". Audio over 35 seconds is cut at quiet
  points by itself. Card memory not stated.
- Granite Speech 5.0 2B [M4]: "increased robustness to noise, reverberation
  and distant microphone speech", the figures only in pictures; pieces "of
  up to ~2 minutes". Its sister model's card says a repetition penalty
  "helps prevent loops".
- Parakeet TDT v3 [M5]: with noise added, 6.34 clean, 7.12 at 10 dB, 8.23 at
  5 dB, 11.66 at 0 dB, 19.88 at -5 dB. Version 2 is the only card of all
  with a telephone table: 6.32 on simulated 8 kHz against 6.05.

## Part 2. What independent tests found

WER is word error rate in percent, lower is better.

### The public leaderboard, as of 2026-12-15 [I1]

Hugging Face's Open ASR Leaderboard, 85 models. Its English average now
includes a noisy set (URGENT24: speech with noise and room echo added by a
program) and two private sets the models cannot have learned.

| Model | Average | Meetings (AMI) | Noisy (URGENT24) | Private conversation | Spanish | Long recordings |
|---|---|---|---|---|---|---|
| Cohere Transcribe 2.0 | 4.97 | 6.52 | 6.77 | 11.61 | 2.15 | 9.00 |
| Cohere Transcribe 2.0 nano | 5.77 | 7.70 | 9.82 | 12.26 | 3.11 | 9.48 |
| **Qwen3-ASR-1.7B** | 6.15 | 8.31 | 9.93 | 12.29 | 3.70 | not entered |
| Granite Speech 5.0 2B | 6.68 | 6.96 | 10.22 | 14.56 | not read | not entered |
| Parakeet TDT 0.6B v3 | 7.04 | 9.42 | 11.52 | 13.53 | 3.71 | 12.60 |
| Voxtral Small 24B (2507) | 7.44 | 13.25 | 12.34 | 15.46 | 2.60 | not entered |
| **Whisper large-v3** | 8.24 | 13.63 | 13.73 | 15.66 | 3.35 | 13.10 |
| Voxtral Mini 3B (2507) | 8.32 | 13.57 | 15.66 | 16.24 | 3.91 | not entered |
| Canary 1B v2 | 8.43 | 13.03 | 14.56 | 15.84 | 3.23 | not entered |
| Whisper large-v3-turbo | 8.75 | 13.88 | 13.69 | 15.95 | 3.85 | 12.82 |

Two cautions the board itself gives. A "benchmark fitting" tab measures how
often a model repeats a known mistake in one public set's answers, a sign
that its public scores flatter it: Granite 4.1 0.41, Parakeet v3 0.28,
Qwen3-ASR-1.7B 0.25, Whisper large-v3 0.07. And on read Spanish Qwen3-ASR is
a little behind Whisper large-v3 (3.70 against 3.35).

### Real video with real noise and music [I4]

Hume AI's set (a voice company that makes none of the ranked recognisers):
English, about 17 hours, the background clips taken from public online video,
not mixed by a program; three or more people checked each transcript.

| Model | Average | Background, all | Music | Noise | Emotional speech | Conversation |
|---|---|---|---|---|---|---|
| **Qwen3-ASR-1.7B** | 7.43 | 9.12 | 3.48 | 14.95 | 7.11 | 6.45 |
| Parakeet TDT 0.6B v3 | 8.34 | 9.85 | 3.76 | 16.15 | 8.41 | 7.49 |
| Canary-Qwen 2.5B | 9.18 | 11.36 | 3.48 | 19.51 | 9.30 | 7.85 |
| Whisper large-v3-turbo | 9.75 | 9.90 | 3.85 | 16.15 | 10.19 | 9.47 |
| Cohere Transcribe 03-2026 | 10.06 | 10.24 | 3.96 | 16.73 | 10.28 | 9.99 |
| **Whisper large-v3** | 10.23 | 10.43 | 4.19 | 16.88 | 10.83 | 10.29 |
| Voxtral Mini 3B | 10.73 | 10.46 | 3.34 | 17.82 | 11.97 | 10.89 |
| Canary 1B v2 | 11.78 | 13.45 | 5.63 | 21.53 | 11.95 | 10.39 |
| Granite Speech 3.3 8B | 12.21 | 16.41 | 5.18 | 28.03 | 11.58 | 9.64 |

Music behind speech cost 3 to 5 points for every decent model; noise cost
four times that. Cohere's March model, first on the public board at the
time, was only level with Whisper here. Not covered: Cohere 2.0, Granite
5.0.

### Body-worn cameras and police radio

| Test | Result | Source |
|---|---|---|
| Traffic stops from one police department's body-worn cameras (three universities, 2026-12-09), 187 videos, pieces marked by a person. Officer and civilian WER, as released | Qwen3-ASR-1.7B 28.63 and 46.28; Whisper large-v3 30.00 and 50.89; Qwen3-ASR-0.6B 31.75 and 49.52; Whisper large-v3-turbo 32.25 and 52.55 | [I5] |
| the same, Whisper large-v3 tuned on about 150 hours of such recordings | 24.74 and 43.99 with every weight tuned; 24.81 and 43.74 with a small add-on (LoRA) | [I5] |
| the same, with the automatic pipeline in place of pieces marked by a person | officer WER 23.87 became 59.94 | [I5] |
| Police radio, two cities (one university, 2026-09-28), about 2.3 hours each, numbers written one way before scoring | one city: Qwen3-ASR-1.7B 0.361, Whisper large-v3 0.369. The other: 0.344 and 0.435 | [I6] |
| the same, scored as written | the first city flips: Whisper 0.601, Qwen3-ASR 0.675. Qwen3-ASR writes numbers and radio codes differently | [I6][I7] |

### Call centres, telephones, noise added by a program

| Test | Result | Source |
|---|---|---|
| Call-centre conversations, 128.6 hours, 14 accents, 16 kHz (a speech company, none of its own models ranked) | by how the audio was cut (by a person, by speech detection, blind 30 s, blind 60 s): Qwen3-ASR-1.7B 7.9, 8.3, 7.8, 7.4. Parakeet v3 8.8, 9.2, 9.9, 12.1. Whisper large-v3 10.7, 15.0, **42.9**, none. Granite 2B 10.8, 13.1, 14.0, 19.7 | [I8] |
| Real telephone audio, Malay and English, 2.1 hours | Qwen3-ASR-1.7B 7.3, Parakeet v3 15.1, Whisper large-v3 17.8 | [I9] |
| Noise at 0 dB and room echo added to 43,000 utterances (a university and a research laboratory) | noise: Qwen3-ASR-1.7B 7.4, Whisper large-v3 12.1; echo: 5.0 and 8.4 | [I10] |
| Three classic noisy and far-field sets (a group whose own model is built on Qwen3-ASR, so not neutral) | overall Qwen3-ASR-1.7B 7.93, Whisper large-v3 10.72, Parakeet v3 11.15, Canary 1B v2 11.84, Voxtral Mini 12.15. At the worst noise Whisper beat Parakeet, Canary and Voxtral | [I11] |
| 24 recordings, 36 minutes, the babble of 36 voices added 4 dB under the speech (AIMultiple, 2026-12-09) | Cohere Transcribe 13.97, Granite 5.0 2B 17.28 (both run by the tester from the free weights); Nemotron 3.5 21.75, Qwen3-ASR-1.7B 22.19, Whisper large-v3 34.48 (all three through a third party's hosting, at its defaults) | [I2] |
| Artificial Analysis index | no noisy, far-field or telephone condition. The same Whisper large-v3 scores 3.93 to 9.92 by who hosts it | [I3] |

The 36-minute test is the one that made the newer models look far ahead.
Whisper and Qwen3-ASR were not run by the tester there, and nothing is said
of how the host cut the audio; the tests above show how much that moves
Whisper.

### Left out, invented, repeated

| Finding | Source |
|---|---|
| Under the babble, stretches of three or more words dropped per 1,000: Whisper large-v3 16.9, **Qwen3-ASR 11.8**, Cohere 4.9, Granite 5.0 4.0, Nemotron 3.0. Stretches invented: Nemotron 5.2, Whisper 2.5, Granite 2.1, Qwen3-ASR 1.0, Cohere 0.6 | [I2] |
| Whispered words missing: Qwen3-ASR-1.7B 32.2% behind the study's own speech detection at its default settings, 5.7% with that relaxed; Whisper large-v3 1.8 to 10.4% (a dictation company's study). The detector was the authors', not a part of Qwen3-ASR: "the speech detection in our own deployment", run "before the model"; which detector and its default values are not stated. The app's Qwen3-ASR path runs no speech detector (`model_process._run_qwen` sends every piece whole), so this figure says nothing about the app. Corrected 2026-12-29; the source read again that day | [I12] |
| With part of the sound masked, the share of added words that are repeats: Qwen3-ASR-1.7B 3%, Canary-Qwen about 30%, Whisper large-v3 35%, Granite 49 to 57% | [I10] |
| Whisper with no speech detection in front wrote words on 62% of silent clips, 97% of music clips and 90% of other sounds (large-v3; turbo 60, 97 and 81) | [I13] |
| Speech detection in front of Whisper cuts invented text but can drop quiet speech: 80.7% WER on whispered speech with it, 61.1% without | [I12] |
| Loops in Qwen3-ASR on long or poor recordings, reported on other people's runners, not the maker's own: one passage 93 times in a 34-minute recording sent whole; 14 loops in a 43-minute far-field call. A repetition penalty of 1.1 to 1.2 stopped them at some cost | [I14] |
| With four other voices 10 dB under the speaker, Nemotron 3.5 wrote down the wrong talkers (219% WER) | [I15] |

### Spanish, and Spanish with English

- Read Spanish on the leaderboard: Cohere 2.0 2.15, Voxtral Small 2.60,
  Canary 1B v2 3.23, Whisper large-v3 3.35, Qwen3-ASR-1.7B 3.70, Parakeet v3
  3.71, Whisper turbo 3.85 [I1].
- Mixed Spanish and English, 259 sentences spoken by a speech synthesiser,
  clean (ServiceNow): Voxtral .049, Parakeet .117, Whisper large-v3-turbo
  .161. With no language set, Whisper translates into English instead of
  writing what was said. Qwen3-ASR, Cohere and Granite not tested [I16].
- Recordings in two languages with "English only" chosen: the other language
  was lost in 87% of recordings by Whisper large-v3 and 38% by
  Qwen3-ASR-1.7B; with both languages chosen, 45% and 20% [I12].
- Ten languages, clean (the maker of a transcription site): Whisper large-v3
  well set up 6.6, Parakeet v3 7.5, Qwen3-ASR-1.7B 8.2 [I15].

### Tuning a model on an office's own audio

| Test | Audio used | Before and after | Source |
|---|---|---|---|
| Body-worn cameras, Whisper large-v3 | about 150 hours of recordings with human transcripts | officer 30.0 to 24.7; civilian 50.9 to 44.0. The small add-on did as well as tuning everything | [I5] |
| Police radio, with no human transcripts: each model tuned on machine transcripts another model had judged good | 16 to 18 hours kept of 24 | Qwen3-ASR 0.344 to 0.305 and 0.361 to 0.350; Whisper gained little. Tuning Whisper on another city's human transcripts made it worse | [I6] |
| Telephone, Malay and English | about 60 hours | Whisper large-v3 17.8 to 11.7. **Qwen3-ASR-1.7B 7.3 to 11.5, worse** | [I9] |
| Conversation in several languages, Whisper large-v3 | 1,500 hours | its own kind of audio 15.96 to 10.07, but other audio 9.86 to 13.11: tuning cost it elsewhere | [I17] |

## Part 3. What this means for the app

- **No switch is supported.** The app's upload recogniser is the one the
  independent evidence favours. The October trial said the same by ear on
  this office's own recordings (Qwen3-ASR right 24 times of the 31 where one
  recogniser was), and also found both wrong on half the disputed stretches,
  which no recogniser change mends.
- **The better lead is how the app cuts and detects, not which model
  reads.** The service already cuts at about 45 seconds at pauses, the shape
  the tests favour. Two things the reading points at and the app has never
  measured: whether quiet or noisy speech is being dropped before or by the
  recogniser on the recordings that "miss a lot" (the 16 kbit/s recording
  of the poor-audio look wrote 92 words a minute and thinned in its second
  half), and whether a small repetition penalty would stop the loops over
  music that the Doubtful words catch now tidies after the fact. Both are
  the writer's reading of the evidence, not findings.
- **Cohere Transcribe 2.0 is the one candidate that would earn a trial**,
  beside Qwen3-ASR and never in its place at first: it is the only newer
  free model ahead of Qwen3-ASR on the noisy set, long recordings and
  Spanish, and its maker claims no text over non-speech. Against it: eleven
  days old; no independent test on real poor audio; no names, which the
  app's Vocabulary gives the recogniser today; Transformers 5.27, so a
  container of its own beside the recogniser's; card memory not stated. Its
  March version did not hold its leaderboard place on real audio.
- **Granite Speech 5.0 and Parakeet v3** are behind Qwen3-ASR on every
  independent test of noise read here. Neither earns a trial on this
  evidence.
- **Tuning** is the one route shown to move truly bad audio, and it asks for
  tens of hours of an office's own recordings with corrected transcripts, a
  thing of a different size from a recogniser choice. Recorded here, not
  proposed.
- A trial would follow the October one's shape (`docs/research/qwen3-asr.md`,
  Part 2): a scratch container on the app's card inside its reserve, the
  poor recordings and a few clear ones, counts first and then the
  maintainer's ear on a local page, everything removed after.

## Part 4. Cohere Transcribe 2.0 tried on the office's own recordings (2026-12-29)

A trial on the server, at the maintainer's word, beside the app and not in it:
nothing was built, the app's service and its Queue were not used, and the
trial's folder, weights and base image were removed afterwards. Counts only
are recorded here. Whether the extra words are right is for a person's ear:
the maintainer answered a blind listening sheet of 31 places the same day,
and its result is under "By ear" below.

### What was run

- The model at revision `e7a14c47621a0b2f905fe22e42f601ac0e218201`, with
  Transformers 5.27.1, in the upstream PyTorch image (2.11.0, CUDA 12.8), on
  Transcribe's card with a 10 GB ceiling and no network.
- Thirteen Recordings that Qwen3-ASR had already read, one Side each, 304
  minutes in all: three from the October set, one with music, four "hard"
  (a large share of words Qwen3-ASR could not place), four clear, and half an
  hour of one Interview in Spanish and English.
- Cohere cut the sound itself (it splits anything over 35 seconds at a quiet
  point). The app's own 45-second cutting was tried in the second run, under
  "The app's repeat catches tried on Cohere's loops".
  Whisper was not read a third time.
- Qwen3-ASR's words are the words the app holds, so they are after the
  Doubtful words catch and the repeats rules where those acted. Cohere's are
  as the model wrote them. No line of any of the thirteen had been corrected,
  so neither reading is "the truth".

### What it cost to run

| | Cohere Transcribe 2.0 | Note |
|---|---|---|
| Card memory | 4.1 GB loaded, 5.1 GB at most, 6.1 GB reserved | Reading eight 35-second chunks at once. Qwen3-ASR's container held 7.9 GB the same day. |
| Speed | 165 to 265 times real time | All thirteen in 1.3 minutes. |
| Word times | Every word had a start and an end | 0 words left without a time in about 36,700. |
| Errors | None | No block had to be halved for memory. |

Two things had to be put right before it would start, and both matter to a
build:

1. **It reaches for the internet at start.** With no network, loading failed:
   Transformers 5.27.1 tries to fetch an optional speed-up part
   (`kernels-community/activation`) from the Hugging Face Hub. Setting
   `USE_HUB_KERNELS=NO` stops that and the model loads from its folder alone.
   An image for this app would have to set it, or the app would break its own
   rule against reaching outside at run time.
2. **The base image must be built for the card.** The first image tried
   (PyTorch 2.14.1 built for CUDA 12.6) does not support the server's card
   generation at all; the CUDA 12.8 build does.

### The counts

Words are counted with back-to-back repeats shown once. "Same" is words both
readings have in the same order, as a share of the longer reading. A "piece"
is one of the app's 45-second pieces.

| Group | Recordings | Minutes | Words, Qwen3-ASR | Words, Cohere | Same | Pieces | Cohere 10+ words more | Qwen3-ASR 10+ words more |
|---|---|---|---|---|---|---|---|---|
| Clear | 4 | 69 | 9,488 | 9,933 | 84% | 92 | 22 | 4 |
| October set | 3 | 88 | 10,710 | 11,569 | 71% | 116 | 40 | 6 |
| Spanish and English | 1 | 30 | 4,468 | 4,584 | 71% | 40 | 8 | 5 |
| Hard | 4 | 73 | 5,641 | 6,591 | 57% | 98 | 43 | 10 |
| Music | 1 | 44 | 1,203 | 3,014 | 8% | 59 | 27 | 0 |

- **Cohere wrote more words everywhere**, 5% more on clear sound and 17% more
  on hard sound. In the hard group it wrote 125 words in four pieces where
  Qwen3-ASR wrote none; the reverse never happened. More words is not more
  right words; only the listening sheet says which.
- **The two agree on clear sound and part ways on hard sound** (84% down to
  57%), which is what two different models do when the sound gives them
  little.
- **The music Recording says nothing either way.** The Doubtful words catch
  had already acted on Qwen3-ASR's words there, so its count is after words
  were taken out.

### Where Cohere did worse

- **It loops, and on speech.** A run of words written ten times or more back
  to back: Cohere six places on three Recordings, Qwen3-ASR none. The worst
  was one word written 186 times across 30 seconds of a Jail call where
  Qwen3-ASR wrote 76 different words, and four words written 36 times across
  15 seconds where Qwen3-ASR wrote 42. Those stretches held sound (about 80%
  of each), so real speech was lost under the loop. The others were on a quiet
  stretch of a Body camera video and on the music Recording. Counting every
  repeat of three or more, the October set had 696 looped words from Cohere
  against 110 from Qwen3-ASR. The maker reports no output at all on sound
  without speech (0.00% on its own test, read from the model's page
  2026-12-29) [M3]; on that quiet stretch and on the music it wrote loops.
- **It cannot be given names.** Qwen3-ASR is given the Recording's vocabulary
  and Cohere takes none. On the October set, the names on the Recordings'
  lists were written 46 times by Qwen3-ASR and 30 times by Cohere.

### By ear

The sheet: 31 places of about 14 seconds, chosen by a script from the places
where the two readings differ most (ten hard, eight October, five music, four
clear, four in Spanish), the sound beside the two readings as A and B, which
was which changing at random. The maintainer listened and chose, on a page
served to their own computer only; the answers hold choices and no words.

| Group | Places | Cohere closer | Qwen3-ASR closer | Both about right |
|---|---|---|---|---|
| Hard | 10 | 9 | 1 | 0 |
| October set | 8 | 7 | 0 | 1 |
| Music | 5 | 5 | 0 | 0 |
| Clear | 4 | 3 | 1 | 0 |
| Spanish and English | 4 | 4 | 0 | 0 |
| **All** | **31** | **28** | **2** | **1** |

- **Where the two differ, Cohere was closer 28 times in 31.**
- **Its extra words were said.** In nine places Qwen3-ASR had written nothing
  and Cohere had written 9 to 58 words; the maintainer chose Cohere in all
  nine. In the 21 places where one reading was chosen and both had written
  something, the one chosen was the longer in 13 and the shorter in 7.
- **Words nobody said** were ticked against Qwen3-ASR in seven places and
  against Cohere in one.

What this does not show:

- **It is not a rate for whole Recordings.** The places were picked because
  the readings differ, and where they agree nobody listened.
- **Cohere's loops were left off the sheet.** A place where either reading
  repeated a word four times running was not eligible, so its known failing
  was not heard.
- **The hard and music groups lean against Qwen3-ASR.** Those Recordings were
  chosen because Qwen3-ASR could not place many of its words in time, so some
  of its words may have been shown in the wrong 14 seconds. Leaving both
  groups out, Cohere was closer in 14 of 16 and Qwen3-ASR in 1.
- **One listener, 31 places, one Spanish Recording.**

### The app's repeat catches tried on Cohere's loops (second run, same day)

At the maintainer's word ("Test the loops") the model was fetched again and
put where Qwen3-ASR stands in the service: each Recording cut into the
service's own 45-second pieces, each piece read by Cohere, and the service's
own `catch` and `second_reading` (`recognising.py` as released in v1.319.1)
run over the words. In the Second reading, Qwen3-ASR's stored words for the
piece stood in for Whisper, which was not run. The same thirteen Recordings,
411 pieces, 37,340 words; removed from the server again afterwards.

**The catches caught three of nine.** Fed in the app's pieces, Cohere wrote
nine Repeats of ten times or more, in five pieces of three Recordings. The
job-wide rule (over a quarter of the words) acted on no Recording: the worst
share was 13.7%. The faster-than-speech rule acted on one piece.

| Piece | Repeats of 10+ | Words a second | Caught | Sound in the piece | Qwen3-ASR's words there | Read again in three cuts |
|---|---|---|---|---|---|---|
| Jail call, A | 4 words 36 times; 1 word 14 times | 5.7 | no | 67% | 108 | 119 words, no loop, 70% of them also Qwen3-ASR's |
| Jail call, B | 1 word 180 times | 5.2 | no | 84% | 131 | 295 words, still two loops |
| Music, 1 | 4 words 31 times | 3.5 | no | 13% | 5 | 67 words, no loop |
| Music, 2 | 4 words 39 times; 4 words 15 times; 3 words 27 times | 7.8 | yes, all three | 46% | 15 | 345 words, still two loops |
| A clear Recording, a quiet piece | 10 words 13 times; 1 word 19 times | 5.6 | no | 25% | 0 | 11 words, no loop |

- **Why most were missed.** The line is six words a second, drawn on
  Qwen3-ASR's stuck pieces (one held 728 words in 49.5 seconds, about
  fifteen a second; `docs/research/doubtful-words.md`). Cohere's stuck pieces
  came out at 5.2 to 5.7 words a second, just under the line. That fits its
  own limit of 512 tokens for each chunk of up to 35 seconds [M3], though the
  cause was not tested. After the catch,
  six loops holding 590 extra words were still in the words.
- **The Second reading did not step in.** A piece is read again only when it
  is thin after the catch. The missed loops kept their pieces full of words,
  so none was read again.
- **Reading again in shorter cuts helps some of the time.** Done by hand for
  the five pieces: three came back with no loop (one of them, Jail call A,
  with 119 words of which 70% were also Qwen3-ASR's, so the speech under the
  loop was recovered), and two looped again.
- **Where it loops moves with the cutting.** With its own cutting Cohere
  looped on a Body camera video and not on the clear Recording; fed the
  app's pieces it was the other way round. The Jail call and the music
  looped both ways. No loop was written on the other ten Recordings.
- **A line that would have caught all five pieces** (counted from the table,
  not tried): in every one, over half the piece's words were the later
  writings of its Repeats (55% to 92%). A pace line of five words a second
  would have caught four. Neither has been tried against Qwen3-ASR's raw
  output, which the existing figures were drawn on, and a rule that acts on
  raw output is to be tried there first.
- **Where Cohere loops over speech, Qwen3-ASR had the words** (108 and 131
  words in the two Jail call pieces). With both readings to hand, a stuck
  piece of one can take the other's words.

### Four things measured (third run, same day)

At the maintainer's word ("Measure the four"), fetched once more and read
the app's way, one 45-second piece at a time: six clear Recordings, three
calls with two Sides (six Sides), the whole Interview in Spanish and English
(151 minutes) and one whole car camera with music (7.6 hours). 778 minutes
of sound, read in under seven minutes. Counts only; removed again after.

**1. Word times: as good as Qwen3-ASR's aligner where that can be checked.**
The two models time their words by different means, so where they agree
both are probably right. On the words both wrote, in runs of three or more:

| Recordings | Words compared | Middle gap | Within 0.3 s | Over 2 s |
|---|---|---|---|---|
| Six clear Recordings | 1,327 to 2,576 each | 0.02 to 0.03 s | 93 to 97% | 0 to 2% |
| Six Sides of three calls | 679 to 1,575 each | 0.03 to 0.04 s | 81 to 95% | 1 to 11% |
| The Interview, Spanish and English | 6,208 | 0.04 s | 86% | 4% |

Neither runs early or late against the other (0.00 to 0.02 s). On every
one of these, fewer of Cohere's words than of Qwen3-ASR's were timed onto a
quiet instant. No word came without a length, out of order or outside its
piece; a handful in each Recording ran longer than three seconds. On poor
sound there is nothing to check against, since Qwen3-ASR's aligner fails
there.

**2. The language heard: it does not say.** Left to find the language
itself, the model writes no language mark; its own code notes that it
"doesn't output the language it detected", and the model's public samples
showed the same. The app needs each piece's language for mixed calls and for
the Translation. What was measured instead:

- Told English on a Spanish and a French public sample, it still wrote
  Spanish and French: the language given is a hint, not an order to
  translate. Three public samples only.
- On six English Recordings, eight pieces each, reading with no language
  given changed almost nothing (94 to 100% the same words).
- On the Interview with no language given, a plain count of small common
  words read Cohere's words as Spanish in 55 of the 59 pieces Qwen3-ASR
  called Spanish. Of the 28 it called English, 18 read as English and 10 as
  Spanish; Qwen3-ASR's own words read as Spanish in 8 of the 28, so most of
  those are pieces with both languages in them.
- So a gauge on the words could stand in, and pieces with both languages
  are its weak spot. Not built; counted only.

**3. Calls with two Sides: no loops, but it writes the other party's
voice.** No Repeat of ten or more on any of the six Sides. It wrote 21% more
words than Qwen3-ASR (11,599 against 9,587). Most of that is the other
party leaking across the line:

| | A Side's words also written on the other Side at the same moment |
|---|---|
| Cohere | 74 to 87% |
| Qwen3-ASR | 47 to 76% |
| By chance (the other Side moved 90 seconds) | 6 to 9% |

In 102 of 109 pieces at least half of Cohere's words were also on the other
Side; for Qwen3-ASR, 65 of 109. These calls leak badly for either model,
and Cohere hears the leak more. The app marks a line that is the same as
the other Side's; whether that copes with this much was not tried.

**4. Whole long Recordings: it runs through.** Both read to the last minute
at about 150 times real time, with the card flat from start to finish
(4.1 GB held, 4.4 GB at most).

- The Interview: words in each half hour tracked Qwen3-ASR's (the first
  hour is near silent for both). Four Repeats of ten or more over the whole
  of it, two caught. In 108 quiet pieces Cohere wrote 359 words and
  Qwen3-ASR 7.
- The car camera with music: Cohere wrote 25,704 words, 12,255 of them in
  pieces with almost no sound above the background, against the 1,119 the
  app holds from Qwen3-ASR after its catch. Fifteen Repeats of ten or more,
  six caught; the repeat share was 8.5%, under the quarter at which the
  whole-Recording catch acts. Nobody listened: the words may be the radio's
  or may be invented. Either way the Transcript would be long, and nothing
  the app has today would warn the reader.

### Words over music: three counts and a second listening sheet (fourth run)

At the maintainer's word, to find out whether the words Cohere writes over
music are there to be heard. Two Recordings with music where the Doubtful
words catch had acted (the 7.6-hour car camera and one of 44 minutes) and
two clear ones for comparison. Three counts rode on the same readings, each
a way the app might doubt or mend Cohere's words without a person listening.

**The "quiet" pieces of the long car camera hold talking-pace words that come
back the same.** The 12,255 words sit in 141 of the 258 quiet pieces, about
87 a piece, which is two words a second: the pace of ordinary talk. "Quiet"
is the app's gauge against the Recording's own loudest sound, not silence.
That points to real sound (a person, a radio, a song) and away from words
made up from nothing, but it is not proof; the sheet decides.

**A. Two readings, the second with its cuts moved by 22 seconds.**

| Recording | Pieces where the two agree on two thirds or more | Words in pieces agreeing under half |
|---|---|---|
| Clear, two Recordings | all 31 | none |
| Car camera, 7.6 hours | 94% of quiet pieces, 99% of the rest | 2% |
| Music, 44 minutes | 55% | 32% |

On 20 seconds of plain hiss (made for the test) it wrote nothing.

**B. Its own sureness** (the likelihood it gave each word it wrote; nearer
nought is surer). Its `generate` hands the scores back when asked with
`output_scores=True`; asking costs speed (about 85 times real time, down
from 150).

| Recording | Middle piece | Tenth lowest piece | Words in pieces under -0.5 |
|---|---|---|---|
| Clear, two Recordings | -0.04 and -0.08 | -0.06 and -0.12 | none |
| Car camera, 7.6 hours | -0.25 to -0.30 | -0.61 | 18% |
| Music, 44 minutes | -0.31 | -0.55 | 13% |

Sureness parts clear speech from music cleanly, so it could be the gauge of
poor sound that Cohere otherwise lacks. Neither count marks its loops: it is
as sure of a loop as of anything else, and on the long Recording 12 of 13
looping pieces agreed at half or more when cut differently.

**C. The model's own settings against repeating**, on the 15 pieces that
looped and on other pieces for the cost.

| Setting | Repeats of ten or more (19 before) | Same words on clear speech | Same words on other music pieces |
|---|---|---|---|
| No run of 8 words written twice (`no_repeat_ngram_size=8`) | 0 | 100% | 95% |
| A penalty on repeating of 1.15 (`repetition_penalty`) | 0 | 96% | 74% |

The first removes every loop at no cost seen on clear speech (3,294 words
in the looping pieces became 1,042). Two cautions: it would also alter a
person who truly says the same eight words twice inside one 35-second
stretch (a public sample played three times over came back four words
different), and nobody has listened to what it writes where the loop was.

**The sheet.** 23 places of 14 seconds from the two music Recordings (12 and
11), spread over quiet and other pieces and over how well the two readings
agreed, loops kept off; Qwen3-ASR's kept Transcript holds nothing at 21 of
them. For each the listener says whether the words came from someone there,
the radio or music, both, or nobody. It is a local page on the maintainer's
own machine. Its answers also score counts A and B.

**The sheet answered (2026-12-30, one listener).**

| The words came from | Places | About right | Partly right |
|---|---|---|---|
| The radio or music | 19 | 14 | 5 |
| Someone there | 0 | | |
| Nobody said them | 1 | | |
| Cannot tell | 3 | | |

- **It is not making the words up.** One place in 23 held words nobody
  said; in the ten places from the car camera's quiet pieces, none did (nine
  the radio or music, one cannot tell).
- **It is writing the radio.** Not one place held a person at the scene. So
  on these two Recordings the 25,000-odd words are a broadcast or songs
  written down well, and Qwen3-ASR's near-empty Transcript lost no person's
  words at these places. At 17 of the 21 places where the app holds nothing
  there were real words from the radio.
- **The gauges against the answers** (few places, so a lean and no more):

| Gauge | Flags the one made-up place | Flags "partly right" (5) | Flags "cannot tell" (3) | Flags "about right" (14) |
|---|---|---|---|---|
| Piece's sureness under -0.5 | yes | 3 | 2 | 1 |
| Two readings agree under half | no | 4 | 2 | 2 |

  The made-up words came back the same in both readings, so two readings
  alone would not have caught them; sureness did.
- **Limits.** 23 places, two Recordings, one listener, loops kept off, and
  the sheet put songs, broadcasts and police radio under one choice, so it
  cannot say how much of this is police radio that a case might want.

The question this leaves is a product one, not an accuracy one: whether a
Transcript should hold hours of the radio at all, and how a reader would
tell the radio from a person.

### Cohere as the writer, through the service's own steps (fifth run, 2026-12-30)

At the maintainer's word ("test Cohere as the writer"). 19 Sides, 506
minutes: three October Recordings, one with music, four hard, the whole
Interview in Spanish and English, four clear, and three calls with two
Sides. Each went through the service's own code with Cohere where Qwen3-ASR
stands: the 45-second pieces, the Doubtful words catch, `lines_of`, the
speakers, and for calls the app's mark for a line on both Sides. Cohere read
with `no_repeat_ngram_size=8` and gave its sureness. Not run: the diarizer
(the speaker turns the app already holds were used instead), the Second
reading, the Translation, and nothing was saved to the app.

| | Result |
|---|---|
| Loops | 13 Repeats of ten or more without the setting, none with it; the catch had nothing to do on any Side. |
| Cost of the setting | Pieces that had not looped kept 98 to 100% of their words (94% on the Recording with music). |
| Words | More than today in every group: clear +7%, October +9%, Spanish +10%, hard +20%, calls +21%, music 2.7 times. |
| Word times | Every word timed; none needed a made-up span. |
| Speed and card | With sureness, about 85 times real time; 4.4 GB at most. |

**Lines come out shorter and more numerous.** Cohere punctuates more, and
`lines_of` starts a line after every sentence end: 1.4 to 2.7 times as many
lines as today on speech, with a middle length of 3 to 7 words against 5 to
14. The line rule would need a change (join short sentences) before a
Transcript read well.

**Speakers.** On clear and October Recordings 83 to 98% of Cohere's words
fell inside a speaker turn the app holds, and speaker changes came out close
to today's (for example 284 against 311). On hard Recordings fewer did (28
to 69%), because today's turns have holes where Qwen3-ASR wrote nothing;
only a diarizer run can say what happens there.

**The poor-sound banner would mean something else.** Today three of these
Recordings carry the "Audio not clear" banner. With sureness (share of
words in pieces under -0.5), the one with music stands out at 13%; the two
hearings that carry the banner today score 0%, like clear speech. Cohere is
sure of what it reads there. Whether it is right there is for the sheet.

**Language.** On the Interview the word gauge gave 1,205 of 1,612 lines as
not English (75%), where today's Transcript has 705 of 1,038 (68%); piece
by piece it matched Qwen3-ASR as in the third run (55 of 59 Spanish pieces,
18 of 28 English).

**Calls with two Sides: the app's own mark takes far more.** Because Cohere
writes the leaked voice word for word, the same line often stands on both
Sides at the same moment, which is exactly what the app's mark looks for.

| Call | Pairs the mark takes, Cohere | Today | Lines still mostly on both Sides after the mark (about), Cohere | Today |
|---|---|---|---|---|
| A | 41 | 7 | 44 | 28 |
| B | 101 | 11 | 56 | 16 |
| C | 122 | 6 | 111 | 58 |

So a third of a call's lines would read once and be named "Side 1 and Side
2", which no longer says who spoke, and more lines than today would still
read twice. These calls leak badly for either reader; they need a rule that
gives a line to the Side where it is louder. Not built.

**Names.** October, no vocabulary given: 29 hits against Qwen3-ASR's 46.

**A blind sheet against today's Transcripts.** 34 places of 14 seconds,
drawn at random from the places where the two differ by more than a word in
ten (most do: nearly all on hard and music, 68% on clear), four of them where
Cohere had looped before the setting. A and B are today's Transcript and
Cohere as the writer, in an order that changes. Local page on the
maintainer's machine.

**The sheet answered (2026-12-30, one listener): Cohere closer in all 34.**

| Group | Places | Cohere as the writer closer | Today's Transcript closer |
|---|---|---|---|
| Clear | 5 | 5 | 0 |
| October | 7 | 7 | 0 |
| Hard | 6 | 6 | 0 |
| Music | 5 | 5 | 0 |
| Calls with two Sides | 5 | 5 | 0 |
| Spanish | 6 | 6 | 0 |

- No place was marked both about right, neither, or cannot tell. Cohere was
  reading A in 20 places and B in 14, and was chosen either way.
- "Words nobody said" was ticked for today's Transcript in two places and
  for Cohere in none.
- At the seven places where today's Transcript holds nothing, and at the 27
  where both wrote words, the answer was the same.
- The four places where Cohere had looped before the setting all went to
  Cohere: what it writes there now is closer than what the app holds.
- The two hearings that carry "Audio not clear" today had one place each,
  both to Cohere.
- **Limits.** One listener. Only places where the two differ by more than a
  word in ten. The two write differently (Cohere punctuates more), so a
  listener may come to tell them apart, though the choice asked for is
  closeness to the sound. With the first sheet that is 62 of 65 places.

### What this adds to Part 3

- **On the words, Cohere is the better reader of this office's sound** as far
  as 31 places and one listener can say, on clear sound as well as poor, and
  it leaves less out. That is the first evidence on the app's own Recordings
  that anything beats Qwen3-ASR, and it agrees with the public table in
  Part 2.
- **It is still not a drop-in replacement.** It loops over speech and needs a
  catch of its own (the app's catches, made for Qwen3-ASR's habits, caught
  three of its nine loops; see above); it takes no vocabulary,
  so names would have to be put right some other way; and it must be told
  not to reach for the internet at start.
- **As a second reader it is cheap** and does not wait on any of that: 5 GB
  of the card and seconds for an hour of sound, with a time on every word.
- **A swap now has five gaps to close, each measured above:** a catch for
  its loops; a gauge of poor sound, since it never leaves a word untimed;
  each piece's language; the other party's voice on calls with two Sides;
  and names. Its word times are not one of them.
- **Two of the five now have a candidate answer, counted and not built:** the
  setting against writing a run of eight words twice for the loops, and the
  model's own sureness for the gauge of poor sound.
- **A caution on the setting against loops (2026-12-30).** It forbids any
  run of eight word-parts from being written twice in one piece, so it can
  also touch a person who says the same thing twice, a repeated order for
  one. The few words that changed on pieces that had not looped (up to 2%,
  6% on music) may be exactly those. A build should read each piece plainly
  first and use the setting only where that reading looped. Not yet
  counted that way.
- **Not tried:** Whisper as a third reading, a language outside its
  fourteen, the diarizer and the Translation on Cohere's words run whole.
  The app's mark for a line that is the same as the other Side's was
  counted in the fifth run and does not cope.

## Not verified

- No test of any of these models on English 8 kHz telephone or jail calls, a
  low-bitrate MP3, real Spanish and English mixed in conversation, or speech
  under a radio in a room. Hume's result on music is on online video.
- Cohere Transcribe 2.0: its card memory; any independent test beyond the
  leaderboard; which language pairs its code-switching figure covers.
- Granite Speech 5.0 2B: whether it truly loads on transformers 4.57.6 (the
  card says 4.52.1 or later; its sister models ask for 5.8 and 5.16); its
  per-set, Spanish and keyword figures, which are in pictures.
- Whether vLLM, which several candidates use, reports usage unless switched
  off, and what each needs to start with no network: no card says. To be
  read before any vLLM candidate is built.
- The licence texts themselves: read as the cards state them, not opened.
- Figures the readers saw only in a search summary: Parakeet v3 dropping
  whole sentences by how it is cut; Whisper writing on 40.3% of non-speech
  inputs in another study; a Parakeet tuned on 8 kHz caller audio.
- The Spanish-only figures of a study of Iberian languages [I18], in a
  picture; its average over seven languages put Qwen3-ASR-1.7B (39.89) well
  behind Whisper large-v3 (19.34), but that average is ruled by languages
  some models do not support.
- Some model pages carry panels of text addressed to AI tools ("paste into
  your coding agent"), and the leaderboard's page asks tools to call it with
  a token. The readers ignored both and sent nothing.

## Sources

All read 2026-12-18.

The models:

- [M1] Voxtral: https://huggingface.co/mistralai/Voxtral-Mini-3B-2507 , https://huggingface.co/mistralai/Voxtral-Small-24B-2507 , https://docs.mistral.ai/models/voxtral-small-transcribe-3-0 , https://arxiv.org/html/2507.13264v1
- [M2] Qwen3-ASR: https://pypi.org/pypi/qwen-asr/json , https://github.com/QwenLM/Qwen3-ASR/issues , https://huggingface.co/Qwen/Qwen3-ASR-1.7B-hf , https://arxiv.org/html/2601.21337
- [M3] Cohere Transcribe: https://huggingface.co/CohereLabs/cohere-transcribe-2.0 , https://huggingface.co/CohereLabs/cohere-transcribe-2.0-vllm , https://huggingface.co/CohereLabs/cohere-transcribe-03-2026
- [M4] Granite Speech: https://huggingface.co/ibm-granite/granite-speech-5.0-2b , https://huggingface.co/ibm-granite/granite-speech-4.1-2b-plus , https://huggingface.co/blog/ibm-granite/granite-speech-5
- [M5] NVIDIA: https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3 , https://huggingface.co/nvidia/parakeet-tdt-0.6b-v2 , https://huggingface.co/nvidia/canary-1b-v2 , https://huggingface.co/nvidia/canary-qwen-2.5b , https://huggingface.co/nvidia/NVIDIA-Nemotron-3.5-Transcribe-30B-A4B
- [M6] Microsoft: https://huggingface.co/microsoft/Phi-4-multimodal-instruct , https://microsoft.ai/news/mai-transcribe-1-5more-accurate-context-aware-and-built-for-production/
- [M7] Whisper and its kin: https://huggingface.co/openai/whisper-large-v3-turbo , https://huggingface.co/distil-whisper/distil-large-v3.5 , https://huggingface.co/nyrahealth/CrisperWhisper , https://arxiv.org/abs/2505.12969
- [M8] MOSS and ishiki: https://huggingface.co/OpenMOSS-Team/MOSS-Transcribe-Diarize , https://huggingface.co/ishiki-labs/ishiki-asr-1.0
- [M9] Kyutai STT: https://huggingface.co/kyutai/stt-2.6b-en
- [M10] Others: https://huggingface.co/Revai/reverb-asr/blob/main/LICENSE , https://github.com/FireRedTeam/FireRedASR2S , https://github.com/FunAudioLLM/SenseVoice , https://github.com/DataoceanAI/Dolphin

The independent tests:

- [I1] Hugging Face Open ASR Leaderboard, version 1.19.1, updated 2026-12-15: https://huggingface.co/spaces/hf-audio/open_asr_leaderboard ; its paper: https://arxiv.org/html/2510.06961v4
- [I2] AIMultiple, updated 2026-12-09: https://aimultiple.com/speech-to-text
- [I3] Artificial Analysis: https://artificialanalysis.ai/speech-to-text
- [I4] Hume AI's leaderboard and paper: https://humeai-asr-leaderboard.hf.space/ , https://arxiv.org/html/2607.14846v1
- [I5] Body-worn camera traffic stops: https://arxiv.org/html/2612.14149
- [I6] Police radio, two cities (read as the PDF): https://arxiv.org/abs/2609.30469
- [I7] Police radio, the sister paper: https://arxiv.org/html/2610.26614v1
- [I8] Call-centre conversations: https://arxiv.org/html/2604.27543v1
- [I9] Telephone audio, Malay and English: https://arxiv.org/html/2611.16260v1
- [I10] Noise, echo and masking added: https://arxiv.org/html/2604.21276
- [I11] Classic noisy and far-field sets: https://arxiv.org/html/2605.19833
- [I12] A dictation company's study: https://arxiv.org/html/2611.16919
- [I13] Whisper on audio with no speech: https://arxiv.org/html/2609.32560
- [I14] Loops reported by users: https://github.com/austery/local-asr-service/issues/99 , https://github.com/sgl-project/sglang-omni/issues/2150
- [I15] Fourteen models on four hours: https://dev.to/denis_domino_39c139e9375b/i-tested-14-speech-to-text-models-on-the-same-4-hours-of-audio-open-data-2829
- [I16] Code-switching benchmark: https://arxiv.org/html/2609.35645
- [I17] Tuning Whisper on conversation in several languages: https://arxiv.org/html/2601.01461v3
- [I18] Iberian languages: https://arxiv.org/html/2609.36920v1

# Cohere as the writer of uploads: the eight checks of stage 0

Run on 2026-12-30 on the office's own server, beside the app, with no change
to the app. This note holds counts only: no word of any Recording, no title,
no name. It follows the five trial runs in
`docs/research/newer-free-recognisers.md` (Part 4) and answers the checks the
draft plan lists under stage 0.

Each check has a line saying whether it passed by the plan's own test. Four
of them also wanted a person's ear: one local page of four short sheets (66
places) was built for that. **It was not answered.** The maintainer decided
on the counts the same day to go with Cohere Transcribe, with a setting to
switch back to Qwen3-ASR, so where a section below says "the sheet decides",
the figure was set from the counts alone.

## What was read

- Every upload Qwen3-ASR wrote whose prepared audio is still held: 124
  Recordings, 142 Sides (18 calls with two Sides), 64.6 hours of sound.
  Eleven more were left out as copies of another (same length to the frame).
- Types as the app holds them: 38 jail calls, 13 body cameras, 2 hearings,
  1 interview, 1 other, 69 with no type. 123 Transcripts in English, 1 in
  Spanish. Five carry the Doubtful words banner today.
- Cohere Transcribe 2.0 (2 billion parameters, Apache 2.0), revision
  `e7a14c47621a0b2f905fe22e42f601ac0e218201`, Transformers 5.27.1, in a
  scratch container with no network on Transcribe's card. The audio was cut
  into pieces by the service's own `cut_points` (45 seconds at most), 5,235
  pieces in all.
- Audit rows written by the checks that ran inside the app's containers: 0.

## 0.1 Loops: passes

The rule tried: read each piece plainly; only when that reading holds a
Repeat written ten times or more, read that one piece again with the setting
against loops (`no_repeat_ngram_size=8`) and keep the second reading. No
catch runs behind it.

| | |
|---|---|
| Pieces read | 5,235 |
| Pieces read again | 37 (0.7%), on 17 of 142 Sides |
| Repeats of ten or more, plain reading | 47 |
| Repeats of ten or more, after | 0 |
| Pieces that failed | 0 |
| Words with no time | 0 |
| Words written | 384,903 (today's Transcripts: 326,813) |

- A piece that did not loop is never read twice, so its words are the plain
  reading's by construction. That was the plan's second test.
- 13 of the 37 pieces were on one Recording of over seven hours that carries
  the banner today.
- Smaller Repeats by the service's own rule (one word six times, two words
  four times, three to twelve words three times) are left on 48 Sides, 142 in
  all. Nobody has listened to whether those are loops or people repeating
  themselves. Today's catch would shorten them; without it they stay as
  written.

## 0.2 Lines: a rule is found by count; the ear has not chosen

**Found on the way: today's Transcripts hold no punctuation.** Of 32,479
stored lines, 10 hold a full stop or a question mark and 1 holds a comma.
Cohere writes both: 11 to 15 sentence ends in every hundred words. So the
service's rule "a new line after a sentence end" almost never fires today and
fires constantly on Cohere's words. That is why Cohere's lines came out so
short in the fifth run, and it means a Transcript by Cohere will read
differently: sentences, with punctuation.

Lines after the speakers' split, on clear speech (65 Sides), against today's
20,272 lines of 10.2 words on average:

| Rule | A new line after a sentence end... | Pause | Lines | Against today's | Words a line (mean) | Three words or fewer |
|---|---|---|---|---|---|---|
| today's Transcripts | (no punctuation to act on) | 0.7 s | 20,272 | 1.00 | 10.2 | 32% |
| A, today's rule | always | 0.7 s | 34,855 | 1.72 | 6.4 | 38% |
| B | once the line holds 8 words | 0.7 s | 26,883 | 1.33 | 8.3 | 28% |
| D | once the line holds 12 words | 0.7 s | 24,412 | 1.20 | 9.2 | 29% |
| E | once the line holds 8 words | 1.0 s | 24,660 | 1.22 | 9.1 | 25% |
| F | once the line holds 12 words | 1.0 s | 21,965 | 1.08 | 10.2 | 26% |

- Cohere writes about 8% more words on clear speech, so a rule that matched
  today's line length exactly would still give about 8% more lines.
- D and F are inside the plan's "about a fifth"; E is at its edge; A and B
  are outside it. No line runs past 22 seconds under any of them (today's
  longest is 40).
- On calls every rule gives more lines than today (1.26 to 2.08 times),
  because today's lines on calls are long (13.3 words on average). On poor
  audio the count is four to six times today's because Cohere writes four
  times the words there.
- The sheet shows six one-minute places written by rules A, D and E, blind.

## 0.3 The whole path: passes, with one exception

Twelve Sides (379 minutes: three clear, three hard, the mixed interview, two
of October's, one with music, both Sides of one call). A copy of the app's
own diarizer image was started under its own name with no network and the
model folder read-only, given each Side's prepared audio, and removed. The
app's own diarizer was not called.

- **Speakers.** Words that fall inside a speaker's span, Cohere's against
  today's, on the same fresh spans: at or above today's on 10 of 12 Sides
  (98% against 62%, 100% against 85%, 76% against 68% on the hard three; 95%
  to 100% elsewhere). Lower on the Side with music (50% against 64%: Cohere
  writes many more words there, over stretches where the diarizer hears no
  speaker) and on one Side of the call (95% against 97%).
- The service's own split and fill ran on Cohere's lines unchanged. Lines
  that took a neighbour's speaker: 0 to 46 on ten Sides, 110 on the hardest,
  170 on the Side with music.
- **English.** The mixed interview's lines as Cohere would hand them on
  (1,348 lines, 985 not in English) were put to the engine exactly as the
  app's Translation run asks (same prompt, windows, answer room and checks),
  for the first 8 of 38 windows, and nothing was saved. 194 lines asked, 194
  written in English at the first asking, none left, no answer cut short.
  The same number of windows of today's lines: 236 asked, 236 written.
- **Time.** Cohere reads at 111 times real time over the whole set (64 to 449
  by Side): about 32 seconds for an hour of sound. The diarizer took 0.5 to
  12 seconds a Side once warm. The English took 0.71 seconds a line (today's
  lines: 0.78); a whole run on this interview would be about 12 minutes
  against about 9 today, because Cohere's reading has 985 lines to write
  against 705.

Not covered: nobody has read the English, and the path was run in pieces by
hand, not through the service.

## 0.4 The banner: the table is ready; the figure is the maintainer's

"Unsure" here means a piece whose mean log-likelihood is under a line. The
table gives how many of the 113 Recordings with a hundred words or more would
be marked, and in brackets how many of those carry the banner today (5 do).

| A piece is unsure under | Share of the Recording's words in such pieces: 5% | 10% | 15% | 20% | 25% | 33% |
|---|---|---|---|---|---|---|
| -0.3 | 8 (3) | 2 (2) | 2 (2) | 2 (2) | 2 (2) | 2 (2) |
| -0.4 | 5 (2) | 2 (2) | 2 (2) | 2 (2) | 2 (2) | 0 |
| -0.5 | 3 (2) | 2 (2) | 1 (1) | 1 (1) | 0 | 0 |
| -0.6 | 3 (2) | 1 (1) | 0 | 0 | 0 | 0 |
| -0.8 | 0 | 0 | 0 | 0 | 0 | 0 |

- The model is sure of nearly everything: in nine Recordings of ten, at most
  2% of the words sit in a piece under -0.3. A Recording's mean is -0.10 in
  the middle and -0.33 at the lowest.
- Two Recordings stand apart at every line down to -0.5 and 10%, and both
  carry the banner today (14% and 21% of their words at -0.5).
- The other three with the banner today read as sure as any clear Recording
  (0% unsure, means -0.05 to -0.15). The earlier sheets found Cohere closer
  to the sound on such Recordings, so this may be right, but nobody has
  judged these three.
- A plain reading of the table: "a piece under -0.4, and a tenth of the words
  in such pieces" marks 2 Recordings; "-0.3 and a twentieth" marks 8.

## 0.5 Calls: passes by count; the sheet is to come

On a call with two Sides, a line of Cohere's whose words are also on the
other Side in the same seconds is kept on the louder Side and taken off the
quieter one. Loudness is the level of each Side's own channel over the line's
span. 18 calls, 4,307 lines by Cohere (rule B), 2,502 of them heard on both
Sides.

| | Lines a reader would meet twice |
|---|---|
| Today, after the app's mark | 631 of 2,661 lines |
| Cohere with no rule | 2,307 of 4,307 |
| Louder Side keeps it, by 1.5 dB or more | 96 |
| by 3 dB or more | 113 |
| by 6 dB or more | 208 |

- Under today's on all 18 calls at every margin.
- The two Sides differ by more than 12 dB on 1,971 of the 2,502 lines and by
  under 3 dB on only 58, so the level nearly always decides.
- The sheet has 16 such lines with each Side's sound, to say where the words
  were spoken.

## 0.6 Names: close by count only with the loose pass; the sheet decides

The pass: a word Cohere wrote that is rare across the office's Recordings,
four letters or more, and close in spelling to a word of the Recording's
Vocabulary (same first letter, length within two) is replaced by it.
"Loose" is a likeness of 0.75 or more, "strict" 0.85.

| | October's three Sides (19 terms) | All 40 Sides with a Vocabulary (311 terms) |
|---|---|---|
| Hits, today's Transcript | 46 | 195 |
| Hits, Cohere as written | 29 | 154 |
| Hits, Cohere after the strict pass | 29 | 157 |
| Hits, Cohere after the loose pass | 42 | 185 |
| Words the loose pass changes | 20 | 82 |
| of them where today's Transcript has that name at that moment | 13 | 29 |
| Words the strict pass changes | 1 | 16 |

- Only the loose pass gets near today's hits, and it changes 82 words, 53 of
  them where today's Transcript does not have the name. Those are either
  names today's Transcript also missed or wrong changes; the count cannot
  tell which.
- Of the 536 name words in today's Transcripts, Cohere has 365 at the same
  moment, 27 more have a near spelling there, and at 144 nothing near was
  written: no spelling pass can recover those.
- The office's own Vocabulary is empty; every term here is a Recording's or
  a Case's.
- The sheet has 24 of the changed words (October's 20 first) with the sound,
  to say what was said. The plan's test is no wrong change.

## 0.7 Language: 84% agreement with today's lines; nothing outside the fourteen to try

Each line's language is counted from its own small words (two or more hits
of Spanish or of English, and not a tie); a line that cannot say takes its
neighbour's.

- The mixed interview (151 minutes, 1,353 lines by Cohere): where today's
  Transcript has a line at that moment (1,187), the count agrees with its
  language on 998 (84%). It says Spanish where today's says English on 134,
  and English where today's says Spanish on 55. One line in five (261) had
  no small words of its own and took a neighbour's language.
- Today's language is Qwen3-ASR's own and is not the truth either (it calls
  two of these lines Malay). The sheet has 20 lines, 8 where the two
  disagree and 6 decided by a neighbour, to say which is right.
- On the 123 Recordings in English, the count calls 15 of 45,188 lines
  Spanish (0.03%).
- **Outside the fourteen: not tested.** The office holds no upload in any
  other language. The model's card lists Arabic, German, Greek, English,
  Spanish, French, Italian, Japanese, Korean, Dutch, Polish, Portuguese,
  Vietnamese and Chinese. Its vocabulary holds 183 two-letter marks, so the
  vocabulary cannot be used to tell which languages it knows; the app would
  carry the list of fourteen itself.

## 0.8 The image: three of four known; no image has been built

- **Packages.** Base image `pytorch/pytorch` by digest
  `sha256:eee11b3b3872a8c838e35ef48f08b2d5def2080902c7f666831310ca1a0ef2be`
  (Python 3.12.3, torch 2.11.0+cu128, torchaudio 2.11.0+cu128, numpy 2.4.3),
  12.1 GB. Thirty-two packages added, the ones that matter: transformers
  5.27.1, tokenizers 0.23.3, safetensors 0.8.0, huggingface_hub 2.8.0,
  accelerate 1.16.0, kernels 0.19.3, soundfile 0.14.0, soxr 1.2.0. The whole
  frozen list (106 lines) is kept with the trial on the server. An image for
  the app would be built on a smaller base and pinned by digest; that is
  stage 2's work.
- **Licence.** The model's card gives Apache 2.0 three times: in its front
  matter (`license: apache-2.0`), in its table, and in its terms line, which
  ends "This model is governed by an Apache 2.0 license." [S1] The download
  holds no separate licence file. Apache 2.0 allows use, change and passing
  on, with the notice kept.
- **No network.** Every run of the trial was started with
  `--network none` and the hub's offline switches, from files already on the
  disk. The model loads in under a second once its file is in the server's
  memory.
- **Memory.** The card holds 4,136 MiB once the model is loaded and 4,366 MiB
  at the most while reading (5,004 MiB reserved). Host memory at the most:
  6,595 MiB over the whole 64.6 hours. The model is 4.1 GB on disk
  (bfloat16). For comparison the recogniser's container is limited to 10 GB
  of host memory today and the Qwen3-ASR pair is 5.3 GB on disk.

Not yet in the container's real shape: these figures are from the scratch
container (root, 16 GB limit, a general base image), not from a built image
with the service's own user and seam.

## What the checks cost the server

One upstream image (pulled earlier at the maintainer's word) and the model
stay on the server until the maintainer says testing is over. The card held
48,199 MiB before and after each run; the trial added about 4.4 GB while
reading and 1.2 GB while the diarizer's copy was up. Reading everything took
36 minutes. The working files that held words were removed after the page of
sheets was fetched. Nothing was built, and no container of the app was
stopped, started or changed.

## Sources

- [S1] Cohere Labs, the model card of Cohere Transcribe 2 (licence, the
  fourteen languages, the 35-second split), read from the downloaded copy at
  the revision above: https://huggingface.co/CohereLabs/cohere-transcribe-2.0
- The service's own rules used unchanged: `whisperx-service/service/recognising.py`
  (`cut_points`, `words_of`, `repeats`, `split_at_speakers`, `fill_speakers`,
  `shared_in_order`).
- The Translation run's own steps: `app/core/translation.py` (`windows`,
  `window_input`, `answer_room`, `sort_answer`).

# Doubtful words: what Qwen3-ASR writes over music, and where the line was drawn

Written 2026-12-15 for the Doubtful words catch (Phase 1 chapter 7, built in
v1.279.0, service 0.10.0). Everything here was measured on one office's
server, by counts only. Nothing here is a word of a recording, and no line
of any Transcript was read to make it.

## What was reported

Several car cameras of one case had music playing in the car. Their
Transcripts read badly: the same phrase over and over, and words nobody
said.

## What the counts showed

All of those Transcripts were written by Qwen3-ASR (uploads are, from
v1.270.0). Two things stood out in them, and neither needs a line to be
read to be seen.

1. **Repeats.** A run of words written again and again with nothing
   between. The recogniser's decoder has no guard against this, and the
   container sets none (`whisperx-service/recogniser/server.py`).
2. **Words with no place in the sound.** The forced aligner gives a word it
   cannot place no length (start equal to end). On ordinary speech that is
   about one word in twelve (`docs/research/qwen3-asr.md`). On one 7.6-hour
   car camera it was 2,757 words of 2,977.

The October trial that chose Qwen3-ASR had no recording with music in it.

## The rules tried

A **Repeat** was counted inside each 45-second piece, on words lower-cased
and stripped of punctuation: a run of one word written six times or more, of
two words four times or more, of three to twelve words three times or more.

A piece was counted as **unclear** when it held at least ten words and at
least half of them had no length.

## The first draft touched too much

Applied to every Transcript Qwen3-ASR had written on that server (102 of
them, 209,598 words; the 139 Whisper wrote were passed over), the two rules
as first drafted touched 48 of the 102:

| How much of the Transcript the rules touched | Transcripts |
|---|---|
| none of it | 54 |
| under 1% | 22 |
| 1 to 5% | 6 |
| 5 to 20% | 10 |
| 20 to 50% | 4 |
| over 50% | 6 |

Ordinary 21-minute body cameras had 7 to 9 of their 17 pieces counted as
unclear. That is a rough recording, not a broken Transcript, and marking it
would have put a new mark on cases that have no trouble. The maintainer's
answer: the change must not be pervasive.

## The line

So the catch counts first and acts only on a job that is badly hit. The
count is the share of the job's words that are a Repeat's second and later
writings. The twelve highest shares among the 102:

| Share of the words that are repeats | Recording |
|---|---|
| 56% | a car camera with music, 7.6 hours |
| 53% | a car camera with music, 7.6 hours |
| 35% | a car camera with music, 0.7 hours |
| **the line: 25%** | |
| 15% | a 21-minute body camera |
| 10% | a 31-minute jail call |
| 10% | a 31-minute jail call |
| 3% | a 4.2-hour body camera |
| 1.4% and under | the other 95 |

There is a wide gap between 35% and 15%, and the line sits in it at a
quarter. On that day's Transcripts the catch would act on the three car
cameras and on nothing else.

**A second condition, added in the build: at least a hundred words of
repeats.** A share alone has a weakness the table cannot show, because the
office had no such recording that day: a clip of a few seconds in which
somebody really does say one thing six times over, a shouted order on a
body camera for one. There the repeats are real, they can be over a quarter
of so short a clip, and leaving them out would be wrong. So a job is badly
hit only when the repeats' later writings are over a quarter of its words
and at least a hundred words. The three car cameras had 1,680, 1,591 and
684, so the hundred changes nothing in the table. It is `BADLY_HIT_LEAST_WORDS`.

Unclear audio alone never makes a job badly hit: it is common on ordinary
recordings, as the first draft showed. It is marked only on a job the
Repeats have already put over the line.

## What the catch would do to those three

| Recording | Words | Left out as repeats | Kept and marked unclear | Kept, no mark |
|---|---|---|---|---|
| Car camera, 7.6 hours | 2,977 | 1,680 (56%) | 1,161 | 136 |
| Car camera, 7.6 hours | 2,990 | 1,591 (53%) | 1,252 | 147 |
| Car camera, 0.7 hours | 1,980 | 684 (35%) | 1,262 | 34 |

"Kept and marked unclear" is an estimate from what the app stores (a word
whose stored span is the 0.05 s the service gives a piled-up word with no
length). The service has the exact figure as it works, and from service
0.10.0 it reports it.

## What this does not do

It makes such a Transcript honest and short. It does not recover what
people said under the music. Two things that might were set aside for a
later trial and are not built: taking the music out of the audio before it
is recognised, and reading a marked piece a second time with Whisper.

## If the line ever looks wrong

It is a fixed figure (`BADLY_HIT_SHARE` in
`whisperx-service/service/recognising.py`), not a setting, so nobody lowers
it by accident. From service 0.10.0 every Qwen3-ASR job records its own
share (`settings_used.repeat_share`), whether or not the catch acted, so
the second table can be made again from the Provenance without reading a
line. Make it again before moving the line.

## The second line: a recording that is unclear and does not repeat (2026-12-17, v1.299.0)

**What was reported.** A staff upload with poor sound came back with a
transcript that "misses a lot", and the page showed nothing. The file was an
MP3 kept at 16 kbit/s. Its share of repeats was 2%, far under the quarter,
so the catch had left it alone, as it was built to. But the aligner had
given no length to 91% of its words, against an office middle of 14%.

**The counts** (read on the office's own server on 2026-12-17 from each
Run's `settings_used.words_unlengthed` and the number of words its lines
hold; no word, name or title was read). Of the 99 Qwen3-ASR Transcripts of
fifty words or more, by the share of words given no length:

| Share of the words with no length | Transcripts |
|---|---|
| under 10% | 17 |
| 10 to 20% | 54 |
| 20 to 30% | 16 |
| 30 to 50% | 4 |
| 50 to 70% | 4 |
| 70% and over | 4 |

The middle is 14%, three quarters sit under 22%, nine in ten under 40%, and
the highest is 97%. Three of the four at 70% and over are the car cameras
the catch already acted on.

| A line at | Transcripts at or over it | Of those, not already acted on |
|---|---|---|
| 30% | 12 | 9 |
| 40% | 10 | 7 |
| 50% | 8 | 5 |
| 60% | 5 | 2 |

**The line.** Half, on a Recording of at least a hundred words: the
maintainer's choice from the table. It is the same figure the service uses
for one piece, applied to the whole Recording, and it sits well clear of
the body of the office's recordings (nine in ten under 40%).

**Why the whole Recording and not each piece.** The first draft of
v1.279.0 marked any unclear piece and touched 48 of 102 Transcripts, which
is what "not pervasive" ruled out. A count for each piece also cannot be
made again from what is stored: the service spans the words it could not
place, so afterwards they look like their neighbours (an attempt to rebuild
it ran four times over the service's own figure). The figure for the whole
Run is exact, and is on every Qwen3-ASR Run since that recogniser arrived.

**Where it lives.** `NOT_CLEAR_SHARE` and `NOT_CLEAR_LEAST_WORDS` in
`app/core/doubt.py`: fixed figures, not settings. The app sums
`words_unlengthed` over a Transcript's Runs and sets it against the words in
its lines' own word lists, which a Correction does not change. Make the two
tables again before moving the line.

**What shows.** One banner at the head of the Transcript, and no mark on
any line (the maintainer's shape, after the marks were drawn). The marks of
v1.279.0 for unclear pieces left the page and the exports at the same time;
the Repeat's mark stayed.

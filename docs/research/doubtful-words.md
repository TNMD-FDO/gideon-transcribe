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

## The third line: repeats in one stretch of a long recording (2026-12-29, v1.319.0, service 0.12.0)

**What was reported.** Staff showed a transcript of a noisy, crowded scene
in which nine lines in a row, fourteen seconds of the recording, each held
one short phrase about fifteen times. The recording was 65 minutes long and
its share of repeats was 12.9%, under the quarter, so the catch had seen the
repeats and touched nothing, as it was built to. The same weakness was noted
on 2026-12-15 on a 72-minute recording at 3.4%: a long recording dilutes a
bad stretch.

**The count.** On 2026-12-29 every Qwen3-ASR Transcript on the office's
server was read by counts alone, through the app's shell: no name, title or
word was read out, and the audit log held the same number of rows before
and after. 135 Transcripts, 346,042 words; 48 held at least one Repeat and 4
had already been acted on. By recorded share: 126 under 1%, 4 at 1 to 5%,
none at 5 to 10%, 1 at 10 to 25%, 4 over 25%.

The Repeats written ten times or more, by their pace (the Repeat's words
over the seconds from its first word to its last):

| Words a second | Repeats | Words in them |
|---|---|---|
| under 4 | 4 | 595 |
| 4 to 6 | 5 | 296 |
| 6 to 10 | 0 | 0 |
| 10 or over | 7 | 943 |

There is an empty gap between 6 and 10. Speech runs at two to four words a
second; the Repeats at 10 or over cannot have been said.

**The rules tried.**

| Rule | Transcripts touched | Words left out |
|---|---|---|
| Ten times or more, at 6 words a second or faster | 4 | 943 |
| Six times or more, at 6 or faster | 7 | 1,153 |
| Ten times or more, at 4 or faster | 4 | 1,239 |

None of the 4 had been acted on before. They ran 31, 65, 31 and 249 minutes,
and lose 414, 345, 116 and 68 words.

**The line.** Ten times and six words a second, the maintainer's choice from
the tables ("Use ten times and six words a second, draw it"). They are
`FASTER_LEAST_TIMES` and `FASTER_WORDS_A_SECOND` in
`whisperx-service/service/recognising.py`: fixed figures, not settings. The
maintainer asked whether such figures should be settings in the Panel and
kept them fixed: a lowered figure takes real words out of a Transcript with
nothing on the page to show it, and an Admin has only this count to judge a
figure by.

**What it leaves, on purpose.** Four long Repeats at a speaking pace stay
word for word: one written 94 times over 138 seconds, one 32 times over 46
seconds, two written 12 times. Nobody can say from figures that they were
not said; only listening can. And the stuck stretch is shortened, not always
cleared: on the reported recording about half of its repeated words go,
because the recogniser's near-copies (the same words begun at another place)
are not a Repeat.

**How the count differs from the service.** The count was made from the
lines the app stores, over a whole Side at once, with the short spans the
service gives a word it could not place. The service works piece by piece on
the aligner's own times, so its figures will be close to these and not
identical. From service 0.12.0 every Qwen3-ASR Run records
`repeats_faster_than_speech`, so what the rule did can be read from the
Provenance. Make the first table again before moving either figure.

## The third line measured anew (2026-12-29, v1.319.1, service 0.12.1)

**What happened.** v1.319.0 built the rule above with the pace taken as the
count took it, from the first and last word times of each Repeat. The
maintainer upgraded, pressed Process again on the reported recording, and it
"looks the same". The Run's record said why in part: no Repeat taken out, the
share unchanged.

**Why.** Three looks on the office's server, by counts alone, the audit log
unchanged each time:

1. The server's own copy of the rule, run over the recording's stored words,
   did fire (345 words). So the code was right for the times that are stored.
2. The live Run works before those times exist, on what the aligner returns.
3. Three pieces of the recording were read again in the service's container,
   with the queue empty and nothing stored. The stuck piece held 49.5 seconds
   of audio. The recogniser wrote 728 words for it, from 26 different words;
   one run of five was written 137 times. The aligner gave 681 of the 728 no
   length, and the times it gave them ran from the piece's start to 200
   seconds later, two and a half minutes past its end. By those times the
   Repeat ran at 3.4 words a second.

So on exactly the pieces the rule is for, a word's time means nothing. The
table of paces above was made from such times and cannot be relied on: the
"slow" Repeats it shows (one written 94 times over 138 seconds) may be stuck
pieces too, since no piece holds 138 seconds.

**The measure now.** The pace is the piece's own: the words written for it
over the seconds of audio it holds, which nothing can get wrong. At six words
a second or more, on a piece of at least 20 seconds
(`FASTER_LEAST_SECONDS`, there because a burst of quick words can pass six a
second for a moment), every Repeat written ten times or more is kept once.
The reported piece stands at 14.7. The maintainer's two figures did not move.

**How far it reaches.** The count found 16 Repeats written ten times or more
in the 135 Transcripts, 1,834 words of 346,042. The rule can act on those at
most. Which of them sit in a piece written that fast cannot be told from a
stored Transcript, which does not say which piece a word came from. From
service 0.12.1 every Run records `repeats_ten_or_more` beside
`repeats_faster_than_speech`, so the two can be set against each other from
the Provenance once recordings are processed again.

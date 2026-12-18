# Second reading: where an upload loses its words, and the line for getting them back

Written 2026-12-18 for the Second reading (Phase 1 chapter 7, built in
v1.303.0, service 0.11.0). Everything here was measured on one office's
server, by counts only. Nothing here is a word of a recording, and no line
of any Transcript was read to make it. The one step that needed ears was
done by the office's own maintainer, on a sheet that never left the office's
machines; what is written here of it is the tally of their answers.

## The question

Staff reported recordings that came back with words missing: poor copies,
and recordings with music playing near by. The first idea was to clean the
sound before it is recognised. Before choosing a cleaner, the office looked
at where its words were going.

## Where the words go

The transcription service cuts an upload's audio into pieces of about 45
seconds and Qwen3-ASR reads each. The pieces of twelve recordings were
rebuilt from the prepared audio (the counts matched each Run's own record of
how many pieces it had), and each piece's words were set beside the seconds
of sound in it.

- On one recording of 17.6 minutes the sound was steady across 24 pieces,
  18 to 37 seconds of it in each, while the words written ran from 133 in a
  piece down to 9. Over the whole recording it had 2.3 words for each second
  of sound, against 3.2 to 4.6 on recordings that read well.
- Three copies of one 21.3-minute recording had stretches with no word at
  all. A 44-minute car camera with music had no word in its last 19 minutes.

So the loss is uneven inside one recording, piece by piece, with the sound
no different. That is not what poor sound alone would do.

## Reading the same pieces again

271 readings of pieces from those recordings were then made through the
service itself, as small jobs: by Qwen3-ASR again on the same piece, by
Qwen3-ASR on the piece cut in three, and by Whisper large-v3 on the piece.
219 readings by Qwen3-ASR took 124 seconds and 52 by Whisper took 29, about
0.6 seconds each.

- Qwen3-ASR given the same piece again writes the same count again. The
  loss is steady, not chance.
- Given the piece in three cuts it often writes far more, and Whisper agrees
  with the new words. Five places, as words at first, words in three cuts,
  words by Whisper, and words the cuts and Whisper share in order: 20, 42,
  72, 36; 15, 65, 59, 24; 69, 106, 100, 75; 0, 29, 34, 13; 5, 75, 51, 20.
- Most stretches with no word are wordless to every reading: there is sound
  and nobody speaking, or nothing either model can read.
- Over music only Qwen3-ASR in cuts wrote words (152 against 15 at first,
  and 3 by Whisper), and on two full pieces Whisper wrote none where
  Qwen3-ASR wrote about 160. Under music the two do not agree.
- On a clear piece the two models share 134 of 140 words. On the
  17.6-minute recording they share at most about six words in ten.

## How common a thin piece is

A **thin piece** was defined so that it can be found without reading
anything: a piece of 20 seconds or more, with 15 seconds or more of sound
above the recording's own background, and fewer words than seconds of that
sound. Sound is each 20 ms whose level is above the recording's quiet level
(the tenth part of its levels) by 6 dB or by two fifths of the way to its
loud level (the ninety-fifth), whichever is more. This is loudness, not
speech: music and engine noise count.

Across every Transcript Qwen3-ASR had written on the server: 106
Transcripts, 3,339 minutes, 4,459 pieces. 980 pieces were thin, 22%, in 67
Recordings; 586 of them were in four long recordings.

## The trial

All 980 thin pieces were read again in three cuts. Where the cuts wrote ten
words more than the Transcript held for the piece, the piece was also read
in two cuts and by Whisper large-v3. Nothing failed and nothing was lost.

- In 323 of the 980 the cuts wrote ten words more: 12,956 words against
  804. 239 of those were in Recordings the Doubtful words catch had acted
  on, and two long car cameras held 227.
- Whisper wrote under three words on 219 of the 323.
- The share of the cuts' words that Whisper has in the same order, in
  tenths from the bottom: 237, 16, 8, 10, 13, 4, 12, 8, 10, 5.
- Qwen3-ASR read in two cuts cannot stand in for Whisper: it agreed with
  its own three cuts on 29 places that Whisper refused.
- The 323 were in 38 Recordings, so 68 of the 106 would never have loaded
  Whisper.
- A clear recording drops speech too: one piece read 14 words at first, 114
  in three cuts and 123 by Whisper, 94 of them the same in order.

What each line would keep:

| Whisper has at least | Places | Recordings | Words added |
|---|---|---|---|
| 15% of the cuts' words | 78 | 35 | 2,683 |
| 25% | 69 | 35 | 2,478 |
| 40% | 52 | 31 | 1,997 |
| 50% | 39 | 25 | 1,486 |

## By ear

Counts cannot say whether the kept words are words somebody said. A sheet of
26 places was built on the server and opened only on the office's own
machines: for each, the sound of the piece and the two readings side by
side, unlabelled and in a shuffled order. The maintainer answered, for
each: is anybody speaking; which reading is closer; does either hold words
nobody said.

| Whisper's share of the cuts' words | Places | Speech heard | Second reading closer | Second reading holds words nobody said |
|---|---|---|---|---|
| a half or more | 8 | 8 | 8 | none in 7, a few in 1 |
| a quarter to a half | 8 | 8 | 8 | none in 4, a few in 2, many in 1, could not tell in 1 |
| a tenth to a quarter | 6 | 4 | 4 | none in 1, a few in 2, many in 2, could not tell in 1 |
| Whisper wrote nothing | 4 | 3 | 2 | none in 1, many in 2, could not tell in 1 |

In two of the eight places at a half or more, the first reading itself held
many words nobody said. Several of the places lower down were, by the
listener's notes, music too faint to make out.

## The line

A half. Asked, the maintainer said "A half to start is fine": it is where
the ear found the second reading closer every time and almost never
inventing. Between a quarter and a half the second reading was also the
closer every time, and invented more; that band is the place to look if the
line is ever moved, with a sheet like this one first.

## What was built from it

For a Run that asks (the Panel's switch, off as shipped): each thin piece is
read again in three cuts; where the cuts wrote ten words more, Whisper
large-v3 reads the piece once; where Whisper has half the cuts' words in
order, the cuts' words replace the piece's first reading. Every word stays
Qwen3-ASR's. The figures (20 seconds, 15 seconds, three cuts, ten words, a
half) are fixed in the service.

Two things differ between the trial and the build, and neither moves a
count. The trial made each reading a small job of its own; the build makes
the same readings inside the one job. And the trial counted a piece's first
words from the Transcript, after the Doubtful words catch; the build counts
them the same way, by running the catch's count before it decides.

## What this does not show

- It is one office's recordings: 106 Transcripts, and four long recordings
  hold most of the thin pieces.
- One listener, 26 places.
- The sound gauge cannot tell speech from music, so many thin pieces are
  music that no reading can turn into words. Those are read again and left
  as they were; the cost is time, not wrong words.
- Nothing here measures a cleaner. Whether cleaning the sound first would
  help the pieces that both models find unreadable was not tried.

## The card

With Qwen3-ASR and Whisper large-v3 both loaded, the app's containers held
14.6 to 15.9 GB of the card between them (the WhisperX container 4.9 GB,
the recogniser 7.9, the diarizer 1.3, the Fast lane's copy 0.6), inside
the 24 GB the app reserves. Until this build the two recognisers were never
loaded together; the box ledger was changed first.

## The card after the release: memory that stayed

After the upgrade to v1.303.0 one job was sent straight to the service with
the second reading on: the prepared audio of a five-minute recording the
trial had counted. It came back as the trial said it would (8 pieces, 5
thin, 2 checked, 2 recovered, 117 words added, 15 seconds in all), and the
WhisperX container then held 4,520 MiB of the card where about 500 was
expected: the model had been let go and its memory had not come back.

Six short runs in a throwaway process inside that container found why.

- The service's own way of letting go works: load, work, let go, and the
  card is back within 38 MiB of where it started.
- The real job does not: 3,844 MiB stayed. The job's own function for
  reading a piece with Whisper was still alive after it had returned.
- It does not add up. A second job in the same process left the same one
  function and 3,814 MiB.
- What kept it: whisperx 3.8.6 loads five of its parts (`alignment`, `asr`,
  `audio`, `diarize`, `log_utils`) the first time they are used, and
  something in what they import keeps the whole chain of functions that
  were running at that moment. The first function to load a Whisper model
  in a process is therefore kept, with the model it named.
- With the five parts loaded before any job (2.5 seconds, no memory on the
  card), the same job left 38 MiB and nothing alive, twice running.
- CTranslate2's own `unload_model` took a model that was still held from
  3,844 MiB to 68.

Both are in service 0.11.1. The fault is older than the second reading:
the same keeping will have happened to the first Whisper job of any model
process, so the service's letting go of Whisper before an upload may not
have freed the card since the pinned whisperx began loading its parts
late. That path was not measured.

## A fault found on the way

The trial's first cut in two left a sliver of a few milliseconds, which the
recogniser container answered with a fault. The service then could not mark
that job failed, because the reason it gave was missing from its own list,
and the job stayed "running" with every job behind it waiting until it was
deleted. No upload was waiting at the time. Both halves are mended in
service 0.11.0: the reason is in the list, a reason the line does not know
can no longer leave a job running, and a cut is never made within a second
of the end of a file.

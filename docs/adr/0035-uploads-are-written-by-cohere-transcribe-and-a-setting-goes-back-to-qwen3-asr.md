# 35. Uploads are written by Cohere Transcribe; a setting goes back to Qwen3-ASR, which leaves after a watch; Whisper stays for live recordings

Date: 2026-12-30. Status: accepted by the maintainer ("we are going with
cohere transcribe. We will have a toggle to switch back to qwen3-asr if
needed", 2026-12-30). **Built in v1.320.0** ("Build it", the same day). It changes ADR 0032, which fixed
Qwen3-ASR as the writer of every upload, and ADR 0025, which gave the
recogniser a container of its own. Specified in Phase 1 chapter 7, "Cohere
Transcribe writes uploads".

## Context

ADR 0032 fixed the recogniser because a choice with one right answer is a
way to be wrong. Qwen3-ASR was that answer in October 2026. Since then the
office has met its limits: it repeats itself over music (the Doubtful words
catch, v1.279.0 and v1.319.0), it stops writing on long pieces while people
go on speaking (Second reading, v1.303.0), and on poor sound it leaves much
out.

Cohere Transcribe 2.0 (Apache 2.0) was tried beside it on the office's own
server on 2026-12-29 and 30, by counts alone and by listening sheets that
stayed on the office's machines (`docs/research/newer-free-recognisers.md`,
Part 4, and `docs/research/cohere-as-the-writer-stage-0.md`):

- **The words.** On two blind sheets the listener judged Cohere's reading
  closer to the sound in 62 of 65 places: clear recordings, poor ones,
  music, calls with two Sides, and Spanish.
- **It leaves less out.** 18% more words than today over every upload the
  office holds, and four times as many on poor audio.
- **Loops.** It loops over speech, as Qwen3-ASR does over music. Over 64.6
  hours, 47 loops in the plain reading and none once the 37 looped pieces
  were read again with one decoding setting.
- **Word times.** It times every word itself, within 0.3 seconds of
  Qwen3-ASR's aligner for 81 to 97% of words. No second model is needed.
- **Cost.** 111 times real time; 4.4 GB of the card at most and 6.6 GB of
  host memory.
- **Over music.** On a third sheet, 19 of 23 places it had written over
  music were the radio's own words, one was made up, and three could not be
  told.
- **It punctuates.** Today's Transcripts hold almost no punctuation; Cohere
  writes sentences.

Four things made it a decision and not a swap of one name for another:

1. **Its stack is not the recogniser image's.** It needs Transformers
   5.27.1; `qwen-asr` pins 4.57.6.
2. **It lacks three things the pipeline leans on.** It takes no Vocabulary,
   it does not say which language it heard, and it never leaves a word
   untimed, which is half of the ground the "Audio not clear" banner stands
   on.
3. **It hears more than was wanted.** The other party on a call with two
   Sides, and the radio in a car.
4. **Its lines are not Qwen3-ASR's.** Today's line rule makes a line of
   every sentence it writes.

A page of four short sheets was made for the rules that follow from 2, 3
and 4. The maintainer decided without it: "Let's skip this, we are going
with cohere transcribe."

## Decision

- **An upload is written by Cohere Transcribe.**
- **A Panel setting can switch uploads back to Qwen3-ASR.** Recogniser for
  uploads, on Transcription defaults: Cohere Transcribe (as shipped) or
  Qwen3-ASR. It sets ADR 0032's rule aside for as long as both are
  installed. It takes a new key; the key retired in v1.270.0 may still hold
  "whisper" in an office's database.
- **A recording made in the app is written by Whisper**, as before.
- **The service keeps its shape.** It cuts the audio into pieces, sends each
  to the recogniser's container, builds the lines from the words, and
  diarizes. One result shape, whichever recogniser ran.
- **The loop setting runs only on a piece that looped.** Each piece is read
  plainly. Where that reading holds a Repeat written ten times or more, the
  piece is read again with the setting that forbids a run of eight
  word-parts from being written twice, and the second reading stands. Every
  other piece is word for word what the model first wrote.
- **The Doubtful words catch for Repeats is removed**: the maintainer's word
  of 2026-12-30, since it was made for Qwen3-ASR's loops ("Let's remove the
  rule as part of the build plan"). It never runs on a Run Cohere wrote. It
  leaves the service when Qwen3-ASR does; until then a Run Qwen3-ASR writes
  keeps it, or an office that switched back would have its loops on the page
  again. A Transcript made under the catch keeps its marks. Each Run reports
  how many Repeats of ten or more it held, as a count that acts on nothing.
- **A line may hold more than one sentence.** A sentence end starts a new
  line only once the line holds twelve words. Pause and caps as today.
- **"Audio not clear" rests on the model's own Sureness** where a Run was
  written by Cohere Transcribe: a twentieth or more of its words in pieces
  the model was unsure of, with at least a hundred words written. Fixed
  figures, not settings. The banner, its words and the rule of no marks on
  lines do not change. A Run written by Qwen3-ASR is judged as it is today.
- **On a call with two Sides, a line heard on both stays on the louder
  Side** when that Side is louder by 3 dB or more over the line's span.
  Otherwise it is treated as today.
- **Each line's language is the app's own count** of its small words, a
  neighbour's where it has none, since the model does not report one.
- **A language outside the model's fourteen goes to Whisper.**
- **Names: no spelling pass.** The Vocabulary does not reach Cohere. The
  release notes say so.
- **The radio is written as heard.** The banner says when the model was
  unsure; nothing tells the radio from a person.
- **Nothing stored is converted.** A Transcript keeps what wrote it, in its
  Provenance, on Details and in the notices.
- **Qwen3-ASR stays installed through a watch of four weeks**, then leaves
  at the maintainer's word: its image, its two models, its catch, the
  setting and, unless the watch shows a need, the Second reading. The images
  built here are five until then and four after.

## Decided on counts alone

The line rule, the 3 dB margin, the language count and the banner's figures
were not judged by ear: the sheets made for them were skipped. Each is a
figure in one place and can change in a small Release. The spelling pass was
left out for the same reason: the maintainer's test for it was a sheet
("Your 5 picks are fine", of which this was one). The counts behind each are
in the stage 0 note. They are the picks of the session that wrote this
record, shown to the maintainer in a table before it was written.

## Consequences

- **The upgrade is the switch.** An office that upgrades has its next upload
  written by Cohere, and fetches a 4.1 GB model first. The release notes say
  so in their first lines. The setting is the way back.
- **Transcripts get longer, and read as sentences.** More words on every
  kind of recording, with punctuation. A car camera with the radio on gains
  hours of radio. Summary, Chat, Case Chat and Search read those words like
  any others.
- **Names are a stated loss.** On the October recordings, 29 of the
  Vocabulary's names written against 46 today.
- **The banner marks different Recordings.** Of the five that carry it today
  on the office's server the new ground marks three, and five that do not
  carry it today gain it.
- **Smaller repeats stay.** A word written six times or a phrase three
  times is left as written.
- **Process again changes a Transcript's writer**, as it did when Qwen3-ASR
  took over from Whisper. The Provenance keeps both processings.
- **The Upload page's Spoken language list** is still Whisper's. Fourteen of
  its languages are Cohere's; the rest are Whisper's work.
- **Second reading does nothing for a Run Cohere wrote.**
- **Translation is unchanged in kind** (ADR 0026). There are more lines not
  in English to write, which lines those are is the app's own count, and the
  app's test for "the English is the engine's" names both writers.
- **A loop the setting does not end stays in the Transcript.** None was left
  in 64.6 hours. The Run's count is how the office would see one.
- **One more pinned stack** for as long as five images stand, with its
  research note. No token and no licence gate.
- **The card.** Less than today once Qwen3-ASR is gone. The box ledger says
  so before the server takes the image, and again when Qwen3-ASR leaves.
- **The clock re-read** (ADR 0023) stays Whisper's and runs on no Transcript
  Cohere wrote.

## Found in the writing, and what the build did

- **Under Automatic, nothing says which language was spoken.** Qwen3-ASR
  reported each piece's language. Cohere reports none, and two rules above
  need one: the fourteen, and each line's language. Where the Spoken
  language was chosen on the Upload page there is nothing to find. Where it
  is Automatic, the candidate is the service's own three-window detection,
  which is Whisper's and already runs for a recording made in the app. It
  was not measured in the trial; the build proves it or says what it used
  instead, before the Release. **The build used it** (v1.320.0): the
  service loads Whisper, reads the three windows, lets Whisper go and then
  reads the pieces. **It did not prove it before the Release:** the image's
  first build is the upgrade itself, so the time and the card use of that
  step are read in the gate by hand afterwards, and the box ledger says so.
  A language found outside the fourteen is written by Whisper in the
  language spoken.
- **Where a Side's level is measured:** by the service, which reports one
  figure for every tenth of a second with each Run when the app asks
  (`side_levels`); the app applies the rule when it holds both Sides.
- **The image** is `gideon-transcribe-cohere`, the Compose service
  `cohere`; its base and pins are `docs/research/cohere-transcribe-image.md`.
- **The pieces stay at about 45 seconds** for this Release, at the
  maintainer's question: every count was made on them.
- **The small-words count tells Spanish from English and nothing else.**
  Those are the two languages the office's uploads hold. An upload in
  another of the fourteen carries its one language on every line. An upload
  that mixes two languages other than those is not told apart line by line.

## Amended 2026-12-30 (v1.320.1)

The first upload left on Automatic after v1.320.0 was written by Whisper in
a language it was not in. The cause was this record's own choice under
"Found in the writing": Whisper's three-window check, run before Cohere
wrote, took a noisy recording for another language. Four things change, at
the maintainer's word, and Phase 1 chapter 7 carries them in full.

- **Nothing listens to an upload before the model that writes it.** The
  three-window check is gone for an upload, and with it the hand-over to
  Whisper for a language found outside the fourteen.
- **The language is asked when Translate to English is ticked, and only
  then.** A box in front of the page: Spanish, Another language (the twelve
  others Cohere knows), or Not sure. It opens on Spanish. A plain transcript
  asks nothing; the Spoken language list leaves the Upload page.
- **Not sure is Qwen3-ASR's**, whatever the row holds, exactly as every
  upload was before v1.320.0: it says which language each piece is in, which
  is what the English is written from.
- **Qwen3-ASR stays.** The plan for it to leave after a four-week watch is
  withdrawn, and so the row Recogniser for uploads, the Doubtful words catch
  and the Second reading stay too. Second reading is open again in the Panel
  and applies to the uploads Qwen3-ASR writes.

Why this and not the alternatives talked through the same day:

- **Every upload with the tick to Qwen3-ASR** (the maintainer's first
  rule). It gives up Cohere's better words on the Spanish recordings that
  are most of what the office translates.
- **Cohere's own choice of language, with none told.** It writes well with
  none told, but it does not say what it chose, so no line can be marked as
  needing English.
- **A language detector of our own before Cohere.** That is what failed.
- **Asking the language of every upload.** Most uploads are English and
  need no question.

What it costs: one more model on the card for good; a recording in a
language outside the fourteen, uploaded without the tick, is written badly
with nothing saying why (the guides say to tick Translate to English and
choose Not sure); and one thing is not measured, what Cohere writes when
told Spanish for a recording that also holds English. The box tells staff
such a conversation reads in English throughout, which rests on it. The
build keeps the small-words count under Spanish so that English lines stay
marked English.

The maintainer's words, in order: "go with the automatic detection or for
better results choose the language to translate from. Since most will be
spanish to english, we could make that it's own option as well which would
use cohere"; "when translate is ticked, let's make it a clean and intuitive,
pop up selector. And give a disclaimer that selecting the language gves the
best results"; "they need to know that mixed language conversations will be
in all english"; "Build as drawn". The drawing is
`docs/spec/mockups/phase-1-translate-from.html`.

## Considered and not chosen

- **Leave Qwen3-ASR as the writer and mend it further.** Two mends are built
  already. The sheets say its words are further from the sound on clear
  recordings too, which no mend reaches.
- **Ship the setting at Qwen3-ASR and switch by hand later.** The first
  draft. The maintainer chose Cohere as the writer with the setting as the
  way back.
- **Both models on every upload.** Twice the time and both on the card, and
  two readings to reconcile on every line.
- **The recogniser as a Panel choice for good.** ADR 0032's reason stands;
  the choice is back only while both are installed.
- **Keeping the catch as a net under Cohere.** It was drawn from Qwen3-ASR's
  habits and caught three of Cohere's nine loops when tried.
- **The loop setting on every piece.** Simpler, and it changed up to 2% of
  words on pieces that had not looped.
- **A loose spelling pass for names.** 42 hits against 29, at 82 changed
  words of which 53 are where today's Transcript has no such name. Not
  judged, so not shipped.

## Not known

- What the model writes for a language outside its fourteen. The office
  holds no such upload.
- Whether the five figures decided on counts are right to the ear.
- The stack as a built image with the service's own user and seam.
- A second listener. All 65 places were judged by one.

## Sources

- ADR 0023, ADR 0025, ADR 0026, ADR 0032; Phase 1 chapter 7.
- `docs/research/newer-free-recognisers.md`, Part 4 (five runs and three
  listening sheets).
- `docs/research/cohere-as-the-writer-stage-0.md` (the eight checks).
- `docs/research/doubtful-words.md`, `docs/research/second-reading.md`.
- The drawing `docs/spec/mockups/phase-1-cohere-as-the-writer.html`.
- The maintainer's words of 2026-12-30, in order: "Your 5 picks are fine";
  "let's put back the selector in the admin panel for now"; "Let's remove
  the rule as part of the build plan"; "Let's skip this, we are going with
  cohere transcribe. We will have a toggle to switch back to qwen3-asr if
  needed"; and, of this record and its chapter, "Write and draw".

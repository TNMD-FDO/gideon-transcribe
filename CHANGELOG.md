# Changelog

Every Release has a section here, newest first, and a Release's notes on
GitHub are its section of this file. Two lines open every section, before
anything else:

```
Models: unchanged
Database: unchanged
```

`Models: changed` means `./transcribe upgrade` has to fetch models again, and
`Database: migrates` means the database changes when the app starts. The
upgrade command reads both lines out before it does anything.

This project follows [Semantic Versioning](https://semver.org): a tag is
`vMAJOR.MINOR.PATCH`, and a Release is the only thing an installer ever
installs or upgrades to.

## v1.320.4, 2026-12-31

```
Models: unchanged
Database: migrates
```

With Translate to English and a language chosen, every line is now sent to
be put into English. Before, a line that switched language part way could
keep its Spanish.

- **What happened.** After v1.320.3 the same Recording still showed some
  Spanish. Read by counts alone: 21 of its lines were labelled English but
  held some Spanish. The app decides each line's label by counting small
  words, and a line labelled English was never sent for English. So when a
  speaker changed language inside one line, the Spanish part stayed.
- **What changes.** When Translate to English is ticked and a language is
  chosen in the box, every line is sent, each under the language chosen.
  This is how every other language in the box already worked; Spanish was
  the odd one out. A line already in English comes back as it was and is
  kept at the first answer.
- **How it was checked first.** A dry run on the office's server, writing
  nothing: of 186 lines labelled English, all 157 that were plainly English
  came back unchanged, and 8 mixed lines came back with their Spanish put
  into English.
- **Recordings translated before this Release.** As the database migrates,
  one run is queued for every such Recording. Nobody has to press anything.
  Its English lines read "English to follow" until the run has done them.
- **What you will see.** No new words on any page. A translation takes
  longer, about a quarter longer on the Recording measured, because more
  lines are asked for.
- **What does not change.** An upload sent with "Not sure" is written by
  Qwen3-ASR, which hears each stretch's language itself, and goes as
  before. A recording made in the app (Record now) is written and
  translated by Whisper in one step and is not touched by this. Each
  line's label on the page stays as it was.
- **Not proven.** This rests on one Recording and one pair of languages,
  and nobody has read the 8 changed lines to judge them. If the language
  model ever reworded a line that was already in English, the page would
  show its wording; the words as spoken are still kept under "As spoken".

## v1.320.3, 2026-12-31

```
Models: unchanged
Database: migrates
```

A translated Recording could keep lines in the language spoken while its
page said every line was written. Such lines are now asked for again, and
Recordings translated before this Release are put right by themselves.

- **What happened.** On the office's server a long Recording was sent with
  Translate to English. The language model handed one batch of 24 lines
  back with 23 of them still in the language spoken. The app only checked
  that an English was not empty and not far too long, so it took those
  lines as English and said all of them were written. Asked the same way
  again, the model did the same; asked for eight lines at a time, it wrote
  them. All of this was read by counts alone.
- **What changes.** An English that is the same as the words as spoken, on
  a line of three words or more, counts as the line handed back and not as
  a translation. The run asks for it again with the lines left over, eight
  at a time, and then by itself. Both smaller asks were already part of
  every run. Only a line that comes back the same when asked for by itself
  is taken as it comes: that is what a line of names, or a line already in
  English, does.
- **Recordings translated before this Release.** As the database migrates,
  one run is queued for every Recording whose English holds lines handed
  back. Nobody has to press anything: such a Recording reads "English to
  follow", then its percentage, then "English ready", as on any run. If the
  language model is away, the run waits for it as any run does.
- **What you will see.** No new words on any page. While a run works, a
  line handed back does not count as written, so the percentage holds a
  little lower and moves again as the smaller asks land.
- **What does not change.** The first ask is still thirty lines at a time.
  A line of one or two words (a name, "ok", a figure) is taken as it comes.
  Lines said in English are not sent. The limit of 40 on lines asked for
  one at a time still holds for lines left for any other reason.
- **The cost.** A line handed back is asked for up to three times. On a
  Recording where many lines are already in English but carry another
  language's label, the run takes longer than before.
- **For the audit log.** A translation's row now also counts the answers
  handed back, the lines taken as they came when asked for alone, and the
  lines a run queued by this upgrade opened again. Counts only, as before.
- **Not known.** Why the language model hands a batch back. This Release
  catches it and asks again; it does not stop it happening.

## v1.320.2, 2026-12-30

```
Models: unchanged
Database: unchanged
```

A Recording deleted while the assistant was still at work on it left two
errors in the log. Nothing was stuck and nothing was left behind; the work
now simply stops.

- **What happened.** On the office's server a Recording was deleted while
  its video was being enriched with vision and its lines were being
  translated. Both pieces of work then tried to save to a transcript that
  had gone with the Recording. Each ended as a failed task, with error
  traces in the assistant worker's log. No page showed it, because the
  Recording was gone.
- **What changes.** When the thing a piece of the assistant's work was
  writing for has been deleted, the work stops with one plain line in the
  log and no error. This holds for every writer that shares the same last
  resort: summaries, chat answers, speaker checks, comparisons, the
  translation and the vision.
- **What does not change.** A piece of work that breaks while its Recording
  is still there fails as loudly as before, and is marked failed on its
  page. When the app cannot tell whether the row is still there, it takes
  it that it is, so a real error is never hidden.
- **Not covered.** A picture description asked for by itself from a
  transcript's page (not as part of enriching a whole video) can still end
  in an error if its Recording is deleted in the same moment.

## v1.320.1, 2026-12-30

```
Models: unchanged
Database: unchanged
```

Translate to English now asks what language the recording is in, and a
fault of v1.320.0 is mended: an upload could be written by the wrong model
in the wrong language.

- **The fault.** In v1.320.0 an upload that named no language was listened
  to by Whisper first, to find one, before Cohere Transcribe wrote it. On a
  noisy recording Whisper found a language the recording was not in and
  wrote the transcript itself. That step is gone: nothing listens to an
  upload before the model that writes it.
- **A plain transcript asks nothing about language.** The Spoken language
  list has left More options on the Upload page and Bulk transcription.
- **Ticking Translate to English opens a box**: "What language is the
  recording in?" with "Choosing the language gives the best results."
  Spanish is chosen already. The other choices are Another language (Arabic,
  Chinese, Dutch, French, German, Greek, Italian, Japanese, Korean, Polish,
  Portuguese or Vietnamese) and Not sure. The box says that a conversation
  partly in English will read in English throughout. A line under the tick
  then says what was chosen, with Change.
- **Who writes it.** Spanish, or a language of the list, is written by
  Cohere Transcribe, told that language. Not sure is written by Qwen3-ASR,
  exactly as every upload was before v1.320.0, because it can say which
  language it heard. This is so whichever model the Panel's Recogniser for
  uploads holds.
- **Qwen3-ASR stays.** v1.320.0 said it would leave after a watch. It now
  has work of its own, so it stays, and so do the row Recogniser for
  uploads and Second reading, which is open again in the Panel and applies
  to the uploads Qwen3-ASR writes.
- **The Status page** has one more row while the Panel's row holds Cohere
  Transcribe, "Uploads, language not chosen", saying whether Qwen3-ASR
  answers.
- **Known limit.** A recording in a language that is neither English nor
  one of the list, uploaded without the tick, may be written badly. Tick
  Translate to English and choose Not sure for such a recording.
- **Not measured.** What Cohere Transcribe writes when told Spanish for a
  recording that also holds English. English lines are still told apart
  and left as spoken.
- The transcription service is 0.13.1. Nothing already transcribed changes;
  Process again uses a recording's own tick and language.

## v1.320.0, 2026-12-30

```
Models: changed
Database: unchanged
```

From this version every upload is written by a different model, Cohere
Transcribe. The upgrade fetches it first (4.1 GB) and stops with nothing
changed if it cannot. To go back, set Recogniser for uploads to Qwen3-ASR
in the Panel, on Transcription defaults. Names from a Vocabulary are not
used for uploads while Cohere Transcribe writes them.

- **Why.** On the office's own recordings, Cohere Transcribe 2.0 was judged
  closer to the sound than Qwen3-ASR in 62 of 65 places listened to: clear
  recordings, poor ones, music, calls with two sides, and Spanish. It
  wrote about a fifth more words, and it times every word itself.
- **The upgrade is the switch.** An office that upgrades and touches
  nothing has its next upload written by Cohere Transcribe. Nothing already
  transcribed changes; Process again uses the model chosen now. Recordings
  made in the app are still Whisper's.
- **The way back.** Transcription defaults has a new row, Recogniser for
  uploads: Cohere Transcribe or Qwen3-ASR. It takes hold from the next
  upload, with no restart. Qwen3-ASR stays installed until the office has
  watched real uploads and says it can go.
- **Vocabulary.** The model takes no list of names. The Vocabulary boxes
  stay and say so; what people type is kept and is used again if the row
  is set back. The Office Vocabulary still helps recordings made in the
  app.
- **Nothing is tidied.** The Repeats that Doubtful words caught were
  Qwen3-ASR's. A transcript Cohere Transcribe wrote has no line kept once,
  left out or marked. A stretch that does loop is read once more with a
  setting that stops the loop, and that reading stands.
- **Audio not clear.** The same banner, with one ground: a twentieth or
  more of the words, on at least a hundred, sit in stretches the model was
  unsure of. Details says how many. The two figures are fixed and were set
  from counts alone, so the banner will stand on somewhat different
  recordings than before.
- **Second reading** is used only under Qwen3-ASR. Its switch is greyed,
  with the reason, while Cohere Transcribe writes uploads; its value is
  kept.
- **Calls with two sides.** The model also writes the other party's voice
  where it leaks across. Where a line was written on both sides and one
  side was louder by 3 dB or more, the line is shown on that side only.
  Both copies are kept, and the head of the transcript says how many. An
  export does not say how many yet.
- **Languages.** The model knows fourteen. A recording in any other is
  written by Whisper, and its Details say so. Under Automatic the service
  finds the language with Whisper's detection first, then lets Whisper go.
- **Translation** works as before: the transcript lands in the language
  spoken and the AI assistant's engine writes the English line by line.
- **The radio.** The model does not tell a radio from a person. A car
  camera with the radio on gains the radio's words, written as heard.
- **For the Operator.** A fifth image is built (`cohere`), which takes some
  minutes the first time. The upgrade now fetches models before it
  replaces anything, so a server that cannot reach huggingface.co is left
  running as it was. If the Status page says the Uploads model is not
  answering: `./transcribe logs cohere`.
- **Not proved before this Release.** The new image was first built by the
  upgrade itself, and the time Whisper's detection adds to an upload left
  on Automatic was not measured. Both are checked by hand on the office's
  server after the upgrade.

The transcription service is 0.13.0. Phase 1 chapter 7, "Cohere Transcribe
writes uploads"; ADR 0035.

## v1.319.1, 2026-12-29

```
Models: unchanged
Database: unchanged
```

A fault mended: v1.319.0's tidying of a stuck stretch did nothing.

- **What was wrong.** v1.319.0 judged how fast a repeat was written from
  the times on its words. On a stuck stretch those times mean nothing:
  the recogniser cannot place the words, and spreads them minutes past
  the stretch. So a phrase written 137 times in 49 seconds measured as
  slow speech and was left alone. A recording processed again under
  v1.319.0 came back the same.
- **What changed.** The pace is now measured the one way that cannot be
  wrong: the words written for a stretch of about 45 seconds, against
  the seconds of sound in it. Where that is six words a second or more,
  a repeat written ten times or more is kept once, with the mark and the
  banner as before. The two figures have not moved.
- **What is left alone.** A repeat in a stretch written at a speaking
  pace, a repeat written fewer than ten times, and any stretch shorter
  than 20 seconds.
- **Transcripts already made do not change.** Press **Process again**,
  including on a recording processed again under v1.319.0.
- **Each run now records** how many long repeats it held, so a run where
  nothing was tidied says whether there was anything to judge.
- **The transcription service is 0.12.1.** The upgrade rebuilds its image
  for its own code; no model is fetched.

## v1.319.0, 2026-12-29

```
Models: unchanged
Database: unchanged
```

Repeats in one stretch. A long recording with one stuck stretch no longer
keeps line after line of the same few words.

- **What was wrong.** Over noise the recogniser can get stuck and write a
  few words dozens of times. The app tidied that only where over a quarter
  of the whole recording was repeats. A long recording with one bad
  stretch is far under a quarter, so nothing was done: staff found nine
  lines in a row, each holding one phrase about fifteen times.
- **What changed.** On any uploaded recording, a run of words written ten
  times or more, at six words a second or faster, is kept once. Nobody
  speaks that fast for that long, so it is the recogniser stuck and not a
  person talking. The line carries the mark the app already had,
  "repeated 55 times, shown once", and the banner at the top of the
  transcript says in how many places.
- **What is left alone.** A repeat at a speaking pace stays word for word,
  however many times it was written: only listening can say what it is.
  A recording with no such fast repeat is exactly as before.
- **It shortens the stretch and does not always clear it.** A line or two
  of nearly the same words can stay beside the mark. Listen there.
- **No new words on any page and no new setting.** The two figures are
  fixed, like the quarter, so nobody lowers them by accident and takes
  real words out of a transcript.
- **Transcripts already made do not change.** Press **Process again** on a
  recording to have it tidied. In the office that drew the line, 4 of 135
  transcripts are affected.
- **The transcription service is 0.12.0.** The upgrade rebuilds its image
  for its own code; no model is fetched.

## v1.318.0, 2026-12-28

```
Models: unchanged
Database: migrates
```

Every name teaches a voice. Where an office remembers voices across a case,
naming a speaker now teaches that person's voice print on every type of
recording, and the app catches up by itself with everyone already named.

- **What was wrong.** One setting, **Voices help the check**, decided two
  things: where the Speaker check uses the voice, and where a name may
  teach a voice print. So on a body camera recording, an interview, or a
  recording with no type, a named person read "no print yet" for good.
- **What changed.** In a case, with **Remember voices across a case** on,
  every line under a name a person gave or accepted teaches that person's
  print, whatever the recording's type. **Voices help the check** now
  decides only where the Speaker check uses the voice for its own
  proposals, as before.
- **The speakers nobody has named.** The app listens once to the whole of
  each recording in a case, so the list that asks who a speaker is can put
  the case's people in order of how alike they sound on every type, and
  "Sounds like" can be offered on every type. Nothing is named by the
  voice alone: it offers, and a person says yes or no.
- **The catch-up.** After this upgrade, and whenever the switch is turned
  on, the app listens to the people already named in every case, one
  recording at a time and only while the queue is empty. Nobody presses
  anything. A large office can expect it to take some hours of quiet time.
- **On the case's Speakers tab** a card says where the person stands:
  "no print yet · listening to their lines on 2 recordings", "listening on
  1 more" beside a print still growing, or "no print yet · too little
  clear voice so far". While the case is caught up, one line says how far
  it has come: "2 of 5 recordings done. There is nothing for you to do."
- **On a recording's page**, after a name: "The app is listening to Dana
  Reyes's 14 lines here, to learn their voice.", then "Dana Reyes's voice
  print now comes from 2 recordings."
- **In the Panel**, Remember voices across a case no longer says it works
  only on the listed types, and says what turning it on now starts. No
  setting is added or removed.
- **The audit log** gains "Voices caught up" for each case, counts only.
  Voice prints are still never logged, never exported, and never leave
  their case unless a person is kept for a unit.
- **A wrong name teaches a wrong voice** until somebody corrects the
  lines, when the voice is learnt again from the lines that remain. It
  stays inside its case unless the person is kept for a unit.
- The database gains two fields and moves nothing. The models are the
  ones already on the server; the voice model is asked more often, on the
  card and at the peak it already uses.

## v1.317.0, 2026-12-28

```
Models: unchanged
Database: unchanged
```

An Admin can make and change a multiview in any case, not only in a case
that is theirs or shared with them.

- On a case's Clips tab, under Multiviews, an Admin now sees **New
  multiview**, and on a multiview's own page every control the people on
  the case have: adding and taking out videos, Earlier and Later, Clip and
  Make an incident. Before, an Admin could only play one or delete it, and
  the page did not say why.
- Opening a multiview in somebody else's case now writes the "admin access"
  line in the audit log, as opening the case does. It was missing.
- An Admin's work in somebody else's case still does not restart that
  case's retention clock.

Nothing changes for anybody else. Compilations, sets, and changing a clip
already made stay with the people on the case.

## v1.316.0, 2026-12-28

```
Models: unchanged
Database: unchanged
```

Four settings on the Vision page of the Panel have new names, and so has
the heading over them. Drawn first on the app's own page
(`docs/spec/mockups/phase-1-panel-vision-renames.html`).

| Was | Is now |
|---|---|
| The record (the heading) | How a video is divided |
| Picture record: longest span | Longest stretch per description |
| Picture record: shortest span | Shortest stretch per description |
| Picture record: most descriptions | Most descriptions per video |
| Picture record: frames per description | Frames per description |

The help under each already said "description" and "stretch"; the names
now use the same words. They were the last place the page said "Picture
record", after the switch of that name left it in v1.315.0.

Nothing else changes: the help, the values your office has set, the
defaults and the ranges are as they were, and the app does the same with
them. The new names also show in the "On this page" list and in the audit
log for changes made from now on; an audit line already written keeps the
name the setting had that day.

## v1.315.0, 2026-12-28

```
Models: unchanged
Database: migrates
```

Five small tidies to the Panel: the loose ends left by the Admin Panel
review of 14 December. Each was drawn first on the app's own page
(`docs/spec/mockups/phase-1-panel-five-tidies.html`).

**Four settings that did nothing are gone from their pages.** On
Transcription defaults: Diarization ticked by default, "Translate to
English" ticked by default, and Preprocessing profile. On AI assistant:
Speaker suggestion method, a list with one choice. The app never read any
of them. Nothing works differently: on the Upload page the two ticks start
unticked and every recording gets the Standard audio clean-up, as before.
The Upload page now reads "Audio clean-up: Standard" where it read
"Standard (set by IT)".

**One master switch for Vision, not two.** Until now two switches both had
to be On for any video to be enriched: Vision, and Picture record for
summaries further down the page. The second is folded into the first and is
gone. An office that had it Off is moved to Vision runs "asked" at the
upgrade, so nothing starts enriching by surprise: nothing is enriched until
an Admin allows it, and descriptions already made stay.

**Starter questions: all three lists.** The Templates page now edits the
incident chat's starter questions with the other two. Each list says in one
line where it is offered, and the incident chat's has Reset to default,
since it alone ships with questions.

**Compare with the report is greyed while Chat is off.** It only works
while Chat is on, yet the Documents page showed it open and On. It now
reads "Greyed while Chat is off; the value is kept." And on every settings
page a row under a greyed switch is greyed with it: with Documents off, the
five rows under Compare with the report used to stay open.

**"Fixed rules, not settings" says users.** Three of its lines said
"person" where the rest of the Panel says "user". Two lines join it for the
Upload page's ticks and the audio clean-up, so nobody looks for the
settings that left.

**The database** takes one small step (0138): it reads one stored setting
and, only where Picture record for summaries had been turned Off, sets
Vision runs to "asked". What was stored for the five settings that left is
kept, untouched and unread.

## v1.314.0, 2026-12-27

```
Models: unchanged
Database: migrates
```

Other programs in the office can now send the app a short sound file and
get its words back as text. This is the transcription endpoint, and it is
**Off until an Admin turns it on**. Nothing changes for staff, and nothing
starts by itself at the upgrade.

- **A new page of the Admin Panel, Endpoints**, in the menu after Users.
  Only Admins see it. It holds the one switch, the address to give a
  program, the office's limits, and a line for each program allowed to
  call.
- **A service** is a program an Admin has added, for example a chat box
  with a dictation button. It is never a person: it has no account and
  reads nothing the app holds. Each service has a key of its own, so one
  can be paused or removed without touching another.
- **The office's own work always goes first.** A service's call waits last
  in line, behind every live recording of the office's, whenever each
  arrived. Uploads are in another line altogether and are not slowed.
- **Nothing a service sends is kept**: not the sound, not the words, not
  the names it asked the app to listen for, not the file's name.
- **What is kept** is a line for each call for 90 days (when, which
  service, which machine, which model, how long the sound was, how long
  the answer took and how it ended), and counts by service on the Usage
  page, kept for good.
- **The key is shown once.** The app keeps only a fingerprint of it, so
  nobody can read a key back out of the app or a Backup. Hand it over
  through the office's password manager, never by email or chat. A lost
  key is replaced, and the old one goes on working until you end it, so
  nothing stops in between.
- **Where it calls from.** A service can be tied to the machine it runs
  on. Its key from any other machine is then refused, and the refusal is
  written on the page.
- **Limits.** The longest sound file (5 minutes as shipped), the largest
  file (25 MB), how long a call may wait before it is told to try again
  (30 seconds), and each service's calls a minute (30). A call over a
  limit is refused with the reason.
- **Two models**, and the call chooses: `large-v3-turbo`, the quicker,
  which is what a call that names none is given, and `large-v3`, the
  fuller. The Whisper model for live recordings in Transcription defaults
  is untouched.
- **It needs the Fast lane.** Where the Fast lane is not installed the
  endpoint cannot be turned on, and the page gives the one command that
  adds the lane.
- **The Usage page and the Usage report** gain the endpoint's figures,
  by service, once the endpoint has ever been turned on.
- **The audit log** has a row for every change made on the page, with who
  made it. A call writes no audit row.
- The admin guide has a new section, The Endpoints page, with how a
  program calls and what each refusal means.
- The database gains four small tables at the upgrade. Nothing already
  there is changed.

## v1.313.0, 2026-12-27

```
Models: unchanged
Database: unchanged
```

The Usage page of the Admin Panel can now show one finished month by
itself, and can give you its figures as a Word document. Only Admins see
this page.

- **Download a report.** A new button on the Usage page, beside Copy the
  figures. It downloads one Word document, the Usage report, for the
  period the page is showing: the top figures, the hours month by month,
  what was transcribed, which parts of the app are used, the AI assistant,
  the disk and what went wrong. The bars are drawn in the document, so it
  prints as the page reads.
- **Counts only, and yours alone.** The report holds what the page holds
  and nothing else: no recording's or case's name, no word that was said,
  and nothing about who did what. It names the Admin who made it and when.
  It downloads to your own computer. The app mails it to nobody and makes
  none by the clock.
- **No marking of privilege on this one document.** Every other Word
  document of the app carries the office's marking at the top of each
  page. The Usage report does not: it holds no client's material, and it
  is made to be handed to somebody outside the case work.
- **A month.** A fourth choice beside This month, Last 12 months and Since
  the install. Press it, then pick a finished month from the list. The
  page, Copy the figures and Download a report then give that month. This
  is how a monthly report is made: pick the month, then download.
- **What a single month shows.** The people and the cases are that
  month's own counts, not a typical month's. The twelve bars run to the
  end of the month chosen, with its own bar marked. The disk is always as
  it stands today, and the page and the report say so, because the app
  keeps the disk's level only for the month being lived in.
- **File names.** `usage-2026-11.docx` for a month,
  `usage-2026-12-so-far.docx` for this month, and the day in the name for
  the last 12 months and since the install.
- Making a report writes no audit row, as opening the page writes none.
- Nothing changes for staff, and no setting is added.

## v1.312.0, 2026-12-27

```
Models: unchanged
Database: unchanged
```

The Vision page of the Admin Panel says what each setting does, in plain
words, and one thing the page promised now happens. Only Admins see this
page. No setting, range or default changes. This is the last settings
page: every one is now reworded.

- **The Vision page is reworded**, all twenty-seven settings, to the
  rules the Limits page was written to in v1.289.0.
- **The words you see elsewhere.** The app's pages say "Enrich with
  vision" and "descriptions". The help here still said "Moment",
  "Describe the whole recording", "spans" and "windows". It now says
  description, enriched, stretch and piece. No setting is renamed.
- **Mended: videos waiting for tonight follow the setting.** If Vision
  runs was moved from overnight to "lands" while videos were still
  waiting for tonight, they stayed waiting, reading "Enriching tonight",
  until an Admin pressed Enrich now. They are now enriched at once,
  oldest first, within a minute of the change, as the specification
  always said. Moved to "asked", they wait for an Admin, as before.
- **Three more things put right in the help:**
  - Picture record for summaries spoke of a tick that no longer exists.
    Off stops Enrich with vision altogether, and the help says so.
  - A digest is made as a video is enriched, not when a summary is
    asked for.
  - The camera's clock is kept with the recording, and turning Read the
    camera's stamp Off also stops the early reading on the Incidents
    page.
- **Said for the first time:** the overnight hours also hold Speaker
  checks set to run overnight; under "asked" the upload page offers no
  tick; and Digest window also sizes the stretches a translation to
  English is written in.
- **"When changed" only where it tells you something.** Eighteen lines
  that only said when are no longer printed. Eight switches keep a line
  that says what Off does, and Vision runs keeps one.
- The drawing is `docs/spec/mockups/phase-1-panel-help-text-vision.html`
  (finding 14 of the Admin Panel review of 2026-12-14, now finished).

## v1.311.0, 2026-12-27

```
Models: unchanged
Database: unchanged
```

The AI assistant page of the Admin Panel says what each setting does, in
plain words. Only Admins see this page. No setting, range or default
changes, and nothing about the assistant itself changes.

- **The AI assistant page is reworded**, twenty-eight of its twenty-nine
  settings, to the rules the Limits page was written to in v1.289.0.
- **The switches say what they do.** "The master switch." and "Slower,
  sometimes better." were the whole help of two of them. Each switch now
  says what it turns on, what Off hides and what is kept.
- **Five things put right or said for the first time:**
  - The AI assistant switch named three things it turns off. It turns off
    everything the assistant does, and now names them.
  - Turning Chat off also takes Compare with the report away. Nothing said
    so.
  - At a time limit a user sees "The assistant took too long. Try again.";
    the help quoted it wrongly.
  - Engine window is used only while the engine does not report its own
    figure.
  - Thinking doubles the assistant's time limits, though not Vision's; the
    help named three.
- **No words about how the app is built.** "A small JSON list", "(ADR
  0026)", "vLLM's max model length" and "the assistant's four lanes" are
  gone.
- **"When changed" only where it tells you something.** Twenty-two lines
  that only said when are no longer printed. Six switches keep a line that
  says what Off does.
- **Staff are "users" on this page.**
- **One setting is left as it was.** Speaker suggestion method offers one
  choice and the app does not read it; whether it stays on the page is to
  be decided.
- **One settings page is untouched** and keeps every line: Vision.
- The drawing is `docs/spec/mockups/phase-1-panel-help-text-assistant.html`
  (finding 14 of the Admin Panel review of 2026-12-14).

## v1.310.0, 2026-12-21

```
Models: unchanged
Database: unchanged
```

The Incident page gets the Multiview's hand: a camera is lined up under its
own picture, and videos are added by dragging them in.

- **Earlier, a ruler and Later under each picture**, with a line saying
  where the camera stands. A press moves that camera by a tenth of a
  second, 1 second or 5 seconds, as chosen beside Layout.
- **A move is tried, then kept.** The picture is outlined, its bar on the
  strip lights up and can be dragged, and a box offers Keep and Put it
  back. Nothing changes for anybody else until Keep; then the camera reads
  Synced by hand.
- **Add videos opens a tray** of the case's other videos in place of the
  box of ticks. Drag one onto the pictures, or press Add, and it plays in
  step at once. A video with no clock known starts where the line stands
  and waits for Keep. Drag a picture up to the tray to take it out; the
  app asks first.
- **A move not kept stands in the way** of making an event or a clip, and
  the browser asks before the page is left.
- **Sync by hand is unchanged**, for close work by sound.

No setting changes. Phase 13 chapter 15.

## v1.309.0, 2026-12-21

```
Models: unchanged
Database: migrates
```

The Multiview: several videos of a case side by side, in step, built on
the page where it plays. The database gains two small tables and one field
on a clip; nothing already stored is changed.

- **The Clips tab is three pages**: Clips, Compilations and Multiviews,
  each with its count. The compilations move off the Clips page to a page
  of their own; nothing else about either changes.
- **A multiview is built by dragging.** The case's videos are in a tray;
  drag one down, or press Add, and it plays with the others at once. A
  video whose clock is known (read from its picture, from its path file,
  or placed on the case's chronology) falls into step by itself. A video
  with no clock lands where the line stands and is placed by hand. Up to
  as many videos as the office's Cameras on the wall setting says.
- **Each camera has its own Earlier and Later** under its picture, a ruler
  to drag between them, and a bar to drag on the strip, for the camera
  whose clock is a second or more out. A move is that multiview's own: the
  recording's clock, incidents and other multiviews are untouched.
- **Drag a picture onto another to swap them, or up to the tray to take
  it out.** Choose which camera is heard, and how many pictures sit across.
- **A clip from a multiview**: drag along the strip, or press Clip and End
  the clip here, and save. One file showing the cameras together, each
  where it was moved, listed with the case's other clips. It keeps its own
  copy, so changing the multiview afterwards changes no clip.
- **Make an incident**: one button makes an incident of the multiview's
  videos, each camera where the multiview has it. Shown while Incidents is
  on.
- **No new setting.** The help under Clips available and under Cameras on
  the wall each gains a sentence saying it covers multiviews too.

A multiview belongs to the case: everybody the case belongs to sees and
changes it; an Admin who is not a member can play and delete one.

## v1.308.0, 2026-12-20

```
Models: unchanged
Database: migrates
```

The Clips tab, refined: the other three of the seven refinements. The
database gains three small fields on a compilation and one new table for
sets; nothing already stored is changed.

- **How far along a compilation is.** A compilation being made says more
  than Rendering: "Waiting its turn" while another is made first, then
  which clip it is on ("Clip 3 of 6"), then "Putting the clips together",
  with a thin bar that fills as it goes. Under its row, in its pane, and on
  the Clips page in the side rail. The tab changes the words where they
  stand and draws itself again only when the file is ready or has failed.
- **Sets.** A name the people of a case give to some of its clips, to say
  which they mean to use together: for example "For the motion hearing". A
  set moves nothing; a clip can be in several or in none. Add to a set is in
  a clip's pane and on the bar for ticked clips (the clips stay ticked). A
  row of the case's sets above the find box narrows the list to one, or to
  the clips in no set; each clip's row shows its sets; the find box finds by
  a set's name; Show by gains "set". A set lasts while a clip is in it, so
  there is nothing to tidy. 40 characters to a name, sixty sets to a case.
  Every member of the case sees and changes them; an Admin who is not a
  member only sees them. No audit row, as a clip's rename writes none.
- **A title card.** A compilation can begin with a plain dark screen for
  four seconds: its title, a second line if one is typed, and how many
  clips are in it and how long it runs. Nothing else goes on it. The choice
  is on the arranging page under "At the start", ticked to start with on a
  new compilation; the preview shows the card and the strip has a block
  marked T. Everything after the card moves four seconds later (the list
  that comes down as a Word document and the captions file too) and the two
  hours a compilation may run count it. Compilations made before this
  Release have no title card and are not touched.
- **Elsewhere.** The Clips page in the side rail shows a clip's sets, to
  read. The Preservation copy's record of clips (file 07) names the sets
  each clip is in; a case with no set is not put behind by this. The audit
  rows that carry a compilation's choices carry whether it has a title
  card, never its words.

"Set" is in the glossary (`CONTEXT.md`), and the rules are Phase 13
chapter 13, with what was tried before the Release and what was not seen.
No setting is added.

## v1.307.0, 2026-12-20

```
Models: unchanged
Database: unchanged
```

The Clips tab, refined: four of the seven refinements chosen after the
Compilation went out. Nothing is stored differently; the other three (how
far along a compilation is, sets, and a title card) follow in v1.308.0,
which does change the database.

- **Play these.** On the bar for ticked clips. The ticked clips play one
  after another beside the list, in the order they happened, with which one
  is playing, Previous, Next and Stop. Nothing is made and nothing is saved,
  so it is the way to see whether moments belong together before making a
  compilation of them. At the end: Play again, and Make a compilation of
  these.
- **Start and end.** In the pane of a clip the person may change: either
  end moves a second at a time, up to ten seconds each way. The lines the
  clip gains and loses are shown as it moves. Try it plays the recording
  between the new start and end; Save the change makes the clip's file
  again; Put it back drops the change. A compilation that holds the clip
  keeps the copy it has, and the box says so. A several-camera clip is
  still cut in its incident, and its box links there.
- **A clip reads Rendering as soon as its span is saved**, here and from
  the viewer, and the tab shows it by itself when the file is ready.
  Before, the old file's Ready stood until the worker picked the work up.
- **A several-camera clip's picture** is the first frame of the clip's own
  file, the wall of cameras, on the tab, in the pane, on the arranging page
  and in a compilation's picture. It was one camera's frame, which made a
  wall look like any other clip. Cut on request and never kept, as a
  recording's still is.
- **Compilations on the Clips page in the side rail.** The compilations a
  person made are listed under their cases, above the case's clips, and
  play in the pane with Download and Open in the case. Make a compilation
  is on each case's heading. The size at the top counts them.
- **Compilations in the Preservation copy.** File 07, the record of clips,
  names the compilations each clip is in and has a part for the case's
  compilations: who made each and when, its length, what it was made with,
  its file's name and size, and its clips in order. The read-me counts
  them. A case that has no compilation is not put behind by this: its kept
  copy stays current.

No setting, no audit row, no model and no service changes. The rules are
Phase 13 chapter 12; the drawing they were agreed on stays on the build PC.

After the upgrade, on a case with a several-camera clip, look at its picture
on the Clips tab; move one clip's start a second, Try it, and Save the
change; and tick three clips and press Play these.

## v1.306.0, 2026-12-20

```
Models: unchanged
Database: migrates
```

The Compilation: several clips of a case joined into one file, in an order
a person chooses. Until now six moments for a hearing were six files to
play one after another. The database gains one table for it, and nothing
already stored is changed.

- **Make a compilation.** On a case's Clips tab, tick clips and press
  **Make a compilation** on the bar at the foot of the list, or press the
  button at the top and add clips on the page that opens. Two to sixty
  clips of the one case, two hours at most.
- **The arranging page.** The clips in order, each with its picture and
  where it will start. Drag a clip to move it or use its arrows, Leave out,
  Add another clip of the case, Put in the order it happened, and Undo.
  **Play the preview** runs through them, in the browser, before anything is
  made.
- **Three choices.** A card before each clip (its number, title, what it is
  from and when, for three seconds; on to start with), where each clip is
  from on every frame with the recording's running time (on to start with),
  and captions burned in.
- **One file that plays anywhere.** An mp4 of 1280 by 720, made on the
  server from the clips' own files. A clip of sound alone plays under its
  title. While it is made the row says Rendering, and the tab shows it by
  itself when it is ready.
- **On the Clips tab.** Compilations are listed above the clips and play in
  the same pane. Numbered blocks under the player are its clips; pressing
  one jumps to it. Download is one zip: the file, a list of its clips as a
  Word document (where each starts, what it is from, the words said) and
  captions as a file. Under More: Rename, Change the clips or the order,
  Make a copy, Delete, and Retry when one failed.
- **It keeps its own copy.** A clip changed, renamed or deleted afterwards
  does not change a compilation made from it, and deleting a compilation
  deletes no clip.
- **Who may.** Everybody the case belongs to makes and changes them. An
  Admin who is not one of them can play, download and delete one, and each
  of those is written to the audit log; playing is written once a sign-in,
  as for a recording.
- **Audit rows**, in the Clips category: Compilation created, changed,
  downloaded, deleted, and render failed. None carries a title or a word
  said.
- **A case's size** counts its compilations.

Nothing is added to the settings: compilations are offered wherever clips
are (the Clips switch). No model and no service changes, and the join runs
on the media worker one compilation at a time, beside the clips' own
renders. The reasons for how the file is made are in
`docs/research/compilation.md`; the rules are Phase 13 chapter 11.

After the upgrade, make one compilation of two or three clips on the
server, play it, and download it: the worker's queue and the server's font
were not part of the trial on the build PC.

## v1.305.0, 2026-12-20

```
Models: unchanged
Database: unchanged
```

The Clips tab of a case is redrawn. It was a table of words, and on a case
with many clips nobody could tell one from another without opening each in
the viewer. Nothing about who may download, rename, re-render or delete a
clip changes, and no clip is changed by the upgrade.

- **A picture of each clip.** Every row shows the frame at the clip's first
  moment (a sound mark for a clip of sound alone), its length, what it is
  from, the time of day it happened where the recording's clock is known,
  and who saved it. A status shows only when a clip is not ready.
- **It plays beside the list.** Press a clip and it plays in a pane on the
  right, with **What is said** under it. The line being said lights up, and
  pressing a line jumps to it. Nothing of a clip's file is fetched until
  Play is pressed.
- **Find by the words said.** The find box looks in titles, notes, recording
  names and the words said inside each clip, and shows the line it matched.
- **Chips.** One camera, Several cameras, Sound only, Saved by me, Captions
  out of date and Failed, each drawn only when it stands for a clip.
- **Show by.** When it happened (under a heading for each day), recording or
  incident, or newest saved. The browser remembers the choice.
- **Several at once.** Tick clips and a bar at the foot of the list offers
  Download, as one zip, and Delete, asked once. Each clip downloaded is one
  audit row, as before.
- **Where the buttons went.** Download is on the row. Open in viewer (or
  Open the incident), Rename, Retry or Re-render, and Delete are under
  **More**, and in the pane. Rename now happens on the tab. Changing where a
  clip starts and ends is still done in the viewer.
- **Quicker on a large case.** The tab asked the database once for every
  clip; it now asks a fixed handful of times however many clips there are.

The drawing this was judged from, `docs/spec/mockups/phase-2-clips-tab-and-compilation.html`,
also shows the Compilation, several clips joined into one file. That is not
in this release.

## v1.304.0, 2026-12-18

```
Models: unchanged
Database: unchanged
```

The Incidents page of the Admin Panel says what each setting does, in plain
words. Only Admins see this page. No setting, range or default changes, and
nothing about incidents themselves changes.

- **The Incidents page is reworded**, twenty-eight settings, to the rules
  the Limits page was written to in v1.289.0.
- **No words about how the app is built.** "A JSON list of proposals", "on
  the media worker, with no engine call", "read in windows", "a workstation
  decodes" and a version number are gone. A stretch of a recording is called
  a stretch, as on Documents.
- **Six things put right**, where the app had moved on since the help was
  written:
  - Cameras below the wall's number wait in the strip, not as "parked
    tiles".
  - Propose events is also on a case's Proposed events tab, and the same
    settings govern it there.
  - With Assistant proposes events off, the button stays while Watch
    phrases are listed, and finds those alone.
  - The chat's button is "the Ask button", because the office names the
    chat on the Appearance page.
  - The setting is "Let the model think before answering", and it doubles
    the Proposed events time limit too.
  - The clip limits are on the Limits page; there is no Clips settings
    page.
- **One thing the page did not say.** Chronology to Word, a case's own
  chronology as a document, follows the four settings about stills and
  quoted words.
- **"When changed" only where it tells you something.** Eighteen lines that
  only said when ("The next run.", "The next report.") are no longer
  printed. Ten stay, each saying what Off does or what is kept.
- **Staff are "users" on this page.**
- **The admin guide's paragraph on this page** is brought up to the six, and
  to two defaults it still gave from long ago: Cameras on the wall and Most
  cameras in an incident are both eight.
- **Two settings pages are untouched** and keep every line: AI assistant
  and Vision.
- The drawing is `docs/spec/mockups/phase-1-panel-help-text-incidents.html`
  (finding 14 of the Admin Panel review of 2026-12-14).

## v1.303.1, 2026-12-18

```
Models: unchanged
Database: unchanged
```

**The transcription service now hands the graphics card's memory back when
it lets go of Whisper.** Nothing on any page changes.

v1.303.0's second reading was checked on a server after the upgrade and
worked as the trial said it would. But the transcription service still held
about 4.5 GB of the graphics card afterwards, though it had let its Whisper
model go.

- **The cause** is in the transcription library, not in the second reading.
  The library loads some of its own parts the first time they are used, and
  that first loading keeps hold of whichever job triggered it for as long as
  the service runs. The first job to load Whisper after a start was never
  fully let go: its model stayed on the card and its audio in memory.
- **It is older than v1.303.0.** The service has let go of Whisper before
  every upload since Qwen3-ASR arrived; where a Whisper job had run first,
  that will not have freed the card. It did not grow from job to job, and a
  restart cleared it.
- **The mend.** The service loads those parts itself as it starts, before
  any job (about two seconds, nothing on the card). And when it lets go of
  Whisper it now tells the library to take the model off the card, so the
  card is freed whatever else is still holding on.
- **Measured** on a server, in a throwaway copy of the service's own code:
  3,844 MiB left on the card before the mend, 38 MiB after.

If you turned Second reading on under v1.303.0, nothing was wrong with the
transcripts; the service only held more of the card than it should. The
upgrade restarts the service, which also frees what it holds now.

The transcription service is 0.11.1; the upgrade rebuilds its image for its
own code alone. No package and no pin changes, and no model is fetched.

## v1.303.0, 2026-12-18

```
Models: unchanged
Database: unchanged
```

**An upload's thin stretches can be read a second time, behind a switch that
ships off.** Nothing changes at the upgrade until an Admin turns the switch on.

An office asked whether recordings that are hard to hear could be cleaned
before they are transcribed. Looking at its own transcripts by counts alone
showed the words were being lost somewhere else: on a long stretch the
recogniser sometimes stops writing while people are still speaking, and
writes the same stretch in full when it is given in shorter cuts.

- **The switch.** Panel, Transcription defaults, **Second reading**, under a
  new heading "What can be changed: uploads only". Off as shipped.
- **What it does when on.** After an upload's first reading, each stretch of
  about 45 seconds with plenty of sound and few words is read again in three
  cuts. Where that finds at least ten words more, a second model, Whisper,
  reads the stretch once, and the new words are kept only where Whisper hears
  at least half of them in the same order. Otherwise the first reading stays
  exactly as it was. Every word is still Qwen3-ASR's; Whisper only vouches.
- **What people see.** A transcript with a recovered place shows the amber
  **Audio not clear** banner, worded as it is today, and no line is marked.
  The Details tab and the Word export's Processing record gain a row,
  **Second reading**, for example "2 places read again, 61 words added".
  Expect the banner on more recordings than before.
- **What it costs.** A few seconds on most uploads and several minutes on a
  recording of many hours. While stretches are checked, Whisper sits on the
  graphics card beside the recogniser, inside the app's reserve, and is let
  go before the speakers are told apart. The box ledger's GPU 1 row was
  changed first.
- **Recordings already transcribed** change only on **Process again**.
  Recordings made in the app are never read a second time.
- **The line was set by ear.** The half was chosen after the maintainer
  listened, blind, to 26 places: where Whisper had half the words, the second
  reading was the closer in all 8. The counts are in
  `docs/research/second-reading.md`; the figures are fixed, not settings.

**A fault that could hold the whole transcription line is mended** (with or
without the switch). If the recogniser stopped answering in the middle of an
upload, the service could not mark that job failed: it stayed "running" and
no job behind it started until the service was restarted. Such a job now
fails with its reason and the line moves on. One way to cause it is closed
too: a cut between two pieces could land at the very end of a file and leave
a piece of a few milliseconds, which the recogniser could not read.

The transcription service is 0.11.0; the upgrade rebuilds its image for its
own code alone. No package and no pin changes, and no model is fetched.

## v1.302.0, 2026-12-18

```
Models: unchanged
Database: unchanged
```

**The Model scan has a card of its own on the Status page.** v1.301.0 put the
nightly scan's result on the Status page as one small grey line at the foot of
the Transcription service card. It was easy to miss: the maintainer looked for
it on the day it shipped and did not see it. Now it is a card named **Model
files**, beside Backup, with a mark like every other card.

- **What the card says.** One sentence of what the scan is ("Every night the
  app reads each model file without loading it, and tells IT by email when one
  is new, changed or gone, or fails."), the result in a box ("81 files, none
  changed"), and when the scan last ran and runs next.
- **When something is wrong.** The box turns red and the mark reads "needs
  attention": while a file fails, for a week after a file changed and no
  update was run, and when no scan has completed in three days. One more line
  says where to look. The top line of the page names Model files and jumps to
  the card.
- **The Transcription service keeps its own mark.** In v1.301.0 a changed
  model file marked the Transcription service as needing attention even while
  it was answering. The fault now sits on the Model files card alone.
- **Every kind of server.** The card shows wherever models are kept, so a
  server with the Local engine and no Transcription piece sees it too. An
  office that keeps no models sees no card.

Nothing else about the scan changes: the timer, the mail, the audit rows and
`./transcribe model-scan` are as they were. Drawn first as
`docs/spec/mockups/phase-1-status-page-model-files.html`.

**To upgrade:** `./transcribe upgrade v1.302.0`. Nothing to run afterwards.
If the Status page is open in a browser, reload it once.

## v1.301.0, 2026-12-18

```
Models: unchanged
Database: migrates
```

**The model files are scanned every night, and IT is mailed when one changes.**
The models are files downloaded once from public hubs. Until now nothing read
them again. From this Release the app reads every one of them each night,
without loading any: each file's checksum, and, for the few files in a format
that can carry code, what loading them would run.

- **One command**, `./transcribe model-scan`. It runs every night at 05:30 on
  a timer, straight after every model download the tool makes, and by hand.
- **Where it runs**: a container with no network that can read the model
  folder and nothing else. The list of files is kept in the app's database,
  out of any model program's reach.
- **Mail to the Operator address**: the first scan sends the whole list; a
  download that was run sends a receipt of what came and went; a file that
  is new, changed or gone when no download was run sends an alarm; a file
  that fails sends one after every scan until it passes or is gone; no scan
  in three days sends one a day. A night with nothing changed sends nothing.
- **The Status page** gains a Model files line in the Transcription service
  card, red when a file fails or changes unasked.
- **It reports and stops nothing.** A failing file never stops transcription
  or an upgrade; that decision is IT's, with the mail in hand.
- The admin guide's new section, The Model scan, says what each message means
  and what to do.

**After upgrading, once, with sudo**: `sudo ./transcribe install-timers`. An
upgrade runs without sudo and cannot switch a timer on. Until it is run,
`./transcribe check` says the timer is missing, and after three days the
Status line says the scan is overdue.

The database gains two small tables and changes no existing row. A new line
for `.env`, `MODEL_SCAN_TIME` (05:30 when absent), moves the hour.

## v1.300.0, 2026-12-18

```
Models: unchanged
Database: unchanged
```

The Email page says what each setting does, in plain words. Only Admins see
this page. No setting, range or default changes, and no message the app sends
changes its wording.

- **The Email page is reworded**, twenty-five settings, to the rules the
  Limits page was written to in v1.289.0.
- **Each message says when it is sent and to whom.** Under a message's body
  is when it goes, who gets it, and what its less obvious words in braces
  stand for; under its subject, the words that suit a subject. Before, some
  messages said this under the subject, some under the body, and some not
  at all.
- **One new line on the page**, under the Message wording heading, says once
  what holds for every message: a word in braces the message does not have
  is refused when you apply, wording left empty goes back to the default,
  and the app adds a last line to every message.
- **Two claims put right.** Email notifications named four messages; it
  stops nine, and now names them. Dictation by email called itself the one
  message that carries content; a Preservation copy can be attached too, so
  that claim is gone.
- **Five things the page did not say.** Who a Preservation copy's owners
  are (the Case's owner and anyone marked Also an owner). That the Operator
  address is told when none of them can be mailed. That a vision request
  goes to the Operator address when no Admin has an email address. That
  nothing is sent when a request is declined. That a batch already ticked
  still gets its message after the tick is hidden.
- **"When changed" only where it tells you something.** Twenty-two lines
  that only said when, twenty of them "The next message.", are no longer
  printed. Three switches keep a line that says what Off does.
- **Staff are "users" on this page.**
- **The glossary's entry for Notification** names all nine messages, and the
  two that can carry a file where the office turns that on.
- **Three settings pages are untouched** and keep every line: Incidents, AI
  assistant and Vision.
- The drawing is `docs/spec/mockups/phase-1-panel-help-text-email.html`
  (finding 14 of the Admin Panel review of 2026-12-14).

## v1.299.0, 2026-12-18

```
Models: unchanged
Database: unchanged
```

A recording that is hard to hear says so in one banner that stays at the
top of its transcript. At the maintainer's word ("I want a clear banner
that stays on top of the transcript window with a disclaimer on the
issues").

- **The banner.** Where half or more of a recording's words could not be
  matched to the sound, on a recording of a hundred words or more, an amber
  banner sits above the speakers and stays there as the transcript scrolls:
  "Audio not clear. Words in this transcript may be wrong or missing. Listen
  to the recording before relying on any line. If a clearer copy of the
  recording exists, upload that one." It cannot be closed. Until now such a
  recording showed nothing unless the recogniser had also repeated itself.
- **Recordings already on the server show it straight away.** The app works
  it out from a count every upload already records, so nothing needs
  **Process again**, and the transcription service is not changed.
- **No more marks on the lines for unclear audio.** The dotted rule, the
  amber times and the mark "audio not clear, words uncertain" are gone, from
  the few recordings that had them too. The banner speaks for the whole
  transcript.
- **Repeats keep their mark.** A line the recogniser wrote many times over
  still says "repeated 9 times, shown once", and the banner on such a
  recording adds how many places that happened in.
- **Exports and Details.** The text and Word exports print the banner's
  words once at the top, and no longer print "(audio not clear)" on each
  line. The Details row **Doubtful words** reads, for example, "Audio not
  clear: 1,473 of 1,617 words could not be matched to the sound".

## v1.298.1, 2026-12-18

```
Models: unchanged
Database: unchanged
```

- **The level on the Record button moves.** Since v1.296.0 the microphone's
  level was meant to show as a lighter band moving across **Record** on the
  New recording page, and it never moved. The app was hearing the
  microphone all along; the band itself was drawn with no width. It now
  moves as you speak. Where a browser holds the listening still until the
  page is first pressed, the band starts at your first press or key.

## v1.298.0, 2026-12-17

```
Models: unchanged
Database: unchanged
```

Tell the speakers apart asks for OK on the Upload page and on Bulk
transcription too. At the maintainer's word ("the disclaimer pop up didn't
happen").

- **The warning comes up as a box.** On the Upload page and on Bulk
  transcription the warning was only a line under the settings, easy to
  miss. Turning the tick on, for the batch or for one file, now opens the
  same box the New recording page opens, and only OK closes it. Once
  answered it is not asked again on that page. The line under the settings
  still shows while the tick is on.
- **Shorter help behind the question mark** beside the tick: "Off unless you
  turn it on. The labels can be inaccurate, so check them against the audio.
  The app counts the voices itself, up to eight."

## v1.297.0, 2026-12-17

```
Models: unchanged
Database: unchanged
```

The warning about telling speakers apart is short enough to read. At the
maintainer's word ("It's just too long, nobody is going to read it").

- **Two sentences where there were four.** On the Upload page, on Bulk
  transcription and in the box on the New recording page, the warning now
  reads: "Speaker labels can be inaccurate: two people can be run together,
  or one person split in two. Best practice after choosing Tell the speakers
  apart: check the labels against the audio, and use Manage speakers on the
  transcript to label the speakers manually."
- **The box on a transcript says the same.** Where a transcript's speakers
  were not told apart, the button that offers it opened a box with an older
  wording of its own. It now reads the same one file as the other places, so
  the wording cannot drift apart again. What the box says is lost and kept,
  and its two buttons, are unchanged.

## v1.296.0, 2026-12-17

```
Models: unchanged
Database: unchanged
```

The New recording page fits one screen. At the maintainer's word ("Right now
a user has to scroll down to see everything"), drawn first, three times
(`docs/spec/mockups/phase-3-new-recording-one-screen.html`).

- **Two sides, nothing to scroll for.** On a laptop the page was two and a
  half screens long, in one narrow column, with Record at its foot. Now the
  two questions (what are you recording, and what kind) are on the left, and
  on the right one box holds Record at its top and every option under it,
  each on a line of its own. More options is gone: nothing is folded away.
- **The microphone's level moves across the Record button.** Say a few words
  and a lighter band crosses the button as the app hears you. The box with a
  bar of its own is gone; the chooser and Check stand under Record.
- **No Recording type to choose.** A recording takes the type of the card
  chosen (Dictation, Interview, Meeting), as it did unless somebody changed
  the list. A jail call played on the computer is given its type afterwards,
  in its case.
- **A recording is named for its kind.** With no title typed, a recording is
  named "Client meeting 17 Dec 2026 14:05" or "Letter ..." where it was
  "Interview ..." or "Dictation ...". As dictated and Transcript only are
  still named "Dictation ...".
- **Tell the speakers apart asks for OK.** Ticking it brings up the same
  warning the Upload page shows, and only OK closes it. For a meeting in the
  room, where it is ticked already, the box comes once when Record is
  pressed. The words under the tick are gone.
- **The warning says speakers can be set by hand.** On the Upload page, on
  Bulk transcription and in the new box, the warning ends: "You can set the
  speakers yourself afterwards: on the recording's transcript, press a
  speaker to say who it is, or use Manage speakers to go through them all."
  The three read one file, so they cannot differ.
- **Shorter help.** The microphone's help is one line, with the Remote
  Desktop advice in the warning shown when no sound arrives; the line beside
  Record that said what Stop will do is gone; the folder's line shows once a
  folder is chosen; "Choose what kind of meeting this is" no longer says
  "above".

Nothing changes in how a recording is transcribed, summarised or sent, and
the cards shown while recording and afterwards are as they were.

## v1.295.0, 2026-12-17

```
Models: unchanged
Database: migrates
```

Before recording, a person chooses what kind of meeting or dictation it is,
and the summary or memo is laid out for that kind. At the maintainer's word,
drawn first (`docs/spec/mockups/phase-3-record-now-kind-of-meeting.html`).

- **What kind of meeting is it?** The New recording page asks it under the
  three styles, for a meeting in the room and for a call, and inside a case
  too. Nothing is chosen beforehand, and Record does nothing until one is:
  the page says "Choose what kind of meeting this is, above. Nothing has
  been recorded." and does not ask for the microphone. Six are shipped: Unit
  meeting notes, Case team meeting, Client meeting, Witness interview notes,
  Training or presentation, General meeting. They lead with what was
  decided, who is to do what and the dates, and group the discussion by
  subject instead of retelling it.
- **What kind of dictation is it?** As dictated (today's Dictation memo
  under a new name, its wording unchanged), Letter, Memo to file, File note,
  Field notes, and Transcript only, which writes nothing. A person may save
  their usual kind in their Default Dictation preferences and is then not
  asked each time; a meeting's kind is asked for every time.
- **The kind stays with the recording.** It is what is written by itself
  when that was ticked, what Write the memo or Write the summary uses on My
  recordings, and what the recording's Summary tab starts on.
- **Edited in the Panel.** Each kind is a Summary template on the Templates
  page. Two new ticks, "Offer on the New recording page for: a meeting, a
  dictation", decide what people are offered, and an Offered pill marks
  them. The name and the line under it are what people see when they
  record: both can be changed, on a built-in template too, and the boxes
  now say what they are. Add template with a tick puts the office's own
  kind on the page. An upgrade no longer replaces a line the office
  reworded.
- **A dictation written out is not squeezed.** As dictated, Letter and Memo
  to file were told not to shorten and to fit about 1,500 words at once.
  They are now given no length to fit, and room for all of it.
- **The database.** Migration 0132 adds two columns and names the office's
  existing Dictation memo As dictated; its wording and version are kept.
- **Not asked** while the assistant's summaries are off, or where the office
  offers no kind.
- **Tried on the office's own engine before it was saved**, figures only
  and nothing kept. On a 71 minute meeting the new meeting templates came
  back whole 11 times in 12, in 41 to 69 seconds and 1,000 to 1,500 words,
  where today's Meeting summary took 80 to 94 seconds and listed over a
  hundred moments line by line. One General meeting repeated itself in its
  list of tasks and stopped half way; Write the summary again mends that,
  and the app has no guard of its own against it yet. The wording was
  tightened from the drawing after the first runs: the people who took
  part are named once in a short paragraph, a long list keeps what matters
  most, and File note and Field notes are written as the speaker's own
  note, in the first person, with dates and times as they were said. The
  drawing shows the wording as shipped.

## v1.294.0, 2026-12-17

```
Models: unchanged
Database: unchanged
```

A long recording's summary is no longer cut short. Reported by the
maintainer: a Standard summary of a 70 minute meeting made from Record now
stopped part-way, twice.

- **Why it was cut.** A summary was allowed one size whatever the
  recording's length, while the templates' lists (every decision, every
  name, each with its time) grow with the recording. It was not the engine's
  limit or the time limit. Eight of the office's 243 summaries had been cut
  the same way, some of them of recordings only minutes long.
- **The size follows the recording.** Past about half an hour of talk, a
  Standard or a Detailed summary is asked for more words and given more room
  and more time in proportion, up to four times. A Short summary stays
  short. On the meeting of the report this was tried on the office's engine
  before the build: at about 1,300 words in place of 600 it was written
  whole in a minute and a half.
- **A summary that still reaches its size carries on.** The assistant goes
  on from where it stopped, up to three goes, and the pieces are joined at a
  whole sentence. The card says "Writing a long summary (part 2 of 3)..."
  while it does.
- **One still cut short says so, with the way out.** Where the text stops:
  "This summary was cut short: it ran past the size allowed for a Standard
  summary.", with **Write it again, longer** beside it, which writes it
  again at the next length up. It used to say only "The answer was cut
  short."
- **A memo or summary cut short is not sent to a colleague by itself.** A
  recording made with "Then send it to" waits: the row and Home say "The
  memo was cut short, so nothing was sent.", and the row says to open it and
  write it again, longer.
- **No setting is added or changed.** The three Summary answer caps and the
  Summary time limit keep their values; their help on the AI assistant page
  now says each is for one go, and that a long recording is given more.
- This is for every summary, not only one recorded in the app. The
  templates' own wording is unchanged; templates for meetings are a later
  piece.

## v1.293.0, 2026-12-17

```
Models: unchanged
Database: unchanged
```

Case settings and Documents say what each setting does, in plain words. Only
Admins see these pages, and no setting, range or default changes.

- **Case settings and Documents are reworded**, twenty-one settings, to the
  rules the Limits page was written to in v1.289.0: what the setting does
  for the users, and what is kept, hidden, moved or deleted.
- **One fact put right.** Compare with the report said a finding is marked
  "agrees, differs, not on camera or not in the report". Since v1.253.0 the
  marks are Agrees, Differs, Officer says so, Not found and Not in the
  report, and the help now names them.
- **Three things the pages did not say.** Sharing: recordings a shared
  colleague adds count against the owner's space. Recycle bin: the owner or
  an Admin can restore a Case from it, and a Case a user deletes does not go
  there. Preservation copy at deletion: the copy is one zip of the case's
  work as Word documents, with uploaded recordings and documents listed in
  it, not included.
- **No words about how the app is built.** "Read in windows of pages", "one
  window's call" and "Tesseract" stood on Documents and are gone.
- **"When changed" only where it tells you something.** Nine lines that only
  said when ("The next upload.", "The next comparison.") are no longer
  printed. On Case settings nearly every line stays, because it says what is
  moved to the Recycle bin, wiped or deleted that night.
- **Staff are "users" on these pages.** "A Person" and "People" stay where
  they mean someone in a case.
- **Four settings pages are untouched** and keep every line: Email,
  Incidents, AI assistant and Vision.
- The drawing is `docs/spec/mockups/phase-1-panel-help-text-cases.html`
  (finding 14 of the Admin Panel review of 2026-12-14).

## v1.292.0, 2026-12-17

```
Models: unchanged
Database: unchanged
```

Three more settings pages say what each setting does, in plain words. Only
Admins see these pages, and no setting, range or default changes.

- **Transcription defaults, Speakers and Notices are reworded**, twenty
  settings, to the rules the Limits page was written to in v1.289.0: what the
  setting does for the users, and what is kept, hidden or deleted.
- **No words about how the app is built.** "A JSON list of moves", "the
  diarizer container's voice model" and "filled from the Provenance" stood
  on these pages and are gone.
- **"When changed" only where it tells you something.** Twelve lines that
  only said when ("The next check.", "The next export.") are no longer
  printed, all seven on Notices among them. Under a switch the line stays,
  and where Off deletes something it now says that first: "Off deletes every
  voice print the office holds, at once".
- **A notice's gaps are explained.** "For {model} the app puts the model
  that wrote the words", where it said "filled from the Provenance".
- **Office Vocabulary says what it is for**: names and terms your office's
  recordings often hold, so they are more likely to be spelt right, and to
  keep the list short.
- **Staff are "users" on these pages.** "A person" stays where it means
  someone in a case, whose voice or name it is.
- **Three settings are left exactly as they were**, because the app does
  not read them today: Diarization ticked by default, "Translate to English"
  ticked by default and Preprocessing profile. The Upload page's two ticks
  always start unticked, and every recording is cleaned up as Standard.
  Nothing about that changes in this release; what becomes of the three is
  still to be decided, and the settings catalogue says so at its head.
- **The other six settings pages are untouched** and keep every line.
- The drawing is
  `docs/spec/mockups/phase-1-panel-help-text-transcription.html` (finding 14
  of the Admin Panel review of 2026-12-14).

## v1.291.0, 2026-12-17

```
Models: unchanged
Database: unchanged
```

Files that do not fit in your space are no longer sent and refused one by
one. The page says so before anything is sent, and gives you choices.

- **The Upload page and Bulk transcription count first.** As you choose
  files they are counted against your space. If they do not fit, a card at
  the top of Choose files says how far over you are ("The 8 files you chose
  are 62.3 GB. You have 39.6 GB of your 50 GB left, so they are 22.7 GB
  over. Nothing has been sent and nothing is lost."), the files that are
  over are marked "Does not fit yet", and the start button waits.
- **Raise my space to 100 GB for 30 days.** A user may raise their own
  space, once, while the server has plenty of room. The page asks them to
  remove the cases and recordings they no longer need before it ends;
  nothing is ever deleted for them, but if more than their usual space is
  still stored that day, nothing new uploads until they are back under it.
  Not offered again until they are back under their usual quota, and shown
  greyed with the reason while the server itself is short of room.
- **Send only what fits** takes the files that fit and leaves the rest on
  the user's computer.
- **See what is using your space** lists their cases and recordings,
  largest first, with a link to each.
- **The amber line carries the same choices.** From four fifths of a
  user's space, the line on Home, the Upload page and Bulk transcription
  offers the raise and the list.
- **A reminder in a raise's last week**, on the same pages, says how much
  has to go and by when. No mail is sent.
- **Three new settings on the Limits page**, under Space: Users may raise
  their own space (On), Space after a user's own raise (100 GB), Length of
  a user's own raise (30 days). The Users page says "raised by themselves".
- A file going into a case somebody else owns counts against the owner's
  space, as before; there the choice is to send what fits.
- Asking IT for more space from the page was drawn and left out. The
  Record page has no card of its own; Home's line is what tells a user
  about to record.

## v1.290.0, 2026-12-16

```
Models: unchanged
Database: unchanged
```

Four more settings pages say what each setting does, in plain words. Only
Admins see these pages, and no setting, range or default changes.

- **Features, Sign-in and directory, Appearance and Audit settings are
  reworded**, sixteen settings, to the rules the Limits page was written to
  in v1.289.0: what the setting does for the users, and what is kept or
  removed.
- **Idle timeout says what it costs.** "A user who does nothing for this
  long is signed out, with a warning fifteen minutes before. Their Workspace
  ends with the session: its Recordings and Transcripts are removed. If
  uploads are still being transcribed, it is kept until the last finishes
  and this long after."
- **No words about how the app is built.** "Refuses the endpoint" and "the
  path endpoints" stood on the Features page and are gone.
- **"When changed" only where it tells you something.** Four lines that only
  said when ("The next night." and the like) are no longer printed. Under a
  switch the line stays, because it says what Off hides and what is kept;
  "At once." is gone from the front of it.
- **One fact put right.** Record now's help said "from the Start page",
  which has not been so since v1.86.0. It says "from Record now in the
  menu".
- **Staff are "users" on these pages, and on Limits too.** The five Limits
  settings that said "a person" or "people" in v1.289.0 say "user" and
  "users"; nothing else on that page changes.
- **The other nine settings pages are untouched** and keep every line. They
  are reworded the same way in later releases.
- The drawing is `docs/spec/mockups/phase-1-panel-help-text-office.html`
  (finding 14 of the Admin Panel review of 2026-12-14).

## v1.289.1, 2026-12-16

```
Models: unchanged
Database: unchanged
```

- **Naming a speaker begins where you pressed.** When a naming was begun
  from a line in the middle of a transcript, the yes and no went all the way
  back to that speaker's first line. It now begins at the speaker's next
  line after the one you pressed and goes on down; the earlier lines come
  round after the last, and the count says so while you are among them
  ("line 2 of 11 · earlier in the recording"). Every line is still asked
  once, and the line you pressed still counts as yes. A naming begun from a
  speaker's chip, from Who next? or on Manage speakers begins at the first
  line as before.

## v1.289.0, 2026-12-16

```
Models: unchanged
Database: unchanged
```

The Limits page says what each setting does, in plain words. Only Admins
see this page, and no limit changes.

- **The help under each setting is rewritten.** Each of the eleven now says
  what the setting does for the people using the app and what happens at
  the limit, with an example where a figure alone does not tell. Files per
  Batch read "The only size rule for a Batch. Setting it to 1 makes every
  Batch a single file, so there is no separate bulk-upload switch." and
  now reads "The most files a person can upload together. Set it to 1 to
  have people upload one at a time." Longest Clip now adds "At 30, a
  45-minute stretch has to be saved as two Clips."
- **No chapter numbers on the page.** "(Phase 9 chapter 6)" stood in the
  help three times and is gone.
- **"When changed" only where it tells you something.** Ten of the eleven
  lines said "The next upload." or the like, and are no longer printed; what
  two of them said beyond that is now in the help. One stays, under
  Temporary quota length: "Raises already made keep their dates." "Default"
  stays under every setting.
- **Three settings have plainer names.** "Case chat: hours of talk read
  whole per question" is **Case chat: whole case read up to**; "Case chat:
  most recordings the overviews may point to" is **Case chat: recordings
  read in full in a bigger case**; "Case chat: Readings after the
  overviews" is **Case chat: Readings in a bigger case**. They are the same
  settings with the same figures, and whatever your office set stays set.
  The tray and new audit rows print the new names; rows already in the
  audit log keep the name a setting had when it was changed.
- **The other settings pages are untouched** and keep every line. They are
  reworded the same way in later releases, a page or two at a time.
- The drawing is `docs/spec/mockups/phase-1-panel-help-text-limits.html`
  (finding 14 of the Admin Panel review of 2026-12-14).

## v1.288.0, 2026-12-16

```
Models: unchanged
Database: unchanged
```

Process again on several recordings, one after another, without waiting.

- **A Process again joins the batch you already have going.** Process again
  starts a batch of its own, and a person has one unfinished batch at a
  time, so a second Process again was refused until the first had finished.
  Now, while your own Process again batch is still going, another Process
  again joins it, and the page says "Added to the batch you have in
  progress: 2 recordings being processed again." Three cameras can be lined
  up at once; they are transcribed in the order pressed, and the audio of
  one is made again while another is transcribed.
- **The same bound as an upload.** The batch holds as many recordings as the
  office's files per Batch (25 as shipped); past that it says "Your batch
  already holds 25 recordings; wait for it to finish." The rule of one
  unfinished batch a person is unchanged, and a batch of uploads still asks
  a Process again to wait.
- **Cancel on a Process again batch removes nothing.** The button reads
  "Cancel processing again", and each recording that has not finished keeps
  the transcript it has; one that has already finished keeps its new one.
  Before this release that Cancel removed the recordings themselves, against
  what the specification fixes.
- **Cancel on a batch of uploads keeps what is already transcribed**, as the
  specification and the guide have always said. It had removed those too.
- **The old transcript is locked from the press.** A recording says
  "Processing again", and takes no correction and no second Process again,
  from the moment it is pressed, not only once its turn in the line comes:
  the audio is made again first, and in a batch of several that can last.

## v1.287.0, 2026-12-16

```
Models: unchanged
Database: unchanged
```

The third of the three pieces of naming line by line: the cameras' files.

- **A recording says whose camera it is.** Where a recording in a case has a
  path file that names its officer, one line says so wherever speakers are
  named: beside the Speakers on the recording's page and above the speakers
  on Manage speakers. "Ash Kim wore this camera (BWC-3), from its path
  file.", and for an in-car unit "drove this unit". A speaker who has that
  officer's name carries a small mark, "wore this camera".
- **That officer comes first among the officers** in every list that asks who
  a speaker is, whether or not the camera had a position at that moment.
- **Manage speakers groups the officers by who was there.** "Here when these
  lines were said, from the cameras' files" holds the camera's own officer
  and each officer whose camera was within 50 metres when the speaker first
  spoke, nearest first; the others fold under "Elsewhere, from the cameras'
  files". A person of the case or a speaker already named who is one of
  those officers has a second line saying where their camera was.
- **Each line says how far the officer's camera was.** While you answer yes
  or no for a name the files give, the line shows "Sam Roe's camera was 55 m
  away when this was said.", or "Ash Kim wore this camera." for the camera's
  own officer, in a place of its own so the answers never move. On both
  pages.
- **On the recording's page** the words under a name take the place of the
  small pill that a long name used to cut short.
- It says whose camera it is and how far a camera was, never who is
  speaking: the app still names nobody by itself and matches no voice to an
  officer. Nothing new is kept, no audit row is written, and no position is
  shown. With Maps off, without a path file, or outside a case, none of it
  appears.

## v1.286.0, 2026-12-16

```
Models: unchanged
Database: migrates
```

The migration adds one small column to each transcript and fills nothing in
for the past; it takes a moment.

- **Manage speakers goes line by line.** The Speakers page of a recording
  is now the sit-down version of naming on the recording's page: every
  speaker in turn, the whole recording. Three columns: the speakers on the
  recording at the left, one question in the middle, and the whole
  transcript at the right, with the picture above it on a recording that
  has one. For each speaker there are two steps. Say who: the people it
  could be, the voice's best match first. Then yes or no to each line, with
  the same answers and keys as on the recording's page (Yes, No, Not sure
  skip, Hear again, Back one line, The rest are all, Stop here). Nothing
  changes until the one button at the end, and one Undo takes it back. The
  page then goes on to the next speaker by itself.
- **Checked lines are shown.** A line a person has heard and answered for
  carries a tick in the transcript, each named speaker shows "3 of 13 lines
  checked", and the top of the page counts "N of M lines checked by a
  person" for the whole recording. It is a count for people and holds
  nothing back.
- **A named speaker can be checked.** A speaker who already has a name goes
  straight to yes or no over the lines nobody has checked. The lines
  answered no leave that speaker and become a new speaker with no name, to
  name next.
- **"I can't tell who this is."** For a voice nobody can place, often a
  line or two left over when everyone else has a name: the speaker keeps
  the app's label in the transcript and in exports, leaves the list of
  things left to do, and is counted apart ("2 lines nobody could place").
  It can be named later. A new audit row, Speaker left without a name,
  holds the count of its lines and nothing else.
- **A speaker left over remembers who it is not.** After you answer no to
  some lines of a speaker, that person is offered last for the lines left,
  with "you said these lines are not theirs".
- **No answer on this page names every line of a speaker any more.**
  Choosing the voice's best match starts the yes and no like any other
  name. The three samples with "not this voice", and Lines in doubt, The
  check's proposals and Done as steps of this page, are gone from it; the
  classic page, under Tools, keeps the check's proposals, the lanes, zoom
  and Swap two speakers.
- **Mended: a page opened in a window of its own was squeezed into a
  narrow strip.** Open in a window (the Speakers page, and the Clips,
  Summary, Chat and Details tabs of a recording) hides the menu at the
  left, but the page still kept the menu's narrow column and sat inside
  it. The page has the whole window again. An older fault, found while
  walking this release.
- How the app tells speakers apart is unchanged. The officers' names and
  distances from the cameras' files on each line are the next piece, and
  are not in this release.

## v1.285.1, 2026-12-16

```
Models: unchanged
Database: unchanged
```

- **Mended: "Someone new" showed as "S" in the list that asks who a speaker
  is.** On a recording's page, the last row of that list read "S" where it
  should read "Someone new". A layout rule written for the named rows (a
  key, a dot, the name, the facts, a play) also caught this row, which has
  no dot and no play, and put its words in the dot's narrow place. The row
  has its own rule again. The fault dates from v1.260.0; the row worked
  all along, and only its words were cut.

## v1.285.0, 2026-12-16

```
Models: unchanged
Database: unchanged
```

Not sure, skip. From the maintainer's look at naming line by line on the
server: the flow works, and a person needs a way past a line when it is
hard to tell who is speaking.

- **A third answer, Not sure, skip (S).** It sits beside Yes and No in the
  box that plays a speaker's lines. A skipped line stays as it is, under
  the app's label with no name, and the app moves on to the next line.
  Back one line takes a skip back like any answer.
- **Hear the skipped lines again.** Before the one button, the box says how
  many lines were skipped and offers to play just those again, with the
  same three answers. A voice is often easier to place once more of it has
  been heard.
- **A skip is not a no.** A no tells the app that a person said the line is
  not that speaker, and closes the Speaker check's suggestion for the line.
  A skip records nothing: a suggestion for the line stays open, and the
  line comes up again when that speaker is next named.
- **The counts say so.** Under the answers: "4 yes · 1 no · 2 skipped · 6 to
  hear". Who next? says what was left under the speaker just named: the
  lines answered no, the lines skipped, the lines not heard.
- The rest are all (the person's) does not take a line that was heard and
  skipped.
- The audit row "Speaker named line by line" gains one count, the lines
  skipped. Still counts only, never a name.
- The count before the one button now puts each number beside the lines it
  is about: the lines given and how many of them were not heard, then the
  lines that stay and how many of those were skipped.

## v1.284.0, 2026-12-15

```
Models: unchanged
Database: migrates
```

Naming a speaker line by line. Staff were confused because naming one
speaker put the name on every line the app had sorted under it, and the app
sorts wrongly often enough for that to matter. How the app tells speakers
apart is unchanged; what changes is where a name goes. Drawn first as
`docs/spec/mockups/phase-5-which-lines-and-notices.html`. This is the first
of three pieces; the Manage speakers page and the officers' names from the
cameras' files follow. The database gains one column (migration 0130);
nothing already stored changes.

- **A name goes on the lines you answer for.** On a recording's page, say
  who a speaker is and a small box, "Lines for" that person, opens beside
  the transcript. The app plays each of the speaker's lines in turn, the
  transcript follows, and you say Yes (Y) or No, someone else (N). Hear
  again (Space) plays the line once more; Back one line takes an answer
  back. The two answers stay in one place while the lines change.
- **One button, and nothing before it.** "Give N lines to" the person
  (Enter) gives the name to the lines answered yes and to no others. The
  lines answered no keep the app's label, to be named next. One Undo takes
  the whole naming back. Cancel or Esc changes nothing, and a person typed
  in as new is only added once a line is given to them.
- **Stop here and The rest are all.** Stop here leaves the lines not yet
  heard under the app's label. The rest are all (the person's) gives them
  every line not yet heard; the line above the transcript then says how
  many were not heard and points at Correct multiple lines.
- **Who next?** After a naming the box lists the speakers still without a
  name, the one just left first with the lines answered no, each a press
  from the same two steps.
- **Three quiet notices** that speakers are the app's best guess: beside
  the Speakers, in the list that asks who a speaker is, and after lines
  were given unheard.
- **The list that asks who a speaker is has no foot.** Its sentence that a
  name went on every line is no longer true, and its two links are not
  needed where every line is answered for. Correct multiple lines stays
  above the transcript. A speaker with a single line is named as before,
  with the question before a join.
- **The Speaker check follows your answers.** A proposal waiting on a line
  you answered, yes or no, is closed as settled by a person's own answer,
  counted apart from accepted and dismissed on the Speakers page; Undo
  brings it back. The check proposes nothing again for a line a person
  said yes to.
- **Checked lines are kept, not yet shown.** For each line the app now
  keeps whether a person answered for that line itself: a yes line by
  line, a line given singly, lines ticked in Correct multiple lines, one
  accepted proposal. The count comes to the Manage speakers page in the
  next piece. Nothing is filled in for the past.
- One new audit row, counts only and never a name: "Speaker named line by
  line".

## v1.283.0, 2026-12-15

```
Models: unchanged
Database: migrates
```

Correcting who said a line, and the voice learning from it. From a staff
report: one speaker the app had made turned out to hold two people, and
naming it had put both under one name with no easy way back. Drawn first as
`docs/spec/mockups/phase-5-some-lines-and-joining.html`. The database gains
one column (migration 0129); nothing already stored changes.

- **Correct multiple lines.** A new button above the transcript, beside
  Manage speakers, and a link at the foot of the speaker lists. Step 1:
  tick each line that has the wrong speaker, whoever it is under; hold
  Shift and press a second line to tick every line in between. Step 2:
  say who said them: a new speaker with no name yet, somebody new,
  somebody already on the recording, or somebody in the case. The lines
  move in one change, the speakers they left keep their other lines, and
  one Undo puts them all back.
- **Nothing joins unasked.** On the recording page, choosing a name that
  is already a speaker on the recording now asks which you mean: only
  this line is theirs, several lines are theirs, or the two speakers are
  one person and should be joined. The line and both voices can be heard
  first, and nothing changes until you answer. Until now the two joined
  at once. The Speakers page merges as before.
- **This line is not (the speaker's name)** is the new wording of the link
  at the foot of a speaker's list, and that line's own list now starts
  with "A new speaker, not named yet".
- **A correction teaches the voice.** Where the office remembers voices
  across a case and the voice listens on the recording's type, the app
  listens again to the speakers whose lines were moved, about a quarter
  of a minute after the last change, and learns each voice afresh from
  the lines they hold now. A known person's voice from that recording is
  replaced; a new speaker's voice is kept for when they are named. A
  speaker needs three clear lines of two seconds or more; with less, what
  was learnt from that recording is set aside rather than kept wrong. A
  quiet line under Undo says what the voice is doing and what it did,
  and offers **Listen again** when it could not listen. The Speakers
  tab's "How the voice was learnt" says when a voice was learnt again
  after a correction, and who corrected.
- **Undo no longer makes a voice forget a whole recording.** Undoing a
  one-line move used to drop everything the person's voice had learnt
  from that recording. Now the voice is forgotten only where the person
  has no line left there; otherwise it is learnt again from the lines
  they hold.
- **Mended in passing:** undoing a one-line move treated the speaker the
  line had gone to as though it had been renamed back, which could
  rewrite the wording of waiting speaker proposals and move a kept voice
  to the wrong name.
- Two new audit rows, counts only and never a name: "Speaker changed on
  several lines", and "Voices listened to again" (or "Voices not listened
  to again").

## v1.282.0, 2026-12-15

```
Models: unchanged
Database: unchanged
```

The Panel's menu in groups. No page is renamed, moved or removed, and no
setting is added, removed or renamed. Drawn first as
`docs/spec/mockups/phase-1-panel-menu-groups.html`.

- **The settings pages stand in four groups** under Settings, where they
  were one list of fifteen in the order they were built: Transcription
  (Transcription defaults, Speakers, Notices), AI assistant (AI assistant,
  Vision, Templates), Cases (Case settings, Incidents, Documents) and
  Office (Features, Limits, Sign-in and directory, Email, Appearance,
  Audit settings).
- **When the whole menu fits in the window, every group is open.** That
  is so on a tall monitor.
- **When it does not, the groups you are not in fold to their names.**
  That is so on a laptop. Press a name to open it. On a laptop ten links
  used to be below the foot of the screen; now it is one to five, the
  Help links first.
- **A folded group shows a number** when a change inside it is waiting in
  the tray or a request is waiting for an Admin.
- The count of requests or reports waiting for an Admin is drawn in the
  app's colour for waiting, so it stands apart from a count of changes.
- The menu no longer jumps to the page you are on when that link was
  already in view.

## v1.281.0, 2026-12-15

```
Models: unchanged
Database: unchanged
```

The Panel's three long pages. Nothing these pages do changes, and no
setting is added, removed or renamed; how they are laid out does. Drawn
first as `docs/spec/mockups/phase-1-panel-long-pages.html`.

- **Audit log.** On a laptop the filters are one line (the two dates, the
  actor, the category) with the other five under "More filters", which
  says how many are in use and stays open while any is. Nine boxes one
  under another had put the first row of the log below the foot of the
  screen. On a wide monitor all nine stay in the pane on the left.
- **Audit log.** A row opens to its details when pressed, where every
  row's details had always stood open and doubled the page. "Open every
  row's details" opens them all and stays chosen while you turn the
  pages.
- **Templates.** Each of the templates is one line until pressed, with
  its box, Save and Reset inside. An "On this page" list stands on the
  right. A template whose wording is no longer the shipped one is marked
  "edited". "Add template" is a button that opens its form. After a
  Save the page comes back with that template open.
- **Installation.** Five small cards by subject (Address and network,
  Storage, Transcription, Backup, Mail) in place of one list of 25 rows.
  Four rows are named in plain words: "Compose profiles" is "Optional
  parts switched on", "Engine network" is "Network the engine is on",
  and the service's two rows are "Service address" and "Graphics card".
  The Operator address is shown once, under Mail.
- **Installation.** Each card has a fold, "Their names in the
  environment file", which gives the name of the line behind each
  value. A line of that file set to nothing now reads "not set".
- The shared record takes GIDEON's copy at rules version 2026-12-15.3
  (GIDEON's own nightly timer; nothing of this app's moves).

## v1.280.0, 2026-12-15

```
Models: unchanged
Database: unchanged
```

Finding your way round the Panel. Nothing the Panel does changes, and no
setting is added, removed or renamed; where things stand on its pages does.
Drawn first as `docs/spec/mockups/phase-1-panel-finding-your-way.html`.

On every Panel page:

- **The Panel's menu stays in view** while the page scrolls. On a laptop
  the menu is longer than the screen, so it scrolls by itself and opens
  with the page you are on in view. On a wide monitor all of it shows.
- **One width for every page.** A page grows to 1,700 pixels and stops.
  Status, Queue, Reports, Installation and Maintenance had stopped at
  1,100, and the rest ran the whole of a wide monitor. Status now shows
  four cards across on a wide monitor, not three.

On the long settings pages:

- **Headings.** AI assistant, Limits, Documents, Case settings and Email
  show their settings under headings, and the list beside the page, "On
  this page", follows the same headings.
- **AI assistant** has three parts: What is switched on; The engine, where
  the engine's five rows now stand together (two had been at the top of
  the page and three at the very bottom); and Rarely changed, a fold that
  holds the eighteen answer caps, time limits and reading sizes. On a
  laptop the page is about half as long.
- **A fold never hides a change.** Its line says how many settings it
  holds and whether any is changed, and it opens by itself while one of
  them is waiting in the tray.

On the Email page:

- **Each message is one line with its name.** Press it to see its subject
  and body. A message whose wording has been changed is marked.
- **Mail not set up is said once**, at the top, with the command that sets
  it up, `./transcribe add mail`. The same sentence had stood under 21
  rows. Everything on the page is then closed and folded, and every value
  is kept.

One fault mended with it: with mail not set up, two switches on the Email
page stayed open though they could send nothing (Preservation copy mail,
and Attach the Preservation copy). They close with the rest.

No model and no package changes, and the database does not change.

## v1.279.0, 2026-12-15

```
Models: unchanged
Database: migrates
```

A recording the recogniser could not follow says so, and stops repeating
itself. On one office's car cameras, with music playing in the car, over
half the words of the transcript were one phrase or another written again
and again.

**Only a recording that is badly hit is touched.** The service counts
first. Where over a quarter of a recording's words are back-to-back
repeats, and at least a hundred words are, it acts. (The hundred is for a
short clip where somebody really does say one thing over and over.) On
every other recording nothing changes at all: no word
left out, no mark, no new line on any page or export. On the office's 102
transcripts by Qwen3-ASR the count picks out the three car cameras (56, 53
and 35% repeats) and nothing else; the next highest is 15%.

On a badly hit recording:

- **A repeat is shown once.** The line says "repeated 9 times, shown once",
  and the other eight are left out of the transcript.
- **A stretch the recogniser was unsure of is marked**, "audio not clear,
  words uncertain", with a dotted rule down its lines. Nothing is removed.
  A stretch is about 45 seconds where at least half the words could not be
  placed in the sound.
- **A notice over the transcript** says what was done: "The audio was not
  clear for much of this recording, and the recogniser repeated itself. 37
  repeats are shown once and 53 stretches are marked. Listen before relying
  on a marked line."
- **Details** has one new row, Doubtful words, with the counts.
- **The text and Word exports** carry the notice and the same marks.
  Captions carry the words and no marks.
- **Summary, Chat and Search** no longer read the repeats, because they are
  no longer in the transcript.

What this does not do: it does not recover what people said under the
music. It makes the transcript honest and short.

**A transcript already made does not change.** Open the recording and press
Process again to have it written under the new rule.

Recordings made in the app are not touched; Whisper writes those.

The quarter and the hundred are fixed figures, not settings. The counts behind it are in
`docs/research/doubtful-words.md`.

The transcription service is 0.10.0. Its image is rebuilt by the upgrade;
no package and no model changes. The database gains one column on a line
of a transcript (migration 0128), empty on every line there is today.

## v1.278.0, 2026-12-15

```
Models: unchanged
Database: migrates
```

A backup the store refuses says why. On one office's server the backup
account on the store had expired; the store said so every night, and for
thirteen nights the app said only "target_unreachable".

- **The reason is kept.** The nightly backup, the weekly step and the
  Restore drill each open the store first. What the store says goes into the
  server's log, where `sudo journalctl -u transcribe-backup.service` shows
  it. Until now it was thrown away.
- **The page says why, in plain words.** The Backup card reads, for example,
  "failed Tue 02:00: the store says the backup account has expired". There
  are eight such sentences: the account expired, the key refused, the
  store's host key changed, the repository password wrong, no repository in
  the folder, the store's name not found, the store not answering, and one
  for anything else, which points at the server's log.
- **The Operator mail says it too**, in a line "What stopped it:". The words
  are fixed and never carry the store's name, its address or the account.
- **A new reason, `target_refused`**, for a store that answered and said no.
  `target_unreachable` is kept for a store that did not answer.
- **The Restore drill** fails at a step of its own, "opening the store",
  with the same sentence, where it had failed at its restore with no word
  of why.
- **"No successful Snapshot since"** gives the date once it is more than six
  days old ("since Wed 2 Dec"). The day's name alone read as last week's.
- **The Admin guide** lists each sentence with what to do about it, and its
  store set-up step now says the backup account itself must never expire.

The database gains two short columns on the Backup status row (migration
0127), for the cause of the last failed backup and of the last failed
drill. Nothing is filled in for the past: a failure recorded before this
Release shows its cause from the next run on.

This does not mend a refused backup. That is done on the store.

## v1.277.0, 2026-12-14

```
Models: unchanged
Database: unchanged
```

The Status page says at the top whether all is well, and each card carries
its own mark. From the same review of the Admin Panel. Nothing the page
reads has changed; how it tells you has.

- **One line at the top.** "All is well. Every part that is set up is
  working." in green, or "3 things need attention" with each one named, for
  example "Transcription service: Qwen3-ASR is not answering, so uploads
  wait". Press a name to jump to its card. Until now you read eleven cards
  to find out, and the first two could be all green while three others were
  red.
- **"Not set up:"** under it lists the optional parts this office has not
  added. A part that is not added is never counted as needing attention.
  The Backup is the one exception: off is red, as before.
- **The Pieces card is gone.** Each optional part's card has a mark beside
  its name instead: on, off, not installed, not answering, or needs
  attention (it answers, and something in its card is red or amber).
- **A part that is off says what that costs and gives one command**, for
  example on the Fast lane: "Recordings made in the app wait their turn
  behind uploads. The card has room for it. To add it, on the server:
  `./transcribe add fast-lane`".
- **One Fast lane command on the page.** The page gave two,
  `./transcribe add fast-lane` and `./transcribe fast-lane on`. Both still
  work on the server; the page names the first.
- **One name for each thing.** "AI assistant" and "Email" throughout, where
  the Pieces card said "Engine" and "Mail".
- **"Users without an email address"**, where it read "People", and
  pressing it opens the Users page showing them.
- The Backup card, when off, reads "No Backup target is named, so nothing
  is backed up", where it named a variable in the server's settings file.
- **Three groups, the working parts first:** Doing the work, Set up for
  this office, For reference. Versions and the Audit log check share one
  place, so the last row is not half empty.
- The page is about as long as before. The gain is that the top line
  usually saves reading the cards at all.
- The Admin guide's Status section is rewritten to match.

## v1.276.0, 2026-12-14

```
Models: unchanged
Database: unchanged
```

The Users page is a list, with one user's details opened when you press
their line. From the same review of the Admin Panel. Nothing a button does
has changed; where the buttons are has.

- **One line per user.** Their name, with the sign-in name small beside it;
  Admin or User; Active, Deactivated or Blocked; their space as a small bar
  ("10.4 of 50 GB"); and their last sign-in. A user with no email address
  has a small "No email" mark. With five people the old page was nearly
  three laptop screens long, and Quota and Last sign-in were off its right
  edge. Forty people now take a little over two, and every line fits.
- **Finding someone.** A **Find a user** box narrows the list as you type.
  Six chips above the list each show their count: Everyone, Admins, Blocked
  or deactivated, No email address, Never signed in, and Near their quota
  (80% or more of their space, where the bar turns amber). The headings
  User, Space used and Last sign-in sort the list.
- **Press a line to open that user's details.** On a laptop they float in
  front on the right and the list does not move. On a wide monitor they sit
  beside the list. Close, or the Escape key, shuts them.
- **Everything the old row held is in the details**, under six headings:
  About (email, role and where it comes from, last sign-in, unit), Space
  (the bar, their Workspace and cases, the quota, Raise for a while), Look
  (Open their Workspace, Activity, Access to their material), Account (Make
  an Admin, End sessions, Block), Their cases (Give their cases to, Delete
  data) and, for a Local admin, Local admin (password, email, delete).
- **Each red button says beside it what it does**, for example "They cannot
  sign in until an Admin lifts it." A button that cannot be used is greyed
  with the reason beside it in words, where it had been in a tooltip.
- **Create Local admin** is a button at the top right that opens its form
  where the details open.
- **An action answers where you pressed it.** After Set quota, Block or any
  other, the page comes back with that user's details still open.
- The counts read "Workspace: Busy: 4 recordings, 4.0 GB" and "Cases: 41
  recordings, 9.0 GB", where the row read "4 in session" and "41 in cases".
- The Admin guide's Users section is rewritten to match.

## v1.275.0, 2026-12-14

```
Models: unchanged
Database: unchanged
```

The Admin Panel in plainer words, from the same review. Nothing the Panel
does has changed; what its pages say has. One fault is mended with it.

- **Status.** The page opens by saying what it is for. The Services card
  names each program for what it does, with its own name small beside it:
  "Web server caddy", "Upload receiver tusd", "Database postgres",
  "Transcription service whisperx". When one cannot be reached the row says
  why in plain words, for example "its name was not found on the network",
  and resting the pointer on those words shows the error itself. A card's
  line no longer repeats its heading ("Off: ..." under Backup, where it
  read "Backup: off: ..."), free space reads "13,721 GB", and "1 media
  job(s) running" reads "1 media job running". Each card says "Reading..."
  until its first answer, where it stood empty.
- **Users.** The small buttons say what they set: **Set unit**, **Set
  quota**, **Set email**. A person who has never signed in reads "Never
  signed in", and one line above the list says what that means. On each
  row **More** now comes first and **Block** after it. **Reassign** is
  under More on a line of its own, and its box has a label: "Give their
  cases to".
- **Every settings page.** The opening is two sentences and says where the
  tray is: at the top of the page. Help says "Users may" throughout, where
  it had mixed "Users" and "People". "At once." always comes first in a
  "When changed" line. The list of fixed rules at the foot is folded shut
  under its heading. In the Panel's menu, "Cases" under Settings reads
  **Case settings**, so that it is not taken for the app's own Cases.
- **A fixed rule corrected.** The list said spoken language uses "Whisper's
  own list". The Upload page offers Automatic, English and Spanish, and the
  rule now says so.
- **Queue.** A one-line opening, and an empty Queue says "No jobs yet. One
  appears here when a recording is uploaded."
- **Audit log.** A one-line opening, with the full list of what is never
  written one press away under **What is never written here**. The
  Category filter and column show plain names, for example "AI assistant"
  where they showed "llm". What is stored, and a filter link already
  saved, are unchanged.
- **Mended: the Audit log on a laptop.** On a screen 1,280 to 1,499 wide
  the filters stayed fixed at the top and slid over the log as the page
  scrolled, so the rows could not be read. They now scroll away with the
  page, and stay put only on a wider screen, where they sit beside the log.
- Reports and Templates say "applies at once", without "outside the tray".

## v1.274.0, 2026-12-14

```
Models: unchanged
Database: unchanged
```

The first change from a review of the Admin Panel: the Status page's card
for the transcription service says what an Admin needs to know, in the
order they need it.

- **The card is headed "Transcription service", not "WhisperX service".**
  Since v1.270.0 Whisper writes only a recording made in the app; the old
  heading said otherwise. A line under the heading says what the service
  does. The program itself, its folder, its containers and its commands
  keep their names: `./transcribe logs whisperx` is still the command.
- **The page now says whether Qwen3-ASR is answering.** Qwen3-ASR writes
  the words of every upload, and until now nothing on the Status page said
  whether it was up. The card's first three rows are the three of the box
  on Transcription defaults: **Uploads** (Qwen3-ASR), **Recordings made in
  the app** (the Whisper model, and whether it writes them here or on the
  Fast lane) and **Speakers** (Nemotron), each with a green "answering" or a
  red "not answering".
- **A model that is not answering says what that means and how to look.**
  For example: "not answering Qwen3-ASR. Uploads wait for it, and fail
  after half an hour. To see why, on the server: `./transcribe logs
  recogniser`".
- **The other rows in plainer words.** "In line: 2 job(s), 41 audio
  minutes" reads "Waiting: 2 in the line, 41 minutes of sound"; "Running
  now: transcribe, transcribing" reads "Working on now: one recording,
  transcribing"; "VRAM" reads "Card memory". The version, how long the
  service has run, the card's name, the Whisper model it holds, the
  measured speed and which programs may use it are still there, folded
  under **More about the service**.
- **The Fast lane card uses the same words**, and says that it writes the
  words with Whisper.
- **The same name wherever an Admin reads it:** the Versions card, the
  Installation page ("Transcription service", "Transcription service's
  card", "Transcription service token"), the help under Longest Recording
  and the list of fixed rules.

Drawn first as
`docs/spec/mockups/phase-1-status-page-transcription-service.html`. Two
things differ from the drawing, because the drawing was wrong about the
app: an upload waits half an hour for a stopped model before it fails (the
drawing said it fails), and the line counts each side of a two-sided call
(the drawing said "2 recordings"). The glossary's entry for the WhisperX
service, the specification (Phase 1 chapter 14), the settings catalogue and
the admin guide say the same.

Also in this Release: a test of its own for the service's speakers pass
over a whole recording (written after v1.273.0; no behaviour changes).

## v1.273.0, 2026-12-14

```
Models: unchanged
Database: unchanged
```

**Read this first if your office wrote a program of its own that uses the
transcription service.** The service no longer has pyannote, the older tool
for telling voices apart. A job that asks for it (`diarizer=pyannote`), or
sends a speaker count (`speakers`) or asks for voice vectors
(`return_speaker_embeddings`), is refused at once with a message that says
what to send instead. The app itself stopped sending all three in v1.270.0,
so for an office that uses only the app nothing that worked yesterday stops
working. The service's contract says a change like this should have a new
address (`/v2/`); it was made at `/v1/` on purpose, and ADR 0033 says why.
The service's own version is now 0.9.0.

- **No Hugging Face account, no terms to accept, no token.** Every model
  the app fetches is open. The install guide, the README and the
  transcription service's own guide no longer tell a new office to make an
  account, accept pyannote's conditions or create a token. If your notes
  from an older install say to, cross that step out.
- **The model fetch says nothing about a skipped model.** The line
  "skipped: no HuggingFace token" is gone, with the model it was about.
- **The transcription image is rebuilt at this upgrade**, because the
  service's own code is in it. The pinned packages are untouched, so only
  its last layers change. Both copies of the service restart, so upgrade
  when nothing is being transcribed.
- **The Status page** is as it was in v1.272.0: "Diarizer: Nemotron, up".

If your office gave a token in the past, three things are left on the
server and nothing reads them. The upgrade does not remove them, so that
going back to v1.272.0 finds pyannote working. When you are content, remove
them from the Install home, one line at a time:

```
sudo rm -f whisperx-service/secrets/hf_token
sudo sed -i '/^HF_TOKEN_FILE=/d' whisperx-service/.env
sudo rm -rf "$(sudo sed -n 's/^WHISPERX_MODELS_DIR=//p' whisperx-service/.env)/hf/hub/models--pyannote--speaker-diarization-community-1"
```

Then delete the token at Hugging Face (Settings, Access Tokens), signed in
as the account it belonged to.

What is given up for good, short of going back a version: a speaker count
given by the person uploading, and more than eight voices in one
recording. Neither has been offered since v1.270.0.

Transcripts made with pyannote in the past keep their record of it, on
Details, in exports and in the accuracy notice.

Not proven before your server: the service's tests and the app's run
without a graphics card. After the upgrade, upload one recording with
speakers and make one recording in the app with speakers, and check each
has its speakers.

## v1.272.0, 2026-12-14

```
Models: unchanged
Database: unchanged
```

The Status page and the install stop speaking of a speaker tool the app no
longer uses.

- **The Status page names one diarizer.** In the WhisperX service card the
  row "Diarizers" said "Nemotron up, pyannote not installed (no Hugging
  Face token at the pull)", which read as if something were missing.
  Nothing was: since v1.270.0 the app tells voices apart with Nemotron
  alone. The row is now "Diarizer" and says "Nemotron, up", or "Nemotron,
  not answering" when its container is down.
- **The install no longer asks for a Hugging Face token.** The token opened
  the gate on pyannote's model and nothing else. `./transcribe install`,
  `install --reconfigure` and `add transcription` no longer ask, and the
  install guide's section on the Hugging Face account is replaced by a
  short one saying none is needed.
- **A token your office already stored is left where it is**, in
  `whisperx-service/secrets/hf_token`. The app does not need it.
- **Two messages on a failed recording** no longer end "or choose the
  Whisper recogniser" and "or choose the pyannote diarizer". There is no
  other to choose; they now end at "Check that its container is running."

Not changed by this release: the model fetch inside the transcription
service. With a stored token it still fetches pyannote at each fetch;
without one it prints one line saying a gated model was skipped. That line
is expected and nothing is missing. Both go when the service itself is
tidied.

## v1.271.0, 2026-12-14

```
Models: unchanged
Database: unchanged
```

The Upload page no longer shows a field nobody could use.

- **The Speakers field is gone from the Settings card**, on the Upload
  files page and on Bulk transcription. It asked how many people were
  talking, as a hint for the older speaker tool (pyannote). Since v1.270.0
  the app tells voices apart with Nemotron, which counts them itself, so
  the field stood greyed for every office. Nothing takes its place.
- **The help says what the field used to.** The question mark beside Tell
  the speakers apart now ends: "The app counts the voices itself, up to
  eight."
- **A recording's Details tab** no longer says "Speaker hint: none". A
  recording that was given a hint in the past keeps its line.
- **On a narrow window**, the table of single files on the Upload page
  says "told apart" where it said "the app decides".
- The audit row for a submitted batch no longer carries a speaker hint for
  each recording, since there is none to record.

Nothing in the database changes: the hint an older recording was given is
kept where it is.

## v1.270.0, 2026-12-14

```
Models: unchanged
Database: unchanged
```

**Read this first if your office has no engine for the AI assistant, or had
left Recogniser at Whisper.** From this release every uploaded recording is
written by Qwen3-ASR, and Translate to English on an upload is written by
the AI assistant's engine. With no engine, the Upload page greys Translate
to English and says why, and an upload is transcribed in the language
spoken. An office that wants its uploads in English needs an engine: its
own model (`./transcribe engine local on`, from v1.269.0) or one it
already runs. Recordings made in the app are still written, and
translated, by Whisper.

The Transcription defaults page no longer offers two choices that had one
right answer, and says plainly what the app uses (ADR 0032).

- **Uploads are always written by Qwen3-ASR.** The setting Recogniser is
  gone. Qwen3-ASR has the words right far more often than Whisper, does not
  loop or make words up over silence, and keeps each part of a mixed call
  in its own language. Its model has been fetched by every install since
  v1.160.0, so nothing is downloaded. An office that had left Recogniser at
  Whisper, which was the default, has its next upload written by
  Qwen3-ASR. Nothing already transcribed changes, and each transcript
  still says what wrote it.
- **Whisper stays, for recordings made in the app.** A live recording is
  written while the person is still speaking, and that is Whisper's work.
  The setting Model is now **Whisper model for live recordings**, with the
  same two choices and the value your office already had. It is greyed
  while Live recording is off on the Features page.
- **Voices are always told apart by Nemotron.** The setting Diarizer is
  gone, and with it pyannote as a choice. The Upload page's speaker-count
  hint, which only pyannote used, stays greyed with its reason for now. The
  install's Hugging Face token question can be answered with Enter.
- **The page says what is fixed.** Transcription defaults opens with a box,
  "How recordings are transcribed here", that is not a setting. Under it
  are only the settings that can be changed, in two groups: those for
  every recording, and the one for recordings made in the app only.
- **Translate mixed-language Recordings to English automatically** is
  unchanged in what it does, and its words now say it for both kinds of
  recording: a mixed upload is put into English by the AI assistant's
  engine, line by line, with the words as spoken kept; a mixed recording
  made in the app is translated whole by Whisper.

Not tested: an upload in a language Qwen3-ASR does not cover. The Upload
page's language list is still Whisper's, about a hundred languages;
Qwen3-ASR's word timing covers eleven, English and Spanish among them. If
your office uploads recordings in another language, try one before relying
on it, and say what you find.

Left for later, each its own piece of work: taking the speaker-count hint
off the Upload page, the pyannote line off the Status page, the token
question out of the install, and Whisper's upload path and pyannote out of
the transcription service itself.

## v1.269.1, 2026-12-14

```
Models: unchanged
Database: unchanged
```

The figures for the Local engine, the model an office can run on its own
server for the AI assistant, are now measured ones. v1.269.0 worked them out
from the model's published size; on 2026-12-14 the model was run on a real
card and loaded with made-up requests, and this release puts what was read
in place of what was reckoned. An office on a Shared engine sees no change.
What was measured, and what was not, is in
`docs/research/local-engine-model.md` and ADR 0031.

- **The model is given slightly less of the card, so that it holds what the
  install says it holds.** The engine holds about 1.3 GB beyond the share
  it is told to keep within. The install now leaves that out when it works
  out the share: 0.64 of a 72 GB card where v1.269.0 wrote 0.66, which
  would have let the engine hold about 49 GB of the 48 it was given. The
  sum the install shows still comes to 48 GB: the model's 31, about 2 the
  engine holds beyond its share, and 15 of working room.
- **The room is said in truer words.** An hour of talk being read takes
  about 1.5 GB of working room, not 1.1, and the engine answers eight
  requests at once at most. A 72 GB card is now said to have room for
  "about 8 one-hour recordings being read at once, or one of six hours",
  where it said 12, and no card says more than 8.
- **Background work at once starts at 4 for every office.** v1.269.0
  started an office with its own model on a 72 GB card at 2, to leave room
  for people. A made-up busy day run both ways found 2 no better for the
  people waiting and about 70 percent slower for the background work: a
  piece of background work that is held back still holds one of the
  assistant's four lanes, and the lanes, not the card, are what people
  wait for. The setting is still there for an office to lower.
- **What to expect, from the test.** Nothing failed at any load; requests
  wait. On the share a 72 GB card gives, up to about eight people a minute
  each asking about an hour of talk waited half a minute to three
  quarters; at fourteen a minute a line formed and waits reached two to
  three minutes. The first start took about eight minutes, five of them
  fetching the model's 31 GB; a later start took about a minute and a
  half. The guides say so.
- **An office that turned the Local engine on under v1.269.0** keeps the
  share and the starting number that release wrote until it runs
  `./transcribe engine local on` again, which writes the new ones and
  restarts the model. Nothing breaks if it does not: the old share is
  about 1 GB more than the sum allows, and Background work at once can be
  set to 4 on the AI assistant settings page.

Not tested, and still reckoned: a real 72 GB card (the test ran on a 96 GB
card at the share a 72 GB card gives), transcription working on the card at
the same moment, a card to itself, and real Recordings through the app's
own summaries, chat and vision.

## v1.269.0, 2026-12-13

```
Models: unchanged
Database: unchanged
```

An office that runs Gideon Transcribe on its own, with no engine beside it,
now gets the full model for the AI assistant: the same one the office that
wrote the app uses. This is the second piece of ADR 0031. An office on a
Shared engine sees two changes only: a new setting, and its background work
giving way to its own people. No model is fetched by an upgrade: the Local
engine is off unless an office turned it on, and an `.env` that names the
small model keeps it.

- **The Local engine's model is the full one.** `Qwen/Qwen3.8-27B-FP8`,
  31 GB, pinned at a revision, in place of the small model that was put in
  to test the plumbing. The small one is still served when `.env` names it.
- **The install asks one plain question**: does this office run Gideon
  Transcribe on its own? `local` runs the model on this server, `shared`
  points the app at an engine the office already runs, `none` leaves the
  assistant off. One engine or the other, never both.
- **The model is sized to the card, and the install shows the sum first.**
  Beside transcription the engine is given all the card has left: the
  least card for everything is 72 GB, which leaves room for about twelve
  one-hour recordings being read at once. A card too small is told so and
  is offered `shared` or `none` only. The 48 GB card that held the small
  model does not hold the full one beside transcription.
- **A server with more than one card may give the model a card to itself.**
  The install lists every card and what is on it. A second card of 48 GB or
  more with nothing else on it can hold the model alone; the model is
  never split across two. The install proposes the place with the most
  room and the office may choose another. A card something else is using
  is never offered.
- **The Panel says which engine the office is on, and runs nothing.** The
  Status page and the top of the AI assistant settings page say which
  engine, what the office's own model holds of which card, and the one
  server command that changes it. While the office's own engine is in use
  the Status page also says how many answers are being written, how many
  are waiting, and how full the engine's working room is. A model left
  running while the Panel points at another engine is said in amber, with
  the command that stops it.
- **Engine address and Model name are greyed while the Local engine is
  on.** Changing engines is `./transcribe engine` on the server, because
  that is what also stops the model and frees the card.
- **Somebody waiting goes ahead of background work.** The app now sends
  its work in two lines. A chat answer, a summary asked for now and Test
  connection go ahead of the night's summaries, translation to English,
  comparisons and vision, both at the engine and for the assistant's next
  free lane. A request already being answered is never interrupted.
- **A new setting, Background work at once** (AI assistant page, 1 to 4).
  How many pieces of background work the app sends its engine at the same
  time. It starts at 4, which is what every installation did before; an
  office that runs its own model starts at the number the install worked
  out from its card. On the office's own engine a piece of background work
  is also held back while the engine says its working room is nearly full.
- **The guides.** The install guide's "The Local engine" is rewritten, the
  admin guide gains "Changing engines" and "How many people can use the
  assistant at once", and the picture of what each card opens is redrawn.

Not yet done, and said plainly: every figure in gigabytes is arithmetic
from the model's published size. No office has run the full model as its
Local engine, and the load test that replaces the arithmetic with readings
is the next piece. What the engine's container needs of the server's own
memory (40 GB is written) is an estimate too.

## v1.268.6, 2026-12-13

```
Models: unchanged
Database: unchanged
```

Two mends to the Local engine, the model an office can run on its own server
for the AI assistant. They are the first piece of ADR 0031, which gives an
office with no other engine the full model. An office on a Shared engine
sees no change.

- **Stopping the Local engine no longer turns the assistant off when the
  office has moved to another engine.** A model that is loaded holds its
  share of the card for as long as it runs, whether or not anyone asks it
  anything. An office that pointed the Panel at another engine and left its
  own model running had one command to free the card,
  `./transcribe engine local off`, and that command also cleared the Panel
  and turned the AI assistant off, whatever the Panel pointed at. It now
  looks first. If the Panel points at another engine, it stops the model
  and leaves the Panel and the assistant as they are. If the Panel points
  at the Local engine or at nothing, it leaves the app using no engine, as
  before. If the app does not answer, it stops the model, leaves the Panel
  alone and says the Panel could not be read. It says which it did, and
  what the card has free afterwards. `./transcribe engine`, which moves an
  office to a Shared engine and stops the Local one in the same step, says
  the same.
- **Clearing the Engine address works again.** Since v1.130.0 the rule that
  an engine must be in the building had also refused an empty address, so
  the stop command's clearing of the Engine address had not taken: the
  model name was cleared and the assistant turned off, and the address
  stayed. An empty Engine address is allowed and means no engine.
- **The Local engine schedules by priority.** Every request the app sends
  has carried `priority` 1 since v1.38.0. vLLM's description of that field
  says a priority other than 0 is an error on an engine that does not
  schedule by priority, and the Local engine was not started that way. It
  is now. Whether a call would in fact have been refused is not known: the
  engine's code, as far as it was read, passes the number through, and no
  office has run the Local engine since v1.38.0. With every request
  carrying the same number, the order is arrival order, as before.
- **A command that reads one setting.** `manage.py show_setting` prints a
  Panel setting and changes nothing, so it writes no audit row; the stop
  command uses it to see where the assistant points.
- The install guide, the admin guide, the specification (Phase 1 chapters 1
  and 10, where two sentences still said the app sends no priority) and the
  settings catalogue are brought in line.

## v1.268.5, 2026-12-13

```
Models: unchanged
Database: unchanged
```

A correction to v1.268.3, and three files renamed so that GitHub's dependency
scanner can read them. Nothing that runs changes. The upgrade builds the
three images of the transcription service again, with the same packages, so
it takes some minutes longer than usual.

- **v1.268.3 did not do what it said.** It set out to let GitHub's scanner
  read every package the transcription service's images hold, by naming each
  image's list of held packages in a line of another file. GitHub's scanner
  had stopped following such a line some time after September, so nothing
  new was shown to it. Worse, when the scanner next read the lists it lost
  the 150 packages it had been watching in one image and was left with 3.
- **The three lists take a name the scanner reads by itself.**
  `constraints.txt` becomes `requirements-held.txt` in each image's folder.
  The scanner reads a file with a name like that as a list of packages, as it
  always has two others here. The builds name the new file; no package and no
  version changes, and a rehearsal inside each running image on the office's
  server would change nothing.
- **GitHub looks only when asked.** Its scanner works from a copy of the
  lists, made by a job of its own, and that job has not started by itself on
  an ordinary change since 2026-09-17. The copy of the app's list was eleven
  weeks old, which is why the alerts about Django stayed open after v1.268.4
  until the maintainer pressed "Refresh Dependabot alerts" on GitHub
  (Security, Dependabot, the gear). Until GitHub's job starts by itself again,
  that button is pressed after any Release that changes a package list. Why
  the job stopped is not known. `docs/research/dependabot-2026-12-13.md` has
  what was seen and tried.
- **What to expect.** Once this Release is on GitHub and the button is
  pressed, the scanner should list the held packages of all three images and
  raise whatever is published against them. Those will be alerts about
  packages that are already there, to be read one by one as the 104 of
  2026-12-11 were. `SECURITY.md` and the notes are corrected.

## v1.268.4, 2026-12-13

```
Models: unchanged
Database: unchanged
```

The framework the app is built on moves to its mended version. Nothing looks
or works differently.

- **Django is the mended one.** Django, the framework every page of the app
  is built on, moves from 6.1.2 to 6.1.4: two maintenance releases that mend
  thirteen published flaws. On 2026-12-13 GitHub raised eighteen alerts about
  nine of them, the first it has ever raised against the app itself rather
  than the transcription service. Read one by one against the code, none
  could be reached. They need Django's map-data add-on, its admin site, its
  page cache or one text-shortening filter, none of which this app uses, and
  the one rated critical needs a database search on a name that holds a
  percent sign, where every name here is written in the code. Django moves
  all the same, because it is the part every browser talks to and the step is
  small. `docs/research/dependabot-2026-12-13.md` has the list.
- **One of the mends does reach the app.** A crafted file upload could be
  held whole in the server's memory, whatever limit was set. The app takes
  such uploads from signed-in people at a few pages (a path file, a Document,
  the Panel's logo); a Recording goes another way and was never affected.
  That is closed too.
- **Found while looking, and left open.** GitHub's scanner turns out to be
  reading an old copy of the app's package list, from before 2026-09-19. That
  is why it never warned about a package the note of 2026-12-11 found by
  hand, and why the alerts v1.268.3 was meant to bring have not come. The
  cause is not known; the note records what was seen.

## v1.268.3, 2026-12-11

```
Models: unchanged
Database: unchanged
```

GitHub's dependency scanner can now see every package in all three parts of
the transcription service. Nothing that runs changes.

- **The scanner sees what was hidden from it.** GitHub checks the packages
  this app is built from against a public list of known flaws, but for two
  of the three transcription parts it could only see the handful of packages
  named directly, not the hundred or so those bring with them. One line in
  each package list now points it at the full list.
- **Expect new alerts on GitHub.** They are about packages that were already
  there, not about anything this release adds. Each is read as it arrives,
  the same way the first 104 were
  (`docs/research/dependabot-2026-12-11.md`).
- **What to expect at the upgrade.** Two of the service's images are rebuilt,
  which takes some minutes longer than usual. They come out holding exactly
  the packages they hold today. If a build stops, the app keeps running on
  the images it had, and the message says what failed.

## v1.268.2, 2026-12-11

```
Models: unchanged
Database: unchanged
```

The image that fetches the models from the internet now trusts an up-to-date
list of certificate authorities. Take this release before the next time
models are fetched.

- **A mended list of trusted authorities for the model fetch.** When the
  server fetches models it checks that it is really speaking to the model
  site, against a list of trusted certificate authorities that comes with a
  package called certifi. The image held the list of July 2026, which still
  trusts authorities whose keys were later stolen. It now holds the newest
  list. The risk was narrow: it took somebody with those keys placed between
  the server and the model site at the moment of a fetch.
- **That image's packages are now written down.** The transcription
  service's image named nineteen packages and left the 114 those pull in to
  be whatever was newest on the day it was built, which is how the old list
  stayed unnoticed. All 114 are now held at exactly the versions the server
  ran today, so a rebuild gives the same image whatever day it runs. Nothing
  about transcription changes: every package but the one above stays as it
  was.
- **What to expect at the upgrade.** The service's image is rebuilt, which
  takes a few minutes longer than usual. This is the first build under the
  new list. If the build stops, the app keeps running on the images it had,
  and the message says what failed.

## v1.268.1, 2026-12-11

```
Models: unchanged
Database: unchanged
```

One package in the app moves to a mended version, and GitHub's list of
dependency alerts is written up.

- **The app's picture package is the mended one.** Pillow, the package the
  app uses to open and save pictures, moves from 12.3.0 to 13.0.0, which
  mends a long list of published flaws in how it reads a crafted picture. The
  app is the one place it opens something a person sends: the picture of the
  Map kept as a Document, and the frames of a Map timelapse. Reaching a flaw
  took a signed-in person posting a crafted picture on purpose, so the risk
  was small; it is now closed. Nothing looks or works differently.
- **The 104 dependency alerts, looked at one by one.** GitHub lists 104
  alerts against this repository. All are in the three images of the
  transcription service, which take sound and nothing else, load only their
  pinned models and run offline, so none can be reached from outside as the
  service is built. `docs/research/dependabot-2026-12-11.md` says why,
  package by package, and `SECURITY.md` is brought up to date.
- **One thing found and left open.** The image that fetches the models from
  the internet holds an older list of trusted certificate authorities, the
  one a critical alert is about, and GitHub cannot see it there because that
  image's indirect packages are not written down. It matters only at the
  moment models are fetched, and only to somebody placed between the server
  and the model site. Mending it changes how that image is built, so it waits
  for a release with the benchmark gate; the note records it.

## v1.268.0, 2026-12-11

```
Models: unchanged
Database: unchanged
```

Mending from a review of the code: nine faults found by reading it, and a
tenth the new tests turned up. None was seen to happen on the office's
server; each is a thing that would have gone wrong on a bad day.

- **A recording made in the browser whose page died.** Only the page could
  end one: Stop, or the message it sends as it closes. After a crashed
  browser, a flat battery or a dropped network the recording said
  "recording" for good, and a day later the nightly tidy removed its
  sound. The server now ends such a recording itself, two hours after the
  last sound reached it, and transcribes what it has. Two hours because a
  Pause looks the same from the server: a recording left paused for longer
  than that is ended too, with what was recorded before the pause.
- **Work that said "running" for good.** When a background job died twice,
  or failed in a way nobody had foreseen, the job was written off but the
  thing it was doing was not. A recording stayed "checking" and its
  owner's next upload was refused; one video stayed "preparing" and no
  video in the office was enriched overnight after it; a Preservation copy
  stayed "making" and the Delete waiting on it never ran. Each now ends as
  Failed, with Retry or Make again where the page offers one.
- **Questions on an incident page.** The task that answers them stopped on
  its first line, so a question asked about an incident waited for good.
  It has done so since v1.131.0. It answers again.
- **A transcription service that goes quiet for a moment.** Six seconds of
  silence, the length of a restart, failed every recording waiting or
  being transcribed, while the service kept its line and did the work
  anyway; each Retry then had it done twice. The recordings are now held
  for up to half an hour, one still in line saying "Waiting for the
  transcription service", and carry on when it answers.
- **Propose events on an incident.** A rename, an About paragraph, the
  Wall's order or the Incident clock changed while a run was reading were
  put back as they had been when the run began. The run now writes its own
  fields and nothing else.
- **A video's playback copy made four times at once.** For the later files
  of a batch, a check meant for a copy that never came asked for it again
  each minute while the first was still being made, all into one file and
  filling every media slot. One is made at a time.
- **Uploads refused while speakers were being checked.** The service
  answered nothing else while it read the voices of a recording, and the
  speaker separation did the same while it worked, so an upload met
  "Transcription is not available" and a waiting recording "Waiting for
  the diarizer". Both now do that work to one side and keep answering.
- **Database copies from old upgrades.** Every upgrade takes a full copy
  of the database first. They were removed, a week on, by the nightly
  backup's last step only, so an office with backups off, or with a backup
  that kept failing, kept every one for good. They are now removed on
  every run of the backup, whatever it does, and at the end of an upgrade.
- **Files nothing tidied.** The part of an upload already on the server
  when its recording was deleted; sound left in the transcription
  service's folder when it was stopped part way through receiving it;
  folders of stills left by a page that was cut off. Each is now removed:
  at once, when the service starts, and by the nightly tidy.
- **Downloading one clip.** The whole file was read into memory, up to
  three times, which a long video clip could not survive. It is now sent
  as it is read.

What to expect on the upgrade: the transcription images are rebuilt by
their code (the service is 0.8.2), with no model fetched and no change to
the database. Left alone, at the maintainer's word that the system is
internal: text that can reach the server's own log when a mail job fails.

## v1.267.0, 2026-12-11

```
Models: unchanged
Database: unchanged
```

A time in a summary or a chat answer that is not a link can now be pressed.

- **What went wrong.** On a recording's page, a time in a summary or in
  one of Gideon's answers is a link only when a line of the transcript
  starts in that very second. Any other time was left as plain text in
  square brackets, with nothing to press and nothing to say why.
- **What changed.** Such a time is now a link too, drawn in grey with a
  dashed edge so it is not taken for a checked one. Pressing it plays the
  recording from the time as written. Hover it and it says it was not
  matched to a line of the transcript.
- **What to expect.** Most of these times are a few seconds off their
  line, so the link lands beside it. The app does not guess which line was
  meant: where the answer wrote the wrong time altogether, the link plays
  from that wrong time, which is why it is drawn differently.
- **Unchanged.** Which times count as checked, the Word exports, and the
  chat on a case's page. A time past the end of the recording stays plain
  text, as there is nothing there to play.

## v1.266.1, 2026-12-10

```
Models: unchanged
Database: unchanged
```

The Panel's tray no longer lists a setting nobody changed.

- **What went wrong.** On a Panel settings page that has a list in a text
  box (Recording types and Speaker roles on the Cases page, and the lists
  and templates on other pages), pressing "Put changes in the tray" could
  put those lists in the tray as changed although nobody had touched
  them. Changing one number on the Cases page showed "3 changes waiting".
- **Why.** A browser sends the lines of a text box with a different
  line ending from the one the app keeps. The app compared the two letter
  for letter and saw a difference that is not there on the page.
- **Now.** The app keeps one kind of line ending and compares like with
  like, so only what was changed goes in the tray. A list that was
  applied the old way is read the same, so it no longer shows as "changed
  from default" when it is the default.
- **Nothing was lost.** Applying one of those lists before this mend
  changed nothing a person could see.

## v1.266.0, 2026-12-10

```
Models: unchanged
Database: migrates
```

Recordings under Recorded here can be sorted into folders, and the office
sets how long they are kept.

- **Folders, for sorting.** On My recordings, New folder (over the Recorded
  here list) makes a folder with a name you choose. The box on each row
  moves that recording into a folder. A folder's name over the list shows
  that folder alone. Each folder has Rename and Remove the folder.
- **Only sorting.** A folder does not change how long a recording is kept,
  who can see it, or where it is stored. Removing a folder deletes nothing:
  its recordings go back to "In no folder". The page says so.
- **Yours alone.** Nobody else sees a person's folders. A recording sent to
  a colleague is under Sent to you for them, as before.
- **Chosen before Record.** The New recording page gains "Save it in
  folder", with New folder in the same list. Default Dictation preferences
  gains "Save them in folder", for someone who files every recording in the
  same place.
- **One new Admin setting: "Recorded here: kept for".** On the Panel's
  Cases settings page, under Retention period: the days without use after
  which a recording under Recorded here is deleted. Until now these
  followed the Retention period.
- **Nothing changes at the upgrade.** The new setting starts at whatever
  the office's Retention period is now. Nothing is deleted sooner or later
  until an Admin changes it.
- **A warning before a lower number is applied.** These recordings have no
  Recycle bin. When an Admin lowers the number, the tray says how many
  recordings have already gone unused that long and will be deleted that
  night, before Apply is pressed.
- **The page says the number.** Beside Recorded here: "kept 30 days" (or
  whatever the office set), where it said "kept".
- **The audit log.** Making, renaming and removing a folder each write a
  row. Moving a recording between folders does not.
- **The database.** One new small table for folders, and a column on the
  recording and on the preferences for the folder chosen. Nothing existing
  is rewritten.

The glossary gains the term Folder, and says a Case is never called one.
The specification's line "One rule for the whole office, nothing new to
set" is amended.

## v1.265.0, 2026-12-10

```
Models: unchanged
Database: migrates
```

Each person can set how their New recording page starts.

- **A line at the top of the New recording page.** "Set default Dictation
  preferences. Changing anything below only affects this recording." The
  first four words open a box.
- **The box, "Default Dictation preferences".** Choose what you usually
  record (a dictation, a meeting in the room, a call on the computer),
  whether its memo or summary is written automatically, and the colleague
  it is then sent to. Press Save.
- **What it does.** From then on the page opens with those already
  chosen. Someone who dictates to the same assistant every time presses
  Record, talks, and presses Stop and send.
- **Only a starting point.** Anything changed on the page changes that one
  recording. The colleague's name is still checked when Record is pressed.
- **Yours alone.** Nobody else sees or sets a person's preferences, and
  there is no office-wide setting for them. Someone who saves nothing gets
  the page exactly as before.
- **When it can no longer be done.** If the saved colleague can no longer
  be sent recordings, the page says so and sends nothing by itself until
  another is chosen. If the office has the AI assistant off, the memo tick
  is greyed and what was saved is kept for when it is back.
- **Where.** From Record now only. A recording made inside a case opens as
  it always has.
- **The audit log.** Saving writes a "Dictation preferences saved" row
  with the choices made.
- **The database.** One new small table, a row for each person who saves
  their preferences. Nothing existing is rewritten.

The glossary gains the term Default Dictation preferences. The guide's
paragraph on Add to a case, run into the one before it in v1.264.0, is its
own paragraph again.

## v1.264.0, 2026-12-10

```
Models: unchanged
Database: migrates
```

A recording made from Record now can be sent to a colleague by itself once
it is finished.

- **A second tick before Record.** Under "When the recording is
  finished:" there is now **Then send it to**, with a box for one
  colleague's name. Under it the page says exactly what they will get, by
  email and on their My recordings page. It is not ticked unless you tick
  it or type a name.
- **The name is checked first.** Pressing Record checks the colleague
  before the microphone is asked for. A colleague can be sent to once they
  have signed in to the app, the same rule as Send to.
- **Two ways to stop.** While it records, the button reads **Stop and
  send**, with **Stop, do not send** beside it to keep that one recording
  to yourself.
- **You can leave.** After Stop and send the page says the recording is
  safe on the server and that you can leave. It is sent once it is ready:
  once its memo is written, if that was ticked too.
- **On My recordings.** While it waits the row names the colleague and
  offers **Do not send**. Once sent it reads "(sent by itself)" beside
  their name, with Take back as always.
- **Nothing is sent unless everything is there.** If the transcript or
  the memo cannot be made, if the colleague can no longer be sent
  recordings, or if the recording ended any way other than your own Stop
  and send (the page closed, the longest recording reached), nothing goes.
  Home says so with the reason, and so does the row, until you press
  **Got it** or send it by hand.
- **The audit log.** The "Dictation sent" row says when the app sent it by
  itself, and still names the person who chose the colleague.
- **Where it is offered.** From Record now, for a recording kept on its
  own. A recording made inside a case does not have the tick.
- **The database.** Two new columns on recordings and one on the record of
  each sending. Nothing existing is rewritten.

The specification's Phase 3 had Send to as a press after the recording,
with its words read in a dialog; that is amended at the maintainer's word:
the colleague can be named, and the words read, before Record.

## v1.263.0, 2026-12-10

```
Models: unchanged
Database: migrates
```

A recording made from Record now can have its memo written automatically.

- **A tick before Record.** The New recording page has a new part above
  the Record button, "When the recording is finished:", with one tick:
  **Automatically write and include the memo**. For a meeting or a call it
  says summary. It is not ticked unless you tick it.
- **What it does.** With the tick on, the memo is written as soon as the
  transcript is ready, exactly as if you had gone to My recordings and
  pressed Write the memo. There is nothing to come back and press.
- **What you see.** The page says what Stop will do, beside Record and
  while recording. On My recordings the row says the memo is being written
  automatically, then "written automatically" under Open the memo.
- **If it cannot be written.** The row says "It could not be written
  automatically." beside the Write the memo button, to try again by hand.
- **Where it is offered.** From Record now, for a recording kept on its
  own. A recording made inside a case does not have the tick. If the
  office has the AI assistant off, the tick is greyed and says why.
- **The database.** One new column on recordings. Two older database
  steps are also made safer: a brand new installation could not have
  built its database once this column existed. An installed office is not
  affected by that.

The specification's Phase 3 said no summary is written at the end by
itself; that line is amended at the maintainer's word: it is written only
when the person ticked it before recording.

## v1.262.0, 2026-12-10

```
Models: unchanged
Database: unchanged
```

The New recording page says to record responsibly, in plainer words, and
lands in the right place when you stop.

- **A notice across the top.** The New recording page now opens with:
  "Record Responsibly: This application does NOT notify users that a
  recording is in progress. Please follow local policies and specific laws
  that govern consent to record." It shows from Record now and from a
  case's Record, whatever is being recorded, and goes once the recording
  has stopped. There is nothing to tick; the app still asks for nothing
  and refuses nothing.
- **The three choices, said simply.** Dictation: "Dictation from this
  computer." Meeting or interview in the room: "Record several people in
  the same room." Call or meeting on this computer: "Records a virtual
  meeting from platforms such as Teams, Zoom, or any other virtual meeting
  occurring on this computer." What each one does has not changed.
- **Two lines taken off the page.** The line under the choices about where
  the recording is kept, and the line above Record about the server and
  the longest recording. Nothing they described has changed: a recording
  still ends by itself at the office's longest length (180 minutes as
  shipped).
- **After Stop, My recordings.** A recording made from Record now opened
  Home when its transcript was ready. It opens My recordings again, with
  the new recording on top marked "Just recorded", so it can be played and
  sent from there.
- **The Send to email's link.** The email a colleague gets says the
  recording is under Sent to you on their My recordings page, but its link
  opened Home. The link opens My recordings.

The specification's Phase 3 said the app shows no warning about what to
record; that line is amended at the maintainer's word.

## v1.261.3, 2026-12-09

```
Models: unchanged
Database: unchanged
```

A word on the picture no longer has a good path file flagged.

- **What went wrong.** When path files are added, the app compares the
  unit inside each file with the camera name it read off the video's
  picture, and flags a file where the two differ. On some videos what it
  read off the picture was a plain word printed there, not a unit. A word
  can never match a unit number, so the right file for that video came
  back **Flagged** every time.
- **What changed.** The comparison is made only where the name read off
  the picture has a number in it. A plain word is left out of it.
- **Still flagged.** A file whose unit differs from a real-looking unit on
  the picture, say 5540 against 9082, is flagged as before.

## v1.261.2, 2026-12-09

```
Models: unchanged
Database: unchanged
```

The Map draws path files added while it is open, and "Unassigned" is no
longer a camera's name.

- **The Map after Add path files.** When path files were added with the
  Map open, the new cameras appeared in the list and on the strip but not
  on the map itself: no path, no marker. They showed only after the page
  was reloaded. The map now redraws as the Add box closes, and moves to
  take the new cameras in. The line above the map and the number on the
  Map tab follow as well.
- **Trails after a note.** For the same reason, once a note was kept from
  the Map the coloured trails stopped following their cameras until the
  page was reloaded. They follow again.
- **"Unassigned" names nobody.** Some exports write the word Unassigned
  where the officer's name would be, for a camera no officer was assigned
  to. The app showed that word as the camera's name and offered it as a
  speaker's name. Such a file now names nobody: the camera goes by its
  unit, or by its video's title where the file has no unit, and the word
  is not offered for a speaker.
- **Nothing to add again.** Path files already on the server are read
  again by themselves within a few minutes of the upgrade.

## v1.261.1, 2026-12-09

```
Models: unchanged
Database: unchanged
```

A path file named in local time is no longer flagged against its video.

- **What went wrong.** When path files are added, the app checks the time
  in each file's name against its video's clock and flags a file that sits
  over an hour away. It read the name as a UTC time only. Most cameras'
  exports name their files that way, but some name them in the local time
  the camera shows. For a case from such an export the name and the clock
  agreed to the minute, yet every file whose video already had a clock
  came back **Flagged**, and a flagged file that is not ticked **Add
  anyway** is not added.
- **What changed.** The check now reads the time in the name both ways, as
  UTC and as it is written, and flags a file only when neither is within
  an hour of the video's clock. A file from another day or another hour is
  still flagged.
- **What to do.** Path files that were flagged for this reason and not
  added have to be chosen again with **Add path files**; the app did not
  keep them. Nothing already on a map moves.
- **Not changed.** Where a video has no other clock and is placed by its
  file's name, the name is still read as UTC.

## v1.261.0, 2026-12-09

```
Models: unchanged
Database: migrates
```

An Admin's Enrich now takes a video's waiting summary with it.

- **The summary is written as its video is done, not at night.** A video
  uploaded with **Write each recording's summary tonight** ticked has a
  summary waiting for the overnight window. When an Admin pressed
  **Enrich now** on it, the vision work ran by day but the summary still
  waited for tonight, so the row said Enriched with vision while the
  Summary tab said Written tonight. The summary now follows its video: as
  soon as the vision ends it is written, from the words and the vision
  together. The same holds when an Admin allows a request for vision now.
- **One at a time, as at night.** No more of these are being written at
  once than **Summaries at once overnight** allows (one as shipped), the
  next starting as one finishes, and none is handed over while the engine
  is away. A video whose vision could not be done has its summary written
  from the words alone, as at night.
- **What the pages say.** While its vision runs the case row reads
  "summary after its vision" and the Summary tab "Written as soon as this
  video is enriched with vision"; once the vision is done and another is
  being written, "summary in its turn" and "Written next, in its turn".
  The box that asks before Enrich now says the summaries follow. The case
  page's count of summaries tonight, and the pill, count only the ones the
  night will write.
- **What does not change.** A summary whose video no Admin enriched by day
  still waits for the night, and so does every call's. A summary already
  waiting for tonight on a video an Admin enriched before this release
  waits for tonight as before.
- The database gains one column (migration 0122); nothing is rewritten.

## v1.260.3, 2026-12-09

```
Models: unchanged
Database: migrates
```

Accepting a proposed event puts its note on the right line, and an event
whose note is removed waits again.

- **The note goes on the line the words were said on.** Accept was
  putting the note on the line above, about half the time. The assistant
  gives each event the time printed beside the line it read, and that time
  is in whole seconds: a line that starts at 1:23.7 is printed as 1:23,
  and 1:23.0 is still inside the line before it. Accept now finds the line
  that carries the words the event rests on, and falls back to the time
  only when no line nearby carries them (an event resting on something
  seen, for instance). Events already waiting are put right as they are
  accepted; no run has to be made again. A new run keeps each event at its
  line's true start.
- **Remove the note and the event waits again.** An accepted event whose
  note was removed kept its green "accepted" mark and an "Open the note"
  link to a note that was gone, and kept the assistant from proposing
  anything at that moment again. Now, when the whole note is removed, the
  event goes back to waiting on the Proposed events tab and on the
  incident, with Accept and Dismiss as before. A note that is only changed
  leaves its event accepted.
- **A link to a note lights the line the note is on.** "Open the note" on
  a proposed event, a note on the Notes tab, a note on an incident's
  chronology and a hit on the Search tab could open the recording with the
  line above lit, for the same reason: the link's time was rounded and
  could fall before the line began. The link's time is now never before
  its line starts.
- **The migration** puts right the events left accepted with no note on
  their line before this release: they wait again. It changes no table.

## v1.260.2, 2026-12-08

```
Models: unchanged
Database: unchanged
```

The list that asks who a speaker is can be scrolled.

- **It no longer springs back to its top.** On a case with more people
  than fit, scrolling down the list threw it back to the top, again and
  again, so the names lower down could hardly be reached. Each turn of
  the wheel made the list measure itself afresh, and measuring let go of
  how far it had been scrolled. It now stays where you scroll it.
- **Scrolling stops at the list.** At the end of the list the wheel no
  longer carries on into the transcript behind it.

## v1.260.1, 2026-12-08

```
Models: unchanged
Database: unchanged
```

The list that asks who a speaker is floats in front of the page.

- **Nothing moves out of the way.** Pressing a speaker in the Speakers
  strip, a speaker's name on a line, or a line's **speaker** button opens
  the list in front of the page, beside what you pressed. Until now the
  list was put into the transcript under the line, so the lines below it
  jumped down and jumped back when it closed. The transcript now stays
  exactly where it is, on opening and on closing.
- **Where it sits.** Under the name you pressed where there is room, over
  it near the foot of the screen, always inside the window, scrolling
  inside itself when the case has many people. The line you pressed is
  outlined while the list is open, so it is plain which one is in hand.
- **The one-line list too.** **Only this line is somebody else's?** and
  **Back to the whole speaker** swap the two lists in the same spot.
- **From the Speakers tab.** **Name the next one** and **Name them** still
  bring the transcript to the first speaker without a name; the list then
  opens beside that line.

## v1.260.0, 2026-12-08

```
Models: unchanged
Database: unchanged
```

Naming a speaker in a transcript is one list, opened three ways, and it is
tied to the case's Speakers tab.

- **One list from three places.** On a recording's page, a speaker in the
  Speakers strip, a speaker's name on a line, and the **speaker** button on
  a line all open the same list: "Who is Speaker 1?", with how many lines
  are theirs and **Hear this speaker**. Picking names every line of that
  speaker on this recording. Until now the strip opened a rename box, a
  name on a line did nothing, and the button moved one line.
- **The case's people, best voice match first.** Inside a case the list
  shows the case's people. Where the app keeps voices for that kind of
  recording, the people whose voice can be compared come first, the most
  alike at the top, each with a few words and a bar: "sounds very like",
  "sounds a bit like", "hard to tell" or "does not sound like", and a
  **Hear** to listen for yourself. Everyone else follows by name under "no
  voice to compare yet". The words only put the list in order: nobody is
  named until a person picks. **Someone new** adds a person to the case.
- **One line only.** Opened from a line, the foot of the list has **Only
  this line is somebody else's?**, for a single line put under the wrong
  speaker, and **Back to the whole speaker** returns from it.
- **The page says what a naming did.** After a pick the line above the
  transcript says so: "Speaker 1 is now Pat Doe on this recording: 3 lines.
  Pat Doe is heard on 2 recordings in this case. 3 speakers left to name
  here.", with **Undo** and **See the Speakers tab**. For one line: "The
  line at 1:08 is now Speaker 4's. Pat Doe keeps 10 lines here."
- **From the Speakers tab to the transcript.** On a case's Speakers tab,
  **Name the next one** and **Name them** open the recording's transcript
  at its first speaker without a name, with the list already open. Until
  now they opened the guided Speakers page, which is still reached from
  **Manage speakers**; the tab's Decide and Hear it on that call buttons
  still open it.

Gone: the rename box under the Speakers strip. The list takes its place,
and **Someone new** is where a name is typed.

Not in this release: a kept voice for every kind of recording. A body
camera keeps none today, so its list is the case's people by name with no
words about voices; that waits on a trial by ear. Speaker suggestions and
its settings are untouched.

Checked: the whole suite, with new tests for how alike two voices are
said to be, the list's order, the line that says what a naming did, and
the tab's links. Seen locally in the browser on the practice case at 1366
by 768 and in both themes: the three ways in, the one-line link and back,
a pick, the line above the transcript, the Speakers tab changing with it,
and Undo. Not tried: the list on the office's own recordings, where the
first naming on a jail call is the proof that the order by voice helps.

## v1.259.0, 2026-12-08

```
Models: unchanged
Database: unchanged
```

Search and Proposed events each say what they do, a case of sound
recordings gets Proposed events, and the assistant reads a call as a call.

- **The Search tab says what Search does.** One small box under the search
  box, there before a search and after one: "Search is lexical: it finds the
  words you type, said or seen, anywhere in this case, and not what they
  mean. 'House' finds 'house' and 'houses', but not 'home' or 'apartment'."
  It takes the place of the long sentence that stood there before a search.
  Search itself is unchanged.
- **The Proposed events tab says what it does.** One small box in place of
  its two opening sentences: the assistant goes through the case's
  recordings and suggests moments that matter; type something in the box
  and it tries to find what you mean, not only the word, with an example of
  what it might find; keep a suggestion and it becomes a note on that
  recording. Neither box says anything about the other tab.
- **A case of sound recordings only has Proposed events.** Until now the tab
  needed a video in the case. It reads words, so a case of calls or
  interviews has it too: Propose events, the Look for box, Accept and
  Dismiss all work there. Documents, Incidents and Map still wait for a
  video.
- **Each recording is read as what it is.** Propose events used one
  instruction for every recording, written for a body camera (arrivals,
  commands, searches, the camera stopping). There are now four, chosen
  recording by recording from its Recording type: a Jail call or a Phone
  call for what is said about the case; an Interview for what was asked and
  answered and how it was run; a Body camera, or any other recording with a
  picture, as before; and any other sound recording for what carries
  weight. A case that holds all of them has each read its own way. An Admin
  can read and change each on the Templates page, where three new ones
  appear: **Proposed events: calls**, **Proposed events: interviews** and
  **Proposed events: other sound recordings**. A Look for run is unchanged:
  it still puts forward only what was looked for.

Looked at and left: making Search itself find other words for the word
typed. The Look for run already finds a thing by what it means, so Search
stays a search for words, and now says so.

Checked: the whole suite, with new tests for the two boxes, the tab on a
case of sound recordings, which instruction a recording is read under, and
a run over a camera and a call together. Seen locally in the browser on the
practice cases: both boxes, in both themes and at 1366 wide, on a case of
calls and on a case with video. Not tried: a real run by the assistant on a
case of calls, which the local practice app cannot make; the first one on
the server is the proof, and the lists of what matters on a call and in an
interview are a first wording for the office to correct on the Templates
page.

## v1.258.0, 2026-12-07

```
Models: unchanged
Database: unchanged
```

Three tidies: the way back from Manage speakers is at the top of the page,
Upload files is gone from Home, and My recordings lists a recording in one
place.

- **Done for now is where you can see it.** On the Speakers page it was the
  last thing on the page, under the player; on a laptop screen that is
  below the bottom of the window. It is now at the top right, beside the
  recording's name, with a few words saying where it goes. It takes you
  back to where you came from: the case's Speakers tab if you pressed Name
  them (or any other link) there, otherwise the recording's page, which is
  where it always went before. The step button called Back is unchanged.
- **Upload files leaves Home.** Outside a case there is no Upload files
  button in the column on the left any more. Transcripts of some files are
  Bulk transcription's job, and files for a matter are added from its
  case. Inside a case the button stays and reads **Add recordings**, the
  same words as the case's own button; both open the same page as before.
  Home's "This session" part, when empty, offers Bulk transcription. A
  finished batch's page offers **Add more to this case** or **Bulk
  transcription** where it said Upload more.
- **What this takes away.** A recording type (jail call, interview and the
  rest) can now only be given when adding to a case; Bulk transcription
  has no type picker. The Upload page with no case still works at its
  address, but nothing points at it.
- **My recordings lists a recording in one place.** A recording you made
  here and then added to a case used to stay in Recorded here, with the
  case's name in small words under its title, and was in the case as
  well. It now leaves the list, as an upload moved to a case always has.
  One line under the list says, for example, "3 recordings you made are
  in a case"; a press opens them with their case, Open, Send to and Take
  back, so nothing is lost and a recording can still be found from here.
- **Each part says how long it is kept.** A small label beside each
  heading: **kept** for Recorded here, **gone at sign-out** for Uploaded
  this session. The column on the left now describes My recordings as
  "Yours, and in no case"; it said "This session only, then gone", which
  was true of only half the page. Home's "N recorded here" counts the
  same list the page shows.
- **Checked.** New tests cover each change. Walked locally with made-up
  recordings at 1366 by 768 (the Speakers page in both themes, and at
  2560 wide; the rest in the dark theme): Done for now sits 132 pixels
  down where it sat 824, and leads back to the case's Speakers tab; the column shows Record now alone on Home and Add
  recordings inside a case; My recordings lists three recordings on their
  own and opens two under "2 recordings you made are in a case". Not seen
  on screen: Home's empty "This session" part (the practice account has an
  upload); a test covers it.

## v1.257.1, 2026-12-07

```
Models: unchanged
Database: unchanged
```

A person's card on a case's Speakers tab stays short and inside its edges
when many calls wait on their voice: the calls waiting, and the recordings
that taught the voice, are lists that open on a press.

- **Why.** v1.257.0 tidied the tab for a large case but missed the fault
  that was first described as the recording list bleeding off the cards.
  The check of that Release on the server found it: where the office
  remembers voices, a card's **Waiting** line wrote every waiting call by
  its whole name, one after another (23 calls on one card), and the line
  under it that says how the voice was learnt did the same. A call's name
  with no space or hyphen in it cannot wrap, so it ran past the card's
  edge, and the card grew several screens tall.
- **Waiting is one line.** The card says "**Waiting:** 23 calls sound like
  them". A press opens the calls as a list under the card: the call, the
  speaker on it, how strong the match is (high or medium), and whether
  another person is claimed for the same voice. Past eight calls the list
  has a find box. A press on a call opens its Speakers page at that
  speaker, where the match is decided, exactly as before.
- **How the voice was learnt is behind "print from N recordings".** That
  count on the card is now a press. It opens each recording that taught
  the voice, how (named by hand, matched by voice, or the case rule), when
  and by whom, and says that this is what Unlearn would undo. The line of
  running text is gone from the card.
- **No word runs past a card.** A long name with no space in it now breaks
  where it has to, on any person's card. In the two lists a recording's
  name is shown whole, on two lines when it must be; the drawing cut it
  short, but calls from one line share the start of their names and read
  alike when cut.
- **What did not change.** The card at the top that counts voices waiting,
  a card's menu, Unlearn and its confirm box, where a match is decided,
  and what is stored. Nothing is asked of the database that was not asked
  before.
- **Checked.** New tests cover a card with nine calls waiting and the list
  of how a voice was learnt. Walked on a made-up case of 72 calls with
  made-up remembered voices (23, 15, 8, 4 and 1 calls waiting, names of
  about 50 letters with no space): every card 202 pixels tall and nothing
  past an edge, dark at 1366 and 2560 wide and light at 1366.

## v1.257.0, 2026-12-07

```
Models: unchanged
Database: unchanged
```

A case's Speakers tab keeps its shape on a large case: it counts recordings
to name instead of voices, a person's card is a few lines however many
recordings they are heard on, and the recordings still to name are a table
you can search.

- **Why.** On a case with many calls the tab was hard to read. A person's
  card listed every recording they are heard on, one after another, each
  name cut short so they read alike, and every card grew as tall as the
  longest. The recordings with unnamed speakers were one long list at the
  foot. And the headline said, for example, "121 voices to name", which
  reads as 121 people when it is the same few people counted again on
  every call.
- **The headline counts recordings.** The line under the tabs now reads
  like "6 people are named in this case. 5 of 72 recordings have every
  speaker named; 67 still have a speaker without a name." The first card
  says **67 recordings to name**, with a bar for how many are done, and
  says of the speakers that they are counted recording by recording and
  are not a count of people. **Name the next one** opens the recording
  with the most talk; **See the list** goes down to the table.
- **A person's card is short.** It says "Heard on 38 recordings" in one
  line. Press it and the list opens under the card with the whole names, a
  find box, and the time of their first line on each; a name opens that
  recording there, as the old chips did. **Find a person** beside the
  chips narrows the cards.
- **Recordings to name is a table.** Each row has the recording, who is
  named on it so far, how many speakers are still unnamed, the minutes of
  talk, and **Name them**. It shows ten rows at a time, and can be
  filtered (nobody named, partly named), searched by title or by a
  person's name, and ordered by most talk, most unnamed or title.
- **Not changed.** What a card's menu does (rename, edit, merge, delete,
  unlearn, keep for a unit), the voice line, the alarms, the rule for one
  side of every call, the Numbers fold, and where a decision is made:
  always on the recording's own Speakers page, never on this tab. The
  pill on a recording's own page that says how many of its voices are
  still to name is also as it was; it counts one recording.
- **Drawn first.** The page was drawn with made-up data and put to the
  maintainer before it was built
  (`docs/spec/mockups/phase-5-speakers-tab-large-case.html`). Two phrases
  differ from the drawing so that they are true on a case that is not all
  calls: "recording by recording" where it said "call by call", and
  **Show who** where it said "Show the four".
- **Tried before the release** on the practice set-up, with a made-up
  case of 72 calls, 6 people and 67 recordings to name: the tab is half
  the height it was at a laptop's width, every card is the same height,
  nothing runs past a card's edge, and every control was pressed (the
  list under a card and its find box, the chips, the find boxes, the
  three orders, Show 10 more, Show all). Seen in the dark theme at 1366
  and 2560 wide and in the light theme at 1366. Not tried there: the card for voices that sound like
  someone, which needs remembered voices the practice set-up does not
  have; it is covered by tests.

## v1.256.0, 2026-12-07

```
Models: unchanged
Database: migrates
```

A long recording's English is no longer cut short, a Translation shows its
percentage while it is written, and a recording with lines left says why
and offers them again. The migration adds one small column and rewrites
nothing.

- **Why.** A long recording finished its Translation with "English for 86
  lines not written", and the page gave no reason and no button. The
  maintainer also asked to see how far along a Translation is, as a
  percentage that moves, on the case where the recording sits.
- **What had gone wrong.** The app gave each answer from the language
  model room for twice the size of the words it sent. But the answer also
  wraps every line in its number and its quotes, which for a short line
  costs about three times as much as the words themselves. So each answer
  ran out of room before its end. What it had finished was kept, the rest was sent again
  in pieces of the same size, and those ran out of room the same way. It
  was read from the run's own counts on the office's server and proven by
  cutting the same pieces again: the same number of calls, and 75 of the
  86 lines the same.
- **Every line gets its English.** Each answer now has room for its
  wrapping. Lines go thirty at a time instead of a hundred or so. What a
  first pass leaves is asked for again eight lines at a time, and what is
  still left one line at a time, with its neighbours for sense (when it is
  forty lines or fewer). A piece too big for the language model is halved
  instead of failing the whole run.
- **A percentage while it is written.** A recording whose English is being
  written says **English, 43%** with a small bar, on its row in the case,
  on its own page, on Home and in My recordings. The case's row adds the
  count ("304 of 708 lines"), and the figure moves by itself, about every
  half minute. A recording waiting its turn still says **English to
  follow**. Before this the case's row did not move at all unless
  something else on the page was being prepared.
- **When lines are left.** The recording's page says how many lines have
  no English and why, in plain words (left out of the answers, given
  nothing, given far too much to be a translation, or the run stopped
  part-way). Each such line is marked **No English**. **Show the first**
  takes you to the first one, and **Try these lines again** asks for them
  once more; before, "Translate again" was written in a pill that could
  not be pressed, and the button was on the Details tab (it is still
  there too).
- **For the recording that showed it.** After the upgrade its page will
  say "86 lines have no English" with the button beside it. Press **Try
  these lines again** once and they are written with the mended run.
- **Also in this Release: a file waiting its turn is not dropped by the
  ten-minute rule.** The rule removed any recording with nothing on disk
  ten minutes after it was made. Files are sent three at a time, so in a
  large batch or on a slow line a file could still be waiting its turn at
  ten minutes, and its recording was removed before its bytes arrived. The
  rule now leaves such a recording alone while another upload of its own
  batch is still arriving. Found by reading the rule on 2026-12-07; not
  seen happening.
- **Tried before the release** on the practice set-up, with a made-up
  call: the case's row moved from waiting to 42% to 73% to Ready by
  itself; the recording's page showed the bar, then the strip with its
  reasons when a run ended with two lines left; Show the first lit the
  line, and Try these lines again queued a run and cleared the strip.
  Seen in the dark theme at 1366 and 2560 wide. Not tried there: a real
  Translation by the language model, which the practice set-up does not
  have; the run's passes and counts are covered by tests.

## v1.255.1, 2026-12-07

```
Models: unchanged
Database: unchanged
```

An upload the app refuses before it starts says Refused, with the reason,
and no longer says it is uploading.

- **Why.** An upload over a person's storage space was refused, rightly,
  but its row went on saying "uploading" for ten minutes with nothing being
  sent. It also held the person's one batch open for those ten minutes, so
  a new upload was turned away with "You have a batch in progress". The
  maintainer met it on 2026-12-07: refused for space, the space raised, and
  the recording still said it was uploading.
- **Refused at once.** When the app refuses an upload before a byte
  arrives (over the storage space, the server low on space, over the size
  limit, an empty file, too many files in the batch), the recording is
  marked Refused there and then, with the reason the Upload page showed.
  Home, My recordings and the case show it as they show any refused
  upload, with the day it goes by itself and Remove.
- **The batch is not held.** A refused recording no longer keeps its batch
  open, so the next upload can start straight away.
- **Try again still works.** On the Upload page, Try again on a refused
  line asks the app again. If there is room now, the recording goes back
  to uploading and the file is sent; if not, it stays Refused with the new
  reason. If another batch has been started in the meantime, Try again
  waits for that one to finish.
- **Two audit rows the specification names are now written:** "upload
  rejected" at every such refusal, and "quota refused an upload" when the
  reason is the storage space.
- **Tried before the release** on a practice recording: refused, shown as
  Refused on Home, on the batch and in My recordings with its reason. The
  upload itself was not tried in a browser, since the practice set-up has
  no upload service; the hook's answers are covered by tests.

## v1.255.0, 2026-12-03

```
Models: unchanged
Database: unchanged
```

On the incident page, scrubbing through the cameras is a drag along the
strip, and a camera that is a second out is put right beside another
camera, tried and then kept. Also a small Undo on a Comparison's decided
claim.

- **Why.** Moving one camera was four small buttons behind More, with no
  word of which way was which, each saved at its press, and nothing to
  judge the move against. Scrubbing was a press on a lane and steps of five
  seconds, and a drag on a lane, where a hand goes to scrub, moved a camera
  instead and asked to confirm.
- **Drag to scrub.** The moment being played is a red line down the strip
  with a grip on the clock row and the time on it, to the tenth of a
  second. Drag the grip, the clock row or any lane and every camera moves
  with your hand; a press goes there. A hand over the lanes shows the time
  it stands at. Dragging on a lane never moves a camera now.
- **Smaller steps.** Left and Right step one second, with Shift five; comma
  and full stop step one frame. The transport carries the same six steps
  as buttons. Until now Left and Right stepped five seconds.
- **Closer in.** The strip's zoom gains 20 s. Zoomed in, the strip stands
  still while the line crosses it and turns the page when the line leaves.
- **Sync by hand.** Sync on a camera's tile puts that camera beside another
  that runs at the same time, with a box under the two:
  - **Play it round and round** plays 3, 6 or 10 seconds over and over
    with both cameras heard, and Sharp sound before and Next sharp sound
    move to a door, a shout or a radio breaking in.
  - **Earlier** and **Later**, a second or a tenth, with the question that
    says which to press; the square brackets do the same from the keyboard.
  - **The sound of each camera is drawn**, one above the other; drag the
    lower one sideways until its peaks sit under the ones above. One camera
    in each ear, for headphones, makes an echo plain.
  - **Nothing is saved until Keep.** The box says how far the camera has
    been moved and "Tried, not kept yet". Put it back undoes the try, Back
    to its clock tries where its own clock puts it, and Close or Escape
    leave the camera where it was and say so.
  - The camera's bar on the strip can be dragged while the box is open on
    it, and at no other time.
- **Sync by hand** stands on the Sync sheet and the Cameras tab where the
  four nudges stood. The transport's Sync still opens the Sync sheet, and
  the box reaches it by Other ways to sync it.
- **The sound pictures** are read from the sound the app already keeps for
  each recording, a few seconds at a press. Nothing is stored, nothing goes
  to the AI engine, and looking writes no audit row. A recording that keeps
  no sound says "No sound picture for this camera".
- **A small Undo under a decided claim** (the Comparison against the whole
  case). I agree is one press under a claim's mark, and the only way back
  was inside the box the mark opens. Undo now stands beside the decision.
- **Not seen before the release:** the sound pictures on real sound. The
  practice recordings keep none, so the pictures were tried with stand-in
  levels; whether a real door stands clear of the speech around it is for
  a try on a real incident.
- The Incidents tab's own wall is unchanged. No setting is added.

## v1.254.0, 2026-12-02

```
Models: unchanged
Database: migrates (0119, one empty column on a comparison; no data moves)
```

A Comparison's marks can be pressed, a person decides each claim, and
Compare again keeps what was decided. For a Comparison against the whole
case.

- **Why.** The marks were clean and still only something to read. A mark
  should account for itself, and the page should show what a person has
  concluded, apart from what the app proposed.
- **Press a mark.** A box opens under the claim: one sentence on why it has
  the mark, naming the recordings; one on what would change it; the moment
  to play first; and your decision. The sentences are built from what the
  comparison already counted, so a press costs no time.
- **Press a square.** A coloured square plays that recording's moment in
  the Preview window and shows its lines under the claim. An empty square
  (a recording that was not there) searches that one recording for the
  claim's words, as Search for it does.
- **The report's margin.** The page beside the claims carries a bar for
  each claim, in its mark's colour: pale while the mark is the app's, solid
  once a person has decided. A press goes to the claim. Chips over the page
  show each page of the report with a dot a claim.
- **Your decision.** I agree keeps the app's mark in your name. Decide
  otherwise gives the claim another mark with a few words of your own. From
  then on your decision is the claim's mark on the page, in the counts, on
  the Documents tab and in Comparison to Word, with the app's own mark kept
  beside it. One decision a claim, the last person's, with their name and
  the day. Undo the decision makes the claim the app's again.
- **How far you have got.** A line over the claims ("3 of 12 claims
  decided, 1 of them otherwise than the app") and the filters Not yet
  decided, Decided otherwise and To look at again.
- **Compare again keeps decisions.** A decision is kept where the claim
  comes back the same, or in nearly the same words (most of its words, on
  the same paragraph, and no "not", number or name changed; the box still
  shows the wording it was decided on). Where it comes back in other
  words, or the app's mark has moved, the claim says Look again and Still
  right keeps it; where
  the claim was not read this time, the decision is listed at the foot of
  the claims to read and drop. None is dropped silently. The same claim is
  told by its page, paragraph and words, never by the assistant.
- **The readings you make are kept too.** A reading made with This shows it
  or This says otherwise was lost at Compare again. It is now put back
  under the same claim, in your name.
- **Comparison to Word** prints a claim under its standing mark, the
  decision under the claim (who, the day, the mark, the app's mark where
  it differs, your words) and, for a claim decided otherwise, the readings
  the app's mark rested on. In short says how many claims a person has
  decided.
- **Tried on two real reports before the release**, by counts alone. A
  long report's claims are worded afresh at each reading: of 50 claims,
  15 came back in the same words, 16 in nearly the same words, 17 were
  asked about with Look again and 2 found no claim and were listed. A
  short report's claims came back nearly all the same.
- **Not carried:** a note on a claim and a dismissed claim are still lost
  at Compare again. A decision writes no audit row; it carries its own name
  and day, as a note on a claim does.
- Incident and camera Comparisons are unchanged. No setting is added.

## v1.253.0, 2026-12-02

```
Models: unchanged
Database: unchanged
```

A document Comparison's marks now say what was found. Not on camera becomes
two marks, a report's exact words stop hiding a match, and a claim with
nothing found is searched for.

- **Why.** Not on camera stood for three different things: nothing found,
  an officer telling it, and (a fault) a recording that did hold the thing
  under another word or in the officer's own voice. A mark that says a
  thing is absent when the words support it misleads.
- **Officer says so** and **Not found** take the place of Not on camera.
  Officer says so: the only thing found is an officer telling it, with the
  officer's words quoted. Not found: nothing said or seen was found for it.
  The app never proved a thing was on no recording, and no longer says so.
- **Another word for the same thing counts as shown.** A bag where the
  report says a satchel, a grey car where it says silver: the claim Agrees
  and prints both wordings under it (In other words; Apart only on the
  colour, the size, the make, a count by eye), so you judge. Until now such
  a row was dropped, and the claim could fall to Not on camera.
- **A conclusion is left out of the question.** That a substance was
  narcotics, or that a person resisted, is the report's judgement and no
  camera shows it. The recordings are asked what was done, said, seen or
  found; the claim shows what it was asked as and keeps the report's word
  beside it.
- **What an officer said is shown by the officer saying it.** A command, a
  warning or a question in the officer's own voice Agrees, marked The
  officer's own words. For every other claim an officer telling it is
  Officer says so, as the rule has been since v1.90.1.
- **Searched for before it is called Not found.** The app searches the
  recordings it read for the claim's words and other everyday words for the
  same thing, and the assistant reads the lines around what it finds. A
  Not found claim prints the words searched and what came of it.
- **Search for it.** On a Not found claim: the lines said and things seen
  that hold the words, the word itself first and near spellings after, each
  to play. Press a word off, or add one. On a line that settles it, This
  shows it or This says otherwise makes it a reading in your name and the
  mark follows; Take it off undoes it. It finds words, not meaning, and a
  reading made this way is lost at Compare again.
- **A new filter**, The report's words differ, lists the claims that carry
  a conclusion or agree apart on something.
- **Comparison to Word** prints the same: what a claim was asked as, the
  conclusion, what it is apart on, and An officer says so and Not found as
  two sections where On no recording was one.
- **Incident and camera Comparisons** gain the two marks, and a difference
  on a colour, size, make, count or wording alone now shows as Agrees with
  what it is apart on, where it was dropped. The officer's own words, the
  conclusion and the search are for a Comparison against the whole case.
- A Comparison made before this release keeps Not on camera until you press
  Compare again. No setting is added and the office's Comparison template
  needs no change.

## v1.252.0, 2026-12-01

```
Models: unchanged
Database: unchanged
```

The Admin's Maintenance page, made easy: start maintenance now, press days
in a calendar, scroll to the hours.

- **Why.** Scheduling a window meant typing a day and a time twice into
  fields each browser draws its own way, and there was no way to close the
  site at once.
- **Start maintenance now.** The first card on the page: choose how long,
  press Start now. The page asks first and says how many people are signed
  in, because a window started at once gives no warning. Give them 5 minutes
  starts it five minutes on, with a line counting the minutes down on
  everyone's page. A window started now always has an end and closes by
  itself.
- **A calendar you press.** Press every day you want; press again to take
  one off; hold Shift for every day in between. Several days make one window
  on each day at the same hours, each changed or cancelled on its own, and
  all of them are made or none.
- **Hours and minutes you scroll.** The start and the end are each two
  columns: turn the mouse wheel over one, or press a number. The minutes go
  in fives. Or press a length and the end moves for you. An end earlier than
  the start means the next morning.
- **A sentence says what will happen** before you press Schedule, and says
  what is wrong (a clash with another window, a start already gone) while
  the button waits.
- **Add time while a window is open:** 15 minutes, 30 minutes or 1 hour in
  one press, or End at a set time. These take the place of Change the end.
- Nothing changes for anyone who is not an Admin: who is held, the
  Maintenance page, the warning and sign-in are as v1.251.0 made them.

## v1.251.0, 2026-12-01

```
Models: unchanged
Database: migrates
```

Maintenance windows: an Admin closes the site for a set time, and everyone
else is told.

- **Why.** An upgrade, and the testing after it, had no way of telling the
  office beforehand or of keeping the site quiet meanwhile. Whoever opened
  the app in the last minute of an upgrade saw a bare browser error.
- **A Maintenance page in the Admin panel**, under Server. Give a start, an
  end and a short message, and press Schedule. Windows still to come can be
  changed or cancelled; one that is open can have its end moved or be ended
  at once. Each act is in the audit log.
- **While a window is open only Admins use the site.** Everyone else sees a
  page saying the site is under maintenance, when it is back, and the
  Admin's message. To sign in as an Admin, press Admin sign-in on that page.
- **Nobody is signed out and nothing is removed.** A person who was signed
  in is held at the page and taken back to where they were when the window
  closes. The time the window was open does not count towards the idle
  timeout, so nobody loses their recordings for having been kept out.
- **Work already started carries on:** Jobs in the Queue, a summary being
  written, an upload or a Live recording under way. A page left open is
  covered where it stands, and a Live recording is not covered until it has
  been stopped.
- **People are warned first.** From 24 hours before, a line across every
  page and on the sign-in page names the day and the hours. It can be hidden
  until the last hour. The 24 is a new setting, Maintenance warning, on the
  Sign-in and directory page. No mail is sent.
- **The window closes by itself at its end**, so a forgotten one cannot keep
  the office out. Move the end if you need longer.
- **A plain page for the minute the app is down.** At the end of an upgrade
  the front door now says Gideon Transcribe is being worked on, and tries
  again by itself, where it used to show a bare error. This changes the
  Caddy configuration and adds one folder Caddy reads from the checkout.
- `./transcribe upgrade` itself is unchanged: it needs no window and still
  waits for running work.

## v1.250.0, 2026-12-01

```
Models: unchanged
Database: unchanged
```

Comparison to Word for a whole case reads down the page, with stills.

- **Why.** The export was a table of six columns on an upright page, three of
  them long, so every row was a tall stack of narrow cells and the claims
  that matter looked like the ones that do not.
- **Now it reads down the page.** It opens with **In short**: the counts,
  and the claims that differ with the one moment to play first. Then the
  claims a recording says otherwise on, each in full: the report's own words
  with page and paragraph, each reading with why and the transcript's lines
  beside it. Then the claims the recordings agree on, a line a reading; the
  claims on no recording, a line each; and how it was read, last.
- **Every moment says how far into the recording it is** as well as its
  clock time ("6 Nov 2025 20:28:34 (3:24 in)"), so the video file alone is
  enough to find it.
- **Stills.** A still from the recording at the moment sits beside each
  reading that says otherwise, and one beside each claim the recordings
  agree on, cut as the notes export and the Timeline report cut theirs. A
  still is one frame and may not hold the whole of an act; the document says
  so. A call has none.
- **A claim you dismissed is left out** of the body and named at the end. It
  used to stay in the table marked "(dismissed)".
- **Two settings** on the Documents page: Stills in Comparison to Word (On)
  and Most stills in Comparison to Word (60). Past the limit the rest print
  without one and the document says how many.
- A comparison against an incident or one camera, and one made before
  v1.249.0, exports its table as before.

## v1.249.1, 2026-12-01

```
Models: unchanged
Database: unchanged
```

A report's row on the Documents tab keeps its buttons in the row.

- **What was wrong.** On a case's Documents tab the end of a report's row
  looked broken up: the line under Open, Download and More sat higher than
  the line under the rest of the row, and More dropped under the other two
  even on a wide screen. The row's last cell was itself laid out as a strip
  of buttons, and a cell laid out that way stops behaving as a cell of the
  table.
- **Now** the buttons sit in a strip inside the cell. The row has one line
  under it, and Open, Download and More stay on one line from 1440 wide.
  Under that they may fold, as they always could, so the table is not made to
  scroll sideways for them.
- **A long about pill is cut sooner on a mid-width screen** (under 1600
  wide), so a report about an incident with a long name still fits a laptop
  whose display is scaled to 125%. On a wide screen it is as long as before.
- The box ledger is merged with GIDEON's copy at rules version 2026-12-01.1,
  with our entry for this release.

## v1.249.0, 2026-11-30

```
Models: unchanged
Database: migrates
```

A Comparison against the whole case is one row per claim.

- **Why.** A whole-case comparison read the report against each recording
  alone and stacked what came back. On a case of 27 recordings that gave 194
  findings, 166 of them Not on camera: 21 claims said over and over, once for
  every recording that was pointed somewhere else. And a recording that
  showed another moment was read as a difference.
- **The claims are read off the report once**, and every recording is asked
  about the same list: it shows a claim, says otherwise, or was not there.
  A recording that was not there adds nothing.
- **A claim a recording speaks against is read once more** with every
  recording's lines together. A reading that holds another moment or another
  person is set aside; it stays under the claim with the reason, and a
  person can put it back, or set one aside themselves.
- **The Comparison page opens By claim**: the mark, the claim, a square for
  each recording read (shows it, says otherwise, set aside, not there), the
  one moment most worth playing, and, opened, each recording's moment with
  the record's lines beside it. By day and time and By recording list the
  same readings one a row. The shelf and Comparison to Word count and list
  claims.
- **Recordings of other days are left out** where the report writes its day
  and the case holds recordings on that day and on others; the page says so,
  and Change lists the case's days to tick. Recordings with no day on the
  clock are still read.
- A comparison made before this Release is drawn as it was until its
  Compare again. Comparisons against an incident or one camera are
  unchanged.
- Database: migration 0117 adds four columns to the comparison. Nothing is
  rewritten.
- Specification: Phase 13 chapter 4. Glossary: **Claim** added; Comparison
  and Comparison page amended.

## v1.248.0, 2026-11-18

```
Models: unchanged
Database: migrates
```

A transcript says it may contain errors, and names the models that made it.

- **The notice on every transcript now reads:** "Transcription is
  generated by an AI model (the model's name) and may contain errors.
  Confirm accuracy against the recording. This is not a certified
  transcript."
- **Where the speakers were told apart** it reads "Transcription and
  speaker separation are generated by AI models (both names) ...".
  A translated transcript keeps its translation notice and gains one
  sentence about the speakers.
- **On the transcript's page too:** the same notice stands in small
  type above the first line. Until now only the exports carried it.
- **Mended:** a transcript written by Qwen3-ASR went out saying
  "Automatic transcription by Whisper". The notice now names the
  model that wrote the words, and the one that told the speakers
  apart.
- Two new texts on the panel's Notices page, beside the Transcription
  notice, for an office to word as it sees fit. An office that wrote
  its own Transcription notice keeps it; the upgrade replaces only the
  wording that shipped.

## v1.247.0, 2026-11-18

```
Models: unchanged
Database: unchanged
```

Bulk transcription's download as Word or as text.

- **Download transcripts on the Bulk transcription page is a choice of
  two**, As Word (.docx) or As text (.txt): at the end of a batch,
  on **Download what is ready** while one runs, and on the rows of
  earlier batches. The same menu My recordings and a case have had
  since v1.242.0, and the same zips.
- **Mended:** while uploading was paused (transcription not
  answering, or the server low on space) the Bulk transcription page
  stayed at "Reading the batch" and never showed a finished batch's
  download. It now shows the batch and its download; **Transcribe
  more** waits until uploading is back.

## v1.246.0, 2026-11-17

```
Models: unchanged
Database: migrates
```

The Preservation copy's email, and one save between several owners.

- **A copy's owners are the case's owner and everyone marked Also an
  owner.** Each sees the copy in Archived and may download it; Remove
  now stays the owner's and an Admin's. A row with more than one owner
  says who they are.
- **The owners are emailed** when a case is deleted and its copy kept:
  how the case went, where the copy is and until when, and to save it
  to the client's file of record. A case the retention clock deletes
  is told the night it goes to the Recycle bin.
- **Saved once.** With several owners the message names them, says
  only one needs to save it, and carries a link, never the file. The
  first to download it is recorded for everyone to see; after that
  **Download again** asks first. **Mark as saved** is for someone who
  saved the zip straight from the message.
- **Reminded each night** until somebody has taken it: the nightly
  email lists the copies not yet saved with their days left, and tells
  the others once when somebody has taken one.
- **Attach the Preservation copy** is a setting on the panel's Email
  page, Off after the upgrade. On: the zip is attached when the message
  goes to one person and is no larger than **Largest Preservation copy
  attached** (20 MB). **Preservation copy mail** (On) turns the message
  and the reminder off altogether.
- A copy with nobody to tell is told to the Operator address by name.

Three settings, one message whose wording an Admin may edit, six new
columns. This is the last of the three releases of the Preservation
copy.

## v1.245.0, 2026-11-17

```
Models: unchanged
Database: migrates
```

A Preservation copy when a case is deleted, and Archived.

- **Delete no longer leaves nothing.** When a case is deleted, by its
  owner, by an Admin or by the retention policy, its Preservation copy
  is made first and kept after the case has gone. The case itself is
  deleted as before and cannot be brought back. This is On after the
  upgrade; an Admin can turn it off (**Preservation copy at
  deletion**, on the panel's Cases page).
- **Archived**, a fourth tab on the Cases page after the Recycle bin:
  the copies of cases that are gone for good. Each row says when and
  how the case was deleted, what the copy holds and when it was made,
  the day it is kept until, and whether it has been downloaded, with
  **Download** and **Remove now**. The owner sees their own; Admins see
  everyone's.
- **Kept for 30 days**, counted from the day the case was gone for
  good, then removed by the nightly sweep whether or not it was
  downloaded. An Admin sets the number (**Preservation copy kept**, 1
  to 365).
- **Delete case** says so in its question. A case whose copy is up to
  date goes at once; otherwise the copy is made first, the Details tab
  counts it and offers Stop, and keep the case, and the case is deleted
  when the copy is ready. If the copy cannot be made the case is not
  deleted, and the owner may try again or delete without a copy.
- **The Recycle bin** has a Preservation copy column: the copy made
  the night the retention policy deleted the case, to download while
  the case waits. A restored case keeps its copy; a wiped case's copy
  goes to Archived.

Two settings, one new table, four new columns. Not in this release:
the email to the owner and the nightly reminder; that is the next one.

## v1.244.0, 2026-11-17

```
Models: unchanged
Database: migrates
```

The Preservation copy: a whole case's work as one zip of Word
documents, for the client's file of record.

- **On the case's Details tab**, above Delete case: **Make the
  Preservation copy**. It is made in the background, the page counts
  the documents as they are done, and you can leave the page. When it
  is ready: when it was made, by whom, how many documents, how large,
  and **Download**. Save it to the client's file of record.
- **What is in it.** A first page that says what the copy is and what
  it holds; each recording's transcript with its summaries and chats;
  the case chats; the notes and the chronology; each incident's
  chronology, memo and comparisons; pictures of the map and timelapses
  saved to the case; a record of the clips; a list of every uploaded
  recording and document; the people and names; and the activity
  record.
- **What is not.** The recordings and reports that were uploaded, which
  the office holds already and which the copy lists; and the clip
  files, which the copy records and which can be cut again. A recording
  made in the app is in the copy, since nothing else holds it.
- **Word documents.** Each is the same file Export to Word gives, so a
  transcript in the copy has the same pages and line numbers as one
  already exported and cited from. PDF was tried first and set aside:
  the free tool that makes one numbers a transcript's lines differently
  from Word.
- **Kept, and told when it is behind.** The last copy made stays on the
  case until one is made again. When something in the case has changed
  since, the part says "behind the case" and offers Make it again.

One new table (the copies made). No setting, and nothing new in any
image. Not in this release: making a copy when a case is deleted,
keeping it afterwards, and mailing it to the owner; those are the next
two.

## v1.243.0, 2026-11-16

```
Models: unchanged
Database: unchanged
```

The Incidents tab once an incident is made.

- **The ticks clear themselves.** Once Make the incident has made
  the incident, the ticked cameras, the name and the clock line are
  cleared on the tab, so coming back finds a clean desk. A span set
  by hand stays. If the incident could not be made, nothing is
  cleared and the page says so. Add the ticked clears them the same
  way.
- **The built incidents are a row across the top.** Incidents on the
  day shown is one row of cards, newest first, each with Open, On map
  and Add the ticked; as many as fit, the rest behind "and N more",
  and Every day for the whole case. The incident just made is first,
  marked New. The small count in the top row and the panel at the
  bottom right are gone.
- **Clear the ticks is at the tick boxes.** A row at the head of the
  tick boxes says how many are ticked and holds the one Clear the
  ticks. The top row keeps Make the incident alone.
- Your incident has the room the old panel took, so its own Make the
  incident is in view; its reading-cost bar, which had lost its
  shape, is drawn again.
- The lists of incidents said "newest first" over an oldest-first
  order; they are newest first now.

## v1.242.0, 2026-11-16

```
Models: unchanged
Database: unchanged
```

An Admin can delete any clip, and many transcripts download as Word.

- **Deleting a clip.** An Admin may now delete any clip they can
  reach, in a case they are not on as in somebody else's recordings.
  Until now an Admin could save a clip in somebody else's case, see it
  on their own Clips page with a Delete button, and never remove it:
  the delete was refused and the page reloaded without a word. The
  audit row names whose material it was. Adjusting, renaming and
  rendering again stay with the people on the case.
- **A refusal is said.** When a clip cannot be deleted or rendered
  again, the page now says why instead of reloading as if nothing had
  been pressed.
- **Transcripts as Word or text.** On My recordings, each batch's
  Download transcripts, and a new Download all transcripts at the top
  of the page, ask As Word (.docx) or As text (.txt). A case offers
  the same on its Recordings tab and its Details tab. Either way it
  is one zip with one file per recording; the Word files are the same
  documents Export to Word gives on a recording's own page, one audit
  row each.
- Unchanged: the batch page's own button, Home's Ready to download and
  the sign-out dialog still give text.

## v1.241.1, 2026-11-13

```
Models: unchanged
Database: unchanged
```

The Map page's bar shows as many presses as fit.

- v1.241.0 put the six presses (Note here, Note on all shown, Within a
  circle, Save a picture, Save a timelapse, Tidy names) on the bar only
  when all six fitted, which takes a window about 1,800 wide. On anything
  narrower all six stayed behind More, with room on the bar for several
  of them.
- The bar now holds as many as fit on its one row, in that order, and
  More holds only the rest. With all six on the bar there is no More.

## v1.241.0, 2026-11-13

```
Models: unchanged
Database: unchanged
```

A timelapse of the Map, and More unfolded.

- **Save a timelapse.** On the Map page, a GIF of the ticked cameras moving
  over a span of the clock: 15, 30 or 60 seconds long, in two sizes, with
  the time of day, the day and the scale under every frame. The box starts
  filled in; the span, the length, the size and what is drawn can be
  changed. The page draws the frames (keep it open; about a minute and a
  half for a 30 second GIF) and the server joins them with the tool it
  already cuts clips with. Nothing new is installed.
- **Kept on the Documents tab**, with the pictures of the map, marked
  Timelapse, about the incident shown when there is one. It moves on its
  own page and downloads as the GIF. Each download is written to the audit
  log.
- **More unfolded.** The Map page's presses (Note here, Note on all shown,
  Within a circle, Save a picture, Save a timelapse, Tidy names) sit on the
  bar itself wherever the window is wide enough, and fold back behind More
  where they would not fit on one row.

## v1.240.0, 2026-11-13

```
Models: unchanged
Database: migrates (0112, a catch-up that places cameras from their path files; no new table)
```

An incident places an in-car video from its path file.

- **The fault.** An in-car video whose path file carries the unit's own
  clock was right on the case's clock and on the Map, and wrong on an
  incident: it stood at the incident's start, "Not synced yet", so it played
  minutes out of step with the body cameras beside it. An incident had
  never read a path file's clock.
- **From its path file.** A camera is now placed from that clock as the
  incident is made, as a camera is added, on Sync all, and when a path file
  is added later to a video already in an incident. The pill reads "From
  its path file" and the camera counts as synced. A camera's controls gain
  a **From its path file** press.
- **What stands.** A place from the picture's clock, by sound, by hand or
  from the file's time is never moved by a path file.
- **A better guess.** A camera with nothing to go by but its file's name
  starts at the minute in the name, still marked "Not synced yet", not at
  the incident's start.
- **At the upgrade** the cameras that stood at the app's guess and have
  such a file are placed once.

## v1.239.1, 2026-11-13

```
Models: unchanged
Database: migrates (0111, a catch-up that counts the stored months again; no new table)
```

Two figures on the Usage page, put right.

- **The AI assistant's bars are what people asked for.** Vision's own work
  on videos, a call for every stretch of picture described, every part of
  a Digest and every camera clock read, was counted under Other and
  swamped the rest. It is now given in one sentence under the bars, and
  Speaker suggestions has a bar of its own.
- **The typical wait runs from a file's arrival.** It had begun when the
  transcription job was made, which is after the file has arrived and been
  prepared, so it read as seconds.

The months already counted are counted again once for these figures,
where the server still holds what they were counted from.

## v1.239.0, 2026-11-13

```
Models: unchanged
Database: migrates
```

The Panel says how much the office uses the app.

- **A Usage page in the Panel,** after Queue: the hours and recordings
  transcribed, the people and the cases in a month, the typical wait, the
  parts of the app by how many people used each, the AI assistant's calls
  and failures, the disk and how fast it fills, and what went wrong.
- **Counts only.** Never a recording's or a case's name, a word that was
  said, a question that was asked, or who did anything. Opening the page
  writes no audit row.
- **Counted each night and kept,** one small row a month, so removing a
  case or sweeping the audit log does not lower a month already counted.
  The first count is made at this upgrade from what the server holds;
  months that had already ended are drawn lighter and may be low.
- **Copy the figures** gives a few lines of plain words to paste where you
  choose. The app sends them nowhere.
- Search in a case, the Map and Bulk transcription are counted from this
  upgrade: the app kept no record of them before, and keeps only a mark
  until the month's count is final.

The migration adds two small tables and makes the first count. The box
ledger takes GIDEON's v0.3.197 entry and answers it.

## v1.238.0, 2026-11-12

```
Models: unchanged
Database: unchanged
```

The player says what the camera's own file says was happening.

- **One line between the picture and the words,** kept in step as the
  recording plays: the time of day, the lights and the siren while they
  are on, an in-car unit's speed, whether a body camera had been activated
  yet, standing still or moving, and who was near.
- **Who was near** is the officers within 50 metres at that second; where
  none was, the nearest and how far; or that nobody else was. An officer's
  own cameras never count.
- **"Not yet activated: no sound"** through the minute a body camera keeps
  before the officer presses record, which is why there is a picture and
  no words.
- **Wherever the player opens,** at the maintainer's choice of the two
  ways drawn: a note, the chronology, the Map, a comparison, chat, Search.
  It is the file's own record, not a description of the picture, so it is
  not kept to chat and Search as the Seen rows are.
- **It never invents.** No path file, no line: the player is as it was.
  Where the camera had no position, it says so and names nobody.

After a jump to another part of a recording the line shows the time alone
for a moment, until that part has been read.

## v1.237.0, 2026-11-12

```
Models: unchanged
Database: unchanged
```

Naming a speaker: the officers who were there come first.

- **Here when this was said.** Opened on a line of a recording whose camera
  has a path file, the speaker picker now puts first the officers who were
  there at that moment: the camera's own officer, then each officer whose
  camera was within 50 metres, nearest first, with how far away each was.
  Until now it listed every officer of the case by name, which in a large
  case is thirty and more.
- **The rest follow, nearest first,** under "Elsewhere, from the cameras'
  files".
- **A speaker already on the call, or a person already in the case,** who
  was there carries a pill saying so.
- **It orders and says how far; it names nobody.** The app still matches no
  voice to an officer, and the choice stays yours. An officer's own second
  camera never counts as someone near.
- Where the camera had no position at that moment, the recording has no
  path file, or a speaker is being named as a whole and not on a line, the
  list is as it was.

## v1.236.0, 2026-11-12

```
Models: unchanged
Database: unchanged
```

Search finds what the cameras' own files record.

- **A new kind in a case's Search: Readings.** Type "lights", "siren",
  "activated", "muted", "brakes", "bookmark" or "stood still" and every
  such moment in the case is listed under its recording, marked "Camera's
  file", with the time of day in its words. There is no assistant in it:
  the list is exact and complete.
- **Narrow it by officer or unit.** "hale lights" is one officer's lights;
  a unit's number finds that unit's readings.
- **Who was near is on the line.** For the lights, the siren, a camera
  being activated, a bookmark and the crash sensor the reading says who
  was within 50 metres at that moment, or that nobody was and who was
  nearest. So an officer's name also finds the moments that officer was
  near.
- **Each hit is a moment to press:** its time opens the recording there,
  the play button plays it where you are, and "on the map" shows where the
  camera was.
- A path file added later is found at once, since the readings are worked
  out from the files when the search is made. A case with no path file
  shows no Readings.

Underneath, the chat's sheet (v1.235.0) and Search now take a reading's
words from one place.

## v1.235.0, 2026-11-12

```
Models: unchanged
Database: migrates (0109, one field on a memo and on a comparison; no data moves)
```

Asking the chat about the cameras themselves: the lights, the siren, when
a camera came on, and who was near. From a trial on the office's own case.

- **A reference that opens.** Asked when an officer's lights came on, the
  chat gave the right time and a reference that opened nothing: it had
  been told the time of day and left to work out the moment in the
  recording. Each reading it is given now carries its reference, ready to
  copy.
- **Seconds, not minutes.** That question had read ninety transcripts in
  six parts and taken nearly three minutes. One small step now sorts each
  question in a case with path files: one the cameras' own files answer is
  answered from them in a single call, with no transcript read. The line
  under the answer says "Read the cameras' own files".
- **Who was near is worked out, not guessed.** Asked who was nearby, the
  parts of the answer had argued with each other, by name. The app now
  works out who was within 50 metres at the moment of the lights, the
  siren or a camera being activated, and who was nearest beyond that, and
  writes it on that reading, by officer and unit. An officer's own body
  camera and car camera are not "someone nearby".
- **Read in parts, the files go once.** A question that needs what was said
  and the files reads the transcripts in parts as before; only the step
  that joins the parts is given the files. That step never names its
  parts, whatever the question.
- **A case with no path file** is asked nothing more than before. Asked
  about lights or a siren, it now answers that no camera in the case has a
  file that records it.
- **A path file added later.** An incident's memo and a comparison with a
  report are given the cameras' files when they are written, and had no
  way to say one arrived afterwards. Each now says when a camera's path
  file was added, replaced or removed since, with the offer to write it
  again. Nothing is rewritten by itself.

Not proven until tried on the office's case: how well the sorting step
sorts. A question sorted wrongly to the files is read whole in the same
turn, so the cost is a second, not the answer.

## v1.234.0, 2026-11-12

```
Models: unchanged
Database: unchanged
```

What the camera showed, in the player, only from a chat answer or a search.

- **Playing a moment from a note shows the words alone.** The player (the
  Preview) had listed the picture's descriptions as "Seen" rows in among
  the spoken lines whoever opened it. At the maintainer's word it now does
  so only when opened from a chat answer's reference or from a Search hit.
- **Everywhere else it is the lines alone:** a note's time, the Notes page,
  the case's chronology, the Map, a comparison, a proposed event or a
  finding, the speaker picker and the Voices place.
- **Unchanged:** inside a chat reference's or a Search hit's player; the
  hover on a chat reference; Search's Seen hits; the recording page's
  Find; a video's Summary and its camera references; the incident
  chronology's events that came from what a camera showed.

This amends chapter 5 of Phase 7, which had put the descriptions among the
lines of every Preview.

## v1.233.0, 2026-11-12

```
Models: unchanged
Database: migrates (0108, a catch-up that reads saved case chat answers again; no new table)
```

A case chat's times that did not link, and two things the street map's
first day on a server showed.

- **A list of quotes under the recording's name links.** In a case chat the
  assistant names the recording in a sentence, then lists what was said
  beneath it, one quote to a line with a bare time, and often goes on in a
  new paragraph without naming the recording again. Only the sentence's own
  times were links; the rest were plain text. A recording's name is now
  carried down the answer: a bare time takes the nearest recording named
  before it on its line, and otherwise the last one named above.
- **What still stays plain,** on purpose: a time beside "Recordings 4 and
  5" spoken of together, a time before any recording has been named, and a
  time the recording does not hold. The app's own opening line about
  recordings read from the transcript alone lends its names to nothing.
- **Answers already saved are mended once, at this upgrade.** Only the
  bracket of a bare time changes; no other word of an answer is touched. An
  incident's chat, whose bare times are the incident's clock, is left
  alone. One row in the audit log counts what was mended, with no word of
  any answer.
- **A street map fetch closed at a question leaves nothing behind.** It had
  left a small file beside the map until the next fetch.
- **A long fetch no longer stops for a password at its end.** The whole
  country takes longer to download than sudo remembers a password, and the
  last steps need it; the command keeps sudo awake while it runs.

The box ledger records the removal of four old build records on the
office's server, and corrects the cutting tool's size.

## v1.232.0, 2026-11-12

```
Models: unchanged
Database: unchanged
```

The street map with one command, and the whole United States with its
territories in it. A running server is not touched by this release until an
Admin runs the new command.

- **`./transcribe basemap fetch`** gets the street map behind a case's Map
  tab onto the server. Until now an Admin cut the file on a workstation:
  fetch a tool, draw a rectangle on a website, pick a build, run the cut,
  carry the file over. That way stays, for a server with no route out.
- **The whole country, territories included.** The first choice is the
  whole United States with Puerto Rico, the US Virgin Islands, Guam, the
  Northern Mariana Islands and American Samoa: about 20 GB, measured. The
  second is only the states and territories you name, 0.1 to 1.5 GB each,
  by two-letter code (`CO PR GU`) or by name.
- **It looks before it fetches.** It says whether the server reaches the
  map's host, the newest build's date, the room on the drive and what map
  is in place; works out the real size and says it; and stops when there
  is not the room.
- **The map in place stays until the new one is whole.** A fetch that
  fails, or a line that drops, changes nothing.
- **The Status page says what the office holds:** the areas and the day of
  the build, beside the size and the day it was placed.
- **Nothing changes at run time.** The app still never fetches the map or
  anything else. The fetch is an Admin's command, it sends nothing about a
  case or a person, and the nightly backup does not carry the map.
- The install's opening checks name the map's host before an install, as
  a note; the end of `bring-up` names the command while no map is in place.
- Words: the glossary's Basemap entry, Phase 12 chapter 1 and ADR 0029 are
  amended, since all three said the file was cut on a workstation.

Proven on a workstation with Protomaps' tool itself (a real cut of Puerto
Rico and Guam, and the command's own code fetching three territories); the
container on a server is proven by the first fetch there.

## v1.231.0, 2026-11-10

```
Models: unchanged
Database: unchanged
```

The prepare step: one script for the guide's Steps 0 to 2, written and
tested with stand-ins, and not yet proven on a clean server. The fourth
step of streamlining the install, at the maintainer's word. A running
server is not touched by this release.

- **`prepare.sh`** does what Steps 0 to 2 do by hand, with the same
  commands in the same order: Docker with the Compose plugin, the image
  store, with an NVIDIA card the driver and the container toolkit, the
  app's account and its two folders, and the newest Release fetched into
  the install home. Then it starts `./transcribe install`.
- **It asks before each group of changes** and prints every command before
  it runs it. `bash prepare.sh --check-only` looks and changes nothing.
- **What it will not do:** restart Docker or move the image store on a
  server whose Docker holds anything; change a Docker installed another
  way; touch a driver that already works; propose a data folder on the
  operating system's drive; run as root; or change anything on a system
  that is not Ubuntu Server 24.04 or newer.
- **Where it stands, plainly.** No clean machine was to hand, so it was
  tested against stand-ins for the system's commands, in twelve shapes of
  server, and its look-only mode was run on the office's server. It has not
  been run from start to finish on a fresh machine. The script says so when
  it starts, and the guide keeps Steps 1 to 3 by hand as the way it stands
  behind. Promoting it waits for that run and for the box ledger's entry.
- A test holds the script's commands to the guide's, so the two cannot
  drift apart.

## v1.230.0, 2026-11-10

```
Models: unchanged
Database: unchanged
```

A first install asks one question and shows one screen. The third step of
streamlining the install, at the maintainer's word. A running server is not
touched by this: it changes what `./transcribe install` asks on a server
that has never been installed.

- **One question.** The address people will use, which the server cannot
  work out. The example's placeholder is no longer taken as an answer.
- **One screen.** Everything else is proposed and shown together, numbered:
  the port, the server's own LAN address, its own network as who may
  connect, the folder Step 1 made as the data folder, the server's time
  zone, a self-signed certificate, Local admins only, transcription and
  the Local engine as the card allows, no backup, no mail. Enter accepts
  it. A number changes one fact there and then, or marks a piece to be
  asked in full.
- **The same code underneath.** Each piece runs what it always ran, in the
  same order: asked exactly as before, or taken as proposed, which is Enter
  at each of its questions, with one line saying what was set and any
  warning it had. `--reconfigure` asks every question as it always did.
- **Three things differ, on purpose.** Taken as proposed, an empty `tls/`
  gets a self-signed certificate. A first install not asked about the
  directory starts with Local admins only, where the example file assumed
  a directory. And the card question's usual answer is no for a card under
  16 GB, where yes wrote nothing and ended the install.
- **Still asked** when the server cannot propose an answer: no LAN address
  or network found, only the operating system's drive, or several cards.
- Proven by whole first installs in a throwaway copy with stand-ins for the
  system's commands; not yet on a fresh Ubuntu server.

## v1.229.0, 2026-11-10

```
Models: unchanged
Database: unchanged
```

The install checks everything it will need before it asks anything, as one
list, and `./transcribe preflight` prints that list on its own. The second
step of streamlining the install, at the maintainer's word.

- **One list.** The install's opening checks looked at five things; the
  rest surfaced where it first hurt, some of it half an hour in. They now
  also say the system and its cores and memory, the room where Docker keeps
  its images, whether there is a data drive, whether port 8443 is free, and
  whether the hosts the install downloads from answer. Each line is a pass
  or a note that says what to do.
- **What stops an install is unchanged:** Docker, the Compose plugin and
  the app's account. Nothing new stops one that would have gone on before,
  and nothing in the list changes the server.
- **`./transcribe preflight`** prints the list without installing, before
  an install or any time after. It needs no `.env`.
- **The name in DNS.** Right after the address is typed, the install says
  whether that name resolves yet as the server sees it, with the reason to
  make the record first.
- **Found on the way.** The check of where the image store is kept the
  single quotes containerd 2 writes round the path, so it never matched the
  package default and passed a store that was still there. It reads the
  path bare now. And on a server whose containerd config has no `root` line
  at all, which is the file the package ships, `./transcribe check` ended
  silently at that line; it goes on now.
- The guide's Step 4 and its failure table say all of this, row by row.

## v1.228.1, 2026-11-10

```
Models: unchanged
Database: unchanged
```

The install guide opens with the quickest install, on one page. Words only:
no command, no step and no script changes, and a running server gains
nothing by upgrading to this tag. The first step of streamlining the
install, at the maintainer's word.

- **Start here.** The guide's first page is now the whole quickest install:
  what the server needs, six things to do in order with a link to each
  step, and a table of every question the install asks with the answer
  that gives the quickest install. The old one-paragraph version said
  "Enter to the rest", but four of the answers have no default (the
  address, the networks, the data folder and the time zone); the table
  says so.
- **Add the rest.** One table of each piece added later (office sign-in,
  your own certificate, a graphics card, the engine, the fast lane, backup,
  mail), its one command and what to read first.
- **In this guide.** A table of the sections and what each is for.
- **Optional, said first.** Section 2 opens by saying everything in it is
  optional, and Step 0 says which of its four parts a server with no card
  needs. Step 0 keeps every part it had.

## v1.228.0, 2026-11-10

```
Models: unchanged
Database: unchanged
```

The Map page's lanes: notes that overlap stand as a pile you can open.
The maintainer found that when notes overlap on a lane, the one underneath
cannot be seen. It could not be pressed either. Drawn first
(`docs/spec/mockups/phase-12-map-lanes-piles.html`) and built as P1.

- **A pile.** A note's tag is 8 px wide and a lane can span hours, so notes
  made a few minutes apart landed on the same pixels. Notes that would
  overlap are now one wider tag with a second leaf behind it and their
  number on it, at the first note's moment. A note alone is the plain tag
  as before. A busy stretch reads as a row of piles, and the piles re-form
  when the window changes width.
- **The press.** A press on a pile opens the short list the map already
  opens for several pips on one spot, headed "4 notes here": each line is a
  note's time, its words and who wrote it, in order of time. A line's press
  opens that note's card, which says "2 of 4 here" with steps to the others.
  Pointing at a pile names its count and its first and last times.
- **Found on the way.** The lanes were wired for the mouse again at every
  redraw, and a press on a mark redraws them, so each press redrew the lanes
  twice as many times as the press before (1, 2, 4, 8 and so on): after a
  dozen presses the page would slow to a crawl. They are wired once.

## v1.227.0, 2026-11-10

```
Models: unchanged
Database: unchanged
```

The Map page's lanes: a clock that stays in view and notes that stand out.
The maintainer found the timer all but disappearing and the marked notes
blending into the lanes; both had a plain cause, and the fix was drawn
first (`docs/spec/mockups/phase-12-map-lanes-look.html`, T1 and N2).

- **The clock** on the playhead was an 11 px label painted under the
  sticky ruler row, which covered it. It is a flag in the ruler row now,
  above the ruler's labels, larger, to the second as the map's clock runs,
  with a pale edge and a pointer that stays on the line; near either end
  it stays inside the ruler. The line has a hairline pale edge, so it reads
  where it crosses a bar of its own blue.
- **The ruler** stuck at a fixed 33 px under a heading 39 px tall, so when
  the lanes scrolled the heading cut the ruler's labels and the clock in
  half. It sticks at the heading's own measured height.
- **A note** on a lane was a 3 px mark in the accent blue, invisible on a
  blue camera's bar. It is the folded-corner tag the incident page's strip
  uses for a note, in the page's ink with a pale edge, the lane's height
  and 8 px wide, so it reads on every camera's colour in light and dark.

## v1.226.0, 2026-11-10

```
Models: unchanged
Database: unchanged
```

Bulk transcription shows its settings always. The settings card stood as a
fold under the files, shut until pressed, so a person uploading did not see
what the batch would be given. At the maintainer's word it is always in
view, with its one line at the head still saying what is set. Always open
the card is about 680 px tall, and stacked under the drop it put Start at
1,100 px of a 647 px laptop with half the card empty; so from 1280 wide
the settings stand beside the drop, the files and Start, and Start stays
in view. Under 1280 they stand under the files as before, open. While the
batch's files upload the settings are hidden, as they were: they are sent
by then.

## v1.225.1, 2026-11-09

```
Models: unchanged
Database: unchanged
```

This camera, or all of them. The map's bar had a menu of the other
cameras with a tick each, and on a laptop's stage the menu dropped off the
bottom of the map. At the maintainer's word it is one two-way choice on
the bar: **This camera** (alone, as the map starts) or **All cameras** of
the day, the others grey; remembered for the case. **Centre** beside it
brings this camera back to the middle. On a camera with no file of its own
the map starts on All cameras, as before.

## v1.225.0, 2026-11-09

```
Models: unchanged
Database: unchanged
```

The map joins the picture in the stage. The Map tab of v1.223.0 swapped
the words away and set a seven-line list beside the map; the maintainer
asked for the whole transcript to track with the dots, a layout that
reads naturally, and other recordings only when chosen. Drawn in
`recording-map-desk.html` and taken as Direction A:

- The map stands in the stage under the picture and the transport, and
  the Transcript keeps its whole column, untouched: it tracks the sound as
  it always has, and its lines are the dots on the map. Press a line and
  the marker and the filled pip move; press a pip and the transcript
  scrolls to the line and plays from it.
- A switch in the transport shows the Picture, the Map or Both (Both to
  start where there is a map; remembered in the browser). Popping the
  picture out leaves the whole stage to the map.
- One slim bar on the map's top edge: This camera (lit; a press centres on
  it and follows it again), Others (the other cameras of the day, none
  drawn to start; a tick draws one, grey, with its distance from this
  camera; All and None; remembered for the case), then the trails, the
  events and More (Fit all, Tidy names, Save a picture). On a camera with
  no file of its own, Others starts with every camera chosen.
- The Now line stands on the map's foot with the time of day.
- The Map tab, its panel, the Said here list and the map-beside-the-words
  of v1.224.0 are gone; the shape marks (around, file waiting) and the
  waiting file's card stand with the switch and above the map.

The map is not drawn under 1280 wide, where the stage is not a column.

## v1.224.1, 2026-11-09

```
Models: unchanged
Database: unchanged
```

The Map tab shows for every camera the map places. v1.223.0 decided the
tab's shape from the recording's own clock fields, while the case's map
places a camera by a wider rule (the path file's own clock, then the clock
the app holds, then the file's time, then its name): on the office's server
60 of the 102 cameras with a path file had no tab. The shape is now
decided by the map's rule, for the camera itself and for the cameras
around it, and the Details tab's "Camera's file" row says "not on the
case's clock" by the same rule.

## v1.224.0, 2026-11-09

```
Models: unchanged
Database: unchanged
```

The recording page, release 4 of its redrawing (Phase 13 chapter 2): the
three columns from 2200 wide, for the office's docked screens. In a case
the page takes three columns under the head and the timeline: the case's
recordings in a column of their own at the left (the case and its count,
Download all, every recording with its kind, length or state, the one in
hand marked, the next assigned to you at the foot), the words in the
middle at their reading measure, and the stage at the right with its grip
on its left edge. A press on a column row keeps the moment as the walker's
arrows do. From 2200 wide the Map tab opens beside the Transcript instead
of replacing it, half and half, so the words stay against the map; under
2200 nothing changes. A sound recording in a case gains the column alone.

The drawing's figure 4 had drawn a second, small map under the picture in
the stage; one map is drawn, beside the words, and the stage keeps the
picture, the transport and the Now line. This closes the four releases of
the recording page's redrawing.

## v1.223.0, 2026-11-09

```
Models: unchanged
Database: unchanged
```

The recording page, release 3 of its redrawing (Phase 13 chapter 2): the
Map tab, against the lines being said. On a recording with a path file
the tab opens the case's map following this page's player: this camera's
path lit and its marker on the playhead, the other cameras of the day
drawn where they were at that moment, and a pip on the path for every
line of the transcript where it was said, the line being spoken filled;
hover a pip for the words, press it to play from there. Beside the map a
Said here list keeps the words in view (the line being spoken in the
middle, three before and three after, each a press; a dashed ring where
the camera had no fix), and under it the Now caption with the time of day.
The map keeps this camera in view until the reader moves it; This camera
brings it back. A press on another camera's marker opens that recording
at the same moment. The timeline gains a tick at each line's start.

The tab takes one of four shapes from what the recording holds, and the
page notices by itself when that changes (a path file landing, a waiting
file added) and loads itself again at the same moment and tab:

- a recording without a picture (a jail call, a phone line) never has the
  tab, and nothing says why;
- a camera with no file, not on the case's clock or alone on its day, has
  no tab; the Details tab's new "Camera's file" row says none yet and
  offers the case's Map tab;
- a camera with no file of its own, on a day other cameras have fixes,
  has the tab marked "around": the others drawn, this camera with no
  marker and no pips, and one line saying its own place is not known;
- a camera whose file is waiting on the case has the tab marked "file
  waiting", opening on the waiting file's card with Add anyway and Remove.

One small new address, `recording/<id>/map-shape`, answers the page's
question (the shape alone, no position). The map script gains a recording
mode beside its incident mode; the case's Map tab is unchanged.

## v1.222.0, 2026-11-09

```
Models: unchanged
Database: unchanged
```

The recording page, release 2 of its redrawing (Phase 13 chapter 2): the
hand-off. The recording walker's ‹ and ›, and the keys `<` and `>`, keep
the moment when this recording and the neighbour are both placed on the
case's clock: the next camera opens at the same time of day, so a reviewer
walks a stop from camera to camera without losing their place. Off the
clock on either side, or when the moment falls outside the neighbour, it
opens from the start as before. The arrow's tooltip says "at the same
moment" when it will. The walker's list gains the reader's next assigned
recording of the case at its foot, with Open.

No new endpoint or setting: the page carries each neighbour's start on the
clock and its length, and works the moment out when the arrow is pressed.

## v1.221.0, 2026-11-09

```
Models: unchanged
Database: unchanged
```

The recording page, release 1 of its redrawing (Phase 13 chapter 2; the
drawing `docs/spec/mockups/phase-13-recording-page.html`, taken by the
maintainer as Direction A with C's columns to follow): the head and the
height. On an undocked laptop (1366 by 647) the first line of the words
stood at 600 px of 647, under a title of two lines and a pencil line, the
search row, the timeline and its strip, the tab bar, two rows of speaker
chips, the "Click a name" tip and the Suggest names line. It stands at
about 350 px now, with eight lines of words in place of one.

- **The recording walker** in the head, in place of the list of the case's
  recordings that stood under the video: previous and next ready
  recording of the case in the case's order, and the place ("6 of 8")
  opening the case's list with each recording's kind, length and state,
  the one in hand marked and in view, the ones not ready greyed with why,
  and Download all transcripts at the foot. The keys `<` and `>` walk too,
  and the shortcuts list says so.
- **One head line** from 1280 wide: the walker, the title cut to one line
  with its full name as its tooltip and the pencil on hover, the pills,
  then the search and the actions.
- **The marking strip** is the timeline's tooltip until something is
  marked; marked, the strip returns with the range, Preview, Save clip
  and clear as before.
- **The speakers fold** to one row from the start on a window under 900
  tall (a remembered choice wins): the chips in one line that fades at its
  end, the count, and the tools. The "Click a name" hint sits behind an
  information mark in the tools instead of taking a line until dismissed;
  the Suggest names line shows when the cast is unfolded, as before.
- **The follow state** lives at the tab bar's right end: "Following" with
  pause while the words follow the sound, "Paused while you read" with
  Resume (F) once the reader scrolls. The pill that floated over the top of
  the words, covering the line under it, is gone.

No server change beyond the walker's place and neighbours in the page's
context. Releases 2 to 4 of the redrawing (the same-moment hand-off
between cameras, the Map tab against the lines said, the three columns
from 2200 wide) follow at the maintainer's word.

## v1.220.0, 2026-11-09

```
Models: unchanged
Database: unchanged
```

The passage window: the report comes to the reader, whole. On the
Comparison page a finding's quote from the report was a tooltip, and the
small cite under it turned the page in the column beside the findings,
where a whole page stands 340 px wide and its words do not read. The quote
is now a press, and it opens a floating window of the Preview's kind with
the report's pages stacked in one scroll, opened at the cited paragraph
with it outlined a third of the way down, so the paragraphs before are
above it and the rest of the page and every page after are below.

The window's bar holds the zoom (Fit sets the page to the window's width;
100% shows the picture as the app stores it, about one and a half times
print; 150% larger still, scrolling sideways with the paragraph kept in
view), the page arrows, Back to the citation once the reader has scrolled
away, and Open the document at that paragraph. The cited words, as read,
stand in the foot. The window is dragged by its head and resized at its
corner, and its size and zoom are remembered in the browser. The next
quote pressed scrolls the window to that paragraph and the head names the
finding; a press on any paragraph in the window lights the findings that
rest on it, as a press on the page column does. Escape or Close closes it.
The cite link under a quote still turns the page column as before.

Nothing new is asked of the server: the window stacks the page pictures
and paragraph boxes the page column already fetches. Where report-panel.js
draws findings without the window (an incident's or a recording's Details),
the quote opens the paragraph card under its cite instead. Drawn first as
docs in `.claude/tools/preview/comparison-passage.html` (figure 6), the
maintainer's pick of 2026-11-09.

## v1.219.0, 2026-11-09

```
Models: unchanged
Database: unchanged
```

The Documents tab's menus open clear of the shelf. The card that holds the
reports scrolls sideways so a narrow screen never runs the table off the
edge, and a card that scrolls sideways clips downwards too: Compare against
and More opened under the card's bottom edge and the card grew a scrollbar
instead of showing the menu, on every screen. While one of its menus is
open the card now lets everything out, so the menu drops over the drop
zone below as a menu should.

The same menu, and the Comparison page's against menu in its head, opened
leftwards from their button and took the longest record name's width, so a
long camera title ran the menu off the left edge of the window. Both open
rightwards now, 34rem at most, and a long name wraps inside its item. Two
rules and a test; nothing else changes.

## v1.218.0, 2026-11-06

```
Models: unchanged
Database: unchanged
```

The ultrawide measure. The production walk's three findings that wanted a
drawing before a build (4, 19 and 3) were drawn as seven figures, and the
maintainer took the drawing's pick, with three small findings riding along
(5, 6 and 9). Each is a rule or two in the stylesheet, a line in a template
or a script, numbered as the findings page numbers them and pinned by a
test.

On a screen of 1800 and more the Recordings table is as wide as its rows
and no wider: every column takes its content, the title column grows with
the longest title up to its 36rem, and Open sits right after Added instead
of at the far edge of the screen (4). On a screen of 1600 and more a
search hit's words and a line on the Speakers page keep a measure of 90
characters, left-aligned, with the time and the name in their columns
(19). Below 1600 the open Ask Gideon drawer never docks: it floats over the
page's right edge as the window it already is, and the page keeps its
width underneath; from 1600 it docks as before (3).

Riding along: the chevron sits inside a recording's title link, so a long
title wraps after it instead of dropping whole to the line below (5); the
Vision column keeps a floor of 7rem and its pill one line (6); and on a
window under 900 px tall the recording page's list of the case's
recordings starts folded whatever was remembered, so the transcript is in
view, with Show opening it for the page (9).

The drawing lives at `.claude/tools/preview/ultrawide-measure.html` on the
maintainer's machine, beside the earlier ones.

## v1.217.0, 2026-11-06

```
Models: unchanged
Database: unchanged
```

The production walk's first fixes. The whole site was walked on the
office's server at 1366, 2560 and 3440 wide, dark and light, by a probe
that measured every page and pressed every safe control and by eye; the
walk found one place that broke reading, fourteen that looked wrong and
eleven nits, and the maintainer asked for the first group: the one break
and eight of the wrong, each a rule or two in the stylesheet or a line in
a script, numbered as the findings page numbers them and pinned by a test.

What broke reading, fixed: on the recording page under 1800 wide a
transcript line's actions take no width until the line is hovered, when
they sit as a small toolbar at the line's right end (the line being spoken
puts them on a row of their own), so the words get the whole measure
instead of 87 px on a video at 1366 (8).

What looked wrong, fixed: the Documents shelf's Document column keeps a
floor of 16rem beside the comparisons (10); a map picture's card on the
shelf breaks a long name, cuts its about pill with an ellipsis and opens
its More menu under the card at the card's width (11, 12); the Notes desk
at laptop height lets its left column grow with the mounted Preview, whose
lines scroll in a box of their own, instead of cutting the card (14); a
lane's name in the strip is cut at its end with an ellipsis and the camera
id gives way first, where a button had cut the start (15); the map's help
opens with its right edge at the ? instead of running off the window (17);
a map row without a tick box, a camera with no path file or a path file
still waiting, keeps an empty first cell so its name takes the name column
and not the dot's (18); and the Panel's Users page drops its Create form
under the table below 1600 and wraps the Raise for a while form inside its
cell (20).

The findings page and the walk's scripts live under `.claude/tools/walks/`
on the maintainer's machine; nothing of a case is in them.

## v1.216.0, 2026-11-06

```
Models: unchanged
Database: unchanged
```

The case tabs walk's fixes. Every tab of a case and every page under a
tab was walked at 1366 and at 2560 wide on the local demo, seeded with
long fictional names and titles to stress the boxes; the walk found seven
places that broke reading and nine that looked wrong, and the maintainer
asked for both sets. Each is a rule or two in the stylesheet, with the
findings' numbers kept in its comments and a test that pins them.

What broke reading, fixed: a long title in the Recordings table wraps at
about 36rem instead of pushing the whole table sideways (and an audio-only
case's table no longer carries an empty Vision column); the recording
page's Details list caps its label column, so a clip's long title as a
label wraps rather than crushing the values to 65 px; a transcript line's
edit, speaker, note and where buttons are their icons with their words in
the title, so the line's words get the measure instead of a 121 px column
at 1366; the clips table under 1600 folds Cameras, Options and Size into a
line under the title and keeps its buttons inside the box; the Documents
shelf's comparison row keeps a floor for its words, so it never collapses
to a letter a line, a long about pill is cut with an ellipsis and the More
menu's fields stay inside it; the document page's eyebrow cuts each way
with an ellipsis instead of running under the page tools; and the
comparison against the case wraps its first cell, so the claims keep the
room at both widths.

What looked wrong, fixed: a rail item's pill drops under its words below
1400 instead of running 53 px into the page; the case bar on the work
pages keeps every tab on one line, drops the icons under 1600 and cuts the
page's crumb with an ellipsis, so Details never leaves the edge; the
incident page's work panel ends above the floating Ask Gideon button; Add
a person opens its form under the button, which stays where it is; the
Speakers page's lines list caps the name column at 13rem with the whole
name in its title; the strip's incident tags are 16 px tall as drawn, so
tags that share a start settle into two rows instead of over one another
(the build tag is left out of the settling, so it never hides an
incident's name); the desk's lanes box holds six lanes at the least on the
laptop; and the Cameras pane keeps a time on one line, gives the camera's
name a floor and lets its pills wrap at words instead.

The findings page and the walk's scripts live under `.claude/tools/walks/`
on the maintainer's machine; the seeded case is the local demo's only.

## v1.215.0, 2026-11-06

```
Models: unchanged
Database: migrates
```

Home as the desk (Phase 13 chapter 1; the drawing
`docs/spec/mockups/phase-13-home-redesign.html`, Direction B at the
maintainer's word of 2026-11-06). Less to read, nothing amber, the person's
own work first, and what the team did lately from the records the app
already keeps.

- **Needs you is gone**, with the amber heading, every pill on a case row
  and the incident lines under each case. A case's state is on its own
  page's Dashboard line and on the Cases page.
- **Your work**: what is assigned to you and not yet reviewed, one row per
  case, with Next (the oldest) and All N (Mine, not reviewed).
- **Cases** are plain rows: the name, what the case holds and whom it is
  shared with, when it was last used, Open.
- **Your team, lately**: what colleagues did in the cases you share, newest
  first, twenty lines from the last thirty days (reviewed, noted, added,
  shared with you, asked Gideon, sent you a dictation); Seen folds it until
  something newer happens, kept on your account (migration 0107, one
  column). Nothing is sent, nothing new is recorded, your own acts are not
  listed, and an office of one never sees it.
- The greeting names the person; the sentences under the headings go; the
  keep-or-lose line moves to the foot of This session; the rail's line for
  Home reads "Your work, your cases, your team".

## v1.214.0, 2026-11-06

```
Models: unchanged
Database: unchanged
```

What the case holds decides its tabs (Phase 12 chapter 12; the drawing
`docs/spec/mockups/phase-12-case-unlocks.html`, at the maintainer's word of
2026-11-06). Three states, read from the recordings and the path files and
never set; the Panel's switches stay the masters.

- **Audio only** (no recording has a picture): six tabs, Recordings,
  Search, Notes, Clips, Speakers, Details. Proposed events, Documents,
  Incidents and Map are hidden, Add path files is not offered, and the
  incident pills are not drawn.
- **Video, no path file yet:** every tab but Map; Add path files in the
  head; no small map or near tools on the Incidents desk; the Details tab
  says what a path file is and counts any waiting for their video.
- **Unlocked** by the first path file read: the Map tab, the pill, the
  desk's map and near tools, and the rest of the map feature as before.
- A hidden tab's address answers with the Recordings tab and one notice;
  the Map page does the same until the case is unlocked; the take-in of
  path files refuses a case with no video, with the reason.
- One helper, `cases.holds(case)`, read once per page.

## v1.213.0, 2026-11-06

```
Models: unchanged
Database: unchanged
```

The Documents tab as the case's landing place for its documents and
comparisons (Phase 12 chapter 11; the drawing
`docs/spec/mockups/phase-12-documents-tab.html`, Direction A with the
comparison page, at the maintainer's word of 2026-11-06). A document belongs
to the case, a report is read against the case, an incident or a camera at
the person's choice, the comparison is a page of its own, and the incident
page and the recording page give up their document features.

- **A document belongs to the case.** It may say what it is about (an
  incident or a camera, or nothing), which steers what Gideon reads it
  beside and which record is offered first at Compare, and decides nothing
  else. Every document's old home becomes its about on the upgrade; no
  migration.
- **The shelf.** The Documents tab lists the reports as rows with every
  comparison made of each under it (the record, a four-colour bar of the
  findings, the counts, when, a stale pill, Open) and Compare against ▾ (the
  case, each incident, each camera with a transcript, greyed with the
  reason); More ▾ holds About, Rename and Remove in place of the two Re-link
  drop-downs; chips narrow the shelf; a PDF dropped on the shelf adds
  itself. The pictures of the map are a gallery under the reports with On
  the map.
- **The Comparison page** (`case/<id>/document/<doc>/comparison/page`):
  the findings beside the report's page, the paragraph following the pressed
  finding, By time, By recording or By page, the moment in the Preview,
  Compare again and Comparison to Word in the head, against ▾ to the
  report's other comparisons. The old `?tab=documents&compare=` address
  lands here.
- **Add a document** is one lighter page: the PDF, the title, an optional
  about, and Compare when it is read (off unless pressed; a delayed task asks
  for the comparison once the reading is done).
- **Gone from the incident page and the recording page:** the Report tab,
  Add the report, the Comparison layer and Comparison to Word. Details keeps
  one line, Reports, with the comparisons against it, Open the comparison
  and Compare a report with this incident.
- **Gideon** on an incident or a recording reads the reports about it and
  the reports compared with it; on the case every report, as before.
- **Save a picture** no longer needs an incident or a camera to keep the
  picture on.
- **The setting** Documents per incident or recording (3) is Documents per
  case (12 as shipped, `documents_per_case`).
- Audit: Document added and Document re-linked carry `about` in place of
  `home`; Document renamed is new.

## v1.212.0, 2026-11-06

```
Models: unchanged
Database: unchanged
```

The Incidents tab as a desk (Phase 12 chapter 10; the drawing
`docs/spec/mockups/phase-12-incident-builder-desk.html`, Direction 1 built
out at the maintainer's word of 2026-11-06). Everything in view at once: the
strip over a wall of videos on the left, the map over Your incident and
Built on this day on the right; the desk takes the window's height and its
boxes scroll inside themselves.

- **The strip scrolls.** Every lane of the day is drawn in a box that
  scrolls inside itself, the ticked lanes held at its top over a rule; the
  ruler, the incidents' names, the span handles and the clock line's label
  are held in a row above it. Show all is gone.
- **The wall plays.** A ticked camera is a video playing at the clock, in
  step with the others, up to the Cameras on the wall setting; one
  transport under the wall (Play, 10 s back and forward, the speed, the
  clock, a scrub across the span), one tile with the sound, name, time into
  the video and untick on each. Grid, or Focus with the line being said
  beside the large tile. The near cameras are offered under the tiles as
  chips. The lanes' pictures are gone: the video is there instead.
- **Review without an incident.** Nothing is made until Make the incident;
  the ticks, the clock, the span and the name are remembered for you on
  this browser per day, and the wall's layout per case.
- **The map is always there**, every camera of the day on it, the ticked
  lit and the rest faint; a press on a marker ticks it.
- **Your incident** is a compact panel sized for eight, **Built on this
  day** the day's incidents under it with Open, On map and Add the ticked;
  the Reader column is gone. The lead's words make way for **Make the
  incident · N** and **Clear the ticks**.
- The strip's rows carry each camera's playback copy for the wall; a
  vehicle's head stream plays over its own run.
- For a local walk, Django serves the playback copies with byte ranges when
  `run_local.sh` sets `APP_LOCAL_MEDIA` (`core/local_media.py`); a server
  never runs it.

## v1.211.0, 2026-11-05

```
Models: unchanged
Database: unchanged
```

Phase 12 chapter 6.11: the jump rules. On the office's own server a camera's path drew a fan of straight lines across the city: its file reports one far-off position every so often between its real fixes, and the parser joined every consecutive pair. Three rules in the parser now, each said in the readings so nothing is hidden:

- **A far point the file keeps returning to** (the same coordinate three times or more, each time far from the fixes around it) is a stale fix the camera reports without a lock, and every occurrence is left out.
- **A fix far from both its neighbours** while they agree with each other is a glitch and is left out.
- **A jump that remains** between two real stretches is kept but never drawn as a line.

The camera's reading says "N fixes left out as jumps" and each one is a reading with its distance ("A fix 9.2 km away left out", "Jumped 9.2 km: the line is not drawn"); the chat's readings block says the same. The map fits the real route again. The parser's version moves to 2 and the minute task reads every path file already on the cases again with the new rules; the documents' re-read had that step, the paths' did not until now.

## v1.210.0, 2026-11-05

```
Models: unchanged
Database: unchanged
```

Phase 12 chapter 6.10: the Map as a page of its own, with the timeline under the map (the drawing `docs/spec/mockups/phase-12-map-page.html`, K and B together, agreed 2026-11-05).

- **A page of its own.** The Map tab in the case bar opens its own page, as Incidents open an incident: the case bar above with the Map tab lit, a slim row with the count and Add path files, then the map. The case page's head goes back to what it is on every other tab; the old tab address, and every On the map address with it, goes to the page with its query, so a note, a hit or an incident still lands at its moment.
- **The timeline under the map.** The lanes band sits under the map at the map's full width, inside the frame: its line ("N of N shown · M in view · all · none"), the ruler with the playhead running down every lane, every camera of the day as a lane whose head is its row (the tick, the colour, the name, the speed, the ▸ to the reading), and the folds under the last lane. The band scrolls inside itself when the day has more lanes than its height, the head line and the ruler held at the top. The edge between the map and the band drags up and down and is remembered; the band starts at 38 % of the frame, the map takes the rest and is never under 320 px.
- The two-row band on the map's top edge (the play controls, then Show and the Events ticks), the reading as a card beside its lane, Day as a menu, and the circle's answer on the lanes are as in v1.209.0. The Incidents tab's small map and the incident page's Map panel are unchanged.

## v1.209.0, 2026-11-05

```
Models: unchanged
Database: unchanged
```

Phase 12 chapter 6.9: the map takes the window (the drawing `docs/spec/mockups/phase-12-map-page.html`, Direction A amended twice, agreed 2026-11-05). On the office's own cases the Map tab of v1.208.1 still left the map under half the window; now the map is the page while the tab is open.

- **The case head folds to a band** on the Map tab alone: the case name, the tabs, and "N need you ▾" for the state pills and the One reading card, which open again on a press; every other tab keeps the head as it is.
- **The map takes the window's height** under the band, measured again on every resize, with a two-row band on its top edge: the play controls (Play, the steps, Speed, the clock, Fit shown, More, Day as a menu when the case has more than one day, the ?), then **Show** and the **Events** ticks, always in view. The folding Show box is gone.
- **The lanes carry the names.** The names panel is gone; the lanes column stands beside the map with every camera of the day as a lane, its head the row (the tick, the colour, the name, the speed while it moves, the ▸ that opens the camera's reading as a card over the map), the folds (Not on the clock, Other days, No path file, Waiting for their video) as rows under the lanes, and "N of N shown · M in view · all · none" at its head. A camera out of view reads faint. The column's edge drags, remembered per person; the column scrolls inside itself when a day has more lanes than the window has height, the ruler held at the top. The circle's answer takes the same lanes, the cameras that passed inside first with their ticks.
- The Incidents tab's small map and the incident page's Map panel are unchanged.

## v1.208.1, 2026-11-05

```
Models: unchanged
Database: unchanged
```

- **The map is never crushed by the strip.** On the office's own server the Map tab opened with the map a sliver over a tall strip. The map's own height is now what is set: the window's room under the bar less the strip, never under 320 px, measured again whenever the strip is drawn; a tall strip (Show all on a day of many cameras) pushes the page down instead of squeezing the map.

## v1.208.0, 2026-11-05

```
Models: unchanged
Database: unchanged
```

Phase 12 chapter 6.8: the Map tab's space (the drawing `docs/spec/mockups/phase-12-map-space.html`, Direction 1, agreed 2026-11-05). The same pieces, placed so the map, the list and the strip are in view at once; the window decides every shape, never the monitor.

- **One bar.** Play, the steps, Speed, the clock, Fit shown and **More** (Note here, Note on all shown, Within a circle, Save a picture, Tidy names). The day chips show only when the case has more than one day; the explanation sits behind a ? at the bar's end.
- **One frame, as tall as the window leaves.** The map fills it and grows or shrinks with the window; the Show choice and the Events ticks are a box in the map's corner that folds to one line; the list is a panel inside the map's right edge that folds to its chip; the strip is the frame's foot, six lanes and Show all. The zoom and full-screen controls move to the bottom-right corner. **Larger map** is gone from the tab, since the map already has the window; ⤢ keeps full screen.
- **The cards in a column of their own** when the window is 2200 or wider: the pressed camera's reading and the event's card draw on the right, never over the map.
- The Incidents tab's small map and the incident page's Map panel are unchanged.

## v1.207.0, 2026-11-05

```
Models: unchanged
Database: unchanged
```

Phase 12 chapter 9 amended: the Incidents tab and the incident page tidied (the drawing `docs/spec/mockups/phase-12-incidents-tidy.html`, a walk press by press, eighteen choices, agreed 2026-11-05).

- **The ruler fits the cameras.** At rest it runs from the first camera's start to the last camera's end, and a stretch of more than an hour with no camera running folds to a short break that says its length and opens on a press. With a span it zooms to the span with a little either side, and a thin day line above shows where you are, its window draggable to move the span.
- **Set a span by hand.** Type two times in the lead's span box and press Set, or drag across the ruler's track. The lanes sort by how long each camera ran inside it, cameras that never did sink and fade, and the Reader becomes **Your span**: the cameras that ran in it with their minutes and ticks, **Tick all** (or the longest eight), and Clear the span. A span you set holds as you tick; the handles and the window move it.
- **The Reader stays put.** The map sits under the strip in the left column, and the Reader has the right column to itself, sticky and scrolling inside its own box. On an ultrawide monitor the tab is three columns: the strip, the map beside it, the Reader.
- **Plain words only.** No surety word on the tab: a bar wide enough carries its span, the rest carry nothing. A lane's head carries one fact; the long explanations sit behind help marks on the strip's foot and in the Reader.
- **Where the incidents built are.** "N incidents built" in the lead is a button listing every incident of the case with Open and On map, at any moment of the build; an incident's reading offers **Add the ticked cameras to it**.
- **A video with no clock** can be ticked into your incident from the Not on the clock row; it goes in unplaced, counted against the cap, and is synced on the incident page.
- **On the incident page, a note is a row like any other**: the camera's colour dot, a small note mark, the words, and a quiet line under them saying who, which camera and where from, never cut; the grey "Note by…" pill is gone from every row and from the Word export and the timeline report. A note written on several cameras at once is one row. The marks on the strip's Events lane take their camera's colour, a note's as a small flag, and sit on the camera's own lane too. The card says how far into the camera's video the event falls ("2 min 14 s into BWC-2's video") and **Open the recording** opens it there; the row's time says the same on hover. Notes on a camera not yet synced wait in a line under the chronology with Sync it.

## v1.206.0, 2026-11-05

```
Models: unchanged
Database: unchanged
```

Phase 12 chapter 6, the seventh release: stacked pips on the Map tab (the drawing `docs/spec/mockups/phase-12-map-stacked-pips.html`).

- **A press on a stack of pips asks which one.** Where several pips lie on one spot, a press opens a small list beside them, one line per pip in order of time with what happened and whose camera; press a line and its card opens, with "2 of 4 at this spot" and ‹ › through the others. One pip under the press opens at once, as before.

## v1.205.0, 2026-11-05

```
Models: unchanged
Database: unchanged
```

Phase 12 chapter 9, the builder's sixth release: the two tools, and a vehicle's streams as one camera (the drawing `docs/spec/mockups/phase-12-incident-builder.html`, choice 1 and Figures B, F and G).

- **Two tools under Your incident.** **Tick everyone running at** the clock line, and **Tick the cameras within 50 m on the map** (the ones the near marks ring). Both only tick, up to the cap, and you can untick any of them.
- **A vehicle's streams are one camera.** Where an in-car unit's streams carry path files, the strip shows them as one lane with one tick ("2 streams"), the cap and the wall count them once, Make the incident takes every stream, and the incident page says "8 cameras, 10 pictures" when a unit brings more than one.

## v1.204.0, 2026-11-05

```
Models: unchanged
Database: unchanged
```

Phase 12 chapter 9, the builder's fifth release: the wall at eight (the drawing `docs/spec/mockups/phase-12-incident-builder.html`, Figures H and I).

- **Every camera of an incident plays.** Cameras on the wall now ships at 8, the most an incident holds (an office that saved 6 keeps 6, and the parked tiles still serve a lower setting). Focus plays the rest small under the large one, Side by side goes to three across from five cameras, and the grids fill.
- **The work panel folds to its rail at seven or more cameras**, so the cameras take the width; a tab's press opens the panel over the right edge, and **Fold the panel** / **Work panel** on the bar folds or pins it, remembered for you. At seven or more the small tiles drop their lines and sync row, the said band under the wall carries the focus camera's words in every layout, a press on a tile makes it the focus, and the bar says "Grid, 4 across shows all 8" while another layout is chosen.
- **Focus fits its film strip** to the stage instead of scrolling off the edge.

## v1.203.0, 2026-11-05

```
Models: unchanged
Database: unchanged
```

Phase 12 chapter 9, the builder's fourth release: the Map tab's circle under the cap (the drawing `docs/spec/mockups/phase-12-incident-builder.html`, Figure G).

- **The circle's list has the budget.** The cameras that passed inside are in order of how long each was inside, the longest ticked up to Most cameras in an incident, with "8 of 8 ticked" at the head and the reason on the boxes that wait. A camera inside but not ticked is drawn with a dashed outline on the map; a press on its marker ticks it, within the budget. **Make an incident from these N** takes the ticked ones through the New incident box, which keeps the same budget.
- **Build it on the Incidents tab instead** carries the ticks to the strip, where the span handles, the clock line and the pictures are; **Open the Map tab** on the strip's small map carries the ticked cameras back.

## v1.202.0, 2026-11-05

```
Models: unchanged
Database: unchanged
```

Phase 12 chapter 9, the builder's third release: the near marks (the drawing `docs/spec/mockups/phase-12-incident-builder.html`, Figure F).

- **A ring on a box** means that camera was within 50 m of one you ticked at the clock line, by their paths. Its head says near whom, its hover and its reading say so with the time, and the strip's foot says what a ring means while any is drawn. The answer is worked out in your browser from the paths the map at the foot already holds; nothing is kept or sent, and with Maps off there is no ring.

## v1.201.0, 2026-11-05

```
Models: unchanged
Database: unchanged
```

Phase 12 chapter 9, the builder's second release (the drawing `docs/spec/mockups/phase-12-incident-builder.html`, Figures B and F).

- **The span is yours.** Your incident's bright column on the strip has a handle at each edge: drag one to narrow the span from the ticked cameras' first start to last end. The span goes with Make the incident; the incident keeps it, its Details say so, and it opens at the span's start.
- **The clock line.** A line across the lanes with its time of day at the foot. Drag it and the map at the foot moves every ticked camera to that moment, and the pictures in Your incident and on the lanes are cut there, so you see where everyone was before you decide. Play here on a camera's reading plays from the clock line while you are building.
- **The lanes sort themselves while you build.** From the first tick the lanes are in order of how long each camera ran inside your span, longest first, with the minutes on the head; cameras that never ran in it sink and fade. A camera already in a built incident says so on its head, and Your incident says it will be in both.
- **A picture per lane.** While building, every shown lane ends in a small picture of that camera at the clock line, cut on request and never kept; blank where the camera was not running then.
- **Tidied:** the hidden New incident dialog left on the case page since v1.200.0 is gone; an incident's Details name the Incidents tab and the Map tab as doors.

## v1.200.0, 2026-11-04

```
Models: unchanged
Database: unchanged
```

Phase 12 chapter 8, the first release: the Incidents tab as a builder (the drawing `docs/spec/mockups/phase-12-incident-builder.html`, agreed 2026-11-04 with its fourteen choices).

- **The person builds the incident.** The app suggests nothing on the tab any more: no offer, no suggestion, no same day, no New incident button. Every lane on the strip has a tick; tick a camera and it lights, the others dim, its path appears on the map at the foot of the tab and it joins **Your incident** in the Reader, with a name offered, a still and a plain line per camera, the count against the cap, Make the incident and Clear the ticks. The incident records who built it, when, and that it came from the strip, and the Reader's list of incidents built says so.
- **Eight cameras at most.** Most cameras in an incident is now 2 to 8 and 8 by default; at eight the free ticks wait with the reason on hover. A vehicle's streams are one camera.
- **Plain words for where a camera's time comes from**, in place of Clear and Likely on this tab: the clock burned into its picture checked on two frames, typed by a named person on a date, its own clock from its path file, placed by sound and accepted by whom.
- **Not on the clock** is the strip's last row, with Put on the clock opening its panel.
- **The map at the foot** of the Incidents tab draws only the ticked cameras, fitted to them.
- **The Map tab's trail** no longer keeps its length when the clock is scrubbed back before a camera's first fix.

## v1.199.1, 2026-11-04

```
Models: unchanged
Database: unchanged
```

- The lead's "suggested" count said nothing while Incidents proposed was off, though the strip drew every suggestion as a column; it now counts them either way, and the setting governs the presses alone, as it governed the cards.

## v1.199.0, 2026-11-04

```
Models: unchanged
Database: unchanged
```

Phase 12 chapter 7, the first release: the Incidents tab as the day (the drawing `docs/spec/mockups/phase-12-incidents-tab-redesign.html`, Direction B, chosen 2026-11-04).

- **The strip grows up.** One lane per camera, named by the officer as the path file gives them (else the unit, else the file), the cameras in an incident or a suggestion first; each camera's notes as marks on its own lane; an incident is a shaded column across the lanes with its name on top, a suggestion a dashed column with its number. The thin notes, incidents and Suggested lanes are gone.
- **One Reader beside the strip** reads what you press: a suggestion (who, when, why, the stills, Make an incident or Add to the incident it ran during, On the map, Not this), an incident (Open, On the map), a camera (Play here, On the map, Move or take off the clock), and with nothing pressed the day: its counts, the suggestions as numbered rows, the incidents on the day with Open and the others folded, and the same day.
- **One kind of suggestion.** The clocks' offers, the cameras together by their paths, the overlapping videos with notes and the same day are all the same shape with the same presses. The offers' cards, the forming and same-day cards, the incidents table and Choose myself are gone; nothing kept changes.
- **The lead is counts:** incidents, suggested, videos in none, not on the clock.

## v1.198.0, 2026-11-04

```
Models: unchanged
Database: unchanged
```

Two corrections to v1.197.0 from the maintainer's word and the office's own strip (the drawing `docs/spec/mockups/phase-12-map-circle-by-hand.html`).

- **The map draws no circle of its own.** The dashed circles and chips the Map tab drew round every suggestion the moment it opened are gone. The one circle is the one you draw with Within a circle: drag inside it to move it, drag its handle to widen it, and Make an incident from the circle under its answer is the option, unchanged.
- **On the map** on a suggestion's card now opens the Map tab with those cameras shown where they were in the span, ticked alone, lit and fitted, with the clock at the span's start; it draws no circle.
- **The Suggested row stays tidy.** The chips, which drew as one chip across the whole day for the same-day suggestion and piled up with their words cut when several suggestions sat on one spot, become a numbered pill at the start of each span with a thin line under it for the span, always one row; pills that would land on one another step to the right. The words are on the card and on hover; a press lights the card and hovering a card lights its pill. The same-day suggestion is a card alone, last and unnumbered, with no pill.

## v1.197.0, 2026-11-04

```
Models: unchanged
Database: migrates (0106, a catch-up that places cameras from their path files; no new table)
```

Phase 12 chapter 6, a sixth release: an incident from the circle, the order a camera is placed on the clock, suggested incidents as cards, and a burned date form (the drawing `docs/spec/mockups/phase-12-map-circle-incident.html`).

- **The circle moves by dragging anywhere inside it**; the handle on its edge still widens it. **Make an incident from the circle** sits under the circle's answer: the cameras that passed inside, from the first entry to the last exit, named for the street under the circle when a street map names one (else "On the map") and the moment, through the New incident box with the cameras ticked and the day's others under them.
- **The order a camera is placed**: vision first and unchanged; then an in-car unit's path file, which now places its camera over a sound match; then sound, which no longer replaces a path placement; then, new and last, the minute in a body camera's file name, marked "By its name", which sound or the hand replaces. Anything a person placed stays. A catch-up at the upgrade places the cameras whose files arrived before a path file could place anything.
- **Suggested incidents.** The Incidents tab's forming row of hairline brackets becomes a Suggested row of numbered chips, packed so none covers another, and numbered cards under the strip say who (the officers as their files name them), when, for how long, why (from their paths, within 50 m for over five minutes; from their notes; the same day) and that none is in an incident; Make an incident opens the New incident box filled, On the map opens the Map tab with the suggestion circled, Not this puts it away for the case. On the map a suggestion is a dashed circle round the cameras with the same presses, and the Offer block that sat at the foot of the map's camera list goes. The strip's legend sits under the whole strip, after the Suggested row, and no longer draws over the lanes.
- **Not on the clock** says when a path file of a video's name is waiting on the case and why it did not pair.
- **A camera's burned date in the shape 11-06-25** (two-digit parts with hyphens, month first) is read; it is tried last, so nothing read before changes.

## v1.196.1, 2026-11-04

```
Models: unchanged
Database: unchanged
```

Two fixes to the Map tab from the office's own case of three days and seventy cameras.

- The note and event pips of cameras from another day were drawn on the map, where their markers never are, and a press on one found nothing to open. Pips are now drawn for the day's ticked cameras alone, the same cameras the lanes and the event stepping use.
- A name whose marker was out of view used to sit at the pane's edge with a line to nowhere; seventy of them made a wall. A riding name is drawn only while its marker is in view; a name you have pinned stays, with its line to the edge.

## v1.196.0, 2026-11-04

```
Models: unchanged
Database: unchanged
```

Phase 12 chapter 6, a fifth release, from the office's own map: knots of markers, and letting a moved name go (the drawing `docs/spec/mockups/phase-12-map-knots.html`).

- **Markers are plain dots**, colour and shape only; the name tag beside each says who, and the unit is on hover and in the row. The vehicle's speed chip now sits inside its name tag, and the loose chip beside the marker is gone.
- **Room round every marker and every note.** Names and tiles keep clear of every marker and of every note pip, and a pip takes a press a few pixels off it, so the notes that would not open on a crowded spot open now.
- **Letting a moved name go.** A pinned name grows "pinned · release" on hover (always, on touch); a press on it or a double press on the name lets it ride again. The transport says "N pinned" beside Tidy names.
- **A vehicle's tag asks which stream.** A press on a vehicle's name shows Stream 1, 2, 3 under it; the tile opens on the one pressed, and its bar switches streams in place. Until now only the first stream could be opened from the map.

## v1.195.1, 2026-11-04

```
Models: unchanged
Database: unchanged
```

A fix to Add path files: with two hundred files chosen, the page looked idle while the first twenty went up, and a press on a tab in that moment threw the rest away (the office saw "nothing happens"). The layer now opens the moment the files are chosen, with the count going up and a bar, says to keep the page open, offers Stop after this batch, and the browser asks before the page is left while files are still going up. A take-in that stops or fails says so at the top of its table, with how many files were not sent.

## v1.195.0, 2026-11-04

```
Models: unchanged
Database: unchanged
```

Phase 12 chapter 6, a fourth release: the names move like the video, the video carries the name, and the video can be resized (the drawing `docs/spec/mockups/phase-12-map-tags.html`).

- **Every marker carries its name** on a thin line, not only the knots. Drag a name and it pins where you drop it, the line following the officer; press its pin mark to let it ride again. Opening a camera's video from its name puts the tile in the name's place, with the name in the tile's bar and the one line from the marker; closing the tile puts the name back.
- **Nothing overlaps.** Names and tiles are laid out so none touches another or covers a marker: riding ones take the nearest free place to their marker, spreading sideways beside a crowded knot, and slide out of the way while you drag; dropped onto something pinned, the dragged one is nudged beside it. **Tidy names** lays everything out afresh.
- **Resizable tiles.** A grip at the lower right corner sizes a tile from 120 px to half the map, the picture keeping its proportion; the size you settle on is the size the next tiles open at, and a double press on the grip restores the first size. Save a picture keeps the names, lines and tiles as laid out.

## v1.194.0, 2026-11-04

```
Models: unchanged
Database: migrates (0105, path files that wait for their video)
```

Phase 12 chapter 6, the third of three releases: path files that wait for their video, and Add path files in the case's head.

- **Add path files** now stands in the case's head to the left of Add recordings, on every tab; it has left the Map tab's lead. A folder's worth of files is posted in batches of twenty and answered in one layer: added to their videos, waiting for their video, flagged, already has one, refused.
- **Waiting files.** A path file whose name matches no video is kept on the case, read by nothing (no map, no lane, no chat, no memo, no Speakers page), until a recording of that name lands by upload or by a move into the case, when it becomes that recording's path file with the usual row. A file that disagrees with its video (the unit inside, the length) stays waiting and says why, with Add anyway. The Map tab's list has the fold **Waiting for their video** with Find by file name, Remove and Remove all waiting; the Details tab counts them.

## v1.193.0, 2026-11-04

```
Models: unchanged
Database: unchanged
```

Phase 12 chapter 6, the second of three releases: tiles on the map, and the notes from it.

- **Tiles.** Press a camera's name tag on the map, or **Open a tile** in its row, and a small window plays that camera's video at the clock's moment, muted, with its colour, name and (for a vehicle) its speed in the bar. It rides beside its marker on a dashed line; drag it by its bar and it pins where you drop it, the line following the officer as they move (to the pane's edge when they leave the view). Up to six at once, one with sound; **close all** on the transport. At 1× to 4× the tiles play; at 16× and 60×, or with the clock stopped, each shows the frame at the moment and says so.
- **A note from a tile.** The ✎ in a tile's bar writes a note on that recording at the moment its video is on; a note from the map now says "from the map" on the Notes tab, the Preview and the exports.
- **Note on all shown.** One note on every ticked camera at the clock's moment of each: ordinary notes with one shared mark, listed once on the Notes tab as "on 5 cameras: ...", each camera's own page showing its copy.

## v1.192.0, 2026-11-04

```
Models: unchanged
Database: unchanged
```

Phase 12 chapter 6, the first of three releases: the Map tab refined (the drawing `docs/spec/mockups/phase-12-map-refine.html`).

- **Ticks.** Every camera of the day has a tick box on its row: ticked is drawn, unticked loses its marker, trail, path, events and lane and stays in the list dimmed. The header's box, **all** and **none** tick every camera or none; a press on a name shows that camera alone, Shift adds one. Remembered per person per case in the browser. **Fit all** is now **Fit shown**.
- **Names first.** A row is the tick, the colour and the officer's name as the path file gives it (a vehicle is its driver's name with "vehicle", and its speed while it moves); the lanes under the map say the same names in the same order. The ▸ opens the row to the unit, the kind, the surety word, the span, the streams, where the camera is now (the street and the nearest other camera, updated with the clock) and the actions (Play here, Fly to, Readings, Open the recording, Replace file, Remove). The "..." menu is gone into it.
- **Trails off entirely.** **faint paths under** is a tick of its own beside Show, remembered per person: unticked, Markers only draws the markers alone.
- **The leaders.** When markers overlap at the zoom in hand, a thin line leads from each out to a tag with its colour and name, fanned round the knot; pressing the tag is pressing the marker. A moving vehicle carries its speed beside its marker.
- **Within a circle** replaces Who was near here: press it, then a place on the map, and a circle appears with a handle to widen it and a centre to move it; the list regroups to the cameras that passed inside with their spans, the lanes band the spells inside, **Tick these** keeps only them. Answered in the browser; nothing is kept.

## v1.191.0, 2026-11-02

```
Models: unchanged
Database: migrates (0104, a Document's kind)
```

Phase 12 chapter 5: the map pane on the incident page, and Save a picture of the map.

- **Map** on the incident page's panel, beside Cameras, when a camera of the incident has a path file: the same map as the Map tab's, scoped to the incident, following the incident's own clock (Play on the transport moves the markers; a press on a pip or a marker seeks the incident clock and brings that camera to the front of the wall). A foot row carries the count in view, Markers, Trails or Paths, the event kinds, Fit all, Save a picture and **Larger map**, which puts the map in the wall's place on the stage (the sound plays on) and back; the choice is remembered per person.
- **Save a picture** on the Map tab's transport and on the incident's map pane: the map as drawn, the markers at the clock's moment, a band with the title ("Map at 14:21:50, 2 Nov 2026"), the scale and the street map's attribution, kept as a **Document** on the incident shown (or, on the Map tab, on the camera pressed) so it is listed and exported with the reports. A picture Document has one page and no words: never compared, never put back in the reading line. Documents gains a `kind` (report or picture); every Document so far is a report.
- The map's host is one template (`map-host.html`) the Case page and the incident page share.

## v1.190.0, 2026-11-02

```
Models: unchanged
Database: unchanged
```

Phase 12 chapter 4: the names the cameras' files give, and where a line was said.

- **From the cameras' files**, a group in the speaker picker inside a case: the wearer of each body camera and the driver of each unit, as their path files name them ("Pat Doe, wore BWC2-1, from its path file"), offered as names to take for a speaker. The app matches no voice: the person chooses, as with any name; a name taken becomes a Person of the case as any name does.
- **where** on a line of the recording page, when the recording has a path file: whether the camera had a fix when the line was said, and the case's other cameras by distance at that moment ("At 14:26:28: 9082 30 m away, BWC3-1 410 m away"), with **On the map** opening the Map tab at that moment with the camera selected, where the street is named. Never a position in the answer.

## v1.189.0, 2026-11-02

```
Models: unchanged
Database: unchanged
```

Phase 12 chapter 3: the Readings.

- **The Readings list.** Each camera's row on the Map tab has **readings**: every moment its file records, with its time of day (camera on and off, activated, muted and back, lights, siren, brakes, crash sensor, bookmark, low battery, the top speed, stood still, no fix); a press goes there, lights the camera and opens the event's card where one is drawn.
- **Offer to the chronology**, on a reading and on an event's card: a Proposed event on the recording at that moment, "From the camera's file", in your name, for Accept or Dismiss on the Proposed events tab as any proposal; offered once; withheld with the reason while that tab is off. One audit row, never a position.
- **Who was near here** on the transport: press it, then a place on the map, and a card says which cameras came within 50 m of that place on the day and when, each a press to go there. Answered in the browser from the paths it already holds; nothing is asked of the server.
- A muted spell now knows when the mic came back (on the lanes, in the readings and in what Gideon is told), and an in-car unit's speed is drawn as a trace along its lane.

## v1.188.0, 2026-11-02

```
Models: unchanged
Database: unchanged
```

Phase 12 chapter 2: the path file's clock, and the readings beside the record.

- **An in-car unit's path file places its video on the case's clock.** The file carries the unit's own wall clock on every reading; when it is added to a video that nothing has placed, the video is placed from it ("from its path file", Clear when the file's first and last readings agree, Likely otherwise), in the name of the person who added the file, with the usual row. The stamp and anything a person chose stand; removing the file takes the clock with it; replacing places afresh (ADR 0027 amended).
- **The readings beside the record.** The memo's facts sheet and the comparison with the report read each camera's own file beside the cameras' record, with the same rule the chats have, so a claim about the lights, the siren or a camera turned off is checked against the file that knows. The timeline report prints "The cameras' own files", one line per camera, after the cameras' table.
- `./transcribe folders`, `install`, `upgrade` and `basemap` no longer claim to have made every data folder on every run: the check now asks with sudo, since the data folder is the app's and not the operator's to read.

## v1.187.0, 2026-11-02

```
Models: unchanged
Database: migrates (0103, the camera's path)
```

Phase 12 chapter 1, the cameras on a map (the drawing `docs/spec/mockups/phase-12-map.html`, "It stands" on 2026-11-02; `docs/spec/SPEC-PHASE-12.md`, ADR 0029).

- **The path file.** A body-worn or in-car camera's export leaves a small text file beside the video (`.vtt`, one JSON reading a second: the position, the microphone, and for an in-car unit its own clock, speed, lights, siren, brakes and bookmark). The app keeps it on the Recording as its **Path file**, read once into **Fixes** and marks; the file goes with the recording and is never served. What is not a path file is refused with the reason; a file with no position is kept for its readings.
- **The Map tab** on a case, between Incidents and Clips: **Add path files** takes a folder's worth and matches each to its video by name; the rest come back to settle (flagged with the why and Add anyway, Replace, a chooser for an unmatched one, the reason for a refused one). Every camera's path on the street map, or on plain ground when none is installed, on one clock one day at a time: Play, the speed, the strip with a lane per camera, the markers moving, the trails (Markers only, Trails, Whole paths), the events to press (camera on and off, lights, siren, mic, bookmarks, notes) with a card that says what and when and offers Play here, Add a note and Clip from here; ‹ event and event › step through them. The list beside the map says how many cameras are in view and folds the rest; a press flies to the camera; **Play here** opens the Preview's window at the clock's moment, exactly, and the markers follow the video. **Note here** writes a note on the selected camera at the moment. **Larger map** and the browser's full screen. A camera not on the clock is listed with **Show on its own**.
- **The camera's clock** for the map: the path file's own clock (Clear or Likely), then the recording's clock, then the file's time, then the minute in its name read as UTC (**By its name**); else off the clock. The path file places nothing on the case's chronology yet (release 2).
- **Gideon knows the readings.** The case chat and the incident chat are told, beside the cameras' placements, each camera's readings in the office's time of day: when the recording began and ended, when the officer activated the camera (the minute before is the buffer, without sound), the lights and siren on and off, brakes, bookmarks, the top speed, standing still, no fix, and which cameras were within 50 m of each other and when; never a coordinate. "When were the lights turned on" and "when did the officer turn the camera on" are answered from the files alone.
- **The street map** is one file the Admin cuts once on a workstation (`docs/research/basemap.md`) and places with `./transcribe basemap <file>`; Caddy serves it from a third read-only root to signed-in browsers; the Status page says whether it is there. The drawing library and the map's style, fonts and sprites are vendored (`app/static/vendor/README.md`); nothing on the tab reaches outside the office.
- **Joined to the case**: **On the map** on an incident's row and page (the tab scoped to the incident), on a search hit, a Notes row and a chronology or Proposed events entry (the tab at that camera's moment); Home's case card and the Details tab count the cameras on the map; a camera's clips sit on its lane; cameras that kept within 50 m for over five minutes outside any incident are offered as one, through the Incidents tab's own Make it.
- **Maps** on the Features page (shipped On) turns the tab, the endpoints and the street map off; files already there stay.

## v1.186.1, 2026-11-02

```
Models: unchanged
Database: unchanged
```

Two faults met on the first evening of v1.186.0, both found by the maintainer on an aircraft camera's video.

- **A camera's date in any form it burns it.** The Recording's clock read only three date forms (month/day/year, ISO, month-day-year with hyphens), so a camera that prints its date as day, month letters and year with no separators had its time read and checked and still stood as not on the clock, and the panel offered to place it by hand. One reader now knows every form a camera is known to burn (with and without separators, either case, a two-digit year only in that last form), used by the clock, the strip's incident days and the pages' words. No re-read: the stamp wins, so such videos take their clocks by themselves after the upgrade. Three of the office's videos stood this way.
- **A video placed by the day alone can be undone.** It has a day and no hour, so it had no bar to press and sat on no panel: nothing on any page could take it off the clock or give it a time. It now sits on the Not-on-the-clock panel too, last, "Placed by the day alone, no hour, on 2 Nov 2026", with **Take off the clock**, Type a time and the file's time, and no sound line, since it is never matched; the chips and the Date strip count it on its own day; and the **Time unknown** head on the Notes tab's chronology offers **Set its time** and **Take off the clock** for each recording whose notes land there.

## v1.186.0, 2026-11-02

```
Models: unchanged
Database: migrates (0102, the clock match and a recording placed by sound)
```

The panel for what is not on the clock, with placing by sound, the third and last release from the drawing `docs/spec/mockups/phase-10-incidents-by-day.html`, which stands.

- **Not on the clock, one place.** Under the Incidents tab's cards, a panel lists every video of the case with no clock: one row each with its still, what its file says ("File says 6 Nov 2025 20:25:58." or "No time in its file."), what its sound says, and the presses it earns. The five the app can say most about come first, a Clear sound line, then Likely, then a file time, then nothing, with "show all". The strip's rail is gone from the Incidents tab; audio with notes keeps the Notes tab's rail.
- **Placing by sound.** When a video lands with no clock in its picture, and whenever a video of the case is placed, the media worker compares its sound with the placed videos of its file's day, near the file's own time, the way the probe found trustworthy (v1.183.0); with no time in its file, every placed video over the whole range, which is only ever Unclear. The best match is one line, "Sound lines up with BWC2-1 from 20:26:04", with its surety word and **Place it there**, which writes the recording's clock as **by sound** with the match's strength and the video it followed (ADR 0027 widened), or **Not this**, which sets the suggestion aside. An Unclear match is shown and never offered; the app places nothing by itself. Placing from the file, typing a time and placing by the day stay on every row.
- **The surety on every bar.** The strip's bars carry the surety word on their label (BWC1-1 · Clear), as the drawing had it, with why on hover.
- **The chips and the Date strip** count the day's videos not on the clock, by the file's day, and the Date strip wears a ring over such a day.
- **Match by sound** governs the panel's sound line as it governs the Cameras tab's.
- **The Notes tab's rail** keeps its chips for recordings with notes and no clock; a video among them says what the panel says of its sound, with Place it there.

## v1.185.0, 2026-11-02

```
Models: unchanged
Database: unchanged
```

The stills on the Incidents tab, the second of three releases from the drawing `docs/spec/mockups/phase-10-incidents-by-day.html`, which stands.

- **A still to choose by.** Every forming card shows one frame of each of its videos at the same moment, the span's start, with the camera's name over the picture and the moment in its corner, which is the quickest way to see that three cameras were at one stop, or that one of them was somewhere else. A day card shows each loose video at its own start. A card shows six at most and says how many more wait in the picker.
- **The picker shows a still on every row**, cut at the span's start from that camera (or at its own start for a same-day row), as the rows come into view, eight in flight at a time.
- **Cut on request, never kept.** A still is one frame cut from the playback copy by the grabber the notes export uses, by a small address of its own that only a person who may open the recording can read, sent private and never stored on the disk of the machine that looked, as Phase 4 rules. A frame that cannot be cut leaves the box saying "no still". The strip's minute read redraws nothing, and cuts nothing again, while the day is unchanged.

The panel for what is not on the clock, with placing by sound, is the third release.

## v1.184.0, 2026-11-02

```
Models: unchanged
Database: unchanged
```

The same day on the Incidents tab, the first of three releases from the drawing `docs/spec/mockups/phase-10-incidents-by-day.html`, which stands.

- **The same day, suggested.** The loose videos of a day that sit in no forming bracket, two or more, or one beside an incident or a forming one, get a dotted bracket each on the strip and a day card after the forming cards: their names, how they stand in time to the day's incidents and forming ones, and Add to the forming one (or to the day's incident), Choose myself, and Its own matter, which puts the set away. They are never called an incident until one is made.
- **The picker lists the day's other loose videos** outside its span last and unticked, "same day, not in the span", so a related camera is one tick away.
- **Days whose videos ran together are marked** with a dot, on the strip's day chips and on the Notes tab's Date strip, whether or not they are in an incident; hover says the counts. The lead counts the days to look at.

The stills and the panel for what is not on the clock are the next two releases.

## v1.183.0, 2026-11-02

```
Models: unchanged
Database: migrates (0101, the match's surety on a camera)
```

The sound match, made safe, with a surety word on every placed camera, from the probe on the office's own cameras (`docs/research/sound-match.md`, 2026-11-02) at the maintainer's word.

- **A match is never applied blind.** The probe found the match accurate near a known shift and unreliable over an unknown one, with its strength saying nothing there: at the old line four of six pairs that never overlapped would have been placed as Matched by sound. Now a match is looked for within a minute of the files' own times first and applied as **Clear** at 1.8 or more; else within ten minutes, applied as **Likely** when it agrees with that time to two seconds at 1.5 or more; a match found anywhere else, including over the whole recording when the files carry no time, is **Unclear**, shown with its lag and Use it anyway, and never applied by the app.
- **A surety word beside every placed pill**, on the Cameras tab's tiles and the Sync sheet's rows, with why on hover: Clear (from its clock checked on two frames, or a clear sound match), Likely (from its clock read once, or a likely sound match), Unclear (a sound match the person placed anyway), As typed (by hand), Unchecked (from its file), Not placed. The glossary gains **Surety**.
- **The research note** carries the probe's figures and what is still open.

## v1.182.0, 2026-11-02

```
Models: unchanged
Database: unchanged
```

The Upload page reorganised, at the maintainer's word, from the drawing `docs/spec/mockups/phase-8-upload-page.html` (Figure C, with the short captions standing).

- **A fault fixed.** Since v1.174.0 the page's step list was opened twice, so the three steps were laid out inside the left half of the page: every card half its width, every caption wrapped, the settings card 688 pixels tall and the page 1,221 on a laptop, with Upload and transcribe far under the fold. The spec's layout is back: Choose files on the left, Settings over Check and start on the right.
- **The settings card tightened.** The ticks (Tell the speakers apart, Translate to English, the summary tonight, the email, Enrich with vision when offered) sit two across, each with a one-line caption standing under it and its longer help behind a small question mark; **Show the help** in the card's head puts every help line back, remembered in the browser. More options names what it holds. Bulk transcription shares the card and takes this with it.
- **The start row pinned.** The count, the size and Upload and transcribe sit in one row at the foot of Check and start, pinned to the window's foot from 1280 wide while the page is taller than it, so the button is always in view as the spec asks.
- **Smaller words up top.** The lead sits beside the title from 1280 and carries "Nothing leaves this building", which stood at the foot; "which files" is a link on the limits line rather than a fold of its own.

## v1.181.0, 2026-11-02

```
Models: unchanged
Database: unchanged
```

Four things at the maintainer's word, two of them from the load test of 2026-10-30 (the web tier handled about 100 busy people comfortably; the four web processes, not the server, set the ceiling).

- **The web tier's size reaches the app.** `GUNICORN_WORKERS` and `GUNICORN_THREADS` were read by the app's start script but never passed in by the Compose file, so a value in `.env` was ignored. They are passed now and listed in `.env.example`; four by four stays the default, so nothing changes on the day.
- **Home no longer waits on a stalled service.** Home and the Upload page asked the transcription service whether it was up on every load and waited up to five seconds each when it stalled. The answer is kept for thirty seconds and the wait is two; a batch is still checked directly before it is made.
- **Refused uploads go.** A refused upload's row stays a week with its reason, says "goes by itself on" the date, and carries **Remove** on the row; the case's Recordings tab says how many were refused and offers **Remove all refused**. An hourly sweep removes the rest after the week. Nothing transcribed is lost: a refused file never was.
- **The Panel's Save floats at the top.** The tray's bar (the changes waiting, Apply, Cancel all) sits at the top of the window instead of the foot, one line with the changes folded under their count; and a settings page shows a bar at the top the moment a field differs from what it loaded with, "Changes on this page are not in the tray yet", with Put changes in the tray on it.

## v1.180.1, 2026-10-30

```
Models: unchanged
Database: unchanged
```

Two fixes to the Incidents tab's strip, at the maintainer's word.

- **Incidents proposed governs the cards.** While the Panel's Incidents proposed is Off, the strip and its lanes show but no forming card is drawn, as the setting's intent is this: v1.180.0 drew the cards with only Not these on them.
- **No table of every video under the incidents.** The folded "Videos in this case" is gone from the tab; the recordings list carries each video's clock and incident, and New incident keeps its own tick list.

## v1.180.0, 2026-10-30

```
Models: unchanged
Database: unchanged
```

The Incidents tab as a strip (Phase 10 chapter 5, the first of two releases; the drawing `docs/spec/mockups/phase-10-incidents-tab.html` stands).

- **The strip.** At the top of a case's Incidents tab, the day's videos on their clocks as the Notes tab's chronology draws them, the notes lane, the incidents lane, and a new **forming lane**: a dashed bracket wherever two or more videos overlap on the clock with notes gathering under them, with **Make it**, which opens the picker with those videos ticked. A run with no notes is drawn faint and makes nothing. The days are chips with their counts; the tab opens on the day with the most forming. The strip reads again each minute while the tab is open, so a note written elsewhere shows here.
- **The forming cards.** Under the strip, beside the clocks' offers: the day's forming brackets with notes, three cards in all, the most noted first, each with its span, its videos, the note marks, the sitting bar, Make it, Choose myself and Not these. Not these on a forming one keeps the same key as the clocks' offer for those videos, so either puts both away.
- **The lead** counts incidents and forming ones; the videos table folds under "Videos in this case" and opens by itself only while a video is neither on the clock nor in an incident.
- **Not these** from the offer's form lands back on the Incidents tab.

The glossary gains **Forming**. No new setting: Incidents proposed governs the lane's buttons and the cards. Placing a clockless video by its sound is the second release.

## v1.179.1, 2026-10-30

```
Models: unchanged
Database: unchanged
```

- **The Search tab shows the search alone.** The case's Search tab drew the whole Recordings tab beneath its box and hits: the list of every recording, its pills and its tools. The tab now shows the box, and the hits once something is asked, and nothing else. A template change, at the maintainer's word; nothing in the search itself changes.

## v1.179.0, 2026-10-30

```
Models: unchanged
Database: unchanged
```

The polish run's fifth release, from the dark walk: thirty pages measured in dark, one fault found.

- **The chronology's cameras in dark.** On the Notes tab's Chronology shape and the Proposed events tab, each camera's entry number, its bar in the band and its legend swatch were painted in the light palette's hex the server names (the colour the exports draw with), while their ink turned dark with the theme: 3.1 to 3.6 to 1 at the label size, under the line. The page now paints each camera in its own token (`--sp1` to `--sp8`), so dark gets the look's dark palette, 8 to 1 and above, and light is as it was. The exports are unchanged.
- **The look's quiet borders, written down.** The borders of controls and the pills' fills sit under the accessibility boundary by the same margin in both themes, on purpose; `docs/the-look.md` says so and why.

## v1.178.0, 2026-10-30

```
Models: unchanged
Database: unchanged
```

The polish run's fourth release: every type size on the look's scale, as decided from the drawing `docs/spec/mockups/phase-8-type-scale.html`.

- **The tables, the rail's names and buttons, the top bar's name, the tabs, the banner and the toast** are the body size, 15 pixels; they were 14. A list reads as the page's text, and the rail as part of the page.
- **The dense parts** are the small size, 13 pixels; they were 12: the chips that narrow a list, a voice's chain and its words, a person card's chain, a chronology entry's line and its sheet, the guided Speakers page's quoted samples, the picker's facts, the quota notice.
- **The figures:** the guided Speakers page's question at the heading size, its second line and a person card's name at the body size; the count beside its words stays at 20 and the lines of a transcript being read stay at 16, both now named in the look (`--t-count`, `--t-reading`). The stylesheet writes no size in pixels any more, and a test keeps it so.

## v1.177.0, 2026-10-30

```
Models: unchanged
Database: unchanged
```

The polish run's third release, the stylesheet's own tidy-up. Nothing a person sees changes; the same look now lives in one place.

- **Type sizes on the look's scale are their tokens.** Forty-nine sizes written as pixels (11, 13, 15 and 22) now name the scale's token; a size changed once changes everywhere. The sizes off the scale (12 and 14 pixels in the tables, the rail's names and the dense panels; 16, 18 and 20 in a few figures) are listed in the findings for a decision, since moving them changes the look.
- **Inline styles into classes.** 145 of the templates' 241 inline styles, the common margins, gaps and widths, are a small set of spacing classes named once in the stylesheet, marked to win as an inline style did; measured on every page, each class computes to the value it replaced. The 96 left are values computed per element (a bar's width, a speaker's colour) and one-offs.
- **No browser pop-ups.** The chronology's five bare alerts are the app's own toasts.

## v1.176.0, 2026-10-29

```
Models: unchanged
Database: unchanged
```

The polish run's motion release: what the walk of twenty-seven pages measured as a jump, fixed so that what arrives after the paint keeps its place.

- **The recording page.** Twelve grey rows in the lines' own shape stand in the transcript column until the script draws the lines, so the column is never blank then full; and the case rail's fold is decided before the page paints (the script had folded it after the paint on a window under 900 tall or 1280 wide, and the page jumped).
- **The incident page.** One grey lane per camera is drawn by the page itself, so the strip has its height from the first paint and the work area never jumps when the script draws the lanes.
- **The Notes tab's Chronology shape and the Proposed events tab.** The box keeps a height and shows three grey rows while it reads, so the page does not jump when the chronology lands.
- **Playback on the Notes tab's Page shape** touches the lit line and the play button only when they change; it had cleared and set the lit line's class on every line dozens of times a second and rebuilt the button on every tick.
- The grey placeholders breathe gently, and keep still for a person who has asked for reduced motion.

## v1.175.1, 2026-10-29

```
Models: unchanged
Database: unchanged
```

- **The Notes tab's Page shape opens silent, this time for real.** v1.173.0 stopped the script from pressing play as the shape opened, but the Preview's media element carried the browser's own autoplay attribute and started the recording regardless; the motion walk on the server caught it playing at open. The attribute is gone, and a recording starts only when the script's own play() is called for a press. The same held for every Preview opened quietly.

## v1.175.0, 2026-10-29

```
Models: unchanged
Database: unchanged
```

The polish run's first release: what a walk of twenty-seven pages at laptop and wide-screen widths measured, light and dark (the findings page is the maintainer's; the app is used on PCs, so nothing is tuned for a phone or a tablet).

- **Tables that ran off the right or crushed a name.** The Panel's Audit log had run off the right at every laptop width: its cells wrap at words, its filters sit above the table until 1500 wide, and the table scrolls inside its own box when it must (it fits at 1912), never the page; the Users table's email and figures cells have a floor and the table scrolls in its box, having wrapped a word a line at every width; the name column of the case's Recordings, Incidents, loose-recordings and clips tables is floored by its own class, since the old floor sat on the tick column, and the notes column beside it has a floor too.
- **No type under 11 pixels.** The chronology's lane labels (camera names, words, peak marks) and the strip's swap button were 9 and 10 pixels; they are the label size now.
- **Contrast.** The green "ok" pill's ink is darker in light (5.8 to 1 against its soft background, was 4.4); the Panel's "changed" mark reads as amber ink, not the line's yellow (6.3, was 2.3); citation links have a lighter shade in dark (6.9, was 3.5).
- **Keyboard focus** is visible again on the incident's event lines, the player bar's buttons and the event card; three rules had removed the ring.
- **The incident page has an h1**, the incident's name, drawn as before.

## v1.174.0, 2026-10-29

```
Models: unchanged
Database: unchanged
```

- **Bulk transcription has the whole settings card.** The Upload page's settings, folded under the files with one line saying what is set: Tell the speakers apart and the speaker count, Translate to English, the spoken language, vocabulary, context, clean-up, and the email and vision ticks when offered; a file's chip (Same as batch, Own settings) opens the card for that file alone, as the Upload page's exceptions do. The case-bound settings (Add to case, Recording type, Summaries tonight) are not there. The card is one piece shared by both pages (`templates/upload-settings.html`, `static/upload-settings.js`). Drawn in `docs/spec/mockups/phase-8-bulk-transcription-settings.html`.
- **Every batch from Upload files goes into a case.** The "Where do they go?" question with This session only is gone, now that Bulk transcription is the door for a session's own transcripts; the one question at the top is "Into which case?", with the recording type beside it. A person with no case yet is sent to make one, or to Bulk transcription. With Folder management off the page is as it was. Phase 8 chapter 13 amended, with notes on Phase 1, 2 and 4.

## v1.173.0, 2026-10-29

```
Models: unchanged
Database: unchanged
```

- **Bulk transcription, a place in the rail.** Under Home, "Files in, transcripts out, nothing kept": one page for the errand of getting transcripts of a set of files. Drop the files, two options (Translate to English, the spoken language), Start; the same page lists each file and where it stands, offers the download of what is ready from the first transcript, and ends as the download with Done with these and Transcribe more. Under it an ordinary batch of this session, never in a case, so it is also under My recordings and on Home's Ready to download. The rail's item carries the count while it runs and Ready while a download waits. Home gains one sentence in This session's empty state. Drawn in `docs/spec/mockups/phase-8-bulk-transcription.html`; Phase 8 chapter 13 amended; the glossary gains Bulk transcription.
- **The brand mark.** A voice of six bars in a ring, in the accent colour and nothing filled, the Sixth Amendment counted rather than drawn; the name in two weights. The favicon, the sign-in card (where no office logo is uploaded) and the Ask Gideon button and drawer head wear the same mark. Drawn in `docs/spec/mockups/phase-8-brand-mark.html`, option H.
- **The Notes tab's Page shape opens quiet.** Opening the shape showed the first note's moment and played it; now nothing plays until a note is pressed, or Previous or Next.
- **The case head's Notes page button is gone.** The Page shape is the Notes tab's third shape, reached from the tab's toggle (Rows | Chronology | Page) and from a note's "on the page" link; the head keeps Add recordings alone.
- **Phase 11 stage 0: the contracts and the sandbox, no code in the app.** `docs/api/pipeline-v1.yaml` (the pipeline service's API and the Result, version 1), `docs/api/product-v1.yaml` (the product API's sign-in, cases and recordings), `docs/api/README.md` (the rules both keep), `docs/sandbox.md` (the app on a workstation for the front end team), and a test that the documents parse, every reference resolves and the reason classes are the app's own.
- **Phase 11 specified, nothing built.** `docs/spec/SPEC-PHASE-11.md` and ADR 0028: the pipeline as a service of its own with the app as its first client, the product's records as an API under `/api/v1/`, and the other front end (`gideon-frontend`) on the box behind Caddy; five stages, each waiting for its own word. The glossary gains Pipeline, Pipeline service, Result, Product API, Client and Front end.

## v1.172.1, 2026-10-29

```
Models: unchanged
Database: unchanged
```

- **The Page shape read the wrong address.** On the server the shape said "The notes could not be read" and drew nothing: the case page already carries a `list_url`, the recordings' CSV download, and it overrode the desk's list address in the page's context, so the desk fetched a spreadsheet and could not read it as the notes. The desk's addresses have keys of their own now, and a test pins that the desk reads the notes' list address.

## v1.172.0, 2026-10-29

```
Models: unchanged
Database: unchanged
```

- **The Notes page is the Notes tab's third shape (Phase 9 chapter 4 amended; the drawing `docs/spec/mockups/phase-10-notes-page-as-a-shape.html`).** The toggle reads Rows | Chronology | Page, remembered per person as before, and the address carries the shape. The Notes page button beside Add recordings opens the tab in the Page shape; the tab's own Notes page button went. Everything the page does stays, drawn inside the tab: the notes as the left column with the pills, Find, the Recordings list with Listen through and Previous and Next; the recording in hand on the right with its one player bar, the waveform, the lines around the moment, Note at this moment, Mark reviewed, the Overview fold, Open the call over the page, the grip and the keyboard, which are the shape's alone while it is open. Its Chronology and Details panels went, being the Chronology shape and the Details tab; its Export menu's two downloads sit on the tab's lead, where Download the list joins Download notes. The old address redirects to the shape with the note it named.

## v1.171.1, 2026-10-29

```
Models: unchanged
Database: unchanged
```

- **A smoother page change.** Every press loads a whole page, and between the old paint and the new the browser showed its own blank canvas: a white flash in the dark theme, a flicker in the light. The page's root now takes the theme's background and the page says it supports both schemes, so the blank is the theme's colour; and the browser is asked to crossfade from one page to the next, with the top line, the rail and the case's tabs held still while only the content fades (cross-document view transitions, in Chrome and Edge since mid-2024 and Safari since late 2024; a browser without them keeps the old behaviour, and a person who asked their system for less motion gets none). Nothing is prefetched or prerendered: opening a page is a use of the case and, for an Admin, an audit row, and a hover must open nothing.

## v1.171.0, 2026-10-29

```
Models: unchanged
Database: unchanged
```

- **The case bar (Phase 8 chapter 1 amended; the drawing `docs/spec/mockups/phase-10-case-bar.html`).** Every page that belongs to a case now carries the case page's head at its top: the case's name, a link, then the case's tabs with their counts in the same place, the tab the page lives under lit with the page's own name after it, so a recording, an incident, a document, the Notes page or a Speakers page reads as the tab's content one level deeper and any other part of the case is one press away. The case page's own bar is drawn from the same helper, so there is one bar. The deeper pages' own ways back went with it: the recording page's back arrow and crumb, the incident page's "in the case" and Back to the case, the Notes page's Back to the case; the finer links stay. A narrow window scrolls the bar sideways; a page opened in a window of its own shows none. The case page itself is unchanged.

## v1.170.1, 2026-10-29

```
Models: unchanged
Database: unchanged
```

- **Placing a recording before any day exists (Phase 10 chapter 1 amended; the drawing `docs/spec/mockups/phase-10-place-without-a-day.html`).** The Notes tab's chronology drew the rail of recordings to place only inside a day, so a case whose first note landed on a recording with no clock, which is what accepting a proposed event on a phone call does, showed a message pointing at a rail it never drew. The rail and Place recordings now show with the message; with no day to borrow from, the place box's date is typed, never today's, and after a placing the chronology opens on the day typed. The Proposed events tab's Not yet placed group carries Place recordings too, and stays on the tab, redrawn on that day. In a mixed case nothing moves: cameras whose clocks were read place themselves, the rest wait on the rail as before.

## v1.170.0, 2026-10-29

```
Models: unchanged
Database: migrates (0100: a comparison with the case as its home, and its child readings)
```

- **The comparison against the case (Phase 10 chapter 4, the third release; the drawing `docs/spec/mockups/phase-10-proposed-events-and-comparison.html`).** The Documents tab gains the column Against the case and, per document, Compare with the case or Comparison. The report is read against every recording of the case that has a transcript, one reading each in turn as a recording's comparison reads a transcript and its Digest, the state line saying how far it has got; the findings gather on one layer under the table, each naming its recording, in day and time order on the case's clock with By recording as the other order; a moment plays in the Preview's window. The document keeps its home, and the comparison inside an incident and on a recording are untouched.
- **The acts on the layer** reach the finding's own reading: Dismiss, Undo, Note, and Make it a note, which writes the note on that recording at the moment, saying it came from the report. A Not on camera finding opens the Preview's window on its recording with Make it a note here in the foot, which writes the note at the moment the player is at.
- **Stale and again.** A recording landed since the run is counted on the state line; Compare again replaces the run. Comparison to Word for the case names the recordings and adds a Recording column.
- **Audit rows.** Comparison run per reading as today, and one for the whole case with the recordings count and how many were read. Never a paragraph's words or a claim.

## v1.169.0, 2026-10-29

```
Models: unchanged
Database: migrates (0099: one Propose events run per case)
```

- **The Proposed events tab (Phase 10 chapter 4, the second release; the drawing `docs/spec/mockups/phase-10-proposed-events-and-comparison.html`).** The case's tabs run Recordings, Search, Proposed events, Notes, Documents, Incidents, Clips, Speakers, Details. The new tab lists every proposed event of the case in the chronology's shape: the days with proposals, the ruler and the span drag, the recordings' band on the case's clock, a lane of the proposals above a quiet lane of the day's notes, the incidents lane, and the entries in spells with the sentence, Why it matters, the line it rests on, the source pill, the incident it was proposed for or its camera is in, and Accept, Accept and edit (the sentence in a box to write over) and Dismiss; an accepted entry stays, greyed, saying which note it became and whose; one on a recording with no clock waits under Not yet placed. Accept all and Dismiss all on the lead.
- **Propose events over the whole case.** The button on the tab reads every recording in the case that has a transcript: the watch phrases first, saved as found, then the assistant's judgement in windows with the second look, each recording on its own times, told what the office has noted on it; Look for as on an incident. The run's own waiting proposals are replaced, an incident's and the dismissed stay, and nothing is proposed within five seconds of a note or a proposal already there. One run at a time per case, on the llm queue, with the time expectation under the button and "Not yet read" naming recordings landed since the last run.
- **The Preview's window from a proposal.** A press on a proposal's time opens the window at the moment with the lines under it, the proposal, its source and why in a strip above them, and Accept, Accept and edit and Dismiss in its foot; the tab redraws behind it.
- The tab is hidden when the assistant is Off and no watch phrases are listed; its count is the proposals waiting in the case.
- **Audit rows.** Events proposed with whole_case and the counts; the AI assistant call with the case as its object. Never a sentence or the Look for's words.

## v1.168.0, 2026-10-29

```
Models: unchanged
Database: migrates (0098: the proposed events as rows on the recordings, and a note's origin)
```

- **A proposed event is a moment on a recording, and accepting it writes a note there (Phase 10 chapter 4, the first of three releases; the drawing `docs/spec/mockups/phase-10-proposed-events-and-comparison.html`).** Propose events and Look for on an incident now write Proposal rows on the cameras' recordings, their times seconds into each recording, and the incident's layer and strip read them on its clock as before. Accept is one press: the sentence becomes a note on the camera's line, or at the moment when nothing was said, in the acceptor's name; the Chronology shows it as the note event it already draws, its pill saying "from a proposed event" (a watch phrase, looked for), the why on the hover and in the exports, what it rested on kept; the memo's lines say it was accepted from a proposed event. The proposals waiting from before the upgrade stay as they are until accepted or dismissed; Accept on one writes the note too and the row goes.
- **Make it a note.** The comparison's Make it an event is Make it a note, on the incident page and on the recording page alike: the claim becomes a note on the recording at the moment, saying it came from the report, page and paragraph, with the mark and the why; a Not on camera finding still asks for the moment, and on an incident the note goes on the camera running then. The finding says which recording the note is on.
- **Where a note came from** shows under the line on the recording page, on the Notes tab's row, on the chronology's source pill and in Download notes; the AI notice prints on the Chronology's exports when any note came from the assistant's judgement, a Look for or the report. A note cleared forgets its origin.
- **Audit rows.** Proposal accepted (the source, on a line or at a moment, the incident, the case) and Proposal dismissed; the note's own row says it was written from a proposal. Never the sentence.
- Nothing else changes on the pages until the second release (the Proposed events tab) and the third (the comparison against the case on the Documents tab).

## v1.167.0, 2026-10-28

```
Models: unchanged
Database: migrates (0097: an incident remembers the span of the chronology it came from)
```

- **An incident from a span of the case's chronology (Phase 10 chapter 2; the drawing `docs/spec/mockups/phase-10-incident-from-span.html`).** With a span dragged, the lead offers Make an incident from this span, and a hint's bracket carries Make an incident for its own span. The sheet lists the recordings that ran in the span, the most noted ticked, with how each was placed and its span in the window; the rows with no notes wait behind Choose more; the count reads against Most cameras in an incident and the sitting bar redraws with each tick; a name is offered from the day and the span. Each camera arrives on the incident's clock as the case's clock has it: from its stamp, or by hand or from the file under the same person's name at the same start. The incident's Details say where it came from, with Open there.
- **Three guards against making an incident twice.** The case's incidents are drawn on the chronology as a lane of brackets under the Notes lane, each with its name and counts, a press opening it. Make on a span that touches an incident leads with Add to it: the recordings not yet in it ticked, the ones in it shown and not tickable, the incident widened when the span runs past it and the new span said before the press; Make a new one anyway stands second. A note on a camera outside an incident but inside its span gets one quiet line with Add the camera to the incident; a note on a camera already in it is an event of it as before and its entry wears the incident's pill, as does a spell whose notes are all events of one incident. Nothing is made without a press; nothing is merged by rule.
- **Audit rows.** Incident made (how: chronology) with the day and the span; Incident widened from the chronology with the span before and after and the count. Never a word of a note.

## v1.166.0, 2026-10-28

```
Models: unchanged
Database: unchanged
```

- **A note's time plays it here (the drawing `docs/spec/mockups/phase-8-notes-window.html`).** On the Notes tab a row's time is a play mark: it opens the Preview at the note's moment without leaving the tab, and the row is lit while it plays, as the chronology's entries have done. The note's words still open the recording page with the box ready, at the maintainer's choice; Open the recording in the Preview's foot goes there too. A note on an incident's event plays the camera it sits on, with All cameras opening the incident at that moment.
- **The Preview floats in a window of its own.** Where the page has no column for it and the screen is wide, the Preview takes the hearing window's frame, the coloured bar with the recording's title and the moment, Close in words, dragged by its bar and its place kept, without the dim: the Notes tab's rows and chronology, the Search tab's hits and a chat citation all open the same window where a sheet had slid up from the foot since v1.165.0. Under 900 px the sheet stays. The hearing window for a voice is unchanged.

## v1.165.0, 2026-10-28

```
Models: unchanged
Database: unchanged
```

- **About this case is a tab (the drawing `docs/spec/mockups/phase-8-case-details-tab.html`).** The case page's right column, which sat beside every tab with the case's facts, Rename, Share and Download all transcripts, the Team, Names and places and Delete case, is a last tab, **Details**, after Documents. Its blocks sit in two columns, This case and the Team on the left, Names and places on the right, Delete case alone at the foot as before; on a narrow window they stack. Nothing in them changed in what it does: Rename, Share, Transfer, the Team's buttons, the spellings and the Add row keep their script and their addresses.
- **Every tab takes the whole width.** The recordings list gets back the room it was losing to the column, so Assigned to, Vision, Incident and Added fit without wrapping, and the case's chronology on the Notes tab gains the same. The Preview, which opened at the top of that column for a citation or a hit, floats over the page's corner as it does on pages with no right column.

## v1.164.1, 2026-10-28

```
Models: unchanged
Database: unchanged
```

Three things the maintainer met on the server's first look at the case's chronology.

- **The drag that looks closer grew out from both sides of the press.** The ruler's tick labels are centred on their times, and the same style caught the selection box, so it was centred on the start instead of growing from it. The drag now has a track of its own under the ruler, a dashed strip that says "Drag across a span to look closer", lit on hover, with the span's times shown while it is drawn; a chip from the rail is dropped on the same track to place a recording there.
- **The bars' labels bled past the bars.** The label now sits inside the bar, cut to its width with an ellipsis: the camera's id from its stamp, else the title shortened, with the note count only where there is room; a bar too narrow for a name carries none. The whole title, the count and the placement are on hover.
- **Cancel on the Place recordings sheet did nothing.** The sheet has Close at the top and Cancel at the bottom, and only the first was wired; every Close and Cancel in a layer now closes it.

## v1.164.0, 2026-10-28

```
Models: unchanged
Database: migrates
```

Migrations 0095 and 0096: a Recording's clock (five columns: the date, the second of the day, how it was placed, by whom, when) and To check on a line's note and a note at a moment. Nothing already stored changes.

- **The case's chronology (Phase 10 chapter 1, ADR 0027; the drawing `docs/spec/mockups/phase-10-case-chronology.html`).** Every note in a case laid on one clock without an incident. On the case page's Notes tab a toggle **Rows | Chronology**, kept by the browser per person; on the Notes page a **Chronology** panel beside Recordings and Details, the player beside it. One day at a time under the **Date strip** (a bar per day with notes, its height the count, under its month; the arrow keys step days; on a one-day case one tall bar and the day is the tool). The ruler fits the day's notes; a drag across it looks closer at an hour, with Back to the day, the span kept in the address. The band in one of three shapes the day's recordings choose: lanes in colour up to six overlapping; packed lanes when more are spread over the day, six at most then the fold; the **Coverage lane** when more than six overlap, a shaded strip of how many were running with bars for the eight most noted, a press on the shade listing every recording running then. Opened, the band is capped at eight rows and scrolls inside itself with the ruler and the lane pinned; Show fewer returns. The **Notes lane**: a mark per note in its recording's colour, clusters as counts, hover for the words, press to light and play. Hints wherever two or more videos overlap under a cluster of marks, "3 cameras, 6 notes, 20:24 to 21:05". The spells of entries as the incident's Timeline view draws them, folded to their headings past forty notes with Open all; an entry's time plays the moment in the page's own Preview or the Notes page's player, its words edit the note in place, To check is pressed on or off by anyone on the case, a bar pressed lights its entries.
- **Placing a recording whose time is not known.** A video with a read clock places itself (unchecked ones say so). Anything else sits on the rail above the ruler with its note count until placed: dragged onto the ruler with a guide and the time, or pressed, both opening "Place … by hand?" with Date, Starts at, "The day alone; the time is not known" and, where the file carries a time, "Use the file's time"; **Place recordings** opens a sheet to place many at once, a play mark on each row to hear the date said. A recording placed by the day alone sits in a **Time unknown on <day>** band. The placement is kept on the recording as its clock (ADR 0027), named and reversible: a placed bar pressed opens Move or Take off the clock; a stamp read later takes over. Audit rows Recording placed on the clock (the how, never a time) and Recording taken off the clock.
- **Exports.** Chronology to Word, for the day or every day: the Timeline report's shape with a still per entry on a video, the words heard around it, the note and the writer; and as a spreadsheet. The audit row Chronology exported with the format and the scope, never a word.
- **Nothing new to set.** The band's fold at eight, the cap at eight rows, the fold of spells at forty and the ten-minute spell gap are the page's constants; the exports read the Incidents page's report settings. No incident is touched: Phase 10 chapter 2, an incident made from a span of the chronology, is the next release.

## v1.163.2, 2026-10-28

```
Models: unchanged
Database: unchanged
```

- **Retry for a failed Job, on the case page and My recordings.** Phase 1 says a failed media step and a failed Job are both offered a Retry, but both pages offered it only for a failed media step: a recording whose Job failed had Delete as its only way, which is what the maintainer met on the body camera of v1.163.1. The row's Details now offer Retry for a failed Job too.
- **The case page's rows carry the new flags.** v1.163.1 taught the rows "Waiting for the recogniser" and "Failed", but only on Home, My recordings and the Panel; the case page builds its rows itself and still read Ready. It reads the same words now.

## v1.163.1, 2026-10-28

```
Models: unchanged
Database: migrates
```

Migration 0094: one column on a Job, when a held hand-over began. Nothing already stored changes. The recogniser image is rebuilt; the models do not move.

- **A recording uploaded while the recogniser was busy was refused and failed for good.** On 27 October a body camera in a batch under Qwen3-ASR failed three seconds after its upload as "The transcription service refused this app. Contact IT.", and its row read Ready though nothing had been transcribed. The chain: the recogniser container did the model's work inside its asynchronous handler, so while a piece was recognised it answered nothing, not even its health check; the WhisperX service probes that health check for three seconds when a job is submitted, got no answer, and refused the job with `503 recogniser_unavailable`; the app treated any unexpected status as a refusal of the app itself and failed the Job with no retry.
- **The recogniser answers its health check while it works.** The model's work on a piece runs on a thread, off the event loop, one piece at a time under the lock as before. A job submitted while another's pieces run is accepted and waits in the service's line.
- **A service that was there but not answering is a wait, not a refusal.** A `503` at the hand-over carries the service's own reason (`recogniser_unavailable`, `diarizer_unavailable`), and a `502`, `503` or `504` with no body, or an unreachable service, is `service_unreachable`. For those three the Job is held in line and handed over again by the minute sweep, for half an hour at most, then fails with that reason and a plain message ("The recogniser did not answer for half an hour. Check that its container is running, or choose the Whisper recogniser."). A refusal of the request itself or of the app's token fails at once, as before.
- **The row tells the truth.** A held Job reads "Waiting for the recogniser", "Waiting for the diarizer" or "Waiting for the transcription service"; a Job that failed on a recording never transcribed reads Failed, with Retry in the row's Details, where it used to read Ready and could not be opened.

## v1.163.0, 2026-10-27

```
Models: unchanged
Database: migrates
```

Migration 0093: two columns on a Transcript, its share of a Reading and when it was counted. Nothing already stored changes; the shares are counted the first time a case page is drawn.

- **One reading (Phase 9 chapter 6; the drawing `docs/spec/mockups/phase-9-one-reading.html`).** The incidents say how full a Sitting is; now a case says how full it is and what a question will do with it. A strip on the case page under the head's pills, on every tab: "One reading · 4 of 120 hours" in green when the whole case fits one Reading; "4 readings · 38 of 120 hours" in amber when a question reads it whole in several Readings, with a tick where each parts, "room for about 82 hours more" and the sentence that it takes a few minutes; "Over the ceiling · 150 of 120 hours" in red with the bar hatched past the ceiling, the summarised and not-yet counts, the sentence that the overviews are read first and a link to write the summaries tonight. Over the ceiling the dashboard line gains the pill "over the reading ceiling", which opens the strip. The hours are the recordings' lengths, as the ceiling counts them (Case chat hours, 120 as shipped); the thin mark at 85 percent is the nearly-full line, as the sitting's. A recording counts as not ready until it lands, as a question would skip it.
- **The drawer.** Its head line gains the figure ("This case · 4 readings · 38 of 120 hours"; "Over the ceiling · 150 of 120 hours · overviews first"), the grounding line says how many Readings a question takes, and under every answer the drawer now says what it read, in how many Readings and how long it took ("Read 100 transcripts whole in 4 readings, 2 min 40 s"), the line the chapter promised. The over-the-ceiling sentences say "hours of recordings", which is what the figure is.
- **How the figures are kept.** Each Transcript keeps its share of a Reading, as the Case Chat renders it (the header's room, the words, the Digest, the notes), counted at the landing; a Correction, a split or a translation landing clears it and the next draw counts it again; a Digest newer than the count makes it stale too. The strip reads no transcript to draw once the shares are kept. The summarised count is live. No new setting, no change to how a question is answered: the strip and the lines describe the rule of chapter 6 as it stands.

## v1.162.0, 2026-10-27

```
Models: unchanged
Database: migrates
```

Migration 0092: three columns on a line (its language, its English, and a hash of the words the English came from) and the translation run's table. Nothing already stored changes.

- **Translation from the words as spoken (Phase 1 chapter 7, ADR 0026).** Under the Qwen3-ASR recogniser a Recording with Translate to English chosen, or found mixed under the mixed rule, lands in the language spoken and reads at once; the English follows, written by the chat engine line by line from the words as spoken, which are kept. A run shaped like the Speaker check's, one live per Transcript, queued as the Transcript lands after the vision hook and before Summaries tonight and the Speaker check, so both read the English once it is there. It waits while the engine is away, as Summaries tonight does, and the minute sweep queues it again once the engine answers. Only lines not in English are sent, in windows cut by the Digest's rule with three lines of context either side, the lines numbered, one JSON answer per line, checked line by line (a number from the window, a non-empty English, nothing absurdly long); one unreadable window is a lost window, not a lost run, and a run goes over its lines twice. Each line keeps a hash of the spoken text its English came from, so a Correction leaves that one line stale and the next run writes it again; a Correction queues the run by itself.
- **On the pages.** "English to follow", "English, 3 of 12 · usually about 4 minutes", "English ready" (for an hour), "English for 5 lines not written · Translate again" and "English not written: the engine was away all night", on the recording page's head, the case rows and Home, with one Dashboard pill, "2 English to follow"; the batch mail waits for the English as it waits for a video's prepare, and says what was written. The recording page shows one text at a time, the English by default, with the switch **English | As spoken** in the Transcript's head, remembered in the browser as the open tab is; nothing is added to a line. A line whose English is still to come reads as the words as spoken and says "English to follow"; a line said in English carries "en" on the As spoken side. Find reads both texts, and a hit in the one not showing flips the switch and says so; Edit flips to As spoken, since a Correction is made on the words as spoken. The English side has no word-by-word highlighting during playback: the word times are the spoken words'.
- **Everything downstream reads the English** when it is there and the words as spoken when it is not: Summary, Chat, Case Chat, the Speaker check and its quotes, comparisons, incidents, the voice step's quotes, Search and Find (a hit found only in the words as spoken says so), captions and Clips (a clip's captions read as stale once the English lands), and the exports. **Export to Word, with the words as spoken** and its text twin print each line's English with the spoken words under it in the small type; the exports' notice is the new **Translation notice, by the chat engine**, and the Summary and Chat prompts say what the Transcript is.
- **Settings and the Panel.** Translation time limit (300 s) on the AI assistant page; Translation notice, by the chat engine on the Notices page; **Translation instructions** on the Templates page; Translate to English is offered again on the Upload page under Qwen3-ASR, greyed only when no chat engine is configured, with the reason. Translate again on the Details tab. Audit rows: Translation queued, and the engine call's own row, counts only. An Expectation key for the head's "usually about".
- **The service is unchanged.** The per-line language the service has sent since 0.8.0 is now stored.

## v1.161.1, 2026-10-27

```
Models: unchanged
Database: unchanged
```

The upgrade to v1.161.0 stopped silently on the office's server right after "What v1.161.0 says about itself", before the checkout, with the old containers running and nothing replaced. This release is the fix, with one by-hand step for the office already on v1.160.2 or v1.161.0.

- **The upgrade reads the changelog to its end.** `./transcribe` runs under pipefail, and the reader v1.160.2 added quit at the running release's heading, which closed the pipe on `git show` while it was still writing the changelog and killed the script without a word. It now reads the whole file; a test feeds it a changelog well past a pipe's buffer under pipefail.
- **An office on v1.160.2 or v1.161.0 upgrades by hand, once.** The half of the upgrade that failed runs from the script already on the server, so `./transcribe upgrade v1.161.1` would stop at the same line there. Run instead, from the install folder, the same two steps the upgrade takes and then its own second half from the new release's script:

  ```
  git fetch --tags --force --quiet && git checkout --quiet v1.161.1 && ./transcribe upgrade-finish v1.161.1 v1.160.2 no
  ```

  with `v1.160.2` replaced by the release the server is on. The dump and the configuration copy the stopped upgrade took stand; `upgrade-finish` builds or pulls the images, starts the stack and runs the check as the upgrade would. Every later release upgrades as usual.

## v1.161.0, 2026-10-27

```
Models: unchanged
Database: unchanged
```

The first jail call processed under Qwen3-ASR on the office's server (2026-10-27) showed two things the finer line cutting does that Whisper's longer utterances hid. Both fixed here; the WhisperX image is rebuilt (service 0.8.1).

- **The Call system takes the opening fragment (Phase 5 chapter 3).** A recogniser that cuts lines at pauses starts a call's first announcement with a fragment of its own ("This call is"), before the first line the phrase list finds. The fill-in rule of v1.139.0 only reaches a line between two system lines, so the fragment stayed under a party's label, in that party's lane on the Speakers page. Now, when the call's first system line starts within the first minute and every line before it is short or begins with "please", each within fifteen seconds of the next, those lines are the system's too; one line that is neither means somebody spoke before the announcement, and nothing before it is taken. A mid-call announcement pulls nothing before it either, since a party's "Okay" often comes just before one. The count goes in the Transcript's provenance as `opening`. The phone system's voice (v1.159.0) had matched the same line and counted it as one it would have given; this rule needs no voice and no switch.
- **A line with no speaker takes its neighbour's (service 0.8.1).** Under `qwen3-asr` with the diarizer, a fragment none of whose words fell inside a diarizer span was a line of its own with no speaker: 21 of 436 lines on that call, six words at most. It now takes the speaker of its nearest neighbour in time, the previous one when the gaps are equal, counted in `settings_used.speakers_filled`; a file with no speaker anywhere is left as it is. The Whisper path is unchanged.

## v1.160.2, 2026-10-27

```
Models: changed
Database: unchanged
```

No model is new at this release. Its first line says `changed` so that every office fetches at this upgrade: an office that went from v1.159.2 to v1.160.1 was never asked for the two Qwen3-ASR models v1.160.0 named, and the pull finds in place whatever it already has.

- **The upgrade reads every release it steps over.** `./transcribe upgrade` read the target release's changelog section alone for its `Models` line, so an office that skipped a release, or whose upgrade to it stopped before the pull, missed that release's models. It now reads every section from the target's down to the running release's, prints the stepped-over releases' two lines under "What this release says about itself", and fetches when any of them says the models changed. A changelog that does not name the running release is read to its end, which errs towards fetching. `app/tests/test_recogniser.py` runs the reader on a sample changelog.
- **The v1.160.1 note corrected** where it said the models had been fetched before that upgrade stopped; they had not. The office that wrote the app ran the pull by hand on 2026-10-27, and both models were found at their pinned revisions.
- **The box ledger** carries our entry at this release: the three Nemotron-probe build-cache records, which the ledger's own filter and every filtered prune since have left in place, and the fourth container's first day on the card.

## v1.160.1, 2026-10-27

```
Models: unchanged
Database: unchanged
```

The upgrade to v1.160.0 stopped at the fourth image's build on the first server to try it; this release is that build, mended and proven. (Corrected in v1.160.2: this note first said the models v1.160.0 named had been fetched before that upgrade stopped. They had not: the upgrade fetches models as its last step, after the build, so the stopped upgrade never reached it, and this release's `Models: unchanged` line let its own upgrade skip the pull. The office that wrote the app ran the pull by hand; v1.160.2 fetches for every office.)

- **The recogniser image builds.** Its torch requirements file points pip at the PyTorch index and nothing else, as the other two GPU images do, and the FlashAttention wheel sat in that file; the wheel asks for `einops`, which that index does not carry, so pip stopped with "No matching distribution found for einops" and `./transcribe upgrade` stopped with it, the old containers left running. The wheel now sits in `requirements.txt`, which uses PyPI, with `einops` pinned (0.8.2) beside it. The image was never built before that upgrade: the Release workflow builds no images while the packages are private, and nothing else in the gate runs a build. For this release it was built twice on the office server from a scratch folder, through the import check at the end of the Dockerfile, before the tag was made.
- **The recogniser's `constraints.txt`.** The 71 packages the direct pins pull in, frozen from that first build and read by the Dockerfile as constraints, so a rebuild resolves to the same tree, as the diarizer's does (v1.135.0). `docs/research/qwen3-asr.md` part 3 has the rows.
- **The gate for an image.** A release that changes a Dockerfile or a requirements file is built on the server from a scratch folder before it is tagged, since no workflow builds it; written into ADR 0025's list of what the build settled.

## v1.160.0, 2026-10-27

```
Models: changed
Database: unchanged
```

Two models join the pull, both open and ungated: `Qwen/Qwen3-ASR-1.7B` and `Qwen/Qwen3-ForcedAligner-0.6B`, about 5.3 GB together, fetched by `./transcribe upgrade` whether or not the Panel ever chooses them. A fourth image, `recogniser`, is built on the server at this upgrade.

- **The recogniser is a choice (Phase 1 chapter 7, ADR 0025).** A new Panel setting on the Transcription defaults page, **Recogniser**: **Whisper**, the default, under which nothing changes; or **Qwen3-ASR**, a recogniser of a different kind, tried on four of the office's recordings on 2026-10-26 (`docs/research/qwen3-asr.md`): where one of the two had the words right it was Qwen3-ASR 24 times to Whisper's 7, ahead on every recording, with no repetition loop at 45-second pieces and half of Whisper's card memory. Under it the WhisperX service loads no Whisper model: it cuts the audio into pieces of about 45 seconds at the quietest point near each target, sends each to the new container with the Vocabulary as the model's context, takes the aligner's time for every word, builds the lines from the words (a pause, a sentence end, a change of language, 15 seconds or 40 words) and splits a line where the diarizer's speaker changes; each piece keeps its own language, and a word the aligner gave no length takes a short span. Switching is instant either way: the next Job uses the new choice, Jobs already sent finish as they started, nothing already transcribed changes.
- **What stays Whisper's.** The **Model** setting (large-v3 or turbo) greys under Qwen3-ASR with its reason. Live recordings, the Fast lane and the clock re-read (ADR 0023) run on Whisper whatever the choice; a Transcript Qwen3-ASR wrote keeps its clock marks as the measure of the new timing and gets no re-read. **Translate to English** under Qwen3-ASR waits for the chat engine's translation (ADR 0026, a later release): the Upload page greys it with that reason, and a Recording that asked is transcribed in the language spoken, with the language pill the viewer already shows.
- **Where it shows.** Details and the exports say which recogniser wrote the words ("Processed ... with Qwen3-ASR 1.7B", with the pieces and the spanned words on Details); a Recording from before this release reads as Whisper's.
- **The service, 0.8.0.** The request field `recogniser` (`whisper`, `qwen3-asr`); under `qwen3-asr` `translate`, `translate_if_needed` and `translate_if_mixed` refused (`recogniser_cannot_translate`), `fit_words_over_whole` refused, and `503 recogniser_unavailable` when the container does not answer, which the Fast lane's copy never does; the result's `language` on every segment and `language.pieces`; `settings_used.recogniser`, `recogniser_version`, `aligner_version`, `attention`, `pieces`, `piece_seconds`, `words_unlengthed` and `model_note`; the status body's `recognisers`; `models.yaml`'s `recogniser` entry and the pull's two fetches. The container loads its models on the first piece, so an office on Whisper pays nothing on the card for it; once loaded it holds about 5.5 GB and 7 to 8 GB while a piece is recognised, under a 10 GB host-memory limit, and the service lets go of its Whisper model for such a job so the two are never held at once on its side. `docs/whisperx-api.md` has the field, the result's additions and the container's section.
- **Four images.** `recogniser` (Qwen3-ASR's package with FlashAttention 2 pinned by checksum on the stack's own torch wheel, `docs/research/qwen3-asr.md` part 3) joins `app`, `whisperx` and `diarizer` in the release workflow, the digest record, CI's compose checks, `./transcribe` (add, remove, pull, build, tidy) and the guides. The image's transitive package tree is frozen into `constraints.txt` at the next release from the first server build's freeze, as the diarizer's was.
- **The box ledger** carries our entry at this release: the fourth container on GPU 1 inside the 24 GB reserve, its host-memory limit, the models' space.

## v1.159.2, 2026-10-26

```
Models: unchanged
Database: unchanged
```

A recording is no longer transcribed with another recording's names.

- **The names a recording is transcribed with are its own.** The
  transcription service keeps Whisper loaded between jobs and gave it a
  recording's names and terms only when the recording had some, while
  Whisper keeps the last list it was given. So a recording with no names
  of its own was transcribed with the previous recording's list, which
  could belong to another case. The list now goes in on every job, empty
  when there is none (WhisperX service 0.7.1), and a test pins it. On the
  office's server the read-only count found one recording likely
  affected, on 2026-10-20; the list steers what Whisper hears and is
  never printed, so an affected transcript may carry a stray name and
  nothing else. Processing it again gives a clean transcript.

## v1.159.1, 2026-10-26

```
Models: unchanged
Database: unchanged
```

A quieter clock pill, and a click on a line no longer pulls the page back.

- **The clock pill** on the recording page reads "time uncertain" and
  nothing more; how far the line may be off, where the words are heard
  and why sit in the pill's hover text and on the Details tab, as the
  maintainer asked.
- **The scroll jump.** Clicking a line seeks the player and resumes the
  follow, and the follow scrolled to the line the page had last marked,
  which the player had not left yet, so the page jumped back to where it
  had just been before jumping forward again. The follow now resumes at
  the player's own time.

## v1.159.0, 2026-10-26

```
Models: unchanged
Database: migrates
```

The phone system's voice, and a kept voice whose case was deleted.

- **The phone system's voice.** On a jail call the announcement lines the
  phrase list finds teach the app the phone system's own voice as the
  call lands, in the reading the voice step already makes. One print per
  phone system the office meets, the office's rather than a unit's.
- **Lines given by its voice, under guards.** A line that sounds like the
  phone system and not like any party, next to a line the words found or
  a very strong match on its own, becomes the Call system's. The print is
  taught from the words' lines only; the voice never takes more than a
  fifth of one party's lines on a call, and says "held back" when it
  would; every line given carries "by voice" and Not the system on the
  guided Speakers page, with The system after all to undo that; three
  lines given back in a month stop the giving.
- **Off at first.** A new phone system starts listening, not moving: it
  counts the lines its voice would have given, and an Admin starts the
  giving from the Voices place once the numbers on the office's own calls
  satisfy them.
- **The Voices place** gains a Phone systems tab beside the units: one
  card per system with its counts, Hear it, and for an Admin Rename, Start
  or Stop giving lines by its voice, and Forget. No new setting: the Call
  system switch covers it, and off deletes the prints.
- **A case since deleted.** A kept voice's chain on the Voices place says
  "from a case since deleted" where its case is gone, instead of "a case
  you may not open"; the voice stays.

Migration 0091 adds the phone systems' table. Phase 5 chapter 2, the
settings catalogue, CONTEXT.md (Phone system voice), and the user and
admin guides are amended; the drawing is
`docs/spec/mockups/phase-5-system-voices.html`.

## v1.158.1, 2026-10-26

```
Models: unchanged
Database: unchanged
```

Forgotten voice rows are purged.

- A voice forgotten on the Voices place has its print and shares cleared
  at once and stays greyed for sixty days; until now the row itself, with
  its name, role and dates, and the check rows against it stayed in the
  database for good. An hourly pass now deletes both once the sixty days
  are up. A no-match row belongs to the unit, not a voice, and stays for
  the month's numbers.

## v1.158.0, 2026-10-26

```
Models: unchanged
Database: unchanged
```

Any voice may be kept for a unit (ADR 0024).

- **The role no longer gates keeping.** A person with a voice print may
  be kept for a unit in any role, or none; the card's "never kept for the
  unit" line is gone, and changing a kept person's role changes the label
  on the voice and stops nothing. Until now only the roles on the Admin's
  list could be kept, and a client's side or a witness never; the
  maintainer chose to lift that for everyone after the concern was put to
  them, and the choice is recorded in ADR 0024.
- **The setting Roles kept for the unit is retired.** It leaves the
  Speakers settings page and the catalogue; a value stored under it is
  left alone and never read. Keep voices for the unit's wording says "in
  any role".
- **The Voices place** no longer lists allowed roles in its note.

Phase 5 chapter 2, the settings catalogue, CONTEXT.md's Keep for the
unit, and the user and admin guides are amended.

## v1.157.0, 2026-10-23

```
Models: unchanged
Database: unchanged
```

An Admin keeps a voice for any unit, or several.

- **Keep for a unit...** On a case's Speakers tab an Admin's Keep button
  opens a box that lists the office's units with a tick box each, the
  case's own unit ticked first when it has one, and keeps the voice for
  every ticked unit at once, whatever unit the case or the Admin is in. A
  case whose owner is in no unit no longer stops an Admin. Everyone else
  keeps for the case owner's unit only, with the one button, as before.
- **One unit at a time, afterwards.** The kept card names every unit that
  holds the voice ("Kept for the Appeals and Trial units · this case
  teaches both books"), and its menu has "Also keep for the <unit> unit"
  and "Stop keeping for the <unit> unit", one line per unit. Stopping the
  last unit ends the keeping as before; a voice kept for two units stays
  kept when one unit's book forgets it.
- **Every book learns.** A kept voice's share is written to every unit's
  book that holds it: a name accepted in the case, a rename, a role change
  and Unlearn follow into each.
- **The Voices place** says "also kept for the <unit> unit" on a voice
  another unit's book also holds, and "(Admin)" after the keeper's name
  when an Admin kept it.
- The roles rule and the recognition names are unchanged: a client's side
  or a witness is never offered, and which names recognition is told for a
  case still follows the case owner's unit.

The drawing is `docs/spec/mockups/phase-5-admin-keeps-for-any-unit.html`.
Phase 5 chapter 2, CONTEXT.md's Keep for the unit, and the user and admin
guides are amended.

## v1.156.0, 2026-10-23

```
Models: unchanged
Database: migrates
```

Download notes as blocks with a still, Names and places, and the unit's
kept voices told to recognition.

- **Download notes.** One block per note instead of a table: the note
  first in the largest type, then the time and whose line, the line
  quoted, the writer and the date, grouped under each recording with an
  incident's event notes under the incident. A note on a camera recording
  carries a still from the playback copy at the note's moment, taken when
  the document is made and kept nowhere; at most 300 stills, said at the
  top when more notes are camera notes. A re-read line's clock is said.
- **Names and places.** The case page's block is renamed and says what
  it is: the people, read-only, with their role, nicknames and spellings,
  each a link to the Speakers tab, where the person's card now keeps the
  Also called names and the Also heard as spellings ("Save role, notes
  and names"); the places and terms are kept in the block as before.
  Three lines say what reads the list: recognition, Search and Find,
  Gideon.
- **The unit's kept voices told to recognition.** The names of the voices
  the case owner's unit keeps go to recognition for the unit's
  recordings, with a switch on each voice at the Voices place ("Stop
  telling recognition this name"; a pill says which); one audit row,
  Unit voice recognition switched. Migration 0090 adds the switch.
- Drawn first in docs/spec/mockups/phase-9-notes-export-and-names.html;
  Phase 9 chapter 2, Phase 8 chapter 2 and Phase 5 chapter 2 amended;
  the glossary's Case vocabulary; the user and admin guides.

## v1.155.0, 2026-10-23

```
Models: unchanged
Database: migrates
```

A quota raised for a while (Phase 2, "Room: the per-user quota").

- **Raise for a while.** On the Users page, beside the standing quota, an
  Admin raises a person's space to a figure for a number of days, with a
  note. The new setting **Temporary quota length** (Limits, 45 days as
  shipped) is the form's default; the Admin may type another figure.
  The person reads one quiet line on Home and the Upload page while it
  runs.
- **Coming back down, not cut.** When the days run out and more is
  stored than the usual quota allows, the space becomes what is stored
  now and no more: nothing new fits, nothing is deleted, and it reaches
  the usual quota as cases go under the Retention policy or the person
  deletes, when the raise closes by itself. End now and Another 45 days
  sit on the row; a new raise replaces the one in force.
- **One number everywhere.** The upload check, the storage warning, the
  users list and the Status page read the same quota function, so a
  raise reaches every one of them at once. An hourly pass moves the
  states; each step writes an audit row under Accounts (raised, ran out,
  closed, extended, ended early). Migration 0089 adds the raises table.
- Drawn first in docs/spec/mockups/phase-5-hearing-window-and-temporary-
  quota.html, figure 2; Phase 2's Room section, the catalogue, the
  glossary (Raise), the user and admin guides follow.

## v1.154.0, 2026-10-23

```
Models: unchanged
Database: unchanged
```

The hearing window, and the Speakers window on the guided page.

- **The hearing window.** A person's voice, heard from the guided
  Speakers page, the case's Speakers tab or the Voices place, opens in a
  window that floats over the page at the bottom right, plainly its own:
  a coloured title bar naming who is heard, with their role and the
  clock verdict, and a Close button in words at its end; Escape closes it
  too; the page dims a shade behind it and the row that opened it keeps
  a ring; it is dragged by its bar and comes back where it was left.
  Nothing on the page moves or hides any more. Inside it is the snippet
  of v1.152.0. A citation and a search hit keep their in-page panel.
  Drawn first in docs/spec/mockups/phase-5-hearing-window-and-temporary-
  quota.html, figure 1.
- **The Speakers window shows the guided page.** Tools, Open in a window,
  and the recording page's Speakers window had still opened the classic
  page, because the link between the window and the recording's page
  lived only in that page's script. The window now shows the guided
  page, which carries the link (the page follows the window's player,
  the window follows the page's while its own is paused, the page hears
  the window open and close), hides Open in a window and ends with
  Close this window; the window opens at the guided page's size, and
  the side rail stays out of a window of its own.
- ADR 0023 records where the clock re-read stands on 2026-10-23: one
  saying on the office's call still in dispute between the word fitting
  and the voice, left as placed at the maintainer's word; two ways on
  named, neither built.

## v1.153.0, 2026-10-22

```
Models: unchanged
Database: unchanged
```

The clock re-read has the words fitted over the whole piece (WhisperX service 0.7.0).

- **Why.** On the office's call the v1.152.1 re-read in pieces still
  placed the long saying at the exact start of its piece. A probe of all
  three marked windows showed the matching was not at fault: Whisper
  stamps the words it writes at the start of what it is given when that
  audio opens with speech it does not write down, and WhisperX fits the
  words only inside that stamp. Cutting finer cannot remove that.
- **The service.** A new request field, `fit_words_over_whole` (false by
  default): before the word fitting runs, every segment's text is joined
  into one segment spanning the whole file, so the fitter, a forced
  alignment of the text against the sound, may place every word anywhere
  in it and skips the sound that has no words. Refused over 60 seconds of
  audio and with the diarize task; reported in `settings_used`. The
  service's version is 0.7.0; `docs/whisperx-api.md` carries the field.
  The upgrade builds the new service image on the server.
- **The app.** The re-read asks for it on every piece. Nothing else
  changes: the pieces, the matching and the landing stand, for every
  transcript as it lands and at its Speaker check, on every recording
  type. ADR 0023 and Phase 5 chapter 3 amended; the admin guide follows.

## v1.152.1, 2026-10-22

```
Models: unchanged
Database: unchanged
```

The clock re-read reads the window in pieces.

- **Why.** On the office's call the v1.152.0 re-read of the whole window
  put the block's words where the first reading had them, while a probe
  reading of the gap alone found them there, the long saying starting at
  2:21 as the maintainer heard it. Whisper writes its own rough stamps for
  each utterance and the word fitting is trapped inside them, so a whole
  window read again repeats the error.
- **What changes.** The window is cut at the middle of each pause inside
  it, no piece shorter than two seconds and none longer than twelve
  without a pause in it, each piece a small job of its own; a block is
  landed when all its pieces are in, their words read together in time
  order. The clock a line first had is kept through a second re-read. The
  audit row Clock re-read adds the count of pieces. ADR 0023 amended;
  Phase 5 chapter 3 and the admin guide follow.

## v1.152.0, 2026-10-22

```
Models: unchanged
Database: unchanged
```

The clock re-read (ADR 0023), and the Preview of a voice as a snippet.

- **The clock verdict is narrowed to the squeeze.** Of a block the audio
  shows was placed early, only the lines within forty-five seconds of the
  hole's end are marked (the recogniser's window and a half), the line
  over a pause among them. On the office's measured call the earlier
  rule had marked 280 of 433 lines, most of them in their place.
- **A marked block is placed again by the audio.** The app cuts the
  window from the prepared audio, sends it to the WhisperX service as a
  small job of its own, outside the Queue, and gives each line whose
  words the reading finds the time those words were heard, in order,
  the old clock and the shift kept in the mark. The words, the speaker,
  the corrections, the notes and the proposals on a line stay; the
  words' own times move with it. A line the reading cannot find keeps
  its clock and its "clock unsure" pill; a re-timed line reads "clock
  re-read · was 2:05" at the block's head and is a sure line again: the
  voice measures it, it may be a sample, the Preview may seek to it.
  The pass is kept in the transcript's provenance (waiting, done or
  failed; polled every ten seconds, given up after half an hour) and
  written as one audit row, Clock re-read, with the lines moved and the
  lines left. A failed re-read leaves the marks. Older transcripts are
  marked and re-read once when a Speaker check runs on them.
- **The Preview of a person's voice is a snippet.** The hear buttons on
  the guided Speakers page, the case's Speakers tab and the Voices place
  open the Preview with the line heard, one line before and one after,
  a player that plays that line and stops, and the samples as plays;
  it reads no further lines and never scrolls on, and on the guided
  page the context column stays beside it. A Preview opened from a
  citation or a search hit reads around the moment as before.
- **A sample's clock comes first.** Picking a speaker's samples sets a
  line whose clock is unsure aside before it sets a guessed one aside: a
  guessed line in its place beats a line that plays somebody else's words.
- Spec: Phase 5 chapter 3 and Phase 7 chapter 5 amended; ADR 0023; the
  glossary's Clock verdict and Preview; the user and admin guides.

## v1.151.0, 2026-10-22

```
Models: unchanged
Database: migrates
```

- **The clock verdict** (ADR 0022; the maintainer heard a saying sixteen
  seconds later than the page said on one of the office's calls; measured
  against the audio, a block of lines sat early, and the same shape nine
  times across the call). As every transcript lands the audio's pauses
  are measured once and held against the lines: a hole the audio fills
  with sound, a line over a pause, and a block with such a line before
  such a hole is marked "clock unsure · up to 16 s early · heard about
  2:21". Nothing moves and no word changes. The recording page draws the
  block with a dotted rule and one pill; play on a marked line runs to the
  end of the hole; the guided page's line screen shows the window, the
  line's clock and where the sound is, and the voice row says the line
  was not measured. Marked lines are never samples, give the voice step no
  vector, teach no print and rate no match; the "hear" buttons and the
  Preview choose sure lines. Older transcripts are marked once when a
  check runs. Migration 0088. Words: Clock verdict.
- **The Preview is a panel of the page** (the maintainer's word that it
  should look cleaner and more integrated than a card popping up at the
  bottom; drawn in `docs/spec/mockups/phase-5-preview-and-clock.html`). It
  opens in the page's own right column where the page has one (the case
  page's right pane, the guided Speakers page's context column, the Voices
  place) and as a sheet from the foot elsewhere, never dragged. One design
  for the chat's citation, the search's hit, the picker's play, a Sounds
  like's hear button and the Voices place. When a person's voice is heard
  it carries the person, their role, the clock verdict as a pill, a tab
  per recording that taught the print and their samples as a row of plays.
- **The Case's Speakers tab and the Voices place as people** (the
  maintainer's word that the tab should look, feel and act more
  intuitively than a list; drawn in
  `docs/spec/mockups/phase-5-speakers-tab-and-voices.html`). The tab
  opens with what needs you (voices to name, Sounds like waiting, the
  Side rule's alarm, the rule itself), then one card per person, anyone
  with something waiting first, with filter chips, Add a person in place
  and every action behind one menu with the same confirm boxes; Decided so
  far and the unnamed speakers fold. The Voices place has the month's
  numbers at the top and the same cards with the book's facts, Hear them
  and Forget in the menu. Nothing is decided on either page; nothing is
  lost from today's tab. Phase 5 chapters 2 and 3 and Phase 7 chapter 5
  amended.

## v1.150.0, 2026-10-22

```
Models: unchanged
Database: unchanged
```

- **A voice match across kinds of recording says so and rates medium at
  most** (the maintainer's report on the office's call: for the far party
  none of the offered voices sounded alike, and the samples seemed
  mistimed; the playback was measured in time on both copies, and the
  offers were two medium matches in conflict from prints taught on other
  kinds of recording). A Sounds like whose print was taught on recordings
  of one type, matched on a recording of another, carries the pill
  "another kind of recording" and one sentence: which kinds taught it,
  and that a different kind of recording changes a voice. The rating is
  capped at medium, at match time and on rows made before this release.
  An untyped recording, or a print taught on untyped ones, is not judged.
- **The honest lead on the guided page.** When every candidate for a voice
  is a medium match and they conflict, neither leads the screen: Choose...
  is the primary, and the weak matches fold under "2 weak matches in
  conflict, listen before choosing", each with a play of that person's
  voice. The classic page's Sounds like block and its conflict carry the
  caution sentence. Phase 5 chapter 2 amended; ADR 0021 noted.

## v1.149.0, 2026-10-22

```
Models: unchanged
Database: unchanged
```

- **The Call system is found by its phrases on a recording with no type**
  (the maintainer's find on the server: the office's call, uploaded twice
  without a type, kept the phone system under a party both times, though
  thirteen and fourteen of its lines carried the shipped phrases). The
  pass had waited for the type Jail call or a two-channel call; from this
  release three lines carrying the phrases are enough on an untyped
  recording, as the transcript lands or when a check runs. The type is
  not written by the app: the no-type line of v1.147.1 now says "The
  call system's announcements were heard on 13 lines, so this sounds
  like a jail call" and offers **Set the type to Jail call** in one
  press beside the picker, on the recording page and both Speakers
  pages (one include now carries the line). A recording typed something
  else is left alone however many phrases it carries. The transcript's
  provenance says whether the type or the phrases found it. Phase 5
  chapter 3 amended; ADR 0021 noted, with the maintainer's direction
  for the voice's half: the phone system's voice taught by the lines the
  words found, with the second guided release.
- **The upgrade's directory check runs inside Django** (the maintainer's
  report: "The directory FAIL the checks could not be run (is the app
  up?)" on every upgrade since v1.147.0). The check had run a bare
  `python -c` that imported the Units lines before Django loaded; it
  runs through `manage.py shell -c` now, and the list of what is read of
  an account falls back to the five fields when the apps are not loaded.

## v1.148.0, 2026-10-21

```
Models: unchanged
Database: unchanged
```

- **The guided Speakers page** (the maintainer's word that the page had
  grown squished and should be designed from the user's seat; drawn in
  `docs/spec/mockups/phase-5-speakers-page-redesign.html` and chosen
  2026-10-21; Phase 5 chapter 3 gains "The guided page"). The page is
  now a process, one question at a time with its context beside it,
  under a guide that always says where you are (the step and the count
  inside it), what to do now (one sentence), what comes next (one
  primary button) and how to go back (Back, Undo, a finished step
  pressable). Step 1 shows one voice at a time with its samples and
  the answers ranked best first in plain words (the case's voices, the
  unit's book, a name said on the call), one button each; step 2 shows
  one line at a time with what the voice and the words say and the two
  lines around it, with "Accept all N the voice and the words agree on"
  first where the voice listened; the last step is a receipt. On a
  recording the voice does not listen to the same guide has two steps.
  The player is a bar at the foot; Tools holds Show the whole call, Open
  in a window and the classic page (the page as it was, at
  /speakers/classic, for the lanes, zoom and Swap two speakers until the
  second release folds them in). Nothing is decided by the page itself:
  every act goes through the endpoints the page already had. Words:
  Guided page, Guide, Step, Classic page.

## v1.147.2, 2026-10-21

```
Models: unchanged
Database: unchanged
```

- **The Call system's pass follows a type set later** (the maintainer's
  find on the server: a call transcribed before it was typed Jail call
  kept its announcements under ordinary speakers, since the pass ran only
  as the transcript landed). A recording typed a jail call after it landed
  gets the pass at that moment, once, from the case page's picker or the
  no-type line (which then says how many lines went to the Call system),
  and a Speaker check's run gives it first to a transcript that never had
  it. A transcript that had the pass is left alone. The voice's half of
  the finding (the system's voice unlike every party) is still to come
  with the Speakers page redesign.

## v1.147.1, 2026-10-21

```
Models: unchanged
Database: unchanged
```

- **The no-type line** (the maintainer's find on the server: a check on a
  recording with no type ran words first with no stages, no Sounds like
  and no Call system, since the voice listens by type). On a recording in
  a case with no type, while the Speaker check is on and Voices help the
  check lists some types, the recording page and the Speakers page carry
  one quiet line: "This recording has no type, so the check reads the
  words alone. The voice listens on: Jail call. Pick the type, then Check
  the speakers again", with the type picker in the line. The pick saves at
  once, as it does on the case page, and the line then says whether the
  voice listens on the type chosen. Nothing runs by itself; the next
  check is the person's press.

## v1.147.0, 2026-10-21

```
Models: unchanged
Database: migrates (0087: the pin by hand and the placing line on an account)
```

- **Units for every office** (the maintainer's point of 2026-10-21: other
  offices lay their directories out differently, and some people have to
  be placed by hand). The Units box takes four line forms beside the
  folder chain: a group (`Trial | group=Trial Attorneys`, a name or a
  path, membership direct or nested, read as the Sign-in group is), an
  attribute (`Trial | department=Trial Division`), and `everyone` for an
  office with one book; the lines are tried in order and the first that
  fits places the account. An Admin can pin any account's unit by hand
  on the People page, or pin it to no unit, and every sign-in and
  directory check then leaves it alone until "Follow the directory" is
  chosen; a Local admin is always by hand. The People page shows beside
  each person's unit the line that placed them or "set by hand", with
  the picker on every row; Check directory now adds the number pinned.
  The admin guide and the install guide show the four forms with made-up
  examples. Migration 0087.

## v1.146.0, 2026-10-21

```
Models: unchanged
Database: migrates (0086: the unit's voice book, the checks against it, the unit and folder on an account)
```

- **The unit's voice book** (the maintainer's direction of 2026-10-21:
  the office meets the same officers across cases; drawn in
  `docs/spec/mockups/phase-5-voice-book.html`, chosen the same day; ADR
  0021 amended, Phase 5 chapter 2 gains the section). Three Admin
  settings: **Units** on the Sign-in page, one line per unit with the
  directory folder its accounts sit under, read against each account's
  own folder chain at every sign-in (the first line whose folders appear
  in the chain in order wins; a Local admin's unit is set by hand on the
  People page, which shows everyone's unit and chain; Check directory now
  counts per unit and lists the accounts in no listed unit with their
  chains); **Keep voices for the unit** under Remember voices across a
  case, Off as shipped, Off deleting every book; **Roles kept for the
  unit** (Officer, Interpreter, Interviewer; Defendant, Victim, Witness and
  Client refused). On the Case's Speakers tab a Person with a print in an
  allowed role offers **Keep for the <unit>...** with a box, then reads
  kept since when by whom, with Stop keeping; the book's print is the
  mean of the case prints that teach it, weighted by the seconds each
  heard, and loses a case's share on Unlearn, Stop keeping or Delete
  person. On every unnamed card of a recording in a case with a book,
  **Check against the <unit>'s voices**, pressed and never automatic,
  answers on the card: Sounds like with the pill "the unit's voices" and
  a play from a recording the reader may open, a conflict offered
  together, or no match with the count compared and Check again; Accept
  adds the Person to the case with the book's name and role, names the
  lines and teaches both prints, with Undo. A new place on the rail,
  **Voices**, lists the unit's book (an Admin's, every unit, one tab per
  unit): the name, role, how many cases taught it, the chain (a case the
  reader may not open is named as such), who kept it, what the checks
  decided, the dismissal line, **Forget** as the one action, and Decided
  from the book per month. Nothing is named by the book on its own; a
  book is read and written by its unit only; nothing of it is logged,
  exported or sent anywhere. Words: Unit, Voice book, Keep for the unit,
  Check against the unit's voices. Migration 0086.

## v1.145.0, 2026-10-21

```
Models: unchanged
Database: migrates (0085: the words' reading and the split on a correction)
```

- **Voices first** (the maintainer's read of the test_2 call: 202 proposals
  from the words on 573 lines, six checks and four reprocesses, and the call
  fixed in the end by naming voices; drawn in
  `docs/spec/mockups/phase-5-voices-first.html` and chosen 2026-10-21). On a
  recording the voice listens to, the Speaker check's run is turned over: as
  the transcript lands the voice does its work with no engine call for
  moves (the cast's prints, the hand-overs, Sounds like, and the lines in
  doubt: a line nearer another speaker's print than its own, a line the
  voice cannot tell between two, a line carrying two voices), and the words
  run only for names, which become hints on the cards with the quote and
  Play, never an Accept of their own; Name or merge opens with the hinted
  name typed. The Speakers page then has three stages above the check's
  head. **Who is speaking**: the transcript reads plain, the named cards
  fold to a line, the unnamed stay open, and Next lights when every voice
  is named. **Lines in doubt**: only those lines, each with its three
  sounds, the words' second reading landing a few seconds later as pills
  ("voice and words agree", "the voice alone", "the words read it the other
  way; listen first", "the voice cannot tell"), the one primary accepting
  the lines voice and words agree on, and a mixed line split at the marked
  word with one press (Undo puts it back whole). **Done**: the words run
  once over the whole call against the named cast and show what little is
  left. The recording page's pill reads "N voices to name", then "N lines
  in doubt". Where the voice is off for the type, or could not be read, the
  run and the page are as before. Less engine time per call, not more.

## v1.144.1, 2026-10-21

```
Models: unchanged
Database: unchanged
```

- **The re-read after a name** (the maintainer's find on v1.144.0: once a
  speaker was named, the check's proposals no longer took the change into
  account; drawn in `docs/spec/mockups/phase-5-reread-after-a-name.html`
  and chosen). After every rename, merge, Sounds like accepted or name
  suggestion accepted, the proposals catch up without an engine call: each
  pending proposal's reason is rewritten with the current names, a name
  suggestion for a label now named is closed (not rejected), the labels'
  kept prints follow the name, the unnamed voices are matched again against
  the case's prints with the one just taught among them, and the voice's
  word is re-scored. A name accepted from a suggestion now makes the
  proposals follow it too, which it did not before. The page says what
  happened: a toast as the name lands ("Speaker 2 is now Dana Reyes.
  Re-reading 9 proposals for the new name..."), one line under the check's
  state in counts (settled, now read against her, name suggestions closed,
  more voices that sound like her) with the limit in the same sentence
  ("the words were read before the name; Run again re-reads them too") and
  a dismiss, a quiet "re-read for Dana Reyes" pill on each block or row the
  re-read touched, the proposals the name settled kept in place and tinted
  with what settled them and Undo, the closed suggestion struck through on
  the named card with why, a "new: their print was just taught from this
  call" pill on a Sounds like the re-read made, whose Preview plays the
  person on this call, and the recording page's strip pill carrying
  "re-read for Dana Reyes". Undo of the name re-reads for the label again
  and takes the line away. The check's "Checked at" time keeps the time the
  words were read.

## v1.144.0, 2026-10-21

```
Models: unchanged
Database: migrates (0084: the Person's voice print, the run's label
prints, the Sounds like rows, the Case's forgotten stamp)
```

- **The Case remembers** (Phase 5 chapter 2 in force; ADR 0021 decision 6;
  the voice plan's fourth release, drawn in
  `docs/spec/mockups/phase-5-voice-prints.html` and chosen 2026-10-21).
  Behind the Admin's new switch **Remember voices across a case** (Off as
  shipped, greyed while Cases are off): when a speaker is named inside a
  case, that speaker's voice print on the recording, as the voice step
  built it, becomes part of the person's print, which is the mean of its
  parts; each part remembers how it came (by hand, by a match accepted, by
  the case rule confirmed), who and when, which is the chain the case's
  Speakers tab shows. After the check's one run on a later recording of the
  case, each unnamed speaker's voice is compared with every person's print,
  and the card on that recording's Speakers page says **Sounds like Dana
  Reyes**, rated high or medium by the weakest link (the score, a print from
  one recording, the voice heard for under ten seconds), with the person's
  voice to play from the recordings that taught it beside the card's own
  samples, and **Accept** or **Not them**; two people over one voice are
  offered together as a conflict with Neither; on a call named across the
  case by the Side rule, a side that does not sound like its person carries
  an alarm that asks and never renames. Accept names every line and teaches
  the print; Undo takes the name back and the print forgets the call. The
  picker lights the matched person first with a "suggested" pill, and the
  recording page's strip pill counts the voices waiting. The case's
  Speakers tab gains a Voice column (the print's state, a play of the voice,
  the chain, what waits with a link to the call that decides it, a line
  when a person's matches were turned down three times in a month),
  **Unlearn their voice** on a person with a print (the box lists each
  recording by what happens to it; the voice-named speakers return to
  unnamed and are marked "was Dana Reyes, by voice"; the names given by hand
  stay), the Side rule's alarms, and Decided so far per source and per
  person. Turning the switch off deletes every print, every kept label
  vector and every waiting match at once, the tray's note says how many
  before it is thrown, and each case says "voices were forgotten on" until a
  print is learnt again. Nothing is named by the voice alone; nothing
  crosses a case; the Call system has no print; nothing of a voice is
  logged or exported. The print carries a scope ("case") and the person a
  reserved mark, the hook for the unit's voice book drawn next; both are
  fixed in this release.

## v1.143.0, 2026-10-20

```
Models: unchanged
Database: unchanged
```

- **The Speakers page breathes** (the maintainer's walk of v1.142.2:
  separating a speaker unfolded into the picker inside the card and the
  page bunched up; drawn in
  `docs/spec/mockups/phase-5-speakers-page-breathes.html` and chosen). The
  card slims: its three samples sit one to a line, each with its play, its
  time, the start of its words and "not this voice"; one line of actions,
  **Name or merge...**, replaces rename, same person as, the name box, the
  Known in this case list and the role list. The button opens the speaker
  picker asking "<speaker> is": another speaker on the call is the same
  person (the merge, confirmed as before), a person of the case names every
  line, Someone new names them with a role; the name the check suggested
  carries a "suggested" pill and is lit first. The picker floats beside the
  card at its full width on a wide screen, under it on a laptop, and on a
  phone rises from the foot as before; nothing opens inside the card any
  more. The hand-over keeps its words on one line and its sounds and
  buttons on the next; Split here opens the picker the same way, and the
  new speaker's card says "split from Speaker 2 at 4:12" once. A proposal
  row's pill, sounds and buttons move under the words when the reading pane
  is under 1300 wide, measured on the pane and no longer on the window, so
  a full-width screen with three columns keeps the words whole. (The
  drawing said "about 1000"; measured on the build, the transcript's
  reading width is capped at 1040 and beside the controls the words would
  have about 440 at most, so the line is drawn where the words really gain
  from it.)

## v1.142.2, 2026-10-20

```
Models: unchanged
Database: unchanged
```

- **One sound at a time** (the maintainer's find on v1.142.1). On the
  recording page a sample played from the speaker picker only sought and
  played, so the recording ran on from there; it now stops at the sample's
  end, with the half-second margin, as the Speakers page's samples do. The
  floating Preview, a person's voice from another recording, a case chat
  citation or a Search hit, played over the page's own player; opening it
  now pauses the page's player first, on the recording page and the
  Speakers page alike, and leaves it paused when the Preview closes.

## v1.142.1, 2026-10-20

```
Models: unchanged
Database: unchanged
```

- **The page holds still while a picker is open.** On the recording page a
  sample played from the speaker picker seeks the player, and following
  then scrolled the transcript to that line, taking the row being judged
  and the picker with it (the maintainer's find on v1.142.0); the Speakers
  page followed the same way. While a picker is open nothing scrolls, the
  picker stays under its row and the samples play from there; when it
  closes, following resumes and the page returns to the line in hand.

## v1.142.0, 2026-10-20

```
Models: unchanged
Database: migrates
```

The speaker picker (the voice plan's section 13, the maintainer's ask of
2026-10-20; drawn in `docs/spec/mockups/phase-5-speaker-picker.html` and
chosen the same day). One control wherever the app asks whose a line or a
voice is, and never a typed answer unless the person is new.

- **The picker.** Three groups in the same order everywhere: **On this
  call**, the recording's speakers with their colours, number keys and a
  play button that cycles their three samples (1/3, 2/3, 3/3); **In this
  case, not yet on this call**, the case's People with no lines here, with
  role, where they appear and their Also called names, and a Preview that
  plays their voice from the recording it is in; and **Someone new**, the
  name and role box, which makes the person in the case and the speaker on
  the call in one step. Picking a person from the case puts them on the
  call. Arrows, Enter and Esc work; the number keys do what they did and
  now reach the case's people too. On a phone it rises from the foot.
- **Where it is.** The Speakers page's "not this speaker" on a row (until
  now a box that asked for a typed number); a hand-over's **Split here**,
  which asks whom the lines go to, a known speaker or person or a new
  speaker as before; and the recording page's lines, which gain a
  **speaker** button beside edit and note, with one quiet line, "Doesn't
  sound right? Manage speakers". The picker only chooses.
- **Samples by the voice.** Where the voice step has run, each speaker's
  three samples are the lines nearest their voice print, one from each
  third of the recording, feeding the cards, the picker's play and a
  proposal's "hear" buttons alike; a mislabelled line sits far from the
  print and is never one. Each line keeps its closeness as a score, written
  by the check and cleared when the line changes hands by hand. Where the
  voice step has not run the length rule stands.
- **A wrong sample is fixed on the card.** On the Speakers page each sample
  carries **not this voice**, which opens the picker for that line; the
  move re-picks the samples and re-scores the proposals, with Undo. When
  none of the three is the voice, the card says the label mixes people and
  points at the Speaker check.
- **Database**: migration 0083 adds the line's voice fit.

## v1.141.1, 2026-10-20

```
Models: unchanged
Database: unchanged
```

- **A recording with a vocabulary could not be transcribed.** Since the
  pins release (v1.135.0, 15 October) every transcription that carried a
  vocabulary or a context failed inside the transcription service as
  "internal", while one without ran; it came to light today on a Process
  again of a call in a case with People, whose names go to recognition.
  faster-whisper 1.2 had made its transcription options a dataclass and the
  service still set the prompt the NamedTuple way. The service sets it
  either way now (service 0.6.1), and its self-test proves the options'
  shape at bring-up, so a pin that changes it fails there and not on the
  first recording. The upgrade rebuilds the whisperx image.
- **A failed Process again says so.** When the last Process again of a
  recording failed, the recording page carries a banner, "The last Process
  again did not finish: <the reason>. This is the earlier transcript,
  kept.", in place of looking as if the new transcription had landed with
  the old speakers and names.

## v1.141.0, 2026-10-20

```
Models: unchanged
Database: unchanged
```

The samples' honesty (the voice plan's section 12, the maintainer's ask of
2026-10-20). On the first real runs a sample pressed at 5:50 was heard
four seconds late; the measurement showed the clocks right everywhere and
one line a recogniser's stutter. The page now shows what it knows.

- **Words lit as they play, on the Speakers page too.** The page reads
  the word timings again (v1.134.0 had left them out to save the answer's
  size) and the line in hand underlines each word as the voice reaches
  it, as the recording page has since v1.127.1. A line whose clock is a
  guess gives itself away, and the words under the mark are the ones a
  proposal is about.
- **Half a second either side.** A sample, "Play this line" and the three
  sounds on a proposal start half a second before the line and run half
  a second past it, so a line whose clock is a word off is heard whole,
  in its sentence. The hand-over's before and after are unchanged.
- **Stuttered lines are never samples, and say so.** A line in which the
  recogniser repeated a phrase of up to three words three times in a row,
  or spread its words to under three tenths of the recording's usual pace
  over three seconds or more, is passed over when a card's three samples
  are picked while any sure line remains, and carries a quiet grey pill in
  the transcript, "the timing of these words is a guess", on an ordinary
  line and on a proposal alike. The lines the pages read carry the flag.
- **Why no names.** When fewer than two speakers are still unnamed the one
  run's line says so: "No names were suggested: fewer than two speakers
  are still unnamed, and the names need two or more to tell apart."
  Suggest names' two-speaker rule stands.

## v1.140.0, 2026-10-20

```
Models: unchanged
Database: migrates
```

The one run: the voice plan's third release (ADR 0021). The Speaker check
and Suggest names are one job, a Person's Also called list reaches the
name rules, and the Speakers page is drawn for a phone.

- **One run.** With Speaker suggestions on, the check's job goes on to
  suggest the names for the same transcript: the moves land in the
  transcript and a name for each voice on its card, from one press or as
  the transcript lands. The run keeps the name Speaker check; its line on
  the page says "It also suggested 2 names, on the cards". Where the check
  is offered the Suggest names button is folded into it; it stays only on
  a transcript the check cannot read. **Run again** replaces Check again.
- **Also called.** On the case page's Case vocabulary, a Person gains a
  second box beside Also heard as: the names people use for them on the
  recordings ("Mama", "Coach", a first name). Each goes to recognition as
  vocabulary, to Suggest names, to Search and to Gideon. A name heard on a
  recording that is one Person's form reaches that Person, with the form
  as the reason on the card ("Probably Dana Reyes, known here as "Mama",
  called that by another speaker at 3:12"); a form two People share is
  marked on the page and withheld from the suggestions; the label on every
  page stays the Person's name.
- **A click lit the line above.** On the Speakers page, since v1.139.0 the
  transcript column held a head above each run of changes, and the row to
  light was found by counting the column's children from the top, so every
  head above the clicked line shifted the highlight up one. The row is now
  found by its line number.
- **Moot proposals are closed.** A pending proposal whose line changed
  hands since the run (a hand move, a merge, a swap, a split) is closed as
  dismissed with no decider, so the count reads right and the run's
  vectors are let go once nothing waits; before this such rows were left
  out of the page but stayed pending for good.
- **The Speakers page on a phone** (the drawing the maintainer chose,
  `docs/spec/mockups/phase-5-phone-and-strip.html`): under 600 wide the
  voice cards sit in a row that scrolls sideways so the transcript begins
  within a screen's height, each lane's label sits above its track, a line
  is three rows with the sounds and Accept or Leave on the third, the two
  views are one segmented control at the full width with the fold under
  them, and a bar fixed at the foot carries Run again, what is left and
  Done.
- **The strip's pill.** On the recording page the Speakers strip shows
  "14 changes proposed" while any wait, with "another voice under Speaker
  1" on the same pill when a hand-over was found; a press opens the
  Speakers page. While the run reads it says "checking the speakers..."
  and is not a button. On a phone the strip takes four rows.
- Each line of a run of changes carries its own Accept beside Leave this
  one, as it did since v1.139.0; the mock-ups now show it, after the
  maintainer's ask of 2026-10-20.
- **Database**: migration 0082 adds the Person's Also called list and the
  form a suggested name came through.
- Not in this release: Voice prints across a Case and the Case tab's
  proposals (the plan's fourth release).

## v1.139.2, 2026-10-20

```
Models: unchanged
Database: unchanged
```

- **The voice step reaches the service.** The Speaker check runs in the
  `llm-worker` container, which sat on the project's own network only, so
  the voices request of v1.139.0 could not resolve the WhisperX service's
  name and every check ran on words alone with "the voice could not be
  read". The container now joins the service's network too, as the web app
  and the transcription worker already do. The upgrade recreates the
  container; nothing else changes. Run Check again on a recording checked
  under v1.139.0 or v1.139.1 to get the voice's word.

## v1.139.1, 2026-10-20

```
Models: unchanged
Database: unchanged
```

The model pull's check of the voices model, which failed every pull at
v1.139.0 on the first office server.

- **The pull read the wrong folder's name.** After fetching the voices
  model's file it compared the pinned revision with the name of the folder
  the file's path resolves to, which is the hub's blob store, not the
  snapshot, so every pull ended "the voices model is not at the revision it
  is pinned to" though the file was fetched at that revision. The path is
  now read as the hub gives it, and a test holds the rule. The diarizer
  container asks for the file by revision and was never affected. An office
  whose upgrade to v1.139.0 stopped at the pull upgrades to this release;
  the file already fetched is reused.

## v1.139.0, 2026-10-19

```
Models: changed
Database: migrates
```

The voice step: the Speaker check hears the recording. The voice plan's
second release (ADR 0021). Off for every Recording type but Jail call as
shipped; nothing changes for an office that lists no type.

- **The diarizer container's second duty.** NVIDIA's TitaNet-large speaker
  verification model loads beside Nemotron from the same pinned NeMo; the
  model pull fetches its one file by revision (`models.yaml`, `voices`,
  CC-BY-4.0, about 100 MB) into the same folder, and `POST /v1/voices`
  answers one vector per stretch and one per label. The WhisperX service
  carries the request to the app under the token; service 0.6.0. The
  upgrade rebuilds the diarizer image and fetches the model.
- **The voice's word on every proposal.** With the Recording's type on the
  Admin's list **Voices help the check**, the check asks for each line's
  own words, builds each speaker's voice print from the recording itself
  (every line of two seconds or more, outliers dropped) and says of each
  move the words proposed: the voice agrees, the voice disagrees, or
  nothing when it cannot tell (under 1.5 seconds of speech, 1 second on a
  call). Calibrated on the recording's own lines. When the service cannot
  answer, the word labels speak as before and the page says so.
- **The voice's own proposals.** Lines far from their own speaker's print
  and near another's, which the words never flagged, join the proposals
  (up to fifteen a run) with the reason "the voice sounds like Speaker 2".
- **Hand-overs.** Two or three voices under one label, apart and in time
  order, are proposed on the speaker's card: "another voice from 14:03",
  Play before and after, **Split here**, which makes the lines from that
  time a new Speaker with Undo, or Not a different person. Never proposed
  where the two differ mainly in loudness: a shout is not a second voice.
- **The Speakers page, read once from top to bottom.** The proposals leave
  the list under the cards and sit in the transcript where their lines
  are: the old label struck through, the proposed one in its colour, a
  tint for the voice's word, three sounds (the line, the voice it has, the
  voice proposed) and Accept or Leave; a run of lines moving together has
  one head with Accept all. **Changes only** collapses the quiet stretches
  to "6:40 to 9:30, no changes"; **Whole transcript** shows every line with
  the same marks; the proposals the voice could not judge are folded until
  asked for. One primary button, **Accept the N changes the voice backs**,
  and the Hand-over's marker on its lane. Accepting a change re-scores the
  rest; the vectors live on the run and are deleted when nothing is pending.
- **The Call system's opening stretch fills in** (owed from v1.138.0): a
  short line, or one beginning with "please", between two Call system lines
  within fifteen seconds of each is the system's too, so the fragments the
  recogniser cuts ("Please...", "Please enter the...") follow the
  announcements they belong to; six phrases join the shipped list.
- **Settings**: **Voices help the check**, the Recording types the voice
  listens on, one per line, shipped with Jail call (the kind the office's
  measurement passed) and greyed while the Speaker check is off. The floor
  and the cap are the build's constants.
- **Database**: migration 0081 adds the Hand-over table, the correction's
  source (words or voice) and the run's vectors.
- Not in this release, and said so: splitting a mixed line at the word
  where the voice changes, and a Call system announcement spoken over a
  party's words; Voice prints across a Case (the plan's fourth release).

## v1.138.0, 2026-10-19

```
Models: unchanged
Database: unchanged
```

The Call system: the phone system's recorded voice as a Speaker of its own
on a jail call. The voice plan's first release (ADR 0021); off by default.

- **A Speaker called Call system.** With the Admin's switch on, as a
  Transcript lands on a jail call (the Recording type, or a two-channel call
  the app found) the lines whose words carry one of the phrases on the
  Admin's list, or that both Sides heard, become the Call system's. Nothing
  is deleted and no word changes: the line keeps its time, its words and the
  engine's own label; only the Speaker shown changes. The count goes in the
  Transcript's provenance.
- **Never a person.** The Call system cannot be renamed, named or merged
  (the Speakers page's card has no name box and says "not a person"; the
  endpoint refuses with 409); it never becomes a Person in a Case; the rule
  that names a Side across a Case names the party and leaves its lines
  alone; the Speaker check and Suggest names never see its lines or offer
  it as a Speaker.
- **On the pages and in the exports.** Its lines are grey italics in the
  viewer, its chip grey on the recording's Speakers strip, its card without
  controls on the Speakers page; the Word export's Appearances table says
  "the phone system's recorded voice, not a person" in the Role column.
- **The memo and the chat.** The narrative rules, the Jail call summary
  template and the Case chat's rules gain one sentence: a line labelled Call
  system is the phone system's recorded announcement and never a party's
  words, said as "the call system announced"; an unedited Jail call template
  follows the new wording by itself.
- **Settings**, on the Speakers page of the Panel: **Call system** (Off) and
  **Call system phrases**, the shipped list of a prepaid-call system's
  announcements and prompts in generic form, one per line, matched as words
  inside a line, editable for the office's vendor and greyed while the
  switch is off. Decisions left to the build and taken here: the marking
  runs on a Recording whose type is Jail call or that the app found to be a
  two-channel call; capitals and punctuation do not count in a match.

## v1.137.3, 2026-10-16

```
Models: unchanged
Database: unchanged
```

The Clips page's table kept inside its column, and the second round of the
one-time prune.

- **The Clips page no longer runs under its pane.** Beside the pane the
  table's eight columns were wider than the column holding them, and a
  table does not shrink, so its last columns and their Download buttons
  showed through the clip's player and details. The table now scrolls
  inside its column if it ever outgrows it, and beside the pane the three
  columns the details repeat (Cameras, Saved, the row's Download) are left
  to the pane; a recording's one-word title may break. Below 1280 pixels
  the rows are cards and show everything, as before.
- **The one-time prune, round two.** v1.137.2's pass freed 35 GB of the
  169 it named: a cache record goes only when no later step of its build
  still points to it, and the filter named neither the COPY of the
  requirements file nor the plain requirements install, so the big layers
  above them stood (140 GB of the daemon's cache on the office's server).
  Two strings cover those links, the prune runs twice, and `.env` records
  the round that ran (`OLD_CACHE_PRUNED=2`), so it runs once more at this
  upgrade and never again. Left to the daemon's own collection on purpose:
  the base-image pulls and the build contexts, about 2 GB, shared with
  other builds.
- **The ledger**: the figures after round one, the upgrade's last build
  from nothing (the builder keeps 29 GB now), and the timers rewritten.

## v1.137.2, 2026-10-15

```
Models: unchanged
Database: unchanged
```

The build cache kept between upgrades, the records left behind on the
shared daemon pruned once, and the timers' zone told the truth. Nothing a
user sees changes.

- **The build cache is kept, up to a ceiling.** v1.137.0 emptied this
  project's builder after every build, so every upgrade that built an image
  built all three from nothing (twenty to forty minutes). The builder now
  keeps its newest records up to `BUILD_CACHE_GB` (60 as shipped, a `.env`
  value with a row in the install guide's appendix; one build of the three
  images leaves about 40 GB), and the least recently used go first past the
  ceiling, so an upgrade rebuilds only what changed. A fresh install's first
  build is as long as before: it starts with nothing either way.
- **The old records pruned, once.** Before v1.137.0 the images were built
  on the daemon's own builder, and the tidy step's filtered prune had
  stopped freeing their records at some tag: on the office's server 645 of
  them stood, 168 GB of the daemon's 175 GB cache, beside 20 of GIDEON's at
  0.8 GB. The first tidy after this upgrade prunes them by a filter of
  strings from this project's own Dockerfiles, checked against GIDEON's
  three (none carries one), says what the cache held before and after, and
  writes `OLD_CACHE_PRUNED=yes` to `.env` so the filter never runs again.
  Every build since v1.137.0 leaves nothing in the daemon's cache.
- **The check reads the timers.** `./transcribe check` says when an
  installed timer does not state the office zone and names
  `./transcribe install-timers`, which writes the units with sudo. The
  v1.137.0 section's "at every upgrade" is corrected: the upgrade runs
  without sudo and leaves the units alone.
- **The ledger**: the figures above, §6's observed use of the Docker volume
  (261 GB, most of it those records), and the corrected timer answer, in
  this project's subsection for GIDEON to fold.

## v1.137.1, 2026-10-15

```
Models: unchanged
Database: unchanged
```

CI's compose check copies the example environment, whose bind address
v1.137.0 left empty on purpose, so the check refused as a start would.
The check now gives it an example address, as the install does. Nothing
else changes; the release itself is unchanged.

## v1.137.0, 2026-10-15

```
Models: unchanged
Database: unchanged
```

Transcribe's half of the shared box's rules: the directions in the box
ledger's v0.3.135 entry and the install defects its v0.3.141 pair proof
found, answered by number in the ledger's log. Nothing a user sees
changes; the install, the check and the start fit a server shared with
another application, and an install on a fresh server succeeds where the
proof found it stopping.

- **The install guide's Step 0** follows the shared recipe: the container
  toolkit from NVIDIA's CUDA repository, no runtime-configure line and no
  Docker restart, containerd's image store set onto the Docker volume
  before the first image. `./transcribe check` and the install note a
  store still at the package default.
- **The data folder** is refused on the operating system's drive when the
  server has a data volume at `/data`, with the fix named; the question
  and its warning stay for a server with no data volume.
- **The stack starts without the engine's network.** With a shared engine
  named and its Docker network absent, `./transcribe bring-up` and the
  upgrade start the stack without the overlay and say so; the assistant
  shows as unreachable until the network is back and the stack is started
  again.
- **A builder of this project's own.** The images build through a named
  Docker builder, its buildkit image pinned by tag and digest, and the
  prune after a build runs on that builder alone; the word filter that
  could meet another tenant's cache records is gone.
- **The card's room and its name.** The install and `add transcription`
  read the card's free memory against the service's need and say when
  another tenant holds it; the check fails when a card the stack names is
  missing from the container toolkit's CDI spec, naming the fix.
- **Timers that state the zone**: each backup timer's calendar carries the
  office time zone from `.env`, written at install and by
  `./transcribe install-timers`. (Corrected at v1.137.2: this section said
  "at every upgrade", but the upgrade runs without sudo and does not rewrite
  the units; an existing install runs the command once.)
- **Caddy on the LAN address**: the example environment leaves the bind
  address empty, the install suggests the server's own address and refuses
  empty or every-interface, and the compose file refuses to start without
  one. This server already binds its LAN address, so nothing moves on it.
- **The pair proof's eight install defects**: the self-signed root's name
  fits a hostname up to 46 characters and refuses a longer one; a server
  without a card takes the transcription profile out and the engine
  question no longer dies reading an absent card; the directory's two
  secret files exist empty when sign-in is off; the self-signed key is
  handed to the app's account; the media worker's CPU limit comes from the
  host's own count, forty at most; the install writes `RELEASE_TAG` from
  the tag checked out; the backup timers are written disabled without a
  target; `create-local-admin` reads the password from a pipe.

Not in this release, on purpose: the firewall rules for port 8443 in the
shape the ledger's v0.3.76 entry gives, which get their own release and a
window with the operator present, and the worker's move to the engine's
new network, which is an operator's action at an hour agreed with the
other project. The ledger's rules version is 2026-10-15.2 with §2's
Transcribe ownership line completed.

## v1.136.1, 2026-10-15

```
Models: unchanged
Database: unchanged
```

The Timeline report's Word export prints its stills. It never had: the
stills were cut from every camera at every event, as the foot's count
showed, but the picture ffmpeg writes opens with a comment segment and
carries no JFIF marker, and the Word library knows a JPEG only by that
marker, so it refused every still, and the guard around the picture
swallowed the refusal. Each still is now rewritten with the marker before
it goes into the document. The report's tests draw their stills the way
ffmpeg does from here on, so the shape is covered. Found by the
maintainer's own export; nothing else changes.

## v1.136.0, 2026-10-15

```
Models: unchanged
Database: unchanged
```

The transcription service's edges, from the dependencies pass: after this
release it reaches nothing outside the building at run time, and every pin
binds when a job runs. The service is 0.5.0; its contract
(`docs/whisperx-api.md`) records the three changes.

- **No fetch at run time.** A recording in a language whose alignment
  model was not pulled used to make one fetch for it from the hub, by
  repository name and without a revision, through a model loader with a
  published flaw; the one path on which something not pinned could reach
  the service. That fetch is withdrawn. Such a recording completes with
  segment timing, as it did when the fetch failed; an office that needs
  the language adds it to `WHISPERX_ALIGN_LANGUAGES` and runs the pull.
- **The sentence-splitting table is in the image.** The aligner's sentence
  splitter reads an nltk data table that the image never carried, so it
  was fetched from GitHub on the first job after every container start,
  which no document named, and where egress was closed the job failed.
  The table is fetched at image build and the build proves the aligner's
  own call finds it.
- **The models are loaded by their pinned folders.** The two Whisper
  models were loaded by name, which asks the hub where a branch points, a
  note a fetch of one revision never writes: a moved branch upstream would
  have been fetched and run while every result still reported the pinned
  revision, and a fresh install could not switch models offline. The
  model process and the pull's warm-up load each model from the folder its
  revision was fetched into, as the diarization model always was.

The security note, the advisory research note, the service's README and
the models file say the same. The WhisperX image rebuilds on upgrade; the
diarizer and the app do not. After the upgrade, one recording through the
service proves the three on the server.

## v1.135.0, 2026-10-15

```
Models: unchanged
Database: unchanged
```

The pins release from the dependencies pass: versions and one-line
changes, no behaviour change. Every new pin was read from its source on
2026-10-15.

- **Caddy 2.11.4 to 2.11.7**, by its full tag and the digest that tag
  holds. The two releases in between fixed the connection pooling of the
  front door's authorisation check and the path handling after a prefix
  is stripped, the directives the media route is built on.
- **Django 6.1.1 to 6.1.2**, a patch release: a slow path in header
  parsing that any request could reach before signing in.
- **The secret scanner pinned**: gitleaks by tag and digest instead of
  "latest", and it now walks the whole history rather than the files as
  they are, since a secret committed and then removed is still in every
  clone. CI fetches the whole history for it.
- **The two GitHub Actions by commit** instead of the moving major tag,
  the version kept beside each as a comment.
- **CI's range check runs the Caddy the stack runs**, read from the
  compose file, instead of whatever the floating tag held that day.
- **Six diarizer constraints** the second install step had left to the
  day's resolve (the web face's own dependencies), pinned like the other
  147; and two environment switches that make the experiment-tracking
  libraries NeMo installs inert by setting rather than by luck.
- **The driver floor** in the WhisperX image's own comment says 570, as
  the research notes, the install guide and the self-test do.

On the server the upgrade pulls the new Caddy and rebuilds the app image
for Django; the diarizer image rebuilds for its constraints. The GPU
stacks are otherwise untouched.

## v1.134.1, 2026-10-14

```
Models: unchanged
Database: unchanged
```

v1.134.0's retry rule for the engine imported `httpx`, the client's old
transport. The openai package since its version 3 depends on `httpx2`
alone, so the app image carries no `httpx`: the first connection error
on the engine would have raised "No module named httpx" inside the
error handler and been reported as a problem instead of as unreachable,
with no retry. CI did not catch it because the transcription service's
development list brings `httpx` into the same interpreter. The rule
imports `httpx2`, the package is named in the app's own lists, and the
client's transport loggers (`httpx2`, `httpcore2`) are held at WARNING
like the rest. Found by the dependencies pass's first reader; nothing
else changes.

## v1.134.0, 2026-10-14

```
Models: unchanged
Database: migrates (0080: a Recording's size on disk kept on its row)
```

The performance pass of the code audit: its fifteen High and twenty-five
Medium findings fixed. Nothing a person does changes; what changes is how
much the server does for it. Measured on this release's own test fixtures:
Home with twenty cases 549 queries to 44; a batch page's poll with
twenty-five recordings 215 to 16; the Queue page's poll at a hundred jobs
305 to 6; a recording opened in a case of fifteen named people 114 to 41;
the case page's Speakers tab at two hundred recordings 944 to 80; the case
chat's poll at two hundred recordings 325 to 19; My recordings at fifty
314 to 15; ten byte ranges of a playback copy by an Admin ten audit rows
to one.

**Sizes are kept, never walked.** A Recording's size on disk is measured
when a file lands or goes (the upload, the pipeline, a Clip, a stretch)
and once a night, and kept on its row (migration 0080). Home, the Cases
page, the case page, the Status page, the Users page, the upload check
and the quota sum that column; none of them walks the disk in a request
any more. Rows from before this release are measured the first time a
page needs them, once each.

**The pages ask grouped questions.** Home's counts and pills for all of a
person's cases in a dozen queries instead of thirty a case; the batch
page's Jobs and Runs in two; the Queue page's Runs prefetched; the People
of a case from one query of who speaks where; the case chat's citations
in one; the incident page's cameras loaded once and its clock reads in
one query; the case page's videos told from the probe and its vision
requests fetched once; My recordings with its Jobs, Batches and clip
counts in a handful; the "what would go" counts in two. The Audit log's
date filter uses the index on the time column and counts at most ten
thousand rows ("More than 10,000 rows"). The Status page's reachability
checks are remembered for thirty seconds, and the transcription service
is asked for its speed at most once a minute with a short timeout, never
inside every poll.

**The polls behave.** No page polls while its tab is hidden; the Status
and Queue pages slow down when left alone (every fifteen seconds after a
minute, every minute after ten) and pause after an hour until a click.
The incident page and the assistant's tabs ask a small "busy?" question
while work runs and fetch the whole state only when it changes. The
recording page's two watchers stop when a job fails or finishes. Find in
a transcript waits for a pause in typing, a note saved at a moment
redraws its one row, and the incident wall's tick does nothing while
every camera is paused. The transcript's segments are compressed on the
way to the browser (Caddy's encode on the app's routes; the media routes
are unchanged), and the Speakers page asks for them without the word
timings it never reads: 3.3 MB becomes well under half a megabyte.

**The engine is asked less.** The transcript, the Digest and the papers
go ahead of the chat history in every chat (ADR 0020), so the engine's
prefix cache serves a follow-up question instead of reading the whole
transcript again. The overnight summaries are handed over as the
"Summaries at once overnight" setting allows (its ceiling is four now)
and a finished summary starts the next at once; the setting's wording
says what the night can do. A summary or a chat question on a video
still being prepared waits by being queued again a minute later, never
by sleeping in an engine lane. The app's token estimate counts a
transcript line's prefix, which undercounted a transcript by about a
quarter, and every Case Chat Reading is checked whole against the window
before it is sent. A connection error is retried only when nothing was
sent or the request is small; the Speaker check's whole read is capped at
four windows' time and its calls no longer think; Propose events tells
each window only the events near it; a comparison reads a report in one
window when it fits beside the record; the picture record reads the
transcript once and cuts the next span's clip while the engine describes
the current one; a Case Chat question renders each transcript once.

**The queue and the files.** The transcription service lists every queued
and running job of the app (it listed its two hundred newest, which with
more than two hundred Runs at once hid the oldest and let v1.131.0's
missing-poll rule fail them while the service went on transcribing them),
and the app asks about one Run before counting it missing. The poll
prefetches the Runs, writes a Run only when it changed, and asks every
thirty seconds while everything is queued. The loudness measurement no
longer decodes a video's picture. The nightly manifest hashes only files
whose size or time changed. An audit row's write no longer counts the
whole log under its lock. The hand-over streams the audio file instead of
holding it in memory, and the default queue runs two lanes with the poll
held to one. A merge fetches the service's results before its
transaction and relabels in bulk. The transcript and clip bundles are
built in a spool and streamed. The audit log's integrity check runs on
the queue and lands as a row. The workers' health checks run every five
minutes instead of every thirty seconds. The two-sides match walks the
second side once.

Left on the pass's page, on purpose: the Low findings; streaming the
engine's answer with an idle limit (not done blind against a shared
engine); the expectation computed on the case chat's ask; a single clip's
download read whole; a bulk settings read for the case page.

## v1.133.0, 2026-10-14

```
Models: unchanged
Database: unchanged
```

The leftovers pass of the code audit: what the iterations left behind,
removed where removing it changes nothing a person sees. The page the pass
produced lists twelve decisions for the maintainer; none of them is made
here.

**Five slips of the audit's own releases.** The incident clips' time
parser takes a finite number like every other time site (v1.132.0 had
missed it); the recording page's All cameras link carries the recording's
id and the time, not the spoken words, and the older `?event=` address is
no longer read; the dead worker row left behind by v1.132.0's heartbeat row
is gone; a sign-in decorator on a helper that no request reaches is gone;
the app's development requirements name PyYAML, which one test imports.

**Dead code.** About a hundred lines of Python nobody calls, found by
reading every module's names against every caller: unused helpers and
keys in the case, incident, notes, panel and clip pages, in backups, case
search, sharing, assignments, the overnight summaries, vision, the Speaker
check, the assistant, the comparison, dictation and the live pages. In the
front end, the case rail's hide and show, whose buttons no template has
carried since the rail learnt to fold, the lane and layer tables
nothing reads, three icons no page draws, the stylesheet's rules for
classes no template carries, and the viewer's flags for sides and panels
that every page already knows.

**The tests.** Fifty-five test files carried the same sign-in helper, ten
the same camera stamp, two the same WAV writer, and forty-seven the same
data-folder fixture in ten slightly different copies. They live once now,
in `tests/helpers.py` and in `conftest.py`, where the data-folder fixture
runs for every test; the few files that also stub the free-disk reading
keep their own. A duplicate script test is gone and two docstrings name
the release they cover. About a thousand lines fewer, the same tests.

**CI and the images.** The eight "does this file exist yet" guards from
the build's first weeks are gone, the Caddy check adapts the file with the
image compose.yaml pins rather than a floating tag, the secret scanner's
comment says the truth (its tag is still "latest"; pinning it is the
dependencies pass's), the release workflow says three images, the app
image no longer keeps curl, and the build contexts leave out the collected
static files, the rendered guides and the service's tests.

**The documents.** The guides said twenty-four things the app no longer
does: the install guide's Uninstall section now removes the three backup
timers the install writes (a real omission); the admin guide points at the
Vision page instead of naming seventeen settings withdrawn in v1.51.0 and
v1.54.0, and counts the templates, the starter lists, the failure kinds,
the mail kinds and the Email page's switches as they are; the user guide
names the viewer's tabs, the eight recording types, the eight kinds of
mail and the clean-up line as the pages have them; the README counts the
settings and the specifications. The settings catalogue has the Longest
Clip's real ceiling, the eight recording types, the thirteen templates,
the Vision page's rows marked, and the Incidents page's later rows named.
The glossary notes which words were withdrawn with the Interpreter, Find
moments and Moments, and how the Speaker correction and the Case entry's
"matter" stand since v1.129.0 and the rail. Nine decision records carry a
Noted line where a later release moved past them, and two name the
release that built them. `THIRD_PARTY_LICENSES.md` names the diarizer's
licence.

Left as it was, on purpose: the CI step that touches empty secret files
before `docker compose config` (the pass had it as needless; it cannot be
tried on a workstation without Docker, so it stays until CI itself can
prove it), the diarizer image's ffmpeg (NeMo's WAV path first), and
everything on the pass's list of decisions.

## v1.132.3, 2026-10-14

```
Models: unchanged
Database: unchanged
```

After the upgrade to v1.132.2 the upload sidecar would not start: v1.132.0
gave its hook retry wait as "10" where the sidecar wants a duration with a
unit, so it printed its help and exited, and uploads were refused until this
tag. The wait is "10s". Nothing else changes.

## v1.132.2, 2026-10-14

```
Models: unchanged
Database: unchanged
```

The upgrade to v1.132.1 stopped at the dump: v1.132.0 had moved the dump's
work folder under the backup folder, which the app's own account owns and
nobody else can enter, so the operator's shell could not write into it. The
work folder is gone. A dump and the configuration archive are now written
by the app's account itself, straight into the backup folder under a tight
umask, so the file is private from its first byte, lands on the data disk,
and passes through no folder on the way. Nothing else changes.

Because the failing step runs in the script already on the server, this tag
is reached by checking it out first: `git fetch --tags && git checkout
v1.132.2`, then `./transcribe upgrade v1.132.2` (the install guide's own
recovery).

## v1.132.1, 2026-10-14

```
Models: unchanged
Database: unchanged
```

The upgrade to v1.132.0 stopped at its new migration step with "Permission
denied" on the image's entrypoint. Two faults in the install script, both
from this audit's own releases:

- **v1.130.0's script-wide `umask 077`** reached the upgrade's git checkout,
  so every file that changed between the two releases was written readable
  by the installing account alone, and the image built from that checkout
  carried the modes: the app's own account inside the container could not
  open the entrypoint or the changed code. The umask is gone; a dump, a
  secret and a configuration archive are each written under their own
  tight umask or into a 0700 folder instead. And the upgrade repairs the
  checkout's modes before anything is built (tracked files and folders
  only; secrets, certificates and the CA root are untracked and untouched),
  so a checkout made by the previous release's script is put right.
- **v1.132.0's migration step** handed "python manage.py migrate" to the
  image's entrypoint whole, which turns the first word into the manage.py
  command and would have refused it. It hands over "migrate" now.

Nothing else changes. An office on v1.131.0 upgrades straight to this tag.

## v1.132.0, 2026-10-14

```
Models: unchanged
Database: migrates (0079: a Recording's playback tries, the backup status's
watched-since)
```

The robustness pass of the code audit: its eight High and nineteen Medium
findings fixed, each with a test that keeps the rule. Three of them were
this audit's own, from v1.130.0 and v1.131.0, and they go first.

**Put right from the last two releases.**

- A fast lane that stops answering no longer fails its Runs as "the service
  restarted": a lane that did not answer leaves its Runs where they were.
- The Status page's workers row reads the queue's own heartbeats ("3 of 3
  alive") instead of completion events that v1.130.0 had begun deleting.
- A dump's private folder is made under the backup folder, on the data
  disk, not on the root filesystem.

**Nothing stalled or stuck.**

- A service answer in the wrong shape (a page instead of JSON, a body cut
  short, a submit with no id, a job entry without a state) is the service's
  failure with its reason, never a merge tried again every minute with every
  other job waiting behind it, and never a Job queued for ever.
- A slow service is given more polls than a refused one before its jobs are
  failed; a playback copy that never came is made again; a job that stopped
  its own worker twice is failed with a line in the journal.
- A complete upload whose finish never reached the app during a restart is
  taken in by the minute sweep instead of being dropped ten minutes later;
  the sidecar tries the finish for a minute and a half.

**Numbers and dates that broke pages.** A time posted as "nan" or "inf" is
refused with the reason wherever a time is taken, so one bad placement can
no longer break the incident page for everyone; the audit log's typed dates
and page number no longer crash it; the three nightly sweeps run at half
past three in the office's time, not UTC.

**The pages.** The Speakers page's poll goes on after a failed answer and
its buttons come back; the Record page ends the recording when the
microphone goes away and says so, posts its upload id until the app has it,
and tries a failed end again; the incident page's actions say when the app
did not answer and the About box is kept while it is being written in; a
chat question the app did not take comes back to the box; the Upload page
keys files by their place (two files of one name no longer share a
recording) and resumes a broken upload from where it got to; five scripts
read the CSRF cookie correctly whatever its place; a rename, an undo, a
cancel or a summary that is refused says so instead of reloading.

**Operations.** The rollback writes the release tag it lands on, pulls or
builds, refuses over running work and takes a dump; the upgrade runs the
migrations as their own step and says what to do when they or the start
fail; the workers have ten minutes to finish at a restart and the gate
counts their work; the Status page says when the engine's check has
stopped and when a backup timer has never fired; failed job rows go after
a week; a full disk is named as such in a media failure or a document read;
the clip downloads are built on disk and streamed under threaded web
workers.

Phase 1 chapters 3 and 4, Phase 3 and Phase 6's amendments, the admin guide
and the install guide say so. Left for a follow-up: the Low findings, and
among the Medium ones the case chat's citations resolved per poll and the
bulk deletes inside a request.

## v1.131.0, 2026-10-14

```
Models: unchanged
Database: migrates (0078: a Segment's side link set null, a Run's missing
polls, one live Job per recording, one live Speaker check per transcript)
```

The data integrity pass of the code audit: its seven High and seventeen
Medium findings fixed, each with a test that keeps the rule.

**Four ways to lose work, closed.**

- **A live recording paused for more than ten minutes is no longer deleted.**
  The sweep that drops an abandoned upload leaves live recordings alone;
  a Pause stops their pieces, and they end by Stop or the page closing.
- **Signing out no longer removes a dictation's files.** The discard leaves
  the person's folder while a dictation lives there.
- **Retry after a failed Process again keeps the transcript.** The Sides
  are never remade under a transcript, and a line's link to its Side is
  set null rather than cascading.
- **A failed merge keeps the old transcript.** The new one is built under
  a savepoint; a failure rolls back and the job fails plainly.

**Nothing stuck for ever.**

- A media step that overruns its time cap is a media failure with Retry,
  and any other error in the pipeline marks the recording failed rather
  than leaving it "checking" with the person's uploads blocked.
- Every assistant writer (summary, chat, case chat, incident chat, names,
  the memo, the comparison, proposed events) that fails in the app's own
  code is marked failed with "Something went wrong in the app" rather than
  left "running"; a chat answers again and the night's summaries go on.
- A job the service no longer lists fails as "service restarted" within a
  minute; a lost hand-over is handed over again; Retry is offered on a job
  the Admin cancelled; a sound match handed back by a dead worker runs.

**The sums.**

- The sound match's overlap is computed correctly, so a short camera inside
  a long one is placed where it is and not minutes off as a strong match.
- A batch of exactly the limit (25 by default) is no longer refused at its
  first byte by a count that was one too many.
- A camera's events move with it when it is placed again, and a camera
  matched by sound follows its anchor when the anchor moves.
- Dates and times on the case page's Reviewed pill, the recording's Details,
  the Clips page, the sharing panel, the Dictations page, the Panel's engine
  line and the Word export's Uploaded row are in the office's time.
- A citation into a camera that began before the incident's zero opens at
  the right moment; the free-disk floor counts the file about to arrive.

**The rules the database keeps.** One live transcription job per recording
and one live Speaker check per transcript are constraints now; Process again
is refused while a job runs; a finish is claimed by one update before the
file is moved, as is the batch-finished mail; the speaker tools and the
check's store take the transcript's row lock; a deleted recording is never
written back by the media worker; a strong match lands only on a placement
unchanged since it was asked; a summary, chat or name suggestion already
done is not written again; the three deferrals a worker makes inside a
transaction wait for its commit.

**And.** A report whose only home is deleted goes with it, with its own row;
a Local admin who owns a case or holds a recording cannot be deleted until
they are handed on; removing a recording any way cancels its work at the
transcription service.

Phase 1 chapter 4, Phase 6 and Phase 8's amendments and the admin guide say
so. Left for a follow-up: the Low findings.

## v1.130.1, 2026-10-14

```
Models: unchanged
Database: unchanged
```

One line in the logging settings folded to the length the linter allows;
v1.130.0's CI went red on it while its Release build was green. Nothing
else changes.

## v1.130.0, 2026-10-14

```
Models: unchanged
Database: unchanged
```

The security pass of the code audit: the High and Medium findings fixed,
each with a test that keeps the rule. Nothing changes on a page; an upgrade
restarts Caddy for the two Caddyfile changes, and the stack now refuses to
start without `ALLOWED_CLIENT_CIDRS` in `.env` (the install has always
written it).

- **The upload sidecar's hook is the sidecar's alone.** The front door
  answers 404 for its path, the app refuses a call that came through the
  proxy, and an upload id is taken only in the sidecar's own shape and only
  when it names a file directly inside the uploads folder. The finish
  handler had joined the id straight onto the folder and moved whatever it
  named. The Record page's upload id is held to the same shape.
- **A served clip name is one file under clips/.** A name that climbs is
  refused by the media gate before anything is looked up.
- **Every page script escapes both quotes.** Fifteen scripts had escaped
  angle brackets and ampersands and left quotes alone, then put titles and
  document text inside single-quoted attributes.
- **The journal holds nothing a library would print.** The queue library's
  and the engine client's loggers are held at WARNING whatever `LOG_LEVEL`
  says, and the workers delete a successful job's row as it ends, so a
  sent message's address and words stay out of the journal and the job
  table.
- **The request record keeps no query string.** The Find boxes post their
  words, the all-cameras link from a chat citation names the recording and
  the moment rather than the line's words, and Caddy's log cuts every URI
  at its question mark.
- **A blank client allow-list stops the stack** with a message instead of
  letting everyone in.
- **The directory connection demands a valid certificate** in the app's
  own code, not by the client library's default.
- **The script's files are born private**: `umask 077`, and a dump or a
  configuration archive on its way to the backup folder is written in a
  folder of the run's own, mode 0700, removed when the script ends. It had
  passed through the shared temporary folder at the caller's umask.
- **The engine address stays in the building.** The setting refuses a
  public address or name with the reason.
- **Spreadsheet cells are text.** A chronology or recordings list cell
  that opens with =, +, -, @ or a tab is given a leading apostrophe, so a
  desktop spreadsheet never runs it as a formula.
- **A document page's picture is sent no-store** like every playback copy;
  it had carried a one-hour cache lifetime.

Left for a follow-up at the maintainer's word: the project networks marked
internal with a second network for the services that reach the office (a
change to the shared server that wants a ledger line), the Low findings,
and the two policy questions.

Phase 1 chapters 3 and 4's amendments, the catalogue's Engine address row,
the admin guide and the install guide's `LOG_LEVEL` line say so.

## v1.129.3, 2026-10-08

```
Models: unchanged
Database: unchanged
```

Two presses on the Sync sheet that work on many cameras at once, from the
same eleven-camera incident once v1.129.2 had placed its six stragglers:

- **Check the clocks.** A stamp is read once and never re-read by itself,
  so cameras read before the app could read a time with its zone stayed
  "unchecked" after the fix, eight of eleven on the office's incident. One
  press now reads every unconfirmed clock again, one after another, and
  places each camera from what is read; the button carries the count and
  says how many reads are waiting.
- **Sync ticked by the sound.** Clocks place cameras to the second, and
  camera clocks drift, so two cameras placed by their clocks sit a second
  or two apart. Tick the cameras, choose the camera to match against, and
  every ticked one is matched by its audio to a fraction of a second, each
  marked Matched by sound as its match lands. Sync all is unchanged.

## v1.129.2, 2026-10-08

```
Models: unchanged
Database: unchanged
```

Four things from an eleven-camera incident with three reports, found by the
maintainer on 2026-10-08:

- **A clock printed with its zone now reads.** The Axon stamp prints
  "17:11:14 -0500", and the picture reader sometimes keeps the zone inside
  the time; the app's parser took only a bare hh:mm:ss, so six of eleven
  cameras had no clock second and stayed "Not synced yet" while the page
  showed the clock on each. A time followed by a zone, a zone's name, or
  AM and PM now reads, and the confirming reads agree and mark the stamp
  checked. The six place themselves at the next Sync all without reading
  the clock again.
- **The Sync sheet fits its panel.** Its table shared a name with the
  camera tiles' sync bar, whose wrapping-row style laid the table out as a
  row 712 pixels wide in a 430 pixel panel, with the controls off the edge
  and the rows folding into each other when a camera's controls opened.
  The sheet is now one card per camera, the Cameras tab's shape.
- **Add the report asks one question.** "This report is about": the whole
  incident, or one camera's own report, each choice saying what it means
  and where the report lands; the incident is already chosen when you
  came from its Details tab, and the picker shows only when it was not.
  Most reports are about the whole incident, and the page says so.
- **Several reports on one Report tab** are a row of pills, one per
  document with its page count, and one document open at a time with its
  own Compare button; with one document the tab is as it was. Three
  reports had been drawn end to end in one scroll.

The user guide and Phase 6 and Phase 8's amendments say so; the mock-up is
filed with the specification.

## v1.129.1, 2026-10-07

```
Models: unchanged
Database: unchanged
```

Two lines of `./transcribe check`, at the maintainer's word:

- **The Email section sends one test message and stops.** It no longer
  counts the Sign-in group's members without a mail address in the
  directory; the check has no business doing that. The management
  command `mail_check count` stays for anyone who wants the figure by
  hand.
- **The Backup section says when it cannot read the secrets.** Run
  without sudo (from a script, or over ssh), the check used to call the
  backup key and password "empty" when it simply could not look inside
  root's secrets folder. It now says "could not read the secrets folder
  without sudo; run: sudo ./transcribe check", as the data folder's check
  already did, and counts no failure. The nightly backup checks both
  secrets for real and fails loudly, so nothing was at risk.

## v1.129.0, 2026-10-07

```
Models: unchanged
Database: unchanged
```

**The Speaker check as a list of proposals.** Read on the office's server,
v1.128.0's output was still a wall: nine labels on one call gave four
speaker cards and forty stretch cards in two vocabularies, Merge and
Accept, each card with a paragraph of arithmetic under it, and the engine's
sketch of who is who above them all. Everything the check finds is now one
kind of thing, a proposal you answer by ear:

- **Every card is a question with a yes and a no.** "Is Speaker 5 the same
  voice as Speaker 2?" with one line under it, "About a third of Speaker
  5's lines read like Speaker 2. Yes settles 58 lines.", the three moments
  and one of the speaker as itself, **Yes, the same voice** and **No**.
  "Are these 5 lines Speaker 1's?" with one moment, **Yes, move them** and
  **No**. No arithmetic, no list of other speakers, no reasoning; the bar
  keeps the figures on hover.
- **Biggest first.** The speaker questions come first, by lines settled;
  then the small ones the voice backs, with **Yes to all the voice backs**;
  the ones the voice could not judge, and the ones a speaker question would
  settle, fold under their counts. A count at the top says how many lines
  were found, settled and left, and goes down as you answer. Check again
  sits at the foot with its reason once something is settled.
- **A yes on a speaker question settles its lines.** The merge now carries
  the check's proposals with it: the ones it fulfils are accepted, one that
  proposed another speaker for a merged line keeps its proposal under the
  new label, one that proposed the merged-away label now proposes the
  surviving one. Undo puts them all back. A rename is followed the same
  way, so renaming a speaker no longer hides its proposals.
- **The sketch comes off the page.** The check still writes and reads by
  it; the page no longer prints it.

The user guide and the glossary say how to read the list; the mock-up is
filed with the specification.

## v1.128.0, 2026-10-07

```
Models: unchanged
Database: unchanged
```

**The Speaker check says the big thing first.** A run on the office's
server proposed 179 line moves on one transcript, and the second reading
backed one and set aside 178, 18 of them with the voice step agreeing.
The moves were not 179 slips: they were two or three voices under six
labels, seen line by line. The check's output is redrawn (ADR 0019):

- **One card per speaker** whose lines often read as another speaker's:
  how many and the share as a bar, what the voice step heard on them (two
  voices heard, one voice heard, or the voice is silent), three moments
  to hear and one of the speaker's own. **Merge** is the card's main
  button only when a clear majority of the lines and the voice step
  agree; below that the card describes, asks for a listen, and keeps
  Merge as a quiet "after listening" button beside Not the same. A card
  the voice step argues against offers no merge.
- **Then the stretches**: one card per run of moves between the same two
  speakers close together, with the span, the count, the reason, one
  moment to hear and Accept the stretch; the voice-backed first; those
  inside a speaker card's pair under a fold. Accept all becomes **Accept
  every voice-backed stretch**; **Check again** reads the transcript
  afresh after your merges.
- **The second reading is retired.** The voice step's note is the one
  measure, said in words on every card. Nothing is dropped and nothing
  moves until you say so, as before. The user guide and the glossary say
  how to read the cards.

## v1.127.1, 2026-10-07

```
Models: unchanged
Database: unchanged
```

**Two things on the recording page.**

- **The word mark stayed behind.** As the transcript followed the sound,
  the last word spoken of every line passed kept its underline, so a
  played stretch left a trail of marked words. The mark leaves with the
  line.
- **Check the speakers first, as advice.** On the Speakers page Check
  the speakers now stands before Suggest names, and one line says why:
  for the best names, check the speakers first, since a name rests on
  the lines a speaker has. While suggested corrections wait, or the
  check has not run on this transcript, the line beside Suggest names
  (and the question on the recording page) says so and adds "works
  either way". Nothing is withheld; the user guide's two bullets open
  with the same practice.

## v1.127.0, 2026-10-07

```
Models: unchanged
Database: unchanged
```

**The Notes page, the notes first.** At a 1366 by 768 laptop the page
spent a third of its height before a line of transcript appeared, the
player had two control bars, and four lines fit. Of three mock-ups drawn
against that, the maintainer picked B: the notes are the page, so they
are the wide left column, a reading list in call order with the pills
and the Find box above it and Previous and Next under it; the recording
in hand is the right column with one player bar (Play and the time are
the page's; the browser's own bar is hidden for a sound recording and
kept under a video's picture), the waveform, the lines around the
moment, Note at this moment and Mark reviewed. The head is one line:
Back to the case, the title with the case's name and the counts,
Recordings and Details as buttons that swap the left column with Notes
as the way back, and Export. Both columns fill the window and scroll
inside themselves; under 1280 wide the player comes first, no taller
than half the window, and the notes follow. Nothing the page does
changed: the keys, the pop-out, Find, the two stepping modes and
Mark reviewed are as they were.

## v1.126.2, 2026-10-07

```
Models: unchanged
Database: unchanged
```

**Two things on the incident page.**

- **The chat crushed the page.** Since v1.112.0 the open Gideon panel
  docks as a column on a wide window and the page keeps its room beside
  it, which suits the case page. The incident page's desk cannot give up
  the room: its work panel keeps its width, so the wall of cameras took
  the whole loss (687 px to 231 at 1366 wide). On the incident page and
  the Notes page, which share the desk, the panel floats over the page
  again.
- **The chat list stayed open.** The list of chats closed only from its
  own heading or by picking a chat. It closes when a click lands anywhere
  else, and on Escape.

## v1.126.1, 2026-10-07

```
Models: unchanged
Database: unchanged
```

**The fold saves as you change it.** In a recording's expanded row on
the case page, the type and the description saved only when the small
Save beside them was pressed, while Assigned to right under them saved
on change; a type picked and then left looked saved and was not, and
even a saved one showed in the row's Type column only after a reload.
The type now saves the moment it is changed and the description when
the box is left or Enter is pressed; the row's Type column follows at
once, a quiet "Saved." says so, and a failure says why. The Save button
is gone.

## v1.126.0, 2026-10-07

```
Models: unchanged
Database: migrates
```

**Chats, yours first.** On a shared case the Gideon panel opened on
every colleague's history. Nothing becomes private, as Phase 2's
principle keeps it: the panel's chat list now opens on **Mine**, the
chats you started, with **Everyone's** one tab away, each chat named for
who started it. A colleague's chat says whose it is at its top and names
the asker on each question, and what you ask in it goes in under your
name. Someone alone on a case sees no tabs. The incident page's chats
carry the same names. Migration 0077 records who asked each question;
older questions are shown as their chat's starter's.

**Share shows the person at once.** Sharing a case succeeded but the Team
block did not show the new person until a reload: the page was still
trying to add a row to the table the Team block replaced. The page now
reloads after a share, as it does after a Transfer.

## v1.125.1, 2026-10-07

```
Models: unchanged
Database: unchanged
```

**Two things the maintainer met on the case page.**

- **Add people did nothing.** The Team block's button and the Share button
  shared one id, and the browser gave the click to the first. The Team
  block's button is gone: Share is the one way to add people to a case,
  and the block's empty line says so.
- **The tabs ran under About this case.** The seven tabs never wrapped or
  shrank, so on a 1366-wide laptop, or a wider screen zoomed past 100%,
  the row ran under the right pane. The row folds onto a second line when
  it must, and when the page's main is narrower than a wide desktop the
  tabs' icons go so the words fit on one line longer.

## v1.125.0, 2026-10-06

```
Models: unchanged
Database: unchanged
```

**The data folder on the OS drive is a question, not advice.** The
install's question about the app data folder said "not the OS drive" and
took any answer. It now checks whether the folder, or the nearest parent
that exists, sits on the operating system's own filesystem, says so in
amber with the reason (recordings fill a drive, and a full OS drive stops
the whole server), and asks whether to use it anyway, with no as the
default. `./transcribe check` prints the same as a note. Nothing changes
for an install whose data folder is already on a drive of its own.

## v1.124.1, 2026-10-04

```
Models: unchanged
Database: unchanged
```

**Home's Running now, measured after v1.124.0.** On the office's server
Home still asked 366 queries for an Admin, and 78 of them came from one
place: finding the person's unfinished batch walked every batch they had
ever uploaded, newest first, and asked each one two questions. The batches
are now sorted in two grouped questions, and the newest unfinished one is
the answer, as before. The same lookup opens the Upload page and guards a
new upload, so those are lighter too.

## v1.124.0, 2026-10-04

```
Models: unchanged
Database: unchanged
```

**What the server showed after v1.123.1.** Measured on the office's server
once the settings cache was on: the Search tab and Home still asked far
more of the database than their pages warrant.

- **The Search tab's events** fetched a camera's recording once per hit
  (384 of the 643 queries for one common word on the largest case): the
  camera list for an incident was built again for every hit. It is built
  once per incident with the recordings joined.
- **Home** asked each batch four questions of its own and each incident
  five for its pills, and each case for the days the clock was off: 362
  queries for an Admin with nine cases. The batches come in one query with
  their four counts, an incident's pills come from five grouped queries per
  case, and the Off spells are read once per request.
- **The upgrade's registry noise.** While the packages are private the
  registry answers "unauthorized" and "denied" for the app's own three
  images, and Docker printed every refusal before the upgrade fell back to
  building them here. The upstream images are still pulled loudly, so a
  registry out of reach is seen; the app's own three are pulled quietly,
  and one line says they are built here.
- **The recording page's note box** says whose words it holds ("Written by
  Ana Ruiz on 04 Oct; saving replaces their words"), as the Notes page and
  the Preview do since v1.123.0.
- **The case chat's audit row** counts the recordings read whole on every
  route; on the whole and narrowed routes it had read 0.
- **The Upload page**, paused for a full disk, tells an Admin the free
  space and the floor beside the link to the Limits page.
- Not changed: the incident page's state poll still sends the whole state;
  a version that lets the poll answer "nothing changed" needs every writer
  of the incident to move it, and is a release of its own.

## v1.123.1, 2026-10-04

```
Models: unchanged
Database: unchanged
```

**The settings cache switched on.** v1.123.0 shipped the middleware that
reads each setting once per request but not the line in the settings
module that installs it, so the server ran without it: the largest case
page still took 281 queries and its Search tab 729. The line is in, and a
test now asserts the middleware is installed. Nothing else changes.

## v1.123.0, 2026-10-04

```
Models: unchanged
Database: unchanged
```

**The thorough walk's fixes.** Forty items were found on 4 October walking
every page as a user, with a second user on every shared feature, on the
local app and on the office's server; the ones that blocked, misled or
slowed are fixed here, with the polish.

- **Transfer reaches the team.** Hand this case to a colleague offers the
  people on the case first, then any colleague who has signed in, and the
  transfer accepts a collaborator; it had used the Add people list, which
  leaves out everyone already on the case, so a shared case could not be
  handed to its own team.
- **Each setting is read once per request.** A page that drew hundreds of
  rows asked the same toggles hundreds of times, one query each: the largest
  case page on the office's server ran 412 queries, its Search tab 1,472
  for one common word, the incident page's state 220 at every poll. A
  request now keeps each setting it reads, and the case page, the Search
  tab and the incident page look their cameras up once instead of once per
  row, hit or camera.
- **Nobody's note is replaced unseen.** The note box on the Notes page and
  in the Preview says whose words it holds ("Written by Ana Ruiz on 04 Oct;
  saving replaces their words"), the save carries what the box opened on,
  and a note that changed while the box was open is refused with who
  changed it; the recording page's box and an event's note on the
  chronology carry the same check.
- **Search finds what it promises.** One word of a listed name reaches the
  name's spellings (type the surname and the lines heard as "jordan" light
  up as also heard as); a short word one letter off is a close match
  ("knive" finds "knife"): the floor steps with the length and a form under
  it counts only when it is the word a letter off, so "pillow" is not near
  "pills". A name typed as a term and then given to a speaker is one entry,
  the spellings on the Person.
- **The case page fits the room it has.** With the Gideon drawer docked on a
  laptop, the two columns had squeezed the list to a third of the width and
  About this case sat beside a crushed tab row; the columns now follow the
  width main has, not the window's, and go to one when there is no room.
  The floating Ask Gideon button no longer covers a page's last row.
- **Words.** Home and the Upload page say the same thing while transcription
  is away (uploading is paused; what is in the line waits). The sign-out
  page counts only the clips that go with the session. The Delete case
  dialog says the case does not go to the Recycle bin. The Add people dialog
  says what a collaborator can do in Phase 9's terms. The incident page's
  Done is Back to the case. The Notes page says "recording" unless every
  recording in the case is a call. A camera's date on the Incidents tab
  reads as the rest of the page does. The Users page says a person who has
  never signed in cannot yet be added to a case. The vocabulary head reads
  "1 name or place". Find on the Notes page lists its hits in call order.
  The audit row of a note names the recording and the time. Home's session
  block no longer repeats the case's Summaries tonight pill. The Also an
  owner tick stands alone. The keyboard list shows R only where Mark
  reviewed is offered. A colleague's session recording opened by URL
  answers "No page here", as a case does. The Incidents tab's columns carry
  titles. A case's downloads carry the date and time in their names.
- Not changed: the incident page's state poll still asks for the whole
  state, now in far fewer queries; a poll for what changed is a later
  release. The two-channel head pill already carries its explanation as a
  title.

## v1.122.0, 2026-10-04

```
Models: unchanged
Database: unchanged
```

**Three small things left from Phase 9.**

- **The Audit log page groups a Divide.** Divide among writes one Recording
  assigned row per recording, as the specification asks, so a Divide of 240
  calls among four people was 240 rows on the page. The page now folds the
  rows of one Divide under one line, "Recordings divided among 4 people:
  240", with the rows beneath it behind "The 240 rows". The rows themselves
  are unchanged: the line is how the page reads them.
- **Boost and the sides on the Notes page.** The bar over the waveform
  gains the recording page's Boost, and on a two-channel call the control
  that shifts the sound towards one side, named for the call's two Sides.
  The setting stays as you step from call to call, so a quiet batch is
  turned up once. The audio graph is built again for each recording the
  page opens, since a player is handed to the browser's audio once.
- **The disk question answered, nothing built.** Measured on the office's
  server across 64 recordings and 21.6 hours: the ASR audio the
  transcription service reads is 115 MB an hour per Side, under a tenth of
  what a recording keeps; the uploaded bytes and the Playback copy are the
  rest, and for a sound file both are small. No sweep of the ASR audio is
  planned. The figures are in `docs/research/disk-per-hour.md` and the admin
  guide.

## v1.121.4, 2026-10-04

```
Models: unchanged
Database: unchanged
```

**The case page's query count.** v1.121.3's CI was red: the team's names
were worked out three times a page (the rows, the Team block and the
Assign to list), and the case page's fixed query budget, measured at 80
recordings, went two over its cap. The names are now worked out once per
page and handed to the rows and the Team block, and the cap records the
new count. Nothing a person sees changes.

## v1.121.3, 2026-10-04

```
Models: unchanged
Database: unchanged
```

**The two walks' findings** (the feature walk and the export walk of 4
October on the office's server), with the probe of Gideon reads what fits
written up.

- **A note on a chronology event is whole in the spreadsheet and the Word
  table.** A note longer than 120 characters, or on two lines, was split at
  its first sentence into the Event and Detail columns by the rule made for
  typed events; the Note column beside it sat empty. The note is now the
  Event whole, and the Detail is the transcript line it rests on.
- **Every export tells the office's time.** Stored times on the covers
  (Uploaded, Processed, Started, Written) and in the file names of summary,
  chat and case chat exports were printed in UTC, five hours from the
  Exported line beside them; all now print in the server's zone.
- **The notes export** carries the running head and the page marking every
  other Word export has.
- **Find on the Notes page steps with Enter**, lights the hit it is on and
  says "Hit 3 of 15" in the foot, as its box promised; a pressed hit is lit
  too.
- **The Notes tab keeps a link to the Notes page** beside Search notes, with
  the head's button kept.
- **Gideon's earlier answers reach the engine without the app's own opening
  lines** (what was read, what was not, the videos read from the transcript
  alone): the probe found the engine copying them into later answers, once
  with an earlier question's figures.
- **A narrowed question says how many it read**: "Read 3 of the 4 recordings
  narrowed to on the page" when one had no transcript.
- **Two team members with one name** are told apart by the username beside
  it, in the Assigned to column, the Team block, the Divide card and the
  fold's select.
- **The admin guide** says to reload open pages after an upgrade: a page
  left open from before still runs the old scripts.
- **The research note** `docs/research/case-reads-what-fits-probe.md`
  records the probe of 4 October: five questions over twelve recordings,
  the overviews first and the picks read whole, counts only. The selection
  template's wording holds as shipped. The box ledger's log carries the
  first run of Summaries tonight.

## v1.121.2, 2026-10-04

```
Models: unchanged
Database: unchanged
```

**The assignment tools fold away until a case uses them** (Phase 9
chapter 3, at the maintainer's word after the first walk). An incident
reviewed by one person was wearing the whole apparatus: a tick column on
every row, the bar "0 ticked: Assign to, Unassign, Divide among", five
pills and an Assigned to column reading "nobody". Now, while nothing in
the case is assigned, an owner sees one secondary button on the
Recordings tab, **Divide the work**, and pressing it opens the tools on the
page without a reload. Once any recording is assigned, or the list is
narrowed by a pill, the tools are open for everyone with the case, as
before. A collaborator never sees the button. Nothing else changes: the
Team block, the vocabulary block, the summaries line and the Notes page
button stay as they were.

## v1.121.1, 2026-10-04

```
Models: unchanged
Database: unchanged
```

**The Notes page after its first walk on the server** (Phase 9 chapter 4;
the maintainer's picks from the mock-ups of 4 October).

- **The door.** A secondary button **Notes page** in the case page's head
  beside Add recordings, on every case and seen from every tab; the Notes
  tab's "Open as a page" is gone from its toolbar (it read as an export and
  was absent on a case with no notes yet). Each note's "on the page" link
  stays.
- **Notes on events.** A note on an incident's chronology event is on the
  page too: under the camera it sits on, at the event's moment by that
  camera's clock, marked "on the event" with the time of day; pressing it
  plays the camera there and shows the note under the nearest line,
  read-only with a link to the event, since the chronology owns it. The
  lead counts them apart.
- **The pop-out** was drawn under the page's own player on the server: the
  mounted player kept the floating Preview's stacking order. Fixed.
- **The lead line** reads "21 notes on 7 of 21 recordings", not "on 21
  recordings".
- **The Recordings tab** is cards, with Listen on the first line, so
  nothing is off to the right at the panel's width.
- **One Ask Gideon** on the page, the floating one; the head's is gone.
- **Open the call** is a plain button, not a faint link.
- **The player bar's sentence** says "above the lines" for a sound
  recording and "under the picture" for a video.

## v1.121.0, 2026-10-04

```
Models: unchanged
Database: migrates (0076: the case chat turn's route, scope and selection)
```

**Gideon reads what fits** (Phase 9 chapter 6, ADR 0018): a question to
Gideon about a case is never refused for size. The person's narrowing on
the page is the question's scope, and over the ceiling Gideon reads every
recording's overview first and then the recordings they point to, whole.

- **The scope.** What is in view is what Gideon reads: the Recordings tab
  narrowed by its filter box or its pills, a search's hits while the Search
  tab is in view, the Notes page narrowed by its pills and filters. The
  drawer's head says so before the question ("Reads the 14 recordings you
  have narrowed to"), the question is posted with the scope's kind and the
  recordings' ids and nothing typed, the server keeps only the recordings
  in the case, and the scope is kept on the turn so the export says under
  each question what it read. No picker.
- **The routes**, by one rule the page's expectation and the task share:
  within the ceiling the words are read whole, as before, narrowed or not;
  over it, when any recording has a summary, two passes; over it with no
  summary at all, today's Digest fallback and then the one refusal that
  survives, which now says to write the summaries tonight.
- **Pass one.** One short line per recording and its overview, the summary's
  first part cut at a sentence end to a budget so that every recording fits
  one Reading, the People line with the case's spellings, the chat's
  earlier questions and the question, under a schema, without thinking:
  the recordings that bear on the question in order of relevance with one
  line of why each, at most the new Limits setting "Case chat: most
  recordings the overviews may point to" (30). Under 60 tokens a recording,
  pass one is split in two and the picks merged by rank. Its wording is the
  new template "Case chat: which recordings", with Reset to default.
- **Pass two.** The picks in relevance order until they fill the new Limits
  setting "Case chat: Readings after the overviews" (one), put back in
  upload order and read exactly as before: the same header lines, notes
  blocks, incident blocks, combining call and citation checks, so citations
  are to real lines. The answer's first line says what was read and what
  was not: "Read the overviews of 812 recordings, then 11 whole; read 11 of
  the 31 they pointed to, so narrow the question for the rest. 17
  recordings have no summary yet and were not read; the case page offers to
  write the missing summaries tonight." A selection that names nothing is
  the answer, with the engine's note.
- **Renamed.** The Limits row "Case chat: most hours of talk per question"
  is "Case chat: hours of talk read whole per question", the same key and
  range.
- **Said and kept.** The drawer's grounding line explains a large case and
  the narrowing; the panel says "Reading the overviews of 812 recordings..."
  and then "Reading 11 recordings whole..."; the time expectation for a
  two-pass question is learnt apart from a whole reading's. The audit row
  gains the route, the scope's kind and count, and the counts of overviews
  read, pointed to, read whole and without a summary, never the question,
  a reason or a word of an overview.

Before it is relied on: the chapter's probe from the server's `llm-worker`
on the office's largest case (the overview lengths the Jail call template
gives, pass one's seconds and picks for five questions the maintainer
judges, pass two's seconds), recorded as counts in
`docs/research/case-reads-what-fits-probe.md`, and the selection template's
wording settled there.

Server note: `./transcribe upgrade v1.121.0` migrates (0076). Nothing shared
moves; the load's shape at the engine changed and the ledger's log says so.

## v1.120.0, 2026-10-04

```
Models: unchanged
Database: migrates (0075: the batch's and the recording's marks, the
Summary's overnight flag and its tonight state)
```

**Summaries tonight** (Phase 9 chapter 5, ADR 0017): a summary for every
recording, written in the overnight window. Phase 1 chapter 17's "no
Summarise all" is reversed for the night alone; New summary by day is as it
was.

- **The tick.** On the Upload page, under Enrich with vision, "Write each
  recording's summary tonight", offered when the Summary is on and the
  batch goes into a case (a session's recordings are gone by night). Its
  starting position is the AI assistant page's new setting "Summaries
  tonight starts ticked", Off as shipped. The batch keeps the tick and each
  recording the mark.
- **The mark.** When a transcript lands with the mark, one Summary is made
  in the new state "tonight": the template chosen for the recording's type,
  Standard length, no Focus, the same Summary a press of New summary gives.
  Never a second one for a recording that has, or is getting, a summary of
  its current transcript. The recording page's card says when it is due.
- **The case page.** The line above the list says how many recordings have
  no summary and how many are tonight, and offers "Write the 388 missing
  summaries tonight" to anyone with the case; one press marks them all and
  writes one audit row, "Summaries scheduled", with the count. The rows say
  "summary tonight" in the muted tone, or "summary not reached last night;
  tonight again". The case's line and Home carry "Summaries tonight: 198"
  in the plain tone, never under Needs you.
- **The night.** The minute tick that runs the night's vision work now runs
  the summaries after it: inside the Vision page's window, on a minute when
  no video is queued or being enriched, the oldest summary marked tonight
  is handed to the summary worker, one at a time, or two when the Vision
  page's new setting "Summaries at once overnight" says so. A recording
  whose own vision is tonight keeps its summary until its picture is done,
  so the summary reads the words and the picture together. While the engine
  fails the minute check nothing is handed over and nothing fails. As the
  window closes, what it did not reach is marked not reached and written
  the next night. The window's two settings are no longer greyed behind the
  vision position, since the summaries use them whatever it is.
- **The mail.** The Batch finished message gains one line, "Each
  recording's summary will be written tonight", when the batch carried the
  tick. No new mail.
- **How heavy.** A 15-minute call is about 3,000 to 4,000 tokens read and
  up to 1,600 written, about 90 seconds at the app's starting figure, so
  800 calls are two nights one at a time or one night two at a time; the
  real figure comes from the office's expectation rows after the first
  night and goes in the box ledger's log.

Server note: `./transcribe upgrade v1.120.0` migrates (0075). Nothing
shared moves; the night's load on the engine is new and the ledger's log
says so.

## v1.119.0, 2026-10-04

```
Models: unchanged
Database: unchanged
```

**The Notes page** (Phase 9 chapter 4): the case's notes as a work page,
the incident page's shape without the wall.

- **The page.** Open as a page on the Notes tab. On the left, one
  recording at one moment: the Preview mounted into the page, with the
  recording's title and pills, the player, a waveform with every note
  marked, the lines around the moment and the note under its line,
  editable where it sits; a fold with the summary's overview. On the
  right, the work panel: Notes (every note grouped under its recording in
  call order, pills by writer and by type, the row playing lit), Recordings
  (the list with its filter box, the Mine and Reviewed pills, Listen) and
  Details (the case's figures, the team, the vocabulary, the downloads),
  with a Find box over the notes and the recordings' words whose hits open
  as a layer and play on the left.
- **Stepping.** Previous and Next note through the notes listed, crossing
  into the next recording; from the Recordings tab, Previous and Next call
  through the recordings themselves, "Call 3 of 6 left for you". Mark
  reviewed in the foot in both modes, with the same question as the
  recording page.
- **Open the call** opens the whole recording in a window over the page
  (every line, its own player), never a jump away; Close or Esc returns
  exactly, Open the full call leaves for the recording page.
- **Keyboard**: Space, the arrows, J and K, N, R, O, / and ?, listed on
  the page's own shortcuts overlay.
- The Notes tab's rows gain "on the page", which opens the page on that
  note. The seed's fictional office gains a case of twelve calls with notes
  by both its people, for the walk.

## v1.118.0, 2026-10-04

```
Models: unchanged
Database: migrates
```

**The Team, Assigned to and Reviewed** (Phase 9 chapter 3). Who is on a
case and who owns it is plain to everyone; an owner divides the
recordings among the team; the assignee marks each one reviewed on
purpose and takes it back when wrong. No other states.

- **The Team.** The owner's "Shared with" panel is the Team block every
  member sees: the owner first, each person with when they last opened
  the case and how many recordings are assigned to them, reviewed by them
  and noted by them. Add people is the share flow under its new name on
  the page; the dialog and the mail keep saying shared.
- **Also an owner.** One tick an owner may put beside a person, so they
  may add people and assign as the owner does; rename, transfer, delete
  and the tick itself stay the owner's. Not a level: nothing is narrower
  than a Collaborator.
- **Assigned to.** One team member per recording: in the row's details,
  on ticked rows (Assign to, Unassign), or by Divide among, which deals
  the unassigned recordings evenly, oldest first. An Assigned to column,
  the pills Mine, Mine not reviewed, Reviewed and Unassigned (combining
  with a person's name from the Team block, for handing a colleague's
  recordings over), a pill in the recording page's head, "6 of 80 left
  for you" on Home and the case's line in the plain tone, and three
  columns in Download the list. Removing a person clears their
  assignments and the confirm says so; a move to another case clears the
  moved recording's.
- **Reviewed.** Mark reviewed in the recording page's action line, or the
  key R, asks one question with what the app knows ("You have left 2
  notes on it", or "You have left no note on it. Mark it reviewed with
  nothing to note?"), then shows the green pill, Not reviewed after all,
  and the person's next recording to do. The assignee and owners may
  mark; a new assignee clears the mark.
- **Audit rows**: recording assigned, recording unassigned, recording
  marked reviewed, recording marked not reviewed, case owner added, case
  owner removed; a username and a cause, never a title or a note. The
  Audit log page does not yet group a Divide's rows under one line; that
  follows in a slip.

Migration 0074: the Share's mark, the Recording's assignee and review.

## v1.117.0, 2026-10-04

```
Models: unchanged
Database: migrates
```

**Names across many recordings** (Phase 9 chapter 2). The engine mishears
names, and across 800 calls one person is spelt three ways. The case now
keeps what it has learned and uses it wherever it reads; no transcript is
ever rewritten.

- **The Case vocabulary.** A block in the case's right pane: names and
  places, each with the spellings the engine has been heard to give it
  ("also heard as"). The case's People are entries by themselves. Anyone
  with the case adds a name or a spelling; the owner removes one. Audit
  rows carry the count of entries, never a name.
- **Into recognition.** Every recording added to the case, and every
  Process again, carries the case's names between the office's list and
  the batch's own; the Upload page says how many go with the recordings.
- **Into Search.** A search for a listed name also lights its spellings,
  marked "also heard as" after the exact hits and the close matches; a
  name of two words is also tried joined, and a joined name split.
- **Into Gideon.** The People line that opens every case chat call
  carries the spellings and the places, and the Case chat template says
  that a listed spelling is the same person or place (the shipped wording
  changes; an unedited template follows it).
- **One voice on every call.** The Speakers tab's one sentence, "On every
  call in this case, Side 1 is ...", names that side on every two-channel
  call that has a transcript, and on each new one as it lands; a side
  named by hand keeps its name. A call with both voices in one track has
  no sides and is not covered: the tab says how many such calls the case
  holds, to be named with Suggest names or by hand.

## v1.116.0, 2026-10-04

```
Models: unchanged
Database: unchanged
```

**Fit for 800** (Phase 9 chapter 1): the case page made for a case of
hundreds of recordings.

- **The rows from a handful of queries.** The case page built every row
  with its own questions to the database (its newest job, its speakers,
  its incident, its clip count), and twice over. It now asks a handful of
  questions for the whole case and joins them, so a case of 800 calls
  draws in a moment.
- **Filter these recordings.** A box over the Recordings tab narrows the
  rows as you type, by title, type or who added them, with "12 of 812
  shown" beside it; the details fold follows the rows left.
- **A Notes column** on the Recordings tab: "3 notes, A. Okafor and
  D. Chen", two writers named and then "and N more".
- **Download the list.** The case's recordings as a spreadsheet file (a
  CSV, UTF-8 with a byte order mark so Excel keeps the accents): title,
  type, added on and by, length, state, speakers, notes, note writers and
  description. One audit row, "case list downloaded", with the count.
- **The Notes tab's rows** carry the recording, its type, the moment and
  the writer for the Notes page to come, and the one incident lookup per
  row is one per case.

**The Phase 9 specification is published**, `docs/spec/SPEC-PHASE-9.md`,
"The review of many recordings": six chapters, each a release to come,
for a Case of hundreds of recordings reviewed by a team: the case page
fit for 800, names across many recordings (the Case vocabulary), the
Team, Assigned to and Reviewed, the Notes page, Summaries tonight (ADR
0017) and a Case Chat that reads what fits (ADR 0018). The glossary gains
the phase's words and `docs/spec/mockups/phase-9-mockups.html` holds the
eight screens the maintainer picked. Nothing in the app changes with this
commit.

## v1.115.0, 2026-10-03

```
Models: unchanged
Database: unchanged
```

**Home is one cases list beside the session, with incidents under each
case.** The maintainer's pick from three drawings, after v1.113.0's two
columns left the room under Needs you empty on a desk monitor.

- **One cases list.** Needs you is no longer a box of its own: the cases
  with something to settle are the first group of the Cases list, under a
  Needs you heading in the warning tone and tinted, and the rest follow by
  last activity. Running now is the first line of This session. On a
  window 1600 wide or more, Cases stands on the left (three fifths) and
  This session on the right, two lists of a like length; on a narrower
  window they are one list in that order.
- **An incident is one press away.** Under every case that has incidents,
  one line lists them: each a link to the incident's page, with its
  cameras, where they stand on the clock ("3 of 3 synced"), and its own
  pills (not synced, events to check, proposed events waiting, a memo with
  newer events), each pill a link to the incident. The case's row keeps
  the pills that are the case's. A case needs you when the case or one of
  its incidents carries a pill in the warning tone, as before.

## v1.114.0, 2026-10-03

```
Models: unchanged
Database: unchanged
```

**The names waiting are cards, and the document page's head is every
page's.** The last pieces of the October walk: its item 1's Speakers box,
and a head the walk's log noted.

- **Name suggestions on the recording page are cards.** When Suggest names
  has found names, the Speakers box says how many wait ("4 names
  suggested") and shows one card a name, two across where there is room:
  the speaker and the name; how sure the assistant is, in plain words
  (Sure, Fairly sure); why, in a few words (Named themselves, Named by
  another, From what they do); the line it rests on, with who said it when
  it was another speaker; **Hear it**, which plays from three seconds
  before that line; and "In this case already, in 2 recordings" when the
  case has met the name. Accept and Reject are where they were. The list
  had been two lines a name down the box with only the quote beside each;
  the cards take about the same room on a laptop (three across at 1366
  wide, so three names are one row) and give the reason with it, which is
  what lets a reader decide at once. The fold still puts the whole box
  away, and an accepted or rejected name takes its card with it.
- **The document page's head is the pattern every other page took** in
  v1.107.0: the case's name and the ways back as the eyebrow, the title at
  the title size, the page box, Find and Download beside it, the pages line
  under. It had a larger title of its own.
- The sign-in card on a phone, the walk's item 5, was seen at 390 wide on a
  local run of the app: it holds. Nothing changed.

## v1.113.0, 2026-10-03

```
Models: unchanged
Database: unchanged
```

**Wide screens are used.** The walk's item 11, the last of its layout
findings. Stylesheet and two templates.

- **Home on a desk monitor** stands its sections in two columns from 1600
  wide: what needs you on the left (Ready to download, Needs you, Running
  now) and the session, the cases and the clips on the right. The order
  down the page is the one the chapter gives, and when nothing needs you
  the right column takes the width. On a laptop or narrower nothing
  changes. The walk's "recent cases as a short table" is not built; the
  rows stay rows.
- **The document page is sized from the window.** The page picture stands
  at the window's height, its width from the document's own page
  proportions, and the words beside it at a reading measure, the pair
  centred and never over 1600 wide. It had been the width of a plain
  reading page (780 pixels), which on a desk monitor left the right third
  of the screen empty and the words at thirty characters a line.

## v1.112.0, 2026-10-03

```
Models: unchanged
Database: unchanged
```

**The last three placements from the walk.** Stylesheet only.

- **The incident page's Find box stays inside its panel.** The work
  panel's tab bar held the tabs and the box on one line that never
  wrapped, so the box ran past the panel's edge (by 14 pixels on a desk
  monitor, almost wholly on a laptop). The bar wraps and the box gives
  way.
- **Upload on a phone.** The drop zone is shorter, and a step's Next or
  start button stays in view at the foot of the screen while the step is
  taller than it, instead of waiting below the fold.
- **The chat docks on a wide window.** With Ask Gideon open on a case, an
  incident or a recording, the page beside it keeps its room on a window
  1280 wide or more, so the tabs stay usable with the chat open; on a
  narrower window it is the sheet it was.

## v1.111.0, 2026-10-03

```
Models: unchanged
Database: unchanged
```

**Four small placements from the walk.**

- **Report a problem is in the rail**, at its foot under Help, on every
  page; it had been a link at the foot of each page, where it met the Ask
  Gideon button on case pages, and a second link in the incident page's
  work panel. On a narrow screen it is one more chip in the rail's row.
- **The Cases list filters as you type.** The Filter button is gone; the
  rows narrow to the names that hold what is typed, and Enter still asks
  the server for an address that can be shared.
- **A recording's name is a door.** On a case's Recordings and on My
  recordings the name opens the recording, as the row's Open button does;
  a press elsewhere on the row still folds its details open.
- **The speakers line reads as parts.** On the recording page the tools
  (Manage speakers, hide, fold) stand apart from the count by a rule,
  where the line had read as one run-on sentence.

## v1.110.0, 2026-10-03

```
Models: unchanged
Database: unchanged
```

**The Users page's row is two actions and More.** The walk's item 16:
each person's row on the Panel's Users page carried six buttons, a
username box and a quota form, repeated down the page. The row now shows
Block (or Unblock) and Reassign with its username box, and a More control
that opens the rest under the row: Open their Workspace, Activity, Access
to their material, the admin flag, End sessions and Delete data. The
quota is set in the Quota column itself, the figure with Set beside it. A
Local admin's password, email and Delete forms stay under the row.
Nothing changes in what any action does or in its name; the Admin guide
says where each one sits.

**The list tables' header lines up with the columns again.** Since
v1.106.0 the name of the class that turns a list table into cards under
700 wide had also matched an older rule for another kind of card, which
laid the whole table out as a grid above 700: the column names in the
header sat to the left of the cells they named. The class is renamed, the
tables are tables again, and the header shares their columns. Found by
the maintainer.

Also in this release, for the people who build the app: **a local run
for a walk of the pages** (`docs/local-walk.md`). `manage.py seed_demo`
fills an empty database with a fictional office so every page can be
looked at on a workstation at every screen size before a push; it
refuses a database with anybody in it, and nothing in it is anybody's.

## v1.109.0, 2026-10-03

```
Models: unchanged
Database: unchanged
```

**The case page's actions in one place.** The walk's item 10: the case's
actions were scattered (Download all transcripts, Rename and Delete in a
row under the facts; Share in the Shared with block). The side column is
now the facts, then one row of the case's actions (Rename, Share,
Download all transcripts, and Keep while the case is in its last days),
then Shared with, and Delete case alone at the foot of the column, in
red. Transfer stays with the people the case is shared with. Add
recordings stays in the head as the page's main action.

The document row keeps Open, Comparison to Word, Remove and the Re-link
choices on the row, as Phase 8 chapter 4 says ("a plain choice on the
row, no pop-up"); the walk's "..." menu for it is not built.

## v1.108.0, 2026-10-02

```
Models: unchanged
Database: unchanged
```

**The recording page's head on two lines.** The walk's item 12: at 1366
wide one line held eleven controls (back, the case, the title, three
pills, the find box, New clip, Export and More). The head is now the title
line (back, the case, the title at the one title size, its pills) over the
action line (find at the left, then New clip, Export and More at the
right). Under 1200 wide Export shrinks to its icon. Nothing moves in what
the controls do.

Also: the reading pages' cap is written as 1400 pixels; the app's root
font size is 15 pixels, so the 87.5rem of v1.107.1 had been 1313.

## v1.107.1, 2026-10-02

```
Models: unchanged
Database: unchanged
```

**Four slips seen on the server at v1.107.0.** Stylesheet and one template.

- **A case's Recordings table no longer crushes the name.** On a case with
  the nine-column table the name was one letter a line at 768 and 1366
  wide, because the rule that lets a file name break anywhere also let the
  column shrink to a single letter. The name column keeps a floor.
- **The Speakers page's words on a phone** take their own line under the
  time and the name, as v1.107.0 said; its rule had named the wrong part.
- **The reading pages' cap is 1400** on every width: an older rule had kept
  the lists at 1600 from 1280 wide and won over the new one.
- **Recorded here** says "nothing here" with the one empty-state pattern,
  with Record now as its action.

## v1.107.0, 2026-10-02

```
Models: unchanged
Database: unchanged
```

**The look, written down once and applied everywhere.** The walk of 2
October found no wrong style but an unfinished system: each page had been
styled on its own day, so titles came in three sizes, there were 26 kinds
of button on one page, ten primary buttons on another and three ways to say
"nothing here". The system is now one page, `docs/the-look.md`, and the
stylesheet's head repeats it in six lines; every page keeps to it.

- **Type.** Five sizes: 22 for a page's title, 17 for a heading, 15 for
  the text, 13 for secondary words, 11 uppercase for labels. The larger
  centred titles of Upload files and New recording, and the stray sizes in
  between, are gone.
- **Buttons.** Four kinds (secondary, primary, ghost, danger) at two sizes
  (regular and small); the player bar's Play is the one taller button.
  **One primary a page**: the Cases list's ten blue Open buttons, the
  Status page's three test buttons, the rows' Download and Open buttons on
  the case, Clips and My recordings pages are secondary now; a filter in
  force (Expiring, Owner deactivated, the Users and Reports filters) is lit
  as a pressed button rather than as a primary.
- **One head on every page.** An eyebrow for where you are (Cases over a
  case, Home over Upload files, Panel over every Panel page), the title at
  one size, the page's main action at the right on the same line: New case
  on Cases, Add recordings on a case, Download all on Clips, Empty recycle
  bin on the bin. On a phone the action drops under the title.
- **Cards.** One radius for everything that holds content.
- **Nothing here.** One pattern, the icon card with the one action that
  fills the place, on Home's sections and My recordings too.
- **Space.** The reading pages are capped at 1400 pixels instead of 1120,
  so a desk monitor shows a wider list rather than a wider margin.
- **The Speakers page on a phone** (folded in from the v1.106.2 check):
  the words take their own line under the time and the name instead of one
  word a line, and the player is no longer capped, so the lanes are not
  clipped under the wrapped transport.

Stylesheet, fourteen templates and a page of documentation; no script, no
migration, no engine calls.

## v1.106.2, 2026-10-02

```
Models: unchanged
Database: unchanged
```

**The Speakers page in one column no longer grows sideways.** v1.106.1's
scrolling page had told the page itself not to shrink, and the page sits in
a row, so it grew to its content's width (2173 pixels at 768 wide, with a
sideways scrollbar). Only the desk, which sits in a column, is told not to
shrink. Stylesheet only; seen on the server at v1.106.1.

## v1.106.1, 2026-10-02

```
Models: unchanged
Database: unchanged
```

**Three slips in the walk's fixes, seen on the server.** Stylesheet only.

- **The Panel's current chip has its label back.** Under 900 wide the
  current page's chip showed as an empty outlined pill: the chip's surface
  background was painted after the rail's rule had set the current item's
  text to the accent's ink, dark on dark. The current chip is now filled
  with the accent, like the rail's current item.
- **No trailing dot on a card.** On the card lists under 700 wide the
  " · " between facts also followed the last fact. A fact now gets a
  separator only when another fact follows it.
- **The Speakers page in one column scrolls.** Under 900 wide the page was
  fitted to the window, and the cards' share, the player's share and the
  head left the transcript 86 pixels on a tablet and nothing on a phone.
  The page now scrolls as a whole, with the cards and the player at their
  caps and the transcript at its full length under them.

## v1.106.0, 2026-10-02

```
Models: unchanged
Database: unchanged
```

**The five layouts the walk found broken.** The app was walked at six
screen shapes, from a phone to a desk monitor, in light and dark. These
are the breaks; the rest of the walk's findings wait for the maintainer's
pick.

- **The transcript takes the height.** On a laptop (1366 by 768, or a
  smaller window, or 125% zoom) the recording page showed no transcript
  lines at all: the case's other recordings under it kept their full
  height. That list now folds to one strip with **Fold** and **Show**,
  folded by itself on a short or narrow window, and the browser remembers
  your choice. The transcript gets everything that is left.
- **The Panel's menu on a narrow screen** is a row of chips that scrolls
  sideways, and the page takes the whole width; it had scattered into a
  half-empty column.
- **The Speakers page at a laptop width** uses the band layout (cards
  beside the player, the transcript at full width under them); the
  three-column layout, which left the reading pane one word a line at
  1366, starts at 1500. Under 900 it is one column.
- **Lists are cards on a phone.** The Cases page, a case's Recordings,
  Incidents and Documents, and the Recordings and Clips pages: under 700
  wide each row is a card with the name on its own line, instead of a
  table that wrapped names letter by letter. The case page's tabs scroll
  sideways instead of running off the edge.
- **The sign-in card fits a phone.**

## v1.105.0, 2026-10-02

```
Models: unchanged
Database: migrates (0072: the second reading, the voice, and a name's basis)
```

**Suggest names no longer names the one who said it.** On the office's
copy three name suggestions in nine were for the speaker who said "Hey
..." to someone else. The app had found the evidence and ignored which
way it pointed. A name is now kept only when the speaker says it of
themselves, or a different speaker calls someone by it; a name a speaker
calls someone else by is the other person's, whatever the assistant
says. "Hey Tony" with no comma counts as addressing someone. The
suggestion says which it rests on ("who says so themselves", "called
that by another speaker") and shows the app's own evidence line; with
three or more speakers a name someone was called by is offered as less
sure. The Speaker suggestions template is re-shipped saying the same.

**The Speaker check reads its proposals a second time.** Research and the
office's own experience agree that an assistant correcting speakers by
the words alone moves lines to whoever reads more plausibly. Every
proposal is now read twice more before anyone sees it, blind: the line's
label hidden, the first answer not given. Moves both readings agree on
are listed as before. The rest are **set aside** under a fold, each with
its reason, still yours to accept or dismiss one at a time; Accept all
takes only the backed ones. Nothing is thrown away. A line of three
words or fewer is always set aside: words cannot settle it.

**The voice has a say.** The app already keeps, for every word, which
voice the voice step heard. A move to a speaker the voice itself heard
inside the line is marked "the voice heard both". A move off a long line
the voice gave firmly to one speaker is marked "the voice was firm" and
set aside. No change to the transcription service.

**A measure, from your own decisions.** Under the corrections, "Decided
so far" counts what has been accepted among the backed and among the set
aside. On recordings judged by ear, those counts say whether the check
is right and whether the second reading sets aside the right ones.

The second reading adds two short calls for every twenty proposals. Its
wording has not been tried against the office's engine before shipping,
at the maintainer's word; the first runs on the server are the test.
The research behind it is in `docs/research/speaker-attribution.md`.

## v1.104.0, 2026-10-01

```
Models: unchanged
Database: migrates (0071: what the check did to a comparison)
```

**The comparison checks its own findings against the record.** The
assistant that writes a finding does not police it: on the office's copy
it marked "the accused was the driver" as agreed on the strength of an
officer's "I'm assuming he's the driver", labelled as a person's words;
it marked differences where the record only lacked the thing; and it kept
a difference on a car's colour whatever the wording told it. Each Agrees
and Differs row is now read again by a short call that sees only the
claim, the mark, the reason, and the record's own lines within fifteen
seconds of every moment the row cites. It answers three things: whether
those lines show the claim, show otherwise or lack it; whether the row
rests on the picture, a civilian's words or an officer's; and whether the
claim and the record part only over a colour, a make, a size, a count,
a spelling or the wording.

The check is read twice, and the app acts only where the two readings
agree, as the clock's read does:

- a difference that rests on spelling or wording alone, or on a colour, a
  make, a size or a count from the picture alone, is dropped (a number a
  person says is a fact: three orders against one stays a difference);
- a difference whose lines only lack the thing becomes Not on camera;
- an agreement whose lines lack the thing, or hold it only in an officer's
  words, becomes Not on camera, the why saying which.

Where the readings differ, or a check cannot be read, the row stands as
written. The comparison's foot says what was done: "6 findings checked
against the record's lines, 4 moved to not on camera, 1 dropped; 1 left as
written where the two checks differed". It adds two short calls to a
comparison, about twelve seconds each on the office's engine. Tried from
the engine worker before it was built, on two reports, twice each: its
verdicts matched a by-hand reading of every row. The check's wording is
fixed, not an office template, since the app acts on its answers.

## v1.103.1, 2026-10-01

```
Models: unchanged
Database: unchanged
```

**The comparison's breadth restored, and the omissions pass repaired.** On
a second incident on the office's copy, v1.103.0 came back with four
differences and nothing else, where the same report had given agreements,
claims not on camera and sixteen omissions the week before. Two causes,
both from the last two releases:

- **The pass for what the report leaves out could not be read.** It shared
  the findings' answer format, and v1.103.0 added fields to it that an
  omission does not have. The pass now answers in a short format of its
  own (the event, its time, one sentence), an item with no mark is an
  omission, nothing narrows an omission by what it turns on, and an
  answer that cannot be read is logged with its size and first characters
  so the next one can be diagnosed.
- **The engine had stopped writing anything but differences.** The
  v1.102.0 wording told it to leave a finding out when in doubt and that
  a finding with no line of the record was not one, which is every claim
  not on camera. Those sentences are gone. The narrowing (colour, size,
  make, count, wording) now applies to differences alone, in the template
  and in the app: every claim of fact the record does not show is Not on
  camera again, and an agreement is kept whatever it turns on.

Tried before shipping, from the engine worker and saving nothing, against
two reports with the old wording beside the new: breadth is back on both
(on the larger, 5 agree, 1 differs, 15 not on camera, 15 not in the
report; the wording of v1.101 gave 7, 2, 12 and 15 the same hour), and
the difference on a car's make was dropped by the app. The Comparison
template is re-shipped; an office that edited or pasted its own copy
presses Reset on the Templates page to take it.

## v1.103.0, 2026-09-30

```
Models: unchanged
Database: unchanged
```

**The comparison's rules are enforced by the app, not left to the
engine.** Two runs of v1.102.0 on the same report on the office's copy
showed the re-shipped wording bringing the trivia down but not holding
from run to run: a difference on the colour and make of a car came back,
and "differs" was still marked where the record simply showed nothing.
Each finding the engine writes now says two more things, which the app
acts on as it already does on the basis:

- **`shown`**: whether the record shows or says something else in the
  claim's place, or nothing. A difference on nothing is kept as Not on
  camera, with the why saying "Nothing on the record shows otherwise".
- **`kind`**: what the finding turns on (who, words, act, order, time,
  place, thing, force, injury, rights, colour, size, make, count or
  wording). A finding that turns on colour, size, make, count or wording
  alone is dropped and counted; the comparison's foot says so ("2 findings
  dropped: on colour alone 1, on wording alone 1").

One difference per paragraph and moment: a second Differs on the same
paragraph at the same second is the same finding told twice and is
dropped as such. The Comparison template is re-shipped with the sentence
the maintainer had pasted (absence is never a difference), so Reset and
an edited copy say the same. Nothing names any incident, report or
office: the rules are about the shape of a finding.

## v1.102.0, 2026-09-30

```
Models: unchanged
Database: unchanged
```

**The comparison keeps to what could matter.** On the office's copy the
comparison had been filling rows with trivia: a house the report called
white that the camera showed as beige, and the like. The Comparison
template is re-shipped (an unedited copy takes the new wording at the
upgrade; an edited one is told on the Templates page): a finding is
worth a row only when it could matter to the case, such as who said what
and to whom, what was done, in what order and when, where a person or a
thing was, what was found, force, an injury, rights, consent, a command,
a refusal or a denial. A colour or a shade, a make or a model, a size, a
distance, a height, an age or a count judged by eye, a name spelt another
way, wording that says the same thing, the order of two things when
nothing turns on it, a scene described as anyone would, and a slip of the
machine transcript are not findings, even where the record differs. The
picture is a vision model's description, so on its colours, makes and
counts alone the record never differs from the report. Every why has to
rest on a line of the record a reader can check, and in doubt the
assistant is told to leave a finding out. The four marks, the page order
and the pass for what the report leaves out are unchanged.

**The clock's own camera, read again, corrects the clock.** On the office's
server the camera that had set the incident's clock from an unchecked
reading was read again, checked and with its date read right, and the
clock kept the old date and stayed "unchecked". When the camera that set
the clock is read again, the clock takes its new reading, date and all;
when the time moved, the cameras placed by their clocks or their files
move with it, and a place set by hand or by the sound stands. A reading
on any other camera still leaves the clock alone.

## v1.101.1, 2026-09-30

```
Models: unchanged
Database: migrates (0070: whether the incident's clock was checked)
```

**Small video read at full size.** Four cameras at 640 by 480 came back
with their clocks misread after v1.101.0, though the frames were right:
the engine misreads burned digits at that size and reads them right
scaled up to 720. A stamp's frame is now scaled up for a small video;
nothing else is.

**An unchecked clock sets the incident's clock.** With no checked reading
among the cameras, every camera read once used to start at the beginning
of the incident together. The first unchecked reading now sets the clock,
the others place by theirs, and the incident's date line says "clock
read once, unchecked".

**Read the clock again places the camera.** When the read lands the
camera is placed from it, where its place was the clock's or a guess (a
place set by hand or by the sound stands), and the page says what was
read: "clock read 2025-05-08 11:16:08, checked; from its clock, checked".

## v1.101.0, 2026-09-30

```
Models: unchanged
Database: unchanged
```

**A camera's clock is read with more patience.** On the office's server,
four cameras of one incident came back with three clocks unread, though
every frame was legible. The reads had run in the minute all four videos
were being processed; the engine misread a digit in a second frame, and
the app took the disagreement to mean the picture had no clock and threw
the time away, for good. Three changes:

- The first frame is tried two seconds in, then thirty, then sixty,
  until one shows a time. A clock blurred as the camera starts is clear a
  minute on.
- When the second frame does not agree with the first, a third frame a
  minute later settles it. Two readings that agree are the clock. When
  none agree, the first time is kept as "read once" rather than lost.
- **Read the clock again**, beside a camera's other controls on the
  Cameras tab and the Sync sheet, has the assistant read the frames
  afresh. Until now the only way was to process the recording again.

The picture is read as before. Reading the top band of the frame
enlarged was tried on the server and read no better.

## v1.100.1, 2026-09-30

```
Models: unchanged
Database: unchanged
```

**A transcript read whole gets the time its windows had.** The Speaker
check's time limit is per call. Read whole, one call does the work of
every window it replaced but had only one window's time, and on the
office's server a busy engine timed the whole read out where three
windows would each have had their own limit. The whole read is now given
the limit times the number of windows it replaced. The sketch's call keeps
the single limit.

## v1.100.0, 2026-09-30

```
Models: unchanged
Database: migrates (0069: the Speaker check's sketch kept on the run)
```

**The Speaker check reads the whole conversation first.** The check used
to cut a transcript into stretches of about ten minutes and judge each on
its own, told only the speaker names and the stretch's lines, so a
stretch at minute twenty did not know who had been asking the questions
all along. It now reads the whole transcript once and writes a **sketch**
of who is who: for each speaker, who they seem to be from the words alone
(the officer asking the questions, the driver, a passenger), how they take
part, and what tells them apart. Every stretch is then judged with the
sketch in view, and a transcript that fits the engine is checked in one
piece; the stretch setting applies only when it does not.

The Speakers page shows the sketch under the check's line, folded, as
**Who is who, as the check read it**, and says it is the assistant's
reading of the words and not a finding. The check's line says whether the
transcript was read whole or in how many stretches. A sketch the engine
cannot write does not stop the check.

One more engine call per check, about the size of one stretch. A short
recording ends up with fewer calls than before.

Whether it finds more of the wrong lines is to be measured against the
recording checked by ear on 24 September before it is called better.

## v1.99.2, 2026-09-29

```
Models: unchanged
Database: unchanged
```

**A note saved from the Preview shows that it was saved.** After Save the
note box stayed open with the words still in it, and the only sign was a
line of small text under the buttons, so it was hard to tell that anything
had happened. Now the button reads "Saving..." while it saves; once saved
the box closes, the note is lit for a moment where it now sits among the
lines under the picture, and one line says so where the box was: "Noted
at 0:03:30, and an event on the incident's chronology." The line goes
after a few seconds. To change the note, press edit note on its row.

A save that fails keeps the box open with the words you typed and says
why. A note on a line used to lose what was typed when its save failed;
it keeps it now.

## v1.99.1, 2026-09-29

```
Models: unchanged
Database: unchanged
```

**A note where nothing was said has a row of its own.** On the
recording's page the note was drawn under the words of the line before
it, so it read as that line's note. It now sits in a row of its own in the
transcript's columns: its time under the times, "Note" and the writer
where a speaker's name goes, the words where words go, and edit and remove
where a row's buttons go.

**"nothing was said here" is gone.** The note's own words are enough. The
mark is no longer shown on the recording's page, in the Preview, on the
Notes tab, on a Search hit, on the event card or in an export with notes,
and the Preview's note box reads simply "A note at 0:03:30." The line in
the Preview that says how long nothing is said stays: it explains a jump
in the times.

**Edit and remove beside a note on a line.** Removing a line's note meant
pressing it, clearing the box, pressing Save and then confirming, and
nothing on the page said so. A note on a line now has edit and remove
beside it when you point at the line. Remove asks once.

**"and 4 more" shows the rest where you are.** Under the video, the list
of the case's recordings stops at eight, and "and 4 more" left the
recording for the case's page. It now shows the rest in the list, "show
fewer" folds them again, and the list opens unfolded when the recording
you are on is one of them.

## v1.99.0, 2026-09-29

```
Models: unchanged
Database: migrates (0068: a note kept at a moment)
```

**A note where nothing was said lands where it was meant.** A note
written from the Preview on something the camera showed in a silence used
to be put on the nearest line, which could be a minute or more from the
moment, and the box called that line "the line being spoken". On the
office's server a note on something seen at 3:30 landed on a line at 4:04.

A note now goes on the line being spoken at the moment, and where nothing
is being said it is **kept at the moment itself**. It is still a note, and
the app picks where it sits. The Preview says which before you save, and a
silence of half a minute or more is said among its lines ("Nothing is said
for 1 minute 47 seconds"), so a jump in the times is no surprise.

A note kept at a moment shows wherever notes show: on the recording's
page between the lines at its own time, in its own colour and marked
"nothing was said here", with edit and remove; on the Notes tab, marked
"at a moment"; in Download notes and the exports with notes, at its time;
in Search and Find; and, on a synced camera, as an event on the
chronology at the exact moment, changed and removed from there as any
note is.

It is never a line of the transcript: a plain export, the captions and
what the assistant reads as the transcript do not carry it. It belongs to
the recording, so Process again leaves it where it is.

A note already put on the wrong line by v1.98.0 stays where it is: remove
it on the recording's page and write it again from the Preview.

## v1.98.0, 2026-09-29

```
Models: unchanged
Database: unchanged
```

**A citation plays without leaving the chat.** On the case page, pressing
a citation in one of the chat's answers used to open the recording's page
and leave the chat behind. It now opens the **Preview** over the page, at
the bottom right, and the chat stays where it was. The moment plays from
ten seconds before; under the picture the transcript moves with it, the
line being spoken lit and the cited line marked; and where the citation is
of something that was seen, the description of the picture sits in its
place among the lines. Press another citation and the same Preview goes
there. Drag it by its head; Close or Escape puts it away.

**A note from the Preview.** Note writes a note on the cited line, and the
small note beside any line writes one on that line. It is the line's own
note, written the way the recording's page writes it, so on a synced
camera it is still an event on the incident's chronology, and the Preview
says so when it is saved. A note on something only seen goes on the line
being spoken at that moment, and the box says which.

**A search hit plays in it too.** On the case page's Search, a hit on a
line or on something seen has a small play button that opens the same
Preview, so a list of hits can be worked through without leaving it.

Leaving the chat was a fault: the small player under the answer, built in
v1.67.0, was never handed the recording by the case chat's page. The
Preview takes its place. On the recording's own page a citation still
plays the page's player, and on the incident page every camera.

Nothing of what was looked at is written to the audit log; a note leaves
the row it always did, without its words.

## v1.97.0, 2026-09-28

```
Models: unchanged
Database: migrates (0067: the trigram extension, for near spellings)
```

**Find and Search read what the cameras showed.** Search on the case
page, Find on the incident page and Find in transcript on a recording's
page now also look through the descriptions of the picture that the vision
model wrote through each enriched recording. A thing that was never said
and was seen is found: each hit is marked **Seen**, carries its time, and
plays from there. On the case page Seen is a kind of its own beside Words.

**Close matches, after the exact hits.** A plain word also finds its other
forms (pill and pills, search and searched) and, for a word of four letters
or more, a near spelling (dredlocks finds dreadlocks). Only forms that are
written somewhere in what is searched are looked for. Close matches are
marked **close**, come after the exact hits, and the page names the forms
it also looked for, with the form lit on the line, so every hit explains
itself. Every word typed must still be on the line; a phrase in quotes
stays exact; there is no score.

How strict to be was measured on the office's own lines before the build
(`docs/research/close-matches.md`): the setting used added nothing wrong,
a looser one brought "pillow" for "pill", and matching by sound brought
dozens of wrong lines, so it is left out. A close match goes by the
letters, not the meaning or the sound: "write" does not find "right". To
look for a thing by what it means, use Look for on Proposed events
(v1.96.0).

The database gains the `pg_trgm` extension, which ships in its image. No
index is added; a search of every line took under fifty milliseconds.
Search terms are, as before, never written to the audit log.

## v1.96.0, 2026-09-28

```
Models: unchanged
Database: migrates (0066: the Look for run kept on the incident)
```

**Look for brings back only what was looked for.** On an incident's
Proposed events, typing in the Look for box ("a pill bottle", "dreadlocks")
turns the button into **Look for it**, and that run proposes only the
moments that bear on what was typed: in what was said or what the picture
showed, and under other words for the same thing, a few from each stretch
at most. Until now a run with Look for filled in proposed everything it
normally would, with the thing looked for somewhere among it. The proposals
already waiting stay where they are, each one the run adds is marked
**Looked for**, and the line by the button says "Looked on 12 cameras at
14:02: 4 proposed" or "Nothing found on what you looked for". The run looks
once at each stretch, so it takes about half the engine time of a full run,
and it has its own time expectation. The words typed are, as before, never
kept past the run and never logged. A Look for run is the assistant's
judgement and not a search: it finds what the record wrote down, and a word
the office wants found every time is still a watch phrase.

A Look for run does not count as a reading of a camera: "Not yet read"
goes by the last full run.

**Dismiss all.** The Proposed events layer has **Dismiss all** beside
Accept all. It asks once, and says that a dismissed moment is not offered
again by a later run. One audit row, Events dismissed, records how many.

## v1.95.1, 2026-09-28

```
Models: unchanged
Database: unchanged
```

**A press on the clip track lands where it was pressed.** On an incident,
a press on the clip track played from a moment ahead of where the press sat
over the lanes below, most at the left of the strip and not at all at its
right edge, and a clip dragged there started and ended ahead the same way.
The clip track's row kept a narrower names column than the ruler and the
lanes, so the track began further left and ran wider than they did. The
three now take their columns from one rule.

## v1.95.0, 2026-09-26

```
Models: unchanged
Database: migrates (0065: the expectation kept on each written output)
```

**A time expectation under everything the assistant writes.** The memo,
proposed events, the comparison, a summary, a dictation's memo and the
three chats now say, while they are written, the step the run is on, how
long that output usually takes on the office's own engine, and how long it
has been, ticking on the page: "Drawing the facts sheet (1 of 2). Usually
about 4 minutes · 1:12 so far", and "Waiting for the engine. Usually about
4 minutes once it starts" while the run is in the line. The figure is the
office's own: every run has always left an audit row with how long it
took, and from this release the row also carries how much the run was
given, so the next ask reads the office's last twenty runs of that output
and scales their pace to this incident or recording. Until three runs
exist the figure is a plain guess, worded "roughly". Past the figure the
page says the run is working normally and why a large one can take longer,
and, where the person may leave, that the output will be there when it
lands. Nothing is stopped and nothing is a countdown. The three chats'
fixed guesses ("usually 5 to 20 seconds", "about a minute") give way to the
measured words once the office has history.

The memo's steps name the pass: "Drawing the facts sheet (1 of 2)",
"Writing the memo (2 of 2)", and "Writing the memo from the sheet" on a
rewrite.

## v1.94.1, 2026-09-26

```
Models: unchanged
Database: unchanged
```

The two prose items left from the review of the memo written on the
twelve-camera incident, which did not depend on the size of that incident.

**The account is told, not listed.** The Incident memo template's What
happened part now tells the writer that the timeline is its notes, not
its sentences: fold several entries into one sentence, leave out the
entries that do not move the story, let a paragraph run from cause to
effect, and give a time only where a sentence quotes the record or where
the attorney would go to the footage, so most sentences carry none. The
template is re-shipped; an office's unedited copy follows it at the
upgrade, and an edited copy is left alone and marked as behind on the
Templates page.

**The facts sheet's schema puts the timeline last**, as its format has
said since v1.91.1. The engine fills a structured answer in the schema's
order, whatever the format says, so a sheet cut at its cap lost the
rights, the searches, the statements, the gaps and the outcome while the
timeline ran on; now it loses the end of the timeline and no list.

## v1.94.0, 2026-09-26

```
Models: unchanged
Database: migrates (0064: a Job's kind)
```

The WhisperX service moves to 0.4.0, so `./transcribe upgrade` rebuilds or
pulls its image; the models are the same.

**One set of speakers across a live recording.** A recording made on the
Record page is transcribed five minutes at a time while it records, and
each stretch is diarized on its own. The labels were matched across the
stretches by voice prints that only the pyannote diarizer returns; under
Nemotron, the default, every stretch numbered its own speakers, and a
nine-minute meeting of two people came back as four. Now, at Stop, once
the transcript is on the page, one diarize-only pass over the whole
recording runs on the fast lane and says who spoke when across all of it.
Each line takes the speaker of the turn that covers most of it, numbered in
the order people first spoke; a line somebody has already renamed keeps
its name, and the taps name the speakers again. The words are not touched.
The page says "The speakers are being matched over the whole recording"
above the transcript and changes the labels in place when the pass lands,
in under a minute for an hour's meeting; the Details say the speakers were
matched over the whole recording, or that the pass failed and the labels
are per stretch. Under pyannote nothing changes.

**The service's contract** gains the `diarize` task, which loads no model
and returns the `turns` under `speakers` with no segments (service 0.4.0).

## v1.93.1, 2026-09-26

```
Models: unchanged
Database: unchanged
```

From the walk of the never-walked areas at v1.93.0 on the server: a batch
from files, the comparison on a real report, a Live recording on the fast
lane, the Panel as another person, and the install script on a bare machine.

**Pages are never kept by a browser.** Every page and answer is sent with
`Cache-Control: private, no-store`, as the recordings themselves have been.
The pages carried no Cache-Control at all, so a browser could show Home with
a batch that Done with these had already removed, and could keep a case page
on the disk of whatever machine opened it. The office logo and a document's
page pictures keep their own short-lived headers.

**Small words.** The batch page's opening line no longer ends a sentence
with the time's own full stop ("Started 2:12 p.m.."), and the estimate under
it spells the hour the way the rest of the app does ("2:13 p.m.", not "pm").
A line the model heard nothing on is left out of the plain text and Word
transcripts. A signed-in person who is not an Admin and opens a Panel
address lands on Home with "That page is for Admins" rather than a silent
trip through the sign-in page. The install script's prerequisite failures
name the guide's step that puts each right (Step 0 for Docker and its
Compose plugin, Step 1 for the transcribe account), and the guide's "When it
fails" table has a row for each.

Not in this release, pending the maintainer's own try of two clicks: the
confirm dialogs (Done with these, Remove this event), which the walk could
not make take through the browser tool.

## v1.93.0, 2026-09-26

```
Models: unchanged
Database: unchanged
```

The guides brought current, from a walk of the documentation and the app
at v1.92.1.

**One bug.** The Status page's VRAM row, on the service and on the fast
lane, had been blank since the service began reporting its memory in
gigabytes; it reads again, and says "nothing loaded" while no model is.
The two workers' "last ran" rows printed the database's UTC hour; they
print the office's own time now, with the day when it is not today.

**Twelve stale passages** in the user guide, the admin guide and the
glossary, from a week that changed the pages faster than the words: the
Clips place and its heading; Home as the way back; the rail's Record now
inside a case; "? Guide beside"; the body
camera summary as the investigator's memo; the comparison's basis rule
and omissions cap; the Panel's rail groups; Marking on exports; the
memo's two passes, its facts sheet cap and template; Omissions at most;
the twelve prompt templates.

**Four small things on the pages.** A recording type a template carries
that is not in the office's list reads "not in your Recording types
list" rather than "no longer listed"; the Users page's Reassign box says
"username"; the Upload page's first type option reads "No recording
type"; the memo's time limit says it applies to each of the memo's
calls.

## v1.92.2, 2026-09-26

```
Models: unchanged
Database: unchanged
```

**The install guide's host figures corrected.** v1.92.0 said the office ran
the app on a server of 8 cores and 64 GB; that was never checked and was
wrong. The guide now states the app's own estimate of what serves it (about
4 cores and 16 GB without a card, about 4 GB more with the diarizer), says
it is an estimate, and says nothing about the writing office's server,
which is a much larger shared machine and no guide to the least that works.

## v1.92.1, 2026-09-26

```
Models: unchanged
Database: unchanged
```

From the first look at v1.92.0 on the office's server. **The card's memory
reads to the nearest gigabyte**: a 96 GB card reports 97,887 MiB and had
read as 95; the upgrade now re-reads the card's memory every time, so a
replaced card reaches the Installation page too. **A narrow segment of the
card's bar carries no label** of its own; the legend under the bar names it.
**The install notes a driver older than 570**, the floor the transcription
stack needs, beside the driver check it already made.

## v1.92.0, 2026-09-26

```
Models: unchanged
Database: unchanged
```

From the maintainer's walk of the install as a newcomer at another office:
what to buy, what a card opens, and how to get from one install to the
next.

**The ladder.** One table, keyed on the graphics card's memory, says what
a server has and what that opens: no card (cases and documents; uploads
wait), 16 GB (short recordings), 24 GB (recordings to about two hours),
32 GB (the measured speed), 44 GB (the AI assistant on the Local engine,
or an engine on the LAN with no card at all), the fast lane 8 GB more,
96 GB the measured setup. It opens the README ("What to buy") and the
install guide, drawn as a picture; `./transcribe install` prints it with
this server's row marked before its first question, and
`./transcribe pieces` prints the row. The guide now states memory, cores
and disk for the host, and the sizes of what is fetched.

**Step 0 prepares Ubuntu.** Docker with the Compose plugin, the NVIDIA
driver and the container toolkit with CDI, each with the makers' own
commands and the check after it; `./transcribe install` now checks the
CDI list beside the driver, so a missing toolkit is found at the
questions and not at the self-test.

**The install does the rest itself.** After its questions it asks "Do
the rest now?" and runs the images, the card's self-test, the models,
the start, the Local admin and the checks, stopping at the first failure
with the line that says what to do; `./transcribe bring-up` runs the
same later, and is safe to run again from where it stopped.

**Fewer things to get wrong at the questions.** One card is taken by
Enter and several by their number in the list; the engine is asked in
every install, since a shared engine on the LAN needs no card; the fast
lane question says whether the card has the room; every fixed answer
takes its first letter and asks again on no match.

**What the card opens, in the app.** The Installation page draws the
card as a bar with the transcription service, the diarizer, the Local
engine and the fast lane on it, says what the card gives and what the
next size up would open; the Status page's Pieces rows that are off say
what it would take. The install records the card's memory
(`CARD_MEMORY_GB`), and the upgrade records it once for an install from
before.

**A bigger card is noticed.** `./transcribe check` says when the card has
room for a larger batch size than it is set to, and
`./transcribe add transcription` run again refits it. The guide's "Add a
piece later" lists every upgrade path with its one command, and the
research note lists example cards for each row of the ladder, expected
until an office reports.

## v1.91.1, 2026-09-26

```
Models: unchanged
Database: unchanged
```

From the first two-pass memo on the office's copy: every part written, the
questions before rights listed one by one, the points for counsel tied to
the record. Three things fixed. **The facts sheet was cut at its cap** with
four lists unwritten: the cap ships at 12,000 tokens and the sheet puts its
timeline last, so a cut costs the timeline's end, which the app reports,
and never a whole list. **The machine's speaker labels reached the memo**
through the sheet ("Speaker 4 asked"): the app now scrubs them out of the
sheet as "a voice on <camera>", quotes untouched, and the sheet lists an
officer only when he did something. **A continued memo had joined two words
at the seam** ("Aldridgeanswered"): a cut memo is trimmed back to its last
whole sentence and the model begins with the sentence that was cut.

## v1.91.0, 2026-09-26

```
Models: unchanged
Database: migrates (0063: the memo's facts sheet)
```

**The incident memo is written in two passes** (ADR 0016). On the office's
copy the engine's model wrote the memo by copying the record's lines,
speaker labels and all, however the wording was tuned. Now the assistant
first draws a **Facts sheet** from the record and the chronology, as data:
the people who matter, the moments in order from the first camera to the
conclusion, the rights advisements, the questions before rights, the
searches and force, the statements that matter, the gaps, the outcome. The
app checks it (every time on the record, every quote looked for word for
word, the timeline reaching the end) and marks what it finds. Then the memo
is written from the sheet alone, so it tells the story instead of copying
lines. The sheet sits under a fold below the memo with its times as
citations, prints in Memo to Word before the chronology, and **Rewrite from
the sheet** writes the memo again without reading the cameras. The Memo
facts sheet template joins the Templates page; the Facts sheet answer cap
(8,000 tokens) joins the Incidents page.

**The comparison's omissions cap is a setting**: Omissions at most, 15 as
shipped, on the Documents page.

## v1.90.2, 2026-09-26

```
Models: unchanged
Database: unchanged
```

**The case chat copies the time of day instead of working it out.** Asked
when rights were read, it had added a camera's start to a line's own time
and given 21:03:52 for 20:43:52. Every record line it reads for an incident
now opens with the time of day by the cameras' clock, and the wording says
to copy it and never to compute one.

## v1.90.1, 2026-09-26

```
Models: unchanged
Database: unchanged
```

From a second reading of the outputs on the office's copy after v1.90.0: the
Word exports were right (running head, marking, page numbers, the memo's
headings) and the model's answers were not yet.

**The comparison keeps an officer's say-so out of "agrees".** The new
wording alone had not stopped the model: fifteen agreements, none differing,
"I'm assuming he's the driver" still counted as the record agreeing. Each
finding now says what it rests on (the picture, the person's words, an
officer's words, nothing), and an agreement resting on an officer's words
alone, or on nothing, is kept as not on camera, with the why saying so. The
pass for what the report leaves out asks only for what the report should
have told, fifteen at most, and skips radio talk and scene descriptions
(thirty-nine "not in the report" rows had been mostly those). The
Comparison answer cap ships at 6,000 tokens; a five-page report's one
window had been cut at 3,000.

**A memo cut at the cap goes on from where it stopped**, up to three calls
in all, stitched where the cut fell; the twelve-camera memo had stopped at
2,100 words with five parts unwritten. The template lists only the people
who matter, keeps What happened to six phases of prose, and says the
chronology's lines are notes to write from, never sentences to copy.

**The case chat answers what was asked**, the questions and their answers
rather than every line spoken, gives the part the transcripts hold and says
what is missing, and never opens with a disclaimer; the refusal sentence
the last wording offered had been quoted as a preface. Its audit row says
whether the answer was cut.

## v1.90.0, 2026-09-25

```
Models: unchanged
Database: unchanged
```

From the maintainer's walk of the assistant's outputs as a defender would
read them, on the office's copy.

**The case chat no longer refuses a question of fact.** Asked what an
officer put to the person before his rights were read, it had answered "I
can only answer from the transcripts in this case." The template now says a
question about what was said or done is answered however it is worded, and
that a refusal, kept for advice, opinion and what the transcripts lack, says
what they do hold.

**The incident memo in the investigator's voice.** The shipped template
takes the voice the office wrote for its own body camera summaries: the
working kept out, no speaker lists or transcript labels, an unnamed officer
named by the camera worn, What happened in phases with their spans of the
clock, Questioning and rights, Searches, seizures and force, Gaps and
unclear parts, and Points for counsel as questions with no cases cited. The
memo that walked a hundred and twenty-seven events one after another is
gone. The cameras part is written by the app.

**The body camera summary shipped in that voice too**, generalised from the
office's own template; an office with its own wording keeps it.

**Headings the model writes without a colon, in bold or in capitals are
headings** on the page and in Word.

**Every Word export carries a running head and page numbers**: the office's
marking (a new Appearance setting, shipped "Privileged and confidential.
Attorney work product."), the title and kind above; the case or recording,
Page X of Y and the date below. The chronology figure's spells are real
headings, so Word's navigation pane lists them.

**The incident chat gives a timeline in time order**, one moment a line with
its own unrounded time, Camera: on a line from the picture.

**The comparison no longer takes an officer's word for the record.** It had
marked "agrees" on who was driving from an officer's "I'm assuming he's the
driver", thirteen agreements to one difference. The record agrees only when
the words or the picture show the thing; an officer's say-so is not on
camera, with the say-so quoted; a denial by the person stopped is a
difference; a paragraph that leaves out what the cameras hold at that point
of the stop differs, the why saying what it leaves out; and agreement is
spent only on the claims that decide the case.

## v1.89.0, 2026-09-25

```
Models: unchanged
Database: unchanged
```

The maintainer's answers to the walk of v1.88.0, built as one release.

**The rail owns the two actions.** Upload files and Record now are in the
rail on every page; the Cases page's Upload recordings, My recordings' Upload
files and New recording, and the case head's Record are gone. Add recordings
stays on a case page, since it also moves recordings from My recordings.

**The recording type is asked where the case is chosen.** On the upload page
a type for the batch sits under the case, so the case page, the memo and the
Timeline report stop printing blanks; the options' own type box is the same
choice.

**The storage line says what it counts**, on Home and the upload page alone:
"Your recordings use 42 GB of your 50 GB, in cases and this session."

**Search matches whole words.** "car" no longer lights the middle of
"scared"; a phrase in quotes stays an exact match.

**Naming speakers starts where it pays.** The case's Speakers tab lists the
recordings with unnamed speakers longest talkers first, with their minutes
of talk, each a link straight to the recording's Speakers panel.

**The case page's sitting column reads as the Cameras tab does.** Headed One
sitting, with "n% used" and the bar; the full sentence on hover.

**Find in the guide.** A box above the contents, on the guide's page and in
the pane beside a page, lights every match and brings the first into view.

**A chevron on a case's recording rows** says a press opens the details, so a
refused upload can be found and removed.

**Smaller things.** Sizes under a gigabyte print in megabytes on the Cases
page; a case name underlines on hover; the offer's suggested incident name
carries the first camera's id beside the date; Memo to Word is a link flush
with the other exports; an empty incident chat offers two starter questions,
a Templates setting; the memo's The cameras section is written by the app
from its own record of the cameras; the Details tab says Add another report
when one is attached; the Clips page says Clips; the Panel's audit settings
page is Audit settings; a Users row's buttons wrap; the greyed speaker hint
on upload no longer names the diarizer.

## v1.88.1, 2026-09-25

```
Models: unchanged
Database: unchanged
```

From the walk of v1.88.0 in the maintainer's browser at 1,920 pixels wide.

**The incident page's work panel is beside the wall again on wide screens.**
At 1,900 pixels and wider a rule from before the drag grip gave the desk
two columns, so the grip took the work column and the chronology, memo and
cameras panel dropped under the wall, with the right third of the screen
blank. This was the "layout at 100%" the maintainer saw on 24 September.
Three columns there, as at every other width.

**An event's line wraps.** On the Chronology tab's rows and on the Timeline
view the line was set not to wrap, so a long event ran the table out to
twice the panel's width and the panel scrolled sideways. The line wraps;
the Cameras tab's table breaks a long file name the same way.

**The rail's guide link says what it is.** "? beside" reads "? Guide
beside".

## v1.88.0, 2026-09-25

```
Models: unchanged
Database: unchanged
```

**The Timeline report** (Phase 8 chapter 14). Export on the incident page
offers Timeline report (Word): the chronology as a document a person hands
over. The cover names the case, the incident, the clock, the span and the
cameras; the cameras follow in a table with the band of their spans; then
the events run down the pages in their spells, each entry with its number
in its camera's colour, its time of day and its camera, the event's line, a
still from that camera at that moment, the words heard on that camera in
the twenty seconds either side, a line beginning Camera for what the
picture showed, and the note and the why. The report prints the chronology
as it stands and decides nothing; it is made while the person waits and
each still is cut from its video, so past a limit the rest print without
one and the report says how many. Five settings on the Incidents page:
Timeline report, Stills in the report, Still height, Most stills in a
report, Words around an event. From the maintainer's ask after a timeline
was drawn by the case chat, and their answer to where: the incident page,
where the events are decided.

## v1.87.3, 2026-09-25

```
Models: unchanged
Database: unchanged
```

**The viewer no longer says a jump failed when it did not.** A citation
clicked from a chat seeks the recording and plays it at once. The viewer
watches every jump for five seconds and, finding the recording five seconds
past the point it was sent to, said "the browser gave up at once, which
means the file itself cannot be jumped about in", which was untrue: the
file was fine and playing from the right place. The watch now knows a
recording that landed and played on, and a file that has not yet arrived
over a slow link, which it now waits a minute for before saying it is still
loading. Found on the office's copy.

**The recording page loads without a script error.** The case rail's
script threw on the recording page, which carries the rail without the
viewer's frame around it, and took the rest of its work with it. Found on
the walk of 23 September and again today.

**A list never repeats one reference for several lines.** Asked for a long
timeline, the model cited one recording at 00:00:00 a hundred and ninety
times, so nearly every pill pointed at the start of the recording. The Case
chat answer format now says that every line of a list carries the
reference of the line it rests on.

## v1.87.2, 2026-09-25

```
Models: unchanged
Database: unchanged
```

**A timeline line from the picture begins with Camera:.** After v1.87.1 the
case chat's timeline carried what the cameras showed, but folded it into
the same shape as what was said, so a reader could not tell a description
from a spoken fact. The record rules now ask that, in a timeline or a list,
a line that rests on the picture begin with "Camera:". At the maintainer's
word.

## v1.87.1, 2026-09-25

```
Models: unchanged
Database: unchanged
```

**The camera is in the case chat's timeline.** Asked for a timeline over an
incident's cameras, the case chat left what the cameras showed out. Wherever
a Digest is read, the model was given the camera rules written for a block
headed What the camera showed, a heading a Digest never carries, and nothing
told it what a Digest's (said), (seen) and (both) marks mean or that the
picture belongs in an account of what happened. A call that reads a Digest
is now told both, in the case chat and in a recording's chat alike, and the
Case chat template's shipped wording names the record of what the camera
showed beside the transcripts. An office that has not edited that template
follows the new wording by itself; one that has sees "shipped wording
changed" on the template's card.

## v1.87.0, 2026-09-25

```
Models: unchanged
Database: unchanged
```

**The case chat reads an incident's cameras at one sitting.** The synced
cameras of an incident are now one item of a Reading, the incident's record
in time order by the cameras' clock, each line cited as its recording and
its own time, the way the memo and Gideon on the incident page read them.
Before, every camera's transcript and its Digest both went in, so twelve
cameras cost three Readings and a third more tokens than the memo reads for
the same incident. When the record would not fit a Reading, the longest
unpinned camera is read from its words alone, as the Sitting does, and the
answer says so.

**A part knows what it holds, and the combine stitches.** When a case is
still read in parts, each part is told which recordings it holds and that
the others hold the rest, so it never says the case lacks what its share
does not contain; the combining call writes one answer in time order and
treats a difference between parts as coverage, naming a disagreement only
where two parts describe the same moment differently. From the maintainer's
finding that a question over twelve cameras came back as three answers
compared against each other.

**A call's time limit grows with what it sends.** Every feature's time limit
gains one second for every 500 tokens the call sends, on top of the setting,
so a Reading of a hundred thousand tokens gets more than three minutes on
top while a small chat call keeps its own. A third Reading had run into the
fixed limit on the office's copy. The catalogue rows say so.

## v1.86.2, 2026-09-25

```
Models: unchanged
Database: unchanged
```

**A case with proposed events waiting is under Needs you.** The "proposed
events waiting" pill on the dashboard line is now in the warning tone, like
events to check, so a case whose proposals wait for accept or dismiss sits
under Needs you on Home on its own. On the server walk of v1.86.0 a case
with 115 proposals waiting was under Needs you only for its stale memo. At
the maintainer's word.

## v1.86.1, 2026-09-25

```
Models: unchanged
Database: unchanged
```

**My recordings lists this session's recordings alone.** Uploaded this
session listed every upload of the person's, the ones inside a case
included, so a batch that had gone into a case still showed there with
Download transcripts and Done with these while Home rightly said nothing
was uploaded this session, and Done with these on such a batch cleared
nothing. The page now lists the Workspace alone: what is in no case and not
yet removed. A recording moved to a case is listed with the case. Found on
the server walk after v1.86.0; the listing was older than that release.

**The Panel's view of somebody's recordings shows its rows again.** From
v1.86.0 the table is grouped by batch, and the Panel's view of another
person's workspace passed no groups, so it showed the headings and no rows.
It now shows the person's recordings that are in no case, grouped by batch
with each batch's download, and never Done with these.

## v1.86.0, 2026-09-25

```
Models: unchanged
Database: unchanged
```

Phase 8 chapter 13: one home and the rail.

- **Home.** Sign-in lands on Home: the greeting, the notices, then only the
  sections with something in them: **Ready to download** (a batch of this
  session that has finished, with Download transcripts, Open the batch and
  Done with these), **Needs you** (the cases with a warning on their
  dashboard line), **Running now**, **This session** (this session's
  uploads with the rule for how long they stay, said once), **Recent
  cases** (every case with its state pills, New case and All cases) and
  **Clips**. Nothing on it is only a door. The Start page is gone; an old
  `/start` link follows to Home.
- **The rail.** Down the left of every page: Upload files and Record now
  at the top, carrying the case you are inside so the recording lands in
  it; then the places, each with one line saying what it is for (Home,
  Cases, My recordings, Clips; Panel and Help under Office). The place you
  are on is lit; the Home item counts the batches waiting for their
  download. It folds to icons on a narrow window and on the incident page.
  The top bar keeps the brand, your name, Sign out and the theme.
- **A batch's download is never only on the batch page.** Home's Ready to
  download and My recordings' batch groups (each with Download
  transcripts, Open the batch and Done with these) carry it too; Done with
  these lands on Home.
- The route named home now means Home, and My recordings is at
  `/recordings`; every link that meant My recordings points there. The
  Cases page and Home share one New case box. The glossary gains Home,
  Rail and Ready to download; the Start page entry becomes history.

## v1.85.2, 2026-09-24

```
Models: unchanged
Database: migrates
```

- **A note event is seen on its own camera alone.** Since v1.81.0 a note
  on a synced camera's line became an event whose "seen on" listed every
  camera running at that moment, so on an incident whose cameras overlap
  every note's Event card read as if the note were on each of them. A note
  is on one line of one camera: the event now carries that camera alone,
  and a person may add others as for any event. Migration 0062 puts the
  rows already made right. Chapter 11's line is amended.

## v1.85.1, 2026-09-24

```
Models: unchanged
Database: unchanged
```

- **The upgrade runs the new release's own steps.** After the checkout,
  `./transcribe upgrade` now hands over to the script it just checked out
  for the rest of the upgrade (the release tag, the folders, the profile
  migration, the images, `up -d`, the models, the check). Until now those
  steps ran from the script that started the upgrade, the previous
  release's, so a step a release added to the upgrade took effect one
  release late: v1.83.0's profile migration did not run at the upgrade
  that brought it in, the transcription service and the diarizer were left
  running on the old images because Compose no longer saw them, and the
  Status page's Pieces card read "not installed" until the next upgrade
  put the profile in. A tag from before this release has no second half of
  its own, and the steps run from the old script as before.

## v1.85.0, 2026-09-24

```
Models: unchanged
Database: unchanged
```

Phase 8 chapter 12: the Timeline view, the chronology figure, and the
camera that comes to the front.

- **The camera comes to the front.** A press on an event, from a mark on
  the Events lane, a row's time, the Event card (and so the scrub-bar
  ticks), the memo's event marks, Find's event hits or a proposal's time,
  seeks every camera and brings the event's own camera to the front: in
  Focus the big picture changes and the sound follows unless pinned; in
  Side and Grid the tile scrolls into view and takes the sound. A parked
  camera is swapped in first. An event with no camera of its own takes the
  first camera it is seen on; with none, the front camera stays.
- **The Timeline view.** Rows or Timeline at the Chronology tab's head,
  remembered per person: the cameras' spans as a band, then the events
  down the page in spells (a new spell at a gap of ten minutes or more),
  each a numbered mark in its camera's colour, the time, the line, the To
  check pill and the source pill. The line opens the Event card as the row
  does; the current event is lit; Back lights the entry it returns to.
- **The chronology figure replaces the strip picture.** The Word export
  and the memo's last pages print the band and the spells with the numbered
  entries, the note, the why and the source under each, in place of the
  strip picture and the five-column table. The spreadsheet gains a Spell
  column. "The strip as a picture (.png)" is gone, Chronology to Word is a
  plain link, and the page draws nothing for an export.

## v1.84.0, 2026-09-24

```
Models: unchanged
Database: unchanged
```

The card, for offices whose card is not the one the stack was built on.

- **The install fits the card.** `./transcribe install` and `./transcribe
  add transcription` read the card's memory and set the service's batch
  size from it: 16 from 32 GB, 8 from 24 GB, 4 from 16 GB, and under 16 GB
  the install refuses with the reason. The Local engine's share of the card
  is computed to give it 20 GB (0.21 of 96 GB, 0.42 of 48 GB) instead of a
  fixed 0.21, and offered at install only when the card has room for both.
  The office's own card still yields 16 and 0.21, so nothing changes there.
- **The self-test says whether the card is verified, and never fails on
  the generation.** It prints the card's generation against the list of
  cards the stack has been run on (one, so far), warns on any other with a
  request to report, says a card below compute capability 7.5 is not
  expected to work, and prints whether the service and the diarizer fit the
  card at the batch size set.
- `docs/research/graphics-cards.md` keeps the verified cards, what is
  expected of the others from the pinned stack's sources, a table for what
  offices report, and the batch-size rule the script uses; the service's
  README and the install guide point at it.

## v1.83.0, 2026-09-24

```
Models: unchanged
Database: unchanged
```

The install is staged, for other offices (ADR 0015).

- **An office installs without a card.** The transcription service and
  the diarizer are behind the `transcription` Compose profile, which the
  install writes when the office names a card and `./transcribe add
  transcription` writes later. Without it the app, its workers, the
  database and the web server run alone: cases, incidents, notes, clips,
  documents and sharing work, the start and upload pages say transcription
  is not installed yet, and a recording uploaded is kept as "Waiting for
  the card" and transcribed within a minute of the piece being added. The
  upgrade adds the profile once to an install that already has a card, so
  no office's service stops.
- **`./transcribe install` asks what the server has**, in this order: the
  office facts, the certificate (the office's own, or a self-signed one
  made now), the directory, the card (or none yet), and, with a card, the
  engine (the Local engine on that card when it has about 20 GB to spare,
  a shared one, or none) and the fast lane; then the backup and the mail.
  It prints what is left for the pieces this install has.
- **One command per piece later**: `./transcribe add transcription`,
  `fast-lane`, `engine`, `directory`, `mail` or `backup`; `./transcribe
  remove` for the three with a clean off; `./transcribe pieces` lists
  them, and `check` prints the list first. `fast-lane on|off` and `engine
  local on|off` still work.
- **The Pieces card** on the Panel's Status page: each piece on, off, not
  installed or not answering, with the one command IT runs on the server
  to add it; the page runs nothing. A piece not installed is a plain pill,
  never red; the service's own card says "not installed" rather than "not
  reachable".
- **A self-signed certificate** at install, for an office without its own
  authority: a root to trust once on the workstations and a certificate
  for the app's name, made with openssl into `tls/`, renewed with
  `./transcribe tls self-signed`, replaced by the office's own by
  overwriting the two files. `check` notes it and never fails on it.
- The install guide opens with what you need by what the server has, marks
  the directory and the office certificate optional with their
  alternatives, follows the script's order, and gathers every piece under
  "Add a piece later"; the README's short version and the admin guide's
  Status page say the same.
- The Status page's "upload piece(s) pending" reads "upload part(s)
  pending", since Piece is now a word of its own.

## v1.82.1, 2026-09-24

```
Models: unchanged
Database: unchanged
```

- **A fresh install on another server now starts.** The install wrote the
  `transcribe` account's numbers into the transcription service's
  environment file under the app's names (`APP_UID`, `APP_GID`) while the
  service's compose reads `WHISPERX_UID` and `WHISPERX_GID`, and it never
  wrote the service's two folders (`WHISPERX_MODELS_DIR`,
  `WHISPERX_STATE_DIR`), so `docker compose up` failed on any server whose
  file had not been completed by hand. Install and every upgrade now write
  the four values where the file still holds the example's placeholder,
  leaving anything an office set alone, and the models and state folders
  are made with the app's account as owner. A test keeps every value the
  service's compose refuses to start without among the ones the install
  writes.
- The Hugging Face token step no longer says the model pull will refuse
  without a token: the pull skips pyannote, and Nemotron, the default
  diarizer, needs none. The README and the install guide say the same, and
  the README no longer lists sharing, chat across a case, mail and backups
  as not built.

## v1.82.0, 2026-09-24

```
Models: unchanged
Database: unchanged
```

- **What the camera showed links again in the case chat.** A cited time
  that is not the start of a transcript line but lies inside the recording
  now links to that second (the Digest's picture moments have times of
  their own), with the Digest's "Seen: ..." line on the pill's hover; and a
  short `[hh:mm:ss]` written after the recording has been named in the
  sentence ("In Recording 15, the camera shows ... [00:03:40]") is read as
  that recording's citation and takes the full shape in the saved answer.
  Both had left picture citations as plain text.
- **The strip's Zoom keeps clear of Ask Gideon.** The incident page's strip
  leaves the button's width free at the right of its foot, so the fixed
  button no longer covers the Zoom buttons when the foot scrolls into the
  corner.
- The Watch phrases setting's help on the Incidents page, and the guides,
  now say where the search looks: in each synced camera's spoken words and
  in what its picture showed, as the vision model wrote it into the video's
  Digest. The search itself is unchanged.

## v1.81.1, 2026-09-24

```
Models: unchanged
Database: migrates
```

- **The upgrade to v1.81.0 failed at its migration** on a database with
  notes already written on synced cameras' lines: PostgreSQL refused to
  build the new index while the note events written in the same
  transaction still had their checks pending ("cannot CREATE INDEX because
  it has pending trigger events"), the migration rolled back whole, and the
  app did not start. The rows are now made in a migration of their own
  (0061), after 0060 has added the column and the index. Nothing else
  changes; an install that never reached v1.81.0 sees no difference.
- A test now migrates a database that has such a note back and forward,
  which the empty test database never exercised.

## v1.81.0, 2026-09-24

```
Models: unchanged
Database: migrates
```

Phase 8 chapter 11, a note is an event, and the Event card.

- **A note on a line is an event on the chronology.** A note written on a
  transcript line of a recording that is a synced camera of an incident is
  an event on that incident's chronology, at the line's moment, with the
  writer's name ("Note by alvarez, BWC2-1"), from the moment the camera is
  synced: notes written before the recording joined included. One set of
  words in two places: Edit on the chronology changes the note on the line,
  Remove on the chronology removes it from the line, and a note changed or
  removed under the line follows to every chronology. The migration makes
  the events for the notes already written. The memo, the incident chat and
  Propose events read them as events that are the office's own notes; the
  chat's separate block of notes is gone.
- **A mark alone on the Events lane.** No words beside the marks, so
  nothing overlaps at any zoom. Hover a mark for a small card with the
  time, the line and the source; press it and every camera goes there and
  the card opens whole. Each mark takes keyboard focus; Enter opens.
- **The Chronology rows simplified**: the time, the line, a small source
  pill and the menu. The detail, seen on, rests on, the note, the why and
  the clip mark move into the same **Event card**, which the row's line
  opens; the card offers Edit, Add a note, Clip this event, Remove and Go
  to the row (Accept and Dismiss on a proposal; Open the line on a note).
- **The same card** from the focus camera's scrub-bar ticks and from the
  recording page's timeline mark of a noted line (Go to the line, Change
  the note). Escape closes it before anything else on the page.
- In passing: Back now lights the Chronology row it returns to (it looked
  for the row by the wrong attribute), and the event layer's duplicate
  element id is gone.

## v1.80.2, 2026-09-24

```
Models: unchanged
Database: unchanged
```

- **The diarizer container could not find its weights offline.** The pull
  fetches the model at its pinned revision, but NeMo's own loader asks the
  cache for "main", which a fetch by revision does not record, and with the
  network off that is a refusal. The container now opens the model file at
  the pinned revision itself. Found at the v1.80.1 upgrade. The rebuild is
  from cache except the last layer: `./transcribe upgrade v1.80.2 --build`.

## v1.80.1, 2026-09-24

```
Models: unchanged
Database: unchanged
```

- **The diarizer container failed to start** on a server where the app's
  account has no name inside the image (only a number): NeMo's start-up
  asks torch for the account's name and its compile cache, and torch
  refused with `getpwuid(): uid not found`. The image now names the
  account and the cache folder itself. Found at the v1.80.0 upgrade; the
  image is rebuilt by `./transcribe upgrade v1.80.1 --build`, from cache
  except its last layer.

## v1.80.0, 2026-09-24

```
Models: changed
Database: unchanged
```

Phase 5 chapter 4, the diarizer. The model that tells voices apart is now
a choice, and the default is new.

- **Nemotron 3 Diarization is the diarizer** on a fresh install and after
  this upgrade: NVIDIA's open model, not gated, no Hugging Face token, up
  to eight voices. It runs in a third container of its own, `diarizer`,
  built from this repository beside the WhisperX service and called by it
  on the service's private network (ADR 0014). pyannote community-1 stays
  in the package, one Panel setting away.
- **Diarizer** on the Panel's Transcription defaults page: `nemotron` or
  `pyannote`. The next recording transcribed follows the change; nothing
  already transcribed changes.
- **The speaker-count hint is pyannote's alone.** Under Nemotron the
  Upload page's Speakers box is greyed with the reason, the app sends no
  hint, and a stored hint is kept unused. The stretch embeddings a Live
  recording asks for are pyannote's too.
- **Where it shows.** A recording's Details tab and the exports'
  processing record say "Voices told apart by Nemotron 3 Diarization" or
  "by pyannote community-1". The Status page's WhisperX block lists which
  diarizers are installed.
- **The service** is 0.3.0: the request gains `diarizer`, a hint or
  embeddings sent with `nemotron` are refused (`hint_not_supported`,
  `embeddings_not_supported`), a Nemotron job while the container is down
  is refused with `diarizer_unavailable`, and `settings_used` names the
  diarizer and its version. `pull` fetches the Nemotron weights (about
  0.45 GB) and, without a token, skips the gated pyannote model and says
  so instead of failing.
- **The Hugging Face token is optional at install**: an office gives one
  to have pyannote as well.
- **Three images** are built and published now: `app`, `whisperx` and
  `diarizer`, each pinned by tag and checked by digest at upgrade. The
  first build of the diarizer image on the server takes a while; the
  upgrade's build floor of 40 GB free applies.
- After this upgrade, at the maintainer's word, the recordings of two
  cases are processed again so the office can judge the new diarizer on
  footage it knows: the operator's act, not a feature.

## v1.79.0, 2026-09-23

```
Models: unchanged
Database: migrates
```

Phase 8 chapter 10, the sitting on the case page.

- **The Incidents tab's row carries the bar in small.** A column, "The
  assistant holds", after Cameras: the figure ("5½ of 7½ hours' worth"), a
  thin bar with one block per camera, and a word on the right: "all 12
  whole", or "3 cameras by words alone" in amber, or "does not fit". The
  row's hover carries the incident page's sentence. The column is absent
  while the assistant or Incidents is off.
- **The offer shows the bar before the incident exists.** "12 videos ran
  at the same time" gains the bar as the incident would read with those
  videos in, and the offer to add one later video to an incident shows the
  bar with the video in. Nothing is withheld for size.
- **Each camera's share is kept on the camera** (`record_tokens`,
  `words_tokens`, `record_made_at`, migration 0059) and counted again when
  its Digest is newer, so a case page draws the bar without reading a
  Digest, and the incident page's bar is drawn from the same figures.
- The incident page's bar now comes from the kept shares by the same
  longest-first arithmetic the real reading follows, rather than fitting
  the record itself on every draw.

## v1.78.0, 2026-09-23

```
Models: unchanged
Database: migrates
```

Phase 8 chapter 9, One sitting, from the walk of a real twelve-camera
incident on 2026-09-23, where Compare with the report, Ask Gideon and the
memo each refused the incident as too long.

- **The bar on the Cameras tab.** "How much the assistant can hold at
  once": one block per camera, the longest the widest, in hours of camera
  against what the engine can hold at once, with a sentence for each zone
  that says what changes for the person: room for about N more cameras;
  nearly full; more than one sitting. The same bar on the Add cameras
  dialog reads as it will with the ticked cameras in. Adding a camera is
  never refused for size.
- **Everything said is always read.** When the whole incident does not fit
  the engine's window, the longest cameras are read by their words alone
  (their transcript in place of their Digest), longest first, until it
  fits; before this release a Digest was never given up and the call
  failed at once. The memo, the incident chat and the comparison share the
  one fit, and each says what it read: "everything said on 12 cameras and
  what 7 of them showed; 5 cameras by words alone", on the memo's head
  line and its Word export, the comparison's state line, and Gideon's
  panel. **Always read what it showed** on a camera pins it into the
  sitting; the next longest moves to words alone instead. The Proposed
  events layer names cameras no run has read.
- **The engine's window, read from the engine.** The llm-worker's minute
  check reads the served model's `max_model_len` and every fit and every
  bar uses it; the Panel's Engine window setting is the fallback while the
  engine does not say, and its row greys with the engine's figure. The
  Status page says which is in force and counts the readings refused as
  too long. On the office's copy the engine reports 262,144 tokens, twice
  the setting, so the record refused on 2026-09-23 fits from this release
  without a camera going to words alone.
- Audit: Camera pinned and Camera unpinned rows; every AI assistant call
  row carries `window_source`, and the memo's, the chat's and the
  comparison's carry `words_alone`. Migration 0058.

## v1.77.0, 2026-09-23

```
Models: unchanged
Database: unchanged
```

Phase 8 chapter 8, the event's line and the merge hint's rule, from the
end-user walk of 2026-09-22.

- **An event is one line; the rest is under it.** Wherever an event is
  drawn, its text is read as a line and a detail: the line is the text up
  to its first line break, or its first sentence when the text runs past
  120 characters; the detail is everything after, shown on the muted line
  under the event before its source. The four-line camera descriptions
  accepted as events before the proposer was asked for one sentence now
  read as one line each, with the description under them, and no data
  changed. The event box is a box of lines: Enter starts the detail,
  Ctrl+Enter saves. The Word export prints the detail under the line in
  the smaller type, the spreadsheet gains a Detail column after Event, the
  Events lane's labels and a clip's title from an event use the line, and
  the memo reads the whole as before.
- **The merge hint names a neighbour or nobody.** On the Speakers page the
  merge is offered only to a fragment (at most eight lines, under thirty
  seconds, never over anyone else) whose lines sit inside one speaker's
  turns: more than half of them within three seconds of that speaker's
  line before or after. The hint names that neighbour, not the busiest
  speaker, and reads "Never speaks while Officer does, and its 2 lines sit
  inside Officer's turns". A fragment with no neighbour reads "2 short
  lines, never over anyone else's; see the lanes." and gets no button.
  Five bystanders are no longer each offered a merge into the officer.

## v1.76.0, 2026-09-23

```
Models: unchanged
Database: unchanged
```

Phase 8 chapter 7, the pages that fail well: four things the end-user walk
of 2026-09-22 met that needed a design rather than a line.

- **A session that ends under an open page is said on that page.** When
  the app answers a page's script that the session has ended (a small
  reply and the status 401, never the sign-in page), the page stops every
  poll, pauses its videos, greys its controls and shows one line where
  the idle warning sits: why it ended (a long wait, a sign-in from another
  place, an Admin) and what stays (cases, clips and documents; or, with
  Folder management off, that the recordings and transcripts have been
  removed). Nothing is asked of the server again, so a page left open
  overnight shows the line in the morning with no errors under it.
- **Sign in again returns you to where you were.** The line's button goes
  to Sign in with the page's address, tab and moment, and the sign-in page
  brings the same person back there; somebody else signing in lands on
  Start, and an address outside the app is ignored.
- **The idle warning asks before it claims.** At nought the page asks the
  server once whether the session is still open, with a question that
  does not move the clock, so a second tab that kept the clock moving no
  longer makes the first say you were signed out.
- **The gone page.** An address with nothing behind it is answered in the
  app's frame: why it might be gone, and the way back (the case by name
  when it is one you may see, Cases, My recordings, the Panel, Start). It
  never says whether a case exists that you may not see. The server's own
  failure and a form left open too long (or sent after a sign-in in
  another tab) get the app's pages too, in place of the framework's.
- **The Admin's warning is a pill beside the title.** On another person's
  case, incident, recording, Speakers page or recordings list the band
  across the page becomes **As an Admin** beside the title: hover shows
  the whole sentence, a press opens it in a small card. Every word stays.
- **The case page's list takes the width.** The cap on the page goes and
  About this case takes a measure of 24rem at the right, so a file name
  stays on one line.
- **Fixed**: v1.75.1 wrote the page's Admin mark with stray backslashes,
  so the Speakers page's cut-short advice showed Admins the non-Admin
  line.

## v1.75.1, 2026-09-23

```
Models: unchanged
Database: unchanged
```

The fix release from walking the app as a new user on 2026-09-22 (the
findings report of that walk lists every item).

- **The incident transport's Sync button opens the Sync sheet again.** It
  had tested the wrong thing since the layers release and always took the
  close branch; the Cameras tab's Sync was the only way in.
- **The recording page loads clean.** The case script, loaded on every
  page while cases are on, tried to bind the incident box that only the
  case page has and stopped with an error.
- **The Report tab on a recording stands on its own switch**, so an office
  with Clips off still sees its reports.
- **The Gideon button always says why it is greyed**: the engine
  unreachable, the chat off for the office, or no transcript yet.
- **Words**: the Start tile tells an Admin who owns no case how many the
  office has; the sign-out page says what stays rather than "nothing here
  to remove"; the case page's Speakers tab reads "0 named" beside rows of
  unnamed speakers; the Type column is shown only when a recording has a
  type; the Admin banner names the person and says "case" for a recording
  in one; the incident's Details and the Status page use the app's one
  date style, and the Status page's speeds have one decimal; the Queue
  shows people's names; an empty Clips page drops "0.0 MB in all"; the
  keeping rule is said once on My recordings; the speaker check's
  cut-short advice about the Panel is shown to Admins alone; the user
  guide's Notes and Speakers sections are separated and its Chat tab
  section now describes Ask Gideon.
- **Reading**: the said band marks the first line "next" before anything
  is said; a comparison row shows the first lines of its paragraph and
  the card the whole; Find's memo hits and Search's document hits show the
  sentence with the words, not the paragraph; the speaker merge hint is
  offered to a small speaker alone, not to everyone who never overlaps the
  busiest.

## v1.75.0, 2026-09-22

```
Models: unchanged
Database: unchanged
```

Phase 8 chapter 6: the report in place. From the maintainer's first real
comparison: a citation to the report took the reader to the document's
page and away from what they were reading.

- **The paragraph card.** A press on any citation to a paragraph opens a
  card in place, under the citation: the document's title and "page N,
  paragraph M" (and "read by OCR" when the page was), the real page picture
  scrolled so the paragraph is in view with its box lit, the paragraph's
  words with the paragraph before and after in muted type, then **Open the
  document**, **Copy the citation** and **Close**. One card at a time;
  Escape, a press outside it or on the citation again closes it; the page
  under it never moves. The same card opens from Gideon's answers (in place
  of the words-only preview), the comparison's rows, a chronology row that
  rests on a paragraph ("rests on page 4, para 2"), and a document hit on
  the case page's Search tab.
- **The comparison's export where exports are.** Comparison to Word is in
  the incident page's and the recording page's Export menus, greyed with
  "compare with the report first" until a comparison is done, and on the
  case's Documents tab row of a report that has one. The link beside
  Compare again stays.
- **The Report tab says where the comparison is.** Once one exists, the
  button reads "Open the comparison, 5 findings" instead of "Compare with
  the report", which read as a second run.
- **A handle on Gideon's panel.** Drag its left edge from 360 pixels to six
  tenths of the window; remembered in your browser for every page the
  panel opens on; a double-press puts the usual width back; the arrows move
  it from the keyboard.

## v1.74.2, 2026-09-22

```
Models: unchanged
Database: migrates (0057, two columns on the comparison)
```

- **The comparison reads the engine's answer.** The first real comparison
  came back with nothing: the engine wrote its findings inside a Markdown
  code fence (```json ... ```), and the app threw every answer away as
  unreadable. The app now takes the fence off, and anything before the
  first brace, before it reads.
- **An empty comparison says why.** The state line counts the answers the
  app could not read and the findings it dropped, by reason ("3 findings
  dropped: paragraph not found 2, no time on the clock 1"), and the
  Comparison run audit row carries the two counts. The worker's log says
  the shape of an unreadable answer, never its words.

## v1.74.1, 2026-09-22

```
Models: unchanged
Database: unchanged
```

- **The panel stays in a Grid.** Grid, 2, 3 or 4 across no longer moves the work panel under the strip; the cameras take that many columns beside the panel, and the handle gives them more room when wanted. From the maintainer's first use of v1.74.0.
- **The Chronology tab's first line** ("4 events on the chronology") keeps its width and lets the buttons wrap under it, instead of being squeezed beside them on a narrow panel.

## v1.74.0, 2026-09-22

```
Models: unchanged
Database: unchanged
```

Phase 8 chapter 5: the desk, kept. The incident page as it stands, with
four things added to it and nothing taken away.

- **The focus camera is a video.** In Focus the large picture sits at its
  own proportions, and a player bar appears on it when the pointer is over
  it or the cameras are paused: a scrub bar across the whole incident with
  the events as ticks and this camera's own stretch shown, play, back and
  forward five seconds, the time, the speaker, the speed, and Fill the
  window. Each does what the transport's control of the same name does,
  and the keys are unchanged.
- **What is being said.** Under the filmstrip, the focus camera's words
  following the clock: the line being said lit, two before it and one
  after. Press a line and every camera goes there; on the lit line,
  **+ event** and **Clip from here**. Change the focus and the words follow.
  **Open the transcript** opens the recording at this moment.
- **Clip is a button.** **Clip** on the transport marks the start at this
  moment and becomes **End the clip here**, with the span so far drawn on
  the scrub bar, the strip and the Clips lane as it grows; the second press
  opens the clip box filled in (the title from the one event inside the
  span, when there is one). Escape cancels. Under the strip's ruler a
  **clip track** says in words what it is for: drag across it and the box
  opens with that span, with a tag that follows the pointer; a press on it
  seeks. A **Clips lane** under Events shows every clip made from the
  incident, a press opening the case's Clips tab. Every way in ends in the
  same box, and the audit row says which way ("from the button", "from the
  strip", "from a line", "from an event"). With incident clips off, the
  button and the track stay, greyed, and say so.
- **A handle sizes the work panel.** Drag the grip between the cameras and
  the panel from 360 pixels to six tenths of the desk (the cameras never
  under 420); it is remembered in your browser, a double-press puts the
  usual width back, and the arrows move it from the keyboard. Under 400
  pixels the tabs show their icons alone, with the names on hover.
- The strip's paragraph of instructions is behind a **?** at its foot.

## v1.73.0, 2026-09-19

```
Models: unchanged
Database: migrates (0056, a table for comparisons)
```

Phase 8 chapter 4, part 3 of 3: the comparison. The police report set
beside what the cameras recorded, every finding cited on both sides.

- **Compare with the report**, on the Report tab of the incident page and
  of a recording's page. The assistant reads the report in windows of
  pages against the incident record and the chronology (or the recording's
  transcript and digest) and gathers findings: one row each, the report's
  paragraph and the record's moment both cited, marked **Agrees**,
  **Differs**, **Not on camera** or **Not in the report**, with one line of
  why. A finding that names no real paragraph, or no real moment where one
  is needed, is dropped by the app. What the report leaves out is asked once
  against the whole report, so an event mentioned anywhere is not a finding;
  when the report is too long for that check the state line says so.
- **The comparison as a layer** over the incident page's Report tab, and as
  a block under the document on a recording's page: the state line ("2
  pages against 1 camera; 4 findings: 1 agree, 1 differ, 1 not on camera, 1
  not in the report"), the four marks as pills that filter, and on each row
  the paragraph as a citation that opens the page, the moment as a citation
  that plays every camera, the why, **Note**, **Dismiss** (and Undo). There
  is no Accept all: a person reads the rows.
- **Make it an event** puts a finding on the chronology at its moment with
  the claim as its line, source "From the report", resting on the paragraph
  (shown under the event), the mark as its why and the note carried; a Not
  on camera finding opens the event box so a person picks the moment. The
  memo reads the paragraph an event rests on.
- **Comparison to Word**: the cover with the document, the cameras and the
  counts, then one table of the findings with their notes.
- **Kept and stale.** One comparison per report and home, replaced by
  Compare again, and marked stale when the chronology or the cameras change,
  as the memo is. A new Comparison template is on the Templates page.
- **Settings**, on the Documents page: Compare with the report (On, needs
  the assistant), Comparison answer cap (3,000 tokens), Comparison time
  limit (600 seconds). Audit rows: one AI assistant call for the run
  counting its calls, Comparison run with the counts, comparison exported; never a word of the
  report or the record.

## v1.72.0, 2026-09-19

```
Models: unchanged
Database: migrates (0055, one column on documents)
```

Phase 8 chapter 4, part 2 of 3: the Report tab and Gideon's citations, with
three cleanups from the first day's use of part 1. Part 3, the comparison,
follows.

- **Gideon reads the report.** The incident's Gideon reads the report linked
  to the incident after the chronology; the recording page's Gideon reads
  the report linked to that recording after the transcript; the case page's
  Gideon reads every report in the case. Each is given as numbered
  paragraphs, and an answer cites "[Report, page 4, paragraph 2]". Press the
  citation and the paragraph shows under the answer with the one before and
  after in the muted colour, the document's title and page, and **Open**,
  which goes to the page with the paragraph lit. A citation that names no
  real paragraph stays plain text. The rules say the report is the officer's
  account and the cameras are the record, to say which says what, and to
  cite both where they differ.
- **The reading ceiling.** A new setting on the Documents page (400
  paragraphs). Under it the linked reports are read whole with every
  question; past it, only the paragraphs whose words match the question are
  read, and the answer ends "(Read 40 of 310 paragraphs of the report, those
  matching the question.)". Nothing is silent.
- **The Report tab**, on the incident page's work panel and the recording
  page's work area, only while a report is linked there: the document's
  pages at the panel's width with the words under each, a paragraph lit from
  either side, Open and Download.
- **Adding from the Documents tab.** Add the report is on the tab as well as
  on the two Details tabs; the page asks what the report is for, an incident,
  a camera, or both, and arrives with the choice made when it came from a
  Details tab. A report is never loose.
- **Re-link is a row**, two plain choices and a button on the document's
  row, instead of a menu that a scrolling table clipped.
- **Ways back** from the document page: the case's name at the top left,
  and Back to the incident or Back to the recording beside it.
- **Read again.** A document read before the paragraph rule was tightened
  (a bullet's second line is no longer split off) is read again by itself
  within a minute of the upgrade; nothing to do.

## v1.71.0, 2026-09-19

```
Models: unchanged
Database: migrates (0054, two tables for documents and their pages)
```

Phase 8 chapter 4, part 1 of 3: Documents beside the cameras. The police
report that corresponds to the body-worn cameras, added to the incident or
the camera it is about and read page by page. Parts 2 (the Report tab and
Gideon's citations) and 3 (the comparison) follow.

- **Add the report**, on the incident page's and the recording page's
  Details tab, and nowhere else: a document is the report for that incident
  or that camera, never loose in a case. The page says what fits before a
  file is chosen: PDFs only, the report for this incident or camera and
  nothing else, up to 60 pages (the Admin's figure), a scan is read by OCR
  and its words may carry mistakes, nothing leaves the building. A file
  that does not fit is refused with the reason.
- **Read at upload**, on the media queue: each page's words with their
  positions, a page without words of its own read by OCR (Tesseract,
  English) and marked so, a page the OCR read poorly said so, the words
  split into numbered paragraphs by the gaps on the page, every page drawn
  to a picture.
- **The Documents tab** on the case page, with the count: every document,
  its pages ("42 pages, read by OCR, 3 poorly read"), what it is the report
  for, who added it, and Open, Re-link and Remove. Both Details tabs list
  their reports.
- **The document page**: the page pictures down the middle, the words of the
  page in view beside them paragraph by paragraph with their numbers, a page
  box, Find within the document, Download. A press on a paragraph's box on
  the picture lights its words and the other way round; a citation opens
  the page with the paragraph lit. A page read by OCR says so; a poorly read
  page says to read the picture.
- **Search** gains a Documents kind: one hit per paragraph, opening the page
  with it lit.
- **Nothing new to install.** The PDF reader, the page renderer and the OCR
  engine are in the app image, pinned, on the CPU; the image grows by about
  a hundred megabytes for the OCR engine and its English data. Settings on
  a new Documents page of the Panel: Documents (On), Largest document (60
  pages), Documents per incident or recording (3), Read scans with OCR
  (On). Audit rows Document added, Document re-linked, Document removed,
  never with a word of a page.

## v1.70.0, 2026-09-19

```
Models: unchanged
Database: migrates (0053, a table for reports)
```

Phase 8 chapter 3: Report a problem. From the maintainer's list of
2026-09-19 ("bug report button").

- **Report a problem**, a small link at the right of every page's foot (on
  the incident page, in the work panel's head beside Find), opens the app's
  own box: **A problem** or **An idea**, what happened (or what would help)
  and what you expected, in your own words. **Include where I was**, ticked,
  adds the line shown under it before you send: this page's address without
  its search words, the Release, the browser, the window's size and your
  name. Nothing else, no screenshot, never a transcript's words. Send says
  "Thank you. Your report went to the Admins." and nothing leaves the
  building.
- **The Panel's Reports page**, beside Status: every report, newest first,
  New before Seen before Done, with a filter and **Seen** and **Done** on
  each row; the whole words fold open on a press. The rail carries the count
  of New reports as a badge, and the Status page a line while any is new.
- **The Operator's copy.** When mail is configured and the Operator address
  is set, each report also goes to that mailbox as the app's own mail, with
  the words and the where line and a link to the Reports page; the Panel is
  the record whether or not the mail goes.
- **Housekeeping.** A Done report is removed ninety days after its mark by
  the daily sweeper. A new setting, **Reports** on the Features page, is on;
  off hides the link and refuses new reports, keeping the page for Admins.
  Audit rows Report made, Report seen, Report done and Reports swept, never
  with a word of the report.

## v1.69.0, 2026-09-19

```
Models: unchanged
Database: migrates (0052, three columns on a transcript's segments)
```

Phase 8 chapter 2: Notes. From the maintainer's list of 2026-09-19 ("notes
in transcript"), under the rules an event's note already has.

- **A note on a line.** On the recording page every line of the transcript
  has **note** beside edit and clip start (or N on the line being played).
  A small box opens under the line: your own words, up to 2,000 characters,
  Save and Cancel, Ctrl + Enter and Esc. The note shows under the line in
  italics with the writer's name and the date; press it to change it, and
  save it empty to remove it, after a question. Whoever may correct the
  transcript may write a note; the writer is whoever last wrote it. A small
  mark on the timeline shows where the noted lines are.
- **Nothing leaves by default.** Export to Word, Export as text and Captions
  are unchanged and never carry a note; two new entries, **Export to Word,
  with notes** and **Export as text, with notes**, appear only while a line
  has one. A clip's excerpt and captions never carry a note.
- **The Notes tab** on the case page, between Clips and Speakers, with a
  count: every note in the case, on lines of transcripts and on events of
  chronologies, newest first, each a citation that opens where the note was
  written (with **all cameras** when the recording is a synced camera).
  **On lines** and **On events** filter it; **Search notes** opens the Search
  tab on notes; **Download notes** is a Word document of them all, for the
  office's own reading.
- **Gideon reads the notes and never writes one.** On the case page each
  recording's notes are given after its words as the office's own; on the
  incident page the notes on the synced cameras' lines, on the incident
  clock. The Summary, the memo and Propose events do not read them.
- **Search's Notes kind and Find** read the notes on lines with the notes on
  events.
- **Processing again** carries every note to the new transcript's line at
  its moment, so nothing is lost.
- **Audit rows** Note added, Note changed, Note removed and Note carried,
  under Edits beside Segment corrected, never with a word of the note; an
  export with notes says so in its row. No setting.

## v1.68.0, 2026-09-19

```
Models: unchanged
Database: unchanged
```

Phase 8 chapter 1: the pages laid out. From the maintainer's list of
2026-09-19 and the picks made from the mock-ups the same day.

- **The incident page's work panel is tabs and layers.** The tabs
  (Chronology, Memo, Cameras, Details) are what is always there; a job in
  hand (Proposed events, Sync, an event, a clip, Find) opens as a layer
  over the tab, with the same head on every one: Back with the tab's
  name, the layer's name, its main button. Back or Escape returns exactly
  to the tab, its scroll and the row you had marked; a clip opened from
  an event goes back to the event first. The wall and the strip never
  move: the sheets that opened above the wall are gone.
- **The Chronology tab holds the events, with air.** One line for what
  happened, one muted line under it for the source, the cameras, the
  note, the why and the clip mark; Edit, a note, Clip this event and
  Remove behind the row's menu. Propose events is a button with the
  count waiting; About is one line.
- **Proposed events** is a layer: Propose again, the Look for box, the
  state line, Accept and Dismiss on each row, Accept all in the head.
  **Find's hits** are a layer that names what each hit is and marks the
  words.
- **Gideon is one panel, the same on the three pages that have it.** It
  floats over the page's right edge, 420 pixels, the page unchanged
  beneath it; the Ask button reads Close while it is open; an arrow in
  its head opens it in a window of its own that follows the page. The
  Gideon tabs on the case page and the recording page are gone; the
  panel holds the same conversations.
- **The tabs everywhere are a bar of sections**, an icon and a count
  each, the open one drawn as a card joined to its content: the case
  page, the recording page's work area and the incident page's panel.
- **The recording page** shows the case's recordings and Download all
  transcripts in a card under the video, eight at a time with "and N
  more"; the column below the transcript that held the same list, and
  its hide button, are gone.
- **The Start page's tile** reads Cases, with the counts under it.
- **Widths.** The incident page's wall shows 3 cameras across from 1900
  pixels, 4 from 2560 and 6 from 3840 in the Side by side layout; the
  work panel grows to 760 from 2560; from 3840 a Two panels button puts
  the Memo beside the Chronology; the case page's About pane widens from
  2560. Nothing is remembered per screen. The three-column case and
  recording pages the chapter names for 2560 and above are not in this
  release; see the chapter's notes.

## v1.67.0, 2026-09-19

```
Models: unchanged
Database: migrates (0051: a conversation may belong to an incident)
```

Phase 7 chapter 5: Gideon, the chat with a name, a place of its own, and
the incident's chat. From the maintainer's list of 2026-09-19 and the
name chosen the same day.

- **The chat is called Gideon** on every page: the tab on the case page
  and the recording page, the Ask button, the drawer's head, and a
  conversation's export title ("Gideon: <the first question>"). The name
  is an Appearance setting, **What the chat is called**, so an office
  names its own; empty falls back to Chat. Code, settings, file names and
  the audit log keep the word Chat. Gideon the chat is not GIDEON the
  engine.
- **Ask Gideon**, a round button at the bottom right of the case page,
  the recording page and the incident page, opens a drawer beside the
  page (a third of the window, the whole window on a narrow one) so a
  person asks while reading. On the case page it holds the case's
  conversations; on the recording page it takes the page's own chat
  panel in and gives it back on Close; on the incident page it holds the
  incident's. Escape closes it; open or closed is remembered per person.
  Greyed with the reason while the engine is off.
- **A cited moment plays where you are.** Pressing a citation in a case
  chat answer plays the recording in a small player under the answer,
  from ten seconds before, with the line and the recording's title, and
  Open for the viewer or All cameras for a synced camera. On the
  recording page a citation seeks the page's own player, as before.
- **The incident's Gideon.** Asked from the incident page, it reads the
  incident record (the cameras' Digests merged onto the incident clock)
  and the chronology with its notes and About, and nothing else, in the
  investigator's voice of the Incident chat template. Every time in an
  answer is a citation on the incident clock; pressing one seeks every
  camera there. Its conversations belong to the incident and go with it.
  Settings **Incident chat** (On), its answer cap (2,000 tokens) and time
  limit (300 seconds) on the Incidents page; the Incident chat template
  on the Templates page.

## v1.66.0, 2026-09-19

```
Models: unchanged
Database: unchanged
```

Phase 6 chapter 5: Sync as one control, and the clip from the strip. From
the maintainer's list of 2026-09-19.

- **Sync, one button.** Sync in the transport, beside Layout, opens a
  sheet with one row per camera: its clock as read from the picture, its
  place, who synced it, a tick and its controls. The tile's Sync and the
  Cameras tab's Sync open the same sheet on that camera's row; the inline
  box on the tile and the Cameras tab's own match controls are gone.
- **Sync all** has the app do the rounds on every camera not yet synced,
  in the order that works: from its clock when the read was checked, then
  from its clock read once, then matched by sound against the synced
  camera it overlaps most, and only then "needs a hand". **Sync ticked**
  redoes the ticked cameras, synced or not. The sheet says "Syncing 6
  cameras: 3 from their clocks, 1 matching the sound, 2 need a hand" and
  keeps asking while a match runs.
- **Every failure has a next step** on the row: no clock in the picture,
  the clock not read yet, the clock read once (with Listen, which plays
  the camera with a synced one from the first moment they run together),
  no match with the reason, no camera in step to match against, Match by
  sound off. The nudges, Type a time, From its file and Match the sound
  sit on the row.
- **A clip from the strip.** Drag across the strip's ruler and the clip
  box opens with that span, no event needed; every camera running inside
  it is ticked. A camera not synced is offered too, with the warning that
  it is cut at its guessed place, so its tile may not play in step. The
  clip's line reads "from the strip, 21:57:02 to 21:57:40" on the Clips
  tab and page and in the Chronology's Word export. An event's clip keeps
  its rule that the camera must be synced.

## v1.65.0, 2026-09-19

```
Models: unchanged
Database: unchanged
```

Phase 7 chapter 3: the case dashboard line, search across a case, and
Find on the incident page. From the maintainer's list of 2026-09-19.

- **The dashboard line.** Under the case's name, one line of pills for
  everything in the case that has a state: transcribing, in line,
  preparing, enriched tonight, an incident not synced, events to check,
  proposed events waiting, a memo writing or with newer events, clips
  rendering or failed, shared with, deletes in N days. Each pill is a link
  to where it is dealt with. Nothing pending shows nothing. On the
  Recordings tab it refreshes with the rows.
- **Search is a tab of its own**, second after Recordings, and the box
  leaves the recordings list. It reads six kinds, offered as filters when
  they have hits: the words of every transcript and its speaker names,
  every incident's events with their why and About, the notes on events,
  every memo and every summary paragraph by paragraph, and every clip's
  title. Hits are grouped by the recording or the incident they live in,
  in time order, the words marked. A words hit plays in the viewer, with
  "all cameras" when the recording is a synced camera; an event hit opens
  the incident page at that moment; a memo or summary hit opens the tab
  with the paragraph lit; a clip hit lands on its row. Words in any order,
  a phrase in quotes for an exact match, the first two hundred of a kind.
  Phase 2's `?q=` on a case's address opens the tab. The term is never
  logged. Measured on the office's largest case, a search takes
  milliseconds; no index was needed (`docs/research/case-search.md`).
- **Find on the incident page.** A box in the work panel's head. It reads
  the synced cameras' words, the chronology's events and the memo, and
  every hit is a moment: pressing one seeks every camera there, brings the
  camera it was heard on to the front and gives it the sound. Enter goes
  to the next hit, Shift+Enter to the one before, Escape clears. A small E
  on a words hit opens the event box at that moment with the line filled.
  A camera not synced is not searched, and the box says so.

## v1.64.0, 2026-09-19

```
Models: unchanged
Database: migrates (0050: the why line on an event; what the last run cut,
what the watch phrases found and the Look for on an incident)
```

Phase 7 chapter 2: the assistant's judgement, and the watch phrases under
it. From the maintainer's finding that a line saying "I got, I got gun"
went unproposed: the run had proposed 87 events across six cameras with
five answers cut off at the cap, most of them descriptions of the picture.

- **Propose events asks for judgement.** The shipped Proposed events
  template now asks the engine to read one camera as an investigator for
  the office that defends the accused, to propose the moments that could
  matter to the case in one plain sentence each, in its own words, and to
  say **why it matters**. The why shows under each proposal, on the lane's
  hover, and prints in the exports under an accepted event. Measured on
  the camera that missed the line: 31 proposals for 47 minutes, none
  cut short, none narrating the picture, the gun line among them with its
  reason (`docs/research/event-spotting.md`).
- **Room to think.** A camera is read in windows (**Proposed events
  window**, ten minutes), one call each, up to twelve proposals a window,
  and each window gets a **Second look** (a switch, On): the engine reads
  it again against what it proposed and adds what it left out. Where an
  answer is still cut short the state line says so.
- **The office sharpens the judgement.** **About this office and case**,
  a setting under The assistant, is given to every run as context; a
  **Look for** box beside Propose events is given to one run alone and
  never kept.
- **Watch phrases, the floor.** A list in the panel of words the office
  always wants an event for, shipped with a default list (weapons, force
  and injury, commands and rights, consent and search, admissions and
  threats, drugs, identification). On every run the app itself searches
  each synced camera's transcript, and its record's picture lines, for
  them before the engine is asked, whole words and any case, and proposes
  an event at every line that carries one with the source **Watch
  phrase**, so the office can see which finds came from the judgement and
  which from the search. With the assistant Off, the run is the search
  alone. An empty list loses nothing of the finder.
- **Accept while the run is going** is refused, as v1.63.2 has it, and the
  buttons show greyed.
- **The memo re-shipped** in a seasoned investigator's voice: what
  happened, who did what, pointing at the time, the camera and the event
  number, never narrating the footage. Same sections. An office that
  edited either template keeps its edit; an unedited one follows the new
  wording.

## v1.63.2, 2026-09-19

```
Models: unchanged
Database: unchanged
```

Seven fixes from the maintainer's list of 2026-09-19.

- The case page's Clips tab says how many clips on every tab, not only
  while it is open.
- Check and start on the Upload page: a long file name breaks inside the
  table instead of running past the card's edge.
- While a batch uploads, each file's card takes the batch's own words once
  the file is up (Checking the file, Preparing the audio, In line,
  transcribing, Done), asked for every few seconds, and the page says it
  is opening the batch before it goes.
- While the assistant is still proposing events, Accept, Dismiss and
  Accept all show greyed ("The assistant is still proposing"), and the
  server refuses them; a proposal accepted mid-run was proposed again by
  the cameras read after it.
- The incident strip zoomed in: a camera's bar is drawn only for the part
  inside the window, so the events and the playhead are no longer left
  behind past the track's edge; the wheel over the lanes, or the arrows
  beside the zoom buttons, move along the strip, and the window follows
  the playhead again once it plays out of view.
- The audit log's write is serialised (an advisory lock on the chain), so
  two workers writing in the same instant no longer both link to the same
  row. The Integrity check knows that shape from before (two rows written
  within seconds that both link to the row before them, both verifying),
  names the pair, and carries on rather than calling the chain broken.
- The transcript's Follow: after a line is clicked, scrolling away no
  longer fights the reader. The follow resumes only once the line being
  spoken has left the screen and been scrolled back into view; Resume on
  the pill remains the way back at any time.

## v1.63.1, 2026-09-17

```
Models: unchanged
Database: unchanged
```

From the maintainer's first use of Clip this event: it was not clear why
the button was missing, where the clip went, or whether it finished.

- The event's row now says where its clips stand, as a link to the case's
  Clips tab: "1 clip, rendering", then "1 clip ready", or "1 clip failed"
  (and "2 clips, 1 rendering" and the like). The incident page keeps asking
  while a clip renders, so the words change by themselves.
- On an event none of whose cameras is synced with a playback copy, Clip
  shows greyed with "Sync a camera first", instead of not at all.
- The words after Make the clip say where it lands and that the row will
  say when it is ready.

## v1.63.0, 2026-09-17

```
Models: unchanged
Database: migrates
```

Phase 7 chapter 1 (`docs/spec/SPEC-PHASE-7.md`): the chronology as a
document, and the clip across cameras.

**The chronology as a document.** Every event takes a **Note** in a person's
own words (up to 2,000 characters, folded under the Note button on the event
box) and a **To check** mark for a point the office has not settled; the
Chronology tab shows the note under the event with the writer's name and the
mark as a pill, and counts the marks in its head line. **About this
chronology**, one paragraph before the events, is edited at the top of the
tab. The Word export prints About on its cover, each note in italics under
its event, "(to check)" beside the event's number and a count line under the
table; the spreadsheet gains Note and To check columns. The memo and the
proposals are told the notes and About as the office's own words, which the
incident rules now say the assistant respects and never rewrites, and where
an event is marked to check the memo says the office has not settled the
point; the memo's stale mark covers them. An accepted proposal edited by a
person keeps its source, and only Accept makes an event the assistant's.
The note keeps its writer's name whoever edits the event afterwards; in
the Note field Enter saves and Shift+Enter starts a new line.

**Clip this event.** On the event box (Edit) and as a Clip button on each
event's row, while Incidents, Clips and the new Incident clips setting are
on: the clip box offers the span from ten seconds before the event to ten
after, the event's cameras ticked (a camera the span falls outside greyed
with "not running then"), Focus or Grid starting from the page's layout, the
sound from the camera the page hears, the clock and the camera ids burned in,
and the event's text as the title. One file is cut on the media worker by
ffmpeg: each camera from its own moment on its own clock, scaled into its
tile without distortion, the tiles stacked 1280 wide (Focus: one at 1280 by
720 with up to four 320 by 180 under it; Grid: two across at 640 by 360 up to
four, three across at 426 by 240 up to nine), a camera that ends inside the
span or starts inside it black in its tile with its id, silence where the
sound camera was not running, the incident clock top right as hh:mm:ss
running, each camera's id bottom left in the captions' typeface. The clip is
a Clip like any other on the case's Clips tab and the Clips page, in the
case's group, with a Cameras column ("2 cameras, Focus") and "from the event
..." under its title, and Open the incident in place of Open in viewer; its
picture (the cameras with their offsets and ids, the layout, the sound, the
burn choices, the clock's second) is copied when it is made, so Render again
remakes it the same whatever is re-synced or renamed afterwards, and a
camera whose playback copy is gone fails the render plainly rather than
painting a black stand-in. The Chronology tab's event row shows "1 clip";
the Word export lists the clips made from events under the table. Incident
clips render one at a time on the media worker; the time limit is the Clips
chapter's plus a minute per camera. Adjust is not offered on an Incident
clip (its span is its event's; a new clip changes it), and the viewer's own
Clips sheet, which plays one recording, does not list it. Without an
incident clock the clock is not burned: elapsed time would read as a time
of day. Focus holds up to five cameras; past that the box starts from Grid.
A recording that carries an incident clip cannot be moved to another case
while the clip is on it (the file holds the other cameras' pictures), and a
camera moved away afterwards fails Render again plainly; Process again on
the sound camera refuses a new clip as it refuses any other.

**Settings.** Incident clips (On) on the Incidents page under Clips, greyed
while Incidents or Clips is off. The Clips page's own limits apply.

**Audit.** Clip created carries `cameras` and `layout` for an Incident clip;
Event changed covers a note or a mark; Incident changed carries `about`;
none holds a word of a note, an About or an event.

**Image.** The app image names `fonts-dejavu-core` and checks at build that
ffmpeg carries drawtext, xstack and tpad and that DejaVu Sans is on disk, so
an image that cannot draw the wall never reaches a server. CI now checks
that every model change has its migration.

**Database.** One migration: Note and To check on the Event, About on the
Incident, and the Incident, the Event and the picture on the Clip.

**Records.** `docs/research/incident-clip.md` records the filter graph, the
reasons for each filter and the by-hand check owed on the worker; the Clips
page now shows a clip's span and length, which it had left blank.

## v1.62.0, 2026-09-17

```
Models: unchanged
Database: unchanged
```

Phase 6 chapter 4: the incident page laid out for watching, from the
maintainer's finding after v1.61.0 that the page was "a bit smushed".

### Added

- **The Layout menu** in the transport, in Across's place: Focus (the
  shipped default), Side by side, and Grid at 2, 3 or 4 across. One press
  switches at once, keeping the moment, the play state, the sound and
  Follow; the browser remembers each person's choice, and the new setting
  Incident layout on the Incidents page says what a new person starts with.
- **Focus**: one camera large beside the panel, its words in the reading
  size, every other camera in a filmstrip under it playing in step; a
  press on a small tile brings it to the front. Parked cameras sit at the
  end of the filmstrip and a press swaps one in and to the front.
- **Side by side**: every camera at the same size in a grid beside the
  panel with the strip at the bottom. **Grid**: the cameras alone across
  the width at the chosen count, the panel under the strip.

### Changed

- The sound is a speaker on each tile: a press pins the sound there; in
  Focus it follows the camera at the front until pinned, and a second
  press on the front camera's speaker lets it follow again. The transport
  says which camera is heard; the Sound from list and the Sound radio go.
- Tile heads are lighter: a short pill (Clock, Clock?, Sound, File, Hand,
  Guess) with the full words on hover.
- Parked cameras are thin lanes in the strip with Swap in; the row of
  parked tiles under the transport goes.
- The event box opens as a sheet over the head and no longer pushes the
  page down.
- Two icons, a speaker heard and muted, join the sprite.

## v1.61.0, 2026-09-17

```
Models: unchanged
Database: migrates
```

Phase 6 chapter 3, the assistant on the Incident, and the rule for
speaker labels across cameras.

### Added

- **The case chat knows the incidents.** A recording that is a synced
  camera of an incident is read with its start by the cameras' clock, in
  a block after the case's people, so an answer says when something
  happened by the time of day and reads every camera at that moment. The
  Case chat template gains the sentences that say so (an unedited copy
  takes the new wording by itself). Switch: Case chat knows the incidents.
- **Proposed events.** Propose events on the Chronology tab: the assistant
  reads each synced camera's record (or its transcript) one call at a
  time and proposes events, each with the line it rests on, checked by
  the app before it is shown. They wait under Proposed by the assistant
  with Accept, Dismiss and Accept all; nothing joins the chronology, the
  exports or the memo unaccepted, and a dismissed one is not offered
  again. Switches: Assistant proposes events, its answer cap (2,000
  tokens) and time limit (180 s). The Proposed events template on the
  Templates page.
- **The Incident memo.** A Memo tab on the incident page. The app merges
  every synced camera's digest onto the incident clock, camera by camera,
  into one time-ordered record (made for the call, never stored), and the
  assistant writes a memo from it on the chronology's events: every time
  the time of day and a citation that plays every camera, and a sentence
  written on an event carrying its number. The tab says what the memo
  was written from and which cameras were left out, says when the
  chronology or the cameras changed since, and offers Regenerate. Memo
  to Word carries the chronology as its last pages. Switches: Incident
  memo, its answer cap (4,000 tokens) and time limit (600 s). The
  Incident memo template on the Templates page.
- The case page's Incidents tab says whether an incident has a memo and
  whether events are newer than it.

### Changed

- **Speaker labels on an incident.** The words under a camera show a
  speaker's name only when a person set or accepted it on that
  recording's Speakers page; a numbered label (Speaker 1, Speaker 4) is
  not shown, since each recording is labelled on its own and the same
  person carries a different number on each camera. The assistant is
  told the same rule for the memo and the proposals.
- The chronology's exports and counts leave proposals out; an event
  accepted from a proposal reads "Assistant, <camera>" and the Word
  export prints the AI notice when any event came that way.

### Audit rows

AI assistant call with features `incident_events` and `incident_memo`;
Events proposed; Event added (source assistant); Event dismissed;
Incident memo exported. None holds a word of a proposal or the memo.

## v1.60.1, 2026-09-17

```
Models: unchanged
Database: unchanged
```

### Fixed

- A camera removed from an incident did not appear in Add cameras until
  the page was reloaded: the list was drawn once with the page. It is
  drawn from the page's state each time the box opens.
- Dragging a tile to another place on the wall changed nothing: the order
  was saved but the wall was drawn in clock order. The wall now follows the
  saved order, and a tile can be taken hold of by its picture.
- Sync was behind a three-dot menu that was easy to miss. Every tile now
  carries a Sync button in its head; the menu keeps Swap out, Open the
  recording and Remove from incident.

## v1.60.0, 2026-09-17

```
Models: unchanged
Database: unchanged
```

The tuning pass over the incident page from the maintainer's first use.

### Changed

- **Sync is the one control for a camera's place.** Every tile has a menu
  at its top right with Sync this camera, Swap out, Open the recording and
  Remove from incident. Sync opens the nudge buttons (a second or a tenth
  either way, with the camera's start on the clock beside them), Type a
  time, From its clock, From its file and Match the sound, right on the
  camera, so a person nudges it into step while the wall plays. The
  Cameras tab's Place and Adjust read Sync too.
- **Every camera is on the wall.** A camera with no clock is no longer
  parked as Not placed; the app puts it on the wall at its best guess, the
  time its file carries or else the incident's start, marked **Not synced
  yet** until Sync fixes it. Placed by hand reads Synced by hand; an
  incident's line reads "3 of 4 synced".
- **Tiles are dragged into place** on the wall, and **Across** in the
  transport sets how many sit side by side (Auto, 2, 3 or 4), remembered
  in the browser. Auto uses four across on a wide screen, and the
  right-hand area gets more room from about 1900 pixels.
- **What the vision model saw** no longer prints under the tiles; the words
  being said stay.
- **The clock is shown only where one was read.** The Clock column leaves
  the recordings tab; the Incidents tab's list of videos and the New
  incident dialog show a clock where the picture carries one and nothing
  otherwise, since many videos have none and that is not a fault.

## v1.59.1, 2026-09-17

```
Models: unchanged
Database: unchanged
```

### Changed

- **Incidents are a tab on the case page.** The strip under the case name
  and the New incident button in the header, which floated over the page,
  are gone; an **Incidents** tab beside Chat holds the case's incidents
  with Open the incident, the app's offer when videos overlap on their
  clocks, New incident, and every video with its clock and the incident it
  is in. The recordings tab keeps its Clock in the picture and Incident
  columns.

## v1.59.0, 2026-09-17

```
Models: unchanged
Database: migrates
```

### Added

- **The Chronology** (Phase 6 chapter 2). An incident's list of events,
  each a time of day on the cameras' clock, an optional end, a line of
  text, its source (a person, the words of a camera, or what a camera
  showed) and the cameras that show it. Add event here in the head, or
  the E key, adds one at the moment being watched; + event on the line
  being spoken under a camera adds those words, quoted as they stand, and
  on a camera line adds what the camera showed; a chat citation's all
  cameras link, and All cameras in the viewer's head, open the incident
  with the cited or spoken line ready as an event. The Chronology tab is
  first on the incident page, its times play every camera from there, the
  event nearest the moment is marked as the page plays, and Edit changes
  or removes one. The Events lane at the foot of the strip shows every
  event as a mark with its first words.
- **Three exports** from the incident page's head: the chronology as a
  Word document (the cameras and how each was placed, the strip drawn by
  the page as a picture in the light palette, the events in a table), as a
  spreadsheet (.csv), and the picture alone. Nothing image-like is
  stored; the picture is drawn when asked for. Each writes the audit row
  Chronology exported with the format.
- Audit rows Event added (with the source), Event changed and Event
  removed, in the Cases category, without a word of an event.
- No new setting: Incidents governs the whole.

## v1.58.0, 2026-09-17

```
Models: unchanged
Database: migrates
```

### Added

- **Incidents** (Phase 6 chapter 1, `docs/spec/SPEC-PHASE-6.md`). A case's
  videos that ran at the same time become an incident and play in step on
  a page of their own. Each camera is placed on the incident clock, the
  time of day the cameras burn into their pictures: from its checked stamp,
  matched by sound against a placed camera, from the time its file
  carries, or by hand, and a pill beside every camera says which. The case
  page carries an Incidents strip under its name with Open the incident,
  New incident in the header, and the app's offer when two or more videos
  overlap on their clocks ("8 videos ran at the same time on 7 June 2025.
  Make them an incident?"), with Make it, Choose myself and Not these; a
  later video that ran during an incident is offered to it. The recordings
  list gains Clock in the picture and Incident. The incident page: up to
  six cameras on the wall (the office sets how many), one transport, the
  clock in large figures, Sound from one camera, "Starts in" and "Ended
  at" on a camera not running at the moment, the words being said and the
  camera line under each picture, parked cameras to swap in, a strip with
  a lane per camera (click to seek, drag to place by hand, zoom), and the
  Cameras and Details tabs. All cameras in the viewer's head and beside a
  chat's citation opens the incident at that moment.
- **The sound match.** A camera without a clock is placed by comparing its
  sound with a placed camera's, on the media worker, with no engine call:
  the loudness of the two over time, cross-correlated; a strong match is
  applied, a weak one shown and left to the person. NumPy joins the app
  image for it.
- **An Incidents page in the Panel** between Vision and Speakers: Incidents
  (On), Incidents proposed (On), Cameras on the wall (6), Most cameras in
  an incident (20), Stamp reads early (On), Match by sound (On).
- Audit rows Incident made, Incident changed, Incident deleted and Camera
  placed, in the Cases category, without a camera id or a word.

### Changed

- **The camera stamp is the recording's, read early.** It moves from the
  transcript to the recording (the migration copies every stamp), so a
  Process again keeps it, and while Stamp reads early is On it is read as
  each playback copy lands for every video in a case, two small engine
  calls by day, rather than with the night's vision work. Vision reads a
  stamp only when none has been read. Videos already in cases have no
  clock until something reads it: after the upgrade, run
  `docker compose exec app python manage.py read_stamps` once to queue
  the read for every case video without one.
- A recording moved to another case leaves its incident; a recording
  deleted leaves it. Opening an incident, making one and placing a camera
  count as the case's activity.

## v1.57.0, 2026-09-16

```
Models: unchanged
Database: unchanged
```

### Changed

- **A case's Chat says what it read without the vision.** An answer opens
  by naming the videos it read from the transcript alone ("Recording 2 and
  Recording 4 were read from the transcript alone"), the way a summary's
  card does, so a reader knows which recordings' pictures are not yet in
  the answer. Nothing is said when Digests are off.
- **A transcript's exports are the words.** The What the camera showed
  section no longer prints in a transcript's Word or text export unless
  the office turns on the new Vision page switch **Transcript exports
  carry what the camera showed** (Off). **Exports carry what the camera
  showed** (On) keeps governing a summary's export and a clip's captions,
  and the Details panel counts the descriptions whatever the switches say.

## v1.56.1, 2026-09-15

```
Models: unchanged
Database: unchanged
```

### Fixed

- A recording processed again had Check the speakers greyed out from the
  start: the check queued as the transcript landed was taken up before the
  row that queued it was committed, so the job found nothing, ended, and
  the row stayed queued for good. The task is now queued once the row is
  committed, looks again in a few seconds when it finds no row, and the
  queue's minute sweep queues again any check left queued for two minutes
  with no task behind it. The same cure as the vision task's in v1.54.1.

## v1.56.0, 2026-09-15

```
Models: unchanged
Database: migrates (0045: how many of a Speaker check's windows were cut short)
```

### Added

- **Swap two speakers between times** on the Speakers page, under the
  lanes: two speakers and two times, and every line of one in that stretch
  becomes the other's and the other way round, in one press. It is the
  shape the engine's mistake takes when it confuses two voices for a
  passage. Undo puts both sides back; the audit row Speakers swapped holds
  the count and the stretch's length, never a name.
- The Speaker check's **Suggested corrections offer the swap** when eight
  or more of them lie between the same two speakers, and a swap settles
  the corrections in its stretch.

### Fixed

- A Speaker check window could propose at most sixty moves, so a swapped
  stretch was listed only to its sixtieth line and the rest never
  proposed. A window may now propose up to four hundred; the answer cap
  is the real ceiling, and the page says when a window's list was cut
  short there.

## v1.55.1, 2026-09-14

```
Models: unchanged
Database: unchanged
```

### Changed

- **The Speakers page in three columns.** The transcript stands at full
  height in the middle, between the speaker cards and the player, and the
  lanes sit under the player on the right. Until now the transcript was
  squeezed under the lanes to a few lines. On a window narrower than 1280
  pixels the cards sit beside the player and the lanes in a band across
  the top, and the transcript runs full width under it with the rest of
  the height.

### Fixed

- The Speaker check ran with thinking on when the AI assistant's switch
  said so, and the model spent the answer room reasoning: every window
  came back cut off and the run found nothing after twelve minutes. The
  check answers without thinking whatever the switch says; its answer is a
  short list.

## v1.55.0, 2026-09-14

```
Models: unchanged
Database: migrates (0044: the Speaker check's runs and its corrections)
```

### Added

- **The Speaker check** (Phase 5 chapter 3). After a transcript lands with
  its speakers told apart, the AI assistant reads it in windows of about
  ten minutes and proposes the lines whose words show they were given to
  the wrong speaker: a question and its answer under one label, a person
  addressed by name answering under the asker's label. It proposes and
  never applies. Every proposal is checked by the app (a real line, a
  speaker already on the transcript, the label as shown) and waits on the
  Speakers page under **Suggested corrections**, each with the words, a time
  that plays the line, "Speaker 2, not Speaker 1", and the reason, with
  **Accept**, **Dismiss** and **Accept all**. Accepting moves the line as
  the number keys do, with the same audit row and the same Undo; a line
  that changed hands since the check is dismissed rather than applied. The
  check never adds or merges a speaker and never changes a word.
- **Check the speakers** on the Speakers page runs it on request, and the
  recording page's speaker strip shows a pill with how many corrections
  wait.
- **A Speakers page** in the Panel's Settings group: Speaker check (shipped
  Off), Speaker check runs (as each transcript lands, or overnight, when a
  check queued by day waits for the Vision window), Speaker check window,
  answer cap and time limit. The wording is the **Speaker check** template
  on the Templates page.
- Audit rows Speaker check queued, Speaker correction accepted and Speaker
  correction dismissed, and the AI assistant call for `speaker_check` with
  the windows and the corrections found; never a word of the transcript.
- `docs/research/speaker-check-probe.md` records the probe on the office's
  recordings that preceded the chapter.

## v1.54.2, 2026-09-14

```
Models: unchanged
Database: unchanged
```

### Fixed

- On a window 1280 pixels or wider, clicking a recording's row on the case
  page shaded the row and showed nothing: the rule that hides a row's
  details where they go to the pane on the right (My recordings, Clips) hid
  them on the case page too, which has no such pane. The type, Rename,
  Process again, Move to another case, Delete and the Vision buttons were
  unreachable there on a wide screen. The fold opens at every width now.
- The line above a case's recordings, with Enrich now for an Admin, went
  away once every video was marked for tonight. It stays: "1 video is
  enriched tonight", with Ask for it now and Enrich now.

### Changed

- The New summary form says plainly when the video is not yet enriched with
  vision and when it will be ("it is enriched tonight, between 20:00 and
  06:00"), and that Regenerate takes the vision in; a finished summary's
  card carries "Written from the transcript" as a pill rather than a
  fragment of its header line.

## v1.54.1, 2026-09-14

```
Models: unchanged
Database: unchanged
```

### Fixed

- Two videos sat at "Enriching now, about 5 minutes" with nothing running.
  The vision task can be taken up before the mark that queued it is
  committed, and it took the transcript for one with nothing to do. On its
  first go it now looks again in a few seconds, and the queue's minute
  sweep queues again any video left queued for two minutes with no task
  behind it.
- The Vision switch's help still spoke of the Moments tab.
- The case page's "not yet enriched" count took in an enriched video whose
  digest was stale.
- The transcript's "Following paused while you read. Resume" pill was six
  pixels tall and could not be read: its holder stretched it to no height.
  It keeps its own height now.

### Added

- **Process again** offers **Tell the speakers apart** in its box, starting
  as the recording had it, so a recording transcribed without the speakers
  told apart can be sent back with them, or the other way round. And where
  the recording page says Not diarized, a button, **Tell the speakers
  apart**, does the same in one press, after the upload page's own warning
  about speaker separation.

## v1.54.0, 2026-09-14

```
Models: unchanged
Database: migrates (0043: the Enrich with vision tick on a recording and a
batch, when a batch's second message went, and the Vision requests)
```

### Added

- **Vision on the office's terms** (Phase 4 chapter 5). The picture step of
  a video is called Vision on every page and is chosen with a tick on the
  upload page, **Enrich with vision**, whose starting position is an office
  setting. The office says when it runs: **as each transcript lands** (what
  v1.52.0 did, and the shipped position), **overnight** in a window of two
  server-time clock times, oldest video first, one at a time, or **only
  when asked**, when nothing runs until an Admin allows it. Under the two
  scheduled positions vision is offered only for a recording in a case,
  since a session's recordings are gone by night.
- **The case page's Vision column** in one family of words: Enriched with
  vision; Enriching now, 12 of 60, about 18 minutes; Enriching tonight (and
  how many are ahead of it, or that it was not reached last night); Requested
  now, waiting for an Admin; Not yet enriched with vision. **Enrich tonight**
  for anyone with the case, **Ask for it now** as a request with an optional
  line of why, and **Enrich now** for an Admin, on the line above the list
  and on each video's row.
- **Requests** at the top of the Panel's Vision page, with the asker, the
  case or video, the estimate and the line, and Allow or Decline with a line
  back; a count in the rail; every Admin with an address is mailed when one
  arrives, the asker when it is allowed and when the work is done.
- **A Vision page** in the Panel's Settings group holding every picture
  setting under its group (Vision, the descriptions, the scan, the record,
  the digest, the chat, the camera stamp, exports), moved from the AI
  assistant page with their keys unchanged. Moments is named **Vision**,
  Moments in answers **Descriptions reach summaries and chat**, and the
  Moment prefix Description. **Exports carry what the camera showed** (On)
  leaves the camera section out of the exports when Off.
- **Two mails for a case batch under a schedule**: the Batch finished
  message says the videos are enriched tonight, or when an Admin allows it,
  and that a second message follows; **Vision done** says they are ready.
  Three new templates on the Email page: Vision done, Vision requested,
  Vision allowed.
- **Before the vision**, under a schedule, a summary or a chat question is
  written from the transcript at once and the card says "written from the
  transcript"; once the video is enriched the card says "Regenerate to
  include the vision". A summary never starts the vision work under a
  schedule. As each transcript lands, the v1.52.0 rule stands.
- The engine gone during the night puts the video back to tonight rather
  than failing it. GIDEON's own maintenance nights are parked for a later
  chapter.

### Changed

- The audit row Video prepared is written as **Video enriched**; new rows
  Vision queued, Vision requested, Vision allowed, Vision declined.
- The batch page says "Enriching 3 videos with vision, about 40 minutes" or
  "3 videos are enriched with vision tonight, between 20:00 and 06:00".

### Withdrawn

- Three settings whose features v1.52.0 removed: Moment clip length, Look
  closer frame height, Look closer frames. A stored value is ignored.
- The case page's Prepare them now, replaced by the three buttons above.

## v1.53.2, 2026-09-14

```
Models: unchanged
Database: unchanged
```

### Fixed

- The case page's recordings list only changed when the page was reloaded.
  While any video is being prepared the page now refreshes each row's State
  and Prepared cells, and the line above the list, every fifteen seconds,
  and stops once nothing is preparing.
- The recordings table, wider since the Prepared column, ran under About
  this case and covered its buttons. It scrolls inside its own pane now;
  the Prepared pill wraps and the date stays on one line.

## v1.53.1, 2026-09-14

```
Models: unchanged
Database: unchanged
```

### Fixed

- A video being prepared read "5 of 4": a digest window that split made more
  parts than the plan had counted. The total now grows with the splits.
- A digest part cut off at its cap split only its own window, and the next
  window, cut to the same size from the same talk, was cut off too: ten
  calls thrown away on one fifty-minute video. A cut now splits the cut
  window and every later window no part has been made for, in one go.
- The player's one-frame-back and one-frame-forward buttons had each
  other's picture.
- A summary deleted while it waited for the video to be prepared was still
  written at the end, or failed the worker's job with an error. The wait
  ends when the summary is gone and nothing is written; the preparation
  itself finishes, since it is the transcript's.

## v1.53.0, 2026-09-14

```
Models: unchanged
Database: migrates (0042: the digest's splits, whether a part was cut off,
and the hash of the shipped wording a template took)
```

### Changed

- The Standard, Video and Body camera summaries are written as a memo a
  member of staff hands to an attorney: a summary paragraph, the people as
  the recording identifies them, what happened grouped by subject rather
  than minute by minute, the statements that carry weight, then the names
  and dates and the unclear stretches. Third person, past tense, a time only
  where a reader would want to check. A person is named, or given a role,
  only as the words give it; the People part says where. No closing section
  of points for the attorney: the memo ends at the facts.
- The digest is condensed in windows of about 4,000 tokens (12,000 before),
  one time per line, exact quotes only where the words carry weight, filler
  folded, camera lines only where they add what the words do not. A part
  that comes back cut off at its cap splits its window in two and the halves
  are condensed afresh; a one-line window still cut is kept and marked, and
  the Admin's fold under Details says which part and how many splits.
- The summary answer caps start at 800, 1,600 and 3,500 tokens (600, 1,200
  and 2,500 before), so a Detailed memo of a long recording is not cut off.
- A shipped template the office has not edited follows the wording of each
  new release by itself, its version rising as if reset. One the office has
  edited keeps its words, and the Templates page marks it "shipped wording
  changed" so Reset is a choice. Until now a built-in was made once and never
  followed a later release: the v1.52.0 Video summary never reached a server
  that had used the v1.43.0 one.

### Fixed

- The digest of a fifty-minute video stopped at minute four: each part hit
  its cap on timestamps and filler quotes and nobody was told. See the split
  rule above; the cut is recorded from now on.

## v1.52.2, 2026-09-12

```
Models: unchanged
Database: unchanged
```

### Fixed

- The Summary and Chat panels drew nothing since v1.52.0: the page script
  still named a helper the Moments tab took with it, the first draw threw,
  and the poll's error handler hid it. A summary written meanwhile was there
  all along and shows now.
- A summary asked for while the dialog had drawn nothing named no template
  and got the office's Default (the Standard summary) rather than the Video
  summary. The app now falls back to the template the page preselects for
  the recording, its type's or the Video summary, never the Default over it.
- A video's State pill said Ready while its picture was still being prepared
  and the Prepared column said Preparing beside it. The pill now says
  Preparing, and the batch card Transcribed, preparing, until the picture is
  done; Ready and Done mean ready for everything.
- A batch that went into a case carried the sign-out warning ("Your
  recordings stay until you sign out..."), which is not true of a case: the
  case keeps them. The batch page shows it only for a batch of the session.
- The Admin's fold, The digest and the descriptions (admins only), sat under
  the provenance list at the foot of Details, folded, where nobody found it.
  It is first in Details now, still folded.
- `./transcribe tidy`, and the tidy every upgrade runs after it starts the
  containers, freed no build cache on Docker's buildx 0.36: the filter's
  pattern was unquoted, so buildx read its first `|` as the end of the value,
  matched nothing and said nothing, and six torch installs (69 GB) sat on the
  root filesystem until an upgrade refused to build for want of room. The
  pattern is quoted now, and names each image's last build step, since a
  record is pruned only once nothing built on it remains.

## v1.52.1, 2026-09-12

```
Models: unchanged
Database: unchanged
```

### Fixed

- A video sat at "preparing" with the engine idle. The picture record thins a
  long span's frames to a fraction of a frame a second (sixteen frames over
  twenty seconds is 0.8), and the clip's cut rounded that to a whole number:
  zero, at which ffmpeg cuts nothing until the cut's time limit ends it, one
  span after another, every one of them failed. The fraction now goes to
  ffmpeg as it is.
- A preparation left part-way when a worker stopped (an upgrade restarts the
  workers) stayed "preparing" for good: the queue gave the job back, but the
  task left a transcript already marked running alone, and the spans left
  queued or running counted as taken. The task now takes such a transcript up
  again, and a preparation starts from the descriptions that stand, the spans
  the last attempt left queued, running or failed described afresh.

## v1.52.0, 2026-09-12

```
Models: unchanged
Database: migrates (0041: the transcript's preparation state and counts, and
the seconds a description and a digest part took)
```

Phase 4, chapter 7 (`docs/spec/SPEC-PHASE-4.md`): prepared videos, one
account, and the digest for Admins. The maintainer, on v1.51.0: "the intent
is getting lost"; the record and the digest are a foundation, not something
a person presses or reads, and the summary is "a narrative and executive
summary of the events" from both.

### Added

- **Prepared videos.** A video is prepared, its picture record complete and
  its digest current, by itself as its transcript lands (queued before the
  batch is looked at, waiting a minute at a time for the playback copy), on
  first use when a summary or a chat question comes first (the card says
  "Preparing the recording (12 of 60), about 18 minutes", and waits for a
  preparation already running rather than starting another), or on purpose
  from the case page, whose recordings list gains a **Prepared** column and
  **Prepare them now** for the rest. One audit row, **Video prepared**, with
  the descriptions and the parts made. The count and the time left come from
  what descriptions and digest parts have taken on this engine.
- **Wait times.** The batch page says, per recording, "preparing 12 of 60,
  about 18 minutes" or "prepared", and at the top, once transcribed,
  "Preparing 3 videos for summaries and chat, about 2 h 40 min", polling
  until they are done; the case page says the count and the time; the
  summary dialog says what preparing will do first.
- **The mail waits.** The Batch finished message goes only once the batch's
  videos are prepared, and gains {prepared}: "3 videos prepared for summaries
  and chat in 2 h 10 min; 1 could not be prepared."
- **One account.** The Video summary is an executive summary and the events
  in order as prose, from the words and the picture together, never saying
  which source a sentence came from; the body camera summary's timeline is
  one account too. A summary written from the digest is given the narrative
  rules in place of the camera rules: the guardrails stay (a person named
  only from the words, an object what the description saw, no legal
  conclusion, "not visible" reported), the two-source wording goes. The chat
  still says where a fact came from.
- **The digest for Admins.** Details shows an Admin, and nobody else, the
  digest's parts as the model wrote them, every description with its span,
  and the template versions that made them. The digest's instructions are a
  **Digest** template on the Templates page, editable and resettable.

### Withdrawn

- The Moments tab, Describe this moment, questions answered from close
  frames, Describe the whole recording, the summary dialog's Look at the
  picture first tick, the setting Summaries describe the moments first, the
  endpoints that made, edited, described again and deleted a moment, and the
  audit rows Moment edited and Moment deleted. Nobody presses anything on the
  recording page for the picture. Moments made before this release stay in
  the exports' What the camera showed section.

## v1.51.0, 2026-09-12

```
Models: unchanged
Database: migrates (0040: the digest's parts, the record's change points and
the camera's stamp on the transcript, the summary's digest count and stage;
the cues table dropped, the moment's cue text gone)
```

Phase 4, chapter 6 (`docs/spec/SPEC-PHASE-4.md`): the picture record, the
digest, and the camera's stamp. The maintainer asked to "make summarization
smart", read the first proposal and cut it back: cues out, no overlapping
descriptions, "smart optimization" throughout, nothing about the camera in
line with the transcript; then sent a stamped frame.

### Added

- **The picture record.** Describe the whole recording no longer describes
  on a clock. The picture and the sound are scanned once per transcript for
  where they change sharply (the scan of v1.40.0, kept, its change points
  now kept on the transcript), and the recording is cut at those points into
  spans that touch, never overlap, and cover it end to end: no span longer
  than **Picture record: longest span** (15 s, renamed from Describe at
  intervals: every), none shorter than **Picture record: shortest span**
  (3 s), at most **Picture record: most descriptions** (600), and a span
  already described is never described twice. Each span is described as
  itself, its frames thinned to at most **Picture record: frames per
  description** (16) so a long still stretch costs no more than a short busy
  one, with the previous span's description in hand and an instruction to
  say only what is new; a span where nothing changed comes back as one line
  beginning "Unchanged:". The summary dialog's tick starts ticked while
  anything is left to describe, and its line says the count, "up to" until
  the picture is scanned. **Picture record for summaries** turns it off.
- **The digest.** Made in the summary's lane after the record: the transcript
  cut into windows of about **Digest window** tokens (12,000) on line
  boundaries, each sent with the camera lines in it and condensed by one call,
  capped at **Digest part cap** (1,200), into numbered lines that say the span,
  (said), (seen) or (both), and what happened, exact quotes kept. Kept part
  by part with a signature of what each was made from, so the next summary
  remakes only the parts whose words or descriptions changed. The summary is
  written from the digest with the transcript beside it when it fits, and
  from the digest alone when it does not, so a long recording is never
  refused; the per-length caps on camera lines are gone. The chat is told the
  digest in place of the camera block, plus the descriptions whose spans hold
  the times the question names (**Chat: descriptions near an asked time**,
  6). The case chat reads each recording's digest after its transcript, and
  the digest alone when the case would exceed the hours ceiling or a
  transcript alone would not fit. Nobody reads a digest: Details says when it
  was made and from what; the summary's card says it was written from the
  digest; the chat's grounding line says the record it answers from. Audit
  feature `digest`, one row per part. **Digests** turns it off.
- **The camera's stamp.** When the record is first made, one frame two
  seconds in is read at the look-closer height with fixed instructions to
  transcribe the date, the time and the camera id burned into the picture,
  character for character, never guessing; a second frame a minute on checks
  that the clock moved on by that minute. Kept on the transcript, shown in
  Details, on the export's processing record and on the Moments tab, and
  told to the summary, the chat and the digest as the camera's clock, with
  the recording's own zero worked out so a time can be given as the time of
  day; the date goes as printed and is never reordered. Audit feature
  `stamp`. **Read the camera's stamp** turns it off.

### Changed

- **Gap between change points** (3 s; was Gap between scanned moments, 15 s)
  and the scan's two thresholds now hang on Moments rather than on the
  withdrawn media finder.
- The exports' What the camera showed section shows a span on a record's
  line; the summary's head reads "from the digest" when it was.

### Withdrawn

- **Cues.** The word finder (Find moments from the words), the cue rows and
  the Suggested moments list, the "Camera?" pill, Dismiss, the six finder
  settings, the Find moments template (an office's edited copy goes with
  it), the audit feature `moment_finder`, and the cues table. The scan of
  the picture and sound stays as the record's cut.
- **The camera among the transcript's rows.** The camera line under the
  nearest row and the row's describe button in the viewer, and the camera
  lines interleaved among the lines in the text and Word exports; the exports
  keep the What the camera showed section at the end, the transcript export
  gaining it.
- **Enough moments for a video summary** and the tick's count rule.

## v1.50.1, 2026-09-12

```
Models: unchanged
Database: unchanged
```

### Fixed

- **The word being said no longer breaks onto a line of its own.** Since
  v1.46.0 the stage's line being spoken was styled through a bare `now`
  class under the desk, and the word being said in the transcript carries
  that class too, so as the transcript followed along the underlined word
  took the box's layout: a line to itself, the rest of the line after it,
  and on a sound recording it vanished altogether. The stage's rules now name
  the box by its id.

## v1.50.0, 2026-09-12

```
Models: unchanged
Database: unchanged
```

The Speakers release: Phase 5, chapter 1 (`docs/spec/SPEC-PHASE-5.md`).
The maintainer asked for speaker management as "more of a suite", answered
the build's questions (a deliberate pass and a quick fix alike, naming the
voices first, a page of its own, the case's people first), and chose the
layout from the mockups: the line-up with lanes.

### Added

- **The Speakers page.** **Manage speakers** on the speakers strip opens
  `recording/<id>/speakers`, a page whose one job is saying who each speaker
  is. A card per speaker down the left, in the order they first spoke: the
  name or the engine's label, the role inside a case, named or unnamed, the
  engine's own label in small type, how many lines and how long talking,
  three **samples** (one from each third of the speaker's lines, the one
  nearest four seconds among those between two and eight, each playing that
  line on its own and stopping at its end), **rename** and **same person
  as**, and on an unnamed card the name box: inside a case the case's
  people first with their roles and "in N other recordings", then a new
  name with a **role picker** so a person made here takes a role at once.
  A card whose lines never overlap a bigger speaker's says "Never speaks
  while X does; see the lanes" with **Merge into X**.
- **The lanes.** Under the player, one lane per speaker across the whole
  recording with a block wherever they talk (lines of one speaker under a
  second apart drawn as one), the playhead through every lane, and the lanes
  as the only scrub bar: a press seeks, a block plays from its start, a
  speaker's name picks the card, and dragging one name onto another merges
  them. Zoom **all**, **2 min** and **30 s**, remembered in the browser; the
  narrow views follow the playhead. With more than six speakers, those under
  a minute fold into one "small speakers" lane. The picked card's samples
  show as ticks on its lane.
- **The Ledger under the lanes**, the viewer's own rows, filtered to the
  picked speaker with the line before and after each dimmed for context, or
  **Everyone**; Follow keeps the line being spoken in view under the
  viewer's band rule. On the line being spoken, **play** and **not this
  speaker**; the number keys 1 to 9 give the line to a speaker as the window
  did.
- **The head**: "N of M speakers named" with a bar, **Undo** with the last
  change in words, **Suggest names** under the AI assistant's rules with
  each suggestion landing on its card as "Probably X (Role), from 0:19:
  '...'" with Accept and Reject, **Open in a window**, and **Done**, which
  returns to the recording at the page's playhead.
- A rename or merge may carry a `role`, applied to a person made by it and
  never to one that exists; a role not on the Admin's list is ignored.

### Changed

- **The Speakers window is the Speakers page in a window.** The route
  `recording/<id>/window/speakers` shows the page with no Done; the
  recording's page follows it through the channel as before. **Tag
  speakers** on the strip is gone, replaced by Manage speakers. The window's
  own roster, nowbox and scrub bar are gone with it.

### Documents

- `docs/spec/SPEC-PHASE-5.md`: chapter 1, the page; chapter 2, voice prints,
  deferred, written as the reservation the page keeps (an empty "Sounds
  like" line on an unnamed card) and the five rules the release will have to
  meet. Phase 1's rule against embeddings and Phase 2's stand.
- `CONTEXT.md`: Speakers page, Lane, Sample, Voice print; the Speakers
  window entry rewritten. Pointer lines in Phase 1 (the Speakers window,
  Speaker suggestions) and Phase 2 (the viewer inside a case). The user
  guide's Speakers section.

## v1.49.0, 2026-09-12

```
Models: unchanged
Database: unchanged
```

### Fixed

- **Pop out video and the keyboard shortcuts overlay did nothing**, and
  Escape and ? threw in the page's script: their code sat between two
  sections the v1.46.0 rewrite replaced and went with them. Put back, with
  a test that they stay.
- **Follow mode bounced.** Every new line was scrolled to the centre with
  a smooth glide, so a column of short lines crept and bounced every
  second or two; and the "Following paused" pill took height when it
  appeared, so the transcript jumped by a line when it came and went. The
  transcript now moves only when the line being spoken has left the middle
  of the column, and the pill sits in a holder of no height.
- The chat's list of earlier chats was rebuilt on every poll; it is now
  rebuilt only when it changed, like the conversation.

### Added

- **Download all** on the Clips tab: one zip of the recording's ready
  clips with their excerpts and captions, once there is one. In a case it
  takes every collaborator's clips of the recording, as the tab lists them.
- **fold** at the end of the speakers strip folds it to one line with the
  count of speakers; the page remembers the choice.
- **A scrub bar** in the Speakers window, under the picture, to drag
  through the recording.

## v1.48.1, 2026-09-12

```
Models: unchanged
Database: unchanged
```

### Fixed

- **The upgrade's free-space gate read the wrong disk.** It measured the
  filesystem under Docker's root, which since the shared server's window
  of 2026-09-12 is a volume with 560 GB free, while the containerd image
  store, where a build's layers land, stayed on the root disk with 1 GB.
  The gate waved a v1.48.0 build through and the root disk filled mid
  build; the old containers kept running and the upgrade stopped where
  it should. The gate now takes the least free space among Docker's root,
  the containerd store and the root filesystem, so a build is refused
  when any of them is short.

## v1.48.0, 2026-09-12

```
Models: unchanged
Database: unchanged
```

### Changed

- **The Speakers window plays the recording itself.** The maintainer found
  it "a bit off" to tag voices in a window while steering the picture and
  the sound from another. The window now carries the picture, or the sound
  alone, with its own Play, back three seconds, five seconds either way,
  the clock, the speed, and the page's keys (Space, B, the arrows), so
  nothing else needs to be in view while tagging. Whichever of the page and
  the window you pressed Play in last has the sound; the other follows
  along, so the page's rows light as the window plays and Play on the page
  carries on from where the window paused.

## v1.47.0, 2026-09-12

```
Models: unchanged
Database: unchanged
```

### Added

- **A tab in its own window.** Open in a window, at the end of the tab bar,
  puts the tab shown (any but the transcript) in a window of its own and
  brings the transcript back on the page. The window follows the recording:
  the page tells it the time and the line being spoken, a citation or Play
  in the window seeks the page's player, a clip range typed there lights
  the timeline here, and anything described, saved or asked in the window
  shows on the page at once. With two monitors the words stay on one and
  the chat, the moments or the clips sit on the other. The tab shows as
  away while its window is open; press it to bring the window to the
  front. A window opens nothing the page does not offer.
- **The Speakers window.** Tag speakers, on the speakers strip, opens a
  window made for matching voices to names while the recording plays: the
  line being spoken at the top with its speaker, the speakers under it with
  a number key each, the count of their lines and a sample line. A number
  gives the line being spoken to that speaker, one line at a time, and the
  page's rows change as you go; rename, same person as (merge) and Undo are
  the viewer's own; play a line plays a line of that speaker; Space pauses
  and B goes back three seconds. The new one-line change writes the audit
  row "Speaker changed on a line", with no name, and Undo puts it back.

## v1.46.0, 2026-09-12

```
Models: unchanged
Database: unchanged
```

### Changed

- **The recording page is the stage and the work area**, chosen by the
  maintainer from four mockups after v1.45.0 showed that a picture in the
  same column as the tools takes its size from them. On a wide monitor the
  **stage** is a column on the left: the picture, the play controls under
  it, the line being spoken with its time and speaker, and Describe this
  moment; drag its right edge to make the picture bigger or smaller, from
  360 pixels to half the window, and nothing else changes shape. The **work
  area** is the rest: tabs along its top, Transcript, Clips, Summary, Chat,
  Moments, Details, one at a time, each taking the whole area, so Chat is
  never squeezed under a picture again. On a laptop the picture sits beside
  the title and the same tabs fill the screen below; a sound recording has
  no stage. The bottom sheet, its grip, Expand and Close are gone: both
  shapes of the page are one page.
- **The transcript reads like a court transcript.** The time, the speaker's
  name in a column of its own, the words, and the row's buttons at the
  right; when one person speaks several lines in a row the name is shown
  once; 16 px type. The speakers are stuck at the head of the Transcript
  tab so they never scroll away while a voice is being matched to a name.
  Names hidden take their column with them.
- **Marking a clip never changes the tab.** Any route (I and O, a drag on
  the timeline, clip start on a line, S, a typed time, Make a clip on a
  moment or a mark) fills the strip under the timeline with the range, its
  length, Preview, Save clip and clear. Save clip, New clip and Adjust open
  the Clips tab.
- A citation in a Summary or a Chat answer opens the Transcript tab and
  lights the line. D opens Details as before; the tab chosen is remembered.

## v1.45.1, 2026-09-12

```
Models: unchanged
Database: unchanged
```

### Fixed

- **The head of the Moments tab was squeezed to a sliver** on a wide
  monitor once a recording had many described moments. A tab's two panels
  sat in a grid with one flexible row, so the first panel (Describe this
  moment, Suggested moments) got only what the second (Described moments)
  left over, and with fifty moments that was nothing: the top edge of the
  button peeked over the Described moments heading. Latent since v1.42.0,
  seen on the first recording described throughout. The panels now stack
  at their own heights and the column scrolls as a whole; the Chat alone
  still fills the column so its box stays at the foot. The Clips tab had
  the same shape and the same fix.

## v1.45.0, 2026-09-12

```
Models: unchanged
Database: unchanged
```

### Changed

- **The recording page's rail is gone**, the first of the layout slices the
  maintainer asked for ("giving the main things more space to move"). The
  260 pixels it took from the words on every screen go to the transcript,
  now 1,040 pixels wide at most. What the rail held moves to where it is
  used: the search box into the header with its match count beside it; the
  speakers into a strip at the head of the transcript that scrolls with it,
  with hide at its end; the three exports into an **Export** menu in the
  header; the keyboard shortcuts, Process again and Delete this recording
  into a **More** menu, Delete last and red only inside the menu. Nothing
  is red at reading height, and New clip is the header's one coloured
  button. A menu closes on a click outside it, on a choice, or on Esc.
- **Pop out video** sits on the picture itself, beside its consequence,
  rather than in the header.
- **Each row's buttons** (edit, clip start, describe) sit in a column of
  their own to the right of the words instead of floating over them.
- **The tabs** under the picture (Clips, Summary, Chat, Moments, Details)
  are drawn as the case page's tabs, an underline rather than five boxed
  buttons, and the Bench column grows with the window: 400 pixels on a
  small monitor, 620 on a wide one, the grip's choice over both.
- The `No word timing` pill leaves the header: the Details panel says it,
  and the missing word underline shows it. The timeline's caption is one
  sentence; the picture's edge says it can be dragged when the pointer
  rests on it.

## v1.44.0, 2026-09-12

```
Models: unchanged
Database: unchanged
```

### Added

- **Back to the case.** A batch started from a case's Add recordings now
  offers **Back to the case** beside Ready now while it runs, and once it
  has finished the page counts down eight seconds and returns to the case
  by itself, with **Stay here** to stop it. What the batch made is on the
  case page, a refused recording with its reason included. A batch whose
  files went to several places, or to your own recordings, behaves as
  before.

### Changed

- **A clearer refusal for an incomplete video.** Two surveillance exports
  were refused as "could not be decoded" when the truth was that their
  index had never been written: the export or the copy was cut short, and
  no player anywhere could open them. The app now tells that case apart by
  ffprobe's own words, under its own reason class `incomplete_file`, and
  says what to do: play the file on your own computer, and if it will not
  play there either, export it again from the system it came from.
- **A duplicate refusal links to the recording it already is.** "You
  already have this file in your recordings as ..." names the recording as
  a link on the Batch page, so nobody hunts for it by title.

## v1.43.0, 2026-09-12

```
Models: unchanged
Database: migrates (0039, how many moments a summary drew on)
```

### Added

- **The video summary** (Phase 4, chapter 5). On a video with Moments on
  and Moments in answers on, the Summary tab's button reads **Summarise
  this video**, and the summary is written from the words and the described
  moments together. A new shipped template, **Video summary**, is
  preselected for a video without a recording type (a type still wins, so a
  body camera recording keeps its Body camera summary); it interleaves what
  was said and what the camera showed inside What happened, and adds a part
  **Seen but not said** for what the camera showed that nobody spoke about.
  The Body camera summary gains the same two things. The model is given a
  fixed set of camera rules whenever a camera block is present: two sources
  kept apart in every sentence ("the camera shows ..." for the picture, the
  line's time for the words); neither wins, and a disagreement is reported
  as one; a person is named only from the words; nothing is inferred from
  the picture, least of all a legal fact; only the listed times were looked
  at; and a camera fact earns a clause, not a paragraph. The summary is told
  how many camera lines to draw on for its length (5, 12, or 30) and to
  leave the rest out rather than list them; the camera block itself is
  thinned to a budget when an office's numbers make it too big, every asked
  and suggested moment kept.
- **The video-aware chat.** Chat answers from both feeds: asked what was
  visible at a time it uses the camera line nearest it within a minute, or
  says no moment has been described there and where to ask for one; asked
  for a legal conclusion (consent, arrest, a lawful search) it gives what
  was said and what the camera showed, with times, then says in one
  sentence that the conclusion is not something it can answer. The Chat
  panel's grounding line and its waiting line count the described moments.
- **The look-first line** in the summary dialog replaces the tick's caption
  with one of three forms: **Look at the picture first** with its cost in
  numbers ("15 descriptions, one every minute, one engine call each, about 5
  minutes. 4 moments are described already.") while intervals are left to
  describe; "The summary draws on the 23 described moments." when none are;
  and a line saying the office writes from the words alone when it hands no
  moments to answers. The tick starts ticked by a rule rather than a bare
  toggle: the office's toggle is On, something is left to describe, and
  fewer moments are described than **Enough moments for a video summary**,
  a new setting (10; 0 means always ticked). **Summaries describe the
  moments first** now starts On.
- **A camera citation** in a summary or a chat answer, a time that is a
  described moment's, is drawn with the camera glyph before it and the
  description as its hover title, so a reader sees at once that the fact
  came from the picture; the summary card's head says how many moments the
  summary drew on, and a summary remembers the number.

### Changed

- The model's camera block gains a legend line under its heading (one line
  per moment, in time order, times not listed were not looked at), and a
  line staff edited ends "(edited by staff)" in the block, so the heading's
  "a model's descriptions" is honest for every line. The exports are
  unchanged: their legend and provenance row already say so.
- The summary format line no longer carries the one sentence on the camera
  block; the camera rules replace it, and a part that asks for what the
  camera showed with no block given reads "No moments were described".

## v1.42.0, 2026-09-11

```
Models: unchanged
Database: unchanged
```

### Changed

- **The Moments tab is two panels**, as the Clips tab is, because the one
  panel was getting congested as chapters 3 and 4 added their presses to it:
  the first, Moments, has Describe this moment and, under **Suggested
  moments**, Find moments and Describe the whole recording together, each
  with a caption that says what it does and what it costs in numbers ("A
  description every minute, 23 in all for this recording, one engine call
  each") and a line under it that says what the press did ("7 lines
  suggested from the words.", "20 moments described across the recording.");
  then the suggestions, each now quoting the transcript line it was found on
  and saying sure, fairly sure, or unsure. The second, **Described moments
  (n)**, lists the Moments, with a foot line saying where they print. The
  state answer gains `cue_runs.intervals`, the interval and the count, so
  the caption, the confirm, and the summary dialog's tick can say the numbers.
- **The words on the page** read in the order a person works: the row's
  button says **describe** and opens a box that names the time, with
  Describe as its button; the Camera? pill on a suggested line is a button
  that says "Looking..." once pressed; a card says "from a suggestion" or
  "from the whole recording", "Waiting its turn..." while queued, and its
  Again button reads **Describe again**, or **Ask again** on a question, and
  waits while the Moment is being described; the Camera line under a row has
  lost its second coloured bar. Nothing was added and nothing hidden: every
  press is where it was, with its cost stated before and its result after.

## v1.41.0, 2026-09-11

```
Models: unchanged
Database: migrates (0038, the intervals' run and the summary's tick)
```

### Added

- **Describe the whole recording**, at the head of the Moments tab (Phase 4,
  chapter 4): a Moment every interval through the video, described one
  after another in a single lane of the assistant, skipping times already
  described, at most a set number spread evenly; the tab counts them as
  they land. Two settings: the interval (60 s) and the most (40).
- **Describe the moments first**, a tick on a video's summary dialog: the
  summary runs the intervals before it writes and then draws on what was
  seen, citing the camera's moments and saying "the camera shows"; the
  setting **Summaries describe the moments first** (Off) says how the tick
  starts. The summary's Word export ends with **What the camera showed**,
  every described moment with its time, under the camera legend.

## v1.40.0, 2026-09-11

```
Models: unchanged
Database: migrates (0037, Cues and their runs)
```

### Added

- **Find moments**, in the Moments tab (Phase 4, chapter 3). One press reads
  the whole transcript once and suggests the lines where the picture would
  add a fact, each with a reason: an object named or handled, a command
  that implies an action, an action narrated, a pointing phrase, a sudden
  change. Ordinary talk that happens to use such words is passed over,
  because the engine reads the context. With the second finder on, the
  picture and sound are scanned as well, without the engine: sharp changes
  of picture and raised voices or a bang. Each suggestion shows its time,
  kind, reason and source, with Describe and Dismiss; the reason rides on
  the Camera? pill. Nine settings, the Find moments template, the audit
  feature `moment_finder` and the row "Picture and sound scanned".

### Removed

- **The word-list cues** of v1.38.0. On the office's footage they flagged
  "what was that" and "on the ground" in ordinary talk far more often than
  a pointer at evidence; the maintainer: "too much general conversation".

## v1.39.0, 2026-09-11

```
Models: unchanged
Database: migrates (0036, a Moment may answer a question)
```

### Added

- **Ask about this moment.** The camera button on a line and Describe this
  moment now open one box: empty for a description, or a question about
  the picture, "is that a gun on the seat?". A question is answered from
  a few still frames at the camera's own detail (Look closer frames, 3,
  at Look closer frame height, 720 pixels) in a fixed shape: what is
  visible, what it is consistent with, and what cannot be told from the
  frames and why. The answer appears as a camera line with the question
  in front, everywhere a description would.
- **Make a clip** on a Moment's card marks its span in the Clips tool
  with the description as the note; a Clip with burned captions carries
  each Moment inside its span as a caption marked Camera.

### Changed

- **Descriptions are brief.** The shipped Moment template leads with the
  thing pointed at in one to three short sentences, concrete nouns and
  plain verbs, no restated setting; the answer cap ships at 250 tokens
  (was 400). A new **Moment style** setting brings back the full style.
  Asked for by the maintainer after the first Moments on the office's
  own footage: "meaningful explanations".

## v1.38.0, 2026-09-11

```
Models: unchanged
Database: migrates (0035, Moments: what the camera showed)
```

### Added

- **Moments** (Phase 4, `docs/spec/SPEC-PHASE-4.md`). On a video
  recording, the AI assistant describes what the camera showed at a chosen
  time: a camera button on every transcript line, **Describe this moment**
  in a new Moments tab for wherever the player is, and **Camera?** pills on
  lines whose words point at something ("look at that", "there's the"),
  listed as suggested moments and described only when asked. The app cuts
  about ten seconds of the playback copy around the time, shows it to the
  engine with the words spoken in it, keeps the description and deletes
  the clip. A description appears under its line marked Camera, in the
  Moments tab, in Details, and in the Word and plain-text exports with a
  legend; with **Moments in answers** on it reaches Summary and Chat as
  labelled camera lines. Edit, Again and Delete on each. Off by default:
  it needs an engine that takes video (the shared engine's Qwen3.8 does).
  Seven settings on the AI assistant page, the Moment prompt template on
  the Templates page, the audit row "AI assistant call" with feature
  `moment`, and the rows "Moment edited" and "Moment deleted", none
  carrying a word. Asked for by the maintainer: "when 'look at that' or
  'there's the drugs' is said, the model would look at the snip".
- **Every engine request carries priority 1**, as the box ledger's
  shared-engine paragraph asks of a client; GIDEON's line 17 is closed.
- **`llm_no_vision`**, a seventh reason class: an engine handed a clip it
  cannot read answers "This engine cannot look at video."

## v1.37.0, 2026-09-11

```
Models: unchanged
Database: unchanged (settings are rows in the Setting table)
```

### Added

- **The AI assistant's budgets are settings**, on the AI assistant page,
  each with the value the app was built with as its default: the answer
  caps (Chat; Summary Short, Standard, Detailed; Speaker suggestions), the
  thinking allowance, the three time limits, the chat history, the engine
  window, and the Case Chat's Reading size, Readings at once, two answer
  caps, and question time limit. An office tunes them to its engine and
  puts them back. Asked for by the maintainer after the shared engine's
  large model spent the whole thinking allowance thinking.
- **Reset to default on every number** on every settings page, beside the
  field while it differs from the default, and **Reset every number on
  this page** under the form. Both put defaults in the fields for the tray
  to carry, so nothing applies until Apply.

### Changed

- The specification's "never settings" line for the caps and time limits
  is overturned to that extent, recorded in the AI assistant and Case Chat
  chapters and the settings catalogue. Sampling stays in code.

## v1.36.6, 2026-09-10

```
Models: unchanged
Database: unchanged
```

### Changed

- **The chat's waiting sign is three dots fading in turn**, in place of one
  dot that grew and shrank. The single dot still shimmered on a light
  ground after the redraws were fixed in v1.36.2 and v1.36.3: a ten-pixel
  circle drawn at fractional sizes every frame flickers at its edge, and a
  dark dot on white shows it where a light dot on dark hides it. The new
  sign changes only its opacity, which the browser fades without redrawing
  the shape.

## v1.36.5, 2026-09-10

```
Models: unchanged
Database: unchanged
```

### Fixed

- **The tidy step's filtered prune did nothing in v1.36.4.** It went
  through the older `docker builder prune`, which takes the filter flag
  without a word and then prunes only the dangling records anyway. The
  step now goes through `docker buildx prune -a`, which reads the pattern
  the way `docker buildx du` does and, with `-a`, takes the records marked
  shared with the image store, which a plain prune keeps; with the filter
  it still touches nothing outside it. On the office's server that freed
  111.7 GB in one go, none of it any other project's.

## v1.36.4, 2026-09-10

```
Models: unchanged
Database: unchanged
```

### Fixed

- **The upgrade's tidy step now frees the build cache it made.** It ran
  `docker builder prune -f`, which removes only what buildx calls dangling,
  and the records that matter (the torch install, 11.5 GB per WhisperX
  build) are not dangling: nine of them sat on the server's root filesystem
  until it filled during the v1.36.3 upgrade, which stopped every container
  on the server. The step now prunes by the words this repository's own
  Dockerfiles leave in the records, and nothing of any other project's.
- **A build refuses to start on a nearly full disk**, with less than 40 GB
  free where Docker keeps its images, and says how to make room. A failed
  build stops the upgrade with the same message whether `--build` was given
  or not.

### Added

- **`./transcribe tidy`**: this app's old image tags and build cache records
  removed by hand between upgrades, with the free space before and after.

## v1.36.3, 2026-09-10

```
Models: unchanged
Database: unchanged
```

### Fixed

- **The chat's waiting dot still flickered in light mode.** v1.36.2 stopped
  the one-second redraw, but the page also polls the assistant every two
  seconds while an answer runs, and each poll rebuilt the chat body and
  restarted the dot's pulse; on a light surface the faint end of the pulse
  made every restart a blink. A poll that changes nothing now redraws
  nothing, and the dot never fades below half.

## v1.36.2, 2026-09-09

```
Models: unchanged
Database: unchanged
```

### Fixed

- **The chat's waiting dot flashed instead of breathing.** While an answer
  was on its way the chat redrew its whole body once a second to advance
  the seconds counter, and every redraw made a fresh dot whose pulse
  restarted from dim. The counter now advances in place, and the dot's
  pulse is slower and gentler. Found by the maintainer on the first day the
  assistant ran on the shared engine.

## v1.36.1, 2026-09-09

```
Models: unchanged
Database: unchanged
```

### Fixed

- **The rename box lists the case's people in the open.** Inside a case,
  clicking a speaker's name is meant to offer the case's people; the
  browser's own suggestion list did that, but it filters by the field's
  text, and the field holds the speaker's current name, so the list stayed
  empty until the name was cleared (the maintainer: "the dropdown isn't
  working"). The people are now buttons under the field: one click names
  the speaker, typing narrows the list, and a name that matches nobody
  makes a new person as before.

## v1.36.0, 2026-09-08

```
Models: unchanged
Database: migrates (0034, a transcript remembers its speaker changes)
```

### Added

- **Undo in the Speakers panel.** Renaming a speaker or merging two can be
  undone: the line under the names says what it would undo and puts exactly
  those lines back under their old name, one change at a time, newest
  first. Found by the maintainer, who merged the wrong two and had no way
  back.
- **Rename a recording** after the fact: the pencil beside the title in the
  viewer, and Rename on a recording's row under My recordings. The file
  keeps its own name.

### Changed

- **A call recorded in the app has two speakers, its two sides**, unless
  "Tell the speakers apart" is turned on under More options. Separating
  voices within each side of a Teams call split one person into several
  and filled the Speakers panel with cards. A meeting in the room still
  separates them, since the people buttons name the voices.

## v1.35.1, 2026-09-08

```
Models: unchanged
Database: unchanged
```

### Added

- **The microphone check** on the New recording page: a chooser naming the
  computer's microphones, a live level bar before Record, and a plain
  warning when nothing reaches the app for a few seconds, before and in
  the first seconds of a recording. The choice is remembered per computer.
  A Remote Desktop session can leave Windows recording from "Remote Audio",
  which carries no sound at the machine itself; the page names it when it
  sees it. Found by the maintainer, whose taskbar showed the microphone in
  use while the app's bar stayed flat.

## v1.35.0, 2026-09-07

```
Models: unchanged
Database: migrates (0033, the Interpreter's tables and fields are removed)
```

### Removed

- **The Interpreter**, built in v1.33.0 to v1.34.0, is withdrawn at the
  maintainer's decision: the office is not ready to take it on and does not
  expect it to be used much. The page, its settings, the door on the New
  recording page, and the media worker's place on the service's network are
  gone; the app is as it was at v1.32.4. A session recorded while it was on
  keeps its recording and its transcript; the translations under the lines
  and the turn rows are dropped. The chapter stays in the specification as
  deferred, and the two research notes stay, so the work can be picked up
  if the need appears.

## v1.34.0, 2026-09-07

```
Models: unchanged
Database: unchanged
```

### Changed

- **The Interpreter says whose turn it is.** One of the two buttons, Visitor
  or Staff, is always lit; tap yours and speak, and the lit column reads
  "Speak now" in its language. Nothing is guessed from the language heard
  any more, and the recogniser is told the language for every turn. The
  Turn-taking setting's choices are Tap (the default) and Hold.
- **Turns are cut from a rolling buffer** of the microphone's own samples,
  with half a second of lead-in, so the first syllable is never lost and the
  recogniser gets a clean clip. Before, a second recorder started at the
  onset and missed the start of every turn.

### Fixed

- **"Gracias" or "Thank you" whatever was said.** The recogniser makes those
  up from a short quiet clip. Such a result is now "nothing heard; please
  say it again", never a turn to translate.
- **A turn arriving while the service was away** (restarting, mid-upgrade)
  is asked again a few times before it is written off, instead of failing
  at once with "service unreachable".

## v1.33.1, 2026-09-07

```
Models: unchanged
Database: unchanged
```

### Fixed

- **Every turn in an interpreted session failed with "service_unreachable".**
  The media worker, which hears the turns, was not on the transcription
  service's network; only the main worker was. It is now.

## v1.33.0, 2026-09-07

```
Models: unchanged
Database: migrates (0032, a Session's Turns; a Segment's language and translation)
```

### Added

- **The Interpreter, text only** (Phase 3, chapter 3, first slice). With the
  new **Interpreter** toggle on (Features, under Live recording, and an
  engine configured), the New recording page offers a door to a Session
  between a staff member and a visitor who speaks another language. Each
  turn is heard by the transcription service the moment the person stops
  talking, on the fast lane when there is one, and translated by the engine
  a second or two later; the page shows both in two columns, the visitor's
  on the side facing them. Hold-to-talk buttons for a loud room, Type
  instead, quick phrases, a notice in both languages, and a language the
  app can hear for itself. The session is kept as a recording with a
  transcript in both languages, in the viewer and the Word export. Never a
  substitute for a certified interpreter, and the page says so. Voices come
  in a later release.
- **The Interpreter settings page**: Languages offered (Spanish at install),
  Turn-taking, Readback, Quick phrases, The notice.
- **Two research notes** behind it: which languages each tool covers, and
  the voice engine and its licences.

## v1.32.4, 2026-09-07

```
Models: unchanged
Database: unchanged
```

### Fixed

- The red of a failed row under Recorded here now comes from the theme's
  token alone, as every colour in the stylesheet must; v1.32.3 had written
  a fallback colour into the rule, which the stylesheet test refuses and
  which left the main branch's checks red.

## v1.32.3, 2026-09-07

```
Models: unchanged
Database: unchanged
```

### Fixed

- **My recordings refreshed itself every few seconds** when a recording
  under Recorded here had failed (for instance one that ended before any
  sound arrived), which closed the Send to dialog and everything else as
  soon as it opened. A failed recording now says why in its row and is not
  watched; a recording still on its way is watched as before, and the page
  reloads only when its state has actually changed.

## v1.32.2, 2026-09-07

```
Models: unchanged
Database: unchanged
```

### For the office that builds

- **The first Transcribe entry in the box ledger** (`docs/box-ledger.md`,
  section 12), answering GIDEON's eleven lines by number: the shared engine
  is the plan and the local engine is for testing only, off when not in
  use; CI is narrowed and image builds are gated; the repository is public
  since 7 September 2026; and Transcribe asks for a 40 GB line of host
  memory.
- **Memory limits that add up to that line.** The WhisperX service's limit
  drops from 32 GB to 12, the fast lane's from 16 to 8, the media worker's
  from 8 to 6, the worker's from 8 to 4, and the local engine gains a limit
  of 16 GB while it runs. Every one is a ceiling against a runaway; the
  working sets peak near 11 GB.
- **`./transcribe upgrade` keeps two tags of each image** and prunes the
  build cache it made, so old images stop piling up on the root filesystem.

## v1.32.1, 2026-09-07

```
Models: unchanged
Database: unchanged
```

### Fixed

- **Export to Word failed for a recording transcribed in stretches.** v1.32.0
  wrote the count of stretches into the transcript's provenance beside the
  per-run entries, and the exporter read it as a run. The count is no longer
  written there, and every reader skips anything that is not a run's entry,
  so a recording made under v1.32.0 exports too.

## v1.32.0, 2026-09-07

```
Models: unchanged
Database: migrates (0031, a Job may stay open for more Runs; a Run knows its stretch)
```

### Added

- **Transcription during the recording** (Phase 3, step five). A recording
  made in the app is transcribed while it records: every five minutes, and
  what came before a pause, is cut from the pieces already on the server and
  sent to the service at once, ahead of everything else; at Stop only the
  last stretch is left, so the transcript is ready about a minute later
  however long the meeting ran. Each stretch is transcribed at finished
  quality, the speakers are matched across stretches by their voices, and
  the taps name them as before. Nothing is shown before the transcript is
  whole; the page says "Finishing: about a minute". The Details panel says
  how many stretches there were. With the fast lane on, the stretches never
  wait behind an upload.

### For the office that builds

- A stretch of a recording still in progress asks the service for priority
  100, a recording that has ended 90, an upload 0.

## v1.31.1, 2026-09-07

```
Models: unchanged
Database: unchanged
```

### Fixed

- **The upgrade to v1.31.0 stopped on a server without the fast lane's two
  keys.** Compose reads every service's variables whether or not its profile
  is on, and the lane's were demanded rather than defaulted. They now
  default until `./transcribe fast-lane on` writes them, so the stack comes
  up as before. A server that hit this: run the upgrade again.
- CI keeps its Python packages between runs.

## v1.31.0, 2026-09-07

```
Models: unchanged
Database: migrates (0030, a Run remembers which copy of the service holds it)
```

### Added

- **The fast lane.** A second copy of the transcription service, beside the
  first on the same card, for what must not wait behind a long job: a
  recording made in the app today, and the pieces of one transcribed while
  it records and the Interpreter when they come. Same image, same model,
  its own state folder, about eight gigabytes of the card. The installer
  asks whether to turn it on; `./transcribe fast-lane on` and `off` do it
  later; the Status page has a Fast lane card and `./transcribe check` asks
  it. A lane that is on but not answering is not waited for. An office
  without one loses nothing but the waiting.

### For the office that builds

- `COMPOSE_PROFILES` in `.env` is now a comma-separated list (`llm`, `fast`),
  and the installer adds and removes each on its own. Nothing to change on
  an installed server.

## v1.30.1, 2026-09-07

```
Models: unchanged
Database: unchanged
```

### Changed

- **The Upload page chooses nothing for you.** The "What are these?" cards
  and their presets are gone. The page asks where the files go, when the
  office uses cases, and then takes the files; a plain transcript needs no
  settings. **Tell the speakers apart** (Diarize) is off until you turn it
  on, and while it is on the page says plainly that speaker separation is
  not always right and the labels are guesses until checked against the
  audio.
- **The Start page's upload door says a batch is fine**: one recording or a
  whole batch.

## v1.30.0, 2026-09-07

```
Models: unchanged
Database: unchanged
```

### Changed

- **The Clips page is My clips, organised by where each clip lives.** One
  table of every clip you saved, with a heading row for each case, one for
  Recorded here, and one for This session, the place you touched last on
  top. A clip made inside a case now shows here under that case's name as
  well as on the case's own Clips tab, and the heading opens that tab.
  Download all takes every clip on the page. Before this the page listed
  only the session's clips, so a clip made in a case seemed to vanish.

## v1.29.2, 2026-09-07

```
Models: unchanged
Database: unchanged
```

### Fixed

- **Captions burned into a clip now show.** The clip was cut after the
  captions were drawn, so the captions were timed for the start of the
  recording rather than the start of the clip and fell before it. The cut
  now seeks first, which is just as exact, faster, and lines the captions
  up. A clip made with captions before this release shows "Captions out of
  date" once its transcript is touched; making it again draws them.

## v1.29.1, 2026-09-07

```
Models: unchanged
Database: unchanged
```

### Fixed

- **The Upload page's case dropdown stayed inside its card**, and the batch
  settings no longer repeat the Add to case choice the "Where do they go?"
  cards already make. The box still appears for one file given its own
  settings, where it is the way to send that file somewhere else.

## v1.29.0, 2026-09-07

```
Models: unchanged
Database: unchanged
```

### Changed

- **The top bar reads Start, Cases, My recordings, Clips, Panel, Help.**
  Sign-in lands on the new **Start** page, which asks one question and
  offers **Upload files**, **Record now** (when the office has it on), and
  **Open a case** (when it uses cases). The Upload and Record tabs are gone
  from the bar; Start is the door to both.
- **My recordings is one page in two parts.** **Recorded here** is what the
  Record tab held: everything recorded at the desk, with Play, the memo or
  summary, Send to, Add to a case, and what colleagues have sent. **Uploaded
  this session** is the recordings table as before. Each part says how long
  it keeps things. Stop on a recording kept on its own lands here; the old
  Record tab address redirects here.
- **The Upload page asks what and where first.** Above the three steps,
  **What are these?** offers a card for each recording type the office lists
  (jail call, phone call, interview, body camera, hearing, meeting,
  dictation) and Something else; one click presets the speaker settings, and
  labels the recordings when they go into a case. **Where do they go?**
  offers This session only or Into a case, when the office uses cases. Step
  2 becomes "Anything else? (optional)". Done with these returns to Start.
- **The setting Record tab is now Record now** (same key; nothing to change
  on an installed server).

### For the office that builds

- **The Release workflow builds and publishes images only when the
  repository variable `PUBLISH_IMAGES` is `yes`.** While the repository is
  private its packages are too, so a server builds its own images and the
  two builds per tag spent a quarter of an hour of free minutes for nobody.
  The GitHub Release and its notes are made either way; without images the
  notes say to install with `--build`, and `./transcribe upgrade`, finding
  no digest record, already says the same. CI no longer runs a second time
  on a tag push.

## v1.28.1, 2026-09-07

```
Models: unchanged
Database: unchanged
```

### Changed

- **Stop lands on the Record tab.** A recording made from the tab now
  returns there when its transcript is ready, marked "Just recorded" on
  top, rather than opening the viewer; a recording made from a case still
  opens in the viewer beside its case. Every row on the tab gains a play
  button that plays the recording in place, so a person can check it is
  the right one before Write the memo and Send to.

## v1.28.0, 2026-09-07

```
Models: unchanged
Database: unchanged
```

### Changed

- **Send to attaches the recording too.** With Dictation by email on, the
  mail to a colleague carries the memo or summary as a Word file and the
  recording itself, up to the new **Largest recording attached** setting on
  the Email page (20 MB by default, since most relays refuse mail above 10
  to 25 MB). A larger recording is left out and the mail says so; the link
  opens it. The office decided this knowing the recording is the privileged
  thing itself; the recipient is always a colleague the directory knows.

## v1.27.0, 2026-09-07

```
Models: unchanged
Database: unchanged
```

### Changed

- **The Dictations tab is the Record tab, and it asks one question.** New
  recording opens on "What are you recording?" with three cards: a
  dictation (just you; the memo), a meeting or interview in the room (tap
  who is talking; an Interview summary), or a call or meeting on this
  computer (Zoom, Teams, a softphone, a jail call played there; the far side
  is its own side; a Meeting summary). Choosing a card sets everything, and
  Record is the next click; language, Translate to English, the recording
  type, and the computer's sound wait under More options. The tab lists
  everything recorded from it with its style, and the row's button reads
  Write the memo or Write the summary. Send to, Take back, Add to a case,
  Delete, and the retention rule are unchanged. The old addresses redirect.
- **A shipped Meeting recording type and Meeting summary template**: what
  was decided, who is to do what, questions left open, what each person
  said. The Features setting is named Record tab; the Send to mail reads
  "sent you a recording".

## v1.26.0, 2026-09-07

```
Models: unchanged
Database: migrates (0029_dictation: the Recording's dictation mark and clock, and the DictationShare)
```

### Added

- **Dictations, a tab of their own (Phase 3, step four).** With the new
  **Dictation** setting on (Features page, under Live recording), a
  Dictations tab is in the top bar: New dictation, talk, Stop, and when the
  transcript is ready **Write the memo** turns the words into the document
  dictated, by the shipped Dictation memo template, with the false starts
  taken out and nothing added. A dictation is kept on its own, past
  sign-out and outside any case, and can be added to a case afterwards
  from its row. **Send to** hands one dictation to one colleague, who sees
  it under Sent to you and is mailed that it is there; **Take back**
  removes it. The office's Retention period applies to each dictation on
  its own, from its last use, with the amber mark, the nightly digest's
  new "Dictations deleting soon" block, and no recycle bin.
- **Dictation by email** (Email page, off by default): the Send to mail
  carries the memo as a Word file. The one message the app sends that
  carries content, to a colleague the directory knows and never a typed
  address, as the maintainer decided for the office's legal assistants.

## v1.25.0, 2026-09-07

```
Models: unchanged
Database: migrates (0028_taps_and_marks: the speaker taps and the Marks)
```

### Added

- **Live recording, step three: who is talking, and the moments that
  matter.** The Record page lists the case's people and takes anyone else
  who will speak; while recording, tapping a person as they start talking
  names the transcript's speakers from those taps when it lands, on a call
  the microphone's side only, and a tapped person joins the case's people.
  **M**, or the Mark button, drops a mark at this moment with an optional
  word; the viewer's Details list every mark as a time that seeks the
  player, with Make a clip beside it. A mark's word never reaches an audit
  row or a message.

### Fixed

- **A live recording's length read as zero.** A file streamed from the
  browser carries no length in its header, so the queue estimate and the
  Word export had nothing to say; the length is now read from the prepared
  audio when the original has none.

## v1.24.0, 2026-09-07

```
Models: unchanged
Database: unchanged
```

### Added

- **Live recording, step two: the computer's sound.** Tick **Also record
  what this computer plays** on the Record page for a call or a meeting on
  the computer (Zoom, Teams, a softphone, a jail call played there). The
  browser asks which screen to share and the page keeps only its sound; the
  microphone becomes one side of the transcript and the computer the other,
  as the app already handles a two-channel call, so who said what comes out
  right without guessing. A meter for each; sharing stopped from the
  browser's bar leaves the microphone recording alone, and the details say
  from when. Edge and Chrome on Windows.

## v1.23.0, 2026-09-06

```
Models: unchanged
Database: migrates (0027_live_recording: the Recording's live facts and the Batch's mark)
```

### Added

- **Live recording, step one (Phase 3).** With the new **Live recording**
  setting on (Features page, under Folder management, off by default),
  **Record** sits beside Upload on the Cases page and beside Add recordings
  on a case's page. The page records from the computer's microphone, sends
  the sound to the server in pieces as it goes, and, at Stop, hands the
  recording to the transcription service ahead of every uploaded one; the
  page and the case row say where it stands in words ("2 recordings ahead,
  about 4 minutes") until the finished transcript opens. Never a draft.
  Pause cuts, the office's **Longest live recording** (Limits, three hours)
  stops it, and leaving the page ends it with what was sent. The Details
  panel and the Word export say it was recorded live. Audit rows: Live
  recording started, Live recording finished. Edge and Chrome on the
  office's computers.
- **The transcription service gains a priority** (service 0.2.0): an
  optional `priority` on a job, a higher number running first and equal
  numbers in arrival order, with position and minutes ahead counted under
  that rule. Every other job is unchanged at 0.

## v1.22.1, 2026-09-06

```
Models: unchanged
Database: unchanged
```

### Changed

- **A case has one door.** Clicking a case anywhere on its row opens the
  case's page, which is where its recordings, search, clips, speakers,
  chat and sharing are. The details pane beside the Cases table and its
  two buttons are gone; Keep sits on a row in its last days. Before,
  Open jumped into the viewer on the newest recording and the case page
  hid behind a quieter link, so people landed in a player when they
  expected the case. The viewer now shows the case's name beside its
  back arrow, which returns to the case page.

## v1.22.0, 2026-09-06

```
Models: unchanged
Database: migrates (0026_summary_template_types: the shipped templates' key, and the types a template is for)
```

### Added

- **Summary templates by recording type.** A Summary template can now be
  for one or more recording types, ticked on the Templates page over the
  Recording types list; none means any. In the viewer, a recording in a
  case with a type starts New summary on the template made for that type,
  listed first with the others still on offer, and the dialog says why. The
  app ships five such templates beside the Standard summary, one each for
  Jail call, Body camera, Interview, Phone call and Hearing, each Enabled
  from the first day, editable, and resettable to its shipped wording;
  Admins review them on the Templates page. Add template takes the ticks,
  and a new template appears in the viewer for its types at once. A type
  removed from the list stays on the templates that had it, marked so.

## v1.21.0, 2026-09-06

```
Models: unchanged
Database: migrates (0025_mail: the Email status row, and the Batch's tick)
```

### Added

- **Email notifications (Phase 2, chapter 8).** With a relay named in
  `.env` (the install asks; `./transcribe install-mail` asks again), the app
  sends plain-text mail through it: a nightly **retention digest** to every
  person with a case in its last days, their own and the ones shared with
  them; **a case shared with you** and **a case handed to you** at once;
  **your batch has finished** for a person who ticked the new box on the
  Upload page; and Operator mail to one IT mailbox: the cases whose owner
  has left, the backup reports, and the test message. Every message names
  things and never quotes content, is marked automatic, and is tried three
  times within thirty minutes before an "Email failed" row. Nothing waits
  for mail.
- **The Email settings page**: the Email notifications and Batch finished
  emails switches, the four templates with Reset to default, all greyed
  while mail is not configured, and Send a test message, which shows the
  relay's reply.
- **The email address** is the directory's `mail` value, refreshed at each
  sign-in and by the directory check, with an "Email address updated" row
  on change; the Users page gains an Email column, a No email address mark
  and filter, and an Email field for Local admins; the Status page an Email
  line and the count of people without an address; the Installation page
  the seven mail keys. `./transcribe check` sends a test message and counts
  the Sign-in group's members without a mail value.

## v1.20.0, 2026-09-06

```
Models: unchanged
Database: migrates (0024_share: the Share table)
```

### Added

- **Sharing (Phase 2, chapter 2).** With the new **Sharing** setting on
  (Cases page, under Folder management, off by default), a case's owner
  shares it with named colleagues from the case page. The Share dialog
  offers everyone who has signed in at least once and says, before the
  owner confirms, what the person will be able to do. A collaborator works
  in the case as the owner does: opens, plays, searches, exports, adds
  recordings, corrects, names speakers, asks for summaries and chats, saves
  clips; and may not share, rename, transfer or delete the case, nor throw
  away a recording somebody else brought in. A shared case sits in the
  collaborator's own Cases list marked "Shared by" and "New" until first
  opened; the owner's "Shared with" panel lists each collaborator with when
  they were added and last opened it, and Remove beside each. Recordings a
  collaborator adds count against the owner's space, which the Upload page
  and the Move picker show, and an upload over it is refused naming whose
  space is full. A collaborator's use moves the retention clock, they see
  the amber warning and may press Keep, and their own nightly digest will
  list the case under "Shared with you". Off hides every share and deletes
  none. New audit rows: Share granted, Share revoked; a collaborator's
  opening writes Recording opened with the owner as affected user.
- **Transfer.** The owner hands a case to a colleague from the case page;
  the new owner takes it over and the old one stays on it as a
  collaborator, and may leave. Writes "case reassigned" and "Share granted".
- **Leave this case**, for a collaborator who no longer needs it.

### Fixed

- **A reassigned case's new owner could not play what somebody else had
  uploaded**: the media gate asked who uploaded a recording and never whose
  case it was in. Every recording-level page now asks one question, whether
  the person is the uploader, a member of the case, or an Admin looking in.

## v1.19.8, 2026-09-06

```
Models: unchanged
Database: unchanged
```

### Fixed

- **The Restore drill loaded its dump into a database that already had
  one.** The teardown emptied the drill folder with a star after its name,
  and that star is expanded by the shell of whoever runs the drill, who may
  not look inside a folder that is the app's account's alone; so it expanded
  to nothing, removed nothing, and every drill built on the last one's
  leftovers, including a database already loaded. The folder is now emptied
  by root, before the drill as well as after it, and a test keeps the star
  out.

## v1.19.7, 2026-09-06

```
Models: unchanged
Database: unchanged
```

### Fixed

- **The Restore drill failed at migrate**, three ways at once, all in the
  throwaway project and none touching the live app. The app reaches its
  database by an alias the drill's network did not carry; the drill called
  its management commands as `python manage.py`, which the image's entrypoint
  took as a command named "python"; and the throwaway database had no role
  for the app to connect as, since a dump carries the database and never the
  cluster's roles. The drill now keeps the alias, calls commands by name, and
  makes the app's role before migrating, as the web container does at every
  start. A failing step prints its last lines instead of nothing.
- **A drill that restored nothing would have passed.** A missing manifest
  read as an empty one, and an empty manifest had nothing to disagree with.
  A manifest that is missing or names no tables now fails the check.

## v1.19.6, 2026-09-06

```
Models: unchanged
Database: unchanged
```

### Fixed

- **The Restore drill's Postgres never came up.** The drill made the folder
  for its throwaway database the way it makes every other drill folder, for
  the app's account alone; but Postgres runs as its own user inside its
  container and could not enter it. The folder is now root's at 0755, as
  Docker would have made it, and when Postgres fails to start the drill
  prints its last log lines instead of waiting in silence. Found on the
  second drill against the office's store, which restored the Snapshot and
  stopped there.

## v1.19.5, 2026-09-06

```
Models: unchanged
Database: unchanged
```

### Fixed

- **The first real Restore drill restored the Snapshot and then said it had
  no dump.** Everything under the drill folder belongs to the app's account,
  and the script looked for the restored folders as the person running it,
  who is not allowed to see inside; so the dump was never moved into place.
  `./transcribe restore-drill` and `./transcribe restore` now make every such
  check through sudo, and a test keeps a bare check off those paths. The
  same fault would have stopped a real restore at the same step. Found on the
  first drill against the office's store, whose restore of 3.6 GB took 33
  seconds.

## v1.19.4, 2026-09-05

```
Models: unchanged
Database: unchanged
```

### Fixed

- **The first real backup could not read the two environment files**, which
  belong to the installer's account, and mounting the secrets folder whole
  would have carried the repository password and the store's key into the
  repository. `./transcribe backup` now stages a copy of the configuration
  into the backup folder just before the Snapshot, owned by the app's account
  and without the two backup secrets, and that copy is what the container
  reads. Found on the first Snapshot against the office's store, which
  otherwise carried 3.6 GB in 34 seconds.

## v1.19.3, 2026-09-05

```
Models: unchanged
Database: unchanged
```

### Fixed

- **`./transcribe install-backup` emptied the three backup secrets.** The step
  that makes sure the files exist tested for them as the person running the
  command, who cannot see inside the app account's secrets folder, took all
  three for missing, and wrote empty files over them. It tests through sudo
  now and never touches a file that exists. Found on the first real run; the
  key was safe in its owner's home and nothing had yet been encrypted with the
  password.

## v1.19.2, 2026-09-05

```
Models: unchanged
Database: unchanged
```

### Fixed

- **`./transcribe check` stopped silently after "key-only sign-in works".**
  Under the script's strict mode a `grep` that finds nothing returns failure,
  and the root-listing test's assignment aborted the whole command. Every such
  assignment in the backup commands now treats an empty result as an answer.
  Also: a directory Docker leaves where the container's passwd file goes is
  cleared before the file is written.

## v1.19.1, 2026-09-05

```
Models: unchanged
Database: unchanged
```

### Fixed

- **Key-only sign-in to the store failed from the backup container.** Two
  causes, found on the first real `./transcribe check` against a Synology
  store. ssh will not run as a user its passwd file does not know, and the
  container runs as the app's account, which Alpine's file does not list
  ("No user exists for uid"): `./transcribe` now writes a one-line passwd file
  for the container before every restic run and mounts it. And a key the
  install generated was written without its final line break, which ssh calls
  no key at all: it is copied as a file now. The install also stops to ask
  before making a new key when none is in place, so an office whose store
  already knows a key places that one instead of getting a second the store
  has never seen.

## v1.19.0, 2026-09-05

```
Models: unchanged
Database: migrates
```

Migration 0023 adds the Backup's status row. The app image gains nothing;
restic runs from its own image behind the `backup` profile.

### Added

- **Backup and restore**, the Cases release's chapter 9. Every night at
  `BACKUP_TIME` a host timer runs `./transcribe backup`: one consistent dump
  of the database, a manifest (release, migration, a row count per table, a
  checksum per file under cases/), and restic carrying the dump, cases/ and
  the configuration to an encrypted, deduplicated repository over SFTP on
  the office's backup store, keeping `BACKUP_KEEP_DAYS` nights there and
  `BACKUP_LOCAL_DUMPS` dumps on the box. Sundays the repository is pruned and
  a tenth of its data checked; the first Sunday of the month
  `./transcribe restore-drill` restores the newest Snapshot into a throwaway
  project beside the live one, checks it against the manifest, records the
  result in the live app, and tears it down. `./transcribe snapshots` lists
  the nights; `./transcribe restore <id>` puts one back on the same or a
  fresh server, after saying what is lost and waiting for the word RESTORE,
  and ends with the after-restore step: everybody signed out, every
  workspace discarded, in-flight case jobs failed as `restored` with a
  Retry, the outage recorded as an Off spell, the audit chain checked, and
  the report written as "Restore completed". The Status page gains the
  Backup line (red when off, failed or 26 hours stale; amber while the first
  copy is to come or a drill is late), the Installation page its rows, the
  audit log the rows Backup ran, Backup failed, Backup overdue, Restore drill
  ran, Restore drill overdue and Restore completed. `./transcribe install`
  asks for the target and the Operator address, makes the key and the
  password when there are none, records the store's host key, makes the
  repository and writes the timers; `./transcribe check` gains eight tests
  against the store. The admin guide gains the Backups chapter, the store's
  side for a Synology-class device, and the restore runbook; the install
  guide its step and keys. Operator mail waits for the Email chapter; the
  Status page and the audit log say everything meanwhile.

## v1.18.0, 2026-09-05

```
Models: unchanged
Database: unchanged
```

### Changed

- **Page pass two: Cases, a case, Clips, the Recycle bin, the Panel and the
  guides**, the last of the five releases of the finish. A clip's span reads
  as two clocks and its length in words, "00:12:04 to 00:13:40, 1 min 37 s",
  in the table and the details, instead of raw seconds. The instruction lines
  under the Cases and Clips tables are first-time hints with Got it. The
  Panel's Users table folds the display name and directory address under the
  username and the Admin's source under the role, seven columns instead of
  ten, so it fits beside the Create Local admin pane without a scrollbar. The
  case page, the Recycle bin, the rest of the Panel and the guides needed
  nothing beyond what the foundations, the dialogs, the empty states and the
  hints had already given them.

## v1.17.0, 2026-09-05

```
Models: unchanged
Database: unchanged
```

### Changed

- **Page pass one: Upload, Recordings, Batch and the viewer**, checked against
  the finish at desk and laptop widths in both themes. The Upload page's
  settings say one sentence each ("Tells the speakers apart and labels each
  line. It is sometimes wrong, so check the names against the audio."), the
  list of file types folds behind "Which files", and the foot no longer
  repeats the standing line. The Batch page's tally names only the states
  there are, so "1 transcribing · 2 done" rather than a row of zeros.
  Checkboxes and radios take the accent colour and sit on the text's
  baseline. Recordings and the viewer needed nothing beyond what the
  foundations, the dialogs and the hints had already given them.

## v1.16.1, 2026-09-05

```
Models: unchanged
Database: unchanged
```

### Fixed

- **The logo on the sign-in page was small, and dim on the dark theme.** The
  first office to upload one has a wide mark drawn for a white page, and the
  card boxed it into 110 pixels. The card is wider when there is a logo, the
  logo takes the card's width up to 230 pixels tall, and on the dark theme it
  sits on a white plate so its colours read as they were drawn. The exports
  were right already.

## v1.16.0, 2026-09-05

```
Models: unchanged
Database: migrates
```

Migration 0022 adds the office logo's table. Nothing on disk changes.

### Added

- **The office's own face.** The Panel gains an **Appearance** page. An Admin
  uploads the office logo there, a PNG or JPEG up to 2 MB, and it appears
  large on the sign-in page at once, with the **Office name** under it and
  the app's name under that. **Logo on Word exports**, Off by default, puts
  the logo at the head of every export's cover, above the title, with the
  office name in grey beneath. The logo is kept with the app's own data, so a
  backup carries it, and is served by the app itself to the sign-in page;
  uploading and removing are audited, the image never is. Replace and Remove
  sit beside the preview.
- **The front door.** The sign-in page is one calm card: the logo or the
  app's mark, the names, two fields and one button, and the line "Your office
  sign-in. Nothing you upload leaves this building." where no notice is set.
- **Titles.** Every browser tab reads where you are, then the app's name:
  "Sign in · Gideon Transcribe", "Ramirez · Gideon Transcribe".

## v1.15.0, 2026-09-05

```
Models: unchanged
Database: unchanged
```

### Changed

- **The app asks in its own words.** Every browser pop-up is gone. Deleting,
  cancelling, merging, clearing, emptying the bin, resetting a template,
  blocking a user and the rest now ask in the app's own dialog: a plain
  title, the consequence in a sentence or two, the safe choice first and the
  action last, red when it destroys. Renaming a speaker or a clip asks in the
  same dialog with a field. Copied, Renamed and the other quiet confirmations
  are a toast for two seconds; a refusal that needs no decision is a toast
  too, marked as a problem.
- **Empty pages say what they are for.** Recordings, Cases, Clips, a case's
  recordings and clips, the Recycle bin and an empty audit search each show
  one empty state with the one thing to do, instead of a bare heading.
- **Instructions become hints.** The paragraphs that told you how to use the
  Speakers panel and the tables are first-time hints with Got it, remembered
  in your browser; the bar of the viewer's bottom panel no longer carries a
  sentence of instructions. The words on the working pages are for work.
- **Plainer messages.** A recording that will not play says so in one
  sentence, with the detail behind "Details". The standing line reads "Your
  recordings stay until you sign out, or 12 hours after you stop working."
  The assistant's failure lines lose the capital letters and the jargon.

## v1.14.0, 2026-09-05

```
Models: unchanged
Database: unchanged
```

### Changed

- **The foundations of the finish.** One visual language on every page,
  approved as the first of five releases. The app ships its own typeface,
  IBM Plex Sans with IBM Plex Mono for times and counts, under the SIL Open
  Font License, so it looks like itself on every desk and fetches nothing from
  outside. The colour tokens gain a slight blue cast, a soft form for every
  state, and a hover for the accent; the dark palette is the same roles, not
  an inversion. Type is one of four sizes instead of nine. There are four
  buttons in three fixed heights, so a row of mixed buttons lines up; one
  shape of pill whose colour is the state, with a dot for anyone who does not
  see the colour; table headings in small capitals; a visible focus ring on
  every control; motion of 120 ms and none for anyone whose system asks for
  none. One set of line icons, drawn in a sprite included on every page,
  replaces the typewriter glyphs that rendered differently on every machine,
  and the brand mark beside the wordmark is the favicon's waveform. A
  recording in the queue now wears the working colour like one being
  processed again. Nothing moves; every page picks the finish up at once.
  Rule 31 in the Phase 1 chapter of rules records it.

## v1.13.1, 2026-09-05

```
Models: unchanged
Database: unchanged
```

### Changed

- **The starter questions are the office's own.** The built-in questions an
  empty chat offered in v1.13.0 are withdrawn. In their place the Templates
  page gains two lists, **Chat starter questions** and **Case chat starter
  questions**, one question per line, empty by default: an empty chat offers
  chips only when an Admin has written some, and otherwise opens with its
  grounding line and its box alone. Saving writes the ordinary Setting
  changed row and applies at once.

## v1.13.0, 2026-09-05

```
Models: unchanged
Database: migrates
```

Migration 0021 adds one column to the Case Chat's turns. Nothing on disk changes.

### Changed

- **Chat, made natural.** The viewer's Chat panel and the case page's Chat
  tab are now one component, drawn the same in both places, and made for a
  person who has never used it. An empty chat opens with starter questions
  as chips and a line saying what the assistant reads. Your questions sit on
  the right, answers on the left as cards with their time; answers render
  their lists, bold and headings, with Copy under each. A citation is a play
  pill (▶ 12:45, or ▶ Jail call 2, 12:45 on a case): hover shows the line it
  points to, a click plays from there and lights that line in the transcript.
  While the assistant reads, a pulse, the reading line, an honest expectation
  ("usually 5 to 20 seconds"; "Part 2 of 4 read" on a case in parts) and the
  seconds elapsed. A failed answer offers Try again in both places; a
  cut-short one says what to do. Earlier chats are a list with their names,
  when they started and how many questions; New chat stands apart. The
  conversation follows new answers only while you are at the bottom. Enter
  asks, Shift+Enter makes a new line, and the box grows as you type. The AI
  notice is one quiet line. Inside a case, the viewer's chat links to the
  case's Chat tab: "Ask about the whole case instead".
- **Expand, on a laptop.** The bar of the bottom panel gains Expand, which
  gives the open panel the height the window allows, and Shrink to go back.

## v1.12.0, 2026-09-05

```
Models: unchanged
Database: migrates
```

Migration 0020 adds the Case Chat and its turns. Nothing on disk changes.

### Added

- **The Case Chat.** A case's page gains a **Chat** tab whose ground is the
  whole case: every recording with a transcript, read whole, as the case
  stands when the question is asked. A small case is one engine call, like a
  recording's Chat; a large one is read in parts, two at a time, and one
  combining call writes the answer from the part answers, with the tab saying
  "Reading 40 transcripts in 4 parts. This takes a few minutes." Nothing is
  indexed or kept between questions. The case's people go ahead of the talk
  with their roles and never their notes, and each transcript opens with a
  header line naming the recording, its type, upload date, length and nature.
  A citation names the recording as well as the time, "Jail call 2 at
  00:12:45", and opens that recording in the viewer at that moment; one whose
  recording has left the case is marked "(recording removed)". Recordings
  still transcribing or failed are skipped and the answer says so at the top.
  The chats belong to the case, are listed newest first and named from the
  first question, export to Word with the case's cover facts and the
  recordings read, and count in the case's Delete confirmation. Asking is
  activity for the retention clock; deleting a chat is not. This is the Cases
  release's Case Chat chapter, shipped early; its amendment records the
  build's decisions.
- **Three settings.** **Chat across cases** on the AI assistant page (On by
  default, under the master switch, independent of the viewer's Chat toggle)
  turns the tab on and off and keeps the chats. **Case chat: most hours of
  talk per question** on the Limits page (120 hours, 6 to 600) is the ceiling
  one question may read; over it the question refuses with the figures. The
  **Case chat** prompt template joins the Templates page, editable with Reset
  to default, version 1.
- **Reason class `llm_case_too_large`**, and `llm_too_long` now also names the
  one transcript that would not fit a reading even alone. The audit log gains
  the `case_chat_turn` call, metadata only: transcripts read, readings used,
  model, host, template versions, tokens, duration and outcome.

### Fixed

- **The open chat's name was invisible.** In the viewer's Chat panel, and so
  in the new tab, the selected thread button was filled with the accent colour
  and its text was the accent colour too. It is outlined now, and readable.

## v1.11.1, 2026-09-05

```
Models: unchanged
Database: unchanged
```

### Changed

- **The engine has three plain states: the Local engine, a shared engine, or
  none.** `./transcribe engine local off` used to stop the container and leave
  the app pointed at it, so every user saw greyed Summary and Chat buttons
  saying the assistant was not available and the Status page reported it
  unreachable. Off now means none: the panel's Engine address and Model name
  are cleared and the AI assistant toggle is turned off, through the same
  checks and audit row as the panel. `./transcribe engine`, for a shared
  engine, now asks for the engine's address and model name and writes them
  into the panel, as `local on` already did for its own, and stops a running
  Local engine in the same step so it does not hold the card for nothing. The
  install and admin guides say so.

## v1.11.0, 2026-09-05

```
Models: unchanged
Database: migrates
```

Migration 0019 adds the Person table. Nothing on disk changes.

### Added

- **People and the Speakers tab.** Inside a case a name means a person: every
  speaker in the case's recordings given the same name is one person, with a
  role and notes. The case page gains a **Speakers** tab that lists them, where
  each appears (links that play from their first words), **Add person**, and
  under each row **Rename everywhere**, a role and notes to **Save**, **Merge
  into** and **Delete person**. Below, **Unnamed speakers** lists the
  recordings still to work through. Naming a speaker in the viewer, accepting
  a suggestion or moving a recording in makes or joins a person. This is the
  Cases release's People chapter, shipped early because Suggest names needed
  it; the chapter's amendment records the build's decisions, the main one that
  the name is the link and there is no separate person column on a segment.
- **The viewer's rename box, inside a case.** Clicking a speaker opens a box
  under the list that offers the case's people as you type, each with their
  role and how many recordings they are in, and says it changes this recording
  only, with a link to the tab for renaming everywhere. Each speaker's role is
  a small badge after the name, and the Word export's Appearances table fills
  its Role column inside a case. In the Workspace nothing changes.
- **Speaker roles**, a list on the Cases settings page (Defendant, Witness,
  Victim, Officer, Attorney, Interpreter, Interviewer, Caller by default).
- **Evidence-first Suggest names.** Before asking the engine, the app finds
  the self-introductions ("this is Detective Ruiz") and forms of address
  ("Thanks, Maria") in the transcript and sends them with their line numbers,
  along with the case's people first in the Known names line and the office's
  roles. A suggested name is kept only when some evidence line carries it; a
  role needs none. The suggested pill shows the role when the name is a person
  in the case. The research behind this is `docs/research/speaker-suggestions.md`.
- **Speaker suggestion method**, a choice on the AI assistant settings page
  with one method today, "evidence". It is the extension point the maintainer
  asked for: better methods, from more capable models or new pipeline tools,
  join the list as they are built and are chosen there, while the Speaker
  suggestions toggle turns the whole feature off whichever method is chosen.

### Fixed

- **The case page's Speakers column counted "Speaker 1" as a named speaker.**
  It looked for the engine's raw labels, which the app never stores as
  names; it now uses the app's own rule for what a label is.

## v1.10.6, 2026-09-05

```
Models: unchanged
Database: unchanged
```

### Changed

- **Speaker suggestions starts Off.** The feature stays, with its toggle on
  the AI assistant settings page, but a new install (and an install that
  never touched the toggle) no longer offers Suggest names until an Admin
  turns it on. The first trials against the small Local engine did the job
  badly, and the reading behind the decision, with what would make it better
  and why voice biometrics are not the answer, is in
  `docs/research/speaker-suggestions.md`. Chat and Summary stay On by
  default. The settings catalogue and the AI assistant chapter carry the
  amendment.

## v1.10.5, 2026-09-05

```
Models: unchanged
Database: unchanged
```

### Fixed

- **Suggest names failed with "an answer the app could not read".** Under
  strict output shaping the small model repeated entries until the answer hit
  its cap and the JSON was cut off, twice. The schema now allows at most one
  entry per unnamed speaker and bounds every string, a cut-off answer is
  salvaged by keeping the entries that were finished, and the cap rises from
  1,000 to 1,500 tokens. Found on the second Suggest names against the Local
  engine.

## v1.10.4, 2026-09-05

```
Models: unchanged
Database: unchanged
```

### Fixed

- **Suggest names offered speaker labels as names.** The model answered
  "Speaker3" where it had nothing to go on, and the app's checks, which stop
  unknown, low confidence and names already held, let a label through. A
  suggestion whose name is a label in any spelling (Speaker 3, SPEAKER_02,
  Side 1 Speaker 2) is now dropped, and the answer format the app adds to
  every suggestions call now says what is wanted: a name when one is spoken,
  otherwise a role (Officer, Caller, Suspect, Witness and the like) worked out
  from what the speaker does, with unknown only when even a role cannot be
  told, and never a label. Found on the first Suggest names against the Local
  engine.

## v1.10.3, 2026-09-05

```
Models: unchanged
Database: unchanged
```

### Fixed

- **An empty answer with "The answer was cut short" when thinking was on.** With
  "Let the model think before answering" On, the model's thinking was billed
  against the same answer budget, and a small model's thinking alone used all
  of it, so Summary and Chat came back empty and marked cut short. Thinking
  now gets its own room on top of the answer's cap, 8,000 tokens, and a call whose whole
  budget still goes on thinking fails with a plain line saying so and what to
  do, rather than an empty summary. The admin guide says to leave the setting
  Off for a small Local engine, and that the engine's first request after a
  start is slow while it warms up. Found on the first trial of the assistant
  against the Local engine.
- **`./transcribe check` said no engine token was stored when one was.** Since
  v1.2.2 the check asked for the token file through a helper miscalled with
  `-s` handed to `sudo` rather than to `test`, so it answered "no" whenever
  sudo had no cached password. It now asks through the same helper every
  other secret is looked for with. The engine itself was never affected.
- **`./transcribe engine local on` no longer prints the worker's start-up
  chatter** twice around the two lines that matter, the settings it moved.

## v1.10.2, 2026-09-05

```
Models: unchanged
Database: unchanged
```

### Fixed

- **The Local engine stopped after warming up.** The model keeps a fixed
  state for every conversation in flight, and vLLM's default room for 1,024
  of them does not fit in the engine's share of the card: "max_num_seqs
  (1024) exceeds available Mamba cache blocks (409)". The app never has more
  than four calls in flight, so the engine is now told to hold eight, which
  also leaves more of its memory for the transcript itself. Found on the
  first start of the Local engine on the office server.

## v1.10.1, 2026-09-05

```
Models: unchanged
Database: unchanged
```

### Fixed

- **The Local engine died before loading its model.** vLLM runs as the app's
  own account, as every container does, and that account has no home folder
  inside the image; vLLM writes its caches under the home folder, tried
  `/.cache`, was refused, and stopped with "Model architectures failed to be
  inspected", which hid the permission error underneath. The service now has
  its home on the models volume it already owns. Found on the first
  `./transcribe engine local on`; the upgrade restarts the engine with the
  fix, and the profile and settings from `on` are kept.

## v1.10.0, 2026-09-05

```
Models: unchanged
Database: unchanged
```

### Upgrading to this one

Nothing migrates and no model changes. The Local engine stays off until an
Admin turns it on; an office already pointing at a shared engine sees no
change. `LLM_LOCAL_MODEL` and `LLM_LOCAL_GPU_FRACTION` gain new defaults in
`.env.example`; an existing `.env` keeps its own values until `engine local
on` asks.

### Added

- **The Local engine, on or off.** `./transcribe engine local on` starts a
  small language model on this server for the AI assistant, beside the
  transcription service on the same card: it shows the cards, offers the
  least busy one, asks the model and the share of the card's memory the
  engine may take, writes a token when none is stored, starts the engine and
  points the Panel's Engine address and Model name at it. `./transcribe
  engine local off` stops it and frees the card. `./transcribe check` reports
  the engine's health. The default model is `Qwen/Qwen3.5-4B`, chosen in
  `docs/research/local-engine-model.md` against the office's rule that the
  engine with its cache uses no more than 20 GB: the largest of its family
  that does, with the 262,144-token native context the chapter requires and
  the same reasoning parser as the shared engine. The default share is 0.21,
  twenty gigabytes of a 96 GB card. An office that wants a larger model
  changes one line in `.env`.
- **`manage.py set_setting`**, which moves one admin setting from the
  server's command line under the panel's own checks, with an audit row as
  the system; `engine local on` uses it and nothing else should.

### Changed

- The architecture and AI assistant chapters carry the new model and share;
  the install guide gains "The Local engine"; the licence table names the
  model's weights and their licence.

## v1.9.0, 2026-09-05

```
Models: unchanged
Database: migrates
```

### Upgrading to this one

The database migrates when the app starts: seven tables for the AI
assistant's templates and what its features store. The models are unchanged.
Nothing appears for users until the AI assistant toggle is turned on, which
should wait for Test connection to succeed against the office's engine; the
plumbing has been in place since v1.2.0, and the engine token is still the
one thing this office is waiting on.

### Added

- **The AI assistant's three features.** The second half of the AI assistant
  chapter, on the plumbing of v1.2.0. **Summary**: New summary asks for an
  optional focus and a length, Short, Standard or Detailed, and a template
  when two or more are Enabled; the call reads the whole transcript on
  `llm-worker` and the summary arrives whole, with every time the app can
  match to a segment made a citation that plays the recording from that
  moment, the AI notice at its head, Regenerate, Export to Word and Delete.
  **Chat**: threads named from their first question, answers from the
  transcript alone with the last turns carried back within the 16,000-token
  history budget, citations, Copy, Export to Word, Delete. **Speaker
  suggestions**: when two or more speakers have no name, Suggest names asks
  once for the whole transcript with the chapter's JSON schema; the app keeps
  a suggestion only when its line exists, its confidence is high or medium,
  the name is not unknown, not held by another speaker, and not proposed
  twice; each shows its reason and its time, with Accept renaming every
  segment of that speaker and Reject dismissing it. On the Bench, Summary and
  Chat are two more tabs beside Clips and Details; on a laptop they are the
  sheet's. Every call writes one audit row, metadata only: feature, model,
  endpoint host, template versions, token counts, duration, outcome. Never
  the question, the prompt, the answer, or a name.
- **The Templates page** in the Panel's Settings group: Ground rules, Chat
  and Speaker suggestions as plain text with Reset to default and a version
  that rises on every save; Summary templates with name, description, text,
  Enabled and Default, Add template, and the built-in Standard summary that
  cannot be deleted. Everything applies at once, outside the tray, each act
  its own audit row naming the template and version, never the text.
- **Two Word exports**: a Summary and a Chat each export on their own in the
  Record layout, cover facts, header block, the AI notice above the
  transcript's notice, and the body with citations printed in grey, named
  `<title> - summary (<template>) <date>.docx` and `<title> - chat
  <date>.docx`.

### Changed

- **The Status page's AI assistant line** reads "off; no engine token yet"
  when an address is set but the token file is empty, which is this office's
  state while it waits for the key, rather than "no engine is configured".

## v1.8.0, 2026-09-05

```
Models: unchanged
Database: unchanged
```

### Upgrading to this one

Nothing migrates and no model changes.

### Added

- **The guide beside the page.** On a window 1500 pixels or wider, a `?`
  beside Help opens the user guide (the admin guide, from the Panel) in a
  360-pixel column on the right of the page, at the section about the page
  you are on. The page makes room for it rather than being covered, it
  scrolls on its own, and it stays open from page to page, each time at the
  new page's section, until it is closed. The guide's own links work inside
  it, and Open as a page goes to the full guide. On a narrower window the
  `?` is not shown and Help opens the guide as a page, as before. Set aside
  in v1.7.0 and built at the maintainer's ask; the Admin panel chapter
  carries the amendment.

## v1.7.0, 2026-09-05

```
Models: unchanged
Database: unchanged
```

### Upgrading to this one

Nothing migrates and no model changes. The last of the four Workbench
releases; every page now has its wide shape.

### Changed

- **The Panel spreads out on a wide window.** The audit log's filters sit in
  a pane on the left and stay put while the rows scroll; the form that
  creates a Local admin sits beside the users table instead of below it;
  every settings page lists its settings in a pane beside the form, each a
  jump to its row and marked when changed from default or waiting in the
  tray; and the panel page is no longer capped at 1100 pixels. Below 1280
  pixels the pages are as they were.
- **The guides read beside their contents.** The contents list is a rail on
  the left of the text, which keeps its reading width, and the section being
  read is marked as you scroll. Help on every page now opens the user guide
  at the section about that page: Help on the Recordings page lands on Your
  recordings, on the viewer on Reading a transcript, and so on. The
  proposal's "?" pane, the guide opening beside any page, is not built: a
  pane on every page would make every page's layout give way to it, and the
  section link gives most of its worth. The Admin panel chapter carries the
  amendment.

## v1.6.0, 2026-09-05

```
Models: unchanged
Database: unchanged
```

### Upgrading to this one

Nothing migrates and no model changes. The Cases pages and the Clips page
change shape on wide windows; the Recycle bin keeps its address and gains
the Cases strip above it.

### Changed

- **The Cases page has three tabs and a details pane.** Mine, Everyone's
  (Admins only) and Recycle bin in one strip, in place of a second table
  below the first and a bin to go and find. The table gains a Retention
  column, the clock's own line for every case. Click a case and its details
  appear in a pane beside the table from 1280 pixels, or under its row on a
  narrower window, with Open, Case page, and Keep when it is in its last
  days. Up and down move along the rows; Enter opens.
- **A case's page is two panes.** What is in the case on the left: the
  Recordings and Clips tabs, the search box and its hits, and the recordings
  as a table (title, type, state, length, speakers, added) whose details,
  type and notes open under the row. What is about the case on the right:
  owner, count and size, last activity, where its clock stands with Keep,
  Download all transcripts, Rename, and Delete case. Add recordings stays in
  the header. On a narrower window the right pane follows the list.
- **The Clips page is one table with a player.** Every clip in one table
  with the recording as a column and a filter by recording above, in place
  of a table per recording. Click a clip and it plays where it is chosen,
  in the pane on the right from 1280 pixels or under its row below that,
  with its details, Download, Open in viewer and Delete. The Cases chapters
  of Phase 2 and the Clips chapter carry the amendments.

## v1.5.0, 2026-09-05

```
Models: unchanged
Database: unchanged
```

### Upgrading to this one

Nothing migrates and no model changes. Three pages change shape on wide
windows and keep their shape on narrow ones.

### Changed

- **The Upload page shows its three steps at once on a wide window.** From
  1280 pixels, Choose files sits on the left and Settings above Check and
  start on the right, with Upload and transcribe always in view and greyed
  until there is a file to send. Nothing hides behind Next: the review table
  follows every change as it is made, and each file's card carries the
  `Same as batch` chip that opens that file's own settings, so the exceptions
  table is not repeated there. On a laptop the stepper is exactly as it was,
  with the chips on the cards as an extra way in.
- **The Recordings page is a table with the chosen recording's details
  beside it.** Title, state, length, clips and the time of its batch in one
  row each, with Open on every ready row, and one block of details for the
  chosen recording (the file, the state in full, the Sides, the clips, and
  Process again, Move to case, Retry and Delete) in a pane on the right from
  1280 pixels, or opening under the row on a narrower window. Up and down
  move along the rows, Enter opens, and a wide window shows the first
  recording's details until another is chosen. Twenty recordings are no
  longer twenty rows of buttons.
- **The Batch page has a `Ready now` pane.** While a batch runs, the rows sit
  on the left and, on the right, the transcripts that are already finished
  with Open beside each, the download of them so far, how many are still to
  come with the estimate, and Cancel. On a narrow window the same blocks
  follow the rows. The finished state is unchanged and takes the whole width.
  The Upload page and Batch page chapter carries the amendments.

## v1.4.0, 2026-09-04

```
Models: unchanged
Database: unchanged
```

### Upgrading to this one

Nothing migrates and no model changes. The viewer's layout changes on wide
windows; a remembered sheet height and picture width carry over, and a
remembered column width is new.

### Changed

- **The viewer has a Bench.** On a window 1280 pixels or wider, the video
  and the Clips and Details panels move to a column on the right of the
  transcript, always open, with the video at the top and one panel at a time
  under it chosen by tabs. The top bar keeps the title, the markers, the
  transport and the Timeline, which now spans the transcript's width. The
  empty margins either side of the transcript on a wide monitor are what the
  column takes; the transcript keeps its reading width. Nothing covers the
  words: no sheet rises over them and, when the AI assistant's Summary and
  Chat arrive, they will be two more tabs on the Bench rather than overlays.
  The picture is resized by dragging the column's left edge, and the width is
  remembered on its own, apart from the picture width a laptop remembers. On
  a window narrower than 1280 pixels nothing changes: the picture sits beside
  the title and the panels are the bottom sheet, as before. This is the first
  page of the Workbench Layout, which the following releases apply to Upload,
  Recordings and Batch, then Cases and Clips, then the Panel. The viewer
  chapter carries the amendment and the glossary gains the word.

## v1.3.0, 2026-09-04

```
Models: unchanged
Database: unchanged
```

### Upgrading to this one

Nothing migrates and no model changes. Recordings already on the server keep
the waveform files they have, which draw exactly as before; only recordings
made from now on get the smaller file.

### Changed

- **The Timeline no longer draws Speaker lanes.** The coloured bands behind
  the waveform, one per Segment, were drawn again on every redraw of the
  Timeline, once a second while playing, on transcripts of thousands of rows,
  and told a corrector nothing the rows beside them did not: a Speaker's
  colour stays on the name and on the bar beside each row. The Timeline is
  the waveform, split into one lane per Side on a Two-channel call. The
  specification's viewer chapter carries the amendment.
- **The waveform file is sized to the strip, not to the recording.** The
  Timeline draws the whole recording across the width of the page and never
  zooms, yet the peaks file held one pair for every 256 samples of sound:
  4 MB for a 51-minute recording, 27 MB for six hours, fetched again on every
  opening of the viewer, of which the strip drew one pair in four hundred. A
  recording now gets about 8,192 pairs whatever its length, never finer than
  before, so the file is about 60 KB for any recording (double for a
  Two-channel call). The strip is also truer: each pixel now shows the lowest
  and the highest of every pair it covers, worked out once per width, where
  before it sampled one pair and could miss a shout or a slammed door between
  samples. The media chapter carries the amendment.

### Fixed

- **A Two-channel call's waveform was never split into its two Sides.** The
  media chapter says the peaks are split per channel for a Two-channel call,
  and the viewer has always drawn one lane per Side when the file has two
  channels, but the media worker never asked audiowaveform for it, so the
  strip showed both parties mixed into one lane. It asks now, for a
  Two-channel call and nothing else. Recordings already on the server keep
  the file they have.

## v1.2.3, 2026-09-04

```
Models: unchanged
Database: unchanged
```

### Upgrading to this one

Nothing migrates and no model changes. Recordings already on the server are
unaffected; the change is in how new copies are written and how the viewer
decides a copy is ready.

### Fixed

- **A video opened right after transcription loaded slowly and froze.**
  Recognition finishes on the GPU before the playback copy of a long video
  is finished on the CPU, and for that minute the copy existed on disk but
  was still being written, with its index not yet in place. The viewer
  handed the browser any playback file that existed, so a browser opening in
  that window found no index, read blindly, and stalled; and the page never
  re-checked, so the person stayed stuck until they reloaded by hand. The
  copy and the waveform are now written under another name and renamed when
  whole, so a half-written file is never visible under the name the viewer
  looks for; the viewer decides by the recording's own "playback ready" flag,
  which it had never read; and a page that opens before the copy is done
  shows "Preparing video", says so plainly, asks every five seconds, and
  lifts the overlay itself, as the chapter says it should. Reading, search
  and correction work meanwhile.

## v1.2.2, 2026-09-04

```
Models: unchanged
Database: unchanged
```

### Fixed

- **`./transcribe upgrade` stopped silently after the checkout on a server
  installed the documented way.** After the install, `secrets/` belongs to
  the app's account and is mode 700, so the account running the script
  cannot see into it or write into it. The step added in v1.2.0 that makes
  sure the engine's token file exists asked with a plain test, was told the
  file was absent, tried to create it, and died on "Permission denied", which
  under the script's strict mode ended the upgrade with the checkout moved
  and nothing rebuilt. The v1.2.1 fix therefore never reached the
  containers. Every write of a secret now goes through one helper that uses
  `sudo` when the folder is not the caller's, and the existence test asks
  through `sudo` too: the token file, the engine token, the directory bind
  password, the Hugging Face token, and the generated secrets alike. A test
  fails if a bare redirection into a secrets folder comes back.
- **Recovering a server the v1.2.1 script left half upgraded** is one extra
  step, because the script that runs an upgrade is the one already checked
  out: `git fetch --tags && git checkout v1.2.2`, then
  `./transcribe upgrade v1.2.2` as usual. The install guide's "When it
  fails" table carries it.

## v1.2.1, 2026-09-04

```
Models: unchanged
Database: unchanged
```

### Fixed

- **`llm-worker` connected to the wrong database on a shared engine's
  network.** Joining that network for the engine, as v1.2.0 does, also puts
  the worker where the other project's names resolve. Docker's DNS answers a
  bare `postgres` from either network, and the office's platform project
  runs a service called `postgres`, so the worker signed in to the platform's
  database, failed, restarted ten times, and never consumed its queue. Test
  connection therefore never ran and the page waited for ever. The app now
  reaches its own database as `transcribe-postgres`, an alias declared on the
  service and used by every container, never as the bare service name. ADR
  0003 records the consequence. Nothing else changes; the upgrade restarts
  the containers with the new name.

## v1.2.0, 2026-09-04

```
Models: unchanged
Database: migrates
```

### Upgrading to this one

The database migrates when the app starts: one table, the engine's status
row. The models are unchanged. The upgrade creates `secrets/llm_api_token`
empty if it is not there, so the stack starts exactly as before, with a new
`llm-worker` container that has nothing to talk to yet. Nothing changes for
users: the AI assistant toggle stays off and no feature appears.

To connect the office's engine, three steps, in the install folder and then
the panel:

1. `./transcribe engine`: the Docker network the engine listens on, and its
   bearer token, typed hidden and twice. Then `docker compose up -d`, so
   `llm-worker` joins that network.
2. Panel, Settings, AI assistant: the **Engine address** on that network
   (`http://<its name>:8000/v1`) and the **Model name** it serves, through
   the tray as every setting is.
3. Panel, Status: **Test connection**. Green means the engine lists its
   models and answered a question with the token. `./transcribe check` proves
   the same from the server.

Leave the AI assistant toggle off until the next release brings the
features; turning it on now shows nothing.

### Added

- **The AI assistant's engine, wired up.** The first half of the AI assistant
  chapter: the plumbing that lets an office point the app at a language-model
  engine and prove the connection, before any feature uses it. A fourth
  worker, `llm-worker`, on its own queue, the only container that may join a
  network outside the project; `./transcribe engine`, which asks for a shared
  engine's Docker network and token, writes the token file, and turns the
  shared-engine compose file on; `compose.shared-engine.yaml`, which joins
  `llm-worker` to that network and nothing else; the optional Local engine as
  Compose profile `llm`, pinned by digest, off by default; a once a minute
  check of the engine from `llm-worker`, whose result the Status page shows
  as an AI assistant line, green with the model or red with "unreachable
  since"; **Test connection** on the Status page, which lists the engine's
  models with the token and asks it one tiny question; the token shown as
  set or missing on the AI assistant settings page; and the six reason
  classes the chapter fixes. Summary, Chat and Speaker suggestions follow in
  the next release.

### Changed

- **Every install and upgrade makes sure `secrets/llm_api_token` exists**,
  empty when there is no engine, because a secret whose file is missing stops
  the whole stack. An install from before the AI assistant existed comes up
  as before.

## v1.1.0, 2026-09-04

```
Models: unchanged
Database: migrates
```

### Upgrading to this one

The database migrates when the app starts: one column. The models are
unchanged. The three retention settings arrive at their defaults, 30 days,
7 days and 30 days, greyed until Folder management is on. With the defaults
and Folder management on, the first sweep at half past three warns nothing
for 23 days from a case's last use, bins nothing for 30, and wipes nothing
for 60. Set the Retention period for your office before then, or leave it:
lengthening later is free, shortening later deletes that night.

### Added

- **The Retention policy and the Recycle bin**, Phase 2's third chapter. A
  case is kept for as long as somebody uses it: every use starts its clock
  over, looking at the list does not, and an Admin's audited opening does not.
  Three settings on the panel's Cases page, greyed while Folder management is
  off: the **Retention period** (30 days), the **Warning before deletion**
  (7 days, always shorter than the period; the tray refuses a pair that is
  not), and the **Recycle bin** (30 days). During a case's last days its row
  turns amber, reads "Deletes in N days unless used", and carries **Keep**,
  which starts the clock over without opening anything; an **Expiring**
  filter shows only those, and Admins also get "Owner deactivated". The
  nightly sweep at half past three marks the warning once, moves due cases
  whole into the Recycle bin, wipes what has sat there past the bin period,
  and writes one row with the counts; it does nothing at all while Folder
  management is off, and every count leaves the days it was off out. A case
  in the bin is out of every list and unusable by anybody, an Admin included,
  and counts against its owner's quota; the **Recycle bin** page, reached from
  the Cases page, offers **Restore**, which starts the clock over, **Delete
  permanently** behind a confirmation that names the counts, and **Empty
  recycle bin**. A person's own Delete is unchanged and final. Six audit rows,
  as the chapter fixes them. The digest by email waits for the Email chapter;
  the sweep already gathers what it would say.

### Changed

- **Delete data on the Users page** wipes a leaver's binned cases too, with
  the Admin as the cause.
- **The Status page's Cases line** now reads "Cases: N, X GB; M expiring; K in
  the recycle bin, Y GB".

## v1.0.0, 2026-09-04

```
Models: unchanged
Database: unchanged
```

### What this release is

The first release meant for another office to install. Phase 1, the
Workspace, is complete: directory sign-in, batches and the queue,
transcription with translation and speaker separation, the viewer with
correction, search and clips, the exports, the Admin panel with its audit
log, and the three guides. Of Phase 2, Cases themselves are built, behind the
Folder management toggle and off by default.

Not built, and said so rather than implied: the AI assistant, and the rest of
Cases, which is sharing, the retention policy and recycle bin, the speakers
tab, chat across a case, email notifications, and backups. Those arrive in
later releases, and v2.0.0 is the one that completes Cases.

### Upgrading to this one

Nothing migrates and no model changes.

This is the first release that records the identity of its two images
(ADR 0013), so it is the first whose upgrade can check what it pulled against
what was built. The check runs only when the images are pulled rather than
built, and a server can pull only once the packages are public. So:

1. Wait for the release to appear on GitHub before upgrading. Its workflow
   takes about twenty minutes and writes the record last.
2. Either make the repository and both packages public first (below), so the
   upgrade pulls and checks; or upgrade now and accept that it builds from
   source as every upgrade has so far, which is the other way of getting
   exactly this release's bytes.

**The public flip**, for the maintainer, on GitHub, once and in this order:

1. The repository public: Settings, General, Danger Zone.
2. Each of the two packages public: the package's own settings, Danger Zone.
   This cannot be undone.
3. A ruleset on `main` forbidding force-push and deletion: Settings, Rules.
4. Issues on, Discussions off, Wiki off: Settings, General, Features.
5. Private vulnerability reporting on: Settings, Advanced Security.
   `SECURITY.md` already points at it.

The README's as-is line is already in place.

### Changed

- **The README says what is built.** It said the code was not written yet,
  and listed VTT export and an AI assistant that do not exist. It now lists
  what each Release actually holds, names what is not built rather than
  implying it, and points at the three guides.
- **The third-party licence file records the ffmpeg the Releases ship.** Its
  table said "none published yet" while three Releases sat on the registry,
  and a GPL binary that is distributed must have its source pointed at. The
  exact ffmpeg and codec package versions of both images are recorded from
  the running images, `audiowaveform` (GPL-3.0-or-later, in the app image)
  is listed for the first time, the app's Python packages are listed, and the
  rows for the engine and backup images say they are not yet shipped.
- **Why our two images are pinned by tag** is written down as ADR 0013: a
  tag cannot carry the digest of the image built from it, because the image
  is built after the tag exists. The upstream images are pinned by digest as
  before; ours are pinned by an immutable tag and checked at upgrade, below.
  The release workflow's summary no longer tells a reader to pin the digest
  in `compose.yaml`.

### Added

- **The upgrade checks what it pulled.** The release workflow now asks the
  registry what each tag resolves to and records it beside the Release: in
  the notes, as an attached `digests.txt`, and as a git note on the tagged
  commit, which is the copy a server can fetch with the same key it fetches
  the code with. `./transcribe upgrade`, when it pulled rather than built,
  compares each image against that record and stops before starting anything
  if they differ, naming the image and both digests, and offering `--build`
  as the way that trusts the source and not the registry. A release with no
  record, which is every one before v1.0.0, is said so and the upgrade goes
  on.

## v0.4.0, 2026-09-04

```
Models: unchanged
Database: unchanged
```

### Upgrading to this one

Nothing migrates and no model changes. The images are pulled from the
registry, so the upgrade takes a minute or two. Afterwards, Help at the top
of any page opens the user guide, and the Admin panel's rail has the admin guide.

### Added

- **The three guides.** The user guide is served at `/help/`, behind a Help
  link on every page, and the admin guide behind the Help link in the Admin
  panel's rail. Both are the repository's own Markdown in `docs/`, rendered to
  HTML when the image is built, so what the app shows is exactly the running
  release's text and nobody who uses the app needs GitHub to read it. The
  install guide, `docs/install.md`, is read from the repository: what you
  need, the directory checklist with both the clicking and the PowerShell
  path, the certificate request, the Hugging Face token, the server
  preparation commands, install, check, first sign-in, a table of what can go
  wrong, upgrade, roll back, uninstall, and every environment key with its
  meaning.

### Changed

- **The app image is built from the repository root** rather than from
  `app/`, so the build can reach the guides (ADR 0012). The root
  `.dockerignore` keeps the office's `.env`, secrets, certificate and CA root
  out of the build context, and a test fails if any of them is dropped from
  it. Nothing changes for an office: `./transcribe upgrade` builds and pulls
  exactly as before.

## v0.3.0, 2026-09-04

```
Models: unchanged
Database: migrates
```

### Upgrading to this one

The database migrates when the app starts, dropping a column that v0.2.0
added the same day and nothing reads any more. The models are unchanged. This
is the first upgrade that pulls the images from the registry instead of
building them, so it should take a minute or two rather than twenty.

### Changed

- **Every page is centred.** `main.wide` takes the whole window on purpose,
  for the viewer and the admin panel, but the six document pages inside it
  each set their own width with an inline `max-width` and no margin. So every
  one of them sat against the left edge with a third of a wide monitor empty
  beside it. The widths live in one `.page` class now, and a check fails if
  anyone writes an inline one again.
- **Signing in opens the Upload page**, for everybody, whatever the settings
  say. The specification lands people on Cases when folder management is on,
  which is right for the office that works in cases and wrong for the one
  whose larger use is batches that belong to no case. Upload is right for
  both, because it is what everybody came to do, and cases and recordings are
  one click away. This replaces the per-person landing preference added
  earlier the same day, whose column the database now drops.
- **The Upload page greets you** by name and by the hour, says in one line
  what will happen, and makes the drop area the main object on the page
  rather than a box inside "step 1 of 3". It also carries the line that
  answers the question every new user of this app has: nothing leaves this
  building, and everything here goes when you sign out.
- **A finished batch is about the download.** It used to be one button among
  four in a left-aligned row under a list. The page now says how many
  transcripts are ready, offers one large download, and puts everything else
  quietly underneath.

## v0.2.0, 2026-09-04

```
Models: unchanged
Database: migrates
```

### Upgrading to this one

The database migrates when the app starts, so the upgrade is one command and
there is no separate step to remember. The models are unchanged, so nothing
is fetched.

Nothing is published to the registry yet, so `./transcribe upgrade v0.2.0`
builds both images on the server. The WhisperX one takes ten to twenty
minutes the first time and is mostly waiting.

### Added

- **Finishing with a batch.** An office running batches works in a loop:
  upload, wait, download, clear, upload the next lot. The clearing step did
  not exist. The only ways to remove twelve recordings were Delete twelve
  times or signing out, and signing out takes everything, so somebody keeping
  one recording from last week had to choose between it and the room for
  tomorrow's batch. This is not tidiness: every recording counts against its
  owner's quota until it goes, so a morning of large files reached the quota
  with no remedy that kept the person signed in. A finished batch now offers
  **Done with these**, which removes that batch and takes you to Upload, and
  the recordings page offers **Clear my recordings** for all of them. Both
  say the counts and the size and tell you to download first, because both
  are final. Neither touches a recording in a case.
- **Upload recordings on the Cases page.** Not everybody who lands there is
  there for a case, and the page offered no way to start one.
- **Signing in opens the page you work on.** With folder management on
  everybody landed on Cases, which is right for the office that works in
  cases and a detour for the office whose larger use is batches that belong
  to no case. The specified landing page stands until somebody opens the
  other one, and after that they land where they were working. Turning folder
  management off puts everybody back on the recordings page, as before.
- **Cases**, the Phase 2 feature that lets a recording outlive the session
  that uploaded it. A case is a named page with one owner; a recording moved
  into one lives under `cases/<case id>/<recording id>/` and the sign-out
  discard leaves it alone. The Cases page, the case page with a search across
  its transcripts, New case, Rename, and a Delete that names what it is taking
  and cannot be undone.
- **Folder management**, the admin toggle that enables cases, default off, on
  a new Cases page of the settings rail with **Recording types** beside it.
  Off hides every case from everyone, Admins included, and deletes nothing;
  the days it is off are recorded as they pass, because the retention policy
  will subtract them and cannot work them out afterwards.
- **Add to case** and **Recording type** on the Upload page, set once per
  batch with a per-file override, and **Move to case** from the recordings
  list, from a case page, and from the sign-out dialog. On disk a move is a
  folder rename, so it is instant whatever the size.
- **A case opens into the player.** Clicking a case on the Cases page opens
  its newest recording that has a transcript, with the rest of the case
  beside it, rather than a list to click through. A case with nothing to play
  yet opens its own page, which is where Add recordings is, and every row
  carries a quiet "Case page" link for renaming, deleting, and the rest.
- **Download all transcripts** for a whole case, from the case page and from
  the rail. Transcripts only and not the media: a workspace is bounded by a
  login session and a case is not, so "everything" for a case could be
  hundreds of gigabytes.
- **Process again remakes the audio the model hears.** It handed the file
  prepared at upload straight back to the service, so a recording could never
  be improved by a change to how audio is prepared: a fix reached new uploads
  and nothing already on the disk, and the only way to mend a recording was to
  delete it and put it up again. It is remade from the uploaded bytes now,
  which is what those bytes are kept for. This is what makes the fix for
  dropped audio on a body-worn camera reach a recording already transcribed.
- **A seek that will not take says so.** A media element that cannot be
  jumped about in accepts the instruction and ignores it, so clicking the
  timeline did nothing and said nothing. Every seek is now watched, and one
  that does not land reports it in the same line the player's other troubles
  use, saying whether the server is not answering for parts of the file or
  the player simply refused.
- **Clicking the waveform seeks again.** A click and a drag were told apart by
  how much time was between them, and on a twenty-five minute recording one
  pixel of timeline is over a second, so every click, which always jitters a
  pixel or two, counted as a drag and marked a clip instead of seeking. It is
  measured in pixels now, which is the same however long the recording is.
- **Following stops only when you have read away from the line**, and comes
  back when you scroll to the line being spoken, or seek anywhere on purpose.
  Any nudge of the wheel used to stop it for good unless the amber notice was
  spotted.
- **A marked clip can be dropped.** A selection made and then thought better
  of stayed tinted across the transcript and the timeline with no obvious way
  to be rid of it. There is a **clear** beside where the selection is shown,
  Escape drops it, and saving a clip clears it, since the span it was cut from
  has stopped being a pending selection.
- **The correction box closes, and it has buttons.** It could only be
  finished with Ctrl+Enter or Escape, neither of which was written anywhere,
  so a box opened by mistake stayed open. It now carries Save correction and
  Cancel. Clicking away from a box nothing was typed into closes it; one that
  has been typed in stays open and says so, rather than being saved or thrown
  away on a guess. Only one box is ever open at a time.
- **What both sides of a call heard is read once.** A phone system plays its
  recorded announcement to both parties before the call connects, so both
  channels carry it and both sides transcribe it: the first minutes of a jail
  call read twice over. Those passages are now printed once, named "Side 1 and
  Side 2", and both copies are kept in the database. The viewer and every
  export say how many there were. Recordings already transcribed keep their
  doubled text until Process again.
- **Marking a clip from the transcript is two steps that say so.** The button
  on a segment reads **clip start**; press it and every button reads **clip
  end** until the second is pressed, with the starting segment marked
  meanwhile. Escape gives up on a half-marked clip. Marking a start no longer
  throws the clips panel open over the transcript: it appears on the second
  press, when there is something finished to name and save. The I key behaves
  the same way, and O still brings the panel up.
- **The bottom panel stays put and resizes.** Whichever panel was open, clips
  or details, comes back on the next recording, so moving through a case no
  longer closes it every time. Drag the strip above its tabs to make it taller
  or shorter; double-click to reset, or use the arrows. Close still puts it
  away, and that is remembered too. It can never be dragged so tall that the
  transcript disappears: the limit is measured from the layout, because the
  picture above it is itself resizable.
- **Clips in a case.** The viewer's clips sheet now holds every clip in the
  case, this recording's own first and the rest under "Elsewhere in this
  case", each saying which recording it came from and who saved it. The case
  page gains its **Clips tab** with the columns the chapter names, a "Saved
  by" column, no "Downloaded" column because nothing is lost at sign-out
  there, and a Download all for the case. The Clips page in the navigation
  stays the workspace's own list, so a clip is listed in one place.
- **The video window resizes.** Drag the right edge of the picture, and the
  height follows so it keeps its shape. Double-click the handle to put it
  back, or focus it and use the arrows. The size is remembered across
  recordings, and never grows past half the window, because the transcript is
  the point of the page.
- A **case rail** in the viewer: a recording opened from a case gets a third
  column listing the rest of the case, so somebody working through a matter
  moves between its recordings without going back to the case page. The
  chapter lists the viewer as unchanged when reached from a case; this is
  additive rather than contradictory and the maintainer asked for it. It
  hides on a narrow screen and opens over the page there, the button in the
  head is always present, and the choice is remembered.
- The users list reads "3 in session, 41 in cases", and its **Reassign** and
  **Delete data** actions, greyed since the first release, now act. The status
  page gains a Cases line and, while the toggle is off, the date it went off.
- `./transcribe install` and `./transcribe upgrade` now make `scratch/`,
  `cases/` and `uploads/` under the app data folder with the right owner,
  because Docker creates a missing mount source as root and the app could
  then never write into it. `./transcribe check` says so if one is wrong.

### Fixed

- CI had not run a single check since directory sign-in landed: `python-ldap`
  builds from source and the runner had none of the headers it needs, so the
  install step failed and the lint, the tests, the compose validation and the
  secret scan were all skipped. Four commits went in on a red build.
- Twenty tests had been failing on a missing static files manifest, which hid
  two more: signing out with a GET has shown the confirmation dialog rather
  than signing anybody out since the dialog was built, and nothing noticed.
- The check that proves Caddy asks the app before it serves a byte was not
  looking inside nested routes at all.

Three tabs of the four a case page is meant to have are absent on purpose:
Speakers, Clips, and Chat belong to chapters not yet built.

## v0.1.0, 2026-09-03

```
Models: changed
Database: unchanged
```

The WhisperX service, built first and on its own, so that the app has a
working engine to be written against.

This is a build release, not a public one: `v1.0.0` is the first Release an
office installs. It runs on the office's own server and has been measured
there against the office's own recordings.

### Added

- The WhisperX service in `whisperx-service/`: its image on
  `nvidia/cuda:12.8.2-base-ubuntu24.04` pinned by digest, with every Python
  package pinned to the version `docs/research/whisperx-pinned-stack.md` chose
  for the RTX PRO 6000 Blackwell cards.
- The API under `/v1/`: submit, poll, fetch, delete, list, models, status, and
  an unauthenticated liveness check, with bearer tokens read from a file that
  is re-read whenever it changes.
- The line: one job at a time across every Consumer, in arrival order, kept in
  SQLite so a restart keeps it; position and audio minutes ahead that count
  everyone's jobs; duplicate protection; one retry after an interruption;
  results dropped after a day and job rows after a month; and a measured speed
  figure per model and diarization setting.
- The model process: a process of its own, because nothing in the engine can
  be interrupted, so cancelling a job means killing it. The same path handles
  a job past its time limit and a driver fault.
- Language detection over three windows, the whole task table, speaker
  separation with the three shapes of speaker-count hint, and word timing
  where the language can be aligned.
- Commands in the container: `selftest`, `pull`, `make-token`, `bench`, and
  `serve`.
- `models.yaml`, pinning every model to a revision, and a pull that checks
  what it fetched against those pins.
- The benchmark harness, which measures the service on an office's own
  recordings and writes its report outside the repository.
- ADR 0007: the office's own build server tracks `main` until `v1.0.0`.

### Changed

- The default model is `large-v3-turbo`, decided at the Phase 1 benchmark gate
  on the office's own recordings: about 40 per cent faster than `large-v3`,
  about 4 GB less video memory, within 3 per cent of it on words found in 13
  of 14 recordings, and right about the language on the one recording
  `large-v3` misheard, and confirmed by a reader against both models'
  transcripts of the same recordings. It stays an admin setting that takes
  effect on the next Run.
- `docs/whisperx-api.md` now carries the decisions it had left to the build.
  Nothing specified was changed; what was open is filled in and listed under
  "Settled by the build".
- CI lints and tests the service and validates its compose file on its own.

### Measured

The Phase 1 benchmark gate, run on the office's own recordings on an RTX PRO
6000 Blackwell under driver 595:

- Speed, as the service publishes it: 194 times real time for
  `large-v3-turbo` without speaker separation and 87 with it; 156 and 73 for
  `large-v3`. These replace the research's reference figure of about 70.
- Batch size 16. Above it, video memory grows about a gigabyte for every 8 of
  batch size while transcription gains under 3 per cent.
- A GPU budget of 20 GB, which is in the service README as the figure to check
  before anything else is put on the same card.
- The voice-activity thresholds ship unchanged: lowering them found no more
  speech and no more words on nine narrowband calls.
- The pinned ffmpeg identifies and decodes G.729 inside WAV on its own, and
  the forced decoder still works.

Two legs of the gate could not run and are still owed: the translation checks,
which need non-English and mixed-language samples, and the Phone preprocessing
profile, which ships only if it measurably lowers errors.

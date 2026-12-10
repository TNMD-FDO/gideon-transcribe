# Gideon Transcribe, Phase 3 specification

The Live recording release, published as `v3.0.0`.

## About this document

This is the build specification for Phase 3 of Gideon Transcribe: recording in the browser, on the office's own domain-joined computers, with the finished transcript minutes after the recording ends; and dictation, with its memo handed to a colleague. It builds on Phase 1 (`docs/spec/SPEC-PHASE-1.md`) and Phase 2 (`docs/spec/SPEC-PHASE-2.md`), which stay in force: a Live recording is a Recording, it lives in a Case, and everything the earlier phases say about a Recording in a Case applies to it unchanged.

Read it with the same companions: `CONTEXT.md` (the glossary, with the Phase 3 terms Live recording, Record page, Mark, Dictation, Memo, and Send to), `docs/spec/ADMIN-SETTINGS-CATALOGUE.md` (the three Phase 3 settings), and `docs/whisperx-api.md` (unchanged by this phase).

Nothing in this document is office-specific. No new environment key is needed: recording in the browser needs HTTPS, which the office already has, and nothing else from the server. The conventions of the Phase 1 document apply here unchanged.

## What Phase 3 adds

Everything the app transcribes today arrives as a file. Phase 3 lets a person make the recording in the app itself:

- **Live recording**: a Recording made in the browser on an office computer, from the microphone and, when asked, from what the computer plays, so that a meeting in the room, a Zoom or Teams call, or a jail call played on the computer becomes a Recording in a Case the moment it ends, and its finished Transcript follows minutes later at the front of the queue.
- **Speaker buttons and Marks**: while recording, the people in the room are one tap each, so the finished Transcript names its Speakers; and one key drops a Mark at the moment that mattered.
- **Dictation**: a recording of one person's speech, made from a tab of its own and kept on its own, whose product is a Memo, written by a shipped Summary template, and handed to a colleague with Send to.
- **Dictation by email**: the one message the app sends that carries content, Off by default, so that a legal assistant gets the Memo in their mailbox when the office decides so.
- **The Interpreter** (chapter 3, written after the rest was built and in use; built in v1.33.0 to v1.34.0 and withdrawn in v1.35.0, deferred at the maintainer's decision): a Session between a visitor who speaks another language and a staff member, heard, translated, and spoken on the office's own server, turn by turn, with the whole Session kept as a Recording in both languages. Never a substitute for a certified interpreter.

It adds four admin settings, six audit rows, and no environment key.

## Contents

1. Live recording
2. Dictation and Send to
3. The Interpreter (written 2026-09-07; built and withdrawn the same day, deferred)
4. Admin panel additions in Phase 3
5. Deferred and ruled out

Appendices: A. Audit rows added in Phase 3. B. Settings added in Phase 3.

## 1. Live recording

### Principles

1. **A Live recording is a Recording.** It joins a Case at the moment it starts, its Transcript is the same Transcript, and every rule about a Recording in a Case (the Retention clock, sharing, exports, Clips, People, deletion) applies to it as to one uploaded. Nothing is kept anywhere but where an uploaded Recording is kept.
2. **The finished transcript, never a draft.** Nothing rougher than the finished Transcript is ever shown. The page records; the pipeline transcribes once the recording has ended, at the front of the queue; the viewer opens when it is done. The office said it would rather wait minutes than read a draft, and the app agrees: a draft on a screen in a client meeting is a draft somebody acts on.
3. **Nothing leaves the building.** The browser sends the audio to the server over the office network as it records, on the same path an upload takes. No service outside the office hears a word of it, whatever platform the meeting is on: a Zoom or Teams call recorded this way is recorded by the office's own server, not by Zoom's or Microsoft's transcription.
4. **The office's computers only.** The Record page works in Edge and Chrome on the office's domain-joined Windows computers, which is where the office's work happens and where the office controls what is installed. Phones and tablets are not offered it.
5. **What to record is the attorney's call.** The app does not ask for consent or refuse a source. The office's attorneys know what they may and may not record; the app records what it is told to and writes down that it did. Since v1.262.0 the New recording page carries one notice across its top, saying that the app tells nobody a recording is in progress and that the rules on consent are the person's to follow (the amendment of 2026-12-10); it asks for nothing and has nothing to tick.
6. **What the computer plays is the far side of a call.** Recording the microphone and the computer's sound together makes a two-channel Recording, the microphone on one Side and the computer on the other, which the app already understands: who said what on a call comes out right from the channels, without diarization guessing.

### Words

- **Live recording**: a Recording made on the Record page in the browser rather than uploaded as a file. Once it ends it is a Recording like any other, marked as recorded live in its Provenance.
- **Record page**: the page a person records on: the Case and Recording type it will join, what to record (the microphone, and optionally what the computer plays), the language, the people expected, and the Record, Pause, and Stop controls.
- **Mark**: a moment a person noted while recording, by one key, with an optional word. Marks are shown in the viewer as a list of times, each a Citation, and a Mark can be made a Clip.
- **Dictation**: a Live recording of one person's speech, of the Recording type Dictation, whose product is a Memo (the Dictation and Send to chapter).
- **Memo**: the document a Dictation becomes: a Summary written by the shipped Dictation memo template, which writes the dictated words out as a memo rather than summarising a conversation.
- **Send to**: handing a Dictation to a colleague: the Case is shared with them inside the app, they are mailed that it is there, and, when Dictation by email is On, the Memo rides with the mail.

### The Record page

Reached from the Cases page and from a Case page, as **Record**, beside Upload recordings, and shown only while the Live recording setting is On. It is one page in three states: before, during, and after.

**Before.** The person chooses:

- the **Case** the recording will join (a Case they own or one shared with them; from a Case page, that Case), and the **Recording type**, from the office's list, with the Case's type list as the Upload page offers it;
- **what to record**: the microphone, always; and **also record what this computer plays**, a tick for a call or a meeting on the computer. Ticking it makes the browser ask which screen or window to share and whether to share its sound; the person shares the screen and ticks its sound, and the page records the sound only, never the picture;
- the **language**: Automatic, or one of the languages the Upload page offers, with **Translate to English** as the Upload page offers it; Spanish is the office's most frequent other language and is first in the list;
- the **people expected**: the Case's People, each a button, and a box to add one, so the buttons are ready before anybody speaks;
- a **title**, defaulting to the Recording type and the date and time.

**During.** Record starts the recording and the upload together: the browser encodes the audio and hands it to the server in pieces as it goes, so that a browser that crashes or a computer that sleeps loses at most the last piece. The page shows a clock, a level meter for each source, the people as buttons, and the Mark key:

- tapping a **person** as they start talking records "this person from this moment", and the finished Transcript names its Speakers from these taps (below);
- **Mark** (the M key, or the button) records the moment, and opens a one-line box for a word if the person wants one; the box never stops the recording;
- **Pause** stops both sources and the clock; Record resumes them into the same Recording;
- **Stop** ends the recording. The page says the recording is being transcribed and where it will appear, and offers to open the Case page or record another.

The page never navigates away on its own while recording, and leaving it, closing the tab, or the computer sleeping ends the recording as Stop would with what had arrived; a Recording that ended that way says so in its Provenance ("ended when the page closed"). Refreshing the page during a recording offers to end it or to continue where it was, since the pieces already sent are on the server.

**After.** The Recording goes to the front of the queue: its Job is made with a priority above every uploaded one, so a live recording is transcribed before the night's batches whatever is waiting. The viewer opens it when the Transcript is there; the Case page shows it with its step meanwhile, as it shows an uploaded Recording.

**The queue line.** The service reports every job's position and the minutes of audio ahead of it, and the page says so in words rather than showing a spinner: "2 recordings ahead, about 4 minutes", then "Transcribing", then the link. The Case page's row for a Recording still in the queue says the same. The estimate is the audio ahead divided by the service's measured speed (the last twenty jobs' ratio of audio length to time taken, kept by the app; the published figure of about sixty times real time until there are twenty), rounded up to the minute, and never promised: "about".

### What the recording is

- One Recording, in the Case, uploaded through the sidecar as pieces arrive, with the title, the type, the language, the translate choice, and the Case's Speaker hint (the people expected, as the number of speakers).
- With "also record what this computer plays": a two-channel Recording, the microphone on Side 1 ("This side") and the computer on Side 2 ("The other side"), transcribed as the app transcribes a Two-channel call, with a Side per channel and the Speaker names from the taps applied per Side.
- Without it: one channel, diarized as any other Recording, with the taps naming the diarized Speakers.
- Its Provenance says "Recorded live on the Record page" with the sources (microphone; microphone and the computer's sound), the browser, the pauses, and whether it ended by Stop or when the page closed. The Word export prints it as it prints every Provenance.
- Paused stretches are not in the recording: a pause is a cut, not silence, and the Provenance lists the cuts with their times.

### Speaker names from the taps

The taps are a list of moments, each with a person. When the Transcript arrives:

- for a one-channel Recording, every diarized Speaker label is given the name of the person whose taps cover most of its speech (a tap covers from its moment to the next tap); a label nobody's taps cover keeps its "Speaker N" name;
- for a two-channel Recording, the same per Side, so Side 1's labels are named from the taps and Side 2's, the far side of the call, stay as the diarization found them unless a person was tapped for them;
- the naming writes the ordinary Speaker rows (a rename per label), and a tapped person who is not yet a Person of the Case becomes one, as accepting a suggestion does;
- a Transcript with no taps is untouched.

Nothing about a tap is content: a tap is a moment and a person, and it is stored on the Recording (`speaker_taps`) until the Transcript is named, then kept for the Provenance's "named from taps" line.

### Marks

A Mark is a moment and an optional word, stored on the Recording (`marks`), shown in the viewer's Details as a list of times each a Citation that seeks the player, with the word beside it. **Make a clip** on a Mark, while Clips are on, opens the Clip tool at the Mark with thirty seconds either side and the word as the Clip's title. A Mark's word is content: it is never in an audit row or a message, and the "Live recording finished" row carries the count of Marks alone.

### Room and limits

- A Live recording counts against the Case owner's quota as any Recording in the Case does; the Record page shows the owner's remaining room for somebody else's Case, as the Upload page does, and refuses to start when it is full, with the over-quota reason class and the owner's name.
- **Longest live recording** (a Limits setting, default 180 minutes, 10 to 480): the page stops the recording at the limit, saying so, and the Recording is complete to that moment. It exists so a page left recording overnight does not fill the disk.
- The largest-file limit does not apply to a Live recording; the longest-recording limit does, as the smaller of it and the setting above.
- The disk floor applies: a Live recording does not start while the disk is below it, and one in progress is ended by the sidecar refusing the next piece, with the Provenance saying so.

### What changes from Phase 2

- **The Cases page and the Case page** gain **Record** beside Upload recordings while Live recording is On.
- **The Recording** gains `recorded_live` (with its sources and how it ended), `speaker_taps`, and `marks`; the Provenance and the Details panel show them; the viewer's Details lists the Marks.
- **The queue** gains a priority: a Live recording's Job is made ahead of every uploaded one.
- **The sidecar** accepts an upload of unknown length, appended as pieces arrive, which it already can (deferred length); the app's hooks learn that a Recording may be finished by the page rather than by the upload's declared size.
- **Provenance and exports** print the live facts.
- **The Speaker hint** may come from the people expected.

### Audit rows

| Row | Category | When | Details |
|---|---|---|---|
| Live recording started | Recordings | Record pressed, with the Recording made | the Case (snapshot label), the sources (microphone; microphone and computer), the language and translate choice; never the title |
| Live recording finished | Recordings | Stop, the limit, or the page closing | how it ended, the duration, the pauses, the count of taps and of Marks |
| Speakers named from taps | Edits | the Transcript named from the taps | the count of labels named; never a name |

The ordinary rows follow: Batch submitted, Job completed, Recording opened, and the rest.

### Transcription during the recording

The finished Transcript, sooner: while a recording continues, every closed stretch of it is transcribed at finished quality, so that at Stop only the last stretch remains. This is how a five o'clock pile-up of hour-long meetings clears in minutes rather than the GPU meeting all of them at once, and it never shows a draft: nothing appears on the Record page while it records, and the Transcript appears whole when it is done.

- **A stretch** is five minutes of recorded audio, closed when the next begins or at Stop; a pause closes one. Each closed stretch is sent to the service as a job of its own (a Run of the Recording), at the live priority, as soon as it closes; the media step prepares each stretch as it prepared whole Recordings.
- **At Stop**, the last stretch is sent, and the whole Recording is prepared once for playback and for diarization: the Speaker labels are found over the whole audio in one pass, so a speaker keeps one label across the stretches, and the taps name them as above. The stretches' Segments are merged into the one Transcript by time, as the Sides of a Two-channel call are merged today, and the alignment is each stretch's own.
- **What the person sees**: nothing until the Transcript is whole; then the viewer as for any Recording. The queue line during the last stretch says "Finishing: about 1 minute".
- **What it costs**: the same GPU minutes, spread over the hour; and a diarization pass over the whole audio at the end, which is a fraction of the transcription.
- **Ordering**: a stretch of a recording in progress goes ahead of a whole Recording that has ended, which goes ahead of an uploaded one, so the recording that ends next is the one whose last stretch is transcribed first.
- **Provenance** says "transcribed in N stretches while recording".

Built as the fifth step, after the four of the order of work, once a week of live recordings has shown the queue.

### Not in this phase

- No draft on the screen while recording: the finished Transcript or nothing (Principle 2).
- No phones or tablets, and no Firefox for the computer's sound: Edge and Chrome on the office's computers.
- No recording of a desk phone: a call on a desk phone never touches the computer. The jail's own recordings of those calls upload as before.
- No asking for consent and no refusal of a source: the attorney decides. (A notice about consent is on the page since v1.262.0, the amendment of 2026-12-10; it is words only.)
- No Summary at the end unless the person asked for it: the AI assistant works on request, as Phase 1 fixed; a Dictation's Memo is one click (the next chapter). Since v1.263.0 the request can be made before Record, by a tick on the New recording page, for a recording kept on its own (the amendment of 2026-12-10, v1.263.0); it is still the person's own request, made once, for that recording.

### Left to the build

- The encoding the browser records in (Opus in WebM is the expectation), the piece length (five to ten seconds), and how the page keeps unsent pieces until the sidecar has them, so that a lost connection resumes rather than loses.
- How the two sources become two channels in the browser (the Web Audio API's channel merger is the expectation) and what happens when the computer's sound is stereo (mixed to one channel).
- The level meters' look, the Mark key's word box, and the people buttons' size on a laptop screen.
- The exact priority number for a Live recording's Job, and whether a Process again on a Live recording keeps it.
- How "ended when the page closed" is detected (the page's unload beacon; the sidecar's silence for a minute), and the wording of the Provenance lines.

## 2. Dictation and Send to

Rewritten on 2026-09-07 from the maintainer's decision: a Dictation is a thing of its own, with a tab of its own, and not a Recording filed under a matter. Somebody who only ever dictates uses the Dictations page and nothing else; a Dictation that belongs to a matter is added to its Case afterwards, from the row, as a later choice and never a prerequisite. The earlier shape (Dictation as a Recording type on the Record page, in a Case, with Send to through Sharing) is superseded.

### Principles

1. **One tab, one door.** The Dictations page is where a person dictates, reads the memo, sends it to a colleague, and, if they want, adds the dictation to a case. It asks for nothing before Record but a title, and even that is optional.
2. **A Dictation stands on its own.** It is a Recording kept past sign-out, the person's alone, in no Case unless they add it to one. It counts against their space like anything they keep.
3. **The Memo is the product.** One click writes it, by the shipped Dictation memo template, which writes the dictated words out as the memo they dictated and never summarises; it opens in the viewer and exports to Word.
4. **Send to is per Dictation.** A colleague the directory knows gets that one Dictation under "Sent to you" on their own Dictations page, and a mail saying it is there; with Dictation by email On, the Memo rides along as a Word file. Never a typed address. **Amended by v1.264.0 (the amendment of 2026-12-10):** the colleague can be named on the New recording page before Record ("Then send it to"), and the recording then goes by itself once it is finished. It is the same Send to, to the same colleagues, in the person's own name; what changes is when the person reads what the colleague will get (before Record, not in a dialog afterwards) and that no second press is needed.
5. **The office's retention applies to each Dictation on its own**: the Retention period after it was last used, with the same warning window, the same amber mark, the same nightly digest line, and no Recycle bin, since it is one recording and not a matter. One rule for the whole office, nothing new to set.
6. **Simple first.** The Dictate page is the Record page with everything but Record put behind "More options": the computer's sound, the language, the people, for the person who dictates a meeting there too.

### Words

- **Dictation**: a Recording made on the Dictate page, kept past sign-out, the person's alone until sent, in no Case unless added to one. Its Recording type is Dictation.
- **Dictations page**: the tab where a person's Dictations are, newest first, with those colleagues have sent them under "Sent to you".
- **Memo**: the document a Dictation becomes: a Summary written by the shipped Dictation memo template.
- **Send to**: handing one Dictation to a colleague: they get it under "Sent to you", a mail saying it is there, and, when Dictation by email is On, the Memo as a Word file. Taking it back removes it from their page.
- **Add to a case**: moving a Dictation into a Case afterwards, by the existing Move to case; from then on it is that Case's Recording, under the Case's clock and sharing, and still listed on the person's Dictations page with the Case's name. **Amended by v1.258.0 (the drawing `docs/spec/mockups/phase-13-way-back-upload-my-recordings.html`, figure 3):** it leaves the Recorded here list, which holds what the person recorded and keeps in no case, the rule an upload has followed since v1.86.1. One line under the list, "N recordings you made are in a case", closed until pressed, opens them: the title, the Case as a link (where the person may still open it), when, the length, whom it was sent to with Take back, and Open and Send to; no Rename, Add to a case or Delete there, which are the Case's from then on. Send to and Take back stay because they live nowhere else. A recording made straight into a Case opens the line when the page is reached with it marked as just recorded. Beside each of the page's two headings a pill says how long that part is kept (**kept**, **gone at sign-out**), and under the page's title: "What is yours and in no case. A recording you put in a case is listed with the case." Home's "N recorded here" counts the same list.

### The Dictations page

In the top bar as **Dictations**, while the Dictation setting is On. At the top, **New dictation**. Then the person's Dictations, newest first, one row each: the title, when, the length, the state while it is on its way (the queue line, as the Record page shows it), whether the Memo is written, who it was sent to, and, when it is in a Case, the Case's name. Under them, **Sent to you**: the Dictations colleagues have sent, with who sent each and when. A Dictation in its last days carries the amber mark and "deletes in N days unless opened".

Each of the person's rows offers:

- **Open**: the viewer, with the Dictation's transcript and its Memo.
- **Write the memo**, until one exists; then **Open the memo**. Writing it is one click: the Summary is made with the Dictation memo template and the viewer's Summary panel shows it when it is done.
- **Send to**: a colleague from the same list Share offers; the dialog says, before confirming, that they will see this dictation and its memo under Sent to you, that they will be mailed that it is there, and, when the setting is On, that the memo will be attached. Beside each recipient, **Take back**. Since v1.264.0 a recipient the app sent to by itself reads "(sent by itself)"; a recording still waiting to go names the colleague and what it waits for, with **Do not send**; one that could not be sent says why, with **Got it**.
- **Add to a case**: the Move to case picker, over the Cases the person may put a Recording into.
- **Delete**: final, as a Recording's Delete is.

A row under "Sent to you" offers Open and Open the memo, and nothing more: a recipient reads, exports, and plays, and does not send, add, or delete.

### The Dictate page

The Record page in dictation mode, reached from New dictation: a title (optional; "Dictation" and the date otherwise), and Record. Under **More options**, folded: the spoken language and Translate to English, "also record what this computer plays", and the people expected. Everything of the Live recording chapter applies: the sound goes to the server as it is made, Pause cuts, the longest length stops it, leaving the page ends it, the queue line follows, and the finished Transcript is the only transcript shown. The Dictation is made in no Case, with the Recording type Dictation, its own Batch, and last used now.

### The Memo

The shipped Summary template **Dictation memo**, for the Recording type Dictation, built in, editable and resettable, reviewed by the office on the Templates page. It writes the dictated words out as the memo dictated: every fact, name, date, number, and instruction kept and nothing added; false starts, repeats, filler, and asides to the typist removed, applying what they ask ("scratch that"); spoken punctuation and layout honoured ("new paragraph", "full stop", "comma", "open quote", "bullet", "heading"); no greeting, sign-off, or date unless dictated; an unclear word kept and marked. Write the memo asks for it at the Detailed length, so nothing is cut short. Ticked before Record, **Automatically write and include the memo** asks for the same thing, the same way, as the Transcript lands (the amendment of 2026-12-10, v1.263.0). The Memo is a Summary: Regenerate, Export to Word, Delete as any; the viewer preselects the template for a Dictation as for any type.

### Send to

`Send to` makes a **DictationShare** (the Dictation, the person, who sent it, when, last opened) and one "dictation sent" Notification through the mailer, at once, to the recipient: subject "Gideon Transcribe: {by} sent you a dictation", the title and the link, and the Memo as a Word file when Dictation by email is On and a Memo exists (a Dictation sent before its Memo is written is sent with the link alone). The recipient opens the Dictation and its Memo through the ordinary gates: they stand to it as their own for reading, playing, and exporting, and not for changing, sending, adding, or deleting. Sending again to the same person changes nothing. **Take back** deletes the share; nothing is mailed. Sending and taking back are use, for the clock.

### Retention

Each Dictation not in a Case has its own clock: `last_used`, moved by opening it (the viewer), writing its Memo, sending it, taking a share back, and pressing Keep on its row; a recipient's opening moves it too. The nightly sweep (the retention sweep's minute, and independent of Folder management, since Dictations do not depend on Cases) deletes every Dictation whose days since last use reach the Retention period, for good, writing the Recording's own "Recording deleted" row with the cause `retention`, and nothing else: no Recycle bin. Inside the Warning-before-deletion window the row is amber with "deletes in N days unless opened", and the person's nightly digest carries a "Dictations deleting soon" block, one line per Dictation (the title and the days left), in the same message as their Cases. A Dictation added to a Case leaves its own clock and follows the Case's.

### What changes from the earlier phases

- **The Recording** gains `is_dictation` and `last_used`; the Workspace's lists, discard, and sign-out counts leave Dictations out; the Recordings page does not list them.
- **The navigation** gains Dictations while the setting is On.
- **The gates** (`cases.standing`) count a DictationShare's recipient as standing to the Dictation as their own.
- **Recording types** ship with Dictation; **Summary templates** ship with Dictation memo, for that type.
- **The mailer** gains the kind `dictation_sent`, its template (placeholders `{name}`, `{by}`, `{title}`, `{link}`) on the Email page, and the one attachment the app ever sends, behind the setting.
- **The digest** gains the `{dictations}` block.
- **The retention sweep** gains the Dictations' pass.

### Audit rows

| Row | Category | When | Details |
|---|---|---|---|
| Dictation preferences saved | Recordings | Save in the Default Dictation preferences dialog (v1.265.0) | the style, whether the memo tick is set, the colleague's username or empty; no object |
| Dictation sent | Recordings | Send to confirmed, or sent by itself as the recording finished (v1.264.0) | the colleague's username, whether a file was attached, `automatic` (true when the app sent it by itself; the actor is still the person who named the colleague); the object is the Recording; never the Memo |
| Dictation taken back | Recordings | Take back | the colleague's username |
| Email sent, kind `dictation_sent` | Email | the mailer, as for every kind | as the Email chapter fixes, plus `attached` |
| Recording deleted, cause `retention` | Recordings | the sweep deletes a Dictation | the Recording's own row |

### Not in this phase

- No typed addresses, no outside recipients.
- No Memo without the Transcript.
- No attachment on any other message.
- No Recycle bin for a Dictation.

### Left to the build

- The exact sentences of the Send to dialog, fixed in the app.
- Whether a Dictation may be sent to more than one colleague at once (one at a time is the expectation).
- How the Dictations page shows a Memo in progress (the queue line's words, the expectation).

## 3. The Interpreter

Written 2026-09-07 at the maintainer's ask, after the Record page, Dictation, and Send to were built and in use. **Built as a first, text-only slice in v1.33.0 to v1.34.0 and withdrawn in v1.35.0 the same day, at the maintainer's decision:** the office is not ready to take it on and does not expect it to be used much. The chapter stands as the design, deferred (chapter 5); the code is in the repository's history at tag `v1.34.0`, and its two research notes (`docs/research/interpreter-languages.md`, `docs/research/piper-voices.md`) stay. What the first live sessions taught is folded into the amendments below, so a later build starts from the corrected design, not the chapter's first guess.

### Principles

1. **It is not an interpreter.** A certified interpreter is required for anything with legal consequence: advising a person of their rights, discussing a plea, taking a sworn statement, anything an attorney would not do through an untrained bilingual passer-by. The Interpreter is for intake, scheduling, directions, and getting the gist of what somebody has come about while a real interpreter is arranged. The page says so, in both languages, and the office's policy says when it may be used. The app does not enforce the policy; it makes it easy to follow.
2. **Nothing leaves the building.** Hearing, translating, and speaking all happen on the office's server: Whisper hears, the office's engine translates, a voice on the server speaks. No service outside the office hears a word, which is the same rule as every other chapter and the reason the app can be used with a client at all.
3. **An interpreter session is a Recording.** It is kept, with both languages in its Transcript and each Turn's language written down, under the same rules as every recording made at the desk: Recorded here, Add to a case, the Retention clock, Send to, the Summary, Clips, exports, Case Chat, the audit log, the backup. Nothing about it is a new kind of thing.
4. **Readback before trust.** Each person sees their own words as the app heard them, in their own language, beside the translation. A misheard word is seen and said again. This is what makes a machine in the room usable: the person can tell when it is wrong.
5. **As close to a conversation as the machine allows.** No button in the ordinary case: the app hears the pause at the end of a Turn and answers at once, and it tells the two sides apart by the language it heard. Words appear as they arrive; the voice speaks as the sentence completes; the voice stops when somebody starts talking. The honest limit is a good phone interpreter with a two-second delay.
6. **The office decides how much of it is on.** Every part is a setting: whether it exists, which languages, whether it speaks and to whom, which voice, how turns are taken. Defaults are conservative and one screen changes them.

### Words

- **Interpreter**: the style on the New recording page, beside Dictation, Meeting, and Call, and the feature as a whole. Its product is a bilingual Transcript, an Interpreted conversation Summary, and the recording.
- **Session**: one use of the Interpreter, from Start to Stop: a Live recording of the style Interpreter.
- **Turn**: one stretch of speech by one side, from when they start to the pause that ends it, with its language, what the app heard, and its translation. The Transcript's Segments in a Session are its Turns.
- **Side**: the two parties, the **Visitor** (the person who speaks the other language) and **Staff** (the office's person). The Interpreter uses the word for the two people; a two-channel call's two Sides are the same idea heard from two sources.
- **Readback**: a person's own Turn shown back to them in their own language, as heard, beside its translation.
- **Fast lane**: a second, smaller transcription service beside the batch one, for pieces of audio that must come back in about a second: a Turn, or a piece of a Live recording being transcribed during the recording. Optional at install.
- **Voice**: a text-to-speech voice installed on the server for one language. A language with no Voice is text-only.
- **Quick phrase**: a ready-made line on the Staff side, translated once and spoken or shown with one press.

_Avoid_: translator (for the feature; "translate" stays the word for the Transcript setting), interpretation (say translation), bot, assistant (taken), caption (taken).

### The Session page

Reached from the New recording page, as the style **Interpreter**, shown only while the Interpreter setting is On; and from a Case page's Record button with that style. It is the Record page in a fourth shape, and it has the same three states.

**Before.** The person chooses:

- the **Visitor's language**, from the office's offered list (the Languages setting), or **Let the app hear it**, which is the default: the first Turn settles the language, the screen says what it decided, and one click changes it. Staff's language is English, always; a Session in which neither side speaks English is not in this phase.
- the **Case**, when started from a Case, as any Live recording; otherwise the Session is kept on its own, under Recorded here, and can be added to a case afterwards.
- a **title**, optional, as any Live recording; the default is "Interpreter, <language>, <date and time>".

Under More options: the Recording type (Interview unless changed), and whether to speak (the office's Spoken output setting, which a person may turn down but not up: if the office says Off, there is no voice to turn on).

The notice at the top of the page, in English and in the Visitor's language, is the office's wording from the Notice setting. The shipped wording: "This computer is translating what we say to each other. It is not an interpreter, and it makes mistakes. A recording is kept." The person starting the Session is expected to read it, or have it read, before pressing Start; the app does not ask for consent (chapter 1, principle 5).

**During.** Two columns, the Visitor's language on the side of the screen facing the Visitor (a control swaps the columns), large type. Each Turn appears in both columns as it arrives: the person's own words as heard (Readback) and, opposite, the translation. Below the columns:

- **Visitor** and **Staff**, two large hold-to-talk buttons, for when Automatic turn-taking is Off or a room is too loud for it: hold, speak, release. Holding either button also tells the app which side spoke, whatever it hears.
- **Say it**, beside every translated Turn, which speaks it through the computer's speakers; and, while the office's Spoken output is on, the Turn is spoken as it completes without pressing anything. **Stop talking** silences the voice at once, and so does anybody speaking.
- **Type instead**, a box on each side, for a name, a number, an address, or a room too loud to be heard: a typed Turn is translated and spoken like a spoken one, and marked as typed in the Transcript.
- **Quick phrases**, the Staff side's ready lines, one press each: shown in the Visitor's language and spoken when speaking is on. Shipped: "Please wait a moment." "We are arranging an interpreter." "Do you understand?" "Please say that again." "This conversation is being recorded." "We are finished for today." The Admin edits the list; each line is translated once, when it is saved or the language is first used, and kept.
- **Mark**, as on the Record page, for the moment to come back to.
- the clock, the level meter, **Pause**, and **Stop**.

**Automatic turn-taking.** The browser listens for speech and for the pause that ends it, about three quarters of a second of quiet, and sends the Turn at once; it does not wait for a five-second piece to fill. The fast lane transcribes the Turn and reports its language; the app files it under the side that language belongs to. Two people talking at once come through as one Turn, which the Readback shows and the people sort out by saying it again. While the voice is speaking, the microphone is held closed, so the app never transcribes itself; when somebody speaks over the voice, the voice stops and the microphone opens. Both are required, not nice to have.

**What arrives when.** A Turn of a few seconds is transcribed by the fast lane in well under a second and translated by the engine as a stream, so its first words are on screen about a second after the person stops and the whole Turn a second or two later; the voice begins as the translation completes. The page shows the words as they arrive. When the fast lane is not installed, the Turn goes to the batch worker at the front of the queue and takes as long as the job ahead of it takes to reach a pause between steps: usable, and slower behind a long recording. The page says which it has: "Fast lane" or "Shared with the queue" in small type at the top, so a slow Session is understood rather than a mystery.

**Which way it translates.** Visitor to English: Whisper does both at once, hearing the language and writing English, and the Readback in the Visitor's language is Whisper's plain transcription of the same audio, so the Turn is transcribed twice, both on the fast lane. English to the Visitor's language: Whisper writes the English and the office's engine (the AI assistant's engine, local or shared, exactly as Summary uses it) translates it, with a fixed prompt that asks for the translation and nothing else, no commentary, register neutral and polite. The engine is the only part of the app that translates out of English, and a Session needs the AI assistant to be configured; without an engine the Interpreter setting is greyed.

**After.** Stop ends the Live recording as any other; there is nothing to wait for, since every Turn was transcribed as it went, and the Session opens in the viewer at once (or lands under Recorded here, as the maintainer chose for the other styles; left to the build to make the same choice). The Transcript's Segments are the Turns, each with its Side as the Speaker (Visitor, Staff, or the People's names if they were given), its spoken language, the text as heard, and its translation. The viewer shows the translation under each Segment, with the original above it, and Export to Word offers a side-by-side bilingual layout for a Session. The Summary offers the shipped **Interpreted conversation** template first: what the visitor came about, what they were told, what was agreed, what needs an interpreter to be done properly, in that shape, with times.

### What the Session reuses

Everything. The Session is a Live recording of a new style, so: Recorded here and My recordings, Play to check it, Add to a case, the case's clock or the dictation clock, Send to with the Summary and the recording attached under the Email settings, Clips with the translation as captions, Marks, People (the two sides are known, so no diarization runs), Case Chat and the case's search once it is in a case, the audit rows of a Live recording, the backup. Two things are new work: the bilingual Word export and the shipped template's wording.

### Languages

Three layers, so the choice is wide without being confusing:

1. **What the app can do**, a table shipped in the app and shown on the Languages settings page, one row per language: hears it (Whisper); translates into it (the engine, marked well, fair, or poorly by the research note); a Voice exists for it; and which Voices are installed. Whisper hears about a hundred languages; the engine translates the widely spoken ones well and the rare ones poorly; Voices exist for about thirty. The table is a fact about the tools and lives in `docs/research/interpreter-languages.md`, with the sources it was read from, written before the build.
2. **What the office offers**, the Admin's ticks. Spanish is ticked at install; the installer downloads its Voice. A language with no Voice is offered text-only and says so.
3. **What is chosen in the room**, from the office's list, or heard.

Each Turn carries its language, and Whisper's own detection can be wrong for a short Turn; the Session's chosen language is what the Readback is written in, and a Turn heard in a third language is shown as heard with a note, not translated.

### The fast lane

A second transcription service, from the same WhisperX image the office already builds, run as a Compose service under a profile (`fast`, as the Local engine is under `llm`), with the same model as the batch service (finished quality, never a draft: chapter 1, principle 2, which a smaller model would break) and a small share of the GPU: about eight gigabytes. It serves the Turns of a Session and the pieces of a Live recording being transcribed during the recording (chapter 1, step five), and nothing else; the batch worker never waits for it and it never waits for the batch worker. The installer asks one question, "Turn on the fast lane for live recording and the interpreter? It needs about eight gigabytes of GPU memory", and writes the answer, the model, and the memory share into `.env`; an office that says no gets the same features through the batch worker at the front of its queue. `./transcribe check` reports whether the lane is up, and the Status page shows it as a line beside the engine. The model is downloaded at install beside the others and pinned as they are. Nothing about the lane is an admin setting: it is a fact about the hardware.

### Voices

Piper, a free text-to-speech tool that runs on the CPU, with one Voice file per language and dialect, small enough to fetch at install. The app image carries the tool; the Voice files live beside the Whisper models, fetched by the installer for the languages the office ticked and pinned by hash; `./transcribe voices add <language>` fetches another later, and `./transcribe voices` lists what is installed. The app never fetches a Voice at run time. Speaking happens on the server and the sound is played by the browser, so no software is installed on the office's computers. The research note names the tool's version, licence, and the Voices chosen per language, with sources, before the build.

### Settings

On a page of their own, **Interpreter**, under Features, greyed while Live recording is Off or the AI assistant has no engine:

| Setting | Choices | Default |
|---|---|---|
| Interpreter | On, Off | Off |
| Languages offered | ticks against the app's language table | Spanish |
| Spoken output | Off; Speak to the visitor only; Speak both directions | Speak to the visitor only |
| When to speak | As soon as the sentence is ready; Only when Say it is pressed | As soon as ready |
| Voice, per offered language | the Voices installed for that language | the first installed |
| Speaking speed | Slower, Normal, Faster | Normal |
| Turn-taking | Automatic; Hold to talk only | Automatic |
| Readback | On, Off | On |
| Quick phrases | one line per row, the Staff side's | the six shipped |
| The notice | text, shown in English and translated once into each offered language | the shipped wording |

Every one takes effect at once; a Session in progress keeps the settings it started with. Off hides the style and stops nothing that is running.

### Audit rows

- **Interpreter session started** and **finished** (Recordings): the Live recording rows, with the style; the Visitor's language; whether spoken output was on; the fast lane or the queue; the count of Turns. Never a word of a Turn.
- **Language settled** (Recordings): when the app heard the language rather than being told it, which language, at which Turn.
- No row per Turn, per Say it, or per Quick phrase: they are the conversation, not events.

### Not in this phase

- **A translated voice into a call.** Sending the voice down a Zoom, Teams, or phone call needs a virtual microphone installed on the computer, outside the browser's reach, and would fight the real one. On a call, the far side's Turns are translated on screen (the computer's sound is already the far side) and the staff member reads the translation aloud. Ruled out for this phase, not for ever.
- **Two languages neither of which is English.** The engine could, Whisper cannot in one step; ruled out until asked for.
- **A visitor-facing device of their own** (a tablet handed across the desk): the office's computers only, chapter 1, principle 4. A second monitor turned toward the visitor is the shape.
- **Handing the Visitor the recording or the transcript.** A policy line for the office, not a build: the chapter names it so the office decides before the first Session.

### Left to the build

- The pause that ends a Turn (about three quarters of a second) and the shortest Turn that is sent (about half a second), both tuned in the room.
- Whether Stop opens the viewer or lands under Recorded here, made the same as the other styles.
- The engine prompt for translation, kept in `prompts.py` beside the shipped summaries, with the register fixed as neutral and polite.
- How a typed Turn is marked in the Transcript.
- The bilingual export's layout.

### Sources and amendments

- The maintainer's ask of 2026-09-07: a two-way translator for a visitor with no interpreter available and for calls; granular settings ("I may want to change the spoken output or turn off spoken output altogether"); the fast lane, "this should be able to be installed easily by other offices"; staff choosing among the many languages available; "as close to a two way conversation as possible"; and "record the sessions and utilize some of the features we already worked on".
- Chapter 1 of this document (Live recording, the Record page, the styles, step five) and chapter 2 (Dictation, Recorded here, Send to), which the Session inherits.
- Phase 1 chapter 10 (the AI assistant and its engine), which translates; and the research notes to be written before the build: `docs/research/interpreter-languages.md` and `docs/research/piper-voices.md`.

## 4. Admin panel additions in Phase 3

- **Features**: **Live recording**, On or Off, default Off, greyed while Folder management is Off (a Live recording needs a Case). Off hides Record everywhere and stops the Record page; a recording in progress finishes. **Dictation**, On or Off, default Off, greyed while Live recording is Off. Off hides the Dictations tab and the Dictate page and keeps every Dictation.
- **Limits**: **Longest live recording**, whole minutes, 10 to 480, default 180.
- **Email**: **Dictation by email**, On or Off, default Off, greyed while mail is not configured; and the **Dictation sent** template beside the four.
- **Templates**: the shipped **Dictation memo** template; **Recording types** ships with Dictation.
- **Status page**: no new line; a Live recording is a Recording in the queue.

## 5. Deferred, open, and ruled out

- **A second transcription worker** (a second GPU, or two workers side by side on the same card beside the Local engine): **settled in shape by the fast lane, v1.31.0** (the maintainer, 2026-09-11: "we already did the second worker"), a second WhisperX service on the office's second card that takes every live piece, so a recording in progress never waits behind an upload. The one half still open is whether uploads spill onto the fast lane when the queue backs up, which the service's contract allows without code of its own. It is not spent until a week of live recordings, with the queue line showing the waits, says the one worker is not enough. Nothing in this phase assumes either answer.
- **A draft on screen while recording**: ruled out (Principle 2). Transcription during the recording, above, is the finished-quality shape of the same wish.
- **Phones and tablets**: ruled out for this phase; the office's computers only.
- **Desk-phone capture**: ruled out; not the app's to solve.
- **Recording in the app without a Case** (into the Workspace): ruled out; a Live recording is made to be kept. A Dictation is kept without a Case, on its own clock, which is the one exception, decided by the maintainer.
- **Sending a Memo to a typed address**: ruled out; the directory is the only source of addresses.
- **A translated voice into a call**, and **two languages neither of which is English**: ruled out for this phase (chapter 3).
- **The Interpreter as a whole** (chapter 3): **deferred** on 2026-09-07 by the maintainer after its first live sessions, "I'm not ready to tackle this just yet and I don't believe it will be used much at our office". Built and withdrawn the same day (v1.33.0 to v1.35.0); the chapter, its amendments, and its research notes remain for the day it is wanted.

## Appendix A. Audit rows added in Phase 3

| Category | Row | Chapter |
|---|---|---|
| Recordings | Live recording started; Live recording finished | Live recording |
| Edits | Speakers named from taps | Live recording |
| Recordings | Dictation sent; Dictation taken back | Dictation and Send to |
| Email | Email sent and Email failed, kind `dictation_sent` | Dictation and Send to |
| Recordings | Interpreter session started; Interpreter session finished; Language settled | The Interpreter (withdrawn in v1.35.0, deferred) |

## Appendix B. Settings added in Phase 3

| Setting | Page | Type | Default |
|---|---|---|---|
| Live recording | Features | On or Off; greyed while Folder management is Off | Off |
| Dictation | Features | On or Off; greyed while Live recording is Off | Off |
| Longest live recording | Limits | whole minutes, 10 to 480 | 180 |
| Dictation by email | Email | On or Off; greyed while mail is not configured | Off |
| Dictation sent (template) | Email | a Subject and a Body with `{name}`, `{by}`, `{case}`, `{title}`, `{link}` | the chapter's wording |
| Interpreter, and its page of ten (withdrawn in v1.35.0, deferred) | Features, Interpreter page | see chapter 3's table | Off; Spanish; Speak to the visitor only; As soon as ready; first Voice; Normal; Automatic; On; six phrases; the shipped notice |

## Amendments applied

- **2026-12-10, v1.265.0 (Default Dictation preferences: each person's own starting point).** At the maintainer's word, the third of their asks for Record now: "maybe there's some options that can be set as default for users by them. I'm thinking of an attorney now that will send it to his assistant every time and that's all they'll do. Investigators may want to just summarize notes". **The line.** At the top of the New recording page from Record now, in the maintainer's words: "Set default Dictation preferences. Changing anything below only affects this recording.", the first four words a button. **The dialog**, titled "Default Dictation preferences": "Yours alone. Every recording you make from Record now starts with these. Changing anything on the New recording page only affects that one recording."; "What you usually record" (the three styles); under "When a recording is finished:", the tick "Automatically write and include the memo or summary" and the tick "Then send it to" with the colleague's box and the same words about what they will get, said for every recording; Cancel and Save. Save settles the colleague by Send to's own rule (a name that finds nobody, or more than one, is refused in Send to's words and nothing is saved), keeps one row for the person (`DictationPreferences`: the style, the memo tick, the colleague; migration 0125) and writes a "Dictation preferences saved" row in Recordings (the style, the memo tick, the colleague's username; the actor is the person). **What they do.** They fill in the New recording page as it opens: the style's card chosen, the ticks set, the colleague's name in the box. Nothing else: Record sends what the page shows, so a person who unticks or changes something changes that one recording, and the name is still checked when Record is pressed. **Each person's own.** Nobody else sees or sets them, there is no office-wide starting point and no Admin setting (assumed in the build and told to the maintainer; a person with nothing saved gets the page as it ships). They apply from Record now only; a recording made into a case opens as it always has. **What can no longer be honoured is left out and said.** A saved colleague who can no longer be sent recordings is not filled in, and the page says "Your default colleague, {name}, can no longer be sent recordings, so nothing will be sent by itself. Choose somebody else under Set default Dictation preferences."; while the office has the assistant or its summaries off the memo tick is greyed and not set, and what was saved is kept for when it is back. **Left out of the drawing's dialog, decided in the build:** "It varies: ask me each time" (it would have done nothing the page does not already do, since any card can be chosen each time) and "Save them in folder" (folders are a later release, held). **What this amends:** nothing in chapter 2's principles; principle 1 stands (the page still asks for nothing before Record but a title), since preferences are optional. The glossary gains **Default Dictation preferences**.
- **2026-12-10, v1.264.0 (Then send it to: a recording sent by itself once finished).** At the maintainer's word, the first of their asks for Record now: "maybe we can pick to auto send once complete, that way it doesn't go to another page and take additional steps to send. ... I'm thinking of an attorney now that will send it to his assistant every time and that's all they'll do." **The tick.** Under "When the recording is finished:" on the New recording page, a second tick, **Then send it to**, with a field for one colleague, offered from the same list Send to offers (a colleague is on it once they have signed in to the app; with nobody on it the tick is greyed and says so). Typing a name ticks it. Under it, the words Send to says before a person confirms, read here instead, and true to the office's mail: with Dictation by email On, "They will get an email with the memo, as a Word file, and the recording itself attached (a recording over N MB is left out, and the email says so). The recording, its transcript and its memo will also be under Sent to you on their My recordings page." (the maintainer's sentence, with the size limit added); without it, that they will see it under Sent to you and, when mail is set up, be mailed that it is there; without the memo ticked, the memo is left out of the words. It is for a recording kept on its own; a recording made into a case is shared by the case's rules and is not offered it. **The name is settled before Record.** Pressing Record checks the colleague first, before the microphone is asked for, and says why in Send to's own words when the name finds nobody or more than one; the start call checks again, so a name that cannot be sent to never costs a recording. The Recording holds the colleague (`send_to`, migration 0124) and the "Live recording started" row names them. **Two ways to stop.** While it records the page says what Stop will do, and Stop reads **Stop and send** beside **Stop, do not send**, which keeps this one recording with the person. Once the end has reached the server the Stopped page says "Stopped, and safe on the office's server. You can leave this page now.", then what follows in order: the memo written, then sent to whom, and that Home will say so if it cannot be. **When it goes.** With the memo ticked too: when that memo or summary is written (the task that writes a Summary calls `dictation.after_memo` as it ends). Without: as the Transcript is stored. It goes once, by `dictation.send` with `automatic=True`: the share is marked `automatic`, the "Dictation sent" row carries `automatic: true` with the person as the actor, and the mail is the ordinary one. **When it does not go, decided in the build within the maintainer's rule that nothing is sent if the transcript or the memo fails:** the transcript could not be made; the memo or summary could not be written (nothing goes then, not even the recording alone, since what was promised was the memo with it); the colleague can no longer be sent recordings; Record now was turned off; or the recording ended any other way than the person's own Stop and send (the page closed, the longest recording reached, the disk, the microphone lost), because only a press sends a recording. The reason is kept on the Recording (`send_problem`), and once it says not sent it stays not sent: a Retry or a memo written by hand afterwards does not set it going, the person sends it by hand. **Where the person hears of it.** Home carries a notice for each such recording, "The recording {title} was not sent to {name}. {why} It is on My recordings.", because the person had left the page; the row on My recordings says the same with **Got it**, which clears both. While it waits the row offers **Do not send**. A Send to by hand settles either. Take back is unchanged and works on a recording sent by itself. **What this amends:** chapter 2's principle 4 and the Send to bullet (the words are read before Record, and no dialog is confirmed afterwards), and the "Dictation sent" row's details. **Left for later releases, drawn in `docs/spec/mockups/phase-3-record-now-by-itself.html` and not built:** each person's default Dictation preferences, and folders under Recorded here.
- **2026-12-10, v1.263.0 (the memo written automatically).** At the maintainer's word, the second of their asks for Record now: "people seem to want to use it to record notes and have it do an automatic summary". **The tick.** On the New recording page, above Record, under the words "When the recording is finished:" (the maintainer's), one tick: **Automatically write and include the memo** (their wording; "summary" for a meeting and for a call, following the style chosen). It is not ticked unless the person ticks it. It is offered from Record now, for a recording kept on its own, where Write the memo is; a recording made into a case is not offered it. While the office has the assistant or its summaries off the tick is shown greyed with the reason. **What it does.** The Recording remembers the tick (`memo_wanted`, migration 0123). As its Transcript is stored, the app asks for the memo or summary exactly as the press on My recordings asks: one Summary in the person's own name, the template the style chooses (the Dictation memo at the Detailed length for a dictation; the Interview or Meeting summary at Standard for the others), written at once, by day, in the same queue. It asks once: a recording that already has a memo or summary (a Process again, a press that came first) is left alone. Nothing that goes wrong in the asking can cost the transcript; if the assistant was turned off meanwhile nothing is asked and the row keeps its button. **What the person sees.** A line beside Record, and one while recording, say what Stop will do; the stopped page says the memo is written automatically and will be on My recordings. On My recordings the row reads "automatically, after the transcript", then Writing with "automatically" under it, then Open the memo with "written automatically" under it; a failure reads "It could not be written automatically." beside the Write the memo button. **Chapter 1's "Not in this phase"** said no automatic Summary at the end; it is amended above: the assistant still works only on a person's request, and the tick is that request, made before recording and for that recording alone. The "Live recording started" audit row carries whether the tick was on (`memo`). **Two older migrations mended with it.** 0106 and 0108 ran the app's own code without a savepoint, on the reasoning that each was the last migration; with a new column on the Recording, a database built from nothing failed at 0106 and could not be built. Both now run inside a savepoint, and 0106 leaves a database with no recordings alone. An installed office is not affected: both ran there long ago. Not built by this amendment: sending by itself, a person's default preferences, and folders (drawn in `docs/spec/mockups/phase-3-record-now-by-itself.html`).
- **2026-12-10, v1.262.0 (the notice on the New recording page, its words made plain, and two faults mended).** At the maintainer's word, from their asks for Record now: "we need to add a disclaimer to all the local recording types. Users need to be made aware that they should follow party law rules when recording." **The notice.** Chapter 1's principle 5 and its "Not in this phase" said the app shows no warning; they are amended above. The New recording page carries one notice across its top, above the question, from both doors (Record now and a case's Record) and so for every style, in the maintainer's own words: "Record Responsibly: This application does NOT notify users that a recording is in progress. Please follow local policies and specific laws that govern consent to record." It stands before and during a recording and goes once the recording has stopped. It is words only: nothing to tick, nothing asked, no source refused, no audit row, and no setting (the words are the same for every office and name none). **The styles' lines**, in the maintainer's words: Dictation, "Dictation from this computer."; Meeting or interview in the room, "Record several people in the same room."; Call or meeting on this computer, "Records a virtual meeting from platforms such as Teams, Zoom, or any other virtual meeting occurring on this computer." What each style does is unchanged. **Two lines come off the page**: the one under the styles saying where a recording kept on its own is kept (a case's line, "Into the case", stays), and the one above Record saying the sound is sent as it goes, that nothing leaves the building, and the longest recording in minutes. The rules those lines described are unchanged, the longest recording among them: the page's clock still ends a recording there. **Two faults mended.** After Stop, a recording kept on its own opened Home, not My recordings with "Just recorded" on top as the v1.28.1 and v1.29.0 amendments below say: the page's script still went to `/`, which has been Home since v1.86.0; it goes to `/recordings` again. And the Recording sent mail's link opened Home while its words say the recording is under Sent to you on My recordings: `{link}` is My recordings now. The four further asks made with this one (a memo written and a recording sent without another press, a person's own default preferences, and folders under Recorded here) are drawn in `docs/spec/mockups/phase-3-record-now-by-itself.html` and are not built by this amendment.
- **2026-12-07, v1.258.0 (My recordings lists a recording in one place).** Chapter 2's Add to a case is amended, at the maintainer's word: recordings made here and moved to a case "still show up in both my recordings and in the case I moved them to, it's kind of confusing". That was this chapter's rule ("still listed on the person's Dictations page with the Case's name"); it is replaced by the rule uploads already follow, with one line that opens what went to a case so that it can still be found and sent. Drawn first as `docs/spec/mockups/phase-13-way-back-upload-my-recordings.html` (figure 3) and built at "They stand, build", the line kept. One sentence differs from the drawing: under Uploaded this session the page keeps its standing sentence ("Your recordings stay until you sign out ...") where the drawing wrote one that named Bulk transcription, because the Upload page with no case still exists and its files are listed there too. No table, setting or audit row.
- **2026-10-14, v1.132.0, the robustness pass.** **A microphone that goes away ends the recording**: the Record page listens for the microphone's track ending and the recorder's own error, ends the recording with what had been sent, and says so with the time ("ended when the microphone stopped" in the provenance); it had kept the clock running and said the recording continued. **The upload's id reaches the server**: posted as soon as the upload exists and again until the app has it, and noted by the sidecar itself from its post-create event, so an early end always has pieces to take. **A failed end is tried again** until the app has it, with words on the page.

- **From the build, v1.23.0 (step one: the Record page with the microphone alone), the decisions it left to the build:**
  - **The encoding** is Opus in WebM at 48 kbit/s, one channel, as `MediaRecorder` makes it in Edge and Chrome; the recorder emits a piece every five seconds and the upload client sends 64 KB at a time, about ten seconds of speech, so a page that dies loses at most that.
  - **The upload** is one tus upload of deferred length into the existing sidecar, with `live=1` in its metadata; the sidecar's pre-create hook takes a deferred-length upload only for a Live recording still recording, tests the disk floor, and tests the Case owner's room against the longest allowed recording at the encoding's rate. The post-finish hook is unchanged; a Recording the page already ended is not taken twice.
  - **How an early end is detected**: the page sends a beacon on `pagehide` (a form carrying the CSRF token, since a beacon carries no headers) with how it ended; the app moves the sidecar's partial file into place and starts the pipeline from it. A recording that ends with nothing arrived is marked failed, "ended before any sound arrived". The sidecar's silence is not watched: a computer that sleeps sends the beacon when it wakes or the tab is closed.
  - **The priority** is 100, the service's `priority` field (service 0.2.0): the line runs a higher priority first and equal priorities in arrival order; `position` and `audio_minutes_ahead` count what runs before a job under that rule. The app asks 100 for every Run of a Live recording and 0 otherwise, so a Process again on one keeps it.
  - **The queue line's estimate** divides the minutes of audio ahead plus the recording's own by the speed measured over the last twenty finished jobs, sixty times real time until there are any, rounded up to the minute, "about".
  - **The page and the pauses**: the clock counts recorded time only; a pause is `MediaRecorder.pause`, a cut in the file, listed in the Provenance as "at m:ss for N s"; the level meter is an `AnalyserNode` over the microphone; the longest length is enforced by the page's clock. The Record button asks for the microphone before the Recording is made, so a refused microphone makes nothing.
  - **Provenance** rows: "Recorded live" (the sources and how it ended), "Recorded with" (the browser's user agent, trimmed), "Pauses".
  - **A Live recording's Batch** is marked `is_live` and left out of the one-unfinished-Batch rule, so recording and uploading never block each other.
- **From the build, v1.24.0 (step two: the computer's sound):** the browser offers the computer's sound only through `getDisplayMedia` with video, so the page asks for the screen and drops the picture at once, and a share made without its sound is refused with the words to tick ("Share system audio" in Edge, "Share audio" in Chrome). The two sources are merged in the browser with a `ChannelMergerNode`, the microphone on channel 1 and the computer on channel 2, each mixed down to mono, into a stereo Opus stream at 96 kbit/s. The pipeline's `_find_sides` makes such a Recording a Two-channel call by the fact of its sources, never by the heuristic, with the Sides named "This side" and "The other side". Sharing stopped from the browser's own bar ends the computer's channel alone: the microphone goes on, and the Provenance says from when ("The computer's sound: stopped at m:ss"). A meter per source.
- **From the build, v1.25.0 (step three: the people buttons and Marks):** the people expected are the Case's People (`/record/people`) plus anyone typed on the page; while recording they are buttons, one lit while that person talks; the taps and the Marks ride with the end-of-recording call (JSON, or JSON strings in the beacon's form) and are kept on the Recording as `speaker_taps` and `marks` (migration 0028), cleaned and capped at five hundred each, a Mark's word at eighty characters. The naming runs when the Transcript is stored (`queue.merge`, after `_store`): each label takes the name whose taps cover most of its speech, the ordinary rename (`segments.update(speaker=...)` plus `people.on_named`), one "Speakers named from taps" row with the count; on a Two-channel call only the first Side's Segments are named. Marks reach the viewer through the Details answer (`marks`: at, clock, word) and are drawn as times that seek the player, with Make a clip opening the Clip tool thirty seconds either side and the word as the title. The M key drops a Mark unless a field has the focus; the word box never stops the recording. Provenance gains "Speakers named from taps" and "Marks" counts.
- **From the build, v1.26.0 (step four: the Dictation tab):** `core/dictation.py` holds the DictationShare (migration 0029, with the Recording's `is_dictation` and `last_used`), the setting `dictation` (Features, under Live recording), Send to and Take back, the Memo (a Summary at the Detailed length with the shipped `dictation` template, which ships with the Recording type Dictation), the per-Dictation clock (`days_left` from `last_used`, the Retention period and warning window), the sweep (`dictation.sweep()`, run from the retention task's minute whatever Folder management says, deleting through `lifecycle.remove_recording` with cause `retention`), and the digest's block (`for_tonights_digest`, the `{dictations}` placeholder, "- (none)" under the cases line when a person has only dictations to hear about). The Dictate page is the Record page with `mode="dictation"`: the case and type hidden, everything else under More options, the start call carrying `dictation: true`, no case, no diarization. The Dictations page lists the person's Dictations newest first with the queue line, the Memo's state (Write the memo, Writing, Open the memo), who it was sent to with Take back, Add to a case (the Move to case picker), Delete; and "Sent to you". A recipient stands to the Dictation as their own through `cases.standing`, reads and exports, and cannot send, add, or delete (the owner alone, through `_my_dictation`). The mail kind `dictation_sent` and its template; the one attachment is built when the mail goes (`mail._memo_file`, the Memo's Word export), so the file is the Memo as it stands then, and the row and the share say `attached`. Send to is one colleague at a time. The Workspace's queries (`lifecycle.in_the_workspace`), the Recordings page, and the sign-out dialog leave Dictations out.
- **From the build, v1.27.0 (the Record tab and the three styles), from the maintainer's decision that the tab should hold meetings and calls as well as dictations and ask the person what they are recording:** the Dictations tab is the **Record tab** (`/record`), listing everything a person recorded from it with the style on each row; the **New recording page** (`/record/new`, also opened from a Case page with the Case preset) asks "What are you recording?" and offers three styles, each a preset in `live.STYLES` over settings that exist: `dictation` (type Dictation, no diarization, the product a memo), `meeting` (type Interview, diarization, the people to tap, the product a summary), `call` (type Meeting, the computer's sound forced on, the product a summary). A Recording type chosen under More options wins over the style's. The style is kept in the Recording's `live["style"]`; the row's button reads "Write the memo" or "Write the summary" by `dictation.product_of`, and Write makes one Summary with the template the viewer would choose for the type (the Dictation memo for a dictation, at the Detailed length; the type's summary otherwise, Standard). A shipped Recording type **Meeting** and a shipped **Meeting summary** template (what was decided, who is to do what, questions left open, what each person said) join the list. The Features setting is named **Record tab** (key `dictation`); the Send to mail reads "sent you a recording" and the template's name is "Recording sent"; the old addresses `/dictations` and `/dictate` redirect. The Cases page's Record button is gone: the Record tab is the door for a recording kept on its own, and a Case page's Record button puts a recording into that Case.
- **From the maintainer, on the v1.27.0 build, to Send to:** with Dictation by email On, the mail carries the recording itself as well as the memo or summary. Built in v1.28.0: the recording's playback copy (its original when there is none yet), attached when it is no larger than the new Email setting **Largest recording attached** (whole MB, 1 to 100, default 20, greyed under Dictation by email); a larger one is left out and one line is added to the body before the footer saying its size, the limit, and that the link opens it. Attachments are built when the mail goes, and the "Email sent" row lists the file names (never the content). The maintainer heard the caution (privileged audio in mailboxes; relay size limits) and decided so.
- **From the maintainer, on the v1.28.0 build, to the Record tab:** Stop lands on the Record tab, not the viewer, for a recording kept on its own (a case's still opens in the viewer beside its case); the new recording is marked "Just recorded" on top, and every row has a play button that plays the recording's playback copy in place, so a person checks it is the right one before Send to. Built in v1.28.1.
- **From the maintainer, on the v1.28.1 build, to the whole top bar:** "the top panel is getting a bit confusing, one says recordings, the other says record"; and the Upload page should let a person say what they are doing, as the New recording page does. Built in v1.29.0: the top bar reads **Start, Cases, My recordings, Clips, Panel, Help**. Sign-in lands on the **Start page**, which asks one question and offers Upload files, Record now (under the setting, renamed from Record tab), and Open a case (under Folder management); nothing else is on it. The Record tab is gone: its content is **Recorded here**, the first part of **My recordings**, above **Uploaded this session** (the Phase 1 Recordings page), each part saying how long it keeps things; Stop lands there, and the old addresses redirect. The **Upload page** opens with two questions above its three steps, **What are these?** (one card per Recording type the office lists, and Something else; each presets Diarize and the speaker count, and labels the recordings when they go into a case) and **Where do they go?** (This session only, or Into a case; only with Folder management on); step 2 becomes "Anything else? (optional)". The glossary gains Start page, Recorded here, and Record now, and the Recordings page entry says where sign-in lands now.
- **From the maintainer, on the v1.30.0 build, to the Upload page:** "speaker diarization can be spotty enough that for now I never want it selected by default. So I don't want to give them a bunch of mode choices"; the Start page's upload door should say a batch is fine; "one simple clean page"; and "a clear indicator that diarization isn't perfect when they decide to turn it on themselves". Built in v1.30.1: the What are these? cards and their presets are gone; the page asks only where the files go (when Folder management is on) and then takes the files; Diarize is "Tell the speakers apart", off unless ticked, with an amber notice shown while it is on saying it is not always right and the labels are guesses until checked; step 2 is "Settings (optional)"; the Start page's card reads "One recording or a whole batch".
  - **The fast lane, built in v1.31.0** ahead of step five: the `whisperx-fast` Compose service under the `fast` profile, its own state folder, the same model; `./transcribe fast-lane on|off` and an install question; `WHISPERX_FAST_URL` in `.env`; a Run remembers its lane (migration 0030); a Live recording's Runs go to the lane when it answers and to the batch service at the live priority when it does not; the Status page's Fast lane card; `./transcribe check`. Chapter 3's "smaller model" was corrected to the same model at the build, for principle 2.
  - **Step five, transcription during the recording, built in v1.32.0** as the chapter describes, with these decisions left to the build: a stretch is five minutes of recorded time and a pause closes one when it holds at least twenty seconds (a shorter one runs on); the page tells the server a stretch has closed once the piece holding its end has been sent, and the media worker cuts it from the sidecar's growing file (or the original, once taken), prepared and loudness-normalised on its own, checking the cut is the length the page said and trying again a few times while the last pieces arrive; each stretch is a Run of the recording's one open Job (`Job.open`, `Run.stretch`, `Run.offset_seconds`, `Run.seconds`, migration 0031), sent at priority 100, with a recording that has ended at 90 and uploads at 0; the Job is closed at Stop with the tail as the last stretch, and a stretch that failed while recording is cut again then. **Speakers across stretches** differ from the chapter's "one pass over the whole audio": the service has no diarize-only request, so each stretch is diarized on its own with `return_speaker_embeddings`, and the labels are matched across a Side's stretches by cosine similarity of their voice embeddings (0.72 and above is one person; numbered in the order voices first spoke); the taps then name them as before. The Transcript is merged by time with each stretch's times and word times shifted by its offset; the Provenance says "Transcribed while recording, in N stretches". Process again transcribes the whole file in one, as before. The live facts are changed under a row lock, since the page and the worker both write them. **From v1.94.0** the service has the diarize-only request the chapter wanted (service 0.4.0, `task=diarize`, the `turns` in the result), and under Nemotron, whose stretches carry no voice prints, one Speakers pass over the whole recording runs at Stop on the fast lane once the Transcript is on the page: a Job of kind `speakers` (migration 0064) with a Run per Side over the whole prepared audio; each Segment takes the Speaker of the turn that covers most of it, numbered in the order people first spoke, a Segment a person renamed keeps its name, the taps name them again, and the Provenance says the speakers were matched over the whole recording or that the pass failed. Under pyannote the voice matching at merge stays and no pass runs.
  - **The Interpreter's first slice, built in v1.33.0**, text only, with these decisions left to the build and one departure: **one transcription per Turn, not two.** The chapter had Whisper hear a Visitor's Turn twice, once as spoken for the Readback and once translated to English; the build asks the service once, for the words as spoken and the language heard, and asks the engine for the translation in both directions with one fixed prompt (`prompts.TRANSLATE`, register neutral and polite, nothing added). Half the GPU work per Turn, one code path, and the engine is required anyway. The Session is a Live recording of the style `interpreter` (a Dictation's clock when it has no Case), its Turns are rows of their own (`Turn`, migration 0032: side, typed, start, end, language, heard, translation, state), each Turn's audio is posted by the page on its own the moment the pause ends (a second recorder per Turn beside the one streaming the whole Session), heard on the media queue (the fast lane when it answers, at priority 100, waited for inside the task) and translated on the LLM queue; the side is decided by the language heard when no button was held; a Session left to hear its language settles it at the first non-English Turn, with the row "Language settled"; Stop builds the Transcript from the Turns, one Segment each, with two new Segment fields, `language` and `translation`, shown under the words in the viewer and the Word export. The Interpreter is a door on the New recording page rather than a fourth radio card. Not yet built from the chapter: the Voices and their four settings; the notice's translation for a language other than Spanish (English alone until then); the bilingual side-by-side export layout (the translation sits under each line instead); the shipped **Interpreted conversation** summary template. Pause and the shortest Turn are tuned in the room (three quarters of a second; half a second).
  - **From the maintainer, on the first Session (v1.33.1):** "it's only saying thanks gracias, no matter what I say in spanish" and "this needs to be very intuitive, no confusion on who should be speaking". Built in v1.34.0, amending the chapter's turn-taking: **whose Turn it is is never guessed.** One of the two buttons is always lit (Staff at the start); the person taps theirs and speaks; the lit column says "Speak now" in its own language; a Turn ends at the pause and carries its side, so the service is told the language every time and the language-decides-the-side rule of the chapter is withdrawn as the default (it remains only for a Turn posted without a side). The Turn's sound is cut from a rolling buffer of raw samples at 16 kHz with half a second of lead-in and sent as WAV, in place of a second recorder started at the onset, which lost the first syllables and gave the recogniser short quiet clips. Whisper's made-up thanks and sign-offs on such clips ("Thank you", "Gracias", and a short list) are refused as nothing heard. A service that is away when a Turn arrives is asked again every five seconds, four times, before the Turn is written off. The Turn-taking setting's choices are now Tap and Hold, Tap by default.
  - **From the maintainer's first Teams call (v1.35.1), three amendments in v1.36.0:** the call style no longer separates voices within a side by default (each side's channel is one speaker: "This side", "The other side"), with a **Tell the speakers apart** tick under More options that follows the style (on for a meeting, off for a dictation and a call) and may be changed; a speaker rename or merge in the viewer is remembered on the Transcript (`speaker_changes`, migration 0034) and **Undo** puts exactly the moved Segments back, newest change first (Phase 1's viewer chapter gains the same amendment); and a Recording may be **renamed** after the fact by the people who work in it, the file name kept (the row "Recording renamed", carrying no title).
  - **The microphone check, v1.35.1**, from the maintainer's report of a flat level bar with the taskbar showing the microphone in use, after a Remote Desktop session: the Record page gains a microphone chooser (the browser's list, remembered per computer), a live level before Record, and a warning when nothing reaches the app for five seconds before, or eight seconds into, a recording; "Remote Audio" is named when seen. No setting; the page decides nothing for the person.
  - **Withdrawn in v1.35.0.** The maintainer deferred the Interpreter after the first live sessions (chapter 5). Migration 0033 removes the Turn table and the two Segment fields; the media worker leaves the service's network; the page, the settings, and the door go. The amendments above stand as the corrected design.

## Sources

The maintainer's brief of 2026-09-06: live transcription for staff who today take notes by hand; office computers only; Zoom, Teams, and jail-call platforms played on the computer; attorneys decide what to record; the finished transcript rather than a draft; Spanish as the most frequent other language; dictation shared inside the app and, at the office's option, by email.

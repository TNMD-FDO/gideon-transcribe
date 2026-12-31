# Gideon Transcribe

Local transcription, translation-to-English, and speaker diarization for the office, with LLM help, running entirely on one AI server the office runs itself. This glossary is the vocabulary for the app, its tickets, and its documents.

## Language

### Media and output

**Recording**:
An uploaded audio or video file. Its uploaded bytes are never changed; everything the app plays or listens to is made from them.
_Avoid_: file, upload, media (as a noun for the item)

**ASR audio**:
The prepared sound track, made from a Recording, that the WhisperX service listens to. Preprocessed and reduced to one channel; never heard by users.
_Avoid_: normalised audio, wav (implementation terms)

**Playback copy**:
The version of a Recording the browser plays and scrubs. Every Recording gets one; the uploaded bytes are never served to the player.

**Preprocessing profile**:
The named set of audio clean-up steps applied when making the ASR audio. Every recording is given Standard. (A setting was to let an Admin choose a default; nothing ever read it, and it left the Panel in v1.315.0.)

**Two-channel call**:
A Recording the app has detected as a phone call with one party per channel. Each channel is a Side, and the Sides are the Speakers unless the user asks for Diarization.

**Side**:
One distinct sound source of a Recording, transcribed on its own: a channel of a Two-channel call, or a separate audio track. Most Recordings have one Side. Speakers are labelled by Side.
_Avoid_: channel, track (those are the technical facts a Side is made from)

**Speaker-count hint**:
The user's guidance to Diarization, until v1.271.0: let the app decide, exactly a number, or between a minimum and a maximum. It was pyannote's alone; the app tells voices apart with Nemotron, which counts them itself (ADR 0032), so no page offers a hint now, and from v1.273.0 the transcription service refuses one (ADR 0033). A Recording given one in the past keeps it, and its Details tab says so.

**Provenance**:
The record kept for every Recording of where it came from and how it was processed: the original name, hash, uploader, technical facts, and every setting and model used. Shown in the Details panel and on every export.

**Clip**:
A user-chosen span of a Recording, marked by a start and an end, with its own title and note, rendered as a playable file for use outside the app (hearings and the like). It carries every Side of the Recording and can be made as soon as the Recording plays, before its Transcript exists. Its transcript excerpt and caption file are built from the Transcript at download time; captions can also be burned into the picture, and only those can go out of date.
_Avoid_: excerpt (that is the text that goes with a Clip), cut, segment (that is a Transcript unit)

**Clips page**:
"Clips" in the Rail (the page's heading reads Clips since v1.89.0): one table of every Clip the person saved, under a heading row for each place it lives, with Download all. Before v1.30.0 it listed the Workspace's Clips only. See My clips.
_Avoid_: clip library

**Adjust**:
Changing a saved Clip's start, end, or options, which renders its file again and clears its downloaded mark. Changing only the title or note is a Rename and renders nothing. Adjust, Rename and Re-render belong to the people the Recording belongs to (its uploader, the members of its Case); deleting a Clip is theirs and, from v1.242.0, any Admin's.
_Avoid_: edit (that is a Correction), re-cut

**Compilation**:
Several Clips of one Case joined into one file, in an order a person chooses on the arranging page, with a title of its own (v1.306.0). By the person's choice it carries a title card at its start (its title, a second line the person types, how many Clips and how long, for four seconds; v1.308.0), a card before each Clip (its number, title, what it is from and when, for three seconds), where each Clip is from on every frame, and captions burned in. It comes down as the one file with a list of its Clips as a Word document and captions as a file. Once made it keeps its own copy of each Clip: a Clip adjusted, renamed or deleted afterwards changes nothing in it, and it is changed only by a person pressing Change the clips or the order. It lives on the Case's Clips tab, above the Clips, and goes with the Case. The maintainer chose the word on 2026-12-20.
_Avoid_: supercut, reel, highlight reel, montage, sequence, joined clip, playlist

**Set**:
A name the members of a Case give to some of its Clips, to say which they mean to use together: for example "For the motion hearing" (v1.308.0). A Set moves nothing: a Clip stays under its Recording and its day, can be in several Sets or in none, and a Set belongs to one Case. Every member of the Case sees the same Sets and puts Clips in and takes them out, on the Case's Clips tab; an Admin who is not a member sees them and changes nothing. A Set exists while a Clip is in it, so there is nothing to tidy. The name is 40 characters at most, one to a Case whatever the capitals, and a Case holds sixty. The maintainer chose the word on 2026-12-20. Not the "sync set" or "frame set" of other entries' avoid lists.
_Avoid_: label, tag, topic, folder, playlist, collection, group, category

**Multiview**:
Several videos of one Case playing side by side, in step, on a page of their own under the Case's Clips tab (v1.309.0, Phase 13 chapter 14). It is built on the page where it plays: a person drags the Case's videos in from a tray and sees each as it lands. A video lands where its Recording's clock puts it (read from its picture, from its path file, or where it was placed), and a video with no clock known lands where the line stands and is placed by hand. Each camera has **Earlier** and **Later** under its picture, a ruler to drag there, and a bar to drag on the strip; a move made there is the Multiview's own and changes neither the Recording's clock nor any Incident. A Multiview belongs to the Case: every member sees it, changes it and cuts Clips from it, and from v1.317.0 so may an Admin who is not a member. It holds as many videos as the office's Cameras on the wall setting says, a video can be in several Multiviews and in an Incident besides, and nothing has to be made an Incident first. A Clip cut from it is a several-camera Clip that keeps its own copy of where each camera sat, so a later change to the Multiview changes no Clip. **Make an incident** makes an Incident of its videos, each camera where the Multiview has it, and leaves the Multiview as it is. The maintainer chose the word on 2026-12-21. Not the Wall, which is an Incident's cameras playing on the Incident page.
_Avoid_: multicam, mosaic, split screen, video wall, grid (as a name for the whole)

**Transcript**:
The text produced from a Recording: ordered Segments with timestamps and Speaker labels.
_Avoid_: transcription (that is the process), output

**Segment**:
One timed span of a Transcript attributed to one Speaker. Under the Qwen3-ASR Recogniser, and under Cohere Transcribe from v1.320.0 (ADR 0035), it carries its own language (ADR 0025, v1.160.0) and, when the chat engine translated, its English beside the words As spoken (ADR 0026; not yet built).

**Speaker**:
A voice label in one Transcript, optionally given a name. Diarization creates Speakers, and the Sides of a Two-channel call are Speakers too. Inside a Case, Speakers given the same name are one Person.

**Call system**:
The recorded voice of a prepaid-call system on a jail call, as a Speaker of its own on the Transcript: its announcements ("this call is from...", "you have one minute remaining") and prompts, found by a shipped, editable list of phrases (v1.138.0, the voice plan's first release, behind the Admin's switch Call system) and by the lines the recogniser cut short between its announcements (v1.139.0); on a Recording with no type, three lines carrying the phrases are enough for the pass, with the type left to a person (v1.149.0); and from v1.159.0 by sounding like the Phone system voice (see that word). It has no Role, no name and no Voice print; the Speaker check and Suggest names never see it; its lines stay under its own label and colour, and the memo says "the call system announced".
_Avoid_: the system (alone), the recording (that is the Recording), IVR, announcement voice, the operator

**Phone system voice**:
The phone system's own voice print, kept for the office (v1.159.0; Phase 5 chapter 2, "The phone system's voice"): taught from the Call system's lines by their words on every jail call as it lands, one print per phone system the office meets (a call whose announcements sound like none makes another), shown on the Voices place under the **Phone systems** tab with its name, who heard it when, and the month's counts. In the voice step's reading of a jail call, a line that sounds like the phone system and not like any party, next to a line the words found (or a very strong match alone), is given to the Call system by its voice, under a ceiling per call; every such line carries "by voice" and **Not the system** on the guided Speakers page. A new phone system starts listening, not moving: it counts what it would give until an Admin starts the giving; three lines given back in a month stop it. Never a person, never named by a card, never teaches from a line given by voice. Content, never logged or exported.
_Avoid_: system print, robot voice, the machine

**Diarizer**:
The model that tells a Recording's voices apart: Nemotron 3 Diarization, always (from v1.270.0, ADR 0032; up to eight voices, no token). Until then it was a Panel choice between Nemotron (the default from v1.80.0) and pyannote community-1, which split the Recordings from before v1.80.0; pyannote was taken out of the transcription service in v1.273.0 (ADR 0033), with its gated model and the Hugging Face token it needed. The Transcription defaults page says which it is, in a box that is not a setting; a Recording's Details tab says which split it. Phase 5 chapter 4.
_Avoid_: engine (the AI assistant's word), model alone, "speaker separation model"

**Diarization**:
The step that separates a Recording into Speakers. Always a user choice per Recording. The app counts the voices itself, up to eight; the speaker-count hint that came with the choice left the pages in v1.271.0. The pages call the choice "Diarize" and carry a short warning that automatic speaker separation is sometimes wrong. On a Two-channel call it runs per Side with the app deciding the count; a Side with one Speaker is labelled by its Side alone.
_Avoid_: separate speakers (in a label), speaker identification (that is naming)

**Spoken language**:
The language of the speech in a Recording, chosen by the user or detected by the WhisperX service. From v1.320.1 the Upload page asks it only when Translate to English is ticked, in a box (Spanish, another language, or Not sure), and keeps none for a plain transcript; the New recording page still has its list. A Transcript is in the Spoken language unless Translation applies. Under the Qwen3-ASR Recogniser (ADR 0025), and under Cohere Transcribe from v1.320.0 (ADR 0035), each Segment carries its own language and the Transcript's is the most spoken.
_Avoid_: source language, detected language (detection is one way the Spoken language becomes known)

**Recogniser**:
The model that writes the words of a Transcript. From v1.270.0 (ADR 0032) it is fixed by how the Recording was made: **Qwen3-ASR** for an upload (the 1.7B model with its forced aligner, in a container of its own, the audio cut by the service into pieces of about 45 seconds, the lines built from the aligner's words, each piece in its own language), and **Whisper** for a recording made in the app (large-v3 or turbo, the Panel's Whisper model for live recordings), written while the person is still speaking. From v1.160.0 (ADR 0025) until then it was a Panel choice, Whisper by default. Each Transcript records which wrote it. Phase 1 chapter 7, "The recogniser". From v1.320.0 (ADR 0035) an upload is written by **Cohere Transcribe** (the 2.0 model, in a container of its own, the same pieces, its own times for the words, punctuation, no Vocabulary), and the Panel's **Recogniser for uploads** on Transcription defaults goes back to Qwen3-ASR for as long as both are installed; an upload in a language outside Cohere Transcribe's fourteen is Whisper's. Phase 1 chapter 7, "Cohere Transcribe writes uploads".
_Avoid_: engine (the AI assistant's word), ASR model (on a page), model alone (that is Whisper's large-v3 or turbo), Cohere alone (on a page; the company makes other models), selector, toggle (the row is Recogniser for uploads)

**Sureness**:
How likely Cohere Transcribe held the words it wrote for one piece of an upload (a stretch of about 45 seconds the service cuts the audio into; not a Piece of an installation): the mean, over the piece, of the logarithm of the likelihood it gave each word-part (ADR 0035; Phase 1 chapter 7, "Cohere Transcribe writes uploads"; v1.320.0). Near zero on clear speech; a piece under -0.3 is one the model was **unsure of**. It is the ground of the Audio not clear banner for a Run Cohere Transcribe wrote: a twentieth or more of the Run's words in such pieces, with at least a hundred words written. A word for the specification, the code and the Run's own record; no page prints the figure, and the one place a person meets it is the Details row of **Doubtful words** ("the recogniser was unsure of 1,204 of 8,310 words"). It says nothing of whether the words are right: the model is sure of the radio.
_Avoid_: confidence, confidence score, low confidence, probability (on a page), accuracy, quality score, certainty

**Translation**:
Producing an English Transcript from speech in another language, either because the user chose "Translate to English" or because the Recording holds more than one language. Always to English. Under the Whisper Recogniser the service translates and the original-language text is not kept. Under the Qwen3-ASR Recogniser (ADR 0026, 2026-10-26; v1.162.0), and the same under Cohere Transcribe from v1.320.0 (ADR 0035), the Recording lands in the language spoken and the chat engine writes the English afterwards, line by line with the same times, in a run shaped like the Speaker check's; the words As spoken are kept beside the English, and the Recording reads "English to follow" while the run waits and "English, 43%" while it works (the lines written of the lines to write, v1.256.0), until the run is done; a run that ends with lines left says "English for 3 lines not written", and each such line is marked "No English". An English that is the same as the words as spoken, on a line of three words or more, is the line handed back and is asked for again; only what comes back the same when asked for by itself is taken as it comes (v1.320.3). Where a language was chosen in the box and Cohere Transcribe wrote the words, every line is sent for English under that language, the lines labelled English too, so a line that changes language part way has its other part written in English; a line already in English comes back as it was (v1.320.4). A translated Transcript is marked in the viewer and carries the Translation notice on every export.

**As spoken**:
The words of a Transcript in the language they were said in, kept beside the English when the chat engine translated (ADR 0026): one Segment, two texts, the same time and Speaker. The recording page shows one at a time, the English by default, with the switch **English | As spoken** in the Transcript's head; the Word export offers "with the words as spoken". A Correction is made on the words as spoken, and its window's English is written again. Phase 1 chapter 7, "Translation from the words as spoken".
_Avoid_: original (alone), source text, bilingual view, interlinear

**Translation notice**:
The admin-set wording printed on every export of a translated Transcript, saying the text is a machine translation and not a certified one; a second wording for an English the chat engine wrote from the words As spoken (ADR 0026).

**Transcription notice**:
The admin-set wording printed on every export of a Transcript that was not translated, and from v1.248.0 shown above the words on its page: that an AI model generated the transcription, that it may contain errors and is to be confirmed against the recording, and that it is not a certified transcript. A second wording stands in its place when a model told the speakers apart (Diarization), naming both models; a translated Transcript whose speakers were told apart gains one sentence at the end of its Translation notice. An export carries one notice, never both. The `{model}` it prints names the Recogniser from ADR 0025 by its whole name, and `{voices}` the Diarizer.

**Export**:
A file a user takes out of the app from a Transcript, Summary, or Chat: a Word document, a plain-text file, or Captions. Exports and Clip downloads are the only ways anything leaves a Workspace.
_Avoid_: download (that is the act; the Batch download and Download everything are zips of exports)

**Processing record**:
The Provenance record as printed on the last pages of a Word Transcript export, with the Segment and Correction counts and who exported it when.

**Captions**:
The SRT file exported from a Transcript, one cue per Segment, carrying no notice. A Clip's Captions are timed from the Clip's start, and a Clip can burn them into the picture.

**Download everything**:
The zip offered at sign-out holding, for every Done Recording, its Word Transcript with its Summaries and Chats inside plus its plain-text file, and every Ready Clip with its excerpt.

**Vocabulary**:
Names and terms supplied to improve recognition for a Recording or Batch.
_Avoid_: hotwords, initial prompt (implementation terms)

**Office Vocabulary**:
Names and terms an Admin keeps for the whole office, sent with every Run ahead of the Batch's own Vocabulary.

**Case vocabulary** (on the page, "Names and places"):
The list a Case keeps of names and places, each with its Also heard as spellings, carried into every Recording added to the Case (the names, between the Office Vocabulary and the Batch's own), into Search and Find (the spellings as forms, marked also heard as) and into what Gideon is told. A Person of the Case is an entry by itself, read-only in the block since v1.156.0: their Also called names and Also heard as spellings are kept on the person's card on the Speakers tab. From v1.156.0 the names of the voices the Case owner's unit keeps go to recognition too, each voice with a switch at the Voices place. No Transcript is ever rewritten by it. Phase 9 chapter 2.
_Avoid_: alias list, dictionary, glossary (this file is the glossary), find and replace

**Also heard as**:
The spellings the engine has been heard to give a name or place, listed on its Case vocabulary entry; a Search hit by one is marked so, after the exact hits. Phase 9 chapter 2. Never sent to recognition.
_Avoid_: alias, nickname, misspelling, variant

**Also called**:
The names people use for a Person on the recordings ("Mama", "Coach", a first name where the Role has the full name), listed where the Person is identified, beside Also heard as (ADR 0021; v1.140.0, on the case page's Case vocabulary). Each goes to recognition as vocabulary, to the name rules of Suggest names, to Search and to Gideon; a name reached through one carries it as the reason on the card. Neither list labels a Speaker or rewrites a word: the label on every page is the Person's name.
_Avoid_: alias, nickname (as the field's name), AKA, variant

**Follow mode**:
The viewer behaviour that keeps the current Segment in view while the Recording plays. On by default; pauses while the user scrolls the Transcript by hand and resumes on request.

**Correction**:
A user edit of a Segment's text in the viewer. Marked on the Segment and recorded in the audit log. Where the words As spoken are kept, the Correction is made on them and the English of that window is written again (ADR 0026).

**Timeline**:
The waveform strip in the viewer, used to seek and to mark a Clip by dragging; split into one lane per Side on a Two-channel call. The Incident page's strip of lanes is not the Timeline, a Chronology is a list of Events (Phase 6), and the case's chronology (Phase 10) is a Chronology too, never a timeline.

**Stage**:
The viewer's left-hand column on a window 1280 pixels or wider: the picture, the transport under it, the line being spoken, and Describe this moment, resizable by its right edge. On a narrower window the picture sits beside the title and the transport under it; a sound recording has no stage at any width. Avoid: Bench (the right-hand column of v1.4.0 to v1.45.1), player pane, dock (that is the laptop's arrangement of the same things).

**Work area**:
The viewer's tabbed area beside the stage: Transcript, Clips, Summary, Chat, Moments and Details, one at a time at the full width of the area. Avoid: sheet, Bench, panel column, drawer.

**Marking strip**:
The line under the Timeline that shows a marked Clip range with its length, Preview, Save clip and clear. Marking a Clip by any route fills it and never changes the tab; Save clip opens the Clips tab.

**Speakers page**:
A page of its own for one Recording, opened by Manage speakers on the Speakers strip and left by Done, whose one job is saying who each Speaker is: the Recording playing at the top right, a card per Speaker down the left with its Samples and its name box (the Case's People first), a Lane per Speaker under the player, and the Transcript's Ledger under the Lanes filtered to the Speaker in hand. Rename, merge, giving one line to a Speaker, Suggest names and Undo are the viewer's own. Avoid: speaker manager, tagging window, suite (the maintainer's word for the ask, not the page's name).

**Speakers window**:
The Speakers page opened in a window of its own by Open in a window (from v1.50.0; before that, a window of its own opened by Tag speakers, with the player, the line being spoken and a roster with number keys). It plays the Recording; whichever of the recording page and the window played last has the sound, and the other follows. Any tab of the work area opens in a window of its own the same way, kept in step with the page. Avoid: pop-up, dialog, floating panel.

**Lane**:
One Speaker's row on the Speakers page's timeline: the Speaker's name at the left and, across the width of the Recording, a block for every stretch that Speaker talks. The Lanes are the page's scrub bar: a press seeks there, and dragging one Lane's head onto another merges the two Speakers. Avoid: track, swimlane, timeline row.

**Speaker picker**:
The one control the app shows wherever it asks whose a line or a voice is (v1.142.0; the voice plan's section 13): the speakers on this Recording with a play for their Samples, the Case's People not yet on it with a Preview of their voice, and Someone new. It chooses and never corrects: a wrong Sample is fixed on the Speakers page's card ("not this voice"). On the recording page, choosing a name already on the recording asks first whether one line, several lines or the whole Speaker is meant, and nothing joins until a person says so (v1.283.0). From the change specified on 2026-12-15 a name chosen there goes on Line by line, and that question is left for a Speaker of one line. Avoid: dropdown, speaker menu, chooser.

**Sample**:
One of up to three lines of a Speaker that the Speakers page offers to play to hear the voice, chosen from the first, middle and last thirds of that Speaker's lines and a few seconds long, never a line whose timing is a guess (v1.141.0); where the voice step has run, the lines nearest the Speaker's voice print (v1.142.0). Playing a Sample plays the Recording from half a second before the line's start and pauses half a second after its end. A Sample that is not the Speaker is given to whoever it is with "not this voice" on the card, through the Speaker picker. Avoid: snippet, excerpt (that is a Clip's), clip.

**Swap**:
Exchanging two Speakers for a stretch of a Recording on the Speakers page, from one time to another: every line of the first in the stretch becomes the second's and the other way round, in one press, remembered for Undo. The shape a diarizer's error takes when it confuses two voices for a passage, and what the Suggested corrections offer when a run of them lies between the same two Speakers. Since v1.56.0. Avoid: flip, exchange, relabel.

**Correct multiple lines**:
The act, on the recording page (v1.283.0; Phase 5 chapter 3), of giving several lines to one Speaker in two steps: tick the lines in the transcript, whoever each is under (Shift ticks every line in between), then say who said them, a new Speaker without a name first. One change, one Undo, one audit row; the Speakers the lines left keep their other lines. Opened from the button of that name above the transcript and from the foot of the list a Speaker's name opens; with Line by line (specified 2026-12-15) the list has no foot and the button is the one way in. Avoid: bulk edit, multi-select, reassign, relabel.

**Listen again**:
What the voice step does after a person moves lines between Speakers (v1.283.0; Phase 5 chapter 2, ADR 0021 noted 2026-12-15): on a recording in a Case where the voice listens and Remember voices across a case is on, the lines the touched Speakers hold now are read again, each one's print on the recording is made again, a Person's share of their Voice print from that recording is replaced, and a share that can no longer be made is set aside. A quarter of a minute after the last change, outside the Queue. The page says what it did under the Undo line, and offers **Listen again** when the voice could not. From v1.318.0 (Phase 5 chapter 2, "Every name teaches a voice"): the same listening after any name a person gives or accepts, on a Recording of any type in a Case, no longer only where the Recording's type is under Voices help the check; and once for the whole of each Recording in a Case, for the Speakers nothing is kept of yet. Avoid: retrain, relearn (the code's word), re-embed, re-read (that is the proposals', or the clock's).

**Catch-up**:
In force from v1.318.0 (Phase 5 chapter 2, "Every name teaches a voice"; ADR 0021 noted 2026-12-28): what the app does by itself after the upgrade that carries it, and whenever Remember voices across a case is turned on. In every Case, each Person already named is listened to on each Recording where they hold lines and no share of their Voice print comes from, and the Speakers nobody has named get the kept vector a list or a Sounds like compares. A Person whose voice was unlearnt is left alone until named again. One Recording at a time, outside the Queue and only while the Queue is empty, with nothing for anyone to press; the Case's Speakers tab says how far it has come, and the audit log gains "Voices caught up" for the Case, counts only. On pages: "The app is listening to the people already named in this case, to learn their voices". Avoid: backfill, migration, re-index, bulk learn.

**Line by line**:
How a Speaker takes a name on the recording page (v1.284.0) and on Manage speakers (specified 2026-12-15, Phase 5 chapter 3; built there in v1.286.0): a person says who the Speaker is, then the app plays each of that Speaker's lines in turn and the person answers yes or no to each. One button then gives the name to the lines answered yes and to no other; the lines answered no keep the app's label, to be named next; one Undo takes it back. On pages: "Lines for <name>", "Is this <name>?", "Yes, <name>", "No, someone else", "Who next?". It changes how a name goes on, never how the app tells Speakers apart. Avoid: propagate, auto-name, confirm each, wizard, walk (the code's word).

**Checked line**:
A line of which a person has said, for that line itself, whose it is (v1.284.0, Phase 5 chapter 3; kept for each line, and shown on Manage speakers since v1.286.0, as a tick on the line and in the counts): by a yes to it Line by line, by pressing it to begin, or by giving it to a Speaker singly or among lines they ticked. A line that took a name with its whole Speaker is not checked, nor one taken unheard by "The rest are all". On pages "checked", and always a person's doing: "N of M lines checked by a person". It is a count for people and holds nothing back. Never the Speaker check's doing: a line the check proposed and nobody answered for is not checked. The word is the maintainer's to change. Avoid: verified, confirmed, approved, validated, reviewed (that is a Recording's mark).

**Skipped line**:
A line a person heard while naming Line by line and gave no answer for, because they could not tell whose it was (v1.285.0, Phase 5 chapter 3). It keeps the app's label, takes no name and is not a Checked line. The app records nothing against it: the Speaker check's proposal for it, if any, stays open, and the line is asked again whenever its Speaker is next named. On pages: "Not sure, skip", "skipped". Not Cannot tell who, which is an answer for a whole Speaker. Avoid: unknown line, unsure line, passed.

**Cannot tell who**:
A person's answer, on Manage speakers, for a Speaker without a name whose voice they cannot place (specified 2026-12-15, Phase 5 chapter 3; built in v1.286.0): the Speaker keeps the app's label, leaves the list of things left to do, and its lines are counted apart. On pages: "I can't tell who this is", "can't tell who", "N lines nobody could place". It can be named at any time afterwards. Avoid: unknown speaker, unidentified, orphan, loose line, unassigned.

**Voice print**:
Phase 5 chapter 2, in force from v1.144.0 (ADR 0021, 2026-10-19; the voice plan's V4): one vector per Person in a Case, a field of the Person, learnt only from the names and matches people accept, a correction of lines by hand among them since v1.283.0 (Listen again) (each part from one recording, with how it came, who and when: the Chain) and the mean of its parts, that lets the app say an unnamed Speaker in another Recording of the Case **Sounds like** that Person. Behind the Admin's switch Remember voices across a case, Off as shipped. Content, never logged or exported, never across Cases, deleted with the Person, by Unlearn, or when the switch goes off. While the switch is on a Speaker check's run keeps one vector per Speaker label so a Speaker named later can teach a print; the per-line vectors still go when the check is done. From v1.318.0: every line under a name a person gave or accepted teaches the print, on a Recording of any type in the Case, and names already given are taught by the Catch-up. Avoid: embedding (on a page; the service's word), voice signature, biometric.

**Sounds like**:
The proposal a Voice print makes (v1.144.0): after the Speaker check's one run on a Recording inside a Case, an unnamed Speaker whose voice print is near a Person's is shown on its card on the Speakers page as "Sounds like <Person>", rated high or medium by the weakest link (the score, a print from one recording, the voice heard for under ten seconds, and from v1.150.0 a print taught on another kind of recording, which rates medium at most and says so; low is never shown), with the Person's voice to play from the recordings that taught the print, and Accept or Not them. Two People over one voice are a conflict, offered together with Neither; a Side named by the Side rule that does not sound like its Person is an alarm that asks and never renames. Accepted or declined on the card and nowhere else; the Case's Speakers tab lists what waits and points back. Never "is". Avoid: identified, recognised as, voice match (the row's name in code only).

**Unlearn**:
On the Case's Speakers tab, on a Person with a Voice print (v1.144.0): deletes the print, returns every Speaker the voice named to unnamed and marks it on its card ("was <Person>, by voice"), withdraws the matches waiting, and leaves every name given by hand. The box lists each recording by what happens to it, from the Chain, before anything is pressed. An audit row of counts. Avoid: forget (that is the Admin's switch going off, for every print), reset.

**Unit**:
A part of the office with a voice book of its own (v1.146.0; Phase 5 chapter 2, the unit's voice book): a name the Admin lists on the Sign-in page with how the directory tells its accounts, in one of four forms (v1.147.0): the directory folder its accounts sit under, a group they are members of, an attribute of the account, or everyone. Each sign-in reads the account's **folder chain** (its directory path with the account's own name and the domain parts set aside), its membership of the groups the lines name and the attributes they name, and places the account by the first line that fits; an Admin may pin any account's unit by hand on the People page, which the directory then leaves alone, and a Local admin's unit is always by hand. A Case belongs to its owner's unit. An Admin is in one unit like anyone and reads every unit's book. Avoid: team, department, group (that is the directory's sign-in group), OU (on a page; the directory's word, used only in the setting's help).

**Voice book**:
The unit's known voices (v1.146.0): one print per kept name per unit, the mean of the case prints that teach it weighted by the seconds each heard, with the name, the Role, who kept it and when, and the cases that teach it. Shown on the Voices place on the rail ("The <unit> unit's known voices"; an Admin's "Every unit's known voices", one tab per unit) with Forget as its one action. Behind the Admin's switch Keep voices for the unit, Off as shipped, which needs Remember voices across a case; Off deletes every book, the cases' prints and names stay. A book never proposes on its own; it answers a Check against the unit's voices. Content, never logged or exported, read and written by its unit only. Avoid: office voice prints, voice database, gallery, watch list.

**Keep for the unit**:
The act, on the Case's Speakers tab (v1.146.0), of putting a Person's Voice print into their unit's Voice book: a button under a Person with a print, in any Role or none since v1.158.0 (ADR 0024; until then a Role the Admin's list allowed, never a client's side or a witness), with a box that says what it means; kept, the line reads "Kept for the <unit> unit · since <date>, by <who> · this case teaches the book" with **Stop keeping**, which removes this case's share. The case keeps teaching the book while the Person is kept. An Admin's button is "Keep for a unit..." (v1.157.0): tick boxes for the office's units, several at once, whatever unit the case or the Admin is in, with "Also keep for" and "Stop keeping", per unit, in the card's menu; everyone else keeps for the case owner's unit only. Avoid: enrol, register, share the voice.

**Check against the unit's voices**:
The press, on an unnamed card of a recording in a Case with a Voice book (v1.146.0), that compares the Speaker's print on this recording with every voice in the book and answers on the card a few seconds later: a Sounds like with the pill "the unit's voices", a conflict offered together, or "No voice in the <unit>'s book sounds like <Speaker> · N compared" with Check again. Never automatic; greyed with the reason where the voice did not listen on the recording or the speaker has too little clean voice. Accept adds the Person to the case with the book's name and Role, names the lines, teaches both prints and keeps the Person for the unit; Not them counts against the book's print. Avoid: identify, look up, search the voices.

**Guided page**:
The Speakers page from v1.148.0 (Phase 5 chapter 3, "The guided page"): the process a person follows on a recording, one question at a time with its context beside it, under a **Guide** at the top that says where they are (the Step and the count inside it), what to do now (one sentence), what comes next (one primary) and how to go back (Back, Undo, a finished Step pressable). Three Steps where the voice listens (Who is speaking, Lines in doubt, Done, the stages of Voices first), two elsewhere (Who is speaking, The check's proposals). The page as it was before is the **Classic page**, under Tools, for the lanes, zoom and Swap two speakers until the second release. Since v1.286.0 the page goes Line by line ("Manage speakers, line by line"): two Steps for each Speaker in turn, Say who and Yes or no to each line, in three columns (the Speakers on this recording, the question, the Transcript with the picture); Lines in doubt, The check's proposals and Done are no longer Steps of it, and the Classic page keeps the check's proposals. Avoid: wizard, flow, tour, stepper.

**Lines in doubt**:
On a Recording the voice listened to (v1.145.0), the lines the Speaker check puts to a person at its second stage, found by the voice alone from the prints it built: a line whose own print sits nearer another speaker's than its own, a line the voice cannot tell between two (folded), and a line that carries two voices (a split at the word). The words read them afterwards, with the names in hand, as a second opinion on each row. Avoid: proposals (the words' word), suspects, flags.

**Hint**:
A name the words point at, shown on a Speaker's card as evidence (v1.145.0): "The words point at a name: Riley", the quote with Play and whether it was said by this voice or to it. Never an Accept of its own; Name or merge... opens with the name typed. Before v1.145.0, and still where the voice is off, the same finding is a Suggestion with Accept and Reject. Avoid: suggestion (where the voice listened), guess.

**Stage**:
One of the three steps of the Speakers page where the voice listened (v1.145.0): who is speaking, lines in doubt, done. The stage lives on the check's run; a person moves it with Next or the strip above the head, and may go on with voices unnamed. Since v1.286.0 the stages are moved on the Classic page alone; the guided page has no such steps. Avoid: step (on the page, as a word), phase (the specification's).

**Re-read**:
What the Speaker check's proposals do when a Speaker is named while they wait (v1.144.1): each pending proposal is rewritten with the current names, a name suggestion for a label now named is closed, the labels' prints follow the name, the unnamed voices are matched again against the Case's Voice prints, and the voice's word is re-scored, all from what the run kept and with no engine call. The page says what changed in counts, under the check's state, with the limit in the same sentence: the words were read before the name, and Run again re-reads them. Avoid: refresh, recheck (that is Run again), re-run.

**Chain**:
How each recording came to carry a Person's name, on the Person's card on the Case's Speakers tab (v1.144.0): "named by hand on <recording> (<date>, <who>)", "matched by voice on <recording> (<date>, <who>)", "the case rule confirmed on <recording> (<date>)", and since v1.283.0 "learnt again after a correction (<date>, <who>)" beside it where a person moved lines there afterwards. From v1.257.1 it is a list, a recording a row, that opens on a press of "print from N recordings" under the heading "How the voice was learnt"; before that it was one line of running text on the card. Read from the Voice print's parts; it is what Unlearn would undo, and the list says so. Avoid: history, provenance (that is a line's engine label).

**Boost**:
The viewer's volume control above 100%, for quiet Recordings such as jail calls.

**Live recording**:
A Recording made on the Record page in the browser, on an office computer, rather than uploaded as a file: the microphone and, when asked, what the computer plays (the far side of a Zoom, Teams, or jail call), joining a Case as it starts and transcribed at the front of the queue when it ends. Once it ends it is a Recording like any other, marked as recorded live in its Provenance. Phase 3.
_Avoid_: live transcription (nothing is transcribed while it records: the finished Transcript follows), streaming, session recording

**Record page**:
The page a Live recording is made on: the Case it will join, what to record, the language, the people expected, and Record, Pause, and Stop. Phase 3. Since v1.296.0 it asks for no Recording type (the style sets it) and stands on one screen: the two questions at the left, and at the right one box with Record and every option.
_Avoid_: recorder, capture page

**Mark**:
A moment a person noted while recording, by one key, with an optional word. Shown in the viewer as a list of times, each a Citation; a Mark can be made a Clip. Phase 3.
_Avoid_: bookmark, flag, tag

**Dictation**:
A Recording made on the Dictate page, kept past sign-out, the person's alone until sent, in no Case unless they add it to one, whose product is a Memo. Its Recording type is Dictation, and the office's Retention period applies to it on its own. Phase 3.
_Avoid_: voice note, voice memo

**Stretch**:
Five minutes of a Live recording, transcribed while the next five record (Phase 3, step five): cut from the pieces already on the server, prepared on its own, and sent as a Run of the recording's one open Job; a pause closes one, and the last is sent at Stop. Nothing is shown before the Transcript is whole.
_Avoid_: chunk, segment (taken), partial transcript

**Speakers pass**:
One diarize-only run over the whole of a Live recording at Stop, on the Fast lane, after its Stretches' Transcript is on the page: who spoke when across all of it, from which every line takes the Speaker of the turn covering most of it, numbered in the order people first spoke. Needed under the Nemotron diarizer, whose Stretches carry no voice prints to match their Speakers by; under pyannote, until it was taken out in v1.273.0, the Stretches were matched by voice at merge and no pass ran. A line a person has renamed keeps its name. Its Job's kind is "speakers". From v1.94.0.
_Avoid_: re-diarization, second pass (say the speakers pass), speaker matching (the page says "matched over the whole recording")

**Interpreter**:
The door on the New recording page beside the three styles, and the feature as a whole: a Session between a Visitor who speaks another language and Staff, heard by Whisper, translated by the office's engine, and (when built) spoken by a Voice on the server, Turn by Turn, kept as a Recording with both languages. Never a substitute for a certified interpreter. Phase 3 chapter 3; built text-only in v1.33.0 to v1.34.0 and withdrawn in v1.35.0 at the maintainer's decision (deferred); the words stay for the chapter.
_Avoid_: translator, bot

**Session**:
One use of the Interpreter, from Start to Stop: a Live recording of that style. Phase 3.
_Avoid_: conversation (say Session for the recording, conversation for what the people had)

**Turn**:
One stretch of speech by one Side in a Session, ended by the pause, with its language, what the app heard, and its translation; a Session's Segments are its Turns. Phase 3.
_Avoid_: utterance, message

**Readback**:
A person's own Turn shown back to them in their own language, as heard, beside its translation, so a misheard word is seen and said again. Phase 3. Withdrawn with the Interpreter in v1.35.0; the word stays for Phase 3 chapter 3.
_Avoid_: echo, confirmation

**Fast lane**:
A second, smaller transcription service beside the batch one, optional at install, for what must come back in about a second: a Turn, or a piece of a Live recording transcribed during the recording. Phase 3.
_Avoid_: realtime worker, streaming service

**Voice**:
A text-to-speech voice installed on the server for one language, fetched at install and never at run time; a language with no Voice is text-only. Phase 3.
_Avoid_: TTS model (in pages), speaker (taken)

**Quick phrase**:
A ready-made line on the Staff side of a Session, translated once and shown or spoken with one press. Phase 3. Withdrawn with the Interpreter in v1.35.0; the word stays for Phase 3 chapter 3.
_Avoid_: canned response, macro

**My clips**:
The Clips page in the Rail: one table of every Clip the person saved, under a heading row for each place it lives (a Case, Recorded here, This session), the place touched last on top. A Clip in a Case is here and on the Case's Clips tab both. Before v1.30.0 the page listed the Workspace's Clips only.
_Avoid_: Your clips, clip library

**Home**:
Where sign-in and the brand land, from v1.86.0 (Phase 8 chapter 13), the person's desk from v1.215.0 (Phase 13 chapter 1): the greeting with their name, the notices, and then only the sections with something in them, in a fixed order: Ready to download, Your work, then Cases (every Case the person can open, by last activity, each a plain row saying what it holds and whom it is shared with, no pills) over Your team, lately, beside This session (Running now as its first line, the Recordings not in a Case, the keep-or-lose line at the foot) and Clips. Nothing on it is amber: a Case's state is on its own page's Dashboard line and on the Cases page. Until v1.214.0 Home led with Needs you (the Cases with a warning pill) and listed each Case's incidents under its row. Nothing on it is only a door; the Rail's two actions are the doors.
_Avoid_: Start page (v1.29.0 to v1.85.2), dashboard, landing page, menu, Needs you (gone from Home)

**Your work**:
Home's section of what is assigned to the person and not yet reviewed (v1.215.0, Phase 13 chapter 1), one row per Case: "4 of 6 left for you", **Next** (the oldest left, by when it was added, opening its recording page) and **All N** (the Recordings tab filtered to Mine, not reviewed). Drawn only when something is left. The Dashboard line on the case page keeps its own pill.
_Avoid_: to-do, queue, inbox, tasks

**Your team, lately**:
Home's section of what colleagues did in the Cases the person shares (v1.215.0, Phase 13 chapter 1), newest first, twenty lines at most from the last thirty days, from the records the app already keeps and nothing else: reviewed, noted and added (one person, one Case, one day, folded into one line), shared with you, asked Gideon (the question, cut short), sent you a dictation. Each line opens where the thing is. **Seen** on its heading folds it until something newer happens, kept on the person's account. The person's own acts are never listed; an office of one never sees it. Nothing is sent and nothing can be written there.
_Avoid_: feed, activity stream, notifications, timeline (that is the viewer's), inbox, wall

**Rail**:
The column down the left of every page, from v1.86.0: the actions at its top, each carrying the Case the person is inside: Add recordings, inside a Case only (from v1.258.0; until then Upload files, on every page), and Record now (with the Record now setting on, or inside a Case with Live recording on); then the places, each with its icon, its name and one line saying what it is for (Home "Your work, your cases, your team" from v1.215.0, "What is running, and what needs you" until then; Bulk transcription "Files in, transcripts out, nothing kept" (from v1.173.0); Cases "Kept for a matter, after sign-out"; My recordings "Yours, and in no case" (from v1.258.0; "This session only, then gone" until then); Clips "Pieces cut for a hearing"; Panel "Settings, status, people"; Help "The guide, at this page"). The place the person is on is lit; an action is not a place and lights nothing. It folds to icons on a narrow window and on the incident page. The top bar keeps the brand, the person's name, Sign out and the theme.
_Avoid_: sidebar, menu, nav, top bar (for the places)

**Ready to download**:
Home's first section, when a Batch of this session has finished with at least one Transcript: the batch, how many transcripts are ready, Download transcripts, Open the batch and Done with these. It stays until Done with these; the Rail's Home item counts such batches. The same download is on My recordings, on the batch's group. Phase 8 chapter 13.
_Avoid_: inbox, notifications, downloads page

**Bulk transcription**:
The Rail's place under Home, from v1.173.0 (Phase 8 chapter 13 as amended): one page for the errand of getting transcripts of a set of files and nothing else. Drop the files, the Upload page's settings card with them (from v1.174.0, folded; always in view from v1.226.0; before, two options), Start; the same page then lists each file and where it stands, offers the download of what is ready, and ends as the download with Done with these and Transcribe more. Under it a Batch like any other, this session only and never in a Case, so it is also under My recordings and on Home's Ready to download. Upload files is the page for a Batch into a Case, and from v1.174.0 every Batch from it goes into one.
_Avoid_: quick transcribe, express, simple mode, bulk upload (it is the transcripts the person wants)

**Start page**:
Where sign-in landed from v1.29.0 to v1.85.2: one question, what do you want to do, and three doors, Upload files, Record now, Cases. Superseded by Home; /start follows to Home.
_Avoid_: the old word for Home

**Recorded here**:
The first part of the My recordings page, with the Record now setting on: everything the person recorded from the New recording page and kept on its own, newest first, each with Play, Open, the memo or summary, Send to, Add to a case, Delete; and under them what colleagues have sent, "Sent to you". Kept for the days the Admin setting "Recorded here: kept for" gives, counted from the last time each was used (v1.266.0; until then, for as long as the office kept a case), and sorted, if the person likes, into Folders of their own. From v1.258.0 a recording added to a Case leaves the list (it stayed, with the Case's name under its title), and one line under the list, "N recordings you made are in a case", opens those with their Case, Send to and Take back. Phase 3. It was a tab of its own, called Record, and before that Dictations, each for one release.
_Avoid_: Record tab, Dictations page (the earlier names), recorder

**Default Dictation preferences**:
What one person has chosen for the New recording page to start with each time they open it from Record now: the style, their usual Kind of dictation (v1.295.0), the tick "Automatically write and include the memo", and the colleague under "Then send it to". Each person's own, set from the line at the top of that page; nobody else sees or sets them, and changing anything on the page itself only affects that one recording (v1.265.0). Phase 3.
_Avoid_: settings (those are the office's, set by an Admin on the Panel), profile, usual choices, defaults on its own

**Kind**:
What a person chooses under the three styles on the New recording page before Record, answering "What kind of meeting is it?" or "What kind of dictation is it?" (v1.295.0). Each Kind is a Summary template an Admin has ticked under "Offer on the New recording page" on the Templates page, for a meeting, for a dictation, or for both, and people see its name and the line under it. The Kind is kept with the Recording and lays out its memo or summary: written by itself when that was ticked, by Write the memo or Write the summary on My recordings, and as what the Summary tab starts with. A meeting's Kind is chosen every time; a dictation's may be the person's usual one, from their Default Dictation preferences. **Transcript only**, offered for a dictation, is the one Kind that is no template: nothing is written. Eleven are shipped: Unit meeting notes, Case team meeting, Client meeting, Witness interview notes, Training or presentation and General meeting for a meeting; As dictated, Letter, Memo to file, File note and Field notes for a dictation. Phase 3.
_Avoid_: type (that is the Recording type, which the style still sets), style (the three cards above the question), template on the page a person records on (they choose a Kind; it is a template only on the Panel), category, format

**Folder**:
A name one person gives to a group of their own recordings under Recorded here on My recordings, to keep them sorted: made, renamed and removed by that person alone, chosen on the New recording page ("Save it in folder") or on a row, and seen by nobody else. A Folder only sorts. It changes nothing about how long a recording is kept, who can see it, or where it is stored, and removing one deletes nothing: its recordings go back to "In no folder" (v1.266.0). Phase 3.
_Avoid_: for a Case (a Case is never called a folder), category, label, tag; "Folder management" is the older name of the Admin switch for Cases and has nothing to do with these

**Record now**:
The Rail's second action, the door to the New recording page (the Start page's door before v1.86.0), and the name of the Admin setting (key `dictation`) that turns it and Recorded here on. Phase 3.
_Avoid_: Record tab, Dictation setting

**Memo**:
The document a Dictation becomes: a Summary written by the Kind of dictation chosen before Record (v1.295.0). The shipped As dictated (named Dictation memo until v1.295.0), Letter and Memo to file write the dictated words out as the document rather than summarising a conversation, and are never given a length to fit; File note and Field notes lay the words out under headings. A Dictation with no Kind is written As dictated. Asked for by Write the memo on My recordings, or before recording by the tick "Automatically write and include the memo" on the New recording page (v1.263.0). Phase 3.
_Avoid_: transcript (that is the words as spoken), note

**Send to**:
Handing one Dictation to a colleague: they get it under "Sent to you" on their Dictations page, they are mailed that it is there, and, when the Dictation by email setting is On, the Memo rides with the mail as a Word file. Taking it back removes it from their page. Asked for by Send to on My recordings, or before recording by the tick "Then send it to" on the New recording page, which sends it once it is finished, with nothing more to press (v1.264.0); such a recording is "sent by itself". Phase 3.
_Avoid_: forward, share (that is a Case's), email (the mail is one part of it), auto-send

### Processing

**Batch**:
The set of Recordings a user submits together, with shared settings and per-Recording overrides. Every Job belongs to one Batch, and a user has one unfinished Batch at a time. A Process again makes a Batch of one Recording, and a later Process again joins the Batch while it is unfinished (v1.288.0), up to the files-per-Batch number. A finished Batch's download is offered on Home (Ready to download) and on My recordings until Done with these, never only on the Batch page (Phase 8 chapter 13).

**Job**:
One Recording's pass through the Queue, holding one Run per Side. A Job is Queued, Running, Done, Failed, or Cancelled.

**Pipeline**:
What turns a file into a Transcript: preparing the sound, the Queue's line, the engines (the WhisperX service, the diarizer, the recogniser), the merge of the Runs into Segments, the English to follow and the clock reading. Inside the app until Phase 11; then a service of its own (ADR 0028).
_Avoid_: backend, microservices, the engine (that is one of the three)

**Pipeline service**:
The container that owns the Pipeline from Phase 11 (ADR 0028): one API (submit a file with options, poll, fetch the Result, cancel, process again, a callback when the state changes), a bearer token per Client, its own small line, holding no titles, names or people. Transcribe's app is its first Client. Phase 11 chapter 1.
_Avoid_: pipeline server, transcription API, gateway

**Result**:
The Pipeline service's answer for one file, one versioned JSON document (the audio, the language, the speakers, the Segments with their words and English, the Provenance, the timing), the same whatever the Client; the app reads it into its own Segments. Phase 11 chapter 1.
_Avoid_: output, response (that is the HTTP word), payload

**Product API**:
Transcribe's records as JSON under `/api/v1/` on the app, answered by the app's own views under the same sign-in, audit rows and rules as the pages, section by section (Phase 11 chapter 2), documented by an OpenAPI document under `docs/api/`.
_Avoid_: REST API (on a page), backend, the API (which one: the Pipeline service's or the Product API)

**Client**:
A program that calls the Pipeline service or the Product API: Transcribe's own app, or the Front end. The WhisperX service keeps its own word, Consumer, for whoever calls it. Phase 11.
_Avoid_: consumer (the WhisperX service's), integration, caller

**Front end**:
The `gideon-frontend` application (the CSC 4610 Team 8 repository), one front end for GIDEON and Gideon Transcribe, served by Caddy on the app's origin and signing in as the pages do; a Client of the Product API and never of the engines directly. Phase 11 chapter 3.
_Avoid_: SPA, UI, the website

**Queue**:
The single office-wide line of Jobs, one at a time and first come first served, with no priority for anyone. It is the WhisperX service's line seen through the app.

**Step**:
The plain-word stage a Running Job shows: loading the model, transcribing, aligning words, separating speakers, finishing, merging sides.
_Avoid_: stage, status (a Step is what the user reads)

**Estimated wait**:
The app's figure for how long until a Job starts, worked out from the audio ahead of it and the WhisperX service's measured speed. No page prints the words since the Expectation (v1.95.0) took over the wait lines; the entry stays for the Phase 1 chapter that names it.

**Expectation**:
The app's figure for how long a written output (a memo, proposed events, a comparison, a summary, a chat answer) usually takes, from the office's own last runs of that output scaled to what this run is given, shown under the output with the step it is on and how long it has been: "usually about 4 minutes" once the office has three runs behind it, "roughly 4 minutes" until then. Past the figure the page says the run is working normally and why it can take longer; it never stops a run. From v1.95.0.
_Avoid_: ETA, progress bar, countdown, percent done, stage (that is a Step)

**Retry**:
Submitting a Failed Job again with the same settings. Media work that already succeeded is not repeated.

**Process again**:
Submitting a Done Recording again with different settings. The new Transcript replaces the old one; the old one stays readable but locked until then, from the press. Pressed while the user's own Process again Batch is still going, it joins the Batch instead of being refused (v1.288.0); cancelling that Batch gives up the new work only, and every Recording keeps the Transcript it has.
_Avoid_: reprocess, re-transcribe

**Batch download**:
The zip a user takes from a Batch page, or from the sign-out dialog as "Download all transcripts": one plain-text Transcript per Done Recording, each carrying its notice. From v1.242.0 My recordings (each Batch, and the whole page) and a Case (its Recordings and Details tabs) offer the same zip two ways, **As Word (.docx)** and **As text (.txt)**: the Word one holds each Recording's own Word export, one document per Recording, never one document of many.

**Batch page**:
What the Upload page shows from Submit until every Recording in the Batch has ended: each Recording's state and Step, its place in line and Estimated wait, the count strip, the "everything done by about" line, Cancel, Retry, and the Batch download. There is no list of past Batches.
_Avoid_: queue page, progress page, upload status

**Recordings page**:
"My recordings" in the Rail: everything that is the person's, in two parts, Recorded here (with the Record now setting on) and Uploaded this session, the Recordings they uploaded that are in no Case (the Workspace; from v1.86.1, before which every upload of theirs was listed, the cased ones included), grouped by Batch, each group with its Download transcripts and Open the batch (from v1.86.0), and each row with Open, Process again, Details, and Delete, kept until sign-out unless moved to a Case, and then listed with the Case. Sign-in landed here in Phase 1, on the Start page from v1.29.0, and on Home from v1.86.0. The pages say "my recordings" or "your recordings", never Workspace.
_Avoid_: dashboard, Workspace page, Recordings tab (it is My recordings)

**WhisperX service**:
The independent transcription engine that runs one job at a time for the whole office, consumed by the app and, later, by other Consumers. On a page it reads "Transcription service" (v1.274.0): since ADR 0032 it receives every upload, keeps the line and hands the sound to Qwen3-ASR and Nemotron, and Whisper writes only a recording made in the app, so a page names the job and not a model. The program, its folder, its container and its API document keep the name WhisperX service.

**Run**:
One Side's pass through the WhisperX service. A Job has one Run per Side, and the app merges the Runs' Segments into the one Transcript by time.
_Avoid_: request, service job, task (that is the transcribe-or-translate choice)

**Consumer**:
An application that holds a token for the WhisperX service and submits Runs to it. Gideon Transcribe is the first Consumer.

### Holding and keeping

**Login session**:
One authenticated sign-in of a user, ended by logout, idle timeout, or a newer sign-in by the same user. A user has one at a time.

**Workspace**:
A user's holding area for what is not in a Case. Everything in it is discarded when the user's Login session ends, once any running Batch has finished and a grace period has passed; nothing in a Workspace outlives the session. What a user wants to keep, they export before signing out.
_Avoid_: session (that is the login), scratch (that is the disk location)

**Discard**:
The removal of everything in a Workspace once its user's Login session has ended and no Job is running: Recordings, Transcripts, Summaries, Chats, and Clips alike.
_Avoid_: cleanup, purge, sweep (the sweep is the mechanism that carries it out)

**Clear**:
A user removing Recordings from their own Workspace while still signed in, either one Batch of them ("Done with these") or all of them ("Clear my recordings"). Same removal as a Discard and equally final, but asked for by the user rather than done by the app when a Login session ends, and it never touches a Recording in a Case. It exists because an office running batches works in a loop of upload, download, clear, upload again, and every Recording counts against the user's quota until it goes.
_Avoid_: clean up, reset, empty, start over

**Folder management**:
The admin toggle that enables Cases. Off: Workspaces only; every Case is hidden from everyone and kept, its Retention policy clock paused, nothing deleted, and the Rail's Cases and Home's case sections are absent. On: users may keep Recordings in Cases, and everything Off hid comes back as it was.

**Case**:
A named page of retained Recordings for one legal matter, owned by one user, kept under the App data folder, shareable with named colleagues, and subject to the Retention policy. Exists only when Folder management is on. Nothing but the name is typed; users never see the folder behind it, and nothing inside a shared Case is private to one person.
_Avoid_: folder (a Folder is a person's own sorting under Recorded here, v1.266.0), project, matter (in the UI, for a Case itself; the Rail's line "Kept for a matter, after sign-out" names what a Case is for)

**Add to case**:
The Upload page choice that puts a Recording into an existing Case from the start. A Recording added this way is never in the Workspace.

**Move to case**:
Taking a Done Recording out of the Workspace and into a Case, whole: its Transcript, Summaries, Chats, Clips, and Provenance go with it. Nothing ever moves back; a person takes a Recording out of a Case only by Delete, and the Retention policy takes a Case whole to the Recycle bin.
_Avoid_: save to case, copy

**Description**:
An optional free-text note on a Recording in a Case, asked for when it is moved in and editable afterwards in Details and on the Case page. Never printed in the audit log, never sent in a Notification.
_Avoid_: notes, comment, summary (that is the LLM's)

**Recording type**:
An optional label for a Recording (Body camera, Jail call, Interview, and the like), picked at upload from a list an Admin keeps and changeable later.
_Avoid_: source type, category

**Dashboard line**:
The line of pills under a case's name on the case page, one for everything in the case that has a state (transcribing, preparing, tonight's vision, an incident not synced, events to check, proposals waiting, a memo with newer events, clips rendering or failed, whom it is shared with, the retention warning), each a link to where it is dealt with; absent when nothing is pending. Phase 7 chapter 3. Its pills are drawn on Home's case rows too, and a case with a pill in the warning tone is under Needs you (Phase 8 chapter 13).
_Avoid_: dashboard (the line has no heading), status bar, alerts

**Find**:
The box on the incident page's work panel that searches the synced cameras' words, what they showed (v1.97.0), the Chronology's events and the memo, and whose hits are moments: pressing one seeks every camera there and brings the camera it was heard or seen on to the front with the sound. The exact hits first, then the Close matches. Never logged. Phase 7 chapter 3. The case page's own box is Search; a recording's page has Find in transcript, which reads the same way.
_Avoid_: search (on the incident page), query, results

**Close match**:
A hit of Find or Search that carries a word typed only by a close form of it: the same word in another form ("pill" and "pills", "search" and "searched"), or a near spelling ("dredlocks" and "dreadlocks"), and only a form that is written somewhere in what is searched. Close matches come after the exact hits, marked **close**, with the forms that were looked for said on the page and the form lit on the line. A word under four letters has no near spelling, a phrase in quotes has no close match, and there is no score. It matches letters, not meaning or sound: "write" does not find "right", and a thing looked for by what it means is the Look for run's. **Lexical** is the page's word for this (v1.259.0): the Search tab's box reads "Search is lexical: it finds the words you type, said or seen, anywhere in this case, and not what they mean". Phase 7 chapter 3, amended in v1.97.0; the measurement is `docs/research/close-matches.md`.
_Avoid_: fuzzy, approximate, similar, relevance, score, rank, suggestion, did you mean

**Work panel**:
The incident page's panel beside the wall: its tabs (Chronology, Memo, Cameras, Details), always there, and the layers that open over a tab for a job in hand. Phase 8 chapter 1.
_Avoid_: sidebar, pane (that is the case page's)

**Player bar**:
The controls drawn on the focus camera's picture when the pointer is over it: a scrub bar over the Incident's span, play, back and forward, the time, which camera is heard, the speed, and Fill the window. Each does what the transport's control of the same name does. Phase 8 chapter 5.
_Avoid_: scrubber, seek bar, overlay controls, HUD

**Said band**:
The block under the filmstrip in the Focus layout that shows the focus camera's Transcript following the clock, the line being said lit, with + event and Clip from here on the lit line. Phase 8 chapter 5.
_Avoid_: live captions, subtitles, ticker, transcript panel (that is the recording page's)

**Clip button**:
The Clip on the transport of the incident page that marks a Clip's start at this moment and, as End the clip here, its end on the second press; the clip box then opens filled in. Phase 8 chapter 5.
_Avoid_: in point, out point, record, mark in, mark out

**Clip track**:
The hatched band under the strip's ruler on the incident page that says in words it takes a drag to make a Clip, and draws the span as it is dragged. Phase 8 chapter 5.
_Avoid_: drop zone, selection bar, range selector

**Clips lane**:
The strip's lane of the Clips already made from this Incident, one block over each span, there only when the Incident has a Clip. Phase 8 chapter 5.
_Avoid_: clip markers, bookmarks

**Handle**:
The grip between the wall and the Work panel on the incident page, and on the left edge of Gideon's panel, that a person drags to size the panel, remembered in that person's browser; a double-press puts the usual width back. Phase 8 chapters 5 and 6.
_Avoid_: splitter, gutter, divider, sash, resizer

**Paragraph card**:
The card that opens in place from any citation to a Paragraph (a Gideon answer, a Comparison row, an Event that rests on a Paragraph, the memo, a Search hit, a Note), showing the Page's picture with the Paragraph lit, the words before and after, and Open the document one press further; one at a time, Escape closes it, and the page under it never moves. Phase 8 chapter 6.
_Avoid_: popup, popover, modal, tooltip, lightbox, preview (the chat's word for its moment player)

**Event card**:
The card that opens from any mark of an Event (the strip's Events lane, the focus camera's scrub bar, the viewer's timeline mark of a noted line) and from the line of a Chronology row. Hovering a mark shows it light: the time, the line and where it came from. A press opens it whole: the detail, the cameras it is seen on, what it rests on, the note with its writer, the why, the clip mark, and the actions (Edit, a note, Clip this event, Remove, Go to the row; Accept and Dismiss on a proposal; Open the line on a note event). One at a time; Close, Escape or a press outside closes it, and the wall, the strip and the rows never move for it. Phase 8 chapter 11.
_Avoid_: tooltip, popup, popover, pop-out, hover card, flyout, modal, dialog, marker (for the mark), label (the lane's old words beside a mark), pinned (that is a camera kept in the Sitting)

**Clock verdict**:
What the audio says of a line's own clock (ADR 0022, v1.151.0): sure, or "may be off by up to N seconds" when the line sits in a block the recogniser placed early, found as every Transcript lands by holding the audio's pauses against the lines (a hole the audio fills with sound, a line over a pause, the hole's length as the bound). Kept on each line of the squeezed part of the block (the forty-five seconds before the hole's end, v1.152.0); no word changes. From v1.152.0 (ADR 0023) a marked block is re-read: the window of audio is sent to the recogniser again and each line whose words the reading finds takes its clock from where they were heard, keeping the old clock and the shift in the mark ("clock re-read · was 2:05"); a line not found keeps its clock and its pill. While unsure, a marked line plays a wider window and says so, is never a Sample, gives the voice step no vector and teaches no print, and the Preview seeks to where the sound is; a re-timed line is sure again. Avoid: timestamp drift, misaligned (on a page), offset, lag, slide, shift (for the re-read).

**Doubtful words**:
What the app says of a Recording whose audio the Recogniser could not follow, most often with music playing over the talk (Phase 1 chapter 7, v1.279.0; the banner from v1.299.0). Over such audio Qwen3-ASR does two things: it writes the same run of words again and again with nothing between, and it writes words its aligner finds no place for in the sound. The transcription service counts first and acts only on a Recording that is **badly hit**: over a quarter of its words, and at least a hundred words, are a Repeat's second and later writings (each Side of a Two-channel call is counted alone; the hundred keeps a short clip in which somebody really does say one thing over and over from being caught). From v1.319.0 (service 0.12.0) one kind of Repeat is also kept once on any Recording, so that one stuck stretch in a long Recording does not pass under the quarter: a Repeat written ten times or more in a piece written at six words a second or faster (the piece's words over its seconds of audio, from v1.319.1), which nobody speaks. Every other Recording is exactly as it would have been, with no mark, no notice and nothing left out. A **Repeat** is one run of words written back to back (one word six times or more, two words four times or more, three to twelve words three times or more): it is kept once, as a line of its own with the mark "repeated 9 times, shown once", and its other writings are left out of the Transcript. **Unclear audio** is said of a whole Recording (from v1.299.0): one a Run of which was badly hit or held such a fast Repeat, or one where half or more of the words the Recogniser wrote found no place in the sound and it wrote at least a hundred. That is the app's own sum from what each Run already records, so the service is unchanged and no Transcript needs Process again for it. Nothing of Unclear audio is left out and no line of it is marked: one banner stays at the head of the Transcript's window, above the Speakers, "Audio not clear. Words in this transcript may be wrong or missing. Listen to the recording before relying on any line. If a clearer copy of the recording exists, upload that one.", with one sentence more where Repeats were kept once. Details has one row, Doubtful words, and the text and Word exports print the banner's sentences once and the Repeat's mark. (Inside the service an unclear piece is still one piece of about 45 seconds holding at least ten words of which at least half found no place; it marks them on a badly hit Run, and the app keeps the mark and draws nothing from it.) The quarter, the half, the hundreds, and the ten times and six words a second are fixed figures and not settings (`docs/research/doubtful-words.md`). A Transcript already made has its Repeats caught only by Process again; a recording made in the app (Whisper's) is never touched; and the app never says "music", which it cannot know. From v1.320.0 (ADR 0035) all of the above is said of a Run Qwen3-ASR wrote. A Run Cohere Transcribe wrote has no Repeat kept once, nothing left out and no mark; its audio is not clear when a twentieth or more of its words sit in pieces the model was unsure of (**Sureness**) and it wrote at least a hundred, and the banner and the Details row are the same ones.
_Avoid_: hallucination (on a page), garbage, gibberish, low confidence, confidence score, unplaced (the Clock verdict's word), flagged, suspect, music detected

**Preview**:
The panel that plays a moment of a Recording in the page it was asked from, so the page is never left (v1.151.0; from v1.98.0 to v1.150.0 a card at the bottom right): from a citation in the Case Chat (the Chat tab and Ask Gideon on the case page) and from the play button of a Search hit on a line or on something seen, and from a note's time on the Notes tab (v1.166.0), as from an entry of the case's chronology. In the page's own right column where the page has one (the guided Speakers page's context column, the Voices place; the case page's right pane until v1.165.0), elsewhere a window of its own at the bottom right on a wide screen (v1.166.0: the hearing window's frame, the coloured bar with the recording's title and the moment, Close in words, dragged by its bar, its place kept, no dim) and a sheet from the foot under 900 px, one at a time, with the person, their role, the clock verdict, a tab per recording that taught the print and their samples when a person's voice is what is heard: the picture from ten seconds before the moment, the transcript moving under it with the line being spoken lit and the cited line marked, what the camera showed in its place among the lines when the Preview was opened from a chat citation or a Search hit and the lines alone from anywhere else (v1.234.0), above the lines and wherever it opens one line of what the camera's own Path file says was happening at that second (v1.238.0: the lights, the siren, the speed, activated or not yet, standing still or moving, who was near), Note (the line's own Note, so a note event on a synced camera), Open the recording, All cameras, Close. A note on something only seen goes on the line being spoken then. Opened on a person's voice (v1.152.0, ADR 0023) it is a snippet: the line heard with one line either side, the player stopping at the line's end, the samples as plays, no reading on; from v1.154.0 that snippet is the hearing window, floating over the page at the bottom right, plainly its own, with a coloured bar naming who is heard and Close in words, dragged by its bar, the page dimmed behind it and nothing on it moved. What was looked at is never logged. On the recording's page the page's own player is the preview, and on the incident page the cameras are. Phase 7 chapter 5, amended in v1.98.0. The Clip bar's Preview button is a different thing: it plays a marked range.
_Avoid_: pop-out, popup, popover, modal, mini player, floating window, lightbox, peek

**Raise** (of a quota):
A person's space raised for a set time by an Admin from the users list (v1.155.0; Phase 2, "Room: the per-user quota"): to a figure, for a number of days (Temporary quota length, 45 as shipped), with a note. While it runs the person's space is the Raise's figure; when its days run out and more is stored than the usual quota allows, the space is what is stored and no more, until cases go under the Retention policy or the person deletes and the storage reaches the usual quota, when the Raise closes by itself. An Admin may end it early or give it another spell. One Raise at a time per person; each step an audit row under Accounts. From v1.291.0 a person may give themselves a Raise of their own from the Upload page, Bulk transcription or Home when their files do not fit or they are near their space (to 100 GB for 30 days as shipped, the Limits page's settings), offered only while the server has room to spare and not again until they are back under their usual quota; it is the same Raise in every other way, and the Users page says "raised by themselves".
_Avoid_: temporary quota (on a page), bump, extension, grace, overage

**Timeline view**:
The Chronology tab's second shape, a toggle beside Rows kept by the browser per person: a band of the cameras' spans on the Incident clock, then the Events down the page in time order grouped by Spell, each a numbered mark in its camera's colour, its time, its line and its source pill. Pressing a time plays every camera there and brings that camera to the front; pressing the line opens the Event card, which holds every action. Phase 8 chapter 12.
_Avoid_: Gantt, chart, graph, list view

**Spell**:
A run of Events on a Chronology with no gap of ten minutes or more between neighbours, headed by its span on the Timeline view and in the Chronology figure, and named in the spreadsheet's last column. One event alone is a Spell headed by its time. Phase 8 chapter 12. On the case's chronology (Phase 10) a Spell is the same run of Notes, headed by its span and its counts, folded to its heading past forty notes on a day.
_Avoid_: phase, segment, section, cluster

**Chronology figure**:
The Timeline view drawn on the Word export's page in the light palette: the band, the Spells, the numbered entries with the note, the why and the source under each in the small type, then the legends. It replaces the strip picture, which is gone. Phase 8 chapter 12.
_Avoid_: strip picture, diagram, chart

**Admin pill**:
The small mark beside a page's title that says an Admin is viewing another person's Case, Workspace or Recording, with the audit sentence one hover or press behind it. It replaces the band across the page. Phase 8 chapter 7.
_Avoid_: banner (the band it replaces), badge, tag, chip

**Gone page**:
The app's one page, in its own frame, for an address that has nothing behind it: the reasons it might be gone and the way back. It never says whether a thing exists that the person may not see. Phase 8 chapter 7.
_Avoid_: 404 page (on a page), error page, not found

**Detail**:
The part of an Event's text after its line: the text past its first line break, or past its first sentence when the text runs long. Shown on the muted line under the Event, edited with the line in one box, printed under it in the exports. The line and the detail are one field read two ways. Phase 8 chapter 8.
_Avoid_: summary, snippet, truncation, description (a Digest's word)

**Neighbour**:
The Speaker whose turns a small Speaker's lines sit inside: the one whose line ends just before, or begins just after, more than half of the small Speaker's lines. The merge hint on the Speakers page names the Neighbour and nobody else. Phase 8 chapter 8.
_Avoid_: cluster, match, similarity, confidence

**Sitting**:
Everything the AI assistant reads of an Incident in one call before it writes the memo, checks the report or answers a question, on the incident page or, from v1.87.0, in the Case Chat: what was said on every synced camera and, as room allows, what each showed. The bar on the incident page's Cameras tab says how full the Sitting is, in hours of camera, against what the engine can hold at once. When it is full, the longest cameras are read by their words alone, and every output written that way says so. Phase 8 chapter 9.
_Avoid_: context, context window, tokens, prompt, budget (on a page a person reads; the Panel keeps tokens)

**Pinned**:
A camera the person has asked to keep in the Sitting with what it showed, whatever else is added; the next longest camera is read by words alone instead. Set with Always read what it showed on the Cameras tab. Phase 8 chapter 9.
_Avoid_: priority, locked, favourite

**Layer**:
One job opened over a tab of the work panel (Proposed events, Sync, an event, a clip, Find), with the same head on every one: Back with the tab's name, the layer's name, its one main button. Back or Escape returns exactly to the tab, its scroll and the row marked. The wall and the strip never move for a layer. Phase 8 chapter 1.
_Avoid_: modal, dialog (a layer is not one), popup, pop-out, sheet (Phase 6's word for what a layer replaced)

**Incident**:
A named group of a Case's videos that ran at the same time, laid on one clock so they play in step on the Incident page. Offered by the app when the videos' clocks overlap, or made by hand with New incident; a video is in at most one. Lives inside one Case and nowhere else, counts as its activity, and goes with it. Phase 6.
_Avoid_: event (that is one entry on a Chronology), scene, sync set, group, session

**Incident clock**:
The time of day, with its date, that an Incident's cameras run on, taken from the clocks burned into their pictures; every camera's place is a number of seconds on it. An Incident with no camera clock counts from its first camera and the page says so. Phase 6.
_Avoid_: timeline, offset, master clock

**Placed**:
How a camera came to sit where it does on the Incident clock, shown as a pill beside it everywhere: From its clock, checked; From its clock, unchecked; Matched by sound; From its file, unchecked; From its path file (v1.240.0: an in-car unit's path file carries its own clock); Synced by hand; or Not synced yet (the app's guess, from v1.60.0: the file's time, else what the case's clock or the file's name has, else the Incident's start, until Sync on the camera fixes it). Every camera in an Incident is on the Wall; the page's control for a camera's place is **Sync**, which on a camera's tile opens Sync by hand (v1.255.0). Phase 6. From v1.310.0 a camera joins an Incident from the **tray** over the pictures (the case's other videos, dragged down or added; Phase 13 chapter 15), where each card says where Add will place it from: From its clock, From its path file, or No clock known. Since v1.183.0 a **Surety** word stands beside the pill.
_Avoid_: aligned, calibrated, offset

**Surety**:
How surely a camera sits where it does, one word beside its Placed pill (v1.183.0, from the sound match probe of 2026-11-02): **Clear** (from its clock checked on two frames; or a sound match found within a minute of the file's own time at 1.8 or more), **Likely** (from its clock read once; or a sound match within ten minutes that agrees with the file's time to two seconds, at 1.5 or more), **Unclear** (a sound match found anywhere else, never applied by the app, left to the person with Use it anyway), **As typed** (synced by hand), **Unchecked** (from its file's time), **Not placed**. A match found over the whole recording with no known time to search near is always Unclear: the probe found its strength says nothing there.
_Avoid_: confidence, score, certainty, probability

**Wall**:
From v1.212.0 (Phase 12 chapter 10) also the Incidents tab's: every camera ticked on the strip playing its video at the clock line, in step, up to the same cap, with one transport and scrub under it, one tile with the sound, Grid and Focus and the said line; nothing is made by it. The Incident page's grid of cameras playing in step, up to the number the office sets (six shipped; eight, the most an Incident holds, from v1.204.0, so every camera of an Incident plays), one of them with the sound; below the cap the rest of the Incident's cameras wait as parked lanes in the strip to swap in (parked tiles until chapter 4). At seven or more the work panel opens folded to its rail and the small tiles give their words to the said band (Phase 12 chapter 9). Phase 6.
_Avoid_: grid (as a name for the whole), mosaic, split screen, multiview (that is a Case's own arrangement of its videos, under its Clips tab)

**Layout**:
The Incident page's arrangement, chosen from the Layout menu in the transport and remembered in the person's browser: **Focus** (one camera large, the focus camera, with the others in a filmstrip under it, any of them one press from the front), **Side by side** (the cameras in a grid beside the work panel, the strip at the bottom), or **Grid** at 2, 3 or 4 across (the cameras in that many columns beside the work panel; until v1.74.1 a Grid put the panel under the strip). The office's Incident layout setting is what a new person starts with. Phase 6 chapter 4, amended by Phase 8 chapter 5.
_Avoid_: view mode, mosaic, split screen, multiview (that is a Case's own arrangement of its videos)

**Chronology**:
An Incident's list of Events, in time order, the office's Notes on the synced cameras' lines among them, drawn as the last lane of the Incident page's strip and exported as a Word table with the strip as a picture, or as a spreadsheet. Phase 6 chapter 2. A Case has one too (v1.164.0, Phase 10 chapter 1): its Notes laid on the recordings' own clocks without an Incident, reached by the toggle Rows | Chronology on the Notes tab and as a tab of the Notes page, one day at a time under the Date strip, with the Notes lane, the Coverage lane, the Incidents lane (v1.167.0) and the Spells; exported as a Word document with a still per entry and as a spreadsheet. From v1.167.0 (Phase 10 chapter 2) an Incident is made from a span of it, or a span's recordings are added to the Incident the span touches. The pages say "the case's chronology" and "the incident's chronology" where both are in view.
_Avoid_: timeline (that is the viewer's waveform strip), log, history

**Recording's clock**:
The time of day a Recording started at, kept on the Recording (v1.164.0, ADR 0027): the date, the second of the day, how it was placed (clock, from the camera's read stamp; by hand, dragged onto the case's chronology's ruler or typed; by the day, a date with no hour; from the file, the file's own time taken; by sound, from v1.186.0, a sound match a person took on the Not on the clock panel, with the match's strength and the video it followed kept; from its path file, from v1.188.0, an in-car unit's own clock read from the Path file, taken only where nothing else placed the recording), by whom and when. A stamp read later takes over from a hand placement. A note's time of day on the case's chronology is the Recording's clock plus the note's moment. A Surety word stands on its bar (v1.186.0). Audit rows Recording placed on the clock and Recording taken off the clock, with the how and never a time.
_Avoid_: offset, sync (an Incident's word), timestamp, start time (say "its clock")

**Not on the clock**:
A video of a Case whose clock nobody has read or placed, and the panel under the Incidents tab's cards that lists every such video (Phase 10 chapter 5, v1.186.0): one row each with its Still, what its file says, what its sound says against the placed videos of its file's day (a line with its Surety, found on the media worker when the video lands and whenever a video of the case is placed), and the presses it earns: Place it there (a Clear or Likely match only), Not this, Place from the file, Type a time, Place by the day. The day chips and the Date strip count them by the file's day; the Date strip wears a ring. A video placed by the day alone, a day and no hour, sits on the panel too (v1.186.1), last, with Take off the clock and no sound line. Audio with notes keeps the Notes tab's rail.
_Avoid_: unsynced, unplaced videos (say "not on the clock"), orphan, pending

**Date strip**:
The case's chronology's row of days: one small bar per day that has notes, its height the day's note count, under its month, the day in hand lit; days with no notes are not drawn. A press opens the day; the arrow keys step through days. Phase 10 chapter 1.
_Avoid_: calendar, heatmap, histogram

**Notes lane**:
The lane under the case's chronology's band: a mark per note at its time of day in its recording's colour, marks that would overlap at the scale in hand merged into one pill with a count; hover shows the words, a press lights the entry below and plays it; nothing is written beside a mark at any scale. The lane is the scrubbing surface, the Spells below are the reading surface. Phase 10 chapter 1.
_Avoid_: markers, ticks, events lane (the Incident's)

**Incidents lane**:
The lane of the case's chronology under the Notes lane (v1.167.0, Phase 10 chapter 2): one bracket per Incident of the Case on the day, in the accent colour with its name, camera count and event count, read from its cameras as the case's clock has them; hover says its span, a press opens it. It is why nobody makes an Incident twice: Make on a span that touches a bracket leads with Add to that Incident. Only the spans; an Incident's Events are not on the case's chronology.
_Avoid_: incident strip, incident bar, timeline of incidents

**Coverage lane**:
The band's third shape on the case's chronology, when more than six recordings overlap: one shaded strip whose height at each moment is how many recordings were running then, labelled at its peaks; hover for the count, press for the list of recordings running then. Under it, bars for the eight most noted recordings only, the rest folded. Phase 10 chapter 1.
_Avoid_: density, histogram, heat

**Your incident**:
From v1.212.0 (Phase 12 chapter 10) a panel of its own under the Incidents tab's map, sized for the most an incident holds: the name, the ticked cameras in two columns with untick on each, the span, the two tools, the sitting and Make the incident (Clear the ticks sat here too until v1.243.0, and is since the one press at the head of the tick boxes on the strip); the ticked cameras play on the tab's Wall. From v1.243.0, once the incident is made, or the ticked cameras are added to one already built, the ticks, the name offered and the Clock line are cleared on the tab; a span set by hand stays, and a refusal clears nothing. Before that, the Reader of the Incidents tab while any camera is ticked on the strip (Phase 12 chapter 8, v1.200.0): the ticked cameras with a still and a plain line each, a name offered and editable, the count against the most an incident holds, Make the incident and Clear the ticks. The ticked cameras are also one bright column on the strip and the only cameras on the map at the foot. From v1.201.0 (chapter 9) the column's span is the person's, narrowed by a handle at each edge, and the stills are cut at the Clock line; Make the incident carries the span, which the incident keeps and opens at. From v1.205.0 two tools sit under the camera lines, Tick everyone running at the Clock line and Tick the cameras within 50 m on the map, which only tick, up to the cap; and a vehicle's streams are one camera on the lanes, on the cap and on the wall. Nothing is made without Make the incident, and the incident records who built it, when, and that it came from the strip.
_Avoid_: draft, selection, basket, cart, pending incident

**Your span**:
From v1.212.0 the Your incident panel while a span is set by hand and nothing is ticked yet; before that, the Reader of the Incidents tab in that state (Phase 12 chapter 9 amended, v1.207.0): the span's times, the cameras that ran in it with their minutes and a tick each, Tick all (the longest eight over the cap), the cameras outside and not on the clock named, and Clear the span. A span set by hand is typed in the lead's span box, dragged across the ruler's track, or moved by the day line's window; it holds as cameras are ticked, and goes with Make the incident.
_Avoid_: selection, range, window (that is the day line's), filter

**Incidents band**:
The row of cards across the top of the Incidents tab, headed "Incidents on" the day shown (Phase 12 chapter 10 as amended, v1.243.0): one card per incident built on that day, newest first, with its cameras, span and events, Open, On map and Add the ticked; as many cards as fit the one row, the rest behind "and N more", and "Every day" opening the list of every incident of the case. The incident a person has just made is first and marked New (one they added cameras to, Added to), for them, until they make another or close the browser tab. It replaced Built on this day and the lead's count of incidents built.
_Avoid_: incidents table, incidents bar (the Map page has the bar), carousel, history

**Built on this day**:
From v1.212.0 to v1.242.0, the panel under Your incident on the Incidents tab (Phase 12 chapter 10); from v1.243.0 its rows are the Incidents band. As it was: one row per incident built on the day shown, with a small bar of its span on the day's scale, its cameras, span and events, who built it, Open, On map and Add the ticked; a press on its name lights its cameras' lanes and its column on the strip. "every day" opens the lead's list of every incident in the case.
_Avoid_: incidents table, history, list of incidents (as a page word)

**Clock line**:
The vertical line across the Incidents tab's lanes while cameras are ticked (Phase 12 chapter 9, v1.201.0), with its time of day at the strip's foot (from v1.212.0 in the names' row above the lanes, where the Wall's clock moves it while it plays): the moment the map at the foot shows every ticked camera at and the moment the pictures on the lanes and in Your incident are cut at. Dragged along the lanes, inside Your incident's span; at the span's start until dragged. From v1.202.0 a ring on a lane's tick box marks a camera within 50 m of a ticked one at the line, by their paths, worked out in the browser. Nothing is kept when the tab is left.
_Avoid_: moment line (a Moment is a description), playhead (that is the incident page's), scrubber, cursor, needle

**Suggested**:
Gone from the Incidents tab in v1.200.0 (Phase 12 chapter 8): the app suggests nothing there; the person ticks. The word stays for the history of v1.197.0 to v1.199.1 below.
On the Incidents tab (Phase 12 chapter 7, v1.199.0), videos the app thinks go together, whatever found it: their clocks (the offer of Phase 6), their paths (within reach of one another for minutes, Phase 12), the notes under them (a Forming run), or the Same day. One shape everywhere: a numbered dashed column on the strip, the same number in the Reader, the officers' names, one line of why, and the same presses: Make an incident (or Add to the incident it ran during), On the map, and Not this, which puts the suggestion away for the case by its key. Nothing is made without a press.
_Avoid_: proposed incident, candidate, offer (as a page word), forming card

**Reader**:
Gone from the Incidents tab in v1.212.0 (Phase 12 chapter 10): Your incident is a panel of its own, the day's incidents are Built on this day under it, and a camera's facts are on its lane's hover. Before that, the box beside the Incidents tab's strip (Phase 12 chapter 7, v1.199.0) that read whatever was pressed on the strip: with nothing pressed, the day (its counts and the case's incidents with Open and who built each); a shaded incident column, or a lane's camera. From v1.200.0 it is Your incident while any camera is ticked. One place to read, in place of cards and a table.
_Avoid_: side panel, inspector, details pane, drawer

**Forming**:
On the Incidents tab's strip (Phase 10 chapter 5, v1.180.0), two or more videos that overlap on the case's clock with notes gathering under them: a dashed bracket in the forming lane and, for the three most noted, a card under the strip with Make it (the picker, those videos ticked), Choose myself and Not these. A bracket with no notes is drawn faint and makes no card; Not these folds one to faint for good, by the same key the clocks' offer keeps. A forming one is never called an incident until it is made.
From v1.199.0 a Forming run is one kind of Suggested, drawn and read as the others are.
_Avoid_: proposed incident, candidate, draft incident

**Same day**:
On the Incidents tab's strip (Phase 10 chapter 5, v1.184.0), the loose videos of one day that sit in no forming bracket, two or more of them, or one beside an incident or a forming one: a dotted bracket over each and one card, which says how they stand in time to the day's incidents and offers Add to the forming one (or to the day's incident), Choose myself, and Its own matter, which puts the set away by the offers' key. Never called an incident until one is made. The day chips and the Date strip mark a day whose videos ran together with a dot.
From v1.199.0 the Same day is read in the Reader's day reading, with Make an incident (New incident with them ticked), Add to the day's incident or forming one, and Not this.
_Avoid_: same-date incident, group

**Still**:
One frame of a video at a moment, cut on request from its playback copy by the app's grabber and never kept: in the notes export and the timeline report at a note's or an event's moment (Phase 9 chapter 4, Phase 8 chapter 12), in Comparison to Word for a whole case at a reading's moment (Phase 13 chapter 5, v1.250.0), and on the Incidents tab's forming and day cards and the picker's rows (Phase 10 chapter 5, v1.185.0), the same moment from every camera, so a person can see which cameras belong together. Served as content, private and never stored on the machine that looked, to whoever may open the recording.
_Avoid_: screenshot, thumbnail, frame grab, snapshot (that is a night's Backup)

**Event**:
One entry on a Chronology: a time of day on the Incident clock, a line of text, its source (a person, the words of one camera, or the camera line of one camera), and the cameras that show it. Added by a person at the moment being watched, from a line under a camera, or from a chat's citation; or proposed by the assistant from a camera's Digest (source assistant, chapter 3), or found by the app's own search for a Watch phrase (source watch phrase, Phase 7 chapter 2); a proposal stays Proposed under the Chronology and joins it only when a person accepts it (from v1.168.0 a proposal is a Proposed event on the camera's recording, and accepting it writes a Note there, so the row that joins the Chronology is a note event saying where it came from; Phase 10 chapter 4). Or the office's Note on a line of a synced camera's transcript, which is an Event on that Incident's Chronology at the line's moment by itself, with the source **note** and the writer's name on its pill ("Note by D. Meehan, BWC2-1"): the same words as the note, changed or removed from either place, gone from the Chronology when the camera leaves; Phase 8 chapter 11 calls that row a note event. A press on an Event's mark, its time or its card seeks every camera and brings the camera it came from to the front (Phase 8 chapter 12). Phase 6 chapter 2.
_Avoid_: mark (that is a live recording's), moment (that is a description), bookmark, flag; shadow, mirror, copy, link (for a note event)

**Proposed event**:
A moment on a Recording the assistant's judgement, the Watch phrases, a Look for run or the Comparison put forward, with a sentence and why it matters, waiting for a person's Accept or Dismiss on the Incident's Proposed events layer (and, from the second release of Phase 10 chapter 4, the case's Proposed events tab); the code and the database call the row a Proposal. It touches nothing until accepted; accepted, it is a Note on that Recording in the acceptor's name, saying where it came from. Remove that Note whole and it waits again (v1.260.3). Until v1.167.0 an Event row marked proposed. Phase 10 chapter 4, v1.168.0.
_Avoid_: suggestion, candidate, auto event, AI event, proposal (on a page; the row's name in code)

**Path**:
A camera's positions over its Recording, read from the Path file beside the video: a list of Fixes with the second of the recording each was taken at, the spells with no fix, and the readings the file carries (the microphone, the battery, and for an in-car unit the lights, siren, brakes, crash sensor, bookmark and speed). Kept on the Recording, one per video, and gone with it; drawn on the Map tab; its readings answered by Gideon anywhere in the Case. Never a position the app invented. Phase 12 chapter 1.
_Avoid_: track, trace, route, GPS log, trajectory

**Fix**:
One reading of where a camera was: a second of its Recording, a latitude and a longitude from its Path file. A stretch with none ("no fix") is the camera indoors or out of sight of the sky; the app draws nothing there. A fix the camera could not have made (a far-off point its file keeps returning to, or one fix kilometres from its neighbours) is a **jump** and is left out, with a reading that says so (chapter 6.11, v1.211.0); a jump the app keeps is never drawn as a line. Phase 12 chapter 1.
_Avoid_: point, waypoint, ping, location (that is a place, not a reading), coordinate (on a page)

**Path file**:
The text file a body-worn or in-car camera's export puts beside the video, with the video's name and the ending .vtt, holding one reading a second: the position, the microphone and battery flags, the wearer, the unit, the department, and for an in-car unit its own clock, speed and switches. Added from the Case's head (Add path files), where a folder's worth finds their videos by name; kept with the Recording as the camera's own record. One whose video is not in the Case yet waits on the Case, read by nothing, and becomes the Recording's Path when a video of its name lands (Phase 12 chapter 6). Phase 12 chapter 1.
_Avoid_: GPS file, metadata file, subtitle file, sidecar, caption file

**Camera's own officer**:
The officer a Recording's Path file names for its camera: who wore a body camera, who drove an in-car unit (v1.287.0, Phase 12 chapter 4). Where speakers are named the Recording says so in one sentence ("Ash Kim wore this camera (BWC-3), from its path file."), a Speaker who has that name is marked **wore this camera** or **drove this unit**, and the officer stands first among the names the files give. It says whose camera made the Recording and never who is speaking on a line: the app matches no voice to an officer, and a person still chooses the name and answers each line. Absent without a Path file, where the file names nobody, with Maps off, and outside a Case.
_Avoid_: owner, operator, wearer (for an in-car unit), the speaker, the camera's voice

**Reading**:
One moment a Path file records of its camera, with its time of day: the camera on and off, the officer activating it, the mic muted and back, the lights, the siren, the brakes, the crash sensor, a bookmark, a low battery, the top speed, a spell stood still, a stretch with no fix. Listed per camera on the Map tab (Phase 12 chapter 3), drawn on the lanes, told to Gideon, the memo, the comparison and the timeline report, and offered to the chronology as a Proposed event with the source "From the camera's file".
_Avoid_: metadata, telemetry, event (that is a Chronology's), flag (on a page)

**Map**:
The Case page's tab that draws every camera's Path on a street map (or on plain ground when no Basemap is installed), on one clock, one day at a time: Play, the strip with a lane per camera, the markers moving, the events to press (camera on and off, lights, siren, mic, bookmarks, notes), the list of cameras with a tick for each (ticked is drawn; the names first, the rest behind the row's disclosure), the video a press away in the Preview, a note from the map, Within a circle (a circle to widen on the map, answering which cameras passed inside it and when), and Add path files. From v1.210.0 (chapter 6.10) the Map is a page of its own under the case bar: the play controls and the Show choice ride on the map's top edge, and the lanes band under the map carries every camera of the day as a lane whose head is its row (the tick, the colour, the name, the speed, the ▸ to its reading), with the folds under, the split between map and band the person's own; there is no separate list, and the old tab address goes to the page. Phase 12 chapters 1 and 6. The same map is a Map panel on the incident page following that page's clock, with Larger map in the wall's place, and Save a picture keeps a view of it as a Document (chapter 5).
_Avoid_: GIS, tracking view, GPS tab, geo

**Tile**:
A small window on the Map, playing one camera's video at the clock's moment, muted unless chosen: its bar the camera's colour and name (and a vehicle's speed), opened from the camera's name tag or row, riding with the camera's marker until dragged, then pinned where it was dropped with a line following the marker as the camera moves; several at once, closed one by one or all together. Not the Preview, which plays one recording with its caption and note box. Phase 12 chapter 6.
_Avoid_: pop-out, mini-player, thumbnail, picture-in-picture, PiP

**Timelapse**:
A GIF of the Map over a span of the clock, made with **Save a timelapse** on the Map page (v1.241.0, Phase 12 chapter 6.12): only the cameras ticked in the list, their markers, trails and names moving as the clock runs fast, with the clock, the day and the scale in a band under every frame. It runs 15, 30 or 60 seconds at eight frames a second, in one of two sizes, with the map framed as the person had it. Kept as a Document of the Case beside the pictures of the map, about the incident shown when there is one; it moves on its own page, downloads as the GIF, has no words and is never compared. Not a Clip, which is a piece of a recording's own video and sound.
_Avoid_: animation, movie, video (that is a recording's or a Clip's), replay, playback export

**Basemap**:
The street map behind the Paths: one file of OpenStreetMap-based tiles on the office's own server, holding the whole United States with its territories or the states and territories the office named. An Admin fetches it with one command on the server, `./transcribe basemap fetch` (v1.232.0), or cuts a file on a workstation and places it with `./transcribe basemap FILE`. It is served to signed-in browsers by the office's own server; the app itself never fetches it, or anything else, from outside. Without it the Map tab draws its Paths on plain ground and says so. Phase 12 chapter 1.
_Avoid_: tiles (on a page), tile server, online map, Google Maps, satellite

**Proposed events tab**:
The Case page's tab that lists every Proposed event of the Case in the chronology's shape (v1.169.0, Phase 10 chapter 4): by day and time of day on the recordings' clocks, with the recordings' band, a lane of the proposals, a lane of the day's notes and the incidents lane; each entry with its sentence, why it matters, the line it rests on, its source, and Accept, Accept and edit and Dismiss; the ones on recordings with no clock under Not yet placed. Its Propose events reads every recording in the Case that has a transcript. A press on a time opens the Preview's window with the proposal above the lines and the same three choices. Between Search and Notes in the bar; hidden when the assistant is Off and no Watch phrase is listed. From v1.259.0 it opens with one small box saying what it does, a Case of sound recordings has it too, and its run reads each Recording under the instruction for what it is: a Jail call or Phone call as a call, an Interview as an interview, a Body camera or any other Recording with a picture as a camera, any other sound Recording as itself (four templates on the Templates page).
_Avoid_: suggestions tab, AI tab, proposals list, timeline of proposals

**Watch phrase**:
A word or phrase the office always wants an Event for, listed one per line in the Watch phrases setting. On every Propose events run the app itself searches each synced camera's transcript, and its Digest's picture lines, for every watch phrase, whole words and any case, before the engine is asked, and proposes an Event at every line that carries one, with the source **watch phrase** and the line it rests on. A promise the engine's judgement cannot break. Phase 7 chapter 2.
_Avoid_: keyword, trigger, alert, hotword, rule

**Look for**:
The box beside Propose events, and the run it makes. With something typed in it the button reads **Look for it** and the run is a Look for run: the assistant reads each synced camera once and proposes only the moments that bear on what was typed, in what was said or what was seen and under other words for the same thing, at most four a stretch; the proposals already waiting stay, the watch phrases are not searched again, and each proposal it makes has the source **looked for**. The words typed are that run's alone, never stored past it and never logged. A Look for run is not a reading of a camera for "Not yet read", and it is not Search for it, the button on a Comparison's Not found Claim, which is the case's Search and reads nothing. Phase 7 chapter 2, amended in v1.96.0.
_Avoid_: query, prompt, filter, search (that is the case page's box), keyword, topic run

**Incident memo**:
The memo the AI assistant writes across every synced camera of an Incident, on the Incident page's Memo tab: written in two passes (ADR 0016, v1.91.0), the Facts sheet drawn from the incident record (the cameras' Digests merged onto the Incident clock, made by the app for the call and never stored) and the Chronology's Events, then the memo written from the sheet alone; each sentence that rests on an Event carrying its number, every time the time of day and a citation that plays every camera. One per Incident, replaced by Regenerate (both passes) or Rewrite from the sheet (the second alone), marked stale when the Events or the cameras change, exported to Word with the Facts sheet and the Chronology as its last pages. Its instructions are the Memo facts sheet and Incident memo templates. Phase 6 chapter 3.
_Avoid_: report, narrative, incident summary (a Summary is one recording's), timeline (the Timeline view and the Timeline report are other things)

**Facts sheet**:
What the Incident memo is written from (ADR 0016, v1.91.0): the data the AI assistant draws from the incident record and the Chronology in the memo's first pass, under a schema, and the app checks: the people who matter, a timeline of the moments from the first camera's start to the conclusion, the rights advisements, the questions before rights, the searches, seizures and force, the statements that matter, the gaps, the outcome; every time marked when it is off the record, every quote marked whether the record holds it word for word, the timeline marked when it stops early. Kept with the memo, shown on the Memo tab under a fold, printed in Memo to Word. Its instructions are the Memo facts sheet template.
_Avoid_: extraction, outline, notes (the office's Notes are another thing), summary, the record (the incident record is what the sheet is drawn from)

**Timeline report**:
The Incident's Chronology as a document a person hands over, from Export on the Incident page (Phase 8 chapter 14): the cover, the cameras and the band of their spans, then the Events down the pages in Spells, each entry with a still from its camera at its moment, the words heard on that camera around it, what the camera showed from its Digest, the Note and the why. Made from the Chronology as it stands when it is asked for, never kept; the stills are cut for the document and deleted with it. The Chronology is where the Events are decided; the report only prints them.
_Avoid_: timeline export, incident report, storyboard, slideshow, the memo (the Incident memo is the assistant's account; the report is the office's events)

**Note**:
A person's own line under an Event, or under a line of a Transcript, up to 2,000 characters: what it means for the case, a page cite, a thing to do. Kept with who wrote it and when it last changed; written and changed where it sits (the event box, or the box under the line); printed in the Chronology's exports and in the transcript exports that say "with notes", never in a plain export, a caption or a Clip; told to Gideon as the office's own words and never written or rewritten by it; listed together on the Notes tab. A note on a line of a recording that is a synced camera of an Incident is also an Event on that Incident's Chronology, at the line's moment, one thing in two places (Phase 8 chapter 11); a note on an unsynced camera's line, or on a recording in no Incident, is a line note alone. A note written from the Preview at a moment when nothing is being said has no line to sit under, so it is kept at the moment itself (v1.99.0): still a Note to the person, shown in a row of its own between the lines, at its own time and in a colour no line has, with no mark beside it since the note's words are enough (v1.99.1), listed with the notes on lines, printed in the exports with notes at its time, an Event on a synced camera's Chronology at the exact moment, and never a line of the Transcript (no plain export, caption or reading of the transcript carries it). A line counts as being spoken when the moment falls inside it or within three seconds of its start or end; it belongs to the Recording, so Process again leaves it where it is. A note may be a Proposed event or a Comparison's Finding a person accepted (v1.168.0): the sentence is the note, the acceptor is its writer, and it says where it came from ("from a proposed event", "from the report, page 4, paragraph 2") wherever it shows; Phase 10 chapter 4. Phase 7 chapter 1 for an Event, Phase 8 chapter 2 for a line.
_Avoid_: comment, annotation, remark, bookmark, flag; timed note, moment note, floating note, silent line (a note at a moment is a Note, and never a line)

**Case bar**:
The Case page's head carried onto every page that belongs to the Case (v1.171.0, Phase 8 chapter 1 amended): the case's name, a link, then the case page's tabs with their counts in the same place, the tab the page lives under lit and the page's own name after it. On the recording page, the incident page, the document page, the Notes page and the Speakers pages; never in a window of its own. Drawn by one helper, `core.case_bar`, which the case page's own bar also uses.
_Avoid_: breadcrumb, navbar, header tabs, second navigation

**Notes tab**:
The tab on the Case page that lists every Note in the Case, on lines and on events, newest first, each opening where it was written; with Download notes, a Word document of them all for the office's own reading. Phase 8 chapter 2.
_Avoid_: comments, annotations, notebook

**Notes page**:
The Page shape of the Notes tab (v1.172.0; a page of its own from v1.121.1 to v1.171.1), reached by the **Notes page** button in the case page's head on every tab, or by **Page** on the Notes tab's toggle beside Rows and Chronology (the old address redirects there): the notes as the wide left column (grouped by recording in call order with pills by writer and type, a Find box, Previous and Next note or Previous and Next call), the recording in hand on the right (its one player bar, the waveform with the notes marked, the lines around the moment with the note under its line, Note at this moment, Mark reviewed), and Recordings and Details as buttons in the head; the columns were the other way round until v1.127.0. Open the call opens the whole call in a pop-out over the page, never a jump away; Open the full call inside it is the one door to the recording page. Phase 9 chapter 4.
_Avoid_: notes pane (the pane is the case page's right column), notebook, review page, desk

**Open as a page**:
The former name (v1.119.0 to v1.121.0) of the door to the Notes page, a button on the Notes tab; since v1.121.1 the door is the **Notes page** button in the case page's head, seen from every tab and there on a case with no notes yet. Phase 9 chapter 4.
_Avoid_: Open as a page, on any new page

**To check**:
A person's mark on an Event that something needs looking at, shown as a pill on the Chronology tab, counted in its head line, printed in the exports, and told to the memo, which says where a point is unsettled. Cleared only by a person. Phase 7 chapter 1.
_Avoid_: flag, todo, open

**About**:
The Chronology's one paragraph before the events, up to 2,000 characters, kept on the Incident and edited from the top of the Chronology tab: the matter, the date, the cameras' owners as the office knows them. Printed on the export's cover and told to the memo. Phase 7 chapter 1.
_Avoid_: description (that is a Recording's note), summary, introduction

**Sync sheet**:
The place every camera's syncing is done on the incident page (Phase 6 chapter 5): opened by Sync in the transport or on the Cameras tab (and from a tile until v1.255.0, when a tile's Sync became Sync by hand, which reaches the sheet by Other ways to sync it); one row per camera with its clock, its place, a tick and its controls; Sync all has the app try each camera in the order that works (its clock checked, its clock unchecked, its path file's clock, the sound against a camera in step, then a person's hand), and a camera the app could not sync says why and shows what to do next (needs a hand).
_Avoid_: auto-sync, calibrate, align, offset, drift

**Sync by hand**:
Putting one camera of an Incident in step by eye and ear, and the box that does it (v1.255.0, Phase 13 chapter 10), opened by Sync on the camera's tile: the camera beside another that runs at the same time, a few seconds played round and round with both heard, a **sound picture** of each (the loop's stretch of its kept sound, drawn one above the other, the lower one dragged sideways), **Earlier** and **Later** by a second or a tenth, and the bar of that camera alone movable on the strip. A move is only tried until **Keep**, which saves it and leaves the camera Synced by hand; Put it back, Close and Escape leave it where it was. Until v1.255.0 this was four nudges that saved at each press, and a drag of any bar on the strip. From v1.310.0 (Phase 13 chapter 15) the quick work by eye has its own place: **Earlier**, a ruler and **Later** under each picture of the Wall, as a Multiview has, moving the camera by a tenth of a second, 1 second or 5; there too a move is only tried until **Keep** and undone by **Put it back**, and the bar of a camera with a tried move is dragged on the strip. Sync by hand itself is unchanged.
_Avoid_: nudge, fine-tune, offset, align, calibrate, trim, waveform (that is the viewer's Timeline), jog

**Incident clip**:
A Clip cut from an Event of an Incident: the event's cameras over its span, the focus camera large or a grid, the Incident clock and the camera ids burned in, the sound from one camera. A Clip like any other on the Clips page, whose Recording is the sound camera's, carrying besides the Incident, the Event, the cameras and the layout so Render again remakes it. Phase 7 chapter 1.
_Avoid_: montage, multicam export, wall clip

**Person**:
One human being in a Case, as named across its Recordings: every Speaker in the Case's Transcripts given the same name is that Person. Holds an optional Role and notes, lives only inside its Case, and stays until someone deletes or merges it. A Person shows up as a Speaker in each Recording they are in.
_Avoid_: speaker (that is the label in one Transcript), party, participant, contact

**Role**:
The optional part a Person plays in the matter (Defendant, Officer, Interpreter, and the like), picked from a list an Admin keeps. Printed beside the name on a Transcript export's cover.
_Avoid_: title, type (that is a Recording's)

**Speakers tab**:
The tab on the Case page that lists the Case's People, where each appears, and the Recordings whose Speakers are still unnamed; the one place a Person is renamed for the whole Case, merged, or deleted. Its headline counts Recordings to name, never Speakers as though each were a person (v1.257.0): an unnamed Speaker is counted once on every Recording it is heard on. The viewer's own Speakers panel names one Recording's Speakers only.
_Avoid_: speaker management, people page, Speakers panel (that is the viewer's)

**Last activity**:
The most recent use of a Case by its owner or a Collaborator: opening the Case, opening a Recording in it, adding or moving one in, correcting, naming a Speaker or changing a Person, asking for a Summary or Chat, saving or downloading a Clip, exporting, renaming or sharing the Case, pressing Keep, or restoring it from the Recycle bin. Handing the Case over (Reassign, Transfer) and an Admin's audited opening do not count. The Retention policy's clock starts over at every Last activity.

**Reassign**:
An Admin giving a Case, or every Case a user owns, to a named user. The way a leaver's Cases find a new owner. Does not start the Retention policy's clock over.

**Transfer**:
An owner giving one of their Cases to a named colleague; the old owner stays on it as a Collaborator. Does not start the Retention policy's clock over.

**Share**:
The owner's grant of access to one Case to one named colleague. One kind only: whoever a Case is shared with can do inside it everything the owner can, short of sharing, renaming, transferring, or deleting the Case. One mark widens it, Also an owner (Phase 9 chapter 3); nothing narrows it.
_Avoid_: permission, access level, viewer, editor (there are no levels; Also an owner is a mark, not a level)

**Collaborator**:
A person a Case is shared with. Their work in the Case counts as its activity, and the Recordings they add count against the owner's room.
_Avoid_: sharer (could mean either person), guest, member

**Sharing**:
The admin toggle that lets owners share Cases. Off hides every Share without ending it.

**Team**:
Everyone with a Case: its Owner first, then each Collaborator, each with when they last opened the case, how many Recordings are assigned to them, how many they have reviewed and how many they have noted; one list in the case page's right pane, seen by all of them, with Add people beside it for those who may. Phase 9 chapter 3.
_Avoid_: members, group, roster, sharers, Shared with (the old panel's heading)

**Owner**:
The one person a Case belongs to, who created it or was handed it by Transfer or Reassign: the quota and the Retention policy's clock are theirs, with Rename, Transfer and Delete, and the Also an owner mark. First on the Team with an Owner pill.
_Avoid_: creator, lead, manager, admin (that is the Admin)

**Also an owner**:
The one mark an Owner may put on a Collaborator's Share so they may add and remove people and assign, unassign and divide as the Owner does; Rename, Transfer, Delete and the mark itself stay the Owner's. Not a level: nothing is narrower than a Collaborator. Phase 9 chapter 3.
_Avoid_: co-owner, role, permission, level, editor, manager, deputy

**Assigned to**:
The one team member an Owner or an also-owner has given a Recording in a Case to work on: set on one row, on ticked rows, or by Divide among; cleared by Unassign, by removing the person from the Team, or by a move to another Case. Shown as a column on the Recordings tab, in the recording page's head ("Assigned to you"), on the Notes page and on Home ("6 of 80 left for you", a plain pill, never under Needs you). Says who, never whether. Phase 9 chapter 3.
_Avoid_: assignee (on a page), owner (of a Recording), task, to-do, taken, workload, status

**Divide among**:
The Owner's or an also-owner's one press that deals the Case's unassigned Recordings evenly, oldest added first, among the ticked team members; it never moves an assignment somebody made. Phase 9 chapter 3.
_Avoid_: split, distribute, allocate, auto-assign, balance

**Mine**:
The Recordings tab's filter for the Recordings assigned to the person looking; "Mine, not reviewed" is the pill for the ones still to do. Phase 9 chapter 3.
_Avoid_: my queue, my tasks, inbox

**Reviewed**:
The assignee's mark that their work on a Recording is complete, with who and when and whether it was marked with nothing to note: made with Mark reviewed, which asks one question first, undone from the toast or with Not reviewed after all, by the assignee or an owner alone; cleared when the Recording is given to a new assignee. Shown as a green pill wherever the assignment is. The one state of a review; not "Done", which is a Recording's transcription state. Phase 9 chapter 3.
_Avoid_: done, complete, completed, finished, closed, checked off, in progress

**Retention policy**:
The admin-set rule that moves a Case to the Recycle bin the night it reaches a set number of days without activity, whatever else is going on. One clock per Case; no exceptions and no holds. The clock pauses while Folder management is off.
_Avoid_: auto-delete, expiry, legal hold

**Retention warning**:
The amber mark a Case carries on the Cases page during its last days before the Retention policy deletes it, with the matching line in the nightly Retention digest.

**Keep**:
The one-click act on a warned Case that starts its Retention policy clock over, as opening the Case would.

**Preservation copy**:
One zip of a Case's work, every document in it a Word document, made from the case's Details tab and laid out to be saved to the client's file of record: the Transcripts with their Summaries and Chats, the Case Chats, the notes, the chronology, each Incident's work, the comparisons, a record of the Clips, the people and names, and the activity record. Recordings and documents that were uploaded are listed in it, not included; a Recording made in the app is included. Made in the background, kept on the Case until it is made again, and marked "behind the case" once the Case has changed. From v1.245.0 it is also made by itself when a Case is deleted, unless the office has turned that off, and then outlives the Case in Archived; from v1.246.0 its owners are mailed that it is there, with the file when it goes to one person and the office allows, and reminded each night until one of them has taken it. Phase 14.
_Avoid_: archive, backup (that is the office's own, of everything), bundle, package, case export, case zip

**Archived**:
The fourth view of the Cases page, after the Recycle bin: the Preservation copies of Cases that are gone for good, each kept for the days an Admin sets (Preservation copy kept, 30 by default) from the day its Case was deleted by a person or wiped from the Recycle bin, then removed by the nightly sweep. The copy's owners (the Case's Owner and everyone who was marked Also an owner, from v1.246.0) see their own and Admins see everyone's; each row downloads its copy, and the Owner or an Admin may remove it now. A copy taken by one of them says by whom, and asks before it is downloaded again. A Case cannot be brought back from here: only its written work is kept. Phase 14 chapter 2.
_Avoid_: archive (as a noun for the copy or the place), backup (that is the office's own, of everything), trash, history

**Recycle bin**:
Where a Case the Retention policy has deleted waits, out of every list and unusable, for a set number of days before it is wiped for good. The owner or an Admin can restore it meanwhile; the wait pauses while Folder management is off. Nothing a person deletes goes there.
_Avoid_: trash, soft delete (an implementation term)

**Notification**:
An email the app sends to a person about their own work: the Retention digest, a Case shared with them, a Case handed to them, a Batch finished, a recording sent to them, a Preservation copy kept, or one of the three about Vision (done, requested, allowed). It names things and quotes nothing, and nothing in the app ever waits for it. It carries no attachment, with two exceptions an office turns on: a recording sent to a colleague (Dictation by email) and a Preservation copy (Attach the Preservation copy).
_Avoid_: alert (that is mail to the Operator address), notice (that is wording printed on exports)

**Retention digest**:
The one Notification a person can get in a night, sent after the nightly sweep and listing every Case, their own or shared with them, that the Retention policy will delete soon. Sent every night while there is something to say; the last one about a Case is the final warning on the night before its deletion, and nothing is sent about a deletion or a wipe.
_Avoid_: reminder, alert

### LLM features

**AI assistant**:
The app's four language-model features together: Summary, Chat, Speaker suggestions, and Moments. Each runs only when a user asks, never by itself, and works from one Transcript, or from every Transcript in a Case as a Case Chat, and nothing else. (Since Phase 5 and Phase 9 the Speaker check and Summaries tonight run as a Transcript lands by the office's settings, and ADR 0026 adds the translation run; each still works from the Transcript alone.)
_Avoid_: the LLM, the model (in anything a user reads)

**Summary**:
English prose the AI assistant writes about one Transcript when a user asks, in the shape of a Summary template, with every point tied to a time. A Transcript can have several; each can be exported to Word.

**Summary template**:
An admin-kept instruction that fixes the shape of a Summary. "Standard summary", the "Video summary", one per shipped Recording type, and the shipped Kinds are built in (nineteen in all); Admins may add more, and users choose one only when more than one is offered. One ticked under "Offer on the New recording page" is a Kind (v1.295.0), and its name and the line under it are what people read there; both are the office's to reword, on a built-in one too.

**Overview**:
The first part of a Summary (the lines after its Overview or Summary heading, else its first part, else its first 600 characters), read by the Case Chat in place of the Transcript when a question is over the ceiling (Phase 9 chapter 6). Still the Summary's own text, kept for its own sake; nothing is indexed.
_Avoid_: abstract, digest (that is the Digest), index, embedding

**Summaries tonight**:
The Upload page's tick, "Write each recording's summary tonight", and the night's run of them: each marked Recording's Summary written in the overnight window with its type's template, oldest first, one or two at a time, not reached meaning tonight again (ADR 0017). An Admin's Enrich now takes a video's waiting Summary with it: written as the vision ends, not at night (v1.261.0). Phase 9 chapter 5.
_Avoid_: bulk summary, Summarise all, batch summaries

**Scope**:
The Recordings a Case Chat question is put to: the whole Case, or the Recordings narrowed to on the page by the filter box, a Search's hits, or the Notes page's pills. Kept on the turn, said in the drawer's head and in the answer's first line. Phase 9 chapter 6.
_Avoid_: selection, context, picker, filter (that is the box)

**Pointed to**:
The Recordings the overview pass of a Case Chat question names as bearing on the question, in order of relevance, read whole in the second pass as many as fit (ADR 0018). Phase 9 chapter 6.
_Avoid_: retrieved, ranked, top results, hits (those are Search's)

**Video summary**:
The shipped Summary template for a video Recording without a Recording type, when Moments reach answers: what was said and what the camera showed interleaved, and a part "Seen but not said" for what the camera showed that nobody spoke about. A Recording type still wins: a body camera recording keeps its Body camera summary. The viewer's button reads "Summarise this video" on such a Recording. Phase 4.
_Avoid_: visual summary, combined summary, multimodal summary

**Focus**:
The user's optional steer for one Summary, such as "the timeline of the evening of March 3".

**Chat**:
A conversation with the AI assistant grounded in one Transcript or, as a Case Chat, in every Transcript in a Case, and nothing else: it answers from those Transcripts and declines everything outside them. A Transcript or a Case can have several Chats; each can be exported to Word.

**Citation**:
A time in a Summary or a Chat answer that the app has matched to a Segment, shown as a link that seeks the player. In a Case Chat it names the Recording as well and opens that Recording in the viewer at that moment; a time inside the Recording where no line starts, which is how the Digest cites what the camera showed, is a Citation to that second, and the pill's hover shows the Digest's line for it (v1.82.0). A time the app could not match is not a Citation; on the recording page it can still be pressed, drawn in grey with a dashed edge, and plays from the time as written (v1.267.0).

**Gideon**:
What the chat is called on the pages, as shipped: the value of the Appearance setting What the chat is called, which an office may change. The tab, the Ask button, the drawer's head and a conversation's export title carry it; code, settings, file names and audit rows keep the word Chat. Not the engine: GIDEON, the office's other project, is what the app talks to. Phase 7 chapter 5.
_Avoid_: bot, assistant (as a name), AI (as a name), the engine's name

**Case Chat**:
A Chat grounded in every Transcript in a Case, as the Case stands when each question is asked. It belongs to the Case, is open to whoever can open the Case, and leaves with it; the "Chat across cases" setting turns it on and off. The Gideon panel's list opens on your own chats, with everyone's one tab away, and a colleague's chat names who asked (v1.126.0); nothing is hidden by it.
_Avoid_: cross-Case Chat (would mean several Cases), Case-wide Chat

**Reading**:
One pass of the AI assistant over whole Transcripts that fit together in one call, about six hours of talk. A Case Chat question takes one Reading when the Case fits and otherwise several Readings and a combining step, which the page calls parts. An Incident's synced cameras are one item of a Reading, read as the Incident's record at one Sitting rather than as their own Transcripts and Digests (v1.87.0); each part is told which Recordings it holds, and the combining step joins the parts in time order rather than comparing them. The case page says how full the Case is (v1.163.0, Phase 9 chapter 6): one strip under the head's pills, "One reading", "4 readings" or "Over the ceiling", with the hours of recordings against the ceiling, and the drawer says what a question read in how many Readings; each Transcript keeps its share of a Reading for it, as a camera keeps its share of the Sitting.

**Speaker suggestion**:
A name or role the AI assistant proposes for an unnamed Speaker when a user asks, with the Segment that shows why. Nothing changes until the user accepts it. Inside a Case, the AI assistant is told the Case's People, so it can recognise a Person already named elsewhere. A name is kept only when the Transcript backs it for that Speaker (v1.105.0): they say it of themselves, or a different Speaker calls someone by it; a name a Speaker calls someone else by is the other person's, and the suggestion says which of the two it rests on.

**Sketch**:
The Speaker check's reading of who is who across the whole Transcript, written by the AI assistant before it checks the lines (v1.100.0): for each Speaker, who they seem to be from the words alone, how they take part and what tells them apart. Given to every window of the check so a stretch is judged with the whole conversation in view; kept on the run and, since v1.129.0, off the page (it was shown under "Who is who, as the check read it" from v1.100.0, and read as a long explanation nobody asked for); it is the engine's reading and never a finding, and it names nobody the words do not name, and a Sketch that cannot be written leaves the check to run without one. Never a Summary and never logged. Phase 5 chapter 3, amended in v1.100.0; the fourth stage of chapter 4's accuracy plan, in part.
_Avoid_: profile, persona, dossier, character list, summary (that is a Summary), cast

**Speaker check**:
The AI assistant reading a Transcript whose Speakers were told apart for lines whose words show they belong to a different Speaker than the voice split gave them (Phase 5 chapter 3): since v1.100.0 it first reads the whole Transcript once and writes a Sketch of who is who, then reads the lines in one window when the whole fits the engine and in windows of a few minutes otherwise, each given the Sketch. It runs by itself as the Transcript lands, when the office has it on, or from Check the speakers on the Speakers page. It proposes and never applies: its findings are Speaker corrections. It never merges a Speaker and never changes a word; since v1.139.0 (ADR 0021), on the Recording types the Admin lists, the voice step gives its word on every proposal, proposes moves of its own and may propose a Hand-over, which a person's Yes turns into a new Speaker; since v1.140.0 Suggest names is a part of the same run, which keeps this name. Words to avoid: relabel, re-diarize, auto-correct.

**Hand-over**:
A finding of the Speaker check (ADR 0021; v1.139.0): a second voice taking over under one Speaker's label from a time, found by the voice step clustering the label's lines, shown as a question on the Speakers page ("From 6:12, is this a different person under Speaker 2?") with Yes, which splits the label at that time into a new Speaker, and No. Never proposed where the two clusters differ mainly in loudness. On the office's recordings it caught what a Voice print could not: a phone passed from hand to hand under one label.
_Avoid_: speaker change (that is every turn), split (the act, not the finding), hand-off, new speaker

**Speaker correction**:
One line the Speaker check says belongs to another Speaker already on the Transcript: the line's words, its time, who it is labelled as, who it should be, and the assistant's reason in a few words. Listed under Suggested corrections on the Speakers page until a person accepts or dismisses it. Accepting moves the line exactly as the number keys do, with the same audit row and the same Undo; a correction whose line changed since the check is dismissed rather than applied. Since v1.129.0 the page lists them as the check's proposals under the Speaker cards, and a pending one follows a merge made from a card. Words to avoid: reassignment, fix, auto-fix.

**Speaker card**:
What the Speaker check found about one Speaker label (v1.128.0): that a share of its lines read as another Speaker's, with the share, what the voice step heard on them (two voices, one voice, silent), three moments to hear and one of the label's own. Since v1.129.0 it is drawn as a question, "Is Speaker 5 the same voice as Speaker 2?", with one line under it ("About a third of Speaker 5's lines read like Speaker 2. Yes settles 58 lines."), **Yes, the same voice** (the page's Merge, with Undo; the pending Speaker corrections follow the merge) and **No**; a card the voice step argues against has no yes. Under the cards, one card per **stretch**, a run of Speaker corrections between the same two Speakers close together, drawn as the same kind of question ("Are these 5 lines Speaker 1's?") with **Yes, move them** and **No**; the voice-backed first, the ones the voice could not judge and the ones a speaker question would settle under folds with their counts. Everything the check found is a **proposal**, the biggest first, and a count of found, settled and left goes down as the person answers. Phase 5 chapter 3. _Avoid_: suggestion, confidence score, verdict, approval, step

**Second reading**:
An upload's thin pieces read again, and the new words kept only where a second model agrees (Phase 1 chapter 7, v1.303.0, service 0.11.0). On a long piece Qwen3-ASR sometimes stops writing while people are still speaking, and reads the same sound in full when it is given in shorter cuts. With the Panel's switch **Second reading** on (Transcription defaults; off as shipped) the transcription service looks, after a Run's first reading, for each **thin piece**: a piece of twenty seconds or more with fifteen seconds or more of sound above the Recording's own background and fewer words than seconds of that sound. It reads each again in three cuts, and where the cuts wrote ten words more it has Whisper read the piece once. Where Whisper has half or more of the cuts' words in the same order, the cuts' words take the place of the piece's first reading: a **recovered place**. Otherwise the first reading stands. Every word is still Qwen3-ASR's; Whisper writes nothing and only vouches. A Transcript with a recovered place shows the Audio not clear banner of **Doubtful words**, with its words as they are and no mark on any line, and Details has a row, **Second reading**: "2 places read again, 61 words added". The figures are fixed and not settings; the counts they were drawn from are in `docs/research/second-reading.md`. Never for a recording made in the app, which Whisper writes. From v1.320.0 (ADR 0035) never for a Run Cohere Transcribe wrote either; the Panel's switch is greyed while Recogniser for uploads holds Cohere Transcribe, and its value is kept. _Avoid_: re-transcription, second pass, re-run (a Run is not run again; pieces of it are read again), enhancement, clean-up (no sound is changed), verified (Whisper agreeing does not make the words right)
Until v1.128.0 the name meant something else, kept here because the database fields of that time still stand: the Speaker check reading its own proposals again before a person sees them (v1.105.0): each line it would move is read twice more by the AI assistant, blind (the line's label left out, the first reading's answer not given), with the lines around it, the Sketch, and what the voice step heard on the line word by word. A Speaker correction both readings give to the same Speaker is **backed** and listed as before. One they do not, a line of three words or fewer, and a long line the voice step gave firmly to its own Speaker are **set aside**: still pending, still the person's to accept or dismiss, shown under a fold with the reason, and left by Accept all. Nothing is dropped. The person's decisions among the backed and the set aside are the office's measure of the check, shown as counts on the Speakers page. Phase 5 chapter 3, amended in v1.105.0; chapter 4's second and third stages, in part.
Retired in v1.128.0: on the office's recordings it backed 1 proposal in 179 and overruled the voice step 18 times, hiding the check's whole output under a fold; the voice step's note is the one measure since, drawn on the Speaker cards. The fields that kept it stay empty.
_Avoid_: verification, validation, confidence score, veto, reject (a correction set aside is not rejected)

**Moment**:
A model's description of what the camera showed at one chosen time of a video Recording, made on request from a short clip around that time and the words spoken in it, or its answer to a question about the picture from a few close frames. It hangs on the Transcript, is shown beside the Transcript at its time, in Details and in the exports, and, labelled, is handed to Summary and Chat. Always a description and never the Transcript; the clip is never kept. Phase 4. Since v1.54.0 the feature is Vision and the pages say Description: a Moment is one description of the Picture record, and no clip is cut for it.
_Avoid_: frame, snapshot, scene, screenshot

**Finder**:
One of the two ways Cues are found: the engine reading the whole Transcript for the lines worth seeing, or ffmpeg scanning the picture for sharp changes and the sound for raised voices. Each has its own switch; neither runs by itself. Withdrawn in v1.51.0 with Find moments; the Picture record's scan of the picture and the sound (Phase 4 chapter 6) is what finds the spans now.
_Avoid_: detector, classifier

**Camera line**:
How a Moment is written where it is listed: marked Camera, with its time or its span, in what the AI assistant is told and in the exports' own What the camera showed section at the end. Never among the Transcript's rows (it was, in the viewer and interleaved in the exports, until v1.51.0), and never a Segment.

**Picture record**:
The descriptions that cover one video Recording end to end: the recording cut where the picture and the sound change, each span described once, spans that touch and never overlap, made when a summary is asked for as the foundation the summary is written from. Phase 4 chapter 6. Avoid: sweep, timeline of the picture, frame set, intervals (the clock is only the ceiling).

**Prepared**:
A video whose picture record is complete and whose Digest is current, which is what its summary and chat are written from. It happens by itself as the transcript lands, on first use when a summary or a chat question comes first, or on purpose from the case page; a person never presses anything on the recording page for it. The pages say Prepared, Preparing 12 of 60 with the time left, or Not prepared. Phase 4 chapter 7. Avoid: processed (that is transcription), described, enriched, indexed. On the pages, since Phase 4 chapter 5 (v1.54.0), a prepared video reads Enriched with vision; the field keeps the name.

**Vision**:
The picture step of a video, as every page names it since Phase 4 chapter 5: the scan for where the picture and sound change, the camera's stamp, the descriptions of each span, and the Digest, joined to the words for the Summary and the Chat. A person chooses it with the tick **Enrich with vision** on the upload page; the office chooses when it runs (as each transcript lands, overnight in a window, or only when an Admin allows it); a case page row reads Enriched with vision, Enriching now, Enriching tonight, Requested now, or Not yet enriched with vision. The verb is **enrich**. Words to avoid on pages: prepared, moments, VLM, describe the whole recording.

**Vision request**:
What a person with a case makes when they ask for its vision now rather than tonight: who asked, for which case or video, when, and an optional line of why, waiting until an Admin allows or declines it in the Panel. Anyone with the case may ask; only an Admin may start vision work by day. Words to avoid: urgent, priority, escalation.

**Digest**:
One text per Transcript, made by the AI assistant when a video is prepared: a time-ordered condensation of the words and the camera lines, each line marked said, seen or both, one time per line, exact quotes kept only where the words carry weight, that the Summary, the Chat and the Case Chat are written from. Made in windows of about ten minutes; a window whose part comes back cut off is split in two. Plumbing: nobody reads it but an Admin, under Details; Details says it exists and what it was made from, and it is remade part by part when the Transcript or the described Moments change. Its instructions are a template on the Templates page. Phase 4 chapters 6 and 7. Avoid: summary (that is what a person reads), notes, index, embedding.

**Camera stamp**:
The date, the clock time and the camera id a body-worn or fixed camera burns into its picture, read once per Recording as the playback copy lands (Phase 6; when the picture record is first made until then) from a first frame at two, thirty or sixty seconds in, checked against a frame a minute later with a third to settle a disagreement, a reading that cannot be confirmed kept as read once and never discarded, read again on request with Read the clock again (v1.101.0), kept on the Recording, shown in Details and on an export's processing record, and told to the AI assistant as the camera's clock so a time can be given as the time of day. Copied as printed, never reordered or guessed. Phase 4 chapter 6. Avoid: overlay, OSD, watermark, metadata (that is the file's).

**Camera rules**:
The fixed instructions Summary and Chat are given whenever Camera lines are handed to them: the two sources kept apart in every sentence, neither winning, a person named only from the words, nothing inferred from the picture, only the listed times looked at, and a camera fact told briefly. Not editable; the templates are. Phase 4.

**Prompt template**:
An admin-editable instruction text the AI assistant works from: the Ground rules, the Chat instructions, the Speaker-suggestion instructions, the Moment and Find moments instructions, the Case chat, Digest and Speaker check instructions, the Proposed events and Incident memo instructions (Phase 6 chapter 3), and every Summary template. Each carries a version.

**AI notice**:
The admin-set wording shown at the top of every Summary and Chat and printed on their exports, saying the text is AI-generated and unverified.

### People

**Admin**:
A user with admin status, held through the Admin group, the manual admin flag, or a Local admin account. An Admin can open any user's material; every such access is recorded in the audit log.

**Local admin**:
An Admin account kept inside the app, independent of the directory, so IT can sign in when the directory is down.

**Admin panel**:
The Admin-only part of the app: the settings pages, the status page, the Queue, the users list, the audit log viewer, and the Installation page. Setting changes collect in a tray and are applied together, each recorded in the audit log.
_Avoid_: dashboard, console, settings screen

**Sign-in group**:
The directory group whose members may sign in. Members of the Admin group may sign in too.

**Admin group**:
The directory group whose members are Admins. Membership adds admin status and its loss removes it; it never removes a manual flag.

**Bind account**:
The read-only directory account the app signs in with to read the Sign-in group and the Admin group. It holds no group memberships and needs no delegation; its password lives in a secrets file named by `.env`, never in the panel.
_Avoid_: service account (in the app's own text), LDAP user

**Directory check**:
The nightly comparison of app accounts against the directory, also run on demand, that deactivates leavers, re-derives group-held admin status, and refreshes each account's Email address.
_Avoid_: reconcile, sync

**Deactivated**:
An account the Directory check found gone, disabled, or outside both groups. It cannot sign in and is reactivated automatically when the directory admits it again.

**Blocked**:
An account an Admin has barred from signing in until an Admin lifts the block. The Directory check never lifts it.

**Email address**:
The mailbox a person's Notifications go to: the directory's `mail` value, read at each sign-in and refreshed by the Directory check. Nobody types one for a directory account; a Local admin's is typed when the account is made. A person without one gets no mail and misses nothing the app's pages show.
_Avoid_: directory address, sign-in address (those are the userPrincipalName, the sign-in identity, which is not a mailbox)

### Record keeping

**Audit log**:
The append-only record of who did what to which item and when, kept as metadata only and read by Admins only. It never holds Transcript text, Chat or Summary text, Vocabulary, search terms, Speaker names, or Clip titles and notes.
_Avoid_: activity log, history, access log, event log

**Snapshot label**:
The short human-readable description an audit row keeps of the item it is about (for a Recording, the original file name and the start of its hash), so the row stays readable after the item is gone.

**Affected user**:
The owner of the item an audit row is about, recorded whenever that person is not the one who acted; the field that answers whose material was opened, and by whom.

**Reason class**:
The fixed short category an audit row records when something is refused or fails (a sign-in, an upload, a Job), in place of free text.
_Avoid_: error message, reason text

**Integrity check**:
The check that the audit log is unbroken from its first row, run from the admin status page or by IT, reporting either unbroken or the first break.
_Avoid_: verify, checksum (implementation terms)

**Audit retention**:
The admin-set period after which audit rows are removed by a sweep that is itself recorded.

### Platform

**Platform project**:
Another project of the office that provisions and operates the server the app runs on: one rendered Compose project, one reverse-proxy ingress, the site file, a local release registry, and, where the office has one, the Shared engine. Gideon Transcribe is a separate stack beside it (ADR 0003).
_Avoid_: the server's own name (that is the box), the AI server (ambiguous)

**App data folder**:
The one folder on the server's data drive that holds everything the app stores: working files, the database, the WhisperX service's models and state, and, in Phase 2, Cases. Nothing the app stores goes anywhere else.
_Avoid_: the mount, scratch (that is one subfolder of it)

**Install home**:
The folder on the server's OS drive that holds the checked-out Release: code, compose files, the environment file, the secrets, and the certificate. Created empty by the server preparation and filled by the clone, so it holds nothing before the clone; nothing the app stores goes there.
_Avoid_: the clone (that is what fills it), /opt (that is where it lives by default, not what it is)

**Shared engine**:
A language-model engine run outside the app that the AI assistant reaches over the network; for example, the engine a platform project on the same box serves. Its address and model name are admin settings.

**Local engine**:
The language-model engine shipped with the app for an office that runs it on its own, with no Shared engine: the office's own model on a card of its server. Off by default; the AI assistant behaves the same against either. An installation uses its Local engine or a Shared engine, never both.
_Avoid_: temporary vLLM, bundled model (implementation terms), small model (true only until v1.269.0)

**Working room**:
What an engine has of its card beyond the model itself: the memory it keeps for the text of every request in flight. It is what limits how many people can use the AI assistant at once; a request that does not fit waits its turn. Said of the Local engine, whose working room the install works out from the card.
_Avoid_: cache, KV cache, context memory (implementation terms)

**Background work**:
What the AI assistant does with nobody waiting at a page for the next answer: the night's summaries, translation to English, comparisons, vision. Somebody waiting always goes ahead of it at the engine.
_Avoid_: batch jobs, low-priority work, offline work

**Piece**:
One optional part of an installation an office adds when it has what the part needs: Transcription (a card), the Fast lane, an Engine (Local or Shared), the Directory, Mail, the Backup. Each is on, off, not installed or not answering, shown as the mark on its own card of the Status page (from v1.277.0; until then on a Pieces card of its own), where the Engine's card is headed AI assistant and Mail's is headed Email. Each is added on the server with `./transcribe add <piece>`; the page runs nothing. An install without a card has every piece but Transcription: cases, incidents, notes, clips and documents work, and a recording uploaded waits for the card. From v1.83.0 (ADR 0015).
_Avoid_: module, component, add-on, profile (Compose's word for how a piece is switched on, never a page word), stage (the viewer's column)

**Self-signed certificate**:
The certificate `./transcribe install` can make for an office without its own certificate authority: a root the office trusts once on its workstations, and a certificate for the app's name signed by it, replaced later by the office's own without a reinstall. `./transcribe check` notes it and never fails on it.
_Avoid_: internal certificate, Caddy certificate, temporary certificate

**Backup**:
The app's nightly copy of everything it needs to come back after the server is lost: the database, the Cases' files, and the configuration, carried encrypted to a store off the box. Whole-app only: nothing is ever taken out of a Backup for one person, and a restore never brings a Workspace back.
_Avoid_: archive, dump (that is one part of it), export (that is a user's file)

**Snapshot**:
One night's Backup as kept in the store off the box. The app keeps a set number of nights and nothing older; a Case that is gone from the app lingers in Snapshots only that long.

**Backup target**:
The store off the box where Snapshots live, named in the environment file. Typically a shared folder of the app's own on an office file store, reached over SFTP as a dedicated ordinary account that signs in with a key and never a password; it holds only ciphertext.
_Avoid_: backup server, the NAS (that is the office's hardware, which holds other things too)

**Restore drill**:
The monthly, automatic proof that the newest Snapshot restores, run into a throwaway copy of the app beside the live one and torn down afterwards; its result is recorded in the audit log and shown on the status page.
_Avoid_: test restore, backup test

**Model scan**:
The nightly reading of every model file the app's services downloaded, without loading any of them: each file's checksum, and, for a file in a format that can carry code, what it would call as the model is loaded. Run by `./transcribe model-scan` in a container with no network and a read-only view of one model folder; the list it makes is kept in the app's database and compared from scan to scan. A file that is new, changed or gone, and a file that fails, are mailed to the Operator address, written to the audit log, and shown on the Status page's Model files card. It also runs after every model download the tool makes. It reports and stops nothing. A file **passes**, **fails**, or is **for a person to read**.
_Avoid_: virus scan, malware scan, model audit, integrity check (that is the audit log's), model check

**Operator address**:
The one IT mailbox, named in the environment file, that receives the app's own mail: backup, drill, and restore reports, the nightly lines about Cases whose owner has left, and the test message. Replies to every message the app sends go there. Never a person's Notification.
_Avoid_: admin email, alert address, IT address

**Report**:
A person's own account, sent from any page with Report a problem, of a problem they hit or an idea that would help, kept for the Admins with where they were (the page's path, the Release, the browser, the window's size, their name) when they ticked to include it. Listed on the Panel's Reports page with the marks New, Seen and Done, counted on the rail and the Status page, and mailed to the Operator address when mail is configured. Never a transcript's words, never a screenshot, never anything that leaves the building. Phase 8 chapter 3.
_Avoid_: bug, ticket, issue (GitHub's word for other offices' reports), feedback, complaint

**Usage**:
The Panel page of how much the office uses the app (v1.239.0, Phase 13 chapter 3), and the numbers behind it: one row a month, counted each night from the Jobs, the Recordings and the audit log and kept for the life of the install, so a swept Case or audit log does not change history. Counts only: hours and Recordings transcribed, the people and the Cases in a month, the wait, the parts of the app by how many people used each, the AI assistant's calls, the disk. Never a name of a Recording, a Case or a person, and nothing sent anywhere; **Copy the figures** puts plain words on the Admin's clipboard. A count never goes down.
_Avoid_: statistics, analytics, metrics, telemetry, tracking, activity report (a Report is a person's own account of a problem)

**Usage report**:
The Usage page's figures for the period chosen, as a Word document an Admin downloads with **Download a report** (Phase 13 chapter 16): every figure on the page and nothing else, made on the office's own server and sent nowhere. For **A month**, one finished month picked from the months counted, it is the office's monthly report, made by hand. Counts only, as Usage is, so it carries no marking of privilege and names no Recording, Case or person; a Service is a program and is named.
_Avoid_: activity report, statistics report, monthly mail (the app mails no report); "report" alone (a Report is a person's own account of a problem)

**Endpoint**:
A way in for other programs: an address on the app, at the office's own address, where a Service sends a short sound file with its key and is answered with the file's words as text (Phase 13 chapter 17, ADR 0034). There is one, the transcription Endpoint (`POST /v1/audio/transcriptions`), written on the Fast lane by Whisper `large-v3-turbo` or, where a Service asks for it, `large-v3`. Gideon Transcribe's own work always takes precedence: an Endpoint call waits last in line. The Panel's **Endpoints** page turns it on and off, sets the office's limits, lists the Services and shows every Endpoint call. Nothing a Service sends is kept: not the sound, and not the words. Off until an Admin turns it on, and offered only where the Fast lane is installed.
_Avoid_: API (the Product API is the app's own records as JSON), integration, webhook, dictation endpoint (a Dictation is a Recording a person makes on the Dictate page)

**Service**:
Another program in the office that an Admin has let call an Endpoint: a name, what it is for, a key of its own (shown once when made, and kept only in a form nobody can read back), the machines it may call from, and its own limits. Paused, given a new key or removed on the Endpoints page, at once, without touching any other. A Service is a program and never a person: it has no account, opens no page and reads nothing the app holds. In lower case, service stays the ordinary word for a running part of the app (the WhisperX service, the Pipeline service).
_Avoid_: client (to this office a client is a person), Consumer (the WhisperX service's own word for a holder of one of its tokens; a Service holds none), user, account, integration, caller

**Endpoint call**:
One sound file sent to an Endpoint and answered or refused; the Endpoints and Usage pages say "call". A line is kept for each for 90 days, the record of calls: when, which Service, from which machine, how long the sound was, how long the answer took and how it ended. The Usage counts keep the numbers for good. Never the sound, and never the words.
_Avoid_: request, job (a Job is the app's own work on a Recording), hit, transaction; "call" on a Case's pages, where it is a jail call or a call for service

**Document**:
A PDF kept in a Case as a police report, read page by page at upload (a scan read by OCR and marked so), split into numbered Paragraphs and drawn as page pictures; or, since Phase 12 chapter 5, a picture of the Map saved from the page (one page, no words, never compared), or, since v1.241.0, a **Timelapse** of it (a GIF, kept the same way). From v1.213.0 (Phase 12 chapter 11) a Document belongs to the Case alone and may say what it is **about** (an incident or a camera of the case, or nothing); until then it had a home, an Incident or a Recording, which decided which Comparison was possible and put it on that page's Report tab, now gone. Added on the Case's Documents tab (Add a document, or a PDF dropped on the shelf) and listed there with every Comparison made of it; cited by Gideon by page and paragraph; hit by Search; read against the case, an incident or a camera by the Comparison. Never in a Clip or a transcript export. Phase 8 chapter 4, Phase 12 chapter 11.
_Avoid_: attachment, exhibit, file (that is a Recording's), upload (that is the act), home, linked to (the old words for the about), re-link

**Paragraph**:
One numbered block of a Document's Page ("page 4, paragraph 2"), split by the gaps on the page: the unit the assistant cites, Search hits, and an Event rests on. Phase 8 chapter 4.
_Avoid_: chunk, passage, snippet

**Comparison**:
The assistant's reading of a Document against a record the person names (from v1.213.0, Phase 12 chapter 11: the whole Case, an Incident, or one camera, chosen at Compare on the Documents tab; a report keeps one Comparison per record, side by side under it on the shelf, and the incident page and the recording page keep only a Reports line on Details), one Finding per row, each citing the Paragraph and the moment and marked Agrees, Differs, Officer says so, Not found or Not in the report (until v1.253.0 the middle two were one mark, Not on camera, which a Comparison made before then keeps until its Compare again); against an incident it reads the incident record and the Chronology, against a camera that Recording's Transcript and Digest; each replaced only by its own Compare again, stale when the cameras or the Chronology change; read on the Comparison page. Against the whole Case (v1.170.0, Phase 10 chapter 4): one row that reads the Document against every Recording with a Transcript in turn, a child reading each, their Findings merged by day and time on the case's clock, each naming its Recording, stale when a Recording lands since; a person dismisses or notes a Finding and makes one a Note on the recording at the moment with Make it a note (v1.168.0, Phase 10 chapter 4; until then an Event with the source "From the report"), resting on the Paragraph. From v1.249.0 (Phase 13 chapter 4) the whole Case is read by Claim: the Claims are read off the Document once, each Recording in scope is asked about that list and answers shows it, says otherwise or not there, a Claim a Recording spoke against is read once more with every Recording's lines together (a reading that holds another moment or another person is set aside), and the Comparison is one row per Claim, marked Differs where a standing reading says otherwise, else Agrees where one shows it, else Officer says so where an officer tells it, else Not found; where the report writes its day and the Case has Recordings on other days, those are left out and the page says so. Before it is shown, each Agrees and Differs Finding is checked against the record's lines at the moments it cites, twice, and moved to Officer says so or Not found where both readings say so, a difference that rests on a small thing alone (a colour, a size, a make, a count by eye, the wording) becoming Agrees that says what it is apart on (the check, v1.104.0; until v1.253.0 such a difference was dropped). From v1.253.0 (Phase 13 chapter 8) the marks say what was found: a Claim that an officer said something is shown by the officer's own words; a Recording that holds the thing under another word shows the Claim and the row prints both wordings; a conclusion in the report's words (that a substance was narcotics, that a person resisted) is left out of what the Recordings are asked and kept on the row; and a Claim nothing was found for is searched for again by its words before it is marked Not found, with Search for it for the person. From v1.254.0 (Phase 13 chapter 9) a Claim's mark is the app's until a person has Decided it, the person's from then on with the app's kept beside it, and Compare again carries what people Decided and the readings they found onto the Claims it reads afresh. Phase 8 chapter 4, built in v1.73.0.
_Avoid_: analysis, audit, reconciliation, contradiction report

**Comparison page**:
The page a Comparison is read on (v1.213.0, Phase 12 chapter 11), under the case bar with the Documents tab lit: the report against its record in the title, with against ▾ to this report's other Comparisons and the records not yet compared; the state line; Compare again, To Word and Open the document; the Findings in the wide column with the marks as filters and the order By time, By recording or By page; the report's page beside them following the pressed Finding with its Paragraph lit; the moment playing in the Preview window. Against the whole Case, from v1.254.0 (Phase 13 chapter 9): a Claim's mark is a press that opens why it has the mark, what would change it and the person's decision; each square of a Claim's strip is a press that plays that Recording's moment or, empty, searches that Recording alone; the report's page carries a bar in its margin a Claim, pale while the mark is the app's and solid once Decided; and a line says how many Claims are Decided. Reached from the shelf's Open, from the incident's or the recording's Details, and from the old `?tab=documents&compare=` address.
_Avoid_: comparison layer (the shape it replaced), results page, report view

**Claim**:
One thing a Document says was done, said, seen, found or happened, that a Recording could hold, read off a Paragraph by the assistant as one short sentence in the report's own terms (v1.249.0, Phase 13 chapter 4). A whole-Case Comparison reads the Claims off the Document once and asks every Recording about the same list, so a Claim is one row however many Recordings there are: the row says which Recordings show it, which say otherwise, which readings were set aside and how many Recordings were not there, and opens in place to each Recording's moment with the record's lines beside it. A person dismisses or notes a Claim, sets a reading aside or puts one back, and makes a reading a Note. A heading, a form field, a charge and what the officer concluded are not Claims. From v1.253.0 (Phase 13 chapter 8) a Claim also carries what the Recordings are asked when its words hold a conclusion no Recording can show (the ask, with the conclusion kept beside it), whether it is what an officer said (the officer's own voice then shows it), and up to eight words to search for it by; a Claim nothing was found for remembers the words it was searched for by and what came of it. From v1.254.0 (Phase 13 chapter 9) a Claim says why it has its mark and what would change it, carries a person's decision when it has been Decided, and keeps the app's own mark beside the person's.
_Avoid_: allegation, assertion, statement (a Statement is what a person said), fact, point, item

**Officer says so**:
A Comparison's mark (v1.253.0, Phase 13 chapter 8) for a Claim or Finding that the record holds only in an officer's words: an officer tells it on a Recording, and neither the picture nor a civilian's words show it. The row quotes the say-so. It is not Agrees (the rule of v1.90.1: an officer asserting a thing on camera does not show the thing) and it is not Not found. A Claim that an officer said something is the exception: the officer's own voice saying it is the thing itself, and that is Agrees. One of the two marks that took the place of Not on camera.
_Avoid_: not on camera, uncorroborated, hearsay, unverified, officer only

**Not found**:
A Comparison's mark (v1.253.0, Phase 13 chapter 8) for a Claim or Finding that nothing said or seen was found for on the record that was read. It says what the app found, never that the thing did not happen or is on no Recording: a whole-Case Comparison searches for such a Claim again by its words before saying so, prints the words it searched for, and offers Search for it. One of the two marks that took the place of Not on camera.
_Avoid_: not on camera, absent, missing, false, unsupported, no evidence

**Search for it**:
The button on a Not found Claim of a whole-Case Comparison (v1.253.0, Phase 13 chapter 8), and what it does: the case's Search, over the Recordings the Comparison read, for the Claim's words, which the person presses on and off and adds to. It finds words and near spellings, said or seen, never meaning; nothing is asked of the assistant, nothing is kept and nothing is logged. On a hit, This shows it or This says otherwise makes it a reading of the Claim in the person's name (found by them), which the Claim's mark follows, which Take it off removes, and which Compare again carries onto the same Claim (from v1.254.0, Phase 13 chapter 9; until then it was lost). A press on an empty square of a Claim's strip runs the same Search on that one Recording. Searched again is the same Search run by the app when the Comparison is made, its hits read by the assistant. Not a Look for run, which is the incident page's and reads each camera.
_Avoid_: look for it (that is the incident page's run), find, query, semantic search, re-check

**Decided**:
What a Claim of a whole-Case Comparison is once a person has given their own judgement of its mark (v1.254.0, Phase 13 chapter 9), and the **decision** is that judgement: I agree keeps the app's mark in the person's name, Decide otherwise gives the Claim another of the marks with a few words of the person's own. One decision a Claim, the last person's, with their name and the day; anyone who can open the Case's Document can make, change or undo it. Where a person decided otherwise the decision is the Claim's mark on the page, in the counts, on the Documents tab and in Comparison to Word, and the app's own mark is kept and shown beside it. Compare again carries a decision onto the same Claim (told by its Paragraph and its words, never by the assistant), keeps it without asking where the Claim came back in nearly the same words (most of its longer words, and no negation, number or name changed), asks with Look again and Still right where the Claim came back in other words or the app's mark has moved, and lists a decision whose Claim was not read this time for a person to read and drop; none is dropped silently. The app proposes and a person decides: a decision is never the app's, and never a legal conclusion.
_Avoid_: reviewed (a Recording's, Phase 9 chapter 3), verified, confirmed, approved, verdict, ruling, override, sign-off

**About (a document's)**:
What a Document says it is about, when it says anything (v1.213.0): an incident or a camera of the Case, chosen when it is added or from About… on the shelf, shown as a pill on its row. It steers what Gideon reads the document beside and which record is offered first at Compare, and decides nothing else; a document about nothing is read by the case's Gideon alone. Written in lower case on the pages ("about Harbour car park"), never as the Chronology's About.
_Avoid_: home, linked to, the report for (the words of v1.71.0 to v1.212.0), tag, category

**What the case holds**:
The three states a Case is in by what it holds, read from its recordings and path files and never set (v1.214.0, Phase 12 chapter 12): **audio only** (no recording has a picture: Recordings, Search, Proposed events from v1.259.0, Notes, Clips, Speakers, Details, and no Add path files), **video** (at least one has: every tab the office's switches allow but Map, and Add path files in the head), and **unlocked** (at least one recording has a Path read from a Path file: the Map tab and the whole map feature set, the desk's small map and near tools among them). The Panel's switches stay the masters; the state only narrows further. A hidden tab's address answers with the Recordings tab and a notice. `cases.holds(case)` is the one helper.
_Avoid_: unlock level, feature flag (that is a Panel switch), mode, tier, case type (that is a Recording's type)

**Release**:
A tagged version of the app published on GitHub with its notes, the only thing an installer ever installs or upgrades to. The notes always say whether the models or the database change.
_Avoid_: version (that is the number), build, deploy

**Upgrade**:
Moving an installed app from one Release to a newer one with the helper script: a database dump and a copy of the configuration first, then the new Release's code and images, then the database changes. Never touches the office's settings, secrets, or certificate.
_Avoid_: update, deploy, sync

**Maintenance window**:
A span of time, with a start and an end in the office's time, that an Admin schedules, or starts at once, on the Admin panel's Maintenance page so the app can be upgraded or tested. While one is open only Admins use the app and everyone else is shown the Maintenance page. It ends nobody's Login session and discards no Workspace, the idle clock of a person it holds stands still for its length, and work already in the Queue carries on. It opens and closes at its times without anyone pressing anything; an Admin may change it, cancel it before it opens, or end it early. Several may be scheduled, one on each day pressed in the page's calendar, and no two overlap. Phase 13 chapters 6 and 7.
_Avoid_: downtime, outage, maintenance mode, lockout, window on its own (there are others: the Engine window, the passage window, GIDEON's quiet window)

**Maintenance page**:
The page a person who is not an Admin is shown at every address while a Maintenance window is open: that the site is under maintenance, when it will be back, and the Admin's message. A person who was signed in stays signed in behind it and is returned to where they were when the window closes.
_Avoid_: holding page, splash, lockout page, banner

**Maintenance warning**:
The one line across every page, and on the sign-in page, that says a Maintenance window is coming, shown from a set number of hours before it opens. A person may hide it until the last hour, when it returns and stays.
_Avoid_: banner, alert (that is mail to the Operator address), notice (that is wording printed on exports), announcement (the box ledger's word for a message between the two operators)

**Stand-in page**:
The plain fixed page the app's own Caddy serves while the app itself does not answer, as in the last minute of an Upgrade: it says the site is being worked on and tries again by itself. It knows nothing of a Maintenance window and shows no time.
_Avoid_: error page, maintenance page (that is the app's own, with the window's end), splash

**Roll back**:
Returning an upgraded app to the Release it ran before, restoring the pre-upgrade dump when the database changes cannot be reversed.

# Gideon Transcribe, Phase 13 specification

Home as the person's desk. Where sign-in lands says what is the person's to do, what cases they can open, and what their colleagues did lately in the cases they share; nothing on it is amber, and nothing on it is only a door.

## About this document

This is the build specification for Phase 13 of Gideon Transcribe. On 2026-11-06 the maintainer asked: "Home page redesign, less confusing, no needs you information. How can we add information relevant to collaboration, or not." Three directions were drawn the same day in `docs/spec/mockups/phase-13-home-redesign.html` (today's faults, what the app knows about colleagues, A your desk, B your desk and the team, C the cases as cards, eight choices) and the maintainer chose B.

It builds on Phase 8 chapter 13 (One home and the rail), Phase 9 chapter 3 (the Team, Assigned to and Reviewed), Phase 8 chapter 2 (Notes), Phase 2 (Sharing) and Phase 3 (Send to). Read it with `CONTEXT.md` (Home, Rail, Your work, Your team lately).

Nothing in this document is office-specific. One column on the person's account (when they last pressed Seen), no setting, no service.

## Contents

1. Home as the desk
2. The recording page, redrawn
3. Usage
4. The Comparison against the whole case, one row per claim
5. Comparison to Word, down the page with stills
6. Maintenance windows
7. Maintenance: Start now, and a calendar to press
8. The Comparison's marks say what was found
9. Marks you can press, and a person's decision
10. Scrubbing through an Incident's cameras, and Sync by hand
11. The Compilation: several Clips joined into one file
12. The Clips tab, refined: the cameras' picture, Play these, Start and end, the Rail's page and the Preservation copy
13. The Clips tab, refined: how far along, Sets, and the title card
14. The Multiview: several videos side by side, built where it plays
15. The Incident page: lining a camera up under its picture, and the tray
16. The Usage report, and a month by itself
17. Endpoints: other programs send sound and get its words back

## 1. Home as the desk (v1.215.0)

### Principles

1. **Home is the person's, not the case's.** The one thing on Home that is about the person comes first: what is assigned to them and not yet reviewed. A case's state (an incident to sync, events to check, proposals waiting, a memo gone stale, a clip that failed, the retention warning) lives on the case's own page, in its Dashboard line, and on the Cases page; Home carries none of it. Needs you and the amber heading go.
2. **A case row says what it holds and who touched it, not where it stands.** The name, one muted line, when it was last used, Open. No pills, no incident lines.
3. **The team section states only what the app records.** Who reviewed what, who wrote a note, who shared a case with you, who added recordings, who asked Gideon what, who sent you a dictation: each is a row the app already keeps, and each line opens where the thing is. Nothing is sent, nothing is counted into a figure, nothing can be written there. There is no message, no mention and no presence in the app, and none is added.
4. **Less to read.** The sentence under each section's heading goes; the rail's line says what Home is for. The keep-or-lose line stays, in small type at the foot of This session.

### Words

Added to `CONTEXT.md` with this chapter: **Your work**, **Your team, lately**; the Home and Rail entries amended. The pages never say feed, activity stream, timeline (that is the viewer's), notifications, inbox or dashboard.

### Home, in order

- **The greeting** names the person: "Good evening, Pat", by their shown name, since the page names colleagues below.
- **The notices**, as before: transcription not installed, the service down, the storage warning, a quota notice.
- **Ready to download**, as before, without the sentence under its heading.
- **Your work.** One row per case in which something is assigned to the person and not reviewed: the case's name, "4 of 6 left for you" (the person's assigned count in that case), **Next: <the oldest, by when it was added>** as the primary button, which opens that recording's page, and **All N** to the Recordings tab filtered to Mine, not reviewed. Drawn only when something is left; a person with nothing assigned sees no section. The Running now pills stay the first line of This session.
- **Cases** beside **This session** from 1600 wide, as before. Cases: every case the person can open, by last activity, each a row: the name (a link), a muted line ("8 recordings · 6 incidents · shared with Pat and Sam"; on a case shared with the person, "shared with you by Sam"; a share not yet opened wears a small **new**), the last activity's date, Open; New case and All cases on the heading. The incidents' lines and every pill go. Whom the case was last used by is not shown: the app keeps the time of the last activity and not the person, and this chapter adds no column for it.
- **Your team, lately**, under Cases: what colleagues did in the cases the person shares, newest first, twenty lines at most, from the last thirty days. Six kinds and no others: **reviewed** ("Pat Okonkwo reviewed 3 recordings in Pike calls"), **noted** ("left 2 notes"), **added** ("added 2 recordings to Harbour Street stop"), **shared** ("Sam Reyes shared Marsh Lane interview with you"), **asked Gideon** ("asked Gideon about Pike calls: 'When was the phone handed over?'", the question cut at eighty characters), and **sent a dictation** ("sent you a dictation, Walk-through, 3 Nov"). Reviewed, noted and added by one person in one case on one day fold into one line ("reviewed 3 recordings and left 2 notes in Pike calls"). Each line carries the person's initials, their name, the case's name as a link, and when ("today, 14:10", "yesterday, 09:32", "4 Nov"). The person's own acts are never listed. Nothing is drawn when there is nothing: an office of one never sees the section.
- **Seen** on the section's heading folds it to its heading, and it stays folded until something newer than the press happens; the press is kept on the person's account (`team_seen_on`), the one thing this chapter stores. The heading, folded, reads "Your team, lately · nothing new since you looked".
- **This session**: Running now as its first line, the recordings not in a case, the keep-or-lose line in small type at the foot; **Clips** as before. **From v1.258.0**, with nothing in it, the section reads "Nothing here this session. Files put through Bulk transcription are listed here until you sign out or put them in a case." with **Bulk transcription** as its one action, where it offered Upload files and a sentence pointing at Bulk transcription under it.

### The rail

The Home item's line becomes "Your work, your cases, your team" (its title the same); the count of batches ready stays on the item.

**From v1.258.0 (the drawing `docs/spec/mockups/phase-13-way-back-upload-my-recordings.html`, figure 2): no Upload files outside a case.** The rail's first action is drawn only inside a Case, where it reads **Add recordings**, the Case page's own words, and opens the Upload page with that Case chosen, as it did; outside a Case there is none, since the transcripts of some files are Bulk transcription's errand and files for a matter are added from its Case. Record now is as it was, and is the primary action when it stands alone. The My recordings item's line becomes "Yours, and in no case", since the page's first part is kept past sign-out. With it: My recordings, with nothing uploaded, offers Bulk transcription; Bulk transcription's settings sentence ends "To keep them in a case, open the case and press Add recordings."; a finished Batch's page offers **Add more to this case** for a Batch in a Case and **Bulk transcription** otherwise, where it offered Upload more. The Upload page with no Case stays at its address and works as before; nothing in the app points at it. Known and accepted: a recording type can no longer be given to a file that goes into no Case, since Bulk transcription has no type picker.

### What is not

No mail, no digest, no count of unread, no mark on a line, no reply. Nothing an Admin's audited look would show: the section reads only the cases the person is on. An Admin who owns no case and is on none sees nothing in it. The retention warning leaves Home and stays on the Cases page, the case page and the nightly digest.

### What changes from earlier phases

- Phase 8 chapter 13, Home: the order and the sections above supersede the chapter's; Needs you, Recent cases' pills and the incident lines are gone; Ready to download, This session and Clips stand. The rail's line for Home changes.
- Phase 9 chapter 3: "6 of 80 left for you" moves from a pill on the case's row to the Your work section; the Dashboard line on the case page keeps its pills.
- Phase 7 chapter 3, the Dashboard line: drawn on the case page only, no longer on Home's rows.
- `CONTEXT.md`: Home and Rail amended; Your work and Your team, lately added.

### Audit rows

None added. Pressing Seen writes nothing to the audit log.

### Settings

None.

### Left to the build

- The thirty-day window and the cap of twenty lines.
- The words of each kind of line, and how a person with no shown name is named.

## 2. The recording page, redrawn (release 1, v1.221.0)

On 2026-11-09 the maintainer asked for the recording page to be redesigned
for how it is used, with intuitive navigation between the case's
recordings, a Map tab showing the officer's position moving against the
lines being said, and an end to the Resume pop-out covering a line. Nine
figures were drawn the same day in
`docs/spec/mockups/phase-13-recording-page.html`; the maintainer took
Direction A (the desk of Phase 1 chapter 8, tidied) with Direction C's
three columns from 2200 wide, and figure 9's four shapes of the Map tab.
This chapter amends Phase 1 chapter 8 where the two differ.

### Principles

- The words are the work. On a laptop (1366 by 647) the first line of the
  transcript stood at 600 px of 647; everything above the words has to
  earn its height.
- The shape stays. The stage beside the work area was chosen on the review
  of 2026-09-12 and the reviewers know it; the redrawing gives it its
  height back and spends the ultrawide's width, it does not replace it.
- Nothing covers a line. State that must be seen (following paused) lives
  in a bar that is always in view, never floating over the words.
- The page shows what the recording holds. A Map tab, a picture, a path
  file: each appears when the recording has it and is not mentioned when
  it cannot.

### Words

**Recording walker**: the control in the head that moves between the
case's recordings (previous, next, and the place, "6 of 8", opening the
case's list). **Follow state**: "Following" or "Paused while you read" at
the tab bar's end. The pages say "the case's recordings", never siblings.

### Release 1: the head and the height (v1.221.0)

- **The recording walker** stands at the head's left in a case, where the
  back arrow stood: ‹ and › go to the previous and the next recording of
  the case that has a transcript, in the case's list order (newest first,
  as the Recordings tab lists them); at either end the arrow is greyed
  with why. The place ("6 of 8", counting every recording) opens the
  case's list: each recording's title, kind, length and state (not ready,
  in the queue, no transcript), the recording in hand marked and scrolled
  into view, and Download all transcripts at the foot. The keys `<` and
  `>` walk too, and the shortcuts overlay lists them. Outside a case the
  head is as it was. The list of the case's recordings that stood under
  the video since Phase 8 chapter 1 is gone; the walker is its place.
- **One head line** from 1280 wide: the walker, the title cut to one line
  with its full name as its tooltip and the rename pencil shown on hover
  or focus, the pills, then the search and the actions. Under 1280 the
  head keeps its two lines (v1.108.0).
- **The marking strip** under the timeline is hidden at rest and its
  sentence is the timeline's tooltip; while a range is marked the strip
  shows as before (the range, Preview, Save clip, clear).
- **The speakers fold** to one row from the start on a window under 900
  tall, a remembered choice winning either way: the chips in one line that
  fades at its end, the count, the tools. The "Click a name" hint shows
  only from an information mark in the tools (and unfolds the cast to show
  itself); Got it hides it; nothing is remembered and nothing shows by
  itself. Suggest names shows when the cast is unfolded, as before.
- **The follow state** sits at the tab bar's right end: "Following" with
  pause while the words follow the sound, "Paused while you read" with
  Resume (F) once the reader scrolls or presses pause. The pill that
  floated at the top of the transcript is gone. The Follow tick on the
  transport is unchanged.

### Release 2: the hand-off (v1.222.0)

- **The same moment on the next camera.** ‹ and ›, and the keys `<` and
  `>`, keep the moment when this recording and the neighbour are both
  placed on the case's clock (ADR 0027): the neighbour opens at the same
  time of day (`?t=` as citations use it), and the arrow's tooltip says
  "at the same moment". Off the clock on either side, or when the moment
  falls before the neighbour starts or after it ends, the neighbour opens
  from the start. The page works it out when the arrow is pressed, from
  the playhead, as All cameras does.
- **The next assigned to you** at the foot of the walker's list: the
  reader's next assigned recording of the case not yet reviewed, oldest
  after this one first (Phase 9 chapter 3's rule), with Open; absent when
  there is none.

### Amended by v1.225.0: the map in the stage

On 2026-11-09, with the four releases live, the maintainer found the Map
tab's layout unnatural, wanted the whole transcript tracking with the
dots (not a seven-line list), and wanted other recordings on the map only
when chosen. Three directions were drawn in
`docs/spec/mockups/recording-map-desk.html` and Direction A taken:

- **The map stands in the stage,** under the picture and the transport,
  following the player as release 3 had it; the Transcript keeps its whole
  column, untouched, and its lines are the dots: a line pressed moves the
  marker and the filled pip, a pip pressed scrolls the transcript to its
  line and plays from it. The Map tab, its panel, the Said here list and
  the map-beside-the-words of release 4 are gone.
- **A switch in the transport,** Picture · Map · Both, Both to start where
  there is a map, remembered in the browser; popping the picture out leaves
  the stage to the map. The shape marks (around, file waiting) stand with
  the switch; the waiting file's card and the around notice above the map.
- **One slim bar on the map's top edge:** a two-way choice, **This camera**
  (alone, as the map starts) or **All cameras** of the day with the others
  grey, remembered for the case apart from the case Map tab's own ticks
  (v1.225.1; v1.225.0 had a menu of the other cameras with a tick each,
  which dropped off the bottom of a laptop's stage); **Centre** brings
  this camera back to the middle and follows it again; then the trails,
  the events and More (Fit all, Tidy names, Save a picture). On a camera
  with no file of its own (the around shape) the map starts on All cameras.
- **The Now line** stands on the map's foot with the moment and the time
  of day.
- The map is not drawn under 1280 wide, where the stage is not a column.
  Release 3's four shapes, its pips and its shape watcher are unchanged.

### Release 3: the Map tab (v1.223.0, as first built)

- **The map, following the player.** The case's map script (Phase 12
  chapter 1) draws into a host on the recording page in a recording mode
  beside its incident mode: the page's player is the clock
  (`window.RecordingClock`, seconds of the day on the case's clock), this
  camera is selected and lit from the start, the other cameras of the day
  are drawn where they were at the moment, and the map keeps this camera in
  view until the person moves it; **This camera** brings it back. A press
  on another camera's marker opens that recording at the same moment where
  both are on the clock and the moment falls inside it, else from its
  start. The transport is the incident pane's (count, Show, the events'
  ticks, Fit all, Tidy names, Save a picture) without Larger map; the tab
  never opens in a window of its own, since it follows this page's player.
- **The lines said.** Every line of the transcript with a fix is a pip on
  this camera's path where it was said, the line being spoken filled; hover
  shows the time, the speaker and the words, a press plays from there. A
  line said where the camera had no fix, or outside the file, has no pip.
  The timeline under the head gains a tick at each line's start on every
  recording with a transcript.
- **Said here.** Beside the map, the line being spoken in the middle with
  three before and three after, each a press to play from; a dashed ring
  where this camera had no fix at the time, filled for the line being
  spoken; "whole transcript" returns to the Transcript tab. Under the map
  the Now caption: the moment, the time of day, the speaker and the words.
  Under 1100 wide the list is not drawn.
- **Four shapes, by what the recording holds** (figure 9), decided on the
  server from the picture, the clock placement and the case's files:
  - a recording without a picture (a jail call, a phone line, an interview
    room) never has the tab, and nothing says why;
  - a camera with no file of its own that is not on the case's clock, or
    on a day no other camera has fixes, has no tab; the Details tab's
    "Camera's file" row says "none yet" (and "not on the case's clock"
    where that is so) and offers the case's Map tab, where files are added;
  - a camera with no file of its own, on the clock, on a day other cameras
    have fixes, has the tab marked **around**: the others drawn, this
    camera with no marker and no pips, the Said here list by time alone,
    and one line above the map saying its own place is not known;
  - a camera whose file waits on the case (flagged against it when it came,
    or named like its video) has the tab marked **file waiting**, opening
    on the waiting file's card (its name, kind, readings and why it was not
    paired) with Add anyway and Remove, the case Map tab's own two acts;
    done, the page loads itself again at the same moment and tab.
- **The page notices.** Every recording of a case with a picture asks
  `recording/<id>/map-shape` (the shape alone, no position) every thirty
  seconds while its tab is in view; when the answer differs from the page,
  it says so and loads itself again at the same moment and tab. The
  decision of 2026-11-09, left to the build: the page reloads rather than
  redrawing in place, since the map's libraries and the case's JSON are
  not on a page that had no tab.

### Release 4: the three columns (v1.224.0)

- **From 2200 wide, in a case,** the page takes three columns under the
  head and the timeline: the case's recordings in a **case column** of
  their own at the left (300 px: the case and its count, Download all,
  every recording with its kind, length or state, the one in hand marked,
  the next assigned to the reader at the foot), the work area in the
  middle with the words at their reading measure, and the stage at the
  right with its grip on its left edge (dragging left makes the picture
  wider). A press on a column row keeps the moment as the walker's arrows
  do. The walker stays in the head, since it also walks by key. Under 2200
  nothing changes: the column is not drawn and the walker's list is the
  case's list.
- **The Map tab beside the Transcript.** From 2200 wide, pressing Map
  keeps the Transcript panel in view and opens the map panel beside it,
  half and half, as the incident page's two panels do; pressing Transcript
  closes the map panel. Crossing 2200 with the map open joins or parts the
  two. Under 2200 the Map tab replaces the Transcript as before.
- **A sound recording** (no picture) in a case keeps its transport under
  the head and gains the case column alone: two columns, the words beside
  the case's recordings.
- **Left to the build, decided (2026-11-09):** figure 4 drew the map a
  second time, small, under the picture in the stage. One map is drawn, in
  the work area beside the words, and the stage keeps the picture, the
  transport and the Now line: the same map script draws into one host, and
  a second small map would have said less than the words-and-map pair.

### What is not

No new page, no new endpoint and no new setting in release 1. The walker
does not reorder the case; the case's order is the Recordings tab's. The
Map tab draws no guess at a camera's position.

### Audit rows

None added.

### Settings

None.

### Left to the build

- The fold's threshold (900 tall) and the walker list's width (34rem).
- The "around" map's distance words and the Said here list's length.

Sources: the maintainer's asks of 2026-11-09; the drawing
`docs/spec/mockups/phase-13-recording-page.html`; Phase 1 chapter 8 (the
Desk layout); Phase 8 chapter 1 (the case's recordings under the video);
Phase 12 chapters 1, 4 and 5 (the map, where a line was said, the map pane
on the incident page).

## 3. Usage (v1.239.0)

On 2026-11-13 the maintainer asked what would make the app better, chose two of six ideas ("let's do 5 and 6"), and after a drawing of each (local pages, as the mock-ups of this period are) said "They stand, build". This is the first: a page in the Panel that says how much the office uses the app, so the server can be justified and another office can be told what to expect. The second, a practice case, was drawn and scripted and then cancelled at the maintainer's word the same day; nothing of it was built.

### Principles

- **Counts only.** Never a Recording's name, a Case's name, a word that was said, a question that was asked, or who did anything. The page names no person and no Unit.
- **History that does not shrink.** The audit log is kept a set number of months and a Case that reaches its Retention policy takes its Recordings with it, so a figure counted from what the server still holds would fall as it was swept. The app keeps one row of numbers a month, for the life of the install.
- **Nothing leaves the building.** The page sends nothing anywhere. Its one button puts plain words on the Admin's clipboard.

### What is kept

- One row a month (the month's first day in the office's time, and a set of numbers). Each night at half past three, with the other nightly work, the month being lived in and the month before it are counted again from the Jobs, the Recordings and the audit log, and the numbers are joined to the row's: **a count never goes down** (the higher of the stored figure and the fresh one stands, so a Case swept between two counts changes nothing), a level (the disk held, the disk free, the accounts) is the newest and is set only by the month being lived in, and a typical figure is the one worked out from more.
- The first count is made at the upgrade (migration 0110), or on the first night where that did not finish: every month the server still holds anything of, up to thirty-six, counted once. A month that had already ended at the first count could only be counted from what was still held that day; the page tells those months apart (a lighter bar and one sentence).
- **What a month's numbers are.** The Recordings transcribed (each once, however often it was run; the speakers pass is not a transcription) and their hours, by Recording type and by spoken language, and the hours marked for translation. The waits from a file's arrival to its Transcript being ready (v1.239.1: from the Recording's own making, since a Job is made only once the file has been prepared; a Process again and a Live recording are timed from the Job's making, the first's file having arrived long before and the second's while it was still being recorded): how many, the typical (the median) and the longest. The people who did anything the audit log records; the Cases worked on (a Case named on a row, or holding a Recording named on one) and the Cases opened. The people who used each part of the app. The AI assistant's calls by kind, how many failed and why, and the typical time of a chat answer; the kinds are what people asked for (chat questions, Summaries, Speaker checks, Proposed events runs, Incident memos, Comparisons, Translations, Speaker suggestions) and, apart, Vision's own work on a video (a call for every span described, every part of a Digest and every camera clock read), which the page says in one sentence under the bars and never draws as a bar (v1.239.1). The uploads accepted and refused, and the transcriptions that failed. The levels: what the Recordings hold on disk, the drive's size and free room, and the accounts not deactivated or blocked.
- **The parts of the app.** Notes, Corrections, Naming speakers, Chat, Clips, Exports, Incidents, Comparison, Sharing, Dictation and Live recording are read from the audit rows a person's use already writes. A search in a Case, the Map and Bulk transcription write no audit row (the audit log records the thing that happened, never the page that showed it), so for those three the app keeps a mark: the month, the part and the person, one row however often. A mark is deleted once the month after its own has ended, when its month's count is final: what stays is the number and never who. The page says these three are counted from the first count's day.

### The page

- **Usage**, in the Panel's rail after Queue, for Admins alone. Opening it writes no audit row, as no Panel page does: it holds counts and is no reading of anybody's work.
- Three periods: **This month**, **Last 12 months** (the default) and **Since the install**. Five figures across the top: the hours transcribed, the Recordings, the people, the Cases worked on, and the typical wait with the longest. Under them: twelve months of hours as bars (always the last twelve, the month so far outlined); what was transcribed by Recording type (the six largest, the rest folded) with the spoken languages and the share translated; the parts of the app by people; the AI assistant; the disk (held, free, how fast it grows over the last three month-to-month steps, and the months of room that leaves above the free-space floor, amber under six); and what went wrong.
- **People are counted a month at a time**, because the app keeps no record of who and so cannot tell the same person in two months from two people. Over a period longer than a month the people and the Cases are a typical month's (the median of the months that have ended), and the parts are the last whole month's, named on the page; until a whole month has been counted as it was lived, they are the month so far.
- **Copy the figures** puts the period's figures on the clipboard as a few lines of plain words, which the page also shows folded; where the browser gives no clipboard the words open to be selected by hand.
- Before anything has been counted the page says the first count is made tonight.

### Where this differs from the drawing

- The short period is the month so far and not a rolling thirty days, which a tally by the month cannot give.
- The drawing said opening the page would write an audit row. It does not: no Panel page does, and this one shows nobody's work.
- The drawing's line for the server's graphics cards is left out of the copied words; the Release is given.

### Amendments applied

- **2026-12-07, v1.258.0 (Upload files leaves Home).** Chapter 1's Home and rail are amended at the maintainer's word: "We no longer need the upload files option on the homepage as users will either bulk transcribe from the bulk transcribe page or add them directly from a case." Drawn first as `docs/spec/mockups/phase-13-way-back-upload-my-recordings.html` (figure 2) and built at "They stand, build": the button kept inside a Case as Add recordings, gone outside one. The loss of a recording type outside a Case was put to the maintainer with the drawing. No table, setting or audit row.
- **2026-11-13, v1.239.1.** Two figures the first count got wrong, found by the read-only check on the office's server the day v1.239.0 went on and fixed at the maintainer's word ("Yes, fix both"). The AI assistant's pane counted Vision's own work under Other, thousands of calls where people had asked for tens, so every bar of what people asked for was a sliver: those kinds are named, counted apart and said in a sentence, and Speaker suggestions, which a person asks for, gains a bar. And the typical wait began at the Job's making, which is after the file has arrived and been prepared, so it read as seconds: it begins at the file's arrival, and the tile says "from a file's arrival to ready". Migration 0111 counts the stored months again once for these two sets of figures, replacing a month's only where the server still holds as much as was counted, so a month the audit log no longer reaches keeps what it has.

### Carried

- A split by Unit, where an office lists Units, only if asked for; a Unit of fewer than five people folded into the rest. A figure by person is ruled out.

### Left to the build

- The six Recording types shown before the fold, the four languages named, the thirty-six months a first count reaches, and the six months under which the disk's room turns amber.

Sources: the maintainer's ask and choice of 2026-11-13; the drawing `.claude/tools/preview/usage-figures.html` (local); Phase 1's audit log and Panel chapters; Phase 2's Retention policy.

## 4. The Comparison against the whole case, one row per claim (v1.249.0)

On 2026-11-30 the maintainer said of a comparison they were testing that it was "finding a lot of trivial examples and because there are so many recordings it's crossing the comparison against recordings that aren't relevant to the actual document". With their leave the test comparison was read on the office's server, counts only and nothing written: a six-page report against 27 recordings of one afternoon gave 194 findings, of which 166 were Not on camera, and those 166 were 21 different claims said over and over, once for each recording that was pointed somewhere else and worded afresh each time. Of its 21 Differs, about 14 rested on a recording that showed another moment or another person. The cause was the shape of the run and not the wording: since v1.170.0 (Phase 10 chapter 4) the whole case was read one recording at a time, each as though it were the only recording the report could be about, and what came back was stacked. A drawing was made the same day (a local page: today, the joined page, a claim opened, the three readings, the days, five choices) and the maintainer answered "It stands, build it", the five choices as drawn.

This chapter changes the Comparison against the whole Case and nothing else. A Comparison against an Incident or against one camera reads one record and is as it was.

### Principles

- **A claim is read once and is one row.** The report's claims are read off it once and kept; every recording is asked about the same list. The same sentence is never worded three ways, and a claim is one row however many recordings the case holds.
- **A recording that was not there adds nothing.** Most recordings hold a small part of what happened. A recording that does not hold a claim's moment says so by adding no row; Not on camera is said once, of the claim, and only when no recording shows it.
- **Another moment is not a difference.** A recording that shows a later scene, or another person, does not speak against a claim. Each recording is told so when it is asked, and a claim some recording spoke against is read once more with every recording's lines together before the difference stands.
- **Nothing is hidden.** A reading that was set aside stays under its claim with the reason, and a person can put it back. A person can set a reading aside too.
- **General questions only.** The readings ask what any report and any recording can be asked: does it show this, does it say otherwise, is it the same moment and the same person. No word from any case is in the wording, and none is added to tune it.

### Words

- **Claim** is new: one thing the Document says was done, said, seen, found or happened, that a Recording could hold. Comparison and Comparison page are amended. The glossary has all three.
- A recording **shows** a claim, **says otherwise**, or was **not there**. A reading is **set aside** when it holds another moment or another person, or was set aside by a person.

### The three readings

1. **The claims, once.** The report is read alone, in windows of pages (one window when the whole fits), and its claims are listed, each with the page and the paragraph it stands on, in the report's own order. A claim on no paragraph of the report is dropped, and a claim said twice of one paragraph is kept once. The same reading gives the day or days on which the report says the events happened. At most 120 claims are kept from one report; the state line says when a report gave more. A run whose claims cannot be read fails with the engine's bad-output reason and asks no recording anything.
2. **Each recording, asked about the list.** One reading a recording, as before: the recording's lines and its Digest beside the numbered claims and the paragraphs they come from. The office's Comparison template still says what agrees and what differs; the answer has a format of its own: an entry for each claim the recording shows or says otherwise on, with the moment, what it rests on, what it turns on and why, and no entry for a claim it does not hold. (Asked for an entry for every claim, the engine wrote out its reasoning in place of an answer and ran past the answer cap: the first trial's finding, below.) The app keeps a row for a claim the recording shows (Agrees), says otherwise on (Differs), or holds only in an officer's words (Not on camera, with the say-so quoted, as since v1.90.1); it keeps nothing for a claim the recording does not hold. A difference that turns only on a colour, a size, a make, a count or the wording is dropped and counted, as before, and so is a row without a time the recording has. (Amended by chapter 8, v1.253.0: such a difference is the same thing on the recording, so the row agrees and says what it is apart on; and an officer's own words show a claim that an officer said something.) The check against the record's own lines (v1.104.0) then runs on the recording's Agrees and Differs rows as it does for every comparison; a row the check finds the record lacks is no row at all, since the recording was not there. Each row kept carries the record's lines within fifteen seconds of its moment, twelve at most.
3. **A claim spoken against, read together.** For each claim that some recording says otherwise on, one short reading is given the claim, its paragraph, and every recording's row on it with that recording's lines, and answers for each row whether it holds the very moment and the person or thing the claim describes, and whether its lines show the thing, say otherwise or lack it. Each such claim is read twice. Where both readings say a Differs row holds another moment or another person, or that its lines lack the thing, the app sets the row aside with that reason; where the two readings differ the row stands and is counted. A reading that fails changes nothing.

Then the join. A claim is **Differs** where a standing reading says otherwise, whatever else shows it (both sides are in the row); else **Agrees** where a standing reading shows it; else **Not on camera** (amended by chapter 8, v1.253.0: that last mark is two, Officer says so and Not found, and a claim nothing was found for is searched for again before Not found is said). Not in the report is not a mark of a whole-case comparison: there is no chronology of a whole case to read the report against.

### Which recordings are read

- Every recording of the case that has a Transcript, as before, unless the run is narrowed.
- **Narrowed by the report.** Where the report writes its day, and the case has recordings on that day by the case's clock and recordings on other days, the run reads the recordings of the report's day or days and those with no day on the clock (nothing says they are another day's), and leaves the others out.
- **Narrowed by a person.** The page lists the case's days with how many recordings each holds; a person ticks the days to read and presses Compare again with these. Every day ticked reads everything, whatever the report writes.
- The page says which: "Read on 12 of 41 recordings: those of 6 November 2026, the day the report writes; 29 from other days left out", with **Change**. A recording of a day that was left out is not one that "landed since".

### The page

- **By claim** is the order a whole-case comparison opens in: one row per claim in the report's own order. The mark; the page and paragraph (a press turns the page beside, as before); the claim; a strip of squares, one for each recording read in the case's order (shows it, says otherwise, set aside, not there; an officer's say-so alone draws as not there, and the words say it); the words ("2 recordings say otherwise, none shows it, 2 set aside, 8 were not there"); and the one reading most worth playing, its moment a press that plays in the Preview. The best reading is one that rests on the picture or a civilian's words before one that rests on an officer's, then the earliest.
- **A claim opened** (a press on the claim, or Every recording on this claim) shows, in place: the paragraph's words (a press opens the passage window); then the readings in groups, Says otherwise, Shows it, An officer says so, Set aside, each reading with its moment, its recording, why, and the record's lines either side of the moment; then the recordings that were not there, by name. On a reading: **Make it a note** (the note is on that recording at that moment, as before), **Open the recording here**, and **Set aside**, or for one set aside the reason and **It is the same moment: put it back**. On the claim: **Note on the claim**, **Dismiss the claim** (it leaves the counts and stays, struck through), **Fold**.
- **By day and time** and **By recording** list the readings one a row, each naming its claim and its claim's mark. The claims with no moment on any recording are counted under the list and found By claim.
- The marks filter as before and count claims. The state line says what was done: the pages, the claims read, the recordings asked, the claims read again and the readings set aside, when it was written, and any answer cut short or unreadable.
- The Documents tab's shelf counts claims for such a comparison ("9 claims: 4 agree, 2 differ, 3 not on camera"). **Comparison to Word** is one row per claim: the mark, the paragraph, the claim, the recordings in words, each reading with its recording, moment and why (a reading set aside marked so with its reason), and the note. (Amended by chapter 5, v1.250.0: the document reads down the page, with stills, and is no longer a table.)
- A comparison made before v1.249.0 is drawn and exported as it was until its Compare again.

### Where this differs from the drawing

- The drawing said "cameras" throughout; the page says **recordings**, since a case's recordings may be calls and interviews. The mark keeps its name, Not on camera.
- The drawing's days menu had the recordings with no day on the clock unticked. They are read when the report narrows the run: an unrelated recording now adds nothing but its reading time, and leaving out a recording nobody has dated could lose a difference.
- **Set aside** on a standing reading was not drawn. It is the other half of putting a reading back, and it takes the place of Dismiss on a finding, which a person had before.
- The claims no recording shows carry no Make it a note: there is no recording and no moment to put it on. A reading in an officer's words has both, and carries it.

### Audit rows

- "AI assistant call" (feature compare_report) gains a detail, `reading`: claims, recording or together. The first and the last carry no size, so the time expectation still reads its pace from the recordings' readings alone.
- "Comparison run" for the whole case gains `by_claim`, `claims`, `left_out` and `set_aside`. Counts only, as before.

### Settings

None. The Comparison answer cap and the Comparison time limit apply to each of the readings.

### Left to the build

- The most claims kept from a report (120), the most one call asks a recording about when the whole list does not fit beside its record (30), the lines kept beside a row (twelve, within fifteen seconds), the times a claim is read together (twice), and the most recordings' rows one such reading is given (twelve, and every row that says otherwise whatever their number).
- Database: four columns on the comparison (migration 0117): whether it was read by claim, the claims, which recordings were read, and what the last reading did.

### Tried before the Release

By the rule of the Comparison since v1.103.1, the readings were run from the engine's worker on two reports of the office's server on 2026-11-30, as unsaved rows: no comparison and no audit row was written, and only counts are kept here.

- **The report that began this**, six pages against 27 recordings of one afternoon: 10 claims (3 Agrees, 2 Differs, 5 Not on camera) resting on 34 readings, in 2.6 minutes and 50 calls. The same report the old way: 194 findings (7, 21, 166) in 11 minutes. The nine differences on one claim from recordings that showed people near a vehicle afterwards did not come back. Of the two Differs, one is an officer's words against the report and one is weak (a thing seen that does not deny the claim); the last reading left both standing.
- **A second report**, seven pages against 13 recordings: 18 claims (2 Agrees, 3 Differs, 13 Not on camera) resting on 31 readings, in 2.2 minutes and 32 calls; the old shape would have listed at least 234 rows. All four readings that say otherwise are a person's or an officer's own words against the report. Its recordings were of one day and two had none, so nothing was narrowed.
- **What the first run changed.** Asked for an entry for every claim, the engine answered one recording with 19,000 characters of reasoning and no JSON, cut at the cap. The question now asks for the claims a recording holds and nothing for the rest, and the first reading's rule became one claim for one event (what a thing looked like or had attached stays in its one claim): the second report went from 43 claims to 18.
- **What was not seen.** No reading was set aside by the last reading on either report (six claims read again, none moved), so its setting aside is proven by the tests and not yet by a real run. Neither case spanned days with a dated report on one of them, so the narrowing is proven by the tests alone.

### Carried

- The fixed list of claims could serve a Comparison against an Incident or one camera, which would then open By claim too. Not built.
- The last reading acts on rows that say otherwise. A recording said to show a claim while holding another moment is left as it is.
- A difference that rests on a thing merely seen, which does not deny the claim, can still stand (the weak one above). A person sets it aside; the wording was not tuned on one example.

Sources: the maintainer's ask and "It stands, build it" of 2026-11-30; the counts read on the office's server that day (no words kept); the drawing `.claude/tools/preview/comparison-by-claim.html` (local); Phase 8 chapter 4 (the Comparison), Phase 10 chapter 4 (the whole case), Phase 12 chapter 11 (the Comparison page); the check of v1.104.0.

## 5. Comparison to Word, down the page with stills (v1.250.0)

On 2026-12-01, the day after chapter 4 went to the server, the maintainer said: "the comparison to word doesn't look that great as a table, how else can we make this document more useful?" A rough draft was shown, then at "show me a mockup of it" a real Word file made on the fictional practice case with the app's own page head and foot, its pages as pictures. They asked: "we have included screenshots of videos where applicable on other document exports, could we find a way do that here?" A second mock-up carried a still beside each moment, cut as the notes export and the Timeline report cut theirs, and the maintainer answered "Build it".

The table of v1.249.0 had six columns on an upright page, three of them long (the report's paragraph, the claim, the moments), so every row was a tall stack of narrow cells and the claims that matter looked like the ones that do not.

This chapter changes Comparison to Word for a Comparison against the whole Case read by claim, and nothing else. A Comparison against an Incident or one camera, and one made before v1.249.0, exports its table as before.

### Principles

- **What matters first.** The document opens with what to look at; the claims a recording says otherwise on come before the ones the recordings agree on, and those before the ones on no recording. The housekeeping is last.
- **Enough to find the moment with the file alone.** Every reading names its recording, the clock time where the recording has one, and how far into the recording it is.
- **A still is a pointer, not proof.** It is one frame at the moment the reading named. The document says so, and the words and the record's lines stand without it.
- **The words matter more than the picture.** A still that cannot be cut, or that Word will not take, leaves its reading without one, and the document still prints.

### The document

1. **The head.** The office's head and "Comparison: <the report's title>", then the facts: the Case, the Report with its pages, the Recordings (the scope's own words: "Read on 4 of 5 recordings: those of 6 November 2025, the day the report writes; 1 from other days left out"), the Claims with their counts, Written, Exported and by whom.
2. **In short.** One sentence of counts ("9 claims were read off the report: 2 differ, 4 agree, 3 are on no recording."), a second where a person dismissed any ("1 claim a person dismissed is left out and named at the end."), then **To look at first**: each claim that differs with its number, the row's own words ("2 recordings say otherwise") and "Play <recording>, <moment>", the reading the page shows as most worth playing, or the first standing reading that says otherwise when that one was set aside.
3. **Where the recordings say otherwise.** Each claim that differs, numbered: the claim; "The report, page 1, paragraph 3" and the paragraph's words in quotation marks; then **The recordings**, each standing reading in turn (those that say otherwise, then those that show it, then an officer's say-so): the recording and the moment in bold, what it rests on (from the picture, from what a person says, an officer's words), why, and the record's lines either side of the moment, each with its clock and who, beside a rule. With a still, the still is at the left and the words at the right, kept on one page. Under the readings: the readings set aside in one small line, each with its reason (another moment, another person, nothing there says otherwise, or by a person); a person's note on a reading; and the person's note on the claim.
4. **Where the recordings agree.** Each such claim, numbered on from the last: the claim with its page and paragraph beside it, a line for each reading that shows it (the recording and the moment in bold, then why), one still at the left where a reading has one, an officer's say-so and the readings set aside in small lines, and the note.
5. **On no recording.** One sentence ("The report says these; no recording that was read shows them or says otherwise."), then each such claim on a line with its page and paragraph; an officer's say-so under its claim in the officer's words, and the note.
6. **How this was read.** The recordings read, by name; the scope's words; the claims read again and the readings set aside; the stills and how many readings went without one for the limit; the claims a person dismissed, by name with page and paragraph, or "none"; then the notice of chapter 4's export, with one sentence more when the document carries a still: "A still is one frame of the recording at the moment named and may not hold the whole of an act."

A moment is written "<recording>, 6 Nov 2025 20:28:34 (3:24 in)" where the recording has a place on the case's clock, and "<recording>, 0:20 in" where it has none. A part with no claim is left out with its heading. A dismissed claim is in no part and in no count; it is named in the last part. The claims are numbered in the order printed.

### The stills

- A Still (the glossary's word) is cut from the recording's playback copy at the reading's moment, 360 pixels high, on request and never kept, as the notes export and the Timeline report cut theirs.
- **Which readings.** In the order the limit is spent: each standing reading that says otherwise or shows a claim that differs, claim by claim; then, for each claim the recordings agree on, the first reading that shows it. Never a reading set aside, never an officer's say-so alone, never a claim on no recording, and never a recording without a picture (a call, an interview's sound).
- Beside a reading that says otherwise the still is 2.3 inches wide; beside a claim that agrees, 1.6. There is no caption: the bold line beside it names the recording and the moment.
- Past the office's limit the rest print without one, and the last part says how many. A recording removed from the case since the comparison was written has no still.

### Where this differs from the mock-up

- The facts keep a **Claims** row with the counts, as the export had; the mock-up left it to In short.
- An officer's say-so on a claim the recordings agree on is printed under it; the mock-up's practice case had none there, and the first draft of the build dropped it.
- A reading set aside by a person says "by a person"; the page's own phrase for it is "set aside here", which reads oddly on paper.
- The notice gains the sentence on what a still is, and the last part gains the Stills line.

### Audit rows

Unchanged: "comparison exported", as before. Cutting a still writes nothing.

### Settings

Two, on the Documents page under the comparison's own:

| Setting | Default | What it does | When a change applies |
| --- | --- | --- | --- |
| Stills in Comparison to Word | On; greyed while Compare with the report is Off | A still beside each reading that says otherwise and one beside each claim the recordings agree on. Off prints the words alone. | The next Comparison to Word. |
| Most stills in Comparison to Word | 60 (0 to 300); greyed while the one above is Off | Past this many readings the rest print without one, and the document says how many. | The next Comparison to Word. |

### Left to the build

- The still's height (360 pixels, as the notes export's) and its two widths; four stills cut at a time; the colours of the rules under the parts' headings.
- A module of its own, `core/comparison_word.py`; `comparison.word` hands a whole-case Comparison read by claim to it. No migration.

### Carried

- The time the document takes on the office's server with many stills was not measured before the Release; on the practice case seven stills were cut in a little over a second. The limit is the guard.
- A Comparison against an Incident or one camera keeps its table. The same shape would suit it once it reads by claim (chapter 4's first carried line).
- The foot of every export's page prints the first twelve characters of the label it is given, which for this document is the report's title cut short. It is the shared page stamp's doing and is as it was.

Sources: the maintainer's words of 2026-12-01 quoted above; the rough draft `.claude/tools/preview/comparison-to-word-draft.md` and the two mock-ups made by `.claude/tools/trials/word_memo_mock.py` and `word_memo_mock_pictures.py` (local, on the fictional practice case); chapter 4; Phase 9 chapter 4 (the notes export's stills) and Phase 8 chapter 14 (the Timeline report's).

## 6. Maintenance windows (v1.251.0)

On 2026-12-01 the maintainer asked: "admins will need to be able to schedule maintenance to perform updates and test at certain times. I want the admin to be able to schedule this from the admin panel, when users attempt to log in during the maintenance window, they should be presented with a page that details the site is under maintenance." Nine questions were put with a recommendation each and agreed in one word ("Yes, draw it"); the pages were drawn in `docs/spec/mockups/phase-13-maintenance-window.html` with two further picks, and the maintainer said "Yes, build it" to the drawing with picks 1b and 2a.

### Principles

- **Nobody is signed out, and nothing is deleted.** A Workspace is discarded when its Login session ends (Phase 1). A window that ended sessions to keep people out would delete their work. So a person is held at a page with their session as it was, and comes back to it.
- **The window keeps its word.** It opens and closes at the times the office was told, without anyone pressing anything. A forgotten window cannot keep the office out past its end; an Admin who needs longer moves the end, and everyone is told the new hour.
- **Work already started is not stopped.** The fixed rule that the Queue has no Pause (Phase 1) stands. What a window stops is new work by people who are not Admins.
- **An Admin is never kept out.** Every Admin, a Local admin included, signs in and uses the whole app while a window is open, because that is what the window is for.

### Words

`CONTEXT.md` gains **Maintenance window**, **Maintenance page**, **Maintenance warning** and **Stand-in page**. "Window" on its own is avoided: the app has others.

### The window

- A start, an end, and an optional message of up to 200 characters, the Admin's own words to the office. Times are typed and shown in the office's time zone, as set at install, on the 24-hour clock.
- It is **open** from its start until its end, or until an Admin presses End now. It is **coming** before its start. Several may be scheduled; no two overlap.
- **The guards**, each refused beside the form in one sentence: the end is after the start; the start is not in the past (a start within the last five minutes is taken as now, and the window opens at once); the end is not in the past; it runs for 24 hours at most; it overlaps no other window that is open or coming; the message is no longer than 200 characters.
- **Change** moves a coming window's start and end and rewords it. A window that is open keeps its start: its end and its message can change, and Change the end on the open window's card is the same act. **Cancel** withdraws a window that has not opened. **End now** closes one that is open; the end it was given is kept, so the record says both.

### Who is held

- While a window is open, every address of the app answers anyone who is not an Admin with the **Maintenance page**, sent with the status 503 and a Retry-After. A page's script is answered with a small JSON body in its place (`maintenance: true`, the hour the site is back, the day, the message), and Caddy's question before it serves a recording or the street map is answered with the bare status.
- **What still answers:** the health check; the upload sidecar's hook, which belongs to no person; the office logo, which the page draws; the sign-in and sign-out addresses; and `/maintenance/state`, which says whether a window is open, whether it holds whoever asks, the hour the site is back and the message, and nothing else.
- **A person who was signed in** stays signed in. Their Login session is not ended and their idle clock is not moved by anything they ask for while held. **The idle clock stands still for the window:** the time a window was open is not counted as idleness for anyone but an Admin, worked out when the clock is read and never stored, because the worker that would keep a tally is itself stopped during an Upgrade. A person held for three hours of a nine-hour absence has been idle for six. An Admin is never held, so an Admin's clock runs on.
- **A page left open when the window starts** is covered where it stands by the Maintenance page's words. Nothing under the cover is stopped, so an upload under way carries on; the browser is not sent elsewhere. A Live recording under way is not covered until it has ended, and the Record page's own requests are answered until then, because only the person at the page can stop it and it cannot be made again. When the window closes the page is loaded again, or, where an upload is still running on it, the cover is only lifted.
- **Work in flight:** a Job running or queued carries on, and so does a Summary, a Comparison or any other writing the Queue holds. An upload whose Batch was begun before the window finishes, each file of it. Nobody who is not an Admin can begin a Batch, a Live recording or anything else, since every address that would begin one is held.

### Sign-in during a window

- The sign-in address shows the Maintenance page, with one link, **Admin sign-in**, to the ordinary form (`/sign-in?admin=1`). The form says a window is open, until when, and that only Admins can sign in. The form has to be reachable because the app cannot tell an Admin from anyone else until the password is checked.
- A sign-in whose password is right and whose person is not an Admin is **turned away**: the Maintenance page, no Login session, and one audit row. Who is an Admin is the directory's answer at that sign-in (the Admin group), the flag an Admin set by hand, or a Local admin account. The question is asked before any account is made or changed, so a person's first sign-in that is turned away makes no account. A wrong password, a blocked account and the throttle read as they always do.

### The Maintenance page

The sign-in page's own card: the office's logo and name, **The site is under maintenance**, **Back at 21:00 today, Saturday 5 December**, and the Admin's message under "From IT" when there is one. Then one of three closings: to a person who is signed in, that they are still signed in, that their work is kept and that the page takes them back, with Sign out; to a sign-in just turned away, that only Admins can sign in until then; to anyone else, the Admin sign-in link. The page asks once a minute whether the site is back, follows a moved end, and returns the person by itself. For a signed-in person it is drawn without the rail, the idle warning and the guide: every place in the rail leads back to it.

### The Maintenance warning

- One line across every page a signed-in person opens, and the same words on the sign-in page, from a set number of hours before the start: the setting **Maintenance warning**, 1 to 168 hours, default 24, on the Sign-in and directory page.
- The line names the day and the hours, and says the site is closed for that time, that work in the Queue carries on, and to finish uploading first. **Hide** puts it away, remembered in that browser against that window and its start, so a window that is moved is told again. In the **last hour** the line returns, says the minutes left and that nobody will be signed out, and cannot be hidden. The Admin's message is not in the line, which is kept to one row at laptop width.
- **No mail.** A Notification is mail about a person's own Cases, Shares and Batches; a message to the whole office is a different thing, and mail may not be configured. Carried.

### What an Admin sees

- **While a window is open**, one line across every page: that a Maintenance window is open, until when, and that only Admins can use the site, with a link to the Maintenance page. In its last ten minutes the line turns to the warning colour and says when it closes and to move the end if more time is needed.
- **The Admin panel's Maintenance page**, under Server after Installation. At the top, while a window is open: the window, its message, how many people are signed in and held, how many sign-ins it has turned away, the Jobs running and queued (the upgrade command waits for running work) with a link to the Queue, Change the end, and End now. Then the form; the windows to come, each with who scheduled it, Change and Cancel; and the last ten that are over or were cancelled, each with how it ended. Cancel and End now ask first.
- Every act on the page applies at once, **outside the settings tray**, as the Users page's do: a window is an event and not a setting.

### The Stand-in page

In the last minute of an Upgrade the app's container is replaced and nothing in the app can answer; a browser was shown a bare error. The app's own Caddy now answers a browser asking for a page with one fixed file that says the site is being worked on and asks again every thirty seconds. It is served only when the app does not answer at all (502, 503 and 504 from the proxy), to a request for a page and never to a script, an upload or a recording, and it keeps the error's status. It carries no logo, no office name and no time, because Caddy can ask the app nothing while the app is down; it shows whether or not a window is open. An answer the app itself gives passes through whatever its status, so the app's own Maintenance page is never replaced by it. For the second in which Caddy itself restarts, nothing can be shown, as before.

### What it changes in the chapters in force

- Phase 1's sign-in chapter gains one refusal: a sign-in turned away by a Maintenance window, reason `maintenance`. Its idle timeout is unchanged in every respect but one: time inside a Maintenance window is not counted for a person the window held.
- Phase 1's Admin panel chapter gains a page in the rail's Server group. Its rule that an Admin panel page writes no audit row when it is opened holds for this one.
- Phase 8 chapter 7 (the pages that fail well): a script may now be answered 503 with `maintenance: true`, beside the 401 it already knows.
- The upgrade command is unchanged. It needs no window, and it still refuses to begin while a Job is running.

### Audit rows

Category admin, each with the Admin, the window's id and its span as words: **Maintenance window scheduled** (start, end, message); **Maintenance window changed** (what it was and what it is now, for the span and the message); **Maintenance window cancelled**; **Maintenance window ended early** (the end it had been given). Category sign-in: **sign-in failed** with the reason `maintenance` for each sign-in turned away, with the name that was typed. No row is written for a page a held person asks for, which would bury the log, nor for a window opening or closing by the clock, which the scheduled row already says.

### Settings

One: **Maintenance warning** (hours, 1 to 168, default 24), in `ADMIN-SETTINGS-CATALOGUE.md` under Sign-in and directory.

### Where this differs from the drawing

- The Admin's line during a window also shows before one, to an Admin, as the warning with a link to the Maintenance page beside Hide.
- The open window's card says "Nobody else is signed in" and "No Job is running or queued" where the drawing only showed the busy case.
- The Past list says who cancelled or ended a window by their username.
- The Maintenance page's link back for a held person whose request had sent a form goes to Home when the site returns, and for a sign-in turned away to the sign-in page, so no form is sent twice.

### Carried

- A mail to the office when a window is scheduled, if an office asks for it.
- Named accounts that are not Admins let in during a window, for testing as a User. The maintainer did not ask for it.
- Holding the Queue at a window's start, which would change the fixed rule. Not asked for.
- One window shown by both this app and GIDEON on the shared server. Each project tells its own people today, and the two operators tell each other a working day ahead, as the box ledger's section 8 has it.

### Left to the build

- The five minutes within which a start just gone is taken as now; the last hour of the warning and the last ten minutes of the Admin's line; the ten windows the Past list shows; the minute between a held page's questions and the thirty seconds of the Stand-in page's; the five minutes of idleness under which the idle clock does not ask whether a window fell inside it (the timeout is an hour at the least).
- Where the hidden warning is remembered: the browser's own storage, so it is per browser and not per person.
- How often the app asks its database whether a window is open: once for each request, the answer shared by the holding, the line and the page; a window that is saved is seen by the next request.

Sources: the maintainer's words of 2026-12-01 quoted above and their two answers; the drawing `docs/spec/mockups/phase-13-maintenance-window.html`; Phase 1's sign-in, Workspace, Queue and Admin panel chapters; Phase 8 chapter 7; `docs/box-ledger.md` sections 7 and 8.

Amendments: chapter 7 (v1.252.0) redrew the Admin panel's Maintenance page. The start and the end are pressed in a calendar and scrolled to, where they were typed as a day and a time each; several days pressed make a window on each; a window can be started at once; and Change the end became Add time and End at a set time.

## 7. Maintenance: Start now, and a calendar to press (v1.252.0)

On 2026-12-01, having tried v1.251.0 on the server, the maintainer said: "Looks good but I want it to be as easy as possible, with an option turn maintenance on immediately. For the date and time chooser I want convenient and easy ways to pick the dates/times". A first drawing offered rows of buttons for a week of days and six common hours; the maintainer answered: "come on now, make this better, I want to easily scroll through minutes and hours and I want a clickable calendar view so I can select as much days as I want." The second drawing, `docs/spec/mockups/phase-13-maintenance-quick.html`, works where the first stood still: its calendar is pressed and its times are scrolled. The maintainer said "Yes, build it", with a window on each day pressed (pick 5a) and a length always (pick 3a).

This chapter redraws the Admin panel's Maintenance page and nothing else. Who is held, the Maintenance page, the Maintenance warning, sign-in during a window, the idle clock and the Stand-in page are as chapter 6 has them.

### Principles

- **Pressed and scrolled, not typed.** Scheduling asked for a day and a time typed twice into fields the browser draws its own way. A day is now pressed in a calendar and a time is scrolled to; the message is the only thing typed, and it is optional.
- **The page says what will happen before the button is pressed.** One sentence under the choices names the days, the hours and the length, and a choice the guards would refuse is said there first, with the button waiting.
- **A window started at once still keeps its word.** It has an end, as every window has, so the Maintenance page can tell the office the hour the site is back and a forgotten window closes by itself. There is no "until I end it" (pick 3a).
- **The page works as it stands.** The days are tick boxes and the times are lists, sent as an ordinary form. The page's script adds the ease: the columns that scroll, the sentence, the question before Start now. The server decides everything again when the form arrives.

### Start maintenance now

- The first card on the page, in place of the open window's card, which is drawn there while a window is open.
- **Starts:** Now, In 5 minutes, or In 15 minutes. **For:** 30 minutes, 1 hour (lit to begin with), 2 hours, 4 hours, or Until a set time, which shows an hour column and a minute column and means the next time the office's clock reads so. An optional message.
- It makes an ordinary Maintenance window whose start is this minute (or five or fifteen minutes on), under every guard of chapter 6. It is refused while a window is open, and when it would run into a window already scheduled.
- **The question before it starts.** A window started at once is the one kind that gives no warning, so the page asks first: the hour it closes, and how many people who are not Admins are signed in, that they see the Maintenance page at once, stay signed in and keep their work, that an upload or a Live recording under way finishes, and that anything half typed and not yet saved may be lost when their page comes back. Three answers: **Not yet**, **Give them 5 minutes**, **Start now**. Give them 5 minutes starts the window five minutes on instead. When nobody else is signed in, or the start is already five or fifteen minutes on, the question is shorter and has two answers.
- **In 5 or 15 minutes** is how a window at short notice still warns: everyone signed in sees the Maintenance warning's last-hour line at once, counting the minutes down, which cannot be hidden.

### Schedule for later

- **A calendar.** Twelve months from this one, two shown at a time with a button to each side. Every day is a button: press it to take it, press again to leave it. Any number of days may be taken, and Shift with a press takes every day between it and the last one pressed. Clear the days empties it. A day that is over cannot be pressed; today is ringed; a day on which a window already stands carries a dot, with its hours when the pointer rests on it. Weeks begin on Sunday.
- **Two times,** Starts at and Ends at, each an hour column and a minute column that are scrolled: the mouse wheel moves one number, a number pressed is taken, and the arrow keys, Page Up, Page Down, Home and End work when a column has the focus. The hours are the 24; the minutes go in fives. They read 18:00 and 20:00 until moved.
- **The length** may be pressed in place of scrolling the end: 30 minutes, 1, 2, 3, 4 or 8 hours. Moving the start keeps the length and moves the end with it; moving the end changes the length.
- **An end that is not after the start on the clock is the next morning's.** 22:00 to 02:30 runs past midnight, and the sentence says so. An end the same as the start is refused.
- **Several days make a window on each** (pick 5a), at the same hours, with the same message. Each is an ordinary window with its own Maintenance warning, its own row in the Scheduled list, where it is changed or cancelled without the others, and its own audit row. **All of them are made or none:** a day the guards refuse stops the lot, and the refusal names the day. One press makes a hundred at the most.
- **The sentence.** For one day: the day, the hours, the length, and when people begin to be warned. For several: how many windows, the days (three or more in a row said as a run, "Mon 21 to Thu 24 December"), the hours and the length. When the choices would be refused it says which, in the warning colour, and the button waits: no day pressed, the end the same as the start, a start already gone, or a clash with a window that stands, named by its day and hours.
- **Change** on a scheduled row opens that one window in the same calendar and times. The calendar then takes one day, since a window that is changed stays one window, and a minute that is not a five is kept in its column.

### While a window is open

- **Add time:** 15 minutes, 30 minutes or 1 hour, each one press that moves the end later at once. **End at a set time** opens an hour column and a minute column; the end becomes the next time the office's clock reads so. Both are chapter 6's change of an open window's end, with its guards and its audit row, and the Maintenance page follows the new hour within a minute as before. They take the place of chapter 6's Change the end, which asked for a day and a time typed.
- End now is unchanged, and still asks first.

### Guards and audit rows

Chapter 6's guards hold for every window however it is made. Added: Start now's three starts and its lengths are the only ones taken; Add time's three lengths are the only ones taken; at least one day is pressed and at most a hundred; a window that is changed is given one day. A window started from the first card writes chapter 6's **Maintenance window scheduled** row with one more detail, how it was started (at once, or in so many minutes). Add time and End at a set time write **Maintenance window changed**. No new event and no new reason.

### What it changes in the chapters in force

- Chapter 6's "The window": the start and the end are no longer typed as a day and a time each. Its "What an Admin sees": the form is this chapter's two cards, and Change the end is Add time and End at a set time.
- The app's dialog may carry a third button between the safe choice and the action, for a gentler way to do the same thing. Every other question the app asks is as it was.

### Where this differs from the drawing

- The columns of Until a set time and End at a set time are three numbers tall where Schedule for later's are five, since they sit in a row of buttons.
- Start now's button reads "Start in 5 minutes" when that is chosen, and its sentence then says that people see the minutes counting down.
- When Start now would run into a window already scheduled, its sentence says so and the button waits; the first drawing greyed the lengths one by one.
- For one day the sentence names the day and hour the warning starts, where the drawing said "24 hours before".
- When changing a window the calendar takes one day and Clear the days is not drawn.
- A refusal of Start now that arrives when a window has meanwhile opened is said on the open window's card, since the first card is not drawn then.

### Carried

- One unbroken window across several days (pick 5b). It would lift the rule that a window runs for 24 hours at most; the maintainer chose a window on each day.
- "Until I end it" on Start now (pick 3b).
- A window that repeats by rule (every Saturday until told otherwise). The calendar's several days do the work for now.

### Left to the build

- The starts and lengths Start now offers; the lengths Add time and Schedule for later offer; the five-minute step of the minutes; the twelve months of the calendar and the two shown; the hundred days at one press; the 18:00 and 20:00 the times read to begin with; Sunday as the first day of the week.
- How a column is scrolled without the script: it is the browser's own list.
- The page's script reckons the office's clock readings as plain minutes with no time zone, from the hour the server gave when the page was drawn, so the zone of the Admin's own computer cannot move a day or an hour.

Sources: the maintainer's words of 2026-12-01 quoted above; the drawing `docs/spec/mockups/phase-13-maintenance-quick.html`; chapter 6.

## 8. The Comparison's marks say what was found (v1.253.0)

On 2026-12-02 the maintainer said of the Comparison: "It looks good, I'm getting confused why there's a not on camera identifier. But some of them may be misleading because the words may support the claim." And then: "there will be a lot of confusion on exact language. For example the report will say something like 'the satchel contained a substance or narcotics' that may disagree or not lineup, because what was said or seen was it was found in a bag."

The code was read before anything was drawn, and Not on camera turned out to stand for three different things:

1. **Nothing was found.** The app never proves that a thing is absent. A line the reading missed and a thing that never happened come back the same, under a name that says the second.
2. **An officer tells it.** Since v1.90.1 an agreement that rests on an officer's words alone is not an agreement, on purpose. It was filed under the same mark as nothing at all, with the difference left to the small print.
3. **A fault.** A recording's "shows" that rested on an officer's words was moved off Agrees even when the claim was that an officer said something, where the officer's own voice is the thing itself. And a recording's "says otherwise" that turned only on the wording, a colour, a size, a make or a count was dropped, so a claim that only that recording held fell to Not on camera though the recording showed it.

A drawing was made the same day (a working page with made-up data, `docs/spec/mockups/phase-13-comparison-marks.html`) with three picks, and the maintainer answered "It stands, build it": the names as drawn, the app searching again by itself, and a hit a person can make a reading.

### Principles

- **A mark says what was found, never what is absent.** The app can say that it found nothing and what it searched for. It cannot say a thing is on no recording, and it stops saying so.
- **An officer telling it is its own answer.** It is not the recording showing the thing and it is not nothing. A defence lawyer reads the two very differently, so they are two marks.
- **What an officer said is shown by the officer saying it.** The rule of v1.90.1 stands for everything else: an officer's telling of what someone else said or did shows nothing but that the officer tells it.
- **Another word for the same thing is the same thing.** A bag where the report says a satchel, a grey car where it says silver: the recording shows the claim, and the row prints both wordings so the person judges, not the app.
- **A conclusion is not something a recording can show.** That a substance was narcotics, that a person resisted or was intoxicated, is the report's judgement. The recordings are asked what was done, said, seen or found, and the report's word stays on the row, in the open.
- **Nothing found is searched for before it is said, and the person can search too.** By words and near spellings, said or seen, as the case's Search does: never by meaning, and the page says so.
- **General questions only**, as chapter 4 has it. The examples in the wording (a satchel, narcotics) are the maintainer's own illustration and stand for a kind of thing, not for a case.

### Words

- **Officer says so** and **Not found** are new marks. **Not on camera** is no longer given: a Comparison made before v1.253.0 keeps it until its Compare again, and it stays the engine's own word in the office's Comparison template, which the app reads as one of the two.
- **Search for it** is the button on a claim nothing was found for. The drawing called it Look for it; the glossary already gives **Look for** to the incident page's run, where the assistant reads each camera for what was typed, and this is a different thing (the case's Search, no reading by the assistant), so it has its own name.
- Comparison and Claim are amended in the glossary.

### The marks

- **Against the whole case**, a claim is **Differs** where a standing reading says otherwise; else **Agrees** where a standing reading shows it; else **Officer says so** where on some recording an officer tells it and nothing else was found; else **Not found**. A claim that agrees or differs still says how many recordings hold it only in an officer's words.
- **Against an incident or one camera**, a finding is Agrees, Differs, Officer says so, Not found or Not in the report. The office's Comparison template is not changed and still answers "not on camera"; the app reads that answer as Officer says so when it rests on an officer's words and as Not found otherwise.
- The words under a claim: "An officer says so on 1 recording, no recording shows it"; "Nothing found on the 4 recordings read"; and for a claim shown only by the officer's own voice, "1 recording shows it, the officer's own words".

### The readings, amended

1. **The claims.** The first reading gives four more things for each claim. **Ask** and **conclusion**: where the claim's words carry a conclusion that no camera or microphone can show by itself, the ask is the same claim with that word taken out ("the satchel contained narcotics" becomes "something was found in the satchel") and the conclusion is the word or words taken out, as the report writes them; both are empty for every other claim, and the app keeps neither unless both came. **Officer said**: whether the claim is that an officer said something to someone (a command, a warning of rights, a question, a call on the radio). **Look**: up to eight words a person would search the recordings for, each one word or two: the report's own words for the thing, the act and the place, and the everyday words a speaker or a description of the picture might use instead; never a person's name, never a word every recording holds.
2. **Each recording.** A claim is asked as its ask where it has one, marked as having had a conclusion left out, and a claim that an officer said something is marked so. A recording that holds the thing under another word, or apart only on a colour, a make, a size, a distance or a count by eye, answers that it shows the claim and says the two wordings in **apart**, the report's first. Where the answer still comes back as "says otherwise" on one of those kinds alone, the app reads it as shows, apart on that kind. A "shows" that rests on an officer's words is Agrees where the claim is that an officer said something (the row is marked as the officer's own words, and the check leaves it); for every other claim it is an Officer says so row, with the say-so quoted, as before.
3. **The check against the record's lines** (v1.104.0), for every Comparison: a difference that both checks find to rest on spelling or wording, or on a colour, a make, a size or a count from the picture, is no longer dropped; the row agrees, apart on that thing. A row whose lines lack the thing becomes Not found, and one whose lines hold it only in an officer's words becomes Officer says so. The check is given the claim as it was asked.
4. **Read together** (chapter 4's last reading) is given the claim as it was asked, the report's own sentence beside it, and whether it is what an officer said.

### Searched again

Before the join, each claim that no recording gave a row for is searched for in the recordings that were read:

- **By what.** The first reading's words for it; where it gave none, the claim's own longer words (five letters and more, the common ones left out, four at most).
- **How.** The case's Search (Phase 9 chapter 2, the close matches of v1.97.0) over those recordings alone: the lines said and what the cameras were seen to show, by the word, its other forms and near spellings. A line found by several of the words is one hit. Lines that hold a word itself come before near matches.
- **What is read.** At most eight hits a claim, those found by the most words first and the word itself before a near match, one a moment of a recording. Each is a passage: that recording's own lines within fifteen seconds of the hit. One reading is given the claim and its passages and answers for each: shows, says otherwise, or neither, with what it rests on and what it is apart on. Its wording is fixed, as the check's is, and says that a word found is not the claim found, and that another moment or another person is neither.
- **What is kept.** A passage that shows the claim or says otherwise becomes a row of its recording at its moment, one a recording, marked **found by searching again**, and is then checked against the record's lines like any other row. A claim with no hit, or whose passages all answer neither, stays Not found.
- **What the claim remembers.** The words searched, how many lines held them, how many passages were read and how many readings were found. The page prints them under a Not found claim.
- A reading that fails changes nothing and is counted. The state line says what was done: "2 claims with nothing found searched for again by their words, 1 reading found that way".

### Search for it

A Not found claim carries **Search for it**. A press runs the same Search with the claim's words, on the recordings the Comparison read, and lists up to forty hits under the claim: the moment (a press plays it in the Preview), the recording, Said or Seen, and the line with the words marked; a near match says so and comes after the lines that hold a word itself. The words are chips to press on and off, and a box adds another (eight on at most). Nothing is kept, nothing is asked of the assistant, and no audit row is written: it is a search, and the words typed are logged nowhere.

On a hit, **This shows it** and **This says otherwise** make it a reading of the claim: a row of that recording at that moment, with the record's lines beside it and the line itself as its why, carrying the person's name ("found by" and the name). The claim's mark follows at once. Such a reading is the person's own judgement: the check does not read it, **Take it off** removes it. Until v1.254.0 it did not survive Compare again, which writes the Comparison afresh; chapter 9 carries it.

### The page

- The filters are All, Agrees, Differs, Officer says so, Not found, and **The report's words differ** (shown when there are any): the claims that carry a conclusion, or agree apart on something.
- Under a claim, where they apply: **Asked of the recordings as** and the ask; **The report's conclusion**, the word, and that it is not something a recording can show, so whether it is so is the person's to judge; **In other words** with the two wordings ("toolbox in the report, a red box on the camera"), or **Apart only on the colour** (the size, the make, a count by eye, the wording) with the two; **The officer's own words**.
- A reading says **found by searching again** or **found by** and a name where it was. The key gains a square for an officer's say-so, which the strip now draws.
- A Not found claim shows the words searched when the comparison was made and what came of it, then Search for it.
- The Documents tab's shelf counts the two marks and draws each in the bar ("12 claims: 7 agree, 2 differ, 1 officer says so, 2 not found").
- The Preview window names a finding's mark in its strip.

### Comparison to Word

For a whole-case Comparison (chapter 5): In short counts the claims that rest on an officer's word alone and those nothing was found for. A claim prints what it was asked as, the report's conclusion and that no recording can show it, and what it is apart on; a reading says who or what found it. Chapter 5's last section but one, On no recording, is two: **An officer says so** ("The report says these, and the only thing on the recordings read is an officer telling it."), each claim with the officer's words, and **Not found** ("The report says these; nothing said or seen was found for them on the recordings read, by the words each names."), each claim with the words it was searched for by. How this was read says what the search did. A Comparison made before v1.253.0 prints On no recording as it did. The table export of an incident or camera Comparison names the new marks and says what a row is apart on.

### Audit rows

- "AI assistant call" (feature compare_report) has one more `reading`: search, written when the search read at least one passage. It carries no size.
- "Comparison run" for the whole case gains `searched` (the claims searched again) and `found_by_search` (the readings found). The counts by mark use the keys `officer_says_so` and `not_found`.
- Search for it, This shows it, This says otherwise and Take it off write no row, as Dismiss and Set aside write none.

### Settings

None. The Comparison answer cap and time limit apply to the search's reading as to the others.

### Where this differs from the drawing

- **Search for it**, not Look for it, for the reason under Words.
- The drawing showed some words dashed, as suggestions to press on. The first reading's words are all searched at once; a person presses off the ones that bring noise.
- "found by" and the person's name, where the drawing said "found by you": another person opens the same Comparison.
- Near matches are listed after the lines that hold a word itself and say what they are. On the local walk a near spelling brought more noise than finds ("light" also found "eight" and "right").
- Offered with the drawing and not built: a person counting a small difference as a real one. Set aside does not do that; a note on the claim does for now.

### Incident and camera Comparisons

They gain the two marks in place of Not on camera, and the mend to small differences: a difference on a colour, a size, a make, a count or the wording alone, which was dropped and counted, is now an Agrees row that says what it is apart on. They do not gain the officer's-own-words rule, the conclusion left out, the search or Search for it: those rest on the list of claims, which only the whole-case Comparison reads (chapter 4, Carried).

### Left to the build

- Eight words a claim, each forty letters at most; forty hits listed; eight passages read a claim; a conclusion kept to eighty letters and what a row is apart on to a hundred and twenty.
- No database change: the claim's new parts, the rows' and what the search did live in the JSON the Comparison already keeps.
- A hit's recording is posted under the name `on`, since `recording` already names the Comparison's home on that address.

### Tried before the Release

By the rule of the Comparison since v1.103.1, the readings were run from the engine's worker on the two reports of chapter 4's trial, on the office's server on 2026-12-02, as unsaved rows laid over the release the server ran: no comparison and no audit row was written, the output was counts alone (no claim, line, name or time was printed or read), and it was removed from the server afterwards.

- **The first report**, six pages against 27 recordings: 10 claims, whose readings under the old three marks are 4 Agrees and 6 Not on camera. They are 4 Agrees, 5 Officer says so and 1 Not found: five of the six are an officer telling it. Two claims had a conclusion left out of what was asked (one came back Agrees, one Officer says so). One claim agrees on readings that hold the thing apart on its make, and its row says so (chapter 4's trial had 3 Agrees on this report). Two claims had nothing found and were searched for: 61 lines held their words, 16 passages were read, and one reading was found, an officer telling it. In 3.6 minutes and 52 calls (2.6 minutes and 50 calls in chapter 4's trial).
- **The second report**, seven pages against 13 recordings: 23 claims, whose readings under the old three marks are 4 Agrees, 1 Differs and 18 Not on camera. They are 4 Agrees, 1 Differs, 9 Officer says so and 9 Not found. One claim was read as what an officer said and agrees by the officer's own voice on three recordings; the old rule would have moved it to Not on camera as well, the nineteenth. No claim had a conclusion left out and no row was apart on anything. Ten claims were searched for: 349 lines held their words, 80 passages were read, and one reading was found, an officer telling it. In 5.5 minutes and 38 calls (2.2 minutes and 32 calls in chapter 4's trial, which read 18 claims).
- **What the search costs.** It is the slowest step: about 17 seconds a claim searched, so close to three minutes of the second report's five and a half. On these two reports it found one reading each. It is kept, as picked from the drawing, because a claim marked Not found now says what was searched and that the lines around it were read; whether it earns its minutes is for the maintainer to say after their own Compare again.
- **Seen for the first time on a real run.** Chapter 4's last reading set three readings aside on the first report as another moment, and the one claim they spoke against stopped being a difference. Chapter 4's trial had seen no reading set aside.
- **What was not seen.** The words themselves were not read, so whether each conclusion was rightly left out, and whether each "apart" names a small thing, rests on the tests and on the maintainer's reading of their own Comparison. The claims are read afresh each time and the count can move (18 claims, then 23, on the second report). No reading that says otherwise was found by the search. Search for it and the readings a person makes were walked on the local practice case and not on the server. An incident or camera Comparison was not run on the engine: its wording is unchanged and its marks are proven by the tests.

### Carried

- The search matches words and near spellings, not meaning. A claim told in words nobody thought of stays Not found, and the page says what was searched so a person can see the gap.
- A person's readings do not survive Compare again. (Mended in v1.254.0: chapter 9 carries them.)
- The time a Comparison says it usually takes is read from the recordings' readings alone (chapter 4), so it does not count the search and will say less than a run with many claims to search for takes.
- The search could be narrowed if it does not earn its minutes: fewer passages a claim, or only at a person's press (the drawing's other pick).
- The office's Comparison template still says "not on camera" to the engine. It is the office's own text and is left alone; a new install's template could say the two marks.
- The list of claims for an incident or camera Comparison (chapter 4, Carried) would bring them the rest of this chapter.

Sources: the maintainer's words of 2026-12-02 quoted above and "It stands, build it" the same day; the drawing `docs/spec/mockups/phase-13-comparison-marks.html`; chapter 4 (the Comparison by claim) and chapter 5 (Comparison to Word); Phase 8 chapter 4 (the Comparison); the say-so rule of v1.90.1, the narrowing of v1.103.1 and the check of v1.104.0; Phase 9 chapter 2 and v1.97.0 (the case's Search and its close matches).

## 9. Marks you can press, and a person's decision (v1.254.0)

On 2026-12-02, with chapter 8 on the server and read by the maintainer ("It reads right"), the maintainer said: "Now let's improve this, I really like the look, feel, and utility of this. We now have clean markers, I want those markers to be meaningful with some interaction."

Three things were proposed and then drawn the same day as a working page with made-up data (`docs/spec/mockups/phase-13-comparison-press.html`): a mark that accounts for itself when pressed, squares and a report margin that are ways in and not only pictures, and a person's own decision on each claim, kept across Compare again. The drawing put three picks and one new word, and the maintainer answered "It stands, build it", which takes the first of each: one box under the claim, the decision as the claim's mark, and decisions carried. Built so, it was tried on two real reports before any push (below), which showed Look again asking about half of a long report's decisions; put that, the maintainer answered "Quieten it first", and a decision on nearly the same words is now kept without asking.

This chapter is for the Comparison against the whole case, which is the one that has a list of claims (chapter 4). An incident or camera Comparison is unchanged.

### Principles

- **A mark accounts for itself.** Every claim can say, in one sentence a person can check against the squares, why it has its mark, and in one more what would change it. The sentences are built from what the comparison already counted. Nothing is asked of the assistant, so a press costs no time and the sentence cannot say more than the page shows.
- **The app proposes, a person decides.** A mark is the app's reading until a person says "I agree" or decides otherwise. The page says which it is, on every claim, and how far a person has got.
- **The two are never mistaken for each other.** Where a person decides otherwise, their decision is the claim's mark everywhere, and the app's own mark stays beside it, named as the app's.
- **A decision is never dropped silently, and never clings to a claim that changed under it.** Compare again reads the claims afresh. A decision is kept where the claim is the same or nearly the same in its words, asked about where its words changed, flagged where the app's mark moved, and listed apart where the claim was not read this time.
- **Asking is kept for what needs a look.** The assistant words a long report's claims afresh at every reading. A page that asked about each small rewording would ask about half of everything decided, and a person would stop reading what it asks.
- **No guessing.** Whether a claim is "the same" is told by its page, its paragraph and its words, by a rule that can be tested exactly. Where the rule cannot tell, the decision is listed for a person to read.

### Words

- **Decided** and **decision** are new in the glossary: a person's own judgement of a claim's mark. **Reviewed** was not free (it is a recording's, Phase 9 chapter 3).
- Comparison, Comparison page, Claim and Search for it are amended there.

### A press on a mark

A claim's mark is a button with a small "why?" beside it. A press opens one box under the claim, and a second press closes it. The box holds, in order:

1. **Why.** Headed "Why Agrees", or "Why the app marked it Differs" where a person has decided otherwise. One sentence, naming up to three recordings and then "and 2 more":
   - Differs: "Differs, because BWC-1 and BWC-2 say otherwise", and "though BWC-3 shows it" where one does.
   - Agrees: "Agrees, because BWC-1 shows it, in the picture, and no recording says otherwise." It says "in what a person says" or "in the officer's own voice, which is the thing itself where the claim is what an officer said" where that is what the best reading rests on. It adds the report's conclusion that was left out of what was asked, and what the readings are apart on (chapter 8).
   - Officer says so: "because the only thing found is an officer telling it, on BWC-2. An officer telling a thing does not show the thing."
   - Not found: "because nothing said or seen was found for it on the 4 recordings read, searched for by" and the words; then "That is what the app found; it does not say the thing did not happen."
   - Readings that were set aside are counted at the end as not counted.
2. **What would change it.** One sentence: set aside as another moment or another person (Differs); a recording saying otherwise about the same moment and the same person (Agrees); the picture, or the words of the person it is about (Officer says so); a line or a picture turning up, by Search for it or an empty square (Not found).
3. **The moment to play**, the claim's best reading, which plays in the Preview window, and Every recording on this claim.
4. **The decision** (below).

### The squares, and the report's margin

- **A coloured square** is a press: that recording's reading of the claim plays in the Preview window, and its moment, why and lines show under the claim in place of the best reading. A second press puts the best reading back.
- **An empty square** (a recording that was not there for the claim) is a press too: the claim says that recording was not there for it and searches that one recording for the claim's words, as Search for it does (chapter 8), with "Searching BWC-2 alone" over the hits and a button back to every recording. A hit becomes a reading by This shows it or This says otherwise, as before. A recording the Comparison did not read cannot be searched this way.
- **The report's page** beside the list carries a bar in its margin for each claim, beside the claim's paragraph, in the colour of the claim's mark: pale while the mark is the app's alone, solid once a person has decided. A press goes to the claim in the list and opens its why. Above the page, each page of the report is a chip with a dot for each of its claims, and a press turns to that page.

### A person's decision

- Under each claim's mark the row says **the app's mark** with **I agree**, or **decided by** the person's name and the day, and, where they decided otherwise, "the app: Differs". Beside a decision stands a small **Undo** (v1.255.0, from the maintainer's own try of v1.254.0: I agree is one press under the mark, and the only way back was inside the box, which nothing on the row pointed to). It does what Undo the decision in the box does, and the box keeps its own.
- In the box: **I agree** keeps the app's mark in the person's name. **Decide otherwise** offers the other marks (Agrees, Differs, Officer says so, Not found; never Not in the report, which no claim can be) and a line for a few words of the person's own, three hundred letters at most. **Undo the decision** makes the claim the app's again.
- **One decision a claim, the last person's.** Anyone who can open the case's document can make, change or undo it, as with a note on a claim. It carries the person's name, the moment, their words and the app's mark when it was made.
- **Where a person decided otherwise, the decision is the claim's mark:** in the list and its filters, in the counts on the page and on the Documents tab's shelf, in the margin and in Comparison to Word. The app's own mark is kept on the claim and shown beside the decision wherever the decision shows. The words under a claim (how many recordings show it, the squares) still say what the app found: they are the evidence, and they do not change with the decision.
- **Progress.** A line and a bar over the list: "3 of 12 claims decided, 1 of them otherwise than the app". Dismissed claims are not counted. The filters gain **Not yet decided**, **Decided otherwise** and, when there are any, **To look at again**.
- The app's mark still follows the readings after a decision: a reading set aside, put back, added or taken off moves the app's mark, and the decision stays as it was made. Where the app's mark has moved since, the claim says so (below).

### Compare again carries decisions

Compare again still writes the Comparison afresh (chapter 4). Before the old one is replaced, what a person did on it is taken off it and handed to the new one: each claim that carries a decision or a reading a person made (This shows it, This says otherwise), with those readings.

**Which claim is the same.** Each old claim is given at most one new claim, and each new claim at most one old, in this order:

1. the same page and paragraph and the same words (capitals and punctuation aside);
2. the same words on another paragraph (the report's paragraphs can be numbered differently on another reading);
3. the same page and paragraph and words alike enough: of the two wordings' longer words (three letters and more, the common ones left out), at least half are in both. The most alike pairs are taken first. Such a claim is the same claim **in other words**;
4. words more alike still on another paragraph: at least seven in ten of the longer words in both. Also the same claim in other words. Added after the trial below, which saw the paragraph a claim is read off move between readings.

**What then happens to a decision.**

| After Compare again the claim is | The decision | The page says |
|---|---|---|
| the same, in the same words, with the same mark from the app | kept | "decided by" the name and the day, as before |
| the same, in nearly the same words | kept, not asked about | "decided by" the name and the day, as before; the box shows, in small, the wording it was decided on |
| the same, in other words | kept, and asked about | **Look again** beside the decision; the box shows the wording it was decided on, with **Still right** and Undo the decision |
| the same, and the app's mark has moved | kept, and flagged | Look again; the box says what the app's mark was then and is now, with Still right |
| not read this time | kept apart | a list at the foot of the claims (below) |
| new | none | the app's mark, I agree |

- **Nearly the same words** (from "Quieten it first"): the claim stands on the same paragraph, at least eight in ten of the two wordings' longer words are in both, and none of the small things that turn a sentence round has changed: the same negations (not, no, never, without, a word ending in n't), the same numbers (figures, and the number words to twelve, once, twice, both, half, first, second, third) and the same names (the capitalised words, titles and the usual ways a sentence opens left out). Anything less is in other words, and asked about; so is a claim found on another paragraph by likeness, which no paragraph vouches for. The likeness is always to the wording the decision was made on, however often it has been carried since, so small changes cannot add up unseen; and where the app's mark has moved the claim says Look again whatever its words.
- **Still right** is the decision made again, as it stands, by whoever presses it: their name, the day, and the app's mark as it is now. Until then the claim counts under To look at again, and Comparison to Word says "not yet looked at again".
- **A person's readings** are put back under the claim found again: the same recording, the same moment, the same answer, in the name of the person who found them. They are put back before the search, so a claim they answer is not searched for again, and the last reading (chapter 4) does not judge them: they are a person's own judgement, as chapter 8 has it. A reading is not added twice where the app itself now holds the same answer at that moment.
- **What found no claim** is never dropped. A decision whose claim was not read this time, and a reading whose claim or whose recording was not read this time, are listed at the foot of the claims: the old claim's words, its page and paragraph, the decision and who made it, each reading with its recording and moment. A person reads each, decides the claim it belongs to above if there is one, and presses **Drop it**. The next Compare again tries each once more.
- A note under the filters says what was carried: "Carried over from the comparison before: 5 decisions, 2 on nearly the same words, 1 on words that changed (Look again); 1 reading a person found."
- **A run that fails** hands on, untouched, what it was itself handed, so pressing Compare again after a failure loses nothing.
- A claim's note and a claim's dismissal are not carried (see Carried).

### Comparison to Word

For a whole-case Comparison (chapters 5 and 8):

- A claim prints under its standing mark: the person's where one decided, else the app's. The counts in the facts table and In short follow.
- **In short** gains a sentence when anything is decided: "A person has decided 2 of the 12 claims, 1 otherwise than the app; the other 10 carry the app's mark alone."
- **Under a claim**, first: "Decided by" the name, the full date, the mark, "(the app marked it Differs)" where it was otherwise, and the person's words in quotation marks. A decision resting on nearly the same words says the wording it was decided on, and no more; one resting on other words says it and "not yet looked at again"; one where the app's mark has moved says what it was.
- A claim decided otherwise also prints, a line each, the standing readings the app's mark rested on ("BWC-1, 6 Nov 2025 20:28:34 (3:24 in), says otherwise." and its why), so the page shows what the person decided against. In To look at first, such a claim says "Decided by" the name in place of what the app found.
- **How this was read** says that each claim stands under its mark, the app's or a person's decision, and lists what found no claim after Compare again.

### Audit rows

- A decision, I agree, Undo the decision, Still right and Drop it write no audit row, as Dismiss, a note on a claim and This shows it write none. The decision carries its own name and moment on the claim, the page and the Word document print them, and one decision a claim means the last person's is the one on record.
- "Comparison run" for the whole case counts the app's own marks, as before, whatever was decided, and gains `decisions_carried` and `decisions_unmatched`.
- A search of one recording from an empty square writes no row, as Search for it writes none.

### Settings

None.

### Where this differs from the drawing

- **The drawing's second row asked about every claim whose words had changed at all.** After the trial, and at the maintainer's "Quieten it first", a decision on nearly the same words is kept without asking and the box still shows the wording it was decided on.
- The drawing put **Still right** and **Look again** side by side on the row. The row carries Look again alone, which opens the box, and Still right is in the box beside the old wording: a person reads what changed before saying it is still right.
- The drawing's line at the foot was "1 decision whose claim was not read this time". The list also holds a person's readings that found no claim or whose recording was not read, each with **Drop it**.
- A third filter, **To look at again**, shows when there is anything to look at.
- The page chips over the report (a dot a claim) were not drawn. A report runs to several pages and the margin shows one page at a time.
- The drawing's Word line gave the person's words alone after the mark. The document also prints the readings the app's mark rested on under a claim decided otherwise: found on the local walk, where such a claim printed under "Where the recordings agree" with nothing a reader could check.
- Offered with the drawing and not built: keys to step through the claims and play without the mouse, and a list for a hearing of the claims decided as Differs.

### Left to the build

- One empty column on the Comparison, `carried` (migration 0119): what is waiting to be carried while a run is under way, and afterwards the counts and what found no claim. The decision itself lives on the claim, in the JSON the Comparison already keeps.
- A claim's `mark` is its standing mark and `app_mark` the app's own; a Comparison joined before v1.254.0 has the one mark, which is read as the app's.
- "Alike enough" is a half on the same paragraph and seven in ten on another, and "nearly the same" eight in ten (Dice's measure over the longer words); three recordings named in a why sentence; a decision's words three hundred letters.
- A square's press and an open why are the page's own state and are not kept: a filter press closes every open why, so a filter lists only what it names.
- In the scripts, a quotation mark inside a pattern is written by its number (`\x22`, `\x27`). The scripts checker reads strings naively and lost its place in `report-panel.js` on the two patterns that held one; with them rewritten it reported one name truly declared twice, which was renamed.

### Tried before the Release

- No wording the engine reads was changed, so the rule of two reports (v1.103.1) does not call for a run on the engine. The readings are those of chapter 8.
- Walked on the local practice case (made-up data) at 1366 and 1920 wide: a press on a mark, a coloured square playing in the Preview window, an empty square searching one recording, I agree, Decide otherwise with words, Undo, the progress line and the three filters, Look again and Still right on a decision resting on other words, the list of what found no claim and Drop it, a margin bar's press, and the page chips. Comparison to Word was made from the same case and read as pages.
- The carrying rule is proven by the tests on made-up claims (the same words, another paragraph, other words, a claim gone, a failed run, a reading put back).
- **The carrying rule on the two reports of chapter 4's trial**, on the office's server on 2026-12-02. Each report's claims were read three times from the engine's worker, twice over (twelve readings, a call each, 24 to 65 seconds), and the rule was asked how the claims of one reading are found in the next. The working tree's rule was laid over the release the server ran, in that process alone: no comparison and no audit row was written, the output was counts alone (no claim, line, name or time was printed or read), and it was removed from the server afterwards.
  - **The first report**, six pages, 9 or 10 claims a reading, all read off one paragraph. Over four pairs of readings, of 39 claims: 28 came back in the same words, 7 in other words (each eight or nine in ten alike) and 4 found no claim. One pair came back the same to the letter.
  - **The second report**, seven pages, 23 to 28 claims a reading. Over four pairs, of 104 claims: 38 came back in the same words, 55 in other words and 11 found no claim. Of the 55, about two in three were eight in ten alike or more, and ten were only five or six in ten.
  - **What it showed.** On a long report the claims are worded afresh at each reading, so after Compare again about half of a person's decisions will say Look again and about one in ten will be in the list at the foot. None is lost and none is carried unasked onto other words, which is the rule as drawn; it is also more to look at again than the drawing's example suggested. A quieter rule is under Carried, for the maintainer to say.
  - **The fourth step.** In the first pair of the second report, three of the six claims that found none had no claim at all on their paragraph in the next reading, while claims up to nine in ten alike stood on other paragraphs: the report's claims were read off eight paragraphs, then seven, then four. The rule had only taken the same words on another paragraph. The fourth step was added for that, at a higher bar since no paragraph vouches for the match, and is proven by its test; at that bar it would have carried two of the three at most. In the second run, made with it, no claim happened to move paragraph, so the trial did not see it work.
- **The quieter rule, counted the same way** in a third run (six more readings, two pairs a report). The first report: of 20 claims, 19 came back in the same words and 1 was asked about (nine in ten alike, a number changed); none found no claim. The second report: of 50 claims, 15 came back in the same words, 16 in nearly the same words and kept without asking, 17 were asked about and 2 found no claim. So Look again asked about a third of the claims (17 of 50) where the rule as drawn would have asked two in three (33 of 50). Of the 17, seven were eight in ten alike or more and held back by a guard: six by a name, one by a number. Whether the name guard asks more than it should cannot be told from counts.
- **Not seen:** the words themselves, so whether each claim taken as the same in other words is the same claim rests on the tests and on the maintainer's reading of Look again on their own Comparison. A whole Compare again with decisions on it was not run on the server: that writes a Comparison, and is the maintainer's own to press.

### Carried

- **The guards on "nearly the same" are lists, and may want tuning.** A capitalised word is taken for a name unless it is a title or a usual sentence opener, so a rewording that opens with another ordinary word is asked about. That errs towards asking. In the trial a name held back six of the seven claims that were otherwise alike enough; the maintainer's own Look agains will show whether those were names.
- A meaning can turn on a word that is none of a negation, a number or a name ("before" for "after", "left" for "right"). Two wordings eight in ten alike on the same paragraph that differ so would be kept without asking, with the old wording in the box. The app's mark would usually move with it, and that is always flagged.
- A claim's note and a claim's dismissal are still lost at Compare again. The same rule could carry them; it was not asked for and is left for the maintainer to say.
- Incident and camera Comparisons have no claims, so no why, no decision and nothing carried (chapter 4, Carried).
- The why sentence says what the join counted. It does not quote a line; the moment to play does that.
- The scripts checker's blindness to a quotation mark inside a pattern is mended in `report-panel.js` only. Other scripts whose `escape()` holds one are read out of step in the same way and may hide a name declared twice.
- Keys to step through the claims, and a list for a hearing, as offered with the drawing.

Sources: the maintainer's words of 2026-12-02 quoted above, "Yes, draw it", "It stands, build it" and "Quieten it first" the same day; the drawing `docs/spec/mockups/phase-13-comparison-press.html`; chapter 4 (the Comparison by claim), chapter 5 (Comparison to Word) and chapter 8 (the marks, Search for it); the user guide's sentence that the assistant proposes and a person decides.

## 10. Scrubbing through an Incident's cameras, and Sync by hand (v1.255.0)

On 2026-12-03 the maintainer said: "Now I want to work on incidents, within an incident a camera may be off by a second, we need to make adjusting video by second more intuitive and we also want scrubiing through the cameras to be more intuitive."

The incident page was read first and reported. Moving a camera was four small buttons (a second and a tenth either way) on the Sync sheet behind More, with no word of which way was which, each saved at its press, and nothing to judge the move against but the wall still playing. The other way was a drag of the camera's bar on the strip, about two pixels to the second over a whole incident, which then asked to confirm. Scrubbing was a press on a lane, a twelve-pixel bar that shows when the pointer is over the focus picture, and steps of five seconds; and a drag on a lane, which is where a hand goes to scrub, moved a camera instead.

It was drawn the same day as a working page with made-up data (`docs/spec/mockups/phase-13-incident-sync-scrub.html`) with three picks, and the maintainer answered "It stands, build it", which takes the first of each: Left and Right step one second; the sound of the two cameras is drawn under them; and a camera's bar on the strip moves only while that camera is being synced by hand.

This chapter is the incident page's. The Incidents tab's own wall (Phase 12 chapter 10) keeps its transport and scrub as they are.

### Principles

- **A hand on the strip scrubs.** The strip is where a person reaches to move through the cameras, so a drag anywhere on it that is not a mark or the clip track moves the clock. Moving one camera is a different act and has its own place.
- **The time is under the hand.** While scrubbing, and wherever a camera is being moved, times are shown to the tenth of a second, on the thing being moved.
- **Small steps are for small things.** A camera is out by a second, so the keys under the hand step a second, and a frame for the last of it.
- **A camera is moved against another camera.** Whether a camera is in step can only be judged beside one that is. The two are put side by side, a few seconds go round and round, and both are heard.
- **Earlier and Later, in words.** A plus or a minus on a start time says nothing to a person watching two pictures. The page asks which camera shows the moment first and names the button to press.
- **Tried, then kept.** Nothing is saved until Keep. A move can be tried, undone and tried again without the camera's place, its pill or the audit log changing; closing the box with a move in hand says it was not kept.
- **No new machinery.** The sound pictures are read from the sound the app already keeps for each Recording, on the request. Nothing is stored, nothing goes to the engine, and nothing is written to the audit log by looking.

### Words

- **Sync by hand** is new in the glossary: the box and the act. The pill a camera carries afterwards was already "Synced by hand" (Phase 6).
- A **sound picture** is named there too, under Sync by hand. Waveform stays the viewer's word for its Timeline.
- Sync sheet, Placed and Wall are amended there.

### Scrubbing

- **The line.** The moment being played is a red line down the lanes with a **grip** on the clock row and the time on it, to the tenth of a second ("20:26:02.4"). Until now it was a hairline in the text colour with nothing to hold.
- **A drag scrubs.** A drag of the grip, of the clock row, or of any lane (a camera's, the Events lane, the Clips lane) moves the clock with the hand. The cameras pause while it is held and play on from where it lets go if they were playing. A press without a drag goes there, as before, and a press on a parked camera's lane still swaps it in.
- **What is left alone.** An event's mark and a clip's mark are presses of their own (Phase 8 chapters 5 and 11). The clip track under the clock row still makes a clip from a drag.
- **A hand over the lanes** shows a guide down them and the time it stands at, before any press.
- **Zoom** keeps all, 10 min and 2 min and gains **20 s**. A window of a minute or less is labelled to the tenth.
- **A zoomed window stands still** and the line moves across it; when the line leaves the window, the window turns to where the line is. A hand scrubbing near either edge of a zoomed window slides the window under it. A window a person moved away with the arrows or the wheel stays where they put it until they play or scrub.
- **The steps.** The transport carries, in order, back 5 s, back 1 s, back 1 frame, forward 1 frame, forward 1 s, forward 5 s; "3s" (B: back three seconds and play) stays. **Left and Right step one second, with Shift five; comma and full stop step one frame**, pausing first. Until now Left and Right stepped five seconds and nothing stepped less.
- **Standing still, the clock in the head reads to the tenth.** Playing, to the second as before.

### Sync by hand

**Sync** on a camera's tile opens it for that camera. So does **Sync by hand** on the camera's row of the Sync sheet and of the Cameras tab, which stands where the four nudges stood. The transport's Sync still opens the Sync sheet.

- **Side by side.** Whatever the layout was, the wall shows two cameras: the one that **stays where it is** on the left and **the one you are moving** on the right, each saying so in its head. The camera to judge against is the one that was being watched when it can be, else a camera already in step; **beside** in the box's head changes it to any other camera that runs at the same time. The Layout menu waits until the box is closed, and the layout it had comes back.
- **A few seconds, round and round.** **Play it round and round** plays a loop of 3, 6 (as it opens) or 10 seconds around the moment that was being watched, and Space does the same. At the loop's end the clock waits at its start until both pictures have found the place, so they set off together. Stepping or scrubbing outside the loop brings the loop along. **Sharp sound before** and **Next sharp sound** move the loop to the nearest door, shout or radio breaking in, found on the camera that stays.
- **Both are heard**, together, or with **One camera in each ear**: the camera that stays in the left, the one being moved in the right, for headphones. In step, a sound is heard once, in the middle.
- **The sound pictures.** Under the two pictures, the loop's stretch of each camera's sound, one above the other in the camera's colour, with the line moving across both. The lower one is the camera being moved: **drag it sideways** until its peaks sit under the ones above, to a hundredth of a second. A camera whose Recording keeps no sound says "No sound picture for this camera" and the rest works without it.
- **Earlier and Later.** The box asks: "Does BWC-2 show the moment after BWC-1 does? Bring it Earlier. Does it show it before? Move it Later." Each has a second and a tenth. The square brackets do the same from the keyboard: [ earlier and ] later by a tenth, with Shift a second.
- **The bar on the strip.** The strip comes in to 20 s, and the bar of the camera being moved is lit and can be dragged, to a tenth. No other bar moves, there or at any other time.
- **What the box says.** "0.3 s earlier than where it is kept. BWC-2 starts at 20:25:16.7; it was at 20:25:17.0. Tried, not kept yet." And, where the camera has a clock of its own, how far that is from where its clock puts it.
- **Keep** saves the place, once, as Synced by hand, closes the box and says "BWC-2 kept 0.3 s earlier. It reads Synced by hand." **Put it back** returns to where it is kept. **Back to its clock** tries the place its own clock gives, and Keep there saves it as From its clock, which it is. **Close**, Escape, or opening the box on another camera drops a move that was not kept and says "Not kept: BWC-2 is where it was."
- **Other ways to sync it** opens the Sync sheet at that camera. A camera placed another way while the box is open (its clock, a typed time, a match) drops what was being tried.
- **Where it cannot open.** A camera not placed at all, or with no picture, opens the Sync sheet instead. A camera with no other camera running at the same time says so and opens the Sync sheet.
- A move that would leave the two cameras with less than two seconds in common is not taken, and the page says so.

### The sound close-up

`/incident-camera/<id>/sound` gives the page a stretch of one camera's sound: `from` seconds into the Recording and `length` seconds (one to thirty), a hundred levels a second, each 0 to 255 against the loudest moment of the stretch. With `sharp=next` or `sharp=before` it gives the sharp sounds of the three minutes after or before: where the level first rises twelve decibels over the half second before it, within twenty-five decibels of the stretch's loudest, no two within a second, the strongest twelve.

It reads the first Side's kept sound (16 kHz, mono, the file the sound match reads), by the standing the lines under a tile ask for. It stores nothing. Where the stretch runs before the sound begins or past its end, those levels are silence.

### What it changes in the chapters in force

- **Phase 6 chapter 1**: Synced by hand is no longer "dragged on the strip, or nudged with the buttons". It is tried in Sync by hand and saved by Keep, or typed as a time. A drag of a camera's bar on the strip no longer moves the camera, save the bar of the camera Sync by hand is open on. The transport's Left and Right are a second, five with Shift.
- **Phase 6 chapter 5**: the tile's Sync opens Sync by hand, not the sheet; a camera's controls on the sheet and the Cameras tab carry **Sync by hand** where the nudges stood. "Dragging a bar on the strip stays" no longer holds.
- **Phase 8 chapter 5**: the player bar's back and forward are still five seconds, now Shift and Left or Right. The clip track is unchanged.
- **Phase 12 chapter 9** (seven or more cameras): unchanged. Sync by hand shows its two cameras whatever the count.

### Audit rows

- Keep writes the row a placing by hand always wrote (or a placing from the clock, where that is what was kept). Trying, Put it back, Close and the sound pictures write none.

### Settings

None.

### Where this differs from the drawing

- **The box opens at the moment being watched**, not at the nearest sharp sound. Finding one costs a read of three minutes of sound, and the moment a person was watching is usually the one they saw the cameras disagree at. The two buttons go to the sharp sounds.
- **Sharp sounds are found on the camera that stays**, since that is the one the other is brought to. The drawing's made-up sounds were the same on both.
- **A frame is a thirtieth of a second.** The app keeps no camera's own frame rate; a camera at sixty frames a second moves two of its frames a press.
- **With real video the pictures catch up.** While a hand scrubs, one camera's picture follows it (the focus camera, else the one that is heard; both when two or fewer show) and the others catch up the moment the hand rests. A browser cannot move eight videos at once.
- **The box is named Sync by hand**, with the camera beside it; the drawing's head said Sync and the camera. Sync alone is the sheet and the button.
- **Back to its clock tries, and Keep saves.** In the drawing it was drawn as a button of its own; it would have been the one press in the box that saved.
- **Zoom keeps 10 min and 2 min** beside the drawing's all, 2 min and 20 s.
- Added on the walk: the tick mark of the sharp sound gone to, on the upper sound picture; "beside" as a menu of every camera that runs at the same time, marked "(not synced)" where it is not.

### Left to the build

- The sound close-up is `core/incident_sound.py`, read with numpy from the kept WAV; no ffmpeg, no worker, no migration.
- The loop and the line on the sound pictures run thirty times a second from a timer, not from the browser's own frame call, which stops whenever the page is not the one in front.
- The two pictures of Sync by hand are held to three hundredths of a second of each other, where the wall allows eight; a move made while playing sends the moved picture straight to its place.
- A hand resting 140 ms on a scrub is "at rest". A zoomed window turns to put the line fifteen hundredths of the way in when playing forward, and eighty-five when the line left by its start.
- A camera's state gains `clock_at`, where its own clock would put it, for the box's words and Back to its clock.
- One camera in each ear uses the browser's own sound graph, made only when the tick is first pressed, and is remembered for the visit to the page.

### Tried before the Release

- Walked on the local practice incidents (made-up data, test-card video with a running counter) at 1366, 1600 and 1920 wide: the grip and its time; a drag on a lane and on the clock row; a press on a lane; the hover time; the six steps and the keys, a frame moving each picture by a thirtieth of a second; 20 s zoom and the window turning while playing; Sync by hand from a tile and from the Sync sheet; the loop going round with the two pictures held exactly; Earlier and Later, the brackets, the bar on the strip and a drag of the lower sound picture; Put it back; Keep (the pill reads Synced by hand, the layout, zoom and sound come back); Back to its clock and Keep (the pill reads From its clock again); Close and Escape with a move in hand; one camera in each ear; and the refusal on an incident whose cameras do not run at the same time.
- The sound close-up is proven by its tests on a made-up sound with knocks at known moments, and the endpoint by tests of who may ask and what it answers.
- **Not seen:** the sound pictures on real sound. The local practice recordings keep none, so on the walk they were drawn from stand-in levels put in the page by hand and the sharp sounds from a stand-in list. Whether a real door or shout stands clear of the speech around it at these settings is for the maintainer's own try on a real incident. The two ears were checked to play without fault, not listened to.

### Carried

- **The settings of a sharp sound are a first guess** (twelve decibels over the half second before, within twenty-five of the loudest). A real incident will show whether they find the door and not the wind.
- A camera's own frame rate is not known to the app, so a frame step is a thirtieth of a second on every camera.
- A Two-channel call in an Incident shows the first Side's sound only.
- The Incidents tab's wall (Phase 12 chapter 10) keeps its own scrub. Left and Right are a second on both pages now; with Shift they are ten seconds there and five here, and only this page steps a frame.
- The sound match could offer its own answer inside Sync by hand ("the sound says 1.2 s earlier"). Not asked for.

Sources: the maintainer's words of 2026-12-03 quoted above, "Yes, draw it" and "It stands, build it" the same day; the drawing `docs/spec/mockups/phase-13-incident-sync-scrub.html`; Phase 6 chapters 1 and 5 (placing, the Sync sheet, the strip), Phase 8 chapter 5 (the player bar, the clip track) and Phase 12 chapter 9 (seven or more cameras).

## 11. The Compilation: several Clips joined into one file (v1.306.0)

On 2026-12-20 the maintainer said: "I want the clip page in a case to have some rich features including the ability to create a supercut from selected clips." The Clips tab was redrawn first (Phase 2 chapter 6, v1.305.0). This chapter is the second half: joining.

It was drawn the same day on the real page (`docs/spec/mockups/phase-2-clips-tab-and-compilation.html`: Several chosen, Make a compilation, The compilation saved). The maintainer asked that arranging be easy ("make sure arranging videos and the page is intuitive for users"), the arranging page was walked at laptop size and redrawn, and they answered "Feels right". Asked for a word other than supercut they chose **Compilation**. To the three decisions left they answered "Go with yours": the card before each Clip is on to start with and can be turned off; a Compilation keeps its own copy of each Clip; the Case's Clips tab first and the Rail's Clips page later. Then "Build it".

Both Clips chapters had ruled joining out ("Combining several Clips into one file ... The Clip model was fixed without it"). It is ruled in here, and the Clip model is still not changed: a Compilation is a row of its own.

### Principles

- **The Clips are not touched.** Making a Compilation changes no Clip, and nothing about a Clip says it is in one.
- **Once made, it is its own thing.** A Compilation is shown at a hearing; it must not change because somebody later adjusted, renamed or deleted one of the Clips it was made from. It holds its own file and its own record of what is in it. Only a person pressing **Change the clips or the order** changes it, and that remakes it from the Clips as they are then.
- **Two Clips must never be taken for one unbroken stretch.** That is what the card before each Clip is for, and why it is on to start with.
- **Arranging is by hand, in sight.** The order, the Clips left out, the running total and the Make button are on one page without leaving it, and the result can be played through before anything is made.
- **A Compilation belongs to the Case**, as its Clips do: every member may make, play, download, rename, change and delete one; it is binned, restored and wiped with the Case.

### Words

| On the page | Means |
|---|---|
| Compilation | The joined file and its row (`CONTEXT.md`). |
| Make a compilation | The button that opens the arranging page: at the top of the Clips tab (empty), and on the bar that rises when Clips are ticked (filled with those, in the order things happened). |
| New compilation | The arranging page's heading. "Change a compilation" when it was opened from **Change the clips or the order**. |
| The clips, in order | The Clips that will be in it. |
| Not in it | The Case's other Clips, on the same page. |
| Leave out | Takes a Clip out of the order; it goes to Not in it. Nothing is deleted. |
| Put in the order it happened | Earliest first by the day and time each Clip was recorded; a Clip with no day known goes last. |
| A card before each clip | A black frame for three seconds: "2 of 6", the Clip's title, what it is from, and its day and span. |
| Where each clip is from, on every frame | The Recording's title (or the Incident's name) and the running time, small, bottom left. |
| Captions burned in | The words said and who said them, as on a Clip. |

### Making one

- **Who.** Any member of the Case (the owner, a Collaborator), while **Clips available** is On. An Admin who is not a member plays, downloads and deletes a Compilation and may not make, rename or change one: the Clips' own rule.
- **What can go in.** Ready Clips of this Case, of any kind (one camera, an Incident clip, sound only), each once. A Clip that is Rendering or Failed is listed under Not in it and cannot be added. Two Clips at least; sixty at most; two hours at most with its cards. The page says which limit was met.
- **The arranging page** (`/case/<id>/compilation/new`) is a page of the Case, under the Clips tab on the case bar. Its head row stays in sight: back to Clips, the heading, the Title, the total length and count, Cancel, and **Make the compilation**, which is greyed until there are two Clips.
  - **The clips, in order.** Each row: a grip, its number, a picture, title, what it is from, when it starts in the Compilation and its length, an arrow up and an arrow down, and Leave out. A Clip is dragged by any part of its row; a line shows where it will land and its title follows the pointer. **Put in the order it happened** and **Undo** (thirty steps) are above the list.
  - **Not in it.** The Case's other Clips with **Add**; one may also be dragged into the order.
  - **Preview.** Plays the Clips' own files in the order chosen, with the card, the corner line and the captions drawn over them by the browser as the Compilation will carry them, before anything is made. Pressing a Clip in the order shows it there. A strip under it has one block for each Clip, as wide as its share of the whole, and a block can be dragged along the strip too.
  - **The three choices** and **What comes down**, with: "The clips themselves are not changed. Once made, the compilation keeps its own copy of each clip, so changing or deleting a clip later does not change it."
- **The title** is typed, 120 characters at most. Left empty it is "Compilation 1", "Compilation 2", by Case.
- **Make the compilation** saves the row, starts the render and returns to the Clips tab with the new Compilation chosen and marked Rendering.

### The file

- One mp4 that plays anywhere: 1280 by 720, thirty frames a second, H.264 and AAC, the same encoder settings as a Clip. A Clip of another shape is fitted inside with black bars, never stretched.
- **Made from the Clips' own files**, not from the Recordings again: a Clip is already the exact span, and an Incident clip is already the wall. Each Clip is fitted and encoded once to a part, each card is a part, and the parts are joined without encoding again. The design and the reasons are in `docs/research/compilation.md`.
- **A sound-only Clip** plays under its own card, which stays up while it plays, marked "sound only".
- **The corner line** is the Recording's title and its own running time for a Recording's Clip (so a moment in the Compilation can be found in the Recording); the Incident's name and the Incident clock's time for an Incident clip, without the time when the Clip already has its clock burned in.
- **Captions burned in** are made as a Clip's are, from the Transcript as it reads when the Compilation is made. A Clip that already has captions burned in is not captioned twice. With the choice off, a Clip's own burned captions still show: they are part of its picture.
- **On the media worker**, one Compilation at a time, never in the serial Queue. A render fails on an ffmpeg error, on a Clip whose file is gone, or after the Compilation's length plus five minutes and half a minute for each Clip, with the reason class `compilation_render_failed`; it stays Failed with **Retry** and **Delete**. Retry needs the Clips it names to be there still.
- **Where it lives.** `cases/<case id>/compilations/<compilation id>.mp4`, in the Case's own folder, so it rides in the nightly Snapshot, is binned and restored with the Case, and is wiped with it. It counts in the Case's size on disk. It is served by the web server from disk, after the same question every media file is asked (may this Login session have it), and to nobody while the Case is in the Recycle bin.

### What it keeps

The row keeps, copied when the Compilation is made or changed: the title, the three choices, who made it and when, and for each Clip in order its title, what it is from, its day, time and span, its kind, its length, where it starts in the Compilation, the words said in it with their times and speakers (the English where the engine wrote one), and the accuracy notice its Transcript carried. Nothing in the row points at a Clip in a way that fails when the Clip goes: the Clip's id is kept only so that **Change the clips or the order** can start from the same Clips where they still exist.

Because it keeps its own copy, a Compilation outlives a Clip, and a Recording, that is deleted from the Case or moved out of it. That is the decision ("Go with yours", the second). The page says so where the choice is made, and the Case's deletion takes every Compilation with it.

### On the Clips tab

- **Compilations** has its own heading and list above the Clips, drawn only when the Case has one. The lead line counts them ("9 clips and 1 compilation") and says what one is.
- **A row**: up to four pictures of its first Clips, its length, title, "6 clips" and what it was made with ("a card before each clip, where each is from on every frame"), when it was made and by whom, a status when it is not Ready, **Download**, and **More**: Rename, Change the clips or the order, Make a copy, Delete (Retry in place of the two middle ones when it Failed).
- **The pane** plays it, with a strip of its Clips under the player (a block pressed jumps to that Clip) and **In this compilation**: each Clip's start, number, title and what it is from, the one playing lit, a line pressed jumping to it. Under it: Made, Size, Comes down with.
- **Make a copy** opens the arranging page filled from it, titled "Copy of ...", and makes a second Compilation. **Change the clips or the order** opens it the same way and remakes this one. On both, a Clip that was in it and is no longer in the Case is named and left out.
- The chips, the find box and Show by are the Clips' own and do not move the Compilations.

### What comes down

**Download** gives a zip: the mp4, a Word document "clips in this compilation" (the title, the Case, who made it and when, its length and what it was made with; then each Clip in order with where it starts, what it is from, its day and span, and the words said with the Recording's own times; the accuracy notices its Transcripts carried), and the captions as an `.srt` file timed to the Compilation. All three are built from the row, so they read the same whatever has happened to the Clips since.

### Audit rows

In the Clips category, object type `compilation`, carrying the id, the number of Clips, the length and the three choices, and never a title or a word said:

| Row | When |
|---|---|
| Compilation created | Make the compilation |
| Compilation changed | Change the clips or the order, made |
| Compilation downloaded | Download; an Admin's carries the affected user |
| Compilation deleted | Delete |
| Compilation render failed | A render fails; carries `compilation_render_failed` |

A rename writes no row, as a Clip's does not. Playing one in the pane by an Admin who is not a member writes the Admin's "Playback copy served to an Admin" row once a Login session, as a Recording's does.

### Settings

None is added. **Clips available** Off hides the Clips tab and so every Compilation, and refuses the arranging page. **Folder management** Off makes the Case and its Compilations unreachable. **Sharing** Off takes a Collaborator's access with the Case's. **Retention policy**: making, changing or downloading a Compilation starts the Case's clock over. **Longest Clip** is unchanged and does not bound a Compilation.

### What it changes in the chapters in force

- **Phase 1, Clips, and Phase 2 chapter 6, "Not in this phase"**: combining several Clips into one file is built, here.
- **Phase 2 chapter 6, "The Clips tab"**: the tab gains the Make a compilation button, the same button on the ticked bar, and the Compilations list above the Clips.
- **Phase 2 chapter 1 (a Case's size)**: a Case's size on disk counts its Compilations.
- **Phase 1 chapter on media access**: one more file may be asked for, a Compilation's, by a member of its Case or an Admin.
- **Phase 1's audit catalogue and its list of reason classes**: the Clips category gains the five Compilation rows above, and the catalogue the reason class `compilation_render_failed`; a row is added to each table there.

### Left to the build, and decided

- **The limits** (sixty Clips, two hours) are fixed in code, not settings: nobody has asked to change them, and a setting nobody reads is one more line on the Limits page.
- **One file kind.** Always an mp4, also when every Clip is sound only: one file that plays anywhere was the promise, and cards need a picture.
- **The preview is the browser's**, playing the Clips' own files one after another. It shows the order, the cards and the words, and is not the made file: the join is checked by playing the Compilation.
- **No Downloaded mark**, as a Case's Clips have none.
- **The Preservation copy** does not list Compilations yet; its record of clips is unchanged. Carried.

### Carried

- The Rail's Clips page shows no Compilations and offers no Make a compilation (the third decision: later).
- A Compilation from a search's hits, from the notes that carry a time, or from an Incident's events was offered as an idea and not asked for.
- The Preservation copy's record of clips could name each Compilation and what was in it.
- No progress is shown while one renders beyond "Rendering".

### Where this differs from the drawing

- **The corner line is at the top left** of the picture, not the bottom left as drawn: an Incident clip already carries its camera ids along the bottom of each camera's picture and captions sit at the bottom, so the top left is the one corner nothing else uses.
- **The preview is a real player.** The drawing showed a still frame; the page plays the Clips' own files, so it has the browser's play bar, and "Play the preview" runs through all of them with the cards between.
- **A long title or name on a card** is cut at a word with three dots (three lines for the title, two for what it is from); the drawing's titles were all short.
- **A row's pictures.** A Compilation of four Clips or more shows four small pictures, as drawn; one of two or three shows the first Clip's picture whole, since two or three small pictures left a hole in the square.
- **While one is being made** the tab looks again every five seconds and redraws itself when the file is ready or has failed; the drawing showed only the word Rendering.
- **"Change the clips or the order" is not offered while one is being made**, and Make a copy is: the first would have two joins write one file.
- **A Clip not yet Ready** is listed under "Not in it" with its state and no Add, which the drawing did not show.

### Tried before the Release

On the build PC, with the practice Case and real files cut by ffmpeg (9.0.2 there; the app's image has 7.1, and the commands use nothing newer than it):

- **The method, on made-up files first**: a card, a 640 by 480 Clip at 25 frames, a 1920 by 1080 Clip with one-channel sound and a Clip of sound alone, each made a part and the parts joined by copy. Every step ended well; the joined file was 1280 by 720 with two-channel 48 kHz sound and as long as its parts together, to within a tenth of a second.
- **A real Compilation through the app's own code**: three Clips of the practice Case (two with pictures, one a telephone call), cards on, corner line on, captions burned in. 84 seconds of film were made in 8 seconds. Frames taken from it showed the card ("1 of 3", title, Recording, day and span), the corner line with the Recording's running time, captions drawn once on a Clip that had none and not a second time on a Clip that already carried its own, and the call playing under its title with its captions.
- **Changed and made again** with one Clip left out and no cards: the same row, a 55 second file in the old one's place, nothing else left in the folder.
- **The pages**, at 1366 by 768 dark and 2560 by 1100 light, with no sideways scrolling at either: ticking three Clips and pressing Make a compilation opens the arranging page with them in the order things happened; a drag moved the third Clip to the top and the drop line and the carried title left nothing behind; the arrows, Leave out, Add, Put in the order it happened and Undo each did as they say and the length and the "starts" times followed; the preview showed the card for three seconds and then played the Clip with the corner line's time running; Make returned to the tab at the new row, which read Rendering and redrew itself when the file was there; the joined file played in the pane, a press on the second block took the player to 00:26 and lit that Clip on the strip and in the list; Rename, Change the clips or the order, Make a copy and Delete (with the app's own question first) each worked.
- **What came down**: a zip of the mp4 (stored, not squeezed again), "... - clips.docx" with the Case, when and by whom it was made, each Clip's place in the Compilation, what it is from, its span and the words said, and the `.srt` with each line moved to where its Clip starts.
- **Not tried there**: the media worker's own queue and lock (no worker runs on that PC; the join was run by hand through the same function), the server's font, and a Compilation of many or of very long Clips. These are for the server after the upgrade.

Sources: the maintainer's words of 2026-12-20 quoted above ("Also can we call it something other than supercut?", "Compilation", "Feels right", "Go with yours", "Build it"); the drawing `docs/spec/mockups/phase-2-clips-tab-and-compilation.html`; Phase 1's Clips chapter and Phase 2 chapter 6 (the Clip, who may do what, the audit rows), Phase 7 chapter 1 (the Incident clip) and Phase 14 chapter 1 (a file kept in the Case's own folder); `docs/research/compilation.md`.

## 12. The Clips tab, refined: the cameras' picture, Play these, Start and end, the Rail's page and the Preservation copy (v1.307.0)

On 2026-12-20, with the Compilation on the server and confirmed ("Upgraded, the compilation plays and downloads"), the maintainer asked "how can we refine the clips page more and are their features or things users would appreciate?" and chose seven from the list offered: say how far along a compilation is; a truer picture for a several-camera clip; play the ticked clips in a row; nudge a clip's start and end from the tab; labels on clips; a title card at the start; and Compilations on the Clips page in the side rail and in the Preservation copy. All seven were drawn the same day on the app's own pages (`docs/spec/mockups/phase-13-clips-refinements.html`). The maintainer chose **Sets** as the word for the fifth, answered "Yes, ticked to start with" for the title card, and to "Is the design of the seven done, so I can build them" said "Proceed".

They are built as two Releases. This chapter is the first: the four that change nothing in the database. Chapter 13 is the other three (how far along, Sets, the title card), which do.

A Compilation "from elsewhere" (a search's hits, the notes, an Incident's events) was talked through and set aside by the maintainer on the same day ("let's leave this off for now"). Nothing of it is here.

### Principles

- **The picture is the file's.** What stands for a Clip on a page should be what its file plays. A several-camera Clip plays a wall of cameras, so its picture is that wall.
- **Watching makes nothing.** Playing the ticked Clips one after another is looking, not making: no file, no row, nothing kept.
- **A small change belongs where the Clip is.** One second at either end is the commonest change to a Clip, and it should not cost a trip to the viewer. Nothing is saved until the person says so, and they can hear the new edges first.
- **A Compilation is found wherever a Clip is found.** The Rail's Clips page and the Preservation copy both know Clips; they now know Compilations too.

### Words

| On the page | Means |
|---|---|
| Play these | On the bar that rises when Clips are ticked: plays the ticked Clips one after another in the pane. |
| Playing 2 of 4 | The line above the player while they play, with Previous, Next and Stop. |
| Start and end | The box in a Clip's pane that moves either end a second at a time. |
| 1 s earlier, 1 s later | The two buttons beside Start and beside End. |
| Try it | Plays the Recording between the new start and the new end, in the pane, before anything is saved. |
| Save the change | Saves the new span; the Clip's file is made again. |
| Put it back | Drops the change; the Clip is as it was. |
| Compilations you made in this case | The heading over a Case's Compilations on the Rail's Clips page. |

### A several-camera Clip's picture

- Until now an Incident clip's row showed one frame of the one camera it is heard from, with a mark saying "3 cameras, Grid". Its picture is now the first frame of its own file: the wall, in the layout it was saved with, the clock and the camera ids on it where they were burned in.
- It is cut on request from the Clip's file (`clip/<id>/still`) and never kept, as a Recording's still is, and sent only to whoever may open the Clip.
- It is used wherever that Clip has a picture: its row on the Clips tab, the player's poster in the pane, its row and its place under "Not in it" on the arranging page, and its square in a Compilation's picture while the Clip is still in the Case and Ready.
- A several-camera Clip that is Rendering or Failed has no file, so it keeps the one camera's frame until it is Ready. A Compilation's square for a Clip since deleted does the same.
- A one-camera Clip's picture is unchanged (the Recording's frame at the Clip's first moment). The mark "3 cameras, Grid" stays on the row.

### Play these

- **Where.** The bar at the foot of the list, as soon as one Clip is ticked. Only Ready Clips can be ticked, so only Ready Clips play.
- **The order** is the order things happened: by day and time of day where the Recordings' clocks are known, the rest after them by Recording and start. It is the order **Make a compilation** would open them in.
- **In the pane**: "Playing 2 of 4", a mark for each Clip (played, playing, to come), **Previous**, **Next** and **Stop**; the player; the Clip's title, what it is from and its span; "The ticked clips play one after another, in the order they happened. Nothing is made or saved."; and the words said, the line being said lit as on any Clip. The row of the Clip playing is lit in the list. Each Clip starts by itself when the one before ends.
- **At the end**: "Played 4 clips, 1 min 57 s", **Play again**, **Make a compilation of these** (to whoever may make one; it opens the arranging page with them, as the bar's own button does) and **Close**, with "Nothing was made or saved. The clips are still ticked."
- **It stops** at Stop, at Close, when a row is pressed (that Clip then shows as usual) and when a tick changes.
- Nothing is written anywhere: no row in the audit log beyond what playing a Clip's file already writes for an Admin who is not a member.

### Start and end

- **Who and what.** In the pane of a Ready Clip of one Recording, to whoever may change it (a member of the Case). An Admin who is not a member does not see the box. It is the same change the viewer's Adjust makes, through the same address, with the same limits: a Clip is one second long at least and **Longest Clip** at most, and never runs past the end of its Recording.
- **The box.** Two lines, Start and End, each with the time on the Recording and two buttons, **1 s earlier** and **1 s later**. Under them: "For a bigger change, Open in viewer."
- **Once an end is moved**, the time it was is struck through above the new one, and the box says: "Now 33 s long. Nothing is saved yet. Try it plays the new start and end. Save makes the clip's file again, which takes a few seconds." with **Try it**, **Save the change** and **Put it back**. Where a Ready Compilation holds the Clip it adds: "The compilation Motion hearing keeps the copy it has and does not change." (two or more are named together).
- **The words said follow the change.** A line the new span takes in is shown, shaded, with "now inside the clip"; a line it leaves out is struck through. The page is given the lines up to ten seconds either side of the Clip for this, which is also how far either end can be moved from the tab; past that the button greys and the viewer is the place.
- **Try it** plays the Recording's own playback copy from the new start to the new end in the pane, marked "Trying the new start and end". The Clip's file is not touched.
- **Save the change** saves the span and starts the render. The Clip reads Rendering at once (until this Release it read Ready, with its old file, until the media worker picked the render up), and the tab looks again every five seconds and redraws itself when the file is ready or has failed, as it does for a Compilation.
- **A several-camera Clip** has no buttons. Its box says: "A several-camera clip is cut in its incident, where every camera can be seen at once." with **Open the incident**.
- **A Compilation is not changed** by any of this: it keeps its own copy (chapter 11).

### The Rail's Clips page

- The page is still the person's own: every Clip they saved, and now every Compilation they made, under the Case or the place each belongs to. Its lead says: "Every clip you have saved and every compilation you have made, under the case or the place it belongs to. A clip is a span of a recording, rendered as a file you can play outside the app; a compilation is several clips of one case joined into one file." The size in front of it counts both.
- **Under a Case's heading**, where the person made any: a line "Compilations you made in this case", then a row for each (title, "6 clips joined", length, status, when made, **Download**), then a line "Clips" and the Clips as before. The heading counts both ("7 clips, 2 compilations").
- **A Compilation's row** chosen plays it in the pane beside the table, with what is in it, what it was made with, its size and when it was made, **Download** and **Open in the case**, which goes to the Case's Clips tab with that Compilation chosen. Renaming, changing and deleting stay on the Case's tab.
- **Make a compilation** is on the heading of each Case the person may make one in, and opens that Case's arranging page.
- A Case the person made a Compilation in and saved no Clip in is listed, with its Compilations alone.
- A colleague's Compilation is not on this page, as a colleague's Clip is not; both are on the Case's own tab.

### The Preservation copy

- `07 Record of clips.docx` keeps its name. It is in the copy when the Case has a Clip or a Compilation.
- **Each Clip's entry** gains "In compilations": each Compilation that holds it, and its place there ("Motion hearing (clip 2 of 6)").
- **A part headed Compilations** follows the Clips: for each, its title, who made it and when, its length and how many Clips, what it was made with, its file's name and size (or that it has no file), and its Clips in order with where each starts in it, what each is from, its span and its length. The words said are not repeated: a Clip still in the Case has them in the first part, and the Compilation's own download carries them all.
- **The files are not in the copy**, as Clip files are not: the copy records what was made and from what. The read-me's two lists say so ("A record of 9 clips and 2 compilations (file 07)"; "The 9 clips and 2 compilations as files").
- **The Activity record** (file 10) lists the audit rows about the Case's Compilations with the rest.
- **Behind the case.** Making or deleting a Compilation, or making one again, puts a kept copy behind the Case. A Case with no Compilation reads exactly as before, so no kept copy falls behind because of this Release.

### What it changes in the chapters in force

- **Phase 2 chapter 6, "The Clips tab"**: an Incident clip's picture; Play these on the bar; the Start and end box in the pane; the tab redrawing itself when a Clip's file has been made again.
- **Phase 1, Clips, "Adjust"**: an adjusted Clip reads Rendering from the moment the change is saved.
- **Phase 7 chapter 1 (the Incident clip)**: its picture on the lists is its own first frame.
- **Chapter 11 above, "Carried"**: the Rail's Clips page and the Preservation copy are done here.
- **Phase 14 chapter 1, the table of files**: the row for `07 Record of clips.docx` as above.

### Settings and audit rows

No setting is added and no audit row. **Save the change** is the viewer's Adjust and writes what that writes. Playing, trying and the pictures write nothing.

### Left to the build, and decided

- **Ten seconds either way from the tab.** The page needs the lines around the Clip to show what a change takes in, and a change past a few seconds is better made where the whole Recording can be seen.
- **The wall's picture is cut at twice the height of a Recording's still** (216 lines), since it holds several cameras in the same space.
- **A person's own Compilations only on the Rail's page**, as with Clips.
- **No words said in the Preservation copy's Compilations part**, for the reason given there.

### Carried

- How far along a Compilation is, Sets, and the title card: chapter 13.
- The Rail's Clips page shows no pictures, as before.

### Where this differs from the drawing

- **The Preservation copy shows no "last downloaded"** for a Clip or a Compilation: a Case's Clips and Compilations carry no downloaded mark anywhere in the app, and the audit rows in file 10 are where a download is recorded.
- **The incident link reads "Open the incident"**, not "Open the incident at this clip": the link opens the Incident, where the Clip is listed, and does not seek to it.
- **Once the last Clip has played**, what was played is on one line and the three buttons under it, so they fit a laptop's pane.
- **The Rail's page shows a Compilation's Download in the pane**, and in its row where the table is wide enough for that column, as it does for a Clip.

### Tried before the Release

On the build PC, in the local app with the practice Case, at 1366 wide dark and 2560 wide light:

- **Start and end.** A Clip of 35 seconds: the end moved five seconds later and the start four later. The old times stood struck through beside the new, the box read "Now 36 s long. Nothing is saved yet." and named the Compilation that keeps its own copy, the line the Clip gained appeared marked "now inside the clip" and the line it lost was struck. **Try it** played the Recording from the new start, lit the gained line as it was said, and stopped at the new end. **Put it back** restored the box, the list and the Clip's own player.
- **Save the change**, on another Clip, one second each way: the row read Rendering at once and the page opened on that Clip. With the render then run by hand as the media worker would run it (the build PC has no worker), the page drew itself again within its five seconds, the Clip Ready at its new span.
- **Play these.** Three Clips ticked out of order played in the order they happened: "Playing 1 of 3", the Clip lit in the list, **Next**, each Clip handing over to the next at its end, then "Played 3 clips, 1 min 15 s" with the Clips still ticked. **Play again** began again; a tick changed during the run ended it and showed the Clip that had been open; **Stop** did the same.
- **A several-camera Clip's picture.** A real three-camera Clip was made from the practice Incident and rendered by the app's own code. Its row and its player's poster showed the wall of three cameras, 384 by 216, and its box read as specified with **Open the incident**.
- **The Rail's page.** The Compilation stood under its Case above the Clips, "4 clips, 1 compilation" on the heading with **Make a compilation**; pressed, it played in the pane with its Clips listed and **Open in the case**.
- **The Preservation copy.** File 07 was made for the practice Case and read: each Clip's "In compilations" line, the Compilations part with its facts and its Clips in order, and the read-me's two lines counting both.
- **Seen afterwards, on 2026-12-20 before v1.308.0:** the wall's picture with the clock and the camera names burned in. The build PC's ffmpeg has no font where the image keeps its own, so the practice wall was first rendered without them; made again with a font Windows has in its place, the Clip's row showed the three cameras with their names and the clock.
- **Not seen:** the same in the image's own font. Nor a Save picked up by the real media worker, and the page at the moment it finishes: that is the first thing to try after the upgrade.

Sources: the maintainer's words of 2026-12-20 quoted above; the drawing `docs/spec/mockups/phase-13-clips-refinements.html` (views 2, 3, 4 and 7); chapter 11 above; Phase 1's Clips chapter (Adjust and its limits), Phase 2 chapter 6 (the Clips tab), Phase 7 chapter 1 (the Incident clip), Phase 14 chapter 1 (the Preservation copy).

## 13. The Clips tab, refined: how far along, Sets, and the title card (v1.308.0)

The other three of the seven refinements the maintainer chose on 2026-12-20 (chapter 12 has the first four and the day's words). These three keep something new in the database: where a Compilation's making has got to, the Sets of a Case, and a Compilation's title card. On the drawing (`docs/spec/mockups/phase-13-clips-refinements.html`, views 1, 5 and 6) the maintainer chose the word for the fifth, "For the word for 5, go with sets", and, once told what a title card is, said of it "Yes, ticked to start with". Their word to build all seven was "Proceed".

### Principles

- **Waiting should say what it is waiting for.** "Rendering" for two minutes reads the same as "stuck". A Compilation says which Clip it is on.
- **A Set is a name, not a place.** A Clip stays where it is, under its Recording and its day. A Set only says which Clips a person means to use together, and a Clip can be in several.
- **A Set belongs to the Case.** Whoever the Case belongs to sees the same Sets and can put Clips in them, as they see the same Clips.
- **The first thing on the screen says what this is.** A file played in a room starts with its title, not in the middle of a camera's picture.

### Words

| On the page | Means |
|---|---|
| Waiting its turn | A Compilation whose making has not started: another is being made. |
| Clip 3 of 6 | The Clip being fitted into the Compilation now. |
| Putting the clips together | Every Clip is fitted; the one file is being joined. |
| Sets | The row of a Case's Sets above the find box, each with how many Clips are in it; and the line of a Clip's Sets in its pane. |
| In no set | The Clips that are in none. |
| Show all | Drops the Set chosen in that row. |
| Add to a set | In a Clip's pane, and on the bar for ticked Clips. |
| Take the clip out of this set | The cross on a Set in a Clip's pane. |
| A title card | The choice on the arranging page, under "At the start". |
| The title card | The first line of "In this compilation" in the pane, and the block marked T at the head of the strips. |

**Set** is added to the glossary before it is used (`CONTEXT.md`).

### How far along a Compilation is

- **Three things are said, in order**: "Waiting its turn" until the media worker takes it up; "Clip 3 of 6" while each Clip is fitted (the card before a Clip and the title card are part of the Clip they come before); "Putting the clips together" while the parts are joined.
- **A thin bar beside the words** fills as it goes: each Clip is one share and the join a last, shorter one.
- **Where**: under the Compilation's row on the Case's Clips tab, and in the pane under "The file is being made. It plays here once it is ready." The tab asks every five seconds, as it already did, and now changes the words and the bar where they stand; the page is drawn again only when the file is ready or has failed.
- **The Rail's Clips page** says the same words under Rendering, as they stood when the page was opened.
- **Kept on the row** as one small number (0 waiting; 1 to n the Clip; n + 1 the join), written by the media worker as it goes. It means nothing once the Compilation is Ready or Failed.

### Sets

- **A Set** is a name of up to 40 characters that the members of a Case give to some of its Clips: for example "For the motion hearing" or "Body camera, driver's side". Two Sets of one Case cannot have the same name, whatever the capitals. A Case holds 60 at most.
- **A Set exists while a Clip is in it.** There is no page of Sets and nothing to delete: take the last Clip out, or delete it, and the Set is gone.
- **Who.** Every member of the Case sees the Sets and puts Clips in and takes them out. An Admin who is not a member sees them and changes nothing.
- **The row above the find box**, once the Case has a Set: "Sets", a pill for each with its count, "In no set" with its count, and "Show all" while one is chosen. A pill pressed shows only that Set's Clips; it works with the chips above it and the find box, each narrowing what the others leave.
- **On a Clip's row**: a pill for each Set it is in, with its other marks.
- **In a Clip's pane**, to a member: "Sets", a pill for each with a cross ("Take the clip out of this set"), and **Add to a set**, which opens a box to type a name ("Name a new set, or choose one below"), **Add**, **Cancel**, and "Already in this case:" with the Case's other Sets as pills to press.
- **On the bar for ticked Clips**: **Add to a set** opens a small list over the bar, "Sets for 3 clips": a tick box for each Set of the Case, ticked when every ticked Clip is in it, with "2 of them in it" when only some are; a box for "A new set" with **Add**; and **Done**. A box ticked puts every ticked Clip in; unticked takes every one out. The Clips stay ticked.
- **Show by** gains "set": a heading for each Set and one for "In no set", and a Clip that is in two Sets is listed under each.
- **The find box** looks in a Clip's Sets too, and says so: "Find by title, note, set or the words said".
- **The Rail's Clips page** shows a Clip's Sets as pills on its row, to read.
- **The Preservation copy**: a Clip's entry in file 07 gains "Sets".
- **Nothing else knows Sets**: a Compilation is not in one, and the arranging page lists a Case's Clips as before.
- **No audit row**, as a Clip's rename writes none: a Set is a name on a Clip. Putting Clips in a Set is use of the Case.

### The title card

- **What it is.** A plain dark screen for four seconds at the very start of the Compilation: its title, a second line if the person typed one, and how many Clips are in it and how long it runs ("6 clips, 3 min 24 s"). Nothing else goes on it: not the Case's name, and no name of a person.
- **On the arranging page**, above "Between the clips", under **At the start**: the tick box **A title card**, with "The compilation's title, how many clips are in it and how long it runs, for four seconds. Nothing else goes on it unless you type it here." and a box for the second line, 80 characters at most ("A second line, if you want one. For example: Shown at the hearing of 14 November"). Ticked to start with on a new Compilation, by the maintainer's word; changing or copying a Compilation starts from what that one had.
- **The preview** shows the card first, as the file will, and the strip has a block marked T at its head. Typing in the title or the second line shows the card.
- **Everything after it moves four seconds later**: where each Clip starts, the list that comes down as a Word document, and the captions file. The two hours a Compilation may run count it.
- **In the pane**: "In this compilation" begins "00:00 The title card", the strip under the player has the T block, and the line under the title says "a title card" with the other choices.
- **The card is part of the file.** Renaming the Compilation afterwards changes its name on the pages, not the picture; the rename box says so for a Compilation that has one ("The title card in the file keeps the title it was made with. To change the card, change the compilation and make it again."). Changing the Compilation and making it again writes the card afresh.
- **Compilations made before this Release** have no title card and are not touched.

### What it changes in the chapters in force

- **Chapter 11 above**: the Compilation's choices are four; its length counts the title card; "Rendering" on the tab says how far along it is.
- **Chapter 12 above**: the Rail's Clips page shows a Clip's Sets and a Compilation's progress; file 07 of the Preservation copy shows a Clip's Sets.
- **Phase 2 chapter 6, "The Clips tab"**: the row of Sets, the pills, the pane's line, the bar's button, Show by set, and the find box's words.

### Settings and audit rows

No setting is added. The audit rows about a Compilation that carry its choices (created, changed, downloaded, deleted) carry whether it has a title card too; never the title and never the second line. Sets write none.

### The database

Three additions, and nothing already stored is changed: two fields and one small number on the Compilation's row (the title card, its second line, and how far along), and one new table for Sets with the list of the Clips in each.

### Left to the build, and decided

- **Four seconds for the title card**, a second longer than a Clip's card: it has more to read and is read once.
- **40 characters for a Set's name and 60 Sets to a Case.** A name is a pill on a row; past sixty the row above the find box stops being a row.
- **A Set with no Clip is not kept**, so nobody tidies Sets.
- **The Clips stay ticked** after they are put in a Set, so the next thing (Play these, Make a compilation) can follow at once.
- **Progress is asked for every five seconds**, the interval the tab already used, so nothing more is asked of the server.

### Carried

- A Compilation made straight from a Set. Tick the Set's Clips (press its pill, tick them) and press Make a compilation.
- Renaming a Set in one step. Put its Clips in a Set of the new name and take them out of the old.

### Where this differs from the drawing

- **The rename box's two sentences about the title card** were not on the drawing. They are there because a person who renames a Compilation would otherwise expect the picture to follow.
- **The list of Sets over the bar closes when anything outside it is pressed**, as well as at Done.
- **On a laptop the bar for ticked Clips takes two lines** now that Add to a set is on it: Download and Delete sit under the first line's end. On a wide screen it is one line.
- **"No clip here matches"** now says the find box looks in sets too.
- **The thin bar** is the browser's own progress bar in the Clip colour, not a drawn one.

### Tried before the Release

On the build PC on 2026-12-20, in the practice case, at 1366 wide in the dark theme and 2560 wide in the light one.

- **Sets.** A Set named from a Clip's pane (the name's spaces evened out); three ticked Clips put in it from the bar, where the list said "1 of them in it" first, and a second Set made there with "A new set"; the Clips stayed ticked throughout. The row above the find box appeared with the first Set and showed the counts; a pill narrowed the list, "In no set" with the Several cameras chip left the one Clip that is both, and Show all brought every Clip back. The find box found Clips by a Set's name. Show by set listed the Clips under each Set and a Clip of two Sets under both; pressing the second listing showed the Clip and ticking it ticked the Clip. A cross took a Clip out; "Already in this case:" offered the other Set to press; taking the last Clips out of a Set removed it from the row and, as it was the one chosen, showed every Clip again. The Rail's Clips page showed a Clip's Set on its row.
- **The title card.** On the arranging page the box was ticked for a new Compilation, the preview opened on the card, the strip began with T, and the length and every "starts" moved by four seconds when it was unticked and ticked again; typing the title and the second line showed on the card; Play the preview held the card four seconds and went on to the first Clip's card. The Compilation was then made for real by the app's own code and the PC's ffmpeg (the media worker's part run by hand, with a font Windows has in place of the image's): the file's first frames are the card with the title, the second line and "3 clips, 1 min 15 s", the first Clip's card follows at four seconds and the Clip at seven, and the file is 75.2 s against the 75 s the row says. In the pane the T block and the line "00:00 The title card" were lit while the card played, and pressing either went to the start.
- **How far along.** The new Compilation said "Waiting its turn" under its row and in the pane; with the step set by hand to the second Clip, both changed to "Clip 2 of 3" and the bar to half within five seconds, with no reload; when the file was ready the tab drew itself again on that Compilation. During the real making the step read 1 for the title card, the first card and the first Clip, 2 and 3 for the next two, and 4 for the join.

Not seen there, and carried by the unit tests or by the server: a making picked up by the real media worker from its queue; the title card in the image's own font; what an Admin who is not a member sees (the Sets to read, no way to change them); the refusal at sixty Sets; and the Preservation copy's "Sets" line, which was read as text and not opened in Word.

## 14. The Multiview: several videos side by side, built where it plays (v1.309.0)

On 2026-12-21 the maintainer asked: "I want people to be able to create a Multiview and clip from it. This will need its own subpage under clips", that cameras "with read camera clocks or path files should auto play in sync", for "intuitive controls to place cameras", and, because "there are instances where clocks don't line up", for "intuitive controls for each view to adjust by a second or more within the multiviewer." Until now the only way to see several cameras together, and the only way to cut one Clip across them, was to make an Incident first.

Four things were decided that day in the maintainer's words: the word is Multiview; a move made in one stays in that Multiview alone ("Multiview alone"); a Multiview belongs to the Case ("The case's"); and the Clips tab becomes three pages ("yes"). A first drawing chose the videos on a page of tick boxes; the maintainer answered that building one "relies on seeing the actual view as it's being built", that the line-up controls "need to be there as well", and that "users love interactive elements so some dragging and placing elements throughout should be considered. Remember, intuitive and easy design for end users with interactive elements. They love building things easily." It was redrawn as one page (`docs/spec/mockups/phase-13-multiview.html`) and the maintainer said "Feels right, build it", adding that the page "should also serve as an incident creation tool. Just one button", that the controls "should carry over to incidents" (carried, below), and that the Panel settings that overlap "stay clean".

### Principles

- **Built where it plays.** There is no page for choosing videos. A video dragged in is on the screen and in step at once, so a person sees what they are making while they make it.
- **A drag, and a button beside it.** Everything that can be dragged can also be done with a button: Add on a tray card, Take out on a picture, Earlier and Later beside the ruler, Clip beside the hatched band. Nobody has to drag.
- **A move is the Multiview's own.** Earlier and Later change where a camera sits in this Multiview and nothing else: not the Recording's clock, which the case's chronology goes by, not an Incident, not another Multiview of the same videos.
- **The clock first, the hand second.** A video with a clock known is placed by it and plays in step without a word from the person. The hand is for the camera that is a little out and for the video with no clock at all.
- **A Clip keeps what it was cut from.** A Clip cut from a Multiview carries its own copy of each camera's place. Changing or deleting the Multiview afterwards changes no Clip.
- **Kept as you go.** There is no Save. A new Multiview is kept at its first video, so a page opened and left makes nothing.

### Words

| On the page | Means |
|---|---|
| Clips, Compilations, Multiviews | The three pages of a Case's Clips tab, each with how many the Case holds. |
| New multiview | The dashed card on the Multiviews page; it opens the page with nothing on it yet. |
| Add videos, Hide the videos, Done adding | Open and shut the tray. |
| The videos of this case | The tray: every Recording of the Case with a picture and a playback copy that is not in this Multiview yet. |
| From its clock, From its path file, Placed by hand, Matched by sound, From its file's time, From its file's name | Where a video's place comes from: the Recording's clock by the one rule of ADR 0027. |
| No clock known | A video with no clock, or a day and no hour. |
| Moved by hand | A camera moved Earlier or Later in this Multiview. |
| Hear this, Heard | Which camera's sound plays; one at a time. |
| Take out | Takes a video out of the Multiview; it is back in the tray. |
| Earlier, Later | Move this camera by the chosen step: a tenth of a second, 1 second or 5 seconds. |
| As its clock says, Where it landed | Under an unmoved camera, with a clock and without. |
| 2 seconds earlier than its clock, Put it back | Under a moved camera; Put it back undoes the move. |
| Not started yet, Ended | Over a picture whose video is not running at the moment on the line. |
| Pictures | 4 across, 2 across, 3 across, or One large with the rest in a row under it. |
| Drag the line to move | The ruler of the strip; the line is the moment every picture shows. |
| Drag to mark a clip | The hatched band of the strip. |
| Clip, End the clip here | Mark a clip's start and its end while it plays. |
| A clip from this multiview | The band above the strip where a marked clip is named and saved. |
| Clips cut from it | The strip's last lane: each Clip cut from this Multiview, where it was cut. |
| Make an incident | Makes an Incident of the Multiview's videos. Shown while Incidents is on. |

### The Clips tab's three pages

A row of three under the Case's tabs: **Clips**, **Compilations**, **Multiviews**, each a link with its count, each at an address of its own (`?tab=clips`, `&page=compilations`, `&page=multiviews`; an address nobody offers shows the Clips). The Clips page is the list and its pane as chapters 12 and 13 left them, without the Compilations above it. The Compilations page is the Compilations with the same pane beside them, and keeps Make a compilation. Every link to one Compilation (after making it, from the Rail's Clips page) goes to the Compilations page. Multiviews shows only while Clips are available.

The Multiviews page leads with what one is: "**A multiview is several videos of this case playing side by side, in step.** Make one to watch the same moment from every camera, and to cut clips that show them together. Nothing has to be made into an incident first." Then a card for each Multiview: a still of its first four cameras with each one's name, its name, how many cameras and from when to when, how many Clips were cut from it and who made it, with Open, Rename and Delete. Last, to a member (and from v1.317.0 to an Admin), a dashed card **New multiview**: "Drag the videos in and watch them line up. Those whose clocks are known fall into step by themselves."

On the Clips page a Clip cut from a Multiview reads "from the multiview" and its name, is grouped under "Multiview:" and its name when the list is shown by recording, and its Start and end box says "A several-camera clip is cut in its multiview, where every camera can be seen at once" with a link to open it. With its Multiview deleted it reads "from a multiview since deleted".

### The Multiview's page

One page builds and plays. From the top: a crumb (the Case, Clips, Multiviews); the name with **Rename**, **Add videos**, **Make an incident** and, at the right, "Kept as you go"; the tray, open while the Multiview is empty; the pictures; the transport; the clip band when a clip is marked; the strip.

**The tray.** A card for each video not yet in: its still, where its place comes from as a pill, its name, and its times ("20:25:10 to 20:38:10") or, with no clock, its length ("10 minutes long"). A card is dragged down onto the pictures, where it goes to the end, or onto a picture, where it goes in front of it; or its **Add** is pressed. "Or bring in an incident's cameras" lists the Case's Incidents while Incidents is on: choosing one adds its cameras, each where the Incident has it, so a camera the Incident synced by hand comes in moved by the same. While fewer than two videos are in, empty places say "Drag a video here from the tray above" and "and a second one here"; after that, while the tray is open, "Drag another video here".

**Where a video lands.** Where its Recording's clock puts it: the stamp read from its picture, else where the Recording was placed (from its path file, by sound, by a person). Videos of different days keep their distance. A video with no clock known lands at the moment the line stands on, and the page says so: "<name> has no clock known, so it starts at 20:30:00. Drag its bar on the strip, then the ruler under its picture, until it matches the others." When the first video with a clock joins videos that have none, those move as one to sit with it and keep their distance from each other. While no video has a clock the line counts from its own start and no day is shown.

**In step.** Play moves one line of time, and each picture shows its video at that moment: a picture a little out runs a touch fast or slow until it is back, one far out jumps, and a picture still fetching its next frames holds the line for the rest. A video that is not running at that moment says "Not started yet" or "Ended". The method is the one the Incident page's wall uses. One camera is heard. Back 5 s and Forward 5 s step the line, the space bar plays and pauses, and the clock beside them is the time of day with its date.

**Lining a camera up.** Under each picture: **Earlier**, a ruler, **Later**, and a line that reads "As its clock says", "Where it landed" or how far it has been moved, with **Put it back**. Earlier and Later move by the step chosen in the transport. The ruler is dragged left for earlier and right for later, fourteen pixels to the second, in the same steps. On the strip the camera's bar is dragged sideways in whole seconds, for a large move and for a video with no clock. A moved camera's pill reads "Moved by hand" and its frame takes the accent. The move is on the page at once and kept half a second after the hand rests.

**Arranging.** A picture dragged onto another swaps the two ("Swapped. A clip cut now is drawn in this order."); a picture dragged up to the tray is taken out ("Taken out. It is back in the tray."), as Take out does. Pictures chooses 4, 3 or 2 across, or One large: the first picture large and the rest in a row under it.

**The strip.** A ruler with the line; the hatched band; a lane for each camera with its bar, the camera that is heard marked "heard"; and "Clips cut from it". Dragging along the ruler or a lane moves the line.

### A clip from a Multiview

Marked two ways: drag along the hatched band, or press **Clip**, let it play, and press **End the clip here**. The band **A clip from this multiview** opens above the strip with the span, a Title, Sound from, "The time of day burned in" (hidden while no camera has a clock), "Each camera's name burned in", and a tick for each camera under "In the picture"; a moved camera says by how much, and a camera not running in the span is unticked and says "not running then". Either end of the marked stretch is dragged to change it. **Save the clip** makes a several-camera Clip: the checks, the picture and the maker of an Incident clip (Phase 7 chapter 1), with each camera cut from where the Multiview has it, the cameras in the order of the pictures, Grid, or Focus when the pictures are One large (five cameras at most then). The Clip's Recording is the sound camera's, it lands on the Clips page, and the clip limits of the Limits page apply. It needs two videos in the Multiview and Clips available, and no other switch: Incident clips stays the switch for Clip this event.

### Make an incident

One button beside the name, shown while Incidents is on. It asks first: "Make an incident of these videos? The 3 videos of this multiview become the cameras of a new incident called <name>, each where it sits here. The multiview stays as it is." The Incident is made as New incident makes one, with the Multiview's name; then every camera whose place there differs from the Multiview's is put where the Multiview has it, by hand, so a camera moved here arrives moved, as one placed by hand, and a video with no clock arrives where it was placed here. The page then opens the Incident. It needs two videos and no more than Most cameras in an incident; a video already in another Incident is no bar, as with New incident.

### Who may

The members of the Case build, change, cut from, make an Incident of and delete its Multiviews, as with its Clips, Compilations and Sets. From v1.317.0 an Admin who is not a member does the same in any Case. Anybody else is told nothing is there. With Clips available off, no page of it answers.

*Amended 2026-12-28, v1.317.0, at the maintainer's word* ("Let Admins build. Change the rule so an Admin can make multiviews in any case"). As first built, an Admin who was not a member played a Multiview and might delete it, and saw no control that changed it. On the Multiviews page of somebody else's Case they saw no New multiview card and no word of why. An Admin could already save a Clip from any Recording and make an Incident in any Case, so nothing here is a new kind of reach. The Case's owner is named on each audit row, and an Admin's act does not move the Retention clock, as everywhere. Opening a Multiview's page, or the page a new one is built on, in a Case that is not the Admin's now writes the Admin access row (ADR 0004), which it did not before. Compilations, Sets and changing a Clip already made stay with the members.

### What is kept

Two tables: a Multiview (its Case, who made it and their name as it was, its name, how its pictures are laid out, which camera is heard) and its cameras (the video, its turn, how far it is moved, and where a video with no clock landed). A Clip carries the Multiview it was cut from while that lives. Deleting a Multiview deletes no Clip and no video; a video moved to another Case is left out of the Multiviews it was in; a Case deleted takes its Multiviews with it.

Audit rows, none with a name or which videos: "Multiview created" at its first video, "Multiview deleted", "Clip created" with the way "from a multiview", and "incident made" with the same way. Arranging, moving and renaming write none, as arranging a Compilation writes none.

### Settings

No setting is added. Multiviews come with **Clips available**, whose help now says so. A Multiview holds as many videos as **Cameras on the wall** says (2 to 9, 8 as shipped), the number the office already set for how many videos one PC plays at once, whose help now says so; it is read whether Incidents is on or off. **Incident clips** is unchanged.

### Left to the build, and decided

- **The Recording's clock, by the one rule.** A video's place is `case_chronology.clock_of` (ADR 0027), the stamp first, so a Multiview and the case's chronology never disagree about where an unmoved video sits.
- **Sixty Multiviews to a Case**, as Sets.
- **A move is at most a day either way** and is kept to the tenth of a second.
- **The marks sit at the foot of the picture.** Most cameras burn their clock in at the top, and that clock is what a person lines the cameras up by.
- **No picture of the app's own clock is laid over a video.** The camera's own burned clock is in the picture, and the line under it says how far it was moved.
- **The line holds for a picture that is still loading**, so the pictures stay in step on a slow connection at the cost of a pause.
- **A clip's Grid is the maker's own**: two across up to four cameras, three across above. The page's 4 across is for the screen.

### Carried

- **The same controls on the Incident page.** The maintainer asked that the picture and the Earlier, Later and ruler under it "carry over to incidents". There a move changes the Incident for everybody and Sync by hand (chapter 10) tries a move and keeps it only at Keep, so it is drawn on the Incident page (`docs/spec/mockups/phase-13-incident-line-up.html`: the same Earlier, ruler and Later under each picture with Keep and Put it back beside them, and the case's other videos in a tray) and nothing of it is built until the maintainer says.
- **A find box in the tray**, for a Case with a great many videos. The tray is one row that scrolls sideways.
- **A sound picture for lining up**, as Sync by hand has.

### Where this differs from the drawing

- **The app's own clock and the camera's name are not laid over each picture.** The drawing's pictures were blank; a real picture carries the camera's own burned clock, and the name is under it.
- **Hear this and Take out sit at the foot of the picture**, not its top, for the same reason.
- **A card on the Multiviews page says who made it**, not "last opened by you today": the app keeps no record of who opened what.
- **"A multiview holds eight videos at most"** names the office's own number.
- **A video with no clock, added first**, says "It has no clock known, so the multiview counts from its start."
- **A camera not running in a marked span** is unticked and says "not running then", which the drawing did not show.
- **The Compilations page keeps the button's present words, Make a compilation**, where the drawing wrote New compilation.
- **Make an incident** was asked for with the go-ahead and was on no drawing.

### Tried before the Release

On the build PC on 2026-12-21, in the practice case with its real videos, at 1366 wide in the dark theme and 2560 wide in the light one, by script in the app's own browser pane.

- **Building.** The Multiviews page showed the lead and the New multiview card. On the new page the tray listed six videos with where each one's place comes from; three were added and each said how it was placed; the address became the Multiview's own at the first. A video dragged from the tray onto the pictures went to the end, and one dragged onto a picture went in front of it.
- **In step.** With two cameras whose clocks are seven seconds apart, after Play, three presses of Forward 5 s and a pause, the two videos stood at 30.96 and 26.95 seconds of their own, the four seconds apart the Multiview had them (one had been moved three seconds earlier), and only the camera that is heard had its sound on. With three cameras at 20:26:51 each showed its own second: 101, 97 and 60.
- **Lining up.** Later twice read "2 seconds later than its clock" and "Moved by hand"; the ruler dragged 70 pixels left took it to "3 seconds earlier than its clock"; the bar on the strip moved with it; the page opened again had kept the move.
- **Arranging.** A picture dragged onto another swapped the two; one dragged up to the tray was taken out and was back in the tray; One large drew the first at 440 wide and the rest at 300.
- **A clip.** Dragging the hatched band opened the band with the span, both cameras ticked, the moved one reading "3 seconds earlier"; Save the clip added it to "Clips cut from it" and said it was being made. Made by hand on the build PC, which has no media worker, the file was 41.8 seconds of two cameras side by side, each at its place.
- **Make an incident.** The question named the three videos and the name; the Incident opened with its three cameras, the camera moved three seconds earlier here starting three seconds earlier there and reading as placed by hand.
- **The screens.** No sideways scroll at either width; at 2560 three pictures at 759 wide and the whole strip fit one screen.

Not seen there, and carried by the unit tests or by the server: a hand on a mouse (every drag was made by script, and the browser pane was out of view, so the confirm box's answer was given by script too); the sound of two cameras by ear; a clip made by the real media worker from its queue; an Admin who is not a member; eight videos playing at once on an office laptop; and a slow connection.

Sources: the maintainer's words of 2026-12-21 quoted above, with "1. your recommendation" for the word and "Feels right, build it"; the drawing `docs/spec/mockups/phase-13-multiview.html`; chapters 10 to 13 above; Phase 6 chapter 1 (Incidents, and the cameras in step), Phase 7 chapter 1 (the clip across cameras), ADR 0027 (a Recording's clock is kept on the Recording) and the Admin settings catalogue's Clips available and Cameras on the wall.

## 15. The Incident page: lining a camera up under its picture, and the tray (v1.310.0)

With the go-ahead for the Multiview on 2026-12-21 the maintainer wrote: "Also the visual and adjustment elements, etc. we've just decided on should carry over to incidents." Chapter 14 carried it and drew it on the real Incident page (`docs/spec/mockups/phase-13-incident-line-up.html`). The drawing used Keep without showing it and the maintainer wrote "I'm not seeing what you mean by keep"; shown the two ways side by side (a move saved at each press, as in a Multiview, or a move tried and saved only at Keep, as Sync by hand does), they chose: "Yes, with Keep", and then "Build it".

### Principles

- **The same hand as the Multiview.** Earlier, a ruler to drag, Later and a line saying where the camera stands sit under each picture of the Wall, and the case's other videos sit in a tray over the pictures, so a person who has built a Multiview already knows the Incident page.
- **Tried, then kept.** An Incident is everybody's and its notes, events and clips hang on where its cameras sit, so chapter 10's rule holds: a move under a picture changes this person's screen alone until Keep, and Put it back undoes it.
- **Sync by hand stays exactly as it is.** The box, the loop, the sound pictures and the hundredth of a second are the close work by sound; the controls under a picture are the quick work by eye, to a tenth.
- **Adding is seeing.** A video joins the Incident by being dragged onto the pictures and plays there at once, where it used to be ticked in a box and seen only after Add.

### Words

- Under a picture: **Earlier** ("This camera shows the moment after the others do: bring it earlier"), the ruler ("Drag left for earlier, right for later"), **Later** ("This camera shows the moment before the others do: move it later").
- The line under them: "As its clock says"; "As its path file says"; "Synced by hand, 3 seconds earlier than its clock" (the clause only where the camera has a clock); "Matched by sound" and "From its file, unchecked" as the pill says them; while a move is tried, "**2 seconds earlier** than where it is kept"; for a camera Not synced yet, "**No clock known.** It starts at 20:26:00 until you move it", or "**Not synced yet.** It starts at ..." where the camera has a clock the app could not place it by.
- The box under the line: "BWC-2: tried, not kept yet." with **Keep** ("Save where it is now, for everybody who opens this incident") and **Put it back** ("Back to where it is kept; nothing is saved"); for a camera Not synced yet, "BWC-5: not synced until you keep it." with Keep, and Put it back only once it has been moved.
- After Keep: "BWC-2 kept 2 seconds earlier. It reads Synced by hand, for everybody who opens this incident."; where the move brought it to where its own clock puts it, "It reads From its clock"; for a camera that was Not synced yet, "BWC-5 kept, starting at 20:26:59. It reads Synced by hand, for everybody who opens this incident." After Put it back: "BWC-2 is back where it is kept."
- Beside the play buttons: **Earlier and Later move by** (a tenth of a second, 1 second, 5 seconds), and **Add videos**, which reads **Hide the videos** while the tray is open.
- A moved camera's bar on the strip: "Drag sideways to move this camera".
- The tray: "The videos of this case", "Drag one down onto the pictures. Drag a picture up here to take it out.", **Done adding**; on a card the pill **From its clock**, **From its path file** or **No clock known**, the camera's name, the times it ran by that clock ("20:25:17 to 20:40:17") or how long it is ("15 minutes long"), and **Add**; empty, "Every video in this case is already here."; at its foot "Up to 8 cameras in an incident. How much the assistant can hold at once: 6 of 8 hours' worth."
- After adding: "BWC-4 added, placed from its clock. It plays in step with the others at once."; "BWC-5 has no clock known, so it starts where the line stands. Drag its bar on the strip, then the ruler under its picture, until it matches the others; then Keep."; where a camera's clock could not place it here, the same with "could not be placed from its clock"; on a full wall, "BWC-9 added. The wall is full, so it waits on the strip: Swap in brings it up."; on a full Incident, "An incident holds 8 cameras at most. Take one out to make room."
- Taking one out asks what Remove from incident asks: "Remove BWC-5 from this incident?", "The recording stays in the case; only its place here goes.", **Remove**; then "BWC-5 removed. It is back in the tray; the recording stays in the case."
- A move in the way: "BWC-2 is moved and not kept yet. Press Keep or Put it back under its picture before making an event." (or "making a clip", or "opening Sync by hand"); "Not kept: BWC-2 is where it was."; "BWC-2 has been placed afresh, so the move you were trying is gone."

### Under each picture

Every picture on the Wall has the foot between the picture and its lines: Earlier, the ruler, Later, the line, and the box once a move is tried. In Focus it is under the large picture only, never under the small ones of the filmstrip; at seven or more cameras in a Grid it is under the picture in front only; while Sync by hand has two cameras side by side it is put away, since the box has its own.

A press of Earlier or Later moves that camera by the chosen step. The ruler is fourteen pixels to a second and a drag along it moves the camera in steps of the same size, left for earlier. A move is to the tenth of a second and at most a day either way. While the cameras play, the moved picture goes straight to its new place, so the eye judges the move at once.

A tried move outlines the picture in the working colour, lights the camera's bar on the strip, and opens the box with Keep and Put it back. Several cameras can each have a move tried at once, each with its own box. Brought back to where it is kept, a camera has nothing tried and the box closes.

**Keep** saves the camera's place for everybody with the act a placing by hand always used, so the audit row is the one it always wrote and the camera reads Synced by hand; where the move brought the camera to within a hundredth of where its own clock puts it, it is kept as From its clock, which it is, as Sync by hand's Keep does. **Put it back** saves nothing.

A camera that is Not synced yet (the app's guess) shows the box all the time, with Keep alone until it is moved: Keep there says that where it stands is right, and it reads Synced by hand.

### The step

"Earlier and Later move by" sits beside Layout and Follow: a tenth of a second, 1 second (as shipped) or 5 seconds, the Multiview's three. The browser keeps the person's choice.

### The strip

Chapter 10 let no bar move a camera save the bar of the camera Sync by hand is open on. The bar of a camera with a move tried under its picture is now lit and dragged too, in whole seconds from where the try stands, and it tries and never saves. Every other bar scrubs, as before; a camera with nothing tried is moved from under its picture first.

### The tray

**Add videos**, and **Add cameras** on the Cameras tab, open the tray over the pictures in place of the box of ticks: one card for each video of the case not in this Incident, with a still, the pill saying where Add will place it from (its clock read from its picture, else its path file's own clock, else No clock known), its name and its times. A card is dragged down onto the pictures, or its Add is pressed; dropped on a picture it joins in front of that picture, anywhere else it joins as Add always placed it on the Wall.

A video with a clock is placed as Add always placed it and plays in step at once. A video with none gets the app's guess, as before, and on this screen is then tried where the line stands, lit on the strip, with its box open: the person lines it up and presses Keep. Until then it is Not synced yet where the app guessed it, for everybody else and after a reload.

A picture dragged up onto the tray is taken out of the Incident after the question Remove from incident asks; the menu's Remove from incident and the Cameras tab's Remove stay.

The tray's foot says how many cameras an Incident holds and the One sitting figure as it stands (Phase 8 chapter 9), which changes with each video added.

### A move not kept

- **Making an event or a clip** (Add event here, the E key, + event on a line, the Clip button, a drag on the clip track, Clip this event) is refused while a move is tried, with the line above, and the box under the picture flashes: an event's time and a clip's cut would be taken from a place nobody has saved. Editing an event is not refused.
- **Sync on the same camera** takes the tried move into Sync by hand as its try. **Sync on another camera** is refused the same way.
- **Leaving the page** with a move tried makes the browser ask before it goes, in the browser's own words; what was tried goes with the page. Deleting the Incident does not ask twice.
- **A picture that leaves the Wall** (swapped out, or parked) drops its try and says "Not kept: BWC-2 is where it was."
- **A camera placed afresh meanwhile** (by somebody else, or from the Sync sheet) drops the try and says so.

### What it changes in the chapters in force

- **Chapter 10.** The bar of a camera with a tried move is dragged, as above. The rule that a move leaving less than two seconds in common is not taken stays Sync by hand's own: it judges a pair, and a move under a picture has no pair. Everything else of chapter 10 stands.
- **Phase 6 chapter 1 and Phase 8 chapter 2.** Add cameras is no longer a dialog; it is the tray. Videos join one at a time.
- **Phase 8 chapter 9.** The bar "as it will read with the ticked cameras in" went with the ticks: the tray's foot says the figure as it stands, and the Cameras tab keeps the whole bar. The app still answers the preview the dialog asked for; the page no longer asks.
- **Chapter 14.** Its first Carried line is built here.

### Settings, audit rows and the database

No setting is added or changed: an Incident holds what **Most cameras in an incident** allows, and the Wall what **Cameras on the wall** allows. No audit row is added: Keep writes the row a placing by hand wrote, adding and removing the rows they wrote. The database is unchanged.

### Left to the build, and decided

- **Several tries at once**, one per camera, since two cameras are often out together.
- **The working colour for a tried picture**, since the camera that is heard already wears the accent's outline.
- **The guard is a line and a flash, not a question**: the two answers are the two buttons already under the picture.
- **Only a tried camera's bar is dragged.** A bar that moved a camera at any touch is what chapter 10 took away.
- **A video with no clock lands at the line by a try, not by a save**: the app's guess stays what everybody else sees until the person keeps a place.
- **The tray's card is the Multiview's** (the pill at the foot of the still, Add at its top), so the two trays are one thing to learn.
- **A full Incident refuses in words** when the tray asks; the older "0 cameras added." stays for any other caller.

### Carried

- **A find box in the tray**, with chapter 14's.
- **The cameras of another Incident or of a Multiview, added together**, as the Multiview's tray has "the cameras of an incident".

### Where this differs from the drawing

- **"not synced until you keep it"**, where the drawing wrote "not placed until you keep it": the page's own pill on that camera says Not synced yet.
- **A video with no clock lands where the line stands**, as the drawing's words said; the drawing itself set it a minute before the line.
- **The tried picture is outlined in the working colour**, not the accent.
- **The tray's card** has the pill at the foot of the still and Add at its top, as the Multiview's.
- **The tray's foot line**, the full wall's line and the full Incident's refusal were not drawn.
- **Keep for a camera that was Not synced yet** ends "for everybody who opens this incident", as the other Keep does.
- **Put it back is not shown** on a camera Not synced yet until it has been moved.

### Tried before the Release

On the build PC on 2026-12-21, on the practice Incident with its real videos, at 1366 wide in the dark theme and 2560 wide in the light one, by script in the app's own browser pane.

- **Under a picture.** In Grid, 2 across each of three pictures had its foot; BWC-2 read "Synced by hand, 3 seconds earlier than its clock". Earlier twice read "2 seconds earlier than where it is kept", opened "BWC-2: tried, not kept yet.", lit its bar and moved its video from second 106 to 108. Put it back closed the box and said so.
- **The ruler and Keep.** A drag of 43 pixels to the right read "3 seconds later than where it is kept"; Keep said "BWC-2 kept 3 seconds later. It reads From its clock, for everybody who opens this incident." and the pill read Clock. At a tenth of a second, Earlier and then a drag of the lit bar on the strip read "3.1 seconds earlier"; Keep read Synced by hand.
- **In the way.** With a move tried, the E key, the Clip button and Sync on another camera each said the line and opened nothing; Sync on BWC-2 itself opened Sync by hand saying "1 s earlier than where it is kept", and Close said "Not kept: BWC-2 is where it was."
- **The tray.** Three cards, with From its clock and From its path file; Add on one said "BWC-4 added, placed from its clock. It plays in step with the others at once."; a card dragged onto BWC-1's picture joined in front of it. A picture dragged up to the tray asked the question; Cancel left it, Remove took it out and it was back in the tray.
- **No clock.** A practice video with its clock taken off showed No clock known and "15 minutes long"; added, it said so, read "No clock known. It starts at 20:27:00 until you move it" with "BWC-5: not synced until you keep it." and its bar lit; Earlier and Keep said "BWC-5 kept, starting at 20:26:59. It reads Synced by hand, for everybody who opens this incident."
- **The layouts and screens.** In Focus the foot was under the large picture only; in Side by side and the Grids under each. No sideways scroll at either width.

Not seen there, and carried by the unit tests or by the server: a hand on a mouse (every press and drag was made by script, and the browser pane was out of view, so the confirm box's answer was given by script too); the browser's own question on leaving the page; a move judged by eye and ear on real footage; seven or more cameras; and two people on one Incident at once.

Sources: the maintainer's words of 2026-12-21 quoted above; the drawing `docs/spec/mockups/phase-13-incident-line-up.html`; chapter 10 (Sync by hand) and chapter 14 (the Multiview) above; Phase 6 chapters 1, 4 and 5 (Incidents, the Wall, Sync); Phase 8 chapter 9 (One sitting); Phase 12 chapter 9 (seven or more cameras).

## 16. The Usage report, and a month by itself (v1.313.0)

On 2026-12-27, while the Endpoints page of chapter 17 was being drawn, the maintainer asked for the use of the Endpoint on the Usage page ("I also want the usage from the use as a service on that page. When we generate reports we would want to show the metrics as well"), then "what about reports?". The app made no report of its own: the one way from Usage to a report was Copy the figures. A report as a Word document was drawn at "Yes, draw it" (a real Word file from a throwaway script, and its pages in `docs/spec/mockups/phase-1-panel-endpoints.html`, the views The Usage page and The report) and accepted: "it's right, this will allow for monthly reports as well?". It did not, since the page could not show a finished month; the month's choice was put to the maintainer with the question of mailing the report on the first of the month, and the answer was "By hand only". This chapter is that report and that choice. It needs nothing of chapter 17 and can be built before it; the Endpoint's part of the page and of the report is chapter 17's and arrives with it.

### Principles

- **The report is the page.** It holds the figures the Usage page shows for the period chosen and no other. Nothing is worked out for the report alone, so the page and the document can never disagree.
- **Counts only, as chapter 3.** No Recording's name, no Case's name, no word that was said, no question that was asked, no person and no Unit.
- **By hand, and nowhere but the Admin's computer.** An Admin presses the button and a file downloads. The app mails no report, makes none by the clock and sends none anywhere.

### A month

- A fourth period on the Usage page beside This month, Last 12 months and Since the install: **A month**, with a list of the months counted, newest first, the month being lived in left out (it is This month).
- With a month chosen the page shows that month alone, and Copy the figures and Download a report give that month. The twelve bars stay the twelve months to the end of the month chosen, with its bar marked.
- **The people and the Cases are that month's own counts**, not a typical month's, and the parts of the app are that month's. The typical wait, the AI assistant's figures and what went wrong are that month's.
- **The disk is always as it stands today**, and the page and the report say so: chapter 3 keeps a level only for the month being lived in, so a past month has no disk figure of its own to show. How fast the disk grows is left out for a single month.
- A month that had ended before the first count keeps chapter 3's sentence that it may be low.

### The report

- **Download a report**, on the Usage page beside Copy the figures, for Admins alone. It downloads one Word document for the period the page is showing.
- **Its head.** The office's logo and name where the Admin set them, as the app's other Word documents; the title, "Usage: the last 12 months", "Usage: December 2026 so far", "Usage: since the install" or "Usage: November 2026"; and a table of four lines: the period's first and last day, when the figures were last counted, when the report was made and by whom, and the Release. Under it one sentence that the report is counts only.
- **Its parts, in the page's order**, each left out when the page has nothing for it: In short (the page's top figures, a line each); Hours transcribed, month by month; What was transcribed, by Recording type, with the languages and the share translated; Which parts of the app are used; The AI assistant, with Vision's own work as its sentence; chapter 17's Endpoints part, once that chapter is built and the Endpoint has ever been on; Disk, and what went wrong; and How these figures are counted, three sentences: counted nightly and kept for good, people as a number a month and never who, and made on the office's own server and sent nowhere.
- **Bars are drawn in the document itself**, a bar for each line of a table, the month so far lighter, with the figure beside it, so the page prints as it reads and no picture file is made.
- **No marking of privilege.** Every other Word document of the app carries the office's marking in its running head, because it holds a client's material. This one holds counts and is made to be handed to somebody outside the Case work, so its running head is the title alone, and its foot the page of pages and the day it was made. Drawn so and accepted on 2026-12-27.
- **The file's name**: `usage-2026-11.docx` for a month, `usage-12-months-to-2026-12-27.docx`, `usage-2026-12-so-far.docx` and `usage-since-install-2026-12-27.docx`.
- **No audit row** for the download, as for opening the page: it is no reading of anybody's work. The report names who made it.

### Words

A new glossary word, **Usage report**. Chapter 3's Copy the figures stays as it is, and gives the month when a month is chosen.

### Left to the build

- How the bars are made inside the Word file, and their length on the page. As built in v1.313.0: a bar is a shaded run of small no-break spaces in the third cell of its line of a table, 150 of them for the longest, in the accent colour, and in a lighter one for the month so far and for what the page draws grey; a table is kept whole on one page under its heading.
- The list's reach where an install has more months counted than fit a short list. As built: a drop-down list of every finished month counted, which shows the month the moment it is picked; A month by itself opens the newest finished month, and is not offered until a month has ended.

### Carried

- **The report by the clock.** Made on the first of the month and mailed to the Admins through the office's own mail was offered and declined ("By hand only"). Not to be built unless asked for.
- **A disk figure for a past month** would need chapter 3 to keep each month's level; it keeps only the newest.

Sources: the maintainer's words of 2026-12-27 quoted above; the drawing `docs/spec/mockups/phase-1-panel-endpoints.html` (The Usage page, The report); chapter 3 above; Phase 13 chapter 5 for the shapes of a Word document that reads down the page.

## 17. Endpoints: other programs send sound and get its words back (v1.314.0)

On 2026-12-21 the office's other project, GIDEON, asked in the box ledger for one transcription endpoint, so that a person could dictate into its chat box: a short sound file in, the words back, a key, and a Docker network of its own between its container and the WhisperX service. On 2026-12-27 the maintainer took it up ("let's work on the transcription endpoint for the ledger entry by the other user"), had the Fast lane's two Whisper models measured, read the nine answers and then held them: "Before writing, we will need to think about how to build turbo into the app as an endpoint that can be used for other services as well." Asked whether those run on this server only, the answer was "other machines too", and "I want endpoint control and visibility in the app". Three choices were put and each answered with the recommendation: one way in for every program, GIDEON included; a line kept for every call; and the words Endpoint and Service. The Panel page was drawn on the app's own frame (`docs/spec/mockups/phase-1-panel-endpoints.html`) and accepted ("It's right"), with the use of it on the Usage page and in the report ("yes, that's it"). Before the build the maintainer added two things, and both are in this chapter: "can we add largev3 as well? But I would want any request from another endpoint to wait last in line and gideon transcribe to always take precedence". ADR 0034 records why the app is the door.

### Principles

- **The app is the door.** A Service calls the app at the office's own address, the one the people of the office use, and the app hands the sound to the Fast lane under its own token. No other program is given a token of the WhisperX service, joins one of the app's Docker networks, or reaches a container of the app's directly. Only so can an Admin see and stop a Service from the Panel, and only so can a program on another machine call at all.
- **Gideon Transcribe always takes precedence.** An Endpoint call waits last in line: every job of the app's own on the Fast lane runs before it, whenever each arrived. The calls the app holds at once are few enough that the office's pages stay quick, and a Service that asks for too much is refused, never queued without end.
- **Nothing of the content is kept.** Not the sound, not the words, not a hint a Service sent with them: not in the database, not on disk after the call, not in a log line. What is kept is what an Admin needs to see who called, how often and how it ended.
- **A Service is a program, never a person.** It has no account and reads nothing the app holds. The Endpoint takes no field naming a person, and what a call sends beyond the fields below is ignored and kept nowhere.
- **Off until turned on, one Service at a time.** The Endpoint starts Off. Each Service is added by an Admin, with a key of its own, so that one can be paused or removed without touching another.

### The call

- **`POST /v1/audio/transcriptions`** on the app's address, over the app's own certificate, from inside the office's allowed networks as every page is. A multipart form, the common shape for speech to text, so that ordinary tools can call it with no more than the address and a key:
  - `file`, the sound: anything ffmpeg decodes, a WebM file holding Opus among them.
  - `model`, optional: `large-v3-turbo`, the quicker, which is also what a call that names none is given; or `large-v3`, the fuller. Another name is refused with the two names, never answered by a model that was not asked for.
  - `language`, optional: a two-letter code; empty means the language is detected.
  - `prompt`, optional: names and terms to listen for, passed on as the service's vocabulary and kept nowhere.
  - `response_format`, optional: `json` (the default) or `text`.
  - Any other field is ignored.
- **The key** travels as `Authorization: Bearer`. No cookie, no sign-in page and no CSRF token are part of a call, and a signed-in person's session is no key.
- **The answer** comes in the one call, when the words are ready: `200` with `{"text": "..."}`, or the words alone for `text`. An empty sound gives empty words. There is nothing to poll and nothing to fetch later.
- **A refusal** is JSON with a short code and one plain sentence, and never a page:

  | Status | Code | When |
  | --- | --- | --- |
  | `401` | `no_key`, `wrong_key` | No key, or one the app does not know. |
  | `403` | `service_paused` | The Service is paused. |
  | `403` | `wrong_place` | The call came from a machine the Service may not call from. |
  | `400` | `wrong_model`, `wrong_language`, `not_sound`, `too_long` | A model other than the Endpoint's two, a language code the service does not know, a file that holds no sound, or sound over the longest allowed. |
  | `413` | `too_large` | A file over the largest allowed. |
  | `429` | `too_many` | Over the Service's calls a minute; `Retry-After` says when. |
  | `503` | `busy` | The words were not ready in time, or the app is holding as many calls as it may; `Retry-After` is set and the sound is dropped. |
  | `503` | `endpoint_off`, `maintenance`, `not_available` | The Endpoint is Off, a Maintenance window is open, or the Fast lane is down or not installed. |

- **The checks run cheapest first**: the Endpoint on, the key, the Service's state, the place, the calls a minute and the size, and only then is the sound read. A call that fails an early check costs the server nothing.

### How a call is answered

- The app keeps the sound in its scratch folder for the length of the call and no longer, and submits it to the Fast lane's copy of the WhisperX service under the app's own token, with the model asked for, the language and vocabulary given, and the lowest priority there is. It waits, takes the words, deletes the job and its result at once, deletes the sound, and answers.
- **Last in line.** The service runs one job at a time on the lane and takes the highest priority first. Every job of the app's own is given a higher priority than any Endpoint call, so a call that is waiting stands behind all of the app's work, the work that arrives after it included; among themselves calls run in the order they came. One thing is not done: a call already being written when the app's work arrives is finished and not cut off. It is a sound file of minutes at most and takes seconds, and cutting it off would cost the lane a reload of its model, which is slower than letting it end.
- **Two models; the office's own choices untouched.** The Panel's Whisper model for Live recordings and everything under Transcription defaults stay as they are, and a Service's choice of model changes nothing for the office's people. The lane holds one model at a time and changes in about a second when a job asks for the other (measured on the office's server on 2026-12-27: 0.7 to 0.9 seconds to load turbo, 1.1 to 1.4 to load `large-v3`, 0.4 for a call with its model loaded). So a Live recording that follows a call for the other model begins about a second later, and a call for the model the office's Live recordings use changes nothing at all.
- **Give up after** the office's limit (30 seconds as shipped), counted from the call's arrival. A call not answered by then is told `busy`, its job cancelled and its sound deleted.
- **Calls held at once.** The web tier answers the office's pages with a fixed number of workers. The app holds only so many Endpoint calls at a time, a share of that tier that leaves the pages theirs; one more is told `busy` at once. The number is the build's, from the tier's size.
- **Length** is measured before the sound is transcribed, and a file over the longest allowed is refused without being written.
- Where the Fast lane is not installed the Endpoint cannot be turned on, and the page says so with the one command that adds the lane.

### Services and their keys

- **A Service** has a name (unique, up to 60 characters), what it is for (optional, for the next Admin), where it may call from, its calls a minute, and optionally a longest sound file and a largest file below the office's. It is On or Paused.
- **Its key** is made by the app, long and random, and shown once, on the page that follows Add a service or Replace the key. The app keeps a fingerprint of it and not the key, so nobody, an Admin included, can read a key back out of the app or its Backups; a lost key is replaced, never looked up. The page tells the Admin to hand it over through the office's password manager and never by mail or chat.
- **Replace the key** makes a second key and shows it once. The first goes on working until an Admin presses **End the old key**, so nothing stops while the Service is given the new one; the page says an old key is still working for as long as it is. A Service has at most two keys.
- **Where it calls from** is one or more addresses or ranges, checked against the address the front door reports, the same one the audit log uses. Empty means any machine inside the office's allowed networks. A right key from a wrong place is refused and written in the record of calls.
- **Pause** refuses the Service's calls from the next one and keeps its key; **Resume** undoes it. **Remove** ends its keys at once; its past calls keep its name in the record and in the Usage counts.
- **Calls a minute** (30 as shipped, 1 to 600) is the Service's own. Over it, calls are refused with `too_many` until the minute has passed.

### The Endpoints page

- **Endpoints**, in the Panel's menu after Users, for Admins alone. Opening it writes no audit row, as no Panel page does.
- **The Endpoint's card**: On or Off with the one switch; the address to give a Service, with Copy; the two models and whether the Fast lane is ready; whose turn it is ("Gideon Transcribe's own work always goes first. A service's call waits last in line, behind everything of yours."); and the office's limits, set there: **Longest sound file** (5 minutes as shipped, 1 to 30), **Largest file** (25 MB, 1 to 50; the front door carries no more than 64 MB to a page of the app) and **Give up after** (30 seconds, 5 to 120). Off refuses every call and keeps every key and figure.
- **Five figures**: the calls today and how many were answered; the calls in the last 30 days; the typical answer and the longest; the calls refused in 30 days with the commonest reason; and the calls with no key or a wrong key, with the last one's day and machine.
- **The Services**, a line each: the name and what it is for, On or Paused, the last call, the calls today and in 30 days, and how many were refused. Pressing one opens its details beside the list (sliding in from the right on a narrower screen, as the Users page does): about it, its last 30 days, its latest calls, its limits, and Pause or Resume, Replace the key, Change where it calls from and Remove, each said in one line and each applying at once.
- **Add a service**: the name, what it is for, where it calls from and its calls a minute; then the key, once.
- **Every call**: the record of calls, newest first, with Refused only. **Month by month** opens the Usage page. **Changes to this page** opens the Audit log at the Endpoints' rows.
- The words on the page are the drawing's, shown and accepted on 2026-12-27.

### What is kept

- **The record of calls**: a line for each Endpoint call for 90 days. When; the Service, or none where the key was missing or wrong; the machine it came from; the model asked for; how long the sound was and how big the file; how long the answer took; and how it ended, the refusal's code among the endings. Never the sound, the words, the hint or the file's name. The night's work deletes a line 90 days old.
- **Wrong keys cannot fill the record.** Calls with no key or a wrong key from one machine are written as one line a minute with their number.
- **The audit log** has a row for every change made on the page and who made it: the Endpoint turned on or off, a limit moved, a Service added, paused, resumed or removed, a key replaced or an old key ended, a place changed. A call writes no audit row: the audit log is the record of what the office's people did, and thousands of calls a day would bury it.
- **Logs** carry what the record of calls carries and no more.
- **The WhisperX service** keeps what its contract says of every job: a line of numbers for 30 days and nothing of the content.

### Usage, and the report

- Chapter 3's nightly count gains the Endpoint's numbers for the month: for each Service by name, the calls, how many were answered, how many refused and why, the sound sent, the typical answer, and the calls by model; and the calls that belonged to no Service. Counted from the record of calls, kept for the life of the install, and never going down, so the record's 90 days change no past month.
- **A Service is named** on the Usage page and in the report. Chapter 3 names no person and no Unit; a Service is a program an Admin added, and its name says nothing of anybody's work. A Service that was removed keeps its count under its name.
- **The Usage page** gains two cards: the calls from Services month by month, and Endpoints by Service, with the sound sent, the typical answer and the share refused. Copy the figures gains one line beginning "Endpoints:". Shown only once the Endpoint has ever been on.
- **The Usage report** of chapter 16 gains the part Endpoints: the calls, the sound, the typical answer and the refusals; a line for each Service; and the calls month by month.

### The settings

Four, on the Endpoints page and nowhere else, entered in the settings catalogue at the build: the Endpoint (Off as shipped), Longest sound file, Largest file and Give up after. The record's 90 days and the calls held at once are not settings.

### GIDEON

- GIDEON is a Service like any other. Its request for a Docker network of its own between the two projects is answered with this door: its container calls the app's address with a key the office's operator hands over, and is seen, limited and stopped on the same page as every other Service. The shared engine stays the one coupling between the two projects at the level of Docker (ADR 0003, ADR 0034).
- What the Endpoint asks of the shared server is in the box ledger, in the entry that answers GIDEON's nine lines.

### Left to the build

- The key's length and form, and how its fingerprint is made, within the rule that a key cannot be read back. As built in v1.314.0: `gte_` followed by 43 characters drawn from 32 random bytes; the fingerprint is the key's SHA-256, which is what the app keeps and looks a call's key up by.
- How many calls the app holds at once, from the size of the web tier. The priorities themselves, within the rule that every job of the app's own on the Fast lane is above every Endpoint call. As built: a quarter of the web tier's threads, never fewer than one or more than eight, which is four as shipped (four workers of four threads); the places are counted in the database, so they hold across the workers and a worker that dies gives its place back. An Endpoint call asks priority 0. Every job of the app's own on the Fast lane asks at least 1, whatever it was given (a Live recording asks 90 or 100 as before); the batch service's line is not the Endpoint's and its uploads keep 0.
- How the length of the sound is measured before it is transcribed. As built: the app's ffmpeg decodes the file to the WAV the service is sent (16 kHz, one channel), stopping one second past the longest allowed, and the WAV is measured. A browser's WebM states no length of its own, so the file's own claim is never used. A file ffmpeg cannot decode is `not_sound`; a sound of no length is answered with empty words and the service is not asked.
- Whether the app waits on the service by asking again at short intervals or the service gains a way to answer in one call; the second changes the service's contract and is written there first. As built: the app asks again, every 0.15 seconds for the first three seconds and every 0.4 after. The service's contract is unchanged.
- What `Retry-After` says for `busy` and for `too_many`. As built: 5 seconds for `busy` and for `not_available`; for `too_many` the seconds until the Service's minute has room again, 1 to 60; 300 for `maintenance`; none for `endpoint_off`.

### Decided at the build

- **A refusal's shape** is `{"error": {"code": "...", "message": "..."}}`, the message one sentence. Anything but `POST` is answered `405` with the code `post_only` and writes no line. A `response_format` other than `text` is answered as `json`.
- **The language codes** are Whisper's 98 two-letter codes, held in the app and checked against the service's own list; the service's two three-letter codes are not taken, the field being two letters.
- **The hint** (`prompt`) is split at commas and new lines into names and terms, 200 at most.
- **Calls a minute** are counted from the record's last 60 seconds. A call refused as over, paused, from a wrong place, or while the Endpoint was off or a Maintenance window open does not count against the Service. A call in hand is counted when it ends, so a Service can pass its figure by no more than the calls held at once.
- **A line of no Service**, whatever its ending, is one line a minute for a machine with its number; the chapter names the two endings this is for.
- **A line that ended as too long or too large** keeps the limit it was over, so the page says "over 5 minutes" truly after the limit is moved.
- **The day the Endpoint was first turned on** is kept, for the Usage page's note and for showing the Usage cards at all.
- **Left behind.** The job and its result are deleted whatever happened, and so is the sound. A job the service took while its answer to the app was lost is found by the call's own reference and deleted. Each hour the app deletes any call's sound older than ten minutes and any call's job older than ten minutes on the lane, unread, which covers a web process killed part way.
- **A full disk** while the sound is decoded is `not_available`, the server's trouble, and not `not_sound`.
- **The audit rows** all begin "Endpoint" (Endpoint turned on, Endpoint turned off, Endpoint limit changed, Endpoint service added, paused, resumed and removed, Endpoint key replaced, Endpoint old key ended, Endpoint service place changed, Endpoint service limits changed), so Changes to this page finds them with one filter. A key is in no row.
- **A Service's own limits** can be changed after it is added, in its details, with a row; the chapter gives them to a Service and the drawing shows them.
- **Words for states the drawing did not show** (the Fast lane not installed, two keys, an empty list, the endings of the record's other codes) were written in the drawing's voice and shown to the maintainer before the push.

### Said, and built as specified

- **A Service over its calls a minute writes a line for each refused call.** The chapter folds only the calls of no Service into a line a minute. A Service that asks many times a second would write that many lines for 90 days; they are small, and the Admin can pause it. Folding them the same way is one change if it is ever wanted.

### Carried

- **A second Endpoint** (translation to English, or a longer file with speakers) is not specified; the page's name is in the plural for it.
- **Qwen3-ASR at the Endpoint**, and words with their times in the answer, only if a Service needs them. Qwen3-ASR stands behind the uploads' line, where a call would wait behind an hour's Recording.
- **A model allowed Service by Service** (this one turbo only, that one either), only if an Admin asks for it.
- **A Service's key that ends by itself** after a set time, and a warning when an old key has gone on working for weeks.

Sources: GIDEON's entry of 2026-12-21 in `docs/box-ledger.md` and this project's answer of 2026-12-27; the maintainer's words of 2026-12-27 quoted above; the drawing `docs/spec/mockups/phase-1-panel-endpoints.html`; the measurements of 2026-12-27 on the office's server (counts and times only); `docs/whisperx-api.md` (tokens, the Fast lane, priority, limits and retention); ADR 0003 and ADR 0034; chapter 3 (Usage) and chapter 16 above; Phase 3 for the Fast lane and Live recordings; the maintainer's "Build it" of 2026-12-27.

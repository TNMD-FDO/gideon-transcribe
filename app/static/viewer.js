// The viewer: play one recording and read, search, correct, and mark its
// transcript.
//
// The transcript is the page. Everything else is here to serve reading it, so
// the transcript is the only thing that scrolls in Follow mode, and every
// control is reachable from the keyboard without leaving it.
//
// This file owns the player, the timeline, the transcript, the speakers, the
// search, and the keyboard. The clip tool lives in clip-tool.js and talks to
// this one through window.CLIPS.

(function () {
  "use strict";

  var player = document.getElementById("player");
  var column = document.getElementById("transcript");
  var canvas = document.getElementById("waveform");
  var timeline = document.getElementById("timeline");

  var segments = [];
  // The notes where nothing was said (v1.99.0): kept at a moment, shown
  // between the lines and never one of them.
  var momentNotes = [];
  var wordTiming = false;
  // The English or the words as spoken (ADR 0026, v1.162.0): one text at a
  // time, the English by default, remembered in the browser as the tab is.
  var textMode = "english";
  var translationState = null;
  try {
    if (window.localStorage.getItem("text") === "spoken") { textMode = "spoken"; }
  } catch (ignored) { /* the English then, as always */ }
  function shownText(segment) {
    return (textMode === "english" && segment.english) ? segment.english : (segment.text || "");
  }
  var here = -1;
  var colours = {};
  // The Call system's name (ADR 0021): its rows are drawn in grey italics.
  var systemNames = {};
  var peaks = null;
  var duration = 0;
  var following = true;
  var paused = false;
  // Hold still while a speaker picker is open (v1.142.1): a sample played
  // from the picker seeks the player, and following had scrolled the page to
  // that line, taking the row being judged and the picker with it. The
  // picker says when it opens and closes; while it is open nothing scrolls,
  // and when it closes the page returns to the line in hand.
  var holding = false;
  var holdRow = null;
  document.addEventListener("picker-open", function (event) {
    holding = true;
    holdRow = event.detail && event.detail.anchor ? event.detail.anchor : null;
    // The line the list is about (v1.260.1): the list floats in front, so
    // the line itself says which one is in hand.
    if (holdRow) { holdRow.classList.add("in-hand"); }
  });
  document.addEventListener("picker-close", function (event) {
    holding = false;
    // Correct multiple lines (v1.283.0): the box closed and nothing of the
    // flow follows it, so the ticks go.
    if (correcting && !(event.detail && event.detail.handover)) { stopCorrecting(); }
    // Naming line by line (v1.284.0): the box closed, so nothing is given.
    if (walking && !(event.detail && event.detail.handover)) { stopWalking(); }
    if (holdRow) { holdRow.classList.remove("in-hand"); }
    // A list that floated moved nothing, so the transcript stays where it is.
    var floated = event.detail && event.detail.floated;
    if (!floated && holdRow && holdRow.isConnected) { holdRow.scrollIntoView({ block: "center", behavior: "smooth" }); }
    holdRow = null;
  });
  var matches = [];
  var atMatch = -1;

  var stored = document.getElementById("speaker-colours");
  if (stored) {
    JSON.parse(stored.textContent).forEach(function (one) {
      colours[one.name] = one.colour;
      if (one.system) { systemNames[one.name] = true; }
    });
  }

  function clock(seconds) {
    var whole = Math.max(0, Math.floor(seconds || 0));
    var minutes = Math.floor(whole / 60);
    var rest = whole % 60;
    if (minutes >= 60) {
      return Math.floor(minutes / 60) + ":" +
        String(minutes % 60).padStart(2, "0") + ":" +
        String(rest).padStart(2, "0");
    }
    return minutes + ":" + String(rest).padStart(2, "0");
  }

  function escape(text) {
    return String(text === undefined || text === null ? "" : text)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;").replace(/'/g, "&#39;");
  }

  function ink(name) {
    // A token, or a "var(--token)" as the page writes a speaker's colour.
    var token = String(name).replace("var(", "").replace(")", "").trim();
    return window.getComputedStyle(document.documentElement)
      .getPropertyValue(token).trim();
  }

  // What the rest of the page may ask this one for.
  // A sprite icon from a script, the same one the {% icon %} tag draws.
  function icon(name) {
    return "<svg class='i' aria-hidden='true' focusable='false'><use href='#i-" + name + "'></use></svg>";
  }
  window.VIEWER.icon = icon;
  window.VIEWER.clock = clock;
  window.VIEWER.at = function () { return player ? player.currentTime : 0; };
  window.VIEWER.currentSegment = function () {
    return here >= 0 ? segments[here] : null;
  };
  // A media element that will not jump about says nothing about it: the
  // assignment to currentTime is accepted and ignored, and a person clicking
  // the timeline is left to guess. Every seek is watched, and one that does
  // not take is reported in the same line the player's other troubles use.
  var seekWatch = null;

  function withinSeekable(seconds) {
    // A media element that cannot be jumped about in does not report no
    // ranges: it reports one range of nothing, from zero to zero. Asking
    // whether the wanted moment is inside a range covers both, and covers a
    // file only partly answered for as well.
    var ranges = player ? player.seekable : null;
    if (!ranges || !ranges.length) { return false; }
    for (var n = 0; n < ranges.length; n += 1) {
      if (seconds >= ranges.start(n) && seconds <= ranges.end(n)) { return true; }
    }
    return false;
  }

  window.VIEWER.seek = function (seconds) {
    if (!player) { return; }
    var wanted = Math.max(0, seconds);

    if (seekWatch) { window.clearTimeout(seekWatch); }
    player.currentTime = wanted;
    var armed = Date.now();
    var looks = 0;
    function watch() {
      seekWatch = null;
      var elapsed = (Date.now() - armed) / 1000;
      if (Math.abs(player.currentTime - wanted) < 1.5) { return; }
      // Landed and playing on from there since: a citation clicked from a
      // chat seeks and plays at once, and five seconds of playback is not a
      // jump that failed (v1.87.3).
      if (!player.paused && player.currentTime >= wanted - 1.5
          && player.currentTime <= wanted + elapsed + 1.5) { return; }
      // Nothing of the file has arrived yet: the browser keeps the wanted
      // time as the place to start and goes there when the file's index
      // comes, so this is a slow file over a slow link, not a fault. Look
      // again, for up to a minute, before saying anything.
      if (player.readyState === 0) {
        if (looks < 11) {
          looks += 1;
          seekWatch = window.setTimeout(watch, 5000);
          return;
        }
        window.VIEWER.sayTrouble(
          "This recording is still loading: nothing of the file has arrived " +
          "after a minute. It will jump to that point when it does."
        );
        return;
      }

      if (!withinSeekable(wanted)) {
        window.VIEWER.sayTrouble(
          "This recording cannot be jumped about in: the browser cannot " +
          "reach that part of the file. It still plays from where it is."
        );
        return;
      }

      // The one bit that says where to look. Still seeking after five
      // seconds means the browser asked and is waiting, so the file or the
      // server is not answering for that part. Not seeking means it decided
      // straight away that it could not, which is the file's own shape.
      if (player.seeking) {
        window.VIEWER.sayTrouble(
          "This recording is taking a long time to jump to that point: the " +
          "server has not answered for that part of the file. It still " +
          "plays from where it is."
        );
        return;
      }
      window.VIEWER.sayTrouble(
        "This recording will not jump to that point: the browser gave up at " +
        "once, which means the file itself cannot be jumped about in. It " +
        "still plays from where it is. Process again remakes the playback " +
        "copy."
      );
    }
    seekWatch = window.setTimeout(watch, 5000);

    // Going somewhere on purpose is asking to watch from there, so a follow
    // that was paused for reading comes back rather than leaving the
    // transcript behind at the place that was just left.
    if (window.VIEWER.resumeFollowing) { window.VIEWER.resumeFollowing(wanted); }
  };
  window.VIEWER.play = function () { if (player) { player.play(); } };
  window.VIEWER.pause = function () { if (player) { player.pause(); } };
  // A stretch played on its own (v1.142.2): a sample from the speaker
  // picker plays from its start and pauses at its end, as the Speakers
  // page's samples do, instead of the recording running on from there.
  var stopAt = null;
  window.VIEWER.playRange = function (start, end) {
    if (!player) { return; }
    window.VIEWER.seek(start);
    stopAt = end;
    player.play();
  };
  if (player) {
    player.addEventListener("timeupdate", function () {
      if (stopAt !== null && player.currentTime >= stopAt) { stopAt = null; player.pause(); }
    });
  }
  window.VIEWER.segments = function () { return segments; };
  // A citation clicked: the transcript scrolls to the line that starts in
  // that second and lights it for a moment, so the eye lands where the ear does.
  window.VIEWER.showSegment = function (seconds) {
    if (!column) { return; }
    if (window.VIEWER.openTab) { window.VIEWER.openTab("transcript"); }
    var index = -1;
    segments.some(function (segment, n) {
      if (Math.floor(segment.start) === Math.floor(seconds)) { index = n; return true; }
      return false;
    });
    if (index < 0) { return; }
    var row = column.children[index];
    if (!row) { return; }
    row.scrollIntoView({ block: "center", behavior: "smooth" });
    row.classList.add("lit");
    window.setTimeout(function () { row.classList.remove("lit"); }, 2400);
  };
  window.VIEWER.length = function () { return duration; };
  window.VIEWER.redraw = function () { drawTimeline(); };

  // The transcript ------------------------------------------------------------

  // One row of the transcript (v1.132.0: a correction or a note replaces
  // its own row rather than building every row again, which froze the tab
  // for seconds on a long transcript).
  function buildRow(segment, index) {
      var row = document.createElement("li");
      row.className = "seg";
      row.dataset.index = index;
      if (segment.speaker) {
        row.style.setProperty("--speaker", colours[segment.speaker] || "");
        row.style.borderLeftColor = colours[segment.speaker] || "transparent";
        if (systemNames[segment.speaker]) { row.classList.add("system"); }
      }

      var when = document.createElement("button");
      when.type = "button";
      when.className = "t";
      when.textContent = clock(segment.start);
      when.title = "Play from here";

      var body = document.createElement("div");
      body.className = "words";

      var who = document.createElement("div");
      who.className = "who";
      // A speaker's second line in a row leaves the name column blank.
      if (index > 0 && segments[index - 1].speaker === segment.speaker) {
        row.classList.add("cont");
      }
      var actions = document.createElement("span");
      actions.className = "actions";

      var editButton = document.createElement("button");
      editButton.type = "button";
      editButton.className = "ghost tiny edit-row";
      editButton.title = "Correct this segment (E)";
      editButton.innerHTML = icon("correct") + "<span class='w'> edit</span>";
      actions.appendChild(editButton);

      // The speaker picker on the line (v1.142.0). Since v1.260.0 the button
      // asks who the whole speaker is, as the name on the line and the chip
      // above do; one line alone is a link at the foot of that list.
      if (window.Picker && segment.speaker) {
        var speakerButton = document.createElement("button");
        speakerButton.type = "button";
        speakerButton.className = "ghost tiny speaker-row";
        speakerButton.title = systemNames[segment.speaker] ? "Give this line to a speaker" : "Say who this speaker is";
        speakerButton.innerHTML = icon("person") + "<span class='w'> speaker</span>";
        actions.appendChild(speakerButton);
      }

      // A note on the line (Phase 8 chapter 2), beside edit and clip start.
      var noteButton = document.createElement("button");
      noteButton.type = "button";
      noteButton.className = "ghost tiny note-row";
      noteButton.title = segment.note ? "Change the note on this line (N)" : "A note on this line (N)";
      noteButton.innerHTML = icon("note") + "<span class='w'> note</span>";
      actions.appendChild(noteButton);

      // Where the camera was when this was said (Phase 12 chapter 4), from
      // its path file: a fix or none, and the other cameras by distance.
      if (window.VIEWER.hasPath) {
        var whereButton = document.createElement("button");
        whereButton.type = "button";
        whereButton.className = "ghost tiny where-row";
        whereButton.title = "Where the camera was when this was said, and who was near";
        whereButton.innerHTML = icon("map") + "<span class='w'> where</span>";
        actions.appendChild(whereButton);
      }

      if (window.VIEWER.clips) {
        var clipButton = document.createElement("button");
        clipButton.type = "button";
        clipButton.className = "ghost tiny clip-row";
        clipButton.title = "Mark where a clip starts, then where it ends";
        var first = document.createElement("span");
        first.className = "step-start";
        first.textContent = "clip start";
        var second = document.createElement("span");
        second.className = "step-end";
        second.textContent = "clip end";
        clipButton.appendChild(first);
        clipButton.appendChild(second);
        actions.appendChild(clipButton);
      }

      // The name line is always there, because it carries the row's own
      // controls even when there is no speaker to name.
      var name = document.createElement("span");
      name.className = "name";
      name.textContent = segment.speaker || "";
      // Pressed, it asks who the speaker is (v1.260.0).
      if (window.Picker && segment.speaker && !systemNames[segment.speaker]) {
        name.classList.add("who-is");
        name.title = "Say who this speaker is";
        name.setAttribute("role", "button");
      }
      if (segment.corrected) {
        var mark = document.createElement("span");
        mark.className = "corrected-mark";
        mark.title = "Corrected by staff";
        mark.innerHTML = icon("corrected");
        name.appendChild(mark);
      }
      who.appendChild(name);
      // The pills (a suggested name, a Camera? cue) go over the words, in
      // the words' column, where there is room for them.
      var tags = document.createElement("span");
      tags.className = "tags";
      body.appendChild(tags);
      // The clock verdict (ADR 0022, v1.151.0): a dotted rule down a marked
      // block and, on its first line, one pill with the bound and the clock
      // the audio suggests. Nothing moves; play runs on past the hole.
      if (segment.clock && segment.clock.retimed) {
        // Re-read (ADR 0023, v1.152.0): the audio placed this line again.
        row.classList.add("retimed");
        when.title = "The clock of this line was re-read against the audio; it was " + clock(segment.clock.was);
        if (segment.clock.head) {
          var done = document.createElement("span");
          done.className = "pill small ok clock-pill";
          done.title = "The recogniser had placed this block early; the audio was read again and the lines now carry the time their words were heard";
          done.textContent = "clock re-read · was " + clock(segment.clock.was);
          tags.appendChild(done);
        }
      } else if (segment.clock) {
        row.classList.add("unsure");
        when.title = "Play from here; the clock of this line may be off by up to " + Math.round(segment.clock.bound) + " s";
        if (segment.clock.head) {
          var pill = document.createElement("span");
          pill.className = "pill small warn clock-pill";
          // Quiet on the page (v1.159.1, the maintainer's ask): two words,
          // the numbers and the reason in the hover and on the Details tab.
          pill.title = "This line's time may be off by up to " + Math.round(segment.clock.bound) + " s; heard about " + clock(segment.clock.about) + ". " + (segment.clock.unplaced
            ? "The recogniser placed this block before where it is heard; the audio was read again, but these words were not found by the re-read."
            : "The recogniser placed this block before where it is heard; the audio has speech in the gap after it.");
          pill.textContent = "time uncertain";
          tags.appendChild(pill);
        }
      }

      // Doubtful words (v1.279.0), only on a Recording whose audio the
      // recogniser could not follow. Unclear audio: a dotted rule down the
      // piece and the words on its first line. A Repeat: the line says how
      // many times its words were written. The reason first, then what it
      // means for the reader; the rest in the hover.
      if (segment.doubt && segment.doubt.unclear) {
        row.classList.add("unclear");
        if (!segment.clock) {
          when.title = "Play from here; the audio was not clear and these words are uncertain";
        }
        if (segment.doubt.head) {
          var unclearPill = document.createElement("span");
          unclearPill.className = "pill small warn doubt-pill";
          unclearPill.title = "The audio here was not clear enough for the recogniser to be sure of these words. This happens over music or noise. Listen before relying on them.";
          unclearPill.textContent = "audio not clear, words uncertain";
          tags.appendChild(unclearPill);
        }
      }
      if (segment.doubt && segment.doubt.repeated >= 2) {
        var repeatPill = document.createElement("span");
        repeatPill.className = "pill small warn doubt-pill";
        repeatPill.title = "The recogniser wrote these words " + segment.doubt.repeated + " times in a row. That is usually the recogniser stuck on music or noise, not somebody speaking. They are shown once here.";
        repeatPill.textContent = "repeated " + segment.doubt.repeated + " times, shown once";
        tags.appendChild(repeatPill);
      }

      // A line whose English is still to be written (ADR 0026) reads as
      // the words as spoken meanwhile, and says so on the English side.
      if (textMode === "english" && segment.awaits && translationState && translationState.by_engine) {
        // A line the last run left out says so (v1.256.0): "English to
        // follow" promises a run, and none is working on it.
        var leftOut = !!translationState.left;
        var awaiting = document.createElement("span");
        awaiting.className = leftOut ? "pill tiny danger" : "pill tiny";
        awaiting.textContent = leftOut ? "No English" : "English to follow";
        awaiting.title = leftOut
          ? "The language model gave no English for this line; these are the words as spoken. Try these lines again, above the transcript, asks for it once more."
          : "The chat engine has not written this line's English yet; these are the words as spoken.";
        tags.appendChild(awaiting);
      } else if (textMode === "spoken" && segment.language && !segment.english && segment.language.indexOf("en") === 0 && translationState && translationState.by_engine) {
        var inEnglish = document.createElement("span");
        inEnglish.className = "pill tiny";
        inEnglish.textContent = "en";
        inEnglish.title = "Said in English; there is no other text.";
        tags.appendChild(inEnglish);
      }

      var said = document.createElement("p");
      said.className = "txt";
      said.innerHTML = wordsOf(segment);
      body.appendChild(said);
      // The office's note under the words, whole, with the writer and the date.
      if (segment.note) { body.appendChild(noteLine(segment)); }

      row.appendChild(when);
      row.appendChild(who);
      row.appendChild(body);
      // Its own column, so the buttons never sit over the words.
      row.appendChild(actions);
      // The notes kept at moments between this line and the next, each in a
      // row of its own in the transcript's columns (v1.99.1: it sat under
      // the line's words and read as that line's note). Those before the
      // first line sit over it. They are drawn inside the line's row so
      // the rows and the lines stay one to one.
      notesOf(segment, index).forEach(function (one) {
        var box = momentNote(one);
        if (one.at < segment.start) { box.classList.add("over"); row.insertBefore(box, row.firstChild); return; }
        row.appendChild(box);
      });
      // Kept beside the row (v1.134.0): the words lowered once for Find, and
      // what the row was built from, so a reload can leave it alone.
      // Both texts (ADR 0026), so Find reads the English and the words as
      // spoken alike.
      row.lowered = ((segment.text || "") + "\u0001" + (segment.english || "")).toLowerCase();
      row.signature = signatureOf(segment, index);
      row.marked = false;
      return row;
  }

  // The notes kept at moments that sit in this row: from this line to the
  // next, and over the first line those before it.
  function notesOf(segment, index) {
    var next = segments[index + 1];
    return momentNotes.filter(function (one) {
      if (one.at < segment.start) { return index === 0; }
      return !next || one.at < next.start;
    });
  }

  // What a row is built from, as one string (v1.134.0): a reload that finds
  // the same string for a row leaves the row as it stands.
  function signatureOf(segment, index) {
    return [
      segment.speaker || "", colours[segment.speaker] || "", segment.text || "", wordTiming ? "w" : "",
      segment.english || "", segment.awaits ? "a" : "", (segment.awaits && translationState && translationState.left) ? "l" : "", textMode,
      segment.note || "", segment.note_by || "", segment.note_on || "", segment.corrected ? "c" : "",
      notesOf(segment, index).map(function (one) {
        return one.id + ":" + one.at + ":" + (one.note_by || "") + ":" + (one.note || "");
      }).join("|")
    ].join("\u0001");
  }

  function redrawRow(segment) {
    var index = segments.indexOf(segment);
    var old = column ? column.querySelector('li.seg[data-index="' + index + '"]') : null;
    if (index < 0 || !old) { draw(); return; }
    old.replaceWith(buildRow(segment, index));
    tintRange();
    if (clipStartsAt !== null) { showsStart(clipStartsAt); }
    document.dispatchEvent(new Event("transcript-drawn"));
  }

  function draw() {
    if (!column) { return; }
    column.innerHTML = "";
    segments.forEach(function (segment, index) { column.appendChild(buildRow(segment, index)); });
    tintRange();
    // A redraw builds every row again, so a start marked before it has to be
    // put back on the row it belongs to.
    if (clipStartsAt !== null) { showsStart(clipStartsAt); }
    if (correcting) { markTicks(); }
    // The AI assistant puts its suggestion pills on the rows after they exist.
    document.dispatchEvent(new Event("transcript-drawn"));
  }

  // After a reload with as many lines as before (v1.134.0), only the rows
  // whose line changed are built again: a name given in the Speakers window
  // touches some rows of thousands, and draw() rebuilt every one.
  function redrawChanged() {
    var changed = 0;
    Array.prototype.forEach.call(column.children, function (row, index) {
      if (row.signature === signatureOf(segments[index], index)) { return; }
      row.replaceWith(buildRow(segments[index], index));
      changed += 1;
    });
    if (!changed) { return; }
    tintRange();
    if (clipStartsAt !== null) { showsStart(clipStartsAt); }
    if (correcting) { markTicks(); }
    document.dispatchEvent(new Event("transcript-drawn"));
  }

  function noteHead(segment) {
    return "Note" + (segment.note_by ? ", " + segment.note_by : "") + (segment.note_on ? ", " + segment.note_on : "") + (segment.note_from ? " · " + segment.note_from : "");
  }

  // A note where nothing was said: its own time, its writer, its words, and
  // that nothing was said there. Its time plays from the moment.
  function momentNote(one) {
    var box = document.createElement("div");
    box.className = "moment-note";
    box.dataset.moment = one.id;
    var when = document.createElement("a");
    when.href = "#";
    when.className = "mt";
    when.textContent = clock(one.at);
    when.title = "Play from here";
    // Where a speaker's name goes: that it is a note, and whose.
    var head = document.createElement("span");
    head.className = "mwho";
    head.textContent = "Note" + (one.note_by ? ", " + one.note_by : "") + (one.note_from ? " · " + one.note_from : "");
    head.title = one.note_on ? "Written " + one.note_on : "";
    var said = document.createElement("span");
    said.className = "mtxt";
    said.textContent = one.note;
    var acts = document.createElement("span");
    acts.className = "macts";
    acts.innerHTML = "<button type='button' class='ghost tiny' data-moment-act='edit'>edit</button> <button type='button' class='ghost tiny' data-moment-act='remove'>remove</button>";
    box.appendChild(when);
    box.appendChild(head);
    box.appendChild(said);
    box.appendChild(acts);
    return box;
  }

  function momentById(id) {
    var found = null;
    momentNotes.some(function (one) { if (one.id === id) { found = one; return true; } return false; });
    return found;
  }

  function sendMoment(one, words) {
    return fetch("/recording/" + window.VIEWER.recording + "/note-at", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-CSRFToken": cookie("csrftoken") },
      body: JSON.stringify({ id: one.id, note: words })
    }).then(function (answer) { return answer.json().then(function (told) { return { ok: answer.ok, told: told }; }); })
      .then(function (got) {
        if (!got.ok || !got.told.saved) {
          UI.toast(got.told.error || "That note was not saved.", { problem: true, icon: "warning" });
          return false;
        }
        var kept = got.told.moment;
        momentNotes = momentNotes.filter(function (other) { return other.id !== one.id; });
        if (kept.id !== null && kept.note) { momentNotes.push(kept); momentNotes.sort(function (a, b) { return a.at - b.at; }); }
        // The one row that holds the moment is built again (v1.134.0), not
        // every row: a note on a two-hour recording rebuilt thousands.
        var rowAt = segments.length ? Math.max(0, at(one.at)) : -1;
        if (rowAt < 0) { draw(); } else { redrawRow(segments[rowAt]); }
        if (search && search.value.trim()) { look(); }
        UI.toast(kept.note ? "Note saved." : "Note removed.", { icon: "ok" });
        return true;
      })
      .catch(function () { UI.toast("That note was not saved. Try again.", { problem: true, icon: "warning" }); return false; });
  }

  function pressedMoment(event, box) {
    var one = momentById(parseInt(box.dataset.moment, 10));
    if (!one) { return; }
    var act = event.target.closest("[data-moment-act]");
    if (event.target.closest("a.mt")) { event.preventDefault(); window.VIEWER.seek(one.at); return; }
    if (!act) { return; }
    if (act.dataset.momentAct === "remove") {
      UI.confirm({ title: "Remove this note?", body: "The note's words are kept nowhere else.", ok: "Remove", danger: true })
        .then(function (yes) { if (yes) { sendMoment(one, ""); } });
      return;
    }
    if (act.dataset.momentAct === "edit") {
      box.innerHTML = "<span class='mt'>" + clock(one.at) + "</span><span class='mwho'>Note</span><span class='mtxt'><textarea rows='3' maxlength='2000' aria-label='The note'></textarea></span>" +
        "<span class='macts'><button type='button' class='tiny primary' data-moment-act='save'>save</button> <button type='button' class='ghost tiny' data-moment-act='cancel'>cancel</button></span>";
      var area = box.querySelector("textarea");
      area.value = one.note;
      area.focus();
      return;
    }
    if (act.dataset.momentAct === "cancel") { box.replaceWith(momentNote(one)); return; }
    if (act.dataset.momentAct === "save") {
      var typed = box.querySelector("textarea").value;
      if (!typed.trim()) { UI.toast("An empty note is removed with remove.", { icon: "warning" }); return; }
      sendMoment(one, typed);
    }
  }

  function noteLine(segment) {
    var line = document.createElement("p");
    line.className = "note-line";
    line.title = "Press to change this note";
    var head = document.createElement("b");
    head.textContent = noteHead(segment) + ": ";
    line.appendChild(head);
    line.appendChild(document.createTextNode(segment.note));
    // Edit and remove beside it, as a note at a moment has (v1.99.1: removing
    // meant clearing the box and saving, which nothing on the page said).
    var acts = document.createElement("span");
    acts.className = "note-acts";
    acts.innerHTML = " <button type='button' class='ghost tiny' data-note-act='edit'>edit</button> <button type='button' class='ghost tiny' data-note-act='remove'>remove</button>";
    line.appendChild(acts);
    return line;
  }

  // A noted line's mark at the foot of the timeline (Phase 8 chapter 2),
  // which takes the Event card (chapter 11): hover it to read the note, press
  // it to go to the line. Rebuilt only when the notes or the length change.
  var noteTicksKey = "";
  function drawNoteTicks() {
    var timelineBox = document.getElementById("timeline");
    if (!timelineBox) { return; }
    var noted = duration ? (segments || []).filter(function (one) { return one.note; }) : [];
    var key = duration + "|" + noted.map(function (one) { return one.id + "@" + one.start; }).join(",");
    if (key === noteTicksKey) { return; }
    noteTicksKey = key;
    Array.prototype.forEach.call(timelineBox.querySelectorAll(".note-tick"), function (one) { one.remove(); });
    noted.forEach(function (one) {
      var tick = document.createElement("span");
      tick.className = "note-tick";
      tick.dataset.eventCard = "seg-" + one.id;
      tick.style.left = ((one.start / duration) * 100) + "%";
      timelineBox.appendChild(tick);
    });
  }

  function indexOfSegment(id) {
    for (var i = 0; i < segments.length; i += 1) { if (String(segments[i].id) === String(id)) { return i; } }
    return -1;
  }

  if (window.EVENT_CARD) {
    window.EVENT_CARD.setup({
      time: clock,
      find: function (id) {
        var index = indexOfSegment(String(id).replace(/^seg-/, ""));
        var segment = index >= 0 ? segments[index] : null;
        if (!segment || !segment.note) { return null; }
        return { id: id, at: segment.start, line: segment.note, source: "note", source_words: noteHead(segment), line_words: segment.text, note_by: segment.note_by, note_on: segment.note_on };
      },
      acts: function (ev) {
        var index = indexOfSegment(String(ev.id).replace(/^seg-/, ""));
        return [
          { words: "Go to the line", act: function () {
            var row = index >= 0 && column ? column.children[index] : null;
            if (!row) { return; }
            row.classList.add("here");
            row.scrollIntoView({ block: "center" });
            var shown = row.querySelector(".note-line");
            if (shown) { shown.classList.add("lit"); }
          } },
          { words: "Change the note", act: function () { if (index >= 0) { noteOn(index); } } }
        ];
      }
    });
  }

  function wordsOf(segment) {
    // With word timing the text is drawn word by word, so the one being said
    // can be underlined. Without it the segment is one piece: a translated
    // transcript has segment timing only, and pretending otherwise would
    // underline the wrong words.
    // The English (ADR 0026) is one piece: the word times belong to the
    // words as spoken, and underlining English words by them would lie.
    if (textMode === "english" && segment.english) {
      return escape(segment.english);
    }
    if (!wordTiming || !segment.words || !segment.words.length) {
      return escape(segment.text);
    }
    return segment.words.map(function (word, index) {
      var start = word.start === undefined ? "" : word.start;
      var end = word.end === undefined ? "" : word.end;
      return "<span class='word' data-start='" + start + "' data-end='" + end +
        "' data-index='" + index + "'>" + escape(word.word) + "</span>";
    }).join(" ");
  }

  // Following -----------------------------------------------------------------

  function at(time) {
    // The last segment that has started. A binary search, because a two-hour
    // recording is thousands of segments and this runs on every timeupdate.
    var low = 0;
    var high = segments.length - 1;
    var found = -1;
    while (low <= high) {
      var middle = (low + high) >> 1;
      if (segments[middle].start <= time) { found = middle; low = middle + 1; }
      else { high = middle - 1; }
    }
    return found;
  }

  // The follow state at the tab bar's end (v1.221.0), in place of the pill
  // that floated over the top of the words.
  var followState = document.getElementById("follow-state");
  function showFollowState() {
    if (followState) { followState.dataset.paused = paused ? "yes" : "no"; }
  }
  var followBox = document.getElementById("follow");
  var reading = document.querySelector(".read");

  function follow() {
    if (!player) { return; }
    followAt(player.currentTime);
  }

  // The rows, the playhead and the clock at a time: the player's own, or the
  // Speakers window's while that window has the sound.
  function followAt(time) {
    movePlayhead(time);

    var index = at(time);
    if (index !== here) {
      var was = column ? column.querySelector(".seg.here") : null;
      if (was) {
        was.classList.remove("here");
        // The word mark leaves with the line (v1.127.1): the loop below marks
        // words in the line in hand only, so the last word spoken of every
        // line passed had kept its mark.
        Array.prototype.forEach.call(was.querySelectorAll(".word.now"), function (word) { word.classList.remove("now"); });
      }
      var now = column ? column.children[index] : null;
      if (now) {
        now.classList.add("here");
        // Scrolled to the centre only once it has left the middle of the
        // column. Centring every new line made a column of short lines
        // creep and bounce, a glide every second or two.
        if (following && !paused && !holding && !now.querySelector("textarea") && outOfTheMiddle(now)) {
          now.scrollIntoView({ block: "center", behavior: "smooth" });
        }
      }
      here = index;
      sayNow(segments[index]);
    }

    var row = column ? column.children[here] : null;
    if (row && wordTiming) {
      var words = row.querySelectorAll(".word");
      Array.prototype.forEach.call(words, function (word) {
        var start = parseFloat(word.dataset.start);
        var end = parseFloat(word.dataset.end);
        word.classList.toggle("now", !isNaN(start) && time >= start && time <= end);
      });
    }

    document.getElementById("clock").textContent =
      clock(time) + " / " + clock((player && player.duration) || duration);
  }

  // The line being spoken, on the stage, so a person watching the picture
  // or tagging voices sees who is speaking without looking down.
  var nowLine = document.getElementById("now");
  function sayNow(segment) {
    if (!nowLine) { return; }
    var who = document.getElementById("now-who");
    var text = document.getElementById("now-text");
    var when = document.getElementById("now-clock");
    nowLine.classList.toggle("empty", !segment);
    who.textContent = segment ? (segment.speaker || "") : "";
    who.style.setProperty("--speaker", segment && segment.speaker ? (colours[segment.speaker] || "") : "");
    text.textContent = segment ? segment.text : "";
    when.textContent = segment ? clock(segment.start) : "";
  }

  function pauseFollowing() {
    if (!following || paused) { return; }
    paused = true;
    showFollowState();
  }

  // Whether a row sits outside the middle band of the column, from about a
  // fifth of the way down to about three quarters: inside it, reading is
  // comfortable and nothing moves.
  function outOfTheMiddle(row) {
    if (!reading) { return true; }
    var box = reading.getBoundingClientRect();
    var seen = row.getBoundingClientRect();
    if (!box.height) { return false; }
    return seen.top < box.top + box.height * 0.18 || seen.bottom > box.top + box.height * 0.74;
  }

  function lineIsInView() {
    // Whether the line being spoken is on the screen. Asked after a scroll,
    // not before: a wheel event is delivered before the scroll it causes.
    var row = column ? column.children[here] : null;
    if (!row || !reading) { return false; }
    var seen = row.getBoundingClientRect();
    var box = reading.getBoundingClientRect();
    return seen.top >= box.top - 1 && seen.bottom <= box.bottom + 1;
  }

  function resumeFollowing(time) {
    if (!paused) { return; }
    paused = false;
    following = true;
    if (followBox) { followBox.checked = true; }
    showFollowState();
    // The line at the time just asked for, or the player's own, not the one
    // the page last marked (v1.159.1): a click on a line seeks and resumes
    // before the player has moved, and scrolling to the marked line pulled
    // the page back to where it had just been.
    var index = typeof time === "number" ? at(time) : (player ? at(player.currentTime) : here);
    var row = column ? column.children[index] : null;
    if (row && !holding) { row.scrollIntoView({ block: "center", behavior: "smooth" }); }
  }

  if (reading) {
    // Scrolling the transcript means "let me read", and the app stops pulling
    // the page back. It cannot wait to see whether the line went off the
    // screen first, because while it is still following it would have put the
    // line straight back, and the reader would never get anywhere.
    //
    // The way back is scrolling to the line being spoken: once it has gone
    // off the screen, bringing it back into view picks the follow up again.
    // Not before it has gone: a line just clicked sits in the middle of the
    // column, and resuming while it was still in view pulled every scroll
    // straight back to it, the pill flickering with each turn of the wheel
    // (v1.63.2). Resume, on the pill, is the way back at any time.
    var lineWentAway = false;
    window.addEventListener("wheel", function (event) {
      if (!event.target.closest || !event.target.closest(".read")) { return; }
      if (!paused) { pauseFollowing(); lineWentAway = false; return; }
      window.setTimeout(function () {
        if (!paused) { return; }
        if (!lineIsInView()) { lineWentAway = true; return; }
        if (lineWentAway) { resumeFollowing(); }
      }, 120);
    }, { passive: true });
  }
  window.VIEWER.resumeFollowing = resumeFollowing;

  var resumeButton = document.getElementById("resume-follow");
  if (resumeButton) { resumeButton.addEventListener("click", function () { resumeFollowing(); }); }
  var pauseButton = document.getElementById("follow-pause");
  if (pauseButton) { pauseButton.addEventListener("click", function () { if (!following && followBox) { followBox.checked = true; following = true; } pauseFollowing(); }); }
  if (followBox) {
    followBox.addEventListener("change", function () {
      following = this.checked;
      paused = false;
      showFollowState();
    });
  }

  // The timeline --------------------------------------------------------------
  //
  // One canvas, drawn in two layers: the surface, then the peaks, with the
  // part already played in the accent colour and the rest in the muted one.
  // The speaker lanes the prototype drew behind the peaks are gone: one band
  // per segment on every redraw, on a transcript of thousands of rows, for a
  // stripe of colour the rows already carry.

  function drawTimeline() {
    if (!canvas || !timeline) { return; }
    var width = timeline.clientWidth;
    if (!width) { return; }

    var height = 56;
    var ratio = window.devicePixelRatio || 1;
    if (canvas.width !== Math.floor(width * ratio)) {
      canvas.width = Math.floor(width * ratio);
      canvas.height = Math.floor(height * ratio);
      canvas.style.height = height + "px";
    }

    var pen = canvas.getContext("2d");
    pen.setTransform(ratio, 0, 0, ratio, 0, 0);
    pen.clearRect(0, 0, width, height);

    // Read the theme's colours once. Asking for a computed style forces the
    // browser to work out the styles of the whole page, and the loop below
    // runs once per pixel across the width: on a transcript of nine hundred
    // rows that was over a thousand full style passes every redraw.
    var surface = ink("--surface-2");
    var played = ink("--accent");
    var unplayed = ink("--muted");

    pen.fillStyle = surface;
    pen.fillRect(0, 0, width, height);

    var time = player ? player.currentTime : 0;

    var strip = peaksForWidth(width);
    if (strip) {
      var lane = strip.channels === 2 ? height / 2 : height;
      for (var x = 0; x < width; x += 1) {
        pen.fillStyle = duration && (x / width) * duration <= time
          ? played
          : unplayed;
        for (var channel = 0; channel < strip.channels; channel += 1) {
          var at = x * strip.channels + channel;
          var low = strip.lows[at];
          var high = strip.highs[at];
          var middle = strip.channels === 2 ? lane * channel + lane / 2 : height / 2;
          var top = middle - Math.max(1, high * (lane / 2 - 1));
          pen.fillRect(x, top, 1, Math.max(1, (high - low) * (lane / 2 - 1)));
        }
      }
    }
    // The lines said (v1.223.0, Phase 13 chapter 2): a tick at each line's
    // start along the foot, so the timeline reads where the talking is as
    // well as where the sound is.
    if (duration && segments && segments.length) {
      pen.fillStyle = unplayed;
      pen.globalAlpha = 0.45;
      for (var s = 0; s < segments.length; s += 1) {
        pen.fillRect(Math.round((segments[s].start / duration) * width), height - 3, 1, 3);
      }
      pen.globalAlpha = 1;
    }
    // A noted line's mark is an element over the canvas (chapter 11), so it
    // can take the Event card.
    drawNoteTicks();
  }

  // The peaks file holds a few pairs per pixel for a recording made since
  // v1.3.0, and hundreds for one made before. Either way the strip is worked
  // out once per width, every pair taken in (the lowest low and the highest
  // high of the pairs a pixel covers, so a shout or a slammed door does not
  // vanish between samples), and the redraw once a second only paints it.
  var reduced = null;

  function peaksForWidth(width) {
    if (!peaks || !peaks.data) { return null; }
    if (reduced && reduced.width === width && reduced.from === peaks) {
      return reduced;
    }
    var channels = peaks.channels || 1;
    var pairs = Math.floor(peaks.data.length / (2 * channels));
    var scale = Math.pow(2, (peaks.bits || 8) - 1);
    var lows = new Float32Array(width * channels);
    var highs = new Float32Array(width * channels);
    for (var x = 0; x < width; x += 1) {
      var first = Math.floor((x / width) * pairs);
      var last = Math.max(first + 1, Math.floor(((x + 1) / width) * pairs));
      for (var channel = 0; channel < channels; channel += 1) {
        var low = 0;
        var high = 0;
        for (var index = first; index < last && index < pairs; index += 1) {
          var here = (index * channels + channel) * 2;
          if (peaks.data[here] < low) { low = peaks.data[here]; }
          if (peaks.data[here + 1] > high) { high = peaks.data[here + 1]; }
        }
        lows[x * channels + channel] = low / scale;
        highs[x * channels + channel] = high / scale;
      }
    }
    reduced = { width: width, from: peaks, channels: channels, lows: lows, highs: highs };
    return reduced;
  }

  function movePlayhead(time) {
    var head = document.getElementById("playhead");
    if (!head || !duration) { return; }
    head.style.left = ((time / duration) * 100) + "%";
    // The played part of the waveform is drawn in the accent colour, so the
    // canvas follows the playhead. Once a second is enough for that.
    var second = Math.floor(time);
    if (second !== movePlayhead.last) {
      movePlayhead.last = second;
      drawTimeline();
    }
  }

  function timeAt(event) {
    var box = timeline.getBoundingClientRect();
    var along = Math.min(1, Math.max(0, (event.clientX - box.left) / box.width));
    return along * duration;
  }

  function showRange(from, to) {
    var box = document.getElementById("range");
    var strip = document.getElementById("caption");
    var said = document.getElementById("clip-said");
    var drop = document.getElementById("drop-clip");
    var preview = document.getElementById("clip-preview-strip");
    var save = document.getElementById("clip-save-go");
    if (!box) { return; }
    var marked = !(from === null || from === undefined || !duration);
    if (strip) { strip.classList.toggle("marking", marked); }
    [drop, preview, save].forEach(function (one) { if (one) { one.hidden = !marked; } });
    if (!marked) {
      box.hidden = true;
      if (said) { said.textContent = ""; }
      return;
    }
    box.hidden = false;
    box.style.left = ((from / duration) * 100) + "%";
    box.style.width = (((to - from) / duration) * 100) + "%";
    if (said) {
      var inside = segments.filter(function (one) { return one.start < to && one.end > from; }).length;
      said.textContent = "Clip " + clock(from) + " to " + clock(to) + ", " + clock(to - from) + " long" +
        (window.VIEWER.hasTranscript ? ", " + inside + (inside === 1 ? " line" : " lines") : "");
      said.style.color = ink("--clip");
    }
  }

  var dropClip = document.getElementById("drop-clip");
  if (dropClip) {
    dropClip.addEventListener("click", function () {
      if (window.CLIPS) { window.CLIPS.clear(); }
    });
  }
  var previewStrip = document.getElementById("clip-preview-strip");
  if (previewStrip) {
    previewStrip.addEventListener("click", function () {
      if (window.CLIPS && window.CLIPS.preview) { window.CLIPS.preview(); }
    });
  }
  var saveGo = document.getElementById("clip-save-go");
  if (saveGo) {
    saveGo.addEventListener("click", function () {
      if (window.VIEWER.openTab) { window.VIEWER.openTab("clips"); }
      var title = document.getElementById("clip-title");
      if (title) { title.focus(); title.select(); }
    });
  }
  window.VIEWER.showRange = showRange;

  function tintRange() {
    if (!window.CLIPS || !column) { return; }
    var range = window.CLIPS.range();
    Array.prototype.forEach.call(column.children, function (row, index) {
      var segment = segments[index];
      var inside = range && segment.start < range.to && segment.end > range.from;
      row.classList.toggle("inclip", !!inside);
    });
  }
  window.VIEWER.tintRange = tintRange;

  if (timeline) {
    var dragging = false;
    var dragFrom = 0;
    var dragFromX = 0;

    // A click and a drag are told apart by how far the mouse moved on the
    // screen, not by how much time that is. Time was the old rule and it does
    // not work: on a twenty-five minute recording one pixel of timeline is
    // over a second, so every click, which always jitters a pixel or two,
    // counted as a drag and marked a clip instead of seeking. How far a hand
    // moves is the same however long the recording is.
    var A_CLICK = 6;

    timeline.addEventListener("mousedown", function (event) {
      if (!duration) {
        // Nothing can be worked out from an x position without a length, and
        // doing nothing at all leaves a person clicking and wondering.
        window.VIEWER.sayTrouble(
          "The player does not know how long this recording is yet, so the " +
          "timeline cannot be used. Press Play once, or reload the page."
        );
        return;
      }
      dragging = true;
      dragFrom = timeAt(event);
      dragFromX = event.clientX;
      event.preventDefault();
    });

    window.addEventListener("mousemove", function (event) {
      if (!dragging) { return; }
      var now = timeAt(event);
      showRange(Math.min(dragFrom, now), Math.max(dragFrom, now));
    });

    window.addEventListener("mouseup", function (event) {
      if (!dragging) { return; }
      dragging = false;
      var now = timeAt(event);
      if (Math.abs(event.clientX - dragFromX) < A_CLICK) {
        // A click, not a drag: seek there, and put back whatever range the
        // clip tool still holds rather than wiping it off the timeline.
        window.VIEWER.seek(now);
        var held = window.CLIPS ? window.CLIPS.range() : null;
        showRange(held ? held.from : null, held ? held.to : null);
        return;
      }
      if (window.CLIPS) {
        window.CLIPS.mark(Math.min(dragFrom, now), Math.max(dragFrom, now));
      }
    });

    window.addEventListener("resize", drawTimeline);
  }

  // The transport -------------------------------------------------------------

  function step(seconds) {
    if (!player) { return; }
    player.currentTime = Math.max(0, player.currentTime + seconds);
  }

  function frameStep(forward) {
    // The frame rate comes from the provenance; an audio-only recording has
    // none and steps a tenth of a second instead.
    var one = window.VIEWER.frameRate > 0 ? 1 / window.VIEWER.frameRate : 0.1;
    step(forward ? one : -one);
  }

  var trouble = document.getElementById("player-trouble");

  function sayTrouble(words, detail) {
    if (!trouble) { return; }
    trouble.textContent = "";
    trouble.appendChild(document.createTextNode(words + " "));
    if (detail) {
      var more = document.createElement("details");
      more.className = "inline";
      var summary = document.createElement("summary");
      summary.textContent = "Details";
      more.appendChild(summary);
      more.appendChild(document.createTextNode(detail));
      trouble.appendChild(more);
    }
    trouble.hidden = false;
  }
  window.VIEWER.sayTrouble = sayTrouble;

  if (player) {
    // A media element that fails does it silently: no message, no exception,
    // the Play button simply does nothing. Whatever went wrong is worth
    // saying, because the person watching cannot see the network.
    var WHY = {
      1: "The download was stopped.",
      2: "The download failed part way through.",
      3: "This browser could not decode the file.",
      4: "This browser will not play this file, or it could not be fetched."
    };
    player.addEventListener("error", function () {
      var code = player.error ? player.error.code : 0;
      // The first sentence is for a colleague; the detail sits behind a word.
      sayTrouble(
        "This recording will not play here. The transcript still works.",
        (WHY[code] || "An unknown fault.") + " Media error " + code + "."
      );
      if (window.console) {
        window.console.error("playback failed", code,
          player.error && player.error.message, player.currentSrc);
      }
    });
    player.addEventListener("playing", function () {
      if (trouble) { trouble.hidden = true; }
    });

    player.addEventListener("seeked", function () {
      if (seekWatch) {
        window.clearTimeout(seekWatch);
        seekWatch = null;
      }
      // A jump that landed takes any complaint about jumping with it.
      if (trouble && !trouble.hidden) { trouble.hidden = true; }
    });

    player.addEventListener("timeupdate", follow);
    player.addEventListener("loadedmetadata", function () {
      // Only a real number. Some files report their length as Infinity or
      // as nothing at all, and either would make every position on the
      // timeline meaningless while looking like a length.
      if (isFinite(player.duration) && player.duration > 0) {
        duration = player.duration;
      }
      drawTimeline();
    });

    document.getElementById("play").addEventListener("click", function () {
      if (!player.paused) { player.pause(); return; }
      var started = player.play();
      if (started && started.catch) {
        started.catch(function (problem) {
          sayTrouble(
            "This recording did not start: " + problem.name + ". " +
            (problem.name === "NotAllowedError"
              ? "The browser blocked it; click the picture itself."
              : "The transcript below still works.")
          );
          if (window.console) { window.console.error("play() refused", problem); }
        });
      }
    });
    player.addEventListener("play", function () {
      document.getElementById("play").textContent = "Pause";
    });
    player.addEventListener("pause", function () {
      document.getElementById("play").textContent = "Play";
    });

    Array.prototype.forEach.call(
      document.querySelectorAll("[data-seek]"),
      function (button) {
        button.addEventListener("click", function () {
          step(parseFloat(button.dataset.seek));
          if (button.dataset.seek === "-3") { player.play(); }
        });
      }
    );
    document.getElementById("frame-back").addEventListener("click", function () {
      frameStep(false);
    });
    document.getElementById("frame-on").addEventListener("click", function () {
      frameStep(true);
    });

    document.getElementById("speed").addEventListener("change", function () {
      player.playbackRate = parseFloat(this.value);
    });

    // Boost exists because browsers cap volume at 100% and quiet recordings
    // are common: a jail call at arm's length from the handset is not made
    // louder by turning the speakers up if the file itself is quiet. Balance
    // shares the same audio graph, because a media element can be handed to
    // Web Audio only once.
    var sound = null;
    var gain = null;
    var panner = null;

    function buildAudio() {
      if (sound) { return; }
      sound = new (window.AudioContext || window.webkitAudioContext)();
      gain = sound.createGain();
      panner = sound.createStereoPanner ? sound.createStereoPanner() : null;
      var source = sound.createMediaElementSource(player);
      if (panner) {
        source.connect(panner);
        panner.connect(gain);
      } else {
        source.connect(gain);
      }
      gain.connect(sound.destination);
    }

    document.getElementById("boost").addEventListener("input", function () {
      var per = parseInt(this.value, 10);
      document.getElementById("boost-figure").textContent = per + "%";
      if (per > 100) { buildAudio(); }
      if (gain) { gain.gain.value = per / 100; }
    });

    var balance = document.getElementById("balance");
    if (balance) {
      balance.addEventListener("input", function () {
        buildAudio();
        if (panner) { panner.pan.value = parseInt(this.value, 10) / 100; }
      });
    }
  } else {
    // No playback copy yet: the transport does nothing until there is one.
    Array.prototype.forEach.call(
      document.querySelectorAll(".transport button, .transport select, .transport input"),
      function (control) { control.disabled = true; }
    );
  }

  // The case's recordings under the video (v1.99.1 to v1.218.0) are the
  // recording walker's list in the head since v1.221.0 (Phase 13 chapter 2).

  // Rows ----------------------------------------------------------------------

  if (column) {
    column.addEventListener("click", function (event) {
      var row = event.target.closest(".seg");
      if (!row) { return; }
      // A note kept at a moment is not the line it sits under (v1.99.0).
      // Correct multiple lines (v1.283.0): while the lines are being ticked
      // a press on a line ticks it and does nothing else.
      if (correcting) {
        event.preventDefault();
        pressedWhileCorrecting(parseInt(row.dataset.index, 10), event.shiftKey);
        return;
      }
      // Naming line by line (v1.284.0): a press on one of the speaker's
      // lines makes it the line in hand, and does nothing else.
      if (walking) {
        event.preventDefault();
        pressedWhileWalking(parseInt(row.dataset.index, 10));
        return;
      }
      var kept = event.target.closest(".moment-note");
      if (kept) { pressedMoment(event, kept); return; }
      var index = parseInt(row.dataset.index, 10);

      if (event.target.closest(".edit-row")) { edit(index); return; }
      if (event.target.closest(".clip-row")) { markFrom(index); return; }
      if (event.target.closest("[data-note-act='remove']")) { removeNote(index); return; }
      if (event.target.closest(".note-row") || event.target.closest(".note-line")) { noteOn(index); return; }
      // The name, and the speaker button, ask who the whole speaker is
      // (v1.260.0); the Call system is nobody, so its line is only given away.
      if (event.target.closest(".speaker-row") || event.target.closest(".who .name.who-is")) {
        if (systemNames[segments[index].speaker]) { pickSpeakerFor(index); } else { whoIs(segments[index].speaker, index); }
        return;
      }
      if (event.target.closest(".where-row")) { whereOn(index); return; }
      if (event.target.closest(".where-line")) { if (!event.target.closest("a")) { event.stopPropagation(); } return; }
      if (row.querySelector("textarea")) { return; }
      window.VIEWER.seek(segments[index].start);
    });

    column.addEventListener("dblclick", function (event) {
      var row = event.target.closest(".seg");
      if (correcting || walking || event.target.closest(".moment-note")) { return; }
      if (row) { edit(parseInt(row.dataset.index, 10)); }
    });
  }

  // Marking a clip from the transcript -----------------------------------------
  //
  // Two steps, because one is not enough to say what is wanted and the button
  // has to say which step it is on. The first click marks where the clip
  // starts; the second marks where it ends and brings the panel up to name it
  // and save it. The panel stays out of the way until there is something in
  // it worth saving.

  var clipStartsAt = null;

  function markFrom(index) {
    if (!window.CLIPS || !segments[index]) { return; }
    var segment = segments[index];

    if (clipStartsAt === null) {
      clipStartsAt = index;
      if (column) { column.classList.add("marking"); }
      showsStart(index);
      // No panel yet: nothing is finished, and flinging it open over the
      // transcript at this point is in the way rather than helpful.
      window.CLIPS.mark(segment.start, segment.end);
      return;
    }

    // The earlier of the two is the start, whichever was clicked first, so
    // marking upwards through the transcript works as well as downwards.
    var other = segments[clipStartsAt];
    var start = Math.min(other.start, segment.start);
    var end = Math.max(other.end, segment.end);
    stopMarking();
    window.CLIPS.mark(start, end);
  }

  function showsStart(index) {
    if (!column) { return; }
    Array.prototype.forEach.call(
      column.querySelectorAll(".seg.clipstart"),
      function (row) { row.classList.remove("clipstart"); }
    );
    var row = column.children[index];
    if (row) { row.classList.add("clipstart"); }
  }

  function stopMarking() {
    clipStartsAt = null;
    if (!column) { return; }
    column.classList.remove("marking");
    Array.prototype.forEach.call(
      column.querySelectorAll(".seg.clipstart"),
      function (row) { row.classList.remove("clipstart"); }
    );
  }
  window.VIEWER.stopMarking = stopMarking;

  // Correcting ----------------------------------------------------------------

  function cookie(name) {
    var found = document.cookie.match("(^|;)\\s*" + name + "\\s*=\\s*([^;]+)");
    return found ? found.pop() : "";
  }
  window.VIEWER.cookie = cookie;

  // One correction box at a time. Two would be a way to lose work: saving
  // one draws the transcript again, and the other would go with it.
  var editing = null;

  function tidyUp() {
    // Clicking away from an untouched box closes it: there is nothing to
    // lose and leaving it open is only clutter. A box that has been typed in
    // is left alone and says so, because this is a transcript: saving what
    // somebody was still thinking about would be as wrong as throwing it
    // away.
    if (!editing) { return; }
    if (editing.box.value === editing.was) {
      editing.stop();
      return;
    }
    editing.row.classList.add("unfinished");
  }

  document.addEventListener("mousedown", function (event) {
    if (!editing) { return; }
    if (event.target.closest(".seg.editing")) { return; }
    tidyUp();
  });

  function edit(index) {
    var segment = segments[index];
    var row = column ? column.children[index] : null;
    if (!segment || !row || row.querySelector("textarea")) { return; }

    // Opening another one closes this one first, under the same rule. If it
    // will not close, because it has been typed in, this one does not open:
    // saving a correction draws the transcript again, which would take an
    // unfinished box down with it and lose what was in it. One box, always.
    tidyUp();
    if (editing) {
      editing.row.scrollIntoView({ block: "center" });
      editing.box.focus();
      return;
    }

    // A Correction is made on the words as spoken (ADR 0026): the switch
    // moves to As spoken first, and the rows are built again.
    if (textMode === "english" && segment.english) {
      setTextMode("spoken");
      row = column ? column.children[index] : null;
      if (!row) { return; }
    }

    var said = row.querySelector(".txt");
    if (!said) { return; }

    var holder = document.createElement("div");
    holder.className = "correcting";

    var box = document.createElement("textarea");
    box.rows = 3;
    box.value = segment.text;
    holder.appendChild(box);

    var tools = document.createElement("div");
    tools.className = "row small";

    var save = document.createElement("button");
    save.type = "button";
    save.className = "primary small";
    save.textContent = "Save correction";

    var cancel = document.createElement("button");
    cancel.type = "button";
    cancel.className = "ghost small";
    cancel.textContent = "Cancel";

    var hint = document.createElement("span");
    hint.className = "muted";
    hint.textContent = "Ctrl + Enter saves, Esc cancels";

    tools.appendChild(save);
    tools.appendChild(cancel);
    tools.appendChild(hint);
    holder.appendChild(tools);

    said.replaceWith(holder);
    row.classList.add("editing");
    box.focus();

    function stop() {
      var back = document.createElement("p");
      back.className = "txt";
      back.innerHTML = wordsOf(segment);
      holder.replaceWith(back);
      row.classList.remove("editing", "unfinished");
      if (editing && editing.box === box) { editing = null; }
    }

    editing = { row: row, box: box, was: segment.text, stop: stop };

    function keep() {
      var text = box.value.trim();
      if (text === segment.text) { stop(); return; }
      box.disabled = true;
      save.disabled = true;
      fetch("/recording/" + window.VIEWER.recording + "/segment/" + segment.id, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-CSRFToken": cookie("csrftoken")
        },
        body: JSON.stringify({ text: text })
      }).then(function (answer) {
        // A correction is only saved when the app says so. A session that
        // ended while this page sat open is turned away here, and showing
        // the new words as though they were kept would be a lie about a
        // transcript.
        if (!answer.ok) { return Promise.reject(answer.status); }
        return answer.json();
      }).then(function (told) {
        if (!told.corrected) { return Promise.reject("refused"); }
        segment.text = text;
        segment.corrected = true;
        // The words are the machine's; once a person has changed the text,
        // the old word timings no longer describe it.
        segment.words = [];
        // A Correction is made on the words as spoken (ADR 0026): the
        // line's English is stale and the engine writes it again.
        if (segment.english || segment.awaits) {
          segment.english = "";
          segment.awaits = !!(segment.language && segment.language.indexOf("en") !== 0);
          if (translationState) { translationState.pending = true; watchTranslation(); }
        }
        editing = null;
        redrawRow(segment);
        // draw() built the rows again, so the highlight and any search
        // have to be put back.
        here = -1;
        follow();
        if (search && search.value.trim()) { look(); }
        if (window.CLIPS) { window.CLIPS.load(); }
      }).catch(function () {
        box.disabled = false;
        save.disabled = false;
        UI.alert({
          title: "That correction was not saved",
          body: "You may have been signed out. Open the page again and check before retyping it."
        });
      });
    }

    save.addEventListener("click", keep);
    cancel.addEventListener("click", stop);

    box.addEventListener("input", function () {
      row.classList.toggle("unfinished", false);
    });

    box.addEventListener("keydown", function (event) {
      event.stopPropagation();
      if (event.key === "Escape") { stop(); return; }
      if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) { keep(); }
    });
  }

  // A note on a line (Phase 8 chapter 2) ---------------------------------------
  //
  // One box under the line, as the correction box is: the office's own words,
  // Save and Cancel, Ctrl + Enter and Esc. Saving with the box empty removes
  // the note, after asking. The words go to the app and come back as kept.

  var noting = null;

  function askToRemove() {
    return UI.confirm({
      title: "Remove this note?",
      body: "The note's words are kept nowhere else.",
      ok: "Remove"
    });
  }

  // Remove beside a line's note (v1.99.1): asked once, then gone.
  function removeNote(index) {
    var segment = segments[index];
    if (!segment || !segment.note) { return; }
    askToRemove().then(function (yes) {
      if (!yes) { return; }
      fetch("/recording/" + window.VIEWER.recording + "/segment/" + segment.id + "/note", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-CSRFToken": cookie("csrftoken") },
        body: JSON.stringify({ note: "" })
      }).then(function (answer) {
        if (!answer.ok) { return Promise.reject(answer.status); }
        return answer.json();
      }).then(function (told) {
        if (!told.saved) { return Promise.reject("refused"); }
        segment.note = told.note || "";
        segment.note_by = told.note_by || "";
        segment.note_on = told.note_on || "";
        segment.note_from = told.note_from || "";
        redrawRow(segment);
        here = -1;
        follow();
        if (search && search.value.trim()) { look(); }
        drawTimeline();
        UI.toast("Note removed.", { icon: "ok" });
      }).catch(function () {
        UI.alert({
          title: "That note was not removed",
          body: "You may have been signed out. Open the page again and try once more."
        });
      });
    });
  }

  // Where a line was said (Phase 12 chapter 4): asked of the path file at
  // the line's start; shown under the words; a second press folds it.
  function whereOn(index) {
    var segment = segments[index];
    var row = column ? column.children[index] : null;
    if (!segment || !row) { return; }
    var shown = row.querySelector(".where-line");
    if (shown) { shown.remove(); return; }
    var line = document.createElement("div");
    line.className = "where-line";
    line.textContent = "Asking the camera's file...";
    row.querySelector(".words").appendChild(line);
    fetch("/recording/" + window.VIEWER.recording + "/path/where?t=" + encodeURIComponent(segment.start.toFixed(1)), { credentials: "same-origin" })
      .then(function (answer) { return answer.json(); })
      .then(function (told) {
        var words;
        if (!told.has_path) { words = "This recording has no path file."; }
        else if (told.no_position) { words = "The camera's file carries no position."; }
        else if (told.before_first) { words = "At " + told.when + " the camera had no fix yet."; }
        else if (!told.fix) { words = "At " + told.when + " the camera had no fix (indoors, or out of sight of the sky)."; }
        else if (!told.near.length) { words = "At " + told.when + " the camera had a fix; no other camera of the case had one at that moment."; }
        else {
          words = "At " + told.when + ": " + told.near.map(function (one) {
            return (one.unit || one.title) + " " + (one.metres < 1000 ? one.metres + " m" : (one.metres / 1000).toFixed(1) + " km") + " away";
          }).join(", ") + ".";
        }
        line.textContent = words + " ";
        if (told.map_url && told.has_path && !told.no_position) {
          var go = document.createElement("a");
          go.href = told.map_url;
          go.textContent = "On the map";
          go.title = "The Map tab at this moment, with this camera selected; the street is named there";
          line.appendChild(go);
        }
      })
      .catch(function () { line.textContent = "The camera's file could not be asked."; });
  }

  function noteOn(index) {
    var segment = segments[index];
    var row = column ? column.children[index] : null;
    if (!segment || !row || row.querySelector("textarea")) { return; }
    tidyUp();
    if (editing) { return; }
    if (noting) { noting.stop(); }

    var body = row.querySelector(".words");
    var shown = row.querySelector(".note-line");
    var holder = document.createElement("div");
    holder.className = "noting";

    var box = document.createElement("textarea");
    box.rows = 3;
    box.maxLength = 2000;
    box.placeholder = "A note on this line: what it means for the case, a page cite, a thing to do";
    box.value = segment.note || "";
    if (segment.note && segment.note_by) {
      // Whose words these are (v1.124.0), as the Notes page says it.
      var whose = document.createElement("div");
      whose.className = "muted small";
      whose.textContent = "Written by " + segment.note_by + (segment.note_on ? " on " + segment.note_on : "") + "; saving replaces their words.";
      holder.appendChild(whose);
    }
    holder.appendChild(box);

    var tools = document.createElement("div");
    tools.className = "row small";
    var save = document.createElement("button");
    save.type = "button";
    save.className = "primary small";
    save.textContent = "Save";
    var cancel = document.createElement("button");
    cancel.type = "button";
    cancel.className = "ghost small";
    cancel.textContent = "Cancel";
    var hint = document.createElement("span");
    hint.className = "muted";
    hint.textContent = "Ctrl + Enter saves, Esc cancels" + (segment.note ? "; saved empty, the note is removed" : "");
    tools.appendChild(save);
    tools.appendChild(cancel);
    tools.appendChild(hint);
    holder.appendChild(tools);

    if (shown) { shown.replaceWith(holder); } else { body.appendChild(holder); }
    row.classList.add("noting-row");
    box.focus();

    function stop() {
      if (segment.note) { holder.replaceWith(noteLine(segment)); } else { holder.remove(); }
      row.classList.remove("noting-row");
      if (noting && noting.box === box) { noting = null; }
    }
    noting = { row: row, box: box, stop: stop };

    function send(text) {
      box.disabled = true;
      save.disabled = true;
      fetch("/recording/" + window.VIEWER.recording + "/segment/" + segment.id + "/note", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-CSRFToken": cookie("csrftoken") },
        body: JSON.stringify({ note: text, was: segment.note || "" })
      }).then(function (answer) {
        if (!answer.ok) {
          // A 409 says whose words changed (v1.123.0); the rest is a number.
          return answer.json().then(function (said) { return Promise.reject(said.error || answer.status); }, function () { return Promise.reject(answer.status); });
        }
        return answer.json();
      }).then(function (told) {
        if (!told.saved) { return Promise.reject("refused"); }
        segment.note = told.note || "";
        segment.note_by = told.note_by || "";
        segment.note_on = told.note_on || "";
        segment.note_from = told.note_from || "";
        noting = null;
        redrawRow(segment);
        here = -1;
        follow();
        if (search && search.value.trim()) { look(); }
        drawTimeline();
      }).catch(function (why) {
        box.disabled = false;
        save.disabled = false;
        if (typeof why === "string" && why.length > 12) {
          UI.toast(why, { problem: true, icon: "warning" });
          return;
        }
        UI.alert({
          title: "That note was not saved",
          body: "You may have been signed out. Open the page again and check before retyping it."
        });
      });
    }

    function keep() {
      var text = box.value.trim();
      if (text === (segment.note || "")) { stop(); return; }
      if (!text) {
        askToRemove().then(function (yes) { if (yes) { send(""); } else { box.focus(); } });
        return;
      }
      send(text);
    }

    save.addEventListener("click", keep);
    cancel.addEventListener("click", stop);
    box.addEventListener("keydown", function (event) {
      event.stopPropagation();
      if (event.key === "Escape") { stop(); return; }
      if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) { keep(); }
    });
  }

  // Speakers ------------------------------------------------------------------

  var chips = document.getElementById("speakers");
  if (chips) {
    // A press on a speaker asks who they are (v1.260.0): the one list the
    // name on a line and the line's speaker button open. The rename box
    // that sat under the chips inside a case, and the browser's prompt
    // outside one, are withdrawn for it.
    chips.addEventListener("click", function (event) {
      var chip = event.target.closest(".speakerchip");
      if (!chip || chip.classList.contains("system")) { return; }
      // The list opens under the speaker's first line, where there is room
      // for it and their words are in view; the strip above stays one line.
      if (window.Picker) { whoIs(chip.dataset.name, null, chip); return; }
      UI.prompt({ title: "Rename " + chip.dataset.name, body: "Every line this speaker spoke takes the new name.", value: chip.dataset.name, ok: "Rename" })
        .then(function (now) {
          if (!now || now === chip.dataset.name) { return; }
          rename(chip.dataset.name, now);
        });
    });

    var dragged = null;
    chips.addEventListener("dragstart", function (event) {
      dragged = event.target.dataset.name;
    });
    chips.addEventListener("dragover", function (event) {
      event.preventDefault();
      var chip = event.target.closest(".speakerchip");
      if (chip) { chip.classList.add("over"); }
    });
    chips.addEventListener("dragleave", function (event) {
      var chip = event.target.closest(".speakerchip");
      if (chip) { chip.classList.remove("over"); }
    });
    chips.addEventListener("drop", function (event) {
      event.preventDefault();
      var onto = event.target.closest(".speakerchip");
      if (!onto) { return; }
      onto.classList.remove("over");
      if (!dragged || dragged === onto.dataset.name) { return; }
      var was = dragged;
      UI.confirm({
        title: "Merge " + was + " into " + onto.dataset.name + "?",
        body: "Every line of " + was + " becomes " + onto.dataset.name + ". Rename one of them afterwards if that was wrong.",
        ok: "Merge"
      }).then(function (yes) { if (yes) { rename(was, onto.dataset.name); } });
    });
  }

  var speakersToggle = document.getElementById("speakers-toggle");
  if (speakersToggle) {
    speakersToggle.addEventListener("click", function () {
      var hidden = document.body.classList.toggle("no-speakers");
      this.textContent = hidden ? "show" : "hide";
    });
  }

  // Fold the speakers away to one line, and remember it: somebody reading
  // a long transcript wants the words, not the cast, most of the time.
  var cast = document.getElementById("cast");
  var castToggle = document.getElementById("cast-toggle");
  function foldCast(folded) {
    if (!cast) { return; }
    cast.classList.toggle("folded", folded);
    if (castToggle) {
      castToggle.textContent = folded ? "unfold" : "fold";
      castToggle.title = folded ? "Show the speakers" : "Fold the speakers away to one line";
    }
    var count = document.getElementById("cast-count");
    if (count) {
      var n = cast.querySelectorAll(".speakerchip").length;
      count.textContent = folded && n ? n + (n === 1 ? " speaker" : " speakers") : "";
    }
  }
  if (castToggle) {
    castToggle.addEventListener("click", function () {
      var folded = !cast.classList.contains("folded");
      foldCast(folded);
      try { window.localStorage.setItem("cast-folded", folded ? "yes" : "no"); } catch (ignored) { /* this page only */ }
    });
    // Folded from the start on a short window (v1.221.0), so a laptop shows
    // the words; a remembered choice wins either way.
    var rememberedFold = null;
    try { rememberedFold = window.localStorage.getItem("cast-folded"); } catch (ignored) { rememberedFold = null; }
    foldCast(rememberedFold ? rememberedFold === "yes" : window.innerHeight < 900);
  }

  // The speakers' hint behind its mark (v1.221.0): shown on the mark, gone
  // on Got it or the mark again; nothing is remembered, nothing shows by itself.
  var castHelp = document.getElementById("cast-help");
  var castHint = document.getElementById("cast-hint");
  if (castHelp && castHint) {
    castHelp.addEventListener("click", function () {
      castHint.hidden = !castHint.hidden;
      castHelp.setAttribute("aria-expanded", castHint.hidden ? "false" : "true");
      if (!castHint.hidden && cast.classList.contains("folded")) { foldCast(false); }
    });
    castHint.querySelector(".close-hint").addEventListener("click", function () {
      castHint.hidden = true;
      castHelp.setAttribute("aria-expanded", "false");
    });
  }

  // The recording walker's list opens with this recording in view (v1.221.0).
  var walkerMenu = document.getElementById("walker-menu");
  if (walkerMenu) {
    walkerMenu.addEventListener("toggle", function () {
      var here = walkerMenu.querySelector("li.here");
      if (walkerMenu.open && here) { here.scrollIntoView({ block: "center" }); }
    });
  }

  // The hand-off (v1.222.0): ‹ and ›, and the keys < and >, keep the moment
  // when this recording and the neighbour are both on the case's clock: the
  // neighbour opens at the same time of day, so the same moment plays from
  // the next camera. Off the clock, or when the moment falls outside the
  // neighbour, it opens from the start.
  var walker = document.getElementById("walker");
  // The address of a neighbour at the same moment, or plain (v1.222.0),
  // for the walker's arrows and the case column's rows alike (v1.224.0).
  function momentHref(link) {
    var href = link.getAttribute("href").split("?")[0];
    var hereStart = walker ? parseFloat(walker.dataset.start) : NaN;
    var otherStart = parseFloat(link.dataset.start);
    var length = parseFloat(link.dataset.length);
    var at = player ? player.currentTime : 0;
    if (!isNaN(hereStart) && !isNaN(otherStart)) {
      var same = hereStart + at - otherStart;
      if (same >= 0 && (!length || same <= length)) { href += "?t=" + same.toFixed(2); }
    }
    return href;
  }
  function walkTo(step) {
    var link = document.getElementById(step < 0 ? "walk-prev" : "walk-next");
    if (!link) { return false; }
    window.location.href = momentHref(link);
    return true;
  }
  var caseColumn = document.getElementById("case-column");
  if (caseColumn) {
    caseColumn.addEventListener("click", function (event) {
      var link = event.target.closest(".case-column-list a[data-start]");
      if (!link || event.ctrlKey || event.metaKey || event.shiftKey || event.button) { return; }
      event.preventDefault();
      window.location.href = momentHref(link);
    });
  }
  if (walker) {
    walker.addEventListener("click", function (event) {
      var arrow = event.target.closest("a.arrow");
      if (!arrow || event.ctrlKey || event.metaKey || event.shiftKey || event.button) { return; }
      event.preventDefault();
      walkTo(arrow.id === "walk-prev" ? -1 : 1);
    });
  }
  window.VIEWER.walkTo = walkTo;

  // The page comes back with the line above the transcript lit (v1.260.0):
  // what the change did, where the eye already is.
  function reloadTold() {
    try { window.sessionStorage.setItem("speakers-told", window.VIEWER.recording); } catch (ignored) { /* the line is still there, unlit */ }
    window.location.reload();
  }

  // asked: what to do when the name is already a speaker on this recording
  // (v1.283.0). Nothing joins unasked: the app answers that the two would
  // join, and the question is put; joined true means the person has said so.
  function rename(from, to, role, asked, joined) {
    return fetch("/recording/" + window.VIEWER.recording + "/speakers", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-CSRFToken": cookie("csrftoken")
      },
      body: JSON.stringify({ from: from, to: to, role: role || "", join: joined ? "yes" : "ask" })
    }).then(function (answer) {
      if (answer.ok) { reloadTold(); return; }
      return answer.json().then(function (said) {
        if (said && said.joins && asked) { asked(said); return; }
        UI.toast((said && (said.error || said.why)) || "The name was not changed.", { problem: true, icon: "warning" });
      });
    }).catch(function () { UI.toast("The app did not answer. Try again.", { problem: true, icon: "warning" }); });
  }

  // Lines given to one speaker (v1.283.0): one line or many, to a name or
  // to a new speaker with no name yet. One change, one Undo.
  function giveLines(indexes, name, role) {
    var ids = indexes.map(function (index) { return segments[index].id; });
    return fetch("/recording/" + window.VIEWER.recording + "/lines/speaker", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-CSRFToken": cookie("csrftoken") },
      body: JSON.stringify(name ? { segments: ids, speaker: name, role: role || "" } : { segments: ids, fresh: true })
    }).then(function (answer) { return answer.json(); }).then(function (said) {
      if (said.error) { UI.toast(said.error, { problem: true, icon: "warning" }); return; }
      if (!said.changed) { UI.toast("Those lines are " + said.to + "'s already; nothing changed."); return; }
      reloadTold();
    }).catch(function () { UI.toast("The app did not answer. Try again.", { problem: true, icon: "warning" }); });
  }

  // Back from a naming (v1.260.0): the line that says what it did is lit,
  // and shown even where the speakers are folded away.
  (function () {
    var told = null;
    try {
      told = window.sessionStorage.getItem("speakers-told");
      window.sessionStorage.removeItem("speakers-told");
    } catch (ignored) { told = null; }
    var line = document.getElementById("speakers-undo-line");
    if (line && told && told === String(window.VIEWER.recording) && !line.hidden) { line.classList.add("fresh"); }
  }());

  // Undo the last rename or merge: the lines it moved take their old name.
  var undoButton = document.getElementById("speakers-undo");
  if (undoButton) {
    undoButton.addEventListener("click", function () {
      var said = document.getElementById("speakers-undo-what");
      var what = said.dataset.what || said.textContent;
      UI.confirm({ title: "Undo " + what + "?", body: "The lines that were moved take their old name back. Nothing else changes.", ok: "Undo" })
        .then(function (yes) {
          if (!yes) { return; }
          fetch("/recording/" + window.VIEWER.recording + "/speakers/undo", {
            method: "POST",
            headers: { "X-CSRFToken": cookie("csrftoken") }
          }).then(function (answer) {
            if (answer.ok) { window.location.reload(); return; }
            UI.toast("That could not be undone.", { problem: true, icon: "warning" });
          }).catch(function () { UI.toast("The app did not answer. Try again.", { problem: true, icon: "warning" }); });
        });
    });
  }

  // Rename the recording itself, after the fact.
  var renameTitle = document.getElementById("rename-title");
  if (renameTitle) {
    renameTitle.addEventListener("click", function () {
      var heading = document.getElementById("recording-title");
      UI.prompt({ title: "Rename this recording", body: "The new title is what every page and export shows. The file keeps its own name.", value: heading.textContent.trim(), ok: "Rename" })
        .then(function (now) {
          if (!now || now.trim() === heading.textContent.trim()) { return; }
          fetch("/recording/" + window.VIEWER.recording + "/rename", {
            method: "POST",
            headers: { "Content-Type": "application/json", "X-CSRFToken": cookie("csrftoken") },
            body: JSON.stringify({ title: now.trim() })
          }).then(function (answer) { return answer.json(); }).then(function (said) {
            if (said.title) {
              heading.textContent = said.title;
              document.title = document.title.replace(/^[^·]*·/, said.title + " ·");
              UI.toast("Renamed.", { icon: "ok" });
            } else {
              UI.toast(said.error || "That could not be renamed.", { problem: true, icon: "warning" });
            }
          });
        });
    });
  }

  // Searching -----------------------------------------------------------------

  var search = document.getElementById("search");

  function look() {
    var wanted = search.value.trim().toLowerCase();
    matches = [];
    atMatch = -1;

    // The pattern once, not once a row (v1.134.0).
    var pattern = wanted ? new RegExp(wanted.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"), "gi") : null;
    // A hit only in the text not showing (ADR 0026) opens with that text
    // showing: the switch moves, the rows are built again, and the search
    // runs once more over them.
    if (wanted && translationState && translationState.by_engine && !lookingAgain) {
      var inShown = false, inOther = false;
      segments.forEach(function (segment) {
        var shown = shownText(segment).toLowerCase();
        var other = (textMode === "english" ? (segment.text || "") : (segment.english || "")).toLowerCase();
        if (shown.indexOf(wanted) !== -1) { inShown = true; }
        else if (other && other.indexOf(wanted) !== -1) { inOther = true; }
      });
      if (!inShown && inOther) {
        lookingAgain = true;
        setTextMode(textMode === "english" ? "spoken" : "english");
        lookingAgain = false;
        UI.toast(textMode === "spoken" ? "Found in the words as spoken." : "Found in the English.");
        return;
      }
    }
    Array.prototype.forEach.call(column ? column.children : [], function (row, index) {
      var segment = segments[index];
      // The lowered words were kept beside the row when it was built.
      var lowered = row.lowered !== undefined ? row.lowered : (segment.text || "").toLowerCase();
      var hit = wanted && lowered.indexOf(wanted) !== -1;
      row.hidden = wanted !== "" && !hit;
      row.classList.remove("match-here");

      if (hit) {
        var said = row.querySelector(".txt");
        if (!said) { return; }
        matches.push(index);
        said.innerHTML = escape(shownText(segment)).replace(pattern, function (found) {
          return "<mark>" + found + "</mark>";
        });
        row.marked = true;
      } else if (row.marked) {
        // Only a row that was marked is put back; the others were never touched.
        var unmarked = row.querySelector(".txt");
        if (unmarked) { unmarked.innerHTML = wordsOf(segment); }
        row.marked = false;
      }
    });

    document.getElementById("matches").textContent = wanted === ""
      ? ""
      : matches.length + (matches.length === 1 ? " match" : " matches");
    lookFurther(wanted);
  }

  // Close matches and what the camera showed (v1.97.0): the page finds the
  // words typed in the lines it holds; the server answers, a moment later,
  // the lines that carry a word's other form or near spelling, and the
  // descriptions of the picture. Never logged.
  var furtherTimer = null;
  var findMore = document.getElementById("find-more");

  function lookFurther(wanted) {
    window.clearTimeout(furtherTimer);
    if (findMore) { findMore.hidden = true; findMore.innerHTML = ""; }
    Array.prototype.forEach.call(column ? column.querySelectorAll(".match-close") : [], function (row) {
      row.classList.remove("match-close");
    });
    if (!findMore || wanted.length < 2) { return; }
    furtherTimer = window.setTimeout(function () {
      fetch("/recording/" + window.VIEWER.recording + "/find", {
        method: "POST", credentials: "same-origin",
        headers: { "Content-Type": "application/json", "X-CSRFToken": cookie("csrftoken") },
        body: JSON.stringify({ q: wanted })
      })
        .then(function (answer) { return answer.ok ? answer.json() : null; })
        .then(function (got) {
          if (!got || search.value.trim().toLowerCase() !== wanted) { return; }
          drawFurther(got);
        })
        .catch(function () { /* the next keystroke asks again */ });
    }, 300);
  }

  function drawFurther(got) {
    var exact = matches.length;
    var close = 0;
    (got.close || []).forEach(function (one) {
      var index = -1;
      segments.some(function (segment, n) { if (segment.id === one.id) { index = n; return true; } return false; });
      if (index === -1 || matches.indexOf(index) !== -1) { return; }
      var row = column.children[index];
      var said = row && row.querySelector(".txt");
      if (!said) { return; }
      row.hidden = false;
      row.classList.add("match-close");
      said.innerHTML = one.html;
      matches.push(index);
      close += 1;
    });
    matches.sort(function (a, b) { return a - b; });
    var seen = got.seen || [];
    var words = exact + (exact === 1 ? " match" : " matches");
    if (close) { words += ", " + close + " close"; }
    if (seen.length) { words += ", " + seen.length + " seen"; }
    document.getElementById("matches").textContent = words;
    var html = "";
    if (close && got.also && got.also.length) {
      html += "<p class='muted'>Close matches, also looked for: " + escape(got.also.join(", ")) + "</p>";
    }
    if (seen.length) {
      html += "<p class='muted'>Seen on the picture:</p>";
      seen.forEach(function (one) {
        html += "<a href='#' class='find-seen" + (one.close ? " close" : "") + "' data-seen-at='" + one.at + "'><span class='mono'>" + escape(one.clock) + "</span> " + one.html + (one.close ? " <span class='pill small'>close</span>" : "") + "</a>";
      });
    }
    findMore.innerHTML = html;
    findMore.hidden = html === "";
  }

  if (findMore) {
    findMore.addEventListener("click", function (event) {
      var seen = event.target.closest("[data-seen-at]");
      if (!seen) { return; }
      event.preventDefault();
      window.VIEWER.seek(parseFloat(seen.dataset.seenAt));
    });
  }

  // A pause of 150 ms after a keystroke before the rows are searched
  // (v1.134.0): typing a word ran look() over every row for every letter.
  var lookTimer = null;
  function lookSoon() {
    window.clearTimeout(lookTimer);
    lookTimer = window.setTimeout(function () { lookTimer = null; look(); }, 150);
  }

  if (search) {
    search.addEventListener("input", lookSoon);
    search.addEventListener("keydown", function (event) {
      if (event.key !== "Enter") { return; }
      event.preventDefault();
      // Enter before the pause is up searches now, so the jump has the matches.
      if (lookTimer) { window.clearTimeout(lookTimer); lookTimer = null; look(); }
      if (!matches.length) { return; }
      atMatch = event.shiftKey
        ? (atMatch <= 0 ? matches.length - 1 : atMatch - 1)
        : (atMatch + 1) % matches.length;
      var row = column.children[matches[atMatch]];
      Array.prototype.forEach.call(column.children, function (one) {
        one.classList.remove("match-here");
      });
      row.classList.add("match-here");
      row.scrollIntoView({ block: "center", behavior: "smooth" });
      window.VIEWER.seek(segments[matches[atMatch]].start);
    });
  }

  // The work area -------------------------------------------------------------
  //
  // The tabs along the top of the work area: Transcript, Clips, Summary,
  // Chat, Moments, Details, one at a time at full width. The one chosen is
  // remembered, because somebody working through a case moves from one
  // recording to the next all day; a link that names a panel wins.

  var detailsLoaded = false;

  function loadDetails() {
    if (detailsLoaded) { return; }
    detailsLoaded = true;
    fetch("/recording/" + window.VIEWER.recording + "/details")
      .then(function (answer) { return answer.json(); })
      .then(function (body) {
        document.getElementById("details").innerHTML = (body.rows || []).map(
          function (row) {
            return "<dt>" + escape(row[0]) + "</dt><dd>" + escape(row[1]) + "</dd>";
          }
        ).join("");
        drawMarks(body.marks || []);
        drawCameraFile(body.camera_file);
        drawAdminDigest(body.digest);
        drawTranslateAgain(body.translate_again);
      });
  }

  // The camera's file (v1.223.0, Phase 13 chapter 2): a row with the offer
  // of the case's Map tab when a camera has no path file yet.
  function drawCameraFile(told) {
    var box = document.getElementById("details");
    if (!box || !told || !told.words) { return; }
    var dt = document.createElement("dt");
    dt.textContent = "Camera's file";
    var dd = document.createElement("dd");
    dd.textContent = told.words + (told.url ? " · " : "");
    if (told.url) {
      var link = document.createElement("a");
      link.href = told.url;
      link.textContent = told.link || "add it on the case's Map tab";
      dd.appendChild(link);
    }
    box.appendChild(dt);
    box.appendChild(dd);
  }

  // Translate again (ADR 0026, v1.162.0): the lines whose English is not
  // written sent to the engine once more, from the Details tab.
  function drawTranslateAgain(offered) {
    var box = document.getElementById("details");
    if (!box || !offered) { return; }
    var holder = document.createElement("div");
    holder.className = "row small";
    holder.style.marginTop = "8px";
    var button = document.createElement("button");
    button.type = "button";
    button.className = "small";
    button.textContent = "Translate again";
    button.title = "Send the lines whose English is not written to the chat engine once more.";
    button.addEventListener("click", function () {
      button.disabled = true;
      fetch("/recording/" + window.VIEWER.recording + "/translate-again", {
        method: "POST",
        headers: { "X-CSRFToken": cookie("csrftoken") }
      }).then(function (answer) { return answer.json(); })
        .then(function (told) {
          if (told.error) { UI.toast(told.error); button.disabled = false; return; }
          UI.toast(told.queued ? "The English is on its way." : (told.words || "English to follow"));
          if (translationState) { translationState.pending = true; translationState.words = told.words || "English to follow"; }
          applyTextSwitch();
          holder.remove();
        })
        .catch(function () { button.disabled = false; UI.toast("That could not be asked for."); });
    });
    holder.appendChild(button);
    box.parentNode.insertBefore(holder, box.nextSibling);
  }

  // For an Admin only: the digest and the record's descriptions as the
  // model wrote them, under Details, so the prompting can be refined.
  function drawAdminDigest(digest) {
    var box = document.getElementById("admin-digest");
    if (!box) { return; }
    box.hidden = !digest;
    if (!digest) { return; }
    var parts = (digest.parts || []).map(function (one) {
      return "<h4>Part " + one.number + " <span class='muted small'>" + escape(one.span) +
        (one.made ? " · " + escape(one.made) : "") + (one.model ? " · " + escape(one.model) : "") +
        (one.cut_short ? " · cut short at the cap" : "") + "</span></h4>" +
        "<pre>" + escape(one.text) + "</pre>";
    }).join("");
    var descriptions = (digest.descriptions || []).map(function (one) {
      return "<li><b>" + escape(one.span) + "</b> <span class='muted small'>" + escape(one.source) +
        (one.edited ? ", edited by staff" : "") + "</span><br>" + escape(one.text) + "</li>";
    }).join("");
    var versions = Object.keys(digest.templates || {}).map(function (key) {
      return key.replace("_", " ") + " v" + digest.templates[key];
    }).join(", ");
    box.innerHTML =
      "<details class='admin-digest'><summary>The digest and the descriptions (admins only)</summary>" +
      "<p class='muted small'>" + escape(digest.prepared || "Not prepared") + ". Templates: " + escape(versions) + ". " +
      "What the summary and the chat are written from, as the model wrote it; nobody else sees this." +
      (digest.splits ? " The transcript was split " + digest.splits + " more time" + (digest.splits === 1 ? "" : "s") +
        " where a part came back cut off at the cap." : "") + "</p>" +
      (parts || "<p class='muted small'>No digest yet.</p>") +
      "<h4>Descriptions</h4>" + (descriptions ? "<ul class='admin-descriptions'>" + descriptions + "</ul>" : "<p class='muted small'>None yet.</p>") +
      "</details>";
  }

  // The Marks a person dropped while recording live: each a time that seeks
  // the player, with its word, and Make a clip around it while Clips are on.
  function drawMarks(marks) {
    var box = document.getElementById("marks");
    if (!box) { return; }
    box.hidden = !marks.length;
    if (!marks.length) { return; }
    var list = box.querySelector("ul");
    list.innerHTML = marks.map(function (one) {
      return "<li><button type='button' class='cite' data-at='" + one.at + "'>" + escape(one.clock) + "</button>" +
        (one.word ? " <span>" + escape(one.word) + "</span>" : "") +
        (window.CLIPS ? " <button type='button' class='ghost tiny make-clip' data-at='" + one.at + "' data-word='" + escape(one.word || "") + "'>Make a clip</button>" : "") +
        "</li>";
    }).join("");
    list.addEventListener("click", function (event) {
      var cite = event.target.closest(".cite");
      if (cite) { window.VIEWER.showSegment(parseFloat(cite.dataset.at)); return; }
      var make = event.target.closest(".make-clip");
      if (make && window.CLIPS) {
        var at = parseFloat(make.dataset.at);
        window.CLIPS.mark(Math.max(0, at - 30), at + 30);
        var title = document.getElementById("clip-title");
        if (title && make.dataset.word && !title.value) { title.value = make.dataset.word; }
      }
    });
  }

  var panels = document.getElementById("panels");

  function rememberTab(what) {
    try {
      window.localStorage.setItem("tab", what);
    } catch (ignored) { /* a browser that forbids storage forgets it */ }
  }

  function openTab(which, keep) {
    if (!panels) { return; }
    if (!document.querySelector('.tab[data-panel="' + which + '"]')) { which = "transcript"; }
    Array.prototype.forEach.call(
      panels.querySelectorAll(".panel"),
      function (panel) { panel.hidden = panel.dataset.panel !== which; }
    );
    panels.dataset.open = which;
    Array.prototype.forEach.call(
      document.querySelectorAll(".tab"),
      function (tab) { tab.classList.toggle("on", tab.dataset.panel === which); }
    );
    if (which === "details") { loadDetails(); }
    if (openWindowButton) { openWindowButton.hidden = which === "transcript"; }
    // `keep` is for restoring what was already chosen, which is not itself a
    // choice and must not overwrite one.
    if (!keep) { rememberTab(which); }
    document.dispatchEvent(new CustomEvent("tab-opened", { detail: which }));
  }
  window.VIEWER.openTab = openTab;
  // The name the clip tool and the assistant knew it by.
  window.VIEWER.openSheet = openTab;

  var openWindowButton = document.getElementById("open-window");
  Array.prototype.forEach.call(
    document.querySelectorAll(".tab"),
    function (tab) {
      tab.addEventListener("click", function () {
        // A tab that is out in its own window comes to the front instead.
        if (tab.classList.contains("away") && windowOf(tab.dataset.panel)) {
          windowOf(tab.dataset.panel).focus();
          return;
        }
        openTab(tab.dataset.panel);
      });
    }
  );

  // The tab comes back as it was left, now rather than when the transcript
  // arrives, so the page settles once. A link that names a panel wins, and
  // openWhereAsked() opens that one when it runs.
  (function () {
    var asked = new URLSearchParams(window.location.search);
    if (asked.get("clip") || asked.get("panel") || asked.get("name")) { openTab("transcript", true); return; }
    var was = null;
    try {
      was = window.localStorage.getItem("tab");
    } catch (ignored) { /* the transcript then, as always */ }
    openTab(was || "transcript", true);
  }());

  // Windows -------------------------------------------------------------------
  //
  // A tab opened in its own window, and the Speakers window, follow the
  // player through the browser's channel named for this recording: the page
  // sends the time and the line being spoken; a window sends seeks, clip
  // ranges, and word that something changed. On a second monitor the words
  // stay here and the tool sits there.

  var channel = ("BroadcastChannel" in window)
    ? new BroadcastChannel("transcribe-" + window.VIEWER.recording)
    : null;
  var windows = {};

  function tell(message) { if (channel) { channel.postMessage(message); } }

  function windowOf(panel) {
    var open = windows[panel];
    return open && !open.closed ? open : null;
  }

  function tabOf(panel) {
    return document.querySelector('.tab[data-panel="' + panel + '"]');
  }

  function markAway(panel, away) {
    var tab = tabOf(panel);
    if (!tab) { return; }
    tab.classList.toggle("away", away);
    tab.title = away ? "In its own window; press to bring it to the front" : "";
  }

  function openWindow(panel) {
    if (windowOf(panel)) { windowOf(panel).focus(); return; }
    var url = "/recording/" + window.VIEWER.recording + "/window/" + panel;
    var size = panel === "speakers" ? "width=1100,height=800" : "width=780,height=900";
    windows[panel] = window.open(url, "transcribe-" + window.VIEWER.recording + "-" + panel, "popup," + size);
    if (!windows[panel]) {
      UI.toast("The browser blocked the window. Allow pop-ups for this site and try again.", { problem: true, icon: "warning" });
      return;
    }
    if (panel !== "speakers") {
      markAway(panel, true);
      openTab("transcript");
    }
  }
  window.VIEWER.openWindow = openWindow;

  if (openWindowButton) {
    openWindowButton.addEventListener("click", function () {
      var on = document.querySelector(".tab.on");
      if (on && on.dataset.panel !== "transcript") { openWindow(on.dataset.panel); }
    });
  }
  // Manage speakers leaves for the Speakers page at the playhead; the page's
  // Done comes back to the same moment. (Until v1.50.0 this opened the
  // Speakers window; that window is now the page in a window of its own.)
  var manageSpeakers = document.getElementById("manage-speakers");
  if (manageSpeakers) {
    manageSpeakers.addEventListener("click", function () {
      var when = player ? Math.floor(player.currentTime) : 0;
      if (player) { player.pause(); }
      window.location.href = manageSpeakers.dataset.href + (when ? "?t=" + when : "");
    });
  }

  // A window that closed without saying so gives its tab back.
  window.setInterval(function () {
    Object.keys(windows).forEach(function (panel) {
      if (windows[panel] && windows[panel].closed) {
        windows[panel] = null;
        markAway(panel, false);
      }
    });
  }, 2000);

  // The transcript fetched again after a line changed hands in a window:
  // the rows redrawn, the highlight and any search put back.
  // Who a speaker is (v1.260.0; the drawing phase-5-naming-in-the-app.html):
  // one list from three places, a chip beside Speakers, the name on a line
  // and the line's speaker button. It names every line of the speaker on
  // this recording; from a line, a link at its foot gives that one line away.
  function firstLineOf(name) {
    for (var i = 0; i < segments.length; i += 1) {
      if (segments[i].speaker === name) { return i; }
    }
    return null;
  }

  // The list floats in front of the page by what was pressed (v1.260.1):
  // a chip beside Speakers, or the speaker's name on the line. Nothing on
  // the page moves to make room for it.
  // chip: opened from the Speakers strip, so no one line is in hand.
  // unpressed (v1.284.0): opened by Who next?, by the speaker's first line,
  // which the person did not press and so has not answered for.
  //
  // Since v1.284.0 (Phase 5 chapter 3, "Naming line by line") a name goes on
  // the lines a person answers for: a speaker of two lines or more is named
  // line by line, whether the name is new or already on this recording. A
  // speaker of one line is named as before, with the question before a join.
  function whoIs(name, index, chip, unpressed) {
    if (!window.Picker || !name || systemNames[name]) { return; }
    var onLine = !chip && typeof index === "number";
    var count = linesUnder(name);
    var segment = onLine ? segments[index] : null;
    var row = onLine && column ? column.querySelector('.seg[data-index="' + index + '"]') : null;
    var castBox = document.getElementById("cast");
    var by = chip || (row ? row.querySelector(".who .name") || row : null);
    if (!by && castBox) {
      if (castBox.classList.contains("folded")) { foldCast(false); }
      by = castBox.querySelector(".row");
    }
    stopCorrecting();
    if (walking) { window.Picker.close(); }
    // The name is already a speaker here (v1.283.0): the question before
    // the two join, with the line in hand and both voices to hear.
    function ask(to, role, said) {
      window.Picker.join({
        recording: window.VIEWER.recording,
        anchor: row,
        float: by,
        from: name,
        to: to,
        lines: said.lines,
        theirs: said.theirs,
        line: segment ? { clock: clock(segment.start), text: (segment.text || "").slice(0, 120), start: segment.start, end: segment.end } : null,
        play: function (start, end) { window.VIEWER.playRange(start, end); },
        back: function () { whoIs(name, index, chip); },
        onChoice: function (what) {
          if (what === "line") { giveLines([index], to, role); }
          else if (what === "run") { correctLines([index], to); }
          else if (what === "all") { rename(name, to, role, null, true); }
        }
      });
    }
    window.Picker.open({
      recording: window.VIEWER.recording,
      anchor: row,
      float: by,
      whole: name,
      at: segment ? segment.start : undefined,
      play: function (start, end) { window.VIEWER.playRange(start, end); },
      notice: count > 1
        ? "The app sorted these lines by voice, and it can be wrong. Say who this is, then you hear each line and say yes or no."
        : "The app sorted this line by voice, and it can be wrong.",
      newGo: count > 1 ? "Add, then hear the lines" : "Add and name this speaker",
      newHint: count > 1 ? "Next you hear each line and say yes or no. Nothing changes, and nobody is added, until you give them a line." : "",
      onPick: function (to, role) {
        if (!to || to === name) { return; }
        if (count > 1) {
          // After the list has closed, so its closing does not take the box.
          window.setTimeout(function () { walkLines(name, to, role, onLine && !unpressed ? index : null); }, 0);
          return;
        }
        return rename(name, to, role, function (said) { ask(to, role, said); });
      }
    });
  }

  // Naming line by line (v1.284.0; Phase 5 chapter 3, "Naming line by
  // line"; the drawing phase-5-which-lines-and-notices.html). A person says
  // who a speaker is, then the app plays each of that speaker's lines and
  // they say yes or no. One button gives the name to the lines answered
  // yes and to no other; nothing changes before it. The box sits where
  // Correct multiple lines' box sits, and the two answers stay in one place.
  // An answer is true (yes), false (no) or "skip" (v1.285.0: heard, and
  // the person could not tell; no answer is given for the line).
  var walking = null;   // { name, to, role, queue, pos, answers, unheard, stage, trail, sending, again, againAt }

  // Where the box sits: beside the transcript, level with the first line
  // in view under the Speakers strip, and under the picture where there is
  // one beside the transcript. The same place whatever line is in hand and
  // however far the transcript has scrolled, so the two answers never move.
  var walkLevel = {
    isConnected: true,
    getBoundingClientRect: function () {
      var lines = column.getBoundingClientRect();
      var top = lines.top;
      var castBox = document.getElementById("cast");
      if (castBox) { top = Math.max(top, castBox.getBoundingClientRect().bottom); }
      if (player && player.tagName === "VIDEO") {
        var picture = player.getBoundingClientRect();
        if (picture.height && picture.right <= lines.left + 1) { top = Math.max(top, picture.bottom + 8); }
      }
      return { top: Math.max(8, top) + 8 };
    }
  };

  function walkRow() {
    return walking && column ? column.querySelector('.seg[data-index="' + walking.queue[walking.pos] + '"]') : null;
  }

  function markWalk() {
    if (!column) { return; }
    var w = walking;
    var done = !w || w.stage === "done";
    Array.prototype.forEach.call(column.children, function (row) {
      var index = parseInt(row.dataset.index, 10);
      var mine = !!w && w.queue.indexOf(index) !== -1;
      row.classList.toggle("can-tick", mine);
      row.classList.toggle("in-run", mine && w.answers[index] === true);
      row.classList.toggle("said-no", mine && w.answers[index] === false);
      row.classList.toggle("said-skip", mine && w.answers[index] === "skip");
      row.classList.toggle("now-playing", mine && !done && index === w.queue[w.pos]);
    });
    document.body.classList.toggle("picking", !!w);
  }

  function stopWalking() {
    if (!walking) { return; }
    walking = null;
    window.VIEWER.pause();
    markWalk();
  }

  function walkCounts() {
    var w = walking;
    var out = { yes: 0, no: 0, unheard: 0, skipped: 0 };
    w.queue.forEach(function (index) {
      if (w.unheard[index]) { out.unheard += 1; }
      else if (w.answers[index] === true) { out.yes += 1; }
      else if (w.answers[index] === false) { out.no += 1; }
      else if (w.answers[index] === "skip") { out.skipped += 1; }
    });
    out.given = out.yes + out.unheard;
    out.left = w.queue.length - out.given;
    out.toHear = w.queue.length - out.given - out.no - out.skipped;
    return out;
  }

  // The line in hand is played, and a bar runs for as long as it lasts.
  // The cameras' files on each line (v1.287.0; Phase 12 chapter 4): while a
  // person answers yes or no on a recording with a path file, each line
  // says where the chosen officer's camera was when it was said. The place
  // for it is kept on every line, so the answers never move. It is a fact
  // under the eye: it answers no line, and the app names nobody by itself.
  function sameName(a, b) {
    function plain(text) { return String(text || "").replace(/\s+/g, " ").trim().toLowerCase(); }
    return !!plain(a) && plain(a) === plain(b);
  }
  function cameraOfficer() {
    var kept = document.getElementById("camera-officer");
    try { return kept ? JSON.parse(kept.textContent) : null; } catch (e) { return null; }
  }
  function askWalkFiles(w) {
    if (!window.VIEWER.hasPath) { return; }
    var own = cameraOfficer();
    w.files = { own: own && sameName(own.name, w.to) ? own : null, at: {} };
    if (w.files.own) { return; }
    var most = 2000;
    for (var from = 0; from < w.queue.length; from += most) {
      (function (part, first) {
        fetch("/recording/" + window.VIEWER.recording + "/path/officers", {
          method: "POST",
          credentials: "same-origin",
          headers: { "Content-Type": "application/json", "X-CSRFToken": cookie("csrftoken") },
          body: JSON.stringify({ times: part.map(function (index) { return segments[index].start; }) })
        }).then(function (answer) { return answer.ok ? answer.json() : null; }).then(function (told) {
          if (!told || !told.has_path || walking !== w) { return; }
          (told.at || []).forEach(function (row, j) {
            var metres;
            Object.keys(row.metres || {}).forEach(function (name) { if (sameName(name, w.to)) { metres = row.metres[name]; } });
            w.files.at[w.queue[first + j]] = metres;
          });
          var slot = document.querySelector("#hear-body .files-fact");
          if (slot && w.stage === "lines") { slot.innerHTML = walkFilesFact(w, w.queue[w.pos]); }
        }).catch(function () {});
      })(w.queue.slice(from, from + most), from);
    }
  }
  function walkFilesFact(w, index) {
    if (!w.files) { return ""; }
    if (w.files.own) { return UI.icon("camera") + " " + escape(w.to) + " " + escape(w.files.own.mark) + "."; }
    var metres = w.files.at[index];
    if (metres === undefined) { return ""; }
    return UI.icon("camera") + " " + escape(w.to) + "'s camera was " + (metres < 1000 ? metres + " m" : (metres / 1000).toFixed(1) + " km") + " away when this was said.";
  }

  function playWalk() {
    var w = walking;
    if (!w || w.stage !== "lines" || !player) { return; }
    var segment = segments[w.queue[w.pos]];
    var from = Math.max(0, segment.start - 0.2);
    var bar = document.querySelector("#hear-body .playbar b");
    if (bar) {
      bar.style.animation = "none";
      void bar.offsetWidth;
      bar.style.animation = "hear-play " + Math.max(0.6, (segment.end + 0.2 - from) / (player.playbackRate || 1)).toFixed(2) + "s linear forwards";
    }
    window.VIEWER.playRange(from, segment.end + 0.2);
    // The line being played gains its place line a moment after it starts,
    // and the one before loses its own, so the line in hand is brought into
    // view again once the page has settled.
    var index = w.queue[w.pos];
    [300, 900].forEach(function (wait) {
      window.setTimeout(function () {
        var row = walking === w && w.stage === "lines" && w.queue[w.pos] === index ? walkRow() : null;
        if (row) { showLine(row); }
      }, wait);
    });
  }

  function showWalk(play) {
    var body = document.getElementById("hear-body");
    var w = walking;
    if (!w || !body) { return; }
    var to = escape(w.to);
    var was = escape(w.name);
    var counts = walkCounts();
    markWalk();
    var cancel = "<a href='#' data-pick-cancel>Cancel</a>";
    if (w.stage === "done") {
      body.innerHTML = "<div class='evidence hear-done'><span class='said'><span><b>" +
        (counts.given ? (counts.given === 1 ? "1 line is " : counts.given + " lines are ") + to + "'s." : "You said yes to no line.") + "</b></span>" +
        "<span class='under'>" + (!counts.given ? "Go back and say yes to a line, or Cancel. Nothing has changed."
          : (counts.unheard ? counts.unheard + " of them you did not hear. " : "") +
            (counts.left ? say(counts.left, "line stays", "lines stay") + " " + was + ", to name next." : "That is every line of " + was + ".") +
            (counts.skipped ? " " + counts.skipped + " of those you skipped." : "")) + "</span>" +
        (counts.skipped ? "<span class='under'><a href='#' data-hear-skipped>Hear the skipped " + (counts.skipped === 1 ? "line" : "lines") + " again</a></span>" : "") +
        "</span></div>" +
        "<div class='pick-acts'><button type='button' class='primary small' data-hear-give" + (counts.given ? "" : " disabled") + ">" +
        "<span class='nm'>Give " + say(counts.given, "line", "lines") + " to " + to + "</span></button>" +
        (w.trail.length ? "<a href='#' data-hear-back>Go back</a>" : "") + cancel + "</div>";
      window.Picker.place();
      return;
    }
    var index = w.queue[w.pos];
    var segment = segments[index];
    var said = w.answers[index];
    body.innerHTML =
      "<div class='how'><p><b>Is this " + to + "?</b> The app plays each of " + was + "'s lines in turn, and the transcript follows. Say yes or no to each, or skip one you cannot tell.</p></div>" +
      "<div class='hear-now'><div class='top'><span class='mono'>" + clock(segment.start) + "</span>" +
      "<span class='grow'>line " + (w.pos + 1) + " of " + w.queue.length + (w.pos < w.began ? " · earlier in the recording" : "") + (said === undefined ? "" : said === "skip" ? " · you skipped it" : " · you said " + (said ? "yes" : "no")) + "</span>" +
      (player ? "<button type='button' class='ghost' data-hear-again title='Play this line again'>" + UI.icon("play") + " Hear again <kbd>Space</kbd></button>" : "") + "</div>" +
      (w.files ? "<p class='files-fact'>" + walkFilesFact(w, index) + "</p>" : "") +
      "<p class='said'>“" + escape(segment.text || "") + "”</p><div class='playbar'><b></b></div></div>" +
      "<div class='hear-answers'>" +
      "<button type='button' class='primary' data-hear='yes'><kbd>Y</kbd><span class='nm'>Yes, " + to + "</span></button>" +
      "<button type='button' data-hear='no'><kbd>N</kbd><span class='nm'>No, someone else</span></button>" +
      "<button type='button' class='skip' data-hear='skip' title='You cannot tell who this is: the line stays as it is, and you can hear it again at the end'><kbd>S</kbd><span class='nm'>Not sure, skip</span></button></div>" +
      "<div class='hear-progress'><span>" + counts.yes + " yes · " + counts.no + " no · " + (counts.skipped ? counts.skipped + " skipped · " : "") + counts.toHear + " to hear</span>" +
      (w.trail.length ? "<a href='#' data-hear-back>Back one line</a>" : "") + "</div>" +
      "<div class='pick-acts hear-foot'>" + (w.again ? "" : "<a href='#' data-hear-rest>The rest are all " + to + "'s</a>") +
      "<a href='#' data-hear-stop>Stop here</a>" + cancel + "</div>";
    var row = walkRow();
    if (row) { showLine(row); }
    window.Picker.place();
    if (play) { playWalk(); }
  }

  // Each answer can be taken back, newest first.
  function walkKeep() {
    var w = walking;
    w.trail.push(JSON.stringify({ pos: w.pos, answers: w.answers, unheard: w.unheard, stage: w.stage, again: w.again || null, againAt: w.againAt || 0 }));
  }

  function walkBack() {
    var w = walking;
    var was = w && w.trail.pop();
    if (!was) { return; }
    was = JSON.parse(was);
    ["pos", "answers", "unheard", "stage", "again", "againAt"].forEach(function (part) { w[part] = was[part]; });
    showWalk(true);
  }

  // The next line with no answer after this one, then any before it; with
  // none left, the count and the one button.
  function walkOn() {
    var w = walking;
    if (w.again) {
      // The second hearing: the skipped lines in turn and no others.
      w.againAt += 1;
      if (w.againAt < w.again.length) { w.pos = w.again[w.againAt]; }
      else { w.again = null; w.stage = "done"; window.VIEWER.pause(); }
      return;
    }
    var next = -1;
    for (var i = w.pos + 1; i < w.queue.length && next === -1; i += 1) { if (w.answers[w.queue[i]] === undefined) { next = i; } }
    for (var j = 0; j < w.pos && next === -1; j += 1) { if (w.answers[w.queue[j]] === undefined) { next = j; } }
    if (next === -1) { w.stage = "done"; window.VIEWER.pause(); } else { w.pos = next; }
  }

  // yes is true, false, or "skip" for a line the person cannot tell.
  function walkAnswer(yes) {
    var w = walking;
    if (!w || w.stage !== "lines") { return; }
    walkKeep();
    var index = w.queue[w.pos];
    w.answers[index] = yes;
    delete w.unheard[index];
    walkOn();
    showWalk(true);
  }

  // "The rest are all": every line not yet answered takes the name unheard,
  // and the page says how many afterwards.
  function walkRest() {
    var w = walking;
    if (!w || w.stage !== "lines") { return; }
    walkKeep();
    w.queue.forEach(function (index) {
      if (w.answers[index] === undefined) { w.answers[index] = true; w.unheard[index] = true; }
    });
    w.stage = "done";
    window.VIEWER.pause();
    showWalk(false);
  }

  // "Hear the skipped lines again" (v1.285.0), from the count: a voice
  // is easier to place once more of it has been heard.
  function walkAgain() {
    var w = walking;
    if (!w || w.stage !== "done") { return; }
    var again = [];
    w.queue.forEach(function (index, at) { if (w.answers[index] === "skip") { again.push(at); } });
    if (!again.length) { return; }
    walkKeep();
    w.again = again;
    w.againAt = 0;
    w.pos = again[0];
    w.stage = "lines";
    showWalk(true);
  }

  function walkStop() {
    var w = walking;
    if (!w || w.stage !== "lines") { return; }
    walkKeep();
    w.again = null;
    w.stage = "done";
    window.VIEWER.pause();
    showWalk(false);
  }

  // A press on a line of the transcript while the lines are being answered:
  // one of the speaker's own lines becomes the line in hand, and is played.
  function pressedWhileWalking(index) {
    var w = walking;
    var at = w ? w.queue.indexOf(index) : -1;
    if (at === -1 || w.stage !== "lines" || at === w.pos) { return; }
    walkKeep();
    w.pos = at;
    showWalk(true);
  }

  // The one button: the lines answered yes take the name, in one change.
  function walkGive() {
    var w = walking;
    if (!w || w.sending) { return; }
    var body = { from: w.name, to: w.to, role: w.role, yes: [], no: [], unheard: [], skipped: [] };
    w.queue.forEach(function (index) {
      var id = segments[index].id;
      if (w.unheard[index]) { body.unheard.push(id); }
      else if (w.answers[index] === true) { body.yes.push(id); }
      else if (w.answers[index] === false) { body.no.push(id); }
      else if (w.answers[index] === "skip") { body.skipped.push(id); }
    });
    var given = body.yes.length + body.unheard.length;
    if (!given) { return; }
    w.sending = true;
    fetch("/recording/" + window.VIEWER.recording + "/speaker/by-line", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-CSRFToken": cookie("csrftoken") },
      body: JSON.stringify(body)
    }).then(function (answer) { return answer.json(); }).then(function (said) {
      if (said.error) { w.sending = false; UI.toast(said.error, { problem: true, icon: "warning" }); return; }
      // The page comes back with what the change did above the transcript,
      // and the box asks who is next.
      try {
        window.sessionStorage.setItem("speakers-next", JSON.stringify({
          recording: String(window.VIEWER.recording), to: w.to, given: given, walked: said.left ? w.name : "",
          no: body.no.length, skipped: body.skipped.length,
          notHeard: w.queue.length - given - body.no.length - body.skipped.length
        }));
      } catch (ignored) { /* the line above the transcript still says it */ }
      window.Picker.forget(window.VIEWER.recording);
      reloadTold();
    }).catch(function () { w.sending = false; UI.toast("The app did not answer. Try again.", { problem: true, icon: "warning" }); });
  }

  function walkLines(name, to, role, pressed) {
    if (!window.Picker || !window.Picker.sheet || !column) { return; }
    var queue = [];
    segments.forEach(function (segment, index) { if (segment.speaker === name) { queue.push(index); } });
    if (!queue.length) { return; }
    // The line that was pressed is theirs already: the person just said so.
    var answers = {};
    var began = typeof pressed === "number" ? queue.indexOf(pressed) : -1;
    if (began !== -1) { answers[pressed] = true; }
    // The box begins where the person is (v1.289.1; the maintainer's word of
    // 2026-12-16: starting "all the way back at the top" was "jarring and
    // confusing"): at the Speaker's next line after the one pressed, going
    // on down; the lines before it come round after the last, as walkOn has
    // always taken them. With no line pressed it begins at the first.
    var pos = queue.length;
    for (var after = began + 1; after < queue.length && pos === queue.length; after += 1) { if (answers[queue[after]] === undefined) { pos = after; } }
    for (var before = 0; before < began && pos === queue.length; before += 1) { if (answers[queue[before]] === undefined) { pos = before; } }
    stopCorrecting();
    walking = {
      name: name, to: to, role: role || "", queue: queue, answers: answers, unheard: {}, trail: [], sending: false,
      pos: Math.min(pos, queue.length - 1), stage: pos < queue.length ? "lines" : "done", files: null, began: began
    };
    askWalkFiles(walking);
    window.Picker.sheet({
      className: "pick hear",
      besideLines: { column: column, level: function () { return walkLevel; } },
      html: "<div class='q'><b>Lines for " + escape(to) + "</b><button type='button' class='ghost tiny x' title='Close (Esc)'>Esc</button></div><div id='hear-body'></div>",
      onClick: function (event) {
        var answer = event.target.closest("[data-hear]");
        if (answer) { walkAnswer(answer.dataset.hear === "skip" ? "skip" : answer.dataset.hear === "yes"); return; }
        if (event.target.closest("[data-hear-again]")) { playWalk(); return; }
        if (event.target.closest("[data-hear-give]")) { walkGive(); return; }
        var link = event.target.closest("a[href='#']");
        if (!link) { return; }
        event.preventDefault();
        if (link.hasAttribute("data-hear-back")) { walkBack(); }
        else if (link.hasAttribute("data-hear-skipped")) { walkAgain(); }
        else if (link.hasAttribute("data-hear-rest")) { walkRest(); }
        else if (link.hasAttribute("data-hear-stop")) { walkStop(); }
        else if (link.hasAttribute("data-pick-cancel")) { window.Picker.close(); }
      },
      onKey: function (event) {
        var w = walking;
        if (!w) { return false; }
        var key = event.key.length === 1 ? event.key.toLowerCase() : event.key;
        // A plain key belongs to the box while it is open, so a stray E or
        // D does nothing on the page behind it; Tab, Esc and the browser's
        // own combinations go on as ever.
        if (event.ctrlKey || event.altKey || event.metaKey) { return false; }
        var plain = key === "Enter" || key.length === 1 || /^Arrow/.test(key);
        if (w.stage === "done") {
          if (key === "Enter") { walkGive(); }
          return plain;
        }
        if (key === "y") { walkAnswer(true); }
        else if (key === "n") { walkAnswer(false); }
        else if (key === "s") { walkAnswer("skip"); }
        else if (key === " ") { playWalk(); }
        // Enter answers nothing while lines are still being heard.
        return plain;
      }
    });
    showWalk(true);
  }

  // Who next? (v1.284.0): after one speaker, the speakers still with no
  // name, the one just left first, each a press away from the same two steps.
  function whoNext(at) {
    if (!window.Picker || !window.Picker.sheet || !column) { return; }
    var chips = Array.prototype.slice.call(document.querySelectorAll(".speakerchip[data-unnamed]"));
    var left = chips.map(function (chip) {
      var name = chip.dataset.name;
      var lines = [];
      segments.forEach(function (segment, index) { if (segment.speaker === name) { lines.push(index); } });
      return { name: name, colour: chip.style.getPropertyValue("--speaker"), lines: lines };
    }).filter(function (one) { return one.lines.length && !systemNames[one.name]; });
    left.sort(function (a, b) { return (b.name === at.walked) - (a.name === at.walked); });
    // What was left under the speaker just named (v1.285.0): one kind
    // in words, more than one as the count of each.
    var kinds = [[at.no || 0, " you said no to", "the ones you said no to"], [at.skipped || 0, " you skipped", "the ones you skipped"],
      [at.notHeard || 0, " not heard", "not heard yet"]].filter(function (kind) { return kind[0]; });
    var leftAs = !kinds.length ? "the ones you said no to" : kinds.length === 1 ? kinds[0][2]
      : kinds.map(function (kind) { return kind[0] + kind[1]; }).join(", ");
    var heard = {};
    var rows = left.map(function (one, n) {
      var key = n < 9 ? String(n + 1) : "";
      return "<div class='opt' data-next='" + n + "'" + (key ? " data-key='" + key + "'" : "") + "><kbd>" + key + "</kbd>" +
        "<span class='dot' style='--speaker: " + escape(one.colour) + "'></span>" +
        "<span class='nm' style='--speaker: " + escape(one.colour) + "'>" + escape(one.name) + "</span>" +
        "<span class='facts'>" + say(one.lines.length, "line", "lines") + (one.name === at.walked ? " · " + leftAs : "") + "</span>" +
        "<span class='hear'>" + (player ? "<button type='button' class='hear-else' title='Play a line of this speaker; press again for the next'>" + UI.icon("play") + "</button>" : "") + "</span></div>";
    }).join("");
    function open(n) {
      var one = left[n];
      if (!one) { return; }
      var row = column.querySelector('.seg[data-index="' + one.lines[0] + '"]');
      if (row) { showLine(row); }
      // Opened by its first line, which is not counted as answered.
      whoIs(one.name, one.lines[0], null, true);
    }
    window.Picker.sheet({
      className: "pick next",
      besideLines: { column: column, level: function () { return walkLevel; } },
      html: "<div class='q'><b>" + (left.length ? "Who next?" : "Every speaker here has a name") + "</b><button type='button' class='ghost tiny x' title='Close (Esc)'>Esc</button></div>" +
        "<div class='evidence'><span class='said'>" + (at.given === 1 ? "1 line is" : at.given + " lines are") + " now " + escape(at.to) + "'s. Undo, above the transcript, takes it back.</span></div>" +
        (left.length ? "<div class='grp'><div class='gh'>Still to name on this recording</div>" + rows + "</div>" : "") +
        "<div class='manage small muted'>" + (left.length ? "Each goes the same way: say who it is, then yes or no to each line. " : "") +
        "<span class='links'><a href='#' data-pick-cancel>" + (left.length ? "Done for now" : "Close") + "</a></span></div>",
      onClick: function (event) {
        if (event.target.closest("[data-pick-cancel]")) { event.preventDefault(); window.Picker.close(); return; }
        var opt = event.target.closest(".opt[data-next]");
        if (!opt) { return; }
        var n = parseInt(opt.dataset.next, 10);
        if (event.target.closest(".hear-else")) {
          // One line of theirs, and the next at each press.
          var one = left[n];
          var segment = segments[one.lines[(heard[n] || 0) % one.lines.length]];
          heard[n] = (heard[n] || 0) + 1;
          window.VIEWER.playRange(Math.max(0, segment.start - 0.2), segment.end + 0.2);
          return;
        }
        open(n);
      },
      onKey: function (event) {
        if (/^[1-9]$/.test(event.key)) { if (left[parseInt(event.key, 10) - 1]) { open(parseInt(event.key, 10) - 1); } return true; }
        return false;
      }
    });
  }

  // Back from the one button: the box asks who is next, once the
  // transcript is on the page (openWhereAsked calls this).
  function askWhoNext() {
    var at = null;
    try {
      at = JSON.parse(window.sessionStorage.getItem("speakers-next") || "null");
      window.sessionStorage.removeItem("speakers-next");
    } catch (ignored) { at = null; }
    if (at && at.recording === String(window.VIEWER.recording) && at.to) {
      window.setTimeout(function () { whoNext(at); }, 0);
    }
  }

  // The notice after lines were taken unheard: its link opens Correct
  // multiple lines, where a wrong one is put right.
  var unheardLink = document.getElementById("unheard-correct");
  if (unheardLink) {
    unheardLink.addEventListener("click", function (event) { event.preventDefault(); correctLines([]); });
  }

  // Correct multiple lines (v1.283.0; Phase 5 chapter 3; the drawing
  // phase-5-some-lines-and-joining.html). Two steps: tick the lines in the
  // transcript, whoever each is under, then say who said them. The box sits
  // beside the transcript so every line stays in view, and no line moves.
  var correcting = null;   // { list: [indexes, in order], last, prefer, step }

  function canTick(index) {
    var segment = segments[index];
    return !!segment && !systemNames[segment.speaker];
  }

  function markTicks() {
    if (!column) { return; }
    Array.prototype.forEach.call(column.children, function (row) {
      var index = parseInt(row.dataset.index, 10);
      row.classList.toggle("can-tick", !!correcting && canTick(index));
      row.classList.toggle("in-run", !!correcting && correcting.list.indexOf(index) !== -1);
    });
    document.body.classList.toggle("picking", !!correcting);
  }

  function stopCorrecting() {
    if (!correcting) { return; }
    correcting = null;
    hearing += 1;
    markTicks();
  }

  function say(count, one, many) { return count + " " + (count === 1 ? one : many); }
  function andList(names) {
    return names.length < 2 ? names.join("") : names.slice(0, -1).join(", ") + " and " + names[names.length - 1];
  }

  // Who the ticked lines are under now, in the order they come.
  function holdersOf(list) {
    var out = [];
    list.forEach(function (index) {
      var name = segments[index].speaker || "";
      var one = out.filter(function (held) { return held.name === name; })[0];
      if (!one) { one = { name: name, lines: [] }; out.push(one); }
      one.lines.push(index);
    });
    return out;
  }

  function linesUnder(name) {
    return segments.filter(function (segment) { return segment.speaker === name; }).length;
  }

  function stepsHtml(on) {
    function step(n, words) {
      return "<span class='step" + (n === on ? " on" : n < on ? " done" : "") + "'><span class='num'>" + n + "</span>" + words + "</span>";
    }
    return "<div class='steps'>" + step(1, "Tick the lines") + "<span class='bar'></span>" + step(2, "Say who said them") + "</div>";
  }

  // The count, and under it whose the ticked lines are now, each with a
  // link that unticks that speaker's lines in one press.
  function ticksHtml(list) {
    if (!list.length) { return "<span>No line ticked yet</span>"; }
    var holders = holdersOf(list);
    var first = clock(segments[list[0]].start);
    var words = say(list.length, "line", "lines") + " ticked" +
      (list.length > 1 ? ", from " + first + " to " + clock(segments[list[list.length - 1]].start) : ", at " + first);
    return "<span>" + words + "</span><span class='under'>" + (holders.length === 1
      ? "all under " + escape(holders[0].name || "no speaker")
      : holders.map(function (one, n) {
        return "<span>" + one.lines.length + " under " + escape(one.name || "no speaker") +
          "<a href='#' data-pick-drop='" + n + "'>untick</a></span>";
      }).join("")) + "</span>";
  }

  function firstTicked() {
    return correcting && correcting.list.length && column ? column.querySelector('.seg[data-index="' + correcting.list[0] + '"]') : null;
  }

  // Step 1: the box that counts the ticks.
  function correctLines(list, prefer) {
    if (!window.Picker || !window.Picker.sheet || !column) { return; }
    list = (list || []).filter(canTick).sort(function (a, b) { return a - b; });
    correcting = { list: list, last: list.length ? list[list.length - 1] : null, prefer: prefer || "", step: 1 };
    markTicks();
    window.Picker.sheet({
      className: "pick",
      besideLines: { column: column, level: firstTicked },
      html: "<div class='q'><b>Correct multiple lines</b><button type='button' class='ghost tiny x' title='Close (Esc)'>Esc</button></div>" +
        stepsHtml(1) +
        "<div class='how'><p><b>" + (prefer ? "Tick each line that is really " + escape(prefer) + "'s." : "Tick each line that has the wrong speaker.") + "</b></p>" +
        "<p>Press a line in the transcript to tick it, and again to untick it. The lines can be under different names: they all go to the one speaker you choose next.</p>" +
        "<p class='tip'>A long stretch? Tick its first line, scroll down, then hold Shift and press its last line: every line in between is ticked.</p></div>" +
        "<div class='evidence'><span class='said' id='pick-count'>" + ticksHtml(list) + "</span></div>" +
        "<div class='pick-acts'><button type='button' class='primary small' data-pick-next" + (list.length ? "" : " disabled") + ">Next: say who said them</button>" +
        "<a href='#' data-pick-clear>Untick all</a><a href='#' data-pick-cancel>Cancel</a></div>",
      onClick: function (event) {
        var drop = event.target.closest("[data-pick-drop]");
        if (drop) {
          event.preventDefault();
          var gone = holdersOf(correcting.list)[parseInt(drop.dataset.pickDrop, 10)];
          if (gone) { correcting.list = correcting.list.filter(function (index) { return gone.lines.indexOf(index) === -1; }); }
          showTicks();
          return;
        }
        if (event.target.closest("[data-pick-clear]")) { event.preventDefault(); correcting.list = []; correcting.last = null; showTicks(); return; }
        if (event.target.closest("[data-pick-cancel]")) { event.preventDefault(); window.Picker.close(); return; }
        if (event.target.closest("[data-pick-next]")) { sayWho(); }
      },
      onKey: function (event) {
        if (event.key === "Enter" && correcting && correcting.list.length) { sayWho(); return true; }
        return false;
      }
    });
  }
  window.VIEWER.correctLines = correctLines;

  function showTicks() {
    markTicks();
    var count = document.getElementById("pick-count");
    if (count) { count.innerHTML = ticksHtml(correcting.list); }
    var box = window.Picker.box();
    var next = box ? box.querySelector("[data-pick-next]") : null;
    if (next) { next.disabled = !correcting.list.length; }
    window.Picker.place();
  }

  // A press on a line while correcting. Step 1: it is ticked or unticked,
  // and with Shift held every line from the last one pressed to this one is
  // ticked. Step 2: it is added or taken out, and the last line left stays.
  function pressedWhileCorrecting(index, stretch) {
    if (!canTick(index)) { return; }
    var list = correcting.list.slice();
    var where = list.indexOf(index);
    if (correcting.step === 1 && stretch && correcting.last !== null && correcting.last !== index) {
      for (var i = Math.min(correcting.last, index); i <= Math.max(correcting.last, index); i += 1) {
        if (list.indexOf(i) === -1 && canTick(i)) { list.push(i); }
      }
    } else if (where === -1) { list.push(index); }
    else if (correcting.step === 1 || list.length > 1) { list.splice(where, 1); }
    list.sort(function (a, b) { return a - b; });
    correcting.list = list;
    correcting.last = index;
    if (correcting.step === 2) { sayWho(); } else { showTicks(); }
  }

  // The ticked lines played one after another, each as it was said.
  var hearing = 0;
  function hearLines(list) {
    hearing += 1;
    var mine = hearing;
    var at = 0;
    function next() {
      if (mine !== hearing || at >= list.length || !player) { return; }
      var segment = segments[list[at]];
      at += 1;
      window.VIEWER.playRange(Math.max(0, segment.start - 0.2), segment.end + 0.2);
      window.setTimeout(next, Math.max(600, (segment.end - segment.start + 0.4) * 1000 / (player.playbackRate || 1)) + 250);
    }
    next();
  }

  // Step 2: who said them. The list as everywhere, a new speaker first.
  function sayWho() {
    if (!correcting || !correcting.list.length) { return; }
    correcting.step = 2;
    hearing += 1;
    var list = correcting.list.slice();
    var many = list.length > 1;
    var holders = holdersOf(list);
    var held = {};
    holders.forEach(function (one) { held[one.name] = one.lines.length; });
    var lastRow = column.querySelector('.seg[data-index="' + list[list.length - 1] + '"]');
    var names = holders.map(function (one) { return one.name || "no speaker"; });
    var foot = (many ? "These " + list.length + " lines go" : "This line goes") + " to whoever you choose. ";
    if (holders.length === 1) {
      var kept = linesUnder(holders[0].name) - list.length;
      foot += kept ? names[0] + " keeps the other " + kept + " here. " : names[0] + " has no other line here. ";
    } else {
      foot += "Any already under that speaker stay as they are. ";
    }
    foot += "Undo puts it back.";
    markTicks();
    window.Picker.open({
      recording: window.VIEWER.recording,
      float: lastRow ? lastRow.querySelector(".who .name") || lastRow : column,
      besideLines: { column: column, level: firstTicked },
      stays: true,
      fresh: true,
      head: "<div class='q'><b>Correct multiple lines</b><button type='button' class='ghost tiny x' title='Close (Esc)'>Esc</button></div>" + stepsHtml(2),
      question: many ? "Who said these " + list.length + " lines?" : "Who said this line?",
      quote: many ? clock(segments[list[0]].start) + " to " + clock(segments[list[list.length - 1]].start) : "\u201c" + (segments[list[0]].text || "").slice(0, 80) + "\u201d",
      hearThem: player ? function () { hearLines(list); } : null,
      hearWords: many ? "Hear them" : "Hear it",
      hearTitle: many ? "Play these lines one after another" : "Play this line",
      tip: (many ? "They are" : "It is") + " now under " + andList(names) + ". Choose who really said " + (many ? "them" : "it") + ".",
      holders: held,
      total: list.length,
      currentPill: many ? "has them now" : "has it now",
      prefer: correcting.prefer,
      at: segments[list[0]].start,
      play: function (start, end) { hearing += 1; window.VIEWER.playRange(start, end); },
      newGo: many ? "Add and give these lines" : "Add and give this line",
      footWords: foot,
      backToLines: function () { correctLines(list, correcting ? correcting.prefer : ""); },
      onPick: function (name, role) { return giveLines(list, name, role); }
    });
  }

  var correctButton = document.getElementById("correct-lines");
  if (correctButton) {
    correctButton.addEventListener("click", function () {
      if (correcting) { window.Picker.close(); return; }
      correctLines([]);
    });
  }

  // A line brought into view inside the transcript alone, just under the
  // Speakers strip when that stays pinned; the page itself stays put.
  function showLine(row) {
    var pane = row.parentElement;
    while (pane && pane !== document.body) {
      var flow = window.getComputedStyle(pane).overflowY;
      if ((flow === "auto" || flow === "scroll") && pane.scrollHeight > pane.clientHeight + 1) { break; }
      pane = pane.parentElement;
    }
    if (!pane || pane === document.body) { row.scrollIntoView({ block: "center" }); return; }
    var frame = pane.getBoundingClientRect();
    var top = frame.top;
    var castBox = document.getElementById("cast");
    if (castBox && pane.contains(castBox) && window.getComputedStyle(castBox).position === "sticky") {
      top = Math.max(top, castBox.getBoundingClientRect().bottom);
    }
    var at = row.getBoundingClientRect();
    if (at.top < top + 4 || at.bottom > Math.min(frame.bottom, window.innerHeight) - 4) {
      pane.scrollTop += at.top - top - 4;
    }
  }

  // Opened by the case's Speakers tab (v1.260.0): ?name=next brings the
  // transcript to the first speaker without a name, with the list open.
  function nameNext() {
    var chip = document.querySelector(".speakerchip[data-unnamed]");
    if (!chip) { UI.toast("Every speaker on this recording has a name."); return; }
    var name = chip.dataset.name;
    // The speaker's first line is brought into view, scrolling the
    // transcript alone, and the list opens by it.
    var index = firstLineOf(name);
    var row = index !== null && column ? column.querySelector('.seg[data-index="' + index + '"]') : null;
    if (row) { showLine(row); }
    whoIs(name, index);
  }
  window.VIEWER.nameNext = nameNext;

  // One line given to somebody else (v1.142.0).
  function pickSpeakerFor(index, fromWhole) {
    var segment = segments[index];
    var row = column ? column.children[index] : null;
    if (!segment || !window.Picker) { return; }
    var manage = document.getElementById("manage-speakers");
    stopCorrecting();
    window.Picker.open({
      recording: window.VIEWER.recording,
      anchor: row,
      float: row ? row.querySelector(".who .name") || row : null,
      back: fromWhole ? function () { whoIs(segment.speaker, index); } : null,
      // A line's own list (v1.283.0): a new speaker first, and the way to
      // several lines at its foot. The Call system's line is only given away.
      fresh: !systemNames[segment.speaker],
      multi: systemNames[segment.speaker] ? null : function () { correctLines([index]); },
      question: "Whose line is this?",
      quote: "“" + (segment.text || "").slice(0, 80) + "”",
      current: segment.speaker,
      // The line's own moment (v1.237.0): who was here when it was said.
      at: segment.start,
      play: function (start, end) { window.VIEWER.playRange(start, end); },
      manageUrl: manage ? manage.dataset.href : "",
      onPick: function (name, role) { return giveLines([index], name, role); }
    });
  }

  // Listen again (v1.283.0; Phase 5 chapter 2): one quiet line under the
  // Undo line while the voice reads the speakers whose lines were moved,
  // and what it did; a press where it could not.
  (function () {
    var line = document.getElementById("voices-again-line");
    if (!line) { return; }
    var words = line.querySelector(".words");
    var button = document.getElementById("voices-again");
    function show(told) {
      told = told || {};
      line.hidden = !told.words;
      line.dataset.state = told.state || "";
      if (words) { words.textContent = told.words || ""; }
      if (button) { button.hidden = !told.again; }
      if (told.state === "listening") { window.setTimeout(ask, 5000); }
    }
    function ask() {
      fetch("/recording/" + window.VIEWER.recording + "/voices/again", { credentials: "same-origin" })
        .then(function (answer) { return answer.json(); })
        .then(show)
        .catch(function () { window.setTimeout(ask, 15000); });
    }
    if (line.dataset.state === "listening") { window.setTimeout(ask, 5000); }
    if (button) {
      button.addEventListener("click", function () {
        button.disabled = true;
        fetch("/recording/" + window.VIEWER.recording + "/voices/again", {
          method: "POST",
          headers: { "X-CSRFToken": cookie("csrftoken") }
        }).then(function (answer) { return answer.json(); }).then(function (told) {
          button.disabled = false;
          if (told.error) { UI.toast(told.error, { problem: true, icon: "warning" }); return; }
          show(told);
        }).catch(function () { button.disabled = false; UI.toast("The app did not answer. Try again.", { problem: true, icon: "warning" }); });
      });
    }
  }());

  function reloadSegments() {
    if (!window.VIEWER.hasTranscript) { return; }
    fetch("/recording/" + window.VIEWER.recording + "/segments")
      .then(function (answer) { return answer.json(); })
      .then(function (body) {
        var fresh = body.segments || [];
        // As many lines as before: only the rows that changed are built again.
        var sameCount = !!column && fresh.length === segments.length && fresh.length === column.children.length;
        segments = fresh;
        momentNotes = body.moment_notes || [];
        wordTiming = body.word_timestamps;
        translationState = body.translation || null;
        applyTextSwitch();
        if (sameCount) { redrawChanged(); } else { draw(); }
        here = -1;
        if (player) { follow(); }
        if (search && search.value.trim()) { look(); }
      })
      .catch(function () { /* the next change will bring it */ });
  }

  // The speakers pass over a Live recording (v1.94.0): while it runs the
  // transcript is asked for again every few seconds, and when it lands the
  // labels change in place and the notice goes.
  var passNotice = document.getElementById("speakers-pass");
  function watchSpeakersPass() {
    if (!passNotice || passNotice.hidden) { return; }
    fetch("/recording/" + window.VIEWER.recording + "/segments")
      .then(function (answer) { return answer.json(); })
      .then(function (body) {
        if (body.speakers_pass === "waiting" || body.speakers_pass === "running") {
          window.setTimeout(watchSpeakersPass, 5000);
          return;
        }
        passNotice.hidden = true;
        if (body.speakers_pass === "done") {
          reloadSegments();
          UI.toast("The speakers were matched over the whole recording.");
        }
      })
      .catch(function () { window.setTimeout(watchSpeakersPass, 10000); });
  }
  if (passNotice && !passNotice.hidden) { window.setTimeout(watchSpeakersPass, 5000); }

  // The English or the words as spoken (ADR 0026, v1.162.0) ----------------
  //
  // One switch in the transcript's head, shown only when the English is the
  // chat engine's; the choice is remembered in the browser as the tab is.
  var textSwitch = document.getElementById("text-switch");
  var textSwitchWords = document.getElementById("text-switch-words");
  var englishState = document.getElementById("english-state");
  var lookingAgain = false;
  var watchingTranslation = false;

  function setTextMode(which) {
    if (which !== "english" && which !== "spoken") { return; }
    if (textMode === which) { applyTextSwitch(); return; }
    textMode = which;
    try {
      window.localStorage.setItem("text", which);
    } catch (ignored) { /* a browser that forbids storage forgets it */ }
    applyTextSwitch();
    draw();
    here = -1;
    if (player) { follow(); }
    if (search && search.value.trim()) { look(); }
  }

  function applyTextSwitch() {
    if (!textSwitch) { return; }
    var engines = !!(translationState && translationState.by_engine);
    var anyEnglish = segments.some(function (one) { return !!one.english; });
    var anyWaiting = segments.some(function (one) { return !!one.awaits; });
    textSwitch.hidden = !(engines && (anyEnglish || anyWaiting));
    if (textSwitch.hidden) { return; }
    Array.prototype.forEach.call(textSwitch.querySelectorAll("button[data-text]"), function (button) {
      button.classList.toggle("on", button.dataset.text === textMode);
    });
    var spokenCount = segments.filter(function (one) { return one.language && one.language.indexOf("en") !== 0; }).length;
    if (textSwitchWords) {
      // What still waits: on its way, or left by a run that has ended
      // (v1.256.0), which "to follow" would promise wrongly.
      var left = translationState && translationState.left;
      var waitingWords = !anyWaiting ? "" : (left
        ? " · " + left.count + (left.count === 1 ? " line has no English" : " lines have no English")
        : " · English to follow");
      textSwitchWords.textContent = textMode === "english"
        ? "Translated by the office's language model from the words as spoken · " + segments.length + " lines" + waitingWords
        : "The words as spoken, as the recogniser heard them · " + spokenCount + " lines in another language, " + (segments.length - spokenCount) + " in English";
    }
    if (englishState && translationState) {
      englishState.textContent = translationState.words || "";
      englishState.hidden = !translationState.words;
      englishState.className = "pill " + (translationState.tone || "");
    }
    // The percentage as a bar beside the pill while a run works (v1.256.0).
    if (englishBar) {
      englishBar.hidden = !(translationState && translationState.working);
      englishBar.firstElementChild.style.width = ((translationState && translationState.percent) || 0) + "%";
    }
    showLeftOut();
    if (translationState && translationState.pending) { watchTranslation(); }
  }

  // Lines left without an English (Phase 1 chapter 7, v1.256.0): the strip
  // over the transcript says how many, why and where, in the server's
  // words, and has the button that asks for them again.
  var englishBar = document.getElementById("english-bar");
  var leftStrip = document.getElementById("english-left");
  var leftTry = document.getElementById("english-left-try");
  var leftShow = document.getElementById("english-left-show");
  function showLeftOut() {
    if (!leftStrip) { return; }
    var left = translationState && translationState.by_engine ? translationState.left : null;
    leftStrip.hidden = !left;
    if (!left) { return; }
    document.getElementById("english-left-head").textContent = left.head || "";
    document.getElementById("english-left-why").textContent = left.why || "";
    document.getElementById("english-left-marked").textContent = left.marked || "";
    document.getElementById("english-left-others").textContent = left.others || "";
    leftTry.textContent = left.count === 1 ? "Try this line again" : "Try these lines again";
    leftTry.disabled = !left.may_try;
    leftTry.title = left.may_try
      ? "Ask the language model for these lines once more, each by itself with its neighbours for sense."
      : "The language model is off or away, so nothing can be asked of it now.";
  }
  if (leftShow) {
    leftShow.addEventListener("click", function () {
      var index = -1;
      segments.some(function (segment, n) { if (segment.awaits) { index = n; return true; } return false; });
      var row = index >= 0 && column ? column.children[index] : null;
      if (!row) { return; }
      if (window.VIEWER.openTab) { window.VIEWER.openTab("transcript"); }
      row.scrollIntoView({ block: "center", behavior: "smooth" });
      row.classList.add("lit");
      window.setTimeout(function () { row.classList.remove("lit"); }, 2400);
    });
  }
  if (leftTry) {
    leftTry.addEventListener("click", function () {
      leftTry.disabled = true;
      fetch("/recording/" + window.VIEWER.recording + "/translate-again", {
        method: "POST",
        headers: { "X-CSRFToken": cookie("csrftoken") }
      }).then(function (answer) { return answer.json(); })
        .then(function (told) {
          if (told.error) { UI.toast(told.error); leftTry.disabled = false; return; }
          UI.toast(told.queued ? "The English is on its way." : (told.words || "English to follow"));
          if (translationState) {
            translationState.pending = true;
            translationState.left = null;
            translationState.tone = "warn";
            translationState.words = told.words || "English to follow";
          }
          draw();
          applyTextSwitch();
        })
        .catch(function () { leftTry.disabled = false; UI.toast("That could not be asked for."); });
    });
  }

  if (textSwitch) {
    textSwitch.addEventListener("click", function (event) {
      var button = event.target.closest("button[data-text]");
      if (button) { setTextMode(button.dataset.text); }
    });
  }

  // While the English is on its way the page asks where it stands every
  // five seconds (v1.256.0; the whole transcript every fifteen before), a
  // small answer of counts that moves the percentage. The transcript itself
  // is asked for again only when more lines have landed or the run has
  // ended, and the rows whose English landed are built again in place.
  function watchTranslation() {
    if (watchingTranslation) { return; }
    watchingTranslation = true;
    window.setTimeout(function () {
      watchingTranslation = false;
      var before = translationState || {};
      fetch("/recording/" + window.VIEWER.recording + "/english")
        .then(function (answer) { return answer.json(); })
        .then(function (state) {
          if (!state || state.error) { return null; }
          var landed = state.written !== before.written || state.state !== before.state || !!state.pending !== !!before.pending;
          translationState = state;
          if (!landed) { applyTextSwitch(); return null; }
          return fetch("/recording/" + window.VIEWER.recording + "/segments")
            .then(function (answer) { return answer.json(); })
            .then(function (body) {
              var fresh = body.segments || [];
              translationState = body.translation || null;
              var sameCount = !!column && fresh.length === segments.length && fresh.length === column.children.length;
              segments = fresh;
              momentNotes = body.moment_notes || [];
              wordTiming = body.word_timestamps;
              if (sameCount) { redrawChanged(); } else { draw(); }
              applyTextSwitch();
              if (search && search.value.trim()) { look(); }
            });
        })
        .catch(function () { /* the next look tries again */ })
        .then(function () { if (translationState && translationState.pending) { watchTranslation(); } });
    }, 5000);
  }

  if (channel) {
    channel.onmessage = function (event) {
      var said = event.data || {};
      if (said.kind === "seek") {
        window.VIEWER.seek(said.at);
      } else if (said.kind === "play") {
        window.VIEWER.play();
      } else if (said.kind === "pause") {
        window.VIEWER.pause();
      } else if (said.kind === "step") {
        step(said.by || 0);
        if (said.play) { window.VIEWER.play(); }
      } else if (said.kind === "window-time") {
        // The Speakers window has a player of its own. While it plays, the
        // sound is its and this page follows along; when it pauses, the
        // page's player takes its place quietly, so Play here carries on.
        if (said.playing && player && !player.paused) { player.pause(); }
        if (player && player.paused && Math.abs(player.currentTime - said.at) > 1) {
          player.currentTime = said.at;
        }
        followAt(said.at || 0);
      } else if (said.kind === "show") {
        window.VIEWER.showSegment(said.at);
      } else if (said.kind === "range") {
        if (!window.CLIPS) { return; }
        if (said.from === null || said.from === undefined) { window.CLIPS.clear(); }
        else { window.CLIPS.mark(said.from, said.to); }
      } else if (said.kind === "refresh") {
        document.dispatchEvent(new CustomEvent("changed-elsewhere"));
        if (window.CLIPS) { window.CLIPS.load(); }
      } else if (said.kind === "segments-changed") {
        reloadSegments();
      } else if (said.kind === "speakers-changed") {
        window.location.reload();
      } else if (said.kind === "window-open") {
        if (said.panel !== "speakers") {
          markAway(said.panel, true);
          var on = document.querySelector(".tab.on");
          if (on && on.dataset.panel === said.panel) { openTab("transcript"); }
        }
      } else if (said.kind === "window-closed") {
        markAway(said.panel, false);
      }
    };

    // The time, a few times a second, with the line being spoken.
    var lastTold = -1;
    if (player) {
      player.addEventListener("timeupdate", function () {
        var now = Math.floor(player.currentTime * 4);
        if (now === lastTold) { return; }
        lastTold = now;
        tell({ kind: "time", at: player.currentTime, here: here, playing: !player.paused });
      });
      player.addEventListener("pause", function () {
        tell({ kind: "time", at: player.currentTime, here: here, playing: false });
      });
      player.addEventListener("play", function () {
        tell({ kind: "time", at: player.currentTime, here: here, playing: true });
      });
    }
    window.addEventListener("beforeunload", function () { tell({ kind: "page-closed" }); });
  }

  // Mark reviewed, and Not reviewed after all (Phase 9 chapter 3) -------------
  //
  // One question first, with what the app knows (how many notes this person
  // left here); then the pill and the buttons change in place, and the toast
  // names the person's next recording to do.

  (function () {
    var mark = document.getElementById("mark-reviewed");
    var unmark = document.getElementById("unmark-reviewed");
    var pill = document.getElementById("assignment-pill");
    var next = document.getElementById("next-assigned");
    if (!mark || !unmark) { return; }

    function send(fields) {
      var body = new URLSearchParams();
      Object.keys(fields).forEach(function (key) { body.append(key, fields[key]); });
      return fetch("/recording/" + mark.dataset.recording + "/reviewed", {
        method: "POST",
        headers: { "Content-Type": "application/x-www-form-urlencoded", "X-CSRFToken": cookie("csrftoken") },
        body: body.toString()
      }).then(function (answer) { return answer.json(); });
    }

    function settle(told) {
      mark.hidden = told.reviewed;
      unmark.hidden = !told.reviewed;
      if (pill) {
        pill.textContent = told.reviewed ? told.words : "Assigned to you";
        pill.classList.toggle("ok", told.reviewed);
        pill.classList.toggle("on", !told.reviewed);
      }
      if (next) {
        next.hidden = !(told.reviewed && told.next);
        if (told.next) { next.href = told.next.url; next.textContent = "Next: " + told.next.title; }
      }
    }

    mark.addEventListener("click", function () {
      var notes = Number(mark.dataset.notes || 0);
      var none = notes === 0;
      UI.confirm({
        title: "Mark " + mark.dataset.title + " as reviewed?",
        body: none
          ? "You have left no note on it. Mark it reviewed with nothing to note?"
          : "You have left " + notes + " note" + (notes === 1 ? "" : "s") + " on it. The team will see it as reviewed by you, today.",
        ok: none ? "Nothing to note, mark it" : "Mark reviewed",
        cancel: "Not yet"
      }).then(function (yes) {
        if (!yes) { return; }
        send({ action: "mark", nothing: none ? "1" : "" }).then(function (told) {
          if (!told.ok) { UI.toast("That could not be marked.", { problem: true, icon: "warning" }); return; }
          settle(told);
          UI.toast("Marked reviewed." + (told.next ? " Next: " + told.next.title : ""), { icon: "ok" });
        });
      });
    });

    unmark.addEventListener("click", function () {
      send({ action: "unmark" }).then(function (told) {
        if (!told.ok) { UI.toast("That could not be taken back.", { problem: true, icon: "warning" }); return; }
        settle(told);
        UI.toast("Not reviewed after all.", { icon: "ok" });
      });
    });
  })();

  // The shortcuts overlay and the pop-out --------------------------------------
  //
  // Both were lost in v1.46.0, when the sheet's code around them was replaced;
  // Escape and ? threw on the missing overlay until v1.49.0 put them back.

  var overlay = document.getElementById("shortcuts");
  function shortcuts(show) { if (overlay) { overlay.hidden = !show; } }
  var openShortcuts = document.getElementById("open-shortcuts");
  if (openShortcuts) {
    openShortcuts.addEventListener("click", function () { shortcuts(true); });
  }
  var closeShortcuts = document.getElementById("close-shortcuts");
  if (closeShortcuts) {
    closeShortcuts.addEventListener("click", function () { shortcuts(false); });
  }
  if (overlay) {
    overlay.addEventListener("click", function (event) {
      if (event.target === overlay) { shortcuts(false); }
    });
  }

  var popOut = document.getElementById("pop-out");
  if (popOut && player && player.requestPictureInPicture) {
    popOut.addEventListener("click", function () {
      if (document.pictureInPictureElement) {
        document.exitPictureInPicture();
      } else {
        player.requestPictureInPicture().catch(function () {
          UI.toast("This browser will not pop the video out.", { problem: true, icon: "warning" });
        });
      }
    });
    player.addEventListener("enterpictureinpicture", function () {
      popOut.textContent = "Dock video";
      document.getElementById("popped").hidden = false;
    });
    player.addEventListener("leavepictureinpicture", function () {
      popOut.textContent = "Pop out video";
      document.getElementById("popped").hidden = true;
    });
  } else if (popOut) {
    popOut.hidden = true;
  }

  // The keyboard --------------------------------------------------------------

  document.addEventListener("keydown", function (event) {
    if (/^(INPUT|TEXTAREA|SELECT)$/.test(event.target.tagName)) { return; }

    var speeds = [0.5, 0.75, 1, 1.25, 1.5, 1.75, 2, 2.5];
    var speed = document.getElementById("speed");

    if (event.key === "/") { event.preventDefault(); search.focus(); return; }
    if (event.key === "?") { shortcuts(overlay.hidden); return; }
    // < and > walk the case's ready recordings (v1.221.0, the walker).
    if (event.key === "<" || event.key === ">") {
      if (window.VIEWER.walkTo && window.VIEWER.walkTo(event.key === "<" ? -1 : 1)) { event.preventDefault(); }
      return;
    }
    if (event.key === "Escape") {
      if (!overlay.hidden) { shortcuts(false); return; }
      if (clipStartsAt !== null) { stopMarking(); return; }
      if (window.CLIPS && window.CLIPS.range()) { window.CLIPS.clear(); return; }
      return;
    }
    if (event.key === "d" || event.key === "D") { openTab("details"); return; }

    if (event.key === "f" || event.key === "F") {
      if (paused) { resumeFollowing(); }
      else if (followBox) {
        followBox.checked = !followBox.checked;
        followBox.dispatchEvent(new Event("change"));
      }
      return;
    }

    if (event.key === "e" || event.key === "E") {
      if (here >= 0) { event.preventDefault(); edit(here); }
      return;
    }
    if (event.key === "n" || event.key === "N") {
      if (here >= 0) { event.preventDefault(); noteOn(here); }
      return;
    }
    // Mark reviewed (Phase 9 chapter 3): the key opens the question, never
    // marks without it.
    if (event.key === "r" || event.key === "R") {
      var markButton = document.getElementById("mark-reviewed");
      if (markButton && !markButton.hidden) { event.preventDefault(); markButton.click(); }
      return;
    }

    if (event.key === "ArrowUp" || event.key === "ArrowDown") {
      event.preventDefault();
      var to = here + (event.key === "ArrowDown" ? 1 : -1);
      if (segments[to]) { window.VIEWER.seek(segments[to].start); }
      return;
    }

    if (!player) { return; }

    if (event.key === " ") {
      event.preventDefault();
      if (player.paused) { player.play(); } else { player.pause(); }
    } else if (event.key === "b" || event.key === "B") {
      // The foot-pedal substitute: back three seconds and keep playing.
      step(-3);
      player.play();
    } else if (event.key === "ArrowLeft" || event.key === "ArrowRight") {
      event.preventDefault();
      var by = event.shiftKey ? 1 : (event.ctrlKey || event.metaKey ? 30 : 5);
      step(event.key === "ArrowLeft" ? -by : by);
    } else if (event.key === ",") {
      frameStep(false);
    } else if (event.key === ".") {
      frameStep(true);
    } else if (event.key === "[" || event.key === "]") {
      var where = speeds.indexOf(parseFloat(speed.value)) + (event.key === "]" ? 1 : -1);
      where = Math.max(0, Math.min(speeds.length - 1, where));
      speed.value = String(speeds[where]);
      player.playbackRate = speeds[where];
    } else if (event.key === "0") {
      speed.value = "1";
      player.playbackRate = 1;
    }
  });

  // Waiting for the transcript -------------------------------------------------

  // Asked every five seconds while the tab is in view, and no longer once
  // the job has ended either way (v1.134.0): a failed job was asked about
  // for as long as the page stayed open. There is no state answer for one
  // recording, so the batch's is read and this recording's row taken.
  function watchTheQueue() {
    if (!window.VIEWER.batch) { return; }
    var watching = window.setInterval(function () {
      if (!window.UI.pollingAllowed()) { return; }
      fetch("/batch/" + window.VIEWER.batch + "/state")
        .then(function (answer) {
          // A batch that is gone ends the watch; a moment's trouble does not.
          if (answer.status === 404) { return { recordings: [] }; }
          return answer.ok ? answer.json() : null;
        })
        .then(function (state) {
          if (!state) { return; }
          var mine = (state.recordings || []).filter(function (one) {
            return one.id === window.VIEWER.recording;
          })[0];
          if (!mine) { window.clearInterval(watching); return; }
          if (mine.has_transcript) { window.clearInterval(watching); window.location.reload(); return; }

          var what = document.getElementById("waiting-what");
          var where = document.getElementById("waiting-where");
          var job = mine.job;
          var ended = (job && (job.state === "failed" || job.state === "cancelled" || job.state === "done")) ||
            mine.state === "rejected" || mine.state === "failed";
          if (ended) {
            window.clearInterval(watching);
            if (what) { what.textContent = "The transcription did not finish."; }
            if (where) { where.textContent = "The batch page says why."; }
            return;
          }
          if (!what || !job) { return; }
          if (job.state === "running") {
            what.textContent = job.step || "Transcribing";
            where.textContent = "Diarization follows. You can leave this page.";
          } else if (job.position) {
            what.textContent = "Position " + job.position + " in the line";
            where.textContent = "You can leave this page.";
          }
        })
        .catch(function () { /* the next look will find it */ });
    }, 5000);
  }

  // Waiting for the playback copy ---------------------------------------------
  //
  // Recognition finishes before the playback copy of a long video does, so a
  // person who opens the recording the moment the transcript lands sees
  // "Preparing video" on the thumbnail. The chapter says that overlay lifts
  // by itself, so the page asks every five seconds whether the copy is ready
  // and loads itself again the moment it is. Reading, search and correction
  // work meanwhile, and nothing here writes an audit row.
  function watchThePlayer() {
    if (window.VIEWER.canPlay) { return; }
    var watching = window.setInterval(function () {
      // A hidden tab skips its turn (v1.134.0); a copy that failed, or a
      // recording that is gone, is not asked about again.
      if (!window.UI.pollingAllowed()) { return; }
      fetch("/recording/" + window.VIEWER.recording + "/media")
        .then(function (answer) {
          if (answer.status === 404) { return { gone: true }; }
          return answer.ok ? answer.json() : null;
        })
        .then(function (state) {
          if (!state) { return; }
          if (state.ready) { window.clearInterval(watching); window.location.reload(); return; }
          if (state.failed || state.gone) { window.clearInterval(watching); }
        })
        .catch(function () { /* the next look will find it */ });
    }, 5000);
  }
  watchThePlayer();

  var cancel = document.getElementById("cancel-job");
  if (cancel) {
    cancel.addEventListener("click", function () {
      UI.confirm({
        title: "Cancel this recording?",
        body: "It is removed from your recordings as if it had never been uploaded, and would have to be uploaded again.",
        ok: "Cancel the recording",
        cancel: "Let it run",
        danger: true
      }).then(function (yes) {
        if (!yes) { return; }
        fetch("/recording/" + window.VIEWER.recording + "/delete", {
          method: "POST",
          headers: { "X-CSRFToken": cookie("csrftoken") }
        }).then(function (answer) {
          if (answer.ok) { window.location = "/"; return; }
          UI.toast("This recording could not be cancelled.", { problem: true, icon: "warning" });
        }).catch(function () { UI.toast("The app did not answer. Try again.", { problem: true, icon: "warning" }); });
      });
    });
  }

  // Opening at a place ---------------------------------------------------------

  function openWhereAsked() {
    // A link can name a time and a panel: the Clips page opens a recording at
    // its clip's start with the clips sheet open, and a citation will reach a
    // segment the same way.
    var asked = new URLSearchParams(window.location.search);

    // From the case's Speakers tab (v1.260.0): the first speaker without a
    // name, with the list that asks who they are open under their line.
    if (asked.get("name") === "next") { window.setTimeout(nameNext, 0); }
    // Back from naming a speaker line by line (v1.284.0): Who next?
    askWhoNext();

    // Not named "at": that is the binary search over the segments, which is
    // exactly what finds the row to bring into view.
    var when = parseFloat(asked.get("t"));
    if (!isNaN(when) && when >= 0) {
      window.VIEWER.seek(when);
      var index = at(when);
      var row = index >= 0 && column ? column.children[index] : null;
      if (row) {
        row.classList.add("here");
        row.scrollIntoView({ block: "center" });
        // Opened from the Notes tab or a Notes hit: the note lit under the line.
        if (asked.get("note") === "1") {
          // A note kept at that moment first, else the line's own.
          var keptHere = null;
          momentNotes.forEach(function (one) { if (Math.abs(one.at - when) <= 1) { keptHere = column.querySelector(".moment-note[data-moment='" + one.id + "']"); } });
          var noted = keptHere || row.querySelector(".note-line");
          if (noted) { noted.classList.add("lit"); if (keptHere) { keptHere.scrollIntoView({ block: "center" }); } }
        }
      }
    }

    if (asked.get("clip") || asked.get("panel") === "clips") {
      if (window.VIEWER.clips) { openTab("clips"); }
      return;
    }
    if (asked.get("panel") === "details") {
      openTab("details");
      return;
    }
    // A dictation's memo: the Dictations page opens the viewer on the Summary tab.
    if (asked.get("panel") === "summary" && document.querySelector('[data-panel="summary"]')) {
      openTab("summary");
      return;
    }

  }

  // Loading -------------------------------------------------------------------

  if (window.VIEWER.waveform) {
    fetch(window.VIEWER.waveform)
      .then(function (answer) { return answer.json(); })
      .then(function (body) {
        peaks = body;
        if (!duration && body.length && body.samples_per_pixel && body.sample_rate) {
          duration = (body.length * body.samples_per_pixel) / body.sample_rate;
        }
        drawTimeline();
      })
      .catch(function () { /* no waveform is not a failure of the page */ });
  }

  if (window.VIEWER.hasTranscript) {
    fetch("/recording/" + window.VIEWER.recording + "/segments")
      .then(function (answer) { return answer.json(); })
      .then(function (body) {
        segments = body.segments || [];
        momentNotes = body.moment_notes || [];
        wordTiming = body.word_timestamps;
        translationState = body.translation || null;
        applyTextSwitch();
        if (!duration && segments.length) {
          duration = segments[segments.length - 1].end;
        }
        draw();
        drawTimeline();
        if (player) { follow(); }
        openWhereAsked();
      });
  } else {
    watchTheQueue();
    openWhereAsked();
  }

  // Resizing the stage --------------------------------------------------------
  //
  // On a wide window the stage is a column, and its width is the one thing
  // a person chooses: the picture and the work area share the rest. The
  // choice is remembered, because somebody who wants a big picture wants it
  // on the next recording too. On a laptop the picture has one size and
  // there is nothing to drag.

  var WIDE = window.matchMedia("(min-width: 1280px)");
  var NARROWEST_STAGE = 360;

  // The usual width follows the window, as the stylesheet's clamp has it:
  // 360 px on a small monitor, about 560 on a 1920 one, 800 at most.
  function usualStage() {
    return Math.round(Math.min(800, Math.max(NARROWEST_STAGE, window.innerWidth * 0.29)));
  }

  function widestStage() {
    // Never more than half the window: the words are the point of the page.
    return Math.max(NARROWEST_STAGE, Math.round(window.innerWidth * 0.5));
  }

  function setStage(pixels) {
    var wanted = Math.round(Math.min(widestStage(), Math.max(NARROWEST_STAGE, pixels)));
    document.documentElement.style.setProperty("--stage", wanted + "px");
    return wanted;
  }

  var stageGrip = document.getElementById("stage-grip");
  var stage = document.querySelector(".stage");

  try {
    var rememberedStage = window.localStorage.getItem("stage-width");
    if (rememberedStage) { setStage(parseInt(rememberedStage, 10) || usualStage()); }
  } catch (ignored) { /* a browser that forbids storage keeps the usual size */ }

  function rememberStage(pixels) {
    try {
      window.localStorage.setItem("stage-width", String(pixels));
    } catch (ignored) { /* the size lasts this page only */ }
  }

  if (stageGrip && stage) {
    // Named for the stage, and not `dragging`, which is the timeline's: this
    // whole file is one function, and a second `var dragging` would be the
    // same variable.
    var sizingStage = false;
    var stageFromX = 0;
    var stageWas = 0;

    stageGrip.addEventListener("pointerdown", function (event) {
      if (!WIDE.matches) { return; }
      sizingStage = true;
      stageFromX = event.clientX;
      stageWas = stage.getBoundingClientRect().width;
      stageGrip.setPointerCapture(event.pointerId);
      document.querySelector(".desk").classList.add("resizing");
      event.preventDefault();
    });

    stageGrip.addEventListener("pointermove", function (event) {
      if (!sizingStage) { return; }
      // The grip is on the stage's right edge: dragging right makes it wider.
      // From 2200 wide in a case (v1.224.0) the stage stands at the right
      // and the grip on its left edge, so dragging left makes it wider.
      var desk = document.querySelector(".desk");
      var onTheRight = window.matchMedia("(min-width: 2200px)").matches && desk && desk.classList.contains("in-case");
      setStage(stageWas + (onTheRight ? -1 : 1) * (event.clientX - stageFromX));
      window.requestAnimationFrame(drawTimeline);
    });

    function letGo() {
      if (!sizingStage) { return; }
      sizingStage = false;
      document.querySelector(".desk").classList.remove("resizing");
      rememberStage(Math.round(stage.getBoundingClientRect().width));
      drawTimeline();
    }
    stageGrip.addEventListener("pointerup", letGo);
    stageGrip.addEventListener("pointercancel", letGo);
    stageGrip.addEventListener("lostpointercapture", letGo);
    window.addEventListener("pointerup", letGo);
    window.addEventListener("blur", letGo);

    stageGrip.addEventListener("dblclick", function () {
      rememberStage(setStage(usualStage()));
      drawTimeline();
    });

    // The keyboard reaches it too: the handle takes focus, and the arrows
    // move it in steps a person can predict.
    stageGrip.addEventListener("keydown", function (event) {
      var step = event.shiftKey ? 60 : 20;
      if (event.key === "ArrowLeft") { step = -step; }
      else if (event.key !== "ArrowRight") { return; }
      event.preventDefault();
      rememberStage(setStage(stage.getBoundingClientRect().width + step));
      drawTimeline();
    });

    // A window that shrinks below what was chosen takes the stage with it,
    // and the choice is left alone so it comes back on a wider window.
    window.addEventListener("resize", function () {
      if (!WIDE.matches) { return; }
      var now = stage.getBoundingClientRect().width;
      if (now > widestStage()) { setStage(widestStage()); }
      drawTimeline();
    });
  }
  if (WIDE.addEventListener) {
    WIDE.addEventListener("change", function () { drawTimeline(); });
  }

  drawTimeline();
})();

// All cameras (Phase 6 chapter 1): the incident page at the playhead's moment,
// worked out when the link is pressed rather than when the page was drawn.
(function () {
  "use strict";
  var link = document.getElementById("all-cameras");
  if (!link) { return; }
  link.addEventListener("click", function () {
    var player = document.getElementById("player");
    var at = parseFloat(link.dataset.starts || "0") + (player ? player.currentTime : 0);
    var said = document.getElementById("now-text");
    // The cited line travels by the recording's id (v1.133.0), as the chat's
    // citations have since v1.130.0, never as words in the address.
    var cite = said && said.textContent.trim() ? "&cite=" + encodeURIComponent(window.VIEWER.recording) : "";
    link.href = link.href.split("?")[0] + "?t=" + at.toFixed(2) + cite;
  });
})();

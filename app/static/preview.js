// The Preview (v1.98.0): a moment of a recording played over the page it
// was cited on, so a person reading a chat's answer or a search's hits never
// leaves them. A card at the bottom right, one at a time: the picture from
// ten seconds before the moment, the transcript moving under it with what
// the camera showed in its place among the lines, a note on any line, Open
// the recording and All cameras. The note is the line's own note, written
// by the recording page's own action, so on a synced camera it is an event
// on the chronology as it always was. Where nothing is being said at the
// moment, the note is kept at the moment itself (v1.99.0) and shown between
// the lines, and a silence of half a minute or more is said among them.
// Drag it by its head; Close or Escape puts it away. Nothing of what was
// looked at is logged.
//
// From v1.119.0 (Phase 9 chapter 4) the same card mounts into a page as
// well as floating: the Notes page's left side is one instance, and its
// pop-out of the whole call another (every line, not the minutes around the
// moment). Preview.mount(host, options) makes one; window.Preview is the
// floating instance as it always was.
//
// From v1.166.0 (the drawing phase-8-notes-window.html) the floating
// instance on a wide window, where the page offers no column, is a window
// of its own in the hearing window's frame (the coloured bar, Close in
// words, dragged by its bar, its place kept) without the dim, so a note's
// time on the Notes tab, a Search hit and a chat citation all open the
// same thing where the sheet used to slide up. Under 900 px the sheet.

(function () {
  "use strict";

  function escape(text) {
    return String(text === undefined || text === null ? "" : text)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;").replace(/'/g, "&#39;");
  }
  function cookie(name) {
    var found = document.cookie.split("; ").filter(function (one) { return one.indexOf(name + "=") === 0; })[0];
    return found ? decodeURIComponent(found.slice(name.length + 1)) : "";
  }

  function make(options) {
    options = options || {};
    var host = options.host || null;   // an element to mount into, or null to float
    var card = null;       // the card on the page, or null
    var told = null;       // what the server answered for it
    var asked = null;      // { recording, seconds, from }
    var noting = null;     // what the note box is open on: a line's id, or { moment: id or null }
    var asking = 0;        // the latest ask, so a slow answer never overwrites a later one
    var lastFetch = 0;

    function media() { return card ? card.querySelector("video, audio") : null; }

    function close() {
      if (!card) { return; }
      var playing = media();
      if (playing) { playing.pause(); playing.removeAttribute("src"); }
      if (host) {
        card.innerHTML = "";
        card.classList.remove("preview-card", "mounted", "whole");
      } else {
        document.body.classList.remove("hearing-open");
        card.remove();
        // The page's column gives itself back (v1.151.0).
        if (placed) {
          placed.hidden = true;
          placed.classList.remove("has-preview");
          if (placed.parentElement) { placed.parentElement.classList.remove("has-preview", "has-snippet"); }
          placed = null;
        }
      }
      card = null; told = null; noting = null;
      if (asked && asked.from) { asked.from.classList.remove("previewing"); }
      asked = null;
    }

    // Where the floating Preview goes (v1.151.0): into the page's own column
    // when the page offers one ([data-preview-host]) and the window is wide,
    // else a sheet from the foot. Never a card over the page any more.
    var placed = null;
    function columnOf() {
      var found = document.querySelector("[data-preview-host]");
      return found && window.innerWidth >= 900 ? found : null;
    }

    // A snippet (ADR 0023, v1.152.0): opened on a person's voice, the card
    // shows the line heard with one line either side, plays that line and
    // stops, reads no further, and leaves the page's own column beside it.
    function isSnippet() { return !!(asked && (asked.person || asked.speaker)); }
    var stopAt = null;
    // The hearing window (v1.154.0): a person's voice floats over the page
    // in a window of its own, plainly separate, with Close in words; the
    // page's column is never taken for it. Where it was dragged to is kept
    // for the next one on this page.
    var hearingPlace = null;
    // The window's place (v1.166.0), kept apart from the hearing window's.
    var windowPlace = null;
    function isHearing() { return isSnippet() && !host && window.innerWidth >= 900; }

    function build() {
      var column = (host || isSnippet()) ? null : columnOf();
      // A window of its own (v1.166.0): no column to sit in, a wide window,
      // and not a voice (that is the hearing window).
      var windowed = !host && !column && !isSnippet() && window.innerWidth >= 900;
      card = host || document.createElement("div");
      card.className = "preview-card" + (host ? " mounted" : (column ? " in-page" : (isHearing() ? " hearing" : (windowed ? " window" : " sheet")))) + (options.whole ? " whole" : "") + (isSnippet() ? " snippet" : "");
      card.setAttribute("role", host ? "region" : "dialog");
      card.setAttribute("aria-label", "Preview");
      card.innerHTML =
        (host ? "" : "<div class='preview-handle' aria-hidden='true'></div>") +
        "<div class='preview-head'><b class='grow' id='preview-title'></b>" +
        "<span class='mono muted' id='preview-clock'></span>" +
        (host ? "" : "<button type='button' class='" + (isSnippet() || windowed ? "preview-close" : "tiny ghost") + "' data-preview-act='close' aria-label='Close the preview'>" + (isSnippet() || windowed ? "Close ✕" : "Close") + "</button>") + "</div>" +
        "<div class='preview-person' id='preview-person' hidden></div>" +
        "<div class='preview-samples' id='preview-samples' hidden></div>" +
        "<div class='preview-media'></div>" +
        // What the camera's own file says was happening (v1.238.0), in step
        // with the picture: between the picture and the words.
        "<div class='preview-status' id='preview-status' hidden></div>" +
        "<div class='preview-proposed' hidden></div>" +
        "<div class='preview-lines' id='preview-lines'></div>" +
        "<div class='preview-foot'></div>" +
        "<div class='preview-note' hidden></div>";
      if (column) {
        column.hidden = false;
        column.classList.add("has-preview");
        if (column.parentElement) { column.parentElement.classList.add("has-preview"); column.parentElement.classList.toggle("has-snippet", isSnippet()); }
        column.appendChild(card);
        placed = column;
      } else if (!host) {
        document.body.appendChild(card);
      }
      if (card.classList.contains("hearing")) {
        document.body.classList.add("hearing-open");
        drag(card.querySelector(".preview-head"));
        if (hearingPlace) {
          card.style.left = hearingPlace.left; card.style.top = hearingPlace.top;
          card.style.right = "auto"; card.style.bottom = "auto";
        }
      }
      if (card.classList.contains("window")) {
        drag(card.querySelector(".preview-head"));
        if (windowPlace) {
          card.style.left = windowPlace.left; card.style.top = windowPlace.top;
          card.style.right = "auto"; card.style.bottom = "auto";
        }
      }
      card.addEventListener("click", pressed);
    }

    // The person whose voice this is (v1.151.0): their name and role, the
    // clock verdict of the moment, a tab per recording that taught the
    // print, and their samples on this recording as a row of plays.
    function drawPerson() {
      var box = card.querySelector("#preview-person");
      var samples = card.querySelector("#preview-samples");
      if (!box || !samples) { return; }
      var verdict = told.clock_verdict;
      var pill = verdict && verdict.retimed
        ? "<span class='pill small ok' title='The recogniser had placed this block early; the audio was read again and the line carries the time its words were heard'>clock re-read · was " + escape(clockOf(verdict.was)) + "</span>"
        : verdict
          ? "<span class='pill small warn' title='The recogniser placed this block early; the player runs to where the sound is'>clock unsure · heard about " + escape(clockOf(verdict.about)) + "</span>"
          : (asked.person ? "<span class='pill small ok'>clock sure</span>" : "");
      var tabs = (asked.tabs || []).map(function (one) {
        var on = one.recording === asked.recording;
        return "<button type='button' class='tiny" + (on ? " acc" : " ghost") + "' data-preview-tab='" + escape(one.recording) + "' data-preview-tab-at='" + one.start + "'" + (on ? " aria-current='true'" : "") + ">" + escape(one.title || "a recording") + "</button>";
      }).join("");
      if (asked.person || verdict) {
        box.innerHTML =
          "<div class='who'>" + (asked.person && !isSnippet() ? "<b>" + escape(asked.person) + "</b> " : "") + (asked.role ? "<span class='pill small'>" + escape(asked.role) + "</span> " : "") + pill + "</div>" +
          (asked.person ? "<div class='from muted small'>" + (asked.person ? "their voice on " : "") + "<b>" + escape(told.title) + "</b>" + (asked.tabs && asked.tabs.length > 1 ? " · one of " + asked.tabs.length + " recordings that taught the print" : "") + "</div>" : "") +
          (tabs && asked.tabs.length > 1 ? "<div class='tabs'>" + tabs + "</div>" : "");
        box.hidden = false;
      } else {
        box.innerHTML = "";
        box.hidden = true;
      }
      if (told.samples && told.samples.length) {
        samples.innerHTML = told.samples.map(function (one) {
          return "<button type='button' class='sample' data-preview-sample='" + one.start + "' data-preview-sample-end='" + one.end + "' title='Play this sample'>▶ <span class='mono'>" + escape(one.clock) + "</span>" + (one.quote ? " <i>“" + escape(one.quote) + "”</i>" : "") + "</button>";
        }).join("") + "<span class='muted tiny'>" + (isSnippet() ? "more of their voice here: each plays one line" : "their samples here, the lines nearest their voice") + "</span>";
        samples.hidden = false;
      } else {
        samples.innerHTML = "";
        samples.hidden = true;
      }
    }
    function clockOf(seconds) {
      var whole = Math.max(0, Math.floor(seconds || 0));
      var m = Math.floor(whole / 60), s = whole % 60;
      return m + ":" + (s < 10 ? "0" : "") + s;
    }

    // The rows under the picture: the lines and what was seen, by their times.
    function rows() {
      var all = (told.lines || []).map(function (one) { return { at: one.start, line: one }; })
        .concat((told.seen || []).map(function (one) { return { at: one.at, seen: one }; }))
        // The notes where nothing was said, and the silence the moment is in (v1.99.0).
        .concat((told.moment_notes || []).map(function (one) { return { at: one.at, kept: one }; }));
      if (told.silence) { all.push({ at: told.silence.from + 0.001, quiet: told.silence }); }
      all.sort(function (a, b) { return a.at - b.at; });
      return all;
    }

    // The line the snippet is of: the line cited, else the one being spoken
    // at the moment, else the nearest line that starts before it.
    function snippetLine() {
      var lines = told.lines || [];
      var found = null;
      lines.some(function (one) { if (one.id === told.cited || one.id === told.note_on) { found = one; return true; } return false; });
      if (!found) {
        lines.forEach(function (one) { if (one.start <= told.seconds + 0.05) { found = one; } });
      }
      return found || lines[0] || null;
    }
    function snippetRows() {
      var all = rows().filter(function (row) { return row.line; });
      var line = snippetLine();
      if (!line) { return all.slice(0, 3); }
      var at = all.findIndex(function (row) { return row.line.id === line.id; });
      if (at < 0) { return all.slice(0, 3); }
      return all.slice(Math.max(0, at - 1), at + 2).map(function (row) {
        return Object.assign({}, row, { context: row.line.id !== line.id });
      });
    }

    function drawLines() {
      var box = card.querySelector(".preview-lines");
      var html = "";
      (isSnippet() ? snippetRows() : rows()).forEach(function (row) {
        if (row.seen) {
          html += "<div class='preview-line seen" + (told.cited_seen === row.seen.id ? " cited" : "") + "' data-at='" + row.seen.at + "'>" +
            "<a href='#' class='t mono' data-preview-seek='" + row.seen.at + "'>" + escape(row.seen.clock) + "</a>" +
            "<span class='said'><span class='who'>Seen</span> " + escape(row.seen.text) + "</span><span></span></div>";
          return;
        }
        if (row.quiet) {
          html += "<div class='preview-line quiet' data-at='" + row.at + "'><span></span><span class='said'>" + escape(row.quiet.words) + "</span><span></span></div>";
          return;
        }
        if (row.kept) {
          html += "<div class='preview-line kept' data-kept='" + row.kept.id + "' data-at='" + row.kept.at + "'>" +
            "<a href='#' class='t mono' data-preview-seek='" + row.kept.at + "'>" + escape(row.kept.clock) + "</a>" +
            "<span class='said'><span class='who'>Note" + (row.kept.note_by ? ", " + escape(row.kept.note_by) : "") + "</span> " + escape(row.kept.note) + "</span>" +
            "<button type='button' class='tiny ghost' data-preview-kept='" + row.kept.id + "'" +
            (told.can_note ? " title='Change this note'" : " disabled title='" + escape(told.why_not) + "'") + ">edit note</button></div>";
          return;
        }
        var one = row.line;
        html += "<div class='preview-line" + (told.cited === one.id ? " cited" : "") + (row.context ? " context" : "") + "' data-at='" + one.start + "' data-end='" + one.end + "' data-line='" + one.id + "'>" +
          "<a href='#' class='t mono' data-preview-seek='" + one.start + "'>" + escape(one.clock) + "</a>" +
          "<span class='said'>" + (one.speaker ? "<span class='who'>" + escape(one.speaker) + "</span> " : "") + escape(one.text) +
          (one.note ? "<span class='noted small'>Note" + (one.note_by ? ", " + escape(one.note_by) : "") + ": " + escape(one.note) + "</span>" : "") + "</span>" +
          "<button type='button' class='tiny ghost' data-preview-note='" + one.id + "'" +
          (told.can_note ? " title='A note on this line'" : " disabled title='" + escape(told.why_not) + "'") + ">" + (one.note ? "edit note" : "note") + "</button></div>";
      });
      if (!html) { html = "<p class='muted small preview-none'>No lines around this moment.</p>"; }
      box.innerHTML = html;
    }

    function lineById(id) {
      var found = null;
      (told.lines || []).some(function (one) { if (one.id === id) { found = one; return true; } return false; });
      return found;
    }

    function keptById(id) {
      var found = null;
      (told.moment_notes || []).some(function (one) { if (one.id === id) { found = one; return true; } return false; });
      return found;
    }
    // The note already kept at the moment cited, within a second of it.
    function keptAtTheMoment() {
      var found = null;
      (told.moment_notes || []).some(function (one) { if (Math.abs(one.at - told.seconds) <= 1) { found = one; return true; } return false; });
      return found;
    }

    // The proposed event this window was opened from (v1.169.0): one strip
    // above the lines, and the three choices in the foot until decided.
    function drawProposed() {
      var strip = card.querySelector(".preview-proposed");
      if (!strip) { return; }
      var p = asked && asked.proposed;
      var f = asked && asked.finding;
      if (f) {
        strip.hidden = false;
        strip.innerHTML = "<b>" + (f.done_words ? "Noted:" : escape(f.mark || "No moment") + ":") + "</b> " + escape(f.claim) + " <span class='muted'>· find the moment on " + escape(f.where || "this recording") + " and make it a note there</span>";
        return;
      }
      if (!p) { strip.hidden = true; strip.innerHTML = ""; return; }
      strip.hidden = false;
      strip.innerHTML = "<b>" + (p.state === "accepted" ? "Accepted:" : "Proposed:") + "</b> " + escape(p.text) + (p.source_words ? " <span class='muted'>· " + escape(p.source_words) + "</span>" : "") +
        (p.why ? "<div class='muted tiny'>Why it matters: " + escape(p.why) + "</div>" : "");
    }
    function postJson(url, body) {
      return fetch(url, { method: "POST", credentials: "same-origin", headers: { "Content-Type": "application/json", "X-CSRFToken": cookie("csrftoken") }, body: JSON.stringify(body || {}) })
        .then(function (answer) { return answer.json().then(function (told) { if (!answer.ok) { throw new Error(told.error || "That did not work."); } return told; }); });
    }
    function decideProposed(action, text) {
      var p = asked.proposed;
      var body = { action: action, id: p.id };
      if (text !== undefined) { body.text = text; }
      postJson(p.act, body).then(function (told) {
        if (!card || !asked || asked.proposed !== p) { return; }
        p.state = action === "dismiss" ? "dismissed" : "accepted";
        p.text = text !== undefined ? text : p.text;
        noting = null;
        drawProposed();
        drawFoot();
        saved(told.said || (action === "dismiss" ? "Dismissed." : "A note is written."), null);
        if (p.done) { p.done(); }
        read(told_seconds(), false);
      }).catch(function (err) { saved(err.message, null); });
    }
    function told_seconds() { return media() ? media().currentTime : told.seconds; }
    function drawProposedEdit() {
      var box = card.querySelector(".preview-note");
      window.clearTimeout(doneTimer);
      box.classList.remove("done");
      box.hidden = false;
      box.innerHTML =
        "<label class='small muted' for='preview-note-text'>The note, in your words; it goes on the line being spoken at this moment, or at the moment itself.</label>" +
        "<textarea id='preview-note-text' maxlength='2000' rows='3'>" + escape(asked.proposed.text) + "</textarea>" +
        "<div class='row' style='gap: 6px; align-items: center; flex-wrap: wrap'>" +
        "<button type='button' class='small primary' data-preview-act='accept-edit-save'>Accept as written</button>" +
        "<button type='button' class='small ghost' data-preview-act='cancel'>Cancel</button></div>";
      box.querySelector("textarea").focus();
    }

    function noteFinding() {
      var f = asked.finding;
      var at = media() ? media().currentTime : told.seconds;
      var body = new URLSearchParams();
      Object.keys(f.fields).forEach(function (key) { body.append(key, f.fields[key]); });
      body.append("at", at.toFixed(2));
      fetch(f.act, { method: "POST", credentials: "same-origin", headers: { "X-CSRFToken": cookie("csrftoken") }, body: body })
        .then(function (answer) { return answer.json().then(function (said) { return { ok: answer.ok, said: said }; }); })
        .then(function (got) {
          if (!card || !asked || asked.finding !== f) { return; }
          if (!got.ok) { saved((got.said && got.said.error) || "That did not go through.", null); return; }
          f.done_words = true;
          drawProposed();
          drawFoot();
          saved("A note is written at " + clockOf(at) + ".", null);
          if (f.done) { f.done(); }
          read(at, false);
        })
        .catch(function () { saved("That did not go through.", null); });
    }

    function drawFoot() {
      if (asked && asked.finding && !asked.finding.done_words) {
        card.querySelector(".preview-foot").innerHTML =
          "<button type='button' class='small primary' data-preview-act='note-finding' title='The claim becomes a note on this recording at the moment the player is at, in your name, saying it came from the report'>Make it a note here</button>" +
          "<span class='muted tiny'>play to the moment, then press</span>" +
          (host ? "" : "<a class='btn small ghost' href='" + escape(told.open) + "' style='margin-left: auto'>Open the recording</a>");
        return;
      }
      if (asked && asked.proposed && asked.proposed.state !== "accepted" && asked.proposed.state !== "dismissed") {
        card.querySelector(".preview-foot").innerHTML =
          "<button type='button' class='small primary' data-preview-act='accept' title='The sentence becomes a note on this recording at the moment, in your name'>Accept</button>" +
          "<button type='button' class='small' data-preview-act='accept-edit' title='Write the note in your own words first'>Accept and edit</button>" +
          "<button type='button' class='small ghost' data-preview-act='dismiss'>Dismiss</button>" +
          (host ? "" : "<a class='btn small ghost' href='" + escape(told.open) + "' style='margin-left: auto'>Open the recording</a>");
        return;
      }
      if (isSnippet()) {
        card.querySelector(".preview-foot").innerHTML =
          "<span class='muted tiny grow'>the line heard, with a line either side</span>" +
          (host ? "" : "<a class='btn small ghost' href='" + escape(told.open) + "'>Open the recording</a>");
        return;
      }
      var noteOn = told.note_on;
      // On the line being spoken; at the moment itself where nothing is (v1.99.0).
      card.querySelector(".preview-foot").innerHTML =
        "<button type='button' class='small primary' " + (noteOn === null ? "data-preview-moment='1'" : "data-preview-note='" + noteOn + "'") +
        (told.can_note ? "" : " disabled title='" + escape(told.why_not) + "'") + ">Note</button>" +
        (host ? "" : "<a class='btn small' href='" + escape(told.open) + "'>Open the recording</a>") +
        (told.all ? "<a class='btn small ghost' href='" + escape(told.all) + "'>All cameras</a>" : "");
    }

    // A note saved (v1.99.2): the box closes, the note is lit where it now
    // sits among the lines, and one line says so for a few seconds. The box
    // used to stay open with the words in it, and it was hard to tell that
    // anything had happened.
    var doneTimer = null;
    function saved(words, row) {
      noting = null;
      var box = card.querySelector(".preview-note");
      box.hidden = false;
      box.classList.add("done");
      box.innerHTML = "<p class='small preview-done' role='status'>" + escape(words) + "</p>";
      window.clearTimeout(doneTimer);
      doneTimer = window.setTimeout(function () {
        if (!card || noting !== null) { return; }
        var still = card.querySelector(".preview-note");
        if (still && still.classList.contains("done")) { still.hidden = true; still.innerHTML = ""; still.classList.remove("done"); }
      }, 6000);
      var lit = row ? card.querySelector(row) : null;
      if (lit) {
        var lines = card.querySelector(".preview-lines");
        lines.scrollTop = Math.max(0, lit.offsetTop - lines.offsetTop - lines.clientHeight / 3);
        lit.classList.add("just-noted");
        window.setTimeout(function () { lit.classList.remove("just-noted"); }, 2600);
      }
      if (options.onNoted) { options.onNoted(told); }
    }

    function saving() {
      var button = card.querySelector("[data-preview-act='save']");
      if (button) { button.disabled = true; button.textContent = "Saving..."; }
    }

    function drawNote(said) {
      var box = card.querySelector(".preview-note");
      window.clearTimeout(doneTimer);
      box.classList.remove("done");
      var label = "", words = "";
      if (noting !== null && typeof noting === "object") {
        var kept = noting.moment === null ? null : keptById(noting.moment);
        label = "A note at " + escape(kept ? kept.clock : told.clock) + ".";
        words = kept ? kept.note : "";
      } else {
        var one = noting === null ? null : lineById(noting);
        if (!one) { box.hidden = true; box.innerHTML = ""; return; }
        var spoken = told.cited_seen !== null && told.cited === null && one.id === told.note_on;
        label = "A note on the line at " + escape(one.clock) + (spoken ? ", the line being spoken when this was seen" : "");
        words = one.note || "";
        // Whose words these are (v1.123.0): saving replaces them, and the
        // save is refused if they changed while the box was open.
        if (one.note_by) { label += " Written by " + escape(one.note_by) + (one.note_on ? " on " + escape(one.note_on) : "") + "; saving replaces their words."; }
      }
      var opened = (said && said.was !== undefined) ? said.was : words;
      if (said && said.words && said.keep !== undefined) { words = said.keep; }
      box.hidden = false;
      box.innerHTML =
        "<label class='small muted' for='preview-note-text'>" + label + "</label>" +
        "<textarea id='preview-note-text' maxlength='2000' rows='3' data-was='" + escape(opened) + "'>" + escape(words) + "</textarea>" +
        "<div class='row' style='gap: 6px; align-items: center; flex-wrap: wrap'>" +
        "<button type='button' class='small primary' data-preview-act='save'>Save note</button>" +
        "<button type='button' class='small ghost' data-preview-act='cancel'>Cancel</button>" +
        "<span class='small preview-said" + (said && said.problem ? " problem" : "") + "'>" + escape(said ? said.words : "") + "</span></div>";
      if (!said) { box.querySelector("textarea").focus(); }
    }

    function draw(first) {
      card.classList.toggle("snippet", isSnippet());
      if (placed && placed.parentElement) { placed.parentElement.classList.toggle("has-snippet", isSnippet()); }
      card.querySelector("#preview-title").textContent = isSnippet() && asked.person ? "Hearing " + asked.person : told.title;
      card.querySelector("#preview-clock").textContent = told.clock;
      drawPerson();
      drawProposed();
      if (first) {
        var holder = card.querySelector(".preview-media");
        if (!told.media) {
          holder.innerHTML = "<p class='muted small preview-none'>This recording has no copy to play yet. The lines are below.</p>";
        } else {
          // On a line whose clock is unsure (v1.151.0) the player starts at
          // the line's own clock and runs on to where the sound is, instead
          // of ten seconds before a moment that may not be there.
          // The Map tab (Phase 12) asks for the moment itself, in step with
          // its clock, so no lead-in there.
          var from = told.clock_verdict ? told.clock_verdict.play_from : Math.max(0, told.seconds - (asked.exact ? 0 : 10));
          if (isSnippet()) {
            var line = snippetLine();
            from = told.clock_verdict ? told.clock_verdict.play_from : Math.max(0, (line ? line.start : told.seconds) - 0.5);
            stopAt = told.clock_verdict ? told.clock_verdict.play_to : ((line ? line.end : told.seconds) + 0.5);
          } else { stopAt = null; }
          holder.innerHTML = told.is_video
            // No autoplay attribute (v1.175.1): the browser had started the
            // recording by itself whatever the quiet flag said, so the Notes
            // tab's Page shape played at open after all. The script calls
            // play() itself wherever a press asks for it.
            ? "<video controls playsinline preload='metadata'></video>"
            : "<audio controls preload='metadata'></audio>";
          var player = holder.firstChild;
          player.src = told.media + "#t=" + from;
          player.addEventListener("loadedmetadata", function () { try { player.currentTime = from; } catch (ignored) { /* the fragment then */ } }, { once: true });
          player.addEventListener("timeupdate", function () {
            follow(player.currentTime);
            // A snippet stops where the line ends (v1.152.0).
            if (stopAt !== null && player.currentTime >= stopAt && !player.paused) { player.pause(); stopAt = null; }
          });
        }
      }
      drawLines();
      drawFoot();
      drawNote(null);
      follow(media() && !first ? media().currentTime : told.seconds, true);
      if (options.onLoaded) { options.onLoaded(told, first); }
    }

    // The camera's own file, said as one line (v1.238.0): the time of day,
    // the lights and the siren while they are on, the speed, whether a body
    // camera had been activated, standing still or moving, and who was
    // near. Shown wherever the player opens, for a camera with a path file;
    // without one there is no line. Written only when its words change.
    var statusShown = "";
    function clockWords(second) {
      var whole = Math.floor(((second % 86400) + 86400) % 86400);
      function two(n) { return (n < 10 ? "0" : "") + n; }
      return two(Math.floor(whole / 3600)) + ":" + two(Math.floor(whole % 3600 / 60)) + ":" + two(whole % 60);
    }
    function drawStatus(now) {
      var box = card ? card.querySelector("#preview-status") : null;
      if (!box) { return; }
      var status = told && !isSnippet() ? told.status : null;
      var spans = status ? status.spans || [] : [];
      var span = null;
      for (var i = 0; i < spans.length; i += 1) {
        if (spans[i].from <= now + 0.05) { span = spans[i]; } else { break; }
      }
      // Outside the stretch that was read (a jump to another part of the
      // recording, until its own reading arrives): the time alone, never the
      // words of another moment beside it.
      if (span && now > span.to + 0.05) { span = null; }
      if (!span && spans.length) { span = { from: -1, pills: [] }; }
      if (!span) {
        if (statusShown !== "" || !box.hidden) { box.hidden = true; box.innerHTML = ""; statusShown = ""; }
        return;
      }
      var at = Math.max(0, now);
      var when = status.clock !== null && status.clock !== undefined
        ? clockWords(status.clock + at)
        : Math.floor(at / 60) + ":" + (Math.floor(at % 60) < 10 ? "0" : "") + Math.floor(at % 60) + " in";
      var key = when + "|" + span.from;
      // A card built afresh has an empty line, whatever was shown before.
      if (key === statusShown && !box.hidden && box.firstChild) { return; }
      statusShown = key;
      box.hidden = false;
      box.innerHTML = "<span class='when mono'>" + escape(when) + "</span>" +
        (span.pills || []).map(function (one) {
          return "<span class='pill small" + (one.kind ? " st-" + escape(one.kind) : "") + "'>" + escape(one.text) + "</span>";
        }).join("") +
        "<span class='src muted small'>from the camera's file</span>";
    }

    // The line being spoken is lit and kept in view; past the lines that were
    // read, the next ones are asked for.
    function follow(now, jump) {
      if (!card || !told) { return; }
      drawStatus(now);
      var lit = null;
      var rows = card.querySelectorAll(".preview-line");
      Array.prototype.forEach.call(rows, function (row) {
        var at = parseFloat(row.dataset.at);
        // A note kept at a moment is the office's, not the recording's: never lit.
        if (at <= now + 0.05 && !row.classList.contains("kept")) { lit = row; }
      });
      // The lit line is touched only when it changes (v1.176.0): every tick
      // had cleared and set the class on every line, dozens of times a second.
      var was = card.querySelector(".preview-line.now");
      if (was !== lit) {
        if (was) { was.classList.remove("now"); }
        if (lit) { lit.classList.add("now"); }
      }
      if (lit) {
        var box = card.querySelector(".preview-lines");
        var top = lit.offsetTop - box.offsetTop;
        if (jump || top < box.scrollTop || top + lit.offsetHeight > box.scrollTop + box.clientHeight) {
          box.scrollTop = Math.max(0, top - box.clientHeight / 3);
        }
      }
      if (options.onLit) { options.onLit(lit, now, told); }
      if (!options.whole && !isSnippet() && noting === null && (now > told.to - 10 || now < told.from) && Date.now() - lastFetch > 3000) {
        read(now, false);
      }
    }

    function url(seconds) {
      // What the camera showed is asked for only by a chat answer's
      // reference and a Search hit (v1.234.0); from a note, the
      // chronology, the Map or anywhere else the card plays the words alone.
      return "/recording/" + asked.recording + "/around?t=" + encodeURIComponent(seconds.toFixed(2)) + (options.whole ? "&whole=1" : "") +
        (asked.seen ? "&seen=1" : "") +
        (asked.speaker ? "&speaker=" + encodeURIComponent(asked.speaker) : "");
    }

    function read(seconds, first) {
      var mine = ++asking;
      lastFetch = Date.now();
      return fetch(url(seconds), { credentials: "same-origin" })
        .then(function (answer) { return answer.ok ? answer.json() : null; })
        .then(function (got) {
          if (!card || mine !== asking) { return; }
          if (!got) {
            if (first) { card.querySelector(".preview-lines").innerHTML = "<p class='muted small preview-none'>This recording cannot be read from here.</p>"; }
            return;
          }
          if (!first) {
            // The moment cited stays the moment cited while the lines move on.
            got.cited = told.cited; got.cited_seen = told.cited_seen; got.note_on = told.note_on;
            got.seconds = told.seconds; got.clock = told.clock; got.open = told.open; got.all = told.all;
            got.silence = told.silence;
          }
          told = got;
          draw(first);
        })
        .catch(function () { /* the lines stay as they were */ });
    }

    // A note at the moment (v1.99.0): the app keeps it on the line being spoken
    // when there is one after all, and at the moment itself when there is not.
    function saveAtTheMoment() {
      var box = card.querySelector("#preview-note-text");
      if (!box) { return; }
      var typed = box.value;
      var sent = noting.moment === null ? { at: told.seconds, note: typed } : { id: noting.moment, note: typed };
      saving();
      fetch(told.note_at_url, {
        method: "POST",
        credentials: "same-origin",
        headers: { "Content-Type": "application/json", "X-CSRFToken": cookie("csrftoken") },
        body: JSON.stringify(sent)
      }).then(function (answer) { return answer.json().then(function (said) { return { ok: answer.ok, said: said }; }); })
        .then(function (got) {
          if (!card) { return; }
          if (!got.ok || !got.said.saved) {
            drawNote({ problem: true, words: got.said.error || "The note could not be saved.", keep: typed });
            return;
          }
          var chronology = told.on_chronology ? ", and an event on the incident's chronology." : ".";
          if (got.said.on === "line") {
            var line = lineById(got.said.line);
            if (line) { line.note = got.said.note; line.note_by = got.said.note_by; line.note_on = got.said.note_on; }
            drawLines();
            follow(media() ? media().currentTime : told.seconds);
            saved(got.said.note ? "Noted on the line at " + (line ? line.clock : told.clock) + chronology : "The note is removed.",
              ".preview-line[data-line='" + got.said.line + "']");
            return;
          }
          var kept = got.said.moment;
          told.moment_notes = (told.moment_notes || []).filter(function (one) { return one.id !== sent.id && one.id !== kept.id; });
          if (kept.id !== null && kept.note) { told.moment_notes.push(kept); }
          drawLines();
          follow(media() ? media().currentTime : told.seconds);
          saved(kept.note ? "Noted at " + kept.clock + chronology : "The note is removed.",
            kept.id !== null && kept.note ? ".preview-line.kept[data-kept='" + kept.id + "']" : "");
        })
        .catch(function () { if (card) { drawNote({ problem: true, words: "The note could not be saved. Try again.", keep: typed }); } });
    }

    function save() {
      if (noting !== null && typeof noting === "object") { saveAtTheMoment(); return; }
      var one = lineById(noting);
      var box = card.querySelector("#preview-note-text");
      if (!one || !box) { return; }
      var typed = box.value;
      saving();
      fetch(told.note_url + one.id + "/note", {
        method: "POST",
        credentials: "same-origin",
        headers: { "Content-Type": "application/json", "X-CSRFToken": cookie("csrftoken") },
        body: JSON.stringify({ note: typed, was: box.dataset.was || "" })
      }).then(function (answer) { return answer.json().then(function (said) { return { ok: answer.ok, status: answer.status, said: said }; }); })
        .then(function (got) {
          if (!card) { return; }
          if (got.status === 409 && got.said.note !== undefined) {
            // Changed under us (v1.123.0): the line shows the new words, the
            // box keeps the typed ones, and the next save opens on the new.
            one.note = got.said.note; one.note_by = got.said.note_by; one.note_on = got.said.note_on;
            drawLines();
            drawNote({ problem: true, words: got.said.error, keep: typed, was: one.note });
            return;
          }
          if (!got.ok || !got.said.saved) {
            drawNote({ problem: true, words: got.said.error || "The note could not be saved.", keep: typed });
            return;
          }
          one.note = got.said.note; one.note_by = got.said.note_by; one.note_on = got.said.note_on;
          drawLines();
          follow(media() ? media().currentTime : told.seconds);
          var words = one.note
            ? "Noted on the line at " + one.clock + (told.on_chronology ? ", and an event on the incident's chronology." : ".")
            : "The note is removed.";
          saved(words, ".preview-line[data-line='" + one.id + "']");
        })
        .catch(function () { if (card) { drawNote({ problem: true, words: "The note could not be saved. Try again.", keep: typed }); } });
    }

    function pressed(event) {
      var act = event.target.closest("[data-preview-act]");
      if (act) {
        if (act.dataset.previewAct === "close") { close(); }
        else if (act.dataset.previewAct === "cancel") { noting = null; drawNote(null); }
        else if (act.dataset.previewAct === "save") { save(); }
        else if (act.dataset.previewAct === "accept") { decideProposed("accept"); }
        else if (act.dataset.previewAct === "dismiss") { decideProposed("dismiss"); }
        else if (act.dataset.previewAct === "accept-edit") { drawProposedEdit(); }
        else if (act.dataset.previewAct === "note-finding") { noteFinding(); }
        else if (act.dataset.previewAct === "accept-edit-save") { var typed = card.querySelector("#preview-note-text"); if (typed && typed.value.trim()) { decideProposed("accept_edit", typed.value); } }
        return;
      }
      var atMoment = event.target.closest("[data-preview-moment]");
      if (atMoment && !atMoment.disabled) {
        var there = keptAtTheMoment();
        noting = { moment: there ? there.id : null };
        drawNote(null);
        return;
      }
      var keptNote = event.target.closest("[data-preview-kept]");
      if (keptNote && !keptNote.disabled) {
        noting = { moment: parseInt(keptNote.dataset.previewKept, 10) };
        drawNote(null);
        return;
      }
      var note = event.target.closest("[data-preview-note]");
      if (note && !note.disabled && note.dataset.previewNote) {
        noting = parseInt(note.dataset.previewNote, 10);
        drawNote(null);
        return;
      }
      var seek = event.target.closest("[data-preview-seek]");
      if (seek) {
        event.preventDefault();
        seekTo(parseFloat(seek.dataset.previewSeek));
      }
    }

    function seekTo(at) {
      var player = media();
      if (player) { player.currentTime = at; player.play(); }
      follow(at, true);
    }
    // One sample: from half a second before it to half a second after (v1.152.0).
    function playSpan(start, end) {
      stopAt = isNaN(end) ? null : end + 0.5;
      seekTo(Math.max(0, start - 0.5));
    }

    // Dragged by its head, kept inside the window.
    function drag(head) {
      var from = null;
      head.addEventListener("pointerdown", function (event) {
        if (event.button !== 0 || event.target.closest("button")) { return; }
        var box = card.getBoundingClientRect();
        from = { x: event.clientX - box.left, y: event.clientY - box.top };
        head.setPointerCapture(event.pointerId);
        event.preventDefault();
      });
      head.addEventListener("pointermove", function (event) {
        if (!from || !card) { return; }
        var box = card.getBoundingClientRect();
        var left = Math.min(window.innerWidth - box.width - 4, Math.max(4, event.clientX - from.x));
        var top = Math.min(window.innerHeight - 40, Math.max(4, event.clientY - from.y));
        card.style.left = left + "px";
        card.style.top = top + "px";
        card.style.right = "auto";
        card.style.bottom = "auto";
      });
      function letGo() {
        from = null;
        if (card && card.classList.contains("hearing") && card.style.left) {
          hearingPlace = { left: card.style.left, top: card.style.top };
        }
        if (card && card.classList.contains("window") && card.style.left) {
          windowPlace = { left: card.style.left, top: card.style.top };
        }
      }
      head.addEventListener("pointerup", letGo);
      head.addEventListener("pointercancel", letGo);
    }

    function open(given) {
      if (!given || !given.recording) { return; }
      // One sound at a time (v1.142.2): the page's own player pauses before
      // the Preview plays, and stays paused when the Preview closes.
      if (window.VIEWER && typeof window.VIEWER.pause === "function") { window.VIEWER.pause(); }
      var seconds = Math.max(0, parseFloat(given.seconds) || 0);
      var same = card && asked && asked.recording === given.recording;
      if (asked && asked.from && asked.from !== given.from) { asked.from.classList.remove("previewing"); }
      // Whose voice (v1.151.0): the person, their role, the recordings that
      // taught the print (tabs) and the speaker label to fetch samples for.
      var tabs = given.tabs;
      if (typeof tabs === "string") { try { tabs = JSON.parse(tabs); } catch (e) { tabs = []; } }
      asked = {
        recording: given.recording, seconds: seconds, from: given.from || null,
        person: given.person || "", role: given.role || "", tabs: Array.isArray(tabs) ? tabs : [],
        speaker: given.speaker || given.person || "",
        // A proposed event (v1.169.0): its sentence above the lines, and
        // Accept, Accept and edit and Dismiss in the foot.
        proposed: given.proposed || null,
        // A comparison's finding with no moment (v1.170.0): Choose the
        // moment, Make it a note here in the foot.
        finding: given.finding || null,
        exact: !!given.exact,
        // Opened from a chat answer or a Search hit: the seen lines too.
        seen: !!given.seen
      };
      if (asked.from && asked.from.classList) { asked.from.classList.add("previewing"); }
      noting = null;
      // A card of another kind (the page's panel for a citation, the window
      // for a voice) is rebuilt rather than reused.
      if (card && !host && card.classList.contains("snippet") !== isSnippet()) { close(); asked = {
        recording: given.recording, seconds: seconds, from: given.from || null,
        person: given.person || "", role: given.role || "", tabs: Array.isArray(tabs) ? tabs : [],
        speaker: given.speaker || given.person || "", proposed: given.proposed || null, finding: given.finding || null, exact: !!given.exact, seen: !!given.seen
      }; if (asked.from && asked.from.classList) { asked.from.classList.add("previewing"); } }
      if (!card) { build(); }
      if (same && media()) {
        // The same recording: the player goes there and the lines are read again.
        var player = media();
        var from = Math.max(0, seconds - 10);
        told = null;
        var mine = ++asking;
        lastFetch = Date.now();
        fetch(url(seconds), { credentials: "same-origin" })
          .then(function (answer) { return answer.ok ? answer.json() : null; })
          .then(function (got) {
            if (!card || mine !== asking || !got) { return; }
            told = got;
            draw(false);
            if (isSnippet()) {
              // A snippet of the same recording: the line heard, and stop after it.
              var line = snippetLine();
              from = told.clock_verdict ? told.clock_verdict.play_from : Math.max(0, (line ? line.start : seconds) - 0.5);
              stopAt = told.clock_verdict ? told.clock_verdict.play_to : ((line ? line.end : seconds) + 0.5);
            } else { stopAt = null; }
            player.currentTime = given.keepTime ? player.currentTime : from;
            if (!given.quiet) { player.play(); }
            follow(given.keepTime ? player.currentTime : seconds, true);
          })
          .catch(function () { /* the card stays as it was */ });
        return;
      }
      card.querySelector(".preview-media").innerHTML = "";
      card.querySelector(".preview-lines").innerHTML = "<p class='muted small preview-none'>Reading the lines...</p>";
      card.querySelector(".preview-foot").innerHTML = "";
      told = null;
      read(seconds, true);
    }

    // The line lit now, for a page that wants to open the note on it (N).
    function noteOnLit() {
      if (!card) { return; }
      var lit = card.querySelector(".preview-line.now[data-line]");
      var button = lit ? lit.querySelector("[data-preview-note]") : card.querySelector(".preview-foot [data-preview-note], .preview-foot [data-preview-moment]");
      if (button && !button.disabled) { button.click(); }
    }

    if (!host) {
      document.addEventListener("keydown", function (event) {
        if (event.key !== "Escape" || !card) { return; }
        if (noting !== null) { noting = null; drawNote(null); event.stopPropagation(); return; }
        if (event.target.closest && event.target.closest("textarea, input")) { return; }
        // The Preview goes first; the panel behind it stays open.
        event.stopPropagation();
        close();
      }, true);
    }

    return {
      open: open,
      close: close,
      isOpen: function () { return !!card; },
      media: media,
      told: function () { return told; },
      asked: function () { return asked; },
      seek: seekTo,
      playSpan: playSpan,
      noteOnLit: noteOnLit,
      cancelNote: function () { if (card && noting !== null) { noting = null; drawNote(null); return true; } return false; }
    };
  }

  var floating = make({});

  // A hit of the case page's Search plays here too: a button beside its time.
  document.addEventListener("click", function (event) {
    // Inside the card (v1.151.0): a tab is another recording of the same
    // person; a sample seeks to it and plays.
    var tab = event.target.closest(".preview-card [data-preview-tab]");
    if (tab) {
      var was = floating.asked() || {};
      floating.open({ recording: tab.dataset.previewTab, seconds: tab.dataset.previewTabAt, from: was.from, person: was.person, role: was.role, tabs: was.tabs, speaker: was.speaker });
      return;
    }
    var sample = event.target.closest(".preview-card [data-preview-sample]");
    if (sample) {
      floating.playSpan(parseFloat(sample.dataset.previewSample), parseFloat(sample.dataset.previewSampleEnd));
      return;
    }
    var hit = event.target.closest("[data-preview-recording]");
    if (!hit) { return; }
    event.preventDefault();
    floating.open({
      recording: hit.dataset.previewRecording, seconds: hit.dataset.previewAt, from: hit,
      person: hit.dataset.previewPerson || "", role: hit.dataset.previewRole || "",
      tabs: hit.dataset.previewTabs || "", speaker: hit.dataset.previewSpeaker || "",
      // A Search hit says so on its button; a note's time does not.
      seen: hit.dataset.previewSeen === "1"
    });
  });

  window.Preview = {
    open: floating.open,
    close: floating.close,
    isOpen: floating.isOpen,
    // The Map tab (Phase 12) keeps its clock in step with the player.
    media: floating.media,
    asked: floating.asked,
    seek: floating.seek,
    mount: function (host, options) { return make(Object.assign({ host: host }, options || {})); }
  };
})();

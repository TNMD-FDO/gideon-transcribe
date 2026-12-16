// The guided Speakers page (Phase 5 chapter 3, "The guided page", v1.148.0),
// line by line since v1.286.0 ("Manage speakers, line by line"; the drawing
// docs/spec/mockups/phase-5-manage-speakers-checked.html). The sit-down
// version of the recording page's flow: the whole recording, one Speaker
// after another. Three columns: the Speakers on this recording with how many
// of each one's lines a person has checked, one question at a time, and the
// transcript with the picture above it. The guide at the top says where you
// are, what to do now and how to go back.
//
// For each Speaker, two steps: say who it is, then yes or no to each of its
// lines. Nothing changes until the one button at the end of the lines, and
// that goes through the door the recording's page uses (speaker/by-line).
// The page reads the Speakers (speakers/cards), the transcript (/segments),
// the check's state (/assistant) and the people who can be chosen (/picker),
// and reads them again after each change. Nothing here decides anything by
// itself, and nothing answers a line for the person.

(function () {
  "use strict";

  var V = window.VIEWER;
  // Done: back to the recording's page, or, in a window, the window closes (v1.154.0).
  function leave() { if (V.inWindow) { window.close(); return; } window.location.href = V.backUrl; }
  var root = document.getElementById("sg");
  if (!V || !root || !document.getElementById("sg-focus")) { return; }
  var UI = window.UI || { toast: function () {}, icon: function () { return ""; } };
  var cards = JSON.parse(document.getElementById("sg-cards").textContent);

  var el = {
    step: document.getElementById("sg-step"),
    bars: document.getElementById("sg-bars"),
    count: document.getElementById("sg-count"),
    tally: document.getElementById("sg-tally"),
    undo: document.getElementById("sg-undo"),
    back: document.getElementById("sg-back"),
    next: document.getElementById("sg-next"),
    now: document.getElementById("sg-now"),
    desk: document.getElementById("sg-desk"),
    cast: document.getElementById("sg-cast"),
    focus: document.getElementById("sg-focus"),
    context: document.getElementById("sg-context"),
    picture: document.getElementById("sg-picture"),
    fold: document.getElementById("sg-pic-fold"),
    foot: root.querySelector(".sg-foot"),
    play: document.getElementById("sg-play"),
    time: document.getElementById("sg-time"),
    scrub: document.getElementById("sg-scrub"),
    windowButton: document.getElementById("sg-window"),
    closeWindow: document.getElementById("sg-done-window"),
    winState: document.getElementById("sg-win-state"),
    player: document.getElementById("player")
  };

  // What the page holds -------------------------------------------------------

  var state = {};        // the /assistant answer
  var check = {};        // state.speaker_check
  var segments = [];     // the transcript's lines
  var said = { cant: [], not: {} };   // what people have said about the app's labels
  var offer = { people: [], wearers: [], roles: [], in_case: false };   // who can be chosen
  var undoLine = "";     // what Undo would take back, in words
  var at = "";           // the Speaker in hand, by the name or label its lines carry
  var screen = "who";    // who | lines | done | end | system
  var change = false;    // choosing again for a Speaker that has a name
  var walk = null;       // the yes and no in hand
  var skipped = {};      // the Speakers passed over on this visit
  var receipt = "";      // what the last press did, as html
  var canUndo = false;   // the receipt offers Undo
  var busy = false;      // a press is on its way to the app
  var camera = null;     // whose camera made this recording, as its path file says, or null
  var hasPath = false;   // the recording has a path file, and Maps are on
  var hereAt = {};       // what the cameras' files say of a moment, by the moment
  var lastFrom = "";     // the Speaker the last change here was made to, for Undo to go back to

  // Small helpers --------------------------------------------------------------

  function escape(text) {
    return String(text === undefined || text === null ? "" : text)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;").replace(/'/g, "&#39;");
  }
  function cookie(name) {
    var found = document.cookie.match("(^|;)\\s*" + name + "\\s*=\\s*([^;]+)");
    return found ? found.pop() : "";
  }
  function plural(n, word, words) { return n + " " + (n === 1 ? word : (words || word + "s")); }
  function lower(text) { return String(text || "").trim().toLowerCase(); }
  function clock(seconds) {
    var s = Math.max(0, Math.floor(seconds || 0));
    var m = Math.floor(s / 60);
    return m + ":" + (s % 60 < 10 ? "0" : "") + (s % 60);
  }
  function send(url, body, asForm) {
    var options = { method: "POST", headers: { "X-CSRFToken": cookie("csrftoken") } };
    if (asForm) {
      options.headers["Content-Type"] = "application/x-www-form-urlencoded";
      options.body = new URLSearchParams(body || {});
    } else {
      options.headers["Content-Type"] = "application/json";
      options.body = JSON.stringify(body || {});
    }
    return fetch(url, options).then(function (answer) {
      return answer.json().then(function (told) { return { ok: answer.ok, said: told }; }, function () { return { ok: answer.ok, said: {} }; });
    }).catch(function () { return { ok: false, said: { error: "The app did not answer." } }; });
  }
  function read(url) { return fetch(url).then(function (answer) { return answer.json(); }); }
  function problem(told, fallback) {
    UI.toast((told && (told.error || told.why)) || fallback || "That was not changed.", { problem: true, icon: "warning" });
  }
  function cardOf(name) { return cards.find(function (one) { return one.name === name; }) || null; }
  function colourOf(name) { var card = cardOf(name); return card ? card.colour : ""; }
  function isLabel(name) { return /^(Side \d+ )?Speaker \d+$/.test(name || ""); }
  function shortName(name) { return isLabel(name) ? name : String(name || "").split(" ")[0]; }
  function remember(key, value) { try { sessionStorage.setItem("sg-" + V.recording + "-" + key, String(value)); } catch (e) { /* no storage */ } }
  function recall(key) { try { return sessionStorage.getItem("sg-" + V.recording + "-" + key); } catch (e) { return null; } }

  // The player -------------------------------------------------------------------

  var stopAt = null;
  function play(start, end) {
    if (!el.player) { return; }
    el.player.currentTime = Math.max(0, start || 0);
    stopAt = end || null;
    // A browser may refuse sound before the first press on the page.
    var started = el.player.play();
    if (started && started.catch) { started.catch(function () {}); }
  }
  function pause() { if (el.player && !el.player.paused) { stopAt = null; el.player.pause(); } }
  function toggle() {
    if (!el.player) { return; }
    if (el.player.paused) { stopAt = null; el.player.play(); } else { el.player.pause(); }
  }
  function playSamples(card) {
    var samples = card.samples || [];
    if (!samples.length || !el.player) { return; }
    var i = 0;
    function next() {
      if (i >= samples.length) { el.player.removeEventListener("sg-stopped", next); return; }
      var one = samples[i++];
      play(Math.max(0, one.start - 0.5), one.end + 0.5);
    }
    el.player.addEventListener("sg-stopped", next);
    next();
  }
  // The picture shows the moment of a line without playing it.
  function show(start) {
    if (el.player && el.player.paused) { try { el.player.currentTime = Math.max(0, start || 0); } catch (e) { /* not loaded yet */ } }
  }
  if (el.player) {
    el.player.addEventListener("timeupdate", function () {
      if (stopAt !== null && el.player.currentTime >= stopAt) {
        el.player.pause();
        stopAt = null;
        el.player.dispatchEvent(new Event("sg-stopped"));
      }
      if (el.time) { el.time.textContent = clock(el.player.currentTime) + " / " + clock(el.player.duration); }
      if (el.scrub && el.player.duration && !el.scrub.matches(":active")) { el.scrub.value = Math.round(1000 * el.player.currentTime / el.player.duration); }
    });
    el.player.addEventListener("loadedmetadata", function () { if (el.time) { el.time.textContent = "0:00 / " + clock(el.player.duration); } });
    el.player.addEventListener("play", function () { if (el.play) { el.play.innerHTML = UI.icon("pause") + " Pause"; } });
    el.player.addEventListener("pause", function () { if (el.play) { el.play.innerHTML = UI.icon("play") + " Play"; } });
    if (el.play) { el.play.addEventListener("click", toggle); }
    if (el.scrub) { el.scrub.addEventListener("input", function () { if (el.player.duration) { stopAt = null; el.player.currentTime = el.player.duration * el.scrub.value / 1000; } }); }
  }

  // The data -------------------------------------------------------------------------

  function load() {
    var base = "/recording/" + V.recording;
    return Promise.all([
      read(base + "/speakers/cards"),
      read(base + "/segments?words=0"),
      read(base + "/assistant").catch(function () { return {}; }),
      read(base + "/picker").catch(function () { return {}; })
    ]).then(function (all) {
      cards = (all[0] && all[0].cards) || [];
      said = (all[0] && all[0].said) || { cant: [], not: {} };
      undoLine = (all[0] && all[0].undo) || "";
      camera = (all[0] && all[0].camera) || null;
      hasPath = !!(all[0] && all[0].has_path);
      segments = (all[1] && all[1].segments) || [];
      state = all[2] || {};
      check = state.speaker_check || {};
      offer = all[3] || {};
      drawTranscript();
      return true;
    }).catch(function () {
      el.step.textContent = "The speakers could not be read.";
      el.now.textContent = "Reload the page; if it keeps failing, the recording's page still works.";
      return false;
    });
  }

  function pendingRows() { return (check.pending || []).slice(); }
  // The lines the app itself doubts: a line the voice holds in doubt, a mixed
  // line, a line with a correction proposed. The page says only that the app
  // is unsure, never whom the check would give the line to.
  function doubted(id) { return pendingRows().some(function (one) { return one.segment === id; }); }

  // Who is who ----------------------------------------------------------------------------

  function people() { return cards.filter(function (one) { return !one.system; }); }
  function linesOf(name) {
    var list = [];
    segments.forEach(function (seg, index) { if (seg.speaker === name) { list.push(index); } });
    return list;
  }
  function checkedOf(name) { return linesOf(name).filter(function (index) { return segments[index].checked; }).length; }
  function cantTell(name) { return (said.cant || []).indexOf(name) !== -1; }
  function notOf(name) { return ((said.not || {})[name] || []).map(lower); }
  function toDo(card) {
    if (!card.named) { return !cantTell(card.name); }
    return checkedOf(card.name) < linesOf(card.name).length;
  }
  // The lines under a Speaker somebody could not place.
  function unplaced() {
    return people().filter(function (one) { return !one.named && cantTell(one.name); })
      .reduce(function (sum, one) { return sum + linesOf(one.name).length; }, 0);
  }
  // The next Speaker with something left, going down the list from this one
  // and round again. `was` is where the Speaker stood in the list, for one
  // whose lines have all gone to somebody else.
  function nextAfter(name, was) {
    var list = people();
    var from = list.findIndex(function (one) { return one.name === name; });
    if (from === -1) { from = Math.max(-1, Math.min(list.length - 1, (was === undefined ? 0 : was) - 1)); }
    for (var step = 1; step <= list.length; step += 1) {
      var one = list[(from + step) % list.length];
      if (one && toDo(one) && !skipped[one.name]) { return one.name; }
    }
    return null;
  }
  function placeOf(name) { return people().findIndex(function (one) { return one.name === name; }); }

  // The guide ------------------------------------------------------------------------

  function walking() { return screen === "lines" || screen === "done"; }
  // A walk is in hand once an answer has been given: leaving it then would lose the answers.
  function inHand() { return walking() && !!walk && (walk.trail.length > 0 || screen === "done"); }

  function drawGuide() {
    var card = screen === "end" ? null : cardOf(at);
    var step, now, count;
    if (screen === "end") {
      step = "Done"; count = "";
      now = people().filter(toDo).length
        ? "You have been down the list. What you left for later is listed here; press one to go back to it, or finish."
        : unplaced() ? "Every speaker has a name or was set aside. A line nobody could place keeps the app's label."
        : "Every speaker has a name and a person has checked every line.";
    } else if (screen === "system") {
      step = "The phone system"; count = card ? plural(card.lines, "line") : "";
      now = "This is the phone system, not a person. Nothing to name; check its lines if you like.";
    } else if (!walking()) {
      step = "Step 1 of 2 · Say who";
      count = card ? card.name + " · " + plural(linesOf(at).length, "line") : "";
      now = card && card.named && !change
        ? "This speaker has a name. Check its lines, change who it is, or go on to the next speaker."
        : "Say who this speaker is. Then you hear each of its lines and say yes or no.";
    } else {
      step = "Step 2 of 2 · Yes or no to each line";
      count = at + (screen === "done" ? " · every answer in" : " · line " + (walk.pos + 1) + " of " + walk.queue.length);
      now = screen === "done"
        ? "Look at the count, then press the button. Nothing has changed yet."
        : "Hear the line, then say yes or no. Nothing changes until the button at the end.";
    }
    el.step.textContent = step;
    el.bars.innerHTML = screen === "end" ? "<i class='done'></i><i class='done'></i>"
      : screen === "system" ? ""
      : walking() ? "<i class='done'></i><i class='on'></i>" : "<i class='on'></i><i></i>";
    el.count.textContent = count;
    el.now.textContent = now;
    var list = people();
    var all = 0, done = 0;
    list.forEach(function (one) { all += linesOf(one.name).length; done += checkedOf(one.name); });
    var named = list.filter(function (one) { return one.named; }).length;
    var loose = unplaced();
    el.tally.innerHTML = "<span class='meter'><b style='width:" + (all ? Math.round(100 * done / all) : 0) + "%'></b></span>" +
      "<span><b>" + done + " of " + all + "</b> lines checked by a person · " + named + " of " + list.length + " speakers named" +
      (loose ? " · " + plural(loose, "line") + " nobody could place" : "") + "</span>";
    el.undo.hidden = !undoLine;
    el.undo.title = undoLine ? "Take back the last change: " + undoLine : "Take back the last change";
    el.next.disabled = inHand() || screen === "end";
    el.next.title = inHand() ? "Finish or cancel this speaker first" : "Leave this speaker for now and go to the next";
    el.back.disabled = !walking() && !change && screen !== "end" && placeOf(at) <= 0 && screen !== "system";
  }

  // The speakers, down the left ---------------------------------------------------------

  function drawCast() {
    var rows = people().map(function (one) {
      var n = linesOf(one.name).length;
      var done = checkedOf(one.name);
      var where;
      if (!one.named) {
        where = plural(n, "line") + (cantTell(one.name) ? " · can’t tell who" : " · no name yet" + (skipped[one.name] ? " · skipped" : ""));
      } else if (done === n) {
        where = UI.icon("done") + (n === 1 ? "1 line, checked" : "all " + n + " lines checked");
      } else {
        where = "<span class='meter'><b style='width:" + Math.round(100 * done / n) + "%'></b></span>" + done + " of " + n + " lines checked" + (skipped[one.name] ? " · skipped" : "");
      }
      // The Speaker who has the name of this camera's own officer says so
      // (v1.287.0; Phase 12 chapter 4): whose camera it is, never who speaks.
      if (isOwn(one.name) && one.named) { where += "<span class='own-camera'>" + UI.icon("camera") + escape(camera.mark) + "</span>"; }
      return "<div class='row" + (one.name === at && screen !== "end" ? " on" : "") + "' role='button' tabindex='0' data-go='" + escape(one.name) + "' style='--speaker: " + escape(one.colour) + "'" +
        (inHand() && one.name !== at ? " title='Finish or cancel the speaker in hand first'" : "") + ">" +
        "<span class='sg-dot'></span><span class='nm" + (one.named ? "" : " unnamed") + "' title='" + escape(one.name) + "'>" + escape(one.name) + "</span>" +
        ((one.samples || []).length && el.player ? "<button type='button' class='sg-prev' data-sample='" + escape(one.name) + "' title='Play a sample of this speaker'>" + UI.icon("play") + " Hear</button>" : "<span></span>") +
        "<span class='st'>" + where + "</span></div>";
    }).join("");
    var system = cards.filter(function (one) { return one.system; }).map(function (one) {
      return "<div class='row sys" + (one.name === at && screen === "system" ? " on" : "") + "' role='button' tabindex='0' data-go='" + escape(one.name) + "'>" +
        "<span class='sg-dot'></span><span class='nm'>The phone system</span><span></span>" +
        "<span class='st'>" + plural(one.lines, "line") + " · not a person</span></div>";
    }).join("");
    el.cast.innerHTML = "<div class='sg-label'>Speakers on this recording</div>" +
      (camera ? "<p class='gentle own-camera' id='sg-camera'>" + UI.icon("camera") + "<span>" + escape(camera.words) + "</span></p>" : "") + rows + system +
      "<p class='gentle'>" + UI.icon("info") + "<span>Speakers are the app's best guess. It can put two people under one speaker, or split one person in two. A line counts as checked when a person has heard it and said whose it is.</span></p>";
  }

  // The cameras' files (Phase 12 chapter 4; v1.287.0) ---------------------------------------
  // Whose camera made the recording, and where the other officers' cameras
  // were when a line was said. It orders the names and puts a fact under
  // the eye; it answers nothing, and the app names nobody by itself.

  function isOwn(name) { return !!camera && lower(name) === lower(camera.name); }
  function officerOf(name) {
    var key = lower(name);
    return (offer.officers || []).filter(function (one) { return lower(one.name) === key; })[0] || null;
  }
  function awayWords(metres) { return metres < 1000 ? metres + " m away" : (metres / 1000).toFixed(1) + " km away"; }

  // What the files say of the moment a Speaker first speaks: asked once,
  // and the screen drawn again when the answer is in.
  function askHere(card) {
    var mine = linesOf(card.name);
    if (!mine.length || !hasPath || !(offer.officers || []).length) { return null; }
    var key = segments[mine[0]].start.toFixed(1);
    if (hereAt[key] !== undefined) { return hereAt[key] || null; }
    hereAt[key] = false;
    read("/recording/" + V.recording + "/path/where?t=" + encodeURIComponent(key)).then(function (told) {
      hereAt[key] = told && told.has_path ? told : false;
      if (at === card.name && screen === "who" && hereAt[key]) { draw(); }
    }).catch(function () { hereAt[key] = false; });
    return null;
  }

  // From the file's answer: this camera's own officer, and each other
  // officer's nearest camera in metres. An officer's own second camera is
  // nobody else being near.
  function placedBy(told) {
    var out = { own: camera ? lower(camera.name) : "", metres: {}, reach: 50, when: "", fix: false };
    if (!told) { return out; }
    out.own = lower(told.wearer) || out.own;
    out.reach = told.near_metres || 50;
    out.when = told.when || "";
    out.fix = !!told.fix;
    (told.near || []).forEach(function (one) {
      var name = lower(one.wearer);
      if (!name || one.own || name === out.own) { return; }
      if (out.metres[name] === undefined || one.metres < out.metres[name]) { out.metres[name] = one.metres; }
    });
    return out;
  }

  // The fact on each line (the amendment of 2026-12-15): asked for all the
  // lines of the yes and no at once, where the name is one the files give.
  function askFacts(w) {
    var key = lower(w.to);
    if (!hasPath || !officerOf(w.to)) { return; }
    w.files = { own: isOwn(w.to), at: {} };
    if (w.files.own) { return; }
    var most = 2000;
    for (var from = 0; from < w.queue.length; from += most) {
      (function (part, first) {
        send("/recording/" + V.recording + "/path/officers", { times: part.map(function (index) { return segments[index].start; }) }).then(function (a) {
          if (!a.ok || !a.said || !a.said.has_path || walk !== w) { return; }
          (a.said.at || []).forEach(function (row, j) {
            var metres;
            Object.keys(row.metres || {}).forEach(function (name) { if (lower(name) === key) { metres = row.metres[name]; } });
            w.files.at[w.queue[first + j]] = { fix: !!row.fix, metres: metres };
          });
          drawFiles();
        });
      })(w.queue.slice(from, from + most), from);
    }
  }
  function filesFact(w, index) {
    if (!w || !w.files) { return ""; }
    if (w.files.own) { return UI.icon("camera") + " " + escape(w.to) + " " + escape(camera.mark) + "."; }
    var row = w.files.at[index];
    return row && row.metres !== undefined ? UI.icon("camera") + " " + escape(w.to) + "'s camera was " + awayWords(row.metres) + " when this was said." : "";
  }
  function drawFiles() {
    var slot = el.focus.querySelector(".slot.files");
    if (slot && walk && screen === "lines") { slot.innerHTML = filesFact(walk, walk.queue[walk.pos]); }
  }

  // Step 1: say who -------------------------------------------------------------------------

  // The answers the voice and the words offer for a Speaker, ranked as the
  // guided page has ranked them since v1.150.0.
  function candidatesFor(card) {
    var out = [];
    var label = card.name;
    var book = check.voice_book || {};
    ((check.voice_matches || {}).matches || []).forEach(function (group) {
      if (group.speaker !== label || group.kind === "side") { return; }
      // Weak in conflict (v1.150.0): two or more people over one voice and
      // none of them better than medium. Such answers never lead the screen;
      // they fold away, to be heard before anything is pressed.
      var weak = group.kind === "conflict" && group.people.every(function (person) { return person.rating !== "high"; });
      group.people.forEach(function (person) {
        out.push({
          kind: "case", name: person.name, role: person.role, rating: person.rating, weak: weak, cross: !!person.cross_kind,
          why: "their voice on " + plural(person.recordings, "recording") + " of this case" + (group.kind === "conflict" ? " · two of the case's voices claim this one" : "") + (person.caution ? " · " + person.caution : ""),
          heard: person.heard || []
        });
      });
    });
    (book.checks || []).forEach(function (group) {
      if (group.speaker !== label) { return; }
      if (group.kind === "none") {
        out.push({ kind: "none", name: "No voice in the " + group.unit + " unit's book sounds like this one", why: group.compared + " compared, " + group.at, again: true });
        return;
      }
      group.voices.forEach(function (voice) {
        out.push({
          kind: "book", name: voice.name, role: voice.role, rating: voice.rating,
          why: "the " + group.unit + " unit's known voices, " + plural(voice.cases, "case"),
          heard: voice.heard || [], openable: voice.openable
        });
      });
    });
    if (book.on && book.can && book.can[label] && !(book.checks || []).some(function (g) { return g.speaker === label; })) {
      out.push({ kind: "bookcheck", unit: book.unit, ok: book.can[label].ok, why: book.can[label].why });
    }
    (state.pending || []).forEach(function (hint) {
      if (hint.speaker !== label || hint.kind !== "name") { return; }
      out.push({ kind: "hint", name: hint.name, why: "at " + clock(hint.start) + ": “" + hint.quote + "” · a name said on the call; the words only, no voice", start: hint.start });
    });
    // A person somebody said these lines are not is never the voice's best.
    var ruled = notOf(label);
    out = out.filter(function (one) { return !one.name || one.kind === "none" || one.kind === "bookcheck" || ruled.indexOf(lower(one.name)) === -1; });
    var best = out.findIndex(function (one) { return one.kind === "case" && one.rating === "high"; });
    if (best < 0) { best = out.findIndex(function (one) { return (one.kind === "case" && !one.weak) || one.kind === "book"; }); }
    if (best >= 0) { out[best].best = true; }
    return out;
  }

  function ratingWords(rating) { return rating === "high" ? "sounds very like" : "sounds a bit like"; }

  function hearButtons(candidate) {
    return (candidate.heard || []).slice(0, 1).map(function (one) {
      // The Preview opens as the page's panel (v1.151.0) with the person,
      // their role, a tab per recording that taught the print, and their
      // samples on the recording it plays.
      return "<button type='button' class='sg-prev' data-preview-recording='" + escape(one.recording) + "' data-preview-at='" + one.start + "' data-preview-person='" + escape(candidate.name) + "' data-preview-role='" + escape(candidate.role || "") + "' data-preview-speaker='" + escape(candidate.name) + "' data-preview-tabs='" + escape(JSON.stringify((candidate.heard || []).map(function (h) { return { recording: h.recording, title: h.title, start: h.start }; }))) + "' title='Hear " + escape(candidate.name) + " on " + escape(one.title) + "'>" + UI.icon("play") + " Hear</button>";
    }).join("") + (!(candidate.heard || []).length && candidate.kind === "book" && !candidate.openable ? "<span class='pill small' title='The voice is heard only from a recording you may open'>heard on a case you may not open</span>" : "");
  }

  // One answer: a name, why it is offered, a way to hear them, and Choose.
  // Choosing names nothing: it starts the yes and no over the lines.
  function choiceRow(one) {
    var pill = one.kind === "hint" ? "<span class='pill small'>a name said on the call</span>"
      : one.rating ? "<span class='pill small " + (one.rating === "high" ? "ok" : "") + "'>" + ratingWords(one.rating) + "</span>" + (one.cross ? " <span class='pill small warn' title='Taught on another kind of recording'>another kind of recording</span>" : "")
      : "";
    var hear = one.kind === "hint" ? "<button type='button' class='sg-play tiny' data-start='" + one.start + "' data-end='" + (one.start + 6) + "'>" + UI.icon("play") + "</button>"
      : one.sample ? "<button type='button' class='sg-prev sg-play' data-start='" + Math.max(0, one.sample.start - 0.5) + "' data-end='" + (one.sample.end + 0.5) + "' title='Hear " + escape(one.name) + " on this recording'>" + UI.icon("play") + " Hear</button>"
      : hearButtons(one);
    return "<div class='sg-choice" + (one.best ? " best" : "") + (one.weak ? " weak" : "") + "'><div><span class='nm'>" + escape(one.name) + "</span> " + (one.role ? "<span class='pill small'>" + escape(one.role) + "</span> " : "") + (one.own && camera ? "<span class='pill small own-camera'>" + escape(camera.mark) + "</span> " : "") + pill + "<div class='why'>" + escape(one.why) + "</div>" + (one.files ? "<div class='why files'>" + UI.icon("camera") + " " + escape(one.files) + "</div>" : "") + "</div><div class='acts'>" + hear + "<button type='button' class='small" + (one.best ? " primary" : "") + " sg-candidate' data-name='" + escape(one.name) + "' data-role='" + escape(one.role || "") + "'>Choose</button></div></div>";
  }

  // Everyone else who can be chosen, in the order Phase 12 chapter 4 gives
  // (built in v1.287.0): the officers who were here when the Speaker first
  // spoke, this camera's own officer first; the other Speakers already
  // named on this recording; the officers elsewhere; the case's other
  // people. The people somebody said these lines are not come last.
  function othersFor(card, taken) {
    var seen = taken.map(lower);
    var ruled = notOf(card.name);
    var placed = placedBy(askHere(card));
    var out = { here: [], named: [], elsewhere: [], rest: [], fix: placed.fix, when: placed.when, count: 0 };
    function add(one) {
      var key = lower(one.name);
      if (!key || key === lower(card.name) || seen.indexOf(key) !== -1) { return; }
      seen.push(key);
      out.count += 1;
      var officer = officerOf(one.name);
      one.own = !!placed.own && key === placed.own;
      one.away = placed.metres[key];
      var where = one.own ? "this camera's own officer" : one.away !== undefined ? awayWords(one.away) : "";
      var facts = officer ? officer.facts : one.own ? "from its path file" : "";
      var line = facts ? (where ? where + " · " : "") + facts : "";
      if (one.kind === "file") { one.why = line || one.why; } else { one.files = line; }
      if (ruled.indexOf(key) !== -1) {
        one.ruled = true; one.why = "you said these lines are not theirs"; one.rating = "";
        out.rest.push(one);
      } else if (one.own || (one.away !== undefined && one.away <= placed.reach)) {
        out.here.push(one);
      } else if (one.kind === "here") {
        out.named.push(one);
      } else if (one.kind === "file") {
        out.elsewhere.push(one);
      } else {
        out.rest.push(one);
      }
    }
    people().forEach(function (one) {
      if (!one.named) { return; }
      add({ kind: "here", name: one.name, role: one.role, sample: (one.samples || [])[0] || null,
        why: "already on this recording: the lines you say yes to join theirs" });
    });
    (offer.people || []).forEach(function (one) {
      var where = one.recordings || 0;
      add({ kind: "person", name: one.name, role: one.role, heard: one.sample ? [one.sample] : [],
        why: where ? "heard on " + plural(where, "other recording") + " in this case" : "a person of this case" });
    });
    (offer.wearers || []).forEach(function (one) {
      add({ kind: "file", name: one.name, role: "", why: one.facts || "named in a camera's file" });
    });
    // This camera's own officer first, then nearest first.
    out.here.sort(function (a, b) { return (a.own ? -1 : a.away) - (b.own ? -1 : b.away); });
    // Elsewhere nearest first where the files say how far, then as listed.
    out.elsewhere.sort(function (a, b) {
      if (a.away === undefined && b.away === undefined) { return 0; }
      if (a.away === undefined) { return 1; }
      if (b.away === undefined) { return -1; }
      return a.away - b.away;
    });
    out.rest = out.rest.filter(function (one) { return !one.ruled; }).concat(out.rest.filter(function (one) { return one.ruled; }));
    return out;
  }

  function receiptHtml() {
    if (!receipt) { return ""; }
    return "<div class='sg-receipt'>" + receipt + (canUndo ? " <a href='#' data-undo>Undo</a>" : "") + "</div>";
  }
  function head(card, question) {
    var mine = linesOf(card.name);
    return "<div class='sg-h' style='--speaker: " + escape(card.colour) + "'>" +
      (el.player ? "<button type='button' class='sg-bigplay' id='sg-bigplay' title='Hear this speaker'>" + UI.icon("play") + "</button>" : "") +
      "<div><div class='sg-q'><span class='sg-dot'></span>" + question +
      (card.role ? " <span class='pill small role'>" + escape(card.role) + "</span>" : "") + "</div>" +
      "<div class='tiny muted'>" + plural(mine.length, "line") + (mine.length ? ", first at " + clock(segments[mine[0]].start) : "") + "</div></div></div>";
  }
  function fewHtml(mine) {
    if (mine.length > 3) { return ""; }
    return "<div class='sg-few'>" + mine.map(function (index) {
      var seg = segments[index];
      return "<button type='button' class='l sg-play' data-start='" + Math.max(0, seg.start - 0.2) + "' data-end='" + (seg.end + 0.2) + "' title='Play this line'><span class='mono'>" + clock(seg.start) + "</span><span>“" + escape(seg.text) + "”</span></button>";
    }).join("") + "</div>";
  }

  function whoHtml(card) {
    var mine = linesOf(card.name);
    var n = mine.length;
    var done = checkedOf(card.name);
    var skip = "<a href='#' data-skip>Skip this speaker</a>";
    if (card.named && !change) {
      var left = n - done;
      return receiptHtml() + head(card, escape(card.name)) +
        "<p class='sg-done-words'>" + (left
          ? (done ? done + " of " + n + " lines are checked. " : "This speaker was named, but nobody has checked its lines. ") +
            "The app chose which lines are " + escape(card.name) + "'s, and it can be wrong."
          : (n === 1 ? "The one line of " : "Every line of ") + escape(card.name) + " has been heard and checked by a person.") + "</p>" +
        "<div class='quiet'>" +
        (left ? "<button type='button' class='primary' data-check>Check the " + (left === 1 ? "line" : left + " lines") + "</button>"
              : (el.player ? "<button type='button' class='small' data-check='all'>Hear " + (n === 1 ? "it" : "them") + " again</button>" : "")) +
        "<a href='#' data-change>Change who this is</a>" + (left ? skip : "") + "</div>";
    }
    var candidates = candidatesFor(card);
    var strong = candidates.filter(function (one) { return !one.weak; });
    var weak = candidates.filter(function (one) { return one.weak; });
    var others = othersFor(card, candidates.map(function (one) { return one.name || ""; }));
    var top = strong.map(function (one) {
      if (one.kind === "none") {
        return "<div class='sg-choice plain'><div>" + escape(one.name) + "<div class='why'>" + escape(one.why) + "</div></div><div class='acts'><button type='button' class='small sg-bookcheck'>Check again</button></div></div>";
      }
      if (one.kind === "bookcheck") {
        return "<div class='sg-choice plain'><div>The " + escape(one.unit) + " unit's known voices" + (one.ok ? "" : "<div class='why'>" + escape(one.why) + "</div>") + "</div><div class='acts'><button type='button' class='small sg-bookcheck'" + (one.ok ? "" : " disabled title='" + escape(one.why) + "'") + ">Check</button></div></div>";
      }
      return choiceRow(one);
    }).join("");
    var named = strong.some(function (one) { return one.kind === "case" || one.kind === "book" || one.kind === "hint"; });
    var group = offer.in_case ? "Other people in this case" : "Other speakers on this recording";
    function fold(title, rows) {
      return "<details class='sg-weak'><summary>" + title + " (" + rows.length + ")</summary><div class='sg-choices'>" + rows.map(choiceRow).join("") + "</div></details>";
    }
    function headed(title, rows) { return "<div class='sg-label'>" + title + "</div>" + rows.map(choiceRow).join(""); }
    // Here when these lines were said: always in sight, under the voice's best.
    var hereRows = others.here.length
      ? headed(others.fix ? "Here when these lines were said, from the cameras' files" : "This camera's own officer, from its path file", others.here)
      : "";
    var away = "Elsewhere, from the cameras' files";
    var rest;
    if (named) {
      // The voice has an answer: everyone else folds under one line.
      var folded = others.named.concat(others.elsewhere, others.rest);
      rest = folded.length ? fold(group, folded) : "";
    } else {
      rest = others.named.map(choiceRow).join("") +
        (others.elsewhere.length ? (others.here.length ? fold(away, others.elsewhere) : headed("From the cameras' files", others.elsewhere)) : "") +
        (others.rest.length ? (others.here.length || others.elsewhere.length ? fold(group, others.rest) : others.rest.map(choiceRow).join("")) : "");
    }
    var roles = (offer.roles || []).map(function (role) { return "<option>" + escape(role) + "</option>"; }).join("");
    return receiptHtml() + head(card, "Who is " + escape(card.name) + "?") + fewHtml(mine) +
      (cantTell(card.name) ? "<p class='sg-done-words'>You said you can’t tell who this is, so " + (n === 1 ? "the line keeps" : "the lines keep") +
        " the label " + escape(card.name) + ". Choose a name here if you find out.</p>" : "") +
      "<p class='gentle'>" + UI.icon("info") + "<span>" + (n === 1
        ? "The app sorted this line by voice, and it can be wrong. Say who this is, then you hear the line and say yes or no."
        : "The app sorted these lines by voice, and it can be wrong. Say who this is, then you hear each line and say yes or no.") + "</span></p>" +
      "<div class='sg-choices'>" + top +
      (weak.length ? "<details class='sg-weak'><summary>" + weak.length + " weak matches in conflict · listen before choosing</summary><div class='sg-choices'>" +
        weak.map(choiceRow).join("") +
        "<div class='tiny muted'>Two of the case's voices both lean toward this one and neither is sure. Hear each before you choose.</div></div></details>" : "") +
      hereRows + rest +
      "<div class='sg-choice plain new'><input type='text' id='sg-new-name' maxlength='60' placeholder='Someone new: type a name' aria-label='A new name' autocomplete='off'>" +
      (roles ? "<select id='sg-new-role' aria-label='Their role'><option value=''>No role</option>" + roles + "</select>" : "<span></span>") +
      "<button type='button' class='small' data-new title='Next you hear each line and say yes or no. Nothing changes, and nobody is added, until you give them a line.'>Choose</button></div></div>" +
      "<div class='quiet'>" + (change ? "<a href='#' data-change-off>Keep " + escape(card.name) + "</a>"
        : skip + (cantTell(card.name) ? "" : "<a href='#' data-cant>I can’t tell who this is</a>")) + "</div>";
  }

  // The phone system's voice (v1.159.0; the drawing phase-5-system-voices.html,
  // figure 2): the lines by its words and by its voice, each voice-given line
  // with Not the system, each line given back with The system after all;
  // while the voice only counts, what it would have given, and the labels
  // held back by the ceiling.
  function phoneSystemHtml() {
    var ps = check.phone_system;
    if (!ps) { return ""; }
    var top = "Call system: <b>" + plural(ps.words, "line") + "</b> by its words";
    if (ps.voice) { top += ", <b>" + plural(ps.voice, "more line") + " by its voice</b>"; }
    else if (ps.would) { top += " · its voice would have given " + plural(ps.would, "more line") + " (" + escape(ps.name || "the phone system") + " is counting, not moving)"; }
    var held = Object.keys(ps.held || {});
    if (held.length) {
      top += " · held back: " + held.map(function (name) { return plural(ps.held[name], "line") + " of " + escape(name); }).join(", ") + " (that voice sounds like the system; a person should look)";
    }
    var html = "<div class='sg-sys-lines'><div class='tiny muted'>" + top + "</div>";
    (ps.voice_lines || []).forEach(function (one) {
      html += "<div class='l'><button type='button' class='sg-play tiny' data-start='" + one.start + "' data-end='" + one.end + "'>" + UI.icon("play") + " " + escape(one.clock) + "</button>" +
        "<span class='q'>" + escape(one.quote) + "</span>" +
        "<span class='acts'><span class='pill small acc' title='Given to the Call system by its voice'>by voice</span><button type='button' class='quiet tiny sg-sys-back' data-segment='" + one.segment + "' title='Give this line back to " + escape(one.was) + "'>Not the system</button></span></div>";
    });
    (ps.back_lines || []).forEach(function (one) {
      html += "<div class='l'><button type='button' class='sg-play tiny' data-start='" + one.start + "' data-end='" + one.end + "'>" + UI.icon("play") + " " + escape(one.clock) + "</button>" +
        "<span class='q'>" + escape(one.quote) + "</span>" +
        "<span class='acts'><span class='pill small'>given back to " + escape(one.was) + "</span><button type='button' class='quiet tiny sg-sys-again' data-segment='" + one.segment + "'>The system after all</button></span></div>";
    });
    return html + "</div>";
  }
  function systemHtml(card) {
    return "<div class='sg-h'>" + (el.player ? "<button type='button' class='sg-bigplay sys' id='sg-bigplay' title='Play the samples in a row'>" + UI.icon("play") + "</button>" : "") +
      "<div><div class='sg-q'><span class='sg-dot'></span>The phone system <span class='pill small'>not a person</span></div>" +
      "<div class='tiny muted'>" + plural(card.lines, "line") + ", first at " + escape(card.first_clock) + "</div></div></div>" +
      "<p class='tiny muted'>Its lines never move, never take a name, and stay out of the check and out of the count above; the memo says the call system announced them.</p>" +
      phoneSystemHtml();
  }

  // Step 2: yes or no to each line --------------------------------------------------------

  function counts() {
    var w = walk;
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

  // The clock verdict of a line (v1.151.0), from the segments the page read:
  // on a line whose clock is unsure the play runs on to where the sound is.
  function verdictOf(seg) { return seg && seg.clock && !seg.clock.retimed ? seg.clock : null; }
  function rangeOf(seg) {
    var verdict = verdictOf(seg);
    return verdict ? [verdict.play_from, verdict.play_to] : [Math.max(0, seg.start - 0.2), seg.end + 0.2];
  }
  // The one fact the line box keeps room for, so the answers never move.
  function factOf(seg) {
    var verdict = verdictOf(seg);
    if (doubted(seg.id)) { return UI.icon("warning") + " <b>The app is unsure about this line.</b> Listen closely."; }
    if (verdict) { return UI.icon("warning") + " This line's clock is unsure: heard about " + clock(verdict.about) + ", so the play runs on to there."; }
    return "";
  }

  // The line in hand is played, and a bar runs for as long as it lasts.
  function playLine() {
    var w = walk;
    if (!w || screen !== "lines" || !el.player) { return; }
    var range = rangeOf(segments[w.queue[w.pos]]);
    var bar = el.focus.querySelector(".playbar b");
    if (bar) {
      bar.style.animation = "none";
      void bar.offsetWidth;
      bar.style.animation = "hear-play " + Math.max(0.6, (range[1] - range[0]) / (el.player.playbackRate || 1)).toFixed(2) + "s linear forwards";
    }
    play(range[0], range[1]);
  }

  function walkHtml(card) {
    var w = walk;
    var to = escape(w.to);
    var was = escape(w.name);
    var c = counts();
    var cancel = "<a href='#' data-cancel>Cancel</a>";
    var onward = "<a href='#' data-change>Change who this is</a><a href='#' data-skip>Skip this speaker</a>";
    if (screen === "done") {
      var words, button, can;
      if (w.recheck) {
        var later = w.queue.length - c.yes - c.no;
        can = c.yes + c.no > 0;
        words = "<b>" + (c.yes ? (c.yes === 1 ? "1 line is " : c.yes + " lines are ") + to + "'s." : "You said yes to no line.") + "</b> " +
          (c.no ? plural(c.no, "line is not: it becomes", "lines are not: they become") + " a new speaker, to name next. " : "") +
          (later ? plural(later, "line is", "lines are") + " left for later." + (c.skipped ? " " + c.skipped + " of those you skipped." : "") : "") +
          (can ? "" : " Go back and answer a line, or leave this speaker. Nothing has changed.");
        button = "Save these answers";
      } else {
        can = c.given > 0;
        words = "<b>" + (c.given ? (c.given === 1 ? "1 line is " : c.given + " lines are ") + to + "'s." : "You said yes to no line.") + "</b> " +
          (!c.given ? "Go back and say yes to a line, or Cancel. Nothing has changed."
            : (c.unheard ? c.unheard + " of them you did not hear. " : "") +
              (c.left ? plural(c.left, "line stays", "lines stay") + " " + was + (isLabel(w.name) ? ", to name next." : ".") : "That is every line of " + was + ".") +
              (c.skipped ? " " + c.skipped + " of those you skipped." : ""));
        button = "Give " + plural(c.given, "line") + " to " + to;
      }
      return head(card, to + ": the count") + "<p class='sg-done-words'>" + words + "</p>" +
        (c.skipped && el.player ? "<p class='sg-done-words small'><a href='#' data-hear-skipped>Hear the skipped " + (c.skipped === 1 ? "line" : "lines") + " again</a></p>" : "") +
        "<div class='quiet'><button type='button' class='primary' data-give" + (can ? "" : " disabled") + "><span class='nm'>" + button + "</span> <kbd>Enter</kbd></button>" +
        (w.trail.length ? "<a href='#' data-walk-back>Go back</a>" : "") + (w.recheck ? onward : cancel) + "</div>";
    }
    var index = w.queue[w.pos];
    var seg = segments[index];
    var answer = w.answers[index];
    var unsure = doubted(seg.id);
    return receiptHtml() + "<div class='sg-q'>Is this " + to + "?</div>" +
      "<div class='hear-now" + (unsure ? " unsure" : "") + "'><div class='top'><span class='mono'>" + clock(seg.start) + "</span>" +
      "<span class='grow'>line " + (w.pos + 1) + " of " + w.queue.length + (answer === undefined ? "" : answer === "skip" ? " · you skipped it" : " · you said " + (answer ? "yes" : "no")) + "</span>" +
      (el.player ? "<button type='button' class='ghost' data-again title='Play this line again'>" + UI.icon("play") + " Hear again <kbd>Space</kbd></button>" : "") + "</div>" +
      "<div class='slot'>" + factOf(seg) + "</div>" +
      (w.files ? "<div class='slot files'>" + filesFact(w, index) + "</div>" : "") +
      "<p class='said'>“" + escape(seg.text || "") + "”</p><div class='playbar'><b></b></div></div>" +
      "<div class='hear-answers'>" +
      "<button type='button' class='primary' data-answer='yes'><kbd>Y</kbd><span class='nm'>Yes, " + to + "</span></button>" +
      "<button type='button' data-answer='no'><kbd>N</kbd><span class='nm'>No, someone else</span></button>" +
      "<button type='button' class='skip' data-answer='skip' title='You cannot tell who this is: the line stays as it is, and you can hear it again at the end'><kbd>S</kbd><span class='nm'>Not sure, skip</span></button></div>" +
      "<div class='hear-progress'><span>" + c.yes + " yes · " + c.no + " no · " + (c.skipped ? c.skipped + " skipped · " : "") + c.toHear + " to hear</span>" +
      (w.trail.length ? "<a href='#' data-walk-back>Back one line</a>" : "") + "</div>" +
      "<div class='hear-foot'>" + (w.again ? "" : "<a href='#' data-rest>The rest are all " + to + "'s</a>") +
      "<a href='#' data-stop>Stop here</a>" + (w.recheck ? onward : cancel) + "</div>";
  }

  // The end -------------------------------------------------------------------------------

  function endHtml() {
    var list = people();
    var named = list.filter(function (one) { return one.named; }).length;
    var all = 0, done = 0;
    list.forEach(function (one) { all += linesOf(one.name).length; done += checkedOf(one.name); });
    var left = list.filter(toDo);
    var loose = unplaced();
    var waiting = pendingRows().length;
    return receiptHtml() + "<div class='sg-q'>" + (left.length ? "That is all for now"
      : loose ? "Every speaker is named or set aside" : "Every speaker is named and every line is checked") + "</div>" +
      "<div class='sg-summary'>" +
      "<div class='sg-stat'><div class='n'>" + named + " of " + list.length + "</div><div class='w'>speakers named</div></div>" +
      "<div class='sg-stat'><div class='n'>" + done + " of " + all + "</div><div class='w'>lines checked by a person</div></div>" +
      (loose ? "<div class='sg-stat'><div class='n'>" + loose + "</div><div class='w'>" + (loose === 1 ? "line" : "lines") + " nobody could place</div></div>" : "") + "</div>" +
      (loose ? "<p class='gentle'>" + UI.icon("info") + "<span>A line nobody could place keeps the app's label in the transcript and in exports. Press its speaker on the left to name it later.</span></p>" : "") +
      (left.length ? "<div class='sg-left'><div class='sg-label'>Left to look at</div>" + left.map(function (one) {
        var n = linesOf(one.name).length;
        return "<a href='#' data-go='" + escape(one.name) + "'>" + escape(one.name) + ": " +
          (one.named ? (n - checkedOf(one.name)) + " of " + n + " lines not checked" : plural(n, "line") + ", no name yet") + "</a>";
      }).join("") + "</div>" : "") +
      (waiting ? "<p class='gentle'>" + UI.icon("info") + "<span>The speaker check still has " + plural(waiting, "proposal") + " waiting. They are on the classic page, under Tools.</span></p>" : "") +
      "<div class='quiet'><button type='button' class='primary' data-finish>Finish</button></div>";
  }

  function drawFocus() {
    var card = cardOf(at);
    el.focus.innerHTML = screen === "end" || !card ? endHtml()
      : screen === "system" ? systemHtml(card)
      : screen === "who" ? whoHtml(card) : walkHtml(card);
  }

  // The transcript, on the right ----------------------------------------------------------

  // Every line, drawn once after each read; the marks are set as the answers come.
  function drawTranscript() {
    var rows = segments.map(function (seg, index) {
      // A line whose clock is unsure (v1.151.0) carries a dotted rule and
      // the clock the audio suggests; one the re-read placed again says so.
      var mark = seg.clock ? (seg.clock.retimed ? " retimed" : " unsure") : "";
      var about = seg.clock && seg.clock.head ? (seg.clock.retimed ? " <span class='sg-about ok'>was " + clock(seg.clock.was) + "</span>" : " <span class='sg-about'>→ ~" + clock(seg.clock.about) + "</span>") : "";
      var range = rangeOf(seg);
      return "<div class='sg-ctx-line wide" + mark + "' data-index='" + index + "' data-start='" + range[0] + "' data-end='" + range[1] + "'><span class='t'>" + clock(seg.start) + about + "</span><span class='s' style='--speaker: " + escape(colourOf(seg.speaker)) + "' title='" + escape(seg.speaker) + "'>" + escape(seg.speaker) + "</span><span class='x'>" + escape(seg.text) + "</span><span class='ck'>" + (seg.checked ? UI.icon("done") : "") + "</span></div>";
    }).join("");
    el.context.innerHTML = "<div class='sg-label'><span>The transcript</span><span class='legend'>" + UI.icon("done") + " checked by a person</span></div>" + rows;
  }
  function markTranscript() {
    var w = walking() ? walk : null;
    var lit = screen === "end" ? "" : at;
    var first = null, now = null;
    Array.prototype.forEach.call(el.context.querySelectorAll(".sg-ctx-line"), function (row) {
      var index = parseInt(row.dataset.index, 10);
      var seg = segments[index];
      var mine = !!seg && seg.speaker === lit;
      row.classList.toggle("lit", mine);
      row.classList.toggle("yes", !!w && w.answers[index] === true);
      row.classList.toggle("no", !!w && w.answers[index] === false);
      row.classList.toggle("skip", !!w && w.answers[index] === "skip");
      var here = !!w && screen === "lines" && index === w.queue[w.pos];
      row.classList.toggle("now", here);
      if (here) { now = row; }
      if (mine && !first) { first = row; }
    });
    var target = now || (screen === "who" || screen === "system" ? first : null);
    if (target) {
      var box = el.context.getBoundingClientRect();
      var line = target.getBoundingClientRect();
      if (line.top < box.top + 30) { el.context.scrollTop -= box.top + 70 - line.top; }
      else if (line.bottom > box.bottom - 10) { el.context.scrollTop += line.bottom - box.bottom + 70; }
    }
  }

  // The three columns take the height the window has left, so the player stays in view.
  function fit() {
    if (!el.desk || !el.foot) { return; }
    if (window.innerWidth <= 1100) { el.desk.style.height = ""; return; }
    var room = window.innerHeight - el.desk.getBoundingClientRect().top - window.scrollY - el.foot.offsetHeight - 22;
    el.desk.style.height = Math.max(380, Math.round(room)) + "px";
  }
  window.addEventListener("resize", function () { fit(); markTranscript(); });

  function draw(playNow) {
    drawGuide(); fit(); drawCast(); drawFocus(); markTranscript();
    if (el.fold) { el.fold.textContent = root.classList.contains("pic-folded") ? "Show the picture" : "Hide the picture"; }
    if (playNow) { playLine(); }
  }

  // Arriving and going on -----------------------------------------------------------------

  // Arriving at a Speaker. One with a name and lines nobody has checked goes
  // straight to yes or no on those lines; one with no name is asked who it is.
  function arrive(name, keepWords, quiet) {
    var card = cardOf(name);
    if (!card) { end(keepWords); return; }
    pause();
    at = name; change = false; walk = null;
    if (!keepWords) { receipt = ""; canUndo = false; }
    if (card.system) { screen = "system"; draw(); return; }
    var mine = linesOf(name);
    if (card.named && checkedOf(name) < mine.length) {
      startWalk(name, card.role, { recheck: true, keepWords: true, quiet: quiet });
      return;
    }
    screen = "who";
    if (mine.length) { show(segments[mine[0]].start); }
    draw();
  }
  function go(name) { delete skipped[name]; arrive(name); }
  function end(keepWords) {
    pause();
    walk = null; change = false; screen = "end";
    if (!keepWords) { receipt = ""; canUndo = false; }
    draw();
  }
  function onward(from, was) {
    var next = nextAfter(from, was);
    if (next) { arrive(next, true); } else { end(true); }
  }

  function startWalk(to, role, more) {
    more = more || {};
    var mine = linesOf(at);
    var queue = more.recheck && !more.all ? mine.filter(function (index) { return !segments[index].checked; }) : mine;
    if (!queue.length) { return; }
    walk = { name: at, to: to, role: role || "", queue: queue, pos: 0, answers: {}, unheard: {}, trail: [],
      recheck: !!more.recheck, again: null, againAt: 0, sending: false, files: null };
    askFacts(walk);
    if (!more.keepWords) { receipt = ""; canUndo = false; }
    change = false;
    screen = "lines";
    draw(!more.quiet);
  }
  function cancelWalk() {
    pause();
    walk = null; screen = "who";
    draw();
  }

  // Each answer can be taken back, newest first.
  function walkKeep() {
    var w = walk;
    w.trail.push(JSON.stringify({ pos: w.pos, answers: w.answers, unheard: w.unheard, screen: screen, again: w.again || null, againAt: w.againAt || 0 }));
  }
  function walkBack() {
    var w = walk;
    var was = w && w.trail.pop();
    if (!was) { return; }
    was = JSON.parse(was);
    ["pos", "answers", "unheard", "again", "againAt"].forEach(function (part) { w[part] = was[part]; });
    screen = was.screen;
    draw(screen === "lines");
  }
  // The next line with no answer after this one, then any before it; with
  // none left, the count and the one button.
  function walkOn() {
    var w = walk;
    if (w.again) {
      // The second hearing: the skipped lines in turn and no others.
      w.againAt += 1;
      if (w.againAt < w.again.length) { w.pos = w.again[w.againAt]; }
      else { w.again = null; screen = "done"; pause(); }
      return;
    }
    var next = -1;
    for (var i = w.pos + 1; i < w.queue.length && next === -1; i += 1) { if (w.answers[w.queue[i]] === undefined) { next = i; } }
    for (var j = 0; j < w.pos && next === -1; j += 1) { if (w.answers[w.queue[j]] === undefined) { next = j; } }
    if (next === -1) { screen = "done"; pause(); } else { w.pos = next; }
  }
  // yes is true, false, or "skip" for a line the person cannot tell.
  function walkAnswer(yes) {
    var w = walk;
    if (!w || screen !== "lines" || w.sending) { return; }
    walkKeep();
    var index = w.queue[w.pos];
    w.answers[index] = yes;
    delete w.unheard[index];
    walkOn();
    draw(screen === "lines");
  }
  // "The rest are all": every line not yet answered takes the name unheard,
  // and the page says how many afterwards.
  function walkRest() {
    var w = walk;
    if (!w || screen !== "lines") { return; }
    walkKeep();
    w.queue.forEach(function (index) {
      if (w.answers[index] === undefined) { w.answers[index] = true; w.unheard[index] = true; }
    });
    screen = "done";
    pause();
    draw();
  }
  // "Hear the skipped lines again" (v1.285.0), from the count: a voice is
  // easier to place once more of it has been heard.
  function walkAgain() {
    var w = walk;
    if (!w || screen !== "done") { return; }
    var again = [];
    w.queue.forEach(function (index, place) { if (w.answers[index] === "skip") { again.push(place); } });
    if (!again.length) { return; }
    walkKeep();
    w.again = again;
    w.againAt = 0;
    w.pos = again[0];
    screen = "lines";
    draw(true);
  }
  function walkStop() {
    var w = walk;
    if (!w || screen !== "lines") { return; }
    walkKeep();
    w.again = null;
    screen = "done";
    pause();
    draw();
  }

  // The one button: the answers go to the app in one change.
  function walkGive() {
    var w = walk;
    if (!w || w.sending || screen !== "done") { return; }
    var body = { from: w.name, to: w.to, role: w.role, yes: [], no: [], unheard: [], skipped: [] };
    w.queue.forEach(function (index) {
      var id = segments[index].id;
      if (w.unheard[index]) { body.unheard.push(id); }
      else if (w.answers[index] === true) { body.yes.push(id); }
      else if (w.answers[index] === false) { body.no.push(id); }
      else if (w.answers[index] === "skip") { body.skipped.push(id); }
    });
    var given = body.yes.length + body.unheard.length;
    if (w.recheck ? !(body.yes.length + body.no.length) : !given) { return; }
    var joined = !w.recheck && !!cardOf(w.to);
    var was = placeOf(w.name);
    w.sending = true;
    busy = true;
    send("/recording/" + V.recording + "/speaker/by-line", body).then(function (a) {
      busy = false;
      if (!a.ok) { w.sending = false; problem(a.said, "The app did not answer. Try again."); return; }
      var to = escape(w.to);
      if (w.recheck) {
        receipt = (body.yes.length ? (body.yes.length === 1 ? "1 line of " : body.yes.length + " lines of ") + to + " " + (body.yes.length === 1 ? "is" : "are") + " checked." : "") +
          (a.said.apart ? " " + plural(body.no.length, "line is", "lines are") + " now " + escape(a.said.apart) + ", to name next." : "");
      } else {
        var stay = w.queue.length - given;
        receipt = (given === 1 ? "1 line is" : given + " lines are") + " now " + to + "'s" +
          (joined ? ", joined with the " + to + " already here." : ".") +
          (stay ? " " + plural(stay, "line stays", "lines stay") + " " + escape(w.name) + "." : "") +
          (body.unheard.length ? " You did not hear " + body.unheard.length + " of them: " + (body.unheard.length === 1 ? "it is" : "they are") + " not counted as checked." : "");
      }
      canUndo = true;
      lastFrom = w.name;
      delete skipped[w.name];
      load().then(function (ok) { if (ok) { walk = null; onward(w.name, was); } });
    });
  }

  // The acts -------------------------------------------------------------------------------

  function takeBack() {
    if (busy) { return; }
    busy = true;
    send("/recording/" + V.recording + "/speakers/undo").then(function (a) {
      busy = false;
      if (!a.ok) { problem(a.said, "Nothing to undo."); return; }
      receipt = "Taken back."; canUndo = false;
      var was = placeOf(at);
      load().then(function (ok) {
        if (!ok) { return; }
        walk = null;
        // Back to the Speaker the change was made to: the server says who.
        var told = (a.said && a.said.back_to) || lastFrom;
        var back = told && cardOf(told) ? told : at;
        lastFrom = "";
        if (cardOf(back)) { arrive(back, true); } else { onward(at, was); }
      });
    });
  }

  function cantTellNow() {
    var card = cardOf(at);
    if (!card || busy) { return; }
    busy = true;
    send("/recording/" + V.recording + "/speaker/cant-tell", { speaker: at }).then(function (a) {
      busy = false;
      if (!a.ok) { problem(a.said); return; }
      receipt = escape(at) + " keeps its label: you said you can’t tell who it is.";
      canUndo = true;
      lastFrom = at;
      load().then(function (ok) { if (ok) { onward(at); } });
    });
  }

  // Someone new, typed: a person already here by that name is that person.
  function chooseTyped() {
    var box = document.getElementById("sg-new-name");
    var role = document.getElementById("sg-new-role");
    var typed = box ? box.value.replace(/\s+/g, " ").trim() : "";
    if (!typed) { if (box) { box.focus(); } UI.toast("Type a name first.", { icon: "info" }); return; }
    if (isLabel(typed) || cards.some(function (one) { return one.system && lower(one.name) === lower(typed); })) {
      UI.toast("That is one of the app's own labels. Type the person's name.", { icon: "info" });
      return;
    }
    if (lower(typed) === lower(at)) { UI.toast("That is the name this speaker has now.", { icon: "info" }); return; }
    var same = cards.filter(function (one) { return lower(one.name) === lower(typed); })[0] ||
      (offer.people || []).filter(function (one) { return lower(one.name) === lower(typed); })[0];
    startWalk(same ? same.name : typed, same ? (same.role || "") : (role ? role.value : ""));
  }

  el.focus.addEventListener("click", function (event) {
    var target = event.target;
    var card = cardOf(at);
    var link = target.closest("a[href='#']");
    if (link) { event.preventDefault(); }
    if (target.closest("[data-undo]")) { takeBack(); return; }
    var answer = target.closest("[data-answer]");
    if (answer) { walkAnswer(answer.dataset.answer === "skip" ? "skip" : answer.dataset.answer === "yes"); return; }
    if (target.closest("[data-again]")) { playLine(); return; }
    if (target.closest("[data-give]")) { walkGive(); return; }
    if (target.closest("[data-walk-back]")) { walkBack(); return; }
    if (target.closest("[data-hear-skipped]")) { walkAgain(); return; }
    if (target.closest("[data-rest]")) { walkRest(); return; }
    if (target.closest("[data-stop]")) { walkStop(); return; }
    if (target.closest("[data-cancel]")) { cancelWalk(); return; }
    if (target.closest("[data-skip]")) {
      if (inHand()) { UI.toast("Your answers for this speaker are not saved yet. Save them first, or take them back.", { icon: "info" }); return; }
      passOver();
      return;
    }
    if (target.closest("[data-cant]")) { cantTellNow(); return; }
    if (target.closest("[data-change]")) { pause(); walk = null; screen = "who"; change = true; draw(); return; }
    if (target.closest("[data-change-off]")) { arrive(at); return; }
    if (target.closest("[data-finish]")) { leave(); return; }
    var again = target.closest("[data-check]");
    if (again && card) { startWalk(card.name, card.role, { recheck: true, all: again.dataset.check === "all" }); return; }
    var left = target.closest("[data-go]");
    if (left) { go(left.dataset.go); return; }
    if (target.closest("[data-new]")) { chooseTyped(); return; }
    var playButton = target.closest(".sg-play");
    if (playButton) { play(parseFloat(playButton.dataset.start), parseFloat(playButton.dataset.end)); return; }
    if (target.closest("#sg-bigplay") && card) { playSamples(card); return; }
    var candidate = target.closest(".sg-candidate");
    if (candidate && !busy) { startWalk(candidate.dataset.name, candidate.dataset.role); return; }
    if (target.closest(".sg-bookcheck") && card && !busy) {
      busy = true;
      UI.toast("Comparing with the unit's voices…", { icon: "info" });
      send("/recording/" + V.recording + "/book-check", { speaker: card.name }).then(function (a) {
        busy = false;
        if (!a.ok) { problem(a.said); return; }
        load().then(function (ok) { if (ok) { draw(); } });
      });
      return;
    }
    var sysLine = target.closest(".sg-sys-back, .sg-sys-again");
    if (sysLine && !busy) {
      // The phone system's voice (v1.159.0): the way back, and back again.
      busy = true;
      var verdict = sysLine.classList.contains("sg-sys-back") ? "back" : "again";
      send("/recording/" + V.recording + "/speakers/system-line/" + verdict, { segment: parseInt(sysLine.dataset.segment, 10) }).then(function (a) {
        busy = false;
        if (!a.ok) { problem(a.said); return; }
        UI.toast(verdict === "back" ? "The line is given back; its voice will not give it again." : "The line is the Call system's again.", { icon: "done" });
        load().then(function (ok) { if (ok) { if (cardOf(at)) { draw(); } else { onward(at); } } });
      });
    }
  });

  // Next speaker, and Skip this speaker: leave this one for now.
  function passOver() {
    if (screen === "end" || inHand() || busy) { return; }
    pause();
    walk = null;
    if (screen !== "system") { skipped[at] = true; }
    receipt = ""; canUndo = false;
    onward(at);
  }
  el.next.addEventListener("click", passOver);
  el.back.addEventListener("click", function () {
    if (walking() && walk.trail.length) { walkBack(); return; }
    if (walking() && !walk.recheck) { cancelWalk(); return; }
    if (change) { change = false; draw(); return; }
    var list = people();
    var from = screen === "end" || screen === "system" ? list.length : placeOf(at);
    if (from > 0) { go(list[from - 1].name); }
  });
  el.undo.addEventListener("click", takeBack);

  el.cast.addEventListener("click", function (event) {
    var sample = event.target.closest("[data-sample]");
    if (sample) {
      var card = cardOf(sample.dataset.sample);
      var one = card && (card.samples || [])[0];
      if (one) { play(Math.max(0, one.start - 0.5), one.end + 0.5); }
      return;
    }
    var row = event.target.closest("[data-go]");
    if (!row) { return; }
    if (inHand()) { if (row.dataset.go !== at) { UI.toast("Finish or cancel the speaker in hand first.", { icon: "info" }); } return; }
    if (!walking() || row.dataset.go !== at) { go(row.dataset.go); }
  });
  el.cast.addEventListener("keydown", function (event) {
    if ((event.key === "Enter" || event.key === " ") && event.target.matches("[data-go]")) { event.preventDefault(); event.stopPropagation(); event.target.click(); }
  });

  // A press on a line of the transcript plays it; while the lines are being
  // answered, one of the Speaker's own lines becomes the line in hand.
  el.context.addEventListener("click", function (event) {
    var line = event.target.closest(".sg-ctx-line");
    if (!line) { return; }
    var index = parseInt(line.dataset.index, 10);
    var place = walk && screen === "lines" ? walk.queue.indexOf(index) : -1;
    if (place !== -1) {
      if (place !== walk.pos) { walkKeep(); walk.pos = place; }
      draw(true);
      return;
    }
    play(parseFloat(line.dataset.start), parseFloat(line.dataset.end));
  });

  if (el.fold) {
    if (recall("picture") === "folded") { root.classList.add("pic-folded"); }
    el.fold.addEventListener("click", function (event) {
      event.preventDefault();
      remember("picture", root.classList.toggle("pic-folded") ? "folded" : "shown");
      draw();
    });
  }
  if (el.windowButton) {
    el.windowButton.addEventListener("click", function () {
      window.open(el.windowButton.dataset.href + "?t=" + Math.floor(el.player ? el.player.currentTime : 0), "transcribe-" + V.recording + "-speakers", "popup,width=1100,height=800");
    });
  }
  if (el.closeWindow) { el.closeWindow.addEventListener("click", function () { window.close(); }); }

  // In a window (v1.154.0): the recording's page and this one keep in step
  // through the browser's channel, as the classic page did. The page hears
  // when the window opens and closes and follows its player; the window
  // follows the page's player while its own is paused.
  var channel = (V.inWindow && "BroadcastChannel" in window) ? new BroadcastChannel("transcribe-" + V.recording) : null;
  function tell(message) { if (channel) { channel.postMessage(message); } }
  if (channel) {
    var lastTold = -1;
    if (el.player) {
      el.player.addEventListener("timeupdate", function () {
        var tick = Math.floor(el.player.currentTime * 4);
        if (tick === lastTold) { return; }
        lastTold = tick;
        tell({ kind: "window-time", at: el.player.currentTime, playing: !el.player.paused });
      });
    }
    channel.onmessage = function (event) {
      var told = event.data || {};
      if (told.kind === "time") {
        if (el.player) {
          if (told.playing && !el.player.paused) { el.player.pause(); }
          if (el.player.paused && Math.abs(el.player.currentTime - (told.at || 0)) > 1) { el.player.currentTime = told.at || 0; }
        }
        if (el.winState) { el.winState.textContent = told.playing ? "The recording's page is playing, " + clock(told.at || 0) : ""; }
      } else if (told.kind === "page-closed") {
        if (el.winState) { el.winState.textContent = "The recording's page has closed."; }
      }
    };
    tell({ kind: "window-open", panel: "speakers" });
    window.addEventListener("beforeunload", function () { tell({ kind: "window-closed", panel: "speakers" }); });
  }

  // The keys. While the lines are being answered a plain key belongs to the
  // answers: Y, N and S, Space to hear the line again, Enter for the one
  // button, the left arrow or Backspace to take an answer back.
  document.addEventListener("keydown", function (event) {
    var typing = /^(INPUT|TEXTAREA|SELECT)$/.test(event.target.tagName);
    if (typing) {
      if (event.key === "Enter" && event.target.id === "sg-new-name") { event.preventDefault(); chooseTyped(); }
      return;
    }
    if (event.ctrlKey || event.metaKey || event.altKey || document.querySelector(".picker")) { return; }
    var key = event.key.length === 1 ? event.key.toLowerCase() : event.key;
    if (screen === "lines") {
      if (key === "y") { event.preventDefault(); walkAnswer(true); }
      else if (key === "n") { event.preventDefault(); walkAnswer(false); }
      else if (key === "s") { event.preventDefault(); walkAnswer("skip"); }
      else if (key === " ") { event.preventDefault(); playLine(); }
      else if (key === "ArrowLeft" || key === "Backspace") { event.preventDefault(); walkBack(); }
      else if (key === "Escape" && !walk.recheck) { event.preventDefault(); cancelWalk(); }
      return;
    }
    if (screen === "done") {
      if (key === "Enter") { event.preventDefault(); walkGive(); }
      else if (key === "ArrowLeft" || key === "Backspace") { event.preventDefault(); walkBack(); }
      else if (key === "Escape" && !walk.recheck) { event.preventDefault(); cancelWalk(); }
      return;
    }
    if (event.target.closest && event.target.closest("button, a, summary, [role='button']")) { return; }
    if (key === " ") { event.preventDefault(); toggle(); return; }
    if (key === "ArrowRight" && !el.next.disabled) { el.next.click(); return; }
    if (key === "ArrowLeft" && !el.back.disabled) { el.back.click(); }
  });

  // The start: the Speaker another page asked for, or the first with something left.
  load().then(function (ok) {
    if (!ok) { return; }
    var pick = new URLSearchParams(window.location.search).get("pick");
    if (pick && cardOf(pick)) { go(pick); return; }
    var first = people().filter(toDo)[0];
    // No line is played as the page opens: the first press starts the sound.
    if (first) { arrive(first.name, false, true); } else { end(); }
  });
})();

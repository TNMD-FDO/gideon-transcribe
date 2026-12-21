// The Incident page (Phase 6 chapters 1 and 2): the cameras of one event in
// step, and its Chronology.
//
// One clock runs the page: the moment on the Incident clock, in seconds from
// the Incident's zero. While playing it advances by the wall clock at the
// chosen speed, and every camera on the Wall is kept at (moment minus its
// start): a camera that has not started waits, one that has ended stops,
// and one that drifts is nudged by its rate or seeked outright. The camera
// with the sound is the one that is heard; the rest are muted. An Event is
// made at the moment being watched, from a line under a tile, or from a
// citation's address, and drawn on the Events lane and the Chronology tab.
// Nothing here is stored except through the act endpoint, and every answer
// redraws the page from the state it carries.
//
// Phase 13 chapter 10 (v1.255.0): the strip is scrubbed by a drag of its
// line, its clock row or any lane, with the time riding on the line; Left
// and Right step a second, with Shift five, and comma and full stop a frame;
// and Sync on a camera opens Sync by hand, the camera beside another with a
// few seconds going round, their sound drawn one above the other, Earlier
// and Later tried before they are kept.

(function () {
  "use strict";

  var C = window.INCIDENT;
  var stateNode = document.getElementById("incident-state");
  if (!C || !stateNode) { return; }
  var S = JSON.parse(stateNode.textContent);
  var eventWordsNode = document.getElementById("event-words");
  var eventWords = eventWordsNode ? JSON.parse(eventWordsNode.textContent) : "";

  var wallBox = document.getElementById("wall");
  var lanesBox = document.getElementById("lanes");
  var ticksBox = document.getElementById("ticks");
  var band = document.getElementById("clip-band");   // the dragged span on the ruler (Phase 6 chapter 5)
  var strip = document.getElementById("strip");
  var clockBig = document.getElementById("inc-clock");
  var dateBox = document.getElementById("inc-date");
  var facts = document.getElementById("inc-facts");
  var clockSmall = document.getElementById("clock");
  var playButton = document.getElementById("play");
  var speedBox = document.getElementById("speed");
  var soundSaid = document.getElementById("sound-said");
  var filmBox = document.getElementById("film");
  var deskBox = document.querySelector(".inc-desk");
  var workBox = document.querySelector(".inc-work");
  var followBox = document.getElementById("follow");
  var trouble = document.getElementById("player-trouble");
  var eventBox = document.getElementById("event-box");
  var clipBox = document.getElementById("clip-box");      // Clip this event (Phase 7 chapter 1)
  // The desk, kept (Phase 8 chapter 5): the said band, the Clip button, the
  // clip track, the strip's guide and the handle.
  var saidBand = document.getElementById("said-band");
  var saidLines = document.getElementById("said-lines");
  var saidTitle = document.getElementById("said-title");
  var saidOpen = document.getElementById("said-open");
  var clipMark = document.getElementById("clip-mark");
  var clipMarkSaid = document.getElementById("clip-mark-said");
  var clipTrack = document.getElementById("clip-track");
  var clipTrackWords = document.getElementById("clip-track-words");
  var clipTag = document.getElementById("clip-tag");
  var stripGuide = document.getElementById("strip-guide");
  var workGrip = document.getElementById("work-grip");
  var marking = null;          // a clip being marked: { from, way }
  var saidKey = "";           // what the said band last drew, so it redraws only on a change
  // The layers (Phase 8 chapter 1): one job opened over the tab in the work
  // panel; the wall and the strip never move. A stack, because a clip can
  // open from an event; Back pops one and returns exactly.
  var LAYERS = ["event", "clip", "sync", "proposals", "find"];
  var layerStack = [];
  var layerReturn = null;

  // The clock ------------------------------------------------------------------------

  var moment = C.at || 0;      // seconds on the Incident clock
  var playing = false;
  var speed = 1;
  var anchorMoment = 0;
  var anchorNow = 0;
  var soundCamera = null;      // the camera id with the sound
  var players = {};            // camera id -> { cam, video, tile }
  var lines = {};              // camera id -> { segments, moments }
  var zoom = 0;                // seconds shown; 0 is all
  var panFrom = null;          // a zoomed window's left edge once the person has moved it; null follows the playhead
  var dragging = null;         // the bar of the camera Sync by hand is open on, being dragged
  var pollTimer = null;
  // Scrubbing and Sync by hand (Phase 13 chapter 10, v1.255.0).
  var scrub = null;            // a hand on the strip: { wasPlaying, rested, timer, slide, way, startX, x, moved, swap }
  var scrubbedAt = 0;          // when a hand last let go of the strip, so the press that follows is not taken twice
  var byHand = null;           // Sync by hand open on a camera: { id, against, from, shift, len, centre, ears, ... }
  var holding = null;          // the moment the clock waits at while two pictures find their place
  var heldSince = 0;
  var panned = false;          // the person moved a zoomed window away themselves
  var shapes = {};             // camera id -> the stretch of its sound last fetched, for drawing
  var shapeAsked = {};         // camera id -> the stretch being fetched
  var shapeDrag = null;        // the lower sound picture being dragged
  var ears = null;             // the browser's sound graph, once a camera has been sent to one ear
  var handPlayWords = "";
  var FRAME = 1 / 30;          // one frame: a thirtieth of a second, since the app keeps no camera's own rate
  var handBox = document.getElementById("hand-box");
  var handTimer = null;
  var earsWanted = false;      // one camera in each ear, for this visit to the page
  var currentEventId = null;
  var draggedTile = null;
  // The line-up under each picture and the tray (Phase 13 chapter 15, v1.310.0).
  var tries = {};              // a move tried under a picture and not kept: camera id -> { from, shift, keeping, fresh }
  var lineStep = 1;            // what Earlier and Later move by: a tenth of a second, 1 second or 5
  var RULER = 14;              // pixels to a second on the ruler under a picture
  var trayOpen = false;
  var heldCard = null;         // a card of the tray being dragged: its recording's id
  var layout = "focus";        // focus, side, grid2, grid3, grid4 (chapter 4)
  var focusCamera = null;      // the large camera in the Focus layout
  var soundPinned = false;     // the sound stays put rather than following the focus
  var LAYOUTS = ["focus", "side", "grid2", "grid3", "grid4"];
  // The tile's short pill (chapter 4); the full words are its hover title.
  var SHORT_PILL = { clock: "Clock", clock_unchecked: "Clock?", sound: "Sound", file: "File", hand: "Hand", path: "Path file", guess: "Guess" };
  function shortPill(cam) { return SHORT_PILL[cam.placed] || cam.placed_words || ""; }
  // The surety word beside the placed pill (v1.183.0): how surely the
  // camera sits where it does, with why on hover.
  function suretyPill(cam) {
    var s = cam.surety;
    if (!s || !s.word || cam.starts_at === null) { return ""; }
    return "<span class='pill " + escape(s.tone || "") + " small surety' title='" + quoted(s.why || "") + "'>" + escape(s.word) + "</span>";
  }

  function now() {
    if (!playing) { return moment; }
    if (holding !== null) { return holding; }
    return anchorMoment + ((performance.now() - anchorNow) / 1000) * speed;
  }

  function span() {
    var low = S.incident.span_low, high = S.incident.span_high;
    if (low === null || low === undefined) { return [0, 60]; }
    if (high - low < 1) { high = low + 1; }
    return [low, high];
  }

  function hms(seconds) {
    seconds = Math.round(seconds);
    seconds = ((seconds % 86400) + 86400) % 86400;
    var h = Math.floor(seconds / 3600), m = Math.floor((seconds % 3600) / 60), s = seconds % 60;
    return (h < 10 ? "0" : "") + h + ":" + (m < 10 ? "0" : "") + m + ":" + (s < 10 ? "0" : "") + s;
  }

  function elapsed(seconds) {
    seconds = Math.max(0, Math.round(seconds));
    var h = Math.floor(seconds / 3600), m = Math.floor((seconds % 3600) / 60), s = seconds % 60;
    return (h ? h + ":" + (m < 10 ? "0" : "") : "") + m + ":" + (s < 10 ? "0" : "") + s;
  }

  function timeOfDay(at) {
    return S.incident.has_clock ? hms(S.incident.clock_zero + at) : elapsed(at);
  }

  // To the tenth of a second (v1.255.0): on the line being dragged, on a
  // paused clock, and wherever a camera's place is said while it is moved.
  function timeFine(at) {
    var tenths = Math.floor(at * 10 + 1e-6);
    var whole = Math.floor(tenths / 10);
    return (S.incident.has_clock ? hms(S.incident.clock_zero + whole) : elapsed(whole)) + "." + (tenths - whole * 10);
  }

  // A typed time back to seconds on the Incident clock: hh:mm:ss of the day
  // when the Incident has a clock, else m:ss from the first camera.
  function parseWhen(text) {
    var parts = String(text || "").trim().split(":");
    if (!parts.length || parts.some(function (one) { return one === "" || isNaN(parseInt(one, 10)); })) { return null; }
    var seconds = parts.map(function (one) { return parseInt(one, 10); }).reduce(function (sum, one) { return sum * 60 + one; }, 0);
    if (!S.incident.has_clock) { return seconds; }
    var at = seconds - S.incident.clock_zero;
    while (at < -43200) { at += 86400; }
    while (at > 43200) { at -= 86400; }
    return at;
  }

  function escape(text) {
    return String(text === undefined || text === null ? "" : text)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;").replace(/'/g, "&#39;");
  }

  function quoted(text) { return escape(text).replace(/'/g, "&#39;"); }

  function cookie(name) {
    var found = document.cookie.match("(^|;)\\s*" + name + "\\s*=\\s*([^;]+)");
    return found ? found.pop() : "";
  }

  function post(fields) {
    var body = new URLSearchParams();
    Object.keys(fields).forEach(function (key) {
      if (Array.isArray(fields[key])) { fields[key].forEach(function (one) { body.append(key, one); }); }
      else { body.append(key, fields[key]); }
    });
    return fetch(C.act, { method: "POST", headers: { "X-CSRFToken": cookie("csrftoken") }, body: body })
      .then(function (answer) { return answer.json().then(function (said) { return { ok: answer.ok, said: said }; }); })
      .catch(function () {
        // The app did not answer, or answered with a page (v1.132.0): the
        // page says so and the head is redrawn, so no button stays grey.
        window.UI.toast("The app did not answer. Try again.", { problem: true });
        if (S) { drawProposals(); }
        return { ok: false, said: {} };
      })
      .then(function (got) {
        if (!got.ok) {
          window.UI.toast(got.said.error || "That did not work.", { problem: true });
          return got;
        }
        if (got.said.redirect) { tries = {}; window.location = got.said.redirect; return got; }
        if (got.said.said) { window.UI.toast(got.said.said); }
        if (got.said.state) { take(got.said.state); }
        return got;
      });
  }

  function cameraById(id) {
    for (var i = 0; i < S.cameras.length; i += 1) { if (S.cameras[i].id === id) { return S.cameras[i]; } }
    return null;
  }

  function eventById(id) {
    for (var i = 0; i < S.events.length; i += 1) { if (S.events[i].id === id) { return S.events[i]; } }
    return null;
  }

  function placedCameras() { return S.cameras.filter(function (one) { return one.starts_at !== null && one.placed; }); }
  function wallCameras() {
    var order = S.wall || [];
    return placedCameras().filter(function (one) { return one.on_wall; })
      .sort(function (a, b) { return order.indexOf(a.id) - order.indexOf(b.id); });
  }
  function parkedCameras() { return placedCameras().filter(function (one) { return !one.on_wall; }); }
  // The cameras whose pictures show: the wall's own, or, while Sync by hand
  // is open, the camera that stays and the one being moved, side by side.
  function shownCameras() {
    if (!byHand) { return wallCameras(); }
    return [cameraById(byHand.against), cameraById(byHand.id)].filter(function (one) { return one && one.starts_at !== null && one.placed; });
  }

  // Taking a state: redraw everything but keep the clock where it is.
  // A clock read that landed since the last state (v1.101.1): the page says
  // what was read, since the read runs elsewhere and the row changes by itself.
  var wasReading = {};
  function sayClocksRead(state) {
    (state.cameras || []).forEach(function (cam) {
      if (wasReading[cam.id] && !cam.clock_reading) {
        window.UI.toast(cam.camera_id + ": " + (cam.clock ? "clock read " + cam.clock : "no clock could be read") + (cam.synced ? "; " + cam.placed_words.toLowerCase() : ""), { icon: cam.clock ? "ok" : "warning" });
      }
      wasReading[cam.id] = !!cam.clock_reading;
    });
  }

  function take(state) {
    sayClocksRead(state);
    S = state;
    // Sync by hand (v1.255.0): the state says where the camera is kept; what
    // is being tried stays on top of it. Either camera gone, the box closes.
    if (byHand) {
      var moving = cameraById(byHand.id), stays = cameraById(byHand.against);
      if (!moving || !stays || moving.starts_at === null || stays.starts_at === null) { dropHand(true); }
      else {
        // Placed another way meanwhile (its clock, a typed time): what was
        // being tried goes, since it was a move from the old place.
        if (!byHand.keeping && Math.abs(moving.starts_at - byHand.from) > 0.004) { byHand.shift = 0; }
        byHand.from = moving.starts_at;
        if (!byHand.keeping) { moving.starts_at = Math.round((byHand.from + byHand.shift) * 100) / 100; }
      }
    }
    retakeTries();
    S.events = S.events || [];
    decorateEvents();
    S.proposals = S.proposals || {};
    S.memo = S.memo || {};
    S.clips = S.clips || [];
    drawHead();
    drawWall();
    drawStrip();
    // Not while the About box is being written in (v1.132.0): the tab was
    // rebuilt every three seconds while anything was busy, and the words
    // being typed went with it.
    var aboutBox = document.getElementById("about-box");
    if (!(aboutBox && !aboutBox.hidden)) { drawChronology(); }
    // An open Event card is redrawn from the fresh state (chapter 11).
    if (window.EVENT_CARD) { window.EVENT_CARD.refresh(); }
    drawMemo();
    drawCameras();
    drawDetails();
    if (soundCamera && !cameraById(soundCamera)) { soundCamera = null; soundPinned = false; }
    if (!soundCamera && wallCameras().length) { soundCamera = (layout === "focus" && focusCamera) ? focusCamera : wallCameras()[0].id; }
    drawSoundChoice();
    tick();
    // A clip box left open follows the cameras as they stand now.
    if (clipBox && !clipBox.hidden) { refreshClipBox(); }
    // The assistant at work (chapter 3), or a clip rendering (v1.63.1): the
    // page asks again until it lands, so the row's words change by themselves.
    var rendering = S.events.some(function (one) { return one.clips_rendering; });
    var matching = S.cameras.some(function (cam) { return cam.match && (cam.match.state === "queued" || cam.match.state === "running"); });
    var readingClock = S.cameras.some(function (cam) { return cam.clock_reading; });
    if (layerOf("sync") && !layerOf("sync").hidden) { drawSync(); }
    if (byHand) { drawHandSaid(); }
    drawTray();
    drawProposals();
    if (S.proposals.busy || S.memo.busy || rendering || matching || readingClock) { askLater(); }
  }

  var STILL_PROPOSING = "The assistant is still proposing; accept or dismiss once it has finished";
  var PROPOSE_TITLE = "The assistant reads each synced camera in stretches, proposes the moments that matter and says why; the watch phrases are searched first. With something typed in Look for, it proposes only what bears on that, and the proposals already waiting stay. Nothing joins the chronology until you accept it";
  var LOOK_FOR_TITLE = "Something to look for on this run alone, said or seen: a pill bottle, anything about the gun. The run then proposes only what bears on it";

  function keptEvents() {
    var kept = S.events.filter(function (one) { return !one.proposed; });
    kept.forEach(function (one, index) { one.number = index + 1; });
    return kept;
  }

  // The head ----------------------------------------------------------------------------

  function drawHead() {
    var count = S.incident.count;
    var events = keptEvents().length;
    // A vehicle's streams are one camera and several pictures (v1.205.0).
    var pictures = S.incident.pictures || count;
    facts.textContent = count + " camera" + (count === 1 ? "" : "s") + (pictures !== count ? ", " + pictures + " pictures" : "") + " · " + S.incident.span_words +
      " · " + events + " event" + (events === 1 ? "" : "s");
    dateBox.textContent = S.incident.has_clock ? S.incident.clock_date + (S.incident.clock_checked ? "" : " (clock read once, unchecked)") : "no camera clock; times are from the first camera";
  }

  // The Wall ----------------------------------------------------------------------------

  function tileFor(cam) {
    var tile = document.createElement("div");
    tile.className = "inc-tile";
    tile.dataset.camera = cam.id;
    tile.style.setProperty("--speaker", cam.colour);
    tile.draggable = true;
    tile.innerHTML =
      "<div class='inc-tile-head'><span class='dot'></span><b title='" + quoted(cam.title) + "'>" + escape(cam.camera_id) + "</b>" +
      "<span class='pill " + escape(cam.placed_tone) + " small' title='" + quoted(cam.placed_words) + "'>" + escape(shortPill(cam)) + "</span>" + suretyPill(cam) +
      "<button type='button' class='tiny ghost snd' data-tile='sound' title='Hear this camera'><svg class='i' aria-hidden='true'><use href='#i-muted'></use></svg></button>" +
      "<span class='role' hidden></span>" +
      "<button type='button' class='tiny sync-open' data-tile='sync' title='Put this camera in step by hand, side by side with another'>Sync</button>" +
      "<details class='menu tile-menu'><summary class='tiny' title='Swap out, open, remove'>⋯</summary><ul>" +
      "<li><button type='button' data-tile='swap'>Swap out</button></li>" +
      "<li><a href='" + escape(cam.viewer_url) + "'>Open the recording</a></li>" +
      "<li class='sep'></li><li><button type='button' class='danger' data-tile='remove'>Remove from incident</button></li></ul></details></div>" +
      "<div class='inc-sync' hidden></div>" +
      "<div class='inc-well'>" + (cam.media_url ? "<video preload='metadata' playsinline muted></video>" : "<p class='preparing small'>Playback is being prepared.</p>") +
      "<div class='state' hidden></div>" + playerBarHtml() + "</div>" +
      "<div class='inc-lines'>" +
      "<div class='said'><span class='who'></span> <span class='txt muted'>…</span> <button type='button' class='tiny ghost add-line' data-kind='words' title='Add this line as an event' hidden>+ event</button></div></div>";
    tile.querySelector(".inc-tile-head").addEventListener("click", function (event) {
      var button = event.target.closest("[data-tile]");
      if (!button) { return; }
      tile.querySelector(".tile-menu").removeAttribute("open");
      if (button.dataset.tile === "sync") { openHand(cam.id); }
      else if (button.dataset.tile === "sound") { pickSound(cam.id); }
      else if (button.dataset.tile === "swap") { swapOut(cam.id); }
      else if (button.dataset.tile === "remove") {
        window.UI.confirm({ title: "Remove " + cam.camera_id + " from this incident?", body: "The recording stays in the case; only its place here goes.", ok: "Remove" }).then(function (yes) { if (yes) { post({ action: "remove", camera: cam.id }); } });
      }
    });
    // Under the picture (Phase 13 chapter 15, v1.310.0): Earlier, the ruler,
    // Later, where the camera stands, and Keep once a move is tried.
    tile.querySelector(".inc-well").insertAdjacentElement("afterend", footFor(cam.id));
    // A press that begins on a control is that control's own: the tile is
    // dragged by its head or its picture, never by its ruler or a button.
    tile.addEventListener("pointerdown", function (event) {
      tile.draggable = !event.target.closest("button, input, select, details, label, .inc-sync, .lu-foot, .player-bar");
    });
    tile.addEventListener("pointerup", function () { tile.draggable = true; });
    tile.addEventListener("dragstart", function (event) {
      if (byHand || event.target.closest("button, input, select, details, label, .inc-sync, .lu-foot")) { event.preventDefault(); return; }
      draggedTile = cam.id;
      event.dataTransfer.effectAllowed = "move";
      try { event.dataTransfer.setData("text/plain", cam.id); } catch (ignored) { /* an older browser */ }
    });
    tile.addEventListener("dragover", function (event) { if (heldCard || (draggedTile && draggedTile !== cam.id)) { event.preventDefault(); tile.classList.add("over"); } });
    tile.addEventListener("dragleave", function () { tile.classList.remove("over"); });
    tile.addEventListener("drop", function (event) {
      event.preventDefault();
      tile.classList.remove("over");
      // A card of the tray dropped on a picture: the video joins in front of it.
      if (heldCard) { event.stopPropagation(); wallBox.classList.remove("lu-over"); addFromTray(heldCard, cam.id); heldCard = null; return; }
      if (!draggedTile || draggedTile === cam.id) { return; }
      var order = wallCameras().map(function (one) { return one.id; });
      var from = order.indexOf(draggedTile), to = order.indexOf(cam.id);
      if (from < 0 || to < 0) { return; }
      order.splice(from, 1);
      order.splice(to, 0, draggedTile);
      draggedTile = null;
      post({ action: "wall", cameras: order.join(",") });
    });
    tile.addEventListener("dragend", function () { draggedTile = null; if (trayBox) { trayBox.classList.remove("over"); } });
    var video = tile.querySelector("video");
    if (video) {
      // The picture is where a person takes hold of the tile to drag it, so
      // the video must not start a drag of its own.
      video.setAttribute("draggable", "false");
      video.src = cam.media_url;
      // The picture at its own proportions (Phase 8 chapter 5), for the focus well.
      video.addEventListener("loadedmetadata", function () {
        if (video.videoWidth && video.videoHeight) { tile.style.setProperty("--picture", video.videoWidth + " / " + video.videoHeight); }
      });
      video.addEventListener("error", function () { trouble.textContent = "One of the cameras could not be played: " + cam.camera_id + "."; trouble.hidden = false; });
    }
    bindPlayerBar(tile, cam);
    tile.querySelector(".inc-well").addEventListener("click", function (event) {
      if (event.target.closest("label, .player-bar")) { return; }
      // A filmstrip tile's picture brings that camera to the front (chapter 4).
      if (tile.classList.contains("film")) { setFocus(cam.id); return; }
      // Seven or more in a grid (v1.204.0): a press makes the tile the
      // focus, whose words the said band carries; the focus tile's press
      // plays or pauses as before.
      if (deskBox.classList.contains("many") && layout !== "focus" && focusCamera !== cam.id) { focusCamera = cam.id; drawWall(); if (!soundPinned) { setSound(cam.id); } return; }
      if (playing) { pause(); } else { play(); }
    });
    Array.prototype.forEach.call(tile.querySelectorAll(".add-line"), function (button) {
      button.addEventListener("click", function () {
        var entry = players[cam.id];
        var got = lines[cam.id];
        if (!entry || !got) { return; }
        var local = now() - cam.starts_at;
        var found = button.dataset.kind === "words" ? lineAt(got.segments, local) : lineAt(got.moments, local);
        if (!found) { return; }
        openEventBox({
          at: cam.starts_at + found.start,
          text: found.text,
          source: button.dataset.kind,
          camera: cam.id,
          cameras: [cam.id]
        });
      });
    });
    return tile;
  }

  // Lining a camera up under its own picture (Phase 13 chapter 15, v1.310.0),
  // as a Multiview does: Earlier, a ruler to drag, Later, and a line saying
  // where the camera stands. A move is tried on this screen alone; Keep
  // saves it for everybody, as Sync by hand's Keep does, and Put it back
  // undoes it. Sync by hand stays the close work by sound.
  function make(tag, cls, text) {
    var made = document.createElement(tag);
    if (cls) { made.className = cls; }
    if (text !== undefined) { made.textContent = text; }
    if (tag === "button") { made.type = "button"; }
    return made;
  }
  // An amount of seconds in words, as the Multiview writes it.
  function amountWords(seconds) {
    var amount = Math.round(Math.abs(seconds) * 10) / 10;
    if (amount < 60) { return amount + (amount === 1 ? " second" : " seconds"); }
    var whole = Math.round(amount), minutes = Math.floor(whole / 60), rest = whole % 60;
    return minutes + (minutes === 1 ? " minute" : " minutes") + (rest ? " " + rest + (rest === 1 ? " second" : " seconds") : "");
  }
  function wayWords(seconds) { return amountWords(seconds) + (seconds < 0 ? " earlier" : " later"); }
  function hundredth(seconds) { return Math.round(seconds * 100) / 100; }
  function anyTried() { return Object.keys(tries).length > 0; }

  function footFor(id) {
    var foot = make("div", "lu-foot"), move = make("div", "mv-move");
    var earlier = make("button", "small", "Earlier"), later = make("button", "small", "Later"), slide = make("div", "mv-slide");
    var kept = make("div", "lu-kept"), keep = make("button", "small primary", "Keep"), back = make("button", "small ghost", "Put it back");
    earlier.title = "This camera shows the moment after the others do: bring it earlier";
    later.title = "This camera shows the moment before the others do: move it later";
    slide.title = "Drag left for earlier, right for later";
    keep.title = "Save where it is now, for everybody who opens this incident";
    back.title = "Back to where it is kept; nothing is saved";
    keep.dataset.foot = "keep";
    back.dataset.foot = "back";
    earlier.addEventListener("click", function () { tryBy(id, -lineStep); });
    later.addEventListener("click", function () { tryBy(id, lineStep); });
    keep.addEventListener("click", function () { keepTry(id); });
    back.addEventListener("click", function () {
      var cam = cameraById(id);
      // A video that landed where the line stood goes back to the app's guess.
      if (tries[id]) { tries[id].fresh = false; }
      tryMove(id, 0);
      if (cam) { window.UI.toast(cam.camera_id + " is back where it is kept."); }
    });
    // The ruler: fourteen pixels to a second, in steps of the chosen size.
    slide.addEventListener("pointerdown", function (event) {
      var held = tries[id];
      if (event.button !== 0 || byHand || (held && held.keeping)) { return; }
      var from = held ? held.shift : 0, startX = event.clientX;
      function moved(ev) {
        var across = ev.clientX - startX;
        tryMove(id, from + Math.round(across / RULER / lineStep) * lineStep);
        slide.style.backgroundPositionX = (across % RULER) + "px";
      }
      function letGo() {
        slide.removeEventListener("pointermove", moved);
        slide.removeEventListener("pointerup", letGo);
        slide.removeEventListener("pointercancel", letGo);
        slide.classList.remove("held");
        slide.style.backgroundPositionX = "0";
      }
      slide.addEventListener("pointermove", moved);
      slide.addEventListener("pointerup", letGo);
      slide.addEventListener("pointercancel", letGo);
      try { slide.setPointerCapture(event.pointerId); } catch (ignored) { /* the press has already ended */ }
      slide.classList.add("held");
      event.preventDefault();
    });
    move.appendChild(earlier); move.appendChild(slide); move.appendChild(later);
    kept.appendChild(make("span")); kept.appendChild(keep); kept.appendChild(back);
    kept.hidden = true;
    foot.appendChild(move); foot.appendChild(make("p", "lu-read")); foot.appendChild(kept);
    return foot;
  }

  // Where the camera stands, in the words under its picture.
  function drawReading(line, cam, tried) {
    line.textContent = "";
    if (!cam.synced) {
      line.appendChild(make("b", "", cam.has_clock ? "Not synced yet." : "No clock known."));
      line.appendChild(document.createTextNode(" It starts at " + timeOfDay(cam.starts_at) + " until you move it"));
      return;
    }
    if (tried && tried.shift) {
      line.appendChild(make("b", "", wayWords(tried.shift)));
      line.appendChild(document.createTextNode(" than where it is kept"));
      return;
    }
    var off = cam.clock_at === null || cam.clock_at === undefined ? 0 : cam.starts_at - cam.clock_at;
    if (cam.placed === "clock" || cam.placed === "clock_unchecked") { line.textContent = "As its clock says"; }
    else if (cam.placed === "path") { line.textContent = "As its path file says"; }
    else if (cam.placed === "hand") { line.textContent = "Synced by hand" + (Math.abs(off) >= 0.05 ? ", " + wayWords(off) + " than its clock" : ""); }
    else { line.textContent = cam.placed_words || ""; }
  }

  function drawFoot(id) {
    var entry = players[id], cam = cameraById(id);
    if (!entry || !cam) { return; }
    var foot = entry.tile.querySelector(".lu-foot");
    if (!foot) { return; }
    var tried = tries[id] || null, open = !!tried || !cam.synced, busy = !!(tried && tried.keeping);
    entry.tile.classList.toggle("lu-tried", open);
    drawReading(foot.querySelector(".lu-read"), cam, tried);
    var kept = foot.querySelector(".lu-kept");
    kept.hidden = !open;
    kept.firstChild.textContent = cam.camera_id + (cam.synced ? ": tried, not kept yet." : ": not synced until you keep it.");
    kept.querySelector("[data-foot='keep']").disabled = busy;
    var back = kept.querySelector("[data-foot='back']");
    back.hidden = !tried || !tried.shift;
    back.disabled = busy;
  }

  // Every foot, and a try whose picture has left the wall is let go: there
  // is nowhere left to keep it from.
  function drawFeet() {
    if (!byHand) {
      Object.keys(tries).forEach(function (id) {
        if (players[id] || tries[id].keeping) { return; }
        var cam = cameraById(id), was = tries[id];
        delete tries[id];
        if (cam) {
          cam.starts_at = was.from;
          if (was.shift) { window.UI.toast("Not kept: " + cam.camera_id + " is where it was."); }
        }
      });
    }
    Object.keys(players).forEach(drawFoot);
  }

  // Try a move: nothing is saved. The camera's start moves on this screen
  // only, so its picture and its bar show the try.
  function tryMove(id, shift) {
    var cam = cameraById(id), tried = tries[id];
    if (!cam || cam.starts_at === null || byHand || (tried && tried.keeping)) { return; }
    shift = Math.round(shift * 10) / 10;
    if (Math.abs(shift) > 86400 || (!tried && !shift)) { return; }
    if (!tried) { tried = tries[id] = { from: cam.starts_at, shift: 0, keeping: false, fresh: false }; }
    tried.shift = shift;
    cam.starts_at = hundredth(tried.from + shift);
    // Back where it is kept: nothing is being tried any more.
    if (!shift && !tried.fresh) { delete tries[id]; }
    var entry = players[id];
    if (entry) {
      entry.cam = cam;
      // Running, the picture goes straight to its new place, as in Sync by hand.
      if (playing && entry.video) { entry.video.currentTime = Math.max(0, now() - cam.starts_at); }
    }
    drawFoot(id);
    drawStrip();
    tick();
  }
  function tryBy(id, by) { tryMove(id, (tries[id] ? tries[id].shift : 0) + by); }

  // A fresh state says where each camera is kept; what is being tried stays
  // on top of it, unless the camera was placed another way meanwhile.
  function retakeTries() {
    Object.keys(tries).forEach(function (id) {
      var tried = tries[id], cam = cameraById(id);
      if (!cam || cam.starts_at === null) { delete tries[id]; return; }
      if (!tried.keeping && Math.abs(cam.starts_at - tried.from) > 0.004) {
        delete tries[id];
        window.UI.toast(cam.camera_id + " has been placed afresh, so the move you were trying is gone.");
        return;
      }
      tried.from = cam.starts_at;
      if (!tried.keeping) { cam.starts_at = hundredth(tried.from + tried.shift); }
    });
  }

  // Keep: saved for everybody. Where its own clock puts it, it is kept as
  // From its clock, which it is; anywhere else it reads Synced by hand, and
  // the audit row is the one a placing by hand always wrote.
  function keepTry(id) {
    var cam = cameraById(id), tried = tries[id];
    if (!cam || cam.starts_at === null || !isFinite(cam.starts_at) || (tried && tried.keeping)) { return; }
    if (!tried) { tried = tries[id] = { from: cam.starts_at, shift: 0, keeping: false, fresh: false }; }
    var shift = tried.shift, name = cam.camera_id, wasSynced = cam.synced, at = cam.starts_at;
    var atClock = cam.clock_at !== null && cam.clock_at !== undefined && Math.abs(at - cam.clock_at) < 0.005;
    tried.keeping = true;
    drawFoot(id);
    post(atClock ? { action: "place", camera: id, how: "clock" } : { action: "place", camera: id, how: "hand", starts_at: at.toFixed(2) }).then(function (got) {
      if (!got.ok) {
        if (tries[id]) { tries[id].keeping = false; if (!tries[id].shift && !tries[id].fresh) { delete tries[id]; } }
        drawFoot(id);
        return;
      }
      delete tries[id];
      drawFeet();
      drawStrip();
      var reads = "It reads " + (atClock ? "From its clock" : "Synced by hand");
      window.UI.toast(wasSynced && shift
        ? name + " kept " + wayWords(shift) + ". " + reads + ", for everybody who opens this incident."
        : name + " kept, starting at " + timeOfDay(at) + ". " + reads + ", for everybody who opens this incident.");
    });
  }

  // A move not kept stands in the way of an event or a clip, whose times
  // would be taken from a place nobody has saved. Says so, shows the box,
  // and answers true.
  function notKeptYet(before) {
    var ids = Object.keys(tries).filter(function (id) { return tries[id].shift; });
    if (!ids.length) { return false; }
    var cam = cameraById(ids[0]), entry = players[ids[0]];
    window.UI.toast((cam ? cam.camera_id : "A camera") + " is moved and not kept yet. Press Keep or Put it back under its picture before " + before + ".", { problem: true, icon: "warning" });
    if (entry) {
      var box = entry.tile.querySelector(".lu-kept");
      entry.tile.scrollIntoView({ block: "nearest" });
      if (box) { box.classList.add("flash"); window.setTimeout(function () { box.classList.remove("flash"); }, 1600); }
    }
    return true;
  }

  // Leaving the page with a move not kept: the browser asks first, in its
  // own words, since what was tried goes with the page.
  window.addEventListener("beforeunload", function (event) {
    if (!Object.keys(tries).some(function (id) { return tries[id].shift; })) { return; }
    event.preventDefault();
    event.returnValue = "";
  });

  // What Earlier and Later move by, kept in the browser.
  (function () {
    var pick = document.getElementById("lu-step");
    if (!pick) { return; }
    var kept = "";
    try { kept = window.localStorage.getItem("incident-step") || ""; } catch (ignored) { /* this page only */ }
    if (["0.1", "1", "5"].indexOf(kept) !== -1) { pick.value = kept; }
    lineStep = parseFloat(pick.value) || 1;
    pick.addEventListener("change", function () {
      lineStep = parseFloat(pick.value) || 1;
      try { window.localStorage.setItem("incident-step", pick.value); } catch (ignored) { /* this page only */ }
      pick.blur();
    });
  })();

  // The tray (Phase 13 chapter 15, v1.310.0): the case's other videos over
  // the pictures, dragged down to join the incident; a picture dragged up
  // to it leaves. Until v1.310.0 this was a list to tick in a box.
  var trayBox = document.getElementById("lu-tray");
  function drawTray() {
    var row = document.getElementById("lu-tray-row"), toggle = document.getElementById("lu-add");
    if (!trayBox || !row) { return; }
    trayBox.hidden = !trayOpen;
    if (toggle) { toggle.textContent = trayOpen ? "Hide the videos" : "Add videos"; }
    if (!trayOpen) { return; }
    var others = S.others || [];
    row.textContent = "";
    if (!others.length) { row.appendChild(make("span", "none", "Every video in this case is already here.")); }
    others.forEach(function (one) {
      var card = make("div", "mv-shelf"), pic = make("div", "pic"), img = make("img"), add = make("button", "", "Add"), what = make("div", "what");
      card.draggable = true;
      card.title = one.title + (one.elsewhere ? ", in " + one.elsewhere : "");
      img.alt = ""; img.loading = "lazy"; img.draggable = false; img.src = one.still_url + "?t=0.0";
      add.setAttribute("aria-label", "Add " + one.name);
      add.addEventListener("click", function () { addFromTray(one.recording, null); });
      pic.appendChild(img);
      pic.appendChild(make("span", "pill small" + (one.lands === "none" ? " warn" : " ok"), one.lands_words));
      pic.appendChild(add);
      what.appendChild(make("b", "", one.name));
      what.appendChild(document.createTextNode(one.when));
      card.appendChild(pic); card.appendChild(what);
      card.addEventListener("dragstart", function (event) {
        heldCard = one.recording;
        event.dataTransfer.effectAllowed = "move";
        try { event.dataTransfer.setData("text/plain", one.recording); } catch (ignored) { /* an older browser */ }
      });
      card.addEventListener("dragend", function () { heldCard = null; wallBox.classList.remove("lu-over"); });
      row.appendChild(card);
    });
    // How many it holds, and what the assistant can hold of them (Phase 8
    // chapter 9), which the box to tick showed as a bar.
    var foot = document.getElementById("lu-tray-foot"), T = S.sitting;
    if (foot) {
      foot.textContent = "Up to " + S.incident.most + " cameras in an incident." +
        (T && T.on ? " How much the assistant can hold at once: " + T.figure + "." : "");
    }
  }
  function openTray() {
    trayOpen = true;
    drawTray();
    if (trayBox) { trayBox.scrollIntoView({ block: "nearest" }); }
  }

  // One video into the incident. With a clock it plays in step at once;
  // without one it starts where the line stands, as a move not yet kept.
  function addFromTray(recording, before) {
    var card = (S.others || []).filter(function (one) { return one.recording === recording; })[0];
    if (!card || byHand) { return; }
    var at = now();
    post({ action: "add", recordings: [recording], tray: "1" }).then(function (got) {
      if (!got.ok) { return; }
      var cam = S.cameras.filter(function (one) { return one.recording === recording; })[0];
      if (!cam) { return; }
      if (!cam.on_wall) {
        window.UI.toast(cam.camera_id + " added. The wall is full, so it waits on the strip: Swap in brings it up.");
        return;
      }
      // Dropped on a picture: it takes the place in front of that one.
      var order = wallCameras().map(function (one) { return one.id; });
      if (before && before !== cam.id && order.indexOf(before) !== -1) {
        order.splice(order.indexOf(cam.id), 1);
        order.splice(order.indexOf(before), 0, cam.id);
        post({ action: "wall", cameras: order.join(",") });
      }
      if (cam.synced) {
        window.UI.toast(cam.camera_id + " added, placed " + card.lands_words.charAt(0).toLowerCase() + card.lands_words.slice(1) + ". It plays in step with the others at once.");
        return;
      }
      if (cam.starts_at !== null) {
        tries[cam.id] = { from: cam.starts_at, shift: Math.round((at - cam.starts_at) * 10) / 10, keeping: false, fresh: true };
        cam.starts_at = hundredth(tries[cam.id].from + tries[cam.id].shift);
        if (players[cam.id]) { players[cam.id].cam = cam; }
        drawFeet();
        drawStrip();
        tick();
      }
      window.UI.toast(cam.camera_id + (card.lands === "none" ? " has no clock known" : " could not be placed from its clock") +
        ", so it starts where the line stands. Drag its bar on the strip, then the ruler under its picture, until it matches the others; then Keep.");
    });
  }

  (function () {
    var toggle = document.getElementById("lu-add"), done = document.getElementById("lu-tray-done");
    if (!trayBox) { return; }
    if (toggle) { toggle.addEventListener("click", function () { if (trayOpen) { trayOpen = false; drawTray(); } else { openTray(); } }); }
    if (done) { done.addEventListener("click", function () { trayOpen = false; drawTray(); }); }
    // A picture dragged up to the tray leaves the incident; it asks first,
    // in the words Remove from incident asks in.
    trayBox.addEventListener("dragover", function (event) { if (draggedTile) { event.preventDefault(); trayBox.classList.add("over"); } });
    trayBox.addEventListener("dragleave", function (event) { if (event.target === trayBox) { trayBox.classList.remove("over"); } });
    trayBox.addEventListener("drop", function (event) {
      event.preventDefault();
      trayBox.classList.remove("over");
      var cam = draggedTile ? cameraById(draggedTile) : null;
      draggedTile = null;
      if (!cam) { return; }
      window.UI.confirm({ title: "Remove " + cam.camera_id + " from this incident?", body: "The recording stays in the case; only its place here goes.", ok: "Remove" }).then(function (yes) {
        if (yes) { post({ action: "remove", camera: cam.id }).then(function (got) { if (got.ok) { window.UI.toast(cam.camera_id + " removed. It is back in the tray; the recording stays in the case."); } }); }
      });
    });
    // A card dragged down onto the pictures joins at the end; onto one
    // picture, in front of it (the tile's own drop).
    wallBox.addEventListener("dragover", function (event) { if (heldCard) { event.preventDefault(); wallBox.classList.add("lu-over"); } });
    wallBox.addEventListener("dragleave", function (event) { if (event.target === wallBox) { wallBox.classList.remove("lu-over"); } });
    wallBox.addEventListener("drop", function (event) {
      if (!heldCard) { return; }
      event.preventDefault();
      wallBox.classList.remove("lu-over");
      addFromTray(heldCard, null);
      heldCard = null;
    });
  })();

  // The player bar (Phase 8 chapter 5): the controls a person expects of a
  // video, on the focus camera's picture when the pointer is over it. Each
  // does what the transport's control of the same name does.
  function playerBarHtml() {
    return "<div class='player-bar'>" +
      "<div class='scrub' title='The incident, start to end; press or drag to go there'><span class='own'></span><span class='played'></span><span class='marks'></span><span class='clipping' hidden></span><span class='knob'></span></div>" +
      "<div class='row'>" +
      "<button type='button' data-bar='play' title='Play or pause (space)'><svg class='i' aria-hidden='true'><use href='#i-play'></use></svg></button>" +
      "<button type='button' data-bar='back' title='Back five seconds (Shift and Left)'>&minus;5s</button>" +
      "<button type='button' data-bar='forward' title='Forward five seconds (Shift and Right)'>+5s</button>" +
      "<span class='time'>0:00 / 0:00</span><span class='grow'></span>" +
      "<button type='button' data-bar='sound' title='Hear this camera'><svg class='i' aria-hidden='true'><use href='#i-muted'></use></svg></button>" +
      "<select data-bar='speed' aria-label='Speed' title='Speed'><option>0.5</option><option>0.75</option><option selected>1</option><option>1.25</option><option>1.5</option><option>2</option></select>" +
      "<button type='button' data-bar='fill' title='Fill the window (Escape brings the page back)'><svg class='i' aria-hidden='true'><use href='#i-expand'></use></svg></button>" +
      "</div></div>";
  }

  function bindPlayerBar(tile, cam) {
    var well = tile.querySelector(".inc-well");
    var bar = well.querySelector(".player-bar");
    if (!bar) { return; }
    var idleTimer = null;
    well.classList.add("paused");
    well.addEventListener("pointermove", function () {
      well.classList.remove("idle");
      window.clearTimeout(idleTimer);
      idleTimer = window.setTimeout(function () { well.classList.add("idle"); }, 2000);
    });
    well.addEventListener("pointerleave", function () { window.clearTimeout(idleTimer); well.classList.remove("idle"); });
    bar.addEventListener("click", function (event) {
      var button = event.target.closest("[data-bar]");
      if (!button || button.tagName === "SELECT") { return; }
      event.stopPropagation();
      var what = button.dataset.bar;
      if (what === "play") { if (playing) { pause(); } else { play(); } }
      else if (what === "back") { seek(now() - 5); }
      else if (what === "forward") { seek(now() + 5); }
      else if (what === "sound") { pickSound(cam.id); }
      else if (what === "fill") {
        if (document.fullscreenElement) { document.exitFullscreen(); }
        else if (well.requestFullscreen) { well.requestFullscreen(); }
      }
    });
    var speedPick = bar.querySelector("[data-bar='speed']");
    speedPick.addEventListener("change", function () {
      speedBox.value = speedPick.value;
      speedBox.dispatchEvent(new Event("change"));
    });
    speedPick.addEventListener("click", function (event) { event.stopPropagation(); });
    // The scrub bar: a press goes there, a drag follows the pointer.
    var scrub = bar.querySelector(".scrub");
    var scrubbing = false;
    function scrubTo(event) {
      var box = scrub.getBoundingClientRect();
      var range = span();
      seek(range[0] + Math.max(0, Math.min(1, (event.clientX - box.left) / box.width)) * (range[1] - range[0]));
    }
    scrub.addEventListener("pointerdown", function (event) {
      if (event.button !== 0) { return; }
      scrubbing = true;
      scrub.setPointerCapture(event.pointerId);
      scrubTo(event);
      event.preventDefault();
      event.stopPropagation();
    });
    scrub.addEventListener("pointermove", function (event) { if (scrubbing) { scrubTo(event); } });
    function letGoScrub() { scrubbing = false; }
    scrub.addEventListener("pointerup", letGoScrub);
    scrub.addEventListener("pointercancel", letGoScrub);
    scrub.addEventListener("lostpointercapture", letGoScrub);
  }

  // Everything on the focus camera's bar that moves with the clock or the
  // state: the played part, the camera's own stretch, the events' ticks,
  // the clip being marked, the time, the play and sound buttons.
  function drawPlayerBar(m) {
    if (layout !== "focus" || !focusCamera || !players[focusCamera]) { return; }
    var entry = players[focusCamera];
    var bar = entry.tile.querySelector(".player-bar");
    if (!bar) { return; }
    // The bar's parts found once per bar (v1.134.0), not a dozen times a tick.
    if (!entry.barParts || entry.barParts.bar !== bar) {
      entry.barParts = {
        bar: bar, played: bar.querySelector(".played"), knob: bar.querySelector(".knob"), own: bar.querySelector(".own"),
        marks: bar.querySelector(".marks"), clipping: bar.querySelector(".clipping"), time: bar.querySelector(".time"),
        playUse: bar.querySelector("[data-bar='play'] use"), sound: bar.querySelector("[data-bar='sound']"),
        soundUse: bar.querySelector("[data-bar='sound'] use"), speedPick: bar.querySelector("[data-bar='speed']")
      };
    }
    var parts = entry.barParts;
    var range = span(), width = range[1] - range[0];
    var cam = entry.cam;
    parts.played.style.width = percent(m, range);
    parts.knob.style.left = percent(m, range);
    var own = parts.own;
    var ownFrom = Math.max(range[0], cam.starts_at), ownTo = Math.min(range[1], cam.starts_at + cam.length);
    own.style.left = percent(ownFrom, range);
    own.style.width = (ownTo > ownFrom ? ((ownTo - ownFrom) / width) * 100 : 0) + "%";
    var marks = parts.marks;
    var key = keptEvents().map(function (one) { return one.id + "@" + one.at; }).join(",");
    if (marks.dataset.key !== key) {
      marks.dataset.key = key;
      marks.innerHTML = keptEvents().map(function (one) {
        return "<span class='ev' data-event-card='" + one.id + "' style='left: " + percent(one.at, range) + "'></span>";
      }).join("");
    }
    var clipping = parts.clipping;
    if (marking) {
      var low = Math.min(marking.from, m), high = Math.max(marking.from, m);
      clipping.hidden = false;
      clipping.style.left = percent(low, range);
      clipping.style.width = (((high - low) / width) * 100) + "%";
    } else { clipping.hidden = true; }
    parts.time.textContent = clockSmall.textContent;
    parts.playUse.setAttribute("href", playing ? "#i-pause" : "#i-play");
    var sound = parts.sound;
    sound.classList.toggle("on", soundCamera === cam.id);
    parts.soundUse.setAttribute("href", soundCamera === cam.id ? "#i-sound" : "#i-muted");
    var speedPick = parts.speedPick;
    if (speedPick.value !== speedBox.value) { speedPick.value = speedBox.value; }
  }

  function markPaused() {
    Array.prototype.forEach.call(document.querySelectorAll(".inc-well"), function (well) { well.classList.toggle("paused", !playing); });
  }

  // The said band (Phase 8 chapter 5): the focus camera's words following
  // the clock, the line being said lit, two before it and one after. A press
  // on a line seeks every camera there; the lit line offers + event and
  // Clip from here. The focus camera alone, as the chapter decided.
  function drawSaid(m, force) {
    if (!saidBand) { return; }
    // In Focus, and (v1.204.0) in any layout with seven or more cameras,
    // when the small tiles have given up their lines.
    var inFocus = (layout === "focus" || deskBox.classList.contains("many")) && focusCamera && players[focusCamera];
    saidBand.hidden = !inFocus;
    if (!inFocus) { saidKey = ""; return; }
    if (!followBox.checked && !force) { return; }
    var cam = players[focusCamera].cam;
    var got = lines[cam.id];
    var local = m - cam.starts_at;
    saidTitle.innerHTML = "Said on <b>" + escape(cam.camera_id) + "</b>, following the clock";
    saidOpen.href = cam.viewer_url + "?t=" + Math.max(0, Math.floor(local));
    var quiet = "";
    if (!got) { quiet = "Reading " + cam.camera_id + "'s transcript."; }
    else if (!got.segments.length) { quiet = cam.camera_id + " has no transcript yet; the Cameras tab can transcribe it."; }
    else if (local < 0) { quiet = cam.camera_id + " starts in " + elapsed(-local) + "."; }
    else if (local > cam.length) { quiet = cam.camera_id + " ended at " + timeOfDay(cam.starts_at + cam.length) + "."; }
    if (quiet) {
      if (saidKey !== "quiet:" + quiet) { saidKey = "quiet:" + quiet; saidLines.innerHTML = "<div class='quiet'>" + escape(quiet) + "</div>"; }
      return;
    }
    var segments = got.segments;
    var index = -1, before = -1;
    for (var i = 0; i < segments.length; i += 1) {
      if (segments[i].start <= local && local < segments[i].end) { index = i; break; }
      if (segments[i].end <= local) { before = i; }
    }
    var lit = index !== -1;
    var upcoming = !lit && before === -1;
    var centre = lit ? index : Math.max(0, before);
    var key = cam.id + ":" + centre + ":" + (lit ? "lit" : "off");
    if (key === saidKey && !force) { return; }
    saidKey = key;
    var from = Math.max(0, centre - 2), to = Math.min(segments.length - 1, centre + 1);
    var html = "";
    for (var n = from; n <= to; n += 1) {
      var one = segments[n];
      var isLit = lit && n === index;
      html += "<div class='inc-said-line" + (isLit ? " lit" : "") + (upcoming && n === from ? " next" : "") + "' data-line='" + n + "' style='--speaker: " + escape(one.colour || "") + "'>" +
        "<span class='t'>" + escape(timeOfDay(cam.starts_at + one.start)) + "</span>" +
        "<span class='who'>" + escape(one.speaker || "") + "</span>" +
        "<span class='txt'>" + escape(one.text) + "</span>" +
        "<span class='acts'>" + (isLit ? "<button type='button' class='tiny ghost' data-said='event' title='Add this line as an event'>+ event</button>" +
          (S.incident.clips ? "<button type='button' class='tiny ghost' data-said='clip' title='Start a clip at this line'>Clip from here</button>" : "") : "") + "</span></div>";
    }
    saidLines.innerHTML = html;
  }

  if (saidLines) {
    saidLines.addEventListener("click", function (event) {
      var line = event.target.closest(".inc-said-line");
      if (!line || !focusCamera || !players[focusCamera]) { return; }
      var cam = players[focusCamera].cam;
      var got = lines[cam.id];
      var one = got && got.segments[parseInt(line.dataset.line, 10)];
      if (!one) { return; }
      var at = cam.starts_at + one.start;
      var act = event.target.closest("[data-said]");
      if (act && act.dataset.said === "event") {
        openEventBox({ at: at, text: one.text, source: "words", camera: cam.id, cameras: [cam.id] });
        return;
      }
      if (act && act.dataset.said === "clip") { startMarking(at, "line"); return; }
      seek(at);
    });
  }

  // The Clip button (Phase 8 chapter 5): the start at this moment, the end
  // on the second press; the span so far drawn on the scrub bar, the clip
  // track and the Clips lane as it grows. Escape cancels. Seeking moves the
  // end, and seeking before the start swaps the two.
  function startMarking(at, way) {
    if (!S.incident.clips) { return; }
    if (notKeptYet("making a clip")) { return; }
    marking = { from: at, way: way || "button" };
    if (clipTrack) { clipTrack.classList.add("marking"); }
    drawMarking(now());
    drawStrip();
  }

  function cancelMarking() {
    marking = null;
    if (clipTrack) { clipTrack.classList.remove("marking"); }
    hideBand();
    if (clipTag) { clipTag.hidden = true; }
    if (clipTrackWords) { clipTrackWords.textContent = "Drag across here to make a clip"; }
    drawMarking(now());
    drawStrip();
  }

  function endMarking() {
    if (!marking) { return; }
    var m = now();
    var low = Math.min(marking.from, m), high = Math.max(marking.from, m);
    var way = marking.way;
    var done = marking;
    marking = null;
    if (clipTrack) { clipTrack.classList.remove("marking"); }
    if (high - low < 1) {
      window.UI.toast("A clip is at least one second long; keep playing, then press End the clip here.", { problem: true });
      marking = done;
      if (clipTrack) { clipTrack.classList.add("marking"); }
      return;
    }
    if (clipTrackWords) { clipTrackWords.textContent = "Drag across here to make a clip"; }
    drawMarking(m);
    openClipBox({ id: "", at: low, until: high, text: "", way: way });
  }

  function drawMarking(m) {
    if (!clipMark) { return; }
    if (!S.incident.clips) {
      clipMark.disabled = true;
      clipMark.title = "Clips are off for this office";
      clipMarkSaid.textContent = "Clips are off for this office";
      return;
    }
    clipMark.disabled = false;
    if (!marking) {
      clipMark.classList.remove("marking");
      clipMarkSaid.classList.remove("marking");
      clipMark.innerHTML = "<svg class='i' aria-hidden='true'><use href='#i-clip'></use></svg> Clip";
      clipMark.title = "Start a clip at this moment; press again to end it";
      clipMarkSaid.textContent = "starts a clip at this moment";
      return;
    }
    var low = Math.min(marking.from, m), high = Math.max(marking.from, m);
    clipMark.classList.add("marking");
    clipMarkSaid.classList.add("marking");
    clipMark.textContent = "End the clip here";
    clipMark.title = "The clip ends at this moment (Escape cancels)";
    clipMarkSaid.textContent = "Clip from " + timeOfDay(low) + ", " + elapsed(high - low) + " so far · Esc cancels";
    showBand(low, high);
    if (clipTrackWords) { clipTrackWords.textContent = "Marking: press End the clip here to set the end"; }
    var ghost = lanesBox.querySelector(".mk-clip.ghost");
    if (ghost) {
      var shown = view();
      ghost.style.left = percent(low, shown);
      ghost.style.width = (Math.max(0, Math.min(100, ((Math.min(high, shown[1]) - shown[0]) / (shown[1] - shown[0])) * 100)) - parseFloat(ghost.style.left)) + "%";
    }
  }

  if (clipMark) {
    clipMark.addEventListener("click", function () {
      if (marking) { endMarking(); } else { startMarking(now(), "button"); }
    });
  }

  // The handle (Phase 8 chapter 5): drag to size the work panel between 360
  // pixels and six tenths of the desk, the wall never under 420; remembered
  // in the browser; a double-press puts the usual width back; the arrows
  // move it from the keyboard.
  var USUAL_WORK = 460;
  var NARROWEST_WORK = 360;
  function deskWidth() { return deskBox.clientWidth - 32; }
  function widestWork() { return Math.max(NARROWEST_WORK, Math.min(Math.floor(deskWidth() * 0.6), deskWidth() - 420 - 12)); }
  function setWork(pixels, snapping) {
    var wanted = Math.round(Math.min(widestWork(), Math.max(NARROWEST_WORK, pixels)));
    if (snapping) {
      var half = Math.round(deskWidth() / 2);
      if (Math.abs(wanted - USUAL_WORK) < 12) { wanted = USUAL_WORK; }
      else if (Math.abs(wanted - half) < 12 && half <= widestWork()) { wanted = half; }
    }
    document.documentElement.style.setProperty("--work", wanted + "px");
    workBox.classList.toggle("narrow", wanted < 400);
    return wanted;
  }
  function rememberWork(pixels) {
    try { window.localStorage.setItem("incident-work-width", String(pixels)); } catch (ignored) { /* this page only */ }
  }
  (function () {
    if (!workGrip) { return; }
    var kept = 0;
    try { kept = parseInt(window.localStorage.getItem("incident-work-width") || "0", 10); } catch (ignored) { /* the usual width then */ }
    if (kept) { setWork(kept); }
    var sizing = false, fromX = 0, was = 0;
    workGrip.addEventListener("pointerdown", function (event) {
      if (event.button !== 0) { return; }
      sizing = true;
      fromX = event.clientX;
      was = workBox.getBoundingClientRect().width;
      workGrip.setPointerCapture(event.pointerId);
      deskBox.classList.add("resizing");
      event.preventDefault();
    });
    workGrip.addEventListener("pointermove", function (event) {
      if (!sizing) { return; }
      // The grip is on the panel's left edge: dragging left makes it wider.
      setWork(was - (event.clientX - fromX), true);
      layWall(wallCameras().length);
    });
    function letGo() {
      if (!sizing) { return; }
      sizing = false;
      deskBox.classList.remove("resizing");
      rememberWork(Math.round(workBox.getBoundingClientRect().width));
      drawStrip();
    }
    workGrip.addEventListener("pointerup", letGo);
    workGrip.addEventListener("pointercancel", letGo);
    workGrip.addEventListener("lostpointercapture", letGo);
    window.addEventListener("blur", letGo);
    workGrip.addEventListener("dblclick", function () { rememberWork(setWork(USUAL_WORK)); drawStrip(); });
    workGrip.addEventListener("keydown", function (event) {
      var step = event.shiftKey ? 60 : 20, width = workBox.getBoundingClientRect().width;
      if (event.key === "ArrowLeft") { width += step; }
      else if (event.key === "ArrowRight") { width -= step; }
      else if (event.key === "Home") { width = NARROWEST_WORK; }
      else if (event.key === "End") { width = widestWork(); }
      else { return; }
      event.preventDefault();
      rememberWork(setWork(width));
      drawStrip();
    });
    // A window that shrinks takes the panel with it; the choice stays for a
    // wider window.
    window.addEventListener("resize", function () {
      var width = workBox.getBoundingClientRect().width;
      if (width > widestWork()) { setWork(widestWork()); }
    });
  })();

  // The work panel folds to its rail at seven or more cameras (Phase 12
  // chapter 9, v1.204.0; Figure I): the stage takes the width, each tab is
  // a press that opens the panel over the stage's right edge, and the
  // toggle on the bar pins it open or folds it; the choice is remembered
  // per person, as the layout is.
  var MANY = 7;
  var workToggle = document.getElementById("work-toggle");
  function foldWanted() {
    var kept = "";
    try { kept = window.localStorage.getItem("incident-work-folded") || ""; } catch (ignored) { /* this page only */ }
    if (kept === "1") { return true; }
    if (kept === "0") { return false; }
    return wallCameras().length >= MANY;
  }
  function setFolded(on, remember) {
    if (!deskBox) { return; }
    deskBox.classList.toggle("folded", on);
    if (!on) { workBox.classList.remove("over"); }
    if (workToggle) {
      workToggle.textContent = on ? "Work panel ›" : "‹ Fold the panel";
      workToggle.title = on ? "Open the work panel beside the cameras and keep it open" : "Fold the work panel to its rail, so the cameras take the width";
    }
    if (remember) { try { window.localStorage.setItem("incident-work-folded", on ? "1" : "0"); } catch (ignored) { /* this page only */ } }
    layWall(wallCameras().length);
    drawStrip();
  }
  if (workToggle) { workToggle.addEventListener("click", function () { setFolded(!deskBox.classList.contains("folded"), true); }); }
  // Folded, a tab's press opens the panel over the stage's edge; the same
  // tab again, or a press outside it, closes it.
  (function () {
    var tabBar = document.querySelector(".inc-work .tabbar");
    if (!tabBar) { return; }
    tabBar.addEventListener("click", function (event) {
      var tab = event.target.closest(".tab");
      if (!tab || !deskBox.classList.contains("folded")) { return; }
      if (workBox.classList.contains("over") && tab.classList.contains("on")) { workBox.classList.remove("over"); return; }
      workBox.classList.add("over");
    }, true);
    document.addEventListener("click", function (event) {
      if (!workBox.classList.contains("over")) { return; }
      if (event.target.closest(".inc-work, .modal-bg, .ui-layer, .picker, .map-layer, #work-toggle")) { return; }
      workBox.classList.remove("over");
    });
  })();

  // "18 Sep 2026 13:50", the page's one date style (v1.75.1).
  var MONTHS =["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  function dateWords(iso) {
    var d = new Date(iso);
    if (isNaN(d.getTime())) { return escape(iso || ""); }
    var two = function (n) { return (n < 10 ? "0" : "") + n; };
    return d.getDate() + " " + MONTHS[d.getMonth()] + " " + d.getFullYear() + " " + two(d.getHours()) + ":" + two(d.getMinutes());
  }

  function drawWall() {
    var wanted = shownCameras();
    var keep = {};
    wanted.forEach(function (cam) { keep[cam.id] = true; });
    Object.keys(players).forEach(function (id) {
      if (!keep[id]) {
        if (players[id].video) { players[id].video.pause(); players[id].video.removeAttribute("src"); players[id].video.load(); }
        players[id].tile.remove();
        delete players[id];
      }
    });
    wanted.forEach(function (cam) {
      if (!players[cam.id]) {
        var tile = tileFor(cam);
        players[cam.id] = { cam: cam, video: tile.querySelector("video"), tile: tile };
        wallBox.appendChild(tile);
        loadLines(cam.id);
      } else {
        players[cam.id].cam = cam;
        var pill = players[cam.id].tile.querySelector(".pill");
        pill.className = "pill " + cam.placed_tone + " small";
        pill.textContent = shortPill(cam);
        pill.title = cam.placed_words;
      }
    });
    // The layout (chapter 4): in Focus one camera is large and the rest sit
    // in the filmstrip under it; otherwise every camera is on the wall.
    var focusId = null;
    if (layout === "focus" && wanted.length) {
      focusId = wanted.some(function (one) { return one.id === focusCamera; }) ? focusCamera : wanted[0].id;
      focusCamera = focusId;
    }
    wanted.forEach(function (cam) {
      var tile = players[cam.id].tile;
      var film = focusId !== null && cam.id !== focusId;
      tile.classList.toggle("film", film);
      (film ? filmBox : wallBox).appendChild(tile);
      // Sync by hand (v1.255.0): each of the two says its part.
      var role = tile.querySelector(".role");
      if (role) {
        role.hidden = !byHand;
        role.textContent = byHand ? (cam.id === byHand.id ? "the one you are moving" : "stays where it is") : "";
      }
      tile.classList.toggle("moving", !!byHand && cam.id === byHand.id);
    });
    deskBox.classList.toggle("by-hand", !!byHand);
    layWall(wanted.length);
    // Seven or more (Phase 12 chapter 9, v1.204.0): the tiles drop their
    // lines and their sync row, the said band carries the focus camera's
    // words in every layout, a press on a tile makes it the focus, the bar
    // says which layout shows them all, and the work panel opens folded.
    var many = wanted.length >= MANY;
    deskBox.classList.toggle("many", many);
    if (many && focusId === null && !wanted.some(function (one) { return one.id === focusCamera; })) { focusCamera = wanted[0].id; }
    wanted.forEach(function (cam) { players[cam.id].tile.classList.toggle("focus", many && layout !== "focus" && cam.id === focusCamera); });
    var hint = document.getElementById("layout-hint");
    if (hint) { hint.textContent = many && layout !== "grid4" ? "Grid, 4 across shows all " + wanted.length : ""; }
    if (!drawWall.foldSet && wanted.length) { drawWall.foldSet = true; setFolded(foldWanted(), false); }
    if (!wanted.length) {
      wallBox.innerHTML = "<p class='muted' style='padding: 20px'>No camera is placed yet. Place one on the Cameras tab, and it plays here.</p>";
    }
    drawFilmParked(focusId !== null);
    drawFeet();
    placeWork();
    markPaused();
    saidKey = "";
    drawSaid(now(), true);
    drawPlayerBar(now());
  }

  // The wall's columns by the layout: one in Focus, by the count Side by
  // side, the chosen count in a Grid.
  function layWall(count) {
    var columns;
    if (layout === "focus") { columns = 1; }
    else if (layout === "side") { columns = count <= 4 ? 2 : 3; }
    else { columns = parseInt(layout.slice(4), 10) || 3; }
    wallBox.className = "inc-wall";
    wallBox.style.gridTemplateColumns = "repeat(" + Math.min(columns, Math.max(1, count)) + ", minmax(0, 1fr))";
  }

  // The parked cameras (beyond the wall's size) in the filmstrip, in Focus:
  // the id and the pill, no picture; a press swaps one in and brings it to
  // the front. In the other layouts they are lanes in the strip alone.
  function drawFilmParked(inFocus) {
    Array.prototype.forEach.call(filmBox.querySelectorAll(".parked"), function (one) { one.remove(); });
    filmBox.hidden = !inFocus;
    if (!inFocus) { return; }
    parkedCameras().forEach(function (cam) {
      var tile = document.createElement("div");
      tile.className = "inc-tile film parked";
      tile.style.setProperty("--speaker", cam.colour);
      tile.title = "Swap " + cam.camera_id + " in and bring it to the front";
      tile.innerHTML = "<div class='inc-tile-head'><span class='dot'></span><b>" + escape(cam.camera_id) + "</b>" +
        "<span class='pill " + escape(cam.placed_tone) + " small' title='" + quoted(cam.placed_words) + "'>" + escape(shortPill(cam)) + "</span></div>" +
        "<div class='inc-well'><p class='preparing small'>Swap in</p></div>";
      tile.addEventListener("click", function () { swapIn(cam.id, true); });
      filmBox.appendChild(tile);
    });
  }

  // Where the work panel sits: beside the cameras in every layout (v1.74.1;
  // a Grid used to put it under the strip, and the handle now gives the
  // cameras their width instead).
  function placeWork() {
    deskBox.dataset.layout = layout;
    workBox.classList.remove("below");
    if (workBox.parentNode !== deskBox) { deskBox.appendChild(workBox); }
  }

  // The Layout menu: the person's choice, kept in the browser; the office's
  // setting until they choose.
  var layoutBox = document.getElementById("layout");
  (function () {
    var kept = "";
    try { kept = window.localStorage.getItem("incident-layout") || ""; } catch (ignored) { /* this page only */ }
    layout = LAYOUTS.indexOf(kept) !== -1 ? kept : (LAYOUTS.indexOf(S.incident.layout) !== -1 ? S.incident.layout : "focus");
    if (layoutBox) {
      layoutBox.value = layout;
      layoutBox.addEventListener("change", function () {
        layout = LAYOUTS.indexOf(layoutBox.value) !== -1 ? layoutBox.value : "focus";
        try { window.localStorage.setItem("incident-layout", layout); } catch (ignored) { /* this page only */ }
        drawWall();
        if (!soundPinned && layout === "focus" && focusCamera) { setSound(focusCamera); } else { sayWhoIsHeard(); }
        drawStrip();
      });
    }
    window.addEventListener("resize", function () { layWall(shownCameras().length); });
  })();

  function swapOut(id) {
    var order = wallCameras().map(function (one) { return one.id; }).filter(function (one) { return one !== id; });
    var next = parkedCameras()[0];
    if (next) { order.push(next.id); }
    if (soundCamera === id) { soundCamera = null; }
    if (focusCamera === id) { focusCamera = null; }
    post({ action: "wall", cameras: order.join(",") });
  }

  function swapIn(id, toFront) {
    if (toFront) { focusCamera = id; if (!soundPinned) { soundCamera = id; } }
    var order = wallCameras().map(function (one) { return one.id; });
    if (order.length >= S.incident.wall_size) {
      var out = order[order.length - 1];
      if (soundCamera === out) { soundCamera = null; }
      order.pop();
    }
    order.push(id);
    post({ action: "wall", cameras: order.join(",") });
  }

  // The lines under a tile: the words being said, and what the camera showed.
  function loadLines(id) {
    fetch(C.lines + id + "/lines").then(function (answer) { return answer.json(); })
      .then(function (body) { lines[id] = body; })
      .catch(function () { lines[id] = { segments: [], moments: [] }; });
  }

  // The line at a moment: the last line that has started, by a binary
  // search as the viewer follows (v1.134.0). A camera is thousands of lines
  // and this ran five times a second for every tile on the wall.
  function lineAt(list, at) {
    var low = 0, high = list.length - 1, found = -1;
    while (low <= high) {
      var middle = (low + high) >> 1;
      if (list[middle].start <= at) { found = middle; low = middle + 1; } else { high = middle - 1; }
    }
    return found !== -1 && at < list[found].end ? list[found] : null;
  }

  function sayLines(entry, local) {
    var box = entry.tile.querySelector(".inc-lines");
    var got = lines[entry.cam.id];
    if (!got) { return; }
    var said = lineAt(got.segments, local);
    // Written only when the line changes (v1.134.0): the same words were
    // set again five times a second. A tile built anew is written again.
    var shown = said || (local < 0 || local > entry.cam.length ? "off" : "quiet");
    if (entry.shownLine === shown && entry.shownIn === box) { return; }
    entry.shownLine = shown;
    entry.shownIn = box;
    var who = box.querySelector(".who"), txt = box.querySelector(".txt");
    var addSaid = box.querySelector(".said .add-line");
    if (said) {
      who.textContent = said.speaker ? said.speaker + ":" : "";
      who.style.color = said.colour || "";
      txt.textContent = said.text;
      txt.classList.remove("muted");
      addSaid.hidden = false;
    } else {
      who.textContent = "";
      txt.textContent = local < 0 || local > entry.cam.length ? "" : "…";
      txt.classList.add("muted");
      addSaid.hidden = true;
    }
  }

  // Keeping in step ---------------------------------------------------------------------

  function follow(entry, m) {
    var cam = entry.cam, video = entry.video;
    var local = m - cam.starts_at;
    var state = entry.tile.querySelector(".state");
    if (!video) { return; }
    if (local < 0) {
      state.hidden = false;
      state.textContent = "Starts in " + elapsed(-local);
      if (!video.paused) { video.pause(); }
      if (video.currentTime > 0.05) { video.currentTime = 0; }
      return;
    }
    if (local > cam.length) {
      state.hidden = false;
      state.textContent = "Ended at " + timeOfDay(cam.starts_at + cam.length);
      if (!video.paused) { video.pause(); }
      return;
    }
    state.hidden = true;
    var drift = video.currentTime - local;
    if (playing && holding === null) {
      if (video.paused && video.readyState >= 2) {
        if (Math.abs(drift) > 0.05) { video.currentTime = local; }
        var started = video.play();
        if (started && started.catch) { started.catch(function () { /* the browser asks for a gesture; the next press gives one */ }); }
        return;
      }
      // Sync by hand holds its two pictures closer (v1.255.0): three
      // hundredths of a second, where the wall allows eight.
      var slack = byHand ? 0.03 : 0.08;
      if (Math.abs(drift) > 0.5) {
        video.currentTime = local;
        video.playbackRate = speed;
      } else if (Math.abs(drift) > slack) {
        var pull = byHand ? Math.max(-0.12, Math.min(0.12, drift * 2.5)) : Math.max(-0.1, Math.min(0.1, drift));
        video.playbackRate = Math.max(0.5, Math.min(4, speed * (1 - pull)));
      } else {
        video.playbackRate = speed;
      }
    } else {
      if (!video.paused) { video.pause(); }
      // While a hand scrubs (v1.255.0), one camera's picture follows it and
      // the others catch up the moment the hand rests: a browser cannot move
      // eight videos at once, and one still finding its place is left to.
      if (scrub && !scrub.rested && (!leads(cam.id) || video.seeking)) { return; }
      // A step of one frame is smaller than the old twentieth of a second,
      // so a small difference is asked for once and not again.
      if (Math.abs(drift) > 0.05 || (Math.abs(drift) > 0.012 && entry.asked !== local)) { entry.asked = local; video.currentTime = local; }
    }
  }

  // The camera whose picture follows a scrubbing hand: the focus camera, else
  // the one that is heard. Two pictures or fewer both follow.
  function leads(id) {
    var ids = Object.keys(players);
    if (ids.length <= 2) { return true; }
    var lead = layout === "focus" && focusCamera && players[focusCamera] ? focusCamera : (soundCamera && players[soundCamera] ? soundCamera : ids[0]);
    return id === lead;
  }

  function tick() {
    var m = now();
    var high = span()[1];
    if (playing && m >= high) { m = high; pause(); }
    // Standing still, the clock reads to the tenth (v1.255.0), since a
    // step may be a frame; running, to the second as before.
    clockBig.textContent = playing ? timeOfDay(m) : timeFine(m);
    var low = span()[0];
    clockSmall.textContent = elapsed(m - low) + " / " + elapsed(high - low);
    Object.keys(players).forEach(function (id) {
      var entry = players[id];
      follow(entry, m);
      if (followBox.checked) { sayLines(entry, m - entry.cam.starts_at); }
    });
    movePlayheads(m);
    markCurrentEvent(m);
    drawSaid(m);
    drawPlayerBar(m);
    if (marking) { drawMarking(m); }
    tickedAt = m;
  }

  // The interval's tick (v1.134.0): paused, the clock stands still and so
  // does everything the tick draws, so one tick after the pause settles the
  // display and then nothing is drawn until the clock, a choice on the page
  // (the sound, the speed, the layout, a clip being marked) or the lines
  // arriving moves it; a seek, a Play and a fresh state call tick() themselves.
  // A hidden tab draws nothing and catches up when it comes back.
  var tickedAt = null;
  var tickedKey = "";
  function tickKey() {
    return [playing ? 1 : 0, soundCamera, speed, layout, focusCamera, marking ? 1 : 0, followBox.checked ? 1 : 0,
      speedBox.value, zoom, panFrom, Object.keys(players).length, Object.keys(lines).length].join("|");
  }
  function tickIfMoved() {
    if (document.hidden) { return; }
    var key = tickKey();
    if (!playing && now() === tickedAt && key === tickedKey) { return; }
    tickedKey = key;
    tick();
  }
  window.setInterval(tickIfMoved, 200);
  document.addEventListener("visibilitychange", function () { if (!document.hidden) { tick(); } });

  function play() {
    anchorMoment = now();
    anchorNow = performance.now();
    playing = true;
    playButton.innerHTML = "<svg class='i' aria-hidden='true'><use href='#i-pause'></use></svg> Pause";
    markPaused();
    drawSaid(now(), true);
    tick();
  }

  function pause() {
    moment = now();
    playing = false;
    holding = null;
    playButton.innerHTML = "<svg class='i' aria-hidden='true'><use href='#i-play'></use></svg> Play";
    Object.keys(players).forEach(function (id) { if (players[id].video && !players[id].video.paused) { players[id].video.pause(); } });
    markPaused();
  }

  function seek(at) {
    var range = span();
    at = Math.max(range[0], Math.min(range[1], at));
    holding = null;
    if (playing) { anchorMoment = at; anchorNow = performance.now(); } else { moment = at; }
    tick();
  }

  // One frame on or back (v1.255.0): the clock stands still for it.
  function frameStep(way) {
    if (playing) { pause(); }
    seek(now() + way * FRAME);
  }

  function setSound(id) {
    soundCamera = id;
    Object.keys(players).forEach(function (one) {
      var entry = players[one];
      if (entry.video) { entry.video.muted = one !== id; }
      entry.tile.classList.toggle("sound", one === id);
      var speaker = entry.tile.querySelector(".snd use");
      if (speaker) { speaker.setAttribute("href", one === id ? "#i-sound" : "#i-muted"); }
    });
    if (byHand) { hearBoth(); }
    sayWhoIsHeard();
    drawPlayerBar(now());
  }

  // The speaker on a tile (chapter 4): takes the sound and pins it there; on
  // the focus camera a second press lets the sound follow the focus again.
  function pickSound(id) {
    if (layout === "focus" && soundPinned && soundCamera === id && id === focusCamera) {
      soundPinned = false;
      setSound(focusCamera);
      return;
    }
    soundPinned = true;
    setSound(id);
  }

  function setFocus(id) {
    focusCamera = id;
    drawWall();
    if (!soundPinned) { setSound(id); }
  }

  // The camera an event came from comes to the front (Phase 8 chapter 12):
  // its own camera when it names a synced one on the page, else the first
  // of the cameras it is seen on, else nothing. In Focus the front tile
  // changes and the sound follows unless it is pinned; in Side and Grid the
  // tile scrolls into view and takes the sound, as Find's hits do. A camera
  // parked off the wall is swapped in first, as a press on its bar does.
  function cameraOf(ev) {
    if (!ev) { return null; }
    var wanted = [ev.camera].concat(ev.cameras || []);
    for (var i = 0; i < wanted.length; i += 1) {
      var cam = wanted[i] ? cameraById(wanted[i]) : null;
      if (cam && cam.starts_at !== null && cam.placed) { return cam; }
    }
    return null;
  }

  function showCameraOf(ev) {
    var cam = cameraOf(ev);
    if (!cam) { return; }
    if (!cam.on_wall) { swapIn(cam.id, true); return; }
    if (layout === "focus") { setFocus(cam.id); return; }
    var entry = players[cam.id];
    if (entry && entry.tile && entry.tile.scrollIntoView) { entry.tile.scrollIntoView({ block: "nearest" }); }
    if (!soundPinned) { setSound(cam.id); }
  }

  function sayWhoIsHeard() {
    if (byHand) {
      var stays = cameraById(byHand.against), moving = cameraById(byHand.id);
      soundSaid.textContent = stays && moving ? "Sound: " + stays.camera_id + " and " + moving.camera_id : "";
      return;
    }
    var cam = cameraById(soundCamera);
    soundSaid.textContent = cam ? "Sound: " + cam.camera_id + (layout === "focus" && !soundPinned ? " (follows the focus)" : "") : "";
  }

  function drawSoundChoice() {
    if (soundCamera) { setSound(soundCamera); } else { sayWhoIsHeard(); }
  }

  playButton.addEventListener("click", function () { if (playing) { pause(); } else { play(); } });
  Array.prototype.forEach.call(document.querySelectorAll("[data-seek]"), function (button) {
    button.addEventListener("click", function () {
      seek(now() + parseFloat(button.dataset.seek));
      if (button.dataset.seek === "-3" && !playing) { play(); }
    });
  });
  Array.prototype.forEach.call(document.querySelectorAll("[data-frame]"), function (button) {
    button.addEventListener("click", function () { frameStep(parseFloat(button.dataset.frame) || 1); });
  });
  speedBox.addEventListener("change", function () {
    if (playing) { anchorMoment = now(); anchorNow = performance.now(); }
    speed = parseFloat(speedBox.value) || 1;
  });

  document.addEventListener("keydown", function (event) {
    if (event.altKey || event.ctrlKey || event.metaKey) { return; }
    if (event.key === "Escape" && marking) { cancelMarking(); return; }
    if (event.key === "Escape" && layerStack.length) { closeLayer(); return; }
    if (event.key === "Escape" && byHand) { closeHand(false); return; }
    if (event.target.closest("input, textarea, select")) { return; }
    if (event.key === " ") { event.preventDefault(); if (playing) { pause(); } else { play(); } }
    // Left and Right step one second, with Shift five; comma and full stop
    // step one frame (v1.255.0). Until then Left and Right stepped five and
    // there was no smaller step.
    else if (event.key === "ArrowLeft") { event.preventDefault(); seek(now() - (event.shiftKey ? 5 : 1)); }
    else if (event.key === "ArrowRight") { event.preventDefault(); seek(now() + (event.shiftKey ? 5 : 1)); }
    else if (event.key === ",") { event.preventDefault(); frameStep(-1); }
    else if (event.key === ".") { event.preventDefault(); frameStep(1); }
    // Sync by hand: the square brackets move the camera a tenth, with Shift a second.
    else if (byHand && (event.code === "BracketLeft" || event.key === "[")) { event.preventDefault(); moveHand(event.shiftKey ? -1 : -0.1); }
    else if (byHand && (event.code === "BracketRight" || event.key === "]")) { event.preventDefault(); moveHand(event.shiftKey ? 1 : 0.1); }
    else if (event.key === "b" || event.key === "B") { seek(now() - 3); if (!playing) { play(); } }
    else if (event.key === "e" || event.key === "E") { event.preventDefault(); openEventBox({ at: now() }); }
  });

  // The strip ---------------------------------------------------------------------------

  function view() {
    var range = span();
    if (!zoom || zoom >= range[1] - range[0]) { return range; }
    // The window stands still under the line (v1.255.0) and turns to where
    // the clock is when the line leaves it, so a drag on it means one thing.
    if (panFrom === null) { panFrom = now() - zoom / 2; }
    panFrom = Math.max(range[0], Math.min(panFrom, range[1] - zoom));
    return [panFrom, panFrom + zoom];
  }
  function markZoom() {
    Array.prototype.forEach.call(strip.querySelectorAll("[data-zoom]"), function (one) { one.classList.toggle("on", (parseInt(one.dataset.zoom, 10) || 0) === zoom); });
  }

  // Along a zoomed strip: the wheel over the lanes or the arrows by the zoom
  // buttons move the window; a seek inside it keeps it, and the playhead
  // leaving it while playing lets the window follow the playhead again.
  function pan(direction) {
    if (!zoom) { return; }
    panFrom = view()[0] + direction * zoom * 0.25;
    panned = true;
    drawStrip();
  }

  function percent(at, shown) {
    return Math.max(0, Math.min(100, ((at - shown[0]) / (shown[1] - shown[0])) * 100)) + "%";
  }

  function shortLabel(text) {
    return text.length <= 26 ? text : text.slice(0, 24) + "…";
  }

  // The Events lane (Phase 8 chapter 11): every Event is a mark alone, so
  // nothing overlaps at any zoom; its words are on the Event card, light on
  // hover or focus and whole on a press. Each mark takes keyboard focus in
  // time order. (shortLabel stays for the strip's picture.)
  // The marks (v1.207.0): in the camera's colour, a note's as a small
  // flag, a person's event or a watch hit grey; on the Events lane, and on
  // the camera's own lane at the moment.
  function markHtml(one, shown, colours) {
    var cls = (one.proposed ? " proposed" : "") + (one.source === "note" ? " note" : "") + (one.id === currentEventId ? " here" : "") + (one.source === "person" || one.source === "watch" || one.source === "report" ? " plain" : "");
    var wide = one.until && one.until > one.at ? ((Math.min(one.until, shown[1]) - one.at) / (shown[1] - shown[0])) * 100 : 0;
    var colour = colours[one.camera] || "";
    return "<span class='mk-ev" + cls + "' data-event='" + one.id + "' data-event-card='" + one.id + "' tabindex='0' role='button'" +
      " aria-label='" + quoted(timeOfDay(one.at) + ", " + (one.line || one.text) + (one.source_line ? ", " + one.source_line : "") + (one.video_words ? ", " + one.video_words + " into the video" : "")) + "'" +
      " title='" + quoted((one.line || one.text) + (one.video_words ? " · " + one.video_words + " into " + (one.camera_name || "the camera") + "'s video" : "")) + "'" +
      " style='left: " + percent(one.at, shown) + (wide ? "; width: " + wide + "%" : "") + (colour ? "; --speaker: " + escape(colour) : "") + "'></span>";
  }
  function eventMarks(shown) {
    decorateEvents();
    var html = "", colours = colourMap();
    S.events.slice().sort(function (a, b) { return a.at - b.at; }).forEach(function (one) {
      if (one.at < shown[0] || one.at > shown[1]) { return; }
      html += markHtml(one, shown, colours);
    });
    return html;
  }
  function laneMarks(cam, shown, colours) {
    var html = "";
    S.events.forEach(function (one) {
      if (one.camera !== cam.id || one.at < shown[0] || one.at > shown[1]) { return; }
      html += markHtml(one, shown, colours);
    });
    return html;
  }

  function drawStrip() {
    var shown = view();
    var ticks = "";
    var count = 6;
    // A window of a minute or less is labelled to the tenth (v1.255.0).
    var label = shown[1] - shown[0] <= 60 ? timeFine : timeOfDay;
    for (var i = 0; i <= count; i += 1) {
      ticks += "<span>" + label(shown[0] + ((shown[1] - shown[0]) * i) / count) + "</span>";
    }
    // The line's grip, with the time on it (v1.255.0): drag it to scrub.
    ticksBox.innerHTML = ticks + "<span class='now-grip' id='now-grip' title='Drag to scrub every camera' hidden><span class='tag mono'></span></span>";
    var html = "", laneColours = colourMap();
    decorateEvents();
    S.cameras.forEach(function (cam) {
      var placed = cam.starts_at !== null && cam.placed;
      var start = placed ? cam.starts_at : (S.incident.span_low || 0);
      // Only the part of the bar inside the window is drawn (v1.63.2): a bar
      // wider than the track ran past its edge when zoomed in, and the marks
      // and playhead were left behind.
      var barFrom = Math.max(start, shown[0]);
      var barTo = Math.min(start + cam.length, shown[1]);
      var width = barTo > barFrom ? ((barTo - barFrom) / (shown[1] - shown[0])) * 100 : 0;
      html += "<div class='lane" + (placed ? "" : " unplaced") + "' data-camera='" + cam.id + "' style='--speaker: " + cam.colour + "'>" +
        "<div class='head' title='" + quoted(cam.title + ", " + cam.placed_words) + "'><span class='dot'></span><span class='name'>" + escape(cam.camera_id) + "</span>" +
        (placed && !cam.on_wall ? "<button type='button' class='tiny swap' data-swap='" + cam.id + "' title='Onto the wall, and to the front'>Swap in</button>" : "") + "</div>" +
        "<div class='track'><i class='" + (cam.on_wall ? "" : "thin") + (placed ? "" : " ghost") + ((byHand && byHand.id === cam.id) || tries[cam.id] ? " movable" : "") + "' draggable='false' style='left: " + percent(barFrom, shown) + "; width: " + (width ? Math.max(0.3, width) : 0) + "%" + (width ? "" : "; display: none") + "' title='" + (tries[cam.id] ? "Drag sideways to move this camera" : timeOfDay(start) + " to " + timeOfDay(start + cam.length)) + "'></i>" +
        (placed ? laneMarks(cam, shown, laneColours) : "") +
        "<span class='playhead'></span></div></div>";
    });
    html += "<div class='lane events'><div class='head'><span class='name muted'>Events</span></div><div class='track'>" + eventMarks(shown) + "<span class='playhead'></span></div></div>";
    // The Clips lane (Phase 8 chapter 5): there when the incident has a clip
    // or one is being marked.
    if ((S.clips && S.clips.length) || marking) {
      html += "<div class='lane clips'><div class='head'><span class='name muted'>Clips</span></div><div class='track'>" + (S.clips || []).map(function (one) {
        var from = Math.max(one.from, shown[0]), until = Math.min(one.until, shown[1]);
        if (until <= from) { return ""; }
        return "<a class='mk-clip' href='" + escape(S.incident.clips_url) + "' style='left: " + percent(from, shown) + "; width: " + Math.max(0.3, ((until - from) / (shown[1] - shown[0])) * 100) + "%' title='" + quoted(one.title + " (" + timeOfDay(one.from) + " to " + timeOfDay(one.until) + ", " + one.state + ")") + "'></a>";
      }).join("") + (marking ? "<span class='mk-clip ghost'></span>" : "") + "<span class='playhead'></span></div></div>";
    }
    lanesBox.innerHTML = html;
    if (marking) { drawMarking(now()); }
    Array.prototype.forEach.call(strip.querySelectorAll("[data-pan]"), function (one) { one.disabled = !zoom || zoom >= span()[1] - span()[0]; });
    movePlayheads(now());
    // The Event card follows its mark to where the redraw put it.
    if (window.EVENT_CARD) { window.EVENT_CARD.place(); }
  }

  function movePlayheads(m) {
    var shown = view();
    var grip = document.getElementById("now-grip");
    if (zoom && (m < shown[0] || m > shown[1])) {
      // The window was moved away by hand and the cameras stand still: the
      // line is off the strip, not drawn at its edge. Otherwise the window
      // turns to where the clock is.
      if (panned && !playing && !scrub) { lanesBox.classList.add("away"); if (grip) { grip.hidden = true; } return; }
      panned = false;
      panFrom = m < shown[0] ? m - zoom * 0.85 : m - zoom * 0.15;
      drawStrip();
      return;
    }
    lanesBox.classList.remove("away");
    var left = percent(m, shown);
    Array.prototype.forEach.call(lanesBox.querySelectorAll(".playhead"), function (head) { head.style.left = left; });
    if (grip) {
      grip.hidden = false;
      grip.style.left = left;
      grip.classList.toggle("flip", parseFloat(left) > 86);
      grip.lastChild.textContent = timeFine(m);
    }
  }

  strip.addEventListener("click", function (event) {
    var help = event.target.closest("#strip-help");
    if (help) { window.UI.alert({ title: "The strip", body: document.getElementById("strip-help-words").textContent }); return; }
    if (event.target.closest("#ticks") && !event.target.closest(".band")) {
      var tickBox = ticksBox.getBoundingClientRect(), tickShown = view();
      seek(tickShown[0] + ((event.clientX - tickBox.left) / tickBox.width) * (tickShown[1] - tickShown[0]));
      return;
    }
    if (event.target.closest(".mk-clip")) { return; }
    var zoomButton = event.target.closest("[data-zoom]");
    var panButton = event.target.closest("[data-pan]");
    if (panButton) { pan(parseInt(panButton.dataset.pan, 10) || 0); return; }
    if (zoomButton) {
      zoom = parseInt(zoomButton.dataset.zoom, 10) || 0;
      panFrom = null;
      panned = false;
      markZoom();
      drawStrip();
      return;
    }
    // A hand that has just let go of a lane was taken where it pressed
    // (v1.255.0); the press that follows it is not taken again.
    if (performance.now() - scrubbedAt < 400 && !event.target.closest("[data-swap], [data-event]")) { return; }
    var swap = event.target.closest("[data-swap]");
    if (swap) { swapIn(swap.dataset.swap, true); return; }
    var mark = event.target.closest("[data-event]");
    if (mark) {
      // One press seeks every camera there; the same press opens the Event
      // card, which listens on the document (chapter 11).
      var found = eventById(mark.dataset.event);
      if (found) { seek(found.at); showCameraOf(found); }
      return;
    }
    var track = event.target.closest(".track");
    if (!track) { return; }
    var shown = view();
    var box = track.getBoundingClientRect();
    var at = shown[0] + ((event.clientX - box.left) / box.width) * (shown[1] - shown[0]);
    var lane = track.closest(".lane");
    if (lane && lane.dataset.camera) {
      var cam = cameraById(lane.dataset.camera);
      if (cam && cam.starts_at !== null && cam.placed && !cam.on_wall) { swapIn(cam.id, true); }
    }
    seek(at);
  });

  // The wheel moves a zoomed window along.
  lanesBox.addEventListener("wheel", function (event) {
    if (!zoom) { return; }
    var delta = Math.abs(event.deltaX) > Math.abs(event.deltaY) ? event.deltaX : event.deltaY;
    if (!delta) { return; }
    event.preventDefault();
    pan(delta > 0 ? 1 : -1);
  }, { passive: false });

  // A hand on the strip (Phase 13 chapter 10, v1.255.0). A drag on the clock
  // row or on any lane scrubs every camera, as a drag of the line's grip
  // does, with the time on the line; a press goes there, as before. A
  // camera's bar moves only while Sync by hand is open on that camera, and
  // then it only tries the move: Keep saves it. Until v1.255.0 any drag on a
  // bar moved the camera and asked to confirm, so a hand that meant to scrub
  // shifted a camera instead.
  var hoverTag = document.getElementById("strip-hover");
  function stripAt(clientX) {
    var box = ticksBox.getBoundingClientRect(), shown = view();
    return shown[0] + Math.max(0, Math.min(1, (clientX - box.left) / box.width)) * (shown[1] - shown[0]);
  }
  function restSoon() {
    window.clearTimeout(scrub.timer);
    scrub.rested = false;
    scrub.timer = window.setTimeout(function () { if (scrub) { scrub.rested = true; tick(); } }, 140);
  }
  // Zoomed in, a hand held near an edge slides the window under it.
  function slideAtEdge() {
    var box = ticksBox.getBoundingClientRect();
    scrub.way = !zoom ? 0 : scrub.x > box.right - 28 ? 1 : scrub.x < box.left + 28 ? -1 : 0;
    if (!scrub.way) { window.clearInterval(scrub.slide); scrub.slide = null; return; }
    if (scrub.slide) { return; }
    scrub.slide = window.setInterval(function () {
      if (!scrub || !scrub.way) { return; }
      panFrom = view()[0] + scrub.way * zoom * 0.03;
      drawStrip();
      seek(stripAt(scrub.x));
      restSoon();
    }, 60);
  }
  strip.addEventListener("pointerdown", function (event) {
    if (event.button !== 0) { return; }
    if (event.target.closest("button, a, select, input, .mk-ev, .mk-clip, #clip-track, .foot")) { return; }
    var bar = event.target.closest(".track i");
    var lane = event.target.closest(".lane");
    if (bar && byHand && lane && lane.dataset.camera === byHand.id) {
      var shown = view();
      dragging = { startX: event.clientX, shift: byHand.shift, perPixel: (shown[1] - shown[0]) / bar.parentNode.getBoundingClientRect().width };
      strip.setPointerCapture(event.pointerId);
      event.preventDefault();
      return;
    }
    // A move tried under a picture and not kept yet (Phase 13 chapter 15):
    // that camera's bar is dragged too, in whole seconds.
    if (bar && !byHand && lane && tries[lane.dataset.camera] && !tries[lane.dataset.camera].keeping) {
      var seen = view();
      dragging = { startX: event.clientX, tried: lane.dataset.camera, shift: tries[lane.dataset.camera].shift, perPixel: (seen[1] - seen[0]) / bar.parentNode.getBoundingClientRect().width };
      strip.setPointerCapture(event.pointerId);
      event.preventDefault();
      return;
    }
    if (!event.target.closest("#lanes .track, #ticks")) { return; }
    var parked = lane && lane.dataset.camera ? cameraById(lane.dataset.camera) : null;
    scrub = {
      wasPlaying: playing, rested: false, timer: null, slide: null, way: 0, startX: event.clientX, x: event.clientX, moved: false,
      swap: !byHand && parked && parked.starts_at !== null && parked.placed && !parked.on_wall ? parked.id : null
    };
    if (playing) { pause(); }
    panned = false;
    // The keys stay with the page, as after any press on a lane: a text box
    // that had them lets go.
    if (document.activeElement && document.activeElement !== document.body && document.activeElement.blur) { document.activeElement.blur(); }
    strip.classList.add("scrubbing");
    strip.setPointerCapture(event.pointerId);
    event.preventDefault();
    seek(stripAt(event.clientX));
    restSoon();
  });
  strip.addEventListener("pointermove", function (event) {
    if (dragging && dragging.tried) {
      tryMove(dragging.tried, dragging.shift + Math.round((event.clientX - dragging.startX) * dragging.perPixel));
      return;
    }
    if (dragging) {
      if (!byHand) { dragging = null; return; }
      byHand.shift = Math.round((dragging.shift + (event.clientX - dragging.startX) * dragging.perPixel) * 10) / 10;
      applyHand();
      return;
    }
    if (scrub) {
      scrub.x = event.clientX;
      if (Math.abs(event.clientX - scrub.startX) > 3) { scrub.moved = true; }
      seek(stripAt(event.clientX));
      restSoon();
      slideAtEdge();
      return;
    }
    // A hand over the lanes: a guide down them and the time it stands at.
    if (!hoverTag) { return; }
    if (event.target.closest("#clip-track")) { hoverTag.hidden = true; return; }
    if (!event.target.closest("#lanes .track, #ticks")) {
      hoverTag.hidden = true;
      if (stripGuide) { stripGuide.hidden = true; }
      return;
    }
    moveGuide(event.clientX);
    hoverTag.textContent = timeFine(stripAt(event.clientX));
    hoverTag.style.left = (event.clientX - strip.getBoundingClientRect().left) + "px";
    hoverTag.hidden = false;
  });
  function letGoOfStrip() {
    if (dragging) { dragging = null; return; }
    if (!scrub) { return; }
    var done = scrub;
    scrub = null;
    window.clearTimeout(done.timer);
    window.clearInterval(done.slide);
    strip.classList.remove("scrubbing");
    scrubbedAt = performance.now();
    if (byHand) { byHand.centre = centreFor(now()); loadShapes(); }
    tick();
    // A press on a parked camera's lane brings it onto the wall, as before.
    if (!done.moved && done.swap) { swapIn(done.swap, true); }
    if (done.wasPlaying) { play(); }
  }
  strip.addEventListener("pointerup", letGoOfStrip);
  strip.addEventListener("pointercancel", letGoOfStrip);
  strip.addEventListener("lostpointercapture", letGoOfStrip);
  strip.addEventListener("pointerleave", function () {
    if (scrub || !hoverTag) { return; }
    hoverTag.hidden = true;
    if (stripGuide) { stripGuide.hidden = true; }
  });

  // The Chronology (chapter 2) ----------------------------------------------------------

  function currentEvent(m) {
    var best = null;
    S.events.forEach(function (one) {
      if (one.proposed || one.at > m + 0.5) { return; }
      if (!best || one.at > best.at) { best = one; }
    });
    return best;
  }

  function markCurrentEvent(m) {
    var here = currentEvent(m);
    var id = here ? here.id : null;
    if (id === currentEventId) { return; }
    currentEventId = id;
    var panel = document.getElementById("panel-chronology");
    Array.prototype.forEach.call(panel.querySelectorAll("tr[data-event], .tl-ev[data-event]"), function (row) {
      var on = row.dataset.event === id;
      row.classList.toggle("here", on);
      if (on && followBox.checked && !panel.hidden) { row.scrollIntoView({ block: "nearest" }); }
    });
    // The current event's mark on the Events lane is lit too (chapter 11).
    Array.prototype.forEach.call(lanesBox.querySelectorAll(".mk-ev[data-event]"), function (mark) {
      mark.classList.toggle("here", mark.dataset.event === id);
    });
  }

  // An event that rests on a paragraph (Phase 8 chapter 4) says so with a
  // citation that opens the paragraph card (chapter 6): "[Report, page 4,
  // paragraph 2] the words" becomes a link on the incident's report.
  var RESTS = /^\[([^\]]+?), page (\d+), paragraph (\d+)\]\s*(.*)$/;
  function restsOnHtml(rests) {
    var found = RESTS.exec(rests || "");
    var docs = (S.incident.documents || []);
    if (!found || !docs.length) { return "rests on: " + escape(rests); }
    var doc = docs.filter(function (one) { return one.title === found[1]; })[0] || docs[0];
    return "rests on <a class='cite doc' href='" + escape(doc.url + "?page=" + found[2] + "&para=" + found[3]) + "' data-para-card='1' data-doc-url='" + escape(doc.url) + "' data-page='" + found[2] + "' data-para='" + found[3] + "' data-title='" + escape(doc.title) + "' data-text='" + quoted(found[4]) + "'>page " + found[2] + ", para " + found[3] + "</a>";
  }

  // A note written on several cameras at once (v1.207.0) is one row: its
  // copies share a group; the earliest copy carries the others.
  function decorateEvents() {
    var byGroup = {};
    (S.events || []).forEach(function (one) { if (one.source === "note" && one.group) { (byGroup[one.group] = byGroup[one.group] || []).push(one); } });
    (S.events || []).forEach(function (one) {
      var mates = one.group ? byGroup[one.group] : null;
      one.others = mates && mates.length > 1 ? mates.filter(function (m) { return m.id !== one.id; }) : [];
      one.group_words = one.others.length ? "also on " + one.others.map(function (m) { return m.camera_name + (m.video_words ? " at " + m.video_words : ""); }).join(", ") : "";
    });
  }
  function groupedEvents(kept) {
    var seen = {}, out = [];
    kept.forEach(function (one) {
      var g = one.source === "note" && one.group ? one.group : "";
      if (!g) { out.push(one); return; }
      if (seen[g]) { return; }
      seen[g] = true; out.push(one);
    });
    return out;
  }
  function colourMap() { var out = {}; (S.cameras || []).forEach(function (cam) { out[cam.id] = cam.colour; }); return out; }
  // The row's head (v1.207.0): the camera's colour dot, the note mark on a
  // note's row, and the words; the quiet source line goes under them.
  function eventHeadHtml(one, colours) {
    var ids = [one.camera].concat((one.others || []).map(function (m) { return m.camera; })).filter(Boolean);
    var dots = ids.map(function (id) { return colours[id] ? "<span class='ev-dot' style='background: " + escape(colours[id]) + "'></span>" : ""; }).join("");
    var mark = one.source === "note" ? "<svg class='i ev-note' aria-hidden='true'><use href='#i-note'></use></svg>" : "";
    return dots + mark;
  }
  function sourceLineHtml(one) {
    var words = one.source_line || one.source_words || "";
    if (one.others && one.others.length) {
      // The note's own origin words already count its cameras ("from the
      // map, on 4 cameras"); otherwise say how many rows were folded here.
      var n = one.others.length + 1, came = (one.source_line || "").split(" · ").slice(2).join(" · ");
      words = (one.note_by || "a person") + " · " + (came && /cameras/.test(came) ? came : "on " + n + " cameras" + (came ? ", " + came : ""));
    }
    var hover = one.video_words ? (one.video_words + " into " + (one.camera_name || "the camera") + "'s video" + (one.group_words ? "; " + one.group_words : "")) : "";
    return "<div class='src-line muted small'" + (hover ? " title='" + quoted(hover) + "'" : "") + ">" + escape(words) + "</div>";
  }
  function drawChronology() {
    var box = document.getElementById("panel-chronology");
    decorateEvents();
    var kept = keptEvents();
    var colours = colourMap();
    var proposed = S.events.filter(function (one) { return one.proposed; });
    var P = S.proposals || {};
    var M = S.memo || {};
    var toCheck = kept.filter(function (one) { return one.to_check; }).length;
    var lead = kept.length ? kept.length + " event" + (kept.length === 1 ? "" : "s") + " on the chronology" + (toCheck ? ", " + toCheck + " to check" : "") + "." : "No events yet. Add one at the moment you are watching, or from a line under a camera.";
    if (M.state === "done" && kept.length) { lead += " The memo was written on " + M.events_count + " of them."; }
    var html = "<div class='row' style='gap: 8px; align-items: center; margin-bottom: 8px; flex-wrap: wrap'>" +
      "<p class='lead grow' style='margin: 0; min-width: 16rem'>" + escape(lead) + "</p>" +
      // Rows or Timeline (Phase 8 chapter 12): the same events, two shapes.
      "<span class='view-toggle' role='group' aria-label='How the events are shown'>" +
      "<button type='button' class='tiny' data-view='rows' aria-pressed='" + (chronologyView === "rows") + "'>Rows</button>" +
      "<button type='button' class='tiny' data-view='timeline' aria-pressed='" + (chronologyView === "timeline") + "'>Timeline</button></span>" +
      "<button type='button' class='small primary' id='add-event-here'>+ Event here</button>" +
      (P.on ? "<button type='button' class='small' id='open-proposals' title='The assistant reads each synced camera in stretches and proposes the moments that matter; nothing joins the chronology until you accept it'>Propose events" +
        (proposed.length ? " <span class='pill warn small'>" + proposed.length + " waiting</span>" : "") + "</button>" : "") + "</div>";
    // About this chronology (Phase 7 chapter 1): the office's paragraph
    // before the events, edited in place.
    var about = S.incident.about || "";
    html += "<div class='inc-about' id='about-line'><span class='small'><b>About this chronology:</b> " +
      (about ? escape(about.length > 160 ? about.slice(0, 158) + "\u2026" : about) : "<span class='muted'>none yet. What a reader should know before the events.</span>") +
      "</span> <button type='button' class='tiny ghost' id='about-edit'>" + (about ? "Edit" : "Write it") + "</button></div>" +
      "<form class='inc-about-box' id='about-box' hidden><textarea name='about' rows='4' maxlength='2000' aria-label='About this chronology'>" + escape(about) + "</textarea>" +
      "<div class='row' style='gap: 6px; margin-top: 6px'><button type='submit' class='small primary'>Save</button><button type='button' class='small ghost' id='about-cancel'>Cancel</button>" +
      "<span class='muted small'>Printed on the export's cover and told to the memo as the office's own words.</span></div></form>";
    if (kept.length && chronologyView === "timeline") {
      html += drawTimeline(kept);
    } else if (kept.length) {
      html += "<table class='inc-events'><tbody>";
      groupedEvents(kept).forEach(function (one) {
        // The row says what happened (Phase 8 chapter 11; redrawn in Phase 12
        // chapter 9, v1.207.0): the time, the camera's colour dot, the note
        // mark on a note, the line as a press that opens the Event card, the
        // To check pill, and the quiet source line under the words. Everything
        // else about the event is on the card; the controls behind the menu.
        var isNote = one.source === "note";
        html += "<tr data-event='" + one.id + "'><td class='t'><a class='cite' href='#' data-at='" + one.at + "' title='" + quoted(one.video_words ? one.video_words + " into " + (one.camera_name || "the camera") + "'s video" : "Play every camera from here") + "'>" + timeOfDay(one.at) + "</a>" +
          (one.until ? "<div class='muted small'>to " + timeOfDay(one.until) + "</div>" : "") + "</td>" +
          "<td><div class='what'>" + eventHeadHtml(one, colours) + "<button type='button' class='line' data-event-card='" + one.id + "' title='Everything about this event'>" + escape(one.line || one.text) + "</button>" +
          (one.to_check ? " <span class='pill warn small' title='The office has not settled this'>To check</span>" : "") +
          (one.note && !isNote ? "<span class='muted small tell'>note</span>" : "") +
          (one.clips ? "<span class='muted small tell'>" + escape(one.clips_words) + "</span>" : "") + "</div>" + sourceLineHtml(one) + "</td>" +
          "<td class='acts nowrap'><details class='row-menu'><summary class='tiny ghost' title='Edit, note, clip, remove'>&middot;&middot;&middot;</summary><div class='menu'>" +
          "<button type='button' data-edit='" + one.id + "'>Edit</button>" +
          (isNote ? "" : "<button type='button' data-note='" + one.id + "'>" + (one.note ? "Edit the note" : "Add a note") + "</button>") +
          (mayClip(one) ? "<button type='button' data-clip='" + one.id + "'>Clip this event</button>" : (S.incident.clips ? "<button type='button' disabled title='Sync a camera first'>Clip this event</button>" : "")) +
          (isNote && one.line_url ? "<a class='menu-link' href='" + escape(one.line_url) + "'>Open the line</a>" : "") +
          "<button type='button' class='danger' data-remove='" + one.id + "'>Remove</button></div></details></td></tr>";
      });
      html += "</tbody></table>";
    }
    // Notes on a camera not yet synced (v1.207.0) wait here, in view.
    (S.incident.waiting_notes || []).forEach(function (w) {
      html += "<div class='inc-waiting'><span class='ev-dot' style='background: " + escape(colours[w.camera] || "var(--muted)") + "'></span><b>Waiting for " + escape(w.name) + " to be synced · " + w.count + " note" + (w.count === 1 ? "" : "s") + "</b><span class='muted small'>they join the chronology at their moments the instant it is placed</span><button type='button' class='tiny' data-sync-camera='" + w.camera + "'>Sync it</button></div>";
    });
    html += "<p class='muted small' style='margin: 10px 0 0'>A time on this list plays every camera from there and brings the event's camera to the front; press an event's line for its card. E adds an event at the moment being watched.</p>";
    box.innerHTML = html;
    Array.prototype.forEach.call(box.querySelectorAll("[data-sync-camera]"), function (b) { b.addEventListener("click", function () { openSync(b.dataset.syncCamera); }); });
    currentEventId = null;
    markCurrentEvent(now());
  }

  // The Timeline view (Phase 8 chapter 12): the cameras' spans as a band,
  // then the events down the page in spells, each a numbered mark in its
  // camera's colour, the time, the line and the source. Nothing overlaps
  // because entries stack. The row menu is not here: the Event card holds
  // every action.
  var SPELL_GAP = 600;   // seconds between events that start a new spell
  var chronologyView = "rows";
  try { chronologyView = window.localStorage.getItem("inc-chronology-view") === "timeline" ? "timeline" : "rows"; } catch (ignored) { /* rows then */ }

  function spells(events) {
    var groups = [];
    events.forEach(function (one) {
      var last = groups[groups.length - 1];
      if (last && one.at - last[last.length - 1].at < SPELL_GAP) { last.push(one); } else { groups.push([one]); }
    });
    return groups;
  }

  function drawTimeline(kept) {
    var shown = span();
    var cameras = S.cameras.slice();
    var colourOf = {};
    cameras.forEach(function (cam) { colourOf[cam.id] = cam.colour; });
    function left(at) { return (100 * (at - shown[0]) / (shown[1] - shown[0])).toFixed(2) + "%"; }
    function width(from, to) { return Math.max(0.3, 100 * (to - from) / (shown[1] - shown[0])).toFixed(2) + "%"; }
    var ticks = "";
    for (var i = 0; i <= 5; i += 1) { ticks += "<span>" + escape(timeOfDay(shown[0] + ((shown[1] - shown[0]) * i) / 5)) + "</span>"; }
    var bars = "", legend = "";
    cameras.forEach(function (cam, index) {
      var placed = cam.starts_at !== null && cam.placed;
      var start = placed ? cam.starts_at : shown[0];
      bars += "<i class='" + (placed ? "" : "faint") + "' title='" + quoted(cam.camera_id + ", " + cam.placed_words) + "' style='top: " + (4 + index * 8) + "px; left: " + left(start) + "; width: " + width(start, start + cam.length) + "; background: " + cam.colour + "'></i>";
      legend += "<span><i class='dot' style='background: " + cam.colour + "'></i>" + escape(cam.camera_id) + "</span>";
    });
    var html = "<div class='inc-timeline'><div class='tl-band'>" +
      "<div class='tl-ticks mono small'>" + ticks + "</div>" +
      "<div class='tl-spans' style='height: " + (8 + cameras.length * 8) + "px'>" + bars + "</div>" +
      "<div class='tl-legend small'>" + legend + "<span class='muted'>The cameras' spans on the incident clock.</span></div></div>";
    spells(kept).forEach(function (group) {
      var first = group[0], last = group[group.length - 1];
      html += "<div class='tl-spell'><span class='mono t'>" + escape(timeOfDay(first.at)) + (group.length > 1 ? " to " + escape(timeOfDay(last.at)) : "") + "</span>" +
        "<span class='muted small'>" + group.length + " event" + (group.length === 1 ? "" : "s") + "</span><span class='rule'></span></div>";
      group.forEach(function (one, index) {
        var colour = colourOf[one.camera] || (one.cameras || []).map(function (id) { return colourOf[id]; }).filter(Boolean)[0] || "";
        var isNote = one.source === "note";
        html += "<div class='tl-ev' data-event='" + one.id + "'><div class='tl-col'>" +
          "<span class='tl-num'" + (colour ? " style='background: " + colour + "'" : " data-plain='1'") + ">" + one.number + "</span>" +
          (index < group.length - 1 ? "<span class='tl-stem'></span>" : "") + "</div>" +
          "<div class='tl-body'><div class='tl-top'><a class='cite mono' href='#' data-at='" + one.at + "' title='Play every camera from here'>" + timeOfDay(one.at) + "</a>" +
          "<button type='button' class='line' data-event-card='" + one.id + "' title='Everything about this event'>" + escape(one.line || one.text) + "</button>" +
          (one.to_check ? " <span class='pill warn small' title='The office has not settled this'>To check</span>" : "") +
          (one.until ? "<span class='muted small mono'>to " + timeOfDay(one.until) + "</span>" : "") + "</div>" +
          "<div class='tl-under'>" + sourceLineHtml(one) +
          (one.note && !isNote ? "<span class='muted small tell'>note</span>" : "") +
          (one.clips ? "<span class='muted small tell'>" + escape(one.clips_words) + "</span>" : "") + "</div></div></div>";
      });
    });
    html += "</div>";
    return html;
  }

  // The card's actions and the row's menu share these (chapter 11).
  function noteOnEvent(noted) {
    openEventBox(noted);
    var opener = document.getElementById("event-note-open");
    if (opener && eventBox.elements.note.hidden) { opener.click(); }
    eventBox.elements.note.focus();
  }

  function askToRemove(gone) {
    var words = gone.source === "note"
      ? { title: "Remove this note?", body: "It is the office's note on a line of " + (gone.source_words || "").replace(/^Note by [^,]*, /, "") + ". Removing it here removes it from the line and from every chronology it is on.", ok: "Remove", danger: true }
      : { title: "Remove this event?", body: "Its note and its clips' marks go with it; a clip already made stays on the Clips tab.", ok: "Remove", danger: true };
    return window.UI.confirm(words).then(function (yes) { if (yes) { return post({ action: "event_remove", event: gone.id }); } return null; });
  }

  function goToRow(id) {
    closeLayers();
    showTab("chronology");
    flashRow(id);
  }


  // The Proposed events layer (Phase 8 chapter 1): Propose again, the Look
  // for box, the state line, and the proposals with Accept and Dismiss.
  function drawProposals() {
    var box = document.getElementById("proposals-box");
    var acts = document.getElementById("proposals-head-acts");
    if (!box) { return; }
    var proposed = S.events.filter(function (one) { return one.proposed; });
    var P = S.proposals || {};
    var title = document.getElementById("proposals-title");
    if (title) { title.textContent = "Proposed events" + (proposed.length ? " (" + proposed.length + ")" : ""); }
    var html = "";
    // What was typed in Look for outlives a redraw (v1.96.0), and with
    // something typed the button says what the run will do.
    var typedBox = document.getElementById("look-for");
    var typed = typedBox && !P.busy ? typedBox.value : "";
    var typing = typedBox && document.activeElement === typedBox;
    if (P.on) {
      html += "<div class='row inc-propose' style='gap: 8px; align-items: center; margin-bottom: 8px'>" +
        "<button type='button' class='small' id='propose-events'" + (P.possible && !P.busy ? "" : " disabled") + " title='" + PROPOSE_TITLE + "'>" + (typed.trim() ? "Look for it" : "Propose again") + "</button>" +
        "<input type='text' id='look-for' class='small' maxlength='300' value='" + quoted(typed) + "' placeholder='Look for, this run only' aria-label='Look for, this run only' title='" + LOOK_FOR_TITLE + "'" + (P.possible && !P.busy ? "" : " disabled") + ">" +
        "<div class='small muted grow' id='propose-said'>" +
        (P.busy && P.expectation && P.expectation.words
          ? window.Expectation.html({ step: (P.words || "").replace(/\.\.\.$/, ""), state: P.state, expectation: P.expectation, inline: true })
          : escape(P.words || (P.possible ? "" : "Sync a camera that has a transcript first."))) +
        "</div></div>";
    }

    if (!proposed.length) {
      html += "<p class='muted'>Nothing waiting. Propose events reads each synced camera and proposes what it finds; nothing joins the chronology until you accept it.</p>";
    }
    if (proposed.length) {
      html += "<p class='muted small'>Nothing joins the chronology until you accept it. A time plays every camera from there.</p>";
      html += "<table class='inc-events'><tbody>";
      // While the run is going the proposals are still arriving, and one
      // accepted now is proposed again by the cameras read after it (v1.63.2).
      var held = P.busy ? " disabled title='" + STILL_PROPOSING + "'" : "";
      proposed.forEach(function (one) {
        html += "<tr data-event='" + one.id + "' class='proposed'><td class='t'><a class='cite' href='#' data-at='" + one.at + "'>" + timeOfDay(one.at) + "</a>" +
          (one.until ? "<div class='muted small'>to " + timeOfDay(one.until) + "</div>" : "") + "</td>" +
          "<td title='" + quoted(one.rests_on ? "Rests on: " + one.rests_on : "") + "'>" + escape(one.line || one.text) +
          (one.detail ? "<div class='muted small detail'>" + escape(one.detail) + "</div>" : "") +
          (one.why ? "<div class='small why'>" + escape(one.why) + "</div>" : "") +
          (one.rests_on ? "<div class='muted small rests'>Rests on: " + escape(one.rests_on) + "</div>" : "") + "</td>" +
          "<td><span class='pill small " + (one.source === "watch" ? "watch" : one.source === "looked" ? "looked" : "warn") + "'>" + escape(one.source_words) + "</span></td>" +
          "<td class='acts nowrap'><button type='button' class='tiny primary' data-accept='" + one.id + "'" + held + ">Accept</button> <button type='button' class='tiny ghost' data-dismiss='" + one.id + "'" + held + ">Dismiss</button></td></tr>";
      });
      html += "</tbody></table>";
    }

    box.innerHTML = html;
    if (typing) {
      var again = document.getElementById("look-for");
      if (again && !again.disabled) { again.focus(); again.setSelectionRange(again.value.length, again.value.length); }
    }
    if (acts) {
      var heldAll = P.busy ? " disabled title='" + STILL_PROPOSING + "'" : "";
      acts.innerHTML = proposed.length > 1
        ? "<button type='button' class='small ghost' id='dismiss-all'" + heldAll + ">Dismiss all</button> " +
          "<button type='button' class='small primary' id='accept-all'" + heldAll + ">Accept all</button>"
        : "";
    }
  }

  // The Memo tab (chapter 3): the memo with its times as citations and its
  // event marks, or the way to write one.
  function memoHtml(text, citations, numbers) {
    return text.split(/\n+/).filter(function (line) { return line.trim(); }).map(function (line) {
      var stripped = line.replace(/^[#* ]+/, "").trim();
      if (/:$/.test(stripped) && stripped.length <= 60) { return "<h3>" + escape(stripped.slice(0, -1)) + "</h3>"; }
      var body = escape(stripped).replace(/\[(\d{1,2}):(\d{2}):(\d{2})\]/g, function (whole) {
        if (citations && Object.prototype.hasOwnProperty.call(citations, whole)) {
          return "<a href='#' class='cite' data-at='" + citations[whole] + "' title='Every camera at this moment'>" + whole + "</a>";
        }
        return whole;
      }).replace(/\(Event (\d+)\)/g, function (whole, n) {
        var id = numbers && numbers[n];
        if (!id) { return whole; }
        return "<a href='#' class='evmark' data-event='" + id + "' title='Event " + n + " on the chronology'>Event " + n + "</a>";
      });
      return "<p>" + body + "</p>";
    }).join("");
  }

  function drawMemo() {
    var box = document.getElementById("panel-memo");
    var exportMemo = document.getElementById("export-memo");
    if (!box) { return; }
    var M = S.memo || {};
    var html = "";
    if (exportMemo) { exportMemo.hidden = M.state !== "done"; }
    if (!M.state) {
      html = "<p class='lead'>" + escape(M.before || "") + "</p>" +
        (M.possible ? "<button type='button' class='small primary' id='memo-write'>Write the memo</button>" : "<p class='muted small'>" + escape(M.why_not || "") + "</p>") +
        "<p class='muted small' style='margin-top: 10px'>The memo is written by the assistant across every synced camera, on the chronology's events. Every time in it plays every camera from there.</p>";
    } else if (M.busy) {
      // The time expectation (v1.95.0): the step, the office's usual time
      // and how long it has been, ticking in place; the old two lines when
      // a run from before the upgrade carries none.
      var E = M.expectation || {};
      html = "<div class='row' style='align-items: flex-start; gap: 10px; flex-wrap: nowrap'><span class='pill warn' style='margin-top: 2px'>Writing</span>" +
        "<div class='grow'>" +
        (E.words
          ? window.Expectation.html({ step: M.stage, state: M.state, expectation: E })
          : "<p class='lead' style='margin: 0'>" + escape(M.stage || "Waiting for the engine") + "...</p><p class='muted small'>The memo is being written; it will show here when it lands.</p>") +
        "</div><button type='button' class='small ghost' id='memo-cancel'>Cancel</button></div>";
    } else if (M.state === "failed") {
      html = "<p class='problem'>" + escape(M.reason_words || "The memo could not be written.") + "</p>" +
        "<button type='button' class='small primary' id='memo-write'>Try again</button>";
    } else {
      html = (M.notice ? "<p class='notice small' style='margin: 0 0 8px'>" + escape(M.notice) + "</p>" : "") +
        "<div class='row' style='align-items: center; gap: 8px; margin: 0 0 6px'><b class='grow'>Incident memo</b>" +
        "<button type='button' class='small' id='memo-export'>Memo to Word</button>" +
        "<button type='button' class='small ghost' id='memo-write'>Regenerate</button>" +
        (M.rewrite_possible ? "<button type='button' class='small ghost' id='memo-rewrite' title='Write the memo again from its facts sheet, without reading the cameras again'>Rewrite from the sheet</button>" : "") +
        "</div>" +
        "<p class='muted small' style='margin: 0 0 8px'>" + escape(M.written_words || "") + "</p>" +
        (M.stale_words ? "<p class='notice warn small' style='margin: 0 0 10px'>" + escape(M.stale_words) + "</p>" : "") +
        "<div class='inc-memo'>" + memoHtml(M.text || "", M.citations, M.event_numbers) + "</div>" +
        (M.cut_short ? "<p class='muted small'>The memo was cut short.</p>" : "") +
        sheetHtml(M);
    }
    box.innerHTML = html;
  }

  // The facts sheet (v1.91.0): what the memo was written from, under a fold,
  // its times citations like the memo's own.
  function sheetHtml(M) {
    if (!M.sheet_text) { return ""; }
    var moments = (M.sheet && M.sheet.checks && M.sheet.checks.moments) || 0;
    return "<details class='inc-sheet' style='margin-top: 14px'><summary class='muted'>Facts sheet" +
      (moments ? " (" + moments + " moment" + (moments === 1 ? "" : "s") + ")" : "") + "</summary>" +
      "<p class='muted small' style='margin: 6px 0 8px'>What the memo was written from, drawn by the assistant from the record and the chronology and checked by the app. " +
      escape(M.sheet_words || "") + (M.sheet_cut_short ? " The sheet was cut at its cap." : "") + "</p>" +
      "<div class='inc-memo'>" + memoHtml(M.sheet_text, M.citations, M.event_numbers) + "</div></details>";
  }

  var memoPanel = document.getElementById("panel-memo");
  if (memoPanel) {
    memoPanel.addEventListener("click", function (event) {
      var cite = event.target.closest(".cite");
      if (cite) { event.preventDefault(); seek(parseFloat(cite.dataset.at)); return; }
      var mark = event.target.closest(".evmark");
      if (mark) {
        event.preventDefault();
        var found = eventById(mark.dataset.event);
        if (found) { seek(found.at); showCameraOf(found); showTab("chronology"); flashRow(found.id); }
        return;
      }
      if (event.target.closest("#memo-write")) {
        var again = (S.memo || {}).state === "done";
        (again ? window.UI.confirm({ title: "Write the memo again?", body: "The memo you have is replaced. Export it first if you want to keep it.", ok: "Regenerate" }) : Promise.resolve(true))
          .then(function (yes) { if (yes) { post({ action: "memo" }); } });
        return;
      }
      if (event.target.closest("#memo-cancel")) { post({ action: "memo_cancel" }); return; }
      if (event.target.closest("#memo-rewrite")) { post({ action: "memo_rewrite" }); return; }
      if (event.target.closest("#memo-export")) { exportWith(C.exportMemo); }
    });
  }
  // The menu's Memo to Word is a plain link since v1.89.0 (the export is a
  // GET); the Memo tab's own button still asks through exportWith.
  var exportMemoButton = null;
  if (exportMemoButton) {
    exportMemoButton.addEventListener("click", function () {
      document.getElementById("export-menu").removeAttribute("open");
      exportWith(C.exportMemo);
    });
  }

  function chronologyClick(event) {
    if (event.target.closest("#open-proposals")) { openLayer("proposals"); return; }
    var note = event.target.closest("[data-note]");
    if (note) {
      var noted = eventById(note.dataset.note);
      if (noted) { noteOnEvent(noted); }
      return;
    }
    var remove = event.target.closest("[data-remove]");
    if (remove) {
      var gone = eventById(remove.dataset.remove);
      if (gone) { askToRemove(gone); }
      return;
    }
    chronologyActions(event);
  }
  document.getElementById("panel-chronology").addEventListener("click", chronologyClick);
  document.getElementById("layer-proposals").addEventListener("click", chronologyClick);
  function chronologyActions(event) {
    var cite = event.target.closest(".cite");
    if (cite) {
      event.preventDefault();
      seek(parseFloat(cite.dataset.at));
      // The time on a row or an entry brings the event's camera to the front.
      var owner = cite.closest("[data-event]");
      if (owner) { showCameraOf(eventById(owner.dataset.event)); }
      return;
    }
    var edit = event.target.closest("[data-edit]");
    if (edit) { var found = eventById(edit.dataset.edit); if (found) { openEventBox(found); } return; }
    var clip = event.target.closest("[data-clip]");
    if (clip) { var clipped = eventById(clip.dataset.clip); if (clipped) { openClipBox(clipped); } return; }
    if (event.target.closest("#add-event-here")) { openEventBox({ at: now() }); return; }
    var view = event.target.closest("[data-view]");
    if (view) {
      chronologyView = view.dataset.view === "timeline" ? "timeline" : "rows";
      try { window.localStorage.setItem("inc-chronology-view", chronologyView); } catch (ignored) { /* this page only */ }
      drawChronology();
      EVENT_CARD.refresh();
      return;
    }
    // About this chronology (Phase 7 chapter 1).
    if (event.target.closest("#about-edit")) {
      document.getElementById("about-line").hidden = true;
      var box = document.getElementById("about-box");
      box.hidden = false;
      box.elements.about.focus();
      return;
    }
    if (event.target.closest("#about-cancel")) { drawChronology(); return; }
    // The assistant's proposals (chapter 3).
    var accept = event.target.closest("[data-accept]");
    if (accept) { post({ action: "event_accept", event: accept.dataset.accept }); return; }
    var dismiss = event.target.closest("[data-dismiss]");
    if (dismiss) { post({ action: "event_dismiss", event: dismiss.dataset.dismiss }); return; }
    if (event.target.closest("#accept-all")) { post({ action: "event_accept_all" }); return; }
    if (event.target.closest("#dismiss-all")) {
      var waiting = S.events.filter(function (one) { return one.proposed; }).length;
      window.UI.confirm({ title: "Dismiss all " + waiting + " proposed events?", body: "A dismissed moment is not offered again by a later run.", ok: "Dismiss all" }).then(function (yes) { if (yes) { post({ action: "event_dismiss_all" }); } });
      return;
    }
    if (event.target.closest("#propose-events")) {
      var button = event.target.closest("#propose-events");
      button.disabled = true;
      document.getElementById("propose-said").textContent = "Reading the cameras...";
      var lookFor = document.getElementById("look-for");
      var asked = lookFor ? lookFor.value : "";
      // The Look for is this run's alone: the box is emptied as it is sent.
      if (lookFor) { lookFor.value = ""; }
      post({ action: "propose", look_for: asked });
    }
  }
  // With something typed in Look for the button says what the run will do (v1.96.0).
  document.getElementById("layer-proposals").addEventListener("input", function (event) {
    if (!event.target.closest("#look-for")) { return; }
    var button = document.getElementById("propose-events");
    if (button) { button.textContent = event.target.value.trim() ? "Look for it" : "Propose again"; }
  });

  document.getElementById("panel-chronology").addEventListener("submit", function (event) {
    var form = event.target.closest("#about-box");
    if (!form) { return; }
    event.preventDefault();
    post({ action: "about", about: form.elements.about.value });
  });

  document.getElementById("add-event").addEventListener("click", function () { openEventBox({ at: now() }); });

  // The event box: one form for a new Event and for Edit.
  function openEventBox(given) {
    if (!given.id && notKeptYet("making an event")) { return; }
    var at = given.at !== undefined ? given.at : now();
    openLayer("event");
    eventBox.elements.event.value = given.id || "";
    // Clip this event, on Edit, while clips are on and a camera can be cut.
    document.getElementById("event-clip").hidden = !mayClip(given);
    eventBox.elements.source.value = given.source || "person";
    eventBox.elements.camera.value = given.camera || "";
    eventBox.elements.when.value = timeOfDay(at);
    eventBox.elements.until_when.value = given.until ? timeOfDay(given.until) : "";
    eventBox.elements.text.value = given.text || "";
    eventBox.elements.text.rows = (given.text || "").indexOf("\n") === -1 ? 2 : 4;
    eventBox.elements.note.value = given.note || "";
    // What the note was when the card opened (v1.123.0): the save says so.
    eventBox.dataset.noteWas = given.note || "";
    eventBox.elements.to_check.checked = !!given.to_check;
    // The note folds closed until pressed, or open when the event has one.
    eventBox.elements.note.hidden = !given.note;
    // A note event (chapter 11): the words are the note's, the time is the
    // line's and moves with the camera, and there is no note under a note.
    var isNote = given.source === "note";
    eventBox.elements.when.disabled = isNote;
    eventBox.elements.until_when.disabled = isNote;
    eventBox.elements.text.maxLength = isNote ? 2000 : 500;
    document.getElementById("event-note-open").hidden = isNote;
    if (isNote) { eventBox.elements.note.hidden = true; }
    var title = isNote ? "Edit note" : (given.id ? "Edit event" : "New event");
    document.getElementById("event-title").textContent = title;
    document.getElementById("event-eyebrow").textContent = title;
    document.getElementById("event-save").textContent = given.id ? "Save" : "Add";
    document.getElementById("event-remove").hidden = !given.id;
    document.getElementById("event-said").textContent = isNote
      ? "The office's note on a line of " + (given.source_words || "").replace(/^Note by [^,]*, /, "") + "; its time is the line's and moves with the camera. Changing the words here changes the note on the line."
      : (given.source === "words" ? "Quoted from the words as they stand." : (given.source === "camera" ? "What the camera showed, as described." : ""));
    var chosen = given.cameras || placedCameras().filter(function (cam) { return cam.starts_at <= at && at <= cam.starts_at + cam.length; }).map(function (cam) { return cam.id; });
    var cams = document.getElementById("event-cams");
    cams.innerHTML = placedCameras().map(function (cam) {
      return "<label class='small' style='--speaker: " + cam.colour + "'><input type='checkbox' name='cameras' value='" + cam.id + "'" + (chosen.indexOf(cam.id) !== -1 ? " checked" : "") + "> " + escape(cam.camera_id) + "</label>";
    }).join("");
    eventBox.elements.text.focus();
    if (!given.text) { eventBox.elements.text.select(); }
  }

  function closeEventBox() {
    if (layerStack.indexOf("event") !== -1) { while (layerStack.length && layerStack[layerStack.length - 1] !== "event") { closeLayer(); } closeLayer(); }
  }

  var syncBox = document.getElementById("sync-box");
  var panelsBox = document.querySelector(".inc-work .panels");
  function layerOf(name) { return document.getElementById("layer-" + name); }
  function currentTab() {
    var on = document.querySelector(".inc-work .tab.on");
    return on ? on.dataset.panel : "chronology";
  }
  function tabName(name) {
    var tab = document.querySelector(".inc-work .tab[data-panel='" + name + "']");
    return tab ? tab.textContent.trim() : "Chronology";
  }
  function openLayer(name) {
    var layer = layerOf(name);
    if (!layer) { return; }
    if (!layerStack.length) {
      layerReturn = { tab: currentTab(), scroll: panelsBox ? panelsBox.scrollTop : 0, row: currentEventId };
    }
    layerStack = layerStack.filter(function (one) { return one !== name; });
    layerStack.push(name);
    LAYERS.forEach(function (one) { var other = layerOf(one); if (other) { other.hidden = one !== name; } });
    var back = layer.querySelector(".back-tab");
    if (back) { back.textContent = layerStack.length > 1 ? layerName(layerStack[layerStack.length - 2]) : tabName(layerReturn.tab); }
    if (panelsBox) { panelsBox.hidden = true; }
    layer.scrollTop = 0;
  }
  function layerName(name) {
    return { event: "Event", clip: "Clip", sync: "Sync", proposals: "Proposed events", find: "Find", compare: "Comparison" }[name] || name;
  }
  function closeLayer() {
    var name = layerStack.pop();
    var layer = name ? layerOf(name) : null;
    if (layer) { layer.hidden = true; }
    if (name === "event") { eventBox.reset(); }
    if (name === "clip") { clipBox.reset(); hideBand(); }
    if (name === "find" && findBox) { findBox.value = ""; findList = []; }
    if (layerStack.length) {
      var below = layerOf(layerStack[layerStack.length - 1]);
      if (below) { below.hidden = false; }
      return;
    }
    if (panelsBox) { panelsBox.hidden = false; }
    if (layerReturn) {
      showTab(layerReturn.tab);
      if (panelsBox) { panelsBox.scrollTop = layerReturn.scroll; }
      if (layerReturn.row) { flashRow(layerReturn.row); }
      layerReturn = null;
    }
  }
  function closeLayers() { while (layerStack.length) { closeLayer(); } }
  document.querySelector(".inc-work").addEventListener("click", function (event) {
    if (event.target.closest("[data-back]")) { closeLayer(); }
  });

  // The text is a box of lines (Phase 8 chapter 8): Enter starts the
  // detail, Ctrl+Enter saves.
  eventBox.elements.text.addEventListener("keydown", function (event) {
    if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) {
      event.preventDefault();
      eventBox.requestSubmit();
    }
  });

  eventBox.addEventListener("submit", function (event) {
    event.preventDefault();
    var at = parseWhen(eventBox.elements.when.value);
    if (at === null) { window.UI.toast("When did it happen? " + (S.incident.has_clock ? "A time of day, hh:mm:ss." : "Minutes and seconds, m:ss."), { problem: true }); return; }
    var until = eventBox.elements.until_when.value.trim() ? parseWhen(eventBox.elements.until_when.value) : null;
    var fields = {
      action: eventBox.elements.event.value ? "event_change" : "event_add",
      event: eventBox.elements.event.value,
      at: at.toFixed(2),
      until: until === null ? "" : until.toFixed(2),
      text: eventBox.elements.text.value,
      source: eventBox.elements.source.value,
      camera: eventBox.elements.camera.value,
      note: eventBox.elements.note.value,
      note_was: eventBox.dataset.noteWas || "",
      to_check: eventBox.elements.to_check.checked ? "yes" : "",
      cameras_given: "yes",
      cameras: Array.prototype.map.call(eventBox.querySelectorAll("input[name=cameras]:checked"), function (one) { return one.value; })
    };
    post(fields).then(function (got) { if (got.ok) { closeEventBox(); showTab("chronology"); } });
  });
  document.getElementById("event-cancel").addEventListener("click", closeEventBox);
  document.getElementById("event-note-open").addEventListener("click", function () {
    var note = eventBox.elements.note;
    note.hidden = !note.hidden;
    if (!note.hidden) { note.focus(); }
  });
  // The Note field: Enter adds or saves as everywhere on the box; Shift+Enter
  // starts a new line (Phase 7 chapter 1).
  eventBox.elements.note.addEventListener("keydown", function (event) {
    if (event.key !== "Enter" || event.shiftKey) { return; }
    event.preventDefault();
    if (eventBox.requestSubmit) { eventBox.requestSubmit(); } else { eventBox.dispatchEvent(new Event("submit", { cancelable: true })); }
  });
  document.getElementById("event-remove").addEventListener("click", function () {
    var id = eventBox.elements.event.value;
    var found = eventById(id);
    if (!id || !found) { return; }
    askToRemove(found).then(function (posted) { if (posted) { closeEventBox(); } });
  });
  document.getElementById("event-clip").addEventListener("click", function () {
    var found = eventById(eventBox.elements.event.value);
    if (found) { openClipBox(found); }
  });

  // The clip box (Phase 7 chapter 1): one file from the event's cameras over
  // its span. The cameras are tiles in the picture's order, the first the
  // large one in Focus; a camera the span falls outside is greyed.

  function clipCameras() {
    // Synced, with a playback copy: the ones ffmpeg can cut.
    return placedCameras().filter(function (cam) { return cam.synced && cam.media_url; });
  }

  function mayClip(ev) {
    // While clips are on and at least one of the event's own cameras (its
    // Seen on list) is synced with a playback copy, as the chapter says.
    if (!S.incident.clips || !ev || !ev.id) { return false; }
    var cuttable = clipCameras().map(function (cam) { return cam.id; });
    return (ev.cameras || []).some(function (id) { return cuttable.indexOf(id) !== -1; });
  }

  function clipSpan() {
    var from = parseWhen(clipBox.elements.from.value), until = parseWhen(clipBox.elements.until.value);
    if (from === null || until === null) { return null; }
    return [from, until];
  }

  function isRunning(cam, span) {
    return cam.starts_at < span[1] && cam.starts_at + cam.length > span[0];
  }

  function clipTiles() { return Array.prototype.slice.call(clipBox.querySelectorAll(".clip-cam")); }

  function tickedCameras() {
    return clipTiles().filter(function (tile) { var box = tile.querySelector("input"); return box.checked && !box.disabled; })
      .map(function (tile) { return tile.dataset.camera; });
  }

  function openClipBox(ev) {
    if (notKeptYet("making a clip")) { return; }
    // From an event: ten seconds either side of it. From the strip (Phase 6
    // chapter 5): the dragged span as it is, no event, every camera that
    // runs inside it, synced or not.
    var strip = !ev.id;
    var way = ev.way || (strip ? "strip" : "event");
    var from = strip ? ev.at : Math.floor(ev.at) - 10;
    var until = strip ? ev.until : Math.ceil(ev.until || ev.at) + 10;
    if (!S.incident.has_clock && from < 0) { from = 0; }
    openLayer("clip");
    var wayWords = { button: "Clip", strip: "Clip from the strip", line: "Clip from here", event: "Clip this event" }[way] || "Clip";
    document.getElementById("clip-eyebrow-head").textContent = wayWords;
    clipBox.elements.event.value = ev.id || "";
    clipBox.dataset.way = way;
    document.getElementById("clip-eyebrow").textContent = wayWords;
    document.getElementById("clip-event-text").textContent = strip ? timeOfDay(from) + " to " + timeOfDay(until) : timeOfDay(ev.at) + "  " + (ev.line || ev.text);
    clipBox.elements.from.value = timeOfDay(from);
    clipBox.elements.until.value = timeOfDay(until);
    // The title: the event's line; else the one event inside the span; else the times.
    var inside = strip ? keptEvents().filter(function (one) { return one.at >= from && one.at <= until; }) : [];
    clipBox.elements.title.value = strip ? (inside.length === 1 ? (inside[0].line || inside[0].text).slice(0, 120) : timeOfDay(from) + " to " + timeOfDay(until)) : (ev.line || ev.text || "").slice(0, 120);
    clipBox.elements.layout.value = layout === "focus" ? "focus" : "grid";
    clipBox.elements.burn_ids.checked = true;
    // The clock is burned only from an Incident clock: elapsed time would
    // read as a time of day just after midnight.
    var clockLabel = document.getElementById("clip-clock-label");
    clipBox.elements.burn_clock.checked = !!S.incident.has_clock;
    clipBox.elements.burn_clock.disabled = !S.incident.has_clock;
    clockLabel.title = S.incident.has_clock ? "The time of day on the incident clock, top right, running" : "No camera clock on this incident";
    clockLabel.classList.toggle("muted", !S.incident.has_clock);
    // The Wall's order, then the parked cameras; ticked from Seen on, or,
    // from the strip, every camera running inside the span.
    var order = wallCameras().concat(parkedCameras()).filter(function (cam) { return cam.media_url && (strip || cam.synced); });
    var ticked = strip ? order.filter(function (cam) { return isRunning(cam, [from, until]); }).map(function (cam) { return cam.id; }) : (ev.cameras || []);
    var cams = document.getElementById("clip-cams");
    cams.innerHTML = order.map(function (cam) {
      return "<label class='clip-cam" + (cam.synced ? "" : " unsynced") + "' draggable='true' data-camera='" + cam.id + "' style='--speaker: " + cam.colour + "'>" +
        "<input type='checkbox' name='cameras' value='" + cam.id + "'" + (ticked.indexOf(cam.id) !== -1 ? " checked" : "") + "> " +
        "<span class='name'>" + escape(cam.camera_id) + "</span>" + (cam.synced ? "" : "<span class='pill warn small'>Not synced yet</span>") + "<span class='muted small why' hidden> not running then</span>" +
        "<button type='button' class='tiny ghost large' title='Make this the large tile'>Large</button></label>";
    }).join("");
    // The sound: the camera the page hears, when it is in the clip. The
    // choices are built afresh, so the last box's first camera cannot win.
    clipBox.elements.sound.innerHTML = "";
    clipBox.elements.sound.dataset.wanted = soundCamera || "";
    refreshClipBox();
    clipBox.elements.title.focus();
  }

  function closeClipBox() {
    if (layerStack[layerStack.length - 1] === "clip") { closeLayer(); }
  }

  function refreshClipBox() {
    var span = clipSpan();
    var lengthBox = document.getElementById("clip-length");
    // The warning (Phase 6 chapter 5): a ticked camera not synced is cut at
    // its guessed place.
    var warn = document.getElementById("clip-unsynced");
    if (warn) {
      warn.hidden = !clipTiles().some(function (tile) {
        var box = tile.querySelector("input");
        return box.checked && tile.classList.contains("unsynced");
      });
    }
    var make = document.getElementById("clip-make");
    var wrong = "";
    if (span === null) {
      wrong = S.incident.has_clock ? "Times of day, hh:mm:ss." : "Minutes and seconds, m:ss.";
    } else if (span[1] - span[0] < 1) {
      wrong = "A clip is at least one second long.";
    } else if (span[1] - span[0] > S.incident.clip_longest) {
      wrong = "A clip may be up to " + Math.floor(S.incident.clip_longest / 60) + " minutes long.";
    }
    lengthBox.textContent = wrong || (spell(span[1] - span[0]));
    lengthBox.classList.toggle("danger", !!wrong);
    // Grey a camera the span falls outside; the first ticked is the large one.
    // A camera gone from the incident while the box was open says so.
    var first = true;
    clipTiles().forEach(function (tile) {
      var cam = cameraById(tile.dataset.camera), box = tile.querySelector("input");
      var running = !!(span && cam && isRunning(cam, span));
      tile.classList.toggle("off", !running);
      tile.querySelector(".why").hidden = running;
      tile.querySelector(".why").textContent = cam ? " not running then" : " removed from the incident";
      box.disabled = !running;
      var on = running && box.checked;
      tile.classList.toggle("first", on && first && clipBox.elements.layout.value === "focus");
      tile.querySelector(".large").hidden = !(on && !first && clipBox.elements.layout.value === "focus");
      if (on) { first = false; }
    });
    var ticked = tickedCameras();
    // Focus holds up to five cameras; past that the box starts from Grid.
    var focusOption = clipBox.elements.layout.options[0];
    focusOption.disabled = ticked.length > S.incident.clip_focus_most;
    focusOption.title = focusOption.disabled ? "Focus holds up to five cameras" : "";
    if (focusOption.disabled && clipBox.elements.layout.value === "focus") { clipBox.elements.layout.value = "grid"; }
    if (ticked.length > S.incident.clip_most) { wrong = "Up to nine cameras in one clip."; }
    // The sound: from one of the ticked cameras, the page's when it is one.
    var sound = clipBox.elements.sound;
    var wanted = sound.value || sound.dataset.wanted || "";
    sound.innerHTML = ticked.map(function (id) {
      var cam = cameraById(id);
      return "<option value='" + id + "'>" + escape(cam ? cam.camera_id : id) + "</option>";
    }).join("");
    if (ticked.indexOf(wanted) !== -1) { sound.value = wanted; }
    var said = document.getElementById("clip-sound-said");
    var heard = cameraById(sound.value);
    said.textContent = (heard && span && heard.starts_at > span[0]) ? "silent until " + timeOfDay(heard.starts_at) : "";
    if (!ticked.length) { wrong = wrong || "Tick at least one camera."; }
    make.disabled = !!wrong;
    if (wrong && !lengthBox.textContent) { lengthBox.textContent = wrong; }
    var says = document.getElementById("clip-said");
    says.textContent = wrong || (ticked.length + " camera" + (ticked.length === 1 ? "" : "s") + ", " + (clipBox.elements.layout.value === "focus" ? "Focus" : "Grid") + ": one file, 1280 wide, each camera cut from its own moment. It renders on the media worker and lands on the case's Clips tab.");
  }

  function spell(seconds) {
    var whole = Math.round(seconds), h = Math.floor(whole / 3600), m = Math.floor((whole % 3600) / 60), s = whole % 60;
    if (h) { return h + " h" + (m ? " " + m + " min" : ""); }
    if (m) { return m + " min" + (s ? " " + s + " s" : ""); }
    return s + " s";
  }

  clipBox.addEventListener("input", function () { refreshClipBox(); });
  clipBox.addEventListener("change", function () { refreshClipBox(); });
  document.getElementById("clip-cancel").addEventListener("click", closeClipBox);

  // The tiles: dragged to reorder, or Large to bring one to the front.
  var draggedClip = null;
  var clipCams = document.getElementById("clip-cams");
  clipCams.addEventListener("click", function (event) {
    var large = event.target.closest(".large");
    if (!large) { return; }
    event.preventDefault();
    var tile = large.closest(".clip-cam");
    clipCams.insertBefore(tile, clipCams.firstChild);
    refreshClipBox();
  });
  clipCams.addEventListener("dragstart", function (event) {
    var tile = event.target.closest(".clip-cam");
    if (!tile) { return; }
    draggedClip = tile;
    event.dataTransfer.effectAllowed = "move";
    try { event.dataTransfer.setData("text/plain", tile.dataset.camera); } catch (ignored) { /* an old browser */ }
  });
  clipCams.addEventListener("dragover", function (event) {
    var tile = event.target.closest(".clip-cam");
    if (draggedClip && tile && tile !== draggedClip) { event.preventDefault(); tile.classList.add("over"); }
  });
  clipCams.addEventListener("dragleave", function (event) {
    var tile = event.target.closest(".clip-cam");
    if (tile) { tile.classList.remove("over"); }
  });
  clipCams.addEventListener("drop", function (event) {
    var tile = event.target.closest(".clip-cam");
    if (!draggedClip || !tile || tile === draggedClip) { return; }
    event.preventDefault();
    tile.classList.remove("over");
    var after = Array.prototype.indexOf.call(clipCams.children, draggedClip) < Array.prototype.indexOf.call(clipCams.children, tile);
    clipCams.insertBefore(draggedClip, after ? tile.nextSibling : tile);
    draggedClip = null;
    refreshClipBox();
  });
  clipCams.addEventListener("dragend", function () { draggedClip = null; });

  clipBox.addEventListener("submit", function (event) {
    event.preventDefault();
    var span = clipSpan();
    if (span === null) { window.UI.toast(S.incident.has_clock ? "Times of day, hh:mm:ss." : "Minutes and seconds, m:ss.", { problem: true }); return; }
    var body = {
      from: span[0].toFixed(2),
      until: span[1].toFixed(2),
      cameras: tickedCameras(),
      sound: clipBox.elements.sound.value,
      layout: clipBox.elements.layout.value,
      burn_clock: clipBox.elements.burn_clock.checked,
      burn_ids: clipBox.elements.burn_ids.checked,
      title: clipBox.elements.title.value,
      way: clipBox.dataset.way || (clipBox.elements.event.value ? "event" : "strip")
    };
    var make = document.getElementById("clip-make");
    make.disabled = true;
    fetch(clipBox.elements.event.value ? C.eventClip + clipBox.elements.event.value + "/clip" : C.spanClip, {
      method: "POST",
      headers: { "X-CSRFToken": cookie("csrftoken"), "Content-Type": "application/json" },
      body: JSON.stringify(body)
    }).then(function (answer) { return answer.json().then(function (said) { return { ok: answer.ok, said: said }; }); })
      .then(function (got) {
        make.disabled = false;
        if (!got.ok) { window.UI.toast(got.said.error || "That did not work.", { problem: true }); return; }
        closeClipBox();
        hideBand();
        if (got.said.said) { window.UI.toast(got.said.said); }
        if (got.said.state) { take(got.said.state); }
        showTab("chronology");
      })
      .catch(function () { make.disabled = false; window.UI.toast("That did not work.", { problem: true }); });
  });

  // The picture: the strip drawn on a canvas from the same rows, in the light
  // palette whatever the theme, at twice the screen's resolution.
  function download(blob, name) {
    var url = URL.createObjectURL(blob);
    var link = document.createElement("a");
    link.href = url;
    link.download = name;
    document.body.appendChild(link);
    link.click();
    link.remove();
    window.setTimeout(function () { URL.revokeObjectURL(url); }, 5000);
  }

  function exportWith(url) {
    // The memo's export (chapter 3): asked for with a POST, nothing in it;
    // the chronology figure is drawn by the server (Phase 8 chapter 12).
    var form = new FormData();
    return fetch(url, { method: "POST", headers: { "X-CSRFToken": cookie("csrftoken") }, body: form })
      .then(function (answer) {
        if (!answer.ok) { window.UI.toast("The export did not work.", { problem: true }); return null; }
        var name = (answer.headers.get("Content-Disposition") || "").match(/filename="?([^";]+)"?/);
        return answer.blob().then(function (got) { download(got, name ? name[1] : "chronology"); });
      });
  }


  // The Cameras tab ----------------------------------------------------------------------

  function placeControls(cam) {
    var html = "";
    if (cam.has_clock) { html += "<button type='button' class='tiny' data-act='place' data-how='clock' data-camera='" + cam.id + "'>From its clock</button> "; }
    if (cam.file_time && S.incident.has_clock) { html += "<button type='button' class='tiny' data-act='place' data-how='file' data-camera='" + cam.id + "' title='The file says " + quoted(cam.file_time) + "'>From its file</button> "; }
    // From its path file (v1.240.0): an in-car unit's file carries its own clock.
    if (cam.path_time) { html += "<button type='button' class='tiny' data-act='place' data-how='path' data-camera='" + cam.id + "' title='Its path file says " + quoted(cam.path_time) + "'>From its path file</button> "; }
    if (S.incident.sound_match) {
      var others = placedCameras().filter(function (one) { return one.id !== cam.id && one.synced; });
      if (others.length) {
        html += "<span class='inc-match'><select data-against='" + cam.id + "' class='small'>";
        others.forEach(function (one) { html += "<option value='" + one.id + "'>" + escape(one.camera_id) + "</option>"; });
        html += "</select> <button type='button' class='tiny' data-act='match' data-camera='" + cam.id + "'>Match the sound</button></span> ";
      }
    }
    // Sync by hand (v1.255.0) in place of the four nudges (-1 s, -0.1, +0.1,
    // +1 s), which saved at each press and said nothing of which way was which.
    var canHand = cam.starts_at !== null && cam.placed && cam.media_url;
    html += "<button type='button' class='tiny' data-act='hand' data-camera='" + cam.id + "'" + (canHand ? " title='Put it beside another camera and move it Earlier or Later until the two agree'" : " disabled title='Sync it another way first; then it can be moved by hand beside another camera'") + ">Sync by hand</button> ";
    html += "<button type='button' class='tiny' data-act='type' data-camera='" + cam.id + "'>Type a time</button> ";
    // Read the clock again (v1.101.0): the engine reads the frames afresh.
    html += "<button type='button' class='tiny' data-act='read-clock' data-camera='" + cam.id + "'" + (cam.clock_reading ? " disabled" : "") +
      " title='Ask the assistant to read the clock burned into the picture again'>" + (cam.clock_reading ? "Reading the clock..." : "Read the clock again") + "</button>";
    return html;
  }

  function matchLine(cam) {
    var m = cam.match;
    if (!m || !m.state) { return ""; }
    var against = cameraById(m.against);
    var name = against ? against.camera_id : "another camera";
    if (m.state === "queued" || m.state === "running") { return "<div class='small muted'>Matching the sound against " + escape(name) + "; about a minute.</div>"; }
    if (m.state === "failed") { return "<div class='small muted'>No match: " + escape(m.reason || "the sounds did not line up") + ".</div>"; }
    if (m.state === "done") {
      var words = "The sound lines up " + (m.lag >= 0 ? "" : "−") + Math.abs(m.lag).toFixed(1) + " s " + (m.lag >= 0 ? "after" : "before") + " " + escape(name) + " starts";
      if (cam.placed === "sound") { return "<div class='small muted'>" + words + "; placed by it" + (m.surety === "clear" ? ", within a minute of the file's own time" : m.surety === "likely" ? ", near the file's own time" : "") + ".</div>"; }
      // Unclear (v1.183.0): found over the whole recording with no known
      // time to search near, or not clearly near it; never applied by the app.
      return "<div class='small'><span class='pill warn small'>Unclear match</span> " + words + (m.surety === "unclear" && !cam.file_time ? ", found with no file time to search near" : ", but not clearly") + ". <button type='button' class='tiny' data-act='place' data-how='match' data-camera='" + cam.id + "'>Use it anyway</button></div>";
    }
    return "";
  }

  // One sitting (Phase 8 chapter 9): how much of the incident the assistant
  // can hold at once, one block per camera, and a sentence for the zone.
  function minutesWords(seconds) {
    var minutes = Math.round((seconds || 0) / 60);
    return minutes >= 60 ? Math.floor(minutes / 60) + " h " + (minutes % 60) + " min" : minutes + " min";
  }

  function sittingHtml(T, adding) {
    if (!T || !T.on) { return ""; }
    // The bar is the sitting: a full bar is one sitting, and the blocks are
    // each camera's share of what is read, drawn to the bar's scale.
    var fill = Math.min(1, T.share);
    var blocks = "";
    function block(tokens, cls, title) {
      var width = T.need > 0 ? Math.max(0.4, tokens / T.need * 100) : 0;
      blocks += "<i class='" + cls + "' style='flex: 0 0 " + width.toFixed(2) + "%' title='" + title + "'></i>";
    }
    T.cameras.forEach(function (cam) {
      block(cam.tokens, cam.read === "words" ? "words" : "", escape(cam.name) + ", " + minutesWords(cam.seconds) +
        (cam.read === "words" ? ", read by words alone" : ", what was said and what it showed") + (cam.pinned ? ", pinned" : ""));
    });
    (T.adding || []).forEach(function (one) {
      block(one.tokens, "adding", escape(one.name) + ", " + minutesWords(one.seconds) + ", being added");
    });
    var html = "<div class='sitting " + escape(T.zone) + "' id='" + (adding ? "add-sitting-box" : "sitting-box") + "'>" +
      "<div class='small' style='font-weight: 600'>How much the assistant can hold at once</div>" +
      "<div class='row' style='gap: 8px; align-items: baseline; flex-wrap: wrap'><span class='figure'>" + escape(T.figure) + "</span><span class='muted small'>" + escape(T.sources) + "</span></div>" +
      "<div class='bar'><div class='blocks' style='width: " + (fill * 100).toFixed(2) + "%'>" + blocks + "</div>" +
      (T.share < 1 ? "<span class='line' style='left: calc(100% - 2px)'></span>" : "") + "</div>" +
      "<div class='row muted small' style='justify-content: space-between; gap: 8px'><span>Each block is one camera; the longest is the widest.</span><span>" + escape(T.capacity_words) + "</span></div>";
    if (T.zone === "over") {
      html += "<div class='legend'><span><i></i> what was said and what it showed</span><span><i class='words'></i> what was said, words alone</span></div>";
    }
    html += "<div class='small' style='line-height: 1.45'>" + escape(T.sentence) + "</div>";
    if (!adding && T.words_alone && T.words_alone.length) {
      html += "<div class='alone'><div class='muted small' style='text-transform: uppercase; letter-spacing: .04em'>Read by words alone</div>";
      T.cameras.filter(function (cam) { return cam.read === "words"; }).forEach(function (cam) {
        html += "<div class='cam'><span><b>" + escape(cam.name) + "</b> <span class='muted small'>" + minutesWords(cam.seconds) + "</span></span>" +
          "<button type='button' class='tiny' data-pin='" + cam.id + "' title='Keep this camera in the sitting with what it showed; the next longest camera moves to words alone instead'>Always read what it showed</button></div>";
      });
      html += "<div class='muted small'>Pinning a camera keeps its picture in the sitting; the next longest camera moves to words alone instead.</div></div>";
    }
    if (!adding && T.pinned && T.pinned.length) {
      html += "<div class='muted small' style='margin-top: 4px'>Pinned: " + T.cameras.filter(function (cam) { return cam.pinned; }).map(function (cam) {
        return escape(cam.name) + " <button type='button' class='tiny ghost' data-unpin='" + cam.id + "'>Read it like the others</button>";
      }).join(", ") + "</div>";
    }
    return html + "</div>";
  }

  function sittingLine() {
    var T = S.sitting;
    if (!T || !T.on) { return ""; }
    if (T.words_alone && T.words_alone.length) {
      return "Answers from everything said on " + T.count + " cameras and what " + T.shown + " of them showed; " + T.words_alone.length + " camera" + (T.words_alone.length === 1 ? "" : "s") + " by words alone.";
    }
    return "Answers from everything said on " + T.count + " camera" + (T.count === 1 ? "" : "s") + " and what " + (T.count === 1 ? "it" : "they") + " showed.";
  }

  function drawCameras() {
    var box = document.getElementById("panel-cameras");
    var html = "<p class='lead' style='margin: 0 0 8px'>" + S.incident.count + " camera" + (S.incident.count === 1 ? "" : "s") + ". " + escape(S.incident.placed_words) + ".</p>";
    html += sittingHtml(S.sitting, false);
    html += "<table class='tbl inc-cameras'><thead><tr><th>Camera</th><th>Starts at</th><th>Placed</th><th></th></tr></thead><tbody>";
    S.cameras.forEach(function (cam) {
      var placed = cam.starts_at !== null && cam.placed;
      html += "<tr data-row='" + cam.id + "'" + (cam.synced ? "" : " class='unsynced'") + "><td><b style='color: " + cam.colour + "'>" + escape(cam.camera_id) + "</b><div class='muted small'>" + escape(cam.title) + "</div>" +
        (cam.clock ? "<div class='small'><span class='pill " + escape(cam.clock_tone) + " small'>" + escape(cam.clock) + "</span></div>" : "") +
        (cam.file_time ? "<div class='muted small'>the file says " + escape(cam.file_time) + "</div>" : "") + "</td>" +
        "<td class='mono'>" + (placed ? timeOfDay(cam.starts_at) : "") + "</td>" +
        "<td><span class='pill " + escape(cam.placed_tone) + " small'>" + escape(cam.placed_words) + "</span>" +
        (cam.placed_by && cam.synced ? "<div class='muted small'>by " + escape(cam.placed_by) + "</div>" : "") + matchLine(cam) + "</td>" +
        "<td class='acts'><button type='button' class='tiny' data-act='sync-open' data-camera='" + cam.id + "' title='This camera on the Sync sheet'>Sync</button> " +
        (placed && !cam.on_wall ? "<button type='button' class='tiny' data-swap='" + cam.id + "'>Swap in</button> " : "") +
        "<a class='tiny btn ghost' href='" + escape(cam.viewer_url) + "'>Open</a> " +
        "<button type='button' class='tiny ghost danger' data-act='remove' data-camera='" + cam.id + "'>Remove</button></td></tr>";
    });
    html += "</tbody></table>";
    html += "<div class='row actions' style='margin-top: 10px; gap: 6px'><button type='button' class='small' id='add-cameras'>Add cameras</button>" +
      "<button type='button' class='small ghost' id='rename-incident'>Rename incident</button><span class='grow'></span>" +
      "<button type='button' class='small ghost danger' id='delete-incident'>Delete incident</button></div>";
    box.innerHTML = html;
    var pending = S.cameras.some(function (cam) { return cam.clock_reading || (cam.match && (cam.match.state === "queued" || cam.match.state === "running")); });
    window.clearTimeout(pollTimer);
    if (pending) { askLater(); }
  }

  // The whole state, drawn by take(); not while the tab is hidden (v1.134.0).
  function refresh() {
    window.clearTimeout(pollTimer);
    busySince = 0;
    window.UI.whenVisible().then(function () { return fetch(C.state); })
      .then(function (answer) { return answer.json(); }).then(take)
      .catch(function () { pollTimer = window.setTimeout(refresh, 6000); });
  }

  // While something is at work (a proposal run, the memo, a clip rendering,
  // a match, a clock read) the page asks only whether it still is
  // (v1.134.0): `?what=busy` is a small answer every three seconds, where
  // the whole state drew every tab again each time. The whole state comes
  // back when busy turns false, and every 30 s meanwhile in case something
  // landed without ending the work. An app that does not know the question
  // (a 400, or an answer without `busy`) is asked for the whole state as before.
  var busySince = 0;
  function askLater() {
    window.clearTimeout(pollTimer);
    pollTimer = window.setTimeout(askIfBusy, 3000);
  }
  function askIfBusy() {
    if (!busySince) { busySince = Date.now(); }
    else if (Date.now() - busySince >= 30000) { refresh(); return; }
    window.UI.whenVisible().then(function () { return fetch(C.state + "?what=busy"); })
      .then(function (answer) { return answer.ok ? answer.json() : null; })
      .then(function (said) {
        if (said && said.cameras) { busySince = 0; take(said); return; }
        if (!said || typeof said.busy !== "boolean" || !said.busy) { refresh(); return; }
        askLater();
      })
      .catch(function () { pollTimer = window.setTimeout(askIfBusy, 6000); });
  }

  function flashRow(id) {
    // A camera's row, or a Chronology row (the latter never lit before v1.81.0).
    var row = document.querySelector("[data-row='" + id + "'], tr[data-event='" + id + "'], .tl-ev[data-event='" + id + "']");
    if (row) { row.classList.add("match-here"); row.scrollIntoView({ block: "nearest" }); window.setTimeout(function () { row.classList.remove("match-here"); }, 2000); }
  }

  document.getElementById("panel-cameras").addEventListener("click", function (event) {
    var swap = event.target.closest("[data-swap]");
    if (swap) { swapIn(swap.dataset.swap); return; }
    var pin = event.target.closest("[data-pin]");
    if (pin) { post({ action: "pin", camera: pin.dataset.pin }); return; }
    var unpin = event.target.closest("[data-unpin]");
    if (unpin) { post({ action: "unpin", camera: unpin.dataset.unpin }); return; }
    var button = event.target.closest("[data-act]");
    if (button) {
      var cam = cameraById(button.dataset.camera);
      var act = button.dataset.act;
      if (act === "sync-open") { openSync(cam.id); }
      else if (act === "place") { post({ action: "place", camera: cam.id, how: button.dataset.how }); }
      else if (act === "read-clock") { post({ action: "read_clock", camera: cam.id }); }
      else if (act === "listen") { listen(cam); }
      else if (act === "hand") { openHand(cam.id); }
      else if (act === "type") {
        window.UI.prompt({ title: "When does " + cam.camera_id + " start?", body: S.incident.has_clock ? "A time of day, hh:mm:ss, by the cameras' clocks." : "Minutes and seconds from the first camera, m:ss.", ok: "Sync" }).then(function (text) {
          if (!text) { return; }
          var at = parseWhen(text);
          if (at === null) { window.UI.toast("That is not a time.", { problem: true }); return; }
          post({ action: "place", camera: cam.id, how: "hand", starts_at: at.toFixed(2) });
        });
      } else if (act === "match") {
        var pick = document.querySelector("select[data-against='" + cam.id + "']");
        post({ action: "match", camera: cam.id, against: pick ? pick.value : "" });
      } else if (act === "remove") {
        window.UI.confirm({ title: "Remove " + cam.camera_id + " from this incident?", body: "The recording stays in the case; only its place here goes.", ok: "Remove" }).then(function (yes) { if (yes) { post({ action: "remove", camera: cam.id }); } });
      }
      return;
    }
    if (event.target.closest("#add-cameras")) { openTray(); return; }
    if (event.target.closest("#rename-incident")) {
      window.UI.prompt({ title: "Rename this incident", body: "", ok: "Rename", value: S.incident.name }).then(function (name) {
        if (name) { post({ action: "rename", name: name }).then(function () { document.getElementById("inc-title").firstChild.textContent = S.incident.name + " "; }); }
      });
      return;
    }
    if (event.target.closest("#delete-incident")) {
      window.UI.confirm({ title: "Delete this incident?", body: "Its placements and events go; no recording is deleted.", ok: "Delete incident", danger: true }).then(function (yes) { if (yes) { post({ action: "delete" }); } });
    }
  });

  // The Details tab ----------------------------------------------------------------------

  function drawDetails() {
    var box = document.getElementById("panel-details");
    var I = S.incident;
    var html = "<dl class='kv'>";
    html += "<dt>Incident</dt><dd>" + escape(I.name) + "</dd>";
    html += "<dt>Made</dt><dd>" + (I.created_by ? "by " + escape(I.created_by) + ", " : "") + dateWords(I.created) + (I.how === "offer" ? ", from the case page's offer" : (I.how === "chronology" ? ", from the case's chronology" : (I.how === "strip" ? ", built on the Incidents tab" : (I.how === "map" ? ", from the Map tab's circle" : ", with New incident")))) + "</dd>";
    // From the case's chronology (Phase 10 chapter 2, v1.167.0): where it
    // came from, and each addition from the chronology since.
    var F = I.from_chronology || {};
    if (F.span) {
      // Built on the Incidents tab (Phase 12 chapter 9, v1.201.0): the span the person set.
      html += "<dt>" + (F.made ? (I.how === "strip" || I.how === "map" ? "Span set" : "From") : "Chronology") + "</dt><dd>" + (F.made ? (I.how === "strip" || I.how === "map" ? "while building, " : "the case's chronology, ") + escape(F.made) : "added to from the case's chronology, " + escape(F.span)) + (F.url ? " <a class='small' href='" + escape(F.url) + "'>Open there</a>" : "") + "</dd>";
      (F.changes || []).forEach(function (c) { html += "<dt>Changed</dt><dd>" + escape(c.words) + (c.at ? ", " + dateWords(c.at) : "") + "</dd>"; });
    }
    html += "<dt>Clock</dt><dd>" + (I.has_clock ? "the time of day on " + escape(I.clock_date) + ", from the first camera placed from a checked clock" : "no camera clock; times count from the first camera") + "</dd>";
    html += "<dt>Span</dt><dd>" + escape(I.span_words) + "</dd>";
    html += "<dt>Cameras</dt><dd>" + I.count + ", " + escape(I.placed_words) + "</dd>";
    html += "<dt>Events</dt><dd>" + keptEvents().length + "</dd>";
    if (C.role === "admin" && S.memo && S.memo.state === "done") {
      html += "<dt>Memo</dt><dd>written on " + S.memo.events_count + " events from an incident record of " + S.memo.record_lines + " lines (" + escape((S.memo.cameras_used || []).concat(S.memo.cameras_transcript_only || []).join(", ") || "no camera") + ")</dd>";
    }
    html += "</dl><h3 style='font-size: var(--t-body); margin: 14px 0 6px'>Each camera's stamp</h3><dl class='kv'>";
    S.cameras.forEach(function (cam) {
      html += "<dt>" + escape(cam.camera_id) + "</dt><dd>" + (cam.clock ? escape(cam.clock) : "no stamp read") + (cam.file_time ? "; the file says " + escape(cam.file_time) : "") + "</dd>";
    });
    html += "</dl>";
    // Reports (Phase 12 chapter 11, v1.213.0): the comparisons against this
    // incident with their counts, the documents about it, and the doors to
    // the case's Documents tab. The Report tab, Add the report and the
    // Comparison layer left with v1.212.0; the documents live on the shelf.
    if (I.documents_on && I.reports) {
      html += reportsHtml(I.reports);
    }
    box.innerHTML = html;
  }

  function reportsHtml(R) {
    var html = "<h3 style='font-size: var(--t-body); margin: 14px 0 6px'>Reports</h3>";
    if (R.compared && R.compared.length) {
      html += "<ul class='plain reports-line'>" + R.compared.map(function (one) {
        var state = one.state === "done" ? escape(one.words) : (one.state === "failed" ? "did not finish" : "running");
        return "<li><b>" + escape(one.title) + "</b> compared with this incident: " + state +
          (one.stale ? " <span class='pill small warn' title='Compare again to refresh'>" + escape(one.stale) + "</span>" : "") +
          " <a class='cite' href='" + escape(one.url) + "'>Open the comparison</a></li>";
      }).join("") + "</ul>";
    } else {
      html += "<p class='muted small' style='margin: 0 0 6px'>No report has been compared with this incident yet.</p>";
    }
    if (R.about && R.about.length) {
      html += "<p class='muted small' style='margin: 0 0 6px'>About this incident: " + R.about.map(function (one) { return "<a href='" + escape(one.url) + "'>" + escape(one.title) + "</a>"; }).join(", ") + ".</p>";
    }
    html += "<p class='small' style='margin: 0'><a href='" + escape(R.shelf_url) + "'>The case's documents</a>" +
      (R.on ? " &middot; <a href='" + escape(R.compare_url) + "' id='compare-a-report'>Compare a report with this incident &rsaquo;</a>" : "") + "</p>";
    return html;
  }

  // Tabs ------------------------------------------------------------------------------------

  var twoPanels = false;
  function showTab(name) {
    if (layerStack.length) { closeLayers(); }
    Array.prototype.forEach.call(document.querySelectorAll(".inc-work .tab"), function (tab) { tab.classList.toggle("on", tab.dataset.panel === name); });
    ["chronology", "memo", "cameras", "details", "map"].forEach(function (one) { var panel = document.getElementById("panel-" + one); if (panel) { panel.hidden = one !== name && !(twoPanels && one === "memo"); } });
    if (name === "chronology") { currentEventId = null; markCurrentEvent(now()); }
  }
  Array.prototype.forEach.call(document.querySelectorAll(".inc-work .tab"), function (tab) {
    tab.addEventListener("click", function () { showTab(tab.dataset.panel); });
  });

  // The Event card (Phase 8 chapter 11): what the page knows, and which
  // actions an event gets from where its card was opened.
  if (window.EVENT_CARD) {
    window.EVENT_CARD.setup({
      time: timeOfDay,
      seek: function (at, ev) { seek(at); if (ev) { showCameraOf(ev); } },
      find: eventById,
      restsOn: restsOnHtml,
      clipsUrl: function () { return S.incident.clips_url; },
      acts: function (ev, from) {
        var acts = [];
        if (ev.proposed) {
          var busy = !!(S.proposals && S.proposals.busy);
          acts.push({ words: "Accept", primary: true, disabled: busy, title: busy ? STILL_PROPOSING : "", act: function () { post({ action: "event_accept", event: ev.id }); } });
          acts.push({ words: "Dismiss", disabled: busy, title: busy ? STILL_PROPOSING : "", act: function () { post({ action: "event_dismiss", event: ev.id }); } });
          if (from !== "row") { acts.push({ words: "Go to the proposal", act: function () { openLayer("proposals"); flashRow(ev.id); } }); }
          return acts;
        }
        acts.push({ words: "Edit", act: function () { openEventBox(ev); } });
        if (ev.source !== "note") {
          acts.push({ words: ev.note ? "Edit the note" : "Add a note", act: function () { noteOnEvent(ev); } });
        }
        if (mayClip(ev)) { acts.push({ words: "Clip this event", act: function () { openClipBox(ev); } }); }
        else if (S.incident.clips) { acts.push({ words: "Clip this event", disabled: true, title: "Sync a camera first" }); }
        // Where the event lands on its video (v1.207.0): the recording's page at that second.
        if (ev.video_url) { acts.push({ words: "Open the recording", href: ev.video_url, title: ev.video_words ? ev.video_words + " into " + (ev.camera_name || "the camera") + "'s video" : "" }); }
        (ev.others || []).forEach(function (m) { if (m.video_url) { acts.push({ words: "Open " + m.camera_name, href: m.video_url, title: m.video_words ? m.video_words + " into " + m.camera_name + "'s video" : "" }); } });
        if (!ev.video_url && ev.source === "note" && ev.line_url) { acts.push({ words: "Open the line", href: ev.line_url }); }
        acts.push({ words: "Remove", danger: true, act: function () { askToRemove(ev); } });
        if (from !== "row") { acts.push({ words: "Go to the row", act: function () { goToRow(ev.id); } }); }
        return acts;
      }
    });
  }

  // What Gideon's drawer calls (Phase 7 chapter 5): a citation seeks every
  // camera; + event opens the event box at the moment with the line filled.
  window.INCIDENT_PAGE = {
    seek: function (at) { seek(at); if (!playing) { play(); } },
    // One sitting (Phase 8 chapter 9): what Gideon reads, for the drawer's head.
    sittingLine: sittingLine,
    addEvent: function (at, line, note) { openEventBox({ at: at, text: line || "", note: note || "", source: "person" }); },
    refresh: function () { refresh(); }
  };

  // Go ---------------------------------------------------------------------------------------

  // Two panels (Phase 8 chapter 1): from a very wide window, the Memo beside
  // the Chronology; the choice is the browser's, per person.
  var twoButton = document.getElementById("two-panels");
  var veryWide = window.matchMedia ? window.matchMedia("(min-width: 3840px)") : null;
  function drawTwo() {
    if (!twoButton) { return; }
    var wide = !!(veryWide && veryWide.matches);
    twoButton.hidden = !wide;
    twoPanels = wide && (function () { try { return window.localStorage.getItem("inc-two") === "yes"; } catch (ignored) { return false; } }());
    document.querySelector(".inc-work").classList.toggle("two", twoPanels);
    twoButton.classList.toggle("on", twoPanels);
    showTab(currentTab());
  }
  if (twoButton) {
    twoButton.addEventListener("click", function () {
      try { window.localStorage.setItem("inc-two", twoPanels ? "no" : "yes"); } catch (ignored) { /* forgotten */ }
      drawTwo();
    });
    if (veryWide && veryWide.addEventListener) { veryWide.addEventListener("change", drawTwo); }
  }

  // The strip's foot keeps clear of the Ask Gideon button (v1.82.0): the
  // button is fixed to the window's corner, so the foot's right end is padded
  // by the button's width and margin whenever the button is on the page.
  function clearTheCorner() {
    var button = document.getElementById("gideon-open");
    var strip = document.querySelector(".inc-strip");
    if (!strip) { return; }
    var free = button && !button.hidden && button.offsetWidth ? button.offsetWidth + 28 : 0;
    strip.style.setProperty("--corner", free + "px");
  }
  clearTheCorner();
  window.addEventListener("resize", clearTheCorner);

  take(S);
  showTab(C.openTab || (placedCameras().length ? "chronology" : "cameras"));
  drawTwo();
  seek(moment);
  if (eventWords) { openEventBox({ at: moment, text: eventWords, source: "words" }); }
  // A search hit opens the memo at a paragraph (Phase 7 chapter 3).
  if (C.openTab === "memo" && C.para !== "") { lightParagraph(document.getElementById("panel-memo"), parseInt(C.para, 10)); }

  // Sync, one control (Phase 6 chapter 5) --------------------------------------------------
  //
  // One sheet with every camera: its clock as read from the picture, its
  // place, who synced it, a tick and its controls. Sync all has the app do
  // the rounds on every camera not yet synced; Sync ticked on the ticked
  // ones. A camera the app could not sync says why and shows what to do.
  var syncOpenRow = null;
  var syncSaid = "";
  var syncAnchor = null;
  function openSync(cameraId) {
    syncOpenRow = cameraId || null;
    syncSaid = "";
    drawSync();
    openLayer("sync");
    if (cameraId) {
      var row = syncBox.querySelector("[data-sync-row='" + cameraId + "']");
      if (row) { row.scrollIntoView({ block: "nearest" }); }
    }
  }
  function closeSync() { if (layerStack[layerStack.length - 1] === "sync") { closeLayer(); } }
  function tickedSync() {
    return Array.prototype.map.call(syncBox.querySelectorAll("input[name='sync-tick']:checked"), function (box) { return box.value; });
  }
  function drawSync() {
    if (!syncBox) { return; }
    var ticked = tickedSync();
    var cams = wallCameras().concat(parkedCameras());
    var synced = cams.filter(function (cam) { return cam.synced; }).length;
    var html = "<div class='row' style='gap: 8px; align-items: center; flex-wrap: wrap'>" +
      "<span class='eyebrow'>Sync</span>" +
      "<span class='small grow'>" + synced + " of " + cams.length + " synced. " + escape(syncSaid) + "</span>" +
      "<button type='button' class='small primary' id='sync-all' title='The app tries each camera not yet synced: its clock, then its path file, then the sound against a camera in step, then asks for a hand'>Sync all</button>" +
      "<button type='button' class='small' id='sync-ticked' title='The rounds on the ticked cameras, synced or not'" + (ticked.length ? "" : " disabled") + ">Sync ticked</button>" +
      "<button type='button' class='small ghost' id='sync-close'>Done</button></div>";
    // Check the clocks and Sync ticked by the sound (v1.129.3).
    var unconfirmed = cams.filter(function (cam) { return cam.has_picture !== false && !cam.clock_checked; });
    var reading = cams.filter(function (cam) { return cam.clock_reading; }).length;
    var anchors = cams.filter(function (cam) { return cam.synced; });
    html += "<div class='row small' style='gap: 8px; align-items: center; flex-wrap: wrap; margin-top: 6px'>" +
      (unconfirmed.length ? "<button type='button' class='tiny' id='check-clocks'" + (reading ? " disabled" : "") +
        " title='Read every unconfirmed clock again, one after another; each camera is placed from what is read'>" +
        (reading ? "Reading " + reading + " clock" + (reading === 1 ? "" : "s") + "..." : "Check the clocks (" + unconfirmed.length + ")") + "</button>" : "") +
      (S.incident.sound_match && anchors.length ? "<span class='inc-match'>" +
        "<button type='button' class='tiny' id='sync-ticked-sound'" + (ticked.length ? "" : " disabled") + " title='Match every ticked camera by its sound against the camera chosen here'>Sync ticked by the sound against</button> " +
        "<select id='sync-anchor' class='small' aria-label='The camera to match against'>" +
        anchors.map(function (one) { return "<option value='" + one.id + "'" + (one.id === syncAnchor ? " selected" : "") + ">" + escape(one.camera_id) + "</option>"; }).join("") +
        "</select></span>" : "") +
      "</div>";
    // One card per camera (v1.129.2): the name and where it stands, then
    // the clock and who placed it, then the controls when it needs a hand.
    html += "<div class='inc-sync-list'>";
    cams.forEach(function (cam) {
      var open = !cam.synced || cam.id === syncOpenRow;
      html += "<div class='inc-sync-card" + (cam.synced ? "" : " unsynced") + "' data-sync-row='" + cam.id + "'>" +
        "<div class='name'><input type='checkbox' name='sync-tick' value='" + cam.id + "'" + (ticked.indexOf(cam.id) !== -1 ? " checked" : "") + " aria-label='Tick " + quoted(cam.camera_id) + "'> " +
        "<b style='color: " + cam.colour + "'>" + escape(cam.camera_id) + "</b><span class='muted small grow'>" + escape(cam.title) + "</span>" +
        "<span class='pill " + escape(cam.placed_tone) + " small'>" + escape(cam.placed_words) + "</span>" + suretyPill(cam) + "</div>" +
        "<div class='facts'>" +
        (cam.clock ? "<span class='pill " + escape(cam.clock_tone) + " small'>" + escape(cam.clock) + "</span>" : "<span class='muted small'>" + (cam.has_clock ? "" : "no clock in the picture" + (cam.path_time ? "; its path file says " + escape(cam.path_time) : "")) + "</span>") +
        (cam.placed_by && cam.synced ? "<span class='muted small'>by " + escape(cam.placed_by) + "</span>" : "") +
        (open ? "" : "<span class='grow'></span><button type='button' class='tiny ghost' data-act='sync-open' data-camera='" + cam.id + "'>More</button>") +
        "</div>" +
        (cam.needs_hand ? "<div class='small problem'>Needs a hand: " + escape(cam.needs_hand) + ".</div>" : "") +
        (cam.placed === "clock_unchecked" ? "<div class='small'>Read once: listen to a moment two cameras hear. <button type='button' class='tiny' data-act='listen' data-camera='" + cam.id + "'>Listen</button></div>" : "") +
        matchLine(cam) +
        (open ? "<div class='inc-place-box'>" + placeControls(cam) + "</div>" : "") +
        "</div>";
    });
    html += "</div>";
    syncBox.innerHTML = html;
  }
  // Listen: the first moment this camera and a synced camera run together,
  // played with the sound from the other one.
  function listen(cam) {
    var partner = null;
    placedCameras().forEach(function (one) {
      if (one.id === cam.id || !one.synced) { return; }
      if (one.starts_at < cam.starts_at + cam.length && one.ends_at > cam.starts_at && (!partner || one.starts_at < partner.starts_at)) { partner = one; }
    });
    if (!partner) { window.UI.toast("No synced camera runs at the same time.", { problem: true }); return; }
    if (!cam.on_wall) { swapIn(cam.id, false); }
    seek(Math.max(cam.starts_at, partner.starts_at));
    setSound(partner.id);
    play();
  }
  // The layer's hidden, not the box's: since chapter 1 made Sync a layer the
  // box itself is never hidden (v1.75.1, from the walk).
  document.getElementById("sync-open").addEventListener("click", function () { if (!layerOf("sync") || layerOf("sync").hidden) { openSync(null); } else { closeSync(); } });
  syncBox.addEventListener("change", function (event) {
    if (event.target.id === "sync-anchor") { syncAnchor = event.target.value; }
  });
  syncBox.addEventListener("click", function (event) {
    if (event.target.closest("#sync-close")) { closeSync(); return; }
    if (event.target.closest("#sync-all") || event.target.closest("#sync-ticked")) {
      var fields = { action: "sync_all" };
      if (event.target.closest("#sync-ticked")) { fields.cameras = tickedSync(); }
      syncSaid = "Syncing...";
      drawSync();
      post(fields).then(function (got) { if (got.ok) { syncSaid = got.said.said || ""; drawSync(); } });
      return;
    }
    if (event.target.closest("input[name='sync-tick']")) { drawSync(); return; }
    if (event.target.closest("#check-clocks")) {
      syncSaid = "Reading the clocks...";
      drawSync();
      post({ action: "check_clocks" }).then(function (got) { syncSaid = got.ok ? (got.said.said || "") : (got.said.error || ""); drawSync(); });
      return;
    }
    if (event.target.closest("#sync-ticked-sound")) {
      var anchorPick = syncBox.querySelector("#sync-anchor");
      syncAnchor = anchorPick ? anchorPick.value : null;
      syncSaid = "Matching the sound...";
      drawSync();
      post({ action: "sync_all", cameras: tickedSync(), how: "sound", against: syncAnchor || "" }).then(function (got) { syncSaid = got.ok ? (got.said.said || "") : (got.said.error || ""); drawSync(); });
      return;
    }
    var button = event.target.closest("[data-act]");
    if (!button) { return; }
    var cam = cameraById(button.dataset.camera);
    if (!cam) { return; }
    var act = button.dataset.act;
    if (act === "sync-open") { syncOpenRow = cam.id; drawSync(); }
    else if (act === "place") { post({ action: "place", camera: cam.id, how: button.dataset.how }); }
    else if (act === "read-clock") { post({ action: "read_clock", camera: cam.id }); }
    else if (act === "listen") { listen(cam); }
    else if (act === "hand") { openHand(cam.id); }
    else if (act === "type") {
      window.UI.prompt({ title: "When does " + cam.camera_id + " start?", body: S.incident.has_clock ? "A time of day, hh:mm:ss, by the cameras' clocks." : "Minutes and seconds from the first camera, m:ss.", ok: "Sync" }).then(function (text) {
        if (!text) { return; }
        var at = parseWhen(text);
        if (at === null) { window.UI.toast("That is not a time.", { problem: true }); return; }
        post({ action: "place", camera: cam.id, how: "hand", starts_at: at.toFixed(2) });
      });
    } else if (act === "match") {
      var pick = syncBox.querySelector("select[data-against='" + cam.id + "']");
      post({ action: "match", camera: cam.id, against: pick ? pick.value : "" });
    }
  });

  // Sync by hand (Phase 13 chapter 10, v1.255.0) -----------------------------------------
  //
  // A camera a second out is put right by eye and ear, and until now the page
  // gave that four small buttons behind More, each saved at its press, with
  // no word of which way was which and nothing to judge the move against.
  // Sync on a camera's tile now opens this: the camera beside another that
  // runs at the same time, a few seconds going round and round, the sound of
  // each drawn one above the other, Earlier and Later in words, and the move
  // only tried until Keep is pressed. Nothing is saved before Keep; Close,
  // Escape or Put it back leave the camera where it was.

  // The stretch of the Incident clock on which both cameras run.
  function bothRun(a, b) {
    return [Math.max(a.starts_at, b.starts_at), Math.min(a.starts_at + a.length, b.starts_at + b.length)];
  }
  // The cameras this one can be put beside: synced or not, with a picture,
  // running at the same time for two seconds or more. A camera already in
  // step comes first, since that is the one to trust.
  function besideOf(cam) {
    return placedCameras().filter(function (one) {
      if (one.id === cam.id || !one.media_url) { return false; }
      var both = bothRun(cam, one);
      return both[1] - both[0] >= 2;
    }).sort(function (a, b) { return (b.synced ? 1 : 0) - (a.synced ? 1 : 0); });
  }
  // The middle of the loop for a moment: the moment itself, kept far enough
  // from either end of the stretch both cameras run.
  function centreFor(at) {
    var stays = cameraById(byHand.against), moving = cameraById(byHand.id);
    if (!stays || !moving) { return at; }
    var both = bothRun(stays, moving), half = byHand.len / 2;
    if (both[1] - both[0] <= byHand.len) { return (both[0] + both[1]) / 2; }
    return Math.max(both[0] + half, Math.min(both[1] - half, at));
  }
  function loopOf() { return [byHand.centre - byHand.len / 2, byHand.centre + byHand.len / 2]; }
  // Seconds in plain words: 1 s, 0.3 s, 0.05 s.
  function secondsWords(amount) {
    return String(Math.round(Math.abs(amount) * 100) / 100) + " s";
  }

  function openHand(id) {
    var cam = cameraById(id);
    if (!cam || !handBox) { return; }
    if (byHand && byHand.id === id) { return; }
    if (byHand) { closeHand(false); }
    // A move tried under another camera's picture is settled first; one
    // tried under this camera's own comes into the box as its try.
    var carried = tries[id];
    delete tries[id];
    if (notKeptYet("opening Sync by hand")) { if (carried) { tries[id] = carried; } return; }
    if (carried) { cam.starts_at = carried.from; }
    // Not placed yet, or no picture: the sheet has the ways to sync it.
    if (cam.starts_at === null || !cam.placed || !cam.media_url) { if (carried) { drawFeet(); drawStrip(); tick(); } openSync(id); return; }
    var others = besideOf(cam);
    if (!others.length) {
      window.UI.toast("No other camera runs at the same time as " + cam.camera_id + ", so there is nothing to put it beside.", { problem: true });
      if (carried) { drawFeet(); drawStrip(); tick(); }
      openSync(id);
      return;
    }
    // The camera being watched is the one to put it beside, when it can be.
    var watched = [focusCamera, soundCamera].filter(function (one) { return one && one !== id && others.some(function (other) { return other.id === one; }); })[0];
    if (playing) { pause(); }
    byHand = {
      id: id, against: watched || others[0].id, from: cam.starts_at, shift: 0, len: 6, centre: 0, sharpAt: null,
      ears: earsWanted, keeping: false,
      layoutWas: layout, zoomWas: zoom, soundWas: soundCamera, pinnedWas: soundPinned
    };
    // The two side by side, whatever the layout was, and the strip close in.
    layout = "side";
    if (layoutBox) { layoutBox.value = "side"; layoutBox.disabled = true; }
    zoom = 20;
    panFrom = null;
    panned = false;
    markZoom();
    byHand.centre = centreFor(now());
    shapes = {};
    shapeAsked = {};
    drawWall();
    hearBoth();
    sayWhoIsHeard();
    drawHand();
    if (carried && carried.shift) { byHand.shift = carried.shift; applyHand(); }
    var loop = loopOf();
    if (now() < loop[0] || now() > loop[1]) { seek(loop[0]); }
    drawStrip();
    loadShapes();
    tick();
    // Thirty times a second, by a timer and not by the browser's own frame
    // call, which stops whenever the page is not the one in front.
    window.clearInterval(handTimer);
    handTimer = window.setInterval(handFrame, 33);
    handBox.scrollIntoView({ block: "nearest" });
  }

  // Close it. What was tried and not kept goes, and the page says so.
  function closeHand(kept) {
    if (!byHand) { return; }
    var was = byHand, cam = cameraById(was.id);
    var lost = !kept && was.shift !== 0;
    if (cam && !kept) {
      cam.starts_at = was.from;
      if (players[was.id]) { players[was.id].cam = cam; }
    }
    dropHand(false);
    if (lost && cam) { window.UI.toast("Not kept: " + cam.camera_id + " is where it was."); }
  }

  // The page as it was before: the layout, the strip's zoom, the sound. A
  // fresh state that has lost one of the two cameras calls this from take(),
  // which redraws the page itself.
  function dropHand(redrawn) {
    var was = byHand;
    if (!was) { return; }
    if (playing) { pause(); }
    byHand = null;
    holding = null;
    dragging = null;
    shapeDrag = null;
    window.clearInterval(handTimer);
    layout = was.layoutWas;
    if (layoutBox) { layoutBox.disabled = false; layoutBox.value = layout; }
    zoom = was.zoomWas;
    panFrom = null;
    panned = false;
    markZoom();
    soundCamera = was.soundWas;
    soundPinned = was.pinnedWas;
    Object.keys(players).forEach(function (id) { if (players[id].video) { toEar(players[id].video, 0); } });
    handBox.hidden = true;
    handBox.innerHTML = "";
    shapes = {};
    shapeAsked = {};
    if (redrawn) { return; }
    drawWall();
    drawSoundChoice();
    drawStrip();
    tick();
  }

  // One camera to one ear (the browser's own sound graph). A picture that
  // was never sent to an ear plays in the middle already and is left alone,
  // so a browser without the graph loses nothing.
  function toEar(video, pan) {
    try {
      var one = ears ? ears.of.get(video) : null;
      if (!one) {
        if (!pan) { return true; }
        if (!ears) {
          var Kind = window.AudioContext || window.webkitAudioContext;
          if (!Kind) { return false; }
          ears = { context: new Kind(), of: new WeakMap() };
        }
        one = { source: ears.context.createMediaElementSource(video), panner: ears.context.createStereoPanner() };
        one.source.connect(one.panner);
        one.panner.connect(ears.context.destination);
        ears.of.set(video, one);
      }
      one.panner.pan.value = pan;
      if (ears.context.state === "suspended") { ears.context.resume(); }
      return true;
    } catch (ignored) { return false; }
  }

  // Both cameras are heard: together, or the one that stays in the left ear
  // and the one being moved in the right.
  function hearBoth() {
    if (!byHand) { return; }
    [byHand.against, byHand.id].forEach(function (id, index) {
      var entry = players[id];
      if (!entry) { return; }
      if (entry.video) {
        entry.video.muted = false;
        if (!toEar(entry.video, byHand.ears ? (index ? 1 : -1) : 0) && byHand.ears) {
          byHand.ears = false;
          earsWanted = false;
          window.UI.toast("This browser cannot send a camera to one ear; both are heard together.", { problem: true });
          var box = handBox.querySelector("[data-hand='ears']");
          if (box) { box.checked = false; }
        }
      }
      entry.tile.classList.add("sound");
      var speaker = entry.tile.querySelector(".snd use");
      if (speaker) { speaker.setAttribute("href", "#i-sound"); }
    });
  }

  // The box under the two pictures.
  function drawHand() {
    var moving = cameraById(byHand.id), stays = cameraById(byHand.against);
    if (!moving || !stays) { return; }
    var others = besideOf(moving);
    var picker = "<select data-hand='against' class='small' title='The camera to judge it against: it stays where it is'>";
    others.forEach(function (one) { picker += "<option value='" + one.id + "'" + (one.id === stays.id ? " selected" : "") + ">" + escape(one.camera_id) + (one.synced ? "" : " (not synced)") + "</option>"; });
    picker += "</select>";
    var name = escape(moving.camera_id), other = escape(stays.camera_id);
    handBox.innerHTML =
      "<div class='hand-head'><span class='eyebrow'>Sync by hand</span> <b>" + name + "</b> <span class='small muted'>beside</span> " + picker +
      "<span class='grow'></span><button type='button' class='tiny ghost' data-hand='other' title='Its clock, its path file, the sound match, a typed time'>Other ways to sync it</button>" +
      "<button type='button' class='tiny' data-hand='close' title='Close. What was tried and not kept goes (Escape)'>Close</button></div>" +
      "<div class='hand-shapes' id='hand-shapes'>" +
      "<div class='shape' style='--speaker: " + escape(stays.colour) + "'><span class='who small'><span class='dot'></span>" + other + "</span><canvas data-shape='" + stays.id + "' height='44'></canvas><span class='none small muted' hidden>No sound picture for this camera.</span></div>" +
      "<div class='shape move' style='--speaker: " + escape(moving.colour) + "' title='Drag it sideways until its peaks sit under the ones above'><span class='who small'><span class='dot'></span>" + name + "</span><canvas data-shape='" + moving.id + "' height='44'></canvas><span class='none small muted' hidden>No sound picture for this camera.</span></div>" +
      "<span class='hand-now' id='hand-now'></span></div>" +
      "<div class='hand-row'>" +
      "<button type='button' class='small primary' data-hand='play' title='Play these few seconds over and over (Space)'>Play it round and round</button>" +
      "<span class='lens' role='group' aria-label='How long the loop is'><button type='button' class='tiny' data-hand='len' data-len='3'>3 s</button><button type='button' class='tiny' data-hand='len' data-len='6'>6 s</button><button type='button' class='tiny' data-hand='len' data-len='10'>10 s</button></span>" +
      "<span class='small muted'>around <span class='mono' id='hand-around'></span></span>" +
      "<button type='button' class='tiny' data-hand='sharp' data-way='-1' title='A door, a shout, a radio breaking in: the sharp sound before this one on " + other + "'>Sharp sound before</button>" +
      "<button type='button' class='tiny' data-hand='sharp' data-way='1' title='A door, a shout, a radio breaking in: the next sharp sound on " + other + "'>Next sharp sound</button>" +
      "<label class='small check' title='With headphones: " + other + " in the left ear, " + name + " in the right. In step, a sound is heard once, in the middle'><input type='checkbox' data-hand='ears'" + (byHand.ears ? " checked" : "") + "> One camera in each ear</label></div>" +
      "<div class='hand-row hand-move'>" +
      "<p class='small ask'>Does " + name + " show the moment <b>after</b> " + other + " does? Bring it <b>Earlier</b>. Does it show it <b>before</b>? Move it <b>Later</b>.</p>" +
      "<span class='group'><span class='eyebrow'>Earlier</span><button type='button' class='small' data-hand='by' data-by='-1' title='A whole second earlier (Shift and [)'>1 s</button><button type='button' class='small' data-hand='by' data-by='-0.1' title='A tenth of a second earlier ([)'>0.1 s</button></span>" +
      "<span class='group'><span class='eyebrow'>Later</span><button type='button' class='small' data-hand='by' data-by='0.1' title='A tenth of a second later (])'>0.1 s</button><button type='button' class='small' data-hand='by' data-by='1' title='A whole second later (Shift and ])'>1 s</button></span></div>" +
      "<div class='hand-row hand-foot'><p class='small grow' id='hand-said'></p>" +
      "<button type='button' class='small primary' data-hand='keep' title='Save where it is now. It will read Synced by hand'>Keep</button>" +
      "<button type='button' class='small' data-hand='back' title='Back to where it is kept; nothing is saved'>Put it back</button>" +
      "<button type='button' class='small ghost' data-hand='clock' title='Try it where its own clock puts it'>Back to its clock</button></div>";
    handBox.hidden = false;
    drawHandSaid();
    drawShapes();
  }

  // What the box says of the move, and which of its buttons can be pressed.
  function drawHandSaid() {
    if (!byHand || handBox.hidden) { return; }
    var moving = cameraById(byHand.id);
    var said = document.getElementById("hand-said");
    if (!moving || !said) { return; }
    var name = escape(moving.camera_id), tried = Math.abs(byHand.shift) > 0.004;
    var words = tried
      ? "<b>" + secondsWords(byHand.shift) + " " + (byHand.shift < 0 ? "earlier" : "later") + "</b> than where it is kept. " + name + " starts at <span class='mono'>" + timeFine(moving.starts_at) + "</span>; it was at <span class='mono'>" + timeFine(byHand.from) + "</span>. <b>Tried, not kept yet.</b>"
      : name + " is where it is kept: it starts at <span class='mono'>" + timeFine(moving.starts_at) + "</span>.";
    var atClock = moving.clock_at !== null && moving.clock_at !== undefined;
    if (atClock) {
      var off = moving.starts_at - moving.clock_at;
      words += Math.abs(off) < 0.05 ? " That is where its own clock puts it." : " That is " + secondsWords(off) + " " + (off < 0 ? "earlier" : "later") + " than where its own clock puts it.";
    }
    said.innerHTML = words;
    var around = document.getElementById("hand-around");
    if (around) { around.textContent = timeFine(byHand.centre); }
    var keep = handBox.querySelector("[data-hand='keep']"), back = handBox.querySelector("[data-hand='back']"), clock = handBox.querySelector("[data-hand='clock']");
    if (keep) { keep.disabled = !tried || byHand.keeping; }
    if (back) { back.disabled = !tried || byHand.keeping; }
    if (clock) { clock.hidden = !atClock; clock.disabled = !atClock || Math.abs(moving.starts_at - moving.clock_at) < 0.005 || byHand.keeping; }
    Array.prototype.forEach.call(handBox.querySelectorAll("[data-hand='len']"), function (one) { one.classList.toggle("on", parseFloat(one.dataset.len) === byHand.len); });
  }

  // Try a move: nothing is saved. The camera's start is moved on the page
  // only, so its picture, its bar and its sound picture all show the try.
  function moveHand(by) {
    if (!byHand || byHand.keeping) { return; }
    byHand.shift += by;
    applyHand();
  }
  function applyHand() {
    var moving = cameraById(byHand.id), stays = cameraById(byHand.against);
    if (!moving || !stays) { return; }
    byHand.shift = Math.round(byHand.shift * 100) / 100;
    var was = moving.starts_at;
    moving.starts_at = Math.round((byHand.from + byHand.shift) * 100) / 100;
    var both = bothRun(stays, moving);
    if (both[1] - both[0] < 2) {
      // Moved so far the two no longer run together: the move is not taken.
      moving.starts_at = was;
      byHand.shift = Math.round((was - byHand.from) * 100) / 100;
      window.UI.toast("That far, " + moving.camera_id + " and " + stays.camera_id + " would not run at the same time.", { problem: true });
      return;
    }
    var entry = players[byHand.id];
    if (entry) {
      entry.cam = moving;
      // Running, the picture goes straight to its new place; left to drift
      // back into step it would take a second, which is the very thing judged.
      if (playing && entry.video) { entry.video.currentTime = Math.max(0, now() - moving.starts_at); }
    }
    byHand.centre = centreFor(byHand.centre);
    drawStrip();
    drawHandSaid();
    loadShapes();
    drawShapes();
    tick();
  }

  // The sound pictures: a few seconds of each camera's sound, fetched in the
  // camera's own seconds with room either side, so a try slides the lower
  // one without asking again until it passes what was fetched.
  function loadShapes() {
    if (!byHand) { return; }
    var loop = loopOf();
    [[byHand.against, 1], [byHand.id, 5]].forEach(function (pair) {
      var cam = cameraById(pair[0]);
      if (!cam) { return; }
      var from = loop[0] - cam.starts_at, to = from + byHand.len;
      var have = shapes[cam.id];
      if (have && (have.none || (have.from <= from && have.from + have.length >= to))) { return; }
      var asked = shapeAsked[cam.id];
      if (asked && asked.from <= from && asked.from + asked.length >= to) { return; }
      var want = { from: Math.round((from - pair[1]) * 100) / 100, length: Math.min(30, byHand.len + pair[1] * 2) };
      shapeAsked[cam.id] = want;
      fetch(C.lines + cam.id + "/sound?from=" + want.from + "&length=" + want.length)
        .then(function (answer) { return answer.ok ? answer.json() : null; })
        .catch(function () { return null; })
        .then(function (got) {
          if (shapeAsked[cam.id] === want) { delete shapeAsked[cam.id]; }
          if (!got || !byHand) { return; }
          shapes[cam.id] = got.none ? { none: true } : { from: got.from, length: got.length, per: got.per_second, levels: got.levels };
          drawShapes();
        });
    });
  }
  function drawShapes() {
    if (!byHand || handBox.hidden) { return; }
    var loop = loopOf();
    Array.prototype.forEach.call(handBox.querySelectorAll("canvas[data-shape]"), function (canvas) {
      var cam = cameraById(canvas.dataset.shape), shape = shapes[canvas.dataset.shape];
      var none = canvas.parentNode.querySelector(".none");
      if (none) { none.hidden = !(shape && shape.none); }
      var wide = canvas.clientWidth, high = canvas.clientHeight;
      if (!cam || !wide || !high) { return; }
      var scale = window.devicePixelRatio || 1;
      if (canvas.width !== Math.round(wide * scale)) { canvas.width = Math.round(wide * scale); canvas.height = Math.round(high * scale); }
      var pen = canvas.getContext("2d");
      pen.setTransform(scale, 0, 0, scale, 0, 0);
      pen.clearRect(0, 0, wide, high);
      if (!shape || shape.none) { return; }
      pen.fillStyle = window.getComputedStyle(canvas).color;
      var middle = high / 2;
      for (var x = 0; x < wide; x += 1) {
        // The loudest of the hundredths that fall on this column.
        var low = Math.floor((loop[0] + (x / wide) * byHand.len - cam.starts_at - shape.from) * shape.per);
        var next = Math.floor((loop[0] + ((x + 1) / wide) * byHand.len - cam.starts_at - shape.from) * shape.per);
        var level = 0;
        for (var at = low; at <= Math.max(low, next - 1); at += 1) { if (at >= 0 && at < shape.levels.length && shape.levels[at] > level) { level = shape.levels[at]; } }
        var half = Math.max(0.5, (level / 255) * (middle - 1));
        pen.fillRect(x, middle - half, 1, half * 2);
      }
      // The sharp sound gone to, marked on the camera that stays.
      if (byHand.sharpAt !== null && cam.id === byHand.against && byHand.sharpAt >= loop[0] && byHand.sharpAt <= loop[1]) {
        pen.globalAlpha = 0.55;
        pen.fillRect(((byHand.sharpAt - loop[0]) / byHand.len) * wide, 0, 1, high);
        pen.globalAlpha = 1;
      }
    });
  }

  // The sharp sound before or after: found on the camera that stays, since
  // that is the one the other is brought to.
  function toSharp(way) {
    var stays = cameraById(byHand.against), moving = cameraById(byHand.id);
    if (!stays || !moving) { return; }
    var here = byHand.sharpAt !== null && Math.abs(byHand.sharpAt - byHand.centre) <= byHand.len / 2 ? byHand.sharpAt : byHand.centre;
    fetch(C.lines + stays.id + "/sound?from=" + (here - stays.starts_at).toFixed(2) + "&sharp=" + (way > 0 ? "next" : "before"))
      .then(function (answer) { return answer.ok ? answer.json() : null; })
      .catch(function () { return null; })
      .then(function (got) {
        if (!byHand || byHand.against !== stays.id) { return; }
        if (!got) { window.UI.toast("The app did not answer. Try again.", { problem: true }); return; }
        if (got.none) { window.UI.toast("There is no sound picture for " + stays.camera_id + ", so its sharp sounds cannot be found."); return; }
        var both = bothRun(stays, moving);
        var found = (got.sharp || []).map(function (one) { return stays.starts_at + one; }).filter(function (at) {
          return at >= both[0] && at <= both[1] && (way > 0 ? at > here + 0.3 : at < here - 0.3);
        });
        if (!found.length) {
          window.UI.toast(way > 0 ? "No sharp sound in the three minutes after this." : "No sharp sound in the three minutes before this.");
          return;
        }
        byHand.sharpAt = way > 0 ? found[0] : found[found.length - 1];
        byHand.centre = centreFor(byHand.sharpAt);
        seek(loopOf()[0]);
        drawHandSaid();
        loadShapes();
        drawShapes();
      });
  }

  // Thirty times a second while the box is open: the loop goes round, the
  // two pictures are held close, and the line on the sound pictures moves.
  function handFrame() {
    if (!byHand) { window.clearInterval(handTimer); return; }
    var loop = loopOf();
    if (holding !== null) {
      // The loop has gone back to its start: the clock waits there until
      // both pictures have found the place, so they set off together.
      var ready = [byHand.id, byHand.against].every(function (id) {
        var video = players[id] && players[id].video;
        return !video || (!video.seeking && video.readyState >= 2);
      });
      if (ready || performance.now() - heldSince > 1500) {
        holding = null;
        anchorMoment = loop[0];
        anchorNow = performance.now();
        tick();
      }
    } else if (playing && !scrub) {
      var m = now();
      if (m >= loop[1] || m < loop[0] - 0.05) {
        anchorMoment = loop[0];
        anchorNow = performance.now();
        holding = loop[0];
        heldSince = performance.now();
        tick();
      } else {
        Object.keys(players).forEach(function (id) { follow(players[id], m); });
      }
    } else if (!playing && !scrub) {
      // Standing still and stepped outside the loop: the loop comes along.
      var at = now();
      if (at < loop[0] - 0.01 || at > loop[1] + 0.01) {
        byHand.centre = centreFor(at);
        loop = loopOf();
        drawHandSaid();
        loadShapes();
        drawShapes();
      }
    }
    var line = document.getElementById("hand-now"), first = handBox.querySelector("canvas[data-shape]");
    if (line && first) {
      var part = Math.max(0, Math.min(1, (now() - loop[0]) / byHand.len));
      line.style.left = (first.offsetLeft + part * first.clientWidth) + "px";
    }
    var words = playing ? "Pause" : "Play it round and round";
    if (words !== handPlayWords) {
      handPlayWords = words;
      var button = handBox.querySelector("[data-hand='play']");
      if (button) { button.textContent = words; }
    }
  }

  function keepHand() {
    var moving = cameraById(byHand.id);
    if (!moving || byHand.keeping || Math.abs(byHand.shift) < 0.005) { return; }
    // A start that is not a number is never posted (the guard the nudges had).
    if (!isFinite(moving.starts_at)) { return; }
    var shift = byHand.shift, name = moving.camera_id;
    // Tried where its own clock puts it: kept as From its clock, which it is.
    var atClock = moving.clock_at !== null && moving.clock_at !== undefined && Math.abs(moving.starts_at - moving.clock_at) < 0.005;
    byHand.keeping = true;
    drawHandSaid();
    post(atClock ? { action: "place", camera: moving.id, how: "clock" } : { action: "place", camera: moving.id, how: "hand", starts_at: moving.starts_at.toFixed(2) }).then(function (got) {
      if (!byHand) { return; }
      if (!got.ok) { byHand.keeping = false; applyHand(); return; }
      closeHand(true);
      window.UI.toast(name + " kept " + secondsWords(shift) + " " + (shift < 0 ? "earlier" : "later") + ". It reads " + (atClock ? "From its clock" : "Synced by hand") + ".");
    });
  }

  if (handBox) {
    handBox.addEventListener("click", function (event) {
      var button = event.target.closest("button[data-hand]");
      if (!button || !byHand) { return; }
      var what = button.dataset.hand;
      if (what === "close") { closeHand(false); }
      else if (what === "other") { openSync(byHand.id); }
      else if (what === "play") { if (playing) { pause(); } else { play(); } }
      else if (what === "len") {
        byHand.len = parseFloat(button.dataset.len) || 6;
        byHand.centre = centreFor(byHand.centre);
        if (now() < loopOf()[0] || now() > loopOf()[1]) { seek(loopOf()[0]); }
        drawHandSaid();
        loadShapes();
        drawShapes();
      }
      else if (what === "sharp") { toSharp(parseFloat(button.dataset.way) || 1); }
      else if (what === "by") { moveHand(parseFloat(button.dataset.by) || 0); }
      else if (what === "keep") { keepHand(); }
      else if (what === "back") { byHand.shift = 0; applyHand(); }
      else if (what === "clock") {
        var moving = cameraById(byHand.id);
        if (moving && moving.clock_at !== null && moving.clock_at !== undefined) { byHand.shift = moving.clock_at - byHand.from; applyHand(); }
      }
    });
    handBox.addEventListener("change", function (event) {
      if (!byHand) { return; }
      var what = event.target.dataset ? event.target.dataset.hand : "";
      if (what === "ears") {
        byHand.ears = earsWanted = event.target.checked;
        hearBoth();
        // The tick lets go of the keys, so Space and the brackets still work.
        event.target.blur();
      } else if (what === "against") {
        byHand.against = event.target.value;
        byHand.sharpAt = null;
        shapes = {};
        shapeAsked = {};
        byHand.centre = centreFor(now());
        drawWall();
        hearBoth();
        sayWhoIsHeard();
        drawHand();
        if (now() < loopOf()[0] || now() > loopOf()[1]) { seek(loopOf()[0]); }
        drawStrip();
        loadShapes();
        tick();
      }
    });
    // The lower sound picture is dragged sideways: the try, to a hundredth.
    handBox.addEventListener("pointerdown", function (event) {
      var canvas = event.target.closest(".shape.move canvas");
      if (!canvas || !byHand || byHand.keeping || event.button !== 0) { return; }
      shapeDrag = { startX: event.clientX, shift: byHand.shift, perPixel: byHand.len / Math.max(1, canvas.clientWidth) };
      handBox.setPointerCapture(event.pointerId);
      handBox.classList.add("dragging");
      event.preventDefault();
    });
    handBox.addEventListener("pointermove", function (event) {
      if (!shapeDrag || !byHand) { return; }
      byHand.shift = shapeDrag.shift + (event.clientX - shapeDrag.startX) * shapeDrag.perPixel;
      applyHand();
    });
    var letGoOfShape = function () { shapeDrag = null; handBox.classList.remove("dragging"); };
    handBox.addEventListener("pointerup", letGoOfShape);
    handBox.addEventListener("pointercancel", letGoOfShape);
    window.addEventListener("resize", function () { if (byHand) { drawShapes(); } });
  }

  // The clip track (Phase 8 chapter 5, after Phase 6 chapter 5's ruler drag):
  // drag across it and the clip box opens with that span; a press seeks; a
  // hand over it shows a guide line down the lanes. Escape cancels a drag.
  var banding = null;
  function hideBand() { if (band) { band.hidden = true; } }
  function showBand(a, b) {
    if (!band) { return; }
    var shown = view();
    var low = Math.min(a, b), high = Math.max(a, b);
    band.style.left = percent(low, shown);
    band.style.width = (Math.max(0, Math.min(100, ((high - shown[0]) / (shown[1] - shown[0])) * 100)) - parseFloat(band.style.left)) + "%";
    band.hidden = false;
  }
  function trackAt(clientX) {
    var box = clipTrack.getBoundingClientRect();
    var shown = view();
    return shown[0] + Math.max(0, Math.min(1, (clientX - box.left) / box.width)) * (shown[1] - shown[0]);
  }
  function moveGuide(clientX) {
    if (!stripGuide) { return; }
    var box = strip.getBoundingClientRect();
    stripGuide.style.left = (clientX - box.left) + "px";
    stripGuide.hidden = false;
  }
  if (clipTrack) {
    if (!S.incident.clips) {
      clipTrack.classList.add("off");
      clipTrackWords.textContent = "Clips are off for this office";
      document.getElementById("clip-track-other").hidden = true;
    }
    clipTrack.addEventListener("mousedown", function (event) {
      if (event.button !== 0 || !S.incident.clips || marking) { return; }
      if (notKeptYet("making a clip")) { return; }
      banding = { startX: event.clientX, from: trackAt(event.clientX), to: null };
      clipTrack.classList.add("dragging");
      event.preventDefault();
    });
    clipTrack.addEventListener("mousemove", function (event) {
      moveGuide(event.clientX);
      if (banding || marking || !S.incident.clips) { return; }
      var at = trackAt(event.clientX);
      clipTag.textContent = timeOfDay(at);
      var box = clipTrack.getBoundingClientRect();
      clipTag.style.left = (event.clientX - box.left) + "px";
      clipTag.hidden = false;
    });
    clipTrack.addEventListener("mouseleave", function () {
      if (stripGuide) { stripGuide.hidden = true; }
      if (!banding && !marking) { clipTag.hidden = true; }
    });
    document.addEventListener("mousemove", function (event) {
      if (!banding) { return; }
      banding.to = trackAt(event.clientX);
      if (Math.abs(event.clientX - banding.startX) > 3) {
        var low = Math.min(banding.from, banding.to), high = Math.max(banding.from, banding.to);
        showBand(low, high);
        moveGuide(event.clientX);
        clipTrackWords.textContent = "Dragging: release to set the end";
        clipTag.textContent = timeOfDay(low) + " to " + timeOfDay(high) + " · " + elapsed(high - low);
        var box = clipTrack.getBoundingClientRect();
        clipTag.style.left = Math.max(0, Math.min(box.width - 150, event.clientX - box.left)) + "px";
        clipTag.hidden = false;
      }
    });
    document.addEventListener("mouseup", function () {
      if (!banding) { return; }
      var done = banding;
      banding = null;
      clipTrack.classList.remove("dragging");
      clipTrackWords.textContent = "Drag across here to make a clip";
      clipTag.hidden = true;
      if (stripGuide) { stripGuide.hidden = true; }
      if (done.to === null || Math.abs(done.to - done.from) < 1) { hideBand(); seek(done.from); return; }
      var range = span();
      var low = Math.max(range[0], Math.min(done.from, done.to)), high = Math.min(range[1], Math.max(done.from, done.to));
      showBand(low, high);
      openClipBox({ id: "", at: low, until: high, text: "", way: "strip" });
    });
    document.addEventListener("keydown", function (event) {
      if (event.key === "Escape" && banding) {
        banding = null;
        clipTrack.classList.remove("dragging");
        clipTrackWords.textContent = "Drag across here to make a clip";
        clipTag.hidden = true;
        hideBand();
      }
    });
  }

  // Find (Phase 7 chapter 3) ------------------------------------------------------------------
  //
  // The box in the panel's head: the synced cameras' words, the events and
  // the memo, asked for as the person types; every hit a moment, and a press
  // seeks every camera there and brings the camera it was heard on to the
  // front with the sound. Never logged, never stored.
  var findBox = document.getElementById("find");
  var findHits = document.getElementById("find-hits");
  var findTimer = null;
  var findList = [];
  var findCurrent = -1;
  function lightParagraph(panel, index) {
    if (!panel || isNaN(index)) { return; }
    var blocks = panel.querySelectorAll("p, h3");
    var block = blocks[index];
    if (!block) { return; }
    block.classList.add("lit");
    block.scrollIntoView({ block: "center" });
    window.setTimeout(function () { block.classList.remove("lit"); }, 3000);
  }
  function drawFind(got) {
    findList = got.hits || [];
    findCurrent = -1;
    if (!findBox.value.trim()) { findHits.innerHTML = ""; if (layerStack[layerStack.length - 1] === "find") { closeLayer(); } return; }
    var head = findList.length + " moment" + (findList.length === 1 ? "" : "s") + " for \u201c" + escape(findBox.value.trim()) + "\u201d" +
      (got.skipped ? " <span class='muted'>(" + got.skipped + " camera" + (got.skipped === 1 ? "" : "s") + " not synced " + (got.skipped === 1 ? "is" : "are") + " not searched)</span>" : "");
    var html = "<p class='small muted find-head'>" + head + "</p>";
    // The exact hits come first; the close ones (v1.97.0), a word's other
    // form or near spelling, follow under their own line.
    var closeSaid = false;
    findList.forEach(function (one, n) {
      if (one.close && !closeSaid) {
        closeSaid = true;
        html += "<p class='small muted inc-find-close'>Close matches" + (got.also && got.also.length ? ", also looked for: " + escape(got.also.join(", ")) : "") + "</p>";
      }
      var cam = one.camera ? cameraById(one.camera) : null;
      var onCamera = one.kind === "words" || one.kind === "seen";
      var who = onCamera ? "<span class='dot' style='--speaker: " + (cam ? cam.colour : "var(--muted)") + "'></span>" + escape(one.camera_id) : escape(one.who);
      var where = one.kind === "words" ? "Said on " + escape(one.camera_id) + (one.who ? ", " + escape(one.who) : "")
        : one.kind === "seen" ? "Seen on " + escape(one.camera_id)
        : one.kind === "event" ? "An event on the chronology"
        : one.kind === "note" ? "The office's note on a line of " + escape(one.camera_id)
        : "The memo";
      html += "<div class='inc-find-hit" + (one.close ? " close" : "") + "' data-n='" + n + "'>" +
        "<span class='t mono'>" + (one.at === null ? "" : timeOfDay(one.at)) + "</span>" +
        "<span class='who small'>" + who + (one.kind === "words" && one.who ? " <span class='muted'>" + escape(one.who) + "</span>" : "") + "</span>" +
        "<span class='grow'>" + one.html + "<div class='muted small'>" + where + "</div></span>" +
        (onCamera ? "<button type='button' class='tiny ghost' data-find-event='" + n + "' title='An event at this moment, with the line filled'>E</button>" : "") +
        "</div>";
    });
    findHits.innerHTML = html;
    var title = document.getElementById("find-title");
    if (title) { title.textContent = findList.length + " moment" + (findList.length === 1 ? "" : "s") + " for \u201c" + findBox.value.trim() + "\u201d"; }
    if (layerStack[layerStack.length - 1] !== "find") { openLayer("find"); }
  }
  function goToHit(n) {
    var one = findList[n];
    if (!one) { return; }
    findCurrent = n;
    Array.prototype.forEach.call(findHits.querySelectorAll(".inc-find-hit"), function (row) { row.classList.toggle("on", parseInt(row.dataset.n, 10) === n); });
    if (one.at !== null && one.at !== undefined) { seek(one.at); }
    if ((one.kind === "words" || one.kind === "note" || one.kind === "seen") && one.camera && cameraById(one.camera)) {
      if (layout === "focus") { setFocus(one.camera); }
      else {
        var entry = players[one.camera];
        if (entry && entry.tile && entry.tile.scrollIntoView) { entry.tile.scrollIntoView({ block: "nearest" }); }
        setSound(one.camera);
      }
    } else if (one.kind === "event") {
      showTab("chronology");
      if (one.event) { showCameraOf(eventById(one.event)); flashRow(one.event); }
    } else if (one.kind === "memo") {
      showTab("memo");
      lightParagraph(document.getElementById("panel-memo"), one.para);
    }
  }
  if (findBox && findHits) {
    findBox.addEventListener("input", function () {
      window.clearTimeout(findTimer);
      var asked = findBox.value.trim();
      if (asked.length < 2) { findHits.innerHTML = ""; findList = []; if (layerStack[layerStack.length - 1] === "find") { closeLayer(); } return; }
      findTimer = window.setTimeout(function () {
        fetch(C.find, {
          method: "POST", credentials: "same-origin",
          headers: { "Content-Type": "application/json", "X-CSRFToken": cookie("csrftoken") },
          body: JSON.stringify({ q: asked })
        })
          .then(function (answer) { return answer.ok ? answer.json() : { hits: [] }; })
          .then(drawFind)
          .catch(function () { /* the next keystroke asks again */ });
      }, 300);
    });
    findBox.addEventListener("keydown", function (event) {
      if (event.key === "Escape") { findBox.blur(); if (layerStack[layerStack.length - 1] === "find") { closeLayer(); } else { findBox.value = ""; findHits.innerHTML = ""; findList = []; } return; }
      if (event.key === "Enter") {
        event.preventDefault();
        if (!findList.length) { return; }
        var next = event.shiftKey ? (findCurrent <= 0 ? findList.length - 1 : findCurrent - 1) : (findCurrent + 1) % findList.length;
        goToHit(next);
        var row = findHits.querySelector(".inc-find-hit.on");
        if (row) { row.scrollIntoView({ block: "nearest" }); }
      }
    });
    findHits.addEventListener("click", function (event) {
      var add = event.target.closest("[data-find-event]");
      if (add) {
        var one = findList[parseInt(add.dataset.findEvent, 10)];
        if (one) { seek(one.at); openEventBox({ at: one.at, text: one.text, source: one.kind === "seen" ? "camera" : "words", camera: one.camera }); }
        return;
      }
      var row = event.target.closest(".inc-find-hit");
      if (row) { goToHit(parseInt(row.dataset.n, 10)); }
    });
  }

  // The Incident clock, published for the map pane (Phase 12 chapter 5):
  // map.js on this page reads the moment from here each tick, as the time
  // of day in seconds, and a press on the map seeks this clock rather than
  // its own. Nothing else on the page uses it. Without a clock on the
  // Incident the moment is null and the map keeps its own.
  window.IncidentClock = {
    now: function () { return S.incident.has_clock ? S.incident.clock_zero + now() : null; },
    seek: function (timeOfDaySeconds) { if (S.incident.has_clock) { seek(timeOfDaySeconds - S.incident.clock_zero); } },
    play: function () { if (!playing) { play(); } },
    pause: function () { if (playing) { pause(); } },
    playing: function () { return playing; },
    focus: function (recordingId) {
      // The map knows cameras by their recordings; the wall by the incident's own ids.
      var cam = null;
      for (var i = 0; i < S.cameras.length; i += 1) { if (S.cameras[i].recording === recordingId) { cam = S.cameras[i]; } }
      if (cam && players[cam.id]) { setFocus(cam.id); }
    },
    date: function () { return S.incident.clock_date || ""; }
  };
})();

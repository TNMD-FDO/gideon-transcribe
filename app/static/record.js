// The Record page: record from the microphone, send the sound to the server
// as it goes, and wait for the finished transcript.
//
// The browser encodes the sound (Opus in WebM) and hands it to the upload
// sidecar as an upload of unknown length: each piece is appended as the
// recorder produces it, so a page that dies loses at most the last few
// seconds. Nothing rougher than the finished transcript is ever shown: the
// page records, then says where the recording stands until the viewer opens.

(function () {
  "use strict";

  var page = document.getElementById("record");
  if (!page || !window.tus) { return; }

  var csrf = page.dataset.csrf;
  var CASE = page.dataset.case || "";
  var LONGEST = parseInt(page.dataset.longest, 10) || 10800;

  // The style chosen: a dictation, a meeting in the room, a call on this
  // computer. Each shows what it needs and no more.
  function style() {
    var chosen = document.querySelector("input[name='style']:checked");
    return chosen ? chosen.value : "dictation";
  }
  function applyStyle() {
    var which = style();
    document.querySelectorAll(".styles .style").forEach(function (card) {
      card.classList.toggle("on", card.querySelector("input").checked);
    });
    document.getElementById("people-field").hidden = which === "dictation";
    document.getElementById("computer-help").hidden = which !== "call";
    var tick = document.getElementById("record-computer");
    if (which === "call") { tick.checked = true; tick.disabled = true; }
    else { tick.disabled = false; if (tick.dataset.forced) { tick.checked = false; } }
    tick.dataset.forced = which === "call" ? "1" : "";
    // Speaker separation follows the style until the person changes it:
    // on for a meeting in the room, off for a dictation and for a call.
    var apart = document.getElementById("record-diarize");
    if (apart && !apart.dataset.touched) { apart.checked = which === "meeting"; }
    // The word for what is written: a memo for a dictation, a summary for
    // the other two (v1.263.0).
    document.querySelectorAll(".product-word").forEach(function (word) { word.textContent = product(); });
    // The kind (v1.295.0): the question for what is being recorded.
    kindBoxes.forEach(function (box) { box.hidden = box !== kindBox(); });
    applyKind();
    sayWhatStopDoes();
  }
  // The kind, chosen before Record (v1.295.0): one question for a meeting,
  // one for a dictation, each there only while the office offers kinds for
  // it. Record waits until one is chosen. "Transcript only" writes nothing,
  // so the tick that writes the memo by itself is greyed while it stands.
  var kindBoxes = Array.prototype.slice.call(document.querySelectorAll(".kind-pick"));
  var memoNone = document.getElementById("record-memo-none");
  function kindBox() {
    var want = style() === "dictation" ? "dictation" : "meeting";
    return kindBoxes.filter(function (box) { return box.dataset["for"] === want; })[0] || null;
  }
  function kindChosen() {
    var box = kindBox();
    var chosen = box ? box.querySelector("input[type='radio']:checked") : null;
    return chosen ? chosen.value : "";
  }
  function applyKind() {
    kindBoxes.forEach(function (box) {
      var any = false;
      box.querySelectorAll(".kind-card").forEach(function (card) {
        var on = card.querySelector("input").checked;
        card.classList.toggle("on", on);
        any = any || on;
      });
      box.querySelector(".kind-pill").hidden = any;
      if (any) { box.classList.remove("missing"); }
    });
    var none = kindChosen() === "none";
    if (memoTick && !memoTick.dataset.off) {
      if (none && !memoTick.disabled) { memoTick.dataset.was = memoTick.checked ? "1" : ""; memoTick.checked = false; memoTick.disabled = true; }
      else if (!none && memoTick.disabled) { memoTick.disabled = false; memoTick.checked = !!memoTick.dataset.was; }
    }
    if (memoNone) { memoNone.hidden = !none; }
  }
  kindBoxes.forEach(function (box) {
    box.addEventListener("change", function () {
      applyKind();
      if (!kindBox() || kindChosen()) { problem("before-problem", ""); }
      sayWhatStopDoes();
    });
  });
  // "Automatically write and include the memo" (v1.263.0): the tick, the
  // word for the style chosen, and the line that says what Stop will do.
  var memoTick = document.getElementById("record-memo");
  // Greyed by the office (the assistant is off), not by Transcript only.
  if (memoTick && memoTick.disabled) { memoTick.dataset.off = "1"; }
  function product() {
    var chosen = document.querySelector("input[name='style']:checked");
    return (chosen && chosen.dataset.product) || "memo";
  }
  function memoWanted() { return !!(memoTick && memoTick.checked && !memoTick.disabled); }
  // "Then send it to" (v1.264.0): the tick, the colleague typed beside it,
  // and the words about what they will get, which follow the memo tick and
  // what the office's mail carries.
  var sendTick = document.getElementById("record-send");
  var sendWho = document.getElementById("record-send-who");
  var whenFinished = document.getElementById("when-finished");
  function sendWanted() { return !!(sendTick && sendTick.checked && !sendTick.disabled); }
  function typedWho() { return sendWho ? sendWho.value.trim() : ""; }
  // The words for one recording (this page) or for every one (the
  // preferences dialog, which passes its own memo tick and "memo or summary").
  function sendWords(memoTicked, word, every) {
    var facts = whenFinished ? whenFinished.dataset : {};
    var memo = every ? memoTicked : memoWanted();
    var what = word || product();
    var kept = (every ? "Each recording" : "The recording") + (memo ? ", its transcript and its " + what : " and its transcript");
    if (facts.byEmail) {
      return "They will get an email with " + (memo ? "the " + what + ", as a Word file, and " : "") +
        "the recording itself attached (a recording over " + (facts.attachMb || "20") + " MB is left out, and the email says so). " +
        kept + " will also be under Sent to you on their My recordings page.";
    }
    return "They will see " + (every ? "each" : "this") + " recording" + (memo ? ", its transcript, and its " + what : " and its transcript") +
      " under Sent to you on their My recordings page" + (facts.mail ? ", and they will be mailed that it is there." : ".");
  }
  function stopSays(who) {
    var name = who || typedWho() || "your colleague";
    if (memoWanted() && sendWanted()) { return "the " + product() + " is written and sent to " + name + ". You can leave the page as soon as you have stopped."; }
    if (memoWanted()) { return "the " + product() + " is written automatically, and waits for you on My recordings."; }
    if (sendWanted()) { return "the recording and its transcript go to " + name + " as soon as the transcript is ready."; }
    return "";
  }
  function sayWhatStopDoes() {
    var words = document.getElementById("record-send-words");
    if (words) { words.textContent = sendWords(); }
    var line = document.getElementById("stop-says");
    if (!line) { return; }
    var says = stopSays();
    line.textContent = says ? "When you press Stop: " + says : "";
    line.hidden = !says;
  }
  if (memoTick) { memoTick.addEventListener("change", sayWhatStopDoes); }
  if (sendTick) { sendTick.addEventListener("change", sayWhatStopDoes); }
  if (sendWho) {
    // Typing a name is asking for it to be sent; clearing it is not.
    sendWho.addEventListener("input", function () {
      if (sendTick && !sendTick.disabled) { sendTick.checked = !!typedWho(); }
      sayWhatStopDoes();
    });
  }
  // Save it in folder (v1.266.0): the person's own Folders, here and in the
  // preferences box. "New folder..." asks for a name, makes it on the
  // server and picks it in the list it was asked from; the other list
  // gains it too. Cancel, or a name refused, leaves the list as it was.
  var folderPicks = document.querySelectorAll("select.folder-pick");
  folderPicks.forEach(function (pick) {
    pick.dataset.was = pick.value;
    pick.addEventListener("change", function () {
      if (pick.value !== "new") { pick.dataset.was = pick.value; sayFolder(); return; }
      pick.value = pick.dataset.was || "";
      window.UI.prompt({
        title: "New folder",
        body: "Yours alone. A folder only sorts your recordings on My recordings.",
        placeholder: "The folder's name",
        ok: "Add"
      }).then(function (typed) {
        if (typed === null) { return null; }
        return post("/dictation/folders/new", { name: typed });
      }).then(function (answer) {
        if (!answer) { return; }
        if (!answer.ok) {
          window.UI.alert({ title: "The folder was not added", body: answer.said.why || "Try again." });
          return;
        }
        folderPicks.forEach(function (one) {
          var option = document.createElement("option");
          option.value = answer.said.id;
          option.textContent = answer.said.name;
          one.insertBefore(option, one.querySelector("option[value='new']"));
        });
        pick.value = answer.said.id;
        pick.dataset.was = pick.value;
        sayFolder();
      }).catch(function () {
        window.UI.alert({ title: "The folder was not added", body: "Try again." });
      });
    });
  });
  function folderChosen() {
    var pick = document.getElementById("record-folder");
    return pick && pick.value !== "new" ? pick.value : "";
  }
  // The line that says a folder only sorts stands once one is chosen
  // (v1.296.0): with No folder there is nothing for it to be about.
  function sayFolder() {
    var line = document.getElementById("record-folder-line");
    if (line) { line.hidden = !folderChosen(); }
  }
  sayFolder();

  // Default Dictation preferences (v1.265.0): the dialog behind the line at
  // the top. It opens on what is saved, Save checks the colleague on the
  // server, and the page opens again with the new preferences in place.
  var prefBox = document.getElementById("preferences-dialog");
  if (prefBox) {
    var prefMemo = document.getElementById("pref-memo");
    var prefSend = document.getElementById("pref-send");
    var prefWho = document.getElementById("pref-send-who");
    var prefFolder = document.getElementById("pref-folder");
    var prefKind = document.getElementById("pref-kind");
    var prefWords = function () {
      prefBox.querySelectorAll(".choice").forEach(function (label) {
        label.classList.toggle("on", label.querySelector("input").checked);
      });
      var words = document.getElementById("pref-send-words");
      if (words) { words.textContent = sendWords(prefMemo.checked && !prefMemo.disabled, "memo or summary", true); }
    };
    document.getElementById("open-preferences").addEventListener("click", function () {
      var saved = prefBox.dataset;
      prefBox.querySelectorAll("input[name='pref_style']").forEach(function (radio) { radio.checked = radio.value === saved.style; });
      prefMemo.checked = !!saved.memo;
      if (prefKind) { prefKind.value = saved.kind || ""; }
      prefWho.value = saved.send || "";
      prefSend.checked = !!saved.send && !prefSend.disabled;
      prefFolder.value = saved.folder || "";
      if (prefFolder.value !== (saved.folder || "")) { prefFolder.value = ""; }
      prefFolder.dataset.was = prefFolder.value;
      problem("pref-problem", "");
      prefWords();
      prefBox.showModal();
    });
    prefBox.addEventListener("change", prefWords);
    prefWho.addEventListener("input", function () {
      if (!prefSend.disabled) { prefSend.checked = !!prefWho.value.trim(); }
    });
    document.getElementById("pref-cancel").addEventListener("click", function () { prefBox.close(); });
    document.getElementById("preferences-form").addEventListener("submit", function (event) {
      event.preventDefault();
      var chosen = prefBox.querySelector("input[name='pref_style']:checked");
      var save = document.getElementById("pref-save");
      save.disabled = true;
      post("/record/preferences", {
        style: chosen ? chosen.value : "",
        // A tick greyed because the assistant is off keeps what was saved.
        memo: prefMemo.disabled ? !!prefBox.dataset.memo : prefMemo.checked,
        send: prefSend.checked && !prefSend.disabled,
        send_to: prefWho.value.trim(),
        folder: prefFolder.value === "new" ? "" : prefFolder.value,
        kind: prefKind ? prefKind.value : ""
      }).then(function (answer) {
        if (!answer.ok) {
          save.disabled = false;
          problem("pref-problem", answer.said.why || "That could not be saved.");
          return;
        }
        window.location.reload();
      }).catch(function () {
        save.disabled = false;
        problem("pref-problem", "That could not be saved. Try again.");
      });
    });
  }

  // The colleague is settled before the microphone is asked for, so a name
  // that cannot be sent to never costs a recording.
  function settleColleague() {
    if (CASE || !sendWanted()) { return Promise.resolve(null); }
    if (!typedWho()) { return Promise.reject(new Error("Type the colleague to send it to, or untick Then send it to.")); }
    return post("/record/colleague", { who: typedWho() }).then(function (answer) {
      if (!answer.ok) { throw new Error(answer.said.why || "That colleague cannot be sent this."); }
      return { username: answer.said.username, name: answer.said.name };
    });
  }
  // Tell the speakers apart (v1.296.0, the maintainer's ask): the warning
  // the Upload page shows under its tick, here as a box in front of the page
  // that only OK closes. It opens when the person turns the tick on; where
  // the style turned it on (a meeting in the room) it opens once, when
  // Record is pressed. Answered once, it is not asked again on this page.
  var apartTick = document.getElementById("record-diarize");
  var apartBox = document.getElementById("speakers-warning");
  var apartAnswered = false;
  function warnOfSpeakers() {
    return new Promise(function (done) {
      if (apartAnswered || !apartBox || !apartBox.showModal) { apartAnswered = true; done(); return; }
      apartBox.addEventListener("close", function () { apartAnswered = true; done(); }, { once: true });
      if (!apartBox.open) { apartBox.showModal(); }
    });
  }
  if (apartBox) { apartBox.addEventListener("cancel", function (event) { event.preventDefault(); }); }
  if (apartTick) {
    apartTick.addEventListener("change", function () {
      apartTick.dataset.touched = "1";
      if (apartTick.checked) { warnOfSpeakers(); }
    });
  }
  document.querySelectorAll("input[name='style']").forEach(function (radio) {
    radio.addEventListener("change", applyStyle);
  });
  applyStyle();
  // How much is gathered before a piece goes to the server: about ten
  // seconds of speech at the rate below.
  var PIECE = 64 * 1024;
  var BITS_PER_SECOND = 48000;

  var before = document.getElementById("before");
  var during = document.getElementById("during");
  var after = document.getElementById("after");

  function show(section) {
    [before, during, after].forEach(function (one) { one.hidden = one !== section; });
    // The notice about consent stands while there is something to record
    // (v1.262.0); once the recording has stopped it has said its piece.
    var notice = document.getElementById("record-notice");
    if (notice) { notice.hidden = section === after; }
  }

  function problem(where, text) {
    var box = document.getElementById(where);
    box.textContent = text || "";
    box.hidden = !text;
  }

  function post(url, body) {
    return fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-CSRFToken": csrf },
      body: JSON.stringify(body || {})
    }).then(function (answer) {
      return answer.json().then(function (said) { return { ok: answer.ok, said: said }; });
    });
  }

  function clock(seconds) {
    var s = Math.floor(seconds);
    var h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), r = s % 60;
    var mm = (h ? String(m).padStart(2, "0") : String(m));
    return (h ? h + ":" : "") + mm + ":" + String(r).padStart(2, "0");
  }

  // A source the tus client reads from: pieces arrive from the recorder and
  // are handed out in order; when the recorder stops, the source ends.
  function pieceSource() {
    var pieces = [];
    var waiting = null;
    var ended = false;
    return {
      push: function (bytes) {
        pieces.push(bytes);
        if (waiting) { var w = waiting; waiting = null; w(); }
      },
      end: function () {
        ended = true;
        if (waiting) { var w = waiting; waiting = null; w(); }
      },
      read: function () {
        if (pieces.length) { return Promise.resolve({ done: false, value: pieces.shift() }); }
        if (ended) { return Promise.resolve({ done: true, value: undefined }); }
        return new Promise(function (resolve) { waiting = resolve; }).then(function () {
          if (pieces.length) { return { done: false, value: pieces.shift() }; }
          return { done: true, value: undefined };
        });
      }
    };
  }

  var recording = null;   // { id, title, caseUrl }
  var recorder = null;
  var stream = null;      // the microphone
  var computer = null;    // what the computer plays, when asked for
  var computerEndedAt = null;
  var mixed = null;       // the two together, one channel each
  var audio = null;       // AudioContext
  var upload = null;
  var source = null;
  var startedAt = 0;      // performance.now() when recording (re)started
  var recordedBefore = 0; // seconds recorded before the current stretch
  var paused = false;
  var pauseBegan = 0;
  var pauses = [];
  var ended = false;
  var ticker = null;
  var uploadDone = false;
  var people = [];        // the names expected, buttons while recording
  var taps = [];          // { at, name }
  var marks = [];         // { at, word }

  // Transcription during the recording: every five minutes of recorded
  // time, and at a pause, a stretch closes. It is posted to the server once
  // the piece that holds its end has been pushed to the upload and the
  // upload has sent that many bytes, so the server has all of it to cut.
  var STRETCH = 300;
  var SHORTEST_STRETCH = 20;
  var lastClosed = 0;     // recorded seconds at the last closed stretch
  var pendingStretches = []; // { end, bytes|null }
  var pushedBytes = 0;
  var sentBytes = 0;

  function closeStretchAt(seconds) {
    if (seconds - lastClosed < SHORTEST_STRETCH) { return; }
    lastClosed = seconds;
    pendingStretches.push({ end: Math.round(seconds * 10) / 10, bytes: null });
  }

  function stretchesMayGo() {
    pendingStretches = pendingStretches.filter(function (one) {
      if (one.bytes === null || sentBytes < one.bytes) { return true; }
      post("/record/" + recording.id + "/stretch", { end: one.end }).catch(function () {});
      return false;
    });
  }

  function elapsed() {
    if (!recorder) { return 0; }
    if (paused) { return recordedBefore; }
    return recordedBefore + (performance.now() - startedAt) / 1000;
  }

  // Before: the people expected -----------------------------------------------

  var expected = document.getElementById("people-expected");

  function drawPeople() {
    expected.innerHTML = people.map(function (name) {
      return "<span class='btn small' data-name='" + name.replace(/'/g, "&#39;") + "'>" + name.replace(/</g, "&lt;") +
        " <button type='button' class='ghost tiny drop' aria-label='Remove'>&times;</button></span>";
    }).join("");
  }

  function loadPeople() {
    if (!CASE) { people = []; drawPeople(); return; }
    fetch("/record/people?case=" + encodeURIComponent(CASE))
      .then(function (answer) { return answer.json(); })
      .then(function (said) { people = said.people || []; drawPeople(); })
      .catch(function () { people = []; drawPeople(); });
  }
  loadPeople();

  function addPerson() {
    var box = document.getElementById("record-person");
    var name = box.value.trim().slice(0, 60);
    if (name && people.indexOf(name) < 0) { people.push(name); drawPeople(); }
    box.value = "";
  }
  document.getElementById("add-person").addEventListener("click", addPerson);
  document.getElementById("record-person").addEventListener("keydown", function (event) {
    if (event.key === "Enter") { event.preventDefault(); addPerson(); }
  });
  expected.addEventListener("click", function (event) {
    var drop = event.target.closest(".drop");
    if (!drop) { return; }
    var name = drop.parentNode.dataset.name;
    people = people.filter(function (one) { return one !== name; });
    drawPeople();
  });

  // Before: Record -------------------------------------------------------------

  // The microphone check ---------------------------------------------------------
  //
  // Which microphone, and whether sound reaches the app from it, before a
  // recording is made. The chooser lists the computer's microphones once the
  // browser has been allowed to use one; the choice is remembered on this
  // computer. A bar that stays flat for a few seconds while somebody talks
  // is the warning, on this page and again in the first seconds of a
  // recording, so a silent recording is never a surprise afterwards.

  var micChoice = document.getElementById("mic-choice");
  var micSilent = document.getElementById("mic-silent");
  var MIC_KEY = "record-microphone";
  var testStream = null;
  var testTimer = null;
  var quietSince = 0;
  var SILENT_AFTER_MS = 5000;

  function remembered() {
    try { return window.localStorage.getItem(MIC_KEY) || ""; } catch (error) { return ""; }
  }
  function remember(id) {
    try { if (id) { window.localStorage.setItem(MIC_KEY, id); } else { window.localStorage.removeItem(MIC_KEY); } } catch (error) { /* no store */ }
  }

  function micConstraints() {
    var chosen = micChoice ? micChoice.value : "";
    return chosen ? { channelCount: 1, deviceId: { exact: chosen } } : { channelCount: 1 };
  }

  // The chooser: every microphone the browser can name. Names are blank
  // until the site has been allowed to use one, so the list fills after the
  // first check and is kept up to date when a device comes or goes.
  function listMicrophones() {
    if (!micChoice || !navigator.mediaDevices || !navigator.mediaDevices.enumerateDevices) { return Promise.resolve(false); }
    return navigator.mediaDevices.enumerateDevices().then(function (devices) {
      var mics = devices.filter(function (d) { return d.kind === "audioinput"; });
      var named = mics.filter(function (d) { return d.label; });
      var want = micChoice.value || remembered();
      micChoice.innerHTML = "";
      var first = document.createElement("option");
      first.value = "";
      first.textContent = "The computer's default microphone";
      micChoice.appendChild(first);
      named.forEach(function (d) {
        if (d.deviceId === "default" || d.deviceId === "communications") { return; }
        var option = document.createElement("option");
        option.value = d.deviceId;
        option.textContent = d.label;
        micChoice.appendChild(option);
      });
      micChoice.value = Array.prototype.some.call(micChoice.options, function (o) { return o.value === want; }) ? want : "";
      var label = micChoice.options[micChoice.selectedIndex] ? micChoice.options[micChoice.selectedIndex].textContent : "";
      var defaultLabel = (named.find(function (d) { return d.deviceId === "default"; }) || {}).label || "";
      if (/remote audio/i.test(label) || (!micChoice.value && /remote audio/i.test(defaultLabel))) {
        document.getElementById("mic-line").textContent = "This is the Remote Desktop's microphone. At the machine itself, choose the real one here, or in Windows Sound settings.";
      }
      return named.length > 0;
    }).catch(function () { return false; });
  }

  function stopTest() {
    if (testTimer) { window.cancelAnimationFrame(testTimer); testTimer = null; }
    if (testStream) { testStream.getTracks().forEach(function (t) { t.stop(); }); testStream = null; }
  }

  // The check: open the microphone, list the others, and draw its level
  // until Record is pressed or the page is left.
  function checkMicrophone() {
    stopTest();
    if (micSilent) { micSilent.hidden = true; }
    return navigator.mediaDevices.getUserMedia({ audio: micConstraints() })
      .then(function (got) {
        testStream = got;
        return listMicrophones().then(function () { levelOf(got, document.getElementById("meter-before"), function (silent) {
          if (micSilent) { micSilent.hidden = !silent; }
        }); });
      })
      .catch(function (error) {
        if (micChoice && micChoice.value) {
          // The remembered microphone has gone: back to the default.
          micChoice.value = "";
          remember("");
          return checkMicrophone();
        }
        problem("before-problem", "The microphone could not be opened: " + (error && error.message ? error.message : error) + ". Allow the microphone for this site, or choose another.");
      });
  }

  // A browser can hold the listening still on a page nobody has pressed yet,
  // and the level then reads flat: it is asked to run, and asked again at
  // the first press or key on the page.
  function wake() {
    if (audio && audio.state === "suspended" && audio.resume) { audio.resume().catch(function () {}); }
  }
  document.addEventListener("pointerdown", wake, true);
  document.addEventListener("keydown", wake, true);

  // The level of a stream drawn on a bar, and a word when it stays flat.
  function levelOf(of, bar, whenSilent) {
    try {
      if (!audio) { audio = new (window.AudioContext || window.webkitAudioContext)(); }
      wake();
      var analyser = audio.createAnalyser();
      analyser.fftSize = 512;
      audio.createMediaStreamSource(of).connect(analyser);
      var data = new Uint8Array(analyser.frequencyBinCount);
      quietSince = performance.now();
      (function draw() {
        if (testStream !== of) { return; }
        analyser.getByteTimeDomainData(data);
        var peak = 0;
        for (var i = 0; i < data.length; i += 1) { peak = Math.max(peak, Math.abs(data[i] - 128)); }
        bar.style.width = Math.min(100, Math.round((peak / 128) * 140)) + "%";
        if (peak >= 3) { quietSince = performance.now(); }
        if (whenSilent) { whenSilent(performance.now() - quietSince >= SILENT_AFTER_MS); }
        testTimer = window.requestAnimationFrame(draw);
      })();
    } catch (error) { /* no meter, no harm */ }
  }

  if (micChoice) {
    document.getElementById("mic-check").addEventListener("click", checkMicrophone);
    micChoice.addEventListener("change", function () { remember(micChoice.value); checkMicrophone(); });
    if (navigator.mediaDevices && navigator.mediaDevices.addEventListener) {
      navigator.mediaDevices.addEventListener("devicechange", function () { listMicrophones(); });
    }
    // Already allowed on this computer: the check runs by itself, so the
    // bar is moving, or plainly not, before anybody presses Record.
    listMicrophones().then(function (allowed) { if (allowed) { checkMicrophone(); } });
    window.addEventListener("pagehide", stopTest);
  }

  document.getElementById("start").addEventListener("click", function () {
    var caseId = CASE;
    problem("before-problem", "");
    // The kind first (v1.295.0): with none chosen nothing is recorded and
    // the microphone is not asked for.
    var asked = kindBox();
    if (asked && !kindChosen()) {
      asked.classList.add("missing");
      problem("before-problem", "Choose what kind of " + asked.dataset["for"] + " this is. Nothing has been recorded.");
      asked.scrollIntoView({ block: "nearest" });
      return;
    }
    var button = this;
    // Speakers told apart by the style, and the warning not yet answered:
    // the box first, and Record goes on from its OK.
    if (apartTick && apartTick.checked && !apartAnswered && apartBox) {
      warnOfSpeakers().then(function () { button.click(); });
      return;
    }
    button.disabled = true;
    stopTest();

    var withComputer = document.getElementById("record-computer").checked || style() === "call";
    var colleague = null;

    // The colleague first (v1.264.0), then the microphone, so that a refused
    // microphone makes no recording; then the computer's sound, when asked
    // for, which the browser offers only as part of sharing a screen: the
    // picture is dropped at once.
    settleColleague()
      .then(function (who) {
        colleague = who;
        return navigator.mediaDevices.getUserMedia({ audio: micConstraints() });
      })
      .then(function (got) {
        stream = got;
        if (!withComputer) { return null; }
        return navigator.mediaDevices.getDisplayMedia({ video: true, audio: true }).then(function (shared) {
          shared.getVideoTracks().forEach(function (track) { track.stop(); });
          if (!shared.getAudioTracks().length) {
            shared.getTracks().forEach(function (track) { track.stop(); });
            throw new Error("The sound was not shared. Choose the whole screen and tick Share system audio (Edge) or Share audio (Chrome), then try again.");
          }
          computer = new MediaStream(shared.getAudioTracks());
          return null;
        });
      })
      .then(function () {
        return post("/record/start", {
          case: caseId,
          dictation: !caseId,
          style: style(),
          kind: kindChosen(),
          title: document.getElementById("record-title").value,
          language: document.getElementById("record-language").value,
          translate: document.getElementById("record-translate").checked,
          with_computer: !!computer,
          diarize: document.getElementById("record-diarize").checked,
          memo: !caseId && memoWanted(),
          send_to: colleague ? colleague.username : "",
          folder: caseId ? "" : folderChosen()
        });
      })
      .then(function (answer) {
        if (!answer.ok) {
          stopStream();
          throw new Error(answer.said.why || "The recording could not start.");
        }
        recording = { id: answer.said.id, title: answer.said.title, filename: answer.said.filename, caseUrl: answer.said.case, memo: !caseId && memoWanted(), product: product(), sendTo: answer.said.send_to || "" };
        // What Stop will do, said while recording too (v1.263.0), and the
        // two ways to stop when it is to be sent (v1.264.0).
        var afterLine = document.getElementById("during-after");
        if (afterLine) {
          var says = recording.sendTo || recording.memo ? stopSays(recording.sendTo) : "";
          afterLine.textContent = says ? "When you stop: " + says : "";
          afterLine.hidden = !says;
        }
        document.getElementById("stop").textContent = recording.sendTo ? "Stop and send" : "Stop";
        document.getElementById("stop-only").hidden = !recording.sendTo;
        LONGEST = answer.said.longest_seconds || LONGEST;
        begin();
      })
      .catch(function (error) {
        button.disabled = false;
        var why = error && error.name === "NotAllowedError"
          ? "The browser did not allow the microphone. Allow it for this site and try again."
          : (error && error.name === "NotFoundError")
            ? "No microphone was found on this computer."
            : (error && error.message) || "The recording could not start.";
        problem("before-problem", why);
      });
  });

  function stopStream() {
    if (stream) { stream.getTracks().forEach(function (track) { track.stop(); }); stream = null; }
    if (computer) { computer.getTracks().forEach(function (track) { track.stop(); }); computer = null; }
    if (audio) { audio.close().catch(function () {}); audio = null; }
  }

  // The two sources as one stream of two channels: the microphone on the
  // first, the computer on the second, each mixed down to one channel. The
  // pipeline reads them as the two sides of a call.
  function mix() {
    audio = new (window.AudioContext || window.webkitAudioContext)();
    var merger = audio.createChannelMerger(2);
    var out = audio.createMediaStreamDestination();
    out.channelCount = 2;
    audio.createMediaStreamSource(stream).connect(merger, 0, 0);
    if (computer) {
      audio.createMediaStreamSource(computer).connect(merger, 0, 1);
      computer.getAudioTracks()[0].addEventListener("ended", function () {
        // Sharing stopped from the browser's own bar: the microphone goes on
        // alone, and the transcript's provenance says from when.
        if (computerEndedAt === null && recorder) {
          computerEndedAt = Math.round(elapsed() * 10) / 10;
          document.getElementById("during-line").textContent = "The computer's sound stopped at " + clock(computerEndedAt) + "; the microphone is still recording.";
          document.getElementById("computer-row").hidden = true;
        }
      });
    }
    merger.connect(out);
    return out.stream;
  }

  // During: the recorder, the upload, the clock and the meter -------------------

  function begin() {
    source = pieceSource();
    var mime = MediaRecorder.isTypeSupported("audio/webm;codecs=opus") ? "audio/webm;codecs=opus" : "audio/webm";
    mixed = computer ? mix() : stream;
    recorder = new MediaRecorder(mixed, { mimeType: mime, audioBitsPerSecond: computer ? BITS_PER_SECOND * 2 : BITS_PER_SECOND });
    recorder.addEventListener("dataavailable", function (event) {
      if (event.data && event.data.size) {
        event.data.arrayBuffer().then(function (buffer) {
          var bytes = new Uint8Array(buffer);
          source.push(bytes);
          pushedBytes += bytes.length;
          // A stretch closed before this piece is held whole once this
          // piece is on the server.
          pendingStretches.forEach(function (one) {
            if (one.bytes === null) { one.bytes = pushedBytes; }
          });
          stretchesMayGo();
        });
      }
    });
    recorder.addEventListener("stop", function () {
      // The last piece follows the stop event; the source ends after it.
      window.setTimeout(source.end, 300);
    });
    // The microphone going away (unplugged, a headset powered off, the
    // computer asleep) stops the recorder by itself; the page used to keep
    // the clock running and say the recording continued (v1.132.0).
    recorder.addEventListener("error", function () {
      if (!ended) {
        problem("during-problem", "The recorder stopped at " + clock(elapsed()) + ". The recording was ended with what had been sent.");
        endNow("device");
      }
    });
    if (stream && stream.getAudioTracks().length) {
      stream.getAudioTracks()[0].addEventListener("ended", function () {
        if (!ended) {
          problem("during-problem", "The microphone stopped at " + clock(elapsed()) + ". The recording was ended with what had been sent.");
          endNow("device");
        }
      });
    }

    upload = new tus.Upload(source, {
      endpoint: "/files/",
      uploadLengthDeferred: true,
      chunkSize: PIECE,
      retryDelays: [0, 1000, 3000, 5000, 10000],
      metadata: { recording: recording.id, filename: recording.filename, live: "1" },
      onError: function (error) {
        problem("during-problem", "The server stopped taking the recording: " + (error && error.message ? error.message : error) + ". What was sent is kept.");
        endNow("disk");
      },
      onProgress: function (bytesSent) {
        sentBytes = bytesSent;
        stretchesMayGo();
      },
      onSuccess: function () {
        uploadDone = true;
        mayLeave();
        if (ended) { watch(); }
      }
    });
    upload.start();
    // The sidecar's id for this upload, so an early end can take the pieces:
    // posted as soon as the upload exists, and again until the app has it
    // (v1.132.0). The sidecar's own hook notes it too.
    var idNoted = false;
    function noteTheId(tries) {
      if (idNoted || !upload || !upload.url) {
        if (!idNoted && tries < 20) { window.setTimeout(function () { noteTheId(tries + 1); }, 1500); }
        return;
      }
      post("/record/" + recording.id + "/upload", { tus: upload.url.split("/").pop() })
        .then(function (got) { if (got.ok) { idNoted = true; } else if (tries < 20) { window.setTimeout(function () { noteTheId(tries + 1); }, 3000); } })
        .catch(function () { if (tries < 20) { window.setTimeout(function () { noteTheId(tries + 1); }, 3000); } });
    }
    window.setTimeout(function () { noteTheId(0); }, 1000);

    recorder.start(5000);
    startedAt = performance.now();
    document.getElementById("during-title").textContent = recording.title;
    document.getElementById("computer-row").hidden = !computer;
    drawTapButtons();
    show(during);
    meter();
    ticker = window.setInterval(tick, 500);
  }

  function tick() {
    var seconds = elapsed();
    document.getElementById("clock").textContent = clock(seconds);
    if (!paused && seconds - lastClosed >= STRETCH) { closeStretchAt(seconds); }
    if (seconds >= LONGEST) { endNow("limit"); }
  }

  function meter() {
    try {
      if (!audio) { audio = new (window.AudioContext || window.webkitAudioContext)(); }
      var meters = [[stream, document.getElementById("meter")]];
      if (computer) { meters.push([computer, document.getElementById("meter-computer")]); }
      var live = meters.map(function (pair) {
        var analyser = audio.createAnalyser();
        analyser.fftSize = 512;
        audio.createMediaStreamSource(pair[0]).connect(analyser);
        return { analyser: analyser, bar: pair[1], data: new Uint8Array(analyser.frequencyBinCount) };
      });
      // The first seconds of a recording with nothing reaching the app say
      // so on the page; the recording goes on, since the words may yet come.
      var heardSince = performance.now();
      var warned = false;
      (function draw() {
        if (!recorder) { return; }
        live.forEach(function (one, index) {
          one.analyser.getByteTimeDomainData(one.data);
          var peak = 0;
          for (var i = 0; i < one.data.length; i += 1) { peak = Math.max(peak, Math.abs(one.data[i] - 128)); }
          one.bar.style.width = Math.min(100, Math.round((peak / 128) * 140)) + "%";
          if (index === 0 && peak >= 3) { heardSince = performance.now(); warned = false; problem("during-problem", ""); }
        });
        if (!paused && !warned && performance.now() - heardSince >= 8000) {
          warned = true;
          problem("during-problem", "No sound is reaching the app from the microphone. The recording continues; check the microphone, or stop and choose another.");
        }
        window.requestAnimationFrame(draw);
      })();
    } catch (error) { /* no meter, no harm */ }
  }

  // During: who is talking, and the moments that matter -------------------------

  var tapButtons = document.getElementById("people-during");

  function drawTapButtons() {
    tapButtons.innerHTML = people.map(function (name) {
      return "<button type='button' class='btn small tap' data-name='" + name.replace(/'/g, "&#39;") + "'>" + name.replace(/</g, "&lt;") + "</button>";
    }).join("");
    tapButtons.hidden = !people.length;
  }

  tapButtons.addEventListener("click", function (event) {
    var button = event.target.closest(".tap");
    if (!button || !recorder || paused) { return; }
    taps.push({ at: Math.round(elapsed() * 10) / 10, name: button.dataset.name });
    tapButtons.querySelectorAll(".tap").forEach(function (one) { one.classList.toggle("on", one === button); });
  });

  var markBox = document.getElementById("mark-box");
  var markWord = document.getElementById("mark-word");
  var pendingMark = null;

  function dropMark() {
    if (!recorder || paused) { return; }
    finishMark();
    pendingMark = { at: Math.round(elapsed() * 10) / 10, word: "" };
    marks.push(pendingMark);
    document.getElementById("marks-count").textContent = marks.length + (marks.length === 1 ? " mark" : " marks");
    markWord.value = "";
    markBox.hidden = false;
    markWord.focus();
  }
  function finishMark() {
    if (pendingMark) { pendingMark.word = markWord.value.trim().slice(0, 80); pendingMark = null; }
    markBox.hidden = true;
  }
  document.getElementById("mark").addEventListener("click", dropMark);
  document.getElementById("mark-done").addEventListener("click", finishMark);
  markWord.addEventListener("keydown", function (event) {
    if (event.key === "Enter" || event.key === "Escape") { event.preventDefault(); finishMark(); }
  });
  document.addEventListener("keydown", function (event) {
    if (during.hidden || !recorder) { return; }
    var typing = event.target && (event.target.tagName === "INPUT" || event.target.tagName === "TEXTAREA");
    if ((event.key === "m" || event.key === "M") && !typing) { event.preventDefault(); dropMark(); }
  });

  document.getElementById("pause").addEventListener("click", function () {
    if (!recorder) { return; }
    if (!paused) {
      recordedBefore = elapsed();
      recorder.pause();
      paused = true;
      pauseBegan = performance.now();
      // A pause closes the stretch, when there is enough of it to send.
      closeStretchAt(recordedBefore);
      this.textContent = "Resume";
      document.getElementById("rec-pill").textContent = "Paused";
      document.getElementById("rec-pill").className = "pill warn";
    } else {
      pauses.push({ at: Math.round(recordedBefore * 10) / 10, seconds: Math.round((performance.now() - pauseBegan) / 100) / 10 });
      recorder.resume();
      paused = false;
      startedAt = performance.now();
      this.textContent = "Pause";
      document.getElementById("rec-pill").textContent = "Recording";
      document.getElementById("rec-pill").className = "pill danger";
    }
  });

  document.getElementById("stop").addEventListener("click", function () { endNow("stop"); });
  // "Stop, do not send" (v1.264.0): this one stays with the person.
  document.getElementById("stop-only").addEventListener("click", function () { endNow("stop", true); });

  function endNow(how, hold) {
    if (ended || !recorder) { return; }
    ended = true;
    var seconds = elapsed();
    window.clearInterval(ticker);
    if (paused) { pauses.push({ at: recordedBefore, seconds: Math.round((performance.now() - pauseBegan) / 100) / 10 }); }
    try { recorder.stop(); } catch (error) { source.end(); }
    stopStream();
    recorder = null;
    document.getElementById("after-title").textContent = recording.title;
    document.getElementById("open-case").href = recording.caseUrl;
    // What happens next, in the order it happens (v1.263.0, v1.264.0).
    var sent = !!recording.sendTo && !hold;
    var memoLine = document.getElementById("after-memo");
    if (memoLine) {
      memoLine.textContent = recording.memo ? "Then the " + recording.product + " is written automatically." + (sent ? "" : " It will be on My recordings.") : "";
      memoLine.hidden = !recording.memo;
    }
    var sendLine = document.getElementById("after-send");
    if (sendLine) {
      sendLine.textContent = sent
        ? "Then it is sent to " + recording.sendTo + ". Take back is on My recordings."
        : (recording.sendTo ? "Nothing is sent: you pressed Stop, do not send. It waits for you on My recordings." : "");
      sendLine.hidden = !recording.sendTo;
    }
    var failLine = document.getElementById("after-fail");
    if (failLine) {
      failLine.textContent = sent
        ? "If the transcript" + (recording.memo ? " or the " + recording.product : "") + " cannot be made, nothing is sent, and Home tells you so."
        : "";
      failLine.hidden = !sent;
    }
    show(after);
    finishMark();
    sendTheEnd({ how: how, hold: !!hold, pauses: pauses, seconds: Math.round(seconds * 10) / 10, computer_ended_at: computerEndedAt, taps: taps, marks: marks }, 0);
  }

  // The end is tried again until the app has it (v1.132.0): a failed post
  // left "Sending the last piece." for ever, with the taps and marks lost.
  function sendTheEnd(facts, tries) {
    post("/record/" + recording.id + "/ended", facts)
      .then(function (got) {
        if (!got.ok && got.said && got.said.why) { problem("after-problem", got.said.why); return; }
        endTold = true;
        mayLeave();
        if (uploadDone || facts.how !== "stop") { watch(); }
      })
      .catch(function () {
        if (tries < 10) {
          problem("after-problem", "The app did not take the end of the recording; trying again.");
          window.setTimeout(function () { sendTheEnd(facts, tries + 1); }, 5000);
        } else {
          problem("after-problem", "The app did not take the end of the recording. Reload the page; what was sent is kept.");
        }
      });
  }

  // Leaving the page ends the recording with what has been sent. A beacon
  // carries the token in its body, since it can carry no headers.
  window.addEventListener("pagehide", function () {
    if (!recorder || ended) { return; }
    var form = new FormData();
    form.append("csrfmiddlewaretoken", csrf);
    form.append("how", "closed");
    form.append("pauses", JSON.stringify(pauses));
    form.append("seconds", String(Math.round(elapsed() * 10) / 10));
    if (computerEndedAt !== null) { form.append("computer_ended_at", String(computerEndedAt)); }
    form.append("taps", JSON.stringify(taps));
    form.append("marks", JSON.stringify(marks));
    navigator.sendBeacon("/record/" + recording.id + "/ended", form);
  });
  window.addEventListener("beforeunload", function (event) {
    if (recorder && !ended) { event.preventDefault(); event.returnValue = ""; }
  });
  // A Maintenance window that opens during a recording does not cover this
  // page until the recording has ended: only the person here can stop it.
  if (window.SESSION && window.SESSION.working) {
    window.SESSION.working(function () { return !!(recorder && !ended); }, true);
  }

  // After: the queue line, until the transcript opens ----------------------------

  var watching = null;
  // Everything recorded is on the server and the app has been told how it
  // ended: the rest happens there, whether this page stays open or not, so
  // only now does the page say it can be left (v1.264.0).
  var endTold = false;
  function mayLeave() {
    var leave = document.getElementById("after-leave");
    if (leave && endTold && uploadDone) { leave.hidden = false; }
  }
  function watch() {
    if (watching) { return; }
    var line = document.getElementById("after-line");
    var pill = document.getElementById("after-pill");
    function ask() {
      // A hidden tab skips its turn (v1.134.0); the next one asks.
      if (!window.UI.pollingAllowed()) { return; }
      fetch("/record/" + recording.id + "/state", { cache: "no-store" })
        .then(function (answer) { return answer.json(); })
        .then(function (said) {
          line.textContent = said.says;
          if (said.state === "ready") {
            pill.textContent = "Ready";
            pill.className = "pill ok";
            var open = document.getElementById("open-viewer");
            open.href = said.viewer;
            open.hidden = false;
            window.clearInterval(watching);
            // A recording kept on its own lands on My recordings, on top,
            // with Play to check it and Send to beside it; a case's opens in
            // the viewer with the case at its side.
            window.location = CASE ? said.viewer : "/recordings?new=" + recording.id;
          } else if (said.state === "failed") {
            pill.textContent = "Failed";
            pill.className = "pill danger";
            window.clearInterval(watching);
          } else {
            pill.textContent = said.state === "queued" ? "In the queue" : "Transcribing";
          }
        })
        .catch(function () {});
    }
    ask();
    watching = window.setInterval(ask, 4000);
  }
})();

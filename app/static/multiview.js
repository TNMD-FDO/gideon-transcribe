// A Multiview's page (Phase 13 chapter 14): where one is built and where it
// plays. The page's data says which videos are in it and where each sits on
// one line of time; this script draws the tray, the pictures and the strip,
// keeps the videos in step with the line as it moves, and sends every change
// a person makes to one address, drawing again from the answer.
(function () {
  "use strict";

  var holder = document.getElementById("mv-data");
  if (!holder) { return; }
  var P = JSON.parse(holder.textContent);
  var S = P.state;                    // what the app says is so
  var DAY = 86400;
  var PX = 14;                        // one second on the ruler under a picture
  var SLACK = 0.08;                   // a picture this close to the line is in step
  var V = { now: null, playing: false, step: 1, mark: null, pending: null, tray: !S.cameras.length, t0: 0, t1: 60, held: false };
  var tiles = {};                     // camera id -> its tile, video and marks
  var waiting = {};                   // camera id -> the timer of a move not yet sent

  function $(id) { return document.getElementById(id); }
  function el(tag, cls, text) { var e = document.createElement(tag); if (cls) { e.className = cls; } if (text !== undefined) { e.textContent = text; } return e; }
  function button(cls, text) { var b = el("button", cls, text); b.type = "button"; return b; }
  function two(n) { return (n < 10 ? "0" : "") + n; }
  function cam(id) { for (var i = 0; i < S.cameras.length; i++) { if (S.cameras[i].id === id) { return S.cameras[i]; } } return null; }
  function endOf(c) { return c.start + c.length; }
  function say(words, problem) { UI.toast(words, problem ? { problem: true, icon: "warning" } : {}); }
  function silent() { say("The app did not answer. Try again.", true); }

  // The time a moment on the line is shown as: the time of day while a
  // camera with a clock is in, else counted from the line's left edge.
  function clock(t) {
    var whole = Math.floor(S.clocked ? ((t % DAY) + DAY) % DAY : Math.max(0, t - V.t0));
    return two(Math.floor(whole / 3600)) + ":" + two(Math.floor(whole / 60) % 60) + ":" + two(whole % 60);
  }
  function amount(n) {
    var a = Math.round(Math.abs(n) * 10) / 10;
    var whole, minutes;
    if (a < 60) { return a + (a === 1 ? " second" : " seconds"); }
    whole = Math.round(a); minutes = Math.floor(whole / 60);
    return minutes + (minutes === 1 ? " minute" : " minutes") + (whole % 60 ? " " + (whole % 60) + (whole % 60 === 1 ? " second" : " seconds") : "");
  }
  function movedWords(c) { return amount(c.moved) + (c.moved < 0 ? " earlier" : " later"); }

  // ---- the line's two edges, a little wider than the videos
  function extent() {
    var a = null, b = null, unit;
    S.cameras.forEach(function (c) { a = a === null ? c.start : Math.min(a, c.start); b = b === null ? endOf(c) : Math.max(b, endOf(c)); });
    if (a === null) { V.t0 = 0; V.t1 = 60; return; }
    unit = b - a > 600 ? 60 : 10;
    V.t0 = Math.floor(a / unit) * unit;
    V.t1 = Math.max(Math.ceil(b / unit) * unit, V.t0 + unit);
  }
  function clamp(t) { return Math.min(V.t1, Math.max(V.t0, t)); }
  function pct(t) { return (100 * (t - V.t0) / (V.t1 - V.t0)) + "%"; }
  function wide(a, b) { return (100 * Math.max(0, b - a) / (V.t1 - V.t0)) + "%"; }
  function railBox() { var r = document.querySelector("#mv-lanes .rail"); return r ? r.getBoundingClientRect() : null; }
  function timeAt(x) { var box = railBox(); return clamp(V.t0 + (V.t1 - V.t0) * (x - box.left) / box.width); }

  // One drag, from a press to its release, wherever the pointer goes.
  function drag(e, onMove, onEnd) {
    e.preventDefault();
    var x0 = e.clientX;
    function move(ev) { onMove(ev.clientX - x0, ev); }
    function up(ev) {
      document.removeEventListener("mousemove", move); document.removeEventListener("mouseup", up);
      if (onEnd) { onEnd(ev.clientX - x0, ev); }
    }
    document.addEventListener("mousemove", move); document.addEventListener("mouseup", up);
  }

  // ---- talking to the app
  function cookie(name) {
    var found = document.cookie.match("(^|;)\\s*" + name + "\\s*=\\s*([^;]+)");
    return found ? found.pop() : "";
  }
  function post(url, body) {
    return fetch(url, { method: "POST", headers: { "X-CSRFToken": cookie("csrftoken"), "Content-Type": "application/json" }, body: JSON.stringify(body || {}) });
  }
  // One change. The answer is the whole state; `then` is told it once it
  // is drawn, and a refusal is said in the app's own words.
  function act(body, then, quietly) {
    body.id = S.id;
    return post(P.act_url, body).then(function (answer) {
      return answer.json().then(function (said) {
        if (!answer.ok) { say(said.error || "That did not work; nothing was changed.", true); return; }
        if (quietly) { settle(said.state); } else { take(said.state); }
        if (then) { then(said.state); }
      });
    }).catch(silent);
  }
  // What a quiet change learns from its answer: nothing on the page moves.
  function settle(state) {
    S.id = state.id; S.url = state.url; S.together = state.together; S.incident = state.incident; S.clips = state.clips;
    address();
  }
  function address() {
    if (S.url && window.location.pathname !== S.url) { window.history.replaceState(null, "", S.url); }
  }
  function take(state) {
    S = state;
    address();
    $("mv-name").textContent = S.name;
    document.title = document.title.replace(/^.*?( \u00b7 |$)/, S.name + "$1");
    extent();
    if (V.now === null) { V.now = S.together ? S.together[0] : (S.cameras.length ? S.from : 0); }
    V.now = clamp(V.now);
    drawAll();
  }

  // ---- the tray of the case's videos
  function add(id, before) {
    if (S.cameras.length >= S.most) { say("A multiview holds " + S.most + " videos at most.", true); return; }
    var at = S.cameras.length ? V.now : null;
    act({ "do": "add", video: id, before: before || "", at: at }, function () {
      var c = cam(id);
      if (!c) { return; }
      if (c.has_clock) { say(c.name + " is in, placed " + c.placed.charAt(0).toLowerCase() + c.placed.slice(1) + "."); return; }
      say(S.cameras.length > 1
        ? c.name + " has no clock known, so it starts at " + clock(c.start) + ". Drag its bar on the strip, then the ruler under its picture, until it matches the others."
        : c.name + " is in. It has no clock known, so the multiview counts from its start.");
    });
  }
  function takeOut(id) { act({ "do": "take_out", video: id }, function () { say("Taken out. It is back in the tray."); }); }
  function drawTray() {
    var tray = $("mv-tray"), row = $("mv-tray-row");
    if (!tray) { return; }
    tray.hidden = !V.tray;
    $("mv-traybtn").textContent = V.tray ? "Hide the videos" : "Add videos";
    row.textContent = "";
    if (!S.tray.length) {
      row.appendChild(el("span", "none", S.cameras.length
        ? "Every video of this case with a picture is in the multiview. Drag a picture back up here to take it out."
        : "This case has no video that is ready to play yet."));
    }
    S.tray.forEach(function (v) {
      var card = el("div", "mv-shelf"), pic = el("div", "pic"), img = el("img"), plus = button("", "Add"), what = el("div", "what");
      card.draggable = true; card.title = "Drag down into the multiview";
      img.alt = ""; img.loading = "lazy"; img.draggable = false; img.src = v.still_url + "?t=0.0";
      pic.appendChild(img);
      pic.appendChild(el("span", "pill small" + (v.has_clock ? "" : " warn"), v.placed));
      plus.setAttribute("aria-label", "Add " + v.name);
      plus.addEventListener("click", function () { add(v.id); });
      pic.appendChild(plus);
      what.appendChild(el("b", "", v.name));
      what.appendChild(document.createTextNode(v.when));
      card.title = v.day ? v.name + ", " + v.day : v.name;
      card.appendChild(pic); card.appendChild(what);
      card.addEventListener("dragstart", function (e) { e.dataTransfer.setData("text/plain", "shelf:" + v.id); });
      row.appendChild(card);
    });
  }
  (function () {
    var tray = $("mv-tray"), from = $("mv-incident");
    if (!tray) { return; }
    tray.addEventListener("dragover", function (e) { e.preventDefault(); tray.classList.add("over"); });
    tray.addEventListener("dragleave", function () { tray.classList.remove("over"); });
    tray.addEventListener("drop", function (e) {
      var what = e.dataTransfer.getData("text/plain").split(":");
      e.preventDefault(); tray.classList.remove("over");
      if (what[0] === "tile") { takeOut(what[1]); }
    });
    $("mv-traybtn").addEventListener("click", function () { V.tray = !V.tray; drawTray(); drawStage(); });
    $("mv-trayclose").addEventListener("click", function () { V.tray = false; drawTray(); drawStage(); });
    if (from) {
      from.addEventListener("change", function () {
        var chosen = from.value, name = from.options[from.selectedIndex].textContent.replace(/ \(\d+ cameras?\)$/, "");
        if (!chosen) { return; }
        from.value = "";
        act({ "do": "incident", incident: chosen }, function () { say("The cameras of " + name + " are in, each where the incident has it."); });
      });
    }
  }());

  // ---- the pictures
  function reading(c) {
    if (!c.moved) { return c.has_clock ? "As its clock says" : "Where it landed"; }
    return movedWords(c) + (c.has_clock ? " than its clock" : "");
  }
  function refresh(id) {
    var c = cam(id), t = tiles[id], bar;
    if (!c || !t) { return; }
    t.tile.classList.toggle("moved", !!c.moved);
    t.pill.textContent = c.moved ? "Moved by hand" : c.placed;
    t.pill.className = "pill small" + (c.moved || c.has_clock ? "" : " warn");
    t.read.textContent = reading(c);
    if (t.back) { t.back.hidden = !c.moved; }
    if (t.slide) { t.slide.style.backgroundPositionX = (c.moved * PX) + "px"; }
    bar = document.querySelector('.mv-lane[data-cam="' + id + '"] .mvbar');
    if (bar) { bar.style.left = pct(c.start); }
    follow();
  }
  // A camera moved: at once on the page, and sent to the app when the hand
  // has rested, so a drag is one change and not fifty.
  function setMoved(id, value) {
    var c = cam(id);
    if (!c) { return; }
    value = Math.max(-DAY, Math.min(DAY, Math.round(value * 10) / 10));
    c.start = c.start - c.moved + value;
    c.moved = value;
    refresh(id);
    window.clearTimeout(waiting[id]);
    waiting[id] = window.setTimeout(function () {
      delete waiting[id];
      act({ "do": "move", video: id, moved: value }, function () { if (V.pending && !$("mv-box").hidden) { fillBox(); } }, true);
    }, 500);
  }
  function hear(id) {
    S.sound = id;
    Object.keys(tiles).forEach(function (key) {
      var on = key === id;
      tiles[key].video.muted = !on;
      tiles[key].hear.textContent = on ? "Heard" : "Hear this";
      tiles[key].hear.classList.toggle("on", on);
    });
    drawLanes();
    if (S.may_change && S.id) { act({ "do": "sound", video: id }, null, true); }
  }
  function dropOn(e, before) {
    var what = e.dataTransfer.getData("text/plain").split(":"), order, from, to;
    e.preventDefault(); e.stopPropagation();
    $("mv-stage").classList.remove("over");
    if (what[0] === "shelf") { add(what[1], before); return; }
    if (what[0] === "tile" && before && what[1] !== before) {
      order = S.cameras.map(function (c) { return c.id; });
      from = order.indexOf(what[1]); to = order.indexOf(before);
      if (from < 0 || to < 0) { return; }
      order[from] = before; order[to] = what[1];
      act({ "do": "order", order: order }, function () { say("Swapped. A clip cut now is drawn in this order."); });
    }
  }
  function makeTile(c) {
    var t = { tile: el("div", "mv-tile"), pic: el("div", "mv-pic"), video: el("video"), off: el("span", "off"), hear: button("", "Hear this") };
    var tools = el("span", "tools"), foot = el("div", "mv-foot"), top = el("div", "top"), read = el("p", "mv-read");
    var id = c.id, out, move, earlier, later;
    t.tile.setAttribute("data-cam", id);
    t.video.muted = true; t.video.playsInline = true; t.video.preload = "metadata"; t.video.src = c.media_url;
    t.video.setAttribute("aria-label", c.name);
    t.off.hidden = true;
    t.pic.appendChild(t.video); t.pic.appendChild(t.off);
    t.hear.addEventListener("click", function () { hear(id); });
    tools.appendChild(t.hear);
    if (S.may_change) {
      t.pic.draggable = true;
      t.pic.title = "Drag onto another picture to swap them, or up to the tray to take it out";
      out = button("", "Take out");
      out.addEventListener("click", function () { takeOut(id); });
      tools.appendChild(out);
      t.pic.addEventListener("dragstart", function (e) { e.dataTransfer.setData("text/plain", "tile:" + id); });
      t.tile.addEventListener("dragover", function (e) { e.preventDefault(); t.tile.classList.add("over"); });
      t.tile.addEventListener("dragleave", function () { t.tile.classList.remove("over"); });
      t.tile.addEventListener("drop", function (e) { t.tile.classList.remove("over"); dropOn(e, id); });
    }
    t.pic.appendChild(tools);
    t.tile.appendChild(t.pic);
    t.pill = el("span", "pill small");
    top.appendChild(el("b", "", c.name)); top.appendChild(t.pill); foot.appendChild(top);
    if (S.may_change) {
      move = el("div", "mv-move");
      earlier = button("btn", "Earlier"); earlier.title = "This camera's picture comes sooner";
      later = button("btn", "Later"); later.title = "This camera's picture comes later";
      t.slide = el("div", "mv-slide"); t.slide.title = "Drag left for earlier, right for later";
      earlier.addEventListener("click", function () { setMoved(id, cam(id).moved - V.step); });
      later.addEventListener("click", function () { setMoved(id, cam(id).moved + V.step); });
      t.slide.addEventListener("mousedown", function (e) {
        var from = cam(id).moved;
        t.slide.classList.add("held");
        drag(e, function (dx) { setMoved(id, from + Math.round(dx / PX / V.step) * V.step); }, function () { t.slide.classList.remove("held"); });
      });
      move.appendChild(earlier); move.appendChild(t.slide); move.appendChild(later); foot.appendChild(move);
    }
    t.read = el("b"); read.appendChild(t.read);
    if (S.may_change) {
      t.back = button("", "Put it back");
      t.back.addEventListener("click", function () { setMoved(id, 0); });
      read.appendChild(t.back);
    }
    foot.appendChild(read);
    t.tile.appendChild(foot);
    return t;
  }
  function drawStage() {
    var stage = $("mv-stage"), across = Math.max(+S.layout || 4, 2), count = S.cameras.length;
    var slots = 0, wanted = [], now = [], i;
    if (S.may_change) { slots = count < 2 ? 2 - count : (V.tray && count < S.most && count % across ? 1 : 0); }
    stage.classList.toggle("large", S.layout === "large");
    stage.style.setProperty("--mv-across", V.tray ? across : Math.min(across, Math.max(count + slots, 2)));
    // Gone from the multiview: its picture stops and leaves.
    Object.keys(tiles).forEach(function (id) {
      if (!cam(id)) { tiles[id].video.pause(); tiles[id].video.removeAttribute("src"); tiles[id].video.load(); tiles[id].tile.remove(); delete tiles[id]; }
    });
    S.cameras.forEach(function (c) { if (!tiles[c.id]) { tiles[c.id] = makeTile(c); } wanted.push(tiles[c.id].tile); });
    stage.querySelectorAll(".mv-slot, .mv-break").forEach(function (one) { one.remove(); });
    stage.querySelectorAll(".mv-tile").forEach(function (one) { now.push(one); });
    // A picture is lifted out and set down again only when the order has
    // changed, because a video taken off the page stops playing.
    if (now.length !== wanted.length || now.some(function (one, index) { return one !== wanted[index]; })) {
      wanted.forEach(function (one) { stage.appendChild(one); });
    }
    wanted.forEach(function (one, index) { one.classList.toggle("first", index === 0); });
    if (S.layout === "large" && wanted.length > 1) { stage.insertBefore(el("div", "mv-break"), wanted[1]); }
    for (i = 0; i < slots; i++) {
      stage.appendChild(el("div", "mv-slot", count ? "Drag another video here" : (i ? "and a second one here" : "Drag a video here from the tray above")));
    }
    if (!S.may_change && !count) { stage.appendChild(el("div", "mv-slot", "No videos in this multiview yet.")); }
    S.cameras.forEach(function (c) {
      var on = c.id === S.sound;
      tiles[c.id].video.muted = !on;
      tiles[c.id].hear.textContent = on ? "Heard" : "Hear this";
      tiles[c.id].hear.classList.toggle("on", on);
      refresh(c.id);
    });
    $("mv-layout").value = S.layout;
    tick();
  }
  (function () {
    var stage = $("mv-stage");
    if (!S.may_change) { return; }
    stage.addEventListener("dragover", function (e) { e.preventDefault(); stage.classList.add("over"); });
    stage.addEventListener("dragleave", function (e) { if (!stage.contains(e.relatedTarget)) { stage.classList.remove("over"); } });
    stage.addEventListener("drop", function (e) { dropOn(e, null); });
  }());

  // ---- in step: each picture follows the line
  function follow() {
    S.cameras.forEach(function (c) {
      var t = tiles[c.id], v, own, drift, going;
      if (!t) { return; }
      v = t.video; own = V.now - c.start;
      if (own < 0 || own >= c.length) {
        t.off.textContent = own < 0 ? "Not started yet" : "Ended";
        t.off.hidden = false;
        if (!v.paused) { v.pause(); }
        return;
      }
      t.off.hidden = true;
      if (v.error) { t.off.textContent = "This video could not be played."; t.off.hidden = false; return; }
      if (!v.readyState) { return; }
      drift = v.currentTime - own;
      if (V.playing && !V.held) {
        if (v.paused) {
          if (Math.abs(drift) > 0.05) { v.currentTime = own; }
          going = v.play();
          if (going && going.catch) { going.catch(function () { return null; }); }
          return;
        }
        if (Math.abs(drift) > 0.5) { v.currentTime = own; v.playbackRate = 1; return; }
        // A little out: it runs a touch fast or slow until it is back.
        v.playbackRate = Math.abs(drift) > SLACK ? Math.min(4, Math.max(0.5, 1 - Math.max(-0.1, Math.min(0.1, drift)))) : 1;
        return;
      }
      if (!v.paused) { v.pause(); }
      if (Math.abs(drift) > 0.05 && !v.seeking) { v.currentTime = own; }
    });
  }
  // A picture still fetching its next frames holds the line for the rest.
  function stalled() {
    return S.cameras.some(function (c) {
      var t = tiles[c.id], own = V.now - c.start;
      if (!t || own < 0 || own >= c.length || t.video.error) { return false; }
      return t.video.readyState < 3 || t.video.seeking;
    });
  }
  function tick() {
    var line = $("mv-nowline"), mark = $("mv-marking");
    $("mv-clock").textContent = clock(V.now);
    $("mv-day").textContent = S.cameras.length ? (S.clocked ? S.day : "No clock known: counted from the start") : "";
    if (line) { line.style.left = "calc(208px + (100% - 208px) * " + ((V.now - V.t0) / (V.t1 - V.t0)) + ")"; }
    if (mark && V.mark !== null) { mark.style.left = pct(V.mark); mark.style.width = wide(V.mark, V.now); }
  }

  // ---- the strip
  function scrub(e) {
    if (!railBox()) { return; }
    V.held = true; V.now = timeAt(e.clientX); tick(); follow();
    drag(e, function (dx, ev) { V.now = timeAt(ev.clientX); tick(); }, function () { V.held = false; follow(); });
  }
  $("mv-ruler").addEventListener("mousedown", scrub);
  function seconds(n) { return amount(Math.round(n)); }
  function drawPending() {
    var p = $("mv-pending");
    if (!p || !V.pending) { return; }
    p.style.left = pct(V.pending[0]); p.style.width = wide(V.pending[0], V.pending[1]);
    $("mv-box-span").textContent = clock(V.pending[0]) + " to " + clock(V.pending[1]) + ", " + seconds(Math.floor(V.pending[1]) - Math.floor(V.pending[0]));
  }
  function drawRuler() {
    var marks = $("mv-ruler-marks"), i, t, words;
    marks.textContent = "";
    if (!S.cameras.length) { return; }
    for (i = 0; i <= 5; i++) {
      t = V.t0 + (V.t1 - V.t0) * i / 5;
      words = clock(t);
      marks.appendChild(el("span", "", V.t1 - V.t0 > 600 ? words.slice(0, 5) : words));
    }
  }
  function drawLanes() {
    var lanes = $("mv-lanes"), track, rail, m, p, cut, cr, line;
    lanes.textContent = "";
    drawRuler();
    if (S.may_change) {
      track = el("div", "mv-lane track"); track.appendChild(el("span", "", "Drag to mark a clip"));
      rail = el("div", "rail");
      rail.appendChild(el("em", "", V.pending || V.mark !== null ? "" : "Drag along here, or press Clip"));
      if (V.mark !== null) { m = el("i"); m.id = "mv-marking"; rail.appendChild(m); }
      if (V.pending) {
        p = el("i", "pending"); p.id = "mv-pending";
        ["a", "b"].forEach(function (end, which) {
          var h = el("u", end);
          h.title = "Drag to move where the clip " + (which ? "ends" : "starts");
          h.addEventListener("mousedown", function (e) {
            e.stopPropagation();
            drag(e, function (dx, ev) {
              var t = timeAt(ev.clientX);
              if (which) { V.pending[1] = Math.max(V.pending[0] + P.shortest, t); } else { V.pending[0] = Math.min(V.pending[1] - P.shortest, t); }
              drawPending();
            }, fillBox);
          });
          p.appendChild(h);
        });
        rail.appendChild(p);
      }
      track.appendChild(rail); lanes.appendChild(track);
      rail.addEventListener("mousedown", function (e) {
        var a;
        if (S.cameras.length < 2) { say("A multiview needs two videos before a clip can be cut from it.", true); return; }
        a = timeAt(e.clientX); V.pending = null; $("mv-box").hidden = true;
        drag(e, function (dx, ev) {
          var b = timeAt(ev.clientX), fresh = !V.pending;
          if (Math.abs(b - a) < P.shortest) { return; }
          V.pending = [Math.min(a, b), Math.max(a, b)];
          if (fresh) { drawLanes(); }
          drawPending();
        }, function () { if (V.pending) { openBox(); } else { drawLanes(); } });
      });
    }
    S.cameras.forEach(function (c, index) {
      var lane = el("div", "mv-lane"), name = el("span", "", c.name), r = el("div", "rail"), bar = el("i", "mvbar mv-k" + (index % 8 + 1));
      lane.setAttribute("data-cam", c.id);
      if (S.sound === c.id) { name.appendChild(el("small", "", " heard")); }
      lane.appendChild(name);
      bar.style.left = pct(c.start); bar.style.width = wide(c.start, endOf(c));
      r.appendChild(bar); lane.appendChild(r); lanes.appendChild(lane);
      if (S.may_change) {
        bar.title = "Drag sideways to move this camera earlier or later";
        bar.addEventListener("mousedown", function (e) {
          var from = c.moved, per = (V.t1 - V.t0) / r.getBoundingClientRect().width;
          e.stopPropagation(); bar.classList.add("held");
          // The line's edges stay where they are while the bar is held, and
          // are set again when it is let go.
          drag(e, function (dx) { setMoved(c.id, from + Math.round(dx * per)); }, function () { bar.classList.remove("held"); extent(); V.now = clamp(V.now); drawLanes(); });
        });
      }
      r.addEventListener("mousedown", scrub);
    });
    if (S.cameras.length) {
      cut = el("div", "mv-lane cut"); cut.appendChild(el("span", "", "Clips cut from it")); cr = el("div", "rail");
      S.clips.forEach(function (one) {
        var i = el("i");
        i.style.left = pct(one.from); i.style.width = "max(5px, " + wide(one.from, one.until) + ")";
        i.title = one.title + ", " + clock(one.from) + " to " + clock(one.until);
        cr.appendChild(i);
      });
      cut.appendChild(cr); lanes.appendChild(cut);
    }
    line = el("div", "mv-line"); line.id = "mv-nowline"; lanes.appendChild(line);
    drawPending(); tick();
  }

  // ---- playing
  function drawPlay() { $("mv-play").textContent = V.playing ? "Pause" : "Play"; }
  function play(on) { V.playing = on; drawPlay(); follow(); }
  // The line moves by the clock on the wall, whichever of the two timers
  // comes round: a page left in the background still gets the slower one.
  var last = window.performance.now();
  function advance() {
    var ms = window.performance.now(), passed = Math.min(1.5, (ms - last) / 1000);
    last = ms;
    if (!V.playing || V.held || stalled()) { return; }
    V.now = Math.min(V.t1, V.now + passed);
    if (V.now >= V.t1) { play(false); }
    tick();
  }
  function frame() { advance(); window.requestAnimationFrame(frame); }
  window.requestAnimationFrame(frame);
  window.setInterval(function () { advance(); follow(); }, 200);
  $("mv-play").addEventListener("click", function () {
    if (!S.cameras.length) { say("Drag a video in first.", true); return; }
    if (!V.playing && V.now >= V.t1) { V.now = V.t0; }
    play(!V.playing);
  });
  document.querySelectorAll("[data-skip]").forEach(function (b) {
    b.addEventListener("click", function () { V.now = clamp(V.now + (+b.getAttribute("data-skip"))); tick(); follow(); });
  });
  document.addEventListener("keydown", function (e) {
    var inside = e.target.closest && e.target.closest("input, select, textarea, button, a, [contenteditable]");
    if (e.key === " " && !inside && S.cameras.length) { e.preventDefault(); $("mv-play").click(); }
  });
  $("mv-layout").addEventListener("change", function () {
    S.layout = this.value; drawStage();
    if (S.may_change && S.id) { act({ "do": "layout", layout: S.layout }, null, true); }
  });
  if ($("mv-step")) { $("mv-step").addEventListener("change", function () { V.step = +this.value; }); }

  // ---- a clip from it
  function running(c) { return V.pending && c.start < V.pending[1] && endOf(c) > V.pending[0]; }
  function fillBox() {
    var cams = $("mv-box-cams"), sound = $("mv-box-sound"), was = {}, heard = sound.value || S.sound, any = false;
    if (!V.pending) { return; }
    cams.querySelectorAll("input").forEach(function (one) { was[one.value] = one.checked; });
    cams.textContent = ""; sound.textContent = "";
    S.cameras.forEach(function (c) {
      var label = el("label", "tick"), tick = el("input"), here = running(c), option;
      tick.type = "checkbox"; tick.value = c.id; tick.disabled = !here;
      tick.checked = here && was[c.id] !== false;
      tick.addEventListener("change", fillBox);
      label.appendChild(tick);
      label.appendChild(document.createTextNode(" " + c.name + (c.moved ? ", " + movedWords(c) : "") + (here ? "" : ", not running then")));
      cams.appendChild(label);
      if (tick.checked) {
        option = el("option", "", c.name); option.value = c.id; option.selected = c.id === heard;
        sound.appendChild(option); any = true;
      }
    });
    $("mv-box-save").disabled = !any;
    $("mv-box-clock-label").hidden = !S.clocked;
    drawPending();
  }
  function openBox() { $("mv-box").hidden = false; drawLanes(); fillBox(); }
  function closeBox() { V.pending = null; $("mv-box").hidden = true; drawLanes(); }
  (function () {
    var clip = $("mv-clip");
    if (!clip) { return; }
    clip.addEventListener("click", function () {
      var a, b;
      if (S.cameras.length < 2) { say("A multiview needs two videos before a clip can be cut from it.", true); return; }
      if (V.mark === null) {
        V.pending = null; $("mv-box").hidden = true;
        V.mark = V.now; clip.textContent = "End the clip here"; clip.classList.add("clipping");
        if (!V.playing) { play(true); }
        drawLanes();
        return;
      }
      a = V.mark; b = V.now; V.mark = null;
      clip.textContent = "Clip"; clip.classList.remove("clipping");
      play(false);
      if (b - a < P.shortest) { drawLanes(); say("A clip is at least a second long.", true); return; }
      V.pending = [a, b]; openBox();
    });
    $("mv-box-cancel").addEventListener("click", closeBox);
    $("mv-box-save").addEventListener("click", function () {
      var ticked = [], save = this;
      $("mv-box-cams").querySelectorAll("input:checked").forEach(function (one) { ticked.push(one.value); });
      if (V.pending[1] - V.pending[0] > P.longest) { say("A clip may be up to " + Math.floor(P.longest / 60) + " minutes long.", true); return; }
      save.disabled = true;
      post("/multiview/" + S.id + "/clip", {
        from: V.pending[0], until: V.pending[1], cameras: ticked, sound: $("mv-box-sound").value,
        layout: S.layout === "large" ? "focus" : "grid", title: $("mv-box-title").value,
        burn_clock: $("mv-box-clock").checked, burn_ids: $("mv-box-ids").checked
      }).then(function (answer) {
        return answer.json().then(function (said) {
          save.disabled = false;
          if (!answer.ok) { say(said.error || "The clip was not saved.", true); return; }
          S.clips = said.state.clips;
          $("mv-box-title").value = "";
          closeBox();
          say(said.said);
        });
      }).catch(function () { save.disabled = false; silent(); });
    });
  }());

  // ---- the name, and an incident of it
  (function () {
    var rename = $("mv-rename"), form = $("mv-name-form"), input = $("mv-name-input"), make = $("mv-make-incident");
    function shut() { form.hidden = true; $("mv-name").hidden = false; }
    if (rename) {
      rename.addEventListener("click", function () {
        if (!S.id) { say("Drag a video in first, then give it a name.", true); return; }
        input.value = S.name; form.hidden = false; $("mv-name").hidden = true; input.focus(); input.select();
      });
      $("mv-name-cancel").addEventListener("click", shut);
      form.addEventListener("submit", function (e) {
        e.preventDefault();
        if (!input.value.trim()) { say("Give it a name.", true); return; }
        act({ "do": "rename", name: input.value.trim() }, shut);
      });
    }
    if (make) {
      make.addEventListener("click", function () {
        var count = S.cameras.length;
        if (!S.incident.ready) { say(S.incident.why || "An incident needs two videos.", true); return; }
        UI.confirm({
          title: "Make an incident of these videos?",
          body: "The " + count + " videos of this multiview become the cameras of a new incident called " + S.name + ", each where it sits here. The multiview stays as it is.",
          ok: "Make an incident"
        }).then(function (yes) {
          if (!yes) { return; }
          post("/multiview/" + S.id + "/incident").then(function (answer) {
            return answer.json().then(function (said) {
              if (!answer.ok) { say(said.error || "The incident was not made.", true); return; }
              window.location.href = said.url;
            });
          }).catch(silent);
        });
      });
    }
  }());

  function drawAll() { drawTray(); drawStage(); drawLanes(); }
  take(S);
  drawPlay();
}());

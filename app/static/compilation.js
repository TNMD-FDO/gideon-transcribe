// The arranging page of a Compilation (Phase 13 chapter 11): the clips that
// will be in it, in order, the case's other clips beside them, and a preview
// that plays the clips' own files in that order with the card, the corner
// line and the captions drawn over them, before anything is made. Nothing is
// saved until Make the compilation is pressed.

(function () {
  "use strict";

  var holder = document.getElementById("cp-data");
  if (!holder) { return; }
  var data = JSON.parse(holder.textContent);
  var BY_ID = {};
  data.clips.forEach(function (c) { BY_ID[c.id] = c; });
  var CARD = Number(data.card_seconds) || 3;

  var S = { ids: data.order.slice(), cards: !!data.cards, corner: !!data.corner, captions: !!data.captions, lead: !!data.lead, own: data.own || "" };
  // The title card at the start (Phase 13 chapter 13): how long it stays up.
  var LEAD = Number(data.lead_seconds) || 4;
  var hist = [];
  var now = 0;
  var phase = "clip";
  var running = false;
  var cardTimer = null;
  var shownId = null;

  var pieces = document.getElementById("cp-pieces");
  var others = document.getElementById("cp-others");
  var strip = document.getElementById("cp-strip");
  var video = document.getElementById("cp-video");
  var face = document.getElementById("cp-face");
  var corner = document.getElementById("cp-corner");
  var caption = document.getElementById("cp-caption");
  var makeButton = document.getElementById("cp-make");
  var problem = document.getElementById("cp-problem");
  var title = document.getElementById("cp-title");

  function cookie(name) {
    var found = document.cookie.match("(^|;)\\s*" + name + "\\s*=\\s*([^;]+)");
    return found ? found.pop() : "";
  }

  // Small makers: every word reaches the page as text, never as markup.
  function el(tag, cls, text) {
    var one = document.createElement(tag);
    if (cls) { one.className = cls; }
    if (text !== undefined && text !== null) { one.textContent = text; }
    return one;
  }
  function icon(name) {
    var box = document.createElement("span");
    box.innerHTML = UI.icon(name);
    return box.firstChild;
  }
  function grip() {
    var svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("width", "12");
    svg.setAttribute("height", "20");
    svg.setAttribute("viewBox", "0 0 12 20");
    svg.setAttribute("aria-hidden", "true");
    [[3, 4], [9, 4], [3, 10], [9, 10], [3, 16], [9, 16]].forEach(function (at) {
      var dot = document.createElementNS("http://www.w3.org/2000/svg", "circle");
      dot.setAttribute("cx", at[0]);
      dot.setAttribute("cy", at[1]);
      dot.setAttribute("r", "1.6");
      dot.setAttribute("fill", "currentColor");
      svg.appendChild(dot);
    });
    return svg;
  }

  // A length a person reads, as the server spells it: 45 s, 1 min 37 s.
  function spell(seconds) {
    var whole = Math.round(seconds || 0);
    var hours = Math.floor(whole / 3600);
    var minutes = Math.floor((whole % 3600) / 60);
    var secs = whole % 60;
    if (hours) { return hours + " h" + (minutes ? " " + minutes + " min" : ""); }
    if (minutes) { return minutes + " min" + (secs ? " " + secs + " s" : ""); }
    return secs + " s";
  }
  function two(n) { return (n < 10 ? "0" : "") + n; }
  // A place in the compilation: 00:03, 12:40, 1:02:05.
  function clock(seconds) {
    var whole = Math.floor(seconds || 0);
    var hours = Math.floor(whole / 3600);
    var rest = two(Math.floor((whole % 3600) / 60)) + ":" + two(whole % 60);
    return hours ? hours + ":" + rest : rest;
  }
  // A time of day or a recording's own time: 00:03:02.
  function hms(seconds) {
    var whole = Math.floor(seconds || 0) % 86400;
    return two(Math.floor(whole / 3600)) + ":" + two(Math.floor((whole % 3600) / 60)) + ":" + two(whole % 60);
  }

  // Sums for the joined file.
  function recorded() { return S.ids.reduce(function (sum, id) { return sum + Number(BY_ID[id].seconds); }, 0); }
  function whole() { return recorded() + (S.cards ? S.ids.length * CARD : 0) + (S.lead && S.ids.length ? LEAD : 0); }
  function startOf(index) {
    var at = 0, i;
    for (i = 0; i < index; i += 1) { at += Number(BY_ID[S.ids[i]].seconds) + (S.cards ? CARD : 0); }
    return at + (S.cards ? CARD : 0) + (S.lead ? LEAD : 0);
  }

  function still(c) {
    var box = el("span", "cp-still" + (c.still ? "" : " sound"));
    var picture;
    if (c.still) {
      picture = document.createElement("img");
      picture.alt = "";
      picture.loading = "lazy";
      picture.draggable = false;
      picture.addEventListener("error", function () { picture.hidden = true; });
      picture.src = c.still;
      box.appendChild(picture);
    } else {
      box.appendChild(icon("sound"));
    }
    box.appendChild(el("span", "cp-len", c.length));
    return box;
  }
  function fromLine(c) {
    var line = el("div", "cp-from muted small");
    line.appendChild(document.createTextNode(c.where + " \u00b7 "));
    line.appendChild(el("span", "mono", c.span));
    return line;
  }

  // The card a clip gets, as the file will carry it.
  function cardFace(c, index, soundOnly) {
    var inner = el("div");
    inner.appendChild(el("div", "n", (index + 1) + " of " + S.ids.length));
    inner.appendChild(el("div", "ti", c.title));
    inner.appendChild(el("div", null, c.where));
    inner.appendChild(el("div", "mono", (c.short ? c.short + ", " : "") + c.span));
    if (soundOnly) { inner.appendChild(el("div", "n", "sound only")); }
    return inner;
  }

  // The lists -----------------------------------------------------------------

  function drawPieces() {
    pieces.textContent = "";
    pieces.classList.toggle("empty", S.ids.length === 0);
    if (!S.ids.length) {
      pieces.appendChild(el("li", "cp-empty", "Nothing in it yet. Press Add on a clip below, or drag one here."));
      return;
    }
    S.ids.forEach(function (id, i) {
      var c = BY_ID[id];
      var row = el("li", "cp-piece" + (i === now ? " now" : ""));
      var what = el("div");
      var at = el("div", "cp-at");
      var moves = el("span", "cp-moves");
      var up = el("button", "btn small");
      var down = el("button", "btn small");
      var out = el("button", "small ghost cp-out", "Leave out");
      var handle = el("span", "cp-grip");
      row.dataset.i = String(i);
      row.title = "Drag to move this clip";
      handle.appendChild(grip());
      row.appendChild(handle);
      row.appendChild(el("span", "cp-n", String(i + 1)));
      row.appendChild(still(c));
      what.appendChild(el("b", null, c.title));
      what.appendChild(fromLine(c));
      if (c.kind === "sound") { what.appendChild(el("div", "small muted", "Sound only: its title stays up while it plays.")); }
      if (c.captioned) { what.appendChild(el("div", "small muted", "Captions are already burned into this clip.")); }
      row.appendChild(what);
      at.appendChild(el("span", "muted", "starts "));
      at.appendChild(el("span", "mono", clock(startOf(i))));
      at.appendChild(el("div", "muted", spell(c.seconds)));
      row.appendChild(at);
      up.type = "button";
      up.dataset.up = String(i);
      up.disabled = i === 0;
      up.title = "Move earlier";
      up.setAttribute("aria-label", "Move " + c.title + " earlier");
      up.appendChild(icon("chevron-down"));
      up.classList.add("cp-up");
      down.type = "button";
      down.dataset.down = String(i);
      down.disabled = i === S.ids.length - 1;
      down.title = "Move later";
      down.setAttribute("aria-label", "Move " + c.title + " later");
      down.appendChild(icon("chevron-down"));
      moves.appendChild(up);
      moves.appendChild(down);
      row.appendChild(moves);
      out.type = "button";
      out.dataset.drop = String(i);
      out.setAttribute("aria-label", "Leave " + c.title + " out");
      row.appendChild(out);
      pieces.appendChild(row);
    });
  }

  function drawOthers() {
    var spare = data.clips.filter(function (c) { return S.ids.indexOf(c.id) === -1; });
    var words = document.getElementById("cp-spare-words");
    var full = S.ids.length >= data.most;
    others.textContent = "";
    if (!data.clips.length) { words.textContent = "This case has no clips yet. Save some on a recording first."; }
    else if (!spare.length) { words.textContent = "Every clip in this case is in it."; }
    else {
      words.textContent = spare.length + " more clip" + (spare.length === 1 ? "" : "s") + " in this case. " +
        (full ? "A compilation holds " + data.most + " clips at most." : "Press Add, or drag one into the order.");
    }
    spare.forEach(function (c) {
      var waits = !c.ready;
      var box = el("div", "cp-other" + (waits ? " waits" : ""));
      var what = el("div");
      var handle = el("span", "cp-grip");
      var add;
      box.dataset.id = c.id;
      if (!waits) { box.title = "Drag into the order, or press Add"; handle.appendChild(grip()); }
      box.appendChild(handle);
      box.appendChild(still(c));
      what.appendChild(el("b", null, c.title));
      what.appendChild(fromLine(c));
      box.appendChild(what);
      if (waits) {
        box.appendChild(el("span", "pill" + (c.shown_state === "Failed" ? " danger" : " translate"), c.shown_state));
      } else {
        add = el("button", "btn small");
        add.type = "button";
        add.dataset.add = c.id;
        add.disabled = full;
        add.setAttribute("aria-label", "Add " + c.title);
        add.appendChild(icon("plus"));
        add.appendChild(document.createTextNode(" Add"));
        box.appendChild(add);
      }
      others.appendChild(box);
    });
  }

  function drawStrip() {
    strip.textContent = "";
    if (S.lead && S.ids.length) {
      var lead = el("span", "t" + (phase === "lead" ? " now" : ""), "T");
      lead.style.flex = LEAD + " 1 0";
      lead.title = "The title card";
      strip.appendChild(lead);
    }
    S.ids.forEach(function (id, i) {
      var c = BY_ID[id];
      var card, block;
      if (S.cards) {
        card = el("span", "c" + (i === now && phase === "card" ? " now" : ""));
        card.dataset.card = String(i);
        card.style.flex = CARD + " 1 0";
        card.title = "The card before clip " + (i + 1);
        strip.appendChild(card);
      }
      block = el("span", "p" + (i === now && phase === "clip" ? " now" : ""), String(i + 1));
      block.dataset.piece = String(i);
      block.style.flex = Math.max(1, Number(c.seconds)) + " 1 0";
      block.title = c.title;
      strip.appendChild(block);
    });
    document.getElementById("cp-end").textContent = clock(whole());
  }

  function drawHead() {
    var count = S.ids.length;
    var sum = document.getElementById("cp-sum");
    var said = "";
    sum.textContent = "";
    sum.appendChild(el("b", null, spell(whole())));
    sum.appendChild(document.createTextNode(" \u00b7 " + count + " clip" + (count === 1 ? "" : "s")));
    if (count > data.most) { said = "A compilation holds " + data.most + " clips at most. Leave some out."; }
    else if (whole() > data.longest) { said = "That would be " + spell(whole()) + ". A compilation is two hours long at most; leave a clip out."; }
    problem.textContent = said;
    problem.hidden = !said;
    makeButton.disabled = count < data.least || !!said;
    makeButton.title = count < data.least ? "It takes two clips or more" : "";
    document.getElementById("cp-undo").disabled = hist.length === 0;
    document.getElementById("cp-bywhen").disabled = count < 2;
    document.getElementById("cp-play").disabled = count === 0;
  }

  // The preview -----------------------------------------------------------------

  function sayCorner(c) {
    var shown = S.corner && c && c.kind !== "sound" && !(phase === "card" && S.cards) && phase !== "lead";
    corner.hidden = !shown;
    if (!shown) { return; }
    // The name gives way on a narrow preview; the running time never does.
    corner.textContent = "";
    corner.appendChild(el("span", "nm", String(c.where).slice(0, 80)));
    if (c.runs_from !== null && c.runs_from !== undefined) {
      corner.appendChild(el("span", "tm", hms(Number(c.runs_from) + (video.currentTime || 0))));
    }
  }
  function sayCaption(c) {
    var at = video.currentTime || 0;
    var said = null;
    if (S.captions && c && !c.captioned && !(phase === "card" && S.cards) && phase !== "lead") {
      (c.said || []).forEach(function (line) {
        if (at >= Number(line.from) && at < Number(line.until)) { said = line; }
      });
    }
    caption.hidden = !said;
    caption.textContent = said ? (said.who ? said.who + ": " : "") + said.words : "";
  }

  // What the joined file shows at the place chosen: a card, or the clip with
  // whatever is put on its picture.
  function drawScreen() {
    var c = BY_ID[S.ids[now]];
    var words = document.getElementById("cp-now-words");
    var asCard = !!c && phase === "card" && S.cards;
    var soundOnly = !!c && c.kind === "sound";
    face.textContent = "";
    if (!c) {
      face.hidden = false;
      face.appendChild(el("div", "n", "Nothing in it yet."));
      video.removeAttribute("src");
      video.removeAttribute("poster");
      video.load();
      shownId = null;
      corner.hidden = true;
      caption.hidden = true;
      words.textContent = "";
      return;
    }
    if (phase === "lead" && S.lead) {
      var inner = el("div", "cp-titlecard");
      inner.appendChild(el("div", "ti", title.value.trim() || data.next_title || "Compilation"));
      if (S.own.trim()) { inner.appendChild(el("div", "own", S.own.trim())); }
      inner.appendChild(el("div", "n", S.ids.length + (S.ids.length === 1 ? " clip, " : " clips, ") + spell(whole())));
      face.className = "cp-cardface cp-titleface";
      face.hidden = false;
      face.appendChild(inner);
      words.textContent = "the title card";
      corner.hidden = true;
      caption.hidden = true;
      video.removeAttribute("poster");
      shownId = null;
      return;
    }
    face.className = "cp-cardface";
    words.textContent = (asCard ? "the card before clip " : "clip ") + (now + 1) + " of " + S.ids.length;
    face.hidden = !(asCard || soundOnly);
    if (asCard || soundOnly) { face.appendChild(cardFace(c, now, soundOnly && !asCard)); }
    if (shownId !== c.id) {
      shownId = c.id;
      if (c.still) { video.poster = c.still; } else { video.removeAttribute("poster"); }
      video.src = c.url;
    }
    sayCorner(c);
    sayCaption(c);
  }

  function stop() {
    running = false;
    if (cardTimer) { window.clearTimeout(cardTimer); cardTimer = null; }
    video.pause();
    document.getElementById("cp-play-words").textContent = "Play the preview";
    document.getElementById("cp-play-icon").hidden = false;
    document.getElementById("cp-stop-icon").hidden = true;
  }

  function playClip() {
    var started;
    phase = "clip";
    drawStrip();
    drawScreen();
    try { video.currentTime = 0; } catch (ignored) { /* not loaded yet: it starts at zero */ }
    started = video.play();
    if (started && started.catch) { started.catch(function () { stop(); }); }
  }

  function step() {
    if (!running) { return; }
    if (now >= S.ids.length) { now = Math.max(0, S.ids.length - 1); stop(); draw(); return; }
    if (S.cards) {
      phase = "card";
      video.pause();
      drawPieces();
      drawStrip();
      drawScreen();
      cardTimer = window.setTimeout(function () { cardTimer = null; if (running) { playClip(); } }, CARD * 1000);
    } else {
      drawPieces();
      playClip();
    }
  }

  function play() {
    if (running) { stop(); phase = "clip"; draw(); return; }
    if (!S.ids.length) { return; }
    running = true;
    now = 0;
    phase = "clip";
    document.getElementById("cp-play-words").textContent = "Stop";
    document.getElementById("cp-play-icon").hidden = true;
    document.getElementById("cp-stop-icon").hidden = false;
    if (S.lead) {
      // The title card first, for as long as the file will show it.
      phase = "lead";
      draw();
      cardTimer = window.setTimeout(function () { cardTimer = null; phase = "clip"; if (running) { step(); } }, LEAD * 1000);
      return;
    }
    step();
  }

  video.addEventListener("ended", function () {
    if (!running) { return; }
    now += 1;
    step();
  });
  video.addEventListener("timeupdate", function () {
    var c = BY_ID[S.ids[now]];
    sayCorner(c);
    sayCaption(c);
  });
  video.addEventListener("error", function () {
    if (running) { stop(); UI.toast("That clip's file could not be played here.", { problem: true }); }
  });

  function draw() {
    if (now > S.ids.length - 1) { now = Math.max(0, S.ids.length - 1); }
    drawPieces();
    drawOthers();
    drawStrip();
    drawHead();
    drawScreen();
  }

  // Changing the order ------------------------------------------------------------

  function remember() { hist.push(S.ids.slice()); if (hist.length > 30) { hist.shift(); } }
  function keepNow(id) {
    var at = S.ids.indexOf(id);
    now = at === -1 ? Math.max(0, Math.min(now, S.ids.length - 1)) : at;
  }
  function move(from, to) {
    var shown = S.ids[now], moved = S.ids[from];
    if (to < 0 || to >= S.ids.length || from === to) { return; }
    remember();
    S.ids.splice(to, 0, S.ids.splice(from, 1)[0]);
    keepNow(now === from ? moved : shown);
  }

  document.addEventListener("click", function (event) {
    var target = event.target.closest("button, a");
    var shown;
    // The title card's block, or a card's, pressed on the strip shows it.
    var block = event.target.closest(".cp-strip .t, .cp-strip .c");
    if (block) {
      stop();
      if (block.classList.contains("t")) { phase = "lead"; } else { now = Number(block.dataset.card); phase = "card"; }
      draw();
      return;
    }
    if (!target) { return; }
    if (target.dataset.up !== undefined) { stop(); move(Number(target.dataset.up), Number(target.dataset.up) - 1); phase = "clip"; draw(); return; }
    if (target.dataset.down !== undefined) { stop(); move(Number(target.dataset.down), Number(target.dataset.down) + 1); phase = "clip"; draw(); return; }
    if (target.dataset.drop !== undefined) {
      stop();
      shown = S.ids[now];
      remember();
      S.ids.splice(Number(target.dataset.drop), 1);
      keepNow(shown);
      phase = "clip";
      draw();
      return;
    }
    if (target.dataset.add !== undefined) {
      if (S.ids.length >= data.most) { return; }
      stop();
      remember();
      S.ids.push(target.dataset.add);
      now = S.ids.length - 1;
      phase = "clip";
      draw();
      return;
    }
    if (target.id === "cp-undo") {
      if (!hist.length) { return; }
      stop();
      shown = S.ids[now];
      S.ids = hist.pop();
      keepNow(shown);
      phase = "clip";
      draw();
      return;
    }
    if (target.id === "cp-bywhen") {
      stop();
      shown = S.ids[now];
      remember();
      S.ids.sort(function (a, b) { return BY_ID[a].when_key < BY_ID[b].when_key ? -1 : (BY_ID[a].when_key > BY_ID[b].when_key ? 1 : 0); });
      keepNow(shown);
      phase = "clip";
      draw();
      return;
    }
    if (target.id === "cp-play") { play(); return; }
    if (target.id === "cp-make") { make(); }
  });

  document.addEventListener("change", function (event) {
    var target = event.target;
    if (target.id === "cp-cards") { S.cards = target.checked; stop(); phase = S.cards ? "card" : "clip"; draw(); }
    if (target.id === "cp-corner-on") { S.corner = target.checked; stop(); phase = "clip"; draw(); }
    if (target.id === "cp-captions") { S.captions = target.checked; stop(); phase = "clip"; draw(); }
    if (target.id === "cp-lead") {
      S.lead = target.checked;
      stop();
      phase = S.lead ? "lead" : "clip";
      document.getElementById("cp-own").disabled = !S.lead;
      draw();
    }
  });
  // Typing the title or the second line shows the card they are on.
  document.addEventListener("input", function (event) {
    if (event.target.id === "cp-own") { S.own = event.target.value; stop(); phase = "lead"; draw(); }
    if (event.target.id === "cp-title" && S.lead) { stop(); phase = "lead"; draw(); }
  });

  // Dragging: a clip of the order up or down, a block of the strip along it,
  // a clip not yet in it into the order. A line shows where it will land. A
  // press that does not move chooses the clip for the preview.
  var drag = null;
  var ghost = null;
  var line = null;
  function centre(box, along) { return along === "x" ? box.left + box.width / 2 : box.top + box.height / 2; }
  function placeAt(x, y) {
    var along = drag.kind === "block" ? "x" : "y";
    var into = along === "x" ? strip : pieces;
    var items = Array.prototype.slice.call(into.querySelectorAll(along === "x" ? ".p" : ".cp-piece"));
    var box = into.getBoundingClientRect();
    var inside = x > box.left - 40 && x < box.right + 40 && y > box.top - 50 && y < box.bottom + 50;
    var index = 0, mark, edge;
    if (!line) { line = el("div", "cp-dropline"); document.body.appendChild(line); }
    drag.to = null;
    line.hidden = !inside;
    if (!inside) { return; }
    items.forEach(function (one) { if ((along === "x" ? x : y) > centre(one.getBoundingClientRect(), along)) { index += 1; } });
    drag.to = index;
    mark = items[index] ? items[index].getBoundingClientRect() : (items.length ? items[items.length - 1].getBoundingClientRect() : box);
    if (along === "x") {
      edge = items[index] ? mark.left - 2 : mark.right + 1;
      line.style.left = (edge - 1) + "px";
      line.style.top = (box.top - 4) + "px";
      line.style.width = "3px";
      line.style.height = (box.height + 8) + "px";
    } else {
      edge = items[index] ? mark.top : (items.length ? mark.bottom : mark.top + 4);
      line.style.left = box.left + "px";
      line.style.top = (edge - 2) + "px";
      line.style.width = box.width + "px";
      line.style.height = "3px";
    }
  }
  document.addEventListener("mousedown", function (event) {
    var hit;
    if (event.button !== 0) { return; }
    if (event.target.closest("button, input, a, label, select, video")) { return; }
    hit = event.target.closest(".cp-piece, .cp-other:not(.waits), #cp-strip .p");
    if (!hit) { return; }
    drag = {
      el: hit, x: event.clientX, y: event.clientY, on: false, to: null,
      kind: hit.classList.contains("cp-piece") ? "piece" : (hit.classList.contains("cp-other") ? "other" : "block"),
      from: hit.dataset.i !== undefined ? Number(hit.dataset.i) : (hit.dataset.piece !== undefined ? Number(hit.dataset.piece) : null),
      id: hit.dataset.id
    };
    event.preventDefault();
  });
  document.addEventListener("mousemove", function (event) {
    var c;
    if (!drag) { return; }
    if (!drag.on) {
      if (Math.abs(event.clientX - drag.x) + Math.abs(event.clientY - drag.y) < 6) { return; }
      stop();
      drag.on = true;
      drag.el.classList.add("cp-lifted");
      document.body.classList.add("cp-dragging");
      c = BY_ID[drag.kind === "other" ? drag.id : S.ids[drag.from]];
      ghost = el("div", "cp-ghost", c.title);
      document.body.appendChild(ghost);
    }
    ghost.style.left = (event.clientX + 14) + "px";
    ghost.style.top = (event.clientY + 10) + "px";
    placeAt(event.clientX, event.clientY);
  });
  document.addEventListener("mouseup", function () {
    var done = drag, to;
    if (!done) { return; }
    drag = null;
    if (ghost) { ghost.remove(); ghost = null; }
    if (line) { line.remove(); line = null; }
    document.body.classList.remove("cp-dragging");
    if (!done.on) {
      // A press without a move: the clip is shown in the preview.
      if (done.kind !== "other") { stop(); now = done.from; phase = "clip"; draw(); }
      return;
    }
    if (done.to !== null) {
      if (done.kind === "other") {
        if (S.ids.length < data.most) {
          remember();
          S.ids.splice(done.to, 0, done.id);
          now = done.to;
        }
      } else {
        to = done.to > done.from ? done.to - 1 : done.to;
        move(done.from, to);
      }
    }
    phase = "clip";
    draw();
  });

  // Making it ---------------------------------------------------------------------

  function make() {
    if (makeButton.disabled) { return; }
    stop();
    makeButton.disabled = true;
    fetch(data.make_url, {
      method: "POST",
      headers: { "X-CSRFToken": cookie("csrftoken"), "Content-Type": "application/json" },
      body: JSON.stringify({
        title: title.value,
        clips: S.ids,
        cards: S.cards,
        corner: S.corner,
        captions: S.captions,
        title_card: S.lead,
        title_line: S.lead ? S.own : "",
        replace: data.replace || ""
      })
    }).then(function (answer) {
      return answer.json().catch(function () { return {}; }).then(function (told) {
        if (answer.ok && told.url) {
          window.location.assign(told.url);
          return;
        }
        problem.textContent = told.error || "That did not work; nothing was made.";
        problem.hidden = false;
        makeButton.disabled = false;
      });
    }).catch(function () {
      problem.textContent = "The app could not be reached; nothing was made.";
      problem.hidden = false;
      makeButton.disabled = false;
    });
  }

  // The page as it opens.
  title.value = data.title || "";
  document.getElementById("cp-cards").checked = S.cards;
  document.getElementById("cp-corner-on").checked = S.corner;
  document.getElementById("cp-captions").checked = S.captions;
  document.getElementById("cp-lead").checked = S.lead;
  document.getElementById("cp-own").value = S.own;
  document.getElementById("cp-own").disabled = !S.lead;
  if (S.lead && S.ids.length) { phase = "lead"; }
  (function () {
    var gone = document.getElementById("cp-gone");
    var names = (data.gone || []).filter(function (one) { return one; });
    if (!data.gone || !data.gone.length) { return; }
    gone.textContent = (data.gone.length === 1 ? "One clip that was in it is" : data.gone.length + " clips that were in it are") +
      " no longer in this case or not ready, and " + (data.gone.length === 1 ? "is" : "are") + " left out" +
      (names.length ? ": " + names.join("; ") + "." : ".");
    gone.hidden = false;
  })();
  draw();
})();

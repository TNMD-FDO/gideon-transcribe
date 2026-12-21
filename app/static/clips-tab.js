// The case's Clips tab (v1.305.0): a clip pressed plays in the pane beside the
// list with the words said in it, the chips and the find box narrow the list,
// Show by puts it under days, recordings or nothing, and ticked clips get a
// bar to download or delete them together. Re-render and Delete of one clip
// stay in clips.js.

(function () {
  "use strict";

  var list = document.getElementById("ct-list");
  var pane = document.getElementById("ct-pane");
  if (!list || !pane) { return; }

  var find = document.getElementById("ct-find");
  var by = document.getElementById("ct-by");
  var chips = document.getElementById("ct-chips");
  var none = document.getElementById("ct-none");
  var bar = document.getElementById("ct-bar");
  var rows = Array.prototype.slice.call(list.querySelectorAll(".ct-row"));
  var filter = "all";
  var chosen = null;

  function cookie(name) {
    var found = document.cookie.match("(^|;)\\s*" + name + "\\s*=\\s*([^;]+)");
    return found ? found.pop() : "";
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

  function source(row) { return row.querySelector("template.ct-pane-src"); }

  // The pane ------------------------------------------------------------------

  function show(row, quietly) {
    var from = source(row);
    if (!from) { return; }
    chosen = row;
    // A clip shown ends a run of the ticked clips and drops an end that was
    // moved and not saved.
    run = null;
    moved = { start: 0, end: 0 };
    kept = null;
    rows.forEach(function (one) { one.classList.toggle("on", one === row); one.classList.remove("playing"); });
    // A compilation shown in the pane gives up the light too.
    Array.prototype.forEach.call(document.querySelectorAll(".cm-row.on"), function (one) { one.classList.remove("on"); });
    pane.textContent = "";
    pane.appendChild(from.content.cloneNode(true));
    startSpan();
    if (!quietly) { row.focus({ preventScroll: true }); }
  }

  // The line being said is lit while the file plays. A player's events do
  // not bubble, so they are heard on their way down. While a new start and
  // end are tried the player is the recording's own, so the lines are told
  // by their times on the recording, and the player stops at the new end.
  pane.addEventListener("timeupdate", function (event) {
    var at = event.target.currentTime;
    var box = pane.querySelector(".ct-said");
    var trying = event.target.classList && event.target.classList.contains("ct-trying");
    if (trying && at >= Number(event.target.dataset.to)) { event.target.pause(); }
    if (!box) { return; }
    Array.prototype.forEach.call(box.querySelectorAll(".ct-line"), function (line) {
      var now = trying ?
        (!line.hidden && at >= Number(line.dataset.start) && at < Number(line.dataset.end)) :
        (line.dataset.from !== undefined && at >= Number(line.dataset.from) && at < Number(line.dataset.until));
      if (now && !line.classList.contains("now")) {
        box.scrollTop = Math.max(0, line.offsetTop - box.clientHeight / 2);
      }
      line.classList.toggle("now", now);
    });
  }, true);

  // A line pressed takes the file to that moment.
  pane.addEventListener("click", function (event) {
    var line = event.target.closest(".ct-line");
    var player = pane.querySelector(".ct-player");
    var step = event.target.closest(".ct-span [data-step]");
    var box = spanBox();
    if (line && player && player.classList.contains("ct-trying")) { player.currentTime = Number(line.dataset.start); return; }
    if (line && player && line.dataset.from !== undefined) { player.currentTime = Number(line.dataset.from); return; }

    if (step && box) { nudge(box, step.closest(".ln").dataset.edge, Number(step.dataset.step)); return; }
    if (box && event.target.closest(".ct-span-try")) { tryIt(box); return; }
    if (box && event.target.closest(".ct-span-save")) { saveSpan(box); return; }
    if (box && event.target.closest(".ct-span-back")) { moved = { start: 0, end: 0 }; stopTry(); drawSpan(box); return; }

    if (event.target.closest("[data-run]")) { runDoes(event.target.closest("[data-run]").dataset.run); return; }

    if (event.target.closest(".ct-rename")) { rename(); return; }
    if (event.target.closest(".ct-rename-cancel")) {
      pane.querySelector(".ct-rename-form[data-clip]").hidden = true;
    }
  });

  // Rename: the title and the note, which renders nothing.
  function rename() {
    var form = pane.querySelector(".ct-rename-form[data-clip]");
    if (!form) { return; }
    form.hidden = false;
    form.elements.title.focus();
    form.elements.title.select();
  }

  pane.addEventListener("submit", function (event) {
    var form = event.target.closest(".ct-rename-form[data-clip]");
    if (!form) { return; }
    event.preventDefault();
    fetch("/clip/" + form.dataset.clip, {
      method: "POST",
      headers: { "X-CSRFToken": cookie("csrftoken"), "Content-Type": "application/json" },
      body: JSON.stringify({ title: form.elements.title.value, note: form.elements.note.value })
    }).then(function (answer) {
      if (answer.ok) {
        window.location.hash = "clip-" + form.dataset.clip;
        window.location.reload();
        return;
      }
      answer.json().catch(function () { return {}; }).then(function (told) {
        UI.toast(told.error || "That did not work; nothing was changed.", { problem: true });
      });
    });
  });

  // Start and end (Phase 13 chapter 12) --------------------------------------------
  // Either end of a clip moved a second at a time in the pane. Nothing is
  // saved until Save the change; Try it plays the recording between the new
  // start and end first.

  var moved = { start: 0, end: 0 };
  // The clip's own player, set aside while the new start and end are tried.
  var kept = null;

  function two(n) { return (n < 10 ? "0" : "") + n; }
  function hms(seconds) {
    var whole = Math.max(0, Math.floor(seconds));
    return two(Math.floor(whole / 3600)) + ":" + two(Math.floor((whole % 3600) / 60)) + ":" + two(whole % 60);
  }

  function spanBox() { return pane.querySelector(".ct-span[data-clip]"); }

  function spanWith(box, change) {
    return { from: Number(box.dataset.start) + change.start, to: Number(box.dataset.end) + change.end };
  }

  // Whether an end may go one more second that way: ten seconds from the
  // tab at most, inside the recording, a second long at least and no longer
  // than the office's longest clip. The server checks the same on Save.
  function allowed(box, edge, step) {
    var next = { start: moved.start, end: moved.end };
    var length = Number(box.dataset.length);
    var longest = Number(box.dataset.longest);
    var span;
    next[edge] += step;
    span = spanWith(box, next);
    if (Math.abs(next[edge]) > Number(box.dataset.most)) { return false; }
    if (span.from < 0 || (length && span.to > length + 0.005)) { return false; }
    if (span.to - span.from < 1) { return false; }
    return !(longest && span.to - span.from > longest);
  }

  function holdsWords(box) {
    var names = [];
    try { names = JSON.parse(box.dataset.holds || "[]"); } catch (ignored) { names = []; }
    if (!names.length) { return ""; }
    if (names.length === 1) { return " The compilation " + names[0] + " keeps the copy it has and does not change."; }
    return " The compilations " + names.slice(0, -1).join(", ") + " and " + names[names.length - 1] + " keep the copies they have and do not change.";
  }

  function drawSpan(box) {
    var span = spanWith(box, moved);
    var changed = moved.start !== 0 || moved.end !== 0;
    var said = pane.querySelector(".ct-said");
    var gained = 0;
    Array.prototype.forEach.call(box.querySelectorAll(".ln"), function (line) {
      var edge = line.dataset.edge;
      var was = line.querySelector(".was");
      line.querySelector(".at").textContent = hms(edge === "start" ? span.from : span.to);
      was.textContent = hms(Number(box.dataset[edge]));
      was.hidden = moved[edge] === 0;
      Array.prototype.forEach.call(line.querySelectorAll("[data-step]"), function (button) {
        button.disabled = !allowed(box, edge, Number(button.dataset.step));
      });
    });
    box.querySelector(".changed").hidden = !changed;
    box.querySelector(".ct-span-more").hidden = changed;
    box.querySelector(".ct-span-now").textContent = "Now " + spell(span.to - span.from) + " long. Nothing is saved yet.";
    box.querySelector(".ct-span-holds").textContent = holdsWords(box);
    if (!said) { return; }
    // A line the new span takes in is shown; a line it leaves out is struck.
    Array.prototype.forEach.call(said.querySelectorAll(".ct-line[data-start]"), function (line) {
      var inside = Number(line.dataset.start) < span.to && Number(line.dataset.end) > span.from;
      if (line.classList.contains("ct-near")) {
        line.hidden = !inside;
        if (inside) { gained += 1; }
      } else {
        line.classList.toggle("ct-loss", !inside);
      }
    });
    Array.prototype.forEach.call(said.querySelectorAll(".ct-nosaid"), function (none) { none.hidden = gained > 0; });
  }

  // A clip shown in the pane: its lines in the order they are said, those
  // just outside the span among them, and the box drawn as saved.
  function startSpan() {
    var box = spanBox();
    var said = pane.querySelector(".ct-said");
    if (said && said.querySelector(".ct-near")) {
      Array.prototype.slice.call(said.querySelectorAll(".ct-line[data-start]"))
        .sort(function (a, b) { return Number(a.dataset.start) - Number(b.dataset.start); })
        .forEach(function (line) { said.appendChild(line); });
    }
    if (box) { drawSpan(box); }
  }

  function nudge(box, edge, step) {
    if (!allowed(box, edge, step)) { return; }
    moved[edge] += step;
    stopTry();
    drawSpan(box);
  }

  function stopTry() {
    var hold = pane.querySelector(".ct-tryhold");
    if (hold && kept) { hold.parentNode.replaceChild(kept, hold); }
    kept = null;
  }

  function tryIt(box) {
    var span = spanWith(box, moved);
    var old, hold, chip, player;
    stopTry();
    old = pane.querySelector(".ct-player");
    if (!old) { return; }
    old.pause();
    player = document.createElement(box.dataset.video === "1" ? "video" : "audio");
    player.className = "ct-player ct-trying";
    player.controls = true;
    player.preload = "auto";
    player.dataset.to = String(span.to);
    player.addEventListener("loadedmetadata", function () {
      player.currentTime = span.from;
      player.play().catch(function () { /* the play button is there */ });
    });
    player.src = box.dataset.playback;
    chip = document.createElement("span");
    chip.className = "ct-trychip";
    chip.textContent = "Trying the new start and end";
    hold = document.createElement("div");
    hold.className = "ct-tryhold";
    hold.appendChild(chip);
    hold.appendChild(player);
    kept = old;
    old.parentNode.replaceChild(hold, old);
  }

  function saveSpan(box) {
    var span = spanWith(box, moved);
    var button = box.querySelector(".ct-span-save");
    button.disabled = true;
    fetch("/clip/" + box.dataset.clip, {
      method: "POST",
      headers: { "X-CSRFToken": cookie("csrftoken"), "Content-Type": "application/json" },
      body: JSON.stringify({ start: span.from, end: span.to })
    }).then(function (answer) {
      if (answer.ok) {
        window.location.hash = "clip-" + box.dataset.clip;
        window.location.reload();
        return;
      }
      button.disabled = false;
      answer.json().catch(function () { return {}; }).then(function (told) {
        UI.toast(told.error || "That did not work; nothing was changed.", { problem: true });
      });
    }).catch(function () {
      button.disabled = false;
      UI.toast("The app did not answer. Nothing was changed.", { problem: true });
    });
  }

  // Play these (Phase 13 chapter 12) ------------------------------------------------
  // The ticked clips one after another in the pane, in the order they
  // happened. Nothing is made and nothing is kept.

  var run = null;

  function make(tag, className, text) {
    var made = document.createElement(tag);
    if (className) { made.className = className; }
    if (text) { made.textContent = text; }
    return made;
  }
  function runButton(does, text, className) {
    var button = make("button", className || "small", text);
    button.type = "button";
    button.dataset.run = does;
    return button;
  }

  function startRun() {
    var some = ticked().sort(function (a, b) {
      return a.dataset.when < b.dataset.when ? -1 : (a.dataset.when > b.dataset.when ? 1 : 0);
    });
    if (!some.length) { return; }
    run = { rows: some, at: 0 };
    drawRun();
  }

  function endRun() {
    var back = chosen && !chosen.hidden ? chosen : (run ? run.rows[0] : null);
    run = null;
    if (back) { show(back, true); }
  }

  function drawRun() {
    var bar = make("div", "ct-run");
    var total = run.rows.reduce(function (sum, row) { return sum + Number(row.dataset.seconds || 0); }, 0);
    var count = run.rows.length;
    var row, from, dots, player, sub, again;
    kept = null;
    moved = { start: 0, end: 0 };
    rows.forEach(function (one) { one.classList.remove("on", "playing"); });
    Array.prototype.forEach.call(document.querySelectorAll(".cm-row.on"), function (one) { one.classList.remove("on"); });
    pane.textContent = "";

    if (run.at >= count) {
      bar.classList.add("done");
      bar.appendChild(make("b", "", "Played " + count + (count === 1 ? " clip, " : " clips, ") + spell(total)));
      bar.appendChild(runButton("again", "Play again", "btn small"));
      if (document.getElementById("ct-make-chosen")) {
        again = runButton("make", "Make a compilation of these", "btn small primary");
        bar.appendChild(again);
      }
      bar.appendChild(runButton("stop", "Close", "small ghost"));
      pane.appendChild(bar);
      pane.appendChild(make("p", "muted small", "Nothing was made or saved. The clips are still ticked."));
      return;
    }

    row = run.rows[run.at];
    from = source(row);
    bar.appendChild(make("b", "", "Playing " + (run.at + 1) + " of " + count));
    dots = make("span", "dots");
    run.rows.forEach(function (one, index) {
      dots.appendChild(make("i", index < run.at ? "done" : (index === run.at ? "now" : "")));
    });
    bar.appendChild(dots);
    again = runButton("prev", "Previous");
    again.disabled = run.at === 0;
    bar.appendChild(again);
    bar.appendChild(runButton("next", "Next"));
    bar.appendChild(runButton("stop", "Stop", "small ghost"));
    pane.appendChild(bar);
    pane.appendChild(from.content.cloneNode(true));
    // Only what is watched: the player, what the clip is, and the words said.
    Array.prototype.forEach.call(
      pane.querySelectorAll(".ct-rename, .ct-rename-form, .ct-span, .ct-note, .kv, .ct-btns, .ct-near"),
      function (extra) { extra.remove(); }
    );
    sub = pane.querySelector(".ct-sub");
    if (sub) {
      sub.insertAdjacentElement("afterend", make("p", "muted small", "The ticked clips play one after another, in the order they happened. Nothing is made or saved."));
    }
    row.classList.add("on", "playing");
    row.scrollIntoView({ block: "nearest" });
    player = pane.querySelector(".ct-player");
    if (player) { player.play().catch(function () { /* the play button is there */ }); }
  }

  function runDoes(what) {
    if (!run) { return; }
    if (what === "stop") { endRun(); return; }
    if (what === "make") { document.getElementById("ct-make-chosen").click(); return; }
    if (what === "again") { run.at = 0; }
    if (what === "next") { run.at += 1; }
    if (what === "prev") { run.at = Math.max(0, run.at - 1); }
    drawRun();
  }

  // A clip that ends hands over to the next. Heard on its way down, as a
  // player's events do not bubble; only while the run's own line is in the
  // pane, so a compilation playing there is left alone.
  pane.addEventListener("ended", function (event) {
    if (!run || !pane.querySelector(".ct-run")) { return; }
    if (!event.target.classList || !event.target.classList.contains("ct-player")) { return; }
    run.at += 1;
    drawRun();
  }, true);

  // Narrowing the list -----------------------------------------------------------

  function passes(row) {
    if (filter === "all") { return true; }
    if (filter === "mine") { return row.dataset.mine === "1"; }
    if (filter === "stale") { return row.dataset.stale === "1"; }
    if (filter === "failed") { return row.dataset.state === "failed"; }
    return row.dataset.kind === filter;
  }

  // Where the typed words are: in what the row itself says, or in a line
  // said in the clip, which is then shown under the title with the words lit.
  function found(row, typed) {
    var head = (row.dataset.title + " " + row.querySelector(".ct-what").textContent).toLowerCase();
    var from = source(row);
    var note = from ? from.content.querySelector(".ct-note") : null;
    // The lines said inside the clip, not the ones kept beside it for the
    // Start and end box.
    var lines = from ? from.content.querySelectorAll(".ct-line:not(.ct-near)") : [];
    var i, words;
    if (head.indexOf(typed) !== -1) { return { shown: true, line: null }; }
    if (note && note.textContent.toLowerCase().indexOf(typed) !== -1) { return { shown: true, line: null }; }
    for (i = 0; i < lines.length; i += 1) {
      words = lines[i].querySelector(".words").textContent;
      if (words.toLowerCase().indexOf(typed) !== -1) {
        return { shown: true, line: { who: lines[i].querySelector(".who").textContent, words: words } };
      }
    }
    return { shown: false, line: null };
  }

  function sayHit(row, line, typed) {
    var hit = row.querySelector(".ct-hit");
    var at, mark;
    hit.textContent = "";
    hit.hidden = !line;
    if (!line) { return; }
    at = line.words.toLowerCase().indexOf(typed);
    mark = document.createElement("mark");
    mark.textContent = line.words.slice(at, at + typed.length);
    hit.appendChild(document.createTextNode((line.who ? line.who + ": " : "") + line.words.slice(0, at)));
    hit.appendChild(mark);
    hit.appendChild(document.createTextNode(line.words.slice(at + typed.length)));
  }

  function narrow() {
    var typed = find ? find.value.trim().toLowerCase() : "";
    var left = 0;
    rows.forEach(function (row) {
      var where = typed ? found(row, typed) : { shown: true, line: null };
      var shown = passes(row) && where.shown;
      row.hidden = !shown;
      sayHit(row, shown ? where.line : null, typed);
      if (!shown) { row.querySelector(".ct-tick").checked = false; }
      if (shown) { left += 1; }
    });
    none.hidden = left !== 0;
    group();
    tally();
  }

  // Show by ---------------------------------------------------------------------

  function group() {
    var how = by ? by.value : "when";
    var ordered = rows.slice().sort(function (a, b) {
      if (how === "saved") { return a.dataset.saved < b.dataset.saved ? 1 : -1; }
      if (how === "recording" && a.dataset.group !== b.dataset.group) {
        return a.dataset.group < b.dataset.group ? -1 : 1;
      }
      return a.dataset.when < b.dataset.when ? -1 : (a.dataset.when > b.dataset.when ? 1 : 0);
    });
    var last = null;
    var head = null;
    var count = 0;

    function close() {
      var said;
      if (!head) { return; }
      said = document.createElement("span");
      said.className = "muted";
      said.textContent = count + (count === 1 ? " clip" : " clips");
      head.appendChild(said);
      head.hidden = count === 0;
    }

    Array.prototype.forEach.call(list.querySelectorAll(".ct-head"), function (old) { old.remove(); });
    ordered.forEach(function (row) {
      var name = how === "saved" ? null : (how === "recording" ? row.dataset.group : (row.dataset.day || "No day known"));
      var words;
      if (name !== null && name !== last) {
        close();
        head = document.createElement("div");
        head.className = "ct-head";
        words = document.createElement("span");
        words.className = "grow";
        words.textContent = name;
        head.appendChild(words);
        list.insertBefore(head, none);
        last = name;
        count = 0;
      }
      list.insertBefore(row, none);
      if (!row.hidden) { count += 1; }
    });
    close();
  }

  // Several at once ----------------------------------------------------------------

  function ticked() {
    return rows.filter(function (row) { return row.querySelector(".ct-tick").checked; });
  }

  function tally() {
    var some = ticked();
    var seconds = some.reduce(function (sum, row) { return sum + Number(row.dataset.seconds || 0); }, 0);
    rows.forEach(function (row) { row.classList.toggle("ticked", row.querySelector(".ct-tick").checked); });
    bar.hidden = some.length === 0;
    document.getElementById("ct-count").textContent = some.length + (some.length === 1 ? " clip chosen" : " clips chosen");
    document.getElementById("ct-length").textContent = spell(seconds);
    document.getElementById("ct-delete-chosen").hidden = !some.every(function (row) { return row.dataset.mayDelete === "1"; });
  }

  function idOf(row) { return row.id.replace("clip-", ""); }

  function running() { return run !== null && pane.querySelector(".ct-run") !== null; }

  document.getElementById("ct-clear").addEventListener("click", function () {
    rows.forEach(function (row) { row.querySelector(".ct-tick").checked = false; });
    if (running()) { endRun(); }
    tally();
  });

  document.getElementById("ct-play-chosen").addEventListener("click", startRun);

  // Make a compilation from the clips ticked: the arranging page opens with
  // them in the order things happened.
  (function () {
    var button = document.getElementById("ct-make-chosen");
    if (!button) { return; }
    button.addEventListener("click", function () {
      window.location.assign(button.dataset.url + "?clips=" + ticked().map(idOf).join(","));
    });
  })();

  document.getElementById("ct-download-chosen").addEventListener("click", function () {
    var form = document.getElementById("ct-download");
    form.elements.clips.value = ticked().map(idOf).join(",");
    form.submit();
  });

  document.getElementById("ct-delete-chosen").addEventListener("click", function () {
    var some = ticked();
    UI.confirm({
      title: "Delete " + some.length + (some.length === 1 ? " clip?" : " clips?"),
      body: "Their files go with them. Anything not downloaded cannot be got back.",
      ok: some.length === 1 ? "Delete clip" : "Delete clips",
      danger: true
    }).then(function (yes) {
      var refused = "";
      if (!yes) { return; }
      // One after another, so a refusal is heard and said once at the end.
      some.reduce(function (before, row) {
        return before.then(function () {
          return fetch("/clip/" + idOf(row) + "/delete", {
            method: "POST",
            headers: { "X-CSRFToken": cookie("csrftoken") }
          }).then(function (answer) {
            if (answer.ok) { return null; }
            return answer.json().catch(function () { return {}; }).then(function (told) {
              refused = told.error || "A clip could not be deleted.";
            });
          });
        });
      }, Promise.resolve()).then(function () {
        if (refused) { UI.toast(refused, { problem: true }); window.setTimeout(function () { window.location.reload(); }, 2500); }
        else { window.location.reload(); }
      });
    });
  });

  // The list itself ------------------------------------------------------------------

  list.addEventListener("change", function (event) {
    if (!event.target.classList.contains("ct-tick")) { return; }
    // A tick changed while the ticked clips play: the run is over.
    if (running()) { endRun(); }
    tally();
  });

  list.addEventListener("click", function (event) {
    var row = event.target.closest(".ct-row");
    if (!row) { return; }
    if (event.target.closest(".ct-rename")) {
      // Rename from the More menu: the clip opens in the pane with its form.
      row.querySelector("details.menu").open = false;
      show(row);
      rename();
      return;
    }
    if (event.target.closest(".ct-tickzone, .ct-acts")) { return; }
    show(row);
  });

  function neighbour(row, step) {
    var seen = Array.prototype.filter.call(list.querySelectorAll(".ct-row"), function (one) { return !one.hidden; });
    return seen[seen.indexOf(row) + step] || null;
  }

  list.addEventListener("keydown", function (event) {
    var row = event.target.classList.contains("ct-row") ? event.target : null;
    var next;
    if (!row) { return; }
    if (event.key === "Enter" || event.key === " ") { event.preventDefault(); show(row); return; }
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      next = neighbour(row, event.key === "ArrowDown" ? 1 : -1);
      if (next) { event.preventDefault(); show(next); next.scrollIntoView({ block: "nearest" }); }
    }
  });

  if (chips) {
    chips.addEventListener("click", function (event) {
      var chip = event.target.closest("[data-ct-filter]");
      if (!chip) { return; }
      filter = chip.dataset.ctFilter;
      Array.prototype.forEach.call(chips.querySelectorAll("[data-ct-filter]"), function (one) {
        one.classList.toggle("on", one === chip);
      });
      narrow();
    });
  }
  if (find) { find.addEventListener("input", narrow); }
  if (by) {
    // The way the list is shown is remembered in this browser.
    try { by.value = window.localStorage.getItem("clips-tab-by") || "when"; } catch (ignored) { /* fine */ }
    if (!by.value) { by.value = "when"; }
    by.addEventListener("change", function () {
      try { window.localStorage.setItem("clips-tab-by", by.value); } catch (ignored) { /* fine */ }
      group();
    });
  }

  // A menu left open closes when anything else is pressed.
  document.addEventListener("click", function (event) {
    Array.prototype.forEach.call(list.querySelectorAll("details.menu[open]"), function (menu) {
      if (!menu.contains(event.target)) { menu.open = false; }
    });
  });

  // A frame that cannot be cut leaves the dark box with the clip's length on
  // it, never a broken picture.
  function dark(picture) { picture.hidden = true; }
  list.addEventListener("error", function (event) {
    if (event.target.tagName === "IMG") { dark(event.target); }
  }, true);
  Array.prototype.forEach.call(list.querySelectorAll(".ct-still img"), function (picture) {
    if (picture.complete && picture.naturalWidth === 0 && picture.getAttribute("loading") !== "lazy") { dark(picture); }
  });

  narrow();

  // A clip whose file is being made (Save the change, a Retry) is looked at
  // again every few seconds, and the tab is drawn again once the file is
  // ready or has failed. Not while the ticked clips play or an end has been
  // moved and not saved: the next look does it then.
  (function () {
    var waiting = rows.filter(function (row) { return row.dataset.state === "rendering"; });
    if (!waiting.length) { return; }
    var timer = window.setInterval(function () {
      if (document.hidden || running() || moved.start !== 0 || moved.end !== 0) { return; }
      if (pane.querySelector(".ct-rename-form:not([hidden])")) { return; }
      Promise.all(waiting.map(function (row) {
        return fetch("/clip/" + idOf(row) + "/state", { headers: { "Accept": "application/json" } })
          .then(function (answer) { return answer.ok ? answer.json() : { state: "gone" }; })
          .catch(function () { return { state: "rendering" }; });
      })).then(function (said) {
        if (!said.some(function (one) { return one.state !== "rendering"; })) { return; }
        window.clearInterval(timer);
        if (chosen && !document.querySelector(".cm-row.on")) { window.location.hash = chosen.id; }
        window.location.reload();
      });
    }, 5000);
  })();

  // A link to one clip (a search hit, My clips) opens it; otherwise the first.
  (function () {
    var named = window.location.hash.indexOf("#clip-") === 0 ? document.getElementById(window.location.hash.slice(1)) : null;
    var first = named || Array.prototype.filter.call(list.querySelectorAll(".ct-row"), function (one) { return !one.hidden; })[0];
    if (first && (named || window.location.hash.indexOf("#compilation-") !== 0)) { show(first, true); }
    if (named) { named.scrollIntoView({ block: "center" }); }
  })();
})();

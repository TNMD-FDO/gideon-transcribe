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
  // The case's sets and which each clip is in (Phase 13 chapter 13): the
  // page's own copy, drawn from again after every change.
  var setsData = { sets: [], clips: {}, may_change: false, url: "" };
  var setChosen = "";
  var setAdding = false;
  var setMenu = false;
  (function () {
    var holder = document.getElementById("ct-sets-data");
    if (!holder) { return; }
    try { setsData = JSON.parse(holder.textContent); } catch (ignored) { /* no sets */ }
  })();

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
    setAdding = false;
    drawPaneSets();
    syncTwins();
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
    syncTwins();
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

  // Sets (Phase 13 chapter 13) ----------------------------------------------------
  // A set is a name the people of the case give to some of its clips. The
  // row above the find box narrows the list to one; a clip's pane and the
  // bar for ticked clips put clips in and take them out. The app answers
  // every change with all the case's sets, and the page is drawn from that.

  // An icon from the page's sprite, built as elements: nothing in this
  // script is put on the page as markup.
  function icon(name) {
    var space = "http://www.w3.org/2000/svg";
    var drawn = document.createElementNS(space, "svg");
    var use = document.createElementNS(space, "use");
    drawn.setAttribute("class", "i");
    drawn.setAttribute("aria-hidden", "true");
    drawn.setAttribute("focusable", "false");
    use.setAttribute("href", "#i-" + name);
    drawn.appendChild(use);
    return drawn;
  }

  function setsOf(row) { return setsData.clips[idOf(row)] || []; }
  function setNamed(id) {
    var found = setsData.sets.filter(function (one) { return one.id === id; })[0];
    return found ? found.name : "";
  }
  function inSet(row) {
    if (!setChosen) { return true; }
    if (setChosen === "-") { return setsOf(row).length === 0; }
    return setsOf(row).indexOf(setChosen) !== -1;
  }

  function drawSets() {
    var box = document.getElementById("ct-sets");
    var free = rows.filter(function (row) { return setsOf(row).length === 0; }).length;
    var all;
    function pill(id, words) {
      var made = make("button", "pill small ct-set" + (setChosen === id ? " on" : ""), words);
      made.type = "button";
      made.dataset.set = id;
      return made;
    }
    if (!box) { return; }
    box.textContent = "";
    box.hidden = setsData.sets.length === 0;
    box.appendChild(make("span", "lbl", "Sets"));
    setsData.sets.forEach(function (one) { box.appendChild(pill(one.id, one.name + " (" + one.count + ")")); });
    box.appendChild(pill("-", "In no set (" + free + ")"));
    all = make("button", "small ghost", "Show all");
    all.type = "button";
    all.id = "ct-set-all";
    all.hidden = !setChosen;
    box.appendChild(all);
  }

  function drawRowPills(row) {
    var marks = row.querySelector(".ct-marks");
    if (!marks) { return; }
    Array.prototype.forEach.call(marks.querySelectorAll(".ct-setpill"), function (old) { old.remove(); });
    setsOf(row).forEach(function (id) {
      var pill = make("span", "pill small ct-setpill", setNamed(id));
      pill.dataset.set = id;
      marks.appendChild(pill);
    });
  }

  // The line of a clip's sets in its pane, with a cross on each and Add to
  // a set for the people of the case; to anybody else, the names to read.
  function drawPaneSets() {
    var old = pane.querySelector(".ct-psets");
    var held, box, anchor, add, others, line, input, button;
    if (old) { old.remove(); }
    if (!chosen || !chosen.classList.contains("on") || pane.querySelector(".ct-run, .cm-player, .cm-said")) { return; }
    held = setsOf(chosen);
    if (!setsData.may_change && !held.length) { return; }
    box = make("div", "ct-psets");
    box.appendChild(make("span", "lbl", "Sets"));
    held.forEach(function (id) {
      var pill = make("span", "pill small ct-setpill", setNamed(id));
      var off;
      if (setsData.may_change) {
        off = make("button");
        off.type = "button";
        off.title = "Take the clip out of this set";
        off.setAttribute("aria-label", "Take the clip out of the set " + setNamed(id));
        off.dataset.off = id;
        off.appendChild(icon("close"));
        pill.appendChild(off);
      }
      box.appendChild(pill);
    });
    if (setsData.may_change && !setAdding) {
      add = make("button", "small ghost ct-set-add");
      add.type = "button";
      add.appendChild(icon("plus"));
      add.appendChild(document.createTextNode(" Add to a set"));
      box.appendChild(add);
    }
    if (setsData.may_change && setAdding) {
      line = make("div", "ct-setadd");
      input = make("input");
      input.type = "text";
      input.maxLength = 40;
      input.placeholder = "Name a new set, or choose one below";
      input.setAttribute("aria-label", "The name of a set");
      line.appendChild(input);
      button = make("button", "btn small primary", "Add");
      button.type = "button";
      button.dataset.setadd = "1";
      line.appendChild(button);
      button = make("button", "small ghost", "Cancel");
      button.type = "button";
      button.dataset.setcancel = "1";
      line.appendChild(button);
      others = setsData.sets.filter(function (one) { return held.indexOf(one.id) === -1; });
      if (others.length) {
        add = make("span", "muted", "Already in this case: ");
        others.forEach(function (one) {
          var pill = make("button", "pill small ct-setpill", one.name);
          pill.type = "button";
          pill.dataset.put = one.name;
          add.appendChild(pill);
          add.appendChild(document.createTextNode(" "));
        });
        line.appendChild(add);
      }
      box.appendChild(line);
    }
    anchor = pane.querySelector(".ct-span, .ct-said, .kv");
    if (anchor) { anchor.parentNode.insertBefore(box, anchor); } else { pane.appendChild(box); }
    if (input) { input.focus(); }
  }

  // The list over the bar: a tick box for each set of the case, for the
  // ticked clips together.
  function drawMenu() {
    var menu = document.getElementById("ct-setmenu");
    var some = ticked();
    var line, input, button;
    if (!menu) { return; }
    menu.hidden = !setMenu || !some.length;
    menu.textContent = "";
    if (menu.hidden) { return; }
    menu.appendChild(make("h4", "", "Sets for " + some.length + (some.length === 1 ? " clip" : " clips")));
    setsData.sets.forEach(function (one) {
      var have = some.filter(function (row) { return setsOf(row).indexOf(one.id) !== -1; }).length;
      var label = make("label");
      var box = make("input");
      box.type = "checkbox";
      box.dataset.give = one.id;
      box.dataset.name = one.name;
      box.checked = have === some.length;
      box.indeterminate = have > 0 && have < some.length;
      label.appendChild(box);
      label.appendChild(document.createTextNode(" " + one.name + " "));
      if (have && have < some.length) { label.appendChild(make("span", "muted small", have + " of them in it")); }
      menu.appendChild(label);
    });
    line = make("div", "row");
    input = make("input");
    input.type = "text";
    input.id = "ct-setmenu-new";
    input.maxLength = 40;
    input.placeholder = "A new set";
    input.setAttribute("aria-label", "A new set");
    line.appendChild(input);
    button = make("button", "btn small", "Add");
    button.type = "button";
    button.dataset.menuAdd = "1";
    line.appendChild(button);
    menu.appendChild(line);
    line = make("div", "row");
    line.appendChild(make("span", "grow"));
    button = make("button", "small ghost", "Done");
    button.type = "button";
    button.dataset.menuDone = "1";
    line.appendChild(button);
    menu.appendChild(line);
  }

  // What the app answered is the whole of the case's sets: everything that
  // shows them is drawn again. The list is not narrowed again, so a clip
  // just put in a set stays where it is, and stays ticked.
  function setsChanged(told) {
    var was = setChosen;
    setsData.sets = told.sets || [];
    setsData.clips = told.clips || {};
    if (setChosen && setChosen !== "-" && !setNamed(setChosen)) { setChosen = ""; }
    if (!setsData.sets.length) { setChosen = ""; }
    setAdding = false;
    drawSets();
    rows.forEach(drawRowPills);
    drawPaneSets();
    // The set that was chosen is gone: the list shows every clip again.
    if (was !== setChosen) { narrow(); return; }
    group();
    tally();
  }

  function sendSets(some, add, remove) {
    if (!some.length || (!add.length && !remove.length)) { return; }
    fetch(setsData.url, {
      method: "POST",
      headers: { "X-CSRFToken": cookie("csrftoken"), "Content-Type": "application/json" },
      body: JSON.stringify({ clips: some.map(idOf), add: add, remove: remove })
    }).then(function (answer) {
      return answer.json().catch(function () { return {}; }).then(function (told) {
        if (answer.ok) { setsChanged(told); return; }
        UI.toast(told.error || "That did not work; nothing was changed.", { problem: true });
        drawMenu();
      });
    }).catch(function () {
      UI.toast("The app did not answer. Nothing was changed.", { problem: true });
      drawMenu();
    });
  }

  (function () {
    var box = document.getElementById("ct-sets");
    var button = document.getElementById("ct-set-chosen");
    var menu = document.getElementById("ct-setmenu");
    if (box) {
      box.addEventListener("click", function (event) {
        var pill = event.target.closest("[data-set]");
        if (event.target.closest("#ct-set-all")) { setChosen = ""; } else if (pill) {
          setChosen = setChosen === pill.dataset.set ? "" : pill.dataset.set;
        } else { return; }
        drawSets();
        narrow();
      });
    }
    if (button) {
      button.addEventListener("click", function () { setMenu = !setMenu; drawMenu(); });
    }
    if (menu) {
      menu.addEventListener("change", function (event) {
        var box = event.target;
        if (!box.dataset.give) { return; }
        if (box.checked) { sendSets(ticked(), [box.dataset.name], []); } else { sendSets(ticked(), [], [box.dataset.give]); }
      });
      menu.addEventListener("click", function (event) {
        var input = document.getElementById("ct-setmenu-new");
        if (event.target.closest("[data-menu-done]")) { setMenu = false; drawMenu(); return; }
        if (event.target.closest("[data-menu-add]") && input && input.value.trim()) { sendSets(ticked(), [input.value], []); }
      });
      // The list closes when anything outside it is pressed.
      document.addEventListener("click", function (event) {
        if (setMenu && !event.target.closest(".ct-setwrap")) { setMenu = false; drawMenu(); }
      });
      menu.addEventListener("keydown", function (event) {
        if (event.key === "Enter" && event.target.id === "ct-setmenu-new" && event.target.value.trim()) {
          event.preventDefault();
          sendSets(ticked(), [event.target.value], []);
        }
        if (event.key === "Escape") { setMenu = false; drawMenu(); }
      });
    }
  })();

  // In the pane: a cross takes the clip out, Add to a set opens the box.
  pane.addEventListener("click", function (event) {
    var box = event.target.closest(".ct-psets");
    var off, put, input;
    if (!box || !chosen) { return; }
    off = event.target.closest("[data-off]");
    put = event.target.closest("[data-put]");
    input = box.querySelector(".ct-setadd input");
    if (off) { sendSets([chosen], [], [off.dataset.off]); return; }
    if (put) { sendSets([chosen], [put.dataset.put], []); return; }
    if (event.target.closest(".ct-set-add")) { setAdding = true; drawPaneSets(); return; }
    if (event.target.closest("[data-setcancel]")) { setAdding = false; drawPaneSets(); return; }
    if (event.target.closest("[data-setadd]") && input && input.value.trim()) { sendSets([chosen], [input.value], []); }
  });
  pane.addEventListener("keydown", function (event) {
    if (!event.target.closest(".ct-setadd") || event.target.tagName !== "INPUT") { return; }
    if (event.key === "Enter" && event.target.value.trim()) { event.preventDefault(); sendSets([chosen], [event.target.value], []); }
    if (event.key === "Escape") { setAdding = false; drawPaneSets(); }
  });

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
      var shown = passes(row) && inSet(row) && where.shown;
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

    Array.prototype.forEach.call(list.querySelectorAll(".ct-head, .ct-twin"), function (old) { old.remove(); });
    if (how === "set") { groupBySet(ordered); return; }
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

  // Under Show by set a clip that is in two sets is listed under each: once
  // as itself and then as a twin, a copy of its row that stands for it.
  function real(row) {
    return row && row.classList.contains("ct-twin") ? document.getElementById(row.dataset.of) : row;
  }

  function syncTwins() {
    Array.prototype.forEach.call(list.querySelectorAll(".ct-twin"), function (twin) {
      var row = real(twin);
      ["on", "playing", "ticked"].forEach(function (name) { twin.classList.toggle(name, row.classList.contains(name)); });
      twin.querySelector(".ct-tick").checked = row.querySelector(".ct-tick").checked;
    });
  }

  function groupBySet(ordered) {
    var placed = {};
    setsData.sets.concat([{ id: "-", name: "In no set" }]).forEach(function (one) {
      var members = ordered.filter(function (row) {
        var held = setsOf(row);
        return one.id === "-" ? held.length === 0 : held.indexOf(one.id) !== -1;
      });
      var seen = members.filter(function (row) { return !row.hidden; }).length;
      var head, words, said;
      if (!members.length) { return; }
      head = document.createElement("div");
      head.className = "ct-head";
      words = document.createElement("span");
      words.className = "grow";
      words.textContent = one.name;
      head.appendChild(words);
      said = document.createElement("span");
      said.className = "muted";
      said.textContent = seen + (seen === 1 ? " clip" : " clips");
      head.appendChild(said);
      head.hidden = seen === 0;
      list.insertBefore(head, none);
      members.forEach(function (row) {
        var twin, inner;
        if (!placed[row.id]) { placed[row.id] = true; list.insertBefore(row, none); return; }
        twin = row.cloneNode(true);
        twin.removeAttribute("id");
        twin.classList.add("ct-twin");
        twin.dataset.of = row.id;
        inner = twin.querySelector("template.ct-pane-src");
        if (inner) { inner.remove(); }
        list.insertBefore(twin, none);
      });
    });
    syncTwins();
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
    if (!some.length) { setMenu = false; }
    drawMenu();
    syncTwins();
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
    var twin = event.target.closest(".ct-twin");
    if (!event.target.classList.contains("ct-tick")) { return; }
    if (twin) { real(twin).querySelector(".ct-tick").checked = event.target.checked; }
    // A tick changed while the ticked clips play: the run is over.
    if (running()) { endRun(); }
    tally();
  });

  list.addEventListener("click", function (event) {
    var pressed = event.target.closest(".ct-row");
    var row = real(pressed);
    if (!row) { return; }
    if (event.target.closest(".ct-rename")) {
      // Rename from the More menu: the clip opens in the pane with its form.
      pressed.querySelector("details.menu").open = false;
      show(row);
      rename();
      return;
    }
    if (event.target.closest(".ct-tickzone, .ct-acts")) { return; }
    // A twin pressed shows its clip and keeps the place in the list.
    show(row, pressed !== row);
  });

  function neighbour(row, step) {
    var seen = Array.prototype.filter.call(list.querySelectorAll(".ct-row"), function (one) { return !one.hidden; });
    return seen[seen.indexOf(row) + step] || null;
  }

  list.addEventListener("keydown", function (event) {
    var row = event.target.classList.contains("ct-row") ? event.target : null;
    var next;
    if (!row) { return; }
    if (event.key === "Enter" || event.key === " ") { event.preventDefault(); show(real(row), true); return; }
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      next = neighbour(row, event.key === "ArrowDown" ? 1 : -1);
      if (next) { event.preventDefault(); show(real(next), true); next.focus({ preventScroll: true }); next.scrollIntoView({ block: "nearest" }); }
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
      if (pane.querySelector(".ct-rename-form:not([hidden])") || setAdding || setMenu) { return; }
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

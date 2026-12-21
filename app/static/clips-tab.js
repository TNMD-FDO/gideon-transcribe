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
    rows.forEach(function (one) { one.classList.toggle("on", one === row); });
    // A compilation shown in the pane gives up the light too.
    Array.prototype.forEach.call(document.querySelectorAll(".cm-row.on"), function (one) { one.classList.remove("on"); });
    pane.textContent = "";
    pane.appendChild(from.content.cloneNode(true));
    if (!quietly) { row.focus({ preventScroll: true }); }
  }

  // The line being said is lit while the file plays. A player's events do
  // not bubble, so they are heard on their way down.
  pane.addEventListener("timeupdate", function (event) {
    var at = event.target.currentTime;
    var box = pane.querySelector(".ct-said");
    if (!box) { return; }
    Array.prototype.forEach.call(box.querySelectorAll(".ct-line[data-from]"), function (line) {
      var now = at >= Number(line.dataset.from) && at < Number(line.dataset.until);
      if (now && !line.classList.contains("now")) {
        box.scrollTop = Math.max(0, line.offsetTop - box.clientHeight / 2);
      }
      line.classList.toggle("now", now);
    });
  }, true);

  // A line pressed takes the file to that moment.
  pane.addEventListener("click", function (event) {
    var line = event.target.closest(".ct-line[data-from]");
    var player = pane.querySelector(".ct-player");
    if (line && player) { player.currentTime = Number(line.dataset.from); return; }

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
    var lines = from ? from.content.querySelectorAll(".ct-line") : [];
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

  document.getElementById("ct-clear").addEventListener("click", function () {
    rows.forEach(function (row) { row.querySelector(".ct-tick").checked = false; });
    tally();
  });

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
    if (event.target.classList.contains("ct-tick")) { tally(); }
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

  // A link to one clip (a search hit, My clips) opens it; otherwise the first.
  (function () {
    var named = window.location.hash.indexOf("#clip-") === 0 ? document.getElementById(window.location.hash.slice(1)) : null;
    var first = named || Array.prototype.filter.call(list.querySelectorAll(".ct-row"), function (one) { return !one.hidden; })[0];
    if (first && (named || window.location.hash.indexOf("#compilation-") !== 0)) { show(first, true); }
    if (named) { named.scrollIntoView({ block: "center" }); }
  })();
})();

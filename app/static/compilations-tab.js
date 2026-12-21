// The Compilations of a case, on its Clips tab (Phase 13 chapter 11): a
// compilation pressed plays in the pane the clips share, with a strip of its
// clips under the player and the list of what is in it. A block or a line
// pressed takes the player to that clip. Rename, Retry and Delete are here;
// changing one is the arranging page's.

(function () {
  "use strict";

  var list = document.getElementById("cm-list");
  var pane = document.getElementById("ct-pane");
  if (!list || !pane) { return; }

  var rows = Array.prototype.slice.call(list.querySelectorAll(".cm-row"));

  function cookie(name) {
    var found = document.cookie.match("(^|;)\\s*" + name + "\\s*=\\s*([^;]+)");
    return found ? found.pop() : "";
  }
  function post(url, body) {
    var headers = { "X-CSRFToken": cookie("csrftoken") };
    if (body) { headers["Content-Type"] = "application/json"; }
    return fetch(url, { method: "POST", headers: headers, body: body ? JSON.stringify(body) : undefined });
  }
  function refused(answer, otherwise) {
    return answer.json().catch(function () { return {}; }).then(function (told) {
      UI.toast(told.error || otherwise, { problem: true });
    });
  }
  function reloadAt(id) {
    window.location.hash = id ? "compilation-" + id : "";
    window.location.reload();
  }

  function show(row, quietly) {
    var from = row.querySelector("template.cm-pane-src");
    var strip;
    if (!from) { return; }
    // The clips' own rows give up the light: one thing plays in the pane.
    Array.prototype.forEach.call(document.querySelectorAll(".ct-row.on"), function (one) { one.classList.remove("on"); });
    row.classList.add("on");
    pane.textContent = "";
    pane.appendChild(from.content.cloneNode(true));
    strip = pane.querySelector(".cm-strip");
    if (strip) {
      // Each block as wide as its clip's share of the whole, a card's gap
      // before it when the compilation has cards.
      // The title card's block at the head, as wide as its four seconds.
      Array.prototype.forEach.call(strip.querySelectorAll(".t"), function (block) {
        block.style.flex = Math.max(1, Number(block.dataset.until)) + " 1 0";
      });
      Array.prototype.forEach.call(strip.querySelectorAll(".p"), function (block) {
        var gap;
        if (strip.dataset.cards === "1") {
          gap = document.createElement("span");
          gap.className = "c";
          gap.style.flex = "3 1 0";
          strip.insertBefore(gap, block);
        }
        block.style.flex = Math.max(1, Number(block.dataset.seconds)) + " 1 0";
      });
    }
    if (!quietly) { row.focus({ preventScroll: true }); }
  }

  // The clip being played is lit, on the strip and in the list. A player's
  // events do not bubble, so they are heard on their way down.
  pane.addEventListener("timeupdate", function (event) {
    var at;
    if (!event.target.classList || !event.target.classList.contains("cm-player")) { return; }
    at = event.target.currentTime;
    Array.prototype.forEach.call(pane.querySelectorAll(".cm-strip .p, .cm-strip .t, .cm-line"), function (one) {
      one.classList.toggle("now", at >= Number(one.dataset.at) && at < Number(one.dataset.until));
    });
  }, true);

  pane.addEventListener("click", function (event) {
    var player = pane.querySelector(".cm-player");
    var place = event.target.closest(".cm-strip .p, .cm-strip .t, .cm-line");
    var button;
    if (place && player) {
      player.currentTime = Number(place.dataset.at);
      return;
    }
    if (event.target.closest(".cm-rename")) { rename(); return; }
    if (event.target.closest(".cm-rename-cancel")) { pane.querySelector(".cm-rename-form").hidden = true; return; }
    button = event.target.closest(".cm-retry");
    if (button) { retry(button.dataset.id); return; }
    button = event.target.closest(".cm-delete");
    if (button) { remove(button.dataset.id, button.dataset.title); }
  });

  function rename() {
    var form = pane.querySelector(".cm-rename-form");
    if (!form) { return; }
    form.hidden = false;
    form.elements.title.focus();
    form.elements.title.select();
  }

  pane.addEventListener("submit", function (event) {
    var form = event.target.closest(".cm-rename-form");
    if (!form) { return; }
    event.preventDefault();
    post("/compilation/" + form.dataset.id, { title: form.elements.title.value }).then(function (answer) {
      if (answer.ok) { reloadAt(form.dataset.id); return; }
      refused(answer, "That did not work; nothing was changed.");
    });
  });

  function retry(id) {
    post("/compilation/" + id + "/retry").then(function (answer) {
      if (answer.ok) { reloadAt(id); return; }
      refused(answer, "That did not work; nothing was changed.");
    });
  }

  function remove(id, title) {
    UI.confirm({
      title: "Delete this compilation?",
      body: title + " and its file go. The clips it was made from stay as they are.",
      ok: "Delete compilation",
      danger: true
    }).then(function (yes) {
      if (!yes) { return; }
      post("/compilation/" + id + "/delete").then(function (answer) {
        if (answer.ok) { reloadAt(""); return; }
        refused(answer, "The compilation could not be deleted.");
      });
    });
  }

  list.addEventListener("click", function (event) {
    var row = event.target.closest(".cm-row");
    var button;
    if (!row) { return; }
    if (event.target.closest(".cm-rename")) {
      row.querySelector("details.menu").open = false;
      show(row);
      rename();
      return;
    }
    button = event.target.closest(".cm-retry");
    if (button) { retry(button.dataset.id); return; }
    button = event.target.closest(".cm-delete");
    if (button) { row.querySelector("details.menu").open = false; remove(button.dataset.id, button.dataset.title); return; }
    if (event.target.closest(".ct-acts")) { return; }
    show(row);
  });

  list.addEventListener("keydown", function (event) {
    var row = event.target.classList.contains("cm-row") ? event.target : null;
    if (row && (event.key === "Enter" || event.key === " ")) { event.preventDefault(); show(row); }
  });

  // A menu left open closes when anything else is pressed.
  document.addEventListener("click", function (event) {
    Array.prototype.forEach.call(list.querySelectorAll("details.menu[open]"), function (menu) {
      if (!menu.contains(event.target)) { menu.open = false; }
    });
  });

  // A frame that cannot be cut leaves the dark box, never a broken picture.
  list.addEventListener("error", function (event) {
    if (event.target.tagName === "IMG") { event.target.hidden = true; }
  }, true);

  // How far along one is (Phase 13 chapter 13): the words and the thin bar,
  // under its row and, when it is the one shown, in the pane.
  function sayFar(row, one) {
    var places = [row];
    if (row.classList.contains("on")) { places.push(pane); }
    places.forEach(function (place) {
      var words = place.querySelector(".cm-far-words");
      var bar = place.querySelector(".cm-far progress");
      if (words && one.words) { words.textContent = one.words; }
      if (bar && typeof one.share === "number") { bar.value = one.share; }
    });
  }

  // A compilation still being made is looked at again every few seconds:
  // the words and the bar change where they stand, and the tab is drawn
  // again only once the file is ready or has failed. Not while the ticked
  // clips play, a clip's end has been moved and not saved, or a set is
  // being named: the next look does it then.
  (function () {
    var waiting = rows.filter(function (row) { return row.dataset.state === "rendering"; });
    if (!waiting.length) { return; }
    var timer = window.setInterval(function () {
      if (document.hidden) { return; }
      Promise.all(waiting.map(function (row) {
        return fetch("/compilation/" + row.dataset.id + "/state", { headers: { "Accept": "application/json" } })
          .then(function (answer) { return answer.ok ? answer.json() : { state: "gone" }; })
          .catch(function () { return { state: "rendering" }; });
      })).then(function (said) {
        var moved = said.some(function (one) { return one.state !== "rendering"; });
        var chosen = list.querySelector(".cm-row.on");
        said.forEach(function (one, i) { if (one.state === "rendering") { sayFar(waiting[i], one); } });
        if (!moved) { return; }
        if (document.querySelector("#ct-pane .ct-run, #ct-pane .ct-span .changed:not([hidden]), #ct-pane .ct-rename-form:not([hidden]), #ct-pane .ct-setadd, #ct-setmenu:not([hidden])")) { return; }
        window.clearInterval(timer);
        reloadAt(chosen ? chosen.dataset.id : waiting[0].dataset.id);
      });
    }, 5000);
  })();

  // A link to one compilation (the arranging page sends the person back to
  // the one just made) opens it; with no clips in the case, the first.
  (function () {
    var named = window.location.hash.indexOf("#compilation-") === 0 ? document.getElementById(window.location.hash.slice(1)) : null;
    if (named) { show(named, true); named.scrollIntoView({ block: "nearest" }); return; }
    if (!document.getElementById("ct-list") && rows.length) { show(rows[0], true); }
  })();
})();

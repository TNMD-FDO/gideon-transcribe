// The Users page (v1.276.0, the drawing
// phase-1-users-page-list-and-details.html): one line per user, found by the
// box, filtered by the chips and sorted by a heading, all here in the page;
// and one user's details fetched into the pane when their line is pressed,
// so the list keeps its place. Without this script a user's name is still a
// link that opens the page on their details.
(function () {
  "use strict";

  var list = document.getElementById("users-list");
  if (!list) { return; }

  var body = list.tBodies[0];
  var rows = Array.prototype.slice.call(body.rows);
  var find = document.getElementById("users-find");
  var chips = document.getElementById("users-chips");
  var count = document.getElementById("users-count");
  var nobody = document.getElementById("users-nobody");
  var pane = document.getElementById("user-pane");
  var hint = document.getElementById("user-pane-hint");
  var details = document.getElementById("user-pane-body");
  var create = document.getElementById("user-pane-create");

  var chip = list.getAttribute("data-show") || "all";
  var sort = { by: "name", down: false };
  // Whose details are open: a username, "+create" for the form, or nobody.
  var chosen = "";
  var asked = 0;

  function each(found, fn) { Array.prototype.forEach.call(found, fn); }
  function rowOf(username) {
    return rows.filter(function (row) { return row.getAttribute("data-user") === username; })[0];
  }

  // The list ---------------------------------------------------------------

  function drawList() {
    var words = find.value.trim().toLowerCase();
    var shown = 0;
    rows.forEach(function (row) {
      var marks = " " + row.getAttribute("data-marks") + " ";
      var fits = marks.indexOf(" " + chip + " ") >= 0 &&
        (!words || row.getAttribute("data-find").indexOf(words) >= 0);
      row.hidden = !fits;
      if (fits) { shown += 1; }
    });
    var all = rows.length;
    count.textContent = (shown === all ? String(all) : shown + " of " + all) +
      (all === 1 ? " user" : " users");
    nobody.hidden = shown > 0;
    each(chips.querySelectorAll("[data-chip]"), function (one) {
      one.classList.toggle("on", one.getAttribute("data-chip") === chip);
    });
  }

  function key(row) {
    if (sort.by === "space") { return Number(row.getAttribute("data-space")) || 0; }
    if (sort.by === "last") { return Number(row.getAttribute("data-last")) || 0; }
    return row.getAttribute("data-user").toLowerCase();
  }

  function sortList() {
    rows.sort(function (a, b) {
      var x = key(a);
      var y = key(b);
      var way = x < y ? -1 : (x > y ? 1 : 0);
      return sort.down ? -way : way;
    });
    rows.forEach(function (row) { body.appendChild(row); });
    each(list.querySelectorAll("button.sort"), function (one) {
      var mine = one.getAttribute("data-sort") === sort.by;
      one.parentNode.setAttribute("aria-sort", mine ? (sort.down ? "descending" : "ascending") : "none");
    });
  }

  // The details ------------------------------------------------------------

  function address(query) {
    if (window.history && window.history.replaceState) {
      window.history.replaceState(null, "", window.location.pathname + query);
    }
  }

  function show(which) {
    details.hidden = which !== "details";
    create.hidden = which !== "create";
    hint.hidden = which !== "";
    pane.classList.toggle("open", which !== "");
    pane.scrollTop = 0;
    rows.forEach(function (row) {
      row.classList.toggle("on", which === "details" && row.getAttribute("data-user") === chosen);
    });
  }

  function focusHead(inside) {
    var head = inside.querySelector("h2");
    if (head) { head.focus({ preventScroll: true }); }
  }

  function open(row) {
    var username = row.getAttribute("data-user");
    var link = row.querySelector("a.who");
    var mine = asked += 1;
    chosen = username;
    rows.forEach(function (one) { one.classList.toggle("on", one === row); });
    window.fetch(row.getAttribute("data-details"), { credentials: "same-origin" })
      .then(function (answer) {
        if (!answer.ok || answer.redirected) { throw new Error("not the details"); }
        return answer.text();
      })
      .then(function (markup) {
        // Somebody else was pressed while this one was on its way.
        if (mine !== asked) { return; }
        // Anything but the details (a sign-in page, say) is not put in the pane.
        if (markup.indexOf("data-user-details=") < 0) { throw new Error("not the details"); }
        details.innerHTML = markup;
        show("details");
        address("?user=" + encodeURIComponent(username));
        focusHead(details);
      })
      .catch(function () {
        if (mine === asked) { window.location.href = link.href; }
      });
  }

  function close() {
    var row = rowOf(chosen);
    asked += 1;
    chosen = "";
    show("");
    address("");
    if (row && !row.hidden) { row.querySelector("a.who").focus({ preventScroll: true }); }
  }

  // Presses ----------------------------------------------------------------

  document.addEventListener("click", function (event) {
    if (event.defaultPrevented) { return; }
    var at = event.target.closest("[data-chip], button.sort, [data-pane-close], #create-open, #users-list tbody tr");
    if (!at) { return; }
    if (at.hasAttribute("data-chip")) {
      chip = at.getAttribute("data-chip");
      drawList();
    } else if (at.classList.contains("sort")) {
      var by = at.getAttribute("data-sort");
      // A name starts A to Z; space and sign-in start with the most and the newest.
      sort = { by: by, down: sort.by === by ? !sort.down : by !== "name" };
      sortList();
    } else if (at.hasAttribute("data-pane-close")) {
      event.preventDefault();
      close();
    } else if (at.id === "create-open") {
      event.preventDefault();
      asked += 1;
      chosen = "+create";
      show("create");
      address("?create=1");
      var first = create.querySelector("input[name=username]");
      if (first) { first.focus({ preventScroll: true }); }
    } else {
      // A line. A press that asks for a new tab or window is left to the link.
      if (event.ctrlKey || event.metaKey || event.shiftKey || event.button) { return; }
      event.preventDefault();
      open(at);
    }
  });

  document.addEventListener("keydown", function (event) {
    if (event.key !== "Escape" || !pane.classList.contains("open")) { return; }
    // A question in front (Block? Delete data?) takes the key first.
    if (document.querySelector("dialog[open]")) { return; }
    close();
  });

  find.addEventListener("input", drawList);

  // As the page opened: on a user, on the form, or on nobody.
  var on = body.querySelector("tr.on");
  if (on) {
    chosen = on.getAttribute("data-user");
    on.scrollIntoView({ block: "nearest" });
  } else if (!create.hidden) {
    chosen = "+create";
  }
  drawList();
})();

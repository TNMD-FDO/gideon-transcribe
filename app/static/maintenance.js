// The one line about a Maintenance window (Phase 13 chapter 6).
//
// Before a window the line is the Maintenance warning. Hide puts it away
// until the window's last hour, remembered in this browser against that
// window and its start, so a window that is moved is told again; in the last
// hour it comes back and cannot be hidden. When the window's start arrives
// under an open page, the page asks whether it is held and covers itself
// where it stands (session.js), without being asked anything first.

(function () {
  "use strict";

  var line = document.getElementById("maintenance-line");
  if (!line) { return; }

  var STORE = "maintenance-hidden";
  var key = line.dataset.key || "";
  var hide = document.getElementById("maintenance-hide");
  var starts = Date.parse(line.dataset.starts || "");
  var last = Date.parse(line.dataset.last || "");

  function stored() {
    try { return window.localStorage.getItem(STORE); } catch (ignored) { return null; }
  }
  function store(value) {
    try { window.localStorage.setItem(STORE, value); } catch (ignored) { /* shown again next page */ }
  }

  // A timer longer than about 24 days overflows; a window that far off is
  // met by a later page.
  function at(when, what) {
    var wait = when - Date.now();
    if (isNaN(wait) || wait > 2000000000) { return; }
    window.setTimeout(what, Math.max(wait, 0));
  }

  if (hide) {
    if (key && stored() === key && !(last <= Date.now())) { line.hidden = true; }
    hide.addEventListener("click", function () {
      store(key);
      line.hidden = true;
    });
    // The last hour: the line returns and stays.
    at(last, function () {
      line.hidden = false;
      hide.hidden = true;
    });
  }

  // The start: ask, a moment after, whether this page is now held.
  if (!isNaN(starts)) {
    at(starts + 2000, function () {
      if (window.SESSION && window.SESSION.maintenance) { window.SESSION.maintenance(); }
    });
  }
})();

// The Maintenance page (Phase 13 chapter 6).
//
// The page asks once a minute whether the site is back. While it is not, the
// hour on the page follows the window, so an end the Admin moved is shown at
// the next question. When it is back, a person who was signed in is taken to
// the address they asked for, which is this one; a page that answered a form
// (a sign-in that was turned away, most of all) goes where the server said,
// since asking this address again would send the form a second time.

(function () {
  "use strict";

  var page = document.getElementById("maintenance-page");
  if (!page) { return; }
  var every = (parseInt(page.dataset.askEvery, 10) || 60) * 1000;

  function back() {
    if (page.dataset.go) { window.location.assign(page.dataset.go); return; }
    window.location.reload();
  }

  function ask() {
    fetch("/maintenance/state", {
      cache: "no-store",
      credentials: "same-origin",
      headers: { "X-Requested-With": "transcribe" }
    })
      .then(function (answer) { return answer.ok ? answer.json() : null; })
      .then(function (said) {
        if (!said) { return; }
        if (!said.open || !said.held) { back(); return; }
        var hour = document.getElementById("maintenance-back");
        var day = document.getElementById("maintenance-day");
        if (hour) { hour.textContent = said.back; }
        if (day) { day.textContent = said.day; }
      })
      // The app itself may be down for a minute in the middle of an upgrade;
      // the next question finds it.
      .catch(function () { /* asked again next time */ });
  }

  window.setInterval(ask, every);
})();

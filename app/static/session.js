// A session that ends under an open page (Phase 8 chapter 7).
//
// Loaded before every other script on a signed-in page. It marks every
// request a page's script makes, so the app answers a script plainly when
// the session has ended (a small JSON body and the status 401) rather than
// with the sign-in page; and when that answer comes, once, it stops the
// page: every timer and poll is cleared, nothing is asked of the server
// again, the videos pause, the controls are greyed, and one line with one
// button says what happened and offers Sign in again, which returns the
// person to this page.

(function () {
  "use strict";

  var ended = false;
  var top = 0;

  var realFetch = window.fetch;
  var realTimeout = window.setTimeout;
  var realInterval = window.setInterval;

  function ours(input) {
    var url = typeof input === "string" ? input : (input && input.url) || "";
    if (!/^[a-z][a-z0-9+.-]*:/i.test(url)) { return true; }
    return url.indexOf(window.location.origin + "/") === 0;
  }

  window.fetch = function (input, init) {
    if (ended) { return Promise.reject(new Error("The session has ended.")); }
    init = init || {};
    if (ours(input)) {
      var headers = new Headers(init.headers || (input && input.headers) || undefined);
      headers.set("X-Requested-With", "transcribe");
      init.headers = headers;
    }
    return realFetch.call(window, input, init).then(function (answer) {
      if (ended) { return answer; }
      if (answer.status === 503 && !covered) {
        // Held by a Maintenance window (Phase 13 chapter 6).
        return answer.clone().json().then(function (body) {
          if (body && body.maintenance === true) { cover(body); }
          return answer;
        }, function () { return answer; });
      }
      if (answer.status !== 401) { return answer; }
      return answer.clone().json().then(function (body) {
        if (body && body.signed_in === false) { end(body); }
        return answer;
      }, function () { return answer; });
    });
  };

  // Timer ids count up; remembering the highest is enough to clear them all.
  window.setTimeout = function () {
    if (ended) { return 0; }
    var id = realTimeout.apply(window, arguments);
    if (id > top) { top = id; }
    return id;
  };
  window.setInterval = function () {
    if (ended) { return 0; }
    var id = realInterval.apply(window, arguments);
    if (id > top) { top = id; }
    return id;
  };

  function line(body) {
    var first = {
      idle: "Your session ended after a long wait.",
      elsewhere: "You signed in from another place, so this session ended.",
      ended: "An Admin ended your session.",
      blocked: "This account cannot sign in. Contact IT.",
      deactivated: "This account cannot sign in. Contact IT."
    }[body.why] || "Your session ended.";
    if (body.why === "blocked" || body.why === "deactivated") { return first; }
    return first + (body.kept
      ? " Your cases, clips and documents are kept."
      : " Your recordings and transcripts have been removed.");
  }

  function end(body) {
    if (ended) { return; }
    ended = true;
    for (var id = 1; id <= top; id += 1) { window.clearTimeout(id); window.clearInterval(id); }
    Array.prototype.forEach.call(document.querySelectorAll("video, audio"), function (one) {
      try { one.pause(); } catch (ignored) { /* a player that is not ready */ }
    });
    document.body.classList.add("session-ended");

    var banner = document.getElementById("idle-warning");
    var words = document.getElementById("idle-words");
    var stay = document.getElementById("stay");
    var again = document.getElementById("sign-in-again");
    if (words) { words.textContent = line(body); }
    if (stay) { stay.hidden = true; }
    if (again) {
      var canSignIn = body.why !== "blocked" && body.why !== "deactivated";
      again.hidden = !canSignIn;
      again.href = "/sign-in?next=" + encodeURIComponent(window.location.pathname + window.location.search);
    }
    if (banner) { banner.hidden = false; }
  }

  // A Maintenance window that opens under an open page (Phase 13 chapter 6).
  //
  // Nothing has ended: the person is still signed in and their work is kept.
  // So unlike end() above nothing is stopped. The page is covered where it
  // stands by the Maintenance page's own words, an upload under way carries
  // on beneath the cover, and once a minute the page asks whether the site
  // is back. When it is, the page is loaded again, unless work is still in
  // hand on it, in which case the cover is only lifted. A page that needs
  // its person meanwhile (a Live recording, which only they can stop) is not
  // covered until that is over.

  var covered = false;
  var coverBox = null;
  var asking = 0;
  var work = [];
  var ASK_EVERY = 60000;
  var LOOK_AGAIN = 15000;

  function busy(needingThePage) {
    return work.some(function (one) {
      if (needingThePage && !one.needsThePage) { return false; }
      try { return !!one.busy(); } catch (ignored) { return false; }
    });
  }

  function words(tag, cls, text) {
    var made = document.createElement(tag);
    if (cls) { made.className = cls; }
    if (text) { made.textContent = text; }
    return made;
  }

  function fill(body) {
    coverBox.textContent = "";
    var card = words("div", "card closed-door");
    var title = words("h1", "closed-title", "The site is under maintenance");
    title.id = "maintenance-cover-title";
    card.appendChild(title);
    var until = words("p", "closed-until", "Back at ");
    until.appendChild(words("b", "", body.back || ""));
    until.appendChild(document.createTextNode(body.day ? ", " + body.day + "." : "."));
    card.appendChild(until);
    if (body.message) {
      var said = words("div", "said");
      said.appendChild(words("span", "from", "From IT"));
      said.appendChild(document.createTextNode(body.message));
      card.appendChild(said);
    }
    var kept = words("p", "kept");
    kept.appendChild(words("b", "", "You are still signed in and your work is kept."));
    kept.appendChild(document.createTextNode(" Anything already in the Queue carries on. This page checks every minute and comes back by itself."));
    card.appendChild(kept);
    var foot = words("p", "muted small foot");
    var out = words("a", "", "Sign out");
    out.href = "/sign-out";
    foot.appendChild(out);
    card.appendChild(foot);
    coverBox.appendChild(card);
  }

  function state() {
    return realFetch.call(window, "/maintenance/state", {
      cache: "no-store",
      credentials: "same-origin",
      headers: { "X-Requested-With": "transcribe" }
    }).then(function (answer) { return answer.ok ? answer.json() : null; });
  }

  function cover(body) {
    if (ended || covered) { return; }
    if (busy(true)) {
      // The person is needed on this page; look again shortly.
      realTimeout.call(window, look, LOOK_AGAIN);
      return;
    }
    covered = true;
    coverBox = words("div", "maintenance-cover");
    coverBox.id = "maintenance-cover";
    coverBox.setAttribute("role", "alertdialog");
    coverBox.setAttribute("aria-modal", "true");
    coverBox.setAttribute("aria-labelledby", "maintenance-cover-title");
    fill(body);
    document.body.appendChild(coverBox);
    asking = realInterval.call(window, function () {
      state().then(function (said) {
        if (!said) { return; }
        if (said.open && said.held) { fill(said); return; }
        uncover();
      }, function () { /* the app may be down mid-upgrade; asked again */ });
    }, ASK_EVERY);
  }

  function uncover() {
    window.clearInterval(asking);
    covered = false;
    if (busy(false)) {
      if (coverBox) { coverBox.remove(); coverBox = null; }
      return;
    }
    window.location.reload();
  }

  // Asked by the Maintenance warning when a window's start arrives, and by
  // a page that put off its cover.
  function look() {
    if (ended || covered) { return; }
    state().then(function (said) {
      if (said && said.open && said.held) { cover(said); }
    }, function () { /* nothing to cover with; the next answer covers */ });
  }

  window.SESSION = {
    ended: function () { return ended; },
    end: end,
    maintenance: look,
    // A page says when work is in hand on it, so that a Maintenance window
    // neither loads the page again over the work nor, where the person is
    // needed (needsThePage), covers it.
    working: function (isBusy, needsThePage) {
      work.push({ busy: isBusy, needsThePage: !!needsThePage });
    }
  };
})();

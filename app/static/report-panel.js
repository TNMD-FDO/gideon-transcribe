// The comparison (Phase 8 chapter 4, part 3), drawn on the Comparison page
// (Phase 12 chapter 11, v1.213.0).
//
// Until v1.212.0 this script also drew the Report tab of the incident page
// and the recording page (the documents' pages stacked at the panel's
// width) and the comparison as a layer over it; both left with the shelf,
// and the drawing of a comparison is what stays: the state line with
// Compare again and Comparison to Word, the marks as pills that filter, the
// order (by time, by recording on a case comparison, by page), one row per
// finding with the paragraph and the moment as citations, and on each row
// Make it a note, a note and Dismiss. A moment plays in the Preview window.
//
// Against the whole case (Phase 13 chapter 4, v1.249.0) the drawing is by
// claim: one row per claim of the report with a square for every recording
// read, opening in place to each recording's moment and the lines beside
// it; the same readings by day and time or by recording; and which days'
// recordings were read, with the days to tick. A comparison made before
// v1.249.0 keeps the older drawing until its Compare again.
//
// From v1.254.0 (Phase 13 chapter 9) the marks are pressed: a claim's mark
// opens why it has the mark, what would change it and a person's decision
// (I agree, or another mark with their words); a square plays its
// recording's moment or, empty, searches that recording alone; and what
// Compare again carried over, with what found no claim, is listed.

(function () {
  "use strict";

  // The two quote marks are written by their numbers: inside a pattern a
  // quote reads as the start of a string to the scripts' checker
  // (test_scripts.py), which then reads the rest of the file out of step.
  function escape(text) {
    return String(text === undefined || text === null ? "" : text)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/\x22/g, "&quot;").replace(/\x27/g, "&#39;");
  }

  function cookie(name) {
    var found = document.cookie.match("(^|;)\\s*" + name + "\\s*=\\s*([^;]+)");
    return found ? found.pop() : "";
  }

  function post(url, fields) {
    var body = new URLSearchParams();
    Object.keys(fields).forEach(function (key) { body.append(key, fields[key]); });
    return fetch(url, { method: "POST", headers: { "X-CSRFToken": cookie("csrftoken") }, body: body })
      .then(function (answer) { return answer.json().then(function (said) { return { ok: answer.ok, said: said }; }); });
  }

  var comparisons = {};

  function shorten(text, most) {
    text = String(text || "");
    if (text.length <= most) { return text; }
    var cut = text.lastIndexOf(" ", most);
    return text.slice(0, cut > most / 2 ? cut : most) + "...";
  }
  function quoted(text) { return escape(text).replace(/\x27/g, "&#39;"); }

  function drawComparison(box, urls, setTitle, hooks) {
    if (!box) { return; }
    hooks = hooks || {};
    var key = urls.comparison + "?" + urls.home + "=" + urls.homeId;
    var kept = comparisons[key] || { filter: "", order: "time", timer: null };
    comparisons[key] = kept;
    box.dataset.key = key;
    if (setTitle) { setTitle("Comparison, " + (urls.title || "")); }

    function load() {
      return fetch(key).then(function (answer) { return answer.ok ? answer.json() : null; }).then(function (state) {
        if (!state) { box.innerHTML = "<p class='muted'>The comparison could not be read just now.</p>"; return; }
        kept.state = state;
        render();
        window.clearTimeout(kept.timer);
        if (state.busy) { kept.timer = window.setTimeout(load, 3000); }
        if (hooks.loaded) { hooks.loaded(state); }
      });
    }

    function ordered(rows) {
      var C = kept.state;
      if (kept.order === "recording" && C.home === "case") {
        return rows.slice().sort(function (a, b) { return (a.recording || "").localeCompare(b.recording || "") || ((a.at === null || a.at === undefined ? -1 : a.at) - (b.at === null || b.at === undefined ? -1 : b.at)); });
      }
      if (kept.order === "page") {
        // By page (v1.213.0): the report's own order; a Not in the report
        // finding has no page and comes last.
        return rows.slice().sort(function (a, b) { return ((a.page || 9999) - (b.page || 9999)) || ((a.n || 0) - (b.n || 0)); });
      }
      return rows;
    }

    // By claim (Phase 13 chapter 4, v1.249.0): the whole case read as one row
    // per claim. The claims were read off the report once and every
    // recording asked about them; a row says which recordings show the claim,
    // which say otherwise, which were set aside and how many were not there,
    // and opens in place to each recording's moment with the lines beside it.
    // From v1.253.0 (Phase 13 chapter 8) the marks say what was found: a
    // claim only an officer tells is Officer says so, one nothing was found
    // for is Not found and can be searched for here; a row says what the
    // recordings were asked, what the report concluded, and what a reading
    // that shows the claim is apart from it on.
    var STATE_MARK = { shows: "agrees", otherwise: "differs", officer: "officer_says_so", aside: "" };
    var STRIP_WORDS = { shows: "shows it", otherwise: "says otherwise", aside: "set aside", officer: "an officer says so", none: "not there" };
    var GROUPS = [
      { state: "otherwise", one: "Says otherwise", unit: ["recording", "recordings"] },
      { state: "shows", one: "Shows it", unit: ["recording", "recordings"] },
      { state: "officer", one: "An officer says so", unit: ["recording", "recordings"] },
      { state: "aside", one: "Set aside", unit: ["reading", "readings"] }
    ];
    function icon(name) { return "<svg class='i' aria-hidden='true'><use href='#i-" + name + "'></use></svg>"; }
    function plural(n, units) { return n + " " + units[n === 1 ? 0 : 1]; }
    function rowsOf(C, claim) { return (C.findings || []).filter(function (one) { return one.claim_id === claim.id; }); }
    function claimOf(C, id) { return (C.claims || []).filter(function (one) { return one.id === id; })[0] || null; }
    function otherWords(claim) { return !!(claim.ask || claim.conclusion || (claim.apart && claim.apart.length)); }
    function apartHtml(said) { return "<b>" + escape(said.label) + (said.words ? ":" : ".") + "</b>" + (said.words ? " " + escape(said.words) : ""); }
    function foundBy(one) {
      if (one.by_hand) { return " <span class='by'>found by " + escape(one.by_hand) + "</span>"; }
      return one.looked ? " <span class='by'>found by searching again</span>" : "";
    }

    // Under a claim's count: the other word a recording used, the small
    // thing a reading is apart on, the report's conclusion, and the
    // officer's own words where the claim is about what an officer said.
    function wordsHtml(claim, rows) {
      var html = "";
      (claim.apart || []).forEach(function (said) {
        html += "<div class='cmp-said small'>" + apartHtml(said) + " <span class='muted'>&middot; " +
          (said.label.indexOf("Apart") === 0 ? "a small thing by eye, never counted as a difference" : "taken as the same thing") + "</span></div>";
      });
      if (claim.conclusion) {
        html += "<div class='cmp-said conclusion small'><b>The report&#39;s conclusion:</b> <span class='w'>" + escape(claim.conclusion) + "</span> " +
          "<span class='muted'>is not something a recording can show. The readings say what was seen and said; whether it is so is yours to judge.</span></div>";
      }
      var shows = rows.filter(function (one) { return one.state === "shows"; });
      if (shows.length && shows.every(function (one) { return one.officer_own; })) {
        html += "<div class='cmp-said small'><b>The officer&#39;s own words.</b> <span class='muted'>The claim is about what an officer said, so the officer&#39;s voice on the recording is the thing itself.</span></div>";
      }
      return html;
    }

    // Search for it, on a claim nothing was found for: the words the app
    // searched by when the comparison was made, and the case's own Search
    // over the recordings read, with words to press on and off. A hit can
    // be made a reading that shows the claim or says otherwise.
    function lookHtml(C, claim) {
      var id = escape(claim.id);
      var looked = claim.looked || {};
      var mine = kept.look && kept.look[claim.id];
      var html = "<div class='cmp-look'>";
      if (looked.words && looked.words.length) {
        var did = !looked.hits ? "none of these words is said or seen on the recordings read"
          : plural(looked.hits, ["line holds", "lines hold"]) + " these words" +
            (looked.read ? ", " + plural(looked.read, ["passage", "passages"]) + " read, " + (looked.found ? plural(looked.found, ["reading", "readings"]) + " found" : "none shows the claim") : "");
        html += "<p class='lab'>Searched for when the comparison was made <span class='muted'>&middot; " + escape(did) + "</span></p>" +
          "<div class='chips'>" + looked.words.map(function (word) { return "<span class='pill small'>" + escape(word) + "</span>"; }).join("") + "</div>";
      }
      if (!mine) {
        return html + "<div class='acts'><button type='button' class='tiny primary' data-look='" + id + "' title='The case&#39;s Search over the recordings read: the words, close forms of them and near spellings, said or seen'>Search for it</button></div></div>";
      }
      var on = mine.words.filter(function (word) { return mine.on[word]; });
      html += "<p class='lab'>" + (mine.only ? "Searching " + escape(mine.onlyName || "one recording") + " alone" : "Search for it yourself") + " <span class='muted'>&middot; press a word on or off, or add one. This is the case&#39;s Search: the words, close forms and near spellings, said or seen. It does not search by meaning.</span>" +
        (mine.only ? " <button type='button' class='tiny ghost' data-look-all='" + id + "'>Search every recording read</button>" : "") + "</p>" +
        "<div class='chips'>" + mine.words.map(function (word) {
          return "<button type='button' class='pill small" + (mine.on[word] ? " on" : "") + "' aria-pressed='" + (mine.on[word] ? "true" : "false") + "' data-look-word='" + escape(word) + "' data-claim='" + id + "'>" + escape(word) + "</button>";
        }).join("") +
        "<input type='text' class='small' maxlength='40' placeholder='another word, then Enter' data-look-input='" + id + "' aria-label='Another word to search for'>" +
        "<button type='button' class='tiny ghost' data-look-add='" + id + "'>Add</button>" +
        "<span class='grow'></span><button type='button' class='tiny ghost' data-look-close='" + id + "'>Close the search</button></div>";
      if (mine.busy) { return html + "<p class='muted small none'>Searching...</p></div>"; }
      if (mine.failed) { return html + "<p class='muted small none'>The search could not be read just now. Press a word to try again.</p></div>"; }
      if (!on.length) { return html + "<p class='muted small none'>No word is switched on.</p></div>"; }
      var hits = mine.hits || [];
      if (!hits.length) {
        return html + "<p class='muted small none'>Nothing said or seen with the words switched on, on the " + plural(mine.recordings || (C.recordings || []).length, ["recording", "recordings"]) + " read.</p></div>";
      }
      html += "<ul class='cmp-hits'>" + hits.map(function (hit, at) {
        return "<li><a class='cite play' href='#' data-at='" + hit.at + "' data-recording='" + escape(hit.recording_id) + "' title='Play this moment here'>" + icon("play") + " " + escape(hit.clock || "") + "</a>" +
          "<span class='muted'>" + (String(hit.clock || "").indexOf(hit.recording) < 0 ? escape(hit.recording) : "") + "</span>" +
          "<span class='kind'>" + escape(hit.kind_words) + "</span>" +
          "<span class='said'>" + (hit.who ? "<b>" + escape(hit.who) + ":</b> " : "") + hit.html + (hit.close ? " <span class='muted'>(a near match, not the word itself)</span>" : "") + "</span>" +
          (hit.added ? "<span class='muted'>added as a reading</span>"
            : "<span class='says'><button type='button' class='tiny' data-hit-says='shows' data-hit='" + at + "' data-claim='" + id + "' title='Make this moment a reading that shows the claim; the claim&#39;s mark follows'>This shows it</button> " +
              "<button type='button' class='tiny' data-hit-says='otherwise' data-hit='" + at + "' data-claim='" + id + "' title='Make this moment a reading that says otherwise; the claim&#39;s mark follows'>This says otherwise</button></span>") + "</li>";
      }).join("") + "</ul>";
      if (mine.more) { html += "<p class='muted small none'>More than these were found: switch a word off to narrow it.</p>"; }
      return html + "</div>";
    }

    // The box for another word keeps the cursor through the page's redraws,
    // so a second word can be typed straight after the first.
    function drawn(id) {
      var mine = kept.look && kept.look[id];
      render();
      if (!mine || !mine.typing) { return; }
      var input = box.querySelector("[data-look-input='" + id + "']");
      if (input && (document.activeElement === document.body || box.contains(document.activeElement))) { input.focus(); }
    }

    function search(id) {
      var mine = kept.look && kept.look[id];
      if (!mine) { return; }
      var on = mine.words.filter(function (word) { return mine.on[word]; });
      if (mine.asked && !on.length) { mine.hits = []; mine.busy = false; drawn(id); mine.typing = false; return; }
      mine.busy = true;
      mine.failed = false;
      var turn = mine.turn = (mine.turn || 0) + 1;
      drawn(id);
      var fields = { claim: id, words: on.join(","), home: urls.home };
      fields[urls.home] = urls.homeId;
      // One recording alone (v1.254.0): an empty square pressed.
      if (mine.only) { fields.only = mine.only; }
      post(kept.state.look_url, fields).then(function (got) {
        if (kept.look[id] !== mine || mine.turn !== turn) { return; }
        mine.busy = false;
        if (!got.ok) { mine.failed = true; drawn(id); mine.typing = false; return; }
        if (!mine.asked) {
          mine.asked = true;
          mine.words = (got.said.words || []).slice();
          mine.words.forEach(function (word) { mine.on[word] = true; });
        }
        mine.hits = got.said.hits || [];
        mine.more = !!got.said.more;
        mine.recordings = got.said.recordings;
        drawn(id);
        mine.typing = false;
      }).catch(function () {
        if (kept.look[id] !== mine || mine.turn !== turn) { return; }
        mine.busy = false;
        mine.failed = true;
        drawn(id);
        mine.typing = false;
      });
    }

    function addWord(id, typed) {
      var mine = kept.look && kept.look[id];
      // The quote mark is written by its number: inside a pattern it reads
      // as the start of a string to the scripts' checker (test_scripts.py).
      var word = String(typed || "").replace(/[\x22,]/g, " ").replace(/\s+/g, " ").trim().toLowerCase();
      if (!mine || word.length < 2) { return; }
      var on = mine.words.filter(function (one) { return mine.on[one]; });
      if (!mine.on[word] && on.length >= 8) { UI.toast("Eight words at most: switch one off first."); return; }
      if (mine.words.indexOf(word) < 0) { mine.words.push(word); }
      mine.on[word] = true;
      mine.typing = true;
      search(id);
    }

    // One square a recording read, each a button (Phase 13 chapter 9,
    // v1.254.0): a filled one plays that recording's moment and shows its
    // reading under the claim; an empty one says the recording was not
    // there and offers to search that recording alone.
    function stripHtml(C, claim) {
      var names = C.recordings || [];
      var picked = kept.square ? kept.square[claim.id] : undefined;
      return "<span class='cams' role='group' aria-label='" + escape(claim.lead + (claim.rest && claim.rest.length ? ", " + claim.rest.join(", ") : "")) + "'>" +
        (claim.strip || []).map(function (state, at) {
          var said = (names[at] || "") + ": " + (STRIP_WORDS[state] || "") + (state === "none" ? ", press to search it" : ", press to play it");
          return "<button type='button' class='sq " + escape(state) + (picked === at ? " on" : "") + "' data-square='" + at + "' data-claim='" + escape(claim.id) + "' aria-pressed='" + (picked === at ? "true" : "false") + "' title='" + escape(said) + "' aria-label='" + escape(said) + "'></button>";
        }).join("") + "</span>";
    }

    // What a pressed square shows under its claim: that recording's own
    // readings opened, or that it was not there, with the search of it.
    var SQUARE_RANK = { otherwise: 0, shows: 1, officer: 2, aside: 3 };
    function squareRows(C, claim, at) {
      var id = (C.recording_ids || [])[at];
      return rowsOf(C, claim).filter(function (one) { return id && one.recording_id === id; })
        .sort(function (a, b) { return (SQUARE_RANK[a.state] || 0) - (SQUARE_RANK[b.state] || 0); });
    }
    function squareHtml(C, claim, opened) {
      var at = kept.square ? kept.square[claim.id] : undefined;
      if (at === undefined) { return ""; }
      var rows = squareRows(C, claim, at);
      // Opened, every reading is already listed below.
      if (rows.length) { return opened ? "" : rows.map(function (one) { return evidenceHtml(C, one, true); }).join(""); }
      var name = (C.recordings || [])[at] || "This recording";
      var id = (C.recording_ids || [])[at] || "";
      var mine = kept.look && kept.look[claim.id];
      return "<div class='ev none'><div class='hd'><span class='cam'>" + escape(name) + "</span>" +
        "<span class='said muted'>was not there for this claim: nothing in it was found to show the claim or say otherwise.</span></div>" +
        (id && !(mine && mine.only === id) ? "<div class='acts'><button type='button' class='tiny' data-look-one='" + escape(claim.id) + "' data-on='" + escape(id) + "' title='The case&#39;s Search, over this one recording, for the claim&#39;s words'>Search this recording for it</button></div>" : "") +
        "</div>";
    }

    // Why this mark, and the person's decision (v1.254.0): opened under a
    // claim by a press on its mark. One sentence on why the app gave the
    // mark and one on what would change it, the moment to play first, and
    // I agree or Decide otherwise; a decision carries the person's name and
    // the day, and the app's mark stays beside it.
    function whyHtml(C, claim, rows, opened) {
      var id = escape(claim.id);
      var said = claim.why_said || {};
      var dec = claim.decided;
      var best = rows.filter(function (one) { return one.id === claim.best; })[0];
      var canSearch = (claim.app_mark === "officer_says_so" || claim.app_mark === "not_found") && !(kept.look && kept.look[claim.id]);
      var html = "<div class='cmp-why'><p class='lab'>" + (dec && dec.otherwise ? "Why the app marked it " : "Why ") + escape(claim.app_mark_words || claim.mark_words) + "</p>" +
        "<p>" + escape(said.why || "") + "</p><p class='muted'>" + escape(said.turn || "") + "</p><div class='acts'>" +
        (best ? "<button type='button' class='tiny primary' data-play-row='" + escape(best.id) + "' title='Play this moment here'>" + icon("play") + " Play the moment: " + escape(best.recording) + (String(best.clock || "").indexOf(best.recording) < 0 ? ", " + escape(best.clock || "") : "") + "</button> " : "") +
        (canSearch ? "<button type='button' class='tiny' data-look='" + id + "'>Search for it</button> " : "") +
        (opened ? "" : "<button type='button' class='tiny ghost' data-open='" + id + "'>Every recording on this claim</button>") +
        "</div><div class='decide'>";
      if (dec) {
        html += "<p class='lab'>Decided by " + escape(dec.by) + ", " + escape(dec.when || dec.day) + ": " + escape(dec.as_words) +
          " <span class='muted'>&middot; " + (dec.otherwise ? "the app marked it " + escape(claim.app_mark_words) : "as the app marked it") + "</span></p>" +
          (dec.why ? "<p>&ldquo;" + escape(dec.why) + "&rdquo;</p>" : "");
        if (dec.was) { html += "<p class='again'><b>Compare again read this claim in other words.</b> When it was decided it read: &ldquo;" + escape(dec.was) + "&rdquo;</p>"; }
        if (dec.worded && !dec.was) { html += "<p class='muted small'>Compare again read this claim in nearly the same words. When it was decided it read: &ldquo;" + escape(dec.worded) + "&rdquo;</p>"; }
        if (dec.moved) { html += "<p class='again'><b>The app&#39;s mark has changed since this was decided:</b> it was " + escape(dec.then_words) + " then and is " + escape(claim.app_mark_words) + " now.</p>"; }
        html += "<div class='acts'>" +
          (dec.was || dec.moved ? "<button type='button' class='tiny primary' data-still='" + id + "' title='The decision stands as it is, in your name from now'>Still right</button> " : "") +
          "<button type='button' class='tiny ghost' data-undecide='" + id + "'>Undo the decision</button></div>";
      } else {
        html += "<p class='lab'>Your decision <span class='muted'>&middot; the app proposes, you decide</span></p><div class='acts'>" +
          "<button type='button' class='tiny primary' data-agree='" + id + "'>I agree: " + escape(claim.app_mark_words || claim.mark_words) + "</button> " +
          "<button type='button' class='tiny' data-other='" + id + "' aria-expanded='" + (kept.other && kept.other[claim.id] ? "true" : "false") + "'>Decide otherwise</button></div>";
        if (kept.other && kept.other[claim.id]) {
          html += "<div class='other'><span class='muted'>It is:</span>" + (C.decide_marks || []).filter(function (mark) { return mark.key !== claim.app_mark; }).map(function (mark) {
            return "<button type='button' class='pill small mark " + escape(mark.key) + "' data-as='" + escape(mark.key) + "' data-claim='" + id + "'>" + escape(mark.words) + "</button>";
          }).join("") + "<input type='text' class='small' maxlength='300' placeholder='a few words on why, kept with your name' data-decide-why='" + id + "' aria-label='Why you decide otherwise'></div>";
        }
      }
      return html + "</div></div>";
    }

    // Under the mark: who decided and when, with the app's mark beside a
    // decision that is otherwise; or that the mark is the app's, and I agree.
    function decisionHtml(claim) {
      var dec = claim.decided;
      if (!dec) {
        return "<div class='cmp-dec small muted'>the app&#39;s mark <button type='button' class='tiny ghost' data-agree='" + escape(claim.id) + "' title='Decide that the app&#39;s mark is right'>I agree</button></div>";
      }
      return "<div class='cmp-dec small muted' title='" + escape(dec.when || "") + "'>decided by <b>" + escape(dec.by) + "</b>, " + escape(dec.day) +
        (dec.otherwise ? " <span class='pill small app'>the app: " + escape(claim.app_mark_words) + "</span>" : "") +
        (dec.was || dec.moved ? " <button type='button' class='tiny' data-why='" + escape(claim.id) + "' data-keep-open='1' title='" + (dec.was ? "Compare again read this claim in other words" : "The app&#39;s mark has changed since this was decided") + "'>Look again</button>" : "") +
        // Undo beside the decision (v1.255.0): I agree is one press under the
        // mark, and so is the way back; the box keeps its own Undo as well.
        " <button type='button' class='tiny ghost' data-undecide='" + escape(claim.id) + "' title='Take the decision off: the claim is the app&#39;s again'>Undo</button></div>";
    }

    // What Compare again carried over, and what found no claim to rest on:
    // listed under the claims, so nothing a person decided is lost unsaid.
    function carriedHtml(C) {
      var told = C.carried || {};
      var html = "";
      if (told.kept || told.readings) {
        var parts = [];
        if (told.kept) { parts.push(plural(told.kept, ["decision", "decisions"]) + (told.nearly ? ", " + told.nearly + " on nearly the same words" : "") + (told.changed ? ", " + told.changed + " on words that changed" + ((C.decisions || {}).again ? " (Look again)" : "") : "")); }
        if (told.readings) { parts.push(plural(told.readings, ["reading a person found", "readings a person found"])); }
        html += "<p class='muted small cmp-carried-note'>Carried over from the comparison before: " + parts.join("; ") + ".</p>";
      }
      var left = told.unmatched || [];
      if (!left.length) { return html; }
      html += "<div class='cmp-carried'><p class='lab'>" + plural(left.length, ["claim", "claims"]) + " decided or found before Compare again " + (left.length === 1 ? "was" : "were") + " not read this time <span class='muted'>&middot; nothing was dropped. Read each; decide the claim it belongs to above if there is one, then drop it. Compare again tries each once more.</span></p><ul>" +
        left.map(function (one) {
          var dec = one.decided;
          return "<li><span class='said'><b>" + escape(one.claim) + "</b> <span class='muted'>page " + escape(one.page) + ", para " + escape(one.n) + "</span>" +
            (dec ? "<br>decided by " + escape(dec.by) + ", " + escape(dec.when || dec.day) + ": <b>" + escape(dec.as_words) + "</b>" + (dec.why ? " &middot; &ldquo;" + escape(dec.why) + "&rdquo;" : "") : "") +
            (one.readings || []).map(function (reading) { return "<br>a reading " + escape(reading.by) + " found: " + escape(reading.recording) + " at " + escape(reading.clock) + " into it, " + escape(reading.says_words); }).join("") +
            "</span><button type='button' class='tiny ghost' data-drop-carried='" + escape(one.id) + "'>Drop it</button></li>";
        }).join("") + "</ul></div>";
      return html;
    }

    function playHtml(one) {
      return "<a class='cite play' href='#' data-at='" + one.at + "' data-recording='" + escape(one.recording_id) + "' title='Play this moment here'>" + icon("play") + " " + escape(one.clock || "") + "</a>";
    }

    // One recording's reading of a claim: its moment, the recording, why; and,
    // opened, the record's lines either side and what can be done with it.
    function evidenceHtml(C, one, opened) {
      var html = "<div class='ev " + escape(one.state) + "' data-row='" + escape(one.id) + "'>" +
        "<div class='hd'>" + playHtml(one) + (String(one.clock || "").indexOf(one.recording) < 0 ? "<span class='cam muted'>" + escape(one.recording) + "</span>" : "") +
        "<span class='said'>" + escape(one.why || "") + foundBy(one) + "</span></div>";
      if (one.state === "aside" && one.aside_words) { html += "<div class='muted small'>" + escape(one.aside_words) + "</div>"; }
      if (!opened) { return html + "</div>"; }
      if (one.apart_said && one.state === "shows") { html += "<div class='muted small'>" + apartHtml(one.apart_said) + "</div>"; }
      if (one.lines && one.lines.length && one.state !== "aside") {
        html += "<ul class='ev-lines'>" + one.lines.map(function (line) {
          var near = Math.abs((line.at || 0) - (one.at || 0)) <= 6;
          return "<li" + (near ? " class='hit'" : "") + "><span class='tm'>" + escape(line.clock) + "</span><span class='who'>" + escape(line.who) + "</span><span>" + escape(line.text) + "</span></li>";
        }).join("") + "</ul>";
      }
      if (one.note_id) { html += "<div class='muted small'>a note on " + escape(one.note_on || "the recording") + "</div>"; }
      html += "<div class='acts'>" +
        (one.state !== "aside" && C.can_make_note && !one.note_id ? "<button type='button' class='tiny primary' data-make='" + escape(one.id) + "'>Make it a note</button> " : "") +
        "<a class='btn tiny ghost' href='/recording/" + escape(one.recording_id) + "?t=" + Math.max(0, Math.floor(one.at || 0)) + "' title='The recording&#39;s own page, at this moment'>Open the recording here</a> " +
        (one.by_hand
          ? "<button type='button' class='tiny ghost' data-take-off='" + escape(one.id) + "' title='Take this reading off again; the claim&#39;s mark follows'>Take it off</button>"
          : one.state === "aside"
          ? "<button type='button' class='tiny ghost' data-put-back='" + escape(one.id) + "' title='Count this reading again; the claim&#39;s mark follows'>It is the same moment: put it back</button>"
          : "<button type='button' class='tiny ghost' data-dismiss='" + escape(one.id) + "' title='This reading is of another moment or another person: stop counting it'>Set aside</button>") +
        "</div>";
      return html + "</div>";
    }

    function claimRow(C, claim) {
      var rows = rowsOf(C, claim);
      var opened = !!(kept.open && kept.open[claim.id]);
      var whyOpen = !!(kept.why && kept.why[claim.id]);
      var squared = !!(kept.square && kept.square[claim.id] !== undefined);
      var best = rows.filter(function (one) { return one.id === claim.best; })[0];
      var html = "<tr data-finding='" + escape(claim.id) + "' data-page='" + claim.page + "' data-n='" + claim.n + "' class='claim-row" + (claim.dismissed ? " dismissed" : "") + (opened ? " open" : "") + "'>" +
        "<td class='t'><button type='button' class='pill small mark mark-press " + escape(claim.mark) + (claim.decided ? " decided" : "") + "' data-why='" + escape(claim.id) + "' aria-expanded='" + (whyOpen ? "true" : "false") + "' title='Why this mark, and your decision'>" + escape(claim.mark_words) + " <span class='q'>" + (whyOpen ? "close" : "why?") + "</span></button>" +
        decisionHtml(claim) +
        "<div><a class='cite' href='" + escape(claim.paragraph_url) + "' data-para-card='1' data-doc-url='" + escape(C.document_url || "") + "' data-page='" + claim.page + "' data-para='" + claim.n + "' data-title='" + escape(C.document || "") + "'>page " + claim.page + ", para " + claim.n + "</a></div></td>" +
        "<td><button type='button' class='claim claim-press' data-open='" + escape(claim.id) + "' aria-expanded='" + (opened ? "true" : "false") + "' title='" + (opened ? "Fold this claim" : "Every recording on this claim") + "'>" + escape(claim.claim) + "</button>";
      if (opened) {
        html += "<div class='small rests'><button type='button' class='quote-press' data-passage='1' data-page='" + claim.page + "' data-para='" + claim.n + "' data-finding='" + escape(claim.id) + "' title='" + quoted(claim.paragraph) + "'>" + escape(shorten(claim.paragraph, 320)) + "</button>" +
          "<a class='cite' hidden href='" + escape(claim.paragraph_url) + "' data-para-card='1' data-doc-url='" + escape(C.document_url || "") + "' data-page='" + claim.page + "' data-para='" + claim.n + "' data-title='" + escape(C.document || "") + "'></a></div>";
      }
      if (claim.ask) { html += "<div class='small muted cmp-asked'>Asked of the recordings as: <b>" + escape(claim.ask) + "</b></div>"; }
      html += "<div class='sum'>" + stripHtml(C, claim) + "<b>" + escape(claim.lead) + "</b>" + (claim.rest || []).map(function (part) { return " &middot; " + escape(part); }).join("") + "</div>";
      html += wordsHtml(claim, rows);
      if (claim.note) { html += "<div class='small note'><b>Note:</b> " + escape(claim.note) + "</div>"; }
      if (whyOpen) { html += whyHtml(C, claim, rows, opened); }
      // The search stands under a claim the app found nothing for, whatever
      // a person has decided since, and under any claim it was opened on.
      var searched = (claim.app_mark || claim.mark) === "not_found" || (kept.look && kept.look[claim.id]);
      if (!opened) {
        // A square pressed shows its own recording in place of the reading
        // most worth playing.
        if (squared) { html += squareHtml(C, claim, false); }
        else if (best) { html += evidenceHtml(C, best, false); }
        if (searched) { html += lookHtml(C, claim); }
        html += "<div class='acts'>" +
          (best && !squared && best.state !== "officer" && C.can_make_note && !best.note_id ? "<button type='button' class='tiny primary' data-make='" + escape(best.id) + "'>Make it a note</button> " : "") +
          "<button type='button' class='tiny ghost' data-open='" + escape(claim.id) + "'>Every recording on this claim</button> " +
          (claim.dismissed ? "<button type='button' class='tiny ghost' data-undismiss-claim='" + escape(claim.id) + "'>Undo</button>" : "<button type='button' class='tiny ghost' data-dismiss-claim='" + escape(claim.id) + "'>Dismiss</button>") +
          "</div>";
        return html + "</td></tr>";
      }
      if (squared) { html += squareHtml(C, claim, true); }
      GROUPS.forEach(function (group) {
        var mine = rows.filter(function (one) { return one.state === group.state; });
        if (!mine.length) { return; }
        html += "<div class='ev-group'>" + escape(group.one) + " &middot; " + plural(mine.length, group.unit) + "</div>" +
          mine.map(function (one) { return evidenceHtml(C, one, true); }).join("");
      });
      var names = (C.recordings || []).filter(function (name, at) { return (claim.strip || [])[at] === "none"; });
      if (names.length) {
        html += "<div class='ev-group'>Not there &middot; " + plural(names.length, ["recording", "recordings"]) + "</div>" +
          "<p class='muted small ev-names'>" + names.map(escape).join(" &middot; ") + "</p>";
      }
      if (searched) { html += lookHtml(C, claim); }
      html += "<div class='acts'>" +
        "<button type='button' class='tiny ghost' data-note-claim='" + escape(claim.id) + "'>Note on the claim</button> " +
        (claim.dismissed ? "<button type='button' class='tiny ghost' data-undismiss-claim='" + escape(claim.id) + "'>Undo</button>" : "<button type='button' class='tiny ghost' data-dismiss-claim='" + escape(claim.id) + "'>Dismiss the claim</button>") +
        " <button type='button' class='tiny ghost' data-open='" + escape(claim.id) + "'>Fold</button></div>";
      return html + "</td></tr>";
    }

    // By day and time, or by recording: the recordings' readings one a row,
    // each naming its claim; the claims no recording shows have no moment
    // and are counted under the list.
    function readingRow(C, one) {
      var claim = claimOf(C, one.claim_id) || {};
      return "<tr data-finding='" + escape(one.id) + "' data-page='" + one.page + "' data-n='" + one.n + "' class='" + (one.state === "aside" || claim.dismissed ? "dismissed" : "") + "'>" +
        "<td class='t'><span class='pill small mark " + (STATE_MARK[one.state] || "") + "'>" + escape(one.state_words) + "</span>" +
        "<div>" + playHtml(one) + "</div>" + (String(one.clock || "").indexOf(one.recording) < 0 ? "<div class='muted small'>" + escape(one.recording) + "</div>" : "") +
        (one.note_id ? "<div class='muted small'>a note on " + escape(one.note_on || "the recording") + "</div>" : "") + "</td>" +
        "<td><div class='claim'>" + escape(one.claim) + "</div>" +
        "<div class='small rests'><a class='cite' href='" + escape(one.paragraph_url) + "' data-para-card='1' data-doc-url='" + escape(C.document_url || "") + "' data-page='" + one.page + "' data-para='" + one.n + "' data-title='" + escape(C.document || "") + "'>page " + one.page + ", para " + one.n + "</a>" +
        " <span class='muted'>the claim: " + escape(claim.mark_words || "") + "</span></div>" +
        (one.why || one.by_hand ? "<div class='small why'>" + escape(one.why || "") + foundBy(one) + "</div>" : "") +
        (one.apart_said && one.state === "shows" ? "<div class='muted small'>" + apartHtml(one.apart_said) + "</div>" : "") +
        (one.state === "aside" && one.aside_words ? "<div class='muted small'>" + escape(one.aside_words) + "</div>" : "") +
        "<div class='acts'>" +
        (one.state !== "aside" && C.can_make_note && !one.note_id ? "<button type='button' class='tiny primary' data-make='" + escape(one.id) + "'>Make it a note</button> " : "") +
        (one.by_hand
          ? "<button type='button' class='tiny ghost' data-take-off='" + escape(one.id) + "'>Take it off</button>"
          : one.state === "aside"
          ? "<button type='button' class='tiny ghost' data-put-back='" + escape(one.id) + "'>Put it back</button>"
          : "<button type='button' class='tiny ghost' data-dismiss='" + escape(one.id) + "'>Set aside</button>") +
        "</div></td></tr>";
    }

    // Which recordings were read (v1.249.0): said when the run was narrowed
    // to some days, with the days to tick and Compare again with these.
    function scopeHtml(C) {
      var scope = C.scope || {};
      if (C.home !== "case" || C.busy || (!scope.words && !scope.can_change)) { return ""; }
      var html = "<div class='row cmp-scope muted small'><span>" +
        (scope.words ? escape(scope.words.charAt(0).toUpperCase() + scope.words.slice(1)) : "Every recording of the case that has a transcript is read") + "</span>";
      if (scope.can_change) {
        html += "<details class='menu cmp-days'><summary class='btn tiny ghost' title='Choose which days&#39; recordings are read'>Change " + icon("chevron-down") + "</summary><div class='menu-body'>" +
          (scope.days || []).map(function (day) {
            return "<label class='row small'><input type='checkbox' data-day='" + escape(day.key) + "'" + (day.on ? " checked" : "") + "> <span class='grow'>" + escape(day.words) + "</span><span class='muted'>" + plural(day.count, ["recording", "recordings"]) + "</span></label>";
          }).join("") +
          "<div class='sep'></div><button type='button' class='small primary' data-run-days" + (C.possible ? "" : " disabled") + ">" + (C.state ? "Compare again with these" : "Compare with these") + "</button></div></details>";
      }
      return html + "</div>";
    }

    function renderClaims(C) {
      var counts = C.counts || {};
      var marks = (C.marks || []).filter(function (mark) { return mark.key !== "not_in_report"; });
      var order = kept.claimOrder || "claim";
      var total = marks.reduce(function (n, mark) { return n + (counts[mark.key] || 0); }, 0);
      var worded = (C.claims || []).filter(otherWords).length;
      if (kept.filter === "words" && !worded) { kept.filter = ""; }
      // How far a person has got (Phase 13 chapter 9, v1.254.0): the claims
      // decided, and the filters for what is left and what was decided
      // otherwise than the app.
      var got = C.decisions || { of: 0, decided: 0, otherwise: 0, again: 0 };
      var undecided = got.of - got.decided;
      if ((kept.filter === "otherwise" && !got.otherwise) || (kept.filter === "again" && !got.again)) { kept.filter = ""; }
      var html = "<div class='row cmp-progress small'><progress max='" + (got.of || 1) + "' value='" + got.decided + "' aria-label='Claims decided'></progress>" +
        "<span>" + got.decided + " of " + plural(got.of, ["claim", "claims"]) + " decided" +
        (got.otherwise ? ", " + got.otherwise + " of them otherwise than the app" : "") +
        (got.of && got.decided === got.of ? ". Every claim has been decided by a person." : "") + "</span></div>" +
        "<div class='row search-kinds cmp-filters' style='margin-bottom: 8px'>" +
        "<button type='button' class='pill small" + (!kept.filter ? " on" : "") + "' data-filter=''>All (" + total + ")</button>" +
        marks.map(function (mark) {
          return "<button type='button' class='pill small " + mark.key + (kept.filter === mark.key ? " on" : "") + "' data-filter='" + mark.key + "'>" + escape(mark.words) + " (" + (counts[mark.key] || 0) + ")</button>";
        }).join("") +
        (worded ? "<button type='button' class='pill small words" + (kept.filter === "words" ? " on" : "") + "' data-filter='words' title='Claims where the report and the recordings use different words, or the report draws a conclusion'>The report&#39;s words differ (" + worded + ")</button>" : "") +
        "<span class='cmp-filter-gap' aria-hidden='true'></span>" +
        "<button type='button' class='pill small words" + (kept.filter === "undecided" ? " on" : "") + "' data-filter='undecided' title='Claims that carry the app&#39;s mark alone'>Not yet decided (" + undecided + ")</button>" +
        (got.otherwise ? "<button type='button' class='pill small words" + (kept.filter === "otherwise" ? " on" : "") + "' data-filter='otherwise' title='Claims a person marked otherwise than the app'>Decided otherwise (" + got.otherwise + ")</button>" : "") +
        (got.again ? "<button type='button' class='pill small words" + (kept.filter === "again" ? " on" : "") + "' data-filter='again' title='Decisions made on words that have changed, or where the app&#39;s mark has moved since'>To look at again (" + got.again + ")</button>" : "") +
        "<span class='grow'></span>" +
        "<span class='toggle order' role='group' aria-label='The order'>" +
        "<button type='button' class='small" + (order === "claim" ? " on" : "") + "' data-claim-order='claim' title='One row per claim, in the report&#39;s own order'>By claim</button>" +
        "<button type='button' class='small" + (order === "time" ? " on" : "") + "' data-claim-order='time'>By day and time</button>" +
        "<button type='button' class='small" + (order === "recording" ? " on" : "") + "' data-claim-order='recording'>By recording</button>" +
        "</span></div>";
      // A claim whose search is open stays in the list under any filter, so
      // a hit made a reading does not take its row away from under the hand.
      // The same for a claim whose why is open: a decision made under the
      // Not yet decided filter leaves the row where it is.
      function passes(one) {
        var dec = one.decided;
        if (kept.filter === "words") { return otherWords(one); }
        if (kept.filter === "undecided") { return !dec && !one.dismissed; }
        if (kept.filter === "otherwise") { return !!(dec && dec.otherwise); }
        if (kept.filter === "again") { return !!(dec && (dec.was || dec.moved)); }
        return one.mark === kept.filter;
      }
      var claims = (C.claims || []).filter(function (one) {
        return !kept.filter || passes(one) || !!(kept.look && kept.look[one.id]) || !!(kept.why && kept.why[one.id]);
      });
      if (!(C.claims || []).length) {
        return html + "<p class='muted'>No claims: the report gave the assistant nothing a recording could show.</p>";
      }
      if (order === "claim") {
        if (!claims.length) { return html + "<p class='muted'>" + (kept.filter === "undecided" ? "Every claim has been decided." : "No claim here now.") + "</p>" + carriedHtml(C); }
        return html + "<p class='muted small cmp-hint'>One row per claim of the report, and a square for each recording read: " +
          "<span class='cams-key' aria-hidden='true'><span><i class='shows'></i>shows it</span><span><i class='otherwise'></i>says otherwise</span><span><i class='officer'></i>an officer says so</span><span><i class='aside'></i>set aside</span><span><i class='none'></i>not there</span></span>. " +
          "Press a mark for why the claim has it and to decide it yourself; press a square to play that recording&#39;s moment, or to search a recording that was not there; press a claim to see every recording on it. The app proposes and a person decides; nothing joins a recording until you make it a note.</p>" +
          "<table class='inc-events compare-rows claim-rows'><tbody>" + claims.map(function (claim) { return claimRow(C, claim); }).join("") + "</tbody></table>" + carriedHtml(C);
      }
      var keep = {};
      claims.forEach(function (claim) { keep[claim.id] = true; });
      var rows = (C.findings || []).filter(function (one) { return keep[one.claim_id]; });
      if (order === "recording") {
        rows = rows.slice().sort(function (a, b) { return (a.recording || "").localeCompare(b.recording || "") || ((a.at || 0) - (b.at || 0)); });
      }
      var bare = claims.filter(function (claim) { return !rowsOf(C, claim).length; }).length;
      html += rows.length
        ? "<table class='inc-events compare-rows'><tbody>" + rows.map(function (one) { return readingRow(C, one); }).join("") + "</tbody></table>"
        : "<p class='muted'>No recording has a moment for these claims.</p>";
      if (bare) { html += "<p class='muted small'>" + plural(bare, ["claim has", "claims have"]) + " no moment on any recording, and " + (bare === 1 ? "is" : "are") + " listed By claim.</p>"; }
      return html;
    }

    function render() {
      var C = kept.state;
      var counts = C.counts || {};
      var html = "<div class='row cmp-state' style='gap: 8px; align-items: center; flex-wrap: wrap; margin-bottom: 8px'>" +
        "<button type='button' class='small' data-run" + (C.possible && !C.busy ? "" : " disabled") + " title='" + escape(C.why || "The assistant reads the report in windows of pages against the record; every finding cites the paragraph and the moment, and you mark them") + "'>" +
        (C.state === "done" ? "Compare again" : (C.busy ? "Comparing..." : "Compare")) + "</button>" +
        (C.state === "done" && C.export_url ? "<a class='btn small ghost' href='" + escape(C.export_url) + "'>Comparison to Word</a>" : "") +
        "<div class='muted small grow'>" +
        (C.busy && C.expectation && C.expectation.words
          ? window.Expectation.html({ step: (C.words || "").replace(/\.\.\.$/, ""), state: C.state, expectation: C.expectation, inline: true, leaveable: true })
          : escape(C.words || (C.possible ? "" : C.why || "")) + (C.stale ? "; " + escape(C.stale) + ", Compare again to refresh" : "")) +
        "</div></div>";
      html += scopeHtml(C);
      if (C.state === "done" && C.by_claim) {
        html += renderClaims(C);
      } else if (C.state === "done") {
        html += "<div class='row search-kinds' style='margin-bottom: 8px'>" +
          "<button type='button' class='pill small" + (!kept.filter ? " on" : "") + "' data-filter=''>All (" + Object.keys(counts).reduce(function (n, k) { return n + counts[k]; }, 0) + ")</button>" +
          (C.marks || []).map(function (mark) {
            return "<button type='button' class='pill small " + mark.key + (kept.filter === mark.key ? " on" : "") + "' data-filter='" + mark.key + "'>" + escape(mark.words) + " (" + (counts[mark.key] || 0) + ")</button>";
          }).join("") +
          "<span class='grow'></span>" +
          "<span class='toggle order' role='group' aria-label='The order'>" +
          "<button type='button' class='small" + (kept.order === "time" ? " on" : "") + "' data-order='time'>" + (C.home === "case" ? "By day and time" : "By time") + "</button>" +
          (C.home === "case" ? "<button type='button' class='small" + (kept.order === "recording" ? " on" : "") + "' data-order='recording'>By recording</button>" : "") +
          "<button type='button' class='small" + (kept.order === "page" ? " on" : "") + "' data-order='page' title='The findings in the report&#39;s own order'>By page</button>" +
          "</span></div>";
        var rows = ordered((C.findings || []).filter(function (one) { return !kept.filter || one.mark === kept.filter; }));
        if (!rows.length) {
          html += "<p class='muted'>" + (C.findings && C.findings.length ? "Nothing with that mark." : "No findings: the report and the record gave the assistant nothing to set beside each other.") + "</p>";
        } else {
          html += "<p class='muted small'>Every row cites the report's paragraph and the record's moment; read both before trusting a mark. A person marks the rows; nothing joins a recording until you make it a note.</p>";
          html += "<table class='inc-events compare-rows'><tbody>";
          rows.forEach(function (one) {
            html += "<tr data-finding='" + escape(one.id) + "'" + (one.page ? " data-page='" + one.page + "' data-n='" + one.n + "'" : "") + " class='" + (one.dismissed ? "dismissed" : "") + "'>" +
              "<td class='t'><span class='pill small mark " + escape(one.mark) + "'>" + escape(one.mark_words) + "</span>" +
              "<div>" + (one.clock ? "<a class='cite play' href='#' data-at='" + one.at + "'" + (one.recording_id ? " data-recording='" + escape(one.recording_id) + "'" : "") + " title='Play this moment here'>" + escape(one.clock) + "</a>" : "<span class='muted small'>no moment</span>") + "</div>" +
              (one.recording ? "<div class='muted small'>" + escape(one.recording) + "</div>" : "") +
              (one.note_id ? "<div class='muted small'>a note on " + escape(one.note_on || "the recording") + "</div>" : "") + "</td>" +
              "<td><div class='claim'>" + escape(one.claim) + "</div>" +
              (one.page ? "<div class='small rests'><a class='cite' href='" + escape(one.paragraph_url) + "' data-para-card='1' data-doc-url='" + escape(C.document_url || "") + "' data-page='" + one.page + "' data-para='" + one.n + "' data-title='" + escape(C.document || "") + "'>page " + one.page + ", para " + one.n + "</a>" + (one.paragraph ? " <button type='button' class='quote-press' data-passage='1' data-page='" + one.page + "' data-para='" + one.n + "' data-finding='" + escape(one.id) + "' title='" + quoted(one.paragraph) + "'>" + escape(shorten(one.paragraph, 220)) + "</button>" : "") + "</div>" : "<div class='muted small'>Not in the report</div>") +
              (one.why ? "<div class='small why'>" + escape(one.why) + "</div>" : "") +
              (one.apart_said ? "<div class='muted small'>" + apartHtml(one.apart_said) + " &middot; a small thing by eye, never counted as a difference</div>" : "") +
              (one.note ? "<div class='small note'><b>Note:</b> " + escape(one.note) + "</div>" : "") +
              "<div class='acts'>" +
              (C.can_make_note && !one.note_id ? "<button type='button' class='tiny primary' data-make='" + escape(one.id) + "'>" + ((one.at === null || one.at === undefined) ? "Choose the moment" : "Make it a note") + "</button> " : "") +
              "<button type='button' class='tiny ghost' data-note='" + escape(one.id) + "'>Note</button> " +
              (one.dismissed ? "<button type='button' class='tiny ghost' data-undismiss='" + escape(one.id) + "'>Undo</button>" : "<button type='button' class='tiny ghost' data-dismiss='" + escape(one.id) + "'>Dismiss</button>") +
              "</div></td></tr>";
          });
          html += "</tbody></table>";
        }
      } else if (!C.state) {
        html += "<p class='muted'>Nothing yet. Compare reads the report in windows of pages against the record; every finding cites both sides.</p>";
      } else if (C.state === "failed") {
        html += "<p class='muted'>The comparison did not finish. Compare again tries once more.</p>";
      }
      box.innerHTML = html;
      if (hooks.rendered) { hooks.rendered(C); }
    }

    function act(fields) {
      fields.home = urls.home;
      fields[urls.home] = urls.homeId;
      return post(urls.act || (urls.comparison + "/act"), fields).then(function (got) {
        if (!got.ok) { UI.alert({ title: "That did not go through", body: (got.said && got.said.error) || "Try again." }); return false; }
        kept.state = got.said;
        render();
        return true;
      });
    }

    // A claim's row lit again after a redraw, the report's page following.
    function relight(id) {
      var row = box.querySelector("tr[data-finding='" + id + "']");
      if (!row) { return null; }
      row.classList.add("lit");
      if (hooks.claimOpened) { hooks.claimOpened(row); }
      return row;
    }

    // A person's decision on a claim: no mark given is I agree.
    function decide(id, mark, words) {
      return act({ action: "decide_claim", claim: id, mark: mark, why: words || "" }).then(function (done) {
        var now = done ? claimOf(kept.state, id) : null;
        if (!now || !now.decided) { return; }
        if (kept.other) { delete kept.other[id]; }
        UI.toast(now.decided.otherwise
          ? "Decided: " + now.decided.as_words + ". The app's mark, " + now.app_mark_words + ", stays beside it."
          : "Decided: you agree it is " + now.decided.as_words + ".");
      });
    }

    // A square pressed: its recording's reading under the claim and its
    // moment in the Preview, or that it was not there; pressed again, closed.
    function pressSquare(id, at) {
      kept.square = kept.square || {};
      if (kept.square[id] === at) { delete kept.square[id]; render(); relight(id); return; }
      kept.square[id] = at;
      // A search of another recording alone closes with its square.
      var narrowed = kept.look && kept.look[id];
      if (narrowed && narrowed.only && narrowed.only !== (kept.state.recording_ids || [])[at]) { delete kept.look[id]; }
      render();
      relight(id);
      var claim = claimOf(kept.state, id);
      var rows = claim ? squareRows(kept.state, claim, at) : [];
      var from = box.querySelector("[data-square='" + at + "'][data-claim='" + id + "']");
      if (rows.length && rows[0].at !== null && rows[0].at !== undefined && window.Preview && window.Preview.open) {
        window.Preview.open({ recording: rows[0].recording_id, seconds: rows[0].at, from: from });
      }
    }

    // The why of a claim opened from outside (the bars in the report's
    // margin): the claim is brought into the list, lit and scrolled to.
    function openWhy(id) {
      if (!kept.state || !claimOf(kept.state, id)) { return; }
      kept.why = kept.why || {};
      kept.why[id] = true;
      kept.claimOrder = "claim";
      render();
      Array.prototype.forEach.call(box.querySelectorAll("tr.lit"), function (lit) { lit.classList.remove("lit"); });
      var row = relight(id);
      if (row) { row.scrollIntoView({ block: "center", behavior: "smooth" }); }
    }

    // The moment of a finding on an incident's clock, as the Preview plays
    // it: the finding names no recording, so the Preview opens on the
    // incident's cameras at the time of day (all-cameras shape).
    function playAt(play) {
      if (play.dataset.recording && window.Preview && window.Preview.open) {
        window.Preview.open({ recording: play.dataset.recording, seconds: parseFloat(play.dataset.at), from: play });
        return;
      }
      if (hooks.playIncident) { hooks.playIncident(parseFloat(play.dataset.at), play); }
    }

    if (!box.dataset.bound) {
      box.dataset.bound = "yes";
      box.addEventListener("click", function (event) {
        var run = event.target.closest("[data-run]");
        if (run) {
          run.disabled = true;
          var fields = {};
          fields[urls.home] = urls.homeId;
          post(urls.compare, fields).then(function (got) {
            if (!got.ok) { UI.alert({ title: "The comparison did not start", body: (got.said && got.said.error) || "Try again." }); run.disabled = false; return; }
            kept.state = got.said;
            render();
            kept.timer = window.setTimeout(load, 3000);
          });
          return;
        }
        // By claim (v1.249.0): the days to read, the order, a claim opened or
        // folded, a claim dismissed or noted, a reading put back.
        var days = event.target.closest("[data-run-days]");
        if (days) {
          var ticks = box.querySelectorAll(".cmp-days input[data-day]");
          var chosen = Array.prototype.filter.call(ticks, function (tick) { return tick.checked; }).map(function (tick) { return tick.dataset.day; });
          if (!chosen.length) { UI.alert({ title: "No day is ticked", body: "Tick at least one day to read." }); return; }
          days.disabled = true;
          var asked = { days: chosen.length === ticks.length ? "all" : chosen.join(",") };
          asked[urls.home] = urls.homeId;
          post(urls.compare, asked).then(function (got) {
            if (!got.ok) { UI.alert({ title: "The comparison did not start", body: (got.said && got.said.error) || "Try again." }); days.disabled = false; return; }
            kept.state = got.said;
            render();
            kept.timer = window.setTimeout(load, 3000);
          });
          return;
        }
        var claimOrder = event.target.closest("[data-claim-order]");
        if (claimOrder) { kept.claimOrder = claimOrder.dataset.claimOrder; render(); return; }
        var open = event.target.closest("[data-open]");
        if (open) {
          kept.open = kept.open || {};
          kept.open[open.dataset.open] = !kept.open[open.dataset.open];
          render();
          var again = box.querySelector("tr[data-finding='" + open.dataset.open + "']");
          if (again) { again.classList.add("lit"); if (hooks.claimOpened) { hooks.claimOpened(again); } }
          return;
        }
        var dismissClaim = event.target.closest("[data-dismiss-claim]");
        if (dismissClaim) { act({ action: "dismiss_claim", claim: dismissClaim.dataset.dismissClaim }); return; }
        var undoClaim = event.target.closest("[data-undismiss-claim]");
        if (undoClaim) { act({ action: "undismiss_claim", claim: undoClaim.dataset.undismissClaim }); return; }
        var noteClaim = event.target.closest("[data-note-claim]");
        if (noteClaim) {
          var noted = claimOf(kept.state, noteClaim.dataset.noteClaim);
          UI.prompt({ title: "A note on this claim", body: "The office's own words; printed with the comparison.", value: noted ? noted.note : "", ok: "Save" })
            .then(function (text) { if (text !== null) { act({ action: "note_claim", claim: noteClaim.dataset.noteClaim, note: text }); } });
          return;
        }
        var back = event.target.closest("[data-put-back]");
        if (back) { act({ action: "put_back", finding: back.dataset.putBack }); return; }
        // Search for it (v1.253.0): the search opened and closed, a word
        // pressed on or off or added, a hit made a reading, a reading a
        // person made taken off again.
        var look = event.target.closest("[data-look]");
        if (look) {
          kept.look = kept.look || {};
          kept.look[look.dataset.look] = { words: [], on: {}, hits: [], asked: false };
          search(look.dataset.look);
          return;
        }
        var lookClose = event.target.closest("[data-look-close]");
        if (lookClose) { delete kept.look[lookClose.dataset.lookClose]; render(); return; }
        var lookWord = event.target.closest("[data-look-word]");
        if (lookWord) {
          var mine = kept.look && kept.look[lookWord.dataset.claim];
          if (!mine) { return; }
          var word = lookWord.dataset.lookWord;
          if (!mine.on[word] && mine.words.filter(function (one) { return mine.on[one]; }).length >= 8) { UI.toast("Eight words at most: switch one off first."); return; }
          mine.on[word] = !mine.on[word];
          search(lookWord.dataset.claim);
          return;
        }
        var lookAdd = event.target.closest("[data-look-add]");
        if (lookAdd) {
          var typed = box.querySelector("[data-look-input='" + lookAdd.dataset.lookAdd + "']");
          addWord(lookAdd.dataset.lookAdd, typed ? typed.value : "");
          return;
        }
        var says = event.target.closest("[data-hit-says]");
        if (says) {
          var panel = kept.look && kept.look[says.dataset.claim];
          var hit = panel && panel.hits[parseInt(says.dataset.hit, 10)];
          if (!hit) { return; }
          says.disabled = true;
          var claimId = says.dataset.claim;
          act({ action: "add_reading", claim: claimId, on: hit.recording_id, at: hit.at, says: says.dataset.hitSays, kind: hit.kind }).then(function (done) {
            if (!done) { says.disabled = false; return; }
            hit.added = true;
            kept.open = kept.open || {};
            kept.open[claimId] = true;
            render();
            var now = claimOf(kept.state, claimId);
            UI.toast("Added as a reading." + (now ? " The claim is now " + now.mark_words + "." : ""));
          }).catch(function () { says.disabled = false; UI.alert({ title: "That did not go through", body: "The moment could not be made a reading. Search again and try once more." }); });
          return;
        }
        var off = event.target.closest("[data-take-off]");
        if (off) {
          var taken = (kept.state.findings || []).filter(function (one) { return one.id === off.dataset.takeOff; })[0];
          act({ action: "take_off", finding: off.dataset.takeOff }).then(function (done) {
            if (!done || !taken) { return; }
            var now = claimOf(kept.state, taken.claim_id);
            UI.toast("Taken off." + (now ? " The claim is " + now.mark_words + " again." : ""));
            if (kept.look && kept.look[taken.claim_id]) { search(taken.claim_id); }
          });
          return;
        }
        // Marks you can press (Phase 13 chapter 9, v1.254.0): the why of a
        // mark opened and closed, a square pressed, one recording searched,
        // a moment played from the why, and a decision made, said to be
        // still right, undone, or dropped where it found no claim.
        var why = event.target.closest("[data-why]");
        if (why) {
          kept.why = kept.why || {};
          kept.why[why.dataset.why] = why.dataset.keepOpen ? true : !kept.why[why.dataset.why];
          render();
          relight(why.dataset.why);
          return;
        }
        var square = event.target.closest("[data-square]");
        if (square) { pressSquare(square.dataset.claim, parseInt(square.dataset.square, 10)); return; }
        var lookOne = event.target.closest("[data-look-one]");
        if (lookOne) {
          var spot = (kept.state.recording_ids || []).indexOf(lookOne.dataset.on);
          kept.look = kept.look || {};
          kept.look[lookOne.dataset.lookOne] = { words: [], on: {}, hits: [], asked: false, only: lookOne.dataset.on, onlyName: (kept.state.recordings || [])[spot] || "" };
          search(lookOne.dataset.lookOne);
          return;
        }
        var lookAll = event.target.closest("[data-look-all]");
        if (lookAll) {
          var wide = kept.look && kept.look[lookAll.dataset.lookAll];
          if (wide) { wide.only = ""; wide.onlyName = ""; search(lookAll.dataset.lookAll); }
          return;
        }
        var playRow = event.target.closest("[data-play-row]");
        if (playRow) {
          var toPlay = (kept.state.findings || []).filter(function (one) { return one.id === playRow.dataset.playRow; })[0];
          if (toPlay && window.Preview && window.Preview.open) { window.Preview.open({ recording: toPlay.recording_id, seconds: toPlay.at || 0, from: playRow }); }
          return;
        }
        var agree = event.target.closest("[data-agree]");
        if (agree) { agree.disabled = true; decide(agree.dataset.agree, "", ""); return; }
        var still = event.target.closest("[data-still]");
        if (still) {
          var held = claimOf(kept.state, still.dataset.still);
          if (held && held.decided) { still.disabled = true; decide(held.id, held.decided.as, held.decided.why); }
          return;
        }
        var other = event.target.closest("[data-other]");
        if (other) {
          kept.other = kept.other || {};
          kept.other[other.dataset.other] = !kept.other[other.dataset.other];
          render();
          relight(other.dataset.other);
          var whyBox = box.querySelector("[data-decide-why='" + other.dataset.other + "']");
          if (whyBox) { whyBox.focus(); }
          return;
        }
        var asMark = event.target.closest("[data-as]");
        if (asMark) {
          var typedWhy = box.querySelector("[data-decide-why='" + asMark.dataset.claim + "']");
          asMark.disabled = true;
          decide(asMark.dataset.claim, asMark.dataset.as, typedWhy ? typedWhy.value : "");
          return;
        }
        var undecide = event.target.closest("[data-undecide]");
        if (undecide) {
          var undone = undecide.dataset.undecide;
          act({ action: "undecide_claim", claim: undone }).then(function (done) {
            var now = done ? claimOf(kept.state, undone) : null;
            if (now) { UI.toast("The decision is undone. The claim is the app's again: " + now.mark_words + "."); }
          });
          return;
        }
        var dropCarried = event.target.closest("[data-drop-carried]");
        if (dropCarried) { act({ action: "drop_carried", entry: dropCarried.dataset.dropCarried }); return; }
        var filter = event.target.closest("[data-filter]");
        // A filter pressed is a new view: the whys that were open close, so
        // the list holds what the filter says and nothing kept from before.
        if (filter) { kept.filter = filter.dataset.filter; kept.why = {}; render(); return; }
        var order = event.target.closest("[data-order]");
        if (order) { kept.order = order.dataset.order; render(); return; }
        var play = event.target.closest(".cite.play[data-at]");
        if (play) { event.preventDefault(); playAt(play); return; }
        // The quote (v1.220.0): the passage window where the page has one,
        // the paragraph card under the cite elsewhere.
        var quote = event.target.closest("[data-passage]");
        if (quote) {
          event.preventDefault();
          if (hooks.passage) { hooks.passage(quote); return; }
          var cite = quote.parentNode.querySelector("a[data-para-card]");
          if (cite && window.PARAGRAPH_CARD) { window.PARAGRAPH_CARD.open(cite); }
          return;
        }
        var make = event.target.closest("[data-make]");
        if (make) {
          var finding = (kept.state.findings || []).filter(function (one) { return one.id === make.dataset.make; })[0];
          if (finding && (finding.at === null || finding.at === undefined) && finding.recording_id && window.Preview && window.Preview.open) {
            // Choose the moment (v1.170.0): the Preview's window on the finding's recording, Make it a note here in its foot.
            var noteFields = { action: "make_note", finding: finding.id, home: urls.home };
            noteFields[urls.home] = urls.homeId;
            window.Preview.open({ recording: finding.recording_id, seconds: 0, from: make, finding: { claim: finding.claim, mark: finding.mark_words, where: finding.recording, act: urls.act || (urls.comparison + "/act"), fields: noteFields, done: load } });
            return;
          }
          if (finding && (finding.at === null || finding.at === undefined)) {
            // No moment, against an incident or a camera (v1.213.0): the
            // report has no clock, so the moment is asked for in words; the
            // app reads it on the record's clock.
            UI.prompt({ title: "At what moment?", body: urls.home === "incident" ? "The time of day on the incident's clock, as hh:mm:ss." : "The time into the recording, as mm:ss or hh:mm:ss.", value: "", ok: "Make it a note" })
              .then(function (text) { if (text !== null && text.trim()) { act({ action: "make_note", finding: finding.id, at_words: text.trim() }).then(function () { UI.toast("Noted."); }); } });
            return;
          }
          act({ action: "make_note", finding: make.dataset.make }).then(function () { UI.toast("Noted on the recording."); });
          return;
        }
        var note = event.target.closest("[data-note]");
        if (note) {
          var current = (kept.state.findings || []).filter(function (one) { return one.id === note.dataset.note; })[0];
          UI.prompt({ title: "A note on this finding", body: "The office's own words; printed with the comparison.", value: current ? current.note : "", ok: "Save" })
            .then(function (text) { if (text !== null) { act({ action: "note", finding: note.dataset.note, note: text }); } });
          return;
        }
        var dismiss = event.target.closest("[data-dismiss]");
        if (dismiss) { act({ action: "dismiss", finding: dismiss.dataset.dismiss }); return; }
        var undo = event.target.closest("[data-undismiss]");
        if (undo) { act({ action: "undismiss", finding: undo.dataset.undismiss }); }
      });
      box.addEventListener("keydown", function (event) {
        var input = event.target.closest && event.target.closest("[data-look-input]");
        if (!input || event.key !== "Enter") { return; }
        event.preventDefault();
        addWord(input.dataset.lookInput, input.value);
      });
    }
    load();
    return { reload: load, state: function () { return kept.state; }, openWhy: openWhy };
  }

  window.REPORT_PANEL = { drawComparison: drawComparison };
})();

// The AI assistant in the viewer: the Summary, Chat and Moments panels on the
// Bench and Suggest names in the Speakers panel. Everything here reads one state answer
// from the app and sends one request per thing a person does; the calls
// themselves run on llm-worker and this page polls every two seconds while
// anything is in progress, then stops. Nothing is streamed: an answer arrives
// whole. A time in an answer that the app matched to a segment is a Citation,
// a link that seeks the player; an unmatched time stays as text.

(function () {
  "use strict";

  if (!window.VIEWER || !window.VIEWER.assistant) { return; }
  var features = window.VIEWER.assistant;
  var recording = window.VIEWER.recording;
  var EVERY = 2000;

  var summaryList = document.getElementById("summary-list");
  var suggestLine = document.getElementById("suggest-line");
  var suggestionList = document.getElementById("suggestions");

  var state = null;
  var timer = null;

  function cookie(name) {
    var found = document.cookie.match("(^|;)\\s*" + name + "\\s*=\\s*([^;]+)");
    return found ? found.pop() : "";
  }

  function post(url, body) {
    return fetch(url, {
      method: "POST",
      headers: { "X-CSRFToken": cookie("csrftoken"), "Content-Type": "application/json" },
      body: JSON.stringify(body || {})
    }).then(function (answer) {
      // Word of the change, for a window and the page to keep in step.
      document.dispatchEvent(new CustomEvent("transcribe-posted"));
      return answer.json().then(function (said) { return { ok: answer.ok, said: said }; });
    });
  }

  // Something changed in another window of this recording: read the state again.
  document.addEventListener("changed-elsewhere", function () { refresh(); });

  function escape(text) {
    return String(text === undefined || text === null ? "" : text)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;").replace(/'/g, "&#39;");
  }

  // The described Moment at a cited second, if any: a citation of a camera
  // line is drawn with the camera glyph and the description as its title, so
  // a reader sees at once that the fact came from the picture.
  function cameraAt(seconds) {
    if (!state || !state.moments) { return null; }
    var whole = Math.floor(seconds);
    for (var i = 0; i < state.moments.length; i += 1) {
      var one = state.moments[i];
      if (one.state === "done" && one.text && Math.floor(one.at) === whole) { return one; }
    }
    return null;
  }

  function quoted(text) {
    return escape(text).replace(/'/g, "&#39;");
  }

  // A time the app could not match to a line (v1.267.0): not a Citation, but
  // still pressable. Its seconds are the time as written, or null when that
  // is past the end of the recording, where there is nothing to play.
  var LOOSE_TITLE = "Not matched to a line of the transcript. Plays from this time.";
  function looseSeconds(whole) {
    var parts = whole.slice(1, -1).split(":");
    var seconds = parseInt(parts[0], 10) * 3600 + parseInt(parts[1], 10) * 60 + parseInt(parts[2], 10);
    var lines = window.VIEWER.segments() || [];
    var end = Math.max(window.VIEWER.length() || 0, lines.length ? lines[lines.length - 1].end : 0);
    return seconds <= end ? seconds : null;
  }

  // Text with its Citations as links. The times the app matched are the
  // Citations; a time it could not match is a dashed link that plays from
  // the time as written. The pattern is the chapter's [hh:mm:ss].
  function withCitations(text, citations) {
    return escape(text).replace(/\[(\d{1,2}):(\d{2}):(\d{2})\]/g, function (whole) {
      if (citations && Object.prototype.hasOwnProperty.call(citations, whole)) {
        var seen = cameraAt(citations[whole]);
        if (seen) {
          return "<a href='#' class='cite camera' data-seconds='" + citations[whole] + "' title='Camera: " + quoted(seen.text) + "'>" +
            window.VIEWER.icon("camera") + whole + "</a>" + allCameras(citations[whole]);
        }
        return "<a href='#' class='cite' data-seconds='" + citations[whole] + "'>" + whole + "</a>" + allCameras(citations[whole]);
      }
      var loose = looseSeconds(whole);
      if (loose === null) { return whole; }
      return "<a href='#' class='cite loose' data-seconds='" + loose + "' title='" + LOOSE_TITLE + "'>" + whole + "</a>";
    });
  }

  // All cameras (Phase 6 chapter 1): the incident page at the cited moment,
  // beside a citation on a placed camera of an incident.
  function allCameras(seconds) {
    if (!state || !state.all_cameras) { return ""; }
    var at = state.all_cameras.starts_at + seconds;
    return " <a href='" + escape(state.all_cameras.url) + "?t=" + at.toFixed(2) + "' class='cite all' title='Every camera of the incident at this moment'>all cameras</a>";
  }

  document.addEventListener("click", function (event) {
    var cite = event.target.closest(".cite");
    if (!cite || cite.classList.contains("play") || cite.classList.contains("all")) { return; }
    event.preventDefault();
    window.VIEWER.seek(parseFloat(cite.dataset.seconds));
    window.VIEWER.play();
    if (window.VIEWER.showSegment) { window.VIEWER.showSegment(parseFloat(cite.dataset.seconds)); }
  });

  function paragraphs(text, citations) {
    return text.split(/\n+/).filter(function (line) { return line.trim(); }).map(function (line) {
      return "<p>" + withCitations(line, citations) + "</p>";
    }).join("");
  }

  function unavailable(button) {
    if (!state) { return; }
    button.disabled = !state.reachable;
    button.title = state.reachable ? "" : state.unavailable_line;
  }

  // A time as the Chat shows one: the clock alone today, the day before it
  // otherwise, in the browser's own zone (the same as chat-ui.js).
  function when(iso) {
    if (!iso) { return ""; }
    var date = new Date(iso);
    if (isNaN(date.getTime())) { return ""; }
    var today = new Date();
    var sameDay = date.toDateString() === today.toDateString();
    var time = date.toTimeString().slice(0, 5);
    if (sameDay) { return time; }
    return date.getDate() + " " + date.toLocaleString(undefined, { month: "short" }) + " " + time;
  }

  // Summaries -------------------------------------------------------------------

  var newSummary = document.getElementById("new-summary");
  var summaryDialog = document.getElementById("summary-dialog");

  // A video with the picture record on: the assistant's answers draw on the
  // camera when the office hands them the descriptions.
  var momentsOn = !!(features.moments && window.VIEWER.isVideo);

  // Whether the assistant's answers on this page draw on the camera: a video
  // with Moments on, and the office handing them to answers.
  function answersUseMoments() {
    return !!(momentsOn && state && state.cue_runs && state.cue_runs.answers_use_moments);
  }

  function describedCount() {
    return answersUseMoments() ? (state.cue_runs.described || 0) : 0;
  }

  function plural(n, word) {
    return n + " " + word + (n === 1 ? "" : "s");
  }

  function drawSummaries() {
    if (!summaryList || !state) { return; }
    if (newSummary) {
      unavailable(newSummary);
      newSummary.textContent = answersUseMoments() ? "Summarise this video" : "New summary";
    }
    var templateChoice = document.getElementById("summary-template");
    // The choice of template is built again only when the templates changed
    // (v1.134.0): built on every poll, it took the person's pick with it.
    var templatesKey = JSON.stringify([state.templates, state.default_template, state.type_line]);
    if (templateChoice && templatesKey !== drawnTemplates) {
      drawnTemplates = templatesKey;
      templateChoice.innerHTML = state.templates.map(function (one) {
        return "<option value='" + one.id + "'" +
          (one.id === state.default_template ? " selected" : "") + ">" +
          escape(one.name) + (one.description ? " (" + escape(one.description) + ")" : "") + "</option>";
      }).join("");
      document.getElementById("summary-template-line").hidden = state.templates.length < 2;
      // Why this one: the recording's type chose it.
      var typeLine = document.getElementById("summary-type-line");
      if (typeLine) {
        typeLine.textContent = state.type_line || "";
        typeLine.hidden = !state.type_line;
      }
    }
    // The list is built again only when a summary's id, state, stage or
    // words changed (v1.134.0), not by innerHTML on every poll.
    var summariesKey = JSON.stringify([state.reachable, state.unavailable_line, describedCount(), answersUseMoments(),
      state.summaries.map(function (one) {
        return [one.id, one.state, one.stage, one.when, one.written_from, one.moments_used, one.cut_short,
          one.earlier, one.notice, one.text ? one.text.length : 0, one.expectation];
      })]);
    if (summariesKey === drawnSummaries) { return; }
    drawnSummaries = summariesKey;
    if (!state.summaries.length) {
      summaryList.innerHTML = answersUseMoments()
        ? "<p class='muted small'>No summaries yet. Summarise this video looks at the picture at intervals, then writes from the words and the moments together.</p>"
        : "<p class='muted small'>No summaries yet. New summary reads the whole transcript and writes one.</p>";
      return;
    }
    summaryList.innerHTML = state.summaries.map(function (one) {
      // What the summary was written from, as a pill that reads at a
      // glance (v1.54.2): the transcript and the vision, the transcript with
      // the vision there now for a Regenerate, or the transcript alone.
      var from = one.written_from === "both" ? "<span class='pill ok small'>Written from the transcript and the vision</span>" :
        (one.written_from === "transcript_vision" ? "<span class='pill warn small'>Written from the transcript; Regenerate to include the vision</span>" :
          (one.state === "done" && one.written_from === "transcript" ? "<span class='pill small'>Written from the transcript</span>" : ""));
      var head = "<div class='row'><b class='grow'>" + escape(one.template) + "</b>" + from +
        "<span class='muted small'>" + escape(one.length) +
        (one.focus ? " · focus: " + escape(one.focus) : "") +
        (!from && one.moments_used ? " · " + plural(one.moments_used, "moment") : "") +
        " · " + escape(one.when) + "</span></div>";
      var body;
      if (one.state === "queued" || one.state === "running") {
        var told = describedCount();
        if (one.stage === "preparing") {
          body = "<p class='muted'>" + (preparingLine() || "Preparing the recording...") + "</p>";
        } else if (one.stage && one.stage.indexOf("continuing") === 0) {
          // "continuing 2 of 3": a long summary that reached its size and
          // is carrying on from where it stopped (v1.294.0).
          body = "<p class='muted'>Writing a long summary (part " + escape(one.stage.replace("continuing ", "")) + ")...</p>";
        } else if (one.stage && one.stage.indexOf("condensing") === 0) {
          // "condensing 2 of 5": the digest's parts being made (chapter 6).
          body = "<p class='muted'>Condensing the recording (" + escape(one.stage.replace("condensing ", "")) + ")...</p>";
        } else if (one.expectation && one.expectation.words && window.Expectation) {
          // The time expectation (v1.95.0), on the reading and writing steps;
          // the preparing and condensing lines keep the vision's own pace.
          body = window.Expectation.html({
            step: told ? "Reading the transcript and " + plural(told, "moment") : "Reading the transcript",
            state: one.state,
            expectation: one.expectation
          });
        } else if (told) {
          body = "<p class='muted'>Reading the transcript and " + plural(told, "moment") + "...</p>";
        } else {
          body = "<p class='muted'>Reading the transcript...</p>";
        }
      } else if (one.state === "failed") {
        body = "<p class='problem'>" + escape(one.said) + "</p>";
      } else if (one.state === "tonight") {
        // Summaries tonight (Phase 9 chapter 5): waiting for the window.
        body = "<p class='muted'>" + escape(one.due || "Written tonight.") + "</p>";
      } else {
        body = (one.notice ? "<p class='notice small'>" + escape(one.notice) + "</p>" : "") +
          (one.earlier ? "<p class='muted small'>" + escape(one.earlier) + "</p>" : "") +
          "<div class='answer'>" + paragraphs(one.text, one.citations) + "</div>" +
          // Cut short (v1.294.0): said where the text stops, with the way
          // out beside it while there is a longer length to write it at.
          (one.cut_short ? "<p class='notice warn small cut-short'>" + escape(one.cut_line || "The answer was cut short.") +
            (one.longer ? " <button type='button' class='small write-longer' data-summary='" + one.id + "' data-longer='" + escape(one.longer) + "'>Write it again, longer</button>" : "") +
            "</p>" : "");
      }
      var tools = "<div class='row' style='margin-top:6px'>" +
        (one.state === "done" ? "<a class='btn small' href='/summary/" + one.id + "/export'>Export to Word</a>" : "") +
        "<button type='button' class='small regenerate' data-summary='" + one.id + "'>Regenerate</button>" +
        "<span class='grow'></span>" +
        "<button type='button' class='small ghost danger delete-summary' data-summary='" + one.id + "'>Delete</button></div>";
      return "<div class='card summary'>" + head + body + tools + "</div>";
    }).join("");
    Array.prototype.forEach.call(summaryList.querySelectorAll(".regenerate, .write-longer"), unavailable);
    lightAskedParagraph();
  }

  // A search hit opens a summary at a paragraph (Phase 7 chapter 3): the
  // page's ?summary=&para= light that block once, the first time it is drawn.
  var litOnce = false;
  var drawnTemplates = "";
  var drawnSummaries = "";
  function lightAskedParagraph() {
    if (litOnce) { return; }
    var asked = new URLSearchParams(window.location.search);
    var which = asked.get("summary");
    var index = parseInt(asked.get("para"), 10);
    if (!which || isNaN(index)) { return; }
    var card = summaryList.querySelector("[data-summary='" + which + "']");
    var answer = card ? card.closest(".summary") : null;
    var block = answer ? answer.querySelectorAll(".answer p")[index] : null;
    if (!block) { return; }
    litOnce = true;
    block.classList.add("lit");
    block.scrollIntoView({ block: "center" });
    window.setTimeout(function () { block.classList.remove("lit"); }, 3000);
  }

  if (newSummary && summaryDialog) {
    newSummary.addEventListener("click", function () {
      summaryDialog.hidden = !summaryDialog.hidden;
      if (!summaryDialog.hidden) { document.getElementById("summary-focus").focus(); }
    });
    document.getElementById("summary-cancel").addEventListener("click", function () {
      summaryDialog.hidden = true;
    });
    document.getElementById("summary-write").addEventListener("click", function () {
      var templateChoice = document.getElementById("summary-template");
      post("/recording/" + recording + "/summaries", {
        template: templateChoice ? templateChoice.value : "",
        focus: document.getElementById("summary-focus").value,
        length: document.getElementById("summary-length").value
      }).then(function (answer) {
        if (answer && answer.ok === false) {
          UI.toast((answer.said && (answer.said.error || answer.said.why)) || "The summary was not started.", { problem: true, icon: "warning" });
          return;
        }
        summaryDialog.hidden = true;
        document.getElementById("summary-focus").value = "";
        refresh();
      }).catch(function () { UI.toast("The app did not answer. Try again.", { problem: true, icon: "warning" }); });
    });
  }

  if (summaryList) {
    summaryList.addEventListener("click", function (event) {
      var again = event.target.closest(".regenerate");
      if (again) {
        UI.confirm({ title: "Write this summary again?", body: "The summary here is replaced by a new one with the same choices.", ok: "Write it again" })
          .then(function (yes) { if (yes) { post("/summary/" + again.dataset.summary + "/regenerate").then(refresh); } });
        return;
      }
      var longer = event.target.closest(".write-longer");
      if (longer) {
        var word = longer.dataset.longer.charAt(0).toUpperCase() + longer.dataset.longer.slice(1);
        UI.confirm({ title: "Write this summary again, longer?", body: "The summary here is replaced by a " + word + " one, which is given more room.", ok: "Write it again, longer" })
          .then(function (yes) { if (yes) { post("/summary/" + longer.dataset.summary + "/regenerate", { longer: true }).then(refresh); } });
        return;
      }
      var gone = event.target.closest(".delete-summary");
      if (gone) {
        UI.confirm({ title: "Delete this summary?", body: "Export it first to keep a copy.", ok: "Delete summary", danger: true })
          .then(function (yes) { if (yes) { post("/summary/" + gone.dataset.summary + "/delete").then(refresh); } });
      }
    });
  }

  // Chat --------------------------------------------------------------------------
  // The shared component draws it; this page owns the state and the polling.

  var chat = null;
  var chatRoot = document.getElementById("chat-root");
  if (chatRoot && window.ChatUI) {
    chat = window.ChatUI.mount(chatRoot, {
      citationPattern: /\[(\d{1,2}):(\d{2}):(\d{2})\]/g,
      citation: function (whole, citations) {
        if (!Object.prototype.hasOwnProperty.call(citations, whole)) {
          var loose = looseSeconds(whole);
          return loose === null ? null : { clock: whole.slice(1, -1), seconds: loose, line: LOOSE_TITLE, loose: true };
        }
        var seconds = citations[whole];
        var seen = cameraAt(seconds);
        if (seen) {
          return { clock: whole.slice(1, -1), seconds: seconds, line: "Camera: " + seen.text, camera: true };
        }
        var line = "";
        (window.VIEWER.segments() || []).some(function (segment) {
          if (Math.floor(segment.start) === Math.floor(seconds)) {
            line = (segment.speaker ? segment.speaker + ": " : "") + segment.text;
            return true;
          }
          return false;
        });
        return { clock: whole.slice(1, -1), seconds: seconds, line: line };
      },
      onCite: function (seconds) {
        window.VIEWER.seek(seconds);
        window.VIEWER.play();
        if (window.VIEWER.showSegment) { window.VIEWER.showSegment(seconds); }
      },
      grounding: function (s) {
        if (s && s.digest && s.digest.parts && s.described) {
          return "Answers come from this transcript and its record of " + plural(s.described, "description") +
            ", made " + s.digest.made + (s.digest.current ? "" : " (the transcript or the moments have changed since)") +
            ", not from any other recording. What the camera showed is a model's description.";
        }
        if (s && s.described) {
          return "Answers come from this transcript and its " + plural(s.described, "described moment") +
            ", not from any other recording. What the camera showed is a model's description.";
        }
        return "Answers come from this transcript only, not from any other recording.";
      },
      readingLine: function (s) {
        var preparing = preparingLine();
        if (preparing) { return preparing; }
        return s && s.described ? "Reading the transcript and " + plural(s.described, "moment") + "..." : "Reading the transcript...";
      },
      expectation: "usually 5 to 20 seconds",
      placeholder: "Ask anything about this recording",
      crossLink: window.VIEWER.caseChatUrl
        ? { text: "Ask about the whole case instead.", href: window.VIEWER.caseChatUrl }
        : null,
      exportHref: function (chatId) { return "/chat/" + chatId + "/export"; },
      newChat: function () {
        return post("/recording/" + recording + "/chats").then(function (answer) {
          return answer.ok ? answer.said.id : null;
        });
      },
      ask: function (chatId, question) { return post("/chat/" + chatId + "/ask", { question: question }); },
      remove: function (chatId) { return post("/chat/" + chatId + "/delete"); },
      refresh: function () { return refresh(); }
    });
  }

  function drawChat() {
    if (!chat || !state) { return; }
    chat.update({
      reachable: state.reachable,
      unavailable_line: state.unavailable_line,
      chats: state.chats || [],
      starters: state.starters || [],
      busy: state.busy,
      described: describedCount()
    });
  }

  // Opening the Chat panel puts the cursor in the box.
  document.addEventListener("click", function (event) {
    var tab = event.target.closest(".sheet-tab[data-panel='chat']");
    if (tab && chat) { window.setTimeout(chat.focus, 50); }
  });

  // Speaker suggestions -------------------------------------------------------------

  // A speaker's colour, from their chip in the cast, for the card's edge and names.
  function speakerColour(name) {
    var chips = document.querySelectorAll(".speakerchip");
    for (var i = 0; i < chips.length; i += 1) {
      if (chips[i].dataset.name === name) { return chips[i].style.getPropertyValue("--speaker"); }
    }
    return "";
  }

  function plural(n, word) { return n + " " + word + (n === 1 ? "" : "s"); }

  // One name's card (v1.114.0): the speaker and the name; how sure, in plain
  // words; why, from the direction the app read (v1.105.0); the line with
  // who said it; Hear it, which plays from just before the line; and the
  // case's own knowledge of the name.
  function suggestionCard(one) {
    var isRole = one.kind === "role";
    var sure = one.confidence === "high" ? "Sure" : "Fairly sure";
    var sureTitle = one.confidence === "high" ? "The assistant rates this high" : "The assistant rates this medium: who was spoken to is a judgement";
    var why = one.basis === "introduces" ? "Named themselves." : (one.basis === "addressed" ? "Named by another." : (isRole ? "From what they do." : "From the words."));
    var saidBy = one.said_by && one.said_by !== one.speaker
      ? "<span class='speaker' style='--speaker: " + escape(speakerColour(one.said_by)) + "'>" + escape(one.said_by) + "</span> to them: "
      : "";
    var known = one.known_in > 0 ? " In this case already, in " + plural(one.known_in, "recording") + "." : "";
    return "<li class='suggestion-card' style='--speaker: " + escape(speakerColour(one.speaker)) + "'>" +
      "<div class='who'><span class='speaker'>" + escape(one.speaker) + "</span> " + window.VIEWER.icon("forward") +
        " <b>" + escape(one.name) + "</b>" + (one.role ? " <span class='pill role'>" + escape(one.role) + "</span>" : "") +
        (isRole ? " <span class='muted'>a role, no name said</span>" : "") +
        "<span class='pill " + (one.confidence === "high" ? "ok" : "warn") + " sure' title='" + sureTitle + "'>" + sure + "</span></div>" +
      "<p class='why'>" + why + " " + saidBy + "<q>" + escape(one.quote) + "</q> at " + escape(one.clock) + "." + escape(known) + "</p>" +
      "<div class='acts'>" +
        "<button type='button' class='ghost small hear' data-seconds='" + one.start + "' title='Play from a few seconds before this line'>" + window.VIEWER.icon("play") + " Hear it</button>" +
        "<button type='button' class='small accept' data-suggestion='" + one.id + "'>Accept</button>" +
        "<button type='button' class='small ghost reject' data-suggestion='" + one.id + "'>Reject</button>" +
      "</div></li>";
  }

  function drawSuggestions() {
    if (!suggestLine || !state) { return; }
    var show = features.suggestions && state.unnamed && state.unnamed.length >= 2;
    suggestLine.hidden = !show;
    var button = document.getElementById("suggest-names");
    var said = document.getElementById("suggest-said");
    var run = state.suggestion_run;
    if (button) {
      unavailable(button);
      if (run && (run.state === "queued" || run.state === "running")) {
        button.disabled = true;
        said.textContent = "Reading the transcript...";
      } else if (run && run.state === "failed") {
        said.textContent = run.said;
      } else if (run && run.state === "done" && !state.pending.length) {
        said.textContent = "Nothing in the transcript shows who these speakers are.";
      } else {
        said.textContent = "";
      }
    }

    // The pending suggestions (v1.114.0): a count in place of the question,
    // then one card a name with everything a reader weighs before Accept:
    // how sure, why (named themselves, named by another, from what they
    // do), the line it rests on and who said it, Hear it, and whether the
    // case has met the name. The dashed pill on the speaker's first segment
    // stays as it was.
    Array.prototype.forEach.call(document.querySelectorAll(".pill.suggested"), function (pill) {
      pill.remove();
    });
    var pending = state.pending || [];
    var ask = document.getElementById("suggest-ask");
    var count = document.getElementById("suggest-count");
    var countWords = document.getElementById("suggest-count-words");
    if (ask) {
      ask.hidden = pending.length > 0;
      // The best-practice line (v1.127.1), in place of the question while it
      // applies; Suggest names stays live either way.
      var check = state.speaker_check || {};
      var waiting = (check.pending || []).length;
      var checkRun = check.run;
      if (waiting) { ask.textContent = "For the best names, settle the " + waiting + " speaker correction" + (waiting === 1 ? "" : "s") + " on the Speakers page first. This works either way."; }
      else if (check.offered && (!checkRun || checkRun.state !== "done")) { ask.textContent = "For the best names, check the speakers first on the Speakers page. This works either way."; }
      else { ask.textContent = "Want name suggestions from what people say?"; }
    }
    if (count) {
      count.hidden = !pending.length;
      count.textContent = pending.length + (pending.length === 1 ? " name suggested" : " names suggested");
    }
    if (countWords) { countWords.hidden = !pending.length; }
    if (!suggestionList) { return; }
    suggestionList.innerHTML = pending.map(suggestionCard).join("");
    state.pending.forEach(function (one) {
      var rows = document.querySelectorAll("#transcript .seg");
      for (var i = 0; i < rows.length; i += 1) {
        var name = rows[i].querySelector(".name");
        var tags = rows[i].querySelector(".tags");
        if (name && tags && name.textContent.trim() === one.speaker) {
          var pill = document.createElement("span");
          pill.className = "pill side suggested";
          pill.textContent = "Suggested: " + one.name + (one.role ? " (" + one.role + ")" : "");
          pill.title = one.quote + " at " + one.clock;
          tags.appendChild(pill);
          break;
        }
      }
    });
  }

  if (suggestLine) {
    document.getElementById("suggest-names").addEventListener("click", function () {
      post("/recording/" + recording + "/suggest").then(refresh);
    });
    suggestionList.addEventListener("click", function (event) {
      // Hear it (v1.114.0): from three seconds before the line, so the words
      // that name the speaker are heard in their run.
      var hear = event.target.closest(".hear");
      if (hear) {
        var at = parseFloat(hear.dataset.seconds);
        window.VIEWER.seek(Math.max(0, at - 3));
        window.VIEWER.play();
        if (window.VIEWER.showSegment) { window.VIEWER.showSegment(at); }
        return;
      }
      var accept = event.target.closest(".accept");
      var reject = event.target.closest(".reject");
      var button = accept || reject;
      if (!button) { return; }
      button.disabled = true;
      post("/suggestion/" + button.dataset.suggestion + "/" + (accept ? "accept" : "reject"))
        .then(function (answer) {
          if (answer && answer.ok === false) { button.disabled = false; return; }
          // Accept renamed every segment of that speaker: the rows, the
          // chips and the colours all change, so the page is loaded again.
          if (accept) { window.location.reload(); } else { refresh(); }
        })
        .catch(function () { button.disabled = false; UI.toast("The app did not answer. Try again.", { problem: true, icon: "warning" }); });
    });
  }

  // The preparation (chapter 7) -----------------------------------------------------
  // A video is prepared by itself as its transcript lands, on first use, or
  // from the case page; nobody presses anything here. What this page says:
  // the summary dialog's line, and the cards' "Preparing the recording".

  // "15 seconds", "a minute", "2 minutes": a span's ceiling in words.
  function spanWord(seconds) {
    var n = Number(seconds);
    if (!n || n <= 0) { return "a stretch"; }
    if (n % 60 === 0) { return n === 60 ? "a minute" : (n / 60) + " minutes"; }
    return n + " seconds";
  }

  // "about 18 minutes", "about 2 h 10 min", "under a minute".
  function aboutWord(seconds) {
    if (!seconds || seconds < 60) { return "under a minute"; }
    var minutes = Math.round(seconds / 60);
    if (minutes < 60) { return "about " + plural(minutes, "minute"); }
    var hours = Math.floor(minutes / 60);
    var rest = minutes % 60;
    return "about " + hours + " h" + (rest ? " " + (rest < 10 ? "0" : "") + rest + " min" : "");
  }

  // The preparation's own words for a card while it runs.
  function preparingLine() {
    var prepare = state && state.cue_runs && state.cue_runs.prepare;
    if (!prepare || (prepare.state !== "running" && prepare.state !== "queued")) { return ""; }
    return "Preparing the recording" + (prepare.total ? " (" + prepare.done + " of " + prepare.total + ")" : "") +
      ", " + aboutWord(prepare.seconds_left) + "...";
  }
  window.VIEWER.preparingLine = preparingLine;

  function drawPrepareNote() {
    var note = document.getElementById("summary-prepare-note");
    if (!note || !state || !state.cue_runs) { return; }
    var runs = state.cue_runs;
    var prepare = runs.prepare;
    var intervals = runs.intervals || { every: 0, count: 0 };
    if (!runs.answers_use_moments || !prepare) {
      note.hidden = true;
      return;
    }
    note.hidden = false;
    note.classList.toggle("plain", !!(prepare.scheduled && prepare.state !== "done"));
    if (prepare.scheduled && prepare.state !== "done") {
      // Under a schedule (Phase 4 chapter 5) the summary never starts the
      // vision work: it is written from the transcript, and the form says so
      // plainly, with when the vision comes (v1.54.2).
      var when = prepare.state === "tonight"
        ? "This video is not yet enriched with vision; it is enriched tonight, " + prepare.window + "."
        : (prepare.state === "running" || prepare.state === "queued")
          ? "This video is being enriched with vision now, " + aboutWord(prepare.seconds_left) + "."
          : "This video is not yet enriched with vision.";
      note.textContent = when + " The summary is written from the transcript, and Regenerate takes the vision in once it is there.";
    } else if (prepare.state === "done") {
      note.textContent = "Written from the words and the camera's descriptions together" +
        (runs.stamp ? "; the camera's clock is known" : "") + ".";
    } else if (prepare.state === "running" || prepare.state === "queued") {
      note.textContent = "The recording is being prepared first: " + preparingLine().replace(/\.\.\.$/, ".");
    } else if (prepare.state === "failed") {
      note.textContent = "The picture could not be described (" + prepare.line.replace(/^Not prepared: /, "") + "); the summary is written from the words alone.";
    } else {
      note.textContent = "The recording is prepared first: " + (intervals.estimated ? "up to " : "") +
        plural(intervals.count, "description") + " where the picture changes, none longer than " + spanWord(intervals.every) +
        ", then the digest the summary is written from, " + aboutWord(prepare.seconds_left) + ".";
    }
  }

  // Polling -------------------------------------------------------------------------

  // The Speaker check's pill on the strip (Phase 5 chapter 3): how many
  // corrections wait on the Speakers page. A press goes there.
  function drawCorrectionsPill() {
    var pill = document.getElementById("corrections-pill");
    if (!pill || !state) { return; }
    var check = state.speaker_check || {};
    var run = check.run;
    var busy = run && (run.state === "queued" || run.state === "running");
    // While the run reads (v1.140.0, the chosen drawing): the pill says so
    // and is not a button.
    if (busy) { pill.hidden = false; pill.disabled = true; pill.textContent = "checking the speakers..."; return; }
    pill.disabled = false;
    var count = (check.pending || []).length;
    var handovers = check.handovers || [];
    // Sounds like (v1.144.0): the voices waiting to be decided on the page.
    var sounds = ((check.voice_matches || {}).matches || []).length;
    pill.hidden = !count && !handovers.length && !sounds;
    var text = count ? count + (count === 1 ? " change proposed" : " changes proposed") : "";
    // Voices first (v1.145.0): the pill says the stage's count instead.
    if (check.stage === 1 && check.cast) {
      var left = Math.max(0, (check.cast.total || 0) - (check.cast.named || 0));
      text = left ? left + (left === 1 ? " voice to name" : " voices to name") : "";
      pill.hidden = !text && !sounds && !handovers.length;
    } else if (check.stage === 2 && check.doubt) {
      var inDoubt = (check.doubt.near || 0) + (check.doubt.unsure || 0) + (check.doubt.mixed || 0);
      text = inDoubt ? inDoubt + (inDoubt === 1 ? " line in doubt" : " lines in doubt") : "";
      pill.hidden = !text && !sounds && !handovers.length;
    }
    if (handovers.length) { text += (text ? " \u00b7 " : "") + "another voice under " + handovers[0].speaker; }
    if (sounds) { text += (text ? " \u00b7 " : "") + sounds + (sounds === 1 ? " voice sounds like someone" : " voices sound like someone"); }
    // The re-read after a name (v1.144.1): the fact carried to the recording page.
    var reread = check.run && check.run.voice_notes && check.run.voice_notes.reread;
    if (reread && reread["for"] && text) { text += " \u00b7 re-read for " + reread["for"]; }
    pill.textContent = text;
  }
  var correctionsPill = document.getElementById("corrections-pill");
  if (correctionsPill) {
    correctionsPill.addEventListener("click", function () {
      var manage = document.getElementById("manage-speakers");
      if (manage) { manage.click(); }
    });
  }

  function draw() {
    drawSummaries();
    drawChat();
    drawSuggestions();
    drawPrepareNote();
    drawCorrectionsPill();
  }

  function refresh() {
    // Not while the tab is hidden (v1.134.0): the ask waits for it to come back.
    return window.UI.whenVisible().then(function () { return fetch("/recording/" + recording + "/assistant"); })
      .then(function (answer) { return answer.json(); })
      .then(function (body) {
        state = body;
        busySince = 0;
        draw();
        askLater();
      })
      .catch(function () {
        window.clearTimeout(timer);
        timer = window.setTimeout(refresh, EVERY * 3);
      });
  }

  // While something is at work the page asks only whether it still is
  // (v1.134.0): `?what=busy` is a small answer every two seconds, where the
  // whole state carried every summary's text and every answer each time.
  // The whole state comes back when busy turns false or the work's stage
  // changes, and every 30 s meanwhile in case something landed without
  // ending the work; a question just asked is followed by the whole state,
  // which is what shows its turn. An app that does not know the question
  // answers with the whole state, which is taken as before.
  var busySince = 0;
  function askLater() {
    window.clearTimeout(timer);
    if (!state) { return; }
    var pending = chat && chat.pendingCount();
    if (!state.busy && !pending) { return; }
    timer = window.setTimeout(pending ? refresh : askIfBusy, EVERY);
  }
  function askIfBusy() {
    if (!busySince) { busySince = Date.now(); }
    else if (Date.now() - busySince >= 30000) { refresh(); return; }
    window.UI.whenVisible().then(function () { return fetch("/recording/" + recording + "/assistant?what=busy"); })
      .then(function (answer) { return answer.ok ? answer.json() : null; })
      .then(function (said) {
        if (said && said.summaries) { state = said; busySince = 0; draw(); askLater(); return; }
        if (!said || typeof said.busy !== "boolean" || !said.busy || said.stage !== state.stage) { refresh(); return; }
        window.clearTimeout(timer);
        timer = window.setTimeout(askIfBusy, EVERY);
      })
      .catch(function () { window.clearTimeout(timer); timer = window.setTimeout(askIfBusy, EVERY * 3); });
  }

  // The transcript rows are drawn by viewer.js once the segments arrive; the
  // suggestion pills go on after that, and again whenever the rows are redrawn.
  document.addEventListener("transcript-drawn", function () { drawSuggestions(); });

  refresh();
})();

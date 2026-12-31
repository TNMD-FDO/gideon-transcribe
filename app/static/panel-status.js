// The Status page: everything read again every five seconds while someone
// is looking, like every other page in the app, and more slowly as the page
// is left alone (v1.134.0).

(function () {
  "use strict";

  // A timestamp in the page's own style, "3 Sep 19:49" (v1.75.1).
  var MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  function whenWords(iso) {
    var d = new Date(iso);
    if (isNaN(d.getTime())) { return String(iso || ""); }
    var two = function (n) { return (n < 10 ? "0" : "") + n; };
    return d.getDate() + " " + MONTHS[d.getMonth()] + " " + two(d.getHours()) + ":" + two(d.getMinutes());
  }

  var EVERY = 5000;

  function escape(text) {
    return String(text === undefined || text === null ? "" : text)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;").replace(/'/g, "&#39;");
  }

  function facts(into, rows) {
    var list = document.getElementById(into);
    list.innerHTML = rows.map(function (row) {
      return "<dt>" + escape(row[0]) + "</dt><dd>" + escape(row[1]) + "</dd>";
    }).join("");
  }

  // Rows whose values carry a mark (v1.274.0): the name is escaped here, and
  // each value is HTML its writer has already escaped.
  function marked(into, rows) {
    document.getElementById(into).innerHTML = rows.map(function (row) {
      return "<dt>" + escape(row[0]) + "</dt><dd>" + row[1] + "</dd>";
    }).join("");
  }
  function mark(tone, word) { return "<span class='pill " + tone + "'>" + escape(word) + "</span>"; }
  function aside(text) { return " <span class='muted small'>" + escape(text) + "</span>"; }

  // A model in a container of its own (v1.274.0): answering, or what its
  // silence costs and the one command that shows why. Uploads are held for
  // half an hour before they fail (v1.163.1), and the row says so.
  function model(name, answers, cost, container) {
    if (answers) { return mark("ok", "answering") + " <b>" + escape(name) + "</b>"; }
    return mark("danger", "not answering") + " <b>" + escape(name) + "</b>" +
      aside(cost + " To see why, on the server:") + " <code>./transcribe logs " + escape(container) + "</code>";
  }

  // How much is waiting, in the Queue's own word: the line.
  function waiting(line) {
    if (line.length === undefined) { return "not reported"; }
    if (!line.length) { return "nothing"; }
    return line.length + " in the line" +
      (line.audio_minutes === undefined ? "" : ", " + line.audio_minutes +
        (Number(line.audio_minutes) === 1 ? " minute" : " minutes") + " of sound");
  }

  // A line that stood after its card's name and a colon now stands alone,
  // so it starts with a capital (v1.275.0).
  function sentence(text) {
    var said = String(text === undefined || text === null ? "" : text);
    return said.charAt(0).toUpperCase() + said.slice(1);
  }

  function memory(gpu) {
    return (gpu.vram_used_gb === undefined || gpu.vram_used_gb === null) ? "nothing loaded" :
      gpu.vram_used_gb + " GB used, " + gpu.vram_free_gb + " GB free";
  }

  // The top line and the marks (v1.277.0, the drawing
  // phase-1-status-page-one-line-and-marks.html). The server works them out
  // from the same lines the cards are drawn from; this only prints them.
  // The top line is written again only when its words change, so a jump
  // being pressed is never pulled from under the pointer.
  var MARKED = ["service", "fast", "assistant", "directory", "email", "backup", "models"];
  var topDrawn = "";
  function jump(one) {
    return "<a href='#st-" + escape(one.card) + "'>" + escape(one.title) + "</a>";
  }
  function summarise(summary) {
    var html;
    if (!summary.faults.length) {
      html = "<p class='notice ok'>" + mark("ok", summary.heading) + " " + escape(summary.says) + "</p>";
    } else {
      html = "<div class='notice " + (summary.tone === "danger" ? "danger" : "warn") + "'><b>" +
        escape(summary.heading) + "</b><ul class='status-list'>" +
        summary.faults.map(function (one) {
          return "<li>" + jump(one) + ": " + escape(one.says) + (/[.!?]$/.test(one.says) ? "" : ".") + "</li>";
        }).join("") + "</ul></div>";
    }
    if (summary.not_set_up.length) {
      html += "<p class='muted small m0'>Not set up: " + summary.not_set_up.map(jump).join(", ") + ".</p>";
    }
    if (html !== topDrawn) {
      document.getElementById("status-top").innerHTML = html;
      topDrawn = html;
    }
    MARKED.forEach(function (card) {
      // The mark beside the card's name: on, off, not installed, not
      // answering, or needs attention.
      var at = document.getElementById("mark-" + card);
      var one = summary.marks[card];
      if (at && one) {
        at.className = "pill" + (one.tone ? " " + one.tone : "");
        at.textContent = one.word;
        at.hidden = false;
      }
      // A part that is off: what that costs and the one command IT runs on
      // the server to add it, in place of readings there are none of.
      var off = summary.off[card];
      var live = document.getElementById("live-" + card);
      var line = document.getElementById("off-" + card);
      if (live) { live.hidden = !!off; }
      if (!line) { return; }
      if (!off || !off.says) { line.hidden = true; return; }
      line.className = off.tone === "danger" ? "notice danger" : "small";
      line.innerHTML = escape(off.says) +
        (off.command ? " To add it, on the server: <code>" + escape(off.command) + "</code>" : "");
      line.hidden = false;
    });
  }

  function draw(state) {
    if (state.summary) { summarise(state.summary); }

    var services = document.getElementById("services");
    if (!state.services.length) {
      services.innerHTML =
        "<p class='muted small'>No service answered. Something is very wrong, " +
        "or this page could not reach the network.</p>";
    } else {
      services.innerHTML = "<dl class='kv'>" + state.services.map(function (one) {
        var mark = one.state === "healthy"
          ? "<span class='pill ok'>healthy</span>"
          : one.state === "not installed"
            ? "<span class='pill'>not installed</span>"
            : "<span class='pill danger'>" + escape(one.state) + "</span>";
        // The plain name, and the program's own name small beside it where
        // the two differ in more than a word (v1.275.0, the drawing
        // phase-1-panel-plain-words.html). An error is said in plain words;
        // the error itself shows when the pointer rests on it.
        var own = one.name === "app" || one.name === "workers" || !one.title
          ? "" : " <span class='muted small'>" + escape(one.name) + "</span>";
        return "<dt>" + escape(one.title || one.name) + own + "</dt><dd>" + mark +
          " <span class='muted small'" + (one.raw ? " title='" + escape(one.raw) + "'" : "") + ">" +
          escape(one.says) + "</span></dd>";
      }).join("") + "</dl>";
    }

    // The Transcription service card (v1.274.0, the drawing
    // phase-1-status-page-transcription-service.html). Its first three rows
    // are the three of the box on Transcription defaults: who writes an
    // upload, who writes a recording made in the app, who tells the voices
    // apart (ADR 0032). The technical rows fold under More.
    var service = state.service;
    var more = document.getElementById("service-more-fold");
    var lane = state.fast_lane || {};
    var steps = state.steps || {};
    if (!service.up && service.installed === false) {
      // Not installed: the card's own line above says so, with the command.
      if (more) { more.hidden = true; }
    } else if (!service.up) {
      facts("service", [["Reachable", "no: " + (service.says || "")]]);
      if (more) { more.hidden = true; }
    } else {
      var gpu = service.gpu || {};
      var line = service.queue || {};
      var loaded = service.model_loaded || {};
      var running = service.current_job;
      var versions = service.versions || {};
      var speeds = Object.keys(service.speed || {}).map(function (name) {
        var one = service.speed[name];
        var one_decimal = function (x) { return x === undefined || x === null ? "?" : Number(x).toFixed(1); };
        return name + ": " + one_decimal(one.with_diarization) + "x with speakers, " +
          one_decimal(one.without_diarization) + "x without";
      });

      var tokens = service.tokens || [];
      // Whisper writes a recording made in the app: on the Fast lane when
      // there is one, here when there is not. The model is the Panel's
      // "Whisper model for live recordings".
      var whisper = "<b>" + escape("Whisper " + (state.live_model || "")) + "</b>" + aside(
        lane.configured
          ? "on the Fast lane"
          : (loaded.model && loaded.model === state.live_model
            ? "loaded" : "loads at the first recording") + "; here while the Fast lane is off");

      var uploads = state.upload_recogniser ||
        { key: "qwen3-asr", name: "Qwen3-ASR", container: "recogniser" };
      // The model that writes an upload sent with Translate to English and
      // no language chosen, where it is not the one above (v1.320.1): a row
      // of its own.
      var also = state.translate_recogniser;
      marked("service", [
        // The recogniser's container (service 0.8.0): no row said whether it
        // answered until v1.274.0, though it writes every upload.
        // Whichever the Panel's Recogniser for uploads row holds (ADR 0035,
        // v1.320.0): Cohere Transcribe as shipped, Qwen3-ASR set back.
        ["Uploads", service.recognisers
          ? model(uploads.name, service.recognisers[uploads.key],
            "Uploads wait for it, and fail after half an hour.", uploads.container)
          : escape("not reported by this service version")]
      ].concat(also && service.recognisers ? [
        ["Uploads, language not chosen", model(also.name, service.recognisers[also.key],
          "Uploads sent with Translate to English and no language chosen wait for it, and fail after half an hour.",
          also.container)]
      ] : [], [
        ["Recordings made in the app", whisper],
        // The one diarizer the app asks for (ADR 0032; v1.272.0). An older
        // service (before 0.9.0, ADR 0033) also reports pyannote; the page
        // does not say.
        ["Speakers", service.diarizers
          ? model("Nemotron", service.diarizers.nemotron,
            "Uploads that ask for speakers wait for it, and fail after half an hour.", "diarizer")
          : escape("not reported by this service version")],
        ["Waiting", escape(waiting(line))],
        // Whose job it is matters only when more than one program may use
        // the service.
        ["Working on now", escape(running
          ? "one recording, " + (steps[running.stage] || running.stage || "working") +
            (tokens.length > 1 && running.consumer ? " (for " + running.consumer + ")" : "")
          : "nothing")],
        // The service reports gigabytes (v1.93.0); nothing while no model is loaded.
        ["Card memory", escape(memory(gpu))],
        ["Last failure", escape(service.last_failure
          ? service.last_failure.reason_class + " at " + whenWords(service.last_failure.time)
          : "none")]
      ]);
      facts("service-more", [
        ["Version", (versions.service || "not reported") + (versions.api ? ", api " + versions.api : "")],
        ["Running for", service.uptime_seconds
          ? Math.round(service.uptime_seconds / 3600) + " h" : "not reported"],
        ["Graphics card", ((gpu.name || "") + " " + (gpu.uuid || "")).trim() || "not reported"],
        ["Whisper model held", loaded.model
          ? loaded.model + " (" + String(loaded.revision).slice(0, 12) + ")"
          : "none"],
        ["Measured speed", speeds.join("; ") || "not measured yet"],
        ["Allowed to use it", tokens.join(", ") || "not reported"]
      ]);
      if (more) { more.hidden = false; }
    }

    // The Fast lane's rows in the same words as the card beside it (v1.274.0).
    if (!lane.configured) {
      // Off: the card's own line says what that costs, with the one command.
      facts("fast-lane", []);
    } else if (!lane.up) {
      facts("fast-lane", [["Reachable", "no: " + (lane.says || "")]]);
    } else {
      var laneLoaded = lane.model_loaded || {};
      var laneLine = lane.queue || {};
      var laneGpu = lane.gpu || {};
      facts("fast-lane", [
        ["Whisper model", laneLoaded.model ? laneLoaded.model + ", loaded" : "loads at the first recording"],
        ["Waiting", waiting(laneLine)],
        ["Working on now", lane.current_job
          ? "one recording, " + (steps[lane.current_job.stage] || lane.current_job.stage || "working")
          : "nothing"],
        ["Card memory", memory(laneGpu)],
        ["Graphics card", ((laneGpu.name || "") + " " + (laneGpu.uuid || "")).trim() || "not reported"]
      ]);
    }

    var storage = document.getElementById("storage");
    storage.textContent = state.storage.free + " free (the floor is " +
      state.storage.floor + ")";
    storage.className = state.storage.colour === "plain"
      ? ""
      : "notice " + (state.storage.colour === "red" ? "danger" : "warn");

    document.getElementById("workspaces").textContent =
      "Workspaces: " + state.workspaces.open + " open, " +
      state.workspaces.busy + " busy, " + state.workspaces.gigabytes +
      " GB in scratch";

    // Kept while Folder management is off, with the date it went off, so IT
    // can see what is parked and for how long it has been out of reach.
    var cases = document.getElementById("cases");
    if (cases) {
      // The panel chapter's line: live cases, then the ones in their last
      // days, then what waits in the recycle bin and how much disk it holds.
      cases.textContent =
        "Cases: " + state.workspaces.cases + ", " +
        state.workspaces.cases_gigabytes + " GB; " +
        state.workspaces.expiring + " expiring; " +
        state.workspaces.binned + " in the recycle bin, " +
        state.workspaces.binned_gigabytes + " GB" +
        (state.workspaces.cases_off_since
          ? ". Folder management has been off since " +
            state.workspaces.cases_off_since
          : "");
    }

    // Counted in words a person would say (v1.275.0), where a bracketed
    // plural had stood.
    var counted = function (n, one, many) { return (n ? n : "no") + " " + (n === 1 ? one : many); };
    document.getElementById("media").textContent =
      counted(state.media.running, "media job", "media jobs") + " running, " +
      counted(state.media.pieces, "upload part", "upload parts") + " pending";

    // The street map (Phase 12): fetched or placed on the server by ./transcribe basemap; the app never fetches it.
    var maps = document.getElementById("maps");
    if (maps && state.maps) {
      maps.textContent = "Street map: " + state.maps.words +
        (state.maps.on ? "" : ". Maps are off on the Features page, so no Map tab is shown.");
    }

    var directory = document.getElementById("directory");
    if (directory) {
      var told = state.directory;
      // Off: the card's own line says so, and these words are not shown.
      directory.textContent = !told.on
        ? ""
        : (told.reachable
            ? "Reachable. Last check: " + told.last_check
            : "Unreachable: " + told.says);
      directory.className = told.on && !told.reachable ? "notice danger" : "";
    }

    // The AI assistant's line: what llm-worker's last check found. Green with
    // the model, red with "unreachable since", or plain while no engine is
    // configured. Under it, the last Test connection, if one has been run.
    // Names here are the assistant's own: `told` is already the directory
    // line's variable in this function, and `var` is function-scoped.
    var assistant = document.getElementById("assistant");
    if (assistant && state.assistant) {
      var engineTold = state.assistant;
      // A line does not repeat its card's heading (v1.275.0).
      assistant.textContent = sentence(engineTold.says);
      assistant.className = engineTold.state === "unreachable" ? "notice danger"
        : engineTold.state === "reachable" ? "notice" : "muted";
      // Which engine this office uses and the server command that changes
      // it (ADR 0031): sentences as the server wrote them, one a line.
      var story = document.getElementById("engine-story");
      if (story && state.engine) {
        var lines = document.getElementById("engine-lines");
        lines.textContent = "";
        (state.engine.lines || []).forEach(function (said) {
          var line = document.createElement("p");
          line.className = "small";
          line.textContent = said;
          lines.appendChild(line);
        });
        document.getElementById("engine-lead").textContent = state.engine.lead || "";
        document.getElementById("engine-command").textContent = state.engine.command || "";
        document.getElementById("engine-after").textContent = state.engine.after || "";
        story.className = state.engine.tone === "amber" ? "notice warn" : "";
        story.hidden = false;
      }
      // One sitting (Phase 8 chapter 9): the window the engine reports, or
      // the setting while it does not say; the readings refused today.
      var windowLine = document.getElementById("assistant-window");
      if (windowLine) {
        windowLine.textContent = engineTold.window_says ? "Engine window: " + engineTold.window_says + "." +
          (engineTold.refused_words ? " " + engineTold.refused_words : "") : "";
      }
      var testLine = document.getElementById("assistant-test");
      var lastTest = engineTold.test || {};
      if (!lastTest.at) {
        testLine.textContent = "";
      } else if (lastTest.ok) {
        testLine.textContent = "Test connection at " + lastTest.at.slice(11, 16) +
          ": the engine lists " + (lastTest.models || []).join(", ") +
          " and answered “" + (lastTest.answered || "") + "” in " + lastTest.seconds +
          " s." + (lastTest.warning ? " " + lastTest.warning : "");
      } else {
        testLine.textContent = "Test connection at " + lastTest.at.slice(11, 16) +
          " failed: " + (lastTest.says || lastTest.reason || "") +
          (lastTest.models ? " (the engine lists " + lastTest.models.join(", ") + ")" : "");
      }
    }

    // The Backup line: red when off, failed or overdue; amber while the
    // first Snapshot is still to come or a drill is late; plain otherwise.
    var backup = document.getElementById("backup");
    if (backup && state.backup) {
      backup.textContent = sentence(state.backup.says);
      backup.className = state.backup.colour === "red" ? "notice danger"
        : state.backup.colour === "amber" ? "notice warn" : "notice";
      var drillLine = document.getElementById("backup-drill");
      drillLine.textContent = state.backup.drill ? "Restore drill: " + state.backup.drill : "";
    }

    // The Model files card (v1.302.0): the last Model scan in a box as the
    // Backup's is, when it ran and runs next, and what to do when something
    // is wrong. The whole card is hidden where no models are kept.
    var modelsCard = document.getElementById("st-models");
    if (modelsCard && state.model_scan) {
      var scan = state.model_scan;
      modelsCard.hidden = !scan.shown;
      var models = document.getElementById("models");
      models.textContent = scan.headline;
      models.className = scan.colour === "red" ? "notice danger"
        : scan.colour === "amber" ? "notice warn" : "notice";
      document.getElementById("models-when").textContent = scan.when;
      var modelsMore = document.getElementById("models-more");
      modelsMore.textContent = scan.more;
      modelsMore.hidden = !scan.more;
    }

    // The Email line: not configured, or last sent and last failure; red
    // while the most recent try failed.
    var email = document.getElementById("email");
    if (email && state.email) {
      email.textContent = sentence(state.email.says);
      email.className = state.email.colour === "red" ? "notice danger" : "notice";
      // "Users", as every Panel page calls staff (v1.276.0), and the line
      // opens the Users page showing them.
      document.getElementById("email-without").textContent =
        "Users without an email address: " + state.email.without_email;
    }

    facts("versions", [
      ["Release", state.versions.release],
      ["Database migration", state.versions.migration],
      ["Transcription service", state.versions.service]
    ]);
  }

  function ask() {
    return fetch("/panel/status/lines")
      .then(function (answer) { return answer.json(); })
      .then(function (state) { draw(state); });
  }

  // The reading is UI.poll's (v1.134.0): nothing while the tab is hidden,
  // at once when it comes back, slower as the page is left alone, and after
  // an hour it stops and the line under the lead says so until a click.
  var pausedLine = document.getElementById("poll-paused");
  window.UI.poll(ask, EVERY, {
    paused: function (isPaused) { if (pausedLine) { pausedLine.hidden = !isPaused; } }
  });

  function cookie(name) {
    var found = document.cookie.match("(^|;)\\s*" + name + "\\s*=\\s*([^;]+)");
    return found ? found.pop() : "";
  }

  // The integrity check walks the whole chain, so it is a button rather
  // than something the page does again every five seconds.
  var check = document.getElementById("integrity");
  var said = document.getElementById("integrity-said");
  check.addEventListener("click", function () {
    check.disabled = true;
    said.textContent = "Walking the chain...";
    fetch("/panel/audit/check", {
      method: "POST",
      headers: { "X-CSRFToken": cookie("csrftoken") }
    })
      .then(function (answer) { return answer.json(); })
      .then(function (result) {
        // The check is queued and runs on a worker (v1.134.0): the answer
        // says so, and the row it writes lands in the Audit log. An app
        // that still walks the chain here answers with the old summary.
        said.textContent = result.says || (result.message + " (" + result.rows + " rows checked)");
      })
      .catch(function () { said.textContent = "The check could not be run."; })
      .then(function () { check.disabled = false; });
  });

  // Test connection is handed to llm-worker, the one container on the
  // engine's network; the answer lands on the status row and the next poll
  // shows it, so this only starts it and says so.
  var testEngine = document.getElementById("test-engine");
  if (testEngine) {
    testEngine.addEventListener("click", function () {
      testEngine.disabled = true;
      var saying = document.getElementById("assistant-test");
      saying.textContent = "Testing. The answer appears here in a moment.";
      fetch("/panel/assistant/test", {
        method: "POST",
        headers: { "X-CSRFToken": cookie("csrftoken") }
      })
        .catch(function () { saying.textContent = "The test could not be started."; })
        .then(function () { window.setTimeout(function () { testEngine.disabled = false; }, 8000); });
    });
  }
})();

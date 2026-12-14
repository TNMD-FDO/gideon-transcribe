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

  function draw(state) {
    // The Pieces card (v1.83.0): each piece with its state and, when it is
    // off or not installed, the one command IT runs on the server.
    var pieces = document.getElementById("pieces");
    if (pieces && state.pieces) {
      pieces.innerHTML = "<dl class='kv'>" + state.pieces.map(function (one) {
        var tone = one.state === "on" ? "ok" : (one.state === "not answering" ? "danger" : "");
        var mark = "<span class='pill" + (tone ? " " + tone : "") + "'>" + escape(one.state) + "</span>";
        var how = one.state === "on" ? "" : " <code>" + escape(one.command) + "</code>";
        return "<dt>" + escape(one.title) + "</dt><dd>" + mark +
          " <span class='muted small'>" + escape(one.says) + "</span>" + how + "</dd>";
      }).join("") + "</dl>";
    }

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
        return "<dt>" + escape(one.name) + "</dt><dd>" + mark +
          " <span class='muted small'>" + escape(one.says) + "</span></dd>";
      }).join("") + "</dl>";
    }

    var service = state.service;
    if (!service.up && service.installed === false) {
      facts("service", [["Installed", "no: this server has no card yet; ./transcribe add transcription"]]);
    } else if (!service.up) {
      facts("service", [["Reachable", "no: " + (service.says || "")]]);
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

      facts("service", [
        ["Model loaded", loaded.model
          ? loaded.model + " (" + String(loaded.revision).slice(0, 12) + ")"
          : "none"],
        // The one diarizer the app asks for (ADR 0032; v1.272.0, the drawing
        // phase-1-status-page-one-speaker-tool.html). An older service
        // (before 0.9.0, ADR 0033) also reports pyannote; the page does not say.
        ["Diarizer", service.diarizers
          ? "Nemotron, " + (service.diarizers.nemotron ? "up" : "not answering")
          : "not reported by this service version"],
        ["GPU", (gpu.name || "") + " " + (gpu.uuid || "")],
        // The service reports gigabytes (v1.93.0); nothing while no model is loaded.
        ["VRAM", (gpu.vram_used_gb === undefined || gpu.vram_used_gb === null) ? "nothing loaded" :
          gpu.vram_used_gb + " GB used, " + gpu.vram_free_gb + " GB free"],
        ["In line", (line.length === undefined ? "?" : line.length) + " job(s), " +
          (line.audio_minutes === undefined ? "?" : line.audio_minutes) +
          " audio minutes"],
        ["Running now", running
          ? (running.consumer || "another consumer") + ", " + running.stage
          : "nothing"],
        ["Measured speed", speeds.join("; ") || "not measured yet"],
        ["Version", (versions.service || "") + ", api " + (versions.api || "")],
        ["Uptime", service.uptime_seconds
          ? Math.round(service.uptime_seconds / 3600) + " h" : ""],
        ["Last failure", service.last_failure
          ? service.last_failure.reason_class + " at " + whenWords(service.last_failure.time)
          : "none"],
        ["Consumers", (service.tokens || []).join(", ")]
      ]);
    }

    var lane = state.fast_lane || {};
    if (!lane.configured) {
      facts("fast-lane", [["Fast lane", "off (turn it on with ./transcribe fast-lane on)"]]);
    } else if (!lane.up) {
      facts("fast-lane", [["Reachable", "no: " + (lane.says || "")]]);
    } else {
      var laneLoaded = lane.model_loaded || {};
      var laneLine = lane.queue || {};
      var laneGpu = lane.gpu || {};
      facts("fast-lane", [
        ["Model loaded", laneLoaded.model || "none"],
        ["GPU", (laneGpu.name || "") + " " + (laneGpu.uuid || "")],
        ["VRAM", (laneGpu.vram_used_gb === undefined || laneGpu.vram_used_gb === null) ? "nothing loaded" :
          laneGpu.vram_used_gb + " GB used, " + laneGpu.vram_free_gb + " GB free"],
        ["In line", (laneLine.length === undefined ? "?" : laneLine.length) + " job(s)"],
        ["Running now", lane.current_job ? lane.current_job.stage : "nothing"]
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

    document.getElementById("media").textContent =
      state.media.running + " media job(s) running, " +
      state.media.pieces + " upload part(s) pending";

    // The street map (Phase 12): fetched or placed on the server by ./transcribe basemap; the app never fetches it.
    var maps = document.getElementById("maps");
    if (maps && state.maps) {
      maps.textContent = "Street map: " + state.maps.words +
        (state.maps.on ? "" : ". Maps are off on the Features page, so no Map tab is shown.");
    }

    var directory = document.getElementById("directory");
    if (directory) {
      var told = state.directory;
      directory.textContent = !told.on
        ? "The directory is switched off: local admins only."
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
      assistant.textContent = "AI assistant: " + engineTold.says;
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
      backup.textContent = "Backup: " + state.backup.says;
      backup.className = state.backup.colour === "red" ? "notice danger"
        : state.backup.colour === "amber" ? "notice warn" : "notice";
      var drillLine = document.getElementById("backup-drill");
      drillLine.textContent = state.backup.drill ? "Restore drill: " + state.backup.drill : "";
    }

    // The Email line: not configured, or last sent and last failure; red
    // while the most recent try failed.
    var email = document.getElementById("email");
    if (email && state.email) {
      email.textContent = "Email: " + state.email.says;
      email.className = state.email.colour === "red" ? "notice danger" : "notice";
      document.getElementById("email-without").textContent =
        "People without an email address: " + state.email.without_email;
    }

    facts("versions", [
      ["Release", state.versions.release],
      ["Database migration", state.versions.migration],
      ["WhisperX service", state.versions.service]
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

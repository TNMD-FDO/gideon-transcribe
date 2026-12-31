// The Upload page: choose files, choose settings, then send the bytes.
//
// Nothing is sent before the button is pressed. On Submit the app makes the
// Batch and one Recording per file, and the browser then uploads each file to
// the sidecar, three at a time, naming its Recording in the upload's metadata.

(function () {
  "use strict";

  // Three at a time, as the specification fixes: enough to use the network,
  // few enough that one large file does not starve the others.
  var AT_ONCE = 3;

  var chosen = [];
  var picker = document.getElementById("picker");
  var drop = document.getElementById("drop");
  var list = document.getElementById("chosen");
  if (!picker) { return; }

  // The stylesheet lays the three steps out two ways by the width of the
  // window: one at a time with Next and Back on a narrow one, all three at
  // once on a wide one. This is the same question asked from here.
  var WIDE = window.matchMedia("(min-width: 1280px)");
  function allAtOnce() { return WIDE.matches; }
  var step = 1;

  function bytes(size) {
    if (size >= 1073741824) { return (size / 1073741824).toFixed(1) + " GB"; }
    if (size >= 1048576) { return (size / 1048576).toFixed(0) + " MB"; }
    return (size / 1024).toFixed(0) + " KB";
  }

  function withoutExtension(name) {
    var dot = name.lastIndexOf(".");
    return dot > 0 ? name.slice(0, dot) : name;
  }

  function add(files) {
    Array.prototype.forEach.call(files, function (file) {
      // An archive is never sent: the person is told to choose the recordings
      // inside it instead.
      var refused = null;
      if (/\.(zip|rar|7z|tar|gz)$/i.test(file.name)) {
        refused = "Zip files are not accepted. Choose the recordings inside it instead.";
      } else if (file.size === 0) {
        refused = "The file is empty";
      }
      chosen.push({
        own: null,
        file: file,
        title: withoutExtension(file.name),
        refused: refused
      });
    });
    room.added();
    draw();
  }

  // Room before upload (v1.291.0, room.js): the chosen files are counted
  // against the space before anything is sent. While they do not fit, the
  // card with the choices stands above the drop, the files that are over are
  // marked, and Next and Upload and transcribe are held.
  var roomHeld = false;
  var room = !window.Room ? { check: function () { return false; }, added: function () {}, refused: function () { return false; } } : window.Room.attach({
    list: list,
    files: function () {
      return chosen.map(function (one) {
        return {
          usable: !one.refused,
          size: one.file.size || 0,
          into: one.refused ? "" : (settingsFor(one).case || "")
        };
      });
    },
    remove: function (indexes) {
      chosen = chosen.filter(function (one, index) { return indexes.indexOf(index) === -1; });
      railFor = null;
      draw();
      showBatch();
    },
    redraw: function () { draw(); }
  });
  function weighRoom() {
    roomHeld = room.check();
    document.getElementById("to-settings").disabled = !usable().length || roomHeld;
  }

  function draw() {
    list.innerHTML = "";
    chosen.forEach(function (one, index) {
      var card = document.createElement("li");
      card.className = one.refused ? "card refused" : "card";

      var title = document.createElement("input");
      title.type = "text";
      title.value = one.title;
      title.setAttribute("aria-label", "Title");
      title.addEventListener("input", function () { one.title = title.value; });

      var about = document.createElement("p");
      about.className = "quiet";
      about.textContent = one.file.name + " · " + bytes(one.file.size);

      var remove = document.createElement("button");
      remove.type = "button";
      remove.className = "plain";
      remove.textContent = "Remove";
      remove.addEventListener("click", function () {
        chosen.splice(index, 1);
        draw();
      });

      card.appendChild(title);
      card.appendChild(about);
      if (one.refused) {
        var why = document.createElement("p");
        why.className = "problem";
        why.textContent = one.refused;
        card.appendChild(why);
      }
      if (!one.refused) {
        // The same chip the exceptions table carries, so that on a wide
        // window, where that table is not repeated, a file's own settings
        // are one click from the file.
        var chip = document.createElement("button");
        chip.type = "button";
        chip.className = "pill chip-for";
        chip.dataset.index = String(index);
        chip.title = "Give this file its own settings";
        chip.addEventListener("click", function () {
          showFile(index);
          if (!allAtOnce()) { show(2); }
        });
        card.appendChild(chip);
      }
      card.appendChild(remove);
      list.appendChild(card);
    });

    drawExceptions();
  }

  function usable() {
    return chosen.filter(function (one) { return !one.refused; });
  }

  picker.addEventListener("change", function () { add(picker.files); picker.value = ""; });
  drop.addEventListener("dragover", function (event) {
    event.preventDefault();
    drop.classList.add("over");
  });
  drop.addEventListener("dragleave", function () { drop.classList.remove("over"); });
  drop.addEventListener("drop", function (event) {
    event.preventDefault();
    drop.classList.remove("over");
    add(event.dataTransfer.files);
  });

  // Where do they go ---------------------------------------------------------------
  //
  // The one question above the steps, asked only when the office uses cases:
  // this session, or into a case. The cards drive the rail's Add to case box,
  // whose change listener does the rest, so each write here fires "change".

  function fire(control) {
    control.dispatchEvent(new Event("change", { bubbles: true }));
  }

  var whichCase = document.getElementById("which-case");
  // The type beside the case (v1.89.0) and the one in the options are one
  // choice: either sets the other, and the batch reads the options' box.
  var batchType = document.getElementById("batch-type");
  var optionsType = document.getElementById("recording-type");
  if (batchType && optionsType) {
    batchType.addEventListener("change", function () {
      optionsType.value = batchType.value;
      optionsType.dispatchEvent(new Event("change", { bubbles: true }));
    });
    optionsType.addEventListener("change", function () {
      if (batchType.value !== optionsType.value) { batchType.value = optionsType.value; }
    });
  }

  // Which case (v1.174.0): every batch from this page goes into a case, so
  // the one question at the top is which; its answer is the rail's own Add
  // to case box, and the ticks that need a case always show.
  function applyCase() {
    var intoCase = document.getElementById("add-to-case");
    if (!whichCase || !intoCase) { return; }
    intoCase.value = whichCase.value;
    var tick = document.getElementById("vision-tick");
    var sessionLine = document.getElementById("vision-session-line");
    if (tick) { tick.hidden = false; }
    if (sessionLine) { sessionLine.hidden = true; }
    var summariesTick = document.getElementById("summaries-tick");
    if (summariesTick) { summariesTick.hidden = false; }
    fire(intoCase);
  }

  if (whichCase) {
    whichCase.addEventListener("change", applyCase);
    // The case's names go with the recordings (Phase 9 chapter 2): one line
    // under the select says how many.
    var namesLine = document.getElementById("case-names-line");
    function sayNames() {
      if (!namesLine) { return; }
      var chosenCase = whichCase.options[whichCase.selectedIndex];
      var count = chosenCase ? Number(chosenCase.dataset.names || 0) : 0;
      namesLine.hidden = !(count > 0);
      namesLine.textContent = "This case's " + count + " name" + (count === 1 ? "" : "s") + " and place" + (count === 1 ? "" : "s") + " go with these recordings, for recognition.";
    }
    whichCase.addEventListener("change", sayNames);
    sayNames();
  }

  // The card's own behaviour (the help marks, the warning under Tell the
  // speakers apart) lives in upload-settings.js (v1.174.0).

  // The three steps -----------------------------------------------------------

  function show(number) {
    step = number;
    [1, 2, 3].forEach(function (each) {
      var element = document.getElementById("step-" + each);
      element.hidden = allAtOnce() ? false : each !== number;
      element.classList.toggle("here", each === number);
    });
  }

  document.getElementById("to-settings").addEventListener("click", function () {
    show(2);
  });
  document.getElementById("to-check").addEventListener("click", function () {
    review();
    show(3);
  });
  Array.prototype.forEach.call(document.querySelectorAll("[data-back]"), function (button) {
    button.addEventListener("click", function () {
      show(parseInt(button.getAttribute("data-back"), 10));
    });
  });

  // The rail shows one set of settings at a time: the batch's, or one file's
  // own. A file's own start as null, meaning "same as the batch", and a copy
  // is taken only when somebody unticks the box, so a file that follows the
  // batch keeps following it when the batch changes.
  var batchSettings = null;
  var railFor = null;

  var useBatch = document.getElementById("use-batch");
  var fileTitle = document.getElementById("file-title");

  // The card itself is read and written by upload-settings.js (v1.174.0),
  // shared with Bulk transcription.
  var readRail = window.UploadSettings.read;
  var writeRail = window.UploadSettings.write;
  var copyOf = window.UploadSettings.copyOf;

  // Whatever the rail is showing, keep it in the right place.
  function remember() {
    if (railFor === null) {
      batchSettings = readRail();
    } else if (chosen[railFor] && chosen[railFor].own) {
      chosen[railFor].own = readRail();
    }
    drawExceptions();
  }

  window.UploadSettings.onChange(remember);

  // A recording type belongs to a case, so the box appears only once one is
  // chosen. writeRail() does this when the rail is switched; this does it
  // when somebody picks a case without switching anything.
  var chooseCase = document.getElementById("add-to-case");
  if (chooseCase) {
    chooseCase.addEventListener("change", function () {
      document.getElementById("type-field").hidden = !this.value;
      // The question at the top follows the batch's box, so the two never disagree.
      if (railFor === null && whichCase && this.value) { whichCase.value = this.value; }
    });
  }

  // The page opens with the case chosen at the top already in the rail.
  if (whichCase) { applyCase(); }

  function settings() {
    // The batch's own, read from the rail when the rail is showing them.
    if (railFor === null) { batchSettings = readRail(); }
    return batchSettings || readRail();
  }

  function settingsFor(one) {
    return one.own || settings();
  }

  // Switching the rail --------------------------------------------------------

  function showBatch() {
    railFor = null;
    document.getElementById("rail-heading").textContent = "Batch settings";
    document.getElementById("back-to-batch").hidden = true;
    document.getElementById("use-batch-line").hidden = true;
    document.getElementById("file-title-line").hidden = true;
    // The batch's case is chosen on the where cards above the steps; the
    // rail's own box is for one file that goes somewhere else.
    var caseField = document.getElementById("case-field");
    if (caseField) { caseField.hidden = true; }
    enableSettings(true);
    writeRail(batchSettings || readRail());
    drawExceptions();
  }

  function showFile(index) {
    railFor = index;
    var one = chosen[index];
    document.getElementById("rail-heading").textContent = one.title;
    document.getElementById("back-to-batch").hidden = false;
    document.getElementById("use-batch-line").hidden = false;
    document.getElementById("file-title-line").hidden = false;
    var caseField = document.getElementById("case-field");
    if (caseField) { caseField.hidden = false; }
    fileTitle.value = one.title;
    useBatch.checked = !one.own;
    enableSettings(!!one.own);
    writeRail(one.own || settings());
    drawExceptions();
  }

  var enableSettings = window.UploadSettings.enable;

  document.getElementById("back-to-batch").addEventListener("click", showBatch);

  useBatch.addEventListener("change", function () {
    var one = chosen[railFor];
    if (!one) { return; }
    // Unticking takes a copy of the batch settings, which then edit on their
    // own; ticking gives the file back to the batch and drops the copy.
    one.own = this.checked ? null : copyOf(settings());
    enableSettings(!this.checked);
    writeRail(one.own || settings());
    drawExceptions();
  });

  fileTitle.addEventListener("input", function () {
    var one = chosen[railFor];
    if (!one) { return; }
    one.title = this.value;
    document.getElementById("rail-heading").textContent = this.value;
    draw();
    drawExceptions();
  });

  // The exceptions table ------------------------------------------------------

  function speakersInWords(values) {
    return values.diarize ? "told apart" : "not separated";
  }

  function drawExceptions() {
    // A file's case decides whose space it counts against, so the count is
    // taken again whenever the settings are drawn again.
    weighRoom();
    var body = document.querySelector("#exceptions tbody");
    if (!body) { return; }
    body.innerHTML = "";

    usable().forEach(function (one) {
      var index = chosen.indexOf(one);
      var values = settingsFor(one);
      var row = document.createElement("tr");
      row.innerHTML =
        "<td><b>" + escape(one.title) + "</b></td>" +
        "<td class='muted'>" +
        escape(values.case_name || "this session only") + "</td>" +
        "<td class='muted'>" + escape(speakersInWords(values)) + "</td>" +
        // One cell from v1.320.1: the language is asked with the tick.
        "<td class='muted'>" + escape(!values.translate ? "no"
          : values.language ? "from " + window.UploadSettings.languageName(values.language)
          : "yes, language not chosen") + "</td>" +
        "<td><button type='button' class='pill chip-for" +
        (railFor === index ? " on" : "") +
        "'>" + (one.own ? "Custom" : "Same as batch") + "</button></td>";
      row.querySelector(".chip-for").addEventListener("click", function () {
        showFile(index);
      });
      body.appendChild(row);
    });
    markChips();
    review();
  }

  // The chips on the file cards say the same as the table's, and mark the
  // file whose settings the rail is showing.
  function markChips() {
    Array.prototype.forEach.call(list.querySelectorAll(".chip-for"), function (chip) {
      var index = parseInt(chip.dataset.index, 10);
      var one = chosen[index];
      if (!one) { return; }
      chip.textContent = one.own ? "Custom settings" : "Same as batch";
      chip.classList.toggle("on", railFor === index);
    });
  }

  function review() {
    var body = document.querySelector("#review tbody");
    body.innerHTML = "";
    usable().forEach(function (one) {
      var values = settingsFor(one);
      var row = document.createElement("tr");
      var marks = [];
      if (values.case_name) { marks.push("into " + values.case_name); }
      if (values.recording_type) { marks.push(values.recording_type); }
      if (values.diarize) { marks.push("diarize"); }
      if (values.translate) { marks.push(window.UploadSettings.toEnglish(values)); }
      if (values.vocabulary && values.vocabulary.join("").trim()) {
        marks.push("vocabulary");
      }
      row.innerHTML =
        "<td>" + escape(one.title) +
        (one.own ? " <span class='pill'>custom</span>" : "") + "</td>" +
        "<td class='muted'>" + escape(one.file.name) + "</td>" +
        "<td class='muted'>" + bytes(one.file.size) + "</td>" +
        "<td class='muted'>" + (marks.join(", ") || "plain transcription") + "</td>";
      body.appendChild(row);
    });
    var start = document.getElementById("start");
    start.disabled = !usable().length || roomHeld;
    start.textContent = usable().length
      ? "Upload and transcribe " + usable().length +
        (usable().length === 1 ? " file" : " files")
      : "Upload and transcribe";
    // The start row's words (v1.182.0): the count and the size beside the
    // button, with the note that stood above it.
    var words = document.getElementById("start-words");
    if (words) {
      var total = usable().reduce(function (sum, one) { return sum + (one.file.size || 0); }, 0);
      words.textContent = (usable().length
        ? usable().length + (usable().length === 1 ? " file" : " files") + " · " + bytes(total) + " · "
        : "") + (roomHeld
        ? "These files do not fit yet. Choose what to do under Choose files."
        : "Uploads start when you press the button, three at a time; keep this page open until they finish.");
    }
  }

  // The start row pinned (v1.182.0): from 1280, while Check and start sits
  // below the window, its last row floats at the window's foot over the
  // right column, so Upload and transcribe is always in view as the spec
  // asks; sticky alone could not leave the card. The card keeps the row's
  // room so nothing jumps when the row floats or lands.
  var startRow = document.querySelector("#step-3 .start-row");
  if (startRow && "IntersectionObserver" in window) {
    var stepThree = document.getElementById("step-3");
    function placeRow() {
      if (!startRow.classList.contains("floating")) { return; }
      var rect = stepThree.getBoundingClientRect();
      startRow.style.left = rect.left + "px";
      startRow.style.width = rect.width + "px";
    }
    function floatRow(on) {
      if (on === startRow.classList.contains("floating")) { return; }
      startRow.classList.toggle("floating", on);
      stepThree.style.paddingBottom = on ? startRow.offsetHeight + "px" : "";
      if (!on) { startRow.style.left = ""; startRow.style.width = ""; }
      placeRow();
    }
    var sentinel = document.createElement("div");
    sentinel.className = "start-sentinel";
    startRow.parentNode.insertBefore(sentinel, startRow);
    new IntersectionObserver(function (entries) {
      var entry = entries[0];
      var below = !entry.isIntersecting && entry.boundingClientRect.top > 0;
      floatRow(allAtOnce() && below && !stepThree.hidden);
    }, { threshold: 0 }).observe(sentinel);
    window.addEventListener("resize", placeRow);
  }

  // Which files (v1.182.0): the formats behind a link on the limits line.
  var whichFiles = document.getElementById("which-files");
  if (whichFiles) {
    whichFiles.addEventListener("click", function () {
      var formats = document.getElementById("formats");
      formats.hidden = !formats.hidden;
      whichFiles.setAttribute("aria-expanded", formats.hidden ? "false" : "true");
    });
  }

  function escape(text) {
    return String(text === undefined || text === null ? "" : text)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;").replace(/'/g, "&#39;");
  }

  // Submitting ----------------------------------------------------------------

  function cookie(name) {
    var found = document.cookie.match("(^|;)\\s*" + name + "\\s*=\\s*([^;]+)");
    return found ? found.pop() : "";
  }

  document.getElementById("start").addEventListener("click", function () {
    var button = this;
    var problem = document.getElementById("submit-problem");
    var files = usable();
    button.disabled = true;
    problem.hidden = true;

    fetch("/upload/submit", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-CSRFToken": cookie("csrftoken")
      },
      body: JSON.stringify({
        batch: settings(),
        files: files.map(function (one) {
          var sent = {
            name: one.file.name,
            title: one.title,
            size: one.file.size
          };
          // Only a file with its own settings sends any: the rest follow the
          // batch, and the app applies the batch's to them.
          if (one.own) { sent.settings = one.own; }
          return sent;
        })
      })
    }).then(function (answer) {
      return answer.json().then(function (body) {
        if (!answer.ok) {
          var trouble = new Error(body.error || "That did not work.");
          trouble.room = body.room;
          throw trouble;
        }
        return body;
      });
    }).then(function (body) {
      startUploads(files, body.recordings, body.batch);
    }).catch(function (trouble) {
      button.disabled = false;
      // Refused for space after all (v1.291.0): the figures had moved since
      // the page counted. The card says it, with the choices.
      if (room.refused(trouble.room)) { return; }
      problem.textContent = trouble.message;
      problem.hidden = false;
    });
  });

  // Uploading -----------------------------------------------------------------
  //
  // Each file gets a line saying where it has got to, because an upload that
  // fails silently is an upload nobody knows to try again. A failed one keeps
  // its own Try again, so one bad file does not mean starting the batch over.

  function why(error) {
    // The app refuses an upload with a plain message and a reason class. Any
    // other failure is the network, and saying so is more use than saying
    // nothing.
    var answer = error && error.originalResponse;
    if (answer) {
      try {
        var body = JSON.parse(answer.getBody());
        if (body && body.error) { return body.error; }
      } catch (ignored) { /* not the app's own answer */ }
    }
    return "The upload did not finish. Check the connection and try again.";
  }

  function startUploads(files, recordings, batch) {
    // Keyed by each file's place in the list, never its name (v1.132.0):
    // two folders' "video.mp4" had shared one recording.
    var byName = {};
    recordings.forEach(function (one, index) { byName[index] = one.id; });
    files.forEach(function (one, index) { one.key = index; });

    var progress = document.getElementById("progress");
    var start = document.getElementById("start");
    start.hidden = true;
    document.getElementById("review").hidden = true;
    progress.hidden = false;

    var lines = {};
    var waiting = files.slice();
    var running = 0;
    var done = 0;

    files.forEach(function (one) {
      var line = document.createElement("li");
      line.className = "card";
      line.innerHTML =
        "<strong>" + escape(one.title) + "</strong>" +
        "<p class='state quiet'>Waiting</p>";
      progress.appendChild(line);
      lines[one.key] = line;
    });

    function say(one, words, isProblem) {
      var line = lines[one.key].querySelector(".state");
      line.textContent = words;
      line.className = isProblem ? "state problem" : "state quiet";
    }

    function offerRetry(one) {
      var line = lines[one.key];
      if (line.querySelector("button")) { return; }
      var again = document.createElement("button");
      again.type = "button";
      again.className = "plain";
      again.textContent = "Try again";
      again.addEventListener("click", function () {
        again.remove();
        waiting.push(one);
        next();
      });
      line.appendChild(again);
    }

    // Once a file is up, its card takes the batch's own words for it
    // (Checking the file, Preparing the audio, In line, Transcribing...), asked
    // for every few seconds, so nothing sits at "Uploaded" while the app is
    // at work on it. When the last file is up the page says it is going to
    // the batch, and goes (v1.63.2).
    var byId = {};
    files.forEach(function (one) { byId[byName[one.key]] = one; });
    var up = {};
    var asking = null;
    var STATES = {
      uploading: "Uploaded",
      checking: "Checking the file",
      preparing: "Preparing the audio",
      ready: "In line",
      rejected: "Refused",
      failed: "Failed"
    };

    function batchWords(row) {
      if (row.state === "rejected") { return "Refused: " + (row.message || "the app would not take this file"); }
      if (row.state === "failed") { return "Failed: " + (row.message || ""); }
      var job = row.job;
      if (!job) { return STATES[row.state] || row.state; }
      if (job.state === "done") { return "Done"; }
      if (job.state === "failed") { return "Failed: " + (job.message || ""); }
      if (job.state === "cancelled") { return "Cancelled"; }
      return job.step || job.line || "In line";
    }

    function askTheBatch() {
      fetch("/batch/" + batch + "/state", { credentials: "same-origin" })
        .then(function (answer) { return answer.ok ? answer.json() : null; })
        .then(function (state) {
          if (!state || !state.recordings) { return; }
          state.recordings.forEach(function (row) {
            var one = byId[row.id];
            if (!one || !up[one.file.name]) { return; }
            var words = batchWords(row);
            say(one, words, words.indexOf("Refused") === 0 || words.indexOf("Failed") === 0);
          });
        })
        .catch(function () { /* the next ask may reach it */ });
    }

    function watchTheBatch() {
      if (asking) { return; }
      asking = window.setInterval(askTheBatch, 4000);
    }

    function finishedIfDone() {
      if (waiting.length || running) { return; }
      if (done === files.length) {
        var note = document.getElementById("to-batch");
        note.textContent = "Every file is up. Opening the batch, where each one says how far along it is...";
        note.hidden = false;
        window.clearInterval(asking);
        window.setTimeout(function () { window.location = "/batch/" + batch; }, 1200);
        return;
      }
      document.getElementById("to-batch-link").setAttribute(
        "href", "/batch/" + batch
      );
      document.getElementById("to-batch").hidden = false;
    }

    function next() {
      if (!waiting.length || running >= AT_ONCE) {
        finishedIfDone();
        return;
      }

      var one = waiting.shift();
      running += 1;
      say(one, "Uploading");

      var upload = new tus.Upload(one.file, {
        endpoint: "/files/",
        // A longer tail for an office network that drops for a minute
        // (v1.132.0); the client resumes from the sidecar's offset.
        retryDelays: [0, 1000, 3000, 5000, 10000, 30000, 60000],
        chunkSize: 50 * 1024 * 1024,
        removeFingerprintOnSuccess: true,
        metadata: { recording: byName[one.key], filename: one.file.name },
        onProgress: function (sent, total) {
          say(one, "Uploading " + Math.floor((sent / total) * 100) + "%");
        },
        onError: function (error) {
          running -= 1;
          say(one, why(error), true);
          offerRetry(one);
          next();
        },
        onSuccess: function () {
          running -= 1;
          done += 1;
          up[one.key] = true;
          say(one, "Uploaded");
          watchTheBatch();
          next();
        }
      });
      // Try again, or a reload, goes on from where the sidecar got to
      // (v1.132.0) rather than from byte zero.
      upload.findPreviousUploads().then(function (previous) {
        if (previous && previous.length) { upload.resumeFromPreviousUpload(previous[0]); }
        upload.start();
      }).catch(function () { upload.start(); });
      next();
    }

    // Leaving the page abandons what has not finished, so the browser is
    // asked to warn. It words the dialog itself; the page cannot.
    window.addEventListener("beforeunload", function (event) {
      if (done < files.length) { event.preventDefault(); event.returnValue = ""; }
    });
    // A Maintenance window covers this page and the uploads carry on under
    // it; the page is not loaded again while any is unfinished.
    if (window.SESSION && window.SESSION.working) {
      window.SESSION.working(function () { return done < files.length; });
    }

    next();
  }

  // The rail starts on the batch's settings, and the steps take their shape
  // from the width of the window. A window widened or narrowed keeps the
  // step it was on.
  batchSettings = readRail();
  showBatch();
  show(1);
  if (WIDE.addEventListener) {
    WIDE.addEventListener("change", function () { show(step); });
  }
  // A plain resize as well: not every browser fires the change above.
  window.addEventListener("resize", function () { show(step); });
})();

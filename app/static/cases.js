// Cases: making one, renaming it, deleting it, and moving a recording into it.
//
// The picker is built here rather than rendered into every page, because the
// same picker is offered from the recordings list, from a case page, and from
// the sign-out dialog, and one of them is a page this script does not own.

(function () {
  "use strict";

  function cookie(name) {
    var found = document.cookie.match("(^|;)\\s*" + name + "\\s*=\\s*([^;]+)");
    return found ? found.pop() : "";
  }

  function post(url, fields) {
    var body = new URLSearchParams();
    Object.keys(fields || {}).forEach(function (key) {
      body.append(key, fields[key]);
    });
    return fetch(url, {
      method: "POST",
      headers: { "X-CSRFToken": cookie("csrftoken") },
      body: body
    }).then(function (answer) {
      return answer.json().then(function (said) {
        return { ok: answer.ok, said: said };
      });
    });
  }

  function escaped(text) {
    return String(text === undefined || text === null ? "" : text)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;").replace(/'/g, "&#39;");
  }

  function show(element, on) {
    if (element) { element.hidden = !on; }
  }

  // A row that goes somewhere: a click anywhere on it, or Enter, opens the
  // case. A click on a button inside it (Keep) is that button's.
  document.querySelectorAll("tr.goes[data-open]").forEach(function (row) {
    row.addEventListener("click", function (event) {
      if (event.target.closest("a, button")) { return; }
      window.location = row.dataset.open;
    });
    row.addEventListener("keydown", function (event) {
      if (event.key === "Enter") { window.location = row.dataset.open; }
    });
  });

  // The Cases page's filter box narrows the list as you type (v1.111.0, the
  // walk's item 14): a row stays while its name holds the words. Enter still
  // asks the server, which is what Clear and a shared address rely on.
  var filterBox = document.getElementById("case-filter");
  var caseRows = document.querySelectorAll("#recordings tbody tr.goes");
  if (filterBox && caseRows.length) {
    filterBox.addEventListener("input", function () {
      var wanted = filterBox.value.trim().toLowerCase();
      caseRows.forEach(function (row) {
        var named = row.querySelector("td b");
        var name = (named ? named.textContent : row.textContent).toLowerCase();
        row.hidden = wanted !== "" && name.indexOf(wanted) === -1;
      });
    });
  }

  // The case page's filter box (Phase 9 chapter 1, Fit for 800): the rows
  // narrow as you type, by the title, the type and who added them, which the
  // server put on each row. The detail folds follow (recordings.js listens
  // for rows-changed), and the count says how many are left.
  var recordingFilter = document.getElementById("recording-filter");
  var recordingTable = document.getElementById("recordings");
  // The Scope (Phase 9 chapter 6): what is in view is what Gideon reads. The
  // rows narrow by the filter box here and by the pills on the server (the
  // who and state parameters), so a narrowed list is either.
  function tellScope() {
    if (!window.CaseScope || !recordingTable) { return; }
    var params = new URLSearchParams(window.location.search);
    var byPill = params.has("who") || params.has("state");
    var byBox = !!(recordingFilter && recordingFilter.value.trim() !== "");
    if (!byPill && !byBox) { window.CaseScope.clear(); return; }
    var ids = Array.prototype.slice.call(recordingTable.querySelectorAll("tbody tr.pick"))
      .filter(function (row) { return !row.hidden; })
      .map(function (row) { return row.dataset.recording; });
    window.CaseScope.set("filter", ids);
  }
  if (recordingFilter && recordingTable) {
    var pickRows = Array.prototype.slice.call(recordingTable.querySelectorAll("tbody tr.pick"));
    var filterCount = document.getElementById("recording-filter-count");
    recordingFilter.addEventListener("input", function () {
      var wanted = recordingFilter.value.trim().toLowerCase();
      var shown = 0;
      pickRows.forEach(function (row) {
        var words = row.dataset.filter || row.textContent.toLowerCase();
        row.hidden = wanted !== "" && words.indexOf(wanted) === -1;
        if (!row.hidden) { shown += 1; }
      });
      if (filterCount) {
        filterCount.hidden = wanted === "";
        filterCount.textContent = shown + " of " + pickRows.length + " shown";
      }
      recordingTable.dispatchEvent(new Event("rows-changed"));
      tellScope();
    });
  }
  // A Search's hits narrow the scope to their recordings while the Search
  // tab is the one in view.
  var searchHits = document.querySelectorAll(".search-hits [data-preview-recording], .search-hits a[href^='/recording/']");
  var searching = new URLSearchParams(window.location.search).get("tab") === "search";
  if (searching && searchHits.length && window.CaseScope) {
    var hitIds = [];
    Array.prototype.forEach.call(searchHits, function (one) {
      var id = one.dataset.previewRecording || ((one.getAttribute("href") || "").match(/^\/recording\/([0-9a-f-]{36})/) || [])[1];
      if (id && hitIds.indexOf(id) === -1) { hitIds.push(id); }
    });
    window.CaseScope.set("search", hitIds);
  } else {
    tellScope();
  }

  // The Cases page's New case box -------------------------------------------

  var openNew = document.getElementById("open-new");
  if (openNew) {
    var newBox = document.getElementById("new-box");
    var newName = document.getElementById("new-name");
    var newWarning = document.getElementById("new-warning");

    function openTheBox() {
      show(newBox, true);
      newName.focus();
    }
    openNew.addEventListener("click", openTheBox);
    // The empty state's own New case, when there are no cases yet.
    var openNewEmpty = document.getElementById("open-new-empty");
    if (openNewEmpty) { openNewEmpty.addEventListener("click", openTheBox); }
    var neverMind = document.getElementById("never-mind");
    if (neverMind) {
      neverMind.addEventListener("click", function () { show(newBox, false); });
    }

    var makeIt = document.getElementById("make-it");
    function makeOne() {
      var name = newName.value.trim();
      if (!name) { return; }
      makeIt.disabled = true;
      post("/cases/new", { name: name }).then(function (answer) {
        makeIt.disabled = false;
        if (!answer.ok) {
          UI.toast(answer.said.why || "That case could not be made.", { problem: true, icon: "warning" });
          return;
        }
        // The duplicate name is a warning, so the case exists either way and
        // the person decides whether to rename it.
        if (answer.said.warning) {
          newWarning.textContent = answer.said.warning;
          show(newWarning, true);
          window.setTimeout(function () {
            window.location = answer.said.where;
          }, 1200);
          return;
        }
        window.location = answer.said.where;
      });
    }
    makeIt.addEventListener("click", makeOne);
    newName.addEventListener("keydown", function (event) {
      if (event.key === "Enter") { event.preventDefault(); makeOne(); }
    });
  }

  // One case's own controls --------------------------------------------------

  // Which case this page is already in, so the picker does not offer it. The
  // case page carries it on the page; the viewer carries it on its own
  // object, because the viewer belongs to a recording and not to a case.
  var holder = document.querySelector("[data-case]");
  var caseId = holder ? holder.dataset.case : "";
  if (!caseId && window.VIEWER && window.VIEWER.inCase) {
    caseId = window.VIEWER.inCase;
  }

  var rename = document.getElementById("rename");
  if (rename) {
    var renameBox = document.getElementById("rename-box");
    var wanted = document.getElementById("new-name");
    var renameWarning = document.getElementById("rename-warning");

    rename.addEventListener("click", function () {
      show(renameBox, true);
      wanted.focus();
      wanted.select();
    });
    document.getElementById("never-mind").addEventListener("click", function () {
      show(renameBox, false);
    });
    document.getElementById("save-name").addEventListener("click", function () {
      var name = wanted.value.trim();
      if (!name) { return; }
      post("/case/" + caseId + "/rename", { name: name }).then(function (answer) {
        if (!answer.ok) {
          UI.toast(answer.said.why || "That name could not be saved.", { problem: true, icon: "warning" });
          return;
        }
        document.getElementById("case-name").textContent = answer.said.name;
        document.title = answer.said.name;
        show(renameBox, false);
        if (answer.said.warning) {
          renameWarning.textContent = answer.said.warning;
          show(renameWarning, true);
        }
      });
    });
  }

  var remove = document.getElementById("delete-case");
  if (remove) {
    remove.addEventListener("click", function () {
      // What is being taken is named before anybody agrees to it, because
      // there is no recycle bin for a person's own delete.
      fetch("/case/" + caseId + "/what-would-go")
        .then(function (answer) { return answer.json(); })
        .then(function (counts) {
          var taking =
            "This removes " + plural(counts.recordings, "recording") + ", " +
            plural(counts.transcripts, "transcript") + ", " +
            (counts.chats ? "" : "and ") + plural(counts.clips, "clip") +
            (counts.chats ? ", and " + plural(counts.chats, "case chat") : "") +
            ", " + counts.size + " in all.";
          // The Preservation copy kept at deletion (Phase 14 chapter 2,
          // v1.245.0): the question says where it will be and for how long.
          var days = parseInt(remove.dataset.copyDays || "0", 10);
          var lines = [taking, "This is final. It does not go to the Recycle bin, which is for what the retention clock takes; there is no way to get the case back."];
          if (days) { lines.push("A Preservation copy is made first and kept in Archived for " + plural(days, "day") + ", for you to save to the client's file of record."); }
          UI.confirm({
            title: "Delete the case " + counts.name + "?",
            body: lines,
            ok: "Delete case",
            cancel: "Keep it",
            danger: true
          }).then(function (yes) {
            if (!yes) { return; }
            remove.disabled = true;
            post("/case/" + caseId + "/delete").then(function (answer) {
              if (!answer.ok) {
                remove.disabled = false;
                UI.toast("That case could not be deleted.", { problem: true, icon: "warning" });
                return;
              }
              if (answer.said.making) {
                // Its copy is being made first: the Details tab's part
                // counts it, and the case goes when the copy is ready.
                remove.disabled = false;
                var part = document.getElementById("preservation");
                if (part) { part.dispatchEvent(new CustomEvent("preservation:watch")); }
                UI.toast("Its Preservation copy is being made first. The case is deleted when the copy is ready.", { icon: "info" });
                return;
              }
              window.location = answer.said.kept_days
                ? "/cases?gone=" + encodeURIComponent(answer.said.name) + "&days=" + answer.said.kept_days
                : answer.said.where;
            });
          });
        });
    });
  }

  // Sharing: Share, Remove, Transfer, Leave ---------------------------------
  //
  // One dialog for Share and one for Transfer, each a prompt over the list of
  // colleagues the case may go to, with the fixed words above the field so
  // the person reads what they are agreeing to before they confirm.

  var sharedWith = document.getElementById("shared-with");
  if (sharedWith) {
    var colleagueList = document.createElement("datalist");
    colleagueList.id = "colleague-list";
    document.body.appendChild(colleagueList);

    function loadColleagues(kind) {
      // A Transfer lists the team first (v1.123.0).
      return fetch("/case/" + caseId + "/share/who" + (kind === "transfer" ? "?for=transfer" : ""))
        .then(function (answer) { return answer.json(); })
        .then(function (said) {
          colleagueList.innerHTML = "";
          (said.people || []).forEach(function (one) {
            var option = document.createElement("option");
            option.value = one.username;
            option.label = one.name === one.username ? one.name : one.name + " (" + one.username + ")";
            colleagueList.appendChild(option);
          });
          return said.people || [];
        });
    }

    function askWho(options) {
      return loadColleagues(options.kind).then(function (people) {
        if (!people.length) {
          return UI.alert({
            title: options.title,
            body: (options.kind === "transfer" ? "Nobody can take the case yet." : "Nobody can be added yet.") + " A colleague appears here once they have signed in to the app."
          }).then(function () { return null; });
        }
        return UI.prompt({
          title: options.title,
          body: options.body,
          placeholder: "A colleague's name or username",
          list: "colleague-list",
          ok: options.ok
        });
      });
    }

    var share = document.getElementById("share");
    if (share) {
      share.addEventListener("click", function () {
        askWho({
          title: "Add people to this case",
          body: sharedWith.dataset.shareWords.split(". ").map(function (line, i, all) {
            return i < all.length - 1 ? line + "." : line;
          }),
          ok: "Share"
        }).then(function (who) {
          if (!who) { return; }
          post("/case/" + caseId + "/share", { who: who }).then(function (answer) {
            if (!answer.ok) {
              UI.toast(answer.said.why || "That person could not be added.", { problem: true, icon: "warning" });
              return;
            }
            // The Team block is the page's to draw (v1.126.0): reload, as
            // Transfer does, so the person, the counts and the pills are right.
            window.location.reload();
          });
        });
      });
    }

    var transfer = document.getElementById("transfer");
    if (transfer) {
      transfer.addEventListener("click", function () {
        askWho({
          title: "Hand this case to a colleague",
          kind: "transfer",
          body: sharedWith.dataset.transferWords.split(". ").map(function (line, i, all) {
            return i < all.length - 1 ? line + "." : line;
          }),
          ok: "Transfer"
        }).then(function (who) {
          if (!who) { return; }
          post("/case/" + caseId + "/transfer", { who: who }).then(function (answer) {
            if (!answer.ok) {
              UI.toast(answer.said.why || "That case could not be handed over.", { problem: true, icon: "warning" });
              return;
            }
            window.location.reload();
          });
        });
      });
    }

    // Also an owner (Phase 9 chapter 3): the one mark on a Share.
    sharedWith.addEventListener("change", function (event) {
      var tick = event.target.closest(".also-owner");
      if (!tick) { return; }
      post("/case/" + caseId + "/share/owner", { share: tick.dataset.share, also_owner: tick.checked ? "1" : "" }).then(function (answer) {
        if (!answer.ok) { tick.checked = !tick.checked; UI.toast("That could not be changed.", { problem: true, icon: "warning" }); return; }
        window.location.reload();
      });
    });

    sharedWith.addEventListener("click", function (event) {
      var remove = event.target.closest(".unshare");
      if (!remove) { return; }
      var leaving = !!remove.dataset.leave;
      var assigned = Number(remove.dataset.assigned || 0);
      UI.confirm({
        title: leaving ? "Leave this case?" : "Remove " + remove.dataset.name + "?",
        body: leaving
          ? "You will no longer see this case. Anything you added stays in it."
          : remove.dataset.name + " will no longer see this case. Anything they added stays in it." +
            (assigned ? " Their " + plural(assigned, "assigned recording") + " become unassigned." : ""),
        ok: leaving ? "Leave" : "Remove",
        cancel: "Keep it",
        danger: true
      }).then(function (yes) {
        if (!yes) { return; }
        post("/case/" + caseId + "/unshare", { share: remove.dataset.share }).then(function (answer) {
          if (!answer.ok) {
            UI.toast("That could not be done.", { problem: true, icon: "warning" });
            return;
          }
          if (answer.said.left) { window.location = answer.said.where; return; }
          window.location.reload();
        });
      });
    });
  }

  // Assigned to (Phase 9 chapter 3): the ticks, the bar, Divide among, the fold.
  //
  // Every change asks the server and reloads the page, so the columns, the
  // pills and the Team's counts are the server's truth and not a guess.

  // Divide the work (v1.121.2): the tools are on the page but folded while
  // nothing is assigned; the button unfolds them without a reload.
  var divideTheWork = document.getElementById("divide-the-work");
  if (divideTheWork) {
    divideTheWork.addEventListener("click", function () {
      var table = document.getElementById("recordings");
      if (table) { table.classList.remove("tools-folded"); }
      var bar = document.getElementById("tick-bar");
      if (bar) { bar.hidden = false; }
      var pills = document.getElementById("assignment-pills");
      if (pills) { pills.hidden = false; }
      divideTheWork.hidden = true;
      var divide = document.getElementById("divide-among");
      if (divide) { divide.focus(); }
    });
  }
  var tickBar = document.getElementById("tick-bar");
  var recordingsTable = document.getElementById("recordings");
  if (tickBar && recordingsTable) {
    var team = [];
    var teamJson = document.getElementById("team-members");
    try { team = teamJson ? JSON.parse(teamJson.textContent) : []; } catch (error) { team = []; }
    var teamList = document.createElement("datalist");
    teamList.id = "team-list";
    team.forEach(function (one) {
      var option = document.createElement("option");
      option.value = one.username;
      option.label = one.name === one.username ? one.name : one.name + " (" + one.username + ")";
      teamList.appendChild(option);
    });
    document.body.appendChild(teamList);

    function ticked() {
      return Array.prototype.slice.call(recordingsTable.querySelectorAll("input.tick:checked"))
        .filter(function (box) { return !box.closest("tr").hidden; })
        .map(function (box) { return box.value; });
    }
    function sayTicked() {
      var count = ticked().length;
      document.getElementById("tick-count").textContent = count + " ticked:";
      document.getElementById("assign-ticked").disabled = count === 0;
      document.getElementById("unassign-ticked").disabled = count === 0;
    }
    recordingsTable.addEventListener("change", function (event) {
      if (event.target.classList.contains("tick")) { sayTicked(); }
    });
    var tickAll = document.getElementById("tick-all");
    if (tickAll) {
      tickAll.addEventListener("change", function () {
        recordingsTable.querySelectorAll("tbody tr.pick").forEach(function (row) {
          var box = row.querySelector("input.tick");
          if (box && !row.hidden) { box.checked = tickAll.checked; }
        });
        sayTicked();
      });
    }

    function assignThese(ids, who) {
      return post("/case/" + caseId + "/assign", { recordings: ids.join(","), who: who || "" }).then(function (answer) {
        if (!answer.ok) {
          UI.toast(answer.said.why || "That could not be assigned.", { problem: true, icon: "warning" });
          return false;
        }
        window.location.reload();
        return true;
      });
    }

    document.getElementById("assign-ticked").addEventListener("click", function () {
      var ids = ticked();
      if (!ids.length) { return; }
      UI.prompt({
        title: "Assign " + plural(ids.length, "recording") + " to",
        body: ["They see them under Mine and on Home; nothing else changes."],
        placeholder: "A team member's name or username",
        list: "team-list",
        ok: "Assign"
      }).then(function (who) {
        if (!who) { return; }
        assignThese(ids, who);
      });
    });
    document.getElementById("unassign-ticked").addEventListener("click", function () {
      var ids = ticked();
      if (ids.length) { assignThese(ids, ""); }
    });

    var divideCard = document.getElementById("divide-card");
    document.getElementById("divide-among").addEventListener("click", function () {
      divideCard.hidden = !divideCard.hidden;
    });
    document.getElementById("divide-cancel").addEventListener("click", function () {
      divideCard.hidden = true;
    });
    document.getElementById("divide-go").addEventListener("click", function () {
      var who = Array.prototype.slice.call(divideCard.querySelectorAll(".divide-tick:checked"))
        .map(function (box) { return box.value; });
      if (!who.length) { UI.toast("Tick at least one person.", { problem: true, icon: "warning" }); return; }
      post("/case/" + caseId + "/divide", { who: who.join(",") }).then(function (answer) {
        if (!answer.ok) { UI.toast(answer.said.why || "That could not be divided.", { problem: true, icon: "warning" }); return; }
        window.location.reload();
      });
    });

    // The fold's select: one recording to one person, or to nobody.
    document.addEventListener("change", function (event) {
      var select = event.target.closest(".a-assigned");
      if (!select) { return; }
      assignThese([select.dataset.recording], select.value);
    });
  }

  // The Retention policy: Keep on a warned row, and the Recycle bin's Restore,
  // Delete permanently, and Empty --------------------------------------------

  function plural(count, word) {
    return count + " " + word + (count === 1 ? "" : "s");
  }

  document.addEventListener("click", function (event) {
    var keep = event.target.closest(".keep");
    if (keep) {
      keep.disabled = true;
      post("/case/" + keep.dataset.case + "/keep").then(function (answer) {
        if (answer.ok) { window.location.reload(); return; }
        keep.disabled = false;
        UI.toast("That case could not be kept.", { problem: true, icon: "warning" });
      });
      return;
    }

    var restore = event.target.closest(".restore");
    if (restore) {
      restore.disabled = true;
      post("/case/" + restore.dataset.case + "/restore").then(function (answer) {
        if (answer.ok) { window.location = answer.said.where; return; }
        restore.disabled = false;
        UI.toast("That case could not be restored.", { problem: true, icon: "warning" });
      });
      return;
    }

    var wipe = event.target.closest(".wipe");
    if (wipe) {
      // Named before anybody agrees to it. There is nothing after this.
      fetch("/case/" + wipe.dataset.case + "/what-would-go")
        .then(function (answer) { return answer.json(); })
        .then(function (counts) {
          UI.confirm({
            title: "Delete the case " + counts.name + " permanently?",
            body: [
              "This removes " + plural(counts.recordings, "recording") + ", " +
              plural(counts.transcripts, "transcript") + ", and " +
              plural(counts.clips, "clip") + ", " + counts.size + " in all.",
              "Nothing can bring it back."
            ],
            ok: "Delete permanently",
            cancel: "Leave it in the bin",
            danger: true
          }).then(function (yes) {
            if (!yes) { return; }
            wipe.disabled = true;
            post("/case/" + wipe.dataset.case + "/wipe").then(function (answer) {
              if (answer.ok) { window.location.reload(); return; }
              wipe.disabled = false;
              UI.toast("That case could not be deleted.", { problem: true, icon: "warning" });
            });
          });
        });
    }
  });

  // The Cases page says what a Delete left (Phase 14 chapter 2): the case is
  // gone and its Preservation copy is in Archived, for so many days.
  (function () {
    var asked = new URLSearchParams(window.location.search);
    if (!asked.get("gone")) { return; }
    var days = parseInt(asked.get("days") || "0", 10);
    UI.toast(asked.get("gone") + " is deleted." + (days ? " Its Preservation copy is in Archived for " + plural(days, "day") + "." : ""), { icon: "info" });
    asked.delete("gone"); asked.delete("days");
    var rest = asked.toString();
    window.history.replaceState(null, "", window.location.pathname + (rest ? "?" + rest : ""));
  })();

  // The Recycle bin's Make the copy, and Archived's Remove now (chapter 2).
  document.addEventListener("click", function (event) {
    var make = event.target.closest(".make-copy");
    if (make) {
      make.disabled = true;
      make.textContent = "Making the copy...";
      post("/cases/bin/" + make.dataset.case + "/preservation/make").then(function (answer) {
        if (answer.ok) { window.location.reload(); return; }
        make.disabled = false;
        make.textContent = "Make the copy";
        UI.toast("The copy could not be made. " + (answer.said.error || ""), { problem: true, icon: "warning" });
      });
      return;
    }
    var gone = event.target.closest(".remove-copy");
    if (gone) {
      UI.confirm({
        title: "Remove the Preservation copy of " + gone.dataset.name + " now?",
        body: [
          gone.dataset.downloaded ? "It has been downloaded." : "It has never been downloaded.",
          "The case is gone already; this removes the last of its work from the app. Nothing can bring it back."
        ],
        ok: "Remove now",
        cancel: "Keep it",
        danger: true
      }).then(function (yes) {
        if (!yes) { return; }
        gone.disabled = true;
        post("/cases/archived/" + gone.dataset.copy + "/remove").then(function (answer) {
          if (answer.ok) { window.location.reload(); return; }
          gone.disabled = false;
          UI.toast("That copy could not be removed.", { problem: true, icon: "warning" });
        });
      });
    }
  });

  var emptyBin = document.getElementById("empty-bin");
  if (emptyBin) {
    emptyBin.addEventListener("click", function () {
      fetch("/cases/bin/what-would-go")
        .then(function (answer) { return answer.json(); })
        .then(function (counts) {
          if (!counts.cases) { UI.toast("The recycle bin is already empty.", { icon: "info" }); return; }
          UI.confirm({
            title: "Empty the recycle bin?",
            body: [
              "This permanently removes " + plural(counts.cases, "case") + " holding " +
              plural(counts.recordings, "recording") + ", " + counts.size + " in all.",
              "Nothing can bring them back."
            ],
            ok: "Empty the bin",
            cancel: "Leave it",
            danger: true
          }).then(function (yes) {
            if (!yes) { return; }
            emptyBin.disabled = true;
            post("/cases/bin/empty").then(function (answer) {
              if (answer.ok) { window.location.reload(); return; }
              emptyBin.disabled = false;
              UI.toast("The recycle bin could not be emptied.", { problem: true, icon: "warning" });
            });
          });
        });
    });
  }

  // The type and the description, on a case page's rows ----------------------

  // Saved as they change (v1.126.1), as Assigned to beside them is: the
  // select on change, the description when it is left or Enter is pressed
  // (both fire change on an input). The row's Type cell follows at once.
  document.addEventListener("change", function (event) {
    var field = event.target.closest(".a-type, .a-description");
    if (!field) { return; }
    var fold = field.closest("[data-recording]");
    var typed = fold.querySelector(".a-type").value;
    field.disabled = true;
    post("/recording/" + fold.dataset.recording + "/case-details", {
      recording_type: typed,
      description: fold.querySelector(".a-description").value
    }).then(function (answer) {
      field.disabled = false;
      if (!answer.ok) {
        UI.toast((answer.said && answer.said.why) || "That could not be saved.", { problem: true, icon: "warning" });
        return;
      }
      var row = document.querySelector('tr.pick[data-recording="' + fold.dataset.recording + '"]');
      var cell = row && row.querySelector("td.type");
      if (cell) { cell.textContent = typed; }
      UI.toast("Saved.", { icon: "ok" });
    });
  });

  // The Move to case picker --------------------------------------------------

  function picker(recordingId, title, thisCase) {
    fetch("/cases/where")
      .then(function (answer) { return answer.json(); })
      .then(function (said) {
        var choices = said.cases.filter(function (one) {
          return one.id !== thisCase;
        }).map(function (one) {
          // A case shared with the person says whose it is.
          return one.shared_by ? Object.assign({}, one, { name: one.name + " (shared by " + one.shared_by + ")" }) : one;
        });
        draw(recordingId, title, choices, said.types);
      });
  }

  function draw(recordingId, title, choices, types) {
    var background = document.createElement("div");
    background.className = "modal-bg";
    background.innerHTML =
      '<div class="modal">' +
      '<div class="row"><h2 class="grow">Move to case</h2>' +
      '<button type="button" class="ghost" data-shut>Close</button></div>' +
      '<p class="muted small">' + escaped(title) + "</p>" +
      '<div class="field"><label for="pick-case">Case</label>' +
      '<select id="pick-case">' +
      choices.map(function (one) {
        return '<option value="' + escaped(one.id) + '">' + escaped(one.name) +
          "</option>";
      }).join("") +
      '<option value="">A new case&hellip;</option>' +
      "</select></div>" +
      '<div class="field" id="fresh-name-field" hidden>' +
      '<label for="fresh-name">New case name</label>' +
      '<input id="fresh-name" type="text" maxlength="200"></div>' +
      '<div class="field"><label for="pick-type">Recording type</label>' +
      '<select id="pick-type"><option value="">No type</option>' +
      types.map(function (one) {
        return '<option value="' + escaped(one) + '">' + escaped(one) + "</option>";
      }).join("") +
      "</select></div>" +
      '<div class="field"><label for="pick-description">Description, if you want one</label>' +
      '<input id="pick-description" type="text" maxlength="2000" ' +
      'placeholder="You can skip this"></div>' +
      '<p class="notice">Nothing ever moves back out of a case. The only way ' +
      "out is to delete it.</p>" +
      '<div class="row"><span class="grow"></span>' +
      '<button type="button" class="btn ghost" data-shut>Cancel</button>' +
      '<button type="button" class="btn primary" id="do-move">Move</button></div>' +
      "</div>";
    document.body.appendChild(background);

    var which = background.querySelector("#pick-case");
    var freshField = background.querySelector("#fresh-name-field");
    var fresh = background.querySelector("#fresh-name");

    // With no case to move into, the box opens ready to make one.
    if (!choices.length) {
      which.value = "";
      show(freshField, true);
    }
    which.addEventListener("change", function () {
      show(freshField, which.value === "");
      if (which.value === "") { fresh.focus(); }
    });

    function shut() { background.remove(); }
    Array.prototype.forEach.call(
      background.querySelectorAll("[data-shut]"),
      function (one) { one.addEventListener("click", shut); }
    );
    background.addEventListener("click", function (event) {
      if (event.target === background) { shut(); }
    });

    background.querySelector("#do-move").addEventListener("click", function () {
      var go = this;
      go.disabled = true;

      var chosen = which.value;
      var thenMove = chosen
        ? Promise.resolve(chosen)
        : post("/cases/new", { name: fresh.value.trim() }).then(function (made) {
            if (!made.ok) { throw new Error(made.said.why || "no case"); }
            return made.said.id;
          });

      thenMove
        .then(function (into) {
          return post("/recording/" + recordingId + "/move", {
            case: into,
            recording_type: background.querySelector("#pick-type").value,
            description: background.querySelector("#pick-description").value
          });
        })
        .then(function (answer) {
          if (!answer.ok) {
            go.disabled = false;
            UI.toast(answer.said.why || "That could not be moved.", { problem: true, icon: "warning" });
            return;
          }
          window.location = answer.said.where;
        })
        .catch(function (trouble) {
          go.disabled = false;
          UI.toast(trouble.message === "no case" ? "That case could not be made." : "That could not be moved.",
            { problem: true, icon: "warning" });
        });
    });
  }

  document.addEventListener("click", function (event) {
    var move = event.target.closest(".move");
    if (!move) { return; }
    picker(move.dataset.recording, move.dataset.title, caseId);
  });

  // Ask for it now (Phase 4 chapter 5): a button that carries data-prompt
  // opens one box for the optional line of why, then submits its form with
  // the line in a hidden field; Cancel submits nothing.
  Array.prototype.forEach.call(document.querySelectorAll("button[data-prompt]"), function (button) {
    button.addEventListener("click", function (event) {
      event.preventDefault();
      var form = button.form;
      if (!form) { return; }
      // The app's own box (ui.js); without it the request goes with no line.
      var asked = window.UI && window.UI.prompt
        ? window.UI.prompt({ title: button.dataset.promptTitle, text: button.dataset.prompt, ok: button.dataset.promptOk, value: "" })
        : Promise.resolve("");
      asked.then(function (line) {
        if (line === null || line === undefined || line === false) { return; }
        var field = document.createElement("input");
        field.type = "hidden";
        field.name = button.dataset.promptName || "why";
        field.value = String(line).slice(0, 200);
        form.appendChild(field);
        var action = document.createElement("input");
        action.type = "hidden";
        action.name = "action";
        action.value = button.value;
        form.appendChild(action);
        form.submit();
      });
    });
  });

  // The recordings' state while a video is being prepared (Phase 4 chapter
  // 7, v1.53.2): the page fetches itself every fifteen seconds and swaps
  // the State and Prepared cells of each row, and the line above the table,
  // until nothing is preparing. The rows themselves stay, so their handlers
  // do; nothing is polled once every video is prepared.
  var recordings = document.getElementById("recordings");
  if (recordings && window.fetch && window.DOMParser) {
    var EVERY = 15000;
    function preparing() {
      return Array.prototype.some.call(
        recordings.querySelectorAll("td.prepared .pill.warn"),
        function (pill) { return /^(Enriching now|Preparing|Queued)/.test(pill.textContent.trim()); }
      );
    }
    function swap(fresh) {
      Array.prototype.forEach.call(recordings.querySelectorAll("tr.pick[data-recording]"), function (row) {
        var other = fresh.querySelector('tr.pick[data-recording="' + row.dataset.recording + '"]');
        if (!other) { return; }
        ["state", "prepared"].forEach(function (name) {
          var mine = row.querySelector("td." + name);
          var theirs = other.querySelector("td." + name);
          if (mine && theirs && mine.innerHTML !== theirs.innerHTML) { mine.innerHTML = theirs.innerHTML; }
        });
      });
      var line = document.getElementById("prepare-line");
      var newLine = fresh.getElementById("prepare-line");
      if (line && !newLine) { line.remove(); }
      else if (line && newLine) { line.innerHTML = newLine.innerHTML; }
      else if (!line && newLine) { recordings.parentNode.parentNode.insertBefore(newLine, recordings.parentNode); }
      // The dashboard line (Phase 7 chapter 3) moves with the rows.
      var dash = document.getElementById("dashboard-line");
      var newDash = fresh.getElementById("dashboard-line");
      if (dash && newDash) { dash.innerHTML = newDash.innerHTML; dash.hidden = newDash.hidden; }
      // One reading (Phase 9 chapter 6) moves with them: a recording that
      // lands counts from then on.
      var reading = document.getElementById("one-reading");
      var newReading = fresh.getElementById("one-reading");
      if (reading && newReading) { reading.innerHTML = newReading.innerHTML; reading.className = newReading.className; }
    }
    function tick() {
      if (!preparing()) { return; }
      if (document.hidden) { window.setTimeout(tick, EVERY); return; }
      fetch(window.location.pathname, { credentials: "same-origin", headers: { "Accept": "text/html" } })
        .then(function (answer) { return answer.ok ? answer.text() : ""; })
        .then(function (html) {
          if (html) { swap(new DOMParser().parseFromString(html, "text/html")); }
        })
        .catch(function () { /* the next tick tries again */ })
        .then(function () { window.setTimeout(tick, EVERY); });
    }
    window.setTimeout(tick, EVERY);

    // The English on its way (Phase 1 chapter 7, v1.256.0): while a row's
    // English is queued or being written, the page asks every five seconds
    // for the percentage and the count of lines and moves the pill and the
    // bar in place. A row that starts or finishes meanwhile is drawn again
    // from the page itself, once, so its last word is the server's. Nothing
    // is asked once no row's English is on its way.
    var ENGLISH_EVERY = 5000;
    var englishUrl = recordings.dataset.englishUrl;
    function englishRows() {
      return Array.prototype.filter.call(
        recordings.querySelectorAll("tr.pick[data-recording]"),
        function (row) { return !!row.querySelector("td.state .english-count"); }
      );
    }
    function showEnglish(row, told) {
      var cell = row.querySelector("td.state");
      var pill = cell.querySelector(".pill");
      var count = cell.querySelector(".english-count");
      var bar = cell.querySelector(".english-bar");
      if (pill) { pill.textContent = told.words; pill.className = "pill " + (told.tone || ""); }
      if (told.working && !bar) {
        bar = document.createElement("span");
        bar.className = "english-bar";
        bar.appendChild(document.createElement("i"));
        count.parentNode.insertBefore(bar, count);
      }
      if (bar) {
        bar.hidden = !told.working;
        bar.firstChild.style.width = (told.percent || 0) + "%";
      }
      if (count) { count.textContent = told.count || ""; }
    }
    function refetch() {
      return fetch(window.location.pathname + window.location.search, { credentials: "same-origin", headers: { "Accept": "text/html" } })
        .then(function (answer) { return answer.ok ? answer.text() : ""; })
        .then(function (html) {
          if (html) { swap(new DOMParser().parseFromString(html, "text/html")); }
        });
    }
    function englishTick() {
      var rows = englishRows();
      if (!englishUrl) { return; }
      // No row on its way: nothing is asked of the server, and the table
      // is looked at again in case the other loop drew one in.
      if (!rows.length || document.hidden) { window.setTimeout(englishTick, ENGLISH_EVERY); return; }
      fetch(englishUrl, { credentials: "same-origin", headers: { "Accept": "application/json" } })
        .then(function (answer) { return answer.ok ? answer.json() : null; })
        .then(function (body) {
          if (!body || !body.rows) { return null; }
          var shown = {};
          var changed = false;
          rows.forEach(function (row) {
            var told = body.rows[row.dataset.recording];
            shown[row.dataset.recording] = true;
            if (told) { showEnglish(row, told); } else { changed = true; }
          });
          Object.keys(body.rows).forEach(function (id) { if (!shown[id]) { changed = true; } });
          return changed ? refetch() : null;
        })
        .catch(function () { /* the next tick tries again */ })
        .then(function () { window.setTimeout(englishTick, ENGLISH_EVERY); });
    }
    window.setTimeout(englishTick, ENGLISH_EVERY);
  }
}());

// The New incident dialog of Phase 6 chapter 1 left the case page in
// v1.201.0: the Incidents tab's strip is New incident (Phase 12 chapter 8),
// and the Map tab's circle has its own box (map.js).

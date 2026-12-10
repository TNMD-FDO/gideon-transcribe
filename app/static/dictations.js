// The Dictations page: write the memo, send to a colleague, take it back,
// delete. Add to a case is the Move to case picker from cases.js.

(function () {
  "use strict";

  var page = document.getElementById("dictations");
  if (!page) { return; }

  function cookie(name) {
    var found = document.cookie.match("(^|;)\\s*" + name + "\\s*=\\s*([^;]+)");
    return found ? found.pop() : "";
  }

  function post(url, body) {
    return fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-CSRFToken": cookie("csrftoken") },
      body: JSON.stringify(body || {})
    }).then(function (answer) {
      return answer.json().then(function (said) { return { ok: answer.ok, said: said }; });
    });
  }

  function escaped(text) {
    return String(text === undefined || text === null ? "" : text)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;").replace(/'/g, "&#39;");
  }

  // Rows still on their way, or writing a memo, ask where they stand. The
  // page is reloaded once the row has reached an end it was not already at
  // when the page was drawn; a row drawn at an end is never asked, and one
  // that answers with the state it started in is left alone, so a failed
  // recording does not reload the page every four seconds for ever.
  function watch(recordingId, cell, ended, startedAt) {
    var tries = 0;
    var timer = window.setInterval(function () {
      // A hidden tab skips its turn (v1.134.0); the next one asks.
      if (!window.UI.pollingAllowed()) { return; }
      tries += 1;
      fetch("/dictation/" + recordingId + "/state", { cache: "no-store" })
        .then(function (answer) { return answer.json(); })
        .then(function (said) {
          var now = ended(said);
          if (now && now !== startedAt) { window.clearInterval(timer); window.location.reload(); return; }
          if (now) { window.clearInterval(timer); return; }
          if (cell && said.says) { cell.textContent = said.says; }
          expectationLine(recordingId, said);
          if (tries > 900) { window.clearInterval(timer); }
        })
        .catch(function () {});
    }, 4000);
  }

  // The time expectation under the Writing pill (v1.95.0): drawn from the
  // poll's answer, and its count ticks in place between polls.
  function expectationLine(recordingId, said) {
    var cell = document.querySelector("tr[data-recording='" + recordingId + "'] .memo-cell");
    var E = said.memo_expectation;
    if (!cell || !window.Expectation) { return; }
    var box = cell.querySelector(".expect");
    if (!E || !E.words || (said.memo !== "queued" && said.memo !== "running")) {
      if (box) { box.remove(); }
      return;
    }
    if (box && box.dataset.started === (E.started_at || "")) { return; }
    if (box) { box.remove(); }
    cell.insertAdjacentHTML("beforeend", window.Expectation.html({ step: "", state: said.memo, expectation: E, inline: false }));
  }

  document.querySelectorAll("tr[data-recording] .queue-line").forEach(function (line) {
    var row = line.closest("tr");
    var startedAt = line.dataset.state || "";
    if (startedAt === "ready" || startedAt === "failed") { return; }
    watch(row.dataset.recording, line, function (said) {
      return said.state === "ready" || said.state === "failed" ? said.state : "";
    }, startedAt);
  });
  document.querySelectorAll(".memo-cell .pill.warn").forEach(function (pill) {
    var row = pill.closest("tr");
    watch(row.dataset.recording, null, function (said) {
      return said.memo === "done" || said.memo === "failed" ? said.memo : "";
    }, "");
  });

  // A recording still waiting to go by itself (v1.264.0) is asked too, so the
  // row changes when it has gone, or could not.
  document.querySelectorAll(".sent-cell .send-waiting").forEach(function (line) {
    var row = line.closest("tr");
    watch(row.dataset.recording, null, function (said) {
      return said.sending === "waiting" ? "" : (said.sending || "gone");
    }, "waiting");
  });

  // Play: one player for the page; a row's button starts its recording and
  // stops any other. The same button pauses it.
  var player = document.getElementById("row-player");
  var playing = null;
  function stopPlaying() {
    if (!player) { return; }
    player.pause();
    if (playing) { playing.classList.remove("on"); playing.setAttribute("aria-label", playing.getAttribute("aria-label").replace(/^Pause/, "Play")); }
    playing = null;
  }
  if (player) {
    player.addEventListener("ended", stopPlaying);
    player.addEventListener("pause", function () { if (player.ended || player.currentTime === 0) { stopPlaying(); } });
  }

  page.addEventListener("click", function (event) {
    var play = event.target.closest(".play-row");
    if (play && player) {
      if (playing === play) { stopPlaying(); return; }
      stopPlaying();
      player.src = play.dataset.src;
      player.hidden = false;
      player.controls = true;
      var row = play.closest("tr");
      var cell = row.querySelector(".play-cell");
      cell.appendChild(player);
      player.play().catch(function () {});
      playing = play;
      play.classList.add("on");
      play.setAttribute("aria-label", play.getAttribute("aria-label").replace(/^Play/, "Pause"));
      return;
    }

    var write = event.target.closest(".write-memo");
    if (write) {
      write.disabled = true;
      post("/dictation/" + write.dataset.recording + "/memo").then(function (answer) {
        if (!answer.ok) {
          write.disabled = false;
          UI.toast(answer.said.why || "That could not be started.", { problem: true, icon: "warning" });
          return;
        }
        var cell = write.closest(".memo-cell");
        cell.innerHTML = "<span class='pill warn'>Writing</span>";
        watch(write.dataset.recording, null, function (said) { return said.memo === "done" || said.memo === "failed"; });
        fetch("/dictation/" + write.dataset.recording + "/state", { cache: "no-store" })
          .then(function (answer) { return answer.json(); })
          .then(function (said) { expectationLine(write.dataset.recording, said); })
          .catch(function () {});
      });
      return;
    }

    var send = event.target.closest(".send-to");
    if (send) { sendTo(send.dataset.recording, send.dataset.title); return; }

    // Do not send, while it waits; Got it, once it could not be sent: either
    // way nothing more goes by itself for this recording (v1.264.0).
    var hold = event.target.closest(".hold-send");
    if (hold) {
      hold.disabled = true;
      post("/dictation/" + hold.dataset.recording + "/hold").then(function (answer) {
        if (!answer.ok) {
          hold.disabled = false;
          UI.toast("That could not be done.", { problem: true, icon: "warning" });
          return;
        }
        if (!hold.dataset.seen) { UI.toast("It will not be sent to " + hold.dataset.name + ". It stays with you.", { icon: "ok" }); }
        window.setTimeout(function () { window.location.reload(); }, hold.dataset.seen ? 0 : 1200);
      });
      return;
    }

    var back = event.target.closest(".take-back");
    if (back) {
      UI.confirm({
        title: "Take this recording back from " + back.dataset.name + "?",
        body: "It leaves their My recordings page. Nothing is mailed.",
        ok: "Take back",
        cancel: "Keep it",
        danger: true
      }).then(function (yes) {
        if (!yes) { return; }
        post("/dictation/" + back.dataset.recording + "/take-back", { share: back.dataset.share }).then(function (answer) {
          if (answer.ok) { back.parentNode.remove(); }
          else { UI.toast("That could not be taken back.", { problem: true, icon: "warning" }); }
        });
      });
      return;
    }

    // Folders (v1.266.0): New folder, Rename, Remove the folder. A name the
    // server refuses is said in its own words; nothing here deletes anything.
    var folderMade = function (answer) {
      if (!answer) { return; }
      if (answer.ok) { window.location.reload(); return; }
      UI.alert({ title: "That did not work", body: answer.said.why || "Try again." });
    };
    if (event.target.closest("#new-folder")) {
      UI.prompt({
        title: "New folder",
        body: "Yours alone. A folder only sorts your recordings here; it does not change how long they are kept.",
        placeholder: "The folder's name",
        ok: "Add"
      }).then(function (typed) {
        return typed === null ? null : post("/dictation/folders/new", { name: typed });
      }).then(folderMade);
      return;
    }
    var renameFolder = event.target.closest(".rename-folder");
    if (renameFolder) {
      UI.prompt({
        title: "Rename the folder",
        value: renameFolder.dataset.name,
        ok: "Rename"
      }).then(function (typed) {
        return typed === null ? null : post("/dictation/folders/" + renameFolder.dataset.folder + "/rename", { name: typed });
      }).then(folderMade);
      return;
    }
    var removeFolder = event.target.closest(".remove-folder");
    if (removeFolder) {
      var holds = parseInt(removeFolder.dataset.holds, 10) || 0;
      UI.confirm({
        title: "Remove the folder " + removeFolder.dataset.name + "?",
        body: [
          holds
            ? (holds === 1 ? "Its 1 recording stays" : "Its " + holds + " recordings stay") + ", in no folder."
            : "It is empty.",
          "Nothing is deleted."
        ],
        ok: "Remove the folder"
      }).then(function (yes) {
        return yes ? post("/dictation/folders/" + removeFolder.dataset.folder + "/remove") : null;
      }).then(folderMade);
      return;
    }

    var remove = event.target.closest(".delete-dictation");
    if (remove) {
      UI.confirm({
        title: "Delete the recording " + remove.dataset.title + "?",
        body: ["The recording, its transcript, and its memo or summary go for good.", "Anyone you sent it to loses it too."],
        ok: "Delete",
        cancel: "Keep it",
        danger: true
      }).then(function (yes) {
        if (!yes) { return; }
        post("/recording/" + remove.dataset.recording + "/delete").then(function (answer) {
          if (answer.ok) { window.location.reload(); }
          else { UI.toast("That could not be deleted.", { problem: true, icon: "warning" }); }
        });
      });
    }
  });

  // Send to: one prompt over the colleagues who may be sent this, with the
  // fixed words above the field so the person reads what they are agreeing to.
  var list = document.createElement("datalist");
  list.id = "dictation-colleagues";
  document.body.appendChild(list);

  function sendTo(recordingId, title) {
    fetch("/dictation/" + recordingId + "/who")
      .then(function (answer) { return answer.json(); })
      .then(function (said) {
        var people = said.people || [];
        list.innerHTML = "";
        people.forEach(function (one) {
          var option = document.createElement("option");
          option.value = one.username;
          option.label = one.name === one.username ? one.name : one.name + " (" + one.username + ")";
          list.appendChild(option);
        });
        if (!people.length) {
          return UI.alert({ title: "Send " + title, body: "Nobody can be sent this yet. A colleague appears here once they have signed in to the app." });
        }
        return UI.prompt({
          title: "Send " + title + " to a colleague",
          body: page.dataset.sendWords.split(". ").map(function (line, i, all) { return i < all.length - 1 ? line + "." : line; }),
          placeholder: "A colleague's name or username",
          list: "dictation-colleagues",
          ok: "Send"
        }).then(function (who) {
          if (!who) { return; }
          post("/dictation/" + recordingId + "/send", { who: who }).then(function (answer) {
            if (!answer.ok) {
              UI.toast(answer.said.why || "That could not be sent.", { problem: true, icon: "warning" });
              return;
            }
            var cell = document.querySelector("tr[data-recording='" + recordingId + "'] .sent-cell");
            if (cell) {
              var nobody = cell.querySelector(".muted");
              if (nobody && nobody.textContent === "nobody yet") { nobody.remove(); }
              var line = document.createElement("div");
              line.className = "row";
              line.style.gap = "6px";
              line.innerHTML = "<span>" + escaped(answer.said.share.name) + (answer.said.share.attached ? " <span class='muted'>(memo attached)</span>" : "") + "</span>" +
                "<button type='button' class='ghost tiny take-back' data-recording='" + recordingId + "' data-share='" + answer.said.share.id + "' data-name='" + escaped(answer.said.share.name) + "'>Take back</button>";
              cell.appendChild(line);
            }
            UI.toast("Sent to " + answer.said.share.name + ".", { icon: "ok" });
          });
        });
      });
  }
  // The box on a row moves that recording to another folder, or to none.
  page.addEventListener("change", function (event) {
    var pick = event.target.closest("select.folder-of");
    if (!pick) { return; }
    post("/dictation/" + pick.dataset.recording + "/folder", { folder: pick.value }).then(function (answer) {
      if (answer.ok) { window.location.reload(); return; }
      UI.alert({ title: "That did not work", body: answer.said.why || "Try again." }).then(function () { window.location.reload(); });
    });
  });
})();

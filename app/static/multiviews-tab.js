// The Multiviews page of a Case's Clips tab (Phase 13 chapter 14): Rename
// and Delete on a card. Opening one, and starting a new one, are plain links.
(function () {
  "use strict";

  var cards = document.getElementById("mv-cards");
  if (!cards) { return; }

  function cookie(name) {
    var found = document.cookie.match("(^|;)\\s*" + name + "\\s*=\\s*([^;]+)");
    return found ? found.pop() : "";
  }
  function post(url, body) {
    var headers = { "X-CSRFToken": cookie("csrftoken") };
    if (body) { headers["Content-Type"] = "application/json"; }
    return fetch(url, { method: "POST", headers: headers, body: body ? JSON.stringify(body) : undefined });
  }
  function refused(answer, otherwise) {
    answer.json().then(function (said) { UI.toast(said.error || otherwise, { problem: true, icon: "warning" }); })
      .catch(function () { UI.toast(otherwise, { problem: true, icon: "warning" }); });
  }
  function silent() { UI.toast("The app did not answer. Try again.", { problem: true, icon: "warning" }); }

  cards.addEventListener("click", function (event) {
    var card = event.target.closest(".mv-card[data-id]");
    var form;
    if (!card) { return; }
    form = card.querySelector(".mv-rename-form");
    if (event.target.closest(".mv-rename")) {
      form.hidden = false;
      form.querySelector("input").focus();
      form.querySelector("input").select();
      return;
    }
    if (event.target.closest(".mv-rename-cancel")) {
      form.hidden = true;
      form.querySelector("input").value = card.dataset.name;
      return;
    }
    if (event.target.closest(".mv-delete")) {
      UI.confirm({
        title: "Delete this multiview?",
        body: card.dataset.name + " goes. The clips cut from it stay as they are, and so does every video.",
        ok: "Delete multiview",
        danger: true
      }).then(function (yes) {
        if (!yes) { return; }
        post("/multiview/" + card.dataset.id + "/delete").then(function (answer) {
          if (answer.ok) { window.location.reload(); return; }
          refused(answer, "The multiview could not be deleted.");
        }).catch(silent);
      });
    }
  });

  cards.addEventListener("submit", function (event) {
    var form = event.target.closest(".mv-rename-form");
    var card = form && form.closest(".mv-card");
    var name;
    if (!form) { return; }
    event.preventDefault();
    name = form.querySelector("input").value.trim();
    if (!name) { UI.toast("Give it a name.", { problem: true, icon: "warning" }); return; }
    post(cards.dataset.act, { "do": "rename", id: card.dataset.id, name: name }).then(function (answer) {
      if (!answer.ok) { refused(answer, "The name was not changed."); return; }
      answer.json().then(function (said) {
        card.dataset.name = said.state.name;
        card.querySelector(".mv-card-name").textContent = said.state.name;
        form.querySelector("input").value = said.state.name;
        form.hidden = true;
      });
    }).catch(silent);
  });
}());

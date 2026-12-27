// The Endpoints page (Phase 13 chapter 17, the drawing
// phase-1-panel-endpoints.html): one Service's details fetched into the pane
// when its line is pressed, so the list keeps its place; the Add a service
// form opened in the same pane; and the two Copy buttons (the address, and a
// key on the one page that shows it). Without this script a Service's name
// is still a link that opens the page on its details, and Add a service a
// link that opens the page on the form.
(function () {
  "use strict";

  var pane = document.getElementById("ep-side");
  if (!pane) { return; }

  var list = document.getElementById("ep-list");
  var rows = list ? Array.prototype.slice.call(list.tBodies[0].rows) : [];
  var hint = document.getElementById("ep-hint");
  var details = document.getElementById("ep-details");
  var add = document.getElementById("ep-add");
  var key = document.getElementById("ep-key");
  var asked = 0;

  function address(query) {
    if (window.history && window.history.replaceState) {
      window.history.replaceState(null, "", window.location.pathname + query);
    }
  }

  function show(which, row) {
    // A key on the page stays until Done is pressed: it is shown only once.
    if (key) { return; }
    details.hidden = which !== "details";
    add.hidden = which !== "add";
    hint.hidden = which !== "";
    pane.classList.toggle("open", which !== "");
    pane.scrollTop = 0;
    rows.forEach(function (one) { one.classList.toggle("on", one === row); });
  }

  function focusHead(inside) {
    var head = inside.querySelector("h2");
    if (head) { head.focus({ preventScroll: true }); }
  }

  function open(row) {
    var link = row.querySelector("a.who");
    var mine = asked += 1;
    window.fetch(row.getAttribute("data-details"), { credentials: "same-origin" })
      .then(function (answer) {
        if (!answer.ok || answer.redirected) { throw new Error("not the details"); }
        return answer.text();
      })
      .then(function (markup) {
        // Another line was pressed while this one was on its way.
        if (mine !== asked) { return; }
        // Anything but the details (a sign-in page, say) is not put in the pane.
        if (markup.indexOf("data-service-details=") < 0) { throw new Error("not the details"); }
        details.innerHTML = markup;
        show("details", row);
        address("?service=" + encodeURIComponent(row.getAttribute("data-service")));
        focusHead(details);
      })
      .catch(function () {
        if (mine === asked) { window.location.href = link.href; }
      });
  }

  function close() {
    asked += 1;
    show("");
    address("");
  }

  function copy(button) {
    var from = document.getElementById(button.getAttribute("data-copy"));
    var words = from ? from.textContent.trim() : "";
    var was = button.textContent;
    function said(what) {
      button.textContent = what;
      window.setTimeout(function () { button.textContent = was; }, 2000);
    }
    function select() {
      // No clipboard here: the words are selected, to be copied by hand.
      var range = document.createRange();
      range.selectNodeContents(from);
      var chosen = window.getSelection();
      chosen.removeAllRanges();
      chosen.addRange(range);
      said("Selected: press Ctrl and C");
    }
    if (!words) { return; }
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(words).then(function () { said("Copied"); }, select);
    } else { select(); }
  }

  document.addEventListener("click", function (event) {
    if (event.defaultPrevented) { return; }
    var at = event.target.closest("[data-copy], [data-pane-close], #ep-add-open, #ep-list tbody tr");
    if (!at) { return; }
    if (at.hasAttribute("data-copy")) {
      copy(at);
    } else if (key) {
      // With a key on the page every other press is left to its link.
      return;
    } else if (at.hasAttribute("data-pane-close")) {
      event.preventDefault();
      close();
    } else if (at.id === "ep-add-open") {
      event.preventDefault();
      asked += 1;
      show("add");
      address("?add=1");
      var first = add.querySelector("input[name=name]");
      if (first) { first.focus({ preventScroll: true }); }
    } else {
      // A line. A press that asks for a new tab or window is left to the link.
      if (event.ctrlKey || event.metaKey || event.shiftKey || event.button) { return; }
      event.preventDefault();
      open(at);
    }
  });

  document.addEventListener("keydown", function (event) {
    if (event.key !== "Escape" || key || !pane.classList.contains("open")) { return; }
    // A question in front (Remove? Turn off?) takes the key first.
    if (document.querySelector("dialog[open]")) { return; }
    close();
  });

  var on = list ? list.querySelector("tbody tr.on") : null;
  if (on) { on.scrollIntoView({ block: "nearest" }); }
}());

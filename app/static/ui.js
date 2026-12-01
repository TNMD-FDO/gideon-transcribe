// The small shared pieces every page uses: in-app dialogs in place of the
// browser's own pop-ups, a toast for the quiet confirmations, forms and buttons
// that ask before they act, and first-time hints a person can dismiss. Loaded
// on every page before the page's own script, so window.UI is always there.

(function () {
  "use strict";

  function el(tag, className, text) {
    var node = document.createElement(tag);
    if (className) { node.className = className; }
    if (text !== undefined) { node.textContent = text; }
    return node;
  }

  function icon(name) {
    return "<svg class='i' aria-hidden='true' focusable='false'><use href='#i-" + name + "'></use></svg>";
  }

  // Dialogs -----------------------------------------------------------------------
  //
  // One <dialog>, made on first use and reused. A confirm has a plain title,
  // one sentence of consequence, the safe choice first and the action last;
  // a destructive action is red. A prompt adds a field. Each returns a
  // promise: true or false for confirm, the text or null for prompt.

  var dialog = null;
  var settle = null;

  function theDialog() {
    if (dialog) { return dialog; }
    dialog = el("dialog", "ui-dialog");
    dialog.innerHTML =
      "<form method='dialog' class='ui-dialog-form'>" +
        "<h2 class='ui-dialog-title'></h2>" +
        "<div class='ui-dialog-body'></div>" +
        "<div class='ui-dialog-field' hidden><input type='text' class='ui-dialog-input' maxlength='200' autocomplete='off'></div>" +
        "<label class='ui-dialog-check row' hidden><input type='checkbox' class='ui-dialog-tick'> <span class='ui-dialog-check-label'></span></label>" +
        "<div class='ui-dialog-choices' hidden></div>" +
        "<div class='ui-dialog-choices' hidden></div>" +
        "<div class='ui-dialog-buttons'>" +
          "<button type='button' class='ui-cancel'>Cancel</button>" +
          "<button type='button' class='ui-also' hidden></button>" +
          "<button type='submit' class='primary ui-ok'>OK</button>" +
        "</div>" +
      "</form>";
    document.body.appendChild(dialog);
    var form = dialog.querySelector("form");
    dialog.querySelector(".ui-cancel").addEventListener("click", function () { dialog.close("cancel"); });
    dialog.querySelector(".ui-also").addEventListener("click", function () { dialog.close("also"); });
    form.addEventListener("submit", function (event) { event.preventDefault(); dialog.close("ok"); });
    dialog.addEventListener("cancel", function (event) { event.preventDefault(); dialog.close("cancel"); });
    dialog.addEventListener("close", function () {
      var done = settle;
      settle = null;
      // A question with a middle way (options.also) answers "also" for it.
      if (done) { done(dialog.returnValue === "also" ? "also" : dialog.returnValue === "ok"); }
    });
    return dialog;
  }

  function open(options, withField) {
    var box = theDialog();
    box.querySelector(".ui-dialog-title").textContent = options.title || "";
    var body = box.querySelector(".ui-dialog-body");
    body.textContent = "";
    var lines = Array.isArray(options.body) ? options.body : (options.body ? [options.body] : []);
    lines.forEach(function (line) { body.appendChild(el("p", null, line)); });
    body.hidden = !lines.length;
    var field = box.querySelector(".ui-dialog-field");
    var input = box.querySelector(".ui-dialog-input");
    field.hidden = !withField;
    if (withField) {
      input.value = options.value || "";
      input.placeholder = options.placeholder || "";
      if (options.list) { input.setAttribute("list", options.list); } else { input.removeAttribute("list"); }
    }
    // One tick under the words, when the question carries a choice (Process
    // again's Tell the speakers apart): the answer is then {ok, checked}.
    var check = box.querySelector(".ui-dialog-check");
    var tick = box.querySelector(".ui-dialog-tick");
    check.hidden = !options.check;
    if (options.check) {
      tick.checked = !!options.check.checked;
      box.querySelector(".ui-dialog-check-label").textContent = options.check.label || "";
    }
    var ok = box.querySelector(".ui-ok");
    var cancel = box.querySelector(".ui-cancel");
    ok.textContent = options.ok || "OK";
    ok.disabled = false;
    cancel.textContent = options.cancel || "Cancel";
    cancel.hidden = options.cancel === false;
    // A third button between the two, for a gentler way to do the same thing
    // (Start maintenance now's "Give them 5 minutes").
    var also = box.querySelector(".ui-also");
    also.hidden = !options.also;
    also.textContent = options.also || "";
    ok.className = "ui-ok " + (options.danger ? "danger primary" : "primary");
    box.classList.toggle("danger", !!options.danger);
    // Tick boxes under the words (v1.157.0, the Admin's Keep for a unit):
    // options.choices is [{value, label, checked, why}], the OK button
    // counts the ticks ("Keep for {n} unit{s}") and the answer is then
    // {ok, chosen: [values]}.
    var choices = box.querySelector(".ui-dialog-choices");
    choices.textContent = "";
    choices.hidden = !options.choices;
    if (options.choices) {
      options.choices.forEach(function (one) {
        var label = el("label", "choice");
        var box1 = document.createElement("input");
        box1.type = "checkbox";
        box1.value = one.value;
        box1.checked = !!one.checked;
        label.appendChild(box1);
        label.appendChild(el("span", null, one.label || one.value));
        if (one.why) { label.appendChild(el("span", "why", one.why)); }
        choices.appendChild(label);
      });
      var count = function () {
        var n = 0;
        Array.prototype.forEach.call(choices.querySelectorAll("label"), function (label) {
          var on = label.querySelector("input").checked;
          label.classList.toggle("on", on);
          if (on) { n += 1; }
        });
        ok.disabled = !n;
        ok.textContent = (options.ok || "OK").replace("{n}", n).replace("{s}", n === 1 ? "" : "s");
      };
      choices.onchange = count;
      count();
    } else {
      choices.onchange = null;
    }
    return new Promise(function (resolve) {
      settle = options.check
        ? function (yes) { resolve({ ok: yes, checked: tick.checked }); }
        : options.choices
          ? function (yes) {
              var chosen = [];
              Array.prototype.forEach.call(choices.querySelectorAll("input:checked"), function (one) { chosen.push(one.value); });
              resolve({ ok: yes, chosen: chosen });
            }
          : resolve;
      box.showModal();
      // The safe choice has the focus for a destructive question; the field
      // for a prompt; the action otherwise.
      if (withField) { input.focus(); input.select(); }
      else if (options.danger && !cancel.hidden) { cancel.focus(); }
      else { ok.focus(); }
    });
  }

  function confirm(options) {
    if (typeof options === "string") { options = { body: options }; }
    return open(options, false);
  }

  function prompt(options) {
    return open(options, true).then(function (yes) {
      if (!yes) { return null; }
      return theDialog().querySelector(".ui-dialog-input").value.trim();
    });
  }

  function alert(options) {
    if (typeof options === "string") { options = { body: options }; }
    options.cancel = false;
    options.ok = options.ok || "OK";
    return open(options, false).then(function () { return undefined; });
  }

  // Toast -------------------------------------------------------------------------

  var toast = null;
  var toastTimer = null;

  function showToast(text, options) {
    options = options || {};
    if (!toast) {
      toast = el("div", "ui-toast");
      toast.setAttribute("role", "status");
      toast.setAttribute("aria-live", "polite");
      document.body.appendChild(toast);
    }
    toast.innerHTML = icon(options.icon || "done") + "<span></span>";
    toast.querySelector("span").textContent = text;
    toast.classList.toggle("problem", !!options.problem);
    toast.classList.add("on");
    window.clearTimeout(toastTimer);
    toastTimer = window.setTimeout(function () { toast.classList.remove("on"); }, options.for || 2200);
  }

  // Forms and buttons that ask first ---------------------------------------------------
  //
  // <form data-confirm="Delete this?" data-confirm-title="..." data-confirm-ok="Delete"
  //       data-danger> asks in the dialog and submits only on yes; a <button> with
  // the same attributes asks before its form is submitted with that button.

  function asks(node) {
    var choices = null;
    if (node.dataset.confirmChoices) {
      try { choices = JSON.parse(node.dataset.confirmChoices); } catch (ignored) { choices = null; }
    }
    return {
      title: node.dataset.confirmTitle || "",
      body: node.dataset.confirm,
      ok: node.dataset.confirmOk || "OK",
      cancel: node.dataset.confirmCancel || "Cancel",
      danger: node.hasAttribute("data-danger"),
      choices: choices
    };
  }

  // A form with data-confirm-choices (JSON, [{value, label, checked, why}])
  // asks with tick boxes and posts each tick as a hidden field named by
  // data-confirm-choice-name ("unit" when unsaid).
  document.addEventListener("submit", function (event) {
    var form = event.target;
    if (!(form instanceof HTMLFormElement) || !form.dataset.confirm || form.dataset.confirmed) { return; }
    event.preventDefault();
    var submitter = event.submitter;
    confirm(asks(form)).then(function (answer) {
      var yes = answer && typeof answer === "object" ? answer.ok : answer;
      if (!yes) { return; }
      if (answer && answer.chosen) {
        Array.prototype.forEach.call(form.querySelectorAll("input[data-chosen]"), function (old) { old.remove(); });
        answer.chosen.forEach(function (value) {
          var field = document.createElement("input");
          field.type = "hidden";
          field.name = form.dataset.confirmChoiceName || "unit";
          field.value = value;
          field.setAttribute("data-chosen", "");
          form.appendChild(field);
        });
      }
      form.dataset.confirmed = "yes";
      if (submitter && form.requestSubmit) { form.requestSubmit(submitter); }
      else if (form.requestSubmit) { form.requestSubmit(); }
      else { form.submit(); }
    });
  }, true);

  document.addEventListener("click", function (event) {
    var button = event.target.closest("button[data-confirm], a[data-confirm]");
    if (!button || button.dataset.confirmed) { return; }
    event.preventDefault();
    confirm(asks(button)).then(function (yes) {
      if (!yes) { return; }
      button.dataset.confirmed = "yes";
      if (button.tagName === "A") { window.location.href = button.href; return; }
      var form = button.form;
      if (form && form.requestSubmit) { form.requestSubmit(button); }
      else if (form) { form.submit(); }
      else { button.click(); }
      delete button.dataset.confirmed;
    });
  }, true);

  // First-time hints --------------------------------------------------------------------
  //
  // <div class="hint" data-hint="speakers">... <button class="dismiss">Got it</button></div>
  // stays until dismissed, and the choice is remembered in this browser.

  function hintKey(name) { return "hint-" + name; }

  function showHints() {
    Array.prototype.forEach.call(document.querySelectorAll(".hint[data-hint]"), function (hint) {
      var seen = false;
      try { seen = window.localStorage.getItem(hintKey(hint.dataset.hint)) === "seen"; } catch (ignored) { /* shown every time */ }
      hint.hidden = seen;
    });
  }

  document.addEventListener("click", function (event) {
    var dismiss = event.target.closest(".hint .dismiss");
    if (!dismiss) { return; }
    var hint = dismiss.closest(".hint");
    hint.hidden = true;
    try { window.localStorage.setItem(hintKey(hint.dataset.hint), "seen"); } catch (ignored) { /* forgotten on reload */ }
  });

  // Menus ---------------------------------------------------------------------------
  //
  // <details class="menu"><summary>...</summary><ul>...</ul></details> closes
  // when a click lands outside it, once something in it is chosen, and on
  // Esc, which nothing else on the page then sees.

  document.addEventListener("click", function (event) {
    var chosen = event.target.closest("details.menu li");
    Array.prototype.forEach.call(document.querySelectorAll("details.menu[open]"), function (menu) {
      if (chosen || !menu.contains(event.target)) { menu.open = false; }
    });
  });

  document.addEventListener("keydown", function (event) {
    if (event.key !== "Escape") { return; }
    var open = document.querySelectorAll("details.menu[open]");
    if (!open.length) { return; }
    Array.prototype.forEach.call(open, function (menu) {
      menu.open = false;
      var summary = menu.querySelector("summary");
      if (summary) { summary.focus(); }
    });
    event.stopImmediatePropagation();
  });

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", showHints);
  } else {
    showHints();
  }

  // The Admin pill's Close, and Back on the pages that fail well (Phase 8
  // chapter 7): two controls the pages share, so the rule lives here.
  document.addEventListener("click", function (event) {
    var close = event.target.closest("[data-close-pill]");
    if (close) {
      var pill = close.closest("details");
      if (pill) { pill.open = false; }
      return;
    }
    if (event.target.closest("[data-go-back]")) { window.history.back(); }
  });

  // Polling (v1.134.0) -----------------------------------------------------------------
  //
  // Every page that asks the server again on a timer goes through here, so
  // the one rule is kept once: a hidden tab asks nothing. A poller that keeps
  // its own timer puts its fetch behind UI.whenVisible(), a promise that is
  // settled at once while the tab is in view and the moment it comes back
  // otherwise, so a tab left behind for an hour asks once on return and not
  // seven hundred times meanwhile; UI.pollingAllowed() is the same question
  // for a setInterval that would rather skip a turn.
  //
  // UI.poll(ask, every, options) is the whole thing for a page that only
  // reads (the Status and Queue pages): ask is called, and called again
  // `every` milliseconds after its promise settles. The wait grows as the
  // page is left alone: 15 s after a minute without a touch, 60 s after ten,
  // and after an hour the poll stops and options.paused(true) lets the page
  // say so; any click, key or scroll puts it back to `every` and asks at
  // once. The handle's now() asks straight away, and stop() ends it.

  var visibleWaiters = [];

  function pollingAllowed() { return !document.hidden; }

  function whenVisible() {
    if (!document.hidden) { return Promise.resolve(); }
    return new Promise(function (resolve) { visibleWaiters.push(resolve); });
  }

  document.addEventListener("visibilitychange", function () {
    if (document.hidden) { return; }
    var waiting = visibleWaiters;
    visibleWaiters = [];
    waiting.forEach(function (go) { go(); });
  });

  var A_MINUTE = 60 * 1000;

  function poll(ask, every, options) {
    options = options || {};
    var lastTouch = Date.now();
    var timer = null;
    var stopped = false;
    var paused = false;

    function wait() {
      var alone = Date.now() - lastTouch;
      if (alone >= 60 * A_MINUTE) { return -1; }
      if (alone >= 10 * A_MINUTE) { return Math.max(every, 60000); }
      if (alone >= A_MINUTE) { return Math.max(every, 15000); }
      return every;
    }

    function next() {
      if (stopped || paused) { return; }
      var gap = wait();
      window.clearTimeout(timer);
      if (gap < 0) {
        paused = true;
        if (options.paused) { options.paused(true); }
        return;
      }
      timer = window.setTimeout(turn, gap);
    }

    function turn() {
      if (stopped) { return; }
      whenVisible()
        .then(function () { if (!stopped) { return ask(); } })
        .catch(function () { /* the next turn will find it */ })
        .then(next);
    }

    function touched() {
      lastTouch = Date.now();
      if (!paused) { return; }
      paused = false;
      if (options.paused) { options.paused(false); }
      turn();
    }

    ["click", "keydown", "scroll", "pointerdown", "wheel", "touchstart"].forEach(function (name) {
      document.addEventListener(name, touched, { passive: true, capture: true });
    });

    turn();
    return {
      now: turn,
      stop: function () { stopped = true; window.clearTimeout(timer); }
    };
  }

  window.UI = {
    confirm: confirm, prompt: prompt, alert: alert, toast: showToast, icon: icon, showHints: showHints,
    pollingAllowed: pollingAllowed, whenVisible: whenVisible, poll: poll
  };
})();

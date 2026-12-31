// The settings card (v1.174.0): read and written by the Upload page and by
// Bulk transcription alike, from templates/upload-settings.html, whose ids
// are this script's contract. The page's own script decides whose settings
// the card is showing (the batch's or one file's); this one only reads the
// controls into a plain object and writes one back.

(function () {
  "use strict";

  // No speaker-count hint from v1.271.0: it was pyannote's alone, and the app
  // tells voices apart with Nemotron, which counts them itself (ADR 0032).
  var diarizeBox = document.getElementById("diarize");
  if (!diarizeBox) { return; }
  var diarizeWarning = document.getElementById("diarize-warning");

  function by(id) { return document.getElementById(id); }

  // The warning under the box is shown while speaker separation is on, for
  // the batch or for one file.
  function showDiarizeWarning() {
    if (diarizeWarning) { diarizeWarning.hidden = !diarizeBox.checked; }
  }

  function read() {
    var intoCase = by("add-to-case");
    var whatKind = by("recording-type");
    var mailMe = by("email-when-done");
    var enrich = by("enrich-with-vision");
    var tick = by("vision-tick");
    var summaries = by("summaries-tonight");
    var summariesTick = by("summaries-tick");
    return {
      // Write each recording's summary tonight (Phase 9 chapter 5): only
      // while its tick is shown, which is only for a batch into a case.
      summaries: !!(summaries && summariesTick && !summariesTick.hidden && summaries.checked),
      // Absent while the Admin's switch is off or mail is not configured.
      email_when_done: !!(mailMe && !mailMe.disabled && mailMe.checked),
      // Enrich with vision (Phase 4 chapter 5): only while its tick is shown.
      enrich: !!(enrich && tick && !tick.hidden && enrich.checked),
      diarize: diarizeBox.checked,
      // While the box that asks the language is open on a tick just turned
      // on, nothing is asked yet: Cancel takes the tick off again.
      translate: by("translate").checked && !asking,
      language: by("translate").checked && !asking ? by("language").value : "",
      vocabulary: by("vocabulary").value.split("\n"),
      context: by("context").value,
      // Absent from the card on Bulk transcription and while Folder
      // management is off.
      case: intoCase ? intoCase.value : "",
      case_name: intoCase && intoCase.value ? intoCase.options[intoCase.selectedIndex].textContent : "",
      recording_type: whatKind ? whatKind.value : ""
    };
  }

  function write(values) {
    var mailMe = by("email-when-done");
    if (mailMe && !mailMe.disabled) { mailMe.checked = !!values.email_when_done; }
    diarizeBox.checked = !!values.diarize;
    showDiarizeWarning();
    var translate = by("translate");
    // Greyed under an upload's recogniser while there is no chat engine
    // (ADR 0026, ADR 0035): never ticked then.
    translate.checked = !translate.disabled && !!values.translate;
    by("language").value = translate.checked ? (values.language || "") : "";
    showFrom();
    by("vocabulary").value = (values.vocabulary || []).join("\n");
    by("context").value = values.context || "";

    var intoCase = by("add-to-case");
    if (intoCase) {
      if (values.case) { intoCase.value = values.case; }
      by("recording-type").value = values.recording_type || "";
      // A recording type belongs to a case, so it is offered only once one
      // is chosen.
      by("type-field").hidden = !intoCase.value;
    }
  }

  function enable(on) {
    Array.prototype.forEach.call(
      document.querySelectorAll("#the-settings input, #the-settings select, #the-settings textarea"),
      function (control) { control.disabled = !on; }
    );
    // The control greyed for a reason of its own stays greyed.
    var translate = by("translate");
    if (translate && translate.dataset.greyed === "yes") { translate.disabled = true; }
  }

  function onChange(fn) {
    Array.prototype.forEach.call(
      document.querySelectorAll("#the-settings input, #the-settings select, #the-settings textarea"),
      function (control) {
        control.addEventListener("change", fn);
        control.addEventListener("input", fn);
      }
    );
  }

  function copyOf(values) { return JSON.parse(JSON.stringify(values)); }

  // A control greyed by the page for a reason (Translate to English with no
  // engine) is remembered, so enabling the card for one file's own settings
  // never ungreys it.
  if (by("translate").disabled) { by("translate").dataset.greyed = "yes"; }

  diarizeBox.addEventListener("change", showDiarizeWarning);

  // The same warning as a box in front of the page that only OK closes
  // (v1.298.0), as the New recording page has had it since v1.296.0: the
  // maintainer ticked the box here and "the disclaimer pop up didn't
  // happen". It opens when the person turns the tick on, for the batch or
  // for one file, never when the page itself fills the card in, and once
  // answered it is not asked again on that page.
  var warningBox = document.getElementById("speakers-warning");
  var warned = false;
  if (warningBox && warningBox.showModal) {
    warningBox.addEventListener("cancel", function (event) { event.preventDefault(); });
    warningBox.addEventListener("close", function () { warned = true; });
    diarizeBox.addEventListener("change", function () {
      if (diarizeBox.checked && !warned && !warningBox.open) { warningBox.showModal(); }
    });
  }

  // Translate to English asks the language (v1.320.1, ADR 0035 as amended;
  // the drawing phase-1-translate-from.html): a box in front of the page
  // when the person turns the tick on, opening on Spanish, and again from
  // Change under the tick. OK keeps the choice in the card's hidden field:
  // a language's code, or nothing for "Not sure", which the app's Queue
  // sends to the model that says what it heard. Cancel or Escape leaves
  // what stood, and takes a tick just turned on off again. Nothing behind
  // the box changes until OK.
  var translateBox = by("translate");
  var languageField = by("language");
  var fromBox = by("translate-from");
  var fromList = by("translate-from-language");
  var asking = false;

  function languageName(code) {
    if (code === "es") { return "Spanish"; }
    var name = code;
    Array.prototype.forEach.call(fromList ? fromList.options : [], function (one) {
      if (one.value && one.value === code) { name = one.textContent; }
    });
    return name;
  }

  // The line under the tick: what was chosen, and the way back to the box.
  function showFrom() {
    var line = by("from-line");
    if (!line) { return; }
    var on = translateBox.checked && !asking;
    line.hidden = !on;
    if (on) {
      by("from-chosen").textContent = languageField.value
        ? "From " + languageName(languageField.value) + "."
        : "The app works out the language.";
    }
    by("from-change").disabled = translateBox.disabled;
  }

  function fromRadios() {
    return Array.prototype.slice.call(fromBox.querySelectorAll("input[name='translate-from']"));
  }
  function fromPicked() {
    var picked = fromRadios().filter(function (one) { return one.checked; })[0];
    return picked ? picked.value : "";
  }
  // Which row is lit, and whether OK can be pressed: "Another language"
  // needs one chosen from its list.
  function fromState() {
    fromRadios().forEach(function (one) {
      one.closest(".choice").classList.toggle("on", one.checked);
    });
    var picked = fromPicked();
    by("translate-from-ok").disabled = !picked || (picked === "other" && !fromList.value);
  }
  function openFrom(fresh) {
    var code = fresh ? "es" : languageField.value;
    var which = !code ? "auto" : (code === "es" ? "es" : "other");
    fromRadios().forEach(function (one) { one.checked = one.value === which; });
    fromList.value = which === "other" ? code : "";
    asking = fresh;
    fromState();
    if (!fromBox.open) { fromBox.showModal(); }
  }

  // No box where the tick is greyed for want of a chat engine: the line
  // under it, and Change, are not on the page then.
  if (fromBox && fromBox.showModal && languageField && by("from-change")) {
    translateBox.addEventListener("change", function () {
      if (translateBox.checked) { openFrom(true); } else { languageField.value = ""; }
      showFrom();
    });
    by("from-change").addEventListener("click", function () { openFrom(false); });
    fromBox.addEventListener("change", function (event) {
      // Choosing from the list is choosing "Another language".
      if (event.target === fromList && fromList.value) {
        fromRadios().forEach(function (one) { one.checked = one.value === "other"; });
      }
      fromState();
    });
    // The answer is taken as the person presses, not on the dialog's own
    // close event, which a browser sends with its next frame: on a slow page
    // a late answer would otherwise land on a box opened again.
    var settle = function (ok) {
      var fresh = asking;
      asking = false;
      if (ok) {
        var picked = fromPicked();
        languageField.value = picked === "other" ? fromList.value : (picked === "es" ? "es" : "");
      } else if (fresh) {
        translateBox.checked = false;
        languageField.value = "";
      }
      showFrom();
      // Tell the page, which keeps the batch's settings and each file's own.
      languageField.dispatchEvent(new Event("change", { bubbles: true }));
    };
    fromBox.querySelector("form").addEventListener("submit", function (event) {
      if (by("translate-from-ok").disabled) { event.preventDefault(); return; }
      settle(true);
    });
    by("translate-from-cancel").addEventListener("click", function () { settle(false); fromBox.close(); });
    // Escape.
    fromBox.addEventListener("cancel", function () { settle(false); });
  }

  // The help behind the question mark (v1.182.0, the drawing
  // phase-8-upload-page.html): a mark opens its own setting's help; Show
  // the help opens every one and is remembered in the browser.
  var HELP_KEY = "upload-help";
  var settingsBox = by("the-settings");
  var showHelp = by("show-help");
  function setHelp(on) {
    if (settingsBox) { settingsBox.classList.toggle("show-help", on); }
    if (showHelp) { showHelp.setAttribute("aria-pressed", on ? "true" : "false"); showHelp.textContent = on ? "Hide the help" : "Show the help"; }
    try { localStorage.setItem(HELP_KEY, on ? "1" : "0"); } catch (e) { /* no storage */ }
  }
  if (showHelp) {
    var kept = null;
    try { kept = localStorage.getItem(HELP_KEY); } catch (e) { /* no storage */ }
    if (kept === "1") { setHelp(true); }
    showHelp.addEventListener("click", function () { setHelp(!(settingsBox && settingsBox.classList.contains("show-help"))); });
  }
  document.addEventListener("click", function (event) {
    var mark = event.target.closest("[data-help]");
    if (!mark) { return; }
    event.preventDefault();
    var block = mark.closest(".tick-block");
    if (block) { block.classList.toggle("open"); }
  });

  // "to English" as a page's own lines say it (v1.320.1): from which
  // language, or that none was chosen.
  function toEnglish(values) {
    if (!values.translate) { return ""; }
    return values.language
      ? "to English from " + languageName(values.language)
      : "to English, language not chosen";
  }

  window.UploadSettings = { read: read, write: write, enable: enable, onChange: onChange, copyOf: copyOf, toEnglish: toEnglish, languageName: languageName };
})();

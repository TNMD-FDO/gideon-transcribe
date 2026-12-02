// The Comparison page (Phase 12 chapter 11, v1.213.0).
//
// The findings in the wide column are report-panel.js's drawing; this script
// stands the report's page beside them: the page picture with its paragraph
// boxes, following the finding pressed with its paragraph lit, the pages
// stepped with the arrows, and a press on a paragraph's box lighting the
// findings that rest on it. A moment against an incident plays every camera
// of the incident at the time of day in the Preview's all-cameras shape.
// Against the whole case (v1.249.0) the rows are the report's claims, one
// each, and the page follows the claim pressed or opened the same way.
// From v1.254.0 (Phase 13 chapter 9) the page wears the claims' marks: one
// bar a claim in the margin beside its paragraph, pale while the mark is the
// app's and solid once a person has decided, a press going to the claim and
// opening why it has its mark; and the pages that hold claims are listed
// above the page, each with a dot a claim.

(function () {
  "use strict";

  var page = document.getElementById("comparison");
  if (!page || !window.REPORT_PANEL) { return; }
  var box = document.getElementById("compare-box");
  var sheet = document.getElementById("cmp-sheet");
  var img = document.getElementById("cmp-sheet-img");
  var title = document.getElementById("cmp-page-title");
  var note = document.getElementById("cmp-page-note");
  var marks = document.getElementById("cmp-page-marks");
  var pages = [];
  var shown = 0;     // the page number in view
  var lit = null;    // {page, n} the paragraph lit
  var panel = null;  // report-panel.js's drawing of the comparison
  var picked = "";   // the claim whose bar was pressed

  function escape(text) {
    return String(text === undefined || text === null ? "" : text)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;").replace(/'/g, "&#39;");
  }
  function pct(part, whole) { return whole ? (100 * part / whole).toFixed(2) : "0"; }

  function pageOf(number) { return pages.filter(function (one) { return one.number === number; })[0] || null; }

  function showPage(number, litPara) {
    var one = pageOf(number);
    if (!one) { return; }
    shown = number;
    lit = litPara ? { page: number, n: litPara } : null;
    img.src = one.picture;
    sheet.style.aspectRatio = one.width + " / " + one.height;
    Array.prototype.forEach.call(sheet.querySelectorAll(".doc-box"), function (b) { b.remove(); });
    (one.paragraphs || []).forEach(function (p) {
      var b = document.createElement("span");
      b.className = "doc-box" + (lit && lit.n === p.n ? " lit" : "");
      b.dataset.page = number; b.dataset.n = p.n;
      b.title = "Page " + number + ", paragraph " + p.n;
      b.style.left = pct(p.box[0], one.width) + "%"; b.style.top = pct(p.box[1], one.height) + "%";
      b.style.width = pct(p.box[2] - p.box[0], one.width) + "%"; b.style.height = pct(p.box[3] - p.box[1], one.height) + "%";
      sheet.appendChild(b);
    });
    drawMarks();
    title.textContent = "Page " + number + " of " + pages.length;
    note.textContent = (one.ocr ? "read by OCR" : "") + (one.poor ? (one.ocr ? ", " : "") + "poorly read" : "");
    var litBox = sheet.querySelector(".doc-box.lit");
    if (litBox && litBox.scrollIntoView) { litBox.scrollIntoView({ block: "nearest" }); }
    Array.prototype.forEach.call(page.querySelectorAll("[data-page-step]"), function (b) {
      var step = parseInt(b.dataset.pageStep, 10);
      b.disabled = !pageOf(number + step);
    });
  }

  // The claims of a whole-case comparison read by claim, the dismissed
  // ones left out; none for any other comparison, which has no claims.
  function claimsNow() {
    var state = panel && panel.state ? panel.state() : null;
    if (!state || !state.by_claim || state.state !== "done") { return []; }
    return (state.claims || []).filter(function (one) { return !one.dismissed; });
  }

  function saidOf(claim) {
    return claim.mark_words + (claim.decided ? ", decided by " + claim.decided.by : ", the app's mark") + ": " + claim.claim;
  }

  // The marks on the page in view (v1.254.0): a bar a claim in the margin,
  // as tall as its paragraph, side by side where a paragraph holds several;
  // and above the page, the pages that hold claims with a dot a claim.
  function drawMarks() {
    var one = pageOf(shown);
    var claims = claimsNow();
    Array.prototype.forEach.call(sheet.querySelectorAll(".doc-tick"), function (b) { b.remove(); });
    if (one) {
      (one.paragraphs || []).forEach(function (p) {
        claims.filter(function (claim) { return claim.page === shown && claim.n === p.n; }).forEach(function (claim, at) {
          var bar = document.createElement("button");
          bar.type = "button";
          bar.className = "doc-tick " + claim.mark + (claim.decided ? " decided" : "") + (picked === claim.id ? " on" : "");
          bar.dataset.tick = claim.id;
          bar.title = saidOf(claim);
          bar.setAttribute("aria-label", saidOf(claim));
          bar.style.top = pct(p.box[1], one.height) + "%";
          bar.style.height = pct(p.box[3] - p.box[1], one.height) + "%";
          bar.style.left = (2 + at * 8) + "px";
          sheet.appendChild(bar);
        });
      });
    }
    if (!marks) { return; }
    var held = {};
    claims.forEach(function (claim) { (held[claim.page] = held[claim.page] || []).push(claim); });
    var numbers = Object.keys(held).map(Number).sort(function (a, b) { return a - b; });
    marks.hidden = !numbers.length;
    marks.innerHTML = numbers.map(function (number) {
      return "<button type='button' class='tiny" + (number === shown ? " on" : " ghost") + "' data-page-go='" + number + "' title='Page " + number + ": " + held[number].length + (held[number].length === 1 ? " claim" : " claims") + "'>" + number +
        " <span class='dots' aria-hidden='true'>" + held[number].map(function (claim) { return "<i class='" + escape(claim.mark) + (claim.decided ? " decided" : "") + "'></i>"; }).join("") + "</span></button>";
    }).join("");
  }

  // The rows that rest on a paragraph light; the first scrolls into view.
  function lightRows(number, n) {
    var rows = box.querySelectorAll("tr[data-finding]");
    var first = null;
    Array.prototype.forEach.call(rows, function (row) {
      var on = String(row.dataset.page) === String(number) && String(row.dataset.n) === String(n);
      row.classList.toggle("lit", on);
      if (on && !first) { first = row; }
    });
    if (first) { first.scrollIntoView({ block: "center", behavior: "smooth" }); }
    else if (window.UI && window.UI.toast) { window.UI.toast("No finding rests on that paragraph."); }
  }

  fetch(page.dataset.documentState).then(function (answer) { return answer.ok ? answer.json() : null; }).then(function (state) {
    if (!state) { note.textContent = "The report's pages could not be read just now."; return; }
    pages = state.pages_rows || [];
    if (pages.length) { showPage(lit ? lit.page : 1, lit ? lit.n : 0); }
    else { title.textContent = "No pages"; }
  });

  page.addEventListener("click", function (event) {
    var step = event.target.closest("[data-page-step]");
    if (step) { showPage(shown + parseInt(step.dataset.pageStep, 10), 0); return; }
    var go = event.target.closest("[data-page-go]");
    if (go) { showPage(parseInt(go.dataset.pageGo, 10), 0); return; }
    // A bar in the margin (v1.254.0): its claim, lit, with why it has its mark.
    var tick = event.target.closest("#cmp-sheet .doc-tick");
    if (tick) {
      picked = tick.dataset.tick;
      if (panel && panel.openWhy) { panel.openWhy(picked); }
      return;
    }
    var paraBox = event.target.closest("#cmp-sheet .doc-box");
    if (paraBox) { showPage(parseInt(paraBox.dataset.page, 10), parseInt(paraBox.dataset.n, 10)); lightRows(paraBox.dataset.page, paraBox.dataset.n); return; }
  });

  // A press on a finding's paragraph citation turns the page here rather
  // than opening the paragraph card: the page is already open beside it.
  box.addEventListener("click", function (event) {
    var cite = event.target.closest("a[data-para-card]");
    if (cite) {
      event.preventDefault();
      event.stopPropagation();
      showPage(parseInt(cite.dataset.page, 10), parseInt(cite.dataset.para, 10));
      Array.prototype.forEach.call(box.querySelectorAll("tr.lit"), function (r) { r.classList.remove("lit"); });
      var row = cite.closest("tr"); if (row) { row.classList.add("lit"); }
      return;
    }
    var hit = event.target.closest("tr[data-finding][data-page]");
    if (hit && !event.target.closest("a, button")) {
      Array.prototype.forEach.call(box.querySelectorAll("tr.lit"), function (r) { r.classList.remove("lit"); });
      hit.classList.add("lit");
      showPage(parseInt(hit.dataset.page, 10), parseInt(hit.dataset.n, 10));
    }
  }, true);

  var urls = {
    comparison: page.dataset.comparison,
    compare: page.dataset.compare,
    act: page.dataset.comparison + "/act",
    home: page.dataset.home,
    homeId: page.dataset.homeId,
    title: page.dataset.title
  };
  panel = window.REPORT_PANEL.drawComparison(box, urls, null, {
    // The marks on the page follow every redraw: a decision made turns its
    // bar solid and its dot with it.
    rendered: function () { drawMarks(); },
    // A claim opened or folded (v1.249.0): the page beside follows it, its
    // paragraph lit, as it follows a finding pressed.
    claimOpened: function (row) {
      Array.prototype.forEach.call(box.querySelectorAll("tr.lit"), function (r) { if (r !== row) { r.classList.remove("lit"); } });
      if (row.dataset.page) { showPage(parseInt(row.dataset.page, 10), parseInt(row.dataset.n, 10)); }
    },
    // The quote (v1.220.0): the passage window, the report's pages in one
    // scroll opened at the cited paragraph; the row lights, and a press on
    // a paragraph in the window lights the findings that rest on it.
    passage: function (quote) {
      if (!window.PASSAGE_WINDOW) { return; }
      var row = quote.closest("tr");
      var cite = quote.parentNode.querySelector("a[data-para-card]");
      var clock = row ? row.querySelector(".cite.play") : null;
      Array.prototype.forEach.call(box.querySelectorAll("tr.lit"), function (r) { r.classList.remove("lit"); });
      if (row) { row.classList.add("lit"); }
      window.PASSAGE_WINDOW.open({
        stateUrl: page.dataset.documentState,
        docUrl: cite ? cite.dataset.docUrl : "",
        title: urls.title,
        page: quote.dataset.page,
        n: quote.dataset.para,
        finding: clock ? "the finding at " + clock.textContent.trim() : "",
        onParagraph: function (number, n) { lightRows(number, n); }
      });
    },
    // Against an incident a finding has no recording: the moment plays every
    // camera of the incident at that time of day, in the Preview.
    playIncident: function (at, from) {
      if (window.Preview && window.Preview.open && urls.home === "incident" && from.dataset.recording) {
        window.Preview.open({ recording: from.dataset.recording, seconds: at, from: from });
        return;
      }
      var open = urls.home === "incident" ? "/case/" + page.dataset.case + "/incident/" + urls.homeId + "?t=" + encodeURIComponent(at) : "";
      if (open) { window.open(open, "_blank", "noopener"); }
    }
  });
})();

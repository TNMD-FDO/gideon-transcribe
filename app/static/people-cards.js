// The people as cards (v1.151.0): the Case's Speakers tab and the Voices
// place. The filter chips show the cards of one kind (all, voice known, no
// voice yet, kept for the unit, something waiting, well taught, medium at
// best, forgotten) and nothing else moves: a card's actions sit in its own
// menu (a details element), and one menu closes when another opens.
//
// On a large case (v1.257.0): a find box beside the chips, the list of
// where a person is heard opened from the card with its own find, and the
// recordings to name as a table shown ten rows at a time, with a find box,
// a filter and an order.

(function () {
  "use strict";

  function each(list, act) { Array.prototype.forEach.call(list, act); }

  // The cards shown: the chip's kind and the find box's word together.
  function showCards(grid) {
    var wanted = grid.dataset.wanted || "all";
    var word = grid.dataset.word || "";
    var shown = 0;
    each(grid.querySelectorAll(".person-card"), function (card) {
      var kinds = (card.dataset.kinds || "").split(" ");
      var out = (wanted !== "all" && kinds.indexOf(wanted) === -1) ||
        (word && (card.dataset.name || "").indexOf(word) === -1);
      card.hidden = !!out;
      if (!out) { shown += 1; }
    });
    var none = document.getElementById(grid.id + "-none");
    if (none) { none.hidden = shown > 0; }
  }

  function pressChip(chip) {
    var chips = chip.closest(".chips");
    var grid = document.getElementById(chips.dataset.filterFor);
    if (!grid) { return null; }
    each(chips.querySelectorAll(".chip"), function (one) { one.classList.toggle("on", one === chip); });
    grid.dataset.wanted = chip.dataset.filter;
    showCards(grid);
    return grid;
  }

  document.addEventListener("click", function (event) {
    var chip = event.target.closest(".chips[data-filter-for] .chip[data-filter]");
    if (chip) { pressChip(chip); return; }
    // A tile's button that shows one kind of card (Show who).
    var press = event.target.closest("[data-filter-press]");
    if (!press) { return; }
    var wanted = document.querySelector('.chips[data-filter-for="' + press.dataset.filterIn + '"] .chip[data-filter="' + press.dataset.filterPress + '"]');
    var grid = wanted && pressChip(wanted);
    if (grid) { grid.scrollIntoView({ behavior: "smooth", block: "center" }); }
  });

  document.addEventListener("input", function (event) {
    var box = event.target;
    if (!box.matches) { return; }
    if (box.matches("input[data-find-for]")) {
      var grid = document.getElementById(box.dataset.findFor);
      if (!grid) { return; }
      grid.dataset.word = box.value.trim().toLowerCase();
      showCards(grid);
      return;
    }
    // The find box in a card's list of where the person is heard.
    if (box.matches(".heard-body input")) {
      var word = box.value.trim().toLowerCase();
      each(box.closest(".heard-body").querySelectorAll("li"), function (row) {
        row.hidden = !!word && (row.dataset.find || "").indexOf(word) === -1;
      });
    }
  });

  // One menu or list open at a time, and Escape or a click elsewhere closes it.
  var FOLDS = "details.menu, details.heard";
  function closeFolds(but) {
    each(document.querySelectorAll("details.menu[open], details.heard[open]"), function (other) {
      if (other !== but) { other.open = false; }
    });
  }
  document.addEventListener("toggle", function (event) {
    var fold = event.target;
    if (!fold.matches || !fold.matches(FOLDS) || !fold.open) { return; }
    closeFolds(fold);
    if (!fold.matches("details.heard")) { return; }
    // The list opens under its card; near the right edge it opens leftwards.
    var body = fold.querySelector(".heard-body");
    body.classList.remove("to-right");
    if (body.getBoundingClientRect().right > document.documentElement.clientWidth - 24) { body.classList.add("to-right"); }
    var find = body.querySelector("input");
    if (find) { find.focus(); }
  }, true);
  document.addEventListener("click", function (event) {
    if (event.target.closest(FOLDS)) { return; }
    closeFolds(null);
  });
  document.addEventListener("keydown", function (event) {
    if (event.key !== "Escape") { return; }
    closeFolds(null);
  });

  // The recordings to name: every row is on the page; the table shows the
  // ones the chip and the find box keep, in the chosen order, ten at a time.
  var table = document.getElementById("to-name-tbl");
  if (!table) { return; }
  var STEP = 10;
  var body = table.tBodies[0];
  var rows = Array.prototype.slice.call(body.rows);
  var chips = document.getElementById("to-name-chips");
  var find = document.getElementById("to-name-find");
  var sort = document.getElementById("to-name-sort");
  var more = document.getElementById("to-name-more");
  var next = document.getElementById("to-name-next");
  var all = document.getElementById("to-name-all");
  var kind = "all";
  var shown = STEP;

  function number(row, name) { return Number(row.dataset[name]) || 0; }
  function title(row) { return row.cells[0].textContent.trim().toLowerCase(); }

  function draw() {
    var word = find.value.trim().toLowerCase();
    var order = sort.value;
    var kept = rows.filter(function (row) {
      if (kind !== "all" && row.dataset.kind !== kind) { return false; }
      return !word || (row.dataset.find || "").indexOf(word) !== -1;
    });
    kept.sort(function (a, b) {
      if (order === "title") { return title(a) < title(b) ? -1 : title(a) > title(b) ? 1 : 0; }
      if (order === "left") { return number(b, "left") - number(a, "left") || number(b, "talk") - number(a, "talk"); }
      return number(b, "talk") - number(a, "talk") || number(b, "left") - number(a, "left");
    });
    each(rows, function (row) { row.hidden = true; });
    kept.forEach(function (row, index) {
      body.appendChild(row);
      row.hidden = index >= shown;
    });
    var showing = Math.min(shown, kept.length);
    table.hidden = !kept.length;
    document.getElementById("to-name-none").hidden = kept.length > 0;
    more.hidden = showing >= kept.length;
    document.getElementById("to-name-shown").textContent = "Showing " + showing + " of " + kept.length;
    next.textContent = "Show " + Math.min(STEP, kept.length - showing) + " more";
  }

  chips.addEventListener("click", function (event) {
    var chip = event.target.closest(".chip");
    if (!chip) { return; }
    kind = chip.dataset.kind;
    shown = STEP;
    each(chips.querySelectorAll(".chip"), function (one) { one.classList.toggle("on", one === chip); });
    draw();
  });
  find.addEventListener("input", function () { shown = STEP; draw(); });
  sort.addEventListener("change", draw);
  next.addEventListener("click", function () { shown += STEP; draw(); });
  all.addEventListener("click", function () { shown = rows.length; draw(); });
  draw();
})();

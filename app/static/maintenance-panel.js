// The Admin panel's Maintenance page (Phase 13 chapter 7).
//
// The page works without this file: the days are tick boxes, the clocks are
// lists, and the server decides everything again when a form arrives. What
// this adds is the ease of it: each list becomes a column that is scrolled,
// the calendar shows two months at a time and takes a run of days with
// Shift, a sentence says what will happen before anything is pressed, and
// Start now asks first, naming who it will catch.

(function () {
  "use strict";

  var holder = document.getElementById("maintenance-data");
  if (!holder) { return; }
  var DATA = JSON.parse(holder.textContent);
  var DAY = 1440;
  var DAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
  var LONG_DAYS = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];
  var MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
  var MONTHS_SHOWN = 2;
  // A start a few minutes gone opens the window at once, as the server has it.
  var GRACE = 5;

  function each(list, fn) { Array.prototype.forEach.call(list, fn); }
  function two(n) { return (n < 10 ? "0" : "") + n; }

  // The office's clock readings are handled as plain minutes, with no time
  // zone, so the zone of the Admin's own computer cannot move them.
  function stamp(words) {
    var p = words.split(/[-T:]/);
    return Date.UTC(+p[0], +p[1] - 1, +p[2], +(p[3] || 0), +(p[4] || 0)) / 60000;
  }
  function parts(minutes) {
    var d = new Date(minutes * 60000);
    return { day: d.getUTCDay(), date: d.getUTCDate(), month: d.getUTCMonth(), year: d.getUTCFullYear(), clock: two(d.getUTCHours()) + ":" + two(d.getUTCMinutes()) };
  }
  function clock(minutes) { return parts(minutes).clock; }
  function dayWords(minutes, withMonth) {
    var p = parts(minutes);
    return DAYS[p.day] + " " + p.date + (withMonth ? " " + MONTHS[p.month] : "");
  }
  function longDay(minutes) {
    var p = parts(minutes);
    return LONG_DAYS[p.day] + " " + p.date + " " + MONTHS[p.month];
  }
  function lengthWords(minutes) {
    var h = Math.floor(minutes / 60), m = minutes % 60, out = [];
    if (h) { out.push(h + (h === 1 ? " hour" : " hours")); }
    if (m) { out.push(m + (m === 1 ? " minute" : " minutes")); }
    return out.join(" ");
  }
  function andWords(words) {
    if (words.length < 2) { return words.join(""); }
    return words.slice(0, -1).join(", ") + " and " + words[words.length - 1];
  }
  function bold(text) { var b = document.createElement("b"); b.textContent = text; return b; }
  function say(box, strong, rest, wrong) {
    box.textContent = "";
    box.appendChild(bold(strong));
    box.appendChild(document.createTextNode(" " + rest));
    box.classList.toggle("no", !!wrong);
    box.hidden = false;
  }

  // The office's clock when the page was drawn, kept going while it is open.
  var DRAWN = stamp(DATA.now), OPENED = Date.now();
  var NOW = DRAWN, TODAY = Math.floor(NOW / DAY) * DAY;
  var tellers = [];
  window.setInterval(function () {
    NOW = DRAWN + Math.floor((Date.now() - OPENED) / 60000);
    TODAY = Math.floor(NOW / DAY) * DAY;
    tellers.forEach(function (tell) { tell(); });
  }, 20000);
  var TAKEN = DATA.taken.map(function (one) { return { starts: stamp(one.starts), ends: stamp(one.ends), words: one.words }; });

  // The columns that scroll -----------------------------------------------------
  //
  // Each <select data-reel> keeps its place in the form and is driven by a
  // column beside it: the mouse wheel moves one number, a number pressed is
  // taken, and the arrow keys work when the column has the focus.

  var reels = [];

  function reel(select) {
    var box = document.createElement("span");
    var mid = document.createElement("span");
    var list = document.createElement("span");
    var at = select.selectedIndex < 0 ? 0 : select.selectedIndex;
    var quietUntil = 0;
    box.className = "mreel";
    mid.className = "mid";
    list.className = "list";
    list.tabIndex = 0;
    list.setAttribute("role", "spinbutton");
    list.setAttribute("aria-label", select.getAttribute("aria-label") || "");
    each(select.options, function (option) {
      var one = document.createElement("span");
      one.textContent = option.textContent;
      list.appendChild(one);
    });
    box.appendChild(mid);
    box.appendChild(list);
    select.parentNode.insertBefore(box, select.nextSibling);
    select.classList.add("mreel-source");
    select.tabIndex = -1;

    function step() { return list.firstChild ? list.firstChild.offsetHeight : 0; }
    function mark(i) {
      at = Math.max(0, Math.min(select.options.length - 1, i));
      each(list.children, function (one, n) { one.classList.toggle("at", n === at); });
      list.setAttribute("aria-valuenow", select.options[at].value);
      list.setAttribute("aria-valuetext", select.options[at].textContent);
    }
    function place() {
      quietUntil = Date.now() + 250;
      list.scrollTop = at * step();
    }
    function go(i, quiet) {
      var was = at;
      mark(i);
      place();
      if (select.selectedIndex !== at) { select.selectedIndex = at; }
      if (!quiet && at !== was) { select.dispatchEvent(new Event("change", { bubbles: true })); }
    }
    list.addEventListener("scroll", function () {
      // A drag of the column itself, or a touch: follow where it comes to rest.
      if (Date.now() < quietUntil || !step()) { return; }
      var i = Math.round(list.scrollTop / step());
      if (i !== at) {
        mark(i);
        select.selectedIndex = at;
        select.dispatchEvent(new Event("change", { bubbles: true }));
      }
    });
    list.addEventListener("wheel", function (event) {
      event.preventDefault();
      go(at + (event.deltaY > 0 ? 1 : -1));
    }, { passive: false });
    list.addEventListener("click", function (event) {
      var i = Array.prototype.indexOf.call(list.children, event.target);
      if (i >= 0) { go(i); }
    });
    list.addEventListener("keydown", function (event) {
      var move = { ArrowDown: 1, ArrowUp: -1, PageDown: 3, PageUp: -3 }[event.key];
      if (event.key === "Home") { move = -at; }
      if (event.key === "End") { move = select.options.length; }
      if (move === undefined) { return; }
      event.preventDefault();
      go(at + move);
    });
    mark(at);
    var mine = {
      select: select,
      // Put the column where its list is; a column that was hidden when the
      // page was drawn has to be placed again once it shows.
      place: place,
      set: function (value) {
        var i = -1;
        each(select.options, function (option, n) { if (+option.value === value) { i = n; } });
        // A minute that is not in the list (the lists go in fives) takes the
        // nearest below it.
        if (i < 0) { each(select.options, function (option, n) { if (+option.value <= value) { i = n; } }); }
        go(Math.max(i, 0), true);
      },
      value: function () { return +select.options[at].value; }
    };
    reels.push(mine);
    return mine;
  }

  function placeAll() { reels.forEach(function (one) { one.place(); }); }

  function clockOf(form, name) {
    var hour = form.querySelector("select[name='" + name + "_hour']");
    var minute = form.querySelector("select[name='" + name + "_minute']");
    if (!hour || !minute) { return null; }
    var h = reel(hour), m = reel(minute);
    return {
      minutes: function () { return h.value() * 60 + m.value(); },
      set: function (minutes) { minutes = ((minutes % DAY) + DAY) % DAY; h.set(Math.floor(minutes / 60)); m.set(minutes % 60); },
      on: function (fn) { hour.addEventListener("change", fn); minute.addEventListener("change", fn); }
    };
  }

  // Schedule for later -------------------------------------------------------------

  var plan = document.getElementById("maintenance-plan");
  if (plan) { thePlan(plan); }

  function thePlan(form) {
    var changing = form.hasAttribute("data-changing");
    var says = document.getElementById("plan-says");
    var goButton = form.querySelector("button[name='action']");
    var starts = clockOf(form, "starts"), ends = clockOf(form, "ends");
    var length = ((ends.minutes() - starts.minutes()) % DAY + DAY) % DAY;
    var lengths = form.querySelector(".mlengths");
    var lastPressed = null;

    function boxes() { return form.querySelectorAll("input[name='days']"); }
    function pressed() {
      var out = [];
      each(boxes(), function (box) { if (box.checked && !box.disabled) { out.push(stamp(box.value)); } });
      return out.sort(function (a, b) { return a - b; });
    }

    function tell() {
      var days = pressed(), from = starts.minutes(), wrong = null;
      each(lengths.querySelectorAll("[data-length]"), function (one) { one.classList.toggle("on", +one.getAttribute("data-length") === length); });
      var span = clock(from) + " to " + clock(from + length) + (from + length > DAY ? " the next morning" : "");
      if (!days.length) {
        wrong = ["No day is pressed yet.", "Press one or more days in the calendar."];
      } else if (!length) {
        wrong = ["The end is the same as the start.", "Scroll the end, or press a length."];
      } else {
        days.forEach(function (day) {
          var begins = day + from, finishes = begins + length;
          if (wrong) { return; }
          if (begins < NOW - GRACE) {
            wrong = [(day === TODAY ? "Today" : dayWords(day, true)) + " at " + clock(from) + " has already gone.", "Scroll the start to a later time" + (changing ? "." : ", or use Start maintenance now.")];
            return;
          }
          TAKEN.forEach(function (other) {
            if (!wrong && begins < other.ends && other.starts < finishes) {
              wrong = [dayWords(day, true) + " clashes.", "A window is already scheduled for " + other.words + ". Take the day off, or move the hours."];
            }
          });
        });
      }
      goButton.disabled = !!wrong;
      if (!changing) { goButton.textContent = days.length > 1 && !wrong ? "Schedule " + days.length + " windows" : "Schedule"; }
      if (wrong) { say(says, wrong[0], wrong[1], true); return; }

      // Three or more days in a row are said as one run.
      var runs = [], pieces = [];
      days.forEach(function (day) {
        var run = runs[runs.length - 1];
        if (run && run[run.length - 1] + DAY === day) { run.push(day); } else { runs.push([day]); }
      });
      runs.forEach(function (run) {
        if (run.length > 2) { pieces.push(run); } else { run.forEach(function (day) { pieces.push([day]); }); }
      });
      var names = pieces.map(function (piece, i) {
        var last = piece[piece.length - 1], next = pieces[i + 1] && pieces[i + 1][0];
        var sayMonth = !(next !== undefined && parts(next).month === parts(last).month && parts(next).year === parts(last).year);
        if (piece.length === 1) { return dayWords(last, sayMonth); }
        return dayWords(piece[0], parts(piece[0]).month !== parts(last).month) + " to " + dayWords(last, sayMonth);
      });
      if (days.length === 1) {
        var warned = days[0] + from - DATA.warning_hours * 60;
        say(says, longDay(days[0]) + ", " + span + ".",
          lengthWords(length) + ". " + (warned <= NOW ? "People are warned on every page from now." : "People are warned from " + longDay(warned) + " at " + clock(warned) + "."));
      } else {
        say(says, days.length + " windows: " + andWords(names) + ".",
          "Each " + span + ", " + lengthWords(length) + ". People are warned from " + DATA.warning_hours + " hour" + (DATA.warning_hours === 1 ? "" : "s") + " before each one.");
      }
    }

    starts.on(function () { ends.set(starts.minutes() + length); tell(); });
    ends.on(function () { length = ((ends.minutes() - starts.minutes()) % DAY + DAY) % DAY; tell(); });
    lengths.hidden = false;
    lengths.addEventListener("click", function (event) {
      var wanted = event.target.getAttribute && event.target.getAttribute("data-length");
      if (!wanted) { return; }
      length = +wanted;
      ends.set(starts.minutes() + length);
      tell();
    });

    // The calendar: two months at a time, and a run of days with Shift.
    var calendar = document.getElementById("maintenance-calendar");
    var months = calendar.querySelectorAll(".mcal-month");
    var back = calendar.querySelector(".mcal-back"), on = calendar.querySelector(".mcal-on");
    var first = 0;
    each(months, function (month, n) { if (!first && month.querySelector("input:checked")) { first = n; } });
    function show() {
      first = Math.max(0, Math.min(months.length - MONTHS_SHOWN, first));
      each(months, function (month, n) { month.hidden = n < first || n >= first + MONTHS_SHOWN; });
      back.disabled = first === 0;
      on.disabled = first >= months.length - MONTHS_SHOWN;
    }
    calendar.querySelector(".mcal-head").hidden = false;
    back.addEventListener("click", function () { first -= 1; show(); });
    on.addEventListener("click", function () { first += 1; show(); });
    var clear = calendar.querySelector(".mcal-clear");
    if (clear) {
      clear.addEventListener("click", function () { each(boxes(), function (box) { box.checked = false; }); lastPressed = null; tell(); });
    }
    var shift = calendar.querySelector(".mcal-shift");
    if (shift) { shift.hidden = false; }
    calendar.addEventListener("click", function (event) {
      var box = event.target;
      if (!box.matches || !box.matches("input[name='days']")) { return; }
      if (event.shiftKey && lastPressed && box.type === "checkbox") {
        var a = stamp(lastPressed), b = stamp(box.value), from = Math.min(a, b), to = Math.max(a, b);
        each(boxes(), function (one) {
          var day = stamp(one.value);
          if (!one.disabled && day >= from && day <= to) { one.checked = true; }
        });
      }
      lastPressed = box.value;
    });
    calendar.addEventListener("change", tell);
    tellers.push(tell);
    show();
    tell();
  }

  // Start maintenance now -----------------------------------------------------------

  var nowForm = document.getElementById("maintenance-now");
  if (nowForm) { theStart(nowForm); }

  function theStart(form) {
    var says = document.getElementById("now-says");
    var until = clockOf(form, "until");
    var button = form.querySelector("button[name='action']");
    var asked = false;

    function chosen(name) { var one = form.querySelector("input[name='" + name + "']:checked"); return one ? one.value : ""; }
    function span() {
      var wait = +chosen("in") || 0, run = chosen("for");
      var begins = NOW + wait, finishes;
      if (run === "until") {
        finishes = Math.floor(begins / DAY) * DAY + until.minutes();
        if (finishes <= begins) { finishes += DAY; }
      } else {
        finishes = begins + (+run || 60);
      }
      return { wait: wait, begins: begins, finishes: finishes };
    }
    function people() {
      if (!DATA.people) { return "Nobody else is signed in."; }
      return DATA.people + (DATA.people === 1 ? " person is" : " people are") + " signed in";
    }
    function jobs() {
      if (!DATA.running && !DATA.queued) { return ""; }
      return " " + DATA.running + " Job" + (DATA.running === 1 ? "" : "s") + " running and " + DATA.queued + " queued; they carry on.";
    }
    function tell() {
      var s = span(), clash = null;
      TAKEN.forEach(function (other) { if (!clash && s.begins < other.ends && other.starts < s.finishes) { clash = other; } });
      button.textContent = s.wait ? "Start in " + s.wait + " minutes" : "Start now";
      button.disabled = !!clash;
      if (clash) {
        say(says, "That would run into another window.", "One is already scheduled for " + clash.words + ". Choose a shorter time, or change that one.", true);
        return;
      }
      var strong = (s.wait ? clock(s.begins) : "Now") + " until " + clock(s.finishes) + (parts(s.finishes).date !== parts(NOW).date ? " tomorrow" : "") + ".";
      var rest;
      if (!DATA.people) { rest = people(); }
      else if (s.wait) { rest = people() + " and will see the minutes counting down on every page, then the Maintenance page."; }
      else { rest = people() + " and will see the Maintenance page at once, with no warning."; }
      say(says, strong, rest + jobs(), false);
    }
    form.addEventListener("change", function () { placeAll(); tell(); });

    // The one thing a window started at once lacks is the warning, so the
    // page asks first and says who it will catch.
    form.addEventListener("submit", function (event) {
      if (asked || !window.UI) { return; }
      event.preventDefault();
      var s = span(), lines = ["The site closes to everyone but Admins until " + clock(s.finishes) + "."];
      var atOnce = !s.wait && DATA.people > 0;
      if (atOnce) {
        lines.push(people() + ". They see the Maintenance page at once, with no warning. They stay signed in and their work is kept; an upload or a Live recording under way finishes. Anything half typed and not yet saved may be lost when their page comes back.");
      } else if (DATA.people) {
        lines.push(people() + " and will see the minutes counting down on every page until it starts.");
      } else {
        lines.push("Nobody else is signed in.");
      }
      window.UI.confirm({
        title: s.wait ? "Start maintenance in " + s.wait + " minutes?" : "Start maintenance now?",
        body: lines,
        ok: s.wait ? "Start in " + s.wait + " minutes" : "Start now",
        cancel: "Not yet",
        also: atOnce ? "Give them 5 minutes" : ""
      }).then(function (answer) {
        if (!answer) { return; }
        if (answer === "also") { form.querySelector("input[name='in'][value='5']").checked = true; }
        asked = true;
        form.requestSubmit(button);
      });
    });
    tellers.push(tell);
    tell();
  }

  // Any other clock on the page (End at a set time, on the open window).
  each(document.querySelectorAll("#maintenance-panel select[data-reel]"), function (select) {
    if (!select.classList.contains("mreel-source")) { reel(select); }
  });
  each(document.querySelectorAll("#maintenance-panel details"), function (details) {
    details.addEventListener("toggle", placeAll);
  });
  placeAll();
  // The typeface arrives a moment after the page, and moves the rows by a hair.
  window.addEventListener("load", placeAll);
}());

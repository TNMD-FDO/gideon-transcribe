// The speaker picker (v1.142.0, the voice plan's section 13): one control
// wherever the app asks whose a line or a voice is, never a typed answer
// unless the person is new. Three groups in the same order everywhere: the
// speakers on this call with a play for their sample, the Case's People not
// yet on it with where their voice can be heard, and Someone new. Number
// keys, arrows and Enter work; Esc closes. The picker only chooses: a wrong
// sample is corrected on the Speakers page's card, and away from that page
// the picker says "Manage speakers" for the rest.
//
//   Picker.open({
//     recording: id, anchor: element (the sheet is placed after it),
//     question: "Whose line is this?", quote: "...", current: "Speaker 2",
//     exclude: ["Call system"], newSpeaker: true (offer "A new speaker on this call"),
//     play: function (start, end) {...}  (the host page's player),
//     manageUrl: "/recording/<id>/speakers" or "",
//     beside: element (v1.143.0: the sheet floats beside it at its full width,
//       under it on a screen under 1500 wide; the phone sheet as before),
//     currentPill: "has it now", merging: true (on-call rows say "the same person"),
//     suggested: "Riley" (that row carries a pill and is lit first),
//     newGo: "Add and give this line", newHint: "..." (the Someone new box),
//     at: seconds into the recording (v1.237.0: the line's own moment, so the
//       officers whose cameras were near it then are offered first),
//     whole: "Speaker 2" (v1.260.0: the list asks who that whole speaker is;
//       inside a case the case's people, those whose kept voice can be
//       compared with the speaker's first, most alike first, then the rest by
//       name; outside a case the recording's other speakers; onPick names
//       every line of the speaker),
//     notice: "..." (with whole, v1.284.0: one quiet sentence under the
//       head, that the app sorted the lines by voice and can be wrong; the
//       whole speaker's list has no foot since then, a name goes on the
//       lines a person answers for, in the host's own box),
//     back: function () {...} (on a line's own list: "Back to the whole speaker"),
//     float: element (v1.260.1: the sheet floats in front of the page by
//       this element, under it where there is room and over it where there
//       is not, kept within the window; nothing on the page moves to make
//       room for it; the phone sheet as before),
//     onPick: function (name, role) { return Promise }  (name "" means a new speaker)
//   })
//
// Since v1.283.0 (Phase 5 chapter 3; the drawing
// phase-5-some-lines-and-joining.html) the list also serves Correct multiple
// lines and a line's own list:
//     fresh: true (the list leads with "A new speaker": one with no name
//       yet, and Someone new),
//     head: html (a title and the two steps, above the question),
//     tip: "..." (a line of help under the question),
//     holders: { name: lines in hand under that name }, total: lines in hand
//       (rows say "has them now" or "has 2 of them"),
//     hearThem: function () {...} (a "Hear them" button by the question),
//     footWords: "...", backToLines: function () {...} (the foot of step 2),
//     multi: function () {...} (a "Correct multiple lines" link at the foot),
//     prefer: "Riley" (that row is lit first, with no pill),
//     stays: true (a press elsewhere on the page does not close the list),
//     besideLines: { column: element, level: function () { return element } }
//       (the list sits to the left of the transcript, level with that line,
//       so every line stays in view; where the window is too narrow it
//       floats by `float` as any list does).
//
//   Picker.sheet({ html, className, besideLines, onClick(event, box),
//     onKey(event) }) is a floating box of the host's own making, placed and
//     closed as the list is: step 1 of Correct multiple lines.
//   Picker.join({ recording, from, to, lines, theirs, line, play, float,
//     onChoice(what) }) asks the question before two speakers join.
(function () {
  function escape(text) {
    return String(text == null ? "" : text).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }

  var opened = null;   // { box, options, data, items, lit, cycle }
  var cache = {};      // recording id -> { at, data }

  // What is offered, kept a quarter of a minute; asked about one whole
  // speaker (v1.260.0) the answer carries that speaker's list as well.
  function fetchOffer(recording, whole) {
    var slot = recording + "|" + (whole || "");
    var kept = cache[slot];
    if (kept && Date.now() - kept.at < 15000) { return Promise.resolve(kept.data); }
    return fetch("/recording/" + recording + "/picker" + (whole ? "?for=" + encodeURIComponent(whole) : ""), { credentials: "same-origin" })
      .then(function (answer) { return answer.json(); })
      .then(function (data) { cache[slot] = { at: Date.now(), data: data }; return data; });
  }

  function forget(recording) {
    Object.keys(cache).forEach(function (slot) {
      if (slot.indexOf(recording + "|") === 0) { delete cache[slot]; }
    });
  }

  // Who was here when the line was said (v1.237.0): asked of the camera's
  // own file, only for a line (a moment) and only where the files give
  // names to offer. No file, no fix, or Maps off: null, and the picker is
  // as it was.
  function fetchHere(options, data) {
    if (typeof options.at !== "number" || isNaN(options.at) || !(data.wearers || []).length && !data.in_case) { return Promise.resolve(null); }
    return fetch("/recording/" + options.recording + "/path/where?t=" + encodeURIComponent(options.at.toFixed(1)), { credentials: "same-origin" })
      .then(function (answer) { return answer.ok ? answer.json() : null; })
      // Whose camera it is does not depend on where it was (v1.287.0): the
      // answer is kept without a fix, and then it places nobody but says
      // whose camera this is.
      .then(function (told) { return told && told.has_path ? told : null; })
      .catch(function () { return null; });
  }

  function lower(name) { return String(name || "").replace(/\s+/g, " ").trim().toLowerCase(); }

  // From the file's answer: this camera's own officer, and each other
  // officer's nearest camera in metres. An officer's own second camera is
  // nobody else being near.
  function hereOf(told) {
    var here = { own: "", metres: {}, reach: 50, when: "", fix: false };
    if (!told) { return here; }
    here.fix = !!told.fix;
    here.own = lower(told.wearer);
    here.reach = told.near_metres || 50;
    here.when = told.when || "";
    (told.near || []).forEach(function (one) {
      var name = lower(one.wearer);
      if (!name || one.own || name === here.own) { return; }
      if (here.metres[name] === undefined || one.metres < here.metres[name]) { here.metres[name] = one.metres; }
    });
    return here;
  }

  function awayWords(metres) { return metres < 1000 ? metres + " m away" : (metres / 1000).toFixed(1) + " km away"; }

  // What a row says of where its officer was: "" when the files do not say.
  function hereWords(here, name) {
    var key = lower(name);
    if (!key) { return ""; }
    if (key === here.own) { return "this camera's own officer"; }
    return here.metres[key] === undefined ? "" : awayWords(here.metres[key]);
  }

  function isHere(here, name) {
    var key = lower(name);
    return !!key && (key === here.own || (here.metres[key] !== undefined && here.metres[key] <= here.reach));
  }

  // Beside its card (v1.143.0, the drawing phase-5-speakers-page-breathes.html):
  // to the right of the card on a wide screen, under it on a laptop, kept
  // within the window, and placed again when the page scrolls or resizes.
  function place() {
    if (!opened || !opened.placeAt) { return; }
    var box = opened.box;
    var r = opened.placeAt.getBoundingClientRect();
    var w = box.offsetWidth || 460;
    var h = box.offsetHeight || 0;
    var vw = window.innerWidth;
    var vh = window.innerHeight;
    if (opened.floats && opened.lines) {
      // Beside the transcript, level with the first line in hand (v1.283.0),
      // so every ticked line stays in view; on a laptop the box narrows a
      // little to fit there.
      var kept = box.scrollTop;
      box.style.maxHeight = "";
      box.style.width = "";
      w = box.offsetWidth;
      h = box.offsetHeight;
      var lines = opened.lines.column.getBoundingClientRect();
      if (lines.left - w - 16 < 8 && lines.left - 24 >= 400) {
        box.style.width = (lines.left - 24) + "px";
        w = box.offsetWidth;
        h = box.offsetHeight;
      }
      if (lines.left - w - 16 >= 8) {
        if (h > vh - 16) { box.style.maxHeight = (vh - 16) + "px"; h = vh - 16; }
        var first = opened.lines.level ? opened.lines.level() : null;
        var level = first && first.isConnected ? first.getBoundingClientRect().top : lines.top;
        box.style.left = (lines.left - w - 16) + "px";
        box.style.top = Math.max(8, Math.min(level - 8, vh - h - 8)) + "px";
        if (box.scrollTop !== kept) { box.scrollTop = kept; }
        return;
      }
      if (opened.sheet) {
        // No room beside the transcript (a laptop, a recording with no
        // picture): a narrower box in the window's lower right corner, over
        // the ends of the lines and clear of their times and names; the
        // transcript scrolls under it.
        box.style.width = Math.min(360, vw - 16) + "px";
        w = box.offsetWidth;
        h = box.offsetHeight;
        if (h > vh * 0.7) { box.style.maxHeight = Math.round(vh * 0.7) + "px"; h = box.offsetHeight; }
        box.style.left = Math.max(8, vw - w - 16) + "px";
        box.style.top = Math.max(8, vh - h - 8) + "px";
        if (box.scrollTop !== kept) { box.scrollTop = kept; }
        return;
      }
    }
    if (opened.floats) {
      // In front of the page by what was pressed (v1.260.1): under it where
      // the list fits or has a fair room, over it where the room above is
      // the larger, and never taller than the room it has, scrolling inside
      // itself.
      // Measured at its full height, then given back how far it had been
      // scrolled (v1.260.2): measuring let go of that, and the list sprang
      // to its top.
      var scrolled = box.scrollTop;
      box.style.maxHeight = "";
      h = box.offsetHeight || 0;
      var under = vh - r.bottom - 14;
      var over = r.top - 14;
      var up = h > under && under < 320 && over > under;
      var room = Math.max(200, up ? over : under);
      if (h > room) { box.style.maxHeight = room + "px"; h = room; }
      box.classList.toggle("over", up);
      var x = Math.max(8, Math.min(r.left - 12, vw - w - 8));
      var y = up ? r.top - h - 6 : r.bottom + 6;
      if (y + h > vh - 8) { y = vh - h - 8; }
      if (y < 8) { y = 8; }
      box.style.left = x + "px";
      box.style.top = y + "px";
      if (box.scrollTop !== scrolled) { box.scrollTop = scrolled; }
      return;
    }
    var beside = vw >= 1500 && r.right + 12 + w <= vw - 8;
    box.classList.toggle("beside", beside);
    box.classList.toggle("below", !beside);
    var left = beside ? r.right + 12 : Math.max(8, Math.min(r.left, vw - w - 8));
    var top = beside ? r.top : r.bottom + 10;
    // Kept within the window, whatever the card's own position: a card
    // scrolled off the top still gets its picker in view.
    if (top + h > vh - 8) { top = vh - h - 8; }
    if (top < 8) { top = 8; }
    box.style.left = left + "px";
    box.style.top = top + "px";
  }

  // The page scrolled under the sheet: it is placed again. The sheet's own
  // scrolling is nothing to place it for (v1.260.2): placing it on every
  // turn of the wheel inside it threw the list back to its top.
  function onScroll(event) {
    if (opened && event && event.target && event.target.nodeType === 1 && opened.box.contains(event.target)) { return; }
    place();
  }

  // handover: another list or box of the same task follows at once, so the
  // host does not take the close for the person leaving (v1.283.0).
  function close(handover) {
    if (!opened) { return; }
    document.removeEventListener("keydown", onKey, true);
    document.removeEventListener("click", onOutside, true);
    window.removeEventListener("resize", place);
    document.removeEventListener("scroll", onScroll, true);
    if (opened.box.parentNode) { opened.box.parentNode.removeChild(opened.box); }
    var anchor = opened.options.anchor || null;
    var floated = !!opened.floats;
    var left = opened.options.onClose || null;
    opened = null;
    if (left) { left(handover === true); }
    // The page may move again, and returns to the line in hand (v1.142.1);
    // a sheet that floated moved nothing, so there is nothing to return to.
    document.dispatchEvent(new CustomEvent("picker-close", { detail: { anchor: anchor, floated: floated, handover: handover === true } }));
  }

  function onOutside(event) {
    if (opened && !opened.box.contains(event.target)) { close(); }
  }

  function items() { return opened ? Array.prototype.slice.call(opened.box.querySelectorAll(".opt[data-name], .opt[data-new], .opt[data-join]")) : []; }

  // still: light the row without bringing it into view, for a list that is
  // about to be placed (v1.260.0); the browser's own bringing into view can
  // move the whole page as well as the list.
  function light(index, still) {
    var all = items();
    if (!all.length) { return; }
    opened.lit = Math.max(0, Math.min(all.length - 1, index));
    all.forEach(function (one, n) { one.classList.toggle("focus", n === opened.lit); });
    if (!still) { all[opened.lit].scrollIntoView({ block: "nearest" }); }
  }

  function onKey(event) {
    if (!opened) { return; }
    var box = opened.box;
    var typing = box.querySelector(".newbox input");
    if (event.key === "Escape") { event.preventDefault(); close(); return; }
    // A box that stays while the page is used (v1.283.0): a key pressed in
    // a field of the page is that field's, not the list's.
    var at = event.target;
    if (at && at.nodeType === 1 && !box.contains(at) && (/^(INPUT|TEXTAREA|SELECT)$/.test(at.tagName) || at.isContentEditable)) { return; }
    if (event.ctrlKey || event.metaKey || event.altKey) { return; }
    if (opened.options.onKey && opened.options.onKey(event) === true) { event.preventDefault(); event.stopPropagation(); return; }
    if (typing && document.activeElement === typing) {
      if (event.key === "Enter") { event.preventDefault(); box.querySelector(".new-go").click(); }
      return;
    }
    if (/^[1-9]$/.test(event.key)) {
      var byKey = box.querySelector(".opt[data-key='" + event.key + "']");
      if (byKey) { event.preventDefault(); event.stopPropagation(); choose(byKey); }
      return;
    }
    if (!items().length) { return; }
    if (event.key === "ArrowDown") { event.preventDefault(); light(opened.lit + 1); return; }
    if (event.key === "ArrowUp") { event.preventDefault(); light(opened.lit - 1); return; }
    if (event.key === "Enter") {
      event.preventDefault();
      var lit = items()[opened.lit];
      if (lit) { choose(lit); }
    }
  }

  function choose(opt) {
    if (!opened || opt.classList.contains("now")) { return; }
    if (opt.dataset.new === "box") { openNewBox(); return; }
    if (opt.dataset.join) {
      // The answer to the question before two speakers join (v1.283.0).
      var answered = opened.options.onChoice;
      var what = opt.dataset.join;
      close(true);
      if (answered) { answered(what); }
      return;
    }
    var options = opened.options;
    var name = opt.dataset.new === "speaker" ? "" : opt.dataset.name;
    var done = options.onPick(name, "");
    close();
    forget(options.recording);
    return done;
  }

  function openNewBox() {
    var box = opened.box;
    var add = box.querySelector(".add");
    if (!add) { return; }
    var roles = (opened.data.roles || []);
    add.outerHTML = "<div class='newbox'>" +
      "<input type='text' maxlength='60' placeholder='Their name' aria-label='Name'>" +
      (opened.data.in_case && roles.length ? "<select aria-label='Role'><option value=''>no role</option>" + roles.map(function (r) { return "<option>" + escape(r) + "</option>"; }).join("") + "</select>" : "") +
      "<button type='button' class='primary small new-go'>" + escape(opened.options.newGo || "Add and give this line") + "</button>" +
      "<span class='small muted hint'>" + escape(opened.options.newHint || (opened.options.whole ? (opened.data.in_case ? "Makes the person in the case and names every line of this speaker here. A name already in the case joins that person." : "Names every line of this speaker on this recording.") : (opened.data.in_case ? "Makes the person in the case and a speaker on this call. A name already in the case joins that person." : "A new speaker on this recording."))) + "</span>" +
      "</div>";
    var input = box.querySelector(".newbox input");
    place();
    input.focus();
    box.querySelector(".new-go").addEventListener("click", function () {
      var name = (input.value || "").trim();
      if (!name) { input.focus(); return; }
      var select = box.querySelector(".newbox select");
      var role = select ? select.value : "";
      var options = opened.options;
      var done = options.onPick(name, role);
      close();
      forget(options.recording);
      return done;
    });
  }

  // The three samples of a speaker on this recording, one at a time (1/3,
  // 2/3, 3/3), from the host's player.
  function playSamples(name, count) {
    var card = (opened.data.on_call || []).filter(function (one) { return lower(one.name) === lower(name); })[0];
    if (!card || !card.samples || !card.samples.length || !opened.options.play) { return; }
    var n = (opened.cycle[name] || 0) % card.samples.length;
    var sample = card.samples[n];
    // Half a second either side (v1.141.0), on both pages alike.
    opened.options.play(Math.max(0, sample.start - 0.5), sample.end + 0.5);
    opened.cycle[name] = n + 1;
    if (count) { count.textContent = ((n + 1) % card.samples.length + 1) + "/" + card.samples.length; }
  }

  function playFor(opt) { playSamples(opt.dataset.name, opt.querySelector(".n")); }

  function previewFor(opt, data, from) {
    var listed = (data.people || []).concat((data.whole && data.whole.everyone) || []);
    var person = listed.filter(function (one) { return one.name === opt.dataset.name; })[0];
    if (!person || !person.sample) { return; }
    if (window.Preview && window.Preview.open) {
      // The Preview as the page's panel (v1.151.0): with the person, so the
      // panel's head names them and offers their samples on that recording.
      window.Preview.open({
        recording: person.sample.recording, seconds: person.sample.start, from: from,
        person: person.name, role: person.role || "", speaker: person.name,
        tabs: [{ recording: person.sample.recording, title: person.sample.title, start: person.sample.start }]
      });
    } else if (window.UI && window.UI.toast) {
      window.UI.toast("Their voice is in " + person.sample.title + "; open that recording to hear it.", { icon: "info" });
    }
  }

  function suggestedPill(options, name) {
    return options.suggested && name === options.suggested ? " <span class='pill acc'>suggested</span>" : "";
  }

  function row(entry, key, extra) {
    var pills = (entry.role ? " <span class='pill role'>" + escape(entry.role) + "</span>" : "") +
      (entry.system ? " <span class='pill'>not a person</span>" : "") +
      (extra || "");
    return "<div class='opt" + (entry.now ? " now" : "") + "' data-name='" + escape(entry.name) + "'" + (key ? " data-key='" + key + "'" : "") + (entry.title ? " title='" + escape(entry.title) + "'" : "") + ">" +
      "<kbd>" + (key || "") + "</kbd>" +
      "<span class='dot' style='--speaker: " + escape(entry.colour || "") + "'></span>" +
      "<span class='nm' style='--speaker: " + escape(entry.colour || "") + "'>" + escape(entry.name) + pills + "</span>" +
      "<span class='facts'>" + (entry.factsHtml || escape(entry.facts || "")) + "</span>" +
      "<span class='hear'>" + (entry.hear || "") + "</span>" +
      (entry.files ? "<span class='files'>" + escape(entry.files) + "</span>" : "") + "</div>";
  }

  // How alike two voices sound, in words and a bar (v1.260.0): the words are
  // the app's judgement by its own rule, the bar a picture of the score.
  var ALIKE = { very: "sounds very like", bit: "sounds a bit like", unsure: "hard to tell", not: "does not sound like" };
  function alikeHtml(voice) {
    if (!voice || !ALIKE[voice.word]) { return ""; }
    return "<span class='alike " + voice.word + "'>" + ALIKE[voice.word] +
      " <i title='How alike the two voices sound'><b style='width: " + (parseInt(voice.bar, 10) || 0) + "%'></b></i></span>";
  }

  function playIcon() { return window.UI && window.UI.icon ? window.UI.icon("play") : "play"; }

  function build(options, data, told) {
    var here = hereOf(told || null);
    // Whose camera made the recording is known without a moment or a fix
    // (v1.287.0; Phase 12 chapter 4, "a recording says whose camera it is").
    if (!here.own && data.camera) { here.own = lower(data.camera.name); }
    // Under a row of the first two groups whose person the files name, a
    // line of its own says where their camera was (v1.287.0; it takes the
    // place of the pill, which a long name cut short): "this camera's own
    // officer · wore BWC-1, from its path file", "4 m away · wore BWC-3,
    // from its path file", and for an officer far off as well.
    function filesLine(name) {
      var key = lower(name);
      var officer = (data.officers || []).filter(function (one) { return lower(one.name) === key; })[0];
      if (!officer && key !== here.own) { return ""; }
      var where = hereWords(here, name);
      return (where ? where + " \u00b7 " : "") + (officer ? officer.facts : "from its path file");
    }
    // The camera's own officer carries the mark beside the name as well.
    function ownPill(name) {
      return data.camera && lower(name) === lower(data.camera.name) ? " <span class='pill own-camera'>" + escape(data.camera.mark) + "</span>" : "";
    }
    var box = document.createElement("div");
    var whole = options.whole ? data.whole : null;
    box.className = "picker" + (options.compact ? " compact" : "") + (whole ? " who-is" : "");
    box.setAttribute("role", "dialog");
    var exclude = (options.exclude || []);
    var key = 0;
    var parts = [];
    if (whole) {
      // Who a whole speaker is (v1.260.0): the question, how much of the
      // recording is theirs, and their own voice to hear before choosing.
      var own = (data.on_call || []).filter(function (one) { return one.name === whole.speaker; })[0];
      parts.push("<div class='q'><b>" + escape(whole.named ? "Who is this speaker? Now " + whole.speaker : "Who is " + whole.speaker + "?") + "</b>" +
        " <span class='small muted quote'>" + whole.lines + (whole.lines === 1 ? " line" : " lines") + " on this recording</span>" +
        (own && own.samples && own.samples.length && options.play ? "<button type='button' class='hear-speaker' title='Play a sample of this speaker; press again for the next'>" + playIcon() + " Hear this speaker</button>" : "") +
        "<button type='button' class='ghost tiny x' title='Close (Esc)'>Esc</button></div>");
      // The notice (v1.284.0; Phase 5 chapter 3, "The notices"): said at the
      // moment a person is about to name, in a quiet voice.
      if (options.notice) {
        parts.push("<p class='gentle'>" + (window.UI && window.UI.icon ? window.UI.icon("info") : "") + "<span>" + escape(options.notice) + "</span></p>");
      }
      var everyone = whole.everyone || [];
      var inList = {};
      everyone.forEach(function (one) { inList[lower(one.name)] = true; });
      var personRow = function (one) {
        key += 1;
        var facts = [];
        if (one.voice) { facts.push(alikeHtml(one.voice)); }
        facts.push(escape(one.now ? "is this speaker now" : one.here ? "already on this recording" : one.recordings ? "in " + one.recordings + (one.recordings === 1 ? " recording" : " recordings") : "not heard yet"));
        // Also called is the row's own hint here: the row keeps to the
        // voice and where the person is heard, so the name stays readable.
        var called = one.also_called && one.also_called.length ? one.name + ", also called " + one.also_called.join(", ") : "";
        var card = one.here ? (data.on_call || []).filter(function (other) { return lower(other.name) === lower(one.name); })[0] : null;
        var hear = "";
        if (!one.now && card && card.samples && card.samples.length && options.play) {
          hear = "<button type='button' class='hear-one' title='Play a sample of this voice on this recording; press again for the next'>" + playIcon() + "<span class='n'>1/" + card.samples.length + "</span></button>";
        } else if (!one.now && one.sample) {
          hear = "<button type='button' class='hear-else' title='Hear this person in another recording of the case, to compare'>" + playIcon() + " Hear</button>";
        }
        return row({ name: one.name, colour: card ? card.colour : "", role: one.role, now: one.now, factsHtml: facts.join(" \u00b7 "), hear: hear, title: called, files: filesLine(one.name) }, key <= 9 ? String(key) : "", (one.now ? " <span class='pill'>now</span>" : "") + ownPill(one.name));
      };
      if (data.in_case) {
        var byVoice = everyone.filter(function (one) { return !!one.voice; });
        var rest = everyone.filter(function (one) { return !one.voice; });
        // A name on this recording that the case has no person for yet.
        (data.on_call || []).forEach(function (one) {
          if (one.named && !one.system && one.name !== whole.speaker && !inList[lower(one.name)]) {
            rest.push({ name: one.name, role: one.role, here: true, now: false, voice: null });
          }
        });
        // Where no voice gives an order, this camera's own officer stands
        // first (v1.287.0); where a voice does, the voice's order stands.
        rest = rest.filter(function (one) { return lower(one.name) === here.own; }).concat(rest.filter(function (one) { return lower(one.name) !== here.own; }));
        if (byVoice.length) {
          parts.push("<div class='grp'><div class='gh'>In this case, best voice match first</div>" + byVoice.map(personRow).join("") + "</div>");
        }
        if (rest.length) {
          parts.push("<div class='grp'><div class='gh'>In this case, no voice to compare yet</div>" + rest.map(personRow).join("") + "</div>");
        }
        if (!everyone.length && !rest.length) {
          parts.push("<div class='grp'><div class='small muted'>This case has no people yet. Someone new makes the first.</div></div>");
        }
      } else {
        var others = (data.on_call || []).filter(function (one) { return !one.system && one.name !== whole.speaker; }).map(function (one) {
          key += 1;
          var hear = one.samples && one.samples.length && options.play ? "<button type='button' class='hear-one' title='Play a sample of this voice; press again for the next'>" + playIcon() + "<span class='n'>1/" + one.samples.length + "</span></button>" : "";
          return row({ name: one.name, colour: one.colour, role: one.role, facts: one.lines + (one.lines === 1 ? " line" : " lines") + " \u00b7 the same person", hear: hear }, key <= 9 ? String(key) : "", "");
        });
        if (others.length) {
          parts.push("<div class='grp'><div class='gh'>On this recording</div>" + others.join("") + "</div>");
        }
      }
    } else {
    // A title and the two steps above the question (v1.283.0).
    if (options.head) { parts.push(options.head); }
    parts.push("<div class='q'><b>" + escape(options.question || "Whose line is this?") + "</b>" +
      (options.quote ? " <span class='small muted quote'>" + escape(options.quote) + "</span>" : "") +
      (options.hearThem ? "<button type='button' class='hear-speaker hear-them' title='" + escape(options.hearTitle || "Play these lines one after another") + "'>" + playIcon() + " " + escape(options.hearWords || "Hear them") + "</button>" : "") +
      (options.head ? "" : "<button type='button' class='ghost tiny x' title='Close (Esc)'>Esc</button>") + "</div>");
    if (options.tip) { parts.push("<div class='how'><p class='tip'>" + escape(options.tip) + "</p></div>"); }
    if (options.fresh) {
      // A new speaker comes first (v1.283.0): the commonest answer when a
      // line is under the wrong name is somebody the recording has no
      // speaker for yet.
      key += 1;
      parts.push("<div class='grp'><div class='gh'>A new speaker</div>" +
        "<div class='opt fresh' data-new='speaker' data-key='1'><kbd>1</kbd><span class='plus'>+</span><span class='nm'>A new speaker, not named yet</span>" +
        "<span class='facts'>" + (data.next_label ? "becomes " + escape(data.next_label) : "to be named afterwards") + "</span></div>" +
        "<div class='opt add' data-new='box'><span class='plus'>+</span><span class='nm'>Someone new</span><span class='facts'>type their name now</span></div></div>");
    }
    var holders = options.holders || null;
    var onCall = (data.on_call || []).map(function (one) {
      var has = holders ? (holders[one.name] || 0) : 0;
      var now = holders ? has === options.total : one.name === options.current;
      var hear = one.samples && one.samples.length && !one.system ? "<button type='button' class='hear-one' title='Play a sample of this voice; press again for the next'>" + (window.UI && window.UI.icon ? window.UI.icon("play") : "play") + "<span class='n'>1/" + one.samples.length + "</span></button>" : "";
      key += 1;
      var facts = one.lines + (one.lines === 1 ? " line" : " lines") + (!now && options.merging && !one.system ? " \u00b7 the same person" : "");
      return row({ name: one.name, colour: one.colour, role: one.role, system: one.system, now: now || exclude.indexOf(one.name) >= 0 || one.system, facts: facts, hear: hear, files: one.system ? "" : filesLine(one.name) }, one.system ? "" : String(key), (now ? " <span class='pill'>" + escape(options.currentPill || "has it now") + "</span>" : has ? " <span class='pill'>has " + has + " of them</span>" : "") + suggestedPill(options, one.name) + (one.system ? "" : ownPill(one.name)));
    });
    parts.push("<div class='grp'><div class='gh'>" + (options.fresh ? "Someone already on this recording" : "On this call") + "</div>" + (onCall.join("") || "<div class='small muted'>No other speaker on this call yet.</div>") + "</div>");
    if (data.in_case) {
      var people = (data.people || []).map(function (one) {
        key += 1;
        var facts = (one.recordings ? "in " + one.recordings + (one.recordings === 1 ? " recording" : " recordings") : "not heard yet") + (one.also_called && one.also_called.length ? " · also called " + one.also_called.join(", ") : "");
        var hear = one.sample ? "<button type='button' class='hear-else' title='Hear this person in another recording of the case'>" + (window.UI && window.UI.icon ? window.UI.icon("play") : "play") + " Preview</button>" : "";
        return row({ name: one.name, colour: "", role: one.role, facts: facts, hear: hear, files: filesLine(one.name) }, key <= 9 ? String(key) : "", suggestedPill(options, one.name) + ownPill(one.name));
      });
      if (options.fresh) {
        if (people.length) { parts.push("<div class='grp'><div class='gh'>Someone in this case, not yet on this recording</div>" + people.join("") + "</div>"); }
      } else {
      parts.push("<div class='grp'><div class='gh'>In this case, not yet on this call</div>" + (people.join("") || "<div class='small muted'>Everyone in the case is on this call already.</div>") + "</div>");
      }
    }
    }
    if (data.in_case) {
      // The names the cameras' own files give (Phase 12 chapter 4): the
      // wearer of a body camera, the driver of a unit; a name to take, never
      // a voice the app matched.
      // The officers who were here when the line was said come first
      // (v1.237.0): this camera's own officer, then whoever's camera was
      // within reach, nearest first. It orders the names and says how far;
      // it names nobody by itself.
      var offered = (data.wearers || []).slice();
      var present = offered.filter(function (one) { return isHere(here, one.name); });
      present.sort(function (a, b) {
        var x = lower(a.name) === here.own ? -1 : here.metres[lower(a.name)];
        var y = lower(b.name) === here.own ? -1 : here.metres[lower(b.name)];
        return x - y;
      });
      var elsewhere = offered.filter(function (one) { return !isHere(here, one.name); });
      // The rest nearest first where the files say how far, then the
      // officers they say nothing of, by name as before.
      elsewhere.sort(function (a, b) {
        var x = here.metres[lower(a.name)], y = here.metres[lower(b.name)];
        if (x === undefined && y === undefined) { return 0; }
        if (x === undefined) { return 1; }
        if (y === undefined) { return -1; }
        return x - y;
      });
      function wearerRow(one) {
        key += 1;
        var where = hereWords(here, one.name);
        var said = (where ? where + " \u00b7 " : "") + one.facts;
        // This camera's own officer has the longest words of any row: they
        // go on a line of their own under the name, never cut (v1.287.0).
        var own = lower(one.name) === here.own;
        return row({ name: one.name, colour: "", facts: own ? "" : said, files: own ? said : "" }, key <= 9 ? String(key) : "", suggestedPill(options, one.name));
      }
      if (present.length) {
        // Without a fix nobody is placed, and the group holds this camera's
        // own officer alone (v1.287.0).
        parts.push("<div class='grp here'><div class='gh'>" + (here.fix ? "Here when this was said" + (here.when ? ", " + escape(here.when) : "") : "This camera's own officer, from its path file") + "</div>" + present.map(wearerRow).join("") + "</div>");
      }
      if (elsewhere.length) {
        parts.push("<div class='grp'><div class='gh'>" + (present.length ? "Elsewhere, from the cameras' files" : "From the cameras' files") + "</div>" + elsewhere.map(wearerRow).join("") + "</div>");
      }
    }
    if (options.newSpeaker) {
      parts.push("<div class='grp'><div class='gh'>Or</div><div class='opt' data-new='speaker'><kbd></kbd><span class='dot'></span><span class='nm'>A new speaker on this call</span><span class='facts'>the next free label, to be named later</span><span class='hear'></span></div></div>");
    }
    if (!options.fresh || whole) {
      parts.push("<div class='opt add' data-new='box'><span class='plus'>+</span><span class='nm'>Someone new</span><span class='facts'>" + (data.in_case ? "a person not yet in the case" : "a speaker not on this recording") + "</span></div>");
    }
    // The feet (v1.283.0): the other ways in, as links on a line of their own.
    var links = [];
    if (whole) {
      // The whole speaker's list has no foot (v1.284.0): the sentence that
      // a name went on every line is no longer true, and the two links are
      // not needed where every line is answered for.
    } else if (options.backToLines) {
      parts.push("<div class='manage small muted'>" + escape(options.footWords || "") + " <span class='links'><a href='#' data-scope='lines'>Back to the lines</a></span></div>");
    } else if (options.back || options.multi) {
      if (options.multi) { links.push("<a href='#' data-scope='multi'>Correct multiple lines</a>"); }
      if (options.back) { links.push("<a href='#' data-scope='speaker'>Back to the whole speaker</a>"); }
      parts.push("<div class='manage small muted'>Gives this one line to whoever you choose. The other lines of " + escape(options.current || "this speaker") + " stay as they are. <span class='links'>" + links.join("") + "</span></div>");
    } else if (options.manageUrl) {
      parts.push("<div class='manage small muted'>Doesn't sound right? <a href='" + escape(options.manageUrl) + "'>Manage speakers</a> is where a sample can be corrected.</div>");
    }
    box.innerHTML = parts.join("");
    opened = { box: box, options: options, data: data, lit: 0, cycle: {} };
    var anchor = options.anchor;
    var beside = options.beside && window.innerWidth >= 600 ? options.beside : null;
    var floatAt = !beside && options.float && options.float.isConnected && window.innerWidth >= 600 ? options.float : null;
    if (beside || floatAt) {
      document.body.appendChild(box);
      opened.placeAt = beside || floatAt;
      opened.floats = !!floatAt;
      if (floatAt) { box.classList.add("floats"); }
      if (floatAt && options.besideLines && options.besideLines.column) { opened.lines = options.besideLines; }
      place();
      window.addEventListener("resize", place);
      document.addEventListener("scroll", onScroll, true);
    }
    else if (anchor && anchor.parentNode) { anchor.parentNode.insertBefore(box, anchor.nextSibling); }
    else { document.body.appendChild(box); box.classList.add("floating"); }
    // The first pickable row is lit; for a Split, "a new speaker" is, so one
    // Enter does what Split did before the picker; a suggested name is lit
    // first wherever it sits (v1.143.0).
    var all = items();
    var first = all.findIndex(function (one) { return one.dataset.new === "speaker"; });
    if (first < 0) { first = all.findIndex(function (one) { return !one.classList.contains("now"); }); }
    var wanted = options.suggested || options.prefer;
    if (wanted) {
      var hinted = all.findIndex(function (one) { return one.dataset.name === wanted && !one.classList.contains("now"); });
      if (hinted >= 0) { first = hinted; }
    }
    light(first < 0 ? 0 : first, !!whole || !!floatAt);
    // Voices first (v1.145.0): a name the words point at, matching no row,
    // opens Someone new with it typed, so taking the hint is one press.
    if (options.prefill && !all.some(function (one) { return one.dataset.name === options.prefill; })) {
      openNewBox();
      var typed = box.querySelector(".newbox input");
      if (typed) { typed.value = options.prefill; typed.select(); }
    }
    box.addEventListener("click", function (event) {
      var hearOne = event.target.closest(".hear-one");
      var hearElse = event.target.closest(".hear-else");
      var opt = event.target.closest(".opt");
      // The whole speaker or this one line (v1.260.0): the other list.
      var scope = event.target.closest("[data-scope]");
      if (scope) {
        event.preventDefault();
        var other = { line: options.oneLine, speaker: options.back, multi: options.multi, lines: options.backToLines }[scope.dataset.scope];
        close(true);
        if (other) { other(); }
        return;
      }
      if (event.target.closest(".hear-them")) { if (options.hearThem) { options.hearThem(); } return; }
      if (event.target.closest(".hear-speaker")) { playSamples(whole.speaker, null); return; }
      if (event.target.closest(".x")) { close(); return; }
      if (event.target.closest(".newbox")) { return; }
      if (hearOne && opt) { playFor(opt); return; }
      if (hearElse && opt) { previewFor(opt, data, hearElse); return; }
      if (opt) { choose(opt); }
    });
    document.addEventListener("keydown", onKey, true);
    if (!options.stays) { window.setTimeout(function () { document.addEventListener("click", onOutside, true); }, 0); }
    // The page holds still while the picker is open (v1.142.1): following
    // would scroll to a sample as it plays and take the row with it.
    document.dispatchEvent(new CustomEvent("picker-open", { detail: { anchor: anchor || null, floated: !!floatAt } }));
    if (!beside && !floatAt) { box.scrollIntoView({ block: "nearest" }); }
  }

  // A floating box of the host's own making (v1.283.0), placed and closed as
  // the list is: step 1 of Correct multiple lines, where the lines are
  // ticked in the transcript and the box only counts them. It stays while
  // the page is used; Esc, or its own Cancel, closes it.
  function sheet(options) {
    close(true);
    var box = document.createElement("div");
    box.className = "picker who-is floats " + (options.className || "");
    box.setAttribute("role", "dialog");
    box.innerHTML = options.html;
    opened = { box: box, options: options, data: {}, lit: 0, cycle: {}, sheet: true, floats: true };
    opened.placeAt = options.float && options.float.isConnected ? options.float : (options.besideLines ? options.besideLines.column : document.body);
    if (options.besideLines && options.besideLines.column) { opened.lines = options.besideLines; }
    document.body.appendChild(box);
    place();
    window.addEventListener("resize", place);
    document.addEventListener("scroll", onScroll, true);
    box.addEventListener("click", function (event) {
      if (event.target.closest(".x")) { event.preventDefault(); close(); return; }
      if (options.onClick) { options.onClick(event, box); }
    });
    document.addEventListener("keydown", onKey, true);
    document.dispatchEvent(new CustomEvent("picker-open", { detail: { anchor: null, floated: true } }));
    return box;
  }

  // The question before two speakers join (v1.283.0): the name chosen is
  // already a speaker on this recording, and nothing moves until the person
  // says which they mean: this one line, several lines, or the two being one
  // person. Both voices can be heard first, and the line itself.
  function join(options) {
    close(true);
    return fetchOffer(options.recording, "").then(function (data) {
      if (data.error) { if (window.UI && window.UI.toast) { window.UI.toast(data.error, { problem: true, icon: "warning" }); } return; }
      var line = options.line || null;
      var count = options.lines || 0;
      var theirs = options.theirs || 0;
      function say(n, one, many) { return n + " " + (n === 1 ? one : many); }
      function has(name) {
        var card = (data.on_call || []).filter(function (one) { return lower(one.name) === lower(name); })[0];
        return !!(card && card.samples && card.samples.length && options.play);
      }
      function hear(name) {
        return has(name) ? "<button type='button' class='hear-voice' data-voice='" + escape(name) + "' title='Play a sample of this voice; press again for the next'>" + playIcon() + " " + escape(name) + "</button>" : "";
      }
      var n = 0;
      function choice(what, title, sub) {
        n += 1;
        return "<div class='opt choice' data-join='" + what + "' data-key='" + n + "'><kbd>" + n + "</kbd>" +
          "<span class='nm'>" + escape(title) + "<span class='sub'>" + escape(sub) + "</span></span></div>";
      }
      var box = document.createElement("div");
      box.className = "picker who-is join floats";
      box.setAttribute("role", "dialog");
      box.innerHTML = "<div class='q'><b>" + escape(options.to) + " is already a speaker on this recording</b>" +
        "<button type='button' class='ghost tiny x' title='Close (Esc)'>Esc</button></div>" +
        "<div class='evidence'>" +
        (line
          ? "<span class='said'><span class='mono'>" + escape(line.clock) + "</span> \u201c" + escape(line.text) + "\u201d</span>" +
            (options.play ? "<button type='button' class='hear-line' title='Play this line'>" + playIcon() + " This line</button>" : "")
          : "<span class='said'>" + say(count, "line", "lines") + " under " + escape(options.from) + ", " + theirs + " under " + escape(options.to) + "</span>") +
        hear(options.from) + hear(options.to) + "</div>" +
        "<div class='grp'><div class='gh'>Which do you mean?</div>" +
        (line ? choice("line", "Only this line is " + options.to + "'s",
          "The line at " + line.clock + " moves. " + options.from + (count > 1 ? " keeps the other " + (count - 1) + "." : " has no other line here.")) : "") +
        (line && count > 1 ? choice("run", "Several lines are " + options.to + "'s",
          "You tick them in the transcript, then they move. Other speakers' lines stay.") : "") +
        choice("all", options.from + " and " + options.to + " are one person: join them",
          (count === 1 ? "The one line" : "All " + count + " lines") + " under " + options.from + " become " + options.to + "'s, " + (count + theirs) + " in all.") +
        "</div>" +
        "<div class='manage small muted'>Nothing has changed yet. Whichever you choose, Undo puts it back." +
        (options.back ? " <span class='links'><a href='#' data-scope='back'>Back to the list</a></span>" : "") + "</div>";
      opened = { box: box, options: options, data: data, lit: 0, cycle: {}, floats: true };
      opened.placeAt = options.float && options.float.isConnected ? options.float : document.body;
      document.body.appendChild(box);
      place();
      window.addEventListener("resize", place);
      document.addEventListener("scroll", onScroll, true);
      light(0, true);
      box.addEventListener("click", function (event) {
        var voice = event.target.closest(".hear-voice");
        var opt = event.target.closest(".opt");
        if (event.target.closest("[data-scope]")) { event.preventDefault(); close(true); if (options.back) { options.back(); } return; }
        if (event.target.closest(".x")) { close(); return; }
        if (voice) { playSamples(voice.dataset.voice, null); return; }
        if (event.target.closest(".hear-line") && line) { options.play(Math.max(0, line.start - 0.3), line.end + 0.3); return; }
        if (opt) { choose(opt); }
      });
      document.addEventListener("keydown", onKey, true);
      window.setTimeout(function () { document.addEventListener("click", onOutside, true); }, 0);
      document.dispatchEvent(new CustomEvent("picker-open", { detail: { anchor: options.anchor || null, floated: true } }));
    });
  }

  function open(options) {
    close(true);
    return fetchOffer(options.recording, options.whole).then(function (data) {
      if (data.error) { if (window.UI && window.UI.toast) { window.UI.toast(data.error, { problem: true, icon: "warning" }); } return; }
      if (options.whole && !data.whole) {
        if (window.UI && window.UI.toast) { window.UI.toast("That speaker is not on this recording any more. Load the page again.", { problem: true, icon: "warning" }); }
        return;
      }
      return fetchHere(options, data).then(function (told) { build(options, data, told); });
    });
  }

  window.Picker = {
    open: open, sheet: sheet, join: join, close: function () { close(); }, forget: forget,
    place: place, box: function () { return opened ? opened.box : null; },
    isOpen: function () { return !!opened; }
  };
})();

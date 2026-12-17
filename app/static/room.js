// Room before upload (v1.291.0; the drawing phase-2-room-before-upload.html).
//
// The Upload page and Bulk transcription count the chosen files against the
// person's space before anything is sent. When they do not fit, the page
// says so at once with the choices beside it: a Raise of the person's own
// while the server has room to spare, sending only the files that fit, and
// what is using the space. Until this release the files were all sent and
// each came back Refused.
//
// The page gives this script its figures in #room-data (core/room.py) and
// calls Room.attach() with its list of chosen files. The fold "See what is
// using your space" works on any page that carries one, Home included.

(function () {
  "use strict";

  var GB = 1073741824;

  function cookie(name) {
    var found = document.cookie.match("(^|;)\\s*" + name + "\\s*=\\s*([^;]+)");
    return found ? found.pop() : "";
  }

  // A size as a person reads it: 9.1 GB, 50 GB, 640 MB.
  function size(bytes) {
    if (bytes >= GB) { return (bytes / GB).toFixed(1).replace(/\.0$/, "") + " GB"; }
    if (bytes >= 1048576) { return (bytes / 1048576).toFixed(0) + " MB"; }
    return Math.max(0, bytes / 1024).toFixed(0) + " KB";
  }

  function files(count) { return count + (count === 1 ? " file" : " files"); }

  function make(tag, className, text) {
    var node = document.createElement(tag);
    if (className) { node.className = className; }
    if (text !== undefined) { node.textContent = text; }
    return node;
  }

  // The fold, wherever it stands: its list is fetched the first time it opens.
  document.addEventListener("toggle", function (event) {
    var fold = event.target;
    if (!fold || !fold.matches || !fold.matches("details[data-room-using]")) { return; }
    if (!fold.open || fold.dataset.loaded) { return; }
    fold.dataset.loaded = "1";
    var body = fold.querySelector(".room-using-body");
    fetch(fold.dataset.roomUsing, { credentials: "same-origin" }).then(function (answer) {
      if (!answer.ok) { throw new Error("not read"); }
      return answer.text();
    }).then(function (list) {
      body.innerHTML = list;
    }).catch(function () {
      delete fold.dataset.loaded;
      body.textContent = "The list could not be read. Close this and open it again.";
    });
  }, true);

  function usingFold(address) {
    var fold = make("details", "room-using");
    fold.dataset.roomUsing = address;
    fold.appendChild(make("summary", "", "See what is using your space"));
    var body = make("div", "room-using-body");
    body.appendChild(make("p", "muted small m0", "Counting..."));
    fold.appendChild(body);
    return fold;
  }

  var holder = document.getElementById("room-data");
  var data = null;
  if (holder) {
    try { data = JSON.parse(holder.textContent); } catch (ignored) { data = null; }
  }

  // Which files fit, in the order they were chosen: a file fits when it and
  // the files taken before it are within the space it counts against. A file
  // going into somebody else's case counts against that owner's space.
  function weigh(list) {
    var spaces = {};
    var order = [];
    var over = [];
    var count = 0;
    var total = 0;
    var fits = 0;
    var fitBytes = 0;
    list.forEach(function (one) {
      if (!one.usable) { over.push(false); return; }
      count += 1;
      total += one.size;
      var key = data.cases[one.into] || "mine";
      var space = spaces[key];
      if (!space) {
        var theirs = data.others[key];
        space = spaces[key] = {
          mine: key === "mine",
          name: theirs ? theirs.name : "",
          room: theirs ? theirs.room : Math.max(0, data.mine.quota - data.mine.used),
          need: 0, taken: 0, count: 0
        };
        order.push(space);
      }
      space.need += one.size;
      space.count += 1;
      if (space.taken + one.size <= space.room) {
        space.taken += one.size;
        fits += 1;
        fitBytes += one.size;
        over.push(false);
      } else {
        over.push(true);
      }
    });
    var mine = spaces.mine || null;
    var short = order.filter(function (space) { return space.need > space.room; });
    return {
      over: over,
      count: count,
      total: total,
      fits: fits,
      fitBytes: fitBytes,
      mine: mine,
      short: short,
      held: short.length > 0,
      near: !short.length && !!mine &&
        data.mine.used + mine.need >= data.near * data.mine.quota
    };
  }

  // The Raise of one's own, as one choice: the button, and beside it either
  // what it does and what is asked in return, or why it cannot be pressed.
  function raiseChoice(verdict, best, raised) {
    var offer = data.raise;
    var box = make("div", "room-opt" + (best && offer.offered ? " best" : ""));
    var button = make("button", "btn" + (best && offer.offered ? " primary" : ""), offer.label);
    button.type = "button";
    box.appendChild(button);
    if (!offer.offered) {
      button.disabled = true;
      box.appendChild(make("p", "room-off", offer.why));
      return box;
    }
    var words = "The server has plenty of room, so you can do this yourself and carry on. " + offer.words;
    if (verdict.mine && verdict.mine.need > offer.gigabytes * GB - data.mine.used) {
      words += " Even at " + offer.gigabytes + " GB not all of these files fit; the page will mark which.";
    }
    var said = make("p", "", words);
    box.appendChild(said);
    button.addEventListener("click", function () {
      button.disabled = true;
      fetch(data.urls.raise, {
        method: "POST",
        credentials: "same-origin",
        headers: { "Accept": "application/json", "X-CSRFToken": cookie("csrftoken") }
      }).then(function (answer) {
        return answer.json().then(function (body) {
          if (!answer.ok) { throw new Error(body.error || "That did not work. Try again."); }
          return body;
        });
      }).then(function (body) {
        data = body.room;
        // The quiet line of the Raise, at the head of the page, as a page
        // opened afresh would carry it; the amber line it answers goes.
        var notice = document.getElementById("room-notice");
        if (notice && data.notice) { notice.textContent = data.notice; notice.hidden = false; }
        var top = document.getElementById("room-top");
        if (top) { top.remove(); }
        raised();
      }).catch(function (trouble) {
        said.className = "room-off";
        said.textContent = trouble.message;
      });
    });
    return box;
  }

  function overWords(verdict) {
    var lines = [];
    verdict.short.forEach(function (space) {
      var by = size(space.need - space.room);
      var one = space.count === 1;
      if (space.mine) {
        var all = space.count === verdict.count;
        lines.push(
          (one
            ? (all ? "The file you chose is " : "The file going into your own space is ")
            : (all ? "The " + files(space.count) + " you chose are " : "The " + files(space.count) + " going into your own space are ")) +
          size(space.need) + ". You have " + size(space.room) + " of your " + size(data.mine.quota) +
          " left, so " + (one ? "it is " : "they are ") + by + " over."
        );
      } else {
        lines.push(
          space.count + " of these files " + (one ? "goes" : "go") + " into a case of " + space.name +
          "'s and count" + (one ? "s" : "") + " against " + space.name + "'s space, which has " +
          size(space.room) + " left; " + (one ? "it is " : "they are ") + by + " over."
        );
      }
    });
    return lines;
  }

  function card(verdict, handlers) {
    var box = make("section", "room-card");
    var mineShort = !!verdict.mine && verdict.mine.need > verdict.mine.room;
    var title = mineShort
      ? (verdict.count === 1 ? "This file needs more space than you have" : "These files need more space than you have")
      : "These files need more space than " + verdict.short[0].name + " has";
    box.appendChild(make("h3", "", title));
    var lines = overWords(verdict);
    lines[lines.length - 1] += " Nothing has been sent and nothing is lost. Choose what to do:";
    lines.forEach(function (line) { box.appendChild(make("p", "", line)); });

    var choices = make("div", "room-opts");
    if (mineShort && data.raise.shown) { choices.appendChild(raiseChoice(verdict, true, handlers.raised)); }

    var fits = make("div", "room-opt");
    var only = make("button", "btn", "Send only what fits");
    only.type = "button";
    fits.appendChild(only);
    var others = verdict.count - verdict.fits;
    if (verdict.fits) {
      fits.appendChild(make("p", "",
        verdict.fits + " of the " + files(verdict.count) + " (" + size(verdict.fitBytes) + ") " +
        (verdict.fits === 1 ? "fits" : "fit") + " now. The other " + (others === 1 ? "one is" : others + " are") +
        " marked below and " + (others === 1 ? "stays" : "stay") + " on your computer for later."));
      only.addEventListener("click", handlers.onlyWhatFits);
    } else {
      only.disabled = true;
      fits.appendChild(make("p", "room-off", verdict.count === 1
        ? "The file does not fit in the space that is left."
        : "None of these files fits in the space that is left."));
    }
    choices.appendChild(fits);
    if (mineShort) { choices.appendChild(usingFold(data.urls.using)); }
    box.appendChild(choices);
    return box;
  }

  // Past 80 per cent with these files, and they still fit: the Upload page
  // chapter's own line, now with the choices.
  function nearLine(verdict, handlers) {
    var box = make("div", "notice warn room-line");
    var after = data.mine.used + verdict.mine.need;
    box.appendChild(make("p", "",
      "You are close to your storage space: " + Math.round(after / GB) + " of " +
      Math.round(data.mine.quota / GB) + " GB after this batch."));
    var choices = make("div", "room-opts");
    if (data.raise.shown) { choices.appendChild(raiseChoice(verdict, false, handlers.raised)); }
    choices.appendChild(usingFold(data.urls.using));
    box.appendChild(choices);
    return box;
  }

  function attach(page) {
    var mount = document.getElementById("room");
    if (!data || !mount || !page || !page.list) {
      return { check: function () { return false; }, added: function () {}, refused: function () { return false; } };
    }
    var said = "";
    var justRaised = false;
    var last = "";

    function mark(verdict) {
      Array.prototype.forEach.call(page.list.children, function (line, index) {
        var pill = line.querySelector(".room-pill");
        if (verdict.over[index] && !pill) {
          pill = make("span", "pill warn room-pill", "Does not fit yet");
          var about = line.querySelector(".quiet");
          if (about && about.nextSibling) { line.insertBefore(pill, about.nextSibling); }
          else { line.appendChild(pill); }
        } else if (!verdict.over[index] && pill) {
          pill.remove();
        }
        line.classList.toggle("room-over", !!verdict.over[index]);
      });
    }

    function check() {
      var list = page.files();
      var verdict = weigh(list);
      mark(verdict);

      var handlers = {
        raised: function () { justRaised = true; page.redraw(); },
        onlyWhatFits: function () {
          var mineOnly = verdict.short.every(function (space) { return space.mine; }) && !!verdict.mine;
          var gone = verdict.count - verdict.fits;
          said = files(verdict.fits) + ", " + size(verdict.fitBytes) + ". " +
            (verdict.fits === 1 ? "It fits" : "They fit") +
            (mineOnly ? ", with " + size(verdict.mine.room - verdict.mine.taken) + " of your " + size(data.mine.quota) + " left after " + (verdict.fits === 1 ? "it" : "them") : "") +
            ". The other " + (gone === 1 ? "one was not taken; it is" : gone + " were not taken; they are") +
            " still on your computer.";
          var out = [];
          verdict.over.forEach(function (isOver, index) { if (isOver) { out.push(index); } });
          page.remove(out);
        }
      };

      if (justRaised) {
        justRaised = false;
        said = verdict.held || !verdict.mine ? "" :
          files(verdict.count) + ", " + size(verdict.total) + ". " +
          (verdict.count === 1 ? "It fits" : "They fit") + ": you have " +
          size(verdict.mine.room) + " of your " + size(data.mine.quota) + " left.";
      }
      if (verdict.held) { said = ""; }

      // Drawn again only when what it says has changed, so a fold somebody
      // opened, or a button they are about to press, is not swept away by a
      // keystroke in a title box.
      var now = JSON.stringify([verdict.held, verdict.near, verdict.over, verdict.total, said, data.mine, data.raise.offered, data.raise.why]);
      if (now !== last) {
        last = now;
        mount.textContent = "";
        if (verdict.held) {
          mount.appendChild(card(verdict, handlers));
        } else {
          if (said && verdict.count) { mount.appendChild(make("p", "muted small room-fits", said)); }
          if (verdict.near && verdict.count) { mount.appendChild(nearLine(verdict, handlers)); }
        }
      }
      // The amber line the page opened with says the same with less, so it
      // steps aside while this one stands.
      var top = document.getElementById("room-top");
      if (top) { top.hidden = verdict.count > 0 && (verdict.held || verdict.near); }
      return verdict.held;
    }

    return {
      check: check,
      // New files were chosen: what was said about the last set is stale.
      added: function () { said = ""; },
      // The app refused the batch for space after all (the figures had moved
      // since the page counted): take the fresh ones, and say whether the
      // card now explains it.
      refused: function (fresh) {
        if (!fresh) { return false; }
        data = fresh;
        page.redraw();
        return weigh(page.files()).held;
      }
    };
  }

  window.Room = { attach: attach };
})();

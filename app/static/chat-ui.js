// The one Chat, drawn the same wherever it appears: the viewer's Chat panel,
// grounded in one transcript, and the case page's Chat tab, grounded in every
// transcript in the case. The page that mounts it owns the state and the
// polling; this draws the conversation and turns what a person does into the
// calls the page gave it. Starter questions when there is nothing yet, a
// conversation of bubbles and cards, citations as play pills with the line
// they point to, an honest wait, Try again, and a list of earlier chats.

(function () {
  "use strict";

  function escape(text) {
    return String(text === undefined || text === null ? "" : text)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;").replace(/'/g, "&#39;");
  }

  function cookie(name) {
    var found = document.cookie.match("(^|;)\\s*" + name + "\\s*=\\s*([^;]+)");
    return found ? found.pop() : "";
  }

  function post(url, body) {
    return fetch(url, {
      method: "POST",
      headers: { "X-CSRFToken": cookie("csrftoken"), "Content-Type": "application/json" },
      body: JSON.stringify(body || {})
    }).then(function (answer) {
      return answer.json().then(function (said) { return { ok: answer.ok, said: said }; });
    });
  }

  // A time as a person reads it in a pill: "12:45", or "1:02:45" past an hour.
  function shortClock(clock) {
    var parts = clock.split(":");
    if (parts.length === 3 && parseInt(parts[0], 10) === 0) { return parts[1] + ":" + parts[2]; }
    if (parts.length === 3) { return String(parseInt(parts[0], 10)) + ":" + parts[1] + ":" + parts[2]; }
    return clock;
  }

  // The answer's text, made readable: escaped, then simple lists, bold, and
  // short lines that end in a colon as headings. Nothing else is interpreted.
  function inline(text, cite) {
    var html = escape(text).replace(/\*\*([^*]+)\*\*/g, "<b>$1</b>");
    return cite(html);
  }

  function body(text, cite) {
    var lines = text.split("\n");
    var html = "";
    var list = null;
    lines.forEach(function (raw) {
      var line = raw.trim();
      if (!line) { if (list) { html += "</" + list + ">"; list = null; } return; }
      var bullet = line.match(/^(?:[-*•]\s+|\d+[.)]\s+)(.*)$/);
      if (bullet) {
        var kind = /^\d/.test(line) ? "ol" : "ul";
        if (list !== kind) { if (list) { html += "</" + list + ">"; } html += "<" + kind + ">"; list = kind; }
        html += "<li>" + inline(bullet[1], cite) + "</li>";
        return;
      }
      if (list) { html += "</" + list + ">"; list = null; }
      var plain = line.replace(/^#+\s*/, "").replace(/\*\*/g, "");
      if (plain.length <= 60 && plain.endsWith(":")) {
        html += "<p class='heading'>" + escape(plain.slice(0, -1)) + "</p>";
        return;
      }
      html += "<p>" + inline(line.replace(/^#+\s*/, ""), cite) + "</p>";
    });
    if (list) { html += "</" + list + ">"; }
    return html;
  }

  function when(iso) {
    if (!iso) { return ""; }
    var date = new Date(iso);
    if (isNaN(date.getTime())) { return ""; }
    var today = new Date();
    var sameDay = date.toDateString() === today.toDateString();
    var time = date.toTimeString().slice(0, 5);
    if (sameDay) { return time; }
    return date.getDate() + " " + date.toLocaleString(undefined, { month: "short" }) + " " + time;
  }

  function mount(root, options) {
    if (!root) { return null; }
    var state = null;
    var currentChat = null;
    var pending = {};        // question asked, not yet in the state, by chat id
    var startedAt = {};      // when a running turn was first seen, by turn id
    var pendingSince = 0;    // when the question not yet in the state was sent
    var lastHtml = "";       // what the body holds, so a poll that changes nothing redraws nothing
    var lastList = "";       // the same for the list of chats
    var ticker = null;
    var followBottom = true;

    root.classList.add("chat-ui");
    root.innerHTML =
      "<div class='chat-head'>" +
        "<button type='button' class='small' data-act='new'>New chat</button>" +
        "<details class='chat-list'><summary class='small'>Earlier chats</summary><ul></ul></details>" +
        "<span class='grow'></span>" +
        "<span class='chat-tools' hidden>" +
          "<a class='btn small' data-act='export' href='#'>Export to Word</a>" +
          "<button type='button' class='ghost small danger' data-act='delete'>Delete chat</button>" +
        "</span>" +
      "</div>" +
      "<div class='chat-body'></div>" +
      "<div class='chat-foot'>" +
        "<div class='row asking'>" +
          "<textarea rows='1' class='grow' aria-label='Your question'></textarea>" +
          "<button type='button' class='primary small' data-act='ask'>Ask</button>" +
        "</div>" +
        "<p class='muted tiny foot-hint'>Enter to ask, Shift+Enter for a new line." +
          (options.crossLink ? " <a href='" + escape(options.crossLink.href) + "'>" + escape(options.crossLink.text) + "</a>" : "") +
        "</p>" +
      "</div>";

    var head = root.querySelector(".chat-head");
    var list = root.querySelector(".chat-list ul");
    var listBox = root.querySelector(".chat-list");
    var tools = root.querySelector(".chat-tools");
    var bodyBox = root.querySelector(".chat-body");
    var askBox = root.querySelector("textarea");
    var askButton = root.querySelector("[data-act='ask']");

    function theChat() {
      if (!state || !state.chats || !state.chats.length) { return null; }
      var found = null;
      state.chats.forEach(function (one) { if (one.id === currentChat) { found = one; } });
      if (!found) {
        // Your own newest chat first (v1.126.0): on a shared case a colleague's
        // chat never opens by itself; with none of yours, the starters.
        var shared = state.chats.some(function (one) { return one.yours === false; });
        var mine = state.chats.filter(function (one) { return one.yours !== false; });
        if (shared && !mine.length) { return null; }
        found = (shared ? mine : state.chats)[0];
        currentChat = found.id;
      }
      return found;
    }

    // A citation the app matched becomes a play pill: the recording's name
    // when there are several, the time, and the line it points to on hover.
    // A report's paragraph (Phase 8 chapter 4, part 2): the same pattern in
    // every chat, drawn as a document pill whose preview is the paragraph.
    var DOC_CITE = /\[[^\]\n]{1,120}?, page \d+, paragraph \d+\]/g;
    function docCiter(citations) {
      return function (html) {
        return html.replace(DOC_CITE, function (whole) {
          var where = citations && citations[whole];
          if (!where || where.kind !== "document") { return whole; }
          return "<a href='" + escape(where.href || "#") + "' class='cite doc' data-doc='1' data-para-card='1' data-doc-url='" + escape(String(where.href || "").split("?")[0]) + "'" +
            " data-title='" + escape(where.title) + "' data-page='" + where.page + "' data-para='" + where.para + "'" +
            " data-text='" + escape(where.text || "") + "' data-before='" + escape(where.before || "") + "' data-after='" + escape(where.after || "") + "'" +
            (where.ocr ? " data-ocr='1'" : "") + " title='" + escape((where.text || "").slice(0, 200)) + "'>" +
            "<svg class='i' aria-hidden='true'><use href='#i-document'></use></svg> " + escape(where.title) + ", page " + where.page + ", para " + where.para + "</a>";
        });
      };
    }

    function citer(citations) {
      var docs = docCiter(citations);
      return function (html) {
        html = docs(html);
        return html.replace(options.citationPattern, function (whole) {
          var where = options.citation(whole, citations || {});
          if (!where) { return whole; }
          if (where.removed) {
            return "<span class='cite removed' title='This recording has left the case'>" + whole + " (recording removed)</span>";
          }
          var title = where.line ? " title='" + escape(where.line) + "'" : "";
          var label = (where.name ? escape(where.name) + ", " : "") + shortClock(where.clock);
          return "<a href='" + escape(where.href || "#") + "' class='cite play" + (where.camera ? " camera" : "") + (where.loose ? " loose" : "") + "'" +
            (where.seconds !== undefined ? " data-seconds='" + where.seconds + "'" : "") +
            // The preview under the answer (Phase 7 chapter 5): what it plays and where it opens.
            (where.media ? " data-media='" + escape(where.media) + "'" : "") +
            (where.recording ? " data-recording='" + escape(where.recording) + "'" : "") +
            (where.name ? " data-title='" + escape(where.name) + "'" : "") +
            (where.line ? " data-line='" + escape(where.line) + "'" : "") +
            (where.all ? " data-all='" + escape(where.all) + "'" : "") + title + ">" +
            "<svg class='i' aria-hidden='true'><use href='#i-" + (where.camera ? "camera" : "play") + "'></use></svg> " + label + "</a>" +
            // All cameras (Phase 6 chapter 1): the incident page at that moment.
            (where.all ? " <a href='" + escape(where.all + (where.line ? "&cite=" + encodeURIComponent(where.recording) : "")) + "' class='cite all' title='Every camera of the incident at this moment, with this line ready as an event'>all cameras</a>" : "");
        });
      };
    }

    function grow() {
      askBox.style.height = "auto";
      askBox.style.height = Math.min(160, askBox.scrollHeight) + "px";
    }

    function sinceOf(turn) {
      if (!turn) { return pendingSince || Date.now(); }
      var since = startedAt[turn.id] || (turn.asked_at ? new Date(turn.asked_at).getTime() : Date.now());
      startedAt[turn.id] = since;
      return since;
    }

    function secondsSince(since) {
      return Math.max(0, Math.round((Date.now() - since) / 1000));
    }

    // The seconds counter beside the waiting dot, advanced in place once a
    // second. Redrawing the whole body for it made a fresh dot each second,
    // whose pulse restarted from dim: a flash, not a breath.
    function tick() {
      bodyBox.querySelectorAll(".waiting .seconds").forEach(function (one) {
        one.textContent = secondsSince(Number(one.dataset.since));
      });
    }

    function waiting(turn) {
      var since = sinceOf(turn);
      var line = (turn && turn.reading) || options.readingLine(state);
      // The office's own figure for this question (v1.95.0), when the turn
      // carries one; the page's fixed words for a turn from before.
      var E = (turn && turn.expectation) || {};
      var usual = E.words || options.expectation;
      var expect = (turn && turn.parts_done !== undefined && turn.parts)
        ? "Part " + turn.parts_done + " of " + turn.parts + " read" + (E.words ? " \u00b7 " + E.words : "")
        : usual;
      var over = E.words && window.Expectation && window.Expectation.isOver(E) ? E.over_words : "";
      return "<div class='waiting'><span class='thinking' aria-hidden='true'><i></i><i></i><i></i></span>" +
        "<span class='grow'>" + escape(line) + "</span>" +
        "<span class='muted tiny'>" + (expect ? escape(expect) + " &middot; " : "") +
        "<span class='seconds' data-since='" + since + "'></span> s" +
        (over ? " &middot; " + escape(over) : "") + "</span></div>";
    }

    // On a shared case the list opens on your chats, everyone's a tab away
    // (v1.126.0); a chat without the field (a recording's) is yours.
    var listTab = "mine";
    function drawList(chat) {
      var chats = state.chats || [];
      var shared = chats.some(function (one) { return one.yours === false; });
      var mine = chats.filter(function (one) { return one.yours !== false; });
      var shown = shared && listTab === "mine" ? mine : chats;
      var others = chats.filter(function (one) { return !chat || one.id !== chat.id; });
      listBox.hidden = chats.length < 2 && !others.length;
      var listHtml = "";
      if (shared) {
        listHtml += "<li class='whose'><button type='button' class='whose-tab" + (listTab === "mine" ? " on" : "") + "' data-tab='mine'>Mine <span class='count'>" + mine.length + "</span></button>" +
          "<button type='button' class='whose-tab" + (listTab === "all" ? " on" : "") + "' data-tab='all'>Everyone's <span class='count'>" + chats.length + "</span></button></li>";
      }
      listHtml += shown.map(function (one) {
        var count = one.turns ? one.turns.length : 0;
        var who = shared && listTab === "all" ? "<b>" + (one.yours ? "You" : escape(one.asked_by || "Somebody")) + "</b> &middot; " : "";
        return "<li><button type='button' class='thread" + (chat && one.id === chat.id ? " on" : "") +
          "' data-chat='" + one.id + "'><span class='name'>" + escape(one.name) + "</span>" +
          "<span class='muted tiny'>" + who + (one.started ? escape(when(one.started)) + " &middot; " : "") +
          count + " question" + (count === 1 ? "" : "s") + "</span></button></li>";
      }).join("");
      if (shared && listTab === "mine" && !mine.length) {
        listHtml += "<li class='muted tiny whose-none'>No chat of yours yet. New chat starts one; Everyone's has the team's.</li>";
      }
      if (shared) {
        listHtml += "<li class='muted tiny whose-foot'>" + (listTab === "mine" ? "Your chats on this case. Everyone with the case can open them." : "Every chat on this case, newest first.") + "</li>";
      }
      if (listHtml !== lastList) {
        list.innerHTML = listHtml;
        lastList = listHtml;
      }
      var summary = listBox.querySelector("summary");
      summary.textContent = chat ? "Chats (" + chats.length + ")" : "Earlier chats";
    }

    function draw() {
      if (!state) { return; }
      var chat = theChat();
      var canAsk = state.reachable && (options.canAsk ? options.canAsk(state) : true);
      head.querySelector("[data-act='new']").disabled = !state.reachable;
      head.querySelector("[data-act='new']").title = state.reachable ? "" : state.unavailable_line;
      drawList(chat);

      var atBottom = bodyBox.scrollHeight - bodyBox.scrollTop - bodyBox.clientHeight < 40;
      var html = "";
      var grounding = options.grounding ? options.grounding(state) : "";
      // The starter questions are the office's own, from the state; an office
      // that keeps the list empty gets the grounding line and the box alone.
      var starters = state.starters || [];
      if (!chat || !chat.turns.length) {
        html += "<div class='starters'>" +
          (grounding ? "<p class='muted small'>" + escape(grounding) + "</p>" : "") +
          (starters.length ? "<p class='small'>Try one of these, or ask your own question.</p>" +
            "<div class='chips'>" + starters.map(function (one) {
              return "<button type='button' class='chip starter' data-question='" + escape(one) + "'" + (canAsk ? "" : " disabled") + ">" + escape(one) + "</button>";
            }).join("") + "</div>" : "") +
          "</div>";
      }
      if (chat) {
        if (chat.yours === false) {
          html += "<p class='notice quiet tiny whose-notice'><b>" + escape(chat.asked_by || "A colleague") + "'s chat</b>" + (chat.started ? ", started " + escape(when(chat.started)) : "") +
            ". Everyone with the case can read it and go on with it; what you ask here is added under your name.</p>";
        }
        if (chat.notice) { html += "<p class='notice quiet tiny'><svg class='i' aria-hidden='true'><use href='#i-info'></use></svg> " + escape(chat.notice) + "</p>"; }
        if (chat.earlier) { html += "<p class='muted tiny'>" + escape(chat.earlier) + "</p>"; }
        chat.turns.forEach(function (turn) {
          html += "<div class='turn'>" +
            "<div class='bubble you'><p>" + escape(turn.question) + "</p>" +
              (turn.asked_at ? "<span class='muted tiny stamp'>" + (chat.yours === false && turn.asked_by ? (turn.yours ? "You" : escape(turn.asked_by)) + " &middot; " : "") + escape(when(turn.asked_at)) + "</span>" : "") + "</div>";
          if (turn.state === "queued" || turn.state === "running") {
            html += waiting(turn);
          } else if (turn.state === "failed") {
            html += "<div class='card answer problem'><p>" + escape(turn.said) + "</p>" +
              "<button type='button' class='small again' data-question='" + escape(turn.question) + "'>Try again</button></div>";
          } else {
            html += "<div class='card answer'>" + body(turn.answer, citer(turn.citations)) +
              (turn.cut_short ? "<p class='muted tiny'>The answer was cut short. Ask for the rest, or ask a narrower question.</p>" : "") +
              "<div class='row tools'><button type='button' class='ghost tiny copy' data-answer='" + escape(turn.answer) + "'>Copy</button>" +
              (turn.answered_at ? "<span class='muted tiny'>" + escape(when(turn.answered_at)) + "</span>" : "") +
              // What it read (Phase 9 chapter 6, v1.163.0): the Case Chat's turns carry it.
              (turn.read_line ? "<span class='muted tiny read-line'>" + escape(turn.read_line) + "</span>" : "") + "</div></div>";
          }
          html += "</div>";
        });
        if (pending[chat.id]) {
          html += "<div class='turn'><div class='bubble you'><p>" + escape(pending[chat.id]) + "</p></div>" + waiting(null) + "</div>";
        }
      } else if (pending.__new) {
        html += "<div class='turn'><div class='bubble you'><p>" + escape(pending.__new) + "</p></div>" + waiting(null) + "</div>";
      }
      // The page polls every two seconds while an answer runs; rebuilding the
      // body on every poll made a fresh waiting dot each time, whose pulse
      // restarted. The body is rebuilt only when what it shows has changed
      // (the seconds counter is filled in afterwards, so it never counts).
      if (html !== lastHtml) {
        bodyBox.innerHTML = html;
        lastHtml = html;
      }
      tick();
      if (atBottom || followBottom) { bodyBox.scrollTop = bodyBox.scrollHeight; followBottom = false; }

      tools.hidden = !chat;
      if (chat) {
        var exportLink = tools.querySelector("[data-act='export']");
        exportLink.setAttribute("href", options.exportHref(chat.id));
        exportLink.hidden = !chat.turns.some(function (one) { return one.state === "done"; });
      }
      var busy = (chat && chat.busy) || Object.keys(pending).length > 0;
      askBox.disabled = busy || !canAsk;
      askButton.disabled = busy || !canAsk;
      askBox.placeholder = !state.reachable ? state.unavailable_line
        : (options.placeholder || "Ask anything about this recording");
      var running = busy || (chat && chat.turns.some(function (one) { return one.state === "queued" || one.state === "running"; }));
      window.clearInterval(ticker);
      ticker = running ? window.setInterval(tick, 1000) : null;
    }

    function send(chatId, question) {
      pending[chatId] = question;
      pendingSince = Date.now();
      askBox.value = "";
      grow();
      followBottom = true;
      draw();
      options.ask(chatId, question).then(function () {
        delete pending[chatId];
        return options.refresh();
      }).catch(function () {
        // The app did not take the question (v1.132.0): the box opens again
        // with the words back in it, rather than waiting for ever.
        delete pending[chatId];
        askBox.value = question;
        grow();
        draw();
        if (window.UI && window.UI.toast) { window.UI.toast("The app did not take the question. Try again.", { problem: true }); }
      });
    }

    function ask(question) {
      question = (question || askBox.value).trim();
      if (!question) { return; }
      var chat = theChat();
      if (chat) { send(chat.id, question); return; }
      pending.__new = question;
      pendingSince = Date.now();
      askBox.value = "";
      draw();
      options.newChat().then(function (id) {
        delete pending.__new;
        if (!id) { draw(); return; }
        currentChat = id;
        send(id, question);
      });
    }

    root.addEventListener("click", function (event) {
      var target = event.target;
      var newButton = target.closest("[data-act='new']");
      if (newButton) {
        options.newChat().then(function (id) { if (id) { currentChat = id; } return options.refresh(); })
          .then(function () { askBox.focus(); });
        return;
      }
      var whoseTab = target.closest(".whose-tab");
      if (whoseTab) { listTab = whoseTab.dataset.tab; lastList = ""; drawList(theChat()); listBox.open = true; return; }
      var thread = target.closest(".thread");
      if (thread) { currentChat = thread.dataset.chat; followBottom = true; listBox.open = false; draw(); return; }
      var starter = target.closest(".starter, .again");
      if (starter) { ask(starter.dataset.question); return; }
      var copy = target.closest(".copy");
      if (copy && navigator.clipboard) {
        navigator.clipboard.writeText(copy.dataset.answer).then(function () { UI.toast("Copied"); });
        return;
      }
      if (target.closest("[data-act='delete']")) {
        var chat = theChat();
        if (!chat) { return; }
        UI.confirm({ title: "Delete this chat?", body: "Its questions and answers go with it. Export first to keep a copy.", ok: "Delete chat", danger: true })
          .then(function (yes) {
            if (!yes) { return; }
            options.remove(chat.id).then(function () { currentChat = null; return options.refresh(); });
          });
        return;
      }
      var plus = target.closest(".cite-plus");
      if (plus && options.onPlus) {
        event.preventDefault();
        options.onPlus(parseFloat(plus.dataset.seconds), plus.dataset.line || "");
        return;
      }
      var doc = target.closest(".cite.doc");
      if (doc) {
        // The paragraph card (Phase 8 chapter 6) where its script is on the
        // page; the words-only preview where it is not.
        if (window.PARAGRAPH_CARD) { return; }
        event.preventDefault();
        showDocPreview(doc);
        return;
      }
      var play = target.closest(".cite.play");
      if (play && options.onCite && play.dataset.seconds !== undefined) {
        event.preventDefault();
        options.onCite(parseFloat(play.dataset.seconds), play.dataset);
        return;
      }
      // The preview (Phase 7 chapter 5): the moment plays under the answer,
      // with the line, the title, and Open for the full page.
      if (play && play.dataset.media && play.dataset.seconds !== undefined) {
        event.preventDefault();
        // The Preview over the chat (v1.98.0) where its script is on the
        // page and the recording is named; the small player otherwise.
        if (window.Preview && play.dataset.recording) {
          Array.prototype.forEach.call(root.querySelectorAll(".cite.play.previewing"), function (one) { one.classList.remove("previewing"); });
          play.classList.add("previewing");
          window.Preview.open({ recording: play.dataset.recording, seconds: parseFloat(play.dataset.seconds), from: play, seen: true });
          return;
        }
        showPreview(play);
      }
    });

    // The paragraph under the answer, with the one before and after in the
    // muted colour, the document's title and page, and Open for the page.
    function showDocPreview(doc) {
      var card = doc.closest(".card, .turn, .answer") || doc.parentNode;
      var old = root.querySelector(".chat-preview");
      if (old) { old.remove(); }
      var box = document.createElement("div");
      box.className = "chat-preview chat-preview-doc";
      box.innerHTML =
        (doc.dataset.before ? "<p class='muted small'>" + escape(doc.dataset.before) + "</p>" : "") +
        "<p class='doc-cited'>" + escape(doc.dataset.text) + "</p>" +
        (doc.dataset.after ? "<p class='muted small'>" + escape(doc.dataset.after) + "</p>" : "") +
        "<div class='row small' style='gap: 8px; align-items: baseline; flex-wrap: wrap'>" +
        "<b>" + escape(doc.dataset.title) + "</b><span class='muted grow'>page " + escape(doc.dataset.page) + ", paragraph " + escape(doc.dataset.para) +
        (doc.dataset.ocr ? "; read by OCR, so check the page" : "") + "</span>" +
        "<a class='btn small' href='" + escape(doc.getAttribute("href")) + "'>Open</a>" +
        "<button type='button' class='small ghost chat-preview-close'>Close</button></div>";
      card.appendChild(box);
      box.querySelector(".chat-preview-close").addEventListener("click", function () { box.remove(); });
      if (options.onPreview) { options.onPreview(); }
      box.scrollIntoView({ block: "nearest" });
    }

    function showPreview(play) {
      var card = play.closest(".card, .turn, .answer") || play.parentNode;
      var old = root.querySelector(".chat-preview");
      if (old) { old.remove(); }
      var seconds = Math.max(0, parseFloat(play.dataset.seconds) - 10);
      var box = document.createElement("div");
      box.className = "chat-preview";
      box.innerHTML =
        "<video controls autoplay playsinline preload='metadata'></video>" +
        "<div class='row small' style='gap: 8px; align-items: baseline; flex-wrap: wrap'>" +
        "<b>" + escape(play.dataset.title || "") + "</b>" +
        "<span class='muted grow'>" + escape(play.dataset.line || "") + "</span>" +
        "<a class='btn small' href='" + escape(play.getAttribute("href")) + "'>Open</a>" +
        (play.dataset.all ? "<a class='btn small ghost' href='" + escape(play.dataset.all) + "'>All cameras</a>" : "") +
        "<button type='button' class='small ghost chat-preview-close'>Close</button></div>";
      card.appendChild(box);
      var video = box.querySelector("video");
      video.src = play.dataset.media + "#t=" + seconds;
      video.addEventListener("loadedmetadata", function () { try { video.currentTime = seconds; } catch (ignored) { /* the fragment then */ } }, { once: true });
      box.querySelector(".chat-preview-close").addEventListener("click", function () { video.pause(); box.remove(); });
      if (options.onPreview) { options.onPreview(); }
      box.scrollIntoView({ block: "nearest" });
    }

    // The chat list closes when a click lands elsewhere or Escape is pressed
    // (v1.126.2); a native fold only closed on its own heading.
    document.addEventListener("click", function (event) {
      if (listBox.open && !listBox.contains(event.target)) { listBox.open = false; }
    });
    document.addEventListener("keydown", function (event) {
      if (event.key === "Escape" && listBox.open) { listBox.open = false; }
    });
    askButton.addEventListener("click", function () { ask(); });
    askBox.addEventListener("input", grow);
    askBox.addEventListener("keydown", function (event) {
      if (event.key === "Enter" && !event.shiftKey) { event.preventDefault(); ask(); }
    });
    bodyBox.addEventListener("scroll", function () {
      followBottom = bodyBox.scrollHeight - bodyBox.scrollTop - bodyBox.clientHeight < 40;
    });

    return {
      update: function (next) { state = next; draw(); },
      focus: function () { if (!askBox.disabled) { askBox.focus(); } },
      pendingCount: function () { return Object.keys(pending).length; },
      current: function () { return theChat(); }
    };
  }

  window.ChatUI = { mount: mount, post: post, escape: escape };
})();

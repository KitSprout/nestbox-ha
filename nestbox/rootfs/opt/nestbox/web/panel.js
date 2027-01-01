// What the panel's page does beside ttyd's own script, which comes after this one (nginx's nestbox.conf puts it in).
(function () {
  "use strict";

  // A page that is open while the app restarts, for an update above all, connects again by itself and would go on with its
  // old script and font. It asks when the app started (the file "started", written by the service terminal) every 10
  // seconds, when it is shown again and when it has connected again, and loads itself anew when that has changed.
  var started;
  function ask(again) {
    fetch("started", { cache: "no-store" })
      .then(function (answer) { return answer.ok ? answer.text() : ""; })
      .then(function (now) {
        // An answer that is the first one only after a new connection may come from the new start already.
        if (now && !started && !again) started = now;
        else if (now && now !== started) location.reload();
      })
      .catch(function () {});
  }
  ask();
  setInterval(ask, 10000);
  document.addEventListener("visibilitychange", function () { if (!document.hidden) ask(); });
  var connections = 0;
  window.WebSocket = class extends WebSocket {
    constructor() {
      super(...arguments);
      this.addEventListener("open", function () { if (connections++) ask(true); });
    }
  };

  // The button for the extension dashboard, while that is installed: at the right end of the terminal's top line, one row
  // high and in the colours of the buttons below (tmux.conf). It is the page's own, as tmux cannot open a page here. It has
  // tmux start the dashboard (panel-dashboard.sh), by a key that only this page sends, and opens its page once that answers.
  // Back from there, in the same tab, the dashboard is closed again if the button started it: tmux knows its window. That
  // the button was used is kept by the page's address, as the apps of further accounts share the browser's storage.
  var page = "../ext/dashboard/", used = "nestbox-dashboard " + location.pathname, busy = false;
  var dashboard = document.createElement("a");
  dashboard.href = page;
  dashboard.textContent = "Dashboard";
  dashboard.hidden = true;
  dashboard.style.cssText = "position:fixed;z-index:10;padding:0 1ch;background:#0087af;color:#eee;font-weight:bold;" +
    "text-decoration:none;white-space:nowrap";
  function place() {
    var term = window.term, screen = document.querySelector(".xterm-screen");
    if (!term || !screen || !term.rows) return;
    var box = screen.getBoundingClientRect(), row = box.height / term.rows;
    dashboard.style.top = box.top + "px";
    dashboard.style.right = Math.max(0, document.documentElement.clientWidth - box.right) + "px";
    dashboard.style.height = dashboard.style.lineHeight = row + "px";
    dashboard.style.fontFamily = term.options.fontFamily;
    dashboard.style.fontSize = term.options.fontSize + "px";
  }
  function there(path) {
    return fetch(path, { cache: "no-store" }).then(function (answer) { return answer.ok; }, function () { return false; });
  }
  function look() {
    if (document.hidden || busy) return;
    there("dashboard").then(function (installed) { place(); dashboard.hidden = !installed && !busy; });
  }
  // Sends the key, once more after 3 seconds, as a menu of tmux that is open takes a key for itself, and waits until the
  // dashboard answers, or no longer does.
  function ask_tmux(key, running, seconds, done) {
    var tries = 0;
    busy = true;
    (function next() {
      if ((tries === 0 || tries === 6) && window.term) window.term.input(key, false);
      setTimeout(function () {
        there(page + "nestbox-mark.svg").then(function (answers) {
          if (answers !== running && ++tries < 2 * seconds) return next();
          busy = false;
          done(answers === running);
        });
      }, 500);
    })();
  }
  dashboard.addEventListener("click", function (event) {
    event.preventDefault();
    if (busy) return;
    busy = true;
    sessionStorage.setItem(used, "1");
    there(page + "nestbox-mark.svg").then(function (answers) {
      if (answers) { location.href = page; return; }
      dashboard.textContent = "Starting\u2026";
      ask_tmux("\x1b[9090~", true, 20, function (well) {
        if (well) { location.href = page; return; }
        dashboard.textContent = "Not started";
        setTimeout(function () { dashboard.textContent = "Dashboard"; }, 5000);
      });
    });
  });
  window.addEventListener("load", function () {
    document.body.appendChild(dashboard);
    look();
    at([500, 1500, 3000], place);
  });
  // Also when the browser shows the page again as it was left.
  window.addEventListener("pageshow", function () {
    busy = false;
    dashboard.textContent = "Dashboard";
    if (!sessionStorage.getItem(used)) return;
    sessionStorage.removeItem(used);
    busy = true;
    setTimeout(function () { ask_tmux("\x1b[9091~", false, 5, function () {}); }, 1000);
  });
  window.addEventListener("resize", function () { at([0, 300], place); });
  setInterval(look, 10000);
  document.addEventListener("visibilitychange", look);

  function at(times, act) {
    times.forEach(function (time) { setTimeout(act, time); });
  }

  // The terminal draws the symbols before their font is there and keeps what it drew, so it draws them again then.
  document.fonts.load("16px Nestbox Symbols", "\u23f5").then(function () {
    at([0, 500, 1500, 3000], function () {
      var term = window.term;
      if (!term) return;
      if (term.clearTextureAtlas) term.clearTextureAtlas();
      term.refresh(0, term.rows - 1);
    });
  });

  // ttyd fits the terminal when the window's size changes, but its first fit can come before the panel's frame has its
  // final width, which leaves a gap at the right: it is told so a few times after the page and the fonts are there.
  function fit() { window.dispatchEvent(new Event("resize")); }
  window.addEventListener("load", function () {
    at([100, 500, 1500, 3000], fit);
    document.fonts.ready.then(fit);
  });
})();

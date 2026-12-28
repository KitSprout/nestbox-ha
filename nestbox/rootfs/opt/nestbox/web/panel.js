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

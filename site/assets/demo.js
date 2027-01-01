"use strict";
/* The demo: one state (S) for the panel and the phone, drawn anew after each click. What a page's language changes is the
   first argument of _(): its Chinese is in zh-TW.json, by the English text. What the panel, Claude and the phone say stays English. */
var MARK = esc(document.documentElement.getAttribute("data-assets") + "mark-on-dark.svg");
var VERSION = esc(document.documentElement.getAttribute("data-version"));
function _(text, name) { return ((window.DEMO_TEXT || {})[text] || text).replace("{name}", name); }
var $ = function (id) { return document.getElementById(id); };
var T = "\uFE0E"; // the text form of a symbol, not the emoji
function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }

/* What Claude is asked in each folder, and what it answers. ok: what it wants to do first, which needs a yes. */
var TALKS = {
  config: [
    { q: "Why did the hallway light stay off last night?", a: "The automation is on, but the motion sensor was unavailable from 22:41 to 06:03. Its battery is at 4 %." },
    { q: "Warn me before a battery is empty", ok: "Edit automations.yaml", a: "Added the automation “Low batteries”. It looks at every battery at 18:00 and tells you below 10 %." },
    { q: "Which automations did not run this month?", a: "Three of 41. Two are for the summer and are turned off; the third waits for a sensor that is gone." }
  ],
  terminal: [
    { q: "Which lights are still on?", a: "Two: the kitchen and the desk." },
    { q: "Turn them off at midnight from now on", ok: "Edit automations.yaml", a: "Added the automation “Lights off at midnight”. It leaves the other lights alone." }
  ],
  website: [
    { q: "The contact form sends nothing. Fix it", ok: "Edit contact.html", a: "The form had no address to send to. It has one now, and a message for when sending fails." },
    { q: "Run the tests", a: "All 24 tests pass." }
  ],
  entry: [
    { q: "Add /config", ok: "Add the folder /config to Nestbox", add: "/config", a: "config is on the list and online. You find it under Devices." },
    { q: "How are my folders?", a: "All folders are online, and the sign-in is valid." },
    { q: "Back up Nestbox’s data", ok: "Start a backup", a: "The backup is done." }
  ],
  other: [
    { q: "What is in this folder?", a: "12 files: notes in Markdown, and a list of things to do with 5 open items." },
    { q: "Name the most urgent item", a: "“Renew the passport”, due on Friday." }
  ]
};
var ENTRY_PATH = "/data/nestbox-entry";
var STEPS = [
  ["ask", _("Ask from the phone"), _("Tap <b>terminal</b> under Devices, then the message at the bottom.")],
  ["yes", _("Answer Claude"), _("Send the second message. Claude asks first, and the panel’s top line says that a session waits.")],
  ["add", _("Add a folder"), _("Click the panel’s top line and <b>+ Add a folder</b>: it appears on the phone.")],
  ["rc", _("Press RC in the panel"), _("Choose the marked folder. A new session appears on the phone.")],
  ["sync", _("Write on either side"), _("Tap the new session on the phone. Send a message in the panel, then one on the phone: both show every message.")]
];

var INSTALL = ["integration", _("Install the integration"), _("Click the panel’s top line, then <b>+ Install the integration</b>. Type <b>y</b> and press Enter.")];

var S, ids = 0, prefix = false;
function start() {
  led = ""; shown = null;
  S = {
    run: ++ids, over: null, last: 0, cur: 0, done: {}, folders: [
      { n: "entry", p: ENTRY_PATH, on: true }, { n: "terminal", p: "/share/nestbox/terminal", on: true }],
    chats: [], wins: [], phone: { v: "home" }, push: null, fresh: null,
    ha: "none", // Home Assistant's integration: none, or restart once it is installed
    install: false, // whether the integration's installation is shown
    sync: null, sent: {} // the session of the step "sync", and the sides it was written to from
  };
  openClaude("claude", "terminal", false);
  say(_("The place to click next is marked."));
}

/* --- the state */
function folder(n) { return S.folders.find(function (f) { return f.n === n; }); }
function chat(id) { return S.chats.find(function (c) { return c.id === id; }); }
function newChat(name, service, remote) {
  var c = { id: ++ids, f: name, p: (folder(name) || { p: "/share/nestbox/terminal" }).p, title: "New session", service: service, remote: remote, st: "idle", log: [], i: 0, ok: null };
  S.chats.push(c);
  return c;
}
/* What can be asked there next; a folder that is on the list is not asked for again. */
function next(name, i) {
  var all = TALKS[name] || TALKS.other;
  while (all[i] && all[i].add && folder(all[i].add.split("/").pop())) i++;
  return i;
}
function talk(c) { if (c.st === "idle") c.i = next(c.f, c.i); return (TALKS[c.f] || TALKS.other)[c.i]; }
function openWin(name, pane) {
  S.wins.push({ id: ++ids, n: name, panes: [pane], at: 0, dir: "c", zoom: false });
  S.last = S.cur; S.cur = S.wins.length - 1;
}
function openClaude(name, folderName, remote) {
  if (S.wins.length > 5) { say(_("The demo stops at six windows. Close one with its x.")); return null; }
  var c = newChat(folderName, false, remote);
  openWin(name, { k: "claude", c: c.id });
  return c;
}
function endChat(c) {
  S.chats = S.chats.filter(function (o) { return o !== c; });
  if (S.phone.id === c.id) S.phone = { v: "home" };
  if (S.push === c.id) S.push = null;
  if (S.sync === c.id) { S.sync = null; S.sent = {}; }
}
function endPane(p) { var c = p.k === "claude" && chat(p.c); if (c) endChat(c); }
function closeWin() {
  var w = S.wins[S.cur], claude = w.panes.some(function (p) { return p.k === "claude"; });
  w.panes.forEach(endPane);
  S.wins.splice(S.cur, 1);
  if (!S.wins.length) { openClaude("claude", "terminal", false); say(_("That was the last window, so a new one begins.")); }
  else { S.cur = Math.max(0, S.cur - 1); S.last = 0; say(claude ? _("The window is closed, and the Claude Code in it has ended. The folders on the phone are not affected.") : _("The window is closed.")); }
}
/* Whether this path can be added. */
function free(path) {
  var p = path.trim().replace(/\/+$/, "");
  if (p.charAt(0) !== "/" || p.length < 2) { say(_("A path begins with a slash, such as /share/recipes.")); return false; }
  var n = p.split("/").pop().toLowerCase();
  if (S.folders.some(function (f) { return f.p === p; })) { say(_("{name} is on the list already.", n)); return false; }
  if (S.folders.length > 7) { say(_("The demo stops at eight folders.")); return false; }
  return true;
}
function addFolder(path) {
  if (!free(path)) return false;
  var p = path.trim().replace(/\/+$/, ""), n = p.split("/").pop().toLowerCase();
  // As Nestbox does with a second folder of the same name.
  for (var base = n, i = 2; folder(n); i++) n = base + "-" + i;
  S.folders.push({ n: n, p: p, on: true });
  S.fresh = n;
  say(S.phone.v === "home" ? _("{name} is on Nestbox’s list, and on the phone under Devices.", n) : _("{name} is on Nestbox’s list. On the phone, tap ‹ to see it under Devices.", n));
  return true;
}
function done(k) { S.done[k] = true; }
/* Whether a question of the panel, which ends in [y/N], was answered with yes. */
function yes(o) { return /^y/i.test(o.v); }
function calm() { return matchMedia("(prefers-reduced-motion:reduce)").matches; }
/* Nestbox lists the sessions of its folders and those opened with RC, and of the latter it knows no activity. */
function listed(c) { return c.service || c.listed; }
function activity(c) { return c.service ? c.st : "idle"; }
function waiting() { return S.chats.filter(function (c) { return activity(c) === "waiting"; }).length; }
/* Whether a session can go on: one that a folder serves needs that folder online. */
function live(c) { return !c.service || Boolean(folder(c.f) && folder(c.f).on); }

/* A turn: you write, Claude works, and answers or asks first. */
function send(c, where) {
  var t = talk(c);
  if (!t || c.st !== "idle" || !live(c)) return;
  var run = S.run;
  c.log.push(["you", t.q, where]);
  if (c.title === "New session") c.title = t.q;
  c.st = "turn";
  if (where === "phone") done("ask");
  if (c.id === S.sync) {
    S.sent[where] = true;
    if (S.sent.panel && S.sent.phone) done("sync");
  }
  if (c.remote && !c.service) say(where === "panel" ? _("Sent in the panel, and the phone shows it at once.") : _("Sent on the phone, and the panel shows it at once."));
  else say(c.service ? _("Claude works at home. The panel’s overview lists the session.") : _("Claude works in this window. It is in the panel only."));
  draw();
  setTimeout(function () {
    if (S.run !== run || !chat(c.id)) return;
    if (t.ok) {
      c.st = "waiting"; c.ok = t.ok;
      if (c.remote && !(S.phone.v === "chat" && S.phone.id === c.id)) S.push = c.id;
      say(c.service ? _("Claude waits for you. The panel’s top line says so too; answer on the phone.") : c.remote ? _("Claude waits for you. Answer in the window or on the phone.") : _("Claude waits for your answer in this window."));
    } else {
      reply(c, t.a);
      if (hint() === "sync" && c.id === S.sync) {
        if (!talk(c)) done("sync");
        else say(S.sent.phone ? _("The answer is on both sides. Now send one in the panel.") : _("The answer is on both sides. Now send one on the phone."));
      }
    }
    redraw();
  }, 1500);
}
function reply(c, text) {
  c.log.push(["claude", text]); c.st = "idle"; c.ok = null; c.i++;
  if (S.push === c.id) S.push = null;
}
function answer(c, yes) {
  var t = talk(c);
  if (c.st !== "waiting") return;
  var run = S.run;
  if (c.remote) done("yes");
  if (!yes) { reply(c, "All right, nothing was changed."); c.i--; say(_("You said no, and Claude left everything as it was.")); return; }
  c.st = "turn"; c.ok = null; if (S.push === c.id) S.push = null;
  setTimeout(function () {
    if (S.run !== run || !chat(c.id)) return;
    if (t.add && !folder(t.add.split("/").pop())) addFolder(t.add);
    else say(c.remote && !c.service ? _("Done, in the window and on the phone.") : _("Done."));
    reply(c, t.a);
    if (c.id === S.sync && !talk(c)) done("sync");
    if (away()) say(_("Done. Now tap ‹ on the phone, to see its list of folders."));
    redraw();
  }, 1200);
}

/* Goes to a step: the demo begins anew, with what the steps before it leave behind. */
function goTo(step) {
  start();
  var c = null;
  var past = function (where) {
    var t = talk(c);
    c.log.push(["you", t.q, where], ["claude", t.a]);
    if (c.title === "New session") c.title = t.q;
    c.i++;
  };
  if (step > 0) { c = newChat("terminal", true, true); S.phone = { v: "chat", id: c.id }; past("phone"); done("ask"); }
  if (step > 1) { past("phone"); done("yes"); }
  if (step > 2) { S.phone = { v: "home" }; addFolder("/config"); S.fresh = null; done("add"); }
  if (step > 3) ACT.open("config");
  say(_("The place to click next is marked."));
}

/* --- what is clicked */
var ACT = {
  go: function (step) { goTo(+step); },
  // From the installation's steps below the demo: goes up to it, to where the place to click is the next one.
  show: function (what) {
    goTo(what === "add" ? 2 : 3);
    S.phone = { v: "home" }; S.install = what === "integration";
    say(_("Click the marked line at the top of the panel."));
    $("now").parentNode.scrollIntoView({ block: "start", behavior: calm() ? "auto" : "smooth" });
    $("term").focus({ preventScroll: true });
  },
  top: function () { S.over = S.over && S.over.k === "overview" ? null : { k: "overview" }; say(_("The overview: folders, sessions, usage and the sign-in. Click a folder, or anywhere else to close it.")); },
  menu: function () { S.over = S.over && S.over.k === "menu" ? null : { k: "menu" }; },
  rc: function () { S.over = { k: "rc" }; say(_("Choose a folder. Claude Code starts there, on the phone too.")); },
  manage: function () { S.over = { k: "manage" }; },
  list: function () { S.over = { k: "list" }; },
  one: function (n) { S.over = { k: "one", n: n }; },
  adding: function () { S.over = { k: "add", v: !folder("config") ? "/config" : !folder("website") ? "/share/website" : "/share/recipes" }; say(_("The path is filled in. Press Enter.")); },
  add: function () { if (free(S.over.v)) { S.over = { k: "sure", p: S.over.v, v: "" }; say(_("Type y, then press Enter.")); } },
  sure: function () {
    var o = S.over; S.over = null;
    if (!yes(o)) say(_("Nothing was changed. In the panel, only y and Enter goes on."));
    else if (addFolder(o.p)) done("add");
  },
  asking: function () { S.over = { k: "integration", v: "" }; say(_("Type y, then press Enter.")); },
  integration: function () {
    var o = S.over; S.over = null;
    if (!yes(o)) { say(_("Nothing was changed. In the panel, only y and Enter goes on.")); return; }
    S.ha = "restart"; S.install = false; say(_("The integration is in Home Assistant now. Restart it when it suits you; then a card there offers the setup."));
  },
  renaming: function () { S.over = { k: "rename", v: S.wins[S.cur].n }; },
  rename: function () { S.wins[S.cur].n = S.over.v.trim().slice(0, 16) || S.wins[S.cur].n; S.over = null; say(_("The window has its new name.")); },
  closing: function () { S.over = { k: "close" }; },
  none: function () { S.over = null; },
  plus: function () { S.over = null; if (openClaude("claude", "terminal", false)) say(_("A new window with Claude Code, in the panel only. Type /rc in it to have it on the phone.")); },
  open: function (n) {
    S.over = null;
    var c = openClaude(n, n, true);
    if (!c) return;
    c.listed = true; done("rc"); S.fresh = c.id; S.sync = c.id; S.sent = {};
    say(S.phone.v === "home" ? _("Claude Code runs in {name}, and the phone has a new session. Tap it there.", n) : _("Claude Code runs in {name}. On the phone, tap ‹ to see the new session.", n));
  },
  toRc: function () {
    var c = chat(S.wins[S.cur].panes[S.wins[S.cur].at].c);
    if (!c) return;
    c.remote = true; if (c.title === "New session") c.title = "Panel session";
    c.log.push(["note", "Remote Control is on. Go on here or on your phone."]);
    say(_("This conversation is on the phone now, under Sessions."));
  },
  shell: function () {
    S.over = null;
    var w = S.wins[S.cur], i = S.wins.findIndex(function (o) { return o.mark; });
    if (w.mark) { if (S.wins[S.last] && S.last !== S.cur) { var b = S.last; S.last = S.cur; S.cur = b; } say(_("Back in the window from before.")); return; }
    if (i >= 0) { S.last = S.cur; S.cur = i; } else { openWin("bash", { k: "shell" }); S.wins[S.cur].mark = true; }
    say(_("A shell. Press $ again to go back."));
  },
  win: function (i) { S.over = null; if (+i !== S.cur) { S.last = S.cur; S.cur = +i; } say(_("The other windows keep running.")); },
  x: function () { S.over = null; closeWin(); },
  split: function (d) {
    S.over = null;
    var w = S.wins[S.cur];
    if (w.panes.length > 1) { say(_("The demo stops at two parts in a window.")); return; }
    w.panes.push({ k: "shell" }); w.at = 1; w.dir = d; w.zoom = false;
    say(_("A shell beside Claude, in the same folder. Click a part to work in it."));
  },
  zoom: function () { S.over = null; var w = S.wins[S.cur]; w.zoom = !w.zoom; say(w.zoom ? _("This part fills the window. The other one is still there.") : _("Both parts are back.")); },
  askPane: function () { S.over = { k: "pane" }; },
  closePane: function () { S.over = null; var w = S.wins[S.cur]; endPane(w.panes[w.at]); w.panes.splice(w.at, 1); w.at = 0; w.zoom = false; say(_("That part of the window is closed.")); },
  pane: function (i) { S.wins[S.cur].at = +i; S.over = null; },
  restart: function (n) { S.over = null; say(_("Nestbox restarts {name} once it is idle.", n)); },
  toggle: function (n) {
    var f = folder(n); f.on = !f.on; S.over = { k: "overview" };
    say(f.on ? _("{name} is online again.", n) : _("{name} is disabled: it stays on the list and is no longer under Devices.", n));
  },
  remove: function (n) {
    S.folders = S.folders.filter(function (f) { return f.n !== n; });
    S.over = { k: "overview" }; say(_("{name} is off the list and no longer under Devices. Its files stay; its sessions stay in the Claude app until you archive them.", n));
  },
  send: function (id) { var c = chat(+id); if (c) send(c, "panel"); },
  yes: function (id) { var c = chat(+id); if (c) answer(c, true); },
  no: function (id) { var c = chat(+id); if (c) answer(c, false); },
  /* the phone */
  home: function () {
    S.phone = { v: "home" };
    if (hint() === "add") say(_("Now the panel: click its top line, then + Add a folder. Keep an eye on the phone."));
    if (hint() === "rc") say(_("Now press RC in the panel, and choose a folder. Keep an eye on the phone."));
  },
  device: function (n) {
    if (S.fresh === n) S.fresh = null;
    if (S.chats.length > 9) { say(_("The demo stops at ten sessions. Start it again for more.")); return; }
    S.phone = { v: "draft", f: n }; say(_("Tap the message to send it. A session in {name} begins with it.", n));
  },
  first: function (n) {
    var c = newChat(n, true, true);
    S.phone = { v: "chat", id: c.id }; send(c, "phone");
  },
  chat: function (id) { if (S.fresh === +id) S.fresh = null; S.phone = { v: "chat", id: +id }; if (S.push === +id) S.push = null; if (hint() === "sync" && S.sync === +id) say(_("Both show the same session. Send the message in the panel.")); },
  psend: function (id) { var c = chat(+id); if (c) send(c, "phone"); }
};
function act(what) {
  var i = what.indexOf(":"), name = i < 0 ? what : what.slice(0, i);
  if (ACT[name]) { ACT[name](i < 0 ? "" : what.slice(i + 1)); draw(); lead(); }
}

/* --- drawing */
function btn(a, html, cls, label) {
  return '<button type="button" data-a="' + esc(a) + '"' + (cls ? ' class="' + cls + '"' : "") + (label ? ' aria-label="' + esc(label) + '"' : "") + ">" + html + "</button>";
}
function icon(d) { return '<svg viewBox="0 0 24 24" aria-hidden="true"><path fill-rule="evenodd" d="' + d + '"/></svg>'; }
// The sidebar's icons, as Home Assistant has them: Material Design Icons (LICENSE-material-design-icons.txt).
var ICONS = {
  Home: "M12,2A10,10 0 0,1 22,12A10,10 0 0,1 12,22A10,10 0 0,1 2,12A10,10 0 0,1 12,2M11,14H13V18H16V12H18L12,6L6,12H8V18H11V14Z",
  Energy: "M11 15H6L13 1V9H18L11 23V15Z",
  History: "M9 17H7V10H9V17M13 17H11V7H13V17M17 17H15V13H17V17M19 3H5C3.9 3 3 3.9 3 5V19C3 20.1 3.9 21 5 21H19C20.1 21 21 20.1 21 19V5C21 3.9 20.1 3 19 3Z",
  Activity: "M5,9.5L7.5,14H2.5L5,9.5M3,4H7V8H3V4M5,20A2,2 0 0,0 7,18A2,2 0 0,0 5,16A2,2 0 0,0 3,18A2,2 0 0,0 5,20M9,5V7H21V5H9M9,19H21V17H9V19M9,13H21V11H9V13Z",
  Nestbox: "M22,2C22,2 14.36,1.63 8.34,9.88C3.72,16.21 2,22 2,22L3.94,21C5.38,18.5 6.13,17.47 7.54,16C10.07,16.74 12.71,16.65 15,14C13,13.44 11.4,13.57 9.04,13.81C11.69,12 13.5,11.6 16,12L17,10C15.2,9.66 14,9.63 12.22,10.04C14.19,8.65 15.56,7.87 18,8L19.21,6.07C17.65,5.96 16.71,6.13 14.92,6.57C16.53,5.11 18,4.45 20.14,4.32C20.14,4.32 21.19,2.43 22,2Z",
  Settings: "M12,15.5A3.5,3.5 0 0,1 8.5,12A3.5,3.5 0 0,1 12,8.5A3.5,3.5 0 0,1 15.5,12A3.5,3.5 0 0,1 12,15.5M19.43,12.97C19.47,12.65 19.5,12.33 19.5,12C19.5,11.67 19.47,11.34 19.43,11L21.54,9.37C21.73,9.22 21.78,8.95 21.66,8.73L19.66,5.27C19.54,5.05 19.27,4.96 19.05,5.05L16.56,6.05C16.04,5.66 15.5,5.32 14.87,5.07L14.5,2.42C14.46,2.18 14.25,2 14,2H10C9.75,2 9.54,2.18 9.5,2.42L9.13,5.07C8.5,5.32 7.96,5.66 7.44,6.05L4.95,5.05C4.73,4.96 4.46,5.05 4.34,5.27L2.34,8.73C2.21,8.95 2.27,9.22 2.46,9.37L4.57,11C4.53,11.34 4.5,11.67 4.5,12C4.5,12.33 4.53,12.65 4.57,12.97L2.46,14.63C2.27,14.78 2.21,15.05 2.34,15.27L4.34,18.73C4.46,18.95 4.73,19.03 4.95,18.95L7.44,17.94C7.96,18.34 8.5,18.68 9.13,18.93L9.5,21.58C9.54,21.82 9.75,22 10,22H14C14.25,22 14.46,21.82 14.5,21.58L14.87,18.93C15.5,18.67 16.04,18.34 16.56,17.94L19.05,18.95C19.27,19.03 19.54,18.95 19.66,18.73L21.66,15.27C21.78,15.05 21.73,14.78 21.54,14.63L19.43,12.97Z",
  Notifications: "M21,19V20H3V19L5,17V11C5,7.9 7.03,5.17 10,4.29C10,4.19 10,4.1 10,4A2,2 0 0,1 12,2A2,2 0 0,1 14,4C14,4.1 14,4.19 14,4.29C16.97,5.17 19,7.9 19,11V17L21,19M14,21A2,2 0 0,1 12,23A2,2 0 0,1 10,21"
};
var CLAUDE = '<svg viewBox="0 0 62 46" aria-hidden="true"><path fill-rule="evenodd" d="M9 0h44v18h9v9h-9v9h-3v10h-5V36h-4v10h-5V36H26v10h-5V36h-4v10h-5V36H9v-9H0v-9h9zM15 9v9h5V9zm27 0v9h5V9z"/></svg>';

function topLine() {
  var on = S.folders.filter(function (f) { return f.on; }), n = waiting();
  return btn("top", '<img src="' + MARK + '" alt=""><span><b>Nestbox</b> ' + VERSION + '</span><span><span class="g">\u25cf</span> ' + on.length + "/" + on.length + '<i class="long"> folders online</i></span>' +
    (n ? '<span class="y">\u23f8' + T + " " + n + '<i class="long"> waiting</i></span>' : ""), "line" + ((S.install || (hint() === "add" && !away())) && !S.over ? " hot" : ""));
}
function claudePane(p) {
  var c = chat(p.c);
  if (!c) return shellPane({ f: null });
  var path = c.p, t = talk(c);
  var html = '<div class="cc">' + CLAUDE + '<div><b>Claude Code</b> <span class="d">v2.1.352</span><br><span class="d">Opus 5.5 \u00b7 Claude Max<br>' + esc(path) + (c.remote ? ' \u00b7 <span class="g">/rc</span>' : "") + "</span></div></div>";
  html += c.log.map(function (m) {
    if (m[0] === "you") return '<p class="msg' + arrived(c, m, "phone") + '"><span class="d">\u276f</span> ' + esc(m[1]) + "</p>";
    return '<p class="msg' + (m[0] === "note" ? " d" : "") + '"><span class="g">\u25cf</span> ' + esc(m[1]) + "</p>";
  }).join("");
  if (c.st === "turn") html += '<p class="msg y">\u273b Working\u2026</p>';
  if (c.st === "waiting") html += '<div class="ask"><span class="y">' + esc(c.ok) + "?</span>" + btn("yes:" + c.id, "\u276f 1. Yes") + btn("no:" + c.id, "&nbsp; 2. No") + "</div>";
  html = '<div class="out">' + html + "</div>";
  var line = c.st !== "idle" ? '<span class="d">\u276f</span>' : t ? btn("send:" + c.id, "\u276f " + esc(t.q), turnOf("panel", c) ? "hot" : "", "Send: " + t.q) : '<span class="d">\u276f The demo has no more to ask here.</span>';
  html += '<div class="in">' + line + "</div>";
  return html + '<div class="mode">\u23f5\u23f5'.replace(/\u23f5/g, "\u23f5" + T) + ' auto mode on <span class="d">(shift+tab to cycle)</span>' +
    (c.remote ? "" : " " + btn("toRc", '<span class="bl">type /rc</span>', "", "Type /rc: show this conversation on the phone")) + "</div>";
}
function arrived(c, m, from) { return c.st === "turn" && m[2] === from && m === c.log[c.log.length - 1] ? " arrived" : ""; }
function shellPane() {
  return '<div class="out"><p class="msg"><span class="g">#</span> nestbox folders</p><p style="white-space:pre;overflow:auto">' +
    S.folders.map(function (f) { return esc(f.n.padEnd(12) + (f.on ? "enabled   " : "disabled  ") + f.p); }).join("\n") + '</p><p class="msg" style="margin-top:12px"><span class="g">#</span> \u2588</p></div>';
}
// An entry of a menu; its key is shown and works while the menu is open.
function keyed(html, key) { return html.replace("data-a=", 'data-k="' + key + '" data-a='); }
function entry(a, text, key) { return keyed(btn(a, "<span>" + text + '</span><span class="d">' + (key || "") + "</span>"), key || ""); }
/* The overview, line by line as the app's panel-overview.jq writes it. A box over the window, as on a wide page. */
function overview() {
  var row = function (html, a, cls) { return a ? btn(a, html, cls) : "<div>" + (html || " ") + "</div>"; };
  var head = function (t, more) { return row("") + row("<b>" + t + "</b>" + (more || "")); };
  var dim = function (t) { return '<span class="d">' + t + "</span>"; };
  var when = function (hours, year) {
    var t = new Date(Date.now() + hours * 36e5), two = function (n) { return (n < 10 ? "0" : "") + n; };
    var day = two(t.getDate()) + " " + "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(" ")[t.getMonth()];
    return year ? day + " " + t.getFullYear() : "Sun Mon Tue Wed Thu Fri Sat".split(" ")[t.getDay()] + " " + day + " " + two(t.getHours()) + ":00";
  };
  var bar = function (label, percent, hours) {
    var full = Math.floor(percent / 10);
    return row("  " + label.padEnd(14) + ' <i class="meter" style="--full:' + full + '"></i> ' + String(percent).padStart(3) + " %" + dim("  resets " + when(hours)));
  };
  var wide = Math.min(24, Math.max.apply(null, S.folders.map(function (f) { return f.n.length; })));
  var h = row('<img src="' + MARK + '" alt=""> <b>Nestbox ' + VERSION + " on homeassistant</b>") + head("Folders") + S.folders.map(function (f) {
    var n = S.chats.filter(function (c) { return c.f === f.n && listed(c); }).length;
    return row("  " + (f.on ? '<span class="g">\u25cf</span>' : dim("\u25cb")) + " " + esc(f.n.slice(0, 24).padEnd(wide)) + "  " + (f.on ? "online" : "disabled") + (n ? ", " + n + (n > 1 ? " sessions" : " session") : "") + dim(" \u203a"), "one:" + f.n);
  }).join("") + row(dim("  + Add a folder"), "adding", hint() === "add" && !away() ? "hot" : "") +
    head("Accounts") + row("  " + '<span class="g">\u25cf</span>' + " " + "Nestbox".padEnd(18) + " this app, " + VERSION) +
    row(dim("  More accounts need the integration (below)."));
  var order = { waiting: 0, turn: 1, idle: 2 };
  var c = S.chats.filter(listed).sort(function (a, b) { return order[activity(a)] - order[activity(b)]; });
  if (c.length) h += head("Sessions") + c.slice(0, 8).map(function (x) {
    var is = activity(x), what = is === "waiting" ? '<span class="y">\u23f8' + T + " waits for you</span>" : is === "turn" ? '<span class="g">\u23f5' + T + "</span> working      " : dim("\u25cb idle         ");
    return row("  " + what + "  " + esc(x.title)) + row(dim("    " + esc(x.f) + ", opus-5-5, context " + (4 + 3 * x.log.length) + " %"));
  }).join("");
  return '<div class="over"><div class="box ov">' + h + head("Usage", "  Claude Max") + bar("5 hours", 34, 3) + bar("week", 61, 97) + head("Sign-in") + row("  valid, until " + when(600, true)) + head("Home Assistant") +
    (S.ha === "none" ? row(dim("  + Install the integration"), "asking", S.install ? "hot" : "") : row('  <span class="y">\u26a0' + T + "</span> restart it to load the integration")) + "</div></div>";
}
/* As in the panel, a question is answered by typing. What is marked: the field, then Enter once there is a y (mark). */
function question(text, o, marked) {
  return '<label for="field" style="padding:4px 10px 0;display:block">' + text + '</label><input id="field" autocomplete="off" autocapitalize="off" spellcheck="false" value="' + esc(o.v) + '"' + (marked ? ' class="' + (yes(o) ? "" : "hot") + '" data-marked' : "") + '><div class="row">' +
    btn(o.k, "Enter", marked && yes(o) ? "hot" : "") + "</div>";
}
function mark(field) {
  field.classList.toggle("hot", !yes(S.over));
  field.parentNode.querySelector(".row button").classList.toggle("hot", yes(S.over));
}
function overlay() {
  var o = S.over, w = S.wins[S.cur], h = "", cap = "", cls = "box";
  if (!o) return "";
  if (o.k === "menu") {
    cls += " menu"; cap = "Ctrl+B, then the key";
    h = entry("rc", "New nestbox claude window...", "a") + entry("shell", "Shell, and back", "b") + entry("top", "Overview and folders...", "S") +
      entry("manage", "Manage the folders...", "F") + entry("list", "Switch window...", "w") + entry("renaming", "Rename window...", ",") +
      entry("split:c", "Split left and right", "%") + entry("split:r", "Split top and bottom", "&quot;") +
      (w.panes.length > 1 ? entry("zoom", w.zoom ? "Show all panes" : "Zoom this pane", "z") : "") + "<hr>" +
      (w.panes.length > 1 ? entry("askPane", "Close this pane...", "x") : "") + entry("closing", "Close window...", "&amp;");
  } else if (o.k === "overview") {
    return overview();
  } else if (o.k === "rc" || o.k === "manage") {
    cap = o.k === "rc" ? "nestbox claude in" : "Folders of Nestbox";
    h = S.folders.filter(function (f) { return o.k === "manage" || f.on; }).map(function (f, i) {
      return keyed(btn((o.k === "rc" ? "open:" : "one:") + f.n, "<span>" + esc(f.n) + (f.on ? "" : " (disabled)") + '</span><span class="d">' + esc(f.p) + " &nbsp;" + (i + 1) + "</span>", o.k === "rc" && needsRc() && !away() && f.n === (folder("config") && folder("config").on ? "config" : first()) ? "hot" : ""), i + 1);
    }).join("");
  } else if (o.k === "one") {
    var f = folder(o.n); cap = esc(o.n);
    if (f) h = (f.on ? entry("open:" + f.n, "Open nestbox claude here", "o") + entry("restart:" + f.n, "Restart", "r") + (f.n === "entry" ? "" : entry("toggle:" + f.n, "Disable, keep it on the list", "d")) : entry("toggle:" + f.n, "Enable", "e")) +
      (f.n === "entry" ? "" : entry("remove:" + f.n, "Remove from the list, its files stay", "x"));
  } else if (o.k === "list") {
    cap = "Windows";
    h = S.wins.map(function (x, i) { return entry("win:" + i, i + 1 + ": " + esc(x.n), i === S.cur ? "*" : ""); }).join("");
  } else if (o.k === "add" || o.k === "rename") {
    cap = o.k === "add" ? "Add a folder to Nestbox" : "Rename window";
    h = '<label for="field" style="padding:4px 10px 0;display:block">' + (o.k === "add" ? "Folder:" : "New name:") + '</label><input id="field" autocomplete="off" spellcheck="false" value="' + esc(o.v) + '">' + '<div class="row">' + btn(o.k, o.k === "add" ? "Enter" : "Rename", o.k === "add" && hint() === "add" && !away() ? "hot" : "") + btn("none", "Cancel") + "</div>";
  } else if (o.k === "integration") {
    cap = "Install the integration for Home Assistant";
    h = "<p>It makes Nestbox easier to use in automations. Home Assistant loads it at its next restart, which is left to you.</p>" + question("Install it? [y/N]", o, S.install);
  } else if (o.k === "sure") {
    cap = "Add a folder to Nestbox";
    h = "<p>Add " + esc(o.p) + " and start its service; this trusts the folder and everything under it.</p>" + question("Continue? [y/N]", o, hint() === "add" && !away());
  } else if (o.k === "close" || o.k === "pane") {
    cap = o.k === "close" ? "Close this window?" : "Close this pane?";
    h = '<div class="row">' + keyed(btn(o.k === "close" ? "x" : "closePane", "Yes, close it"), "y") + keyed(btn("none", "No"), "n") + "</div>";
  }
  return '<div class="over"><div class="' + cls + '">' + (cap ? '<div class="cap">' + cap + "</div>" : "") + h + "</div></div>";
}
function panel() {
  var w = S.wins[S.cur], show = w.zoom ? [w.at] : w.panes.map(function (_, i) { return i; });
  var h = topLine() + '<div class="body' + (w.panes.length > 1 ? " many" : "") + '" style="grid-template-' + (w.dir === "c" ? "columns" : "rows") + ":repeat(" + show.length + ',minmax(0,1fr))">' +
    show.map(function (i) { var p = w.panes[i]; return '<div class="pane' + (i === w.at ? " on" : "") + '" data-p="' + i + '">' + (p.k === "claude" ? claudePane(p) : shellPane(p)) + "</div>"; }).join("") + "</div>";
  h += '<div class="bar"><div class="wins">' + S.wins.map(function (x, i) {
    var name = i + 1 + ":" + esc(x.n);
    return i === S.cur ? '<span class="on">' + btn("win:" + i, name) + btn("x", "x", "x", "Close this window") + "</span>" : btn("win:" + i, name, elsewhere(x) ? "hot" : "");
  }).join("") + '</div><div class="btns">' + btn("plus", "+", "", "New window") + btn("rc", "RC", needsRc() && !away() && !S.over ? "hot" : "", "New window with nestbox claude") + btn("shell", "$", "k", "Shell, and back") + btn("menu", "\u2261", "k", "Menu") + "</div></div>";
  return '<div class="term" id="term" tabindex="0" role="group" aria-label="The Nestbox panel">' + h + overlay() + "</div>";
}
function browser() {
  var side = function (n) { return '<div class="' + (n === "Nestbox" ? "on" : "") + '">' + icon(ICONS[n]) + n + "</div>"; };
  return '<div class="ha"><div class="side" aria-hidden="true"><div class="t">Home Assistant</div>' +
    ["Home", "Energy", "History", "Activity", "Nestbox"].map(side).join("") + '<span class="sp"></span>' + ["Settings", "Notifications"].map(side).join("") + '<div><span class="av">U</span>User</div></div>' + panel() + "</div>";
}
var NEW = '<i class="new">New</i>';
function phone() {
  var h = '<div class="stat"><span>9:41</span><span>5G</span></div>', p = S.phone, c = p.v === "chat" && chat(p.id);
  if (S.push && chat(S.push)) h += btn("chat:" + S.push, "<b>Claude needs your answer</b><small>" + esc(chat(S.push).title) + "</small>", "push");
  var f = p.v === "draft" && folder(p.f);
  if (f && f.on) {
    var q = (TALKS[f.n] || TALKS.other)[next(f.n, 0)].q;
    return h + '<div class="bar2">' + btn("home", "‹", "back" + (away() ? " hot" : ""), "Back") + "<div><b>New session</b><small>homeassistant \u00b7 " + esc(f.n) + '</small></div></div><div class="scroll"></div><div class="write">' + btn("first:" + f.n, esc(q) + " \u2191", hint() === "ask" || (hint() === "yes" && !away()) ? "hot" : "", "Send: " + q) + "</div>";
  }
  if (!c) {
    var mine = S.chats.filter(function (x) { return x.remote; });
    h += '<div class="bar2"><div style="padding-left:6px"><b>Code</b></div></div><div class="scroll">' + (mine.length ? '<h4>Sessions</h4><div class="list">' + mine.map(function (x) {
      return btn("chat:" + x.id, '<i class="dot ' + (x.st === "waiting" ? "wait" : x.st === "turn" ? "" : "idle") + '"></i><span>' + esc(x.title) + "<small>" + esc(x.f) + " \u00b7 " + (x.st === "waiting" ? "waits for you" : x.st === "turn" ? "working" : "idle") + "</small></span>" + (x.id === S.fresh ? NEW : ""), (hint() === "sync" && x.id === S.sync) || (hint() === "yes" && x === S.chats.find(asks)) ? "hot" : "");
    }).join("") + "</div>" : "") + "<h4>Devices \u203a homeassistant</h4>" + '<div class="list">' + S.folders.filter(function (f) { return f.on; }).map(function (f) {
      return btn("device:" + f.n, '<i class="dot"></i><span>' + (f.n === "entry" ? "nestbox-entry" : esc(f.n)) + "<small>" + (f.n === "entry" ? "Nestbox’s own folder" : esc(f.p)) + "</small></span>" + (f.n === S.fresh ? NEW : ""), (hint() === "ask" || (hint() === "yes" && !S.chats.some(asks))) && f.n === first() ? "hot" : "");
    }).join("") + "</div></div>";
    return h;
  }
  var t = talk(c);
  h += '<div class="bar2">' + btn("home", "‹", "back" + (away() ? " hot" : ""), "Back") + "<div><b>" + esc(c.title.length > 34 ? c.title.slice(0, 33) + "\u2026" : c.title) + "</b><small>homeassistant \u00b7 " + esc(c.f) + '</small></div></div><div class="scroll" id="talk">' +
    c.log.map(function (m) { return '<p class="' + (m[0] === "you" ? "you" + arrived(c, m, "panel") : "cl") + '">' + esc(m[1]) + "</p>"; }).join("") +
    (c.st === "turn" ? '<p class="none">Working\u2026</p>' : "") +
    (c.st === "waiting" && live(c) ? '<div class="perm"><b>' + esc(c.ok) + "?</b><div>" + btn("yes:" + c.id, "Allow", hint() === "yes" || (hint() === "sync" && c.id === S.sync) ? "hot" : "") + btn("no:" + c.id, "Deny") + "</div></div>" : "") + '</div><div class="write">' +
    (!live(c) ? "<p>This folder is not online.</p>" : c.st === "idle" && t ? btn("psend:" + c.id, esc(t.q) + " \u2191", hint() === "ask" || (hint() === "yes" && !away()) || turnOf("phone", c) ? "hot" : "", "Send: " + t.q) : "<p>" + (c.st === "idle" ? "The demo has no more to ask here." : c.st === "waiting" ? "Claude waits for your answer." : "Claude is working.") + "</p>") + "</div>";
  return h;
}
function hint() { if (S.install) return "integration"; var s = STEPS.find(function (x) { return !S.done[x[0]]; }); return s ? s[0] : ""; }
/* Whether RC is next: in its step, or when the session of the last step was closed. */
function needsRc() { return hint() === "rc" || (hint() === "sync" && !S.sync); }
/* The steps "add" and "rc" show something on the phone's list, so the phone goes back to it first. */
function away() {
  var p = S.phone;
  if (p.v === "home") return false;
  if (hint() === "sync") return p.id !== S.sync;
  if (hint() === "yes") return !(p.v === "chat" ? chat(p.id) && asks(chat(p.id)) : asksIn(p.f, 0));
  return hint() === "add" || hint() === "rc";
}
/* Whether Claude will ask for a yes in this session, or in a new one there. */
function asksIn(name, i) { return (TALKS[name] || TALKS.other).slice(next(name, i)).some(function (t) { return t.ok; }); }
function asks(c) { return c.service && live(c) && (c.st === "waiting" || asksIn(c.f, c.i)); }
/* The folder to begin in: terminal, or another one that is online. */
function first() { return ["terminal", "config", "website", "entry"].find(function (n) { return folder(n) && folder(n).on; }); }
/* Whether the session c is to be written to from that side now. */
function elsewhere(w) { return hint() === "sync" && S.phone.id === S.sync && !S.sent.panel && w.panes.some(function (p) { return p.c === S.sync; }); }
function turnOf(side, c) { return hint() === "sync" && c.id === S.sync && S.phone.id === c.id && !S.sent[side] && (side === "panel" || S.sent.panel); }
function say(text) { $("say").textContent = text; }
function draw() {
  var at = document.activeElement, key = at && at.getAttribute && at.getAttribute("data-a"), field = at && at.id === "field", inTerm = at && at.closest && at.closest("#browser"), box = key && at.closest("#app") ? "app" : key && at.closest("#try") ? "try" : "browser";
  var pos = field ? at.selectionStart : 0;
  $("browser").innerHTML = browser();
  $("app").innerHTML = phone();
  var step = hint();
  $("try").innerHTML = STEPS.map(function (x, i) {
    var is = S.done[x[0]];
    return "<li>" + btn("go:" + i, is ? "\u2713" : i + 1, is ? "done" : step === x[0] ? "now" : "", (i + 1) + ": " + x[1]).replace("<button", '<button title="' + x[1] + '"' + (step === x[0] ? ' aria-current="step"' : "")) + "</li>";
  }).join("");
  var at0 = S.install ? INSTALL : STEPS.find(function (x) { return x[0] === step; });
  $("now").innerHTML = at0 ? "<h2>" + at0[1] + "</h2><p>" + (step === "add" && away() ? _("Tap ‹ on the phone, to see its list.") + " " : "") + at0[2] + "</p>" : "<h2>" + _("That was the tour") + "</h2><p>" + _("Go on as you like: <b>≡</b> has the rest, such as splitting a window, and <b>$</b> is a shell.") + "</p>";
  Array.prototype.forEach.call(document.querySelectorAll(".out,#talk"), function (e) { e.scrollTop = e.scrollHeight; });
  var f = $("field"), next = null;
  if (f) { f.focus(); if (field) f.setSelectionRange(pos, pos); else f.select(); return; }
  if (key) Array.prototype.forEach.call($(box).querySelectorAll("[data-a]"), function (e) { if (!next && e.getAttribute("data-a") === key) next = e; });
  if (next) next.focus({ preventScroll: true });
  else if (inTerm && $("term")) $("term").focus({ preventScroll: true });
  else if (box === "app") $("app").focus({ preventScroll: true });
}

/* A redraw between the press and the release of a click would swallow the click, so it waits. */
var held = false, late = false;
function redraw() { if (held) late = true; else { draw(); lead(); } }
document.addEventListener("pointerdown", function () { held = true; });
["pointerup", "pointercancel"].forEach(function (name) {
  document.addEventListener(name, function () {
    held = false;
    setTimeout(function () { if (late && !held) { late = false; redraw(); } }, 0);
  });
});
/* Where the devices are one above the other, the page goes to what is new, then to what is to be clicked next. */
var led = "", shown = null; // the last place it went to, and the last new thing it showed
function lead() {
  if (!matchMedia("(max-width:1040px)").matches) return;
  var fresh = document.querySelector(".new"), hot = document.querySelector(".hot"), to = fresh && S.fresh !== shown ? fresh : hot;
  var key = to === fresh && fresh ? "new" + S.fresh : hot ? hot.getAttribute("data-a") : "";
  if (!to || key === led) return;
  led = key;
  to.scrollIntoView({ block: "center", behavior: calm() ? "auto" : "smooth" });
  if (to === fresh) { shown = S.fresh; setTimeout(lead, 1800); }
}

/* --- mouse and keys */
document.addEventListener("click", function (e) {
  if (e.target.closest("#again")) { start(); draw(); return; }
  var b = e.target.closest("[data-a]"), p = e.target.closest("[data-p]");
  if (b) { act(b.getAttribute("data-a")); return; }
  if (S.over && e.target.closest("#term") && (!e.target.closest(".box") || e.target.closest(".ov"))) { act("none"); return; }
  if (p && S.wins[S.cur].at !== +p.getAttribute("data-p")) act("pane:" + p.getAttribute("data-p"));
});
document.addEventListener("input", function (e) {
  if (e.target.id !== "field" || !S.over) return;
  S.over.v = e.target.value;
  if (e.target.hasAttribute("data-marked")) mark(e.target);
});
var KEYS = { c: "plus", a: "rc", b: "shell", S: "top", F: "manage", w: "list", ",": "renaming", "%": "split:c", '"': "split:r", z: "zoom", x: "askPane", "&": "closing" };
document.addEventListener("keydown", function (e) {
  if (!e.target.closest("#browser")) return;
  if (e.target.id === "field") {
    if (e.key === "Enter") { e.preventDefault(); act(S.over.k); }
    if (e.key === "Escape") act("none");
    return;
  }
  if (e.ctrlKey && (e.key === "b" || e.key === "B")) { e.preventDefault(); prefix = true; say(_("Ctrl+B: now the key.")); return; }
  if (e.key === "Shift" || e.key === "Control") return;
  if (e.key === "Escape") prefix = false;
  if (S.over && (e.key === "Escape" || e.key === "q")) { act("none"); return; }
  if (S.over && !prefix) {
    var hit = Array.prototype.find.call(document.querySelectorAll(".box [data-k]"), function (b) { return b.getAttribute("data-k") === e.key; });
    if (hit) { e.preventDefault(); act(hit.getAttribute("data-a")); }
    return;
  }
  if (prefix) {
    prefix = false;
    var a = KEYS[e.key], two = S.wins[S.cur].panes.length > 1;
    if (a && (two || (a !== "zoom" && a !== "askPane"))) { e.preventDefault(); act(a); }
  }
});
start();
draw();

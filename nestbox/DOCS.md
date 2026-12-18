# Nestbox

## First start

1. Start the app and open **Nestbox** in the sidebar (turn on **Show in sidebar** on the app page
   if it is not there).
2. The panel sets nestbox up by itself: it downloads and verifies Claude Code, then shows a sign-in
   link. Open it, sign in with a Claude account that can use Remote Control, and paste the code back.
3. The entry, nestbox's own folder, appears in the Claude app as `<host name>/entry`. Ask it there to
   add folders, or use `nestbox add <path>` in the panel's terminal.

## The panel

- Every window starts Claude Code (option **Start Claude in new windows**) in the terminal folder.
  With **Remote Control for panel sessions** on, it also appears in the Claude app.
- Press Ctrl+C twice to leave Claude; the same window becomes a shell. Type `claude` for a new
  conversation, `claude -c` to continue the last one, `/rc` inside Claude to show it in the app.
- New window: click **+** in the status line or press Ctrl+B C. Switch: click a window name or
  Ctrl+B N / P. Windows keep running when the page is closed.
- The mouse is on: hold Shift to select text. Right click opens the browser's menu (Paste).
- Your own tmux settings go in `/data/home/.tmux.local.conf`.

## Options

A changed option is applied the next time the panel is opened, since nestbox takes setting changes
only from a person at a terminal; the app log says when one is waiting. An option is applied only
when it changed, so a value you set inside nestbox (in the Claude app or the terminal) stays until
you change that option again. The Configuration tab describes each option.

## Updates

- The app version is the nestbox version it ships; nestbox never updates itself here.
- After an app update, the app runs the new nestbox's install by itself and nestbox restarts on it;
  the log ends with `now on nestbox <version>`. If the sign-in has expired, open the panel to
  finish. `nestbox status` shows the version in use.
- Claude Code updates are nestbox's (options **Claude Code updates** and **update channel**).

## Folders and files

- Home Assistant's configuration is at `/config`; `/share` and `/media` are mapped as well.
- nestbox's data is in the app's own `/data/nestbox`, Claude Code's settings and sign-in in
  `/data/claude-config`. Both are in Home Assistant backups, except the sign-in itself: sign in
  again after restoring a backup.

## Security

- nestbox and its sessions run as root in the app container, without Claude Code's sandbox (it does
  not start in the container). A session's commands can change anything mapped writable, including
  Home Assistant's configuration; your confirmations in Claude Code are the guard.
- List only folders you use. Managed settings deny Claude Code's file tools on Home Assistant's
  secrets and credentials; shell commands are not covered.
- The panel is for administrators only.

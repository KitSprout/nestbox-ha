# Home Assistant app: Nestbox

Nestbox keeps one Claude Code Remote Control service running for each folder you list, so each folder is in the
Claude app on your phone as `<host>/<folder>`, under your own Claude account, and comes back by itself after a crash,
a lost network or a restart. This app runs Nestbox on your Home Assistant host and adds a sidebar panel for its setup,
its sign-in and Claude Code in the browser. Nestbox itself is described at
[KitSprout/nestbox](https://github.com/KitSprout/nestbox).

## Installation

1. Open the app in your Home Assistant instance:

   [![Open this app in your Home Assistant instance.](https://my.home-assistant.io/badges/supervisor_addon.svg)](https://my.home-assistant.io/redirect/supervisor_addon/?addon=44225ccf_nestbox&repository_url=https%3A%2F%2Fgithub.com%2FKitSprout%2Fnestbox-ha)

2. Select **Install**, then **Start**.
3. Open **Nestbox** in the sidebar. If it is not there, turn on **Show in sidebar** on the app's page.
4. The panel sets Nestbox up: it downloads and verifies Claude Code, then shows a sign-in link. Open it, sign in with
   a Claude account that can use Remote Control, and paste the code back into the panel.
5. The entry, Nestbox's own folder, appears in the Claude app under your Home Assistant host's name. Ask the
   entry there to add folders, or run `nestbox add <path>` in the panel.

## The panel

- **Windows.** Each window runs Claude Code in the terminal folder; with **Remote Control for panel sessions** on, it
  is in the Claude app as well. Click **+** in the status line or press `Ctrl+B` `C` for a new window; click a
  window's name or press `Ctrl+B` `N` / `P` to switch. Windows keep running when the page is closed.
- **Leaving Claude.** Press `Ctrl+C` twice: the same window becomes a shell. Type `claude` for a new conversation,
  `claude -c` to continue the last one, and `/rc` inside Claude to show it in the Claude app.
- **Status line.** Nestbox's version is at the left, the windows next to it.
- **Mouse and clipboard.** The mouse is on, so hold `Shift` to select text. A right click opens the browser's menu,
  with **Paste**; `Ctrl+V` pastes too. Claude Code can copy to the clipboard; programs in the panel cannot read it.
- **Your own tmux settings** go in `/data/home/.tmux.local.conf`.
- **Sign-in.** When the Claude sign-in has expired, the panel renews it the next time it is opened. Nestbox also
  reminds you in its last week, in `nestbox status` and in the entry.

## Configuration

A changed option takes effect the next time the panel is opened, since Nestbox takes setting changes only from a
person at a terminal; the app's log says when one is waiting. An option is applied only when it changed, so a value
you set inside Nestbox, in the Claude app or the panel, stays until you change that option again.

```yaml
entry_folder: ""
terminal_folder: /share/nestbox/terminal
extra_folders:
  - /config
start_claude: true
remote_control: true
claude_updates: auto
claude_channel: stable
```

### Option: `entry_folder`

The entry's folder, where you ask Nestbox for changes in the Claude app. Empty keeps it private in the app's data
(`/data/nestbox-entry`). Used at the first setup only: moving it later needs `nestbox uninstall` and a new setup.

### Option: `terminal_folder`

Where Claude Code starts in a panel window. The default folder is created when it is missing; another missing folder
falls back to the default. Files Claude Code makes in the folder it starts in, such as `CLAUDE.md` after `/init`, stay
here rather than in Home Assistant's configuration.

### Option: `extra_folders`

More folders Claude Code in the panel works in, given to it as `--add-dir`: it reads and edits files there as in the
terminal folder, without asking for each file outside it. The default, `/config`, is Home Assistant's configuration;
remove it to have Claude Code ask before each file there. Listing a folder here trusts it: the app saves Claude
Code's workspace trust for it, so the skills, commands and agents a folder's `.claude/` holds load without the
question Claude Code would otherwise ask in each new window. Absolute paths only; a folder that does not exist is left
out with a note. Applies to each conversation started in the panel, including `claude` typed in a shell, not to commands
such as `claude mcp`. Claude Code
reads most of its `.claude/` settings only from the folder it starts in, not from these.

### Option: `start_claude`

`true`: a new panel window starts Claude Code. `false`: it opens a shell.

### Option: `remote_control`

`true`: Claude Code started in a panel window is also in the Claude app (`--remote-control`). Claude Code you start
yourself in the shell is not, until you type `/rc` in it.

### Option: `claude_updates`

`auto`: Nestbox checks for new Claude Code versions, verifies them, and switches the folders to them one at a time,
going back when one fails. `off`: Claude Code changes only when you run `nestbox update run`.

### Option: `claude_channel`

`stable` or `latest`: the Claude Code releases offered, written to Claude Code's user settings.

## Updates

- The app version is the Nestbox version it ships; a fourth number is a change of the app only. Nestbox never updates
  itself in this app, so it changes only when you update the app.
- After an app update, the app runs the new Nestbox's install by itself and Nestbox restarts on it; the log ends with
  `now on nestbox <version>`. If the Claude sign-in has expired, open the panel to finish. `nestbox status` shows the
  version in use.
- Each update restarts the app, so every folder is briefly offline together.

## The host's name

The app uses Home Assistant's host name, set in **Settings → System → Network → Host name**: the Claude app lists this
computer under it, and Nestbox takes it at the first setup as the first part of its addresses `<host>/<folder>` (in
`nestbox status` and the entry). Nestbox keeps that name when the host is renamed later; to follow, run
`nestbox settings set host_name <name>` in the panel, which restarts every folder once it is idle.

## Folders and backups

- Home Assistant's configuration is at `/config`; `/share` and `/media` are mapped as well. List only the folders you
  use.
- Nestbox's data is in the app's own `/data/nestbox`, Claude Code's settings and sign-in in `/data/claude-config`.
  Home Assistant backups of the app include them, except the sign-in itself: sign in again after a restore.

## Security

- Nestbox and its sessions run as root in the app's container, and Claude Code's sandbox does not start there. A
  session's commands can change anything mapped writable, Home Assistant's configuration included; your confirmations
  in Claude Code are the guard.
- Managed settings deny Claude Code's file tools on Home Assistant's secrets and credentials; shell commands are not
  covered by them.
- The panel is for administrators only. The Supervisor's token is not passed to the panel or to Nestbox.

## Known issues and limitations

- amd64 and aarch64. aarch64 is checked on arm64 machines in the repository's checks (the image built, the
  services started, Claude Code downloaded, verified and run), not yet on a Home Assistant host.
- A panel window's Claude Code is not one of Nestbox's services: it does not restart by itself, and it ends with its
  window.
- The terminal size is set once the page has loaded; if a gap remains at the right, resize the window or collapse
  and expand the sidebar.
- Nestbox's own limits are in its [documentation](https://github.com/KitSprout/nestbox/blob/main/docs/limits.md); the
  rows for `ha-addon` concern this app.

## Support

Open an [issue](https://github.com/KitSprout/nestbox-ha/issues) for a problem with the app, or in
[Nestbox](https://github.com/KitSprout/nestbox/issues) for one with Nestbox itself. Report a vulnerability privately,
as [SECURITY.md](https://github.com/KitSprout/nestbox-ha/blob/main/SECURITY.md) says.

## License

MIT; see [LICENSE](https://github.com/KitSprout/nestbox-ha/blob/main/LICENSE). Nestbox is an independent tool, not
made by Anthropic or the Home Assistant project.

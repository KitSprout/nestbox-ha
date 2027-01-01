# Changelog

The app version is the Nestbox version it ships; a fourth number is a change of the app only.

## 0.4.1.4

Nestbox 0.4.1, as before. The integration stays at 0.4.1.3.

### Added

- **The dashboard in the panel.** With the extension `dashboard` added (`nestbox extensions add dashboard`), **Dashboard**
  stands at the right end of the panel's top line. A click starts the dashboard and opens its page here, behind Home
  Assistant's sign-in and without a port; **‹ Terminal** leads back and closes it. See "Dashboard" under
  [The panel](https://github.com/KitSprout/nestbox-ha/blob/main/nestbox/DOCS.md#the-panel).
- The app brings `python3`, which extensions such as `dashboard` need: before, they could not be added without installing
  it or `uv` first.

## 0.4.1.3

Nestbox 0.4.1, as before. The app brings the integration 0.4.1.3.

### Changed

- Three repairs of the integration can be done where they are shown: **Restart** for a restart of Home Assistant that a
  new version of the integration waits for, **Update** for an app that is too old for it, and **Try again** for an
  account's app that was not updated. Before, they only said what to do. The repair for the restart is shown by the
  integration that runs until then, so it has its button from the update after this one.

## 0.4.1.2

Nestbox 0.4.1, as before. It needs the integration `nestbox` 0.4.1.2 or later for what is new here, and the integration
needs this app.

### Added

- **Several Claude accounts**, each in an app of its own: its own container, sign-in, folders and sessions. Add one in
  Home Assistant under **Settings → Devices & services → Nestbox → Add service → Add an account**. This app places the new
  app's files in the local apps folder, `/addons/nestbox-<name>`, and the integration installs and starts it. The
  accounts follow this app's updates and can use the same folders, `/config` too, at the same time. They are not kept
  apart from each other. See [Several accounts](https://github.com/KitSprout/nestbox-ha#several-accounts).
- The panel's overview lists the accounts under **Accounts**, with their versions and how to add one.
- In the sidebar an account's app is called "Nestbox", as this one; an option of the integration adds the account's name.

### Changed

- The options are in English only in Home Assistant; the Chinese texts are on the demo page.
- The entities an account's app writes have its name in their ids and names: `sensor.nestbox_user_status`,
  "Nestbox (user) status". This app keeps its ids.
- This app removes only states of its own entity ids; before, it removed every `sensor.nestbox_*` it did not write.

### Fixed

- An update no longer starts a folder that is disabled.
- An update that is finished in the panel restarts the folders left on the old settings also when its window is closed.

## 0.4.1

**After the update, open the Nestbox panel once,** about two minutes after the app has started; reload a page that
was open, this once. If it asks you to, sign in
to Claude again; until then your folders are offline and runs from automations end with `error`. There is no way back to an earlier version, and a restored backup
needs a sign-in too.

The update ends the sessions that are open; read "Changed" first if you have some that you want to go on with.

### Added

- Nestbox 0.4.1 instead of 0.2.3 (it includes 0.2.4, 0.3.0, 0.3.1 and 0.4.0). What the app gets from them:
  - Extensions: programs that add commands to Nestbox and tools to its sessions, added in the panel with
    `nestbox extensions add`. They can exchange messages with sessions and be given a report of the computer again and
    again. The Alpine packages one needs go into the option `apk_packages`.
  - A menu of Nestbox's settings: `nestbox settings set` without a key.
  - `nestbox login` shows which account is in use, and `nestbox inbox` what happens next with each message that waits.
- A menu, **≡**, in the panel's status line: switch, rename, split or close a window with the mouse, without knowing
  tmux. It shows the key of each, and takes the place of the hints in the status line. An **x** beside the name of the
  window in front closes it at once.
- **RC** beside **+**, and the menu, open a window with `nestbox claude` in a folder of Nestbox that you choose. The menu
  also restarts, disables and removes the folders on Nestbox's list. **$** goes to a shell and back.
- A line at the top of the panel says how many folders are online, how many sessions wait for you and when the usage is
  high. A click on it shows an overview: the folders, the open sessions, what waits for your answer, the usage and the
  sign-in. A folder in it can be clicked, to manage it, and one
  can be added.
- The panel brings the symbols of Claude Code that phones lack and showed as empty boxes.
- The options have names and descriptions in Traditional Chinese.
- The panel installs the integration `nestbox` for Home Assistant, on a click in the overview: **+ Install the integration**.
  It asks first, and leaves the restart of Home Assistant to you. A copy installed so is updated with the app; one from the
  Marketplace is not touched.
- The app and the integration `nestbox` each name the oldest version of the other they
  need. Home Assistant shows a repair when one is older.

### Changed

- The entry and the folders start with no session of their own: you open the first one in the Claude app, under Code,
  Devices, your computer. The folders are offline for about a minute during the update.
  - The sessions that opened by themselves before stay in the Claude app's list: archive them once if you do not want them.
  - To go on with sessions opened before, run in the panel, within about four hours after the update,
    `nestbox settings set folder.create_session true --folder <name>`, or for the entry
    `nestbox settings set entry.create_session true`.
  - The app hands the folders' registration with Claude on to the new way. Where Claude Code does not take it, a folder is
    offline for about five minutes instead, becomes another computer under Devices, and opens the event
    `folder_new_computer`: close it in the panel with `nestbox events ack <id>`.
- Claude Code in a panel window no longer appears in the Claude app by itself, and the option `remote_control` is gone. Use
  **RC** in the status line for a window that is there too, or type `/rc` in Claude Code.
- `Ctrl+B` `%` and `Ctrl+B` `"` open a shell beside or below what is in front, not a second Claude Code.
- When Claude refuses Remote Control to a sign-in that is valid, a new panel window says so and asks once whether to sign
  in again.

### Fixed

- An update whose install failed was logged as `now on Nestbox <version>`, and nothing finished it. The log now says that
  it did not finish, and the next panel window, or else the next start of the app, finishes it.
- An update could end Claude Code while it was renewing the sign-in, which could sign you out. The app now waits until the
  folders are up before it moves to the new Nestbox, so an update takes up to about 90 seconds longer.
- After an update of Nestbox its own folder, `entry`, stayed on the settings of the version before until it was restarted by
  hand. The app now restarts a folder that is left on them, by itself; the log says so.
- After an update of the app a browser could go on showing the panel's page of the version before. An open page now loads
  itself anew when the app has restarted.
- From Nestbox: a usage reading stands under the account it was read from, also right after a change of login, an event
  that ended or was acknowledged no longer counts as needing you, and most open events no longer stay open for good after
  the host was renamed.

## 0.2.3.2

Not released on its own: 0.4.1 is the first release with these changes.

### Added

- The app works with the new Home Assistant integration `nestbox`, which has events, actions and
  repairs. The app gives it Nestbox's state every 30 seconds and leaves the entities to it, under the same entity ids.
  Without the integration nothing changes: the app writes `sensor.nestbox_*` itself.
- Where the integration is installed but not set up, the app has Home Assistant offer its setup under
  **Settings → Devices & services**.
- A run from an automation can name its model: `model` in the event `nestbox_run` goes to Claude Code as `--model`.
- With two Nestbox apps on one Home Assistant, a request can name the one it is for: `app` in the event, the app's
  slug. An app does not answer a request that names another. The answer `nestbox_run_done` has `app` and `folder`.
- The event `nestbox_action` asks for a folder's restart, an update or a backup and is answered with
  `nestbox_action_done`. The app only passes it on when Nestbox allows programs without a terminal to do this;
  Nestbox 0.4.1 does not, so the answer is an error.

### Changed

- The option `ha_entities` decides only for the entities the app writes itself. Where the integration is set up, the
  entities come from it, whatever the option says.
- The app may take up to 30 seconds to stop, instead of 10, so that its sessions can end in order.

### Fixed

- A run from an automation with a prompt of more than about 64 KB was lost, and nobody answered it. The limit is now
  about 1 MB.
- The log no longer gets a line `Terminated` each time the app's connection to Home Assistant ends.

## 0.2.3.1

### Added

- Option `apk_packages`: Alpine packages installed at every start, so a tool such as `perl` survives app updates.
- Option `init_commands`: shell commands run at every start, before Nestbox and the panel, each stopped after 60
  seconds.
- Nestbox in Home Assistant (option `ha_entities`, on): `sensor.nestbox_*` entities for the status, the login, each
  folder, the events that need you, the sessions waiting and each usage limit, with history; no integration needed.
- Runs from automations (option `ha_runs`, on): the script in the documentation sends the event `nestbox_run`, the
  app runs `nestbox claude -p` with the prompt in a listed folder and answers with `nestbox_run_done`; one run per
  folder, 2 at once, 3 waiting, a timeout.

### Changed

- With `supervisor_api` on, sessions also get the Supervisor's socket (`SUPERVISOR_SOCKET`,
  `HOMEASSISTANT_API_SOCKET`): `ha` uses it instead of the network address the Supervisor has deprecated, and keeps
  working when the Supervisor stops giving apps a token.
- The local apps folder is mapped under its current name, `local_apps`, still at `/addons`: the Supervisor no
  longer warns about the legacy map type `addons`. This needs Supervisor 2026.07.1 or later, which knows that name.

### Security

- The Supervisor's socket needs no token and stays in the container, so with `supervisor_api` off a session that
  looks for it still reaches both APIs. The option now decides what sessions are handed; the documentation no longer
  says that turning it off keeps sessions away from the APIs.
- With `ha_runs` on, whoever can fire the event `nestbox_run` or start the documentation's script can have Claude
  Code answer a prompt in a listed folder, without your confirmations: see the documentation's Security section.

## 0.2.3

### Changed

- Nestbox 0.2.3 instead of 0.2.1 (it includes 0.2.2). What the app gets from them:
  - `nestbox claude` opens Claude Code by hand in a listed folder or below one, in the version Nestbox verified.
    The panel's `claude` is unchanged and still starts in any folder.
  - `nestbox folders states`: when each folder came online, went offline or changed otherwise, and why.
  - Every `--json` answer that is an object has `schema`; the fields other programs may rely on are documented.
  - `nestbox logs --since` takes days, such as `7d`; a command's help marks the commands under it that take
    options.

### Fixed

- From Nestbox: a short network fault no longer marks a folder as down when the next heartbeat succeeds, and after
  the host's clock was set the hooks and tools of running sessions are no longer refused.

## 0.2.1.12

### Added

- Option `supervisor_api`, on by default: every session, in the panel or from the Claude app, gets the
  Supervisor's token.
- The `ha` command: Home Assistant CLI 6.2.0, checked by its SHA-256.
- With the token, the Supervisor API with the manager role and Home Assistant's API.

### Fixed

- Nestbox's sessions start with the environment of a login shell, as on other systems; Nestbox could not find the
  shell and used its own, filtered environment, with a warning in its log.

### Security

- With `supervisor_api` on, which is the default, a session can install, update, start and stop apps, this one
  included, and read and change Home Assistant's state through its API. Turn the option off and restart the app to
  keep sessions away from both APIs: the restart ends every session, and no session after it has the token.
- The token is kept out of the app's backups.

## 0.2.1.11

### Added

- The local apps folder is mapped at `/addons`, writable, to develop Home Assistant apps from the panel. A session
  can write local apps there; the Supervisor runs one only after you install it from the app store.

### Security

- A session in the panel can write in `/addons`, including the code of local apps, which the Supervisor builds and
  runs with the access each app asks for once you install or update it there. Read what a local app asks for before
  installing it.

## 0.2.1.10

### Fixed

- Claude Code no longer warns at start that two of the app's deny rules never match: the `Write` rules for
  `.git/config` and `.git/hooks` go, as the `Edit` rules for the same paths already cover writing.

## 0.2.1.9

### Changed

- The sidebar icon is a feather (`mdi:feather`) instead of the bird, which looked like another brand's logo.
- The logo on the app's page is the README's logo, wider and with less margin, so it shows larger there.

### Fixed

- `claude` and `claude -c` work again in the panel's shell after Claude Code exits (the login shell reset `PATH`).

## 0.2.1.8

### Added

- Option `extra_folders`: more folders for Claude Code in the panel (`--add-dir`), `/config` by default.
- aarch64 (64-bit Arm), from the `nestbox-linux-arm64` release binary, checked the same way.

### Changed

- The Claude app lists the app under Home Assistant's host name instead of its container name, and a new install
  of Nestbox takes the same name; an install set up before keeps its name (see "The host's name" in the
  documentation).
- The sidebar icon is a bird, as in Nestbox's logo.
- The documentation: one section per option, updates, the host's name, folders, security and limits.

### Removed

- The `host_name` option. On an install that had it saved, the Supervisor's log says the option is not in the
  schema; the warning does no harm.

### Security

- After this update Claude Code in the panel also works in `/config`, which the app trusts for it: Claude Code reads
  files there without asking and loads the skills, commands, agents and enabled plugins of `/config/.claude/`. Take
  `/config` off `extra_folders` to keep the earlier behaviour.

## 0.2.1.7

### Added

- The app's own repository: its name in the store, option names and descriptions, documentation, icon and logo.

## 0.2.1.6

### Added

- Nestbox 0.2.1, from the release binary checked against the release's signed `SHA256SUMS`.
- A sidebar panel: the first setup, sign-in renewal, and Claude Code in tmux windows, in the Claude app with Remote
  Control.
- Options for the host name, the entry folder, the terminal folder, Remote Control and Claude Code updates, applied
  when they change.
- An app update moves an existing install to the new Nestbox by itself.
- Home Assistant's configuration at `/config`.

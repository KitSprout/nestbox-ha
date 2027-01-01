<div align="center">

<img alt="Nestbox" src="brand/nestbox-logo-light.svg#gh-light-mode-only" width="420">
<img alt="Nestbox" src="brand/nestbox-logo-dark.svg#gh-dark-mode-only" width="420">

<br><br>

[![App version](https://img.shields.io/badge/dynamic/yaml?url=https%3A%2F%2Fraw.githubusercontent.com%2FKitSprout%2Fnestbox-ha%2Fmain%2Fnestbox%2Fconfig.yaml&query=%24.version&label=app&color=B9582B)](nestbox/CHANGELOG.md)
[![Integration version](https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fraw.githubusercontent.com%2FKitSprout%2Fnestbox-ha%2Fmain%2Fcustom_components%2Fnestbox%2Fmanifest.json&query=%24.version&label=integration&color=B9582B)](https://github.com/KitSprout/nestbox-ha/releases)
[![License: MIT](https://img.shields.io/github/license/KitSprout/nestbox-ha?label=license)](LICENSE)
[![Architecture](https://img.shields.io/badge/arch-amd64%20%7C%20aarch64-B9582B)](#install)
[![Home Assistant app and integration](https://img.shields.io/badge/Home%20Assistant-app%20%2B%20integration-4A4540)](#install)

**English** | [繁體中文](README.zh-TW.md)

</div>

**Keeps Claude Code Remote Control running for your folders, on your Home Assistant host.**

[Nestbox](https://github.com/KitSprout/nestbox) keeps one Claude Code Remote Control service running for each folder you
list. Each folder is in the Claude app on your phone, under **Code → Devices** and your Home Assistant host, in your own
Claude account, and comes back by itself after a crash, a lost network or a restart. The same sessions are in the Claude
app on your computer and at [claude.ai/code](https://claude.ai/code). This repository holds two parts for Home Assistant:

- **The app** runs Nestbox on your Home Assistant host, with a panel for setup, sign-in and Claude Code. It is what you
  install, and works on its own.
- **The integration** makes Nestbox easier to use in automations: an action, events, ready-made notifications and
  repairs. You can add it at any time, from the app's panel.

<p align="center">
  ▶️ <a href="https://kitsprout.github.io/nestbox-ha/">Try the demo</a> ·
  📖 <a href="nestbox/DOCS.md">App documentation</a> ·
  📝 <a href="nestbox/CHANGELOG.md">App changelog</a> ·
  🛠️ <a href="docs/development.md">Development</a> ·
  🐦 <a href="https://kitsprout.github.io/nestbox/">Nestbox</a>
</p>

<p align="center">
  <img alt="The Nestbox panel in Home Assistant with its overview of folders, sessions and usage, beside a phone that lists the same sessions and folders in the Claude app" src="docs/images/panel.png">
</p>

## What you can do with it

- **Work in your folders from your phone or your computer**, in the Claude app, Home Assistant's configuration included if
  you list it. What you write on one device is on the others.
- **Give Claude files and screenshots**: attach them in the Claude app or at claude.ai/code. The panel takes text only.
- **Use Claude Code in the browser**: each window of the panel keeps running when the page is closed. Open, switch and
  split windows, add folders and see how Nestbox is with the mouse or a finger; there is nothing to know of tmux.
- **Be told when you are needed**: a session waits for you, the sign-in has ended, a folder is down. The integration
  brings blueprints for this.
- **Let automations ask Claude Code**: a prompt in one of your folders, and the answer in a variable. With the
  integration this is an action; without it, a script you add once.
- **Follow your usage limits** on a dashboard, with history.

## Install

You need Home Assistant OS on amd64 or aarch64, and a Claude account that can use Remote Control. Install the app; add
the integration if you use automations.

### The app

[![Open this app in your Home Assistant instance.](https://my.home-assistant.io/badges/supervisor_addon.svg)](https://my.home-assistant.io/redirect/supervisor_addon/?addon=44225ccf_nestbox&repository_url=https%3A%2F%2Fgithub.com%2FKitSprout%2Fnestbox-ha)

1. Select **Open link**, confirm adding this repository, then select **Install** and **Start**. The app is built on your host, which takes
   several minutes.
2. Select **Open Web UI** on the app's page. The page that opens is the **panel**: Nestbox inside Home Assistant, which
   looks like a terminal. Sign in to Claude with the link it shows, paste the code back into the panel and press Enter.
   It is done when the panel's top line, which begins with **Nestbox**, shows a green dot. To have the panel in the
   sidebar too, turn on **Show in sidebar** on the app's page.
3. Add your first folder: click the panel's top line (1 in the picture), then **+ Add a folder** (2). Type a path such as
   `/config`, Home Assistant's configuration, and press Enter; then type `y` and press Enter. This trusts the folder.

   <img alt="The panel with its overview open. 1: the top line, which begins with Nestbox. 2: + Add a folder, under Folders. 3: + Install the integration, the last line" src="docs/images/panel-steps.png" width="620">

4. In the Claude app under **Code → Devices**, choose your Home Assistant host and the folder, and write the first message.
   Nestbox's own folder is there too, as `nestbox-entry`: ask there to add or change folders from your phone.

### The integration, for automations

The app alone already gives Home Assistant [sensors, and runs from automations](nestbox/DOCS.md#nestbox-in-home-assistant).
With the integration you also get:

- the action `nestbox.run` in the automation editor, with a menu of your folders and the answer in a variable;
- events for a session that waits, something that needs you and a run that ended, and [blueprints](#blueprints) that send
  you a notification;
- repairs that say what is wrong and what to do;
- more sensors, and one device whose entities you can rename and give an area.

It needs Home Assistant 2026.12.0 or later and the app 0.4.1.2 or later.

There are two ways to install it. **Choose one and stay with it.**

**From the panel (recommended)**: it needs no other account, and is updated together with the app.

1. Click the panel's top line (1 in the picture above), then **+ Install the integration** at the bottom of the list (3).
   Type `y` and press Enter.
2. Restart Home Assistant when it suits you: **Settings → System**, the power button at the top right, **Restart Home
   Assistant**.
3. About a minute later go to **Settings → Devices & services**, select **Add** on the Nestbox card, then **Submit**. The
   app's entities keep their entity ids and their history.

**Or from the Marketplace**: it needs a GitHub account that stays connected, and no restart at the first installation. The
integration and the app are then updated apart; a repair says when one is too old for the other. If you installed the
integration from the panel, do not install it from the Marketplace too: that replaces it, and the app then no longer
updates it.

[![Open this repository in the Marketplace of your Home Assistant instance.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=KitSprout&repository=nestbox-ha&category=integration)

1. Select **Open link**. If Home Assistant asks for it, accept the Marketplace's warning and connect your GitHub account,
   then select **Retry**.
2. Select **Add** to add the repository, then **Install**, and **Install** again to confirm.
3. The setup opens and takes the app you installed; its entities keep their entity ids and their history. If the app is
   stopped, the setup asks before it starts it; with several apps, choose one under **App**. Without an app it shows how
   to install it.

<details>
<summary>A button does not work, or the setup did not open</summary>

- **The app:** go to **Settings → Apps → Install app → ⋮ → Repositories**, add
  `https://github.com/KitSprout/nestbox-ha`, and open **Nestbox** in the store.
- **The integration from the panel:** the line **+ Install the integration** is there only while the integration is not
  installed. After the installation the overview says so while Home Assistant still has to be restarted.
- **The integration from the Marketplace:** go to **Settings → Marketplace → Add from link** and enter
  `https://github.com/KitSprout/nestbox-ha`; this needs the GitHub account too. Without the Marketplace, copy the folder `custom_components/nestbox` of this
  repository into `custom_components` in Home Assistant's configuration folder, and restart Home Assistant.
- **The setup:** select **Add** on the Nestbox card under **Settings → Devices & services**, which is there while the app
  runs, or go to **Add integration → Nestbox** there, or select:

  [![Add the integration to your Home Assistant instance.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=nestbox)

  With several Nestbox apps installed, add the integration once for each.

</details>

## Several accounts

Each Claude account runs in a Nestbox app of its own: its own container, sign-in, folders and sessions. The first one is
the app you installed; every further one is added from the integration, so it needs both.

1. Set up the integration (see [Install](#install)).
2. Go to **Settings → Devices & services → Nestbox → Add service → Add an account**.
3. Give the account a name: lowercase letters and digits, at most 16. It names the app, `Nestbox (user)`, its folder
   `/share/nestbox-user`, and its entities, `sensor.nestbox_user_status` and so on. Read the notes, tick **I understand**,
   and wait while the app is built on your host, which takes a few minutes.
4. Open the new app's panel from the last page and sign in with that account. If you want it in the sidebar, turn on
   **Show in sidebar** under **Settings → Apps → Nestbox (user)**. It is called `Nestbox` there, as the first app; for
   `Nestbox (user)`, turn on **Show the account in the sidebar** with **Configure** of its entry under **Settings →
   Devices & services → Nestbox**.

Each account can use the same folders, `/config` too, at the same time; the Claude app of each account lists only its
own sessions.

- **Updates:** the accounts follow the first app: after it is updated, the integration updates each account to the same
  version. Without a loaded integration they stay on their version.
- **Removal:** remove an account under **Settings → Apps**; its sign-in, sessions and data go with it, and a backup does
  not keep the sign-in. Two folders stay: `/addons/nestbox-user`, which you delete in the first app's panel with
  `rm -r /addons/nestbox-user`, and `/share/nestbox-user` with your files, which keeps the name taken until you move it. When
  the first app is removed, **Settings → System → Repairs** asks once whether to remove the accounts too; until then
  they keep running without updates. Choose **Keep** when you only reinstall it.
- **Separation:** the accounts do not protect their sign-ins from each other. Every account can change `/config` and the
  other apps, so a session of one, the first above all, can reach another's sign-in on purpose. Add only accounts of
  people who trust each other.
- **Not Home Assistant's own way:** Home Assistant cannot run one app several times; the accounts are apps in the local
  apps folder, listed as local apps in the store. If that stops working, an account signs in again in a new app; files
  in shared folders stay.

## Options of the app

Under **Settings → Apps → Nestbox → Configuration**. None has to be changed to begin. After a change, restart the app; some
options are then applied when you next open the panel. Each one in detail is in
[Configuration](nestbox/DOCS.md#configuration).

| Option | What it does | Default |
| --- | --- | --- |
| `entry_folder` | Nestbox's own folder; used at the first setup only | empty: private, in the app's data |
| `terminal_folder` | where Claude Code starts in the panel | `/share/nestbox/terminal` |
| `extra_folders` | more folders Claude Code in the panel works in; listing a folder trusts it | `/config` |
| `start_claude` | a new panel window starts Claude Code, or a shell when off | on |
| `claude_updates` | `auto`: new Claude Code versions are checked and taken over; `off`: only when you ask | `auto` |
| `claude_channel` | which Claude Code versions are offered, `stable` or `latest` | `stable` |
| `supervisor_api` | sessions can use the `ha` command and the APIs of the Supervisor and Home Assistant | on |
| `apk_packages` | Alpine packages installed at every start | none |
| `init_commands` | shell commands run as root at every start | none |
| `ha_entities` | the app writes Nestbox's entities itself while the integration does not have them | on |
| `ha_runs` | automations can have Claude Code answer a prompt | on |

## Entities and events

This section and the next two are about the integration; what the app gives without it is in
[Nestbox in Home Assistant](nestbox/DOCS.md#nestbox-in-home-assistant).

The integration makes one device for each app. `<name>` is the folder's short name in lowercase, with other characters
as `_`, and `<kind>` a usage limit such as `weekly_all`. Home Assistant shows the names in English, whatever its language.
The app of a further account has the same entities with its name after `nestbox_`: `sensor.nestbox_user_status` (see
[Several accounts](#several-accounts)).

| Entity | Shows |
| --- | --- |
| `sensor.nestbox_status`, `sensor.nestbox_login`, `sensor.nestbox_folder_<name>`, `sensor.nestbox_events_open`, `sensor.nestbox_sessions_waiting`, `sensor.nestbox_usage_<kind>`, `sensor.nestbox_run` | the same as without the integration: see [their states and attributes](nestbox/DOCS.md#nestbox-in-home-assistant). A folder also has the attributes `needs_restart`, `pending_version` and `expires` |
| `sensor.nestbox_sessions_working` | how many sessions work, in the background included |
| `sensor.nestbox_pending_changes` | how many changes to Nestbox wait for your answer |
| `sensor.nestbox_messages_left_unread` | how many messages in Nestbox's inbox have been unread for too long (its setting `inbox.unread_warn_after`, one day by default) |
| `sensor.nestbox_login_expires` | when the Claude sign-in ends |
| `sensor.nestbox_reset_<kind>`, `sensor.nestbox_memory_<name>`, `sensor.nestbox_last_backup`, `sensor.nestbox_nestbox_version`, `sensor.nestbox_claude_code_version` | when a usage limit resets, a folder's memory, Nestbox's last backup, the versions. Off until you enable them |
| `sensor.nestbox_sessions` | how many sessions are active, with the list of them as attribute `sessions`, which is kept out of the history. Off until you enable it |

| Event entity | Event types | Attributes |
| --- | --- | --- |
| `event.nestbox_attention` | `opened`: something needs you; `closed`: it no longer does | `code`, `folder`, `what`, `todo` |
| `event.nestbox_session` | `waiting`: a session waits for you; `finished`: Claude has answered, or its background work has ended, so it comes often | `folder`, `title`, `address` |
| `event.nestbox_run_finished` | how a run from an automation ended: `ok`, `error`, `timeout`, `busy`, `disabled`, `not_ready` or `interrupted` | `folder`, `duration_s` |

**Options.** Under **Settings → Devices & services → Nestbox**, **Configure** has:

- **Show the titles of sessions**, on by default. Every user of your Home Assistant can read the states of entities, so
  the titles too; turn it off to leave them out.
- **Show the account in the sidebar**, for a further account only and off by default: the sidebar shows its app as
  `Nestbox (user)` instead of `Nestbox` (see [Several accounts](#several-accounts)).

## Actions

| Action | What it does | Fields | Returns |
| --- | --- | --- | --- |
| `nestbox.run` | has Claude Code answer a prompt in a folder; each run uses your Claude usage | `folder`, `prompt`; optional `model`, `timeout` (1 to 3600 seconds, 900 by default) | `status`, `result`, `exit_code`, `duration_s`, `truncated` |
| `nestbox.get_sessions` | lists the active sessions | optional `folder`, `activity` (`turn`, `background`, `waiting`, `idle`) | `sessions`, each with `title`, `address`, `folder`, `activity`, `model`, `context_percent`, `started_at` |
| `nestbox.get_events` | lists the open events that need you | | `events`, each with `id`, `code`, `folder`, `what`, `todo`, `started_at` |

With several Nestbox apps set up, each action also needs `config_entry_id`: choose the app in the field **Nestbox**.

This automation has Claude Code read a file every morning and sends the answer (`my-folder` stands for one of your
folders):

```yaml
alias: Morning reminder from my notes
triggers:
  - trigger: time
    at: "07:00:00"
actions:
  - action: nestbox.run
    data:
      folder: my-folder
      prompt: Read notes.md and name the three most urgent items, one line each.
      timeout: 300
    response_variable: answer
  - action: notify.notify
    data:
      title: "Notes: {{ answer.status }}"
      message: "{{ answer.result }}"
```

What each `status` means, when the action fails instead, and how to do the same without the integration is in
[Runs from automations](nestbox/DOCS.md#runs-from-automations).

## Blueprints

They need the integration. Each sends a notification through the action you choose, such as `notify.mobile_app_my_phone`.

| Notifies you when | Import |
| --- | --- |
| something in Nestbox needs you, with what to do | [![Import this blueprint.](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FKitSprout%2Fnestbox-ha%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fnestbox%2Fattention.yaml) |
| a session waits for you or, if you choose so, has finished | [![Import this blueprint.](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FKitSprout%2Fnestbox-ha%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fnestbox%2Fsession.yaml) |
| a usage limit passes a percentage | [![Import this blueprint.](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FKitSprout%2Fnestbox-ha%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fnestbox%2Fusage.yaml) |

## How the data are updated

The app looks at Nestbox every 30 seconds and sends what it sees to the integration, inside your host; the integration
asks only once, when it is loaded. The entities become unavailable when the app stops, or after 180 seconds without data. Usage comes from
Nestbox's newest recorded reading (its setting `usage.interval`, 10 minutes by default).

## Limits

- What lasts less than 30 seconds, such as a short wait of a session, can go unnoticed.
- After a start of Home Assistant or the app, the entities are unavailable and the actions fail for up to about a
  minute.
- In a run Claude Code cannot ask for your confirmation: a tool that needs it is refused.
- A prompt can be up to about 1 MB; an answer is cut at about 24 KB, and `truncated` is then `true`.
- Stopping the automation does not stop the run it asked for: it goes on, and its usage is spent.
- Only administrators and automations can use `nestbox.run`; a script that calls it is refused for other users. Every
  user can use the two other actions.
- When the integration takes the entities over, at its setup and after you enable it again, a state trigger without
  `from:` can fire once.

## Troubleshooting

Problems you can solve are in **Settings → System → Repairs**, and close by themselves when they are solved:

| Repair | What to do |
| --- | --- |
| Finish setting up Nestbox; Add a folder to Nestbox | take the steps it lists. If you want no folder but `entry`, ignore the second one |
| Nestbox is not signed in to Claude | open the panel and start a new window with **+**, which lets you sign in again |
| Claude refuses Remote Control to Nestbox | sign in again from a device you trust, or ask the administrator of your organization |
| Nestbox ended with an error | start the app from the repair, which appears once this state has lasted 10 minutes; an app you stopped yourself gives no repair |
| Nestbox sends no data | its log can say why; update the app if there is an update |
| Nestbox needs an update | select **Update** in the repair; the sessions that are open end |
| The integration needs an update, or one is too old for the other | update the one it names |
| Restart Home Assistant for the new Nestbox integration | select **Restart** in the repair when it suits you; until then the earlier one goes on |
| Nestbox is not installed any more | install the app again with the steps the repair shows, or remove the entry |
| Another Nestbox app runs without an entry | set it up from the repair, or ignore it |
| An account's app was not updated | the repair gives the reason; select **Try again** once it is gone, or wait: it is tried again within the hour. If files were changed by hand, undo the changes |
| Nestbox was removed; other accounts remain | choose whether to remove the accounts too, or **Keep** them, without updates |

- **An action fails:** its error says what to do.
- **The setup does not find the app:** while the app is being built it is not installed yet. Wait until its page shows
  **Start**, start it, and select **Submit** again.
- **To report a problem**, open an [issue](https://github.com/KitSprout/nestbox-ha/issues) with the app's log and the
  file from **Settings → Devices & services → Nestbox → ⋮ → Download diagnostics**. The file leaves out titles,
  addresses, and the names of folders, the host and the account.

## Updates

The app, and an integration from the Marketplace, appear under **Settings → System → Updates**:

- **The app** restarts with an update, and every session with it. A new Nestbox comes with it; Nestbox never updates
  itself here.
- **The integration** needs a restart of Home Assistant after an update. Installed from the panel, it is updated with the
  app, and a repair asks for the restart. Otherwise the Marketplace updates it, or you replace the copy you have made.
- **The accounts** you added follow the app: the integration updates them after it (see
  [Several accounts](#several-accounts)).

## Remove

**Accounts you added:** remove them first under **Settings → Apps**, or answer the repair that comes after the app is
removed.

1. **The integration:** in **Settings → Devices & services → Nestbox**, select **⋮ → Delete**, which removes the device
   and its entities. Then uninstall the integration in the Marketplace if it came from there; else delete the folder
   `custom_components/nestbox` in Home Assistant's configuration folder, for example in the panel's shell with
   `rm -r /config/custom_components/nestbox`. Restart Home Assistant. An app that is still installed goes on running and writes
   its own entities again (option `ha_entities`), with their original entity ids where you had changed one. What only the
   integration has, such as `sensor.nestbox_login_expires` and the events, is gone.
2. **The app:** see [Removing the app](nestbox/DOCS.md#removing-the-app), which also says what stays.
3. **Automations** made from the blueprints, and the blueprints you imported, stay until you delete them.

## Security

Nestbox and its sessions run as root in the app's container, where Claude Code's sandbox does not start: a session's
commands can change anything the app maps writable, Home Assistant's configuration included, and your confirmations
in Claude Code are the guard. With the option `supervisor_api`, on by default, they can also manage apps and use Home
Assistant's API. Accounts in other apps are not kept apart from these sessions (see
[Several accounts](#several-accounts)). In a run from an automation nobody confirms: the folder's Claude Code settings decide. The panel is for
administrators only. See [Security](nestbox/DOCS.md#security) and [SECURITY.md](SECURITY.md).

## Documentation

- [App documentation](nestbox/DOCS.md): the panel, every option, runs from automations, updates, folders and limits
  (also the app's Documentation tab).
- [App changelog](nestbox/CHANGELOG.md): what each app version changed (shown in Home Assistant before an update). The
  integration's changes are in its [releases](https://github.com/KitSprout/nestbox-ha/releases).
- [Development](docs/development.md): the layout, trying a change, the checks and the releases.
- [Contributing](CONTRIBUTING.md): how to propose a change and what a pull request must hold.
- [Security](SECURITY.md): how to report a vulnerability privately.

## License

MIT; see [LICENSE](LICENSE). Nestbox is an independent tool, not made by Anthropic or the Home Assistant project.

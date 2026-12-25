<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="./brand/nestbox-logo-dark.svg">
  <img alt="Nestbox" src="./brand/nestbox-logo-light.svg" width="420">
</picture>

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
Claude account, and comes back by itself after a crash, a lost network or a restart. This repository holds two parts for
Home Assistant:

- **The app** runs Nestbox on your Home Assistant host, with a sidebar panel for setup, sign-in and Claude Code.
- **The integration** gives Home Assistant Nestbox's state, events and actions, and can install the app for you. The app
  also works without it.

<p align="center">
  📖 <a href="nestbox/DOCS.md">App documentation</a> ·
  📝 <a href="nestbox/CHANGELOG.md">App changelog</a> ·
  🛠️ <a href="docs/development.md">Development</a> ·
  🐦 <a href="https://kitsprout.github.io/nestbox/">Nestbox</a>
</p>

<p align="center">
  <img alt="The Nestbox panel in the Home Assistant sidebar: nestbox status, folders and sessions, and Claude Code with Remote Control" src="docs/images/panel.png">
</p>

## What you can do with it

- **Work in your folders from your phone**, in the Claude app, Home Assistant's configuration included if you list it.
- **Use Claude Code in the browser**: each window of the panel runs it in tmux and keeps running when the page is
  closed.
- **Be told when you are needed**: a session waits for you, the sign-in has ended, a folder is down.
- **Let automations ask Claude Code**: a prompt in one of your folders, and the answer in a variable.
- **Follow your usage limits** on a dashboard, with history.

## Install

You need Home Assistant OS on amd64 or aarch64, Home Assistant 2026.12.0 or later, and a Claude account that can use
Remote Control.

[![Open this repository in the Marketplace of your Home Assistant instance.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=KitSprout&repository=nestbox-ha&category=integration)

If Home Assistant asks you to connect a GitHub account first, do so and select the button again.

1. Confirm adding the repository, then select **Install**.
2. The setup opens. Select **Submit**: it installs and starts the Nestbox app, which takes several minutes.
3. Open the panel from the last page, or **Nestbox** in the sidebar. Sign in to Claude with the link it shows, and paste
   the code back into the panel.

In the setup, **Show in the sidebar** adds the panel to the sidebar. An app that is already installed is used as it is,
and started if it is stopped; with several, choose one under **App**.

Then, in the Claude app under **Code → Devices**, choose your Home Assistant host and `nestbox-entry`, Nestbox's own
folder, and write the first message. To work in another folder, such as `/config`, Home Assistant's configuration, ask
there to add it.

<details>
<summary>The app alone, without the integration</summary>

This also works before Home Assistant 2026.12.0.

[![Open this app in your Home Assistant instance.](https://my.home-assistant.io/badges/supervisor_addon.svg)](https://my.home-assistant.io/redirect/supervisor_addon/?addon=44225ccf_nestbox&repository_url=https%3A%2F%2Fgithub.com%2FKitSprout%2Fnestbox-ha)

1. Confirm adding this repository, then select **Install** and **Start**. The app is built on your host, which takes
   several minutes.
2. Open **Nestbox** in the sidebar and sign in as in step 3 above. If it is not in the sidebar, turn on **Show in
   sidebar** on the app's page.

You can add the integration later: it uses the installed app, and the entities keep their entity ids and their history.

</details>

<details>
<summary>A button does not work, or the setup did not open</summary>

- **The setup:** go to **Settings → Devices & services → Add integration → Nestbox**, or select:

  [![Add the integration to your Home Assistant instance.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=nestbox)

  If you closed the page during the installation, this finishes the setup. With several Nestbox apps installed, add the
  integration once for each.
- **The integration:** go to **Settings → Marketplace → Add from link** and enter
  `https://github.com/KitSprout/nestbox-ha`. Without the Marketplace, copy the folder `custom_components/nestbox` of this
  repository into `custom_components` in Home Assistant's configuration folder, and restart Home Assistant.
- **The app:** go to **Settings → Apps → Install app → ⋮ → Repositories**, add
  `https://github.com/KitSprout/nestbox-ha`, and open **Nestbox** in the store.
- **A folder without the Claude app:** press `Ctrl+C` twice in the panel for a shell and run `nestbox add /config`;
  `/share`, `/media` and `/addons` are there too.

</details>

## Entities and events

The integration makes one device for each app. `<name>` is the folder's short name in lowercase, with other characters
as `_`, and `<kind>` a usage limit such as `weekly_all`. The names shown follow the system's language; the entity ids do
not change.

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

**Option.** Under **Settings → Devices & services → Nestbox**, **Configure** has **Show the titles of sessions**, on by
default. Every user of your Home Assistant can read the states of entities, so the titles too; turn it off to leave them
out.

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

Each sends a notification through the action you choose, such as `notify.mobile_app_my_phone`.

| Notifies you when | Import |
| --- | --- |
| something in Nestbox needs you, with what to do | [![Import this blueprint.](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FKitSprout%2Fnestbox-ha%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fnestbox%2Fattention.yaml) |
| a session waits for you or, if you choose so, has finished | [![Import this blueprint.](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FKitSprout%2Fnestbox-ha%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fnestbox%2Fsession.yaml) |
| a usage limit passes a percentage | [![Import this blueprint.](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FKitSprout%2Fnestbox-ha%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fnestbox%2Fusage.yaml) |

## How the data are updated

The app looks at Nestbox every 30 seconds and sends what it sees to the integration, inside your host; the integration
does not ask. The entities become unavailable when the app stops, or after 180 seconds without data. Usage comes from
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
| Finish setting up Nestbox; Add a folder to Nestbox | take the steps it lists in the panel. If you want no folder but `entry`, ignore the second one |
| Nestbox is not signed in to Claude | open the panel and start a new window with **+**, which lets you sign in again |
| Nestbox ended with an error | start the app from the repair, which appears once this state has lasted 10 minutes; an app you stopped yourself gives no repair |
| Nestbox sends no data | update the app; its log can say more |
| Nestbox, or the integration, is too old for the other | update the one it names |
| Nestbox is not installed any more | install the app again from the repair, or remove the entry |
| Another Nestbox app runs without an entry | set it up from the repair, or ignore it |

- **An action fails:** its error says what to do.
- **The setup could not install the app:** it shows the reason. Add the integration again to try once more, or install
  [the app alone](#install) first.
- **To report a problem**, open an [issue](https://github.com/KitSprout/nestbox-ha/issues) with the app's log and the
  file from **Settings → Devices & services → Nestbox → ⋮ → Download diagnostics**. The file leaves out titles,
  addresses, and the names of folders, the host and the account.

## Updates

Both parts appear under **Settings → System → Updates** and are updated apart:

- **The app** restarts with an update, and every session with it. A new Nestbox comes with it; Nestbox never updates
  itself here.
- **The integration** is updated by the Marketplace, and needs a restart of Home Assistant after it. A copy made by hand
  is replaced by hand.

## Remove

1. **The integration:** in **Settings → Devices & services → Nestbox**, select **⋮ → Delete**, which removes the device
   and its entities. Then uninstall the integration in the Marketplace, or delete the folder
   `custom_components/nestbox`, and restart Home Assistant. An app that is still installed goes on running and writes
   its own entities again (option `ha_entities`), with their original entity ids where you had changed one.
2. **The app:** see [Removing the app](nestbox/DOCS.md#removing-the-app), which also says what stays.
3. **Automations** made from the blueprints, and the blueprints you imported, stay until you delete them.

## Security

Nestbox and its sessions run as root in the app's container, where Claude Code's sandbox does not start: a session's
commands can change anything the app maps writable, Home Assistant's configuration included, and your confirmations
in Claude Code are the guard. With the option `supervisor_api`, on by default, they can also manage apps and use Home
Assistant's API. In a run from an automation nobody confirms: the folder's Claude Code settings decide. The panel is for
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

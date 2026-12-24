<div align="center">

<img alt="Nestbox" src="brand/nestbox-logo-light.svg#gh-light-mode-only" width="420">
<img alt="Nestbox" src="brand/nestbox-logo-dark.svg#gh-dark-mode-only" width="420">

<br><br>

[![Version](https://img.shields.io/badge/dynamic/yaml?url=https%3A%2F%2Fraw.githubusercontent.com%2FKitSprout%2Fnestbox-ha%2Fmain%2Fnestbox%2Fconfig.yaml&query=%24.version&label=version&color=B9582B)](nestbox/CHANGELOG.md)
[![License: MIT](https://img.shields.io/github/license/KitSprout/nestbox-ha?label=license)](LICENSE)
[![Architecture](https://img.shields.io/badge/arch-amd64%20%7C%20aarch64-B9582B)](#install)
[![Home Assistant app](https://img.shields.io/badge/Home%20Assistant-app-4A4540)](#install)

**English** | [繁體中文](README.zh-TW.md)

</div>

**Keeps Claude Code Remote Control running for your folders, on your Home Assistant host.**

This repository holds the Home Assistant app for [Nestbox](https://github.com/KitSprout/nestbox). Nestbox keeps one
Claude Code Remote Control service running for each folder you list, so each folder is in the Claude app on your phone
as `<host>/<folder>`, under your own Claude account, and comes back by itself after a crash, a lost network or a restart.

<p align="center">
  📖 <a href="nestbox/DOCS.md">Documentation</a> ·
  📝 <a href="nestbox/CHANGELOG.md">Changelog</a> ·
  🛠️ <a href="docs/development.md">Development</a> ·
  🐦 <a href="https://kitsprout.github.io/nestbox/">Nestbox</a>
</p>

<p align="center">
  <img alt="The Nestbox panel in the Home Assistant sidebar: nestbox status, folders and sessions, and Claude Code with Remote Control" src="docs/images/panel.png">
</p>

## What the app adds

- **A sidebar panel that sets Nestbox up**: the first time it is opened it downloads and verifies Claude Code and asks
  for your Claude sign-in; nothing to type.
- **Claude Code in the browser**: each panel window runs Claude Code in tmux, in the Claude app as well when Remote
  Control is on; windows keep running when the page is closed.
- **Nestbox in Home Assistant**: its status, folders, events, sessions waiting and usage as entities with history,
  and a script your automations call to have Claude Code answer a prompt in a folder.
- **Updates you choose**: the app version is the Nestbox version it ships, and Nestbox never updates itself here.
  After you update the app, the install moves to the new Nestbox by itself.
- **Checked downloads**: the app is built on your host from the Nestbox release binary, checked against the release's
  signed `SHA256SUMS` before it is used.
- **Home Assistant's configuration at `/config`**, as in other terminal apps, with `/share`, `/media` and the local apps folder `/addons`.
- **The `ha` command and Home Assistant's APIs** in the panel and in Nestbox's sessions, with the Supervisor's
  manager role; the option `supervisor_api` decides whether the panel and Nestbox's sessions are given them.

## Install

1. Open the app in your Home Assistant with the button below, and confirm adding this repository when asked:

   [![Open this app in your Home Assistant instance.](https://my.home-assistant.io/badges/supervisor_addon.svg)](https://my.home-assistant.io/redirect/supervisor_addon/?addon=44225ccf_nestbox&repository_url=https%3A%2F%2Fgithub.com%2FKitSprout%2Fnestbox-ha)

   Without the button, go to **Settings → Apps → App store → ⋮ → Repositories**, add
   `https://github.com/KitSprout/nestbox-ha`, and open **Nestbox** in the store.

2. Install **Nestbox**, start it, and open **Nestbox** in the sidebar.
3. Sign in when the panel asks. The entry, Nestbox's own folder, then appears in the Claude app under your Home Assistant
   host's name.

Needs Home Assistant OS on amd64 or aarch64, and a Claude account that can use Remote Control.

## Apps in this repository

| App | What it does |
| --- | --- |
| [Nestbox](nestbox/) | Nestbox, with a sidebar panel for setup, sign-in and Claude Code in tmux |

## Security

Nestbox and its sessions run as root in the app's container, where Claude Code's sandbox does not start: a session's
commands can change anything the app maps writable, Home Assistant's configuration included, and your confirmations
in Claude Code are the guard. The panel is for administrators only. See [Security](nestbox/DOCS.md#security) and
[SECURITY.md](SECURITY.md).

## Documentation

- [Documentation](nestbox/DOCS.md): the panel, every option, updates, folders and limits (also the app's
  Documentation tab).
- [Changelog](nestbox/CHANGELOG.md): what each app version changed (shown in Home Assistant before an update).
- [Development](docs/development.md): the layout, trying a change locally, and moving to a new Nestbox release.
- [Contributing](CONTRIBUTING.md): how to propose a change and what a pull request must hold.
- [Security](SECURITY.md): how to report a vulnerability privately.

## License

MIT; see [LICENSE](LICENSE). Nestbox is an independent tool, not made by Anthropic or the Home Assistant project.

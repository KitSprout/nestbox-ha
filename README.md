# Nestbox for Home Assistant

Home Assistant app (add-on) repository for [nestbox](https://github.com/KitSprout/nestbox), which
keeps Claude Code Remote Control running for the folders you list.

## Install

1. In Home Assistant: **Settings → Apps → App store → ⋮ → Repositories**, add
   `https://github.com/KitSprout/nestbox-ha`.
2. Install **Nestbox**, start it, and open **Nestbox** in the sidebar.

amd64 only for now. The app is built on your Home Assistant host from the `Dockerfile`; the build
downloads the nestbox release binary and checks it against the release's signed `SHA256SUMS`.

## Apps

| App | Description |
| --- | --- |
| [Nestbox](nestbox/) | nestbox with a sidebar panel for setup, sign-in and Claude Code in tmux |

## Versions

The app version is the nestbox version it ships (0.2.1); a fourth number (0.2.1.1) is a change of
the app only. Moving to a new nestbox release follows [UPGRADE.md](UPGRADE.md).

## Development

`tools/sync-local.sh` copies the app into Home Assistant's local apps folder (`/addons`) to try a
change before it is pushed; `--trial` makes a separate trial app with its own data.

## License

MIT, see [LICENSE](LICENSE).

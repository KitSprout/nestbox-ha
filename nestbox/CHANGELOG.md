# Changelog

The app version is the Nestbox version it ships; a fourth number is a change of the app only.

## 0.2.1.8

### Added

- Option `extra_folders`: more folders for Claude Code in the panel (`--add-dir`), `/config` by default.
- aarch64 (64-bit Arm), from the `nestbox-linux-arm64` release binary, checked the same way.

### Changed

- Documentation: installation, the panel, every option, updates, folders, security and limits.
- In the Claude app the folders are listed under Home Assistant's host name, not the app's container name, and Nestbox
  takes the same name at the first setup.
- The app's name in the store, its option names and descriptions, icon and logo; the sidebar icon is a bird, as in
  Nestbox's logo.

### Removed

- The `host_name` option: the name is Home Assistant's host name.

## 0.2.1.6

### Added

- Nestbox 0.2.1, from the release binary checked against the release's signed `SHA256SUMS`.
- A sidebar panel: the first setup, sign-in renewal, and Claude Code in tmux windows, in the Claude app with Remote
  Control.
- Options for the host name, the entry folder, the terminal folder, Remote Control and Claude Code updates, applied
  when they change.
- An app update moves an existing install to the new Nestbox by itself.
- Home Assistant's configuration at `/config`.

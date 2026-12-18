# Moving the app to a new nestbox release

Paths of the app's own files are under `nestbox/` (scripts in `nestbox/rootfs/opt/nestbox/`).

The add-on version is the nestbox version it ships. nestbox never updates itself in the add-on
(HA mode: "updates come from the platform"; `update.nestbox` is also set off). A new release reaches
Home Assistant only through a new add-on version, made by hand with these steps.

1. Read what changed between the two releases in the places this package depends on:
   - `go/internal/layout/layout.go`: how the add-on is recognised (`NESTBOX_SYSTEM_SERVICE=s6`), the data
     location (`/data/nestbox`), Claude Code's config folder (`/data/claude-config`), the keeper file
     (`S6KeeperEnv`: `state/s6-keeper.env`), the Claude Code executable (`ClaudeExe`:
     `versions/claude/<version>/claude`, used by `opt/nestbox/bin/claude`), `bin/nestbox` as a link into
     `versions/nestbox/<version>/`.
   - `go/internal/sysservice/s6.go` and `service.go`: the longrun `/run/service/nestbox`, the keeper file's
     contents (`NESTBOX_KEEPER_EXE`).
   - `go/internal/setup/`: install's steps and that install still needs no terminal while the sign-in is
     valid (`update.sh` runs the image's `nestbox install </dev/null` after an add-on update; the panel runs
     it for the first setup and as the fallback), `restartIfChanged` (the keeper restarts on the new
     program), `host.go` (host name kept from host.toml).
   - `decl.MayCall`: settings changes need a person at a real terminal, which is why changed add-on options
     are applied in the panel (`window.sh` apply_options), not at start.
   - `go/internal/settings/keys.go`: `FormatVersion` (seed.sh writes `schema = 1`).
   - `go/internal/releases/sign.go`: the signed message, the signature line and `builtinKeys`.
   - The release's limits.md rows for `ha-addon`.
   - Whether the release has `nestbox claude` (planned for 0.2.2): then `opt/nestbox/bin/claude` and the
     `--remote-control` launch in `window.sh` give way to it (keep the remote_control option's meaning).
2. In `nestbox/Dockerfile` set `NESTBOX_VERSION`, `NESTBOX_SHA256` (the `nestbox-linux-amd64` line of the
   release's SHA256SUMS) and, only if the release changed its keys, `NESTBOX_RELEASE_KEY`. Set the same
   version in `nestbox/config.yaml` and add it to `nestbox/CHANGELOG.md`. A packaging-only change keeps the nestbox version and adds a fourth number
   (0.2.0.1, 0.2.0.2, ...).
3. Try it on the trial app first (`tools/sync-local.sh --trial`): a clean first setup in the panel, then
   `nestbox status` shows the host online, "updates come from the platform", and the entry online in the
   Claude app. For an update over an existing install, check that opening the panel finishes the update
   and the keeper runs the new version.
4. Only then change the real add-on's files and version; keep the previous version's three values so a
   rollback is the same edit back.

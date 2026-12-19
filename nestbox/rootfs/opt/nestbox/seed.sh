#!/bin/sh
# Before the first setup only: name this host in host.toml (install keeps a name the file has).
# Format: nestbox settings.NewFile with FormatVersion 1 (checked at each new Nestbox release, docs/development.md).
set -eu
. /opt/nestbox/env.sh
mkdir -p /data/home "$NB_ADDON_STATE"
cfg=$NB_DATA/config/host.toml
if [ ! -e "$cfg" ] && ! nb_installed; then
  name=$(nb_option host_name ha)
  mkdir -p "$(dirname "$cfg")"
  printf 'schema = 1\n# host.toml: this host'"'"'s nestbox settings and the host entry'"'"'s start options. A key left out takes its default; nestbox settings keys lists them.\nhost_name = "%s"\n' "$name" > "$cfg"
  chmod 600 "$cfg"
  nb_set_applied host_name "$name"
  echo "[nestbox] host name for the first setup: $name"
fi
# Claude Code's channel before the first setup, so install's first download already follows it.
if [ -z "$(nb_applied claude_channel)" ] && ! jq -e 'has("autoUpdatesChannel")' /data/claude-config/settings.json >/dev/null 2>&1; then
  c=$(nb_option claude_channel stable)
  nb_write_channel "$c" && echo "[nestbox] Claude Code update channel: $c"
fi
v=$(nb_installed_version)
if [ -n "$v" ] && [ "$v" != "$NB_IMAGE_VERSION" ]; then
  echo "[nestbox] this add-on brings nestbox $NB_IMAGE_VERSION; $v is installed: updating once the keeper runs"
fi
if nb_installed; then
  for k in host_name claude_updates claude_channel; do
    if [ "$(nb_option $k '')" != "$(nb_applied $k)" ]; then
      echo "[nestbox] option $k changed: open the nestbox panel to apply it"; break
    fi
  done
fi

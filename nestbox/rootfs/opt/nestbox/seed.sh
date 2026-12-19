#!/bin/sh
# Before the first setup: Claude Code's update channel. Nestbox names the host itself at the first setup, from
# the host's name (host_uts), so the Claude app and Nestbox's addresses use the same name.
set -eu
. /opt/nestbox/env.sh
mkdir -p /data/home "$NB_ADDON_STATE"
# Claude Code's channel before the first setup, so install's first download already follows it.
if [ -z "$(nb_applied claude_channel)" ] && ! jq -e 'has("autoUpdatesChannel")' /data/claude-config/settings.json >/dev/null 2>&1; then
  c=$(nb_option claude_channel stable)
  nb_write_channel "$c" && echo "[nestbox] Claude Code update channel: $c"
fi
v=$(nb_installed_version)
if [ -n "$v" ] && [ "$v" != "$NB_IMAGE_VERSION" ]; then
  echo "[nestbox] this app brings Nestbox $NB_IMAGE_VERSION; $v is installed: updating once the keeper runs"
fi
if nb_installed; then
  for k in claude_updates claude_channel; do
    if [ "$(nb_option $k '')" != "$(nb_applied $k)" ]; then
      echo "[nestbox] option $k changed: open a new Nestbox panel window to apply it"; break
    fi
  done
fi

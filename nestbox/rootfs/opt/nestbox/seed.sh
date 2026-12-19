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
# The option supervisor_api: the Supervisor's token for the panel's and Nestbox's sessions (`ha`, the Supervisor
# and Home Assistant APIs), in a file env.sh and the login profile read. Off, that file goes and so does the
# container's own copy, which no program of the app uses (the Supervisor writes it again at the next start). Applied at
# each start; a failure is logged and does not stop the app.
token=/run/s6/container_environment/SUPERVISOR_TOKEN
if [ "$(nb_option supervisor_api true)" != true ]; then
  rm -f "$NB_API_ENV" "$NB_API_ENV.new" "$token"
  echo "[nestbox] supervisor_api off: sessions do not get the Supervisor's token"
elif [ ! -s "$token" ]; then
  rm -f "$NB_API_ENV" "$NB_API_ENV.new"
  echo "[nestbox] supervisor_api on, but the Supervisor gave the app no token: sessions get none"
elif ( umask 077; printf "export SUPERVISOR_TOKEN='%s'\n" "$(cat "$token")" > "$NB_API_ENV.new" ) \
    && mv "$NB_API_ENV.new" "$NB_API_ENV"; then
  echo "[nestbox] supervisor_api on: sessions get the Supervisor's token"
else
  rm -f "$NB_API_ENV" "$NB_API_ENV.new"
  echo "[nestbox] supervisor_api on, but the token could not be written: sessions get none"
fi

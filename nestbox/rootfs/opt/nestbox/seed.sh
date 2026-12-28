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
  echo "[nestbox] this app brings Nestbox $NB_IMAGE_VERSION; $v is installed: updating once the folders are up"
fi
if nb_installed; then
  for k in claude_updates claude_channel; do
    if [ "$(nb_option $k '')" != "$(nb_applied $k)" ]; then
      echo "[nestbox] option $k changed: open a new Nestbox panel window to apply it"; break
    fi
  done
fi
# The option supervisor_api: what the Supervisor gives the app to reach it, for the panel's and Nestbox's sessions
# (`ha`, the Supervisor and Home Assistant APIs), in a file env.sh and the login profile read: the socket paths
# SUPERVISOR_SOCKET and HOMEASSISTANT_API_SOCKET, which `ha` and other clients prefer, and the token, which the
# Supervisor gives while it still serves apps over TCP. Off, that file goes and so do the container's own copies, which
# no program of the app uses (the Supervisor writes them again at the next start). Applied at each start; a failure is
# logged and does not stop the app.
ce=/run/s6/container_environment
# The app's own link to Home Assistant (ha-bridge.sh: entities and runs) keeps the Supervisor's socket path whatever
# this option says; only the path, no token.
mkdir -p /run/nestbox
if [ -s "$ce/SUPERVISOR_SOCKET" ]; then cp "$ce/SUPERVISOR_SOCKET" /run/nestbox/ha-socket; else rm -f /run/nestbox/ha-socket; fi
# The app's slug and version, for what ha-bridge.sh gives an integration in Home Assistant; the bridge asks again when
# the Supervisor gives none here.
rm -f "$NB_SELF"
[ ! -s /run/nestbox/ha-socket ] || nb_self "$(cat /run/nestbox/ha-socket)" || true
api_vars="SUPERVISOR_SOCKET HOMEASSISTANT_API_SOCKET SUPERVISOR_TOKEN"
if [ "$(nb_option supervisor_api true)" != true ]; then
  rm -f "$NB_API_ENV" "$NB_API_ENV.new"
  for k in $api_vars; do rm -f "$ce/$k"; done
  echo "[nestbox] supervisor_api off: sessions do not get the Supervisor's socket or token"
else
  got=
  rm -f "$NB_API_ENV.new"
  for k in $api_vars; do
    [ -s "$ce/$k" ] || continue
    ( umask 077; printf "export %s='%s'\n" "$k" "$(cat "$ce/$k")" >> "$NB_API_ENV.new" ) && got="$got $k"
  done
  if [ -z "$got" ]; then
    rm -f "$NB_API_ENV" "$NB_API_ENV.new"
    echo "[nestbox] supervisor_api on, but the Supervisor gave the app neither socket nor token: sessions get none"
  elif mv "$NB_API_ENV.new" "$NB_API_ENV"; then
    echo "[nestbox] supervisor_api on: sessions get$got"
  else
    rm -f "$NB_API_ENV" "$NB_API_ENV.new"
    echo "[nestbox] supervisor_api on, but $NB_API_ENV could not be written: sessions get none"
  fi
fi

#!/bin/sh
# After an app update: the keeper starts on the installed (old) Nestbox; when the image brings another
# version, its install runs here without a terminal (it asks nothing while the sign-in is valid): it places
# the new program, relinks bin/nestbox and restarts the keeper on it. An install that fails leaves a mark:
# the panel's next window finishes the update, or else the app's next start.
# The install waits until the services the keeper has just started are settled. It ends them, and a Claude Code that is
# ended while it renews the sign-in can lose it: the old one is withdrawn by then, the new one not saved yet.
. /opt/nestbox/env.sh
. /opt/nestbox/update-lib.sh
nb_installed || exit 0
v=$(nb_installed_version)
[ "$v" != "$NB_IMAGE_VERSION" ] || [ -e "$NB_UNFINISHED" ] || exit 0
mkdir -p "$NB_ADDON_STATE" /run/nestbox
: > "$NB_UNFINISHED"
: > "$NB_UPDATING"

# Nestbox before 0.4.0 has Claude Code open a session in each folder at its start, a later one does not. For each of the two
# ways Claude Code notes in a file of its own which computer a folder is registered as, so that after the change it registers
# another one, which Claude refuses for some minutes, as the folder counts as served by the first. So the note is handed on,
# without its session: the folder stays the same computer and is online at once. Where Claude Code does not take the note, it
# registers anew, as it would without it.
keep_computers() {
  case $v in 0.[0-3].*) ;; *) return 0 ;; esac
  case $NB_IMAGE_VERSION in 0.[0-3].*) return 0 ;; esac
  for note in "$CLAUDE_CONFIG_DIR"/projects/*/bridge-pointer.json; do
    [ -s "$note" ] || continue
    other=${note%.json}.host.json
    [ ! -e "$other" ] || [ "$note" -nt "$other" ] || continue
    ( umask 077; jq -ce 'select(.environmentId | type == "string") | .sessionId = ""' "$note" > "$other.new" ) 2>/dev/null \
      && mv "$other.new" "$other"
    rm -f "$other.new"
  done
}

(
  if [ "$v" = "$NB_IMAGE_VERSION" ]; then
    echo "[nestbox] finishing the update to Nestbox $NB_IMAGE_VERSION"
  else
    echo "[nestbox] updating Nestbox $v -> $NB_IMAGE_VERSION"
  fi
  wait_until_settled || echo "[nestbox] the folders are not up yet; updating all the same"
  keep_computers
  { /usr/local/bin/nestbox install </dev/null 2>&1 && rm -f "$NB_UNFINISHED"; } | sed 's/^/[nestbox] install: /'
  rm -f "$NB_UPDATING"
  if [ -e "$NB_UNFINISHED" ]; then
    echo "[nestbox] the update did not finish; open the Nestbox panel to finish it (sign in again if asked)"
  else
    echo "[nestbox] now on Nestbox $NB_IMAGE_VERSION"
    restart_left_behind
  fi
) &
exit 0

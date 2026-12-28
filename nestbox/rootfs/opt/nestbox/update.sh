#!/bin/sh
# After an app update: the keeper starts on the installed (old) Nestbox; when the image brings another
# version, its install runs here without a terminal (it asks nothing while the sign-in is valid): it places
# the new program, relinks bin/nestbox and restarts the keeper on it. An install that fails leaves a mark:
# the panel's next window finishes the update, or else the app's next start.
# The install waits until the services the keeper has just started are settled. It ends them, and a Claude Code that is
# ended while it renews the sign-in can lose it: the old one is withdrawn by then, the new one not saved yet.
. /opt/nestbox/env.sh
nb_installed || exit 0
v=$(nb_installed_version)
[ "$v" != "$NB_IMAGE_VERSION" ] || [ -e "$NB_UNFINISHED" ] || exit 0
mkdir -p "$NB_ADDON_STATE" /run/nestbox
: > "$NB_UNFINISHED"
: > "$NB_UPDATING"

# Whether Nestbox answers and has no folder left that is starting.
settled() {
  timeout 5 nestbox status --json 2>/dev/null \
    | jq -e '[.folders[]?.state] | length > 0 and all(. != "starting" and . != "unknown")' >/dev/null 2>&1
}
# About 90 seconds at most: a folder that does not come up must not keep the update from being made. Counted by the time
# since the machine's start, as the clock can jump then.
seconds() { cut -d. -f1 /proc/uptime; }
wait_until_settled() {
  end=$(($(seconds) + 90))
  until settled; do
    if [ "$(seconds)" -ge "$end" ]; then
      echo "[nestbox] the folders are not up yet; updating all the same"
      return 0
    fi
    sleep 1
  done
}

(
  if [ "$v" = "$NB_IMAGE_VERSION" ]; then
    echo "[nestbox] finishing the update to Nestbox $NB_IMAGE_VERSION"
  else
    echo "[nestbox] updating Nestbox $v -> $NB_IMAGE_VERSION"
  fi
  wait_until_settled
  { /usr/local/bin/nestbox install </dev/null 2>&1 && rm -f "$NB_UNFINISHED"; } | sed 's/^/[nestbox] install: /'
  rm -f "$NB_UPDATING"
  if [ -e "$NB_UNFINISHED" ]; then
    echo "[nestbox] the update did not finish; open the Nestbox panel to finish it (sign in again if asked)"
  else
    echo "[nestbox] now on Nestbox $NB_IMAGE_VERSION"
  fi
) &
exit 0

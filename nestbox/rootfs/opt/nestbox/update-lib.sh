# Shared by update.sh and window.sh, which finishes an update that failed (sourced after env.sh; only defines functions).

# Whether Nestbox answers and has no folder left that is starting.
settled() {
  timeout 5 nestbox status --json 2>/dev/null \
    | jq -e '[.folders[]?.state] | length > 0 and all(. != "starting" and . != "unknown")' >/dev/null 2>&1
}
# About 90 seconds at most: a folder that does not come up must not keep the update from being made. Counted by the time
# since the machine's start, as the clock can jump then. Fails when the time is over.
seconds() { cut -d. -f1 /proc/uptime; }
wait_until_settled() {
  end=$(($(seconds) + 90))
  until settled; do
    [ "$(seconds)" -lt "$end" ] || return 1
    sleep 1
  done
}

# Nestbox 0.4.1 starts a folder, as a rule its own, with the settings of the version before, and holds the new ones ready for
# its next restart, which nobody makes: until then the old version's tools and its way with sessions stay. So such a folder is
# restarted here, once. Nestbox restarts a folder only for a terminal, so the command gets one, in a tmux of its own.
restart_left_behind() {
  wait_until_settled || true
  # The new settings can come some seconds after the folder is online.
  looks=0
  until ls "$NB_DATA/run/nests/"*/settings.next.json >/dev/null 2>&1; do
    looks=$((looks + 1)); [ "$looks" -le 20 ] || return 0
    sleep 1
  done
  # A disabled folder does not run: it takes the new settings when it is enabled, and a restart would start it.
  disabled=$(timeout 5 nestbox status --json 2>/dev/null | jq -r '.folders[]? | select(.state == "disabled") | .short')
  for next in "$NB_DATA/run/nests/"*/settings.next.json; do
    [ -e "$next" ] || continue
    name=$(basename "$(dirname "$next")")
    printf '%s\n' "$disabled" | grep -qxF -- "$name" && continue
    TMUX='' tmux -L nestbox-update -f /dev/null new-session -d nestbox restart "$name" --now 2>/dev/null
    tries=0
    while [ -e "$next" ] && [ "$tries" -lt 30 ]; do tries=$((tries + 1)); sleep 1; done
    if [ -e "$next" ]; then
      echo "[nestbox] $name still has the settings of the version before: run 'nestbox restart $name' in the panel"
    else
      echo "[nestbox] $name restarted with the new version's settings"
    fi
  done
}

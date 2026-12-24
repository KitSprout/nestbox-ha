#!/bin/bash
# One request of the Home Assistant event nestbox_action (ha-bridge.sh hands its WebSocket line on stdin):
# restart_folder, check_update (which also installs what it finds) or backup_now, answered with nestbox_action_done.
# Nestbox itself decides whether a program without a terminal may do it; while it says no (ha_actions), nothing is
# tried. The bridge hands on only requests that are for this app.
. /opt/nestbox/ha-lib.sh
. /opt/nestbox/ha-link.sh
limit=${HA_ACTION_LIMIT:-50}      # seconds for the command; only tools/test-ha-bridge.sh sets another
ev=$(cat)
field() { printf '%s' "$ev" | jq -r "$1 // empty" 2>/dev/null | head -c 4096; }
id=$(field '.event.data.id | strings'); action=$(field '.event.data.action | strings')
folder=$(field '.event.data.folder | strings'); user=$(field '.event.context.user_id')
t=$(mktemp "$HA_DIR/action.XXXXXX")
trap 'rm -f "$t" "$t".*' EXIT
end() { ha_action_answer "$id" "$action" "$1" "$folder" "$user" "$2"; exit 0; }

[ -n "$id" ] || end error "The request has no id."
case $action in
  restart_folder|check_update|backup_now) ;;
  *) end error "There is no action \"$action\"." ;;
esac
nb_installed || end error "Nestbox is not set up: open its panel."
nb settings --json > "$t" 2>/dev/null || end error "Nestbox does not answer."
ha_actions "$t" | jq -e --arg a "$action" 'index($a) != null' >/dev/null \
  || end error "Nestbox does not let programs without a terminal do this."
case $action in
  restart_folder)
    # Only a folder of the list: `nestbox restart all` would restart every folder.
    nb folders --json > "$t" 2>/dev/null || end error "Nestbox does not answer."
    [ "$folder" != all ] && jq -e --arg f "$folder" 'any(.folders[]; .short == $f)' "$t" >/dev/null 2>&1 \
      || end error "Nestbox does not list a folder named \"$folder\"."
    set -- restart "$folder" ;;
  check_update) set -- update run ;;
  backup_now) set -- backup run --json ;;
esac
start=$(date +%s)
timeout -k 5 "$limit" nestbox "$@" </dev/null > "$t.out" 2> "$t.err"; rc=$?
if [ $rc -ne 0 ] && [ $(($(date +%s) - start)) -ge "$limit" ]; then
  # The command waits for the end of a backup; Nestbox goes on with it by itself.
  [ "$action" != backup_now ] || end ok "The backup is still under way."
  end error "Nestbox did not answer within $limit s."
fi
if [ "$action" = backup_now ]; then
  # A backup that failed is not an error of the command: its state tells.
  text=$(jq -r '.error.message // .message // empty' "$t.out" 2>/dev/null | head -c 4000)
  jq -e '.state | IN("failed", "unusable")' "$t.out" >/dev/null 2>&1 && rc=1
else
  [ $rc -eq 0 ] || [ ! -s "$t.err" ] || mv "$t.err" "$t.out"
  text=$(head -c 4000 "$t.out" | sed '1s/^error: //')
fi
[ $rc -eq 0 ] && end ok "$text"
end error "$text"

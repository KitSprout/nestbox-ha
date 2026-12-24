#!/bin/sh
# Checks two decisions of nestbox/rootfs/opt/nestbox/ha-link.sh: from Home Assistant's answer, who writes the entities
# (ha_mode); from Nestbox's settings, which actions Home Assistant may ask for (ha_actions). Prints only what is wrong.
set -eu
. "$(dirname "$0")/../nestbox/rootfs/opt/nestbox/ha-link.sh"
bad=0
# check CODE CORE_STATE AGAIN WANT
check() { got=$(ha_mode "$1" "$2" "$3"); [ "$got" = "$4" ] || { echo "ha_mode $1 '$2' $3: $got, want $4"; bad=1; }; }
check 200 RUNNING 0 handed
check 409 RUNNING 0 handed
check 426 RUNNING 0 handed
check 503 RUNNING 0 hold
check 404 RUNNING 0 hold
check 404 RUNNING 1 own
check 404 STARTING 1 hold
check 404 "" 1 hold
check 502 "" 0 hold
check 000 RUNNING 1 hold
check 500 RUNNING 0 hold
check 400 RUNNING 1 hold
check 401 RUNNING 1 hold

t=$(mktemp); trap 'rm -f "$t"' EXIT
# allows SETTINGS WANT
allows() {
  printf '%s' "$1" > "$t"
  got=$(ha_actions "$t"); [ "$got" = "$2" ] || { echo "ha_actions $1: $got, want $2"; bad=1; }
}
all='["restart_folder","check_update","backup_now"]'
allows '{"nestbox":[{"key":"host_name","value":"example"},{"key":"actions.unattended","value":"true","set":true}]}' "$all"
allows '{"nestbox":[{"key":"actions.unattended","value":"false","set":false}]}' '[]'
allows '{"nestbox":[{"key":"actions.unattended","value":"true","note":"not in effect"}]}' '[]'
allows '{"nestbox":[{"key":"usage.record","value":"true"}]}' '[]'
allows '{"nestbox":"unknown"}' '[]'
allows 'null' '[]'
allows '' '[]'
allows 'no JSON' '[]'
exit "$bad"

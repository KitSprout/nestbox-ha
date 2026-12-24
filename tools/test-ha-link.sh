#!/bin/sh
# Checks how the app decides, from Home Assistant's answer, who writes the entities (ha_mode in
# nestbox/rootfs/opt/nestbox/ha-link.sh). Prints only what is wrong.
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
exit "$bad"

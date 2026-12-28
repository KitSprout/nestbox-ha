#!/bin/sh
# The line at the top of the panel: tmux runs this every 30 seconds while a page is open (tmux.conf) and shows what it
# puts in the options @nb_summary and @nb_summary_short. It asks only Nestbox, which answers from what it holds, not Claude.
. /opt/nestbox/env.sh
if nb_installed; then
  status=$(timeout 10 nestbox status --json 2>/dev/null | jq -c 'select(.folders | type == "array")' 2>/dev/null)
  usage=$(timeout 10 nestbox usage history --limit 1 --json 2>/dev/null | jq -c 'select(type == "object")' 2>/dev/null)
  text=$(jq -rn --argjson st "${status:-null}" --argjson us "${usage:-null}" --argjson now "$(date +%s)" \
    -f /opt/nestbox/panel-summary.jq 2>/dev/null)
else
  text='Nestbox is not set up yet'
fi
long=$(printf '%s\n' "$text" | head -n 1) short=$(printf '%s\n' "$text" | tail -n 1)
# Setting an option draws every page again, so only a change is set.
[ "$(tmux show -gqv @nb_summary)" = "$long" ] || tmux set -g @nb_summary "$long" \; set -g @nb_summary_short "$short"

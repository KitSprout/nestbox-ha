#!/bin/sh
# The line at the top of the panel: tmux runs this every 30 seconds while a page is open (tmux.conf) and shows what it
# puts in the options @nb_summary and @nb_summary_short. It asks only Nestbox, which answers from what it holds, not Claude.
. /opt/nestbox/env.sh
if nb_installed; then
  status=$(nb_ask 10 status) usage=$(nb_ask 10 usage history --limit 1)
  text=$(jq -rn --argjson st "${status:-null}" --argjson us "${usage:-null}" --argjson now "$(date +%s)" \
    -f /opt/nestbox/panel-summary.jq 2>/dev/null)
else
  text='Nestbox is not set up yet'
fi
long=$(printf '%s\n' "$text" | head -n 1) short=$(printf '%s\n' "$text" | tail -n 1)
# Setting an option draws every page again, so only a change is set.
[ "$(tmux show -gqv @nb_summary)" = "$long" ] || tmux set -g @nb_summary "$long" \; set -g @nb_summary_short "$short"
# Whether the page has the button Dashboard (web/panel.js): while the extension is installed. No answer changes nothing.
if nb_installed && extensions=$(nb_ask 10 extensions); then
  if printf '%s' "$extensions" | jq -e 'any(.extensions[]?; .name == "dashboard")' >/dev/null; then
    : > /run/nestbox/dashboard
  else
    rm -f /run/nestbox/dashboard
  fi
fi

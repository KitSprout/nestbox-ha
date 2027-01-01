#!/bin/sh
# The button Dashboard (web/panel.js, by the keys User90 and User91 of tmux.conf): runs the extension dashboard in a window
# of the panel, as a person would in a shell, since Nestbox starts it only from a terminal.
#   panel-dashboard.sh start    opens the window behind the one in front, unless the dashboard answers or is starting
#   panel-dashboard.sh stop     closes the window that start opened; a dashboard started by hand goes on
#   panel-dashboard.sh run      what runs in that window
# The window has a mark of its own, @nb_dashboard: 1, or failed once the dashboard has ended with an error in it.
. /opt/nestbox/env.sh
marked() { tmux list-windows -a -f '#{@nb_dashboard}' -F "$1"; }
case $1 in
  start)
    curl -fs -o /dev/null --max-time 3 http://127.0.0.1:8420/nestbox-mark.svg && exit 0
    # One at a time: two pages may ask at once.
    exec 9>/run/nestbox/dashboard.lock; flock 9
    if [ -n "$(marked x)" ]; then
      failed=$(tmux list-windows -a -f '#{==:#{@nb_dashboard},failed}' -F '#{window_id}' | head -n 1)
      [ -z "$failed" ] || tmux select-window -t "$failed"
      exit 0
    fi
    window=$(tmux new-window -d -P -F '#{window_id}' -n dashboard '/opt/nestbox/panel-dashboard.sh run') \
      && tmux set -w -t "$window" @nb_dashboard 1 2>/dev/null
    exit 0 ;;
  stop)
    for window in $(marked '#{window_id}'); do
      # Without any window tmux would end, and the page with it.
      [ "$(tmux list-windows -a | wc -l)" -gt 1 ] || tmux new-window
      tmux kill-window -t "$window"
    done ;;
  run)
    trap : INT   # Ctrl+C ends the dashboard, and this after it
    # The port the ingress front asks: without it the dashboard would take the next one when this is taken.
    nestbox dashboard open --port 8420 && exit 0
    code=$?
    [ "$code" != 130 ] || exit 0
    # It did not start: the window comes to the front with what was said. Once it is closed the button opens another.
    sleep 1   # start may not have set the mark yet
    tmux set -w -t "$TMUX_PANE" @nb_dashboard failed \; select-window -t "$TMUX_PANE"
    printf '\nThe dashboard has ended (exit %s). Press Enter to close this window. ' "$code"
    read -r _ ;;
  *) sed -n '2,7s/^# \{0,1\}//p' "$0" >&2; exit 2 ;;
esac

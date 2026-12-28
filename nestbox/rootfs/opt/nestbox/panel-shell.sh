#!/bin/sh
# The button >_ (tmux.conf): goes to the window with a shell, or opens one; from there it goes back to the window before.
#   panel-shell.sh <name of the window in front> <its folder>
if [ "$1" = bash ]; then
  tmux last-window 2>/dev/null
  exit 0
fi
tmux select-window -t '=bash' 2>/dev/null || tmux new-window -n bash -c "$2" 'exec bash -l'

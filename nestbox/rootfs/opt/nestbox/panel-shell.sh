#!/bin/sh
# The button $ (tmux.conf): goes to the window with a shell, or opens one; from there it goes back to the window before.
# That window has a mark of its own, @nb_shell: tmux gives the name bash to others too, such as one where Claude has ended
# or that has a shell beside it.
#   panel-shell.sh <1 in the window with the mark, else 0> <the folder of the window in front>
if [ "$1" = 1 ]; then
  tmux last-window 2>/dev/null
  exit 0
fi
window=$(tmux list-windows -f '#{@nb_shell}' -F '#{window_id}' | head -n 1)
if [ -n "$window" ]; then
  tmux select-window -t "$window"
else
  # tmux reads a # in the folder's name.
  tmux new-window -n bash -c "$(printf '%s' "$2" | sed 's/#/##/g')" 'exec bash -l' \; set -w @nb_shell 1
fi

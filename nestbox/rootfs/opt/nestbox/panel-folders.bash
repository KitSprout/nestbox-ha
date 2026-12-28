#!/bin/bash
# Menus of the folders on Nestbox's list (tmux.conf).
#   panel-folders.bash open <client> <its width> <its height>      the one chosen gets a window with `nestbox claude`
#   panel-folders.bash manage <client> <its width> <its height>    the one chosen gets the menu below
#   panel-folders.bash one <client> <name as base64> <state>       what can be done with it, by panel-do.bash
. /opt/nestbox/env.sh
what=$1 client=$2
entries=()
show() { tmux display-menu -c "$client" -M -O -T "$1" -x C -y C "${entries[@]}"; }
plain() { printf '%s' "${1//'#'/'##'}"; }

if [ "$what" = one ]; then
  name=$(printf '%s' "$3" | base64 -d)
  action() { entries+=("$1" "$2" "new-window -n folder '/opt/nestbox/panel-do.bash $3 $name64'"); }
  name64=$3
  if [ "$4" = enabled ]; then
    action 'Restart' r restart
    # Nestbox's own folder stays: it is where the others are managed from the Claude app.
    [ "$name" = entry ] || action 'Disable, keep it on the list' d disable
  else
    action 'Enable' e enable
  fi
  [ "$name" = entry ] || action 'Remove from the list, its files stay' x remove
  show " $(plain "$name") "
  exit 0
fi

width=$3 room=$(($4 - 5)) n=0
while IFS=$'\t' read -r path64 name64 state name path; do
  [ "$what" = manage ] || [ "$state" = enabled ] || continue
  n=$((n + 1))
  [ "$n" -le "$room" ] || break
  label=$name
  [ "$state" = enabled ] || label="$name (disabled)"
  # The path only where there is room: tmux marks an entry as cut by its bytes.
  if [ "$width" -ge 100 ] && [ "$(printf '%s' "$label$path" | wc -c)" -le $((width - 40)) ]; then
    label="$(printf '%-24s' "$label") $path"
  fi
  key=; [ "$n" -gt 9 ] || key=$n
  # Names and paths go as base64, so that nothing in them is read by tmux or by a shell.
  if [ "$what" = open ]; then
    command="new-window -n '${name//[^A-Za-z0-9._-]/_}' '/opt/nestbox/window.sh app $path64'"
  else
    command="run-shell -b '/opt/nestbox/panel-folders.bash one $client $name64 $state'"
  fi
  entries+=(" $(plain "$label")" "$key" "$command")
done < <(timeout 10 nestbox folders --json 2>/dev/null \
  | jq -r '.folders[]? | [(.path | @base64), (.short | @base64), .state, .short, .path] | @tsv' 2>/dev/null)
[ "$n" -gt 0 ] || entries=(' Nestbox does not answer, or is not set up yet' '' '')
if [ "$what" = open ]; then show ' nestbox claude in '; else show ' Folders of Nestbox '; fi

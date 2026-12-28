#!/bin/bash
# Menus of the folders on Nestbox's list (tmux.conf).
#   panel-folders.bash open <client> <its width> <its height>      the one chosen gets a window with `nestbox claude`
#   panel-folders.bash manage <client> <its width> <its height>    the one chosen gets the menu below
#   panel-folders.bash one <client> <name as base64>               what can be done with it
. /opt/nestbox/env.sh
nb_click
what=$1 client=$2
entries=()
show() { nb_released; tmux display-menu -c "$client" -M -O -T "$1" -x C -y C "${entries[@]}"; }
plain() { printf '%s' "${1//'#'/'##'}"; }

if [ "$what" = one ]; then
  name=$(printf '%s' "$3" | base64 -d)
  IFS=$'\t' read -r state path64 < <(nb_ask 10 folders \
    | jq -r --arg name "$name" '.folders[]? | select(.short == $name) | [.state, (.path | @base64)] | @tsv' 2>/dev/null)
  action() { entries+=("$1" "$2" "new-window -n folder '/opt/nestbox/panel-do.bash $3 $name64'"); }
  name64=$3
  case $state in
    enabled)
      entries+=('Open nestbox claude here' o "new-window -n '${name//[^A-Za-z0-9._-]/_}' '/opt/nestbox/window.sh app $path64'")
      action 'Restart' r restart
      # Nestbox's own folder stays: it is where the others are managed from the Claude app.
      [ "$name" = entry ] || action 'Disable, keep it on the list' d disable ;;
    disabled) action 'Enable' e enable ;;
    *) entries=(' It is not on the list any more, or Nestbox does not answer' '' '') name=entry ;;
  esac
  [ "$name" = entry ] || action 'Remove from the list, its files stay' x remove
  show " $(plain "$(printf '%s' "$3" | base64 -d)") "
  exit 0
fi

client_width=$3 height=$4 n=0
while IFS=$'\t' read -r path64 name64 state name path; do
  [ "$what" = manage ] || [ "$state" = enabled ] || continue
  n=$((n + 1))
  label=$name
  [ "$state" = enabled ] || label="$name (disabled)"
  # The path only where there is room: tmux marks an entry as cut by its bytes.
  if [ "$client_width" -ge 100 ] && [ "$(printf '%s' "$label$path" | wc -c)" -le $((client_width - 40)) ]; then
    label="$(printf '%-24s' "$label") $path"
  fi
  key=; [ "$n" -gt 9 ] || key=$n
  # Names and paths go as base64, so that nothing in them is read by tmux or by a shell.
  if [ "$what" = open ]; then
    command="new-window -n '${name//[^A-Za-z0-9._-]/_}' '/opt/nestbox/window.sh app $path64'"
  else
    command="run-shell -b '/opt/nestbox/panel-folders.bash one $client $name64'"
  fi
  entries+=(" $(plain "$label")" "$key" "$command")
done < <(nb_ask 10 folders \
  | jq -r '.folders[]? | [(.path | @base64), (.short | @base64), .state, .short, .path] | @tsv' 2>/dev/null)
[ "$n" -gt 0 ] || entries=(' Nestbox does not answer, or is not set up yet' '' '')
# tmux opens no menu that is higher than the page, its border of two lines included. What has no room is in the overview,
# which goes over several pages.
room=$((height - 2))
if [ "$n" -gt "$room" ]; then
  [ "$room" -gt 0 ] || room=1
  entries=("${entries[@]:0:(room - 1) * 3}" ' More: the overview' '' "run-shell -b '/opt/nestbox/panel-show.bash $client $client_width $height'")
fi
if [ "$what" = open ]; then show ' nestbox claude in '; else show ' Folders of Nestbox '; fi

#!/bin/bash
# A menu of the folders on Nestbox's list (tmux.conf): the one chosen gets a window with `nestbox claude`.
#   panel-folders.bash <client> <its width> <its height>
. /opt/nestbox/env.sh
client=$1 width=$2 room=$(($3 - 5))
entries=() n=0
while IFS=$'\t' read -r path64 name path; do
  n=$((n + 1))
  [ "$n" -le "$room" ] || break
  label=${name//'#'/'##'}
  # The path only where there is room: tmux marks an entry as cut by its bytes, the styles among them.
  if [ "$width" -ge 100 ] && [ "$(printf '%s' "$name$path" | wc -c)" -le $((width - 40)) ]; then
    label="$(printf '%-24s' "$name") $path" label="${label//'#'/'##'}"
  fi
  key=; [ "$n" -gt 9 ] || key=$n
  # The path goes as base64, so that nothing in it is read by tmux or by a shell.
  entries+=(" $label" "$key" "new-window -n '${name//[^A-Za-z0-9._-]/_}' '/opt/nestbox/window.sh app $path64'")
done < <(timeout 10 nestbox folders --json 2>/dev/null \
  | jq -r '.folders[]? | select(.state == "enabled") | [(.path | @base64), .short, .path] | @tsv' 2>/dev/null)
[ "$n" -gt 0 ] || entries=(' Nestbox does not answer, or is not set up yet' '' '')
tmux display-menu -c "$client" -M -O -T ' nestbox claude in ' -x C -y C "${entries[@]}"

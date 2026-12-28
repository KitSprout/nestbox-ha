#!/bin/bash
# A window that changes Nestbox's list of folders. Nestbox itself says what it does and asks before it does it.
#   panel-do.bash add                                              asks for the folder (tmux.conf)
#   panel-do.bash restart|enable|disable|remove <name as base64>   (panel-folders.bash)
. /opt/nestbox/env.sh
cd / || exit 1
finish() { printf '\n%s' "Press Enter to close this window."; read -r _; exit; }
case $1 in
  restart|enable|disable|remove) nestbox "$1" "$(printf '%s' "$2" | base64 -d)"; finish ;;
esac
printf '\033[1m%s\033[0m\n\n%s\n%s\n\n' "Add a folder to Nestbox" \
  "Type its path, such as /config or /share/my-project. Tab completes it." \
  "Nothing and Enter leaves without a change."
nb_installed || { echo "Nestbox is not set up yet: open a new window first."; finish; }
IFS= read -re -i / -p "Folder: " path || exit
# As completed by Tab: without the last slash.
[ "$path" = / ] || path=${path%/}
case $path in
  ''|/) exit ;;
  /*) ;;
  *) echo; echo "The path has to begin with a slash."; finish ;;
esac
if [ ! -e "$path" ]; then
  read -r -p "$path is not there. Make it? [y/N] " yes
  case $yes in [yY]*) mkdir -p -- "$path" || finish ;; *) exit ;; esac
fi
echo
nestbox add "$path"
finish

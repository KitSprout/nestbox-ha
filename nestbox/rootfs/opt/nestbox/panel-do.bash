#!/bin/bash
# A window that changes Nestbox's list of folders, where Nestbox itself says what it does, and asks first but
# for a restart; or that installs the integration for Home Assistant.
#   panel-do.bash add                                              asks for the folder (panel-show.bash)
#   panel-do.bash integration                                      asks first (panel-show.bash, ha-integration.sh)
#   panel-do.bash restart|enable|disable|remove <name as base64>   (panel-folders.bash)
. /opt/nestbox/env.sh
cd / || exit 1
finish() { printf '\n%s' "Press Enter to close this window."; read -r _; exit; }
case $1 in
  restart|enable|disable|remove) nestbox "$1" "$(printf '%s' "$2" | base64 -d)"; finish ;;
  integration)
    printf '\033[1m%s\033[0m\n\n%s\n%s\n%s\n\n%s\n%s\n\n' "Install the integration for Home Assistant" \
      "It makes Nestbox easier to use in automations: an action that returns Claude's answer, events, ready-made" \
      "notifications, and repairs that say what is wrong. The app copies it into Home Assistant's configuration folder," \
      "and updates that copy together with itself." \
      "Home Assistant loads it at its next restart, which is left to you." \
      "Nothing and Enter leaves without a change."
    read -r -p "Install it? [y/N] " yes
    case $yes in [yY]*) ;; *) exit ;; esac
    echo
    /opt/nestbox/ha-integration.sh install || finish
    printf '\n%s\n%s\n%s\n' "What is left to do:" \
      "1. Restart Home Assistant: Settings > System, the power button at the top right, Restart Home Assistant." \
      "2. About a minute later select Add on the Nestbox card under Settings > Devices & services."
    finish ;;
esac
printf '\033[1m%s\033[0m\n\n%s\n%s\n\n' "Add a folder to Nestbox" \
  "Type its path, such as /config or /share/my-project. Tab completes it." \
  "Nothing and Enter leaves without a change."
nb_installed || { echo "Nestbox is not set up yet: open a new window first."; finish; }
IFS= read -re -i / -p "Folder: " path || exit
# As completed by Tab: without the last slash.
path=${path%/}
case $path in
  '') exit ;;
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

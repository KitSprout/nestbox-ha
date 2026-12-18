#!/bin/sh
# Program of every tmux window in the panel: setup, update or sign-in when needed,
# then Claude Code, then a shell in the same window after Claude exits.
. /opt/nestbox/env.sh
# Ctrl+C belongs to the program in front (Claude, install, login): this script keeps running
# and moves on. A trap (not an ignore) so the programs it starts still get the default action.
trap : INT

# The sign-in nestbox's services use, as nestbox reads it. Unknown (nestbox not answering) counts as
# signed in here: the Claude launcher then says plainly what is wrong instead of starting a renewal.
logged_in() {
  out=$(nestbox login --json 2>/dev/null) || return 0
  state=$(printf '%s' "$out" | jq -r '[.logins[]?.state] | first // empty' 2>/dev/null)
  [ -z "$state" ] || [ "$state" = valid ]
}

pause() { printf '\n%s' "Press Enter to continue."; read -r _; }

shell() {
  printf '\n%s\n%s\n\n' "You are in the terminal. Type 'claude' for a new conversation, 'claude -c' to continue the last one; '/rc' inside Claude shows it in the Claude app." \
    "New window: Ctrl+b c or click '+'. Switch: Ctrl+b n / p or click a window name. 'exit' closes this window."
  cd "$folder" 2>/dev/null || cd "$HOME"
  exec bash -l
}

# Apply the add-on's options that changed since they were last applied, from this terminal (nestbox takes
# setting changes only from a person at a terminal). Fixed once: nestbox never updates itself here (the add-on
# version brings it; HA mode already does nothing, this also holds if that mode were ever lost).
apply_options() {
  set_if_needed nestbox_updates update.nestbox off
  h=$(nb_option host_name ha)
  if [ "$h" != "$(nb_applied host_name)" ]; then
    if [ "$(setting_now host_name)" = "$h" ]; then
      nb_set_applied host_name "$h"
    else
      echo; echo "Option host_name changed: renaming this host to $h and restarting its folders once they are idle."
      nestbox settings set host_name "$h" && nestbox restart --all && nb_set_applied host_name "$h"
    fi
  fi
  set_if_needed claude_updates update.claude "$(nb_option claude_updates auto)"
  c=$(nb_option claude_channel stable)
  if [ "$c" != "$(nb_applied claude_channel)" ]; then
    nb_write_channel "$c" && echo "Claude Code updates come from the $c channel (option claude_channel)."
  fi
  return 0
}

# A host setting's value now, from `nestbox settings` (a query: no terminal needed).
setting_now() { nestbox settings 2>/dev/null | awk -v k="$1" '$1 == k && $2 == "=" { print $3; exit }'; }

# Apply one option (name) to one nestbox setting (key) when the option changed. nestbox refuses to set a
# value it already has ("... is ... already."), so the current value is read first.
set_if_needed() {
  [ "$3" = "$(nb_applied "$1")" ] && return 0
  if [ "$(setting_now "$2")" = "$3" ]; then
    nb_set_applied "$1" "$3"
  else
    echo; echo "Setting $2 to $3 (add-on option)."
    nestbox settings set "$2" "$3" && nb_set_applied "$1" "$3"
  fi
}

# install from the image's binary: the first setup, and after an add-on update the new version takes over
# (install places it, relinks bin/nestbox and restarts the keeper; steps already done are skipped).
run_install() {
  e=$(nb_option entry_folder '')
  if [ -n "$e" ] && ! nb_installed; then
    case $e in /*) set -- --entry "$e" ;; *) echo "Option entry_folder '$e' is not an absolute path; using the default."; set -- ;; esac
  else
    set --
  fi
  if ! /usr/local/bin/nestbox install "$@"; then
    echo; echo "$run_install_msg did not finish. Open the panel again to retry."
    return 1
  fi
}

# One setup at a time: another window waits until the first finishes.
setup() {
  lock=/run/nestbox/setup.lock
  until mkdir "$lock" 2>/dev/null; do
    echo "Setup is running in another window; waiting..."; sleep 3
  done
  trap 'rmdir "$lock" 2>/dev/null' EXIT HUP TERM
  rc=0
  if ! nb_installed; then
    clear
    printf '%s\n\n%s\n%s\n\n' "Welcome to nestbox. This is the first start, so nestbox will set itself up now." \
      "It downloads and verifies Claude Code, then shows a sign-in link: open it, sign in," \
      "and paste the code back here. Follow the steps below."
    run_install_msg="Setup"; run_install || rc=1
  elif [ "$(nb_installed_version)" != "$NB_IMAGE_VERSION" ]; then
    clear
    printf '%s\n\n' "The add-on was updated: nestbox $(nb_installed_version) -> $NB_IMAGE_VERSION. Finishing the update now."
    run_install_msg="The update"; run_install || rc=1
  elif ! logged_in; then
    clear
    printf '%s\n\n' "The Claude sign-in has expired or is missing. Sign in again below."
    if ! nestbox login renew; then
      echo; echo "Sign-in did not finish. Open the panel again to retry, or run 'nestbox login renew' here."
      rc=1
    fi
  fi
  [ "$rc" = 0 ] && nb_installed && apply_options
  rmdir "$lock" 2>/dev/null; trap - EXIT HUP TERM
  [ "$rc" = 0 ] || pause
  return "$rc"
}

mkdir -p /run/nestbox
folder=$(nb_option terminal_folder "$NB_DEFAULT_FOLDER")
if [ "$folder" = "$NB_DEFAULT_FOLDER" ]; then
  mkdir -p "$folder"
elif [ ! -d "$folder" ]; then
  echo "Folder '$folder' (option terminal_folder) does not exist; starting in $NB_DEFAULT_FOLDER instead."
  folder=$NB_DEFAULT_FOLDER; mkdir -p "$folder"
fi

setup || shell
[ "$(nb_option start_claude true)" = "true" ] || shell
cd "$folder"
# Until nestbox ships `nestbox claude` (planned 0.2.2, --remote-control by default), the panel passes it here.
if [ "$(nb_option remote_control true)" = "true" ]; then claude --remote-control; else claude; fi
shell

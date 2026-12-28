#!/bin/sh
# Program of every tmux window in the panel: setup, update or sign-in when needed,
# then Claude Code, then a shell in the same window after Claude exits.
#   window.sh app <path as base64>   Claude Code in that folder as `nestbox claude` opens it: in the Claude app too, and
#                                    in `nestbox sessions`
. /opt/nestbox/env.sh
. /opt/nestbox/update-lib.sh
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

# Whether an update waits for its install to end well. While update.sh runs it there is nothing to finish here.
unfinished() {
  [ ! -e "$NB_UPDATING" ] && { [ -e "$NB_UNFINISHED" ] || [ "$(nb_installed_version)" != "$NB_IMAGE_VERSION" ]; }
}

# The version of the Nestbox that runs; nothing when it does not answer.
running_version() { nestbox status --json 2>/dev/null | jq -r '.host.nestbox_version // empty' 2>/dev/null; }

# Have the installed Nestbox run. An install that failed after it had placed the new program, at the sign-in for example,
# leaves the old one running, and the install that finishes the update sees nothing left to restart. Fails while the
# new one does not answer.
run_installed() {
  running=$(running_version)
  if [ -n "$running" ] && [ "$running" != "$NB_IMAGE_VERSION" ]; then
    echo "Nestbox $running still runs. Restarting it as $NB_IMAGE_VERSION..."
    s6-svc -r /run/service/nestbox
  fi
  tries=0
  until [ "$(running_version)" = "$NB_IMAGE_VERSION" ]; do
    tries=$((tries + 1))
    if [ "$tries" -gt 60 ]; then
      echo "Nestbox $NB_IMAGE_VERSION does not answer yet. Open a new window later, or see the app's log."
      sleep 2
      return 1
    fi
    sleep 1
  done
}

# Renew a sign-in that is not valid.
renew_if_needed() {
  logged_in && return 0
  clear
  printf '%s\n\n' "The Claude sign-in has expired or is missing. Sign in again below."
  nestbox login renew && return 0
  echo; echo "Sign-in did not finish. Open the panel again to retry, or run 'nestbox login renew' here."
  return 1
}

# Claude can refuse Remote Control to a sign-in that reads as valid (trusted devices, an organization's rules). Nestbox
# then holds its folders, each with an open event, and tries again every few minutes. Prints the event of its own
# folder, the id and the text; nothing when there is none, or when Nestbox does not answer.
refusal() {
  nestbox status --json 2>/dev/null | jq -r 'select(any(.folders[]?; .short == "entry" and .reason == "login_invalid"))
    | [.events[]? | select(.code == "folder_needs_action" and .folder == "entry")] | first // empty
    | "\(.id) \(.text)"' 2>/dev/null
}

# Ask about a refusal once. A new sign-in may not help, so the same one, which keeps its event's id, is not asked about
# again; Claude Code in the panel works without Remote Control.
ask_about_refusal() {
  asked=$NB_ADDON_STATE/refusal-asked
  r=$(refusal)
  [ -n "$r" ] || return 0
  if [ "${r%% *}" = "$(cat "$asked" 2>/dev/null)" ]; then
    echo "Claude still refuses Remote Control, so the folders are offline: run 'nestbox login renew', or ask your organization's administrator."
    sleep 2
    return 0
  fi
  clear
  printf '%s\n\n%s\n\n%s' "You are signed in to Claude, but the folders are not in the Claude app:" "${r#* }" \
    "Sign in again? Press Enter, or type s and Enter to skip: "
  read -r answer || answer=s
  mkdir -p "$NB_ADDON_STATE"
  echo "${r%% *}" > "$asked"
  case $answer in [sS]*) return 0 ;; esac
  if ! nestbox login renew; then
    echo; echo "Sign-in did not finish. To retry, run 'nestbox login renew' in the panel's shell."
    sleep 2
    return 0
  fi
  # A restart has Nestbox try a held folder at once.
  nestbox status --json 2>/dev/null | jq -r '.folders[]? | select(.reason == "login_invalid") | .short' 2>/dev/null \
    | while IFS= read -r held; do nestbox restart "$held" </dev/null; done
}

pause() { printf '\n%s' "Press Enter to continue."; read -r _; }

shell() {
  printf '\n%s\n%s\n\n' "You are in the terminal. Type 'claude' for a new conversation, 'claude -c' to continue the last one; '/rc' inside Claude shows it in the Claude app." \
    "New window: Ctrl+b c or click '+'. Switch: Ctrl+b n / p or click a window name. 'exit' closes this window."
  cd "$folder" 2>/dev/null || cd "$HOME"
  exec bash -l
}

# Apply the app's options that changed since they were last applied, from this terminal (nestbox takes
# setting changes only from a person at a terminal). Fixed once: Nestbox never updates itself here (the app
# version brings it; HA mode already does nothing, this also holds if that mode were ever lost).
apply_options() {
  set_if_needed nestbox_updates update.nestbox off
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
    echo; echo "Setting $2 to $3 (app option)."
    nestbox settings set "$2" "$3" && nb_set_applied "$1" "$3"
  fi
}

# install from the image's binary: the first setup, and after an app update the new version takes over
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
    printf '%s\n\n%s\n%s\n\n' "Welcome to Nestbox. This is the first start, so Nestbox will set itself up now." \
      "It downloads and verifies Claude Code, then shows a sign-in link: open it, sign in," \
      "and paste the code back here. Follow the steps below."
    run_install_msg="Setup"; run_install || rc=1
  else
    # The sign-in first: without it the install waits for the entry and fails. And again after it, as an install takes
    # a refused sign-in for valid.
    renew_if_needed || rc=1
    [ "$rc" != 0 ] || ask_about_refusal
    if [ "$rc" = 0 ] && unfinished; then
      clear
      printf '%s\n\n' "The app was updated to Nestbox $NB_IMAGE_VERSION. Finishing the update now."
      run_install_msg="The update"
      if run_install; then
        if run_installed; then
          rm -f "$NB_UNFINISHED"
          # It takes up to some minutes and must outlive this window, which the user may close at once: closing it
          # hangs up on what runs in it, and an ignored hang-up stays ignored in the commands it starts.
          ( trap '' HUP; restart_left_behind ) </dev/null >/dev/null 2>&1 &
        fi
        renew_if_needed || rc=1
        [ "$rc" != 0 ] || ask_about_refusal
      else
        rc=1
      fi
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
if [ "${1:-}" = app ]; then
  folder=$(printf '%s' "$2" | base64 -d)
  # Nestbox says itself what to do when the folder is not on its list any more.
  cd "$folder" && nestbox claude
  shell
fi
[ "$(nb_option start_claude true)" = "true" ] || shell
cd "$folder"
claude
shell

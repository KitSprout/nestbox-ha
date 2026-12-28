# Shared environment of the app's programs (sourced, not run).
# Only TZ is taken from the container environment; the Supervisor's socket paths and token only from api.env (option
# supervisor_api), the rest stay out.
# NESTBOX_SYSTEM_SERVICE=s6: Nestbox runs as the Home Assistant app (data /data/nestbox, Claude Code's
# config /data/claude-config, no self-update). CLAUDE_CONFIG_DIR: the panel's Claude shares that sign-in.
export HOME=/data/home NESTBOX_SYSTEM_SERVICE=s6 CLAUDE_CONFIG_DIR=/data/claude-config USE_BUILTIN_RIPGREP=0 LANG=C.UTF-8
# SHELL: Nestbox starts its sessions with the environment a login shell of SHELL gives (/etc/profile.d, where the
# option supervisor_api's token is read); without it Nestbox falls back to its own, filtered environment.
export SHELL=/bin/bash
[ -r /run/s6/container_environment/TZ ] && export TZ="$(cat /run/s6/container_environment/TZ)"
export PATH="/opt/nestbox/bin:/data/nestbox/bin:/data/home/.local/bin:/command:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
NB_DATA=/data/nestbox
NB_IMAGE_VERSION=$(cat /opt/nestbox/VERSION)
NB_OPTIONS=/data/options.json
NB_DEFAULT_FOLDER=/share/nestbox/terminal
# The account of an app that the first Nestbox app made (an app of its own per Claude account): its name, written into
# the copy's image (copies.sh); empty in the first app. Its entity ids carry it (ha-entities.jq).
NB_ACCOUNT=$(grep -xE '[a-z0-9]{1,16}' /opt/nestbox/ACCOUNT 2>/dev/null || true)
# Its shared folder is its own, beside the first app's: that one's name, "-" and the account.
[ -z "$NB_ACCOUNT" ] || NB_DEFAULT_FOLDER=${NB_DEFAULT_FOLDER%/terminal}-$NB_ACCOUNT/terminal
NB_ADDON_STATE=/data/addon
# There from the begin of an update's install (update.sh) until one ended well; the link to the installed version moves
# at the begin, so it tells nothing of the end.
NB_UNFINISHED=$NB_ADDON_STATE/update-unfinished
# There while update.sh runs that install.
NB_UPDATING=/run/nestbox/updating
# The option supervisor_api: the Supervisor's socket paths and token, written by seed.sh while the option is on
# (sessions started after it get them; the login profile reads the same file).
NB_API_ENV=$NB_ADDON_STATE/api.env
[ -r "$NB_API_ENV" ] && . "$NB_API_ENV"
# Read one app option; prints the fallback when the option is unset or the file is missing.
nb_option() {
  v=$(jq -r --arg k "$1" 'if has($k) and .[$k] != null then .[$k] else empty end' "$NB_OPTIONS" 2>/dev/null)
  [ -n "$v" ] && printf '%s\n' "$v" || printf '%s\n' "$2"
}
# The nestbox version install placed (bin/nestbox links to versions/nestbox/<version>/nestbox); empty before install.
nb_installed_version() {
  link=$(readlink "$NB_DATA/bin/nestbox" 2>/dev/null) || return 0
  basename "$(dirname "$link")"
}
nb_installed() { [ -f "$NB_DATA/state/s6-keeper.env" ] && [ -x "$NB_DATA/bin/nestbox" ]; }
# A menu of the panel that comes up while the button of the mouse is still down, as after a choice in another menu, takes
# its release for a click. nb_click at a program's begin and nb_released before its menu leave the time a click takes.
nb_click() { sleep 0.3 & nb_pause=$!; }
nb_released() { wait "$nb_pause" 2>/dev/null; }
# nb_ask SECONDS ARGS...: the answer of a query of nestbox, an object on one line. Fails and prints nothing when nestbox
# does not answer in time, or answers with an error, which is an object too: only its exit code tells.
nb_ask() {
  nb_limit=$1; shift
  nb_answer=$(timeout -k 5 "$nb_limit" nestbox "$@" --json 2>/dev/null) || return 1
  printf '%s' "$nb_answer" | jq -ce 'select(type == "object")' 2>/dev/null
}
# Option values last applied to nestbox (applied.json): an option is applied again only when it changed.
NB_APPLIED=$NB_ADDON_STATE/applied.json
nb_applied() { jq -r --arg k "$1" '.[$k] // empty' "$NB_APPLIED" 2>/dev/null; }
nb_set_applied() {
  mkdir -p "$NB_ADDON_STATE"
  { cat "$NB_APPLIED" 2>/dev/null || echo '{}'; } | jq --arg k "$1" --arg v "$2" '.[$k] = $v' > "$NB_APPLIED.new" \
    && mv "$NB_APPLIED.new" "$NB_APPLIED"
}
# This app as the Supervisor knows it, {"slug", "version"}, asked through its socket (the path $1; no token is needed)
# and kept in NB_SELF: the slug depends on the repository's address as it was added. Fails when the Supervisor gives none.
NB_SELF=/run/nestbox/ha-self
nb_self() {
  if curl -fsS --max-time 5 --unix-socket "$1" http://supervisor/addons/self/info 2>/dev/null \
      | jq -c '.data | select(.slug | type == "string" and length > 0) | {slug, version: (.version // "" | tostring)}' \
        > "$NB_SELF.new" 2>/dev/null && [ -s "$NB_SELF.new" ]; then
    mv "$NB_SELF.new" "$NB_SELF"
  else
    rm -f "$NB_SELF.new"; return 1
  fi
}
# Claude Code's update channel in its user settings, written directly (nestbox's claude-set asks every time).
# Only the one key is changed; the rest of the file stays.
nb_write_channel() {
  f=/data/claude-config/settings.json
  mkdir -p /data/claude-config
  { cat "$f" 2>/dev/null || echo '{}'; } | jq --arg c "$1" '.autoUpdatesChannel = $c' > "$f.new" && mv "$f.new" "$f" \
    && nb_set_applied claude_channel "$1"
}

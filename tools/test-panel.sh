#!/bin/sh
# Checks what the app does after an update (nestbox/rootfs/opt/nestbox/update.sh) and what a new window of the panel
# does before Claude Code starts (window.sh): the sign-in, the end of an update, and a refusal of Remote Control; and what
# the line at the top of the panel says (panel-summary.jq).
#
# The scripts name places of the app's container. They run here as copies in a temporary folder in which every such place
# is one in that folder, so nothing of the machine, or of an app this runs in, is read or changed; a place that is left is
# an error. nestbox, claude, bash, clear, sleep (which only moves the time on) and s6-svc are stand-ins; nestbox and s6-svc note what they are asked to do.
set -eu
src=$(cd "$(dirname "$0")/../nestbox/rootfs/opt/nestbox" && pwd)
answers=$(cd "$(dirname "$0")/ha-payload" && pwd)
t=$(mktemp -d); trap 'rm -rf "$t"' EXIT
new=9.9.9
bad=0
app=$t/opt/nestbox
state=$t/data/addon

mkdir -p "$app/bin" "$t/usr/local/bin" "$t/proc"
echo "100.00 0.00" > "$t/proc/uptime"
for f in env.sh update-lib.sh update.sh window.sh; do
  sed -E "s#(^|[^A-Za-z0-9_.*-])/(opt|data|run|share|proc|usr/local/bin/nestbox)(/|\$|[^A-Za-z0-9_-])#\\1$t/\\2\\3#g" "$src/$f" > "$app/$f"
  if sed 's/#.*//' "$app/$f" | grep -v '^export PATH=' | sed "s#$t##g; s#^\\. ##" | grep -E '(^|[" =])/(etc|home|root|config|addons)/'; then
    echo "test-panel: $f names a place that is not in the temporary folder"; exit 1
  fi
done
[ "$(grep -c "$t/data" "$app/env.sh")" -ge 5 ] || { echo "test-panel: the places in env.sh were not replaced"; exit 1; }
echo "$new" > "$app/VERSION"

# The answers are files in $t/say: status, login, the version that runs, and the exit codes install, renew; while starting
# holds a number, that many answers of status have the first folder not up, unknown at first and starting in the last two, and
# are noted. An install
# that places the program and does not fail restarts the keeper, as Nestbox's own does; one that finds it placed does not.
cat > "$app/bin/nestbox" <<STANDIN
#!/bin/sh
say=$t/say
case "\$*" in
  "status --json")
    n=\$(cat "\$say/starting" 2>/dev/null || echo 0)
    case \$n in 0) as= ;; 1|2) as=starting ;; *) as=unknown ;; esac
    [ "\$n" = 0 ] || { echo \$((n - 1)) > "\$say/starting"; echo "\$as" >> "$t/calls"; }
    jq --arg v "\$(cat "\$say/running")" --arg as "\$as" 'if .host then .host.nestbox_version = \$v else . end
      | if \$as != "" then .folders[0].state = \$as else . end' "\$say/status" ;;
  "login --json") cat "\$say/login" ;;
  "login renew")
    echo "renew" >> "$t/calls"
    [ "\$(cat "\$say/renew")" = 0 ] || exit 1
    echo '{"logins":[{"state":"valid"}]}' > "\$say/login" ;;
  install*)
    echo "install" >> "$t/calls"
    placed=\$(readlink "$t/data/nestbox/bin/nestbox" || true)
    # The link moves at the begin, also when the install then fails.
    mkdir -p "$t/data/nestbox/versions/nestbox/$new" "$t/data/nestbox/bin"
    cp "\$0" "$t/data/nestbox/versions/nestbox/$new/nestbox"
    ln -sf "$t/data/nestbox/versions/nestbox/$new/nestbox" "$t/data/nestbox/bin/nestbox"
    mkdir -p "$t/data/nestbox/state"; touch "$t/data/nestbox/state/s6-keeper.env"
    [ ! -e "\$say/status-after" ] || mv "\$say/status-after" "\$say/status"
    echo "a line of the install"
    case "\$placed:\$(cat "\$say/install")" in *"/$new/nestbox:"*) ;; *:0) echo "$new" > "\$say/running" ;; esac
    exit "\$(cat "\$say/install")" ;;
  claude) echo "nestbox claude in \$(basename "\$PWD")" >> "$t/calls" ;;
  "restart "*) echo "\$*" >> "$t/calls" ;;
esac
STANDIN
cp "$app/bin/nestbox" "$t/usr/local/bin/nestbox"
printf '#!/bin/sh\necho claude >> "%s/calls"\n' "$t" > "$app/bin/claude"
printf '#!/bin/sh\necho shell >> "%s/calls"\n' "$t" > "$app/bin/bash"
printf '#!/bin/sh\n' > "$app/bin/clear"
cat > "$app/bin/sleep" <<STANDIN
#!/bin/sh
echo "\$((\$(cut -d. -f1 "$t/proc/uptime") + 1)).00 0.00" > "$t/proc/uptime"
STANDIN
cat > "$app/bin/s6-svc" <<STANDIN
#!/bin/sh
echo "s6-svc \$*" | sed "s#$t##" >> "$t/calls"
[ -e "$t/say/stuck" ] || echo "$new" > "$t/say/running"
STANDIN
# The terminal in which a folder is restarted: Nestbox then puts its new settings in place.
cat > "$app/bin/tmux" <<STANDIN
#!/bin/sh
while [ "\$1" != nestbox ]; do shift; done
echo "\$*" >> "$t/calls"
[ -e "$t/say/stuck" ] || mv "$t/data/nestbox/run/nests/\$3/settings.next.json" "$t/data/nestbox/run/nests/\$3/settings.json"
STANDIN
chmod 755 "$app/bin/"* "$t/usr/local/bin/nestbox"

# begin VERSION|none: a new app whose Nestbox is set up in this version, signed in, all well.
begin() {
  rm -rf "$t/data" "$t/run" "$t/say" "$t/share"; mkdir -p "$t/data/home" "$t/run/nestbox" "$t/say"
  echo '{}' > "$t/data/options.json"
  if [ "$1" != none ]; then
    mkdir -p "$t/data/nestbox/versions/nestbox/$1" "$t/data/nestbox/bin" "$t/data/nestbox/state"
    cp "$app/bin/nestbox" "$t/data/nestbox/versions/nestbox/$1/nestbox"
    ln -s "$t/data/nestbox/versions/nestbox/$1/nestbox" "$t/data/nestbox/bin/nestbox"
    touch "$t/data/nestbox/state/s6-keeper.env"
  fi
  echo "$1" > "$t/say/running"
  sign_in valid
  cp "$answers/status.json" "$t/say/status"
  echo 0 > "$t/say/install"; echo 0 > "$t/say/renew"
}
sign_in() { echo "{\"logins\":[{\"state\":\"$1\"}]}" > "$t/say/login"; }
# refused ID: Claude refuses Remote Control to Nestbox's own folder and to a second one; a third one is down.
refused() {
  jq --arg id "$1" '.folders[0] as $f | .folders += [$f + {short: "second one"}]
    | .folders |= map(if .short == "entry" or .short == "second one"
        then . + {state: "needs_action", reason: "login_invalid"} else . end)
    | .events += [.events[0] + {id: $id, code: "folder_needs_action", folder: "entry", text: "It was refused."}]' \
    "$answers/status.json"
}
# window [ANSWER]: opens a window of the panel, of the kind in kind, whose user types this and then Enter. Sets out.
kind=
window() { : > "$t/calls"; out=$(printf '%s\n' "${1:-}" "" "" | sh "$app/window.sh" $kind 2>&1) || true; }
# update: starts the app after an update, and waits for the end of all it does. Sets out.
update() {
  : > "$t/calls"
  # The pipe ends when the part in the background has ended too, so nothing of it reaches into the next check.
  sh "$app/update.sh" 2>&1 | cat > "$t/log"
  out=$(cat "$t/log")
}
check() { what=$1; shift; "$@" || { echo "test-panel: $what: not so: $*"; echo "$out" | sed 's/^/    /'; bad=1; }; }
called() { [ "$(tr '\n' ' ' < "$t/calls" | sed 's/ $//')" = "$1" ]; }
says() { case $out in *"$1"*) ;; *) return 1 ;; esac; }
silent_on() { ! says "$1"; }
finished() { [ ! -e "$state/update-unfinished" ]; }
waiting() { [ -e "$state/update-unfinished" ]; }

# --- the app's start
begin none; update
check "not set up" called ""
begin "$new"; update
check "nothing to update" called ""
check "nothing to update" finished
begin 1.0.0; update
check "an update" called "install"
check "an update" says "[nestbox] updating Nestbox 1.0.0 -> $new"
check "an update" says "[nestbox] install: a line of the install"
check "an update" says "[nestbox] now on Nestbox $new"
check "an update" finished
begin 1.0.0; echo 3 > "$t/say/starting"; update
check "an update while a folder starts" called "unknown starting starting install"
check "an update while a folder starts" silent_on "not up yet"
check "an update while a folder starts" finished
begin 1.0.0; echo 1000 > "$t/say/starting"; update
check "an update while a folder does not come up" says "the folders are not up yet; updating all the same"
check "an update while a folder does not come up" says "[nestbox] now on Nestbox $new"
check "an update while a folder does not come up" finished
check "an update while a folder does not come up" [ "$(grep -cE "unknown|starting" "$t/calls")" -ge 91 ]
begin 1.0.0; jq '.folders = [.folders[0] + ({state: ("needs_action", "down", "disabled", "missing", "online")})]' \
  "$answers/status.json" > "$t/say/status"; echo 0 > "$t/say/starting"; update
check "an update with folders that are off" called "install"
check "an update with folders that are off" silent_on "not up yet"
begin 1.0.0; echo '{"error":{"code":"not_running"}}' > "$t/say/status"; update
check "an update while Nestbox does not answer" says "the folders are not up yet; updating all the same"
check "an update while Nestbox does not answer" called "install"
begin 1.0.0; echo 1 > "$t/say/install"; update
check "an update that fails" says "the update did not finish"
check "an update that fails" silent_on "now on Nestbox"
check "an update that fails" waiting
echo 0 > "$t/say/install"; update
check "the next start finishes it" called "install"
check "the next start finishes it" says "[nestbox] now on Nestbox $new"
check "the next start finishes it" finished

# left_behind NAME: the folder has settings that wait for its restart.
left_behind() { mkdir -p "$t/data/nestbox/run/nests/$1"; echo '{}' > "$t/data/nestbox/run/nests/$1/settings.next.json"; }
begin 1.0.0; left_behind entry; left_behind "a b"; update
check "folders left on the old settings" called "install nestbox restart a b --now nestbox restart entry --now"
check "folders left on the old settings" says "entry restarted with the new version's settings"
begin 1.0.0; left_behind entry; touch "$t/say/stuck"; update
check "a folder that is not restarted" says "run 'nestbox restart entry' in the panel"
begin 1.0.0; left_behind entry; left_behind off
jq '.folders += [.folders[0] | .short = "off" | .state = "disabled"]' "$answers/status.json" > "$t/say/status"; update
check "a disabled folder is left alone" called "install nestbox restart entry --now"
check "a disabled folder is left alone" [ -e "$t/data/nestbox/run/nests/off/settings.next.json" ]

begin 1.0.0; left_behind entry; echo 1 > "$t/say/install"; update; echo 0 > "$t/say/install"; window
i=0; while [ -e "$t/data/nestbox/run/nests/entry/settings.next.json" ] && [ $i -lt 50 ]; do i=$((i + 1)); sleep 0.1; done
check "an update finished in the panel" [ ! -e "$t/data/nestbox/run/nests/entry/settings.next.json" ]

# note VERSION: an update from this version, with a folder whose computer Claude Code has noted.
note() {
  begin "$1"; notes=$t/data/claude-config/projects/-a; mkdir -p "$notes"
  echo '{"sessionId":"session_1","environmentId":"env_1","dir":"/a"}' > "$notes/bridge-pointer.json"
}
handed() { [ "$(jq -c '[.sessionId, .environmentId, .dir]' "$notes/bridge-pointer.host.json" 2>/dev/null)" = '["","env_1","/a"]' ]; }
note 0.2.3; update
check "the computers from before 0.4.0" handed
check "the computers from before 0.4.0" [ "$(ls "$notes" | wc -l)" = 2 ]
note 0.4.1; update
check "the computers from 0.4.1" [ ! -e "$notes/bridge-pointer.host.json" ]
note 0.2.3; echo '{"environmentId":"env_2"}' > "$notes/bridge-pointer.host.json"; touch -d "2020-01-01 00:00" "$notes/bridge-pointer.json"; update
check "a newer note is there" [ "$(jq -r .environmentId "$notes/bridge-pointer.host.json")" = env_2 ]
note 0.2.3; echo 'no JSON' > "$notes/bridge-pointer.json"; update
check "a note that cannot be read" [ "$(ls "$notes")" = bridge-pointer.json ]

# --- a window of the panel
begin none; window
check "the first setup" called "install claude shell"
begin "$new"; window
check "all is well" called "claude shell"
begin "$new"; mkdir -p "$t/a folder"; kind="app $(printf %s "$t/a folder" | base64 | tr -d "\n")"; echo '{"start_claude":false}' > "$t/data/options.json"; window
check "a window for the Claude app" called "nestbox claude in a folder shell"
sign_in invalid; window
check "a window for the Claude app, the sign-in has ended" called "renew nestbox claude in a folder shell"; kind=
begin "$new"; sign_in invalid; window
check "the sign-in has ended" called "renew claude shell"
begin "$new"; mkdir -p "$state"; touch "$state/update-unfinished"; sign_in invalid; window
check "an update that failed in the wait for the entry" called "renew install claude shell"
check "an update that failed in the wait for the entry" finished
begin 1.0.0; sign_in invalid; echo 1 > "$t/say/install"; update; echo 0 > "$t/say/install"; window
check "an update that failed at the sign-in" called "renew install s6-svc -r /run/service/nestbox claude shell"
check "an update that failed at the sign-in" says "Nestbox 1.0.0 still runs"
check "an update that failed at the sign-in" finished
begin 1.0.0; echo 1 > "$t/say/install"; update; echo 0 > "$t/say/install"; touch "$t/say/stuck"; window
check "the new Nestbox does not start" called "install s6-svc -r /run/service/nestbox claude shell"
check "the new Nestbox does not start" says "does not answer yet"
check "the new Nestbox does not start" waiting
begin "$new"; mkdir -p "$state"; touch "$state/update-unfinished"; echo '{"error":{"code":"not_running"}}' > "$t/say/status"; window
check "Nestbox does not answer after the update" called "install claude shell"
check "Nestbox does not answer after the update" waiting
begin "$new"; mkdir -p "$state"; touch "$state/update-unfinished"; sign_in invalid; echo 1 > "$t/say/renew"; window
check "the sign-in is not renewed" called "renew shell"
check "the sign-in is not renewed" waiting
begin 1.0.0; echo 1 > "$t/say/install"; window
check "the update fails again" called "install shell"
begin "$new"; mkdir -p "$state"; touch "$state/update-unfinished"; echo 1 > "$t/say/install"; window
check "the update fails again" waiting
begin "$new"; mkdir -p "$state"; touch "$state/update-unfinished" "$t/run/nestbox/updating"; window
check "the update goes on" called "claude shell"
check "the update goes on" waiting

# --- where the panel starts
begin "$new"; window
check "the first app's folder" [ -d "$t/share/nestbox/terminal" ]
begin "$new"; echo user > "$app/ACCOUNT"
jq -n --arg f "$t/share/nestbox-user/terminal" '{terminal_folder: $f}' > "$t/data/options.json"; window
check "an account's own folder" [ -d "$t/share/nestbox-user/terminal" ]
check "an account's own folder" [ ! -e "$t/share/nestbox" ]
check "an account's own folder" silent_on "does not exist"
rm "$app/ACCOUNT"

# --- Claude refuses Remote Control to a sign-in that is valid
begin "$new"; refused 40 > "$t/say/status"; window s
check "a refusal, skipped" says "It was refused."
check "a refusal, skipped" called "claude shell"
window
check "the same refusal" called "claude shell"
check "the same refusal" says "still refuses"
check "the same refusal" silent_on "Sign in again?"
refused 41 > "$t/say/status"; window
check "a new refusal" called "renew restart entry restart second one claude shell"
begin "$new"; refused 40 > "$t/say/status"; echo 1 > "$t/say/renew"; window
check "a refusal, the sign-in not renewed" called "renew claude shell"
window
check "a refusal, the sign-in not renewed" called "claude shell"
begin "$new"; refused 40 | jq '.events = []' > "$t/say/status"; window
check "a refusal the user acknowledged" called "claude shell"
begin "$new"; echo '{"error":{"code":"not_running"}}' > "$t/say/status"; window
check "Nestbox does not answer" called "claude shell"
begin "$new"; mkdir -p "$state"; touch "$state/update-unfinished"; refused 40 > "$t/say/status-after"; window
check "a refusal seen after the update" called "install renew restart entry restart second one claude shell"
check "a refusal seen after the update" finished

# --- a query of nestbox (nb_ask in env.sh)
# asks TEXT EXIT-CODE: what is left of this answer of nestbox. Sets out, and code to how the asking ended.
asks() {
  : > "$t/calls"
  printf '%s\n' "$1" > "$t/say/answer"
  cat > "$t/data/nestbox/bin/nestbox" <<STANDIN
#!/bin/sh
echo "\$*" > "$t/calls"
cat "$t/say/answer"
exit $2
STANDIN
  chmod 755 "$t/data/nestbox/bin/nestbox"
  code=0; out=$(. "$app/env.sh"; PATH=$t/data/nestbox/bin:$PATH; nb_ask 5 usage history --limit 1) || code=1
}
begin "$new"; rm "$t/data/nestbox/bin/nestbox"
asks '{"a": 1}' 0
check "an answer" [ "$code$out" = '0{"a":1}' ]
check "an answer" called "usage history --limit 1 --json"
asks '{"error":{"code":"not_running"}}' 4
check "an error, which is an object too" [ "$code$out" = 1 ]
asks 'no JSON' 0
check "an answer that is no object" [ "$code$out" = 1 ]

# --- the line at the top
# summary STATUS USAGE: the two texts without colours, at 2026-12-20 09:30 UTC, the time of the answers.
summary() {
  out=$(jq -rn --argjson st "$1" --argjson us "$2" --argjson now 1797759000 -f "$src/panel-summary.jq" | sed 's/#\[[^]]*\]//g')
}
is() { [ "$out" = "$1" ]; }
st=$(cat "$answers/status.json"); us=$(cat "$answers/usage.json")
well=$(echo "$st" | jq '.host.unread_messages.count = 0 | .folders |= map(.state = "online" | .sessions = [])')
summary "$well" "$us"
check "all is well" is "● 2/2 folders online
● 2/2"
summary "$(echo "$well" | jq '.folders[1].state = "disabled"')" null
check "a disabled folder, no usage" is "● 1/1 folders online
● 1/1"
summary "$st" "$(echo "$us" | jq '.records[0].quotas[0].percent = 95.4')"
check "all at once" is "✖ 1/2 folders online  ⏸ 1 waiting  usage 95 %
✖ 1/2 ⏸ 1 95 %"
summary "$well" "$(echo "$us" | jq '.records[0].quotas[0] |= (.percent = 95 | .resets_at = "2026-12-20T09:00:00Z")')"
check "a limit that was reset since" is "● 2/2 folders online
● 2/2"
summary "$(echo "$well" | jq '.host.logins[0].expires.earlier = "2026-12-23T12:00:00Z"')" null
check "the sign-in ends soon" is "● 2/2 folders online  sign-in ends in 3 d
● 2/2 sign-in 3 d"
summary "$(echo "$well" | jq '.host.logins[0].state = "invalid"')" null
check "signed out" is "● 2/2 folders online  signed out
● 2/2 signed out"
summary null null
check "no answer" is "Nestbox does not answer
Nestbox does not answer"

# --- the overview
# overview STATUS USAGE WIDTH: the page without colours, at the same time.
overview() {
  out=$(TZ=UTC jq -rn --argjson st "$1" --argjson us "$2" --argjson now 1797759000 --argjson width "$3" \
    --argjson se "${se:-null}" --argjson ch "${ch:-null}" --arg ha "${ha:-there}" --argjson acc "${acc:-[]}" \
    -f "$src/panel-overview.jq" | sed 's/\x1b\[[0-9;]*m//g')
  clicks=$(echo "$out" | sed -n 's/.*\x1f//p' | tr '\n' ',') out=$(echo "$out" | sed 's/\x1f.*//')
}
headings() { [ "$(echo "$out" | tail -n +2 | grep '^[A-Z]' | tr '\n' ',')" = "$1" ]; }
overview "$well" "$us" 76
check "an overview, what can be clicked" [ "$clicks" = "$(echo "$well" | jq -r '[.folders[].short | "folder \(@base64)"] + ["add", ""] | join(",")')" ]
check "an overview, all is well" headings "Folders,Usage  max,Sign-in,"
ha=none; overview "$well" "$us" 76
check "without the integration" headings "Folders,Usage  max,Sign-in,Home Assistant,"
check "without the integration" says "  + Install the integration"
check "without the integration" [ "${clicks%,integration,}" != "$clicks" ]
ha=restart; overview "$well" "$us" 39
check "Home Assistant has not loaded the integration" says "⚠ restart it to load the integration"
ha=
# Further accounts: in the first app, each with its state, and the way to add one; in an account's app, the first one.
app() { jq -n -c --arg n "$1" --arg st "${2:-started}" --argjson this "${3:-false}" --argjson up "${4:-false}" \
  '{name: $n, slug: (if $n == "" then "44225ccf_nestbox" else "local_nestbox-\($n)" end), version: "1.2.3",
    state: $st, update: $up, this: $this, removed: ($st == "removed"), files: "unchanged"}'; }
acc=$(jq -n -c --argjson a "$(app "" started true)" --argjson b "$(app user)" --argjson c "$(app home started false true)" \
  --argjson d "$(app lab removed)" '[$a, $b, $c, $d]')
overview "$well" "$us" 76
check "accounts" headings "Folders,Accounts,Usage  max,Sign-in,"
check "accounts" says "● Nestbox            this app, 1.2.3"
check "accounts" says "⚠ Nestbox (home)     1.2.3, update waits"
check "accounts" says "○ Nestbox (lab)      removed, files kept: rm -r /addons/nestbox-lab"
check "accounts" says "+ Add an account: Settings → Devices & services → Nestbox → Add service"
ha=none; overview "$well" "$us" 76
check "accounts without the integration" says "More accounts need the integration (below)."
ha=
acc=$(jq -n -c --argjson a "$(app "")" --argjson b "$(app user started true)" '[$a, $b]')
overview "$well" "$us" 76
check "in an account's app" says "● Nestbox            1.2.3, updates this account"
check "in an account's app" silent_on "+ Add an account"
acc=$(jq -n -c --argjson b "$(app user started true)" '[$b]')
overview "$well" "$us" 76
check "in an account's app, the first app removed" says "⚠ Nestbox removed: no updates; see Settings → System → Repairs"
acc=$(jq -n -c --argjson a "$(app "" started true)" '[$a]')
ha=none; overview "$well" "$us" 76
check "one account, no integration" says "More accounts need the integration (below)."
ha=
acc=$(jq -n -c --argjson b "$(app user started true)" --argjson c "$(app home)" '[$b, $c]')
overview "$well" "$us" 76
check "the first app removed" says "⚠ Nestbox removed: no updates; see Settings → System → Repairs"
acc=
se=$(cat "$answers/sessions.json") ch='{"changes":[{"state":"pending"},{"state":"applied"}]}'
overview "$st" "$us" 76
check "an overview, much to say" headings "Folders,Sessions,Open,Usage  max,Sign-in,"
check "an overview, much to say" says "waits for you  Sort the"
check "an overview, much to say" says ", opus-5, context 26 %"
se=$(echo "$se" | jq '.sessions = [range(9) as $i | .sessions[0] | .activity = "idle" | .title = "no. \($i)"]')
overview "$well" "$us" 76
check "many sessions" says "○ idle           no. 7"
check "many sessions" says "and 1 more: nestbox sessions"
check "many sessions" silent_on "no. 8"
se=$(cat "$answers/sessions.json")
overview "$st" "$us" 76
check "an overview, much to say" says "⚠ 1 change waits for your answer"
check "an overview, much to say" says "⚠ 1 message left unread"
check "an overview, much to say" says "week           ███████░░░  74 %  resets Tue 22 Dec 12:00"
overview "$well" "$(echo "$us" | jq '.records[0] |= (.plan = "Claude Max" | .quotas += [{kind: "session", percent: 12, resets_at: "2026-12-20T12:00:00Z"}])')" 76
check "the plan and the limit of five hours" says "Usage  Claude Max
  5 hours        █░░░░░░░░░  12 %  resets Sun 20 Dec 12:00
  week  "
overview "$st" "$us" 39
check "a narrow overview" [ "$(echo "$out" | jq -Rn '[inputs | length] | max <= 39')" = true ]
se= ch=
overview "$(echo "$well" | jq '.folders[1].short = "a\u001b[31mb"')" null 76
check "a control character in a name" silent_on "$(printf '\033')"
overview null null 76
check "an overview, no answer" is "Nestbox does not answer."

[ "$bad" = 0 ] && echo "panel: as expected"
exit "$bad"

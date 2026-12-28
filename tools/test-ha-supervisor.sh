#!/bin/bash
# A complete Home Assistant (the published Supervisor and Core) on a GitHub Actions runner, with this checkout's app
# built and started by the Supervisor, as on a user's system; the Supervisor's own checks start it the same way.
#
#   tools/test-ha-supervisor.sh        runs on GitHub Actions only: it takes over the machine's Docker
#
# Checked:
# - the app comes from the repository's real address: git in the Supervisor's container reads that address from a
#   copy of this checkout, so the app has the slug it has everywhere;
# - without the integration the app writes its entities, and an update from the app on main changes none of them;
# - requests from automations are answered, those that name another app are not; without a sign-in no run and no action
#   is possible, and the answer says so;
# - the app installs the integration, and nothing is offered before Home Assistant has restarted;
# - where the integration is installed without an entry the app has Home Assistant offer its setup, which waits for the
#   user's confirmation, and takes the offer back once there is an entry; after the entry is removed there is an offer
#   again and no entry;
# - the integration, set up by confirming the offer, takes these entities over under their ids; after a restart of Home
#   Assistant it has them again, and the app wrote none meanwhile;
# - when the app stops they become unavailable, and come back with it;
# - with the entry disabled or removed the app writes them itself; enabled again, the integration has them;
# - with no app and no repository the integration's setup shows how to install the app and changes nothing; it goes on
#   once the app is installed, and starts it only after the user agrees; closed before the app is there, the app offers
#   the setup when it starts, without a restart of Home Assistant;
# - a Nestbox that is set up (a stand-in, below) closes the repair of the unfinished setup, and what is open in it at
#   first starts no automation; a folder removed while Home Assistant is stopped is gone afterwards, its registry entry
#   included; a sign-in that ends meanwhile opens its repair and starts an automation once, and one that is back closes
#   it;
# - nestbox.run returns the answer of a run and refuses a folder that Nestbox does not list; the actions for sessions and
#   events return those of the stand-in; its buttons are there once its settings let programs act without a terminal,
#   reach it with the right command, and are unavailable once the settings do not;
# - an automation made from a blueprint sends one notification for an event;
# - an app that ends with an error has a repair after its time, whose fix starts the app, and which closes when the app
#   sends data again; an app that the user stops has none;
# - with two Nestbox apps installed the setup asks which, and starts the chosen one; the other one has a repair, whose
#   fix makes its entry.
#
# Nestbox cannot be set up without a sign-in to Claude. So a script stands in for the program nestbox in the running app:
# it has the version of the image, or the app would install its own over it, waits where the app starts the keeper, and
# answers the app's queries from files in /data/answers, at first those in tools/ha-payload/, which the checks change. What
# it is asked to do it only writes down, in /data/answers/done.
#
# The integration reports an app that ended with an error after 600 s and looks every 60 s. Its copy in this Home
# Assistant has 40 and 10 s in their place, and is else the one in this checkout; the integration's own tests check the
# real times.
# Not reached: Home Assistant OS, a sign-in to Claude, Nestbox's own keeper, the Marketplace's pages.
set -euo pipefail

[ "${GITHUB_ACTIONS:-}" = true ] || { echo "runs on GitHub Actions only: it takes over the machine's Docker" >&2; exit 2; }
root=$(cd "$(dirname "$0")/.." && pwd)
share=/tmp/supervisor/data
address=https://github.com/KitSprout/nestbox-ha
# slug_from ADDRESS: the slug the app has when its repository is added by this address.
slug_from() { echo "$(printf %s "$1" | tr '[:upper:]' '[:lower:]' | sha1sum | cut -c1-8)_nestbox"; }
slug=$(slug_from "$address")
app=app_$slug
version=$(sed -n 's/^version: "\(.*\)"$/\1/p' "$root/nestbox/config.yaml")

step() { echo; echo "== $*"; }
fail() { echo "FAIL: $*" >&2; exit 1; }
ended() {
  [ "$1" -eq 0 ] && return
  for c in hassio_supervisor homeassistant "$app"; do echo "--- $c" >&2; docker logs --tail 80 "$c" >&2 2>&1 || true; done
}
trap 'ended $?' EXIT
# wait_for SECONDS WHAT COMMAND...: until the command succeeds.
wait_for() {
  local limit=$1 what=$2 start=$SECONDS; shift 2
  until "$@" >/dev/null 2>&1; do
    [ $((SECONDS - start)) -lt "$limit" ] || fail "$what: not within $limit s"
    sleep 2
  done
  echo "$what: $((SECONDS - start)) s"
}
# The Supervisor's API, through its command line.
ha() { docker exec hassio_cli ha "$@" --no-progress --raw-json; }
ha_ok() { local out; out=$(ha "$@") && [ "$(jq -r .result <<<"$out")" = ok ] || fail "ha $*: ${out:-no answer}"; }
# core METHOD PATH [JSON]: Home Assistant's API as the app reaches it, from its container through the Supervisor's
# socket. Prints the body, then the status code on a line of its own.
core() {
  docker exec "$app" sh -c 'curl -sS --max-time 15 --unix-socket "$(cat /run/nestbox/ha-socket)" -X "$1" \
    -H "Content-Type: application/json" ${3:+--data-binary "$3"} -w "\n%{http_code}\n" "http://supervisor/core/api$2"' \
    sh "$@"
}
body() { core "$@" | sed '$d'; }
code() { core "$@" 2>/dev/null | tail -n 1; }
# api METHOD PATH [JSON]: the same API without an app, by the socket Home Assistant opens for the Supervisor. Prints the
# body.
api() {
  docker exec homeassistant sh -c 'curl -sS --max-time 60 --unix-socket "$SUPERVISOR_CORE_API_SOCKET" -X "$1" \
    -H "Content-Type: application/json" ${3:+--data-binary "$3"} "http://localhost/api$2"' sh "$@"
}
# One command on Home Assistant's WebSocket, for what its REST API does not offer. Prints its answer.
core_ws() {
  { printf '%s\n' '{"type":"auth","access_token":"none"}' "$1"; sleep 5; } \
    | docker exec -i "$app" sh -c 'websocat -t -E --ws-c-uri=ws://supervisor/core/websocket - \
        "ws-c:unix:$(cat /run/nestbox/ha-socket)"' | grep '"id":1' | jq -ce 'select(.success)' || fail "WebSocket: $1"
}
# answers DONE EVENT DATA...: Home Assistant fires the event once for each of the data; prints the data of the events
# DONE that come within 10 s, by id.
answers() {
  local answer=$1 event=$2 n=1; shift 2
  {
    printf '%s\n' '{"type":"auth","access_token":"none"}' \
      "{\"id\":1,\"type\":\"subscribe_events\",\"event_type\":\"$answer\"}"
    for data in "$@"; do
      n=$((n + 1)); printf '{"id":%s,"type":"fire_event","event_type":"%s","event_data":%s}\n' "$n" "$event" "$data"
    done
    sleep 10
  } | docker exec -i "$app" sh -c 'websocat -t -E --ws-c-uri=ws://supervisor/core/websocket - \
        "ws-c:unix:$(cat /run/nestbox/ha-socket)"' | jq -c 'select(.type == "event") | .event.data' | jq -s -c 'sort_by(.id)'
}
# Without a sign-in Nestbox is not set up: these are the entities it then has.
entities='["sensor.nestbox_run","sensor.nestbox_status"]'
states() { body GET /states | jq -c '[.[] | select(.entity_id | startswith("sensor.nestbox_"))] | sort_by(.entity_id)'; }
# What a state shows, without its times.
shown() { states | jq -c 'map({entity_id, state, attributes})'; }
# A state the app wrote through Home Assistant's API names the user it came from; an entity's own state names none.
the_app_has_them() { states | jq -e --argjson ids "$entities" \
  'map(.entity_id) == $ids and all(.[]; .context.user_id != null and .state != "unavailable")'; }
# The integration can have more entities than these.
theirs() { states | jq -c --argjson ids "$entities" 'map(select(.entity_id | IN($ids[])))'; }
the_integration_has_them() { theirs | jq -e --argjson ids "$entities" \
  'map(.entity_id) == $ids and all(.[]; .context.user_id == null and .state != "unavailable")'; }
they_are_unavailable() { theirs | jq -e --argjson ids "$entities" \
  'map(.entity_id) == $ids and all(.[]; .context.user_id == null and .state == "unavailable")'; }
changed_at() { theirs | jq -c 'map(.last_changed)'; }
changed_since() { the_integration_has_them && [ "$(changed_at)" != "$1" ]; }
the_app_wrote_one() { theirs 2>/dev/null | jq -e 'any(.[]; .context.user_id != null)'; }
# The app's discovery message, in the Supervisor's own file: only Home Assistant may ask the Supervisor for it.
offers() { sudo jq --arg slug "$slug" '[.discovery[] | select((.app // .addon) == $slug)]' "$share/discovery.json"; }
offered() { offers | jq -e --arg slug "$slug" 'map({service, config}) == [{service: "nestbox", config: {slug: $slug}}]'; }
not_offered() { ! offers 2>/dev/null | jq -e 'length > 0'; }
# The integration's entries.
entries() { body GET '/config/config_entries/entry?domain=nestbox' | jq -c 'map(.entry_id)'; }
# The offered setup as Home Assistant shows it: a flow in progress that waits for the user. Sets flow to its id.
offer_shown() {
  flow=$(core_ws '{"id":1,"type":"config_entries/flow/progress"}' | jq -r --arg slug "$slug" '[.result[]
    | select(.handler == "nestbox" and .step_id == "confirm_discovery" and .context.unique_id == $slug)]
    | if length == 1 then .[0].flow_id else empty end') && [ -n "$flow" ]
}
# The integration's setup as a user has it on the page. Each sets page to what the page shows, and flow to its id.
page_shows() { jq -e "$1" <<<"$page" >/dev/null; }
open_setup() { page=$(api POST /config/config_entries/flow '{"handler":"nestbox"}'); flow=$(jq -r .flow_id <<<"$page"); }
submit() { page=$(api POST "/config/config_entries/flow/$flow" "$1"); }
close_setup() { api DELETE "/config/config_entries/flow/$flow" >/dev/null; }
# While the setup works its page shows the progress.
setup_ended() { page=$(api GET "/config/config_entries/flow/$flow") && page_shows '.type != "progress"'; }
nestbox_apps() { ha apps | jq -c '[(.data.addons // .data.apps)[].slug | select(endswith("_nestbox"))] | sort'; }
repository_added() { ha store | jq -e --arg url "$address" 'any(.data.repositories[]; .source == $url)'; }
app_state() { ha apps info "$slug" | jq -r .data.state; }
app_is() { [ "$(app_state)" = "$1" ]; }
# Home Assistant's open repairs of the integration, by their ids without the last part, which names the entry or, for
# another app, ends its slug: Home Assistant adds them to the diagnostics of an entry. Works without an app.
repairs() {
  api GET "/diagnostics/config_entry/$entry" | jq -c '[.issues[].issue_id | sub("_[^_]+$"; "")] | sort'
}
repairs_are() { [ "$(repairs)" = "$1" ]; }
# open_fix ID, submit_fix JSON, look_at_fix: the dialog of a repair, as the setup's page above.
open_fix() {
  page=$(api POST /repairs/issues/fix "{\"handler\":\"nestbox\",\"issue_id\":\"$1\"}"); flow=$(jq -r .flow_id <<<"$page")
}
submit_fix() { page=$(api POST "/repairs/issues/fix/$flow" "$1"); }
look_at_fix() { page=$(api GET "/repairs/issues/fix/$flow"); }
# put_in_app PATH: writes the standard input to a file in the app, at once.
put_in_app() {
  docker exec -i "$app" sh -c 'mkdir -p "$(dirname "$1")" && cat > "$1.new" && mv "$1.new" "$1"' sh "$1"
}
# change_answer NAME FILTER: what the stand-in for nestbox answers from now on.
change_answer() {
  local file=/data/answers/$1.json now
  now=$(docker exec "$app" cat "$file" | jq "$2") && put_in_app "$file" <<<"$now"
}
# act ACTION [JSON]: an action of the integration; prints its response, or why it was refused.
act() {
  local data=${2:-}; [ -n "$data" ] || data='{}'
  api POST "/services/nestbox/$1?return_response" "$data" | jq -c '.service_response // {refused: .message}'
}
# The buttons, and whether each can be pressed.
buttons() {
  body GET /states | jq -c '[.[] | select(.entity_id | startswith("button.nestbox_"))] | sort_by(.entity_id)
    | map({key: (.entity_id | ltrimstr("button.nestbox_")), value: (.state != "unavailable")}) | from_entries'
}
buttons_are() { [ "$(buttons)" = "$1" ]; }
press() { api POST /services/button/press "{\"entity_id\":\"button.nestbox_$1\"}" | jq -e 'type == "array"' >/dev/null; }
# What the stand-in was asked to do, one line each, since the last look.
done_now() { docker exec "$app" sh -c 'cat /data/answers/done && : > /data/answers/done'; }
# unattended true|false: whether the stand-in's settings let programs act without a terminal.
unattended() {
  put_in_app /data/answers/settings.json <<<"{\"nestbox\":[{\"key\":\"actions.unattended\",\"value\":$1,\"note\":\"\"}]}"
}
notifications() {
  core_ws '{"id":1,"type":"persistent_notification/get"}' \
    | jq -c '[.result[] | select(.title | strings | startswith("Nestbox")) | [.title, .message]]'
}
notified() { [ "$(notifications)" = "$1" ]; }
shows() { body GET "/states/$1" | jq -e "$2"; }
registered() {
  sudo jq -e --arg id "$1" 'any(.data.entities[]; .entity_id == $id)' \
    "$share/homeassistant/.storage/core.entity_registry"
}
not_registered() { [ "$(registered "$1")" = false ]; }
# How often the automation that waits for the event entity ran for this event.
ran() { docker logs homeassistant 2>&1 | grep -cF "[automation_ran] attention $1" || true; }
has_run() { [ "$(ran "$1")" -ge 1 ]; }
bridge() { docker exec "$app" /command/s6-svc "$@" /run/service/ha-bridge; }
# The app looks every 30 s, and once more before it writes entities itself.
soon=120

step "Supervisor"
versions=$(curl -fsS --retry 3 https://version.home-assistant.io/stable.json)
image=ghcr.io/home-assistant/amd64-hassio-supervisor:$(jq -r .supervisor <<<"$versions")
mkdir -p "$share"
git init -q --bare "$share/nestbox-ha.git"
git -C "$share/nestbox-ha.git" symbolic-ref HEAD refs/heads/main
# First the app on main, then this checkout's.
git -C "$root" push -q "$share/nestbox-ha.git" origin/main:refs/heads/main
docker run -d --name hassio_supervisor --privileged \
  --security-opt seccomp=unconfined --security-opt apparmor=unconfined \
  -v /run/docker.sock:/run/docker.sock:rw -v /run/dbus:/run/dbus:ro -v /run/supervisor:/run/os:rw \
  -v "$share:/data:rw,slave" -v /etc/machine-id:/etc/machine-id:ro \
  -e SUPERVISOR_SHARE="$share" -e SUPERVISOR_NAME=hassio_supervisor -e SUPERVISOR_MACHINE=qemux86-64 \
  "$image" >/dev/null
docker exec hassio_supervisor git config --system "url.file:///data/nestbox-ha.git.insteadOf" "$address"
# The same repository by another address, as some add it: the longer of the two addresses counts.
docker exec hassio_supervisor git config --system --add "url.file:///data/nestbox-ha.git.insteadOf" "$address.git"
docker exec hassio_supervisor git config --system safe.directory '*'
core_runs() {
  ha core info | jq -e '(.data.version // "landingpage") != "landingpage"' \
    && ha jobs info | jq -e '[.data.jobs[] | select(.name == "home_assistant_core_install" and (.done | not))] == []'
}
wait_for 600 "Home Assistant installed" core_runs
echo "Supervisor $(ha supervisor info | jq -r .data.version), Home Assistant $(ha core info | jq -r .data.version)"

step "the app"
# The Supervisor builds with the image docker:<version of the machine's Docker>-cli, unless it is there already. A
# runner's Docker can have a version without such an image: then the newest of the same major version stands in.
engine=$(docker version --format '{{.Server.Version}}' | grep -oE '^[0-9]+\.[0-9]+\.[0-9]+')
if ! docker pull -q "docker:$engine-cli" 2>/dev/null; then
  docker pull -q "docker:${engine%%.*}-cli"
  docker tag "docker:${engine%%.*}-cli" "docker:$engine-cli"
fi
ha_ok store add "$address"
ha_ok apps install "$slug"
ha_ok apps start "$slug"
echo "app $(ha apps info "$slug" | jq -r .data.version), slug $slug"
wait_for "$soon" "the entities of the app on main" the_app_has_them
before=$(shown); jq . <<<"$before"

step "the update to this checkout's app"
git -C "$root" push -q --force "$share/nestbox-ha.git" HEAD:refs/heads/main
if [ "$(ha apps info "$slug" | jq -r .data.version)" != "$version" ]; then
  ha_ok store reload
  ha_ok apps update "$slug"
elif ! git -C "$root" diff --quiet origin/main HEAD -- nestbox; then
  fail "the app differs from the one on main but has its version, so the Supervisor offers no update"
fi
echo "app $(ha apps info "$slug" | jq -r .data.version)"
wait_for "$soon" "its entities" the_app_has_them
[ "$(shown)" = "$before" ] || fail "the update changed the entities: $(shown)"
not_offered >/dev/null || fail "the app offers an integration that is not installed: $(offers)"

step "requests without a sign-in"
got=$(answers nestbox_run_done nestbox_run '{"id":"1","folder":"work","prompt":"hello"}' \
  "{\"id\":\"2\",\"app\":\"$slug\",\"folder\":\"work\",\"prompt\":\"hello\"}" \
  '{"id":"3","app":"another_nestbox","folder":"work","prompt":"hello"}')
echo "$got"
jq -e --arg slug "$slug" 'map({id, app, folder, status})
  == [("1", "2") | {id: ., app: $slug, folder: "work", status: "not_ready"}]' <<<"$got" >/dev/null \
  || fail "the runs were not answered like this"
got=$(answers nestbox_action_done nestbox_action \
  "{\"id\":\"1\",\"app\":\"$slug\",\"action\":\"backup_now\"}" '{"id":"2","app":"another_nestbox","action":"backup_now"}')
echo "$got"
jq -e --arg slug "$slug" 'map({id, app, action, status})
  == [{id: "1", app: $slug, action: "backup_now", status: "error"}]' <<<"$got" >/dev/null \
  || fail "the action was not answered like this"

step "the integration takes them over"
# As the panel does it on a click.
integration_is() { [ "$(docker exec "$app" /opt/nestbox/ha-integration.sh state)" = "$1" ]; }
integration_is none || fail "the app takes the integration for installed"
docker exec "$app" /opt/nestbox/ha-integration.sh install || fail "the app did not install the integration"
integration_is restart || fail "the app does not ask for the restart"
sudo diff -r -x .from-the-app "$root/custom_components/nestbox" "$share/homeassistant/custom_components/nestbox" \
  || fail "it is not this checkout's integration"
sleep 45
not_offered >/dev/null || fail "the setup is offered before the restart: $(offers)"
times=$share/homeassistant/custom_components/nestbox/const.py
sudo sed -i 's/^LOOK_EVERY = 60$/LOOK_EVERY = 10/; s/^APP_LIMIT = 600$/APP_LIMIT = 40/' "$times"
[ "$(grep -cE '^(LOOK_EVERY = 10|APP_LIMIT = 40)$' "$times")" = 2 ] || fail "the times of the copy were not changed"
ha_ok core restart
wait_for "$soon" "installed without an entry, the app's entities" the_app_has_them
wait_for "$soon" "the offer of the integration's setup" offered
wait_for "$soon" "the offered setup in Home Assistant" offer_shown
integration_is there || fail "the app still asks for the restart"
# The app looks again every 30 s; none of its rounds may make an entry.
sleep 45
[ "$(entries)" = '[]' ] || fail "an entry was made without the user's confirmation: $(entries)"
the_app_has_them >/dev/null || fail "the app gave its entities up before the confirmation: $(states)"
made=$(body POST "/config/config_entries/flow/$flow" '{}') || fail "the setup did not answer"
entry=$(jq -r 'select(.type == "create_entry") | .result.entry_id' <<<"$made") || entry=
[ -n "$entry" ] || fail "the confirmed setup made no entry: $made"
echo "the confirmed setup: $(jq -c '{type, title}' <<<"$made")"
wait_for "$soon" "the integration's entities" the_integration_has_them
wait_for "$soon" "the offer taken back" not_offered
shown | jq .

step "a restart of Home Assistant"
ha_ok core restart &
restart=$!
while kill -0 "$restart" 2>/dev/null; do
  the_app_wrote_one >/dev/null 2>&1 && fail "the app wrote an entity during the restart: $(states)"
  sleep 1
done
wait "$restart" || fail "the restart failed"
wait_for "$soon" "the integration's entities again" the_integration_has_them

step "the app stops and starts"
bridge -wD -T 20000 -d
wait_for 10 "unavailable" they_are_unavailable
bridge -u
wait_for "$soon" "back" the_integration_has_them
# The app says so in its log when it takes the entities back; the look once a second above could miss it.
docker logs "$app" 2>&1 | grep "no integration takes Nestbox's state any more" >&2 \
  && fail "the app took its entities back while the integration had its entry"
at=$(changed_at)
ha_ok apps restart "$slug"
wait_for "$soon" "back after a restart of the app" changed_since "$at"

step "disabled, enabled, removed"
core_ws "{\"id\":1,\"type\":\"config_entries/disable\",\"entry_id\":\"$entry\",\"disabled_by\":\"user\"}" >/dev/null
wait_for "$soon" "disabled: the app's entities" the_app_has_them
core_ws "{\"id\":1,\"type\":\"config_entries/disable\",\"entry_id\":\"$entry\",\"disabled_by\":null}" >/dev/null
wait_for "$soon" "enabled: the integration's entities" the_integration_has_them
[ "$(code DELETE "/config/config_entries/entry/$entry")" = 200 ] || fail "the entry was not removed"
wait_for "$soon" "removed: the app's entities" the_app_has_them
[ "$(shown)" = "$before" ] || fail "they are not as they were: $(shown)"
wait_for "$soon" "removed: the offered setup again" offer_shown
[ "$(entries)" = '[]' ] || fail "the removed entry came back by itself: $(entries)"

step "the setup without an app"
ha_ok apps uninstall "$slug"
ha_ok store delete "${slug%_nestbox}"
open_setup
page_shows '.type == "form" and .step_id == "install"' || fail "the setup does not show the steps: $page"
submit '{}'
page_shows '.type == "form" and .step_id == "not_installed"' || fail "the setup goes on without an app: $page"
sleep 5
repository_added >/dev/null && fail "the setup added the repository"
[ "$(nestbox_apps)" = '[]' ] || fail "an app is installed: $(nestbox_apps)"
ha_ok store add "$address"
ha_ok apps install "$slug"
submit '{}'
page_shows '.type == "form" and .step_id == "start"' || fail "the setup does not ask about the stopped app: $page"
sleep 5
app_is started && fail "the setup started the app before the user agreed"
submit '{}'
page_shows '.type == "progress" and .progress_action == "start"' || fail "no progress after the agreement: $page"
wait_for 120 "the setup's end" setup_ended
page_shows '.type == "create_entry"' || fail "the setup made no entry: $page"
app_is started || fail "the app does not run: $(app_state)"
entry=$(jq -r .result.entry_id <<<"$page")
wait_for "$soon" "the integration's entities" the_integration_has_them
[ "$(entries)" = "[\"$entry\"]" ] || fail "not one entry: $(entries)"

step "the setup closed before the app is there"
[ "$(code DELETE "/config/config_entries/entry/$entry")" = 200 ] || fail "the entry was not removed"
ha_ok apps uninstall "$slug"
open_setup
page_shows '.type == "form" and .step_id == "install"' || fail "the setup does not show the steps: $page"
close_setup
ha_ok apps install "$slug"
ha_ok apps start "$slug"
wait_for "$soon" "the offered setup in Home Assistant" offer_shown
[ "$(entries)" = '[]' ] || fail "an entry was made without the user's confirmation: $(entries)"
submit '{}'
page_shows '.type == "create_entry"' || fail "the offered setup made no entry: $page"
entry=$(jq -r .result.entry_id <<<"$page")
[ "$(ha apps info "$slug" | jq -r .data.version)" = "$version" ] || fail "the app is not this checkout's"
[ "$(nestbox_apps)" = "[\"$slug\"]" ] || fail "not one app: $(nestbox_apps)"
wait_for "$soon" "the integration's entities" the_integration_has_them
[ "$(entries)" = "[\"$entry\"]" ] || fail "not one entry: $(entries)"

step "a Nestbox that is set up"
wait_for "$soon" "the repair of the unfinished setup" repairs_are '["setup_unfinished"]'
for part in status sessions backup usage; do
  put_in_app "/data/answers/$part.json" < "$root/tools/ha-payload/$part.json"
done
unattended false
put_in_app /data/answers/done </dev/null
nestbox=/data/nestbox/versions/nestbox/$(docker exec "$app" cat /opt/nestbox/VERSION)/nestbox
put_in_app "$nestbox" <<'STANDIN'
#!/bin/sh
case "$*" in
  keeper) exec sleep 2147483647 ;;
  "status --json") cat /data/answers/status.json ;;
  "sessions --limit 0 --json") cat /data/answers/sessions.json ;;
  "backup --json") cat /data/answers/backup.json ;;
  "usage history --limit 1 --json") cat /data/answers/usage.json ;;
  "settings --json") cat /data/answers/settings.json ;;
  "folders --json") jq '{folders: [.folders[] | {short, path: "/config"}]}' /data/answers/status.json ;;
  "claude -p"*) echo "$*: $(cat)" >> /data/answers/done; printf 'Hello from %s.' "$PWD" ;;
  "restart "*|"update run") echo "$*" >> /data/answers/done ;;
  "backup run --json") echo "$*" >> /data/answers/done; echo '{"state":"ok"}' ;;
  *) echo "$*" >> /data/answers/unknown; exit 2 ;;
esac
STANDIN
docker exec "$app" sh -c 'chmod 755 "$1" && mkdir -p /data/nestbox/bin && ln -sf "$1" /data/nestbox/bin/nestbox' \
  sh "$nestbox"
put_in_app /data/nestbox/state/s6-keeper.env <<<"NESTBOX_KEEPER_EXE=/data/nestbox/bin/nestbox"
docker exec "$app" /command/s6-svc -u /run/service/nestbox
wait_for "$soon" "a folder of it" shows sensor.nestbox_folder_my_work '.state == "down"'
wait_for "$soon" "its repair closed" repairs_are '[]'
docker exec "$app" /command/s6-svstat -o up,wantedup /run/service/nestbox | grep -qx 'true true' \
  || fail "the stand-in's keeper does not run"
wait_for 30 "the folder's registry entry" registered sensor.nestbox_folder_my_work
# An event is open and a session waits, but these are the first answers.
for event in attention session run_finished; do
  shows "event.nestbox_$event" '.state == "unknown"' >/dev/null || fail "event.nestbox_$event tells of the first answers"
done
made=$(api POST /config/automation/config/attention '{"alias": "attention", "mode": "queued",
  "triggers": [{"trigger": "event.received", "target": {"entity_id": "event.nestbox_attention"},
    "options": {"event_type": ["opened", "closed"]}}],
  "actions": [{"action": "system_log.write", "data": {"level": "warning", "logger": "automation_ran",
    "message": "attention {{ trigger.to_state.attributes.event_type }} {{ trigger.to_state.attributes.code }}"}}]}')
[ "$(jq -r .result <<<"$made")" = ok ] || fail "no automation: $made"
sudo mkdir -p "$share/homeassistant/blueprints/automation"
sudo cp -r "$root/blueprints/automation/nestbox" "$share/homeassistant/blueprints/automation/"
made=$(api POST /config/automation/config/from_blueprint '{"alias": "from blueprint", "use_blueprint":
  {"path": "nestbox/attention.yaml", "input": {"notify_action": "persistent_notification.create"}}}')
[ "$(jq -r .result <<<"$made")" = ok ] || fail "no automation from the blueprint: $made"

step "the actions"
wait_for 60 "the app listens to Home Assistant" docker exec "$app" test -e /run/nestbox/ha/connected
work=$(jq -r '.folders[1].short' "$root/tools/ha-payload/status.json")
got=$(act run "$(jq -n --arg folder "$work" '{folder: $folder, prompt: "Say hello.", model: "opus", timeout: 50}')")
echo "$got"
jq -e '(.duration_s | type) == "number" and del(.duration_s)
  == {status: "ok", result: "Hello from /config.", exit_code: 0, truncated: false}' <<<"$got" >/dev/null \
  || fail "the run did not return its answer"
got=$(done_now)
[ "$got" = "claude -p --model opus: Say hello." ] || fail "the run asked for something else: $got"
got=$(act run '{"folder":"elsewhere","prompt":"Say hello."}')
echo "$got"
jq -e '.refused | contains("elsewhere") and contains("entry")' <<<"$got" >/dev/null \
  || fail "a folder that is not listed is not refused"
got=$(done_now)
[ "$got" = "" ] || fail "the refused run was made: $got"
got=$(act get_sessions "$(jq -n --arg folder "$work" '{folder: $folder, activity: "waiting"}')")
echo "$got"
jq -e --arg folder "$work" '.sessions | map({title, folder, activity, model, context_percent})
  == [{title: "Sort the \"notes\"", folder: $folder, activity: "waiting", model: "claude-opus-5", context_percent: 26}]' \
  <<<"$got" >/dev/null || fail "not the session that waits"
got=$(act get_events)
echo "$got"
jq -e --arg folder "$work" '.events | map({id, code, folder, todo})
  == [{id: "17", code: "folder_down", folder: $folder, todo: "Restart the folder."}]' <<<"$got" >/dev/null \
  || fail "not the open event"

step "the buttons"
buttons_are '{}' || fail "there are buttons before Nestbox allows what they do: $(buttons)"
unattended true
wait_for "$soon" "the buttons" \
  buttons_are '{"backup_now":true,"check_update":true,"restart_entry":true,"restart_my_work":true}'
for button in restart_my_work check_update backup_now; do press "$button" || fail "$button gave an error"; done
got=$(done_now)
echo "$got"
[ "$got" = "restart $work"$'\n'"update run"$'\n'"backup run --json" ] || fail "the buttons did something else"
unattended false
wait_for "$soon" "the buttons unavailable" \
  buttons_are '{"backup_now":false,"check_update":false,"restart_entry":false,"restart_my_work":false}'

step "a folder and the sign-in go while Home Assistant is stopped"
ha_ok core stop
change_answer status '.folders |= map(select(.short == "entry")) | .host.logins[0].state = "invalid"
  | .events = [{id: "99", code: "login_invalid", folder: "", what: "The sign-in is not valid.", todo: "Sign in again.",
      brief: "signed out", needs_user: true, state: "open", started_at: "2026-12-24T09:00:00Z"}]'
change_answer sessions '.sessions = [] | .total = 0'
ha_ok core start
wait_for "$soon" "the integration's entities" the_integration_has_them
wait_for "$soon" "the repairs" repairs_are '["login_invalid","no_folder"]'
wait_for 30 "the automation for the sign-in" has_run "opened login_invalid"
told='[["Nestbox: needs you","The sign-in is not valid. Sign in again."]]'
wait_for 30 "the notification of the blueprint" notified "$told"
wait_for 30 "the folder's registry entry gone" not_registered sensor.nestbox_folder_my_work
not_registered button.nestbox_restart_my_work || fail "the removed folder's button is left"
[ "$(code GET /states/sensor.nestbox_folder_entry)" = 200 ] || fail "the other folder is gone too"
[ "$(code GET /states/sensor.nestbox_folder_my_work)" = 404 ] || fail "the removed folder has a state"
shows event.nestbox_attention '.attributes | .event_type == "opened" and .code == "login_invalid" and .folder == ""' \
  >/dev/null || fail "the event does not tell of the sign-in: $(body GET /states/event.nestbox_attention)"
# At least one more round of the app.
sleep 35
[ "$(ran "opened login_invalid")" = 1 ] || fail "the automation ran $(ran "opened login_invalid") times"
notified "$told" || fail "the blueprint's notifications: $(notifications)"
[ "$(ran "closed folder_down")" = 1 ] || fail "the event of the removed folder closed $(ran "closed folder_down") times"

step "the sign-in is back"
change_answer status '.host.logins[0].state = "valid" | .events = [] | .folders += [.folders[0] + {short: "docs"}]'
wait_for "$soon" "the repairs closed" repairs_are '[]'
wait_for 30 "the automation for it" has_run "closed login_invalid"

step "the app ends with an error"
docker kill --signal KILL "$app" >/dev/null
wait_for 30 "the app's error" app_is error
sleep 5
[ "$(repairs)" = '[]' ] || fail "a repair before its time: $(repairs)"
wait_for 90 "the repair" repairs_are '["app_stopped"]'
open_fix "app_stopped_$entry"
page_shows '.type == "form" and .step_id == "confirm"' || fail "the fix does not ask: $page"
app_is error || fail "the fix began before the user agreed: $(app_state)"
submit_fix '{}'
page_shows '.type == "progress" and .progress_action == "start"' || fail "the fix does not start the app: $page"
wait_for 60 "the app started" app_is started
# The dialog only does that when it is looked at again, so this closes by itself.
wait_for "$soon" "the repair closed" repairs_are '[]'
look_at_fix
page_shows '.type == "create_entry" and .description == "started"' || fail "the fix does not say what it did: $page"
wait_for "$soon" "the integration's entities" the_integration_has_them
docker logs "$app" 2>&1 | grep 'starting keeper: /data/nestbox/bin/nestbox' >/dev/null \
  || fail "the stand-in is not there after a start"

step "the user stops the app"
ha_ok apps stop "$slug"
app_is stopped || fail "the Supervisor does not say that the app is stopped: $(app_state)"
# Longer than the error above took.
sleep 75
[ "$(repairs)" = '[]' ] || fail "a repair for the user's own stop: $(repairs)"
ha_ok apps start "$slug"
wait_for "$soon" "the integration's entities" the_integration_has_them
docker exec "$app" sh -c '[ -s /data/answers/status.json ] && ! cat /data/answers/unknown 2>/dev/null' \
  || fail "the app asked the stand-in for something it does not know"

step "the setup with two apps"
[ "$(code DELETE "/config/config_entries/entry/$entry")" = 200 ] || fail "the entry was not removed"
other=$(slug_from "$address.git")
ha_ok store add "$address.git"
ha_ok apps install "$other"
open_setup
jq -e --arg slug "$slug" --arg other "$other" '.type == "form" and .step_id == "choose"
  and ([.data_schema[] | select(.name == "slug") | .options[][0]] | sort) == ([$slug, $other] | sort)' <<<"$page" >/dev/null \
  || fail "the setup does not offer both apps: $page"
submit "{\"slug\":\"$other\"}"
page_shows '.type == "progress" and .progress_action == "start"' || fail "the chosen app is not started: $page"
wait_for 120 "the setup's end" setup_ended
page_shows '.type == "create_entry"' || fail "the setup made no entry: $page"
ha apps info "$other" | jq -e '.data.state == "started"' >/dev/null || fail "the chosen app does not run"
entry=$(jq -r .result.entry_id <<<"$page")
wait_for "$soon" "the repairs, that of the app without an entry among them" \
  repairs_are "[\"other_app_${slug%_nestbox}\",\"setup_unfinished\"]"
open_fix "other_app_$slug"
page_shows '.type == "menu" and .menu_options == ["confirm", "ignore"]' || fail "the fix does not ask: $page"
submit_fix '{"next_step_id":"confirm"}'
page_shows '.type == "create_entry" and .description == "set_up"' || fail "the fix made no entry: $page"
[ "$(entries | jq length)" = 2 ] || fail "not two entries: $(entries)"
wait_for "$soon" "its repair closed" repairs_are '["setup_unfinished"]'

step "the logs"
docker logs "$app" 2>&1 | grep ha-bridge || true
# Home Assistant always warns about a custom integration: without that line its log was not read.
docker logs homeassistant 2>&1 | grep 'custom integration nestbox' >/dev/null || fail "Home Assistant's log was not read"
docker logs homeassistant 2>&1 | grep -i nestbox | grep ERROR && fail "Home Assistant logged errors about nestbox"
# An error in a task of the integration names it only in the lines of its traceback.
docker logs homeassistant 2>&1 | grep 'File ".*custom_components/nestbox/' && fail "the integration raised an error"
echo; echo PASS

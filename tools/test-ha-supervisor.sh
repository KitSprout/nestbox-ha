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
# - where the integration is installed without an entry the app has Home Assistant offer its setup, which waits for the
#   user's confirmation, and takes the offer back once there is an entry; after the entry is removed there is an offer
#   again and no entry;
# - the integration, set up by confirming the offer, takes these entities over under their ids; after a restart of Home
#   Assistant it has them again, and the app wrote none meanwhile;
# - when the app stops they become unavailable, and come back with it;
# - with the entry disabled or removed the app writes them itself; enabled again, the integration has them;
# - with no app and no repository the integration's setup asks, and only then installs and starts the app and shows it in
#   the sidebar; closed during the build and started again it goes on with the same installation;
# - with two Nestbox apps installed the setup asks which, and starts the chosen one.
# Not reached: Home Assistant OS, a sign-in to Claude, the Marketplace's pages.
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
being_installed() { ha jobs info | jq -e --arg slug "$slug" \
  'any(.data.jobs[]; .name == "app_manager_install" and .reference == $slug and (.done | not))'; }
installations() { docker logs hassio_supervisor 2>&1 | grep -c "App '$slug' successfully installed" || true; }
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
sudo mkdir -p "$share/homeassistant/custom_components"
sudo cp -r "$root/custom_components/nestbox" "$share/homeassistant/custom_components/"
ha_ok core restart
wait_for "$soon" "installed without an entry, the app's entities" the_app_has_them
wait_for "$soon" "the offer of the integration's setup" offered
wait_for "$soon" "the offered setup in Home Assistant" offer_shown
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
# As on a system that never built the app: the build is long enough to close the page meanwhile.
wait_for 60 "the build cache emptied" docker builder prune --all --force
installed=$(installations)
open_setup
page_shows '.type == "form" and .step_id == "confirm"' || fail "the setup does not ask: $page"
sleep 5
{ repository_added || being_installed; } >/dev/null && fail "the setup began before the user agreed"
[ "$(nestbox_apps)" = '[]' ] || fail "an app is installed: $(nestbox_apps)"
submit '{"sidebar":true}'
page_shows '.type == "progress" and .progress_action == "install"' || fail "no progress after the agreement: $page"
wait_for 120 "the installation begun" being_installed
close_setup
open_setup
page_shows '.type == "progress" and .progress_action == "install"' || fail "the setup does not go on: $page"
being_installed >/dev/null || fail "the installation ended with the page"
wait_for 600 "the setup's end" setup_ended
page_shows '.type == "create_entry"' || fail "the setup made no entry: $page"
repository_added >/dev/null || fail "the repository was not added"
entry=$(jq -r .result.entry_id <<<"$page")
ha apps info "$slug" | jq -c '.data | {version, state, ingress_panel}'
ha apps info "$slug" | jq -e --arg version "$version" \
  '.data | .version == $version and .state == "started" and .ingress_panel == true' >/dev/null \
  || fail "the app is not this checkout's, does not run or is not in the sidebar"
[ "$(nestbox_apps)" = "[\"$slug\"]" ] || fail "not one app: $(nestbox_apps)"
[ "$(installations)" -eq $((installed + 1)) ] || fail "installed $(($(installations) - installed)) times"
wait_for "$soon" "the integration's entities" the_integration_has_them
[ "$(entries)" = "[\"$entry\"]" ] || fail "not one entry: $(entries)"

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

step "the logs"
docker logs "$app" 2>&1 | grep ha-bridge || true
# Home Assistant always warns about a custom integration: without that line its log was not read.
docker logs homeassistant 2>&1 | grep 'custom integration nestbox' >/dev/null || fail "Home Assistant's log was not read"
docker logs homeassistant 2>&1 | grep -i nestbox | grep ERROR && fail "Home Assistant logged errors about nestbox"
# An error in a task of the integration names it only in the lines of its traceback.
docker logs homeassistant 2>&1 | grep 'File ".*custom_components/nestbox/' && fail "the integration raised an error"
echo; echo PASS

#!/bin/bash
# Runs the app's link to Home Assistant (the service ha-bridge) in the app's image against a stand-in for Home
# Assistant, once for each answer an integration can give, and checks who writes the entities.
#
#   tools/test-ha-bridge.sh        runs on GitHub Actions only
#
# In a container of the running app the bridge would use the app's own files and its real Home Assistant, so this never
# runs there. The stand-in (tools/fake-ha.py) runs on the machine itself, since the app's image has no Python; its
# socket reaches the container in a mounted folder. In the container nestbox is a script that prints the fixed answers
# in tools/ha-payload/, and the service is started and stopped as s6 does it: run, a TERM, then finish within 5 s.
set -uo pipefail

[ "${GITHUB_ACTIONS:-}" = true ] || { echo "runs on GitHub Actions only: it starts the app's bridge" >&2; exit 2; }
root=$(cd "$(dirname "$0")/.." && pwd)
image=nestbox-app-bridge
box=nestbox-bridge
work=$(mktemp -d)
fake=
count=0
bad=0
self='{"slug":"44225ccf_nestbox","version":"0.4.1"}'

cleanup() {
  docker rm -f "$box" >/dev/null 2>&1
  [ -n "$fake" ] && kill "$fake" 2>/dev/null
  rm -rf "$work"
  docker rmi -f "$image" >/dev/null 2>&1
}
trap cleanup EXIT

echo "== build"
docker build --build-arg BUILD_ARCH=amd64 -t "$image" "$root/nestbox" || exit 1

mkdir "$work/app"
cat > "$work/app/nestbox" <<'STANDIN'
#!/bin/sh
# A stand-in for nestbox: the fixed answers of the queries the app asks, or no answer while the test says so. What a run
# is given is noted in /data/calls, and it answers with its prompt, `sleep N` after that time, `count ...` with the
# prompt's length. The three actions are noted there too; they are allowed while the test says so (`unattended`), the
# backup ends as `backup` says.
[ ! -e /test/ha/state/nestbox-down ] || { echo '{"error":{"code":"not_running","message":"","exit":4}}'; exit 4; }
case "$*" in
  "status --json") cat /test/answers/status.json ;;
  "sessions --limit 0 --json") cat /test/answers/sessions.json ;;
  "backup --json") cat /test/answers/backup.json ;;
  "usage history --limit 1 --json") cat /test/answers/usage.json ;;
  "settings --json")
    if [ -e /test/ha/state/unattended ]; then v=true; else v=false; fi
    echo '{"scope":"host","folder":"entry","nestbox":[{"key":"host_name","value":"example-host","set":true},
      {"key":"actions.unattended","value":"'$v'","set":'$v',"scope":"host"}]}' ;;
  "folders --json") echo '{"schema":1,"folders":[{"short":"work","path":"/data/work"},{"short":"held","path":"/data"}]}' ;;
  "restart held") echo "$*" >> /data/calls; echo "error: folder held is disabled; enable it to start its service" >&2; exit 1 ;;
  "restart "*) echo "$*" >> /data/calls; echo "$2 restarts once it is idle." ;;
  "update run") echo "$*" >> /data/calls; echo "Checking Claude Code; checking nestbox." ;;
  "backup run --json")
    echo "$*" >> /data/calls
    case $(cat /test/ha/state/backup 2>/dev/null) in
      slow) sleep 30 ;;
      failed) echo '{"state":"failed","message":"The backup did not finish: the disk is full."}' ;;
      unset) echo '{"error":{"code":"backup_not_set","message":"No backup destination is set.","exit":1}}'; exit 1 ;;
      *) echo '{"state":"ok","message":"The backup is in /share/backup."}' ;;
    esac ;;
  "claude -p"*)
    echo "$PWD: $*" >> /data/calls
    prompt=$(cat)
    case $prompt in "sleep "*) sleep "${prompt#sleep }" ;; "count "*) prompt="${#prompt} characters" ;; esac
    echo "answer to $prompt" ;;
  *) echo "$*" >> /test/unknown; exit 2 ;;
esac
STANDIN
cat > "$work/app/start" <<'START'
#!/bin/sh
# What the app's other services have done before the bridge starts, then the service itself.
mkdir -p /run/nestbox /data/nestbox/bin /data/nestbox/state /data/work
echo /test/ha/ha.sock > /run/nestbox/ha-socket
# As in seed.sh, the app's slug is asked for before the bridge can get a request.
( . /opt/nestbox/env.sh; rm -f "$NB_SELF"; nb_self /test/ha/ha.sock )
cp /test/app/nestbox /data/nestbox/bin/nestbox
chmod 755 /data/nestbox/bin/nestbox
touch /data/nestbox/state/s6-keeper.env
printf '%s\n' "$OPTIONS" > /data/options.json
if [ "$MANIFEST" = app ]; then
  # The app has put the integration there, and has a newer one now.
  /opt/nestbox/ha-integration.sh install
  ( cd /config/custom_components/nestbox && sed -i 's/"version": .*/"version": "0.0.1"/' manifest.json \
    && find . -type f ! -name .from-the-app -exec sha256sum {} + > .from-the-app )
elif [ -n "$MANIFEST" ]; then
  mkdir -p /config/custom_components/nestbox
  echo '{}' > /config/custom_components/nestbox/manifest.json
fi
service=/etc/s6-overlay/s6-rc.d/ha-bridge
"$service/run" &
pid=$!
stop() {
  kill -TERM "$pid"; wait "$pid"
  timeout 5 "$service/finish" || echo "finish ended with $?"
  exit 0
}
trap stop TERM
wait "$pid"
echo "the bridge ended by itself"
START

# --- the scenarios' tools

# scenario NAME: a new stand-in for Home Assistant, which answers 404 until `put code` says otherwise.
scenario() {
  close
  name=$1 count=$((count + 1)) failed=
  dir=$work/$count/state
  mkdir -p "$dir"
  put self "$self"
  echo; echo "== $name"
}
# put FILE TEXT: steers the stand-in (see tools/fake-ha.py).
put() { printf '%s\n' "$2" > "$dir/.new" && mv "$dir/.new" "$dir/$1"; }
# app [DOCKER-OPTION...]: starts both. The rounds come every second unless HA_INTERVAL is given.
app() {
  python3 "$root/tools/fake-ha.py" "$work/$count/ha.sock" "$dir" &
  fake=$!
  within 10 "the stand-in for Home Assistant" test -S "$work/$count/ha.sock"
  docker run -d --name "$box" --network none -v "$work/$count:/test/ha" -v "$work/app:/test/app:ro" \
    -v "$root/tools/ha-payload:/test/answers:ro" -e HA_INTERVAL=1 -e OPTIONS='{}' -e MANIFEST= "$@" \
    --entrypoint sh "$image" /test/app/start >/dev/null || fail "the container did not start"
}
stop() { docker stop -t 40 "$box" >/dev/null; }
# In every scenario: the bridge asks nestbox only what the stand-in knows, goes on until it is stopped, and finish
# ends in time.
close() {
  if [ -n "$fake" ]; then
    local unknown; unknown=$(docker exec "$box" cat /test/unknown 2>/dev/null)
    [ -z "$unknown" ] || fail "the stand-in for nestbox does not know: $unknown"
    if docker logs "$box" 2>&1 | grep 'ended by itself' >/dev/null; then fail "the bridge ended"; fi
    if docker logs "$box" 2>&1 | grep 'finish ended with' >/dev/null; then fail "finish did not end well"; fi
    if docker logs "$box" 2>&1 | grep 'ws-hold' >/dev/null; then fail "the log tells of the WebSocket's holder"; fi
    [ -n "$failed" ] || echo ok
    kill "$fake" 2>/dev/null; wait "$fake" 2>/dev/null
  fi
  fake=
  docker rm -f "$box" >/dev/null 2>&1
}
fail() {
  echo "FAIL: $name: $*"; bad=1
  if [ -z "$failed" ]; then
    failed=1
    echo "--- requests"; tail -n 60 "$dir/log"
    echo "--- the bridge"; docker logs --tail 40 "$box" 2>&1
  fi
}
# within SECONDS WHAT COMMAND...: until the command succeeds.
within() {
  local limit=$1 what=$2 end=$((SECONDS + $1)); shift 2
  until "$@"; do
    [ "$SECONDS" -lt "$end" ] || { fail "$what: not within $limit s"; return 1; }
    sleep 0.2
  done
}
# now WHAT-IS-WRONG COMMAND...: the command succeeds now.
now() { local what=$1; shift; "$@" || fail "$what"; }

# requests FILTER: jq on the list of all requests so far (a line that is still being written is left out).
requests() {
  jq -R 'fromjson? // empty' "$dir/requests" | jq -s "def push: .path == \"/core/api/nestbox/state\";
    def state: .path | startswith(\"/core/api/states/\"); $1"
}
holds() { [ "$(requests "$1")" = true ]; }
pushes() { requests '[.[] | select(push)] | length'; }
pushed() { [ "$(pushes)" -ge "$1" ]; }
pushed_with() { holds "([.[] | select(push and .code == $1)] | length) >= $2"; }
# last_push FILTER: the newest data the app gave.
last_push() { holds "[.[] | select(push)] | last | .body | $1"; }
nothing_written() { ! grep -E '^(POST|DELETE) /core/api/states/' "$dir/log"; }
nothing_written_after() { holds "(map(push and .code == $1) | index(true)) as \$i | [.[\$i:][] | select(state)] == []"; }
posts() { grep -c '^POST /core/api/states/' "$dir/log"; }
state_posted() { [ "$(posts)" -gt 0 ]; }
# now_states FILTER: jq on the states Home Assistant has now, by entity id.
now_states() { jq -e "$1" "$dir/states.json" >/dev/null 2>&1; }
ids=$(jq -c '[.[].entity_id] | sort' "$root/tools/ha-payload/want.json")
# This app's states: those of another account's app (sensor.nestbox_user_*) are not its own.
mine='startswith("sensor.nestbox_") and (startswith("sensor.nestbox_user_") | not)'
all_states() { now_states "[keys[] | select($mine)] == $ids"; }
all_unavailable() {
  all_states && now_states "[.[] | select(.entity_id | $mine) | .state] | unique == [\"unavailable\"]"
}
nothing_of_the_apps() {
  docker exec "$box" sh -c '[ ! -s /run/nestbox/ha/posted ] && ! ls /run/nestbox/ha/state/*.json 2>/dev/null'
}
logged_once() { [ "$(docker logs "$box" 2>&1 | grep -cF "($1)")" -eq 1 ]; }
asked_who_it_is() { [ "$(grep -c '^GET /addons/self/info' "$dir/log")" -ge "$1" ]; }
# ask EVENT DATA...: Home Assistant fires the event once for each of the data, all at once.
ask() {
  local event=$1; shift
  within 10 "the events before" test ! -e "$dir/send"
  put send "$(printf '%s\n' "$@" | jq -c --arg e "$event" '{event: $e, data: .}')"
}
# answered DONE ID FILTER: exactly one event DONE answers the request, and its data are so.
answered() {
  holds "[.[] | select(.path == \"/core/api/events/$1\" and .body.id == \"$2\") | .body] | length == 1 and (.[0] | $3)"
}
# In the answers of all runs: whose they are.
from_here='.app == "44225ccf_nestbox"'
# nothing_about ID: neither an answer nor a line in the log.
nothing_about() {
  holds "[.[] | select(.path | startswith(\"/core/api/events/\")) | select(.body.id == \"$1\")] == []" \
    && ! docker logs "$box" 2>&1 | grep -F " $1 "
}
calls() { docker exec "$box" sh -c 'cat /data/calls 2>/dev/null | wc -l'; }
called() { docker exec "$box" cat /data/calls 2>/dev/null | grep -qxF "$1"; }
# announced N: how often the app offered the integration's setup so far; withdrawn N: how often it took the offer back,
# each time a message the Supervisor held.
announced() { [ "$(grep -c '^POST /discovery$' "$dir/log")" -eq "$1" ]; }
withdrawn() {
  holds "[.[] | select(.method == \"DELETE\" and (.path | startswith(\"/discovery/\"))) | .code] == [range($1) | 200]"
}
connected() { [ "$(grep -c '^GET /core/websocket' "$dir/log")" -ge "$1" ]; }

# --- the scenarios

scenario "no integration"
put states 'sensor.nestbox_folder_old
sensor.nestbox_user_status
sensor.other'
app
within 10 "the first state" state_posted
within 5 "all states" all_states
now "the old states were not looked for" grep -q '^GET /core/api/states$' "$dir/log"
now "another state was touched" now_states 'has("sensor.other")'
now "the state of another account's app was touched" now_states 'has("sensor.nestbox_user_status")'
now "a state came before the second 404" holds '(map(state) | index(true)) as $i | [.[:$i][] | select(push)] | length >= 2'
now "a state has more than a state and attributes" \
  holds 'all(.[] | select(state and .method == "POST"); .body | keys == ["attributes", "state"])'
now "a state is not the mapping's" \
  now_states '."sensor.nestbox_folder_my_work" | .state == "down"
    and .attributes.folder == "my \"work\" \u7b46\u8a18"'
# The WebSocket's login has all states posted once more; from then on only those that change.
sleep 7; n=$(posts); sleep 5
now "states that did not change were posted again" test "$(posts)" -eq "$n"

scenario "handed from the start"
put code 200
put states sensor.nestbox_folder_old
app
within 10 "the data" pushed 3
now "the data are not whole" last_push '.protocol == 1 and .app.slug == "44225ccf_nestbox" and .interval == 1
  and .installed and (.stopping | not) and .status.host.name == "example-host" and .sessions.total == 2
  and .status.host.logins[0].expires.earlier == "2027-01-10T00:00:00Z" and .min_integration and .backup.keep_count == 7 and .usage.records[0].id == 40
  and .runs == {enabled: true, running: 0, queued: 0} and .actions == [] and .placed_integration == null'
now "the entities are not the app's" last_push "([.entities[].entity_id] | sort) == $ids"
put nestbox-down 1
within 10 "the data without an answer of nestbox" \
  last_push '.status == null and .sessions == null and .usage == null and .installed'
rm "$dir/nestbox-down"
within 10 "the data with nestbox again" last_push '.status != null and .sessions != null'
now "states were written" nothing_written

scenario "an integration that is too old"
put code 200
put too_old 1
app
within 10 "the data" pushed 4
now "the log does not tell of it once" test "$(docker logs "$box" 2>&1 | grep -c 'is older than this app needs')" -eq 1
now "states were written" nothing_written

scenario "integration installed later"
app
within 15 "all states" all_states
put code 200
within 10 "the data" pushed_with 200 3
now "states were written after the first 200" nothing_written_after 200
now "the app still has states of its own" nothing_of_the_apps

scenario "integration removed"
put code 200
app
within 10 "the data" pushed_with 200 2
now "states were written" nothing_written
put code 404
within 15 "all states" all_states

scenario "loading"
put code 503
app
within 10 "the data" pushed 4
stop
now "states were written" nothing_written

scenario "timeout"
put delay 16
app
within 50 "two requests without an answer" pushed 2
now "states were written" nothing_written
put delay 0
within 40 "all states once answers come" all_states

scenario "a request in the integration's answer"
# This app is not the first one here (no local apps folder): the request is answered with an error, once, and its result
# goes with the data until the integration no longer asks.
put code 200
put asked '[{"id":"r1","op":"add_account","account":"user"}]'
app
within 15 "the request's result" last_push '.requests_done | any(.id == "r1" and .status == "error")'
now "the data say that this app adds no accounts" last_push '.accounts.can_add == false'
put asked '[]'
within 15 "the result goes once it is not asked for" last_push '.requests_done == []'
now "the request was done more than once" test "$(docker logs "$box" 2>&1 | grep -c 'request add_account r1')" -eq 1
stop

scenario "ha_entities off, no integration"
put states 'sensor.nestbox_folder_old
sensor.nestbox_user_status
sensor.other'
app -e OPTIONS='{"ha_entities":false}'
within 10 "the old state goes" now_states 'keys == ["sensor.nestbox_user_status", "sensor.other"]'
within 10 "the data" pushed 4
now "the entities are not in the data" last_push "([.entities[].entity_id] | sort) == $ids"
stop
now "states were posted" test "$(posts)" -eq 0

scenario "another app has the entry"
put code 409
app
within 10 "the data" pushed 4
now "states were written" nothing_written

for c in 426 400 401; do
  scenario "refused with $c"
  put code "$c"
  app
  within 10 "the data" pushed 4
  now "states were written" nothing_written
  now "the refusal is not once in the log" logged_once "$c"
done

scenario "no slug yet, the integration is installed"
rm "$dir/self"
app -e MANIFEST=1
# Once before the bridge starts, then at least four times by the bridge.
within 10 "the question for the slug" asked_who_it_is 5
now "data went without a slug" test "$(pushes)" -eq 0
now "states were written" nothing_written
put self "$self"
within 10 "the data" pushed 1
within 15 "all states" all_states

scenario "no slug, no integration"
rm "$dir/self"
app
within 10 "all states" all_states
now "data went without a slug" test "$(pushes)" -eq 0

scenario "Home Assistant starts"
put core STARTING
app
within 20 "the data" pushed 5
now "states were written" nothing_written
put core RUNNING
within 10 "all states" all_states

scenario "ha_entities off, integration"
put code 200
app -e OPTIONS='{"ha_entities":false}'
within 10 "the data" pushed 3
now "the entities are not in the data" last_push "([.entities[].entity_id] | sort) == $ids"
now "states were written" nothing_written

scenario "stop while handed"
put code 200
app
within 10 "the data" pushed 2
stop
now "the last request does not say that the app stops" \
  holds 'last | push and .body.stopping and .body.status.host.name == "example-host"'
now "states were written" nothing_written

scenario "stop while the app writes"
app
within 15 "all states" all_states
stop
now "the states are not unavailable" all_unavailable
now "an attribute was lost" now_states '."sensor.nestbox_folder_entry".attributes.folder == "entry"'
now "an integration was told of the stop" holds '[.[] | select(push and .body.stopping)] == []'

scenario "the app writes, then an error, then a stop"
app
within 15 "all states" all_states
put code 500
within 10 "the data" pushed_with 500 3
now "states were written after the first 500" nothing_written_after 500
stop
now "the states are not unavailable" all_unavailable

scenario "runs"
app
ask nestbox_run '{"id":"plain","folder":"work","prompt":"hello"}'
within 15 "the answer" answered nestbox_run_done plain "$from_here"' and .status == "ok" and .folder == "work"
  and .result == "answer to hello\n" and .exit_code == 0 and .truncated == false and .duration_s >= 0'
now "Claude Code was not called in the folder, with nothing more" called "/data/work: claude -p"
ask nestbox_run '{"id":"another","app":"32eb3618_nestbox","folder":"work","prompt":"hello"}' \
  '{"id":"named","app":"44225ccf_nestbox","folder":"work","prompt":"hello","model":"opus"}'
within 15 "the answer to a request that names the app" answered nestbox_run_done named "$from_here"' and .status == "ok"'
now "the model did not reach Claude Code" called "/data/work: claude -p --model opus"
now "another app's request was taken" nothing_about another
ask nestbox_run '{"id":"long","folder":"work","prompt":"hello","model":"claude-opus-5[1m]"}'
within 15 "the answer with a longer model name" answered nestbox_run_done long "$from_here"' and .status == "ok"'
now "the longer model name did not reach Claude Code" called "/data/work: claude -p --model claude-opus-5[1m]"
ask nestbox_run '{"id":"two","folder":"work","prompt":"hello","model":"a b"}' \
  '{"id":"option","folder":"work","prompt":"hello","model":"-x"}' \
  '{"id":"number","folder":"work","prompt":"hello","model":5}'
for i in two option number; do
  within 15 "the refusal of a model" answered nestbox_run_done "$i" "$from_here"' and .status == "error"
    and .folder == "work" and .result ==
      "The model name may hold letters, digits, dots, hyphens, underscores and brackets only.\n"'
done
ask nestbox_run "{\"id\":\"large\",\"folder\":\"work\",\"prompt\":\"count $(printf '%0100000d' 0)\"}"
within 15 "the answer to a prompt of 100 KB" answered nestbox_run_done large "$from_here"' and .status == "ok"
  and .result == "answer to 100006 characters\n"'
ask nestbox_run '{"id":"unlisted","folder":"elsewhere","prompt":"hello"}'
within 15 "the refusal of a folder" \
  answered nestbox_run_done unlisted "$from_here"' and .status == "error" and .folder == "elsewhere"'

scenario "runs, more than fit"
app
data=()
for i in 1 2 3 4 5 6 7 8 9 10 11 12; do data+=("{\"id\":\"b$i\",\"folder\":\"work\",\"prompt\":\"sleep 1\"}"); done
ask nestbox_run "${data[@]}" '{"id":"another","app":"32eb3618_nestbox","folder":"work","prompt":"hello"}'
all_answered() {
  holds '[.[] | select(.path == "/core/api/events/nestbox_run_done") | .body] | (map(.id) | unique | length) == 12
    and length == 12 and all(.[]; '"$from_here"' and .folder == "work" and IN(.status; "ok", "busy"))
    and any(.[]; .status == "ok") and any(.[]; .status == "busy")'
}
within 60 "an answer for each" all_answered
now "another app's request was taken" nothing_about another

scenario "ha_runs off"
app -e OPTIONS='{"ha_runs":false}'
ask nestbox_run '{"id":"another","app":"32eb3618_nestbox","folder":"work","prompt":"hello"}' \
  '{"id":"plain","folder":"work","prompt":"hello"}'
within 15 "the answer" answered nestbox_run_done plain "$from_here"' and .status == "disabled" and .folder == "work"'
now "another app's request was taken" nothing_about another

scenario "runs, no slug"
rm "$dir/self"
app
ask nestbox_run '{"id":"named","app":"44225ccf_nestbox","folder":"work","prompt":"hello"}' \
  '{"id":"plain","folder":"work","prompt":"hello"}'
within 15 "the answer" answered nestbox_run_done plain '.app == null and .status == "ok" and .folder == "work"'
now "a request that names an app was taken" nothing_about named

scenario "actions Nestbox does not allow"
app
within 15 "the data" pushed 2
now "actions are offered" last_push '.actions == []'
ask nestbox_action '{"id":"plain","action":"backup_now"}' '{"id":"odd","action":"remove_all"}' \
  '{"id":"another","app":"32eb3618_nestbox","action":"backup_now"}'
within 15 "the refusal" answered nestbox_action_done plain "$from_here"' and .action == "backup_now"
  and .status == "error" and .message == "Nestbox does not let programs without a terminal do this."'
within 15 "the refusal of an unknown action" answered nestbox_action_done odd "$from_here"' and .action == "remove_all"
  and .status == "error" and .message == "There is no action \"remove_all\"."'
now "another app's request was taken" nothing_about another
now "nestbox was asked to act" test "$(calls)" -eq 0

scenario "actions"
put unattended 1
app -e HA_ACTION_LIMIT=2
within 15 "the actions" last_push '.actions == ["restart_folder", "check_update", "backup_now"]'
ask nestbox_action '{"id":"restart","app":"44225ccf_nestbox","action":"restart_folder","folder":"work"}' \
  '{"id":"update","app":"44225ccf_nestbox","action":"check_update"}' \
  '{"id":"backup","app":"44225ccf_nestbox","action":"backup_now"}' \
  '{"id":"another","app":"32eb3618_nestbox","action":"check_update"}'
within 15 "the restart" answered nestbox_action_done restart "$from_here"' and .action == "restart_folder"
  and .status == "ok" and .message == "work restarts once it is idle."'
within 15 "the update" answered nestbox_action_done update "$from_here"' and .action == "check_update"
  and .status == "ok" and .message == "Checking Claude Code; checking nestbox."'
within 15 "the backup" answered nestbox_action_done backup "$from_here"' and .action == "backup_now"
  and .status == "ok" and .message == "The backup is in /share/backup."'
now "nestbox was not asked to restart the folder" called "restart work"
now "nestbox was not asked to update" called "update run"
now "nestbox was not asked for a backup" called "backup run --json"
now "another app's request was taken" nothing_about another
ask nestbox_action '{"id":"held","action":"restart_folder","folder":"held"}'
within 15 "nestbox's own refusal" answered nestbox_action_done held '.status == "error"
  and .message == "folder held is disabled; enable it to start its service"'
n=$(calls)
ask nestbox_action '{"id":"all","action":"restart_folder","folder":"all"}' '{"id":"none","action":"restart_folder"}' \
  '{"id":"option","action":"restart_folder","folder":"--all"}'
for i in all none option; do
  within 15 "the refusal of a folder" answered nestbox_action_done "$i" '.status == "error"
    and (.message | startswith("Nestbox does not list a folder named"))'
done
now "nestbox was asked to act" test "$(calls)" -eq "$n"
put backup failed
ask nestbox_action '{"id":"failed","action":"backup_now"}'
within 15 "a backup that failed" answered nestbox_action_done failed '.status == "error"
  and .message == "The backup did not finish: the disk is full."'
put backup unset
ask nestbox_action '{"id":"unset","action":"backup_now"}'
within 15 "a backup without a destination" answered nestbox_action_done unset '.status == "error"
  and .message == "No backup destination is set."'
put backup slow
ask nestbox_action '{"id":"slow","action":"backup_now"}'
within 15 "a backup that takes long" answered nestbox_action_done slow '.status == "ok"
  and .message == "The backup is still under way."'
rm "$dir/unattended"
within 15 "no actions any more" last_push '.actions == []'

scenario "the integration is not installed"
app
within 15 "all states" all_states
n=$(pushes); within 30 "five more rounds" pushed $((n + 5))
now "the setup was offered" announced 0

scenario "installed without an entry, then set up, then removed"
app -e MANIFEST=1
within 15 "the offer" announced 1
now "the offer is not for this app" \
  holds '[.[] | select(.path == "/discovery") | .body] == [{service: "nestbox", config: {slug: "44225ccf_nestbox"}}]'
now "the offer came before the second 404" \
  holds '(map(.path == "/discovery") | index(true)) as $i | [.[:$i][] | select(push)] | length >= 2'
n=$(pushes); within 30 "five more rounds" pushed $((n + 5))
now "the setup was offered again" announced 1
now "the offer was taken back" withdrawn 0
put code 200
within 10 "the offer is taken back" withdrawn 1
n=$(pushes); within 20 "three more rounds" pushed $((n + 3))
now "it was taken back again" withdrawn 1
put code 404
within 15 "a new offer once the entry is gone" announced 2
docker exec "$box" rm -r /config/custom_components/nestbox
within 10 "the offer is taken back without the integration" withdrawn 2
n=$(pushes); within 20 "three more rounds" pushed $((n + 3))
now "the setup was offered without the integration" announced 2

integration_is() { [ "$(docker exec "$box" /opt/nestbox/ha-integration.sh state)" = "$1" ]; }
scenario "the app renews the integration it has put there"
put code 200
app -e MANIFEST=app
within 10 "the version of the files" last_push ".placed_integration == $(jq .version "$root/custom_components/nestbox/manifest.json")"
now "the log does not tell of it" grep -q 'the integration is updated from 0.0.1 to' <(docker logs "$box" 2>&1)
now "it counts as not loaded" integration_is there

scenario "installed, but Home Assistant has not restarted"
put handlers other
app -e MANIFEST=1
within 15 "all states" all_states
n=$(pushes); within 20 "three more rounds" pushed $((n + 3))
now "the setup was offered" announced 0
now "the panel would not ask for the restart" integration_is restart
put handlers nestbox
within 10 "the offer" announced 1
now "the panel would still ask for the restart" integration_is there

scenario "the offer outlasts the app's container"
app -e MANIFEST=1
within 15 "the offer" announced 1
stop
put code 200
docker start "$box" >/dev/null
within 15 "the offer is taken back" withdrawn 1

# A reconnect starts one round at once; after it a round comes every 10 s again, not every 5.
scenario "handed, after a reconnect"
put code 200
app -e HA_INTERVAL=10
within 10 "the data" pushed 1
within 10 "the WebSocket" connected 1
sleep 12
put drop 1
within 15 "the WebSocket again" connected 2
n=$(pushes); sleep 30; n=$(($(pushes) - n))
now "$n rounds in 30 s, not 2 to 4" test "$n" -ge 2 -a "$n" -le 4

close
echo
[ "$bad" = 0 ] && echo PASS
exit "$bad"

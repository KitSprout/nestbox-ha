#!/bin/bash
# A complete Home Assistant (the published Supervisor and Core) on a GitHub Actions runner, with this checkout's app
# built and started by the Supervisor, as on a user's system; the Supervisor's own checks start it the same way.
#
#   tools/test-ha-supervisor.sh        runs on GitHub Actions only: it takes over the machine's Docker
#
# Checked:
# - the app comes from the repository's real address: git in the Supervisor's container reads that address from a
#   copy of this checkout, so the app has the slug it has everywhere;
# - without an integration the app writes its entities;
# - a view of an integration (tools/ha-probe) is reached from the app through the Supervisor, and takes over these
#   entities under their ids; it answers again after a restart of Home Assistant, and no 404 is answered meanwhile;
# - a disabled and a removed entry answer 404, and the app's bridge, started again, writes its entities.
# Not reached: Home Assistant OS, a sign-in to Claude, the Marketplace's pages.
set -euo pipefail

[ "${GITHUB_ACTIONS:-}" = true ] || { echo "runs on GitHub Actions only: it takes over the machine's Docker" >&2; exit 2; }
root=$(cd "$(dirname "$0")/.." && pwd)
share=/tmp/supervisor/data
address=https://github.com/KitSprout/nestbox-ha
slug=$(printf %s "$address" | tr '[:upper:]' '[:lower:]' | sha1sum | cut -c1-8)_nestbox
app=app_$slug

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
# One command on Home Assistant's WebSocket, for what its REST API does not offer.
core_ws() {
  { printf '%s\n' '{"type":"auth","access_token":"none"}' "$1"; sleep 5; } \
    | docker exec -i "$app" sh -c 'websocat -t -E --ws-c-uri=ws://supervisor/core/websocket - \
        "ws-c:unix:$(cat /run/nestbox/ha-socket)"' | grep '"id":1' | jq -e .success >/dev/null || fail "WebSocket: $1"
}
bridge() { docker exec "$app" /command/s6-svc "$@" /run/service/ha-bridge; }

entities='["sensor.nestbox_run","sensor.nestbox_status"]'
hand_over() { code POST /nestbox/state "{\"entities\":$entities}"; }
hands_over() { [ "$(hand_over)" = 200 ]; }
states() { body GET /states | jq -c '[.[] | select(.entity_id | startswith("sensor.nestbox_"))] | sort_by(.entity_id)'; }
ids_are_ours() { [ "$(states | jq -c 'map(.entity_id)')" = "$entities" ]; }
written_by() { ids_are_ours && [ "$(states | jq -c 'map(.attributes.written_by) | unique')" = "$1" ]; }

step "Supervisor"
versions=$(curl -fsS --retry 3 https://version.home-assistant.io/stable.json)
image=ghcr.io/home-assistant/amd64-hassio-supervisor:$(jq -r .supervisor <<<"$versions")
mkdir -p "$share"
git init -q --bare "$share/nestbox-ha.git"
git -C "$share/nestbox-ha.git" symbolic-ref HEAD refs/heads/main
git -C "$root" push -q "$share/nestbox-ha.git" HEAD:refs/heads/main
docker run -d --name hassio_supervisor --privileged \
  --security-opt seccomp=unconfined --security-opt apparmor=unconfined \
  -v /run/docker.sock:/run/docker.sock:rw -v /run/dbus:/run/dbus:ro -v /run/supervisor:/run/os:rw \
  -v "$share:/data:rw,slave" -v /etc/machine-id:/etc/machine-id:ro \
  -e SUPERVISOR_SHARE="$share" -e SUPERVISOR_NAME=hassio_supervisor -e SUPERVISOR_MACHINE=qemux86-64 \
  "$image" >/dev/null
docker exec hassio_supervisor git config --system "url.file:///data/nestbox-ha.git.insteadOf" "$address"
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
wait_for 180 "the app's entities" ids_are_ours
states | jq .

step "an integration takes them over"
[ "$(hand_over)" = 404 ] || fail "without the integration the path should answer 404"
sudo mkdir -p "$share/homeassistant/custom_components"
sudo cp -r "$root/tools/ha-probe/nestbox" "$share/homeassistant/custom_components/"
ha_ok core restart
# The bridge is stopped, so that it does not write these entities; the requests come from here.
bridge -wD -T 20000 -d
entry=$(body POST /config/config_entries/flow '{"handler":"nestbox"}' | jq -r '.result.entry_id // empty')
[ -n "$entry" ] || fail "the entry was not created"
wait_for 30 "the first 200" hands_over
written_by '["probe"]' || fail "the entities were not taken over: $(states)"

step "a restart of Home Assistant"
codes=$(mktemp)
ha_ok core restart &
restart=$!
while kill -0 "$restart" 2>/dev/null; do hand_over >> "$codes" || true; sleep 1; done
wait "$restart" || fail "the restart failed"
# Also right after the restart: until then the Supervisor itself answers, with 502.
again() { hand_over | tee -a "$codes" | grep -qx 200; }
wait_for 60 "200 again" again
echo "answers during the restart:"; uniq -c "$codes"
grep -qx 502 "$codes" || fail "no 502 was seen, so the restart was not observed"
grep -qx 404 "$codes" && fail "a 404 reached the app during the restart"
written_by '["probe"]' || fail "the entities did not come back: $(states)"

step "disabled, enabled, removed"
core_ws "{\"id\":1,\"type\":\"config_entries/disable\",\"entry_id\":\"$entry\",\"disabled_by\":\"user\"}"
[ "$(hand_over)" = 404 ] || fail "a disabled entry should answer 404"
core_ws "{\"id\":1,\"type\":\"config_entries/disable\",\"entry_id\":\"$entry\",\"disabled_by\":null}"
wait_for 30 "200 after enabling" hands_over
written_by '["probe"]' || fail "the entities did not come back: $(states)"
[ "$(code DELETE "/config/config_entries/entry/$entry")" = 200 ] || fail "the entry was not removed"
[ "$(hand_over)" = 404 ] || fail "a removed entry should answer 404"
bridge -u
wait_for 120 "the app's entities again" written_by '[null]'

# Home Assistant always warns about a custom integration: without that line its log was not read.
docker logs homeassistant 2>&1 | grep 'custom integration nestbox' >/dev/null || fail "Home Assistant's log was not read"
docker logs homeassistant 2>&1 | grep -i nestbox | grep ERROR && fail "Home Assistant logged errors about nestbox"
echo; echo PASS

#!/bin/sh
# Checks the data the app gives an integration in Home Assistant (nestbox/rootfs/opt/nestbox/ha-payload.jq) against
# fixed answers of Nestbox: tools/ha-payload/{status,sessions,backup,usage}.json in, expected.json out. want.json
# there is what ha-entities.jq makes of the same answers. After a deliberate change: tools/test-ha-payload.sh --write,
# and review the diff of both.
set -eu
d=$(dirname "$0")/ha-payload
app=$(dirname "$0")/../nestbox/rootfs/opt/nestbox
t=$(mktemp -d); trap 'rm -rf "$t"' EXIT
echo null > "$t/null"
# want STATUS USAGE INSTALLED: the entities, as ha-bridge.sh has them made for the payload.
want() {
  jq -n -a --slurpfile a "$1" --slurpfile b "$2" \
    --argjson ctx "{\"installed\":$3,\"runs\":true,\"running\":1,\"queued\":0}" \
    "\$a[0] as \$st | \$b[0] as \$us | $(cat "$app/ha-entities.jq")"
}
# payload STATUS WANT INSTALLED STOPPING: the other answers are always there.
payload() {
  jq -n -a --slurpfile st "$1" --slurpfile se "$d/sessions.json" \
    --slurpfile ba "$d/backup.json" --slurpfile us "$d/usage.json" --slurpfile want "$2" \
    --argjson ctx "{\"slug\":\"44225ccf_nestbox\",\"version\":\"0.4.1\",\"interval\":30,\"installed\":$3,\"placed\":null,
      \"stopping\":$4,\"runs\":{\"enabled\":true,\"running\":1,\"queued\":0},\"actions\":[],\"account\":\"\",
      \"accounts\":{\"can_add\":true,\"copies\":[{\"name\":\"user\",\"slug\":\"nestbox-user\",
      \"folder\":\"/addons/nestbox-user\",\"files\":\"unchanged\",\"version\":\"0.4.1\"}]},
      \"requests_done\":[{\"id\":\"r1\",\"status\":\"ok\",\"message\":\"placed\",\"slug\":\"nestbox-user\"}]}" \
    -f "$app/ha-payload.jq"
}
want "$d/status.json" "$d/usage.json" true > "$t/want.json"
if [ "${1:-}" = --write ]; then
  cp "$t/want.json" "$d/want.json"
  payload "$d/status.json" "$d/want.json" true false > "$t/full.json"
  cp "$t/full.json" "$d/expected.json"
  echo "wrote $d/want.json and $d/expected.json"; exit 0
fi

bad=0
is() { jq -e "$2" "$1" > /dev/null || { echo "ha-payload: not so in $(basename "$1"): $2"; bad=1; }; }

diff -u "$d/want.json" "$t/want.json" || bad=1
payload "$d/status.json" "$d/want.json" true false > "$t/full.json"
diff -u "$d/expected.json" "$t/full.json" || bad=1
is "$t/full.json" '.protocol == 1 and .app.slug == "44225ccf_nestbox" and .interval == 30 and .stopping == false'
is "$t/full.json" '(.status.host | has("limits") | not) and (.status | has("sources") | not)'
is "$t/full.json" '.status.host.name == "example-host" and .status.pending_changes == 2'
is "$t/full.json" '[.sessions, .backup, .usage | type] == ["object", "object", "object"]'
# The sensor of the sign-in's end needs it; Nestbox's documentation of 0.4.1 does not promise it (docs/development.md).
is "$t/full.json" '.status.host.logins[0].expires.earlier == "2027-01-10T00:00:00Z"'
is "$t/full.json" '.min_integration | test("^[0-9]+([.][0-9]+){2,3}$")'
# The folder's name holds quotes, a space and letters outside ASCII.
is "$t/full.json" '[.entities[] | select(.folder == "my \"work\" \u7b46\u8a18")] | length == 1'
is "$t/full.json" '[.entities[] | select(.folder == null) | .entity_id] | index("sensor.nestbox_status") != null'
is "$t/full.json" 'all(.entities[]; keys == ["entity_id", "folder", "kind", "scope"])'
is "$t/full.json" '[.entities[] | select(.kind) | [.kind, .scope]] == [["weekly_all", null], ["weekly_scoped", "Opus 5"]]'

# Nestbox does not answer: null, which is not an empty list.
want "$t/null" "$t/null" true > "$t/want-down.json"
payload "$t/null" "$t/want-down.json" true false > "$t/down.json"
is "$t/down.json" '.status == null and .sessions == null and .installed == true'
is "$t/down.json" '[.backup, .usage] == [null, null]'
is "$t/down.json" '[.entities[].entity_id] == ["sensor.nestbox_status", "sensor.nestbox_run"]'
# Not set up yet.
want "$t/null" "$t/null" false > "$t/want-new.json"
payload "$t/null" "$t/want-new.json" false false > "$t/new.json"
is "$t/new.json" '.installed == false and .status == null'
# The app stops.
payload "$d/status.json" "$d/want.json" true true > "$t/stop.json"
is "$t/stop.json" '.stopping == true and .status.host.name == "example-host"'
# A value Nestbox could not read is the text "unknown", whatever its type.
jq '.host = "unknown"' "$d/status.json" > "$t/unread.json"
payload "$t/unread.json" "$d/want.json" true false > "$t/unknown.json"
is "$t/unknown.json" '.status.host == "unknown"'

[ "$bad" = 0 ] && echo "ha-payload: as expected"
exit "$bad"

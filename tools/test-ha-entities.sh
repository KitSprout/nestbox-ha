#!/bin/sh
# Checks the mapping from Nestbox's answers to Home Assistant states (nestbox/rootfs/opt/nestbox/ha-entities.jq)
# against fixed answers: tools/ha-entities/{status,usage}.json in, expected.json out. After a deliberate change to
# the mapping: tools/test-ha-entities.sh --write, and review the diff of expected.json.
set -eu
d=$(dirname "$0")/ha-entities
jqf=$(dirname "$0")/../nestbox/rootfs/opt/nestbox/ha-entities.jq
run() {
  jq -n --argjson st "$(cat "$d/status.json")" --argjson us "$(cat "$d/usage.json")" \
    --argjson ctx '{"installed":true,"runs":true,"running":1,"queued":0}' -f "$jqf"
  jq -n --argjson st null --argjson us null \
    --argjson ctx '{"installed":false,"runs":false,"running":0,"queued":0}' -f "$jqf"
  jq -n --argjson st null --argjson us null \
    --argjson ctx '{"installed":true,"runs":true,"running":0,"queued":2}' -f "$jqf"
  jq -n --argjson st "$(cat "$d/status.json")" --argjson us null \
    --argjson ctx '{"installed":true,"runs":false,"running":0,"queued":0}' -f "$jqf"
  # An app of a further account: its name in every id and friendly name.
  jq -n --argjson st "$(cat "$d/status.json")" --argjson us "$(cat "$d/usage.json")" \
    --argjson ctx '{"installed":true,"runs":true,"running":0,"queued":0,"account":"user"}' -f "$jqf"
}
if [ "${1:-}" = --write ]; then run > "$d/expected.json"; echo "wrote $d/expected.json"; exit 0; fi
out=$(mktemp); trap 'rm -f "$out"' EXIT
run > "$out"
diff -u "$d/expected.json" "$out" && echo "ha-entities mapping: as expected"

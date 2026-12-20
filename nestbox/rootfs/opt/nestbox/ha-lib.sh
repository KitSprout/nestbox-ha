# Shared by ha-bridge.sh, ha-run.sh and the ha-bridge service's finish (sourced, not run): Home Assistant through
# the Supervisor's socket, whose path seed.sh saves at every start (/run/nestbox/ha-socket; no token is needed).
. /opt/nestbox/env.sh
HA_DIR=/run/nestbox/ha         # posted states, prompts and outputs of runs, the runs' lock
HA_RUNS=/data/ha-runs          # the journal: one file per accepted run, removed once it is answered
HA_SOCK=$(cat /run/nestbox/ha-socket 2>/dev/null || true)
mkdir -p "$HA_DIR/state" "$HA_RUNS"

# ha_api METHOD PATH [JSON-FILE]: Home Assistant's REST API; prints the body, fails on an HTTP error.
ha_api() {
  if [ -n "${3:-}" ]; then
    curl -fsS --max-time 15 --unix-socket "$HA_SOCK" -X "$1" -H 'Content-Type: application/json' \
      --data-binary "@$3" "http://supervisor/core/api$2"
  else
    curl -fsS --max-time 15 --unix-socket "$HA_SOCK" -X "$1" "http://supervisor/core/api$2"
  fi
}

# nestbox with a time limit: a keeper that does not answer must not stop the bridge.
nb() { timeout -k 5 30 nestbox "$@"; }

# ha_answer ID STATUS EXIT_CODE DURATION_S FOLDER USER [RESULT-FILE]: the event nestbox_run_done, and one log line.
# The result is cut at 24000 bytes, without a broken character at the end, so the event stays under Home Assistant's
# 32 KB for event data (larger data is stored as {}).
ha_answer() {
  a=$(mktemp "$HA_DIR/answer.XXXXXX")
  trunc=false
  if [ -n "${7:-}" ] && [ -s "$7" ]; then
    head -c 24000 "$7" > "$a.r"
    [ "$(wc -c < "$7")" -gt 24000 ] && trunc=true
  else
    : > "$a.r"
  fi
  jq -n --arg id "$1" --arg s "$2" --arg c "$3" --arg d "$4" --argjson t "$trunc" --rawfile r "$a.r" \
    '{id: $id, status: $s, exit_code: ($c | tonumber? // null), duration_s: ($d | tonumber? // 0),
      result: ($r | sub("�+$"; "")), truncated: $t}' > "$a"
  i=0
  until ha_api POST /events/nestbox_run_done "$a" >/dev/null 2>&1; do
    i=$((i + 1)); [ $i -lt 3 ] || { echo "[nestbox] ha run $1: the answer could not be sent to Home Assistant"; break; }
    sleep 5
  done
  echo "[nestbox] ha run $1 folder=$5 user=$6 status=$2 exit=$3 ${4}s"
  rm -f "$a" "$a.r"
}

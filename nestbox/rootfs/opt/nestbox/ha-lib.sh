# Shared by ha-bridge.sh, ha-run.sh, ha-action.sh and the ha-bridge service's finish (sourced, not run): Home Assistant
# through the Supervisor's socket, whose path seed.sh saves at every start (/run/nestbox/ha-socket; no token is needed).
. /opt/nestbox/env.sh
HA_DIR=/run/nestbox/ha         # posted states, prompts and outputs of runs, the runs' lock
HA_RUNS=/data/ha-runs          # the journal: one file per accepted run, removed once it is answered or given up
HA_MANIFEST=/config/custom_components/nestbox/manifest.json   # there while the integration is installed
HA_MARK=/config/custom_components/nestbox/.from-the-app       # in a copy of it that the app has put there (ha-integration.sh)
HA_NOT_LOADED=$HA_DIR/not-loaded   # there while Home Assistant does not know the installed integration, before a restart
HA_OFFER=/data/ha-discovery    # the uuid of the message that offers the integration's setup (ha_announce)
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

# ha_slug: this app's slug; nothing while the Supervisor has not told it.
ha_slug() { jq -r '.slug // empty' "$NB_SELF" 2>/dev/null; }

# ha_ours: whether the request on stdin (an event as the WebSocket gives it) is for this app: it names no app, or this
# one. Two apps on one Home Assistant hear the same events. While the slug is unknown a request that names an app is
# nobody's here.
ha_ours() {
  jq -e --arg me "$(ha_slug)" '.event.data.app as $app | $app == null or $app == "" or $app == $me' >/dev/null 2>&1
}

# ha_send EVENT FILE: fires an event of Home Assistant with the data in the file; tried 3 times.
ha_send() {
  i=0
  until ha_api POST "/events/$1" "$2" >/dev/null 2>&1; do
    i=$((i + 1)); [ $i -lt 3 ] || return 1
    sleep 5
  done
}

# ha_answer ID STATUS EXIT_CODE DURATION_S FOLDER USER [RESULT-FILE]: the event nestbox_run_done, and one log line.
# The result is cut so that the whole event, as JSON, stays within 30000 bytes (Home Assistant stores event data up to
# 32 KB, larger as {}), measured after escaping and without a broken character at the end. An answer that
# cannot be sent is logged and given up (the waiting script then ends with no_answer).
ha_answer() {
  a=$(mktemp "$HA_DIR/answer.XXXXXX")
  if [ -n "${7:-}" ] && [ -s "$7" ]; then head -c 200000 "$7" > "$a.r"; else : > "$a.r"; fi
  more=false
  [ -n "${7:-}" ] && [ -s "$7" ] && [ "$(wc -c < "$7")" -gt 200000 ] && more=true
  jq -n --arg id "$1" --arg s "$2" --arg c "$3" --arg d "$4" --arg f "$5" --arg app "$(ha_slug)" \
    --argjson more "$more" --rawfile r "$a.r" '
    def size: tojson | utf8bytelength;
    def fit: if size <= 30000 then . else .result |= .[0:(length * 9 / 10 | floor)] | .truncated = true | fit end;
    {id: $id, app: (if $app == "" then null else $app end), folder: $f[0:255], status: $s,
     exit_code: ($c | tonumber? // null), duration_s: ($d | tonumber? // 0),
     result: ($r | sub("\ufffd+$"; "")), truncated: $more} | fit' > "$a"
  ha_send nestbox_run_done "$a" || echo "[nestbox] ha run $1: the answer could not be sent to Home Assistant"
  echo "[nestbox] ha run $1 folder=$5 user=$6 status=$2 exit=$3 ${4}s"
  rm -f "$a" "$a.r"
}

# ha_action_answer ID ACTION STATUS FOLDER USER MESSAGE: the event nestbox_action_done, and one log line.
ha_action_answer() {
  a=$(mktemp "$HA_DIR/answer.XXXXXX")
  jq -n --arg id "$1" --arg n "$2" --arg s "$3" --arg m "$6" --arg app "$(ha_slug)" '
    {id: $id, app: (if $app == "" then null else $app end), action: $n[0:255], status: $s, message: $m[0:1000]}' > "$a"
  ha_send nestbox_action_done "$a" || echo "[nestbox] ha action $1: the answer could not be sent to Home Assistant"
  echo "[nestbox] ha action $1 $2 folder=$4 user=$5 status=$3: $(printf '%s' "$6" | head -c 300 | tr '\n' ' ')"
  rm -f "$a"
}

# ha_run_alive FILE: whether the journal entry's process is a run of this container that still goes. A PID from
# before a restart of the container may now belong to another program, so the program's name is checked too.
ha_run_alive() {
  pid=$(jq -r '.pid // empty' "$1" 2>/dev/null)
  [ -n "$pid" ] && grep -q 'ha-run.sh' "/proc/$pid/cmdline" 2>/dev/null
}

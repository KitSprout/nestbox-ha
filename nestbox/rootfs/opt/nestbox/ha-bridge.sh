#!/bin/bash
# The app's link to Home Assistant (s6 longrun ha-bridge), by the options ha_entities and ha_runs:
# - entities: every 30 s Nestbox's status and newest usage reading become sensor.nestbox_* states, posted through
#   Home Assistant's REST state API when they change, all again every 60 s and after each reconnect; states that are no
#   longer current are deleted.
# - runs: one WebSocket (websocat) subscribes to the event nestbox_run; each request goes to ha-run.sh, which answers
#   with the event nestbox_run_done. The WebSocket also tells when Home Assistant restarted (it closes).
. /opt/nestbox/ha-lib.sh
ents=$(nb_option ha_entities true)
runs=$(nb_option ha_runs true)
forever() { exec sleep 2147483647; }

if [ -z "$HA_SOCK" ]; then
  echo "[nestbox] ha-bridge: the Supervisor gave no socket: no Home Assistant entities or runs"
  forever
fi
until ha_api GET / >/dev/null 2>&1; do sleep 10; done

# Runs left from before: a run still going (the bridge restarted) is stopped and answers itself; one whose process is
# gone is answered here.
for f in "$HA_RUNS"/*.json; do
  [ -e "$f" ] || continue
  if ha_run_alive "$f" && kill -TERM "$pid" 2>/dev/null; then continue; fi
  jq -r '[.id, .folder, .user] | @tsv' "$f" 2>/dev/null | { IFS=$(printf '\t') read -r i fo u; ha_answer "$i" interrupted "" 0 "$fo" "$u"; }
  rm -f "$f"
done

# want.json: the states that should exist now. sweep: delete sensor.nestbox_* states not in it.
sweep() {
  ha_api GET /states 2>/dev/null | jq -r --slurpfile w "$HA_DIR/want.json" \
    '($w[0] | map(.entity_id)) as $keep | .[].entity_id | select(startswith("sensor.nestbox_")) | select(IN($keep[]) | not)' \
  | while read -r e; do
      ha_api DELETE "/states/$e" >/dev/null 2>&1 && rm -f "$HA_DIR/state/$e.json"
    done
}

[ "$ents" = true ] || echo "[nestbox] ha-bridge: ha_entities is off: no entities"
[ "$runs" = true ] || echo "[nestbox] ha-bridge: ha_runs is off: requests are answered disabled"

# The WebSocket: authenticate (the Supervisor's socket needs no token), subscribe, hand each request on; reconnect
# after a close with a growing wait. auth_ok marks a (re)connect, after which every state is posted again.
listen() {
  wait_s=1
  while :; do
    rm -f "$HA_DIR/connected"
    {
      printf '%s\n' '{"type":"auth","access_token":"none"}' \
        '{"id":1,"type":"subscribe_events","event_type":"nestbox_run"}'
      sh -c 'echo $$ > /run/nestbox/ha/ws-hold.pid; exec sleep 2147483647'
    } | websocat -t -E --ping-interval 30 --ping-timeout 90 --ws-c-uri=ws://supervisor/core/websocket - \
          "ws-c:unix:$HA_SOCK" 2>/dev/null \
      | { while IFS= read -r line; do
            case $line in
              *'"type":"auth_ok"'*) touch "$HA_DIR/connected" "$HA_DIR/resync" ;;
              *'"type":"auth_invalid"'*) echo "[nestbox] ha-bridge: Home Assistant refused the WebSocket's login" ;;
              *'"type":"event"'*)
                # A burst of requests: at most 8 handled at once; the others are answered busy here.
                if [ "$(jobs -rp | wc -l)" -lt 8 ]; then
                  printf '%s\n' "$line" | /opt/nestbox/ha-run.sh &
                else
                  i=$(printf '%s' "$line" | jq -r '.event.data.id | strings' 2>/dev/null | head -c 4096)
                  f=$(printf '%s' "$line" | jq -r '.event.data.folder | strings' 2>/dev/null | head -c 4096)
                  ha_answer "$i" busy "" 0 "$f" "$(printf '%s' "$line" | jq -r '.event.context.user_id // empty' 2>/dev/null)"
                fi ;;
            esac
          done
          kill "$(cat "$HA_DIR/ws-hold.pid" 2>/dev/null)" 2>/dev/null; rm -f "$HA_DIR/ws-hold.pid"; }
    if [ -e "$HA_DIR/connected" ]; then
      echo "[nestbox] ha-bridge: Home Assistant's WebSocket closed; connecting again"; wait_s=1
    else
      [ $wait_s -lt 60 ] && wait_s=$((wait_s * 2))
    fi
    sleep "$wait_s"
  done
}
listen &
lpid=$!

# A stop: runs in progress answer interrupted, then the service's finish posts the states unavailable.
on_stop() {
  kill "$lpid" "$(cat "$HA_DIR/ws-hold.pid" 2>/dev/null)" 2>/dev/null
  rm -f "$HA_DIR/ws-hold.pid"
  for f in "$HA_RUNS"/*.json; do
    [ -e "$f" ] && ha_run_alive "$f" && kill -TERM "$pid" 2>/dev/null
  done
  wait
  exit 0
}
trap on_stop TERM INT

last_full=0
while :; do
  st=null; us=null; installed=false
  if [ "$ents" = true ] && nb_installed; then
    installed=true
    s=$(nb status --json 2>/dev/null) && printf '%s' "$s" | jq -e 'type == "object"' >/dev/null 2>&1 && st=$s
    u=$(nb usage history --json --limit 1 2>/dev/null) && printf '%s' "$u" | jq -e 'type == "object"' >/dev/null 2>&1 && us=$u
  fi
  running=$(grep -l '"state":"running"' "$HA_RUNS"/*.json 2>/dev/null | wc -l)
  queued=$(grep -l '"state":"queued"' "$HA_RUNS"/*.json 2>/dev/null | wc -l)
  if [ "$st" != null ] && [ "$(printf '%s' "$st" | jq '.schema')" != 1 ] && [ -z "${schema_logged:-}" ]; then
    echo "[nestbox] ha-bridge: nestbox status gives a form this app does not know (schema $(printf '%s' "$st" | jq '.schema'))"
    schema_logged=1
  fi
  ctx=$(jq -n -c --argjson i "$installed" --arg e "$ents" --arg r "$runs" --argjson n "$running" --argjson q "$queued" \
    '{installed: $i, entities: ($e == "true"), runs: ($r == "true"), running: $n, queued: $q}')
  jq -n -c --argjson st "$st" --argjson us "$us" --argjson ctx "$ctx" -f /opt/nestbox/ha-entities.jq \
    > "$HA_DIR/want.new" 2>/dev/null && mv "$HA_DIR/want.new" "$HA_DIR/want.json"

  now=$(date +%s); full=
  if [ -e "$HA_DIR/resync" ]; then rm -f "$HA_DIR/resync"; full=1; [ "$st" != null ] || [ "$ents" != true ] || [ "$installed" = false ] && sweep; fi
  [ $((now - last_full)) -ge 60 ] && full=1
  [ -n "$full" ] && last_full=$now
  # States that went (a folder removed, a usage kind gone): only judged while Nestbox answered.
  if [ "$st" != null ] || [ "$installed" = false ]; then
    jq -r '.[].entity_id' "$HA_DIR/want.json" > "$HA_DIR/posted.want"
    grep -vxF -f "$HA_DIR/posted.want" "$HA_DIR/posted" 2>/dev/null | while read -r e; do
      [ -n "$e" ] && ha_api DELETE "/states/$e" >/dev/null 2>&1; rm -f "$HA_DIR/state/$e.json"
    done
  fi
  jq -c '.[]' "$HA_DIR/want.json" | while IFS= read -r item; do
    e=$(printf '%s' "$item" | jq -r '.entity_id')
    printf '%s' "$item" | jq -c '{state, attributes}' > "$HA_DIR/state/$e.new"
    if [ -n "$full" ] || ! cmp -s "$HA_DIR/state/$e.new" "$HA_DIR/state/$e.json"; then
      if ha_api POST "/states/$e" "$HA_DIR/state/$e.new" >/dev/null 2>&1; then
        mv "$HA_DIR/state/$e.new" "$HA_DIR/state/$e.json"
        # At once in the list the service's finish reads, in case the bridge stops before this round ends.
        grep -qxF "$e" "$HA_DIR/posted" 2>/dev/null || echo "$e" >> "$HA_DIR/posted"
      fi
    fi
    rm -f "$HA_DIR/state/$e.new"
  done
  { jq -r '.[].entity_id' "$HA_DIR/want.json"; [ "$st" = null ] && [ "$installed" = true ] && cat "$HA_DIR/posted" 2>/dev/null; } \
    | sort -u > "$HA_DIR/posted.new" && mv "$HA_DIR/posted.new" "$HA_DIR/posted"
  # 30 s, cut short by a reconnect.
  for _ in 1 2 3 4 5 6; do
    sleep 5 & wait $!
    [ -e "$HA_DIR/resync" ] && break
  done
done

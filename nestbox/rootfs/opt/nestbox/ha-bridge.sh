#!/bin/bash
# The app's link to Home Assistant (s6 longrun ha-bridge), by the options ha_entities and ha_runs:
# - the data: every 30 s Nestbox's answers go to an integration in Home Assistant (ha-payload.jq, ha-link.sh). What
#   comes back says who writes the entities; until then nobody does.
# - entities: while no integration has them and ha_entities is on, Nestbox's status and newest usage reading become
#   sensor.nestbox_* states, posted through Home Assistant's REST state API when they change, all again every 60 s and
#   after each reconnect; states that are no longer current are deleted.
# - an integration that is installed but not set up: Home Assistant is asked to offer its setup (ha_announce).
# - requests: one WebSocket (websocat) subscribes to the events nestbox_run and nestbox_action; each request for this app
#   goes to ha-run.sh or ha-action.sh, which answers with the event nestbox_run_done or nestbox_action_done. The
#   WebSocket also tells when Home Assistant restarted (it closes). The event nestbox_poke has the data given at once.
# - further accounts (only the first app; copies.sh): the integration's answer to the data may hold requests
#   (add_account), done here and told in the next data; every hour, and at the start, the files of the accounts' apps are
#   renewed, and the data list them. Requests come only in that answer, which only the integration gives: an event
#   cannot make an account.
. /opt/nestbox/ha-lib.sh
. /opt/nestbox/ha-link.sh
interval=${HA_INTERVAL:-30}      # seconds from one round to the next; only tools/test-ha-bridge.sh sets another
ents=$(nb_option ha_entities true)
runs=$(nb_option ha_runs true)
forever() { exec sleep 2147483647; }

if [ -z "$HA_SOCK" ]; then
  echo "[nestbox] ha-bridge: the Supervisor gave no socket: no Home Assistant entities or runs"
  forever
fi
/opt/nestbox/ha-integration.sh renew
# Who writes the entities (ha_mode), for the service's finish: not known yet.
mode=hold
echo "$mode" > "$HA_DIR/mode"
until ha_api GET / >/dev/null 2>&1; do sleep 10; done

# Runs left from before: a run still going (the bridge restarted) is stopped and answers itself; one whose process is
# gone is answered here.
for f in "$HA_RUNS"/*.json; do
  [ -e "$f" ] || continue
  if ha_run_alive "$f" && kill -TERM "$pid" 2>/dev/null; then continue; fi
  jq -r '[.id, .folder, .user] | @tsv' "$f" 2>/dev/null | { IFS=$(printf '\t') read -r i fo u; ha_answer "$i" interrupted "" 0 "$fo" "$u"; }
  rm -f "$f"
done

# want.json: the states the app should have written now. sweep: delete this app's sensor.nestbox_* states not in it.
# Only ids of this app's forms (ha-entities.jq): those of the apps of other accounts, sensor.nestbox_<account>_*, are
# theirs; no account may have a name that starts one of these forms (copies.sh).
id_start=sensor.nestbox_${NB_ACCOUNT:+${NB_ACCOUNT}_}
own_ids="^$(printf '%s' "$id_start" | sed 's/[.]/\\./g')(status|login|events_open|sessions_waiting|run|folder_[a-z0-9_]+|usage_[a-z0-9_]+)\$"
sweep() {
  ha_api GET /states 2>/dev/null | jq -r --slurpfile w "$HA_DIR/want.json" --arg own "$own_ids" \
    '($w[0] | map(.entity_id)) as $keep | .[].entity_id | select(test($own)) | select(IN($keep[]) | not)' \
  | while read -r e; do
      ha_api DELETE "/states/$e" >/dev/null 2>&1 && rm -f "$HA_DIR/state/$e.json"
    done
}

[ "$ents" = true ] || echo "[nestbox] ha-bridge: ha_entities is off: the app writes no entities"
[ "$runs" = true ] || echo "[nestbox] ha-bridge: ha_runs is off: requests are answered disabled"

# The WebSocket: authenticate (the Supervisor's socket needs no token), subscribe, hand each request on; reconnect
# after a close with a growing wait. auth_ok marks a (re)connect, after which every state is posted again. websocat
# splits a message larger than its buffer (-B, 64 KiB unless told), and a part of a request is none: 1 MiB holds a long
# prompt.
listen() {
  # part PATH: a text in the event's line.
  part() { printf '%s' "$line" | jq -r "$1 | strings" 2>/dev/null | head -c 4096; }
  wait_s=1
  while :; do
    rm -f "$HA_DIR/connected"
    {
      printf '%s\n' '{"type":"auth","access_token":"none"}' \
        '{"id":1,"type":"subscribe_events","event_type":"nestbox_run"}' \
        '{"id":2,"type":"subscribe_events","event_type":"nestbox_action"}' \
        '{"id":3,"type":"subscribe_events","event_type":"nestbox_poke"}'
      sh -c 'echo $$ > /run/nestbox/ha/ws-hold.pid; exec sleep 2147483647'
    } 2>/dev/null | websocat -t -E -B 1048576 --ping-interval 30 --ping-timeout 90 --ws-c-uri=ws://supervisor/core/websocket - \
          "ws-c:unix:$HA_SOCK" 2>/dev/null \
      | { while IFS= read -r line; do
            case $line in
              *'"type":"auth_ok"'*) touch "$HA_DIR/connected" "$HA_DIR/resync" ;;
              *'"type":"auth_invalid"'*) echo "[nestbox] ha-bridge: Home Assistant refused the WebSocket's login" ;;
              *'"type":"event"'*)
                # What another app is asked is left to it: no answer and no log line from here.
                printf '%s' "$line" | ha_ours || continue
                what=run
                case $(part .event.event_type) in
                  nestbox_action) what=action ;;
                  nestbox_poke) touch "$HA_DIR/poke"; continue ;;
                esac
                # A burst of requests: at most 8 handled at once; the others are answered here that it is too much.
                if [ "$(jobs -rp | wc -l)" -lt 8 ]; then
                  printf '%s\n' "$line" | "/opt/nestbox/ha-$what.sh" &
                elif [ "$what" = run ]; then
                  ha_answer "$(part .event.data.id)" busy "" 0 "$(part .event.data.folder)" "$(part .event.context.user_id)"
                else
                  ha_action_answer "$(part .event.data.id)" "$(part .event.data.action)" error \
                    "$(part .event.data.folder)" "$(part .event.context.user_id)" "Too many requests at once."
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

# A stop: runs in progress answer interrupted, then the service's finish has the entities marked unavailable.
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

# query NAME ARGS...: the answer of one nestbox query, an object, in answer/NAME.json; else fails and leaves that file.
mkdir -p "$HA_DIR/answer"
query() {
  out=$HA_DIR/answer/$1.json; shift
  if nb_ask 30 "$@" > "$out.new"; then
    mv "$out.new" "$out"
  else
    rm -f "$out.new"; return 1
  fi
}

# collect: Nestbox's answers, whatever ha_entities says; null for one that failed. When the status fails Nestbox does
# not answer (st is null), and the others are not asked: each could take its whole time limit. Then entities.json, the
# states made from them, and want.json, those of them the app may write: none with ha_entities off.
mapping=$(cat /opt/nestbox/ha-entities.jq)
[ -s "$HA_DIR/entities.json" ] || echo '[]' > "$HA_DIR/entities.json"
collect() {
  st=null; installed=false
  for n in status sessions backup usage settings; do echo null > "$HA_DIR/answer/$n.json"; done
  if nb_installed; then
    installed=true
    if query status status; then
      st=ok
      query usage usage history --limit 1
      # Only for an integration; after one that fails the next are not asked, for the same reason.
      query sessions sessions --limit 0 && query backup backup && query settings settings
    fi
  fi
  running=$(grep -l '"state":"running"' "$HA_RUNS"/*.json 2>/dev/null | wc -l)
  queued=$(grep -l '"state":"queued"' "$HA_RUNS"/*.json 2>/dev/null | wc -l)
  schema=$(jq '.schema?' "$HA_DIR/answer/status.json")
  if [ "$st" != null ] && [ "$schema" != 1 ] && [ -z "${schema_logged:-}" ]; then
    echo "[nestbox] ha-bridge: nestbox status gives a form this app does not know (schema $schema)"
    schema_logged=1
  fi
  ctx=$(jq -n -c --argjson i "$installed" --arg r "$runs" --argjson n "$running" --argjson q "$queued" \
    --arg acc "$NB_ACCOUNT" '{installed: $i, runs: ($r == "true"), running: $n, queued: $q, account: $acc}')
  # From files: an argument ends at 128 KB.
  if jq -n -c --slurpfile a "$HA_DIR/answer/status.json" --slurpfile b "$HA_DIR/answer/usage.json" \
      --argjson ctx "$ctx" "\$a[0] as \$st | \$b[0] as \$us | $mapping" > "$HA_DIR/entities.new" 2>/dev/null; then
    mv "$HA_DIR/entities.new" "$HA_DIR/entities.json"
    if [ "$ents" = true ]; then cp "$HA_DIR/entities.json" "$HA_DIR/want.new"; else echo '[]' > "$HA_DIR/want.new"; fi
    mv "$HA_DIR/want.new" "$HA_DIR/want.json"
  fi
}

# accounts: the accounts' apps (copies.sh), renewed at the start and every hour, kept in copies.json for the data; and
# the integration's requests in the answer to the data, each done once, its result in done.json until it is no longer
# asked for. Only the first app has accounts; in another, copies.sh says so.
last_renew=0
first_app() { if [ -z "$NB_ACCOUNT" ] && [ -w /addons ] && [ -d /opt/nestbox/app-source ]; then echo true; else echo false; fi; }
[ -s "$HA_DIR/copies.json" ] || echo '[]' > "$HA_DIR/copies.json"
[ -s "$HA_DIR/done.json" ] || echo '{}' > "$HA_DIR/done.json"
accounts() {
  now=$(date +%s)
  if [ $((now - last_renew)) -ge 3600 ]; then
    last_renew=$now
    /opt/nestbox/copies.sh renew 2>&1 | while read -r l; do
      case $l in "[nestbox]"*) echo "$l" ;; *) echo "[nestbox] ha-bridge: new files for the account's app ${l% *}, $(printf '%s' "$l" | cut -d' ' -f2)" ;; esac
    done
    /opt/nestbox/copies.sh list > "$HA_DIR/copies.new" 2>/dev/null && mv "$HA_DIR/copies.new" "$HA_DIR/copies.json"
  fi
}
requests() {
  asked=$(jq -c '[.requests[]? | select((.id | type) == "string" and (.op | type) == "string")]' "$HA_DIR/push.body" 2>/dev/null)
  [ -n "$asked" ] || asked='[]'
  # Results of requests no longer asked for go.
  jq --argjson a "$asked" 'with_entries(select(.key | IN($a[].id)))' "$HA_DIR/done.json" > "$HA_DIR/done.new" \
    && mv "$HA_DIR/done.new" "$HA_DIR/done.json"
  printf '%s' "$asked" | jq -c '.[]' | while IFS= read -r r; do
    id=$(printf '%s' "$r" | jq -r '.id[0:64]')
    jq -e --arg i "$id" 'has($i)' "$HA_DIR/done.json" >/dev/null && continue
    op=$(printf '%s' "$r" | jq -r '.op')
    case $op in
      add_account)
        name=$(printf '%s' "$r" | jq -r '.account // "" | tostring | .[0:64]')
        if out=$(/opt/nestbox/copies.sh place "$name" 2>&1); then
          status=ok slug=$out msg="The files of account $name are in place."
          /opt/nestbox/copies.sh list > "$HA_DIR/copies.new" 2>/dev/null && mv "$HA_DIR/copies.new" "$HA_DIR/copies.json"
        else
          status=error slug= msg=$out
        fi ;;
      *) status=error slug= msg="There is no request \"$op\"." ;;
    esac
    echo "[nestbox] ha-bridge: request $op $id: $status: $(printf '%s' "$msg" | head -c 300 | tr '\n' ' ')"
    jq --arg i "$id" --arg s "$status" --arg m "$msg" --arg slug "$slug" \
      '.[$i] = {id: $i, status: $s, message: $m[0:1000], slug: (if $slug == "" then null else $slug end)}' \
      "$HA_DIR/done.json" > "$HA_DIR/done.new" && mv "$HA_DIR/done.new" "$HA_DIR/done.json"
    # The result goes with the next data at once.
    touch "$HA_DIR/poke"
  done
}

# hand_over: gives the data to an integration and sets mode from the answer (ha_mode). code is the answer's, or what
# stands in for one, and again whether the answer before was 404 too.
code=; said=
hand_over() {
  a=$HA_DIR/answer
  again=0; [ "$code" = 404 ] && again=1
  if [ ! -s "$NB_SELF" ] && ! nb_self "$HA_SOCK"; then
    # Without the app's slug an integration could not tell whose data they are. Not installed, none can answer.
    if [ -e "$HA_MANIFEST" ]; then code=; mode=hold; else code=404; mode=own; fi
    echo "$mode" > "$HA_DIR/mode"
    return
  fi
  # The version of the integration's files when they came from the app: the integration that runs is older until a restart.
  placed=null; [ ! -e "$HA_MARK" ] || placed=$(jq -c '.version? // null' "$HA_MANIFEST" 2>/dev/null | grep . || echo null)
  ctx=$(jq -n -c --slurpfile self "$NB_SELF" --argjson v "$interval" --argjson i "$installed" --arg r "$runs" \
    --argjson n "$running" --argjson q "$queued" --argjson ac "$(ha_actions "$a/settings.json")" \
    --argjson placed "$placed" --arg acc "$NB_ACCOUNT" --slurpfile copies "$HA_DIR/copies.json" \
    --slurpfile done "$HA_DIR/done.json" --argjson first "$(first_app)" \
    '$self[0] + {account: $acc, placed: $placed, interval: $v,
      accounts: {can_add: $first, copies: $copies[0]}, requests_done: ($done[0] | [.[]]), installed: $i, stopping: false,
      runs: {enabled: ($r == "true"), running: $n, queued: $q}, actions: $ac}')
  jq -n -c --slurpfile st "$a/status.json" --slurpfile se "$a/sessions.json" \
    --slurpfile ba "$a/backup.json" --slurpfile us "$a/usage.json" --slurpfile want "$HA_DIR/entities.json" \
    --argjson ctx "$ctx" -f /opt/nestbox/ha-payload.jq > "$HA_DIR/payload.new" \
    && mv "$HA_DIR/payload.new" "$HA_DIR/payload.json"
  code=$(ha_push "$HA_DIR/payload.json")
  core=
  [ "$code" = 404 ] && [ "$again" = 1 ] && core=$(ha_api GET /config 2>/dev/null | jq -r '.state // empty' 2>/dev/null)
  mode=$(ha_mode "$code" "$core" "$again")
  echo "$mode" > "$HA_DIR/mode"
  # The integration is there: the states are its own from here on, and the service's finish must leave them alone. After
  # another error the list stays, so that finish still marks what the app wrote.
  case $code in 200|409|426|503) rm -f "$HA_NOT_LOADED" "$HA_DIR/posted" "$HA_DIR/state"/*.json ;; esac
  case $code in
    200) if jq -e '.too_old == true' "$HA_DIR/push.body" >/dev/null 2>&1; then
           say "an integration in Home Assistant has the entities, but is older than this app needs: update it"
         else
           say "an integration in Home Assistant takes Nestbox's state and has the entities"
         fi ;;
    404) [ "$mode" != own ] || [ -z "$said" ] || say "no integration takes Nestbox's state any more" ;;
    409) say "the integration in Home Assistant belongs to another Nestbox app: this one writes no entities (409)" ;;
    426) say "the integration in Home Assistant does not know this app's form of the data: update it (426)" ;;
    4??) say "Home Assistant refused Nestbox's state ($code): $(head -c 300 "$HA_DIR/push.body" | tr '\n' ' ')" ;;
  esac
}
# say TEXT: one log line for each answer that stays.
say() { [ "$said" = "$code" ] || echo "[nestbox] ha-bridge: $1"; said=$code; }

# write_states: the entities, while the app has them (mode own). renew asks for every state to be posted, not only what
# changed, and for a sweep, which waits until it is known what should exist.
last_full=0; full_due=; sweep_due=
renew() { full_due=1; sweep_due=1; }
write_states() {
  [ -s "$HA_DIR/want.json" ] || return
  # What should exist is only known while Nestbox answers, or when there is nothing to ask.
  judged=; { [ "$st" != null ] || [ "$ents" != true ] || [ "$installed" = false ]; } && judged=1
  now=$(date +%s); full=$full_due; full_due=
  [ -n "$sweep_due" ] && [ -n "$judged" ] && { sweep_due=; sweep; }
  [ $((now - last_full)) -ge 60 ] && full=1
  [ -n "$full" ] && last_full=$now
  # States that went: a folder removed, a usage kind gone.
  if [ -n "$judged" ]; then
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
  { jq -r '.[].entity_id' "$HA_DIR/want.json"; [ -z "$judged" ] && cat "$HA_DIR/posted" 2>/dev/null; } \
    | sort -u > "$HA_DIR/posted.new" && mv "$HA_DIR/posted.new" "$HA_DIR/posted"
}

# pause SECONDS: until the next round, cut short by a reconnect (looked for every 5 s).
pause() {
  left=$1
  while [ "$left" -gt 0 ]; do
    step=$((left < 5 ? left : 5)); left=$((left - step))
    sleep "$step" & wait $!
    [ -e "$HA_DIR/resync" ] && break
    [ -e "$HA_DIR/poke" ] && { rm -f "$HA_DIR/poke"; break; }
  done
}

while :; do
  collect
  # The mark goes in every mode, or each pause would be cut short.
  if [ -e "$HA_DIR/resync" ]; then rm -f "$HA_DIR/resync"; renew; fi
  before=$mode
  accounts
  hand_over
  [ "$code" = 200 ] && requests
  if [ "$mode" = own ]; then
    [ "$before" = own ] || renew
    write_states
  fi
  # A 404 counts once it is decided on (own): while Home Assistant starts, the integration may be about to load.
  if [ "$mode" = hold ]; then ha_announce ''; else ha_announce "$code"; fi
  # A first 404 is asked again soon, so that without an integration the entities do not wait.
  if [ "$mode" = hold ] && [ "$code" = 404 ] && [ "$again" = 0 ]; then pause 5; else pause "$interval"; fi
done

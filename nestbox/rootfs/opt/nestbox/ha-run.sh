#!/bin/bash
# One request of the Home Assistant event nestbox_run (ha-bridge.sh hands its WebSocket line on stdin): check it,
# queue it in the journal, run `nestbox claude -p` in the folder with the prompt on stdin (and --model when the request
# names one), answer nestbox_run_done. The bridge hands on only requests that are for this app.
# Limits: one run per folder, 2 at once, 3 waiting; the timeout counts from acceptance, queue time included.
. /opt/nestbox/ha-lib.sh
ev=$(cat)
field() { printf '%s' "$ev" | jq -r "$1 // empty" 2>/dev/null | head -c 4096; }
id=$(field '.event.data.id | strings'); folder=$(field '.event.data.folder | strings')
user=$(field '.event.context.user_id'); limit=$(field '.event.data.timeout')
start=$(date +%s)
no() { ha_answer "$id" "$1" "" 0 "$folder" "$user" "${2:-}"; exit 0; }
msg() { m=$(mktemp "$HA_DIR/msg.XXXXXX"); printf '%s\n' "$1" > "$m"; ha_answer "$id" error "" 0 "$folder" "$user" "$m"; rm -f "$m"; exit 0; }

[ "$(nb_option ha_runs true)" = true ] || no disabled
[ -n "$id" ] || msg "The request has no id: use the script from the app's documentation."
[ -n "$(field '.event.data.prompt | strings | select(length > 0)')" ] || msg "The request has no prompt."
case ${limit:-900} in *[!0-9]*) msg "timeout must be a whole number of seconds." ;; esac
limit=$((10#${limit:-900}))
[ "$limit" -ge 1 ] && [ "$limit" -le 3600 ] || msg "timeout must be between 1 and 3600 seconds."
# An empty name is none, as a script's template gives it.
model=$(field '.event.data.model | strings')
printf '%s' "$ev" | jq -e '.event.data.model // "" | . == "" or (type == "string"
    and test("\\A[A-Za-z0-9][A-Za-z0-9._\\[\\]-]*\\z"))' >/dev/null 2>&1 \
  || msg "The model name may hold letters, digits, dots, hyphens, underscores and brackets only."
nb_installed || no not_ready
folders=$(nb folders --json 2>/dev/null) || no not_ready
path=$(printf '%s' "$folders" | jq -r --arg f "$folder" '.folders[] | select(.short == $f) | .path' | head -n 1)
[ -n "$path" ] && [ -d "$path" ] || msg "Nestbox does not list a folder named \"$folder\"."

# Accept: queue it under the lock, or answer busy.
seq=$(date +%s%N 2>/dev/null || date +%s)$$
j=$HA_RUNS/$seq.json
exec 9>"$HA_DIR/runs.lock"
flock 9
# An entry whose process is gone (killed without its trap) holds no place.
for f in "$HA_RUNS"/*.json; do [ -e "$f" ] && ! ha_run_alive "$f" && rm -f "$f"; done
if [ "$(grep -l '"state":"queued"' "$HA_RUNS"/*.json 2>/dev/null | wc -l)" -ge 3 ]; then flock -u 9; no busy; fi
jq -n -c --arg id "$id" --arg f "$folder" --arg u "$user" --argjson pid $$ \
  '{id: $id, folder: $f, user: $u, pid: $pid, state: "queued"}' > "$j"
flock -u 9
printf '%s' "$ev" | jq -j '.event.data.prompt' > "$HA_DIR/$seq.prompt"
deadline=$((start + limit))

cpid=
stop() {
  [ -n "$cpid" ] && kill -TERM -- "-$cpid" 2>/dev/null
  ha_answer "$id" interrupted "" $(( $(date +%s) - start )) "$folder" "$user"
  rm -f "$j" "$HA_DIR/$seq".*; exit 0
}
trap stop TERM INT

# Wait for a turn: the oldest queued request whose folder has no run, while fewer than 2 run.
while :; do
  flock 9
  for f in "$HA_RUNS"/*.json; do [ -e "$f" ] && [ "$f" != "$j" ] && ! ha_run_alive "$f" && rm -f "$f"; done
  pick=$(for f in "$HA_RUNS"/*.json; do [ -e "$f" ] && printf '%s\t%s\n' "$f" "$(cat "$f")"; done | jq -R -r -s '
    [split("\n")[] | select(length > 0) | split("\t") | {file: .[0], j: (.[1] | fromjson? // {})}] as $all
    | ($all | map(select(.j.state == "running"))) as $run
    | if ($run | length) >= 2 then "" else
        [$all[] | select(.j.state == "queued") | select(.j.folder as $f | $run | all(.j.folder != $f))][0].file // ""
      end')
  if [ "$pick" = "$j" ]; then
    jq -c '.state = "running"' "$j" > "$j.new" && mv "$j.new" "$j"
    flock -u 9; break
  fi
  flock -u 9
  if [ "$(date +%s)" -ge "$deadline" ]; then
    ha_answer "$id" timeout "" $(( $(date +%s) - start )) "$folder" "$user"; rm -f "$j" "$HA_DIR/$seq".*; exit 0
  fi
  sleep 2 & wait $!
done

# Run, in a process group of its own so that a stop ends Claude Code too.
left=$((deadline - $(date +%s))); [ $left -ge 1 ] || left=1
( cd "$path" && exec setsid timeout -k 10 "$left" nestbox claude -p ${model:+--model "$model"} ) \
  < "$HA_DIR/$seq.prompt" > "$HA_DIR/$seq.out" 2> "$HA_DIR/$seq.err" &
cpid=$!
wait $cpid; rc=$?
cpid=
took=$(( $(date +%s) - start ))
if [ $rc -eq 0 ]; then status=ok
elif [ "$(date +%s)" -ge "$deadline" ]; then status=timeout
else status=error
fi
out=$HA_DIR/$seq.out
[ -s "$out" ] || out=$HA_DIR/$seq.err
ha_answer "$id" "$status" "$rc" "$took" "$folder" "$user" "$out"
rm -f "$j" "$HA_DIR/$seq".*

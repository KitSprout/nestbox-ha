# Nestbox's answers -> Home Assistant states (ha-bridge.sh): a list of {entity_id, state, attributes}.
# Inputs (jq --argjson): $st `nestbox status --json` or null, $us `nestbox usage history --json --limit 1` or null,
# $ctx {installed, runs, running, queued, account}: account is the name of an app the first one made, or "" (env.sh),
# and comes into every entity id and friendly name. No attribute changes on every poll: an unchanged state and
# attributes add no history row. Home Assistant keeps a state up to 255 characters and attributes up to 16 KB.
# A usage entity also names the limit it shows (kind, scope), for ha-payload.jq.

# A name as part of an entity id: lowercase a-z, 0-9 and _, no _ at either end.
def slug: ascii_downcase | gsub("[^a-z0-9]+"; "_") | gsub("^_+|_+$"; "") | if . == "" then "x" end;
# Texts kept while their JSON fits in n bytes.
def fit($n): reduce .[] as $b ({out: [], size: 2};
  ($b | tojson | utf8bytelength + 1) as $l | if .size + $l <= $n then .out += [$b] | .size += $l else . end) | .out;
($ctx.account // "") as $account
| (if $account == "" then "" else $account + "_" end) as $prefix
# The name of the app's entities: "Nestbox", "Nestbox (user)"; of a trial copy "Nestbox (dev)", "Nestbox (dev, user)".
| "Nestbox" as $base
| (if $account == "" then $base elif ($base | endswith(")")) then "\($base[:-1]), \($account))"
   else "\($base) (\($account))" end) as $nestbox
| def ent($id; $state; $attrs): {entity_id: ("sensor.nestbox_" + $prefix + $id), state: ($state | tostring),
    attributes: ($attrs | if .friendly_name then .friendly_name |= sub("^Nestbox"; $nestbox) else . end)};

def status_entity:
  if ($ctx.installed | not) then ent("status"; "not_set_up"; {reason: "Nestbox is not set up: open its panel"})
  elif $st == null then ent("status"; "not_running"; {reason: "nestbox status gave no answer"})
  else ent("status"; $st.host.summary;
    {reason: ($st.host.claude_code.reason // ""), nestbox_version: $st.host.nestbox_version,
     claude_code_version: $st.host.claude_code.version, schema_supported: ($st.schema == 1)})
  end
  | .attributes += {friendly_name: "\($nestbox) status", icon: "mdi:feather"};

def folder_entities:
  # Two folders whose short names give the same slug: the later ones get _2, _3, ..., skipping any id already taken
  # (folders foo, foo and foo 2 become foo, foo_2 and foo_2_2).
  reduce ($st.folders // [])[] as $f ({used: {}, out: []};
    ($f.short | slug) as $s
    | (if .used[$s] then [range(2; 1000) | "\($s)_\(.)"] as $c | first($c[] as $x | select(.used[$x] | not) | $x)
       else $s end) as $id
    | .used[$id] = true
    | .out += [ent("folder_" + $id; $f.state;
        {friendly_name: "Nestbox folder \($f.short)", folder: $f.short, reason: ($f.reason // ""),
         sessions: ($f.sessions // [] | length), device_class: "enum",
         options: ["online", "starting", "down", "disabled", "missing", "needs_action", "unknown"],
         icon: "mdi:folder-outline"})])
  | .out;

def usage_entities:
  ($us.records // [])[0] as $r
  | if $r == null then [] else
      $r.quotas // [] | map(
        ent("usage_" + (.kind | slug) + (if .scope then "_" + (.scope | slug) else "" end);
          (if $r.state == "ok" and .percent != null then .percent else "unknown" end);
          {friendly_name: ("Nestbox usage " + .kind + (if .scope then " " + .scope else "" end)),
           unit_of_measurement: "%", state_class: "measurement", resets_at: .resets_at, severity: .severity,
           icon: "mdi:gauge"})
        + {kind, scope})
    end;

def other_entities:
  ($st.events // [] | map(select(.needs_user))) as $open
  | [ent("login"; ($st.host.logins // [] | .[0].state // "unknown");
        {friendly_name: "Nestbox login", icon: "mdi:account-key"}),
     ent("events_open"; ($open | length);
        {friendly_name: "Nestbox events that need you", icon: "mdi:bell-outline",
         briefs: ($open | map(.folder as $f | (if $f == "" then "" else $f + ": " end) + .brief) | fit(12000))}),
     ent("sessions_waiting"; ([$st.folders // [] | .[].sessions // [] | .[] | select(.activity == "waiting")] | length);
        {friendly_name: "Nestbox sessions waiting for you", icon: "mdi:account-clock"})];

def run_entity:
  if $ctx.runs then [ent("run"; (if $ctx.running > 0 then "running" else "idle" end);
    {friendly_name: "Nestbox run", running: $ctx.running, queued: $ctx.queued, icon: "mdi:play-circle-outline"})]
  else [] end;

if $st == null then [status_entity] + run_entity
else [status_entity] + other_entities + folder_entities + usage_entities + run_entity
end

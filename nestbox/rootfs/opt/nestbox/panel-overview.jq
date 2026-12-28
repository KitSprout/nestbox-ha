# Nestbox's state on one page, for the window over the panel (panel-show.bash): a line each, with a terminal's colours.
# Inputs (jq --argjson), each an answer of nestbox or null: $st `status --json`, $se `sessions --json`, $ch `changes --json`,
# $us `usage history --json --limit 1`; $now in seconds, $width the columns a line may take, $ha the state of
# Home Assistant's integration (ha-integration.sh), $acc the Nestbox apps of this Home Assistant (copies.sh overview). A line that can be clicked has, after a unit separator, what for: add,
# integration, or folder and the name as base64.

def paint($code): "\u001b[\($code)m\(.)\u001b[0m";
def bold: paint("1");
def dim: paint("2");
def green: paint("38;5;71");
def red: paint("38;5;203");
def yellow: paint("38;5;179");
# A text of a user on one line, without control characters; its columns, as wide characters take two; cut and filled.
def plain: tostring | gsub("[\\p{Cc}\\p{Cf}]+"; " ");
def columns: [explode[] | if . >= 4352 and (. < 8192 or . >= 11904) then 2 else 1 end] | add // 0;
def cut($n): if columns <= $n then . else until(columns <= $n - 1; .[:-1]) + "…" end;
def fill($n): . + (" " * ([$n - columns, 0] | max) // "");
def time: try (sub("\\.[0-9]+"; "") | fromdateiso8601) catch null;
def day_and_time: strflocaltime("%a %d %b %H:%M");
def section($title): "", ($title | bold);

if $st == null then "Nestbox does not answer." | red
else
  $st.host as $host
  | [$st.folders[]?] as $folders
  | ([[$folders[].short | plain | columns] | max // 0, 24] | min) as $name
  | ("\ue0f0\ue0f1" | paint("38;2;217;112;58"))
    + (" Nestbox \($host.nestbox_version | plain) on \($host.name | plain)" | cut($width - 2) | bold),

  section("Folders"),
  ($folders[]
   | (.sessions // [] | length) as $n
   | ({online: ("●" | green), starting: ("◌" | yellow), unknown: ("◌" | yellow), disabled: ("○" | dim),
       needs_action: ("⚠" | yellow)}[.state] // ("✖" | red)) as $dot
   | "  \($dot) \(.short | plain | cut($name) | fill($name))  "
     + ((.state | gsub("_"; " ")) + (if .state != "online" and .reason then " (\(.reason | plain | gsub("_"; " ")))" else "" end)
        + (if $n == 1 then ", 1 session" elif $n > 1 then ", \($n) sessions" else "" end) | cut($width - $name - 8))
     + (" ›" | dim) + "\u001ffolder \(.short | @base64)"),
  ("  + Add a folder" | dim) + "\u001fadd",

  # The apps of this and further Claude accounts, while there are several, or the integration can add one.
  (($acc // [] | select(type == "array" and length > 0)) as $apps
  | ([$apps[] | select(.this)][0] // {}) as $me
  | (($me.name // "x") == "") as $first
  | any($apps[]; .name == "" and (.removed | not)) as $has_first
  | $apps | select(length > 1 or $first or ($has_first | not))
  | section("Accounts"),
    ($apps[]
     | (if .name == "" then "Nestbox" else "Nestbox (\(.name | plain))" end) as $label
     | (if .removed then ("○" | dim) elif .files == "changed" or .update then ("⚠" | yellow)
        elif .state == "started" then ("●" | green) else ("✖" | red) end) as $dot
     | (if .removed then "removed, files kept: rm -r /addons/\(.slug | ltrimstr("local_"))"
        elif .this then "this app, \(.version)"
        elif .files == "changed" then "\(.version), files changed by hand: not updated"
        elif .update then "\(.version), update waits"
        elif .state != "started" then "\(.version), \(.state)"
        elif .name == "" and ($first | not) then "\(.version), updates this account"
        else .version end) as $what
     | "  \($dot) \($label | cut(18) | fill(18)) " + ($what | plain | cut($width - 23))),
    (if $first and $ha == "there" then
       "  + Add an account: Settings → Devices & services → Nestbox → Add service" | cut($width) | dim
     elif $first then "  More accounts need the integration (below)." | dim
     elif $has_first | not then
       "  \("⚠" | yellow) " + ("Nestbox removed: no updates; see Settings → System → Repairs" | cut($width - 4))
     else empty end)),

  ([$se.sessions[]? | select(.state == "active")]
   | sort_by({waiting: 0, turn: 1, background: 2}[.activity] // 3)
   | select(length > 0)
   | section("Sessions"),
     (.[:8][]
      | ({waiting: ("⏸ waits for you" | yellow), turn: (("⏵" | green) + " working      "),
          background: (("⏵" | green) + " in background")}[.activity] // ("○ idle         " | dim)) as $what
      | "  \($what)  " + ((.title // .address // .id) | plain | cut($width - 19)),
        ([.folder, (.model // empty | sub("^claude-"; "")), (.context.percent? // empty | "context \(floor) %")]
         | map(plain) | join(", ") | cut($width - 4) | "    \(.)" | dim)),
     (length - 8 | select(. > 0) | "  and \(.) more: nestbox sessions" | dim)),

  ([([$ch.changes[]? | select(.state == "pending")] | length | select(. > 0)
     | (if . == 1 then "1 change waits" else "\(.) changes wait" end) + " for your answer" | [., "nestbox changes"]),
    ($host.unread_messages.count? // 0 | select(. > 0)
     | (if . == 1 then "1 message" else "\(.) messages" end) + " left unread" | [., "nestbox inbox"])]
   | select(length > 0)
   | section("Open"),
     (.[] | "  \("⚠" | yellow) \(.[0] | cut($width - 4))", ("    Shell: \(.[1])" | dim))),

  (($us.records // [])[0] | select(.state? == "ok") | (.plan // "" | plain) as $plan
   | [.quotas[]? | select(.percent != null and ((.resets_at // "" | time) as $r | $r == null or $r > $now))]
   | sort_by(.kind != "session")
   | select(length > 0 or $plan != "")
   | "", ("Usage" | bold) + (if $plan != "" then "  \($plan | cut($width - 7))" else "" end),
     (.[] | (.percent | floor) as $p
      | ({session: "5 hours", weekly_all: "week", weekly_scoped: "week"}[.kind] // (.kind | plain | gsub("_"; " "))) as $kind
      | (if .scope then "\($kind), \(.scope | plain)" else $kind end | cut(14) | fill(14)) as $label
      | ([[$p / 10 | floor, 0] | max, 10] | min) as $full
      | (("█" * $full // "") + ("░" * (10 - $full) // "")) as $bar
      | "  \($label) \($bar) \("   \($p)"[-3:]) %" as $line
      | (if $p >= 80 then $line | yellow else $line end)
        + (if .resets_at and $width >= 60 then "  resets \(.resets_at | time | day_and_time)" | dim else "" end))),

  ($host.logins[0]? // {} | .state as $state | (.expires?.earlier? // "" | time) as $ends
   | section("Sign-in"),
     (if $state == "invalid" then "  " + ("ended: open a new window to sign in again" | cut($width - 2) | red)
      else "  \($state // "unknown" | plain)" + (if $ends then ", until \($ends | strflocaltime("%d %b %Y"))" else "" end) end)),

  # Only while something is left to do.
  if $ha == "none" then
    section("Home Assistant"), ("  + Install the integration" | dim) + "\u001fintegration"
  elif $ha == "restart" then
    section("Home Assistant"), "  \("⚠" | yellow) " + ("restart it to load the integration" | cut($width - 4))
  else empty end
end

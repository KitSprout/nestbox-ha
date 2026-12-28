# Nestbox's state in one line, for the top of the panel (panel-summary.sh): two texts with tmux's colours, a line each,
# the second for a narrow screen. Inputs (jq --argjson): $st `nestbox status --json` or null, $us `nestbox usage history
# --json --limit 1` or null, $now in seconds. What is as it should be is left out, but for the folders. No text of a user
# goes in, as tmux would read a # in it.
def red: "#[fg=colour203]\(.)#[fg=colour250]";
def yellow: "#[fg=colour179]\(.)#[fg=colour250]";
def time: try fromdateiso8601 catch null;

if $st == null then ("Nestbox does not answer" | red) | ., .
else
  [$st.folders[]? | select(.state != "disabled")] as $folders
  | ([$folders[] | select(.state == "online")] | length) as $on
  | ([$folders[].sessions[]? | select(.activity == "waiting")] | length) as $waiting
  | ([($us.records // [])[0] | select(.state? == "ok") | .quotas[]?
      | select(.percent != null and ((.resets_at // "" | time) as $r | $r == null or $r > $now)) | .percent] | max) as $used
  | ($st.host.logins[0]? // {}) as $login
  | (($login.expires?.earlier? // "" | time) as $e | if $e then (($e - $now) / 86400 | floor) else null end) as $days
  | (if $on == ($folders | length) then "#[fg=colour71]●#[fg=colour250]"
     elif any($folders[]; .state == "down" or .state == "missing") then "✖" | red
     elif any($folders[]; .state == "needs_action") then "⚠" | yellow else "◌" | yellow end) as $dot
  | (if $login.state == "invalid" then ["signed out", "signed out"] | map(red)
     elif $days != null and $days < 7 then ["sign-in ends in \([$days, 0] | max) d", "sign-in \([$days, 0] | max) d"] | map(yellow)
     else null end) as $sign_in
  | (["\($dot) \($on)/\($folders | length) folders online",
      (select($waiting > 0) | "⏸ \($waiting) waiting" | yellow),
      (select($used != null and $used >= 80) | "usage \($used | floor) %" | yellow), ($sign_in // empty | .[0])] | join("  ")),
    (["\($dot) \($on)/\($folders | length)",
      (select($waiting > 0) | "⏸ \($waiting)" | yellow),
      (select($used != null and $used >= 80) | "\($used | floor) %" | yellow), ($sign_in // empty | .[1])] | join(" "))
end

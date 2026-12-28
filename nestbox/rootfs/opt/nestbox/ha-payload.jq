# Nestbox's answers -> what the app gives an integration in Home Assistant (ha-bridge.sh), protocol 1: a field may be
# added, but none changes its meaning.
# Inputs (jq --slurpfile, since an argument ends at 128 KB; each is a list of the one answer in the file, which is null
# when its command failed): $st `nestbox status`, $se `sessions --limit 0`, $ba `backup`,
# $us `usage history --limit 1`, all --json; $want the output of ha-entities.jq.
# $ctx {slug, version, account, interval, installed, stopping, placed, runs: {enabled, running, queued}, actions,
# accounts: {can_add, copies}, requests_done}.

# Without a status Nestbox does not answer: no other part is given, rather than an old or half one.
def part($answer): if $st[0] == null then null else $answer[0] end;

{protocol: 1,
 # The oldest integration this app works with in full; an older one asks the user to update it. Raised only when
 # something the app does needs more (docs/development.md, "Versions").
 min_integration: "0.4.1.2",
 # The version of the integration's files, when the app has put them into Home Assistant (ha-integration.sh), else null.
 placed_integration: $ctx.placed,
 # account: "" for the first app, else the name of the account the first app made this one for (env.sh).
 app: ($ctx | {slug, version, account: (.account // "")}), interval: $ctx.interval, installed: $ctx.installed,
 stopping: $ctx.stopping,
 # Without the two large fields nothing in Home Assistant shows, nor Claude Code's whole answer.
 status: ($st[0] | if . == null then . else del(.sources) end
   | if type == "object" and (.host | type) == "object" then del(.host.limits) else . end),
 sessions: part($se),
 backup: part($ba),
 usage: (part($us) | if (.records? | type) == "array" then .records |= map(del(.answer?)) else . end),
 runs: $ctx.runs, actions: $ctx.actions,
 # Further accounts: whether this app adds them (the first one), the files of their apps (copies.sh list: name, slug,
 # folder, files, version), and the results of the integration's requests, by id.
 accounts: ($ctx.accounts // {can_add: false, copies: []}), requests_done: ($ctx.requests_done // []),
 # The ids the app gives, with what each one stands for.
 entities: ($want[0] | map({entity_id, folder: .attributes.folder, kind, scope}))}

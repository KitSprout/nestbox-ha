#!/bin/sh
# At each start, after seed.sh and before the keeper and the panel: the options apk_packages (Alpine packages,
# installed again at every start because the container is new after an app update) and init_commands (shell
# commands, run in order, each stopped after 60 s). A failure is logged and does not stop the app; apk is stopped
# after 120 s, so a stalled download cannot hold the start either.
. /opt/nestbox/env.sh
pkgs=$(jq -r '(.apk_packages // [])[]' "$NB_OPTIONS" 2>/dev/null | grep -v '^[[:space:]]*$')
if [ -n "$pkgs" ]; then
  # One name per entry; a name starting with - would be an apk option, so it is left out.
  ok= bad=
  for p in $pkgs; do
    case $p in -*) bad="$bad $p" ;; *) ok="$ok $p" ;; esac
  done
  [ -z "$bad" ] || echo "[nestbox] apk_packages: left out, not package names:$bad"
  installed=$ok failed=
  # shellcheck disable=SC2086
  if [ -n "$ok" ] && ! timeout -k 5 120 apk add --no-cache -q $ok >/dev/null 2>&1; then
    # One package that cannot be installed should not keep the others out: each again on its own.
    installed=
    for p in $ok; do
      if timeout -k 5 120 apk add --no-cache -q "$p" >/dev/null 2>&1; then installed="$installed $p"; else failed="$failed $p"; fi
    done
  fi
  [ -z "$installed" ] || echo "[nestbox] apk_packages: installed:$installed"
  [ -z "$failed" ] || echo "[nestbox] apk_packages: could not install:$failed"
fi
n=$(jq -r '(.init_commands // []) | length' "$NB_OPTIONS" 2>/dev/null)
i=0
while [ "$i" -lt "${n:-0}" ]; do
  cmd=$(jq -r --argjson i "$i" '.init_commands[$i]' "$NB_OPTIONS")
  i=$((i + 1))
  [ -n "$(printf '%s' "$cmd" | tr -d '[:space:]')" ] || continue
  echo "[nestbox] init_commands $i: $cmd"
  rc=0
  # A file per command: a job a command left in the background cannot write into the next one's output.
  out=$(mktemp)
  # TERM after 60 s, KILL 5 s later for a command that ignores TERM.
  ( cd "$HOME" && exec timeout -k 5 60 bash -c "$cmd" ) >"$out" 2>&1 </dev/null || rc=$?
  sed "s/^/[nestbox] init_commands $i: /" "$out"
  rm -f "$out"
  # timeout exits 124 (coreutils) or 143 (BusyBox) when it stopped the command, 137 when it had to kill it.
  case $rc in
    0) ;;
    124|137|143) echo "[nestbox] init_commands $i: stopped after 60 s" ;;
    *) echo "[nestbox] init_commands $i: exit $rc" ;;
  esac
done

exit 0

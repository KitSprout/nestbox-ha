#!/bin/sh
# Builds the app's image for one architecture on a machine of that architecture and runs it the way the
# Supervisor would, without the Supervisor: the services start, the panel's terminal is served, and the
# first setup's download step fetches, verifies and runs Claude Code for this architecture. The sign-in is
# the one step left out: with no terminal, install stops there.
#
#   tools/smoke-test.sh amd64|aarch64
set -eu

arch=${1:?usage: tools/smoke-test.sh amd64|aarch64}
case $arch in
  amd64) machine=x86_64 ;;
  aarch64) machine=aarch64 ;;
  *) echo "unknown architecture $arch" >&2; exit 2 ;;
esac
[ "$(uname -m)" = "$machine" ] || { echo "this machine is $(uname -m), not $machine" >&2; exit 2; }

image=nestbox-app-smoke-$arch
name=nestbox-smoke-$arch
data=$(mktemp -d)
cleanup() {
  docker rm -f "$name" >/dev/null 2>&1 || true
  # The app wrote its data as root: removed from a container, then the empty folder.
  docker run --rm --entrypoint sh -v "$data:/d" "$image" -c 'rm -rf /d/* /d/.[!.]*' >/dev/null 2>&1 || true
  rmdir "$data" 2>/dev/null || true
  docker rmi -f "$image" >/dev/null 2>&1 || true
}
trap cleanup EXIT
fail() { echo "FAIL: $*" >&2; echo "--- app log" >&2; docker logs "$name" >&2 2>&1 || true; exit 1; }
step() { echo; echo "== $*"; }

step "build ($arch)"
docker build --build-arg BUILD_ARCH="$arch" -t "$image" "$(dirname "$0")/../nestbox"

step "start"
printf '{"claude_channel":"stable"}\n' > "$data/options.json"
# The Supervisor gives the container the host's name when the app's config asks for it (host_uts).
uts=
grep -qx 'host_uts: true' "$(dirname "$0")/../nestbox/config.yaml" && uts='--uts host'
# shellcheck disable=SC2086
docker run -d --name "$name" $uts -v "$data:/data" -e TZ=UTC "$image" >/dev/null
i=0
until docker logs "$name" 2>&1 | grep -q 'not set up yet'; do
  i=$((i + 1)); [ $i -le 60 ] || fail "the keeper's service did not report within 60 s"
  sleep 1
done
docker logs "$name" 2>&1 | grep -q 'Claude Code update channel: stable' || fail "the first-setup channel was not written"

step "services"
docker exec "$name" uname -m | grep -qx "$machine" || fail "the container is not $machine"
[ "$(docker exec "$name" hostname)" = "$(hostname)" ] || fail "the container does not have the host's name (host_uts)"
docker exec "$name" sh -c 'test -S /run/nestbox/ttyd.sock' || fail "ttyd's socket is missing"
# nginx admits only the Supervisor's address: from inside the container it must answer, with 403.
docker exec "$name" sh -c 'wget -S -O /dev/null http://127.0.0.1:8099/terminal/ 2>&1' | grep -q ' 403 ' \
  || fail "nginx does not answer on 8099 with 403 for other addresses"
docker exec "$name" pgrep ttyd >/dev/null || fail "ttyd is not running"
docker exec "$name" sh -c '. /opt/nestbox/env.sh; tmux -f /etc/nestbox/tmux.conf -L smoke new-session -d true' \
  || fail "tmux does not start with the panel's configuration"
# tmux starts all the same when a line of its configuration is wrong.
docker exec "$name" sh -c '. /opt/nestbox/env.sh; tmux -f /etc/nestbox/tmux.conf -L menu new-session -d "sleep 5" \; list-keys -T root' \
  | grep MouseDown1Control4 | grep -q display-menu \
  || fail "the panel's menu is not in tmux's configuration"

# The button $ goes to one shell and back, also beside two other windows that tmux calls bash.
docker exec "$name" sh -c '. /opt/nestbox/env.sh
  t() { tmux -f /etc/nestbox/tmux.conf -L shell "$@"; }
  t new-session -d -n work "sleep 60"; t new-window -d -n bash "sleep 60"; t new-window -d -n bash "sleep 60"
  for i in 1 2 3; do t run-shell "/opt/nestbox/panel-shell.sh #{?@nb_shell,1,0} /"; done
  [ "$(t list-windows | wc -l)" -eq 4 ] && [ "$(t display-message -p "#{@nb_shell}")" = 1 ]; r=$?; t kill-server; exit $r' \
  || fail "the button for a shell does not go to one shell"

# The page brings its script and the font with its symbols. nginx answers only the Supervisor, so the two are looked at apart.
docker exec "$name" sh -c 'nginx -t -c /etc/nginx/nestbox.conf 2>&1 | grep -q successful && [ -s /opt/nestbox/web/nestbox-symbols.woff2 ] && [ -s /opt/nestbox/web/panel.js ]' \
  || fail "the panel's font or script is missing"

# The button Dashboard: opens one window behind the one in front, closes only that one, and shows what went wrong. With a
# stand-in for nestbox, first in the PATH of env.sh.
docker exec -i "$name" sh -s <<'EOF' || fail "the button for the dashboard does not start and close it"
set -e
stand_in=/opt/nestbox/bin/nestbox
printf '#!/bin/sh\necho "$*" > /tmp/asked\nexec sleep 60\n' > "$stand_in"; chmod 755 "$stand_in"
. /opt/nestbox/env.sh
t() { tmux -f /etc/nestbox/tmux.conf -L dashboard "$@"; }
windows() { t list-windows -F '#{window_name}#{?window_active,*,}#{@nb_dashboard}' | tr '\n' ' '; }
t new-session -d -n work 'sleep 60'; t new-window -d -n dashboard 'sleep 60'
t list-keys -T root | grep -q 'User90.*panel-dashboard.sh start'
# Two pages at once, and once more.
t run-shell -b '/opt/nestbox/panel-dashboard.sh start'; t run-shell '/opt/nestbox/panel-dashboard.sh start'; sleep 1
t run-shell '/opt/nestbox/panel-dashboard.sh start'
[ "$(windows)" = 'work* dashboard dashboard1 ' ]
[ "$(cat /tmp/asked)" = 'dashboard open --port 8420' ]
t run-shell '/opt/nestbox/panel-dashboard.sh stop'; sleep 1
[ "$(windows)" = 'work* dashboard ' ]
printf '#!/bin/sh\nexit 3\n' > "$stand_in"
for i in 1 2; do t run-shell '/opt/nestbox/panel-dashboard.sh start'; sleep 2; done
[ "$(windows)" = 'work dashboard dashboard*failed ' ]
t kill-server
rm "$stand_in"
EOF

# The dashboard's page through the ingress front: a page in its place while it does not run, and with a stand-in for it on
# its port the page with the way back, the script for links and a policy that lets the panel's frame show it. A second
# nginx with the same configuration, which answers this container too.
docker exec -i "$name" sh -s <<'EOF' || fail "the dashboard's page does not come through the ingress front"
set -e
d=$(mktemp -d)
sed -e 's/listen 8099/listen 127.0.0.1:18099/' -e 's/allow 172.30.32.2/allow 127.0.0.1/' \
  -e "s#/run/nginx-nestbox.pid#$d/pid#" /etc/nginx/nestbox.conf > "$d/conf"
nginx -c "$d/conf"
at=http://127.0.0.1:18099/ext/dashboard/
[ "$(curl -s -o "$d/off" -w '%{http_code}' "$at")" = 503 ]
grep -q 'The dashboard is not running' "$d/off"
cat > "$d/stand-in.py" <<'PY'
from http.server import BaseHTTPRequestHandler, HTTPServer
class Page(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header('Content-Type', 'text/html')
        self.send_header('Content-Security-Policy', "default-src 'self'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(b'<html><head></head><body>' + self.path.encode() + b'</body></html>')
HTTPServer(('127.0.0.1', 8420), Page).serve_forever()
PY
python3 "$d/stand-in.py" 2>/dev/null & stand_in=$!
for i in 1 2 3 4 5 6 7 8 9 10; do curl -s -o /dev/null http://127.0.0.1:8420/ && break; sleep 0.5; done
curl -s -D "$d/head" -o "$d/on" "$at"
kill "$stand_in" "$(cat "$d/pid")"
tr -d '\r' < "$d/head" | grep -qx "Content-Security-Policy: default-src 'self'; frame-ancestors 'self'"
grep -q 'panel-links.js' "$d/on"
grep -q 'Terminal</a>/</body>' "$d/on"
EOF

# The panel's shell after Claude exits is a login shell (window.sh); it must still find the launchers.
docker exec "$name" bash -lc 'command -v claude' | grep -qx /opt/nestbox/bin/claude \
  || fail "the panel's login shell does not find claude"

# The image brings the integration, which goes into Home Assistant's configuration; here that is only a folder in the container.
docker exec "$name" sh -c 'mkdir -p /config && /opt/nestbox/ha-integration.sh install \
  && [ -s /config/custom_components/nestbox/manifest.json ] && [ "$(/opt/nestbox/ha-integration.sh state)" = restart ]' \
  || fail "the app does not install the integration"

# Without the Supervisor the link to Home Assistant says so once and waits, without restarting.
docker exec "$name" websocat --version >/dev/null || fail "websocat is missing"
docker logs "$name" 2>&1 | grep -q 'ha-bridge: the Supervisor gave no socket' \
  || fail "the Home Assistant bridge did not report the missing Supervisor socket"
# The bridge says it once per start of its own, so a second line means s6 started it again.
sleep 3
[ "$(docker logs "$name" 2>&1 | grep -c 'ha-bridge: the Supervisor gave no socket')" -eq 1 ] \
  || fail "the Home Assistant bridge restarts"

step "Nestbox"
docker exec "$name" /usr/local/bin/nestbox version

step "install up to the sign-in"
# Without a terminal install stops at the sign-in; what matters here is the download before it.
# The sign-in address is not shown: the log of a public repository's checks is public.
docker exec "$name" sh -c '. /opt/nestbox/env.sh; timeout 600 /usr/local/bin/nestbox install </dev/null' 2>&1 \
  | sed 's#https://[^ ]*#<sign-in address>#g' || true
exe=$(docker exec "$name" sh -c 'ls -d /data/nestbox/versions/claude/*/claude 2>/dev/null | head -n 1')
[ -n "$exe" ] || fail "install did not place Claude Code"

step "Claude Code"
out=$(docker exec "$name" env HOME=/data/home DISABLE_UPDATES=1 DISABLE_AUTOUPDATER=1 \
  CLAUDE_CONFIG_DIR=/data/claude-config "$exe" --version) || fail "Claude Code did not run"
echo "$out"
echo "$out" | grep -q 'Claude Code' || fail "unexpected Claude Code output"

echo; echo "PASS: $arch"

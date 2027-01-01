#!/bin/bash
# Every check of the CI's "checks" and "integration" jobs that runs without Docker, in one command, before a push:
#   tools/check-local.sh            from the checkout's top folder
# The integration's tests, ruff and mypy run with the Python in $PYTHON (one with requirements_test.txt installed), or
# are named as skipped; so are node's syntax checks without node. Not here: the image (smoke-test.sh), the link against a
# stand-in (test-ha-bridge.sh), the demo in a browser, Home Assistant's and HACS's own checks, and a complete Home
# Assistant (test-ha-supervisor.sh): they need Docker or GitHub, and run in the CI.
cd "$(dirname "$0")/.." || exit 2
bad=0 skipped=()
step() {
  local name=$1; shift
  if out=$("$@" 2>&1); then echo "ok    $name"; else bad=$((bad + 1)); echo "FAIL  $name"; printf '%s\n' "$out" | tail -n 20 | sed 's/^/      /'; fi
}
skip() { skipped+=("$1"); echo "skip  $1 ($2)"; }

one_app_configuration() {
  found=$(find . -path ./.git -prune -o \( -name config.yaml -o -name config.yml -o -name config.json \) -print)
  [ "$found" = ./nestbox/config.yaml ] || { echo "only ./nestbox/config.yaml may have one of these names: $found"; return 1; }
}
shell_syntax() {
  for f in nestbox/rootfs/opt/nestbox/*.sh nestbox/rootfs/opt/nestbox/bin/* \
           nestbox/rootfs/etc/s6-overlay/s6-rc.d/*/run nestbox/rootfs/etc/s6-overlay/s6-rc.d/*/finish \
           tools/smoke-test.sh tools/copy-integration.sh tools/test-ha-integration.sh tools/test-ha-entities.sh \
           tools/test-ha-payload.sh tools/test-ha-link.sh tools/test-panel.sh tools/test-copies.sh; do
    [ -e "$f" ] || continue
    sh -n "$f" || return 1
  done
  for f in nestbox/rootfs/opt/nestbox/*.bash tools/check-public.sh tools/test-ha-supervisor.sh tools/test-ha-bridge.sh \
           tools/check-local.sh; do
    bash -n "$f" || return 1
  done
}

step "public text" tools/check-public.sh
if git rev-parse -q --verify origin/main >/dev/null; then
  step "public text of the commits" tools/check-public.sh --commits origin/main..HEAD
else
  skip "public text of the commits" "no origin/main"
fi
step "one app configuration" one_app_configuration
step "the app's copy of the integration" tools/copy-integration.sh --check
step "shell syntax" shell_syntax
if command -v node >/dev/null; then
  step "script syntax" sh -c 'node --check nestbox/rootfs/opt/nestbox/web/panel.js && node --check nestbox/rootfs/opt/nestbox/web/dashboard-links.js && node --check site/assets/demo.js'
else
  skip "script syntax" "no node"
fi
for t in test-ha-entities test-ha-payload test-ha-link test-ha-integration test-panel test-copies; do
  step "$t" "tools/$t.sh"
done
step "the demo's site" python3 site/build.py --output "$(mktemp -d)/site"

if [ -n "${PYTHON:-}" ] && "$PYTHON" -c 'import pytest_homeassistant' 2>/dev/null; then
  bin=$(dirname "$PYTHON")
  step "integration tests and coverage" "$PYTHON" -m pytest -q -p no:cacheprovider --cov --cov-fail-under=95
  step "coverage of the setup" "$PYTHON" -m coverage report --include='*/config_flow.py' --fail-under=100
  step "ruff check" "$bin/ruff" check .
  step "ruff format" "$bin/ruff" format --check .
  step "mypy" "$bin/mypy" custom_components/nestbox
else
  skip "integration tests, ruff, mypy" "set PYTHON to a Python with requirements_test.txt"
fi

echo
[ "${#skipped[@]}" = 0 ] || echo "skipped: ${skipped[*]}"
if [ "$bad" = 0 ]; then echo "check-local: all passed"; else echo "check-local: $bad failed"; fi
[ "$bad" = 0 ]

#!/bin/sh
# The app's image brings the Home Assistant integration, so that the panel can install it. The Supervisor builds the image
# from nestbox/ alone, so a copy of custom_components/ and hacs.json is kept there.
#   tools/copy-integration.sh            makes the copy anew
#   tools/copy-integration.sh --check    fails when it differs
set -eu
root=$(cd "$(dirname "$0")/.." && pwd)
copy=$root/nestbox/rootfs/opt/nestbox/integration
if [ "${1:-}" = --check ]; then
  t=$(mktemp -d); trap 'rm -rf "$t"' EXIT
  for side in "$root" "$copy"; do
    ( cd "$side" && find custom_components hacs.json -type f ! -path '*/__pycache__/*' -exec sha256sum {} + ) | sort -k 2 \
      > "$t/$([ "$side" = "$root" ] && echo here || echo copy)"
  done
  if [ -s "$t/here" ] && diff "$t/here" "$t/copy"; then echo "copy-integration: the same"; exit 0; fi
  echo "The app's copy of the integration differs: run tools/copy-integration.sh"; exit 1
fi
rm -rf "$copy"
mkdir -p "$copy"
cp -R "$root/custom_components" "$root/hacs.json" "$copy/"
find "$copy" -name __pycache__ -type d -prune -exec rm -rf {} +

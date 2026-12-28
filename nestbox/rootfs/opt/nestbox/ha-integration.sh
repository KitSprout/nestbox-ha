#!/bin/sh
# The integration for Home Assistant that the image brings (integration/, made by tools/copy-integration.sh), beside the way
# by the Marketplace.
#   ha-integration.sh state      none: not installed; restart: installed, but Home Assistant has not loaded it; or there
#   ha-integration.sh install    puts it into Home Assistant's configuration, unless one is there (panel-do.bash)
#   ha-integration.sh renew      at the app's start: puts a newer one in the place of a copy that came from the app
# Such a copy holds HA_MARK, a list of its files with their sums. One from the Marketplace or by hand has none, or, copied
# over it or changed, does not fit the list; it is left alone.
. /opt/nestbox/ha-lib.sh
to=${HA_MANIFEST%/manifest.json}
name=${to##*/}
brought=/opt/nestbox/integration
from=$brought/custom_components/$name
version_in() { jq -r '.version // empty' "$1/manifest.json" 2>/dev/null; }
# is_newer A B: whether version A is above B.
is_newer() { [ "$1" != "$2" ] && [ "$(printf '%s\n%s\n' "$1" "$2" | sort -V | tail -n 1)" = "$1" ]; }
# Whether Home Assistant, whose version is in its configuration folder, is new enough. One that cannot be read counts as so.
needed=$(jq -r '.homeassistant // empty' "$brought/hacs.json" 2>/dev/null)
runs=$(cat /config/.HA_VERSION 2>/dev/null)
fits() { [ -z "$runs" ] || ! is_newer "$needed" "$runs"; }
# unchanged: whether a copy from the app has the files of its list and no others; what Python writes there does not count.
unchanged() {
  ( cd "$to" && sha256sum -c "${HA_MARK##*/}" ) >/dev/null 2>&1 || return 1
  [ "$(cd "$to" && find . -type f ! -path '*/__pycache__/*' ! -name "${HA_MARK##*/}" | wc -l)" -eq "$(wc -l < "$HA_MARK")" ]
}
# put: the whole copy is made beside its place first, so that there is never a half one.
put() {
  new=/config/.$name.new old=/config/.$name.old
  rm -rf "$new" "$old"
  if mkdir -p "$new" "${to%/*}" && cp -R "$from/." "$new/" \
      && ( cd "$new" && find . -type f ! -name "${HA_MARK##*/}" -exec sha256sum {} + > "${HA_MARK##*/}" ) \
      && { [ ! -e "$to" ] || mv "$to" "$old"; }; then
    if mv "$new" "$to"; then rm -rf "$old"; return 0; fi
    [ ! -e "$old" ] || mv "$old" "$to"
  fi
  rm -rf "$new"
  return 1
}

case $1 in
  state)
    if [ ! -e "$HA_MANIFEST" ]; then echo none; elif [ -e "$HA_NOT_LOADED" ]; then echo restart; else echo there; fi ;;
  install)
    if [ -e "$to" ]; then
      echo "$to is there already."; exit 1
    elif ! fits; then
      echo "The integration needs Home Assistant $needed or later; this one is $runs."; exit 1
    elif ! put; then
      echo "The integration could not be copied to $to."; exit 1
    fi
    touch "$HA_NOT_LOADED"
    echo "The integration $(version_in "$to") is installed in $to." ;;
  renew)
    [ -f "$HA_MARK" ] || exit 0
    was=$(version_in "$to") now=$(version_in "$from")
    is_newer "$now" "$was" || exit 0
    if ! unchanged; then
      echo "[nestbox] the integration stays at $was, not $now: files in $to were changed or added"
    elif ! fits; then
      echo "[nestbox] the integration stays at $was: $now needs Home Assistant $needed or later"
    elif put; then
      echo "[nestbox] the integration is updated from $was to $now: Home Assistant uses it after its next restart"
    else
      echo "[nestbox] the integration could not be updated from $was to $now"
    fi ;;
esac

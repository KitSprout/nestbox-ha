#!/bin/bash
# The apps of further Claude accounts, which the first Nestbox app makes from its own files: a local app each, in the
# local apps folder (/addons/<slug>-<name>), with its own container, sign-in and folders. This app only places and
# renews their files; the integration in Home Assistant installs, starts, updates and removes them (it cannot write
# /addons).
#   copies.sh check NAME    whether NAME may be given to a new account; prints why not
#   copies.sh place NAME    the files of a new account's app; prints its slug
#   copies.sh renew         new files for each account's app that is older than this one and unchanged; prints a
#                           line "<slug> <version>" for each
#   copies.sh list          the accounts' apps as JSON: [{name, slug, folder, files, version}] (files: unchanged,
#                           changed or none)
#   copies.sh overview      every Nestbox app of this Home Assistant for the panel, in any app: [{name, slug, version,
#                           state, update, this, removed, files}]; name is "" for a first app
# A copy holds .from-the-app, a list of its files with their sums, as the integration's copy does (ha-integration.sh): one
# whose files differ from it was changed by hand and is left alone.
# NB_ENV, NB_APP_SOURCE, NB_LOCAL_APPS, NB_TEST_INSTALLED: only tools/test-copies.sh sets them.
. "${NB_ENV:-/opt/nestbox/env.sh}"
src=${NB_APP_SOURCE:-/opt/nestbox/app-source}
apps=${NB_LOCAL_APPS:-/addons}
mark=.from-the-app
self=$(sed -n 's/^slug: *//p' "$src/config.yaml" 2>/dev/null | head -n 1)
own_version=$(sed -n 's/^version: *"\{0,1\}\([^"]*\)"\{0,1\}$/\1/p' "$src/config.yaml" 2>/dev/null | head -n 1)
# Names an account may not have: what the folders and entity ids of this app and a trial copy of it use already
# (ha-entities.jq and the integration's keys start with one of these), and the numbers of copies in a repository.
reserved="dev nestbox terminal entry status login events sessions run folder usage memory reset last claude pending"
reserved="$reserved messages backup restart check update button event sensor 2 3 4 5"

[ -n "$self" ] && [ -d "$src" ] || { echo "This app carries no files to copy."; exit 1; }
# Only the first app makes accounts: a copy has an account and no local apps folder.
first() { [ -z "$NB_ACCOUNT" ] && [ -d "$apps" ] && [ -w "$apps" ]; }
folder_of() { printf '%s/%s-%s' "$apps" "$self" "$1"; }
version_in() { sed -n 's/^version: *"\{0,1\}\([^"]*\)"\{0,1\}$/\1/p' "$1/config.yaml" 2>/dev/null | head -n 1; }
# is_older A B: whether version A is below B.
is_older() { [ "$1" != "$2" ] && [ "$(printf '%s\n%s\n' "$1" "$2" | sort -V | head -n 1)" = "$1" ]; }
unchanged() {
  ( cd "$1" && sha256sum -c "$mark" ) >/dev/null 2>&1 || return 1
  [ "$(cd "$1" && find . -type f ! -name "$mark" | wc -l)" -eq "$(wc -l < "$1/$mark")" ]
}

# left_over NAME: whether the files are as this app placed them and no app is installed from them, as after an install
# that failed: they may be placed again.
left_over() { [ -f "$(folder_of "$1")/$mark" ] && unchanged "$(folder_of "$1")" && [ -z "$(installed "${self}-$1")" ]; }

check() {
  n=$1
  # Compared as a whole, not line by line: the name goes into paths.
  [ -n "$n" ] && [ "${#n}" -le 16 ] && [ "$(printf '%s.' "$n" | tr -cd 'a-z0-9.')" = "$n." ] && [ "${n#*.}" = "$n" ] \
    || { echo "A name has 1 to 16 lowercase letters and digits."; return 1; }
  case " $reserved " in *" $n "*) echo "\"$n\" is used by Nestbox itself; choose another name."; return 1 ;; esac
  [ ! -e "$(folder_of "$n")" ] || left_over "$n" || { echo "\"$n\" is taken: the folder $(folder_of "$n") is there."; return 1; }
  # The account's own shared folder, beside this app's (env.sh).
  shared=${NB_DEFAULT_FOLDER%/terminal}-$n
  [ ! -e "$shared" ] || { echo "\"$n\" is taken: the folder $shared is there."; return 1; }
}

# make NAME DIR: this app's files as the app of account NAME, in DIR (new and empty).
make() {
  n=$1 d=$2
  cp -R "$src/." "$d/" || return 1
  rm -rf "$d/app-source" "$d/rootfs/opt/nestbox/app-source"
  printf '%s\n' "$n" > "$d/rootfs/opt/nestbox/ACCOUNT"
  # The name gains the account: "Nestbox" becomes "Nestbox (user)", "Nestbox (dev)" becomes "Nestbox (dev, user)". The
  # panel's title stays the first app's: the integration has an option for it. The terminal folder by default is the
  # account's own. The local apps folder is not mapped: only the first app writes it.
  sed -E -i \
    -e "s/^name: (.*)\)$/name: \1, $n)/; t" \
    -e "s/^name: (.*)$/name: \1 ($n)/" \
    "$d/config.yaml"
  sed -E -i \
    -e "s/^slug: (.*)$/slug: \1-$n/" \
    -e "s#^(  terminal_folder: .*)/terminal\$#\1-$n/terminal#" \
    -e '/^  # The local apps folder/d' \
    -e '/^  - type: local_apps$/,/^    path: \/addons$/d' \
    "$d/config.yaml"
  grep -q "^slug: ${self}-$n\$" "$d/config.yaml" && ! grep -q 'local_apps' "$d/config.yaml" || return 1
  ( cd "$d" && find . -type f ! -name "$mark" -exec sha256sum {} + > "$mark" )
}

# put NAME: the copy is made beside its place first, so that there is never a half one; an older one is kept until the
# new one is in place.
put() {
  to=$(folder_of "$1") new="$apps/.${self}-$1.new" old="$apps/.${self}-$1.old"
  rm -rf "$new" "$old"
  if mkdir -p "$new" && make "$1" "$new" && { [ ! -e "$to" ] || mv "$to" "$old"; }; then
    if mv "$new" "$to"; then rm -rf "$old"; return 0; fi
    [ ! -e "$old" ] || mv "$old" "$to"
  fi
  rm -rf "$new"
  return 1
}

# installed SLUG: the installed version of a local app, or nothing.
installed() {
  [ -z "${NB_TEST_INSTALLED+x}" ] || { printf '%s' "$NB_TEST_INSTALLED"; return 0; }
  sock=$(cat /run/nestbox/ha-socket 2>/dev/null) || return 0
  curl -fsS --max-time 10 --unix-socket "$sock" "http://supervisor/addons/local_$1/info" 2>/dev/null \
    | jq -r '.data.version // empty' 2>/dev/null
}

# Each folder of an account of this app: <self>-<name>, a name of the form above, with a mark.
each() {
  for d in "$apps/${self}-"*; do
    n=${d##*/${self}-}
    printf '%s' "$n" | grep -qxE '[a-z0-9]{1,16}' && [ -f "$d/$mark" ] && printf '%s\n' "$n"
  done
}

case ${1:-} in
  check)
    first || { echo "Only the first Nestbox app adds accounts."; exit 1; }
    check "${2:-}" ;;
  place)
    first || { echo "Only the first Nestbox app adds accounts."; exit 1; }
    check "${2:-}" || exit 1
    put "$2" || { echo "The files of account \"$2\" could not be placed in $(folder_of "$2")."; exit 1; }
    echo "${self}-$2" ;;
  renew)
    first || exit 0
    each | while read -r n; do
      d=$(folder_of "$n") slug="${self}-$n"
      have=$(installed "$slug")
      # Not installed: an account being added, or one removed whose folder is kept. Nothing to renew.
      [ -n "$have" ] || continue
      is_older "$(version_in "$d")" "$own_version" || continue
      if ! unchanged "$d"; then
        echo "[nestbox] the app of account $n stays at $(version_in "$d"): files in $d were changed" >&2
      elif put "$n"; then
        echo "$slug $own_version"
      else
        echo "[nestbox] the files of account $n could not be renewed" >&2
      fi
    done ;;
  list)
    first || { echo '[]'; exit 0; }
    each | while read -r n; do
      d=$(folder_of "$n")
      files=changed; unchanged "$d" && files=unchanged
      jq -n -c --arg n "$n" --arg s "${self}-$n" --arg d "$d" --arg f "$files" --arg v "$(version_in "$d")" \
        '{name: $n, slug: $s, folder: $d, files: $f, version: $v}'
    done | jq -s -c '.' ;;
  overview)
    # The base of the slugs: a copy's slug is its first app's and -<account>. First apps: a slug that ends in _<base>
    # (from any repository) or is local_<base>; accounts' apps: local_<base>-<name>.
    base=$self; [ -z "$NB_ACCOUNT" ] || base=${self%-"$NB_ACCOUNT"}
    me=$(jq -r '.slug // empty' /run/nestbox/ha-self 2>/dev/null)
    sock=$(cat /run/nestbox/ha-socket 2>/dev/null)
    # Without the Supervisor's list nothing is known of any app, and none is to be called removed.
    said=; [ -z "$sock" ] || said=$(curl -fsS --max-time 10 --unix-socket "$sock" http://supervisor/addons 2>/dev/null)
    [ -n "$said" ] || { echo '[]'; exit 0; }
    known='[]'; first && known=$("$0" list 2>/dev/null || echo '[]')
    printf '%s' "$said" | jq -c --arg base "$base" --arg me "$me" --argjson known "$known" '
        [(.data.addons // .data.apps // [])[]
         | (.slug | capture("^local_" + $base + "-(?<n>[a-z0-9]{1,16})$").n // null) as $n
         | select($n != null or (.slug | endswith("_" + $base)) or .slug == "local_" + $base)
         | {name: ($n // ""), slug, version: (.version // ""), state: (.state // "unknown"),
            update: (.update_available // false), this: (.slug == $me), removed: false}] as $apps
        | ($apps | map(.slug)) as $installed
        | ($apps | map(.slug as $s | .files = ([$known[] | select("local_" + .slug == $s) | .files][0] // "none")))
          + [$known[] | select(("local_" + .slug) as $s | $installed | index($s) | not)
             | {name, slug: ("local_" + .slug), version, state: "removed", update: false, this: false, removed: true,
                files}]
        | sort_by(.name != "", .name)' ;;
  *) sed -n '2,15s/^# \{0,1\}//p' "$0" >&2; exit 2 ;;
esac

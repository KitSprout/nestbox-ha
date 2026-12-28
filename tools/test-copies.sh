#!/bin/bash
# Checks how the first app makes and renews the apps of further accounts (nestbox/rootfs/opt/nestbox/copies.sh) in a
# folder of its own: the app's files as its image carries them, and a stand-in for the local apps folder.
set -uo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
t=$(mktemp -d); trap 'rm -rf "$t"' EXIT
bad=0
ok() { echo "ok: $1"; }
no() { echo "FAIL: $1" >&2; bad=1; }
is() { if eval "$2"; then ok "$1"; else no "$1"; fi; }
mkdir -p "$t/src" "$t/addons"
cp -R "$root/nestbox/." "$t/src/"
printf 'NB_ACCOUNT=\nNB_DEFAULT_FOLDER=%s/share/nestbox/terminal\n' "$t" > "$t/env"
c() { NB_ENV="$t/env" NB_APP_SOURCE="$t/src" NB_LOCAL_APPS="$t/addons" bash "$root/nestbox/rootfs/opt/nestbox/copies.sh" "$@"; }

for n in "" User a_b "a/b" ../x a.b 12345678901234567 "$(printf 'lab\n/../x')" "lab
"; do
  is "the name \"$n\" is refused" '! c check "$n" >/dev/null'
done
for n in dev nestbox terminal folder usage status 3; do
  is "the reserved name $n is refused" '! c check "$n" >/dev/null'
done
is "a good name is taken" 'c check user >/dev/null'
mkdir -p "$t/share/nestbox/user"
is "a folder in the first app's own is no obstacle" 'c check user >/dev/null'
mkdir -p "$t/share/nestbox-user"
is "a name whose shared folder is there is refused" '! c check user >/dev/null'
rmdir "$t/share/nestbox-user"
is "the copy is placed" '[ "$(c place user)" = nestbox-user ]'
d=$t/addons/nestbox-user
is "its name" 'grep -qx "name: Nestbox (user)" "$d/config.yaml"'
is "the panel's title as the first app's" 'grep -qx "panel_title: Nestbox" "$d/config.yaml"'
is "its slug" 'grep -qx "slug: nestbox-user" "$d/config.yaml"'
is "its terminal folder" 'grep -qx "  terminal_folder: /share/nestbox-user/terminal" "$d/config.yaml"'
is "no local apps folder" '! grep -q "local_apps\|path: /addons" "$d/config.yaml"'
is "the same version" '[ "$(sed -n "s/^version: //p" "$d/config.yaml")" = "$(sed -n "s/^version: //p" "$t/src/config.yaml")" ]'
is "its account" '[ "$(cat "$d/rootfs/opt/nestbox/ACCOUNT")" = user ]'
# sums DIR: each file's sum and path, but those a copy changes.
sums() { (cd "$1" && find . -type f ! -name config.yaml ! -name ACCOUNT ! -name .from-the-app -exec sha256sum {} + | sort -k 2); }
is "everything else as the first app" '[ "$(sums "$t/src")" = "$(sums "$d")" ]'
is "a mark of its files" '(cd "$d" && sha256sum -c .from-the-app >/dev/null)'
is "the name is taken while its app is installed" '! NB_TEST_INSTALLED=1.0 c check user >/dev/null'
is "a second one is not placed over it" '! NB_TEST_INSTALLED=1.0 c place user >/dev/null'
is "after an install that failed it is placed again" '[ "$(NB_TEST_INSTALLED= c place user)" = nestbox-user ]'
cp "$d/DOCS.md" "$t/kept"; echo "# by hand" >> "$d/DOCS.md"
is "not over files changed by hand" '! NB_TEST_INSTALLED= c place user >/dev/null'
cp "$t/kept" "$d/DOCS.md"
is "without the Supervisor no app is called removed" '[ "$(c overview)" = "[]" ]'
is "listed, unchanged" '[ "$(c list | jq -r ".[0].name + \" \" + .[0].files")" = "user unchanged" ]'

# A trial copy (another slug and name) gives its own forms.
sed -i -e 's/^slug: nestbox$/slug: nestbox_dev/' -e 's/^name: Nestbox$/name: Nestbox (dev)/' \
  -e 's/^panel_title: Nestbox$/panel_title: Nestbox (dev)/' "$t/src/config.yaml"
is "an account of a trial copy is placed" '[ "$(c place home)" = nestbox_dev-home ]'
is "its name there" 'grep -qx "name: Nestbox (dev, home)" "$t/addons/nestbox_dev-home/config.yaml"'
is "the trial copy lists only its own" '[ "$(c list | jq -c "map(.name)")" = "[\"home\"]" ]'
sed -i -e 's/^slug: nestbox_dev$/slug: nestbox/' -e 's/^name: Nestbox (dev)$/name: Nestbox/' \
  -e 's/^panel_title: Nestbox (dev)$/panel_title: Nestbox/' "$t/src/config.yaml"

# Renewal: only an installed copy that is older and unchanged.
sed -i 's/^version: .*/version: "9.9.9"/' "$t/src/config.yaml"
is "not installed: not renewed" '[ -z "$(NB_TEST_INSTALLED= c renew)" ]'
is "installed and older: renewed" '[ "$(NB_TEST_INSTALLED=0.4.1 c renew)" = "nestbox-user 9.9.9" ]'
is "now at the new version" 'grep -qx "version: \"9.9.9\"" "$d/config.yaml" && [ "$(cat "$d/rootfs/opt/nestbox/ACCOUNT")" = user ]'
is "the same version: not renewed" '[ -z "$(NB_TEST_INSTALLED=9.9.9 c renew)" ]'
is "a newer one is not made older" '[ -z "$(NB_TEST_INSTALLED=10.0 c renew)" ]'
sed -i 's/^version: .*/version: "9.9.10"/' "$t/src/config.yaml"
echo "# by hand" >> "$d/DOCS.md"
is "changed by hand: not renewed" '[ -z "$(NB_TEST_INSTALLED=9.9.9 c renew 2>/dev/null)" ]'
is "listed as changed" '[ "$(c list | jq -r ".[0].files")" = changed ]'

printf 'NB_ACCOUNT=user\n' > "$t/env"
is "a copy adds no account" '! c place lab >/dev/null'
is "a copy lists none" '[ "$(c list)" = "[]" ]'

[ "$bad" = 0 ] && echo "copies: as expected"
exit "$bad"

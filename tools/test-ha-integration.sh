#!/bin/sh
# Checks how the app puts the integration into Home Assistant and renews it (nestbox/rootfs/opt/nestbox/ha-integration.sh).
# It runs here as a copy in a temporary folder, in which every place of the app's container and of Home Assistant is one in
# that folder; a place that is left is an error.
set -eu
src=$(cd "$(dirname "$0")/../nestbox/rootfs/opt/nestbox" && pwd)
t=$(mktemp -d); trap 'rm -rf "$t"' EXIT
app=$t/opt/nestbox
config=$t/config
there=$config/custom_components/nestbox
bad=0
mkdir -p "$app" "$t/run/nestbox" "$t/data"
echo 9.9.9 > "$app/VERSION"
cp -R "$src/integration" "$app/"
for f in env.sh ha-lib.sh ha-integration.sh; do
  sed -E "s#(^|[^A-Za-z0-9_.*-])/(opt|data|run|config|share)(/|\$|[^A-Za-z0-9_-])#\\1$t/\\2\\3#g" "$src/$f" > "$app/$f"
  if sed 's/#.*//' "$app/$f" | grep -v '^export PATH=' | sed "s#$t##g; s#^\\. ##" | grep -E '(^|[" =])/(etc|home|root|addons)/'; then
    echo "test-ha-integration: $f names a place that is not in the temporary folder"; exit 1
  fi
done
grep -q "^HA_MANIFEST=$t/config/" "$app/ha-lib.sh" && grep -q "new=$t/config/" "$app/ha-integration.sh" \
  || { echo "test-ha-integration: the places were not replaced"; exit 1; }

# begin: a Home Assistant without the integration. brings VERSION: what the image has.
begin() { rm -rf "$config" "$t/run/nestbox/ha"; mkdir -p "$config"; echo 2026.12.1 > "$config/.HA_VERSION"; brings 1.0.0; }
brings() {
  jq --arg v "$1" '.version = $v' "$src/integration/custom_components/nestbox/manifest.json" \
    > "$app/integration/custom_components/nestbox/manifest.json"
}
do_it() { code=0; out=$(sh "$app/ha-integration.sh" "$1" 2>&1) || code=$?; }
has() { [ "$(jq -r .version "$there/manifest.json" 2>/dev/null)" = "$1" ]; }
state_is() { [ "$(sh "$app/ha-integration.sh" state)" = "$1" ]; }
check() { what=$1; shift; "$@" || { echo "test-ha-integration: $what: not so: $*"; echo "$out" | sed 's/^/    /'; bad=1; }; }
says() { case $out in *"$1"*) ;; *) return 1 ;; esac; }
quiet() { [ -z "$out" ]; }
files_in() { ( cd "$1" && find . -type f ! -path '*/__pycache__/*' ! -name .from-the-app -exec sha256sum {} + ) | sort -k 2; }
whole() { [ -n "$(files_in "$there")" ] && [ "$(files_in "$there")" = "$(files_in "$app/integration/custom_components/nestbox")" ]; }
nothing_left() { [ -z "$(find "$config" -maxdepth 1 -name '.nestbox*')" ]; }

begin; out=
check "at first" state_is none
do_it renew
check "the app's start without it" quiet
check "the app's start without it" state_is none
do_it install
check "the installation" [ "$code" = 0 ]
check "the installation" says "is installed in"
check "the installation" whole
check "the installation" state_is restart
check "the installation" nothing_left
do_it install
check "a second one" [ "$code" = 1 ]
check "a second one" says "is there already"
do_it renew
check "the same version" quiet
rm "$t/run/nestbox/ha/not-loaded"
check "once it is loaded" state_is there

# What Home Assistant writes beside the files does not count.
mkdir -p "$there/__pycache__"; echo x > "$there/__pycache__/x.pyc"
brings 1.0.0.1; do_it renew
check "a newer one" has 1.0.0.1
check "a newer one" says "updated from 1.0.0 to 1.0.0.1"
check "a newer one" whole
check "a newer one" nothing_left
brings 1.0.0; do_it renew
check "an older one" has 1.0.0.1
check "an older one" quiet
brings 1.10.0; do_it renew
check "ten is above one" has 1.10.0

echo 2026.11.3 > "$config/.HA_VERSION"
brings 2.0.0; do_it renew
check "Home Assistant is too old" has 1.10.0
check "Home Assistant is too old" says "needs Home Assistant 2026.12.0"
rm -r "$there"; do_it install
check "Home Assistant is too old, the installation" [ "$code" = 1 ]
check "Home Assistant is too old, the installation" state_is none

begin; do_it install; echo "# mine" >> "$there/const.py"; brings 2.0.0; do_it renew
check "a file was changed" has 1.0.0
check "a file was changed" says "were changed or added"
begin; do_it install; echo '{}' > "$there/translations/de.json"; brings 2.0.0; do_it renew
check "a file was added" has 1.0.0
begin; mkdir -p "${there%/*}"; cp -R "$app/integration/custom_components/nestbox" "$there"; brings 2.0.0; do_it renew
check "one from elsewhere" has 1.0.0
do_it install
check "one from elsewhere" [ "$code" = 1 ]
begin; do_it install; rm -r "$there"; brings 2.0.0; do_it renew
check "the user removed it" state_is none

# When it does not work, what was there stays.
begin; do_it install; brings 2.0.0; mkdir "$t/bin"
cat > "$t/bin/mv" <<STANDIN
#!/bin/sh
case "\$1" in *.new) exit 1 ;; esac
PATH=$PATH exec mv "\$@"
STANDIN
chmod 755 "$t/bin/mv"; cp "$app/env.sh" "$t/env.kept"; echo "export PATH=$t/bin:\$PATH" >> "$app/env.sh"
do_it renew; cp "$t/env.kept" "$app/env.sh"
check "the new one cannot be put there" has 1.0.0
check "the new one cannot be put there" says "could not be updated"
check "the new one cannot be put there" nothing_left
begin; do_it install; brings 2.0.0; rm -r "$app/integration/custom_components/nestbox"; do_it renew
check "the image has none" has 1.0.0
cp -R "$src/integration/custom_components/nestbox" "$app/integration/custom_components/"
begin; echo "no folder" > "${there%/*}"; do_it install
check "it cannot be put there" [ "$code" = 1 ]
check "it cannot be put there" says "could not be copied"
check "it cannot be put there" nothing_left

[ "$bad" = 0 ] && echo "ha-integration: as expected"
exit "$bad"

#!/bin/sh
# Copy the app into Home Assistant's local apps folder; the Supervisor builds it there.
#   sync-local.sh            nestbox/ -> /addons/nestbox        (slug nestbox)
#   sync-local.sh --trial    nestbox/ -> /addons/nestbox_fresh  (slug nestbox_fresh, own data,
#                            host name ha-fresh, boot manual)
# Then raise version in config.yaml (or reinstall) and reload the app store.
set -eu
root=$(cd "$(dirname "$0")/.." && pwd)
case ${1:-} in
  "") dest=/addons/nestbox ;;
  --trial) dest=/addons/nestbox_fresh ;;
  *) echo "sync-local.sh: unknown option $1" >&2; exit 1 ;;
esac
rm -rf "$dest.new"; mkdir -p "$dest.new"
cp -R "$root/nestbox/." "$dest.new/"
if [ "${1:-}" = --trial ]; then
  sed -i -e 's/^name: Nestbox$/name: Nestbox (trial)/' -e 's/^slug: nestbox$/slug: nestbox_fresh/' \
    -e 's/^panel_title: Nestbox$/panel_title: Nestbox trial/' -e 's/^boot: auto$/boot: manual/' \
    -e 's/^  host_name: ha$/  host_name: ha-fresh/' "$dest.new/config.yaml"
  grep -q "^slug: nestbox_fresh$" "$dest.new/config.yaml"
fi
rm -rf "$dest.old"; [ -d "$dest" ] && mv "$dest" "$dest.old"
mv "$dest.new" "$dest"; rm -rf "$dest.old"
echo "synced to $dest"

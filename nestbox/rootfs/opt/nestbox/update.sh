#!/bin/sh
# After an app update: the keeper starts on the installed (old) Nestbox; when the image brings another
# version, its install runs here without a terminal (it asks nothing while the sign-in is valid): it places
# the new program, relinks bin/nestbox and restarts the keeper on it. An install that fails leaves a mark:
# the panel's next window finishes the update, or else the app's next start.
. /opt/nestbox/env.sh
nb_installed || exit 0
v=$(nb_installed_version)
[ "$v" != "$NB_IMAGE_VERSION" ] || [ -e "$NB_UNFINISHED" ] || exit 0
mkdir -p "$NB_ADDON_STATE" /run/nestbox
: > "$NB_UNFINISHED"
: > "$NB_UPDATING"
(
  if [ "$v" = "$NB_IMAGE_VERSION" ]; then
    echo "[nestbox] finishing the update to Nestbox $NB_IMAGE_VERSION"
  else
    echo "[nestbox] updating Nestbox $v -> $NB_IMAGE_VERSION"
  fi
  { /usr/local/bin/nestbox install </dev/null 2>&1 && rm -f "$NB_UNFINISHED"; } | sed 's/^/[nestbox] install: /'
  rm -f "$NB_UPDATING"
  if [ -e "$NB_UNFINISHED" ]; then
    echo "[nestbox] the update did not finish; open the Nestbox panel to finish it (sign in again if asked)"
  else
    echo "[nestbox] now on Nestbox $NB_IMAGE_VERSION"
  fi
) &
exit 0

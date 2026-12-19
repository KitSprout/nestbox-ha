#!/bin/sh
# After an app update: the keeper starts on the installed (old) Nestbox; when the image brings another
# version, its install runs here without a terminal (it asks nothing while the sign-in is valid): it places
# the new program, relinks bin/nestbox and restarts the keeper on it. On failure the panel retries.
. /opt/nestbox/env.sh
nb_installed || exit 0
v=$(nb_installed_version)
[ "$v" = "$NB_IMAGE_VERSION" ] && exit 0
(
  echo "[nestbox] updating Nestbox $v -> $NB_IMAGE_VERSION"
  if /usr/local/bin/nestbox install </dev/null 2>&1 | sed 's/^/[nestbox] install: /'; [ "$(nb_installed_version)" = "$NB_IMAGE_VERSION" ]; then
    echo "[nestbox] now on Nestbox $NB_IMAGE_VERSION"
  else
    echo "[nestbox] the update did not finish; open the Nestbox panel to finish it (sign in again if asked)"
  fi
) &
exit 0

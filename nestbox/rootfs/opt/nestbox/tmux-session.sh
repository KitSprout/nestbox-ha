#!/bin/sh
# ttyd's program: attach to the one panel session, creating it on first use (no Claude runs while nobody has the panel open).
. /opt/nestbox/env.sh
cd "$HOME"
# The installed nestbox version (the image's before the first setup), shown at the left of the status line.
v=$(nb_installed_version); [ -n "$v" ] || v=$NB_IMAGE_VERSION
exec tmux -u -f /etc/nestbox/tmux.conf new-session -A -s nestbox \; set -g @nb_version "$v"

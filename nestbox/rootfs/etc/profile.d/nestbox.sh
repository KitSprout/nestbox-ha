# The panel's shell is a login shell, and Alpine's /etc/profile resets PATH before it reads this folder:
# put back the app's folders (env.sh) so that `claude` and `nestbox` work there.
for d in /data/home/.local/bin /data/nestbox/bin /opt/nestbox/bin; do
  case ":$PATH:" in *":$d:"*) ;; *) PATH="$d:$PATH" ;; esac
done
export PATH
unset d

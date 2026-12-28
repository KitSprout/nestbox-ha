#!/bin/bash
# Nestbox's state on one page (panel-overview.jq), over the panel (tmux.conf). It is a menu of tmux, each line an entry that
# does nothing but for the folders, as a click anywhere closes a menu. Where a menu cannot show it, on a low or narrow page, it is a window as
# large as the page, which closes at any key or a click.
#   panel-show.bash <client> <its width> <its height>
#   panel-show.bash --view <file>      in that window; what was clicked goes into <file>
. /opt/nestbox/env.sh

if [ "$1" = --view ]; then
  mapfile -t lines < "$2"; : > "$2"
  rows=$(stty size | cut -d' ' -f1) shown=0
  # The pointer's clicks come as keys do; the cursor is hidden.
  printf '\033[?25l\033[?1000h\033[?1006h'
  while [ "$shown" -lt "${#lines[@]}" ]; do
    printf '\033[2J\033[H'
    page=("${lines[@]:shown:rows - 1}")
    printf ' %s\n' "${page[@]%%$'\x1f'*}"
    shown=$((shown + rows - 1))
    [ "$shown" -ge "${#lines[@]}" ] || printf '\033[%d;1H\033[2m Any key or a click: more\033[0m' "$rows"
    while IFS= read -rsn1 key; do
      [ "$key" = $'\033' ] || break
      seq=
      while IFS= read -rsn1 -t 0.05 c; do seq+=$c; case $seq in '['*[A-Za-z~]) break ;; esac; done
      # Only the press of a button counts, not its release (of the click that opened this) nor the wheel.
      case $seq in
        '[<'[012]';'*M)
          row=${seq##*;} row=${row%M} line=${page[row - 1]-}
          case $line in *$'\x1f'*) printf '%s\n' "${line##*$'\x1f'}" > "$2"; exit 0 ;; esac
          break ;;
        '[<'*) ;; *) break ;; esac
    done || break
  done
  exit 0
fi

# Set command to that of tmux for what was or can be clicked.
command_for() {
  case $1 in
    add) command="new-window -n add '/opt/nestbox/panel-do.bash add'" ;;
    'folder '*) command="run-shell -b '/opt/nestbox/panel-folders.bash one $client ${1#folder }'" ;;
  esac
}

client=$1 columns=$2 width=$2 height=$3
[ "$width" -le 76 ] || width=76
if nb_installed; then
  # Asked at once, as each question takes a moment.
  answers=$(mktemp -d /run/nestbox/ask.XXXXXX) || exit 0
  ask() { timeout 10 nestbox "$@" --json 2>/dev/null | jq -c 'select(type == "object")' > "$answers/$1" 2>/dev/null; }
  ask status & ask sessions & ask changes & ask usage history --limit 1 & wait
  status=$(jq -c 'select(.folders | type == "array")' "$answers/status")
  sessions=$(cat "$answers/sessions") changes=$(cat "$answers/changes") usage=$(cat "$answers/usage")
  rm -r "$answers"
  text=$(jq -rn --argjson st "${status:-null}" --argjson se "${sessions:-null}" \
    --argjson ch "${changes:-null}" --argjson us "${usage:-null}" --argjson now "$(date +%s)" --argjson width "$((width - 2))" \
    -f /opt/nestbox/panel-overview.jq 2>/dev/null)
else
  text='Nestbox is not set up yet: open a new window.'
fi
text=${text:-Nestbox gave no answer that can be shown.}
# tmux opens no menu that is higher than the page, and marks each entry as cut whose text, its styles and all, has more
# bytes than the page has columns.
bytes() { local LC_ALL=C; count=${#1}; }
fits=1 entries=()
# tmux's own styles for the terminal's, after every # of the text is made a plain one.
mapfile -t styled < <(printf '%s\n' "$text" | sed -E 's/#/##/g; s/\x1b\[1m/#[bold]/g; s/\x1b\[2m/#[dim]/g
  s/\x1b\[38;5;([0-9]+)m/#[fg=colour\1]/g; s/\x1b\[38;2;217;112;58m/#[fg=#d9703a]/g; s/\x1b\[0m/#[default]/g')
[ $((${#styled[@]} + 4)) -le "$height" ] || fits=
for line in "${styled[@]}"; do
  command=
  case $line in *$'\x1f'*) command_for "${line##*$'\x1f'}"; line=${line%%$'\x1f'*} ;; esac
  bytes "$line"; [ "$count" -le $((columns - 8)) ] || fits=
  entries+=(" $line " '' "$command")
done
if [ -n "$fits" ]; then
  tmux display-menu -c "$client" -M -O -x C -y C -H bg=colour237,fg=terminal "${entries[@]}"
  exit 0
fi
file=$(mktemp /run/nestbox/show.XXXXXX) || exit 0
printf '%s\n' "$text" > "$file"
tmux display-popup -c "$client" -E -B -x 0 -y 0 -w 100% -h 100% "/opt/nestbox/panel-show.bash --view $file"
click=$(cat "$file"); rm -f "$file"
[ -z "$click" ] || { command_for "$click"; eval "tmux $command"; }

#!/bin/bash
# Nestbox's state in a box over the panel (panel-overview.jq; tmux.conf). It is a menu of tmux, each line an entry that does
# nothing but for the folders, as a click anywhere closes a menu. A menu cannot be higher than the page: on a low one it
# is a window of tmux that looks the same, and closes at q, and after its last page at any key or a click in it.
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
    # The last line of the box tells that there is more, or is the last one of the page.
    room=$rows; [ $((${#lines[@]} - shown)) -le "$rows" ] || room=$((rows - 1))
    page=("${lines[@]:shown:room}")
    # Without a line break at the end, which would move the page up.
    text=$(printf ' %s\n' "${page[@]%%$'\x1f'*}"); printf '%s' "$text"
    shown=$((shown + room))
    [ "$room" = "$rows" ] || printf '\033[%d;1H\033[2m Any key or a click: more\033[0m' "$rows"
    while IFS= read -rsn1 key; do
      [ "$key" != q ] || exit 0
      [ "$key" = $'\033' ] || break
      seq=
      while IFS= read -rsn1 -t 0.05 c; do seq+=$c; case $seq in '['*[A-Za-z~]) break ;; esac; done
      # Only the press of a button counts, not its release (of the click that opened this) nor the wheel.
      case $seq in
        '[<'[012]';'*M)
          row=${seq##*;} row=${row%M} line=${page[row - 1]-}
          # The release is waited for: it would go to the menu that comes next, or to what is below.
          while IFS= read -rsn1 -t 2 c; do [ "$c" != m ] || break; done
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
    integration) command="new-window -n integration '/opt/nestbox/panel-do.bash integration'" ;;
    'folder '*) command="run-shell -b '/opt/nestbox/panel-folders.bash one $client ${1#folder }'" ;;
  esac
}

# width is what a line may take: the page without what a menu needs at the sides.
nb_click
client=$1 columns=$2 width=$(($2 - 7)) height=$3
[ "$width" -le 74 ] || width=74
if nb_installed; then
  # Asked at once, as each question takes a moment.
  answers=$(mktemp -d /run/nestbox/ask.XXXXXX) || exit 0
  ask() { nb_ask 10 "$@" > "$answers/$1"; }
  ask status & ask sessions & ask changes & ask usage history --limit 1 & wait
  status=$(cat "$answers/status") sessions=$(cat "$answers/sessions") changes=$(cat "$answers/changes") usage=$(cat "$answers/usage")
  rm -r "$answers"
  text=$(jq -rn --argjson st "${status:-null}" --argjson se "${sessions:-null}" \
    --argjson ch "${changes:-null}" --argjson us "${usage:-null}" --argjson now "$(date +%s)" --argjson width "$width" \
    --arg ha "$(/opt/nestbox/ha-integration.sh state)" --argjson acc "$(/opt/nestbox/copies.sh overview 2>/dev/null || echo '[]')" \
    -f /opt/nestbox/panel-overview.jq 2>/dev/null)
else
  text='Nestbox is not set up yet: open a new window.'
fi
text=${text:-Nestbox gave no answer that can be shown.}
# tmux marks an entry as cut, by a > at its end, when its text has more bytes than there are columns, styles and all, also
# when all of it can be seen. That > is hidden, as jq has cut the text already.
bytes() { local LC_ALL=C; count=${#1}; }
entries=()
# tmux's own styles for the terminal's, after every # of the text is made a plain one.
mapfile -t styled < <(printf '%s\n' "$text" | sed -E 's/#/##/g; s/\x1b\[1m/#[bold]/g; s/\x1b\[2m/#[dim]/g
  s/\x1b\[38;5;([0-9]+)m/#[fg=colour\1]/g; s/\x1b\[38;2;217;112;58m/#[fg=#d9703a]/g; s/\x1b\[0m/#[default]/g; s/#\[default\]($|\x1f)/\1/')
for line in "${styled[@]}"; do
  command=
  case $line in *$'\x1f'*) command_for "${line##*$'\x1f'}"; line=${line%%$'\x1f'*} ;; esac
  bytes "$line"
  if [ "$count" -le $((columns - 6)) ]; then line+=' '; else line+='#[hidden]'; fi
  entries+=(" $line" '' "$command")
done
# tmux opens no menu that is higher than the page, its border of two lines included.
if [ $((${#styled[@]} + 2)) -le "$height" ]; then
  nb_released
  tmux display-menu -c "$client" -M -O -x C -y C -H bg=colour237,fg=terminal "${entries[@]}"
  exit 0
fi
file=$(mktemp /run/nestbox/show.XXXXXX) || exit 0
printf '%s\n' "$text" > "$file"
# As large as the text with its border, and at most the page.
wide=$(printf '%s\n' "$text" | sed -E 's/\x1b\[[0-9;]*m//g; s/\x1f.*//' | jq -Rn '[inputs
  | [explode[] | if . >= 4352 and (. < 8192 or . >= 11904) then 2 else 1 end] | add // 0] | max + 4')
high=$((${#styled[@]} + 2))
[ "$wide" -le "$columns" ] || wide=$columns
[ "$high" -le "$height" ] || high=$height
tmux display-popup -c "$client" -E -x C -y C -w "$wide" -h "$high" "/opt/nestbox/panel-show.bash --view $file"
click=$(cat "$file"); rm -f "$file"
[ -z "$click" ] || { command_for "$click"; eval "tmux $command"; }

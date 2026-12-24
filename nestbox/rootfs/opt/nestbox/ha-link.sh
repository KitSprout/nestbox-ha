# The app and an integration in Home Assistant (sourced after ha-lib.sh; only defines functions): the app gives it
# Nestbox's state, and the answer says who writes the entities.

# ha_push FILE [SECONDS]: gives the data in the file; prints the HTTP code, or 000 when no whole answer came in time
# (15 s). The answer's body is left in $HA_DIR/push.body.
ha_push() {
  : > "$HA_DIR/push.body"
  if c=$(curl -sS --max-time "${2:-15}" --unix-socket "$HA_SOCK" -X POST -H 'Content-Type: application/json' \
      --data-binary "@$1" -o "$HA_DIR/push.body" -w '%{http_code}' \
      http://supervisor/core/api/nestbox/state 2>/dev/null); then
    echo "$c"
  else
    echo 000
  fi
}

# ha_mode CODE CORE_STATE AGAIN: who writes the entities after that answer.
#   handed  the integration has them, or does not want them written: another app's entry (409), a form of the data it
#           does not know (426)
#   own     no integration has an entry for them: the app. Only when the answer before was also 404 (AGAIN is 1) and
#           Home Assistant is RUNNING (CORE_STATE, the state in its config): while it starts, an integration that is
#           about to load answers 404 as well.
#   hold    not known: nobody this time. It loads (503), or the answer is an error or none, which may mean that it is
#           taking the entities over just now.
ha_mode() {
  case $1 in
    200|409|426) echo handed ;;
    404) if [ "$2" = RUNNING ] && [ "$3" = 1 ]; then echo own; else echo hold; fi ;;
    *) echo hold ;;
  esac
}

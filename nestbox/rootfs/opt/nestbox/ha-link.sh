# The app and an integration in Home Assistant (sourced after ha-lib.sh; only defines functions): the app gives it
# Nestbox's state, and the answer says who writes the entities and whether the integration still has to be set up.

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

# ha_announce CODE: Home Assistant shows a card that offers the integration's setup for this app, by a discovery message
# of the Supervisor, while the integration is installed and has no entry (CODE 404; empty while that is not decided).
# It is sent once. When the integration has an entry for this app (200) or is no longer installed, it is taken back.
# The Supervisor keeps the message over a restart of the app and an update, and drops it when the app is uninstalled;
# the same message sent again stays one message.
announced=
ha_announce() {
  if [ "$1" = 404 ] && [ -e "$HA_MANIFEST" ]; then
    [ -z "$announced" ] || [ -e "$HA_NOT_LOADED" ] || return 0
    # An integration whose files came after Home Assistant's start is unknown to it: the message would only be an error
    # in its log.
    known=$(ha_api GET /config/config_entries/flow_handlers 2>/dev/null | jq 'index("nestbox") != null' 2>/dev/null)
    [ "$known" != false ] || touch "$HA_NOT_LOADED"
    [ "$known" = true ] || return 0
    rm -f "$HA_NOT_LOADED"
    [ -z "$announced" ] || return 0
    c=$(jq -c '{service: "nestbox", config: {slug}}' "$NB_SELF" \
      | curl -sS --max-time 5 --unix-socket "$HA_SOCK" -X POST -H 'Content-Type: application/json' --data-binary @- \
          -o "$HA_DIR/offer.body" -w '%{http_code}' http://supervisor/discovery 2>/dev/null) || return 0
    case $c in
      200)
        jq -r '.data.uuid | strings' "$HA_DIR/offer.body" > "$HA_OFFER"
        announced=1
        echo "[nestbox] ha-bridge: no entry of the integration is enabled: Home Assistant is asked to offer its setup" ;;
      4??)
        announced=1
        echo "[nestbox] ha-bridge: the Supervisor did not take the offer of the integration's setup ($c)" ;;
    esac
  elif [ "$1" = 200 ] || [ ! -e "$HA_MANIFEST" ]; then
    announced=
    [ -e "$HA_MANIFEST" ] || rm -f "$HA_NOT_LOADED"
    [ -s "$HA_OFFER" ] || return 0
    c=$(curl -sS --max-time 5 --unix-socket "$HA_SOCK" -X DELETE -o /dev/null -w '%{http_code}' \
      "http://supervisor/discovery/$(cat "$HA_OFFER")" 2>/dev/null) || return 0
    # A message the Supervisor does not have (4..) is gone as well: /data may come from a backup.
    case $c in 200|4??) rm -f "$HA_OFFER" ;; esac
  fi
}

# ha_actions FILE: the actions Home Assistant may ask for, as a JSON list, from the answer of `nestbox settings --json`:
# all of them while Nestbox lets programs on this host act without a terminal (its setting actions.unattended), else none,
# as for a Nestbox without that setting.
ha_actions() {
  jq -c 'if any(.nestbox[]?; .key == "actions.unattended" and (.value | tostring) == "true" and (.note // "") == "")
    then ["restart_folder", "check_update", "backup_now"] else [] end' "$1" 2>/dev/null | grep . || echo '[]'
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

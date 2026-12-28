"""Constants of the Nestbox integration."""

import logging

DOMAIN = "nestbox"
CONF_SLUG = "slug"
# An option of the entry: whether states show the titles of sessions.
CONF_SESSION_TITLES = "session_titles"
# An option of an account's entry: whether the sidebar shows the account.
CONF_SIDEBAR_ACCOUNT = "sidebar_account"
# The fields of the setup of a new account.
CONF_ACCOUNT = "account"
CONF_UNDERSTOOD = "understood"

# The events of Home Assistant by which the app is asked for a run, and answers it.
EVENT_RUN = "nestbox_run"
EVENT_RUN_DONE = "nestbox_run_done"
# The same for what its buttons do.
EVENT_ACTION = "nestbox_action"
EVENT_ACTION_DONE = "nestbox_action_done"
# Has an app send its data at once; what it is asked for comes in the answer to them.
EVENT_POKE = "nestbox_poke"

# The name of a first app and of its entities' names; an account's app is "Nestbox (user)"
# (of a trial copy "Nestbox (dev)": "Nestbox (dev, user)"), as the app's ha-entities.jq.
NAME = "Nestbox"
# The start of the object ids of an app's entities; an app of a further account adds its
# name and "_" (the app writes its own states with the same ids, ha-entities.jq).
ID_PREFIX = "nestbox_"

# Further Claude accounts: each has an app of its own that the first app made, a local
# app whose slug is COPY_START and the account's name (the app's copies.sh).
COPY_START = "local_nestbox-"
ACCOUNT_NAME = r"[a-z0-9]{1,16}"
# The first app's shared folder; an account's own is beside it, with "-" and its name added
# (as NB_DEFAULT_FOLDER in the app's env.sh).
SHARE_FOLDER = "/share/nestbox"
# Names no account may have, as in the app's copies.sh: what ids and folders of an app and
# a trial copy of it use, and the numbers of copies in a repository.
RESERVED_NAMES = frozenset(
    [
        "dev",
        "nestbox",
        "terminal",
        "entry",
        "status",
        "login",
        "events",
        "sessions",
        "run",
        "folder",
        "usage",
        "memory",
        "reset",
        "last",
        "claude",
        "pending",
        "messages",
        "backup",
        "restart",
        "check",
        "update",
        "button",
        "event",
        "sensor",
        "2",
        "3",
        "4",
        "5",
    ]
)

# The form of the data the app sends, and of the answers it gets.
PROTOCOL = 1

# The oldest app this integration works with in full. An older one asks the user to
# update it. The app names the oldest integration in the same way, in its data.
MIN_APP = "0.4.1.2"

# Seconds after which data are no longer current; the app sends them every 30.
SILENCE_LIMIT = 180

# While an app sends nothing the Supervisor is asked for its state every LOOK_EVERY
# seconds. A state that lasts APP_LIMIT seconds is reported.
LOOK_EVERY = 60
APP_LIMIT = 600

LOGGER = logging.getLogger(__package__)

"""Constants of the Nestbox integration."""

import logging

DOMAIN = "nestbox"
CONF_SLUG = "slug"
# An option of the entry: whether states show the titles of sessions.
CONF_SESSION_TITLES = "session_titles"

# The events of Home Assistant by which the app is asked for a run, and answers it.
EVENT_RUN = "nestbox_run"
EVENT_RUN_DONE = "nestbox_run_done"
# The same for what its buttons do.
EVENT_ACTION = "nestbox_action"
EVENT_ACTION_DONE = "nestbox_action_done"

# The form of the data the app sends, and of the answers it gets.
PROTOCOL = 1

# The oldest app this integration works with in full. An older one asks the user to
# update it. The app names the oldest integration in the same way, in its data.
MIN_APP = "0.4.1"

# Seconds after which data are no longer current; the app sends them every 30.
SILENCE_LIMIT = 180

# While an app sends nothing the Supervisor is asked for its state every LOOK_EVERY
# seconds. A state that lasts APP_LIMIT seconds is reported.
LOOK_EVERY = 60
APP_LIMIT = 600

LOGGER = logging.getLogger(__package__)

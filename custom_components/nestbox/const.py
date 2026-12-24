"""Constants of the Nestbox integration."""

import logging

DOMAIN = "nestbox"
CONF_SLUG = "slug"
# An option of the entry: whether states show the titles of sessions.
CONF_SESSION_TITLES = "session_titles"

# The event of Home Assistant by which the app answers a run.
EVENT_RUN_DONE = "nestbox_run_done"

# The form of the data the app sends, and of the answers it gets.
PROTOCOL = 1

# Seconds after which data are no longer current; the app sends them every 30.
SILENCE_LIMIT = 180

LOGGER = logging.getLogger(__package__)

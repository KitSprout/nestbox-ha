"""Constants of the Nestbox integration."""

import logging

DOMAIN = "nestbox"
CONF_SLUG = "slug"

# The form of the data the app sends, and of the answers it gets.
PROTOCOL = 1

# Seconds after which data are no longer current; the app sends them every 30.
SILENCE_LIMIT = 180

LOGGER = logging.getLogger(__package__)

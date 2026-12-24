"""What one Nestbox app is and says, for the entities that show it."""

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

type NestboxConfigEntry = ConfigEntry[NestboxHub]


class NestboxHub:
    """The app of one entry."""

    def __init__(self, hass: HomeAssistant, entry: NestboxConfigEntry) -> None:
        """Start without data: the app sends it."""
        self.hass = hass
        self.entry = entry

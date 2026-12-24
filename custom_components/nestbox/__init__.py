"""The Nestbox integration."""

from homeassistant.core import HomeAssistant

from .hub import NestboxConfigEntry, NestboxHub


async def async_setup_entry(hass: HomeAssistant, entry: NestboxConfigEntry) -> bool:
    """Set up the app of an entry."""
    entry.runtime_data = NestboxHub(hass, entry)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: NestboxConfigEntry) -> bool:
    """Unload the app of an entry."""
    return True

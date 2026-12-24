"""The Nestbox integration."""

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType

from .const import DOMAIN
from .http import NestboxStateView
from .hub import NestboxConfigEntry, NestboxHub, known_store

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

PLATFORMS = [Platform.EVENT, Platform.SENSOR]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Set up what all entries share: the view the apps send their data to."""
    hass.http.register_view(NestboxStateView)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: NestboxConfigEntry) -> bool:
    """Set up the app of an entry."""
    hub = entry.runtime_data = NestboxHub(hass, entry)
    await hub.async_open()
    entry.async_on_unload(hub.async_close)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: NestboxConfigEntry) -> bool:
    """Unload the app of an entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: NestboxConfigEntry) -> None:
    """Forget what was known of the app."""
    await known_store(hass, entry.entry_id).async_remove()

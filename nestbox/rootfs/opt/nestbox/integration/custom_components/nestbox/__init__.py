"""The Nestbox integration."""

from functools import partial

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType

from .accounts import async_watch
from .const import DOMAIN, EVENT_POKE
from .http import NestboxStateView
from .hub import NestboxConfigEntry, NestboxHub, known_store
from .services import async_offer_folders, async_setup_services
from .sidebar import async_name_panel

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

PLATFORMS = [Platform.BUTTON, Platform.EVENT, Platform.SENSOR]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Set up what all entries share: the view the apps send data to, the actions."""
    hass.http.register_view(NestboxStateView)
    await async_setup_services(hass)
    async_watch(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: NestboxConfigEntry) -> bool:
    """Set up the app of an entry."""
    hub = entry.runtime_data = NestboxHub(hass, entry)
    await hub.async_open()
    entry.async_on_unload(hub.async_close)
    entry.async_on_unload(hub.async_add_listener(partial(async_offer_folders, hass)))
    async_name_panel(hass, entry)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    # The app sends every 30 seconds; after a reload, as when an option is saved, the
    # entities would be unavailable for as long.
    hass.bus.async_fire(EVENT_POKE, {"app": hub.slug})
    return True


async def async_unload_entry(hass: HomeAssistant, entry: NestboxConfigEntry) -> bool:
    """Unload the app of an entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: NestboxConfigEntry) -> None:
    """Forget what was known of the app."""
    await known_store(hass, entry.entry_id).async_remove()

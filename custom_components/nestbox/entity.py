"""The base of Nestbox's entities."""

from typing import TYPE_CHECKING, override

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity import Entity

from .const import DOMAIN

if TYPE_CHECKING:
    from .hub import NestboxHub
    from .models import EntityRef
    from .takeover import IdWish


# The entities each folder and each usage limit has, by their keys. They go with it.
FOLDER_KEYS = ("folder", "memory", "restart")
LIMIT_KEYS = ("usage", "reset")


def limit_name(kind: str | None, scope: str | None) -> str:
    """Return what tells a usage limit apart in the unique ids of its entities."""
    return "_".join(filter(None, (kind, scope)))


def unique_id(slug: str, key: str, folder: str | None = None) -> str:
    """Return the unique id of an entity; a folder counts by its name as it is."""
    return f"{slug}_{key}" if folder is None else f"{slug}_{key}_{folder}"


def folder_end(ref: EntityRef, id_start: str) -> str:
    """Return the folder's part of the id the app uses for its sensor."""
    return ref.entity_id.removeprefix(f"sensor.{id_start}").removeprefix("folder_")


class NestboxEntity(Entity):
    """An entity of an app, which shows the hub's newest data.

    The answer to the app waits for `added`: it is done when Home Assistant has added
    the entity or turned it down; `refused` tells which.
    """

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(
        self, hub: NestboxHub, key: str, folder: str | None = None, *, asked_id: str
    ) -> None:
        """Make the entity `key`, of a folder if one is named, for the id `asked_id`."""
        self.hub = hub
        self.folder = folder
        self.asked_id = asked_id
        self.id_wish: IdWish | None = None
        self.added = hub.hass.loop.create_future()
        self.refused = False
        self._attr_unique_id = unique_id(hub.slug, key, folder)
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, hub.slug)},
            name=hub.entry.title,
            # Without a model, Home Assistant shows the manufacturer in its place.
            model="Nestbox",
            manufacturer="KitSprout",
            entry_type=DeviceEntryType.SERVICE,
            configuration_url=f"homeassistant://app/{hub.slug}",
        )

    @property
    @override
    def available(self) -> bool:
        """Return whether the app's data are there and current."""
        return self.hub.available

    @override
    async def async_added_to_hass(self) -> None:
        """Follow the hub's data."""
        self.async_on_remove(self.hub.async_add_listener(self.async_write_ha_state))
        self._settle()

    @override
    async def async_will_remove_from_hass(self) -> None:
        """Let the hub make the entity anew when the app's data ask for it."""
        self.hub.async_forget(self)

    @override
    def async_entity_id_changed(self, old_entity_id: str) -> None:
        """Take a new id in place; nothing here depends on the id."""

    @override
    def add_to_platform_abort(self) -> None:
        """Note a refusal; an entity that is disabled is none."""
        if self.registry_entry is None or not self.registry_entry.disabled:
            self.refused = True
        self._settle()
        super().add_to_platform_abort()

    def _settle(self) -> None:
        """Let the answer to the app go on; both ways may be gone after each other."""
        if not self.added.done():
            self.added.set_result(None)

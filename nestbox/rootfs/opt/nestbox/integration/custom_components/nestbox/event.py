"""The events: what happened in Nestbox, for automations to start from."""

from dataclasses import replace
from functools import partial
from typing import override

from homeassistant.components.event import (
    EventEntity,
    EventEntityDescription,
    EventExtraStoredData,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .differ import (
    ATTENTION,
    CLOSED,
    FINISHED,
    OPENED,
    RUN_ENDS,
    RUN_FINISHED,
    SESSION,
    WAITING,
    Occurrence,
)
from .entity import NestboxEntity, unique_id
from .hub import NestboxConfigEntry, NestboxHub

PARALLEL_UPDATES = 0

EVENTS = (
    EventEntityDescription(key=ATTENTION, event_types=[OPENED, CLOSED]),
    EventEntityDescription(key=SESSION, event_types=[WAITING, FINISHED]),
    EventEntityDescription(key=RUN_FINISHED, event_types=list(RUN_ENDS)),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: NestboxConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Have the events from the app's first data on."""
    hub = entry.runtime_data
    hub.async_add_platform(
        lambda _: {
            unique_id(hub.slug, description.key): partial(
                NestboxEvent, hub, description
            )
            for description in EVENTS
        },
        async_add_entities,
    )


class NestboxEvent(NestboxEntity, EventEntity):
    """An event entity, which the hub tells what happened."""

    def __init__(self, hub: NestboxHub, description: EventEntityDescription) -> None:
        """Make the entity of the description."""
        key = description.key
        super().__init__(hub, key, asked_id=f"event.{hub.id_start}{key}")
        self.entity_description = description
        self._attr_translation_key = key

    @property
    @override
    def available(self) -> bool:
        """Return whether what the events come from is read now."""
        data = self.hub.data
        return super().available and (
            self.entity_description.key == RUN_FINISHED
            or (data is not None and data.status is not None)
        )

    @override
    async def async_get_last_event_data(self) -> EventExtraStoredData | None:
        """Return the last event of before, without a title the user hides now."""
        last = await super().async_get_last_event_data()
        if (
            last is None
            or self.hub.shows_titles
            or "title" not in (attributes := last.last_event_attributes or {})
        ):
            return last
        return replace(last, last_event_attributes=attributes | {"title": None})

    @override
    async def async_added_to_hass(self) -> None:
        """Listen for what happens."""
        self.async_on_remove(
            self.hub.async_report_to(self.entity_description.key, self._async_report)
        )
        await super().async_added_to_hass()

    @override
    def async_entity_id_changed(self, old_entity_id: str) -> None:
        """Take a new id in place: Home Assistant asks each class that adds itself."""

    @callback
    def _async_report(self, occurrence: Occurrence) -> None:
        """Write one occurrence as a state of its own."""
        self._trigger_event(occurrence.type, occurrence.attributes)
        self.async_write_ha_state()

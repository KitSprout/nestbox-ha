"""What one Nestbox app sent, for the entities that show it."""

from collections.abc import Callable, Mapping

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import CONF_SLUG
from .entity import NestboxEntity
from .models import Payload
from .takeover import (
    HandOver,
    async_clear_foreign_state,
    async_hand_over,
    async_prepare,
)

type NestboxConfigEntry = ConfigEntry[NestboxHub]

# The entities a platform has for the app's data: how to make each, by its unique id.
type Wanted = Mapping[str, Callable[[], NestboxEntity]]


class NestboxHub:
    """The app of one entry: its newest data, and the entities made for them."""

    def __init__(self, hass: HomeAssistant, entry: NestboxConfigEntry) -> None:
        """Start without data: the app sends them."""
        self.hass = hass
        self.entry = entry
        self.slug: str = entry.data[CONF_SLUG]
        self.data: Payload | None = None
        self.entities: dict[str, NestboxEntity] = {}
        self._platforms: list[
            tuple[Callable[[Payload], Wanted], AddConfigEntryEntitiesCallback]
        ] = []
        self._listeners: list[CALLBACK_TYPE] = []

    @property
    def available(self) -> bool:
        """Return whether the app sent data and has not said that it stops."""
        return self.data is not None and not self.data.stopping

    @callback
    def async_add_platform(
        self,
        wanted: Callable[[Payload], Wanted],
        async_add_entities: AddConfigEntryEntitiesCallback,
    ) -> None:
        """Let a platform say which entities the app's data ask for."""
        self._platforms.append((wanted, async_add_entities))

    @callback
    def async_add_listener(self, listener: CALLBACK_TYPE) -> CALLBACK_TYPE:
        """Call the listener after each data; return what ends that."""
        self._listeners.append(listener)
        return lambda: self._listeners.remove(listener)

    @callback
    def async_forget(self, entity: NestboxEntity) -> None:
        """Drop an entity that was removed."""
        self.entities = {
            unique_id: known
            for unique_id, known in self.entities.items()
            if known is not entity
        }

    async def async_receive(self, payload: Payload) -> HandOver:
        """Take the app's data and add the entities they ask for."""
        self.data = payload
        for ref in payload.entities:
            async_clear_foreign_state(self.hass, ref.entity_id)
        for listener in list(self._listeners):
            listener()
        for wanted, async_add_entities in self._platforms:
            new = {
                unique_id: make()
                for unique_id, make in wanted(payload).items()
                if unique_id not in self.entities
            }
            for entity in new.values():
                async_prepare(self.hass, entity)
            self.entities |= new
            async_add_entities(new.values())
        entities = list(self.entities.values())
        hand_over = await async_hand_over(self.hass, entities)
        for entity in entities:
            if entity.refused:
                self.async_forget(entity)
        return hand_over

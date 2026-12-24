"""Taking over the entities the app wrote, under their entity ids.

The app writes states without entities. Home Assistant gives an entity no id that has a
state, so such a state is removed right before the entity is added.
"""

import asyncio
from collections.abc import Collection
from dataclasses import dataclass
from enum import Enum, auto

from homeassistant.const import ATTR_RESTORED, MAX_LENGTH_STATE_ENTITY_ID
from homeassistant.core import HomeAssistant, callback, split_entity_id
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity import entity_sources

from .const import DOMAIN, LOGGER
from .entity import NestboxEntity

# Seconds the app waits at most for its entities; its request ends after 15.
HAND_OVER_LIMIT = 10


class IdWish(Enum):
    """What a new entity's id may be."""

    EXACT = auto()
    """Nobody has the id: another one means that a state stood in the way."""
    ANY = auto()
    """Somebody has the id, or it is too long: Home Assistant finds another one."""


@dataclass(frozen=True)
class HandOver:
    """What became of the entities the app's data ask for."""

    refused: tuple[str, ...]
    late: tuple[str, ...]

    @property
    def complete(self) -> bool:
        """Return whether the app can leave its entities to the integration."""
        return not self.refused and not self.late


@callback
def async_clear_foreign_state(hass: HomeAssistant, entity_id: str) -> None:
    """Remove a state no entity owns; Home Assistant's own placeholders stay."""
    state = hass.states.get(entity_id)
    if (
        state is not None
        and not state.attributes.get(ATTR_RESTORED)
        and entity_id not in entity_sources(hass)
    ):
        hass.states.async_remove(entity_id)


@callback
def async_prepare(hass: HomeAssistant, entity: NestboxEntity) -> None:
    """Make room for an entity that is about to be added, and settle its id."""
    asked = entity.asked_id
    domain = split_entity_id(asked)[0]
    registry = er.async_get(hass)
    assert entity.unique_id is not None
    known = registry.async_get_entity_id(domain, DOMAIN, entity.unique_id)
    if known is not None:
        async_clear_foreign_state(hass, known)
    holder = registry.async_get(asked)
    if (
        holder is not None
        and holder.platform == DOMAIN
        and holder.config_entry_id != entity.hub.entry.entry_id
    ):
        # Another app's entity: this one is named after its own device.
        return
    entity.entity_id = asked
    async_clear_foreign_state(hass, asked)
    if known is not None:
        return
    # Home Assistant gives an entity that was removed its last id again.
    last = registry.deleted_entities.get((domain, DOMAIN, entity.unique_id))
    if last is not None and last.entity_id != asked:
        return
    held = (
        holder is not None
        or asked in entity_sources(hass)
        or len(asked) > MAX_LENGTH_STATE_ENTITY_ID
    )
    entity.id_wish = IdWish.ANY if held else IdWish.EXACT


async def async_hand_over(
    hass: HomeAssistant, entities: Collection[NestboxEntity]
) -> HandOver:
    """Wait until each entity was added or refused, and look at the ids they got."""
    if entities:
        await asyncio.wait(
            [entity.added for entity in entities], timeout=HAND_OVER_LIMIT
        )
    refused = []
    late = []
    for entity in entities:
        if not entity.added.done():
            late.append(entity.asked_id)
        elif entity.refused or not _async_accept_id(hass, entity):
            refused.append(entity.asked_id)
    return HandOver(tuple(refused), tuple(late))


@callback
def _async_accept_id(hass: HomeAssistant, entity: NestboxEntity) -> bool:
    """Return whether a new entity's id is right; give it the right one for later."""
    wish, entity.id_wish = entity.id_wish, None
    if wish is None or entity.entity_id == entity.asked_id:
        return True
    if wish is IdWish.EXACT:
        async_clear_foreign_state(hass, entity.asked_id)
        try:
            # Removing the entity would not do: Home Assistant remembers its id.
            er.async_get(hass).async_update_entity(
                entity.entity_id, new_entity_id=entity.asked_id
            )
        except ValueError:
            pass
        else:
            return False
    LOGGER.warning(
        "%s is taken or too long; Nestbox uses %s",
        entity.asked_id,
        entity.entity_id,
    )
    return True

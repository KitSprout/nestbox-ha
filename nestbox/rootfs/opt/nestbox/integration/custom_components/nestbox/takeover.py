"""Taking over the entities the app wrote, under their entity ids.

The app writes states without entities. Home Assistant gives an entity no id that has a
state, so such a state is removed right before the entity is added.
"""

import asyncio
from collections.abc import Collection
from dataclasses import dataclass
from datetime import timedelta
from enum import Enum, auto

from homeassistant.const import (
    ATTR_FRIENDLY_NAME,
    ATTR_ICON,
    ATTR_RESTORED,
    MAX_LENGTH_STATE_ENTITY_ID,
    STATE_UNAVAILABLE,
)
from homeassistant.core import HomeAssistant, State, callback, split_entity_id
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity import entity_sources
from homeassistant.util import dt as dt_util

from .app import account_title
from .const import DOMAIN, ID_PREFIX, LOGGER, SILENCE_LIMIT
from .entity import NestboxEntity

# Seconds the app waits at most for its entities; its request ends after 15.
HAND_OVER_LIMIT = 10


# How the app writes its states itself: the start of the id after its own start, the
# start of the name after the app's name and the icon. An app of a further account has its
# account in both: sensor.nestbox_user_status, "Nestbox (user) status".
WRITTEN_BY_THE_APP = (
    ("status", "status", "mdi:feather"),
    ("login", "login", "mdi:account-key"),
    ("events_open", "events that need you", "mdi:bell-outline"),
    ("sessions_waiting", "sessions waiting for you", "mdi:account-clock"),
    ("folder_", "folder ", "mdi:folder-outline"),
    ("usage_", "usage ", "mdi:gauge"),
    ("run", "run", "mdi:play-circle-outline"),
)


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
def async_clear_left_states(hass: HomeAssistant) -> None:
    """Remove the states the app wrote and nobody goes on writing.

    With an enabled entry the app writes none, whatever it is answered, and does not
    clean up either: a folder that went right before, or data the integration cannot
    read, would leave a value that never changes. An app that writes its states itself
    writes each at least every 60 seconds, so a state that is older has no writer.
    """
    registry = er.async_get(hass)
    oldest = dt_util.utcnow() - timedelta(seconds=SILENCE_LIMIT)
    for state in hass.states.async_all("sensor"):
        if (
            state.last_reported < oldest
            and state.state != STATE_UNAVAILABLE
            and _is_written_by_the_app(state)
            and (
                (entry := registry.async_get(state.entity_id)) is None
                or entry.platform == DOMAIN
            )
        ):
            async_clear_foreign_state(hass, state.entity_id)


def _is_written_by_the_app(state: State) -> bool:
    name = state.attributes.get(ATTR_FRIENDLY_NAME)
    icon = state.attributes.get(ATTR_ICON)
    if not isinstance(name, str):
        return False
    object_id = split_entity_id(state.entity_id)[1]
    # The first app's form, and that of an account's app, whose name is the id's next part.
    forms = [(ID_PREFIX, f"{account_title('')} ")]
    if (rest := object_id.removeprefix(ID_PREFIX)) != object_id and "_" in rest:
        account = rest.split("_", 1)[0]
        forms.append((f"{ID_PREFIX}{account}_", f"{account_title(account)} "))
    return any(
        object_id.startswith(id_start + id_end)
        and name.startswith(name_start + name_end)
        and icon == app_icon
        for id_start, name_start in forms
        for id_end, name_end, app_icon in WRITTEN_BY_THE_APP
    )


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

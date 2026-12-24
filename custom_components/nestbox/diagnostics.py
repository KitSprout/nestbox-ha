"""What a user can give along with a report of a problem."""

from dataclasses import asdict
from operator import itemgetter
from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.loader import async_get_loaded_integration

from .const import DOMAIN, PROTOCOL
from .hub import NestboxConfigEntry

# What tells of the user's own things: folders and what is made from their names, the
# sessions, and Nestbox's sentences, which can name any of them.
PRIVATE = {
    "address",
    "brief",
    "entity_id",
    "folder",
    "short",
    "title",
    "todo",
    "what",
}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: NestboxConfigEntry
) -> dict[str, Any]:
    """Return the versions, the states and the last data, without private things.

    Home Assistant itself adds the open repairs. The data are what the integration read
    of them: a field it does not know, such as the host's name or the account, is not
    among them.
    """
    hub = entry.runtime_data
    data = hub.data
    registry = er.async_get(hass)
    return {
        "integration_version": str(async_get_loaded_integration(hass, DOMAIN).version),
        "protocol": PROTOCOL,
        "app": asdict(data.app) if data else {"slug": hub.slug},
        "available": hub.available,
        "options": dict(entry.options),
        # By what they show, since the ids hold the folders' names.
        "entities": sorted(
            (
                {
                    "shows": str(entity.translation_key),
                    "state": state.state if state else "",
                    "disabled": entity.disabled,
                }
                for entity in er.async_entries_for_config_entry(
                    registry, entry.entry_id
                )
                for state in [hass.states.get(entity.entity_id)]
            ),
            key=itemgetter("shows"),
        ),
        "data": async_redact_data(_plain(asdict(data)), PRIVATE) if data else None,
    }


def _plain(value: Any) -> Any:
    """Return the data with lists in the place of tuples and sets."""
    if isinstance(value, dict):
        return {key: _plain(item) for key, item in value.items()}
    if isinstance(value, tuple | frozenset):
        return [_plain(item) for item in value]
    return value

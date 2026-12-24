"""Test only: takes over the entities the app wrote, on a request the app's container sends.

It answers as an integration of its own would: 200 once every listed entity has its id, 503 while the entry is not
loaded, 404 without an enabled entry.
"""

import asyncio

from homeassistant.components.http import HomeAssistantView
from homeassistant.config_entries import ConfigEntryState
from homeassistant.helpers.entity import entity_sources


class ProbeView(HomeAssistantView):
    """Receives the list of entity ids."""

    url = "/api/nestbox/state"
    name = "api:nestbox:state"

    def __init__(self, hass):
        """Keep Home Assistant."""
        self.hass = hass

    async def post(self, request):
        """Take over the listed entities."""
        if not request["hass_user"].is_admin:
            return self.json({}, 401)
        entries = self.hass.config_entries.async_entries("nestbox", include_ignore=False, include_disabled=False)
        if not entries:
            return self.json({}, 404)
        if entries[0].state is not ConfigEntryState.LOADED:
            return self.json({}, 503)
        ids = (await request.json())["entities"]
        return self.json({"user": request["hass_user"].name}, 200 if await self.take_over(entries[0], ids) else 503)

    async def take_over(self, entry, ids):
        """Give each id to an entity of the entry, and tell whether all of them have theirs."""
        from .sensor import ProbeSensor

        add, entities = entry.runtime_data
        new = []
        for entity_id in ids:
            if entity_id in entities:
                continue
            # A state without an entity is the app's: with it in place the entity would not get the id.
            if self.hass.states.get(entity_id) and entity_id not in entity_sources(self.hass):
                self.hass.states.async_remove(entity_id)
            entities[entity_id] = ProbeSensor(entity_id, self.hass.loop.create_future())
            new.append(entities[entity_id])
        if new:
            add(new)
        _, waiting = await asyncio.wait([e.added for e in entities.values()], timeout=10)
        return not waiting and all(e.entity_id == wanted for wanted, e in entities.items())


async def async_setup(hass, config):
    """Register the view."""
    hass.http.register_view(ProbeView(hass))
    return True


async def async_setup_entry(hass, entry):
    """Load the sensors' platform."""
    await hass.config_entries.async_forward_entry_setups(entry, ["sensor"])
    return True


async def async_unload_entry(hass, entry):
    """Unload the sensors' platform."""
    return await hass.config_entries.async_unload_platforms(entry, ["sensor"])

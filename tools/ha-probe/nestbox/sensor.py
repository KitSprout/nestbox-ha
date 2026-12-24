"""The entities that take the app's ids."""

from homeassistant.components.sensor import SensorEntity


class ProbeSensor(SensorEntity):
    """One taken-over entity."""

    _attr_should_poll = False
    _attr_native_value = "probe"
    _attr_extra_state_attributes = {"written_by": "probe"}

    def __init__(self, entity_id, added):
        """Ask for the id the app used."""
        self.entity_id = entity_id
        self._attr_unique_id = entity_id
        self.added = added

    async def async_added_to_hass(self):
        """Tell the view."""
        if not self.added.done():
            self.added.set_result(None)


async def async_setup_entry(hass, entry, async_add_entities):
    """Hand the view the way to add entities."""
    entry.runtime_data = (async_add_entities, {})

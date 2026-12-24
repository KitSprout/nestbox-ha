"""One entry, without a question."""

from homeassistant.config_entries import ConfigFlow


class ProbeFlow(ConfigFlow, domain="nestbox"):
    """Create the entry at once."""

    async def async_step_user(self, user_input=None):
        """Create the entry."""
        return self.async_create_entry(title="Nestbox probe", data={})

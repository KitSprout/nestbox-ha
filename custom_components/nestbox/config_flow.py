"""The setup of the Nestbox integration."""

from typing import Any, override

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult

from .app import (
    REPOSITORY,
    STATE_STARTED,
    NoSupervisorError,
    SupervisorSilentError,
    find_apps,
)
from .const import CONF_SLUG, DOMAIN

NESTBOX_URL = "https://github.com/KitSprout/nestbox"


class NestboxConfigFlow(ConfigFlow, domain=DOMAIN):
    """Set up an entry for the Nestbox app that runs here."""

    VERSION = 1

    @override
    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Take the one running app, or say what stands in the way."""
        try:
            apps = await find_apps(self.hass)
        except NoSupervisorError:
            return self.async_abort(
                reason="not_supported", description_placeholders={"url": NESTBOX_URL}
            )
        except SupervisorSilentError:
            return self.async_abort(reason="supervisor_silent")
        if not apps:
            return self.async_abort(
                reason="no_app", description_placeholders={"url": REPOSITORY}
            )
        if len(apps) > 1:
            return self.async_abort(reason="several_apps")
        app = apps[0]
        await self.async_set_unique_id(app.slug)
        self._abort_if_unique_id_configured()
        if app.state != STATE_STARTED:
            return self.async_abort(reason="app_not_running")
        return self.async_create_entry(title=app.name, data={CONF_SLUG: app.slug})

"""The setup of the Nestbox integration."""

from typing import Any, override

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.core import callback
from homeassistant.data_entry_flow import AbortFlow
from homeassistant.helpers.service_info.hassio import HassioServiceInfo

from .app import (
    REPOSITORY,
    STATE_STARTED,
    FoundApp,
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
        apps = await self._async_find_apps()
        if not apps:
            return self.async_abort(
                reason="no_app", description_placeholders={"url": REPOSITORY}
            )
        if len(apps) > 1:
            return self.async_abort(reason="several_apps")
        app = apps[0]
        # The app's own offer may be open beside this; it goes with the entry.
        await self.async_set_unique_id(app.slug, raise_on_progress=False)
        self._abort_if_unique_id_configured()
        return self._create_entry(app)

    @override
    async def async_step_hassio(
        self, discovery_info: HassioServiceInfo
    ) -> ConfigFlowResult:
        """Take the app's offer of the setup, which the Supervisor passes on."""
        if discovery_info.config.get(CONF_SLUG) != discovery_info.slug:
            return self.async_abort(reason="invalid_discovery")
        # Not the message's own id: Home Assistant removes the entry of that id when the
        # app takes its message back.
        await self.async_set_unique_id(discovery_info.slug)
        return await self.async_step_confirm_discovery()

    async def async_step_confirm_discovery(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Make the entry for the app that made the offer once the user agrees."""
        self._abort_if_unique_id_configured()
        app = next(
            (
                app
                for app in await self._async_find_apps()
                if app.slug == self.unique_id
            ),
            None,
        )
        if app is None:
            return self.async_abort(reason="invalid_discovery")
        if user_input is not None or app.state != STATE_STARTED:
            return self._create_entry(app)
        self.context["title_placeholders"] = {"name": app.name}
        return self.async_show_form(
            step_id="confirm_discovery", description_placeholders={"app": app.name}
        )

    async def _async_find_apps(self) -> list[FoundApp]:
        """Return the installed Nestbox apps, or end the setup."""
        try:
            return await find_apps(self.hass)
        except NoSupervisorError as err:
            raise AbortFlow("not_supported", {"url": NESTBOX_URL}) from err
        except SupervisorSilentError as err:
            raise AbortFlow("supervisor_silent") from err

    @callback
    def _create_entry(self, app: FoundApp) -> ConfigFlowResult:
        """Make the app's entry, if the app runs."""
        if app.state != STATE_STARTED:
            return self.async_abort(reason="app_not_running")
        return self.async_create_entry(title=app.name, data={CONF_SLUG: app.slug})

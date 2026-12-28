"""The setup of the Nestbox integration."""

import asyncio
from typing import Any, override

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
    OptionsFlowWithReload,
)
from homeassistant.core import callback
from homeassistant.data_entry_flow import AbortFlow
from homeassistant.helpers.service_info.hassio import HassioServiceInfo
import probatio

from .app import (
    STATE_STARTED,
    STORE_URL,
    FoundApp,
    NoSupervisorError,
    StartFailedError,
    SupervisorSilentError,
    async_get_work,
    async_start,
    async_wait_for,
    find_apps,
)
from .const import CONF_SESSION_TITLES, CONF_SLUG, DOMAIN, MIN_APP
from .models import is_older

NESTBOX_URL = "https://github.com/KitSprout/nestbox"


class NestboxConfigFlow(ConfigFlow, domain=DOMAIN):
    """Set up an entry for an installed Nestbox app, started if the user agrees."""

    VERSION = 1

    # The stopped app the user is asked about.
    _app: FoundApp
    # The start of the app, and this flow's own wait for it, which ends with the page.
    _work: asyncio.Task[FoundApp]
    _wait: asyncio.Task[None]

    @staticmethod
    @callback
    @override
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Return the form of an entry's options."""
        return NestboxOptionsFlow()

    @override
    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Take the one app, let the user choose from several, or say how to get one."""
        apps = await self._async_find_apps()
        if len(apps) > 1:
            return await self.async_step_choose()
        if apps:
            return await self._async_set_up(apps[0], may_start=False)
        return await self.async_step_install()

    async def async_step_install(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Say how to install the app, and look again once the user has done it."""
        if user_input is None:
            return self._show_how_to_install("install")
        return await self.async_step_not_installed(user_input)

    async def async_step_not_installed(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Look again, as often as the user asks."""
        if user_input is not None and await self._async_find_apps():
            return await self.async_step_user()
        return self._show_how_to_install("not_installed")

    @callback
    def _show_how_to_install(self, step_id: str) -> ConfigFlowResult:
        """Show the steps, which are the user's to take."""
        return self.async_show_form(
            step_id=step_id, description_placeholders={"url": STORE_URL}
        )

    async def async_step_choose(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Let the user choose one of the apps that have no entry."""
        taken = self._async_current_ids(include_ignore=False)
        apps = {
            app.slug: app
            for app in await self._async_find_apps()
            if app.slug not in taken
        }
        if not apps:
            return self.async_abort(reason="already_configured")
        if user_input is not None and (app := apps.get(user_input[CONF_SLUG])):
            # The page says that an app that does not run is started.
            return await self._async_set_up(app, may_start=True)
        choice = {slug: f"{app.name} ({slug})" for slug, app in apps.items()}
        return self.async_show_form(
            step_id="choose",
            data_schema=probatio.Schema(
                {probatio.Required(CONF_SLUG): probatio.In(choice)}
            ),
        )

    async def _async_set_up(
        self, app: FoundApp, *, may_start: bool
    ) -> ConfigFlowResult:
        """Make the entry of an app that runs; start another one if the user agrees."""
        # The app's own offer may be open beside this; it goes with the entry.
        await self.async_set_unique_id(app.slug, raise_on_progress=False)
        self._abort_if_unique_id_configured()
        self._abort_if_too_old(app)
        if app.state == STATE_STARTED:
            return self._create_entry(app)
        self._app = app
        # A start that goes on was agreed to on a page that is closed now.
        if may_start or async_get_work(self.hass, app.slug):
            return await self.async_step_start({})
        return await self.async_step_start()

    async def async_step_start(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Start the app once the user agrees."""
        if user_input is None:
            return self.async_show_form(
                step_id="start", description_placeholders={"app": self._app.name}
            )
        self._work = async_start(self.hass, self._app.slug)
        self._wait = self.hass.async_create_background_task(
            async_wait_for(self._work), f"{DOMAIN}: setup of {self._app.slug}"
        )
        return self._show_progress()

    async def async_step_progress(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Go on when the work has ended."""
        if self._wait.done():
            return self.async_show_progress_done(next_step_id="finish")
        return self._show_progress()

    async def async_step_finish(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Make the entry, or say why the app does not run."""
        try:
            app = self._work.result()
        except StartFailedError as err:
            return self.async_abort(
                reason="start_failed",
                description_placeholders={
                    "reason": str(err),
                    "url": f"/config/app/{self.unique_id}/info",
                },
            )
        except SupervisorSilentError:
            return self.async_abort(reason="supervisor_silent")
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
        self._abort_if_too_old(app)
        if app.state != STATE_STARTED:
            return self.async_abort(reason="app_not_running")
        if user_input is not None:
            return self._create_entry(app)
        self.context["title_placeholders"] = {"name": app.name}
        return self.async_show_form(
            step_id="confirm_discovery", description_placeholders={"app": app.name}
        )

    async def async_step_import(self, data: dict[str, str]) -> ConfigFlowResult:
        """Make the entry of an app the user adds from a repair."""
        await self.async_set_unique_id(data[CONF_SLUG], raise_on_progress=False)
        return await self.async_step_confirm_discovery({})

    @callback
    def _abort_if_too_old(self, app: FoundApp) -> None:
        """End the setup of an app that has to be updated first."""
        if is_older(app.version, MIN_APP):
            raise AbortFlow(
                "app_too_old",
                {
                    "app": app.name,
                    "version": app.version,
                    "needed": MIN_APP,
                    "url": f"/config/app/{app.slug}/info",
                },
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
    def _show_progress(self) -> ConfigFlowResult:
        """Show that the app is being started."""
        return self.async_show_progress(
            step_id="progress",
            progress_action="start",
            progress_task=self._wait,
        )

    @callback
    def _create_entry(self, app: FoundApp) -> ConfigFlowResult:
        """Make the entry of an app that runs, and lead the user to its panel."""
        return self.async_create_entry(
            title=app.name,
            data={CONF_SLUG: app.slug},
            description_placeholders={"panel": f"/app/{app.slug}"},
        )


class NestboxOptionsFlow(OptionsFlowWithReload):
    """What the user can choose for an entry."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Show the options, and keep them."""
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        titles = self.config_entry.options.get(CONF_SESSION_TITLES, True)
        return self.async_show_form(
            step_id="init",
            data_schema=probatio.Schema(
                {probatio.Required(CONF_SESSION_TITLES, default=titles): bool}
            ),
        )

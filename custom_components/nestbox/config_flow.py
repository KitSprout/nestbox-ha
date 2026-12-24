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
    REPOSITORY,
    STATE_STARTED,
    STORE_SLUG,
    FoundApp,
    InstallFailedError,
    NoSupervisorError,
    StartFailedError,
    SupervisorSilentError,
    async_get_work,
    async_install_and_start,
    async_start,
    async_wait_for,
    find_apps,
)
from .const import CONF_SESSION_TITLES, CONF_SLUG, DOMAIN

CONF_SIDEBAR = "sidebar"

NESTBOX_URL = "https://github.com/KitSprout/nestbox"
# Opens the app in the store, and offers to add its repository first.
STORE_URL = (
    f"https://my.home-assistant.io/redirect/supervisor_addon/?addon={STORE_SLUG}"
    "&repository_url=https%3A%2F%2Fgithub.com%2FKitSprout%2Fnestbox-ha"
)


class NestboxConfigFlow(ConfigFlow, domain=DOMAIN):
    """Set up an entry for a Nestbox app, which is installed and started if need be."""

    VERSION = 1

    # The work on the app, and this flow's own wait for it, which ends with the page.
    _work: asyncio.Task[FoundApp]
    _wait: asyncio.Task[None]
    _action: str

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
        """Take the one app, let the user choose from several, or offer to install it."""
        apps = await self._async_find_apps()
        if len(apps) > 1:
            return await self.async_step_choose()
        if apps:
            return await self._async_set_up(apps[0])
        # While the Supervisor builds the app it does not list it.
        if work := async_get_work(self.hass, STORE_SLUG):
            return await self._async_wait_for("install", STORE_SLUG, work)
        return await self.async_step_confirm()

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
            return await self._async_set_up(app)
        choice = {slug: f"{app.name} ({slug})" for slug, app in apps.items()}
        return self.async_show_form(
            step_id="choose",
            data_schema=probatio.Schema(
                {probatio.Required(CONF_SLUG): probatio.In(choice)}
            ),
        )

    async def async_step_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Install and start the app once the user agrees."""
        if user_input is None:
            return self.async_show_form(
                step_id="confirm",
                data_schema=probatio.Schema(
                    {probatio.Required(CONF_SIDEBAR, default=True): bool}
                ),
                description_placeholders={"repository": REPOSITORY},
            )
        work = async_install_and_start(self.hass, sidebar=user_input[CONF_SIDEBAR])
        return await self._async_wait_for("install", STORE_SLUG, work)

    async def _async_set_up(self, app: FoundApp) -> ConfigFlowResult:
        """Make the entry of an installed app, which is started first if need be."""
        # The app's own offer may be open beside this; it goes with the entry.
        await self.async_set_unique_id(app.slug, raise_on_progress=False)
        self._abort_if_unique_id_configured()
        if app.state == STATE_STARTED:
            return self._create_entry(app)
        return await self._async_wait_for(
            "start", app.slug, async_start(self.hass, app.slug)
        )

    async def _async_wait_for(
        self, action: str, slug: str, work: asyncio.Task[FoundApp]
    ) -> ConfigFlowResult:
        """Show the work on an app until it ends."""
        await self.async_set_unique_id(slug, raise_on_progress=False)

        self._action = action
        self._work = work
        self._wait = self.hass.async_create_background_task(
            async_wait_for(work), f"{DOMAIN}: setup of {slug}"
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
        except InstallFailedError as err:
            return self.async_abort(
                reason="install_failed",
                description_placeholders={"reason": str(err), "url": STORE_URL},
            )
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
        # The entry of an app that was uninstalled is still there and has its app again.
        self._abort_if_unique_id_configured(
            error="app_installed_again",
            description_placeholders={"panel": f"/app/{app.slug}"},
        )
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
        """Show what is done with the app now."""
        return self.async_show_progress(
            step_id="progress",
            progress_action=self._action,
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

"""The setup of the Nestbox integration."""

import asyncio
from pathlib import Path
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
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.service_info.hassio import HassioServiceInfo
import probatio

from .accounts import async_add, name_error
from .app import (
    STATE_STARTED,
    STORE_URL,
    FoundApp,
    NoSupervisorError,
    StartFailedError,
    SupervisorSilentError,
    account_of,
    account_title,
    async_get_work,
    async_start,
    async_wait_for,
    find_apps,
)
from .const import (
    CONF_ACCOUNT,
    CONF_SESSION_TITLES,
    CONF_SIDEBAR_ACCOUNT,
    CONF_SLUG,
    CONF_UNDERSTOOD,
    COPY_START,
    DOMAIN,
    MIN_APP,
    SHARE_FOLDER,
)
from .hub import NestboxHub
from .models import is_older

NESTBOX_URL = "https://github.com/KitSprout/nestbox"


class NestboxConfigFlow(ConfigFlow, domain=DOMAIN):
    """Set up an entry for an installed Nestbox app, started if the user agrees."""

    VERSION = 1

    # The stopped app the user is asked about.
    _app: FoundApp
    # A new account: the first app's hub, the account's name, and the placing of its
    # files and install of its app, which ends with the slug.
    _hub: NestboxHub
    _account: str
    _adding: asyncio.Task[str]
    _adding_wait: asyncio.Task[None]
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
        """Offer a new account where a first app runs; else set up an installed app."""
        if (hub := self._first_hub()) is None:
            return await self.async_step_set_up()
        self._hub = hub
        taken = self._async_current_ids(include_ignore=False)
        if all(app.slug in taken for app in await self._async_find_apps()):
            return await self.async_step_add_account()
        return self.async_show_menu(
            step_id="user", menu_options=["set_up", "add_account"]
        )

    async def async_step_set_up(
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
            return await self.async_step_set_up()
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

    @callback
    def _first_hub(self) -> NestboxHub | None:
        """Return the hub of a first app that runs and can add accounts."""
        for entry in self.hass.config_entries.async_loaded_entries(DOMAIN):
            hub: NestboxHub = entry.runtime_data
            if (
                hub.account == ""
                and hub.available
                and hub.data is not None
                and hub.data.accounts.can_add
            ):
                return hub
        return None

    async def async_step_add_account(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the new account's name, and check it at once."""
        errors: dict[str, str] = {}
        folder = ""
        if user_input is not None:
            name = str(user_input[CONF_ACCOUNT]).strip()
            apps = await self._async_find_apps()
            assert self._hub.data is not None
            folder = f"{SHARE_FOLDER}-{name}"
            if error := name_error(name, apps, self._hub.data):
                errors[CONF_ACCOUNT] = error
            elif f"{COPY_START}{name}" in self._async_current_ids(include_ignore=False):
                errors[CONF_ACCOUNT] = "entry_left"
            elif await self.hass.async_add_executor_job(Path(folder).exists):
                errors[CONF_ACCOUNT] = "folder_there"
            else:
                self._account = name
                return await self.async_step_account_notes()
        return self.async_show_form(
            step_id="add_account",
            data_schema=self.add_suggested_values_to_schema(
                probatio.Schema({probatio.Required(CONF_ACCOUNT): str}), user_input
            ),
            errors=errors,
            description_placeholders={"folder": folder},
        )

    async def async_step_account_notes(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Show what the account's app is and what it means; go on once understood."""
        errors: dict[str, str] = {}
        if user_input is not None:
            if user_input.get(CONF_UNDERSTOOD):
                return await self.async_step_adding()
            errors["base"] = "not_understood"
        name = self._account
        return self.async_show_form(
            step_id="account_notes",
            data_schema=probatio.Schema(
                {probatio.Required(CONF_UNDERSTOOD, default=False): bool}
            ),
            errors=errors,
            description_placeholders={
                "name": name,
                "app": account_title(name),
                "first": self._hub.entry.title,
                "slug": f"{COPY_START}{name}",
                "folder": f"/addons/{COPY_START.removeprefix('local_')}{name}",
                "share": f"{SHARE_FOLDER}-{name}",
                "ids": f"{self._hub.id_start}{name}_",
            },
        )

    async def async_step_adding(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Place the files and install the app; this takes minutes."""
        if not hasattr(self, "_adding"):
            await self.async_set_unique_id(
                f"{COPY_START}{self._account}", raise_on_progress=False
            )
            self._abort_if_unique_id_configured()
            self._adding = async_add(self.hass, self._hub, self._account)
            self._adding_wait = self.hass.async_create_background_task(
                async_wait_for(self._adding), f"{DOMAIN}: setup of {self._account}"
            )
        if self._adding_wait.done():
            return self.async_show_progress_done(next_step_id="added")
        return self.async_show_progress(
            step_id="adding",
            progress_action="add_account",
            progress_task=self._adding_wait,
            description_placeholders={"app": account_title(self._account)},
        )

    async def async_step_added(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Start the new app, or say why it is not there."""
        try:
            slug = self._adding.result()
        except HomeAssistantError as err:
            return self.async_abort(
                reason="add_failed",
                description_placeholders={
                    "app": account_title(self._account),
                    "reason": str(err),
                },
            )
        app = next(
            (app for app in await self._async_find_apps() if app.slug == slug), None
        )
        if app is None:
            return self.async_abort(
                reason="add_failed",
                description_placeholders={
                    "app": account_title(self._account),
                    "reason": "The Supervisor does not list the app.",
                },
            )
        return await self._async_set_up(app, may_start=True)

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
            description="account" if account_of(app.slug) else None,
            description_placeholders={"app": app.name, "panel": f"/app/{app.slug}"},
        )


class NestboxOptionsFlow(OptionsFlowWithReload):
    """What the user can choose for an entry."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Show the options, and keep them."""
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        options = self.config_entry.options
        titles = options.get(CONF_SESSION_TITLES, True)
        fields: dict[Any, Any] = {
            probatio.Required(CONF_SESSION_TITLES, default=titles): bool
        }
        account = account_of(self.config_entry.data[CONF_SLUG])
        if account:
            shown = options.get(CONF_SIDEBAR_ACCOUNT, False)
            fields[probatio.Required(CONF_SIDEBAR_ACCOUNT, default=shown)] = bool
        return self.async_show_form(
            step_id="init",
            data_schema=probatio.Schema(fields),
            description_placeholders={
                "first": account_title(""),
                "app": account_title(account),
            },
        )

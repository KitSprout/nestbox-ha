"""The Nestbox app, as the Supervisor knows it.

The only module that uses the Supervisor's integration, and only inside its
functions: where there is no Supervisor, the library it needs may be missing.
"""

import asyncio
from collections.abc import Coroutine
from contextlib import suppress
from dataclasses import dataclass
from typing import Any

from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.hassio import is_hassio
from homeassistant.util.hass_dict import HassKey

from .const import DOMAIN, LOGGER

REPOSITORY = "https://github.com/KitSprout/nestbox-ha"
# The slug of the app from the repository above. The same repository written in another
# way gives another first part, so apps are found by the end of their slug.
STORE_SLUG = "44225ccf_nestbox"

SLUG_ENDING = "_nestbox"
DEVELOPMENT_SLUG = "local_nestbox_dev"

STATE_STARTED = "started"
STATE_ERROR = "error"

# Seconds an added repository's app may take to come into the store, and between two
# looks. Home Assistant's request to add it ends after 10; the Supervisor goes on.
STORE_LIMIT = 120
STORE_POLL = 5


class NoSupervisorError(HomeAssistantError):
    """Home Assistant cannot run apps here."""


class SupervisorSilentError(HomeAssistantError):
    """The Supervisor gave no answer."""


class InstallFailedError(HomeAssistantError):
    """The app could not be installed; the message says why."""


class StartFailedError(HomeAssistantError):
    """The installed app does not run; the message says why."""


@dataclass(frozen=True)
class FoundApp:
    """An installed Nestbox app."""

    slug: str
    name: str
    state: str


# The work on each app that is being installed or started, by its slug. It belongs to no
# setup page, so it goes on when the page is closed, and the next page finds it here.
DATA_WORK: HassKey[dict[str, asyncio.Task[FoundApp]]] = HassKey(f"{DOMAIN}_work")


async def find_apps(hass: HomeAssistant) -> list[FoundApp]:
    """Return the installed Nestbox apps, whatever repository they come from."""
    if not is_hassio(hass):
        raise NoSupervisorError

    from aiohasupervisor import SupervisorError  # noqa: PLC0415
    from homeassistant.components.hassio import (  # noqa: PLC0415
        get_supervisor_client,
    )

    try:
        apps = await get_supervisor_client(hass).addons.list()
    except SupervisorError as err:
        raise SupervisorSilentError(str(err)) from err
    return [
        FoundApp(app.slug, app.name, str(app.state))
        for app in apps
        if app.slug.endswith(SLUG_ENDING) or app.slug == DEVELOPMENT_SLUG
    ]


async def has_boot_issue(hass: HomeAssistant, slug: str) -> bool:
    """Return whether the Supervisor itself reports that the app did not start."""
    from aiohasupervisor import SupervisorError  # noqa: PLC0415
    from aiohasupervisor.models import ContextType, IssueType  # noqa: PLC0415
    from homeassistant.components.hassio import (  # noqa: PLC0415
        get_supervisor_client,
    )

    try:
        info = await get_supervisor_client(hass).resolution.info()
    except SupervisorError as err:
        raise SupervisorSilentError(str(err)) from err
    return any(
        (issue.type, issue.context, issue.reference)
        == (IssueType.BOOT_FAIL, ContextType.ADDON, slug)
        for issue in info.issues
    )


@callback
def async_get_work(hass: HomeAssistant, slug: str) -> asyncio.Task[FoundApp] | None:
    """Return the work on an app that goes on now."""
    return hass.data.get(DATA_WORK, {}).get(slug)


@callback
def async_install_and_start(
    hass: HomeAssistant, *, sidebar: bool
) -> asyncio.Task[FoundApp]:
    """Return the work that installs and starts the published app, begun if need be."""
    return async_get_work(hass, STORE_SLUG) or _async_begin(
        hass, STORE_SLUG, _install_and_start(hass, sidebar)
    )


@callback
def async_start(hass: HomeAssistant, slug: str) -> asyncio.Task[FoundApp]:
    """Return the work that starts an installed app, begun if need be."""
    return async_get_work(hass, slug) or _async_begin(hass, slug, _start(hass, slug))


@callback
def _async_begin(
    hass: HomeAssistant, slug: str, work: Coroutine[Any, Any, FoundApp]
) -> asyncio.Task[FoundApp]:
    """Begin the work on an app and keep it where every setup finds it."""
    tasks = hass.data.setdefault(DATA_WORK, {})
    task = hass.async_create_background_task(work, f"{DOMAIN}: work on {slug}")

    @callback
    def ended(task: asyncio.Task[FoundApp]) -> None:
        """Forget the work, and log a failure: there may be no page to show it."""
        del tasks[slug]
        if not task.cancelled() and (err := task.exception()):
            LOGGER.warning("The app %s was not set up: %s", slug, err)

    tasks[slug] = task
    task.add_done_callback(ended)
    return task


async def async_wait_for(work: asyncio.Task[FoundApp]) -> None:
    """Wait for the end of the work, which goes on when this wait is cancelled.

    A failure is left in the work, for who reads its result.
    """
    with suppress(HomeAssistantError):
        await asyncio.shield(work)


async def _find_app(hass: HomeAssistant, slug: str) -> FoundApp | None:
    """Return one installed app."""
    return next((app for app in await find_apps(hass) if app.slug == slug), None)


async def _install_and_start(hass: HomeAssistant, sidebar: bool) -> FoundApp:
    """Do what is missing for the published app to run."""
    if await _find_app(hass, STORE_SLUG) is None:
        await _add_repository(hass)
        await _install(hass)
    # Before the start: an app that runs has all the user asked for.
    if sidebar:
        await _show_in_sidebar(hass)
    return await _start(hass, STORE_SLUG)


async def _add_repository(hass: HomeAssistant) -> None:
    """Bring the app into the store."""
    from aiohasupervisor import (  # noqa: PLC0415
        StoreRepositoryAlreadyAddedError,
        SupervisorError,
        SupervisorTimeoutError,
    )
    from aiohasupervisor.models import StoreAddRepository  # noqa: PLC0415
    from homeassistant.components.hassio import (  # noqa: PLC0415
        get_supervisor_client,
    )

    store = get_supervisor_client(hass).store
    failure = ""
    end = hass.loop.time() + STORE_LIMIT
    try:
        await store.add_repository(StoreAddRepository(repository=REPOSITORY))
    except StoreRepositoryAlreadyAddedError:
        pass
    except SupervisorTimeoutError:
        failure = (
            f"The repository did not come into the app store within {STORE_LIMIT} "
            "seconds. The Supervisor's log says why."
        )
    except SupervisorError as err:
        failure = str(err)
        end = 0
    while True:
        try:
            await store.addon_info(STORE_SLUG)
        except SupervisorError as err:
            if hass.loop.time() >= end:
                raise InstallFailedError(failure or str(err)) from err
        else:
            return
        await asyncio.sleep(STORE_POLL)


async def _install(hass: HomeAssistant) -> None:
    """Install the app from the store, which builds it."""
    from aiohasupervisor import SupervisorError  # noqa: PLC0415
    from homeassistant.components.hassio import (  # noqa: PLC0415
        get_supervisor_client,
    )

    try:
        await get_supervisor_client(hass).store.install_addon(STORE_SLUG)
    except SupervisorError as err:
        # The Supervisor may have been building it for a request of before Home
        # Assistant's restart. This one then waited, and is refused at the end.
        if await _find_app(hass, STORE_SLUG) is None:
            raise InstallFailedError(str(err)) from err


async def _show_in_sidebar(hass: HomeAssistant) -> None:
    """Turn on the app's option to show its panel in the sidebar."""
    from aiohasupervisor import SupervisorError  # noqa: PLC0415
    from aiohasupervisor.models import AddonsOptions  # noqa: PLC0415
    from homeassistant.components.hassio import (  # noqa: PLC0415
        get_supervisor_client,
    )

    try:
        await get_supervisor_client(hass).addons.set_addon_options(
            STORE_SLUG, AddonsOptions(ingress_panel=True)
        )
    except SupervisorError as err:
        LOGGER.warning("The Nestbox panel is not in the sidebar: %s", err)


async def _start(hass: HomeAssistant, slug: str) -> FoundApp:
    """Start an installed app."""
    from aiohasupervisor import SupervisorError  # noqa: PLC0415
    from homeassistant.components.hassio import (  # noqa: PLC0415
        get_supervisor_client,
    )

    failure: SupervisorError | None = None
    try:
        await get_supervisor_client(hass).addons.start_addon(slug)
    except SupervisorError as err:
        failure = err
    app = await _find_app(hass, slug)
    if app is None or app.state != STATE_STARTED:
        raise StartFailedError(str(failure or (app and app.state))) from failure
    return app

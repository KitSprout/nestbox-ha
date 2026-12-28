"""The Nestbox app, as the Supervisor knows it.

With accounts.py the only module that uses the Supervisor's integration, and only
inside its functions: where there is no Supervisor, the library it needs may be missing.
"""

import asyncio
from contextlib import suppress
from dataclasses import dataclass
import re
from typing import Any
from urllib.parse import quote

from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.hassio import is_hassio
from homeassistant.util.hass_dict import HassKey

from .const import ACCOUNT_NAME, COPY_START, DOMAIN, LOGGER, NAME, RESERVED_NAMES

REPOSITORY = "https://github.com/KitSprout/nestbox-ha"
# The slug of the app from the repository above. The same repository written in another
# way gives another first part, so apps are found by the end of their slug.
STORE_SLUG = "44225ccf_nestbox"
# Opens the app in the store, and offers to add its repository first.
STORE_URL = (
    f"https://my.home-assistant.io/redirect/supervisor_addon/?addon={STORE_SLUG}"
    f"&repository_url={quote(REPOSITORY, safe='')}"
)

SLUG_ENDING = "_nestbox"


def account_of(slug: str) -> str:
    """Return the account of an app that a first app made for it, or "" for a first app."""
    if slug.startswith(COPY_START):
        name = slug.removeprefix(COPY_START)
        if re.fullmatch(ACCOUNT_NAME, name) and name not in RESERVED_NAMES:
            return name
    return ""


def account_title(account: str) -> str:
    """Return the name of an account's app and the start of its entities' names."""
    if not account:
        return NAME
    if NAME.endswith(")"):
        return f"{NAME[:-1]}, {account})"
    return f"{NAME} ({account})"


def is_first(slug: str) -> bool:
    """Return whether a slug is a first app's, which the user installed from a store."""
    return slug.endswith(SLUG_ENDING)


def is_nestbox(slug: str) -> bool:
    """Return whether a slug is a Nestbox app's: a first app, or one of a further account."""
    return slug.endswith(SLUG_ENDING) or account_of(slug) != ""


STATE_STARTED = "started"
STATE_ERROR = "error"


class NoSupervisorError(HomeAssistantError):
    """Home Assistant cannot run apps here."""


class SupervisorSilentError(HomeAssistantError):
    """The Supervisor gave no answer."""


class StartFailedError(HomeAssistantError):
    """The installed app does not run; the message says why."""


class UpdateFailedError(HomeAssistantError):
    """The app was not updated; the message says why."""


@dataclass(frozen=True)
class FoundApp:
    """An installed Nestbox app."""

    slug: str
    name: str
    state: str
    version: str


# The start of each app that is being started, by its slug. It belongs to no setup page,
# so it goes on when the page is closed, and the next page finds it here.
DATA_WORK: HassKey[dict[str, asyncio.Task[FoundApp]]] = HassKey(f"{DOMAIN}_work")
# The same for the update of an app.
DATA_UPDATES: HassKey[dict[str, asyncio.Task[None]]] = HassKey(f"{DOMAIN}_updates")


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
        FoundApp(app.slug, app.name, str(app.state), app.version or "")
        for app in apps
        if is_nestbox(app.slug)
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
    """Return the start of an app that goes on now."""
    return hass.data.get(DATA_WORK, {}).get(slug)


@callback
def async_start(hass: HomeAssistant, slug: str) -> asyncio.Task[FoundApp]:
    """Return the work that starts an installed app, begun if need be."""
    if work := async_get_work(hass, slug):
        return work
    tasks = hass.data.setdefault(DATA_WORK, {})
    task = hass.async_create_background_task(
        _start(hass, slug), f"{DOMAIN}: start of {slug}"
    )

    @callback
    def ended(task: asyncio.Task[FoundApp]) -> None:
        """Forget the work, and log a failure: there may be no page to show it."""
        del tasks[slug]
        if not task.cancelled() and (err := task.exception()):
            LOGGER.warning("The app %s was not started: %s", slug, err)

    tasks[slug] = task
    task.add_done_callback(ended)
    return task


@callback
def async_update(hass: HomeAssistant, slug: str) -> asyncio.Task[None]:
    """Return the work that updates an installed app, begun if need be."""
    tasks = hass.data.setdefault(DATA_UPDATES, {})
    if work := tasks.get(slug):
        return work
    task = hass.async_create_background_task(
        _update(hass, slug), f"{DOMAIN}: update of {slug}"
    )

    @callback
    def ended(task: asyncio.Task[None]) -> None:
        """Forget the work, and log a failure: there may be no page to show it."""
        del tasks[slug]
        if not task.cancelled() and (err := task.exception()):
            LOGGER.warning("The app %s was not updated: %s", slug, err)

    tasks[slug] = task
    task.add_done_callback(ended)
    return task


async def async_wait_for(work: asyncio.Task[Any]) -> None:
    """Wait for the end of the work, which goes on when this wait is cancelled.

    A failure is left in the work, for who reads its result.
    """
    with suppress(HomeAssistantError):
        await asyncio.shield(work)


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
    app = next((app for app in await find_apps(hass) if app.slug == slug), None)
    if app is None or app.state != STATE_STARTED:
        raise StartFailedError(str(failure or (app and app.state))) from failure
    return app


async def _update(hass: HomeAssistant, slug: str) -> None:
    """Update an installed app to the newest version the Supervisor finds."""
    from aiohasupervisor import SupervisorError  # noqa: PLC0415
    from aiohasupervisor.models import StoreAddonUpdate  # noqa: PLC0415
    from homeassistant.components.hassio import (  # noqa: PLC0415
        get_supervisor_client,
    )

    store = get_supervisor_client(hass).store
    try:
        await store.reload()
        await store.update_addon(slug, StoreAddonUpdate(backup=False))
    except SupervisorError as err:
        raise UpdateFailedError(str(err)) from err
    await async_read_versions(hass, [slug])


async def async_read_versions(hass: HomeAssistant, slugs: list[str]) -> None:
    """Have Home Assistant read the versions of updated apps at once.

    It does so every 15 minutes, and would offer an update that is made until then.
    """
    registry = er.async_get(hass)
    entities = [
        entity_id
        for slug in slugs
        if (
            entity_id := registry.async_get_entity_id(
                "update", "hassio", f"{slug}_version_latest"
            )
        )
    ]
    if entities:
        await hass.services.async_call(
            "homeassistant", "update_entity", {"entity_id": entities}
        )

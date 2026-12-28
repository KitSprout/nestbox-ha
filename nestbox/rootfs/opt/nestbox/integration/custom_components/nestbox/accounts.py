"""Further Claude accounts: an app each, made from the first app's files.

The first app places and renews the files, as only it can write /addons; this installs,
updates and, on the user's answer, removes the apps. Home Assistant cannot run one app
several times, so an account's app is a local app (local_nestbox-<name>).
"""

import asyncio
from datetime import datetime, timedelta
import re
import time
from typing import TYPE_CHECKING

from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er, issue_registry as ir
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.util.hass_dict import HassKey

from .app import FoundApp, account_of, find_apps, is_first
from .const import ACCOUNT_NAME, CONF_SLUG, DOMAIN, LOGGER, RESERVED_NAMES
from .models import Copy, Payload, is_older

if TYPE_CHECKING:
    from .hub import NestboxConfigEntry, NestboxHub

# Seconds the first app has to place an account's files.
PLACE_LIMIT = 120
# How often the accounts' apps are compared with the first app's version.
FOLLOW_EVERY = 3600
# How often the Supervisor is asked whether the first app is gone.
WATCH_EVERY = timedelta(minutes=5)

# What follows the Supervisor's reason for an update that failed.
RETRIED = (
    "It is tried again within an hour. The Supervisor needs a healthy system, internet "
    "and free space for it."
)

ACCOUNTS_LEFT = "accounts_left"
NOT_UPDATED = "account_not_updated"

# The accounts that are being added, by name.
DATA_ADDING: HassKey[dict[str, asyncio.Task[str]]] = HassKey(f"{DOMAIN}_adding")


class AccountError(HomeAssistantError):
    """An account's app could not be added or removed; the message says why."""


def name_error(name: str, apps: list[FoundApp], payload: Payload) -> str | None:
    """Return why a name cannot be given to a new account, or None.

    The first app checks it again, with the folders only it sees. Files it placed for an
    app that is not installed are no obstacle: their install failed, and is tried again.
    """
    if not re.fullmatch(ACCOUNT_NAME, name):
        return "name_form"
    if name in RESERVED_NAMES:
        return "name_reserved"
    if any(account_of(app.slug) == name for app in apps) or any(
        copy.name == name and copy.files != "unchanged"
        for copy in payload.accounts.copies
    ):
        return "name_taken"
    return None


@callback
def async_add(hass: HomeAssistant, hub: NestboxHub, name: str) -> asyncio.Task[str]:
    """Return the work that adds an account, begun if need be; it ends with the slug.

    It goes on when the setup's page is closed.
    """
    tasks = hass.data.setdefault(DATA_ADDING, {})
    if work := tasks.get(name):
        return work
    task = hass.async_create_background_task(
        async_place_and_install(hass, hub, name), f"{DOMAIN}: account {name}"
    )

    @callback
    def ended(task: asyncio.Task[str]) -> None:
        """Forget the work, and log a failure: there may be no page to show it."""
        del tasks[name]
        if not task.cancelled() and (err := task.exception()):
            LOGGER.warning("The account %s was not added: %s", name, err)

    tasks[name] = task
    task.add_done_callback(ended)
    return task


async def async_place_and_install(
    hass: HomeAssistant, hub: NestboxHub, name: str
) -> str:
    """Have the first app place the account's files, then install its app; return its slug."""
    from aiohasupervisor import SupervisorError  # noqa: PLC0415
    from homeassistant.components.hassio import (  # noqa: PLC0415
        get_supervisor_client,
    )

    done = await hub.async_ask("add_account", {"account": name}, PLACE_LIMIT)
    if done is None:
        raise AccountError(f"{hub.entry.title} did not answer in time.")
    slug = f"local_{done.slug}"
    if done.status != "ok" or account_of(slug) != name:
        raise AccountError(done.message or f"{hub.entry.title} placed no files.")
    client = get_supervisor_client(hass)
    try:
        # The Supervisor reads the local apps folder anew.
        await client.store.reload()
        await client.store.install_addon(slug)
    except SupervisorError as err:
        raise AccountError(str(err)) from err
    LOGGER.info("The app of account %s was installed: %s", name, slug)
    return slug


class AccountUpdates:
    """Updates the accounts' apps after the first one, whose hub this belongs to.

    The first app renews the files of each installed account's app that is older than
    itself; this then has the Supervisor update the app. Each start and each hour, and
    when the files change, the versions are compared again: nothing is to be kept.
    """

    def __init__(self, hass: HomeAssistant, entry: NestboxConfigEntry) -> None:
        """Start with nothing compared."""
        self.hass = hass
        self.entry = entry
        self._seen: tuple[Copy, ...] | None = None
        self._last = 0.0
        self._busy = False

    @callback
    def async_take(self, payload: Payload) -> None:
        """Compare the versions when the files changed or an hour has gone by."""
        copies = payload.accounts.copies
        now = time.monotonic()
        if self._busy or (copies == self._seen and now - self._last < FOLLOW_EVERY):
            return
        self._seen, self._last, self._busy = copies, now, True
        self.entry.async_create_background_task(
            self.hass,
            self._async_round(copies, payload.app.version),
            f"{DOMAIN}: update of accounts",
        )

    async def _async_round(self, copies: tuple[Copy, ...], first: str) -> None:
        try:
            await self._async_update(copies, first)
        finally:
            self._busy = False

    async def _async_update(self, copies: tuple[Copy, ...], first: str) -> None:
        """Update the apps whose files are newer; `first` is the first app's version."""
        from aiohasupervisor import SupervisorError  # noqa: PLC0415
        from aiohasupervisor.models import StoreAddonUpdate  # noqa: PLC0415
        from homeassistant.components.hassio import (  # noqa: PLC0415
            get_supervisor_client,
        )

        try:
            installed = {app.slug: app for app in await find_apps(self.hass)}
        except HomeAssistantError:
            return
        due = [
            (copy, app)
            for copy in copies
            if copy.files == "unchanged"
            and (app := installed.get(copy.slug))
            and is_older(app.version, copy.version)
        ]
        # Files changed by hand are not renewed, so nothing else would tell of it.
        failed = {
            copy.slug: "Its files in "
            f"/addons/{copy.slug.removeprefix('local_')} were changed by hand. "
            "Undo the changes, and the update follows within the hour."
            for copy in copies
            if copy.files == "changed"
            and (app := installed.get(copy.slug))
            and is_older(app.version, first)
        }
        done: list[str] = []
        if due:
            client = get_supervisor_client(self.hass)
            try:
                await client.store.reload()
            except SupervisorError as err:
                failed |= {copy.slug: f"{err}\n\n{RETRIED}" for copy, _ in due}
            for copy, app in due:
                if copy.slug in failed:
                    continue
                try:
                    await client.store.update_addon(
                        copy.slug, StoreAddonUpdate(backup=False)
                    )
                except SupervisorError as err:
                    failed[copy.slug] = f"{err}\n\n{RETRIED}"
                else:
                    done.append(copy.slug)
                    LOGGER.info("%s was updated to %s", app.name, copy.version)
        await _async_read_versions(self.hass, done)
        for copy in copies:
            app = installed.get(copy.slug)
            self._async_set(
                copy, app, first, failed.get(copy.slug) if app is not None else None
            )

    @callback
    def _async_set(
        self, copy: Copy, app: FoundApp | None, new: str, why: str | None
    ) -> None:
        """Open the repair of an account's app that was not updated, or close it."""
        issue_id = f"{NOT_UPDATED}_{copy.slug}"
        if why is None or app is None:
            ir.async_delete_issue(self.hass, DOMAIN, issue_id)
            return
        LOGGER.warning("%s was not updated to %s: %s", app.name, new, why)
        ir.async_create_issue(
            self.hass,
            DOMAIN,
            issue_id,
            config_entry_id=self.entry.entry_id,
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key=NOT_UPDATED,
            translation_placeholders={
                "app": app.name,
                "version": app.version,
                "new": new,
                "reason": why,
                "page": f"/config/app/{copy.slug}/info",
            },
        )


async def _async_read_versions(hass: HomeAssistant, slugs: list[str]) -> None:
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


async def async_first_comes(hass: HomeAssistant) -> bool:
    """Return whether a first app is being installed or updated, so may come back."""
    from aiohasupervisor import SupervisorError  # noqa: PLC0415
    from homeassistant.components.hassio import (  # noqa: PLC0415
        get_supervisor_client,
    )

    try:
        jobs = list((await get_supervisor_client(hass).jobs.info()).jobs)
    except SupervisorError as err:
        raise AccountError(str(err)) from err
    while jobs:
        job = jobs.pop()
        if not job.done and is_first(job.reference or ""):
            return True
        jobs += job.child_jobs
    return False


async def async_left(hass: HomeAssistant) -> list[FoundApp] | None:
    """Return the accounts' apps when no first app is installed or coming, else None."""
    apps = await find_apps(hass)
    left = [app for app in apps if account_of(app.slug)]
    if not left or any(is_first(app.slug) for app in apps):
        return None
    if await async_first_comes(hass):
        return None
    return left


def names_of(apps: list[FoundApp]) -> str:
    """Return the apps' names as a sentence lists them."""
    names = [app.name for app in apps]
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"


@callback
def async_watch(hass: HomeAssistant) -> CALLBACK_TYPE:
    """Ask once for all accounts' apps whether to remove them when the first app is gone.

    Only while an account's entry is loaded; the repair goes when the first app is back,
    and so does the user's Keep.
    """

    async def look(_now: datetime) -> None:
        if not any(
            account_of(entry.data[CONF_SLUG])
            for entry in hass.config_entries.async_loaded_entries(DOMAIN)
        ):
            return
        try:
            left = await async_left(hass)
        except HomeAssistantError:
            return
        if left is None:
            ir.async_delete_issue(hass, DOMAIN, ACCOUNTS_LEFT)
            return
        ir.async_create_issue(
            hass,
            DOMAIN,
            ACCOUNTS_LEFT,
            data={"repair": ACCOUNTS_LEFT},
            is_fixable=True,
            severity=ir.IssueSeverity.WARNING,
            translation_key=ACCOUNTS_LEFT,
            translation_placeholders={"apps": names_of(left)},
        )

    return async_track_time_interval(hass, look, WATCH_EVERY, cancel_on_shutdown=True)


async def async_remove_left(hass: HomeAssistant) -> list[FoundApp]:
    """Uninstall the accounts' apps if the first app is still gone; return them.

    Each app is checked again right before: the first one may be back meanwhile.
    """
    from aiohasupervisor import SupervisorError  # noqa: PLC0415
    from homeassistant.components.hassio import (  # noqa: PLC0415
        get_supervisor_client,
    )

    removed: list[FoundApp] = []
    while (left := await async_left(hass)) is not None:
        # One the Supervisor still lists after its removal is not asked for again.
        app = next((app for app in left if app not in removed), None)
        if app is None:
            break
        try:
            await get_supervisor_client(hass).addons.uninstall_addon(app.slug)
        except SupervisorError as err:
            raise AccountError(f"{app.name}: {err}") from err
        LOGGER.info("%s was removed on the user's answer", app.name)
        removed.append(app)
    return removed

"""The fixes of the repairs that can be made from Home Assistant."""

import asyncio
from typing import Any

from homeassistant.components.homeassistant import (
    DOMAIN as HOMEASSISTANT,
    SERVICE_HOMEASSISTANT_RESTART,
)
from homeassistant.components.repairs import RepairsFlow, RepairsFlowResult
from homeassistant.config import async_check_ha_config_file
from homeassistant.config_entries import SOURCE_IMPORT, ConfigEntryState
from homeassistant.core import HomeAssistant, callback
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.recorder import async_migration_in_progress
import probatio

from .accounts import (
    ACCOUNTS_LEFT,
    NOT_UPDATED,
    AccountError,
    async_remove_left,
    names_of,
)
from .app import (
    STORE_SLUG,
    STORE_URL,
    StartFailedError,
    UpdateFailedError,
    async_start,
    async_update,
    async_wait_for,
)
from .const import CONF_SLUG, DOMAIN
from .issues import APP_MISSING, APP_STOPPED, APP_TOO_OLD, RESTART_NEEDED


async def async_create_fix_flow(
    hass: HomeAssistant,
    issue_id: str,
    data: dict[str, str | int | float | None] | None,
) -> RepairsFlow:
    """Return the fix of a repair."""
    issue = ir.async_get(hass).async_get_issue(DOMAIN, issue_id)
    assert data is not None
    assert issue is not None
    names = issue.translation_placeholders or {}
    return FLOWS.get(str(data["repair"]), OtherAppFlow)(names)


class NestboxRepairFlow(RepairsFlow):
    """A fix that ends by telling what was done, or why it was not."""

    def __init__(self, names: dict[str, str]) -> None:
        """Keep what the texts name: the repair may close by itself meanwhile."""
        self._names = names

    @callback
    def _ask(self, step_id: str) -> RepairsFlowResult:
        """Say what is about to be done, and wait for the user."""
        return self.async_show_form(
            step_id=step_id,
            data_schema=probatio.Schema({}),
            description_placeholders=self._names,
        )

    @callback
    def _end(self, how: str, why: str = "") -> RepairsFlowResult:
        """Say why the repair stays."""
        return self.async_abort(
            reason=how, description_placeholders=self._names | {"reason": why}
        )

    @callback
    def _end_fixed(self, how: str) -> RepairsFlowResult:
        """Say what was done; Home Assistant closes the repair if it is still open."""
        return self.async_create_entry(
            data={}, description=how, description_placeholders=self._names
        )


class RestartFlow(NestboxRepairFlow):
    """Restarts Home Assistant, which then uses the new files of the integration."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> RepairsFlowResult:
        """Ask first."""
        return self._ask("confirm")

    async def async_step_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> RepairsFlowResult:
        """Restart, unless Home Assistant would refuse it."""
        if user_input is None:
            return self._ask("confirm")
        if async_migration_in_progress(self.hass):
            return self._end("database_upgrade")
        if errors := await async_check_ha_config_file(self.hass):
            return self._end("config_invalid", errors)
        # Not waited for: this dialog is to end before Home Assistant does.
        await self.hass.services.async_call(
            HOMEASSISTANT, SERVICE_HOMEASSISTANT_RESTART
        )
        return self._end_fixed("restarting")


class WorkFlow(NestboxRepairFlow):
    """A fix that takes a while: it asks, shows the progress, and says how it ended."""

    # What the page shows meanwhile, by the name of its text.
    _doing: str
    # The work, and this flow's own wait for it, which ends with the dialog.
    _work: asyncio.Task[Any]
    _wait: asyncio.Task[None]

    @callback
    def _begin(self) -> asyncio.Task[Any]:
        """Return the work, which goes on when the dialog is closed."""
        raise NotImplementedError

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> RepairsFlowResult:
        """Ask first."""
        return self._ask("confirm")

    async def async_step_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> RepairsFlowResult:
        """Begin the work."""
        if user_input is None:
            return self._ask("confirm")
        self._work = self._begin()
        self._wait = self.hass.async_create_background_task(
            async_wait_for(self._work), f"{DOMAIN}: repair of {self.issue_id}"
        )
        return self._show_progress()

    @callback
    def _show_progress(self) -> RepairsFlowResult:
        """Show that the work goes on."""
        return self.async_show_progress(
            step_id="progress",
            progress_action=self._doing,
            progress_task=self._wait,
            description_placeholders=self._names,
        )

    async def async_step_progress(
        self, user_input: dict[str, Any] | None = None
    ) -> RepairsFlowResult:
        """Go on when the work has ended."""
        if self._wait.done():
            return self.async_show_progress_done(next_step_id="finish")
        return self._show_progress()


class AppStoppedFlow(WorkFlow):
    """Starts an app that ended with an error."""

    _doing = "start"

    @callback
    def _begin(self) -> asyncio.Task[Any]:
        """Start the app."""
        return async_start(self.hass, self._names["slug"])

    async def async_step_finish(
        self, user_input: dict[str, Any] | None = None
    ) -> RepairsFlowResult:
        """Say whether the app runs again."""
        try:
            self._work.result()
        except StartFailedError as err:
            return self._end("start_failed", str(err))
        except HomeAssistantError:
            return self._end("supervisor_silent")
        return self._end_fixed("started")


class AppTooOldFlow(WorkFlow):
    """Updates an app that is too old for the integration."""

    _doing = "update"

    @callback
    def _begin(self) -> asyncio.Task[Any]:
        """Update the app."""
        return async_update(self.hass, self._names["slug"])

    async def async_step_finish(
        self, user_input: dict[str, Any] | None = None
    ) -> RepairsFlowResult:
        """Say whether the app was updated."""
        try:
            self._work.result()
        except UpdateFailedError as err:
            return self._end("update_failed", str(err))
        return self._end_fixed("updated")


class NotUpdatedFlow(WorkFlow):
    """Tries the update of an account's app again."""

    _doing = "update"

    async def async_step_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> RepairsFlowResult:
        """Begin, if the first app's entry is there: it makes the update."""
        if user_input is None:
            return self._ask("confirm")
        assert self.data is not None
        entry = self.hass.config_entries.async_get_entry(str(self.data["entry_id"]))
        if entry is None or entry.state is not ConfigEntryState.LOADED:
            return self._end("not_loaded")
        self._accounts = entry.runtime_data.accounts
        return await super().async_step_confirm(user_input)

    @callback
    def _begin(self) -> asyncio.Task[Any]:
        """Update the accounts' apps that are due."""
        work: asyncio.Task[dict[str, str]] = self._accounts.async_try()
        return work

    async def async_step_finish(
        self, user_input: dict[str, Any] | None = None
    ) -> RepairsFlowResult:
        """Say whether the app was updated.

        An entry that is reloaded meanwhile ends the work, or knows no files yet.
        """
        assert self.data is not None
        ends = {} if self._work.cancelled() else self._work.result()
        why = ends.get(str(self.data["slug"]))
        if why is None:
            return self._end("not_loaded")
        if why:
            return self._end("update_failed", why)
        return self._end_fixed("updated")


class AppMissingFlow(NestboxRepairFlow):
    """Says how to install the app again, or removes the entry it left."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> RepairsFlowResult:
        """Let the user choose; only the published app is in a store this knows."""
        if self._names["slug"] != STORE_SLUG:
            return self._ask("remove")
        return self.async_show_menu(
            step_id="init",
            menu_options=["install", "remove"],
            description_placeholders=self._names,
        )

    async def async_step_install(
        self, user_input: dict[str, Any] | None = None
    ) -> RepairsFlowResult:
        """Say how; the repair stays until the app is there."""
        self._names = self._names | {"url": STORE_URL}
        return self._end("how_to_install")

    async def async_step_remove(
        self, user_input: dict[str, Any] | None = None
    ) -> RepairsFlowResult:
        """Remove the entry once the user agrees."""
        if user_input is None:
            return self._ask("remove")
        assert self.data is not None
        await self.hass.config_entries.async_remove(str(self.data["entry_id"]))
        return self._end_fixed("removed")


class OtherAppFlow(NestboxRepairFlow):
    """Makes the entry of another app, or leaves it alone."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> RepairsFlowResult:
        """Let the user choose: Home Assistant offers no Ignore beside a fix."""
        return self.async_show_menu(
            step_id="init",
            menu_options=["confirm", "ignore"],
            description_placeholders=self._names,
        )

    async def async_step_ignore(
        self, user_input: dict[str, Any] | None = None
    ) -> RepairsFlowResult:
        """Show the repair no more."""
        ir.async_ignore_issue(self.hass, DOMAIN, self.issue_id, True)
        return self._end("ignored")

    async def async_step_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> RepairsFlowResult:
        """Set the app up."""
        result = await self.hass.config_entries.flow.async_init(
            DOMAIN,
            context={"source": SOURCE_IMPORT},
            data={CONF_SLUG: self._names["slug"]},
        )
        # The user may have added it elsewhere while this was open.
        if (
            result["type"] is FlowResultType.CREATE_ENTRY
            or result["reason"] == "already_configured"
        ):
            return self._end_fixed("set_up")
        return self._end("not_set_up")


class AccountsLeftFlow(NestboxRepairFlow):
    """Removes the accounts' apps that the first app left, or keeps them."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> RepairsFlowResult:
        """Ask once for all of them."""
        return self.async_show_menu(
            step_id="init",
            menu_options=["remove", "keep"],
            description_placeholders=self._names,
        )

    async def async_step_keep(
        self, user_input: dict[str, Any] | None = None
    ) -> RepairsFlowResult:
        """Ask no more until the first app is back and gone again."""
        ir.async_ignore_issue(self.hass, DOMAIN, self.issue_id, True)
        return self._end("kept")

    async def async_step_remove(
        self, user_input: dict[str, Any] | None = None
    ) -> RepairsFlowResult:
        """Remove them, each after checking that the first app is still gone."""
        try:
            removed = await async_remove_left(self.hass)
        except AccountError as err:
            return self._end("remove_failed", str(err))
        except HomeAssistantError:
            return self._end("remove_failed", "The Supervisor did not answer.")
        if not removed:
            ir.async_delete_issue(self.hass, DOMAIN, self.issue_id)
            return self._end("nestbox_back")
        ir.async_delete_issue(self.hass, DOMAIN, self.issue_id)
        self._names = self._names | {"removed": names_of(removed)}
        return self._end_fixed("removed")


# The fix of each repair that has one; another app's repair is the rest.
FLOWS: dict[str, type[NestboxRepairFlow]] = {
    APP_STOPPED: AppStoppedFlow,
    APP_MISSING: AppMissingFlow,
    APP_TOO_OLD: AppTooOldFlow,
    RESTART_NEEDED: RestartFlow,
    NOT_UPDATED: NotUpdatedFlow,
    ACCOUNTS_LEFT: AccountsLeftFlow,
}

"""The fixes of the repairs that can be made from Home Assistant."""

import asyncio
from typing import Any

from homeassistant.components.repairs import RepairsFlow, RepairsFlowResult
from homeassistant.config_entries import SOURCE_IMPORT
from homeassistant.core import HomeAssistant, callback
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import issue_registry as ir
import probatio

from .accounts import ACCOUNTS_LEFT, AccountError, async_remove_left, names_of
from .app import (
    STORE_SLUG,
    STORE_URL,
    FoundApp,
    StartFailedError,
    async_start,
    async_wait_for,
)
from .const import CONF_SLUG, DOMAIN
from .issues import APP_MISSING, APP_STOPPED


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
    if data["repair"] == APP_STOPPED:
        return AppStoppedFlow(names)
    if data["repair"] == APP_MISSING:
        return AppMissingFlow(names)
    if data["repair"] == ACCOUNTS_LEFT:
        return AccountsLeftFlow(names)
    return OtherAppFlow(names)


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


class AppStoppedFlow(NestboxRepairFlow):
    """Starts an app that ended with an error."""

    # The start of the app, and this flow's own wait for it, which ends with the dialog.
    _work: asyncio.Task[FoundApp]
    _wait: asyncio.Task[None]

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> RepairsFlowResult:
        """Ask first."""
        return self._ask("confirm")

    async def async_step_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> RepairsFlowResult:
        """Start the app."""
        self._work = async_start(self.hass, self._names["slug"])
        self._wait = self.hass.async_create_background_task(
            async_wait_for(self._work), f"{DOMAIN}: repair of {self.issue_id}"
        )
        return self._show_progress()

    @callback
    def _show_progress(self) -> RepairsFlowResult:
        """Show that the app is being started."""
        return self.async_show_progress(
            step_id="progress",
            progress_action="start",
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

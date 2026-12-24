"""Tests of the setup."""

from aiohasupervisor import SupervisorError
from homeassistant.config_entries import SOURCE_USER, ConfigFlowResult
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
import pytest
from pytest_homeassistant.common import MockConfigEntry

from custom_components.nestbox.const import DOMAIN

from .common import SLUG, supervisor, text

RUNNING = (SLUG, "Nestbox", "started")


async def _start(hass: HomeAssistant) -> ConfigFlowResult:
    """Add the integration as a user does."""
    return await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )


async def test_one_running_app_gives_an_entry(hass: HomeAssistant) -> None:
    """The only app is taken without a question."""
    with supervisor(RUNNING, ("core_ssh", "Terminal", "started")):
        result = await _start(hass)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Nestbox"
    assert result["data"] == {"slug": SLUG}
    assert result["result"].unique_id == SLUG


@pytest.mark.parametrize(
    ("apps", "reason"),
    [
        ([], "no_app"),
        ([(SLUG, "Nestbox", "stopped")], "app_not_running"),
        ([RUNNING, ("local_nestbox_dev", "Nestbox (dev)", "stopped")], "several_apps"),
    ],
)
async def test_no_single_running_app(
    hass: HomeAssistant, apps: list[tuple[str, str, str]], reason: str
) -> None:
    """Everything but one running app ends with its reason."""
    with supervisor(*apps):
        result = await _start(hass)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == reason
    assert text(result)


async def test_without_a_supervisor(hass: HomeAssistant) -> None:
    """Home Assistant without apps is told where Nestbox runs."""
    result = await _start(hass)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "not_supported"
    assert "https://github.com/KitSprout/nestbox" in text(result)


async def test_supervisor_without_an_answer(hass: HomeAssistant) -> None:
    """The setup can be started again when the Supervisor did not answer."""
    with supervisor(error=SupervisorError("down")):
        result = await _start(hass)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "supervisor_silent"
    assert text(result)


async def test_app_has_an_entry(
    hass: HomeAssistant, config_entry: MockConfigEntry
) -> None:
    """One app has one entry."""
    config_entry.add_to_hass(hass)
    with supervisor(RUNNING):
        result = await _start(hass)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    assert text(result)

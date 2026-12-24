"""Tests of the setup."""

from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, patch

from aiohasupervisor import SupervisorError
from homeassistant.components.hassio.discovery import (
    HassIODiscovery,
    async_setup_discovery_view,
)
from homeassistant.config_entries import (
    SOURCE_HASSIO,
    SOURCE_IGNORE,
    SOURCE_USER,
    ConfigFlowResult,
)
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers.service_info.hassio import HassioServiceInfo
from homeassistant.setup import async_setup_component
import pytest
from pytest_homeassistant.common import MockConfigEntry

from custom_components.nestbox.const import DOMAIN

from .common import SLUG, make_entry, supervisor, text

RUNNING = (SLUG, "Nestbox", "started")
UUID = "0b6f6c1e00004000800000000000000a"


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


async def _offer(
    hass: HomeAssistant, slug: str = SLUG, config: dict[str, Any] | None = None
) -> ConfigFlowResult:
    """Offer the setup as the app does, by a message of the Supervisor."""
    return await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": SOURCE_HASSIO},
        data=HassioServiceInfo(
            config={"slug": slug} if config is None else config,
            name="Nestbox",
            slug=slug,
            uuid=UUID,
        ),
    )


async def test_offer_waits_for_the_user(hass: HomeAssistant) -> None:
    """The offered setup names the app; only its confirmation makes the entry."""
    with supervisor(("local_nestbox_dev", "Nestbox (dev)", "started"), RUNNING):
        result = await _offer(hass)
        await hass.async_block_till_done()
        assert result["type"] is FlowResultType.FORM
        assert result["step_id"] == "confirm_discovery"
        assert not result["data_schema"]
        assert result["description_placeholders"] == {"app": "Nestbox"}
        assert not hass.config_entries.async_entries(DOMAIN)
        (card,) = hass.config_entries.flow.async_progress()
        assert card["context"]["title_placeholders"] == {"name": "Nestbox"}

        result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Nestbox"
    assert result["data"] == {"slug": SLUG}
    # The message's own id would let the entry go with the message.
    assert result["result"].unique_id == SLUG


@pytest.mark.parametrize(
    ("app", "slug", "config", "reason"),
    [
        (RUNNING, SLUG, {}, "invalid_discovery"),
        (RUNNING, SLUG, {"slug": 7}, "invalid_discovery"),
        (RUNNING, "core_ssh", {"slug": SLUG}, "invalid_discovery"),
        (RUNNING, "core_ssh", None, "invalid_discovery"),
        (RUNNING, "32eb3618_nestbox", None, "invalid_discovery"),
        ((SLUG, "Nestbox", "stopped"), SLUG, None, "app_not_running"),
    ],
)
async def test_offer_that_cannot_be_taken(
    hass: HomeAssistant,
    app: tuple[str, str, str],
    slug: str,
    config: dict[str, Any] | None,
    reason: str,
) -> None:
    """Only a running Nestbox app can offer the setup, and only its own."""
    with supervisor(app):
        result = await _offer(hass, slug, config)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == reason
    assert text(result)


async def test_offer_without_a_supervisor(hass: HomeAssistant) -> None:
    """An offer is judged by the Supervisor's own list of apps."""
    assert (await _offer(hass))["reason"] == "not_supported"
    with supervisor(error=SupervisorError("down")):
        assert (await _offer(hass))["reason"] == "supervisor_silent"


async def test_app_stops_before_the_confirmation(hass: HomeAssistant) -> None:
    """The confirmation looks at the app again."""
    with supervisor(RUNNING):
        result = await _offer(hass)
    with supervisor((SLUG, "Nestbox", "stopped")):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "app_not_running"
    assert not hass.config_entries.async_entries(DOMAIN)


@pytest.mark.parametrize("kwargs", [{}, {"source": SOURCE_IGNORE}])
async def test_offer_with_an_entry(hass: HomeAssistant, kwargs: dict[str, Any]) -> None:
    """An app that is set up, or whose offer the user ignores, makes no card."""
    make_entry(**kwargs).add_to_hass(hass)
    with supervisor(RUNNING):
        result = await _offer(hass)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    assert not hass.config_entries.flow.async_progress()


async def test_one_card(hass: HomeAssistant) -> None:
    """The same offer sent again adds no second card."""
    with supervisor(RUNNING):
        await _offer(hass)
        result = await _offer(hass)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_in_progress"
    assert len(hass.config_entries.flow.async_progress()) == 1


async def test_added_by_hand_beside_the_card(hass: HomeAssistant) -> None:
    """The user does not have to find the card; it goes once there is an entry."""
    with supervisor(RUNNING):
        await _offer(hass)
        result = await _start(hass)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert not hass.config_entries.flow.async_progress()
    assert len(hass.config_entries.async_entries(DOMAIN)) == 1


async def test_confirmed_after_the_entry_was_made(
    hass: HomeAssistant, config_entry: MockConfigEntry
) -> None:
    """A confirmation that comes late makes no second entry."""
    with supervisor(RUNNING):
        result = await _offer(hass)
        config_entry.add_to_hass(hass)
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    assert hass.config_entries.async_entries(DOMAIN) == [config_entry]


async def test_ignored_offer_and_added_by_hand(hass: HomeAssistant) -> None:
    """Who ignored the card can still add the integration."""
    with supervisor(RUNNING):
        await _offer(hass)
        await hass.config_entries.flow.async_init(
            DOMAIN,
            context={"source": SOURCE_IGNORE},
            data={"unique_id": SLUG, "title": "Nestbox"},
        )
        assert not hass.config_entries.flow.async_progress()
        (ignored,) = hass.config_entries.async_entries(DOMAIN)
        assert ignored.source == SOURCE_IGNORE
        result = await _start(hass)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    (entry,) = hass.config_entries.async_entries(DOMAIN)
    assert entry.source == SOURCE_USER


async def test_removed_entry_stays_away(hass: HomeAssistant) -> None:
    """Home Assistant reads the Supervisor's message again; that gives a card only."""
    assert await async_setup_component(hass, "http", {})
    client = SimpleNamespace(
        addons=SimpleNamespace(
            addon_info=AsyncMock(return_value=SimpleNamespace(name="Nestbox"))
        ),
        discovery=SimpleNamespace(
            get=AsyncMock(
                side_effect=lambda uuid: SimpleNamespace(
                    addon=SLUG, service=DOMAIN, uuid=uuid, config={"slug": SLUG}
                )
            )
        ),
    )
    with (
        patch(
            "homeassistant.components.hassio.discovery.get_supervisor_client",
            return_value=client,
        ),
        supervisor(RUNNING),
    ):
        async_setup_discovery_view(hass)
        await HassIODiscovery(hass).async_rediscover(UUID)
        await hass.async_block_till_done()
        (card,) = hass.config_entries.flow.async_progress()
        result = await hass.config_entries.flow.async_configure(card["flow_id"], {})
        entry = result["result"]
        await hass.async_block_till_done()

        await hass.config_entries.async_remove(entry.entry_id)
        await hass.async_block_till_done()
        assert not hass.config_entries.async_entries(DOMAIN)
        (card,) = hass.config_entries.flow.async_progress()
        assert card["step_id"] == "confirm_discovery"

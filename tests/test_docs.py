"""Tests of the automations the documents show."""

from pathlib import Path
import re

from homeassistant.components.automation import DOMAIN as AUTOMATION
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component
from homeassistant.util.yaml import parse_yaml
from pytest_homeassistant.common import async_mock_service

DOCS = Path(__file__).parents[1] / "nestbox" / "DOCS.md"
EVENTS = "sensor.nestbox_events_open"
WAITING = "sensor.nestbox_sessions_waiting"


async def test_notification_without_the_integration(hass: HomeAssistant) -> None:
    """It tells of each rise once, and of nothing after a restart."""
    (shown,) = [
        block
        for block in re.findall(r"```yaml\n(.*?)```", DOCS.read_text("utf-8"), re.S)
        if block.startswith("alias: Nestbox needs you")
    ]
    sent = async_mock_service(hass, "notify", "notify")
    assert await async_setup_component(
        hass, AUTOMATION, {AUTOMATION: parse_yaml(shown)}
    )
    await hass.async_block_till_done()

    async def write(entity_id: str, state: str, *briefs: str) -> int:
        """Write a state as the app does; return how often the user was told."""
        attributes = {"briefs": list(briefs)} if entity_id == EVENTS else {}
        hass.states.async_set(entity_id, state, attributes)
        await hass.async_block_till_done()
        return len(sent)

    # The app's first states, as after a restart of Home Assistant.
    assert await write(EVENTS, "1", "web: down") == 0
    assert await write(WAITING, "2") == 0
    assert await write(EVENTS, "2", "web: down", "login ends soon") == 1
    assert sent[0].data["message"] == "Sessions waiting: 2. web: down; login ends soon"
    # The same number with another text, a fall, and a stop of the app.
    assert await write(EVENTS, "2", "web: down", "api: down") == 1
    assert await write(EVENTS, "0") == 1
    assert await write(EVENTS, "unavailable") == 1
    assert await write(EVENTS, "1", "web: down") == 1
    assert await write(WAITING, "3") == 2

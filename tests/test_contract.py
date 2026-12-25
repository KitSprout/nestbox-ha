"""The data the app really sends, as the app's own test has them."""

import json
from pathlib import Path

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from pytest_homeassistant.common import MockConfigEntry
from pytest_homeassistant.typing import ClientSessionGenerator

from .common import app_writes, post, start

SENT = Path(__file__).parents[1] / "tools" / "ha-payload" / "expected.json"
# What the app writes itself from the same answers of Nestbox.
WRITTEN = SENT.parent / "want.json"


async def test_the_integration_takes_what_the_app_sends(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """Every entity the app lists is taken over under its id, and shows the same."""
    sent = json.loads(SENT.read_text("utf-8"))
    client = await start(hass, hass_client, config_entry)
    await app_writes(client, sent)
    assert await post(client, sent) == 200
    written = json.loads(WRITTEN.read_text("utf-8"))
    assert {ref["entity_id"] for ref in sent["entities"]} == {
        state["entity_id"] for state in written
    }
    shown = {state.entity_id: state.state for state in hass.states.async_all("sensor")}
    assert {state["entity_id"]: shown.get(state["entity_id"]) for state in written} == {
        state["entity_id"]: state["state"] for state in written
    }


async def test_the_apps_own_states_are_known_as_such(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Every state the app writes itself goes once it gives them up."""
    client = await start(hass, hass_client, config_entry)
    written = json.loads(WRITTEN.read_text("utf-8"))
    for state in written:
        hass.states.async_set(state["entity_id"], state["state"], state["attributes"])
    freezer.tick(181)
    assert await post(client, {"protocol": 2}) == 426
    assert not hass.states.async_entity_ids("sensor")

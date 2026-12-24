"""The data the app really sends, as the app's own test has them."""

import json
from pathlib import Path

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from pytest_homeassistant.common import MockConfigEntry
from pytest_homeassistant.typing import ClientSessionGenerator

from .common import app_writes, post, start

SENT = Path(__file__).parents[1] / "tools" / "ha-payload" / "expected.json"


async def test_the_integration_takes_what_the_app_sends(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """Every entity the app lists is taken over under its id, and shows something."""
    sent = json.loads(SENT.read_text("utf-8"))
    client = await start(hass, hass_client, config_entry)
    await app_writes(client, sent)
    assert await post(client, sent) == 200
    shown = {
        ref["entity_id"]: hass.states.get(ref["entity_id"]) for ref in sent["entities"]
    }
    assert shown
    assert {
        entity_id
        for entity_id, state in shown.items()
        if state is None or state.state in ("unavailable", "from_app")
    } == set()


async def test_the_apps_own_states_are_known_as_such(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Every state the app writes itself goes once it gives them up."""
    client = await start(hass, hass_client, config_entry)
    written = json.loads((SENT.parent / "want.json").read_text("utf-8"))
    for state in written:
        hass.states.async_set(state["entity_id"], state["state"], state["attributes"])
    freezer.tick(181)
    assert await post(client, {"protocol": 2}) == 426
    assert not hass.states.async_entity_ids("sensor")

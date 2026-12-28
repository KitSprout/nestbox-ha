"""Tests of the diagnostics: what they tell, and what they keep back."""

import json
from pathlib import Path
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component
from pytest_homeassistant.common import MockConfigEntry
from pytest_homeassistant.components.diagnostics import (
    get_diagnostics_for_config_entry,
)
from pytest_homeassistant.typing import ClientSessionGenerator
from syrupy.assertion import SnapshotAssertion

from .common import (
    APP_VERSION,
    INTEGRATION_VERSION,
    SLUG,
    load_payload,
    post,
    start,
)

SENT = Path(__file__).parents[1] / "tools" / "ha-payload" / "expected.json"


def as_text(value: Any) -> str:
    """Return JSON, in which a text stands in its quotes."""
    return json.dumps(value, ensure_ascii=False)


async def test_diagnostics(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
    snapshot: SnapshotAssertion,
) -> None:
    """The versions, the states and the last data are in them."""
    client = await start(hass, hass_client, config_entry)
    assert await async_setup_component(hass, "diagnostics", {})
    empty = await get_diagnostics_for_config_entry(hass, hass_client, config_entry)
    assert empty["app"] == {"slug": SLUG}
    assert empty["data"] is None

    assert await post(client, load_payload()) == 200
    given = await get_diagnostics_for_config_entry(hass, hass_client, config_entry)
    # The versions of now are checked here and the snapshot keeps the rest, so that
    # raising a version changes no snapshot.
    assert given["app"].pop("version") == APP_VERSION
    assert given["data"]["app"].pop("version") == APP_VERSION
    assert given["data"].pop("min_integration") == INTEGRATION_VERSION
    assert given.pop("integration_version") == INTEGRATION_VERSION
    assert given == snapshot


async def test_nothing_private(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """No title, address, folder, host, account or sentence of Nestbox is in them."""
    client = await start(hass, hass_client, config_entry)
    assert await async_setup_component(hass, "diagnostics", {})
    for payload in (load_payload(), json.loads(SENT.read_text("utf-8"))):
        assert await post(client, payload) == 200
        given = as_text(
            await get_diagnostics_for_config_entry(hass, hass_client, config_entry)
        )
        status = payload["status"]
        account = payload["usage"]["records"][0]["login"]
        private = {status["host"]["name"], account, "raw"}
        for folder in status["folders"]:
            private.add(folder["short"])
        for session in payload["sessions"]["sessions"]:
            private |= {session["address"], session["title"]}
        for event in status["events"]:
            private |= {event["what"], event["todo"], event["brief"]}
        texts = {as_text(value) for value in private if value}
        assert len(texts) > 8
        # Each was in the data the app sent.
        sent = as_text(payload)
        assert [text for text in texts if text not in sent] == []
        assert [text for text in texts if text in given] == []
        assert "my_work" not in given

"""Tests of the answers to the app; the app's behaviour follows from their status."""

import asyncio
from collections.abc import Callable
from typing import Any
from unittest.mock import patch

from homeassistant.config_entries import (
    SOURCE_IGNORE,
    ConfigEntryDisabler,
    ConfigEntryState,
)
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady
import pytest
from pytest_homeassistant.common import MockConfigEntry, async_capture_events
from pytest_homeassistant.typing import ClientSessionGenerator

from custom_components.nestbox.entity import NestboxEntity

from .common import (
    INTEGRATION_VERSION,
    NEWER,
    URL,
    app_of,
    app_writes,
    load_payload,
    make_entry,
    post,
    shown,
    start,
)

OTHER = "local_nestbox"


async def test_all_in_place(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """With every entity in place the answer names the integration's version."""
    client = await start(hass, hass_client, config_entry)
    response = await client.post(URL, json=load_payload())
    assert response.status == 200
    assert await response.json() == {
        "version": INTEGRATION_VERSION,
        "protocol": 1,
        "too_old": False,
        "requests": [],
    }
    # The entities are taken all the same.
    newer = load_payload() | {"min_integration": NEWER}
    response = await client.post(URL, json=newer)
    assert response.status == 200
    assert (await response.json())["too_old"] is True


async def test_nothing_to_take_over(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """Data that ask for no entity are taken as well."""
    client = await start(hass, hass_client, config_entry)
    payload = load_payload("payload_not_set_up") | {"entities": []}
    assert await post(client, payload) == 200
    assert not shown(hass)


async def test_no_administrator(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    hass_read_only_access_token: str,
    config_entry: MockConfigEntry,
) -> None:
    """Only an administrator may send data."""
    await start(hass, hass_client, config_entry)
    client = await hass_client(hass_read_only_access_token)
    assert await post(client, load_payload()) == 401
    assert not shown(hass)


@pytest.mark.parametrize("body", [b"", b"{", b"[]", b'"x"', b"\xff"])
async def test_no_object(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
    body: bytes,
) -> None:
    """The body has to be a JSON object."""
    client = await start(hass, hass_client, config_entry)
    assert (await client.post(URL, data=body)).status == 400


async def test_foreign_entity_id(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """An id outside Nestbox's own is refused before anything is done with it."""
    client = await start(hass, hass_client, config_entry)
    hass.states.async_set("sensor.power", "3")
    payload = load_payload()
    payload["entities"].append({"entity_id": "sensor.power"})
    assert await post(client, payload) == 400
    assert shown(hass) == {"sensor.power": "3"}


async def _none(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    await hass.config_entries.async_remove(entry.entry_id)


async def _disabled(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    await hass.config_entries.async_set_disabled_by(
        entry.entry_id, ConfigEntryDisabler.USER
    )


async def _ignored(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    await hass.config_entries.async_remove(entry.entry_id)
    make_entry(source=SOURCE_IGNORE).add_to_hass(hass)


@pytest.mark.parametrize("change", [_none, _disabled, _ignored])
@pytest.mark.parametrize("protocol", [1, 2])
async def test_no_enabled_entry(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
    change: Callable[[HomeAssistant, MockConfigEntry], Any],
    protocol: int,
) -> None:
    """Without an enabled entry the app writes its entities itself, and they stay."""
    client = await start(hass, hass_client, config_entry)
    payload = load_payload("payload_not_set_up") | {"protocol": protocol}
    await change(hass, config_entry)
    await hass.async_block_till_done()
    await app_writes(client, payload)
    assert await post(client, payload) == 404
    assert shown(hass) == {"sensor.nestbox_status": "from_app"}


async def test_entry_of_another_app(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """Another app's old states go; those an entity shows stay."""
    client = await start(hass, hass_client, config_entry)
    assert await post(client, load_payload("payload_not_set_up")) == 200
    payload = load_payload() | {"app": app_of(OTHER)}
    await app_writes(client, load_payload("payload_no_status"))
    assert shown(hass)["sensor.nestbox_run"] == "from_app"
    assert await post(client, payload) == 409
    # The app overwrote this one; its entity writes it again with its next data.
    assert list(shown(hass)) == ["sensor.nestbox_status"]


@pytest.mark.parametrize(
    "state", [state for state in ConfigEntryState if state.name != "LOADED"]
)
async def test_entry_not_loaded(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
    state: ConfigEntryState,
) -> None:
    """The app waits for an entry that is enabled, whatever keeps it from loading."""
    client = await start(hass, hass_client, config_entry)
    await hass.config_entries.async_unload(config_entry.entry_id)
    config_entry.mock_state(hass, state)
    assert await post(client, load_payload()) == 503
    assert not shown(hass)
    config_entry.mock_state(hass, ConfigEntryState.NOT_LOADED)


async def test_entry_that_retries(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """An entry that failed to load answers as soon as it is loaded."""
    with patch("custom_components.nestbox.NestboxHub", side_effect=ConfigEntryNotReady):
        client = await start(hass, hass_client, config_entry)
        assert config_entry.state is ConfigEntryState.SETUP_RETRY
        assert await post(client, load_payload()) == 503
    assert await hass.config_entries.async_reload(config_entry.entry_id)
    assert await post(client, load_payload()) == 200


async def test_other_protocol(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """Data of a later protocol are refused, whatever else they hold."""
    client = await start(hass, hass_client, config_entry)
    assert await post(client, {"protocol": 2, "app": "?"}) == 426
    assert not shown(hass)


async def test_waits_for_every_entity(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """The answer comes after the last entity; past the limit it is 503."""
    client = await start(hass, hass_client, config_entry)
    ready = asyncio.Event()
    added = NestboxEntity.async_added_to_hass

    async def slow(self: NestboxEntity) -> None:
        await ready.wait()
        await added(self)

    with patch.object(NestboxEntity, "async_added_to_hass", slow):
        with patch("custom_components.nestbox.takeover.HAND_OVER_LIMIT", 0.05):
            assert await post(client, load_payload()) == 503
        request = asyncio.create_task(post(client, load_payload()))
        await asyncio.sleep(0.05)
        assert not request.done()
        ready.set()
        assert await request == 200
    assert shown(hass)["sensor.nestbox_status"] == "needs_action"


async def test_a_request_goes_in_the_answer(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """The app is asked in the answer to its data, told by an event, and answers in its data."""
    client = await start(hass, hass_client, config_entry)
    assert (await client.post(URL, json=load_payload())).status == 200
    pokes = async_capture_events(hass, "nestbox_poke")
    hub = config_entry.runtime_data
    # Not a task Home Assistant waits for: it waits for the app's answer below.
    asking = asyncio.ensure_future(
        hub.async_ask("add_account", {"account": "user"}, 30)
    )
    await asyncio.sleep(0)
    assert [event.data for event in pokes] == [{"app": "44225ccf_nestbox"}]
    response = await client.post(URL, json=load_payload())
    (request,) = (await response.json())["requests"]
    assert request["op"] == "add_account"
    assert request["account"] == "user"
    done = {
        "id": request["id"],
        "status": "ok",
        "message": "placed",
        "slug": "nestbox-user",
    }
    assert not asking.done()
    response = await client.post(URL, json=load_payload() | {"requests_done": [done]})
    result = await asking
    assert result is not None
    assert (result.status, result.slug) == ("ok", "nestbox-user")
    # Once it has its result the app is no longer asked.
    response = await client.post(URL, json=load_payload() | {"requests_done": [done]})
    assert (await response.json())["requests"] == []


async def test_a_request_without_a_result_in_time(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """An app that does not answer in time gives None, and is asked no more."""
    client = await start(hass, hass_client, config_entry)
    assert (await client.post(URL, json=load_payload())).status == 200
    hub = config_entry.runtime_data
    assert await hub.async_ask("add_account", {"account": "user"}, 0.01) is None
    response = await client.post(URL, json=load_payload())
    assert (await response.json())["requests"] == []

"""Tests of data that are missing, late or no longer list something."""

from datetime import timedelta
from typing import Any

from aiohttp.test_utils import TestClient
from freezegun.api import FrozenDateTimeFactory
from homeassistant.const import EVENT_HOMEASSISTANT_START
from homeassistant.core import CoreState, HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.setup import async_setup_component
import pytest
from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed
from pytest_homeassistant.typing import ClientSessionGenerator

from custom_components.nestbox.const import DOMAIN

from .common import (
    SLUG,
    app_writes,
    folders,
    load_payload,
    make_entry,
    post,
    shown,
    start,
)

STATUS = "sensor.nestbox_status"
WORK = 'my "work" \u00e9'
OF_WORK = {"sensor.nestbox_folder_my_work", "sensor.nestbox_memory_my_work"}
OF_WEEK = {"sensor.nestbox_usage_weekly_all", "sensor.nestbox_reset_weekly_all"}


async def pass_time(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, seconds: float
) -> None:
    """Let this much time go by."""
    freezer.tick(timedelta(seconds=seconds))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()


def registered(hass: HomeAssistant, entry: MockConfigEntry) -> set[str]:
    """Return the ids of the entry's entities, those that are disabled included."""
    entries = er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
    return {entity.entity_id for entity in entries}


def without_work() -> dict[str, Any]:
    """Return the data after a folder was removed."""
    payload = load_payload()
    del payload["status"]["folders"][1]
    payload["entities"] = [ref for ref in payload["entities"] if ref["folder"] != WORK]
    return payload


def without_week() -> dict[str, Any]:
    """Return the data after a usage limit went."""
    payload = load_payload()
    del payload["usage"]["records"][0]["quotas"][1]
    payload["entities"] = [
        ref for ref in payload["entities"] if ref["kind"] != "weekly_all"
    ]
    return payload


async def test_silence(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """After 180 s without data nothing is shown as current; both ends are logged once."""
    client = await start(hass, hass_client, config_entry)
    assert await post(client, load_payload()) == 200
    await pass_time(hass, freezer, 100)
    assert await post(client, load_payload()) == 200
    await pass_time(hass, freezer, 170)
    assert shown(hass)[STATUS] == "needs_action"
    assert "has sent no data" not in caplog.text

    await pass_time(hass, freezer, 11)
    assert set(shown(hass).values()) == {"unavailable"}
    await pass_time(hass, freezer, 1000)
    assert caplog.text.count("has sent no data for 180 seconds") == 1
    assert "sends data again" not in caplog.text

    for _ in range(2):
        assert await post(client, load_payload()) == 200
        assert shown(hass)[STATUS] == "needs_action"
    assert caplog.text.count("sends data again") == 1


async def test_app_stops(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The app says that it stops; the silence after that is no news."""
    client = await start(hass, hass_client, config_entry)
    assert await post(client, load_payload()) == 200
    for _ in range(2):
        assert await post(client, load_payload() | {"stopping": True}) == 200
    assert set(shown(hass).values()) == {"unavailable"}
    await pass_time(hass, freezer, 200)
    assert caplog.text.count("Nestbox stops") == 1
    assert "has sent no data" not in caplog.text

    assert await post(client, load_payload()) == 200
    assert shown(hass)[STATUS] == "needs_action"
    assert caplog.text.count("sends data again") == 1


async def test_no_silence_after_unloading(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """An entry that is not loaded waits for nothing."""
    client = await start(hass, hass_client, config_entry)
    assert await post(client, load_payload()) == 200
    await hass.config_entries.async_unload(config_entry.entry_id)
    await pass_time(hass, freezer, 200)
    assert "has sent no data" not in caplog.text


async def test_last_good_parts(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """A part that was not read keeps its last value beside the newest data."""
    client = await start(hass, hass_client, config_entry)
    assert await post(client, load_payload()) == 200
    hub = config_entry.runtime_data
    first = hub.data
    assert hub.last_good == first
    assert await post(client, load_payload("payload_no_status")) == 200
    assert hub.data.status is None
    for part in ("status", "sessions", "login", "backup", "usage"):
        assert getattr(hub.last_good, part) == getattr(first, part)
    assert hub.last_good.runs == hub.data.runs
    assert hub.last_good.runs != first.runs
    payload = load_payload()
    payload["usage"]["records"][0]["state"] = "unavailable"
    assert await post(client, payload) == 200
    assert hub.last_good.usage == first.usage


def _part(name: str, value: Any) -> dict[str, Any]:
    return load_payload() | {name: value}


def _folders(value: Any) -> dict[str, Any]:
    payload = without_work()
    payload["status"]["folders"] = value
    return payload


def _reading(**change: Any) -> dict[str, Any]:
    payload = without_week()
    payload["usage"]["records"][0] |= change
    return payload


@pytest.mark.parametrize(
    "payload",
    [
        load_payload("payload_no_status"),
        load_payload("payload_not_set_up"),
        without_work() | {"installed": False},
        _folders("unknown"),
        _folders([]),
        _folders([{"state": "online"}]),
        _part("status", "unknown"),
        _part("usage", None),
        _reading(quotas=[]),
        _reading(quotas="unknown"),
        _reading(quotas=[{"scope": None}]),
        _reading(state="unavailable"),
    ],
)
async def test_nothing_goes_without_a_full_list(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
    payload: dict[str, Any],
) -> None:
    """What could not be read is not gone."""
    client = await start(hass, hass_client, config_entry)
    assert await post(client, load_payload()) == 200
    before = registered(hass, config_entry)
    assert await post(client, payload) == 200
    assert registered(hass, config_entry) == before


@pytest.mark.parametrize(
    ("payload", "gone"), [(without_work(), OF_WORK), (without_week(), OF_WEEK)]
)
@pytest.mark.parametrize("disabled", [False, True])
async def test_folder_or_limit_goes(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
    payload: dict[str, Any],
    gone: set[str],
    disabled: bool,
) -> None:
    """Its entities go from the registry too, and come back with it."""
    client = await start(hass, hass_client, config_entry)
    assert await post(client, load_payload()) == 200
    before = registered(hass, config_entry)
    if disabled:
        for entity_id in gone:
            er.async_get(hass).async_update_entity(
                entity_id, disabled_by=er.RegistryEntryDisabler.USER
            )
        await hass.async_block_till_done()
        # The hub meets the disabled entities once more before they go.
        assert await post(client, load_payload()) == 200

    assert await post(client, payload) == 200
    await hass.async_block_till_done()
    assert registered(hass, config_entry) == before - gone
    assert not gone & set(shown(hass))

    assert await post(client, load_payload()) == 200
    assert registered(hass, config_entry) == before
    assert bool(gone & set(shown(hass))) != disabled


async def test_gone_while_home_assistant_was_down(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """The registry still has the folder; the first full list tells that it went."""
    hass.set_state(CoreState.not_running)
    config_entry.add_to_hass(hass)
    for name in ("gone", "entry"):
        er.async_get(hass).async_get_or_create(
            "sensor",
            DOMAIN,
            f"{SLUG}_folder_{name}",
            config_entry=config_entry,
            suggested_object_id=f"nestbox_folder_{name}",
        )
    client = await start(hass, hass_client)
    hass.bus.async_fire(EVENT_HOMEASSISTANT_START)
    await hass.async_block_till_done()
    hass.set_state(CoreState.running)
    assert shown(hass)["sensor.nestbox_folder_gone"] == "unavailable"

    assert await post(client, load_payload("payload_no_status")) == 200
    assert "sensor.nestbox_folder_gone" in registered(hass, config_entry)
    assert await post(client, load_payload()) == 200
    assert "sensor.nestbox_folder_gone" not in registered(hass, config_entry)
    assert "sensor.nestbox_folder_gone" not in shown(hass)
    assert "sensor.nestbox_folder_entry" in registered(hass, config_entry)


async def test_other_folder_and_app_stay(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """A folder goes by its exact name, and from its own app only."""
    dev = make_entry("local_nestbox_dev", "Nestbox (dev)")
    client = await start(hass, hass_client, config_entry, dev)
    both = folders(("foo", "foo"), ("Foo", "foo_2"))
    second = both | {"app": {"slug": "local_nestbox_dev", "version": "0.2.3.2"}}
    assert await post(client, both) == 200
    assert await post(client, second) == 200
    others = registered(hass, dev)
    assert await post(client, folders(("Foo", "foo"))) == 200
    folder = "sensor.nestbox_folder_"
    assert f"{folder}foo" not in registered(hass, config_entry)
    assert shown(hass)[f"{folder}foo_2"] == "online"
    assert registered(hass, dev) == others


async def test_listed_but_gone(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """An id the app still lists for a folder that went makes no entity."""
    client = await start(hass, hass_client, config_entry)
    payload = without_work()
    payload["entities"] = load_payload()["entities"]
    for _ in range(2):
        assert await post(client, payload) == 200
        assert not OF_WORK & registered(hass, config_entry)


async def _left_behind(client: TestClient) -> None:
    """Write a folder's state as the app does."""
    response = await client.post(
        "/api/states/sensor.nestbox_folder_gone",
        json={
            "state": "online",
            "attributes": {
                "friendly_name": "Nestbox folder gone",
                "folder": "gone",
                "icon": "mdi:folder-outline",
            },
        },
    )
    assert response.status in (200, 201)


@pytest.mark.parametrize(
    ("change", "answer"),
    [
        ({}, 200),
        ({"protocol": 2}, 426),
        ({"entities": None}, 400),
        ({"app": {"slug": "local_nestbox_dev"}}, 409),
    ],
)
async def test_state_left_behind(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
    change: dict[str, Any],
    answer: int,
) -> None:
    """A state of the app nobody writes any more goes, whatever the app is answered."""
    gone = "sensor.nestbox_folder_gone"
    client = await start(hass, hass_client, config_entry)
    await _left_behind(client)
    payload = load_payload("payload_not_set_up") | change
    assert await post(client, payload) == answer
    assert shown(hass)[gone] == "online"

    # Another app that writes its states itself does so every 60 s.
    for _ in range(4):
        await pass_time(hass, freezer, 60)
        await _left_behind(client)
        assert await post(client, payload) == answer
    assert shown(hass)[gone] == "online"

    await pass_time(hass, freezer, 181)
    assert await post(client, payload) == answer
    assert gone not in shown(hass)


async def test_without_an_entry_states_stay(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """The app cleans up its own states while it writes them."""
    client = await start(hass, hass_client, config_entry)
    await hass.config_entries.async_remove(config_entry.entry_id)
    await _left_behind(client)
    await pass_time(hass, freezer, 1000)
    assert await post(client, load_payload()) == 404
    assert shown(hass) == {"sensor.nestbox_folder_gone": "online"}


async def test_states_of_others_stay(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Only what has the app's name and icon, and no owner, is the app's."""
    assert await async_setup_component(
        hass,
        "template",
        {
            "template": [
                {
                    "sensor": {
                        "name": "Nestbox folder helper",
                        "icon": "mdi:folder-outline",
                        "state": "3",
                    }
                }
            ]
        },
    )
    await hass.async_block_till_done()
    name = "Nestbox folder x"
    like_the_app = {"friendly_name": name, "icon": "mdi:folder-outline"}
    er.async_get(hass).async_get_or_create(
        "sensor", "other", "1", suggested_object_id="nestbox_folder_registered"
    )
    states: dict[str, tuple[str, dict[str, Any]]] = {
        "sensor.nestbox_folder_plain": ("1", {}),
        "sensor.nestbox_folder_named": ("1", {"friendly_name": name}),
        "sensor.nestbox_folder_icon": ("1", {"icon": "mdi:folder-outline"}),
        "sensor.nestbox_total": ("1", like_the_app),
        "sensor.nestbox_folder_registered": ("1", like_the_app),
        "sensor.nestbox_folder_restored": ("1", like_the_app | {"restored": True}),
        # What the app itself leaves when it stops without an integration.
        "sensor.nestbox_folder_stopped": ("unavailable", like_the_app),
    }
    client = await start(hass, hass_client, config_entry)
    for entity_id, (state, attributes) in states.items():
        hass.states.async_set(entity_id, state, attributes)
    await pass_time(hass, freezer, 1000)
    assert await post(client, load_payload("payload_not_set_up")) == 200
    left = shown(hass)
    assert set(states) <= set(left)
    assert left["sensor.nestbox_folder_helper"] == "3"


async def test_first_data_with_states_of_the_app(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """The removal does not get in the way of the take-over."""
    client = await start(hass, hass_client, config_entry)
    await app_writes(client, load_payload())
    assert await post(client, without_work()) == 200
    assert shown(hass)["sensor.nestbox_folder_entry"] == "online"
